# Experiment protocol

## The question

Does a language model add value through a better directional forecast, through contract selection, or by choosing when to sit out? Those are three different decisions. A model can answer the first question correctly and lose on the trade if the move is small relative to the spread and fees.

## Decision boundary

Each independent, hand-authored packet describes a fictional memory-chip stock at the afternoon cutoff. Strike and underlying levels are index values. Contract prices, the per-side fee and cash available are arbitrary units per **whole contract**. They have no exchange rate to any brokerage account. The catalog contains two strikes per direction and a common expiry, which keeps the comparison inspectable.

A separate Claude invocation received only the prompt and one packet. Its tool list was empty, no MCP server was configured, and the model could not retrieve outcomes. The archive retains the model identifier, evidence references, forecast, action, maximum price and contemporaneous rationale. The SHA-256 digest binds each decision to the canonical packet JSON. It detects input changes but does not attest to when an artifact was generated. The published replay uses the frozen decisions so results stay reproducible when a model alias changes.

## Matched policies

| Policy | Forecast | Contract | Price ceiling |
|---|---|---|---|
| Momentum | Sign of last-hour move. Use VWAP position on a tie, then up | Nearest strike in forecast direction | Budget less entry fee |
| News + momentum | Positive tone above VWAP selects up. Negative tone below VWAP selects down. Otherwise use momentum | Same nearest-strike rule | Same ceiling |
| Claude | Independent up/down call on every packet | Choose one listed contract consistent with direction, or pass | Model's stated cap, subject to the same budget |

The baselines take the supplied synthetic news label as an input. Fixed candidate sets, costs and quote checks are shared. The replay measures the full policy difference. Isolating the effect of contract selection would require a further ablation that forces all policies to use the same strike.

## Execution and scoring

1. Freeze the input packet and decision before joining the synthetic quote tape.
2. Reject missing, crossed, stale (over 15 seconds), or nonpositive entry quotes. Skip if the spread exceeds 10% of the ask or if the ask exceeds the price cap.
3. Model one entry at the observed ask and one exit at the next-morning bid. Deduct a fee on each side. This is a quote-based execution assumption. Actual queue position, latency and fills are unobserved.
4. Score directional hits across every session, including abstentions. Count completed round trips separately. Sum cost-adjusted P&L in normalized units and measure maximum peak-to-trough decline of cumulative P&L starting at zero. Each independent scenario has the same budget. Drawdown depends on fixture order. An unresolved exit makes the aggregate P&L and drawdown unavailable.

## What the private deployment adds

The originating SNDK prototype runs on a cloud Linux host. A broker-authorized process captures quotes and reconciles positions. A separate unprivileged Claude process researches timestamped public news and writes a structured decision. Before order submission the executor rechecks the packet identity, as-of deadline, account state, quote age, spread and price ceiling. It records a stable order reference before contacting the broker so a lost acknowledgement can be reconciled on restart. The next-session sell-to-close requires a matched entry fill. Exchange-calendar scheduling adjusts for early closes and holidays.

The public edition replaces these private connections with fixtures and an offline scorer. The synthetic sessions do not estimate win rate, expected return or execution quality in the market.

## A prospective test

Freeze the prompts and universe before collecting a sequence of consecutive sessions. Archive the exact input, model version, decision time and quotes, including skipped days and failed exits. Run each baseline on the same sessions. Report paired session-level differences, costs, coverage and reasons for abstention. Examine the subset on which decisions differ, alongside the full sample, before attributing an effect to the model.
