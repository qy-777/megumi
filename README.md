# MEGUMI

[![Formal specification v5 DOI](https://img.shields.io/badge/Theory%20v5%20DOI-10.5281%2Fzenodo.25439575-165A85)](https://doi.org/10.5281/zenodo.25439575)
[![N36 DOI](https://img.shields.io/badge/N36%20DOI-10.5281%2Fzenodo.25439278-165A85)](https://doi.org/10.5281/zenodo.25439278)

MEGUMI is a Python SDK for discrete-time interactions under limited resources and partial observation. It compiles a supplied world, runs seat policies, projects private observations and replays recorded decisions.

[Play in Lab](https://qy-777.github.io/megumi-lab/) · [Lab source](https://github.com/qy-777/megumi-lab) · [Studio](https://github.com/qy-777/megumi-studio) · [Benchmark](https://github.com/qy-777/megumi-benchmark) · [Read-only archive](https://github.com/qy-777/megumi-archive)

[Static duty assignments](docs/ORGANIZATION.md) (dev1 adapter) · [Dynamic WorldKit memberships and private reports](docs/BINDINGS.md) (dev7 candidate) · [Audience example](examples/organization/audience.json)

## WorldKit 2.3.0

[Start modeling](docs/WORLDKIT.md) · [Run the seven-seat example](examples/institutions/run.py) · [Check authority before execution](examples/institutions/preflight.py)

## Install

Use Python 3.11 or later in a fresh virtual environment. Remote model calls require the optional `llm` extra.

~~~sh
python -m pip install .
~~~

## Run and replay

~~~python
from megumi import World, history_fingerprint

world = World.load("examples/minimal.yaml")
session = world.session(seed=42)
view = world.observe(session, "sender")
print(view.legal)
list(session.events(auto=True))
record = world.export(session).to_json()
assert history_fingerprint(world.replay(record)) == history_fingerprint(session.line.history)
~~~

Use `World.from_yaml(text, world_id="example")` for inline data. Supply trusted paths explicitly for local files. Set `MEGUMI_SANDBOX_MODE=1` before loading untrusted worlds. Only send the authorized seat's `PlayerView` to a live player. [Runtime contracts](docs/ENGINE.md) describe the host's responsibilities.

Use [parse_interventions](docs/ENGINE.md#intervention-declarations) to compile declarative changes for a timeline. External Python references are disabled by default.

## Test and build

~~~sh
python -m pip install -e ".[test]"
python -I -m pytest -q
python -m build --wheel --no-isolation
python -m tools.build_browser
~~~

`dist/manifest.json` lists the wheel, Pyodide overlay, action-menu helper and three schema artifacts with SHA-256 hashes. Publish the wheel, manifest and `dist/browser-sdk.zip` together under a new version. [Release 1.0.0](https://github.com/qy-777/megumi/releases/tag/engine-v1.0.0) also hosts the frozen reference inputs. The browser host supplies Pyodide, NumPy, PyYAML and Pydantic. Set `PYODIDE_DIR` to an unpacked local Pyodide distribution with its package wheels, then run `node tools/check_browser.cjs` to verify the manifest and replay the same regression vectors under WebAssembly.

## Research

[Formal specification v5](paper/MEGUMI_formal_spec_en.pdf) · [中文规范 v5](paper/MEGUMI_formal_spec_zh.pdf) · [Citation](CITATION.cff) · [MIT license](LICENSE)

## Citation

Cite [Sun Wu's formal specification (v5)](https://doi.org/10.5281/zenodo.25439575) for the transition rules, identification results and finite decision tests. The [N36 preprint and replication package](https://doi.org/10.5281/zenodo.25439278) include the data and code for these tests.

For earlier results, cite the [v4 specification](https://doi.org/10.5281/zenodo.25300726) or the [N24–N25 experiments](https://doi.org/10.5281/zenodo.25409830) as applicable.

~~~bibtex
@misc{wu2026megumiFormal,
  author    = {Wu, Sun},
  title     = {{MEGUMI}: Modeling Encounters as Games Under Multilayer Interference},
  year      = {2026},
  publisher = {Zenodo},
  version   = {v5},
  doi       = {10.5281/zenodo.25439575},
  url       = {https://doi.org/10.5281/zenodo.25439575}
}

@misc{wu2026megumiN36,
  author    = {Wu, Sun},
  title     = {Bypassing an Evidence Gate Can Raise or Lower Welfare in {MEGUMI}},
  year      = {2026},
  publisher = {Zenodo},
  version   = {v1},
  doi       = {10.5281/zenodo.25439278},
  url       = {https://doi.org/10.5281/zenodo.25439278}
}

@misc{wu2026megumiN24N25,
  author    = {Wu, Sun},
  title     = {Shared Expression Errors, Unanimous Failure, and Costed Rechecking in {MEGUMI}},
  year      = {2026},
  publisher = {Zenodo},
  doi       = {10.5281/zenodo.25409830},
  url       = {https://doi.org/10.5281/zenodo.25409830}
}
~~~
