# Famous Strategies

A dashboard that measures the performance of established trading strategies before and after their publication, relative to a buy and hold benchmark. It covers the S&P 500, Nasdaq Composite, Nifty 50, Nifty 500 and gold.

**[Open the dashboard](https://abhishekshinde0.github.io/famous-strategies/)**

Results are recalculated every weekday from daily prices. Users can also apply the strategies to their own price series; files are processed locally in the browser.

## Methodology

- **Rule specification.** Rules, source and publication cut-off are documented before testing. Subsequent changes are disclosed.
- **Execution.** Signals are generated at the daily close and executed at the next daily close, net of transaction costs.
- **Periods.** Performance is rebased to 100 at the publication cut-off, and each period is assessed independently. A start year can also be selected.
- **Significance.** The Sharpe ratio difference is tested with a paired block bootstrap (63-day blocks, 2,000 samples) at the 90% confidence level.
- **Selection.** Strategies are included on the basis of clearly defined rules, irrespective of performance.
- **Constituents.** Strategies that select stocks use the index constituents of each selection date, including companies later removed or delisted.

Each strategy is a single file in `src/famous_strategies/strategies`. Automated tests verify that no strategy uses future data.

## Limitations

- Equity indices exclude dividends, which understates buy and hold returns.
- Cash balances earn no interest, which understates strategy returns.
- Current transaction cost estimates are applied to the full history.
- The publication cut-off is a matter of judgement, as practitioners often used a rule before it was published.
- Significance levels are not adjusted for multiple testing.

## Usage

```
pip install -e ".[dev]" yfinance
pytest
python build_page.py
```

Prices are sourced from Yahoo Finance and the National Stock Exchange of India (NSE). Prices are not stored in this repository; strategies that select stocks store their calculated daily returns. This project is provided for informational purposes only and does not constitute investment advice.

Author: Abhishek Shinde
