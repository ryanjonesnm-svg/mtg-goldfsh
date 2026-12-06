"""Request bodies the API accepts."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class DeckIn(BaseModel):
    text: str = Field(max_length=200_000)
    name: str = Field("deck", max_length=200)
    commanders: list[str] = Field(default_factory=list, max_length=2)
    role_overrides: dict[str, str] = Field(default_factory=dict)


class MilestoneIn(BaseModel):
    id: str = Field(max_length=60)
    label: str = Field(max_length=120)
    type: str
    cards: list[str] = Field(default_factory=list, max_length=20)
    amount: int = 0
    card_type: str = ""
    count: int = 0
    target_turn: int | None = Field(None, ge=1, le=40)  # with a range, its last turn
    target_from: int | None = Field(None, ge=1, le=40)  # with a range ("4-6"), its first turn
    win: bool = False  # this is how the deck wins: feeds the bracket speed estimate


class SettingsIn(BaseModel):
    iterations: int = Field(10_000, ge=100, le=100_000)
    horizon: int = Field(12, ge=1, le=40)
    game: Literal["multiplayer", "two_player"] = "multiplayer"
    on_the_play: bool = True
    seed: int | None = Field(None, ge=0, le=2**63 - 1)
    bracket: int | None = Field(None, ge=1, le=5)  # the player's Commander bracket; None means not sure
    on_track_pct: float | None = Field(None, ge=1, le=100)  # a bar set by hand; wins over the bracket
    milestones: list[MilestoneIn] = Field(default_factory=list, max_length=12)
    keep_lands: list[tuple[int, int]] | None = None
    land_range: tuple[int, int] | None = None  # the land count the player wants (low, high); land advice stays inside it
    goal: Literal["assess", "lower", "consistency", "power"] = "assess"  # what the player wants to find out (goldfish.advice)
    goal_bracket: int | None = Field(None, ge=1, le=5)  # lower to this bracket, or improve within it; None lets the advice pick


class ImportIn(BaseModel):
    url: str = Field(max_length=500)


class CheckIn(BaseModel):
    deck: DeckIn
    settings: SettingsIn
    experiments: bool = True


class CompareIn(BaseModel):
    deck_a: DeckIn
    deck_b: DeckIn
    settings: SettingsIn
