"""Turning a Scryfall record into a card model, with its role, tier and notes.

The steps, in order: the faces and base fields, land faces (with a land's
triggers and abilities), castable faces, then for a castable card its mana
ability, effects, combat stats, triggers, activated abilities and static
wins, its role, any role set by config, and last its tier and the behaviour
line the report shows."""

from __future__ import annotations

import re

from goldfish.cards.activated import read_activated
from goldfish.cards.combat import read_combat
from goldfish.cards.cost_reduction import read_cost_reductions
from goldfish.cards.effect_model import KILL_KINDS
from goldfish.cards.effects import classify_spell_text
from goldfish.cards.kill_effects import read_kill_effects
from goldfish.cards.lands import FETCH_RE, parse_land_face
from goldfish.cards.mana_abilities import fallback_profile, parse_mana_lines
from goldfish.cards.model import CardModel, Effect, SpellFace
from goldfish.cards.roles import (
    CARD_DRAW,
    LAND,
    LAND_RAMP,
    MANA_DORK,
    MANA_ROCK,
    MDFC_LAND,
    OTHER,
    OVERRIDABLE_ROLES,
    RAMP,
    REMOVAL,
    RITUAL,
    THREAT,
    TUTOR,
    UNCASTABLE,
)
from goldfish.cards.text import count_word, is_keyword_line, normalise_text, split_type_line
from goldfish.cards.triggers import read_triggers
from goldfish.cards.win_conditions import read_draw_win
from goldfish.mana.colours import letters_of, mask_of
from goldfish.mana.cost import Cost, parse_cost
from goldfish.mana.sources import describe_profile, make_profile

MULTI_FACE_LAYOUTS = ("modal_dfc", "transform", "flip", "adventure", "split", "meld", "prepare")


def build_card_model(rec: dict, identity: int, role_override: str | None = None) -> CardModel:
    layout = rec.get("layout", "normal")
    faces = rec.get("card_faces") or []
    multi = bool(faces) and layout in MULTI_FACE_LAYOUTS
    front = faces[0] if multi else rec
    model = _base_model(rec, front)
    notes: list[str] = []
    _read_land_faces(model, rec, faces, multi, identity, notes)
    if model.is_land or model.is_mdfc_land:
        if model.is_land:
            _read_land_abilities(model, rec, front, notes)
        return _finish_land(model, notes)
    model.spells = _spell_faces(rec, front, faces, multi, notes)
    cost = model.cost
    if cost is None or cost.unknown:
        return _uncastable(model, cost, notes)
    notes.extend(_cost_notes(cost))
    _read_castable(model, rec, front, identity, notes, role_override)
    return model


def _base_model(rec: dict, front: dict) -> CardModel:
    front_type = front.get("type_line", rec.get("type_line", ""))
    type_words, subtypes = split_type_line(front_type)
    model = CardModel(
        name=rec["name"],
        layout=rec.get("layout", "normal"),
        type_line=rec.get("type_line", front_type),
        mana_value=float(rec.get("cmc", 0) or 0),
        colours=mask_of(front.get("colors", rec.get("colors", []))),
        identity=mask_of(rec.get("color_identity", [])),
        legal_commander=rec.get("legal_commander", "unknown"),
        types=type_words,
        subtypes=subtypes,
        keywords=frozenset(k.lower() for k in rec.get("keywords") or []),
        oracle=front.get("oracle_text", rec.get("oracle_text", "")) or "",
        full_text="\n".join(t for t in [rec.get("oracle_text") or ""] + [f.get("oracle_text") or "" for f in rec.get("card_faces") or []] if t),
        game_changer=bool(rec.get("game_changer", False)),
        oracle_id=rec.get("oracle_id", "") or "",
    )
    model.legendary = "legendary" in type_words
    model.creature = "creature" in type_words
    oracle_lower = (rec.get("oracle_text") or front.get("oracle_text") or "").lower()
    if "a deck can have any number of cards named" in oracle_lower:
        model.singleton_exempt = True
    elif m := re.search(r"a deck can have up to (\w+) cards named", oracle_lower):
        model.max_copies = count_word(m[1]) or None
    model.commander_eligible = (model.legendary and model.creature) or "can be your commander" in oracle_lower
    return model


