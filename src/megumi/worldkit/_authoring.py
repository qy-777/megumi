"""Structural vocabulary for explicit-ID authoring fragments. Execution uses the regular compiler."""

from copy import deepcopy

from megumi.schemas.initial import INITIAL_BYTES, INITIAL_WORK

from ._channels import LAYERS, MAX_CELLS, MAX_ROWS, MAX_SHIFTS
from ._routes import MAX_ROUTES
from ._validation import BASE, BOUNDS, KINDS, OBJECTLESS, check

sections = ("people", "places", "actions", "meters", "stock", "relations", "routes", "environment")
# Required and optional keys. Display annotations are opaque to the simulation.
_FIELDS = {
    "world": (
        "people places actions rounds travel",
        "format title intro seat curtain resource unit slots detection completionLayout moveSpend cycle meters stock relations routes channels bindingMode environment reveal organization",
    ),
    "organization": ("bindings rules", ""),
    "bindings": ("id person writer active", ""),
    "bindingRules": ("action", "require forbid grant revoke"),
    "channels": ("source target", "detection disclosure shifts"),
    "shifts": ("from to", "out base in"),
    "routes": ("id source target cost", "duration travelers firstStep lastStep"),
    "places": ("id", "name image"),
    "people": (
        "id start energy goal chance",
        "key name team mode strict mission motives reception rules strategy horizon utility forecasts opening normal other endings estimates image art cues",
    ),
    "actions": (
        "id kind owners targets cost gain place public near follow",
        "name ownersTeam targetsTeam directed once price reward yes no say finish fees deadline every requires needs sellerNeeds sizes changes process hiddenBy hiddenEnv interrupt trace hold holdSteps spend checks condition anyCheck offer pledge agreement authorizations semantics",
    ),
    "reveal": ("", "activity messages"),
    "messages": ("from to action", ""),
    "environment": ("id chance", "name"),
    "history": ("kind action source within", "min max minAge scope"),
    "meters": ("id start", "name"),
    "stock": ("id type start target", "name"),
    "relations": ("id events", "name start"),
    "cycle": ("phases", "name refill"),
    "phases": ("active", "name replyOnly"),
    "motives": ("id weight", "name"),
    "events": ("action kind delta", "scope"),
    "rules": (
        "kind when action peer event source place priority weight value",
        "motive phase checks anyCheck stock rank history",
    ),
    "checks": ("kind ref value", "sender peer"),
    "agreement": ("cancelCost", ""),
    "authorizations": ("action peer", ""),
    "rank": ("relation order", "at_least below"),
    "utility": ("kind weight", "ref peer"),
    "forecasts": ("action kind changes", "peer meetAt attempts history"),
    "prediction": ("kind delta", "ref peer"),
    "needs": ("person action", ""),
    "changes": ("meter who on delta", ""),
    "process": ("duration meter minimum cancel failure cancelGain", ""),
    "offer": ("seller give get preferred amount price", "acceptPlace arbitration priorities"),
    "pledge": ("from to asset amount wait reply term priority claim", ""),
}
_ARRAYS = {
    "organization": {"bindings": "bindings", "rules": "bindingRules"},
    "world": {k: k for k in (*sections, "channels")},
    "reveal": {"messages": "messages"},
    "channels": {"shifts": "shifts"},
    "cycle": {"phases": "phases"},
    "people": {"motives": "motives", "rules": "rules", "utility": "utility", "forecasts": "forecasts"},
    "actions": {"authorizations": "authorizations", "checks": "checks", "needs": "needs", "sellerNeeds": "needs", "changes": "changes"},
    "rules": {"checks": "checks", "history": "history"},
    "relations": {"events": "events"},
    "forecasts": {"changes": "prediction", "history": "history"},
}
_OBJECTS = {
    "world": {"cycle": "cycle", "reveal": "reveal", "organization": "organization"},
    "rules": {"rank": "rank"},
    "actions": {"agreement": "agreement", "process": "process", "offer": "offer", "pledge": "pledge"},
}
_REFS = {
    "authorizations": {"action": "actions", "peer": "people"},
    "bindings": {"writer": "people", "person": "people"},
    "bindingRules": {"action": "actions"},
    "reveal": {"activity": "people"},
    "messages": {"from": "people", "to": "people", "action": "actions"},
    "history": {"action": "actions", "source": "people"},
    "channels": {"source": "people", "target": "people"},
    "shifts": {"from": "actions", "to": "actions"},
    "routes": {"source": "places", "target": "places", "travelers": "people"},
    "world": {"seat": "people"},
    "people": {"start": "places", "mission": "actions"},
    "actions": {
        "owners": "people",
        "targets": "people",
        "place": "places",
        "requires": "actions",
        "hiddenBy": "people",
        "hiddenEnv": "environment",
    },
    "needs": {"person": "people", "action": "actions"},
    "phases": {"active": "people"},
    "rules": {
        "action": "actions",
        "peer": "people",
        "source": "people",
        "event": "actions",
        "stock": "stock",
    },
    "events": {"action": "actions"},
    "rank": {"relation": "relations"},
    "changes": {"meter": "meters"},
    "offer": {
        "seller": "people",
        "preferred": "people",
        "give": "stock",
        "get": "stock",
        "acceptPlace": "places",
    },
    "pledge": {"from": "people", "to": "people", "asset": "stock"},
    "process": {"meter": "meters"},
    "forecasts": {"peer": "people", "meetAt": "places"},
    "utility": {"peer": "people"},
    "prediction": {"peer": "people"},
}
_WILD = {
    "channels.source",
    "channels.target",
    "people.mission",
    "actions.place",
    "actions.requires",
    "actions.hiddenBy",
    "rules.action",
    "rules.peer",
    "rules.source",
    "history.source",
    "rules.event",
    "rules.stock",
    "offer.preferred",
    "offer.get",
    "offer.acceptPlace",
    "process.meter",
    "forecasts.peer",
}
_REQUIRED = {
    "ask": ["reward", "price"],
    "deal": ["offer", "once", "price"],
    "pledge": ["pledge", "reward"],
}
_COUNTS = {
    **{k: list(v) for k, v in BOUNDS.items()},
    "stock": [0, 6],
    "meters": [0, 16],
    "environment": [0, 16],
    "relations": [0, 16],
    "routes": [1, MAX_ROUTES],
}
_DYNAMIC = {
    "here": "people",
    "at": "places",
    "meter": "meters",
    "done": "actions",
    "goods": "stock",
    "inbox": "actions",
    "agreement": "actions",
    "ack": "actions",
    "supply": "stock",
    "relation": "relations",
}
_FLAGS = {
    "interrupt",
    "replyOnly",
    "public",
    "near",
    "follow",
    "directed",
    "once",
    "trace",
    "anyCheck",
    "strict",
    "cancel",
    "claim",
    "refill",
}


