"""Turning a Scryfall record into a card model, with its role, tier and notes.

The steps, in order: the faces and base fields, land faces (with a land's
triggers and abilities), castable faces, then for a castable card its mana
ability, effects, combat stats, triggers, activated abilities and static
wins, its role, any role set by config, and last its tier and the behaviour
line the report shows."""

from __future__ import annotations

import re
from dataclasses import replace

from goldfish.cards.activated import read_activated
from goldfish.cards.alt_costs import describe_alt_costs, read_alt_costs
from goldfish.cards.combat import EQUIP_RE, read_combat
from goldfish.cards.copies import read_clone
from goldfish.cards.cost_reduction import read_cost_reductions, read_self_reduction
from goldfish.cards.counters import read_counter_statics
from goldfish.cards.cycling import describe_cycling, read_cycling
from goldfish.cards.doubling import read_doublers
from goldfish.cards.effect_model import KILL_KINDS, Trigger
from goldfish.cards.effects import EDICT_RE, classify_spell_text
from goldfish.cards.fidelity import unread_notes
from goldfish.cards.graveyard import read_graveyard_play, read_reanimation_aura
from goldfish.cards.keywords import unmodelled_keywords
from goldfish.cards.kill_effects import read_kill_effects
from goldfish.cards.lands import FETCH_RE, parse_land_face
from goldfish.cards.mana_abilities import fallback_profile, parse_mana_lines
from goldfish.cards.mana_statics import read_mana_statics
from goldfish.cards.model import Boost, CardModel, Effect, SpellFace
from goldfish.cards.modes import choose_modes
from goldfish.cards.opponent_only import REMOVAL as SET_ASIDE_REMOVAL
from goldfish.cards.opponent_only import set_aside
from goldfish.cards.play_from import describe_play_from, read_play_from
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
from goldfish.cards.text import EM_DASH, count_word, is_keyword_line, normalise_text, split_type_line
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
    lines = set_aside(lines, [])[0]  # noted on the land face (lands.py)
    statics = read_mana_statics(lines, [])  # noted on the land face (lands.py)
    model.mana_grants, model.mana_bonuses = tuple(statics.grants), tuple(statics.bonuses)
    model.triggers = tuple(read_triggers(lines, notes, statics.used)[0])
    fetch_lines = {i for i, ln in enumerate(lines) if FETCH_RE.search(ln)}  # lands.py's, not abilities
    model.activated = tuple(read_activated(lines, fetch_lines, False, notes, quiet=True)[0])
    model.cycling = read_cycling(lines, notes)[0]
    model.cost_reductions = tuple(read_cost_reductions(lines, [])[0])  # noted on the land face (lands.py)


def _finish_land(model: CardModel, notes: list[str]) -> CardModel:
    for lf in model.lands:
        notes.extend(lf.notes)
    model.tier = 2
    model.behaviour = " | ".join([lf.describe() for lf in model.lands] + [r.describe() for r in model.cost_reductions]
                                 + [t.describe() for t in model.triggers] + [a.describe() for a in model.activated]
                                 + describe_cycling(model.cycling, "land"))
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


MULTIKICKER_RE = re.compile(r"^multikicker \{(\d+)\}$")
# Chrome Mox
IMPRINT_RE = re.compile(rf"^(?:imprint {EM_DASH} )?when cardname enters, you may exile a nonartifact, nonland card from your hand\.?$")
# Mox Diamond
DISCARD_LAND_RE = re.compile(r"^if cardname would enter, you may discard a land card instead\. if you do, put cardname onto the "
                             r"battlefield\. if you don't, put it into its owner's graveyard\.?$")


