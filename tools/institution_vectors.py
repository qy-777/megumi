"""Portable projections, author inputs and independent host checks."""
import asyncio
import json
import runpy
from pathlib import Path


async def vectors():
    paths = runpy.run_path("tests/test_institutions.py")
    rows = await paths["verify"]()
    check = runpy.run_path("tests/authority_probe.py")["check"]
    audit = await check({k:v["document"] for k,v in rows.items()})
    return {"sessions": rows, "authority": audit}


if __name__ == "__main__":
    Path("dist/institution-check.local").write_text(
        json.dumps(asyncio.run(vectors()),allow_nan=False),encoding="utf8")
