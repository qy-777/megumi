"""The immutable MEGUMI kernel: a strict five-phase barrier per discrete step.

Design contract (enforced by construction and by guards.py):
  * ``step()`` contains NO scenario-name branches, NO hard-coded matrix and NO
    preference formula. Every generalization is read from ``Bindings``.
  * For t = 0..T-1 the legal action set comes from the injectable
    ``FeasibleActionsFn`` reading the unified ``StepContext``.
  * D_ij,t = 0 short-circuits: y_ij,t = ∅ ∉ Y (no channel entry).
    D_ij,t = 1 runs the three layers strictly out -> base -> in.
  * Resource settlement is produced by ``JointResolver`` as ``ResourceDelta``
    effects; ``[·]_+`` clamping is applied when the effect is executed.
  * History is append-only: H_{t+1} = H_t ⊕ step_record_t (never overwritten),
    and ``WorldState`` is copy-on-write so ``fork(at_step)`` fully isolates the
    delay queue and in-game interventions between branches.

PHASE BARRIER (strictly ordered, never interleaved)
  1. Trigger at period start: fire ``scheduled`` effects due at t, prune
     expired ``active_interventions``.
  2. Synchronous collection & guards: resolve ``active_actors`` and
     ``feasible``, collect every actor's action bundle, verify bundle budget
     and mutex contracts.
  3. Joint settlement: call ``JointResolver`` and EXECUTE the closed Effect set.
  4. Visibility & three-layer channel: dynamic ``VisibilityFn`` decides the
     receivers and optional second-order receipts; discovery then out->base->in.
  5. Immutable commit: append the frozen StepRecord and the new WorldState.
"""
from __future__ import annotations

from dataclasses import replace as _dc_replace
from typing import Dict, List, Mapping, Tuple

from .bindings import Bindings
from .defaults import UniformBundlePolicy
from .events import (bundle_cost, check_bundle, legal_bundles, normalize_events,
                     visibility)
from .errors import ContractViolation, locate
from .interventions import Intervention, apply_clamps
from .protocols import (ABSENT, ActionModel, ActiveActorsFn, AttachIntervention,
                        EFFECT_TYPES, EventRef, History, InfoSet, ResourceDelta,
                        ResourceVec, ScheduleEffect, ShockState, StatePatch,
                        StepContext, StepRecord, Terminate, WorldState)
from .rng import (STAGE_ACTION, STAGE_BASE, STAGE_BUNDLE, STAGE_DISCOVERY,
                  STAGE_IN, STAGE_OUT, CoordinateRNG, for_world)


def initial_budgets(b: Bindings, amount: float | None = None) -> Dict[int, ResourceVec]:
    """Starting resource vector for each actor.

    ``Bindings.meta['initial_budget']`` is the declarative Mod knob: a scalar
    fills every component, a vector is used verbatim. Default is 1 per
    component (the classic model, unchanged).
    """
    if amount is None and "actor_budgets" in b.meta:
        return {i: ResourceVec(tuple(v)) for i, v in b.meta["actor_budgets"].items()}
    raw = b.meta.get("initial_budget")
    if amount is None and isinstance(raw, (list, tuple)):
        vec = ResourceVec(tuple(float(x) for x in raw))
        return {i: vec for i in b.actors}
    if amount is None:
        amount = float(raw) if raw is not None else 1.0
    return {i: ResourceVec(tuple(float(amount) for _ in range(b.resource_dim)))
            for i in b.actors}


def legal_actions(b: Bindings, budgets: Mapping[int, ResourceVec], i: int) -> Dict[object, bool]:
    """A_i(b_it): an action is legal iff every cost component fits the budget."""
    mask: Dict[object, bool] = {}
    for a in b.actions:
        c = b.cost(a, (), i, 0)
        mask[a] = all(v >= 0 for v in c.values) and c <= budgets[i]
    if not any(mask.values()):
        # The free silent action must always remain legal (schema invariant).
        raise ValueError(f"empty feasible action set for actor {i}")
    return mask


