"""ActionEvent normalization, scope routing, bundle checks and relay tracing.

Pure helpers over the immutable ``ActionEvent`` model declared in
``protocols.py``. No kernel state, no scenario branching, no I/O.

Visibility routing happens BEFORE discovery and the three-layer channel:

    private   -> only ``targets`` may enter discovery / channel sampling
    group     -> only named group members
    broadcast -> all other actors (optionally narrowed by explicit targets)
    ambient   -> all other actors, with a public-trace bias

Everyone outside the resolved recipient set is forced to ``∅`` (ABSENT):
"未察觉行动", which is strictly different from ``⊥`` (known contact with
missing content). Recipients that do enter the cascade may still receive
differentiated symbols, contact-only records or misreads.
"""
from __future__ import annotations

from itertools import combinations
from typing import Any, Dict, Hashable, Iterable, Mapping, Sequence, Tuple

from .guards import ContractViolation, locate
from .protocols import (ABSENT, ActionEvent, ActionModel, EventRef, History,
                        ResourceVec, SCOPES, StepRecord)


def recipients(event: ActionEvent, actors: Sequence[int],
               model: ActionModel) -> Tuple[int, ...]:
    """Resolve the potential receiver set from ``scope`` and ``targets``."""
    others = [j for j in actors if j != event.actor]
    explicit = tuple(j for j in event.targets if j in others)
    if event.scope == "private":
        # Point-to-point: strictly the declared targets (never the sender).
        return explicit
    if event.scope == "group":
        # Union of every named group; explicit targets refine (never widen).
        members = set()
        names = str(event.payload_dict.get("group", ""))
        for name in names.split(","):
            members.update(model.group_members(name.strip()))
        pool = [j for j in others if j in members]
        return tuple(j for j in pool if not explicit or j in explicit)
    # broadcast / ambient: everyone else; explicit targets narrow the audience.
    return tuple(j for j in (explicit or others) if j != event.actor)


def visibility(events: Sequence[ActionEvent], actors: Sequence[int],
               model: ActionModel) -> Dict[Tuple[int, int], Tuple[int, ...]]:
    """Map ``(sender, receiver) -> visible event indices`` for this period."""
    out: Dict[Tuple[int, int], Tuple[int, ...]] = {}
    for ev in events:
        for j in recipients(ev, actors, model):
            key = (ev.actor, j)
            out[key] = out.get(key, ()) + (ev.event_idx,)
    return out


def bundle_cost(events: Iterable[ActionEvent], dim: int) -> ResourceVec:
    """``sum_e c(a_e)`` component-wise (the hard budget constraint)."""
    total = [0.0] * dim
    for ev in events:
        for k, v in enumerate(ev.cost.values):
            if k < dim:
                total[k] += float(v)
    return ResourceVec(tuple(total))


def mutex_violation(events: Sequence[ActionEvent], model: ActionModel):
    """Return the first mutually-exclusive pair found, or ``None``."""
    ids = [ev.action_id for ev in events]
    for group in model.mutex:
        hit = [a for a in group if a in ids]
        if len(hit) > 1:
            return (hit[0], hit[1], tuple(group))
    return None


def check_bundle(b, events: Sequence[ActionEvent], budget: ResourceVec,
                 actor: int, t: int, model: ActionModel, *, tol: float = 1e-9) -> None:
    """Hard constraints for one actor's action bundle; raises ContractViolation.

    Both diagnostics carry a ``loc`` of the form ``module.qualname@where:t[N]``
    so a Mod author can jump straight to the policy / cost hook and period.
    """
    where = f"bundle.actor[{actor}].t[{t}]"
    loc = locate(getattr(model, "bundle_policy", None) or b.policy,
                 f"bundle_policy[{actor}]", t)
    cost = bundle_cost(events, len(budget.values) or b.resource_dim)
    over = [k for k, (c, available) in enumerate(zip(cost.values, budget.values))
            if c > available + tol]
    if over:
        raise ContractViolation(
            "bundle_over_budget",
            f"{where}: bundle cost {tuple(cost.values)} exceeds budget "
            f"{tuple(budget.values)} at components {over}",
            where=where, loc=loc, actor=actor, t=t,
            cost=list(cost.values), budget=list(budget.values),
            components=over, actions=[str(ev.action_id) for ev in events])
    if len(events) > model.max_bundle:
        raise ContractViolation(
            "bundle_too_large",
            f"{where}: {len(events)} events exceed max_bundle={model.max_bundle}",
            where=where, loc=loc, actor=actor, t=t, size=len(events),
            limit=model.max_bundle)
    clash = mutex_violation(events, model)
    if clash:
        raise ContractViolation(
            "mutex_conflict",
            f"{where}: mutually exclusive actions {clash[0]!r} and {clash[1]!r} "
            f"in group {list(clash[2])}",
            where=where, loc=loc, actor=actor, t=t,
            actions=[str(clash[0]), str(clash[1])], mutex_group=list(clash[2]))


