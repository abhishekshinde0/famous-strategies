"""Last year's best performer. Rules fixed on 30 December 2026, before any result was calculated.

The stocks were chosen from the index members of each date, including companies that were later removed or delisted.
Each year's choice and the daily returns are in annual_winner_data. The daily build adds new days for the stock held now.
"""

NAME = "Prior-year top performer (annual rotation)"
SHORT = "Prior-year top performer"
KIND = "Momentum"
IDEA = "The strategy holds a single stock: the index constituent with the highest price return in the previous calendar year. It is replaced once a year."
RULES = [
    "After the last trading day of each calendar year, identify the constituents of the index on that date.",
    "Rank the constituents by price return over that calendar year, adjusted for stock splits and bonus issues.",
    "Invest the full portfolio in the highest-ranked stock at the closing price of the first trading day of January.",
    "On the first trading day of the following January, sell the stock and invest the full proceeds in the new highest-ranked stock. If the same stock ranks first again, continue to hold it.",
    "If the stock stops trading during the year, hold cash from its last traded price until the next selection.",
    "Short selling, leverage and stop-loss orders are not used.",
]
FAMOUS_FROM = "1993-03-01"
SOURCE = "Jegadeesh and Titman, Returns to Buying Winners and Selling Losers, Journal of Finance, 1993"
SOURCE_URL = "https://ideas.repec.org/a/bla/jfinan/v48y1993i1p65-91.html"
DATE_NOTE = ("The 1993 study brought momentum investing to wide attention. It examined diversified portfolios of past winners held for 3 to 12 months. "
             "The strategy tested here is a concentrated variant that holds one stock for a year.")
NOTES = [
    ["Index constituents", "Constituents are those of each selection date. They are based on the NSE record of index changes to 2020 and on dated constituent lists thereafter. Companies later removed from the index or delisted are included, which avoids survivorship bias."],
    ["Concentration", "The portfolio holds one stock at a time, so results depend heavily on a small number of years and could differ materially if another stock had ranked first."],
    ["Suspended trading", "Origin Agrostar stopped trading in June 2001. The test assumes a sale at the last traded price, which may not have been achievable."],
    ["Liquidity", "Some selections, particularly before 2008, had low trading volumes. Actual transaction costs could have been considerably higher than assumed."],
    ["Market coverage", "The strategy is available for the Nifty 50 and Nifty 500, where historical constituents and prices of delisted companies could be obtained."],
]
MARKETS = ("nifty50", "nifty500")
CHANGES = []
