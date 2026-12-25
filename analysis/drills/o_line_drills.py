"""Average combine tracking stats per drill for offensive linemen (T, G, C).

    from analysis.drills.o_line_drills import drill_avgs
"""
from pathlib import Path

import numpy as np
import pandas as pd

from analysis.drills.drills import OL_DRILL_CATEGORIES, OL_DRILLS
from analysis.players import Players

combine_tracking = pd.read_csv(Path(__file__).parent.parent / 'data' / 'combine_tracking.csv')

# Same drill, spelled two ways in the raw data.
combine_tracking['drill_name'] = combine_tracking['drill_name'].replace(
    'PASS_PRO-MIRROR_DRILL', 'PASS_PRO_MIRROR_DRILL'
)

OL_POSITIONS = ('T', 'G', 'C')
o_linemen = Players().by_position(*OL_POSITIONS).df
o_line_tracking = combine_tracking[
    (combine_tracking['entity_type'] == 'PLAYER')
    & combine_tracking['nfl_id'].isin(o_linemen['nfl_id'])
    & combine_tracking['drill_name'].isin(OL_DRILLS)
]

# Yards moved since the previous frame, from x/y. The raw `dis` column is not used:
# it totals far less than the positions and speeds imply.
o_line_tracking = o_line_tracking.sort_values(['event_id', 'nfl_id', 'time'])
moves = o_line_tracking.groupby(['event_id', 'nfl_id'])[['x', 'y']].diff()
o_line_tracking['step'] = np.hypot(moves['x'], moves['y']).fillna(0)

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

# Average each player's reps first, so players with more attempts don't count extra.
player_avgs = reps.groupby(['drill_name', 'nfl_id']).mean()
drill_avgs = player_avgs.groupby('drill_name').mean().reindex(OL_DRILLS)
drill_avgs.insert(0, 'players', player_avgs.groupby('drill_name').size())
drill_avgs.insert(1, 'reps', reps.groupby('drill_name').size())
category = {drill: name for name, drills in OL_DRILL_CATEGORIES.items() for drill in drills}
drill_avgs.insert(0, 'category', drill_avgs.index.map(category))
