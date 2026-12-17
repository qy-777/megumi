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
    if not opts:
        return info
    if opts.dialogue:
        info['messages']=[{k:r[k] for k in ('sender','turn','symbol','scope','text')}
                          for r in rows if r['recipient']==i]
    if 'resources' in opts.observation:
        info['budget']=ctx.budgets[i].values
    objective=b.meta.get('observe_objective')
    if 'objective' in opts.observation and objective:
        info['objective']=tuple(objective(ctx.info_sets[i],ctx.budgets[i]))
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

