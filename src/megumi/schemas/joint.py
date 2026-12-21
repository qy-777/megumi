"""Explicit per-stage coupling and private delivery provenance."""

from typing import Literal
from pydantic import Field
from .structures import Name, Spec


class Draw(Spec):
    source: Name
    target: Name
    layer: Literal["out", "base", "in"]
    group: Name


class Decoder(Spec):
    conflict_erasure: float = Field(ge=0, le=1, strict=True)


class Joint(Spec):
    draws: list[Draw] = Field(default_factory=list, max_length=256)
    decoders: dict[Name, Decoder] = Field(default_factory=dict, max_length=128)
    sources: dict[Name, Name] = Field(default_factory=dict, max_length=768)

    def check(self, world, pairs):
        if self.sources.keys() - {a.id for a in world.action_pool() if a.signal is not None}:
            raise ValueError("joint.sources requires signal actions")
        seen = set()
        systems = world.runtime.systems
        for row in self.draws:
            key = row.source, row.target, row.layer
            if key in seen or key[:2] not in pairs:
                raise ValueError("joint.draws requires distinct existing edge/layer coordinates")
            if row.layer == "out" and systems and row.source in systems.shared_expression:
                raise ValueError("joint.draws conflicts with shared_expression")
            seen.add(key)
        for name, rule in self.decoders.items():
            if name not in world.actors:
                raise ValueError("unknown decoder receiver")
            if rule.conflict_erasure and world.actors[name].bypasses("in"):
                raise ValueError("joint decoder conflicts with reception bypass")
