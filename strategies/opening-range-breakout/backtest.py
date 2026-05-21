"""
Opening Range Breakout (ORB) — Backtest
Source: https://concretumgroup.com/backtesting-data-quality-can-your-data-provider-be-trusted/
Data:   data/spy_intra_data.csv  (1-minute bars, SPY)

Strategy rules
--------------
Signal window : first 5 minutes of the session (9:30 candle)
Entry         : open of the 9:36 candle
Long  if close(9:35) > open(9:30)  →  stop = low(9:30 candle)
Short if close(9:35) < open(9:30)  →  stop = high(9:30 candle)
Take profit   : entry ± 10 × |entry − stop|
End-of-day    : exit at close of 9:35-equivalent 15:29 candle (whichever hits first)

Position sizing
---------------
Risk 1 % of equity per trade.
Max leverage 4×.
Initial capital: $25 000.
"""

import os
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

# ── paths ────────────────────────────────────────────────────────────────────
BASE_DIR   = os.path.dirname(os.path.abspath(__file__))
DATA_PATH  = os.path.join(BASE_DIR, "../../data/spy_intra_data.csv")

# ── parameters ───────────────────────────────────────────────────────────────
INITIAL_CAPITAL = 25_000.0
RISK_PCT        = 0.01          # 1 % of equity at risk per trade
MAX_LEVERAGE    = 4.0
TP_MULTIPLE     = 10.0          # take-profit = entry ± multiple × |entry − stop|


# ─────────────────────────────────────────────────────────────────────────────
# helpers
# ─────────────────────────────────────────────────────────────────────────────

def load_data(path: str) -> pd.DataFrame:
    df = pd.read_csv(path, parse_dates=["caldt"])
    df = df.sort_values("caldt").reset_index(drop=True)
    # normalise to UTC then strip tz so comparisons are simple
    df["caldt"] = pd.to_datetime(df["caldt"], utc=True).dt.tz_convert("America/New_York")
    df["date"]  = df["caldt"].dt.date
    df["time"]  = df["caldt"].dt.time
    return df


def shares_for_risk(equity: float, entry: float, stop: float) -> int:
    """Return whole shares that risk exactly RISK_PCT of equity."""
    risk_per_share = abs(entry - stop)
    if risk_per_share == 0:
        return 0
    raw = (equity * RISK_PCT) / risk_per_share
    # cap by max leverage
    max_shares = int((equity * MAX_LEVERAGE) / entry)
    return max(0, min(int(raw), max_shares))


# ─────────────────────────────────────────────────────────────────────────────
# core backtest
# ─────────────────────────────────────────────────────────────────────────────

def run_backtest(df: pd.DataFrame) -> pd.DataFrame:
    import datetime

    equity   = INITIAL_CAPITAL
    trades   = []

    TIME_930  = datetime.time(9, 30)
    TIME_935  = datetime.time(9, 35)
    TIME_936  = datetime.time(9, 36)
    TIME_1529 = datetime.time(15, 29)

    for day, day_df in df.groupby("date"):
        day_df = day_df.sort_values("caldt").copy()

        # ── fetch key candles ─────────────────────────────────────────────
        c930 = day_df[day_df["time"] == TIME_930]
        c935 = day_df[day_df["time"] == TIME_935]
        c936 = day_df[day_df["time"] == TIME_936]

        if c930.empty or c935.empty or c936.empty:
            continue

        open_930  = c930.iloc[0]["open"]
        close_935 = c935.iloc[0]["close"]
        entry     = c936.iloc[0]["open"]

        # ── signal ────────────────────────────────────────────────────────
        if close_935 > open_930:
            direction = "long"
            stop      = c930.iloc[0]["low"]
        elif close_935 < open_930:
            direction = "short"
            stop      = c930.iloc[0]["high"]
        else:
            continue  # flat — no trade

        risk_dist = abs(entry - stop)
        if risk_dist == 0:
            continue

        tp = entry + TP_MULTIPLE * risk_dist if direction == "long" \
             else entry - TP_MULTIPLE * risk_dist

        shares = shares_for_risk(equity, entry, stop)
        if shares == 0:
            continue

        # ── simulate bar by bar from 9:36 to 15:29 ───────────────────────
        session = day_df[
            (day_df["time"] >= TIME_936) & (day_df["time"] <= TIME_1529)
        ].copy()

        exit_price  = None
        exit_time   = None
        exit_reason = None

        for _, bar in session.iterrows():
            bar_high = bar["high"]
            bar_low  = bar["low"]
            bar_time = bar["time"]
            bar_close = bar["close"]

            if direction == "long":
                # stop hit takes priority (conservative)
                if bar_low <= stop:
                    exit_price  = stop
                    exit_time   = bar_time
                    exit_reason = "stop"
                    break
                if bar_high >= tp:
                    exit_price  = tp
                    exit_time   = bar_time
                    exit_reason = "target"
                    break
            else:  # short
                if bar_high >= stop:
                    exit_price  = stop
                    exit_time   = bar_time
                    exit_reason = "stop"
                    break
                if bar_low <= tp:
                    exit_price  = tp
                    exit_time   = bar_time
                    exit_reason = "target"
                    break

        # end-of-day exit
        if exit_price is None:
            eod = day_df[day_df["time"] == TIME_1529]
            if eod.empty:
                # fall back to last available bar
                eod = day_df[day_df["time"] <= TIME_1529]
            if eod.empty:
                continue
            exit_price  = eod.iloc[-1]["close"]
            exit_time   = eod.iloc[-1]["time"]
            exit_reason = "eod"

        # ── pnl & equity ─────────────────────────────────────────────────
        raw_pnl = (exit_price - entry) * shares if direction == "long" \
                  else (entry - exit_price) * shares
        equity += raw_pnl

        trades.append({
            "date"       : day,
            "direction"  : direction,
            "entry"      : entry,
            "stop"       : stop,
            "tp"         : tp,
            "exit_price" : exit_price,
            "exit_time"  : exit_time,
            "exit_reason": exit_reason,
            "shares"     : shares,
            "pnl"        : raw_pnl,
            "equity"     : equity,
        })

    return pd.DataFrame(trades)


