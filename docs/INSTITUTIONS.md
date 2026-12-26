# Institutional worlds in 2.3.0

Install the wheel and its matching browser overlay in separate test environments. Start with the [runnable example](WORLDKIT.md) and its JSON inputs. Parse JSON with duplicate-key rejection before supplying a dictionary. The trust boundary is a validated author document and a trusted host. Never give a seat the world, another menu, audit payload, or shared test plans.

    w,names,menu,signals = compile_institutions(document)
    h = EvidenceHost(w,17)
    view = h.observe(role)
    # Only show choices in view["plans"]. Translate a native task with
    # document["actions"][menu[role][choice]["index"]]["id"].
    h.advance(step=t,plans=complete_batch)
    # At terminal, privileged only
    a = h.audit(authorized=True)
    EvidenceHost.verify(w,a,trusted_digest=separately_kept_anchor,authorized=True)

Both symbols are public in megumi.worldkit. Save the digest separately on initial trusted execution. Use advance_async and verify_async in an event loop. The ordinary wire from export replays the expanded actions via w.replay; its history_fingerprint must equal h.fingerprint. Only evidence verification recomputes the control policy and journal. Direct raw sessions do not enforce host policies. Reject stale bindings at the consumer. Reconstruct from the complete trusted input prefix on a fresh host when resuming; do not restore from views. No new save file API.

## Author contract

Use megumi-institutions/1, a single location, one slot, fixed people, private repeatable instantaneous task intents, cost=gain=0. No additional effects, stock edits, deals, processes, joint costs, or score awards. Unused ordinary done flags do not establish settlement. Supply budgets stay separate. On an asset declaration with id 0, s0r1 means seat r1 owns spendable units. Never copy it into a meter. Transitions and transfer legs name exact parties and asset. Each rule is explicit authority over just that operation including all its legs. Modeler must check these grants. It is possible to grant someone authority over another account. A fixed administrator may appoint, dismiss, add and remove members. One successful governance change per org per step. No transitive delegation.

Use distinct ASCII alphanumeric keys starting with a letter (1–8 chars). Each rule action is an undirected numeric author task ID. Its owners can submit attempts including ones currently lacking rights. The compiler expands all such seat-specific actions. One submitted actor cannot satisfy two requirements of one rule. Opening authority determines the result. Authorized journal rows are [institution,id,operation,status,witnesses,legs]. A failed attempt spends a step. A malformed batch does not. Due obligations run first, then highest priority and ascending ASCII rule ID. Authors control ties. All credits become spendable next step. Use escrow_job plus free balances in totals. Cancellation and approval compete in the same ordering. Production and consumption record signed deltas. A reserved obligation approved before D pays once at D, otherwise refunds the original account. A late reservation may have no remaining window for approval.

For the example, the obligation always charges r1 and pays r5. The sign rule requires the team lead (direct delegation allowed for sign only) plus r4 on the same step. For a named responsibility replace its first requirement with {"person":"r1"}, remove give and take rules and idle those actions, as in fixture(person). Switching a post never moves assets. Public organization keys mem_ORG_SEAT, post_ORG_POST (0 vacant, seat number + 1 otherwise), grant_RULE_REQUIREMENTINDEX_SEAT (zero-based), phase_JOB (0 open, 1 funded, 2 approved, 3 paid, 4 refunded, 5 cancelled). To display a post build {person["id"]+1:person for person in document["people"]} and show 0 as vacant. Only account owner sees its free and escrow amounts. Public phases may allow inference.

Use a directed action ID in relayActions. A controlled step exposes only ["@auto"] to that seat. A control maps received symbol strings to author action IDs or "idle", with mandatory "*" fallback. Read newest eligible event from specified sender by (turn,ID) ascending, taking the last. Missing content idles. A manual send can include references={role:earlier_received_id}. claims={role:label} is only an unverified audit assertion. Neither modifies wire parentage. Compare payload.batches reads, claims, declarations, delivery and journal separately. A trusted audit is not network authentication or proof of subjective intent.

## Reproduction

Follow the [installed-wheel and browser checks](WORLDKIT.md#release-maintenance).
