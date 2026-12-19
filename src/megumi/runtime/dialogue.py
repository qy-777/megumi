"""Project already-decoded records only. Parser outputs are legal action IDs."""
import inspect
from collections import Counter
from megumi.kernel.protocols import ABSENT, CONTACT
from megumi.policies.llm_bridge import decide_async
from megumi.kernel.sandbox import effective, SandboxLimitError


def deliver(rec, texts, speech=None):
    """Join only committed events. Recipient occurrence numbers skip hidden events."""
    rows=[]
    seen=Counter()
    events = {}
    allowed = set(speech or ())
    for i,group in rec.events.items():
        plan = tuple(event.action_id for event in group)
        words = texts.get(i)
        if speech:
            # Never reassign words to a substitute, even at the same position.
            words = words[1] if words and words[0]==plan else {}
        else:
            words = {0:words}
        for index,event in enumerate(group):
            if (i,event.event_idx) in events:
                raise ValueError('ambiguous event coordinate')
            can_speak = event.action_id in allowed if speech else index==0
            events[i,event.event_idx] = event,can_speak,words.get(index)
    for (i,j,e),symbol in rec.event_observations.items():
        if symbol==ABSENT:
            continue
        event,can_speak,text=events[i,e]
        trace=rec.channel_trace.get((i,j,e))
        accurate = trace and trace[0]==symbol and (not speech or all(x==symbol for x in trace))
        status='missing' if symbol==CONTACT else ('accurate' if accurate else 'distorted')
        eligible = can_speak and status=='accurate'
        seen[i,j]+=1
        rows.append(dict(turn=rec.t,sender=i,recipient=j,occurrence=seen[i,j]-1,scope=event.scope,symbol=symbol,
            status=status,eligible=eligible,text=text if eligible else None))
    return rows


def private_events(b,history,recipient,rows=()):
    """Public-to-recipient event identities never encode a hidden action or skipped event."""
    opts=b.meta.get('options')
    compiler=b.meta.get('compiler')
    if not compiler:
        return []
    names=compiler.names
    name=names[recipient]
    delivered={}
    for row in rows:
        if row['recipient']==recipient:
            delivered[row['turn'],row['sender'],row['occurrence']]=row
    records=[]
    for rec in history:
        seen=Counter()
        events={(i,e.event_idx):e for i,items in rec.events.items() for e in items}
        for (sender,target,index),symbol in rec.event_observations.items():
            if recipient!=target or symbol==ABSENT:
                continue
            origin=names[sender]
            stable=compiler.scenario.actors[origin].stable_actor_id or origin
            event=events[sender,index]
            item=dict(id=f'{rec.t}/{stable}/{seen[sender]}',turn=rec.t,sender=sender,symbol=symbol)
            seen[sender]+=1
            if opts and opts.observed_routes:
                groups=opts.channels.get(event.action_id,())
                witness=name in opts.contact_traces.get(event.action_id,())
                route=next((opts.observed_routes[g] for g in groups
                           if g in opts.observed_routes and (witness or name in opts.groups[g])),None)
                item.update(route=route,witness=bool(route and witness))
                if route and witness and len(groups)==1 and len(opts.groups[groups[0]])==2:
                    other=next((x for x in opts.groups[groups[0]] if x!=origin),None)
                    if other:
                        item['partner']=other
            message=delivered.get((rec.t,sender,seen[sender]-1))
            if opts and opts.dialogue and message:
                if message['symbol']!=symbol:
                    raise ValueError('private event mismatch')
                item['scope']=message['scope']
                if symbol!=CONTACT and message['text'] is not None:
                    item['text']=message['text']
            records.append(item)
    return records


def player_view(b,history,info,rows):
    """Adapt only the authorized window. Never infer records for a custom filter."""
    from .world import private_filter
    if b.info is not private_filter:
        return info
    first=min((t for t,_,_ in info['observations']),default=info['turn'])
    events=private_events(b,[r for r in history if r.t>=first],info['actor'],rows)
    if [(e['turn'],e['sender'],e['symbol']) for e in events]!=list(map(tuple,info['observations'])):
        raise ValueError('private view mismatch')
    return dict(info,events=events)


def observed_routes(b,history,recipient):
    return [{k:e[k] for k in ('route','witness','partner') if k in e}
            for e in private_events(b,history,recipient)]


