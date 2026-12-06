"""Synthetic Scryfall records shaped like the real oracle_cards data (no network)."""

from __future__ import annotations

import pytest

from goldfish.config import Settings
from goldfish.data.scryfall import CardIndex
from goldfish.deck import build_deck

EM = "\u2014"


def rec(name, type_line, mana_cost="", oracle="", cmc=0.0, colors=(), identity=(), produced=None, layout="normal", faces=None, legal="legal",
        pt=None, keywords=()):
    r = {
        "name": name,
        "layout": layout,
        "type_line": type_line,
        "cmc": float(cmc),
        "color_identity": list(identity),
        "legal_commander": legal,
        "keywords": list(keywords),
    }
    if pt is not None:
        r["power"], r["toughness"] = (str(x) for x in pt)
    if faces is None:
        r["mana_cost"] = mana_cost
        r["oracle_text"] = oracle
        r["colors"] = list(colors)
    else:
        r["card_faces"] = faces
    if produced is not None:
        r["produced_mana"] = list(produced)
    return r


CARDS = [
    rec("Plains", f"Basic Land {EM} Plains", oracle="({T}: Add {W}.)", identity="W", produced="W"),
    rec("Island", f"Basic Land {EM} Island", oracle="({T}: Add {U}.)", identity="U", produced="U"),
    rec("Swamp", f"Basic Land {EM} Swamp", oracle="({T}: Add {B}.)", identity="B", produced="B"),
    rec("Wastes", "Basic Land", oracle="{T}: Add {C}.", produced="C"),
    rec("Hallowed Fountain", f"Land {EM} Plains Island", oracle="({T}: Add {W} or {U}.)\nAs this land enters, you may pay 2 life. If you don't, it enters tapped.", identity="UW", produced="UW"),
    rec("Glacial Fortress", "Land", oracle="This land enters tapped unless you control a Plains or an Island.\n{T}: Add {W} or {U}.", identity="UW", produced="UW"),
    rec("Seachrome Coast", "Land", oracle="This land enters tapped unless you control two or fewer other lands.\n{T}: Add {W} or {U}.", identity="UW", produced="UW"),
    rec("Irrigated Farmland", f"Land {EM} Plains Island", oracle="({T}: Add {W} or {U}.)\nThis land enters tapped.\nCycling {2} ({2}, Discard this card: Draw a card.)", identity="UW", produced="UW"),
    rec("Azorius Chancery", "Land", oracle="This land enters tapped.\nWhen this land enters, return a land you control to its owner's hand.\n{T}: Add {W}{U}.", identity="UW", produced="UW"),
    rec("Flooded Strand", "Land", oracle="{T}, Pay 1 life, Sacrifice this land: Search your library for a Plains or Island card, put it onto the battlefield, then shuffle."),
    rec("Evolving Wilds", "Land", oracle="{T}, Sacrifice this land: Search your library for a basic land card, put it onto the battlefield tapped, then shuffle."),
    rec("Command Tower", "Land", oracle="{T}: Add one mana of any color in your commander's color identity.", produced="BGRUW"),
    rec("Sol Ring", "Artifact", "{1}", "{T}: Add {C}{C}.", 1, produced="C"),
    rec("Arcane Signet", "Artifact", "{2}", "{T}: Add one mana of any color in your commander's color identity.", 2, produced="BGRUW"),
    rec("Azorius Signet", "Artifact", "{2}", "{1}, {T}: Add {W}{U}.", 2, identity="UW", produced="UW"),
    rec("Talisman of Progress", "Artifact", "{2}", "{T}: Add {C}.\n{T}: Add {W} or {U}. This artifact deals 1 damage to you.", 2, identity="UW", produced="CUW"),
    rec("Gilded Lotus", "Artifact", "{5}", "{T}: Add three mana of any one color.", 5, produced="BGRUW"),
    rec("Lotus Petal", "Artifact", "{0}", "{T}, Sacrifice this artifact: Add one mana of any color.", 0, produced="BGRUW"),
    rec("Dark Ritual", "Instant", "{B}", "Add {B}{B}{B}.", 1, "B", "B", produced="B"),
    rec("Demonic Tutor", "Sorcery", "{1}{B}", "Search your library for a card, put that card into your hand, then shuffle.", 2, "B", "B"),
    rec("Vampiric Tutor", "Instant", "{B}", "Search your library for a card, then shuffle and put that card on top. You lose 2 life.", 1, "B", "B"),
    rec("Cultivate", "Sorcery", "{2}{G}", "Search your library for up to two basic land cards, reveal those cards, put one onto the battlefield tapped and the other into your hand, then shuffle.", 3, "G", "G"),
    rec("Phyrexian Arena", "Enchantment", "{1}{B}{B}", "At the beginning of your upkeep, you draw a card and lose 1 life.", 3, "B", "B"),
    rec("Rhystic Study", "Enchantment", "{2}{U}", "Whenever an opponent casts a spell, you may draw a card unless that player pays {1}.", 3, "U", "U"),
    rec("Swords to Plowshares", "Instant", "{W}", "Exile target creature. Its controller gains life equal to its power.", 1, "W", "W"),
    rec("Arcane Denial", "Instant", "{1}{U}", "Counter target spell. Its controller may draw up to two cards at the beginning of the next turn's upkeep.\nYou draw a card at the beginning of the next turn's upkeep.", 2, "U", "U"),
    rec("Elspeth, Sun's Champion", f"Legendary Planeswalker {EM} Elspeth", "{4}{W}{W}", "+1: Create three 1/1 white Soldier creature tokens.\n−3: Destroy all creatures with power 4 or greater.", 6, "W", "W"),
    rec("Brainstorm", "Instant", "{U}", "Draw three cards, then put two cards from your hand on top of your library in any order.", 1, "U", "U"),
    rec("Exploration", "Enchantment", "{G}", "You may play an additional land on each of your turns.", 1, "G", "G"),
    rec("Divination", "Sorcery", "{2}{U}", "Draw two cards.", 3, "U", "U"),
    rec("Relentless Rats", f"Creature {EM} Rat", "{1}{B}{B}", "Relentless Rats gets +1/+1 for each other creature you control named Relentless Rats.\nA deck can have any number of cards named Relentless Rats.", 3, "B", "B", pt=(2, 2)),
    rec("Mana Crypt", "Artifact", "{0}", "At the beginning of your upkeep, flip a coin. If you lose the flip, this artifact deals 3 damage to you.\n{T}: Add {C}{C}.", 0, legal="banned", produced="C"),
    rec("Blue Commander", f"Legendary Creature {EM} Wizard", "{U}", "Flying", 1, "U", "U", pt=(1, 1), keywords=["Flying"]),
    rec("Azorius Boss", f"Legendary Creature {EM} Human Advisor", "{2}{W}{U}", "Vigilance", 4, "WU", "UW", pt=(3, 3), keywords=["Vigilance"]),
    rec("Colourless Boss", f"Legendary Artifact Creature {EM} Golem", "{1}", "", 1, pt=(1, 1)),
    rec("Bear", f"Creature {EM} Bear", "{1}", "", 1, pt=(2, 2)),
    rec("Grizzly Bears", f"Creature {EM} Bear", "{1}{G}", "", 2, "G", "G", pt=(2, 2)),
    rec("Fire // Ice", "Instant // Instant", "{1}{R} // {1}{U}", layout="split", cmc=4, colors="RU", identity="RU",
        faces=[{"name": "Fire", "mana_cost": "{1}{R}", "type_line": "Instant", "oracle_text": "Fire deals 2 damage divided as you choose among one or two targets."},
               {"name": "Ice", "mana_cost": "{1}{U}", "type_line": "Instant", "oracle_text": "Tap target permanent.\nDraw a card."}]),
    rec("Agadeem's Awakening // Agadeem, the Undercrypt", "Sorcery // Land", layout="modal_dfc", cmc=3, identity="B", produced="B",
        faces=[{"name": "Agadeem's Awakening", "mana_cost": "{X}{B}{B}{B}", "type_line": "Sorcery", "oracle_text": "Return from your graveyard to the battlefield any number of target creature cards that each have a different mana value X or less.", "colors": ["B"]},
               {"name": "Agadeem, the Undercrypt", "mana_cost": "", "type_line": "Land", "oracle_text": "As this land enters, you may pay 3 life. If you don't, it enters tapped.\n{T}: Add {B}.", "colors": []}]),
    rec("Delver of Secrets // Insectile Aberration", f"Creature {EM} Human Wizard // Creature {EM} Human Insect", layout="transform", cmc=1, identity="U",
        faces=[{"name": "Delver of Secrets", "mana_cost": "{U}", "type_line": f"Creature {EM} Human Wizard", "oracle_text": "At the beginning of your upkeep, look at the top card of your library.", "colors": ["U"], "power": "1", "toughness": "1"},
               {"name": "Insectile Aberration", "mana_cost": "", "type_line": f"Creature {EM} Human Insect", "oracle_text": "Flying", "colors": ["U"], "power": "3", "toughness": "2"}]),
]


@pytest.fixture(scope="session")
def index():
    return CardIndex(CARDS)


@pytest.fixture
def make_deck(index):
    def _make(lines: list[str], commander: list[str] | None = None, **kw):
        return build_deck("\n".join(lines), index, name="test", commander_names=commander, **kw)

    return _make


def settings(**kw) -> Settings:
    s = Settings(seed=kw.pop("seed", 7), iterations=kw.pop("iterations", 200))
    for k, v in kw.items():
        setattr(s, k, v)
    return s
