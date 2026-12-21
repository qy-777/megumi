"""Offline simulation for trusted deterministic policies. All outputs are private."""

import asyncio
import json
import multiprocessing
import os
import pickle
import sys
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from contextvars import copy_context
from copy import deepcopy
from dataclasses import dataclass, field
from functools import lru_cache
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from tempfile import NamedTemporaryFile

import megumi
from megumi import HostSession, World


@dataclass(frozen=True)
class Job:
    name: str
    yaml_text: str
    seed: int
    policies: dict
    private: dict = field(default_factory=dict)


def _json(obj):
    return json.dumps(obj, allow_nan=False, separators=(",", ":"), sort_keys=True)


def _digest(obj):
    return sha256(_json(obj).encode()).hexdigest()


def _check(job):
    if type(job) is not Job or type(job.name) is not str or not job.name:
        raise ValueError("expected named Job")
    if (
        type(job.yaml_text) is not str
        or type(job.seed) is not int
        or not 0 <= job.seed < 2**64
    ):
        raise ValueError("expected YAML text and unsigned 64-bit seed")
    if type(job.policies) is not dict or any(
        type(p) is not str or not callable(f) for p, f in job.policies.items()
    ):
        raise ValueError("expected policies keyed by role")
    if type(job.private) is not dict or job.private.keys() - job.policies.keys():
        raise ValueError("unexpected private role")
    if json.loads(_json(job.private)) != job.private:
        raise ValueError("expected JSON private data")


def _choose(job, view):
    action = job.policies[view["player"]](deepcopy(view))
    if type(action) is not str or action not in view["plans"]:
        raise ValueError(
            f"{job.name}: illegal plan at {view['step']} for {view['player']}"
        )
    return action


def _simulate(job, world, runner):
    roles = tuple(world.rules.actors)
    if set(roles) != job.policies.keys():
        raise ValueError("expected one policy per role")
    host = HostSession(world, job.seed)
    memory = {p: [] for p in roles}
    private = json.loads(_json(job.private))
    trace = []
    while not host.finished:
        plans = {}
        for p in roles:
            raw = host.observe(p)
            if not raw["active"]:
                continue
            mapping = {a[0] if len(a) == 1 else _json(a): a for a in raw["plans"]}
            if len(mapping) != len(raw["plans"]):
                raise ValueError("ambiguous plan labels")
            view = {
                "player": p,
                "step": host.step,
                "seat": raw["info"],
                "private": private.get(p),
                "past": memory[p].copy(),
                "actions": list(mapping),
            }
            view["info"] = _digest(view)
            view["plans"] = mapping
            action = _choose(job, view)
            trace.append({"view": view, "submitted": action})
            memory[p].append(
                {
                    "step": host.step,
                    "seat": view["seat"],
                    "actions": view["actions"],
                    "action": action,
                }
            )
            plans[p] = mapping[action]
        runner.run(
            host.advance_async(step=host.step, plans=plans), context=copy_context()
        )
    wire = host.export()
    return {
        "name": job.name,
        "replay": wire,
        "fingerprint": wire["fingerprint"],
        "trace": trace,
    }


def _runtime_id(revision):
    root = Path(megumi.__file__).parent
    sources = {
        str(p.relative_to(root)): sha256(p.read_bytes()).hexdigest()
        for p in root.rglob("*.py")
    }
    return _digest(
        [
            revision,
            sys.version,
            {
                pkg: version(pkg)
                for pkg in (
                    "megumi-engine",
                    "numpy",
                    "PyYAML",
                    "pydantic",
                    "pydantic-core",
                )
            },
            os.environ.get("MEGUMI_SANDBOX_MODE"),
            sources,
            sha256(Path(__file__).read_bytes()).hexdigest(),
        ]
    )


def _checkpoint(directory, runtime, job, hashes):
    # Pickle identifies importable functions and bound parameters. Never unpickle disk data.
    policy = sha256(pickle.dumps(job.policies)).hexdigest()
    modules = {}
    for func in job.policies.values():
        module = getattr(func, "__module__", None)
        path = getattr(sys.modules.get(module), "__file__", None)
        if path and Path(path).is_file():
            if path not in hashes:
                hashes[path] = sha256(Path(path).read_bytes()).hexdigest()
            modules[module] = hashes[path]
    key = _digest(
        [runtime, job.name, job.yaml_text, job.seed, policy, modules, job.private]
    )
    return directory / (key + ".json")


def _checksum(path, row):
    # Preserve insertion order as observed by callbacks, including the plan menu.
    data = json.dumps([path.stem, row], allow_nan=False, separators=(",", ":"))
    return sha256(data.encode()).hexdigest()


def _load(path, job):
    try:
        envelope = json.loads(path.read_bytes())
    except FileNotFoundError:
        return None
    row = envelope["row"]
    if envelope["checksum"] != _checksum(path, row):
        raise ValueError("corrupt checkpoint")
    # Defend against changed globals or code under the same qualified name.
    for decision in row["trace"]:
        if _choose(job, decision["view"]) != decision["submitted"]:
            return None
    return row


def _save(path, row):
    envelope = {"row": row, "checksum": _checksum(path, row)}
    name = None
    try:
        with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
            name = tmp.name
            tmp.write(
                json.dumps(envelope, allow_nan=False, separators=(",", ":")).encode()
            )
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(name, path)
    finally:
        if name is not None:
            Path(name).unlink(missing_ok=True)


def _execute(job, path, compile_world):
    if path is not None:
        saved = _load(path, job)
        if saved is not None:
            return saved
    with asyncio.Runner() as runner:
        row = _simulate(job, compile_world(job.yaml_text), runner)
    if path is not None:
        _save(path, row)
    return row


@lru_cache(maxsize=8)
def _worker_world(text):
    return World.from_yaml(text)


def _worker(job, path):
    return _execute(job, path, _worker_world)


def run(jobs, *, workers=1, checkpoint=None, revision=None):
    """Evaluate independent paths in input order. Supply a study revision for resume."""
    if type(workers) is not int or workers < 1:
        raise ValueError("expected positive worker count")
    jobs = list(jobs)
    for job in jobs:
        _check(job)
    if len({job.name for job in jobs}) != len(jobs):
        raise ValueError("duplicate job name")
    paths = [None] * len(jobs)
    if checkpoint is not None:
        if type(revision) is not str or not revision.strip():
            raise ValueError("checkpoint requires an explicit study revision")
        directory = Path(checkpoint)
        directory.mkdir(parents=True, exist_ok=True)
        runtime = _runtime_id(revision)
        hashes = {}
        paths = [_checkpoint(directory, runtime, job, hashes) for job in jobs]
    if workers == 1:
        compile_world = lru_cache(maxsize=8)(World.from_yaml)
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            pass
        else:
            raise RuntimeError("call run outside a running event loop")
        return [_execute(j, p, compile_world) for j, p in zip(jobs, paths)]

    rows = [None] * len(jobs)
    with ProcessPoolExecutor(
        max_workers=workers, mp_context=multiprocessing.get_context("spawn")
    ) as pool:
        pending = {}
        next_index = 0
        while pending or next_index < len(jobs):
            while len(pending) < 2 * workers and next_index < len(jobs):
                i = next_index
                pending[pool.submit(_worker, jobs[i], paths[i])] = i
                next_index += 1
            done, _ = wait(pending, return_when=FIRST_COMPLETED)
            for future in done:
                rows[pending.pop(future)] = future.result()
    return rows
