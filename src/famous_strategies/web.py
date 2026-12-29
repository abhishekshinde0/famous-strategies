"""Results as plain data for the page. The daily build and the visitor's browser both call this."""

import importlib
import io
import pkgutil

import numpy as np
import pandas as pd

from . import strategies
from .engine import MIN_DAYS, backtest, period

MAX_POINTS = 500
ONE_YEAR = 230     # trading days needed before a start year is offered


def load(package=strategies) -> dict:
    return {m.name: importlib.import_module(f"{package.__name__}.{m.name}") for m in pkgutil.iter_modules(package.__path__)}


def describe(s) -> dict:
    return {"name": s.NAME, "short": s.SHORT, "kind": s.KIND, "idea": s.IDEA, "rules": s.RULES, "famous_from": s.FAMOUS_FROM,
            "source": s.SOURCE, "source_url": s.SOURCE_URL, "date_note": s.DATE_NOTE, "changes": s.CHANGES, "notes": getattr(s, "NOTES", []), "upload": hasattr(s, "positions")}


def trades(book: pd.DataFrame, cost_bps: float) -> list[dict]:
    """Each spell invested: bought and sold at these closes, result after both costs."""
    dates, held, net = book.index, book["held"].to_numpy(), book["net"].to_numpy()
    out, first = [], None
    for i in range(1, len(held) + 1):
        now = i < len(held) and held[i] != 0
        if now and first is None:
            first = i
        elif not now and first is not None:
            closed = i < len(held)
            result = np.prod(1 + net[first:i]) * (1 - cost_bps / 10_000 if closed else 1) - 1
            out.append({"in": str(dates[first - 1].date()), "out": str(dates[i - 1].date()) if closed else None,
                        "days": int((dates[i - 1] - dates[first - 1]).days), "result": round(float(result), 5)})
            first = None
    return out


def view(book: pd.DataFrame, hold: pd.Series, days: int) -> dict | None:
    """One period, with both lines starting again from 100 on its first day."""
    found = period(book, hold, days)
    if found is None:
        return None
    each = pd.DataFrame({"strategy": book["net"], "hold": hold})
    curves = (1 + each).cumprod()
    falls = curves / curves.cummax().clip(lower=1) - 1
    keep = np.unique(np.linspace(0, len(curves) - 1, min(MAX_POINTS, len(curves))).astype(int))
    decades = book.index[-1].year - book.index[0].year > 40
    key = each.index.year // 10 * 10 if decades else each.index.year
    bars = [{"name": f"{int(k)}s" if decades else str(int(k)),
             **{c: round(float((1 + g[c]).prod() ** (days / len(g) if decades else 1) - 1), 5) for c in each}} for k, g in each.groupby(key)]
    return {**found, "decades": decades, "bars": bars, "end": {c: float(curves[c].iloc[-1] * 100) for c in curves},
            "dates": [found["start"], *(str(d.date()) for d in curves.index[keep])],
            "curve": {c: [100, *(float(f"{v * 100:.5g}") for v in curves[c].iloc[keep])] for c in curves},
            "falls": {c: [0, *(round(float(v), 4) for v in falls[c].iloc[keep])] for c in falls}}