def apply_interventions(b: Bindings, ops, H_t: History, t: int) -> Bindings:
    """Fold an ordered intervention list into one effective binding.

    This is the single funnel used by ``run`` and ``Timeline.advance`` so that
    scoping / metadata recording behaves identically on every path.
    """
    eff = b
    for op in ops or ():
        if isinstance(op, Intervention):
            eff = op.apply(eff, H_t, t)
        elif hasattr(op, "apply"):
            eff = op.apply(eff, H_t, t)
        else:
            eff = op(eff, H_t, t)
    return eff


def _execute_effect(effect, *, budgets, ws: WorldState, b: Bindings,
                    t: int) -> Tuple[Dict[int, ResourceVec], WorldState]:
    """Execute one of the five closed Effect primitives.

    This is the ONLY effect interpreter; it is called from phase 1 (due
    ``scheduled`` entries) and phase 3 (``JointResolver`` output). A nested
    ``ScheduleEffect`` is executed with a depth cap of 2 to keep the algebra
    finite while still allowing delayed chains.
    """
    def run(eff, bud, state, depth=0):
        if not isinstance(eff, EFFECT_TYPES):
            raise ContractViolation(
                "unknown_effect", f"JointResolver returned an unknown effect {type(eff).__name__}",
                where="effect", loc="kernel.step@phase3", effect=type(eff).__name__, t=t)
        if isinstance(eff, ResourceDelta):
            cur = bud.get(eff.actor_id, ResourceVec.zeros(b.resource_dim))
            out = dict(bud)
            # [b]_+ non-negative truncation is enforced at the resource level.
            # Use the same decimal account as the legal menu. A paid 0.1
            # from 0.3 must leave a genuinely spendable 0.2.
            from decimal import Decimal
            if len(cur)!=len(eff.delta):
                raise ContractViolation('resource_dimension','resource delta dimension mismatch')
            out[eff.actor_id] = ResourceVec(tuple(max(0.,float(Decimal(str(a))+Decimal(str(d))))
                                                    for a,d in zip(cur,eff.delta)))
            return out, state
        if isinstance(eff, StatePatch):
            return bud, state.patch(eff.updates)
        if isinstance(eff, ScheduleEffect):
            if depth >= 2:
                raise ContractViolation(
                    "effect_depth", "nested ScheduleEffect exceeds the depth cap",
                    where="effect", loc="kernel.step@phase3", t=t)
            return bud, state.with_scheduled(eff)
        if isinstance(eff, AttachIntervention):
            return bud, state.with_intervention(eff, eff.start_t, eff.end_t, eff.label)
        if isinstance(eff, Terminate):
            return bud, state.with_terminated(eff.reason)
        raise ContractViolation("unknown_effect", f"unhandled effect {type(eff).__name__}",
                                where="effect", loc="kernel.step@phase3", t=t)
    return run(effect, budgets, ws)


def _effective_bindings(b: Bindings, ws: WorldState, H_t: History, t: int) -> Bindings:
    """Apply live in-game do() operators (phase-4 channel stage)."""
    eff = b
    for item in ws.active_interventions:
        if item.start_t <= t <= item.end_t:
            op = item.intervention
            if isinstance(op, Intervention):
                eff = op.apply(eff, H_t, t)
            elif hasattr(op, "apply"):
                eff = op.apply(eff, H_t, t)
            elif callable(op):
                eff = op(eff, H_t, t)
    return eff


