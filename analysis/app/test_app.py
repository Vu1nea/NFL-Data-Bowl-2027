"""Run from the project root:  .venv/bin/python -m unittest analysis.app.test_app

One class at a time also works, e.g. analysis.app.test_app.Filters
"""
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd
from streamlit.testing.v1 import AppTest

from analysis.app import charts, steps

APP = str(Path(__file__).with_name('app.py'))
real_load = steps.load


DRILLS = {'passing': ['PASS_RUSH_DROP', 'SCREEN_DRILL', 'FIVE_YARD_WAVE_DRILL_SLIDE_AND_SHUFFLE',
                      'PASS_PRO_MIRROR_DRILL'],
          'rushing': ['OL_PULL_DRILL_FOLD_BLOCK_RIGHT', 'OL_PULL_DRILL_DEEP_SHORT_PULL_LEFT',
                      'OL_PULL_DRILL_LONG_PULL_RIGHT']}

OFFICIAL = {'FORTY_YARD_DASH': 'forty', 'THREE_CONE_DRILL': 'three_cone', 'SHORT_SHUTTLE': 'short_shuttle'}


def run_page(call):
    script = ('import streamlit as st\nfrom analysis.app import app\nst.cache_resource.clear()\n'
              f'app.keep_settings()\napp.{call}')
    return AppTest.from_string(script, default_timeout=120).run()


def run_drill(category, drill):
    return run_page(f'drill_page({category!r}, {drill!r})')


def graph_ids(page):
    return [chart.proto.id.split('-')[-1] for chart in page.get('plotly_chart')]


