import json
import httpx
import pytest
from megumi import World, HumanSeat, LLMSeat, history_fingerprint


def test_private_quota():
    for n in [1, 490]:
        w = World.from_yaml("""rounds: 1
actors:
  a: {budget: 3}
  b: {budget: 3}
  c: {budget: 3}
edges: [{source: c, target: a, detection: 1, disclosure: 1}]
runtime:
  dialogue: true
  calls: 2
  tokens: 1600
  phases: [{id: start, active: [c]}, {id: decide, active: [a,b]}]
""")
        calls = []

        def respond(req):
            x = json.loads(json.loads(req.content)["messages"][-1]["content"])[
                "private"
            ]
            calls.append(x["actor"])
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": json.dumps(
                                    dict(actions=["idle"], rationale="ok")
                                )
                            }
                        }
                    ]
                },
            )

        seats = {k: LLMSeat(httpx.MockTransport(respond)) for k in "ab"}
        s = w.session(7, seats={**seats, "c": HumanSeat()})
        list(s.events(actions={2: ["send"]}, texts={2: "x" * n}))
        v = w.observe(s, "b")
        if n == 1:
            base = v
        list(s.events(auto=True))
        assert v == base and 1 in calls and s.line.history[-1].actions[1] == "idle"


def test_collision():
    with pytest.raises(ValueError, match="actors.b.actions"):
        World.from_yaml("""rounds: 1
actors:
  a: {budget: {x: 1}, actions: [{id: go, cost: {x: 1}}]}
  b: {budget: {x: 1}, actions: [{id: go, cost: {x: 2}}]}
actions: [{id: idle, cost: {x: 0}}]
""")


@pytest.mark.parametrize("at", range(3))
def test_inherit(at):
    w = World.load("examples/minimal.yaml")
    s = w.session(0)
    list(s.events(auto=True))
    d = w.export(s).to_dict()
    v1 = {
        k: d[k]
        for k in (
            "world_id",
            "config_hash",
            "master_seed",
            "episode_id",
            "actions",
            "interventions",
        )
    }
    d["interventions"] = v1["interventions"] = [
        dict(op="clamp_budget", actor=0, amount=0, scope=dict(t_from=1, t_to=2))
    ]
    d["fingerprint"] = history_fingerprint(w.replay(v1))
    r = w.resume(d, at)
    r = r.checkpoint(w.id, w.config_hash).restore(
        r.seats, bindings=w.bindings, config_hash=w.config_hash
    )
    list(r.events(auto=True))
    e = w.export(r)
    assert list(e.interventions) == d["interventions"]
    assert history_fingerprint(w.replay(e)) == d["fingerprint"]


@pytest.mark.parametrize("compact", [True, False])
def test_required(compact):
    w = World.from_yaml(
        json.dumps(
            dict(
                rounds=1,
                actors=dict(a=dict(budget=0, require_action=True, actions=["go"])),
                actions=[dict(id="go", signal=0, cost=[0, 0], max_per_step=2)],
                runtime=dict(compact_plans=compact),
            )
        )
    )
    s = w.session(1, seats={"a": HumanSeat()})
    assert w.observe(s, "a").legal == ["go"]
    list(s.events(actions={0: ["go", "go"]}))
    assert w.replay(w.export(s))[0].costs[0].values == (0, 0)


def test_private_checkpoint():
    from megumi.runtime.inspection import projection

    w = World.from_yaml("""rounds: 2
actors:
  a: {budget: 3}
  b: {budget: 0, hidden_objectives: [{id: g, prompt: private-goal}]}
edges: [{source: a, target: b, detection: 1, disclosure: 1}]
runtime: {dialogue: true}
""")
    s = w.session(7, seats={"a": HumanSeat()})
    list(
        s.events(
            actions={0: ["send"]},
            texts={0: "private-text"},
            credentials={0: {"api_key": "secret-key"}},
        )
    )
    before = w.observe(s, "b")
    assert before.info.messages[0]["text"] == "private-text"
    assert (
        projection(s, 1)["info"]["private_goal"]
        == before.info.private_goal
        == "private-goal"
    )
    assert w.observe(s, "a").info.private_goal is None
    cp = s.checkpoint(w.id, w.config_hash)
    assert "secret-key" not in cp.model_dump_json()
    r = w.restore(json.loads(cp.model_dump_json()))
    assert w.observe(r, "b") == before
    assert w.capabilities()["projection"] == "standard"
    assert "private-" not in json.dumps(w.capabilities())
    list(r.events(auto=True))
    public = w.export(r).to_json()
    assert all(
        word not in public for word in ("secret-key", "private-text", "private-goal")
    )
    assert w.observe(w.resume(public, 1), "b").info.messages[0]["text"] is None


@pytest.mark.parametrize("names", ["ab", "ba"])
def test_retry_quota(names):
    w = World.from_yaml(
        json.dumps(
            dict(
                rounds=2,
                actors={k: dict(budget=2) for k in names},
                runtime=dict(calls=5, tokens=20000),
            )
        )
    )
    calls = []

    def respond(req):
        i = json.loads(json.loads(req.content)["messages"][-1]["content"])["private"][
            "actor"
        ]
        calls.append(names[i])
        action = "bad" if names[i] == "a" else "idle"
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                dict(actions=[action], rationale="ok")
                            )
                        }
                    }
                ]
            },
        )

    seats = {k: LLMSeat(httpx.MockTransport(respond)) for k in names}
    s = w.session(9, seats=seats)
    list(s.events())
    assert calls.count("a") == 2 and calls.count("b") == 1
    cp = s.checkpoint(w.id, w.config_hash)
    r = w.restore(json.loads(cp.model_dump_json()), seats=seats)
    list(r.events(auto=True))
    assert calls.count("a") == calls.count("b") == 2
    assert r.budget.requests == 4 and r.budget.calls == 1
    assert sum(q.tokens for q in r.seat_limits.values()) == r.budget.tokens


def test_limits():
    from megumi.kernel.plans import PlanSpace

    doc = dict(
        rounds=1,
        actors=dict(a=dict(budget={"x": 1}, require_action=True)),
        actions=[
            dict(id="go", cost={"x": 0}, max_per_step=2),
            dict(id="pay", cost={"x": 1}),
        ],
    )

    def observe(compact):
        w = World.from_yaml(json.dumps(dict(doc, runtime=dict(compact_plans=compact))))
        return w.observe(w.session(0), "a")

    space = PlanSpace.restore(observe(True).space)
    assert list(space) == list(map(tuple, observe(False).plans))
    assert len(space) == 5 and ("go", "go", "go") not in space
    for index, row in enumerate(space):
        assert space.rank(row) == index
    doc["actions"].pop(0)
    doc["actors"]["a"]["budget"]["x"] = 0
    with pytest.raises(ValueError, match="no feasible required"):
        observe(False)


def test_conflicting_signal():
    with pytest.raises(ValueError, match="actors.a.actions"):
        World.from_yaml("""rounds: 1
actions: [{id: go, cost: [1,1], signal: 0}]
actors: {a: {budget: 3, actions: [{id: go, cost: [1,1], signal: 1}]}}
""")
