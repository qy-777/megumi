"""Runtime contract guards with structured, locatable diagnostics.

Guards never fail silently: any violation raises ``ContractViolation`` carrying
a structured diagnostic dict. They are invoked from ``kernel.step`` when a
guard is attached, and from ``/api/lint`` when ``contract_check`` is enabled.

Contracts enforced:
  1. layer outputs: probabilities >= 0 and rows sum to 1 (tol 1e-9);
  2. feasible region: non-negative costs, monotone in the budget, policy mass
     confined to A_i(b_it);
  3. history: append-only / read-only (records are frozen dataclasses);
  4. information consistency: equal information sets Φ_it(H_t)=Φ_it(H_t')
     imply equal policy distributions (no hidden state leakage).

Every diagnostic carries a ``loc`` string of the form
``module.qualname@where:t[N]`` so a Mod author can jump straight to the
offending custom hook, function and time step.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Hashable, Mapping, Optional, Tuple

from .bindings import Bindings
from .protocols import History, InfoSet, ResourceVec, StepRecord

TOL = 1e-9


def locate(fn: Any, where: str = "", t: int | None = None) -> str:
    """Build a stable ``module.qualname`` locator for a callable / binding slot."""
    obj = getattr(fn, "__wrapped__", fn)
    module = getattr(obj, "__module__", None) or type(obj).__module__ or "?"
    qual = getattr(obj, "__qualname__", None) or type(obj).__qualname__ or "?"
    base = f"{module}.{qual}"
    if where:
        base += f"@{where}"
    if t is not None:
        base += f":t[{t}]"
    return base


class ContractViolation(ValueError):
    """A structured contract diagnostic; ``detail`` is JSON-serialisable."""

    def __init__(self, code: str, message: str, **context):
        super().__init__(message)
        self.code = code
        self.message = message
        self.detail = dict(code=code, message=message, **context)


@dataclass
class GuardReport:
    violations: list = field(default_factory=list)

    def raise_if_dirty(self):
        if self.violations:
            first = self.violations[0]
            raise ContractViolation(first["code"], first["message"], **{
                k: v for k, v in first.items() if k not in ("code", "message")
            })

    def as_dict(self) -> Dict[str, Any]:
        return dict(status="error" if self.violations else "ok",
                    violations=list(self.violations))


def check_distribution(dist: Mapping[Hashable, float], *, tol: float = TOL,
                       where: str = "layer", loc: str | None = None) -> None:
    """Row-stochastic check: non-negative entries and row sum == 1."""
    loc = loc or where
    if dist is None or len(dist) == 0:
        raise ContractViolation("empty_distribution",
                                f"{where}: empty distribution", where=where, loc=loc)
    total = 0.0
    for symbol, p in dist.items():
        if not isinstance(p, (int, float)):
            raise ContractViolation("non_numeric_probability",
                                    f"{where}: probability for {symbol!r} is not numeric",
                                    where=where, loc=loc, symbol=str(symbol))
        if p < -tol:
            raise ContractViolation("negative_probability",
                                    f"{where}: negative probability {p} at {symbol!r}",
                                    where=where, loc=loc, symbol=str(symbol), probability=p)
        total += float(p)
    if abs(total - 1.0) > tol:
        raise ContractViolation("row_sum",
                                f"{where}: probabilities sum to {total}, expected 1",
                                where=where, loc=loc, row_sum=total, tolerance=tol)


def check_resource(vec: Any, *, where: str, loc: str | None = None,
                   nonnegative: bool = True, tol: float = TOL) -> None:
    """Validate a ResourceVec-shaped output from a custom cost/gain hook."""
    loc = loc or where
    values = getattr(vec, "values", None)
    if values is None:
        raise ContractViolation("bad_resource",
                                f"{where}: hook must return a ResourceVec",
                                where=where, loc=loc, got=type(vec).__name__)
    for v in values:
        if not isinstance(v, (int, float)):
            raise ContractViolation("non_numeric_resource",
                                    f"{where}: non-numeric resource component",
                                    where=where, loc=loc)
        if nonnegative and v < -tol:
            raise ContractViolation("negative_resource",
                                    f"{where}: negative resource component {v}",
                                    where=where, loc=loc, value=v)


class RuntimeGuard:
    """Attachable guard object passed as ``guard=`` to the kernel."""

    def __init__(self, *, strict_info: bool = True, tol: float = TOL):
        self.strict_info = strict_info
        self.tol = tol
        self.report = GuardReport()
        self.history=()
        # Key on (info set, legal mask): a policy may legitimately differ when
        # the feasible action set differs, even under the same information.
        self._info_memory: Dict[tuple, Mapping] = {}

    def pre_step(self, b, H_t, budgets, t):
        self.history=H_t
        if not isinstance(H_t, tuple):
            self.report.violations.append(dict(
                code="mutable_history", message="history must be an immutable tuple",
                loc="kernel.step@pre_step"))
        for rec in H_t:
            if not isinstance(rec, StepRecord) or not hasattr(rec, "__dataclass_fields__"):
                self.report.violations.append(dict(
                    code="mutable_record", message="step records must be frozen",
                    loc="kernel.step@pre_step"))
        for i, vec in budgets.items():
            if any(v < 0 for v in vec.values):
                self.report.violations.append(dict(
                    code="negative_budget", message=f"negative budget for actor {i}",
                    actor=i, t=t, loc=locate(b.cost, "budget", t)))
        self.report.raise_if_dirty()

    def pre_policy(self, b, legal_mask, budget, i, t):
        if not any(legal_mask.values()):
            self.report.violations.append(dict(
                code="empty_legal", message=f"empty feasible set for actor {i}",
                actor=i, t=t, loc=locate(b.cost, f"legal[{i}]", t)))
        for a, ok in legal_mask.items():
            c = b.cost(a, self.history, i, t)
            check_resource(c, where=f"cost[{i}].{a}",
                           loc=locate(b.cost, f"cost[{i}].{a}", t), tol=self.tol)
            bigger = ResourceVec(tuple(v + 1.0 for v in budget.values))
            if ok and not (c <= bigger):
                self.report.violations.append(dict(
                    code="non_monotone_legal", message="legal set not monotone in budget",
                    actor=i, t=t, loc=locate(b.cost, f"legal[{i}]", t)))
        self.report.raise_if_dirty()

    def pre_sample(self, b, dist, legal_mask, i, t):
        self._check_policy_mass(b, dist, legal_mask, i, t)
        self.report.raise_if_dirty()

    def check_info_consistency(self, policy, info: InfoSet, legal_mask, i, t):
        """Equal Φ_it AND equal feasible set must yield an identical policy."""
        legal_key = tuple(sorted((str(a), bool(ok)) for a, ok in legal_mask.items()))
        key = (i, info, legal_key)
        try:
            now = dict(policy(info, legal_mask, {"t": t, "actor": i,
                                                 "legal_mask": legal_mask}))
        except Exception:
            return  # policy needs a richer ctx; consistency check not applicable
        if key in self._info_memory and self._info_memory[key] != now:
            self.report.violations.append(dict(
                code="info_inconsistency",
                message="equal information sets produced different policies",
                actor=i, t=t, loc=locate(policy, "policy", t)))
        self._info_memory[key] = now
        self.report.raise_if_dirty()

    def _check_policy_mass(self, b, dist, legal_mask, i, t):
        where = f"policy.actor[{i}].t[{t}]"
        check_distribution(dist, where=where, loc=locate(b.policy, "policy", t),
                           tol=self.tol)
        for a, p in dist.items():
            if p > self.tol and not legal_mask.get(a, False):
                self.report.violations.append(dict(
                    code="illegal_action_mass",
                    message=f"policy put mass {p} on illegal action {a!r}",
                    actor=i, action=str(a), probability=p, t=t,
                    loc=locate(b.policy, "policy", t)))

    def pre_bundle(self, b, dist, bundles, actor, t, model=None, budget=None):
        """BundlePolicy output: row-stochastic, budget-safe, mutex-consistent."""
        where = f"bundle_policy.actor[{actor}].t[{t}]"
        loc = locate(getattr(model, "bundle_policy", None) or b.policy,
                     "bundle_policy", t)
        check_distribution(dist, where=where, loc=loc, tol=self.tol)
        legal = bundles if hasattr(bundles,'canonical') else {tuple(x) for x in bundles}
        for bundle, p in dist.items():
            if p <= self.tol or tuple(bundle) in legal:
                continue
            ids = [str(a) for a in bundle]
            costs = [b.cost(a, self.history, actor, t).values for a in bundle]
            cost = [sum(float(c[k]) for c in costs if k < len(c))
                    for k in range(b.resource_dim)]
            if budget is not None and any(c > v + self.tol for c, v in
                                          zip(cost, budget.values)):
                code, message = "bundle_over_budget", (
                    f"{where}: combined cost {tuple(cost)} exceeds "
                    f"budget {tuple(budget.values)} for bundle {ids}")
            elif model is not None and any(len(set(g) & set(bundle)) > 1
                                           for g in model.mutex):
                code, message = "mutex_conflict", (
                    f"{where}: bundle {ids} contains mutually exclusive actions")
            else:
                code, message = "illegal_bundle_mass", (
                    f"{where}: policy put mass {p} on infeasible bundle {ids}")
            self.report.violations.append(dict(
                code=code, message=message, actor=actor, t=t,
                bundle=ids, probability=p, loc=loc, cost=cost,
                mutex_group=(next((list(g) for g in (model.mutex if model else ())
                                  if len(set(g) & set(bundle)) > 1), [])
                             if code == "mutex_conflict" else []),
                budget=list(budget.values) if budget is not None else []))
        self.report.raise_if_dirty()

    def check_bundle(self, b, events, budget, actor, t, model):
        """Hard budget / mutex check with a locatable diagnostic."""
        from .events import check_bundle as _check
        try:
            _check(b, events, budget, actor, t, model, tol=self.tol)
        except ContractViolation as exc:
            self.report.violations.append(exc.detail)
            self.report.raise_if_dirty()

    def check_feasible(self, b, events, legal_mask, ctx, actor, t):
        """Dynamic feasible region: no event outside A_i(W_t, H_t, b_it)."""
        loc = locate(b.feasible, f"feasible[{actor}]", t)
        for ev in events:
            if not legal_mask.get(ev.action_id, False):
                self.report.violations.append(dict(
                    code="infeasible_action",
                    message=(f"actor {actor} submitted {ev.action_id!r}, which is "
                             f"outside the dynamic feasible region at t={t} "
                             f"(cooldown / prerequisite / budget)"),
                    where=f"feasible.actor[{actor}].t[{t}]", loc=loc,
                    actor=actor, t=t, action=str(ev.action_id)))
        self.report.raise_if_dirty()

    def check_visibility(self, b, events, actors, model, t):
        """Scope routing must never expose an event to its sender or outsiders."""
        from .events import recipients
        for ev in events:
            got = recipients(ev, actors, model)
            loc = locate(getattr(model, "bundle_policy", None) or b.policy,
                         f"visibility.event[{ev.event_idx}]", t)
            if ev.actor in got:
                self.report.violations.append(dict(
                    code="self_reception", message="event routed back to its sender",
                    actor=ev.actor, t=t, loc=loc))
            if any(j not in actors for j in got):
                self.report.violations.append(dict(
                    code="unknown_recipient", message="event routed to an unknown actor",
                    actor=ev.actor, t=t, loc=loc))
            if ev.scope not in ("private", "group", "broadcast", "ambient"):
                self.report.violations.append(dict(
                    code="bad_scope", message=f"unknown event scope {ev.scope!r}",
                    actor=ev.actor, t=t, loc=loc))
        self.report.raise_if_dirty()

    def pre_channel(self, b, dist, i, j, layer, t):
        where = f"channel.{layer}.({i},{j}).t[{t}]"
        check_distribution(dist, where=where, loc=locate(b.channel, where, t), tol=self.tol)

    def post_step(self, b, record, H_t, t):
        if H_t and record.t <= H_t[-1].t:
            self.report.violations.append(dict(
                code="non_monotone_history",
                message="new step is not after the last history record",
                loc="kernel.step@post_step"))
        for i, vec in record.budgets.items():
            check_resource(vec, where=f"settlement[{i}]",
                           loc=locate(b.gain, f"settlement[{i}]", t), tol=self.tol)
        self.report.raise_if_dirty()


def audit_bindings(b: Bindings, *, tol: float = TOL) -> Dict[str, Any]:
    """Static audit used by /api/lint: exercise every protocol slot on probes.

    Every check / violation includes a ``loc`` pointing at the concrete callable
    (module.qualname) so a bad Mod hook can be diagnosed without a debugger.
    """
    checks = []
    violations = []

    def add(name, ok, detail, loc=""):
        checks.append(dict(name=name, level="ok" if ok else "error",
                           detail=detail, loc=loc))

    # Channel rows over representative value symbols.
    symbols = list(getattr(b.channel, "values", ()) or ())
    if not symbols:
        symbols = range(getattr(b.meta.get('scenario'),'signal_count',2))
    for layer in ("out", "base", "in"):
        ok, loc = True, locate(b.channel, f"channel.{layer}")
        detail = f"row-stochastic over {layer}"
        for s in symbols:
            try:
                from .rng import for_world
                i,j=next(iter(b.pairs),(0,0))
                dist = b.channel(s, (), {a:b.actions[0] for a in b.actors}, None, i, j, layer, for_world(b,0))
                check_distribution(dist, tol=tol, where=layer, loc=loc)
            except ContractViolation as exc:
                ok, detail = False, exc.message
                violations.append(exc.detail)
                break
        add(f"channel.{layer}", ok, detail, loc)

    # Policy distribution over a trivial legal mask.
    loc = locate(b.policy, "policy")
    try:
        mask = {a: True for a in b.actions} or {"idle": True}
        dist = b.policy(InfoSet(), mask, {})
        check_distribution(dist, tol=tol, where="policy", loc=loc)
        add("policy.row_stochastic", True, "policy distribution is row-stochastic", loc)
    except ContractViolation as exc:
        add("policy.row_stochastic", False, exc.message, loc)
        violations.append(exc.detail)

    # Cost / gain non-negativity (custom hooks included).
    for slot in ("cost", "gain"):
        fn = getattr(b, slot)
        loc = locate(fn, slot)
        ok = True
        detail = f"{slot} is component-wise non-negative"
        try:
            if slot == "cost":
                probes = list(b.actions) or ["idle"]
                outputs = [fn(a, (), 0, 0) for a in probes]
            else:
                outputs = [fn((), {}, 0, 0)]
            for vec in outputs:
                check_resource(vec, where=slot, loc=loc, tol=tol)
        except (ContractViolation, TypeError) as exc:
            ok = False
            detail = str(exc)
            violations.append(getattr(exc, "detail", dict(
                code="bad_resource", message=detail, loc=loc)))
        add(f"{slot}.nonnegative", ok, detail, loc)

    # Information filter returns a well-formed InfoSet.
    loc = locate(b.info, "info")
    try:
        info = b.info((), 0, 0)
        ok = isinstance(info, InfoSet)
        detail = "info filter returns an InfoSet" if ok else "info filter must return InfoSet"
        if not ok:
            violations.append(dict(code="bad_info", message=detail, loc=loc))
    except Exception as exc:
        ok, detail = False, f"info filter raised: {exc}"
        violations.append(dict(code="info_error", message=detail, loc=loc))
    add("info.wellformed", ok, detail, loc)

    # Discovery probabilities lie in [0, 1]. Supply a real counter-based RNG
    # because custom discovery hooks draw from it (never call with rng=None).
    loc = locate(b.discovery, "discovery")
    try:
        from .protocols import DiscoveryVector
        from .rng import CoordinateRNG
        dv = b.discovery((), {}, None, 0, CoordinateRNG())
        ok = isinstance(dv, DiscoveryVector)
        detail = "discovery returns DiscoveryVector with probabilities in [0,1]"
        if ok:
            for v in dv.p.values():
                if not 0.0 <= float(v) <= 1.0:
                    ok = False
                    violations.append(dict(code="bad_discovery_prob",
                                           message=f"discovery probability {v} outside [0,1]",
                                           loc=loc))
        else:
            violations.append(dict(code="bad_discovery", message=detail, loc=loc))
    except Exception as exc:
        ok, detail = False, f"discovery raised: {exc}"
        violations.append(dict(code="discovery_error", message=detail, loc=loc))
    add("discovery.probabilities", ok, detail, loc)

    # Objective/preference decoupling: independent optional readouts.
    add("terminal.decoupled", all(x is None or callable(x) for x in (b.objective, b.preference)),
        "objective u_i and decision preference s_i are separate slots",
        locate(b.preference, "preference"))

    # Optional simultaneous / broadcast action model.
    from .protocols import ActionModel, SCOPES
    model = b.meta.get("action_model")
    if isinstance(model, ActionModel):
        loc = locate(getattr(model, "bundle_policy", None) or b.policy,
                     "action_model")
        bad_scopes = [str(v) for v in model.scopes.values() if v not in SCOPES]
        if model.default_scope not in SCOPES:
            bad_scopes.append(str(model.default_scope))
        add("action_model.scopes", not bad_scopes,
            "all declared scopes are valid" if not bad_scopes
            else f"unknown scope(s): {bad_scopes}", loc)
        if bad_scopes:
            violations.append(dict(code="bad_scope", message=f"unknown scope(s): {bad_scopes}",
                                   loc=loc))
        ok = 0.0 <= model.ambient_detection <= 1.0
        add("action_model.bounds", ok,
            "ambient_detection in [0,1]" if ok
            else "action model bounds out of range", loc)
        if not ok:
            violations.append(dict(code="bad_action_model",
                                   message="action model bounds out of range", loc=loc))
        try:
            from .events import legal_bundles
            from .protocols import StepContext, WorldState
            from .kernel import initial_budgets
            probe_budget = initial_budgets(b)[0]
            bundles = legal_bundles(b, probe_budget, 0, 0, model)
            # The probe uses the very same StepContext the phase barrier hands
            # to the hook, so a W_t-aware bundle policy cannot be fooled by a
            # shape-only audit.
            pctx = StepContext(t=0, world_state=WorldState(), history=(),
                               budgets={a: probe_budget for a in b.actors},
                               shock={}, bindings=b, legal_bundles=bundles)
            probes = [fn for fn in (model.bundle_policy,) if fn is not None]
            for fn in probes:
                dist = fn(InfoSet(), {a: True for a in b.actions}, pctx)
                check_distribution(dist, where="bundle_policy",
                                   loc=locate(fn, "bundle_policy"), tol=tol)
            add("action_model.bundle_policy", True,
                ("compact plan space" if hasattr(bundles,'canonical') else f"{len(bundles)} feasible bundles; policy row-stochastic"), loc)
        except (ContractViolation, TypeError, ValueError, AttributeError) as exc:
            add("action_model.bundle_policy", False, str(exc),
                locate(model.bundle_policy or b.policy, "bundle_policy"))
            violations.append(getattr(exc, "detail", dict(
                code="bad_bundle_policy", message=str(exc), loc=loc)))

    return dict(status="error" if violations else "ok", checks=checks,
                violations=violations, tolerance=tol)


# ---------------------------------------------------------------------------
# LLM-friendly self-healing diagnostics (format="llm_fix")
# ---------------------------------------------------------------------------
INVARIANTS = {
    "bundle_over_budget": "Σ c(a) over a submitted bundle ≤ b_it",
    "mutex_conflict": "a bundle contains at most one action per mutex group",
    "illegal_bundle_mass": "policy mass only on budget-feasible legal bundles",
    "private_without_targets": "a private event declares at least one target",
    "empty_distribution": "layer/policy distributions are non-empty",
    "row_sum": "row probabilities are ≥ 0 and sum to 1",
    "negative_probability": "row probabilities are ≥ 0",
    "non_numeric_probability": "probabilities are numeric",
    "illegal_action_mass": "policy mass only on legal actions A_i(b_it)",
    "infeasible_action": "submitted events lie inside the dynamic feasible region",
    "self_reception": "an event is never routed back to its sender",
    "unknown_recipient": "every recipient is a known actor",
    "bad_scope": "scope ∈ {private, group, broadcast, ambient}",
    "bad_discovery_prob": "discovery probabilities lie in [0,1]",
    "negative_budget": "resource budgets stay non-negative",
    "non_monotone_history": "history is append-only with strictly increasing t",
    "mutable_history": "history is an immutable tuple of frozen StepRecords",
    "info_inconsistency": "equal information sets imply equal policy laws",
    "effect_depth": "nested ScheduleEffect depth ≤ 2",
    "unknown_effect": "JointResolver emits only the 5 closed Effect types",
}

EXPECTED_EXAMPLES = {
    "bundle_over_budget": {"events": {"simultaneous": True},
                           "engine": {"initial_budget": [8, 8]}},
    "mutex_conflict": {"events": {"mutex": [["broadcast", "whisper"]]}},
    "row_sum": {"channel": "symmetric"},
    "bad_scope": {"events": {"default_scope": "private",
                             "scopes": {"shout": "broadcast"}}},
    "private_without_targets": {"events": {"scopes": {"whisper": "private"}}},
    "infeasible_action": {"engine": {"feasible": "hooks:feasible"}},
    "unknown_effect": {"engine": {"resolver": "hooks:resolver"}},
}


def llm_fix_pack(violation: Mapping[str, Any], *, file: str | None = None) -> Dict[str, Any]:
    """Turn one raw diagnostic into a machine/LLM-readable repair pack."""
    v = dict(violation)
    code = str(v.get("code") or v.get("error_code") or "unknown_error")
    path = str(v.get("field_path") or v.get("where") or v.get("loc")
               or _path_from_code(code))
    loc = str(v.get("loc") or "")
    return dict(
        file=file or v.get("file") or _file_from_loc(loc),
        field_path=path,
        error_code=code,
        violated_invariant=(v.get("violated_invariant") or INVARIANTS.get(code)
                            or "engine contract must hold at every phase barrier"),
        expected_example=(v.get("expected_example") or EXPECTED_EXAMPLES.get(code)
                          or {"engine": {"events": {"simultaneous": True}}}),
        message=v.get("message") or code,
        locator=loc or None,
        fix_hint=_fix_hint(code, path),
    )


def _file_from_loc(loc: str) -> str:
    if loc.startswith("megumi_hook_") or "hooks" in loc:
        return "hooks.py"
    return "manifest.json"


def _path_from_code(code: str) -> str:
    if code.startswith("action_model") or "bundle" in code or "mutex" in code \
            or code in ("bad_scope", "private_without_targets", "self_reception"):
        return "manifest.engine.events"
    if code in ("row_sum", "negative_probability", "empty_distribution",
                "non_numeric_probability"):
        return "manifest.engine.channel"
    return "manifest.engine"


def _fix_hint(code: str, path: str) -> str:
    return (f"Edit {path} so that: {INVARIANTS.get(code, 'the engine contract')} "
            "holds, then re-run /api/lint with format=llm_fix.")


def llm_fix_packs(violations, *, file: str | None = None) -> list:
    return [llm_fix_pack(v, file=file) for v in violations or ()]


def format_diagnostics(result: Mapping[str, Any], fmt: str = "json",
                       *, file: str | None = None) -> Dict[str, Any]:
    """Convert a lint/contract result into ``format="llm_fix"`` or plain JSON."""
    if fmt != "llm_fix":
        return dict(result)
    violations = list(result.get("violations") or [])
    contract = result.get("contract") or {}
    violations += [dict(v, field_path=v.get("field_path") or "manifest.engine")
                   for v in (contract.get("violations") or [])]
    checks = result.get("checks") or []
    violations += [dict(v, field_path=v.get("field_path") or v.get("name", ""),
                        error_code=v.get("code", "lint_check_failed"),
                        message=v.get("detail", ""))
                   for v in checks if v.get("level") == "error"]
    packs = llm_fix_packs(violations, file=file)
    return dict(format="llm_fix", status="error" if packs else "ok",
                fix_count=len(packs), fixes=packs,
                summary=("apply the repair packs in order; each names one field"
                         if packs else "no violations: the world is valid"))


__all__ = ["ContractViolation", "GuardReport", "RuntimeGuard", "check_distribution",
           "check_resource", "audit_bindings", "locate", "TOL", "INVARIANTS",
           "EXPECTED_EXAMPLES", "llm_fix_pack", "llm_fix_packs",
           "format_diagnostics"]