def _read_land_faces(model: CardModel, rec: dict, faces: list, multi: bool, identity: int, notes: list[str]) -> None:
    """Lands, including modal double faced cards with a land face."""
    back_is_land = multi and model.layout == "modal_dfc" and len(faces) > 1 and "Land" in faces[1].get("type_line", "")
    if "land" in model.types:
        model.is_land = True
        model.role = LAND
        land_faces = [faces[0] if multi else rec] + ([faces[1]] if back_is_land else [])
        model.lands = [parse_land_face(f, rec, identity) for f in land_faces]
        if len(model.lands) > 1:
            notes.append("two land faces: the better face is chosen when played")
    elif back_is_land:
        model.is_mdfc_land = True
        model.role = MDFC_LAND
        model.lands = [parse_land_face(faces[1], rec, identity)]
        notes.append("modal double faced: played as a land only when no other land is in hand; front face never cast")


def _read_land_abilities(model: CardModel, rec: dict, front: dict, notes: list[str]) -> None:
    """A land's triggers and activated abilities beyond its mana (Maze's End,
    a land that pings). Its mana, fetching and entering tapped are lands.py's;
    only abilities that matter for winning are noted when not read."""
    lines = normalise_text(front.get("oracle_text", rec.get("oracle_text", "")), front.get("name", rec["name"]), model.legendary)
    model.triggers = tuple(read_triggers(lines, notes)[0])
    fetch_lines = {i for i, ln in enumerate(lines) if FETCH_RE.search(ln)}  # lands.py's, not abilities
    model.activated = tuple(read_activated(lines, fetch_lines, False, notes, quiet=True)[0])


def _finish_land(model: CardModel, notes: list[str]) -> CardModel:
    for lf in model.lands:
        notes.extend(lf.notes)
    model.tier = 2
    model.behaviour = " | ".join([lf.describe() for lf in model.lands] + [t.describe() for t in model.triggers]
                                 + [a.describe() for a in model.activated])
    model.notes = notes
    return model


def _spell_faces(rec: dict, front: dict, faces: list, multi: bool, notes: list[str]) -> list[SpellFace]:
    layout = rec.get("layout", "normal")
    if multi and layout == "split":
        notes.append("split card: either half may be cast; the first castable half is used")
        return [SpellFace(f["name"], parse_cost(f.get("mana_cost")), f.get("type_line", "")) for f in faces]
    if multi and layout == "modal_dfc":
        notes.append("modal double faced: only the front face is cast")
        return [SpellFace(f["name"], parse_cost(f.get("mana_cost")), f.get("type_line", "")) for f in faces[:1]]
    if layout == "adventure":
        notes.append("adventure half not modelled")
    front_type = front.get("type_line", rec.get("type_line", ""))
    return [SpellFace(front.get("name", rec["name"]), parse_cost(front.get("mana_cost", rec.get("mana_cost"))), front_type)]


def _uncastable(model: CardModel, cost: Cost | None, notes: list[str]) -> CardModel:
    model.role = UNCASTABLE
    model.tier = 1
    model.behaviour = "never cast: no castable mana cost"
    model.notes = notes + ([f"unknown cost symbols: {cost.unknown}"] if cost and cost.unknown else [])
    return model


def _cost_notes(cost: Cost) -> list[str]:
    notes = []
    if cost.x:
        notes.append("X is paid as 1")
    if cost.phyrexian:
        notes.append("Phyrexian mana paid with life (life not modelled)")
    if cost.snow:
        notes.append("snow mana paid as generic")
    return notes


