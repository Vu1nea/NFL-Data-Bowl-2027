# Transformed data: offensive linemen

The raw game and combine data in `analysis/data/`, cut down to the 121 players whose NFL position is T, G or C.
Rebuild it from the project root (takes well under a minute):

```
python -m analysis.transform
```

Don't edit these files by hand; the next rebuild overwrites them. The raw files are never changed.

| File | One row is | Rows | Built from |
|---|---|---|---|
| `oline_career.parquet` | one player | 121 | `player_career_successes.csv` |
| `oline_plays.parquet` | one player on one play | 107,720 | `player_play.csv` + `games.csv` |
| `oline_tracking.parquet` | one player at one moment (every 0.1 s) of a play | 7,607,612 | `game_tracking_2023/2024/2025.csv` |
| `oline_combine_results.parquet` | one player | 121 | `combine_results.csv` |
| `oline_combine_drills.parquet` | one player's attempt at one drill | 1,214 | `combine_tracking.csv` |
| `oline_play_stats.csv` | one stat in `oline_plays`, labeled `passing` or `rushing` | 9 | `PASS_STATS` and `RUSH_STATS` in `transform.py` (change labels there) |
| `transform_log.csv` | one step of the build | 19 | written by `transform.py` as it runs |
| `oline_drills.csv` | one combine drill (lookup table, not made by the script) | 10 | |

`oline_tracking.parquet` is about 123 MB, too big for GitHub, so it is gitignored. Rebuild it after cloning.

## Looking at the rows

```python
import pandas as pd

df = pd.read_parquet('analysis/transformed/oline_tracking.parquet')
df.head(20)         # first 20 rows
df.iloc[500:520]    # any range of rows

one_play = df[(df.game_id == 2024010707) & (df.play_id == 570)]
one_play.to_csv('one_play.csv', index=False)    # open this one in Excel
```

A Parquet viewer extension in VS Code also shows the files as tables.

## Joining the files

- Career, combine results, combine drills, plays, tracking: `nfl_id`
- Combine drills to drill names and categories: `drill_id` in `oline_drills.csv`
- Plays to tracking: `game_id`, `play_id`, `nfl_id`
- Names, draft info: `analysis/data/players.csv` on `nfl_id`

## oline_career

| Column | Meaning |
|---|---|
| `nfl_id` | Player ID |
| `career_offensive_snaps` | Career offensive snaps, regular season + playoffs |
| `career_special_teams_snaps` | Career special teams snaps |

## oline_plays

| Column | Meaning |
|---|---|
| `game_id`, `play_id`, `nfl_id` | Together, identify the row |
| `season` | 2023, 2024 or 2025. Playoff games in January and February belong to the season before |
| `season_type` | `PRE` preseason, `REG` regular season, `POST` playoffs |
| `week` | `PRE` 0–3, `REG` 1–18, `POST` 19 and up. Filter on `season_type` too, since weeks 1–3 appear in both `PRE` and `REG` |
| `lined_up_position` | Where he lined up on this play, which can differ from his listed position (e.g. an extra tackle at `TE`) |
| `yards_to_go` | Yards to a first down or touchdown |
| `yardline_side` | Team whose side of the field the ball is on. Blank at the 50 |
| `yardline_number` | Yards to the nearest goal line, 1–50 |
| `play_direction` | Way the offense is going, `left` or `right` |
| `offense_formation` | `SHOTGUN`, `SINGLEBACK`, `EMPTY`, `I_FORM`, `PISTOL`, `JUMBO`, `WILDCAT` |
| `pass_result` | `C` complete, `I` incomplete, `S` sack, `IN` interception, `R` scramble. Blank when there is no pass result, mostly runs |
| `play_nullified_by_penalty` | `Y` if a penalty wiped out the play, otherwise `N` |
| `yards_gained` | Net yards for the whole play, including penalty yards and fumble returns |
| `pre_penalty_yards_gained` | Yards gained without penalty yards. Better for rushing, but not exact on fumbles |
| `expected_points_added` | How much the play changed the offense's expected points. Negative is bad for the offense |
| `play_description` | Official text of the play. Use it to find kneel-downs, fumbles and mislabeled passes |
| `dropback_duration` | Seconds from snap to release, sack or pressure |
| `extended_sack_allowed` | Sacks allowed on dropbacks over 4.0 s |
| `pass_rushers_encountered` | Different pass rushers he engaged |
| `peak_pressure_probability_allowed` | Highest estimated chance of pressure he allowed, 0–1 |
| `pressure_allowed` | True if he allowed a hurry, hit or sack |
| `sack_allowed` | Sacks charged to him: 1.0 solo, 0.5 shared |
| `time_to_pressure_allowed` | Seconds from snap to the pressure he allowed |

## oline_tracking