def _multikicker(model: CardModel, lines: list[str], used: set[int], notes: list[str]) -> None:
    """Multikicker {N} with a generic kicker (Everflowing Chalice): the card
    is cast kicked once, the kicker paid like an X of N, and "for each time
    it was kicked" counts that one kick."""
    for i, ln in enumerate(lines):
        m = MULTIKICKER_RE.match(ln.strip().rstrip("."))
        if not m or model.cost is None or model.cost.x:
            continue
        cost = model.cost
        model.spells[0] = replace(model.spells[0], cost=replace(cost, x=int(m[1]), raw=f"{cost.raw}+{{{m[1]}}}"))
        used.add(i)
        notes.append(f"multikicker {{{m[1]}}}: cast kicked once, for {model.cost.min_total} mana")
        return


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
    lines = _class_level_one(lines, notes)
    lines, aside = set_aside(lines, notes)
    lines, used = choose_modes(lines, is_spell, identity, bool(model.cost.x), notes)
    _multikicker(model, lines, used, notes)
    if model.permanent:
        used |= _read_mana(model, rec, lines, identity, notes)
    effects, ritual, eused, removal = classify_spell_text(lines, is_spell, identity, notes)
    removal = removal or SET_ASIDE_REMOVAL in aside  # Oblivion Ring: its removal was set aside, and it is still held
    _sac_cost(model, lines, used, notes)
    model.self_reduction, sused = read_self_reduction(lines, notes)
    used |= sused
    model.alt_pay, model.affinity, alt_used = read_alt_costs(lines, notes)
    used |= alt_used
    model.cycling, cused = read_cycling(lines, notes)
    used |= cused
    model.grave_cast, model.grave_abilities, gused = read_graveyard_play(lines, notes)
    used |= gused
    reanimate, penalty, rused = read_reanimation_aura(lines) if model.permanent else (None, (0, 0), set())
    kill, kused = read_kill_effects([ln if i not in rused | gused else "" for i, ln in enumerate(lines)], is_spell,
                                    bool(model.cost.x), notes)
    used |= eused | kused | rused
    model.effects = tuple(effects + kill + ([reanimate] if reanimate is not None else []))
    model.ritual = ritual
    edicts = {i for i, ln in enumerate(lines) if EDICT_RE.search(ln)} if is_spell and not kill else set()
    if edicts:
        removal = True
        used |= edicts
    if removal and "storm" in model.keywords and any(e.kind in KILL_KINDS for e in kill):
        removal = False  # Grapeshot: its copies go at an opponent, so it is a way to win, not removal held back
    if model.permanent:
        _read_permanent(model, rec, front, lines, used, notes)
        if reanimate is not None:
            model.needs_creature = False  # it goes on the creature it returns, not one already out
            penalty_boost = Boost(penalty[0], penalty[1], "enchanted")
            if penalty != (0, 0) and penalty_boost not in model.boosts:  # the combat reader may have read it already
                model.boosts = (*model.boosts, penalty_boost)
    model.finisher = _is_finisher(model)
    x_kill = model.cost is not None and model.cost.x and any(e.count == "x" and e.kind in KILL_KINDS for e in model.effects)
    if x_kill and "X is paid as 1" in notes:
        notes[notes.index("X is paid as 1")] = "X is the most the mana allows, and it is cast only when that X knocks out an opponent"
    model.x_sink = bool(model.cost is not None and model.cost.x and not model.finisher and (
        any(e.count == "x" for e in model.effects) or (model.body is not None and model.body.etb_counters_rule == "x")))
    if model.x_sink and "X is paid as 1" in notes:
        notes[notes.index("X is paid as 1")] = "X is all the mana left (at least 1): it is cast after your other spells"
    model.role = _role(model, list(model.effects), ritual, removal)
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
    if any(b.scope == "equipped" and b.toughness < 0 for b in model.boosts) and any(
            t.event == "dies" and t.source == "equipped" for t in model.triggers):
        behaviour.append("put on a creature token its bonus kills, for its trigger, when nothing else can be cast (never a card)")
    if model.grants_haste:
        behaviour.append("gives your creatures haste")
    if model.sac_cost and "unpayable" not in model.sac_cost:
        what = " or ".join(sorted(model.sac_cost))
        article = "an" if what[0] in "aeiou" else "a"
        behaviour.append(f"cast by also sacrificing {article} {what} (a token first, then your least needed)")
    if model.discard_cost:
        behaviour.append(f"cast by also discarding {model.discard_cost} (only with another card in hand; your least needed)")
    behaviour.extend(r.describe() for r in model.cost_reductions)
    if model.self_reduction is not None:
        behaviour.append(model.self_reduction.describe())
    if model.grave_cast is not None:
        behaviour.append(model.grave_cast.describe())
    behaviour.extend(a.describe() for a in model.grave_abilities)
    behaviour.extend(describe_alt_costs(model.alt_pay, model.affinity))
    behaviour.extend(describe_play_from(model.play_from))
    behaviour.extend(d.describe() for d in model.trigger_doublers + model.token_doublers)
    behaviour.extend(d.describe() for d in model.counter_replacements + model.entry_counters + model.riot_grants)
    behaviour.extend(f"enters with {n} {kind} counter{'s' if n > 1 else ''}" if n > 0 else f"enters with a {kind} counter for each kick"
                     for kind, n in model.etb_named)
    if model.clone is not None:
        behaviour.append(model.clone.describe())
    behaviour.extend(describe_cycling(model.cycling, "held" if model.role in (REMOVAL, UNCASTABLE) else ""))
    if model.cycling is not None and not model.cycling[1] and model.role not in (REMOVAL, UNCASTABLE):
        notes.append(f"cycling {model.cycling[0].raw.upper()} not used: the card is cast instead")
    behaviour.extend(t.describe() for t in model.triggers)
    behaviour.extend(("loyalty " if a.loyalty is not None else "") + a.describe() for a in model.activated)
    if model.draw_win:
        behaviour.append("wins the game on a draw from an empty library")
    if model.finisher:
        behaviour.append("held until casting it knocks out an opponent who would otherwise survive this turn")
    if role_override:
        behaviour = _apply_override(model, role_override, behaviour, notes)
    _finish_tier(model, lines, used, behaviour, notes, bool(aside))


