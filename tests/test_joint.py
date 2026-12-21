import json
import runpy
import pytest
from megumi import World

probe = runpy.run_path("tests/joint_probe.py")
run = probe["run"]
example = probe["example"]


def test_trace():
    import asyncio

    assert asyncio.run(probe["verify"]()) == "fc4a2c8fe25b5c6a3258d2d175ca9ac7"


def test_zero_and_authority():
    d = example(0)
    del d["runtime"]["joint"]["sources"]
    w, wire, rows, v = run(d)
    del d["runtime"]["joint"]
    w2, wire2, _, v2 = run(d)
    assert wire == wire2 and v == v2 and w.config_hash == w2.config_hash
    for value in (False, 1, None):
        with pytest.raises(PermissionError):
            w.joint_audit(wire, authorized=value)
    with pytest.raises(ValueError):
        w.joint_audit(dict(wire, fingerprint="0" * 32), authorized=True)
    with pytest.raises(ValueError):
        run(example())[0].replay(wire)
    assert "channel_trace" not in json.dumps(wire)


def test_permutations_and_repetition():
    d = example(0.5)

    def collect(rows):
        return {(r["source"], r["target"], r["event"]): r for r in rows}

    _, _, rows, _ = run(d, 5, ["send", "copy"])
    assert len([r for r in rows if r["target"] == "c" and r["evidence"] == "origin"]) == 2
    d["edges"].reverse()
    d["actions"][0:2] = d["actions"][1::-1]
    d["actors"]["a"]["actions"] = ["copy", "send", "idle"]
    d["actors"] = dict(reversed(d["actors"].items()))
    assert collect(rows) == collect(run(d, 5, ["copy", "send"])[2])
    repeated = run(d, 5, ["send", "send"])[2]
    assert len({r["event"] for r in repeated if r["source"] == "a"}) == 2


@pytest.mark.parametrize("layer", ["out", "base", "in"])
def test_partial_groups_and_crn(layer):
    d = example(0)
    idx = ["out", "base", "in"].index(layer)
    d["noise"] = [0.5 if i == idx else 1 for i in range(3)]

    def sample(seed):
        return {r["target"]: r["trace"][idx + 1] for r in run(d, seed)[2] if r["source"] == "a"}

    independent = [sample(i) for i in range(10)]
    assert any(x["c"] != x["d"] for x in independent)
    d["runtime"]["joint"]["draws"] = [
        dict(source="a", target=n, layer=layer, group="pair") for n in "cd"
    ]
    shared = [sample(i) for i in range(10)]
    assert all(x["c"] == x["d"] for x in shared)
    assert any(x["c"] != x["e"] for x in shared)
    assert [x["e"] for x in shared] == [x["e"] for x in independent]
    d["runtime"]["joint"]["draws"].reverse()
    assert sample(2) == shared[2]


def test_obscured_input_never_changes_other_decoding():
    for key in ("disclosure", "detection"):
        d = example()
        d["edges"][1][key] = 0
        v = run(d)[3]
        d["actions"][2]["signal"] = 0
        assert run(d)[3] == v


def test_reference_errors():
    d = example()
    d["runtime"]["joint"]["draws"] = [dict(source="a", target="c", group="g", layer="in")] * 2
    with pytest.raises(ValueError, match="distinct"):
        World.from_yaml(json.dumps(d))
    d = example()
    d["actors"]["c"]["reception"] = "identity"
    with pytest.raises(ValueError, match="bypass"):
        World.from_yaml(json.dumps(d))
    d = example()
    d["runtime"]["joint"]["sources"]["typo"] = "missing"
    with pytest.raises(ValueError, match="sources"):
        World.from_yaml(json.dumps(d))

def test_received_not_sent_or_decoded_controls_conflict():
    d = example()
    # Base flips 1 to 0, decoder flips it back. Equal delivered inputs.
    d["edges"][1]["noise"] = [1, 0, 0]
    rows = run(d)[2]
    assert [r["trace"] for r in rows if r["target"] == "c"] == [[0,0,0,0],[1,1,0,1]]
    # Different inputs, identical private unary candidates. Conflict still applies.
    d["edges"][1]["noise"] = [1, 1, 0]
    rows = run(d)[2]
    assert [r["trace"] for r in rows if r["target"] == "c"] == [[0,0,0,"⊥"],[1,1,1,"⊥"]]


def test_edge_order_does_not_reorder_inbox():
    d = example(.5)
    before = run(d, 7)
    d["edges"].reverse()
    after = run(d, 7)
    assert before[3] == after[3]
    assert before[1]["fingerprint"] == after[1]["fingerprint"]
