"""Exact castability: bipartite matching of mana units to coloured pips.

The pool is a list of untapped sources (ManaProfile) plus floating mana. A
spell is castable when its coloured pips can all be matched to distinct units
that can produce them, and enough units are left over for the generic part.

Sources that offer a choice of several units (Gilded Lotus: three of one
colour) or that need an input (Signets: {1}, {T}: Add {W}{U}) are enumerated.
An input of 1 is paid from units left over after the pips are matched, so
the search checks that the activations can be ordered: it needs one leftover
unit from a non filter source (with that, activating filters in order of how
many of their own outputs are left over always leaves a unit for the next
one), and when the first matching leaves none, it tries again with each such
unit kept out of the matching. A coloured input (a filter land's {R/W}) and
each mana of a larger input (Cabal Coffers' {2}) are matched like pips, to
units from non filter sources or floating mana, so here those inputs are
never paid with another filter's output."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import product

from goldfish.mana.colours import C
from goldfish.mana.cost import Cost
from goldfish.mana.sources import FIXED, SIMPLE, ManaProfile, profile_id

MAX_COMBOS = 512

_CAST_CACHE: dict = {}
_CACHE_LIMIT = 500_000


BASE_ONLY = 1 << 12  # marks a pip that is a filter's input: only non filter units may pay it
ANY = 63  # any unit, coloured or colourless


@dataclass(slots=True)
class Unit:
    mask: int
    origin: int  # index into sources, or -1 - j for floating unit j
    base: bool  # False for filter outputs
    sacrifice: bool


@dataclass(slots=True)
class Plan:
    """A concrete payment: which units pay, and which complex options were used."""

    units: list[Unit]
    used: list[int]  # indices into units
    activated: dict[int, object]  # source index -> chosen ManaOption


def _base_units(sources, floating):
    units: list[Unit] = []
    complex_idx: list[int] = []
    for i, p in enumerate(sources):
        if p.kind == SIMPLE:
            units.append(Unit(p.simple_mask, i, True, p.sacrifice))
        elif p.kind == FIXED:
            for m in p.options[0].units:
                units.append(Unit(m, i, True, p.sacrifice))
        else:
            complex_idx.append(i)
    for j, m in enumerate(floating):
        units.append(Unit(m, -1 - j, True, False))
    return units, complex_idx


def potential_mana(sources, floating=()) -> int:
    """The most mana this pool can produce, counting filter gains."""
    base = len(floating)
    gain = 0
    for p in sources:
        if p.kind == SIMPLE:
            base += 1
        elif p.kind == FIXED:
            base += len(p.options[0].units)
        else:
            base += p.base_output
            gain += p.filter_gain
    return base + (gain if base > 0 else 0)


def colours_available(sources, floating=()) -> int:
    m = 0
    for p in sources:
        m |= p.all_mask
    for f in floating:
        m |= f
    return m


def _unit_order(units: list[Unit]) -> list[int]:
    # Narrow units first so wide (flexible) units stay free for later pips.
    return sorted(range(len(units)), key=lambda i: (units[i].sacrifice, units[i].mask.bit_count(), units[i].mask != C, i))


def _match(pips, units, order, excluded=-1):
    owner = [-1] * len(units)

    def augment(pi, seen):
        pm = pips[pi]
        base_only = pm & BASE_ONLY
        for ui in order:
            if ui == excluded or seen[ui] or not (units[ui].mask & pm) or (base_only and not units[ui].base):
                continue
            seen[ui] = True
            if owner[ui] == -1 or augment(owner[ui], seen):
                owner[ui] = pi
                return True
        return False

    for pi in range(len(pips)):
        if not augment(pi, [False] * len(units)):
            return None
    return owner


def _combos(sources, complex_idx):
    lists = [sources[i].choices for i in complex_idx]
    count = 1
    for lst in lists:
        count *= len(lst)
    if count > MAX_COMBOS:
        # Very large boards of choice sources: keep each source's first choice
        # plus one variation at a time. Recorded as a limitation in the README.
        base = [lst[0] for lst in lists]
        yield tuple(base)
        for k, lst in enumerate(lists):
            for alt in lst[1:]:
                combo = list(base)
                combo[k] = alt
                yield tuple(combo)
        return
    combos = list(product(*lists))
    # Fewest filter activations first, so we never pay into a filter needlessly.
    combos.sort(key=lambda cb: sum(1 for o in cb if o is not None and o.paid_in > 0))
    yield from combos


def _search(cost: Cost, reduction: int, sources, floating, want_plan: bool):
    generic = max(0, cost.generic - reduction) + cost.x
    min_needed = generic + len(cost.pips) + len(cost.twobrid)
    if potential_mana(sources, floating) < min_needed:
        return None
    have = colours_available(sources, floating)
    for p in cost.pips:
        if not (p & have):
            return None

    base_units, complex_idx = _base_units(sources, floating)
    twobrid_variants = list(product((True, False), repeat=len(cost.twobrid)))

    for combo in _combos(sources, complex_idx):
        units = list(base_units)
        inputs = 0
        input_pips: list[int] = []
        activated = {}
        for src, opt in zip(complex_idx, combo):
            if opt is None:
                continue
            activated[src] = opt
            input_pips.extend(p | BASE_ONLY for p in opt.input_pips)
            if opt.input > 1:  # Cabal Coffers' {2}: paid like pips, by non filter units
                input_pips.extend([ANY | BASE_ONLY] * opt.input)
            else:
                inputs += opt.input
            for m in opt.units:
                units.append(Unit(m, src, opt.paid_in == 0, sources[src].sacrifice))
        order = _unit_order(units)
        for variant in twobrid_variants:
            pips = list(cost.pips) + input_pips
            gen = generic + inputs
            for as_pip, mask in zip(variant, cost.twobrid):
                if as_pip:
                    pips.append(mask)
                else:
                    gen += 2
            pips.sort(key=lambda m: (m & ~BASE_ONLY).bit_count())
            if len(pips) + gen > len(units):
                continue
            owner = _match(pips, units, order)
            if owner is None:
                continue
            if inputs > 0 and not any(owner[i] == -1 and units[i].base for i in range(len(units))):
                owner = None
                tried = set()
                for i in order:
                    u = units[i]
                    if not u.base or (u.mask, u.sacrifice) in tried:
                        continue
                    tried.add((u.mask, u.sacrifice))
                    owner = _match(pips, units, order, excluded=i)
                    if owner is not None:
                        break
                if owner is None:
                    continue
            if not want_plan:
                return True
            used = [i for i in range(len(units)) if owner[i] != -1]
            free = [i for i in order if owner[i] == -1]
            # Floating mana first (it empties anyway), then narrow units.
            free.sort(key=lambda i: (units[i].origin >= 0, units[i].sacrifice, units[i].mask.bit_count(), units[i].mask != C))
            if inputs > 0:
                first_base = next(i for i in free if units[i].base)
                free.remove(first_base)
                used.append(first_base)
                gen -= 1
            used.extend(free[:gen])
            return Plan(units=units, used=used, activated=activated)
    return None


def _key(cost, reduction, sources, floating):
    return (cost, reduction, tuple(sorted(profile_id(p) for p in sources)), tuple(sorted(floating)))


def can_cast(cost: Cost | None, sources, floating=(), reduction: int = 0) -> bool:
    if cost is None:
        return False
    key = _key(cost, reduction, sources, floating)
    hit = _CAST_CACHE.get(key)
    if hit is not None:
        return hit
    ok = _search(cost, reduction, sources, floating, want_plan=False) is True
    if len(_CAST_CACHE) > _CACHE_LIMIT:
        _CAST_CACHE.clear()
    _CAST_CACHE[key] = ok
    return ok


def plan_payment(cost: Cost, sources, floating=(), reduction: int = 0) -> Plan | None:
    if cost is None:
        return None
    res = _search(cost, reduction, sources, floating, want_plan=True)
    return res if isinstance(res, Plan) else None


def apply_plan(plan: Plan, sources: list[ManaProfile], floating: list[int]):
    """Work out the pool left after paying.

    Returns (tapped_source_indices, sacrificed_source_indices, new_floating).
    Units from a tapped source that were not spent float for the rest of the
    main phase.
    """
    used = set(plan.used)
    touched: set[int] = set()
    spent_float: set[int] = set()
    for i in used:
        o = plan.units[i].origin
        if o >= 0:
            touched.add(o)
        else:
            spent_float.add(-1 - o)
    # A filter that was activated is tapped even if all its outputs went to inputs.
    touched.update(src for src, opt in plan.activated.items() if opt.paid_in > 0)
    new_floating = [m for j, m in enumerate(floating) if j not in spent_float]
    for i, u in enumerate(plan.units):
        if u.origin >= 0 and u.origin in touched and i not in used:
            # Units of a source we did not touch are not in the pool; only
            # leftovers from a touched source float.
            new_floating.append(u.mask)
    # Complex sources that were "chosen" but whose units all went unused are
    # not in `touched`, so they stay untapped and their units do not float.
    tapped = sorted(touched)
    sacrificed = [s for s in tapped if sources[s].sacrifice]
    return tapped, sacrificed, new_floating
