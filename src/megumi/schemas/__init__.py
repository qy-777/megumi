"""Versioned public contracts for template simulations."""
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, model_validator, field_validator, BeforeValidator

Prob = Annotated[float, Field(ge=0, le=1)]
Key = Annotated[str, Field(pattern=r'^[a-zA-Z][a-zA-Z0-9_]{0,31}$')]
Budget = Annotated[int, Field(ge=1, le=100)]


def _stochastic_rows(value):
    """Accept a square row-stochastic matrix as plain YAML lists."""
    if value is None:
        return None
    rows = tuple(tuple(float(x) for x in row) for row in value)
    if len(rows) < 2 or any(len(row) != len(rows) for row in rows):
        raise ValueError('expected a square matrix')
    if any(abs(sum(row)-1) > 1e-6 for row in rows):
        raise ValueError('matrix rows must sum to one')
    return rows


Matrix = Annotated[tuple[tuple[Prob,...], ...], BeforeValidator(_stochastic_rows)]


class Model(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)


from .conditions import Condition, Observed, Symbol
Amount = Annotated[int, Field(ge=0, le=200)]


Resources = Annotated[dict[Key, Annotated[float, Field(ge=0,allow_inf_nan=False)]], Field(min_length=1)]


class Action(Model):
    id: Key
    cost: tuple[Amount,Amount] | Resources
    max_per_step: int | None = Field(default=None, ge=1, strict=True)
    idle: bool = False

    @property
    def silent(self):
        values=self.cost.values() if isinstance(self.cost,dict) else self.cost
        return self.max_per_step is None and not any(values) and self.signal is None and not self.verify
    signal: int | None = Field(default=None,ge=0,strict=True)
    verify: bool = False


class Theory(Model):
    """Full MEGUMI interference parameters. Defaults reproduce the classic kernel."""
    matrices: tuple[Matrix,Matrix,Matrix] | None = None  # M_out, M_base, M_in
    noise_prior: tuple[Prob, ...] | None = None
    meta_fp: Prob = 0                 # 虚警：未发现也产生记录
    source_attrition: Prob = 0        # M_src_attr：来源错归
    joint_det_corr: Prob = 0          # 联合发现相关性
    silence_as_neg: bool = False      # 沉默解释为否定
    memory_window: int = Field(default=0, ge=0, le=24)
    open_exit: bool = False           # 资源耗尽后提前退出
    time_weight: Prob = 0             # 计分中的时间/精力代价权重（教学版均衡求解器）


class Goal(Model):
    id: Key
    prompt: str = Field(max_length=1000)
    payoff_state: Key | None = None


class Reaction(Model):
    budget_min: dict[Key, Annotated[float, Field(ge=0)]] = Field(default_factory=dict)
    estimate_min: dict[Key,float]=Field(default_factory=dict)
    sender: Key | None = None
    signals: list[Symbol] = Field(default_factory=list)
    when: dict[Key,float] = Field(default_factory=dict)
    choose: dict[Key,Prob]


class Actor(Model):
    require_action: bool = False
    reactions: list[Reaction] = Field(default_factory=list,max_length=32)
    stable_actor_id: Key | None = None
    scoring_role: Literal['player','observer','environment']='player'
    hidden_objectives: list[Goal] = Field(default_factory=list,max_length=64)
    persona: str = Field(default='', max_length=800)
    policy: dict[Symbol,dict[Key,Prob]] = Field(default_factory=dict)
    # A_i: either a subset of canonical action ids, or new Action definitions.
    actions: list[Key | Action] | None = None
    budget: Amount | Resources
    send: Prob = 0
    distortion: Prob = 0
    attention: Amount | None = None
    verify_scale: Prob = 1
    expression: Prob | None = None
    emission: Literal['standard','identity'] = 'standard'
    decoding: Prob | None = None
    reception: Literal['standard','identity','faithful'] = 'standard'

    presence: Prob = 1
    variable_noise: bool = False
    react_contact: Prob = 0
    contact_only: bool = False
    anticipate: Prob = 0
    worry: Prob = 0
    recheck: Prob = 0

    def bypasses(self, layer):
        return self.reception=='faithful' or (self.reception=='identity' and layer=='in')

    @field_validator('policy',mode='before')
    @classmethod
    def normalize_symbols(cls,rules):
        if isinstance(rules,dict):
            return {str(key):value for key,value in rules.items()}
        return rules


