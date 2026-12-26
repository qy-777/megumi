const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");
const crypto = require("node:crypto");

async function run() {
  const dir = path.resolve(process.env.PYODIDE_DIR);
  const py = await require(path.join(dir, "pyodide.js")).loadPyodide({indexURL: dir + path.sep});
  const manifest = JSON.parse(fs.readFileSync("dist/manifest.json"));
  await py.loadPackage(manifest.requires);
  py.unpackArchive(new Uint8Array(fs.readFileSync("dist/browser-sdk.zip")), "zip");
  const runtime = py.FS.readFile("megumi_browser_runtime.zip");
  assert.equal(crypto.createHash("sha256").update(runtime).digest("hex"),
               manifest.sha256["megumi_browser_runtime.zip"]);
  py.unpackArchive(runtime, "zip");
  for (const f of ["tests/test_institutions.py", "tests/authority_probe.py",
                   "examples/institutions/preflight.py", "tools/institution_vectors.py"]) {
    py.FS.mkdirTree(path.posix.dirname(f));
    py.FS.writeFile(f, fs.readFileSync(f));
  }
  const rows = JSON.parse(await py.runPythonAsync(
    "import json,runpy\njson.dumps(await runpy.run_path('tools/institution_vectors.py')['vectors']())"));
  const expected = JSON.parse(fs.readFileSync("dist/institution-check.local"));
  assert.deepEqual(Object.keys(rows.sessions), Object.keys(expected.sessions));
  for (const [name, row] of Object.entries(rows.sessions)) {
    assert.deepEqual(row, expected.sessions[name]);
    console.log("PASS", name, row.frames.at(-1).fp);
  }
  assert.deepEqual(rows.authority, expected.authority);
  console.log("PASS author preflight and authority", Object.keys(rows.authority.cases));
}
run().then(() => process.exit(0)).catch(e => {
  console.error(String(e).slice(-1600));
  process.exit(1);
});
