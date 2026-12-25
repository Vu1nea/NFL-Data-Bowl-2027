"""Chainable player lookups over data/players.csv.

    Players().by_draft_year(2023).by_display_name("Will Anderson").df
"""
from pathlib import Path

import pandas as pd

PLAYERS_CSV = Path(__file__).parent / "data" / "players.csv"


class Players:
    """A set of players. Each by_* method returns a new, narrower Players."""

    def __init__(self, df=None):
        self.df = pd.read_csv(PLAYERS_CSV) if df is None else df

    def _where(self, mask):
        return Players(self.df[mask])

    def by_id(self, *nfl_ids):
        return self._where(self.df["nfl_id"].isin(nfl_ids))

    def by_display_name(self, *names):
        """Exact full-name match, ignoring case."""
        wanted = [name.casefold() for name in names]
        return self._where(self.df["display_name"].str.casefold().isin(wanted))

    def by_draft_year(self, *years):
        return self._where(self.df["draft_year"].isin(years))

    def by_position(self, *positions):
        """NFL position code such as "DE" or "T", ignoring case."""
        wanted = [position.upper() for position in positions]
        return self._where(self.df["nfl_position"].isin(wanted))
