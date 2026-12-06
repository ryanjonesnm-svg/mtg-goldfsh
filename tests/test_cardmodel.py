from conftest import CARDS
from goldfish import cards
from goldfish.cards import roles
from goldfish.mana import COMPLEX, FIXED, SIMPLE, C, U, W

BY_NAME = {r["name"]: r for r in CARDS}
WU = W | U


def model(name, identity=WU):
    return cards.build_card_model(BY_NAME[name], identity)


def test_basics_and_duals():
    isl = model("Island")
    assert isl.is_land and isl.lands[0].mana.simple_mask == U and isl.lands[0].etb == ("untapped",)
    hf = model("Hallowed Fountain")
    assert hf.lands[0].mana.simple_mask == WU and hf.lands[0].etb == ("untapped",)
    assert any("life" in n for n in hf.notes)
    assert model("Glacial Fortress").lands[0].etb == ("control_type", frozenset({"plains", "island"}))
    assert model("Seachrome Coast").lands[0].etb == ("max_other_lands", 2)
    farm = model("Irrigated Farmland")
    assert farm.lands[0].etb == ("tapped",)
    assert farm.cycling is not None and "cycling {2}" in farm.behaviour.lower()  # read, so not in the notes


def test_bounce_and_fetch():
    ch = model("Azorius Chancery").lands[0]
    assert ch.bounce and ch.etb == ("tapped",) and ch.mana.kind == FIXED
    strand = model("Flooded Strand").lands[0]
    assert strand.fetch[0].subtypes == frozenset({"plains", "island"}) and strand.fetch[1] is False
    wilds = model("Evolving Wilds").lands[0]
    assert wilds.fetch[0].basic_only and wilds.fetch[1] is True


def test_command_tower_uses_identity():
    assert model("Command Tower", identity=WU).lands[0].mana.simple_mask == WU


def test_rocks():
    sol = model("Sol Ring")
    assert sol.role == roles.MANA_ROCK and sol.mana.kind == FIXED and sol.mana.options[0].units == (C, C)
    assert model("Arcane Signet").mana.simple_mask == WU
    sig = model("Azorius Signet")
    assert sig.mana.kind == COMPLEX and sig.mana.filter_gain == 1
    tal = model("Talisman of Progress")
    assert tal.mana.kind == SIMPLE and tal.mana.simple_mask == WU | C
    assert model("Gilded Lotus").mana.kind == COMPLEX
    assert model("Lotus Petal").mana.sacrifice


def test_spells():
    dr = model("Dark Ritual")
    assert dr.role == roles.RITUAL and len(dr.ritual) == 3
    dt = model("Demonic Tutor")
    assert dt.role == roles.TUTOR and dt.effects[0].dest == "hand" and not dt.effects[0].types
    assert model("Vampiric Tutor").effects[0].dest == "top"
    cul = model("Cultivate")
    e = cul.effects[0]
    assert cul.role == roles.LAND_RAMP and e.n == 1 and e.n_hand == 1 and e.tapped and e.land.basic_only
    arena = model("Phyrexian Arena")
    assert arena.role == roles.CARD_DRAW and not arena.effects
    assert [(t.event, t.whose, [(e.kind, e.n) for e in t.effects]) for t in arena.triggers] == [
        ("upkeep", "you", [("draw", 1), ("lose_life", 1)])]
    bs = model("Brainstorm")
    assert [(e.kind, e.n) for e in bs.effects] == [("draw", 3), ("to_top", 2)]
    assert model("Exploration").effects[0].kind == "extra_land_drops"
    assert model("Divination").effects[0].n == 2


def test_removal_is_held_and_tier_2():
    sw = model("Swords to Plowshares")
    assert sw.role == roles.REMOVAL and sw.tier == 2 and sw.role in roles.HELD_ROLES
    # Counterspell first; the incidental draw does not make it card draw.
    assert model("Arcane Denial").role == roles.REMOVAL
    # A planeswalker's loyalty ability does not make it removal.
    assert model("Elspeth, Sun's Champion").role == roles.THREAT


def test_tier_1_reports_ignored_text():
    rs = model("Rhystic Study")
    assert rs.tier == 1 and "text ignored" in rs.behaviour
    assert any("something an opponent does" in n for n in rs.notes)


def test_double_faced_costs_come_from_faces():
    # SPEC gotcha: no top level mana_cost on double faced cards.
    delver = model("Delver of Secrets // Insectile Aberration")
    assert delver.cost is not None and delver.cost.pips == (U,)
    aga = model("Agadeem's Awakening // Agadeem, the Undercrypt")
    assert aga.is_mdfc_land and not aga.is_land and aga.role == roles.MDFC_LAND
    assert aga.lands[0].etb == ("untapped",)


def test_split_card_has_both_halves():
    fi = model("Fire // Ice")
    assert [s.name for s in fi.spells] == ["Fire", "Ice"]


def test_unmatched_placeholder():
    um = cards.unmatched_model("Not A Card")
    assert um.role == roles.UNMATCHED and not um.is_land and um.tier == 0
