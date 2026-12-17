"""Project already-decoded records only. Parser outputs are legal action IDs."""
import inspect
from engine.protocols import ABSENT, CONTACT
from engine.llm_bridge import decide_async
from engine.sandbox import effective, SandboxLimitError


def deliver(rec,texts):
    rows=[]
    for (i,j,e),symbol in rec.event_observations.items():
        if symbol==ABSENT:
            continue
        event=next(x for x in rec.events[i] if x.event_idx==e)
        trace=rec.channel_trace.get((i,j,e))
        status='missing' if symbol==CONTACT else ('accurate' if trace and trace[0]==symbol else 'distorted')
        rows.append(dict(turn=rec.t,sender=i,recipient=j,scope=event.scope,symbol=symbol,
            status=status,text=texts.get(i) if status=='accurate' and e==rec.events[i][0].event_idx else None))
    return rows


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
    from collections import Counter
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
        info['channel']={f'{x}:{y}':dict(zip(('out','base','in'),m))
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
