"""Fetch and cache SEC filings, daily bars, and optional historical earnings."""
import argparse
import json
import time
from tempfile import NamedTemporaryFile
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

TICKERS = ("AAPL", "ADBE", "AMZN", "CRM", "GOOGL", "HD", "IBM", "INTC",
           "JPM", "META", "MSFT", "NFLX", "NKE", "NVDA", "TSLA", "WMT")

SEC = "https://data.sec.gov/submissions/"
NASDAQ = "https://api.nasdaq.com/api/quote/"
ALPHA = "https://www.alphavantage.co/query"


def fetch(path, url, agent):
    if not path.exists():
        with urlopen(Request(url, headers={"User-Agent": agent}), timeout=30) as response:
            data = json.load(response)
        with NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as tmp:
            json.dump(data, tmp)
        Path(tmp.name).replace(path)
        time.sleep(0.15)
    return json.loads(path.read_text())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--sec-agent", required=True, help="Name and contact email")
    parser.add_argument("--tickers", nargs="+", default=TICKERS)
    parser.add_argument("--alpha-key", default="demo")
    args = parser.parse_args()
    cache = args.cache
    cache.mkdir(parents=True, exist_ok=True)
    companies = fetch(
        cache / "company_tickers.json", "https://www.sec.gov/files/company_tickers.json",
        args.sec_agent,
    )
    ciks = {row["ticker"]: row["cik_str"] for row in companies.values()}
    for ticker in dict.fromkeys([*args.tickers, "SPY"]):
        params = urlencode({
            "assetclass": "etf" if ticker == "SPY" else "stocks",
            "fromdate": "2019-11-01", "todate": "2025-12-31", "limit": 5000,
        })
        try:
            bars = fetch(cache / f"price_{ticker}.json",
                         f"{NASDAQ}{ticker}/historical?{params}", "Mozilla/5.0")
            if not (bars.get("data") or {}).get("tradesTable", {}).get("rows"):
                raise ValueError("no daily prices returned")
            if ticker == "SPY":
                continue
            filename = f"CIK{ciks[ticker]:010d}.json"
            company = fetch(cache / f"sec_{ticker}.json", SEC + filename, args.sec_agent)
            for archive in company["filings"]["files"]:
                if archive["filingFrom"] <= "2025-12-31" and archive["filingTo"] >= "2020-01-01":
                    name = archive["name"]
                    fetch(cache / f"archive_{ticker}_{name}", SEC + name, args.sec_agent)
        except (OSError, KeyError, ValueError) as error:
            print(f"{ticker}: {error}")
    for ticker in (["IBM"] if args.alpha_key == "demo" else args.tickers):
        params = urlencode({"function": "EARNINGS", "symbol": ticker, "apikey": args.alpha_key})
        try:
            path = cache / f"eps_{ticker}.json"
            response = fetch(path, f"{ALPHA}?{params}", "Mozilla/5.0")
            if "quarterlyEarnings" not in response:
                path.unlink()
                print(f"{ticker}: quarterly EPS unavailable")
        except (OSError, ValueError) as error:
            print(f"{ticker}: EPS download failed ({type(error).__name__})")


if __name__ == "__main__":
    main()
