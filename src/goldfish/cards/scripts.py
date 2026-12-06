"""Tier 3: per card scripts written by the user.

A script is a Python file in a scripts directory. It names its card and may
define any of these:

    CARD = "Grand Arbiter Augustin IV"      # required, exact Scryfall name
    DESCRIPTION = "W and U spells cost 1 less"  # shown in the tier table
    ROLE = "payoff"                          # cast priority: see goldfish/cards/roles.py
    KEEP_TIER2 = False                       # True keeps parsed Tier 2 effects too
    MANA = [["W"], ["U"]]                    # tap options: here "W or U"
                                             # [["C", "C"]] is Sol Ring, "WUBRG" is any colour
    ETB_TAPPED = False

    def on_resolve(game, cid): ...           # when the spell resolves or the permanent enters
    def on_upkeep(game, cid): ...            # each of your upkeeps while on the battlefield

`game` is the engine's Game object. The supported surface is listed in
Game's "Script API" section (draw, add_cost_reduction, search_library, ...)."""

from __future__ import annotations

import importlib.util
from dataclasses import dataclass
from pathlib import Path

from goldfish.cards.model import CardModel
from goldfish.cards.roles import HELD_ROLES, OTHER, THREAT
from goldfish.data.scryfall import normalise_name
from goldfish.mana.colours import mask_of
from goldfish.mana.sources import ManaOption, make_profile

_MODULES: dict[str, object] = {}


@dataclass
class ScriptInfo:
    card: str
    path: str
    description: str


def load_module(path: str):
    mod = _MODULES.get(path)
    if mod is None:
        spec = importlib.util.spec_from_file_location(f"goldfish_card_script_{len(_MODULES)}", path)
        if spec is None or spec.loader is None:
            raise ImportError(f"cannot load card script {path}")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _MODULES[path] = mod
    return mod


def discover(directory) -> list[ScriptInfo]:
    out: list[ScriptInfo] = []
    d = Path(directory)
    if not d.is_dir():
        return out
    for path in sorted(d.glob("*.py")):
        if path.name.startswith("_"):
            continue
        mod = load_module(str(path.resolve()))
        card = getattr(mod, "CARD", None)
        if not card:
            raise ValueError(f"card script {path} does not define CARD")
        out.append(ScriptInfo(card, str(path.resolve()), getattr(mod, "DESCRIPTION", "scripted")))
    return out


def apply_scripts(deck, scripts: list[ScriptInfo]) -> list[str]:
    """Attach scripts to matching cards. Returns messages for scripts not used."""
    unused: list[str] = []
    by_norm = {normalise_name(c.name): c for c in deck.cards}
    for info in scripts:
        card: CardModel | None = by_norm.get(normalise_name(info.card))
        if card is None:
            unused.append(f"script {Path(info.path).name} targets '{info.card}', which is not in this deck")
            continue
        if card.is_land or card.is_mdfc_land:
            raise ValueError(f"script {info.path}: land scripts are not supported in v1")
        mod = load_module(info.path)
        keep = bool(getattr(mod, "KEEP_TIER2", False))
        tier2 = card.behaviour
        card.script = info.path
        card.tier = 3
        if not keep:
            card.effects = ()
            card.ritual = ()
            card.mana = None
            card.etb_tapped = False
            card.role = THREAT if card.creature or "planeswalker" in card.types else OTHER
        mana = getattr(mod, "MANA", None)
        if mana is not None:
            card.mana = make_profile([ManaOption(0, tuple(mask_of(u) for u in opt)) for opt in mana])
        if hasattr(mod, "ETB_TAPPED"):
            card.etb_tapped = bool(mod.ETB_TAPPED)
        role = getattr(mod, "ROLE", None)
        if role:
            card.role = role
        if card.role in HELD_ROLES:
            card.notes.append(f"script role '{card.role}' means the card is never cast")
        card.behaviour = f"SCRIPT {Path(info.path).name}: {info.description}" + (f" (plus Tier 2: {tier2})" if keep else "")
        card.notes.append(f"Tier 2 classification replaced by script (was: {tier2})" if not keep else "Tier 2 effects kept alongside script")
    return unused
