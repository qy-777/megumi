"""Additive WorldKit authoring syntax, with a single canonical balance."""
from copy import deepcopy
from ._compile import _compile_world
from dataclasses import replace
from ._validation import _checked, check


@_checked
def compile_resources(document):
    """Compile explicit resource usages to the existing WorldKit stock contract."""
    return _resources(document)


def _resources(document, institution=None):
    check(type(document) is dict, "document", "expected a world object")
    d = deepcopy(document)
    if d.get("format") == "megumi-resources/1":
        d["format"] = "megumi-lab-creator/2"
    elif "resources" in d or "relayActions" in d or any(
            "assetFee" in a for a in d.get("actions", [])):
        check(False, "format", "expected megumi-resources/1")
    if "resources" in d:
        names = {"r"+str(person["id"]) for person in d["people"]}
        resources = d.pop("resources")
        check("stock" not in d and type(resources) is list and len(resources) <= 6,
              "resources", "use a single declaration list, at most six entries")
        stock = []
        for item in resources:
            check(type(item) is dict and set(item) == {"id", "usage", "start", "target"}
                  and item["usage"] in ("asset", "budget")
                  and all(type(item[k]) is dict for k in ("start", "target")),
                  "resources", "expected id, usage (asset/budget), start and target")
            check(type(item["id"]) is int and all(
                set(item[k]) <= names and all(type(x) is int and 0 <= x <= 9999
                                              for x in item[k].values())
                for k in ("start", "target")), "resources", "unknown seat or invalid quantity")
            stock.append(dict(id=item["id"], start=item["start"], target=item["target"],
                              type="goods" if item["usage"] == "asset" else "supply"))
        d["stock"] = stock
    actions = d["actions"]
    fees = {}
    for i, a in enumerate(actions):
        if "assetFee" in a:
            check("resources" in document, "assetFee", "requires explicit resource declarations")
            fees[i] = fee_for(d, a, a.pop("assetFee"))
    relays = d.pop("relayActions", [])
    check(type(relays) is list and all(type(x) is int for x in relays)
          and len(set(relays)) == len(relays), "relayActions", "expected unique action ids")
    world, names, menu, signals = _compile_world(d, fees, institution)
    if relays:
        indices = {i for i, a in enumerate(actions)
                   if a.get("id", i) in relays and a["kind"] == "task"
                   and a.get("directed") is True and not a.get("process")}
        check(len(indices) == len(relays), "relayActions", "requires directed immediate tasks")
        allow = tuple(sorted((role, aid) for role, options in menu.items()
                             for aid, desc in options.items()
                             if desc["kind"] == "task" and desc["index"] in indices))
        world = replace(world, bindings=world.bindings.replace_meta(citation_actions=allow))
    return world, names, menu, signals


def fee_for(d, action, fee):
    field = "assetFee"
    check(type(fee) is dict and set(fee) == {"asset", "amount", "to"}
          and all(type(x) is int for x in fee.values()) and 1 <= fee["amount"] <= 9999,
          field, "expected integer asset, positive amount and payee")
    check(action["kind"] == "task" and len(action["owners"]) == 1
          and type(action["owners"][0]) is int
          and not any(action.get(k) for k in ("ownersTeam", "directed", "process", "sizes",
                                              "anyCheck", "condition", "changes", "interrupt"))
          and d.get("slots", 1) == 1 and all(a["kind"] in ("task", "deal") for a in d["actions"])
          and not any(d.get(k) for k in ("bindingMode", "organization", "phases", "bindings", "cycle", "responses", "forced")),
          field, "requires a fixed single-seat immediate task, no alternate settlement")
    owner = action["owners"][0]
    check(owner != fee["to"] and {owner, fee["to"]} <= {p["id"] for p in d["people"]}
          and any(x["type"] == "goods" and x["id"] == fee["asset"] for x in d.get("stock", [])),
          field, "requires an existing asset and distinct seats")
    action.setdefault("checks", []).append(
        dict(kind="goods", ref=fee["asset"], value=fee["amount"]))
    return owner, fee


def lower_fees(fees, menu, accounts, exchanges, gates):
    """Only one debit rule per fee source. Total supply <= 12 * 9999 per asset."""
    used = {leg["source"] for x in exchanges.values() for leg in x["legs"]}
    for index, (owner, fee) in fees.items():
        role = f"r{owner}"
        src = f"s{fee['asset']}{role}"
        dst = f"s{fee['asset']}r{fee['to']}"
        options = [aid for aid, row in menu[role].items()
                   if row["kind"] == "task" and row["index"] == index]
        check(len(options) == 1 and src in accounts and dst in accounts and src not in used,
              "assetFee", "ambiguous task or competing debit")
        aid = options[0]
        check(gates.get(aid, {}).get("at_least", {}).get(src, 0) >= fee["amount"],
              "assetFee", "asset threshold missing")
        menu[role][aid]["assetFee"] = dict(fee)
        used.add(src)
        exchanges[f"fee{index}"] = dict(consent={role: aid}, receipts=False,
            legs=[dict(source=src, target=dst, amount=fee["amount"])])
