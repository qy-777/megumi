"""Run a complete synthetic plan using the installed SDK, without checkout imports."""
import json
import runpy
from pathlib import Path
from megumi.worldkit import compile_institutions, EvidenceHost
from megumi import history_fingerprint


def run():
    root = Path(__file__).resolve().parent
    author = runpy.run_path(str(root / "preflight.py"))
    doc = author["read"](root / "main.json")
    plan = author["read"](root / "main-plan.json")
    report = author["preflight"](doc)
    if not report["ok"]:
        raise ValueError(report)
    world, roles, menu, signals = compile_institutions(doc)
    host = EvidenceHost(world, plan["seed"])
    for batch in plan["batches"]:
        for role in roles:
            if batch["plans"][role] not in host.observe(role)["plans"]:
                raise ValueError("plan does not match seat menu")
        host.advance(**batch)
    proof = host.audit(authorized=True)
    anchor = proof["digest"]  # In a deployment store this separately on the trusted side.
    EvidenceHost.verify(world, proof, trusted_digest=anchor, authorized=True)
    if history_fingerprint(world.replay(host.export())) != host.fingerprint:
        raise ValueError("replay mismatch")
    return dict(config=world.config_hash, steps=host.step, replay=host.fingerprint,
                journal=proof["payload"]["journal"])


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
