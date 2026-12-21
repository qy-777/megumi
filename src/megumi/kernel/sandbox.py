"""Public-network sandbox policy: no external Python, hard caps, real timeout.

When ``MEGUMI_SANDBOX_MODE=1`` the service refuses to import a Mod's
``hooks.py`` or any ``module:attr`` callable, and every engine/solver request is
bounded by turn / episode / iteration caps plus a wall-clock timeout breaker.
Violations raise ``SandboxLimitError`` with a JSON-safe ``detail`` carrying an
explicit ``status`` (403 for forbidden code, 400 for exceeded limits), so the
HTTP layer can return a structured error instead of silently degrading.
"""
from __future__ import annotations

import os
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping

SANDBOX_ENV = "MEGUMI_SANDBOX_MODE"


@dataclass(frozen=True)
class SandboxLimits:
    max_turns: int = 12
    max_episodes: int = 64
    max_solver_iters: int = 200
    request_timeout_s: float = 8.0


LIMITS = SandboxLimits()


def configure_from_env(environ: Mapping[str, str] | None = None) -> bool:
    """Read the environment switch once at service startup."""
    raw = (os.environ if environ is None else environ).get(SANDBOX_ENV, "")
    return str(raw).strip().lower() in ("1", "true", "yes", "on")


def effective(override: bool | None) -> bool:
    return configure_from_env() or bool(override)


class SandboxLimitError(Exception):
    """Structured, HTTP-ready sandbox refusal (never a silent fallback)."""

    def __init__(self, code: str, message: str, *, status: int = 400, **context):
        super().__init__(message)
        self.code = code
        self.status = status
        self.detail = dict(code=code, message=message, status=status,
                           sandbox=True, **context)


def enforce_limits(*, sandbox_mode: bool, turns: int | None = None,
                   episodes: int | None = None, solver_iters: int | None = None,
                   limits: SandboxLimits | None = None) -> dict:
    """Reject oversized requests before any engine work starts."""
    if not effective(sandbox_mode):
        return dict(sandbox=False)
    limits = limits or LIMITS
    for field, value, cap in (("max_turns", turns, limits.max_turns),
                              ("max_episodes", episodes, limits.max_episodes),
                              ("max_solver_iters", solver_iters, limits.max_solver_iters)):
        if value is None:
            continue
        if not isinstance(value, (int, float)) or value < 0:
            raise SandboxLimitError("invalid_limit_value",
                                    f"{field} must be a non-negative number",
                                    field_path=f"request.{field}", requested=value)
        if value > cap:
            raise SandboxLimitError(
                "sandbox_limit_exceeded",
                f"sandbox limit exceeded: {field}={value} > {cap}",
                status=400, field_path=f"request.{field}",
                requested=value, limit=cap,
                violated_invariant=f"{field} <= {cap}")
    return dict(sandbox=True, limits=dict(max_turns=limits.max_turns,
                                          max_episodes=limits.max_episodes,
                                          max_solver_iters=limits.max_solver_iters,
                                          request_timeout_s=limits.request_timeout_s))


def assert_no_external_code(folder: str | Path | None, *, sandbox_mode: bool,
                            field_path: str = "manifest.engine.hooks") -> None:
    """Refuse a Mod shipping executable Python BEFORE importing anything."""
    if not effective(sandbox_mode) or not folder:
        return
    path = Path(folder) if Path(folder).is_file() else Path(folder) / "hooks.py"
    if path.is_file():
        raise SandboxLimitError(
            "sandbox_external_code_forbidden",
            f"external hooks.py is forbidden in sandbox mode: {path}",
            status=403, file="hooks.py", field_path=field_path,
            violated_invariant="no dynamic import/execution of Mod Python")


def assert_builtin_declaration(value: Any, slot: str, *, sandbox_mode: bool) -> None:
    """Only whitelisted built-in short names are legal sandbox declarations."""
    if not effective(sandbox_mode):
        return
    if isinstance(value, str) and (value.startswith("hooks:") or ":" in value):
        raise SandboxLimitError(
            "sandbox_external_code_forbidden",
            f"megumi.kernel.{slot} declares external Python {value!r}; sandbox allows "
            f"whitelisted built-ins and declarative configuration only",
            status=403, file="manifest.json", field_path=f"manifest.engine.{slot}",
            value=value,
            violated_invariant="engine slots resolve to DEFAULT_NAMES only")
    if callable(value):
        raise SandboxLimitError(
            "sandbox_external_code_forbidden",
            f"megumi.kernel.{slot} passes a live callable; sandbox allows built-in names only",
            status=403, file="manifest.json", field_path=f"manifest.engine.{slot}",
            violated_invariant="engine slots resolve to DEFAULT_NAMES only")


