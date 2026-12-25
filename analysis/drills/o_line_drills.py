"""Average combine tracking stats per drill for offensive linemen (T, G, C).

    from analysis.drills.o_line_drills import drill_avgs
"""
from pathlib import Path

import numpy as np
import pandas as pd

from analysis.build_log import record, size
from analysis.drills.drills import OL_DRILL_CATEGORIES, OL_DRILLS
from analysis.players import Players

combine_tracking = pd.read_csv(Path(__file__).parent.parent / 'data' / 'combine_tracking.csv')

# Every step below, for transform_log.csv.
build_steps = []


def log_step(step, why, before, after, **kwargs):
    build_steps.append(record('oline_combine_drills', step, why, size(before), size(after), **kwargs))


log_step('Read combine_tracking.csv', 'One row is one player or ball at one moment (every 0.1 s).',
         combine_tracking, combine_tracking, affected=0)

# Same drill, spelled two ways in the raw data.
misspelled = (combine_tracking['drill_name'] == 'PASS_PRO-MIRROR_DRILL').sum()
combine_tracking['drill_name'] = combine_tracking['drill_name'].replace(
    'PASS_PRO-MIRROR_DRILL', 'PASS_PRO_MIRROR_DRILL'
)
log_step('Rename PASS_PRO-MIRROR_DRILL to PASS_PRO_MIRROR_DRILL',
         'The raw data spells the same drill two ways. Assumes they are the same drill.',
         combine_tracking, combine_tracking, affected=misspelled, flagged=True)

OL_POSITIONS = ('T', 'G', 'C')
o_linemen = Players().by_position(*OL_POSITIONS).df
o_line_tracking = combine_tracking
for step, why, keep in [
    ('Remove ball tracking', 'Only player movement is measured.',
     combine_tracking['entity_type'] == 'PLAYER'),
    ('Keep players whose NFL position is T, G or C', 'The analysis is about offensive linemen.',
     combine_tracking['nfl_id'].isin(o_linemen['nfl_id'])),
    ('Keep the 10 offensive line drills', 'Other drills are not in oline_drills.csv.',
     combine_tracking['drill_name'].isin(OL_DRILLS)),
]:
    kept = o_line_tracking[keep.loc[o_line_tracking.index]]
    log_step(step, why, o_line_tracking, kept)
    o_line_tracking = kept

# Yards moved since the previous frame, from x/y. The raw `dis` column is not used:
# it totals far less than the positions and speeds imply.
o_line_tracking = o_line_tracking.sort_values(['event_id', 'nfl_id', 'time'])
moves = o_line_tracking.groupby(['event_id', 'nfl_id'])[['x', 'y']].diff()
o_line_tracking['step'] = np.hypot(moves['x'], moves['y']).fillna(0)
log_step('Calculate distance from x and y instead of the raw dis column',
         f"dis totals {o_line_tracking['dis'].sum():,.0f} yards over these frames, but the positions "
         f"imply {o_line_tracking['step'].sum():,.0f}.",
         o_line_tracking, o_line_tracking, affected=len(o_line_tracking), flagged=True)

# One row per rep. s = yards/s, a = yards/s^2, step = yards, frames are 0.1 s apart.
reps = o_line_tracking.groupby(['drill_name', 'nfl_id', 'event_id']).agg(
    avg_speed=('s', 'mean'),
    top_speed=('s', 'max'),
    avg_accel=('a', 'mean'),
    top_accel=('a', 'max'),
    distance=('step', 'sum'),
    frames=('s', 'size'),
)
reps['duration'] = (reps.pop('frames') - 1) * 0.1
log_step('Summarize the frames of each rep into one row',
         'Average and top speed and acceleration, total distance, and length of the tracking.',
         o_line_tracking, reps.reset_index(), affected=len(o_line_tracking), flagged=True)

# Time from the player's burst to a finish line, for the drills where everyone runs the same route.
# The routes and rules are explained in plans/o_line_transformed_visuals.md, Revision 1.
FINISH_X = {  # yards along the field; players line up near 45
    'OL_PULL_DRILL_DEEP_SHORT_PULL_LEFT': 50,
    'OL_PULL_DRILL_LONG_PULL_RIGHT': 47,  # just before players split left and right
}
START_SPEED, BURST_SPEED = 2, 3.5  # yards/s


def movement_time(frames, finish_x):
    """Seconds from the last frame below START_SPEED before the burst to crossing finish_x. Blank if either is missing."""
    x, s = frames['x'].to_numpy(), frames['s'].to_numpy()
    burst = np.flatnonzero(s >= BURST_SPEED)
    if not len(burst):
        return np.nan
    slow = np.flatnonzero(s[:burst[0]] < START_SPEED)
    crossed = np.flatnonzero((x[1:] >= finish_x) & (x[:-1] < finish_x)) + 1
    crossed = crossed[crossed >= burst[0]]
    if not len(slow) or not len(crossed):
        return np.nan
    after = crossed[0]
    finish = after - 1 + (finish_x - x[after - 1]) / (x[after] - x[after - 1])
    return (finish - slow[-1]) * 0.1


reps['movement_time'] = pd.Series({
    rep: movement_time(frames, FINISH_X[rep[0]])
    for rep, frames in o_line_tracking[o_line_tracking['drill_name'].isin(FINISH_X)].groupby(reps.index.names)
})
log_step('Calculate movement_time for the deep short pull and long pull',
         f'Starts at the last frame below {START_SPEED} yards/s before the player reaches {BURST_SPEED}, and ends at '
         f"x = {' or '.join(map(str, FINISH_X.values()))}. The other drills have no fair start or finish, so they are blank.",
         reps.reset_index(), reps.reset_index(), affected=reps['movement_time'].notna().sum(), flagged=True)

# Average each player's reps first, so players with more attempts don't count extra.
player_avgs = reps.groupby(['drill_name', 'nfl_id']).mean()
drill_avgs = player_avgs.groupby('drill_name').mean().reindex(OL_DRILLS)
drill_avgs.insert(0, 'players', player_avgs.groupby('drill_name').size())
drill_avgs.insert(1, 'reps', reps.groupby('drill_name').size())
category = {drill: name for name, drills in OL_DRILL_CATEGORIES.items() for drill in drills}
drill_avgs.insert(0, 'category', drill_avgs.index.map(category))
