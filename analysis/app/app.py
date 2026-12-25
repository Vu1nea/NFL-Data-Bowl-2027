"""Offensive linemen: combine results against NFL snaps and play results.

Run from the project root:  .venv/bin/streamlit run analysis/app/app.py
Plan: plans/o_line_transformed_visuals.md. Reads only analysis/transformed.
"""
import sys
from functools import partial
from pathlib import Path

import pandas as pd
import streamlit as st

# Streamlit puts this folder on the path, not the project root.
ROOT = str(Path(__file__).resolve().parents[2])
if ROOT not in sys.path:
    sys.path.append(ROOT)

from analysis.app import charts, steps
from analysis.app.steps import GraphError

DEFAULTS = {'minimum': 100, 'minimum_pressures': 10, 'exclude_unusual': False,
            'passing_measure': 'top_speed', 'rushing_measure': 'top_speed'}
CATEGORY_TITLES = {'passing': 'Passing drills', 'rushing': 'Running drills'}


def keep_settings():
    """Streamlit forgets a control when its page is left. Setting its value again on every run keeps it."""
    for key, default in DEFAULTS.items():
        st.session_state[key] = st.session_state.get(key, default)
    if 'draft_years' in st.session_state:
        st.session_state['draft_years'] = st.session_state['draft_years']


@st.cache_resource
def load(name, modified):
    """modified is the file's timestamp, so a rebuild is picked up."""
    return steps.load(name)


def table(name):
    path = steps.TRANSFORMED / name
    return load(name, path.stat().st_mtime if path.exists() else None)


@st.cache_resource
def play_trail(category, modified):
    trail = steps.real_plays(steps.load('oline_plays.parquet'))
    return steps.run_plays(trail) if category == 'rushing' else trail


def plays_for(category):
    path = steps.TRANSFORMED / 'oline_plays.parquet'
    return play_trail(category, path.stat().st_mtime if path.exists() else None)


def palette():
    return charts.COLORS['dark' if st.context.theme.type == 'dark' else 'light']


def show_steps(graph, sources, trails, plotted):
    """The "How this was made" panel."""
    with st.expander(f'How {graph} was made'):
        st.markdown('**Sources**\n' + '\n'.join(f'- `{file}`: {columns}' for file, columns in sources.items()))
        parts = []
        try:
            build = table('transform_log.csv')
            names = [Path(file).stem for file in sources]
            parts.append(build[build['table'].isin(names)].assign(stage='Data build'))
        except GraphError as error:
            st.error(f'The data build steps are missing. {error}')
        for trail in trails:
            parts.append(pd.DataFrame(trail.steps).assign(stage='App'))
        log = pd.concat(parts, ignore_index=True)
        log['flag'] = log['flagged'].map({True: '⚠️', False: ''})
        st.dataframe(log[['flag', 'step', 'why', 'rows_before', 'rows_after', 'players_before', 'players_after',
                          'rows_affected', 'stage', 'table']], hide_index=True, width='stretch',
                     column_config={'flag': st.column_config.TextColumn('Flag', width=40)})
        st.caption('Flagged steps (⚠️) remove, average, fill or reinterpret data, or point out suspicious rows, so they '
                   'could change the result. In oline_plays a row is one lineman on one play.')
        left, right = st.columns(2)
        # Built only when clicked: some graphs remove tens of thousands of rows.
        left.download_button('Removed rows', lambda: steps.removed_rows(trails).to_csv(index=False),
                             f'{graph}_removed_rows.csv', 'text/csv', key=f'{graph}_removed', on_click='ignore')
        right.download_button('Plotted data', lambda: plotted.to_csv(index=False),
                              f'{graph}_plotted_data.csv', 'text/csv', key=f'{graph}_plotted', on_click='ignore')