from contextvars import ContextVar, copy_context
from contextlib import contextmanager

deadline = ContextVar("deadline", default=float("inf"))


def check_deadline():
    if time.monotonic() >= deadline.get():
        raise SandboxLimitError("sandbox_request_timeout", "request deadline exceeded", status=400)


@contextmanager
def request_budget(seconds=None):
    """Cooperative deadline for synchronous SDK entrypoints, including WASM."""
    if not effective(False):
        yield
        return
    seconds=LIMITS.request_timeout_s if seconds is None else seconds
    token=deadline.set(min(deadline.get(),time.monotonic()+seconds))
    try:
        check_deadline()
        yield
    finally:
        deadline.reset(token)


def call_with_timeout(fn: Callable, *args, sandbox_mode: bool,
                      timeout_s: float | None = None, **kwargs):
    """Wall-clock breaker: a hung/huge request becomes a 400, not a stall."""
    cap = LIMITS.request_timeout_s if timeout_s is None else float(timeout_s)
    if not effective(sandbox_mode):
        return fn(*args, **kwargs)
    started = time.monotonic()
    pool = ThreadPoolExecutor(max_workers=1)
    try:
        ctx = copy_context()
        ctx.run(deadline.set, min(deadline.get(), started + cap))
        future = pool.submit(ctx.run, fn, *args, **kwargs)
        try:
            return future.result(timeout=cap)
        except FutureTimeout as exc:
            future.cancel()
            raise SandboxLimitError(
                "sandbox_request_timeout",
                f"request exceeded the {cap}s sandbox deadline",
                status=400, field_path="request.timeout_s", limit=cap,
                elapsed_s=round(time.monotonic() - started, 4),
                violated_invariant=f"wall clock <= {cap}s") from exc
    finally:
        pool.shutdown(wait=False, cancel_futures=True)


__all__ = ["SANDBOX_ENV", "SandboxLimits", "LIMITS", "configure_from_env",
           "effective", "SandboxLimitError", "enforce_limits",
           "assert_no_external_code", "assert_builtin_declaration",
           "call_with_timeout"]


def _menu_bound(actions, gates):
    """Upper bound simultaneous alternatives for ANY state, including after a fork."""
    # On each field, sweep half-open [at_least, below) intervals. Missing
    # constraints always count. Other predicates can only remove choices.
    # Never assume a particular clock, progression, or distribution of state.
    events = {}
    for action in actions:
        gate = gates.get(action.id)
        if gate:
            for key in gate.at_least.keys() & gate.below.keys():
                lo, hi = gate.at_least[key], gate.below[key]
                if lo < hi:
                    events.setdefault(key, []).extend(((lo, 1), (hi, -1)))
    bound = len(actions)
    for points in events.values():
        peak = count = len(actions) - len(points) // 2
        for _, delta in sorted(points):  # Ends precede starts at equal values.
            count += delta
            peak = max(peak, count)
        bound = min(bound, peak)
    return bound


def _received_bound(actions, gates):
    """After proving single choice for all senders, count one symbol per sender."""
    counts = {}
    unconditional = 0
    for action in actions:
        gate = gates.get(action.id)
        cue = gate.received if gate else None
        if not cue or cue.within != 1:
            unconditional += 1
            continue
        row = counts.setdefault(cue.sender, {})
        for symbol in set(cue.symbols):
            row[symbol] = row.get(symbol, 0) + 1
    return unconditional + sum(max(row.values()) for row in counts.values())


