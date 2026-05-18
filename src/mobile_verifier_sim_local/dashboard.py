from __future__ import annotations

import json
from pathlib import Path

from jinja2 import Environment, select_autoescape

from mobile_verifier_sim_local.models import ReplaySummary, project_root
from mobile_verifier_sim_local.runner import outputs_dir, run_replay


TEMPLATE = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Mobile Verifier Sim Dashboard</title>
  <style>
    :root { color-scheme: light; --bg:#f8faf7; --panel:#fff; --text:#16211e; --muted:#65736d; --line:#dce8e1; --blue:#426fd2; --green:#22966d; --red:#d85c5c; --track:#edf3ef; }
    html[data-theme="dark"] { color-scheme: dark; --bg:#101614; --panel:#18211e; --text:#eef7f2; --muted:#a4b3ad; --line:#2d3a35; --track:#26332e; }
    * { box-sizing:border-box; }
    body { margin:0; overflow-x:hidden; background:var(--bg); color:var(--text); font-family:Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }
    main { max-width:1180px; margin:0 auto; padding:32px 20px 48px; }
    header { display:flex; justify-content:space-between; gap:16px; align-items:end; margin-bottom:26px; }
    h1 { margin:0 0 8px; font-size:32px; line-height:1.08; letter-spacing:0; }
    h2 { margin:0 0 14px; font-size:22px; letter-spacing:0; }
    p { margin:0; color:var(--muted); }
    .actions { display:flex; gap:10px; align-items:center; }
    .pill,.toggle { border:1px solid var(--line); border-radius:999px; padding:8px 12px; background:var(--panel); color:var(--text); font:inherit; font-size:13px; white-space:nowrap; }
    .toggle { cursor:pointer; }
    .grid { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:14px; }
    .panel { background:var(--panel); border:1px solid var(--line); border-radius:8px; padding:18px; }
    .metric span { color:var(--muted); font-size:13px; }
    .metric strong { display:block; margin-top:8px; font-size:28px; }
    .wide { grid-column:span 2; }
    .full { grid-column:1/-1; }
    .bar { display:grid; grid-template-columns:96px 1fr 74px; gap:12px; align-items:center; margin:12px 0; }
    .track { height:13px; border-radius:999px; background:var(--track); overflow:hidden; }
    .fill { height:100%; border-radius:999px; background:var(--blue); }
    .neg { color:var(--red); }
    .ok { color:var(--green); font-weight:700; }
    .table-wrap { width:100%; overflow-x:auto; }
    table { width:100%; border-collapse:collapse; margin-top:8px; font-size:14px; }
    th,td { text-align:left; border-bottom:1px solid var(--line); padding:11px 8px; vertical-align:top; }
    th { color:var(--muted); font-weight:600; }
    @media (max-width:860px) { header { display:block; } .actions { margin-top:16px; } .grid { grid-template-columns:1fr; } .wide { grid-column:auto; } }
  </style>
  <script>
    const savedTheme = localStorage.getItem("mobile-verifier-theme") || "light";
    document.documentElement.dataset.theme = savedTheme;
    function toggleTheme() {
      const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      document.documentElement.dataset.theme = next;
      localStorage.setItem("mobile-verifier-theme", next);
      document.querySelector(".toggle").textContent = next === "dark" ? "Light" : "Dark";
    }
    window.addEventListener("DOMContentLoaded", () => {
      document.querySelector(".toggle").textContent =
        document.documentElement.dataset.theme === "dark" ? "Light" : "Dark";
    });
  </script>
</head>
<body>
<main>
  <header>
    <div>
      <h1>Mobile Verifier Sim Dashboard</h1>
      <p>Deterministic replay, reward explainability, what-if deltas, and receipts over synthetic mobile-network events.</p>
    </div>
    <div class="actions"><button class="toggle" onclick="toggleTheme()" type="button">Dark</button><div class="pill">Run {{ summary.run_id }}</div></div>
  </header>
  <section class="grid">
    <div class="panel metric"><span>Hotspots</span><strong>{{ summary.hotspot_count }}</strong></div>
    <div class="panel metric"><span>Events</span><strong>{{ summary.event_count }}</strong></div>
    <div class="panel metric"><span>Total reward</span><strong>{{ "%.3f"|format(summary.total_reward) }}</strong></div>
    <div class="panel metric"><span>Replay latency</span><strong>{{ summary.p95_latency_ms }} ms</strong></div>
    <div class="panel wide">
      <h2>Reward Rank</h2>
      {% for reward in rewards %}
      <div class="bar"><span>{{ reward.hotspot_id }}</span><div class="track"><div class="fill" style="width: {{ widths[reward.hotspot_id] }}%"></div></div><strong>{{ "%.3f"|format(reward.total_reward) }}</strong></div>
      {% endfor %}
    </div>
    <div class="panel wide">
      <h2>What-if Impact</h2>
      {% for delta in deltas %}
      <div class="bar"><span>{{ delta.hotspot_id }}</span><div class="track"><div class="fill" style="width: {{ delta_widths[delta.hotspot_id] }}%"></div></div><strong class="{{ 'neg' if delta.delta < 0 else 'ok' }}">{{ "%+.3f"|format(delta.delta) }}</strong></div>
      {% endfor %}
    </div>
    <div class="panel full">
      <h2>Explanations</h2>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Node</th><th>Flags</th><th>Top Components</th><th>Evidence Events</th></tr></thead>
          <tbody>
          {% for reward in rewards %}
            <tr><td>{{ reward.hotspot_id }}</td><td>{{ ", ".join(reward.penalty_flags) or "none" }}</td><td>{{ component_text[reward.hotspot_id] }}</td><td>{{ evidence_text[reward.hotspot_id] }}</td></tr>
          {% endfor %}
          </tbody>
        </table>
      </div>
    </div>
  </section>
</main>
</body>
</html>
"""


def build_dashboard() -> Path:
    if not (outputs_dir() / "summary.json").exists():
        run_replay()
    summary = ReplaySummary.model_validate_json((outputs_dir() / "summary.json").read_text(encoding="utf-8"))
    rewards = json.loads((outputs_dir() / "rewards.json").read_text(encoding="utf-8"))
    what_if = json.loads((outputs_dir() / "what_if.json").read_text(encoding="utf-8"))
    max_reward = max(item["total_reward"] for item in rewards) if rewards else 1
    max_delta = max(abs(item["delta"]) for item in what_if.get("deltas", [])) if what_if.get("deltas") else 1
    widths = {item["hotspot_id"]: round(item["total_reward"] / max_reward * 100, 2) for item in rewards}
    delta_widths = {item["hotspot_id"]: round(abs(item["delta"]) / max_delta * 100, 2) for item in what_if.get("deltas", [])}
    component_text = {
        item["hotspot_id"]: ", ".join(f"{component['name']}={component['score']:.2f}" for component in item["components"][:3])
        for item in rewards
    }
    evidence_text = {
        item["hotspot_id"]: ", ".join(event_id for component in item["components"] for event_id in component["evidence_event_ids"][:2])[:140]
        for item in rewards
    }
    env = Environment(autoescape=select_autoescape(enabled_extensions=("html", "xml")), trim_blocks=True, lstrip_blocks=True)
    path = project_root() / "outputs" / "dashboard.html"
    path.write_text(
        env.from_string(TEMPLATE).render(
            summary=summary,
            rewards=rewards,
            widths=widths,
            deltas=what_if.get("deltas", []),
            delta_widths=delta_widths,
            component_text=component_text,
            evidence_text=evidence_text,
        ),
        encoding="utf-8",
    )
    return path

