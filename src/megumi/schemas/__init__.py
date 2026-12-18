"""Versioned public contracts for template simulations."""
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator, field_validator, BeforeValidator

Prob = Annotated[float, Field(ge=0, le=1)]
Key = Annotated[str, Field(pattern=r'^[a-zA-Z][a-zA-Z0-9_]{0,31}$')]
Budget = Annotated[int, Field(ge=1, le=100)]
METRICS = ('score', 'reserve', 'violation', 'alert')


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


Symbol = Annotated[str, Field(pattern=r'^(∅|⊥|0|[1-9][0-9]*)$')]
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
    decoding: Prob | None = None
    presence: Prob = 1
    variable_noise: bool = False
    react_contact: Prob = 0
    contact_only: bool = False
    anticipate: Prob = 0
    worry: Prob = 0
    recheck: Prob = 0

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
    delay: int = Field(default=0,ge=0,le=24,strict=True)


class Observed(Model):
    sender: Key
    symbols: list[Symbol] = Field(min_length=1)
    within: int = Field(ge=1,strict=True)


class Availability(Model):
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


from .initial import Factor, validate_factors


class RuntimeOptions(Model):
    initial_distribution: dict[Key, Factor] = Field(default_factory=dict)
    systems: Systems | None = None
    compact_plans: bool = False
    social: SocialRules | None = None
    channel_modifiers: list[ChannelModifier] = Field(default_factory=list,max_length=64)
    observed_routes: dict[Key,Key] = Field(default_factory=dict)
    visible_fields: dict[Key,list[Key]] = Field(default_factory=dict)
    availability: dict[Key,Availability] = Field(default_factory=dict)
    effects: list[OutcomeRule] = Field(default_factory=list,max_length=4096)
    renewable: list[Key] = Field(default_factory=list)
    contact_traces: dict[Key,list[Key]] = Field(default_factory=dict)
    payoffs: dict[Key,Key] = Field(default_factory=dict)
    save_slots: int = Field(default=1, ge=1, strict=True)
    allow_takeover: bool = Field(default=False,strict=True)
    allow_saves: bool = Field(default=False,strict=True)
    exports: list[Key] = Field(default_factory=list,max_length=128)
    imports: dict[Key,Bounds] = Field(default_factory=dict,max_length=128)
    links: list[ContinuationLink] = Field(default_factory=list,max_length=32)

    mutex: list[list[Key]] = Field(default_factory=list)
    memory_window: int | None = Field(default=None,ge=0,le=24)
    summary: Literal['counts'] | None = None
    execution_noise: Prob = 0
    phases: list[Phase] = Field(default_factory=list,max_length=12)
    belief_probe: dict[Key,Probe] = Field(default_factory=dict,max_length=16)
    dialogue: bool = False
    parser: Literal['passthrough','rules','hook','model'] = 'passthrough'
    rules: dict[str,Key] = Field(default_factory=dict,max_length=64)
    groups: dict[Key,list[Key]] = Field(default_factory=dict)
    channels: dict[Key,list[Key]] = Field(default_factory=dict)
    observation: list[Literal['resources','objective','channel']] = Field(default_factory=list)
    continuation: dict[Key,Key] = Field(default_factory=dict)
    initial_state: dict[Key,float] = Field(default_factory=dict)
    calls: int = Field(default=64,ge=0,le=512)
    tokens: int = Field(default=64000,ge=0,le=1000000)


