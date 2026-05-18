# Security Review

## Scope

Local CLI, deterministic synthetic event fixtures, reward replay, what-if analysis, explanation generation, DuckDB run store, static dashboard, and demo-pack export.

## Assessment

The application is offline and synthetic-only. It does not contact external APIs, load credentials, mutate global configuration, or execute shell commands at runtime.

## Controls

- Event fixtures are parsed through Pydantic models.
- Reward computation is deterministic and emits receipt hashes for inputs, parameters, and reward output.
- DuckDB writes use parameterized inserts.
- Dashboard rendering uses Jinja autoescaping.
- Runtime state, outputs, caches, and virtual environments are ignored by git.

## Focused Scan Status

Completed 2026-05-18.

Threat model: local offline CLI and dashboard over synthetic mobile-network event fixtures. Primary risks are accidental credential/data inclusion, unsafe command execution, untrusted HTML rendering, nondeterministic reward output, and run-store corruption under concurrent local use.

Finding discovery:

- Secret/public-hygiene scan found no credentials, private tokens, private customer data, or campaign artifacts in committed source candidates.
- Dangerous sink scan found no runtime shell execution, network clients, dynamic `eval`/`exec`, pickle, YAML loading, or socket use in `src/`.
- The only `subprocess` use is in tests to black-box validate the CLI JSONL tool loop.
- DuckDB writes use parameterized statements and a workspace-local file lock.
- Dashboard output is generated from local JSON through Jinja autoescaping.
- Reward results include deterministic input, parameter, and output hashes.

Validation: no reportable findings.

Residual risk: this is a reference local simulator, not a production verifier. Production use would need canonical protobuf ingestion, signed input archives, authenticated operator access, rate limits, and audited parity checks against the production reward implementation.
