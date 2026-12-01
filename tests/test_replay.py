import copy
import unittest

from replay import baseline, fingerprint, read, run, score, summarize, validate


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.p = read("packets")[0]
        self.tape = read("outcomes")[self.p["session"]]
        self.record = {"packet_hash": fingerprint(self.p), "decision": {
            "forecast": "up", "action": "buy", "contract": "C0", "max_price": 36,
            "evidence": ["tape"], "thesis": "T", "counterargument": "C", "invalidation": "I"}}

    def test_archive_covers_identical_sessions(self):
        runs = run()
        self.assertEqual(set(read("decisions")), set(read("outcomes")))
        self.assertEqual(len({tuple(r["session"] for r in rows) for rows in runs.values()}), 1)

    def test_tampered_packet_fails(self):
        with self.assertRaises(ValueError):
            validate(dict(self.p, spot_index=50), self.record)

    def test_unsupported_decisions_fail(self):
        for changed in [dict(contract="P0"), dict(contract="unknown"), dict(max_price=79),
                        dict(evidence=["tomorrow"]), dict(action="pass"), dict(max_price=True)]:
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                validate(self.p, dict(self.record, decision=dict(self.record["decision"], **changed)))

    def test_forecast_scored_even_when_flat(self):
        d = dict(self.record["decision"], action="pass", contract=None, max_price=None)
        validate(self.p, dict(self.record, decision=d))
        r = score(self.p, d, self.tape)
        self.assertEqual((r["hit"], r["pnl"], r["status"]), (True, 0, "pass"))

    def test_entry_cost_exit_bid_and_both_fees(self):
        d = self.record["decision"]
        r = score(self.p, d, self.tape)
        expected = self.tape["exit_bids"]["C0"] - self.tape["entry_quotes"]["C0"]["ask"] - 4
        self.assertEqual(r["pnl"], expected)

    def test_stale_wide_and_expensive_entry(self):
        for update, status in [(dict(age_seconds=16), "unusable quote"), (dict(bid=20), "wide spread"),
                               (dict(bid=38, ask=40), "price exceeds cap")]:
            tape = copy.deepcopy(self.tape)
            tape["entry_quotes"]["C0"].update(update)
            self.assertEqual(score(self.p,self.record["decision"],tape)["status"], status)

    def test_missing_exit_stays_unresolved(self):
        tape = dict(self.tape, exit_bids={})
        r = score(self.p, self.record["decision"], tape)
        self.assertIsNone(r["pnl"])
        self.assertIsNone(summarize([r]))

    def test_news_override_and_drawdown(self):
        p = dict(self.p, spot_index=102, hour_ago_index=103, vwap_index=100, news_tone="positive")
        self.assertEqual((baseline(p)["forecast"], baseline(p, True)["forecast"]), ("down", "up"))
        self.assertEqual(summarize([{"pnl":n} for n in [-3, 8, -4, -3, 2]]), (0, 7))


if __name__ == "__main__":
    unittest.main()
