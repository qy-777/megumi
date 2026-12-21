"""Offline author-only WorldKit audits. No UI, model, filesystem or network access at import."""

import json
from collections import Counter, defaultdict

from megumi import HumanSeat, PlanSpace
from megumi.worldkit import (
    assemble_project,
    audit_events,
    branch_once,
    compile_world,
    forced_idle,
    policies_for,
    streams_for,
    utility_for,
)

FORMAT = "megumi-author-audit/1"
EVENT = {"step", "sender", "kind", "action", "target", "id", "place", "route", "quantity"}
DELIVERY = {"receiver", "status", "receivedAction", "receivedKind"}


def require(cond, reason):
    if not cond:
        raise ValueError(reason)


def checks(spec, names, d):
    require(
        type(spec) is dict
        and not spec.keys()
        - {"masterSeed", "streamSeed", "role", "seeds", "strategies", "events", "branches", "outcomes", "detail"},
        "unknown audit field",
    )
    require(spec.get("detail", "full") in ("full", "replay"), "detail must be full or replay")
    role = spec.get("role")
    require(role in names, "role must be an SDK seat name")
    seeds = spec.get("seeds")
    if type(seeds) is dict:
        require(
            set(seeds) == {"start", "stop"}
            and all(type(i) is int for i in seeds.values())
            and 0 < seeds["stop"] - seeds["start"] <= 256,
            "expected 1..256 seeds, stop exclusive",
        )
        seeds = list(range(seeds["start"], seeds["stop"]))
    require(
        type(seeds) is list
        and 1 <= len(seeds) <= 256
        and all(type(i) is int and 0 <= i < 2**32 for i in seeds)
        and len(set(seeds)) == len(seeds),
        "expected distinct unsigned seeds",
    )

    def choice(c):
        require(
            type(c) is dict
            and set(c) == {"step", "actions"}
            and type(c["step"]) is int
            and 1 <= c["step"] <= d["rounds"],
            "expected one-based step and actions",
        )
        require(
            type(c["actions"]) is list
            and 1 <= len(c["actions"]) <= 8
            and all(type(k) is str and k for k in c["actions"]),
            "expected nonempty SDK action list",
        )
        return c["step"], c["actions"]

    strategies = {}
    items = spec.get("strategies", ["auto"])
    require(type(items) is list and items, "strategies must be a nonempty list")
    for item in items:
        if item in ("auto", "wait"):
            name, plan = item, {}
        else:
            require(
                type(item) is dict
                and set(item) == {"name", "choices"}
                and type(item["choices"]) is list
                and item["choices"],
                "expected named choice schedule",
            )
            name = item["name"]
            require(
                type(name) is str and name and name not in ("auto", "wait"),
                "reserved or invalid strategy",
            )
            plan = dict(choice(c) for c in item["choices"])
            require(len(plan) == len(item["choices"]), "duplicate choice step")
        require(name not in strategies, "duplicate strategy name")
        strategies[name] = plan
    branches = spec.get("branches", [])
    require(
        type(branches) is list and (not branches or "auto" in strategies), "branches need auto baseline"
    )
    branches = [choice(c) for c in branches]
    events = spec.get("events", {})
    require(type(events) is dict and len(events) <= 128, "expected event mapping")
    ids = {a.get("id", i) for i, a in enumerate(d["actions"])}
    for label, filters in events.items():
        if type(filters) is dict and "receipt" in filters:
            channel = filters["receipt"]
            fields = (
                {"exchange", "settled"}
                if channel == "exchange"
                else {"id", "status", "amount", "remaining"}
            )
            require(
                type(label) is str
                and label
                and channel in ("exchange", "commitment")
                and filters.get("owner") in names
                and not filters.keys() - fields - {"owner", "step", "receipt"},
                f"invalid receipt {label}",
            )
            for k, v in filters.items():
                if k == "settled":
                    require(type(v) is bool, "expected boolean settled")
                elif k in ("step", "amount", "remaining"):
                    require(
                        type(v) is int and v >= 0 and (k != "step" or 1 <= v <= d["rounds"]),
                        "invalid receipt number",
                    )
                elif k == "status":
                    require(v in ("paid", "claimed", "failed"), "invalid receipt status")
                else:
                    require(type(v) is str and v, "invalid receipt ID")
            continue
        require(
            type(label) is str
            and label
            and type(filters) is dict
            and filters
            and not filters.keys() - EVENT - DELIVERY,
            f"invalid event fields: {label}",
        )
        for key, val in filters.items():
            if key in ("sender", "receiver", "target"):
                ok = val in names
            elif key in ("action", "receivedAction"):
                ok = type(val) is int and val in ids
            elif key in ("step", "quantity", "route", "place"):
                ok = type(val) is int and val >= 0 and (key != "step" or 1 <= val <= d["rounds"])
            elif key == "status":
                ok = val in ("content", "contact", "absent")
            else:
                ok = type(val) is str and bool(val)
            require(ok, f"invalid {label}.{key}")
    outcomes = spec.get("outcomes", {})
    require(
        type(outcomes) is dict
        and all(
            k in names
            and type(v) is list
            and v
            and all(type(x) is str and x for x in v)
            and len(set(v)) == len(v)
            for k, v in outcomes.items()
        ),
        "expected seat -> terminal visible field names",
    )
    count = len(seeds) * (len(strategies) + len(branches))
    require(
        count <= 512 and count * d["rounds"] * len(names) <= 65536,
        "split audit into smaller seed batches",
    )
    return role, seeds, strategies, branches, events, outcomes


