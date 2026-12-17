"""Bridge between the engine layer, Mod manifests and the FastAPI server.

A Mod may declare, in ``manifest.json`` under the ``engine`` key, either
built-in default names or explicit Python callables / module paths for each
Protocol slot. This module resolves those declarations into a ``Bindings``
object plus an ordered intervention list, and provides the hooks the server
needs:

  * ``build_bindings(scenario, manifest, folder=None)`` -- used by
    /api/simulate, /api/lint;
  * ``build_runtime(scenario, manifest, folder=None)`` -- same, but also
    returns parsed ``do()`` interventions so the main paths can run the engine;
  * ``scan_contracts()`` -- used by /api/worlds/reload to re-check every Mod's
    custom declarations after a hot reload.

No Mod source is executed at import time; resolution is lazy and validated.
The frozen scientific layer is never imported here.
"""
from __future__ import annotations

import hashlib
import importlib
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any, Dict, List, Mapping, Tuple

from . import defaults as D
from . import sandbox as _sandbox
from .bindings import Bindings
from .guards import audit_bindings
from .interventions import Scope, do
from .protocols import ActionModel, SCOPES

# Public-network sandbox switch. The service entry sets this from
# MEGUMI_SANDBOX_MODE at import time; every resolution path below reads it.
sandbox_mode: bool = False


def set_sandbox_mode(enabled: bool) -> bool:
    global sandbox_mode
    sandbox_mode = bool(enabled)
    return sandbox_mode


def _sb(override: bool | None = None) -> bool:
    return _sandbox.effective(sandbox_mode or override)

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

SLOTS = ("cost", "gain", "value", "info", "shock", "discovery",
         "channel", "objective", "preference", "policy",
         "active_actors", "feasible", "resolver", "visibility")
HOOK_CACHE: Dict[str, Tuple[str, ModuleType]] = {}


def load_hooks(folder: str | Path | None, *, sandbox: bool | None = None, expected_sha256=None) -> ModuleType | None:
    """Load a trusted directory hook or a single-world companion by path.

    Hot reload is supported: the module name embeds the source digest so a
    freshly edited hooks.py always produces a new module object. Syntax or
    runtime errors during execution propagate as structured diagnostics from
    the caller (never silently swallowed). In sandbox mode the import is
    refused outright with a 403-structured diagnostic.
    """
    _sandbox.assert_no_external_code(folder, sandbox_mode=_sb(sandbox))
    if not folder:
        return None
    path = Path(folder)
    if path.is_dir():
        path = path / "hooks.py"
    elif path.suffix != '.py' or path.is_symlink():
        raise ValueError('invalid hook path')
    if path.is_symlink():
        raise ValueError('invalid linked hook')
    if not path.is_file():
        if expected_sha256:
            raise ValueError('missing declared hook')
        return None
    key = str(path.resolve())
    source = path.read_bytes()
    if expected_sha256 and hashlib.sha256(source).hexdigest()!=expected_sha256:
        raise ValueError('hook changed during compilation')
    digest = hashlib.blake2b(source, digest_size=8).hexdigest()
    cached = HOOK_CACHE.get(key)
    if cached and cached[0] == digest:
        return cached[1]
    name = f"megumi_hook_{digest}"
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load hooks from {path}")
    module = importlib.util.module_from_spec(spec)
    exec(compile(source, str(path), "exec"), module.__dict__)
    HOOK_CACHE[key] = (digest, module)
    return module


def has_custom_engine(manifest: Mapping[str, Any] | None) -> bool:
    """Whether a manifest requests engine semantics (overrides or interventions)."""
    if not isinstance(manifest, Mapping):
        return False
    decl = manifest.get("engine")
    if not isinstance(decl, Mapping) or not decl:
        return False
    return (any(k in decl for k in SLOTS) or bool(decl.get("interventions"))
            or decl.get("events") is not None or decl.get("action_model") is not None)


