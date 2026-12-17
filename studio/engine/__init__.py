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
    DecisionPreferenceFunction, Policy, BundlePolicy,
    ActionScope, SCOPES, ActionEvent, EventRef, ActionModel,
)
from .rng import CoordinateRNG
from .bindings import Bindings
from .kernel import (step, legal_actions, initial_budgets, advance, advance_record,
                     apply_interventions, run, replay, terminal_objective,
                     terminal_preference)
from .timeline import Timeline
from .interventions import do, Scope, Intervention, apply_clamps
from .guards import (RuntimeGuard, ContractViolation, audit_bindings,
                     check_distribution, check_resource, locate)
from .adapter import build_bindings, build_runtime, scan_contracts, has_custom_engine, load_hooks
from .bridge import engine_summary, engine_contract, engine_counterfactual
from .multiaction import step_events, action_model
from .events import (normalize_events, recipients, visibility, bundle_cost,
                     check_bundle, legal_bundles, relay_chain, describe_events)
from .adapter import parse_action_model
from . import defaults as default
from .sandbox import (LIMITS as SANDBOX_LIMITS, SandboxLimitError,
                      configure_from_env, enforce_limits, call_with_timeout)
from .telemetry import (extract_effort_ledger, extract_misreading_chains,
                        telemetry_report)
from .counterfactual import CounterfactualRunner, TimelineDiff
from .ui_schema import UIProtocol, validate_ui_protocol
from .replay_bundle import (ReplayBundle, export_bundle, import_bundle,
                            replay_bundle, hash_config, history_fingerprint)

__all__ = [
    "ABSENT", "CONTACT", "ResourceVec", "ObjectiveVector", "InfoSet",
    "ShockState", "DiscoveryVector", "StepRecord", "History", "Distribution",
    "CostFunction", "GainFunction", "ValueSignalFunction", "InformationFilter",
    "ShockProcess", "DiscoveryKernel", "ChannelLayer", "ObjectiveUtilityFunction",
    "DecisionPreferenceFunction", "Policy", "CoordinateRNG", "Bindings",
    "step", "legal_actions", "initial_budgets", "advance", "advance_record",
    "apply_interventions", "run", "replay", "terminal_objective",
    "terminal_preference", "Timeline", "do", "Scope", "Intervention",
    "apply_clamps", "RuntimeGuard", "ContractViolation", "audit_bindings",
    "check_distribution", "check_resource", "locate", "build_bindings",
    "build_runtime", "scan_contracts", "has_custom_engine", "load_hooks",
    "engine_summary", "engine_contract", "engine_counterfactual",
    "BundlePolicy", "ActionScope", "SCOPES", "ActionEvent", "EventRef",
    "ActionModel", "step_events", "action_model", "normalize_events",
    "recipients", "visibility", "bundle_cost", "check_bundle",
    "legal_bundles", "relay_chain", "describe_events", "parse_action_model",
    "default", "SANDBOX_LIMITS", "SandboxLimitError", "configure_from_env",
    "enforce_limits", "call_with_timeout", "extract_effort_ledger",
    "extract_misreading_chains", "telemetry_report", "CounterfactualRunner",
    "TimelineDiff", "UIProtocol", "validate_ui_protocol", "ReplayBundle",
    "export_bundle", "import_bundle", "replay_bundle", "hash_config",
    "history_fingerprint",
]