class Schedule:
    def __init__(self, local, plan, wait):
        self.local, self.plan, self.wait = local, plan, wait

    async def decide(self, info, legal, **context):
        step = info["turn"] + 1
        if not self.wait and step not in self.plan:
            return await self.local.decide(info, legal, **context)
        return HumanSeat().choose(info, legal, action=["idle"] if self.wait else self.plan[step])


def matching(rows, events, projections):
    hits = {label: [] for label in events}
    for label, f in events.items():
        if "receipt" not in f:
            continue
        owner = f["owner"]
        for step, v in enumerate(projections[owner][1:], 1):
            for receipt in v["info"].get(f["receipt"] + "_receipts", []):
                if receipt["step"] != step - 1:
                    continue
                item = dict(receipt, receipt=f["receipt"], owner=owner, step=step)
                if all(item.get(k) == x for k, x in f.items()):
                    hits[label].append(item)
    for e in rows:
        for label, f in events.items():
            if "receipt" in f:
                continue
            if any(e.get(k) != v for k, v in f.items() if k in EVENT):
                continue
            ref = {k: e[k] for k in ("step", "sender", "event")}
            if not f.keys() & DELIVERY:
                hits[label].append(ref)
                continue
            for delivery in e["deliveries"]:
                received = delivery["received"] or {}
                values = dict(
                    delivery, receivedAction=received.get("action"), receivedKind=received.get("kind")
                )
                if all(values.get(k) == v for k, v in f.items() if k in DELIVERY):
                    hits[label].append(dict(ref, receiver=delivery["receiver"]))
    return hits


def diff(base, alt, step):
    result = {}
    for role, views in base["projections"].items():
        first = {}
        for t, (a, b) in enumerate(zip(views, alt["projections"][role], strict=True)):
            if t < step:
                continue
            if a["info"]["observations"] != b["info"]["observations"]:
                first.setdefault("observationsAfter", t)
            for k in ("info", "legal", "plans", "space"):
                if a.get(k) != b.get(k):
                    first.setdefault(
                        "infoAfter" if k == "info" else "menuAt", t if k == "info" else t + 1
                    )
        result[role] = first
    old, new = base["wire"], alt["wire"]
    require(
        old["initial"] == new["initial"] and old.get("sampling") == new.get("sampling"),
        "opening mismatch",
    )
    for (t, i, a), (u, j, b) in zip(old["actions"], new["actions"], strict=True):
        require((t, i) == (u, j), "action coordinates differ")
        if a != b:
            if t < step:
                require(t == step - 1 and i == base["actor"], "uncontrolled prefix difference")
            else:
                result[base["names"][i]].setdefault("actionAt", t + 1)
    return result