def _resolve(value: Any, slot: str, hooks: ModuleType | None = None,
             *, sandbox: bool | None = None):
    """Resolve a declaration to a callable/class.

    Accepted forms:
      * a live callable (already registered in-process);
      * a built-in short name in DEFAULT_NAMES[slot];
      * ``hooks:attr`` -- an attribute of the Mod's local hooks.py;
      * a fully qualified ``module.path:attr`` string (imported lazily).
    """
    _sandbox.assert_builtin_declaration(value, slot, sandbox_mode=_sb(sandbox))
    if callable(value):
        return _instantiate_class(value, value)
    if isinstance(value, str):
        if value.startswith("hooks:"):
            attr = value.split(":", 1)[1]
            if hooks is None or not hasattr(hooks, attr):
                raise ValueError(f"hooks.py has no callable {attr!r}")
            obj = getattr(hooks, attr)
            if not callable(obj):
                raise ValueError(f"hooks.{attr} is not callable")
            return _instantiate_class(obj, value)
        if ":" in value:
            module_path, attr = value.split(":", 1)
            mod = importlib.import_module(module_path)
            obj = getattr(mod, attr)
            if not callable(obj):
                raise ValueError(f"{value} is not callable")
            return _instantiate_class(obj, value)
        name = DEFAULT_NAMES.get(slot, {}).get(value.lower())
        if name:
            return _instantiate_class(getattr(D, name), value)
    raise ValueError(f"unresolvable engine declaration for {slot}: {value!r}")


def _instantiate_class(obj, label):
    """A declared class (no ctor args) is a hook; instances/functions pass through."""
    if isinstance(obj, type):
        try:
            return obj()
        except TypeError as exc:
            raise ValueError(
                f"{label!r} is a class needing constructor args; expose a "
                f"configured instance or a module-level factory instead") from exc
    return obj


def _parse_interventions(decl, hooks: ModuleType | None,
                         *, sandbox: bool | None = None) -> "do":
    """Turn a declarative intervention list into an ordered ``do()`` sequence.

    Each entry is ``{"op": "<builder>", ...kwargs}``. Bare ``{"set": slot,
    "value": "hooks:fn"}`` entries are also accepted.
    """
    seq = do()
    for item in decl or ():
        if not isinstance(item, Mapping):
            continue
        scope_raw = item.get("scope") or {}
        scope = Scope(**{k: v for k, v in scope_raw.items() if k in
                         ("t_from", "t_to", "actors", "pairs")}) if scope_raw else None
        meta = item.get("meta")
        if "set" in item:
            slot = item["set"]
            value = _resolve(item.get("value"), slot, hooks, sandbox=sandbox)
            seq = seq.set(slot, value, scope=scope, meta=meta)
            continue
        op = item.get("op", "")
        method = getattr(seq, op, None) if isinstance(op, str) and op.isidentifier() and not op.startswith("_") else None
        if method is None:
            raise ValueError(f"unknown intervention op: {op!r}")
        kwargs = {k: v for k, v in item.items() if k not in ("op", "scope", "meta")}
        for key in ("channel", "information_filter", "filter", "policy", "preference",
                    "gain", "shock", "objective", "value"):
            if key in kwargs and isinstance(kwargs[key], str):
                kwargs[key] = _resolve(kwargs[key], key, hooks, sandbox=sandbox)
        if "coupla" in kwargs:  # tolerate a common misspelling
            kwargs["copula"] = kwargs.pop("coupla")
        seq = method(scope=scope, meta=meta, **kwargs)
    return seq


