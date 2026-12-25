# O-line transformed visuals: Streamlit app plan

Status: built 2026-12-24. See `implement_log/`. Data checked 2026-12-24.

## Goal

A Streamlit app about offensive linemen (T, G, C) that reads only from `analysis/transformed`. Every chart must be checkable: each transformation behind it is logged, and the ones that could change the result are flagged.

## Data

| Graphs | Files | Players per graph |
|---|---|---|
| Athleticism vs snaps | `oline_combine_results` + `oline_career` | 40: 95, 3-cone: 61, shuttle: 64 |
| Passing drills vs passing stats | `oline_combine_drills` + `oline_plays` | 65–67 with at least 100 plays |
| Running drills vs rushing stats | `oline_combine_drills` + `oline_plays` | 53–64 with at least 100 runs, after removing kneel-downs and other non-runs |

The labels in `oline_play_stats.csv` come from `PASS_STATS` and `RUSH_STATS` in `analysis/transform.py`. Change them there, not in the CSV. Match on `stat`, not `stat_id`, because the IDs can shift when stats are added.

## Step 1: Log the data build

`analysis/transform.py` reads the raw files. The app never does.

- Make `transform.py` write `transform_log.csv`: every build step, with rows and players before and after. Describe it in `analysis/transformed/README.md`.
- Log and flag the two corrections in `analysis/drills/o_line_drills.py`:
  - `PASS_PRO-MIRROR_DRILL` is renamed to `PASS_PRO_MIRROR_DRILL`.
  - Distance comes from `x`/`y`, because the raw `dis` column totals far too little.
- Remove the `print` loop in `analysis/drills/drills.py`, which runs on every rebuild.

## Step 2: Build the app

### Page 1: General Stats (3 graphs)

| Graph | x (time ranges) | y |
|---|---|---|
| G1 | `forty` | `career_offensive_snaps` |
| G2 | `three_cone` | `career_offensive_snaps` |
| G3 | `short_shuttle` | `career_offensive_snaps` |

- Bars show median snaps in each time range, with the player count on each bar. Dots show individual players.
- This is a binned bar chart rather than a strict histogram, because y is snaps and not a count of players.
- Time ranges are 0.1 seconds wide for the 40 and shuttle, and 0.2 for the 3-cone.
- Players without an official time are left out, logged and flagged.
- Use the official times, not `duration` from the drill tracking.
- Include a draft class filter. Median snaps are 583 for 2023 picks, 208 for 2024 and 232 for 2025.

### O-line drill pages (originally one page, "Page 2: O-Line Plays")

**Rule: one graph for every drill paired with every stat in the same category.** Each drill has its own page, and all of its graphs are shown there. None may be left out, combined, or hidden behind a stat picker. Passing drills are never paired with rushing stats, or the reverse.

#### Passing: 4 drills × 7 stats = 28 graphs

The labels in `oline_play_stats.csv` decide the list, and the number of graphs follows from it.

| Stat | Pass rush drop | Screen drill | 5-yard wave | Pass pro mirror |
|---|---|---|---|---|
| `pressure_allowed` | P1 | P2 | P3 | P4 |
| `sack_allowed` | P5 | P6 | P7 | P8 |
| `extended_sack_allowed` | P9 | P10 | P11 | P12 |
| `peak_pressure_probability_allowed` | P13 | P14 | P15 | P16 |
| `time_to_pressure_allowed` | P17 | P18 | P19 | P20 |
| `pass_rushers_encountered` | P21 | P22 | P23 | P24 |
| `dropback_duration` | P25 | P26 | P27 | P28 |

#### Running: 3 drills × 2 stats = 6 graphs

More rushing labels add more graphs, three per stat.

| Stat | Fold block right | Deep short pull left | Long pull right |
|---|---|---|---|
| `pre_penalty_yards_gained` | R1 | R2 | R3 |
| `expected_points_added` | R4 | R5 | R6 |

- **Finding runs:** keep plays with a blank `pass_result`, then use `play_description` to remove kneel-downs and the few pass attempts. Log and flag every play removed.
  - The exact counts and rules are in "Data problems".
  - Don't use a blank `rush_yards` to rule out runs. It is filled in on only 22 of 314,197 raw rows, so nearly every real run would be thrown out.
  - Scrambles have `pass_result` = `R`, so they count as pass plays.
- Flag every running graph: these are results for the whole play, not for one lineman's blocking.

#### What each graph shows

- **x:** the player's drill result, averaged over his attempts
- **y:** the player's average for that stat over his plays
- **Dots:** one per player
- **Line:** average y across five groups of similar drill results
- **Regression:** straight-line fit on the players, not on the groups
- **Printed on the graph:** correlation (r), its 95% range, slope and player count

#### Layout

- One page per drill, grouped in the sidebar under Passing drills and Running drills, with a graph for each stat.
- An overview page shows the summary tables of all drills, to compare them.
- Settings are in the sidebar and carry over between pages.
- Each page starts with a summary table of r for all of its drill and stat pairs. It is an index to the graphs and does not replace them.
- One control per category picks the drill measure on x for all of its graphs: average speed, top speed (default), average acceleration, top acceleration, distance or duration. Each measure redraws the full set.
- If a graph can't be drawn, its place stays on the page with the reason.

