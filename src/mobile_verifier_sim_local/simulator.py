from __future__ import annotations

import hashlib
import json
import time
import uuid
from collections import defaultdict

from mobile_verifier_sim_local.fixtures import load_fixtures
from mobile_verifier_sim_local.models import (
    ComponentScore,
    Event,
    FixtureSet,
    Receipt,
    ReplaySummary,
    RewardBreakdown,
    RewardParams,
    WhatIfDelta,
    WhatIfReport,
)


def replay_rewards(fixtures: FixtureSet | None = None, params: RewardParams | None = None) -> tuple[list[RewardBreakdown], Receipt, float]:
    start = time.perf_counter()
    data = fixtures or load_fixtures()
    active_params = params or RewardParams()
    grouped: dict[str, list[Event]] = defaultdict(list)
    for event in sorted(data.events, key=lambda item: (item.hotspot_id, item.minute, item.event_id)):
        grouped[event.hotspot_id].append(event)

    rewards = []
    for hotspot in data.hotspots:
        events = grouped[hotspot.id]
        components = [
            _heartbeat_score(events, active_params),
            _speedtest_score(events, active_params),
            _data_score(events, active_params),
            _location_score(events, active_params),
            _coverage_score(events, hotspot.coverage_quality, active_params),
        ]
        penalty_flags = _penalties(components)
        total = sum(item.reward_units for item in components) * active_params.hnt_per_reward_unit
        rewards.append(
            RewardBreakdown(
                hotspot_id=hotspot.id,
                city=hotspot.city,
                total_reward=round(total, 6),
                components=components,
                penalty_flags=penalty_flags,
            )
        )

    rewards = sorted(rewards, key=lambda item: (-item.total_reward, item.hotspot_id))
    for index, reward in enumerate(rewards, start=1):
        reward.rank = index
    receipt = _receipt(data, active_params, rewards)
    return rewards, receipt, (time.perf_counter() - start) * 1000


def summarize_replay(run_id: str, fixtures: FixtureSet, rewards: list[RewardBreakdown], receipt: Receipt, latency_ms: float) -> ReplaySummary:
    total = round(sum(item.total_reward for item in rewards), 6)
    second_rewards, second_receipt, _ = replay_rewards(fixtures=fixtures, params=RewardParams())
    return ReplaySummary(
        run_id=run_id,
        day=fixtures.day,
        hotspot_count=len(fixtures.hotspots),
        event_count=len(fixtures.events),
        total_reward=total,
        gini=round(_gini([item.total_reward for item in rewards]), 6),
        p95_latency_ms=round(latency_ms, 4),
        determinism_pass=[item.model_dump() for item in second_rewards] == [item.model_dump() for item in rewards]
        and second_receipt.reward_hash == receipt.reward_hash,
        receipt=receipt,
    )


def explain_hotspot(hotspot_id: str, fixtures: FixtureSet | None = None, params: RewardParams | None = None) -> RewardBreakdown:
    rewards, _, _ = replay_rewards(fixtures=fixtures, params=params)
    for reward in rewards:
        if reward.hotspot_id == hotspot_id:
            return reward
    raise ValueError(f"unknown hotspot: {hotspot_id}")


def what_if(
    speedtest_multiplier: float = 1.0,
    location_radius_m: float = 200,
    hnt_per_reward_unit: float = 1.0,
    fixtures: FixtureSet | None = None,
) -> WhatIfReport:
    data = fixtures or load_fixtures()
    baseline_params = RewardParams()
    changed_params = RewardParams(
        speedtest_multiplier=speedtest_multiplier,
        location_radius_m=location_radius_m,
        hnt_per_reward_unit=hnt_per_reward_unit,
    )
    baseline, baseline_receipt, _ = replay_rewards(fixtures=data, params=baseline_params)
    changed, changed_receipt, _ = replay_rewards(fixtures=data, params=changed_params)
    changed_by_id = {item.hotspot_id: item for item in changed}
    deltas = []
    for item in baseline:
        after = changed_by_id[item.hotspot_id]
        delta = round(after.total_reward - item.total_reward, 6)
        deltas.append(
            WhatIfDelta(
                hotspot_id=item.hotspot_id,
                baseline_reward=item.total_reward,
                changed_reward=after.total_reward,
                delta=delta,
                delta_pct=round(delta / item.total_reward * 100, 4) if item.total_reward else 0.0,
            )
        )
    return WhatIfReport(
        baseline_params=baseline_params,
        changed_params=changed_params,
        deltas=sorted(deltas, key=lambda item: abs(item.delta), reverse=True),
        reward_hash_before=baseline_receipt.reward_hash,
        reward_hash_after=changed_receipt.reward_hash,
    )