def prepare_step(b: Bindings, H_t: History, budgets: Mapping[int, ResourceVec],
         t: int, rng: CoordinateRNG, *, guard=None,
         world_state: WorldState | None = None) -> tuple:
    """Advance exactly one discrete time step through the five-phase barrier."""
    from .sandbox import check_deadline
    check_deadline()
    if not 0 <= t < b.rounds:
        raise ValueError(f"step index {t} outside [0, {b.rounds})")
    if guard is not None:
        guard.pre_step(b, H_t, budgets, t)
    budgets = apply_clamps(budgets, b)

    # ---- PHASE 1: period-start triggers ------------------------------------
    ws = (world_state or WorldState()).at_turn(t)
    due = ws.due_at(t)
    fired: List = []
    for item in due:
        fired.append(item)
        budgets, ws = _execute_effect(item.effect, budgets=budgets, ws=ws, b=b, t=t)
    ws = ws.after(t)

    # ---- PHASE 2: synchronous collection & guards --------------------------
    info_sets: Dict[int, InfoSet] = {}
    shocks: Dict[int, ShockState] = {}
    for i in b.actors:
        info_sets[i] = b.info(H_t, i, t)
        shocks[i] = b.shock(H_t, t, rng.stream(t, 1, actor_i=i))
    ctx = StepContext(t=t, world_state=ws, history=H_t, budgets=budgets,
                      shock=shocks, interventions=(), rng=rng, bindings=b,
                      info_sets=info_sets)
    active_actors = tuple(sorted(frozenset(b.active_actors(ctx))))
    return ctx, active_actors, fired


def action_menu(ctx, i):
    """One decision boundary for interactive, headless and deterministic replay."""
    b=ctx.bindings
    mask=b.feasible(ctx,i)
    allowed=b.meta.get("actor_spaces",{}).get(i,b.actions)
    mask={a:ok and a in allowed for a,ok in mask.items()}
    if i in b.meta.get('required_actors', ()):
        for a in b.meta['idle_ids']:
            mask[a] = False
        if not any(mask.values()):
            raise ValueError(f'no feasible required action for actor {i} at step {ctx.t}')
    model=b.meta.get("action_model")
    if isinstance(model,ActionModel) and model.simultaneous:
        return mask,legal_bundles(b,ctx.budgets[i],i,ctx.t,model,mask,ctx.history)
    return mask,None


