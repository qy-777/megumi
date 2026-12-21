# WorldKit memberships and private reports

The dev7 candidate accepts an optional organization object in a WorldKit document or in one module of a WorldKit project. Check authoring_spec()["capabilities"].get("organization") before loading the input. Older loose document readers can ignore unknown fields, so require this capability before trusting a menu.

~~~python
import json
from pathlib import Path
from megumi import HostSession
from megumi.worldkit import authoring_spec, compile_world

if not authoring_spec()["capabilities"].get("organization"):
    raise RuntimeError("WorldKit organization support required")
doc = json.loads(Path("examples/organization/audience.json").read_bytes())
world, seats, menu, signals = compile_world(doc)
host = HostSession(world, seed=17)
print(host.observe("r7")["plans"])
~~~

Use the installed wheel and run `python -I tests/binding_probe.py` from this checkout. A trusted host authenticates each player and projects only their authorized seat. Keep the document, all-seat descriptors, joint submissions, session and replay private. The compiled descriptors list possibilities. Only the current view supplies legal plans. An invalid batch leaves the step and budgets unchanged.

## Contract

* Define 1 to 64 bindings. Each has a unique integer id in 0..999999, person and writer referencing people, and a boolean active. The author assigns a meaning to each id, such as a seat holding an office or belonging to a group. Only person and writer see its numeric binding<ID> field. These are fixed seats. Group formation and dissolution change rights over those seats.
* Each rule references one unique action id and at least one nonempty list of binding ids. All require entries must be active and all forbid entries inactive before submission. Only an authorized reader may own a gated task. A successful task sets every grant to one and every revoke to zero at settlement. An id may occur in a precondition and an effect. Opposite writes or opposite preconditions within a rule fail validation.
* Rules support immediate single-owner tasks without hidden result predicates. One slot per step and one writer per binding exclude simultaneous competing writes. Independent writers can update disjoint bindings. Use a registrar task with multiple updates for an atomic merger or reassignment. There is no automatic exclusivity, inheritance or revocation across bindings. Model each protected action separately, including the intended recipient via directed tasks with fixed targets. A rule applies to every variant of its action.
* Changes first affect the following step. A report legal at step start can still arrive when its author is removed in that step. Removing authority does not erase observations. Existing inbox conditions refer to delivered symbols, with native detection, distortion and expiry. Consent by multiple parties can use an all condition over private inbox receipts. Messages can be reused within their window and convey no intrinsic proof of truth. State updates do not depend on delivery of the same task's outgoing message.
* This is WorldKit authoring over SDK gates and effects. The [static duty adapter](ORGANIZATION.md) and separate research compilers retain their own input formats. No change to HostSession, the wire schemas, RNG or kernel. No preference, strategic solution or psychological response is implied. Rolling forecasts carry no guarantee of predicting membership changes.

## Two hand checks

In tests/test_bindings.py a registrar maintains three bits in order for 7 in A, 9 in B and 9 in A. Starting at 000, admitting both gives 110. Absorbing B into A gives 101. Splitting restores 110. Both departures return 000. Each operation consumes one energy unit of the registrar.

The [audience example](../examples/organization/audience.json) abstracts a Chongzhen summons. The roles and consent procedure are hypothetical. Seat 4 is the ruler, 7 an official and 9 a countersigner. Each listed task costs its owner one energy unit, starting from eight. Scores stay zero.

| Step | Action ids | Consequence after settlement |
| --- | --- | --- |
| 0 | 4 sends summons 0 to 7 | Only 7 receives the summons |
| 1 | 7 accepts with 1 and 9 countersigns with 5 | Both receipts permit 4 to appoint at step 2 |
| 2 | 4 appoints with 2 | Reporting becomes legal at step 3 |
| 3 | 7 reports with 3 while 4 removes with 4 | 4 receives the report and the office closes |
| 4 and 5 | All idle | Energy is 5, 6, 7 respectively |

The CPython and Pyodide probe checks refused early and late reports, retry, delivery and replay. The fingerprint is e4e7016d229122e6ee09a3afe15f4c0d. Additional tests remove the countersignature and compare the entire outsider view across different private starting states.
