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
  py.runPython(read("tests/vector_check.py").toString());
  py.runPython("from megumi.kernel.sandbox import effective\nassert effective(False)");
  py.runPython("from megumi import parse_interventions\nassert parse_interventions([dict(op='clamp_budget',actor=0,amount=1)]).ops[0].active(0)")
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
