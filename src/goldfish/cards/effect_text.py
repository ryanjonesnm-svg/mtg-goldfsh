"""The effect vocabulary: one piece of card text (what a spell does, or what a
trigger or ability does after its opening words or cost) as Effect data.

Covers the ways a game is won: damage and life loss, life gain, poison
counters and proliferate, milling, "loses the game" and "you win the game",
creature tokens, +1/+1 and other counters, and team pumps until end of turn.
Card flow is read here for every context, so a card's effects keep its order:
draws, discards, putting cards back, wheels (discarding or shuffling away a
hand) and Treasure. A trigger's or ability's mana is read here too; a spell's
own mana (a ritual), searches and extra land drops are read by
goldfish.cards.effects.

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
from goldfish.cards.effect_model import Condition, Effect
from goldfish.cards.graveyard import MILL_SELF_RE, REGROW_RES, mill_self_effect, regrow_effect

# "untap up to three lands", "untap all lands you control", "untap target forest"
UNTAP_LANDS_RE = re.compile(r"\buntap (?:up to (?P<n>\w+) |(?P<all>all )|target |(?P<n2>\w+) target )?"
                            r"(?P<what>land|forest|island|swamp|mountain|plains)s?(?: you control)?\b")
from goldfish.cards.opponent_only import unread_note
from goldfish.cards.search import SEARCH_RE, search_effect
from goldfish.cards.text import count_word, singular
from goldfish.mana.colours import WUBRG
from goldfish.mana.cost import parse_cost

# Who an effect aims at.
EACH = r"each opponent|each player"
ONE = "|".join(sorted((  # longest first: an alternation takes the first that matches
    "target player", "target opponent", "that player", "defending player", "the defending player", "any target",
    "target creature or player", "target player or planeswalker", "target opponent or planeswalker",
    "target player or battle", "target opponent or battle", "that creature's controller",
    r"each of up to \w+ targets", "up to one target player", "up to one target opponent"), key=len, reverse=True))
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
YOURS = r"(?:\byou |^|(?<=, )|(?<=and ))"  # "you gain", or an instruction: "draw a card and gain 3 life"
GAIN_RES = (re.compile(rf"{YOURS}gain {AMOUNT} life"), re.compile(rf"{YOURS}gain life equal to {RULE}(?:[.,;]|$| and )"))
LOSE_SELF_RES = (re.compile(rf"{YOURS}loses? {AMOUNT} life"),  # "you draw two cards and lose 2 life"
                 re.compile(rf"deals? {AMOUNT} damage to you\b"))
POISON_RE = re.compile(rf"{WHO} gets? {AMOUNT} poison counters?")
PROLIFERATE_RE = re.compile(r"\bproliferate(?P<twice> twice)?")
MILL_RES = (
    re.compile(rf"{WHO} mills? {AMOUNT} cards?"),
    re.compile(rf"{WHO} mills? (?P<rule>half (?:their|his or her|that player's) library)"),
    re.compile(rf"{WHO} mills? cards equal to {RULE}(?:[.,;]|$)"),
    # Exiling the top of a library is a mill for a goldfish: the cards are gone either way (Ulamog).
    re.compile(rf"{WHO} exiles? the top {AMOUNT} cards of (?:their|his or her|that player's) library"),
    re.compile(rf"{WHO} exiles? the top (?P<rule>half of (?:their|his or her|that player's) library)"),
)
# Kozilek, the Great Distortion: "if you have fewer than seven cards in hand, draw cards equal to the difference".
FILL_HAND_RE = re.compile(r"^if you have fewer than (?P<n>\w+) cards in hand, draw cards equal to the difference$")
LOSE_GAME_RE = re.compile(rf"{WHO} loses the game")
WIN_RE = re.compile(r"\byou win the game")
# Mana a trigger adds (Lotus Cobra). A spell's own "add" is a ritual (goldfish.cards.effects).
ADD_ANY_RE = re.compile(r"\badds? (?P<n>one|two|three|four|five) mana of any (?:one )?colou?r")
ADD_SYMBOLS_RE = re.compile(r"\badds? (?P<syms>(?:\{[wubrgc]\})+)(?! for each)")
MANA_BITS = {"w": 1, "u": 2, "b": 4, "r": 8, "g": 16, "c": 32}
MANA_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
# A draw, discard or wheel is yours when it is an instruction ("draw a card")
# or has a subject read here ("each player draws"); in "that player draws" or
# "each player who can't discards" it is someone else's. It opens its clause.
CLAUSE = r"(?:^|(?<=, )|(?<=then )|(?<=and ))"
SUBJECTS = (r"each player|each opponent|target opponent|target player|you and target opponent each|you and each opponent each|"
            r"two target players each|that player|you")
BOTH = ("you and target opponent each", "you and each opponent each", "two target players each")  # you choose yourself as one


def _verb(word: str) -> str:
    """"draw a card", "you draw", "each player draws", "you may draw". An
    opponent's "may" never happens: the opponents of a goldfish do nothing,
    so "each player may draw" is you alone."""
    return rf"{CLAUSE}(?:(?P<who>{SUBJECTS}) {word}s?|(?:you|each player) may {word}|{word})"


DRAW_RES = (
    re.compile(rf"{_verb('draw')} {AMOUNT} (?:additional )?cards?(?! minus| plus)"),
    re.compile(rf"{_verb('draw')} cards equal to {RULE}(?:[.,;]|$)"),
)
YOU_TOO = ("you", "each player", "target player")  # who includes you (target player: you choose yourself)
DISCARD_RE = re.compile(rf"{_verb('discard')} {AMOUNT} cards?(?P<random> at random)?")
DISCARD_HAND_RE = re.compile(rf"{_verb('discard')} (?:their|your) hand")
TO_TOP_RE = re.compile(r"\bput (?P<n>a|one|two|three) cards? from your hand on top of your library")
SHUFFLE_IN_RE = re.compile(rf"{_verb('shuffle')} (?:the cards from )?(?:their|your) hand(?P<gy> and graveyard)? into (?:their|your) library")
SELF_TO_TOP_RE = re.compile(r"\bput cardname on top of its owner's library")
HAND_TO_BOTTOM_RE = re.compile(rf"{_verb('put')} the cards (?:in|from) (?:their|your) hand on the bottom of (?:their|your) library")
TREASURE_RE = re.compile(rf"create (?:a (?:food|clue) token or )?{AMOUNT} treasure tokens?")  # a choice: the Treasure
SCRY_RE = re.compile(rf"{CLAUSE}(?:you |target player )?(?P<verb>scry|scries|surveil|surveils) (?P<n>\w+)")
REORDER_RE = re.compile(r"look at the top (?P<n>\w+) cards of your library, then put them back in any order(?P<shuffle>; you may shuffle)?")

# Card flow that runs over more than one sentence is joined into one first
# (its sentences then end with ";"), so it reads as one effect.
DIG_HEAD = r"(?:look at|reveal) the top (?P<n>\w+) cards? of your library"
REST = r"(?:then )?put (?:the rest|all other cards revealed this way|the other cards?)[^.]*"
JOINS = (
    re.compile(rf"{DIG_HEAD}\. [^.]*?from among them[^.]*\.(?: {REST}\.)?"),
    re.compile(rf"{DIG_HEAD}\. put (?:\w+ of them|all [^.]*? revealed this way) [^.]*\.(?: {REST}\.)?"),
    re.compile(r"exile the top (?:card|\w+ cards) of your library\. (?:until [^,.]+, )?you may (?:play|cast) [^.]*\."),
    re.compile(r"look at the top \w+ cards of your library, then put them back in any order\. you may shuffle\."),
)
DIG_RE = re.compile(rf"{CLAUSE}{DIG_HEAD}; (?P<take>[^;]+?)(?:; (?P<rest>{REST.replace('[^.]', '[^;]')}))?$")
TAKE_RES = (
    re.compile(r"^put (?P<k>\w+) of them (?P<dest>into your hand)(?: and the rest (?P<rest>[^;]+))?$"),
    re.compile(r"^(?:you may )?reveal (?P<k>a|an) (?P<what>[a-z ,\-]+?) card from among them and put (?:it|that card) "
               r"(?P<dest>into your hand)$"),
    re.compile(r"^(?:you may )?put (?P<k>a|an|one|up to \w+|any number of) (?P<what>[a-z ,\-]+?) cards?"
               r"(?: with mana value (?P<mv>\d+) or less)? from among them (?P<dest>into your hand|onto the battlefield(?: tapped)?)"
               r"(?: and the rest (?P<rest>[^;]+))?$"),
    re.compile(r"^put all (?P<what>[a-z ,\-]+?) cards revealed this way (?P<dest>into your hand|onto the battlefield)$"),
)
DIG_TYPES = {"creature", "land", "artifact", "enchantment", "instant", "sorcery", "planeswalker", "permanent", "nonland",
             "noncreature", "legendary", "basic"}
IMPULSE_RE = re.compile(r"exile the top (?P<n>card|\w+ cards) of your library; (?:(?P<until>until end of turn|until the end of your next turn), )?"
                        r"you may (?P<verb>play|cast) (?:that card|those cards|them|it|the exiled cards?)"
                        r"(?P<window> this turn| until end of turn| until the end of your next turn| for as long as (?:it remains|they remain) exiled)?$")
WINDOWS = {"this turn": "turn", "until end of turn": "turn", "until the end of your next turn": "next_turn",
           "for as long as it remains exiled": "exiled", "for as long as they remain exiled": "exiled"}
TOKEN_RES = (
    re.compile(rf"create {AMOUNT} (?P<p>\d+)/(?P<t>\d+) (?P<desc>[a-z ,\-']*?)creature tokens?(?P<rest>[^.]*)"),
    re.compile(r"create a number of (?P<p>\d+)/(?P<t>\d+) (?P<desc>[a-z ,\-']*?)creature tokens? equal to (?P<rule>[^.,]+)"
               r"(?P<rest>[^.]*)"),
)
PLUS_COUNTER_RE = re.compile(
    rf"put {AMOUNT} \+1/\+1 counters? on (?P<on>cardname|it|him|her|each creature you control|each other creature you control|"
    r"each attacking creature you control|each (?:other )?[a-z]+(?: creature)? you control|equipped creature|enchanted creature|"
    r"that creature|a creature you control|target artifact or creature you control|"
    r"target creature you control|target creature|another target creature you control|each of up to \w+ target creatures)")
DOUBLE_COUNTERS_RE = re.compile(
    r"double the number of (?P<kind>\+1/\+1 counters|each kind of counter) on (?P<on>cardname|it|each creature you control|"
    r"enchanted creature|equipped creature|target creature you control|target creature|target permanent|"
    r"any number of target permanents)")
DOUBLE_SCOPES = {"cardname": "self", "it": "self", "each creature you control": "all", "enchanted creature": "attached",
                 "equipped creature": "attached", "any number of target permanents": "any"}
NAMED_COUNTER_RE = re.compile(rf"put {AMOUNT} (?P<counter>[a-z]+) counters? on (?:cardname|it)\b")
PUMP_WHO = (r"(?<![\w\-])(?P<who>non-[a-z]+ creatures you control|creatures you control|other creatures you control|"
            r"each creature you control|attacking creatures you control|cardname|it|target creature you control|target creature|"
            r"another target creature you control|(?:[a-z]+s, )+(?:and )?[a-z]+s you control|"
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


def _join(text: str) -> str:
    """Dig ("look at the top four cards of your library. put one of them into
    your hand ...") and impulse draws ("exile the top card of your library.
    you may play it this turn") as one sentence each."""
    for rx in JOINS:
        text = rx.sub(lambda m: m.group(0)[:-1].replace(". ", "; ") + ".", text)
    return text


def _share_subject(s: str) -> str:
    """Repeat the subject of a list of things one player does, so each part
    reads on its own."""
    m = SUBJECT_RE.match(s)
    if not m or s[m.end():].startswith("who "):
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
    skip_next, pending = False, None
    parts, quotes = sentences(_join(text))
    for idx, s in enumerate(parts):
        raw = s
        s = _share_subject(re.sub(r"^(?:then |and |otherwise, |when you do, )", "", s.rstrip(".")))
        if s.startswith("target player draws "):  # you choose yourself, so the rest of it is yours too (Sign in Blood)
            s = s.replace("target player", "you")
        if (fm := FILL_HAND_RE.match(s)) and count_word(fm["n"]):
            out.effects.append(Effect("draw", count=f"fill_hand:{count_word(fm['n'])}"))
            continue
        if re.match(r"^(?:you may )?choose new targets for the cop(?:y|ies)$", s):
            continue  # a goldfish's copies have nothing new to aim at
        if (g := GIVEN_RE.match(s)) and out.effects and out.effects[-1].kind == "tokens":
            out.effects[-1] = _token_ability(out.effects[-1], quotes[int(g[1])])
            continue
        returned = bool(out.effects) and out.effects[-1].kind == "regrow" and out.effects[-1].dest == "battlefield"
        if out.effects and (out.effects[-1].kind in ("tokens", "copy_token") or returned):  # Whip of Erebos: "it gains haste"
            if TOKEN_HASTE_RE.match(s):
                out.effects[-1] = replace(out.effects[-1], haste=True)
                continue
            if um := TOKEN_UNTIL_RE.match(s):
                out.effects[-1] = replace(out.effects[-1], until=um["how"])
                continue
        paid = None
        if skip_next and raw.startswith(("if you do", "when you do")):
            if pending is None:
                out.notes.append(f"effect after an optional cost not modelled: '{s[:60]}'")
                continue
            paid, s = pending, re.sub(r"^if you do, ", "", s)
        skip_next, pending = False, None
        if re.match(r"^you may (?:pay|sacrifice|discard|exile|remove|tap|return(?! [^.]*from your graveyard))", s):
            skip_next, pending = True, optional_cost(s)
            continue
        s = re.sub(r"^you may ", "", s)
        if s.startswith("until end of turn, "):
            s = s[len("until end of turn, "):] + " until end of turn"
        if idx and re.match(r"^(?:when|whenever|at the beginning|at end)\b", s):
            out.unread.append(s)  # a trigger set up for later ("whenever that creature deals combat damage this turn")
            continue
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
        if paid is not None and found:
            out.effects.append(paid)
            cond = Condition("paid", also=(cond,) if cond is not None else ())
        out.effects.extend(replace(e, condition=cond) if cond is not None else e for e in found)
    return out


COPY_SPELL_RE = re.compile(r"\bcopy (?P<what>it|that spell|all spells you control)\b")
COPY_ABILITIES_RE = re.compile(r"\bcopy all other activated and triggered abilities you control\b")
COPY_TOKEN_RE = re.compile(
    r"\bcreate (?P<n>a|an|one|two|three|four|five|x) tokens? that(?:'s| are) (?:a )?cop(?:y|ies) of "
    r"(?P<src>target nonlegendary creature you control|"
    r"target (?:artifact or creature|creature or artifact|creature|artifact|permanent)(?: you control)?(?! card)|equipped creature|"
    r"enchanted (?:creature|artifact|permanent)|cardname|it|that creature|that permanent)(?P<rest>(?:, except [^.;]*)?)")
# What a following sentence says about tokens just made ("that token gains haste").
TOKEN_HASTE_RE = re.compile(r"^(?:that token|those tokens|the token|the tokens|it|they) gains? haste(?: until end of turn)?$")
TOKEN_UNTIL_RE = re.compile(r"^(?P<how>sacrifice|exile) (?:it|them|that token|those tokens|the token|the tokens) at the beginning of the "
                            r"next end step$")
OPT_MANA_RE = re.compile(r"^you may pay (?P<cost>(?:\{[^}]+\})+)$")
OPT_DISCARD_RE = re.compile(r"^you may discard (?P<n>a|one|two) cards?$")
OPT_SACRIFICE_RE = re.compile(r"^you may sacrifice (?:a|an|another) (?P<what>[a-z]+(?:(?:, | or |, or )[a-z]+)*)(?: you control)?$")


def _copies(s: str, x_ok: bool, add, free, line: str, resolving: bool) -> None:
    """Copies: of the spell being cast, of your triggered abilities, and
    token copies of a permanent. A copy of "it" in a spell is of the creature
    it chose (Twinflame, "for each of them": one, the goldfish's best); after
    any other "for each" or of a card in a graveyard (The
    Scarab God) it is left unread."""
    for m in COPY_ABILITIES_RE.finditer(s):
        add(m, Effect("copy_abilities"))
    for m in COPY_SPELL_RE.finditer(s):
        if free(m):
            add(m, Effect("copy_spell", scope="all" if m["what"].startswith("all") else "that"))
    for m in COPY_TOKEN_RE.finditer(s):
        if not free(m):
            continue
        src, rest = m["src"], m["rest"]
        if src in ("it", "that creature", "that permanent") and (
                re.search(r"\bfor each\b(?! of them)", s[:m.start()]) or re.search(r"cards? (?:from|in) (?:a|your) graveyard", line)):
            continue
        scope = {"cardname": "self", "it": "that", "that creature": "that", "that permanent": "that"}.get(src)
        if scope == "that" and resolving:
            scope = "target"  # a spell's "that creature" is one it chose
        if scope is None:
            scope = "equipped" if src.startswith(("equipped", "enchanted")) else "target"
        types = frozenset(t for t in ("creature", "artifact", "nonlegendary") if t in src)  # "nonlegendary": what it may copy
        n, count = (1, "x") if m["n"] == "x" and x_ok else (count_word(m["n"]) or 1, "")
        add(m, Effect("copy_token", n, count=count, scope=scope, types=types, haste="haste" in rest,
                      nonlegendary="isn't legendary" in rest))


def optional_cost(s: str) -> Effect | None:
    """"You may pay {1}", "you may discard a card", "you may sacrifice a
    land": the cost before an "if you do", or None when not read."""
    if m := OPT_MANA_RE.match(s):
        cost = parse_cost(m["cost"])
        return None if cost.x or cost.unknown else Effect("optional_cost", scope="mana", cost=cost)
    if m := OPT_DISCARD_RE.match(s):
        return Effect("optional_cost", count_word(m["n"]), scope="discard")
    if m := OPT_SACRIFICE_RE.match(s):
        return Effect("optional_cost", scope="sacrifice", types=frozenset(re.split(r", or |, | or ", m["what"])))
    return None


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

    if not resolving:  # a spell's or an entering permanent's searches are goldfish.cards.effects'
        for m in SEARCH_RE.finditer(s):
            if free(m):
                add(m, search_effect(m["what"], m["after"], notes))
    for rx in DAMAGE_RES:
        for m in rx.finditer(s):
            if free(m):
                add(m, _aimed("damage", m, s, x_ok))
    for rx in GAIN_RES:
        for m in rx.finditer(s):
            if free(m) and (a := amount_of(m, s, x_ok)):
                add(m, Effect("gain_life", a[0], count=a[1]))
    for rx in LOSE_SELF_RES:
        for m in rx.finditer(s):
            if free(m) and (a := amount_of(m, s, x_ok)):
                add(m, Effect("lose_life", a[0], count=a[1]))
    for m in POISON_RE.finditer(s):
        if free(m):
            add(m, _aimed("poison", m, s, x_ok))
    if not s.startswith("whenever you proliferate"):
        for m in PROLIFERATE_RE.finditer(s):
            add(m, Effect("proliferate", 2 if m["twice"] else 1))
    for rx in REGROW_RES:
        for m in rx.finditer(s):
            if free(m):
                add(m, regrow_effect(m, notes))
    for m in MILL_SELF_RE.finditer(s):
        if free(m):
            add(m, mill_self_effect(m, x_ok))
    for m in UNTAP_LANDS_RE.finditer(s):  # Frantic Search, Peregrine Drake
        if free(m) and (n := -1 if m["all"] else count_word(m["n"] or m["n2"] or "one")):
            add(m, Effect("untap_lands", n, types=frozenset() if m["what"] == "land" else frozenset({m["what"]})))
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
    _card_flow(s, x_ok, add, free)
    _library_flow(s, x_ok, add, free, notes)
    for m in TREASURE_RE.finditer(s):
        if free(m) and (a := amount_of(m, s, x_ok)):
            add(m, Effect("treasure", a[0], count=a[1]))
    if not resolving:  # a spell's own mana is a ritual (goldfish.cards.effects)
        for m in ADD_ANY_RE.finditer(s):
            if free(m):
                add(m, Effect("add_mana", MANA_WORDS[m["n"]], mana=31))
        for m in ADD_SYMBOLS_RE.finditer(s):
            if free(m):
                syms = re.findall(r"\{([wubrgc])\}", m["syms"])
                if len(set(syms)) == 1:
                    add(m, Effect("add_mana", len(syms), mana=MANA_BITS[syms[0]]))
    _copies(s, x_ok, add, free, line, resolving)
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
    for m in DOUBLE_COUNTERS_RE.finditer(s):
        if free(m):
            add(m, Effect("double_counters", scope=DOUBLE_SCOPES.get(m["on"], "target"),
                          counter="+1/+1" if m["kind"].startswith("+") else ""))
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
    elif rest := _leftover(s, taken):
        notes.append(unread_note(rest))
    return [e for _, e in sorted(found, key=lambda f: f[0])]


# Words that join the parts of a sentence, not things it does.
FILLER = re.compile(r"\bwhere x is [^,.;]*|\bin any order\b|"  # the X was read with the amount
                    r"\b(?:then|and|or|you|may|each|player|opponent|it|its|that|this|the|a|an|to|of|for|also|instead|"
                    r"cardname|target|up|one|from|among|with|under|your|control|another|have|has|he|she|they|them|their)\b|"
                    r"[,.;:]")


def _leftover(s: str, taken: list[tuple[int, int]]) -> str:
    """What is left of a sentence once the effects read from it are taken
    out ("scry 2" of "scry 2, then draw two cards"), or "" when only joining
    words are left."""
    keep, at = [], 0
    for a, b in sorted(taken):
        keep.append(s[at:a])
        at = max(at, b)
    keep.append(s[at:])
    rest = " ".join(" ".join(keep).split()).strip(" ,.;")
    if not rest or not FILLER.sub(" ", rest).split():
        return ""
    return rest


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
            if who == "that player":  # the player whose step it is (Howling Mine): you on your turn
                if not resolving:
                    add(m, Effect("draw", a[0], count=a[1], that=True))
            elif who in ("each player", "each opponent", "target opponent") or who in BOTH:
                add(m, Effect("opponents_draw", a[0], count=a[1]))
                if who == "each player" or who in BOTH:
                    add(m, Effect("draw", a[0], count=a[1]))
            else:
                add(m, Effect("draw", a[0], count=a[1]))


def _library_flow(s: str, x_ok: bool, add, free, notes: list[str]) -> None:
    """Scry, surveil, putting the top cards back in order (Ponder), digging
    for cards (Impulse, Collected Company) and exiling cards to play them
    (Light Up the Stage)."""
    for m in REORDER_RE.finditer(s):
        if free(m) and (n := count_word(m["n"])):
            add(m, Effect("scry", n, scope="reorder_shuffle" if m["shuffle"] else "reorder"))
    for m in SCRY_RE.finditer(s):
        if free(m) and (a := amount_of(m, s, x_ok)):
            add(m, Effect("surveil" if m["verb"].startswith("surveil") else "scry", a[0], count=a[1]))
    for m in DIG_RE.finditer(s):
        if free(m):
            add(m, _dig(m, notes))
    for m in IMPULSE_RE.finditer(s):
        if free(m):
            window = WINDOWS.get((m["until"] or m["window"] or "").strip())
            n = 1 if m["n"] == "card" else count_word(m["n"].split()[0])
            if window and n:
                add(m, Effect("impulse", n, dest=window, types=frozenset({"spell"}) if m["verb"] == "cast" else frozenset()))


def _dig(m, notes: list[str]) -> Effect | None:
    """"Look at the top N cards, put K of them into your hand and the rest on
    the bottom": which cards may be taken, how many, where to, and where the
    rest go. None (and noted) when the choice cannot be read."""
    n = count_word(m["n"])
    take = next((t for rx in TAKE_RES if (t := rx.match(m["take"]))), None)
    if not n or take is None:
        return None
    g = take.groupdict()
    k_word = g.get("k") or "all"
    k = -1 if k_word in ("all", "any number of") else count_word(k_word.removeprefix("up to "))
    if k is None:
        return None
    words = [w for w in re.split(r",? or |, |,? and/or | ", g.get("what") or "") if w and w != "card"]
    unknown = [w for w in words if w not in DIG_TYPES]
    if unknown:
        notes.append(f"a card restriction not modelled, any card may be taken: '{' '.join(unknown)[:40]}'")
    rest_text = g.get("rest") or m["rest"] or ""
    dest = g["dest"]
    return Effect("dig", n, n_hand=k, types=frozenset(w for w in words if w in DIG_TYPES),
                  dest="battlefield" if dest.startswith("onto") else "hand", tapped=dest.endswith("tapped"),
                  scope="graveyard" if "graveyard" in rest_text else "bottom", mana_value=int(g["mv"]) if g.get("mv") else -1)


def _card_flow(s: str, x_ok: bool, add, free) -> None:
    """Discards, putting cards back, and wheels. An opponent's hand is not
    modelled, so an opponent discarding does nothing here (and is not read)."""
    for m in DISCARD_HAND_RE.finditer(s):
        if free(m) and (m["who"] or "you") in YOU_TOO:
            add(m, Effect("discard_hand"))
    for m in DISCARD_RE.finditer(s):
        if free(m) and (m["who"] or "you") in YOU_TOO and (a := amount_of(m, s, x_ok)):
            add(m, Effect("discard", a[0], count=a[1], scope="random" if m["random"] else ""))
    for m in TO_TOP_RE.finditer(s):
        if free(m):
            add(m, Effect("to_top", count_word(m["n"]) or 1))
    for m in SELF_TO_TOP_RE.finditer(s):
        if free(m):
            add(m, Effect("self_to_top"))
    for m in SHUFFLE_IN_RE.finditer(s):
        if free(m) and (m["who"] or "you") in YOU_TOO:
            add(m, Effect("shuffle_in", scope="hand_graveyard" if m["gy"] else "hand"))
    for m in HAND_TO_BOTTOM_RE.finditer(s):  # Teferi's Puzzle Box: "that player" is you on your turn
        if free(m) and (m["who"] or "you") in (*YOU_TOO, "that player"):
            add(m, Effect("shuffle_in", scope="bottom", that=m["who"] == "that player"))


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
    words_ = [w for w in re.split(r"[ ,]+", desc) if w and w != "with"]
    colours = [w for w in words_ if w in ("white", "blue", "black", "red", "green")]
    kinds = frozenset(singular(w) for w in words_ if w not in COLOUR_WORDS) | frozenset(colours) | (
        {"colorless"} if "colorless" in words_ or not colours else {"monocolored"} if len(colours) == 1 else {"multicolored"})
    keywords = frozenset(k for word, k in COMBAT_WORDS.items() if re.search(rf"\b{word}\b", words))
    toxic = re.search(r"toxic (\d+)", words)
    return Effect("tokens", a[0], count=a[1], types=kinds, power=int(m["p"]), toughness=int(m["t"]),
                  haste="haste" in keywords, keywords=keywords - {"haste"}, toxic=int(toxic[1]) if toxic else 0,
                  attacking="tapped and attacking" in rest)


TOKEN_SAC_MANA_RE = re.compile(r"^sacrifice (?:cardname|this creature|this token|this artifact): add (?P<mana>\{[wubrgc]\}|one mana of any color)\.?$")
TOKEN_TAP_MANA_RE = re.compile(r"^\{t\}: add (?P<mana>\{[wubrgc]\}|one mana of any color)\.?$")


def _token_ability(token: Effect, quote: str) -> Effect:
    """A token's quoted ability: its mana (an Eldrazi Spawn sacrificed for
    {C}, a dork token), or one that wins (poison or losing the game when it
    deals combat damage to a player). Other quoted abilities are left out."""
    quote = quote.lower()
    for how, rx in (("sacrifice", TOKEN_SAC_MANA_RE), ("tap", TOKEN_TAP_MANA_RE)):
        if mm := rx.match(quote):
            mask = WUBRG if mm["mana"] == "one mana of any color" else MANA_BITS[mm["mana"][1]]
            return replace(token, token_mana=how, mana=mask)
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
    if on in ("cardname", "it", "him", "her"):
        # "it" in a trigger is the permanent the trigger is about (The Great Henge), which is this one in its own triggers
        return Effect("counters_self", a[0], count=a[1], counter="+1/+1", scope="" if on == "cardname" else "it")
    if (sub := re.fullmatch(r"each (other )?([a-z]+)(?: creature)? you control", on)) and sub[2] not in ("creature", "attacking"):
        # "each Plant creature you control", "each other Squirrel you control"
        return Effect("plus_counters", a[0], count=a[1], scope="others" if sub[1] else "all", types=frozenset({singular(sub[2])}))
    scope = {"each creature you control": "all", "each other creature you control": "others", "equipped creature": "attached",
             "enchanted creature": "attached", "that creature": "that", "each attacking creature you control": "attacking"}.get(on, "target")
    return Effect("plus_counters", a[0], count=a[1], scope=scope)


def _pump_scope(who: str) -> tuple[str, frozenset[str]]:
    if ", " in who:  # "birds, frogs, otters, and rats you control"
        words = who.removesuffix(" you control").replace(",", " ").split()
        return "all", frozenset(singular(w) for w in words if w != "and")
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
    if "for each" in m["rest"] or m["who"].startswith("non-"):  # "+1/+1 for each ...", "non-human creatures": not modelled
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
    if (not keywords and not toxic) or m["who"].startswith("non-"):
        return None
    scope, types = _pump_scope(m["who"])
    return Effect("pump", scope=scope, types=types, keywords=keywords, toxic=toxic)
