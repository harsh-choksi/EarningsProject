# Post-earnings session experiment

The separately submitted CodeBench package includes the derived event table for offline reproduction. From GitHub, first rebuild data using the optional raw data instructions below, or copy the snapshot into this directory.
From this folder, run with Python 3.12 (tested with 3.12.16):

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python code/evaluate_snapshot.py --data data --output results
```

On Windows, replace the activation line with
(`source .venv/bin/activate` on Unix, `.venv\Scripts\Activate.ps1` in PowerShell).
The offline run requires no network connection or API keys once dependencies
are installed. Compare the generated metrics with `reference_results/`.

## Included data

- `data/events.csv`: one row per ticker/session with an eligible SEC filing.
  Identifiers are ticker and EDGAR accession. Timing fields record acceptance
  in UTC, the timing bucket and the assigned session. Four numeric predictors
  use prices/volume through the prior completed session. Excess return is the
  stock open-to-close return minus SPY's. The binary label is excess return > 0.
  EPS surprise is a retrospective vendor-reported dollar difference, missing
  for events without a matching report date and timing bucket.
- `data/event_audit.csv`: candidate filings, timing, and inclusion status.
- `reference_results/`: metrics, predictions and timing error breakdown from
  the submitted snapshot.

## Optional raw data rebuild

Raw vendor responses are supplied by the data providers through the access commands below.
The project does not require redistributing full vendor histories.

```bash
python code/collect.py --cache raw_cache --sec-agent 'Your Name your-email@example.edu' --tickers AAPL ADBE AMZN CRM GOOGL HD IBM INTC JPM META MSFT NFLX NKE NVDA TSLA WMT
python code/run.py --cache raw_cache --output rebuilt
python code/evaluate_snapshot.py --data rebuilt --output rebuilt_diagnostics
```

The collector fetches SEC company submissions and relevant archive JSON from
[data.sec.gov](https://www.sec.gov/search-filings/edgar-application-programming-interfaces),
stock and SPY daily prices from the [Nasdaq historical quote service](https://www.nasdaq.com/market-activity),
and IBM quarterly earnings from the [Alpha Vantage EARNINGS endpoint](https://www.alphavantage.co/documentation/).
The default demo key requests IBM only. A user-supplied `--alpha-key` requests
the supplied ticker list and may be subject to API limits. Use a contact
address you are authorized to provide to the SEC. Raw rebuild coverage can
change as providers revise records or limit access. The pinned event table is
the reference for the report. The 16-company snapshot reflects the coverage
available during collection, so results should not be generalized to the market.

The course extension uses a session-aligned, SPY-relative label and matched EPS
comparison. The original [EarningsProject](https://github.com/harsh-choksi/EarningsProject)
is prior work.
