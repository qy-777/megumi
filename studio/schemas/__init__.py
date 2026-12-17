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
    idle: bool = False

    @property
    def silent(self):
        values=self.cost.values() if isinstance(self.cost,dict) else self.cost
        return not any(values) and self.signal is None and not self.verify
    signal: int | None = Field(default=None,ge=0,strict=True)
    verify: bool = False


class Theory(Model):
    """Full MEGUMI interference parameters. Defaults reproduce the classic kernel."""
    matrices: tuple[Matrix,Matrix,Matrix] | None = None  # M_out, M_base, M_in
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


class Actor(Model):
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


from runtime.continuation import Bounds, ContinuationLink


class RuntimeOptions(Model):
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
        known={a.id for a in pool}
        for actor in self.actors.values():
            for entry in actor.actions or []:
                if isinstance(entry,Action) and entry.id not in known:
                    pool.append(entry); known.add(entry.id)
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
            if not any(values) and not (a.silent and (a.id=='idle' or a.idle or not named)):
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
        for who,actor in self.actors.items():
            own=set(self.actor_actions(who))
            if own-ids:
                raise ValueError(f'actors.{who}.actions: unknown action id')
            if not any(a.id in own and a.silent for a in pool):
                raise ValueError(f'actors.{who}.actions needs a free silent action')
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
    master_seed: int = Field(default=20261215,ge=0,lt=2**32)
    controls: dict[Key,Dial]
    presets: dict[str,dict[Key,float]] = Field(default_factory=dict)


class ResultTitle(Model):
    title: str
    metric: Literal['score','internal_fraction','remaining']
    op: Literal['lt','gt','eq']
    value: float


class UITemplate(Model):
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
        if len(self.values)!=s.signal_count:
            raise ValueError("ui.values must match signal_count")
        if self.relationships:
            for name, row in self.relationships.keys.items():
                if name not in s.actors or set(row)-s.actors.keys():
                    raise ValueError('unknown relationship actor')
        if self.tuning:
            from runtime.world import tune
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
    seed: int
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
