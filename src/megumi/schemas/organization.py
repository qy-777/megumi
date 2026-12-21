"""Author-side bindings. Arc endpoints here are duty IDs, not runtime seats."""

from pydantic import Field
from .structures import Arc, Name, Route, Spec


class Structure(Spec):
    bindings: dict[Name, list[Name]] = Field(min_length=1)
    grants: dict[Name, list[Name]]
    networks: dict[Name, list[Arc]] = Field(default_factory=dict)
    routes: dict[Name, Route] = Field(default_factory=dict)
    trees: list[Name] = Field(default_factory=list)