def spec():
    return deepcopy(
        {
            "capabilities": {
                "channels": True,
                "bounded": True,
                "reveal": True,
                "environment": True,
                "ruleHistory": True,
                "replyOnly": True,
                "forced_idle": True,
                "branch_once": True,
                "audit_events": True,
                "views_for": True,
                "routeWindows": True,
                "plan_route": True,
                "exchangeLottery": True,
                "arbitration_for": True,
                "compactLocations": True,
                "factoredMenus": True,
                "evidence_for": True,
                "peerBinding": True,
                "routes": True,
                "diagnostics": True,
                "relations": True,
                "organization": True,
                "utility": True,
                "planning": True,
                "branchRotation": True,
            },
            "organization": {
                "slots": 1,
                "maxBindings": 64,
                "readers": ["person", "writer"],
                "bindingReferences": ["require", "forbid", "grant", "revoke"],
                "settlement": "immediate task, visible next step",
            },
            "planning": {
                "strategy": "plan",
                "horizon": [1, 12],
                "slots": 1,
                "maxTransitions": 4096,
                "forecastOptions": ["attempts", "meetAt", "history"],
                "scope": "private rolling forecast, rules override, uncertain actions terminal",
            },
            "replyOnly": {
                "clock": "one engine step, ordinary costs and deadlines",
                "keep": "responses, commitment management, finish, cancel, inbox and periodic actions, explicit interrupts and final timed starts",
                "stop": "forced_idle(view) requires active seat with exactly the singleton idle plan",
                "scope": "all seats active in response phase; no automatic submissions",
            },
            "ruleHistory": {
                "clock": "age in engine steps, minAge (default 1) through within inclusive",
                "count": "AND, min default 1 (0 for max=0); max inclusive; content only",
                "scope": "direct by default; seen includes public bystanders",
                "attempted": "when=attempted, event=task id, previous step only",
                "ack": "checks only: ref=immediate task id; value=minimum cumulative own successes",
                "maxPerRule": 12,
                "work": {"conditions": 131072, "candidateScans": 524288, "observationScans": 8388608},
            },
            "environment": {
                "chance": [0, 100],
                "binding": "hiddenEnv on immediate task only; result, never menu",
            },
            "reveal": {
                "activity": "actor IDs",
                "messages": "directed exact (from,to,action)",
                "authority": "display metadata; host authorization required",
            },
            "routeWindows": {
                "clock": "one-based inclusive engine departure steps",
                "fields": ["firstStep", "lastStep"],
                "overlap": "reject per traveler and direction",
                "arrival": "departure + duration; no recheck",
                "planner": "author only: plan_route requires networkx and explicit routes",
            },
            "exchangeLottery": {
                "arbitration": "lottery",
                "priorities": "r<buyer.id> -> integer 0..9999, descending",
                "default": "stable lottery for equal priorities on shared debit accounts",
                "stableIdentity": "people.key",
                "keyPattern": "^[a-zA-Z][a-zA-Z0-9_]{0,31}$",
                "seed": "initial",
                "clock": "one-based settlement step",
                "evidence": "arbitration_for + actual receipts",
            },
            "channels": {
                "maxRows": MAX_ROWS,
                "maxShiftsPerRow": MAX_SHIFTS,
                "maxMatrixCells": MAX_CELLS,
                "percent": [0, 100],
                "defaults": {
                    "detection": "world.detection or 100",
                    "disclosure": 100,
                    "out": 0,
                    "base": 0,
                    "in": 0,
                },
                "order": list(LAYERS),
                "wildcard": -1,
                "maxWildcards": 1,
                "overlap": "reject",
                "declaration": "single module",
                "uniqueBy": "from",
                "rates": "integer percent per layer on current symbol, one positive required",
                "effect": "observation only",
                "trace": "private directed task or private ask",
                "shiftKind": "task",
                "directed": True,
                "sizes": False,
                "same": ["owners", "targets", "public", "trace"],
                "receiverBypass": {"identity": ["in"], "faithful": list(LAYERS)},
            },
            "agreement": {
                "kind": "ask", "cancel": "dissolve", "scope": "private unordered pair per id",
                "ruleStates": ["unused", "active", "closed"], "maxAuthorizations": 12,
            },
            "semantics": {"kinds": ["task", "ask"], "maxKeys": 8, "maxValueChars": 64},
            "bindingMode": {
                "values": ["bounded"],
                "maxRegistryIncludingIdle": 768,
                "maxOwnershipIncludingIdle": 768,
                "maxPrefix": 8,
                "query": "query_bindings",
                "channels": "sparse identity plus ordered shifts",
                "fieldsPerShift": 4,
            },
            "extended": {
                "base": BASE,
                "kinds": list(KINDS),
                "maxPerSeatIncludingIdle": 64,
                "maxDeliveryEdges": 64,
                "compactAboveFields": 128,
                "maxInitialBytes": INITIAL_BYTES,
                "maxExtendedFieldSteps": INITIAL_WORK,
                "sparseWithChannelsOrExtendedAboveSeats": 8,
                "requiresSandboxCheck": True,
            },
            "append": list(sections),
            "counts": _COUNTS,
            "id": [0, 999999],
            "fields": {
                k: {"required": req.split(), "optional": opt.split()}
                for k, (req, opt) in _FIELDS.items()
            },
            "arrays": _ARRAYS,
            "objects": _OBJECTS,
            "references": _REFS,
            "minusOne": sorted(_WILD),
            "actionKinds": list(KINDS),
            "peerBinding": {
                "objectless": list(OBJECTLESS),
                "wildcard": -1,
                "requiresDirected": ["task"],
            },
            "requiredByAction": _REQUIRED,
            "refByKind": _DYNAMIC,
            "booleans": sorted(_FLAGS),
            "strategies": ["rules", "utility"],
            "requiredOneOf": {"people": ["mode", "strategy"]},
            "forecastAction": {"move": "places", "otherwise": "actions"},
            "condition": {"operators": ["all", "any", "not"], "leaf": "checks", "depth": 16},
            "indexBase": 0,
            "stockOwner": "r<people.id>",
            "supplyCost": "s<stock.id>",
        }
    )


