"""Static duty expansion into one ordinary SDK world. No policy or settlement logic."""

import hashlib
import json
from graphlib import TopologicalSorter, CycleError

from megumi import World
from megumi.schemas import Action, Actor, Edge
from megumi.schemas.organization import Structure


def require(ok, path, message):
    if not ok:
        raise ValueError(f"{path}: {message}")


def unique(items, path):
    require(len(set(items)) == len(items), path, "duplicate reference")


def _tree(edges, path):
    parents = {}
    for src, dst in edges:
        require(dst not in parents, path, f"multiple parents for {dst}")
        parents[dst] = src
    try:
        tuple(TopologicalSorter({k: [v] for k, v in parents.items()}).static_order())
    except CycleError as exc:
        raise ValueError(f"{path}: cycle") from exc
    require(len(set(parents.values()) - parents.keys()) == 1, path, "expected one root among endpoints")


def compile_structure(base, structure):
    """Return (World, plain SDK configuration, private provenance index).

    The base supplies seats, physical edges, action definitions and ordinary rules.
    Only this adapter assigns action lists, named networks and routes.
    """
    require(type(base) is dict and type(structure) is dict, "input", "expected two JSON objects")

    def keys(value):
        if type(value) is dict:
            require(all(type(k) is str for k in value), "input", "JSON keys must be strings")
            for child in value.values():
                keys(child)
        elif type(value) is list:
            for child in value:
                keys(child)
        else:
            require(
                type(value) in (str, int, float, bool, type(None)), "input", "expected plain JSON values"
            )

    data = json.dumps([base, structure], allow_nan=False, ensure_ascii=False).encode()
    require(len(data) <= 256 * 1024, "input", "expected at most 256 KiB")
    keys([base, structure])
    cfg, spec = json.loads(data)
    doc = Structure.model_validate(spec, strict=True)
    for key, typ in (("actors", dict), ("actions", list), ("edges", list)):
        require(type(cfg.get(key)) is typ, key, "missing or invalid collection")
    require("blueprint" not in cfg, "blueprint", "expand before assigning duties")
    rt = cfg.setdefault("runtime", {})
    require(type(rt) is dict, "runtime", "expected object")
    systems = rt.setdefault("systems", {})
    require(
        type(systems) is dict and not {"networks", "routes"} & systems.keys(),
        "runtime.systems",
        "structure owns networks and routes",
    )
    actors = cfg["actors"] = {key: cfg["actors"][key] for key in sorted(cfg["actors"])}
    grants = {name: {} for name in actors}
    identities = {}
    for name, row in actors.items():
        actor = Actor.model_validate(row)
        require("actions" not in row, f"actors.{name}.actions", "use grants only")
        identities[name] = actor.stable_actor_id or name
    unique(list(identities.values()), "actors.stable_actor_id")
    pool = {}
    for i, row in enumerate(cfg["actions"]):
        a = Action.model_validate(row)
        require(a.id not in pool, f"actions.{i}.id", f"duplicate {a.id}")
        pool[a.id] = a
    require(len(pool) * len(actors) <= 32768, "actions", "seat/action workspace exceeded")
    pairs = {}
    for i, row in enumerate(cfg["edges"]):
        edge = Edge.model_validate(row)
        pair = edge.source, edge.target
        require(pair not in pairs, f"edges.{i}", f"duplicate {pair}")
        pairs[pair] = i
    for duty, members in doc.bindings.items():
        path = f"bindings.{duty}"
        require(members, path, "empty duty")
        unique(members, path)
        for who in members:
            require(who in actors, path, f"unknown seat {who}")
    work = 0
    for duty, actions in sorted(doc.grants.items()):
        path = f"grants.{duty}"
        require(duty in doc.bindings, path, "unknown duty")
        unique(actions, path)
        for action in actions:
            require(action in pool, path, f"unknown action {action}")
            work += len(doc.bindings[duty])
            require(work <= 32768, path, "expansion budget exceeded")
            for who in doc.bindings[duty]:
                grants[who].setdefault(action, []).append(duty)
    for name, row in actors.items():
        row["actions"] = [a for a in pool if a in grants[name]]
        require(row["actions"], f"actors.{name}", "no granted actions")
    for name, a in pool.items():
        require(any(name in g for g in grants.values()), f"actions.{name}", "unassigned action")
        require(
            (a.signal is not None) == (name in doc.routes),
            f"routes.{name}",
            "route each signal and only signals",
        )
    unique(doc.trees, "trees")
    require(set(doc.trees) <= doc.networks.keys(), "trees", "unknown layer")
    networks = systems["networks"] = {}
    provenance = {}
    for layer, arcs in sorted(doc.networks.items()):
        path = f"networks.{layer}"
        require(arcs, path, "empty layer")
        by_pair = {}
        origins = {}
        for i, arc in enumerate(arcs):
            loc = f"{path}.{i}"
            for role in (arc.source, arc.target):
                require(role in doc.bindings, loc, f"unknown duty {role}")
            if arc.field:
                require(
                    isinstance(rt.get("initial_state"), dict) and arc.field in rt["initial_state"],
                    loc + ".field",
                    f"unknown state {arc.field}",
                )
            left, right = doc.bindings[arc.source], doc.bindings[arc.target]
            work += len(left) * len(right)
            require(work <= 32768, loc, "expansion budget exceeded")
            for x in left:
                for y in right:
                    if x == y:
                        continue
                    pair = x, y
                    row = arc.model_dump(exclude_defaults=True) | dict(source=x, target=y)
                    require(pair not in by_pair or by_pair[pair] == row, loc, f"conflicting arc {pair}")
                    by_pair[pair] = row
                    origins.setdefault(pair, []).append(i)
        if layer in doc.trees:
            _tree(by_pair, path)
        networks[layer] = [by_pair[pair] for pair in sorted(by_pair)]
        provenance[layer] = [
            dict(source=x, target=y, rows=origins[x, y], edge=pairs.get((x, y)))
            for x, y in sorted(by_pair)
        ]
    require(
        sum(len(networks.get(r.network, ())) for r in doc.routes.values()) <= 32768,
        "routes",
        "route workspace exceeded",
    )
    for key, route in doc.routes.items():
        path = f"routes.{key}"
        require(key in pool and route.network in networks, path, "unknown action or missing network")
        for row in networks[route.network]:
            x, y = row["source"], row["target"]
            if key in grants[x]:
                require((x, y) in pairs, path, f"missing physical edge {x}->{y}")
    systems["routes"] = doc.model_dump(exclude_unset=True).get("routes", {})
    world = World._from_generated(cfg)
    index = dict(
        format="megumi-structure/1",
        identities=identities,
        bindings={k: sorted(v) for k, v in doc.bindings.items()},
        grants=grants,
        declarations=doc.model_dump(exclude_defaults=True).get("networks", {}),
        networks=networks,
        origins=provenance,
        routes=systems["routes"],
        trees=sorted(doc.trees),
        config_hash=world.config_hash,
    )
    index["sha256"] = hashlib.sha256(
        json.dumps(index, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return world, cfg, json.loads(json.dumps(index))