def _bounded_phases(s, pool, steps):
    """Extra sandbox envelope for declarative, single-choice phased worlds."""
    rt = s.runtime
    if not rt or len(rt.phases) < 2:
        return False
    if len(pool) > 128 or s.signal_count > 96 or len(s.edges) > 32:
        return False
    # Include absorbing contact, even for a deterministic channel. Bound
    # both allocation per layer and cumulative matrix work across steps.
    cells = max(1, len(s.edges)) * (s.signal_count + 1)**2
    if cells > 65536 or cells * steps > 524288:
        return False
    if rt.channel_modifiers and 'channel' in rt.observation:
        return False
    # Retain the original phased envelope for unfactored catalogs.
    if len(pool) * len(s.actors) * steps > 64 * 12 * LIMITS.max_turns:
        return False
    work = [a for a in pool if not a.silent]
    if len(pool) - len(work) != 1 or any(not isinstance(a.cost, dict) for a in work):
        return False
    axes = {k for a in pool if isinstance(a.cost, dict) for k in a.cost}
    menus = []
    for name, actor in s.actors.items():
        if not isinstance(actor.budget, dict):
            return False
        axes.update(actor.budget)
        if len(axes) > 8:
            return False
        owned = set(s.actor_actions(name))
        choices = [a for a in work if a.id in owned]
        # A common positive resource exhausted by every choice precludes
        # all pairs and repeats. Standard gains are zero, renewal only
        # cancels consumption, and budget clamps cannot increase capacity.
        if choices and not any(
                amount > 0 and all(a.cost.get(axis, 0) >= amount for a in choices)
                for axis, amount in actor.budget.items()):
            return False
        menus.append(choices)
    widths = [_menu_bound(menu, rt.availability) for menu in menus]
    if max(widths) <= 12:
        return True
    # Only pool work across disjoint repertoires. One previous event per
    # sender can enable several replies, but cannot carry two symbols.
    ids = [a.id for menu in menus for a in menu]
    if len(set(ids)) != len(ids):
        return False
    widths = [min(n, _received_bound(menu, rt.availability))
              for n, menu in zip(widths, menus)]
    peak = max(widths)
    # legal_bundles scans n roots and at most n(n+1)/2 second choices.
    # Keep the existing worst case of 12 seats with 12 choices each, the
    # per-seat episode budget, and the width-weighted channel work bound.
    return (sum(n * (n + 3) for n in widths) <= 12 * 12 * (12 + 3)
            and peak * steps <= 12 * LIMITS.max_turns
            and peak * cells * steps <= 12 * 524288)


def _shared_channel_work(s, steps, deliveries=512):
    """Bound long, factored runs using actual resident profiles and sampled rows.

    Only usable together with the factored proof (charge at least 512 deliveries). Standard
    execution samples three rows per delivery, never multiplies matrices.
    Reserve a full cubic pass, per-edge cue checks and full resident matrix
    scans per step. Expanded projections and dynamic matrices stay excluded.
    """
    rt=s.runtime
    if (not rt or steps<=LIMITS.max_turns or len(s.edges)>32 or
            'channel' in rt.observation or rt.channel_modifiers):
        return False
    width=s.signal_count+1
    variants=max(1,len({e.channel_key(s.actors) for e in s.edges}))
    cells=3*variants*width**2
    return (cells<=32768 and
            width**3+3*len(s.edges)*width**2+cells*steps+3*width*max(512,deliveries)<=524288)


def _factored(s, pool, steps):
    """Bound the actual per-seat scans, shared matrices and possible event work."""
    rt = s.runtime
    if (not rt or not rt.systems or not rt.systems.families
            or len(pool)>64*12 or len(s.edges)>64):
        return False
    if len(s.edges)*steps>512 and not _shared_channel_work(s,steps,len(s.edges)*steps):
        return False
    width = s.signal_count+1
    wide = s.signal_count>32
    # A fully occupied alphabet under the identity fast path needs one immutable
    # matrix. Reserve a full cubic preflight plus sampled rows and the resident matrix.
    identity_budget=(wide and s.shared_identity() and 'channel' not in rt.observation
                     and len({a.signal for a in pool if a.signal is not None})==s.signal_count
                     and width**3+width**2+3*width*len(s.edges)*steps<=524288)
    if wide:
        # A shared identity has one resident matrix, one entry per sampled
        # row and no matrix products. Reserve even a cubic pass per step
        # against the existing phased workspace. Projected rows expand at
        # both endpoints and cannot be charged at the shared rate.
        if not identity_budget and (width**3*steps>524288 or not s.shared_identity()) and not _shared_channel_work(s,steps):
            return False
        if 'channel' in rt.observation and 2*len(s.edges)*width**2>32768:
            return False
    if 'channel' in rt.observation and (rt.channel_modifiers or len(s.edges)*s.signal_count**2>32768):
        return False
    # Count declared variants separately unless they share a family's
    # costs, value, verification and multiplicity. All logical IDs still
    # count against per-seat masks and the aggregate registry bound.
    families = {a:k for k,ids in rt.systems.families.items() for a in ids}
    prototypes = set()
    axes = set()
    work = {}
    for a in pool:
        if not a.silent:
            if not isinstance(a.cost,dict):
                return False
            axes.update(a.cost)
            work[a.id] = a
        if a.id in families:
            prototypes.add((families[a.id], tuple(sorted(a.cost.items())),
                            a.signal, a.verify, a.max_per_step))
        else:
            prototypes.add(a.id)
    if len(pool)-len(work)!=1:
        return False
    cells = width**2 if wide and s.shared_identity() else len({e.channel_key(s.actors) for e in s.edges})*width**2
    if cells>32768 or cells*steps>524288:
        return False
    # Never infer reachability from initial conditions or one sampled history.
    # A common resource gives a structural bound even if every gate opens.
    from decimal import Decimal
    fanout = {name:sum(e.source==name for e in s.edges) for name in s.actors}
    deliveries = 0
    for name,actor in s.actors.items():
        ids = set(s.actor_actions(name))
        if len(ids)>64 or not isinstance(actor.budget,dict):
            return False
        axes.update(actor.budget)
        if len(axes)>8:
            return False
        choices = [work[a] for a in ids if a in work]
        if not choices:
            continue
        maximum = 8 if rt.compact_plans else 1
        for count in range(1,maximum+1):
            if any(all(Decimal(str(a.cost.get(axis,0)))*(count+1)>Decimal(str(amount))
                       for a in choices) for axis,amount in actor.budget.items()):
                break
        else:
            return False
        deliveries += count*fanout[name]
    total=max(len(s.edges),deliveries)*steps
    if len(prototypes)>64 or (identity_budget and width**3*steps>524288):
        # Charge fully expanded single-choice plans including the complete
        # replay, even for short runs. Never infer legality from one history.
        if rt.compact_plans or deliveries>len(s.edges):
            return False
        if steps<=LIMITS.max_turns:
            _session_work(s,pool,steps,True,verified_channels=True)
    return total<=512 or (total<=8192 and _shared_channel_work(s,steps,total))


