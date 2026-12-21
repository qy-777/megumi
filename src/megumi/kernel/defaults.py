"""Open-box default implementations for every engine Protocol.

Each default is a small immutable object implementing exactly one Protocol.
They reproduce the classic MEGUMI behaviour (static cost matrix, symmetric
three-layer channel, table value signal, full / windowed information), but a
Mod may substitute any of them without touching the kernel. The kernel never
imports this module at runtime except to build the standard binding.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Hashable, Mapping, Sequence, Tuple

import numpy as np

from .protocols import (
    ABSENT, CONTACT, ActionDistribution, CostFunction, GainFunction,
    ChannelLayer, DecisionPreferenceFunction, DiscoveryKernel, DiscoveryVector,
    Distribution, History, InfoSet, InformationFilter, LayerKind, LegalMask,
    ObjectiveUtilityFunction, ObjectiveVector, ResourceVec, ShockProcess,
    ShockState, ValueSignalFunction, ValueSymbol, ZERO_VEC,
)
from .rng import CoordinateRNG, STAGE_DISCOVERY, STAGE_IN, STAGE_OUT, STAGE_BASE


# ---------------------------------------------------------------------------
# Costs & gains
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class StaticCost:
    """c_i(a_i) from a fixed per-action cost table; context is ignored."""

    table: Mapping[Hashable, ResourceVec]
    default: ResourceVec = ZERO_VEC

    def __call__(self, a_i: Hashable, H_t: History, i: int, t: int) -> ResourceVec:
        return self.table.get(a_i, self.default)


@dataclass(frozen=True)
class ContextCost:
    """c_i(a_i, H_t): a context modifier scales a base cost table."""

    table: Mapping[Hashable, ResourceVec]
    scale: Mapping[int, float] = field(default_factory=dict)

    def __call__(self, a_i: Hashable, H_t: History, i: int, t: int) -> ResourceVec:
        base = self.table.get(a_i, ZERO_VEC)
        factor = self.scale.get(i, 1.0)
        return ResourceVec(tuple(factor * v for v in base.values))


@dataclass(frozen=True)
class ZeroGain:
    """g_i = 0: no resource replenishment."""

    dim: int = 2

    def __call__(self, H_t: History, a_t: Mapping[int, Hashable], i: int, t: int) -> ResourceVec:
        return ResourceVec.zeros(self.dim)


@dataclass(frozen=True)
class BaselineGain:
    """A constant per-step rebate, optionally scaled by an observed symbol."""

    base: ResourceVec
    scale: float = 1.0

    def __call__(self, H_t: History, a_t: Mapping[int, Hashable], i: int, t: int) -> ResourceVec:
        return ResourceVec(tuple(self.scale * v for v in self.base.values))


# ---------------------------------------------------------------------------
# Value signal
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class TableValueSignal:
    """V(a_t, i, j) via a lookup table keyed by (i, j, a_i)."""

    table: Mapping[Tuple[int, int, Hashable], ValueSymbol]
    default: ValueSymbol = ABSENT

    def __call__(self, H_t: History, a_t: Mapping[int, Hashable],
                 i: int, j: int, t: int) -> ValueSymbol:
        key = (i, j, a_t.get(i))
        return self.table.get(key, self.default)


@dataclass(frozen=True)
class ConstantValueSignal:
    value: ValueSymbol

    def __call__(self, H_t: History, a_t: Mapping[int, Hashable],
                 i: int, j: int, t: int) -> ValueSymbol:
        return self.value


# ---------------------------------------------------------------------------
# Information filter
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class FullInformation:
    """The all-knowing special case Φ_it(H_t) = H_t (encoded losslessly)."""

    def __call__(self, H_t: History, i: int, t: int) -> InfoSet:
        payload = tuple(
            (rec.t, tuple(sorted(rec.observations.items(), key=lambda kv: str(kv[0]))))
            for rec in H_t
        )
        return InfoSet(observations=payload, actor=i, t=t)


@dataclass(frozen=True)
class SlidingWindowFilter:
    """Φ_it keeps only the last ``window`` observation maps."""

    window: int

    def __call__(self, H_t: History, i: int, t: int) -> InfoSet:
        if self.window <= 0:
            return InfoSet(observations=(), actor=i, t=t)
        recent = H_t[-self.window:]
        payload = tuple(
            (rec.t, tuple(sorted(((k, v) for k, v in rec.observations.items() if k[0] == i),
                                 key=lambda kv: str(kv[0]))))
            for rec in recent
        )
        return InfoSet(observations=payload, actor=i, t=t)


@dataclass(frozen=True)
class TruncatedFilter:
    """Φ_it that only sees steps before ``from_step`` (history truncation)."""

    from_step: int

    def __call__(self, H_t: History, i: int, t: int) -> InfoSet:
        kept = tuple(rec for rec in H_t if rec.t < self.from_step)
        return FullInformation()(kept, i, t)


# ---------------------------------------------------------------------------
# Shock process
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class NoShock:
    def __call__(self, H_t: History, t: int, rng: CoordinateRNG) -> ShockState:
        return ShockState(value=None)


@dataclass(frozen=True)
class DiscreteShock:
    """An i.i.d. shock with finite support, drawn at the SHOCK coordinate."""

    support: Sequence[Hashable]
    probs: Sequence[float]

    def __call__(self, H_t: History, t: int, rng: CoordinateRNG) -> ShockState:
        value = rng.choice(self.support, self.probs, t, STAGE_SHOCK, actor_i=-1)
        return ShockState(value=value)


@dataclass(frozen=True)
class ExogenousShock:
    """A scripted shock sequence indexed by t (deterministic)."""

    schedule: Mapping[int, Hashable]

    def __call__(self, H_t: History, t: int, rng: CoordinateRNG) -> ShockState:
        return ShockState(value=self.schedule.get(t, None), exogenous=(t,))


# ---------------------------------------------------------------------------
# Discovery kernel (Fréchet bounds)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class MarginalDiscovery:
    """Independent discovery with edge-specific marginals p_ij,t.

    Joint discovery of any two edges lies inside the Fréchet interval
    [max(0, p_a + p_b - 1), min(p_a, p_b)] by construction of independent
    Bernoulli draws. ``copula`` selects dependence:
      'independent' -- product copula (default);
      'comonotonic' -- common uniform => upper Fréchet bound min(p_a, p_b);
      'countermonotonic' -- reflected uniform => lower Fréchet bound.
    """

    p: Mapping[Tuple[int, int], float]
    copula: str = "independent"

    def __call__(self, H_t: History, a_t: Mapping[int, Hashable],
                 xi_t: ShockState, i: int, rng: CoordinateRNG) -> DiscoveryVector:
        if self.copula not in ("independent", "comonotonic", "countermonotonic"):
            raise ValueError("unknown copula")
        common = rng.uniform(t=h_t_len(H_t), stage=STAGE_DISCOVERY, actor_i=i) \
            if self.copula != "independent" else None
        out: Dict[Tuple[int, int], float] = {}
        for (a, b), prob in self.p.items():
            if a != i:
                continue
            prob = float(np.clip(prob, 0.0, 1.0))
            if self.copula == "independent":
                u = rng.uniform(t=h_t_len(H_t), stage=STAGE_DISCOVERY, actor_i=a, target_j=b)
            elif self.copula == "comonotonic":
                u = common
            else:  # countermonotonic
                u = 1.0 - common
            out[(a, b)] = 1.0 if u < prob else 0.0
        return DiscoveryVector(p=out)


def h_t_len(H_t: History) -> int:
    """Current step index for a counterfactual RNG coordinate."""
    return H_t[-1].t + 1 if H_t else 0


# ---------------------------------------------------------------------------
# Three-layer channel  (out -> base -> in), row-stochastic over Y = V ∪ {⊥}
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class SymmetricChannelLayer:
    """A single row-stochastic layer over Y with symmetric accuracy rho.

    ``rho`` is the probability of preserving an input value; the remaining
    mass is spread uniformly over the other values. The absorbing contact
    symbol ⊥ is reached with probability ``(1 - q)`` from any value row and
    is absorbing. For layer 'in', ``q`` is the conditional disclosure rate;
    for 'out'/'base' the default is full disclosure (q=1).
    """

    values: Tuple[ValueSymbol, ...]
    accuracy: float = 0.9
    disclosure: float = 1.0

    def distribution(self, u: Hashable, layer: LayerKind) -> Dict[Hashable, float]:
        # No emission is outside the channel alphabet, even for an empty table.
        if u == ABSENT:
            return {ABSENT: 1.0}
        values = list(self.values)
        k = len(values)
        if k == 0:
            return {CONTACT: 1.0}
        q = self.disclosure if layer == "in" else 1.0
        q = float(np.clip(q, 0.0, 1.0))
        rho = float(np.clip(self.accuracy, 0.0, 1.0))
        if u == CONTACT:
            return {CONTACT: 1.0}
        if u not in values:
            raise ValueError(f"unknown value symbol {u!r}")
        dist: Dict[Hashable, float] = {}
        for v in values:
            mass = rho if v == u else (1.0 - rho) / (k - 1) if k > 1 else 0.0
            dist[v] = q * mass
        # Disclosure leak (1-q) plus, when |V|=1, the un-routable error mass
        # (1-rho): with a single value there is no other symbol to confuse it
        # with, so a transmission error collapses onto the contact symbol.
        error_mass = (1.0 - rho) if k == 1 else 0.0
        dist[CONTACT] = dist.get(CONTACT, 0.0) + (1.0 - q) + q * error_mass
        return dist

    def __call__(self, u: Hashable, H_t: History, a_t: Mapping[int, Hashable],
                 xi_t: ShockState, i: int, j: int, layer: LayerKind,
                 rng: Any) -> Distribution:
        """Return the row-stochastic law at this layer (sampling is the kernel's)."""
        return self.distribution(u, layer)


@dataclass(frozen=True)
class ContextChannel:
    """Example customisable layer: delegates to an inner layer but lets a
    callable mutate the accuracy by context. Demonstrates injection without
    touching the kernel.
    """

    inner: SymmetricChannelLayer
    accuracy_of: Any  # Callable[[i, j, t], float]

    def distribution(self, u, layer):
        t = h_t_len
        return self.inner.distribution(u, layer)

    def __call__(self, u, H_t, a_t, xi_t, i, j, layer, rng):
        # Recompute a context-specific accuracy by rebuilding a layer view.
        rho = float(self.accuracy_of(i, j, h_t_len(H_t)))
        view = SymmetricChannelLayer(values=self.inner.values, accuracy=rho,
                                     disclosure=self.inner.disclosure)
        return view.distribution(u, layer)


# ---------------------------------------------------------------------------
# Terminal objective u_i and scalar decision preference s_i -- DECOUPLED
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class CountObjective:
    """u_i: counts of contact / correct-decode outcomes over the history."""

    def __call__(self, H_T: History, i: int) -> ObjectiveVector:
        contact = miss = 0
        for rec in H_T:
            records = rec.event_observations if rec.events else rec.observations
            for pair, y in records.items():
                if pair[0] != i:
                    continue
                if y == CONTACT:
                    contact += 1
                elif y == ABSENT or y is None:
                    miss += 1
        return ObjectiveVector((float(contact), float(miss)))


@dataclass(frozen=True)
class FirstComponentPreference:
    """s_i = u_i[0]: a monotone *choice*, not a forced mathematical identity."""

    def __call__(self, H_T: History, i: int, objective: ObjectiveVector | None = None) -> float:
        obj = objective if objective is not None else CountObjective()(H_T, i)
        return float(obj[0]) if len(obj) else 0.0


@dataclass(frozen=True)
class RiskPreference:
    """s_i = u_i[0] - λ·u_i[1]: a non-trivial scalarisation of u_i."""

    lam: float = 1.0

    def __call__(self, H_T: History, i: int, objective: ObjectiveVector | None = None) -> float:
        obj = objective if objective is not None else CountObjective()(H_T, i)
        if len(obj) == 0:
            return 0.0
        loss = obj[1] if len(obj) > 1 else 0.0
        return float(obj[0]) - self.lam * float(loss)


# ---------------------------------------------------------------------------
# Uniform policy adapter
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class UniformPolicy:
    """A default Policy: uniform over the legal action set."""

    def __call__(self, I_it: InfoSet, legal_mask: LegalMask,
                 ctx: Mapping[str, Any]) -> ActionDistribution:
        legal = [a for a, ok in legal_mask.items() if ok]
        if not legal:
            return {}
        p = 1.0 / len(legal)
        return {a: p for a in legal}


@dataclass(frozen=True)
class UniformBundlePolicy:
    """Default ``BundlePolicy``: uniform over legal budget-feasible bundles.

    Keys of the returned law are tuples of action ids (an empty tuple = the
    free silent action is submitted alone). ``ctx['bundles']`` carries the
    pre-computed legal bundle set so a custom hook can reuse it.
    """

    def __call__(self, I_it: InfoSet, legal_mask: LegalMask,
                 ctx: Mapping[str, Any]) -> ActionDistribution:
        bundles = list(ctx.get("legal_bundles") or ctx.get("bundles") or [()]) or [()]
        p = 1.0 / len(bundles)
        return {tuple(bundle): p for bundle in bundles}


# ---------------------------------------------------------------------------
# Phase-barrier functionals (WorldState-aware, all injectable)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class AllActors:
    """Default ActiveActorsFn: everybody acts each period (classic tempo)."""

    def __call__(self, ctx):
        return frozenset(ctx.bindings.actors)


@dataclass(frozen=True)
class BudgetFeasible:
    """Default FeasibleActionsFn: ``A_i(b_it) = {a : 0 <= c_i(a) <= b_it}``."""

    def __call__(self, ctx, actor):
        b, budget = ctx.bindings, ctx.budgets[actor]
        return {a: (all(v >= 0 for v in b.cost(a, ctx.history, actor, ctx.t).values)
                    and b.cost(a, ctx.history, actor, ctx.t) <= budget)
                for a in b.meta.get('menu_ids', {}).get(actor, b.actions)}


@dataclass(frozen=True)
class StandardResolver:
    """Default JointResolver: bundle cost + gain, no side effects.

    Produces exactly one ``ResourceDelta`` per actor, reproducing the classic
    settlement ``b_{i,t+1} = [b_it - sum_e c(a_e) + g_i(H_t,a_t)]_+``.
    """

    def __call__(self, events, ctx):
        from .events import bundle_cost
        from .protocols import ResourceDelta
        b = ctx.bindings
        out = []
        for actor in b.actors:
            own = tuple(e for e in events if e.actor_id == actor)
            cost = bundle_cost(own, b.resource_dim)
            gain = b.gain(ctx.history, dict(ctx.actions), actor, ctx.t)
            out.append(ResourceDelta(actor_id=actor,
                                     delta=ResourceVec(
                                         tuple(g - c for g, c in
                                               zip(gain.values, cost.values)))))
        return tuple(out)


@dataclass(frozen=True)
class ScopeVisibility:
    """Default VisibilityFn: route by scope/targets, optional 2nd-order receipts.

    ``receipt_visible`` is read from ``ActionModel``; when true every
    successfully discovered event yields a receipt to its sender, which changes
    ``I_{i,t+1}`` but never the observation symbol ``y_ij``.
    """

    def __call__(self, events, ctx):
        from .events import visibility
        from .protocols import ActionModel, VisibilityPlan
        model = ctx.bindings.meta.get("action_model")
        model = model if isinstance(model, ActionModel) else ActionModel()
        receivers = visibility(events, ctx.bindings.actors, model)
        receipts = frozenset()
        if model.receipt_visible:
            receipts = frozenset((i, j, e)
                                 for (i, j), idxs in receivers.items()
                                 for e in idxs)
        return VisibilityPlan(receivers=receivers, receipts=receipts)


__all__ = [
    "AllActors", "BudgetFeasible", "StandardResolver", "ScopeVisibility",
    "StaticCost", "ContextCost", "ZeroGain", "BaselineGain", "TableValueSignal",
    "ConstantValueSignal", "FullInformation", "SlidingWindowFilter", "TruncatedFilter",
    "NoShock", "DiscreteShock", "ExogenousShock", "MarginalDiscovery", "h_t_len",
    "SymmetricChannelLayer", "CascadeChannel", "CountObjective",
    "FirstComponentPreference", "RiskPreference", "UniformPolicy",
    "UniformBundlePolicy",
]
