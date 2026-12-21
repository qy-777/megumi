"""Run the existing compiled scenario through the trusted discrete host API."""
import json

from megumi import HostSession, history_fingerprint
from megumi.organization import compile_structure


async def verify(example):
    world, _, _ = compile_structure(*example())
    game = HostSession(world, seed=17)
    for t, orders in enumerate(({"a": "tell", "b": "tell"}, {"c": "relay"}, {})):
        assert game.step == t and not game.finished
        plans = {k: [orders.get(k, "idle")] for k in world.rules.actors}
        before = game.observe("c")
        if t == 1:
            assert before["info"]["observations"] == [[0, 0, 1]]
            assert not game.observe("e")["info"]["observations"]
            assert ["relay"] in before["plans"]
        try:
            await game.advance_async(step=t, plans=plans | {"e": ["tell"]})
        except ValueError:
            assert game.observe("c") == before and game.step == t
        else:
            raise AssertionError("illegal plan committed")
        assert await game.advance_async(step=t, plans=plans) is None
    assert game.finished and game.step == 3
    wire = json.loads(json.dumps(game.export(), allow_nan=False))
    assert history_fingerprint(world.replay(wire)) == wire["fingerprint"] == game.fingerprint
    return game.fingerprint
