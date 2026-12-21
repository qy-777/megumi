"""Exit one worker abruptly. Reorder and retry from a partially completed batch."""

import os
import runpy
import sys
from concurrent.futures.process import BrokenProcessPool
from dataclasses import replace
from pathlib import Path

from megumi_dynamic import run


def choose(view):
    if view["private"] == "stop" and view["step"] == 2 and os.getenv("TEST_INTERRUPT"):
        os._exit(37)
    return "send" if "send" in view["actions"] else "idle"


def main(folder):
    trial = runpy.run_path(str(Path(__file__).with_name("trial.py")))
    items = [
        replace(j, policies=dict.fromkeys("abc", choose)) for j in trial["jobs"](5)
    ]
    items[-1] = replace(items[-1], private={"a": "stop"})
    options = {"checkpoint": folder, "revision": "crash", "workers": 2}
    os.environ["TEST_INTERRUPT"] = "1"
    try:
        run(items, **options)
    except BrokenProcessPool:
        pass
    else:
        raise AssertionError("expected an interrupted worker")
    del os.environ["TEST_INTERRUPT"]
    saved = {p: p.stat().st_mtime_ns for p in folder.glob("*.json")}
    assert 0 < len(saved) < len(items)
    rows = run(reversed(items), **options)
    assert all(p.stat().st_mtime_ns == mtime for p, mtime in saved.items())
    assert rows == trial["direct"](list(reversed(items)))
    assert len(list(folder.glob("*.json"))) == len(items)
    print(
        f"Recovered {len(saved)} completed paths, retried {len(items) - len(saved)}, all match direct SDK."
    )


if __name__ == "__main__":
    main(Path(sys.argv[1]))
