"""Commander deck rules: warned about, never enforced unless --strict."""

from __future__ import annotations

from goldfish.deck.model import DECK_SIZE, Deck, Warning_
from goldfish.mana.colours import letters_of


def check_legality(deck: Deck) -> None:
    w = deck.warnings
    total = sum(deck.counts.values())
    if total != DECK_SIZE:
        w.append(Warning_("legality", f"deck has {total} cards including commanders; Commander requires {DECK_SIZE}"))
    if len(deck.commanders) > 2:
        w.append(Warning_("legality", f"{len(deck.commanders)} commanders; at most two are allowed"))
    for cid in deck.commanders:
        c = deck.cards[cid]
        if not c.commander_eligible and "background" not in c.type_line.lower():
            w.append(Warning_("legality", f"commander '{c.name}' is not a legendary creature and does not say it can be your commander"))
    if len(deck.commanders) == 2:
        texts = [deck.cards[c].oracle.lower() + " " + deck.cards[c].type_line.lower() for c in deck.commanders]
        pairing = ("partner", "background", "friends forever", "doctor's companion")
        if not all(any(p in t for p in pairing) for t in texts):
            w.append(Warning_("legality", "two commanders, but they do not both have a pairing ability (partner, background, ...)"))
    for name, qty in deck.counts.items():
        cid = deck.cid(name)
        c = deck.cards[cid]
        if c.role == "unmatched":
            continue
        if qty > 1:
            basic = any(lf.basic for lf in c.lands) and "basic" in c.types
            if not basic and not c.singleton_exempt and not (c.max_copies and qty <= c.max_copies):
                w.append(Warning_("legality", f"{qty} copies of '{name}' (singleton)"))
        if deck.commanders and c.identity & ~deck.identity:
            w.append(
                Warning_(
                    "legality",
                    f"'{name}' has colour identity {letters_of(c.identity)} outside the commander's {letters_of(deck.identity) or 'colourless'}",
                )
            )
        if c.legal_commander == "banned":
            w.append(Warning_("legality", f"'{name}' is banned in Commander"))
        elif c.legal_commander == "not_legal":
            w.append(Warning_("legality", f"'{name}' is not legal in Commander (for example an Un-card or digital-only card)"))
