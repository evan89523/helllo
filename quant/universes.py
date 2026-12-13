"""Universes used by the backtests.

All lists are *current* constituents, so the backtests carry survivorship bias:
companies that were delisted or dropped out of the index are missing, which
tends to flatter long-only results. Treat absolute returns with caution.
"""

# Roughly the S&P 100 (large-cap US stocks).
US = [
    "AAPL", "MSFT", "AMZN", "GOOGL", "META", "NVDA", "BRK-B", "JPM", "JNJ", "V",
    "PG", "UNH", "HD", "MA", "XOM", "CVX", "LLY", "ABBV", "MRK", "PFE",
    "KO", "PEP", "COST", "WMT", "MCD", "DIS", "CSCO", "ORCL", "INTC", "AMD",
    "QCOM", "TXN", "IBM", "ADBE", "CRM", "NFLX", "AVGO", "ACN", "NKE", "SBUX",
    "BA", "CAT", "DE", "GE", "HON", "MMM", "UNP", "UPS", "LMT", "RTX",
    "GS", "MS", "BAC", "C", "WFC", "AXP", "BLK", "SCHW", "USB", "BK",
    "AMGN", "GILD", "BMY", "TMO", "ABT", "DHR", "MDT", "CVS", "CI", "ISRG",
    "T", "VZ", "CMCSA", "CHTR", "TMUS", "NEE", "DUK", "SO", "D", "EXC",
    "LOW", "TGT", "BKNG", "MO", "PM", "CL", "KHC", "MDLZ", "GM", "F",
    "COP", "SPG", "AMT", "PYPL", "INTU", "AMAT", "MU", "LIN", "MET", "AIG",
]
US_BENCH = "SPY"

# Roughly the 0050 (Taiwan Top 50) constituents. Yahoo uses the .TW suffix.
TW = [
    "2330", "2317", "2454", "2308", "2382", "2891", "2881", "2303", "2882", "2412",
    "3711", "2886", "2884", "1216", "2885", "2357", "3231", "2892", "2345", "6669",
    "2890", "5880", "2880", "3008", "2883", "2603", "2887", "1301", "2327", "4938",
    "3034", "1303", "3045", "2395", "2207", "2912", "5871", "2379", "6505", "1101",
    "4904", "3017", "2301", "3653", "2059", "1326", "2002", "2609", "2615", "3037",
]
TW = [f"{c}.TW" for c in TW]
TW_BENCH = "0050.TW"

# Large, long-lived crypto assets on Yahoo (USD pairs).
CRYPTO = [
    "BTC-USD", "ETH-USD", "BNB-USD", "XRP-USD", "ADA-USD", "SOL-USD", "DOGE-USD",
    "TRX-USD", "LTC-USD", "LINK-USD", "BCH-USD", "XLM-USD", "AVAX-USD", "DOT-USD",
    "ETC-USD", "XMR-USD", "ATOM-USD", "DASH-USD", "ZEC-USD", "EOS-USD",
]
CRYPTO_BENCH = "BTC-USD"