class Edge(Model):
    source: Key
    target: Key
    detection: Prob
    disclosure: Prob = 1
    noise: tuple[Prob | None, Prob | None, Prob | None] | None = None
    matrices: tuple[Matrix | None, Matrix | None, Matrix | None] | None = None

    # Layer, source, destination and an integer percentage. Unlisted rows are identity.
    shifts: tuple[tuple[Annotated[int, Field(strict=True)], ...], ...] = Field(
        default=(), max_length=32768, exclude_if=lambda x: not x)

    def channel_key(self, actors):
        """Within one world and controls snapshot, these determine all three layers."""
        source, target = actors[self.source], actors[self.target]
        return (source.expression, source.emission, source.variable_noise, target.decoding, target.reception, target.contact_only,
                self.disclosure, self.noise, self.matrices, self.shifts)


class Controls(Model):
    visibility: Prob = 1
    verification: Prob = 0
    audit: Prob = 0
    reach: Prob = 1
    friction: Prob = 0
    suspicion: Prob = 0


class Phase(Model):
    id: Key
    active: list[Key]  # empty phase preserves time coordinates after seat pruning
    defer: dict[Key, Annotated[int, Field(ge=0,strict=True)]] = Field(default_factory=dict,
        description="Defer these actions during this phase, except on the specified one-based step (0 means no exception). Never grants legality.")


class Probe(Model):
    metric: Literal['brier','log_loss','mae']
    state: Key
    classes: int = Field(default=2,ge=2,le=64)


from megumi.schemas.continuation import Bounds, ContinuationLink


class OutcomeRule(Model):
    per_event: bool=False
    actions: list[Key] = Field(default_factory=list,max_length=16)
    at_least: dict[Key,float] = Field(default_factory=dict)
    below: dict[Key,float] = Field(default_factory=dict)
    add: dict[Key,float] = Field(default_factory=dict,max_length=16)
    set_state: dict[Key,float] = Field(default_factory=dict,max_length=16)
    delay: int = Field(default=0,ge=0,le=2**53-1,strict=True)


class Availability(Model):
    condition: Condition | None = None
    received: Observed | None = None
    at_least: dict[Key,float] = Field(default_factory=dict)
    below: dict[Key,float] = Field(default_factory=dict)
    remaining: int = Field(default=1,ge=1,strict=True)


class ChannelModifier(Model):
    """A one-step-lagged distortion, independent of detection and disclosure."""
    target: Key
    layer: Literal['out','base','in']
    peer: Key | None = None
    when: dict[Key,float] = Field(min_length=1)
    fidelity_scale: Prob
    # Optional relative weights for newly misread symbols, excluding the input.
    weights: list[Prob] | None = None

    def matches(self, sender, receiver):
        owner,other=(receiver,sender) if self.layer=='in' else (sender,receiver)
        return self.target==owner and self.peer in (None,other)


class Encounter(Model):
    require: list[Key] = Field(min_length=1)
    private: bool = False


class FollowUp(Model):
    sender: Key
    within: int = Field(ge=1)
    answers: list[int] = Field(min_length=1)
    partial: list[int] = Field(default_factory=list)


class SocialRules(Model):
    positions: dict[Key,Key] = Field(default_factory=dict)
    meetings: dict[Key,Encounter] = Field(default_factory=dict)
    requests: dict[Key,FollowUp] = Field(default_factory=dict)


from megumi.schemas.structures import Systems, expand


from .initial import INITIAL_BYTES, Factor, validate_factors


from .joint import Joint


