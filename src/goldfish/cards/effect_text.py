"""The effect vocabulary: one piece of card text (what a spell does, or what a
trigger or ability does after its opening words or cost) as Effect data.

Covers the ways a game is won: damage and life loss, life gain, poison
counters and proliferate, milling, "loses the game" and "you win the game",
creature tokens, +1/+1 and other counters, and team pumps until end of turn.
Draws and Treasure are read here too for triggers and abilities; when a spell
resolves, goldfish.cards.effects reads those (with searches and rituals).

Each sentence is read on its own, with its condition ("if you have 40 or more
life, ..."). A sentence with a condition the engine cannot check gives no
effects, so nothing happens without its condition. An amount followed by
"for each <something>" becomes that count, or is not modelled (and noted)
when the engine cannot count it: never the printed number alone."""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace

from goldfish.cards.amounts import FOR_EACH_RE, amount_of, per_each
from goldfish.cards.conditions import split_condition
from goldfish.cards.effect_model import Effect
from goldfish.cards.text import singular

# Who an effect aims at.
EACH = r"each opponent|each player"
ONE = (r"target player|target opponent|that player|defending player|the defending player|any target|"
       r"target creature or player|target player or planeswalker|target opponent or planeswalker|"
       r"target player or battle|target opponent or battle|that creature's controller|"
       r"each of up to \w+ targets|up to one target player|up to one target opponent")
WHO = rf"(?P<who>{EACH}|{ONE})"
AMOUNT = r"(?P<n>that much|that many|another|\w+)"
RULE = r"(?P<rule>[^.,;]+?)"
THAT_WORDS = ("that player", "defending player", "the defending player", "that creature's controller")

COMBAT_WORDS = {"infect": "infect", "double strike": "double strike", "lifelink": "lifelink", "haste": "haste"}
COLOUR_WORDS = {"white", "blue", "black", "red", "green", "colorless", "and", "artifact", "enchantment", "legendary", "snow"}

DAMAGE_RES = (
    re.compile(rf"deals? {AMOUNT} damage to {WHO}"),
    re.compile(rf"deals? damage equal to {RULE} to {WHO}"),
    re.compile(rf"{WHO} loses? {AMOUNT} life"),
    re.compile(rf"{WHO} loses? life equal to {RULE}(?:[.,;]|$| and )"),
)
GAIN_RES = (re.compile(rf"you gain {AMOUNT} life"), re.compile(rf"you gain life equal to {RULE}(?:[.,;]|$| and )"))
LOSE_SELF_RE = re.compile(rf"\byou lose {AMOUNT} life")
POISON_RE = re.compile(rf"{WHO} gets? {AMOUNT} poison counters?")
PROLIFERATE_RE = re.compile(r"\bproliferate(?P<twice> twice)?")
MILL_RES = (
    re.compile(rf"{WHO} mills? {AMOUNT} cards?"),
    re.compile(rf"{WHO} mills? (?P<rule>half (?:their|his or her|that player's) library)"),
    re.compile(rf"{WHO} mills? cards equal to {RULE}(?:[.,;]|$)"),
)
LOSE_GAME_RE = re.compile(rf"{WHO} loses the game")
WIN_RE = re.compile(r"\byou win the game")
DRAW_WHO = r"(?:(?P<who>each player|each opponent|target opponent|target player|you) )?"
DRAW_RES = (
    re.compile(rf"\b{DRAW_WHO}draws? {AMOUNT} (?:additional )?cards?"),
    re.compile(rf"\b{DRAW_WHO}draws? cards equal to {RULE}(?:[.,;]|$)"),
)
TREASURE_RE = re.compile(rf"create {AMOUNT} treasure tokens?")
TOKEN_RES = (
    re.compile(rf"create {AMOUNT} (?P<p>\d+)/(?P<t>\d+) (?P<desc>[a-z ,\-']*?)creature tokens?(?P<rest>[^.]*)"),
    re.compile(r"create a number of (?P<p>\d+)/(?P<t>\d+) (?P<desc>[a-z ,\-']*?)creature tokens? equal to (?P<rule>[^.,]+)"
               r"(?P<rest>[^.]*)"),
)
PLUS_COUNTER_RE = re.compile(
    rf"put {AMOUNT} \+1/\+1 counters? on (?P<on>cardname|it|each creature you control|each other creature you control|"
    r"target creature you control|target creature|another target creature you control|each of up to \w+ target creatures)")
