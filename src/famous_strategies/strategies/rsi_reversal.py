"""RSI 30/70. Rules fixed on 30 December 2026, before any result was calculated."""

import numpy as np
import pandas as pd

NAME = "RSI mean reversion (14-day, 30/70)"
SHORT = "RSI 30/70"
KIND = "Mean reversion"
IDEA = "The strategy buys after a sharp decline, when the market is considered oversold, and sells after a strong advance, when it is considered overbought."
RULES = [
    "Calculate the 14-day Relative Strength Index (RSI) of the daily closing price using Wilder's smoothing method.",
    "Enter a fully invested long position when the RSI falls below 30 (oversold).",
    "Exit to cash when the RSI rises above 70 (overbought).",
    "Execute at the closing price of the trading day after the signal.",
    "Short selling, leverage and stop-loss orders are not used.",
]
FAMOUS_FROM = "1979-01-01"
SOURCE = "J. Welles Wilder, New Concepts in Technical Trading Systems, 1978"
SOURCE_URL = "https://en.wikipedia.org/wiki/Relative_strength_index"
DATE_NOTE = ("Wilder introduced the RSI in 1978 with a 14-day period and threshold levels of 30 and 70. "
             "The strategy tested here is the most widely used interpretation of those levels.")
WARMUP = 100
CHANGES = []


def positions(prices, days=14, low=30, high=70):
    move = prices["close"].diff()
    # WARMUP days let the smoothing forget its starting point
    up = move.clip(lower=0).ewm(alpha=1 / days, adjust=False, min_periods=WARMUP).mean()
    down = (-move.clip(upper=0)).ewm(alpha=1 / days, adjust=False, min_periods=WARMUP).mean()
    rsi = 100 * up / (up + down)
    state = pd.Series(np.nan, index=move.index)
    state[rsi < low] = 1.0
    state[rsi > high] = 0.0
    return state.ffill().fillna(0.0)
