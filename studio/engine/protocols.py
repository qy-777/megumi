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

from dataclasses import dataclass
from typing import Any, Hashable, Mapping, Protocol, Sequence, Tuple, TypeAlias, runtime_checkable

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


@dataclass(frozen=True)
class StepRecord:
    """One immutable append to the history, H_{t+1} = H_t ⊕ step_record_t."""

    t: int
    actions: Mapping[int, Hashable]
    discoveries: Mapping[Tuple[int, int], int]
    observations: Mapping[Tuple[int, int], Hashable]
    budgets: Mapping[int, ResourceVec]
    costs: Mapping[int, ResourceVec]
    gains: Mapping[int, ResourceVec]
    shocks: Mapping[int, ShockState]
    info_sets: Mapping[int, InfoSet]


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
]
