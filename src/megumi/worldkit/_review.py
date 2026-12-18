"""Host-only replay tools. Authorization is the embedding application's responsibility."""

from megumi import HumanSeat

from ._channels import evidence_for
from ._compile import compile_world
from ._policy import policies_for
from ._validation import check


def audit_events(d, wire, *, authorized=False):
    """Full private audit; never merge this into a player view or public export."""
    if authorized is not True:
        raise PermissionError("requires full event audit authorization")
    w, names, menu, signals = compile_world(d)
    emitted = {a.id for a in w.rules.action_pool() if a.signal is not None}
    rows = []
    for rec in w.replay(wire):
        delivered = {}
        for (i, j, e), value in rec.event_observations.items():
            received = None
            if type(value) is int:
                received = evidence_for(
                    d,
                    names,
                    signals,
                    {"actor": j, "turn": rec.t + 1, "observations": [(rec.t, i, value)]},
                )[0]
            status = "content" if received is not None else "contact" if value == "⊥" else "absent"
            delivered.setdefault((i, e), []).append(
                {
                    "receiver": names[j],
                    "status": status,
                    "received": received,
                    "stages": list(rec.channel_trace.get((i, j, e), ())),
                }
            )
        for i, events in rec.events.items():
            for ev in events:
                key = ev.action_id
                e = ev.event_idx
                a = menu[names[i]].get(key, {"kind": "idle"})
                row = {
                    "step": rec.t + 1,
                    "sender": names[i],
                    "event": e,
                    "id": key,
                    "kind": a["kind"],
                    "target": a.get("peer"),
                    "action": None,
                    "deliveries": delivered.get((i, e), []) if key in emitted else [],
                }
                if a["kind"] == "move":
                    row["place"] = a["index"]
                elif a["kind"] != "idle":
                    idx = a["index"]
                    row["action"] = d["actions"][idx].get("id", idx)
                for attr in ("quantity", "route"):
                    if attr in a:
                        row[attr] = a[attr]
                rows.append(row)
    return rows


def _start(d, wire, role, t):
    w, names, menu, signals = compile_world(d)
    check(role in names, "role", "unknown seat")
    check(type(wire) is dict and not wire.get("transfers"), "wire", "expected ordinary WorldKit export")
    session = w.resume(wire, t, seats={n: HumanSeat() for n in names})
    plans = {}
    for turn, i, plan in wire["actions"]:
        plans.setdefault(turn, {})[i] = list(plan)
    return w, names, menu, signals, session, plans


async def _submit(session, plans):
    async for _ in session.stream(actions=plans, max_steps=1):
        pass
    check(session.state not in ("WAITING_HUMAN", "ABORTED"), "actions", "incomplete or illegal plan")


async def views_for(d, wire, role):
    """Authorized seat snapshots before each decision and after final settlement."""
    w, _, _, _, s, plans = _start(d, wire, role, 0)
    views = [w.observe(s, role)]
    for t in range(d["rounds"]):
        await _submit(s, plans.get(t, {}))
        views.append(w.observe(s, role))
    check(
        w.export(s).to_dict()["fingerprint"] == wire["fingerprint"],
        "wire",
        "projection replay divergence",
    )
    return views


async def branch_once(d, wire, step, role, actions):
    """Replace one simultaneous intent. Never give policies access to future plans."""
    check(type(step) is int and 1 <= step <= d["rounds"], "step", "expected one-based step")
    check(
        type(actions) is list and actions and all(type(a) is str for a in actions),
        "actions",
        "expected nonempty action list",
    )
    w, names, menu, signals, s, plans = _start(d, wire, role, step - 1)
    check(w.observe(s, role).active, "role", "inactive seat")
    await _submit(s, {**plans.get(step - 1, {}), names.index(role): list(actions)})
    if step < d["rounds"]:
        s = w.restore(
            s.checkpoint(w.id, w.config_hash).model_dump(), seats=policies_for(d, names, menu, signals)
        )
        async for _ in s.stream(auto=True):
            pass
    result = w.export(s).to_dict()
    w.replay(result)
    return result
