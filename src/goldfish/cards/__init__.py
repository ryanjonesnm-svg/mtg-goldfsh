"""Turn a Scryfall record into the simulator's card model.

Tier 1: numbers only. The card is cast as a generic N-drop and its text is ignored.
Tier 2: typed fields plus narrow regexes over oracle text give a role and a
        set of modelled effects (mana, draw, land ramp, tutors, combat,
        triggers, activated abilities and the ways to win).
Tier 3: a user script replaces the Tier 2 behaviour (see scripts.py).

Every card carries a human readable `behaviour` and a list of `notes` naming
anything that was ignored or approximated, so nothing is approximated silently.

    build.py           build_card_model(): the role, tier and notes of a card
    model.py           the card model: faces, combat stats and the card itself
    effect_model.py    what card text does: Effect, Condition, Trigger, Activated
    roles.py           card roles: what the simulated player does with a card
    text.py            oracle text helpers shared by the parsers
    mana_abilities.py  "{T}: Add ..." lines
    lands.py           land faces
    effects.py         draws, searches, Treasure and rituals when a spell resolves
    effect_text.py     the effect vocabulary: damage, life, poison, mill, wins, tokens, pumps
    amounts.py         amounts: numbers, X, "that much" and counts ("for each elf you control")
    conditions.py      conditions on an effect ("if you have 40 or more life")
    kill_effects.py    what a spell or an entering permanent does toward winning
    triggers.py        triggered abilities ("whenever a creature you control attacks")
    activated.py       activated and loyalty abilities ("{1}, {T}: proliferate")
    combat.py          power, toughness, combat keywords, anthems and equipment
    cost_reduction.py  cost reducers ("red spells you cast cost {1} less to cast")
    win_conditions.py  static wins (drawing from an empty library)
    scripts.py         Tier 3 card scripts"""

from goldfish.cards import roles
from goldfish.cards.build import build_card_model
from goldfish.cards.model import CardModel, unmatched_model

__all__ = ["CardModel", "build_card_model", "roles", "unmatched_model"]
