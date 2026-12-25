"""Prepare and draw the graphs. Every transformation goes through steps.py."""
from dataclasses import dataclass

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from analysis.app import steps
from analysis.app.steps import GraphError

COLORS = {
    'light': dict(dot='#257de0', unusual='#f47230', groups='#00b894', bar='#b6d5f8', ink='#191919',
                  muted='#666666', grid='#e6e6e6', surface='#ffffff'),
    'dark': dict(dot='#338ced', unusual='#e76624', groups='#00a888', bar='#0f4a96', ink='#efefef',
                 muted='#9c9c9c', grid='#383838', surface='#191919'),
}

TIMES = {  # column: (graph, name, bin width in hundredths of a second)
    'forty': ('G1', '40-yard dash', 10),
    'three_cone': ('G2', '3-cone', 20),
    'short_shuttle': ('G3', 'Short shuttle', 10),
}
DRILL_NAMES = {
    'PASS_RUSH_DROP': 'Pass rush drop',
    'SCREEN_DRILL': 'Screen drill',
    'FIVE_YARD_WAVE_DRILL_SLIDE_AND_SHUFFLE': '5-yard wave',
    'PASS_PRO_MIRROR_DRILL': 'Pass pro mirror',
    'OL_PULL_DRILL_FOLD_BLOCK_RIGHT': 'Fold block right',
    'OL_PULL_DRILL_DEEP_SHORT_PULL_LEFT': 'Deep short pull left',
    'OL_PULL_DRILL_LONG_PULL_RIGHT': 'Long pull right',
    'FORTY_YARD_DASH': '40-yard dash',
    'THREE_CONE_DRILL': '3-cone',
    'SHORT_SHUTTLE': 'Short shuttle',
}
MEASURE_NAMES = {
    'top_speed': 'Top speed (yards/s)',
    'avg_speed': 'Average speed (yards/s)',
    'avg_accel': 'Average acceleration (yards/s²)',
    'top_accel': 'Top acceleration (yards/s²)',
    'distance': 'Distance (yards)',
    'duration': 'Duration of tracking (s)',
}
# Times that are always drawn as well, whatever measure is picked. See Revision 1 in the plan.
MOVEMENT_DRILLS = ['OL_PULL_DRILL_DEEP_SHORT_PULL_LEFT', 'OL_PULL_DRILL_LONG_PULL_RIGHT']
OFFICIAL_TIMES = {'FORTY_YARD_DASH': 'forty', 'THREE_CONE_DRILL': 'three_cone', 'SHORT_SHUTTLE': 'short_shuttle'}
TIME_NAMES = {
    'movement_time': 'Movement time (s, lower is faster)',
    'forty': 'Official 40 time (s, lower is faster)',
    'three_cone': 'Official 3-cone time (s, lower is faster)',
    'short_shuttle': 'Official shuttle time (s, lower is faster)',
}
MOVEMENT_WARNING = ('One rep per player, so this time can\'t be checked for repeatability. '
                    'It also partly reflects how wide a path the player ran.')
# Name, y axis, and warning. The order here is the order of the graphs. Which stats are drawn
# comes from oline_play_stats.csv; a stat not listed here is drawn last under its column name.
STATS = {
    'pressure_allowed': ('Pressures allowed', 'share of plays', ''),
    'sack_allowed': ('Sacks allowed', 'sacks per play', ''),
    'extended_sack_allowed': ('Extended sacks allowed', 'sacks per play',
                              'Very rare, about 0.2% of plays. Most players sit at or near zero, so this says little.'),
    'peak_pressure_probability_allowed': ('Peak pressure probability allowed', 'average, 0–1', ''),
    'time_to_pressure_allowed': ('Time to pressure allowed', 'seconds',
                                 'Only plays where the player allowed a pressure, so averages rest on few plays.'),
    'pass_rushers_encountered': ('Pass rushers encountered', 'per play',
                                 'Depends heavily on the quarterback, play call and defense.'),
    'dropback_duration': ('Dropback duration', 'seconds',
                          'Depends heavily on the quarterback, play call and defense.'),
    'pre_penalty_yards_gained': ('Yards gained before penalties', 'yards per run', ''),
    'expected_points_added': ('Expected points added', 'points per run', ''),
}
RUSHING_WARNING = "Result of the whole play, not of one lineman's blocking."
CATEGORIES = {'passing': ('Passing Drills', 'P'), 'rushing': ('Running Drills', 'R')}
GROUPS = 5


