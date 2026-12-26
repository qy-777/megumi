"""Institutional rule probes drive the public schema and the real settlement pass."""
from fractions import Fraction
from types import SimpleNamespace as NS

import pytest

from megumi.runtime.institutions import settle
from megumi.runtime.settlement import apply_legs
from megumi.schemas.institutions import Institutions, MAX
from megumi.schemas.structures import Systems


NAMES = tuple(f"r{i}" for i in range(7))
PERSON = [{"person": "r1"}]
POST = {"org": "team", "post": "lead", "delegable": True}


def institution():
    org = dict(admin="r0", members=["r1", "r2", "r3"], posts={"lead": "r1"})
    ob = dict(source="r1", target="r5", amount=1, asset="s0", due=7)
    rules = dict(
        hold=dict(op="reserve", obligation="job", requires=[POST]),
        sign=dict(op="approve", obligation="job", requires=[POST, {"person": "r4"}]),
        cancel=dict(op="cancel", obligation="job", requires=[{"person": "r0"}]),
        give=dict(op="delegate", org="team", post="lead", target="r2", permission="sign"),
        revoke=dict(op="revoke", org="team", post="lead", target="r2", permission="sign"),
        change=dict(op="appoint", org="team", post="lead", target="r3"),
        restore=dict(op="appoint", org="team", post="lead", target="r1"),
        remove=dict(op="dismiss", org="team", post="lead"),
        exit=dict(op="leave", org="team", target="r1"),
        join=dict(op="join", org="team", target="r1"),
        spend=dict(op="consume", asset="s0", source="r5", amount=1, requires=[{"person": "r5"}]),
        use=dict(op="consume", asset="s0", source="r1", amount=1, requires=[{"person": "r6"}]),
    )
    return dict(organizations={"team": org}, obligations={"job": ob}, rules=rules)


class Run:
    def __init__(self, doc, value=1, horizon=9):
        doc = {**doc, "rules": {k: dict(action=[k], **v) for k, v in doc["rules"].items()}}
        self.model = model = Institutions.model_validate(doc)
        self.state = {"s0" + n: value if n == "r1" else 0 for n in NAMES}
        self.state.update(model.initial())
        model.validate_world(NAMES, {k: NAMES for k in model.rules}, horizon, self.state)
        self.sys = NS(institutions=model, fields={},
                      accounts={k: NS(asset="s0") for k in self.state
                                if k.startswith(("s0", "escrow"))})
        self.sys.check_account = lambda k, v: Systems.check_account(self.sys, k, v)
        self.t = 0

    def step(self, **plans):
        actors = [i for people in plans.values() for i in people]
        assert len(set(actors)) == len(actors)
        events = [NS(action_id=k, actor=i) for k, people in plans.items() for i in people]
        ctx = NS(t=self.t, world_state=NS(state=self.state))
        balances = {k: Fraction(self.state[k]) for k in self.sys.accounts}
        updates, rows = {}, []
        settle(self.sys, ctx, events, NAMES, balances.copy(), balances, rows, apply_legs, updates)
        self.state.update(updates)
        self.state.update(balances)
        self.t += 1
        self.rows = rows
        return {row[2]: row[3] for row in rows}


def test_replacement_delegation_and_deadline():
    run = Run(institution())
    run.step(hold=[1])
    assert run.state["s0r1"] == 0 and run.state["escrow_job"] == 1
    run.step(give=[1])
    assert run.step(revoke=[1], sign=[2])["approve"] == "missing_consent"
    assert run.step(change=[0], sign=[2, 4])["approve"] == "unauthorized"
    assert run.step(sign=[1, 4])["approve"] == "unauthorized"
    assert run.step(sign=[4, 3])["approve"] == "settled"
    run.step(restore=[0])
    assert run.step(spend=[5]) == {"pay": "settled", "consume": "insufficient"}
    assert run.state["escrow_job"] == 0 and run.state["s0r5"] == 1
    assert run.step(spend=[5]) == {"consume": "settled"}
    assert run.state["phase_job"] == 3 and run.state["s0r5"] == 0


def test_authority_is_read_from_opening():
    run = Run(institution())
    run.step(hold=[1])
    assert run.step(give=[1], sign=[2, 4])["approve"] == "unauthorized"
    assert run.step(revoke=[1], sign=[2, 4])["approve"] == "settled"
    assert run.step(cancel=[0])["cancel"] == "closed"


@pytest.mark.parametrize("path", [["exit", "join", "restore"], ["remove", "restore"],
                                  ["change", "restore"]])
def test_grants_do_not_revive(path):
    run = Run(institution())
    run.step(hold=[1])
    run.step(give=[1])
    for step in path:
        run.step(**{step: [0]})
        assert run.state["grant_sign_0_r2"] == 0
    assert run.step(sign=[2, 4])["approve"] == "unauthorized"


