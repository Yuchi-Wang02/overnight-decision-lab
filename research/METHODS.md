# Methods for the SNDK overnight study

The forward protocol evaluates 120 consecutive SNDK trading nights. It asks whether an independent estimate made before the option chain is visible can predict an executable-side quote the next morning. The launch snapshot is dated December 1, 2026 and contains zero completed forward nights. [Research dashboard](../index.html) · [Public release data](../assets/research-data.js)

## Historical calibration

The calibration covers all 127 NYSE entry sessions from June 1 through November 30, 2026. The final exit observation is December 1 at 09:45 Eastern. For each entry session, take the close of the last completed regular-session minute 20 minutes before the exchange close. Pair it with the equivalent observation 15 minutes after the next session opens. Both bars must contain a positive traded price and positive volume. Early closes and holidays follow the exchange calendar.

Return is the next-morning stock price divided by the afternoon stock price, minus one. Both prices use the same stock-split basis. The archive through October 23 and the subsequent broker minute series were reconciled over 780 common positive-volume minutes. Their median absolute relative price difference was zero and their maximum was about 0.114%. Sandisk's November eight-for-one split makes this adjustment material. [Minute-bar archive](https://huggingface.co/datasets/syncster-data/historical-market-data) · [Sandisk split filing](https://www.sec.gov/Archives/edgar/data/2023554/000162828026075127/sndk-20261119.htm)

The 75th percentile of the absolute returns is **6.6338266684%**. Compute the threshold by linear interpolation between adjacent ordered observations (type 7). Freeze it before the forward window. A return equal to either boundary counts in that tail.

| Scheduled event classification | Nights | Large decline | Inside band | Large advance |
|---|---:|---:|---:|---:|
| Any named event | 14 | 3 | 9 | 2 |
| Ordinary | 113 | 13 | 86 | 14 |
| All | 127 | 16 | 95 | 16 |

A night receives an event tag when, by the forecast cutoff, an announcement is scheduled after cutoff and through the next 09:45 observation. The three tags are Sandisk quarterly earnings, US CPI, and the US Employment Situation report. The calibration contains two earnings nights, six CPI nights and six employment-report nights. For historical company events, the timestamp comes from the company's announced call time. This identifies the scheduled event window even when the exact earnings release time is unavailable. A night with overlapping tags counts once in the pooled sample. Unknown calendar coverage is tracked explicitly. Historical calendar revisions are only observable where an earlier publication was preserved. [CPI release calendar](https://www.bls.gov/schedule/news_release/cpi.htm) · [Employment release calendar](https://www.bls.gov/schedule/news_release/empsit.htm)

The reference forecast uses the observed down, inside and up frequencies. For each event or ordinary group, add ten observations distributed in the overall historical proportions. For class `k` and group `g`, the forecast is `(count[g,k] + 10 × overall_frequency[k]) / (group_size[g] + 10)`. Unknown group membership uses the overall frequencies. The historical threshold and reference probabilities stay fixed through the first evaluation.

## Timing and information available

```mermaid
flowchart LR
    A["Stock, news, event tags, contract terms"] --> B["Blind model estimate"]
    B --> C["Locked probabilities, resale estimates, caps"]
    C --> D["Choose one leg or cash"]
    Q["Read-only option quotes"] -->|reveal| D
    D --> E["Single-leg paper ledger"]
    Q -->|new asks and next-morning bids| E
    Q --> S["Matched two-leg comparison"]
    C --> R["Forecast and valuation scores"]
    M["Morning stock and option marks"] --> R
```

| Stage | Available information and action |
|---|---|
| 20 minutes before close | Freeze stock, public news, event calendar and standard contract metadata. Within 7–14 calendar days to expiry, choose the expiration nearest ten days and the listed paired strike nearest the stock price. Ties use the earlier expiration, then the lower strike. |
| 15 minutes before close | Lock probabilities of a large decline, a return inside the band and a large advance. For both legs, lock the estimated next-session 09:45 bid for one whole contract, before exit fees, and the maximum total entry cost including entry fees. Only then reveal the option quotes. |
| 10 minutes before close | Claude has selected call, put or cash. For the selected leg, take the first eligible new ask in the 60-second window. Compare cost including the opening fee to available capital, the mandate ceiling and the model's locked ceiling. A price over any ceiling produces no entry. |
| Next session at 09:45 | Record the stock outcome and both observable option bids. A held leg uses a positive displayed bid with size for at least one contract. The two-leg comparison uses contemporaneous eligible quotes for both legs. |