def summarize(runs, branches, events, names):
    ok = [r for r in runs if r["ok"]]
    valid = [b for b in branches if b["ok"] and b["changed"]]
    result = {
        "format": FORMAT,
        "access": "author-private",
        "requested": len(runs),
        "passed": len(ok),
        "failed": len(runs) - len(ok),
        "branches": {
            "requested": len(branches),
            "passed": sum(b["ok"] for b in branches),
            "changed": len(valid),
            "differentOutcome": sum(b.get("outcomeChanged") is True for b in valid),
            "outcomesCompared": sum(b.get("outcomeChanged") is not None for b in valid),
        },
        "byStrategy": {},
        "sameOutcomeDifferentPaths": [],
    }
    groups = defaultdict(dict)
    for r in ok:
        if r["outcome"]:
            paths = groups[json.dumps(r["outcome"], sort_keys=True)]
            if len(paths) < 2:
                paths.setdefault(r["path"], r["witness"])
    for outcome, paths in groups.items():
        if len(paths) > 1:
            result["sameOutcomeDifferentPaths"].append(
                {"outcome": json.loads(outcome), "witnesses": list(paths.values())}
            )
    result["branches"]["bySeat"] = {
        name: {
            "differentObservations": sum("observationsAfter" in b["first"][name] for b in valid),
            "differentLaterAction": sum("actionAt" in b["first"][name] for b in valid),
            "observationsDifferedBeforeFirstDifferentAction": sum(
                b["first"][name].get("observationsAfter", float("inf"))
                < b["first"][name].get("actionAt", -1)
                for b in valid
            ),
        }
        for name in names
    }
    for strategy in dict.fromkeys(r["strategy"] for r in runs):
        group = [r for r in ok if r["strategy"] == strategy]
        seats = {}
        for role in names:
            counts = Counter(plan for r in group for plan in r["choices"][role])
            seats[role] = {
                "activeSteps": sum(r["active"][role] for r in group),
                "choiceSteps": sum(counts.values()),
                "topPlans": [[json.loads(k), v] for k, v in counts.most_common(3)],
                "noNonIdleRuns": sum(role in r["idleOnly"] for r in group),
                "inactiveRuns": sum(not r["active"][role] for r in group),
            }
        result["byStrategy"][strategy] = {
            "requested": sum(r["strategy"] == strategy for r in runs),
            "passed": len(group),
            "seats": seats,
            "events": {
                k: {
                    "runs": sum(bool(r["hits"][k]) for r in group),
                    "matches": sum(len(r["hits"][k]) for r in group),
                }
                for k in events
            },
        }
    return result


