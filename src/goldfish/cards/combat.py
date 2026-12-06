"""What a card brings to combat (Tier 2): a creature's power, toughness and
keywords, +1/+1 counters it enters with, anthems, equipment and auras that
add power or grant infect, double strike, lifelink, toxic or poisonous, and
granting haste."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from goldfish.cards.model import Body, Boost
from goldfish.cards.text import count_word, singular
from goldfish.mana.cost import parse_cost

PT_RE = r"\+(?P<p>\d+)/\+(?P<t>\d+)"
KEYWORDS_RE = r"(?P<kw>[a-z0-9 ,]+)"
ANTHEM_RE = re.compile(rf"^(?P<other>other )?(?P<who>[a-z ]+?) you control get {PT_RE}(?: and have {KEYWORDS_RE})?")
ANTHEM_KW_RE = re.compile(rf"^(?:(?P<other>other )?(?P<who>[a-z ]+?) you control|all (?P<all>[a-z]+) creatures) have {KEYWORDS_RE}")
ATTACHED_RE = re.compile(rf"^(?P<what>equipped|enchanted) creature gets {PT_RE}(?: and has {KEYWORDS_RE})?")
ATTACHED_KW_RE = re.compile(rf"^(?P<what>equipped|enchanted) creature has {KEYWORDS_RE}")
NOT_SUBTYPES = {"white", "blue", "black", "red", "green", "colorless", "multicolored", "monocolored", "legendary", "artifact",
                "nontoken", "token", "attacking", "blocking", "tapped", "untapped", "historic", "snow"}
GRANTED = {"infect": "infect", "double strike": "double strike", "lifelink": "lifelink", "haste": "haste"}
EQUIP_RE = re.compile(r"^equip(?: [a-z ]+)? (?P<cost>(?:\{[^}]+\})+)")
ETB_COUNTERS_RE = re.compile(r"cardname enters (?:the battlefield )?with (?P<n>\w+) \+1/\+1 counters? on it")
GRANT_HASTE_RE = re.compile(r"^(?:other )?creatures you control (?:have|gain) haste\b")
TOXIC_RE = re.compile(r"\btoxic (\d+)")
POISONOUS_RE = re.compile(r"\bpoisonous (\d+)")
STAR_RULES = (
    (re.compile(r"number of lands you control"), "lands"),
    (re.compile(r"number of creatures you control"), "creatures"),
    (re.compile(r"number of artifacts you control"), "artifacts"),
    (re.compile(r"number of cards in your hand"), "hand"),
    (re.compile(r"number of creature cards in your graveyard"), "graveyard_creatures"),
    (re.compile(r"number of cards in your graveyard"), "graveyard"),
)


@dataclass
class CombatReading:
    body: Body | None = None
    boosts: list[Boost] = field(default_factory=list)
    grants_haste: bool = False
    needs_creature: bool = False
    used: set[int] = field(default_factory=set)
    notes: list[str] = field(default_factory=list)


def _stat(value) -> int | None:
    """A printed power or toughness: a number, or None for * and the like."""
    if value is None:
        return None
    text = str(value).strip()
    return int(text) if text.lstrip("-").isdigit() else None


def read_combat(rec: dict, front: dict, lines: list[str], type_words: frozenset[str], subtypes: frozenset[str]) -> CombatReading:
    """lines are the front face's normalised oracle lines."""
    out = CombatReading()
    if "creature" in type_words:
        out.body = _body(rec, front, lines, out)
    _boosts(lines, subtypes, out)
    for i, line in enumerate(lines):
        if GRANT_HASTE_RE.search(line):
            out.grants_haste = True
            out.used.add(i)
    if "aura" in subtypes and any(line.startswith("enchant creature") for line in lines):
        out.needs_creature = True
        out.used |= {i for i, line in enumerate(lines) if line.startswith("enchant creature")}
    return out


