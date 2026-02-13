import pandas as pd
from nba_api.stats.endpoints import leaguedashteamstats

OUTPUT_CSV = "team_stats.csv"

def fetch_team_stats(season="2024-25", season_type="Regular Season"):
    # Pulls advanced team stats directly from NBA stats endpoints
    # Returns ORtg, DRtg, NetRtg, Pace, etc.
    resp = leaguedashteamstats.LeagueDashTeamStats(
        season=season,
        season_type_all_star=season_type,
        per_mode_detailed="PerGame",
        measure_type_detailed_defense="Advanced",
    )
    df = resp.get_data_frames()[0]

    # Keep just the stuff we care about
    keep = [
        "TEAM_ID", "TEAM_NAME",
        "GP",
        "OFF_RATING", "DEF_RATING", "NET_RATING",
        "PACE",
        "AST_PCT", "REB_PCT", "TS_PCT",  # optional but useful
    ]
    df = df[keep].copy()

    # Make column names simpler
    df.columns = [c.lower() for c in df.columns]
    return df

def main():
    df = fetch_team_stats()
    df.to_csv(OUTPUT_CSV, index=False)
    print(f"Saved {len(df)} teams to {OUTPUT_CSV}")
    print(df.head(10).to_string(index=False))

if __name__ == "__main__":
    main()
