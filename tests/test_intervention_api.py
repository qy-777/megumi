"""Public parsing, execution and failure semantics on the installed distribution."""
from copy import deepcopy
from types import ModuleType

import pytest

import megumi
from megumi import parse_interventions
from megumi.kernel import Bindings
from megumi.kernel.sandbox import SandboxLimitError


def test_ordered_scoped_ops_apply_to_real_bindings():
    assert "parse_interventions" in megumi.__all__
    assert not parse_interventions(None).ops and not parse_interventions([]).ops
    declarations = [
        {"op": "clamp_budget", "actor": 0, "amount": 3, "meta": {"source": "test"}},
        {"op": "clamp_budget", "actor": 0, "amount": 1, "scope": {"t_from": 1, "t_to": 2}},
    ]
    original = deepcopy(declarations)
    seq = parse_interventions(declarations)
    base = Bindings.standard(actors=[0], actions=["idle"], pairs=[], values={},
                             discovery_p={}, cost_table={})
    assert seq.describe()[0]["meta"] == {"source": "test"}
    for t, limit in enumerate((3, 1, 3)):
        current = base
        for op in seq.ops:
            current = op.apply(current, (), t)
        assert current.meta["budget_overrides"]["0"] == limit
    assert "budget_overrides" not in base.meta
    assert declarations == original


def test_default_sandbox_and_explicit_trusted_hooks(monkeypatch):
    monkeypatch.delenv("MEGUMI_SANDBOX_MODE", raising=False)
    hooks = ModuleType("hooks")
    hooks.choose = lambda *args: "idle"
    item = {"set": "policy", "value": "hooks:choose"}
    with pytest.raises(SandboxLimitError) as caught:
        parse_interventions([item], hooks)
    assert caught.value.status == 403
    seq = parse_interventions([item], hooks, sandbox=False)
    assert seq.describe()[0]["name"] == "set.policy"
    monkeypatch.setenv("MEGUMI_SANDBOX_MODE", "1")
    for value in ("hooks:choose", "nonexistent_package:choose", hooks.choose):
        with pytest.raises(SandboxLimitError) as refused:
            parse_interventions([{"op": "override_policy", "policy": value}], hooks, sandbox=False)
        assert refused.value.status == 403


def test_builtin_policy_and_filter_are_declarative():
    result = parse_interventions([
        {"set": "policy", "value": "uniform"},
        {"op": "filter_for", "i": 0, "information_filter": "full"},
    ])
    assert [op.name for op in result.ops] == ["set.policy", "filter_for(0)"]


@pytest.mark.parametrize("bad", [
    None, {"op": "add"}, {"op": "describe"}, {"op": "from_descriptors"},
    {"op": "clamp_budget", "actor": 0, "amount": -1},
    {"op": "clamp_budget", "actor": 0, "amount": float("nan")},
    {"op": "clamp_budget", "actor": 0, "amount": 1, "scope": {"typo": 2}},
    {"set": "policy", "value": "uniform", "op": "override_gain"},
])
def test_invalid_rows_fail_instead_of_silently_skipping(bad):
    with pytest.raises(ValueError, match=r"interventions\[1\]"):
        parse_interventions([{"set": "policy", "value": "uniform"}, bad])
