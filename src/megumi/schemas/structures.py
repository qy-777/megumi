"""Optional world declarations. Every runtime rule refers to canonical IDs."""
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, PrivateAttr

Name = Annotated[str, Field(pattern=r'^[a-zA-Z][a-zA-Z0-9_]{0,31}$')]
Positive = Annotated[float, Field(gt=0)]


class Spec(BaseModel):
    model_config=ConfigDict(extra='forbid',allow_inf_nan=False)


class Attribute(Spec):
    kind: Literal['number','flag','enum','ref']='number'
    labels: list[Name]=Field(default_factory=list)
    minimum: float | None=None
    maximum: float | None=None

    def check(self,k,x):
        if self.kind=='flag' and x not in (0,1):
            raise ValueError(f'{k}: expected flag')
        if self.kind in ('enum','ref') and x not in range(len(self.labels)):
            raise ValueError(f'{k}: invalid label index')
        if (self.minimum is not None and x<self.minimum or
                self.maximum is not None and x>self.maximum):
            raise ValueError(f'{k}: outside declared domain')


class Arc(Spec):
    source: Name
    target: Name
    weight: float=1
    field: Name | None=None
    threshold: float=0

    def value(self,state):
        return state[self.field] if self.field else self.weight


class Route(Spec):
    network: Name | None=None
    colocated: bool=False


class Transfer(Spec):
    action: Name
    actor: Name | None=None
    source: Name
    target: Name
    amount: Positive
    allocation: Literal['priority','proportional']='priority'
    priority: int=0
    when: dict[Name,float]=Field(default_factory=dict)


class Account(Spec):
    owner: Name
    asset: Name


class Leg(Spec):
    source: Name
    target: Name
    amount: float = Field(gt=0, strict=True, le=2**53-1)


def lottery_rank(seed,episode,t,key):
    """Domain-separated 256-bit ticket. No dependence on traversal or display order."""
    from hashlib import sha256
    return sha256(f"megumi-lottery-v1|{seed}|{episode}|{t}|{key}".encode()).hexdigest()


class Exchange(Spec):
    lottery_key: Name | None = None
    exclusive_group: Name | None = None
    completed: Name | None = None
    receipts: bool = Field(default=False, strict=True)
    consent: dict[Name, Name] = Field(min_length=1)
    previous: dict[Name, Name] = Field(default_factory=dict)
    legs: list[Leg] = Field(min_length=1, max_length=32)
    priority: int = Field(default=0, strict=True)


Units = Annotated[int, Field(strict=True, ge=1, le=2**53-1)]


class Commitment(Spec):
    """One named, non-reusable request for a bounded grant."""
    source: Name
    target: Name
    amount: Units
    request: Name
    accept: Name
    decline: Name | None = None
    withdraw: Name | None = None
    revoke: Name | None = None
    wait: Units | None = None
    reply: Units
    term: Units
    pay: dict[Name, Units] = Field(default_factory=dict, max_length=16)
    claim: dict[Name, Units] = Field(default_factory=dict, max_length=16)
    priority: int = Field(default=0, strict=True)

    def requester_action(self,aid):
        return aid in (self.request,self.withdraw) or aid in self.claim

    def actions(self):
        return tuple(x for x in (self.request,self.accept,self.decline,self.withdraw,
                                  self.revoke,*self.pay,*self.claim) if x)


class Process(Spec):
    start: Name
    cancel: Name | None=None
    timer: Name
    duration: int=Field(ge=1,strict=True)
    require: dict[Name,float]=Field(default_factory=dict)
    at_least: dict[Name,float]=Field(default_factory=dict)
    below: dict[Name,float]=Field(default_factory=dict)
    success_add: dict[Name,float]=Field(default_factory=dict)
    failure_add: dict[Name,float]=Field(default_factory=dict)
    cancel_add: dict[Name,float]=Field(default_factory=dict)
    success: dict[Name,float]=Field(default_factory=dict)
    failure: dict[Name,float]=Field(default_factory=dict)


class Estimate(Spec):
    owner: Name
    source: Name
    prior: float
    evidence: dict[str,float]=Field(min_length=1)
    gain: float=Field(gt=0,le=1)


from .institutions import Institutions


