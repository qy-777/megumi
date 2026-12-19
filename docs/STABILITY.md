# Rebuild the rc22 public pins

Use a full public clone of https://github.com/qy-777/megumi with tags. The SDK source is engine-v2.0.0rc22 (26495ea8066a6a7326e1a8de7fe9770883f3bd7c). The following commands run at the repository root in a fresh venv. The wheel reference host is Windows CPython 3.13.14, Git LF checkout. Other platforms can produce different wheel headers. Run the audit builder from the commit containing this document after building rc22. It reads only the two pinned tool revisions via git show.

```powershell
$env:SOURCE_DATE_EPOCH="1704067200"
python -m pip install build==1.6.1 setuptools==84.2.1 wheel==0.48.0 numpy==2.5.5 PyYAML==6.0.5 pydantic==2.14.4
python -m build --wheel --no-isolation
python -m pip install 'dist/megumi_engine-2.0.0rc22-py3-none-any.whl[test]'
python -I -m pytest -q
python -m tools.build_browser
python -I tools/build_author_audit.py 1
python -I tools/build_author_audit.py 1.0.1
node tools/check_browser.cjs
node tools/check_worldkit_audit.cjs dist/audit-1.0.1 dist $env:PYODIDE_DIR
git status --porcelain
```

PYODIDE_DIR must contain a local Pyodide 0.29.3 distribution with the packages in dist/manifest.json and their dependencies. No product source is required. Download from https://github.com/qy-777/megumi/releases/download/engine-v2.0.0rc22/ and verify SHA256SUMS. Tool archives use the same base with worldkit-audit-v1 or worldkit-audit-v1.0.1 as release tag. Use 1.0.1 for new rc22 work. See AUTHOR_AUDIT.md for privacy and failed trials.

```
49aa55c9d446d8033245c3d67aae836986ea9f6507d5e50027971ddbbf3c29b8  megumi_engine-2.0.0rc22-py3-none-any.whl
4e93ec7c825548f1171db1bcfe5f0b4692f2282a98bffb44827bd1322d970ec0  browser-sdk.zip
030354785d94a42e83aa481abdd9226019ad009edb8341a6bc071ee3692f036a  manifest.json
d13a3d961cdf01094b4a208e34d5ba24e466e0d2f9a7a2b4050856bf285f601c  authoring_spec.json
8acc5791f021b87c8f2f96786940e6f4b3277ac781a42146d52d95e85842d25c  capabilities.json
5d7d6a4e114f231b860eea0d8102b41060f17c1280e86e25f8c41674691c5288  worldkit-audit-1.zip
1e9ca2b15662b9e400a3cf0ef53cc42b01531a7ea29455b8a63d9b69e6b28f53  worldkit-audit-1.0.1.zip
```
