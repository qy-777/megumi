# MEGUMI

[![Formal Theory v6 DOI](https://img.shields.io/badge/Formal%20Theory%20v6%20DOI-10.5281%2Fzenodo.25444116-165A85)](https://doi.org/10.5281/zenodo.25444116)
[![N36 922-Cell Study DOI](https://img.shields.io/badge/N36%20Study%20DOI-10.5281%2Fzenodo.25439278-165A85)](https://doi.org/10.5281/zenodo.25439278)
[![Research Papers](https://img.shields.io/badge/Research%20Site-MEGUMI%20Papers-2E6B4E)](https://qy-777.github.io/megumi-research/)
[![ORCID](https://img.shields.io/badge/ORCID-0009--0001--3304--3088-A6CE39)](https://orcid.org/0009-0001-3304-3088)

**MEGUMI (Modeling Encounters as Games Under Multilayer Interference)** is a formal framework and Python/WebAssembly SDK for discrete-time multi-agent interactions under limited resources, partial observation, and three-layer stochastic channel interference. It compiles a supplied world, runs seat policies, projects private observations, and replays recorded decisions deterministically.

[Research Site](https://qy-777.github.io/megumi-research/) · [Research Repo](https://github.com/qy-777/megumi-research) · [Benchmark](https://github.com/qy-777/megumi-benchmark) · [Play in Lab](https://qy-777.github.io/megumi-lab/) · [Lab Source](https://github.com/qy-777/megumi-lab) · [Studio](https://github.com/qy-777/megumi-studio) · [Read-only Archive](https://github.com/qy-777/megumi-archive)

## Research Summary

MEGUMI defines a discrete-time multi-agent system with information filtering, a three-layer stochastic channel (expression, transmission, and decoding), stochastic visibility, and hard resource constraints. Across the formal theory, the 922-cell N36 empirical study, and four working papers (preprints, not yet peer-reviewed), the project establishes:

- **Formal foundation (v6)**: Interventional non-identifiability from end-to-end observations, a counterexample to expected matrix-product factorization under common shocks, and sufficient conditions for distribution-preserving reduction.
- **Evidence gates & collective decisions (N36, Paper 1)**: Bypassing an evidence gate can raise or lower welfare depending on regime; truth-based individual accountability can raise individual accuracy while worsening collective decisions under bandit learning.
- **Role drift & routing (Paper 2)**: Incorporating real-time maintenance opportunity cost into routing mitigates persistent visibility-driven role drift in multi-agent organizations.
- **Workflow branching & optimal stopping (Paper 3)**: Proves a Fixed Linear Workflow Equivalence Theorem showing when pre-compiled linear sequences or static conditional trees match exact dynamic programming, and when paid diagnostic probes carry positive option value.
- **Communication direction (Paper 4)**: Proves when reversing who speaks in one-way coordination costs at most one extra bit, and gives exact global-optimum counterexamples where that bound breaks.

### Publications & Working Papers

| Work | Version | Zenodo DOI | SSRN | Links |
|---|---|---|---|---|
| **MEGUMI: Modeling Encounters as Games Under Multilayer Interference** *(Primary citation)* | v6 | [10.5281/zenodo.25444116](https://doi.org/10.5281/zenodo.25444116) | — | [Research Page](https://qy-777.github.io/megumi-research/formal-v6/) |
| **Bypassing an Evidence Gate Can Raise or Lower Welfare in MEGUMI** *(N36 · 922-cell study)* | v1 | [10.5281/zenodo.25439278](https://doi.org/10.5281/zenodo.25439278) | — | [Research Page](https://qy-777.github.io/megumi-research/n36/) |
| **Paper 1**: When More Accurate Agents Make Worse Collective Decisions | v0.6 | [10.5281/zenodo.25514819](https://doi.org/10.5281/zenodo.25514819) | [7853198](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7853198) | [Paper Page](https://qy-777.github.io/megumi-research/paper1/) |
| **Paper 2**: Capability Visibility, Opportunity-Cost Routing, and Persistent Role Drift | v0.6 | [10.5281/zenodo.25514634](https://doi.org/10.5281/zenodo.25514634) | [7853178](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7853178) | [Paper Page](https://qy-777.github.io/megumi-research/paper2/) |
| **Paper 3**: When Is Branching Worthwhile? Diagnostic Information, Linear Workflows, and Conditional Policies | v0.4.1 | [10.5281/zenodo.25525281](https://doi.org/10.5281/zenodo.25525281) | [7854583](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7854583) | [Paper Page](https://qy-777.github.io/megumi-research/paper3/) |
| **Paper 4**: Who Should Speak? The Cost of Reversing Communication in Agent Teams | v0.4.1 | [10.5281/zenodo.25525322](https://doi.org/10.5281/zenodo.25525322) | [7854584](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7854584) | [Paper Page](https://qy-777.github.io/megumi-research/paper4/) |

## Citation

Please cite **Wu Sun's formal theory paper (v6)** as the primary reference for MEGUMI's transition semantics, identification bounds, and verification invariants:

~~~bibtex
@misc{sun2026megumiFormalV6,
  author    = {Sun, Wu},
  title     = {{MEGUMI}: Modeling Encounters as Games Under Multilayer Interference},
  year      = {2026},
  publisher = {Zenodo},
  version   = {v6},
  doi       = {10.5281/zenodo.25444116},
  url       = {https://doi.org/10.5281/zenodo.25444116}
}

@misc{sun2026megumiN36,
  author    = {Sun, Wu},
  title     = {Bypassing an Evidence Gate Can Raise or Lower Welfare in {MEGUMI}},
  year      = {2026},
  publisher = {Zenodo},
  version   = {v1},
  doi       = {10.5281/zenodo.25439278},
  url       = {https://doi.org/10.5281/zenodo.25439278}
}
~~~

Historical versions preserved for provenance: [Formal specification v5](https://doi.org/10.5281/zenodo.25439575) ([local EN PDF](paper/MEGUMI_formal_spec_en.pdf), [中文规范](paper/MEGUMI_formal_spec_zh.pdf)) · [Formal specification v4](https://doi.org/10.5281/zenodo.25300726) · [N24–N25 experiments](https://doi.org/10.5281/zenodo.25409830) · [CITATION.cff](CITATION.cff) · [MIT License](LICENSE).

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
