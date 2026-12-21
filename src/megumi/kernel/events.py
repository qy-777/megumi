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

from decimal import Decimal
from typing import Any, Dict, Hashable, Iterable, Mapping, Sequence, Tuple

from .errors import ContractViolation, locate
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
    total = [Decimal(0)] * dim
    for ev in events:
        for k, v in enumerate(ev.cost.values):
            if k < dim:
                total[k] += Decimal(str(v))
    return ResourceVec(tuple(map(float,total)))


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
    idle_ids=b.meta.get('idle_ids',('idle',))
    from collections import Counter
    counts = Counter(e.action_id for e in events)
    limits = b.meta.get('action_limits', {})
    for a, limit in limits.items():
        if counts[a] > limit:
            raise ContractViolation('action_limit',where,actor=actor,t=t)
    for e in events:
        values=e.cost.values
        if len(values)!=len(budget.values) or any(not (0<=v<float('inf')) for v in values):
            raise ContractViolation('invalid_cost',where,actor=actor,t=t)
        if not any(values) and e.action_id not in limits and (len(events)!=1 or
                (e.action_id not in idle_ids and ('idle_ids' in b.meta or b.meta.get('action_model')))):
            raise ContractViolation('invalid_cost',where,actor=actor,t=t)
    cost = ResourceVec(tuple(sum(Decimal(str(e.cost.values[k])) for e in events)
                             for k in range(len(budget.values))))
    over = [k for k, (c, available) in enumerate(zip(cost.values,budget.values))
            if c>Decimal(str(available))]
    if over:
        raise ContractViolation(
            "bundle_over_budget",
            f"{where}: bundle cost {tuple(cost.values)} exceeds budget "
            f"{tuple(budget.values)} at components {over}",
            where=where, loc=loc, actor=actor, t=t,
            cost=list(map(float,cost.values)), budget=list(budget.values),
            components=over, actions=[str(ev.action_id) for ev in events])
    clash = mutex_violation(events, model)
    if clash:
        raise ContractViolation(
            "mutex_conflict",
            f"{where}: mutually exclusive actions {clash[0]!r} and {clash[1]!r} "
            f"in group {list(clash[2])}",
            where=where, loc=loc, actor=actor, t=t,
            actions=[str(clash[0]), str(clash[1])], mutex_group=list(clash[2]))


def legal_bundles(b, budget: ResourceVec, actor: int, t: int,
                  model: ActionModel, legal_mask: Mapping[Hashable, bool] | None = None, history=()
                  ) -> Tuple[Tuple[Hashable, ...], ...]:
    """All budget-feasible, mutex-consistent bundles (including the empty one).

    ``legal_mask`` is the dynamic feasible region A_i(W_t, H_t, b_it) produced
    by ``FeasibleActionsFn``; when supplied it is intersected with the static
    cost/budget mask so cooldowns and prerequisites can never be bypassed by
    a bundle policy. Ordering follows the declared action order.
    """
    candidates = b.actions if legal_mask is None else b.meta.get('menu_ids', {}).get(actor,b.actions)
    legal = []
    for a in candidates:
        if legal_mask is not None and not legal_mask.get(a,False):
            continue
        vec = b.cost(a, history, actor, t)
        if all(v>=0 for v in vec.values) and vec<=budget:
            legal.append(a)
    from .sandbox import check_deadline
    out: list = [] if actor in b.meta.get('required_actors', ()) else [()]
    idle_ids=b.meta.get('idle_ids',('idle',))
    # Each multiset has exactly one canonical order. Silence represents no work.
    axes = tuple(Decimal(str(x)) for x in budget.values)
    paid = []
    for a in legal:
        cost = tuple(Decimal(str(x)) for x in b.cost(a, history, actor, t).values)
        if len(cost)!=len(axes) or any(not x.is_finite() or x<0 for x in cost):
            raise ContractViolation('invalid_cost',str(a),actor=actor,t=t)
        if a in idle_ids and not any(cost):
            out.append((a,))
        elif (not any(cost) and a not in b.meta.get('action_limits', {})) or a in idle_ids:
            raise ContractViolation('invalid_cost',str(a),actor=actor,t=t)
        else:
            paid.append((a,cost))
    registry = b.meta.get('action_limits', {})
    limits = {a:registry[a] for a in legal if a in registry}
    if getattr(b.meta.get('options'), 'compact_plans', False):
        from .plans import PlanSpace
        groups=[tuple(x for x in g if x in legal) for g in model.mutex]
        return PlanSpace(axes,dict(paid),[a for a in legal if a in idle_ids],
                         [g for g in groups if len(g)>1], limits)
    # A saturated resource proves that no second event can fit. Use the
    # current post-intervention costs and budgets, never a cached world hint.
    if 72*len(paid)<=32*1024*1024 and any(
            all(c[k]*2>x for _,c in paid) for k,x in enumerate(axes)):
        check_deadline()
        return tuple(out + [(a,) for a,_ in paid])
    stack = [((),axes,0)]
    menu_bytes=0
    remaining_work = 500000 if b.meta.get('sandbox_menu') else None
    while stack:
        prefix,left,start = stack.pop()
        if remaining_work is not None:
            remaining_work -= len(paid)-start
            if remaining_work<0:
                from .sandbox import SandboxLimitError
                raise SandboxLimitError('sandbox_limit_exceeded',
                    'eager plan search exceeds workspace, use runtime.compact_plans',
                    field_path='runtime.compact_plans')
        for j in range(start,len(paid)):
            check_deadline()
            a,cost = paid[j]
            remaining = tuple(x-y for x,y in zip(left,cost))
            if min(remaining)<0 or any(a in g and any(x!=a and x in g for x in prefix)
                                       for g in model.mutex):
                continue
            if a in limits:
                if prefix.count(a) >= limits[a]:
                    continue
            elif remaining==left:
                raise ValueError('resource precision exhausted')
            combo=prefix+(a,)
            # Refuse an unmaterializable UI/policy menu, never silently prune actions.
            menu_bytes+=64+8*len(combo)
            if menu_bytes>32*1024*1024:
                raise ValueError('legal menu exceeds materialization memory; use coarser resource units')
            out.append(combo)
            stack.append((combo,remaining,j))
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
    occurrences = {}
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
            cost = item.cost if item.cost.values else None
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
        number=event_idx_base+idx
        if event_idx_base>=0 and b.meta.get('stable_ids'):
            from .rng import stable_id
            occurrence=occurrences.get(action_id,0)
            occurrences[action_id]=occurrence+1
            number=stable_id(f"{action_id}:{occurrence}") & ((1<<53)-1)
        out.append(ActionEvent(
            actor=actor, action_id=action_id, payload=payload,
            cost=cost if cost is not None and "idle_ids" not in b.meta else b.cost(action_id, H_t, actor, t),
            scope=scope, targets=tuple(targets),
            relay_from=(EventRef(*relay) if isinstance(relay, (tuple, list)) else relay)
            if relay is not None and model.relay else None,
            event_idx=number, t=t,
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
        event = next((e for e in events if e.event_idx == cur.event_idx), None)
        parent = event.relay_from if event else None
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
