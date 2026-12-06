"""One goldfish game: its state and the turn loop."""

from __future__ import annotations

import numpy as np

from goldfish.config.settings import Settings
from goldfish.engine.abilities import Abilities
from goldfish.engine.alt_costs import AltCosts
from goldfish.engine.card_flow import CardFlow
from goldfish.engine.casting import Casting
from goldfish.engine.combat import Combat
from goldfish.engine.combo_ready import ComboReadiness
from goldfish.engine.conditions import Conditions
from goldfish.engine.copies import Copies
from goldfish.engine.counters import Counters
from goldfish.engine.cycling import Cycling
from goldfish.engine.doubling import Doubling
from goldfish.engine.events import Events
from goldfish.engine.finishers import Finishers
from goldfish.engine.graveyard import Graveyard
from goldfish.engine.kill_clock import KillClock
from goldfish.engine.kill_effects import KillEffects
from goldfish.engine.lands import LandPlay
from goldfish.engine.library import LibraryAndHand
from goldfish.engine.mana_pool import ManaPool
from goldfish.engine.milestone_tracking import MilestoneTracking
from goldfish.engine.mulligan import MulliganPolicy
from goldfish.engine.opponent_turns import OpponentTurns
from goldfish.engine.permanent import Permanent
from goldfish.engine.prepared import Prepared
from goldfish.engine.resolution import Resolution
from goldfish.engine.script_api import ScriptApi
from goldfish.engine.turn_diagnostics import TurnDiagnostics
from goldfish.engine.zones import Zones
from goldfish.mana.payment import potential_mana