def parse_action_model(raw: Any, hooks: ModuleType | None = None,
                       *, sandbox: bool | None = None) -> ActionModel | None:
    """Parse the declarative ``engine.events`` block into an ``ActionModel``.

    Supported fields: ``simultaneous``, ``default_scope``,
    ``scopes`` (action id -> scope), ``groups`` (name -> actor indices),
    ``mutex`` (list of mutually exclusive action-id lists),
    ``ambient_detection``, ``relay`` and ``bundle_policy`` (a hook reference).
    All fields are optional and validated here so a broken Mod surfaces a
    clear error at lint/reload time instead of mid-simulation.
    """
    if raw is None:
        return None
    if not isinstance(raw, Mapping):
        raise ValueError("engine.events must be a mapping")
    known={"simultaneous","default_scope","scopes","groups","mutex","ambient_detection",
           "relay","receipt_visible","bundle_policy","interventions"}
    if set(raw)-known:
        raise ValueError(f"unsupported engine.events fields {sorted(set(raw)-known)}")
    for key in ('simultaneous','relay','receipt_visible'):
        if key in raw and type(raw[key]) is not bool:
            raise ValueError(f'engine.events.{key} must be boolean')
    if raw.get('bundle_policy') and not raw.get('simultaneous',True):
        raise ValueError('bundle policy requires simultaneous events')
    scopes = {str(k): str(v) for k, v in (raw.get("scopes") or {}).items()}
    unknown = sorted({v for v in scopes.values() if v not in SCOPES})
    if unknown:
        raise ValueError(f"unknown action scope(s): {unknown}; expected {list(SCOPES)}")
    default_scope = str(raw.get("default_scope", "private"))
    if default_scope not in SCOPES:
        raise ValueError(f"unknown default_scope {default_scope!r}; expected {list(SCOPES)}")
    groups = {str(k): tuple(int(x) for x in v)
              for k, v in (raw.get("groups") or {}).items()}
    mutex = tuple(tuple(x) for x in (raw.get("mutex") or ()))
    bundle_policy = None
    if raw.get("bundle_policy"):
        bundle_policy = _resolve(raw["bundle_policy"], "policy", hooks, sandbox=sandbox)
    model = ActionModel(
        simultaneous=bool(raw.get("simultaneous", True)),
        default_scope=default_scope, scopes=scopes, groups=groups, mutex=mutex,
        ambient_detection=float(raw.get("ambient_detection", 0.0)),
        relay=bool(raw.get("relay", True)),
        receipt_visible=bool(raw.get("receipt_visible", False)),
        bundle_policy=bundle_policy,
    )
    if not 0.0 <= model.ambient_detection <= 1.0:
        raise ValueError("engine.events.ambient_detection must lie in [0,1]")
    return model


def build_bindings(scenario, manifest: Mapping[str, Any] | None = None,
                   folder: str | Path | None = None, *,
                   sandbox: bool | None = None) -> Bindings:
    """Construct a Bindings from a ScenarioTemplate + optional Mod manifest."""
    return build_runtime(scenario, manifest, folder, sandbox=sandbox)[0]


