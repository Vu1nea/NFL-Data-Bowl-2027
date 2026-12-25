"""Animate one typical offensive line rep of each drill from its x/y tracking.

Run from the project root:  .venv/bin/python -m analysis.drills.drill_visuals
Writes transformations/ol_drill_motion.html.
"""
import sys
from pathlib import Path

import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots

# Running this file directly puts analysis/ on the path, not the project root.
sys.path.append(str(Path(__file__).resolve().parents[2]))

from analysis.drills.drills import OL_DRILLS
from analysis.drills.o_line_drills import o_line_tracking, reps
from analysis.players import Players

OUTPUT = Path(__file__).resolve().parents[2] / 'transformations' / 'ol_drill_motion.html'
FRAME_MS = 100  # tracking is 10 frames per second
FIELD_LENGTH, FIELD_WIDTH = 120, 160 / 3  # yards, end zones included
PLOT_ASPECT = 0.9  # width / height of the field panel
# The field is drawn upright: tracking x (end zone to end zone) is the screen's vertical axis
# and tracking y (sideline to sideline) is horizontal, reversed so a player facing +x has
# their right on screen right.
AXIS_NOTE = ('Note: for the purpose of this visualization the x and y are switched on screen, '
             'but x is still end zone to end zone and y is sideline to sideline.')
YARD_LINES = range(10, 111, 5)


def yard_label(x):
    number = 50 - abs(x - 60)
    return 'G' if number == 0 else str(int(number))


def draw_field(fig):
    fig.add_shape(type='rect', x0=0, x1=FIELD_WIDTH, y0=0, y1=FIELD_LENGTH, fillcolor='#3f7d3a',
                  line=dict(color='white', width=3), layer='below', row=1, col=1)
    for end in (0, 110):
        fig.add_shape(type='rect', x0=0, x1=FIELD_WIDTH, y0=end, y1=end + 10, fillcolor='#2f5f2c',
                      line_width=0, layer='below', row=1, col=1)
    for x in YARD_LINES:
        fig.add_shape(type='line', x0=0, x1=FIELD_WIDTH, y0=x, y1=x, layer='below',
                      line=dict(color='rgba(255,255,255,0.7)', width=2), row=1, col=1)
    # One-yard hash marks at the NFL hashes and both sidelines.
    hash_x, hash_y = [], []
    for x in range(11, 110):
        for y0 in (0.3, 23.2, FIELD_WIDTH - 23.9, FIELD_WIDTH - 1):
            hash_x += [x, x, None]
            hash_y += [y0, y0 + 0.7, None]
    fig.add_trace(go.Scatter(x=hash_y, y=hash_x, mode='lines', hoverinfo='skip',
                             line=dict(color='white', width=1)), row=1, col=1)
    numbered = range(20, 101, 10)
    fig.add_trace(go.Scatter(
        x=[10] * 9 + [FIELD_WIDTH - 10] * 9, y=list(numbered) * 2, mode='text',
        text=[yard_label(x) for x in numbered] * 2, hoverinfo='skip',
        textfont=dict(color='rgba(255,255,255,0.8)', size=22),
    ), row=1, col=1)


def typical_event(drill):
    """(nfl_id, event_id) of the rep closest to the drill's median duration and distance."""
    r = reps.loc[drill][['duration', 'distance']]
    return ((r - r.median()).abs() / r.std()).sum(axis=1).idxmin()


