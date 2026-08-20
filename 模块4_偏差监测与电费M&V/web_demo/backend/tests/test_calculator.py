import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.main import RunRequest, calculate  # noqa: E402


class CalculatorTests(unittest.TestCase):
    def test_default_run_has_96_intervals_and_closed_deviation(self):
        rows, summary, _ = calculate(RunRequest())
        self.assertEqual(len(rows), 96)
        for row in rows:
            contribution = row["it_kw"] + row["cooling_kw"] + row["pv_kw"] + row["wind_kw"] + row["storage_kw"] + row["residual_kw"]
            self.assertAlmostEqual(row["deviation_kw"], contribution, places=9)
        self.assertAlmostEqual(summary["actual_energy_kwh"], 22995.0, places=1)

    def test_spike_creates_ramp_event_and_increases_demand(self):
        _, normal, _ = calculate(RunRequest())
        _, spike, events = calculate(RunRequest(inject_spike=True))
        self.assertGreater(spike["peak_demand_kw"], normal["peak_demand_kw"])
        self.assertTrue(any(event["code"] == "RAMP" for event in events))

    def test_power_factor_penalty_only_below_threshold(self):
        _, healthy, _ = calculate(RunRequest(power_factor=0.92))
        _, poor, _ = calculate(RunRequest(power_factor=0.80))
        self.assertEqual(healthy["power_factor_adjustment_yuan"], 0)
        self.assertGreater(poor["power_factor_adjustment_yuan"], 0)


if __name__ == "__main__":
    unittest.main()
