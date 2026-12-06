"""Exact castability (SPEC section 4): bipartite matching, never a count of sources."""

from __future__ import annotations

from goldfish.mana import (
    WUBRG,
    B,
    C,
    ManaOption,
    U,
    W,
    make_profile,
    parse_cost,
    profile_id,
    simple_source,
    sources,
)
from goldfish.mana.payment import apply_plan, can_cast, plan_payment, potential_mana

PLAINS = simple_source(W)
ISLAND = simple_source(U)
SWAMP = simple_source(B)
WASTES = simple_source(C)
DUAL_WU = simple_source(W | U)
SOL_RING = make_profile([ManaOption(0, (C, C))])
SIGNET_WU = make_profile([ManaOption(1, (W, U))])
GILDED = make_profile([ManaOption(0, (b, b, b)) for b in (W, U, B, 8, 16)])
PETAL = simple_source(WUBRG, sacrifice=True)


def cost(s):
    return parse_cost(s)


def test_parse_cost():
    c = cost("{2}{W}{U}")
    assert c.generic == 2 and sorted(c.pips) == sorted([W, U]) and c.min_total == 4
    assert cost("{W/U}{W/U}").pips == (W | U, W | U)
    assert cost("{2/W}").twobrid == (W,)
    assert cost("{X}{R}").x == 1 and cost("{X}{R}").min_total == 2
    assert cost("{W/P}").phyrexian == 1 and cost("{W/P}").min_total == 0
    assert cost("{C}").pips == (C,)
    assert cost("") is None and cost(None) is None
    assert cost("{0}").min_total == 0


def test_wu_not_castable_off_two_plains():
    assert not can_cast(cost("{W}{U}"), [PLAINS, PLAINS])
    assert can_cast(cost("{W}{U}"), [PLAINS, ISLAND])


def test_dual_pays_only_one_pip():
    # Counting sources says: a W source, a U source, two mana. Wrong.
    assert not can_cast(cost("{W}{U}"), [DUAL_WU, WASTES])
    assert can_cast(cost("{W}{U}"), [DUAL_WU, DUAL_WU])
    assert can_cast(cost("{W}{U}{U}"), [DUAL_WU, DUAL_WU, PLAINS])
    assert not can_cast(cost("{U}{U}{U}"), [DUAL_WU, DUAL_WU, PLAINS])
    assert not can_cast(cost("{W}{W}{U}{U}"), [DUAL_WU, DUAL_WU, PLAINS, WASTES])


def test_matching_needs_augmenting_paths():
    # Greedy would give the dual to W and strand the U pip.
    assert can_cast(cost("{W}{U}"), [DUAL_WU, PLAINS])
    assert can_cast(cost("{U}{W}"), [PLAINS, DUAL_WU])


def test_generic_paid_from_leftovers():
    assert can_cast(cost("{3}{W}"), [PLAINS, ISLAND, SWAMP, WASTES])
    assert not can_cast(cost("{3}{W}"), [ISLAND, ISLAND, SWAMP, WASTES])
    assert not can_cast(cost("{4}{W}"), [PLAINS, ISLAND, SWAMP, WASTES])


def test_colourless_pip_needs_colourless_mana():
    assert not can_cast(cost("{C}"), [ISLAND])
    assert can_cast(cost("{C}"), [WASTES])
    assert can_cast(cost("{C}{C}"), [SOL_RING])


def test_signet_filters_exactly():
    # Plains pays the signet, which gives W and U: one W only.
    assert not can_cast(cost("{W}{W}"), [PLAINS, SIGNET_WU])
    assert can_cast(cost("{W}{U}"), [PLAINS, SIGNET_WU])
    assert can_cast(cost("{U}{U}"), [ISLAND, SIGNET_WU]) is False
    assert can_cast(cost("{W}{U}"), [SWAMP, SIGNET_WU])
    # A signet with nothing to pay it makes nothing.
    assert not can_cast(cost("{1}"), [SIGNET_WU])
    assert not can_cast(cost("{1}"), [SIGNET_WU, SIGNET_WU])
    # Plains -> signet A -> signet B: W, W, U in total.
    assert can_cast(cost("{W}{W}{U}"), [PLAINS, SIGNET_WU, SIGNET_WU])
    assert not can_cast(cost("{W}{W}{W}"), [PLAINS, SIGNET_WU, SIGNET_WU])
    assert potential_mana([PLAINS, SIGNET_WU]) == 2
    assert potential_mana([SIGNET_WU]) == 0


def test_gilded_lotus_is_one_colour():
    assert not can_cast(cost("{W}{U}"), [GILDED])
    assert can_cast(cost("{W}{W}{W}"), [GILDED])
    assert can_cast(cost("{3}"), [GILDED])
    assert can_cast(cost("{W}{U}{1}{1}"), [GILDED, ISLAND])


def test_hybrid_and_twobrid():
    assert can_cast(cost("{W/U}{W/U}"), [PLAINS, ISLAND])
    assert not can_cast(cost("{W/U}{W/U}"), [PLAINS, SWAMP])
    assert can_cast(cost("{2/W}"), [ISLAND, ISLAND])
    assert can_cast(cost("{2/W}"), [PLAINS])
    assert not can_cast(cost("{2/W}"), [ISLAND])


def test_cost_reduction_only_generic():
    assert can_cast(cost("{2}{W}{U}"), [PLAINS, ISLAND], reduction=2)
    assert not can_cast(cost("{2}{W}{U}"), [PLAINS, PLAINS], reduction=4)


def test_floating_mana_and_leftovers():
    plan = plan_payment(cost("{1}"), [SOL_RING], [])
    tapped, sacrificed, floating = apply_plan(plan, [SOL_RING], [])
    assert tapped == [0] and sacrificed == [] and floating == [C]
    assert can_cast(cost("{1}"), [], floating)


def test_payment_prefers_narrow_and_spares_sacrifice():
    srcs = [PETAL, PLAINS, DUAL_WU]
    plan = plan_payment(cost("{1}{W}"), srcs, [])
    tapped, sacrificed, _ = apply_plan(plan, srcs, [])
    assert sacrificed == []  # Petal only when needed
    assert sorted(tapped) == [1, 2]


def test_signet_payment_taps_the_signet():
    srcs = [PLAINS, SIGNET_WU]
    plan = plan_payment(cost("{W}{U}"), srcs, [])
    tapped, _, floating = apply_plan(plan, srcs, [])
    assert sorted(tapped) == [0, 1] and floating == []


def test_profile_ids_stay_unique_when_numbered_before_interning():
    # A worker process unpickles profiles it never interned; profile_id numbers
    # them first. Interning an equal profile later must not renumber it, or the
    # next new profile would get the same id and share can_cast cache entries.
    a = make_profile([ManaOption(0, (W | B | 8,))])
    sources._CANONICAL.pop(a)
    ida = profile_id(a)
    make_profile([ManaOption(0, (W | B | 8,))])
    b = make_profile([ManaOption(0, (U | 16 | 8,))])
    assert profile_id(a) == ida
    assert profile_id(b) != ida
