"""Rebuild immutable author releases from git blobs and an installed rc22 wheel."""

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
    "1": "91f285b02e16ea9f94d096c5ef16d23cb120a4ea",
    "1.0.1": "6e3c68a6f3232a8fcfa609255ed62103332c102d",
}
BROWSER = "4e93ec7c825548f1171db1bcfe5f0b4692f2282a98bffb44827bd1322d970ec0"
RUNTIME = "0241845cfabff80bdf5b06e51cca2e31469ea87494aa496255a188292fa6cef1"


def sha(b):
    return hashlib.sha256(b).hexdigest()


def enc(d):
    return (
        json.dumps(d, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    ).encode()


def build(version):
    sdk = Path("dist")
    source = SOURCES[version]

    def blob(name):
        return subprocess.check_output(["git", "show", source + ":" + name])

    if (
        sha((sdk / "browser-sdk.zip").read_bytes()) != BROWSER
        or sha((sdk / "megumi_browser_runtime.zip").read_bytes()) != RUNTIME
    ):
        raise ValueError("build the pinned rc22 browser SDK first")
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
        json.dumps(
            r["summary"], ensure_ascii=False, allow_nan=False, separators=(",", ":")
        )
        + "\r\n"
    ).encode()
    files["manifest.json"] = enc(
        dict(
            format="megumi-author-audit/1",
            sdk="2.0.0rc22",
            entry="worldkit_audit.py",
            access="author-private",
            source=source,
            runtimeSha256=RUNTIME,
            browserSha256=BROWSER,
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
    for name, data in {
        "authoring_spec.json": enc(authoring_spec()),
        "capabilities.json": blob("docs/RC22_CAPABILITIES.json"),
    }.items():
        (sdk / name).write_bytes(data)
    sums = "".join(
        f"{sha(f.read_bytes())}  {f.name}\n" for f in (archive, a / "manifest.json")
    )
    (a / "SHA256SUMS").write_bytes(sums.encode())
    print(sums, end="")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", choices=SOURCES)
    build(parser.parse_args().version)
