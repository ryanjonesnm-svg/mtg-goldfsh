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
    mana_abilities.py  "{T}: Add ..." lines, mana from the hand (Simian Spirit Guide), altars (Ashnod's Altar),
                       Chrome Mox's imprint
    board_mana.py      mana worked out from the board (Gaea's Cradle, Cavern of Souls, Urza's Tower) and
                       altars, as data
    mana_statics.py    mana given to others (Chromatic Lantern, Wild Growth, Mana Reflection), extra mana
                       from a land type (Crypt Ghast), better Treasures (Goldspan Dragon), rocks that do
                       not untap
    lands.py           land faces
    effects.py         a spell's searches, rituals, extra land drops and removal when it resolves
    modes.py           modal text ("choose one"): which modes a goldfish uses
    search.py          library searches: land searches and tutors
    effect_text.py     the effect vocabulary: card flow (draw, discard, wheels, scry, dig, impulse),
                       Treasure, optional costs, damage, life, poison, mill, wins, tokens (Eldrazi
                       Spawn as mana), counters and doubling them, pumps, copies of spells, abilities
                       and permanents, returns from the graveyard, and searches in triggered and
                       activated abilities
    amounts.py         amounts: numbers, X, "that much" and counts ("for each elf you control")
    conditions.py      conditions on an effect ("if you have 40 or more life")
    kill_effects.py    what a spell or an entering permanent does toward winning
    triggers.py        triggered abilities ("whenever a creature you control attacks")
    activated.py       activated and loyalty abilities ("{1}, {T}: proliferate")
    combat.py          power, toughness, combat keywords, anthems and equipment (Skullclamp's +1/-1)
    cost_reduction.py  cost reducers ("red spells you cast cost {1} less to cast") and spells that cost
                       less by themselves (The Great Henge)
    alt_costs.py       delve, convoke, improvise and affinity
    play_from.py       playing cards from the top of the library or lands from the graveyard
    cycling.py         cycling and landcycling
    keywords.py        which keywords are modelled, which do nothing in a goldfish, which are noted
    opponent_only.py   text that only acts on opponents (removal, blockers, their hands and turns), set aside
    doubling.py        trigger doublers (Panharmonicon, Echoes of Eternity) and token doublers (Doubling Season)
    copies.py          clones ("enter as a copy of a creature")
    counters.py        counter replacements (Hardened Scales), more counters entering (Metallic Mimic),
                       riot given to others, other kinds of counters a card enters with
    graveyard.py       returns from the graveyard (Eternal Witness, Reanimate), reanimation Auras,
                       milling yourself, flashback, jump-start, retrace, escape, unearth, embalm,
                       eternalize and encore
    win_conditions.py  static wins (drawing from an empty library)
    fidelity.py        the per deck summary of how much card text was read
    scripts.py         Tier 3 card scripts"""

from goldfish.cards import roles
from goldfish.cards.build import build_card_model
from goldfish.cards.model import CardModel, unmatched_model

__all__ = ["CardModel", "build_card_model", "roles", "unmatched_model"]
