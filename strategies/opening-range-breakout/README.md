# Opening Range Breakout (ORB)

**Source:** [Backtesting & Data Quality: Can Your Data Provider Be Trusted? — Concretum Group](https://concretumgroup.com/backtesting-data-quality-can-your-data-provider-be-trusted/)

---

## Overview

A simple intraday breakout strategy on TQQQ (3x Nasdaq-100 leveraged ETF). It uses the first 5-minute candle of the session to determine the direction of the trade, then enters at the open of minute 6.

The strategy is fully deterministic: no discretion, no optimization beyond the parameters listed below.

---

## Universe

| Field | Value |
|---|---|
| Instrument | TQQQ |
| Timeframe | 1-minute bars |
| Session | Regular US market hours |
| Backtest period | 2016–2026 |

---

## Entry

1. Observe the **first 5-minute candle** (open to close of minute 1–5).
2. Determine signal:
   - **Long** if 5-min close > session open
   - **Short** if 5-min close < session open
   - **Flat** if 5-min close == session open (no trade)
3. Enter at the **open of the 6th minute**.

---

## Exit

Whichever comes first:
- **Profit target hit**
- **Stop loss hit**
- **Market close** (end-of-day flat)

---

## Stop Loss

Two variants:

### 1. High/Low Stop
- Long stop: lowest low of the first 5 minutes
- Short stop: highest high of the first 5 minutes

### 2. ATR Stop
- Stop distance = N × ATR(14), where ATR is computed on daily bars

---

## Position Sizing

- **Risk per trade:** 1% of account equity
- **Max leverage:** 4×
- **Initial capital:** $25,000

Position size is derived from the risk amount divided by the distance to the stop loss.

---

## Parameters

| Parameter | Value |
|---|---|
| Opening range window | 5 minutes |
| ATR period (ATR stop variant) | 14 days |
| Risk per trade | 1% of equity |
| Max leverage | 4× |
| Initial capital | $25,000 |

---

## Implementation Notes

- Data source: **Alpaca** (1-minute bars)
- Entry is at the market open of minute 6, not a limit order
- No overnight positions; all trades close by end of session
