"""Public WorldKit probe for symmetric policies, controller rotation and hidden outcomes."""

import asyncio

from megumi import HumanSeat, history_fingerprint
from megumi.worldkit import (
    compile_world,
    estimates_for,
    policies_for,
    streams_for,
    utility_for,
)


def document():
    def person(i):
        return {
            "id": i,
            "start": 0,
            "energy": 6,
            "goal": 0,
            "chance": 0,
            "strategy": "utility",
            "utility": [
                {"kind": "score", "weight": 1},
                {"kind": "energy", "weight": 1},
                {"kind": "meter", "ref": 5, "weight": -1},
            ],
            "forecasts": [
                {
                    "kind": "task",
                    "action": 10,
                    "peer": j,
                    "changes": [
                        {"kind": "score", "delta": 5 if j == (i + 1) % 3 else 1},
                        {"kind": "meter", "ref": 5, "delta": 1},
                    ],
                }
                for j in range(3)
                if j != i
            ]
            + [{"kind": "task", "action": 11, "changes": [{"kind": "score", "delta": 2}]}],
            "rules": [
                {
                    "when": "always",
                    "kind": "task",
                    "peer": (i + 2) % 3,
                    "action": 10,
                    "event": -1,
                    "source": -1,
                    "priority": 1,
                    "weight": 1,
                    "value": 0,
                    "place": -1,
                }
            ],
        }

    def action(key):
        return {
            "id": key,
            "kind": "task",
            "owners": [],
            "targets": [],
            "place": -1,
            "cost": 1,
            "gain": 2,
            "near": False,
            "public": False,
            "follow": False,
        }

    return {
        "rounds": 2,
        "travel": 1,
        "places": [{"id": 0}],
        "slots": 2,
        "meters": [{"id": 5, "start": 0}],
        "people": [person(i) for i in range(3)],
        "actions": [
            dict(
                action(10),
                directed=True,
                hiddenBy=2,
                changes=[{"on": "task", "who": "self", "meter": 5, "delta": 1}],
            ),
            action(11),
        ],
    }


async def play(d, control=None, reference=None):
    w, names, menu, signals = compile_world(d)
    seats = policies_for(d, names, menu, signals)
    if control is not None:
        seats[names[control]] = HumanSeat()
    s = w.session(17, seats=seats, streams=streams_for(d, 31))
    initial = w.observe(s, "r0")
    estimates = estimates_for(d, names, menu, signals, initial.info, initial.legal)
    before = utility_for(d, names, signals, initial.info)
    picks = []
    for t in range(2):
        actions = {} if control is None else {control: reference[t][control]}
        rows = [r async for r in s.stream(actions=actions, delegated={control: t} if actions else None)]
        picks.append({r["actor"]: list(r["actions"]) for r in rows if r["event"] == "seat_decided"})
    after = utility_for(d, names, signals, w.observe(s, "r0").info)
    wire = w.export(s).to_dict()
    assert history_fingerprint(w.replay(wire)) == wire["fingerprint"]
    return wire["fingerprint"], picks, initial, estimates, after - before, menu


async def verify():
    d = document()
    fingerprint, picks, view, values, change, menu = await play(d)
    assert change == 0
    for i in range(3):
        n = f"r{i}"
        assert {menu[n][k]["peer"] for k in picks[0][i]} == {f"r{(i + 1) % 3}", None}
        assert (await play(d, i, picks))[:2] == (fingerprint, picks)
    assert sorted(values[k] for k in picks[0][0]) == [1, 3]
    d["people"][2]["chance"] = 100
    _, other, seen, estimates, result, _ = await play(d)
    assert seen.info == view.info and seen.space == view.space and values == estimates
    assert other[0] == picks[0] and result != change
    d = document()
    d["people"][0]["utility"][0]["weight"] = -1
    _, changed, seen, _, _, _ = await play(d)
    assert changed[0][0] == ["idle"] and seen.space == view.space
    assert changed[0][1] == picks[0][1] and changed[0][2] == picks[0][2]
    d = document()
    d["people"][0]["strategy"] = "rules"
    _, changed, seen, estimates, _, _ = await play(d)
    assert estimates == values and seen.space == view.space
    assert [menu["r0"][k]["peer"] for k in changed[0][0]] == ["r2"]
    return fingerprint


if __name__ == "__main__":
    print(asyncio.run(verify()))
