"""Oracle text helpers shared by the card parsers."""

from __future__ import annotations

import re

from goldfish.mana.colours import B, G, R, U, W

EM_DASH = "\u2014"

BASIC_TYPE_BITS = {"plains": W, "island": U, "swamp": B, "mountain": R, "forest": G}
NUMBERS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
           "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
           "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40,
           "fifty": 50}
CARD_TYPES = ("artifact", "creature", "enchantment", "instant", "sorcery", "planeswalker", "land", "battle", "kindred", "tribal")

SELF_REFS = (
    "this land",
    "this artifact",
    "this creature",
    "this enchantment",
    "this permanent",
    "this card",
    "this spell",
    "this token",
    "this vehicle",
    "this equipment",
    "this planeswalker",
)


SHORT_NAME_STOP = {"the", "a", "an", "of", "lord", "lady", "sir", "king", "queen", "captain", "general", "grand"}


def normalise_text(text: str, name: str, legendary: bool = False) -> list[str]:
    """Lower case lines with reminder text removed and self references unified.
    A legendary card's text may call it by a short name: the part before a
    comma ("Jace"), before " the " ("Phage" for Phage the Untouchable), or its
    first word."""
    text = re.sub(r"\([^()]*\)", "", text or "")
    lowered = text.lower()
    low = name.lower()
    names = {low}
    if "," in name:
        names.add(low.split(",")[0])
    for n in sorted(names, key=len, reverse=True):
        if n:
            lowered = lowered.replace(n, "cardname")
    if legendary and "," not in name:
        short = {low.split(" the ")[0]} if " the " in low else set()
        first = low.split()[0] if low.split() else ""
        if len(low.split()) > 1 and len(first) >= 3 and first not in SHORT_NAME_STOP:
            short.add(first)
        for n in sorted(short, key=len, reverse=True):
            lowered = re.sub(rf"\b{re.escape(n)}\b", "cardname", lowered)
    for ref in SELF_REFS:
        lowered = lowered.replace(ref, "cardname")
    lowered = re.sub(r"\bthis (?:aura|saga|siege|battle|class|case|room|spacecraft|planet|mount|food|clue|contraption)\b", "cardname",
                     lowered)
    lines = [ln.strip() for ln in lowered.split("\n")]
    return [ln for ln in lines if ln]


def split_type_line(type_line: str):
    front = type_line.split(" // ")[0]
    if EM_DASH in front:
        left, right = front.split(EM_DASH, 1)
    else:
        left, right = front, ""
    return frozenset(left.lower().split()), frozenset(right.lower().split())


IRREGULAR_PLURALS = {"elves": "elf", "dwarves": "dwarf", "wolves": "wolf", "werewolves": "werewolf", "mice": "mouse",
                     "fungi": "fungus", "octopi": "octopus", "pegasi": "pegasus", "sphinxes": "sphinx", "foxes": "fox"}


# Type words that end in "s" in the singular ("a plains", "a cyclops"); words in "-us" (fungus, octopus) are too.
SINGULAR_S = frozenset({"plains", "cyclops", "thalakos"})


def singular(word: str) -> str:
    """A type word in the singular: 'goblins' -> 'goblin', 'elves' -> 'elf'."""
    if word in IRREGULAR_PLURALS:
        return IRREGULAR_PLURALS[word]
    if word in SINGULAR_S or word.endswith("us"):
        return word
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def count_word(word: str) -> int | None:
    word = word.strip()
    if word in NUMBERS:
        return NUMBERS[word]
    if word.isdigit():
        return int(word)
    return None


def line_context(line: str, is_spell: bool) -> str:
    if line.startswith("at the beginning of your upkeep") or line.startswith("at the beginning of your draw step"):
        return "upkeep"
    if re.match(r"^when(ever)? cardname enters", line):
        return "etb"
    if line.startswith("when") or line.startswith("at the beginning") or line.startswith("at end"):
        return "trigger"
    colon = line.find(":")
    if 0 < colon < 90 and "." not in line[:colon] and '"' not in line[:colon]:
        return "activated"
    if is_spell:
        return "spell"
    if line.startswith("•") or line.startswith("choose"):
        return "spell" if is_spell else "static"
    return "static"


KEYWORD_LINE = re.compile(r"^[a-z ,'\-]+(?: \d+)?(?:, [a-z ,'\-]+(?: \d+)?)*$")  # "flying", "annihilator 2", "toxic 1, haste"


def is_keyword_line(line: str) -> bool:
    return bool(KEYWORD_LINE.match(line)) and len(line) < 60


def basic_types_in(text: str) -> frozenset[str]:
    return frozenset(t for t in BASIC_TYPE_BITS if re.search(rf"\b{t}\b", text))
