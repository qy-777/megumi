"""One complete, explicit decision batch per step. Only observe() is seat-facing."""
import asyncio
from threading import Lock
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json

from .kernel.events import relay_chain
from .kernel.protocols import ABSENT, CONTACT, EventRef

from .kernel.sandbox import SandboxLimitError, _session_work, enforce_shape
from .policies import ExternalSeat
from .replay import history_fingerprint
from .sdk import World, controlled


class HostSession:
    """Trusted host for small data-only worlds. The caller authorizes each role."""

    def __init__(self, world: World, seed: int, *, trusted_local: bool = False):
        if type(trusted_local) is not bool:
            raise ValueError("trusted_local must be a boolean")
        if "controls" in world.bindings.meta and not isinstance(self, EvidenceHost):
            raise ValueError("institution policies require EvidenceHost")
        caps = world.capabilities()
        rules = world.rules
        opts = rules.runtime
        if (caps["projection"] != "standard" or caps["overrides"] or world.interventions
                or world.bindings.meta.get("hook_sha256") or world.bindings.meta.get("manifest_events")):
            raise ValueError("host requires standard data-only bindings")
        if opts and (opts.dialogue or opts.compact_plans or opts.parser in ("model", "hook")):
            raise ValueError("host requires explicit plans without dialogue or external parsers")
        # Apply the native whole-session estimate even to short desktop worlds.
        # This bounds eager menus before the first projection or seat decision.
        try:
            enforce_shape(rules, trusted_local=trusted_local)
            if not (opts and opts.bounded):
                _session_work(rules, rules.action_pool(), world.bindings.rounds,
                              standard=True, verified_channels=False)
        except SandboxLimitError as error:
            raise ValueError("world exceeds host workload limits") from error
        self._world = world
        self._roles = tuple(rules.actors)
        self._game = world.session(seed, seats={name: ExternalSeat() for name in self._roles})
        self._lock = Lock()

    @property
    def step(self) -> int:
        return self._game.line.t

    @property
    def finished(self) -> bool:
        return self._game.state == "FINISHED"

    @property
    def fingerprint(self) -> str:
        """Trusted host only. Digest of the settled history, including private data."""
        return history_fingerprint(self._game.line.history)

    def export(self) -> dict:
        """Trusted host only. Return a complete replay after termination."""
        return self._world.export(self._game).to_dict()

    def observe(self, role: str) -> dict:
        """Return a detached JSON PlayerView for a host-authorized seat."""
        if type(role) is not str or role not in self._roles:
            raise ValueError("unknown role")
        return self._world.observe(self._game, role).model_dump(mode="json")

    def advance(self, *, step: int, plans: dict[str, list[str]]) -> None:
        """Synchronous entry point. Use advance_async inside an event loop."""
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(self.advance_async(step=step, plans=plans))
        raise RuntimeError("use await advance_async in a running event loop")

    async def advance_async(self, *, step: int, plans: dict[str, list[str]]) -> None:
        """Submit exactly one legal plan per active seat. Discard raw session events."""
        if not self._lock.acquire(False):
            raise ValueError("host session busy")
        try:
            if self.finished or type(step) is not int or step != self.step:
                raise ValueError("closed or stale step")
            if type(plans) is not dict or any(type(k) is not str for k in plans):
                raise ValueError("expected plans keyed by role")
            actions = {}
            for i, name in enumerate(self._roles):
                view = self._world.observe(self._game, name)
                if view.active:
                    picks = plans.get(name)
                    if (type(picks) is not list or any(type(a) is not str for a in picks)
                            or view.plans is None or picks not in view.plans):
                        raise ValueError("missing or illegal plan")
                    actions[i] = {"actions": picks.copy()}
            if len(actions) != len(plans):
                raise ValueError("unexpected role")
            try:
                async for _ in self._game.stream(actions=actions, max_steps=1):
                    pass
                if self.step != step + 1:
                    raise RuntimeError("session did not settle exactly one step")
            finally:
                # A cancelled stream can leave staged external decisions behind.
                # There are no partially submitted seats in the host protocol.
                self._game.pending.clear()
        finally:
            self._lock.release()


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                             ensure_ascii=True, allow_nan=False).encode()).hexdigest()


def _authorize(flag):
    if flag is not True:
        raise PermissionError("trusted audit only")


