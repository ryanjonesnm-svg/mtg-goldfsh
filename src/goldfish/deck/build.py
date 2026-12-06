"""Building a deck from a decklist and the card index."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from goldfish.cards.build import build_card_model
from goldfish.cards.model import CardModel, unmatched_model
from goldfish.cards.scripts import apply_scripts, discover
from goldfish.data.scryfall import CardIndex
from goldfish.deck.decklist import ParsedDeck, parse_decklist
from goldfish.deck.legality import check_legality
from goldfish.deck.model import Deck, Warning_
from goldfish.mana.colours import mask_of

NO_COMMANDER = ("no commander identified (use --commander, an Archidekt [Commander] category, or a 'Commander:' header): "
                "simulating with every card in the library and no command zone")


@dataclass
class _Entry:
    """One card name in the deck, its duplicate lines merged."""

    record: dict | None  # the Scryfall record, or None when the name matched nothing
    qty: int
    commander_hint: bool  # the list marked it as a commander


def build_deck(
    text: str,
    index: CardIndex,
    name: str = "deck",
    commander_names: list[str] | None = None,
    role_overrides: dict[str, str] | None = None,
) -> Deck:
    parsed: ParsedDeck = parse_decklist(text)
    deck = Deck(name=name, cards=[], library=[], commanders=[], identity=0, warnings=[], unmatched=[], excluded=[],
                hints=parsed.hints, counts={})
    entries = _match_lines(parsed, index, deck)
    commander_list = _commanders(entries, index, commander_names, deck.warnings)
    deck.identity = _colour_identity(entries, commander_list)
    overrides = role_overrides or {}
    unknown_overrides = [n for n in overrides if n not in entries]
    if unknown_overrides:
        raise ValueError(f"role_overrides name cards not in the deck: {unknown_overrides}")
    _lay_out(deck, entries, commander_list, overrides)
    if deck.excluded:
        deck.warnings.append(Warning_("data", f"{len(deck.excluded)} line(s) excluded as sideboard, maybeboard or tokens"))
    check_legality(deck)
    return deck


def load_deck_file(path, index: CardIndex, **kwargs) -> Deck:
    p = Path(path)
    text = p.read_text(encoding="utf-8-sig")
    return build_deck(text, index, name=kwargs.pop("name", None) or p.stem, **kwargs)


def apply_card_scripts(deck: Deck, scripts_dir: str | None) -> None:
    """Tier 3: the scripts in scripts_dir replace their cards' behaviour. Each
    one applied is noted in the deck's warnings."""
    if not scripts_dir:
        return
    for msg in apply_scripts(deck, discover(scripts_dir)):
        deck.warnings.append(Warning_("script", msg))


def _match_lines(parsed: ParsedDeck, index: CardIndex, deck: Deck) -> dict[str, _Entry]:
    """Every decklist line matched against Scryfall, duplicates merged, in list
    order. Unmatched names stay in as placeholders: the deck is checked and
    simulated anyway, with a warning, rather than refused."""
    entries: dict[str, _Entry] = {}
    for line in parsed.lines:
        if line.excluded:
            deck.excluded.append(f"{line.qty} {line.name} (line {line.line_no})")
            continue
        lk = index.lookup(line.name)
        if lk.record is None:
            deck.unmatched.append(
                {"line": line.line_no, "name": line.name, "qty": line.qty, "reason": lk.how, "suggestions": lk.suggestions}
            )
            hint = f" Did you mean: {', '.join(lk.suggestions)}?" if lk.suggestions else ""
            deck.warnings.append(Warning_("unmatched", f"line {line.line_no}: '{line.name}' not found in Scryfall ({lk.how}).{hint}"))
            card_name = line.name
        else:
            if lk.how != "exact":
                deck.warnings.append(
                    Warning_("data", f"line {line.line_no}: '{line.name}' matched '{lk.record['name']}' by {lk.how} name")
                )
            card_name = lk.record["name"]
        entry = entries.get(card_name)
        if entry is None:
            entries[card_name] = _Entry(lk.record, line.qty, line.is_commander)
        else:
            entry.qty += line.qty
            entry.commander_hint = entry.commander_hint or line.is_commander
    return entries


def _commanders(entries: dict[str, _Entry], index: CardIndex, commander_names: list[str] | None,
                warnings: list[Warning_]) -> list[str]:
    """The --commander names if given (added to the deck when missing), else the
    cards the list marks as commanders."""
    if not commander_names:
        found = [nm for nm, e in entries.items() if e.commander_hint and e.record is not None]
        if not found:
            warnings.append(Warning_("commander", NO_COMMANDER))
        return found
    found = []
    for cn in commander_names:
        lk = index.lookup(cn)
        if lk.record is None:
            raise ValueError(f"--commander '{cn}' not found in Scryfall data ({lk.how}); suggestions: {lk.suggestions}")
        cname = lk.record["name"]
        found.append(cname)
        if cname not in entries:
            entries[cname] = _Entry(lk.record, 1, True)
            warnings.append(Warning_("commander", f"commander '{cname}' was not in the list; added to the command zone"))
    return found


def _colour_identity(entries: dict[str, _Entry], commander_list: list[str]) -> int:
    """The commanders' colour identity, or with no commander every card's."""
    records = [entries[cn].record for cn in commander_list] if commander_list else [e.record for e in entries.values()]
    identity = 0
    for rec in records:
        if rec is not None:
            identity |= mask_of(rec.get("color_identity", []))
    return identity


def _lay_out(deck: Deck, entries: dict[str, _Entry], commander_list: list[str], overrides: dict[str, str]) -> None:
    """One card model per name; commanders to the command zone, every other copy to the library."""
    cards: list[CardModel] = []
    for nm, entry in entries.items():
        model = unmatched_model(nm) if entry.record is None else build_card_model(entry.record, deck.identity, overrides.get(nm))
        cid = len(cards)
        cards.append(model)
        deck.counts[nm] = entry.qty
        copies_in_library = entry.qty
        if nm in commander_list:
            deck.commanders.append(cid)
            copies_in_library -= 1
        deck.library.extend([cid] * max(0, copies_in_library))
    deck.cards = cards