def legal_bundles(b, budget: ResourceVec, actor: int, t: int,
                  model: ActionModel, legal_mask: Mapping[Hashable, bool] | None = None
                  ) -> Tuple[Tuple[Hashable, ...], ...]:
    """All budget-feasible, mutex-consistent bundles (including the empty one).

    ``legal_mask`` is the dynamic feasible region A_i(W_t, H_t, b_it) produced
    by ``FeasibleActionsFn``; when supplied it is intersected with the static
    cost/budget mask so cooldowns and prerequisites can never be bypassed by
    a bundle policy. Ordering is deterministic (action order then bundle size).
    """
    mask = {a: (all(v >= 0 for v in b.cost(a, (), actor, t).values)
                and b.cost(a, (), actor, t) <= budget) for a in b.actions}
    if legal_mask is not None:
        mask = {a: (ok and bool(legal_mask.get(a, False))) for a, ok in mask.items()}
    legal = [a for a, ok in mask.items() if ok]
    from .sandbox import check_deadline
    out: list = [()]
    for size in range(1, min(model.max_bundle, len(legal)) + 1):
        for combo in combinations(legal, size):
            check_deadline()
            if any(len(set(g) & set(combo)) > 1 for g in model.mutex):
                continue
            cost = sum((b.cost(a, (), actor, t) for a in combo),
                       ResourceVec.zeros(len(budget.values) or b.resource_dim))
            if cost <= budget:
                out.append(combo)
    return tuple(out)


def normalize_events(value: Any, actor: int, *, t: int, b, H_t: History,
                     model: ActionModel, default_targets: Sequence[int] = (),
                     event_idx_base: int = 0) \
        -> Tuple[ActionEvent, ...]:
    """Turn any supported submission form into an immutable event tuple.

    Accepted: a single action id (legacy), a single ``ActionEvent`` / dict, or
    a list/tuple of them (an action bundle). A legacy single action becomes a
    length-1 event list with ``scope='private'`` and the actor's declared
    outgoing edges as ``targets`` -- i.e. exactly the classic directed edge
    semantics, with zero behavioural change.
    """
    raw = value if isinstance(value, (list, tuple)) else [value]
    out = []
    for idx, item in enumerate(raw):
        payload: Dict[str, Any] = {}
        scope = None
        targets: Sequence[int] = ()
        cost = None
        relay = None
        if isinstance(item, ActionEvent):
            action_id = item.action_id
            payload = item.payload_dict
            scope = item.scope
            targets = item.targets
            cost = item.cost
            relay = item.relay_from
        elif isinstance(item, Mapping):
            action_id = item.get("action_id", item.get("action", item.get("id")))
            payload = dict(item.get("payload") or {})
            scope = item.get("scope")
            targets = item.get("targets") or ()
            if item.get("cost") is not None:
                c = item["cost"]
                cost = c if isinstance(c, ResourceVec) else ResourceVec(tuple(c))
            relay = item.get("relay_from")
        else:
            action_id = item
        if action_id is None:
            raise ContractViolation("bad_action_event",
                                    f"event[{idx}] of actor {actor} has no action_id",
                                    where=f"event[{idx}]", actor=actor, t=t)
        options=b.meta.get('options')
        if options and action_id in options.channels:
            names=[n for n in options.channels[action_id] if actor in model.group_members(n)]
            if not names:
                raise ValueError('sender outside group')
            payload['group']=','.join(names)
        scope = scope or model.scope_of(action_id)
        if scope not in SCOPES:
            raise ContractViolation("bad_scope",
                                    f"unknown action scope {scope!r}; expected {list(SCOPES)}",
                                    where=f"event[{idx}].scope", actor=actor, t=t)
        if not targets:
            if scope == "private":
                targets = tuple(default_targets)
            elif scope in ("broadcast", "ambient"):
                targets = ()
        out.append(ActionEvent(
            actor=actor, action_id=action_id, payload=payload,
            cost=cost if cost is not None else b.cost(action_id, H_t, actor, t),
            scope=scope, targets=tuple(targets),
            relay_from=(EventRef(*relay) if isinstance(relay, (tuple, list)) else relay)
            if relay is not None and model.relay else None,
            event_idx=event_idx_base + idx, t=t,
        ))
    return tuple(out)


def relay_chain(H: History, ref: EventRef) -> Tuple[EventRef, ...]:
    """Follow ``relay_from`` links backwards through the immutable history.

    Returns the propagation chain oldest-first, terminated at the original
    event (or at the first broken/missing reference). This is what the replay
    page and custom hooks use to trace where a rumour started and mutated.
    """
    chain: list = [ref]
    seen = {ref}
    while True:
        cur = chain[-1]
        if not (0 <= cur.t < len(H)):
            break
        rec: StepRecord = H[cur.t]
        events = rec.events.get(cur.actor, ())
        if cur.event_idx >= len(events):
            break
        parent = events[cur.event_idx].relay_from
        if parent is None or parent in seen:
            break
        chain.append(parent)
        seen.add(parent)
    return tuple(reversed(chain))


def describe_events(H: History) -> list:
    """JSON-safe flat event log with resolved relay chains (for replay / UI)."""
    rows = []
    for rec in H:
        for actor, events in sorted(rec.events.items()):
            for ev in events:
                ref = EventRef(rec.t, actor, ev.event_idx)
                rows.append(dict(t=rec.t, actor=actor, event_idx=ev.event_idx,
                                 action=str(ev.action_id), scope=ev.scope,
                                 targets=list(ev.targets), payload=ev.payload_dict,
                                 cost=list(ev.cost.values),
                                 relay_from=ev.relay_from.as_tuple() if ev.relay_from else None,
                                 chain=[r.as_tuple() for r in relay_chain(H, ref)]))
    return rows


__all__ = ["recipients", "visibility", "bundle_cost", "mutex_violation",
           "check_bundle", "legal_bundles", "normalize_events", "relay_chain",
           "describe_events", "ABSENT"]