def step(b: Bindings, H_t: History, budgets: Mapping[int, ResourceVec],
         t: int, rng: CoordinateRNG, *, guard=None,
         world_state: WorldState | None = None) -> StepRecord:
    """Advance exactly one discrete time step through the five-phase barrier."""
    ctx, active_actors, fired = prepare_step(b,H_t,budgets,t,rng,guard=guard,world_state=world_state)
    budgets, ws, info_sets, shocks = ctx.budgets, ctx.world_state, ctx.info_sets, ctx.shock
    model = b.meta.get("action_model")
    model = model if isinstance(model, ActionModel) else None
    simultaneous = bool(model and model.simultaneous)
    base_idx = 0 if simultaneous else -1

    submissions: Dict[int, Tuple] = {}
    for i in b.actors:
        if i not in active_actors:
            # Non-active actors may only submit the empty action this period.
            submissions[i] = ()
            continue
        mask, bundles = action_menu(ctx,i)
        if guard is not None:
            guard.pre_policy(b, mask, budgets[i], i, t)
            guard.check_info_consistency(b.policy, info_sets[i], mask, i, t)
        if simultaneous:
            policy_ctx = _dc_replace(ctx, legal_bundles=bundles)
            policy = model.bundle_policy or UniformBundlePolicy()
            dist = policy(info_sets[i], mask, policy_ctx)
            if guard is not None:
                guard.pre_bundle(b, dist, bundles, i, t, model, budget=budgets[i])
            chosen = rng.choice(list(dist), list(dist.values()), t,
                                STAGE_BUNDLE, actor_i=i)
            chosen = tuple(chosen) if isinstance(chosen, (tuple, list)) else (chosen,)
            if not chosen and i in b.meta.get('required_actors', ()):
                raise ValueError('required action missing')
            if not chosen:
                chosen = (next((a for a in b.actions
                                if all(v == 0 for v in b.cost(a, H_t, i, t).values)), None),)
                chosen = tuple(x for x in chosen if x is not None)
        else:
            dist = b.policy(info_sets[i], mask,
                            dict(t=t, actor=i, budget=budgets[i], info=info_sets[i]))
            if guard is not None:
                guard.pre_sample(b, dist, mask, i, t)
            chosen = (rng.choice(list(dist), list(dist.values()), t,
                                 STAGE_ACTION, actor_i=i),)
        default_targets = tuple(j for (a, j) in b.pairs if a == i)
        events = normalize_events(chosen, i, t=t, b=b, H_t=H_t,
                                  model=model or ActionModel(),
                                  default_targets=default_targets,
                                  event_idx_base=base_idx)
        if guard is not None:
            guard.check_bundle(b, events, budgets[i], i, t, model or ActionModel())
            guard.check_feasible(b, events, mask, ctx, i, t)
        else:
            check_bundle(b, events, budgets[i], i, t, model or ActionModel())
            if any(not mask.get(e.action_id,False) for e in events):
                raise ContractViolation('infeasible_action', f'actor {i} outside mask at {t}',actor=i,t=t)
        submissions[i] = events

    all_events = tuple(ev for i in b.actors for ev in submissions[i])
    actions: Dict[int, object] = {
        i: (submissions[i][0].action_id if submissions[i] else None) for i in b.actors}
    ctx = _dc_replace(ctx, events=all_events, actions=actions)

    # ---- PHASE 3: joint settlement (the ONLY effect source) ----------------
    effects = tuple(b.resolver(all_events, ctx))
    for eff in effects:
        budgets, ws = _execute_effect(eff, budgets=budgets, ws=ws, b=b, t=t)
    costs: Dict[int, ResourceVec] = {
        i: bundle_cost(submissions[i], len(budgets[i].values) or b.resource_dim)
        for i in b.actors}
    gains: Dict[int, ResourceVec] = {i: b.gain(H_t, actions, i, t) for i in b.actors}

    # ---- PHASE 4: visibility & three-layer channel -------------------------
    plan = b.visibility(all_events, ctx)
    if guard is not None:
        guard.check_visibility(b, all_events, b.actors, model or ActionModel(), t)
    eff_b = _effective_bindings(b, ws, H_t, t)
    by_idx = {i: {ev.event_idx: ev for ev in submissions[i]} for i in b.actors}
    pairs: List[Tuple[int, int]] = list(b.pairs)
    pairs += sorted(k for k in plan.receivers if k not in b.pairs)
    discoveries: Dict[Tuple[int, int], int] = {}
    observations: Dict[Tuple[int, int], object] = {}
    event_observations: Dict[Tuple[int, int, int], object] = {}
    receipt_candidates = []
    channel_trace = {}
    stage_of = {"out": STAGE_OUT, "base": STAGE_BASE, "in": STAGE_IN}
    seen = set()
    # A discovery vector is one joint draw per event, shared by its recipients.
    discovery_vectors = {}
    joint=b.meta.get("joint")
    candidates={}
    if joint:
        groups,rates=joint
        routed={}
    for (i, j) in pairs:
        if (i, j) in seen:
            continue
        seen.add((i, j))
        indices = plan.receivers.get((i, j), ())
        for e in indices:
            ev = by_idx[i][e]
            # event_idx is part of the CRN coordinate; -1 is the classic path.
            erng = rng.for_event(e)
            # Only the sender's entry varies across events of a single submission.
            event_actions = actions if actions[i] == ev.action_id else {**actions, i: ev.action_id}
            if (i,e) not in discovery_vectors:
                discovery_vectors[i,e] = eff_b.discovery(H_t, event_actions, shocks[i], i, erng)
            disc = discovery_vectors[i,e]
            raw = getattr(disc, "p", {}).get((i, j))
            if raw is None:
                ambient = (model.ambient_detection if model else 0.0)
                base = ambient if ev.scope in ("broadcast", "ambient") else 0.0
                u_draw = rng.uniform(t, STAGE_DISCOVERY, actor_i=i,
                                     target_j=j, event_idx=e)
                d = 1 if u_draw < base else 0
            else:
                d = int(round(float(raw)))
            if d == 0:
                event_observations[(i, j, e)] = ABSENT
                continue
            u = eff_b.value(H_t, event_actions, i, j, t)
            trace = [u]
            for layer in (("out","base") if joint else ("out","base","in")):
                dist = eff_b.channel(u, H_t, event_actions, shocks[i], i, j, layer, erng)
                if guard is not None:
                    guard.pre_channel(b, dist, i, j, layer, t)
                shared = layer=='out' and i in b.meta.get('shared_expression',())
                group=groups.get((i,j,layer)) if joint else None
                u = rng.choice(list(dist), list(dist.values()), t, stage_of[layer],
                               actor_i=i if group is None else -1,
                               target_j=-1 if shared or group is not None else j,
                               event_idx=e if group is None else group)
                trace.append(u)
            channel_trace[i, j, e] = tuple(trace)
            if not joint:
                event_observations[(i,j,e)]=u
            # Second-order receipt: the sender learns that j discovered it.
            if (i, j, e) in plan.receipts:
                receipt_candidates.append((i, j, e))
        if joint:
            routed[i,j]=indices
            continue
        got = [event_observations.get((i, j, e), ABSENT) for e in indices]
        observations[(i, j)] = next((x for x in got if x != ABSENT), ABSENT)
        discoveries[(i, j)] = 1 if any(x != ABSENT for x in got) else 0

    if joint:
        from .joint import decode

        def interpret(key,u):
            i,j,e=key
            action=by_idx[i][e].action_id
            event_actions=actions if actions[i]==action else {**actions,i:action}
            dist=eff_b.channel(u,H_t,event_actions,shocks[i],i,j,"in",rng.for_event(e))
            if guard is not None:
                guard.pre_channel(b,dist,i,j,"in",t)
            group=groups.get((i,j,"in"))
            coords=(i,j,e) if group is None else (-1,-1,group)
            return rng.choice(list(dist),list(dist.values()),t,STAGE_IN,*coords)

        candidates={key:interpret(key,trace[2]) for key,trace in channel_trace.items()}
        event_observations.update(decode(channel_trace,candidates,rates,rng,t))
        # Public order may depend on delivered symbols, never on hidden action IDs.
        event_observations=dict(sorted(event_observations.items(),
            key=lambda item:(item[0][:2],str(item[1]))))
        for (i,j),indices in routed.items():
            got=(event_observations[i,j,e] for e in indices)
            observations[i,j]=min((x for x in got if x!=ABSENT),default=ABSENT,key=str)
            discoveries[i,j]=int(observations[i,j]!=ABSENT)

    # A passed detection gate can still carry no emission. Preserve the
    # legacy trace and receipt order, but acknowledge only actual observations.
    receipts: Dict[int, List[Tuple[int, int, int]]] = {}
    for key in receipt_candidates:
        if event_observations[key] != ABSENT:
            receipts.setdefault(key[0], []).append(key)

    # ---- PHASE 5: immutable commit -----------------------------------------
    ws = ws.at_turn(t + 1)
    relays = tuple(EventRef(t, i, ev.event_idx)
                   for i in b.actors for ev in submissions[i]
                   if ev.relay_from is not None)
    record = StepRecord(
        t=t, actions=actions, discoveries=discoveries,
        observations=observations, budgets=dict(budgets),
        costs=dict(costs), gains=gains, shocks=dict(shocks),
        info_sets=dict(info_sets), events={i: submissions[i] for i in b.actors},
        event_observations=dict(event_observations), relays=relays, channel_trace=channel_trace, joint_candidates=candidates,
        world_state=ws, effects=effects,
        receipts={i: tuple(v) for i, v in receipts.items()},
        active_actors=active_actors, fired=tuple(fired),
    )
    H_next = H_t + (record,)
    next_info: Dict[int, InfoSet] = {}
    for i in b.actors:
        base = b.info(H_next, i, t + 1)
        got = record.receipts.get(i, ())
        obs = base.observations + (("receipt", got),) if got else base.observations
        next_info[i] = InfoSet(observations=obs, actor=i, t=t + 1)
    object.__setattr__(record, "next_info_sets", next_info)
    if guard is not None:
        guard.post_step(b, record, H_t, t)
    return record


