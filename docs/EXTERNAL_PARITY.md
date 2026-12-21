# Check an independent implementation against an installed SDK

Use the SDK wheel in a fresh environment. These small, synthetic fixtures contain privileged history. Never feed them into a policy or forward them as player data. The embedding host authorizes each requested seat and all use of the full wire.

## Which contract to install

* engine-v1.1.0 is a stable release. It lacks World.capabilities and the private candidate extensions below.
* engine-v2.0.0rc23 is a public release candidate. It includes the WorldKit rotation repair. Keep its release wheel and browser manifest together.
* The local 2.0.0rc24.dev3 research build descends directly from rc23 via dev1 (organization), dev2 (joint reception) and dev3 (effective discovery). Pin the exact version **and** its wheel digest. Do not publish or substitute this private build for a public release. For historical reproduction keep the original environment. No change to the simulation, schemas, hash domain or wheel is needed for these checks.

On an installed dev3 environment run the two standalone files from any working directory. No SDK checkout or test framework is required.

    python -I contract_vectors.py > vectors.json
    python -I receipt_vector.py

In a source checkout the files live in tools/. Use Python without optimization. The first file rejects drift from the pinned synthetic vectors and writes a JSON object. The second prints two JSON lines for trusted native directory loading. It can also run independently on earlier SDKs. In a browser use the first file's async verify() with the matching overlay. The browser gate runs it in Pyodide.

## Consume one case

Each object has world and samples. Preserve the actor declaration order and use world ID world. For each sample, start with the supplied master seed, episode zero, no stream overrides. Seats are s, r, w. Frame t is before simultaneous submission t. Frame 3 is after settlement. Check each named plan against plans, not just the individual legal entries. Submit per-seat lists indexed by enumeration of world.actors. The examples use materialized plans; for compact menus use the installed public PlanSpace interface. Do not backfill a missing action from the result of another seat in that same step.

Compare budgets, legal actions, feasible plans and seen at each frame. The exported fingerprint is for SDK repeatability. Another implementation should compare the observable quantities directly before attempting byte identity. Events are private rows from World.joint_audit(wire, authorized=True), keyed by step, source, event, target. One pair may have multiple events. discoveries is the OR of their final discoveries. A signal action may fail delivery. A missing route may have no row. Absence of a row is not proof the sender did nothing.

* blank and work have no emission. Only work costs one unit. A passed detection gate with no emission is silent. miss submits both work and send for two units despite non-delivery. The observer's frame is unchanged across these three cases.
* contact exposes sender and time to w but withholds content. A contact is not anonymous. In clear, zero is actual content. Only receiving zero licenses r to acknowledge at the next decision. s learns of the reply one decision later. Its original action alone is not confirmation.
* out, base and in deterministically invert the bit at exactly one stage. The same final symbol can hide different private [value, expression, transport, interpretation] traces. In broadcast the same binary expression draw is used on both links. With independent equal rows and fidelity one half, each ordered pair has probability one quarter. Broadcast gives probability one half to each diagonal pair and zero elsewhere. Six seeds are replay witnesses, not estimates of the law. Discovery and other stages here are deterministic. Explicit stage groups and per-inbox conflict erasure have separate semantics, described in N28.md.
* The native folder vector exercises events.receipt_visible in manifest.json. The declaration is not part of the single-document upload. Under dev3 even with receipts enabled only the zero signal earns a receipt. Earlier versions may report two false receipts for idle and work. In dev2 alone joint_audit could also report false discovery without receipts enabled. Keep raw traces for historical audits, but never infer discovery from trace presence. Compare the actual event observation with the absent marker.

For structure assembly use megumi.organization.compile_structure, not a parallel runtime. For the host, World.capabilities reports projection provenance, overridden slots, resource axes, physical hash and wiring. It cannot certify an external solver, a custom hook, a distribution estimate or a claim about unseen evidence. Use World.observe per seat. WorldKit audit_events is an author action summary (one-based step, includes non-signal actions); the native event audit is per receiver and zero-based. Do not join on row number. When no SDK probability API is available, label outputs as analytical laws or seeded samples. No probability or optimality claim follows from replay alone.