### Page 3: Tracking Data

Blank placeholder. `oline_tracking.parquet` is not loaded.

## Step 3: Make every graph checkable

Each graph has a "How this was made" panel with:

- Source files and columns
- Every step in order, including the steps from `transform_log.csv`: what it did, why, and rows and players before and after
- A flag on any step that drops, averages, fills or reinterprets data
- Downloads for the removed rows (with the reason) and the exact plotted data

If a required column is missing, the graph is replaced by an error naming the file and column.

## Defaults

- **One dot per player, not per play.** Each player has one set of drill results, so treating thousands of plays as separate points would make the regression look far more certain than it is.
- **Regular season and playoffs only**, without plays nullified by penalty.
- **At least 100 plays with a value for the stat**, adjustable.
- **`time_to_pressure_allowed` needs at least 10 instead.** It only exists on plays where the player allowed a pressure, so a 100 minimum would leave 13–14 players. At 10, there are 64–66. Flag it.
- **Blank pass-block stats are excluded, not counted as zero.**
- **Suspicious data is flagged and kept unless "Data problems" says to remove it.**

## Data problems

Each one gets a flagged step in the "How this was made" panel, with its row count. Counts are regular season and playoffs, without penalty-nullified plays.

### Plays

| Problem | Count | What the app does |
|---|---|---|
| Kneel-downs with a blank `pass_result` | 808 plays | Remove from running graphs |
| Fumbles with no run described, mostly botched snaps | 213 plays | Remove from running graphs |
| `play_description` mentions a pass | 12 plays | Remove from running graphs. At least 2 are real runs with a backward pass, so list them for review |
| **Runs left** | **25,410 of 26,443** | Use these |
| `yards_gained` mixes in penalty yards and fumble returns. A run for no gain, fumbled and returned 102 yards, is recorded as -99 | Differs from `pre_penalty_yards_gained` on 428 runs | Use `pre_penalty_yards_gained`, which ranges from -20 to 93 |
| `expected_points_added` also includes fumble returns and penalties, down to -12 | 8 runs beyond ±7 | Keep and flag, since there is no cleaner version |
| Pass-block data on plays with a blank `pass_result` | 177 player-plays | Keep in passing graphs and flag |
| `time_to_pressure_allowed` is later than `dropback_duration` | 38 player-plays | Keep and flag |
| `dropback_duration` over 10 seconds | 31 player-plays | Keep and flag. Long scrambles are possible |

### Drill reps

**44 of 1,214 reps (40 players) look unusual** for their drill. Of these, 29 are in passing or running drills and affect the Page 2 graphs. The other 15 are 40, 3-cone and shuttle reps, which don't affect Page 1 because it uses official times.

- **Rule:** a rep is unusual if any drill measure is more than 3 times the middle-50% spread (IQR) below the 25th or above the 75th percentile for that drill.
- **Examples:** a fold block lasting 20.8 seconds and covering 52 yards, when most take about 4 seconds and 14 yards. A 3-cone covering half a yard.
- **Likely cause:** tracking that started late, stopped early or kept running. This is not confirmed.
- **What the app does:** keep them by default, mark those players' dots, and offer a switch to exclude them. Show r both ways, so it's clear when a few bad reps drive a result.

## Warnings to show in the app

- **`extended_sack_allowed` is very rare**, about 0.2% of plays. Most players will sit at or near zero, so its four graphs will say little.
- **`dropback_duration` and `pass_rushers_encountered`** depend heavily on the quarterback, play call and defense.
- **Chance results.** 28 passing graphs across six drill measures is 168 correlations. About 8 would pass the usual 5% test by luck alone.

## Files

| File | Job |
|---|---|
| `analysis/transform.py` | Builds the transformed data and its log |
| `analysis/app/app.py` | The pages |
| `analysis/app/steps.py` | Applies and records each transformation |
| `analysis/app/charts.py` | Chart preparation and drawing |
| `analysis/app/test_app.py` | Tests |

Streamlit, Plotly and PyArrow are already installed in `.venv`. Tests can use Python's built-in `unittest`, and NumPy can fit the regression, so nothing new needs installing.

## Step 4: Test

- The drill pages together have exactly (passing drills × passing stats) + (running drills × rushing stats) graph slots, with every pair present once. With the lists above, that is 28 + 6 = 34
- No graph mixes passing and running categories
- Recompute sample values and r separately and compare
- Kept rows + removed rows = starting rows, for every filter
- The run filter keeps 25,410 of 26,443 plays, with no kneel-downs left
- The unusual-rep rule finds 44 reps
- Neither running stat uses `yards_gained`
- Missing columns and unlabeled stats show a message instead of a graph
- Every page loads without errors
- App code never reads `analysis/data`

## Open items

1. Confirm that team results (yards before penalties, EPA) are acceptable as rushing stats, since nothing measures an individual's run blocking.
