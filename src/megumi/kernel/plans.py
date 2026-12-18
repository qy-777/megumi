"""Exact compact representation of the finite multiset language of legal plans."""
from decimal import Decimal
from collections import Counter

from .sandbox import check_deadline


class PlanSpace:
    """Membership and next-step queries need no enumeration. Count only on demand."""

    def __init__(self, budget, costs, idle, mutex, limits=None):
        self.limits = dict(limits or {})
        self.budget = tuple(map(Decimal, budget))
        self.costs = {a:tuple(map(Decimal, v)) for a,v in costs.items()}
        self.idle = tuple(idle)
        self.order = tuple(costs)
        self.mutex = tuple(tuple(g) for g in mutex)
        self.block = {a:frozenset(x for g in mutex if a in g for x in g if x != a)
                      for a in self.order}
        self._counts = {}

    def describe(self):
        return dict(budget=list(map(str,self.budget)),idle=self.idle,mutex=self.mutex,
                    costs={a:list(map(str,c)) for a,c in self.costs.items()},order=self.order,
                    **({"limits":self.limits} if self.limits else {}))

    @classmethod
    def restore(cls, data):
        return cls(data['budget'],{a:data['costs'][a] for a in data['order']},
                   data['idle'],data['mutex'],data.get('limits'))

    @property
    def singles(self):
        return tuple((a,) for a in self.idle+self.order)

    def __bool__(self):
        return bool(self.idle or self.order)

    def canonical(self, picks):
        if len(picks)==1 and picks[0] in self.idle:
            return tuple(picks)
        if not picks or any(not isinstance(a,str) or a not in self.costs for a in picks):
            return None
        used=set(picks)
        if any(self.block[a] & used for a in used):
            return None
        if any(sum(self.costs[a][k] for a in picks)>limit for k,limit in enumerate(self.budget)):
            return None
        counts=Counter(picks)
        if any(counts[a]>n for a,n in self.limits.items()):
            return None
        return tuple(a for a in self.order for _ in range(counts[a]))

    def __contains__(self, plan):
        return self.canonical(plan)==tuple(plan)

    def extend(self, picks=()):
        return tuple(a for a in self.idle+self.order if self.canonical((*picks,a)))

    def _branches(self, node):
        start,left,blocked,used=node
        for j in range(start,len(self.order)):
            a=self.order[j]
            if a not in blocked:
                count = (used+1 if j==start else 1) if a in self.limits else 0
                if count and count>self.limits[a]:
                    continue
                rest=tuple(x-y for x,y in zip(left,self.costs[a]))
                if min(rest)>=0:
                    if rest==left and not count:
                        raise ValueError('resource precision exhausted')
                    yield a,(j,rest,blocked|self.block[a],count)

    def _count(self, root):
        # Count canonical prefixes including the empty suffix, never permute picks.
        cache=self._counts
        if root not in cache:
            stack=[(root,iter(self._branches(root)),1)]
            work=0
            while stack:
                check_deadline()
                work+=1
                if len(stack)+len(cache)>50000 or work>500000:
                    self._counts.clear()
                    raise ValueError('exact plan counting exceeds workspace; use incremental decisions')
                node,children,n=stack[-1]
                branch=next(children,None)
                if branch is None:
                    cache[node]=n
                    stack.pop()
                    if stack:
                        p,it,total=stack[-1]
                        stack[-1]=p,it,total+n
                elif branch[1] in cache:
                    stack[-1]=node,children,n+cache[branch[1]]
                else:
                    child=branch[1]
                    stack.append((child,iter(self._branches(child)),1))
        return cache[root]

    def count(self):
        return len(self.idle)+self._count((0,self.budget,frozenset(),0))-1

    def __len__(self):
        n=self.count()
        if n>2**53:
            raise ValueError('exact random plan selection exceeds draw precision')
        return n

    def __getitem__(self, rank):
        if rank<0:
            raise IndexError(rank)
        if rank<len(self.idle):
            return (self.idle[rank],)
        rank-=len(self.idle)
        node=(0,self.budget,frozenset(),0)
        picks=[]
        while True:
            # Match the exhaustive menu: siblings first, then a LIFO stack.
            children=list(self._branches(node))
            if rank<len(children):
                return (*picks,children[rank][0])
            rank-=len(children)
            for a,child in reversed(children):
                size=self._count(child)-1
                if rank<size:
                    picks.append(a)
                    node=child
                    break
                rank-=size
            else:
                raise IndexError(rank)

    def rank(self, plan):
        if plan not in self:
            raise ValueError('not a canonical plan')
        if plan[0] in self.idle:
            return self.idle.index(plan[0])
        k=len(self.idle)
        node=(0,self.budget,frozenset(),0)
        for a in plan[:-1]:
            children=list(self._branches(node))
            k+=len(children)
            for name,child in reversed(children):
                if name==a:
                    node=child
                    break
                k+=self._count(child)-1
        return k+next(i for i,(a,_) in enumerate(self._branches(node)) if a==plan[-1])

    def __iter__(self):
        # Only explicit exhaustive consumers (finite-row solvers and custom policies).
        if self.count()>10000:
            raise ValueError('exact policy row too large; use incremental decisions')
        size=0
        for j in range(self.count()):
            plan=self[j]
            size+=len(plan)
            if size>250000:
                raise ValueError('exact policy row exceeds workspace')
            yield plan
