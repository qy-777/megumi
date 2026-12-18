"""Shared data-only module path and ownership checks."""

import re

MAX_MODULES = 64
PART_STEM = r"parts/(?:[a-zA-Z0-9_-]+/)*[a-zA-Z0-9_-]+[.]"


def register_part(name, pattern, used):
    if type(name) is not str or not re.fullmatch(pattern, name):
        return "invalid"
    if name.casefold() in used:
        return "duplicate"
    used.add(name.casefold())
    return None


def nearest(sources, path):
    """Find the longest declared string or tuple prefix."""
    while path:
        if path in sources:
            return path
        path = path.rpartition(".")[0] if isinstance(path, str) else path[:-1]
    return None