class ScenarioTemplate(Model):
    @model_validator(mode='before')
    @classmethod
    def blueprint(cls,data):
        return expand(data)

    runtime: RuntimeOptions | None = None
    actions: list[Action] = Field(default_factory=list)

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
    focus: tuple[Key, Key] | None = None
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
        if self.runtime and not self.runtime.allow_saves and (
                self.runtime.save_slots!=1 or self.runtime.allow_takeover):
            raise ValueError('save options require runtime.allow_saves')
        if self.runtime:
            if any(set(g)-self.actors.keys() for g in self.runtime.groups.values()):
                raise ValueError('unknown runtime group member')
            if self.runtime.parser!='passthrough' and not self.runtime.dialogue:
                raise ValueError('parser requires dialogue')
            if self.runtime.rules and self.runtime.parser!='rules':
                raise ValueError('runtime.rules requires rules parser')
        if any(a.signal is not None and a.signal >= self.signal_count for a in pool):
            raise ValueError('action signal outside signal_count')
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
        if len(ids)!=len(pool) or not any(x.silent for x in pool):
            raise ValueError('actions need unique ids and a free silent action')
        if len(actions)!=len({x.id for x in actions}):
            raise ValueError('duplicate action id')
        rt=self.runtime
        if rt:
            if rt.systems:
                rt.systems.check(self)
            if rt.initial_distribution:
                validate_factors(self)
            if rt.observed_routes.keys()-rt.groups.keys():
                raise ValueError('unknown observation group')
            if rt.visible_fields.keys()-self.actors.keys() or any(
                    set(keys)-rt.initial_state.keys() for keys in rt.visible_fields.values()):
                raise ValueError('unknown seat or visible state field')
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
                    owners={k for k in self.actors if action in self.actor_actions(k)}
                    if not owners or action not in {a.id for a in pool if not a.silent}:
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
                if action not in {a.id for a in pool if not a.silent}:
                    raise ValueError('availability requires a known non-idle action')
                if gate.received:
                    cue=gate.received
                    if (cue.sender not in self.actors or any(x=='∅' or
                            x.isdecimal() and int(x)>=self.signal_count for x in cue.symbols)):
                        raise ValueError('received requires an observed sender and delivered symbol')
                for name in self.actors:
                    if action in self.actor_actions(name) and (
                            gate.at_least.keys() | gate.below.keys()) - set(rt.visible_fields.get(name,())):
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
            for reaction in actor.reactions:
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
        if len(pairs) != len(self.edges) or (self.focus is not None and self.focus not in pairs) or any(
            a == b or {a,b} - self.actors.keys() for a,b in pairs
        ):
            raise ValueError('edges must be unique directed actor pairs including focus')
        return self


class Ending(Model):
    title: str
    metric: Literal['score','reserve','violation','alert']
    stat: Literal['mean','cvar10']
    below: float


class Theatre(Model):
    accent: str = Field(pattern=r'^#[a-fA-F0-9]{6}$')
    headings: tuple[str,str]
    tags: dict[Literal['flip','contact','miss','spent','clear','zero'],str]
    lines: dict[str,str]
    voices: dict[Key,dict[str,str]]
    endings: list[Ending] = Field(min_length=1,max_length=5)
    fallback: str
    highlight: Key
    presets: dict[str, Actor] = Field(min_length=1)


class Journey(Model):
    steps: tuple[str, str, str]
    round: int = Field(ge=1)
    source: Key
    slider: Key
    metric: Key
    narration: str
    prompt: str
    tradeoff: str
    reverse: str
    next: tuple[str, str]
    exits: tuple[str, str]


class OpeningNode(Model):
    label: str
    title: str
    text: str
    branches: list[str] = Field(default_factory=list)


class Onboarding(Model):
    headline: str
    subtitle: str
    cast_intro: dict[Key, str]
    icons: list[str]
    step1_title: str
    step1_chain: list[OpeningNode] = Field(min_length=2, max_length=3)
    step2_prompt: str
    slider: Key
    metric: Key
    compare: Key | None = None
    next: str


class TuneConfig(Model):
    """Author-approved safe knobs for the Tune mode. Never exposes matrices or YAML."""
    sliders: list[Key] = Field(default_factory=list)
    presets: bool = True
    ai: bool = True
    note: str = ''


class Narrative(Model):
    background: str = ''
    rounds: dict[int,str] = Field(default_factory=dict)
    contrast_card: bool = False


class PairPanel(Model):
    title: str
    keys: dict[Key,dict[Key,Key]]


TuningPath = Annotated[str,Field(pattern=r'^(controls\.[a-z_]+|actors\.\w+\.\w+|edges\.\d+\.(detection|disclosure|noise_scale\.[012])|theory\.\w+|noise\.[012]|check_cost|send_cost|false_cost|rounds)$')]


