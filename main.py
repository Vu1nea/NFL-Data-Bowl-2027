import plotly.graph_objects as go
from plotly.subplots import make_subplots
from analysis.drills.o_line_drills import drill_avgs

print(drill_avgs.round(2).to_string())

# One panel per stat: the units differ, so they can't share an axis.
DRILL_LABELS = {
    'OL_PULL_DRILL_FOLD_BLOCK_RIGHT': 'Pull: fold block right',
    'OL_PULL_DRILL_DEEP_SHORT_PULL_LEFT': 'Pull: deep short pull left',
    'OL_PULL_DRILL_LONG_PULL_RIGHT': 'Pull: long pull right',
    'PASS_RUSH_DROP': 'Pass rush drop',
    'SCREEN_DRILL': 'Screen',
    'FIVE_YARD_WAVE_DRILL_SLIDE_AND_SHUFFLE': '5-yard wave (slide & shuffle)',
    'FORTY_YARD_DASH': '40-yard dash',
    'THREE_CONE_DRILL': '3-cone',
    'SHORT_SHUTTLE': 'Short shuttle',
    'PASS_PRO_MIRROR_DRILL': 'Pass pro mirror',
}
PANELS = {  # column: (title, axis label)
    'avg_speed': ('Average speed', 'yards / second'),
    'top_speed': ('Top speed', 'yards / second'),
    'avg_accel': ('Average acceleration', 'yards / second²'),
    'top_accel': ('Top acceleration', 'yards / second²'),
    'distance': ('Distance in tracked window', 'yards'),
    'duration': ('Length of tracked window', 'seconds'),
}
names = [f"{DRILL_LABELS[d]} (n={n})" for d, n in zip(drill_avgs.index, drill_avgs['players'])]

fig = make_subplots(
    rows=3, cols=2, shared_yaxes=True, horizontal_spacing=0.06, vertical_spacing=0.09,
    subplot_titles=[title for title, _ in PANELS.values()],
)
for i, (column, (title, unit)) in enumerate(PANELS.items()):
    row, col = i // 2 + 1, i % 2 + 1
    fig.add_trace(go.Bar(
        x=drill_avgs[column], y=names, orientation='h', marker_color='#2a78d6',
        texttemplate='%{x:.1f}', textposition='outside', cliponaxis=False,
        hovertemplate=f'%{{y}}<br>{title}: %{{x:.2f}} {unit}<extra></extra>',
    ), row=row, col=col)
    fig.update_xaxes(title_text=unit, range=[0, drill_avgs[column].max() * 1.12], row=row, col=col)

fig.update_yaxes(autorange='reversed')
fig.update_xaxes(gridcolor='#e6e5e0', zeroline=False)
fig.update_layout(
    title=dict(
        text='Offensive linemen: average combine drill stats, 2023–2025'
             '<br><sup>Reps averaged per player, then across players. n = players. '
             'Distance and duration cover only the tracked window, not the official drill.</sup>',
        y=0.98,
    ),
    template='plotly_white', paper_bgcolor='#fcfcfb', plot_bgcolor='#fcfcfb',
    font=dict(color='#0b0b0b', size=12), showlegend=False, bargap=0.3,
    width=1200, height=1150, margin=dict(l=220, r=40, t=120, b=60),
)
fig.write_html('transformations/ol_drill_averages.html', include_plotlyjs=True)
print('Chart saved to transformations/ol_drill_averages.html')