class Data(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plays = steps.load('oline_plays.parquet')
        cls.reps = steps.load('oline_combine_drills.parquet')
        cls.info = steps.load('oline_combine_results.parquet')[['nfl_id', 'combine_position', 'draft_year']]
        cls.drills = steps.load('oline_drills.csv')
        cls.play_stats = steps.load('oline_play_stats.csv')
        cls.passing = steps.real_plays(cls.plays)
        cls.rushing = steps.run_plays(cls.passing)
        cls.marked = steps.mark_unusual(cls.reps)


class Slots(Data):
    def test_every_pair_once_and_categories_never_mix(self):
        seen = []
        for category, drill_category in (('passing', 'Passing Drills'), ('rushing', 'Running Drills')):
            drills = set(self.drills.loc[self.drills['category'] == drill_category, 'drill_name'])
            stats = set(self.play_stats.loc[self.play_stats['category'] == category, 'stat'])
            pairs = [(slot.drill, slot.stat) for slot in charts.slots(self.drills, self.play_stats, category)]
            self.assertEqual(len(pairs), len(set(pairs)))
            self.assertEqual(set(pairs), {(drill, stat) for drill in drills for stat in stats})
            seen += pairs
        self.assertEqual(len(seen), 34)

    def test_numbers_match_the_plan(self):
        graphs = {slot.graph: (slot.drill, slot.stat) for category in charts.CATEGORIES
                  for slot in charts.slots(self.drills, self.play_stats, category)}
        self.assertEqual(graphs['P1'], ('PASS_RUSH_DROP', 'pressure_allowed'))
        self.assertEqual(graphs['P28'], ('PASS_PRO_MIRROR_DRILL', 'dropback_duration'))
        self.assertEqual(graphs['R3'], ('OL_PULL_DRILL_LONG_PULL_RIGHT', 'pre_penalty_yards_gained'))

    def test_time_graphs(self):
        stats = {category: set(self.play_stats.loc[self.play_stats['category'] == category, 'stat'])
                 for category in charts.CATEGORIES}
        pulls = charts.movement_slots(self.drills, self.play_stats)
        self.assertEqual([slot.graph for slot in pulls], ['T1', 'T2', 'T3', 'T4'])
        self.assertEqual({(slot.drill, slot.stat) for slot in pulls},
                         {(drill, stat) for drill in DRILLS['rushing'][1:] for stat in stats['rushing']})
        official = charts.official_slots(self.drills, self.play_stats)
        self.assertEqual([slot.graph for slot in official], [f'O{i}' for i in range(1, 28)])
        self.assertEqual({(slot.drill, slot.time, slot.category, slot.stat) for slot in official},
                         {(drill, time, category, stat) for drill, time in OFFICIAL.items()
                          for category in stats for stat in stats[category]})

    def test_no_running_stat_uses_yards_gained(self):
        self.assertNotIn('yards_gained', self.play_stats['stat'].tolist())


class Filters(Data):
    def test_run_filter(self):
        blank = self.passing.df[self.passing.df['pass_result'].isna()]
        self.assertEqual(steps.play_count(blank), 26_443)
        self.assertEqual(steps.play_count(self.rushing.df), 25_410)
        self.assertFalse(self.rushing.df['play_description'].str.contains('kneels').any())
        removed = {step: steps.play_count(rows) for _, step, rows in self.rushing.removed[-3:]}
        self.assertEqual(list(removed.values()), [808, 12, 213])

    def test_players_named_like_play_words_keep_their_runs(self):
        text = self.rushing.df['play_description']
        self.assertTrue(text.str.contains('M.Kneeland').any())
        for _, step, rows in self.rushing.removed:
            if step == 'Remove kneel-downs':
                self.assertTrue(rows['play_description'].str.contains('kneels').all())

    def test_unusual_reps(self):
        unusual = self.marked[self.marked['unusual'] != '']
        self.assertEqual((len(unusual), unusual['nfl_id'].nunique()), (44, 40))
        self.assertEqual(unusual['drill_id'].between(1, 7).sum(), 29)

    def test_known_problem_counts(self):
        def affected(stat, plays, step):
            trail = steps.player_stat(plays, stat, 'passing' if plays is self.passing else 'rushing', 1)
            return next(row['rows_affected'] for row in trail.steps if row['step'].startswith(step))
        self.assertEqual(affected('pressure_allowed', self.passing, 'Keep pass-block'), 177)
        self.assertEqual(affected('time_to_pressure_allowed', self.passing, 'Keep pressures timed'), 38)
        self.assertEqual(affected('dropback_duration', self.passing, 'Keep dropbacks over'), 31)
        yards = steps.player_stat(self.rushing, 'pre_penalty_yards_gained', 'rushing', 1).steps
        self.assertTrue(any('differ on 428 runs' in row['why'] for row in yards))
        epa = steps.player_stat(self.rushing, 'expected_points_added', 'rushing', 1).steps
        self.assertTrue(any(row['why'].endswith(' 8 runs.') for row in epa))

    def test_kept_plus_removed_is_everything(self):
        trails = [self.passing, self.rushing]
        for exclude in (False, True):
            for slot in (*charts.slots(self.drills, self.play_stats, 'passing'),
                         *charts.slots(self.drills, self.play_stats, 'rushing')):
                plays = self.passing if slot.category == 'passing' else self.rushing
                stat = steps.player_stat(plays, slot.stat, slot.category, 100)
                drill = steps.player_drill(self.marked, slot.drill_id, 'top_speed', exclude)
                steps.pair(drill, stat)
                trails += [drill, stat]
        for slot in charts.movement_slots(self.drills, self.play_stats):
            trails.append(steps.player_drill(self.marked, slot.drill_id, slot.time, True))
        for slot in charts.official_slots(self.drills, self.play_stats)[:3]:
            stat = steps.player_stat(self.passing, slot.stat, slot.category, 100)
            drill = steps.player_official_time(steps.load('oline_combine_results.parquet'), slot.time)
            steps.pair(drill, stat)
            trails += [drill, stat]
        for column in charts.TIMES:
            trails.append(steps.timed_players(steps.load('oline_combine_results.parquet'),
                                              steps.load('oline_career.parquet'), column, [2023]))
        for trail in trails:
            removed = {step: len(rows) for _, step, rows in trail.removed}
            for row in trail.steps:
                if row['step'] in removed:
                    self.assertEqual(row['rows_after'] + removed[row['step']], row['rows_before'], row['step'])
                    self.assertTrue(row['flagged'])
            for earlier, later in zip(trail.steps, trail.steps[1:]):
                self.assertEqual(earlier['rows_after'], later['rows_before'], later['step'])
            self.assertEqual(trail.steps[-1]['rows_after'], len(trail.df))
            self.assertEqual(len(steps.removed_rows([trail])), sum(removed.values()))

    def test_build_log_matches_the_files(self):
        log = steps.load('transform_log.csv')
        for name, rows in log.groupby('table', sort=False):
            self.assertEqual(rows['rows_after'].tolist()[:-1], rows['rows_before'].tolist()[1:])
            if name != 'oline_tracking':  # too big to load here
                self.assertEqual(rows['rows_after'].iloc[-1], len(steps.load(f'{name}.parquet')))
        text = log.loc[log['flagged'], 'step'].str.cat(sep=' ')
        self.assertIn('PASS_PRO-MIRROR_DRILL', text)
        self.assertIn('raw dis column', text)


class Numbers(Data):
    """Recompute results without steps.py or charts.py."""

    def check(self, graph, measure, minimum, exclude, plays):
        slot = next(slot for category in charts.CATEGORIES
                    for slot in charts.slots(self.drills, self.play_stats, category) if slot.graph == graph)
        trail = self.passing if slot.category == 'passing' else self.rushing
        result = charts.pairing(self.marked, trail, slot, measure, minimum, exclude, self.info)
        totals, bad = {}, set()
        for player, value in zip(plays['nfl_id'], plays[slot.stat]):
            if not pd.isna(value):
                totals.setdefault(player, []).append(float(value))
        reps = self.reps[self.reps['drill_id'] == slot.drill_id]
        for column in steps.MEASURES if exclude else []:
            low, high = np.percentile(reps[column], [25, 75])
            reach = 3 * (high - low)
            bad |= set(reps.index[(reps[column] < low - reach) | (reps[column] > high + reach)])
        tries = {}
        for index, player, value in zip(reps.index, reps['nfl_id'], reps[measure]):
            if index not in bad:
                tries.setdefault(player, []).append(value)
        players = sorted(p for p in totals if len(totals[p]) >= minimum and p in tries)
        x = np.array([sum(tries[p]) / len(tries[p]) for p in players])
        y = np.array([sum(totals[p]) / len(totals[p]) for p in players])
        points = result.points.sort_values('nfl_id')
        self.assertEqual(points['nfl_id'].tolist(), players)
        np.testing.assert_allclose(points['x'], x)
        np.testing.assert_allclose(points['y'], y)
        dx, dy = x - x.mean(), y - y.mean()
        r = (dx * dy).sum() / np.sqrt((dx ** 2).sum() * (dy ** 2).sum())
        z, reach = 0.5 * np.log((1 + r) / (1 - r)), 1.96 / np.sqrt(len(x) - 3)
        self.assertAlmostEqual(result.fit.r, r)
        self.assertAlmostEqual(result.fit.slope, (dx * dy).sum() / (dx ** 2).sum())
        self.assertAlmostEqual(result.fit.low, np.tanh(z - reach))
        self.assertAlmostEqual(result.fit.high, np.tanh(z + reach))
        return len(players)

    def test_pairings(self):
        plays = self.plays[(self.plays['season_type'] != 'PRE') & (self.plays['play_nullified_by_penalty'] == 'N')]
        text = plays['play_description']
        runs = plays[plays['pass_result'].isna() & ~text.str.contains('kneels')
                     & ~text.str.contains(r'\b[Pp]ass')
                     & ~(text.str.contains('FUMBLES') & ~text.str.contains(charts.steps.RUN_TEXT))]
        self.assertIn(self.check('P1', 'top_speed', 100, False, plays), range(65, 68))
        self.check('P1', 'distance', 100, True, plays)
        self.assertIn(self.check('P20', 'duration', 10, False, plays), range(64, 67))
        self.assertIn(self.check('R1', 'top_speed', 100, False, runs), range(53, 65))
        self.check('R6', 'avg_accel', 100, True, runs)

    def test_time_pairings(self):
        info = steps.load('oline_combine_results.parquet')
        slots = (charts.movement_slots(self.drills, self.play_stats)
                 + charts.official_slots(self.drills, self.play_stats))
        for graph in ('T1', 'T4', 'O1', 'O27'):
            slot = next(slot for slot in slots if slot.graph == graph)
            plays = (self.passing if slot.category == 'passing' else self.rushing).df
            if graph[0] == 'T':
                reps = self.reps[self.reps['drill_id'] == slot.drill_id]
                times = dict(zip(reps['nfl_id'], reps['movement_time']))  # one rep per player
                self.assertEqual(len(times), len(reps))
            else:
                times = dict(zip(info['nfl_id'], info[slot.time]))
            values = {}
            for player, value in zip(plays['nfl_id'], plays[slot.stat]):
                if not pd.isna(value):
                    values.setdefault(player, []).append(float(value))
            players = sorted(p for p in values if len(values[p]) >= 100 and not pd.isna(times.get(p, np.nan)))
            # The sidebar measure must not change a time graph.
            trail = self.passing if slot.category == 'passing' else self.rushing
            result = charts.pairing(self.marked, trail, slot, 'distance', 100, False, info)
            points = result.points.sort_values('nfl_id')
            self.assertEqual(points['nfl_id'].tolist(), players)
            x, y = [times[p] for p in players], [np.mean(values[p]) for p in players]
            np.testing.assert_allclose(points['x'], x)
            np.testing.assert_allclose(points['y'], y)
            self.assertAlmostEqual(result.fit.r, np.corrcoef(x, y)[0, 1])

    def test_movement_times_match_the_plan(self):
        for drill_id, count, median in ((6, 98, 2.53), (7, 93, 2.40)):
            times = self.reps.loc[self.reps['drill_id'] == drill_id, 'movement_time']
            self.assertEqual((times.notna().sum(), len(times)), (count, count))
            self.assertAlmostEqual(times.median(), median, places=2)
        self.assertTrue(self.reps.loc[~self.reps['drill_id'].isin([6, 7]), 'movement_time'].isna().all())

    def test_snaps_graphs(self):
        results, career = steps.load('oline_combine_results.parquet'), steps.load('oline_career.parquet')
        snaps = dict(zip(career['nfl_id'], career['career_offensive_snaps']))
        for column, players in (('forty', 95), ('three_cone', 61), ('short_shuttle', 64)):
            trail = steps.timed_players(results, career, column, [2023, 2024, 2025])
            self.assertEqual(len(trail.df), players)
            bins = charts.time_bins(trail.df, column)
            self.assertEqual(bins['players'].sum(), players)
            width = charts.TIMES[column][2]
            for start, median, count in bins.itertuples(index=False):
                inside = [snaps[p] for p, t in zip(results['nfl_id'], results[column])
                          if not pd.isna(t) and start <= round(t * 100) < start + width]
                self.assertEqual(len(inside), count)
                if inside:
                    self.assertEqual(np.median(inside), median)

    def test_p_value(self):
        # Published two-sided critical values of r.
        for n, r, p in ((10, 0.6319, 0.05), (10, 0.7646, 0.01), (30, 0.3610, 0.05), (30, 0.4629, 0.01)):
            self.assertAlmostEqual(charts.p_value(r, n), p, places=4)
            self.assertAlmostEqual(charts.p_value(-r, n), p, places=4)
        self.assertAlmostEqual(charts.p_value(0, 30), 1)

    def test_correlation_needs_enough_varied_players(self):
        for x, y in (([1, 2, 3], [1, 2, 3]), ([1] * 6, range(6)), (range(6), [0] * 6)):
            with self.assertRaises(steps.GraphError):
                charts.fit(np.array(x), np.array(y))


class Pages(unittest.TestCase):
    def test_app_opens(self):
        self.assertFalse(AppTest.from_file(APP, default_timeout=120).run().exception)

    def test_general_stats(self):
        page = run_page('general_stats()')
        self.assertFalse(page.exception)
        self.assertEqual(graph_ids(page), ['G1', 'G2', 'G3'])
        page.multiselect(key='draft_years').set_value([]).run()
        self.assertFalse(page.exception)
        self.assertEqual(len(page.error), 3)

    def test_tracking_page_is_blank(self):
        page = run_page('tracking_data()')
        self.assertFalse(page.exception)
        self.assertFalse(page.get('plotly_chart'))


class DrillPages(unittest.TestCase):
    def test_every_graph_on_exactly_one_page_and_only_transformed_files(self):
        opened, graphs = [], []

        def watch(name, original):
            def read(path, *args, **kwargs):
                opened.append(Path(path).resolve())
                return original(path, *args, **kwargs)
            return patch.object(pd, name, read)

        with watch('read_csv', pd.read_csv), watch('read_parquet', pd.read_parquet):
            for category, drills in DRILLS.items():
                for drill in drills:
                    page = run_drill(category, drill)
                    self.assertFalse(page.exception)
                    self.assertFalse(page.error)
                    ids = graph_ids(page)
                    timed = drill in charts.MOVEMENT_DRILLS
                    self.assertEqual([graph[0] for graph in ids],
                                     ['P'] * 7 if category == 'passing' else ['R', 'T'] * 2 if timed else ['R'] * 2)
                    graphs += ids
            for drill in OFFICIAL:
                page = run_page(f'official_page({drill!r})')
                self.assertFalse(page.exception)
                self.assertFalse(page.error)
                self.assertEqual(len(graph_ids(page)), 9)
                graphs += graph_ids(page)
        self.assertEqual(sorted(graphs), sorted([f'P{i}' for i in range(1, 29)] + [f'R{i}' for i in range(1, 7)]
                                                + [f'T{i}' for i in range(1, 5)] + [f'O{i}' for i in range(1, 28)]))
        self.assertEqual({path.parent for path in opened}, {steps.TRANSFORMED})
        self.assertNotIn('oline_tracking.parquet', {path.name for path in opened})


class Menu(unittest.TestCase):
    def test_menu_has_a_page_for_every_drill(self):
        page = AppTest.from_string("""
import streamlit as st
from analysis.app import app
menu = app.pages()
st.session_state['urls'] = {title: [page.url_path for page in group] for title, group in menu.items()}
""", default_timeout=120).run()
        self.assertFalse(page.exception)
        urls = page.session_state['urls']
        self.assertEqual(urls['Passing drills'], [drill.lower() for drill in DRILLS['passing']])
        self.assertEqual(urls['Running drills'], [drill.lower() for drill in DRILLS['rushing']])
        self.assertEqual(urls['Official times'], [drill.lower() for drill in OFFICIAL])

    def test_overview_lists_every_drill(self):
        page = run_page('overview()')
        self.assertFalse(page.exception)
        self.assertFalse(page.error)
        self.assertEqual([len(table.value) for table in page.dataframe], [7] * 4 + [2, 4, 4] + [9] * 3)


class Settings(unittest.TestCase):
    def test_settings_survive_changing_page(self):
        page = AppTest.from_string("""
import streamlit as st
from analysis.app import app
app.keep_settings()
if st.session_state.get('page') == 'general':
    app.general_stats()
else:
    app.drill_page('passing', st.session_state.get('page', 'PASS_RUSH_DROP'))
""", default_timeout=120).run()
        page.toggle(key='exclude_unusual').set_value(True)
        page.number_input(key='minimum').set_value(300)
        page.selectbox(key='passing_measure').set_value('duration').run()
        self.assertEqual(len(graph_ids(page)), 7)
        for name in ('general', 'SCREEN_DRILL'):
            page.session_state['page'] = name
            page.run()
            self.assertFalse(page.exception)
        self.assertTrue(page.toggle(key='exclude_unusual').value)
        self.assertEqual(page.number_input(key='minimum').value, 300)
        self.assertEqual(page.selectbox(key='passing_measure').value, 'duration')
        self.assertEqual(len(graph_ids(page)), 7)


class Problems(unittest.TestCase):
    def broken(self, name, change, run):
        with patch.object(steps, 'load', lambda file: change(real_load(file)) if file == name else real_load(file)):
            page = run()
        self.assertFalse(page.exception)
        return page, [error.value for error in page.error]

    def test_missing_stat_column(self):
        page, errors = self.broken('oline_plays.parquet', lambda df: df.drop(columns='sack_allowed'),
                                   lambda: run_drill('passing', 'SCREEN_DRILL'))
        self.assertEqual((len(graph_ids(page)), len(errors)), (6, 1))
        self.assertIn('`oline_plays.parquet` has no column `sack_allowed`', errors[0])

    def test_missing_description_keeps_every_running_slot(self):
        page, errors = self.broken('oline_plays.parquet', lambda df: df.drop(columns='play_description'),
                                   lambda: run_drill('rushing', DRILLS['rushing'][0]))
        self.assertEqual((len(graph_ids(page)), len(errors)), (0, 2))

    def test_unlabeled_stat(self):
        page, errors = self.broken('oline_play_stats.csv', lambda df: df.assign(
            category=df['category'].where(df['stat'] != 'sack_allowed')), lambda: run_page('overview()'))
        self.assertEqual([len(table.value) for table in page.dataframe], [6] * 4 + [2, 4, 4] + [8] * 3)
        self.assertEqual(len(errors), 1)
        self.assertIn('sack_allowed', errors[0])


if __name__ == '__main__':
    unittest.main()
