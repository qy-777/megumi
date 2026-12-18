"""Run-local outputs and process-scoped exclusive leases."""
import os
from pathlib import Path
from contextlib import contextmanager
from uuid import uuid4


def new_run(track):
    if not track.isidentifier():
        raise ValueError("invalid track")
    base = Path(os.getenv("MEGUMI_RUNS", ".megumi_runs")).expanduser().resolve()
    folder = base / track / uuid4().hex
    folder.mkdir(parents=True, mode=0o700)
    for name in ("logs", "cache", "artifacts"):
        (folder / name).mkdir()
    (folder / "budget.lock").touch()
    return folder


@contextmanager
def lease(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as file:
        file.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def gpu_lease():
    base = Path(os.getenv("MEGUMI_LOCKS", Path.home()/".megumi_locks"))
    return lease(base/"cuda.lock")
