import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from famous_strategies import strategies
from famous_strategies.engine import backtest, period, sharpe_gap
from famous_strategies.web import analyse, analyse_picks, describe, load, read_csv, trades

DRAFTS = Path(__file__).parent.parent / "drafts"
if DRAFTS.exists():
    strategies.__path__.append(str(DRAFTS))
ALL = load()
EVERY = {k: s for k, s in ALL.items() if hasattr(s, "positions")}  # the rest pick stocks from an index


def walk(n=3000, seed=1, drift=0.0003, start="1988-01-01"):
    r = np.random.default_rng(seed).normal(drift, 0.01, n)
    return pd.Series(100 * np.exp(np.cumsum(r)), index=pd.bdate_range(start, periods=n))


@pytest.mark.parametrize("name", EVERY)
def test_no_strategy_sees_the_future(name):
    s, p = EVERY[name], walk().to_frame("close")
    full = s.positions(p)
    for i in range(s.WARMUP, len(p), 97):
        assert s.positions(p.iloc[: i + 1]).iloc[-1] == full.iloc[i]


@pytest.mark.parametrize("name", EVERY)
def test_every_strategy_is_fully_described_and_runs(name):
    s = EVERY[name]
    json.dumps([describe(s), analyse(s, walk(), 5, 252)], allow_nan=False)
    assert s.RULES and s.SOURCE_URL.startswith("https://") and s.positions(walk().to_frame("close")).iloc[: s.WARMUP - 1].eq(0).all()


def test_signal_is_traded_one_day_later_and_pays_costs():
    d = pd.bdate_range("2024-01-01", periods=5)
    close = pd.Series([100.0, 110, 121, 133.1, 133.1], index=d)
    b = backtest(close, pd.Series([1.0, 1, 0, 0, 0], index=d), 100)
    # wanted after day 1's close, bought at day 2's close, so day 3 is the first gain; sold at day 4's close
    assert b["net"].round(6).tolist() == [0, 0, 0.09, 0.1, -0.01]


@pytest.mark.skipif("golden_cross" not in EVERY, reason="not here")
def test_golden_cross_against_a_plain_loop():
    p = walk(600)
    got = EVERY["golden_cross"].positions(p.to_frame("close"))
    v = p.to_numpy()
    assert got.tolist() == [float(i >= 199 and v[i - 49 : i + 1].mean() > v[i - 199 : i + 1].mean()) for i in range(len(v))]


@pytest.mark.skipif("rsi_reversal" not in EVERY, reason="not here")
def test_rsi_against_a_plain_loop():
    p = walk(700, drift=0).to_numpy()
    up = down = state = 0.0
    want = []
    for i, x in enumerate(p):
        if i:
            move = x - p[i - 1]
            k = 1 if i == 1 else 1 / 14
            up, down = up + k * (max(move, 0) - up), down + k * (max(-move, 0) - down)
            rsi = 100 * up / (up + down)
            if i >= 100:
                state = 1.0 if rsi < 30 else 0.0 if rsi > 70 else state
        want.append(state)
    got = EVERY["rsi_reversal"].positions(walk(700, drift=0).to_frame("close"))
    assert got.tolist() == want and 0 < sum(want) < 600


@pytest.mark.parametrize("name", EVERY)
def test_every_period_restarts_at_100_and_trades_add_up(name):
    s, p = EVERY[name], walk(5000, start="1970-01-01" if EVERY[name].FAMOUS_FROM < "1985" else "1985-01-01")
    r = analyse(s, p, 10, 252)
    for v in r["periods"].values():
        assert v["curve"]["strategy"][0] == v["curve"]["hold"][0] == 100 and len(v["dates"]) == len(v["falls"]["hold"])
        assert v["end"]["hold"] == pytest.approx(100 * p[v["to"]] / p[v["start"]])
    assert r["periods"]["after"]["start"] < s.FAMOUS_FROM <= r["periods"]["after"]["from"]
    # All trades multiplied together have to give the strategy's own growth (each is rounded)
    total = np.prod([1 + t["result"] for t in r["trades"]]) * 100
    assert total == pytest.approx(r["periods"]["all"]["end"]["strategy"], rel=0.002)


class Rotation:
    FAMOUS_FROM = "1993-03-01"


def rotation():
    days = pd.bdate_range("1999-01-01", periods=1000)
    g = np.random.default_rng(3)
    r = pd.DataFrame({"strategy": g.normal(0.0005, 0.02, 1000), "index": g.normal(0.0003, 0.01, 1000)}, index=days)
    at = lambda i: str(days[i].date())  # noqa: E731
    r.iloc[561:751, 0] = 0  # B stopped trading
    return r, [{"symbol": "A", "name": "A", "gain": 1, "in": at(0), "out": at(250)}, {"symbol": "A", "name": "A", "gain": 1, "in": at(250), "out": at(500)},
               {"symbol": "B", "name": "B", "gain": 1, "in": at(500), "out": at(560)}, {"symbol": "C", "name": "C", "gain": 1, "in": at(750), "out": None}]


def test_rotation_against_a_plain_loop():
    r, picks = rotation()
    got = analyse_picks(Rotation, r, picks, 10, 252)
    money = 100 * 0.999  # bought A
    for i in range(1, 1000):
        money *= 1 + r["strategy"].iloc[i]
        # A is kept at day 250 for free, swapped for B at 500, B leaves for cash at 560, C is bought at 750
        money *= {500: 0.999**2, 560: 0.999, 750: 0.999}.get(i, 1)
    v = got["periods"]["all"]
    assert v["end"]["strategy"] == pytest.approx(money, rel=1e-5)
    assert v["end"]["hold"] == pytest.approx(100 * (1 + r["index"].iloc[1:]).prod())
    assert [t["name"] for t in got["trades"]] == ["A", "B", "C"] and got["now"]["name"] == "C"
    assert np.prod([1 + t["result"] for t in got["trades"]]) * 100 == pytest.approx(money, rel=1e-4)
    assert v["invested"] == pytest.approx(1 - 190 / 999)


