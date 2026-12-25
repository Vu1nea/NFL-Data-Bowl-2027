"""The record of one transformation, shared by the data build and the app."""

COLUMNS = ['table', 'step', 'why', 'rows_before', 'rows_after', 'players_before', 'players_after',
           'rows_affected', 'flagged']


def size(df):
    return len(df), df['nfl_id'].nunique()


def record(table, step, why, before, after, affected=None, flagged=False):
    """One log row. before and after are (rows, players), as given by size().

    affected is the number of rows changed or pointed out, by default the number removed.
    Steps that remove rows are always flagged. Pass flagged=True for the other steps that
    could change a result: averaging, filling or reinterpreting data.
    """
    removed = before[0] - after[0]
    values = [table, step, why, before[0], after[0], before[1], after[1],
              removed if affected is None else int(affected), bool(flagged or removed)]
    return dict(zip(COLUMNS, values))
