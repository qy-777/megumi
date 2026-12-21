"""Finite games on the installed MEGUMI SDK. Trusted, deterministic callbacks only."""
from asyncio import Runner, get_running_loop
from contextvars import copy_context
from collections.abc import Callable, Sequence
from copy import deepcopy
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
import json

from megumi_budget import BudgetExceeded, bounded, high, increment, stage
from megumi import HostSession, World, history_fingerprint


def _encode(value):
    return json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))


@dataclass(frozen=True)
class Case:
    weight: int
    seed: int
    private: dict
    state: object = None
    kind: str = "default"


@dataclass(frozen=True)
class Scope:
    prior: dict[str, int]
    chance: str
    memory: str
    plans: str = "all"
    conditional_seeds: bool = False
    discovery: str = "independent"
    shared_expression: tuple[str, ...] = ()
    groups: tuple[tuple[str, str, str, str], ...] = ()


def sampling_scope(world):
    """Standard SDK coordinates, conditional on routing and discovery. Host only."""
    runtime = world.rules.runtime
    systems = runtime and runtime.systems
    joint = runtime and runtime.joint
    shared = sorted(systems.shared_expression) if systems else []
    groups = {(d.source, d.target, d.layer): d.group for d in joint.draws} if joint else {}
    edges = []
    for e in world.rules.edges:
        row = dict(source=e.source, target=e.target)
        for k in ("out", "base", "in"):
            group = groups.get((e.source, e.target, k))
            if group is not None:
                row[k] = dict(unit="step-layer-group", group=group)
            elif k == "out" and e.source in shared:
                row[k] = dict(unit="step-layer-sender-event")
            else:
                row[k] = dict(unit="step-layer-sender-event-target")
        edges.append(row)
    return dict(discovery=systems.discovery if systems else "independent",
                shared_expression=shared,
                groups=sorted([*key, g] for key, g in groups.items()),
                sources=dict(joint.sources) if joint else {},
                decoders=joint.model_dump(mode="json")["decoders"] if joint else {},
                edges=edges)


def _law(weights):
    if not weights or any(type(w) is not int or w <= 0 for w in weights.values()):
        raise ValueError("expected positive integer prior weights")
    total = sum(weights.values())
    return {str(k): str(Fraction(v, total)) for k, v in weights.items()}


def _roots(game):
    scope = game.scope
    if not isinstance(scope, Scope):
        raise ValueError("declare Scope before execution")
    if scope.chance != "finite-seeds" or scope.memory != "perfect-recall":
        raise ValueError("only finite-seeds and perfect-recall supported")
    if scope.plans not in ("all", "single") or type(scope.conditional_seeds) is not bool:
        raise ValueError("declare plans all/single and boolean conditional_seeds")
    if type(scope.prior) is not dict or any(type(k) is not str or not k for k in scope.prior):
        raise ValueError("expected named types")
    target = _law(scope.prior)
    weights, seeds, types = {}, {}, {}
    for c in game.cases:
        if type(c.kind) is not str or not c.kind:
            raise ValueError("expected named type")
        signature = _encode([c.private, c.state])
        if types.setdefault(c.kind, signature) != signature:
            raise ValueError(f"split type {c.kind!r} by private and scoring data before checking seeds")
        weights[c.kind] = weights.get(c.kind, 0) + c.weight
        row = seeds.setdefault(c.kind, {})
        row[c.seed] = row.get(c.seed, 0) + c.weight
    actual = _law(weights)
    laws = {k: _law(v) for k, v in seeds.items()}
    if actual != target:
        raise ValueError(f"prior mismatch: expected {target}, got {actual}")
    if not scope.conditional_seeds and len({_encode(v) for v in laws.values()}) > 1:
        raise ValueError(f"type-specific seeds require explicit consent: {laws}")
    sampling = sampling_scope(game.world)
    for key, expected in (("discovery", scope.discovery),
                          ("shared_expression", sorted(scope.shared_expression)),
                          ("groups", sorted(map(list, scope.groups)))):
        if sampling[key] != expected:
            raise ValueError(f"{key}: expected {expected}, got {sampling[key]}")
    return dict(target=target, actual=actual, seeds=laws, sampling=sampling)