NAMED_COUNTER_RE = re.compile(rf"put {AMOUNT} (?P<counter>[a-z]+) counters? on (?:cardname|it)\b")
PUMP_WHO = (r"(?P<who>creatures you control|other creatures you control|each creature you control|attacking creatures you control|"
            r"cardname|it|target creature you control|target creature|another target creature you control|"
            r"(?:other )?[a-z]+ creatures you control|(?:other )?[a-z]+s you control)")
PUMP_RE = re.compile(rf"{PUMP_WHO}(?P<pre> gains? [a-z0-9 ,]+? and)? gets? \+(?P<p>\d+|x)/\+(?P<t>\d+|x)(?P<rest>[^.]*?) until end of turn")
GAIN_KW_RE = re.compile(rf"{PUMP_WHO} gains? (?P<kw>[a-z0-9 ,]+?) until end of turn")
NOT_MODELLED = (
    (re.compile(r"extra turn"), "extra turns"),
    (re.compile(r"additional combat phase"), "extra combat phases"),
    (re.compile(r"token that's a copy|tokens that are copies"), "copies"),
)


@dataclass
class EffectReading:
    effects: list[Effect] = field(default_factory=list)
    unread: list[str] = field(default_factory=list)  # sentences with nothing read
    notes: list[str] = field(default_factory=list)


QUOTE = "«{}»"  # stands in for quoted text: an ability a token is given
QUOTE_RE = re.compile("«(\\d+)»")
GIVEN_RE = re.compile("^(?:it has|they have|that token has|those tokens have|each of them has) «(\\d+)»")
# A list of things one player does: "target opponent loses 2 life, gets a poison counter, then mills six cards".
SUBJECT_RE = re.compile(rf"^(?P<who>{EACH}|{ONE}) ")
NEXT_VERB_RE = re.compile(r"(?P<sep>, and |, then |, | and | then )(?P<verb>loses|gets|mills|draws|discards) ")


def sentences(text: str) -> tuple[list[str], list[str]]:
    """The sentences of a piece of card text, and the quoted texts (abilities
    a token is given), each replaced in the sentences by a numbered mark."""
    quotes: list[str] = []

    def mark(m) -> str:
        quotes.append(m[1])
        return QUOTE.format(len(quotes) - 1)

    text = re.sub(r'"([^"]*)"', mark, text)
    return [s.strip() for s in re.split(r"(?<=\.)\s+", text) if s.strip()], quotes


def _share_subject(s: str) -> str:
    """Repeat the subject of a list of things one player does, so each part
    reads on its own."""
    m = SUBJECT_RE.match(s)
    if not m:
        return s
    who = m["who"]
    return NEXT_VERB_RE.sub(lambda v: f"{v['sep']}{who} {v['verb']} ", s)


def read_effects(text: str, resolving: bool, x_ok: bool, line: str = "") -> EffectReading:
    """resolving: the text is what a spell or an entering permanent does, so
    draws and Treasure are left to goldfish.cards.effects. x_ok: an X in the
    text is the X paid. line: the whole card line, for what X is."""
    out = EffectReading()
    line = line or text
    if re.search(r"you've cast another spell named cardname this game, you win the game", text):
        out.effects.append(Effect("approach"))
        return out
    skip_next = False
    parts, quotes = sentences(text)
    for s in parts:
        s = _share_subject(re.sub(r"^(?:then |and |otherwise, )", "", s.rstrip(".")))
        if (g := GIVEN_RE.match(s)) and out.effects and out.effects[-1].kind == "tokens":
            out.effects[-1] = _token_ability(out.effects[-1], quotes[int(g[1])])
            continue
        if skip_next and s.startswith("if you do"):
            out.notes.append(f"effect after an optional cost not modelled: '{s[:60]}'")
            continue
        skip_next = False
        if re.match(r"^you may (?:pay|sacrifice|discard|exile|remove|tap|return)", s):
            skip_next = True
            continue
        s = re.sub(r"^you may ", "", s)
        if s.startswith("until end of turn, "):
            s = s[len("until end of turn, "):] + " until end of turn"
        body, cond, had = split_condition(s, line)
        if had and cond is None:
            out.unread.append(s)
            continue
        if re.search(r"\bunless\b", body):  # "loses 3 life unless that player sacrifices a permanent"
            out.notes.append(f"a player may avoid it ('unless ...'): not modelled: '{s[:60]}'")
            continue
        found = _sentence_effects(body, resolving, x_ok, line, out.notes, quotes)
        if not found:
            out.unread.append(s)
        out.effects.extend(replace(e, condition=cond) if cond is not None else e for e in found)
    return out


