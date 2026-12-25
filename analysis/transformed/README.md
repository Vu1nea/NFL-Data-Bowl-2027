# Transformed data: offensive linemen

The raw game data in `analysis/data/`, cut down to the 121 players whose NFL position is T, G or C.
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

- Career to plays or tracking: `nfl_id`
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

## Things to watch for

- **Nothing is filtered out except by position.** Preseason, runs, and plays wiped out by a penalty are all here. Drop what you don't want.
- **Only 91 of the 121 players have regular season or playoff plays.** 120 have plays once preseason is counted.
- **Pass-block columns are blank on 47,534 plays (44%).** These run from `dropback_duration` to `time_to_pressure_allowed`. Blank means no pass-block data, not zero pressures. 4,388 of those plays do have a pass result.
- **`peak_pressure_probability_allowed`** is also blank on another 2,568 plays.
- **`time_to_pressure_allowed`** only has a value when he allowed a pressure, and is missing on 4 of those.
- **546 player-plays have no tracking.** They are kept in `oline_plays`.
- **12 tracked player-plays have no snap event** (`ball_snap` or `snap_direct`), so they can't be lined up to the snap.
- **Tracking includes time before the snap.** Use `event` to find the snap.
- **Teams switch directions.** Use `play_direction` to flip `x`, `y`, `o` and `dir` before comparing plays.
- **A few positions fall outside the field**, such as players on the sideline.
