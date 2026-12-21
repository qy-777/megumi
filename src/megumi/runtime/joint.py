"""Authorized replay evidence. Never included in PlayerView or a wire extension."""

from megumi.kernel.joint import conflicts
from megumi.kernel.protocols import ABSENT, CONTACT


def audit(world, wire):
    names = tuple(world.rules.actors)
    opts = world.rules.runtime
    spec = opts.joint if opts else None
    groups = {}
    for row in spec.draws if spec else ():
        groups.setdefault((row.source, row.target), {})[row.layer] = row.group
    signals = {a.id for a in world.rules.action_pool() if a.signal is not None}
    pairs = {(edge.source, edge.target) for edge in world.rules.edges}
    rows = []
    for rec in world.replay(wire):
        actions = {(i, e.event_idx): e.action_id for i, events in rec.events.items() for e in events}
        candidates = rec.joint_candidates or {k: t[-1] for k, t in rec.channel_trace.items()}
        different = conflicts(rec.channel_trace, candidates)
        acknowledged = {key for keys in rec.receipts.values() for key in keys}
        for i, j, e in sorted(rec.event_observations):
            key = i, j, e
            a, b = names[i], names[j]
            action = actions[i, e]
            value = rec.event_observations[key]
            discovered = value != ABSENT
            attempted = discovered or (action in signals and (a, b) in pairs)
            status = ("contact" if value == CONTACT else "content") if discovered else (
                "absent" if attempted else "silent"
            )
            trace = rec.channel_trace.get(key) if discovered else None
            rows.append(
                dict(
                    step=rec.t,
                    source=a,
                    target=b,
                    event=e,
                    action=action,
                    evidence=spec.sources.get(action) if spec else None,
                    attempted=attempted,
                    discovered=discovered,
                    observed=discovered,
                    status=status,
                    content=value if status == "content" else None,
                    receipt=key in acknowledged,
                    trace=list(trace) if trace else None,
                    groups=dict(groups.get((a, b), {})),
                    candidate=candidates.get(key) if discovered else None,
                    conflict=discovered and j in different and candidates[key] not in (ABSENT, CONTACT),
                    relay_from=next(
                        (
                            dict(
                                turn=x.relay_from.t,
                                actor=x.relay_from.actor,
                                event=x.relay_from.event_idx,
                            )
                            for x in rec.events[i]
                            if x.event_idx == e and x.relay_from
                        ),
                        None,
                    ),
                )
            )
    return rows
