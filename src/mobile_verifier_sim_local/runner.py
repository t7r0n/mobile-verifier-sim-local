from __future__ import annotations

import json
import shutil
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import duckdb

from mobile_verifier_sim_local.fixtures import fixture_path, load_fixtures
from mobile_verifier_sim_local.models import ReplaySummary, RewardBreakdown, project_root
from mobile_verifier_sim_local.simulator import explain_hotspot, replay_rewards, run_id, summarize_replay, what_if

try:
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None


def runs_dir() -> Path:
    return project_root() / "runs" / "latest"


def outputs_dir() -> Path:
    return project_root() / "outputs"


def init_demo(force: bool = False) -> None:
    with _workspace_lock():
        _init_demo_unlocked(force=force)


def _init_demo_unlocked(force: bool = False) -> None:
    if force:
        shutil.rmtree(runs_dir(), ignore_errors=True)
        shutil.rmtree(outputs_dir(), ignore_errors=True)
    runs_dir().mkdir(parents=True, exist_ok=True)
    outputs_dir().mkdir(parents=True, exist_ok=True)
    _connect().close()


def run_replay() -> ReplaySummary:
    with _workspace_lock():
        return _run_replay_unlocked()


def _run_replay_unlocked() -> ReplaySummary:
    _init_demo_unlocked(force=True)
    data = load_fixtures()
    rewards, receipt, latency_ms = replay_rewards(fixtures=data)
    summary = summarize_replay(run_id(), data, rewards, receipt, latency_ms)
    report = what_if(speedtest_multiplier=1.2, location_radius_m=150, fixtures=data)
    explanations = [explain_hotspot(hotspot.id, fixtures=data) for hotspot in data.hotspots]
    _write_outputs(summary, rewards, explanations, report.model_dump(mode="json"))
    _write_db(summary, rewards)
    return summary


def benchmark(iterations: int = 200) -> ReplaySummary:
    with _workspace_lock():
        data = load_fixtures()
        last_summary: ReplaySummary | None = None
        for _ in range(iterations):
            rewards, receipt, latency_ms = replay_rewards(fixtures=data)
            last_summary = summarize_replay(run_id(), data, rewards, receipt, latency_ms)
        if last_summary is None:
            raise ValueError("iterations must be positive")
        _write_outputs(last_summary, rewards, [explain_hotspot(hotspot.id, fixtures=data) for hotspot in data.hotspots], {})
        _write_db(last_summary, rewards)
        return last_summary


def verify_outputs() -> tuple[bool, dict[str, Any]]:
    with _workspace_lock():
        summary_path = outputs_dir() / "summary.json"
        if not summary_path.exists():
            return False, {"error": "replay has not produced summary.json"}
        summary = ReplaySummary.model_validate_json(summary_path.read_text(encoding="utf-8"))
        rewards = [
            RewardBreakdown.model_validate(item)
            for item in json.loads((outputs_dir() / "rewards.json").read_text(encoding="utf-8"))
        ]
        con = _connect()
        try:
            reward_rows = con.execute("select count(*) from rewards").fetchone()[0]
            component_rows = con.execute("select count(*) from components").fetchone()[0]
        finally:
            con.close()
        checks = {
            "hotspot_count_match": reward_rows == summary.hotspot_count == len(rewards),
            "component_rows_present": component_rows == summary.hotspot_count * 5,
            "determinism_pass": summary.determinism_pass,
            "receipt_hashes_present": all(
                len(value) == 64
                for value in [
                    summary.receipt.input_hash,
                    summary.receipt.params_hash,
                    summary.receipt.reward_hash,
                ]
            ),
            "penalty_flags_present": any(reward.penalty_flags for reward in rewards),
            "latency_gate": summary.p95_latency_ms < 600,
            "core_output_files": all(
                (outputs_dir() / name).exists()
                for name in ["summary.json", "rewards.json", "explanations.json", "what_if.json", "receipt.json"]
            ),
        }
        checks["overall_pass"] = all(checks.values())
        return checks["overall_pass"], checks


def export_demo_pack() -> Path:
    with _workspace_lock():
        if not (outputs_dir() / "summary.json").exists():
            _run_replay_unlocked()
        pack = outputs_dir() / "demo_pack"
        shutil.rmtree(pack, ignore_errors=True)
        pack.mkdir(parents=True, exist_ok=True)
        for source in [
            fixture_path(),
            outputs_dir() / "summary.json",
            outputs_dir() / "rewards.json",
            outputs_dir() / "explanations.json",
            outputs_dir() / "what_if.json",
            outputs_dir() / "receipt.json",
        ]:
            shutil.copy2(source, pack / source.name)
        (pack / "manifest.json").write_text(
            json.dumps(
                {
                    "artifact": "mobile-verifier-sim-local demo pack",
                    "contents": sorted(path.name for path in pack.iterdir()),
                    "data": "synthetic only",
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        return pack


def _write_outputs(
    summary: ReplaySummary,
    rewards: list[RewardBreakdown],
    explanations: list[RewardBreakdown],
    what_if_report: dict[str, Any],
) -> None:
    outputs_dir().mkdir(parents=True, exist_ok=True)
    (outputs_dir() / "summary.json").write_text(summary.model_dump_json(indent=2), encoding="utf-8")
    (outputs_dir() / "receipt.json").write_text(summary.receipt.model_dump_json(indent=2), encoding="utf-8")
    (outputs_dir() / "rewards.json").write_text(
        json.dumps([reward.model_dump(mode="json") for reward in rewards], indent=2),
        encoding="utf-8",
    )
    (outputs_dir() / "explanations.json").write_text(
        json.dumps([reward.model_dump(mode="json") for reward in explanations], indent=2),
        encoding="utf-8",
    )
    (outputs_dir() / "what_if.json").write_text(json.dumps(what_if_report, indent=2), encoding="utf-8")


def _write_db(summary: ReplaySummary, rewards: list[RewardBreakdown]) -> None:
    con = _connect()
    try:
        con.execute("delete from rewards")
        con.execute("delete from components")
        for reward in rewards:
            con.execute(
                "insert into rewards values (?, ?, ?, ?, ?)",
                [summary.run_id, reward.hotspot_id, reward.city, reward.rank, reward.total_reward],
            )
            for component in reward.components:
                con.execute(
                    "insert into components values (?, ?, ?, ?, ?, ?)",
                    [
                        summary.run_id,
                        reward.hotspot_id,
                        component.name,
                        component.score,
                        component.reward_units,
                        ",".join(component.evidence_event_ids),
                    ],
                )
    finally:
        con.close()


def _connect() -> duckdb.DuckDBPyConnection:
    runs_dir().mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(runs_dir() / "rewards.duckdb"))
    con.execute(
        """
        create table if not exists rewards (
            run_id varchar,
            hotspot_id varchar,
            city varchar,
            rank integer,
            total_reward double
        )
        """
    )
    con.execute(
        """
        create table if not exists components (
            run_id varchar,
            hotspot_id varchar,
            component varchar,
            score double,
            reward_units double,
            evidence_event_ids varchar
        )
        """
    )
    return con


@contextmanager
def _workspace_lock() -> Any:
    lock_path = project_root() / ".mobile-verifier-sim.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+", encoding="utf-8") as handle:
        if fcntl is not None:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            if fcntl is not None:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