class Systems(Spec):
    institutions: Institutions | None = Field(default=None, exclude_if=lambda v: v is None)
    institution_digest: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$", exclude_if=lambda v: v is None)
    _auto_draws: dict = PrivateAttr(default_factory=dict)

    def prepare_draws(self,s):
        # Raw SDK documents may not carry authoring keys. In that case a
        # tied debit is identified by the stable participants and consent
        # actions, never by the exchange registry's display/sort key.
        scopes={}
        for name,r in self.exchanges.items():
            targets={("account",leg.source) for leg in r.legs}
            if r.exclusive_group:
                targets.add(("group",r.exclusive_group))
            for scope in targets:
                scopes.setdefault((scope,r.priority),set()).add(name)
        self._auto_draws={}
        for contenders in scopes.values():
            if len(contenders)<2:
                continue
            for name in contenders:
                r=self.exchanges[name]
                if not r.lottery_key:
                    self._auto_draws[name]="|".join(
                        f"{when}:{key}:{act}" for when,consent in
                        (("now",r.consent),("previous",r.previous))
                        for key,act in sorted((s.actors[n].stable_actor_id or n,a) for n,a in consent.items()))
        if len(set(self._auto_draws.values()))!=len(self._auto_draws):
            raise ValueError("ambiguous exchange authorization: supply distinct lottery_key values")

    discovery: Literal['independent','common','opposed']='independent'
    shared_expression: list[Name]=Field(default_factory=list)
    entities: dict[Name,Name]=Field(default_factory=dict)
    fields: dict[Name,Attribute]=Field(default_factory=dict)
    networks: dict[Name,list[Arc]]=Field(default_factory=dict)
    routes: dict[Name,Route]=Field(default_factory=dict)
    accounts: dict[Name, Account] = Field(default_factory=dict, max_length=128)
    commitments: dict[Name, Commitment] = Field(default_factory=dict, max_length=128)
    exchanges: dict[Name, Exchange] = Field(default_factory=dict, max_length=128)
    transfers: list[Transfer]=Field(default_factory=list)
    processes: list[Process]=Field(default_factory=list)
    estimates: dict[Name,Estimate]=Field(default_factory=dict)
    objectives: dict[Name,list[Name]]=Field(default_factory=dict)
    families: dict[Name,list[Name]]=Field(default_factory=dict)
    transit: dict[Name,float]=Field(default_factory=dict)

    def protected_fields(self):
        return ((set(self.institutions.initial()) if self.institutions else set()) | self.accounts.keys() | {r.completed for r in self.exchanges.values() if r.completed}
                | {p.timer for p in self.processes})

    def check_account(self, key, value):
        if key in self.accounts and not 0<=value<=2**53-1:
            raise ValueError(f'{key}: invalid account balance')

    def check_state(self,state):
        for key in self.accounts:
            if key not in state:
                raise ValueError(f'{key}: missing account balance')
            self.check_account(key, state[key])
        for k,spec in self.fields.items():
            spec.check(k,state[k])

    def check(self,s):
        rt=s.runtime
        state=rt.initial_state
        actors=set(s.actors)
        if bool(self.institutions) != bool(self.institution_digest):
            raise ValueError("incomplete institution declaration")
        if self.institutions:
            if (self.exchanges or self.transfers or self.commitments or self.processes
                    or rt.effects or rt.initial_distribution.keys() & self.protected_fields()):
                raise ValueError("institution accounts require an exclusive settlement path")
            inst = self.institutions
            if any(state.get(k) != v for k,v in inst.initial().items()):
                raise ValueError("invalid institution opening state")
            owned = {}
            for role in actors:
                for aid in s.actor_actions(role):
                    owned.setdefault(aid,set()).add(role)
            inst.validate_world(actors,owned,s.rounds*len(rt.phases),state)
            if any(k.startswith('s') and k[1:].partition('r')[0].isdigit()
                   and k.partition('r')[2].isdigit() and k not in self.accounts for k in state):
                raise ValueError("unregistered institution asset")
            for k,account in self.accounts.items():
                if k.startswith("escrow_"):
                    if k[7:] not in inst.obligations:
                        raise ValueError("undeclared escrow")
                    item = inst.obligations[k[7:]]
                    if (item.source,item.asset)!=(account.owner,account.asset):
                        raise ValueError("invalid escrow owner")
                elif k != account.asset + account.owner:
                    raise ValueError("noncanonical asset account")
            if not set(k for k in inst.initial() if k.startswith("escrow_")) <= self.accounts.keys():
                raise ValueError("missing escrow")
        nodes=actors|self.entities.keys()
        actions={a.id for a in s.action_pool() if not a.silent}
        if set(self.shared_expression)-actors:
            raise ValueError('shared_expression requires known speakers')
        out={a:sum(e.source==a for e in s.edges) for a in actors}
        if self.discovery=='opposed' and max(out.values())>2:
            raise ValueError('opposed discovery requires at most two receivers per sender')
        if self.discovery!='independent' and max(out.values())<2 or any(out[x]<2 for x in self.shared_expression):
            raise ValueError('joint signals need multiple receivers')
        if 'information' in self.networks:
            raise ValueError('information is the reserved physical network')
        if actors & self.entities.keys():
            raise ValueError('entity collides with seat')
        if self.fields.keys()-state.keys():
            raise ValueError('typed field requires initial_state')
        for key,field in self.fields.items():
            if (len(set(field.labels))!=len(field.labels)
                    or bool(field.labels)!=(field.kind in ('enum','ref'))
                    or field.kind=='ref' and set(field.labels)-nodes):
                raise ValueError(f'{key}: invalid labels or reference')
        self.check_state(state)
        for name,arcs in self.networks.items():
            seen=set()
            for edge in arcs:
                pair=edge.source,edge.target
                if set(pair)-nodes or pair in seen or edge.field and edge.field not in state:
                    raise ValueError(f'networks.{name}: unknown endpoint, weight or duplicate edge')
                seen.add(pair)
        for name,ids in self.families.items():
            if not ids or set(ids)-actions or len(ids)!=len(set(ids)):
                raise ValueError(f'families.{name}: invalid action list')
        for action,route in self.routes.items():
            if (action not in actions or not (route.network or route.colocated)
                    or route.network and route.network not in self.networks):
                raise ValueError('unknown route or action')
            if route.colocated and not (rt.social and rt.social.positions):
                raise ValueError('colocated routing requires positions')
        if self.transit and (not rt.social or self.transit.keys()-rt.social.positions.keys()):
            raise ValueError('transit requires owner positions')
        for actor,keys in self.objectives.items():
            if actor not in actors or not keys or set(keys)-state.keys() or len(set(keys))!=len(keys):
                raise ValueError('invalid objective vector')
        for name,est in self.estimates.items():
            if (est.owner not in actors or est.source not in actors or est.owner==est.source
                    or set(est.evidence)-{'⊥',*map(str,range(s.signal_count))}):
                raise ValueError(f'estimates.{name}: invalid owner, sender or evidence')
        writes=set().union(*(r.add.keys()|r.set_state.keys() for r in rt.effects))
        stocks=set()
        policies={}
        claims=set()
        for r in self.transfers:
            if (r.action not in actions or r.actor and (r.actor not in actors or
                    r.action not in s.actor_actions(r.actor)) or r.source==r.target
                    or {r.source,r.target,*r.when}-state.keys() or min(state[r.source],state[r.target])<0):
                raise ValueError('invalid transfer')
            if (policies.setdefault(r.source,r.allocation)!=r.allocation
                    or r.allocation=='proportional' and r.priority):
                raise ValueError('conflicting allocation policy')
            for actor in actors:
                if (not r.actor or actor==r.actor) and r.action in s.actor_actions(actor):
                    key=actor,r.action,r.source,r.target
                    if key in claims:
                        raise ValueError('duplicate transfer')
                    claims.add(key)
            stocks.update((r.source,r.target))
        if self.accounts.keys() & (stocks | set(rt.continuation.values())):
            raise ValueError('exchange account conflicts with transfer or continuation')
        for key, account in self.accounts.items():
            if account.owner not in actors or (key in self.fields and self.fields[key].kind!='number'):
                raise ValueError(f'{key}: account requires a seat and numeric stock')
        reserved=stocks | self.accounts.keys()
        used = {(actor,aid):None for actor,aid,_,_ in claims}
        lottery_keys = [e.lottery_key for e in self.exchanges.values() if e.lottery_key]
        if len(lottery_keys)!=len(set(lottery_keys)):
            raise ValueError("duplicate exchange lottery key")
        for name, exchange in self.exchanges.items():
            if key:=exchange.completed:
                if key in reserved or state.get(key)!=0 or key in rt.continuation.values():
                    raise ValueError(f'{name}: completed requires its own zero-initialized field')
                if key in self.fields:
                    self.fields[key].check(key,1)
                reserved.add(key)
            if exchange.consent.keys() & exchange.previous.keys():
                raise ValueError(f'{name}: duplicate consenting actor')
            authorization = exchange.consent | exchange.previous
            for actor, aid in authorization.items():
                scope = (exchange.exclusive_group, actor in exchange.previous)
                if (actor not in actors or aid not in actions or aid not in s.actor_actions(actor)
                        or ((actor,aid) in used and
                            (not exchange.exclusive_group or used[actor,aid]!=scope))):
                    raise ValueError(f'{name}: consent requires a distinct owned work action or same-group same-step authorization')
                used[actor,aid] = scope
            for leg in exchange.legs:
                src, dst = self.accounts.get(leg.source), self.accounts.get(leg.target)
                if (not src or not dst or leg.source==leg.target or src.asset!=dst.asset
                        or src.owner not in authorization):
                    raise ValueError(f'{name}: invalid asset, account or missing owner consent')
        self.prepare_draws(s)
        if self.commitments:
            self.check_commitments(s,actions,{aid for _,aid in used})
        for p in self.processes:
            adds=p.success_add.keys() | p.failure_add.keys() | p.cancel_add.keys()
            if not (p.success or p.success_add) or (p.cancel_add and not p.cancel):
                raise ValueError('process needs a success effect and an action for cancellation')
            if (adds & (p.success.keys() | p.failure.keys()) or
                    p.timer in rt.continuation.values() or
                    (adds | p.at_least.keys() | p.below.keys())-state.keys()):
                raise ValueError('invalid process fields or conflicting assignments')
            writes.update(adds)
            if (p.start not in actions or p.cancel and (p.cancel not in actions or p.cancel==p.start)
                    or state.get(p.timer)!=0 or p.timer in reserved
                    or (p.require.keys()|p.success.keys()|p.failure.keys())-state.keys()):
                raise ValueError('invalid process trigger, timer or state')
            reserved.add(p.timer)
            writes.update(p.success)
            writes.update(p.failure)
        if common:=reserved & (writes|rt.imports.keys()):
            raise ValueError(f'conflicting writes to reserved field {sorted(common)}')


    def check_commitments(self,s,actions,used):
        rt = s.runtime
        if rt.memory_window is not None or rt.parser!='passthrough':
            raise ValueError('commitments require full memory and passthrough')
        pool = {a.id:a for a in s.action_pool()}
        owned = {k:set(s.actor_actions(k)) for k in s.actors}
        used.update(rt.speech_actions or ())
        if rt.social:
            used.update(rt.social.requests)
        for name,r in self.commitments.items():
            src,dst = self.accounts.get(r.source), self.accounts.get(r.target)
            if not src or not dst or src.owner==dst.owner or src.asset!=dst.asset:
                raise ValueError(f'{name}: commitment needs distinct owners of the same asset')
            if (not (r.pay or r.claim) or (r.wait or r.reply)>r.reply or
                    any(x>r.amount for x in (*r.pay.values(),*r.claim.values()))):
                raise ValueError(f'{name}: invalid commitment window or installment')
            a,b = dst.owner, src.owner
            for aid in r.actions():
                owner = a if r.requester_action(aid) else b
                if (aid in used or aid not in actions or pool[aid].max_per_step not in (None,1)
                        or {k for k,ids in owned.items() if aid in ids}!={owner}
                        or s.actors[owner].require_action):
                    raise ValueError(f'{name}: commitment needs dedicated single-use owned actions and idle')
                used.add(aid)
            cue = pool[r.request].signal
            if (cue is None or sum(pool[k].signal==cue for k in owned[a])!=1
                    or not any(e.source==a and e.target==b for e in s.edges)):
                raise ValueError(f'{name}: commitment request needs a unique sender signal and edge')