def test_expiry_and_disjoint_signatures():
    run = Run(institution())
    run.step(hold=[1])
    run.step(sign=[1])
    run.step(sign=[4])
    while run.t < 7:
        run.step()
    assert run.step(sign=[1, 4], use=[6]) == {
        "approve": "closed", "refund": "settled", "consume": "insufficient"}
    assert run.step(use=[6])["consume"] == "settled"


@pytest.mark.parametrize("priority,phase", [(0, 5), (1, 2)])
def test_cancel_and_approval_conflict(priority, phase):
    doc = institution()
    doc["rules"]["sign"]["priority"] = priority
    run = Run(doc)
    run.step(hold=[1])
    result = run.step(sign=[1, 4], cancel=[0], use=[6])
    assert sorted(result.values()) == ["conflict", "insufficient", "settled"]
    assert run.state["phase_job"] == phase


def test_augmenting_match_and_one_vote():
    doc = institution()
    doc["rules"]["sign"]["requires"][1] = {"person": "r1"}
    run = Run(doc)
    run.step(hold=[1])
    run.step(give=[1])
    assert run.step(sign=[1])["approve"] == "missing_consent"
    assert run.step(sign=[1, 2])["approve"] == "settled"
    assert run.rows[0][4] == ("r2", "r1")


def test_person_follows_first_holder():
    doc = institution()
    doc["rules"] = {k: doc["rules"][k] for k in ("hold", "sign", "change")}
    doc["rules"]["sign"]["requires"][0] = {"person": "r1"}
    run = Run(doc)
    run.step(hold=[1])
    run.step(change=[0])
    assert run.step(sign=[3, 4])["approve"] == "unauthorized"
    assert run.step(sign=[1, 4])["approve"] == "settled"


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("priority,extra,winner", [(0, False, 3), (1, False, 4), (0, True, 4)])
def test_atomic_transfers(reverse, priority, extra, winner):
    def leg(src, dst):
        return dict(source=f"r{src}", target=f"r{dst}", asset="s0", amount=1)

    rules = dict(alpha=dict(op="transfer", requires=PERSON, legs=[leg(1, 3)]),
                 beta=dict(op="transfer", requires=[{"person": "r2"}], priority=priority,
                           legs=[leg(1, 4)]))
    if extra:
        rules["alpha"]["legs"].append(leg(2, 6))
    run = Run(dict(rules=dict(reversed(rules.items())) if reverse else rules))
    run.step(**({"beta": [2], "alpha": [1]} if reverse else {"alpha": [1], "beta": [2]}))
    assert run.state[f"s0r{winner}"] == 1 and run.state["s0r1"] == 0
    assert run.rows[int(extra)][-1] == (("s0r1", f"s0r{winner}", 1),)
    assert run.rows[int(not extra)][-1] == ()


def test_production_limit_and_opening_funds():
    rules = {"make": dict(op="produce", requires=PERSON, asset="s0", target="r1", amount=1),
             "use": institution()["rules"]["use"]}
    run = Run(dict(rules=rules), value=0)
    assert run.step(make=[1], use=[6]) == {"produce": "settled", "consume": "insufficient"}
    assert run.step(use=[6])["consume"] == "settled"
    assert run.state["s0r1"] == 0
    Run(dict(rules=rules), value=MAX-9)
    with pytest.raises(ValueError, match="production exceeds"):
        Run(dict(rules=rules), value=MAX-8)

def test_one_governance_change_and_mandatory_expiry():
    run = Run(institution(), horizon=8)
    run.step(hold=[1])
    assert run.step(give=[1], change=[0]) == {"appoint": "settled", "delegate": "conflict"}
    assert run.state["grant_sign_0_r2"] == 0
    while run.t < 7:
        run.step()
    assert run.step() == {"refund": "settled"}
    assert run.state["s0r1"] == 1


def test_unreachable_and_ambiguous_declarations():
    doc = institution()
    doc["rules"]["sign"]["requires"] = [{"person": "r1"}, {"person": "r1"}]
    with pytest.raises(ValueError, match="distinct potential"):
        Run(doc)
    with pytest.raises(ValueError, match="outside horizon"):
        Run(institution(), horizon=7)
    doc = institution()
    doc["rules"]["give"]["permission"] = "cancel"
    with pytest.raises(ValueError, match="delegated permission"):
        Run(doc)
    with pytest.raises(ValueError, match="repeated institutional"):
        Institutions(rules={k: dict(action=["same"], op="consume", requires=PERSON,
                                    asset="s0", amount=1, source="r1")
                            for k in ("one", "two")}).validate_world(
                                NAMES, {"same": NAMES}, 9, {"s0" + n: 0 for n in NAMES})