def advance(b: Bindings, H_t: History, budgets: Mapping[int, ResourceVec],
            t: int, rng: CoordinateRNG, *, interventions=(), guard=None,
            world_state=None):
    """Append one step: returns (H_{t+1}, budgets_{t+1})."""
    rec = advance_record(b, H_t, budgets, t, rng,
                         interventions=interventions, guard=guard,
                         world_state=world_state)
    return H_t + (rec,), dict(rec.budgets)


def advance_record(b: Bindings, H_t: History, budgets: Mapping[int, ResourceVec],
                   t: int, rng: CoordinateRNG, *, interventions=(), guard=None,
                   step_fn=None, world_state=None) -> StepRecord:
    """One-step primitive shared by advance(), run() and Timeline.advance().

    ``step_fn`` is retained for callers that supply an alternative kernel; the
    canonical phase barrier is ``step`` itself.
    """
    eff = apply_interventions(b, interventions, H_t, t)
    fn = step_fn or step
    return fn(eff, H_t, budgets, t, rng, guard=guard, world_state=world_state)


def run(b: Bindings, *, seed: int = 20261215, episode_id: int = 0,
        budgets=None, interventions=(), guard=None, step_fn=None,
        world_state=None) -> History:
    """Run a full episode, returning the immutable history (no mutation)."""
    rng = for_world(b, seed, episode_id)
    H: History = ()
    bud = dict(budgets) if budgets is not None else initial_budgets(b)
    ws = world_state if world_state is not None else WorldState().patch(b.meta.get("initial_state", {}))
    for t in range(b.rounds):
        if ws.terminated:
            break
        rec = advance_record(b, H, bud, t, rng, interventions=interventions,
                             guard=guard, step_fn=step_fn, world_state=ws)
        H = H + (rec,)
        bud = dict(rec.budgets)
        ws = rec.world_state or WorldState(t + 1)
    return H


