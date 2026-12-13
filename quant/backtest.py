"""Backtest WorldQuant 101 alphas (OHLCV-only subset) on US, TW and crypto.

Usage:
    python quant/backtest.py [data_dir] [out_dir]
    python quant/backtest.py --synthetic        # smoke test without real data

Execution model (no look-ahead):
    * the signal is computed from data up to the close of day t;
    * the position is entered at the open of day t+1 and held until the open
      of day t+2 (open-to-open returns), i.e. WorldQuant BRAIN "delay 1"
      adapted to what a retail trader can actually do after the close;
    * costs are charged on every unit traded (sum of |weight change|).
"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import alphas as A  # noqa: E402

# Cost per unit of notional traded (one side), including slippage.
#   US: zero commission broker, ~5 bp half-spread + slippage.
#   TW: 0.1425% commission at a typical 2.8x discount (~0.04%) on both sides,
#       0.3% securities transaction tax on sells, ~0.05% slippage
#       -> buy 0.09%, sell 0.39%, average 0.24% per side.
#   Crypto: ~0.1% taker fee incl. slippage on a major exchange.
MARKETS = {
    "us": dict(name="美股 (S&P 100)", cost=0.0005, ann=252, start="2010-01-01",
               periods=[("2010-2015 發表前", "2010", "2015"),
                        ("2016-2026 發表後", "2016", "2026"),
                        ("2021-2026 近五年", "2021", "2026")],
               is_end="2015"),
    "tw": dict(name="台股 (0050 成分股)", cost=0.0024, ann=252, start="2010-01-01",
               periods=[("2010-2015 發表前", "2010", "2015"),
                        ("2016-2026 發表後", "2016", "2026"),
                        ("2021-2026 近五年", "2021", "2026")],
               is_end="2015"),
    "crypto": dict(name="加密貨幣 (20 大幣)", cost=0.0010, ann=365, start="2018-01-01",
                   periods=[("2018-2021", "2018", "2021"),
                            ("2022-2026", "2022", "2026"),
                            ("2018-2026 全期", "2018", "2026")],
                   is_end="2021"),
}
DECAY = 5          # decay_linear window used to slow signals down
TOP_Q = 0.2        # long-only: hold the top 20% by signal
MIN_NAMES = 8      # skip days with fewer tradable names


# ------------------------------------------------------------------ helpers
def ls_weights(sig):
    """Dollar-neutral long/short weights from a cross-sectional rank, gross = 1."""
    r = A.rank(sig)
    w = r.sub(r.mean(axis=1), axis=0)
    w = w.div(w.abs().sum(axis=1), axis=0)
    return w.where(sig.notna().sum(axis=1) >= MIN_NAMES, 0.0, axis=0).fillna(0.0)


def top_weights(sig, q=TOP_Q):
    """Long-only, equal weight in the top q of the cross-section."""
    r = A.rank(sig)
    sel = (r > 1 - q).astype(float)
    w = sel.div(sel.sum(axis=1), axis=0)
    return w.where(sig.notna().sum(axis=1) >= MIN_NAMES, 0.0, axis=0).fillna(0.0)


def weekly(w, every=5):
    """Rebalance only every `every` trading days; hold the weights in between."""
    keep = np.arange(len(w)) % every == 0
    return w.where(pd.Series(keep, index=w.index), np.nan, axis=0).ffill().fillna(0.0)


def run(weights, ret_oo, cost):
    """Return (net daily returns, gross daily returns, daily turnover)."""
    w = weights.reindex_like(ret_oo).fillna(0.0)
    held = w.shift(2)                       # signal at close t -> held open t+1..t+2
    gross = (held * ret_oo.fillna(0.0)).sum(axis=1)
    traded = (w.shift(2) - w.shift(3)).abs().sum(axis=1)
    net = gross - cost * traded
    return net, gross, traded / 2


def stats(r, ann, turnover=None):
    r = r.dropna()
    if len(r) < 20 or r.std() == 0:
        return dict(CAGR=np.nan, Vol=np.nan, Sharpe=np.nan, MDD=np.nan, Turnover=np.nan)
    eq = (1 + r).cumprod()
    cagr = eq.iloc[-1] ** (ann / len(r)) - 1
    vol = r.std() * np.sqrt(ann)
    sharpe = r.mean() / r.std() * np.sqrt(ann)
    mdd = (eq / eq.cummax() - 1).min()
    to = turnover.loc[r.index].mean() if turnover is not None else np.nan
    return dict(CAGR=cagr, Vol=vol, Sharpe=sharpe, MDD=mdd, Turnover=to)


def period_stats(r, cfg, turnover=None):
    out = {}
    for label, a, b in cfg["periods"]:
        s = stats(r.loc[a:b], cfg["ann"], turnover)
        out.update({f"{label}|{k}": v for k, v in s.items()})
    return out


# ------------------------------------------------------- cross-section runs
def market_backtest(panel, key):
    cfg = MARKETS[key]
    inp = A.make_inputs(panel)
    valid = inp["close"].notna() & inp["volume"].notna()
    ret_oo = panel["open"].pct_change(fill_method=None)
    if key == "tw":
        # Two limit moves in a row cap a real open-to-open move at ~34%; larger
        # jumps are Yahoo adjustment errors (e.g. the 2010 Pegatron spin-off).
        ret_oo = ret_oo.where(ret_oo.abs() <= 0.35)

    rows, curves = [], {}
    signals = {}
    for name, fn in {**A.WQ_ALPHAS, **A.CLASSIC}.items():
        raw = fn(**inp).replace([np.inf, -np.inf], np.nan).where(valid)
        signals[name] = raw

    def add(name, variant, w, family):
        net, gross, to = run(w, ret_oo, cfg["cost"])
        net, gross = net.loc[cfg["start"]:], gross.loc[cfg["start"]:]
        row = dict(Signal=name, Variant=variant, Family=family)
        row.update(period_stats(net, cfg, to))
        g = stats(gross.loc[cfg["periods"][1][1]:cfg["periods"][1][2]], cfg["ann"])
        row["GrossSharpe(後段)"] = g["Sharpe"]
        rows.append(row)
        curves[(name, variant)] = net
        return net

    for name, raw in signals.items():
        fam = "WQ" if name.startswith("WQ") else "Classic"
        slow = A.decay_linear(raw, DECAY) if fam == "WQ" else raw
        if fam == "WQ":
            add(name, "多空 原始", ls_weights(raw), fam)
        add(name, "多空 平滑", ls_weights(slow), fam)
        add(name, "只做多 前20%", top_weights(slow), fam)
        add(name, "只做多 週調倉", weekly(top_weights(slow)), fam)

    # Combine all WQ alphas: average of cross-sectional ranks (decayed).
    ranks = [A.rank(A.decay_linear(signals[n], DECAY)) for n in A.WQ_ALPHAS]
    combo_all = sum(r.fillna(0.5) for r in ranks) / len(ranks)
    combo_all = combo_all.where(valid)
    add("WQ 全部等權組合", "多空 平滑", ls_weights(combo_all), "Combo")
    add("WQ 全部等權組合", "只做多 前20%", top_weights(combo_all), "Combo")
    add("WQ 全部等權組合", "只做多 週調倉", weekly(top_weights(combo_all)), "Combo")
    add("WQ 全部等權組合", "多空 週調倉", weekly(ls_weights(combo_all)), "Combo")

    # Pick alphas by in-sample Sharpe only, then judge them out of sample.
    df = pd.DataFrame(rows)
    is_label = cfg["periods"][0][0]
    is_ok = df[(df.Family == "WQ") & (df.Variant == "多空 平滑")
               & (df[f"{is_label}|Sharpe"] > 0.5)].Signal.tolist()
    if is_ok:
        sel = [A.rank(A.decay_linear(signals[n], DECAY)).fillna(0.5) for n in is_ok]
        combo_is = (sum(sel) / len(sel)).where(valid)
        add("WQ 樣本內精選組合", "多空 平滑", ls_weights(combo_is), "Combo")
        add("WQ 樣本內精選組合", "只做多 前20%", top_weights(combo_is), "Combo")
        add("WQ 樣本內精選組合", "只做多 週調倉", weekly(top_weights(combo_is)), "Combo")

    # Benchmarks.
    ew = valid.astype(float).div(valid.sum(axis=1), axis=0)
    add("等權持有全部 (基準)", "只做多", ew, "Bench")
    if panel.get("bench") is not None:
        b = panel["bench"]
        bret = b.pct_change(fill_method=None).loc[cfg["start"]:]
        if key == "tw":
            bret = bret.where(bret.abs() <= 0.35)  # Yahoo has a bogus -75% day in 0050
        row = dict(Signal=f"買進持有 {b.name}", Variant="只做多", Family="Bench")
        row.update(period_stats(bret, cfg))
        row["GrossSharpe(後段)"] = np.nan
        rows.append(row)
        curves[(f"買進持有 {b.name}", "只做多")] = bret

    return pd.DataFrame(rows), curves, is_ok


# ---------------------------------------------------------- single asset run
def single_asset_backtest(panel, ticker, cost=0.001, ann=365):
    sub = {k: panel[k][[ticker]] for k in ("open", "high", "low", "close", "volume")}
    inp = A.make_inputs(sub)
    c = inp["close"]
    ret_oo = sub["open"].pct_change(fill_method=None)
    periods = [("2015-2020", "2015", "2020"), ("2021-2026", "2021", "2026"),
               ("全期", "2015", "2026")]
    cfg = dict(ann=ann, periods=periods)
    rows, curves = [], {}

    def add(name, variant, pos):
        net, _, to = run(pos, ret_oo, cost)
        net = net.loc["2015":]
        row = dict(Signal=name, Variant=variant)
        row.update(period_stats(net, cfg, to))
        rows.append(row)
        curves[(name, variant)] = net

    for name in A.SINGLE_ASSET:
        raw = A.WQ_ALPHAS[name](**inp).replace([np.inf, -np.inf], np.nan)
        sig = A.ts_rank(A.decay_linear(raw, DECAY), 20)   # vs its own last 20 days
        add(name, "多/空倉", (sig > 0.5).astype(float).where(sig.notna(), 0.0))
        add(name, "多/空(做空)", ((sig > 0.5) * 2.0 - 1).where(sig.notna(), 0.0))
    add("SMA200 趨勢", "多/空倉", (c > A.sma(c, 200)).astype(float))
    add("SMA50 趨勢", "多/空倉", (c > A.sma(c, 50)).astype(float))
    add("30日時序動能", "多/空倉", (c > c.shift(30)).astype(float))
    add("買進持有", "只做多", pd.DataFrame(1.0, index=c.index, columns=c.columns))
    return pd.DataFrame(rows), curves


# ----------------------------------------------------------------- reporting
def fmt_table(df, cols, pct_cols):
    head = "| " + " | ".join(cols) + " |"
    sep = "|" + "|".join("---" for _ in cols) + "|"
    lines = [head, sep]
    for _, r in df.iterrows():
        cells = []
        for c in cols:
            v = r[c]
            if isinstance(v, float):
                if np.isnan(v):
                    cells.append("–")
                elif any(c.endswith(p) for p in pct_cols):
                    cells.append(f"{v * 100:.1f}%")
                else:
                    cells.append(f"{v:.2f}")
            else:
                cells.append(str(v))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def market_table(df, cfg):
    p0, p1, p2 = (p[0] for p in cfg["periods"])
    view = df.rename(columns={
        f"{p0}|Sharpe": f"Sharpe {p0}", f"{p1}|Sharpe": f"Sharpe {p1}",
        f"{p2}|Sharpe": f"Sharpe {p2}", f"{p1}|CAGR": f"年化 {p1}",
        f"{p1}|MDD": f"最大回撤 {p1}", f"{p1}|Turnover": "日換手",
    })
    cols = ["Signal", "Variant", f"Sharpe {p0}", f"Sharpe {p1}", f"Sharpe {p2}",
            f"年化 {p1}", f"最大回撤 {p1}", "日換手", "GrossSharpe(後段)"]
    view = view.sort_values(f"Sharpe {p1}", ascending=False)
    return fmt_table(view, cols, pct_cols=[f"年化 {p1}", f"最大回撤 {p1}", "日換手"])


def plot_curves(curves, keys, title, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.family"] = ["Noto Sans CJK TC", "Noto Sans CJK JP", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    fig, ax = plt.subplots(figsize=(10, 5.5), dpi=130)
    for k in keys:
        if k in curves:
            eq = (1 + curves[k].fillna(0)).cumprod()
            ax.plot(eq.index, eq.values, label=f"{k[0]} · {k[1]}", lw=1.4)
    ax.set_yscale("log")
    ax.set_title(title)
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8, loc="upper left")
    ax.set_ylabel("淨值 (含成本, 對數)")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    here = os.path.dirname(os.path.abspath(__file__))
    data_dir = args[0] if args else os.path.join(here, "data")
    out_dir = args[1] if len(args) > 1 else os.path.join(here, "results")
    os.makedirs(out_dir, exist_ok=True)

    if "--synthetic" in sys.argv:
        panels = {k: synthetic_panel(seed=i) for i, k in enumerate(MARKETS)}
    else:
        panels = {k: pd.read_pickle(os.path.join(data_dir, f"{k}.pkl")) for k in MARKETS}

    md = ["# WorldQuant 101 Alphas 散戶複製回測", ""]
    md.append(open(os.path.join(here, "REPORT_INTRO.md"), encoding="utf-8").read())
    all_rows = []
    for key, cfg in MARKETS.items():
        panel = panels[key]
        print(f"[{key}] {panel['close'].shape[1]} tickers, "
              f"{panel['close'].index[0].date()} .. {panel['close'].index[-1].date()}")
        df, curves, is_ok = market_backtest(panel, key)
        df.insert(0, "Market", key)
        all_rows.append(df)
        p1 = cfg["periods"][1][0]
        md += [f"## {cfg['name']}", "",
               f"資料：{panel['close'].shape[1]} 檔，{panel['close'].index[0].date()} ~ "
               f"{panel['close'].index[-1].date()}；成本每邊 {cfg['cost'] * 100:.2f}%。"
               f"樣本內 Sharpe > 0.5 而入選精選組合的 alpha：{', '.join(is_ok) or '無'}。", "",
               market_table(df, cfg), "", f"![{key}]({key}_equity.png)", ""]
        best = (df[df.Family.isin(["WQ", "Classic"])]
                .sort_values(f"{p1}|Sharpe", ascending=False).head(2))
        keys = [(r.Signal, r.Variant) for r in best.itertuples()]
        keys += [("WQ 全部等權組合", "多空 平滑"), ("WQ 全部等權組合", "只做多 前20%"),
                 ("WQ 全部等權組合", "只做多 週調倉"), ("WQ 樣本內精選組合", "只做多 週調倉"), ("等權持有全部 (基準)", "只做多")]
        keys += [k for k in curves if k[0].startswith("買進持有")]
        plot_curves(curves, keys, f"{cfg['name']} — 淨值曲線 (含交易成本)",
                    os.path.join(out_dir, f"{key}_equity.png"))

    for ticker in ("BTC-USD", "ETH-USD"):
        if ticker not in panels["crypto"]["close"]:
            continue
        df, curves = single_asset_backtest(panels["crypto"], ticker)
        df.insert(0, "Market", ticker)
        all_rows.append(df)
        view = df.rename(columns={"2015-2020|Sharpe": "Sharpe 2015-2020",
                                  "2021-2026|Sharpe": "Sharpe 2021-2026",
                                  "全期|Sharpe": "Sharpe 全期", "全期|CAGR": "年化 全期",
                                  "全期|MDD": "最大回撤 全期", "全期|Turnover": "日換手"})
        view = view.sort_values("Sharpe 2021-2026", ascending=False)
        cols = ["Signal", "Variant", "Sharpe 2015-2020", "Sharpe 2021-2026", "Sharpe 全期",
                "年化 全期", "最大回撤 全期", "日換手"]
        tag = ticker.split("-")[0].lower()
        md += [f"## 單一資產：{ticker}（時序版本）", "",
               "單一資產沒有橫截面可排名，改成把 alpha 和自己過去 20 天比較"
               "（ts_rank > 0.5 就持有）。成本每邊 0.10%。", "",
               fmt_table(view, cols, ["年化 全期", "最大回撤 全期", "日換手"]), "",
               f"![{tag}]({tag}_equity.png)", ""]
        best = df[df.Signal.str.startswith("WQ")].sort_values(
            "2021-2026|Sharpe", ascending=False).head(2)
        keys = [(r.Signal, r.Variant) for r in best.itertuples()]
        keys += [("SMA200 趨勢", "多/空倉"), ("SMA50 趨勢", "多/空倉"), ("買進持有", "只做多")]
        plot_curves(curves, keys, f"{ticker} — 淨值曲線 (含交易成本)",
                    os.path.join(out_dir, f"{tag}_equity.png"))

    pd.concat(all_rows, ignore_index=True).to_csv(
        os.path.join(out_dir, "all_stats.csv"), index=False, encoding="utf-8-sig")
    with open(os.path.join(out_dir, "REPORT.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md))
    print(f"wrote {out_dir}/REPORT.md")


def synthetic_panel(n=40, days=3000, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2009-01-01", periods=days)
    cols = [f"S{i:02d}" for i in range(n)]
    ret = rng.normal(0.0003, 0.02, (days, n))
    close = pd.DataFrame(100 * np.exp(np.cumsum(ret, axis=0)), idx, cols)
    open_ = close.shift(1) * np.exp(rng.normal(0, 0.005, (days, n)))
    open_.iloc[0] = close.iloc[0]
    high = np.maximum(open_, close) * (1 + np.abs(rng.normal(0, 0.01, (days, n))))
    low = np.minimum(open_, close) * (1 - np.abs(rng.normal(0, 0.01, (days, n))))
    vol = pd.DataFrame(rng.lognormal(13, 0.5, (days, n)), idx, cols)
    bench = close.mean(axis=1).rename("BENCH")
    return dict(open=open_, high=high, low=low, close=close, volume=vol, bench=bench)


if __name__ == "__main__":
    main()
