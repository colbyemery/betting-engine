# model.py
# Simple NBA model using team OffRtg/DefRtg + Pace from team_stats.csv
# Outputs model-based probabilities for:
# - moneyline (home win)
# - spread (home -line covers)
# - total (over/under hits)
#
# NOTE: This is a starting model. It will not be perfect. It’s meant to give you
# a real probability (your model) so the scanner can find +EV vs best odds.

import csv
import math
from pathlib import Path

# --- Tunables (reasonable starting defaults) ---
HOME_ADV_PTS = 1.5          # home-court advantage in points
SPREAD_STD = 12.0           # typical NBA spread error (pts)
TOTAL_STD = 16.0            # typical NBA total error (pts)
ML_LOGISTIC_SCALE = 12.0    # spread -> win prob scale (pts)

TEAM_STATS_CSV = Path("team_stats.csv")


def _norm_cdf(x: float, mu: float = 0.0, sigma: float = 1.0) -> float:
    """Normal CDF using erf; avoids external dependencies."""
    if sigma <= 0:
        raise ValueError("sigma must be > 0")
    z = (x - mu) / (sigma * math.sqrt(2))
    return 0.5 * (1.0 + math.erf(z))


def _logistic(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def load_team_stats(csv_path: Path = TEAM_STATS_CSV) -> dict:
    """
    Loads team_stats.csv created by your team_stats.py
    Returns: dict[name] = {off_rating, def_rating, pace}
    """
    if not csv_path.exists():
        raise FileNotFoundError(
            f"{csv_path} not found. Run: python team_stats.py (it creates team_stats.csv)"
        )

    teams = {}
    with csv_path.open("r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            name = row["team_name"].strip()
            teams[name] = {
                "off": float(row["off_rating"]),
                "def": float(row["def_rating"]),
                "pace": float(row["pace"]),
            }
    return teams


class NBAModel:
    def __init__(self, team_stats_csv: Path = TEAM_STATS_CSV):
        self.teams = load_team_stats(team_stats_csv)

    def _get(self, team_name: str) -> dict:
        if team_name not in self.teams:
            # If names don’t match exactly, print helpful message
            known = list(self.teams.keys())[:10]
            raise KeyError(
                f"Team '{team_name}' not found in team_stats.csv. "
                f"Example known teams: {known} ..."
            )
        return self.teams[team_name]

    def project_points(self, home_team: str, away_team: str) -> tuple[float, float]:
        """
        Uses a simple blend:
        expected offensive efficiency = avg(home_off, away_def) for home
        expected offensive efficiency = avg(away_off, home_def) for away
        then converts per-100 ratings to per-game using avg pace.
        """
        h = self._get(home_team)
        a = self._get(away_team)

        pace = (h["pace"] + a["pace"]) / 2.0

        home_eff = (h["off"] + a["def"]) / 2.0
        away_eff = (a["off"] + h["def"]) / 2.0

        home_pts = (pace / 100.0) * home_eff + HOME_ADV_PTS / 2.0
        away_pts = (pace / 100.0) * away_eff - HOME_ADV_PTS / 2.0

        return home_pts, away_pts

    def project_total_and_spread(self, home_team: str, away_team: str) -> tuple[float, float]:
        home_pts, away_pts = self.project_points(home_team, away_team)
        total = home_pts + away_pts
        spread_home = home_pts - away_pts  # home spread (positive means home favored)
        return total, spread_home

    # --- Probabilities ---
    def prob_moneyline_home(self, home_team: str, away_team: str) -> float:
        _, spread_home = self.project_total_and_spread(home_team, away_team)
        # logistic approximation from spread -> win prob
        return _logistic(spread_home / ML_LOGISTIC_SCALE)

    def prob_home_covers(self, home_team: str, away_team: str, home_line: float) -> float:
        """
        home_line is the sportsbook spread for HOME team.
        Example:
          Lakers -6.5 => home_line = -6.5
          Lakers +3.5 => home_line = +3.5
        Home covers if (home_margin > -home_line)
        """
        _, spread_home = self.project_total_and_spread(home_team, away_team)
        threshold = -home_line
        return 1.0 - _norm_cdf(threshold, mu=spread_home, sigma=SPREAD_STD)

    def prob_over(self, home_team: str, away_team: str, total_line: float) -> float:
        total, _ = self.project_total_and_spread(home_team, away_team)
        return 1.0 - _norm_cdf(total_line, mu=total, sigma=TOTAL_STD)

    def prob_under(self, home_team: str, away_team: str, total_line: float) -> float:
        return 1.0 - self.prob_over(home_team, away_team, total_line)


if __name__ == "__main__":
    # Quick sanity check
    m = NBAModel()
    home = "Los Angeles Lakers"
    away = "Dallas Mavericks"
    total, spread = m.project_total_and_spread(home, away)
    print("Projected total:", round(total, 2))
    print("Projected home spread:", round(spread, 2))
    print("Home win prob:", round(m.prob_moneyline_home(home, away) * 100, 2), "%")
    