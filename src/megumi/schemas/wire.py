"""Public wire formats. The runtime checks cross-field invariants during import."""
from typing import Literal, Annotated
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter
from .continuation import Transfer
from .initial import INITIAL_BYTES, check_initial
from pydantic import field_validator

Digest = Annotated[str, Field(pattern="^[0-9a-f]{32}$")]
Index = Annotated[int, Field(ge=0)]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class CommitmentView(Contract):
    requester: str
    provider: str
    asset: str
    amount: int
    paid: int
    remaining: int
    sent: Index
    wait_until: Index
    reply_until: Index
    accepted: Index | None
    expires: Index | None
    status: Literal['waiting','waiting_elapsed','accepted','partial','fulfilled',
                    'withdrawn','declined','revoked','expired']


class CommitmentReceipt(Contract):
    id: str
    sent: Index
    accepted: Index
    step: Index
    status: Literal['paid','claimed','failed']
    amount: int
    remaining: int


class PrivateInfo(Contract):
    actor: Index
    turn: Index
    observations: list
    budget: list[float]
    resource_names: list[str]
    events: list[dict] | None = None
    visible: dict | None = None
    receipts: list | None = None
    messages: list[dict] | None = None
    speech_actions: list[str] | None = None
    routes: list[dict] | None = None
    requests: list[dict] | None = None
    commitments: dict[str,CommitmentView] | None = None
    commitment_receipts: list[CommitmentReceipt] | None = None
    exchange_receipts: list[dict] | None = None
    blocked_meetings: list | dict | None = None
    present: list[str] | None = None
    previous: list | None = None
    own_counts: dict[str, Index] | None = None
    labels: dict | None = None
    estimates: dict | None = None
    summary: dict | None = None
    probes: dict | None = None
    logical_round: Index | None = None
    phase: str | None = None
    private_goal: str | None = None
    channel: dict | None = None
    objective: list | None = None


class PlayerView(Contract):
    view: Literal["seat"]
    step: Index
    active: bool
    info: PrivateInfo
    legal: list[str]
    plans: list[list[str]] | None = None
    space: dict | None = None


Seed = Annotated[int, Field(strict=True, ge=0, lt=2**64)]


class ReplayV1(Contract):
    world_id: str = Field(pattern="^[a-zA-Z][a-zA-Z0-9_]{0,31}$")
    config_hash: Digest
    master_seed: Seed
    episode_id: int = Field(default=0, strict=True, ge=0, lt=2**32)
    actions: list[tuple[Index, Index, list[str | int]]]
    interventions: list[dict] = Field(max_length=64)


class ReplayV2(ReplayV1):
    version: Literal[2]
    initial: dict[str, float] = Field(json_schema_extra={'x-compact-json-bytes':INITIAL_BYTES})
    overrides: dict[str, float] = Field(max_length=128)

    @field_validator("initial",mode="before")
    @classmethod
    def bound_initial(cls,value):
        check_initial(value)
        return value

    settings: dict[str, float] = Field(max_length=0)
    fingerprint: Digest
    rng_version: Literal[2] = 2
    delegated: list[tuple[Index, Index]] = Field(default_factory=list)
    analysis: list[tuple[Index, Index, dict]] = Field(default_factory=list)


class ReplayV3(ReplayV2):
    version: Literal[3]
    rng_version: Literal[2] = Field(...)
    transfers: list[Transfer] = Field(min_length=1, max_length=128)
    final_state_hash: str = Field(pattern="^[a-f0-9]{64}$")
    chain_hash: str = Field(pattern="^[a-f0-9]{64}$")


class Streams(Contract):
    initial: Seed
    policy: Seed
    channel: Seed


class Sampling(Contract):
    algorithm: Literal['finite-v1']
    streams: Streams
    outcomes: dict[str, str]
    goals: dict[str, str]
    definition: str = Field(pattern='^[a-f0-9]{64}$')


class ReplayV4(ReplayV2):
    version: Literal[4]
    rng_version: Literal[2] = Field(...)
    sampling: Sampling
    integrity: str = Field(pattern='^[a-f0-9]{64}$')
    transfers: list[Transfer] | None = Field(default=None, min_length=1, max_length=128)
    final_state_hash: str | None = Field(default=None, pattern='^[a-f0-9]{64}$')
    chain_hash: str | None = Field(default=None, pattern='^[a-f0-9]{64}$')


replay_wire = TypeAdapter(ReplayV1 | ReplayV2 | ReplayV3 | ReplayV4)
