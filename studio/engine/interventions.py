"""First-class do() intervention middleware.

An ``Intervention`` is a composable operator that transforms a ``Bindings``
(or a resource state) *before* a kernel step, without editing any Mod source.
Because ``Bindings.replace`` is copy-on-write, applying a do()-list produces a
fresh effective binding and leaves the original untouched -- so counterfactual
and factual runs share the same coordinate RNG and differ only where the
intervention acts.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Mapping, Tuple

from .bindings import Bindings
from .defaults import StaticCost, MarginalDiscovery, FullInformation, SlidingWindowFilter
from .protocols import History, ResourceVec


@dataclass(frozen=True)
class Intervention:
    """A named, composable do()-operator over (bindings, history, step)."""

    name: str
    transform: Callable[[Bindings, History, int], Bindings]

    def apply(self, b: Bindings, H_t: History, t: int) -> Bindings:
        return self.transform(b, H_t, t)

    def __call__(self, b: Bindings, H_t: History, t: int) -> Bindings:
        return self.apply(b, H_t, t)


class do:
    """Fluent builder for an ordered list of interventions.

    Examples
    --------
    >>> seq = (do().replace_layer(0, 1, custom)
    ...           .filter_for(0, SlidingWindowFilter(2))
    ...           .clamp_budget(0, 3)
    ...           .override_discovery({(0, 1): 1.0}))
    >>> H = run(b, interventions=seq.ops)
    """

    def __init__(self, ops: List[Intervention] | None = None):
        self.ops: List[Intervention] = list(ops or [])

    def add(self, name: str, transform) -> "do":
        return do(self.ops + [Intervention(name, transform)])

    def replace_layer(self, i: int, j: int, channel) -> "do":
        """Hijack the ChannelLayer for edge (i,j) with a custom implementation."""
        def transform(b, H, t):
            # Rebind to a per-edge dispatcher that overrides this pair only.
            base = b.channel
            return b.replace(channel=_EdgeOverride(base, (i, j), channel))
        return self.add(f"replace_layer({i},{j})", transform)

    def filter_for(self, i: int, information_filter) -> "do":
        def transform(b, H, t):
            base = b.info
            return b.replace(info=_ActorOverride(base, i, information_filter))
        return self.add(f"filter_for({i})", transform)

    def clamp_budget(self, i: int, maximum: float, minimum: float = 0.0) -> "do":
        """Clamp an actor's resource vector before the step (a do() on state)."""
        def transform(b, H, t):
            return b.replace(meta={**b.meta, "budget_clamp": (i, minimum, maximum)})
        return self.add(f"clamp_budget({i},{maximum})", transform)

    def override_discovery(self, p: Mapping[Tuple[int, int], float]) -> "do":
        """Override discovery probabilities on selected edges."""
        def transform(b, H, t):
            merged = dict(getattr(b.discovery, "p", {}))
            merged.update(p)
            return b.replace(discovery=MarginalDiscovery(p=merged,
                               copula=getattr(b.discovery, "copula", "independent")))
        return self.add("override_discovery", transform)

    def replace_cost(self, cost_table: Mapping[Any, ResourceVec]) -> "do":
        def transform(b, H, t):
            return b.replace(cost=StaticCost(table=cost_table))
        return self.add("replace_cost", transform)

    def replace_preference(self, preference) -> "do":
        def transform(b, H, t):
            return b.replace(preference=preference)
        return self.add("replace_preference", transform)

    def compose(self, other: "do") -> "do":
        return do(self.ops + other.ops)


@dataclass(frozen=True)
class _EdgeOverride:
    base: Any
    pair: Tuple[int, int]
    override: Any

    def __call__(self, u, H_t, a_t, xi_t, i, j, layer, rng):
        if (i, j) == self.pair:
            return self.override(u, H_t, a_t, xi_t, i, j, layer, rng)
        return self.base(u, H_t, a_t, xi_t, i, j, layer, rng)


@dataclass(frozen=True)
class _ActorOverride:
    base: Any
    actor: int
    override: Any

    def __call__(self, H_t, i, t):
        if i == self.actor:
            return self.override(H_t, i, t)
        return self.base(H_t, i, t)


def apply_clamps(budgets: Mapping[int, ResourceVec], b: Bindings) -> Dict[int, ResourceVec]:
    """Apply any budget-clamp metadata registered by ``do().clamp_budget``."""
    out = dict(budgets)
    clamp = b.meta.get("budget_clamp")
    if clamp:
        i, lo, hi = clamp
        if i in out:
            out[i] = ResourceVec(tuple(max(lo, min(hi, v)) for v in out[i].values))
    return out


__all__ = ["Intervention", "do", "apply_clamps"]