class Dial(Model):
    label: str
    path: TuningPath | Literal['active_seats'] | None = None
    kind: Literal['slider','switch','select','multi_select'] = 'slider'
    min: float = 0
    max: float = 1
    step: float = Field(default=0.01,gt=0)
    default: float
    options: list[str] = Field(default_factory=list,max_length=52)
    effects: dict[str,dict[TuningPath,float]] = Field(default_factory=dict)

    @model_validator(mode='after')
    def validate_options(self):
        if len(set(self.options))!=len(self.options) or any(not x for x in self.options):
            raise ValueError('duplicate or empty option')
        if self.kind=='multi_select':
            if self.path!='active_seats' or not 1<=len(self.options)<=52 or self.effects:
                raise ValueError('multi_select needs active_seats and actor ids')
        elif self.kind=='select':
            if (self.path is not None or len(self.options)<2 or
                    set(self.options)!=self.effects.keys()):
                raise ValueError('select needs one effects map per option')
        elif not self.path or self.path=='active_seats' or self.options or self.effects:
            raise ValueError('invalid scalar control')
        return self


class Tuning(Model):
    master_seed: int = Field(default=20261215,strict=True,ge=0,lt=2**64)
    controls: dict[Key,Dial]
    presets: dict[str,dict[Key,float]] = Field(default_factory=dict)


class ResultTitle(Model):
    title: str
    metric: Literal['score','internal_fraction','remaining']
    op: Literal['lt','gt','eq']
    value: float


Asset = Annotated[str,Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_-]{0,48}\.(?:jpg|png|webp)$")]


class SceneEnd(Model):
    title: str
    line: str
    at_least: dict[Key,float] = Field(default_factory=dict)
    below: dict[Key,float] = Field(default_factory=dict)


class InboxRoute(Model):
    kind: Literal["report","private"] = "report"
    witness: str = ""
    title: str
    missing: str


class AdvisorOptions(Model):
    # Explicitly authorize a public local model and/or post-game event analysis.
    public_rules: bool = False
    reveal: bool = False


class StagePlace(Model):
    name: str = Field(min_length=1,max_length=64)
    background: Asset


class SceneCue(Model):
    actor: Key
    sender: Key | None = None
    symbols: list[Symbol] = Field(min_length=1)
    prompt: str = Field(min_length=1,max_length=250)
    actions: list[Key] = Field(min_length=1)


class Presentation(Model):
    immersive: bool = False
    title: str = Field(min_length=1,max_length=16)
    renderer: Literal['folio','extension'] = 'folio'
    sections: dict[str,list[Key]] = Field(default_factory=dict)
    cues: list[SceneCue] = Field(default_factory=list,max_length=256)
    annotations: dict[Symbol,str] = Field(default_factory=dict)


class Stage(Model):
    presentation: Presentation | None = None
    badges: dict[Key,Asset] = Field(default_factory=dict)
    credits: str = Field(default='',max_length=512)
    position: dict[Key,Key] = Field(default_factory=dict)
    places: dict[str,StagePlace] = Field(default_factory=dict)
    objectives: dict[Key,str] = Field(default_factory=dict)
    advisor: AdvisorOptions | None = None
    backgrounds: dict[int,Asset] = Field(default_factory=dict)
    poses: dict[Key,dict[Key,dict[str,Asset]]] = Field(default_factory=dict)
    tasks: dict[int,list[str]] = Field(default_factory=dict)
    locations: dict[int,str] = Field(default_factory=dict)
    transitions: dict[Key,str] = Field(default_factory=dict)
    stay: str = ''
    exit_line: str = ''
    exit_label: str = ''
    welcome_back: str = ''
    priority: dict[Key,list[Key]] = Field(default_factory=dict)
    fragments: dict[int,str] = Field(default_factory=dict)
    lines: dict[Key,dict[Key,dict[int,str]]] = Field(default_factory=dict)
    routes: dict[Key,InboxRoute] = Field(default_factory=dict)
    opening: dict[Key,str] = Field(default_factory=dict)
    notes: dict[Key,str] = Field(default_factory=dict)
    reminders: dict[Key,str] = Field(default_factory=dict)
    indicators: dict[Key,dict[str,str]] = Field(default_factory=dict)
    impressions: dict[Key,list[str]] = Field(default_factory=dict)
    channels: dict[Key,str] = Field(default_factory=dict)
    cover: Asset
    faces: dict[Key,Asset]
    reactions: dict[Key,dict[Symbol,Asset]] = Field(default_factory=dict)
    bios: dict[Key,str]
    voices: dict[Key,list[str]]
    resources: dict[Key,str]
    readings: dict[Key,str]
    verdicts: list[SceneEnd] = Field(min_length=1)
    questions: dict[Key,str] = Field(default_factory=dict)
    meeting: int | None = None
    invitation: str = ''
    feature: bool = False


