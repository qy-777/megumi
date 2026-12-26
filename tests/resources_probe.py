"""Portable consumer probe, using only public SDK methods."""
import json
from megumi import HostSession, history_fingerprint
from megumi.worldkit import compile_resources


async def drive(case, host_type=HostSession):
    world, names, menu, signals = compile_resources(case["document"])
    game = host_type(world, case["seed"])
    def frame():
        return dict(step=game.step, fingerprint=game.fingerprint,
                    views={name: game.observe(name) for name in names})
    frames = [frame()]
    for step, batch in enumerate(case["batches"]):
        await game.advance_async(step=step, **batch)
        frames.append(frame())
    assert game.finished
    history = world.replay(game.export())
    assert [history_fingerprint(history[:i]) for i in range(len(history)+1)] == [
        row["fingerprint"] for row in frames]
    return game, dict(config=world.config_hash, frames=frames)


async def verify_portable(cases):
    from megumi.worldkit import EvidenceHost, compile_resources
    result = {}
    for name, case in cases.items():
        if name == "conflict":
            try:
                compile_resources(case["document"])
            except ValueError as exc:
                assert exc.field == "assetFee"
                continue
            raise AssertionError("conflict accepted")
        host, trace = await drive(case, EvidenceHost)
        audit = host.audit(authorized=True)
        world = compile_resources(case["document"])[0]
        assert await EvidenceHost.verify_async(world, audit, trusted_digest=audit["digest"],
                                              authorized=True)
        result[name] = dict(trace=trace, declarations=audit["payload"]["declarations"],
                            fingerprint=host.fingerprint)
    for a, b in (("relay", "unlinked"), ("shared", "distinct")):
        assert result[a]["trace"] == result[b]["trace"]
        assert result[a]["declarations"] != result[b]["declarations"]
    return result