class RuntimeOptions(Model):
    joint: Joint | None = None
    initial_distribution: dict[Key, Factor] = Field(default_factory=dict)
    systems: Systems | None = None
    compact_plans: bool = False
    bounded: bool = Field(default=False, strict=True, exclude_if=lambda x: not x)
    social: SocialRules | None = None
    channel_modifiers: list[ChannelModifier] = Field(default_factory=list,max_length=64)
    observed_routes: dict[Key,Key] = Field(default_factory=dict)
    visible_fields: dict[Key,list[Key]] = Field(default_factory=dict)
    visible_equal: dict[Key,dict[Key,tuple[Key,float]]] = Field(default_factory=dict)
    availability: dict[Key,Availability] = Field(default_factory=dict)
    effects: list[OutcomeRule] = Field(default_factory=list,max_length=4096)
    renewable: list[Key] = Field(default_factory=list)
    cycle_renewable: list[Key] = Field(default_factory=list, description=(
        "Resource axes shared across phases and restored to each actor's initial allowance "
        "only on entry to another logical round. Disjoint from renewable."))
    contact_traces: dict[Key,list[Key]] = Field(default_factory=dict)
    payoffs: dict[Key,Key] = Field(default_factory=dict)
    exports: list[Key] = Field(default_factory=list,max_length=128)
    imports: dict[Key,Bounds] = Field(default_factory=dict,max_length=128)
    links: list[ContinuationLink] = Field(default_factory=list,max_length=32)

    mutex: list[list[Key]] = Field(default_factory=list)
    memory_window: int | None = Field(default=None,ge=0,le=24)
    summary: Literal['counts'] | None = None
    execution_noise: Prob = 0
    phases: list[Phase] = Field(default_factory=list)
    belief_probe: dict[Key,Probe] = Field(default_factory=dict,max_length=16)
    dialogue: bool = False
    speech_actions: list[Key] | None = Field(default=None, min_length=1)
    parser: Literal['passthrough','rules','hook','model'] = 'passthrough'
    rules: dict[str,Key] = Field(default_factory=dict,max_length=64)
    groups: dict[Key,list[Key]] = Field(default_factory=dict)
    channels: dict[Key,list[Key]] = Field(default_factory=dict)
    observation: list[Literal['resources','objective','channel']] = Field(default_factory=list)
    continuation: dict[Key,Key] = Field(default_factory=dict)
    initial_state: dict[Key,float] = Field(default_factory=dict,json_schema_extra={'x-compact-json-bytes':INITIAL_BYTES})
    calls: int = Field(default=64,ge=0,le=512)
    tokens: int = Field(default=64000,ge=0,le=1000000)


