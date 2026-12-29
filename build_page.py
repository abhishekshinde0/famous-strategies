"""Fetch fresh prices, run every approved strategy, write docs/data. Run every weekday by GitHub Actions.

  python build_page.py             the public page: approved strategies only
  python build_page.py --preview   a local copy in preview/ that also includes drafts/

Only results are published, not the prices.
"""

import argparse
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import yfinance as yf

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "src"))

from famous_strategies import strategies  # noqa: E402
from famous_strategies.web import analyse, analyse_picks, describe, load  # noqa: E402

# name, Yahoo symbol, cost per side in bps, trading days a year, what the price leaves out
MARKETS = {
    "sp500": ("S&P 500", "^GSPC", 3, 252, "Price index, excluding dividends"),
    "nasdaq": ("Nasdaq Composite", "^IXIC", 3, 252, "Price index, excluding dividends"),
    "nifty50": ("Nifty 50", "^NSEI", 10, 248, "Price index, excluding dividends"),
    "nifty500": ("Nifty 500", "^CRSLDX", 15, 248, "Price index, excluding dividends"),
    "gold": ("Gold", "GLD", 3, 252, "SPDR Gold Shares (GLD), in US dollars"),
}


def prices(symbol: str) -> pd.Series:
    close = yf.Ticker(symbol).history(period="max", auto_adjust=True)["Close"].dropna()
    close.index = close.index.tz_localize(None).normalize()
    today = pd.Timestamp(datetime.now(timezone.utc).date())
    close = close[close.index < today]  # today may still be trading
    if len(close) < 1000 or (today - close.index[-1]).days > 10:
        raise RuntimeError(f"{symbol}: {len(close)} prices, newest {close.index[-1] if len(close) else 'none'}")
    if close.index.has_duplicates or (close <= 0).any() or close.pct_change().abs().max() > 0.5:
        raise RuntimeError(f"{symbol}: prices look wrong, so the published page is left as it was")
    return close


def picked(s, market: str, index: pd.Series) -> tuple[pd.DataFrame, list[dict]]:
    """Stored history of a one-stock strategy, with the days since then added from fresh prices."""
    folder = Path(s.__file__).with_suffix("").with_name(s.__name__.rsplit(".", 1)[-1] + "_data")
    old = pd.read_csv(folder / f"{market}.csv", parse_dates=["date"], index_col="date")
    picks = json.loads((folder / f"{market}.json").read_text(encoding="utf-8"))
    last, now = old.index[-1], picks[-1]
    new = index.pct_change()[index.index > last]
    # The stock is replaced on the first trading day of the next year. Until the new choice is added, the results stop there.
    turn = new.index[new.index.year > pd.Timestamp(now["in"]).year]
    if len(turn):
        new = new[new.index <= turn[0]]
    if len(new):
        # Yahoo adjusts Close for splits but not dividends when auto_adjust is off
        stock = yf.Ticker(now["symbol"] + ".NS").history(start=str((last - pd.Timedelta(days=10)).date()), auto_adjust=False)["Close"].dropna()
        stock.index = stock.index.tz_localize(None).normalize()
        moves = stock.reindex(index.index[index.index >= last]).ffill().pct_change().iloc[1:].reindex(new.index)
        if last not in stock.index or moves.isna().any() or moves.abs().max() > 0.35 or (new.index[-1] - stock.index[-1]).days > 10:
            raise RuntimeError(f"{now['symbol']}: prices look wrong, so the published page is left as it was")
        old = pd.concat([old, pd.DataFrame({"strategy": moves, "index": new})])
    return old, picks


def tidy(x):
    return {k: tidy(v) for k, v in x.items()} if isinstance(x, dict) else [tidy(v) for v in x] if isinstance(x, list) else round(x, 4) if isinstance(x, float) else x


def dump(x) -> str:
    return json.dumps(x, allow_nan=False, separators=(",", ":"))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--preview", action="store_true")
    preview = p.parse_args().preview
    sources = {f"famous_strategies/{f.relative_to(HERE / 'src' / 'famous_strategies').as_posix()}": f for f in (HERE / "src" / "famous_strategies").rglob("*.py")}
    if preview:
        strategies.__path__.append(str(HERE / "drafts"))
        sources |= {f"famous_strategies/strategies/{f.name}": f for f in (HERE / "drafts").glob("*.py")}
    chosen = dict(sorted(load().items(), key=lambda x: x[1].SHORT))
    if not chosen:
        raise SystemExit("No approved strategy yet. Use --preview to see the drafts.")
    closes = {k: prices(v[1]) for k, v in MARKETS.items()}
    results = {k: {m: analyse(s, closes[m], v[2], v[3]) if hasattr(s, "positions") else analyse_picks(s, *picked(s, m, closes[m]), v[2], v[3])
                   for m, v in MARKETS.items() if m in getattr(s, "MARKETS", MARKETS)} for k, s in chosen.items()}
    brief = ("strategy", "hold", "verdict", "from", "gap")
    index = {
        "built": datetime.now(timezone.utc).isoformat(timespec="seconds"), "data_to": str(min(c.index[-1] for c in closes.values()).date()),
        "preview": preview, "markets": {k: {"name": v[0], "note": v[4], "cost": v[2]} for k, v in MARKETS.items()},
        "strategies": {k: describe(s) for k, s in chosen.items()},
        "summary": {k: {m: {"now": r["now"], **{w: x and {b: x[b] for b in brief} for w, x in r["periods"].items()},
                                                                         "years": {y: {b: tidy(x[b]) for b in brief} for y, x in r["years"].items()}} for m, r in markets.items()} for k, markets in results.items()},
        "sources": {k: f.read_text(encoding="utf-8") for k, f in sorted(sources.items())},
    }
    out = HERE / "docs"
    if preview:
        out = HERE / "preview"
        out.mkdir(exist_ok=True)
        for f in ("index.html", "app.css", "app.js", "lib.js"):
            shutil.copy2(HERE / "docs" / f, out / f)
    folder = out / "data"
    folder.mkdir(exist_ok=True)
    # The page loads the index first and one strategy's file when it is chosen, so it stays quick as the list grows.
    files = {"index.js": f"window.DATA={dump(index)};\n", **{f"{k}.js": f"(window.RESULTS??={{}})[{json.dumps(k)}]={dump(r)};\n" for k, r in results.items()}}
    for old in folder.glob("*.js"):
        if old.name not in files:
            old.unlink()
    for name, text in files.items():
        (folder / name).write_text(text, encoding="utf-8", newline="\n")
    for k, markets in results.items():
        for m, r in markets.items():
            for when, x in r["periods"].items():
                if x:
                    print(f"{k:<14}{m:<8}{when:<7}{x['from']} strategy {x['strategy']['return']:7.1%} hold {x['hold']['return']:7.1%}  Sharpe "
                          f"{x['strategy']['sharpe']:.2f} v {x['hold']['sharpe']:.2f} gap {x['gap'][1]:+.2f}..{x['gap'][2]:+.2f} {x['verdict']:<8} fall {x['strategy']['fall']:.0%} v {x['hold']['fall']:.0%}")


if __name__ == "__main__":
    main()
