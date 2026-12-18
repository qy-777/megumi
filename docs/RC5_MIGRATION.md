# MEGUMI Engine 2.0.0rc5 | pure world boundary

Local candidate. Keep production pins and old archives intact. Check SHA256SUMS,
then match the installed wheel and extracted browser assets to manifest.json.
The browser now carries **three** schemas (world, player_view, replay), the
runtime overlay and action_menu.js. Remove the old UI schema from asset lists
and caches. Do not mix candidates. PlayerView and action_menu.js are unchanged.

## Load and play

```python
from megumi import World, history_fingerprint

w = World.from_yaml("""
rounds: 1
actors: {sender: {budget: 2, send: 1}, peer: {budget: 1}}
edges: [{source: sender, target: peer, detection: 1}]
""", overrides={"noise_base": 0.8})
s = w.session(23, tags={"send": "message"})
view = w.observe(s, "peer")  # Host has authorized this seat.
list(s.events(auto=True))
bundle = w.export(s)
assert history_fingerprint(w.replay(bundle)) == bundle.to_dict()["fingerprint"]
```

Browser hosts use async iteration over s.stream(auto=True). Use World.load
for a single YAML, a directory with world.yaml or scenario.yaml, or a data ZIP.
A modular ZIP needs the root world and its referenced parts, with an optional
name-only manifest. UI sidecars, assets, inline ui, ui_protocol and mixed
archives are rejected. Keep author files separate from the input passed to
Core. Keep MEGUMI_SANDBOX_MODE=1 for untrusted input. Local hook trust rules,
limits and the Pyodide sandbox still apply.

## Who owns what

* World rules include seats, resources, actions and families, signals,
  locations, meetings, visibility, settlement, strategy inputs and finite
  distributions. Keep private goal prompts in their authorized policy scope.
* The host owns display text, portraits, stage, tutorial, theme, recommendations,
  slot counts, saving permissions, takeover authorization and evaluation labels.
  Remove focus, runtime.save_slots, runtime.allow_saves and runtime.allow_takeover.
  The host decides who may call observe, restore or resume. An action marked
  delegated is an explicit human submission subject to the same legality
  checks. A marker grants no authority or additional information.
* UITemplate, SimulationBundle, the UI protocol module, dial and stage models,
  UI parsing, tune and prune have been removed. There is no embedded renderer
  or fallback presentation. Keep existing Studio files under their old SDK
  until the product has implemented its own authoring and validation.
* The SDK accepts omitted, None or empty settings. Nonempty settings fail.
  Resolve selections, presets, seat pruning and edge-specific matrix edits
  in the host before compilation. Validate the resulting complete world.
  Do not strip controls that altered an old experiment. Reconstruct its
  effective inputs under its original SDK first.
* Direct overrides accept numbers in [0,1] for noise_out, noise_base, noise_in,
  reach, visibility, friction, audit, suspicion and verification. The last two
  describe scripted decisions. Inspect World.capabilities()['wiring'] before
  enabling a treatment. Unknown, masked or inactive overrides fail. ACTIVE
  denotes a structural consumer, not a guarantee of a measurable effect.
  A partially overridden layer still honors edge-specific rules.
* Pass optional tags={action_id: label} to session, restore or resume for
  host telemetry. They never enter PlayerView, replay, checkpoint or physical
  fingerprints. Supply them again after takeover. Internal cost classification
  defaults to empty. For the previous convention explicitly pass
  internal_tags=('verify','defense','broadcast') to telemetry_report with
  action_tags, or to BatchRunner with tags. No business preference is inferred.
* The legacy hash domain and constant padding preserve neutral world vectors.
  No UI model is generated. Replay V2–V4 settings must be {} and recorded
  overrides must agree with the compiled world. Treat nonempty old settings
  or hashes bound to UI protocols as legacy. Never edit hashes to force a match.
  Replay, telemetry and checkpoints remain privileged host material.

## Consumer checks

1. Lab: separate presentation in lab/house.py, social.py, workshop.py,
   dispatch.yaml and watch.yaml. Update lab/experiment.py to stop importing
   loader.parse or reading docs['ui']. Pass only validated world data to World
   and retain labels in the host. Review lab/build.py before bundling. Exercise
   masked controls, guest/host views, phase menus and Pyodide replay.
2. Benchmark: runner.py compile_cell and describe must materialize tuning.*
   treatments before World.load and stop using bindings.meta['controls_map'].
   environment.py can forward direct overrides. Preserve treatment provenance,
   validate wiring, compare actual compiled operators and use independent pins.
3. Studio: registry.py and server/app.py, worlds.py and seats.py depend on old
   documents, UI protocol diagnostics and action tag metadata. Replace those
   imports in the product before switching. Audit CLI/UI bundle consumers,
   saved-game authorization and prompt/pose visibility separately.
4. Run python -I rc2_examples.py with lab, benchmark and encounters as separate
   arguments. Compare against initial.json. The included pure_world_probe.py
   is also used in the clean wheel and browser checks. Run it from the handoff
   directory with the installed SDK using the following command.

```sh
python -I -c "import asyncio,runpy; print(asyncio.run(runpy.run_path('pure_world_probe.py')['pure_world']()))"
```

Expected config hash 6c6c1ddfb93062214917ff76b58d0989 and history fingerprint
d7974df75e803f8ec2aaf63e72577dd3. The probes need no credentials or model calls.
