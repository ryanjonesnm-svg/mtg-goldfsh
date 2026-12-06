"""Amounts in card text: a number, X, or a count the engine works out when
the effect happens ("that much", "the number of creatures you control")."""

from __future__ import annotations

import re

from goldfish.cards.text import count_word, singular

COLOUR_LETTERS = {"white": "w", "blue": "u", "black": "b", "red": "r", "green": "g"}

# (pattern, rule); a rule with {what} or {colour} takes it from the match.
COUNT_RES = (
    (re.compile(r"^(?:the number of )?(?:cards in your hand|the cards in your hand)"), "hand"),
    (re.compile(r"^(?:the number of )?creature cards in your graveyard"), "graveyard:creature"),
    (re.compile(r"^(?:the number of )?cards in your graveyard"), "graveyard"),
    (re.compile(r"^your devotion to (?P<colour>white|blue|black|red|green)"), "devotion:{colour}"),
    (re.compile(r"^cardname's power"), "power_self"),
    (re.compile(r"^its power"), "power_it"),  # the creature a trigger is about, else this card
    (re.compile(r"^that creature's power"), "power_that"),  # the creature a trigger is about, only
    (re.compile(r"^the greatest power among creatures you control"), "max_power"),
    (re.compile(r"^the total power of creatures you control"), "total_power"),
    (re.compile(r"^half (?:of )?(?:their|that player's|his or her) library"), "half_library"),
    (re.compile(r"^the greatest number of cards a player discarded this way"), "discarded_most"),
    (re.compile(r"^the number of (?P<what>[a-z]+?)s? you control"), "control:{what}"),
    (re.compile(r"^the number of (?P<what>[a-z]+) (?:creatures|permanents) you control"), "control:{what}"),
)


# "... for each <what>": what is counted. Each pattern must reach the end of
# the phrase ("burden counter on cardname"), so a longer phrase is not cut short.
FOR_EACH_RE = re.compile(r",? for each (?P<what>[^.,;]+)")
END = r"(?=$| and | then | until )"
FOR_EACH_RES = (
    (re.compile(rf"^cards? in your hand{END}"), "hand"),
    (re.compile(rf"^creature cards? in your graveyard{END}"), "graveyard:creature"),
    (re.compile(rf"^cards? in your graveyard{END}"), "graveyard"),
    (re.compile(rf"^(?P<counter>[a-z0-9+/\-]+) counters? on (?:cardname|it){END}"), "counters_self:{counter}"),
    (re.compile(rf"^opponents?(?: you have| who drew a card this way)?{END}"), "opponents"),
    (re.compile(rf"^card types? among cards in your graveyard{END}"), "grave_types"),
    (re.compile(rf"^(?P<what>[a-z]+) you control{END}"), "control:{what}"),
    (re.compile(rf"^(?P<what>[a-z]+) (?:creature|permanent)s? you control{END}"), "control:{what}"),
)


def for_each_rule(what: str) -> str:
    """The rule for what "for each <what>" counts, or "" when the engine
    cannot count it ("for each other creature", "for each card exiled")."""
    for rx, rule in FOR_EACH_RES:
        if m := rx.match(what.strip()):
            if "{counter}" in rule:
                return rule.format(counter=m["counter"])
            if "{what}" in rule:
                return rule.format(what=singular(m["what"]))
            return rule
    return ""


def per_each(n: int, count: str, what: str) -> tuple[int, str] | None:
    """An amount n, then "for each <what>": n times the count. None when what
    is counted cannot be, or the amount is already a count ("X for each")."""
    rule = for_each_rule(what)
    if not rule or count or n < 1:
        return None
    return (0, rule) if n == 1 else (0, f"{n}*{rule}")


def count_rule(text: str) -> str:
    """The rule for a counted amount ("the number of elves you control"), or
    "" when it is not one the engine can count."""
    text = text.strip()
    for rx, rule in COUNT_RES:
        if m := rx.match(text):
            if "{colour}" in rule:
                return rule.format(colour=COLOUR_LETTERS[m["colour"]])
            if "{what}" in rule:
                return rule.format(what=singular(m["what"]))
            return rule
    return ""


def read_amount(word: str, sentence: str, x_ok: bool) -> tuple[int, str] | None:
    """(n, count) for an amount word in a sentence, or None when it cannot be
    read. x_ok: X is the X paid for the spell or ability, unless the sentence
    says "where X is" something the engine can count."""
    word = word.strip()
    n = count_word(word)
    if n is not None:
        return n, ""
    if word in ("another", "a single"):
        return 1, ""
    if word in ("that much", "that many", "that"):
        return 0, "that"
    if word == "x":
        if m := re.search(r"where x is (.+?)(?:[.,;]|$)", sentence):
            rule = count_rule(m[1])
            return (0, rule) if rule else None
        return (0, "x") if x_ok else None
    return None


def amount_of(m, sentence: str, x_ok: bool, rule_group: str = "rule") -> tuple[int, str] | None:
    """The amount of a regex match with an n group (a word) or a rule group
    ("equal to ..."). None when neither reads."""
    groups = m.groupdict()
    if groups.get(rule_group):
        rule = count_rule(groups[rule_group])
        return (0, rule) if rule else None
    if groups.get("n"):
        return read_amount(groups["n"], sentence, x_ok)
    return None
