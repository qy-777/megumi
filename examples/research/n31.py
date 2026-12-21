"""Selected N31 protocols. Public data and attribution in README.md."""
from fractions import Fraction as F
from functools import lru_cache
from itertools import product
import json
from math import prod
from pathlib import Path
from random import Random

from megumi.organization import compile_structure

INPUTS = ["inputs.json"]
P = {k: F(v) for k, v in json.loads(Path(__file__).with_name(INPUTS[0]).read_bytes()).items()}
if P["rho"] or P["e"] or P["edge"] or P["cap"] != 1:
    raise ValueError("this example assumes independent errors, free perfect links and one base slot")
ERROR = [P["m"] + (1 - 2 * P["m"]) * P[f"e{i}"] for i in range(3)]
COMMAND_FEE = F("0")
CASES = ["ask", "conditional", "fixed", "command", "parallel", "adaptive"]


def fees(case, reports):
    fixed = P["w1"]
    if case in ("fixed", "command", "parallel", "adaptive"):
        fixed += P["w0"] + P["wage"]  # specialist or extra slot
    return fixed + reports * P["q"] + (COMMAND_FEE if case == "command" else 0)


@lru_cache(None)
def organization(case):
    links = {"ask": ["bl"], "conditional": ["lb", "bl"], "fixed": ["as", "bs", "sl"],
             "command": ["as", "bs", "ls", "sl"], "parallel": ["al", "bl"], "adaptive": ["al", "lb", "bl"]}[case]
    seats = list("abls")  # keep actor coordinates fixed, unused seats can only idle
    base = {
        "rounds": 4 if case == "adaptive" else 3,  # explicit request after the first reply
        "actors": {role: {"budget": {"slot": 2}} for role in seats},
        "actions": [{"id": f"bit{i}", "signal": i, "cost": {"slot": 1}} for i in (0, 1)]
                   + [{"id": name, "cost": {"slot": 1}} for name in ("yes", "no")]
                   + [{"id": "idle", "idle": True, "cost": {"slot": 0}}],
        "edges": [{"source": u, "target": v, "detection": 1} for u, v in links],
        "noise": [1, 1, 1],
        "controls": {"visibility": 1, "verification": 0, "audit": 0},
    }
    spec = {
        "bindings": {role: [role] for role in seats} | {"all": seats, "send": sorted({u for u, v in links})},
        "grants": {"all": ["idle"], "send": ["bit0", "bit1"], "l": ["yes", "no"]},
        "networks": {"mail": [{"source": u, "target": v} for u, v in links]},
        "routes": {f"bit{i}": {"network": "mail"} for i in (0, 1)},
    }
    return compile_structure(base, spec)[0]


def received(view, names):
    # These worlds have one perfect bit per sender, no repeats.
    events = view["info"]["events"]
    bits = {"abls"[e["sender"]]: e["symbol"] for e in events}
    if len(events) != len(names) or set(bits) != set(names) or any(b not in (0, 1) for b in bits.values()):
        raise ValueError(f"expected one visible bit each from {names!r}, got {bits}")
    return bits


def report(case, name, bit):
    def decide(view):
        if case in ("conditional", "adaptive") and name == "b":
            request_time = 2 if case == "adaptive" else 1
            if view["step"] == request_time and view["info"]["events"] and received(view, "l")["l"]:
                return [f"bit{bit}"]
        elif view["step"] == 0 and (name == "b" or case not in ("ask", "conditional")):
            return [f"bit{bit}"]
        return ["idle"]
    return decide


def specialist(case):
    def decide(view):
        if view["step"] != 1 or case not in ("fixed", "command"):
            return ["idle"]
        bits = received(view, "abl" if case == "command" else "ab")
        rule = max if bits.get("l", 1) else min
        return [f"bit{rule(bits['a'], bits['b'])}"]
    return decide


def leader(case, bit):
    def decide(view):
        if view["step"] == 0:
            if case == "command" or (case == "conditional" and bit):
                return [f"bit{bit}"]
        if case == "adaptive":
            if view["step"] == 1 and received(view, "a")["a"] != bit:
                return ["bit1"]
            if view["step"] == 3:
                evidence = view["info"]["events"]
                bits = received(view, "ab" if len(evidence) == 2 else "a")
                approve = bit if bits["a"] == bit else bits["b"]
                return ["yes" if approve else "no"]
            return ["idle"]
        if view["step"] != 2:
            return ["idle"]
        if case == "parallel":
            approve = bit + sum(received(view, "ab").values()) >= 2
        elif case in ("fixed", "command"):
            approve = received(view, "s")["s"] and (case == "command" or bit)
        elif case == "conditional" and not bit:
            received(view, "")
            approve = False
        else:
            approve = received(view, "b")["b"] and bit
        return ["yes" if approve else "no"]
    return decide