CLASS_LEVEL_RE = re.compile(r"^(?:\{[^}]+\})+: level \d+$")


def _class_level_one(lines: list[str], notes: list[str]) -> list[str]:
    """A Class's text from its first "{cost}: level 2" on is what higher
    levels add: only level 1 is read, so the rest is not taken as always on."""
    cut = next((i for i, ln in enumerate(lines) if CLASS_LEVEL_RE.match(ln)), None)
    if cut is None:
        return lines
    notes.append(f"Class levels not modelled: it stays at level 1 ({len(lines) - cut} lines of higher levels not read)")
    return lines[:cut]


CHOOSE_TYPE_RE = re.compile(r"^as cardname enters, choose a creature type\.?$")
IS_CHOSEN_RE = re.compile(r"^cardname is the chosen type in addition to its other types\.?$")
SAC_COST_RE = re.compile(r"^as an additional cost to cast cardname, sacrifice (?:a|an) (?P<what>[a-z ]+?)\.?$")
DISCARD_COST_RE = re.compile(r"^as an additional cost to cast cardname, discard (?P<n>a|two) cards?\.?$")
# Evolve: "whenever a creature you control enters, if it has greater power or
# toughness than this creature, put a +1/+1 counter on this creature."
EVOLVE = Trigger("enters", (Effect("counters_self", 1, counter="+1/+1"),), "evolve", source="any",
                 filter=frozenset({"creature"}), another=True, evolve=True)
SAC_TYPES = {"creature", "artifact", "land", "enchantment", "permanent", "nonland permanent", "planeswalker"}


def chosen_type_lines(lines: list[str]) -> set[int]:
    """"As it enters, choose a creature type" is read when another line uses
    the chosen type: the engine names the deck's most common creature type."""
    if not any("chosen type" in ln for ln in lines if not CHOOSE_TYPE_RE.match(ln)):
        return set()
    return {i for i, ln in enumerate(lines) if CHOOSE_TYPE_RE.match(ln)}


def _sac_cost(model: CardModel, lines: list[str], used: set[int], notes: list[str]) -> None:
    """"As an additional cost to cast this spell, sacrifice a creature": the
    types it may sacrifice; "discard a card": how many. A choice with
    something else ("discard a card or pay 3 life") is not read."""
    for i, line in enumerate(lines):
        if dm := DISCARD_COST_RE.match(line):
            model.discard_cost = 2 if dm["n"] == "two" else 1
            used.add(i)
            continue
        if not (m := SAC_COST_RE.match(line)):
            continue
        used.add(i)
        words = [w.strip() for w in re.split(r",? or |, ", m["what"]) if w.strip()]
        if not words or any(w not in SAC_TYPES for w in words):
            notes.append(f"additional cost not modelled, so it is never cast: '{line[:70]}'")
            model.sac_cost = frozenset({"unpayable"})
            continue
        model.sac_cost = frozenset("permanent" if w == "nonland permanent" else w for w in words)


