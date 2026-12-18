"""Shared physical regression vectors for CPython and Pyodide."""
from megumi import World, HumanSeat, history_fingerprint
from megumi.schemas.wire import replay_wire


async def verify(text, world_id, expected):
    world = World.from_yaml(text, world_id=world_id)
    assert world.config_hash == expected[0], (world_id, world.config_hash)
    session = world.session(42)
    async for _ in session.stream(auto=True):
        continue
    assert history_fingerprint(session.line.history) == expected[1]
    data = world.export(session).to_json()
    replay_wire.validate_json(data)
    assert history_fingerprint(world.replay(data)) == expected[1]

    manual = world.session(42, seats={"sender": HumanSeat()})
    moves = ["release", "ferry", "idle", "idle"] if world_id == "communication" else ["send", "send", "idle"]
    for action in moves:
        assert action in world.observe(manual, "sender").legal
        async for _ in manual.stream(actions={0: [action]}):
            continue
    assert history_fingerprint(manual.line.history) == expected[2]
    assert history_fingerprint(world.replay(world.export(manual))) == expected[2]
