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
    ActionScope, SCOPES, ScheduleEffect, StatePatch, ActionEvent, EventRef, ActionModel,
)
from .rng import CoordinateRNG
from .bindings import Bindings
from .kernel import (step, legal_actions, initial_budgets, advance, advance_record,
                     apply_interventions, run, replay, terminal_objective,
                     terminal_preference)
from .interventions import do, Scope, Intervention, apply_clamps
from .guards import (RuntimeGuard, ContractViolation, audit_bindings,
                     check_distribution, check_resource, locate)
from .multiaction import step_events, action_model
from .events import (normalize_events, recipients, visibility, bundle_cost,
                     check_bundle, legal_bundles, relay_chain, describe_events)
from . import defaults as default
from .sandbox import (LIMITS as SANDBOX_LIMITS, SandboxLimitError,
                      configure_from_env, enforce_limits, call_with_timeout)
