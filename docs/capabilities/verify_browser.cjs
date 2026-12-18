// Use an already downloaded Pyodide distribution and the sealed browser archive.
const fs = require("node:fs");
const path = require("node:path");
const {createHash} = require("node:crypto");
const {execFileSync} = require("node:child_process");
const assert = require("node:assert/strict");
const index = require("./index.json");
const hash = bytes => createHash("sha256").update(bytes).digest("hex");
async function main(){
  const archive = process.argv[2];
  const dir = process.env.PYODIDE_DIR;
  if (!dir || !archive) throw Error("Set PYODIDE_DIR and supply browser-sdk.zip");
  assert.equal(hash(fs.readFileSync(archive)),index.sdk.browser_sha256);
  const menuSource = execFileSync(process.env.PYTHON || "python",
    ["-I","-c","import zipfile,sys;sys.stdout.buffer.write(zipfile.ZipFile(sys.argv[1]).read('action_menu.js'))",archive]);
  const {planMenu} = await import("data:text/javascript;base64,"+menuSource.toString("base64"));
  const vectors=require("./menu.vectors.json");
  for (const {space,checks} of vectors) {
    for (const {picks,next,exact} of checks) {
      const result=planMenu(null,picks,space);
      assert.deepEqual([...result.next].sort(),next);
      assert.deepEqual(result.exact,exact);
    }
  }
  console.log("PASS browser planMenu",vectors.flatMap(v=>v.checks).length);
  const runtime = execFileSync(process.env.PYTHON || "python",
    ["-I","-c","import zipfile,sys;sys.stdout.buffer.write(zipfile.ZipFile(sys.argv[1]).read('megumi_browser_runtime.zip'))",archive],
    {maxBuffer:16*1024*1024});
  assert.equal(hash(runtime),index.sdk.runtime_sha256);
  const {loadPyodide}=require(path.resolve(dir,"pyodide.js"));
  const py=await loadPyodide({indexURL:path.resolve(dir)+path.sep});
  await py.loadPackage(["numpy","pydantic","pyyaml"]);
  py.unpackArchive(new Uint8Array(runtime),"zip");
  for (const f of fs.readdirSync(__dirname).filter(f=>f.endsWith(".json")||f==="verify.py"))
    py.FS.writeFile(f,fs.readFileSync(path.join(__dirname,f)));
  const result=await py.runPythonAsync(`
import json,runpy
json.dumps(await runpy.run_path("verify.py")["verify"]())
`);
  assert.deepEqual(JSON.parse(result).skipped,index.mock_only.slice().sort());
  console.log(result);
}
main().catch(e=>{console.error(e);process.exitCode=1});
