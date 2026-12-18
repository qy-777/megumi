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

deadline = ContextVar("deadline", default=float("inf"))


def check_deadline():
    if time.monotonic() >= deadline.get():
        raise SandboxLimitError("sandbox_request_timeout", "request deadline exceeded", status=400)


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


def enforce_shape(s):
    # Keep the original envelope for small graphs. Bound dense worlds by
    # physical edge-steps and matrix cells as well as absolute fan-out.
    edges=len(s.edges)
    steps=s.rounds*max(1,len(s.runtime.phases) if s.runtime else 1)
    if edges>32 and (edges>64 or edges*steps>512 or edges*s.signal_count**2>32*32**2):
        raise SandboxLimitError('sandbox_limit_exceeded',
            'dense world exceeds 64 edges, 512 edge-steps or 32768 matrix cells per layer',
            status=400,field_path='edges',edges=edges,steps=steps)
    if (len(s.actors)>12 or len(s.action_pool())>64 or s.signal_count>32):
        raise SandboxLimitError('sandbox_limit_exceeded','sandbox world size exceeded',status=400)