class Game(LibraryAndHand, LandPlay, ManaPool, AltCosts, Casting, CardFlow, Resolution, Events, KillEffects, Conditions, Finishers, Abilities, Zones, Combat, Cycling, Copies, Doubling, Counters, Graveyard,
           KillClock, OpponentTurns, MilestoneTracking, ComboReadiness, TurnDiagnostics, ScriptApi):
    """A single goldfish game.

    Each turn: untap, upkeep, draw, the main phase (land, mana measured,
    casting), planeswalkers, combat (pumps, equipment, nobody blocks), the
    second main phase (abilities paid with mana left over), the end step,
    cleanup (discard to seven, bonuses until end of turn end), then each
    opponent's turn (upkeep, draw, end step). Triggers fire throughout
    (events.py).

    Script API (stable surface for Tier 3 scripts):
        game.turn                       current turn number
        game.draw(n)                    draw n cards
        game.add_cost_reduction(fn)     fn(card_model) -> generic mana reduction
        game.search_library(pred, dest="hand", tapped=False)
                                        pred(card_model) -> bool; dest: hand, battlefield, top
        game.create_treasures(n)
        game.create_creature_tokens(n, power, kinds=(), haste=False, keywords=(), toxic=0, attacking=False)
        game.add_land_drops(n)          extra land drops for the rest of the game
        game.add_counters(cid, n)       +1/+1 counters on that card on the battlefield (fires counter triggers)
        game.damage_each(n)             each opponent loses n life
        game.damage_one(n)              the opponent closest to losing loses n life
        game.gain_life(n), game.life    your life total
        game.win_game()                 every opponent loses (an alternate win)
        game.battlefield_names(), game.hand_names(), game.graveyard_names(), game.lands_on_battlefield()
        game.card(cid)                  the card model
    """

    def __init__(self, prep: Prepared, settings: Settings, policy: MulliganPolicy, rng: np.random.Generator, scripts=None):
        self.prep = prep
        self.cards = prep.deck.cards
        self.settings = settings
        self.policy = policy
        self.rng = rng
        self.scripts = scripts or {}
        self.hand: list[int] = []
        self.library: list[int] = []  # top of library is the end of the list
        self.battlefield: list[Permanent] = []
        self.command_zone: list[int] = list(prep.deck.commanders)
        self.graveyard: list[int] = []
        self.exile: list[int] = []
        self.playable: dict[int, tuple[int, bool]] = {}  # exiled cards you may play: (last turn, spells only)
        self.optional_paid = False  # the last optional cost ("you may pay {1}. if you do") was paid
        self.casting: int | None = None  # the spell being cast, while the abilities its casting triggered resolve
        self.stack_copies = 0  # copies of that spell made so far (goldfish.engine.copies)
        self.ability_copies = 0  # copies of triggered abilities made for it so far
        self.exile_after: int | None = None  # a spell cast from the graveyard that is exiled as it resolves (flashback)
        self.leave_at_end: list = []  # (token, "sacrifice" or "exile") at the beginning of the next end step
        self.board_capped = False  # the battlefield reached BOARD_CAP, so tokens went unmade
        self.combat_done = False
        self.floating: list[int] = []
        self.reductions = []
        self.extra_script_drops = 0
        self.turn = 0
        self.cast_set: set[int] = set()
        self.mulligans = 0
        self.cards_seen = 0
        self.lands_seen = 0
        self.first_seen: dict[int, int] = {c: 1 for c in self.command_zone}
        self.first_cast: dict[int, int] = {}
        self.casts_this_turn = 0
        self.cast_types_this_turn: set[str] = set()
        self.spent_this_turn = 0
        self.land_drops_left = 0
        self.temp_boosts = []  # (Boost, holder) until end of turn
        self.x_paid = 1  # X of the spell or ability now resolving
        self.cast_count: dict[int, int] = {}
        self.cast_from_hand = False
        self.resolving = -1
        self.moved_on_resolve = False
        self._seat_opponents()
        self._reset_events()

    def play(self, out: dict, g: int) -> None:
        """Play one game to the horizon, writing its results into row g of out."""
        self.ms_turn = [0] * len(self.settings.milestones)
        self.opening_hand()
        out["mulligans"][g] = self.mulligans
        for t in range(1, self.settings.horizon + 1):
            self.turn = t
            self._untap_step()
            self._upkeep_step()
            self._draw_step()
            self._main_phase_step(out, g)
            self._loyalty_step()
            self._combat_step()
            self._second_main_step()
            self._end_step()
            self._cleanup_step()
            self._record_hand(out, g)
            self._opponent_turns()
            self._record_turn(out, g)
        self._record_game(out, g)

    def _untap_step(self) -> None:
        self.combat_done = False
        no_untap = self.prep.no_untap
        for perm in self.battlefield:
            if not (perm.cid >= 0 and no_untap[perm.cid]):  # Mana Vault stays tapped
                perm.tapped = False
            perm.sick = False
        self.floating = []
        self.temp_boosts = []
        self._reset_events()

    def _upkeep_step(self) -> None:
        self._fire("upkeep", you=True)
        self._upkeep_scripts()

    def _draw_step(self) -> None:
        if not (self.turn == 1 and self.settings.skip_first_draw):
            self.draw(1)

    def _main_phase_step(self, out: dict, g: int) -> None:
        """The first land drop, then the mana measurement, then casting."""
        self.land_drops_left = 1 + self.extra_script_drops + sum(
            self.prep.extra_drops[perm.cid] for perm in self.battlefield if perm.cid >= 0)
        self.land_played = False
        self.spent_this_turn = 0
        self.casts_this_turn = 0
        self.cast_types_this_turn = set()
        self._fire("main", you=True)
        choice = self.choose_land()
        if choice is None and self._landcycle():
            choice = self.choose_land()
        if choice is not None:
            self.play_land(*choice)
            self.land_drops_left -= 1
            self.land_played = True
        sources, _ = self.pool(fodder=False)
        mana_now = potential_mana(sources, self.floating)
        col = self.turn - 1
        out["mana"][g, col] = mana_now
        out["cscrew"][g, col], out["cscrew_plan"][g, col] = self._colour_screw_mask(sources, mana_now)
        self.check_milestones(mana_now, sources)
        self.main_phase()
        self.check_milestones(None)
        if self.casts_this_turn == 0:
            out["stall"][g, col] = self._stall_reason()

    def _second_main_step(self) -> None:
        """Spells drawn or exiled in combat are cast here; then abilities with the mana left."""
        self.combat_done = True
        if not self.kill_turn:
            self._fire("main2", you=True)
            self.main_phase()
            self._activate_abilities()
            self._cycle_spares()

    def _end_step(self) -> None:
        if not self.kill_turn:
            self._fire("end", you=True)
            self._leave_at_end()

    def _record_turn(self, out: dict, g: int) -> None:
        col = self.turn - 1
        lands = self.lands_on_battlefield()
        out["lands"][g, col] = lands
        out["drop"][g, col] = self.land_played
        out["spent"][g, col] = self.spent_this_turn
        if self.turn == self.settings.screw_turn:
            out["screwed"][g] = lands <= self.settings.screw_max_lands
        if self.turn == self.settings.flood_turn:
            out["flooded"][g] = self.cards_seen > 0 and self.lands_seen / self.cards_seen >= self.settings.flood_fraction
        self._record_kill_clock(out, g)

    def _cleanup_step(self) -> None:
        """Discard down to seven; bonuses until end of turn end."""
        while len(self.hand) > 7:
            pick = self._discard_choice()
            if pick is None:
                break
            self.discard(pick)
        self.temp_boosts = []
        self._expire_playable()

    def _record_hand(self, out: dict, g: int) -> None:
        row = out["hand_roles"][g, self.turn - 1]
        for cid in self.hand:
            row[self.prep.role_idx[cid]] += 1

    def _record_game(self, out: dict, g: int) -> None:
        for k, turn in enumerate(self.ms_turn):
            out["milestones"][g, k] = turn
        seen, cast = out["seen"][g], out["cast"][g]
        for cid, turn in self.first_seen.items():
            seen[cid] = turn
        for cid, turn in self.first_cast.items():
            cast[cid] = turn
        out["kill"][g] = self.kill_turn
        out["kill_how"][g] = self.kill_how
        out["board_capped"][g] = self.board_capped