def validate_protocol(case, bits, history):
    """Study-specific audit of settled reports, separate from all policy functions."""
    a, b, leader_bit = bits
    expected = {
        "ask": ["bl", "", ""],
        "conditional": ["lb", "bl", ""] if leader_bit else ["", "", ""],
        "fixed": ["as bs", "sl", ""],
        "command": ["as bs ls", "sl", ""],
        "parallel": ["al bl", "", ""],
        "adaptive": ["al", "lb", "bl", ""] if a != leader_bit else ["al", "", "", ""],
    }[case]
    capacity = 2 if case in ("parallel", "adaptive") else 1
    roles = "abls"
    visible = [[(roles[u] + roles[v], value)
                for (u, v, _), value in step.event_observations.items() if value != "∅"]
               for step in history]
    replies = [(t, edge) for t, events in enumerate(visible) for edge, value in events if edge[1] == "l"]
    if len(replies) > capacity:
        raise ValueError(f"{case} leader capacity={capacity}, received (step, link)={replies}; "
                         "remove extra reports or declare a different protocol")
    for step, events, allowed in zip(history, visible, expected, strict=True):
        if sorted(edge for edge, _ in events) != sorted(allowed.split()):
            raise ValueError(f"{case} step={step.t} expected links={allowed!r}, got {events}; "
                             "check request timing and routing")
        sends = {edge[0]: value for edge, value in events}
        for i, role in enumerate(roles):
            if role == "l" and step.t == len(expected) - 1:
                continue  # verdict is checked by score
            required = "idle"
            if role in sends:
                bit = sends[role]
                if role in "ab":
                    bit = bits[i]
                elif role == "l":
                    bit = leader_bit if case == "command" else 1
                required = f"bit{bit}"
                if bit != sends[role]:
                    raise ValueError(f"{case} step={step.t} role={role} expected honest bit {bit}")
            if step.actions[i] != required:
                raise ValueError(f"{case} step={step.t} role={role} expected {required}, got {step.actions[i]}")


def profile(case, truth, bits):
    policies = {"a": report(case, "a", bits[0]), "b": report(case, "b", bits[1]),
                "l": leader(case, bits[2]), "s": specialist(case)}

    def score(history):
        validate_protocol(case, bits, history)
        verdict = history[-1].actions[2]
        if verdict not in ("yes", "no"):
            raise ValueError("missing verdict")
        reports = sum(step.actions[i] in ("bit0", "bit1") for step in history for i in (0, 1))
        correct = int((verdict == "yes") == truth)
        return dict(truth=truth, bits=list(bits), verdict=verdict, reports=reports,
                    correct=correct, net=float(correct - fees(case, reports)))

    return organization(case), policies, score


def build(case, seed):
    rng = Random(seed)  # exogenous study draws, separate from engine coordinates
    truth = int(rng.random() < P["p"])
    bits = [truth ^ int(rng.random() < rate) for rate in ERROR]
    return profile(case, truth, bits)


def exact(case, trial=None):
    """Enumerate the finite distribution independently of the simulated signals."""
    accuracy = count = F(0)
    for truth, a, b, l in product(range(2), repeat=4):
        bits = [a, b, l]
        weight = (P["p"] if truth else 1 - P["p"]) * prod(
            rate if x != truth else 1 - rate for x, rate in zip(bits, ERROR))
        if case in ("ask", "conditional"):
            yes, n = l and b, (1 if case == "ask" else l)
        elif case == "fixed":
            yes, n = l and (a or b), 2
        else:
            yes = a + b + l >= 2
            n = 1 + (a != l) if case == "adaptive" else 2
        if trial:
            row = trial(lambda c, seed: profile(c, truth, bits), case, 0)["metrics"]
            if (row["verdict"] == "yes", row["reports"]) != (bool(yes), n):
                raise ValueError((case, truth, bits, row))
        accuracy += weight * (yes == truth)
        count += weight * n
    return accuracy, count, accuracy - fees(case, count)


if __name__ == "__main__":
    import runpy
    import sys
    trial = runpy.run_path(sys.argv[1])["trial"] if len(sys.argv) > 1 else None
    print("Exact fixed policies", "with SDK path checks" if trial else "without simulation")
    print("case accuracy reports net")
    for case in CASES:
        print(case, *(f"{float(x):.9f}" for x in exact(case, trial)))
