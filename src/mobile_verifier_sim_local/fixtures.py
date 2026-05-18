from __future__ import annotations

import json
from pathlib import Path

from mobile_verifier_sim_local.models import FixtureSet, project_root


def fixture_path() -> Path:
    return project_root() / "fixtures" / "mobile_day.json"


def load_fixtures(path: Path | None = None) -> FixtureSet:
    source = path or fixture_path()
    return FixtureSet.model_validate_json(source.read_text(encoding="utf-8"))


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")