# ─────────────────────────────────────────────────────────────────────────────
# metrics
# ─────────────────────────────────────────────────────────────────────────────

def compute_metrics(trades: pd.DataFrame) -> dict:
    if trades.empty:
        return {}

    pnl     = trades["pnl"]
    equity  = trades["equity"]
    wins    = pnl[pnl > 0]
    losses  = pnl[pnl <= 0]

    # drawdown
    peak    = equity.cummax()
    dd      = (equity - peak) / peak
    max_dd  = dd.min()

    # daily returns for Sharpe
    trades["date"] = pd.to_datetime(trades["date"])
    daily_equity = trades.groupby("date")["equity"].last()
    daily_ret    = daily_equity.pct_change().dropna()
    sharpe       = (daily_ret.mean() / daily_ret.std() * np.sqrt(252)
                    if daily_ret.std() > 0 else np.nan)

    gross_profit = wins.sum()
    gross_loss   = abs(losses.sum())
    profit_factor = (gross_profit / gross_loss) if gross_loss > 0 else np.inf

    return {
        "total_trades"  : len(trades),
        "win_rate"      : len(wins) / len(trades),
        "avg_win"       : wins.mean()   if not wins.empty   else 0,
        "avg_loss"      : losses.mean() if not losses.empty else 0,
        "profit_factor" : profit_factor,
        "total_pnl"     : pnl.sum(),
        "final_equity"  : equity.iloc[-1],
        "return_pct"    : (equity.iloc[-1] - INITIAL_CAPITAL) / INITIAL_CAPITAL * 100,
        "max_drawdown"  : max_dd * 100,
        "sharpe_ratio"  : sharpe,
        "exits": {
            "stop"  : (trades["exit_reason"] == "stop").sum(),
            "target": (trades["exit_reason"] == "target").sum(),
            "eod"   : (trades["exit_reason"] == "eod").sum(),
        },
    }


def print_metrics(m: dict) -> None:
    print("\n" + "=" * 50)
    print("  Opening Range Breakout — Backtest Results")
    print("=" * 50)
    print(f"  Total trades    : {m['total_trades']}")
    print(f"  Win rate        : {m['win_rate']:.1%}")
    print(f"  Avg win  ($)    : {m['avg_win']:,.2f}")
    print(f"  Avg loss ($)    : {m['avg_loss']:,.2f}")
    print(f"  Profit factor   : {m['profit_factor']:.2f}")
    print(f"  Total P&L  ($)  : {m['total_pnl']:,.2f}")
    print(f"  Final equity($) : {m['final_equity']:,.2f}")
    print(f"  Total return    : {m['return_pct']:.1f} %")
    print(f"  Max drawdown    : {m['max_drawdown']:.1f} %")
    print(f"  Sharpe ratio    : {m['sharpe_ratio']:.2f}")
    print(f"\n  Exit breakdown:")
    print(f"    Stop     : {m['exits']['stop']}")
    print(f"    Target   : {m['exits']['target']}")
    print(f"    EOD      : {m['exits']['eod']}")
    print("=" * 50 + "\n")


# ─────────────────────────────────────────────────────────────────────────────
# plot
# ─────────────────────────────────────────────────────────────────────────────

def plot_results(trades: pd.DataFrame) -> None:
    fig, axes = plt.subplots(3, 1, figsize=(12, 10))
    fig.suptitle("Opening Range Breakout — SPY", fontsize=14, fontweight="bold")

    dates = pd.to_datetime(trades["date"])

    # equity curve
    ax = axes[0]
    ax.plot(dates, trades["equity"], color="steelblue", linewidth=1.2)
    ax.axhline(INITIAL_CAPITAL, color="gray", linestyle="--", linewidth=0.8)
    ax.set_title("Equity Curve")
    ax.set_ylabel("Equity ($)")
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda x, _: f"${x:,.0f}"))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.grid(alpha=0.3)

    # drawdown
    ax = axes[1]
    peak = trades["equity"].cummax()
    dd   = (trades["equity"] - peak) / peak * 100
    ax.fill_between(dates, dd, 0, color="tomato", alpha=0.5)
    ax.set_title("Drawdown")
    ax.set_ylabel("Drawdown (%)")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.grid(alpha=0.3)

    # rolling win rate (50-trade window)
    ax = axes[2]
    win_series = (trades["pnl"] > 0).astype(int)
    rolling_wr = win_series.rolling(50, min_periods=10).mean() * 100
    ax.plot(dates, rolling_wr, color="seagreen", linewidth=1.2)
    ax.axhline(50, color="gray", linestyle="--", linewidth=0.8)
    ax.set_title("Rolling Win Rate (50-trade window)")
    ax.set_ylabel("Win Rate (%)")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.grid(alpha=0.3)

    plt.tight_layout()
    out = os.path.join(BASE_DIR, "results.png")
    plt.savefig(out, dpi=150)
    print(f"  Chart saved → {out}")
    plt.show()


# ─────────────────────────────────────────────────────────────────────────────
# main
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("Loading data …")
    df = load_data(DATA_PATH)
    print(f"  {len(df):,} bars loaded  ({df['date'].min()} → {df['date'].max()})")

    print("Running backtest …")
    trades = run_backtest(df)
    print(f"  {len(trades)} trades simulated")

    metrics = compute_metrics(trades)
    print_metrics(metrics)

    plot_results(trades)
