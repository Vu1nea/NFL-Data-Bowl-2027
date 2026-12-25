"""Load the transformed files, and apply and record every transformation the app makes.

Reads only analysis/transformed. The raw data is never opened.
"""
from pathlib import Path

import pandas as pd

from analysis.build_log import record, size

TRANSFORMED = Path(__file__).resolve().parents[1] / 'transformed'

MEASURES = ['avg_speed', 'top_speed', 'avg_accel', 'top_accel', 'distance', 'duration']
PLAY_KEYS = ['game_id', 'play_id', 'nfl_id']
LATE_PRESSURE = 0.05  # seconds; smaller gaps are timing noise
LONG_DROPBACK = 10  # seconds
EXTREME_EPA = 7
RUN_TEXT = r'(?:left|right) (?:end|tackle|guard)|up the middle|rushes'


class GraphError(Exception):
    """A graph can't be drawn. The message is shown in its place."""


def load(name):
    path = TRANSFORMED / name
    if not path.exists():
        raise GraphError(f'File `{name}` is missing from `analysis/transformed`. '
                         'Rebuild it with `python -m analysis.transform`.')
    return pd.read_parquet(path) if path.suffix == '.parquet' else pd.read_csv(path)


def require(df, file, *columns):
    missing = [column for column in columns if column not in df]
    if missing:
        raise GraphError(f"`{file}` has no column {', '.join(f'`{column}`' for column in missing)}.")


class Trail:
    """A table, the steps applied to it, and every row those steps removed."""

    def __init__(self, df, table, steps=(), removed=()):
        self.df, self.table = df, table
        self.steps, self.removed = list(steps), list(removed)

    def copy(self):
        return Trail(self.df, self.table, self.steps, self.removed)

    def _log(self, step, why, before, **kwargs):
        self.steps.append(record(self.table, step, why, size(before), size(self.df), **kwargs))

    def keep(self, mask, step, why):
        """Keep the rows where mask is true, and save the others with the reason."""
        mask = mask.fillna(False).astype(bool)
        before, self.df = self.df, self.df[mask]
        dropped = before[~mask]
        if len(dropped):
            self.removed.append((self.table, step, dropped))
        self._log(step, why, before)
        return self

    def flag(self, mask, step, why):
        """Point out suspicious rows without removing them."""
        self._log(step, why, self.df, affected=mask.fillna(False).sum(), flagged=True)
        return self

    def replace(self, df, step, why, flagged=True):
        """Swap in a table calculated from this one."""
        before, self.df = self.df, df
        self._log(step, why, before, affected=len(before), flagged=flagged)
        return self


def removed_rows(trails):
    """Every row removed by the app, with the table and the reason first."""
    parts = [rows.assign(removed_from=table, reason=step)
             for trail in trails for table, step, rows in trail.removed]
    if not parts:
        return pd.DataFrame(columns=['removed_from', 'reason'])
    rows = pd.concat(parts, ignore_index=True)
    first = ['removed_from', 'reason']
    return rows[first + [column for column in rows if column not in first]]


def play_count(plays):
    return len(plays[['game_id', 'play_id']].drop_duplicates())


# Plays

def real_plays(plays):
    """Regular season and playoff plays that counted."""
    require(plays, 'oline_plays.parquet', *PLAY_KEYS, 'season_type', 'play_nullified_by_penalty', 'pass_result')
    trail = Trail(plays, 'oline_plays')
    trail.keep(trail.df['season_type'].isin(['REG', 'POST']), 'Keep regular season and playoffs',
               'Preseason games are played mostly by backups.')
    trail.keep(trail.df['play_nullified_by_penalty'] == 'N', 'Remove plays nullified by penalty',
               'The result did not count.')
    return trail


