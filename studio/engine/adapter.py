"""Bridge between the engine layer, Mod manifests and the FastAPI server.

A Mod may declare, in ``manifest.json`` under the ``engine`` key, either
built-in default names or explicit Python callables / module paths for each
Protocol slot. This module resolves those declarations into a ``Bindings``
object and provides the two hooks the server needs:

  * ``build_bindings(scenario, manifest)`` -- used by /api/simulate, /api/lint;
  * ``scan_contracts()`` -- used by /api/worlds/reload to re-check every Mod's
    custom engine declarations after a hot reload.

No Mod source is executed at import time; resolution is lazy and validated.
The frozen scientific layer is never imported here.
"""
from __future__ import annotations

import importlib
import json
from pathlib import Path
from typing import Any, Dict, Mapping

from . import defaults as D
from .bindings import Bindings
from .guards import audit_bindings

DEFAULT_NAMES = {
    "cost": {"static": "StaticCost", "context": "ContextCost"},
    "gain": {"zero": "ZeroGain", "baseline": "BaselineGain"},
    "value": {"table": "TableValueSignal", "constant": "ConstantValueSignal"},
    "info": {"full": "FullInformation", "window": "SlidingWindowFilter",
             "truncate": "TruncatedFilter"},
    "shock": {"none": "NoShock", "discrete": "DiscreteShock", "exogenous": "ExogenousShock"},
    "discovery": {"marginal": "MarginalDiscovery"},
    "channel": {"symmetric": "SymmetricChannelLayer", "context": "ContextChannel"},
    "objective": {"count": "CountObjective"},
    "preference": {"first": "FirstComponentPreference", "risk": "RiskPreference"},
    "policy": {"uniform": "UniformPolicy"},
}


def _resolve(value: Any, slot: str):
    """Resolve a declaration to a callable/class.

    Accepted forms:
      * a live callable (already registered in-process);
      * a built-in short name in DEFAULT_NAMES[slot];
      * a fully qualified ``module.path:attr`` string (imported lazily).
    """
    if callable(value):
        return value
    if isinstance(value, str):
        if ":" in value:
            module_path, attr = value.split(":", 1)
            mod = importlib.import_module(module_path)
            obj = getattr(mod, attr)
            if not callable(obj):
                raise ValueError(f"{value} is not callable")
            return obj
        name = DEFAULT_NAMES.get(slot, {}).get(value.lower())
        if name:
            return getattr(D, name)
    raise ValueError(f"unresolvable engine declaration for {slot}: {value!r}")


def build_bindings(scenario, manifest: Mapping[str, Any] | None = None) -> Bindings:
    """Construct a Bindings from a ScenarioTemplate + optional Mod manifest.

    The default binding reproduces the classic model; the ``engine`` block of
    the manifest may override any slot by name or by a module path. Custom
    callables are resolved lazily so hot reload sees the latest code.
    """
    manifest = manifest or {}
    decl = manifest.get("engine", {}) if isinstance(manifest, Mapping) else {}
    actors = list(scenario.actors)
    idx = {name: k for k, name in enumerate(actors)}
    actions = [a.id for a in scenario.action_pool()]
    pairs = [(idx[e.source], idx[e.target]) for e in scenario.edges]
    cost_table = {a.id: D.ResourceVec(tuple(float(a.cost[k]) for k in range(len(a.cost))))
                  for a in scenario.action_pool()}
    # Value table keyed by (sender, receiver, action) -> first action signal.
    values: Dict[tuple, Any] = {}
    for e in scenario.edges:
        i, j = idx[e.source], idx[e.target]
        for a in scenario.action_pool():
            values[(i, j, a.id)] = -1 if a.signal is None else a.signal
    discovery_p = {(idx[e.source], idx[e.target]): float(e.detection) for e in scenario.edges}
    values = {k: v for k, v in values.items() if v >= 0}
    b = Bindings.standard(
        actions=actions, actors=tuple(idx.values()), pairs=tuple(pairs),
        values=values, cost_table=cost_table, discovery_p=discovery_p,
        resource_dim=2, rounds=scenario.rounds,
        disclosure=float(scenario.controls.visibility),
        accuracy=1.0 - float(scenario.controls.friction),
        meta={"template": manifest.get("name", "unknown")},
    )
    overrides = {}
    for slot in ("cost", "gain", "value", "info", "shock", "discovery",
                 "channel", "objective", "preference", "policy"):
        if slot in decl:
            overrides[slot] = _resolve(decl[slot], slot)
    return b.replace(**overrides) if overrides else b


def scan_contracts(worlds_module) -> Dict[str, Any]:
    """Re-resolve and audit every installed Mod's engine declaration.

    Used by /api/worlds/reload: returns per-world contract status so a bad
    custom implementation surfaces as a structured diagnostic, never a crash
    of the reload endpoint.
    """
    results = []
    for item in worlds_module.listing():
        name = item["name"]
        entry = worlds_module.read(name)
        if entry is None:
            continue
        manifest = entry.get("manifest", {})
        if not isinstance(manifest, Mapping) or "engine" not in manifest:
            results.append(dict(name=name, status="default", has_custom=False))
            continue
        try:
            from schemas.simulate import parse
            s, _ = parse(entry["scenario"], entry["ui"])
            b = build_bindings(s, manifest)
            audit = audit_bindings(b)
            results.append(dict(name=name, status=audit["status"], has_custom=True,
                                checks=len(audit["checks"]),
                                violations=audit["violations"]))
        except Exception as exc:  # structured, never crashes reload
            results.append(dict(name=name, status="error", has_custom=True,
                                error=f"{type(exc).__name__}: {exc}"))
    return dict(worlds=results,
                errors=[w for w in results if w["status"] == "error"])


__all__ = ["build_bindings", "scan_contracts", "DEFAULT_NAMES", "_resolve"]
