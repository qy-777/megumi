// CI: node check_worldkit_audit.cjs AUDIT_DIR SDK_DIR PYODIDE_DIR
const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");

async function verify() {
  const [bundle,sdk,dist] = process.argv.slice(2).map(x=>path.resolve(x));
  const read = (dir,file)=>fs.readFileSync(path.join(dir,file));
  const hash = bytes=>createHash("sha256").update(bytes).digest("hex");
  const manifest = JSON.parse(read(bundle,"manifest.json"));
  for (const [file,sha] of Object.entries(manifest.sha256)) assert.equal(hash(read(bundle,file)),sha);
  const pin = JSON.parse(read(sdk,"manifest.json"));
  assert.equal(pin.version,manifest.sdk);
  const archive = read(sdk,"browser-sdk.zip");
  assert.equal(hash(archive),manifest.browserSha256);
  assert.equal(pin.sha256["megumi_browser_runtime.zip"],manifest.runtimeSha256);
  const { loadPyodide } = require(path.join(dist,"pyodide.js"));
  const py = await loadPyodide({ indexURL:dist+path.sep });
  await py.loadPackage(pin.requires);
  py.unpackArchive(new Uint8Array(archive),"zip");
  const runtime = py.FS.readFile("megumi_browser_runtime.zip");
  assert.equal(hash(runtime),manifest.runtimeSha256);
  py.unpackArchive(runtime,"zip");
  py.FS.writeFile("worldkit_audit.py",read(bundle,"worldkit_audit.py"));
  for (const file of ["world.json","checks.json"]) py.FS.writeFile(file,read(bundle,file));
  const result = await py.runPythonAsync(`
import json
from worldkit_audit import audit
def get(name):
    with open(name,encoding="utf8") as f:
        return json.load(f)
report = await audit(get("world.json"),get("checks.json"))
d = get("world.json")
d["channels"] = [dict(source=0,target=1,detection=65)]
test = await audit(d,dict(role="r2",seeds=[0,3],masterSeed="seed",streamSeed=0,branches=[dict(step=1,actions=["idle"])]))
for group in ("runs","branches"):
    for row,status in zip(test[group],["absent","content"],strict=True):
        item = test["witnesses"][row["witness"]]
        assert row["masterSeed"] == item["wire"]["master_seed"] == row["seed"]
        assert item["events"][0]["deliveries"][0]["status"] == status
json.dumps(report,allow_nan=False)
`);
  const {summary,runs,branches,witnesses} = JSON.parse(result);
  assert.deepEqual(summary, JSON.parse(read(bundle,"summary.example.json")));
  assert.equal(runs[0].fingerprint,"99e048eaff26be1cdf193aec131fc425");
  assert.equal(branches[0].fingerprint,"1d1e8a6598ecfc5474d406b10eb33dca");
  assert.equal(branches[0].first.r1.actionAt,3);
  assert.equal(witnesses["0"].projections.r1[0].info.visible.env1,undefined);
  console.log("PASS Pyodide",summary.format,summary.passed,branches[0].fingerprint);
}
verify().catch(e=>{ console.error(e);process.exitCode=1; });
