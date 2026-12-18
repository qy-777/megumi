"""Bounded predicate trees. Leaves only describe projected evidence."""
from typing import Annotated
from pydantic import BaseModel, ConfigDict, Field, model_validator

Key = Annotated[str, Field(pattern=r'^[a-zA-Z][a-zA-Z0-9_]{0,31}$')]
Symbol = Annotated[str, Field(pattern=r'^(∅|⊥|0|[1-9][0-9]*)$')]
Threshold = Annotated[float,Field(strict=True)]


class Observed(BaseModel):
    model_config=ConfigDict(extra='forbid',allow_inf_nan=False)
    sender: Key
    symbols: list[Symbol] = Field(min_length=1)
    within: int = Field(ge=1,strict=True)


class Condition(BaseModel):
    model_config=ConfigDict(extra='forbid',allow_inf_nan=False)
    all: list['Condition'] | None = Field(default=None,min_length=1)
    any: list['Condition'] | None = Field(default=None,min_length=1)
    negated: 'Condition | None' = Field(default=None,alias='not')
    received: Observed | None = None
    at_least: dict[Key,Threshold] | None = Field(default=None,min_length=1)
    below: dict[Key,Threshold] | None = Field(default=None,min_length=1)
    remaining: int | None = Field(default=None,ge=1,strict=True)

    @model_validator(mode='after')
    def single_operator(self):
        if sum(getattr(self,k) is not None for k in type(self).model_fields)!=1:
            raise ValueError('condition requires exactly one operator')
        return self

    def nodes(self,depth=1):
        if depth>16:
            raise ValueError('condition exceeds depth 16')
        yield self
        for child in self.all or self.any or ([self.negated] if self.negated else []):
            yield from child.nodes(depth+1)
