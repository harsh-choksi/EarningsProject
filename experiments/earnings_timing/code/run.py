"""Build and evaluate the post-filing session dataset."""
import argparse
import json
from pathlib import Path

import exchange_calendars as xcals
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import balanced_accuracy_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

MARKET = ["return_5d", "volatility_20d", "relative_volume", "spy_return_5d"]
CALENDAR = xcals.get_calendar("XNYS", start="2019-11-01", end="2026-01-10")


def read_json(path):
    return json.loads(path.read_text())


def prices(path):
    rows = read_json(path)["data"]["tradesTable"]["rows"]
    frame = pd.DataFrame(rows)
    frame.index = pd.to_datetime(frame.pop("date"), format="%m/%d/%Y")
    frame = frame[["open", "close", "volume"]].replace(r"[$,]", "", regex=True)
    frame = frame.apply(pd.to_numeric, errors="coerce").sort_index()
    return frame.reindex(CALENDAR.sessions)


def market_features(frame):
    daily_return = frame.close.pct_change(fill_method=None)
    return pd.DataFrame({
        "return_5d": frame.close.pct_change(5, fill_method=None),
        "volatility_20d": daily_return.rolling(20).std(),
        "relative_volume": frame.volume / frame.volume.rolling(20).median(),
    }).shift()


def locate_session(accepted):
    day = accepted.tz_convert("America/New_York").tz_localize(None).normalize()
    if not CALENDAR.is_session(day):
        return None, "non_session_filing"
    if accepted < CALENDAR.session_open(day):
        return day, "premarket"
    if accepted >= CALENDAR.session_close(day):
        return CALENDAR.next_session(day), "after_close"
    return None, "intraday_filing"


def filings(path):
    company = read_json(path)
    ticker = path.stem.removeprefix("sec_")
    archives = sorted(path.parent.glob(f"archive_{ticker}_*.json"))
    blocks = [company["filings"]["recent"], *(read_json(p) for p in archives)]
    columns = ["form", "items", "acceptanceDateTime", "accessionNumber"]
    data = pd.concat([pd.DataFrame({key: block[key] for key in columns})
                      for block in blocks], ignore_index=True)
    data = data.drop_duplicates("accessionNumber")
    accepted = pd.to_datetime(data.acceptanceDateTime, format="ISO8601", utc=True, errors="coerce")
    local_year = accepted.dt.tz_convert("America/New_York").dt.year
    mask = data.form.eq("8-K") & data["items"].str.contains(r"\b2\.02\b", na=False)
    return data.assign(accepted=accepted).loc[mask & local_year.between(2020, 2025)]


def earnings(path):
    if not path.exists():
        return {}
    frame = pd.DataFrame(read_json(path)["quarterlyEarnings"])
    frame = frame[~frame.reportedDate.duplicated(keep=False)]
    return frame.set_index("reportedDate").to_dict("index")


def build(cache):
    spy = prices(cache / "price_SPY.json")
    spy_features = market_features(spy)
    audit = []
    events = []
    for path in sorted(cache.glob("sec_*.json")):
        ticker = path.stem.removeprefix("sec_")
        stock = prices(cache / f"price_{ticker}.json")
        features = market_features(stock)
        eps = earnings(cache / f"eps_{ticker}.json")
        for event in filings(path).itertuples():
            day, timing = locate_session(event.accepted)
            local_date = event.accepted.tz_convert("America/New_York").date().isoformat()
            row = {
                "ticker": ticker, "accession": event.accessionNumber,
                "accepted_utc": event.accepted.isoformat(), "timing": timing,
                "session": day, "status": "included",
            }
            audit.append(row)
            if day is None:
                row["status"] = timing
                continue
            stock_bar, spy_bar = stock.loc[day], spy.loc[day]
            values = features.loc[day].to_dict()
            values["spy_return_5d"] = spy_features.at[day, "return_5d"]
            if (pd.isna([stock_bar.open, stock_bar.close, spy_bar.open, spy_bar.close]).any()
                    or min(stock_bar.open, spy_bar.open) <= 0
                    or pd.isna(list(values.values())).any()
                    or values["relative_volume"] == float("inf")):
                row["status"] = "missing_bars_or_features"
                continue
            excess_return = stock_bar.close / stock_bar.open - spy_bar.close / spy_bar.open
            eps_row = eps.get(local_date, {})
            vendor_timing = {"premarket": "pre-market", "after_close": "post-market"}
            surprise = pd.to_numeric(eps_row.get("surprise"), errors="coerce")
            if eps_row.get("reportTime") != vendor_timing[timing]:
                surprise = float("nan")
            events.append({**row, **values, "excess_return": excess_return,
                           "outperformed": int(excess_return > 0), "eps_surprise": surprise})
    event_frame = pd.DataFrame(events)
    if event_frame.empty:
        raise ValueError("No eligible events with complete price history")
    duplicate = event_frame.duplicated(["ticker", "session"], keep=False)
    excluded = event_frame.loc[duplicate, "accession"]
    for row in audit:
        if row["accession"] in excluded.values:
            row["status"] = "duplicate_ticker_session"
    return event_frame.loc[~duplicate].sort_values(["session", "ticker"]), pd.DataFrame(audit)


def evaluate(events, cohort, include_eps):
    train = events[events.session < "2024-01-01"]
    test = events[events.session >= "2024-01-01"]
    if train.outperformed.nunique() < 2 or test.outperformed.nunique() < 2:
        return []
    model_specs = [
        ("majority", DummyClassifier(strategy="most_frequent"), MARKET),
        ("market_only", make_pipeline(StandardScaler(), LogisticRegression()), MARKET),
    ]
    if include_eps:
        model_specs.append(("market_plus_eps", make_pipeline(StandardScaler(), LogisticRegression()),
                            [*MARKET, "eps_surprise"]))
    rows = []
    for name, model, columns in model_specs:
        model.fit(train[columns], train.outperformed)
        predicted = model.predict(test[columns])
        probability = model.predict_proba(test[columns])[:, 1]
        rows.append({
            "cohort": cohort, "model": name, "train_n": len(train), "holdout_n": len(test),
            "holdout_positives": int(test.outperformed.sum()),
            "balanced_accuracy": balanced_accuracy_score(test.outperformed, predicted),
            "roc_auc": roc_auc_score(test.outperformed, probability),
        })
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    events, audit = build(args.cache)
    rows = evaluate(events, "all_eligible_events", False)
    matched = events.dropna(subset=["eps_surprise"])
    rows += evaluate(matched, "matched_eps_events", True)
    metrics = pd.DataFrame(rows)
    events.to_csv(args.output / "events.csv", index=False)
    audit.to_csv(args.output / "event_audit.csv", index=False)
    metrics.to_csv(args.output / "metrics.csv", index=False)
    print(audit.status.value_counts().to_string())
    print(f"Included companies: {events.ticker.nunique()}")
    print(f"EPS-matched events: {len(matched)}")
    print(metrics.to_string(index=False))


if __name__ == "__main__":
    main()
