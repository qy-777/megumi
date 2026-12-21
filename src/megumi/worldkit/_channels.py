"""Lower explicit message substitutions to native edge matrices before play."""

from ._validation import Problem, check

LAYERS = ("out", "base", "in")
MAX_CELLS = 32768
MAX_ROWS = 64
MAX_SHIFTS = 32


def profiles(d):
    people = {p["id"]: p for p in d["people"]}
    actions = {a.get("id", i): (i, a) for i, a in enumerate(d["actions"])}
    result = {}
    rows = d.get("channels", [])
    check(
        type(rows) is list and len(rows) <= MAX_ROWS,
        "channels",
        f"expected up to {MAX_ROWS} edges or selectors",
    )

    def fields(row, path, allowed):
        check(type(row) is dict, path, "expected object")
        for k in row:
            check(k in allowed, f"{path}.{k}", "unknown channel field")

    def rate(row, key, path, default=0):
        x = row.get(key, default)
        check(type(x) is int and 0 <= x <= 100, f"{path}.{key}", "expected integer percentage 0..100")
        return x

    for i, row in enumerate(rows):
        path = f"channels.{i}"
        fields(row, path, ("source", "target", "detection", "disclosure", "shifts"))
        for key in ("source", "target"):
            v = row.get(key)
            check(type(v) is int and (v == -1 or v in people), path + "." + key, "unknown person")
        a, b = row["source"], row["target"]
        check(a != b, path + ".target", "use distinct endpoints and at most one wildcard")
        pairs = [(x, y) for x in people for y in people if x != y and a in (-1, x) and b in (-1, y)]
        detection = rate(row, "detection", path, d.get("detection", 100))
        disclosure = rate(row, "disclosure", path, 100)
        shifts = row.get("shifts", [])
        check(
            type(shifts) is list and len(shifts) <= MAX_SHIFTS,
            path + ".shifts",
            "expected up to 32 shifts",
        )
        check(shifts or "detection" in row or "disclosure" in row, path, "empty channel override")
        rules = {}
        for j, shift in enumerate(shifts):
            loc = f"{path}.shifts.{j}"
            fields(shift, loc, ("from", "to", *LAYERS))
            endpoints = []
            for key in ("from", "to"):
                ref = shift.get(key)
                check(type(ref) is int and ref in actions, loc + "." + key, "unknown action")
                idx, t = actions[ref]
                check(
                    t["kind"] == "task" and t.get("directed") and "sizes" not in t,
                    loc + "." + key,
                    "only directed task messages without quantities may shift",
                )
                endpoints.append(
                    (
                        idx,
                        set(t["owners"] or people),
                        set(t["targets"] or people),
                        t["public"],
                        t.get("trace", False),
                    )
                )
            src, dst = endpoints
            check(
                src[0] != dst[0] and src[1:] == dst[1:],
                loc + ".to",
                "use distinct actions with identical owners, targets, public and trace",
            )
            check(src[0] not in rules, loc + ".from", "one destination per source action")
            rates = tuple(rate(shift, k, loc) for k in LAYERS)
            check(any(rates), loc, "at least one positive shift required")
            check(
                any(x in src[1] and (src[3] or y in src[2]) for x, y in pairs),
                loc + ".from",
                "no matching sender and audience",
            )
            rules[src[0]] = (dst[0], rates, src)
        for x, y in pairs:
            pair = f"r{x}", f"r{y}"
            check(pair not in result, path + ".target", "overlapping channel selectors")
            active = {}
            for key, (dst, rates, src) in rules.items():
                if x not in src[1] or not (src[3] or y in src[2]):
                    continue
                mode = people[y].get("reception", "standard")
                check(
                    mode != "faithful" and not (mode == "identity" and rates[2]),
                    path + ".shifts",
                    "receiver bypasses requested layer",
                )
                active[key] = (dst, rates)
            result[pair] = (path, detection, disclosure, active)
    return result


def configure(d, edges, signals):
    if not d.get("channels"):
        return
    index = {tag: i for i, tag in enumerate(signals)}
    size = max(2, len(signals))
    settings = profiles(d)
    cells = 0
    for edge in edges:
        pair = edge["source"], edge["target"]
        if pair not in settings:
            continue
        path, det, disc, rules = settings.pop(pair)
        edge.update(detection=det / 100, disclosure=disc / 100)
        if not rules:
            continue
        matrices = [None] * 3
        for (kind, idx, target, *_), k in index.items():
            if kind != "task" or idx not in rules:
                continue
            dst, rates = rules[idx]
            dest = index.get((kind, dst, target))
            check(dest is not None, path + ".shifts", "missing equivalent message for target")
            for layer, p in enumerate(rates):
                if not p:
                    continue
                if d.get("bindingMode"):
                    cells += 4
                    check(cells <= MAX_CELLS, path + ".shifts", "sparse shifts exceed 32768 cells")
                    edge.setdefault("shifts", []).append([layer, k, dest, p])
                    continue
                if matrices[layer] is None:
                    cells += size**2
                    check(
                        cells <= MAX_CELLS,
                        path + ".shifts",
                        "explicit channel matrices exceed 32768 cells",
                    )
                    matrices[layer] = [[int(i == j) for j in range(size)] for i in range(size)]
                row = matrices[layer][k]
                row[k], row[dest] = (100 - p) / 100, p / 100
        if not d.get("bindingMode"):
            edge["matrices"] = matrices
    present = {(e["source"], e["target"]) for e in edges}
    for i, row in enumerate(d["channels"]):
        if not any(
            row["source"] in (-1, int(x[1:])) and row["target"] in (-1, int(y[1:])) for x, y in present
        ):
            raise Problem(f"channels.{i}", "selector matches no edge in sparse world")


def evidence_for(d, names, signals, info):
    """Decode one seat's delivered symbols only. No inferred sends or hidden state."""
    info = info if isinstance(info, dict) else info.model_dump()
    out = []
    for turn, sender, value in info["observations"]:
        if not 0 <= turn < info["turn"] or sender == info["actor"]:
            continue
        row = {"turn": turn, "sender": names[sender]}
        if value == "⊥":
            out.append(dict(row, contact=True))
        elif type(value) is int:
            kind, i, target, *q = signals[value]
            out.append(
                dict(
                    row,
                    kind=kind,
                    action=d["actions"][i].get("id", i),
                    target=names[info["actor"]] if target == "receiver" else target,
                    **({"quantity": q[0]} if q else {}),
                )
            )
    return out
