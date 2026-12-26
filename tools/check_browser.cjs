const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const root = path.resolve(__dirname, "..");
const read = name => fs.readFileSync(path.join(root, name));

async function check() {
  if (!process.env.PYODIDE_DIR) throw Error("Set PYODIDE_DIR to a local Pyodide distribution");
  const dir = path.resolve(process.env.PYODIDE_DIR);
  const manifest = JSON.parse(read("dist/manifest.json"));
  for (const [name, digest] of Object.entries(manifest.sha256)) {
    assert.equal(createHash("sha256").update(read("dist/" + name)).digest("hex"), digest);
  }
  const { loadPyodide } = require(path.join(dir, "pyodide.js"));
  const py = await loadPyodide({indexURL: dir + path.sep});
  await py.loadPackage(manifest.requires);
  py.unpackArchive(new Uint8Array(read("dist/megumi_browser_runtime.zip")), "zip");
  assert(!('ui.schema.json' in manifest.sha256));
  py.FS.writeFile("pure_world_probe.py", read("tests/pure_world_probe.py"));
  const pure = await py.runPythonAsync(`
import runpy, json
json.dumps(await runpy.run_path("pure_world_probe.py")["pure_world"]())
`);
  assert.deepEqual(JSON.parse(pure), ["6c6c1ddfb93062214917ff76b58d0989", "d7974df75e803f8ec2aaf63e72577dd3"]);
  console.log("PASS Pyodide pure world without presentation imports");
  py.runPython(read("tests/vector_check.py").toString());
  py.FS.writeFile("capacity_probe.py", read("tests/capacity_probe.py"));
  const capacityVectors = await py.runPythonAsync('json.dumps(await runpy.run_path("capacity_probe.py")["capacity"]())');
  assert.deepEqual(JSON.parse(capacityVectors), JSON.parse(read("tests/capacity_vectors.json")));
  console.log("PASS capacity vectors");
  py.FS.writeFile("resources_probe.py", read("tests/resources_probe.py"));
  const cases12 = Object.fromEntries(fs.readdirSync(path.join(root, "tests/resources"))
    .filter(f => f.endsWith(".json")).map(f => [f.slice(0, -5), JSON.parse(read("tests/resources/" + f))]));
  py.globals.set("cases12", JSON.stringify(cases12));
  const v12 = await py.runPythonAsync('json.dumps(await runpy.run_path("resources_probe.py")["verify_portable"](json.loads(cases12)))');
  assert.deepEqual(JSON.parse(v12), JSON.parse(read("tests/resources-vectors.json")));
  console.log("PASS WorldKit resources and evidence");

  py.runPython("from megumi.kernel.sandbox import effective\nassert effective(False)");
  py.runPython("from megumi import parse_interventions\nassert parse_interventions([dict(op='clamp_budget',actor=0,amount=1)]).ops[0].active(0)")
  const menu = await import('data:text/javascript;base64,' + read('dist/action_menu.js').toString('base64'));
  const space = JSON.parse(await py.runPythonAsync(`
import json
from megumi import World, HumanSeat
async def bounded():
    w = World.from_yaml('''rounds: 1
actors: {a: {budget: 0, require_action: true}}
actions: [{id: call, signal: 0, cost: [0,0], max_per_step: 2}]
runtime: {compact_plans: true}
''')
    s = w.session(7, seats={'a': HumanSeat()})
    view = w.observe(s, 'a')
    assert view.legal == ['call'] and w.capabilities()['projection'] == 'standard'
    async for event in s.stream(actions={0:['call','call']}):
        pass
    assert len(w.replay(w.export(s))[0].events[0]) == 2
    return json.dumps(view.space)
await bounded()
`));
  assert.deepEqual([...menu.planMenu([], ['call'], space).next], ['call']);
  assert.equal(menu.planMenu([], ['call','call'], space).next.size, 0);
  assert.equal(menu.planMenu([], ['call','call','call'], space).exact, null);
  py.FS.writeFile("rc2_examples.py", read("docs/rc2_examples.py"));
  const initial = JSON.parse(read("tests/fixtures/initial.json"));
  py.globals.set("sample_wire", JSON.stringify(initial.wire));
  const wire = await py.runPythonAsync(`
import json, runpy
cases = runpy.run_path('rc2_examples.py')
from megumi import World, history_fingerprint
bundle = json.loads(sample_wire)
assert history_fingerprint(World.from_yaml(cases['WIRE']).replay(bundle)) == bundle['fingerprint']
json.dumps(await cases['wire']())
`);
  assert.deepEqual(JSON.parse(wire), initial.wire);
  console.log("PASS Pyodide cross-runtime replay");
  await py.runPythonAsync(`
for source in (cases['WIRE'].split('runtime:')[0], cases['WIRE']):
    world = World.from_yaml(source)
    for streams in (None, {'policy': 2**64-1}):
        for seed, episode in ((True, 0), (1.0, 0), (1, False), (2**64, 0), (0, 2**32)):
            try:
                world.session(seed, episode=episode, streams=streams)
            except ValueError:
                continue
            raise AssertionError('invalid coordinates accepted')
        s = world.session(2**64-1, episode=2**32-1, streams=streams)
        result = await cases['finish'](world, s)
        assert result['master_seed'] == 2**64-1 and result['episode_id'] == 2**32-1
`);
  console.log("PASS Pyodide strict coordinates");
  py.FS.writeFile("phased_probe.py", read("tests/phased_probe.py"));
  const phased = await py.runPythonAsync("await runpy.run_path('phased_probe.py')['verify_phases']()");
  assert.equal(phased, "7342bbe3306722fa04d2b106e51ded04");
  console.log("PASS Pyodide phased sandbox", phased);
  const separate = await py.runPythonAsync("await runpy.run_path('phased_probe.py')['verify_separate']()");
  assert.equal(separate, "b95a3ad706a86acecda59d4671286b2c");
  console.log("PASS Pyodide disjoint menus", separate);
  py.FS.writeFile("pair_probe.py", read("tests/pair_probe.py"));
  await py.runPythonAsync(`
pair = runpy.run_path("pair_probe.py")
pair['many']()
for n, public, fingerprint in [
    (6, False, '86188956a8e68da5de6d4655f677e2ef'),
    (7, False, '02bf4177b13feff2645abe5742851830'),
    (8, False, '53899b97169c6bf0b3e2c8387861fc80'),
    (8, True, '8c9cb5e97afbb99fe6b6f795e03ea722')]:
    assert (await pair['verify'](n,public))['fingerprint']==fingerprint
`);
  console.log("PASS Pyodide directed families and compact menus");
  py.FS.writeFile("wide_probe.py", read("tests/wide_probe.py"));
  await py.runPythonAsync(`
wide = runpy.run_path("wide_probe.py")
assert await wide["verify"]() == "4269d0dff8171193bc44b213551bf5ca"
assert await wide["verify"](False) == "e0978f0edd7b706b488eebdcadeaef90"
from megumi.kernel.guards import audit_bindings
from megumi.kernel.sandbox import SandboxLimitError
d = wide["document"]()
assert audit_bindings(World.from_yaml(json.dumps(d)).bindings)["status"]=="ok"
d["runtime"]["observation"]=["channel"]
try:
    World.from_yaml(json.dumps(d))
except SandboxLimitError:
    pass
else:
    raise AssertionError("unbounded matrix projection")
`);
  console.log("PASS Pyodide wide identity, audit and projection bound");
  py.FS.writeFile("exchange_probe.py", read("tests/exchange_probe.py"));
  await py.runPythonAsync(`
exchange=runpy.run_path("exchange_probe.py")
for prior,stock,fp in [(False,2,'58078136160f6f435d283d02372125a1'),
                       (False,0,'e1981dc0a0bf28006f51cf151cadd82b'),
                       (True,1,'f5b5ea3e0e533a1479c0283d83215df3')]:
    assert await exchange['verify'](prior, stock)==fp
await exchange['reception']()
await exchange['host']()
from megumi import LLMSeat
try:
    await LLMSeat(valuation_keys=['v']).decide({},[('idle',)],config={},budget=None)
except SandboxLimitError as error:
    assert error.status==403
else:
    raise AssertionError('external model in sandbox')
`);
  console.log("PASS Pyodide atomic exchanges, receiver modes and network denial");
  py.FS.writeFile("response_probe.py", read("tests/response_probe.py"));
  const response = await py.runPythonAsync("await runpy.run_path('response_probe.py')['verify']()");
  assert.equal(response, "016f0251761b92cf5a0acb73556322cc dcd2aaa7d201520f01fa0df92efc03da");
  console.log("PASS Pyodide response phases, competing invitations and explicit input", response);
  py.FS.writeFile("history_probe.py", read("tests/history_probe.py"));
  const historyTrace = await py.runPythonAsync("await runpy.run_path('history_probe.py')['verify']()");
  assert.equal(historyTrace, "99e048eaff26be1cdf193aec131fc425 97673a83de3f146c7e559533cd261e6e 1d1e8a6598ecfc5474d406b10eb33dca");
  console.log("PASS Pyodide history, private outcomes and branch", historyTrace);
  py.FS.writeFile("work_probe.py", read("tests/work_probe.py"));
  const workTrace = await py.runPythonAsync("await runpy.run_path('work_probe.py')['verify']()");
  assert.equal(workTrace, "939e0ab54298b05410df879e1b41ad01 51d6048f075e0b8daddb7fb25960579e 9cf3d737fa44eae8b8d831845d7d0edc 27631bea7625c791343fdb6ba0c6322d 9880259a02ad3bb23db4d826be6eb88c");
  console.log("PASS Pyodide sparse menus, time gates, replay, stable priority draws", workTrace);
  py.FS.writeFile("channels_probe.py", read("tests/channels_probe.py"));
  py.FS.writeFile("bounded_probe.py", read("tests/bounded_probe.py"));
  const grantTrace = await py.runPythonAsync("await runpy.run_path('bounded_probe.py')['verify_grant']()");
  assert.equal(grantTrace, "69e1e8543eadee08441fc26da029f604");
  console.log("PASS Pyodide bilateral grant, direct query and revocation", grantTrace);
  const boundedTrace = await py.runPythonAsync("await runpy.run_path('bounded_probe.py')['verify']()");
  assert.equal(boundedTrace, "fd8d7c5eee6989de9137fa448e9f2ef7 191d15060eb771f8bd29fc0ed73ac05a");
  console.log("PASS Pyodide bounded domains and sparse channels", boundedTrace);
  const channelTrace = await py.runPythonAsync("await runpy.run_path('channels_probe.py')['verify']()");
  assert.equal(channelTrace, "f0f5c7c02fdb5793a00cd3ef1f968c38 69fb8cde9b14a2bd8f837ad696e4842f");
  console.log("PASS Pyodide channel evidence, receipts and replay", channelTrace);
  py.FS.writeFile("project_probe.py", read("tests/project_probe.py"));
  const projectTrace = await py.runPythonAsync("await runpy.run_path('project_probe.py')['verify']()");
  assert.equal(projectTrace, "7aa58929d5cae68684f17ca78397dafb");
  console.log("PASS Pyodide author modules, rule audit and native transit", projectTrace);
  py.FS.writeFile("utility_probe.py", read("tests/utility_probe.py"));
  const utility = await py.runPythonAsync("await runpy.run_path('utility_probe.py')['verify']()");
  assert.equal(utility, "9e28775644f0cb8c197f3a25bff7e05e");
  console.log("PASS Pyodide symmetric utility, plans, hidden outcomes, delegated inputs", utility);
  py.FS.writeFile("relations_probe.py", read("tests/relations_probe.py"));
  const relations = await py.runPythonAsync("await runpy.run_path('relations_probe.py')['verify']()");
  assert.equal(relations, "9f8e4f411ebb10b0c4ea97116a0d2f4d");
  console.log("PASS Pyodide private directional records, selection and restore", relations);
  py.FS.writeFile("binding_probe.py", read("tests/binding_probe.py"));
  py.FS.writeFile("audience.json", read("examples/organization/audience.json"));
  const binding = await py.runPythonAsync("await runpy.run_path('binding_probe.py')['verify']('audience.json')");
  assert.equal(binding, "e4e7016d229122e6ee09a3afe15f4c0d");
  console.log("PASS Pyodide binding gates and report replay", binding);
  py.FS.writeFile("worldkit_probe.py", read("tests/worldkit_probe.py"));
  const kit = await py.runPythonAsync("await runpy.run_path('worldkit_probe.py')['verify']()");
  assert.equal(kit, "cf7248217da0ce6036b029086346cad8");
  py.FS.writeFile("network_probe.py", read("tests/network_probe.py"));
  py.FS.writeFile("network.json", read("examples/network.json"));
  const network = await py.runPythonAsync(
    "await runpy.run_path('network_probe.py')['verify'](json.loads(open('network.json').read()))"
  );
  assert.equal(network, "20ff41b92dadcd78e371a1929b2b33cf8eeda8011102cb269cafc301c3b0551a");
  console.log("PASS Pyodide network projections, consent and replay", network);
  console.log("PASS Pyodide worldkit private request, conditional policy and replay", kit);
  py.FS.writeFile("long_session_probe.py", read("tests/long_session_probe.py"));
  const longSession = await py.runPythonAsync("await runpy.run_path('long_session_probe.py')['verify']()");
  assert.equal(longSession, "65033fbf5684328290aef753cae19f71");
  console.log("PASS Pyodide long sessions, compound evidence and process rechecks", longSession);
  py.FS.writeFile("planning_probe.py", read("tests/planning_probe.py"));
  const plan = await py.runPythonAsync("await runpy.run_path('planning_probe.py')['verify']()");
  assert.equal(plan, "7ff436bc4cc0fbfdc6247c002110aa77");
  console.log("PASS Pyodide private rolling plan, decline and branch", plan);
  py.FS.writeFile("cycle_budget_probe.py", read("tests/cycle_budget_probe.py"));
  const cyc = await py.runPythonAsync("await runpy.run_path('cycle_budget_probe.py')['verify']()");
  assert.equal(cyc, "0bf19e6309ba246650ce41869a59e958");
  console.log("PASS Pyodide cycle budget, delayed effect, resume and fast-forward", cyc);
  py.FS.writeFile("commitment_probe.py", read("tests/commitment_probe.py"));
  const commitment = await py.runPythonAsync("await runpy.run_path('commitment_probe.py')['verify']()");
  assert.equal(commitment, "18919d76e1e273993537a8849f5a6c80");
  console.log("PASS Pyodide partial commitment, contact, restore and replay", commitment);
  py.FS.writeFile("speech_probe.py", read("tests/speech_probe.py"));
  const speech = await py.runPythonAsync("await runpy.run_path('speech_probe.py')['verify']()");
  assert.equal(speech, "18b869be4b643d28f998512b11263cf4");
  console.log("PASS Pyodide event-bound speech, private restore and physical replay", speech);
  for (const name of ["lab", "benchmark", "encounters"]) {
    const actual = await py.runPythonAsync(`
import json, runpy
cases = runpy.run_path('rc2_examples.py')
json.dumps(await cases['${name}']())
`);
    assert.deepEqual(JSON.parse(actual), initial[name]);
    console.log("PASS Pyodide sampler", name);
  }
  py.FS.writeFile("organization_probe.py", read("tests/organization_probe.py"));
  const org = await py.runPythonAsync("import json, runpy\njson.dumps(await runpy.run_path('organization_probe.py')['verify']())");
  assert.deepEqual(JSON.parse(org), ["8687b2482414dcd38dee46bc6708ec37","8d383c93b0c5d68d122429edb9546cab","11a99dc67e14019bfd59134611ecac95","61653db595c4a2a88e11c492f8857f30"]);
  console.log("PASS Pyodide organization", org);
  py.FS.writeFile("host_probe.py", read("tests/host_probe.py"));
  const host = await py.runPythonAsync("await runpy.run_path('host_probe.py')['verify'](runpy.run_path('organization_probe.py')['example'])");
  assert.equal(host, JSON.parse(org)[0]);
  console.log("PASS Pyodide host decision batch and replay", host);
  py.FS.writeFile("joint_probe.py",read("tests/joint_probe.py"));
  const joint = await py.runPythonAsync("await runpy.run_path('joint_probe.py')['verify']()");
  assert.equal(joint,"fc4a2c8fe25b5c6a3258d2d175ca9ac7");
  console.log("PASS Pyodide joint inbox",joint);
  py.FS.writeFile("n29_probe.py",read("tests/n29_probe.py"));
  const events29 = await py.runPythonAsync("await runpy.run_path('n29_probe.py')['verify']()");
  assert.equal(events29,"2077cb9b45a9ae033df0b8499bce814b02ad63332ef55661c6efe4b52f9ea433");
  console.log("PASS Pyodide event evidence",events29);
  py.FS.writeFile("contract_vectors.py", read("tools/contract_vectors.py"));
  await py.runPythonAsync("await runpy.run_path('contract_vectors.py')['verify'](); None");
  console.log("PASS Pyodide external contract samples");
  const vectors = JSON.parse(read("tests/fixtures/physical.json"));
  for (const [name, expected] of Object.entries(vectors)) {
    py.globals.set("source", read("examples/" + name).toString());
    py.globals.set("world_id", path.parse(name).name);
    py.globals.set("frozen", JSON.stringify(expected));
    await py.runPythonAsync("import json\nawait verify(source, world_id, json.loads(frozen))");
    console.log("PASS Pyodide", name, ...expected);
  }
}
check().catch(error => {console.error(error); process.exitCode = 1;});
