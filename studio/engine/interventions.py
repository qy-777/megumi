"""First-class do() intervention middleware.

An ``Intervention`` is a composable operator that transforms a ``Bindings``
(or a resource state) *before* a kernel step, without editing any Mod source.
Because ``Bindings.replace`` is copy-on-write, applying a do()-list produces a
fresh effective binding and leaves the original untouched -- so counterfactual
and factual runs share the same coordinate RNG and differ only where the
intervention acts.

This revision adds two things the counterfactual workflow needs:

* ``Scope`` -- a (time interval, actor set, edge set) filter plus an arbitrary
  ``meta`` payload. An operator only transforms the binding when the current
  ``(t, i, j)`` lies in its scope; the applied operators and their metadata are
  recorded on the effective binding so a replay can attribute a divergence to
  the exact intervention that caused it.
* a complete family of override operators (layer / info / discovery / budget /
  preference / policy / cost / gain / shock / objective) that compose in order.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, FrozenSet, List, Mapping, Optional, Tuple

from .bindings import Bindings
from .defaults import StaticCost, MarginalDiscovery, FullInformation, SlidingWindowFilter
from .protocols import History, ResourceVec


@dataclass(frozen=True)
class Scope:
    """Where and when an intervention is active.

    ``t_from`` is inclusive, ``t_to`` exclusive (``None`` = unbounded). An
    empty ``actors`` / ``pairs`` set means "all". A scope is purely declarative
    metadata; the kernel asks ``covers()`` at each step before applying.
    """

    t_from: Optional[int] = None
    t_to: Optional[int] = None
    actors: FrozenSet[int] = frozenset()
    pairs: FrozenSet[Tuple[int, int]] = frozenset()

    def covers(self, t: int, actor: int | None = None,
               pair: Tuple[int, int] | None = None) -> bool:
        if self.t_from is not None and t < self.t_from:
            return False
        if self.t_to is not None and t >= self.t_to:
            return False
        if actor is not None and self.actors and actor not in self.actors:
            return False
        if pair is not None and self.pairs and pair not in self.pairs:
            return False
        return True

    def as_dict(self) -> Dict[str, Any]:
        return dict(t_from=self.t_from, t_to=self.t_to,
                    actors=sorted(self.actors), pairs=sorted(self.pairs))


@dataclass(frozen=True)
class Intervention:
    """A named, composable, scoped do()-operator over (bindings, history, t)."""

    name: str
    transform: Callable[[Bindings, History, int], Bindings]
    scope: Scope = field(default_factory=Scope)
    meta: Mapping[str, Any] = field(default_factory=dict)

    def active(self, t: int) -> bool:
        return self.scope.covers(t)

    def apply(self, b: Bindings, H_t: History, t: int) -> Bindings:
        if not self.active(t):
            return b
        out = self.transform(b, H_t, t)
        # Record which operator fired at this step. Bindings.meta is a plain
        # mapping; we build a fresh one to keep the copy-on-write contract.
        trail = list(out.meta.get("interventions", ()))
        trail.append(dict(name=self.name, t=t, scope=self.scope.as_dict(),
                          meta=dict(self.meta)))
        return out.replace_meta(interventions=tuple(trail))

    def __call__(self, b: Bindings, H_t: History, t: int) -> Bindings:
        return self.apply(b, H_t, t)


def _edge_override(base, pair, impl):
    """Wrap a channel so only ``pair`` is hijacked; other edges use ``base``."""

    class _EdgeDispatcher:
        def __call__(self, u, H_t, a_t, xi_t, i, j, layer, rng):
            if (i, j) == pair:
                return impl(u, H_t, a_t, xi_t, i, j, layer, rng)
            return base(u, H_t, a_t, xi_t, i, j, layer, rng)

    return _EdgeDispatcher()


class do:
    """Fluent builder for an ordered list of interventions.

    Every operator accepts an optional ``scope`` and ``meta`` so a replay can
    both restrict *where* it acts and explain *why* it acted.

    Examples
    --------
    >>> seq = (do().replace_layer(0, 1, custom, t_from=2)
    ...           .filter_for(0, SlidingWindowFilter(2))
    ...           .clamp_budget(0, 3, meta={"reason": "shock"})
    ...           .override_discovery({(0, 1): 1.0}))
    >>> H = run(b, interventions=seq.ops)
    """

    def __init__(self, ops: List[Intervention] | None = None):
        self.ops: List[Intervention] = list(ops or [])

    def add(self, name: str, transform, *, scope: Scope | None = None,
            meta: Mapping[str, Any] | None = None) -> "do":
        return do(self.ops + [Intervention(name, transform, scope or Scope(),
                                            dict(meta or {}))])

    # -- pure slot overrides -------------------------------------------------
    def set(self, slot: str, value, *, scope: Scope | None = None,
            meta: Mapping[str, Any] | None = None) -> "do":
        """Override any single binding slot by name (with scope + metadata)."""
        def transform(b, H, t):
            return b.replace(**{slot: value})
        return self.add(f"set.{slot}", transform, scope=scope, meta=meta)

    def replace_layer(self, i: int, j: int, channel, *, scope: Scope | None = None,
                      meta: Mapping[str, Any] | None = None) -> "do":
        """Hijack the ChannelLayer for edge (i,j) with a custom implementation."""
        def transform(b, H, t):
            return b.replace(channel=_edge_override(b.channel, (i, j), channel))
        s = scope or Scope(pairs=frozenset({(i, j)}))
        return self.add(f"replace_layer({i},{j})", transform, scope=s, meta=meta)

    def filter_for(self, i: int, information_filter, *, scope: Scope | None = None,
                   meta: Mapping[str, Any] | None = None) -> "do":
        def transform(b, H, t):
            base = b.info
            def dispatch(H_t, actor, step):
                if actor == i:
                    return information_filter(H_t, actor, step)
                return base(H_t, actor, step)
            return b.replace(info=dispatch)
        s = scope or Scope(actors=frozenset({i}))
        return self.add(f"filter_for({i})", transform, scope=s, meta=meta)

    def override_discovery(self, p: Mapping[Tuple[int, int], float], *,
                           copula: str | None = None, scope: Scope | None = None,
                           meta: Mapping[str, Any] | None = None) -> "do":
        def transform(b, H, t):
            merged = dict(getattr(b.discovery, "p", {}))
            merged.update(p)
            cop = copula or getattr(b.discovery, "copula", "independent")
            return b.replace(discovery=MarginalDiscovery(p=merged, copula=cop))
        return self.add("override_discovery", transform, scope=scope, meta=meta)

    def override_preference(self, preference, *, scope: Scope | None = None,
                            meta: Mapping[str, Any] | None = None) -> "do":
        return self.set("preference", preference, scope=scope, meta=meta)

    def override_policy(self, policy, *, scope: Scope | None = None,
                        meta: Mapping[str, Any] | None = None) -> "do":
        return self.set("policy", policy, scope=scope, meta=meta)

    def override_cost(self, table, *, scope: Scope | None = None,
                      meta: Mapping[str, Any] | None = None) -> "do":
        return self.set("cost", StaticCost(table=table), scope=scope, meta=meta)

    def override_gain(self, gain, *, scope: Scope | None = None,
                      meta: Mapping[str, Any] | None = None) -> "do":
        return self.set("gain", gain, scope=scope, meta=meta)

    def override_objective(self, objective, *, scope: Scope | None = None,
                           meta: Mapping[str, Any] | None = None) -> "do":
        return self.set("objective", objective, scope=scope, meta=meta)

    def override_shock(self, shock, *, scope: Scope | None = None,
                       meta: Mapping[str, Any] | None = None) -> "do":
        return self.set("shock", shock, scope=scope, meta=meta)

    def override_value(self, value, *, scope: Scope | None = None,
                       meta: Mapping[str, Any] | None = None) -> "do":
        return self.set("value", value, scope=scope, meta=meta)

    def clamp_budget(self, actor: int, amount: float, *, scope: Scope | None = None,
                     meta: Mapping[str, Any] | None = None) -> "do":
        def transform(b, H, t):
            base = dict(b.meta.get("budget_overrides", {}))
            base[str(actor)] = float(amount)
            return b.replace_meta(budget_overrides=base)
        s = scope or Scope(actors=frozenset({actor}))
        return self.add(f"clamp_budget({actor})", transform, scope=s, meta=meta)

    def describe(self) -> List[Dict[str, Any]]:
        """Serialisable list of operators for experiment logs / replay headers."""
        return [dict(name=op.name, scope=op.scope.as_dict(), meta=dict(op.meta))
                for op in self.ops]

    @classmethod
    def from_descriptors(cls, descriptors) -> "do":
        """Rebuild a sequence from ``describe()`` output (names must be known)."""
        seq = cls()
        for d in descriptors:
            seq = seq.set(d["name"].split(".")[-1], None,
                          scope=Scope(**d.get("scope", {})), meta=d.get("meta"))
        return seq


# Backwards-compatible names used by the existing guide/tests.
do.replace_preference = do.override_preference  # type: ignore[attr-defined]


def apply_clamps(budgets: Mapping[int, ResourceVec], b: Bindings):
    """Apply any ``clamp_budget`` overrides recorded on the effective binding."""
    overrides = b.meta.get("budget_overrides", {}) or {}
    if not overrides:
        return budgets
    out = dict(budgets)
    for key, amount in overrides.items():
        i = int(key)
        dim = len(out[i]) if i in out else b.resource_dim
        out[i] = ResourceVec(tuple(min(v, float(amount)) for v in out[i].values)) \
            if i in out else ResourceVec(tuple(float(amount) for _ in range(dim)))
    return out


__all__ = ["Scope", "Intervention", "do", "apply_clamps"]
