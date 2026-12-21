"""Exercise the public example against the installed wheel."""
import json
from pathlib import Path
import runpy
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1] / "examples" / "research"
runner = runpy.run_path(str(ROOT / "research.py"))
study = runpy.run_path(str(ROOT / "study.py"))


def test_authorized_views_and_illegal_plan():
    def build(case, seed):
        world, policies, score = study["build"](case, seed)

        def archive(view):
            assert not {"seed", "history", "replay", "policies", "truth"} & view.keys()
            assert not view["info"]["events"]
            return ["approve"] if view["step"] else ["idle"]

        policies["archive"] = archive
        return world, policies, score

    with pytest.raises(ValueError, match="step=1 role=archive: illegal plan"):
        runner["trial"](build, "review", 7)


def test_paired_shards(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)

    def run(out, *options):
        monkeypatch.setattr(sys, "argv", ["research.py", str(ROOT / "study.py"),
                                         "--count", "2", "--out", out, *options])
        runner["main"]()

    run("all")
    for i in ("0", "1"):
        run(i, "--shard", i, "2")
    run("both", "--merge", "1", "0", "--verify")
    assert Path("both").read_bytes() == Path("all").read_bytes()
    rows = [json.loads(line) for line in Path("both").read_text().splitlines()]
    assert [r["metrics"]["net"] for r in rows] == [0.9, -0.1, -0.1] * 2
    for files in (["0"], ["0", "0"]):
        with pytest.raises(ValueError):
            run("bad", "--merge", *files)
        assert not Path("bad").exists()
    Path("0").write_text(Path("0").read_text().replace('"net":0.9', '"net":0.8'))
    with pytest.raises(ValueError, match="corrupt"):
        run("bad", "--merge", "0", "1")
    with pytest.raises(FileExistsError):
        run("both")
