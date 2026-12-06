"""What the list alone says about the bracket."""

from __future__ import annotations

from goldfish.brackets.card_text import extra_turns, mass_land_denial
from goldfish.brackets.criteria import GAME_CHANGER_LIMIT
from goldfish.data.spellbook import Combo
from goldfish.deck.model import Deck


def _names(deck: Deck, pred) -> list[str]:
    return sorted({c.name for cid, c in enumerate(deck.cards) if c.layout != "unmatched" and pred(c) and _in_deck(deck, cid)})


def _in_deck(deck: Deck, cid: int) -> bool:
    return cid in deck.commanders or deck.counts.get(deck.cards[cid].name, 0) > 0


def content(deck: Deck, combos: list[Combo] | None) -> dict:
    """Game Changers, mass land denial, extra turns and two-card infinite
    combos in the list, each with the bracket it pushes the deck to at least."""
    gcs = _names(deck, lambda c: c.game_changer)
    mld = _land_denial_cards(deck)
    turns = _names(deck, extra_turns)
    combos = combos or []
    reasons = _game_changer_reasons(gcs)
    if mld:
        reasons.append(make_reason(4, "mass_land_denial", "Mass land denial: Wizards keeps it out of brackets 1 to 3.",
                                   [f"{r['card']} ({r['why']})" for r in mld]))
    if turns:
        reasons.append(make_reason(2, "extra_turns", "Extra-turn cards: bracket 1 allows none; brackets 2 and 3 allow a few, "
                                   "not chained (whether you chain them is not judged).", turns))
    reasons.extend(_combo_reasons(combos))
    return {
        "game_changers": gcs,
        "mass_land_denial": mld,
        "extra_turns": turns,
        "combos": [c.as_dict() for c in combos],
        "reasons": reasons,
        "floor": max([r["bracket"] for r in reasons], default=1),
    }


def _land_denial_cards(deck: Deck) -> list[dict]:
    out = []
    for cid, c in enumerate(deck.cards):
        if c.layout == "unmatched" or not _in_deck(deck, cid):
            continue
        why = mass_land_denial(c)
        if why:
            out.append({"card": c.name, "why": why})
    return sorted(out, key=lambda r: r["card"])


def _game_changer_reasons(gcs: list[str]) -> list[dict]:
    if len(gcs) > GAME_CHANGER_LIMIT[3]:
        return [make_reason(4, "game_changers", f"{len(gcs)} Game Changers: bracket 3 allows up to 3.", gcs)]
    if gcs:
        return [make_reason(3, "game_changers", f"{len(gcs)} Game Changer{'s' if len(gcs) > 1 else ''}: brackets 1 and 2 allow none.", gcs)]
    return []


def _combo_reasons(combos: list[Combo]) -> list[dict]:
    """Wizards' rules name two-card infinite combos: none in brackets 1 and 2,
    none early in the game in bracket 3 (the early part is judged by the
    simulation, in brackets.speed). A combo whose result is a land lock counts
    as mass land denial: the tool's reading, flagged as such."""
    reasons = []
    infinite = [c for c in combos if c.infinite]
    if infinite:
        n = len(infinite)
        reasons.append(make_reason(3, "combos", f"{n} two-card infinite combo{'s' if n > 1 else ''}: Wizards keeps intentional "
                                   "two-card infinite combos out of brackets 1 and 2.", [" + ".join(c.cards) for c in infinite]))
    lock = [c for c in combos if c.mld]
    if lock:
        reasons.append(make_reason(4, "combo_land_denial", "Two-card combos whose result is mass land denial (by Commander "
                                   "Spellbook's result names): Wizards keeps mass land denial out of brackets 1 to 3. Counting "
                                   "a combo's land lock as mass land denial is the tool's reading.",
                                   [f"{' + '.join(c.cards)} ({', '.join(c.mld)})" for c in lock]))
    return reasons


def make_reason(bracket: int, area: str, text: str, cards: list[str]) -> dict:
    return {"bracket": bracket, "area": area, "text": text, "cards": cards}
