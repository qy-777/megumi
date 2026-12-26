# WorldKit modeling guide · 2.3.0

Use this guide with the source archive for tag **engine-v2.3.0** and its matching wheel. The examples are synthetic. A local run needs no account, server, model calls or GPU.

## First run

From the extracted source root create a Python 3.11+ environment. Activate it, then run the commands below. The first installation may need the package index for dependencies. For an offline install supply a local wheelhouse. Alternatively install the verified release wheel instead of building from source.

~~~sh
python -m venv .venv
# POSIX
. .venv/bin/activate
# On Windows PowerShell use .venv\Scripts\Activate.ps1 instead.
python -m pip install .
python -I -X utf8 examples/institutions/preflight.py examples/institutions/main.json
python -I examples/institutions/run.py
python -I -X utf8 examples/institutions/preflight.py demo
python -I -X utf8 examples/institutions/preflight.py test
~~~

The [world](../examples/institutions/main.json), [batch plan](../examples/institutions/main-plan.json) and [driver](../examples/institutions/run.py) demonstrate seven seats over nine steps. The final replay fingerprint is **560cd4e13e4819e05950b03db3b9f15b**. An initial private message is relayed at step 3. The former delegate and former holder cannot authorize payment. After approval by two people at step 5, a subsequent appointment leaves that approval intact. The recipient receives one unit at step 7 and can spend it at step 8. The printed journal is only for a trusted local operator.

## Choose a modeling contract

| Need | Public entry in megumi.worldkit | Scope |
| --- | --- | --- |
| Movement, tasks, messages and deals | compile_world | [Capacity](WORLDKIT_CAPACITY.md), [bindings](BINDINGS.md) and [agreements](WORLDKIT_AGREEMENTS.md) |
| Distinct asset and budget declarations, named task fees | compile_resources | [Resources and citations](RESOURCES.md), fixed fee with a unique debit source |
| Account transfers, production, consumption, escrow, changing posts and joint signatures | compile_institutions | [Institution contract](INSTITUTIONS.md), one location and one immediate zero-effect task per step |
| Controlled relay, manual citation, audit and replay | EvidenceHost | [Host responsibilities](HOST.md), authenticate seats outside the engine |

WorldKit lowers declarations to the SDK. Runtime applies rules to the existing ledger and event stream. The kernel owns physical delivery. A consumer owns authentication, seat binding, prompts, display and trusted evidence storage. Keep a source world and plan with the exact SDK version, seed, configuration hash and audit anchor. Avoid duplicating settlement in a client.

## Person versus office

Open [person.json](../examples/institutions/person.json). The demo runs [the same plan](../examples/institutions/person-plan.json) twice with both r1 and r4 waiting at step 4 to exclude early approval. The first requirement at /institutions/rules/sign/requires/0 is the only difference between runs.

~~~json
{"person":"r1"}
~~~

Replace that single object with the following to let the incumbent sign.

~~~json
{"org":"team","post":"lead"}
~~~

At step 5 the new holder r3 and the second signer r4 act together. In the first run the escrow refunds r1. In the second it pays r5. The account owner and the holder of the earlier private message remain r1. This example has no delegation rules. Changing an office with delegations also requires reviewing those permissions.

## Explicit author preflight v2

Use the [source tool](../examples/institutions/preflight.py) on a JSON file before accepting a world. It calls the installed compiler and reports field hints on failure. When compilation succeeds it checks signer eligibility using initial and declarable appointments, rule-specific delegation targets and the compiled seat menus. A subset of signature slots with fewer possible people than slots is impossible. The tool reports NO_DISTINCT_SIGNERS with both declaration and owner paths. Try restricting the owners of action 6 in a copy of main.json to [2]. Only r1 or r3 can hold the required post. The compiler still accepts the declaration, while preflight reports compiled=true, ok=false and exits 1. A successful check does not establish temporal reachability. A temporarily unauthorized attempt remains a legal input and spends a step.

## Upgrade and rollback

Install each version into a separate environment. Verify SHA256SUMS, SOURCE.txt and manifest.json before loading the wheel or browser-sdk.zip. Compare the same original world and plan on each target with a fresh session. Verify private projections, refusal and retry, full replay and audit. The audit payload binds its SDK version. Keep the original verifier and trusted anchor for historical evidence. A consumer can stay on its existing pin. Revert by selecting that full previous environment with its original inputs and saves. Never mix bundles or open new saves with an older engine.

## Release maintenance

Each contract revision must update this entry, the scenario, expected outputs and schema review together. Build from a clean tag with SOURCE_DATE_EPOCH set to the commit timestamp. Install the wheel with the test extra in a clean environment and run the following at the source root with PYODIDE_DIR pointing to local Pyodide packages.

~~~sh
python -I -m pytest -q
python -m tools.build_browser
node tools/check_browser.cjs
python -I tools/institution_vectors.py
node tools/check_institutions.cjs
~~~

The local comparison file under dist is for tests only. Publish only reviewed assets. Record the exact commit and per-file hashes. Retain all previous release assets. Each downstream owner checks the installed pin, world hash, first mismatch, privacy boundary and rollback path before separately accepting a migration.
