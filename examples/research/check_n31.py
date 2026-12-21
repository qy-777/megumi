"""Negative controls against the installed SDK, with the study's own input file."""
from pathlib import Path
import runpy

root = Path(__file__).resolve().parent
trial = runpy.run_path(str(root / "research.py"))["trial"]
profile = runpy.run_path(str(root / "n31.py"))["profile"]


def scripted(case, seed):
    world, policies, score = profile(case, 1, [0, 1, 1])
    # A permissive decoder never checks how many bits it sees.
    policies["l"] = lambda view: ["yes"] if view["step"] == 2 else ["idle"]
    return world, policies, score


def reject(turns, expected):
    def build(case, seed):
        world, policies, score = scripted(case, seed)
        policies["b"] = lambda view: ["bit1" if view["step"] in turns else "idle"]
        return world, policies, score

    try:
        trial(build, "ask", 0)
    except ValueError as error:
        if expected not in str(error):
            raise
        print("Rejected:", error)
    else:
        raise AssertionError(f"invalid report schedule accepted: {turns}")


trial(scripted, "ask", 0)
reject([0, 1], "leader capacity=1")
reject([1], "step=0 expected links")