async def audit(world, spec):
    """Trusted author entry point; all output, even the summary, is private."""
    d = world
    w, names, menu, signals = compile_world(d)
    role, seeds, strategies, branches, events, outcomes = checks(spec, names, d)
    coordinates = {"masterSeed": spec.get("masterSeed", 17), "streamSeed": spec.get("streamSeed", "seed")}
    for k, x in coordinates.items():
        require(x == "seed" or (type(x) is int and 0 <= x < 2**32), f"{k}: expected seed or uint32")
    actor = names.index(role)
    runs, comparisons, witnesses = [], [], {}

    async def trial(seed, strategy, plan):
        local = policies_for(d, names, menu, signals, diagnostics=True)
        seats = local.copy()
        if plan or strategy == "wait":
            seats[role] = Schedule(local[role], plan, strategy == "wait")
        s = w.session(master, seats=seats, streams=streams)
        projections = {k: [] for k in names}
        choices = {k: [] for k in names}
        active = dict.fromkeys(names, 0)
        forced = set()
        acted = set()
        controlled = {}
        for t in range(d["rounds"]):
            views = {k: w.observe(s, k) for k in names}
            require(all(v.step == t for v in views.values()), "session step mismatch")
            for k, v in views.items():
                projections[k].append(v.model_dump(mode="json", exclude_none=True))
                if forced_idle(v):
                    forced.add((k, t))
                active[k] += int(v.active)
            if t + 1 in plan:
                v = views[role]
                require(v.active, f"inactive seat at step {t + 1}")
                legal = (
                    PlanSpace.restore(v.space) if v.space is not None else [tuple(a) for a in v.plans]
                )
                require(
                    tuple(plan[t + 1]) in legal, f"step {t + 1}: illegal plan for {role}: {plan[t + 1]}"
                )
            if (strategy == "wait" or t + 1 in plan) and views[role].active:
                controlled[t] = {
                    "reason": "wait" if strategy == "wait" else "fixed",
                    "intent": ["idle"] if strategy == "wait" else plan[t + 1],
                }
            try:
                async for _ in s.stream(auto=True, max_steps=1):
                    pass
            except Exception as exc:
                while isinstance(exc, ExceptionGroup):
                    exc = exc.exceptions[0]
                raise ValueError(f"step {t + 1}: {exc}") from exc
        terminal = {k: w.observe(s, k) for k in names}
        for k, v in terminal.items():
            projections[k].append(v.model_dump(mode="json", exclude_none=True))
        wire = w.export(s).to_dict()
        require(wire["master_seed"] == master and wire["episode_id"] == 0
                and wire["sampling"]["streams"] == streams, "exported coordinates disagree")
        rows = audit_events(d, wire, authorized=True)
        for t, i, acts in wire["actions"]:
            k = names[i]
            if acts and acts != ["idle"]:
                acted.add(k)
            view = projections[k][t]
            if view["active"] and (k, t) not in forced:
                choices[k].append(json.dumps(acts, separators=(",", ":")))
        evidence = {k: list(p.diagnostics.values()) for k, p in local.items()}
        evidence[role].extend(dict(entry, turn=t, seat=role) for t, entry in controlled.items())
        evidence[role].sort(key=lambda x: x["turn"])
        outcome = {}
        for k, fields in outcomes.items():
            visible = terminal[k].info.visible or {}
            for field in fields:
                require(field in visible, f"{k}: unavailable terminal field {field}")
                outcome.setdefault(k, {})[field] = visible[field]
        key = str(len(witnesses))
        hits = matching(rows, events, projections)
        for e in rows:
            for delivery in e["deliveries"]:
                delivery.pop("stages", None)
        witness = {
            "actor": actor,
            "names": names,
            "wire": wire,
            "events": rows,
            "diagnostics": evidence,
            "projections": projections,
        }
        path = json.dumps(wire["actions"], separators=(",", ":"))
        import hashlib

        return {
            "seed": seed,
            "strategy": strategy,
            "ok": True,
            "witness": key,
            "fingerprint": wire["fingerprint"],
            "path": hashlib.sha256(path.encode()).hexdigest(),
            "active": active,
            "choices": choices,
            "idleOnly": [k for k in names if active[k] and k not in acted],
            "hits": hits,
            "outcome": outcome,
            "utility": {k: utility_for(d, names, signals, v.info) for k, v in terminal.items()},
        }, witness

    for seed in seeds:
        master, stream = (seed if x == "seed" else x for x in coordinates.values())
        streams = streams_for(d, stream)
        actual = dict(masterSeed=master, episodeId=0, streams=streams)
        first_key = len(witnesses)
        base = None
        for strategy, plan in strategies.items():
            try:
                row, accepted = await trial(seed, strategy, plan)
                witnesses[row["witness"]] = accepted
                if strategy == "auto":
                    base = row
            except Exception as exc:  # noqa: BLE001 - report failed SDK trials separately
                row = {"seed": seed, "strategy": strategy, "ok": False, "error": str(exc)}
            row.update(actual)
            runs.append(row)
        for step, actions in branches:
            record = {"seed": seed, "step": step, "actions": actions, "ok": False}
            try:
                require(base is not None, "automatic baseline failed")
                original = witnesses[base["witness"]]
                record["baseline"] = base["witness"]
                require(original["projections"][role][step - 1]["active"], "inactive branch seat")
                previous = next(
                    a for t, i, a in original["wire"]["actions"] if t == step - 1 and i == actor
                )
                record["previous"] = previous
                wire = await branch_once(d, original["wire"], step, role, actions)
                other, changed = await trial(seed, "branch", {} if previous == actions else {step: actions})
                require(
                    wire["fingerprint"] == other["fingerprint"],
                    "fresh policy and resumed branch disagree",
                )
                first = diff(original, changed, step)
                record.update(
                    ok=True,
                    witness=other["witness"],
                    changed=previous
                    != next(a for t, i, a in wire["actions"] if t == step - 1 and i == actor),
                    fingerprint=other["fingerprint"],
                    first=first,
                    hits=other["hits"],
                    outcome=other["outcome"],
                    utility=other["utility"],
                    outcomeChanged=(other["outcome"] != base["outcome"]) if outcomes else None,
                )
                witnesses[other["witness"]] = changed
            except Exception as exc:  # noqa: BLE001 - keep independent branches running
                record["error"] = str(exc)
            record.update(actual)
            comparisons.append(record)
        if spec.get("detail") == "replay":
            for idx in range(first_key, len(witnesses)):
                item = witnesses[str(idx)]
                for k in ("events", "diagnostics", "projections"):
                    item.pop(k)
    summary = summarize(runs, comparisons, events, names)
    summary["coordinates"] = dict(coordinates, episodeId=0)
    summary["role"] = role
    summary["sdk"] = "2.1.0rc1"
    summary["configHash"] = w.config_hash
    import hashlib

    summary["worldSha256"] = hashlib.sha256(
        json.dumps(
            d, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
        ).encode()
    ).hexdigest()
    return {"summary": summary, "runs": runs, "branches": comparisons, "witnesses": witnesses}