def _body(rec: dict, front: dict, lines: list[str], out: CombatReading) -> Body:
    power = _stat(front.get("power", rec.get("power")))
    toughness = _stat(front.get("toughness", rec.get("toughness")))
    rule = ""
    if power is None:
        text = " ".join(lines)
        rule = next((name for rx, name in STAR_RULES if rx.search(text)), "")
        if rule:
            out.used |= {i for i, line in enumerate(lines) if any(rx.search(line) for rx, _ in STAR_RULES)}
        else:
            out.notes.append(f"power {front.get('power', rec.get('power'))}: not read, counted as 0")
    keywords = {k.lower() for k in rec.get("keywords") or []}
    toxic = 0
    if "toxic" in keywords:
        m = next((TOXIC_RE.search(line) for line in lines if TOXIC_RE.search(line)), None)
        toxic = int(m[1]) if m else 1
    poisonous = 0
    if "poisonous" in keywords:
        m = next((POISONOUS_RE.search(line) for line in lines if POISONOUS_RE.search(line)), None)
        poisonous = int(m[1]) if m else 1
    counters = 0
    for i, line in enumerate(lines):
        if m := ETB_COUNTERS_RE.search(line):
            n = count_word(m["n"])
            if n is None:
                out.notes.append("enters with X +1/+1 counters: counted as 1, as X is paid as 1")
                n = 1
            counters += n
            out.used.add(i)
    return Body(power=power, toughness=toughness, power_rule=rule, haste="haste" in keywords,
                double_strike="double strike" in keywords, infect="infect" in keywords, toxic=toxic,
                lifelink="lifelink" in keywords, defender="defender" in keywords, etb_counters=counters, poisonous=poisonous)


def _granted(text: str | None) -> dict:
    """The combat keywords a "has ..." or "have ..." list grants, as Boost fields."""
    if not text:
        return {}
    keywords = frozenset(k for word, k in GRANTED.items() if re.search(rf"\b{word}\b", text))
    toxic = TOXIC_RE.search(text)
    poisonous = POISONOUS_RE.search(text)
    return {"keywords": keywords, "toxic": int(toxic[1]) if toxic else 0, "poisonous": int(poisonous[1]) if poisonous else 0}


def _boosts(lines: list[str], subtypes: frozenset[str], out: CombatReading) -> None:
    equip = None
    for line in lines:
        if m := EQUIP_RE.match(line):
            equip = parse_cost(m["cost"])
            break
    for i, line in enumerate(lines):
        if (m := ATTACHED_RE.match(line)) or (m := ATTACHED_KW_RE.match(line)):
            groups = m.groupdict()
            p, t = int(groups.get("p") or 0), int(groups.get("t") or 0)
            grants = _granted(groups.get("kw"))
            if not (p or t or any(grants.values())):
                continue
            if m["what"] == "equipped":
                if equip is None:
                    out.notes.append("equipment with no equip cost read: its bonus is not used")
                    continue
                out.boosts.append(Boost(p, t, "equipped", equip=equip, **grants))
                out.used |= {i} | {j for j, ln in enumerate(lines) if EQUIP_RE.match(ln)}
            else:
                out.boosts.append(Boost(p, t, "enchanted", **grants))
                out.used.add(i)
        elif (m := ANTHEM_RE.match(line)) or (m := ANTHEM_KW_RE.match(line)):
            boost = _anthem(m)
            if boost is None:
                out.notes.append(f"bonus for some creatures not read: '{line[:60]}'")
            elif boost.power or boost.toughness or boost.keywords or boost.toxic or boost.poisonous:
                out.boosts.append(boost)
                out.used.add(i)


def _anthem(m) -> Boost | None:
    groups = m.groupdict()
    p, t = int(groups.get("p") or 0), int(groups.get("t") or 0)
    grants = _granted(groups.get("kw"))
    if groups.get("all"):  # "all sliver creatures have poisonous 1"
        return Boost(p, t, "all", subtypes=frozenset({singular(groups["all"])}), **grants)
    who = groups["who"].strip()
    other = bool(groups.get("other"))
    if who == "creatures":
        return Boost(p, t, "others" if other else "all", **grants)
    if who in ("creature tokens", "tokens"):
        return Boost(p, t, "tokens", **grants)
    words = [w for w in re.split(r", | and | or ", who.removesuffix(" creatures")) if w]
    if not words or any(" " in w for w in words) or set(words) & NOT_SUBTYPES:
        return None  # "other black creatures": a colour, not a creature type
    return Boost(p, t, "others" if other else "all", subtypes=frozenset(singular(w) for w in words), **grants)
