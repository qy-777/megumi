"""Query one seat's open parameter domains without enumerating legal plans."""

from megumi import PlanSpace


def bindings_for(d, names, menu, view, *, kind=None, action=None, prefix=()):
    """Yield matching legal extensions in physical order. No hidden state access."""
    if not view.active:
        return
    actor = names[view.info.actor]
    choices = menu[actor]
    if not isinstance(prefix, (list, tuple)) or len(prefix) > 512:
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
            ref = None
        else:
            ref = d["actions"][i].get("id", i)
        if action is None or action == ref:
            yield dict(row, id=key, action=ref)
