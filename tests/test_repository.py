"""The SDK ships no downstream source trees or experimental evidence."""
from pathlib import Path
import subprocess


def test_sdk_inventory():
    root = Path(__file__).resolve().parents[1]
    names = subprocess.check_output(["git", "ls-files", "-z"], cwd=root).decode().split(chr(0))
    forbidden = {"apps","lab","studio","tracks","trials","results","archive",
                 "templates","benchmark","experiments","scenarios","core","solvers"}
    assert not {path.split("/")[0] for path in names} & forbidden
    assert not any(path.endswith((".whl", ".exe", ".zip")) for path in names)