def main():
    import argparse
    import asyncio
    import os
    from pathlib import Path

    os.environ["MEGUMI_SANDBOX_MODE"] = "1"
    parser = argparse.ArgumentParser(description="Private local author verification for WorldKit 2.1.0rc1")
    parser.add_argument("world", type=Path)
    parser.add_argument("spec", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()

    def unique(pairs):
        require(len(dict(pairs)) == len(pairs), "duplicate JSON key")
        return dict(pairs)

    def load(path):
        return json.loads(path.read_bytes(), object_pairs_hook=unique)

    payload = load(args.world)
    if "manifest.json" in payload:
        d, _ = assemble_project(payload)
    elif payload.get("type") == "project":
        require(payload.get("runtime") == "2.1.0rc1", "expected 2.1.0rc1 project")
        d = payload["world"]
    else:
        d = payload
    result = asyncio.run(audit(d, load(args.spec)))
    out = args.out
    out.mkdir(mode=0o700, parents=True, exist_ok=False)

    def dump(x):
        return json.dumps(x, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n"

    (out / "summary.json").write_text(dump(result["summary"]), encoding="utf8")
    for key in ("runs", "branches"):
        (out / (key + ".jsonl")).write_text("".join(map(dump, result[key])), encoding="utf8")
    (out / "witnesses").mkdir()
    for key, value in result["witnesses"].items():
        (out / "witnesses" / (key + ".json")).write_text(dump(value), encoding="utf8")
    print("private report", out)
    return int(any(not r["ok"] for group in ("runs", "branches") for r in result[group]))


if __name__ == "__main__":
    raise SystemExit(main())
