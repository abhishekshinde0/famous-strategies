"""Backtest, statistics and the verdict. The choices here were fixed before the first strategy was run."""

import numpy as np
import pandas as pd

BLOCK = 63        # days kept together when resampling, about a quarter, so trends and calm spells survive
RESAMPLES = 2000
CONFIDENCE = 0.90
MIN_DAYS = 500    # shorter periods get no verdict


def backtest(close: pd.Series, wanted: pd.Series, cost_bps: float) -> pd.DataFrame:
    """The position wanted after a close is traded at the NEXT close and earns from there on."""
    held = wanted.reindex(close.index).fillna(0.0).shift(2).fillna(0.0)
    turnover = held.diff().abs().fillna(held.abs())
    return pd.DataFrame({"held": held, "turnover": turnover,
                         "net": held * close.pct_change().fillna(0.0) - turnover * cost_bps / 10_000})


def sharpe(returns: pd.Series, days: int) -> float:
    sd = returns.std()
    return 0.0 if not sd > 1e-12 else float(returns.mean() / sd * np.sqrt(days))


def stats(returns: pd.Series, days: int) -> dict:
    growth = (1 + returns).cumprod()
    return {"return": float(growth.iloc[-1] ** (days / len(returns)) - 1), "sharpe": sharpe(returns, days),
            "fall": float((growth / growth.cummax().clip(lower=1) - 1).min())}


def sharpe_gap(a: pd.Series, b: pd.Series, days: int, seed: int = 1) -> tuple[float, float, float]:
    """Sharpe of a minus Sharpe of b, with a range from resampling the same blocks of days for both."""
    x, y, n = a.to_numpy(), b.to_numpy(), len(a)
    wrapped = np.vstack([np.r_[v, v[:BLOCK]] for v in (x, y, x * x, y * y)])
    sums = np.cumsum(np.c_[np.zeros(4), wrapped], axis=1)
    block = sums[:, BLOCK:BLOCK + n] - sums[:, :n]  # total of each measure over the block starting on each day
    count = max(1, round(n / BLOCK))
    pick = np.random.default_rng(seed).integers(0, n, (RESAMPLES, count))
    mx, my, xx, yy = (block[i][pick].sum(axis=1) / (count * BLOCK) for i in range(4))
    gap = (mx / np.sqrt(np.maximum(xx - mx**2, 1e-18)) - my / np.sqrt(np.maximum(yy - my**2, 1e-18))) * np.sqrt(days)
    low, high = np.quantile(gap, [(1 - CONFIDENCE) / 2, (1 + CONFIDENCE) / 2])
    return sharpe(a, days) - sharpe(b, days), float(low), float(high)


def period(book: pd.DataFrame, hold: pd.Series, days: int, least: int = MIN_DAYS) -> dict | None:
    """Strategy against holding over one stretch of days. Under MIN_DAYS the figures come without a verdict."""
    if len(book) < least:
        return None
    gap, low, high = sharpe_gap(book["net"], hold, days)
    return {"start": str(book["start"].iloc[0].date()), "from": str(book.index[0].date()), "to": str(book.index[-1].date()),
            "strategy": stats(book["net"], days), "hold": stats(hold, days), "gap": [gap, low, high],
            "verdict": "SHORT" if len(book) < MIN_DAYS else "BETTER" if low > 0 else "WORSE" if high < 0 else "UNCLEAR",
            "invested": float((book["held"] != 0).mean()), "trades": int((book["turnover"] > 1e-9).sum())}
