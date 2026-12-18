"""Build a deterministic Pyodide overlay and wire contracts from a matching wheel."""
import argparse
from hashlib import sha256
import json
from importlib.metadata import version
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

import megumi
from megumi.schemas import ScenarioTemplate, UITemplate
from megumi.schemas.wire import PlayerView, replay_wire

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"


def encode(obj):
    return (json.dumps(obj, indent=2, ensure_ascii=False, sort_keys=True,
                       allow_nan=False) + "\n").encode()


def build(update=False):
    release = version("megumi-engine")
    wheel = DIST / f"megumi_engine-{release}-py3-none-any.whl"
    runtime = DIST / "megumi_browser_runtime.zip"
    installed = Path(megumi.__file__).parent
    with ZipFile(wheel) as whl:
        entries = {p: whl.read(p) for p in whl.namelist() if p.startswith("megumi/")}
    if entries != {p.relative_to(installed.parent).as_posix(): p.read_bytes()
                   for p in installed.rglob("*") if p.suffix in (".py", ".js")}:
        raise SystemExit("installed SDK and wheel differ, rebuild and reinstall")
    schemas = {
        "world": ScenarioTemplate.model_json_schema(),
        "ui": UITemplate.model_json_schema(),
        "player_view": PlayerView.model_json_schema(),
        "replay": replay_wire.json_schema(),
    }
    outputs = [wheel, runtime, DIST / "action_menu.js"]
    for name, schema in schemas.items():
        contract = ROOT / "contracts" / f"{name}.schema.json"
        content = encode(schema)
        if update:
            contract.parent.mkdir(exist_ok=True)
            contract.write_bytes(content)
        if not contract.exists() or content != contract.read_bytes():
            raise SystemExit(f"schema changed: {name}. Review with --update.")
        out = DIST / contract.name
        out.write_bytes(content)
        outputs.append(out)
    with ZipFile(runtime, "w") as overlay:
        for name in sorted(entries):
            if name.endswith(".py"):
                overlay.writestr(ZipInfo(name), entries[name], compress_type=ZIP_DEFLATED)
    (DIST / "action_menu.js").write_bytes(entries["megumi/browser/action_menu.js"])
    manifest = {"package": "megumi-engine", "version": release,
                "requires": ["numpy", "pyyaml", "pydantic"],
                "sha256": {p.name: sha256(p.read_bytes()).hexdigest() for p in outputs}}
    (DIST / "manifest.json").write_bytes(encode(manifest))
    print("Verified wheel and contracts:", release, *manifest["sha256"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--update", action="store_true", help="refresh tracked JSON schemas")
    build(parser.parse_args().update)
