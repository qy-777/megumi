# MEGUMI Engine 2.0.0rc6 | bounded single-choice menus

Local acceptance only. Keep rc5 and production pins intact. Verify SHA256SUMS
and manifest.json, then test the matching wheel and browser archive in isolation.
The three schemas, JS action menu, pure world input contract and replay formats
are unchanged from rc5. No author migration is needed.

## Additional admission proof

The original sandbox checks run first. The existing phased path still accepts
at most 12 work choices per seat. Wider menus require disjoint work action IDs
across seats and the same proof of single choice for every sender. Each seat's
work actions exhaust a common positive resource. Standard engine rules, phase,
graph, action, resource, scan, matrix, turn and code restrictions still apply.

For each receiver, count every action without a one-step receipt requirement
as possible. Group other actions by sender. For each sender take the largest
number of choices enabled by any single observed symbol, including all actions
sharing that symbol. Sum over senders. This uses the actual observed alphabet
after channel noise. Multiple-step predicates are never discounted. Take the
smaller of this bound and the independent state-interval bound for that seat.

Let n be a seat's bound excluding idle, p the largest bound, T physical steps
and C = max(1, edges) times (signal_count + 1) squared. Require all three checks.

* Sum of n(n+3)/2 across all seats at most 1,080 per step. This covers the
  first action and all candidate second actions under canonical enumeration.
* p times T at most 144, even when some seats are inactive.
* p times C times T at most 6,291,456 per layer.

These are conservative admission bounds, not execution time guarantees.
Never disable the sandbox on refusal. The SDK does not remove legal choices.
Retest in the product browser using the matching overlay and host policies.
