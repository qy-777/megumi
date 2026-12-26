"""Single-pass institutional settlement in the existing Runtime account journal."""
from collections import Counter, defaultdict

from megumi.schemas.institutions import Authorized, Delegation, Person, matching


def _holder(state, org, post):
    value = int(state[f"post_{org}_{post}"])
    return f"r{value - 1}" if value else None


def _signatures(before, key, rule, signers):
    options = []
    for i, slot in enumerate(rule.requires):
        if isinstance(slot, Person):
            options.append(signers & {slot.person})
        else:
            holder = _holder(before, slot.org, slot.post)
            choices = signers & {holder}
            if holder and slot.delegable:
                choices.update(who for who in signers
                               if before.get(f"grant_{key}_{i}_{who}"))
            options.append(choices)
    return matching(options)


def _govern(model, rule, signers, before, updates):
    """One successful change per organization. No same-step entitlement chaining."""
    org = model.organizations[rule.org]
    op = rule.op
    if isinstance(rule, Delegation):
        holder = _holder(before, rule.org, rule.post)
        if holder not in signers:
            return "unauthorized"
        if holder == rule.target or not before[f"mem_{rule.org}_{rule.target}"]:
            return "ineligible"
        keys = [field for target, field in model.grants() if target is rule]
        if not keys or before[keys[0]] == (op == "delegate"):
            return "ineligible"
        for field in keys:
            updates[field] = int(op == "delegate")
        return "settled"
    if org.admin not in signers:
        return "unauthorized"
    cleared = set()
    if op in ("join", "leave"):
        field = f"mem_{rule.org}_{rule.target}"
        if before[field] == (op == "join"):
            return "ineligible"
        updates[field] = int(op == "join")
        if op == "leave":
            for post in org.posts:
                if _holder(before, rule.org, post) == rule.target:
                    cleared.add(post)
                    updates[f"post_{rule.org}_{post}"] = 0
    else:
        who = rule.target if op == "appoint" else None
        if ((who and not before[f"mem_{rule.org}_{who}"]) or
                who == _holder(before, rule.org, rule.post)):
            return "ineligible"
        cleared.add(rule.post)
        updates[f"post_{rule.org}_{rule.post}"] = int(who[1:]) + 1 if who else 0
    for grant, field in model.grants():
        if grant.org == rule.org and (grant.post in cleared or
                                     op == "leave" and grant.target == rule.target):
            updates[field] = 0
    return "settled"


def settle(sys, ctx, events, names, available, balances, rows, apply_legs, updates):
    model = sys.institutions
    before = ctx.world_state.state
    totals = Counter()
    for account, value in balances.items():
        totals[sys.accounts[account].asset] += value
    actors = defaultdict(set)
    for event in events:
        actors[event.action_id].add(names[event.actor])

    for key, ob in sorted(model.obligations.items()):
        phase = "phase_" + key
        escrow = "escrow_" + key
        if balances[escrow] != (ob.amount if before[phase] in (1, 2) else 0):
            raise ValueError("obligation escrow invariant")
        if ctx.t != ob.due or before[phase] not in (1, 2):
            continue
        approved = before[phase] == 2
        destination = ob.asset + (ob.target if approved else ob.source)
        legs = ((escrow, destination, ob.amount),)
        if apply_legs(sys, available, balances, legs):
            raise ValueError("unsettleable funded obligation")
        updates[phase] = 3 if approved else 4
        rows.append(("institution", key, "pay" if approved else "refund", "settled", (), legs))

    changed = set()

    def execute(rule):
        op = rule.op
        if op == "transfer":
            legs = tuple((x.asset + x.source, x.asset + x.target, x.amount) for x in rule.legs)
            failure = apply_legs(sys, available, balances, legs)
            return (failure, ()) if failure else ("settled", legs)
        if op in ("produce", "consume"):
            # Project the source/sink directly on the one asset account. A credit
            # never replenishes the remaining opening allowance.
            produce = op == "produce"
            account = rule.asset + (rule.target if produce else rule.source)
            if not produce and available[account] < rule.amount:
                return "insufficient", ()
            delta = rule.amount if produce else -rule.amount
            new = balances[account] + delta
            sys.check_account(account, new)
            balances[account] = new
            totals[rule.asset] += delta
            if not produce:
                available[account] -= rule.amount
            return "settled", ((account, delta),)

        ob = model.obligations[rule.obligation]
        phase = "phase_" + rule.obligation
        escrow = "escrow_" + rule.obligation
        if ctx.t >= ob.due or before[phase] != (0 if op == "reserve" else 1):
            return "closed", ()
        if phase in updates:
            return "conflict", ()
        if op == "approve":
            updates[phase] = 2
            return "settled", ()
        free = ob.asset + ob.source
        legs = ((free, escrow, ob.amount),) if op == "reserve" else ((escrow, free, ob.amount),)
        failure = apply_legs(sys, available, balances, legs)
        if failure:
            return failure, ()
        updates[phase] = 1 if op == "reserve" else 5
        return "settled", legs

    for key, rule in sorted(model.rules.items(), key=lambda item: (-item[1].priority, item[0])):
        signers = set().union(*(actors[a] for a in rule.action))
        if not signers:
            continue
        legs = ()
        witnesses = tuple(sorted(signers))
        if isinstance(rule, Authorized):
            signatures = _signatures(before, key, rule, signers)
            if signatures:
                witnesses = signatures
                status, legs = execute(rule)
            else:
                status = "missing_consent" if len(signers) < len(rule.requires) else "unauthorized"
        elif rule.org in changed:
            status = "conflict"
        else:
            status = _govern(model, rule, signers, before, updates)
            if status == "settled":
                changed.add(rule.org)
        rows.append(("institution", key, rule.op, status, witnesses, legs))

    for account, value in balances.items():
        totals[sys.accounts[account].asset] -= value
    if any(totals.values()):
        raise ValueError("asset conservation invariant")
