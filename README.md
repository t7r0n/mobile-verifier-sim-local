# Mobile Verifier Sim Local

Mobile Verifier Sim Local is an offline reference implementation for deterministic mobile-network reward replay, operator explainability, and what-if parameter analysis.

It uses synthetic protobuf-shaped event envelopes for heartbeats, speed tests, data sessions, subscriber-location pings, and coverage objects. The project does not call external APIs, does not require chain access, and contains no production network data or credentials.

## Quick Start

```bash
uv sync
uv run mobile-verifier-sim init-demo
uv run mobile-verifier-sim replay
uv run mobile-verifier-sim verify
uv run mobile-verifier-sim dashboard
```

Explain one node:

```bash
uv run mobile-verifier-sim explain hs-alpha
```

Run a what-if:

```bash
uv run mobile-verifier-sim what-if --speedtest-multiplier 1.25 --location-radius-m 180
```

## Outputs

- `runs/latest/rewards.duckdb`
- `outputs/rewards.json`
- `outputs/explanations.json`
- `outputs/what_if.json`
- `outputs/receipt.json`
- `outputs/summary.json`
- `outputs/dashboard.html`
- `outputs/demo_pack/`

## Validation

```bash
uv run ruff check .
uv run pytest -q
uv run mobile-verifier-sim benchmark
uv run mobile-verifier-sim verify
```