class EvidenceHost(HostSession):
    """Caller authenticates roles and keeps the audit digest outside the evidence."""
    def __init__(self, world, seed):
        super().__init__(world, seed)
        self._seed = seed
        self._allow = world.bindings.meta.get("citation_actions", ())
        self._batches = []
        self._journal_lock = Lock()

        meta = world.bindings.meta
        self._institutions = "controls" in meta
        self._slots = {}
        if self._institutions:
            rules, claims = meta["controls"], meta["claims"]
            self.validate_controls(world, rules, claims)
            self._vocabulary = list(claims)
            self._slots = {(s["step"], s["actor"]): dict(s, mapping=dict(s["mapping"]))
                           for s in rules}

    validate_controls = staticmethod(controlled.validate)

    def observe(self, role):
        view = super().observe(role)
        if view["active"] and (self.step, role) in self._slots:
            view.update(plans=[[controlled.AUTO]], legal=[controlled.AUTO], space=None)
        return view

    def _expand(self, plans, claims):
        if type(plans) is not dict:
            raise ValueError("expected plans keyed by role")
        expanded, reads = deepcopy(plans), {}
        for role in self._roles:
            slot = self._slots.get((self.step, role))
            if slot is None:
                continue
            if type(plans.get(role)) is not list or plans[role] != [controlled.AUTO]:
                raise ValueError("expected controlled placeholder")
            events = self.observe(role)["info"]["events"] or []
            result = controlled.choose(slot, self._roles.index(slot["sender"]), events)
            reads[role] = result
            expanded[role] = [result["action"]]
        if type(claims) is not dict:
            raise ValueError("invalid unverified claim")
        for role, label in claims.items():
            if (type(role) is not str or type(label) is not str or label not in self._vocabulary
                    or type(expanded.get(role)) is not list or len(expanded[role]) != 1
                    or (role, expanded[role][0]) not in self._allow):
                raise ValueError("invalid unverified claim")
        return expanded, reads

    def _validate_references(self, refs, plans):
        if type(refs) is not dict or len(refs) > len(self._roles):
            raise ValueError("invalid reference")
        links = {}
        for role, token in refs.items():
            if (type(role) is not str or type(token) is not str or role not in self._roles
                    or type(plans) is not dict or type(plans.get(role)) is not list
                    or len(plans[role]) != 1 or (role, plans[role][0]) not in self._allow):
                raise ValueError("invalid reference")
            hits = [e for e in self.observe(role)["info"]["events"] or []
                    if e["id"] == token and e["symbol"] not in (ABSENT, CONTACT)
                    and 0 <= e["turn"] < self.step]
            if len(hits) != 1:
                raise ValueError("invalid reference")
            e = hits[0]
            rec = self._game.line.history[e["turn"]]
            sender = e["sender"]
            who = self._roles.index(role)
            actual = [ev for ev in rec.events.get(sender, ())
                      if rec.event_observations.get((sender, who, ev.event_idx), ABSENT)
                      not in (ABSENT, CONTACT)]
            if len(actual) != 1:
                raise ValueError("invalid reference")
            links[role] = dict(parent=[e["turn"], sender, actual[0].event_idx],
                               received=e["symbol"])
        return links

    def advance(self, *, step, plans, references=None, claims=None):
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(self.advance_async(step=step, plans=plans, references=references,
                                                  claims=claims))
        raise RuntimeError("use await advance_async in a running event loop")

    async def advance_async(self, *, step, plans, references=None, claims=None):
        if not self._journal_lock.acquire(False):
            raise ValueError("host session busy")
        try:
            if self.finished or type(step) is not int or step != self.step:
                raise ValueError("closed or stale step")
            refs = {} if references is None else deepcopy(references)
            batch = deepcopy(plans)
            record = dict(step=step, plans=batch, references=refs)
            if self._institutions:
                labels = {} if claims is None else deepcopy(claims)
                batch, reads = self._expand(batch, labels)
                record.update(claims=labels, expanded=batch, reads=reads)
            elif claims is not None:
                raise ValueError("claims require an institution world")
            record["links"] = self._validate_references(refs, batch)
            await super().advance_async(step=step, plans=batch)
            self._batches.append(record)
        finally:
            self._journal_lock.release()

    def audit(self, *, authorized=False):
        _authorize(authorized)
        if not self.finished or len(self._batches) != self.step:
            raise ValueError("incomplete evidence")
        wire = self.export()
        history = list(self._world.replay(wire))
        declarations = []
        for batch in self._batches:
            t = batch["step"]
            for role, link in sorted(batch["links"].items()):
                actor = self._roles.index(role)
                rec = history[t]
                events = dict(rec.events)
                ev, = events[actor]
                if ev.action_id != batch.get("expanded", batch["plans"])[role][0]:
                    raise ValueError("inconsistent evidence")
                parent = EventRef(*link["parent"])
                events[actor] = (replace(ev, relay_from=parent),)
                history[t] = replace(rec, events=events)
                ref = EventRef(t, actor, ev.event_idx)
                chain = [list(x.as_tuple()) for x in relay_chain(history, ref)]
                declarations.append(dict(step=t, role=role, action=ev.action_id,
                    reference=batch["references"][role], received=link["received"],
                    declared_chain=chain,
                    native_parent=list(ev.relay_from.as_tuple()) if ev.relay_from else None))
        payload = dict(format="megumi-citations/1", sdk="2.3.0", seed=self._seed,
                       config=self._world.config_hash, allowed=[list(x) for x in self._allow],
                       wire=wire, batches=deepcopy(self._batches), declarations=declarations,
                       delivery=self._world.joint_audit(wire, authorized=True))
        if self._institutions:
            payload.update(format="megumi-institutions/1", sdk="2.3.0",
                           controls=deepcopy(list(self._slots.values())),
                           claims=list(self._vocabulary), journal=controlled.journal(history))
            # Normalise immutable journal tuples to JSON arrays for offline replay.
            payload = json.loads(json.dumps(payload, allow_nan=False))
        return dict(payload=payload, digest=_digest(payload))

    @classmethod
    async def verify_async(cls, world, evidence, *, trusted_digest, authorized=False):
        """Rebuild from the compiled input, with a separately retained trusted digest."""
        _authorize(authorized)
        data = deepcopy(evidence)
        body = data["payload"]
        if (type(trusted_digest) is not str or data["digest"] != trusted_digest
                or _digest(body) != trusted_digest or body["config"] != world.config_hash):
            raise ValueError("invalid evidence")
        host = cls(world, body["seed"])
        for batch in body["batches"]:
            await host.advance_async(step=batch["step"], plans=batch["plans"],
                                     references=batch["references"], claims=batch.get("claims"))
        if host.audit(authorized=True)["digest"] != trusted_digest:
            raise ValueError("evidence replay mismatch")
        return True

    @classmethod
    def verify(cls, world, evidence, *, trusted_digest, authorized=False):
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(cls.verify_async(world, evidence, trusted_digest=trusted_digest,
                                                authorized=authorized))
        raise RuntimeError("use await verify_async in a running event loop")
