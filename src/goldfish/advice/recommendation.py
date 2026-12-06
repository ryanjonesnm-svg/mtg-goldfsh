"""One recommendation, in the shape every goal's advice uses."""

from __future__ import annotations

# What a recommendation rests on.
BASES = {
    "rule": "Wizards' bracket rules",
    "measured": "measured: played over the same shuffles as your list, with 95% intervals",
    "check": "the deck check's own findings and experiments",
    "not simulated": "a suggestion the tool did not play",
}
KINDS = ("cut", "swap", "add", "result", "warning", "info", "keep")


def recommendation(kind: str, title: str, detail: str, cards: list[str] | None = None, basis: str = "measured") -> dict:
    if kind not in KINDS or basis not in BASES:
        raise ValueError(f"unknown recommendation kind {kind!r} or basis {basis!r}")
    return {"kind": kind, "title": title, "detail": detail, "cards": list(cards or []), "basis": basis, "basis_text": BASES[basis]}
