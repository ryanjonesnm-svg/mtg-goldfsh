"""Settings, milestones and the YAML config format.

    settings.py    simulation settings and the on-track bar by bracket
    milestones.py  what the simulation watches for, and the defaults
    combo.py       what a Commander Spellbook combo needs, for combo milestones
    whole_range.py whole numbers or ranges of them as players type them ("5", "4-6")
    yaml_file.py   reading a per deck YAML file"""

from goldfish.config.milestones import Milestone, default_milestones, milestone_from_dict
from goldfish.config.settings import BRACKET_ON_TRACK_PCT, DEFAULT_ON_TRACK_PCT, Settings, parse_bracket
from goldfish.config.yaml_file import load_config

__all__ = ["BRACKET_ON_TRACK_PCT", "DEFAULT_ON_TRACK_PCT", "Milestone", "Settings", "default_milestones", "load_config",
           "milestone_from_dict", "parse_bracket"]