| Column | Meaning |
|---|---|
| `game_id`, `play_id`, `nfl_id` | Player and play |
| `time` | Timestamp of the frame |
| `x` | Yards along the length of the field, 0–120 with end zones |
| `y` | Yards across the width of the field, 0–53.3 |
| `s` | Speed, yards/second |
| `a` | Acceleration, yards/second² |
| `dis` | Yards moved since the previous frame |
| `o` | Way his body faces, 0–360 degrees |
| `dir` | Way he is moving, 0–360 degrees |
| `event` | What happened at this frame (`ball_snap`, `handoff`, `pass_forward`, ...). Blank on most frames |

For `o` and `dir`, 0 points toward increasing `y` and angles go clockwise.

## oline_combine_results

Official combine measurements, blank where he didn't do the test.

| Column | Meaning | `drill_id` |
|---|---|---|
| `nfl_id` | Player ID | |
| `draft_year` | Year he was drafted | |
| `combine_position` | Position listed at the combine | |
| `combine_height`, `combine_weight` | Inches, pounds | |
| `hand_size`, `arm_length`, `wing_span` | Inches | |
| `ten_yd_split` | Seconds for the first 10 yards of the forty | 8 |
| `forty` | 40-yard dash, seconds | 8 |
| `three_cone` | Seconds | 9 |
| `short_shuttle` | Seconds | 10 |
| `vertical`, `broad_jump` | Inches | |
| `bench_reps` | Reps on the bench press | |
| `ngs_athleticism_score`, `ngs_college_production_score`, `ngs_final_score` | Next Gen Stats draft scores | |

## oline_combine_drills

Calculated from the combine tracking, by the same code as `analysis/drills/o_line_drills.py`.

| Column | Meaning |
|---|---|
| `drill_id` | Drill, from `oline_drills.csv` |
| `nfl_id` | Player ID |
| `attempt` | Attempt number in the raw data. Doesn't always start at 1 |
| `event_id` | Rep ID, for finding its frames in `combine_tracking.csv` |
| `avg_speed`, `top_speed` | Yards/second |
| `avg_accel`, `top_accel` | Yards/second² |
| `distance` | Yards moved, from `x`/`y` (the raw combine `dis` is far too low) |
| `duration` | Seconds of tracking for the rep |
| `movement_time` | Seconds from the start of the player's burst to a finish line. Only for the deep short pull and long pull, blank for the other drills. Lower is faster. Rules are in Revision 1 of `plans/o_line_transformed_visuals.md` |

```python
drills = pd.read_parquet('analysis/transformed/oline_combine_drills.parquet')
names = pd.read_csv('analysis/transformed/oline_drills.csv')
drills.merge(names, on='drill_id')
```

## transform_log

Every step from the raw files to these tables, in order. The Streamlit app (`analysis/app`) shows it under each graph.

| Column | Meaning |
|---|---|
| `table` | The table being built |
| `step`, `why` | What was done, and the reason |
| `rows_before`, `rows_after` | Rows going in and coming out |
| `players_before`, `players_after` | Different players going in and coming out |
| `rows_affected` | Rows removed, changed or summarized |
| `flagged` | True if the step removes, averages, fills or reinterprets data, so it could change a result |

## Things to watch for

- **Combine `duration` is not an official time.** It is how long the tracking ran. Use `oline_combine_results` for forty, three cone and shuttle times.
- **Not every player has every drill**, and some have several attempts. Average each player's attempts before comparing players.

- **Nothing is filtered out except by position.** Preseason, runs, and plays wiped out by a penalty are all here. Drop what you don't want.
- **Only 91 of the 121 players have regular season or playoff plays.** 120 have plays once preseason is counted.
- **Pass-block columns are blank on 47,534 plays (44%).** These run from `dropback_duration` to `time_to_pressure_allowed`. Blank means no pass-block data, not zero pressures. 4,388 of those plays do have a pass result.
- **A blank `pass_result` is not always a run.** It also covers kneel-downs, aborted snaps and a few passes, such as two-point tries. Nothing is removed here; check `play_description`.
- **`yards_gained` is not rushing yards.** A 3-yard run plus a 5-yard penalty is 8, and a fumble returned for a touchdown can reach -99. The raw `rush_yards` can't replace it: it is blank on every lineman row. Use `pre_penalty_yards_gained` for runs.
- **`peak_pressure_probability_allowed`** is also blank on another 2,568 plays.
- **`time_to_pressure_allowed`** only has a value when he allowed a pressure, and is missing on 4 of those.
- **546 player-plays have no tracking.** They are kept in `oline_plays`.
- **12 tracked player-plays have no snap event** (`ball_snap` or `snap_direct`), so they can't be lined up to the snap.
- **Tracking includes time before the snap.** Use `event` to find the snap.
- **Teams switch directions.** Use `play_direction` to flip `x`, `y`, `o` and `dir` before comparing plays.
- **A few positions fall outside the field**, such as players on the sideline.
