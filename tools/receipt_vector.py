"""Compare the same folder contract across installed SDK versions."""
import asyncio
from importlib.metadata import version
import json
from pathlib import Path
import tempfile

from megumi import HumanSeat, World, history_fingerprint


async def run(receipts):
    actors = ("a", "b")
    cfg = dict(
        rounds=3,
        actors={k: dict(actions=["idle", "work", "zero"], budget={"unit": 3}) for k in actors},
        actions=[dict(id="idle", idle=True, cost={"unit": 0}),
                 dict(id="work", cost={"unit": 1}),
                 dict(id="zero", signal=0, cost={"unit": 1})],
        edges=[dict(source="a", target="b", detection=1)],
    )
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp)
        (path / "world.yaml").write_text(json.dumps(cfg), encoding="utf8")
        if receipts:
            manifest = dict(events=dict(receipt_visible=True))
            (path / "manifest.json").write_text(json.dumps(manifest), encoding="utf8")
        world = World.load(path, world_id="case")
    session = world.session(28, seats={k: HumanSeat() for k in actors})
    for action in ["idle", "work", "zero"]:
        assert [action] in world.observe(session, "a").plans
        async for _ in session.stream(actions={0: [action], 1: ["idle"]}):
            pass
    wire = world.export(session).to_dict()
    history = world.replay(wire)
    assert history_fingerprint(history) == wire["fingerprint"]
    out = dict(
        version=version("megumi-engine"), enabled=receipts, fp=wire["fingerprint"],
        seen=world.observe(session, "b").info.observations,
        budget=world.observe(session, "a").info.budget,
        detected=[r.discoveries.get((0, 1)) for r in history],
        receipts=[bool(r.receipts.get(0)) for r in history],
    )
    if hasattr(world, "joint_audit"):
        audit = world.joint_audit(wire, authorized=True)
        out["audit"] = [r["discovered"] for r in audit if r["target"] == "b"]
    return out


if __name__ == "__main__":
    for toggle in (False, True):
        print(json.dumps(asyncio.run(run(toggle))))
