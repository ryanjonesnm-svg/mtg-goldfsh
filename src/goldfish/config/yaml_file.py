"""Reading settings and milestones from a per deck YAML file."""

from __future__ import annotations

from pathlib import Path

import yaml

from goldfish.config.milestones import milestone_from_dict
from goldfish.config.settings import Settings, parse_bracket, parse_goal
from goldfish.config.whole_range import parse_whole_range

KNOWN_KEYS = {
    "horizon_turns",
    "iterations",
    "seed",
    "game",
    "bracket",
    "goal",
    "goal_bracket",
    "on_the_play",
    "mulligan",
    "thresholds",
    "land_count",
    "milestones",
    "role_overrides",
    "scripts_dir",
}


def load_config(path: str | Path | None) -> Settings:
    s = Settings()
    if path is None:
        return s
    p = Path(path)
    data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    unknown = set(data) - KNOWN_KEYS
    if unknown:
        raise ValueError(f"unknown config keys in {p}: {sorted(unknown)}")
    s.horizon = int(data.get("horizon_turns", s.horizon))
    s.iterations = int(data.get("iterations", s.iterations))
    if data.get("seed") is not None:
        s.seed = int(data["seed"])
    s.game = str(data.get("game", s.game))
    s.bracket = parse_bracket(data.get("bracket"))
    s.goal = parse_goal(data.get("goal"))
    s.goal_bracket = parse_bracket(data.get("goal_bracket"))
    s.on_the_play = bool(data.get("on_the_play", s.on_the_play))
    mull = data.get("mulligan") or {}
    if "keep_lands" in mull:
        s.keep_lands = [tuple(int(x) for x in r) for r in mull["keep_lands"]]
    s.mulligan_custom = mull.get("custom")
    th = data.get("thresholds") or {}
    if "screw" in th:
        s.screw_turn = int(th["screw"].get("turn", s.screw_turn))
        s.screw_max_lands = int(th["screw"].get("max_lands", s.screw_max_lands))
    if "flood" in th:
        s.flood_turn = int(th["flood"].get("turn", s.flood_turn))
        s.flood_fraction = float(th["flood"].get("min_land_fraction", s.flood_fraction))
    if th.get("on_track_pct") is not None:
        s.on_track_override = float(th["on_track_pct"])
    s.land_range = parse_whole_range(data.get("land_count"), "land_count", "36-38")
    s.milestones = [milestone_from_dict(m) for m in data.get("milestones", []) or []]
    s.role_overrides = {str(k): str(v) for k, v in (data.get("role_overrides") or {}).items()}
    if data.get("scripts_dir"):
        sd = Path(data["scripts_dir"])
        s.scripts_dir = str(sd if sd.is_absolute() else (p.parent / sd))
    return s
