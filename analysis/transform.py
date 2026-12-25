"""Cut the raw game and combine data down to offensive linemen (T, G, C) and save it as Parquet.

    python -m analysis.transform

Reads analysis/data/ (never modified) and writes analysis/transformed/oline_*.parquet
oline_play_stats.csv and transform_log.csv.
The columns are described in analysis/transformed/README.md.
"""
from pathlib import Path

import pandas as pd

from analysis.build_log import COLUMNS, record, size
from analysis.drills.o_line_drills import build_steps, o_line_tracking, reps
from analysis.players import Players

DATA = Path(__file__).parent / 'data'
OUT = Path(__file__).parent / 'transformed'

OL_POSITIONS = ('T', 'G', 'C')
SEASONS = (2023, 2024, 2025)
KEYS = ['game_id', 'play_id', 'nfl_id']
REP_KEYS = ['drill_id', 'nfl_id', 'attempt']
KEEP_LINEMEN = ('Keep players whose NFL position is T, G or C', 'The analysis is about offensive linemen.')

CAREER_COLUMNS = ['nfl_id', 'career_offensive_snaps', 'career_special_teams_snaps']
GAME_COLUMNS = ['season', 'season_type', 'week']
# Pass-specific stats. Blank on runs, except a few plays (mostly QB runs) with no pass_result.
PASS_STATS = [
    'dropback_duration',
    'extended_sack_allowed',
    'pass_rushers_encountered',
    'peak_pressure_probability_allowed',
    'pressure_allowed',
    'sack_allowed',
    'time_to_pressure_allowed',
]
# Results of the whole play, not of one lineman's blocking. Also filled in on pass plays.
RUSH_STATS = ['pre_penalty_yards_gained', 'expected_points_added']
PLAY_COLUMNS = KEYS + [
    'lined_up_position',
    'yards_to_go',
    'yardline_side',
    'yardline_number',
    'play_direction',
    'offense_formation',
    'pass_result',
    'play_nullified_by_penalty',
    'yards_gained',
    'pre_penalty_yards_gained',
    'expected_points_added',
    'play_description',
] + PASS_STATS
TRACKING_COLUMNS = KEYS + ['time', 'x', 'y', 's', 'a', 'dis', 'o', 'dir', 'event']


def keep_linemen(df, ol_ids, table, source, log):
    """The linemen's rows, with the read and the filter added to the log."""
    kept = df[df['nfl_id'].isin(ol_ids)]
    log.append(record(table, f'Read {source}', 'Only the columns in README.md are kept.', size(df), size(df)))
    log.append(record(table, *KEEP_LINEMEN, size(df), size(kept)))
    return kept


def build_career(ol_ids, log):
    career = pd.read_csv(DATA / 'player_career_successes.csv', usecols=CAREER_COLUMNS)
    career = keep_linemen(career, ol_ids, 'oline_career', 'player_career_successes.csv', log)
    return career[CAREER_COLUMNS].sort_values('nfl_id', ignore_index=True)


def build_plays(ol_ids, log):
    plays = pd.read_csv(DATA / 'player_play.csv', usecols=PLAY_COLUMNS)
    plays = keep_linemen(plays, ol_ids, 'oline_plays', 'player_play.csv', log)
    games = pd.read_csv(DATA / 'games.csv', usecols=['game_id'] + GAME_COLUMNS)
    plays = plays.merge(games, on='game_id', how='left', validate='many_to_one')
    log.append(record('oline_plays', 'Add season, season type and week from games.csv',
                      'Matched on game_id. Every play must match or the build stops.', size(plays), size(plays)))
    # True/False/blank, instead of a mix of Python objects.
    plays['pressure_allowed'] = plays['pressure_allowed'].astype('boolean')
    log.append(record('oline_plays', 'Store pressure_allowed as true, false or blank',
                      'The raw column mixes types. Blanks stay blank.', size(plays), size(plays)))
    columns = KEYS + GAME_COLUMNS + PLAY_COLUMNS[len(KEYS):]
    return plays[columns].sort_values(KEYS, ignore_index=True)


def build_tracking(ol_ids, log):
    parts, raw_rows, raw_players = [], 0, set()
    for season in SEASONS:
        path = DATA / f'game_tracking_{season}.csv'
        for chunk in pd.read_csv(path, usecols=TRACKING_COLUMNS, chunksize=2_000_000):
            raw_rows += len(chunk)
            raw_players.update(chunk['nfl_id'].dropna().unique())
            parts.append(chunk[chunk['nfl_id'].isin(ol_ids)])
    tracking = pd.concat(parts, ignore_index=True)[TRACKING_COLUMNS]
    tracking['time'] = pd.to_datetime(tracking['time'], format='ISO8601')
    raw = raw_rows, len(raw_players)
    sources = ', '.join(f'game_tracking_{season}.csv' for season in SEASONS)
    log.append(record('oline_tracking', f'Read {sources}', 'Only the columns in README.md are kept.', raw, raw))
    log.append(record('oline_tracking', *KEEP_LINEMEN, raw, size(tracking)))
    return tracking.sort_values(KEYS + ['time'], ignore_index=True)


