"""Replay append-only nightly evidence. Prices are per share, cash is per contract.

The input contains one record per planned session. Quote snapshots use
{at, synced, call: {bid, ask, bid_size, ask_size}, put: {...}}. The runner
verifies instrument identity, market timestamps and freshness before recording
each leg. An unavailable observation is recorded with its explicit status.
The caller supplies the unit scale, entry budget and fees. The accompanying
synthetic example uses arbitrary units and can run offline.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from math import isclose
from zoneinfo import ZoneInfo

LEGS = ("call", "put")
BINS = ("down", "middle", "up")
MULTIPLIER = Decimal(100)
CENT = Decimal(".01")
QUOTE_OK = {None, "ok", "valid", "observed", "partial", "active"}
NO_MARKET = {"halted", "no_bid", "no_ask", "no_market", "zero_size"}
CHECKPOINTS = (20, 60, 120)
ET = ZoneInfo("America/New_York")


def number(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None
    return parsed if parsed.is_finite() else None


def money(value):
    return float(value.quantize(CENT, rounding=ROUND_HALF_UP))


def instant(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.astimezone(timezone.utc) if parsed.tzinfo is not None else None


def quote(snapshot, leg, side):
    """Return (gross amount in account units for one contract, reason) on one side."""
    if not isinstance(snapshot, dict):
        return None, "missing"
    item = snapshot.get(leg)
    for data in (snapshot, item):
        if not isinstance(data, dict):
            return None, "missing"
        status = data.get("status")
        if status not in QUOTE_OK and status != ("no_ask" if side == "bid" else "no_bid"):
            return None, status or "missing"
        if data.get("valid") is False:
            return None, "invalid"
    # A one-sided market can be valid on the other side.
    bid = number(item.get("bid", item.get("bid_price")))
    ask = number(item.get("ask", item.get("ask_price")))
    if bid is not None and ask is not None and ask > 0 and bid > ask:
        return None, "crossed"
    px = bid if side == "bid" else ask
    size = number(item.get(side + "_size"))
    if px is None or size is None or px < 0 or size < 0:
        return None, "missing"
    if px == 0 or size < 1:
        return None, "no_" + side
    return px * MULTIPLIER, "ok"


def net_amount(side, gross, fee_fn):
    fee = number(fee_fn(side, float(gross)))
    if fee is None or fee < 0:
        raise ValueError("Invalid option fee for " + side)
    total = gross + fee if side == "buy" else gross - fee
    return total.quantize(CENT, rounding=ROUND_HALF_UP)


def probabilities(value):
    if not isinstance(value, dict):
        return None
    vector = [number(value.get(label)) for label in BINS]
    if any(p is None or p < 0 or p > 1 for p in vector):
        return None
    if not isclose(float(sum(vector)), 1.0, abs_tol=1e-6):
        return None
    return vector


def brier(vector, outcome):
    return float(sum((p - int(label == outcome)) ** 2 for label, p in zip(BINS, vector)))


def score(night, fee_fn):
    """Per-night probability, both independent option estimates, and matched straddle."""
    initial, final, threshold = (number(night.get(k)) for k in ("spot_start", "spot_exit", "threshold"))
    if night.get("score_spot_start") is not None and night.get("score_spot_exit") is not None:
        initial = number(night["score_spot_start"])
        final = number(night["score_spot_exit"])
    blind = night.get("blind") or {}
    events = night.get("events") or []
    event_group = night.get("event_group") or ("event" if events else "ordinary")
    result = {"events": events, "event_group": event_group, "probability": None,
              "valuations": {}, "straddle": None, "straddle_entry_cost": None}
    if not night.get("score_basis_pending") and all(v is not None and v > 0 for v in (initial, final, threshold)):
        move = (final - initial) / initial
        actual = "up" if move >= threshold else "down" if move <= -threshold else "middle"
        prediction = probabilities(blind.get("probs"))
        reference = probabilities(night.get("baseline"))
        result["probability"] = {"return": float(move), "actual": actual,
                                 "claude_brier": brier(prediction, actual) if prediction else None,
                                 "baseline_brier": brier(reference, actual) if reference else None}
    for leg in LEGS:
        observed, _ = quote(night.get("exit"), leg, "bid")
        reference, _ = quote(night.get("reveal"), leg, "bid")
        forecast = number((blind.get(leg) or {}).get("exit_value"))
        result["valuations"][leg] = {
            "observed": money(observed) if observed is not None else None,
            "claude_absolute_error": money(abs(forecast - observed))
            if observed is not None and forecast is not None and forecast >= 0 else None,
            "baseline_absolute_error": money(abs(reference - observed))
            if observed is not None and reference is not None else None,
        }
    # Two independently captured legs do not constitute a tradable simultaneous pair.
    for stage, side, order in (("entry", "ask", "buy"), ("exit", "bid", "sell")):
        snap = night.get("shadow_" + stage, night.get(stage)) or {}
        if snap.get("synced") is not True:
            return result
        prices = [quote(snap, leg, side)[0] for leg in LEGS]
        if any(p is None for p in prices):
            return result
        total = sum(net_amount(order, p, fee_fn) for p in prices)
        if stage == "entry":
            spent = total
            result["straddle_entry_cost"] = money(spent)
        else:
            result["straddle"] = {"cost": money(spent), "proceeds": money(total),
                                  "net_pnl": money(total - spent)}
    return result


def expiry_date(night):
    """Approved contracts are standard US options; keep unresolved expiry explicit."""
    pair = night.get("pair") or (night.get("snapshot") or {}).get("pair") or {}
    candidate = night.get("expiry") or pair.get("expiration_date") or pair.get("expiry")
    try:
        return date.fromisoformat(str(candidate))
    except ValueError:
        return None


def action(night):
    decision = night.get("decision") or ""
    value = decision.get("action", "") if isinstance(decision, dict) else decision
    return str(value).strip().lower()


def mean(values):
    return sum(values) / len(values) if values else None


def group_metrics(rows):
    pairs = [r["probability"] for r in rows if r["probability"] and
             r["probability"]["claude_brier"] is not None and
             r["probability"]["baseline_brier"] is not None]
    model = [p["claude_brier"] for p in pairs]
    base = [p["baseline_brier"] for p in pairs]
    errors = [r["valuations"][leg] for r in rows for leg in LEGS]
    paired_errors = [v for v in errors if v["claude_absolute_error"] is not None and
                     v["baseline_absolute_error"] is not None]
    shadow = [r["straddle"]["net_pnl"] for r in rows if r["straddle"] is not None]
    realized = [r["net_pnl"] for r in rows if r["net_pnl"] is not None]
    return {
        "nights": len(rows), "paired_forecast_nights": len(pairs),
        "realized_bins": dict(Counter(r["probability"]["actual"] for r in rows if r["probability"])),
        "claude_brier": mean(model), "baseline_brier": mean(base),
        "claude_brier_minus_baseline": mean([x-y for x, y in zip(model, base)]),
        "priced_legs": sum(v["observed"] is not None for v in errors),
        "paired_estimates": len(paired_errors),
        "claude_mae_units_paired": mean([v["claude_absolute_error"] for v in paired_errors]),
        "baseline_mae_units_paired": mean([v["baseline_absolute_error"] for v in paired_errors]),
        "completed_trades": len(realized),
        "closed_net_pnl": round(sum(realized), 2), "winning_trade_rate": mean([int(v > 0) for v in realized]),
        "straddle_paired_nights": len(shadow), "straddle_total_observed_pnl": round(sum(shadow), 2),
    }


def replay(nights, *, fee_fn, starting_units, entry_limit):
    """Replay without side effects. Each input session must be unique.

    Drawdowns describe the observed event marks and realized exits, not intraday
    extremes. Insufficient portfolio marks make full-path drawdown unavailable.
    """
    initial = number(starting_units)
    limit = number(entry_limit)
    if initial is None or limit is None or initial <= 0 or limit <= 0:
        raise ValueError("Starting units and entry limit must be positive and finite")
    days = sorted(nights, key=lambda n: n["session"])
    if len({n["session"] for n in days}) != len(days):
        raise ValueError("Duplicate nightly records")
    data = {n["session"]: n for n in days}
    results = {}
    timeline = []
    unknown_path = False
    for n in days:
        day = n["session"]
        row = {**score(n, fee_fn), "entry_status": "pending", "exit_status": None, "net_pnl": None}
        results[day] = row
        times = {}
        for priority, stage in enumerate(("exit", "delayed_exit", "entry")):
            snap = n.get(stage)
            if snap is None:
                continue
            if not isinstance(snap, dict):
                raise ValueError(f"{day}: {stage} must be a snapshot")
            time = instant(snap.get("at") or n.get("expected_" + stage + "_at"))
            if time is None:
                raise ValueError(f"{day}: {stage} requires a timezone-aware at timestamp")
            times[stage] = time
            timeline.append((time, priority, day, stage))
        if "entry" in times and "exit" in times and times["exit"] <= times["entry"]:
            raise ValueError(f"{day}: 09:45 exit is not later than entry")
        if "delayed_exit" in times and ("exit" not in times or times["delayed_exit"] <= times["exit"]):
            raise ValueError(f"{day}: delayed exit is not after the 09:45 observation")

    cash = initial
    opened = {}
    peak = initial
    worst_drawdown = Decimal(0)
    marks_complete = True
    for time, _, day, stage in sorted(timeline):
        n, row = data[day], results[day]
        snap = n[stage]
        if stage == "entry":
            if row["straddle_entry_cost"] is not None:
                row["straddle_affordable"] = Decimal(str(row["straddle_entry_cost"])) <= min(cash, limit)
            leg = action(n)
            if leg not in LEGS:
                row["entry_status"] = leg or "no_decision"
                if leg == "no_valid_quotes":
                    reasons = [quote(n.get("reveal"), candidate, "ask")[1] for candidate in LEGS]
                    if any(reason not in NO_MARKET for reason in reasons):
                        row["entry_status"] = "unverifiable_reveal"
                        unknown_path = True
                continue
            blind = (n.get("blind") or {}).get(leg) or {}
            cap = number(blind.get("cap"))
            if cap is None or cap < 0:
                row["entry_status"] = "no_locked_cap"
                continue
            price, reason = quote(snap, leg, "ask")
            if price is None:
                row["entry_status"] = reason if reason in NO_MARKET else "unverifiable_entry"
                row["entry_quote_status"] = reason
                if reason not in NO_MARKET:
                    unknown_path = True
                continue
            cost = net_amount("buy", price, fee_fn)
            if cost > cash or cost > limit:
                row["entry_status"] = "insufficient_cash" if cost > cash else "over_budget"
                continue
            if cost > cap:
                row["entry_status"] = "over_locked_cap"
                continue
            cash -= cost
            row.update(entry_status="entered", entry_cost=money(cost), leg=leg)
            opened[day] = {"leg": leg, "cost": cost, "entered_at": time.isoformat()}
            mark, _ = quote(snap, leg, "bid")
            equity = cash + net_amount("sell", mark, fee_fn) if mark is not None and len(opened) == 1 else None
        elif day in opened:
            position = opened[day]
            expiry = expiry_date(n)
            local_session = time.astimezone(ET).date()
            if snap.get("status") == "expired_unresolved" or (expiry and local_session > expiry):
                row["exit_status"] = "expired_unresolved"
                position["status"] = "expired_unresolved"
                marks_complete = False
                continue
            price, reason = quote(snap, position["leg"], "bid")
            if price is None:
                if stage == "exit":
                    row["exit_status"] = "no_0945_bid" if reason in NO_MARKET else "unverifiable_0945"
                    row["exit_quote_status"] = reason
                    if reason not in NO_MARKET:
                        unknown_path = True
                marks_complete = False
                continue
            proceeds = net_amount("sell", price, fee_fn)
            cash += proceeds
            row.update(exit_status="on_time" if stage == "exit" else "delayed",
                       exit_at=time.isoformat(), exit_proceeds=money(proceeds),
                       net_pnl=money(proceeds - position["cost"]))
            del opened[day]
            equity = cash if not opened else None
        else:
            continue
        if equity is None:
            marks_complete = False
        else:
            peak = max(peak, equity)
            worst_drawdown = max(worst_drawdown, (peak - equity) / peak)

    if timeline:
        observed_day = max(t for t, _, _, _ in timeline).astimezone(ET).date()
        for day, position in opened.items():
            expiry = expiry_date(data[day])
            if data[day].get("expired_unresolved") or (expiry and expiry < observed_day):
                results[day]["exit_status"] = "expired_unresolved"
                position["status"] = "expired_unresolved"
    rows = list(results.values())
    groups = defaultdict(list)
    for row in rows:
        groups[row["event_group"]].append(row)
        for label in set(row["events"]):
            groups["event:" + label].append(row)
    verified = not unknown_path and not opened
    summary = {
        **group_metrics(rows),
        "entry_counts": dict(Counter(r["entry_status"] for r in rows)),
        "exit_counts": dict(Counter(r["exit_status"] for r in rows if r["exit_status"])),
        "uncertain_observations": unknown_path, "open_position_count": len(opened),
        "net_pnl": money(cash - initial) if verified else None,
        "net_return": float(cash / initial - 1) if verified else None,
        "observed_drawdown": float(worst_drawdown),
        "max_drawdown": float(worst_drawdown) if verified and marks_complete else None,
        "drawdown_basis": "available entry liquidation marks and exits; drawdown is a nonnegative fraction",
        "groups": {k: group_metrics(v) for k, v in sorted(groups.items())},
    }
    return {"cash": money(cash), "open_positions": {k: {**v, "cost": money(v["cost"])}
            for k, v in opened.items()}, "sessions": results, "summary": summary}


def checkpoints(nights, *, fee_fn, starting_units, entry_limit):
    """Return reports for completed scheduled mornings, using data up to that check."""
    ordered = sorted(nights, key=lambda n: n["session"])
    reports = {}
    for count in CHECKPOINTS:
        if len(ordered) < count:
            continue
        last = ordered[count - 1]
        last_exit = last.get("exit") or {}
        cutoff = instant(last_exit.get("at"))
        if cutoff is None:
            continue
        prefix = []
        for n in ordered[:count]:
            within = dict(n)
            if instant((n.get("delayed_exit") or {}).get("at")):
                if instant(n["delayed_exit"]["at"]) > cutoff:
                    within.pop("delayed_exit")
            prefix.append(within)
        replayed = replay(prefix, fee_fn=fee_fn, starting_units=starting_units, entry_limit=entry_limit)
        reports[str(count)] = {"through_session": last["session"], "observed_through": cutoff.isoformat(),
                               "cash": replayed["cash"], "open_positions": replayed["open_positions"],
                               "summary": replayed["summary"]}
    return reports