def general_stats():
    st.title('General Stats')
    st.write('Do faster linemen at the combine play more in the NFL? Bars show the median career offensive snaps in '
             'each time range, and dots show players. These are binned bars, not a histogram, because the height is '
             'snaps and not a count of players.')
    try:
        results, career = table('oline_combine_results.parquet'), table('oline_career.parquet')
        steps.require(results, 'oline_combine_results.parquet', 'draft_year')
    except GraphError as error:
        st.error(str(error))
        return
    years = sorted(results['draft_year'].unique().tolist())
    st.session_state.setdefault('draft_years', years)
    chosen = st.multiselect('Draft class', years, key='draft_years')
    st.warning('Older draft classes have had more seasons to add snaps. Pick one class for a fairer comparison. '
               'Players without an official time are left out.')
    for column, (graph, name, _) in charts.TIMES.items():
        with st.container(border=True):
            try:
                trail = steps.timed_players(results, career, column, chosen)
                figure = charts.snaps_figure(trail.df, column, palette())
            except GraphError as error:
                st.error(f'**{graph}. {name}** can\'t be drawn. {error}')
                continue
            st.plotly_chart(figure, width='stretch', key=graph)
            show_steps(graph, {
                'oline_combine_results.parquet': f'`{column}`, `draft_year`, `combine_position`',
                'oline_career.parquet': '`career_offensive_snaps`',
            }, [trail], trail.df)


def draw_pairing(slot, result, measure):
    """One graph with its warnings and panel. result is a Pairing, or the GraphError that stopped it."""
    with st.container(border=True):
        if isinstance(result, GraphError):
            st.error(f'**{slot.graph}. {charts.stat_name(slot.stat)}** can\'t be drawn. {result}')
            return
        st.plotly_chart(charts.pairing_figure(slot, result, measure, palette()), width='stretch', key=slot.graph)
        if result.has_unusual:
            other = 'With' if st.session_state['exclude_unusual'] else 'Without'
            players = f', {result.other_fit.n} players' if isinstance(result.other_fit, charts.Fit) else ''
            st.caption(f'{other} unusual reps: {result.other_fit}{players}')
        if slot.warning:
            st.caption(f'⚠️ {slot.warning}')
        show_steps(slot.graph, {
            'oline_combine_drills.parquet': f'`{measure}` for drill {slot.drill_id} (`{slot.drill}`)',
            'oline_plays.parquet': f'`{slot.stat}`',
        }, result.trails, result.points)


def summary_row(slot, result, other_r):
    row = {'Graph': slot.graph, 'Stat': charts.stat_name(slot.stat)}
    if isinstance(result, GraphError):
        return row | {'Note': str(result)}
    line, other = result.fit, result.other_fit
    return row | {'r': line.r, '95% low': line.low, '95% high': line.high, 'Slope': line.slope, 'Players': line.n,
                  other_r: other.r if isinstance(other, charts.Fit) else None}


def settings(categories):
    """The sidebar controls. They apply to every drill page."""
    with st.sidebar:
        st.subheader('Settings for all drill pages')
        for category in categories:
            st.selectbox(f'Drill measure for {category} graphs', list(charts.MEASURE_NAMES),
                         format_func=charts.MEASURE_NAMES.get, key=f'{category}_measure')
        st.number_input('Minimum plays per player', 1, 2000, step=10, key='minimum')
        if 'passing' in categories:
            st.number_input('Minimum pressures for time to pressure', 1, 200, key='minimum_pressures',
                            help='Lower because this stat only exists on plays where the player allowed a pressure.')
        st.toggle('Exclude unusual drill reps', key='exclude_unusual',
                  help='Reps with a measure far outside the normal range for the drill, probably tracking errors. '
                       'They are kept and marked by default.')


def all_slots(category):
    drills, play_stats = table('oline_drills.csv'), table('oline_play_stats.csv')
    steps.require(drills, 'oline_drills.csv', 'drill_id', 'drill_name', 'category')
    steps.require(play_stats, 'oline_play_stats.csv', 'stat', 'category')
    return charts.slots(drills, play_stats, category)


