#!/usr/bin/env python3
"""Combinational-loop checks on the generated 2x2 fabric (issue #484). stdlib only.

    python3 flow/fabric_loop_checks.py flow/build/fabric-bitstream

Needs the fabric_spec.json that flow/fabric_bitstream.sh generates (the
argument), so that script runs it; the pinned designs come from
sim/bitstream/fabric_2x2/.
"""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
FIX = REPO / "sim" / "bitstream" / "fabric_2x2"

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _modload import load_module as _load  # noqa: E402

F = _load("fasm_to_bitstream", REPO / "flow" / "fasm_to_bitstream.py")
SNAP = None
SNAP_PATH = None

def assemble(*lines):
    return F.assemble("\n".join(lines) + "\n", SNAP, None)


def mux_field(cfg, tile, mux):
    """Select code of one mux, read from the configuration vector."""
    i = F.logic_tiles(SNAP).index(tile)
    cb = {p: n for n, p in enumerate(SNAP["cb_pos"])}
    rows = F.fabric_graph(SNAP)[1][(tile, mux)]
    order = sorted(rows[0][2], key=cb.__getitem__)
    return sum((cfg >> (i * F.CFG_BITS + cb[p]) & 1) << r for r, p in enumerate(order))


def unrouted_free_bits(fasm_text):
    """cfg-vector mask of the select fields of muxes the FASM does not route."""
    routed = set()
    for item in F.parse_fasm(fasm_text):
        parts = item["name"].split(".")
        if len(parts) == 2 and parts[0] not in "ABCD":
            routed.add((item["tile"], parts[1]))
    cb = {p: n for n, p in enumerate(SNAP["cb_pos"])}
    tiles = F.logic_tiles(SNAP)
    mask = 0
    for (tile, mux), rows in F.fabric_graph(SNAP)[1].items():
        if (tile, mux) not in routed:
            for p in rows[0][2]:
                mask |= 1 << (tiles.index(tile) * F.CFG_BITS + cb[p])
    return mask


def zero_filled(fasm_text):
    """The pre-#484 vector: the completed one with unrouted selects back at 0."""
    return assemble(fasm_text)["cfg"] & ~unrouted_free_bits(fasm_text)


class PinnedDesigns(unittest.TestCase):
    def test_emitted_streams_are_cycle_free_and_keep_the_route(self):
        for design in ("cross_tile", "tile_ring"):
            with self.subTest(design):
                text = (FIX / f"{design}.fasm").read_text()
                cfg, _ = F.decode((FIX / f"{design}.bin").read_bytes(), SNAP)
                self.assertEqual(cfg, assemble(text)["cfg"])
                self.assertEqual(F.config_cycles(cfg, SNAP), [])   # also: all codes legal
                cb = {p: n for n, p in enumerate(SNAP["cb_pos"])}
                tiles = F.logic_tiles(SNAP)
                for item in F.parse_fasm(text):     # every routed/BEL feature is in the stream
                    if item["tile"] not in tiles:
                        continue
                    spec = SNAP["tile_specs"][item["tile"]]
                    base = tiles.index(item["tile"]) * F.CFG_BITS
                    for key, value in F.expand(item, spec):
                        if value:
                            for p, v in spec[key].items():
                                self.assertEqual(cfg >> (base + cb[p]) & 1, int(v), key)

    def test_old_zero_filled_cross_tile_is_flagged(self):
        old = zero_filled((FIX / "cross_tile.fasm").read_text())
        for tile in ("X1Y2", "X2Y2"):
            self.assertEqual([mux_field(old, tile, f"S1BEG{i}") for i in range(4)], [0] * 4)
        cycles = F.config_cycles(old, SNAP)
        for tile in ("X1Y2", "X2Y2"):
            for pair in ({0, 3}, {1, 2}):
                want = {(tile, f"S1BEG{i}") for i in pair}
                self.assertTrue(any(want == {n for n in c if n[0] == tile and n[1].startswith("S1BEG")}
                                    for c in cycles), f"{tile} lanes {pair} not flagged")


# X1Y2 is a bottom-row tile: S1BEG0 returns through CAP_S as N1END3.
FEEDBACK = ("X1Y2.LA_O.S1BEG0", "X1Y2.N1END3.LA_I3")


class Feedback(unittest.TestCase):
    def test_routed_code_zero_is_kept(self):
        a = assemble("X1Y2.N1END0.S1BEG0")
        self.assertEqual(mux_field(a["cfg"], "X1Y2", "S1BEG0"), 0)
        self.assertNotIn(("X1Y2", "S1BEG0"), {(t, d) for t, _, d in a["filled"]})
        self.assertNotEqual(mux_field(a["cfg"], "X1Y2", "S1BEG3"), 0)   # would close the pair
        self.assertEqual(F.config_cycles(a["cfg"], SNAP), [])

    def test_pin_dependent_unregistered_lut_fails_without_output(self):
        text = "\n".join(FEEDBACK + ("X1Y2.A.INIT[15:0] = 'b1111111100000000",)) + "\n"
        with self.assertRaisesRegex(F.AsmError, r"combinational cycle.*X1Y2\.LA_O"):
            F.assemble(text, SNAP, None)
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "f.fasm").write_text(text)
            (d / "m.json").write_text(json.dumps(dict(ports=[], cells=[], nets=[])))
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                rc = F.main(["assemble", "--fasm", str(d / "f.fasm"), "--snapshot", SNAP_PATH,
                             "--mapped", str(d / "m.json"), "--out", str(d / "out")])
            self.assertEqual(rc, 1)
            self.assertIn("combinational cycle", err.getvalue())
            self.assertEqual(sorted(p.name for p in d.iterdir()), ["f.fasm", "m.json"])

    def test_independent_init_or_registered_output_is_accepted(self):
        for bel in (("X1Y2.A.INIT[15:0] = 'b1010101010101010",),       # depends on I0 only
                    ("X1Y2.A.INIT[15:0] = 'b1111111100000000", "X1Y2.A.FF")):
            with self.subTest(bel):
                a = assemble(*FEEDBACK, *bel)
                self.assertEqual(F.config_cycles(a["cfg"], SNAP), [])

    def test_routed_and_fixed_cycle_fails(self):
        with self.assertRaisesRegex(F.AsmError, r"cycle.*X1Y2\.S1BEG0"):
            assemble("X1Y2.N1END0.S1BEG0", "X1Y2.N1END3.S1BEG3")


class Completion(unittest.TestCase):
    """The solver on small graphs."""

    def test_skips_a_first_choice_that_would_dead_end(self):
        # m's first candidate n is free and can only be driven by m.
        self.assertEqual(F.complete_acyclic(set(), {"m": ["n", "x"], "n": ["m"]}),
                         {"m": "x", "n": "m"})

    def test_reports_when_no_completion_exists(self):
        with self.assertRaisesRegex(F.AsmError, "no cycle-free completion"):
            F.complete_acyclic({(("t", "m"), ("t", "o"))}, {("t", "m"): [("t", "o")]})


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    SNAP_PATH = str(Path(sys.argv[1]) / "fabric_spec.json")
    SNAP = F.load_snapshot(SNAP_PATH)
    unittest.main(argv=sys.argv[:1])
