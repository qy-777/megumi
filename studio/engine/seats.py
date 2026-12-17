from typing import Protocol
from .llm_bridge import decide


class SeatPolicy(Protocol):
    def choose(self, info, legal, *, action, draw, evaluate, config): ...


class HumanSeat:
    def choose(self, info, legal, *, action, **kwargs):
        if tuple(action) not in legal:
            raise ValueError('illegal human action')
        return tuple(action), {}


class LLMSeat:
    def __init__(self, transport=None):
        self.transport=transport

    def choose(self, info, legal, *, config, **kwargs):
        return decide(info,legal,config,self.transport)


class ScriptSeat:
    def __init__(self, random=False):
        self.random=random

    def choose(self, info, legal, *, draw, **kwargs):
        return legal[int(draw*len(legal)) if self.random else 0], {}


class SolverSeat:
    """One-information-set CFR+ with sampled continuations or pure best response."""
    def __init__(self, method='best_response', iterations=4):
        self.method,self.iterations=method,iterations

    def choose(self, info, legal, *, evaluate, draw, **kwargs):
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