The stock forecast window starts ten minutes before the paper holding period. The blind model receives the contract terms and underlying information. A separate market-data component records the quotes for reveal, entry and exit. Locked estimates, later choices and eligible observations can be joined by session, contract and timestamp. Restarting a session preserves the recorded commitments.

## Three paired measurements

**Stock forecast.** Compare the model and the frozen frequency baseline on the same scored nights. The multiclass Brier loss is `Σ (p[k] − y[k])²`, where the realized class has `y[k] = 1` and the other classes have zero. Lower is better. Every evaluable cash night contributes. Each report gives all-night and event-group counts.

**Option valuation.** For each observable leg, compare the model's locked resale estimate with the 09:45 bid. Report mean absolute error for the model and for carrying the reveal-time bid forward unchanged on the same contract-night pairs. The latter benchmark has access to the afternoon quote. A cheaper morning resale can occur even after a correctly predicted stock move as implied volatility and time value change. [Options Industry Council on straddle valuation](https://www.optionseducation.org/strategies/all-strategies/long-straddle)

**Simulated decisions.** The primary paper ledger carries capital and open positions across nights. For one standard contract, net profit is `multiplier × (exit bid − entry ask) − opening fee − closing fee`. The quoted spread is already present in the entry and exit prices. Report completed trades, reasons for abstention or blocked entry, net return and drawdown. Drawdown uses observed liquidation marks and exits. Intraday extremes remain unobserved.

The shadow straddle uses one call and one put with the same strike and expiration, including nights when the model chooses cash. It has its own cost and profit record. Buying both legs can require more capital than buying the single leg. The straddle therefore measures what happened to the pair of premiums and gives a separate affordability check.

## Missing evidence and interpretation

- An invalid, stale or mismatched quote cannot supply an entry price. A zero displayed bid and a missing feed observation have distinct records.
- A confirmed absence of an eligible bid at the scheduled exit leaves the position open. A later eligible bid is recorded at its actual time. A missing 09:45 observation leaves the on-time result unverifiable. An unresolved position can leave return or drawdown unavailable.
- Each checkpoint retains denominators for scheduled nights, forecasts that can be scored, paired resale estimates, entries, and observable exits. Sparse earnings events are interpretable as individual cases.
- Paper fills assume access to displayed liquidity at the observed price and size. Real order latency, queue position and price improvement are outside the measurement. One stock, a single calibration period and changing volatility limit extrapolation.

## Reproduction and prior experiments

The checked-in CSV has 12 month-by-group rows and aggregate event counts. Running `python3 research/build_calibration.py --check` at the repository root verifies the public release. To recompute the percentile from underlying overnight returns, supply an appropriately licensed nightly file using `python3 research/build_calibration.py --verify-nights YOUR_FILE.csv`. Its columns are `date,group,events,return`. Use a decimal simple return and separate any event tags with a vertical bar. Percentiles cannot be recovered from binned counts alone. [Public calibration counts](calibration-sample.csv) · [Build and verification code](build_calibration.py)

A retired historical direction replay used its own outcome definitions and cutoff. At 08:48 Eastern on December 1, 126 outcomes were available for 127 forecasts. Its final morning observation was still in the future. Claude recorded 52 hits, trailing-hour momentum recorded 49, and an always-up forecast recorded 62. Claude chose to buy zero times. Historical news, time-stamped bid/ask coverage and displayed size were incomplete. These observations motivated the prospective design. [Archived directional snapshot](retired-direction.json)

A separate seven-case teaching replay uses hand-authored markets and archived Claude responses. The normalized paper demo in this release illustrates the forward scoring mechanics on generated observations. Both can run offline. Their outputs carry synthetic labels and supply no forward market observations. [Teaching protocol](../PROTOCOL.md) · [Forward scoring code](forward_scoring.py)
