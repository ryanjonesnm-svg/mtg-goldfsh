"""The local app's API, against the synthetic card index. No network."""

import json
import time

import pytest
from fastapi.testclient import TestClient

from goldfish.server import create_app

DECK = "Commander\n1 Blue Commander\nDeck\n40 Island\n1 Swords to Plowshares\n58 Bear\n"


@pytest.fixture
def client(index):
    app = create_app(index=index, allowed_hosts=["testserver"], workers=1)
    with TestClient(app) as c:
        yield c


def wait(client, job, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        job = client.get(f"/api/jobs/{job['id']}").json()
        if job["state"] in ("done", "error"):
            return job
        time.sleep(0.05)
    raise AssertionError("job did not finish")


def test_status_and_sites(client):
    st = client.get("/api/status").json()
    assert st["cards"] == "ready" and "Scryfall" in st["credit"]
    sites = client.get("/api/sites").json()
    assert {s["site"] for s in sites} >= {"Archidekt", "TappedOut", "Deckstats", "Moxfield"}


def test_load_deck_summary(client):
    r = client.post("/api/deck", json={"text": DECK, "name": "mine"})
    assert r.status_code == 200
    d = r.json()
    assert d["commanders"] == ["Blue Commander"] and d["total"] == 100 and d["library_size"] == 99
    assert "Blue Commander" in d["commander_candidates"]
    assert any(m["id"] == "commander" and m["target_turn"] == 1 for m in d["default_milestones"])
    swords = next(c for c in d["cards"] if c["name"] == "Swords to Plowshares")
    assert swords["role"] == "removal" and swords["overridable"]


def test_bad_role_override_is_a_clear_error(client):
    r = client.post("/api/deck", json={"text": DECK, "role_overrides": {"Swords to Plowshares": "banana"}})
    assert r.status_code == 422 and "banana" in r.json()["detail"]


def test_moxfield_link_asks_for_paste(client):
    r = client.post("/api/import", json={"url": "https://moxfield.com/decks/abc"})
    assert r.status_code == 200 and r.json()["kind"] == "paste" and r.json()["steps"]


def test_check_job_runs_and_is_json(client):
    body = {
        "deck": {"text": DECK, "name": "mine"},
        "settings": {
            "iterations": 300,
            "seed": 3,
            "milestones": [{"id": "four", "label": "Four mana", "type": "mana_available", "amount": 4, "target_turn": 4}],
        },
    }
    job = client.post("/api/check", json=body).json()
    done = wait(client, job)
    assert done["state"] == "done", done.get("error")
    rep = done["result"]
    json.dumps(rep)
    assert rep["settings"]["seed"] == 3
    assert rep["check"]["milestones"][0]["target_turn"] == 4
    assert rep["check"]["experiments"]


def test_status_lists_the_bracket_bars(client):
    st = client.get("/api/status").json()
    assert st["brackets"] == {"1": 50.0, "2": 65.0, "3": 75.0, "4": 85.0, "5": 95.0}
    assert st["default_on_track_pct"] == 75.0


@pytest.mark.parametrize("extra, bar, basis", [
    ({"bracket": 2}, 65.0, "bracket 2"),
    ({"bracket": 5, "on_track_pct": 70}, 70.0, "set by hand; bracket 5 would use 95%"),
    # not sure: this list shows nothing above bracket 1, so the bar is bracket 1's
    ({}, 50.0, "estimated bracket 1, as you were not sure"),
])
def test_check_job_uses_the_bracket_bar(client, extra, bar, basis):
    ms = [{"id": "four", "label": "Four mana", "type": "mana_available", "amount": 4, "target_turn": 4}]
    body = {"deck": {"text": DECK}, "settings": {"iterations": 200, "seed": 4, "milestones": ms, **extra}, "experiments": False}
    done = wait(client, client.post("/api/check", json=body).json())
    assert done["state"] == "done", done.get("error")
    ck = done["result"]["check"]
    assert ck["on_track_pct"] == bar and ck["on_track_basis"] == basis
    assert ck["bracket"]["stated"] == extra.get("bracket")
    assert ck["bracket"]["estimate"] == 1


def test_status_reports_the_combo_data(client):
    st = client.get("/api/status").json()
    # a test app is given its card data, so it never downloads combos
    assert st["combos"] == "off" and st["combo_count"] == 0
    assert "Commander Spellbook" in st["combos_credit"]
    assert st["bracket_names"]["5"] == "cEDH" and st["bracket_min_turns"] == {"1": 9, "2": 8, "3": 6, "4": 4}


def test_check_without_combo_data_says_combos_were_not_checked(client):
    ms = [{"id": "four", "label": "Four mana", "type": "mana_available", "amount": 4, "target_turn": 4}]
    body = {"deck": {"text": DECK}, "settings": {"iterations": 100, "seed": 4, "milestones": ms, "bracket": 3}, "experiments": False}
    done = wait(client, client.post("/api/check", json=body).json())
    b = done["result"]["check"]["bracket"]
    assert b["combos_checked"] is False
    assert any("not checked" in n for n in b["notes"])
    # no milestone is marked as the win, so speed comes from the kill clock alone
    assert b["speed"]["measured"] and b["speed"]["kill_clock"] and b["speed"]["win_milestones"] == []
    assert not any("Speed not measured" in n for n in b["notes"])


def test_deck_summary_has_bracket_hints(client):
    d = client.post("/api/deck", json={"text": DECK}).json()
    h = d["bracket_hints"]
    assert h["floor"] == 1 and h["reasons"] == [] and h["combos_checked"] is False


def test_milestone_win_flag_reaches_the_speed_estimate(client):
    ms = [{"id": "four", "label": "Four mana", "type": "mana_available", "amount": 4, "target_turn": 4, "win": True}]
    body = {"deck": {"text": DECK}, "settings": {"iterations": 200, "seed": 4, "milestones": ms}, "experiments": False}
    done = wait(client, client.post("/api/check", json=body).json())
    b = done["result"]["check"]["bracket"]
    # four mana by turn 4 in nearly every game: too fast for brackets 1 to 3, fine for 4 at the 25% line
    assert b["speed"]["measured"] and b["speed"]["win_milestones"] == ["Four mana"]
    assert b["estimate"] >= 4 and b["relation"] == "unsure"


def test_check_refuses_a_bracket_outside_1_to_5(client):
    body = {"deck": {"text": DECK}, "settings": {"bracket": 6}}
    assert client.post("/api/check", json=body).status_code == 422


def test_check_rejects_a_target_past_the_horizon(client):
    body = {
        "deck": {"text": DECK},
        "settings": {"horizon": 8, "milestones": [{"id": "x", "label": "x", "type": "mana_available", "amount": 4, "target_turn": 9}]},
    }
    r = client.post("/api/check", json=body)
    assert r.status_code == 422 and "horizon" in r.json()["detail"]


def test_compare_job(client):
    other = DECK.replace("1 Swords to Plowshares\n", "1 Sol Ring\n")
    body = {"deck_a": {"text": DECK, "name": "a"}, "deck_b": {"text": other, "name": "b"}, "settings": {"iterations": 200, "seed": 1}}
    done = wait(client, client.post("/api/compare", json=body).json())
    assert done["state"] == "done", done.get("error")
    res = done["result"]
    assert res["comparison"]["paired"]
    assert res["diff"]["only_in_a"] == [["Swords to Plowshares", 1]]


def test_requests_for_other_hosts_are_refused(index):
    app = create_app(index=index)  # default: localhost only
    with TestClient(app) as c:
        assert c.get("/api/status").status_code == 400
        assert c.get("/api/status", headers={"host": "127.0.0.1:8765"}).status_code == 200


def test_check_job_answers_the_goal_question(client):
    ms = [{"id": "four", "label": "Four mana", "type": "mana_available", "amount": 4, "target_turn": 4}]
    body = {"deck": {"text": DECK}, "settings": {"iterations": 200, "seed": 6, "milestones": ms, "goal": "power", "goal_bracket": 2},
            "experiments": False}
    done = wait(client, client.post("/api/check", json=body).json())
    assert done["state"] == "done", done.get("error")
    a = done["result"]["advice"]
    assert a["goal"] == "power" and a["target_bracket"] == 2 and a["target_reason"] == "the bracket you aimed for"
    assert a["scorecard"]["lines"] and a["method"]
    bad = {**body, "settings": {**body["settings"], "goal": "raise"}}
    assert client.post("/api/check", json=bad).status_code == 422
