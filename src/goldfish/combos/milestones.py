"""Two-card combos as milestones the simulation measures."""

from __future__ import annotations

from goldfish.combos.prerequisites import Reading, match_piece, read_prerequisites, read_state
from goldfish.config.combo import ComboDetail, ComboPiece
from goldfish.config.milestones import Milestone
from goldfish.data.spellbook import Combo

MAX_COMBO_MILESTONES = 10  # combos simulated per check; the rest are listed


def combo_milestones(combos: list[Combo], taken_ids: set[str], opponents: int) -> tuple[list[Milestone], list[str]]:
    """Milestones for the combos that matter to the bracket estimate: every
    combo that wins against this many opponents (for the speed measure) and
    every infinite combo (for bracket 3's early-game rule), in the order
    find() gives, at most MAX_COMBO_MILESTONES. Returns the milestones and the
    ids of the relevant combos left out."""
    out: list[Milestone] = []
    skipped: list[str] = []
    for combo in combos:
        if not (combo.infinite or combo.wins(opponents)):
            continue
        mid = f"combo_{combo.id}"
        if mid in taken_ids:
            continue
        if len(out) >= MAX_COMBO_MILESTONES:
            skipped.append(combo.id)
            continue
        out.append(combo_milestone(combo, opponents))
    return out, skipped


def combo_milestone(combo: Combo, opponents: int) -> Milestone:
    detail = combo_detail(combo)
    return Milestone(
        id=f"combo_{combo.id}", label="Combo: " + " + ".join(combo.cards), type="combo", cards=list(combo.cards),
        win=combo.wins(opponents), auto=True, mana_needed=combo.mana_needed, hand_pieces=held_pieces(detail),
        url=combo.url, combo=detail,
    )


def combo_detail(combo: Combo) -> ComboDetail:
    """The pieces with their zones and states, and the prerequisites read into
    requirements (see goldfish.combos.prerequisites)."""
    names = list(combo.cards)
    reading = Reading()
    pieces = []
    for p in combo.pieces:
        exiled_by = ""
        state = p.battlefield_state
        if p.battlefield_state:
            reading.add(read_state(p.name, p.battlefield_state))
        if p.exile_state:
            state = state or p.exile_state
            by = p.exile_state[len("exiled by "):] if p.exile_state.lower().startswith("exiled by ") else ""
            exiled_by = match_piece(by, [n for n in names if n != p.name]) or ""
            if not exiled_by:
                reading.unmodelled.append(f"{p.name}: in exile {p.exile_state}")
        if p.must_be_commander:
            state = (state + "; " if state else "") + "must be your commander"
        pieces.append(ComboPiece(p.name, p.zones or "BH", state, exiled_by))
    for text in (combo.easy_prerequisites, combo.notable_prerequisites):
        reading.add(read_prerequisites(text, names))
    return ComboDetail(infinite=combo.infinite, pieces=pieces, requirements=reading.requirements,
                       assumed=reading.assumed, unmodelled=reading.unmodelled)


def held_pieces(detail: ComboDetail) -> list[str]:
    """Pieces a player keeps in hand until the combo can go off: those used
    from hand rather than the battlefield, and those that exile another piece
    from hand as they enter (Isochron Scepter waits for Dramatic Reversal).
    A piece used from the graveyard is cast as usual, which is how it gets there."""
    exilers = {p.exiled_by for p in detail.pieces if p.exiled_by}
    return [p.name for p in detail.pieces if ("H" in p.zones and "B" not in p.zones) or p.name in exilers]
