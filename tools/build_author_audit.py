"""Rebuild immutable author releases from git blobs and a matching installed wheel."""

import argparse
import asyncio
import hashlib
import json
import runpy
import subprocess
import tempfile
import zipfile
from pathlib import Path

from megumi.worldkit import authoring_spec

SOURCES = {
    "1.0.3": "6d601955e0439120e53a86d93f119ccf872165f7",
    "1.0.2": "c28edfe3a301fb79bac00c16356ac9e1085ef079",
    "1": "91f285b02e16ea9f94d096c5ef16d23cb120a4ea",
    "1.0.1": "6e3c68a6f3232a8fcfa609255ed62103332c102d",
}
BROWSER = "4e93ec7c825548f1171db1bcfe5f0b4692f2282a98bffb44827bd1322d970ec0"
RUNTIME = "0241845cfabff80bdf5b06e51cca2e31469ea87494aa496255a188292fa6cef1"


def sha(b):
    return hashlib.sha256(b).hexdigest()


def enc(d):
    return (json.dumps(d, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()


def build(version):
    sdk = Path("dist")
    current = version == "1.1.0"
    source = (
        subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        if current
        else SOURCES[version]
    )
    release = "2.1.0" if current else "2.0.0" if version == "1.0.3" else ("2.0.0rc23" if version == "1.0.2" else "2.0.0rc22")
    manifest = json.loads((sdk / "manifest.json").read_bytes())
    runtime = sha((sdk / "megumi_browser_runtime.zip").read_bytes())
    browser = sha((sdk / "browser-sdk.zip").read_bytes())
    if manifest["version"] != release or manifest["sha256"]["megumi_browser_runtime.zip"] != runtime:
        raise ValueError("SDK and audit release mismatch")

    def blob(name):
        return subprocess.check_output(["git", "show", source + ":" + name])

    if release == "2.0.0rc22" and (browser != BROWSER or runtime != RUNTIME):
        raise ValueError("build the pinned rc22 browser SDK first")
    if version == "1.0.3" and browser != "dbbd8e7edecf0417503e18357bf4491c4c66493c957a220d753b1fcfe4a1a842":
        raise ValueError("use the published engine-v2.0.0 browser-sdk.zip")
    files = {
        k: blob(p)
        for k, p in {
            "worldkit_audit.py": "tools/worldkit_audit.py",
            "check_worldkit_audit.cjs": "tools/check_worldkit_audit.cjs",
            "README.md": "docs/AUTHOR_AUDIT.md",
            "checks.json": "docs/author_audit.checks.json",
        }.items()
    }
    with tempfile.TemporaryDirectory() as tmp:

        def load(name, data):
            path = Path(tmp) / name
            path.write_bytes(data)
            return runpy.run_path(str(path))

        d = load("history_probe.py", blob("tests/history_probe.py"))["document"]()
        files["world.json"] = enc(d)
        audit = load("worldkit_audit.py", files["worldkit_audit.py"])["audit"]
        r = asyncio.run(audit(d, json.loads(files["checks.json"])))
    if not all(row["ok"] for key in ("runs", "branches") for row in r[key]):
        raise ValueError("reference vector failed")
    # Preserve the first release's Windows CLI newline on all hosts.
    files["summary.example.json"] = (
        json.dumps(r["summary"], ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\r\n"
    ).encode()
    files["manifest.json"] = enc(
        dict(
            format="megumi-author-audit/1",
            sdk=release,
            entry="worldkit_audit.py",
            access="author-private",
            source=source,
            runtimeSha256=runtime,
            browserSha256=browser,
            sha256={k: sha(v) for k, v in files.items()},
        )
    )
    a = sdk / ("audit-" + version)
    a.mkdir(exist_ok=True)
    archive = a / f"worldkit-audit-{version}.zip"
    with zipfile.ZipFile(archive, "w") as z:
        for k, v in sorted(files.items()):
            i = zipfile.ZipInfo(k, (2024, 1, 1, 0, 0, 0))
            i.create_system = 0
            z.writestr(i, v, compress_type=zipfile.ZIP_DEFLATED)
            (a / k).write_bytes(v)
    caps = blob("docs/RC22_CAPABILITIES.json")
    if current or version in ("1.0.2", "1.0.3"):
        index = json.loads(caps)
        index["sdk"] = release
        index["topics"]["planning"] = {
            "api": ["policies_for", "views_for", "branch_once"],
            "read": ["planning", "fields.people", "fields.forecasts"],
            "example": "planning.json",
            "verify": "planning.vectors.json",
            "probe": "planning_probe.py",
        }
        if current:
            index["topics"]["bounded"] = {
                "api": ["bindings_for", "query_bindings", "memory_for"],
                "read": ["bindingMode", "agreement", "semantics"],
            }
        caps = enc(index)
        (sdk / "MIGRATION.md").write_bytes(blob("docs/RC23_MIGRATION.md"))
        probe = sdk / "planning_probe.py"
        probe.write_bytes(blob("tests/planning_probe.py"))
        program = runpy.run_path(str(probe))
        (sdk / "planning.json").write_bytes(enc(program["document"]()))
        (sdk / "planning.vectors.json").write_bytes(
            enc(dict(master=17, streams_for=0, fingerprint=asyncio.run(program["verify"]())))
        )
        (sdk / "SOURCE.txt").write_bytes(
            f"megumi {release}\n{source}\nSOURCE_DATE_EPOCH=1704067200\n".encode()
        )
    for name, data in {
        "authoring_spec.json": enc(authoring_spec()),
        "capabilities.json": caps,
    }.items():
        (sdk / name).write_bytes(data)
    assets = [archive, a / "manifest.json"]
    if current or version == "1.0.3":
        assets.extend([sdk / "authoring_spec.json", sdk / "capabilities.json"])
    sums = "".join(f"{sha(f.read_bytes())}  {f.name}\n" for f in assets)
    (a / "SHA256SUMS").write_bytes(sums.encode())
    print(sums, end="")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", choices=[*SOURCES, "1.1.0"])
    build(parser.parse_args().version)