class UITemplate(Model):
    stage: Stage | None = None
    narrative: Narrative | None = None
    relationships: PairPanel | None = None
    tuning: Tuning | None = None
    endings: list[ResultTitle] = Field(default_factory=list)
    role_actions: dict[Key,dict[Key,str]] = Field(default_factory=dict)
    tune: TuneConfig | None = None
    onboarding: Onboarding | None = None
    journey: Journey | None = None
    theatre: Theatre | None = None
    title: str
    intro: str
    roles: dict[Key, str]
    actions: dict[Key, str]
    metrics: dict[Key, str]
    sliders: dict[Key, str] = Field(default_factory=dict)
    values: tuple[str,...]

    def match(self, s):
        if self.stage:
            v=self.stage
            if not s.runtime or any(x.keys()!=s.actors.keys() for x in (v.faces,v.voices,v.bios)):
                raise ValueError('stage needs runtime and a portrait, bio and voice per seat')
            if ((v.transitions.keys() | v.priority.keys())-s.actors.keys() or
                    any(set(row)-s.actors.keys() for row in v.priority.values()) or
                    any(not 1<=t<=s.rounds for t in v.locations.keys()|v.backgrounds.keys()|v.tasks.keys())):
                raise ValueError('unknown stage actor or invalid time')
            if (v.objectives.keys()|v.badges.keys())-s.actors.keys() or any(
                    seat not in s.actors or field not in s.runtime.visible_fields.get(seat,())
                    for seat,field in v.position.items()):
                raise ValueError('stage.position requires owner-visible fields or unknown objective seat')
            if v.presentation:
                panel=v.presentation
                symbols={'⊥',*(str(n) for n in range(s.signal_count))}
                if (panel.annotations.keys()-symbols or
                        any(not label.strip() or not ids or set(ids)-self.actions.keys()
                            for label,ids in panel.sections.items())):
                    raise ValueError('invalid stage.presentation section or annotation')
                for cue in panel.cues:
                    if (cue.actor not in s.actors or cue.sender and cue.sender not in s.actors
                            or set(cue.symbols)-symbols
                            or set(cue.actions)-set(s.actor_actions(cue.actor))):
                        raise ValueError('stage.presentation cues require observed symbols and own actions')
            for seat,poses in v.poses.items():
                if seat not in s.actors or poses.keys()-set(s.runtime.visible_fields.get(seat,())):
                    raise ValueError('stage.poses requires owner-visible fields')
            if v.reactions.keys()-s.actors.keys() or any(
                    str(n) not in {str(i) for i in range(s.signal_count)}|{'⊥'} for row in v.reactions.values() for n in row):
                raise ValueError('invalid stage.reactions seat or signal')
            if any(not 0<=n<s.signal_count for n in v.fragments):
                raise ValueError('invalid symbol in stage.fragments')
            for route,cast in v.lines.items():
                if route not in v.routes or cast.keys()-s.actors.keys() or any(
                        not 0<=n<s.signal_count for row in cast.values() for n in row):
                    raise ValueError('invalid route, speaker or symbol in stage.lines')
            if v.routes.keys()-set(s.runtime.observed_routes.values()):
                raise ValueError('unknown inbox route')
            if (v.opening.keys()-s.actors.keys() or (v.notes.keys() | v.reminders.keys())-self.actions.keys()
                    or v.indicators.keys()-s.runtime.initial_state.keys()
                    or v.channels.keys()-s.runtime.groups.keys()):
                raise ValueError('unknown stage seat, action, indicator or channel')
            if v.impressions and v.impressions.keys()!=s.actors.keys():
                raise ValueError('stage impressions require all seats')
            if any(len(lines)!=s.signal_count for lines in (*v.voices.values(),*v.impressions.values())):
                raise ValueError('stage requires a line per signal')
            if v.questions.keys()-s.runtime.belief_probe.keys() or v.readings.keys()-s.runtime.initial_state.keys() or any(
                (e.at_least.keys() | e.below.keys())-s.runtime.initial_state.keys() for e in v.verdicts):
                raise ValueError('unknown stage reading or probe')
        if len(self.values)!=s.signal_count:
            raise ValueError("ui.values must match signal_count")
        if self.relationships:
            for name, row in self.relationships.keys.items():
                if name not in s.actors or set(row)-s.actors.keys():
                    raise ValueError('unknown relationship actor')
        if self.tuning:

            dials=self.tuning.controls
            targets=set()
            for dial in dials.values():
                owned={dial.path} if dial.path else set().union(*dial.effects.values())
                if targets & owned:
                    raise ValueError('conflicting effects or duplicate tuning path')
                targets.update(owned)
            if 'master_seed' in dials:
                raise ValueError('reserved name or duplicate tuning path')
            defaults={k:d.default for k,d in dials.items()}
            tune(s,self,defaults)
            for k,d in dials.items():
                if d.kind=='select':
                    for i in range(len(d.options)):
                        tune(s,self,{**defaults,k:i})
            for preset in self.tuning.presets.values():
                tune(s,self,{**defaults,**preset})
        for name, keys in [('roles',s.actors), ('actions',[a.id for a in s.action_pool()]),
                           ('metrics',METRICS)]:
            if set(getattr(self,name)) != set(keys):
                raise ValueError(f'ui.{name} expected {list(keys)}')
        if self.journey:
            j = self.journey
            if (not self.theatre or j.round > s.rounds or j.metric not in self.metrics
                    or j.slider not in self.sliders or not any(e.source == j.source for e in s.edges)):
                raise ValueError('ui.journey needs a theatre, valid round, sender, slider and metric')
        if self.theatre:
            t=self.theatre
            if t.highlight not in self.metrics or t.voices.keys()-self.roles.keys():
                raise ValueError('unknown theatre metric or speaker')
            if set(t.tags)!=set(('flip','contact','miss','spent','clear','zero')) or set(t.tags)-t.lines.keys():
                raise ValueError('incomplete theatre tags or lines')
        if self.sliders.keys() - Controls.model_fields.keys():
            raise ValueError('ui.sliders contains unknown control')
        pool={a.id for a in s.action_pool()}
        if self.role_actions.keys()-self.roles.keys() or any(
                row.keys()-pool for row in self.role_actions.values()):
            raise ValueError('ui.role_actions must use known roles and action ids')
        if self.tune and (set(self.tune.sliders)-self.sliders.keys()):
            raise ValueError('ui.tune.sliders must be declared in ui.sliders')


