import unittest
from research.forward_demo import demo_fee, example, run
from research.forward_scoring import replay


class ForwardScoringTest(unittest.TestCase):
    def test_prices_are_whole_contracts_and_costs_apply_on_both_sides(self):
        result = run()
        row = result["sessions"][example()["session"]]
        self.assertEqual(result["cash"], 106.8)
        self.assertEqual(row["probability"]["actual"], "up")
        self.assertEqual(row["valuations"]["call"]["claude_absolute_error"], 6)
        self.assertEqual(row["straddle"]["net_pnl"], -7.4)

    def test_abstention_still_scores_both_legs(self):
        n = example()
        n["decision"] = "PASS"
        result = replay([n], fee_fn=demo_fee, starting_units=100, entry_limit=60)
        self.assertEqual(result["cash"], 100)
        self.assertEqual(result["summary"]["paired_estimates"], 2)
        self.assertEqual(result["summary"]["paired_forecast_nights"], 1)

    def test_missing_bid_keeps_position_open(self):
        n = example()
        n["exit"]["call"] = {"status": "missing"}
        result = replay([n], fee_fn=demo_fee, starting_units=100, entry_limit=60)
        self.assertIn(n["session"], result["open_positions"])
        self.assertIsNone(result["summary"]["net_return"])
        self.assertIsNone(result["summary"]["max_drawdown"])
