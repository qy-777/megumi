"""MEGUMI public simulation SDK. Kernel-only imports stay kernel-only."""
from importlib import import_module
import sys

if sys.platform == "emscripten":
    import os
    os.environ["MEGUMI_SANDBOX_MODE"] = "1"

_exports = {
    "interventions": ("parse_interventions",),
    "kernel.plans": ("PlanSpace",),
    "host": ("HostSession", "EvidenceHost"),
    "sdk": ("World", "PlayerView", "Session"),
    "runtime.session": ("SessionCheckpoint",),
    "runtime.chain": ("Chain",),
    "policies": ("SeatPolicy", "ScriptSeat", "SolverSeat", "HumanSeat", "ExternalSeat", "LLMSeat"),
    "replay": ("ReplayBundle", "Timeline", "history_fingerprint", "CounterfactualRunner"),
}
_modules = {name: module for module, names in _exports.items() for name in names}
__all__ = list(_modules)


def __getattr__(name):
    if name not in _modules:
        raise AttributeError(name)
    obj = getattr(import_module(f".{_modules[name]}", __name__), name)
    globals()[name] = obj
    return obj
