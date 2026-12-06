"""Counter statics: replacements that put more counters (Hardened Scales,
Doubling Season, Branching Evolution, Winding Constrictor), more +1/+1
counters on creatures as they enter (Metallic Mimic, Renata), riot given to
other creatures (Rhythm of the Wild), and other kinds of counters a
permanent enters with ("enters with three wish counters on it").

The player who controls the replacements picks their order, so the engine
adds first and doubles after: Hardened Scales and Doubling Season turn one
counter into four. Counters a player gets (energy, experience, poison) are
noted and not changed by these."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from goldfish.cards.text import count_word, singular

REPLACE_RE = re.compile(
    r"^if (?:an effect would put one or more (?P<c1>\+1/\+1 )?counters on|one or more (?P<c2>\+1/\+1 )?counters would be put on|"
    r"you would put one or more (?P<c3>\+1/\+1 )?counters on) (?:a |an )?(?P<what>[a-z ,]+?)(?: you control)?(?: or on yourself)?, "
    r"(?:it puts |put )?(?P<k>twice|that many plus one)\b.* instead$")
PLAYER_RE = re.compile(r"^if you would get one or more counters")
ENTRY_RE = re.compile(
    r"^(?:each )?(?P<other>other )?(?P<what>[a-z\- ]+?) you control(?P<chosen> of the chosen type)? enters? with "
    r"(?P<n>an|one|two|three) additional \+1/\+1 counters? on (?:it|them)(?: for each (?P<each>[a-z]+) you already control)?$")
RIOT_RE = re.compile(r"^(?P<other>other )?(?P<what>[a-z\- ]+?) you control have riot$")
ENTERS_NAMED_RE = re.compile(r"^cardname enters with (?P<n>an?|\w+) (?P<kind>[a-z]+) counters? on it"
                             r"(?P<kicked> for each time it was kicked)?$")
NUMBERS = {"an": 1, "one": 1, "two": 2, "three": 3}


@dataclass(frozen=True)
class CounterReplacement:
    """More counters each time counters are put on a permanent of yours.

    times: 2 for "twice that many"; plus: 1 for "that many plus one";
    counter: "+1/+1" when only those count (empty: any kind); types: what
    they go on (empty: any permanent); another: not this permanent."""

    times: int = 1
    plus: int = 0
    counter: str = ""
    types: frozenset[str] = frozenset()
    another: bool = False

    def describe(self) -> str:
        what = f"{self.counter} counters" if self.counter else "counters"
        what_on = " or ".join(sorted(self.types)) or "permanent"
        on = ("another " if self.another else "an " if what_on[0] in "aeiou" else "a ") + what_on + " you control"
        how = "twice as many" if self.times == 2 else f"{self.plus} more"
        return f"{what} put on {on}: {how}"


@dataclass(frozen=True)
class EntryCounters:
    """Creatures you control that fit enter with n more +1/+1 counters.

    types: their creature types (empty: any creature); exclude ("non-Human");
    chosen: of the chosen creature type; nontoken; another: not this one;
    each: n for each permanent of this type you already control (Giada)."""

    n: int = 1
    types: frozenset[str] = frozenset()
    exclude: frozenset[str] = frozenset()
    chosen: bool = False
    nontoken: bool = False
    another: bool = True
    each: str = ""

    def describe(self) -> str:
        words = (["other"] if self.another else []) + (["nontoken"] if self.nontoken else []) + [
            f"non-{x}" for x in sorted(self.exclude)] + [" or ".join(sorted(self.types)) or "creature"]
        whose = " ".join(words) + "s you control" + (" of the chosen type" if self.chosen else "")
        more = f"{self.n} more +1/+1 counter" + ("s" if self.n > 1 else "") + (f" for each {self.each} already there" if self.each else "")
        return f"{whose} enter with {more}"


@dataclass(frozen=True)
class RiotGrant:
    """Creatures you control that fit have riot (Rhythm of the Wild)."""

    types: frozenset[str] = frozenset()
    nontoken: bool = False
    another: bool = False

    def describe(self) -> str:
        words = (["other"] if self.another else []) + (["nontoken"] if self.nontoken else []) + [
            " or ".join(sorted(self.types)) or "creature"]
        return " ".join(words) + "s you control have riot"


@dataclass
class CounterStatics:
    """What read_counter_statics finds. etb_named: (kind, how many) of each
    kind of counter other than +1/+1 and loyalty it enters with."""

    replacements: tuple[CounterReplacement, ...] = ()
    entry: tuple[EntryCounters, ...] = ()
    riot: tuple[RiotGrant, ...] = ()
    etb_named: tuple[tuple[str, int], ...] = ()
    used: set[int] = field(default_factory=set)


def _nouns(what: str) -> list[str]:
    return [singular(w) for w in re.split(r",? or |, ", what) if w.strip()]


def _creature_words(what: str) -> tuple[frozenset[str], frozenset[str], bool]:
    """(types, excluded types, nontoken) of "nontoken creatures",
    "non-human creature", "angel"."""
    types, exclude, nontoken = set(), set(), False
    for w in what.split():
        w = singular(w)
        if w == "nontoken":
            nontoken = True
        elif w.startswith("non-"):
            exclude.add(w[4:])
        elif w != "creature":
            types.add(w)
    return frozenset(types), frozenset(exclude), nontoken


def read_counter_statics(lines: list[str], notes: list[str]) -> CounterStatics:
    reps: list[CounterReplacement] = []
    entry: list[EntryCounters] = []
    riot: list[RiotGrant] = []
    named: list[tuple[str, int]] = []
    used: set[int] = set()
    for i, line in enumerate(lines):
        s = line.rstrip(".")
        if m := REPLACE_RE.match(s):
            nouns = set(_nouns(m["what"].removeprefix("another ")))
            counter = "+1/+1" if m["c1"] or m["c2"] or m["c3"] else ""
            twice = m["k"] == "twice"
            reps.append(CounterReplacement(times=2 if twice else 1, plus=0 if twice else 1, counter=counter,
                                           types=frozenset(nouns - {"permanent", "player"}),
                                           another=m["what"].startswith("another ")))
            used.add(i)
            if "player" in nouns or "or on yourself" in s:
                notes.append("counters a player gets are not changed by it")
        elif PLAYER_RE.match(s):
            notes.append(f"counters you get (energy, experience) not modelled: '{s[:60]}'")
            used.add(i)
        elif m := ENTRY_RE.match(s):
            types, exclude, nontoken = _creature_words(m["what"])
            entry.append(EntryCounters(NUMBERS[m["n"]], types, exclude, bool(m["chosen"]), nontoken, bool(m["other"]),
                                       singular(m["each"]) if m["each"] else ""))
            used.add(i)
        elif m := RIOT_RE.match(s):
            types, _exclude, nontoken = _creature_words(m["what"])
            riot.append(RiotGrant(types, nontoken, bool(m["other"])))
            used.add(i)
        elif (m := ENTERS_NAMED_RE.match(s)) and m["kind"] != "loyalty" and (n := count_word(m["n"])):
            named.append((m["kind"], -1 if m["kicked"] else n))  # -1: one for each kick, the X paid
            used.add(i)
    return CounterStatics(tuple(reps), tuple(entry), tuple(riot), tuple(named), used)