def _label(plan):
    return plan[0] if len(plan) == 1 else _encode(plan)


@dataclass(frozen=True)
class Game:
    world: World
    cases: Sequence[Case]
    payoff: Callable
    menu: Callable | None = None
    scope: Scope | None = None

    @property
    def players(self):
        return list(self.world.rules.actors)

    def check(self):
        if not self.cases:
            raise ValueError("empty prior")
        for c in self.cases:
            if type(c.weight) is not int or c.weight <= 0:
                raise ValueError("positive integer weights required")
            if type(c.seed) is not int or c.seed < 0:
                raise ValueError("expected nonnegative seed")
            if type(c.private) is not dict or set(c.private).difference(self.players):
                raise ValueError("private data for unknown player")
            for value in (c.private, c.state):
                if json.loads(_encode(value)) != value:
                    raise ValueError("use JSON data with string keys")
        return _roots(self)


def _run(game, case, choose, audit=None, *, runner=None):
    with stage("init"):
        host = HostSession(game.world, case.seed)
    memory = {p: [] for p in game.players}
    private = json.loads(_encode(case.private))
    while not host.finished:
        increment("steps")
        plans = {}
        for p in game.players:
            with stage("observe"):
                raw = host.observe(p)
            if not raw["active"]:
                continue
            mapping = {_label(a): a for a in raw["plans"]}
            if len(mapping) != len(raw["plans"]):
                raise ValueError("ambiguous plan labels")
            legal = [k for k, a in mapping.items() if game.scope.plans == "all" or len(a) == 1]
            view = dict(player=p, step=host.step, seat=raw["info"], private=private.get(p),
                        past=memory[p], actions=legal)
            options = game.menu(deepcopy(view)) if game.menu else legal
            if (type(options) is not list or not options
                    or any(type(a) is not str or a not in legal for a in options)
                    or len(set(options)) != len(options)):
                raise ValueError(f"{p} step {host.step}: invalid menu {options!r}, legal {legal}")
            view["actions"] = options
            view["info"] = sha256(_encode(view).encode()).hexdigest()
            action = options[0] if len(options) == 1 else choose(deepcopy(view))
            if type(action) is not str or action not in options:
                raise ValueError(f"{p} step {host.step}: expected one of {options}")
            plans[p] = mapping[action]
            if audit is not None:
                audit.append(dict(view=deepcopy(view), plans=mapping, submitted=action,
                                  excluded={k: "single" if k not in legal else "menu"
                                            for k in mapping if k not in options}))
            memory[p].append(dict(step=host.step, seat=view["seat"], actions=options, action=action))
        with stage("advance"):
            if runner is None:
                host.advance(step=host.step, plans=plans)
            else:
                # HostSession.advance normally creates an event loop per step.
                # Reuse only that loop, never a host, random stream or history.
                runner.run(host.advance_async(step=host.step, plans=plans),
                           context=copy_context())
    if audit is not None:
        increment("paths")
        return
    with stage("export"):
        wire = host.export()
    with stage("replay"):
        history = game.world.replay(wire)
    if history_fingerprint(history) != host.fingerprint:
        raise ValueError("SDK replay mismatch")
    with stage("payoff"):
        rewards = game.payoff(deepcopy(case), history)
    if (type(rewards) is not dict or set(rewards) != set(game.players)
            or any(type(r) not in (int, Fraction) for r in rewards.values())):
        raise ValueError("expected integer or Fraction payoff per player")
    increment("paths")
    return dict(payoffs=[str(bounded(rewards[p])) for p in game.players], replay=wire)


def play(game, policies, case=0):
    """Run one indexed case. Return host-only evidence with payoffs in player order."""
    game.check()
    if set(policies) != set(game.players) or not all(callable(v) for v in policies.values()):
        raise ValueError("expected one policy per player")
    if type(case) is not int or not 0 <= case < len(game.cases):
        raise ValueError("invalid case index")
    return _run(game, game.cases[case], lambda view: policies[view["player"]](view))