def run_id() -> str:
    return f"run-{uuid.uuid4().hex[:12]}"


def _events(events: list[Event], kind: str) -> list[Event]:
    return [event for event in events if event.kind == kind]


def _heartbeat_score(events: list[Event], params: RewardParams) -> ComponentScore:
    selected = _events(events, "heartbeat")
    score = min(1.0, len(selected) / params.expected_heartbeats)
    if selected:
        score *= sum(event.quality for event in selected) / len(selected)
    return ComponentScore(
        name="heartbeat",
        score=round(score, 6),
        reward_units=round(score * params.heartbeat_weight, 6),
        evidence_event_ids=[event.event_id for event in selected],
        reason=f"{len(selected)}/{params.expected_heartbeats} expected heartbeats with quality weighting",
    )


def _speedtest_score(events: list[Event], params: RewardParams) -> ComponentScore:
    selected = _events(events, "speedtest")
    best = max(selected, key=lambda event: event.value * event.quality, default=None)
    score = 0.0 if best is None else min(1.0, best.value / params.speedtest_target_mbps) * best.quality
    score = min(1.0, score * params.speedtest_multiplier)
    return ComponentScore(
        name="speedtest",
        score=round(score, 6),
        reward_units=round(score * params.speedtest_weight, 6),
        evidence_event_ids=[] if best is None else [best.event_id],
        reason="best speedtest normalized by target throughput and quality",
    )


def _data_score(events: list[Event], params: RewardParams) -> ComponentScore:
    selected = _events(events, "data_transfer")
    total_mb = sum(event.value * event.quality for event in selected)
    score = min(1.0, total_mb / params.data_target_mb)
    return ComponentScore(
        name="data_transfer",
        score=round(score, 6),
        reward_units=round(score * params.data_weight, 6),
        evidence_event_ids=[event.event_id for event in selected],
        reason=f"{total_mb:.1f} quality-adjusted MB against {params.data_target_mb:.0f} MB target",
    )


def _location_score(events: list[Event], params: RewardParams) -> ComponentScore:
    selected = _events(events, "subscriber_location")
    valid = [event for event in selected if event.value <= params.location_radius_m]
    score = sum(max(0.0, 1 - event.value / params.location_radius_m) * event.quality for event in valid)
    score = min(1.0, score)
    return ComponentScore(
        name="subscriber_location",
        score=round(score, 6),
        reward_units=round(score * params.location_weight, 6),
        evidence_event_ids=[event.event_id for event in valid],
        reason=f"{len(valid)}/{len(selected)} location pings inside {params.location_radius_m:.0f} m radius",
    )


def _coverage_score(events: list[Event], coverage_quality: float, params: RewardParams) -> ComponentScore:
    selected = _events(events, "coverage_object")
    score = coverage_quality if selected else 0.0
    return ComponentScore(
        name="coverage_object",
        score=round(score, 6),
        reward_units=round(score * params.coverage_weight, 6),
        evidence_event_ids=[event.event_id for event in selected],
        reason="declared coverage object quality",
    )


def _penalties(components: list[ComponentScore]) -> list[str]:
    flags = []
    by_name = {item.name: item for item in components}
    if by_name["heartbeat"].score < 0.75:
        flags.append("heartbeat_gap")
    if by_name["speedtest"].score < 0.5:
        flags.append("slow_speedtest")
    if by_name["subscriber_location"].score == 0:
        flags.append("location_out_of_radius")
    return flags


def _receipt(data: FixtureSet, params: RewardParams, rewards: list[RewardBreakdown]) -> Receipt:
    input_payload = data.model_dump(mode="json")
    params_payload = params.model_dump(mode="json")
    reward_payload = [reward.model_dump(mode="json") for reward in rewards]
    return Receipt(
        day=data.day,
        input_hash=_sha(input_payload),
        params_hash=_sha(params_payload),
        reward_hash=_sha(reward_payload),
        hotspot_count=len(data.hotspots),
        event_count=len(data.events),
    )


def _sha(payload: object) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _gini(values: list[float]) -> float:
    if not values or sum(values) == 0:
        return 0.0
    ordered = sorted(values)
    n = len(ordered)
    weighted = sum((index + 1) * value for index, value in enumerate(ordered))
    return (2 * weighted) / (n * sum(ordered)) - (n + 1) / n