def drill_results(category, slots):
    """(slot, Pairing or GraphError) for each slot, using the sidebar settings."""
    info = table('oline_combine_results.parquet')
    steps.require(info, 'oline_combine_results.parquet', 'nfl_id', 'combine_position', 'draft_year')
    info = info[['nfl_id', 'combine_position', 'draft_year']]
    # A problem with the shared data takes the place of every graph instead of removing them.
    try:
        plays, reps = plays_for(category), steps.mark_unusual(table('oline_combine_drills.parquet'))
    except GraphError as error:
        return [(slot, error) for slot in slots]
    state, results = st.session_state, []
    for slot in slots:
        minimum = state['minimum_pressures' if slot.stat == 'time_to_pressure_allowed' else 'minimum']
        try:
            result = charts.pairing(reps, plays, slot, state[f'{category}_measure'], minimum,
                                    state['exclude_unusual'], info)
        except GraphError as error:
            result = error
        results.append((slot, result))
    return results


def show_summary(results):
    other_r = f"r {'with' if st.session_state['exclude_unusual'] else 'without'} unusual reps"
    summary = pd.DataFrame([summary_row(*item, other_r) for item in results], columns=[
        'Graph', 'Stat', 'r', '95% low', '95% high', 'Slope', 'Players', other_r, 'Note'])
    st.dataframe(summary.dropna(axis=1, how='all'), hide_index=True, width='stretch', column_config={
        column: st.column_config.NumberColumn(format='%.2f') for column in ('r', '95% low', '95% high', other_r)
    } | {'Slope': st.column_config.NumberColumn(format='%.3g')})


def show_warnings(category):
    count, measures = len(all_slots(category)), len(charts.MEASURE_NAMES)
    st.warning(f'**Chance results.** {count} {category} graphs across {measures} drill measures is '
               f'{count * measures} correlations. About {round(count * measures * 0.05)} would pass the usual 5% test '
               'by luck alone.')
    if category == 'rushing':
        st.warning(f'**Team results.** {charts.RUSHING_WARNING} Nothing here measures one player\'s run blocking.')


def drill_page(category, drill):
    settings([category])
    st.title(charts.drill_name(drill))
    st.write(f'This drill against every {category} stat. Each dot is one player: their average drill result and their '
             'average over their NFL plays. Regular season and playoffs only, without plays nullified by penalty.')
    try:
        show_warnings(category)
        results = drill_results(category, [slot for slot in all_slots(category) if slot.drill == drill])
    except GraphError as error:
        st.error(str(error))
        return
    show_summary(results)
    for i in range(0, len(results), 2):
        for column, item in zip(st.columns(2), results[i:i + 2]):
            with column:
                draw_pairing(*item, st.session_state[f'{category}_measure'])


def overview():
    settings(list(CATEGORY_TITLES))
    st.title('All Drills Overview')
    st.write('The correlation (r) behind every drill graph, to compare drills. The graphs are on each drill\'s page.')
    try:
        play_stats = table('oline_play_stats.csv')
        steps.require(play_stats, 'oline_play_stats.csv', 'stat', 'category')
        for stat in charts.unlabeled(play_stats):
            st.error(f'`{stat}` has no graphs: it is not labeled passing or rushing in `oline_play_stats.csv`. '
                     'Labels are set in `analysis/transform.py`.')
        for category, title in CATEGORY_TITLES.items():
            st.header(title)
            show_warnings(category)
            results = drill_results(category, all_slots(category))
            for drill in dict.fromkeys(slot.drill for slot, _ in results):
                st.subheader(charts.drill_name(drill))
                show_summary([item for item in results if item[0].drill == drill])
    except GraphError as error:
        st.error(str(error))


def tracking_data():
    st.title('Tracking Data')
    st.info('Nothing here yet.')


def pages():
    """The sidebar menu: one page per drill in oline_drills.csv, grouped by category."""
    menu = {'': [st.Page(general_stats, title='General Stats', default=True),
                 st.Page(overview, title='All Drills Overview')]}
    for category, title in CATEGORY_TITLES.items():
        try:
            drills = list(dict.fromkeys(slot.drill for slot in all_slots(category)))
        except GraphError:  # the overview page shows the reason
            continue
        menu[title] = [st.Page(partial(drill_page, category, drill), title=charts.drill_name(drill),
                               url_path=drill.lower()) for drill in drills]
    menu['Tracking'] = [st.Page(tracking_data, title='Tracking Data')]
    return menu


def main():
    st.set_page_config(page_title='Offensive linemen', layout='wide')
    keep_settings()
    st.navigation(pages()).run()


if __name__ == '__main__':
    main()