@dataclass(frozen=True)
class Slot:
    """One place on the page: a drill paired with a stat. category is the stat's."""
    graph: str
    category: str
    drill_id: int
    drill: str
    stat: str
    time: str = ''  # the time on x, or blank to use the measure picked in the sidebar

    @property
    def warning(self):
        warning = STATS.get(self.stat, ('', '', ''))[2]
        return ' '.join(filter(None, [warning, RUSHING_WARNING if self.category == 'rushing' else '',
                                      MOVEMENT_WARNING if self.time == 'movement_time' else '']))


def stat_name(stat):
    return STATS[stat][0] if stat in STATS else stat


def drill_name(drill):
    return DRILL_NAMES.get(drill, drill)


def measure_name(measure):
    return TIME_NAMES.get(measure) or MEASURE_NAMES[measure]


def ordered_stats(play_stats, category):
    order = list(STATS)
    return sorted(play_stats.loc[play_stats['category'] == category, 'stat'],
                  key=lambda stat: order.index(stat) if stat in order else len(order))


def slots(drills, play_stats, category):
    """Every drill paired with every stat in the category, numbered as in the plan."""
    drill_category, letter = CATEGORIES[category]
    chosen = drills[drills['category'] == drill_category].sort_values('drill_id')
    pairs = [(stat, drill) for stat in ordered_stats(play_stats, category) for drill in chosen.itertuples()]
    return [Slot(f'{letter}{i}', category, drill.drill_id, drill.drill_name, stat)
            for i, (stat, drill) in enumerate(pairs, 1)]


def movement_slots(drills, play_stats):
    """The pull drills with a movement time, paired with every rushing stat."""
    chosen = drills[drills['drill_name'].isin(MOVEMENT_DRILLS)].sort_values('drill_id')
    pairs = [(stat, drill) for stat in ordered_stats(play_stats, 'rushing') for drill in chosen.itertuples()]
    return [Slot(f'T{i}', 'rushing', drill.drill_id, drill.drill_name, stat, 'movement_time')
            for i, (stat, drill) in enumerate(pairs, 1)]


def official_slots(drills, play_stats):
    """The official times paired with every stat of both categories, as a baseline for the drills."""
    chosen = drills[drills['drill_name'].isin(OFFICIAL_TIMES)].sort_values('drill_id')
    pairs = [(category, stat, drill) for category in CATEGORIES for stat in ordered_stats(play_stats, category)
             for drill in chosen.itertuples()]
    return [Slot(f'O{i}', category, drill.drill_id, drill.drill_name, stat, OFFICIAL_TIMES[drill.drill_name])
            for i, (category, stat, drill) in enumerate(pairs, 1)]


def unlabeled(play_stats):
    return play_stats.loc[~play_stats['category'].isin(CATEGORIES), 'stat'].tolist()


@dataclass
class Fit:
    r: float
    low: float
    high: float
    slope: float
    intercept: float
    n: int
    p: float

    def __str__(self):
        p = 'p < 0.001' if self.p < 0.001 else f'p = {self.p:.3f}'
        return f'r = {self.r:.2f} (95% range {self.low:.2f} to {self.high:.2f}), {p}'


def p_value(r, n):
    """Two-sided p-value of a correlation, the same as the t-test on the regression slope.

    With no real link, the angle arcsin(r) has a density proportional to cos(angle) ** (n - 3).
    """
    def area(start):
        angles = np.linspace(start, np.pi / 2, 20_001)
        return np.trapezoid(np.cos(angles) ** (n - 3), angles)
    return float(area(np.arcsin(abs(r))) / area(0))


