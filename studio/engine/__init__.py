"""MEGUMI engine layer -- theory-faithful, immutable, fully injectable.

The kernel advances discrete steps, enforces hard constraints and appends to an
immutable history. Every generalization function (cost, gain, value, filter,
shock, discovery, channel, objective u_i, preference s_i, policy) is a pure
``Protocol`` with an open-box default; scenario code and Mods may inject any
implementation. Public surface is intentionally small and stable.
"""
from .protocols import (
    ABSENT, CONTACT, ResourceVec, ObjectiveVector, InfoSet, ShockState,
    DiscoveryVector, StepRecord, History, Distribution,
    CostFunction, GainFunction, ValueSignalFunction, InformationFilter,
    ShockProcess, DiscoveryKernel, ChannelLayer, ObjectiveUtilityFunction,
    DecisionPreferenceFunction, Policy,
)
from .rng import CoordinateRNG
from .bindings import Bindings
from .kernel import step, legal_actions, initial_budgets
from .timeline import Timeline
from .interventions import do, Intervention
from .guards import RuntimeGuard, ContractViolation, audit_bindings, check_distribution
from .adapter import build_bindings, scan_contracts
from . import defaults as default

__all__ = [
    "ABSENT", "CONTACT", "ResourceVec", "ObjectiveVector", "InfoSet",
    "ShockState", "DiscoveryVector", "StepRecord", "History", "Distribution",
    "CostFunction", "GainFunction", "ValueSignalFunction", "InformationFilter",
    "ShockProcess", "DiscoveryKernel", "ChannelLayer", "ObjectiveUtilityFunction",
    "DecisionPreferenceFunction", "Policy", "CoordinateRNG", "Bindings",
    "step", "legal_actions", "initial_budgets", "Timeline", "do", "Intervention",
    "RuntimeGuard", "ContractViolation", "audit_bindings", "check_distribution",
    "build_bindings", "scan_contracts", "default",
]
