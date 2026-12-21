"""Build a deterministic Pyodide overlay and wire contracts from a matching wheel."""
import argparse
import tomllib
from hashlib import sha256
import json
from importlib.metadata import version
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

import megumi
from megumi.schemas import ScenarioTemplate
from megumi.schemas.wire import PlayerView, replay_wire

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"


def encode(obj):
    return (json.dumps(obj, indent=2, ensure_ascii=False, sort_keys=True,
                       allow_nan=False) + "\n").encode()


def add_file(archive, name, content):
    entry = ZipInfo(name)
    entry.create_system = 0  # Same ZIP header on Linux and Windows.
    archive.writestr(entry, content, compress_type=ZIP_DEFLATED)


def build(update=False):
    release = version("megumi-engine")
    wheel = DIST / f"megumi_engine-{release}-py3-none-any.whl"
    runtime = DIST / "megumi_browser_runtime.zip"
    installed = Path(megumi.__file__).parent
    with (ROOT / "pyproject.toml").open("rb") as config:
        if tomllib.load(config)["project"]["version"] != release:
            raise SystemExit("source and installed SDK versions differ")
    with ZipFile(wheel) as whl:
        packaged = {p: whl.read(p) for p in whl.namelist() if p.endswith((".py", ".js"))}
    source = {p.relative_to(ROOT / "src").as_posix(): p.read_bytes()
              for package in ("megumi", "megumi_run_tools")
              for p in (ROOT / "src" / package).rglob("*") if p.suffix in (".py", ".js")}
    for folder in ("core", "graph", "batch", "dynamic"):
        for module in (ROOT / "methods" / folder).glob("megumi_*.py"):
            source[module.name] = module.read_bytes()
    if source != packaged:
        drift = sorted(k for k in source.keys() | packaged.keys() if source.get(k) != packaged.get(k))
        raise SystemExit(f"source and wheel differ: {', '.join(drift)}")
    entries = {p: data for p, data in packaged.items() if p.startswith("megumi/")}
    if 'megumi/schemas/ui_schema.py' in entries:
        raise SystemExit('unexpected product schema in wheel; rebuild from clean sources')
    if entries != {p.relative_to(installed.parent).as_posix(): p.read_bytes()
                   for p in installed.rglob("*") if p.suffix in (".py", ".js")}:
        raise SystemExit("installed SDK and wheel differ, rebuild and reinstall")
    schemas = {
        "world": ScenarioTemplate.model_json_schema(),
        "player_view": PlayerView.model_json_schema(),
        "replay": replay_wire.json_schema(),
    }
    # The normalized template omits authoring sugar after validation.
    from megumi.schemas.structures import Blueprint
    blueprint = Blueprint.model_json_schema()
    definitions = schemas["world"]["$defs"]
    for key, value in blueprint.pop("$defs").items():
        if definitions.setdefault(key, value) != value:
            raise ValueError(f"conflicting schema definition {key}")
    schemas["world"]["properties"]["blueprint"] = blueprint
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
                add_file(overlay, name, entries[name])
    (DIST / "action_menu.js").write_bytes(entries["megumi/browser/action_menu.js"])
    # The public browser bundle never includes the native wheel or a product checkout.
    with ZipFile(DIST / "browser-sdk.zip", "w") as bundle:
        for file in sorted((p for p in outputs if p != wheel), key=lambda p: p.name):
            add_file(bundle, file.name, file.read_bytes())
    manifest = {"package": "megumi-engine", "version": release,
                "requires": ["numpy", "pyyaml", "pydantic"],
                "sha256": {p.name: sha256(p.read_bytes()).hexdigest() for p in outputs}}
    (DIST / "manifest.json").write_bytes(encode(manifest))
    print("Verified wheel and contracts:", release, *manifest["sha256"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--update", action="store_true", help="refresh tracked JSON schemas")
    build(parser.parse_args().update)