def fit(x, y):
    """Straight-line fit and correlation, with a p-value and a 95% range from Fisher's z."""
    n = len(x)
    if n < GROUPS:
        raise GraphError(f'Only {n} players are left, and at least {GROUPS} are needed.')
    if np.ptp(x) == 0 or np.ptp(y) == 0:
        raise GraphError('Every player has the same value, so there is no correlation to show.')
    slope, intercept = np.polyfit(x, y, 1)
    r = float(np.clip(np.corrcoef(x, y)[0, 1], -1, 1))
    z, reach = np.arctanh(np.clip(r, -1 + 1e-12, 1 - 1e-12)), 1.96 / np.sqrt(n - 3)
    return Fit(r, float(np.tanh(z - reach)), float(np.tanh(z + reach)), float(slope), float(intercept), n,
               p_value(r, n))


def group_averages(points):
    """Average x and y in five equal-sized groups of players with similar drill results."""
    ordered = points.sort_values(['x', 'nfl_id'], ignore_index=True)
    group = np.arange(len(ordered)) * GROUPS // len(ordered)
    return ordered.groupby(group).agg(x=('x', 'mean'), y=('y', 'mean'), players=('nfl_id', 'size'))


@dataclass
class Pairing:
    """Everything needed to draw and explain one drill-and-stat graph."""
    points: pd.DataFrame
    trails: list
    fit: Fit
    other_fit: object  # Fit with the unusual-rep switch the other way, a message, or None for official times
    has_unusual: bool


def pairing(reps, plays, slot, measure, minimum, exclude_unusual, info):
    """plays is the Trail of plays for the category, reps come from steps.mark_unusual.

    info is oline_combine_results. measure is only used if the slot has no time of its own.
    """
    stat = steps.player_stat(plays, slot.stat, slot.category, minimum)
    about = info[['nfl_id', 'combine_position', 'draft_year']]
    if slot.time in OFFICIAL_TIMES.values():
        drill = steps.player_official_time(info, slot.time)
        points = steps.pair(drill, stat).merge(about, on='nfl_id', how='left')
        return Pairing(points, [drill, stat], fit(points['x'], points['y']), None, False)
    measure = slot.time or measure

    def combine(exclude):
        drill, stat_part = steps.player_drill(reps, slot.drill_id, measure, exclude), stat.copy()
        points = steps.pair(drill, stat_part)
        return points, [drill, stat_part]

    points, trails = combine(exclude_unusual)
    other_points, _ = combine(not exclude_unusual)
    try:
        other_fit = fit(other_points['x'], other_points['y'])
    except GraphError as error:
        other_fit = str(error)
    kept = points if not exclude_unusual else other_points
    points = points.merge(about, on='nfl_id', how='left')
    return Pairing(points, trails, fit(points['x'], points['y']), other_fit, bool(kept['unusual_reps'].sum()))


def style(figure, colors, title, subtitle, x_title, y_title, height):
    figure.update_layout(
        title=dict(text=title, x=0, xanchor='left', y=0.97, yanchor='top',
                   font=dict(size=16, color=colors['ink']),
                   subtitle=dict(text=subtitle, font=dict(size=12, color=colors['muted']))),
        height=height, margin=dict(l=60, r=16, t=92, b=96), hovermode='closest',
        paper_bgcolor=colors['surface'], plot_bgcolor=colors['surface'], font=dict(color=colors['ink']),
        legend=dict(orientation='h', x=0, y=-0.24, yanchor='top', font=dict(color=colors['muted'])),
    )
    axis = dict(gridcolor=colors['grid'], zeroline=False, tickfont=dict(color=colors['muted']))
    figure.update_xaxes(title=dict(text=x_title, font=dict(color=colors['muted'])), **axis)
    figure.update_yaxes(title=dict(text=y_title, font=dict(color=colors['muted'])), **axis)
    return figure


