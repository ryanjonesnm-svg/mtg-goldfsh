"""Graveyard text: returning cards from your graveyard to your hand, the
battlefield or the top of your library (Eternal Witness, Sun Titan,
Reanimate, Splendid Reclamation), reanimation Auras (Animate Dead, Dance
of the Dead, Necromancy: the creature returns with the Aura on it), milling
yourself, and playing cards from the graveyard: casting them (flashback,
jump-start, retrace, escape) and abilities used from there (unearth,
embalm, eternalize, encore).

Opponents' graveyards hold nothing a goldfish can use (they never cast
anything, and cards milled from their libraries are counted, not kept), so
"from a graveyard" is read as from yours. What a returned card may be is
kept as phrases, any of which it must fit ("creature", "dragon creature",
"permanent", "non-dragon creature"); a restriction other than "with mana
value N or less" is noted and not checked."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

from goldfish.cards.effect_model import Effect
from goldfish.cards.text import EM_DASH, count_word, singular
from goldfish.mana.cost import Cost, parse_cost

COUNT = r"(?P<n>target|another target|up to (?:one|two|three|four|five) (?:other )?target|a|an|all|any number of target|" \
        r"(?:one|two|three) target)"
WHAT = r"(?:(?P<what>[a-z ,/\-]+?) )?cards?(?P<with> with [a-z0-9 ]+?)?"
REGROW_RES = (
    re.compile(rf"return {COUNT} {WHAT} from your graveyard to (?P<dest>your hand|the battlefield(?: tapped)?|the top of your library)"),
    re.compile(rf"put {COUNT} {WHAT} from (?:a|your|all) graveyards? (?P<dest>onto the battlefield(?: tapped)?|into your hand)"
               r"(?: under your control)?"),
)
GRAVE_AURA_RE = re.compile(r"^enchant creature card in a graveyard$")
AURA_RETURN_RE = re.compile(r"^when cardname enters, .*(?:return enchanted creature card to the battlefield|put (?:enchanted|target) "
                            r"creature card (?:from a graveyard )?onto the battlefield(?P<tapped> tapped)?) under your control and "
                            r"attach cardname to it")
MILL_SELF_RE = re.compile(r"(?:\byou |^|(?<=, )|(?<=then )|(?<=and ))mill (?P<n>a|an|one|two|three|four|five|six|seven|eight|"
                          r"nine|ten|x) cards?")


def _phrases(what: str) -> frozenset[str]:
    """"dragon creature card or ugin planeswalker" -> {"dragon creature",
    "ugin planeswalker"}; "instant or sorcery" -> {"instant", "sorcery"}."""
    parts = [p.strip().removesuffix(" card").removesuffix(" cards").strip() for p in re.split(r",? and/or |,? or |, | and ", what)]
    return frozenset(" ".join(singular(w) for w in p.split()) for p in parts if p and p != "card")


def regrow_effect(m: re.Match, notes: list[str]) -> Effect | None:
    """A return from the graveyard, or None when it names what is not read."""
    n_text = m["n"]
    if n_text in ("all", "any number of target"):
        n = -1
    elif n_text in ("target", "another target", "a", "an"):
        n = 1
    else:
        n = count_word(re.search(r"one|two|three|four|five", n_text)[0]) or 1
    what = m["what"] or ""
    if what.startswith(("other ", "another ")):
        what = what.split(" ", 1)[1] if " " in what else ""
    phrases = _phrases(what)
    mv = -1
    if m["with"]:
        if wm := re.fullmatch(r" with mana value (\d+) or less", m["with"]):
            mv = int(wm[1])
        else:
            notes.append(f"restriction on the card returned not checked: '{m['with'].strip()[:40]}'")
    dest_text = m["dest"]
    dest = "hand" if "hand" in dest_text else "top" if "top" in dest_text else "battlefield"
    another = "another" in n_text or "other" in n_text.split()
    types = frozenset(p for p in phrases if p not in ("card", "other", ""))
    return Effect("regrow", n, types=types, mana_value=mv, dest=dest,
                  tapped=dest_text.endswith("tapped"), scope="another" if another else "")


def read_reanimation_aura(lines: list[str]) -> tuple[Effect | None, tuple[int, int], set[int]]:
    """Animate Dead and the like: as it enters, a creature card comes back
    from a graveyard with it attached. (the effect, the penalty it gives
    that creature ("gets -1/-0": (-1, 0)), lines used)."""
    for i, line in enumerate(lines):
        if m := AURA_RETURN_RE.match(line):
            used = {i} | {j for j, ln in enumerate(lines) if GRAVE_AURA_RE.match(ln)}
            penalty = (0, 0)
            for j, ln in enumerate(lines):
                if pm := re.match(r"^enchanted creature gets -(\d+)/-(\d+)\.?$", ln):  # Animate Dead's -1/-0
                    used.add(j)
                    penalty = (-int(pm[1]), -int(pm[2]))
            return Effect("regrow", 1, types=frozenset({"creature"}), dest="battlefield", tapped=bool(m["tapped"]),
                          scope="attach"), penalty, used
    return None, (0, 0), set()


def mill_self_effect(m: re.Match, x_ok: bool) -> Effect | None:
    if m["n"] == "x":
        return Effect("mill_self", 1, count="x") if x_ok else None
    n = count_word(m["n"])
    return Effect("mill_self", n) if n else None


@dataclass(frozen=True)
class GraveCast:
    """Casting this card from your graveyard: flashback, jump-start (also
    discard a card), retrace (also discard a land card) or escape (also
    exile other cards from your graveyard). cost: the mana, None for its
    mana cost; life: life paid too; counters: +1/+1 counters it escapes
    with; sac_unless_escaped: "when it enters, sacrifice it unless it
    escaped" (Uro), so cast from the hand it does its entering and goes.
    After a flashback, jump-start or escape spell resolves it is exiled; a
    retrace spell goes back to the graveyard."""

    kind: str
    cost: Cost | None = None
    life: int = 0
    discard: str = ""  # "card" or "land"
    exile_others: int = 0
    counters: int = 0
    sac_unless_escaped: bool = False

    def describe(self) -> str:
        cost = "its mana cost" if self.cost is None else self.cost.raw.upper()
        extra = (f", pay {self.life} life" if self.life else "") + (f", discard a {self.discard} card" if self.discard == "land" else
                                                                    ", discard a card" if self.discard else "") + (
            f", exile {self.exile_others} other cards from your graveyard" if self.exile_others else "")
        more = f" (and enters with {self.counters} +1/+1 counters)" if self.counters else ""
        stays = "; cast otherwise, it is sacrificed as it enters" if self.sac_unless_escaped else ""
        return f"{self.kind}: cast from your graveyard for {cost}{extra}{more}{stays}"


@dataclass(frozen=True)
class GraveAbility:
    """An ability used from your graveyard, as a sorcery: unearth (it returns
    with haste and is exiled at the next end step), embalm (a token copy),
    eternalize (a token copy that is a 4/4) or encore (a token copy with
    haste for each opponent, sacrificed at the next end step). Using it
    exiles the card."""

    kind: str
    cost: Cost

    def describe(self) -> str:
        what = {"unearth": "returns it with haste until the end step", "embalm": "makes a token copy of it",
                "eternalize": "makes a 4/4 token copy of it", "encore": "makes a token copy with haste for each opponent, "
                "sacrificed at the end step"}[self.kind]
        return f"{self.kind} {self.cost.raw.upper()}: from your graveyard, {what}"


MANA = r"(?P<cost>(?:\{[^}]+\})+)"
FLASHBACK_RE = re.compile(rf"^flashback(?: {MANA}|{EM_DASH}(?P<long>.+?))\.?$")
ESCAPE_RE = re.compile(rf"^escape{EM_DASH}{MANA}, exile (?P<n>\w+) other cards from your graveyard\.?$")
ESCAPES_WITH_RE = re.compile(r"^cardname escapes with (?P<n>\w+) \+1/\+1 counters? on it\.?$")
GRAVE_ABILITY_RE = re.compile(rf"^(?P<kind>unearth|embalm|eternalize|encore) {MANA}\.?$")
SAC_UNLESS_ESCAPED_RE = re.compile(r"^when cardname enters, sacrifice it unless it escaped\.?$")


def _flashback(m: re.Match, notes: list[str]) -> GraveCast | None:
    if m["cost"]:
        return GraveCast("flashback", parse_cost(m["cost"]))
    mana, life = "", 0
    for piece in (p.strip() for p in m["long"].split(",")):
        if re.fullmatch(r"(?:\{[^}]+\})+", piece):
            mana += piece
        elif lm := re.fullmatch(r"pay (\w+) life", piece):
            life += count_word(lm[1]) or 0
        else:
            notes.append(f"flashback cost not modelled: '{m['long'][:50]}'")
            return None
    return GraveCast("flashback", parse_cost(mana) if mana else None, life=life)


def read_graveyard_play(lines: list[str], notes: list[str]) -> tuple[GraveCast | None, tuple[GraveAbility, ...], set[int]]:
    """(how it is cast from the graveyard, abilities used from there, lines used)."""
    cast: GraveCast | None = None
    abilities: list[GraveAbility] = []
    used: set[int] = set()
    counters = 0
    sac = False
    for i, line in enumerate(lines):
        if SAC_UNLESS_ESCAPED_RE.match(line):
            sac = True
            used.add(i)
        elif m := FLASHBACK_RE.match(line):
            cast = _flashback(m, notes) or cast
            used.add(i)
        elif line in ("jump-start", "retrace"):
            cast = GraveCast(line, discard="card" if line == "jump-start" else "land")
            used.add(i)
        elif (m := ESCAPE_RE.match(line)) and count_word(m["n"]):
            cast = GraveCast("escape", parse_cost(m["cost"]), exile_others=count_word(m["n"]))
            used.add(i)
        elif (m := ESCAPES_WITH_RE.match(line)) and count_word(m["n"]):
            counters = count_word(m["n"])
            used.add(i)
        elif m := GRAVE_ABILITY_RE.match(line):
            abilities.append(GraveAbility(m["kind"], parse_cost(m["cost"])))
            used.add(i)
    if cast is not None and (counters or sac):
        cast = replace(cast, counters=counters, sac_unless_escaped=sac)
    if any(c.unknown for c in [a.cost for a in abilities] + ([cast.cost] if cast is not None and cast.cost else [])):
        notes.append("a graveyard cost the engine cannot read: not used")
        return None, (), used
    return cast, tuple(abilities), used
