"""Shared route timing and optional offline NetworkX reachability witness."""

from itertools import pairwise

from ._response import last_departure
from ._validation import check


def plan_route(d, names, menu, view, target, *, first_step=None, last_step=None):
    """Earliest arrival for movement plus waiting only; no session or hidden state."""
    try:
        import networkx as nx
    except ImportError:
        check(
            False,
            "routes",
            "plan_route is an author-only tool. Install the SDK author extra with NetworkX",
        )

    info = view.info
    who = names[info.actor]
    person = d["people"][info.actor]
    check(who == f"r{person['id']}", "people", "use matching document, menu and view")
    check("routes" in d, "routes", "explicit routes required")
    check(not d.get("moveSpend"), "moveSpend", "planning does not support extra movement resources")
    check(
        type(target) is int and target in {p["id"] for p in d["places"]}, "places", "unknown destination"
    )
    start = info.turn + 1
    end = d["rounds"] + 1 if last_step is None else last_step
    check(type(end) is int and start <= end <= d["rounds"] + 1, "last_step", "invalid arrival deadline")
    earliest = start if first_step is None else first_step
    check(
        type(earliest) is int and 1 <= earliest <= end,
        "first_step",
        "expected first acceptable presence step",
    )
    where = info.visible["loc" + who]
    check(where != -1, "routes", "already in transit, replan on arrival")
    energy = info.budget[info.resource_names.index("energy")]
    cycle = d.get("cycle", {})
    phases = cycle.get("phases", [])
    moves = sorted(
        ((k, row) for k, row in menu[who].items() if "route" in row), key=lambda x: x[1]["route"]
    )
    check(
        (end - start + 1) * len(d["places"]) * (person["energy"] + 1) * (1 + len(moves)) <= 500000,
        "last_step",
        "planning workspace exceeded, shorten horizon",
    )
    graph = nx.DiGraph()
    origin = (start, where, energy)
    sink = "goal"
    graph.add_nodes_from((origin, sink))
    frontier = {start: {origin}}
    for step in range(start, end + 1):
        for node in sorted(frontier.pop(step, ())):
            _, place, fuel = node
            if place == target and step >= earliest:
                graph.add_edge(node, sink, weight=0)
                continue
            if step == end:
                continue

            def add(arrival, position, remaining, route, step=step, node=node):
                remaining = refill(cycle, person["energy"], step, arrival, remaining)
                dest = (arrival, position, remaining)
                graph.add_edge(
                    node,
                    dest,
                    weight=(arrival - step) * (end - start + 2) + int(route is not None),
                    route=route,
                )
                frontier.setdefault(arrival, set()).add(dest)

            add(step + 1, place, fuel, None)
            if place == target:
                continue
            if phases and person["id"] not in phases[(step - 1) % len(phases)]["active"]:
                continue
            for aid, row in moves:
                if row["cost"] > fuel or step == start and aid not in view.legal:
                    continue
                phase = phases[(step - 1) % len(phases)] if phases else {}
                arrival = departure(row, place, step, phase, d["rounds"])
                if arrival and arrival <= end:
                    add(arrival, row["index"], fuel - row["cost"], row["route"])
    try:
        path = nx.shortest_path(graph, origin, sink, weight="weight")[:-1]
    except nx.NetworkXNoPath:
        return None
    return {
        "arrival": next(step for step, place, _ in path if place == target),
        "present": path[-1][0],
        "moves": [
            {"step": a[0], "route": graph[a][b]["route"]}
            for a, b in pairwise(path)
            if graph[a][b]["route"] is not None
        ],
    }


def refill(cycle, capacity, step, arrival, remaining):
    width = len(cycle.get("phases", ()))
    if width and cycle.get("refill") and (arrival - 1) // width > (step - 1) // width:
        return capacity
    return remaining


def departure(row, place, step, phase, rounds):
    if row["index"] == place or row.get("source", place) != place or place == -1:
        return None
    if phase.get("replyOnly") and last_departure(row, rounds) != step:
        return None
    if not row.get("firstStep", 1) <= step <= row.get("lastStep", rounds):
        return None
    duration = row.get("duration", 1)
    if duration == 1 or step + duration <= rounds:
        return step + duration
    return None
