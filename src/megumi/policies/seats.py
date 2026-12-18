from typing import Protocol
import asyncio
from megumi.policies.llm_bridge import decide, decide_async, valuation_schema, checked_valuations, checked_utterances


class SeatPolicy(Protocol):
    def choose(self, info, legal, *, action, draw, evaluate, config): ...


    async def decide(self, info, legal, **context): ...


class LocalSeat:
    async def decide(self,info,legal,**context):
        return self.choose(info,legal,**context)


class HumanSeat(LocalSeat):
    def choose(self, info, legal, *, action, **kwargs):
        if tuple(action) not in legal:
            raise ValueError('illegal human action')
        return tuple(action), {}


class ExternalSeat(HumanSeat):
    """A data-only decision supplied by the host. No parser or network access."""
    def __init__(self, *, valuation_keys=()):
        self.valuation_keys = valuation_schema(valuation_keys)

    def choose(self, info, legal, *, action, **kwargs):
        if type(action) is not dict or action.keys()-{'actions','valuations','utterances'}:
            raise ValueError('unexpected external decision fields')
        picks = action.get('actions')
        if type(picks) is not list or any(type(a) is not str for a in picks) or tuple(picks) not in legal:
            raise ValueError('illegal external action')
        notes = checked_valuations(action,self.valuation_keys)
        words = checked_utterances(action,info)
        meta = {'valuations':notes} if self.valuation_keys else {}
        if words:
            meta['utterances'] = words
        return tuple(picks),meta


class LLMSeat:
    async def decide(self,info,legal,*,config,budget,**context):
        return await decide_async(info,legal,config,self.transport,budget,valuations=self.valuation_keys)

    def __init__(self, transport=None, *, valuation_keys=()):
        self.valuation_keys=valuation_schema(valuation_keys)
        self.transport=transport

    def choose(self, info, legal, *, config, **kwargs):
        return decide(info,legal,config,self.transport,valuations=self.valuation_keys)


class ScriptSeat(LocalSeat):
    async def decide(self,info,legal,*,script,**context):
        if script and not self.random:
            return script(),{}
        return self.choose(info,legal,**context)

    def __init__(self, random=False):
        self.random=random

    def choose(self, info, legal, *, draw, **kwargs):
        return legal[int(draw*len(legal)) if self.random else 0], {}


class SolverSeat:
    """One-information-set regret matching+ or pure best response to the local payoff row."""
    async def decide(self,info,legal,**context):
        return await asyncio.to_thread(self.choose,info,legal,**context)

    def __init__(self, method='best_response', iterations=4):
        self.method,self.iterations=method,iterations

    def choose(self, info, legal, *, evaluate, draw, **kwargs):
        if hasattr(legal,'count') and hasattr(legal,'canonical'):
            legal=list(iter(legal))
        regret=[0.]*len(legal)
        avg=[0.]*len(legal)
        for k in range(self.iterations):
            values=[evaluate(a,k) for a in legal]
            total=sum(regret)
            p=[v/total if total else 1/len(legal) for v in regret]
            expected=sum(x*y for x,y in zip(p,values))
            for j,v in enumerate(values):
                regret[j]=max(0.,regret[j]+v-expected)
                avg[j]+=v if self.method=='best_response' else (k+1)*p[j]
        idx=max(range(len(avg)),key=avg.__getitem__)
        if self.method=='cfr':
            probs=[x/sum(avg) for x in avg]
            idx=next((j for j in range(len(avg)) if sum(probs[:j+1])>draw),idx)
        else:
            probs=[float(j==idx) for j in range(len(avg))]
        return legal[idx],dict(action_probs={str(a):p for a,p in zip(legal,probs)})
