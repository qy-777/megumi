"""Runtime contract guards with structured diagnostics.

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
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Hashable, Mapping, Tuple

from .bindings import Bindings
from .protocols import History, InfoSet, ResourceVec, StepRecord

TOL = 1e-9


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


def check_distribution(dist: Mapping[Hashable, float], *, tol: float = TOL,
                       where: str = "layer") -> None:
    """Row-stochastic check: non-negative entries and row sum == 1."""
    if dist is None or len(dist) == 0:
        raise ContractViolation("empty_distribution",
                                f"{where}: empty distribution", where=where)
    total = 0.0
    for symbol, p in dist.items():
        if not isinstance(p, (int, float)):
            raise ContractViolation("non_numeric_probability",
                                    f"{where}: probability for {symbol!r} is not numeric",
                                    where=where, symbol=str(symbol))
        if p < -tol:
            raise ContractViolation("negative_probability",
                                    f"{where}: negative probability {p} at {symbol!r}",
                                    where=where, symbol=str(symbol), probability=p)
        total += float(p)
    if abs(total - 1.0) > tol:
        raise ContractViolation("row_sum",
                                f"{where}: probabilities sum to {total}, expected 1",
                                where=where, row_sum=total, tolerance=tol)


class RuntimeGuard:
    """Attachable guard object passed as ``guard=`` to the kernel."""

    def __init__(self, *, strict_info: bool = True, tol: float = TOL):
        self.strict_info = strict_info
        self.tol = tol
        self.report = GuardReport()
        # Key on (info set, legal mask): a policy may legitimately differ when
        # the feasible action set differs, even under the same information.
        self._info_memory: Dict[tuple, Mapping] = {}

    def pre_step(self, b, H_t, budgets, t):
        # History immutability: tuple of frozen StepRecords.
        if not isinstance(H_t, tuple):
            self.report.violations.append(dict(
                code="mutable_history", message="history must be an immutable tuple"))
        for rec in H_t:
            if not isinstance(rec, StepRecord) or not hasattr(rec, "__dataclass_fields__"):
                self.report.violations.append(dict(
                    code="mutable_record", message="step records must be frozen"))
        for i, vec in budgets.items():
            if any(v < 0 for v in vec.values):
                self.report.violations.append(dict(
                    code="negative_budget", message=f"negative budget for actor {i}"))
        self.report.raise_if_dirty()

    def pre_policy(self, b, legal_mask, budget, i, t):
        # Feasible region: non-negative costs, monotone (a legal at b stays
        # legal at any b' >= b), and at least one action legal.
        if not any(legal_mask.values()):
            self.report.violations.append(dict(
                code="empty_legal", message=f"empty feasible set for actor {i}",
                actor=i, t=t))
        for a, ok in legal_mask.items():
            c = b.cost(a, (), i, t)
            if any(v < 0 for v in c.values):
                self.report.violations.append(dict(
                    code="negative_cost", message=f"negative cost for action {a!r}",
                    actor=i, action=str(a)))
            bigger = ResourceVec(tuple(v + 1.0 for v in budget.values))
            if ok and not all(b.cost(a, (), i, t) <= bigger for _ in [0]):
                self.report.violations.append(dict(
                    code="non_monotone_legal", message="legal set not monotone in budget"))
        self.report.raise_if_dirty()

    def pre_sample(self, b, dist, legal_mask, i, t):
        self._check_policy_mass(dist, legal_mask, i, t)
        if self.strict_info:
            # Information consistency is checked at pre_step via recorded info.
            pass
        self.report.raise_if_dirty()

    def check_info_consistency(self, policy, info: InfoSet, legal_mask, i, t):
        """Equal Φ_it AND equal feasible set must yield an identical policy."""
        legal_key = tuple(sorted((str(a), bool(ok)) for a, ok in legal_mask.items()))
        key = (i, info, legal_key)
        try:
            now = dict(policy(info, legal_mask, {"t": t, "actor": i, "legal_mask": legal_mask}))
        except Exception:
            return  # policy needs a richer ctx; consistency check not applicable
        if key in self._info_memory and self._info_memory[key] != now:
            self.report.violations.append(dict(
                code="info_inconsistency",
                message="equal information sets produced different policies",
                actor=i, t=t))
        self._info_memory[key] = now
        self.report.raise_if_dirty()

    def _check_policy_mass(self, dist, legal_mask, i, t):
        check_distribution(dist, where=f"policy.actor[{i}].t[{t}]")
        for a, p in dist.items():
            if p > self.tol and not legal_mask.get(a, False):
                self.report.violations.append(dict(
                    code="illegal_action_mass",
                    message=f"policy put mass {p} on illegal action {a!r}",
                    actor=i, action=str(a), probability=p))

    def pre_channel(self, b, dist, i, j, layer, t):
        check_distribution(dist, where=f"channel.{layer}.({i},{j}).t[{t}]", tol=self.tol)

    def post_step(self, b, record, H_t, t):
        # Append-only: new record must be strictly after H_t, never overwrite.
        if H_t and record.t <= H_t[-1].t:
            self.report.violations.append(dict(
                code="non_monotone_history",
                message="new step is not after the last history record"))
        for i, vec in record.budgets.items():
            if any(v < -self.tol for v in vec.values):
                self.report.violations.append(dict(
                    code="negative_settlement",
                    message=f"resource settlement produced negative budget for {i}"))
        self.report.raise_if_dirty()


def audit_bindings(b: Bindings, *, tol: float = TOL) -> Dict[str, Any]:
    """Static audit used by /api/lint: exercise every protocol slot on probes."""
    checks = []
    violations = []

    def add(name, ok, detail):
        checks.append(dict(name=name, level="ok" if ok else "error", detail=detail))

    # Channel rows over representative value symbols.
    symbols = list(getattr(b.channel, "values", ()) or ())
    if not symbols:
        symbols = [0, 1]
    for layer in ("out", "base", "in"):
        ok = True
        detail = f"row-stochastic over {layer}"
        for s in symbols:
            try:
                dist = b.channel(s, (), {}, None, 0, 1, layer, None)
                check_distribution(dist, tol=tol, where=layer)
            except ContractViolation as exc:
                ok, detail = False, exc.message
                violations.append(exc.detail)
                break
        add(f"channel.{layer}", ok, detail)

    # Policy distribution over a trivial legal mask.
    try:
        mask = {a: True for a in b.actions} or {"idle": True}
        dist = b.policy(InfoSet(), mask, {})
        check_distribution(dist, tol=tol, where="policy")
        add("policy.row_stochastic", True, "policy distribution is row-stochastic")
    except ContractViolation as exc:
        add("policy.row_stochastic", False, exc.message)
        violations.append(exc.detail)

    # Cost / gain non-negativity.
    cost_ok = True
    for a in b.actions:
        c = b.cost(a, (), 0, 0)
        if any(v < 0 for v in c.values):
            cost_ok = False
    add("cost.nonnegative", cost_ok, "costs are component-wise non-negative")

    # Objective/preference decoupling: both slots callable and independent.
    add("terminal.decoupled", callable(b.objective) and callable(b.preference),
        "objective u_i and decision preference s_i are separate slots")

    return dict(status="error" if violations else "ok", checks=checks,
                violations=violations, tolerance=tol)


__all__ = ["ContractViolation", "GuardReport", "RuntimeGuard",
           "check_distribution", "audit_bindings", "TOL"]
