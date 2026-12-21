"""One-slot WorldKit sessions with consent-dependent dispatch."""

from megumi import HumanSeat, history_fingerprint

from ._compile import compile_world
from ._forest import Forest
from ._policy import policies_for, streams_for
from ._validation import check


async def run_network(document, *, choose=None, role="r0", settle=None, transform=None):
    """Host only. choose(view, legal_ids) may return None to delegate to Local."""
    d = document["world"]
    check(d.get("slots", 1) == 1, "world.slots", "run_network requires one slot")
    world, names, menu, signals = compile_world(d)
    if transform:
        world = transform(world)
    forest = Forest(tuple(document["parent"]), document["capacity"])
    bindings = document["bindings"]
    gated = set(document["dispatch"])
    check(len(forest.parent) == len(names) and role in names, "role", "invalid seat mapping")
    peers = {k: a["peer"] for options in menu.values() for k, a in options.items()}
    for key in gated | bindings.keys():
        check(key in peers and peers[key] in names, "bindings", "expected directed action")
    policies = policies_for(d, names, menu, signals)
    steps = []

    class Controller:
        def __init__(self, i):
            self.i = i

        async def decide(self, info, legal, **context):
            i = self.i
            name = names[i]
            targets = [j for j in range(len(names)) if forest.permits(i, j)]
            options = ["idle"] + [
                k for k in menu[name] if (k,) in legal and
                (k not in gated or names.index(peers[k]) in targets)
            ]
            view = dict(turn=info["turn"], visible=dict(info["visible"]),
                        observations=list(info["observations"]), forest=forest.view(i),
                        dispatch=targets)
            views[name] = view
            key = await choose(view, list(options)) if choose and role == name else None
            if key is None:
                plan, meta = await policies[name].decide(info, [(k,) for k in options], **context)
            else:
                check(key in options, "action", "illegal network intent")
                plan, meta = HumanSeat().choose(info, legal, action=[key])
            check(len(plan) == 1 and plan[0] in options, "plan", "expected single legal action")
            plans[name] = plan[0]
            return plan, meta

    streams = streams_for(d, document["seed"])
    seats = {n: Controller(i) for i, n in enumerate(names)}
    session = world.session(streams["channel"], seats=seats, streams=streams)
    for t in range(d["rounds"]):
        views, plans = {}, {}
        async for _ in session.stream(auto=True, max_steps=1):
            pass
        history = session.line.history
        check(len(history) == t + 1, "session", "settlement failed")
        args = names, menu, history[-1], bindings
        forest = await settle(forest, *args) if settle else forest.settle(*args)[0]
        steps.append(dict(plans=plans, views=views, parent=list(forest.parent),
                          officers=sorted(forest.officers), fingerprint=history_fingerprint(history)))
    wire = world.export(session).to_dict()
    return dict(wire=wire, steps=steps)