class Record(Model):
    actions: dict[str,str]
    remaining: dict[str,int]
    attention: dict[str,int] = {}
    blocked: dict[str,list[str]]
    truth: dict[str,int | None]
    observations: list[Literal['∅','⊥',0,1]]


class Stats(Model):
    mean: float
    cvar10: float


class SimulationBundle(Model):
    version: Literal[1] = 1
    action_specs: list[Action] = Field(default_factory=list)
    topology: ScenarioTemplate
    ui: UITemplate
    seed: int = Field(strict=True,ge=0,lt=2**64)
    paths: int
    device: str
    sample_traces: list[list[Record]] = Field(min_length=5,max_length=5)
    stats: dict[str,Stats]
    frequencies: dict[str,list[tuple[float,int]]] = {}
    presets: dict[str,dict[str,dict[str,Stats]]]
    layers: list[list[list[list[float]]]]
    kl: float
    tvd: Prob
    engine: dict | None = None   # additive immutable-engine section for custom Mods

    @model_validator(mode='after')
    def check(self):
        s = self.topology
        self.ui.match(s)
        if set(self.stats)!=set(METRICS) or self.presets.keys()!=self.ui.sliders.keys():
            raise ValueError('missing statistics')
        if any(len(t)!=s.rounds for t in self.sample_traces) or any(
            len(r.observations)!=len(s.edges) or any(d.keys()!=s.actors.keys()
            for d in [r.truth,r.actions,r.remaining,r.blocked])
            for t in self.sample_traces for r in t):
            raise ValueError('trace does not match graph')
        return self

def apply_overrides(s, overrides):
    """Global fidelity overrides precede actor and edge-specific declarations."""

    values=dict(overrides)
    layers=tuple(values.pop(f'noise_{name}',v) for name,v in zip(('out','base','in'),s.noise))
    if not all(0<=x<=1 for x in layers):
        raise ValueError('layer fidelity outside [0,1]')
    s.noise=layers
    s.controls=Controls.model_validate({**s.controls.model_dump(),**values})