class Variant(Spec):
    id: Name
    cost: dict[Name,Positive] | None=None
    signal: int | None=Field(default=None,ge=0,strict=True)
    audience: list[Name] | None=None
    require: dict[Name,float]=Field(default_factory=dict)
    add: dict[Name,float]=Field(default_factory=dict)


class Family(Spec):
    targets: list[Name] | None=Field(default=None,min_length=1)
    owners: list[Name]=Field(min_length=1)
    cost: dict[Name,Positive]=Field(min_length=1)
    variants: list[Variant]=Field(min_length=1)
    mutex: bool=False


class Path(Spec):
    id: Name
    source: Name
    target: Name
    cost: dict[Name,Positive]=Field(min_length=1)
    duration: int=Field(default=1,ge=1,strict=True)
    signal: int | None=Field(default=None,ge=0,strict=True)
    travelers: list[Name] | None=None


class Space(Spec):
    places: list[Name]=Field(min_length=1)
    initial: dict[Name,Name]=Field(min_length=1)
    paths: list[Path]=Field(min_length=1)


FieldPattern = Annotated[str, Field(max_length=256)]
Signal = Annotated[int, Field(ge=0, strict=True)]


from .conditions import Condition


class PairFamily(Spec):
    condition: Condition | None = None
    owners: list[Name] = Field(min_length=1)
    targets: list[Name] = Field(min_length=1)
    cost: dict[Name, Positive] = Field(min_length=1, max_length=8)
    signal: Signal | dict[Name, Signal]
    public: bool = Field(default=False, strict=True)
    colocated: bool = Field(default=False, strict=True)
    received: Name | None = None
    answers: list[Name] = Field(default_factory=list, max_length=16)
    within: int | None = Field(default=None, ge=1, strict=True)
    remaining: int = Field(default=1, ge=1, strict=True)
    at_least: dict[FieldPattern, float] = Field(default_factory=dict, max_length=16)
    below: dict[FieldPattern, float] = Field(default_factory=dict, max_length=16)
    add: dict[FieldPattern, float] = Field(default_factory=dict, max_length=16)
    set_state: dict[FieldPattern, float] = Field(default_factory=dict, max_length=16)
    max_per_step: int | None = Field(default=None, ge=1, strict=True)
    mutex: bool = False

    def code(self, target):
        return self.signal[target] if self.public else self.signal


