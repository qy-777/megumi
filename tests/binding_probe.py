"""Cross-runtime vector for simultaneous authority and private messages."""
import json
from pathlib import Path

from megumi import HostSession, history_fingerprint
from megumi.worldkit import compile_world


async def verify(path="examples/organization/audience.json"):
    d = json.loads(Path(path).read_bytes())
    w, names, menu, signals = compile_world(d)
    game = HostSession(w, seed=17)
    ids = {row["index"]: key for choices in menu.values()
           for key, row in choices.items() if row["kind"] == "task"}
    orders = [{4: 0}, {7: 1, 9: 5}, {4: 2}, {7: 3, 4: 4}, {}, {}]
    for t, order in enumerate(orders):
        views = {n: game.observe(n) for n in names}
        assert (ids[3] in views["r7"]["legal"]) == (t == 3)
        assert (ids[2] in views["r4"]["legal"]) == (t == 2)
        assert views["r7"]["info"]["visible"]["binding1"] == int(t == 3)
        assert "binding1" not in views["r9"]["info"]["visible"]
        if t == 1:
            assert not views["r9"]["info"]["observations"]
        if t == 4:
            assert any(turn == 3 and src == 1 and signals[symbol][1] == 3
                       for turn, src, symbol in views["r4"]["info"]["observations"])
        plans = {n: [ids[order[int(n[1:])]] if int(n[1:]) in order else "idle"] for n in names}
        if t in (2, 4):
            try:
                await game.advance_async(step=t, plans=plans | {"r7": [ids[3]]})
            except ValueError:
                assert game.step == t and views == {n: game.observe(n) for n in names}
            else:
                raise AssertionError("unauthorized report")
        await game.advance_async(step=t, plans=plans)
    assert history_fingerprint(w.replay(game.export())) == game.fingerprint
    return game.fingerprint


if __name__ == "__main__":
    import asyncio
    print(asyncio.run(verify()))
