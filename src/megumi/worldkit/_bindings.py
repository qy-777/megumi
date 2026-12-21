"""Query one seat's open parameter domains without enumerating legal plans."""

from megumi import PlanSpace


def bindings_for(d, names, menu, view, *, kind=None, action=None, prefix=()):
    """Yield matching legal extensions in physical order. No hidden state access."""
    if not view.active:
        return
    actor = names[view.info.actor]
    choices = menu[actor]
    if not isinstance(prefix, (list, tuple)) or len(prefix) > 8:
        raise ValueError("invalid plan prefix")
    if any(type(k) is not str or k not in choices for k in prefix):
        raise ValueError("invalid plan prefix")
    if action is not None and type(action) is not int:
        raise ValueError("expected an integer action ID")
    if view.space is not None:
        space = PlanSpace.restore(view.space)
        allowed = set(space.extend(prefix))
    else:
        allowed = {p[len(prefix)] for p in view.plans if len(p)>len(prefix)
                   and tuple(p[:len(prefix)])==tuple(prefix)}
    for key in view.legal:
        if key not in allowed or key not in choices:
            continue
        row = choices[key]
        if kind is not None and kind != row["kind"]:
            continue
        i = row["index"]
        if row["kind"] == "move":
            ref = i
        else:
            ref = d["actions"][i].get("id", i)
        if action is None or action == ref:
            yield dict(row, id=key, action=ref)


def index_bindings(world, d, menu):
    """Store references to existing physical IDs only. Never enumerate bundles."""
    from dataclasses import replace
    index = {}
    for seat, choices in menu.items():
        for key, row in choices.items():
            kind, i = row["kind"], row["index"]
            ref = i if kind=="move" else d["actions"][i].get("id", i)
            family = index.setdefault((seat, kind, ref), {})
            family.setdefault(row.get("peer"), {}).setdefault(row.get("quantity"), []).append(key)
    return replace(world, bindings=world.bindings.replace_meta(binding_index=index))


def query_bindings(world, session, role, *, kind, action, peer=None, quantity=None, prefix=()):
    """Trusted host. Return only legal extensions in a single requested family."""
    world._check(session)
    meta = world.bindings.meta
    if "binding_index" not in meta:
        raise ValueError("query requires bindingMode=bounded")
    if (type(role) is not str or role not in world.rules.actors
            or type(kind) is not str or len(kind)>32 or type(action) is not int
            or (peer is not None and (type(peer) is not str or peer not in world.rules.actors))
            or (quantity is not None and type(quantity) is not int)
            or type(prefix) not in (list,tuple) or len(prefix)>8):
        raise ValueError("invalid binding selector")
    actor = tuple(world.rules.actors).index(role)
    domain = meta["domains"][actor]
    if any(type(k) is not str or k not in domain.order for k in prefix):
        raise ValueError("invalid plan prefix")
    family = meta["binding_index"].get((role, kind, action), {})
    peers = family.values() if peer is None else (family.get(peer, {}),)
    keys = []
    for sizes in peers:
        for ids in sizes.values() if quantity is None else (sizes.get(quantity, ()),):
            keys.extend(ids)
    if not keys:
        return ()
    return world._restricted_menu(session, actor, sorted(keys, key=domain.order.__getitem__), prefix)
