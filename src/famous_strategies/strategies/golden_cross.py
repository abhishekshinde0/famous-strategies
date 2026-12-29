"""Golden cross. Rules fixed on 30 December 2026, before any result was calculated."""

NAME = "Golden cross (50/200-day moving average)"
SHORT = "Golden cross"
KIND = "Trend following"
IDEA = "The strategy invests when the medium-term trend is above the long-term trend and moves to cash when it falls below, an event known as the death cross."
RULES = [
    "Calculate the 50-day and 200-day simple moving averages of the daily closing price.",
    "Hold a fully invested long position when the 50-day average is above the 200-day average; otherwise hold cash.",
    "Execute at the closing price of the trading day after the signal.",
    "Short selling, leverage and stop-loss orders are not used.",
]
FAMOUS_FROM = "1993-01-01"
SOURCE = "Brock, Lakonishok and LeBaron, Simple Technical Trading Rules and the Stochastic Properties of Stock Returns, Journal of Finance, 1992"
SOURCE_URL = "https://ideas.repec.org/a/bla/jfinan/v47y1992i5p1731-64.html"
DATE_NOTE = ("Moving averages were used by practitioners well before this date. The 1992 study is taken as the cut-off because it brought moving-average "
             "rules to wide academic and professional attention. It may not have tested the 50/200-day combination specifically.")
WARMUP = 200
CHANGES = []


def positions(prices, fast=50, slow=200):
    close = prices["close"]
    return (close.rolling(fast).mean() > close.rolling(slow).mean()).astype(float)
