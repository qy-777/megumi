"""Compile explicit institutions to native Runtime fields and account rules."""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json

from megumi import EvidenceHost
from megumi.schemas.institutions import Institutions
from ._resources import _resources
from ._validation import check, _checked


@_checked
def compile_institutions(document):
    """One location, immediate zero-cost tasks. Action references use author IDs."""
    d = deepcopy(document)
    check(d.get("format") == "megumi-institutions/1" and set(d) <= {
        "format","people","actions","places","rounds","travel","resources",
        "institutions","controls","claims","relayActions","channels","detection","slots"
    }, "format", "expected a bounded megumi-institutions/1 document")
    check(len(d["places"]) == 1 and d.get("slots",1) == 1 and
          all(set(p) <= {"id","start","energy","goal","chance","mode"} for p in d["people"])
          and any(r["usage"] == "asset" for r in d["resources"]),
          "people", "expected one location, fixed seats and assets")
    for a in d["actions"]:
        check(set(a) <= {"id","kind","owners","targets","place","cost","gain","public",
                         "near","follow","once","directed","trace","semantics"}
              and a["kind"] == "task" and a["cost"] == a["gain"] == 0
              and not a["once"] and not a["follow"] and not a["public"]
              and (not a.get("directed") or len(a["targets"]) == 1),
              "actions","only repeatable private zero-effect intents and directed messages")
    controls, claims = d.pop("controls", []), d.pop("claims", [])
    check(type(controls) is list and len(controls) <= 128 and type(claims) is list
          and len(claims) <= 64 and all(type(x) is str and len(x)<=64 for x in claims),
          "controls","invalid policy list or claim vocabulary")
    check(all(type(k) is str for c in controls for k in c["mapping"]),
          "controls", "mapping keys must be strings")
    digest = sha256(json.dumps(document, sort_keys=True, allow_nan=False,
                               separators=(",",":")).encode()).hexdigest()
    config = d.pop("institutions")
    d["format"] = "megumi-resources/1"
    w, names, menu, signals = _resources(d, (config,digest))
    for item in controls:
        role = item["actor"]
        for symbol, choice in item["mapping"].items():
            if choice == "idle":
                continue
            options = [key for key, desc in menu[role].items() if desc["kind"] == "task"
                       and d["actions"][desc["index"]]["id"] == choice]
            check(type(choice) is int and len(options)==1, "controls", "unknown output")
            item["mapping"][symbol] = options[0]
    EvidenceHost.validate_controls(w, controls, claims)
    meta = w.bindings.replace_meta(controls=controls, claims=claims)
    return replace(w,bindings=meta),names,menu,signals


def lower(raw, menu, d, spec):
    config,digest = spec
    rt = raw["runtime"]
    systems = rt["systems"]
    # No generic task done bits, awards or parallel settlement on this path.
    rt["effects"] = []
    lookup = {}
    for choices in menu.values():
        for key, desc in choices.items():
            if desc["kind"] == "task":
                a = d["actions"][desc["index"]]
                if not a.get("directed"):
                    lookup.setdefault(a["id"], []).append(key)
    for rule in config["rules"].values():
        action = rule["action"]
        check(type(action) is int and action in lookup, "rules","expected an undirected intent ID")
        rule["action"] = sorted(lookup[action])
    inst = Institutions.model_validate(config)
    initial = inst.initial()
    check(not initial.keys() & rt["initial_state"].keys(), "institutions","field collision")
    rt["initial_state"].update(initial)
    for key,item in inst.obligations.items():
        systems["accounts"]["escrow_"+key] = dict(owner=item.source,asset=item.asset)
    for seat,fields in rt["visible_fields"].items():
        fields.extend(sorted(k for k in initial if not k.startswith("escrow_")
                             or systems["accounts"][k]["owner"]==seat))
    systems.update(institutions=inst.model_dump(),institution_digest=digest)
