"""Bounded institutional declarations. No mutable authorization state lives here."""
from collections import Counter
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

MAX = 2**53 - 1
Key = Annotated[str, Field(pattern=r"^[A-Za-z][A-Za-z0-9]{0,7}$")]
Seat = Annotated[str, Field(pattern=r"^r(0|[1-9][0-9]{0,2})$")]
Asset = Annotated[str, Field(pattern=r"^s(0|[1-9][0-9]{0,7})$")]
Quantity = Annotated[int, Field(strict=True, ge=1, le=MAX)]


class Spec(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Organization(Spec):
    admin: Seat
    members: list[Seat] = Field(max_length=12)
    posts: dict[Key, Seat | None] = Field(max_length=12)


class Person(Spec):
    person: Seat


class Office(Spec):
    org: Key
    post: Key
    delegable: bool = False


class AssetLeg(Spec):
    asset: Asset
    source: Seat
    target: Seat
    amount: Quantity


class Obligation(AssetLeg):
    due: int = Field(ge=2, le=MAX)


class Intent(Spec):
    action: list[str] = Field(min_length=1, max_length=128)
    priority: int = Field(default=0, ge=-MAX, le=MAX)


class Membership(Intent):
    op: Literal["join", "leave"]
    org: Key
    target: Seat


class Appointment(Intent):
    op: Literal["appoint"]
    org: Key
    post: Key
    target: Seat


class Dismissal(Intent):
    op: Literal["dismiss"]
    org: Key
    post: Key


class Delegation(Intent):
    op: Literal["delegate", "revoke"]
    org: Key
    post: Key
    target: Seat
    permission: Key


class Authorized(Intent):
    # Each permission is scoped to one rule, including all its legs.
    requires: list[Person | Office] = Field(min_length=1, max_length=12)


class Transition(Authorized):
    op: Literal["reserve", "approve", "cancel"]
    obligation: Key


class AssetTransfer(Authorized):
    op: Literal["transfer"]
    legs: list[AssetLeg] = Field(min_length=1, max_length=64)


class Production(Authorized):
    op: Literal["produce"]
    asset: Asset
    target: Seat
    amount: Quantity


class Consumption(Authorized):
    op: Literal["consume"]
    asset: Asset
    source: Seat
    amount: Quantity


Rule = Annotated[Membership | Appointment | Dismissal | Delegation | Transition |
                 AssetTransfer | Production | Consumption, Field(discriminator="op")]


def matching(options):
    """Distinct signatures by augmenting paths, with canonical seat tie breaks."""
    assigned = {}

    def augment(slot, seen):
        for who in sorted(options[slot]):
            if who in seen:
                continue
            seen.add(who)
            if who not in assigned or augment(assigned[who], seen):
                assigned[who] = slot
                return True
        return False

    for i in range(len(options)):
        if not augment(i, set()):
            return ()
    return tuple(sorted(assigned, key=assigned.get))


class Institutions(Spec):
    organizations: dict[Key, Organization] = Field(default_factory=dict, max_length=12)
    obligations: dict[Key, Obligation] = Field(default_factory=dict, max_length=64)
    rules: dict[Key, Rule] = Field(default_factory=dict, max_length=128)

    def grants(self):
        """Grant slots exist only for declared delegates of a particular permission."""
        for r in self.rules.values():
            if isinstance(r, Delegation):
                p = self.rules.get(r.permission)
                if isinstance(p, Authorized):
                    for index, slot in enumerate(p.requires):
                        if (isinstance(slot, Office) and slot.delegable and
                                (slot.org, slot.post) == (r.org, r.post)):
                            yield r, f"grant_{r.permission}_{index}_{r.target}"

    def initial(self):
        fields = {}
        for key in self.obligations:
            fields["escrow_" + key] = fields["phase_" + key] = 0
        for key, org in self.organizations.items():
            members = set(org.members)
            targets = {r.target for r in self.rules.values()
                       if isinstance(r, Membership) and r.org == key}
            for who in sorted(members | targets):
                fields[f"mem_{key}_{who}"] = int(who in members)
            for post, who in org.posts.items():
                fields[f"post_{key}_{post}"] = 0 if who is None else int(who[1:]) + 1
        for rule, field in self.grants():
            fields[field] = 0
        return fields

    def validate_world(self, actors, actions, horizon, opening):
        seats = set(actors)
        if any(opening.get(k, v) != v for k, v in self.initial().items()):
            raise ValueError("institutional initial state mismatch")

        def asset(key):
            for seat in seats:
                value = opening.get(key + seat)
                if type(value) not in (float, int) or not 0 <= value <= MAX or int(value) != value:
                    raise ValueError(f"{key}: expected integer asset accounts")
            return sum(int(opening[key + seat]) for seat in seats)

        def leg(item):
            if item.source == item.target or not {item.source, item.target} <= seats:
                raise ValueError("invalid institutional leg")
            asset(item.asset)

        possible = {}
        for key, org in self.organizations.items():
            members = set(org.members)
            if (org.admin not in seats or len(members) != len(org.members) or
                    not members <= seats or set(org.posts.values()) - {None} - members):
                raise ValueError(f"{key}: invalid organization")
            possible[key] = members | {r.target for r in self.rules.values()
                                      if isinstance(r, Membership) and r.org == key and r.op == "join"}

        def office(item):
            org = self.organizations.get(item.org)
            if not org or item.post not in org.posts:
                raise ValueError("unknown post")
            return org

        operations = set()
        for key, ob in self.obligations.items():
            leg(ob)
            if ob.due >= horizon:
                raise ValueError(f"{key}: due outside horizon")

        used = set()
        production = Counter()
        for key, r in self.rules.items():
            if len(set(r.action)) != len(r.action) or used.intersection(r.action):
                raise ValueError(f"{key}: repeated institutional action")
            used.update(r.action)
            if any(not actions.get(a) for a in r.action):
                raise ValueError(f"{key}: missing institutional action")
            owners = set().union(*(actions[a] for a in r.action))
            if not owners <= seats:
                raise ValueError("unknown institutional actor")
            if isinstance(r, Authorized):
                options = []
                for slot in r.requires:
                    if isinstance(slot, Person):
                        options.append(owners & {slot.person})
                    else:
                        office(slot)
                        options.append(owners & possible[slot.org])
                if not matching(options):
                    raise ValueError(f"{key}: insufficient distinct potential signers")
                if isinstance(r, Transition):
                    if r.obligation not in self.obligations:
                        raise ValueError("unknown obligation")
                    operations.add((r.obligation, r.op))
                elif isinstance(r, AssetTransfer):
                    for item in r.legs:
                        leg(item)
                else:
                    who = r.target if isinstance(r, Production) else r.source
                    if who not in seats:
                        raise ValueError("unknown asset holder")
                    asset(r.asset)
                    if isinstance(r, Production):
                        production[r.asset] += horizon * r.amount
                continue

            org = self.organizations.get(r.org)
            if org is None or (not isinstance(r, Dismissal) and r.target not in seats):
                raise ValueError("unknown organization or target")
            if not isinstance(r, Membership):
                office(r)
                if not isinstance(r, Dismissal) and r.target not in possible[r.org]:
                    raise ValueError("target cannot be a member")
            if isinstance(r, Delegation):
                permission = self.rules.get(r.permission)
                if not (owners & possible[r.org] - {r.target} and isinstance(permission, Authorized)
                        and any(isinstance(s, Office) and s.delegable and
                                (s.org, s.post) == (r.org, r.post) for s in permission.requires)):
                    raise ValueError(f"{key}: invalid delegated permission")
            elif org.admin not in owners:
                raise ValueError("no administrative actor")
        for key in self.obligations:
            if not all((key, op) in operations for op in ("reserve", "approve")):
                raise ValueError(f"{key}: incomplete obligation")
        for name, amount in production.items():
            if asset(name) + amount > MAX:
                raise ValueError(f"{name}: production exceeds exact account bound")
