# Mobile Verifier Sim Local

Mobile Verifier Sim Local is an offline reference implementation for deterministic mobile-network reward replay, operator explainability, and what-if parameter analysis.

It uses synthetic protobuf-shaped event envelopes for heartbeats, speed tests, data sessions, subscriber-location pings, and coverage objects. The project does not call external APIs, does not require chain access, and contains no production network data or credentials.

## Why this exists

Offline deterministic mobile reward replay and explainability simulator.

## System behavior

- Builds a compact fixture set around offline deterministic mobile reward replay and explainability simulator.
- Separates signal, failure, and reporting code so `Mobile Verifier Sim Local` can be audited without a live integration.
- Writes `mobile-verifier-sim-local` structured outputs before rendering the dashboard, which keeps the UI honest.
- Uses the `mobile-verifier-sim-local` lockfile and local commands as the reproducibility contract.

## Runbook

```bash
uv sync
uv run mobile-verifier-sim init-demo
uv run mobile-verifier-sim replay
uv run mobile-verifier-sim verify
uv run mobile-verifier-sim dashboard
```

```bash
uv run mobile-verifier-sim explain hs-alpha
```

## Inspection points

- `runs/latest/rewards.duckdb`
- `outputs/rewards.json`
- `outputs/explanations.json`
- `outputs/what_if.json`
- `outputs/receipt.json`
- `outputs/summary.json`
- `outputs/dashboard.html`

## Verification

```bash
uv run ruff check .
uv run pytest -q
uv run mobile-verifier-sim benchmark
uv run mobile-verifier-sim verify
```

## Privacy model

Every example in `mobile-verifier-sim-local` is fabricated for repeatability. Generated outputs are rebuildable artifacts, not source material.
