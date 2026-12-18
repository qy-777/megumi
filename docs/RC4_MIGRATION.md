# MEGUMI Engine 2.0.0rc4 | public sandbox admission

Local candidate only. Check SHA256SUMS, then verify the installed wheel and
extracted browser assets against manifest.json. Update the matched assets in
an isolated preview. All four schemas, action_menu.js, rc2_examples.py and
initial.json are unchanged from rc3. Existing worlds need no migration.

The original public envelope still applies. A larger action vocabulary or
alphabet can qualify through a second, conservative check for declarative
worlds with at least two scheduled phases. The engine never truncates a menu.

* At most 12 steps, 12 seats, 32 edges, 128 total actions including a single
  silent action, 96 content symbols and eight named resource axes. No custom
  engine or event declarations. Conditional channel modifiers combined with
  channel observation remain outside this additional envelope.
* At most 9,216 action-seat-step scans. For each actor, every work action
  must consume at least the entire positive starting capacity of a common
  named resource. This rules out pairs and repetitions. Renewal is allowed.
* At most 12 simultaneously possible work alternatives per actor. A sweep of
  half-open availability intervals on each state field gives a conservative
  upper bound. Ungated actions always count. This does not rely on a particular
  time field, historical path, policy or expected state.
* Including absorbing contact, max(1, edges) times (signal_count + 1) squared
  must fit 65,536 cells per layer and 524,288 cell-steps per layer.

The additional bounds are admission checks, not latency guarantees. Keep the
existing request deadlines, solver limits, code restrictions and document
limits. A refusal means the sandbox cannot prove the workload fits. Do not
disable the sandbox. Test the expanded input, all decisions and exported
replay in Pyodide before changing any production pin.