def _read_castable(model: CardModel, rec: dict, front: dict, identity: int, notes: list[str], role_override: str | None) -> None:
    """Everything the engine reads from a castable card's text."""
    is_spell = bool(model.types & {"instant", "sorcery"})
    model.permanent = not is_spell
    lines = normalise_text(front.get("oracle_text", rec.get("oracle_text", "")), front.get("name", rec["name"]), model.legendary)
    used: set[int] = set()
    if model.permanent:
        used |= _read_mana(model, rec, lines, identity, notes)
    effects, ritual, eused, removal = classify_spell_text(lines, is_spell, identity, notes)
    kill, kused = read_kill_effects(lines, is_spell, bool(model.cost.x), notes)
    used |= eused | kused
    model.effects = tuple(effects + kill)
    model.ritual = ritual
    if removal and "storm" in model.keywords and any(e.kind in KILL_KINDS for e in kill):
        removal = False  # Grapeshot: its copies go at an opponent, so it is a way to win, not removal held back
    if model.permanent:
        _read_permanent(model, rec, front, lines, used, notes)
    model.finisher = _is_finisher(model)
    x_kill = model.cost is not None and model.cost.x and any(e.count == "x" and e.kind in KILL_KINDS for e in model.effects)
    if x_kill and "X is paid as 1" in notes:
        notes[notes.index("X is paid as 1")] = "X is the most the mana allows, and it is cast only when that X knocks out an opponent"
    model.role = _role(model, effects, ritual, removal)
    behaviour = _behaviour(model, ritual)
    if model.role == REMOVAL:
        behaviour.append("held: removal or interaction has no targets in a goldfish, never cast")
        if model.effects or model.triggers or model.activated:
            notes.append("other effects of this removal card are not used because it is never cast")
            model.effects, model.triggers, model.activated = (), (), ()
    behaviour.extend(e.describe() for e in model.effects)
    if "storm" in model.keywords and not model.permanent and model.role != REMOVAL:
        if model.effects:
            behaviour.append("storm: copied once for each spell cast before it this turn, so it is cast after your other spells")
        else:
            notes.append("storm: none of what it does is read, so the copies do nothing")
    behaviour.extend(b.describe() for b in model.boosts)
    if model.grants_haste:
        behaviour.append("gives your creatures haste")
    behaviour.extend(r.describe() for r in model.cost_reductions)
    behaviour.extend(t.describe() for t in model.triggers)
    behaviour.extend(("loyalty " if a.loyalty is not None else "") + a.describe() for a in model.activated)
    if model.draw_win:
        behaviour.append("wins the game on a draw from an empty library")
    if model.finisher:
        behaviour.append("held until casting it knocks out an opponent who would otherwise survive this turn")
    if role_override:
        behaviour = _apply_override(model, role_override, behaviour, notes)
    _finish_tier(model, lines, used, behaviour, notes)


def _read_permanent(model: CardModel, rec: dict, front: dict, lines: list[str], used: set[int], notes: list[str]) -> None:
    """A permanent's combat stats, triggers, activated abilities, loyalty and
    static wins. Adds the lines read to used."""
    combat = read_combat(rec, front, lines, model.types, model.subtypes)
    model.body, model.boosts = combat.body, tuple(combat.boosts)
    model.grants_haste, model.needs_creature = combat.grants_haste, combat.needs_creature
    used |= combat.used
    notes.extend(combat.notes)
    triggers, tused = read_triggers(lines, notes)
    model.triggers = tuple(triggers)
    used |= tused
    planeswalker = "planeswalker" in model.types
    abilities, aused = read_activated(lines, used, planeswalker, notes)
    model.activated = tuple(abilities)
    used |= aused
    if planeswalker:
        model.loyalty = count_word(str(front.get("loyalty", rec.get("loyalty", "")) or "")) or 0
        if not model.loyalty:
            notes.append(f"starting loyalty '{front.get('loyalty', rec.get('loyalty'))}' not read: counted as 0")
    model.draw_win, wused = read_draw_win(lines)
    used |= wused
    reductions, rused = read_cost_reductions(lines, notes)
    model.cost_reductions = tuple(reductions)
    used |= rused


def _is_finisher(model: CardModel) -> bool:
    """A card a player holds for the turn it wins: a pump for the whole team
    or one attacker until end of turn, or an X spell whose X is damage, life
    loss, poison or milling."""
    if any(e.kind == "pump" for e in model.effects):
        return True
    cost = model.cost
    return bool(cost and cost.x) and any(e.count == "x" and e.kind in KILL_KINDS for e in model.effects)


