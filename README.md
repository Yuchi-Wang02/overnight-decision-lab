# Overnight Decision Lab

**Can a language model pick the right direction and still choose the wrong trade?** This experiment separates an overnight forecast from the decision to pay for an option. An agent must predict up or down every session. It can buy a call, buy a put, or leave the position empty.

The project grew out of a cloud-hosted SNDK research prototype built with Claude, Python and Robinhood MCP. This public edition replays actual model responses to fictional market conditions. All prices, budgets, news items and outcomes in the fixtures are synthetic. Running the experiment takes no credentials or network access.

## Reproduce the experiment

Python 3.9 or later, with no third-party dependencies.

```sh
python3 replay.py
python3 replay.py --trace
python3 -m unittest discover -s tests -v
```

The first command compares three policies on the same seven sessions. The trace shows the forecast, whether the policy traded, and the result in abstract units. To inspect exactly what the model saw for one session, run `python3 replay.py --prompt SG`.

## From evidence to a scored decision

```mermaid
flowchart LR
    P["Cutoff packet: event, tape, option chain"] --> M["Claude: direction, contract or pass, price cap"]
    P --> B["Momentum and news baselines"]
    M --> V["Check evidence, packet hash and mandate"]
    V --> S["Score entry ask and next-session exit bid"]
    B --> S
    Q["Separate outcome tape"] --> S
```

Each model decision includes a thesis, the strongest counterargument, and what would invalidate it. The executor can decline a proposed trade when the quote goes stale or the price moves above the cap. The two paths have different meanings: passing is a research decision, while a blocked order is an execution outcome.

## Replay results

| Policy | Direction correct | Completed round trips | Net P&L (units) | Max drawdown (units) |
|---|---:|---:|---:|---:|
| Momentum | 5 / 7 | 6 / 7 | −27 | 41 |
| News + momentum | 4 / 7 | 6 / 7 | −41 | 48 |
| Claude Sonnet 5.5 | 5 / 7 | 0 / 7 | 0 | 0 |

**The model matched momentum’s directional accuracy and passed on all seven trades.** Its zero P&L is exactly what a cash-only policy would produce. This run gives us evidence about abstention, but no model-selected fills with which to evaluate strike selection. The round-trip fee of four units and the two-unit quoted spread make this an intentionally high-friction setting.

Session **SD** shows why the distinction matters. Momentum correctly forecast a decline and bought the put at 38 units. The next-morning bid was 33. After two units of fees per side, the trade lost **9 units**. Claude also called the direction correctly and passed. In **SA**, passing missed a profitable baseline trade worth **7 units**. Both outcomes are visible in the trace.

The fixtures exercise failure modes deliberately. Seven constructed scenarios cannot establish predictive skill. They do let a reviewer trace why an apparently good forecast loses after spread and fees, or why a correctly forecast move produces no trade.

## Inspect or extend

| File | What it contains |
|---|---|
| [Decision packets](fixtures/packets.json) | Only information available at each synthetic cutoff |
| [Prompt](decision_prompt.txt) and [archived responses](fixtures/decisions.json) | The instructions, model ID, evidence and price cap for every decision |
| [Outcome tape](fixtures/outcomes.json) | Entry quotes and next-session bids, withheld from the model |
| [Replay engine](replay.py) and [tests](tests/test_replay.py) | Quote checks, benchmarks, scoring and validation |
| [Experiment protocol](PROTOCOL.md) | Evaluation assumptions, private pilot architecture and prospective test design |

To compare another model, give it each prompt separately. Save its decisions with the corresponding packet hashes in the archive format, then run `python3 replay.py --decisions your-decisions.json`. Keep the outcome tape out of the model context.
