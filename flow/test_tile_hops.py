#!/usr/bin/env python3
"""Unit tests of flow/tile_hops.py (python3 standard library only)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tile_hops import HopError, crossing_hops, report  # noqa: E402

# Two LOGIC4 tiles side by side (X1Y1, X2Y1), one below X1Y1, and a CAP tile.
SNAP = {
    "logic_type": "LOGIC4",
    "tile_map": {"X0Y1": "CAP_W", "X1Y1": "LOGIC4", "X2Y1": "LOGIC4", "X1Y2": "LOGIC4"},
    "pips": [["X1Y1", "E1BEG0", "X2Y1", "E1END0"], ["X2Y1", "W1BEG0", "X1Y1", "W1END0"],
             ["X1Y1", "W1BEG1", "X0Y1", "W1END1"], ["X0Y1", "E1BEG0", "X1Y1", "E1END0"],
             ["X1Y1", "S1BEG0", "X1Y2", "S1END0"], ["X1Y2", "N1BEG0", "X1Y1", "N1END0"]],
}


def rows(sink, pips, driver="X1Y1/A.O"):
    return crossing_hops({"nets": [{"pins": [driver, sink], "pips": pips}]}, SNAP)


class TileHops(unittest.TestCase):
    def test_direct_hop_counts(self):
        got = rows("X2Y1/A.I0", ["X1Y1.LA_O.E1BEG0", "X1Y1.E1BEG0.E1END0", "X2Y1.E1END0.LA_I0"])
        self.assertEqual(got[0][2], [("X1Y1", "E1BEG0", "X2Y1", "E1END0")])
        text, missing = report(got)
        self.assertIn("DIRECTIONS E\n", text)
        self.assertEqual(missing, ["N", "S", "W"])

    def test_cap_loopback_to_own_tile_does_not_count(self):
        got = rows("X1Y1/B.I0", ["X1Y1.LA_O.W1BEG1", "X1Y1.W1BEG1.W1END1", "X0Y1.W1END1.E1BEG0",
                                 "X0Y1.E1BEG0.E1END0", "X1Y1.E1END0.LB_I0"])
        self.assertEqual(got[0][2], [])

    def test_u_turn_before_leaving_is_dropped(self):
        got = rows("X2Y1/A.I0", ["X1Y1.LA_O.S1BEG0", "X1Y1.S1BEG0.S1END0", "X1Y2.S1END0.N1BEG0",
                                 "X1Y2.N1BEG0.N1END0", "X1Y1.N1END0.E1BEG0", "X1Y1.E1BEG0.E1END0",
                                 "X2Y1.E1END0.LA_I0"])
        self.assertEqual([h[1] for h in got[0][2]], ["E1BEG0"])

    def test_route_through_returning_to_driver_tile_does_not_count(self):
        got = rows("X1Y1/B.I0", ["X1Y1.LA_O.S1BEG0", "X1Y1.S1BEG0.S1END0", "X1Y2.S1END0.N1BEG0",
                                 "X1Y2.N1BEG0.N1END0", "X1Y1.N1END0.LB_I0"])
        self.assertEqual(got[0][2], [])

    def test_unrouted_sink_is_an_error(self):
        with self.assertRaises(HopError):
            rows("X2Y1/A.I0", ["X2Y1.E1END0.LA_I0"])


if __name__ == "__main__":
    unittest.main()