def _sentence_effects(s: str, resolving: bool, x_ok: bool, line: str, notes: list[str], quotes: list[str]) -> list[Effect]:
    found: list[tuple[int, Effect]] = []  # (position, effect), to keep the card's order
    taken: list[tuple[int, int]] = []

    def free(m) -> bool:
        return not any(m.start() < b and a < m.end() for a, b in taken)

    def add(m, effect: Effect | None) -> None:
        end = m.end()
        if effect is not None and (fe := FOR_EACH_RE.match(s, end)):  # "draw a card for each ..."
            effect = _for_each(effect, fe["what"], notes)
            end = fe.end()
        if effect is not None:
            found.append((m.start(), effect))
        taken.append((m.start(), end))

    for rx in DAMAGE_RES:
        for m in rx.finditer(s):
            if free(m):
                add(m, _aimed("damage", m, s, x_ok))
    for rx in GAIN_RES:
        for m in rx.finditer(s):
            if free(m) and (a := amount_of(m, s, x_ok)):
                add(m, Effect("gain_life", a[0], count=a[1]))
    for m in LOSE_SELF_RE.finditer(s):
        if free(m) and (a := amount_of(m, s, x_ok)):
            add(m, Effect("lose_life", a[0], count=a[1]))
    for m in POISON_RE.finditer(s):
        if free(m):
            add(m, _aimed("poison", m, s, x_ok))
    if not s.startswith("whenever you proliferate"):
        for m in PROLIFERATE_RE.finditer(s):
            add(m, Effect("proliferate", 2 if m["twice"] else 1))
    for rx in MILL_RES:
        for m in rx.finditer(s):
            if free(m):
                add(m, _aimed("mill", m, s, x_ok))
    for m in LOSE_GAME_RE.finditer(s):
        who = m["who"]
        add(m, Effect("lose_game", scope="each" if who.startswith("each") else "", that=who in THAT_WORDS))
    for m in WIN_RE.finditer(s):
        add(m, Effect("win_game"))
    _draws(s, resolving, x_ok, add, free)
    if not resolving:
        for m in TREASURE_RE.finditer(s):
            if free(m) and (a := amount_of(m, s, x_ok)):
                add(m, Effect("treasure", a[0], count=a[1]))
    for rx in TOKEN_RES:
        for m in rx.finditer(s):
            if free(m):
                token = _tokens(m, s, x_ok)
                for q in QUOTE_RE.findall(m["rest"]) if token is not None else ():
                    token = _token_ability(token, quotes[int(q)])
                add(m, token)
    for m in PLUS_COUNTER_RE.finditer(s):
        if free(m):
            add(m, _plus_counters(m, s, x_ok))
    for m in NAMED_COUNTER_RE.finditer(s):
        if free(m) and m["counter"] not in ("loyalty",) and (a := amount_of(m, s, x_ok)):
            add(m, Effect("counters_self", a[0], count=a[1], counter=m["counter"]))
    for m in PUMP_RE.finditer(s):
        if free(m):
            add(m, _pump(m, s, x_ok))
    for m in GAIN_KW_RE.finditer(s):
        if free(m):
            add(m, _keyword_pump(m))
    if not found:
        for rx, what in NOT_MODELLED:
            if rx.search(s):
                notes.append(f"{what} not modelled: '{s[:60]}'")
    return [e for _, e in sorted(found, key=lambda f: f[0])]


def _for_each(effect: Effect, what: str, notes: list[str]) -> Effect | None:
    """An effect whose amount is then multiplied, "for each <what>": its
    amount becomes that count, or it is not modelled (and noted) when the
    engine cannot count it. Never left at the printed amount."""
    if effect.kind == "pump":
        notes.append(f"a bonus 'for each {what[:40]}' not modelled")
        return None
    a = per_each(effect.n, effect.count, what)
    if a is None:
        notes.append(f"an amount 'for each {what[:40]}' the engine cannot count: not modelled")
        return None
    return replace(effect, n=a[0], count=a[1])


def _aimed(kind: str, m, s: str, x_ok: bool) -> Effect | None:
    """damage, poison or mill aimed at each opponent, each player or one."""
    a = amount_of(m, s, x_ok)
    if a is None:
        return None
    who = m["who"]
    n, count = a
    if who in ("each opponent", "each player"):
        if kind == "damage":
            return Effect("damage_each", n, count=count, self_too=who == "each player")
        return Effect(f"{kind}_each", n, count=count)
    return Effect(f"{kind}_one", n, count=count, that=who in THAT_WORDS)