def _read_mana(model: CardModel, rec: dict, lines: list[str], identity: int, notes: list[str]) -> set[int]:
    options, sacrifice, used, mnotes, unsupported = parse_mana_lines(lines, identity)
    notes.extend(mnotes)
    if options:
        model.mana = make_profile(options, sacrifice=sacrifice)
    elif unsupported:
        model.mana = fallback_profile(rec)
        if model.mana is not None:
            notes.append("mana ability only partly understood: treated as {T}: " + describe_profile(model.mana))
    used = set(used)
    for i, line in enumerate(lines):
        if re.search(r"cardname enters (the battlefield )?tapped", line):
            model.etb_tapped = True
            used.add(i)
    return used


def _role(model: CardModel, effects: list[Effect], ritual: tuple, removal: bool) -> str:
    kinds = {e.kind for e in effects}
    # Draws and Treasure each of your upkeeps count as card draw and ramp (Phyrexian Arena).
    kinds |= {e.kind for t in model.triggers if t.event == "upkeep" and t.whose == "you" for e in t.effects
              if e.kind in ("draw", "treasure") and e.condition is None}
    if model.mana is not None:
        return MANA_DORK if model.creature else MANA_ROCK
    if removal and not (model.types & {"creature", "planeswalker", "battle"}):
        # Interaction wins over incidental draw or search (Arcane Denial counters
        # first; its draw is a side effect). It is held, so nothing else matters.
        return REMOVAL
    if ritual:
        return RITUAL
    if "land_search" in kinds and any(e.kind == "land_search" and e.n for e in effects):
        return LAND_RAMP
    if kinds & {"extra_land_drops", "land_from_hand", "treasure"}:
        return RAMP
    if "tutor" in kinds or "land_search" in kinds:
        return TUTOR
    if "draw" in kinds:
        return CARD_DRAW
    if model.types & {"creature", "planeswalker", "battle"}:
        return THREAT
    return OTHER


def _behaviour(model: CardModel, ritual: tuple) -> list[str]:
    """The opening parts of the behaviour line: mana and ritual."""
    out = []
    if model.mana is not None:
        out.append("taps for " + describe_profile(model.mana) + (" (summoning sick on entry)" if model.creature else ""))
        if model.etb_tapped:
            out.append("enters tapped")
    elif model.role == RITUAL:
        out.append("ritual: adds " + "".join("{" + letters_of(u) + "}" for u in ritual) + ", cast only when it enables another spell")
    return out


def _apply_override(model: CardModel, role_override: str, behaviour: list[str], notes: list[str]) -> list[str]:
    if role_override not in OVERRIDABLE_ROLES:
        raise ValueError(f"role override '{role_override}' for {model.name} is not one of {sorted(OVERRIDABLE_ROLES)}")
    notes.append(f"role set by config: {role_override} (was {model.role})")
    if model.role == REMOVAL and role_override != REMOVAL:
        behaviour = [b for b in behaviour if not b.startswith("held")]
    model.role = role_override
    if role_override == REMOVAL:
        behaviour = ["held: role set to removal by config, never cast"]
        model.effects = ()
    return behaviour


def _finish_tier(model: CardModel, lines: list[str], used: set[int], behaviour: list[str], notes: list[str]) -> None:
    """Tier 2 when any of the card's text was read into behaviour; Tier 1
    (generic N-drop) otherwise. A creature's printed power, toughness and
    keywords are Scryfall fields, so they are used at either tier and shown."""
    ignored = [ln for i, ln in enumerate(lines) if i not in used and not is_keyword_line(ln)]
    body = model.body.describe() if model.body is not None else ""
    if behaviour:
        model.tier = 2
        for ln in ignored:
            notes.append(f"ignored: '{ln[:70]}'")
        model.behaviour = "; ".join(behaviour + ([body] if body and model.role != REMOVAL else []))
    else:
        model.tier = 1
        cost = model.cost
        mv = cost.min_total if cost.x else int(model.mana_value)
        if body:
            model.behaviour = f"generic {mv}-drop ({model.role}): {body}; other card text ignored"
        else:
            model.behaviour = f"generic {mv}-drop ({model.role}): card text ignored"
    model.notes = notes
