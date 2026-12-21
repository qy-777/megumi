"""Installed wheel ownership checks for the combined research environment."""
from importlib.metadata import packages_distributions, version


def test_only_engine_owns_embedded_modules():
    owners = packages_distributions()
    for name in ("methods", "budget", "batch", "dynamic", "graph"):
        assert owners["megumi_" + name] == ["megumi-engine"]
    for name in ("pure", "solve"):
        assert owners["megumi_" + name] == ["megumi-" + name]
        assert version("megumi-" + name) == "0.5.2"