def _read_permanent(model: CardModel, rec: dict, front: dict, lines: list[str], used: set[int], notes: list[str]) -> None:
    """A permanent's combat stats, triggers, activated abilities, loyalty and
    static wins. Adds the lines read to used."""
    combat = read_combat(rec, front, lines, model.types, model.subtypes)
    model.body, model.boosts = combat.body, tuple(combat.boosts)
    model.grants_haste, model.needs_creature = combat.grants_haste, combat.needs_creature
    used |= combat.used
    notes.extend(combat.notes)
    statics = read_mana_statics(lines, notes)
    model.mana_grants, model.mana_bonuses = tuple(statics.grants), tuple(statics.bonuses)
    model.no_untap, model.enchant_land = statics.no_untap, statics.enchant_land
    used |= statics.used
    triggers, tused = read_triggers(lines, notes, statics.used)
    if "evolve" in model.keywords:
        triggers.append(EVOLVE)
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
    model.play_from, pused = read_play_from(lines)
    used |= pused
    model.trigger_doublers, model.token_doublers, dused = read_doublers(lines, notes)
    used |= dused
    counters = read_counter_statics(lines, notes)
    model.counter_replacements, model.entry_counters, model.riot_grants = counters.replacements, counters.entry, counters.riot
    model.etb_named = counters.etb_named
    used |= counters.used
    model.clone, clused = read_clone(lines, notes)
    used |= clused
    used |= _equip_for_abilities(model, lines)
    chosen = chosen_type_lines(lines)
    used |= chosen
    if chosen:  # "cardname is the chosen type in addition to its other types" (Metallic Mimic, Roaming Throne)
        is_type = {i for i, ln in enumerate(lines) if IS_CHOSEN_RE.match(ln)}
        model.is_chosen_type = bool(is_type)
        used |= is_type


def _equip_for_abilities(model: CardModel, lines: list[str]) -> set[int]:
    """Equipment with no bonus whose abilities are about the equipped
    creature (Helm of the Host's token copies, Wizard's Staff's doubling,
    Blade of the Bloodchief's counters) is still equipped: a bonus of +0/+0
    carries its equip cost."""
    if "equipment" not in model.subtypes or any(b.scope == "equipped" for b in model.boosts):
        return set()
    about = any(t.source == "equipped" for t in model.triggers) or any(d.equipped for d in model.trigger_doublers) or any(
        e.kind == "copy_token" and e.scope == "equipped" for t in model.triggers for e in t.effects)
    if not about:
        return set()
    for i, line in enumerate(lines):
        if m := EQUIP_RE.match(line):
            model.boosts = (*model.boosts, Boost(0, 0, "equipped", equip=parse_cost(m["cost"])))
            return {j for j, ln in enumerate(lines) if EQUIP_RE.match(ln)} | {i}
    return set()


def _is_finisher(model: CardModel) -> bool:
    """A card a player holds for the turn it wins: a pump for the whole team
    or one attacker until end of turn, or an X spell whose X is damage, life
    loss, poison or milling."""
    if any(e.kind == "pump" for e in model.effects):
        return True
    cost = model.cost
    return bool(cost and cost.x) and any(e.count == "x" and e.kind in KILL_KINDS for e in model.effects)


