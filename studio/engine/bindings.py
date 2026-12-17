"""Immutable binding of Protocols to implementations -- the injection surface.

A Mod declares which implementation fills each slot. The kernel reads only
this object; it never knows a scenario name or a concrete formula. ``replace``
returns a new binding (copy-on-write), which is how ``do()`` interventions and
timeline forks stay non-destructive.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace as _dc_replace
from typing import Any, Dict, Mapping, Tuple

from . import defaults as D
from .protocols import (
    ChannelLayer, CostFunction, DecisionPreferenceFunction, DiscoveryKernel,
    GainFunction, InformationFilter, ObjectiveUtilityFunction, Policy,
    ShockProcess, ValueSignalFunction,
)


@dataclass(frozen=True)
class Bindings:
    """All generalization functions required by the kernel, fully injectable."""

    cost: CostFunction
    gain: GainFunction
    value: ValueSignalFunction
    info: InformationFilter
    shock: ShockProcess
    discovery: DiscoveryKernel
    channel: ChannelLayer
    objective: ObjectiveUtilityFunction
    preference: DecisionPreferenceFunction
    policy: Policy
    active_actors: Any = None
    feasible: Any = None
    resolver: Any = None
    visibility: Any = None
    actions: Tuple[Any, ...] = ()
    actors: Tuple[int, ...] = ()
    pairs: Tuple[Tuple[int, int], ...] = ()
    resource_dim: int = 2
    rounds: int = 1
    meta: Mapping[str, Any] = field(default_factory=dict)

    def replace(self, **changes) -> "Bindings":
        """Return a new binding with selected slots overridden (never mutates)."""
        allowed = set(self.__dataclass_fields__) - {"meta"}
        unknown = set(changes) - allowed
        if unknown:
            raise ValueError(f"unknown binding slots: {sorted(unknown)}")
        return _dc_replace(self, **changes)

    def replace_meta(self, **entries) -> "Bindings":
        """Copy-on-write update of the metadata mapping (used by do() trails)."""
        merged = dict(self.meta)
        merged.update(entries)
        return _dc_replace(self, meta=merged)

    @classmethod
    def standard(cls, *, actions, actors, pairs, values, cost_table,
                 discovery_p, resource_dim=2, rounds=1, disclosure=1.0,
                 accuracy=0.9, cost=None, gain=None, value=None, info=None,
                 shock=None, policy=None, objective=None, preference=None,
                 channel=None, discovery=None, meta=None,
                 active_actors=None, feasible=None, resolver=None,
                 visibility=None) -> "Bindings":
        """Construct the open-box standard binding (all defaults replaceable)."""
        value_sig = value or D.TableValueSignal(table=values)
        symbol_set = {v for v in values.values() if v not in ("∅", "⊥")}
        layer = D.SymmetricChannelLayer(values=tuple(sorted(symbol_set, key=str)),
                                        accuracy=accuracy, disclosure=disclosure)
        return cls(
            cost=cost or D.StaticCost(table=cost_table),
            gain=gain or D.ZeroGain(dim=resource_dim),
            value=value_sig,
            info=info or D.FullInformation(),
            shock=shock or D.NoShock(),
            discovery=discovery or D.MarginalDiscovery(p=discovery_p),
            channel=channel or layer,
            objective=objective or D.CountObjective(),
            preference=preference or D.FirstComponentPreference(),
            policy=policy or D.UniformPolicy(),
            active_actors=active_actors or D.AllActors(),
            feasible=feasible or D.BudgetFeasible(),
            resolver=resolver or D.StandardResolver(),
            visibility=visibility or D.ScopeVisibility(),
            actions=tuple(actions), actors=tuple(actors), pairs=tuple(pairs),
            resource_dim=resource_dim, rounds=rounds, meta=meta or {},
        )
