"""One-level, data-only WorldKit projects. No filesystem, ZIP or import hooks."""

import json
import math
import re

from megumi._sources import MAX_MODULES, PART_STEM, nearest, register_part

from ._authoring import sections, spec, validate_structure
from ._compile import compile_world
from ._validation import Problem, validate

FORMAT = "megumi-worldkit/1"
MANIFEST = "manifest.json"
MODULE = PART_STEM + "json"
LIMITS = {"modules": MAX_MODULES, "bytes": 4194304, "depth": 32, "nodes": 65536, "path": 160}


class ProjectProblem(Problem):
    def __init__(self, file, field, message):
        super().__init__(field, message)
        self.file = file


def authoring_spec():
    """Return a fresh JSON-compatible structural index, not a substitute for validation."""
    return {
        "format": FORMAT,
        "manifest": MANIFEST,
        "modulePattern": "^" + MODULE + "$",
        "limits": LIMITS.copy(),
        **spec(),
    }


def source_for(origins, field):
    """Map a merged dot path to the nearest module and module-local path."""
    prefix = nearest(origins, field)
    if prefix:
        src = origins[prefix]
        return {"file": src["file"], "field": src["field"] + field[len(prefix) :]}
    return {"file": MANIFEST, "field": "modules"}


class _Pairs(list):
    pass


def _parse(file, text, budget):
    def fail(field, reason):
        raise ProjectProblem(file, field, reason)

    if type(text) is not str or len(text) > LIMITS["bytes"]:
        fail("$", "expected bounded JSON text")
    try:
        budget["bytes"] -= len(text.encode())
        if budget["bytes"] < 0:
            fail("$", "project byte limit exceeded")
        raw = json.loads(text, object_pairs_hook=_Pairs)
    except ProjectProblem:
        raise
    except (ValueError, RecursionError) as exc:
        raise ProjectProblem(file, "$", f"invalid JSON ({exc})") from exc

    def unpack(item, path="", depth=0):
        budget["nodes"] -= 1
        if depth > LIMITS["depth"] or budget["nodes"] < 0:
            fail(path or "$", "project nesting or node limit exceeded")
        if isinstance(item, _Pairs):
            out = {}
            for key, value in item:
                if (
                    len(key) > 128
                    or not key.isascii()
                    or not re.fullmatch(r"[a-zA-Z0-9_-]+", key)
                    or key in ("__proto__", "constructor", "prototype")
                ):
                    fail(path or "$", "invalid JSON key")
                child = f"{path}.{key}" if path else key
                if key in out:
                    fail(child, "duplicate JSON key")
                out[key] = unpack(value, child, depth + 1)
            return out
        if isinstance(item, list):
            return [unpack(v, f"{path}.{i}", depth + 1) for i, v in enumerate(item)]
        if (
            type(item) is int
            and abs(item) > 2**53 - 1
            or type(item) is float
            and not math.isfinite(item)
        ):
            fail(path, "unsafe number")
        if isinstance(item, str) and re.search(r"[\ud800-\udfff]", item):
            fail(path, "invalid Unicode")
        return item

    doc = unpack(raw)
    if type(doc) is not dict or not doc:
        fail("$", "expected a nonempty JSON object")
    return doc


def _merge(files):
    budget = LIMITS.copy()

    def fail(path, reason):
        raise ProjectProblem(MANIFEST, path, reason)

    if type(files) is not dict or MANIFEST not in files or len(files) > LIMITS["modules"] + 1:
        fail("modules", "expected manifest.json and up to 64 modules")
    manifest = _parse(MANIFEST, files[MANIFEST], budget)
    if manifest.get("format") != FORMAT:
        fail("format", "unsupported project format")
    for k in manifest:
        if k not in ("format", "modules"):
            fail(k, "unknown manifest field")
    paths = manifest.get("modules")
    if type(paths) is not list or not 1 <= len(paths) <= LIMITS["modules"]:
        fail("modules", "expected 1 to 64 module paths")
    seen = set()
    for i, path in enumerate(paths):
        field = f"modules.{i}"
        error = register_part(path, MODULE, seen)
        if error == "invalid" or len(path) > LIMITS["path"]:
            fail(field, "expected a relative parts/*.json path")
        if any(
            re.fullmatch(r"con|prn|aux|nul|com[0-9]|lpt[0-9]", s, re.IGNORECASE)
            for s in path[:-5].split("/")
        ):
            fail(field, "reserved path")
        if error == "duplicate":
            fail(field, "duplicate or ambiguous module path")
        if path not in files:
            fail(field, f"missing {path}")
    if len(files) != len(paths) + 1:
        fail("modules", "unlisted project file")
    world, origins = {}, {}
    for file in paths:
        for key, value in _parse(file, files[file], budget).items():
            if key not in sections and key in world:
                raise ProjectProblem(file, key, "field already defined in " + origins[key]["file"])
            origins.setdefault(key, {"file": file, "field": key})
            if key not in sections:
                world[key] = value
                continue
            if type(value) is not list:
                raise ProjectProblem(file, key, "expected an array")
            dest = world.setdefault(key, [])
            for local, row in enumerate(value):
                origins[f"{key}.{len(dest)}"] = {"file": file, "field": f"{key}.{local}"}
                dest.append(row)
    return world, origins


def _project(files, compile_check):
    d, origins = _merge(files)
    try:
        validate_structure(d)
        if compile_check:
            compile_world(d)
        else:
            validate(d)
    except Problem as exc:
        src = source_for(origins, exc.field)
        raise ProjectProblem(src["file"], src["field"], str(exc)) from exc
    except (TypeError, ValueError, KeyError, IndexError, AttributeError) as exc:
        raise ProjectProblem(MANIFEST, "modules", f"invalid world data ({exc})") from exc
    except Exception as exc:
        # Keep the SDK sandbox rejection intact, including its metric when present.
        detail = getattr(exc, "detail", {})
        if not detail.get("sandbox"):
            raise
        field = "rounds" if detail.get("field_path", "").startswith("runtime.") else "actions"
        src = source_for(origins, field)
        raise ProjectProblem(src["file"], src["field"], str(exc)) from exc
    return d, origins


def assemble_project(files):
    """Return the validated flat world and source map in manifest order."""
    return _project(files, False)


def validate_project(files):
    """Validate through SDK compilation without starting a session. Fail fast."""
    try:
        _project(files, True)
    except ProjectProblem as exc:
        return {"ok": False, "errors": [{"file": exc.file, "field": exc.field, "message": str(exc)}]}
    return {"ok": True, "errors": []}
