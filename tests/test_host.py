import asyncio
import json
import runpy

import pytest
from megumi import HostSession, World, history_fingerprint
from megumi.organization import compile_structure

org = runpy.run_path("tests/organization_probe.py")
example = org["example"]


def test_native_and_host_parity():
    host = runpy.run_path("tests/host_probe.py")
    assert asyncio.run(host["verify"](example)) == "8687b2482414dcd38dee46bc6708ec37"


def test_explicit_batches_and_private_views():
    world, _, _ = compile_structure(*example())
    game = HostSession(world, seed=17)
    expected = world.session(17)

    def snapshot():
        return game.step, game.fingerprint, {name: game.observe(name) for name in world.rules.actors}

    with pytest.raises(ValueError):
        game.export()
    with pytest.raises(ValueError):
        game.observe("unknown")
    view = game.observe("a")
    assert view == json.loads(world.observe(expected, "a").model_dump_json())
    assert json.loads(json.dumps(view, allow_nan=False)) == view
    view["plans"].clear()
    view["info"]["budget"][0] = 0
    assert game.observe("a")["info"]["budget"] == [3]
    batch = {n: ["idle"] for n in world.rules.actors} | {"a": ["tell", "tell"]}
    before = snapshot()
    for wrong in [None, [], {"a": ["tell"]}, batch | {"other": ["idle"]},
                  batch | {False: ["idle"]}, batch | {"a": ["idle", "tell"]},
                  batch | {"e": ["tell"]}, batch | {"a": ["tell"] * 4},
                  batch | {"a": "tell"}, batch | {"a": ("tell",)}, batch | {"a": [False]}]:
        with pytest.raises(ValueError):
            game.advance(step=0, plans=wrong)
        assert snapshot() == before
    for step in (False, 0.0, 1, -1):
        with pytest.raises(ValueError):
            game.advance(step=step, plans=batch)
        assert snapshot() == before
    assert game.advance(step=0, plans=batch) is None
    assert game.observe("a")["info"]["budget"] == [1]
    assert not game.observe("e")["info"]["events"]
    after = snapshot()
    with pytest.raises(ValueError):
        game.advance(step=0, plans=batch)
    assert snapshot() == after


def test_phased_inputs_and_final_state():
    base, structure = example()
    base["rounds"] = 1
    base["runtime"]["phases"] = [{"id": "first", "active": ["a"]}, {"id": "next", "active": ["c"]}]
    world, _, _ = compile_structure(base, structure)
    game = HostSession(world, 3)
    assert not game.observe("c")["active"]
    with pytest.raises(ValueError):
        game.advance(step=0, plans={"a": ["tell"], "c": ["idle"]})
    game.advance(step=0, plans={"a": ["tell"]})
    game.advance(step=1, plans={"c": ["relay"]})
    assert game.finished and not game.observe("c")["active"]
    with pytest.raises(ValueError):
        game.advance(step=2, plans={})
    assert history_fingerprint(world.replay(game.export())) == game.fingerprint


def test_cancel_and_racing_submissions():
    async def play():
        world, _, _ = compile_structure(*example())
        game = HostSession(world, 0)
        batch = {k: ["idle"] for k in world.rules.actors}
        with pytest.raises(RuntimeError, match="advance_async"):
            game.advance(step=0, plans=batch)
        task = asyncio.create_task(game.advance_async(step=0, plans=batch))
        await asyncio.sleep(0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert game.step == 0
        results = await asyncio.gather(*(game.advance_async(step=0, plans=batch)
                                         for _ in range(2)), return_exceptions=True)
        assert results.count(None) == 1
        assert sum(isinstance(r, ValueError) for r in results) == 1
        assert game.step == 1
    asyncio.run(play())


@pytest.mark.parametrize("options", [{"compact_plans": True}, {"dialogue": True}])
def test_unsupported_modes(options):
    base, structure = example()
    base["runtime"].update(options)
    world, _, _ = compile_structure(base, structure)
    with pytest.raises(ValueError, match="explicit plans"):
        HostSession(world, 0)


@pytest.mark.parametrize("trusted_local", [False, True])
def test_large_eager_space_rejected_before_projection(trusted_local):
    world = World.from_yaml(json.dumps({
        "rounds": 1, "actors": {"a": {"budget": {"u": 40}}},
        "actions": [{"id": "x" + str(i), "cost": {"u": 1}} for i in range(15)],
    }))
    with pytest.raises(ValueError, match="workload"):
        HostSession(world, 1, trusted_local=trusted_local)


def test_manifest_can_enable_multiaction_outside_scenario(tmp_path):
    (tmp_path / "manifest.json").write_text('{"events":{"simultaneous":true}}')
    (tmp_path / "world.yaml").write_text("rounds: 1\nactors: {a: {budget: 2}}")
    world = World.load(tmp_path, world_id="case")
    with pytest.raises(ValueError, match="standard"):
        HostSession(world, 0)


def test_signal_requires_route():
    base, spec = example()
    del spec["routes"]
    with pytest.raises(ValueError, match="routes.tell"):
        compile_structure(base, spec)


def test_local_host_without_signals(monkeypatch):
    people = [f"p{i}" for i in range(13)]
    base = dict(rounds=2, actors={p: dict(budget=dict(energy=1)) for p in people},
                actions=[dict(id="wait", cost={"energy": 0}, idle=True),
                         dict(id="work", cost={"energy": 1})], edges=[])
    spec = dict(bindings=dict(team=people), grants=dict(team=["wait", "work"]))
    world, cfg, index = compile_structure(base, spec)
    explicit = compile_structure(base, dict(spec, networks={}, routes={}))
    assert (cfg, index) == explicit[1:]
    with pytest.raises(ValueError, match="workload"):
        HostSession(world, 13)
    with pytest.raises(ValueError, match="boolean"):
        HostSession(world, 13, trusted_local="false")
    game = HostSession(world, 13, trusted_local=True)
    for step, pick in enumerate(("work", "wait")):
        game.advance(step=step, plans={p: [pick] for p in people})
    assert game.finished
    assert history_fingerprint(world.replay(game.export())) == game.fingerprint
    monkeypatch.setenv("MEGUMI_SANDBOX_MODE", "1")
    with pytest.raises(ValueError, match="workload"):
        HostSession(world, 13, trusted_local=True)
