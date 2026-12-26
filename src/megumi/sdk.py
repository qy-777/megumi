"""Public entrypoints. Callers own world discovery and authorization."""
from dataclasses import dataclass
import re

from .kernel import Bindings
from .policies import ScriptSeat
from .replay import ReplayBundle, import_bundle, replay_bundle
from .runtime import controlled
from .runtime.files import single_document, world_name
from .runtime.inspection import projection
from .runtime.loader import compile_docs, folder_for, load
from .runtime.session import Session
from .schemas import ScenarioTemplate
from .schemas.wire import PlayerView


@dataclass(frozen=True)
class World:
    id: str
    rules: ScenarioTemplate
    bindings: Bindings
    interventions: tuple
    config_hash: str

    def __post_init__(self):
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,31}", self.id):
            raise ValueError("invalid world id")

    @classmethod
    def load(cls, path, *, world_id=None, settings=None, overrides=None):
        source = folder_for(path)
        return cls(world_id or world_name(source), *load(source, settings=settings, overrides=overrides))

    @classmethod
    def from_yaml(cls, text, *, world_id="world", settings=None, overrides=None):
        docs = single_document(text, world_id)
        return cls(world_id, *compile_docs(docs, settings=settings, overrides=overrides))

    @classmethod
    def _from_generated(cls, data):
        """WorldKit emits plain data. Never interpret generated strings as YAML or code."""
        import json
        if type(data) is not dict or {"engine","hooks"} & data.keys():
            raise ValueError("expected generated world data")
        payload = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",",":")).encode()
        if len(payload) > 256 * 1024:
            raise ValueError("generated world exceeds 256 KiB")
        return cls("world", *compile_docs({"scenario":json.loads(payload)}, generated=True))

    def _with_meanings(self, meanings):
        """Bind author-visible decoded labels to this generated replay."""
        from dataclasses import replace
        from .replay.bundle import hash_config

        digest = hash_config(self.config_hash, {"worldkit_semantics_v1": meanings})
        return replace(self, config_hash=digest, bindings=self.bindings.replace_meta(config_hash=digest))

    def _seats(self, seats):
        seats = {} if seats is None else seats
        if set(seats).difference(self.rules.actors):
            raise ValueError("unknown actor")
        return {i: seats.get(name, ScriptSeat()) for i, name in enumerate(self.rules.actors)}

    def session(self, seed, *, seats=None, streams=None, episode=0, tags=None):
        return Session(self.bindings, self._seats(seats), seed, self.interventions, streams=streams, episode=episode, tags=tags)

    def _check(self, session):
        if session.line.bindings.meta.get("config_hash") != self.config_hash:
            raise ValueError("wrong session configuration")

    def _restricted_menu(self, session, actor, ids, prefix):
        from .runtime.inspection import restricted_menu
        self._check(session)
        return restricted_menu(session, actor, ids, prefix)

    def observe(self, session, role):
        """Project one seat only. The host must authorize the requested role."""
        self._check(session)
        actor = tuple(self.rules.actors).index(role)
        row = projection(session, actor)
        return PlayerView.model_validate(row)

    def capabilities(self):
        """Host-only structural checks. Never advances the world or calls policies."""
        from .runtime.capabilities import wiring
        from .runtime.world import private_filter
        meta = self.bindings.meta
        slots = tuple(sorted(meta['declared_slots']))
        return dict(projection='standard' if self.bindings.info is private_filter else 'unreviewed',
                    overrides=slots, resources=tuple(meta['resource_names']),
                    physics_hash=meta['physics_hash'],
                    wiring=wiring(self.rules, {'engine':dict.fromkeys(slots)}))

    def restore(self, checkpoint, *, seats=None, tags=None):
        """Restore a trusted private checkpoint, including delivered dialogue."""
        from .runtime.session import SessionCheckpoint
        data = SessionCheckpoint.model_validate(checkpoint)
        if data.bundle.get('world_id') != self.id:
            raise ValueError('checkpoint world mismatch')
        return data.restore(self._seats(seats), bindings=self.bindings,
                            config_hash=self.config_hash, ops=self.interventions, tags=tags)

    def export(self, session):
        self._check(session)
        if session.state != "FINISHED":
            raise ValueError("use a checkpoint before termination")
        return import_bundle(session.report(self.id, self.config_hash)["bundle"])

    def _bundle(self, data):
        bundle = data if isinstance(data, ReplayBundle) else import_bundle(data)
        if bundle.world_id != self.id or not bundle.verify(self.config_hash):
            raise ValueError("world id or configuration mismatch")
        return bundle

    def joint_audit(self, wire, *, authorized=False):
        """Host-only. Caller must enforce access to the entire private replay."""
        if authorized is not True:
            raise PermissionError("full replay authorization required")
        from .runtime.joint import audit
        return audit(self, wire)

    def replay(self, data):
        return replay_bundle(self._bundle(data), self.bindings, config_hash=self.config_hash,
                             interventions=self.interventions)

    def resume(self, data, at_step, *, seats=None, tags=None):
        return Session.resume(self._bundle(data), at_step, self._seats(seats), bindings=self.bindings,
                              ops=self.interventions, config_hash=self.config_hash, tags=tags)
