"""Mana abilities in oracle text: "{T}: Add ...". Fixed ones become mana
options; those worked out from the board, under a condition or with a
spending restriction become BoardMana (goldfish.cards.board_mana)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace

from goldfish.cards.amounts import count_rule
from goldfish.cards.board_mana import BoardMana, SacOutlet, SpendOnly, read_board_production, read_spend
from goldfish.cards.conditions import read_condition
from goldfish.cards.effect_model import CHOSEN_TYPE, Condition
from goldfish.cards.text import EM_DASH, NUMBERS, singular
from goldfish.mana.colours import COLOUR_BITS, LETTER_BIT, WUBRG, mask_of
from goldfish.mana.sources import ManaOption, ManaProfile, simple_source

MANA_LINE = re.compile(r'^(?P<cost>[^:"]+):\s*add (?P<prod>.+)$')


def parse_production(prod: str, identity: int):
    """Parse what follows "Add". Returns (alternatives, rest_of_text) or (None, reason)."""
    prod = prod.strip()
    main, _, rest = prod.partition(". ")
    main = main.rstrip(".").strip()
    rest = rest.strip()
    groups = re.split(r",\s*or\s+|\s+or\s+|,\s*", main)
    if groups and all(re.fullmatch(r"(\{[wubrgc]\})+", g) for g in groups):
        alts = [tuple(mask_of(s) for s in re.findall(r"\{([wubrgc])\}", g)) for g in groups]
        return alts, rest
    m = re.fullmatch(
        r"(one|two|three|four|five) mana of any (one )?colou?r( in your commander's colou?r identity)?",
        main,
    )
    if m:
        n = NUMBERS[m[1]]
        mask = identity if m[3] else WUBRG
        if mask == 0:
            return [], rest
        if n == 1:
            return [(mask,)], rest
        if m[2]:
            return [tuple([bit] * n) for bit in COLOUR_BITS if mask & bit], rest
        return [tuple([mask] * n)], rest
    m = re.fullmatch(r"(one|two|three|four|five) mana in any combination of colou?rs", main)
    if m:
        return [tuple([WUBRG] * NUMBERS[m[1]])], rest
    m = re.fullmatch(r"(two|three|four|five|six|seven|eight|nine|ten) \{([wubrgc])\}", main)  # Castle Garenbrig: "six {g}"
    if m:
        return [tuple([mask_of(m[2])] * NUMBERS[m[1]])], rest
    return None, main


# An ability word before the cost ("metalcraft", then a dash, then "{T}: Add ..."): it names the ability and does nothing.
ABILITY_WORD = re.compile(rf"^[a-z0-9' \-]+ {EM_DASH} (?=\{{)")
EACH_AMONG = re.compile(r'^(?P<cost>[^:"]+):\s*for each colou?r among permanents you control, add one mana of that colou?r\.?$')
# Nykthos, Three Tree City: "choose a color. Add an amount of mana of that color equal to ..."
CHOOSE_AMOUNT = re.compile(r'^(?P<cost>[^:"]+):\s*choose a colou?r\. add an amount of mana of that colou?r equal to (?P<rule>.+?)\.?$')
OPPONENT_LANDS = re.compile(r"^one mana of any colou?r that a land an opponent controls could produce(?P<rest>\..*)?$")
# Ashnod's Altar: "sacrifice a creature: add {c}{c}", with no {T}
SAC_OUTLET = re.compile(r"^sacrifice an? (?P<what>[a-z]+(?: or [a-z]+)*)$")
# Simian Spirit Guide: "exile cardname from your hand: add {r}"
FROM_HAND = re.compile(r"^exile cardname from your hand$")
# Arbor Elf: "{t}: untap target forest", as good as that land's mana while you control one
UNTAP_LAND = re.compile(r"^\{t\}: untap target (?P<what>land|forest|island|swamp|mountain|plains)\.?$")
BASIC_COLOUR = {"forest": "G", "island": "U", "swamp": "B", "mountain": "R", "plains": "W"}
# Chrome Mox: "{t}: add one mana of any of the exiled card's colors"
IMPRINTED = re.compile(r"^one mana of any of the exiled card's colou?rs\.?$")


@dataclass
class ManaLines:
    """What parse_mana_lines read: fixed options, abilities worked out from
    the board, mana for sacrificing other permanents (Ashnod's Altar),
    whether using the ability sacrifices the card, the lines read, notes,
    and whether some mana ability was not understood."""

    options: list[ManaOption] = field(default_factory=list)
    board: list[BoardMana] = field(default_factory=list)
    sac_outlets: list[SacOutlet] = field(default_factory=list)
    hand_mana: tuple[int, ...] = ()  # exiled from your hand for this mana (Simian Spirit Guide)
    imprint: bool = False  # taps for a colour of the card it exiled (Chrome Mox)
    sacrifice: bool = False
    used: set[int] = field(default_factory=set)
    notes: list[str] = field(default_factory=list)
    unsupported: bool = False


def _cost(cost_text: str) -> tuple[int, tuple[int, ...], bool] | None:
    """(generic input, coloured inputs as masks, sacrifices the card) for a
    mana ability's cost, or None when the cost is not one paid here. A
    hybrid input ({R/W}) is one mask of both colours."""
    if "{t}" not in cost_text:
        return None
    inp, pips, sac = 0, [], False
    for part in (p.strip() for p in cost_text.split(",")):
        if part == "{t}" or re.fullmatch(r"pay \d+ life", part):
            continue
        if re.fullmatch(r"(?:\{(?:\d+|[wubrgc](?:/[wubrg])?)\})+", part):
            for sym in re.findall(r"\{([^}]+)\}", part):
                if sym.isdigit():
                    inp += int(sym)
                else:
                    pips.append(mask_of(sym.split("/")))
        elif part == "sacrifice cardname":
            sac = True
        else:
            return None
    return inp, tuple(pips), sac


INSTEAD_RE = re.compile(r"^if (?P<c>.+?), add (?P<prod>[^.]+?) instead\.?$")


def _limits(rest: str, notes: list[str], line: str, identity: int = WUBRG,
            instead: list | None = None) -> tuple[Condition | None, SpendOnly | None, bool]:
    """The condition and spending restriction after "Add ...". The last value
    is False when a limit is there but cannot be read: the ability is then
    left out rather than used without it. More mana under a condition ("if
    you control an Urza's Mine and an Urza's Power-Plant, add {C}{C}{C}
    instead") goes into `instead` as (condition, alternatives)."""
    cond = spend = None
    for sentence in (x.strip() for x in re.split(r"(?<=\.) ", rest) if x.strip()):
        if instead is not None and (im := INSTEAD_RE.match(sentence)):
            more_cond = read_condition(im["c"])
            more, _ = parse_production(im["prod"], identity)
            if more_cond is None or not more:
                notes.append(f"more mana under a condition not read, the ability makes its usual mana: '{sentence[:70]}'")
            else:
                instead.append((more_cond, more))
            continue
        if sentence.startswith("spend this mana only"):
            spend = read_spend(sentence)
            if spend is None:
                notes.append(f"mana spending restriction not read, ability left out: '{line[:70]}'")
                return None, None, False
        elif m := re.match(r"^activate only if (?P<c>.+?)\.?$", sentence):
            cond = read_condition(m["c"])
            if cond is None:
                notes.append(f"mana ability condition not read, ability left out: '{line[:70]}'")
                return None, None, False
        elif "damage to you" in sentence or "lose" in sentence or re.fullmatch(r"you gain \w+ life\.?", sentence):
            pass  # life is not modelled; covered by the README non-goals
        else:
            notes.append(f"text after mana ability ignored: '{sentence[:70]}'")
    return cond, spend, True


def parse_mana_lines(lines: list[str], identity: int) -> ManaLines:
    """Find {T} mana abilities."""
    out = ManaLines()
    for i, raw in enumerate(lines):
        line = ABILITY_WORD.sub("", raw)
        if um := UNTAP_LAND.match(line):
            out.used.add(i)
            if um["what"] == "land":
                out.board.append(BoardMana(colours="lands"))
            else:
                out.board.append(BoardMana(options=(ManaOption(0, (mask_of(BASIC_COLOUR[um["what"]]),)),),
                                           condition=Condition("control", 1, frozenset({um["what"]}))))
            out.notes.append(f"untapping a land is read as that land's mana, while you control one: '{raw[:70]}'")
            continue
        if (em := EACH_AMONG.match(line)) or (em := CHOOSE_AMOUNT.match(line)):
            cost = _cost(em["cost"])
            out.used.add(i)
            board = BoardMana(colours="each_among") if "rule" not in em.groupdict() else _chosen_amount(em["rule"])
            if cost is None or cost[2] or board is None:
                out.notes.append(f"mana ability not understood, ability ignored: '{raw[:70]}'")
                out.unsupported = True
            else:
                out.board.append(replace(board, input=cost[0], input_pips=cost[1]))
            continue
        m = MANA_LINE.match(line)
        if not m:
            continue
        out.used.add(i)
        if so := SAC_OUTLET.match(m["cost"].strip()):
            alts, rest = parse_production(m["prod"], identity)
            if alts and not rest:
                out.sac_outlets.append(SacOutlet(frozenset(singular(w) for w in so["what"].split(" or ")), tuple(alts)))
                continue
        if FROM_HAND.match(m["cost"].strip()):
            alts, rest = parse_production(m["prod"], identity)
            if alts and len(alts) == 1 and not rest:
                out.hand_mana = alts[0]
                continue
        if "discard your hand" in m["cost"]:  # Lion's Eye Diamond: a combo piece, never worth a hand in a goldfish
            out.notes.append(f"mana for discarding your hand, never used outside a combo: '{raw[:70]}'")
            continue
        if "{t}" in m["cost"] and IMPRINTED.match(m["prod"].strip()):
            cost = _cost(m["cost"])
            if cost is not None and not any(cost):
                out.imprint = True
                continue
        if "{t}" not in m["cost"]:
            out.notes.append(f"mana ability without {{T}} not modelled: '{raw[:70]}'")
            out.unsupported = True
            continue
        cost = _cost(m["cost"])
        if cost is None:
            out.notes.append(f"mana ability cost not supported, ability ignored: '{raw[:70]}'")
            out.unsupported = True
            continue
        inp, in_pips, this_sac = cost
        prod = m["prod"]
        if om := OPPONENT_LANDS.match(prod):
            out.notes.append("opponents' lands are taken to make every colour, so it taps for any colour")
            prod = "one mana of any color" + (om["rest"] or "")
        alts, rest = parse_production(prod, identity)
        board = None
        if alts is None:
            main, _, rest = prod.partition(". ")
            board = read_board_production(main)
            if board is None:
                out.notes.append(f"mana ability output not understood, ability ignored: '{raw[:70]}'")
                out.unsupported = True
                continue
        instead: list = []
        cond, spend, ok = _limits(rest, out.notes, raw, identity, instead)
        if not ok:
            out.unsupported = True
            continue
        for more_cond, more in instead:  # Urza's Tower: the bigger amount is another choice for the same tap
            if cond is None and spend is None and not this_sac:
                out.board.append(BoardMana(options=tuple(ManaOption(inp, a, in_pips) for a in more), input=inp,
                                           input_pips=in_pips, condition=more_cond))
            else:
                out.notes.append(f"more mana under a condition, on an ability with a limit of its own, not modelled: '{raw[:70]}'")
        if board is not None or cond is not None or spend is not None:
            if this_sac:
                out.notes.append(f"a mana ability that sacrifices the card and depends on the board, ignored: '{raw[:70]}'")
                out.unsupported = True
                continue
            if board is None:
                board = BoardMana(options=tuple(ManaOption(inp, a, in_pips) for a in alts))
            out.board.append(replace(board, input=inp, input_pips=in_pips, condition=cond, spend=spend))
            continue
        out.sacrifice = out.sacrifice or this_sac
        out.options.extend(ManaOption(inp, a, in_pips) for a in alts)
    return out


def _chosen_amount(rule_text: str) -> BoardMana | None:
    """"an amount of mana of that color equal to your devotion to that color"
    (Nykthos) or "... the number of creatures you control of the chosen type"
    (Three Tree City): all of one colour, chosen as it is tapped."""
    if re.fullmatch(r"your devotion to that colou?r", rule_text):
        return BoardMana(count="devotion:each", mask=WUBRG, one_colour=True)
    if re.fullmatch(r"the number of creatures you control of the chosen type", rule_text):
        return BoardMana(count="control:" + CHOSEN_TYPE, mask=WUBRG, one_colour=True)
    rule = count_rule(rule_text)
    return BoardMana(count=rule, mask=WUBRG, one_colour=True) if rule else None


def fallback_profile(rec: dict) -> ManaProfile | None:
    # Only real mana symbols: an Un-card can "produce" {T} (Sole Performer).
    produced = [p for p in rec.get("produced_mana") or [] if p.upper() in LETTER_BIT]
    if not produced:
        return None
    return simple_source(mask_of(produced))
