def messages(deck, kind="legality"):
    return [w.message for w in deck.warnings if w.kind == kind]


def test_legal_deck_has_no_legality_warnings(make_deck):
    deck = make_deck(["1 Azorius Boss", "50 Plains", "49 Island"], commander=["Azorius Boss"])
    assert messages(deck) == []
    assert len(deck.library) == 99 and len(deck.commanders) == 1


def test_size_singleton_identity_and_bans(make_deck):
    deck = make_deck(["1 Azorius Boss", "50 Plains", "45 Island", "2 Sol Ring", "1 Dark Ritual", "1 Mana Crypt"], commander=["Azorius Boss"])
    msgs = " | ".join(messages(deck))
    assert "2 copies of 'Sol Ring'" in msgs
    assert "'Dark Ritual' has colour identity B" in msgs
    assert "'Mana Crypt' is banned" in msgs
    assert "Plains" not in msgs  # basics are exempt from singleton


def test_any_number_exemption_read_from_text(make_deck):
    deck = make_deck(["1 Blue Commander", "60 Relentless Rats", "39 Island"], commander=["Blue Commander"])
    assert not any("Relentless Rats" in m and "copies" in m for m in messages(deck))


def test_unmatched_card_keeps_its_slot(make_deck):
    deck = make_deck(["1 Blue Commander", "98 Island", "1 Totally Fake Card"], commander=["Blue Commander"])
    assert len(deck.library) == 99
    assert deck.unmatched and deck.unmatched[0]["name"] == "Totally Fake Card"
    assert any("Totally Fake Card" in m for m in messages(deck, "unmatched"))
    assert messages(deck) == []  # unmatched is not a legality issue


def test_commander_from_category_and_missing_commander(make_deck):
    deck = make_deck(["1x Blue Commander [Commander{top}]", "99 Island"])
    assert [deck.cards[c].name for c in deck.commanders] == ["Blue Commander"]
    nocmd = make_deck(["100 Island"])
    assert nocmd.commanders == [] and len(nocmd.library) == 100
    assert any("no commander identified" in m for m in messages(nocmd, "commander"))


def test_face_name_matches_with_a_note(make_deck):
    deck = make_deck(["1 Blue Commander", "98 Swamp", "1 Agadeem's Awakening"], commander=["Blue Commander"])
    assert deck.cid("Agadeem's Awakening // Agadeem, the Undercrypt") is not None
    assert any("by face name" in m for m in messages(deck, "data"))