def build_runtime(scenario, manifest: Mapping[str, Any] | None = None,
                  folder: str | Path | None = None, *,
                  sandbox: bool | None = None) -> Tuple[Bindings, "do"]:
    """Return ``(Bindings, do-sequence)`` for a scenario + Mod manifest.

    The default binding reproduces the classic model. Custom callables from a
    Mod's ``engine`` block (including ``hooks.py``) are resolved lazily so hot
    reload sees the latest code. ``do()`` interventions are parsed into a
    composable sequence the kernel applies at every step.
    """
    manifest = manifest or {}
    decl = manifest.get("engine", {}) if isinstance(manifest, Mapping) else {}
    if not isinstance(decl,Mapping):
        raise ValueError('engine must be a mapping')
    unknown=set(decl)-set(SLOTS)-{'initial_budget','events','action_model','interventions'}
    if unknown:
        raise ValueError('unsupported engine field '+str(sorted(unknown)))
    sb = _sb(sandbox)
    if sb:
        _sandbox.enforce_shape(scenario)
    _sandbox.assert_no_external_code(folder, sandbox_mode=sb)
    _sandbox.enforce_limits(sandbox_mode=sb, turns=scenario.rounds)
    opts=getattr(scenario,'runtime',None)
    needs_hooks=opts and (opts.parser=='hook' or 'objective' in opts.observation)
    hooks=load_hooks(folder,sandbox=sb,expected_sha256=manifest.get('hook_sha256')) if decl or needs_hooks else None
    actors = list(scenario.actors)
    idx = {name: k for k, name in enumerate(actors)}
    actions = [a.id for a in scenario.action_pool()]
    pairs = [(idx[e.source], idx[e.target]) for e in scenario.edges]
    from runtime.world import resource_layout, StudioPreference
    axes, budgets, costs = resource_layout(scenario)
    cost_table = {key: D.ResourceVec(tuple(map(float,row))) for key,row in costs.items()}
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
        # Studio reporting profile. Generic physical bindings have no score.
        objective=D.CountObjective(),
        preference=StudioPreference(scenario.false_cost, scenario.signal_count),
        resource_dim=len(axes), rounds=scenario.rounds,
        disclosure=float(scenario.controls.visibility),
        accuracy=1.0 - float(scenario.controls.friction),
        meta={"template": manifest.get("name", "unknown")},
    )
    if not decl:
        b = b.replace_meta(actor_budgets={i: (budgets[i] if isinstance(a.budget,dict) else (a.budget,a.attention if a.attention is not None else a.budget))
                                         for i,a in enumerate(scenario.actors.values())},
                           actor_spaces={idx[name]: scenario.actor_actions(name) for name in actors})
    if decl.get("initial_budget") is not None:
        b = b.replace_meta(initial_budget=decl["initial_budget"])
    overrides = {}
    for slot in SLOTS:
        if slot in decl:
            overrides[slot] = _resolve(decl[slot], slot, hooks, sandbox=sb)
    if overrides:
        b = b.replace(**overrides)
    # Optional simultaneous multi-action / broadcast model. The model lives in
    # Bindings.meta so do() interventions and fork() inherit it copy-on-write.
    if sum(x is not None for x in (decl.get('events'),decl.get('action_model'),manifest.get('events')))>1:
        raise ValueError('ambiguous events declaration')
    events_decl = decl.get("events", decl.get("action_model"))
    if events_decl is None and isinstance(manifest, Mapping):
        events_decl = manifest.get("events")
    model = parse_action_model(events_decl, hooks, sandbox=sb)
    if model is not None:
        if set(model.scopes)-set(b.actions) or any(set(g)-set(b.actions) for g in model.mutex):
            raise ValueError('unknown event action')
        if any(set(g)-set(b.actors) for g in model.groups.values()):
            raise ValueError('unknown event actor')
        b = b.replace_meta(action_model=model)
        # In-game do() operators that a JointResolver may mount at runtime.
        library = {}
        for name, spec in ((events_decl or {}).get("interventions") or {}).items():
            library[str(name)] = _parse_interventions(
                spec if isinstance(spec, (list, tuple)) else [spec], hooks,
                sandbox=sb).ops
        if library:
            b = b.replace_meta(intervention_library=library)
    interventions = _parse_interventions(decl.get("interventions"), hooks, sandbox=sb)
    from runtime.world import WorldCompiler
    from schemas import ScenarioTemplate
    if isinstance(scenario,ScenarioTemplate):
        b=WorldCompiler.compile(scenario).bind(b,scenario,decl,hooks)
    _sandbox.enforce_limits(sandbox_mode=sb,turns=b.rounds)
    return b, interventions


def scan_contracts(worlds_module, *, sandbox: bool | None = None) -> Dict[str, Any]:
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
        has_custom = has_custom_engine(manifest)
        if not has_custom:
            results.append(dict(name=name, status="default", has_custom=False))
            continue
        try:
            from runtime.loader import parse
            s, _ = parse(entry["scenario"], entry["ui"])
            folder = entry.get("path")
            b, seq = build_runtime(s, manifest, folder, sandbox=sandbox)
            audit = audit_bindings(b)
            results.append(dict(name=name, status=audit["status"], has_custom=True,
                                checks=len(audit["checks"]),
                                interventions=len(seq.ops),
                                violations=audit["violations"]))
        except Exception as exc:  # structured, never crashes reload
            results.append(dict(name=name, status="error", has_custom=True,
                                error=f"{type(exc).__name__}: {exc}"))
    return dict(worlds=results,
                errors=[w for w in results if w["status"] == "error"])


__all__ = ["build_bindings", "build_runtime", "scan_contracts", "load_hooks",
           "has_custom_engine", "DEFAULT_NAMES", "SLOTS", "_resolve",
           "_parse_interventions", "parse_action_model", "sandbox_mode",
           "set_sandbox_mode"]