def run_plays(trail):
    """Only the real runs. Counts of plays are in the reasons, since a row is one lineman on one play."""
    trail = trail.copy()
    require(trail.df, 'oline_plays.parquet', 'play_description')
    trail.keep(trail.df['pass_result'].isna(), 'Keep plays with a blank pass_result',
               'Any pass_result means a pass play. Scrambles (R) count as pass plays.')
    text = trail.df['play_description']
    kneel = text.str.contains('kneels')  # not "kneel", which also finds M.Kneeland
    passed = text.str.contains(r'\bpass', case=False)
    no_run = text.str.contains('FUMBLES') & ~text.str.contains(RUN_TEXT)  # case matters: C.Rush
    for found, step, why in [
        (kneel, 'Remove kneel-downs', 'The offense is not trying to gain yards.'),
        (passed, 'Remove plays whose description mentions a pass',
         'Mostly two-point passes and illegal forward passes. At least 2 are real runs with a backward '
         'pass, so check them in the removed rows.'),
        (no_run, 'Remove fumbles with no run described', 'Mostly botched snaps, not designed runs.'),
    ]:
        found = found.loc[trail.df.index]
        plays = play_count(trail.df[found])
        trail.keep(~found, step, f'{why} {plays:,} plays.')
    return trail


def flag_play_problems(trail, stat):
    """Point out the known problems that affect this stat. Nothing is removed."""
    df = trail.df
    if stat == 'pre_penalty_yards_gained' and 'yards_gained' in df:
        differs = df['yards_gained'] != df[stat]
        trail.flag(differs, 'Use pre_penalty_yards_gained instead of yards_gained',
                   'yards_gained mixes in penalty yards and fumble returns. '
                   f'They differ on {play_count(df[differs]):,} runs.')
    if stat == 'expected_points_added':
        extreme = df[stat].abs() > EXTREME_EPA
        trail.flag(extreme, f'Keep runs with expected points beyond ±{EXTREME_EPA}',
                   'These include fumble returns and penalties, and there is no cleaner version. '
                   f'{play_count(df[extreme]):,} runs.')
    if stat in ('time_to_pressure_allowed', 'dropback_duration'):
        require(df, 'oline_plays.parquet', 'time_to_pressure_allowed', 'dropback_duration')
        late = df['time_to_pressure_allowed'] - df['dropback_duration'] > LATE_PRESSURE
        trail.flag(late, 'Keep pressures timed after the dropback ended',
                   f'More than {LATE_PRESSURE} s later, which should not be possible.')
    if stat == 'dropback_duration':
        trail.flag(df[stat] > LONG_DROPBACK, f'Keep dropbacks over {LONG_DROPBACK} seconds',
                   'Long scrambles are possible.')
    return trail


def player_stat(trail, stat, category, minimum):
    """One row per player: their average of the stat over their plays."""
    require(trail.df, 'oline_plays.parquet', stat)
    trail = trail.copy()
    trail.keep(trail.df[stat].notna(), f'Remove plays with no {stat}',
               'It only exists on plays where the player allowed a pressure.' if stat == 'time_to_pressure_allowed'
               else 'Blank means no data, not zero.')
    if category == 'passing':
        trail.flag(trail.df['pass_result'].isna(), 'Keep pass-block data on plays with a blank pass_result',
                   'There is pass-block data, so the play is treated as a pass play.')
    flag_play_problems(trail, stat)
    plays = trail.df.groupby('nfl_id')[stat].transform('size')
    trail.keep(plays >= minimum, f'Keep players with at least {minimum} plays',
               'An average over a few plays is mostly noise.' if stat != 'time_to_pressure_allowed'
               else 'Averages over few plays are noisy. This minimum is lower than for the other stats '
                    'because most players allow few pressures.')
    averages = trail.df.assign(value=trail.df[stat].astype(float)).groupby('nfl_id')['value']
    return trail.replace(averages.agg(y='mean', plays='size').reset_index(),
                         f"Average {stat} over each player's plays", 'One dot per player, not per play.')


# Combine drills

