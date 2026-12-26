"""Lower the v2 authoring vocabulary into a standard SDK World."""

from megumi import World

from ._agreements import pact_key
from ._validation import BASE, PLEDGE, Problem, _validate, check, leaves, resolve


def costs_for(d, tag, idx):
    if tag == "move":
        return d.get("moveSpend", {})
    if tag == "idle":
        return {}
    a = d["actions"][idx]
    return a.get("spend", {}) if tag in ("task", "ask", "offer") else a.get("fees", {}).get(tag, {})


def compile_world(d):
    """Return (World, ordered seat names, per-seat action descriptors, signal table)."""
    return _compile_world(d, {})


def _compile_world(d, asset_fees, institution=None):
    if isinstance(d,dict) and {"institutions","controls","claims"}.intersection(d):
        raise Problem("format","institution declarations require compile_institutions")
    d = resolve(d)
    _validate(d)
    from ._arbitration import tickets

    arbitration = tickets(d)
    roles = d["people"]
    names = ["r" + str(p["id"]) for p in roles]
    locations = [p["id"] for p in d["places"]]
    initial, visible, draws, actors, groups, channels, gates, requests, meetings = (
        {},
        {},
        {},
        {},
        {},
        {},
        {},
        {},
        {},
    )
    effects, acts, signals = [], [], []
    # Public activity descriptors. No sampled fact or other seat's goal enters a policy.
    menu = {n: {} for n in names}

    def signal(tag):
        kind, index, to, *amount = tag
        if to and not d["actions"][index]["public"]:
            tag = (kind, index, "receiver", *amount)
        if tag not in signals:
            signals.append(tag)
        return signals.index(tag)

    pairs = {}
    accounts, exchanges, pledges = {}, {}, {}
    slots = d.get("slots", 1)
    processes = []
    for x in d.get("environment", []):
        key = f"env{x['id']}"
        initial[key] = 0
        draws[key] = {
            "rows": {
                "*": {
                    "on": {"weight": x["chance"], "state": {key: 1}},
                    "off": {"weight": 100 - x["chance"], "state": {key: 0}},
                }
            }
        }
    if any(
        c["kind"] == "since"
        for a in d["actions"]
        for c in a.get("checks", []) + list(leaves(a.get("condition")))
    ):
        initial["calendar"] = 1
        effects.append({"add": {"calendar": 1}})
    traces = {}

    def cost_map(tag, idx, cost):
        extra = costs_for(d, tag, idx)
        return {"slot": 1, **({"energy": cost} if cost else {}), **extra}

    def apply_changes(a, tag, owner, target, add):
        for row in a.get("changes", []):
            if row["on"] == tag:
                key = "meter" + str(row["meter"]) + (owner if row["who"] == "self" else target)
                add[key] = add.get(key, 0) + row["delta"]

    def family(i, a):
        owners = [n for n, r in zip(names, roles) if not a["owners"] or r["id"] in a["owners"]]
        targets = [
            n
            for n, r in zip(names, roles)
            if (not a["targets"] or r["id"] in a["targets"]) and any(n != x for x in owners)
        ]
        key = a.get("id", i)
        done = "done{owner}_" + str(key)
        pending = "pending{owner}_" + str(key)

        def group(kind, cost, reverse=False, **fields):
            send, recv = (targets, owners) if reverse else (owners, targets)
            name = kind + str(key)
            if a["public"]:
                fields.update(public=True, signal={n: signal((kind, i, n)) for n in recv})
            else:
                fields["signal"] = signal((kind, i, recv[0]))
            if slots > 1:
                fields["max_per_step"] = 1
            changes = fields.get("add", {})
            apply_changes(a, kind, "{owner}", "{target}", changes)
            if changes:
                fields["add"] = changes
            pairs[name] = dict(owners=send, targets=recv, cost=cost_map(kind, i, cost), **fields)
            for n in send:
                for m in recv:
                    if m != n:
                        menu[n][f"{name}_{n}_{m}"] = {"kind": kind, "index": i, "peer": m, "cost": cost}
            return name

        fields = {}
        if a.get("once"):
            fields.update(below={done: 1, pending: 1}, set_state={pending: 1})
        if a.get("every", 1) > 1:
            fields.setdefault("below", {})["cycle" + str(a["every"])] = 2
        needs = {f"doner{dep['person']}_{dep['action']}": 1 for dep in a.get("needs", [])}
        if a.get("requires", -1) != -1:
            needs["done{owner}_" + str(a["requires"])] = 1
        if a["place"] != -1:
            needs["at{owner}_" + str(a["place"])] = 1
        if needs:
            fields["at_least"] = needs
        if a["near"]:
            fields["colocated"] = True
        fields["remaining"] = (
            d["rounds"] - (a.get("deadline") or d["rounds"]) + (3 if a["follow"] else 2)
        )
        guard = {}
        if "agreement" in a:
            pact = f"pact{key}_{{pair}}"
            fields.setdefault("below", {})[pact] = 1
            guard["below"] = {pact: 1}
        ask = group("ask", a["cost"], answers=["yes" + str(key), "no" + str(key)], within=1, **fields)
        reward = {"score{owner}": a["reward"]}
        grant = {}
        if not a["follow"]:
            reward["score{target}"] = a["gain"]
            grant["set_state"] = {"done{target}_" + str(key): 1}
        if "agreement" in a:
            grant["set_state"][pact] = 1
        yes = group("yes", a["price"], True, received=ask, add=reward, **guard, **grant)
        group("no", 0, True, received=ask, **guard)
        if a["follow"]:
            group("finish", 0, received=yes, add={"score{owner}": a["gain"]}, set_state={done: 1})

    def put(n, tag, idx, peer, cost, gate=None, effect=None, private=False, quantity=None):
        aid = "a" + str(len(acts))
        target = (
            None
            if tag in ("move", "cancel") or tag in PLEDGE[1:]
            else signal((tag, idx, peer, quantity) if quantity else (tag, idx, peer))
        )
        fees = cost_map(tag, idx, cost)
        if quantity:
            fees = {k: v if k == "slot" else v * quantity for k, v in fees.items()}
        acts.append({"id": aid, "signal": target, "cost": fees})
        actors[n]["actions"].append(aid)
        menu[n][aid] = {"kind": tag, "index": idx, "peer": peer, "cost": cost * (quantity or 1)}
        if quantity:
            menu[n][aid]["quantity"] = quantity
        if target is not None and private:
            groups[aid] = [n, peer] if peer else [n]
            channels[aid] = [aid]
            if d["actions"][idx].get("trace"):
                others = [k for k in names if k not in groups[aid]]
                if others:
                    traces[aid] = others
        if gate:
            gates[aid] = gate
        if (
            tag in ("task", "ask", "yes", "no", "finish")
            and d["actions"][idx].get("changes")
            and not d["actions"][idx].get("process")
        ):
            effect = dict(effect or {})
            add = dict(effect.get("add", {}))
            apply_changes(d["actions"][idx], tag, n, peer, add)
            if add:
                effect["add"] = add
        if effect:
            effects.append(dict(actions=[aid], **effect))
        return aid

    for n, p in zip(names, roles):
        actors[n] = {
            "stable_actor_id": p.get("key", n),
            "actions": [],
            "budget": {"slot": slots, "energy": p["energy"]},
        }
        for x in d.get("stock", []):
            key = "s" + str(x["id"])
            if x["type"] == "supply":
                actors[n]["budget"][key] = x["start"].get(n, 0)
            else:
                accounts[key + n] = {"owner": n, "asset": key}
                initial[key + n] = x["start"].get(n, 0)
                visible_goal = "want" + key + n
                initial[visible_goal] = x["target"].get(n, 0)
        initial.update({"loc" + n: p["start"], "score" + n: 0, "ready" + n: 0, "goal" + n: p["goal"]})
        visible[n] = ["loc" + n, "score" + n, "ready" + n, "goal" + n]
        for x in d.get("meters", []):
            field = "meter" + str(x["id"]) + n
            visible[n].append(field)
            initial[field] = x["start"]
        if p.get("motives"):
            field = "motive" + n
            visible[n].append(field)
            initial[field] = 0
            draws[field] = {
                "rows": {
                    "*": {
                        "type" + str(x["id"]): {"weight": x["weight"], "state": {field: x["id"]}}
                        for x in p["motives"]
                    }
                }
            }
        if p.get("reception"):
            actors[n]["reception"] = p["reception"]
        for key, account in accounts.items():
            if account["owner"] == n:
                visible[n].extend([key, "want" + key])
        if p.get("mission", -1) != -1:
            initial["mission" + n] = p["mission"]
            visible[n].append("mission" + n)
        draws["condition" + n] = {
            "rows": {
                "*": {
                    "ready": {"weight": p["chance"], "state": {"ready" + n: 1}},
                    "busy": {"weight": 100 - p["chance"], "state": {"ready" + n: 0}},
                }
            }
        }
        for k in locations:
            initial[f"at{n}_{k}"] = int(p["start"] == k)
            visible[n].append(f"at{n}_{k}")
            if "routes" in d:
                continue
            put(
                n,
                "move",
                k,
                None,
                d["travel"],
                {"below": {f"at{n}_{k}": 1}},
                {"set_state": {"loc" + n: k, **{f"at{n}_{j}": int(j == k) for j in locations}}},
            )
    if "calendar" in initial:
        for fields in visible.values():
            fields.append("calendar")
    for period in sorted({a.get("every", 1) for a in d["actions"]} - {1}):
        key = "cycle" + str(period)
        initial[key] = 1
        for fields in visible.values():
            fields.append(key)
        effects.extend(
            [
                {"below": {key: period}, "add": {key: 1}},
                {"at_least": {key: period}, "set_state": {key: 1}},
            ]
        )
    # A shared follow-up can explicitly read the initiator's own prior flag
    # even when that initiator cannot set it. Keep just these read dependencies.
    organization = d.get("organization", {})
    for binding in organization.get("bindings", []):
        field = f"binding{binding['id']}"
        initial[field] = int(binding["active"])
        for reader in (binding["person"], binding["writer"]):
            fields = visible[f"r{reader}"]
            if field not in fields:
                fields.append(field)
    rules = {row["action"]: row for row in organization.get("rules", [])}

    required = {
        (owner, a["requires"])
        for a in d["actions"]
        if a.get("requires", -1) != -1
        for owner in (a["owners"] or [p["id"] for p in roles])
    }
    # One private completion flag per initiator and authored action, independent of recipient.
    for i, a in enumerate(d["actions"]):
        use_family = a["kind"] == "ask" and not (
            a.get("hold") or a.get("trace") or a.get("checks") or a.get("condition")
        )
        if use_family:
            family(i, a)
        if "agreement" in a:
            for n, r in zip(names, roles):
                if a["owners"] and r["id"] not in a["owners"]:
                    continue
                for m, b in zip(names, roles):
                    if n == m or a["targets"] and b["id"] not in a["targets"]:
                        continue
                    pact = pact_key(a["id"], n, m)
                    if pact not in initial:
                        initial[pact] = 0
                        for left, right in ((n, m), (m, n)):
                            visible[left].append(pact)
                            put(left, "dissolve", i, right, a["agreement"]["cancelCost"],
                                {"at_least": {pact: 1}, "below": {pact: 2}},
                                {"set_state": {pact: 2}}, True)
        if a["kind"] == "pledge":
            o = a["pledge"]
            provider = "r" + str(o["from"])
            client = "r" + str(o["to"])
            asset = "s" + str(o["asset"])

            def bind(tag, owner, peer, i=i, a=a):
                return put(owner, tag, i, peer, a["cost"], private=True)

            pact = {
                "request": bind("loan", client, provider),
                "accept": bind("agree", provider, client),
                "decline": bind("deny", provider, client),
                "withdraw": bind("withdraw", client, provider),
                "revoke": bind("revoke", provider, client),
                "source": asset + provider,
                "target": asset + client,
                "amount": o["amount"],
                "wait": o["wait"],
                "reply": o["reply"],
                "term": o["term"],
                "priority": o["priority"],
                "pay": {bind("pay", provider, client): 1},
            }
            if o["claim"]:
                pact["claim"] = {bind("claim", client, provider): 1}
            pledges["p" + str(a["id"])] = pact
        if a["kind"] == "deal":
            o = a["offer"]
            seller = "r" + str(o["seller"])
            give = "s" + str(o["give"])
            pay = "s" + str(o["get"])
            pending_quote = "quotePending" + str(a["id"])
            initial[pending_quote] = 0
            visible[seller].append(pending_quote)
            effects.append({"at_least": {pending_quote: 1}, "set_state": {pending_quote: 0}})
            available = {give + seller: o["amount"]}
            for dep in a.get("sellerNeeds", []):
                available[f"doner{dep['person']}_{dep['action']}"] = 1
            if a["place"] != -1:
                available[f"at{seller}_{a['place']}"] = 1
            offer = put(
                seller,
                "offer",
                i,
                None,
                a["cost"],
                {
                    "at_least": available,
                    "below": {pending_quote: 1},
                    "remaining": d["rounds"] - (a.get("deadline") or d["rounds"]) + 2,
                },
                {"set_state": {pending_quote: 1}},
            )
            groups[offer] = [seller] + ["r" + str(x) for x in a["owners"]]
            channels[offer] = [offer]
        for n, r in zip(names, roles):
            done = f"done{n}_{a.get('id', i)}"
            pending = f"pending{n}_{a.get('id', i)}"
            eligible = a["kind"] != "pledge" and (not a["owners"] or r["id"] in a["owners"])
            if eligible or (r["id"], a.get("id", i)) in required or d.get("completionLayout") == "dense":
                initial[done] = 0
                visible[n].append(done)
            if not eligible:
                continue
            gate = {}
            if a.get("once"):
                gate["below"] = {done: 1}
                if a["kind"] == "ask":
                    # Until the next simultaneous response has settled, prevent a
                    # second recipient accepting the same one-off request.
                    initial[pending] = 0
                    visible[n].append(pending)
                    gate["below"][pending] = 1
                    effects.append({"at_least": {pending: 1}, "add": {pending: -1}})
            if use_family or a["kind"] == "pledge":
                continue
            if a.get("requires", -1) != -1:
                before = f"done{n}_{a['requires']}"
                gate["at_least"] = {before: 1}
            for dep in a.get("needs", []):
                key = f"doner{dep['person']}_{dep['action']}"
                gate.setdefault("at_least", {})[key] = 1
            deadline = a.get("deadline") or d["rounds"]
            if deadline != d["rounds"]:
                gate["remaining"] = d["rounds"] - deadline + 1
            if a["place"] != -1 and a["kind"] != "deal":
                gate.setdefault("at_least", {})[f"at{n}_{a['place']}"] = 1
            if a["kind"] == "deal":
                received_gate = {
                    "sender": seller,
                    "symbols": [str(signal(("offer", i, None)))],
                    "within": 1,
                }
                gate["received"] = received_gate
                if o.get("acceptPlace", -1) != -1:
                    gate.setdefault("at_least", {})[f"at{n}_{o['acceptPlace']}"] = 1
                if o["get"] != -1:
                    gate.setdefault("at_least", {})[pay + n] = o["price"]
                take = put(n, "take", i, seller, a["price"], gate, private=True)
                if a["near"]:
                    meetings[take] = {"require": [seller]}
                put(
                    n,
                    "pass",
                    i,
                    seller,
                    0,
                    {"received": received_gate, "below": {done: 1}},
                    private=True,
                )
                legs = [{"source": give + seller, "target": give + n, "amount": o["amount"]}]
                if o["get"] != -1:
                    legs.append({"source": pay + n, "target": pay + seller, "amount": o["price"]})
                exchanges[f"x{i}_{n}"] = {
                    "consent": {n: take},
                    "previous": {seller: offer},
                    "legs": legs,
                    **arbitration[i, r["id"]],
                    "exclusive_group": "quote" + str(a["id"]),
                    "completed": done,
                    "receipts": True,
                }
                continue
            if a.get("every", 1) > 1:
                gate.setdefault("below", {})["cycle" + str(a["every"])] = 2
            rule = rules.get(a.get("id", i), {})
            for op, limit in (("require", "at_least"), ("forbid", "below")):
                for ref in rule.get(op, []):
                    gate.setdefault(limit, {})[f"binding{ref}"] = 1
            for grant in a.get("authorizations", []):
                key = pact_key(grant["action"], n, f"r{grant['peer']}")
                gate.setdefault("at_least", {})[key] = 1
                gate.setdefault("below", {})[key] = 2
            clauses = a.get("checks", [])

            def received_clause(c, n=n, r=r):
                ref, value = c["ref"], c["value"]
                j = next(j for j, src in enumerate(d["actions"]) if src.get("id", j) == ref)
                sender = "r" + str(c["sender"])
                check(sender != n, "actions", "不能接收自己的求助，请指定发起范围")
                src = d["actions"][j]
                check(
                    not src["owners"] or c["sender"] in src["owners"],
                    "actions",
                    "证据发送者须有权发起对应行动",
                )
                tag = ("task", j, None) if src["kind"] == "task" else ("ask", j, n)
                if src["kind"] == "task":
                    peer = n if src.get("directed") else None
                    if peer:
                        check(
                            not src["targets"] or r["id"] in src["targets"],
                            "actions",
                            "本席不在这条定向消息的接收范围",
                        )
                    tags = (
                        [("task", j, peer, q) for q in src["sizes"]]
                        if src.get("sizes")
                        else [("task", j, peer)]
                    )
                else:
                    tags = [tag]
                return {"sender": sender, "symbols": [str(signal(x)) for x in tags], "within": value}

            def compile_condition(node, n=n):
                if "not" in node:
                    return {"not": compile_condition(node["not"])}
                for op in ("all", "any"):
                    if op in node:
                        return {op: [compile_condition(x) for x in node[op]]}
                kind, ref, value = node["kind"], node["ref"], node["value"]
                if kind == "inbox":
                    return {"received": received_clause(node)}
                field = {
                    "at": f"at{n}_{ref}",
                    "meter": "meter" + str(ref) + n,
                    "score": "score" + n,
                    "goods": "s" + str(ref) + n,
                    "done": f"done{n}_{ref}",
                    "since": "calendar",
                }[kind]
                return {"at_least": {field: 1 if kind in ("done", "at") else value}}

            if a.get("condition"):
                gate["condition"] = compile_condition(a["condition"])
            if a.get("process") and a.get("anyCheck") and clauses:
                gate["condition"] = compile_condition({"any": clauses})
                clauses = []
            variants = []
            base = gate
            for branch in [[c] for c in clauses] if clauses and a.get("anyCheck") else [clauses]:
                gate = {k: dict(v) if isinstance(v, dict) else v for k, v in base.items()}
                present = []
                for c in branch:
                    kind, ref, value = c["kind"], c["ref"], c["value"]
                    if kind == "at":
                        gate.setdefault("at_least", {})[f"at{n}_{ref}"] = 1
                    elif kind == "here":
                        check("r" + str(ref) != n, "actions", "同地条件不可指定发起者本人，请缩小范围")
                        present.append("r" + str(ref))
                    elif kind == "inbox":
                        gate["received"] = received_clause(c)
                    else:
                        field = {
                            "meter": "meter" + str(ref) + n,
                            "score": "score" + n,
                            "goods": "s" + str(ref) + n,
                            "done": f"done{n}_{ref}",
                            "since": "calendar",
                        }[kind]
                        needed = gate.setdefault("at_least", {})
                        needed[field] = max(needed.get(field, 0), 1 if kind == "done" else value)
                variants.append((gate, present))
            success = {"add": {"score" + n: a["gain"]}, "set_state": {done: 1}}
            for op, value in (("grant", 1), ("revoke", 0)):
                for ref in rule.get(op, []):
                    success["set_state"][f"binding{ref}"] = value
            private = not a["public"]
            if a["kind"] == "task":
                if a.get("process"):
                    proc = a["process"]
                    suffix = f"{n}_{i}"
                    timer = "timer" + suffix
                    ok, bad, abort = ["proc" + x + suffix for x in ("OK", "Fail", "Cancel")]
                    for field in (timer, ok, bad, abort):
                        initial[field] = 0
                        visible[n].append(field)
                    ((gate, present),) = variants
                    gate.setdefault("below", {})[timer] = 1
                    gate["remaining"] = d["rounds"] - deadline + proc["duration"] + 1
                    task = put(n, "task", i, None, a["cost"], gate, private=private)
                    if present:
                        meetings[task] = {"require": sorted(set(present))}
                    add = {"score" + n: a["gain"], ok: 1}
                    apply_changes(a, "task", n, None, add)
                    process = {
                        "timer": timer,
                        "start": task,
                        "duration": proc["duration"],
                        "success": {done: 1},
                        "success_add": add,
                        "failure_add": {bad: 1, "score" + n: proc["failure"]},
                    }
                    if proc["cancel"]:
                        process["cancel"] = put(n, "cancel", i, None, 0, {"at_least": {timer: 1}})
                        process["cancel_add"] = {abort: 1, "score" + n: proc["cancelGain"]}
                    limits = {}
                    if a.get("hiddenBy", -1) != -1:
                        limits["readyr" + str(a["hiddenBy"])] = 1
                    if proc["meter"] != -1:
                        limits["meter" + str(proc["meter"]) + n] = proc["minimum"]
                    if limits:
                        process["at_least"] = limits
                    processes.append(process)
                    continue
                if "hiddenEnv" in a or a.get("hiddenBy", -1) != -1:
                    field = f"env{a['hiddenEnv']}" if "hiddenEnv" in a else "readyr" + str(a["hiddenBy"])
                    success["at_least"] = {field: 1}
                    receipt = f"ack{n}_{i}"
                    initial[receipt] = 0
                    visible[n].append(receipt)
                    success["add"][receipt] = 1
                peers = (
                    [
                        p
                        for p, b in zip(names, roles)
                        if p != n and (not a["targets"] or b["id"] in a["targets"])
                    ]
                    if a.get("directed")
                    else [None]
                )
                for peer in peers:
                    for q in a.get("sizes", [None]):
                        outcome = dict(
                            success, add={**success["add"], "score" + n: a["gain"] * (q or 1)}
                        )
                        for gate, present in variants:
                            task = put(n, "task", i, peer, a["cost"], gate, outcome, private, q)
                            required = present + ([peer] if peer and a["near"] else [])
                            if required:
                                meetings[task] = {"require": sorted(set(required))}
                continue
            for m, b in zip(names, roles):
                if m == n or a["targets"] and b["id"] not in a["targets"]:
                    continue
                pact = None
                if "agreement" in a:
                    pact = pact_key(a["id"], n, m)
                asks = []
                for gate, present in variants:
                    if pact:
                        gate = dict(gate, below={**gate.get("below", {}), pact: 1})
                    ask = put(
                        n,
                        "ask",
                        i,
                        m,
                        a["cost"],
                        dict(gate, remaining=d["rounds"] - deadline + (3 if a["follow"] else 2)),
                        private=private,
                    )
                    if a.get("once"):
                        effects.append(
                            {
                                "actions": [ask],
                                "set_state": {
                                    pending: 1 + a.get("holdSteps", 1) if a.get("hold") else 1
                                },
                            }
                        )
                    if a["near"] or present:
                        meetings[ask] = {"require": sorted(set(present + ([m] if a["near"] else [])))}
                    asks.append(ask)

                def received(sender, kind, to, i=i):
                    return {
                        "received": {
                            "sender": sender,
                            "symbols": [str(signal((kind, i, to)))],
                            "within": 1,
                        }
                    }

                reply = received(n, "ask", m)
                if pact:
                    reply["below"] = {pact: 1}
                award = {"score" + m: a["reward"]}
                if not a["follow"]:
                    award["score" + n] = a["gain"]
                put(
                    m,
                    "yes",
                    i,
                    n,
                    a["price"],
                    reply,
                    {"add": award, "set_state": {} if a["follow"] else {done: 1, **({pact: 1} if pact else {})}},
                    private,
                )
                put(m, "no", i, n, 0, reply, private=private)
                requests[ask] = {
                    "sender": m,
                    "within": 1,
                    "answers": [signal((k, i, n)) for k in ("yes", "no")],
                }
                if a.get("hold"):
                    # Only a real deferral opens the following turn, once.
                    mark = f"defer{i}_{m}_{n}"
                    span = a.get("holdSteps", 1)
                    closed = mark + "Closed"
                    initial.update({mark: 0, closed: 0})
                    visible[m].extend([mark, closed])
                    put(
                        m,
                        "hold",
                        i,
                        n,
                        0,
                        dict(reply, remaining=d["rounds"] - deadline + (3 if a["follow"] else 2)),
                        {"set_state": {mark: span, closed: 0}},
                        private,
                    )
                    effects.append({"at_least": {mark: 1}, "add": {mark: -1}})
                    late = {
                        "at_least": {mark: 1},
                        "below": {closed: 1},
                        "remaining": d["rounds"] - deadline + (2 if a["follow"] else 1),
                    }
                    put(
                        m,
                        "yes",
                        i,
                        n,
                        a["price"],
                        late,
                        {"add": award, "set_state": {closed: 1, **({} if a["follow"] else {done: 1})}},
                        private,
                    )
                    put(m, "no", i, n, 0, late, {"set_state": {closed: 1}}, private=private)
                    requests[ask].update(within=1 + span, partial=[signal(("hold", i, n))])
                for alternate in asks[:-1]:
                    requests[alternate] = requests[ask]
                if a["follow"]:
                    put(n, "finish", i, m, 0, received(m, "yes", n), success, private)
    for i, a in enumerate(d["actions"]):
        if a["public"] and a.get("needs"):
            for n in names:
                key = f"done{n}_{a.get('id', i)}"
                if key not in initial:
                    continue
                for fields in visible.values():
                    if key not in fields:
                        fields.append(key)
        for dep in a.get("needs", []) + a.get("sellerNeeds", []):
            key = f"doner{dep['person']}_{dep['action']}"
            for fields in visible.values():
                if key not in fields:
                    fields.append(key)
    edges = [
        {"source": n, "target": m, "detection": d.get("detection", 100) / 100, "disclosure": 1}
        for n in names
        for m in names
        if m != n
    ]
    extended = any(len(d[k]) > v for k, v in BASE.items())
    if len(names) > 8 and (d.get("channels") or extended):
        # Iterate the full menu, including reverse answers and settlement.
        # Pair families expand after this pass, so use their bound peer.
        reachable = set()
        for n in names:
            for aid, desc in menu[n].items():
                if desc["kind"] in ("move", "cancel"):
                    continue
                if aid in groups:
                    audience = set(groups[aid]) | set(traces.get(aid, ()))
                elif desc["peer"] and not d["actions"][desc["index"]]["public"]:
                    audience = {desc["peer"]}
                else:
                    audience = names
                reachable.update((n, m) for m in audience if m != n)
        edges = [e for e in edges if (e["source"], e["target"]) in reachable]
    from ._channels import configure

    configure(d, edges, signals)
    # Preserve the v2 phase coordinates of short, unphased documents.
    short = "cycle" not in d and d["rounds"] <= 12
    runtime = {
        "phases": [{"id": f"step{i}", "active": names} for i in range(d["rounds"] if short else 1)],
        "renewable": ["slot"],
        "initial_state": initial,
        "visible_fields": visible,
        "initial_distribution": draws,
        "groups": groups,
        "channels": channels,
        "effects": effects,
        "availability": gates,
        "social": {
            "positions": {n: "loc" + n for n in names},
            "requests": requests,
            "meetings": meetings,
        },
    }
    raw = {
        "rounds": 1 if short else d["rounds"],
        "signal_count": max(2, len(signals)),
        "actors": actors,
        "noise": [1, 1, 1],
        "actions": acts,
        "edges": edges,
        "runtime": runtime,
    }
    if d.get("cycle"):
        phases = d["cycle"]["phases"]
        if d["cycle"].get("refill"):
            runtime["cycle_renewable"] = ["energy"]
        raw["rounds"] = d["rounds"] // len(phases)
        runtime["phases"] = [
            {"id": f"phase{i}", "active": [n for n, r in zip(names, roles) if r["id"] in p["active"]]}
            for i, p in enumerate(phases)
        ]
    if traces:
        runtime["contact_traces"] = traces
    if d.get("bindingMode"):
        runtime["bounded"] = True
    if slots > 1:
        runtime["compact_plans"] = True
        for a in acts:
            a["max_per_step"] = 1
        mutex = []
        for n in names:
            conflicts = {}
            for key, row in menu[n].items():
                tag, j, peer = row["kind"], row["index"], row["peer"]
                if tag == "move":
                    group = ("movement",)
                elif tag in ("yes", "no", "hold", "pass", "take"):
                    group = ("reply", j, peer)
                elif tag in ("ask", "finish") and d["actions"][j].get("once"):
                    group = ("once", j)
                elif tag == "task":
                    group = ("task", j, None if d["actions"][j].get("once") else peer)
                elif tag == "ask":
                    group = ("ask", j, peer)
                else:
                    continue
                conflicts.setdefault(group, []).append(key)
            mutex.extend(keys for keys in conflicts.values() if len(keys) > 1)
        runtime["mutex"] = mutex
    if asset_fees:
        from ._resources import lower_fees
        lower_fees(asset_fees, menu, accounts, exchanges, gates)
    if accounts:
        runtime["systems"] = {"accounts": accounts, "exchanges": exchanges}
    if processes:
        runtime.setdefault("systems", {})["processes"] = processes
    if pledges:
        runtime["systems"]["commitments"] = pledges
    if "routes" in d:
        from ._routes import lower_space

        raw = lower_space(raw, d, menu, locations)
    if extended:
        if "routes" not in d:
            # Direct movement is one owner-bound family per destination.
            families = runtime.setdefault("systems", {}).setdefault("families", {})
            for choices in menu.values():
                for aid, desc in choices.items():
                    if desc["kind"] == "move":
                        families.setdefault(f"move{desc['index']}", []).append(aid)
        check(len(edges) <= 64, "actions", f"{len(edges)} possible delivery edges exceed 64")
        if not d.get("bindingMode"):
            for who, choices in menu.items():
                check(len(choices) < 64, "actions", f"{who} actions plus idle exceed 64")
    if len(acts) > 64 and not pairs and "routes" not in d:
        families = runtime.setdefault("systems", {}).setdefault("families", {})
        bound = {key for ids in families.values() for key in ids}
        for choices in menu.values():
            for aid, row in choices.items():
                if aid.startswith("a") and aid[1:].isdigit() and aid not in bound:
                    families.setdefault(f"bound_{row['kind']}_{row['index']}", []).append(aid)
    if pairs:
        raw["blueprint"] = {"pairs": pairs}
    for n, p in zip(names, roles):
        if p.get("forecasts"):
            possible = set()
            for descriptor in menu[n].values():
                tag, j = descriptor["kind"], descriptor["index"]
                aid = j if tag == "move" else d["actions"][j].get("id", j)
                possible.add((tag, aid, -1))
                if descriptor["peer"]:
                    possible.add((tag, aid, int(descriptor["peer"][1:])))
            for f in p["forecasts"]:
                check(
                    (f["kind"], f["action"], f.get("peer", -1)) in possible,
                    "people",
                    "forecast has no matching action for this seat",
                )
    from ._routes import compact_locations

    from ._response import restrict_phases

    restrict_phases(d, raw, menu)
    compact_locations(raw, menu, locations)
    from ._history import rule_work

    rule_work(d, menu)
    if institution is not None:
        from ._institutions import lower
        lower(raw, menu, d, institution)
    try:
        w = World._from_generated(raw)
    except ValueError as exc:
        raise Problem("actions", str(exc)) from exc
    # Explicit (conditional) asks bypass pair lowering. Apply the same protocol
    # isolation rule to their cues, including substitution from unrelated tasks.
    protected = {k for k, (tag, i, *_) in enumerate(signals)
                 if tag == "ask" and "agreement" in d["actions"][i]}
    if protected:
        from megumi.schemas.channels import interferes

        check(not any(interferes(layers, protected)
                      for layers in w.bindings.meta["compiler"].matrices.values()),
              "channels", "agreement requests require substitution-free cues")
    meanings = [(i, a.get("id", i), a["semantics"]) for i, a in enumerate(d["actions"])
                if "semantics" in a]
    if meanings:
        w = w._with_meanings(meanings)
    count = tuple(i for i, p in enumerate(roles) if any("attempts" in f for f in p.get("forecasts", [])))
    if count:
        from dataclasses import replace

        w = replace(w, bindings=w.bindings.replace_meta(count_own_actions=count))
    if d.get("bindingMode"):
        from ._bindings import index_bindings
        w = index_bindings(w, d, menu)
    return w, names, menu, signals