def _session_work(s,pool,steps,standard,*,verified_channels):
    """Bound complete replay as well as one interactive slice. No reachability guesses."""
    from fractions import Fraction
    from math import comb

    def bound(key,value,cap):
        if value>cap:
            raise SandboxLimitError('sandbox_limit_exceeded',
                f'sandbox long-session {key} exceeds {cap}',field_path='runtime.'+key,
                requested=min(value,2**53-1),limit=cap)

    seats=len(s.actors)
    # Replay's existing coordinate envelope includes inactive seats.
    bound('action_rows',steps*seats,24*12*12)
    if not standard:
        raise SandboxLimitError('sandbox_limit_exceeded','long sessions require standard bindings')
    rt=s.runtime
    active={n:steps for n in s.actors}
    if rt and rt.phases:
        active={n:s.rounds*sum(n in phase.active for phase in rt.phases) for n in s.actors}
    if not verified_channels:
        bound('matrix_cells',max(1,len(s.edges))*(s.signal_count+1)**2*steps,524288)
    bound('menu_scans',len(pool)*sum(active.values()),131072)
    scans=events=deliveries=0
    single=(not any(isinstance(a.budget,dict) for a in s.actors.values())
            and not any(isinstance(a.cost,dict) or a.max_per_step for a in pool)
            and not (rt and (rt.channels or rt.mutex or rt.compact_plans
                             or (rt.systems and rt.systems.commitments))))
    actions={a.id:a for a in pool if not a.silent}
    for name,actor in s.actors.items():
        if not active[name]:
            continue
        own=[actions[k] for k in set(s.actor_actions(name)) if k in actions]
        budget=actor.budget if isinstance(actor.budget,dict) else dict(
            time=actor.budget,attention=actor.attention if actor.attention is not None else 3*s.rounds)
        costs=[a.cost if isinstance(a.cost,dict) else dict(zip(('time','attention'),a.cost)) for a in own]
        # Sum individual multiplicities, tightened by every common resource.
        copies=0
        for a,c in zip(own,costs):
            limits=[Fraction(str(budget.get(k,0)))//Fraction(str(v)) for k,v in c.items() if v]
            if a.max_per_step:
                limits.append(a.max_per_step)
            copies+=min(limits)
        for k,v in budget.items():
            least=min((c.get(k,0) for c in costs),default=0)
            if least:
                copies=min(copies,Fraction(str(v))//Fraction(str(least)))
        if single:
            copies=1
        bound('bundle_width',copies,512)
        n=len(own)
        if rt and rt.bounded and copies<=1 and any(
                all(2*Fraction(str(c.get(k,0)))>Fraction(str(v)) for c in costs)
                for k,v in budget.items()):
            # legal_bundles proves the same saturated axis before any search.
            scans+=active[name]*n
        elif not (rt and rt.compact_plans):
            # With a single option, enumerating prefixes also copies tuples.
            scans+=active[name]*comb(n+copies,copies)*max(1,n,copies)
        count=max(1,copies)*active[name]
        events+=count
        deliveries+=count*sum(e.source==name for e in s.edges)
    bound('plan_search',scans,500000)
    bound('event_records',events,16384)
    bound('delivery_records',deliveries,8192)
    # Every seat projection may scan all earlier records, including lost events.
    bound('history_work',steps*seats*(steps+deliveries),4194304)
    if rt:
        sys=rt.systems
        rules=len(rt.effects)+len(rt.initial_state)+len(rt.mutex)
        if sys:
            rules+=len(sys.exchanges)+len(sys.processes)+len(sys.commitments)+len(sys.transfers)
            bound('transfer_scans',events*len(sys.transfers),500000)
        bound('rule_steps',steps*rules,131072)
        cues=sum((1 if g.received else 0)+sum(bool(n.received) for n in
                 (g.condition.nodes() if g.condition else ())) for g in rt.availability.values())
        bound('evidence_scans',cues*steps*max(1,deliveries),8388608)
        bound('scheduled_work',sum(bool(r.delay) for r in rt.effects)*steps**2,2097152)

    return deliveries


def bounded_work(s, pool, steps, standard=True):
    """Count resident IDs, rows, per-seat scans and maximum event fanout."""

    def bound(key,value,cap):
        if value>cap:
            raise SandboxLimitError('sandbox_limit_exceeded',
                f'bounded {key} exceeds {cap}',field_path='runtime.'+key,
                requested=value,limit=cap)

    edges=len(s.edges)
    bound('edges',edges,64)
    bound('registry',len(pool),64*12)
    owned=sum(len(s.actor_actions(n)) for n in s.actors)
    bound('ownership',owned,64*12)
    bound('menu_scans',owned*steps,131072)
    width=s.signal_count+1
    bound('symbol_scans',width*max(1,edges)*steps,524288)
    deliveries=_session_work(s,pool,steps,standard,verified_channels=True)
    if s.sparse_eligible():
        # Charge every input record and reference. Identical compiled layers
        # share their lookup table, never their random draw.
        entries=sum(len(e.shifts) for e in s.edges)
        bound('shift_cells',4*entries,32768)
        profiles={e.channel_key(s.actors):e for e in s.edges}
        rows=sum(len(e.shifts) for e in profiles.values())
        cells=3*edges+4*rows
        bound('matrix_cells',cells,32768)
        # Three passes to split by layer, sort once, then check protected
        # cues on every edge. At most three columns per sampled layer.
        work=4*entries+rows*max(1,rows.bit_length())+cells+3*3*deliveries
    else:
        variants=len({e.channel_key(s.actors) for e in s.edges})
        cells=3*variants*width**2
        bound('matrix_cells',cells,32768)
        work=3*max(1,edges)*width**2*steps+3*width*deliveries
        if 'channel' in s.runtime.observation:
            bound('projection_cells',2*edges*width**2,32768)
            work*=3
    bound('channel_work',work,524288)
    return dict(deliveries=deliveries,registry=len(pool),ownership=owned,menu_scans=owned*steps,
                matrix_cells=cells,channel_work=work)


def enforce_shape(s, *, standard=True, trusted_local=False):
    # Keep the original envelope for small graphs. Bound dense worlds by
    # physical edge-steps and matrix cells as well as absolute fan-out.
    edges=len(s.edges)
    steps=s.rounds*max(1,len(s.runtime.phases) if s.runtime else 1)
    pool = s.action_pool()
    # Local hosts still check graph shape and the complete session workload.
    if len(s.actors)>12 and effective(trusted_local is not True):
        raise SandboxLimitError('sandbox_limit_exceeded','sandbox world size exceeded',status=400)
    if s.runtime and s.runtime.bounded:
        bounded_work(s,pool,steps,standard)
        return
    factored = standard and (len(pool)>64 or edges>32 or s.signal_count>32 or
                              _shared_channel_work(s,steps)) and _factored(s,pool,steps)
    if steps>LIMITS.max_turns:
        _session_work(s,pool,steps,standard,
                      verified_channels=factored and _shared_channel_work(s,steps))
    if factored:
        return
    if edges>32 and (edges>64 or edges*steps>512 or edges*s.signal_count**2>32*32**2):
        raise SandboxLimitError('sandbox_limit_exceeded',
            'dense world exceeds 64 edges, 512 edge-steps or 32768 matrix cells per layer',
            status=400,field_path='edges',edges=edges,steps=steps)
    if len(pool)>64 or s.signal_count>32:
        if not standard or not _bounded_phases(s, pool, steps):
            raise SandboxLimitError('sandbox_limit_exceeded',
                'sandbox world size exceeded: cannot bound phased menus or channel work',
                status=400, actions=len(pool), signals=s.signal_count, edges=edges, steps=steps)
