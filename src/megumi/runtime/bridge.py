"""Read-only diagnostics on compiled worlds."""
from __future__ import annotations

from collections import Counter
from typing import Any, Dict, Mapping, Sequence, Tuple

from .adapter import build_runtime, has_custom_engine
from megumi.kernel.bindings import Bindings
from megumi.kernel.guards import ContractViolation, RuntimeGuard, audit_bindings
from megumi.kernel.interventions import do
from megumi.kernel.kernel import run as engine_run, replay as engine_replay, terminal_preference
from megumi.kernel.multiaction import action_model
from megumi.kernel.rng import validate_seed
from megumi.kernel.events import describe_events


def _step_fn(b):
    """Whether the declarative simultaneous / broadcast model is active.

    The kernel's phase barrier reads ``meta['action_model']`` itself, so no
    alternative step function is injected here.
    """
    model = action_model(b)
    return bool(model and model.simultaneous)


def _actor_names(s) -> list:
    return list(s.actors)


def _edge_keys(s) -> list:
    return [f"{e.source}->{e.target}" for e in s.edges]


def engine_summary(s, manifest, folder=None, *, seed: int = 20261215,
                   paths: int = 64, guard: bool = True,
                   sandbox: bool | None = None) -> Dict[str, Any]:
    """Run ``paths`` counterfactual episodes of a Mod through the engine.

    Every episode is an independent coordinate stream (``episode_id``), so the
    aggregate reflects the custom hooks / interventions deterministically for a
    fixed seed. The returned dict is JSON-safe and self-describing.
    """
    validate_seed(seed)
    from megumi.kernel.sandbox import enforce_limits
    enforce_limits(sandbox_mode=sandbox, turns=s.rounds*max(1,len(s.runtime.phases) if s.runtime else 1), episodes=paths)
    b, seq = build_runtime(s, manifest, folder, sandbox=sandbox)
    g = RuntimeGuard() if guard else None
    sfn = _step_fn(b)
    model = action_model(b)
    actor_names = _actor_names(s)
    edge_keys = _edge_keys(s)
    pref_totals = {name: 0.0 for name in actor_names} if b.preference is not None else {}
    obj_dim: Dict[str, int] = {}
    obs_counter: Counter = Counter()
    action_counter: Counter = Counter()
    disc_counter: Counter = Counter()
    errors: list = []
    event_log: list = []
    scope_counter: Counter = Counter()
    relay_count = 0

    from megumi.runtime.session import scripted_history
    from megumi.replay.bundle import history_fingerprint
    fingerprints=[]
    for ep in range(paths):
        try:
            H = scripted_history(b,seed=seed,episode_id=ep,interventions=seq.ops,guard=g)
            if ep<5:
                fingerprints.append(history_fingerprint(H))
        except ContractViolation as exc:
            errors.append(exc.detail)
            break
        if sfn and ep == 0:
            event_log = describe_events(H)
            relay_count = sum(1 for row in event_log if row["relay_from"])
            for row in event_log:
                scope_counter[row["scope"]] += len(row["targets"]) or 1
        for i, name in enumerate(actor_names):
            if b.preference is not None:
                pref_totals[name] += terminal_preference(b, H, i)
            if b.objective is not None:
                obj_dim[name] = len(b.objective(H, i))
        for rec in H:
            # b.pairs and s.edges share the same order (see adapter.build_runtime).
            for (i,j,_), symbol in rec.event_observations.items():
                edge = f"{actor_names[i]}->{actor_names[j]}"
                obs_counter[(edge, str(symbol))] += 1
                disc_counter[(edge, int(symbol != '∅'))] += 1
            for i, name in enumerate(actor_names):
                for ev in rec.events[i]:
                    action_counter[(name, str(ev.action_id))] += 1

    def _freq(counter, limit=64):
        return [dict(key=list(k) if isinstance(k, tuple) else str(k), count=n)
                for k, n in counter.most_common(limit)]

    episodes = max(1, ep if errors else paths)
    return dict(
        backend="immutable-engine",
        custom=has_custom_engine(manifest),fingerprints=fingerprints,
        seed=seed, paths=paths, rounds=b.rounds,
        interventions=seq.describe(),
        actors=actor_names, edges=edge_keys,
        preference={name: round(v / episodes, 6) for name, v in pref_totals.items()},
        objective_dim=obj_dim,
        observations=_freq(obs_counter),
        discoveries=_freq(disc_counter),
        actions=_freq(action_counter),
        events=dict(enabled=bool(sfn),
                    model=dict(simultaneous=bool(model and model.simultaneous),
                               resource_names=list(b.meta.get("resource_names",())),
                               default_scope=model.default_scope if model else "private",
                               scopes=dict(model.scopes) if model else {},
                               mutex=[list(g) for g in (model.mutex if model else ())],
                               groups={k: list(v) for k, v in
                                       (model.groups.items() if model else {})},
                               ambient_detection=model.ambient_detection if model else 0.0),
                    scopes=dict(scope_counter), relays=relay_count,
                    log=event_log[:200]),
        contract=dict(status="error" if errors else "ok", violations=errors),
    )