def pairing_figure(slot, result, measure, colors):
    points, line = result.points, result.fit
    name, unit, _ = STATS.get(slot.stat, (slot.stat, 'average per play', ''))
    measure = slot.time or measure
    attempts = '' if slot.time in OFFICIAL_TIMES.values() else ' (%{customdata[3]} attempts)'
    figure = go.Figure()
    for unusual, label, color, symbol in [(False, 'Player', colors['dot'], 'circle'),
                                          (True, 'Player with an unusual rep', colors['unusual'], 'diamond')]:
        part = points[(points['unusual_reps'] > 0) == unusual]
        if len(part):
            figure.add_scatter(
                x=part['x'], y=part['y'], mode='markers', name=label,
                marker=dict(color=color, symbol=symbol, size=9, line=dict(color=colors['surface'], width=1.5)),
                customdata=part[['nfl_id', 'combine_position', 'draft_year', 'attempts', 'plays']],
                hovertemplate='Player %{customdata[0]}, %{customdata[1]}, %{customdata[2]} draft<br>'
                              f'{measure_name(measure)}: %{{x:.2f}}{attempts}<br>'
                              f'{name}: %{{y:.3f}} (%{{customdata[4]:,}} plays)<extra></extra>')
    groups = group_averages(points)
    figure.add_scatter(
        x=groups['x'], y=groups['y'], mode='lines+markers', name='Average of five groups',
        line=dict(color=colors['groups'], width=2), marker=dict(size=8, symbol='square'),
        customdata=groups[['players']],
        hovertemplate='Group of %{customdata[0]} players<br>%{x:.2f}, average %{y:.3f}<extra></extra>')
    ends = np.array([points['x'].min(), points['x'].max()])
    figure.add_scatter(x=ends, y=line.intercept + line.slope * ends, mode='lines', name='Straight-line fit',
                       line=dict(color=colors['ink'], width=2, dash='dash'), hoverinfo='skip')
    return style(figure, colors, f'{slot.graph}. {name}',
                 f'{line}<br>slope {line.slope:.3g} · {line.n} players',
                 measure_name(measure), f'{name}<br>({unit})', 460)


def time_bins(points, column):
    """Median snaps in each time range. Worked in whole hundredths so 5.10 never lands in 5.0–5.1."""
    width = TIMES[column][2]
    start = (points[column] * 100).round().astype(int) // width * width
    bins = points.groupby(start.rename('start'))['career_offensive_snaps'].agg(median='median', players='size')
    return bins.reindex(range(bins.index.min(), bins.index.max() + 1, width)).assign(
        players=lambda table: table['players'].fillna(0).astype(int)).rename_axis('start').reset_index()


def snaps_figure(points, column, colors):
    if points.empty:
        raise GraphError('No players are left. Select at least one draft class.')
    graph, name, width = TIMES[column]
    bins = time_bins(points, column)
    try:
        line = str(fit(points[column], points['career_offensive_snaps']))
    except GraphError as error:
        line = f'No correlation: {error}'
    digits = 1
    labels = [f'{start / 100:.{digits}f}–{(start + width) / 100:.{digits}f}' for start in bins['start']]
    centers = (bins['start'] + width / 2) / 100
    figure = go.Figure()
    figure.add_bar(x=centers, y=bins['median'], width=width / 100 * 0.94, name='Median snaps in the time range',
                   marker=dict(color=colors['bar'], cornerradius=4), customdata=np.column_stack([labels, bins['players']]),
                   hovertemplate='%{customdata[0]} s<br>Median %{y:,.0f} snaps, %{customdata[1]} players<extra></extra>')
    figure.add_scatter(
        x=points[column], y=points['career_offensive_snaps'], mode='markers', name='Player',
        marker=dict(color=colors['dot'], size=8, line=dict(color=colors['surface'], width=1.5)),
        customdata=points[['nfl_id', 'combine_position', 'draft_year']],
        hovertemplate='Player %{customdata[0]}, %{customdata[1]}, %{customdata[2]} draft<br>'
                      '%{x:.2f} s, %{y:,} snaps<extra></extra>')
    style(figure, colors, f'{graph}. {name} and career offensive snaps',
          f'{line}<br>{len(points)} players with an official time', f'{name} time (seconds)', 'Career offensive snaps', 480)
    figure.update_xaxes(tickvals=centers, showgrid=False,
                        ticktext=[f'{label}<br>n = {count}' for label, count in zip(labels, bins['players'])])
    top = points['career_offensive_snaps'].max()
    figure.update_yaxes(range=[-0.04 * top, 1.06 * top], tickformat=',')  # room for dots at zero
    return figure