def animate(drill, players):
    nfl_id, event_id = typical_event(drill)
    rep = o_line_tracking[
        (o_line_tracking['event_id'] == event_id) & (o_line_tracking['nfl_id'] == nfl_id)
    ].sort_values('time')
    x, y, s, a = (rep[c].to_numpy() for c in ('x', 'y', 's', 'a'))
    t = np.arange(len(rep)) * FRAME_MS / 1000
    covered = np.cumsum(rep['step'].to_numpy())
    player = players.loc[nfl_id]

    fig = make_subplots(
        rows=2, cols=1, row_heights=[0.68, 0.32], vertical_spacing=0.12,
        subplot_titles=['Field (↑ forward, → player’s right)', 'Speed over time'],
    )
    # Traces 0-4 are fixed; 5-7 move with each frame.
    draw_field(fig)
    fig.add_trace(go.Scatter(
        x=y, y=x, mode='markers', marker=dict(color='white', size=4, opacity=0.6),
        customdata=np.column_stack([t, s, x, y]),
        hovertemplate='t = %{customdata[0]:.1f} s<br>%{customdata[1]:.2f} yd/s'
                      '<br>x %{customdata[2]:.1f}, y %{customdata[3]:.1f}<extra></extra>',
    ), row=1, col=1)
    fig.add_trace(go.Scatter(
        x=[y[0], y[-1]], y=[x[0], x[-1]], mode='markers+text', text=['Start', 'End'],
        textposition=['top center', 'bottom center'], textfont=dict(color='white'), hoverinfo='skip',
        marker=dict(symbol=['circle-open', 'square-open'], size=18, color='white', line_width=2),
    ), row=1, col=1)
    fig.add_trace(go.Scatter(
        x=t, y=s, mode='lines', line=dict(color='#2a78d6', width=2),
        hovertemplate='t = %{x:.1f} s<br>%{y:.2f} yd/s<extra></extra>',
    ), row=2, col=1)

    def moving(i):
        return [
            go.Scatter(x=y[:i + 1], y=x[:i + 1], mode='lines', line=dict(color='#ffd23f', width=3),
                       hoverinfo='skip'),
            go.Scatter(x=[y[i]], y=[x[i]], mode='markers', hoverinfo='skip',
                       marker=dict(size=18, color='#eb6834', line=dict(color='white', width=2))),
            go.Scatter(x=[t[i]], y=[s[i]], mode='markers', hoverinfo='skip',
                       marker=dict(size=11, color='#eb6834')),
        ]

    def readout(i):
        return dict(
            text=f'<b>t = {t[i]:.1f} s</b>   {s[i]:.1f} yd/s   {a[i]:.1f} yd/s²<br>'
                 f'covered {covered[i]:.1f} yd   x {x[i]:.1f}, y {y[i]:.1f}',
            x=0, y=1.05, xref='paper', yref='paper', xanchor='left', yanchor='bottom',
            showarrow=False, align='left', font_size=14,
        )

    for i, trace in enumerate(moving(0)):
        fig.add_trace(trace, row=2 if i == 2 else 1, col=1)
    titles = list(fig.layout.annotations)
    fig.frames = [
        go.Frame(name=str(i), data=moving(i), traces=[5, 6, 7],
                 layout=dict(annotations=titles + [readout(i)]))
        for i in range(len(rep))
    ]

    def play(label, speed):
        return dict(label=label, method='animate', args=[None, dict(
            frame=dict(duration=FRAME_MS / speed, redraw=True), transition=dict(duration=0),
            mode='immediate', fromcurrent=True)])

    pause = dict(label='Pause', method='animate', args=[[None], dict(
        frame=dict(duration=0, redraw=False), mode='immediate')])

    # A window around the rep, shaped like the panel so a yard is the same length both ways.
    half_across = max(np.ptp(y) / 2 + 3, (np.ptp(x) / 2 + 3) * PLOT_ASPECT)
    mid_along, mid_across = (x.min() + x.max()) / 2, (y.min() + y.max()) / 2
    half_along = half_across / PLOT_ASPECT
    zoom = {'xaxis.range': [mid_across + half_across, mid_across - half_across],
            'yaxis.range': [mid_along - half_along, mid_along + half_along]}
    full = {'xaxis.range': [FIELD_WIDTH + 1, -1], 'yaxis.range': [-1, FIELD_LENGTH + 1]}

    fig.update_xaxes(range=zoom['xaxis.range'], title='y: sideline to sideline (yards)',
                     constrain='domain', showgrid=False, zeroline=False, row=1, col=1)
    fig.update_yaxes(range=zoom['yaxis.range'], title='x: end zone to end zone',
                     tickvals=list(YARD_LINES), ticktext=[yard_label(v) for v in YARD_LINES],
                     scaleanchor='x', scaleratio=1, constrain='domain', showgrid=False,
                     zeroline=False, row=1, col=1)
    fig.update_xaxes(title='seconds', row=2, col=1)
    fig.update_yaxes(title='yards / second', rangemode='tozero', row=2, col=1)
    fig.add_annotation(readout(0))
    buttons = dict(type='buttons', direction='left', x=0, xanchor='left', yanchor='top')
    fig.update_layout(
        template='plotly_white', showlegend=False, height=900,
        margin=dict(l=55, r=10, t=80, b=190),
        updatemenus=[
            dict(buttons, y=-0.09, buttons=[play('Play', 1), play('Slow (¼)', 0.25), pause]),
            dict(buttons, y=-0.15, buttons=[
                dict(label='Zoom to drill', method='relayout', args=[zoom]),
                dict(label='Full field', method='relayout', args=[full])]),
        ],
        sliders=[dict(
            x=0, len=1, y=-0.21, currentvalue=dict(visible=False),
            steps=[dict(label=f'{t[i]:.1f}', method='animate', args=[[str(i)], dict(
                frame=dict(duration=0, redraw=True), mode='immediate', transition=dict(duration=0))])
                for i in range(len(rep))],
        )],
    )
    heading = (f"<h2>{drill.replace('_', ' ').title().replace('Ol ', 'OL ')}</h2>"
               f"<p>{player['display_name']} ({player['nfl_position']}), draft class "
               f"{rep['draft_year'].iloc[0]}, attempt {rep['attempt'].iloc[0]}, {t[-1]:.1f} s</p>")
    return heading, fig


def main():
    players = Players().df.set_index('nfl_id')
    sections = []
    for i, drill in enumerate(OL_DRILLS):
        heading, fig = animate(drill, players)
        sections.append(heading + fig.to_html(
            full_html=False, include_plotlyjs='cdn' if i == 0 else False, auto_play=False,
            config={'responsive': True, 'displayModeBar': False}))
    # The real </body> matters: without it, live-preview servers inject their reload
    # script before an </svg> inside the page's scripts, which breaks it.
    OUTPUT.write_text(
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<title>OL drill motion</title>'
        '<meta name="claude:search" content="Animated top-down views of offensive line combine drills. '
        'Play or scrub each rep on a football field and watch speed over time.">'
        '<style>body{font-family:system-ui,sans-serif;background:#fff;color:#0b0b0b;'
        'max-width:700px;margin:0 auto;padding:12px}h2{font-size:1.15rem;margin:32px 0 4px}'
        'p{margin:0 0 8px;font-size:.9rem;line-height:1.4}</style></head><body>'
        f'<p>{AXIS_NOTE}</p>' + ''.join(sections) + '</body></html>',
        encoding='utf-8',
    )
    print(f'Saved {OUTPUT}')


if __name__ == '__main__':
    main()
