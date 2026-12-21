"""One source, one reviewer, one alternative recipient. Edit here."""
from megumi.organization import compile_structure

# case -> (recipient, minimum number of observed reports before approval)
DESIGNS = {"review": ("reviewer", 1), "divert": ("archive", 1), "strict": ("reviewer", 2)}
CASES = list(DESIGNS)


def build(case, seed):
    recipient, threshold = DESIGNS[case]
    seats = ["source", "reviewer", "archive"]
    base = {
        "rounds": 2,
        "actors": {role: {"budget": {"energy": 1}} for role in seats},
        "actions": [
            {"id": "report", "signal": 1, "cost": {"energy": 1}},
            {"id": "approve", "cost": {"energy": 1}},
            {"id": "idle", "idle": True, "cost": {"energy": 0}},
        ],
        "edges": [{"source": "source", "target": r, "detection": 1} for r in seats[1:]],
        "noise": [1, 1, 1],
        "controls": {"visibility": 1, "verification": 0, "audit": 0},
    }
    structure = {
        "bindings": {"staff": seats, "writer": ["source"], "reader": [recipient],
                     "judge": ["reviewer"]},
        "grants": {"staff": ["idle"], "writer": ["report"], "judge": ["approve"]},
        "networks": {"inbox": [{"source": "writer", "target": "reader"}]},
        "routes": {"report": {"network": "inbox"}},
    }
    world, scenario, index = compile_structure(base, structure)

    def writer(view):
        return ["report"] if view["step"] == 0 else ["idle"]

    def judge(view):
        reports = sum(event["symbol"] == 1 for event in view["info"]["events"])
        return ["approve"] if reports >= threshold and ["approve"] in view["plans"] else ["idle"]

    def score(history):
        approved = any("approve" in step.actions.values() for step in history)
        reports = sum("report" in step.actions.values() for step in history)
        return {"approved": approved, "net": int(approved) - 0.1 * reports,
                "structure": index["sha256"]}

    return world, {"source": writer, "reviewer": judge, "archive": lambda view: ["idle"]}, score
