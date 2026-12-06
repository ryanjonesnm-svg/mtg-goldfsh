"""The on-track bar: set by the Commander bracket, overridable by hand."""

import pytest

from goldfish.cli import apply_bar_args, build_parser
from goldfish.config import (
    BRACKET_ON_TRACK_PCT,
    DEFAULT_ON_TRACK_PCT,
    Settings,
    load_config,
    parse_bracket,
)


def test_bracket_table_is_the_agreed_one():
    assert BRACKET_ON_TRACK_PCT == {1: 50.0, 2: 65.0, 3: 75.0, 4: 85.0, 5: 95.0}
    assert DEFAULT_ON_TRACK_PCT == 75.0


@pytest.mark.parametrize("bracket, bar", sorted(BRACKET_ON_TRACK_PCT.items()))
def test_bracket_sets_the_bar(bracket, bar):
    s = Settings(bracket=bracket)
    assert s.on_track_pct == bar
    assert s.on_track_basis == f"bracket {bracket}"


def test_no_bracket_uses_the_default_and_says_so():
    s = Settings()
    assert s.on_track_pct == 75.0
    assert s.on_track_basis == "no bracket given, so the default 75%"


def test_not_sure_takes_the_bar_from_the_estimate():
    s = Settings(bracket=None, bracket_estimate=4)
    assert s.on_track_pct == 85.0
    assert s.on_track_basis == "estimated bracket 4, as you were not sure"
    # the player's own bracket wins over the estimate, and a bar set by hand over both
    assert Settings(bracket=2, bracket_estimate=4).on_track_pct == 65.0
    assert Settings(on_track_override=60, bracket_estimate=4).on_track_pct == 60.0


@pytest.mark.parametrize("value", [None, "", "unsure", "Not sure", " NOT SURE "])
def test_not_sure_parses_as_no_bracket(value):
    assert parse_bracket(value) is None


def test_a_bar_set_by_hand_wins_and_names_the_bracket_value():
    s = Settings(bracket=4, on_track_override=70)
    assert s.on_track_pct == 70
    assert s.on_track_basis == "set by hand; bracket 4 would use 85%"
    assert Settings(on_track_override=60).on_track_basis == "set by hand"


@pytest.mark.parametrize("bad", [0, 6, "6", 3.5, "three", True])
def test_bad_brackets_are_refused(bad):
    with pytest.raises(ValueError, match="bracket"):
        parse_bracket(bad)


def test_validate_refuses_a_bad_bracket_or_bar():
    with pytest.raises(ValueError, match="bracket"):
        Settings(bracket=9).validate()
    with pytest.raises(ValueError, match="between 1 and 100"):
        Settings(on_track_override=120).validate()


def test_yaml_bracket_and_override(tmp_path):
    p = tmp_path / "c.yaml"
    p.write_text("bracket: 2\n", encoding="utf-8")
    s = load_config(p)
    assert s.bracket == 2 and s.on_track_pct == 65.0
    p.write_text("bracket: 2\nthresholds:\n  on_track_pct: 70\n", encoding="utf-8")
    s = load_config(p)
    assert s.on_track_pct == 70.0 and s.bracket == 2
    p.write_text("bracket: 7\n", encoding="utf-8")
    with pytest.raises(ValueError, match="bracket"):
        load_config(p)


def test_command_line_bracket_replaces_the_config_bar():
    s = Settings(bracket=2, on_track_override=70)
    apply_bar_args(s, 5, None)
    assert s.on_track_pct == 95.0 and s.on_track_override is None
    apply_bar_args(s, None, 80)
    assert s.on_track_pct == 80.0 and s.bracket == 5
    apply_bar_args(s, 3, 60)  # --on-track wins over --bracket
    assert s.on_track_pct == 60.0 and s.bracket == 3


def test_check_help_renders_with_percent_signs(capsys):
    with pytest.raises(SystemExit):
        build_parser().parse_args(["check", "--help"])
    out = capsys.readouterr().out
    assert "1: 50%" in out and "5: 95%" in out
