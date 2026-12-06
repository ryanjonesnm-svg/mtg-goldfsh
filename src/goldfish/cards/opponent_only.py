"""Text that only acts on opponents: their blockers, permanents, spells,
hands, graveyards or turns ("all creatures able to block cardname do so", "your
opponents can't cast ...", "target opponent reveals their hand ...",
"when cardname enters, destroy target creature an opponent controls"). A
goldfish has none of those, so such a line is set aside before the card is
read, with a note saying what it is and why it has no effect here, rather
than being reported as text the simulator missed. The notes count as
deliberate simplifications (goldfish.cards.fidelity), and the README lists
them under the goldfish's limitations.

Only whole lines are set aside: a line that also does something for you is
left to the other readers."""

from __future__ import annotations

import re

from goldfish.cards.keywords import NO_GOLDFISH_EFFECT
from goldfish.cards.text import EM_DASH

NOTE = "no effect in a goldfish ({why}): '{line}'"

NOBODY_BLOCKS = "nobody blocks"
OPPONENTS_ACT = "opponents never act"
THEIR_BOARD = "opponents' permanents are not modelled"
THEIR_HAND = "opponents' hands are not modelled"
THEIR_TURN = "opponents' turns are not modelled"
NO_TARGETS = "opponents never target or counter your things"
REMOVAL = "removal or interaction: opponents have nothing to remove or counter"
ABILITY_REMOVAL = "an ability aimed at an opponent's things: opponents have nothing to remove or counter"
OWN_LIFE = "your own life matters little"
THEIR_GRAVEYARD = "graveyard hate: opponents' graveyards hold nothing to use"
NO_WISH = "Commander has no cards outside the game"

RULES: tuple[tuple[re.Pattern, str], ...] = tuple((re.compile(rx), why) for rx, why in (
    # Blocking: nobody blocks in a goldfish, and every creature attacks anyway.
    (r"^all creatures able to block (?:cardname|it) do so\.?$", NOBODY_BLOCKS),
    (r"^cardname can't be blocked(?: except by [^.]+| by [^.]+| this turn)?\.?$", NOBODY_BLOCKS),
    (r"^cardname attacks each (?:combat|turn) if able\.?$", "every creature that can attack does"),
    (r"^cardname must be blocked[^.]*\.?$", NOBODY_BLOCKS),
    (r"^cardname can't block\.?$", "you never block"),
    (r"^cardname can block [^.]+\.?$", "you never block"),
    (r"^[^:\"]{1,60}: (?:target creature(?: you control)? can't (?:attack or block|block|be blocked) this turn"
     r"|creatures you control can't be blocked this turn)\.?$", NOBODY_BLOCKS),
    # What opponents may do.
    (r"^(?:your opponents|each opponent|opponents) can't [^.]+\.(?: [^.]*opponents? [^.]+\.)*$", OPPONENTS_ACT),
    (r"^[a-z ,]*?(?:spells|creatures|permanents|artifacts|lands) your opponents (?:cast|control) [^.]+\.?$", OPPONENTS_ACT),
    (r"^activated abilities of [^.]+ (?:your opponents|an opponent) controls? can't be activated[^.]*\.?$", OPPONENTS_ACT),
    (r"^whenever cardname becomes the target of a spell(?: or ability)? an opponent controls, [^.]+\.?$", NO_TARGETS),
    (r"^(?:cardname|this spell|[a-z ,]*spells you (?:control|cast)) can't be countered(?: by [^.]+)?\.?$", NO_TARGETS),
    (r"^cardname can't be the target of [^.]+\.?$", NO_TARGETS),
    (r"^ward(?: (?:\{[^}]+\})+|[" + EM_DASH + r"\-][^.]+\.?)$", NO_TARGETS),
    # Graveyard hate aimed at opponents (not "exile all graveyards", which takes yours too).
    (r"^(?:[^:.\"]+: |when(?:ever)? [^,]+, |• )?(?:you may )?exile (?:target player's|target opponent's|each opponent's) "
     r"graveyard\.?$", THEIR_GRAVEYARD),
    (r"^(?:[^:.\"]+: |when(?:ever)? [^,]+, |• )?(?:you may )?exile (?:up to one )?target card from a graveyard\.?$",
     THEIR_GRAVEYARD),
    # Opponents' permanents, hands and turns.
    # Not "exiles the top twenty cards of their library": that is a mill, read for the kill clock (Ulamog).
    (r"^whenever cardname attacks, defending player (?:exiles|sacrifices) (?!the top)[^.]+\.?$", THEIR_BOARD),
    (r"^(?:[^,.]+, )?target (?:opponent|player) reveals (?:their|his or her) hand\. you (?:may )?choose [^.]+\."
     r"(?: (?:that player discards|exile) (?:that|those) cards?\.)?$", THEIR_HAND),
    (r"^when cardname leaves the battlefield, target opponent draws a card\.?$", THEIR_HAND),
    (r"^(?:when cardname enters|when you cast cardname|whenever cardname attacks), (?:each|target) opponent "
     r"(?:sacrifices|exiles (?!the top)) ?[^.]+\.?$", THEIR_BOARD),
    (r"^(?:when cardname enters|when you cast cardname|whenever cardname attacks), (?:each|target) opponent discards [^.]+\.?$",
     THEIR_HAND),
    (r"^when you cast cardname, you gain control of target (?:opponent|player) during that player's next turn\.[^\"]*$", THEIR_TURN),
    (r"^(?:when(?:ever)? [^,]+|at the beginning of [^,]+), (?:each other player|each opponent|target opponent) sacrifices "
     r"(?!the top)[^.]+\.?$", THEIR_BOARD),  # Grave Pact
    (r"^at the beginning of each opponent's upkeep, that player sacrifices [^.]+\.?$", THEIR_BOARD),
    (r"^whenever you tap cardname for mana, target opponent creates [^.]+\.?$", NOBODY_BLOCKS),
    # A removal Aura: it shrinks an opponent's creature (not Animate Dead's -1/-0, read with its reanimation).
    (r"^enchanted creature gets -[1-9]\d*/-[1-9]\d*(?: and [^.]+)?\.?$", REMOVAL),
    # What an Oblivion Ring gives back when it leaves.
    (r"^when cardname leaves the battlefield, return the exiled (?:card|cards|permanent|permanents)[^.]*\.?$", ABILITY_REMOVAL),
    # Your own life.
    (r"^whenever cardname becomes tapped, it deals \d+ damage to you\.?$", OWN_LIFE),
    # Wishes.
    (r"^[^:]*: [^\"]*from outside the game[^\"]*$", NO_WISH),
))

