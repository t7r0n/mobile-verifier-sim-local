from __future__ import annotations

import json
import subprocess

from mobile_verifier_sim_local.dashboard import build_dashboard
from mobile_verifier_sim_local.fixtures import load_fixtures
from mobile_verifier_sim_local.runner import export_demo_pack, run_replay, verify_outputs
from mobile_verifier_sim_local.simulator import explain_hotspot, replay_rewards, what_if


def test_replay_is_deterministic_and_receipted() -> None:
    data = load_fixtures()
    rewards_a, receipt_a, _ = replay_rewards(fixtures=data)
    rewards_b, receipt_b, _ = replay_rewards(fixtures=data)
    assert [item.model_dump() for item in rewards_a] == [item.model_dump() for item in rewards_b]
    assert receipt_a.reward_hash == receipt_b.reward_hash
    assert len(receipt_a.input_hash) == 64


def test_explain_hotspot_has_component_evidence_and_penalties() -> None:
    explanation = explain_hotspot("hs-echo")
    assert explanation.components
    assert explanation.penalty_flags
    assert any(component.evidence_event_ids for component in explanation.components)


def test_what_if_changes_reward_hash_and_deltas() -> None:
    report = what_if(speedtest_multiplier=1.3, location_radius_m=120)
    assert report.reward_hash_before != report.reward_hash_after
    assert report.deltas
    assert any(delta.delta != 0 for delta in report.deltas)


def test_run_verify_dashboard_and_demo_pack() -> None:
    summary = run_replay()
    assert summary.determinism_pass
    ok, checks = verify_outputs()
    assert ok, checks
    dashboard = build_dashboard()
    assert "Mobile Verifier Sim Dashboard" in dashboard.read_text(encoding="utf-8")
    pack = export_demo_pack()
    assert (pack / "manifest.json").exists()


def test_jsonl_tool_loop() -> None:
    payload = {"tool": "explain", "arguments": {"hotspot_id": "hs-alpha"}}
    completed = subprocess.run(
        ["uv", "run", "--project", "elite_projects/mobile-verifier-sim-local", "mobile-verifier-sim", "tool-loop"],
        input=json.dumps(payload) + "\n",
        text=True,
        capture_output=True,
        check=True,
    )
    result = json.loads(completed.stdout)
    assert result["hotspot_id"] == "hs-alpha"
    assert result["components"]

