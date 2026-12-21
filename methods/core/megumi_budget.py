"""Cooperative, serial per-call measurements. No sampling or fallback solver."""

from collections import Counter
from contextlib import contextmanager
from contextvars import ContextVar
from math import isfinite
from time import perf_counter


_current = ContextVar("megumi_meter", default=None)
_ALLOWED = {
    "seconds",
    "rss_bytes",
    "nodes",
    "steps",
    "bits",
    "cells",
    "depth",
    "infosets",
    "plans",
}


class BudgetExceeded(ValueError):
    """Resource refusal, never evidence of infeasibility."""


class Meter:
    def __init__(self, limits):
        for name, value in limits.items():
            if (
                name not in _ALLOWED
                or (
                    type(value) is not int
                    and not (
                        name == "seconds" and type(value) is float and isfinite(value)
                    )
                )
                or value <= 0
            ):
                raise ValueError(f"bad budget: {name}")
        self.limits = dict(limits)
        self.stats = Counter()
        self.timings = Counter()
        self.process = None
        if "rss_bytes" in limits:
            from psutil import Process

            self.process = Process()
        self.start = perf_counter()

    def high(self, name, value):
        self.stats[name] = max(value, self.stats[name])
        if name in self.limits and value > self.limits[name]:
            raise BudgetExceeded(f"{name} exceeds {self.limits[name]}")

    def check(self):
        if self.process:
            self.high("rss_bytes", self.process.memory_info().rss)
        self.high("seconds", perf_counter() - self.start)


def measure(function, *args, limits=None, **kwargs):
    """Run a synchronous operation. Return progress on budget exhaustion only."""
    meter = Meter({} if limits is None else limits)
    if _current.get() is not None:
        raise ValueError("nested measurements are unsupported")
    token = _current.set(meter)
    try:
        meter.check()
        result = function(*args, **kwargs)
        meter.check()
        report = dict(status="ok", result=result)
    except BudgetExceeded as error:
        report = dict(status="budget", reason=str(error))
    finally:
        _current.reset(token)
    return dict(
        report,
        limits=meter.limits,
        stats=dict(meter.stats),
        timings=dict(meter.timings),
        elapsed=perf_counter() - meter.start,
    )


def high(name, value):
    if (meter := _current.get()) is not None:
        meter.high(name, value)


def increment(name):
    if (meter := _current.get()) is not None:
        meter.high(name, meter.stats[name] + 1)
        if name == "steps":
            meter.check()


def checkpoint():
    if (meter := _current.get()) is not None:
        meter.check()


def bounded(x):
    if (meter := _current.get()) is not None:
        meter.high("bits", max(x.numerator.bit_length(), x.denominator.bit_length()))
    return x


@contextmanager
def stage(name):
    meter = _current.get()
    if meter is None:
        yield
        return
    meter.check()
    start = perf_counter()
    try:
        yield
    finally:
        meter.timings[name] += perf_counter() - start
    meter.check()
