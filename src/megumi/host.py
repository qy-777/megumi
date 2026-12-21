"""One complete, explicit decision batch per step. Only observe() is seat-facing."""
import asyncio
from threading import Lock

from .kernel.sandbox import SandboxLimitError, _session_work, enforce_shape
from .policies import ExternalSeat
from .replay import history_fingerprint
from .sdk import World


class HostSession:
    """Trusted host for small data-only worlds. The caller authorizes each role."""

    def __init__(self, world: World, seed: int, *, trusted_local: bool = False):
        if type(trusted_local) is not bool:
            raise ValueError("trusted_local must be a boolean")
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
