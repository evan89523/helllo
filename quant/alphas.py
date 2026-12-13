"""Operators and a selection of alphas from "101 Formulaic Alphas"
(Kakushadze, Lauprete & Tulchinsky, Wilmott 2016, arXiv:1601.00991).

Only alphas that need nothing but daily OHLCV are included (no industry
neutralisation, no market-cap data), because those are the ones a retail
trader can reproduce with free data.

Every operator works on wide DataFrames: index = date, columns = ticker.
"""
import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view


# ---------------------------------------------------------------- operators
def rank(x):
    """Cross-sectional percentile rank (0..1]."""
    return x.rank(axis=1, pct=True)


def delay(x, d):
    return x.shift(d)


def delta(x, d):
    return x - x.shift(d)


def ts_sum(x, d):
    return x.rolling(d).sum()


def sma(x, d):
    return x.rolling(d).mean()


def stddev(x, d):
    return x.rolling(d).std()


def correlation(x, y, d):
    out = x.rolling(d).corr(y)
    return out.replace([np.inf, -np.inf], np.nan)


def covariance(x, y, d):
    return x.rolling(d).cov(y)


def ts_min(x, d):
    return x.rolling(d).min()


def ts_max(x, d):
    return x.rolling(d).max()


def _window_apply(x, d, fn):
    arr = x.to_numpy(dtype=float)
    out = np.full_like(arr, np.nan)
    if len(arr) >= d:
        win = sliding_window_view(arr, d, axis=0)  # (T-d+1, N, d)
        out[d - 1:] = fn(win)
    return pd.DataFrame(out, index=x.index, columns=x.columns)


def ts_rank(x, d):
    """Rank of today's value within the last d values, scaled to (0, 1]."""
    def fn(win):
        last = win[..., -1:]
        valid = ~np.isnan(win).any(axis=-1)
        r = (win <= last).sum(axis=-1) / d
        return np.where(valid, r, np.nan)
    return _window_apply(x, d, fn)


def ts_argmax(x, d):
    def fn(win):
        valid = ~np.isnan(win).any(axis=-1)
        r = np.argmax(np.nan_to_num(win, nan=-np.inf), axis=-1) + 1.0
        return np.where(valid, r, np.nan)
    return _window_apply(x, d, fn)


def decay_linear(x, d):
    w = np.arange(1, d + 1, dtype=float)
    w /= w.sum()

    def fn(win):
        return np.einsum("tnd,d->tn", win, w)
    return _window_apply(x, d, fn)


def signedpower(x, a):
    return np.sign(x) * np.abs(x) ** a


def scale(x):
    return x.div(x.abs().sum(axis=1), axis=0)


# ------------------------------------------------------------------- alphas
# Formulas follow Appendix A of the paper; vwap is approximated by the typical
# price (high + low + close) / 3 because free daily data has no true VWAP.

def make_inputs(panel):
    o, h, l, c, v = (panel[k] for k in ("open", "high", "low", "close", "volume"))
    v = v.where(v > 0)
    returns = c.pct_change(fill_method=None)
    vwap = (h + l + c) / 3
    return dict(open=o, high=h, low=l, close=c, volume=v, returns=returns, vwap=vwap)


def alpha001(open, high, low, close, volume, returns, vwap):
    inner = close.where(returns >= 0, stddev(returns, 20))
    return rank(ts_argmax(signedpower(inner, 2.0), 5)) - 0.5


def alpha002(open, high, low, close, volume, returns, vwap):
    return -1 * correlation(rank(delta(np.log(volume), 2)), rank((close - open) / open), 6)


def alpha003(open, high, low, close, volume, returns, vwap):
    return -1 * correlation(rank(open), rank(volume), 10)


def alpha004(open, high, low, close, volume, returns, vwap):
    return -1 * ts_rank(rank(low), 9)


def alpha006(open, high, low, close, volume, returns, vwap):
    return -1 * correlation(open, volume, 10)


def alpha009(open, high, low, close, volume, returns, vwap):
    d1 = delta(close, 1)
    cond_up = ts_min(d1, 5) > 0
    cond_dn = ts_max(d1, 5) < 0
    return d1.where(cond_up | cond_dn, -d1)


def alpha012(open, high, low, close, volume, returns, vwap):
    return np.sign(delta(volume, 1)) * (-1 * delta(close, 1))


def alpha013(open, high, low, close, volume, returns, vwap):
    return -1 * rank(covariance(rank(close), rank(volume), 5))


def alpha018(open, high, low, close, volume, returns, vwap):
    return -1 * rank(stddev((close - open).abs(), 5) + (close - open) + correlation(close, open, 10))


def alpha033(open, high, low, close, volume, returns, vwap):
    return rank(-1 * (1 - open / close))


def alpha034(open, high, low, close, volume, returns, vwap):
    return rank((1 - rank(stddev(returns, 2) / stddev(returns, 5))) + (1 - rank(delta(close, 1))))


def alpha038(open, high, low, close, volume, returns, vwap):
    return (-1 * rank(ts_rank(close, 10))) * rank(close / open)


def alpha041(open, high, low, close, volume, returns, vwap):
    return np.sqrt(high * low) - vwap


def alpha042(open, high, low, close, volume, returns, vwap):
    return rank(vwap - close) / rank(vwap + close)


def alpha044(open, high, low, close, volume, returns, vwap):
    return -1 * correlation(high, rank(volume), 5)


def alpha053(open, high, low, close, volume, returns, vwap):
    inner = ((close - low) - (high - close)) / (close - low).replace(0, np.nan)
    return -1 * delta(inner, 9)


def alpha054(open, high, low, close, volume, returns, vwap):
    num = -1 * (low - close) * open ** 5
    den = ((low - high) * close ** 5).replace(0, np.nan)
    return num / den


def alpha101(open, high, low, close, volume, returns, vwap):
    return (close - open) / ((high - low) + 0.001)


# Classic factors as a reference point (not from the paper).
def mom_12_1(open, high, low, close, volume, returns, vwap):
    """12-month momentum skipping the latest month."""
    return close.shift(21) / close.shift(252) - 1


def reversal_5d(open, high, low, close, volume, returns, vwap):
    return -(close / close.shift(5) - 1)


def low_vol_60d(open, high, low, close, volume, returns, vwap):
    return -stddev(returns, 60)


WQ_ALPHAS = {
    "WQ#001": alpha001, "WQ#002": alpha002, "WQ#003": alpha003, "WQ#004": alpha004,
    "WQ#006": alpha006, "WQ#009": alpha009, "WQ#012": alpha012, "WQ#013": alpha013,
    "WQ#018": alpha018, "WQ#033": alpha033, "WQ#034": alpha034, "WQ#038": alpha038,
    "WQ#041": alpha041, "WQ#042": alpha042, "WQ#044": alpha044, "WQ#053": alpha053,
    "WQ#054": alpha054, "WQ#101": alpha101,
}
CLASSIC = {"Mom 12-1": mom_12_1, "Reversal 5d": reversal_5d, "Low vol 60d": low_vol_60d}

# Alphas that still make sense on a single asset (no cross-sectional rank inside).
SINGLE_ASSET = ["WQ#006", "WQ#009", "WQ#012", "WQ#041", "WQ#053", "WQ#054", "WQ#101"]
