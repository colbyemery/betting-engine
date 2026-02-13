import os
import math
import requests
import pandas as pd
from model import NBAModel

API_KEY = os.getenv("ODDS_API_KEY")
SPORT = "basketball_nba"
REGIONS = "us"
MARKETS = "h2h,spreads,totals"  # we’ll add h2h (moneyline) next

def american_to_prob(odds: int) -> float:
    if odds > 0:
        return 100 / (odds + 100)
    return abs(odds) / (abs(odds) + 100)

def prob_to_american(p: float) -> int:
    # fair odds from probability
    p = min(max(p, 1e-9), 1 - 1e-9)
    if p >= 0.5:
        return int(round(-100 * p / (1 - p)))
    return int(round(100 * (1 - p) / p))

def ev_per_dollar(p_true: float, odds: int) -> float:
    # EV for $1 stake
    if odds > 0:
        profit = odds / 100
    else:
        profit = 100 / abs(odds)
    return p_true * profit - (1 - p_true)

def fetch_odds():
    if not API_KEY:
        raise RuntimeError("ODDS_API_KEY not set. In your terminal: export ODDS_API_KEY='YOUR_KEY'")
    url = f"https://api.the-odds-api.com/v4/sports/{SPORT}/odds"
    params = {
        "apiKey": API_KEY,
        "regions": REGIONS,
        "markets": MARKETS,
        "oddsFormat": "american",
    }
    r = requests.get(url, params=params, timeout=30)
    r.raise_for_status()
    return r.json()

def main():
    model = NBAModel()
    data = fetch_odds()

    rows = []
    for game in data:
        game_label = f"{game['away_team']} @ {game['home_team']}"
        for book in game.get("bookmakers", []):
            book_name = book.get("title", "Unknown")
            for m in book.get("markets", []):
                key = m.get("key")
                if key not in ("h2h", "spreads", "totals"):
                    continue
                for o in m.get("outcomes", []):
                    price = o.get("price")
        team = o.get("name")
        point = o.get("point", None)

        if price is None:       
            continue

        # Convert American odds to implied probability
        if price > 0:
            implied_prob = 100 / (price + 100)
        else:
            implied_prob = abs(price) / (abs(price) + 100)

        # Get model probability
        if key == "h2h":
            model_prob = model.win_probability(
                game["home_team"],
                game["away_team"]
            )

            if team != game["home_team"]:
                model_prob = 1 - model_prob

        elif key == "spreads":
            model_prob = model.spread_probability(
                game["home_team"],
                game["away_team"],
                point
            )

        elif key == "totals":
            model_prob = model.total_probability(
                game["home_team"],
                game["away_team"],
                point,
                team
            )

        else:
            continue

        ev = model_prob - implied_prob

        if ev <= 0:
            continue

            rows.append({
                        "game": game_label,
                        "market": key,
                        "book": book_name,
                        "side": o.get("name"),
                        "line": o.get("point"),      # None for h2h
                        "odds": int(o.get("price")),
                        "imp_p": american_to_prob(int(o.get("price"))),
                    })

    df = pd.DataFrame(rows)
    if df.empty:
        print("No odds returned.")
        return

    out = []
    for (game, market, line, book), g in df.groupby(["game", "market", "line", "book"], dropna=False):
        if len(g) != 2:
            continue
        p1, p2 = float(g["imp_p"].iloc[0]), float(g["imp_p"].iloc[1])
        total = p1 + p2
        if total <= 0:
            continue
        gg = g.copy()
        gg["no_vig_p"] = gg["imp_p"] / total
        out.append(gg)

    dv = pd.concat(out, ignore_index=True) if out else df.assign(no_vig_p=df["imp_p"])

    cons = (dv.groupby(["game", "market", "side", "line"], dropna=False)
              .agg(true_p=("no_vig_p", "median"),
                   books=("book", "nunique"),
                   best_odds=("odds", "max"))
              .reset_index())

    cons["fair_odds"] = cons["true_p"].apply(prob_to_american)
    cons["ev_$1"] = cons.apply(lambda r: ev_per_dollar(float(r["true_p"]), int(r["best_odds"])), axis=1)
    cons["true_%"] = (cons["true_p"] * 100).round(2)

    MIN_BOOKS = 4
    MIN_EV = 0.01

    filt = (cons["books"] >= MIN_BOOKS) & (cons["ev_$1"] >= MIN_EV)
    picks = cons.loc[filt].copy()

    picks["best_imp_%"] = picks["best_odds"].apply(lambda o: round(american_to_prob(int(o)) * 100, 2))
    picks["edge_%"] = (picks["true_%"] - picks["best_imp_%"]).round(2)
    picks["why"] = picks.apply(
        lambda r: f"Consensus {r['true_%']:.2f}% vs best price {r['best_imp_%']:.2f}% (edge {r['edge_%']:+.2f}%)",
        axis=1
    )

    picks = picks.sort_values(["ev_$1", "books"], ascending=[False, False])

    if picks.empty:
        print("\nNo +EV bets found with your filters.")
        print(f"Try lowering MIN_BOOKS or MIN_EV. Current: MIN_BOOKS={MIN_BOOKS}, MIN_EV={MIN_EV}\n")
        return

    show = picks.head(30)[["game","market","side","line","best_odds","fair_odds","true_%","best_imp_%","edge_%","ev_$1","books","why"]]
    print("\n+EV BETS (consensus no-vig + best price)\n")
    print(show.to_string(index=False))

    print("\nTIP: If you see almost nothing, set MIN_EV=0.0 and MIN_BOOKS=2 to explore.\n")


if __name__ == "__main__":
    main()

    