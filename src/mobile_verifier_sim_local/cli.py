from __future__ import annotations

import json
import sys

import typer
from rich.console import Console
from rich.table import Table

from mobile_verifier_sim_local.dashboard import build_dashboard
from mobile_verifier_sim_local.fixtures import load_fixtures
from mobile_verifier_sim_local.runner import benchmark, export_demo_pack, init_demo, run_replay, verify_outputs
from mobile_verifier_sim_local.simulator import explain_hotspot, replay_rewards, what_if


app = typer.Typer(help="Offline deterministic mobile reward replay simulator.")
console = Console()


@app.command("init-demo")
def init_demo_command(force: bool = typer.Option(False, "--force")) -> None:
    init_demo(force=force)
    console.print("[green]Initialized synthetic mobile reward demo store.[/green]")


@app.command("replay")
def replay_command() -> None:
    summary = run_replay()
    console.print_json(summary.model_dump_json(indent=2))
    if not summary.determinism_pass:
        raise typer.Exit(1)


@app.command("explain")
def explain_command(hotspot_id: str) -> None:
    console.print_json(explain_hotspot(hotspot_id).model_dump_json(indent=2))


@app.command("what-if")
def what_if_command(
    speedtest_multiplier: float = typer.Option(1.0, "--speedtest-multiplier", min=0.1, max=5.0),
    location_radius_m: float = typer.Option(200.0, "--location-radius-m", min=10.0, max=1000.0),
    hnt_per_reward_unit: float = typer.Option(1.0, "--hnt-per-reward-unit", min=0.01, max=100.0),
) -> None:
    report = what_if(
        speedtest_multiplier=speedtest_multiplier,
        location_radius_m=location_radius_m,
        hnt_per_reward_unit=hnt_per_reward_unit,
    )
    console.print_json(report.model_dump_json(indent=2))


@app.command("tool-loop")
def tool_loop_command() -> None:
    data = load_fixtures()
    for line in sys.stdin:
        if not line.strip():
            continue
        payload = json.loads(line)
        tool = str(payload["tool"])
        args = dict(payload.get("arguments", {}))
        if tool == "replay":
            rewards, receipt, latency_ms = replay_rewards(fixtures=data)
            print(json.dumps({"rewards": [item.model_dump(mode="json") for item in rewards], "receipt": receipt.model_dump(mode="json"), "latency_ms": latency_ms}))
        elif tool == "explain":
            print(explain_hotspot(str(args["hotspot_id"]), fixtures=data).model_dump_json())
        elif tool == "what_if":
            print(
                what_if(
                    speedtest_multiplier=float(args.get("speedtest_multiplier", 1.0)),
                    location_radius_m=float(args.get("location_radius_m", 200.0)),
                    fixtures=data,
                ).model_dump_json()
            )
        else:
            raise typer.BadParameter(f"unknown tool: {tool}")


@app.command("verify")
def verify_command() -> None:
    ok, checks = verify_outputs()
    table = Table(title="Verification")
    table.add_column("Gate")
    table.add_column("Status")
    for gate, status in checks.items():
        table.add_row(gate, "PASS" if status else "FAIL")
    console.print(table)
    if not ok:
        raise typer.Exit(1)


@app.command("dashboard")
def dashboard_command() -> None:
    path = build_dashboard()
    console.print(f"[green]Dashboard written:[/green] {path}")


@app.command("benchmark")
def benchmark_command(iterations: int = typer.Option(200, "--iterations", min=1)) -> None:
    summary = benchmark(iterations=iterations)
    table = Table(title="Benchmark")
    table.add_column("Metric")
    table.add_column("Value")
    table.add_row("hotspots", str(summary.hotspot_count))
    table.add_row("events", str(summary.event_count))
    table.add_row("total reward", f"{summary.total_reward:.6f}")
    table.add_row("gini", f"{summary.gini:.4f}")
    table.add_row("latency", f"{summary.p95_latency_ms} ms")
    table.add_row("determinism", str(summary.determinism_pass))
    console.print(table)
    if not summary.determinism_pass:
        raise typer.Exit(1)


@app.command("export-demo-pack")
def export_demo_pack_command() -> None:
    path = export_demo_pack()
    console.print(f"[green]Demo pack exported:[/green] {path}")


def main() -> None:
    app()


if __name__ == "__main__":
    main()