def validate_structure(d):
    ids = {k: set() for k in sections}
    for k in sections:
        if k == "routes" and k not in d:
            continue
        rows = d.get(k, [])
        low, high = _COUNTS[k]
        check(type(rows) is list and len(rows) >= low, k, "missing or insufficient rows")
        check(len(rows) <= high, f"{k}.{high}", f"at most {high} rows")
        for i, row in enumerate(rows):
            path = f"{k}.{i}.id"
            check(
                type(row) is dict and type(row.get("id")) is int and 0 <= row["id"] <= 999999,
                path,
                "explicit integer id required (0..999999)",
            )
            check(row["id"] not in ids[k], path, "duplicate id")
            ids[k].add(row["id"])

    def ref(value, section, path, wild=False):
        check(
            type(value) is int and (value in ids[section] or wild and value == -1),
            path,
            f"unknown {section} id",
        )

    def condition(tree, path, depth=1):
        check(depth <= 16 and type(tree) is dict, path, "invalid condition")
        if "kind" in tree:
            visit(tree, "checks", path)
            return
        check(len(tree) == 1 and next(iter(tree)) in ("not", "all", "any"), path, "expected all/any/not")
        op, child = next(iter(tree.items()))
        if op == "not":
            condition(child, path + ".not", depth + 1)
        else:
            check(type(child) is list and child, path + "." + op, "expected nonempty array")
            for j, c in enumerate(child):
                condition(c, f"{path}.{op}.{j}", depth + 1)

    def visit(row, kind, path):
        check(type(row) is dict, path, "expected object")
        required, optional = _FIELDS[kind]
        fields = set(required.split() + optional.split())

        def loc(k):
            return f"{path}.{k}" if path else k

        for key in row:
            check(key in fields, loc(key), "unknown field")
            if key in _FLAGS:
                check(type(row[key]) is bool, loc(key), "expected boolean")
        needed = required.split()
        if kind == "actions":
            check(row.get("kind") in KINDS, loc("kind"), "unknown action kind")
            needed += _REQUIRED.get(row["kind"], [])
            for key, tag in (("offer", "deal"), ("pledge", "pledge")):
                check(key not in row or row["kind"] == tag, loc(key), "incompatible action kind")
            if "condition" in row:
                condition(row["condition"], loc("condition"))
        for key in needed:
            check(key in row, loc(key), "missing field")
        for key, section in _REFS.get(kind, {}).items():
            if key not in row:
                continue
            value = row[key]
            if key in ("owners", "targets", "active", "travelers", "activity"):
                check(type(value) is list, loc(key), "expected array")
                seen = set()
                for i, item in enumerate(value):
                    ref(item, section, loc(f"{key}.{i}"))
                    check(item not in seen, loc(f"{key}.{i}"), "duplicate reference")
                    seen.add(item)
            else:
                ref(value, section, loc(key), kind + "." + key in _WILD)
        if kind == "people":
            check("mode" in row or "strategy" in row, loc("mode"), "mode or strategy required")
        if kind == "rules" and (row["place"] != -1 or row["kind"] == "move"):
            ref(row["place"], "places", loc("place"))
        if kind == "forecasts":
            ref(row["action"], "places" if row["kind"] == "move" else "actions", loc("action"))
        if kind in ("checks", "utility", "prediction"):
            tag = row["kind"]
            check(type(tag) is str, loc("kind"), "expected kind")
            if tag in _DYNAMIC:
                ref(row.get("ref"), _DYNAMIC[tag], loc("ref"))
            if tag == "agreement":
                ref(row.get("peer"), "people", loc("peer"))
            if tag == "inbox":
                ref(row.get("sender"), "people", loc("sender"))
        if kind == "stock":
            for k in ("start", "target"):
                check(type(row[k]) is dict, loc(k), "expected stock mapping")
                for name in row[k]:
                    check(
                        name in {f"r{x}" for x in ids["people"]},
                        loc(k + "." + name),
                        "unknown stock owner",
                    )
        for key, sub in _ARRAYS.get(kind, {}).items():
            if key not in row:
                continue
            check(type(row[key]) is list, loc(key), "expected array")
            for i, item in enumerate(row[key]):
                visit(item, sub, loc(f"{key}.{i}"))
        for key, sub in _OBJECTS.get(kind, {}).items():
            if key in row:
                visit(row[key], sub, loc(key))

    visit(d, "world", "")