@pytest.mark.skipif("annual_winner" not in ALL, reason="not here")
@pytest.mark.parametrize("market", ["nifty50", "nifty500"])
def test_annual_winner_history(market):
    s = ALL["annual_winner"]
    folder = Path(s.__file__).with_name("annual_winner_data")
    r = pd.read_csv(folder / f"{market}.csv", parse_dates=["date"], index_col="date")
    picks = json.loads((folder / f"{market}.json").read_text(encoding="utf-8"))
    assert r.index.is_monotonic_increasing and r.index.is_unique and not r.isna().any().any() and r.abs().max().max() < 0.35
    first = r.groupby(r.index.year).apply(lambda g: str(g.index[0].date()))
    assert [p["in"] for p in picks] == list(first)  # one purchase a year, on its first trading day
    assert all(p["gain"] > 0 for p in picks) and picks[-1]["out"] is None
    json.dumps([describe(s), analyse_picks(s, r, picks, 15, 248)], allow_nan=False)


@pytest.mark.parametrize("name", EVERY)
def test_start_year_matches_a_separate_calculation(name):
    s, p = EVERY[name], walk(3000, start="1996-06-03")
    r = analyse(s, p, 10, 252)
    book = backtest(p, s.positions(p.to_frame("close")), 10)
    assert "2000" in r["years"] and "1996" not in r["years"]
    for y, v in r["years"].items():
        net, before = book["net"][book.index >= y], p[p.index < y]
        if y != min(r["years"]):
            assert v["start"] == str(before.index[-1].date())
            assert v["end"]["strategy"] == pytest.approx(100 * (1 + net).prod())
            assert v["end"]["hold"] == pytest.approx(100 * p.iloc[-1] / before.iloc[-1])
            assert v["strategy"]["sharpe"] == pytest.approx(net.mean() / net.std() * 252**0.5 if net.std() else 0)
        # the line the page cuts and rebases gives the same end value and very nearly the same worst fall
        i = r["line"]["dates"].index(v["start"])
        for side in ("strategy", "hold"):
            cut = pd.Series(r["line"][side][i:])
            assert 100 * cut.iloc[-1] / cut.iloc[0] == pytest.approx(v["end"][side], rel=1e-4)
            assert (cut / cut.cummax() - 1).min() == pytest.approx(v[side]["fall"], abs=0.006)
        assert (v["verdict"] == "SHORT") == (len(net) < 500)


def test_start_year_of_a_rotation_begins_with_its_purchase():
    r, picks = rotation()
    got = analyse_picks(Rotation, r, picks, 10, 252)
    day = r.index[r.index >= "2001-01-01"][0]
    assert got["years"]["2001"]["start"] == str(day.date())


def test_trade_dates_and_result():
    d = pd.bdate_range("2024-01-01", periods=6)
    close = pd.Series([100.0, 110, 121, 133.1, 133.1, 133.1], index=d)
    t = trades(backtest(close, pd.Series([1.0, 1, 0, 0, 0, 0], index=d), 100), 100)
    assert t == [{"in": "2024-01-02", "out": "2024-01-04", "days": 2, "result": round(1.09 * 1.1 * 0.99 - 1, 5)}]


def test_verdict_finds_a_real_edge_and_rarely_invents_one():
    days = pd.bdate_range("2000-01-01", periods=2500)
    def book(r):
        return pd.DataFrame({"net": r, "held": 1.0, "turnover": 0.0, "start": days}, index=days)
    wrong = 0
    for seed in range(100):
        g = np.random.default_rng(seed)
        market = pd.Series(g.normal(0.0004, 0.01, 2500), index=days)
        other = pd.Series(0.7 * market + g.normal(0.00012, 0.00714, 2500), index=days)  # same true Sharpe
        wrong += period(book(other), market, 252)["verdict"] != "UNCLEAR"
    assert wrong <= 18  # 10 expected
    assert period(book(market + 0.001), market, 252)["verdict"] == "BETTER"
    assert period(book(market - 0.001), market, 252)["verdict"] == "WORSE"


def test_gap_is_zero_against_itself():
    r = walk().pct_change().dropna()
    assert sharpe_gap(r, r, 252) == (0, 0, 0)


def test_before_and_after_split_on_the_date():
    s = next(iter(EVERY.values()))
    p = analyse(s, walk(), 5, 252)["periods"]
    assert p["before"]["to"] < s.FAMOUS_FROM <= p["after"]["from"]
    assert analyse(s, walk(start="2010-01-01"), 5, 252)["periods"]["before"] is None


@pytest.mark.parametrize("fmt", ["%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%d-%b-%Y", "%Y-%m-%d 00:00:00+05:30"])
def test_upload_dates(fmt):
    p = walk(400)
    text = pd.DataFrame({"Date": p.index.strftime(fmt), "Close": p.values})[::-1].to_csv(index=False)
    assert list(read_csv(text).index) == list(p.index)


@pytest.mark.parametrize("text,message", [("a,b\n1,2\n", "date column"), ("date,close\n2024-01-01 09:15,1\n2024-01-01 09:30,2\n", "daily"), ("date,close\n2024-01-01,-1\n", "zero")])
def test_unusable_files_are_explained(text, message):
    with pytest.raises(ValueError, match=message):
        read_csv(text)


def test_short_files_are_refused():
    with pytest.raises(ValueError, match="at least"):
        analyse(next(iter(EVERY.values())), walk(300), 5, 252)
