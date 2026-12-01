# Overnight Decision Lab

An independent, 120-session paper study of **SNDK overnight volatility and option pricing**. Each afternoon Claude receives the stock price, news available by the cutoff, and the terms of one call and one put. It estimates each contract’s displayed bid for the following morning **before it sees either option quote**. After quotes are revealed, it can select one leg or hold cash.

The study measures the overnight stock forecast, the error in each option valuation, and the cost-adjusted return of the simulated decisions. A decision to hold cash still produces two testable valuations. [Interactive research report](https://yuchi-wang02.github.io/overnight-decision-lab/) · [Research methods](research/METHODS.md)

[![Research dashboard with the historical calibration and prospective study design](assets/preview.webp)](https://yuchi-wang02.github.io/overnight-decision-lab/)

## Evidence at launch

The December 1, 2026 release contains a frozen historical calibration and the protocol for forward observation. **Zero forward nights had settled at this snapshot.** Forward return and maximum drawdown remain unobserved.

| Historical calibration, June–November 2026 | Result |
|---|---:|
| Eligible nights with both stock price observations | 127 of 127 |
| Frozen large-move threshold, absolute overnight return | 6.6338% |
| Large declines / inside the band / large advances | 16 / 95 / 16 |
| Nights with a scheduled event / ordinary nights | 14 / 113 |

In an earlier directional replay, Claude called 52 of 126 scored nights correctly. A simple momentum rule scored 49 and an always-up forecast scored 62. Claude selected zero option trades. The forward study makes those abstentions informative by requiring a valuation for both contracts before every eligible decision. [Archived directional results](research/retired-direction.json) · [Calibration counts](research/calibration-sample.csv)

## How one night works

| US Eastern time on a regular session | Recorded evidence |
|---|---|
| 15:40 | Freeze the stock price, available news, event labels, and the identity of a matched near-the-money call and put. |
| Before 15:45 | Lock three stock-return probabilities, two estimates of the 09:45 resale bid, and the maximum entry cost for each leg. Then reveal the option quotes. |
| By 15:50 | Record call, put or cash. For a purchase, test the first eligible new ask against available cash and the locked cap. Track the two-leg straddle separately. |
| 09:45 next session | Score both observable bids, the stock outcome, and the paper exit. Track missing quotes and delayed exits separately. |

An early close moves the afternoon schedule. The first **20** nights check data capture, **60** provide an interim assessment, and **120** form the scheduled evaluation. Reports retain cash nights and failed observations in their denominators.

## Reproduce the public analysis

Run from the repository root with Python 3.9 or later. The commands use the standard library and the checked-in public data.

```sh
python3 research/build_calibration.py --check
python3 -m research.forward_demo
python3 replay.py --trace
python3 -m unittest discover -s tests -v
```

The calibration check verifies the published aggregates. The forward demo uses synthetic quotes and normalized capital to exercise the paper ledger. The seven-session replay is an earlier teaching experiment with actual archived model responses to fictional packets. In that replay Claude correctly called five directions and passed seven times. [Paper scorer](research/forward_scoring.py) · [Seven-case protocol and fixtures](PROTOCOL.md)

To view the research report from a checkout, serve the repository root and open `http://127.0.0.1:8000/`. The published snapshot ships with the page.

```sh
python3 -m http.server 8000 --bind 127.0.0.1
```

[Dashboard entry point](index.html) · [Measurement rules and data provenance](research/METHODS.md)
