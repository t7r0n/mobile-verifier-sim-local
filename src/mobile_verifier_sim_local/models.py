from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field


EventKind = Literal["heartbeat", "speedtest", "data_transfer", "subscriber_location", "coverage_object"]


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


class Hotspot(BaseModel):
    id: str
    city: str
    lat: float
    lon: float
    coverage_quality: float = Field(ge=0, le=1)


class Event(BaseModel):
    event_id: str
    hotspot_id: str
    kind: EventKind
    minute: int = Field(ge=0, le=1440)
    value: float
    quality: float = Field(ge=0, le=1)


class RewardParams(BaseModel):
    heartbeat_weight: float = 0.28
    speedtest_weight: float = 0.24
    data_weight: float = 0.2
    location_weight: float = 0.18
    coverage_weight: float = 0.1
    expected_heartbeats: int = 3
    speedtest_target_mbps: float = 100
    speedtest_multiplier: float = 1.0
    data_target_mb: float = 800
    location_radius_m: float = 200
    hnt_per_reward_unit: float = 1.0


class FixtureSet(BaseModel):
    day: str
    hotspots: list[Hotspot]
    events: list[Event]


class ComponentScore(BaseModel):
    name: str
    score: float
    reward_units: float
    evidence_event_ids: list[str]
    reason: str


class RewardBreakdown(BaseModel):
    hotspot_id: str
    city: str
    total_reward: float
    rank: int = 0
    components: list[ComponentScore]
    penalty_flags: list[str]


class Receipt(BaseModel):
    day: str
    input_hash: str
    params_hash: str
    reward_hash: str
    hotspot_count: int
    event_count: int


class ReplaySummary(BaseModel):
    run_id: str
    day: str
    hotspot_count: int
    event_count: int
    total_reward: float
    gini: float
    p95_latency_ms: float
    determinism_pass: bool
    receipt: Receipt


class WhatIfDelta(BaseModel):
    hotspot_id: str
    baseline_reward: float
    changed_reward: float
    delta: float
    delta_pct: float


class WhatIfReport(BaseModel):
    baseline_params: RewardParams
    changed_params: RewardParams
    deltas: list[WhatIfDelta]
    reward_hash_before: str
    reward_hash_after: str