def build_combine_results(ol_ids, log):
    results = pd.read_csv(DATA / 'combine_results.csv')
    results = keep_linemen(results, ol_ids, 'oline_combine_results', 'combine_results.csv', log)
    columns = ['nfl_id'] + [column for column in results if column != 'nfl_id']
    return results[columns].sort_values('nfl_id', ignore_index=True)


def build_combine_drills(log):
    """One row per rep, with the drill given as its drill_id from oline_drills.csv."""
    drill_ids = pd.read_csv(OUT / 'oline_drills.csv').set_index('drill_name')['drill_id']
    attempts = o_line_tracking[['event_id', 'nfl_id', 'attempt']].drop_duplicates()
    drills = reps.reset_index().merge(attempts, on=['event_id', 'nfl_id'], validate='one_to_one')
    drills['drill_id'] = drills['drill_name'].map(drill_ids)
    log.extend(build_steps)
    log.append(record('oline_combine_drills', 'Add attempt number and drill_id',
                      'drill_id comes from oline_drills.csv.', size(reps.reset_index()), size(drills)))
    columns = REP_KEYS + ['event_id'] + list(reps.columns)
    return drills[columns].sort_values(REP_KEYS, ignore_index=True)


def build_play_stats():
    """One row per play stat, labeled passing or rushing. stat_id is the row number, so it can change if the lists do."""
    labels = [(stat, 'passing') for stat in PASS_STATS] + [(stat, 'rushing') for stat in RUSH_STATS]
    stats = pd.DataFrame(labels, columns=['stat', 'category'])
    stats.insert(0, 'stat_id', range(1, len(stats) + 1))
    return stats


def check(ol_ids, career, plays, tracking, combine_results, combine_drills):
    """Stop before writing if the tables don't fit together. Returns plays without tracking."""
    problems = {
        'career table does not have one row per lineman':
            len(career) != len(ol_ids) or set(career['nfl_id']) != set(ol_ids),
        'combine results do not have one row per lineman':
            len(combine_results) != len(ol_ids) or set(combine_results['nfl_id']) != set(ol_ids),
        'combine drill missing from oline_drills.csv': combine_drills['drill_id'].isna().any(),
        'duplicate combine reps': combine_drills.duplicated(REP_KEYS).any(),
        'duplicate player-plays': plays.duplicated(KEYS).any(),
        'plays with no matching game': plays['season'].isna().any(),
        'duplicate tracking frames': tracking.duplicated(KEYS + ['time']).any(),
    }
    tracked = tracking[KEYS].drop_duplicates()
    matched = len(tracked.merge(plays[KEYS], on=KEYS))
    problems['tracking rows with no matching play'] = matched != len(tracked)
    failed = [name for name, bad in problems.items() if bad]
    if failed:
        raise ValueError('Nothing written: ' + '; '.join(failed))
    return len(plays) - matched


def main():
    ol_ids = Players().by_position(*OL_POSITIONS).df['nfl_id']
    log = []
    career = build_career(ol_ids, log)
    plays = build_plays(ol_ids, log)
    tracking = build_tracking(ol_ids, log)
    combine_results = build_combine_results(ol_ids, log)
    combine_drills = build_combine_drills(log)
    untracked = check(ol_ids, career, plays, tracking, combine_results, combine_drills)

    tables = {
        'oline_career': career,
        'oline_plays': plays,
        'oline_tracking': tracking,
        'oline_combine_results': combine_results,
        'oline_combine_drills': combine_drills,
    }
    for name, table in tables.items():
        path = OUT / f'{name}.parquet'
        table.to_parquet(path, index=False)
        print(f'{path.name}: {len(table):,} rows, {path.stat().st_size / 1e6:.1f} MB')
    play_stats = build_play_stats()
    play_stats.to_csv(OUT / 'oline_play_stats.csv', index=False)
    print(f'oline_play_stats.csv: {len(play_stats)} rows')
    pd.DataFrame(log, columns=COLUMNS).to_csv(OUT / 'transform_log.csv', index=False)
    print(f'transform_log.csv: {len(log)} steps')
    print(f'Player-plays without tracking: {untracked:,}')


if __name__ == '__main__':
    main()
