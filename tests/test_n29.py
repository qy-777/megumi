import asyncio
import runpy
from pathlib import Path

from megumi.organization import compile_structure


def test_event_evidence():
    probe = runpy.run_path(str(Path(__file__).with_name("n29_probe.py")))
    assert asyncio.run(probe["verify"]()) == "2077cb9b45a9ae033df0b8499bce814b02ad63332ef55661c6efe4b52f9ea433"


def test_authority_separation():
    probe = runpy.run_path(str(Path(__file__).with_name("n29_probe.py")))

    async def check():
        for veto, executor in (("c", "d"), ("a", "d"), ("c", "b"), ("a", "b")):
            base, spec = probe["signatures"](False)
            spec["bindings"].update(veto=[veto], execute=[executor])
            runtime = base["runtime"]
            runtime["visible_fields"] = {executor: list(runtime["initial_state"])}
            w, _, _ = compile_structure(base, spec)
            v, _, _ = await probe["play"](w, [{"a": ["first"], "b": ["second"]}, {}])
            assert {k for k, val in v[0].items() if "veto" in val.legal} == {veto}
            assert {k for k, val in v[1].items() if "execute" in val.legal} == {executor}
            assert all(view.info.budget == [2] for view in v[0].values())

    asyncio.run(check())


def test_withdrawal_keeps_cost_and_observation():
    p = runpy.run_path(str(Path(__file__).with_name("commitment_probe.py")))

    async def check():
        w, s = p["start"](p["document"]())
        await p["step"](s, "ask1")
        await p["step"](s, "cancel1", "yes1")
        for _ in range(5):
            await p["step"](s)
        rows = w.joint_audit(w.export(s).to_dict(), authorized=True)
        assert w.observe(s, "a").info.budget == [7]
        assert w.observe(s, "c").info.observations == [(0, 0, "⊥")]
        assert any(r["action"] == "cancel1" and r["status"] == "silent" for r in rows)
        assert not any(r["discovered"] for r in rows if r["step"])

    asyncio.run(check())
