import runpy

import pytest
from megumi.kernel.sandbox import SandboxLimitError
from megumi.worldkit import compile_world


def test_declaration_ceiling_without_truncation(monkeypatch):
    sample = runpy.run_path("tests/capacity_probe.py")["sample"]
    d = sample(256)
    d["people"] = [dict(d["people"][0], id=i) for i in range(5)]
    for i, action in enumerate(d["actions"]):
        action["owners"] = [i % 5]
    monkeypatch.setenv("MEGUMI_SANDBOX_MODE", "1")
    with pytest.raises(SandboxLimitError):
        compile_world(d)
    monkeypatch.delenv("MEGUMI_SANDBOX_MODE")
    _, names, menu, _ = compile_world(d)
    assert sorted(row["index"] for r in names for row in menu[r].values()
                  if row["kind"] == "task") == list(range(256))