def mark_unusual(reps):
    """Add `unusual`: which measures are over 3 IQRs outside the middle 50% for that drill."""
    require(reps, 'oline_combine_drills.parquet', 'drill_id', 'nfl_id', 'attempt', *MEASURES)
    by_drill = reps.groupby('drill_id')[MEASURES]
    low, high = by_drill.transform('quantile', 0.25), by_drill.transform('quantile', 0.75)
    reach = 3 * (high - low)
    outside = (reps[MEASURES] < low - reach) | (reps[MEASURES] > high + reach)
    return reps.assign(unusual=[', '.join(outside.columns[row]) for row in outside.to_numpy()])


def player_drill(reps, drill_id, measure, exclude_unusual):
    """One row per player: their average of the measure over their attempts. reps come from mark_unusual."""
    require(reps, 'oline_combine_drills.parquet', measure)
    trail = Trail(reps, 'oline_combine_drills')
    trail.keep(reps['drill_id'] == drill_id, 'Keep this drill', 'Every drill has its own graphs.')
    if measure == 'movement_time':
        trail.keep(trail.df[measure].notna(), 'Remove reps with no movement_time',
                   'The tracking has no clear start or never crosses the finish line.')
    unusual = trail.df['unusual'] != ''
    why = ('A measure is more than 3 times the middle-50% spread outside the middle 50% for this drill. '
           'Tracking probably started late, stopped early or kept running, but that is not confirmed.')
    if exclude_unusual:
        trail.keep(~unusual, 'Remove unusual reps', why)
    else:
        trail.flag(unusual, 'Keep and mark unusual reps', why)
    grouped = trail.df.assign(is_unusual=trail.df['unusual'] != '').groupby('nfl_id')
    averages = grouped.agg(x=(measure, 'mean'), attempts=('attempt', 'size'), unusual_reps=('is_unusual', 'sum'))
    return trail.replace(averages.reset_index(), f"Average {measure} over each player's attempts",
                         'Players with more attempts should not count extra.')


def player_official_time(results, column):
    """One row per player: their official combine time, in the same shape as player_drill."""
    require(results, 'oline_combine_results.parquet', 'nfl_id', column)
    trail = Trail(results[['nfl_id', column]], 'oline_combine_results')
    trail.keep(trail.df[column].notna(), f'Remove players with no official {column}', 'They did not run it at the combine.')
    times = trail.df.rename(columns={column: 'x'}).assign(attempts=1, unusual_reps=0)
    return trail.replace(times, f'Use the official {column} as the drill result', 'There is one official time per player.',
                         flagged=False)


def pair(drill_trail, stat_trail):
    """Players with both a drill result and the stat."""
    both = set(drill_trail.df['nfl_id']) & set(stat_trail.df['nfl_id'])
    for trail, other in ((drill_trail, 'stat average'), (stat_trail, 'drill result')):
        trail.keep(trail.df['nfl_id'].isin(both), f'Remove players with no {other}', 'A dot needs both.')
    return drill_trail.df.merge(stat_trail.df, on='nfl_id', validate='one_to_one')


# Combine times and career snaps

def timed_players(results, career, time_column, draft_years):
    require(results, 'oline_combine_results.parquet', 'nfl_id', 'draft_year', 'combine_position', time_column)
    require(career, 'oline_career.parquet', 'nfl_id', 'career_offensive_snaps')
    trail = Trail(results[['nfl_id', 'combine_position', 'draft_year', time_column]], 'oline_combine_results')
    trail.replace(trail.df.merge(career[['nfl_id', 'career_offensive_snaps']], on='nfl_id', validate='one_to_one'),
                  'Add career_offensive_snaps from oline_career.parquet', 'Matched on nfl_id.', flagged=False)
    trail.keep(trail.df['draft_year'].isin(draft_years), 'Keep the selected draft classes',
               f"Selected: {', '.join(map(str, draft_years)) or 'none'}. Older classes have had more time to add snaps.")
    trail.keep(trail.df[time_column].notna(), f'Remove players with no official {time_column}',
               'They did not run it at the combine. The drill tracking duration is not an official time, '
               'so it is not used instead.')
    return trail
