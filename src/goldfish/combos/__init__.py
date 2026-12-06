"""Two-card combos as the simulation sees them.

    prerequisites.py  Commander Spellbook's card states and prerequisite
                      sentences, read into requirements the engine checks
    milestones.py     the combo milestones a deck check adds"""

from goldfish.combos.milestones import MAX_COMBO_MILESTONES, combo_detail, combo_milestones
from goldfish.combos.prerequisites import read_prerequisites, read_state

__all__ = ["MAX_COMBO_MILESTONES", "combo_detail", "combo_milestones", "read_prerequisites", "read_state"]
