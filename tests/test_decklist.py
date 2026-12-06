from goldfish.deck.decklist import parse_decklist, parse_line


def test_archidekt_line():
    ln = parse_line("1x Grand Arbiter Augustin IV (2x2) 183 [Commander{top}]")
    assert ln.qty == 1 and ln.name == "Grand Arbiter Augustin IV"
    assert ln.categories == ["Commander"] and ln.flags == ["top"] and ln.is_commander


def test_moxfield_and_bare():
    assert parse_line("1 Grand Arbiter Augustin IV").name == "Grand Arbiter Augustin IV"
    assert parse_line("Grand Arbiter Augustin IV").qty == 1
    ln = parse_line("12 Island (DSK) 279 *F*")
    assert (ln.qty, ln.name) == (12, "Island")
    assert parse_line("3X Plains").qty == 3


def test_split_names_and_comments():
    assert parse_line("1 Fire // Ice (MH2) 290").name == "Fire // Ice"
    assert parse_line("// Ramp") is None
    assert parse_line("   // a comment") is None
    assert parse_line("") is None


def test_multiple_categories_and_labels():
    ln = parse_line("1x Sol Ring (c21) 263 *F* [Ramp,Artifact{noPrice}] ^Have,#37d67a^")
    assert ln.name == "Sol Ring"
    assert ln.categories == ["Ramp", "Artifact"] and ln.flags == ["noPrice"]


def test_excluded_sections_and_flags():
    text = "\n".join(
        [
            "Commander",
            "1 Blue Commander",
            "Deck",
            "1 Island",
            "1x Rest in Peace [Maybeboard{noDeck}{noPrice}]",
            "1x Some Card [Considering{noDeck}]",
            "Sideboard:",
            "1 Swords to Plowshares",
        ]
    )
    parsed = parse_decklist(text)
    by_name = {ln.name: ln for ln in parsed.lines}
    assert by_name["Blue Commander"].is_commander
    assert not by_name["Island"].is_commander and not by_name["Island"].excluded
    assert by_name["Rest in Peace"].excluded
    assert by_name["Some Card"].excluded
    assert by_name["Swords to Plowshares"].excluded
    assert len(parsed.hints) == 3


def test_parenthetical_name_is_not_a_set_code():
    assert parse_line("1 B.F.M. (Big Furry Monster)").name == "B.F.M. (Big Furry Monster)"


def test_deckstats_tappedout_and_mtgo_lines():
    ln = parse_line("1 [DOM] Slimefoot, the Stowaway # !Commander")
    assert ln.name == "Slimefoot, the Stowaway" and ln.is_commander
    assert parse_line("7 [GRN] Swamp").qty == 7
    assert parse_line("1 [C21] Sol Ring # my note").name == "Sol Ring"
    ln = parse_line("1x Azorius Boss *CMDR*")
    assert ln.name == "Azorius Boss" and ln.is_commander
    ln = parse_line("SB: 1 Swords to Plowshares")
    assert ln.name == "Swords to Plowshares" and ln.excluded


def test_type_headings_arena_about_and_comment_sections():
    text = "\n".join(
        [
            "About",
            "Name My Arena Deck",
            "",
            "Commander",
            "1 Azorius Boss (SET) 1",
            "Lands (2)",
            "1 Island",
            "Creature (1)",
            "1 Bear",
            "// Sideboard",
            "1 Swords to Plowshares",
        ]
    )
    parsed = parse_decklist(text)
    assert parsed.name == "My Arena Deck"
    by = {ln.name: ln for ln in parsed.lines}
    assert set(by) == {"Azorius Boss", "Island", "Bear", "Swords to Plowshares"}
    assert by["Azorius Boss"].is_commander
    assert not by["Island"].excluded and not by["Bear"].excluded
    assert by["Swords to Plowshares"].excluded