def prune(s,options,mask):
    if set(options)-s.actors.keys():
        raise ValueError('unknown optional seat')
    removed={k for i,k in enumerate(options) if not mask & (1<<i)}
    if not removed:
        return s
    doc=s.model_dump(mode='json')
    for k in removed:
        del doc['actors'][k]
    for seat in doc['actors'].values():
        seat['reactions']=[r for r in seat['reactions'] if r['sender'] not in removed]
    doc['edges']=[e for e in doc['edges'] if not removed.intersection((e['source'],e['target']))]
    if not doc['actors']:
        raise ValueError('请保留至少一个座位')
    if removed.intersection(doc['focus'] or ()):
        doc['focus']=None
    runtime=doc['runtime']
    if runtime:
        runtime['channel_modifiers']=[rule.model_dump() for rule in s.runtime.channel_modifiers
            if any(rule.matches(e['source'],e['target']) for e in doc['edges'])]
        for k in removed:
            runtime['visible_fields'].pop(k,None)
        for key,group in runtime['groups'].items():
            # Empty groups stay closed. Deleting a channel would make it public.
            runtime['groups'][key]=[x for x in group if x not in removed]
        for phase in runtime['phases']:
            phase['active']=[x for x in phase['active'] if x not in removed]
        if runtime['phases'] and not any(p['active'] for p in runtime['phases']):
            raise ValueError('no active seats in schedule')
    return ScenarioTemplate.model_validate(doc)


def tune(s,u,settings):
    if u.tuning and any(d.kind in ('select','multi_select') for d in u.tuning.controls.values()):
        settings={**{k:d.default for k,d in u.tuning.controls.items()},**settings}
    if not settings:
        return s
    if not u.tuning:
        raise ValueError('undeclared tuning')
    from megumi.schemas.channels import raw_matrices
    doc=s.model_dump(mode='json')
    scales=[]
    selection=None
    patches=[]
    for key,value in settings.items():
        d=u.tuning.controls.get(key)
        if not d or type(value) not in (int,float):
            raise ValueError('invalid tuning value')
        if d.kind in ('multi_select','select'):
            size=len(d.options)
            if not 0<=value<(1<<size if d.kind=='multi_select' else size) or value!=int(value):
                raise ValueError('invalid selection')
            if d.kind=='multi_select':
                selection=(d.options,int(value))
            else:
                patches.extend((p,x,'effect') for p,x in d.effects[d.options[int(value)]].items())
        elif d.min<=value<=d.max:
            patches.append((d.path,value,d.kind))
        else:
            raise ValueError('invalid tuning value')
    for target,value,kind in sorted(patches):
        path=target.split('.')
        if 'noise_scale' in path:
            scales.append((int(path[1]),int(path[-1]),value))
            continue
        root=doc
        try:
            for part in path[:-1]:
                root=root[int(part) if isinstance(root,list) else part]
            index=int(path[-1]) if isinstance(root,list) else path[-1]
            if not isinstance(root[index],(bool,int,float)):
                raise ValueError('non-numeric target')
            if kind=='switch' and (value not in (0,1) or type(root[index]) is not bool):
                raise ValueError('invalid switch')
            if type(root[index]) is bool and (kind=='slider' or value not in (0,1)):
                raise ValueError('invalid boolean effect')
            root[index]=bool(value) if type(root[index]) is bool else value
        except (KeyError,TypeError,IndexError) as exc:
            raise ValueError('invalid tuning path') from exc
    result=ScenarioTemplate.model_validate(doc)
    for i,k,factor in scales:
        if i>=len(result.edges) or factor<0:
            raise ValueError('invalid noise multiplier')
        e=result.edges[i]
        layers=list(raw_matrices(result,e,result.controls))
        adjusted=[]
        for j,row in enumerate(layers[k]):
            error=sum(v for col,v in enumerate(row) if col!=j)
            new_error=min(1.,factor*error)
            ratio=new_error/error if error else 0.
            adjusted.append([v*ratio if col!=j else 1-new_error for col,v in enumerate(row)])
        layers[k]=adjusted
        e.matrices=tuple(tuple(tuple(row) for row in layer) for layer in layers)
    return prune(result,*selection) if selection else result


