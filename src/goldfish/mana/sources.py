"""Mana production profiles: what a source can make and at what cost."""

from __future__ import annotations

from dataclasses import dataclass, field

from goldfish.mana.colours import letters_of

SIMPLE, FIXED, COMPLEX = "simple", "fixed", "complex"


@dataclass(frozen=True, slots=True)
class ManaOption:
    """One way to tap a source: pay `input` generic mana and one mana of each
    colour mask in `input_pips` (a filter land's {R/W}), get these units."""

    input: int
    units: tuple[int, ...]
    input_pips: tuple[int, ...] = ()

    @property
    def paid_in(self) -> int:
        """All the mana paid in, generic and coloured."""
        return self.input + len(self.input_pips)


@dataclass(frozen=True, slots=True)
class ManaProfile:
    """Everything a permanent can do when tapped for mana.

    kind is derived:
      simple:  one unit, of any colour in simple_mask (a dual land, a dork)
      fixed:   several units at once, no choice (Sol Ring)
      complex: a choice between multi unit outputs, or a filter that needs an
               input (a Signet), resolved by enumeration in the payment search
    """

    options: tuple[ManaOption, ...]
    sacrifice: bool = False
    kind: str = field(default=SIMPLE, compare=False)
    simple_mask: int = field(default=0, compare=False)
    choices: tuple = field(default=(), compare=False)
    base_output: int = field(default=0, compare=False)
    filter_gain: int = field(default=0, compare=False)
    all_mask: int = field(default=0, compare=False)


_PROFILE_IDS: dict[ManaProfile, int] = {}
_CANONICAL: dict[ManaProfile, ManaProfile] = {}


def make_profile(options, sacrifice: bool = False) -> ManaProfile | None:
    opts = []
    for o in options:
        o = ManaOption(o.input, tuple(sorted(o.units)), o.input_pips)
        if o.units and o not in opts:
            opts.append(o)
    if not opts:
        return None
    opts.sort(key=lambda o: (o.paid_in, -len(o.units), o.units, o.input_pips))
    all_mask = 0
    for o in opts:
        for u in o.units:
            all_mask |= u
    if all(o.paid_in == 0 and len(o.units) == 1 for o in opts):
        kind, simple_mask = SIMPLE, all_mask
    elif len(opts) == 1 and opts[0].paid_in == 0:
        kind, simple_mask = FIXED, 0
    else:
        kind, simple_mask = COMPLEX, 0
    base_output = max((len(o.units) for o in opts if o.paid_in == 0), default=0)
    best_filter = max((len(o.units) - o.paid_in for o in opts if o.paid_in > 0), default=0)
    filter_gain = max(0, best_filter - base_output)
    if kind == COMPLEX:
        choices = tuple(opts)
        if any(o.paid_in > 0 for o in opts) and base_output == 0:
            choices = (None,) + choices
        elif any(o.paid_in > 0 for o in opts):
            # Keep the free options first; filters only when they help.
            choices = tuple(o for o in opts if o.paid_in == 0) + tuple(o for o in opts if o.paid_in > 0)
    else:
        choices = ()
    prof = ManaProfile(
        options=tuple(opts),
        sacrifice=sacrifice,
        kind=kind,
        simple_mask=simple_mask,
        choices=choices,
        base_output=base_output,
        filter_gain=filter_gain,
        all_mask=all_mask,
    )
    return intern_profile(prof)


def intern_profile(prof: ManaProfile) -> ManaProfile:
    existing = _CANONICAL.get(prof)
    if existing is not None:
        return existing
    _CANONICAL[prof] = prof
    # Never renumber a profile that profile_id() already numbered: that would
    # leave len() unchanged and hand the same id to the next new profile, and
    # two different sources would then share a can_cast cache key.
    _PROFILE_IDS.setdefault(prof, len(_PROFILE_IDS))
    return prof


def profile_id(prof: ManaProfile) -> int:
    """A small integer per distinct profile, unique for the life of the process."""
    pid = _PROFILE_IDS.get(prof)
    if pid is None:
        pid = _PROFILE_IDS[prof] = len(_PROFILE_IDS)
    return pid


def simple_source(mask: int, sacrifice: bool = False) -> ManaProfile:
    return make_profile([ManaOption(0, (mask,))], sacrifice=sacrifice)


def describe_profile(prof: ManaProfile | None) -> str:
    if prof is None:
        return "no mana"
    parts = []
    for o in prof.options:
        units = "".join("{" + (letters_of(u) if u.bit_count() == 1 else letters_of(u) + "*") + "}" for u in o.units)
        if prof.kind == SIMPLE and len(prof.options) > 1:
            parts.append(units)
            continue
        paid = (f"{{{o.input}}}" if o.input else "") + "".join("{" + "/".join(letters_of(p)) + "}" for p in o.input_pips)
        parts.append((f"pay {paid} for " if paid else "") + units)
    if prof.kind == SIMPLE:
        text = "one of " + letters_of(prof.simple_mask) if prof.simple_mask.bit_count() > 1 else letters_of(prof.simple_mask)
    else:
        text = " or ".join(parts)
    if prof.sacrifice:
        text += " (once, sacrificed)"
    return text
