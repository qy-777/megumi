import asyncio
import json
import runpy
from pathlib import Path


def test_public_author_tools():
    root = Path("examples/institutions")
    demo = runpy.run_path(str(root/"run.py"))["run"]()
    assert demo["steps"] == 9 and demo["replay"] == "560cd4e13e4819e05950b03db3b9f15b"
    tools = runpy.run_path(str(root/"preflight.py"))
    assert len(list(tools["negative"]())) == 5
    assert [x["step7"]["entries"][0][2] for x in tools["tutorial"]()] == ["refund","pay"]
    fixtures = runpy.run_path("tests/test_institutions.py")
    docs = {k:fixtures["fixture"](c,o)[0] for k,c,o in fixtures["cases"]()}
    assert docs["main"] == json.loads((root/"main.json").read_bytes())
    asyncio.run(runpy.run_path("tests/authority_probe.py")["check"](docs))
