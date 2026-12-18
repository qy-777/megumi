"""Direct kernel, replay and interactive seats must agree on physical inputs."""
import pytest

from megumi.runtime.adapter import build_bindings
from megumi.kernel.defaults import MarginalDiscovery
from megumi.kernel.kernel import run, replay
from megumi.kernel.protocols import ABSENT, DiscoveryVector, ResourceVec, WorldState
from megumi.replay.bundle import scripted_bindings, history_fingerprint
from megumi.policies.seats import HumanSeat
from megumi.runtime.session import Session
from megumi.schemas import ScenarioTemplate


@pytest.fixture
def bindings():
    return build_bindings(ScenarioTemplate.model_validate(dict(
        rounds=1,
        actors={'sender': {'budget': {'slot': 2}},
                'receiver': {'budget': {'slot': 0}, 'actions': ['idle']}},
        actions=[dict(id='announce', signal=1, cost={'slot': 1}),
                 dict(id='deny', signal=0, cost={'slot': 1})],
        edges=[dict(source='sender', target='receiver', detection=1)],
        noise=[1, 1, 1], controls=dict(visibility=1, verification=0, audit=0))))


CHOICES = {(0, 0): ('announce', 'deny'), (0, 1): ('idle',)}
SEED = 20261216


def play(b):
    game = Session(b, {i: HumanSeat() for i in b.actors}, SEED)
    list(game.events(actions={i: CHOICES[0, i] for i in b.actors}, auto=True))
    return game.line.history


def test_event_discovery(bindings):
    def detect(history, actions, shock, i, rng):
        return DiscoveryVector({(0, 1): int(actions[0] == 'announce')})

    rec = play(bindings.replace(discovery=detect))[0]
    first, second = [(0, 1, e.event_idx) for e in rec.events[0]]
    assert rec.event_observations == {first: 1, second: ABSENT}
    assert second not in rec.channel_trace


def test_event_channel(bindings):
    def channel(value, history, actions, shock, i, j, layer, rng):
        return {int(actions[i] == 'announce'): 1.}

    rec = play(bindings.replace(channel=channel))[0]
    for event, expected in zip(rec.events[0], [1, 0], strict=True):
        assert rec.channel_trace[0, 1, event.event_idx] == (expected,) * 4
    assert rec.actions[0] == 'announce'


def test_native_coordinates(bindings):
    b = bindings.replace(discovery=MarginalDiscovery({(0, 1): .5}))
    expected = play(b)
    scripted = scripted_bindings(b, CHOICES)
    actual = run(scripted, seed=SEED)
    _, repeated = replay(scripted, SEED, expected, from_step=0)
    assert list(expected[0].event_observations.values()) == [1, ABSENT]
    assert history_fingerprint(actual) == history_fingerprint(expected)
    assert history_fingerprint(repeated) == history_fingerprint(expected)


def test_compiled_initial_state(bindings):
    b = bindings.replace_meta(initial_state={'counter': 3})
    scripted = scripted_bindings(b, CHOICES)
    expected = play(b)
    _, repeated = replay(scripted, SEED, expected, from_step=0)
    for h in (expected, run(scripted, seed=SEED), repeated):
        assert h[0].world_state.state == {'counter': 3}
    explicit = WorldState().patch({'counter': 9})
    assert run(scripted, world_state=explicit)[0].world_state.state == explicit.state


def test_historical_bundle_menu(bindings):
    def cost(a, history, actor, t):
        if a == 'deny' and actor == 0:
            return ResourceVec((1. if history else 3.,))
        return bindings.cost(a, history, actor, t)

    def policy(info, mask, ctx):
        if info.actor == 0 and ctx.t:
            assert mask['deny']
            assert ('deny', 'deny') in ctx.legal_bundles
            return {('deny', 'deny'): 1.}
        return {('idle',): 1.}

    from dataclasses import replace
    model = replace(bindings.meta['action_model'], bundle_policy=policy)
    b = bindings.replace(rounds=2, cost=cost).replace_meta(action_model=model)
    assert run(b)[1].budgets[0].values == (0.,)
