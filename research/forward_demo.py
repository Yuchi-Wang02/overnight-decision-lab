"""An offline, fictional one-night trace for the forward scorer. All currency is in units."""
import json
from .forward_scoring import replay


def snapshot(at, call, put):
    def leg(prices):
        return {"bid": prices[0], "ask": prices[1], "bid_size": 3, "ask_size": 3}

    return {"at": at, "synced": True, "call": leg(call), "put": leg(put)}


def example():
    # This is a made-up tape; the dates only establish the ordering of events.
    return {
        "session": "2001-06-04",
        "events": [], "event_group": "ordinary",
        "spot_start": 50, "spot_exit": 52.5, "threshold": 0.04,
        "baseline": {"down": 0.15, "middle": 0.70, "up": 0.15},
        "blind": {
            "probs": {"down": 0.20, "middle": 0.45, "up": 0.35},
            "call": {"exit_value": 41, "cap": 30},
            "put": {"exit_value": 27, "cap": 23},
        },
        "decision": {"action": "CALL"},
        "reveal": snapshot("2001-06-04T15:45:00-04:00", (.22, .26), (.21, .25)),
        "entry": snapshot("2001-06-04T15:50:01-04:00", (.24, .28), (.20, .24)),
        "exit": snapshot("2001-06-05T09:45:01-04:00", (.35, .39), (.10, .14)),
    }


def demo_fee(side, gross):
    return 0.10  # Fictional fee on each one-contract purchase or sale.


def run():
    return replay([example()], fee_fn=demo_fee, starting_units=100, entry_limit=60)


if __name__ == "__main__":
    result = run()
    print(json.dumps({"type": "synthetic illustration in arbitrary units",
                      "cash": result["cash"], "session": result["sessions"][example()["session"]]},
                     indent=2))
