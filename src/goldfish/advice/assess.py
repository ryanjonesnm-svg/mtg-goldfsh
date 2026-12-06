"""Where the deck is at: the scorecard, with the deck check's main findings
as the things to look at, and a pointer when the deck plays above or below
the bracket the player picked."""

from __future__ import annotations

from goldfish.advice.recommendation import recommendation
from goldfish.check.run import CheckRun

SKIP_AREAS = ("strategy",)  # "no target turns set" is already the scorecard's own note


def assess(run: CheckRun) -> dict:
    ck = run.report["check"]
    b = ck["bracket"]
    recs = []
    if b["relation"] == "higher":
        recs.append(recommendation("warning", f"Plays above bracket {b['stated']}", b["headline"] + " Ask how to lower its power "
                                   "level to see what to cut.", [n for r in b["reasons"] for n in r["cards"]][:12], basis="rule"))
    elif b["relation"] == "lower":
        recs.append(recommendation("info", f"Plays below the bracket {b['stated']} you picked", b["headline"] + " Ask how to make it more "
                                   "consistent, or how to raise its power level, to see what would help.", basis="rule"))
    for f in ck["findings"]:
        if f["area"] in SKIP_AREAS:
            continue
        if f["severity"] in ("problem", "warning"):
            recs.append(recommendation("warning", f["title"], f["detail"], basis="check"))
    fine = [f["title"] for f in ck["findings"] if f["severity"] == "ok"]
    if fine:
        recs.append(recommendation("keep", "Already working", "; ".join(fine) + ".", basis="check"))
    return {"target_bracket": b["estimate"], "target_name": b["name"], "target_reason": "the bracket the deck plays like",
            "recommendations": recs}
