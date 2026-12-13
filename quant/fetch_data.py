"""Download daily OHLCV data from Yahoo Finance and save it as pickles.

Usage: python quant/fetch_data.py [out_dir]

Each market is saved as a dict of wide DataFrames (index=date, columns=ticker)
with keys open/high/low/close/volume, plus the benchmark close series.
"""
import os
import sys
import time

import pandas as pd
import yfinance as yf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import universes  # noqa: E402

START = "2008-01-01"
FIELDS = ["Open", "High", "Low", "Close", "Volume"]


def download(tickers, retries=4):
    for attempt in range(retries):
        try:
            df = yf.download(tickers, start=START, auto_adjust=True, progress=False,
                             group_by="column", threads=True)
            if df is not None and not df.empty:
                return df
        except Exception as exc:  # network hiccups / rate limits
            print(f"  attempt {attempt + 1} failed: {exc}")
        time.sleep(10 * (attempt + 1))
    raise RuntimeError(f"download failed for {tickers[:3]}...")


def fetch_market(name, tickers, bench, out_dir):
    print(f"[{name}] downloading {len(tickers)} tickers + {bench}")
    df = download(list(dict.fromkeys(tickers + [bench])))
    panel = {}
    for f in FIELDS:
        wide = df[f].copy()
        wide.index = pd.to_datetime(wide.index).tz_localize(None)
        panel[f.lower()] = wide
    bench_close = panel["close"][bench].copy() if bench in panel["close"] else None
    ok = [t for t in tickers if t in panel["close"] and panel["close"][t].notna().sum() > 250]
    missing = sorted(set(tickers) - set(ok))
    for k in list(panel):
        panel[k] = panel[k][ok]
    panel["bench"] = bench_close
    print(f"[{name}] kept {len(ok)} tickers, {len(panel['close'])} rows; missing: {missing}")
    pd.to_pickle(panel, os.path.join(out_dir, f"{name}.pkl"))


def main():
    out_dir = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "data")
    os.makedirs(out_dir, exist_ok=True)
    fetch_market("us", universes.US, universes.US_BENCH, out_dir)
    fetch_market("tw", universes.TW, universes.TW_BENCH, out_dir)
    fetch_market("crypto", universes.CRYPTO, universes.CRYPTO_BENCH, out_dir)


if __name__ == "__main__":
    main()
