# Consent and reporting lines in WorldKit dev8

## Institutional assumptions

A conservation workshop can accept a visiting conservator without renegotiating
every apprentice's contract. Authority attaches to a direct reporting line.
Only the conservator and proposed supervisor must agree. A supervisor can
release a direct report. A report can leave unilaterally. Descendants keep
their immediate contracts and may independently exit. This particular design
allows a whole workshop to merge by attaching its root, or split at any edge.
It does not implement arbitrary coalition votes, partial partitions outside
subtrees, transferable offices, strategic preferences or equilibrium selection.

Let p map each seat to one supervisor or -1. A valid state is acyclic with
at most span direct reports per seat. Pending applications q have the same
domain and last one decision. Appointments A are a subset of nonroots.
Dispatch i to j is permitted iff p(j)=i or both p(i)=j and i belongs to A.
Replacing p(j) with i creates a cycle exactly when following supervisors
from i reaches j. Each transfer checks that path and updates loads before
the next transfer. Cuts preserve acyclicity. Each new snapshot independently
checks the invariant with Python graphlib. NetworkX tests enumerate all
four-seat single transfers. There is no rank restriction on choosing a boss.

~~~python
from megumi.worldkit import Forest

f = Forest((-1, -1, 1), span=2)
f, audit = f.step({1: ("apply", 0)})
assert f.view(0)["requests"] == (1,)
f, audit = f.step({0: ("accept", 1)})
assert f.permits(0, 1) and not f.permits(1, 0)
f, audit = f.step({0: ("appoint", 1)})
assert f.permits(1, 0)
f, audit = f.step({1: ("leave", -1)})
assert f.parent == (-1, -1, 1) and not f.permits(1, 0)
~~~

## Simultaneous commands

One tuple per acting seat. Omission means wait. Targets are other seat
indices except leave, which takes -1. Malformed batches raise ValueError
without modifying state. Valid but inapplicable commands have no effect.
The host receives applied command tuples (operation, actor, target).

1. Cut leave and dismiss edges. Record new applications and explicit reject
   decisions against prior requests. Silence also expires a request.
2. Match accept against the prior request. A new apply or leave by the
   applicant cancels that consent. Dismissal by the old supervisor allows
   transfer. Process in increasing applicant index, skipping cycles, existing
   edges and full supervisors. An unsuccessful transfer preserves any uncut
   old edge. Reindexing can change contested outcomes. This priority is a
   modeling assumption and may bias comparative experiments.
3. Clear offices on changed edges. Only an unchanged immediate supervisor
   may appoint or revoke a direct report. Rights apply next turn.

## SDK bridge and information boundary

Use compile_world seat order. After each settled step call

~~~python
f, audit = f.settle(names, menu, session.line.history[-1], bindings)
~~~

Here bindings maps compiled action IDs to operations. The menu supplies
the target peer. Bind at most one peer command per seat per step. Leave
ignores the peer. Only use authenticated, settled records. The host must
validate the mapping before use since an adapter exception cannot roll back
an already settled SDK step. Keep the initial forest, mapping, seat order
and version beside the private replay. Reapply settle to each record from
world.replay(wire). The SDK fingerprint covers the physical replay alone.

[The installed and browser probe](../tests/worldkit_probe.py) binds ask,
yes and finish to an application, consent and departure. A curator has
dispatch permission only between consent and departure. The probe checks
that permission live, tests the bystander's unchanged view and reconstructs
every state from replay.

The host must authenticate each seat and enforce permits before delivering
its own dispatches. Keep the forest, audit, raw SDK records and other seats'
views private. view(i) exposes the immediate parent, children, own office,
appointed children, outgoing application and incoming applicants. Identical
local facts yield identical projections. Changes outside the neighborhood
can affect later outcomes via capacity and cycles. The design makes no
claim of secrecy against inference through these outcomes.

Applications use a separate reliable institutional register. Binding a
signal publishes the filing to its target even if the physical signal was
lost. Use only actions intended to authorize that disclosure. This adapter
does not change physical routing, SDK action legality, charge schedules,
or HostSession. For native gated actions use [bindings](BINDINGS.md).
The two state machines are independent.
