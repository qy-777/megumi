"""Package ownership is enforced against the source used to build the wheel."""
import ast
import importlib.util
from pathlib import Path
import subprocess
import sys

SRC = Path(__file__).resolve().parents[1] / "src"
ALLOWED = {
    "kernel": {"kernel"},
    "schemas": {"schemas"},
    "policies": {"policies", "kernel", "schemas"},
    "interventions": {"kernel"},
    "replay": {"replay", "kernel", "schemas", "interventions"},
    "runtime": {"_sources", "runtime", "kernel", "schemas", "policies", "replay", "interventions"},
    "browser": set(),
    "_sources": set(),
    "worldkit": {"schemas", "_sources", "worldkit", "EvidenceHost", "World", "HumanSeat", "PlanSpace", "SeatPolicy", "history_fingerprint"},
    "organization": {"schemas", "World"},
    "host": {"kernel", "sdk", "policies", "replay"},
    "sdk": {"runtime", "kernel", "schemas", "policies", "replay"},
    "__init__": set(),
}
EXTERNAL = sys.stdlib_module_names | {"numpy", "pydantic", "yaml", "httpx"}


def imports(node, package):
    if isinstance(node, ast.Import):
        yield from (item.name for item in node.names)
    elif isinstance(node, ast.ImportFrom):
        base = importlib.util.resolve_name("." * node.level + (node.module or ""), package)
        yield from (base + "." + item.name for item in node.names)


def test_source_dependencies():
    for path in SRC.rglob("*.py"):
        relative = path.relative_to(SRC).with_suffix("")
        package = ".".join(relative.parts[:-1])
        for node in ast.walk(ast.parse(path.read_text(encoding="utf8"))):
            loc = (path, getattr(node, "lineno", None))
            if isinstance(node, ast.Attribute):
                assert ast.unparse(node) != "sys.path", loc
            for name in imports(node, package):
                root, _, rest = name.partition(".")
                if relative.parts[0] == "megumi_run_tools":
                    assert root in sys.stdlib_module_names, (loc, name)
                elif root == "megumi":
                    assert rest.split(".")[0] in ALLOWED[relative.parts[1]], (loc, name)
                elif root == "networkx":
                    # Optional offline graph search belongs only to the author planner.
                    assert relative.as_posix() == "megumi/worldkit/_planning", loc
                    assert any(isinstance(fn,ast.FunctionDef) and fn.name=="plan_route" and
                               any(getattr(x,"lineno",None)==node.lineno for x in ast.walk(fn))
                               for fn in ast.parse(path.read_text(encoding="utf8")).body), loc
                else:
                    assert root in EXTERNAL, (loc, name)


def test_kernel_is_standalone():
    subprocess.run([sys.executable, "-I", "-c",
                    "import sys, megumi.kernel\n"
                    "assert not [m for m in sys.modules if m.startswith('megumi.') "
                    "and not m.startswith('megumi.kernel')]"], check=True)


def test_optional_packages_not_required():
    subprocess.run([sys.executable, "-I", "-c",
                    "import sys\n"
                    "for pkg in ('httpx', 'fastapi', 'sqlite3', 'networkx'): sys.modules[pkg] = None\n"
                    "import megumi.worldkit\n"
                    "from megumi import *\n"
                    "world = World.load('examples/minimal.yaml')\n"
                    "game = world.session(42)\n"
                    "list(game.events(auto=True))\n"
                    "assert len(world.replay(world.export(game))) == 3"],
                   cwd=SRC.parent, check=True)
