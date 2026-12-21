import asyncio
import json
from pathlib import Path

import pytest
from .network_probe import verify
from megumi.worldkit import run_network


def test_network():
    document = json.loads(Path("examples/network.json").read_text())
    assert asyncio.run(verify(document)) == "20ff41b92dadcd78e371a1929b2b33cf8eeda8011102cb269cafc301c3b0551a"

    async def forbidden(view, legal):
        assert "ask11_r0_r1" not in legal
        return "ask11_r0_r1"

    with pytest.raises(ValueError):
        asyncio.run(run_network(document, choose=forbidden))


def test_network_rejects_multiple_slots_before_choice():
    document = json.loads(Path("examples/network.json").read_text())
    document["world"]["slots"] = 2

    async def unexpected(view, legal):
        pytest.fail("seat called for an unsupported world")

    with pytest.raises(ValueError, match="run_network requires one slot"):
        asyncio.run(run_network(document, choose=unexpected))