def _draws(s: str, resolving: bool, x_ok: bool, add, free) -> None:
    for rx in DRAW_RES:
        for m in rx.finditer(s):
            if not free(m):
                continue
            a = amount_of(m, s, x_ok)
            if a is None:
                continue
            who = (m["who"] or "").strip()
            if who in ("each player", "each opponent", "target opponent"):
                add(m, Effect("opponents_draw", a[0], count=a[1]))
                if who == "each player" and not resolving:
                    add(m, Effect("draw", a[0], count=a[1]))
            elif not resolving:
                add(m, Effect("draw", a[0], count=a[1]))


def _tokens(m, s: str, x_ok: bool) -> Effect | None:
    a = amount_of(m, s, x_ok)
    if a is None:
        return None
    desc, rest = m["desc"], m["rest"]
    if fe := FOR_EACH_RE.search(rest):  # "create a 1/1 elf token for each ..."
        a = per_each(a[0], a[1], fe["what"])
        if a is None:
            return None
        rest = rest[:fe.start()]
    words = desc + " " + rest
    kinds = frozenset(singular(w) for w in re.split(r"[ ,]+", desc) if w and w not in COLOUR_WORDS and w != "with")
    keywords = frozenset(k for word, k in COMBAT_WORDS.items() if re.search(rf"\b{word}\b", words))
    toxic = re.search(r"toxic (\d+)", words)
    return Effect("tokens", a[0], count=a[1], types=kinds, power=int(m["p"]), toughness=int(m["t"]),
                  haste="haste" in keywords, keywords=keywords - {"haste"}, toxic=int(toxic[1]) if toxic else 0,
                  attacking="tapped and attacking" in rest)


def _token_ability(token: Effect, quote: str) -> Effect:
    """A token's quoted ability that wins: poison or losing the game when it
    deals combat damage to a player. Other quoted abilities are left out."""
    quote = quote.lower()
    if not re.search(r"whenever (?:this creature|cardname|this token) deals (?:combat )?damage to a player", quote):
        return token
    if "that player loses the game" in quote:
        return replace(token, lethal=True)
    if m := re.search(r"that player gets (\w+) poison counters?", quote):
        n = 1 if m[1] in ("a", "an") else (int(m[1]) if m[1].isdigit() else {"two": 2, "three": 3}.get(m[1], 1))
        return replace(token, poisonous=n)
    return token


def _plus_counters(m, s: str, x_ok: bool) -> Effect | None:
    a = amount_of(m, s, x_ok)
    if a is None:
        return None
    on = m["on"]
    if on in ("cardname", "it"):
        return Effect("counters_self", a[0], count=a[1], counter="+1/+1")
    scope = {"each creature you control": "all", "each other creature you control": "others"}.get(on, "target")
    return Effect("plus_counters", a[0], count=a[1], scope=scope)


def _pump_scope(who: str) -> tuple[str, frozenset[str]]:
    if who in ("creatures you control", "each creature you control", "attacking creatures you control"):
        return "all", frozenset()
    if who == "other creatures you control":
        return "others", frozenset()
    if who in ("cardname", "it"):
        return "self", frozenset()
    if who.startswith(("target", "another target")):
        return "target", frozenset()
    other = who.startswith("other ")
    word = who.removeprefix("other ").split()[0]
    return ("others" if other else "all"), frozenset({singular(word)})


def _combat_keywords(text: str) -> tuple[frozenset[str], int]:
    keywords = frozenset(k for word, k in COMBAT_WORDS.items() if re.search(rf"\b{word}\b", text))
    toxic = re.search(r"toxic (\d+)", text)
    return keywords, int(toxic[1]) if toxic else 0


def _pump(m, s: str, x_ok: bool) -> Effect | None:
    if "for each" in m["rest"]:  # "+1/+1 for each ...": not modelled rather than read as +1/+1
        return None
    scope, types = _pump_scope(m["who"])
    p, t = m["p"], m["t"]
    count = ""
    if "x" in (p, t):
        a = amount_of(re.search(r"(?P<n>x)", "x"), s, x_ok)
        if a is None:
            return None
        count = a[1]
    keywords, toxic = _combat_keywords((m["pre"] or "") + m["rest"])
    return Effect("pump", power=-1 if p == "x" else int(p), toughness=-1 if t == "x" else int(t), count=count, scope=scope,
                  types=types, keywords=keywords, toxic=toxic)


def _keyword_pump(m) -> Effect | None:
    keywords, toxic = _combat_keywords(m["kw"])
    if not keywords and not toxic:
        return None
    scope, types = _pump_scope(m["who"])
    return Effect("pump", scope=scope, types=types, keywords=keywords, toxic=toxic)
