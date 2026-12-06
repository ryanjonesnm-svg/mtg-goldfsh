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
uv run goldfish sim examples/azorius_arbiter.txt --config examples/azorius_arbiter.yaml --html out/report.html
```

All the commands and their options are under [Commands](#commands).

10,000 games take a few seconds: games run in parallel worker processes, and
because every game has its own seed the result does not depend on the split. A
full deck check, with its experiments, takes about 10 seconds.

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
| `goldfish check DECK` | The deck check: is the deck on track for its target turns, and if not, why. `DECK` can be a file or a deck link. |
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
milestone is off track) and `--no-experiments`. `--offline` also stops the check from downloading combo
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

## The app

`goldfish serve` runs a small local web server (FastAPI) on your own computer
and opens the app in your browser. It listens on 127.0.0.1 only and refuses
requests addressed to any other host name. There are three steps:

1. **Deck**: paste a list or a deck link, then pick the commander (and partner
   or background) if the list does not mark one. Unmatched names, legality
   problems and anything left out (sideboard, maybeboard) are shown here. Then
   pick your Commander bracket, or Not sure (required to go on); the Game
   Changers, mass land denial, extra turns and two-card infinite combos in the
   list are shown as you pick.
2. **Strategy**: your milestones and their target turns (a turn such as 5, or
   a range such as 4-6), each marked as a step in the strategy or how the deck
   wins, the on-track bar (from your bracket; you can change it by hand), the
   lands you want to run (such as 36-38), games, horizon, seat and seed, and a
   table to change any card's
   role (for example, mark a card as removal so it is held, or as a payoff so
   it is cast early).
3. **Report**: the bracket estimate and its reasons (with the speed table, the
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
  a creature to put it on.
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
  with mana left over from casting. Double strike, lifelink, infect, toxic and
  poisonous count. All combat damage is dealt at once; the triggers it sets off
  ("whenever a creature you control deals combat damage to a player") come after.
- **Triggers** go into a queue and resolve in the order they fired, so one
  trigger can set off another (Sanguine Bond with Exquisite Blood). A turn
  stops resolving triggers after 3,000, so a loop that never kills ends.
- **Turn order**: untap, upkeep (upkeep triggers), draw, main phase (main phase
  triggers, then casting), planeswalker abilities, combat (beginning of combat
  triggers, pumps, attack, damage, then damage triggers), second main phase
  (abilities with mana left over), end step (end step triggers), cleanup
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
"three mana of any one colour" sources, hybrid and `{2/W}` pips, and floating
mana inside a main phase are all handled exactly. See `src/goldfish/mana/payment.py`.

## Fidelity tiers

Every card reports the tier that handled it, in the text report, the HTML
report and the JSON. Nothing is approximated silently: each card lists what was
ignored or simplified.

- **Tier 1: numbers only.** Cast as a generic N-drop; its text is ignored. A
  creature still attacks with its printed power, toughness and keywords, and
  its behaviour says so ("generic 4-drop (threat): attacks as a 4/4 with
  flying; other card text ignored"). Most stax pieces, payoffs and
  opponent-triggered draw land here.
- **Tier 2: role from card data.** Typed Scryfall fields plus narrow regexes give
  a role (land, mana rock, mana dork, land ramp, ramp, ritual, card draw, tutor,
  removal, threat, other) and a set of modelled effects: mana abilities, draw,
  land search (including lists of basic types, as on Farseek), sacrificing a
  card to fetch lands (Sakura-Tribe Elder, Wayfarer's Bauble, Myriad
  Landscape), battle lands entering untapped with two basics, cost reducers
  (a colour, card types, a creature type or the type chosen as it enters, as
  on the Medallions, Foundry Inspector and Herald's Horn; the chosen type is
  the deck's most common creature type), tutors (milestone cards first), Treasure, extra land drops,
  upkeep draw; damage and life loss to each opponent or one, life gain, creature
  tokens (with haste when they have it), on cast, on entering, at upkeep or at
  the end step; creature bodies (power from a `*` rule where it counts lands,
  creatures, artifacts, cards in hand or the graveyard), haste, double strike,
  infect, toxic, poisonous, lifelink, defender, +1/+1 counters on entering;
  anthems and lords (by creature type), Equipment and Auras that boost or grant
  infect, lifelink, double strike or haste (Swiftfoot Boots and Lightning
  Greaves move to the strongest creature that only summoning sickness keeps
  home), haste for your creatures.
  The ways to win: damage and life loss to each opponent or one, poison
  counters, proliferate (poison and counters on your permanents), milling,
  making opponents draw, "loses the game", "you win the game" with its
  condition (control N things, N life, N counters on it, devotion against your
  library, and so on), Laboratory Maniac style wins, Approach of the Second Sun,
  storm copies, X spells, team pumps and creature tokens (with the keywords and
  abilities they are made with). These are read on cast, on entering, from
  triggers (upkeep, combat, attacks, combat damage, enters, dies, casts, life
  gained or lost, draws, counters put, proliferate, end step) and from activated
  and planeswalker loyalty abilities. An amount can be a count ("for each
  creature you control", "your devotion to black", "half their library").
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
- It does not handle cascade, extra turns, extra combats, copies of
  permanents, complex replacement effects or layers.
- It will not notice that two of your own cards turn each other off. Hushbringer
  stops creature enters-the-battlefield triggers, which blanks Thassa's Oracle;
  a mana and tempo model cannot see that and does not claim to.
- Fringe and combo decks get numbers that are structurally right and
  strategically shallow. Tier 3 scripts are the escape hatch.

## Known limitations of Tier 2

Each of these shows up as a note on the affected card.

- Modal double faced cards with a land back are played as lands only when no
  other land is in hand, and their front face is never cast.
- X spells are cast with X = 1, except those whose X is the kill (see
  "Finishers are held"). Split cards cast the first castable half. Adventure
  halves are not modelled.
- Rituals are cast only when they enable another spell.
- Triggers on what opponents do (Rhystic Study, Smothering Tithe) never fire,
  apart from their upkeep and their draw.
- Mana abilities whose costs are not `{T}`, `{1}`, life or sacrificing the card
  itself are ignored (filter lands with a hybrid input, for instance). Abilities
  whose output is not understood ("one mana of the chosen colour") fall back to
  Scryfall's `produced_mana` as one mana of any of those colours.
- Mana spending restrictions ("spend this mana only on ...") are ignored.
- The discard-to-seven step ignores "no maximum hand size".
- Boards with more than 512 combinations of choice sources (many Gilded Lotus
  style rocks at once) fall back to a partial search.
- Triggers on something the tool does not track (a creature becoming
  tapped, a spell being countered, "whenever you roll a die") are not modelled.
  Nor are triggers and anthems that pick creatures by colour or as "historic".
- Activated abilities whose cost is not mana, `{T}`, `{X}`, life, a loyalty
  change, or sacrificing the card itself or returning it to hand (discarding,
  removing counters, sacrificing other permanents) are not modelled. A land or
  artifact that "becomes a creature" never attacks. A card is sacrificed to its
  own ability only to win or to fetch lands, never to draw (Mind Stone).
- Cost reducers that grow ("for each"), count only the first spell each turn,
  or take off coloured mana are not modelled, and nor are taxes ("cost {1}
  more").
- "You may pay ... If you do" and other optional costs, effects a player may
  avoid ("unless that player sacrifices a permanent"), modal entering effects
  (all read modes are applied), "the life lost this way", coin flips, dice,
  emblems, Sagas' chapters and the minus X of a planeswalker are not modelled.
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
| `cards/` | Turning a card's text into a model: lands, mana abilities, effects and their amounts and conditions, triggers, activated abilities, combat, static wins, roles, Tier 3 scripts |
| `engine/` | The game: library and hand, land play, casting, resolution, the trigger queue, effects toward winning, finishers, abilities, zones, combat, the opponents and their turns, the kill clock, combo readiness, milestone tracking, the parallel runner |
| `combos/` | Spellbook combos made into milestones, and their prerequisites read into requirements |
| `brackets/` | The bracket criteria and the estimate: what the list says, speed, early infinite combos |
| `check/` | The deck check: on track, diagnostics, experiments, findings |
| `compare/` | Paired comparison of two lists |
| `report/` | Text, HTML and JSON reports, including the kill clock summary |
| `cli/` | The `goldfish` command |
| `server/` | The local web server behind `goldfish serve`, its routes and background data loading |

The page's source is in `web/src/` (one component per file: deck, strategy,
report, compare, data status, charts).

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