def tree(game, limit=4096):
    """Enumerate by replaying action prefixes. Count root, choices and terminal nodes."""
    with stage("tree"):
        return _enumerate(game, limit, None)


def _serial_runner():
    # Reject nested event loops before allocating either a loop or coroutine.
    try:
        get_running_loop()
    except RuntimeError:
        return Runner()
    raise RuntimeError("run synchronous game evaluation outside a running event loop")


def _enumerate(game, limit, audit):
    with _serial_runner() as runner:
        return _branches(game, limit, audit, runner)


def _branches(game, limit, audit, runner):
    roots = game.check()
    if type(limit) is not int or limit < 1:
        raise ValueError("expected a positive node limit")
    branches = []
    count = 1

    infos = set()

    def reserve(n):
        nonlocal count
        count += n
        high("nodes", count)
        if count > limit:
            raise BudgetExceeded(f"tree exceeds {limit} nodes")

    high("depth", 1)
    reserve(len(game.cases))
    total = sum(c.weight for c in game.cases)
    for index, case in enumerate(game.cases):
        if audit is not None:
            session = game.world.session(case.seed)
            audit.append(dict(index=index, weight=case.weight, kind=case.kind, seed=case.seed,
                              probability=str(Fraction(case.weight, total)),
                              private=case.private, scoring_state=case.state,
                              initial=session.initial, sampling=session.sampling, paths=[]))
        root = {}
        branches.append([case.weight, root])
        pending = [()]

        def choose(view):
            nonlocal node
            high("depth", len(path) + 2)
            keys = view["actions"]
            if not node:
                infos.add((view["player"], view["info"]))
                high("infosets", len(infos))
                reserve(len(keys))
                node.update(player=view["player"], info=view["info"], actions=[[k, {}] for k in keys])
                pending.extend(tuple(path + [i]) for i in reversed(range(1, len(keys))))
            elif (node.get("info") != view["info"] or keys != [k for k, _ in node["actions"]]):
                raise ValueError("inconsistent prefix, check callback determinism")
            i = next(prefix, 0)
            path.append(i)
            action, node = node["actions"][i]
            return action

        while pending:
            node, prefix, path = root, iter(pending.pop()), []
            trail = [] if audit is not None else None
            result = _run(game, case, choose, trail, runner=runner)
            if node or next(prefix, None) is not None:
                raise ValueError("inconsistent terminal prefix")
            if audit is None:
                node["payoffs"] = result["payoffs"]
            else:
                audit[-1]["paths"].append(trail)
                node["visited"] = True
    if audit is not None:
        return roots
    return dict(players=game.players, root=dict(chance=branches))


def preflight(game, limit=4096):
    """Trusted audit of all reachable paths without invoking policies or payoff."""
    cases = []
    roots = _enumerate(game, limit, cases)
    runtime = game.world.rules.runtime
    return deepcopy(dict(roots, cases=cases, config=game.world.config_hash,
                         scope=json.loads(_encode(vars(game.scope))),
                         menu=game.menu is not None,
                         memory_window=runtime.memory_window if runtime else None))


def evaluate_paths(game, policies, emit):
    """Stream all weighted cases for one fixed policy profile, without a tree.

    Each complete row survives later budget exhaustion in the caller's sink.
    Policies must be deterministic functions of the supplied view.
    """
    game.check()
    if set(policies) != set(game.players) or not all(callable(v) for v in policies.values()):
        raise ValueError("expected one policy per player")
    total = sum(c.weight for c in game.cases)
    values = [Fraction(0) for _ in game.players]
    with _serial_runner() as runner:
        for index, case in enumerate(game.cases):
            outcome = _run(game, case, lambda view: policies[view["player"]](view),
                           runner=runner)
            w = bounded(Fraction(case.weight, total))
            for k, value in enumerate(outcome["payoffs"]):
                values[k] = bounded(values[k] + bounded(w * Fraction(value)))
            emit(dict(index=index, probability=str(w), **outcome))
            increment("emitted")
    return dict(players=game.players, values=list(map(str, values)))
