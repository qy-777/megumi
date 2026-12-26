"""Controlled relay policies consume recipient projections, never full histories."""
from collections.abc import Mapping

from megumi.kernel.protocols import ABSENT, CONTACT
from .settlement import JournalPatch

AUTO = "@auto"


def validate(world, controls, claims):
    """Accept plain declarations or their frozen WorldKit representations."""
    if (type(claims) not in (list, tuple)
            or any(type(x) is not str or not x.strip() for x in claims)
            or len(set(claims)) != len(claims)):
        raise ValueError("invalid claim vocabulary")
    roles = tuple(world.rules.actors)
    allowed = world.bindings.meta.get("citation_actions", ())
    if type(controls) not in (list, tuple):
        raise ValueError("invalid controls")
    seen = set()
    for item in controls:
        if not isinstance(item, Mapping) or set(item) != {"step", "actor", "sender", "mapping"}:
            raise ValueError("invalid controlled slot")
        t, actor, sender, mapping = (item[k] for k in ("step", "actor", "sender", "mapping"))
        if (type(t) is not int or not 0 <= t < world.bindings.rounds
                or type(actor) is not str or actor not in roles
                or type(sender) is not str or sender not in roles or actor == sender
                or (t, actor) in seen):
            raise ValueError("invalid controlled slot")
        seen.add((t, actor))
        if (not isinstance(mapping, Mapping) or "*" not in mapping
                or any(type(k) is not str or not k or k in (CONTACT, ABSENT)
                       or type(v) is not str or (v != "idle" and (actor, v) not in allowed)
                       for k, v in mapping.items())):
            raise ValueError("invalid controlled mapping")


def choose(slot, sender_index, events):
    """Newest visible content wins. Break ties by recipient-local event ID."""
    visible = (e for e in events if e["sender"] == sender_index
               and 0 <= e["turn"] < slot["step"] and e["symbol"] not in (ABSENT, CONTACT))
    event = max(visible, key=lambda e: (e["turn"], e["id"]), default=None)
    mapping = slot["mapping"]
    if event is None:
        return dict(read_id=None, symbol=None, key=None, action="idle")
    key = str(event["symbol"])
    if key not in mapping:
        key = "*"
    return dict(read_id=event["id"], symbol=event["symbol"], key=key, action=mapping[key])


def journal(history):
    """Retain native ordering, including steps with no settlement rows."""
    return [dict(step=rec.t, entries=[entry for patch in rec.effects
                                     if isinstance(patch, JournalPatch)
                                     for entry in patch.entries]) for rec in history]
