"""Host unit tests. Integration and dual-runtime probes use the full WK compiler."""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from types import MappingProxyType
import asyncio
import json

import pytest

from megumi import HostSession
from megumi.host import _digest
from megumi.runtime.controlled import choose
from megumi.kernel.protocols import CONTACT, ABSENT
from megumi.worldkit import EvidenceHost, compile_resources


SLOT = dict(step=1, actor="r1", sender="r0", mapping={"0": "a5", "*": "idle"})


def source():
    doc = json.loads(Path("tests/resources/relay.json").read_bytes())["document"]
    doc["actions"][-1]["owners"] = [0]
    return compile_resources(doc)[0]


def sample():
    base = source()
    frozen = MappingProxyType(dict(SLOT, mapping=MappingProxyType(SLOT["mapping"])))
    return replace(base, bindings=base.bindings.replace_meta(controls=(frozen,), claims=("rumour",)))


def plans(**choices):
    return {name: [choices.get(name, "idle")] for name in ("r0", "r1", "r2", "r3")}


def run(action, **extra):
    world = sample()
    host = EvidenceHost(world, 17)
    host.advance(step=0, plans=plans(r0=action))
    host.advance(step=1, plans=plans(r1="@auto"), **extra)
    views = [host.observe(r) for r in world.rules.actors]
    host.advance(step=2, plans=plans())
    proof = host.audit(authorized=True)
    assert EvidenceHost.verify(world, proof, trusted_digest=proof["digest"], authorized=True)
    assert proof == json.loads(json.dumps(proof))
    return views, proof


def test_input_dependence_and_unverified_claims():
    views, yes = run("a4")
    other, no = run("a7")
    _, missing = run("idle")
    assert views[2]["info"]["events"][0]["symbol"] == 1
    assert not other[2]["info"]["events"]
    assert views[3] == other[3]
    for proof, symbol, key, action in [(yes, 0, "0", "a5"), (no, 3, "*", "idle"),
                                       (missing, None, None, "idle")]:
        body = proof["payload"]
        row = body["batches"][1]
        assert row["plans"]["r1"] == ["@auto"]
        assert row["expanded"]["r1"] == [action]
        assert row["reads"]["r1"] == dict(read_id="0/r0/0" if symbol is not None else None,
                                            symbol=symbol, key=key, action=action)
        assert not body["declarations"]
        assert [r["step"] for r in body["journal"]] == [0, 1, 2]
    for extra in (dict(claims={"r1": "rumour"}), dict(references={"r1": "0/r0/0"})):
        seats, labelled = run("a4", **extra)
        assert seats == views and labelled["digest"] != yes["digest"]
        detail = labelled["payload"]
        assert detail["wire"] == yes["payload"]["wire"]
        assert bool(detail["declarations"]) == ("references" in extra)
        assert detail["batches"][1]["claims"] == extra.get("claims", {})
        assert all(item["relay_from"] is None for item in detail["delivery"])


def test_async_refusal_then_clean_replay():
    async def exercise():
        world = sample()
        host = EvidenceHost(world, 17)
        await host.advance_async(step=0, plans=plans(r0="a4"))
        assert host.observe("r1")["plans"] == [["@auto"]]
        assert host.observe("r1")["legal"] == ["@auto"]
        assert ["@auto"] not in host.observe("r2")["plans"]

        def state():
            return host.step, host.fingerprint, [host.observe(x) for x in world.rules.actors]

        before = state()
        for args in (dict(plans=plans(r1="a5")), dict(plans=plans()),
                     dict(plans=plans(r1="@auto", r2="@auto")),
                     dict(claims={"r1": "forged"}), dict(claims={"r2": "rumour"}),
                     dict(references={"r1": "0/r3/0"}),
                     dict(plans=plans(r1="@auto", r2="a6"), references={"r2": "0/r0/0"})):
            with pytest.raises(ValueError):
                await host.advance_async(step=1, **dict({"plans": plans(r1="@auto")}, **args))
            assert before == state()
        await host.advance_async(step=1, plans=plans(r1="@auto"))
        await host.advance_async(step=2, plans=plans())
        with pytest.raises(PermissionError):
            host.audit()
        return host.audit(authorized=True)
    proof = asyncio.run(exercise())
    assert proof == run("a4")[1]
    for field in ("reads", "expanded"):
        fake = deepcopy(proof)
        fake["payload"]["batches"][1][field].clear()
        fake["digest"] = _digest(fake["payload"])
        for anchor in (proof["digest"], fake["digest"]):
            with pytest.raises(ValueError):
                EvidenceHost.verify(sample(), fake, trusted_digest=anchor, authorized=True)


def test_declaration_boundaries_and_latest():
    w = source()
    with pytest.raises(ValueError):
        HostSession(sample(), 17)
    with pytest.raises(ValueError):
        EvidenceHost(w, 17).advance(step=0, plans=plans(), claims={})
    for args in (dict(step=3), dict(step=True), dict(sender="r1"), dict(actor="r4"),
                 dict(mapping={"0": "a5"}), dict(mapping={"*": "a6"}), dict(extra=0)):
        with pytest.raises(ValueError):
            EvidenceHost.validate_controls(w, [dict(SLOT, **args)], [])
    with pytest.raises(ValueError):
        EvidenceHost.validate_controls(w, [SLOT, SLOT], [])
    with pytest.raises(ValueError):
        EvidenceHost.validate_controls(w, [], ["x", "x"])
    events = [dict(turn=i, sender=0, symbol=s, id=f"{i}/r0/0")
              for i, s in enumerate((0, 0, CONTACT, ABSENT, 3))]
    events.append(dict(turn=3, sender=2, symbol=3, id="3/r2/0"))
    for order in events, events[::-1]:
        assert choose(dict(SLOT, step=4), 0, order)["read_id"] == "1/r0/0"