# Removal that comes with a permanent: on entry, on cast, on attack or on dying (a triggered
# ability), or for a cost (an activated one). Only the first makes the card removal to hold.
TRIGGER_HEAD = re.compile(r"^(?:when cardname enters(?: or [^,]+)?|when you cast (?:cardname|this spell)|"
                          r"whenever cardname (?:enters or )?attacks(?: or blocks)?|when(?:ever)? cardname dies|"
                          r"whenever cardname deals combat damage to (?:a player|an opponent)), ")
COST_HEAD = re.compile(r"^[^:\"]{1,60}: ")
TARGET = (r"(?:up to (?:one|two|three|x) |each of up to \w+ |(?:one|two|three) )?(?:another |other )?target "
          r"(?!card\b|cards\b|player\b|opponent\b)")
REMOVAL_FIRST = re.compile(rf"^(?:you may )?(?:destroy|exile|tap|counter) {TARGET}|^return {TARGET}[^.]* to (?:its|their) owners?'? hands?"
                           rf"|^{TARGET}[^.]* gets [+-]\d+/-\d+|^cardname deals \d+ damage to {TARGET}")
# What may follow it: the opponent's compensation, or the target staying tapped.
REMOVAL_AFTER = re.compile(r"^(?:(?:its|their) controllers? |that player |it |that creature |those creatures |that permanent )")
YOURS = re.compile(r"\byou control\b|\byour\b|\byou may put\b|\bthen return\b")


def _removal(line: str) -> str | None:
    """REMOVAL or ABILITY_REMOVAL for a line whose whole effect is removal
    aimed at an opponent's things, else None."""
    head = TRIGGER_HEAD.match(line)
    why = REMOVAL
    if head is None:
        head, why = COST_HEAD.match(line), ABILITY_REMOVAL
    if head is None:
        return None
    body = line[head.end():]
    if YOURS.search(body):
        return None
    sentences = [s for s in re.split(r"(?<=\.)\s+", body) if s]
    if not sentences or not REMOVAL_FIRST.match(sentences[0]):
        return None
    return why if all(REMOVAL_AFTER.match(s) for s in sentences[1:]) else None


def _irrelevant_grant(line: str) -> bool:
    """"creatures you control have hexproof": a static grant of keywords that
    do nothing in a goldfish (goldfish.cards.keywords.NO_GOLDFISH_EFFECT)."""
    m = re.match(r"^(?:other |each other )?(?:[a-z]+ )?creatures you control (?:have|gain) ([a-z, ]+)\.?$", line)
    if not m:
        return False
    words = [w.strip() for w in re.split(r",|\band\b", m[1]) if w.strip()]
    return bool(words) and all(w in NO_GOLDFISH_EFFECT for w in words)


def why_set_aside(line: str) -> str | None:
    """Why a line has no effect in a goldfish, or None when it may."""
    why = next((w for rx, w in RULES if rx.match(line)), None)
    if why is None:
        why = _removal(line)
    if why is None and _irrelevant_grant(line):
        why = NO_TARGETS + ", and nobody blocks"
    return why


def set_aside(lines: list[str], notes: list[str]) -> tuple[list[str], set[str]]:
    """The lines a goldfish reads, and why the others were left out: each
    line that only acts on opponents is left out, with a note."""
    kept, whys = [], set()
    for line in lines:
        why = why_set_aside(line)
        if why is None:
            kept.append(line)
        else:
            whys.add(why)
            notes.append(NOTE.format(why=why, line=line[:70]))
    return kept, whys


# A sentence inside a line the readers did read ("Crackling Doom deals 2 damage
# to each opponent. Each opponent sacrifices ...").
SENTENCE_RULES = (
    (re.compile(r"^(?:each|target) opponent (?:sacrifices|exiles (?!the top))"), THEIR_BOARD),
    (re.compile(r"^(?:each|target) opponent discards "), THEIR_HAND),
    (re.compile(r"^you lose life equal to (?:its|that card's|that creature's) (?:mana value|power|toughness)$"), OWN_LIFE),
)


def unread_note(sentence: str) -> str:
    """The note for a sentence of a read line that nothing was read from:
    set aside when it only acts on opponents, otherwise not modelled."""
    why = next((w for rx, w in SENTENCE_RULES if rx.match(sentence)), None)
    if why is not None:
        return NOTE.format(why=why, line=sentence[:60])
    return f"part of it not modelled: '{sentence[:60]}'"
