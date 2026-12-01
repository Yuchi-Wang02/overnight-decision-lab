"""Offline, quote-side replay of a synthetic overnight options experiment."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def read(name):
    return json.loads((ROOT / "fixtures" / (name + ".json")).read_text())


def fingerprint(packet):
    encoded = json.dumps(packet, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def validate(packet, record):
    if record["packet_hash"] != fingerprint(packet):
        raise ValueError("Decision belongs to a different packet")
    d = record["decision"]
    if d["forecast"] not in ("up", "down") or d["action"] not in ("buy", "pass"):
        raise ValueError("Unknown decision")
    references = set(packet["observations"])
    if not d["evidence"] or not set(d["evidence"]).issubset(references):
        raise ValueError("Evidence must exist at the cutoff")
    if any(not isinstance(d[k], str) or not d[k].strip()
           for k in ("thesis", "counterargument", "invalidation")):
        raise ValueError("Incomplete rationale")
    if d["action"] == "pass":
        if d["contract"] is not None or d["max_price"] is not None:
            raise ValueError("Abstention cannot contain an order")
        return
    option = packet["contracts"].get(d["contract"])
    if not option or option["type"] != ("call" if d["forecast"] == "up" else "put"):
        raise ValueError("Unknown or inconsistent contract")
    cap = d["max_price"]
    if type(cap) is not int or cap <= 0 or cap + packet["fee_per_side"] > packet["budget"]:
        raise ValueError("Invalid price or budget")


def baseline(packet, use_news=False):
    spot = packet["spot_index"]
    vwap = packet["vwap_index"]
    momentum = spot - packet["hour_ago_index"]
    forecast = "up" if (momentum or spot - vwap) >= 0 else "down"
    tone = packet["news_tone"]
    if use_news and ((tone == "positive" and spot > vwap) or
                     (tone == "negative" and spot < vwap)):
        forecast = "up" if tone == "positive" else "down"
    side = "call" if forecast == "up" else "put"
    option = min((c for c in packet["contracts"].values() if c["type"] == side),
                 key=lambda c: (abs(c["strike_index"] - spot), c["strike_index"]))
    return dict(forecast=forecast, action="buy", contract=option["id"],
                max_price=packet["budget"] - packet["fee_per_side"])


def score(packet, decision, tape):
    """Entry at the observed ask and exit at the bid, conditional on quote availability."""
    out = dict(session=packet["session"], forecast=decision["forecast"], status="pass",
               hit=(decision["forecast"] == tape["overnight_direction"]), pnl=0)
    if decision["action"] == "pass":
        return out
    key = decision["contract"]
    q = tape["entry_quotes"].get(key)
    if not q or q["age_seconds"] < 0 or q["age_seconds"] > 15 or not 0 < q["bid"] <= q["ask"]:
        return dict(out, status="unusable quote")
    if (q["ask"] - q["bid"]) * 10 > q["ask"]:
        return dict(out, status="wide spread")
    if q["ask"] > decision["max_price"] or q["ask"] + packet["fee_per_side"] > packet["budget"]:
        return dict(out, status="price exceeds cap")
    exit_bid = tape["exit_bids"].get(key)
    if exit_bid is None or exit_bid <= 0:
        return dict(out, status="unresolved exit", pnl=None)
    return dict(out, status="round trip", pnl=exit_bid-q["ask"]-2*packet["fee_per_side"])


def run(archived=None):
    packets, outcomes = read("packets"), read("outcomes")
    if archived is None:
        archived = read("decisions")
    sessions = {p["session"] for p in packets}
    if len(sessions) != len(packets) or sessions != set(outcomes) or sessions != set(archived):
        raise ValueError("Packet, decision and outcome sessions must match exactly")
    results = {name: [] for name in ("Momentum", "News + momentum", "Decision replay")}
    for p in packets:
        sid = p["session"]
        record = archived[sid]
        validate(p, record)
        policies = (baseline(p), baseline(p, True), record["decision"])
        for name, decision in zip(results, policies):
            results[name].append(score(p, decision, outcomes[sid]))
    return results


def summarize(rows):
    equity = peak = drawdown = 0
    for row in rows:
        if row["pnl"] is None:
            return None
        equity += row["pnl"]
        peak = max(peak, equity)
        drawdown = max(drawdown, peak-equity)
    return equity, drawdown


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--trace", action="store_true", help="Show each policy's session outcomes")
    ap.add_argument("--prompt", metavar="SESSION", help="Print the model input without outcome data")
    ap.add_argument("--decisions", type=Path, help="Evaluate another decision archive with the same packet hashes")
    args = ap.parse_args()
    if args.prompt:
        p = next((p for p in read("packets") if p["session"] == args.prompt), None)
        if p is None:
            ap.error("Unknown synthetic session")
        print((ROOT / "decision_prompt.txt").read_text(), json.dumps(p, indent=2))
        return
    archived = json.loads(args.decisions.read_text()) if args.decisions else None
    for name, rows in run(archived).items():
        if args.trace:
            for r in rows:
                print(r["session"], name, r["forecast"], r["status"], r["pnl"])
        totals = summarize(rows)
        net, dd = totals if totals is not None else ("unresolved", "unresolved")
        rounds = sum(r["status"] == "round trip" for r in rows)
        print(f"{name:17}  hits {sum(r['hit'] for r in rows)}/{len(rows)}  "
              f"round trips {rounds}/{len(rows)}  net {net} u  drawdown {dd} u")


if __name__ == "__main__":
    main()
