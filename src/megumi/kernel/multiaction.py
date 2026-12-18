"""Compatibility entry point for the simultaneous / broadcast action model.

The canonical five-phase barrier lives in :mod:`engine.kernel`; this module
keeps the ``step_events`` name used by earlier callers as a direct alias, and
exposes ``action_model`` for declarative Mods. No second kernel implementation
exists -- every path, classic or simultaneous, goes through ``kernel.step``.
"""
from __future__ import annotations

from .bindings import Bindings
from .kernel import step as step_events
from .protocols import ActionModel

__all__ = ["step_events", "action_model"]


def action_model(b: Bindings) -> ActionModel | None:
    """Return the declared ActionModel, or ``None`` for classic semantics."""
    model = b.meta.get("action_model")
    return model if isinstance(model, ActionModel) else None
