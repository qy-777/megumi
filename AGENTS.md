# Engine repository

- Own changes by directory. Physical rules belong to src/megumi/kernel. Preserve the coordinate RNG and physical regression fixtures unless a reviewed semantics change requires updating both.
- Data contracts live in src/megumi/schemas. Runtime compilation, policies and replay consume these contracts. Kernel and schema imports must stay independent of product packages.
- SDK consumers install the wheel or use the browser overlay and manifest. Do not import sibling repositories, register their templates, or add product-specific gates here.
- Keep experiment output and credentials out of Git. PITCH.md links to immutable public evidence in Benchmark. Do not copy results or application assets into this checkout.
- Test with python -I -m pytest -q in an installed environment. Run python -m build --wheel --no-isolation and python -m tools.build_browser before release.
- Review schema changes explicitly. Regenerate with python -m tools.build_browser --update and inspect the contract diff. Check both CPython and Pyodide vectors before changing public entrypoints.
