"""Adapt directional author records to the same Space lowering as native blueprints."""

from megumi.schemas.structures import expand

MAX_ROUTES = 56
ROUTE_FIELDS = {"id", "source", "target", "cost", "travelers", "duration"}


def validate_routes(d, people, places, check):
    if "routes" not in d:
        return
    rows = d["routes"]
    check(
        type(rows) is list and 1 <= len(rows) <= MAX_ROUTES, "routes", "expected 1..56 directed routes"
    )
    ids = set()
    edges = set()
    for i, row in enumerate(rows):
        at = f"routes.{i}."
        check(type(row) is dict, at[:-1], "expected route")
        for key in row:
            check(key in ROUTE_FIELDS, at + key, "unknown route field")
        for key in ("id", "source", "target", "cost"):
            check(type(row.get(key)) is int, at + key, "expected integer")
        check(
            0 <= row["id"] < 1000000 and row["id"] not in ids, at + "id", "invalid or duplicate route id"
        )
        ids.add(row["id"])
        for key in ("source", "target"):
            check(row[key] in places, at + key, "unknown place")
        edge = row["source"], row["target"]
        check(edge[0] != edge[1] and edge not in edges, at + "target", "self or duplicate directed edge")
        edges.add(edge)
        check(0 <= row["cost"] <= 99, at + "cost", "expected 0..99")
        span = row.get("duration", 1)
        check(type(span) is int and 1 <= span <= 9999, at + "duration", "expected 1..9999 engine steps")
        if "travelers" in row:
            travelers = row["travelers"]
            check(type(travelers) is list and travelers, at + "travelers", "expected nonempty list")
            seen = set()
            for j, who in enumerate(travelers):
                check(
                    type(who) is int and who in people and who not in seen,
                    at + f"travelers.{j}",
                    "unknown or duplicate traveler",
                )
                seen.add(who)


def lower_space(raw, d, menu, locations):
    def place(k):
        return f"p{k}"

    routes = {f"path{row['id']}": row for row in d["routes"]}
    paths = []
    for key, row in routes.items():
        cost = {"slot": 1, "energy": row["cost"], **d.get("moveSpend", {})}
        path = {
            "id": key,
            "source": place(row["source"]),
            "target": place(row["target"]),
            "duration": row.get("duration", 1),
            "cost": {k: v for k, v in cost.items() if v},
        }
        if "travelers" in row:
            path["travelers"] = [f"r{i}" for i in row["travelers"]]
        paths.append(path)
    space = {
        "places": [place(k) for k in locations],
        "initial": {f"r{p['id']}": place(p["start"]) for p in d["people"]},
        "paths": paths,
    }
    raw["runtime"]["social"].pop("positions")
    raw["blueprint"] = {"space": space}
    doc = expand(raw)
    rt = doc["runtime"]
    # Preserve existing v2 predicates by deriving aliases on the exact native
    # position patch. Never synthesize an arrival, deadline, cost or legal gate.
    positions = {v: k for k, v in rt["social"]["positions"].items()}
    for rule in rt["effects"]:
        patch = rule.get("set_state", {})
        for field in positions.keys() & patch.keys():
            who = positions[field]
            index = patch[field]
            location = locations[index] if index < len(locations) else -1
            patch["loc" + who] = location
            patch.update({f"at{who}_{k}": int(k == location) for k in locations})
    for aid in rt["systems"]["families"]["travel"]:
        who, key = aid.split("_", 1)
        route = routes[key]
        menu[who][aid] = {
            "kind": "move",
            "index": route["target"],
            "peer": None,
            "cost": route["cost"],
            "route": route["id"],
            "source": route["source"],
            "duration": route.get("duration", 1),
        }
    return doc
