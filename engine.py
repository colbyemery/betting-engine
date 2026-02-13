import os
import requests

API_KEY = os.getenv("ODDS_API_KEY")

def fetch_games():
    url = "https://api.the-odds-api.com/v4/sports/basketball_nba/odds"
    
    params = {
        "apiKey": API_KEY,
        "regions": "us",
        "markets": "spreads,totals",
        "oddsFormat": "american"
    }

    response = requests.get(url, params=params)
    return response.json()


if __name__ == "__main__":
    data = fetch_games()
    print(f"Games found: {len(data)}")