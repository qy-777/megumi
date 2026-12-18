import asyncio
import json
from pathlib import Path
import pytest

from megumi import World, history_fingerprint
from megumi_run_tools import new_run, lease
from .vector_check import verify

ROOT = Path(__file__).resolve().parents[1]
FROZEN = json.loads((ROOT / "tests/fixtures/physical.json").read_text())


@pytest.mark.parametrize("name", FROZEN)
def test_before_split_vectors(name):
    path = ROOT / "examples" / name
    assert World.load(path).config_hash == FROZEN[name][0]
    asyncio.run(verify(path.read_text(encoding="utf8"), path.stem, FROZEN[name]))


def test_explicit_world_resume_and_replay():
    world = World.load(ROOT / "examples/minimal.yaml")
    session = world.session(42)
    with pytest.raises(ValueError, match="checkpoint"):
        world.export(session)
    assert world.observe(session, "receiver").legal == ["idle"]
    list(session.events(auto=True))
    rec = world.export(session)
    second = world.resume(rec, 1)
    list(second.events(auto=True))
    assert history_fingerprint(second.line.history) == history_fingerprint(session.line.history)
    other = World.load(ROOT / "examples/intervention.yaml", world_id=world.id)
    with pytest.raises(ValueError, match="mismatch"):
        other.replay(rec.to_json())
    with pytest.raises(ValueError, match="wrong session"):
        other.observe(session, "receiver")


def test_run_directories_and_lease(tmp_path, monkeypatch):
    monkeypatch.setenv("MEGUMI_RUNS", str(tmp_path))
    folder = new_run("experiment")
    assert folder != new_run("experiment")
    assert folder.parent == tmp_path / "experiment"
    with lease(folder / "budget.lock"), pytest.raises(OSError):
        with lease(folder / "budget.lock"):
            pytest.fail("second writer acquired exclusive lease")
    with pytest.raises(ValueError):
        new_run("../other")


def test_reject_sidecar_without_execution(tmp_path, monkeypatch):
    from megumi.kernel.sandbox import SandboxLimitError
    monkeypatch.setenv("MEGUMI_SANDBOX_MODE", "1")
    path = tmp_path / "testworld.yaml"
    path.write_bytes((ROOT / "examples/minimal.yaml").read_bytes())
    path.with_suffix(".py").write_text("raise RuntimeError('must not execute')")
    with pytest.raises(SandboxLimitError):
        World.load(path)
    assert World.from_yaml(path.read_text(), world_id="minimal").config_hash == FROZEN["minimal.yaml"][0]


def test_zip_and_folder_match_explicit_world(tmp_path):
    from zipfile import ZipFile
    directory = tmp_path / "minimal"
    directory.mkdir()
    (directory / "world.yaml").write_bytes((ROOT / "examples/minimal.yaml").read_bytes())
    (directory / "manifest.json").write_text("{}")
    archive = tmp_path / "minimal.zip"
    with ZipFile(archive, "w") as output:
        for f in directory.iterdir():
            output.write(f, f.name)
    for path in [directory, archive]:
        world = World.load(path)
        session = world.session(42)
        list(session.events(auto=True))
        assert world.config_hash == FROZEN["minimal.yaml"][0]
        assert history_fingerprint(session.line.history) == FROZEN["minimal.yaml"][1]
