"""Cut the raw game data down to offensive linemen (T, G, C) and save it as Parquet.

    python -m analysis.transform

Reads analysis/data/ (never modified) and writes analysis/transformed/oline_*.parquet.
The columns are described in analysis/transformed/README.md.
"""
from pathlib import Path

import pandas as pd

from analysis.players import Players

DATA = Path(__file__).parent / 'data'
OUT = Path(__file__).parent / 'transformed'

OL_POSITIONS = ('T', 'G', 'C')
SEASONS = (2023, 2024, 2025)
KEYS = ['game_id', 'play_id', 'nfl_id']

CAREER_COLUMNS = ['nfl_id', 'career_offensive_snaps', 'career_special_teams_snaps']
GAME_COLUMNS = ['season', 'season_type', 'week']
PLAY_COLUMNS = KEYS + [
    'lined_up_position',
    'yards_to_go',
    'yardline_side',
    'yardline_number',
    'play_direction',
    'offense_formation',
    'pass_result',
    'play_nullified_by_penalty',
    'dropback_duration',
    'extended_sack_allowed',
    'pass_rushers_encountered',
    'peak_pressure_probability_allowed',
    'pressure_allowed',
    'sack_allowed',
    'time_to_pressure_allowed',
]
TRACKING_COLUMNS = KEYS + ['time', 'x', 'y', 's', 'a', 'dis', 'o', 'dir', 'event']


def build_career(ol_ids):
    career = pd.read_csv(DATA / 'player_career_successes.csv', usecols=CAREER_COLUMNS)
    career = career[career['nfl_id'].isin(ol_ids)]
    return career[CAREER_COLUMNS].sort_values('nfl_id', ignore_index=True)


def build_plays(ol_ids):
    plays = pd.read_csv(DATA / 'player_play.csv', usecols=PLAY_COLUMNS)
    plays = plays[plays['nfl_id'].isin(ol_ids)]
    games = pd.read_csv(DATA / 'games.csv', usecols=['game_id'] + GAME_COLUMNS)
    plays = plays.merge(games, on='game_id', how='left', validate='many_to_one')
    # True/False/blank, instead of a mix of Python objects.
    plays['pressure_allowed'] = plays['pressure_allowed'].astype('boolean')
    columns = KEYS + GAME_COLUMNS + PLAY_COLUMNS[len(KEYS):]
    return plays[columns].sort_values(KEYS, ignore_index=True)


def build_tracking(ol_ids):
    parts = []
    for season in SEASONS:
        path = DATA / f'game_tracking_{season}.csv'
        for chunk in pd.read_csv(path, usecols=TRACKING_COLUMNS, chunksize=2_000_000):
            parts.append(chunk[chunk['nfl_id'].isin(ol_ids)])
    tracking = pd.concat(parts, ignore_index=True)[TRACKING_COLUMNS]
    tracking['time'] = pd.to_datetime(tracking['time'], format='ISO8601')
    return tracking.sort_values(KEYS + ['time'], ignore_index=True)


def check(ol_ids, career, plays, tracking):
    """Stop before writing if the tables don't fit together. Returns plays without tracking."""
    problems = {
        'career table does not have one row per lineman':
            len(career) != len(ol_ids) or set(career['nfl_id']) != set(ol_ids),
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
    career = build_career(ol_ids)
    plays = build_plays(ol_ids)
    tracking = build_tracking(ol_ids)
    untracked = check(ol_ids, career, plays, tracking)

    tables = {'oline_career': career, 'oline_plays': plays, 'oline_tracking': tracking}
    for name, table in tables.items():
        path = OUT / f'{name}.parquet'
        table.to_parquet(path, index=False)
        print(f'{path.name}: {len(table):,} rows, {path.stat().st_size / 1e6:.1f} MB')
    print(f'Player-plays without tracking: {untracked:,}')


if __name__ == '__main__':
    main()