class Blueprint(Spec):
    pairs: dict[Name, PairFamily] = Field(default_factory=dict)
    actions: dict[Name,Family]=Field(default_factory=dict)
    space: Space | None=None

def expand(raw, protected=None, pair_signals=None):
    """Lower finite variants and directed travel to normal actions before validation."""
    if not isinstance(raw,dict) or 'blueprint' not in raw:
        return raw
    from copy import deepcopy
    doc=deepcopy(raw)
    bp=Blueprint.model_validate(doc.pop('blueprint'))
    rt=doc.setdefault('runtime',{})
    if not isinstance(rt,dict):
        raise ValueError('blueprint requires a runtime mapping')
    sys=rt.setdefault('systems',{})
    actors=doc.get('actors',{})
    actions=doc.setdefault('actions',[])
    if not isinstance(sys,dict) or not isinstance(actors,dict) or not isinstance(actions,list):
        raise ValueError('blueprint requires actors, runtime and action declarations')
    def put(group,key,value):
        if key in group:
            raise ValueError(f'blueprint collides with {key}')
        group[key]=value

    for seat in actors.values():
        if not isinstance(seat,dict):
            raise ValueError('invalid blueprint owner')
        if seat.get('actions') is not None and not isinstance(seat['actions'],list):
            raise ValueError('expected a list of actions')
        if seat.get('actions') is None:
            seat['actions']=[a['id'] for a in actions if isinstance(a,dict) and 'id' in a]
    entries=0
    def action(family,aid,owners,cost,signal):
        nonlocal entries
        entries+=len(owners)
        if entries>32768 or len(aid)>32 or len(actions)>=4096 or set(owners)-actors.keys() or len(set(owners))!=len(owners):
            raise ValueError(f'blueprint.{family}: invalid owner, long ID or excessive expansion')
        for key in owners:
            actors[key]['actions'].append(aid)
        actions.append(dict(id=aid,cost=cost,signal=signal))
        sys.setdefault('families',{}).setdefault(family,[]).append(aid)
    for name,f in bp.actions.items():
        variants=f.variants
        if f.targets is not None:
            # A targeted action has exactly one sender and one receiver.
            edges={(e.get('source'),e.get('target')) for e in doc.get('edges',[]) if isinstance(e,dict)}
            if (len(f.owners)!=1 or len(set(f.targets))!=len(f.targets)
                    or any(t==f.owners[0] or (f.owners[0],t) not in edges for t in f.targets)
                    or any(v.audience is not None for v in variants)):
                raise ValueError(f'blueprint.{name}.targets requires one owner, distinct outgoing neighbors and no audience')
            variants=(v.model_copy(update={'id':f'{target}_{v.id}','audience':[target]})
                      for target in f.targets for v in f.variants)
        for v in variants:
            aid=f'{name}_{v.id}'
            if any(x.get('id')==aid for x in actions if isinstance(x,dict)):
                raise ValueError(f'blueprint action ID collision: {aid}')
            action(name,aid,f.owners,v.cost if v.cost is not None else f.cost,v.signal)
            if v.audience is not None:
                if set(v.audience)-actors.keys():
                    raise ValueError(f'{aid}: unknown audience')
                put(rt.setdefault('groups',{}),aid,list(dict.fromkeys(f.owners+v.audience)))
                put(rt.setdefault('channels',{}),aid,[aid])
            if v.require:
                put(rt.setdefault('availability',{}),aid,dict(at_least=v.require))
            if v.add:
                rt.setdefault('effects',[]).append(dict(actions=[aid],add=v.add,per_event=True))
        if f.mutex:
            rt.setdefault('mutex',[]).append(sys['families'][name])
    if space:=bp.space:
        if (len(set(space.places))!=len(space.places) or space.initial.keys()-actors.keys()
                or set(space.initial.values())-set(space.places) or 'travel_slot' in rt.get('renewable',())):
            raise ValueError('space: invalid places, origins or reserved travel_slot')
        if len(space.places)*len(space.initial)>32768 or len(space.paths)*len(space.initial)>65536:
            raise ValueError('space expansion exceeds workspace')
        for place in space.places:
            put(sys.setdefault('entities',{}),place,'place')
        rt.setdefault('renewable',[]).append('travel_slot')
        for who,origin in space.initial.items():
            key=f'loc_{who}'
            seat=actors[who]
            if not isinstance(seat.get('budget'),dict):
                raise ValueError('space needs named owner budgets')
            put(seat['budget'],'travel_slot',1)
            put(rt.setdefault('initial_state',{}),key,space.places.index(origin))
            put(rt.setdefault('social',{}).setdefault('positions',{}),who,key)
            rt.setdefault('visible_fields',{}).setdefault(who,[]).append(key)
            put(sys.setdefault('transit',{}),who,len(space.places))
            put(sys.setdefault('fields',{}),key,dict(kind='enum',labels=space.places+['in_transit']))
            for path in space.paths:
                if path.travelers is not None and who not in path.travelers:
                    continue
                if 'travel_slot' in path.cost:
                    raise ValueError('reserved travel_slot')
                aid=f'{who}_{path.id}'
                action('travel',aid,[who],dict(path.cost,travel_slot=1),path.signal)
                src,dst=space.places.index(path.source),space.places.index(path.target)
                put(rt.setdefault('availability',{}),aid,dict(at_least={key:src},below={key:src+1},
                                                               remaining=path.duration+int(path.duration>1)))
                effects=rt.setdefault('effects',[])
                if path.duration>1:
                    effects.append(dict(actions=[aid],set_state={key:len(space.places)}))
                effects.append(dict(actions=[aid],set_state={key:dst},
                                    delay=path.duration if path.duration>1 else 0))
        for path in space.paths:
            if path.travelers is not None and (not path.travelers or set(path.travelers)-space.initial.keys()):
                raise ValueError('unknown traveler')
            if path.source==path.target:
                raise ValueError('identical path endpoints')
    if bp.pairs:
        from .pairs import lower_pairs
        lower_pairs(doc, bp.pairs, action, put, protected)
        if pair_signals is not None:
            for family in bp.pairs.values():
                pair_signals.update(family.signal.values() if family.public else [family.signal])
    return doc
