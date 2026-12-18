# MEGUMI 2.0.0rc8 | Shared deterministic channels

Local candidate only. Verify SHA256SUMS and manifest.json, then test the
wheel in isolation. Use the matching browser-sdk.zip and manifest as a unit.
All three schemas, action_menu.js and the rc7 pair declarations are unchanged.
See RC7_MIGRATION.md for authoring. No world rewrite or symbol renumbering
is required. Preserve the original compact source for saves.

Run `python -I wide_probe.py` beside pair_probe.py with MEGUMI_SANDBOX_MODE=1.
The example declares eight actors, eight physical steps, three places, 24 moves,
56 ordered pairs with four public verbs each, six separate role actions and idle.
It keeps 32 addressed symbols plus six distinct public symbols. All 255 logical
IDs remain available to the rules. The widest owned repertoire has 33 IDs.
The additional private run uses the same alphabet size to exercise routing.
Expected V4 fingerprints also measured with the trusted rc7 wheel are
`4269d0dff8171193bc44b213551bf5ca` (public) and
`e0978f0edd7b706b488eebdcadeaef90` (private).

## Scope of the admission proof

For factored worlds beyond 32 symbols, the extra path requires standard
bindings and a provable common identity across all three channel layers.
Keep content fidelity and visibility at one, with no distortion, contact-only
receivers, per-edge noise declarations, custom matrices, noise priors or
conditional modifiers. The check includes effective overrides. Discovery
may still vary by directed edge. Existing ordinary and phased paths remain.
The engine never discards an option, merges symbols, or disables a guard.

* With W = signal_count + 1 including absorbing contact and T physical steps,
  reserve W³ × T ≤ 524288 before allocating. For this workload 39³ × 8 =
  474552. At eight steps, 39 declared symbols still fit and 40 fail.
  This conservative reserve includes room for a cubic pass. Actual execution
  uses one immutable W² matrix across all edges and layers. Each sampled
  identity row has one entry. Local solver scoring avoids matrix products.
* The example allocates 1521 matrix cells. A separate dense matrix per
  edge and layer would allocate 255528 cells. Expanded channel observation
  is charged separately at both endpoints. Here 2 × 56 × 1521 = 170352
  cells per layer exceeds 32768, so requesting that projection is rejected.
  Authorized information, actions and social receipts remain available.
* Existing resource, menu, family and graph bounds still apply. The example
  uses 448 of 512 edge-steps. Audit probes use the compiled seat repertoire.
  The solver and audit do not need access to hidden realized submissions.

Test the actual product browser, attribution, save and load paths separately.
The SDK gate runs Node Pyodide and CPython on independent declarations.
