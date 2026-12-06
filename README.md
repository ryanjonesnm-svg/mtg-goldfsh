# mtg-goldfish

A Monte Carlo goldfish simulator for Magic: The Gathering Commander decks. Give it
a decklist and it plays thousands of solitaire games, then reports how the deck's
mana and plan actually develop turn by turn.

"Goldfish" means no opponent who acts: nobody blocks, removes or counters
anything. It answers "is my mana base good", "when does my plan come online"
and "how fast does this deck kill a table that does nothing", and it is honest
about which cards it understood.

Card data from [Scryfall](https://scryfall.com). Combo data from
[Commander Spellbook](https://commanderspellbook.com). This project is not
produced by or endorsed by Scryfall, Commander Spellbook or Wizards of the Coast.

## Getting started

The only thing to install is [uv](https://docs.astral.sh/uv/). It runs the
tool and fetches Python 3.12 or later by itself if the computer does not have
it. Node.js is not needed: it is only for changing the page itself (see
[Working on the code](#working-on-the-code)).

### 1. Install uv (once)

In a terminal (on Windows, PowerShell or the terminal in VS Code):

| System | Command |
|---|---|
| Windows | `winget install astral-sh.uv` |
| macOS | `brew install uv` (with [Homebrew](https://brew.sh)) |
| Linux, or macOS without Homebrew | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |

Then close the terminal and open a new one, so it finds the `uv` command.
Other ways to install it are on
[uv's installation page](https://docs.astral.sh/uv/getting-started/installation/).

### 2. Get the code

**With Git** (install it with `winget install Git.Git` on Windows or
`brew install git` on macOS if you do not have it): copy the address from the
green **Code** button on this repository's GitHub page, then

```
git clone <the address you copied>
cd mtg-goldfsh
```

**Without Git**: on the same **Code** button choose **Download ZIP**, unzip it,
and open a terminal in the unzipped folder (on Windows, right-click the folder
and choose **Open in Terminal**).

### 3. Start the app

In the project folder:

```
uv run goldfish serve
```

The first run installs what the tool needs (and Python, if missing), then the
app opens in your browser at http://127.0.0.1:8765. On the very first start it
also downloads the card data from Scryfall (about 26 MB) and the combo data
from Commander Spellbook (about 35 MB); later starts use the saved copies.

Keep the terminal open while you use the app; press **Ctrl+C** in it to stop.
Next time, open a terminal in the project folder and run the same command.

To try it, paste a decklist or a deck link (Archidekt works directly), or the
example in `examples/azorius_arbiter.txt`. [The app](#the-app) walks through
the three steps.

To start it without a terminal window, use the `goldfish-app` launcher that the
first run creates: on Windows `.venv\Scripts\goldfish-app.exe` in the project
folder (make a desktop shortcut to it), on macOS and Linux `.venv/bin/goldfish-app`.
It logs to `app.log` in the data folder (see [Uninstalling](#uninstalling)).

### Or use the terminal

```
uv run goldfish cards                       # download Scryfall and Commander Spellbook data once (about 26 and 35 MB)
uv run goldfish check examples/azorius_arbiter.txt --config examples/azorius_arbiter.yaml
uv run goldfish check examples/azorius_arbiter.txt --config examples/azorius_arbiter.yaml --goal lower --aim-bracket 3
uv run goldfish sim examples/azorius_arbiter.txt --config examples/azorius_arbiter.yaml --html out/report.html
```

All the commands and their options are under [Commands](#commands).

10,000 games take a few seconds: games run in parallel worker processes, and
because every game has its own seed the result does not depend on the split. A
full deck check, with its experiments, takes about 10 seconds; asking how to
lower its power, make it more consistent or raise its power also measures cards
one at a time, which can take a minute or two at 10,000 games. Each worker
ends as soon as the run that started it does, so stopping a run (Ctrl+C, or
closing the window) leaves nothing running.

### Updating

With Git, run `git pull` in the project folder. Without Git, download the ZIP
again and use the new folder. Either way, the next `uv run` picks up any new
requirements by itself. Card and combo data refresh themselves daily.

### If something goes wrong

- **"uv is not recognized" or "command not found"**: the terminal was opened
  before uv was installed. Close it and open a new one (in VS Code, restart
  VS Code).
- **The browser does not open**: go to http://127.0.0.1:8765 yourself.
- **"Something is already running at http://127.0.0.1:8765"**: the app is
  already running in another terminal, and that one is opened instead. To run a
  second copy, use `uv run goldfish serve --port 8766`.
- **The card data will not download** (no internet, or a network that blocks
  it): the page says so, keeps trying by itself, and has a button to retry at
  once. `uv run goldfish cards` retries from the terminal.
- **The page says it has not been built**: this copy is missing
  `src/goldfish/web/`. Get the code again (step 2).

### Uninstalling

Delete the project folder, and the data folder the tool saves card data in:
`%LOCALAPPDATA%\mtg-goldfish` on Windows (paste that into the File Explorer
address bar), `~/.cache/mtg-goldfish` on macOS and Linux. `uv cache clean`
clears uv's own download cache; uv itself is removed the way it was installed
(for example `winget uninstall astral-sh.uv`).

## Commands

| Command | What it does |
|---|---|
| `goldfish cards [--force]` | Download or refresh the Scryfall `oracle_cards` bulk file and the Commander Spellbook combo file. Each is refreshed at most daily. |
| `goldfish static DECK` | Static report, no simulation: curve, pips, sources per colour, types, roles, card fidelity table. |
| `goldfish sim DECK` | Simulate and report. |
| `goldfish compare DECK_A DECK_B` | Simulate both with paired shuffles and report the differences with 95% intervals. |
| `goldfish check DECK` | The deck check: is the deck on track for its target turns, and if not, why, with advice for what you want to find out (`--goal`). `DECK` can be a file or a deck link. |
| `goldfish serve` | Start the app and open it in your browser. |

Common options: `--config FILE`, `--commander NAME` (repeat for partners),
`--strict`, `--scripts DIR`, `--json FILE`, `--html FILE` (static and sim),
`--offline`. Simulation options: `-n/--iterations`, `--seed`, `--horizon`,
`--game multiplayer|two_player`, `--on-the-draw`, `--workers`.

`check` adds `--target MILESTONE=TURN` or `MILESTONE=FROM-TO` (repeatable, for
example `--target commander=4` or `--target commander=4-6`; whole numbers only),
`--bracket 1-5` (your bracket, which sets the on-track
bar; leave it out if you are not sure, see [The deck check](#the-deck-check)),
`--on-track PCT` (sets the bar by hand and overrides the bracket),
`--lands N` or `--lands LOW-HIGH` (the land count you want, for example
`--lands 36-38`: the check then suggests no land count outside it unless a
milestone is off track), `--goal assess|lower|consistency|power` (what you
want to find out, see [Your goal](#your-goal-where-the-deck-is-at-lower-it-more-consistency-or-more-power); assess
is the default), `--aim-bracket 1-5` (with lower, the bracket to bring the deck
down to; with consistency, the bracket to stay within; with power, the bracket
to stay within or go up to) and `--no-experiments` (also
skips the advice's own measurements, leaving its bracket rules and lists).
`--offline` also stops the check from downloading combo
data: with none cached, it says that combos were not checked.
`serve` takes `--port` (default 8765), `--host` (default 127.0.0.1, this computer
only), `--no-browser`, `--offline`, `--scripts DIR` and `--workers`.

Every run is seeded and the seed is printed in the report and stored in the
JSON. Without `--seed` a random one is chosen and recorded. The same seed gives
the same numbers regardless of how many worker processes run the games.

## Decklists

Exports from Archidekt, Moxfield, MTG Arena, MTGO, TappedOut, Deckstats and
MTGGoldfish, and bare names, all work, in any mix:

```
1x Grand Arbiter Augustin IV (2x2) 183 [Commander{top}]
1 Sol Ring
Island
```

- Quantity is optional, with or without `x`. Set codes, collector numbers, `*F*`
  finish markers and `^labels^` are stripped.
- `[Category{flags}]` is kept. A `Commander` category marks the commander.
  Categories flagged `{noDeck}` (Archidekt's Maybeboard) and Sideboard or
  Maybeboard sections are excluded and reported.
- Lines starting with `//` are comments, unless they are a section header such
  as `// Commander`. A `//` inside a line is part of a split card name.
- Section headers such as `Commander:`, `Deck`, `Sideboard`, `Maybeboard` or a
  type heading like `Creatures (28)` are hints, never errors. `SB:` lines go to
  the sideboard.
- Deckstats style `[DOM]` set prefixes are stripped; a `# !Commander` comment or
  a `*CMDR*` marker marks the commander. An Arena `About` block gives the deck
  its name.
- Names are matched exactly first, then by a front face name, then case folded
  with punctuation stripped. Every card that does not match is reported loudly
  with suggestions, and stays in the library as a placeholder so deck size and
  land ratio stay true.

The commander comes from `--commander`, then the `Commander` category, then a
`Commander:` section. With none, the deck runs with no command zone and the
report says so.

### Importing from deck sites

`goldfish check` and the app accept a deck link as well as a list. Checked
against each site on 6 December 2026:

| Site | How | Notes |
|---|---|---|
| Archidekt | public JSON API (`archidekt.com/api/decks/<id>/`) | Full import. The `Commander` category marks the commander; cards in categories not included in the deck (Maybeboard, Sideboard) and companions are left out and listed. |
| TappedOut | public embed widget | The text export sits behind a Cloudflare check, so the widget is used. It has no sideboard. |
| Deckstats | the deck page's `?export_txt=1` export | Full import. |
| Moxfield | paste | No public API, and its API host's robots.txt disallows all automated access. A Moxfield link shows the export steps and a paste box. |
| MTGGoldfish | paste | Its download endpoint is behind a Cloudflare check. |
| AetherHub, EDHREC, Scryfall, MTGTop8 | paste | Links are recognised and answered with export steps; none of these is fetched. |
| Anything else | paste | Any plain text export works. |

Imports only ever contact those hosts, and send a `mtg-goldfish/<version>`
user agent. If you would like Moxfield links to import directly, the honest
route is to ask Moxfield support for permission; the importer is a small
function to add once they say yes.

## Config

A YAML file per deck. Everything is optional.

```yaml
horizon_turns: 12
iterations: 10000
seed: 1337
game: multiplayer            # or two_player; then on_the_play: true/false
bracket: 3                   # your Commander bracket 1 to 5; leave it out if not sure
goal: lower                  # deck check: assess (the default), lower, consistency or power
goal_bracket: 2              # lower: the bracket to bring it down to; consistency: the one to stay within; power: within or up to
scripts_dir: ../card_scripts # Tier 3 scripts, relative to this file
land_count: 36-38            # deck check: the lands you want to run (or one number, 37)

mulligan:
  keep_lands: [[3, 5], [2, 5], [2, 4]]   # land range to keep, per mulligan stage
  # custom: my_keep.py:keep              # keep(lands, stage, hand_size, hand) -> bool

thresholds:
  screw: {turn: 4, max_lands: 2}
  flood: {turn: 8, min_land_fraction: 0.6}
  # on_track_pct: 80         # deck check: set the bar by hand; overrides the bracket

role_overrides:              # change cast priority or hold a card, no script needed
  "Mycosynth Lattice": payoff

milestones:
  - id: commander
    label: "Commander on battlefield"
    type: cast
    cards: ["Grand Arbiter Augustin IV"]
    target_turn: 4-6         # deck check: the turn you want this by, or a range of turns
  - id: six_mana
    label: "Six mana available"
    type: mana_available
    amount: 6
    target_turn: 6
  - id: lock
    label: "Karn plus Lattice assembled"
    type: all_on_battlefield
    cards: ["Karn, the Great Creator", "Mycosynth Lattice"]
    target_turn: 10
    win: true                # how the deck wins: feeds the bracket speed estimate
  - id: pieces
    label: "Two of the key pieces out"
    type: some_on_battlefield
    cards: ["Karn, the Great Creator", "Mycosynth Lattice", "Urza, Lord High Artificer"]
    count: 2                 # at least this many of the cards
    target_turn: 7
  - id: creatures
    label: "Three creatures"
    type: count_type
    card_type: creature
    count: 3
```

Milestone types: `cast` (any listed card cast), `mana_available`,
`all_on_battlefield`, `any_on_battlefield`, `some_on_battlefield` (at least
`count` of the listed cards at once), `count_type`. A milestone naming a
card that is not in the deck is an error, except in `compare`, where a card
missing from one deck simply never counts for that deck. With no milestones in
the config, defaults are used (commander cast, four and six mana) and the report
says so. The defaults carry target turns: the commander's mana value, 4 and 6.
`target_turn` is optional and used only by the deck check; it must fall within
the horizon. It is a whole number (`5`) or a range of whole numbers (`4-6`, or
`"4 to 6"`); a range is judged at its last turn, and the check also reports the
share of games there by its first. A milestone is a step in the strategy unless
it has `win: true`, which marks it as how the deck wins; the deck check uses the
earliest turn the deck wins (a win milestone or the kill clock) to estimate the
bracket. A deck that wins in combat can leave every milestone as a step: the
kill clock measures that. If the commander alone reaches a win milestone (cast,
or on the battlefield), the check says so, as every game would then count as a
win the turn the commander comes down. `land_count` is optional too: with it,
the check suggests no land count outside it unless a milestone is off track,
and says when the list itself is outside it (modal double faced lands are not
counted). The check also adds a `combo` milestone of its own for
each two-card infinite combo, and each two-card combo that wins on its own (see
[Bracket estimate](#bracket-estimate)); you do not write those.

## What the report contains

For each milestone: a histogram of the turn it was reached, the median and the
25th and 75th percentiles, and the percentage of games where it **never**
happened within the horizon. Percentiles are over all games, so if 30% of games
never get there, the 75th percentile reads "never".

Deck wide, by turn: average mana available (with the middle half), lands in
play, land drop rate, mana spent, and colour screw. Also the mulligan
distribution, flood and screw rates with their thresholds stated, and the
static report.

The **kill clock**: how soon a table that never blocks or interacts is dead.
Multiplayer has three opponents, two player has one, each at 40 life. By turn:
the share of games with every opponent out, the share with at least one out,
and the life the opponents have lost between them; also the median turn and
how the last opponent went out (combat, commander damage, poison, damage and
drains, an alternate win, milling out, or a card that makes a player lose).

Definitions, also printed in every report:

- **Mana available**: the most mana you could produce at the start of the main
  phase, after the turn's first land drop.
- **Colour screw**: at that moment, holding a spell whose total cost you can
  afford but whose coloured pips cannot all be paid. Computed by exact matching.
- **Screw**: 2 or fewer lands on the battlefield on turn 4 (configurable).
- **Flood**: by turn 8, at least 60% of the cards you have seen were lands
  (configurable).
- **Kill clock**: the turn every opponent is out, from combat damage (nobody
  blocks), commander damage, poison, damage and life loss aimed at opponents,
  an alternate win the tool can read, drawing from an empty library after being
  milled, or a card that says a player loses the game. Opponents never gain
  life, block or interact.

## The deck check

`goldfish check` and the app's report answer one question: does the deck do what
you built it to do by the turns you set, and if not, what is holding it back.
Its answer is then read for what you want to find out: where the deck is at,
how to lower its power level, how to make it more consistent, or how to raise
its power level (see [Your goal](#your-goal-where-the-deck-is-at-lower-it-more-consistency-or-more-power)).

1. **On track or not.** Each milestone with a target turn is on track when
   enough games reach it by that turn. How many depends on the deck's
   Commander bracket, because a higher bracket expects a deck to do its thing
   more reliably:

   | Bracket | 1 | 2 | 3 | 4 | 5 |
   |---|---|---|---|---|---|
   | Games that must reach the target | 50% | 65% | 75% | 85% | 95% |

   The bracket is yours to give (the app asks for it, with a Not sure option).
   If you are not sure, the bar is the one of the bracket the check estimates
   (see [Bracket estimate](#bracket-estimate)), and the report says so. A bar
   set by hand (`--on-track`, `thresholds.on_track_pct` or the app's field)
   wins over both; on the command line, `--bracket` replaces any bar from the
   config file. The report gives the share of games that made it, the gap to
   the bar, and the turn by which that share of games does get there.
2. **Focus turn.** The diagnosis looks at the target turn of the earliest
   milestone that is off track (or the latest target when everything is on
   track), because a late target hides early problems.
3. **What happened on the way.** For every turn up to the focus turn: why
   nothing was cast (no spells in hand, only held cards, a missing colour, or
   everything too expensive), colour screw split into plan spells and held
   interaction, with the colour whose one extra source would have fixed it,
   what the hand held at the end of each turn by role, and which cards sat in
   hand longest without being cast.
4. **Experiments.** Small changes to your own deck, each played over the same
   shuffles as the original (paired, as in `compare`), so the difference is the
   change and not luck:
   - plus 1 and plus 2 lands (a basic of your most needed colour replaces
     threats and other spells first, never a commander, a milestone card or
     ramp);
   - minus 1 and minus 2 lands (basics of your least needed colour go first,
     replaced by a plain 3 mana spell);
   - swapping basics toward the colour that was missing most often (only when
     colour screw passes 5% of games);
   - swapping up to 3 removal or interaction cards, and separately up to 2
     tutors, for plain 2 mana rocks;
   - swapping 2 spells for a plain draw two (only when more than 10% of turns
     stall with no spells in hand).
5. **Findings.** Each experiment moves each milestone's on-track rate by some
   amount with a 95% interval. A change is **meaningful** when its interval
   excludes zero and it moves the rate by at least 2 points. Findings (lands,
   colours, interaction, tutors, card draw, bricks, card fidelity) are graded
   problem, warning, info or ok, and each shows its evidence and the thresholds
   it used.

What it cannot say, also printed in every check:

- A goldfish has no opponent. Removal and counterspells are held, never cast, so
  the check measures what they **cost** your plan (stuck cards, slower
  milestones) and never what they are **worth** in a real game. "Swap 3
  interaction for rocks puts you on track" is a fact about speed, not advice to
  cut your interaction.
- Experiments use plain test cards (a basic land, a 2 mana colourless rock, a 3
  mana spell, a 3 mana draw two) so the change being measured is clear. A real
  card you would add may be better or worse.
- The thresholds (the bracket bars, 2 points, 5% colour screw, 10% empty hand
  stalls) are judgement calls, not established standards. Land advice comes
  only from the experiments on your own deck, never from a published land
  count formula.
- The bracket estimate is a floor from what the tool can see, not a ruling: see
  [Bracket estimate](#bracket-estimate) for what it cannot see.
- Milestones without a target turn are reported but not judged. With no target
  turns at all, the experiments are skipped and the check says so, since there
  is nothing to measure them against.

A worked example: the bundled Grand Arbiter deck (`examples/azorius_arbiter.txt`
with its config, 3000 games, seed 1337, targets 4, 6 and 10, no bracket given).
The check estimates at least bracket 4: 14 Game Changers, mass land denial
(Back to Basics, Static Orb, Winter Orb) and the Karn plus Mycosynth Lattice
lock, whose Commander Spellbook result is mass land denial. Karn plus Lattice
is not infinite, so it does not count as a two-card infinite combo. The deck's
speed alone would fit bracket 1 (it wins by turn 9 in 6.6% of games, counting
its marked Karn plus Lattice win and the kill clock), so the list, not the
speed, sets the estimate, and the bar is bracket 4's 85%. The deck reaches six
mana by turn 6 in 73.9% of games, 11.1 points short. Plus 2 lands (78.4%) or
swapping 3 interaction cards for rocks (80.1%) each helps meaningfully, but
neither gets there alone; swapping 2 tutors for rocks also drops Karn plus
Lattice by turn 10 from 7.9% to 3.3% of games, which the report shows next to
it.

## Bracket estimate

After the games, the check says which Commander bracket the deck plays like,
using Wizards of the Coast's bracket criteria (beta; checked on 6 December
2026: the turn expectations of 21 October 2025, the Game Changers list as
updated on 9 February 2026, and the definitions of 11 February 2025):

| Bracket | Play at least | Game Changers | Mass land denial | Extra turns | Two-card infinite combos |
|---|---|---|---|---|---|
| 1 Exhibition | 9 turns | none | no | none | no intentional ones |
| 2 Core | 8 turns | none | no | a few, not chained | no intentional ones |
| 3 Upgraded | 6 turns | up to 3 | no | a few, not chained | none early in the game |
| 4 Optimized | 4 turns | any | yes | yes | yes |
| 5 cEDH | any turn | any | yes | yes | yes |

Wizards' combo rule is about two-card **infinite** combos, not every two-card
combo, so only combos with an infinite result count toward the bracket. Other
two-card combos are listed for information.

The estimate is the highest bracket any of these pushes the deck to, and it
always reads "plays like **at least** bracket N, because ...", with the cards:

- **Game Changers**, from Scryfall's `game_changer` flag (no list is kept in
  this project). One to three: at least bracket 3. Four or more: bracket 4.
- **Mass land denial**, by card text, following Wizards' definition: cards that
  destroy, exile or bounce lands en masse, keep lands tapped (Winter Orb, Static
  Orb, Back to Basics), or change what lands produce (Blood Moon). Bracket 4.
  Every match is listed with its reason, because a text pattern can be wrong.
- **Extra turns**, by card text: at least bracket 2. Whether you chain them is
  intent and is not judged.
- **Two-card infinite combos**, from [Commander Spellbook](https://commanderspellbook.com)'s
  bulk data: a combo is infinite when one of its results is (Spellbook's result
  names, such as "Infinite mana"). Any in the list: at least bracket 3, since
  Wizards keeps intentional ones out of brackets 1 and 2. Spellbook's own
  bracket tag (Ruthless, Spicy and so on) is shown with each combo as
  information and does not decide anything.
- **Infinite combos early in the game**, from the simulation: bracket 3 allows
  no two-card infinite combos early in the game. A combo counts as early when
  it is ready by turn 6 (bracket 3's "play at least 6 turns") in 25% or more of
  games. Early: bracket 4.
- **Combos whose result is mass land denial** (Spellbook's result names, such
  as Karn plus Mycosynth Lattice): bracket 4, like any other mass land denial.
  Counting a combo's land lock as mass land denial is this tool's reading, and
  the report says so.
- **Speed**, from the simulation: the first turn the deck wins, by whichever
  comes first of a milestone marked as its win (`win: true`, or "How the deck
  wins" in the app), a two-card combo that wins on its own, or the
  [kill clock](#what-the-report-contains) (every opponent out). A deck is too
  fast for a bracket when it wins within the bracket's turns (turn N itself
  included) in 25% or more of games. The speed bracket is the first one that is
  not too fast. Because the kill clock always runs, speed is always measured,
  even when you mark no win.

Each two-card infinite combo and each two-card combo that wins on its own (up
to 10 per deck, wins first) becomes a milestone of its own. It is ready when:

- each piece is in a zone Spellbook says the combo can start from (hand,
  battlefield, command zone, graveyard, exile or library); a battlefield piece
  still in hand or the command zone counts if it can be cast now;
- the card states and prerequisites the tool can read hold: summoning sickness
  (or haste), power, +1/+1 counters, untapped pieces, how many permanents of a
  type you control, a creature that can attack, creatures to tap for mana, life
  totals against a number or the opponents, opponents left, cards in hand, a
  land drop left, a library that is not empty;
- the mana you have pays, in one go and through the same exact colour matching
  as everything else, for the pieces still to cast plus Spellbook's mana needed.

A piece that only works from hand (an instant or sorcery, say) is held in hand
rather than cast for value. Conditions true in any goldfish (nobody blocks) are
listed as such, and anything the tool cannot read ("You have a way to draw a
card") is listed with the combo as **not simulated, assumed met**, so you can
judge it. Over all 3998 two-card combos in Spellbook's data today, 30% of
conditions are checked, 6% are true in any goldfish and 64% are assumed met;
37% of combos have nothing assumed. These milestones feed the estimate, not the
verdict or the experiments.

You give your own bracket (the app requires it, with a Not sure option). Your
bracket sets the on-track bar; when the estimate is higher, the report says so
at the top with the reasons. When you are not sure, the estimate sets the bar.

What it cannot see, also printed with every estimate:

- Wizards says a bracket is about intent, and that one fast game does not move
  a deck up. Theme, win conditions and how you play are yours to judge.
- A goldfish has no opponents to block, remove or race, so the speed is how
  early the deck can win when nobody stops it, not when real games end. Real
  games run longer, so the speed part leans toward a higher bracket.
- The kill clock counts combat damage, commander damage, poison, damage and
  life loss aimed at opponents, milling, "loses the game" cards, and the
  alternate wins the tool can read. Card
  text it cannot read is listed with each card, so a deck that wins through
  something unread (a Tier 1 card, say) looks slower than it is: mark that win
  as a milestone.
- Mass land denial and extra turns are found by card text, and every match is
  listed.
- Combo prerequisites the tool cannot read are assumed met and listed with
  each combo.
- With no combo data (offline with nothing cached, or the download failed) the
  check says two-card combos were not checked.

## Your goal: where the deck is at, lower it, more consistency or more power

Before the check runs, the app asks what you want to find out (`--goal` on the
command line, `goal` in the config). The answer comes first in the report,
built on the check's own numbers. Every recommendation says what it rests on:
Wizards' bracket rules, a measurement (the changed list played over the same
shuffles as yours, game for game, with a 95% interval), the deck check's
findings, or a suggestion the tool did not play.

Every goal starts from the same scorecard: the bracket the deck plays like,
how soon it wins (the turn half its games are won by, and the share won within
each bracket's turns), how many milestones are on track, mulligans, screw,
flood, colour screw and turns where nothing was cast.

**Where the deck is at** (`assess`) adds the check's problems and warnings,
what is already working, and a pointer when the deck plays above or below the
bracket you picked. It plays nothing beyond the check itself.

**Lower its power level** (`lower`) aims for a bracket: the one you choose,
else the one you picked when the deck plays above it, else one below the
bracket it plays like.

1. The cuts the bracket rules require: Game Changers past the bracket's limit
   (in bracket 3, the ones measured to speed the deck most go), mass land
   denial in brackets 1 to 3, extra-turn cards in bracket 1, and one piece of
   each two-card infinite combo in brackets 1 and 2 (the piece in the most
   such combos, else the one measured to speed the deck most). The commander is
   never cut: a rule it breaks itself is reported as something no cut can fix.
2. Up to 12 cards are each cut alone and measured: Game Changers, combo pieces,
   then the cards in hand by turn 3 most often in the games the deck wins
   soonest (that ranking only picks what to measure). A cut card's slot gets a
   plain stand-in of the same job: a 2 mana rock for ramp, a draw two for card
   draw, a basic land for a land, a blank spell of the same mana value for
   anything else. So each result is the most that cut can slow the deck; a
   weaker real card in its place slows it less.
3. The cut list: the required cuts, plus the cards measured to slow the deck
   most until the speed looks 3 points under the target bracket's limit, all
   played together over the same shuffles (up to 3 lists, 10 speed cuts). The
   result is a measured bracket estimate of the cut deck, not a sum of the
   single cuts. Your milestone cards are cut only when a rule requires it.

When the deck already fits the bracket you aim for, the cards measured to speed
it up most are listed instead.

Consistency and power are separate questions with separate answers: a deck
can hit its milestones in more games without winning sooner, and win sooner
while missing them more often. Both stay inside a bracket: the one you choose,
else the one you picked, else the one it plays like. If the deck already plays
above it, the cuts that bracket's rules require come first.

Both look for **cards that do nothing measurable**: up to 8 spells that sit in
hand most often (drawn by the focus turn in at least 5% of games, not milestone
cards, not held interaction, and only cards whose text the simulator reads in
full) are each cut alone for a blank card of the same mana value. Up to 5 whose
cut changed nothing are then swapped together and played again. A card is never
judged by swapping it straight for a rock: in a goldfish, more ramp nearly
always helps, so that would flag your finishers. Cards that sit in hand but are
only partly read are listed, not judged.

**Make it more consistent** (`consistency`) is judged by your milestones: the
share of games that reach each one by its target turn (or its average turn when
it has none), not how soon the deck wins.

1. The check's findings that point to a change that tests well: lands, colours,
   card draw and tutors. Interaction is left out: a goldfish only sees what it
   costs, never what it is worth.
2. The cards that do nothing, swapped together once for plain 2 mana rocks and
   once for plain draw twos; the one that helps the milestones more is
   recommended, and both results are shown.
3. A caution when the deck is near or over the bracket's speed limit: a more
   reliable deck also wins early more often.

**Raise its power level** (`power`) is judged by how soon the deck wins: the
average winning turn and the share of games won by the bracket's turn. You may
aim above the bracket it plays like, as the bracket to go up to.

1. The check's experiments (land count, colours, card draw, tutors) that bring
   the average win at least 0.1 turns sooner, outside its 95% interval and
   inside the land count you want. One that makes a milestone meaningfully less
   reliable is shown as a trade-off. Swapping interaction for rocks is left
   out, for the reason above.
2. The cards that do nothing, swapped together for plain 2 mana rocks, judged
   on how soon the deck wins.
3. Room in the bracket, listed and not played: the Game Changers the bracket
   still allows in your colours (the 15 most played, by EDHREC rank from
   Scryfall), up to 8 two-card combos you are one card away from (bracket 3
   and up, from Commander Spellbook, the most popular first; bracket 3 allows
   them only when they are not ready early), and how close the deck's speed is
   to the bracket's limit.
4. A pointer to the consistency question when the check found a consistency
   problem.

A measured change counts when it is outside its 95% interval and at least 0.5
points of games or 0.02 turns: a stand-in card is not alike in every tie the
simulator breaks, so a few games differ even when a card does nothing. Single
cards are measured over up to 4,000 games each, cut lists and packages over up
to 10,000. These numbers, like the check's, are judgement calls; they are in
`src/goldfish/advice/thresholds.py` and printed with the advice.

## The app

`goldfish serve` runs a small local web server (FastAPI) on your own computer
and opens the app in your browser. It listens on 127.0.0.1 only and refuses
requests addressed to any other host name. There are three steps:

1. **Deck**: paste a list or a deck link, then pick the commander (and partner
   or background) if the list does not mark one. Unmatched names, legality
   problems and anything left out (sideboard, maybeboard) are shown here. Then
   pick your Commander bracket, or Not sure, and what you want to find out:
   where the deck is at, how to lower its power level, how to make it more
   consistent, or how to raise its power level, with the bracket to aim for
   (both required to go on). The Game Changers, mass land denial, extra turns and two-card infinite
   combos in the list are shown as you pick.
2. **Strategy**: your milestones and their target turns (a turn such as 5, or
   a range such as 4-6), each marked as a step in the strategy or how the deck
   wins, the on-track bar (from your bracket; you can change it by hand), the
   lands you want to run (such as 36-38), games, horizon, seat and seed, and a
   table to change any card's
   role (for example, mark a card as removal so it is held, or as a payoff so
   it is cast early).
3. **Report**: the answer to what you asked (the scorecard, the
   recommendations with what each rests on, the cut list or the cards measured
   one at a time, and how it was worked out), then the bracket estimate and its reasons (with the speed table, the
   early infinite combo check, and each two-card combo with how often it was
   ready and which of its conditions were checked or assumed), the verdict,
   each milestone against its target, the kill clock, the findings, the land
   count sweep, the experiments, the stall chart, the cards that got stuck,
   roles, and the method, with the seed and a JSON download. Every chart has a
   table view.

**Compare** plays two lists over the same shuffles and shows the difference per
milestone with 95% intervals.

**Card and combo data.** Only the very first start on a computer downloads
anything before you can work: the Scryfall bulk data (about 26 MB), which the
page needs before it can read a list, and the Commander Spellbook combo data
(about 35 MB), which only the bracket estimate needs. After that:

- The server starts at once with the copies saved on disk, of any age. A copy
  over a day old is refreshed in the background and swapped in when the new one
  is ready; nobody waits for it.
- If a download fails, the saved copy stays in use, the page says so with the
  date of the copy it is using, and the server tries again by itself after 1,
  5 and 15 minutes and then every hour. "Try the download again now" (or
  "update card and combo data" in the footer) retries at once.
- A check started during the very first combo download waits up to 5 minutes
  for it; past that, the check runs and says two-card combos were not checked.
- `--offline` never downloads, and uses whatever is saved.

The combo data is not shipped with the tool: Commander Spellbook's data would
need its maintainers' permission to redistribute.

The page itself is built from `web/` (React and TypeScript) into
`src/goldfish/web/`. The built files are checked in, so running the app needs
no Node.js. To change the page, see
[Working on the code](#working-on-the-code).

## How it decides things

The rules the simulated player follows are stated in every report.

- **Mulligans** (London). Multiplayer: the first mulligan is free (rule 103.5c).
  Keep a first 7 with 3 to 5 lands, a second 7 with 2 to 5, a 6 with 2 to 4,
  anything at 5 or fewer. Two player: keep a 7 with 2 to 5, a 6 with 2 to 4.
  Cards go to the bottom to move the land count toward the middle of the keep
  range, then highest mana value first. The keep rule judges the hand you would
  keep after bottoming.
- **First draw**. Multiplayer: nobody skips it (rule 103.8c). Two player: the
  starting player does (103.8a).
- **Lands**: play an untapped land if it lets you cast something you otherwise
  could not this turn; otherwise a tapped land; among equals, the land making
  the colour you have fewest sources of. Conditional lands (check lands, fast
  lands, slow lands, reveal lands, bond lands) are evaluated against the actual
  board. Fetches crack immediately and thin the library.
- **Casting**: rocks that pay for themselves first (Sol Ring), then the
  commander, milestone cards and payoffs, then other ramp, then draw and tutors,
  then everything else, biggest first. A rock goes down before a plan card when
  the plan card stays castable afterwards. Removal and counterspells are held;
  damage aimed only at players is cast like any other spell. An Aura waits for
  a creature to put it on. A spell that costs less by itself (The Great Henge,
  by your greatest power) is judged at what it costs now.
- **Card flow**: what to discard (to an effect, a cost or down to seven) is
  a land when the hand holds more than one, or nothing else; otherwise the
  costliest spell. Scry and surveil keep a card on top when it is wanted soon:
  a land while your lands (on the battlefield, in hand and kept) are fewer than
  the costliest spell in hand needs (at least 4, at most 7), a milestone card,
  or a castable spell costing at most two more than your lands; the rest go to
  the bottom or the graveyard. Looking at the top cards and taking some
  (Impulse, Collected Company) takes a milestone card first, then a land when
  the hand has none, then the soonest castable spell; onto the battlefield, the
  costliest. Cards exiled by an impulse draw (until their window ends), the top
  of the library (Courser of Kruphix, Bolas's Citadel) and lands in the
  graveyard (Crucible of Worlds) are played before cards in hand of the same
  priority. Bolas's Citadel pays life only while that leaves you 10 or more.
- **Cycling**: a landcycler is cycled for the land your colours need most when
  the hand holds no land, at the start of the main phase when no land can be
  played and at the end of your turn with mana left over. Other cycling is
  used at the end of your turn, with mana left over, on a card you will not
  use: a land beyond what your hand needs (six lands at least), held removal,
  or a card with no castable cost.
- **Optional costs** ("you may pay {1}. If you do, draw a card"): mana is paid
  when it is there (Treasures are kept), a discard is made when the hand has a
  card (your least needed), and a sacrifice uses a token (never a Treasure or
  a card) or, for a land, a tapped land first.
- **X spells** whose X is not the kill (draw X, enters with X counters) are
  cast after your other spells, with all the mana left as X (at least 1).
- **Modal spells**: "choose one" takes the mode most useful in a goldfish: one
  toward a win (damage, poison, milling) first, then cards (draws, searches,
  returns), then mana and the board (Treasure, tokens, counters, pumps), then
  anything else. "Choose two" takes the best two. "Choose one or more", "one
  or both" and "any number" use every mode, and Akroma's Will uses both, as
  your commander is usually out by then. A trigger's modes (Felidar Retreat)
  are chosen the same way. A card whose modes are all removal is held like
  removal.
- **Copies**: the abilities a spell's casting triggers wait together and
  resolve before it: those that copy that spell first (Echoes of Eternity),
  then those that copy every spell you control (Ulalek, doubling the copies
  there are), then the rest, so a copy of every waiting trigger finds the
  others still there. A copy of a permanent spell enters as a token copy with
  its own entering abilities. A token copy or clone copies your best permanent
  it may: a milestone card first, then the highest mana value, then the most
  power; a clone is cast only when there is something to copy. The legend rule
  keeps the card over a token copy. Trigger doublers (Panharmonicon, Roaming
  Throne, Echoes of Eternity) and token doublers (Doubling Season) multiply as
  the rules say.
- **Mana tokens**: Eldrazi Spawn and Scions are sacrificed for {C} like a
  Treasure, even while summoning sick, and still attack.
- **Mana from odd places**: an altar (Ashnod's Altar) sacrifices tokens only,
  never a card, and a Spirit Guide is exiled from the hand; both only when a
  spell needs that mana, and after the sources that stay (lands, rocks,
  dorks), with Treasures. Chrome Mox exiles the
  coloured card in hand the deck needs least, and Mox Diamond is cast only
  with a land in hand to discard. "Choose a colour" (Coldsteel Heart, a
  Thriving land's second colour) names the colour the deck's costs ask for
  most. Lands that need others (Urza's Tower, the Verges, Mystic Sanctuary)
  check the board when they are played or tapped. Untapping lands (Frantic
  Search) and playing an extra land this turn (Explore) happen as the spell
  resolves.
- **Counters**: replacements that add counters (Hardened Scales) apply
  before those that double them (Doubling Season), the order that makes the
  most, each time counters are put on a permanent and on the counters it
  enters with (a planeswalker's loyalty too). Riot takes haste when the
  creature arrives before combat on your turn with power 3 or more, and a
  +1/+1 counter otherwise. An ability that removes +1/+1 counters (Walking
  Ballista) is used only when its damage knocks an opponent out then, since
  the counters attack every turn otherwise; other counters (Dragon's Hoard's
  gold) are spent freely.
- **The graveyard**: a return to the battlefield (Reanimate, Sun Titan, Animate
  Dead) takes a milestone card first, then the highest mana value, and its own
  entering abilities happen; a return to the hand takes a land when the hand
  has none, otherwise the spell the deck most wants, as a tutor does. A spell
  that only returns a card is cast only when there is one to return. Entomb
  puts a creature in the graveyard when the deck can bring creatures back,
  otherwise the card with the highest mana value. A card you may cast from the
  graveyard (flashback, jump-start, retrace, escape) is a candidate like a card
  in hand; unearth, embalm, eternalize and encore use the mana left once
  nothing else can be cast, the biggest creature first, unearth and encore
  only before combat.
- **Finishers are held**: a team pump (Overrun, Craterhoof Behemoth) is cast
  only when it makes this turn's attack knock out an opponent who would
  otherwise survive. An X spell whose X is the kill (Exsanguinate) waits until
  the most X the mana allows knocks someone out, then is cast with that X. A
  storm spell goes after everything else castable that turn, and is copied once
  for each spell cast before it.
- **Planeswalkers**: each turn a walker uses an ability that wins or makes a
  player lose if it can; otherwise its best plus ability; otherwise a minus
  ability that leaves it alive. A minus X ability is never used.
- **Abilities with mana left over**: pump abilities go before combat; after
  combat the rest are used with what is left, those that move toward a win
  first, then those that build a board (tokens, counters), then draws.
  Treasure is spent on them only for an ability toward a win.
- **Combat**: after the main phase, every creature that can attack does
  (untapped, no summoning sickness unless it has haste, not a defender). Nobody
  blocks. Each attacker hits the opponent closest to losing to its damage, by
  life, poison or 21 commander damage, judged by playing the damage out. Tokens
  made tapped and attacking join the attack. Equipment is attached before combat
  with mana left over from casting. Skullclamp goes on a creature token its
  -1 toughness kills, for its two cards, when nothing else can be cast; never
  on a card. Double strike, lifelink, infect, toxic and
  poisonous count. All combat damage is dealt at once; the triggers it sets off
  ("whenever a creature you control deals combat damage to a player") come after.
- **Triggers** go into a queue and resolve in the order they fired, so one
  trigger can set off another (Sanguine Bond with Exquisite Blood). A turn
  stops resolving triggers after 3,000, so a loop that never kills ends.
- **Board limit**: a game keeps at most 500 permanents on your battlefield;
  past that no more tokens are made. A board that size has killed the table
  long before, and the limit stops a loop that makes tokens without end from
  using all the memory. Games that reach it are counted in the report's
  warnings and under the kill clock, with their numbers and the seed.
- **Turn order**: untap, upkeep (upkeep triggers), draw, main phase (main phase
  triggers, then casting), planeswalker abilities, combat (beginning of combat
  triggers, pumps, attack, damage, then damage triggers), second main phase
  (spells drawn or exiled during combat, abilities with mana left over,
  cycling), end step (end step triggers), cleanup
  (discard to seven, into the graveyard). Then each opponent takes a turn that
  only matters to your cards: their upkeep ("each player's upkeep" triggers),
  their draw (an opponent with an empty library loses), their end step.
- **Zones**: spells go to the graveyard after they resolve, and so do
  sacrificed or cracked permanents; a commander goes back to the command zone;
  tokens vanish. Exile and the graveyard are tracked for combos that need them.
- **Commander tax** is not modelled: nothing removes a commander in a goldfish.

### Mana is a matching, not a count

Castability is decided by exact bipartite matching of mana units to coloured
pips, with generic mana paid from what is left. A land that makes W or U pays
one pip, not one of each. Signets and other `{1}, {T}: Add ...` filters,
filter lands with a hybrid input, `{2}` inputs (Cabal Coffers), "three mana of
any one colour" sources, hybrid and `{2/W}` pips, and floating mana inside a
main phase are all handled exactly. See `src/goldfish/mana/payment.py`.

## Fidelity tiers

Every card reports the tier that handled it, in the text report, the HTML
report and the JSON. Nothing is approximated silently: each card lists what was
ignored or simplified.

The report also says how much of the deck's card text is read: how many
non-basic cards (counting copies) are read in full, in part (a note says some
of their text is not modelled) and not at all, naming the last two groups. A
deck check with any card not read in full opens its caveats with that count,
so a verdict on a deck the tool only partly understands says so. Notes that
record a deliberate simplification (life payments, X paid as 1) do not count
as unread text.

Text that only acts on opponents is read as such and set aside, with a note
saying why it has no effect in a goldfish: removal and counters on a creature
or land ("when it enters, destroy target creature an opponent controls"),
removal Auras ("enchanted creature gets -2/-2"), opponents sacrificing (Grave
Pact, Sheoldred, Whispering One's upkeep), evasion and blocking rules ("all creatures able to block it do so", "can't be
blocked", annihilator, ward), what opponents may not do ("your opponents can't
cast ..."), their hands and turns (Thought-Knot Seer, Emrakul, the Promised
End), and wishes (Commander has no cards outside the game). Such a card counts
as read. Text that gains you something from what opponents do (Rhystic Study,
It That Betrays) is different: that value is real and the goldfish cannot see
it, so the card stays unread.

- **Tier 1: numbers only.** Cast as a generic N-drop; its text is ignored. A
  creature still attacks with its printed power, toughness and keywords, and
  its behaviour says so ("generic 4-drop (threat): attacks as a 4/4 with
  flying; other card text ignored"). Payoffs the tool cannot read and
  opponent-triggered draw land here; stax that only restricts opponents is
  set aside instead (see above).
- **Tier 2: role from card data.** Typed Scryfall fields plus narrow regexes give
  a role (land, mana rock, mana dork, land ramp, ramp, ritual, card draw, tutor,
  removal, threat, other) and a set of modelled effects: mana abilities
  (including filter lands with a hybrid input and inputs of {2}, as on Cabal
  Coffers and Nykthos), mana worked out from the board each time it is needed
  (counted, as on Gaea's Cradle, Elvish Archdruid and Karametra's Acolyte; its
  colour from the board, as on Reflecting Pool, Mox Amber and Bloom Tender;
  under a condition, as on Temple of the False God, Mox Opal and the Tainted
  lands; spent only on some spells, as on Cavern of Souls, Delighted Halfling
  and Eldrazi Temple), mana abilities given to your lands or creatures
  (Chromatic Lantern, Urborg, Prismatic Omen, Cryptolith Rite), Auras that
  enchant a land and add to its mana (Wild Growth, Utopia Sprawl, Fertile
  Ground; an untapped land of the type it needs first), extra mana when a land
  or creature is tapped (Zendikar Resurgent, Leyline of Abundance), "produces
  twice as much" (Mana Reflection, Nyxbloom Ancient), rocks that do not untap
  (Mana Vault, Grim Monolith), Fabled Passage untapping its land with four
  lands, draw,
  land search (including lists of basic types, as on Farseek), sacrificing a
  card to fetch lands (Sakura-Tribe Elder, Wayfarer's Bauble, Myriad
  Landscape), battle lands entering untapped with two basics, cost reducers
  (a colour, card types, a creature type or the type chosen as it enters, as
  on the Medallions, Foundry Inspector and Herald's Horn; the chosen type is
  the deck's most common creature type), additional costs of sacrificing a
  permanent (a token goes first, then the least needed), tutors (milestone cards
  first), Treasure, extra land drops, upkeep draw, mana a trigger adds (Lotus
  Cobra's landfall); damage and life loss to each opponent or one, life gain,
  creature tokens (with haste when they have it), on cast, on entering, at upkeep
  or at the end step; sacrificing a card for cards or tokens once it has nothing
  better to do (Mind Stone once the hand holds no castable spell); creature bodies (power from a `*` rule where it counts lands,
  creatures, artifacts, cards in hand or the graveyard), haste, double strike,
  infect, toxic, poisonous, lifelink, defender, +1/+1 counters on entering;
  anthems and lords (by creature type), Equipment and Auras that boost or grant
  infect, lifelink, double strike or haste (Swiftfoot Boots and Lightning
  Greaves move to the strongest creature that only summoning sickness keeps
  home), haste for your creatures.
  Card flow: drawing and discarding (yours, an opponent's or each player's),
  wheels (Wheel of Fortune, Windfall, Timetwister), putting cards back, scry,
  surveil and putting the top cards back in any order (Ponder), looking at
  the top cards and taking some (Impulse, Collected Company, Grisly Salvage),
  impulse draws (exiled cards you may play for a while), playing from the top
  of the library or lands from the graveyard, Bolas's Citadel's life payment,
  discarding as an additional cost, cycling and landcycling, optional costs
  before "if you do", what a land does as it enters (a Temple's scry), lands
  that sacrifice themselves as they enter to fetch (Riveteers Overlook), X
  spells that draw or put counters, and triggers on "one or more" things
  entering or dying or that fire only once each turn.
  Copies and doubling: copies of the spell being cast (Echoes of Eternity,
  Ulalek, Fused Atrocity), copies of your waiting triggers (Ulalek), token
  copies (Kiki-Jiki, Mirrorpool, Helm of the Host's equipped creature),
  clones (Clone, Spark Double, Phyrexian Metamorph), the legend rule, trigger
  doublers (Panharmonicon, Roaming Throne, Echoes of Eternity) and token
  doublers (Doubling Season, Parallel Lives). Eldrazi: Spawn and Scion tokens
  as mana, cast triggers by mana value (Kozilek's Unsealing), cost reducers
  with a mana value floor (It That Heralds the End), for the first spell each
  turn (Conduit of Ruin) or on a land (Eye of Ugin), "each permanent you tap
  for {C} adds an extra {C}" (Forsaken Monument), anthems and triggers by
  colour ("colorless creatures you control get +2/+2"), drawing up to seven
  (Kozilek, the Great Distortion) and exiling the top of a library as a mill
  (Ulamog). Searches in triggered and activated abilities (Sword of the
  Animist, Conduit of Ruin's tutor to the top), and "modified" creatures.
  Counters: replacements that add or double them (Hardened Scales, Doubling
  Season, Branching Evolution, Winding Constrictor), more on creatures as they
  enter (Metallic Mimic, Renata), riot (Rhythm of the Wild), evolve, doubling
  the counters on a permanent (Kalonian Hydra), removing counters as a cost
  (Walking Ballista, Dragon's Hoard), other kinds a card enters with (Wishclaw
  Talisman), triggers on counters being put, and counters put on the creature
  an Equipment or Aura is on, on "that creature", on attackers or on a
  creature type. The graveyard: returns to the hand, the battlefield or the
  top of the library (Eternal Witness, Sun Titan, Reanimate, Splendid
  Reclamation, Life from the Loam), reanimation Auras (Animate Dead,
  Necromancy), Whip of Erebos's haste and exile, milling yourself, searches
  that put a card into the graveyard (Entomb, Buried Alive), flashback (with a
  life payment too), jump-start, retrace, escape (and "sacrifice it unless it
  escaped"), unearth, embalm, eternalize and encore. Graveyard hate aimed at
  opponents (Bojuka Bog, Tormod's Crypt) is set aside.
  The ways to win: damage and life loss to each opponent or one, poison
  counters, proliferate (poison and counters on your permanents), milling,
  making opponents draw, "loses the game", "you win the game" with its
  condition (control N things, N life, N counters on it, devotion against your
  library, and so on), Laboratory Maniac style wins, Approach of the Second Sun,
  storm copies, X spells, team pumps and creature tokens (with the keywords and
  abilities they are made with). These are read on cast, on entering, from
  triggers (upkeep, combat, attacks, combat damage, enters, dies, casts, life
  gained or lost, draws, counters put, proliferate, end step; a trigger may pick
  creatures by type, keyword, "power 4 or greater" or the chosen type, and
  magecraft counts the spells you cast) and from activated
  and planeswalker loyalty abilities. An amount can be a count ("for each
  creature you control", "your devotion to black", "half their library").
  Mana from odd places: Spirit Guides, Chrome Mox, Mox Diamond, altars that
  sacrifice tokens (Ashnod's Altar), Everflowing Chalice, "choose a colour"
  (Coldsteel Heart, the Thriving lands), Urza's lands together, the Verges,
  extra mana from a land type (Crypt Ghast) and better Treasures (Goldspan
  Dragon). Untapping lands (Frantic Search), an extra land this turn
  (Explore), lands that count others of their type (Mystic Sanctuary), spells
  that cost less by themselves (The Great Henge), modal spells and modal
  triggers ("choose one", "one or more"), Skullclamp, and conditions such as
  "if you control no Snakes" (Ophiomancer).
- **Tier 3: your script.** A Python file per card for the handful of cards your
  deck turns on. It replaces the Tier 2 behaviour for that card.

### Writing a Tier 3 script

Put a `.py` file in your scripts directory (`--scripts DIR` or `scripts_dir` in
the config). Example, `card_scripts/grand_arbiter_augustin_iv.py`:

```python
from goldfish.mana import U, W

CARD = "Grand Arbiter Augustin IV"
DESCRIPTION = "white and blue spells cost {1} less each"

def _reduction(card):
    return (1 if card.colours & W else 0) + (1 if card.colours & U else 0)

def on_resolve(game, cid):
    game.add_cost_reduction(_reduction)
```

Optional names: `ROLE` (cast priority), `KEEP_TIER2 = True` (keep the parsed
behaviour as well), `MANA = [["W"], ["U"]]` (tap options; `[["C", "C"]]` is Sol
Ring, `"WUBRG"` is any colour), `ETB_TAPPED`, `on_resolve(game, cid)`,
`on_upkeep(game, cid)`. The `game` object offers `draw(n)`,
`add_cost_reduction(fn)`, `search_library(pred, dest, tapped)`,
`create_treasures(n)`, `create_creature_tokens(n, power, kinds, haste)`,
`add_counters(cid, n)`, `add_land_drops(n)`, `battlefield_names()`,
`hand_names()`, `graveyard_names()`, `lands_on_battlefield()`, `card(cid)` and
`turn`. Land scripts are not supported in v1.

## Comparing two lists

```
uv run goldfish compare examples/azorius_arbiter.txt examples/azorius_arbiter_more_lands.txt --config examples/azorius_arbiter.yaml
```

Both libraries are laid out over the same slots: shared cards take the same
slots and swapped cards fill the rest in the same order (lands against lands,
then by mana value). Every game uses one seed for both decks, so each game plays
A and B from the same shuffle and they differ only where the swapped cards land.
Differences are measured game by game, which makes the intervals much tighter
than two independent runs would give. When the libraries differ in size (adding
a partner, say) pairing is impossible; the report says so and uses independent
statistics.

## Validation

`uv run pytest` runs the suite. It includes the check that the opening hand
distribution matches the hypergeometric closed form
`P(k) = C(L, k) C(N - L, 7 - k) / C(N, 7)`, run through the engine's own opening
hand code at library sizes 99 and 98 (the commander starts in the command zone,
so the library is never 100). Also: an all-Island deck always casts a one mana
blue commander on turn one, a deck with no lands never casts anything, `{W}{U}`
is not castable off two Plains, a W/U dual pays only one pip, a Signet cannot
pay for itself, and Gilded Lotus makes three of one colour.

## Non-goals

This tool is not a rules engine, and it should not be mistaken for one.

- No opponents who act. Since the kill clock was added, opponents exist as life
  totals, poison counters, commander damage taken and a library, and they take
  a turn that only draws a card, but they never cast anything, block, remove
  anything or gain life. Your own life total starts at 40 and only changes
  through your own cards (life gain, lifelink, damage to each player); life
  payments (shock lands, painlands, Phyrexian mana) are still treated as free.
  The first version left combat and life totals out altogether; they were added
  so the tool can say how fast a deck kills a table that does nothing.
- No stack, no priority, no instant speed responses, no counterspells resolving.
  Removal and counterspells are held, never cast.
- It does not handle cascade, extra turns, extra combats, complex replacement
  effects or layers.
- It will not notice that two of your own cards turn each other off. Hushbringer
  stops creature enters-the-battlefield triggers, which blanks Thassa's Oracle;
  a mana and tempo model cannot see that and does not claim to.
- Fringe and combo decks get numbers that are structurally right and
  strategically shallow. Tier 3 scripts are the escape hatch.

## Known limitations of Tier 2

Each of these shows up as a note on the affected card.

- Modal double faced cards with a land back are played as lands only when no
  other land is in hand, and their front face is never cast.
- X spells whose X is the kill wait for it (see "Finishers are held"), and
  those whose X draws or puts counters are cast last with all the mana left;
  any other X is paid as 1. Split cards cast the first castable half. Adventure
  halves are not modelled.
- Rituals are cast only when they enable another spell.
- Triggers on what opponents do (Rhystic Study, Smothering Tithe) never fire,
  apart from their upkeep and their draw.
- Mana abilities whose costs are not `{T}`, mana, life, sacrificing the card
  itself, exiling it from the hand (Simian Spirit Guide) or sacrificing a
  creature to an altar (Ashnod's Altar, tokens only) are ignored (exerting,
  discarding). Lion's Eye Diamond is never used. Abilities whose output is not
  understood fall back to Scryfall's `produced_mana` as one mana of any of
  those colours. A filter's coloured input ({R/W}) and each mana of an input of
  2 or more come from lands, rocks and floating mana, never from another
  filter's output; inputs of 1 (Signets) may chain.
- Mana that is spent only on some spells pays for those spells and nothing
  else, never for abilities ("or activate an ability of ..." is left out). A
  restriction or an "activate only if" the tool cannot read leaves that
  ability out.
- "Choose a colour" as a card enters (Utopia Sprawl) names the colour the
  deck's mana costs ask for most. A land given a basic land type (Urborg,
  Prismatic Omen) gains its mana only: things that count the type do not see
  it. Doublers that add mana "of any type that land produced" (Zendikar
  Resurgent) or make "twice as much" (Mana Reflection) may give a land that
  taps for one of two colours one of each, not two of the one it made.
  "Exotic Orchard" style mana takes opponents' lands to make every colour.
- Mana Vault, Grim Monolith and Basalt Monolith are never untapped: paying to
  untap them costs at least the mana they make. Multikicker is paid once:
  Everflowing Chalice is always cast for {2}, with one charge counter.
- The discard-to-seven step ignores "no maximum hand size".
- Opponents never act, so they keep a full hand of seven: "the greatest number
  of cards a player discarded" (Windfall) is at least seven. "Target opponent
  draws" is read as each opponent drawing.
- A trigger on "one or more" things entering or dying fires once for each of
  them, not once for each batch.
- Class enchantments stay at level 1: the text of higher levels is not read.
- Triggers on cycling a card ("when you cycle it") are not modelled, and a
  castable spell with plain cycling is always cast, never cycled.
- Scry, surveil and digging follow the simple rules under "How it decides
  things", not a search for the best order.
- Boards with more than 512 combinations of choice sources (many Gilded Lotus
  style rocks at once) fall back to a partial search.
- Triggers on something the tool does not track (a creature becoming
  tapped, a spell being countered, "whenever you roll a die") are not modelled.
  Nor are triggers and anthems that pick creatures as "historic".
- Activated abilities whose cost is not mana, `{T}`, `{X}`, life, a loyalty
  change, removing counters from the card, or sacrificing the card itself or
  returning it to hand (discarding, sacrificing other permanents) are not
  modelled. A land or
  artifact that "becomes a creature" never attacks. A mana rock is sacrificed to
  its own ability for cards only once the hand holds no spell it could cast, not
  when a draw would be worth more than the mana.
- Cost reducers that grow ("for each") or take off coloured mana are not
  modelled, and nor are taxes ("cost {1} more"). Alternative costs ("you may
  sacrifice four Eldrazi Spawn rather than pay this spell's mana cost") are
  not modelled.
- Copies are capped at 64 for one spell: copies of the spell, and copies of
  triggers, each. Ulalek copies the other Ulalek triggers waiting too, so with
  Echoes of Eternity and the mana to pay each time the copies double without
  end, as they would in a real game. "Copy target instant or sorcery spell"
  (Twincast, Mirrorpool's second ability) is not modelled, nor are token
  replacements other than doubling (Chatterfang). A token copy of a plain
  token copies its power, types and keywords.
- Counters a player gets (energy, experience) are not changed by counter
  replacements. Toughness counts only for evolve and for bonuses that lower
  it (Skullclamp), since nothing damages your creatures; a token whose
  toughness is not known (made by a Tier 3 script) is compared by power alone.
- Opponents' graveyards are not kept, so "from a graveyard" returns from
  yours. A return names what it may take; a restriction other than "with mana
  value N or less" ("with power 2 or less") is noted and not checked.
  Abilities and triggers of cards in the graveyard (Reassembling Skeleton,
  Bloodghast) and "exile all graveyards" are not modelled, nor are flashback
  costs other than mana and life ("sacrifice three creatures"). An unearthed
  creature is exiled at the next end step, but not if it leaves another way
  first.
- A tutor finds the best card of the card types it names; other restrictions
  ("with mana value 7 or greater", "a colorless creature card") are noted and
  not checked. A search for a land type other than the basic ones (Maze's
  End's Gate) is not modelled.
- Optional costs other than mana, discarding or sacrificing ("you may exile
  ... If you do"), effects a player may
  avoid ("unless that player sacrifices a permanent"), "the life lost this
  way", coin flips, dice, emblems, Sagas' chapters and the minus X of a
  planeswalker are not modelled. Modes are chosen by fixed rules (see "Modal
  spells"), not for the board: Black Market Connections uses every mode each
  turn, its life loss too.
- An amount "for each" something the tool cannot count ("for each other
  attacking Goblin", "for each card exiled with it") leaves that effect out,
  never at its printed number.
- Your own poison counters and your own death are not tracked, and nothing
  stops you paying life you do not have.
- A creature whose power is a `*` rule the tool cannot read counts as power 0.
- Alternate wins other than the forms listed under Tier 2 are not modelled
  (each such card says so).

## Code layout

Each folder under `src/goldfish/` holds one kind of logic, and each package's
`__init__.py` docstring maps its modules.

| Folder | What it does |
|---|---|
| `config/` | Settings, milestones, combo requirements as plain data, whole numbers and ranges as players type them; the YAML config file |
| `mana/` | Colours, costs, mana sources and the exact payment matcher |
| `data/` | The Scryfall and Commander Spellbook bulk downloads and their cache |
| `deck/` | Decklist parsing, deck site importers, legality, the deck model |
| `cards/` | Turning a card's text into a model: lands, mana abilities, mana from the board and mana given to others, cost reductions, effects (card flow included) and their amounts and conditions, modal choices, searches, triggers, activated abilities, combat, playing from other zones, cycling, copies and doubling, counters, the graveyard, text that only acts on opponents, static wins, roles, Tier 3 scripts |
| `engine/` | The game: library and hand, land play, the mana pool, casting, resolution, card flow (draws, scry, digging, playing from other zones), cycling, the trigger queue, trigger and token doubling, copies and clones, counters, the graveyard, effects toward winning, finishers, abilities, zones, combat, the opponents and their turns, the kill clock, combo readiness, milestone tracking, the parallel runner |
| `combos/` | Spellbook combos made into milestones, and their prerequisites read into requirements |
| `brackets/` | The bracket criteria and the estimate: what the list says, speed, early infinite combos |
| `check/` | The deck check: on track, diagnostics, experiments, findings |
| `advice/` | The goal question: where the deck is at, lowering its power (rule cuts, speed cuts, the cut list), making it more consistent (judged by the milestones), raising its power (judged by win speed; room in the bracket) |
| `compare/` | Paired comparison of two lists |
| `report/` | Text, HTML and JSON reports, including the kill clock summary |
| `cli/` | The `goldfish` command |
| `server/` | The local web server behind `goldfish serve`, its routes and background data loading |

The page's source is in `web/src/` (one component per file: deck, the goal
question, strategy, report, the advice, compare, data status, charts).

## Notes for maintainers

### Working on the code

In the project folder:

```
uv sync                          # the tool plus the development tools (pytest, ruff)
uv run pytest                    # the test suite
uv run ruff check src tests      # the linter
```

**Changing the page** needs [Node.js](https://nodejs.org) 20 or later
(`winget install OpenJS.NodeJS.LTS` on Windows, `brew install node` on macOS).
In `web/`:

```
npm install                      # once, and after the page's dependencies change
npm run build                    # writes the page into src/goldfish/web/
```

Commit the rebuilt `src/goldfish/web/` along with your change in `web/`;
otherwise the app keeps serving the old page. While working on it,
`npm run dev` in `web/` serves the page with live reload and forwards `/api` to
the app, so run `uv run goldfish serve --no-browser` in a second terminal.

### Data and formats

- Scryfall changed its bulk format: the `oracle_cards` entry now offers
  `jsonl_download_uri` (gzipped JSON Lines) and no longer `download_uri`. The
  cache accepts either. Data is cached under `%LOCALAPPDATA%\mtg-goldfish`
  (Windows) or `~/.cache/mtg-goldfish`, overridable with `GOLDFISH_CACHE` or
  `--cache-dir`.