def project(b,ctx,i,rows):
    opts=b.meta.get('options')
    info=dict(actor=i,turn=ctx.t,observations=ctx.info_sets[i].observations)
    width=(len(opts.phases) or 1) if opts else 1
    start=0
    if opts and opts.memory_window is not None:
        start=max(0,(ctx.t//width-opts.memory_window)*width)
    model=b.meta.get('action_model')
    if model and model.receipt_visible:
        info['receipts']=[(r.t,target,event) for r in ctx.history[start:]
                          for sender,target,event in r.receipts.get(i,()) if sender==i]
    if not opts:
        return info
    if opts.visible_fields:
        name=b.meta['compiler'].names[i]
        info['visible']={k:ctx.world_state.state[k] for k in opts.visible_fields.get(name,())}
        for alias,(source,value) in opts.visible_equal.get(name,{}).items():
            info['visible'][alias]=float(info['visible'][source]==value)
        if ctx.t>start:
            info['previous']=[e.action_id for e in ctx.history[-1].events.get(i,())]
    if i in b.meta.get("count_own_actions", ()):
        info["own_counts"] = dict(Counter(e.action_id for rec in ctx.history[start:]
                                          for e in rec.events.get(i, ())))
    if opts.phases:
        info.update(logical_round=ctx.t//width,phase=opts.phases[ctx.t%width].id)
    if opts.belief_probe:
        info['probes']={k:(v.classes if v.metric=='log_loss' else v.metric)
                        for k,v in opts.belief_probe.items()}
    projected=ctx.info_sets[i]
    if opts.memory_window is not None:
        from .world import private_filter
        if b.info is not private_filter:
            raise ValueError('window requires timestamped private filter')
        if opts.summary=='counts':
            info['summary']=dict(Counter(str(v) for t,_,v in projected.observations if t<start))
        projected=private_filter(ctx.history[start:],i,ctx.t)
        info['observations']=projected.observations
    if opts.systems:
        from .settlement import enrich_projection, project_exchanges
        project_exchanges(info,opts.systems,ctx.history,start,i,b.meta['compiler'].names[i])
        if opts.systems.commitments:
            from .commitments import project
            project(info,ctx,opts.systems,b.meta['compiler'].names,i)
        enrich_projection(info,b,i)
    if opts.social:
        from .social import project_social
        info.update(project_social(b,ctx,i))
    if opts.observed_routes:
        info['routes']=observed_routes(b,ctx.history[start:],i)
    if opts.dialogue:
        info['messages']=[{k:r[k] for k in ('sender','turn','symbol','scope','text')}
                          for r in rows if r['recipient']==i and r['turn']>=start]
    if 'resources' in opts.observation:
        info['budget']=ctx.budgets[i].values
        info['resource_names']=b.meta.get('resource_names',())
    objective=b.meta.get('observe_objective')
    if 'objective' in opts.observation and objective:
        info['objective']=tuple(objective(projected,ctx.budgets[i]))
    compiler=b.meta.get('compiler')
    if 'channel' in opts.observation and compiler and b.channel==compiler.channel:
        visible = set(info.get('visible',{}))
        info['channel']={f'{x}:{y}':{
            layer:tuple(compiler.channel_row((x,y),layer,k,ctx.history,visible=visible)
                        for k in range(len(m[0])))
            for layer in ('out','base','in')}
            for (x,y),m in compiler.matrices.items() if i in (x,y)}
    return info


async def resolve(b,info,legal,act,text,config,budget,transport=None):
    opts=b.meta.get('options')
    if not text:
        return act,{}
    if not opts or not opts.dialogue or not isinstance(text,str) or len(text)>500:
        raise ValueError('dialogue disabled or invalid')
    choice=act
    if opts.parser=='rules' and text in opts.rules:
        choice=(opts.rules[text],)
    elif opts.parser=='hook':
        if effective(False):
            raise SandboxLimitError('external_hook','sandbox forbids hooks',status=403)
        answer=b.meta['parser'](dict(actions=list(act),utterance=text),info,legal)
        if inspect.isawaitable(answer):
            answer=await answer
        choice=tuple(answer)
    elif opts.parser=='model':
        if not config:
            return act,dict(parser_fallback=True)
        choice,meta=await decide_async(dict(info,utterance=text),legal,
            dict(config,dialogue=False,system_prompt='Map the text to one legal action bundle.'),
            transport,budget)
        return (act if meta['fallback'] else choice),dict(parser_fallback=meta['fallback'],
            parser_retries=meta['retry_count'],parser_tokens=meta.get('token_usage'))
    if choice not in legal:
        raise ValueError('parser violated legal action mask')
    return choice,{}
