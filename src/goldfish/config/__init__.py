"""Settings, milestones and the YAML config format.

    settings.py    simulation settings, the on-track bar by bracket, and the player's goal
    milestones.py  what the simulation watches for, and the defaults
    combo.py       what a Commander Spellbook combo needs, for combo milestones
    whole_range.py whole numbers or ranges of them as players type them ("5", "4-6")
    yaml_file.py   reading a per deck YAML file"""

from goldfish.config.milestones import Milestone, default_milestones, milestone_from_dict
from goldfish.config.settings import BRACKET_ON_TRACK_PCT, DEFAULT_ON_TRACK_PCT, GOALS, Settings, parse_bracket, parse_goal
from goldfish.config.yaml_file import load_config

__all__ = ["BRACKET_ON_TRACK_PCT", "DEFAULT_ON_TRACK_PCT", "GOALS", "Milestone", "Settings", "default_milestones", "load_config",
           "milestone_from_dict", "parse_bracket", "parse_goal"]
