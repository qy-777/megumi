"""Structural checks for world rules, independent of presentation metadata."""

from functools import wraps


def _checked(fn):
    """Translate malformed data into a field error before any policy runs."""

    @wraps(fn)
    def checked(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except KeyError as exc:
            raise Problem(str(exc.args[0]), "missing field") from exc
        except (AttributeError, TypeError, IndexError) as exc:
            raise Problem("world", "invalid field structure") from exc

    return checked


BASE = {"places": 8, "people": 10, "actions": 16}
BOUNDS = {"places": (1, 15), "people": (2, 12), "actions": (1, 64)}
KINDS = ("ask", "task", "deal", "pledge")
PLEDGE = ("loan", "agree", "deny", "withdraw", "revoke", "pay", "claim")


class Problem(ValueError):
    def __init__(self, field, message):
        self.field = field
        super().__init__(message)


def check(ok, field, why):
    if not ok:
        raise Problem(field, why)


def members(d, a, key):
    team = a.get(key + "Team", "")
    if not team:
        return a[key]
    ids = [p["id"] for p in d["people"] if p.get("team", "").strip() == team]
    check(ids, "actions", f"没有人属于「{team}」，请检查职责分组")
    return sorted(set(ids + a[key]))


@_checked
def resolve(d):
    """Expand team membership and trading partners without editing the input."""
    check(
        type(d) is dict and all(type(d.get(k)) is list for k in ("people", "places", "actions")),
        "world",
        "expected a world with people, places and actions",
    )
    # An optional wire identifier never selects a different physics or policy path.
    if "format" in d:
        check(d["format"] == "megumi-lab-creator/2", "format", "expected version 2")
    for key, (low, high) in BOUNDS.items():
        check(low <= len(d[key]) <= high, key, f"需要 {low} 到 {high} 项")
    for i, a in enumerate(d["actions"]):
        for key in ("owners", "targets"):
            ids = a[key]
            check(
                type(ids) is list
                and all(type(k) is int for k in ids)
                and len(ids) == len(set(ids))
                and set(ids) <= {p["id"] for p in d["people"]},
                f"actions.{i}.{key}",
                "invalid participant list",
            )

    # Resolve author-defined groups, leaving reusable source and old inputs intact.
    actions = []
    for i, a in enumerate(d["actions"]):
        owners = members(d, a, "owners")
        if a["kind"] == "deal":
            owners = [
                p["id"]
                for p in d["people"]
                if p["id"] != a["offer"]["seller"] and (not owners or p["id"] in owners)
            ]
            check(owners, f"actions.{i}.owners", "请选择至少一名不同于持有人的接收者")
        actions.append(dict(a, owners=owners, targets=members(d, a, "targets")))
    return dict(d, actions=actions)


def predicates(d, clauses, at, policy=False, any_mode=False):
    check(isinstance(clauses, list) and len(clauses) <= 12, at, "最多 12 项条件")
    for row in clauses:
        kind, ref, value = row["kind"], row["ref"], row["value"]
        check(type(value) is int and 0 <= value <= 9999 and type(ref) is int, at, "请检查条件数量和对象")
        if kind == "here":
            ok = any(p["id"] == ref for p in d["people"])
        elif kind == "at":
            ok = any(p["id"] == ref for p in d["places"])
        elif kind == "agreement" and policy:
            ok = value in (0, 1, 2) and type(row.get("peer")) is int
        elif kind == "meter":
            ok = any(x["id"] == ref for x in d.get("meters", []))
        elif kind == "goods":
            ok = any(p["id"] == ref and (policy or p["type"] == "goods") for p in d.get("stock", []))
        elif kind == "done":
            ok = any(a.get("id", i) == ref and a["kind"] != "pledge" for i, a in enumerate(d["actions"]))
        elif kind == "ack":
            ok = (
                policy
                and value >= 1
                and any(
                    a.get("id", i) == ref
                    and a["kind"] == "task"
                    and not a.get("process")
                    and ("hiddenEnv" in a or a.get("hiddenBy", -1) != -1)
                    for i, a in enumerate(d["actions"])
                )
            )
        elif kind == "inbox":
            ok = (
                any(
                    a.get("id", i) == ref
                    and (
                        a["kind"] == "ask" or a["kind"] == "task" and (a["public"] or a.get("directed"))
                    )
                    for i, a in enumerate(d["actions"])
                )
                and any(p["id"] == row.get("sender") for p in d["people"])
                and 1 <= value <= 9999
            )
        elif kind == "since":
            ok = 1 <= value <= d["rounds"]
        else:
            ok = kind == "score" or (policy and kind == "energy")
        check(ok, at, "组合条件的类型、范围或对象已失效，请检查")
    if not policy and not any_mode:
        check(sum(x["kind"] == "inbox" for x in clauses) <= 1, at, "行动门禁当前最多一条送达证据")


def leaves(tree, depth=0):
    if not tree and depth == 0:
        return
    check(type(tree) is dict and depth < 16, "actions", "条件分组不能超过 16 层")
    if "kind" in tree:
        check(not {"all", "any", "not"}.intersection(tree), "actions", "ambiguous condition")
        yield tree
        return
    check(len(tree) == 1 and next(iter(tree)) in ("all", "any", "not"), "actions", "条件组结构无效")
    op, items = next(iter(tree.items()))
    if op == "not":
        items = [items]
    check(isinstance(items, list) and items, "actions", "条件组不可为空")
    for node in items:
        yield from leaves(node, depth + 1)


OBJECTLESS = ("move", "idle", "offer", "cancel")


def _has_peer(rule, by_id, owner):
    """Check structural binding only, never the seat's current eligibility."""
    if rule["kind"] in OBJECTLESS:
        return False
    if rule["kind"] != "task":
        return True
    return any(
        rule["action"] in (-1, key)
        and a["kind"] == "task"
        and a.get("directed")
        and (not a["owners"] or owner in a["owners"])
        and (rule["peer"] == -1 or not a["targets"] or rule["peer"] in a["targets"])
        for key, a in by_id.items()
    )


def validate_rules(d, by_id):
    known = _relations(d, by_id)
    people = {p["id"] for p in d["people"]}
    for i, p in enumerate(d["people"]):
        path = f"people.{i}.rules"
        rules = p.get("rules", [])
        check(type(rules) is list, path, "expected rules array")
        for j, r in enumerate(rules):

            def valid(ok, why, path=path, j=j):
                check(ok, path, f"第 {j + 1} 条行为 · " + why)

            valid(type(r) is dict, "格式损坏")
            if "history" in r:
                from ._history import validate_history

                validate_history(r["history"], by_id, people, p["id"], f"{path}.{j}.history")
            if "motive" in r:
                valid(
                    type(r["motive"]) is int and r["motive"] in [x["id"] for x in p.get("motives", [])],
                    "请重新选择本人的动机",
                )
            if "phase" in r:
                valid(
                    type(r["phase"]) is int
                    and 0 <= r["phase"] < len(d.get("cycle", {}).get("phases", [])),
                    "阶段已移除，请重新排期",
                )
            predicates(d, r.get("checks", []), path, True)
            valid(
                r.get("when")
                in (
                    "sentYes",
                    "attempted",
                    "stock",
                    "above",
                    "below",
                    "always",
                    "ready",
                    "busy",
                    "low",
                    "seen",
                    "rejected",
                    "accepted",
                    "here",
                    "done",
                    "received",
                ),
                "请重新选择条件",
            )
            for key in ("peer", "action", "place", "value", "priority", "weight", "source", "event"):
                valid(type(r.get(key)) is int, "请填写整数")
            valid(
                0 <= r["value"] <= 9999 and 1 <= r["priority"] <= 99 and 1 <= r["weight"] <= 99,
                "优先级和权重须在 1 到 99 内",
            )
            if r["when"] in ("stock", "above", "below"):
                valid(r.get("stock") in [x["id"] for x in d.get("stock", [])], "请指定资源")
            kind = r.get("kind")
            valid(
                kind
                in PLEDGE
                + (
                    "ask",
                    "task",
                    "cancel",
                    "yes",
                    "no",
                    "hold",
                    "finish",
                    "dissolve",
                    "move",
                    "idle",
                    "offer",
                    "take",
                    "pass",
                ),
                "请选择行动",
            )
            valid(
                all(r[k] == -1 or r[k] in people - {p["id"]} for k in ("peer", "source")),
                "指定的对象已删除或是自己",
            )
            valid(
                r["action"] == -1
                or r["action"] in by_id
                and by_id[r["action"]]["kind"]
                == (
                    "pledge"
                    if kind in PLEDGE
                    else "task"
                    if kind in ("task", "cancel")
                    else "deal"
                    if kind in ("take", "pass", "offer")
                    else "ask"
                ),
                "行动已删除或类型已变",
            )
            if r["peer"] != -1:
                check(
                    _has_peer(r, by_id, p["id"]),
                    f"{path}.{j}.peer",
                    f"{kind} {r['action']} 没有可绑定的对象 {r['peer']}。无对象行动请用 peer=-1，定向行动请核对发起与接收范围。",
                )
            if "rank" in r:
                _rank(r, by_id, known, valid, p["id"])
            if kind == "dissolve" and r["action"] != -1:
                valid("agreement" in by_id[r["action"]], "expected a bilateral agreement")
            if kind == "cancel" and r["action"] != -1:
                valid(by_id[r["action"]].get("process", {}).get("cancel"), "该行动不允许取消")
            if r["when"] == "attempted":
                valid(
                    r["event"] in by_id and by_id[r["event"]]["kind"] == "task",
                    "attempted requires task event",
                )
            if r["when"] == "done" or r["event"] != -1:
                valid(r["event"] in by_id, "请选择要检查的行动")
            if kind == "hold" and r["action"] != -1:
                valid(by_id[r["action"]].get("hold"), "请先给该请求设置待确认回复")
            if kind == "move":
                valid(r["place"] in [x["id"] for x in d["places"]], "目的地已删除")
            if kind == "finish" and r["action"] != -1:
                valid(by_id[r["action"]]["follow"], "该请求没有交割步骤")


def validate(d):
    """Validate authoring rules, including ownership after group expansion."""
    _validate(resolve(d))
    return d


@_checked
def _validate(d):
    def number(x, at, a=0, b=99):
        check(type(x) is int and a <= x <= b, at, f"请填写 {a} 到 {b} 的整数")

    number(d["rounds"], "rounds", 1, 2**31 - 1)

    def catalog(rows, path, key):
        check(type(rows) is list and len(rows) <= 16, path, "每组最多 16 项")
        check(len({x["id"] for x in rows}) == len(rows), path, "编号不能重复")
        for x in rows:
            number(x["id"], path, 0, 999999)
            number(x[key], path, 1 if key == "weight" else -9999, 9999)

    catalog(d.get("meters", []), "people", "start")
    catalog(d.get("environment", []), "environment", "chance")
    for i, x in enumerate(d.get("environment", [])):
        check(x.keys() <= {"id", "chance", "name"}, f"environment.{i}", "unknown environment field")
        number(x["chance"], f"environment.{i}.chance", 0, 100)
    number(d["travel"], "travel")
    number(d.get("slots", 1), "slots", 1, 8)
    number(d.get("detection", 100), "detection", 0, 100)
    for key in ("places", "people"):
        ids = [r["id"] for r in d[key]]
        check(
            len(ids) == len(set(ids)) and all(type(k) is int and 0 <= k < 1000000 for k in ids),
            key,
            "编号重复或损坏",
        )
    locations = {p["id"] for p in d["places"]}
    people = {p["id"] for p in d["people"]}
    from ._routes import validate_routes

    validate_routes(d, people, locations, check)
    if "cycle" in d:
        cycle = d["cycle"]
        check(type(cycle.get("refill", False)) is bool, "rounds", "请检查资源补满设置")
        phases = cycle["phases"]
        check(len(phases) > 0 and d["rounds"] % len(phases) == 0, "rounds", "周期须完整覆盖总步数")
        for idx, phase in enumerate(phases):
            at = f"cycle.phases.{idx}.replyOnly"
            check(type(phase.get("replyOnly", False)) is bool, at, "expected boolean")
            if phase.get("replyOnly"):
                check(
                    set(phase["active"]) == people, at, "include every seat to preserve response rights"
                )
            check(
                isinstance(phase["active"], list) and set(phase["active"]) <= people,
                "rounds",
                "阶段安排含已删除实体，请重新排期",
            )
    for i, r in enumerate(d["people"]):
        at = f"people.{i}."
        catalog(r.get("motives", []), at + "name", "weight")
        check(type(r["start"]) is int and r["start"] in locations, at + "start", "请选择一个存在的起点")
        check(type(r.get("strict", False)) is bool, at + "strict", "expected boolean")
        check(
            r.get("mode", "wait" if "strategy" in r else None) in ("ask", "task", "wait"),
            at + "mode",
            "请选择自主策略",
        )
        number(r["energy"], at + "energy", 1)
        number(r["goal"], at + "goal", 0)
        number(r["chance"], at + "chance", 0, 100)
    from ._agreements import involves

    by_id = {a.get("id", i): a for i, a in enumerate(d["actions"])}
    check(
        len(by_id) == len(d["actions"]) and all(type(k) is int and 0 <= k < 1000000 for k in by_id),
        "actions",
        "行动编号重复或损坏",
    )
    stock = d.get("stock", [])
    check(len(stock) <= 6 and len({x["id"] for x in stock}) == len(stock), "stock", "物品重复或超限")
    for x in stock:
        number(x["id"], "stock", 0, 999999)
        check(x["type"] in ("supply", "goods"), "stock", "物品用途无效")
        for amount in [*x["start"].values(), *x["target"].values()]:
            number(amount, "stock", 0, 9999)

    def validate_costs(costs):
        for k, amount in costs.items():
            check(
                any(x["type"] == "supply" and "s" + str(x["id"]) == k for x in stock),
                "stock",
                "硬消耗已失效",
            )
            number(amount, "stock", 0, 9999)

    validate_costs(d.get("moveSpend", {}))
    for a in d["actions"]:
        validate_costs(a.get("spend", {}))
        check(type(a.get("interrupt", False)) is bool, "actions", "interrupt must be boolean")
        for kind, costs in a.get("fees", {}).items():
            check(
                kind
                in (
                    ["yes", "no", "hold", "finish"]
                    if a["kind"] == "ask"
                    else ["take", "pass"]
                    if a["kind"] == "deal"
                    else []
                ),
                "actions",
                "消耗阶段已失效",
            )
            validate_costs(costs)
        if a.get("trace") or a.get("hold"):
            check(
                (not a.get("hold") or a["kind"] == "ask")
                and (
                    not a.get("trace")
                    or not a["public"]
                    and (a["kind"] == "ask" or a["kind"] == "task" and a.get("directed"))
                ),
                "actions",
                "只见往来限私下请求或私下定向行动，待确认限请求",
            )
            number(a.get("holdSteps", 1), "actions", 1, 6)
    from ._history import reveal

    reveal(d, by_id, people)
    validate_rules(d, by_id)
    if "organization" in d:
        _organization(d, by_id, people)
    from ._utility import validate_preferences

    validate_preferences(d, by_id, {axis["id"] for axis in d.get("relations", [])})

    def visit(key, stack, at):
        check(key not in stack, at, "协作或个人前置形成循环，请解除其中一项")
        if key not in by_id or key in visited:
            return
        row = by_id[key]
        for parent in [
            row.get("requires", -1),
            *(x["action"] for x in row.get("needs", []) + row.get("sellerNeeds", [])),
        ]:
            if parent != -1:
                visit(parent, stack | {key}, at)
        visited.add(key)

    for i, p in enumerate(d["people"]):
        goal = p.get("mission", -1)
        check(type(goal) is int, f"people.{i}.mission", "个人目标编号不是有效整数")
        if goal != -1:
            check(
                goal in by_id
                and by_id[goal]["kind"] != "pledge"
                and p["id"] in (by_id[goal]["owners"] or people),
                f"people.{i}.mission",
                "本人无法发起目标行动，请修改目标或发起范围",
            )

    def require_owner(ref, owners, at):
        src = by_id.get(ref)
        check(
            src and src["kind"] != "pledge" and set(owners).issubset(src["owners"] or people),
            at,
            "本人完成条件引用了无权发起的行动，请核对双方发起范围",
        )

    for i, p in enumerate(d["people"]):
        for rule in p.get("rules", []):
            if rule["when"] in ("done", "attempted"):
                require_owner(rule["event"], [p["id"]], f"people.{i}.rules")
            for c in rule.get("checks", []):
                if c["kind"] == "agreement":
                    check(c["peer"] in people and involves(by_id.get(c["ref"]), p["id"], c["peer"]),
                          f"people.{i}.rules", "expected an agreement involving this seat and peer")
                if c["kind"] in ("done", "ack"):
                    require_owner(c["ref"], [p["id"]], f"people.{i}.rules")
    visited = set()
    for i, a in enumerate(d["actions"]):
        at = f"actions.{i}."
        check(
            type(a.get("anyCheck", False)) is bool and type(a.get("directed", False)) is bool,
            at + "name",
            "请检查条件模式",
        )
        if "authorizations" in a:
            rows = a["authorizations"]
            check(a["kind"] == "task" and type(rows) is list and 1 <= len(rows) <= 12,
                  at + "authorizations", "expected task and up to twelve bilateral grants")
            for row in rows:
                check(type(row) is dict and set(row) == {"action", "peer"}
                      and type(row["action"]) is int and type(row["peer"]) is int,
                      at + "authorizations", "expected action and peer ids")
                grant = by_id.get(row["action"], {})
                peer = row["peer"]
                check(peer in people and all(involves(grant, owner, peer)
                                             for owner in a["owners"] or people),
                      at + "authorizations", "grant must involve each task owner")
        if "agreement" in a:
            cfg = a["agreement"]
            check(type(cfg) is dict and set(cfg) == {"cancelCost"} and "id" in a
                  and a["kind"] == "ask" and not any(a.get(k) for k in
                  ("public", "gain", "reward", "follow", "hold", "changes")),
                  at + "agreement", "expected private ask instance without rewards, hold or changes")
            number(cfg["cancelCost"], at + "agreement.cancelCost")
        if "semantics" in a:
            values = a["semantics"]
            check(a["kind"] in ("task", "ask") and type(values) is dict and 1 <= len(values) <= 8
                  and all(type(k) is str and k.isidentifier() and len(k) <= 32 and
                          type(v) is str and 1 <= len(v) <= 64 for k, v in values.items()),
                  at + "semantics", "expected up to eight named short strings")
        if "sizes" in a or a.get("directed"):
            sizes = a.get("sizes", [1])
            check(
                a["kind"] == "task"
                and 1 <= len(sizes) <= 6
                and all(type(q) is int and 1 <= q <= 99 for q in sizes)
                and len(set(sizes)) == len(sizes),
                at + "name",
                "普通行动可选 1 至 6 个不同数量，每档 1 至 99",
            )
            if a.get("directed"):
                check(
                    all(set(a["targets"] or people) - {n} for n in a["owners"] or people),
                    at + "name",
                    "每位发起者需有一个本人以外的目标",
                )
        if "every" in a:
            check(a["kind"] in ("task", "ask"), at + "name", "只有独立行动和求助可设置周期")
            number(a["every"], at + "every", 1, 9999)
        # Legacy "requires" may be attached to a shared action. The original
        # target must exist, and at least one initiator must own both actions.
        # visit() and the owner intersection below validate this separately.
        for c in a.get("checks", []) + list(leaves(a.get("condition"))):
            if c["kind"] == "done":
                require_owner(c["ref"], a["owners"] or people, at + "name")
        if "condition" in a:
            check(
                a["kind"] in ("task", "ask") and a["condition"] and not a.get("checks"),
                at + "name",
                "请选择一组行动条件",
            )
            for leaf in leaves(a["condition"]):
                check(
                    leaf["kind"] not in ("here", "energy"), at + "name", "同场和硬预算在行动卡单独设置"
                )
                predicates(d, [leaf], at + "name")
        if "process" in a:
            proc = a["process"]
            check(
                a["kind"] == "task" and not a.get("directed") and not a.get("sizes"),
                at + "name",
                "到期复查限非定向单份行动。请分开设置发送与后续处理。",
            )
            number(proc["duration"], at + "name", 1, 9999)
            check(type(proc["cancel"]) is bool, at + "name", "请选择是否允许取消")
            for field in ("failure", "cancelGain", "minimum"):
                number(proc[field], at + "name", -9999, 9999)
            check(
                proc["meter"] == -1 or any(x["id"] == proc["meter"] for x in d.get("meters", [])),
                at + "name",
                "请重新选择复查数值",
            )
        if a.get("checks"):
            check(a["kind"] in ("task", "ask"), at + "name", "此类行动不支持额外门禁")
            predicates(d, a["checks"], at + "name", any_mode=a.get("anyCheck"))
        if "hiddenEnv" in a:
            check(
                type(a["hiddenEnv"]) is int
                and a["hiddenEnv"] in {x["id"] for x in d.get("environment", [])}
                and a["kind"] == "task"
                and not a.get("process")
                and a.get("hiddenBy", -1) == -1,
                at + "hiddenEnv",
                "expected known environment and immediate task without hiddenBy",
            )
        if a.get("hiddenBy", -1) != -1:
            check(
                a["kind"] == "task" and a["hiddenBy"] in people, at + "name", "请重新选择决定结果的实体"
            )
        number(a.get("deadline", 0), at + "deadline", 0, d["rounds"])
        for dep in a.get("needs", []) + a.get("sellerNeeds", []):
            src = by_id.get(dep["action"])
            check(src and src["public"], at + "needs", "协作只能引用公开行动，请移除缺失或私密的前置")
            check(
                dep["person"] in (src["owners"] or people),
                at + "needs",
                "负责前置的角色已不在发起范围，请重新选择",
            )
        visit(a.get("id", i), set(), at + "needs")
        seen = {a.get("id", i)}
        parent = a.get("requires", -1)
        while parent != -1:
            check(
                parent in by_id and by_id[parent]["kind"] != "pledge" and parent not in seen,
                at + "requires",
                "前置行动不存在或形成了循环，请重新选择",
            )
            seen.add(parent)
            check(
                bool(set(a["owners"] or people) & set(by_id[parent]["owners"] or people)),
                at + "requires",
                "两项行动没有共同发起人，请调整角色范围",
            )
            parent = by_id[parent].get("requires", -1)
        check(type(a.get("once", False)) is bool, at + "once", "请选择能否重复完成")
        if a["kind"] in ("deal", "pledge"):
            check("id" in a, at + "id", "missing action ID")
        check(a["kind"] in KINDS, at + "kind", "未知行动类型")
        check(a["place"] == -1 or a["place"] in locations, at + "place", "请重新选择地点")
        for key in ("public", "near", "follow"):
            check(type(a[key]) is bool, at + key, "请选择是否启用")
        for change in a.get("changes", []):
            tags = (
                ["task"]
                if a["kind"] == "task"
                else ["ask", "yes", "no"] + (["finish"] if a["follow"] else [])
                if a["kind"] == "ask"
                else []
            )
            check(
                change["on"] in tags
                and change["who"]
                in (["self", "peer"] if a.get("directed") or a["kind"] == "ask" else ["self"]),
                at + "name",
                "变化的时机或接收者无效，请检查行动方式",
            )
            check(
                change["meter"] in [x["id"] for x in d.get("meters", [])],
                at + "name",
                "请重新选择个人数值",
            )
            number(change["delta"], at + "name", -9999, 9999)
        number(a["cost"], at + "cost")
        number(a["gain"], at + "gain")
        if a["kind"] == "pledge":
            o = a["pledge"]
            check(
                o["from"] in people and o["to"] in people and o["from"] != o["to"],
                at + "pledge.from",
                "请指定不同的申请方与提供方",
            )
            check(
                o["asset"] in [x["id"] for x in stock if x["type"] == "goods"],
                at + "pledge.asset",
                "需要已配置的可转交物品",
            )
            check(
                not (
                    a["public"]
                    or a.get("requires", -1) != -1
                    or a.get("needs")
                    or a.get("spend")
                    or a["gain"]
                    or a["reward"]
                    or a["owners"]
                    or a["targets"]
                    or a["place"] != -1
                    or a["near"]
                    or a.get("deadline")
                ),
                at + "name",
                "授权使用独立双方、金额和期限，请勿叠加普通行动条件",
            )
            for k in ("amount", "term", "reply", "wait"):
                number(o[k], at + "pledge." + k, 1, 9999)
            number(o["priority"], at + "pledge.priority")
            check(o["wait"] <= o["reply"], at + "pledge.wait", "提醒时限不能晚于答复期限")
        if a["kind"] == "deal":
            o = a["offer"]
            goods = [x["id"] for x in stock if x["type"] == "goods"]
            check(
                o.get("acceptPlace", -1) in locations | {-1},
                at + "offer.acceptPlace",
                "请重新选择接受地点",
            )
            check(o["seller"] in people, at + "offer.seller", "请指定持有人")
            check(
                o["preferred"] == -1 or o["preferred"] in a["owners"],
                at + "offer.preferred",
                "优先人须在接收范围内",
            )
            check(o["give"] in goods, at + "offer.give", "请指定交出的物品")
            check(
                o["get"] == -1 or (o["get"] in goods and o["get"] != o["give"]),
                at + "offer.get",
                "请选择另一种回报或无偿赠与",
            )
            number(o["amount"], at + "offer.amount", 1, 9999)
            number(o["price"], at + "offer.price", 1, 9999)
            number(a["price"], at + "price")
            check(a["once"] and not a["public"], at + "name", "交易限各接收人一次，交割仅双方可见")
        if a["kind"] == "ask":
            for key in ("reward", "price"):
                number(a[key], at + key)
            for owner in a["owners"] or people:
                check(
                    set(a["targets"] or people) - {owner},
                    at + "targets",
                    "每位发起人至少需要一位不同的对象",
                )
    if "bindingMode" in d:
        check(d["bindingMode"] == "bounded", "bindingMode", "expected bounded")
    if "channels" in d:
        from ._channels import profiles

        profiles(d)
    # Count pair instances separately from concrete definitions. Pair families
    # already have a native prototype/seat/fanout proof in sandbox.enforce_shape.
    if d.get("bindingMode") or any(len(d[k]) > v for k, v in BASE.items()):
        work = 0
        for i, a in enumerate(d["actions"]):
            owners = a["owners"] or people
            if a["kind"] == "pledge":
                work += 6 + int(a["pledge"]["claim"])
            elif a["kind"] == "deal":
                work += 1 + 2 * len(owners)
            else:
                count = max(1, len(a.get("checks", []))) if a.get("anyCheck") else 1
                for owner in owners:
                    peers = len(set(a["targets"] or people) - {owner})
                    if a["kind"] == "ask":
                        if "agreement" in a:
                            targets = set(a["targets"] or people)
                            reverse = len((targets - {owner}) & set(owners)) if owner in targets else 0
                            work += 2 * peers - reverse
                        work += peers * (count + 2 + int(a["follow"]) + 3 * bool(a.get("hold")))
                        if "agreement" in a:
                            # The reverse pair reuses the same cancellation IDs.
                            work += 2 * sum(
                                peer != owner and (owner < peer or peer not in owners
                                                  or owner not in (a["targets"] or people))
                                for peer in (a["targets"] or people)
                            )
                    else:
                        work += count * len(a.get("sizes", [1])) * (peers if a.get("directed") else 1)
                        work += bool(a.get("process", {}).get("cancel"))
            check(work <= 64 * 12, f"actions.{i}", "expanded actions exceed 64 per seat workspace")
    from ._arbitration import tickets

    tickets(d)
    from ._history import rule_work

    rule_work(d)
    return d


def signal_scope(a, kind, scope, at):
    possible = {
        "ask": {"ask", "yes", "no"},
        "task": {"task"},
        "deal": {"offer", "take", "pass"},
        "pledge": {"loan"},
    }.get(a["kind"], set())
    if a["kind"] == "ask":
        if "agreement" in a:
            possible.add("dissolve")
        if a.get("follow"):
            possible.add("finish")
        if a.get("hold"):
            possible.add("hold")
    check(kind in possible and scope in ("direct", "seen"), at, "须引用可送达的信号及有效范围")
    if kind == "task" and not a.get("directed"):
        check(a.get("public") and scope == "seen", at, "非定向行动须公开且按已见事件记录")
    if kind == "offer":
        check(scope == "seen", at, "群体报价须按已见事件记录")


def _relations(d, by_id):
    axes = d.get("relations", [])
    check(type(axes) is list and len(axes) <= 16, "relations", "最多 16 项关系记录")
    known = set()
    for i, axis in enumerate(axes):
        path = f"relations.{i}"
        check(
            type(axis) is dict and axis.keys() <= {"id", "name", "start", "events"}, path, "关系字段无效"
        )
        rid = axis.get("id")
        check(type(rid) is int and 0 <= rid < 1000000 and rid not in known, path, "关系编号无效或重复")
        known.add(rid)
        start = axis.get("start", 0)
        check(type(start) is int and -9999 <= start <= 9999, path, "关系初值无效")
        events = axis.get("events")
        check(type(events) is list and 1 <= len(events) <= 32, path, "请定义 1 到 32 条可见事件")
        seen = set()
        for j, e in enumerate(events):
            at = f"{path}.events.{j}"
            check(
                type(e) is dict and e.keys() <= {"action", "kind", "delta", "scope"}, at, "事件字段无效"
            )
            ref, kind, delta, scope = (
                e.get("action"),
                e.get("kind"),
                e.get("delta"),
                e.get("scope", "direct"),
            )
            check(type(ref) is int and ref in by_id and type(kind) is str, at, "来源行动无效")
            a = by_id[ref]
            signal_scope(a, kind, scope, at)
            check(type(delta) is int and -9999 <= delta <= 9999, at, "关系增量无效")
            check((ref, kind) not in seen, at, "同一关系不可重复计算同一事件")
            seen.add((ref, kind))
    return known


def _rank(r, by_id, known, valid, owner):
    rank = r["rank"]
    valid(
        type(rank) is dict
        and {"relation", "order"} <= rank.keys() <= {"relation", "order", "at_least", "below"}
        and type(rank["relation"]) is int
        and rank["relation"] in known
        and rank["order"] in ("min", "max"),
        "关系排序无效",
    )
    valid(
        all(
            type(rank[k]) is int and abs(rank[k]) <= 2**53 - 1
            for k in ("at_least", "below")
            if k in rank
        )
        and not ("at_least" in rank and "below" in rank and rank["at_least"] >= rank["below"]),
        "关系筛选需要有效整数区间",
    )
    valid(r["peer"] == -1 and _has_peer(r, by_id, owner), "关系排序须选择可变对象，普通行动须定向")


def _organization(d, actions, people):
    """Prove every gate is locally visible and every update has a single writer."""
    def valid(ok, message):
        check(ok, "organization", message)

    org = d["organization"]
    valid(type(org) is dict and set(org) == {"bindings", "rules"}, "expected bindings and rules")
    valid(d.get("slots", 1) == 1, "organization requires one slot")
    bindings, rules = org["bindings"], org["rules"]
    valid(type(bindings) is list and 1 <= len(bindings) <= 64, "expected 1..64 bindings")
    valid(type(rules) is list and 1 <= len(rules) <= len(actions), "invalid rule count")
    readers, writers = {}, {}
    for row in bindings:
        valid(type(row) is dict and set(row) == {"id", "person", "writer", "active"},
              "invalid binding")
        key = row["id"]
        valid(type(key) is int and 0 <= key < 1000000 and key not in readers, "invalid binding id")
        valid(type(row["active"]) is bool, "expected boolean active")
        valid(all(type(row[k]) is int and row[k] in people for k in ("person", "writer")),
              "unknown binding participant")
        readers[key] = {row["person"], row["writer"]}
        writers[key] = row["writer"]

    seen = set()
    ops = ("require", "forbid", "grant", "revoke")
    for row in rules:
        valid(type(row) is dict and {"action"} < row.keys() <= {"action", *ops}, "invalid rule")
        key = row["action"]
        valid(type(key) is int and key in actions and key not in seen, "unknown or duplicate action")
        seen.add(key)
        action = actions[key]
        valid(action["kind"] == "task" and len(action["owners"]) == 1
              and not action.get("process") and "hiddenEnv" not in action
              and action.get("hiddenBy", -1) == -1, "expected single-owner immediate task")
        owner = action["owners"][0]
        for op in ops:
            refs = row.get(op, [])
            valid(type(refs) is list and len(refs) <= len(bindings)
                  and all(type(r) is int and r in readers for r in refs)
                  and len(set(refs)) == len(refs), "invalid binding references")
            for ref in refs:
                if op in ("require", "forbid"):
                    valid(owner in readers[ref], "hidden binding gate")
                else:
                    valid(owner == writers[ref], "unauthorized writer")
        valid(any(row.get(op) for op in ops), "empty rule")
        for left, right in (("require", "forbid"), ("grant", "revoke")):
            valid(not set(row.get(left, [])).intersection(row.get(right, [])), "conflicting rule")