def engine_contract(s, manifest, folder=None, *, seed: int = 20261215,
                    steps: int = 2, sandbox: bool | None = None) -> Dict[str, Any]:
    """Static audit + a short guarded run so bad hook *outputs* are caught.

    Complements ``audit_bindings`` (which probes shapes) by actually executing
    the kernel with a RuntimeGuard, locating violations at module/function/t.
    """
    validate_seed(seed)
    from megumi.kernel.sandbox import enforce_limits
    enforce_limits(sandbox_mode=sandbox, turns=s.rounds*max(1,len(s.runtime.phases) if s.runtime else 1), episodes=1)
    b, seq = build_runtime(s, manifest, folder, sandbox=sandbox)
    sfn = _step_fn(b)
    try:
        audit = audit_bindings(b)
    except Exception as exc:  # resolution errors are structured too
        return dict(status="error", checks=[],
                    violations=[dict(code="resolution_error",
                                     message=f"{type(exc).__name__}: {exc}")])
    violations = list(audit["violations"])
    runtime_ok = True
    if steps > 0:
        g = RuntimeGuard()
        try:
            engine_run(b, seed=seed, episode_id=0, interventions=seq.ops[:1],
                       guard=g, step_fn=None)
            # Run factual + first operator; the guard inspects every step.
            engine_run(b, seed=seed, episode_id=0, guard=g, step_fn=None)
        except ContractViolation as exc:
            runtime_ok = False
            violations.append(exc.detail)
    status = "error" if (violations or not runtime_ok) else audit["status"]
    return dict(status=status, checks=audit["checks"], violations=violations,
                runtime_steps=steps, interventions=len(seq.ops))


def engine_counterfactual(s, manifest, folder=None, *, seed: int = 20261215,
                          from_step: int = 0, interventions=(),
                          actor: str | None = None,
                          sandbox: bool | None = None) -> Dict[str, Any]:
    """Replay a Mod from ``from_step`` under do() operators via native CRN.

    Returns per-actor decision-preference deltas (single-step regret) and the
    step indices where the counterfactual diverges from the factual trajectory.
    """
    from megumi.interventions import parse_interventions
    from .adapter import load_hooks
    validate_seed(seed)
    from megumi.kernel.sandbox import enforce_limits
    enforce_limits(sandbox_mode=sandbox, turns=s.rounds*max(1,len(s.runtime.phases) if s.runtime else 1), episodes=1)
    b, seq = build_runtime(s, manifest, folder, sandbox=sandbox)
    sfn = _step_fn(b)
    if interventions and isinstance(next(iter(interventions)), dict):
        ops = parse_interventions(interventions, load_hooks(folder, sandbox=sandbox),
                                    sandbox=sandbox).ops
    else:
        ops = list(interventions)
    from megumi.runtime.session import scripted_history
    from megumi.replay.bundle import scripted_bindings
    factual = scripted_history(b, seed=seed, interventions=seq.ops)
    if not 0 <= from_step <= len(factual):
        raise ValueError('invalid fork step')
    from megumi.replay.initial import initialize
    b, _ = initialize(b, seed, 0, None)
    fixed=scripted_bindings(b,{(r.t,i): tuple(e.action_id for e in row)
                         for r in factual for i,row in r.events.items()})
    ops = [*seq.ops, *ops]
    prefix, branch = engine_replay(fixed, seed, factual, from_step=from_step, interventions=ops)
    names = _actor_names(s)
    deltas: Dict[str, float] = {}
    for i, name in enumerate(names if b.preference is not None else ()):
        deltas[name] = round(float(terminal_preference(b, branch, i)
                                   - terminal_preference(b, factual, i)), 6)
    diff_steps = [k for k in range(min(len(factual), len(branch)))
                  if factual[k] != branch[k]]
    return dict(backend="immutable-engine", seed=seed, from_step=from_step,
                interventions=[op.name if hasattr(op, "name") else str(op) for op in ops],
                regret=deltas if actor is None or not deltas else {actor: deltas[actor]},
                diverged_steps=diff_steps, steps=len(branch))


__all__ = ["engine_summary", "engine_contract", "engine_counterfactual"]
