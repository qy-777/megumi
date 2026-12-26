from pathlib import Path
from copy import deepcopy
import asyncio
import json
import runpy
import pytest
from megumi.worldkit import compile_world, compile_resources

drive = runpy.run_path("tests/resources_probe.py")["drive"]


def sample(name):
    return json.loads(Path("tests/resources",name+".json").read_bytes())


def test_usage_and_resale():
    d = sample("economy")
    original = deepcopy(d)
    _, trace = asyncio.run(drive(d))
    assert original == d
    person = [f["views"]["r1"]["info"] for f in trace["frames"]]
    assert [p["visible"]["s0r1"] for p in person] == [0,0,1,1,0]
    assert all("s0" not in p["resource_names"] for p in person)
    assert [p["visible"]["s2r1"] for p in person] == [0,0,0,0,1]
    legacy = deepcopy(d["document"])
    legacy.pop("format")
    legacy["stock"] = [dict(id=x["id"], start=x["start"], target=x["target"],
                            type={"asset":"goods","budget":"supply"}[x["usage"]])
                       for x in legacy.pop("resources")]
    assert compile_world(legacy)[0].config_hash == trace["config"]
    assert compile_resources(legacy)[0].config_hash == trace["config"]


def test_reject_ambiguous_balances():
    d = sample("economy")["document"]
    with pytest.raises(ValueError):
        compile_world(d)
    for item in [dict(stock=[]),dict(resources=d["resources"]*2),dict(format="unknown")]:
        with pytest.raises(ValueError):
            compile_resources(dict(d,**item))
    for field, bad in [("usage","both"),("start",{"r9":1}),("id",True)]:
        x = deepcopy(d)
        x["resources"][0][field] = bad
        with pytest.raises(ValueError):
            compile_resources(x)


from megumi.worldkit import EvidenceHost


def state(h):
    return h.step, h.fingerprint, [h.observe(k) for k in h._world.rules.actors]


def refuse(h, **batch):
    before = state(h)
    with pytest.raises(ValueError):
        h.advance(**batch)
    assert state(h) == before


def test_fee_and_gate():
    x = sample("fee")
    w, names, menu, _ = compile_resources(x["document"])
    assert menu["r1"]["a6"]["assetFee"] == dict(asset=0, amount=1, to=2)
    h = EvidenceHost(w, 17)
    h.advance(step=0, **x["batches"][0])
    wrong = deepcopy(x["batches"][1])
    wrong["plans"]["r1"] = ["a6"]
    refuse(h, step=1, **wrong)
    assert h.observe("r1")["info"]["visible"]["scorer1"] == 0
    for t, batch in enumerate(x["batches"][1:], 1):
        h.advance(step=t, **batch)
        refuse(h, step=t, **batch)
    assert h.observe("r1")["info"]["visible"]["scorer1"] == 2
    for case, end in (("fee",[0,0,1]),("no_fee",[0,1,0]),("decline",[1,0,0])):
        _, trace = asyncio.run(drive(sample(case)))
        rows = [[f["views"][k]["info"]["visible"]["s0"+k] for k in names]
                for f in trace["frames"]]
        assert rows[-1] == end and all(sum(row)==1 for row in rows)
        if case == "fee":
            assert rows[2] == [0,1,0] and rows[3] == end
        if case == "decline":
            assert trace["frames"][-1]["views"]["r1"]["info"]["visible"]["scorer1"] == 0
    for change in (dict(amount=0),dict(amount=0.5),dict(to=1),dict(to=9),dict(asset=3)):
        bad = deepcopy(x["document"])
        bad["actions"][-1]["assetFee"].update(change)
        with pytest.raises(ValueError):
            compile_resources(bad)
    with pytest.raises(ValueError):
        compile_resources(dict(x["document"],slots=2))


def test_references_and_retries():
    x = sample("relay")
    w = compile_resources(x["document"])[0]
    h = EvidenceHost(w, 17)
    h.advance(step=0, **x["batches"][0])
    with pytest.raises(PermissionError):
        h.audit()
    with pytest.raises(ValueError):
        h.audit(authorized=True)
    for token in ("1/r0/0", "99/r0/0", "0/r2/0", "0/r0/1", "", None):
        refuse(h, step=1, plans=x["batches"][1]["plans"], references={"r1":token})
    for role, action in (("r2","a6"), ("r1","idle"), ("r3","a7")):
        plans = {n:["idle"] for n in w.rules.actors}
        plans[role] = [action]
        refuse(h, step=1, plans=plans, references={role:"0/r0/0"})
    bad = deepcopy(x["batches"][1])
    del bad["plans"]["r0"]
    refuse(h, step=1, **bad)
    for i in (1,2):
        h.advance(step=i, **x["batches"][i])
    proof = h.audit(authorized=True)
    clean, _ = asyncio.run(drive(x,EvidenceHost))
    assert proof == clean.audit(authorized=True)
    assert len(proof["payload"]["declarations"][-1]["declared_chain"]) == 3
    assert all(e["native_parent"] is None for e in proof["payload"]["declarations"])
    anchor = proof["digest"]
    assert EvidenceHost.verify(w, proof, trusted_digest=anchor, authorized=True)
    with pytest.raises(PermissionError):
        EvidenceHost.verify(w, proof, trusted_digest=anchor)
    other = compile_resources(sample("fee")["document"])[0]
    with pytest.raises(ValueError):
        EvidenceHost.verify(other, proof, trusted_digest=anchor, authorized=True)
    for field in ("declarations","batches"):
        tampered = deepcopy(proof)
        tampered["payload"][field].reverse()
        with pytest.raises(ValueError):
            EvidenceHost.verify(w, tampered, trusted_digest=anchor, authorized=True)
    forged = deepcopy(proof)
    forged["payload"]["declarations"].clear()
    from hashlib import sha256
    forged["digest"] = sha256(json.dumps(forged["payload"],sort_keys=True,
                                          separators=(",",":")).encode()).hexdigest()
    with pytest.raises(ValueError):
        EvidenceHost.verify(w, forged, trusted_digest=anchor, authorized=True)


def test_vectors():
    cases = {p.stem:sample(p.stem) for p in Path("tests/resources").glob("*.json")}
    run = runpy.run_path("tests/resources_probe.py")["verify_portable"]
    result = asyncio.run(run(cases))
    assert result == json.loads(Path("tests/resources-vectors.json").read_bytes())


def test_async_rejected_reference_retry_and_plain_export():
    async def exercise():
        x = sample("relay")
        world = compile_resources(x["document"])[0]
        host = EvidenceHost(world, 17)
        await host.advance_async(step=0, **x["batches"][0])
        before = state(host)
        for token in ["0/r3/0", "1/r0/0"]:
            with pytest.raises(ValueError, match="invalid reference"):
                await host.advance_async(step=1, plans=x["batches"][1]["plans"],
                                         references={"r1": token})
            assert state(host) == before
        for t in [1, 2]:
            await host.advance_async(step=t, **x["batches"][t])
        plain, _ = await drive(sample("unlinked"))
        assert host.export() == plain.export()
        proof = host.audit(authorized=True)
        assert await EvidenceHost.verify_async(world, proof, trusted_digest=proof["digest"],
                                               authorized=True)
    asyncio.run(exercise())