def by_decade(each: pd.DataFrame, days: int) -> list[dict]:
    return [{"name": f"{k}s", **{c: round(float((1 + g[c]).prod() ** (days / len(g)) - 1), 5) for c in each}} for k, g in each.groupby(each.index.year // 10 * 10)]


def by_start_year(book: pd.DataFrame, hold: pd.Series, days: int, skip: int) -> tuple[dict, dict]:
    """Figures for every possible first year, and one growth line the page cuts at the chosen year.
    skip: 1 when the portfolio is only bought at the close of the year's first trading day."""
    each = pd.DataFrame({"strategy": book["net"], "hold": hold})
    growth = (1 + each).cumprod()
    growth = pd.concat([pd.DataFrame(1.0, index=[book["start"].iloc[0]], columns=growth.columns), growth])
    # Month ends, month starts and each month's highs and lows keep the line and its falls faithful without daily values.
    month = growth.groupby([growth.index.year, growth.index.month])
    keep = {growth.index[0], growth.index[-1]}
    for _, g in month:
        keep |= {g.index[0], g.index[-1], *g.idxmax(), *g.idxmin()}
    line = growth.loc[sorted(keep)]
    years = {}
    for y in range(book["start"].iloc[0].year, book.index[-1].year + 1):
        first = int(book.index.searchsorted(pd.Timestamp(y, 1, 1)))
        if first == 0 and book["start"].iloc[0] > pd.Timestamp(y, 1, 10):
            continue  # the data starts part-way through this year
        first = first + skip if first else 0
        found = period(book.iloc[first:], hold.iloc[first:], days, ONE_YEAR)
        if found is None:
            break
        part = each.iloc[first:]
        found["end"] = {c: float((1 + part[c]).prod() * 100) for c in part}
        if part.index[-1].year - part.index[0].year > 40:
            found["bars"] = by_decade(part, days)
        years[str(y)] = found
    return years, {"dates": [str(d.date()) for d in line.index], **{c: [float(f"{v:.6g}") for v in line[c]] for c in line}}


def analyse(s, close: pd.Series, cost_bps: float, days: int) -> dict:
    wanted = s.positions(pd.DataFrame({"close": close}))
    # Both sides start on the first day the rule could have been traded, so neither gets a head start.
    start = s.WARMUP + 1
    if len(close) < start + MIN_DAYS:
        raise ValueError(f"This strategy requires at least {start + MIN_DAYS} daily prices. The file contains {len(close)}.")
    whole = backtest(close, wanted, cost_bps)
    whole["start"] = close.index.to_series().shift(1)
    book, hold = whole.iloc[start:], close.pct_change().iloc[start:]
    changed = wanted[wanted.diff().fillna(0) != 0]
    now = {"invested": bool(wanted.iloc[-1] != 0), "since": str(changed.index[-1].date()) if len(changed) else None}
    return report(s, book, hold, cost_bps, days, now, trades(whole.iloc[start - 1:], cost_bps))


def report(s, book: pd.DataFrame, hold: pd.Series, cost_bps: float, days: int, now: dict, done: list[dict], skip: int = 0) -> dict:
    years, line = by_start_year(book, hold, days, skip)
    late = book.index >= s.FAMOUS_FROM
    return {"cost_bps": float(cost_bps), "to": str(book.index[-1].date()),
            "periods": {"before": view(book[~late], hold[~late], days), "after": view(book[late], hold[late], days), "all": view(book, hold, days)},
            "now": now, "trades": done, "years": years, "line": line}


def analyse_picks(s, returns: pd.DataFrame, picks: list[dict], cost_bps: float, days: int) -> dict:
    """A strategy that holds one stock at a time. returns: daily returns of the stock held and of the index.
    picks: each stock with its purchase date and the date it was sold or last traded."""
    dates, net, held, turnover = returns.index, returns["strategy"].copy(), pd.Series(0.0, returns.index), pd.Series(0.0, returns.index)
    spells = []
    for p in picks:
        if spells and spells[-1]["symbol"] == p["symbol"] and spells[-1]["out"] == p["in"]:
            spells[-1]["out"] = p["out"]  # chosen again, so nothing is traded
        else:
            spells.append(dict(p))
    done, cost = [], cost_bps / 10_000
    for p in spells:
        first, last = dates.get_loc(pd.Timestamp(p["in"])), dates.get_loc(pd.Timestamp(p["out"])) if p["out"] else len(dates) - 1
        held.iloc[first + 1:last + 1] = 1.0
        turnover.iloc[first + 1] += 1  # charged on the first day held, like every other strategy
        if p["out"] and last + 1 < len(dates):
            turnover.iloc[last + 1] += 1
        gross = float((1 + returns["strategy"].iloc[first + 1:last + 1]).prod())
        done.append({"in": p["in"], "out": p["out"], "days": int((dates[last] - dates[first]).days), "name": p["name"], "gain": p["gain"],
                     "result": round(gross * (1 - cost) ** (2 if p["out"] else 1) - 1, 5)})
    book = pd.DataFrame({"held": held, "turnover": turnover, "net": (1 + net * held) * (1 - turnover * cost) - 1, "start": dates.to_series().shift(1)}).iloc[1:]
    now = {"invested": bool(held.iloc[-1]), "since": spells[-1]["in"], "name": spells[-1]["name"]}
    return report(s, book, returns["index"].iloc[1:], cost_bps, days, now, done, skip=1)


def read_csv(text: str) -> pd.Series:
    """Daily closes from a file with a date column and a close or price column."""
    raw = pd.read_csv(io.StringIO(text.lstrip("\ufeff")), dtype=str)
    raw.columns = [str(c).strip().lower().replace(" ", "_") for c in raw.columns]
    when = next((c for c in ("date", "datetime", "time", "timestamp") if c in raw), None)
    price = next((c for c in ("adj_close", "close", "price", "close_price") if c in raw), None)
    if when is None or price is None:
        raise ValueError(f"The file must contain a date column and a close column. Columns found: {', '.join(raw.columns)}")
    raw = raw.dropna(subset=[when])
    stamp, dates = raw[when].str.strip(), None
    iso = stamp.str.match(r"\d{4}-\d\d?-\d\d?").all()
    # Day-first or month-first is settled by which one puts the file in order.
    for option in ({},) if iso else ({"dayfirst": True}, {"dayfirst": False}):
        d = pd.to_datetime(stamp.str[:10] if iso else stamp, errors="coerce", format="mixed", **option)
        if d.notna().all() and (d.is_monotonic_increasing or d.is_monotonic_decreasing):
            dates = pd.DatetimeIndex(d).normalize()
            break
    if dates is None:
        raise ValueError("The dates could not be interpreted. Use the YYYY-MM-DD format with one row per trading day.")
    close = pd.Series(pd.to_numeric(raw[price].str.replace(",", "").str.strip(), errors="coerce").to_numpy(), index=dates).dropna().sort_index()
    if close.index.has_duplicates:
        raise ValueError("The file contains more than one row for the same date. Only daily prices are supported.")
    if (close <= 0).any():
        raise ValueError("The file contains zero or negative prices.")
    return close


def from_upload(text: str, strategy: str, cost_bps: float, days: int = 252) -> dict:
    return analyse(load()[strategy], read_csv(text), cost_bps, days)
