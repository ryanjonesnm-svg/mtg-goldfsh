"""Decks, settings and summaries built from requests."""

from __future__ import annotations

import secrets

from goldfish import brackets
from goldfish.cards import roles
from goldfish.config.milestones import default_milestones, milestone_from_dict
from goldfish.config.settings import Settings
from goldfish.data.scryfall import CardIndex
from goldfish.data.spellbook import ComboIndex
from goldfish.deck.build import apply_card_scripts, build_deck
from goldfish.deck.model import Deck
from goldfish.mana.colours import letters_of
from goldfish.report.build import card_table
from goldfish.report.static import static_stats
from goldfish.server.schemas import DeckIn, SettingsIn


def build_from(d: DeckIn, index: CardIndex, scripts_dir: str | None) -> Deck:
    deck = build_deck(d.text, index, name=d.name.strip() or "deck", commander_names=d.commanders or None, role_overrides=d.role_overrides or None)
    apply_card_scripts(deck, scripts_dir)
    return deck


def settings_from(s: SettingsIn, deck: Deck) -> Settings:
    out = Settings(
        horizon=s.horizon,
        iterations=s.iterations,
        seed=s.seed if s.seed is not None else secrets.randbelow(2**31),
        game=s.game,
        on_the_play=s.on_the_play,
        keep_lands=[tuple(r) for r in s.keep_lands] if s.keep_lands else None,
        bracket=s.bracket,
        on_track_override=s.on_track_pct,
        land_range=tuple(s.land_range) if s.land_range else None,
        goal=s.goal,
        goal_bracket=s.goal_bracket,
    )
    out.milestones = [milestone_from_dict(m.model_dump()) for m in s.milestones]
    if not out.milestones:
        cmds = [deck.cards[c] for c in deck.commanders]
        out.milestones = default_milestones([c.name for c in cmds], min((c.mana_value for c in cmds), default=None))
        out.milestones_are_default = True
    out.validate()
    return out


def bracket_hints(deck: Deck, combos: ComboIndex | None) -> dict:
    """What the list alone says about its bracket, shown while the player picks
    one. The speed part needs the simulation and comes with the check."""
    out = brackets.content(deck, combos.find(deck) if combos is not None else None)
    out["combos_checked"] = combos is not None
    return out


def deck_summary(deck: Deck, combos: ComboIndex | None = None) -> dict:
    cmds = [deck.cards[c] for c in deck.commanders]
    mv = min((c.mana_value for c in cmds), default=None)
    rows = card_table(deck)
    by_name = {c.name: c for c in deck.cards}
    for r in rows:
        c = by_name[r["name"]]
        r["types"] = sorted(c.types)
        r["overridable"] = (not c.is_land) and r["role"] != roles.UNMATCHED
        r["permanent"] = c.permanent or c.is_land
    types = sorted({t for c in deck.cards for t in c.types if t in ("artifact", "creature", "enchantment", "planeswalker", "land", "battle")})
    return {
        "name": deck.name,
        "commanders": [c.name for c in cmds],
        "commander_candidates": sorted(c.name for c in deck.cards if c.commander_eligible or "background" in c.type_line.lower()),
        "identity": letters_of(deck.identity) or "colourless",
        "total": sum(deck.counts.values()),
        "library_size": len(deck.library),
        "warnings": [w.as_dict() for w in deck.warnings],
        "unmatched": deck.unmatched,
        "excluded": deck.excluded,
        "cards": rows,
        "static": static_stats(deck),
        "default_milestones": [m.as_dict() for m in default_milestones([c.name for c in cmds], mv)],
        "card_types": types,
        "overridable_roles": sorted(roles.OVERRIDABLE_ROLES),
        "bracket_hints": bracket_hints(deck, combos),
    }
