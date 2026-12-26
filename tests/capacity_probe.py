import hashlib
import json
from megumi import HostSession
from megumi.worldkit import Problem, authoring_spec, compile_world


def sample(n):
    return dict(rounds=2, travel=1, places=[dict(id=0)],
                people=[dict(id=i, start=0, energy=2, goal=0, chance=50, mode="wait")
                        for i in range(2)],
                actions=[dict(id=i, kind="task", owners=[i % 2], targets=[], place=0,
                              cost=1, gain=1, public=False, near=False, follow=False,
                              once=True) for i in range(n)])


async def capacity():
    assert authoring_spec()["counts"]["actions"] == [1, 256]
    results = []
    for n in (64, 65, 66):
        world, names, menu, _ = compile_world(sample(n))
        game = HostSession(world, 17)
        def snap():
            return [game.step, game.fingerprint, [game.observe(r) for r in names]]
        ids = {v["index"]: k for k, v in menu["r0"].items() if v["kind"] == "task"}
        key = ids[64 if n > 64 else 62]
        before = snap()
        assert [key] in before[2][0]["plans"] and [ids[0]] in before[2][0]["plans"]
        for _ in range(2):
            try:
                await game.advance_async(step=0, plans={"r0": ["idle"], "r1": [key]})
            except ValueError:
                assert snap() == before
            else:
                raise AssertionError("foreign action accepted")
        await game.advance_async(step=0, plans={"r0": [key], "r1": ["idle"]})
        after = snap()
        assert [key] not in after[2][0]["plans"] and [ids[0]] in after[2][0]["plans"]
        await game.advance_async(step=1, plans={"r0": [ids[0]], "r1": ["idle"]})
        assert game.finished
        world.replay(game.export())
        results.append([n, game.fingerprint, hashlib.sha256(
            json.dumps([before, after], sort_keys=True).encode()).hexdigest()])
    for _ in range(2):
        try:
            compile_world(sample(257))
        except Problem as exc:
            assert exc.field == "actions"
        else:
            raise AssertionError("oversize accepted")
    return results
