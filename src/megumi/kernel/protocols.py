"""Pure interfaces for the MEGUMI theoretical engine.

This module expresses the formal model as open extension points. Nothing here
imports the studio application layer or the frozen research layer. The kernel
consumes only these interfaces and never branches on a scenario name or a
hard-coded matrix / preference formula: every generalization function is a
``typing.Protocol`` that any external Mod may implement and inject.

Notation follows ``paper/MEGUMI_formal_spec_en``:
  * ``V`` is the value-symbol space, ``Y = V ∪ {⊥}`` the observation space;
  * ``Φ_it(H_t)`` is actor i's information filter at step t;
  * ``D_ij,t`` is the discovery indicator of edge (i,j) at step t;
  * ``b_it`` is the resource vector, ``c_i`` / ``g_i`` the cost / gain;
  * ``u_it`` is the terminal objective vector, ``s_i`` the scalar decision
    preference used to rank actions (NOT required to be monotone in ``u_it``).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import (Any, Dict, Hashable, Literal, Mapping, Protocol, Sequence,
                    Tuple, TypeAlias, runtime_checkable)

# ---------------------------------------------------------------------------
# Value / observation symbols
# ---------------------------------------------------------------------------
ValueSymbol: TypeAlias = Hashable          # an element of V (e.g. 0 / 1)
ABSENT: str = "∅"                          # y = ∅ ∉ Y: discovery switched off
CONTACT: str = "⊥"                         # absorbing contact symbol in Y
Observation: TypeAlias = Hashable          # an element of Y ∪ {∅}


@dataclass(frozen=True)
class ResourceVec:
    """An element of the non-negative resource lattice R^k_≥0."""

    values: Tuple[float, ...] = ()

    def __add__(self, other: "ResourceVec") -> "ResourceVec":
        return ResourceVec(tuple(a + b for a, b in zip(self.values, other.values)))

    def __sub__(self, other: "ResourceVec") -> "ResourceVec":
        return ResourceVec(tuple(a - b for a, b in zip(self.values, other.values)))

    def clamp_min(self, floor: float = 0.0) -> "ResourceVec":
        """Component-wise projection [·]_+ (with an optional lower bound)."""
        return ResourceVec(tuple(max(floor, v) for v in self.values))

    def __le__(self, other: "ResourceVec") -> bool:
        return len(self.values) == len(other.values) and all(
            a <= b for a, b in zip(self.values, other.values)
        )

    def __ge__(self, other: "ResourceVec") -> bool:
        return other <= self

    def __iter__(self):
        return iter(self.values)

    def __len__(self) -> int:
        return len(self.values)

    def __getitem__(self, index: int) -> float:
        return self.values[index]

    @classmethod
    def zeros(cls, dim: int) -> "ResourceVec":
        return cls(tuple(0.0 for _ in range(dim)))


ZERO_VEC = ResourceVec()


@dataclass(frozen=True)
class ObjectiveVector:
    """u_it: the multi-dimensional terminal outcome (the 'objective')."""

    components: Tuple[float, ...] = ()

    def __iter__(self):
        return iter(self.components)

    def __len__(self) -> int:
        return len(self.components)

    def __getitem__(self, index):
        return self.components[index]


@dataclass(frozen=True)
class InfoSet:
    """Φ_it(H_t): the information on which actor i may condition at step t."""

    observations: Tuple[Hashable, ...] = ()
    actor: int = -1
    t: int = -1


@dataclass(frozen=True)
class ShockState:
    """ξ_t: the exogenous shock state (any hashable payload)."""

    value: Hashable = None
    exogenous: Tuple[Hashable, ...] = ()


@dataclass(frozen=True)
class DiscoveryVector:
    """(p_ij,t) discovery probabilities keyed by the (actor, target) pair."""

    p: Mapping[Tuple[int, int], float]

    def keys(self):
        return self.p.keys()

    def __getitem__(self, pair: Tuple[int, int]) -> float:
        return self.p[pair]


Distribution: TypeAlias = Mapping[Hashable, float]       # a row over Y
LayerKind: TypeAlias = str                               # 'out' | 'base' | 'in'
ActionDistribution: TypeAlias = Mapping[Hashable, float]
LegalMask: TypeAlias = Mapping[Hashable, bool]

# ---------------------------------------------------------------------------
# Unified action-event model (simultaneous multi-action + broadcast / relay)
# ---------------------------------------------------------------------------
ActionScope: TypeAlias = Literal["private", "group", "broadcast", "ambient"]
SCOPES: Tuple[str, ...] = ("private", "group", "broadcast", "ambient")


@dataclass(frozen=True)
class EventRef:
    """Immutable pointer to one historical action event ``(t, actor, index)``."""

    t: int
    actor: int
    event_idx: int = 0

    def as_tuple(self) -> Tuple[int, int, int]:
        return (self.t, self.actor, self.event_idx)


@dataclass(frozen=True)
class ActionEvent:
    """One atomic action submitted by an actor at a single decision period.

    A legacy single action ``a_i`` is normalized into exactly one
    ``ActionEvent`` with ``event_idx=0`` and ``scope='private'`` (targeted to
    the actor's declared outgoing edges), so the old path is a strict special
    case of this model. ``payload`` is stored as an immutable item tuple for
    hashability; pass a plain dict and it is normalized in ``__post_init__``.
    """

    actor: int
    action_id: Hashable
    payload: Tuple[Tuple[str, Any], ...] = ()
    cost: ResourceVec = ZERO_VEC
    scope: ActionScope = "private"
    targets: Tuple[int, ...] = ()
    relay_from: EventRef | None = None
    event_idx: int = 0
    t: int = -1

    def __post_init__(self) -> None:
        if isinstance(self.payload, Mapping):
            object.__setattr__(self, "payload",
                               tuple(sorted((str(k), v) for k, v in self.payload.items())))
        elif not isinstance(self.payload, tuple):
            object.__setattr__(self, "payload", tuple(self.payload))
        if self.scope not in SCOPES:
            raise ValueError(f"unknown action scope {self.scope!r}; expected one of {SCOPES}")
        if not isinstance(self.targets, tuple):
            object.__setattr__(self, "targets", tuple(self.targets))
        if isinstance(self.relay_from, (tuple, list)):
            object.__setattr__(self, "relay_from", EventRef(*self.relay_from))
        if self.relay_from is not None and not isinstance(self.relay_from, EventRef):
            raise ValueError("relay_from must be an EventRef or (t, actor, event_idx)")

    @property
    def payload_dict(self) -> Dict[str, Any]:
        return dict(self.payload)

    @property
    def actor_id(self) -> int:
        """Alias used by the guide / JointResolver contract."""
        return self.actor

    @property
    def event_id(self) -> str:
        """Stable identifier ``t:actor:event_idx`` for relay references."""
        return f"{self.t}:{self.actor}:{self.event_idx}"


@dataclass(frozen=True)
class ActionModel:
    """Declarative configuration for the simultaneous / broadcast action model.

    Stored on ``Bindings.meta['action_model']`` (copy-on-write) so ``do()``
    interventions and ``fork(at_step)`` inherit it without branching in the
    kernel. ``None``/absent means classic single-action semantics.
    """

    simultaneous: bool = True
    max_bundle: int = 3
    default_scope: ActionScope = "private"
    scopes: Mapping[Hashable, ActionScope] = field(default_factory=dict)
    groups: Mapping[str, Tuple[int, ...]] = field(default_factory=dict)
    mutex: Tuple[Tuple[Hashable, ...], ...] = ()
    ambient_detection: float = 0.0
    relay: bool = True
    receipt_visible: bool = False
    bundle_policy: Any = None

    def scope_of(self, action_id: Hashable) -> ActionScope:
        return self.scopes.get(action_id, self.default_scope)

    def group_members(self, name: str) -> Tuple[int, ...]:
        return tuple(self.groups.get(name, ()))


@runtime_checkable
class BundlePolicy(Protocol):
    """Maps an information set + feasible bundle set to a law over bundles."""

    def __call__(self, I_it: InfoSet, legal_mask: LegalMask,
                 ctx: Mapping[str, Any]) -> ActionDistribution: ...


# ---------------------------------------------------------------------------
# Immutable world state W_t and the closed Effect algebra
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class ResourceDelta:
    """Effect 1: add ``delta`` to an actor's resource vector (clamped at [·]_+)."""

    actor_id: int
    delta: ResourceVec


@dataclass(frozen=True)
class StatePatch:
    """Effect 2: copy-on-write update of the blackboard ``W_t.state``."""

    updates: Mapping[str, Any]


@dataclass(frozen=True)
class ScheduleEffect:
    """Effect 3: enqueue an effect for ``trigger_t`` (delayed leak / upkeep)."""

    trigger_t: int
    effect: Any


@dataclass(frozen=True)
class AttachIntervention:
    """Effect 4: mount a do() operator for the inclusive window [start_t, end_t]."""

    intervention: Any
    start_t: int
    end_t: int
    label: str = ""


@dataclass(frozen=True)
class Terminate:
    """Effect 5: dynamic early termination of the episode."""

    reason: str


Effect: TypeAlias = ResourceDelta | StatePatch | ScheduleEffect | AttachIntervention | Terminate
EFFECT_TYPES: Tuple[type, ...] = (ResourceDelta, StatePatch, ScheduleEffect,
                                  AttachIntervention, Terminate)


@dataclass(frozen=True)
class WorldState:
    """Immutable ``W_t``; every mutating method returns a fresh object.

    ``state`` is the read-only blackboard (relationship graph, cooldowns,
    persistent status, global metrics). ``active_interventions`` are in-game
    do() operators with an inclusive validity window. ``scheduled`` is the
    turn-indexed delay queue. No nested interrupt stack exists: asymmetric
    action tempo is expressed by the ``ActiveActorsFn`` functional instead.
    """

    turn: int = 0
    state: Mapping[str, Any] = field(default_factory=dict)
    active_interventions: Tuple[AttachIntervention, ...] = ()
    scheduled: Tuple[ScheduleEffect, ...] = ()
    terminated: str | None = None

    def patch(self, updates: Mapping[str, Any]) -> "WorldState":
        merged = dict(self.state)
        merged.update(dict(updates))
        return WorldState(self.turn, merged, self.active_interventions,
                          self.scheduled, self.terminated)

    def with_scheduled(self, effect: ScheduleEffect) -> "WorldState":
        return WorldState(self.turn, self.state, self.active_interventions,
                          self.scheduled + (effect,), self.terminated)

    def with_intervention(self, intervention, start_t: int,
                          end_t: int, label: str = "") -> "WorldState":
        item = (intervention if isinstance(intervention, AttachIntervention)
                else AttachIntervention(intervention, start_t, end_t, label))
        return WorldState(self.turn, self.state,
                          self.active_interventions + (item,),
                          self.scheduled, self.terminated)

    def with_terminated(self, reason: str) -> "WorldState":
        return WorldState(self.turn, self.state, self.active_interventions,
                          self.scheduled, reason)

    def at_turn(self, turn: int) -> "WorldState":
        """Copy-on-write turn advance, pruning expired in-game interventions."""
        active = tuple(x for x in self.active_interventions if x.end_t >= turn)
        return WorldState(turn, self.state, active, self.scheduled, self.terminated)

    def due_at(self, turn: int) -> Tuple[ScheduleEffect, ...]:
        return tuple(x for x in self.scheduled if x.trigger_t == turn)

    def after(self, turn: int) -> "WorldState":
        """Remove fired delay entries (call after phase-1 execution)."""
        return WorldState(self.turn, self.state, self.active_interventions,
                          tuple(x for x in self.scheduled if x.trigger_t != turn),
                          self.terminated)


@dataclass(frozen=True)
class VisibilityPlan:
    """Dynamic visibility result, including optional second-order receipts.

    ``receivers[(i,j)]`` lists the event indices of actor i that actor j may
    discover. ``receipts`` holds ``(i, j, event_idx)`` triples for which actor
    i learns that j discovered the event (second order only -- no unbounded
    epistemic recursion). Receipts never alter the observation symbol y_ij.
    """

    receivers: Mapping[Tuple[int, int], Tuple[int, ...]] = field(default_factory=dict)
    receipts: frozenset = frozenset()


@dataclass(frozen=True)
class StepContext:
    """The single read-only context handed to every generalization function."""

    t: int
    world_state: WorldState
    history: History
    budgets: Mapping[int, ResourceVec]
    shock: Any
    interventions: Tuple[Any, ...] = ()
    rng: Any = None
    bindings: Any = None
    events: Tuple[ActionEvent, ...] = ()
    actions: Mapping[int, Hashable] = field(default_factory=dict)
    info_sets: Mapping[int, InfoSet] = field(default_factory=dict)
    legal_bundles: Any = ()

    def get(self, key: str, default=None):
        """Mapping-compatible access so legacy hooks keep working."""
        return getattr(self, key, default)


@runtime_checkable
class ActiveActorsFn(Protocol):
    """Asymmetric tempo: which actors may submit actions at this period."""

    def __call__(self, ctx: StepContext) -> Any: ...


@runtime_checkable
class FeasibleActionsFn(Protocol):
    """Dynamic feasible region A_i(W_t, H_t, b_it) (cooldowns, prerequisites)."""

    def __call__(self, ctx: StepContext, actor: int) -> LegalMask: ...


@runtime_checkable
class JointResolver(Protocol):
    """Action -> Effect decoupling: the ONLY source of effects in the kernel."""

    def __call__(self, events: Sequence[ActionEvent], ctx: StepContext) -> Sequence[Effect]: ...


@runtime_checkable
class VisibilityFn(Protocol):
    """Dynamic visibility + optional second-order receipt rules."""

    def __call__(self, events: Sequence[ActionEvent], ctx: StepContext) -> VisibilityPlan: ...


@dataclass(frozen=True)
class StepRecord:
    """One immutable append to the history, H_{t+1} = H_t ⊕ step_record_t.

    The last three fields are additive: legacy single-action records leave them
    empty, so every existing consumer keeps working unchanged.
    """

    t: int
    actions: Mapping[int, Hashable]
    discoveries: Mapping[Tuple[int, int], int]
    observations: Mapping[Tuple[int, int], Hashable]
    budgets: Mapping[int, ResourceVec]
    costs: Mapping[int, ResourceVec]
    gains: Mapping[int, ResourceVec]
    shocks: Mapping[int, ShockState]
    info_sets: Mapping[int, InfoSet]
    events: Mapping[int, Tuple[ActionEvent, ...]] = field(default_factory=dict)
    event_observations: Mapping[Tuple[int, int, int], Hashable] = field(default_factory=dict)
    relays: Tuple[EventRef, ...] = ()
    world_state: WorldState | None = None
    effects: Tuple[Effect, ...] = ()
    receipts: Mapping[int, Tuple[Tuple[int, int, int], ...]] = field(default_factory=dict)
    channel_trace: Mapping = field(default_factory=dict, compare=False, repr=False)
    decision_meta: Mapping = field(default_factory=dict, compare=False, repr=False)
    next_info_sets: Mapping[int, InfoSet] = field(default_factory=dict)
    active_actors: Tuple[int, ...] = ()
    fired: Tuple[Effect, ...] = ()
    joint_candidates: Mapping = field(default_factory=dict, compare=False, repr=False)


History: TypeAlias = Tuple[StepRecord, ...]              # immutable snapshot


# ---------------------------------------------------------------------------
# Generalization functions -- all open for injection
# ---------------------------------------------------------------------------
@runtime_checkable
class CostFunction(Protocol):
    def __call__(self, a_i: Hashable, H_t: History, i: int, t: int) -> ResourceVec: ...


@runtime_checkable
class GainFunction(Protocol):
    def __call__(self, H_t: History, a_t: Mapping[int, Hashable], i: int, t: int) -> ResourceVec: ...


@runtime_checkable
class ValueSignalFunction(Protocol):
    def __call__(self, H_t: History, a_t: Mapping[int, Hashable], i: int, j: int, t: int) -> ValueSymbol: ...


@runtime_checkable
class InformationFilter(Protocol):
    def __call__(self, H_t: History, i: int, t: int) -> InfoSet: ...


@runtime_checkable
class ShockProcess(Protocol):
    def __call__(self, H_t: History, t: int, rng: Any) -> ShockState: ...


@runtime_checkable
class DiscoveryKernel(Protocol):
    def __call__(self, H_t: History, a_t: Mapping[int, Hashable], xi_t: ShockState,
                 i: int, rng: Any) -> DiscoveryVector: ...


@runtime_checkable
class ChannelLayer(Protocol):
    def __call__(self, u: Hashable, H_t: History, a_t: Mapping[int, Hashable],
                 xi_t: ShockState, i: int, j: int, layer: LayerKind, rng: Any) -> Distribution: ...


@runtime_checkable
class ObjectiveUtilityFunction(Protocol):
    def __call__(self, H_T: History, i: int) -> ObjectiveVector: ...


@runtime_checkable
class DecisionPreferenceFunction(Protocol):
    def __call__(self, H_T: History, i: int) -> float: ...


@runtime_checkable
class Policy(Protocol):
    def __call__(self, I_it: InfoSet, legal_mask: LegalMask, ctx: Mapping[str, Any]) -> ActionDistribution: ...


@runtime_checkable
class CounterfactualRNG(Protocol):
    """Counter-based RNG: one independent stream per coordinate."""

    def stream(self, t: int, stage: int, actor_i: int = -1, target_j: int = -1) -> Any: ...


__all__ = [
    "ValueSymbol", "ABSENT", "CONTACT", "Observation", "ResourceVec", "ZERO_VEC",
    "ObjectiveVector", "InfoSet", "ShockState", "DiscoveryVector", "Distribution",
    "LayerKind", "ActionDistribution", "LegalMask", "StepRecord", "History",
    "CostFunction", "GainFunction", "ValueSignalFunction", "InformationFilter",
    "ShockProcess", "DiscoveryKernel", "ChannelLayer", "ObjectiveUtilityFunction",
    "DecisionPreferenceFunction", "Policy", "CounterfactualRNG",
    "ActionScope", "SCOPES", "EventRef", "ActionEvent", "ActionModel",
    "BundlePolicy", "ResourceDelta", "StatePatch", "ScheduleEffect",
    "AttachIntervention", "Terminate", "Effect", "EFFECT_TYPES",
    "WorldState", "VisibilityPlan", "StepContext",
    "ActiveActorsFn", "FeasibleActionsFn", "JointResolver", "VisibilityFn",
]