def replay(b: Bindings, seed: int, base: History, *, from_step: int,
           interventions=(), guard=None, episode_id: int = 0,
           step_fn=None) -> Tuple[History, History]:
    """Re-run ``base`` from ``from_step`` under interventions via native CRN.

    Returns ``(prefix, replayed_full)``. The shared prefix (``base[:from_step]``)
    is kept by reference; draws at unchanged coordinates are byte-identical.
    ``from_step`` is inclusive: the first changed step is ``from_step`` itself.
    """
    if not 0 <= from_step <= len(base):
        raise ValueError(f"from_step {from_step} outside [0, {len(base)}]")
    prefix = base[:from_step]
    bud = initial_budgets(b) if not prefix else dict(prefix[-1].budgets)
    ws = ((prefix[-1].world_state or WorldState()) if prefix else
          WorldState().patch(b.meta.get("initial_state", {})))
    rng = for_world(b, seed, episode_id)
    out = prefix
    for t in range(from_step, b.rounds):
        if ws.terminated:
            break
        rec = advance_record(b, out, bud, t, rng,
                             interventions=interventions, guard=guard,
                             step_fn=step_fn, world_state=ws)
        out = out + (rec,)
        bud = dict(rec.budgets)
        ws = rec.world_state or WorldState(t + 1)
    return prefix, out


def terminal_objective(b: Bindings, H_T: History, i: int):
    if b.objective is None:
        raise ValueError('terminal evaluation requires an objective')
    return b.objective(H_T, i)


def terminal_preference(b: Bindings, H_T: History, i: int) -> float:
    """s_i(H_T, i): decoupled from u_i -- the kernel never assumes monotonicity."""
    if b.preference is None:
        raise ValueError('scalar evaluation requires an explicit preference')
    return b.preference(H_T, i)


__all__ = ["initial_budgets", "legal_actions", "step", "advance", "advance_record",
           "apply_interventions", "run", "replay", "terminal_objective",
           "terminal_preference", "_execute_effect", "_effective_bindings"]