class ScenarioTemplate(Model):
    _pair_signals: frozenset = PrivateAttr(default_factory=frozenset)
    _pair_receivers: frozenset = PrivateAttr(default_factory=frozenset)

    @model_validator(mode='wrap')
    @classmethod
    def blueprint(cls,data,handler):
        protected = set()
        signals = set()
        result = handler(expand(data, protected, signals))
        if signals:
            result._pair_signals = frozenset(signals)
        if protected:
            result._pair_receivers = frozenset(protected)
        return result

    runtime: RuntimeOptions | None = None
    actions: list[Action] = Field(default_factory=list)

    def sparse_eligible(self, controls=None):
        from .channels import sparse_eligible
        return sparse_eligible(self,controls)

    def shared_identity(self, controls=None):
        """Sufficient proof before matrix allocation. Discovery stays independent."""
        c = controls or self.controls
        return bool(self.edges and c.visibility==1 and self.noise==(1,1,1)
                    and not self.theory.matrices and not self.theory.noise_prior
                    and not (self.runtime and self.runtime.channel_modifiers)
                    and all(e.disclosure==1 and not e.noise and not e.matrices and not e.shifts for e in self.edges)
                    and all(a.expression in (None,1) and a.decoding in (None,1)
                            and not a.contact_only and not a.distortion
                            and not (a.variable_noise and c.friction)
                            for a in self.actors.values()))

    def repertoire(self):
        return self.actions or [
            Action(id='send', cost=(self.send_cost,1),signal=1),
            Action(id='check', cost=(self.send_cost+self.check_cost,3),signal=1,verify=True),
            Action(id='idle', cost=(0,0),signal=None)]

    def action_pool(self):
        """Canonical actions plus any role-specific Action definitions."""
        pool=list(self.repertoire())
        known={a.id:a for a in pool}
        for name,actor in self.actors.items():
            for index,entry in enumerate(actor.actions or []):
                if not isinstance(entry,Action):
                    continue
                if entry.id in known:
                    if entry != known[entry.id]:
                        raise ValueError(f'actors.{name}.actions[{index}]: conflicting definition of {entry.id}')
                else:
                    pool.append(entry)
                    known[entry.id]=entry
        return pool

    def actor_actions(self,who):
        """The action space A_i; omitting it keeps the full pool (backward compatible)."""
        declared=self.actors[who].actions
        if declared is None:
            return [a.id for a in self.action_pool()]
        return [x if isinstance(x,str) else x.id for x in declared]

    @staticmethod
    def action_id(x):
        return x if isinstance(x,str) else x.id
    rounds: int = Field(ge=1)
    signal_count: int = Field(default=2,ge=2,strict=True)
    actors: dict[Key, Actor] = Field(min_length=1)
    edges: list[Edge] = Field(default_factory=list)
    noise: tuple[Prob, Prob, Prob] = (1,1,1)
    controls: Controls = Field(default_factory=Controls)
    check_cost: Budget = 2
    send_cost: Budget = 1
    false_cost: float = Field(default=2, ge=0, le=10)
    theory: Theory = Field(default_factory=Theory)

    @model_validator(mode='after')
    def graph(self):
        stable=[a.stable_actor_id or n for n,a in self.actors.items()]
        if len(set(stable))!=len(stable):
            raise ValueError('duplicate stable_actor_id')
        if self.runtime:
            ids=[link.id for link in self.runtime.links]
            if len(set(ids))!=len(ids):
                raise ValueError('duplicate continuation link')
            for link in self.runtime.links:
                if set(link.back or {})-self.runtime.imports.keys():
                    raise ValueError('undeclared return target')
                if any(rule.source not in self.runtime.exports for rule in link.enter.values()):
                    raise ValueError('undeclared export')
        phases=self.runtime.phases if self.runtime else []
        if len({p.id for p in phases})!=len(phases) or any(
                set(p.active)-self.actors.keys() or len(set(p.active))!=len(p.active) for p in phases):
            raise ValueError('invalid phases')
        pool=self.action_pool()
        if self.runtime:
            if any(set(g)-self.actors.keys() for g in self.runtime.groups.values()):
                raise ValueError('unknown runtime group member')
            if self.runtime.parser!='passthrough' and not self.runtime.dialogue:
                raise ValueError('parser requires dialogue')
            if self.runtime.rules and self.runtime.parser!='rules':
                raise ValueError('runtime.rules requires rules parser')
        if any(a.signal is not None and a.signal >= self.signal_count for a in pool):
            raise ValueError('action signal outside signal_count')
        for edge in self.edges:
            if not edge.shifts:
                continue
            if not (self.runtime and self.runtime.bounded) or edge.matrices or edge.noise:
                raise ValueError('edge shifts require bounded runtime without edge noise or matrices')
            seen = set()
            for row in edge.shifts:
                if len(row)!=4:
                    raise ValueError('expected [layer, source, destination, percent]')
                layer, source, dest, percent = row
                if (layer not in range(3) or not 0<=source<self.signal_count
                        or not 0<=dest<self.signal_count or source==dest or not 1<=percent<=100
                        or (layer,source) in seen):
                    raise ValueError('invalid or duplicate edge shift')
                seen.add((layer,source))
        prior=self.theory.noise_prior
        if prior is not None and (self.theory.matrices or len(prior)!=self.signal_count or abs(sum(prior)-1)>1e-9):
            raise ValueError('noise_prior needs a distribution over signal_count symbols without theory.matrices')
        for layers in [self.theory.matrices,*(e.matrices for e in self.edges)]:
            if layers and any(m and len(m)!=self.signal_count for m in layers):
                raise ValueError('matrix width must equal signal_count')
        if self.signal_count**2*max(1,len(self.edges))*3 > 6000000:
            raise ValueError('channel table too large to materialize')
        named=any(isinstance(a.budget,dict) for a in self.actors.values()) or any(
            isinstance(a.cost,dict) for a in pool)
        if named and self.runtime is None:
            self.runtime=RuntimeOptions()
        for a in pool:
            values=a.cost.values() if isinstance(a.cost,dict) else a.cost
            if a.idle and not a.silent:
                raise ValueError(f'{a.id}: idle must be silent and free')
            if a.max_per_step is None and not any(values) and not (a.silent and (a.id=='idle' or a.idle or not named)):
                raise ValueError(f'{a.id}: positive resource cost required except explicit idle')
        free=next((a.id for a in pool if a.silent),None)
        if free is None:
            free='idle'
            while any(a.id==free for a in pool):
                free+='_'
            self.actions.append(Action(id=free,cost=(0,0),signal=None))
            pool=self.action_pool()
        for who,actor in self.actors.items():
            if actor.actions is not None and not any(a.id in self.actor_actions(who)
                    and a.silent for a in pool):
                actor.actions.append(free)
        actions=self.repertoire()
        ids={x.id for x in pool}
        paid={x.id for x in pool if not x.silent}
        for phase in phases:
            if phase.defer.keys()-paid or any(step>len(phases)*self.rounds for step in phase.defer.values()):
                raise ValueError("invalid phase deferral: expected non-idle actions and steps within the horizon")
        if len(ids)!=len(pool) or not any(x.silent for x in pool):
            raise ValueError('actions need unique ids and a free silent action')
        if len(actions)!=len({x.id for x in actions}):
            raise ValueError('duplicate action id')
        rt=self.runtime
        if rt:
            if rt.cycle_renewable:
                cycle = set(rt.cycle_renewable)
                axes = {key for actor in self.actors.values() for key in
                        (actor.budget if isinstance(actor.budget,dict) else ('time','attention'))}
                if len(cycle)!=len(rt.cycle_renewable) or cycle.intersection(rt.renewable):
                    raise ValueError('cycle_renewable must be unique and disjoint from renewable')
                if cycle-axes:
                    raise ValueError(f'cycle_renewable requires actor budget axes: {sorted(cycle-axes)}')
            work_ids = {a.id for a in pool if not a.silent}
            owned = {name:set(self.actor_actions(name)) for name in self.actors}
            if rt.systems:
                rt.systems.check(self)
            if rt.speech_actions:
                if not rt.dialogue or rt.parser!='passthrough' or rt.rules:
                    raise ValueError('speech_actions require passthrough dialogue without parser rules')
                speech = set(rt.speech_actions)
                if len(speech)!=len(rt.speech_actions) or speech-{a.id for a in pool if a.signal is not None}:
                    raise ValueError('speech_actions require distinct actions with a signal')
                if rt.systems:
                    authorizations = {r.action for r in rt.systems.transfers}
                    for exchange in rt.systems.exchanges.values():
                        authorizations.update(exchange.consent.values())
                        authorizations.update(exchange.previous.values())
                    if speech & authorizations:
                        raise ValueError('speech_actions must be separate from transfer and exchange authorizations')
            validate_factors(self)
            if rt.observed_routes.keys()-rt.groups.keys():
                raise ValueError('unknown observation group')
            if rt.visible_fields.keys()-self.actors.keys() or any(
                    set(keys)-rt.initial_state.keys() for keys in rt.visible_fields.values()):
                raise ValueError('unknown seat or visible state field')
            for who,flags in rt.visible_equal.items():
                if (who not in rt.visible_fields or len(flags)>128 or flags.keys() & rt.initial_state.keys()
                        or any(k not in rt.visible_fields[who] for k,_ in flags.values())):
                    raise ValueError('visible_equal requires projected sources, fresh labels and <=128 flags per seat')
            for rule in rt.channel_modifiers:
                if not any(rule.matches(e.source,e.target) for e in self.edges):
                    raise ValueError('channel_modifiers requires a matching directed edge')
                if rule.when.keys()-rt.initial_state.keys():
                    raise ValueError('channel_modifiers requires declared state')
                if rule.weights is not None and (len(rule.weights)!=self.signal_count or
                        sum(x>0 for x in rule.weights)<2):
                    raise ValueError('channel_modifiers.weights needs one weight per symbol and two positive entries')
            if rt.social:
                social=rt.social
                for who,field in social.positions.items():
                    if who not in self.actors or field not in rt.visible_fields.get(who,()):
                        raise ValueError('social positions require owner-visible location fields')
                for action in social.meetings.keys() | social.requests.keys():
                    owners={k for k in self.actors if action in owned[k]}
                    if not owners or action not in work_ids:
                        raise ValueError('social rules require a non-idle action with an owner')
                    if action in social.meetings:
                        need=set(social.meetings[action].require)
                        if owners & need or (owners | need) - social.positions.keys():
                            raise ValueError('social meetings require distinct participants with positions')
                    if action in social.requests:
                        q=social.requests[action]
                        if (q.sender not in self.actors or q.sender in owners or set(q.answers)&set(q.partial)
                                or any(x<0 or x>=self.signal_count for x in q.answers+q.partial)):
                            raise ValueError('social requests need a peer and disjoint visible reply symbols')
            for action,gate in rt.availability.items():
                if action not in work_ids:
                    raise ValueError('availability requires a known non-idle action')
                nodes=list(gate.condition.nodes()) if gate.condition else []
                if len(nodes)>128:
                    raise ValueError('condition exceeds 128 nodes')
                for node in [gate,*nodes]:
                    if node.received:
                        cue=node.received
                        if (cue.sender not in self.actors or any(x=='∅' or
                                x.isdecimal() and int(x)>=self.signal_count for x in cue.symbols)):
                            raise ValueError('received requires an observed sender and delivered symbol')
                    keys=set(node.at_least or ()) | set(node.below or ())
                    if any(action in owned[name] and keys-set(rt.visible_fields.get(name,()))
                           for name in self.actors):
                        raise ValueError('availability cannot reveal a hidden field through the menu')
            for rule in rt.effects:
                if rule.per_event and (len(rule.actions)!=1 or rule.set_state or rule.delay):
                    raise ValueError('per_event needs one action and additive updates only')
                if set(rule.actions)-ids or not (rule.add or rule.set_state):
                    raise ValueError('effects need known actions and an update')
                if (rule.add.keys() | rule.set_state.keys() | rule.at_least.keys() | rule.below.keys()) - rt.initial_state.keys():
                    raise ValueError('effects reference undeclared state')
                if rule.delay and rule.add or rule.add.keys() & rule.set_state.keys():
                    raise ValueError('delay requires set_state only and updates must be disjoint')
            if rt.payoffs.keys()-self.actors.keys() or set(rt.payoffs.values())-rt.initial_state.keys():
                raise ValueError('invalid payoff reference')
            if rt.contact_traces.keys()-rt.channels.keys() or any(set(v)-self.actors.keys() for v in rt.contact_traces.values()):
                raise ValueError('trace needs a routed action and known observers')
        for who,actor in self.actors.items():
            own=set(self.actor_actions(who))
            if own-ids:
                raise ValueError(f'actors.{who}.actions: unknown action id')
            if actor.require_action and not any(a.id in own and not a.silent for a in pool):
                raise ValueError(f"actors.{who}: no required action")
            if not any(a.id in own and a.silent for a in pool):
                raise ValueError(f'actors.{who}.actions needs a free silent action')
            if actor.emission=='identity' and (actor.expression is not None or actor.variable_noise):
                raise ValueError(f'{who}: emission conflicts with expression or variable_noise')
            if actor.reception!='standard' and actor.decoding is not None:
                raise ValueError(f'{who}: decoding conflicts with explicit reception mode')
            for reaction in actor.reactions:
                axes = actor.budget.keys() if isinstance(actor.budget,dict) else {'time','attention'}
                if reaction.budget_min.keys()-axes:
                    raise ValueError(f'{who}: reaction requires own budget axes')
                if any(not rt or not rt.systems or k not in rt.systems.estimates
                       or rt.systems.estimates[k].owner!=who for k in reaction.estimate_min):
                    raise ValueError('reaction requires own estimate')
                if reaction.sender is not None and reaction.sender not in self.actors:
                    raise ValueError('unknown reaction sender')
                if bool(reaction.sender)!=bool(reaction.signals) or any(
                        x=='∅' or x.isdecimal() and int(x)>=self.signal_count for x in reaction.signals):
                    raise ValueError('reaction requires a sender and observed signals')
                if reaction.when.keys()-set(rt.visible_fields.get(who,()) if rt else ()):
                    raise ValueError('reaction requires visible state')
                if reaction.choose.keys()-own or abs(sum(reaction.choose.values())-1)>1e-6:
                    raise ValueError('reaction requires own actions with probabilities summing to 1')
            for symbol, weights in actor.policy.items():
                if symbol.isdecimal() and int(symbol)>=self.signal_count:
                    raise ValueError('policy outside signal_count')
                if weights.keys()-own or abs(sum(weights.values())-1)>1e-6:
                    raise ValueError(f'actors.{who}.policy.{symbol}: use actions in A_i and probabilities summing to 1')
        pairs = {(e.source, e.target) for e in self.edges}
        if len(pairs) != len(self.edges) or any(
            a == b or {a,b} - self.actors.keys() for a,b in pairs
        ):
            raise ValueError('edges must be unique directed actor pairs')
        if self.runtime and self.runtime.joint:
            joint = self.runtime.joint
            joint.check(self,pairs)
            if joint.draws or any(r.conflict_erasure for r in joint.decoders.values()):
                # Edge insertion order also feeds private event target tuples in V4.
                self.edges.sort(key=lambda edge: (edge.source,edge.target))
        return self
