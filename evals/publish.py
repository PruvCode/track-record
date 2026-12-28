"""Puts the saved evaluation results into the one small file the dashboard shows. It measures nothing itself.

Run after the others: uv run python evals/publish.py
"""

import json
from pathlib import Path

HERE = Path(__file__).parent


def build() -> dict:
    sim, defence = (json.loads((HERE / f"{name}.json").read_text()) for name in ("simulation", "defence"))
    speed = json.loads((HERE / "performance.json").read_text())
    held, shown = sim["held_out"], ("first try good", "right choice", "good newcomers hired", "inequality")
    return {
        "about": sim["about"], "made_at": sim["made_at"], "runs": sim["runs"], "seeds": sim["seeds"], "worlds": list(held["worlds"]),
        "policies": [{"name": name, "measures": {m: row["measures"][m] for m in shown}, "gain": row["against original"]["first try good"],
                      "passes": sim["decisions"].get(name, {}).get("passes"), "worse_in": sim["decisions"].get(name, {}).get("worse in", [])}
                     for name, row in held["overall"].items()],
        "by_world": {world: {name: row["measures"]["first try good"] for name, row in rows.items()} for world, rows in held["worlds"].items()},
        "defence": defence, "speed": speed,
    }


if __name__ == "__main__":
    target = HERE.parent / "trackrecord" / "benchmark.json"
    target.write_text(json.dumps(build(), separators=(",", ":")) + "\n")
    print(f"Saved {target} ({target.stat().st_size // 1000} kB)")