def _read_mana(model: CardModel, rec: dict, lines: list[str], identity: int, notes: list[str]) -> set[int]:
    ml = parse_mana_lines(lines, identity)
    notes.extend(ml.notes)
    used = ml.used
    for b in list(ml.board):
        # "{C} for each charge counter on it": only when something here puts those counters on it
        # (Everflowing Chalice enters with them, one for each time it was kicked).
        counter = b.count[14:] if b.count.startswith("counters_self:") else ""
        if counter and not any(re.search(rf"\bput .*{re.escape(counter)} counters? on cardname|"
                                         rf"^cardname enters with .*\b{re.escape(counter)} counters? on it", ln) for ln in lines):
            ml.board.remove(b)
            ml.unsupported = True
            notes.append(f"its mana counts {counter} counters, and how they get there is not modelled")
    model.board_mana = tuple(ml.board)
    model.sac_outlets = tuple(ml.sac_outlets)
    model.hand_mana = ml.hand_mana
    for i, line in enumerate(lines):
        if ml.imprint and IMPRINT_RE.match(line):
            model.imprint_mana = True
            used.add(i)
        elif DISCARD_LAND_RE.match(line):
            model.discard_land = True
            used.add(i)
    if ml.imprint and not model.imprint_mana:
        notes.append("taps for the colours of a card it exiled, and what it exiles is not read: no mana")
    if ml.options:
        model.mana = make_profile(ml.options, sacrifice=ml.sacrifice)
    elif ml.unsupported and not ml.board:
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
    if model.hand_mana:
        return RITUAL  # Simian Spirit Guide: mana from the hand, never cast
    if model.mana is not None or model.board_mana or model.imprint_mana:
        return MANA_DORK if model.creature else MANA_ROCK
    if model.mana_bonuses or any(g.scope != "treasures" for g in model.mana_grants):
        return RAMP  # Cryptolith Rite, Wild Growth, Mana Reflection (better Treasures alone are not ramp: Goldspan Dragon)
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
    if kinds & {"draw", "dig", "impulse"}:
        return CARD_DRAW
    if model.types & {"creature", "planeswalker", "battle"}:
        return THREAT
    return OTHER


def _behaviour(model: CardModel, ritual: tuple) -> list[str]:
    """The opening parts of the behaviour line: mana and ritual."""
    out = []
    if model.mana is not None:
        out.append("taps for " + describe_profile(model.mana) + (" (summoning sick on entry)" if model.creature else ""))
    out.extend(b.describe() for b in model.board_mana)
    if model.mana is not None or model.board_mana:
        if model.etb_tapped:
            out.append("enters tapped")
        if model.no_untap:
            out.append("does not untap in your untap step")
    if model.enchant_land is not None:
        out.append("enchants a " + (" or ".join(sorted(t.title() for t in model.enchant_land)) or "land")
                   + " you control (an untapped one first)")
    out.extend(g.describe() for g in model.mana_grants)
    out.extend(b.describe() for b in model.mana_bonuses)
    out.extend(s.describe() for s in model.sac_outlets)
    if model.hand_mana:
        out.append("exiled from your hand for " + "".join("{" + letters_of(u) + "}" for u in model.hand_mana)
                   + " when a cost needs it, after your other mana; never cast")
    if model.imprint_mana:
        out.append("as it enters, exiles a nonartifact, nonland card from your hand (the least needed) and taps for one of "
                   "its colours; cast only with such a card in hand")
    if model.discard_land:
        out.append("discards a land card from your hand to enter (the least needed); cast only with a land in hand")
    if model.mana is None and not model.board_mana and not model.hand_mana and model.role == RITUAL:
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


def _finish_tier(model: CardModel, lines: list[str], used: set[int], behaviour: list[str], notes: list[str],
                 aside: bool = False) -> None:
    """Tier 2 when any of the card's text was read into behaviour, or all of
    it was set aside as only acting on opponents (goldfish.cards.opponent_only);
    Tier 1 (generic N-drop) otherwise. Text that gains you something from what
    opponents do (Rhystic Study) keeps a card at Tier 1: that value is real
    and the goldfish cannot see it. A creature's printed power, toughness and
    keywords are Scryfall fields, so they are used at either tier and shown."""
    ignored = [ln for i, ln in enumerate(lines) if i not in used and not is_keyword_line(ln)]
    notes.extend(f"keyword not modelled: {k}" for k in unmodelled_keywords([ln for i, ln in enumerate(lines) if i not in used]))
    body = model.body.describe() if model.body is not None and not model.hand_mana else ""  # a Spirit Guide is never cast
    if not behaviour and aside and not ignored and not unread_notes(notes):
        behaviour = [body or "nothing it does matters in a goldfish"]
        body = ""
    if behaviour:
        model.tier = 2
        for ln in ignored:
            if model.role == REMOVAL:
                notes.append(f"not read, as this removal card is never cast: '{ln[:70]}'")
            else:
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
