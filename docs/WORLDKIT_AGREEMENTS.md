# WorldKit bilateral authorizations and received meanings

Add a private ask to the usual world. Its explicit ID names one instance per unordered pair. Both participants receive an authoritative record on acceptance, even when delivery of the reply is suppressed. Other seats cannot inspect the record. This mode requires both participants to have access to it.

```json
{"id":7,"kind":"ask","owners":[1,3],"targets":[2],"place":-1,"near":false,
 "public":false,"follow":false,"cost":1,"price":1,"gain":0,"reward":0,
 "agreement":{"cancelCost":1},"semantics":{"topic":"review"}}
```

An ask delivered as content enables the recipient's usual next-step yes/no response. Missing and contact-only events do not. A private `dissolve` action is legal for either participant while active. Simultaneous yes actions assign the same active state. Simultaneous cancellations assign the same closed state. Each actual action pays its own cost. Hold, follow, meter changes and nonzero gains or rewards are excluded. The ordinary done flag retains completion history after cancellation. For renewal or independent business use another action ID. Only new instances can reopen a closed pair.

For a review task owned by seat 2, add `"authorizations":[{"action":7,"peer":1},{"action":7,"peer":3}]`. Both grants must be active at step start. Cancellation takes effect next step. A rule on seat 2 can select `"kind":"dissolve","action":7,"peer":1` with `"checks":[{"kind":"agreement","ref":7,"peer":1,"value":1}]`. Values 0, 1 and 2 mean never active, active and closed respectively. Each referenced pair must include this seat.

`megumi.worldkit.memory_for(document, names, signals, view.info)` returns an events list in observation order and agreements containing action, peer (seat name) and active. Count active rows for the current total. Use only the authorized seat's view, with the same immutable document and signal table as on compilation. Rebuild from the prefix on reconnect. The sequence number is relative to that prefix. A delivered ask or task carries the decoded action's optional semantics (up to eight named strings of 1–64 characters). These are bounded public action meanings. They enter the replay configuration. Contact has no semantics. Inferred intent or beliefs stay local to the policy. See `tests/test_agreements.py` for session examples.
