"""Trusted local CPython runner. No repository or product imports."""
import argparse
import hashlib
import json
import platform
import runpy
from importlib.metadata import version
from pathlib import Path

from megumi import HostSession, history_fingerprint


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def trial(build, case, seed, trusted_local=False):
    world, policies, score = build(case, seed)
    roles = list(world.rules.actors)
    if set(policies) != set(roles):
        raise ValueError(f"expected policies for {roles}")
    game = HostSession(world, seed, trusted_local=trusted_local)
    while not game.finished:
        plans = {}
        for role in roles:
            view = game.observe(role)
            if view["active"]:
                legal = [plan.copy() for plan in view["plans"]]
                try:
                    choice = policies[role](view)
                    if type(choice) is not list or choice not in legal:
                        raise ValueError(f"illegal plan {choice!r}, expected one of {legal}")
                    plans[role] = choice.copy()
                except Exception as error:
                    raise ValueError(f"step={game.step} role={role}: {error}") from error
        game.advance(step=game.step, plans=plans)
    wire = game.export()
    history = world.replay(wire)
    if history_fingerprint(history) != game.fingerprint:
        raise ValueError("native replay mismatch")
    metrics = score(history)
    if type(metrics) is not dict:
        raise ValueError("score must return a JSON object")
    return dict(case=case, seed=seed, roles=roles, metrics=metrics, replay=wire)


def provenance(path, study):
    files = {name: digest((path.parent / name).read_bytes()) for name in study.get("INPUTS", [])}
    return dict(runner=digest(Path(__file__).read_bytes()), study=digest(path.read_bytes()),
                inputs=files, cases=study["CASES"], engine=version("megumi-engine"))


def merge(paths, source, keys, verify):
    rows = {}
    expected = set(keys)
    for path in paths:
        with path.open(encoding="utf-8") as stream:
            for line, data in enumerate(stream, 1):
                row = json.loads(data)
                key = row["seed"], row["case"]
                check = row.pop("sha256")
                if (check != digest(encode(row).encode()) or row["source"] != source
                        or type(key[0]) is not int or key not in expected or key in rows):
                    raise ValueError(f"{path}:{line} corrupt, incompatible or duplicate {key}")
                if verify:
                    result = verify(*key)
                    if any(encode(row[k]) != encode(v) for k, v in result.items()):
                        raise ValueError(f"{path}:{line} recomputation mismatch {key}")
                rows[key] = dict(row, sha256=check)
    for key in keys:
        if key not in rows:
            raise ValueError(f"missing {key}")
        yield rows[key]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--count", type=int, default=1)
    parser.add_argument("--shard", type=int, nargs=2, metavar=("INDEX", "TOTAL"), default=(0, 1))
    parser.add_argument("--merge", nargs="+", type=Path)
    parser.add_argument("--verify", action="store_true", help="recompute each input row when merging")
    parser.add_argument("--trusted-local", action="store_true", help="allow reviewed large seat counts")
    args = parser.parse_args()
    i, n = args.shard
    if args.start < 0 or args.count < 1 or not 0 <= i < n:
        parser.error("need start >= 0, count >= 1 and 0 <= INDEX < TOTAL")
    if (args.merge and n != 1) or (args.verify and not args.merge):
        parser.error("merge all shards together, use --verify only with --merge")
    study = runpy.run_path(str(args.study.resolve()))
    source = provenance(args.study, study)
    cases = source["cases"]
    if (type(cases) is not list or not cases or not all(type(c) is str and c for c in cases)
            or len(set(cases)) != len(cases)):
        parser.error("CASES must be a nonempty list of unique nonempty strings")
    keys = [(s, c) for s in range(args.start + i, args.start + args.count, n) for c in cases]

    def run(seed, case):
        try:
            return trial(study["build"], case, seed, args.trusted_local)
        except Exception as error:
            raise ValueError(f"case={case} seed={seed}: {error}") from error

    def simulate():
        env = dict(python=platform.python_version(), system=platform.system(),
                   cpu=platform.machine(), numpy=version("numpy"), pydantic=version("pydantic"),
                   yaml=version("PyYAML"), backend="CPython-CPU", trusted_local=args.trusted_local)
        for key in keys:
            row = dict(run(*key), source=source, environment=env)
            yield dict(row, sha256=digest(encode(row).encode()))

    rows = merge(args.merge, source, keys, run if args.verify else None) if args.merge else simulate()
    stream = args.out.open("x", encoding="utf-8", newline="\n")
    try:
        with stream:
            for row in rows:
                print(encode(row), file=stream)
    except BaseException:
        args.out.unlink(missing_ok=True)
        raise
    print(f"{len(keys)} simulations -> {args.out}")


if __name__ == "__main__":
    main()
