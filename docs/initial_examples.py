"""Installed rc1 acceptance oracles for fixed outcomes. No sampling code."""
import asyncio
import json
import sys

from megumi import World, history_fingerprint


def compile_case(actors, state, visible):
    return World.from_yaml(json.dumps(dict(
        rounds=1, actors=actors,
        runtime=dict(initial_state=state, visible_fields=visible),
    )))


async def finish(w, s):
    async for _ in s.stream(auto=True):
        pass
    bundle = w.export(s)
    assert history_fingerprint(w.replay(bundle)) == bundle.to_dict()["fingerprint"]
    return bundle.to_dict()["fingerprint"]


async def lab():
    # All positive-support joint outcomes for linked thresholds 30 and 70.
    views, result = [], []
    for short, rush in [(0, 0), (0, 1), (1, 1)]:
        state = dict(short=short, rush=rush)
        w = compile_case(dict(guest=dict(budget=1), host=dict(budget=1)),
                         state, dict(guest=["short", "rush"]))
        s = w.session(7)
        assert w.observe(s, "guest").info.visible == state
        views.append(w.observe(s, "host").model_dump(mode="json"))
        result.append(await finish(w, s))
    assert views[0] == views[1] == views[2]
    return result


async def benchmark():
    # Fixed state and private objective. Only the holder may see the objective.
    result = []
    for seed in (7, 8):
        views = []
        for prompt in ("hold", "release"):
            actors = dict(a=dict(budget=1, stable_actor_id="personA",
                                 hidden_objectives=[dict(id=prompt, prompt=prompt)]),
                          b=dict(budget=1))
            w = compile_case(actors, dict(stock=1), dict(a=["stock"]))
            s = w.session(seed)
            assert w.observe(s, "a").info.private_goal == prompt
            views.append(w.observe(s, "b").model_dump(mode="json"))
            assert w.observe(s, "b").info.private_goal is None
            cp = s.checkpoint(w.id, w.config_hash)
            restored = w.restore(json.loads(cp.model_dump_json()))
            assert w.observe(restored, "a") == w.observe(s, "a")
            result.append(await finish(w, restored))
        assert views[0] == views[1]
    return result


if __name__ == "__main__":
    print(asyncio.run({"lab": lab, "benchmark": benchmark}[sys.argv[1]]()))
