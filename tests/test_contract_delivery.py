"""Run against an installed distribution. No checkout package imports."""
import asyncio
from importlib.metadata import distribution
from pathlib import Path
import runpy
import shutil

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_stale_wheel_cannot_certify_new_sources(tmp_path):
    # A matching installed copy and wheel are insufficient if the source changed.
    from zipfile import ZipFile
    dist = distribution("megumi-engine")
    fake = tmp_path / "dist"
    fake.mkdir()
    with ZipFile(fake / f"megumi_engine-{dist.version}-py3-none-any.whl", "w") as archive:
        for file in dist.files:
            if file.parts[0] in ("megumi", "megumi_run_tools") and file.suffix in (".py", ".js"):
                archive.write(dist.locate_file(file), file.as_posix())
    shutil.copytree(ROOT / "contracts", tmp_path / "contracts")
    code = tmp_path / "src" / "megumi"
    for package in ("megumi", "megumi_run_tools"):
        shutil.copytree(ROOT / "src" / package, code.parent / package)
    shutil.copyfile(ROOT / "pyproject.toml", tmp_path / "pyproject.toml")
    with (code / "sdk.py").open("ab") as f:
        f.write(b"\n# post-build edit\n")
    (tmp_path / "tools").mkdir()
    builder = tmp_path / "tools/build_browser.py"
    shutil.copyfile(ROOT / "tools/build_browser.py", builder)
    build = runpy.run_path(str(builder))["build"]
    with pytest.raises(SystemExit, match="source.*sdk.py"):
        build()
    assert not (fake / "manifest.json").exists()


def test_external_samples():
    run = runpy.run_path(str(ROOT / "tools/contract_vectors.py"))
    asyncio.run(run["verify"]())


@pytest.mark.parametrize("enabled", [False, True])
def test_receipts_for_folder_world(enabled):
    run = runpy.run_path(str(ROOT / "tools/receipt_vector.py"))
    row = asyncio.run(run["run"](enabled))
    assert row["seen"] == [(2, 0, 0)]
    assert row["detected"] == [0, 0, 1]
    assert row["budget"] == [1]
    assert row["receipts"] == [False, False, enabled]
    assert row["audit"] == [False, False, True]
    assert row["fp"] == ("35917448804073ab7a6ef2c2cf59d04e" if enabled else "45e0598521ac3cc8432b27e812d63cdf")
