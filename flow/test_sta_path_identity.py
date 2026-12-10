#!/usr/bin/env python3
"""Unit tests for flow/sta_path_identity.py (issue #117). stdlib only.

Covers the pure half of the harness -- the DEF port scan, the two requests,
the path classification, the gate, the summary and the summarize_command
phase over a synthetic job directory -- against synthetic responses in klt's
`pdk.corners` shape, and then the committed evidence under
measurements/timing-characterization-experimental/path-identity/: that it
covers all 18 corners, excluded every `cfg` bit, timed liberty decks
byte-identical to the committed envelope's, and that the record's table is
the one summary.json regenerates.

    python3 -I flow/test_sta_path_identity.py
"""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _modload import load_module as _load  # noqa: E402

S = _load("sta_path_identity", REPO / "flow" / "sta_path_identity.py")

J = _load("sta_path_identity_job", REPO / "flow" / S.JOB_SCRIPT)

EVIDENCE = REPO / S.EVIDENCE_DIR
COMMITTED_DEF = REPO / S.LAYOUT_DIR / f"{S.TOP_MODULE}.def"

MINIMAL_DEF = """VERSION 5.8 ;
DESIGN tiny ;
PINS 5 ;
    - VGND + NET VGND + SPECIAL + DIRECTION INOUT + USE GROUND
      + PORT
        + LAYER met5 ( 0 0 ) ( 10 10 )
      + FIXED ( 0 0 ) N ;
    - cfg[10] + NET cfg[10] + DIRECTION INPUT + USE SIGNAL
      + PORT
        + LAYER met3 ( 0 0 ) ( 10 10 )
      + PLACED ( 10 20 ) N ;
    - cfg\\[2\\] + NET cfg\\[2\\] + DIRECTION INPUT + USE SIGNAL
      + PORT
      + FIXED ( 30 40 ) N ;
    - w_in[1] + NET w_in[1] + DIRECTION INPUT + USE SIGNAL
      + DIRECTION INPUT
      + FIXED ( 50 60 ) N ;
    - e_out[0] + NET e_out[0] + DIRECTION OUTPUT + USE SIGNAL
      + FIXED ( 70 80 ) N ;
END PINS
END DESIGN
"""

NO_DIRECTION_DEF = """VERSION 5.8 ;
DESIGN tiny ;
PINS 1 ;
    - a + NET a + USE SIGNAL
      + FIXED ( 0 0 ) N ;
END PINS
"""


def path(start, end, slack, *, status="ok", check_type="setup", consistent=True):
    return {
        "status": status,
        "check_type": check_type,
        "engine_check_role": check_type,
        "startpoint": start if status == "ok" else None,
        "endpoint": end if status == "ok" else None,
        "slack_ns": slack,
        "consistent_with_aggregate": consistent,
        "reason": None if status == "ok" else "engine introspection failed",
    }


def corner_entry(corner, *, start, end, slack, outputs, deck="sha256:deck"):
    hold = path("g_slice_0__u_slice___19_/CLK", "g_slice_0__u_slice___19_/D", 0.08,
                check_type="hold")
    return {
        "corner": corner,
        "timing_status": "constrained",
        "worst_slack_ns": slack,
        "total_negative_slack_ns": 0.0,
        "setup_violation_count": 0,
        "worst_hold_slack_ns": 0.08,
        "hold_violation_count": 0,
        "spef_annotation": {"annotation_complete": True},
        "deck": {"name": f"sky130_fd_sc_hd__{corner}", "content_hash": deck, "released": False},
        "worst_setup_path": path(start, end, slack),
        "worst_hold_path": hold,
        "port_paths": {
            port: {
                "direction": "output",
                "setup": path(src, port, port_slack, consistent=None),
                "hold": path(None, None, None, status="no_paths", check_type="hold",
                             consistent=None),
            }
            for port, (src, port_slack) in outputs.items()
        },
    }


def outputs_for(pins, src="w_in[1]", slack=17.0):
    return {port: (src, slack) for port in S.report_ports_list(pins)}


def response(entries, *, false_path_from=None, status="ok"):
    doc = {
        "schema_version": 1,
        "status": status,
        "engine": "openroad",
        "engine_version": "openroad-test",
        "hdl_toplevel": S.TOP_MODULE,
        "provenance": {
            "pdk": {"name": S.PDK_VARIANT, "version": "open_pdks test"},
            "klt_version": "klt test",
        },
        "corners": entries,
    }
    if false_path_from is not None:
        doc["false_path_from"] = list(false_path_from)
    return doc


class BelToTrack(unittest.TestCase):
    def setUp(self):
        self.pins = [
            "w_in[0]",
            "g_slice_1__u_slice___14_/X",
            "u_sm___117_/A2",
            "s_out[3]",
        ]
        self.check = {
            "path_type": "max",
            "target_clock": "clk",
            "slack": 12e-9,
            "startpoint": self.pins[0],
            "endpoint": self.pins[-1],
            "source_path": [
                {"pin": pin, "arrival": value}
                for pin, value in zip(self.pins, (0, 2e-9, 3e-9, 8e-9))
            ],
        }

    def test_subtract_on_lowest_slack_check_only(self):
        other = copy.deepcopy(self.check)
        other["slack"] = 15e-9
        other["source_path"][1]["arrival"] = 7e-9
        row = J.segment_result({"checks": [other, self.check]})
        self.assertEqual(row["bel_arrival_s"], 2e-9)
        self.assertEqual(row["track_arrival_s"], 8e-9)
        self.assertAlmostEqual(row["delay_ns"], 6.0)

    def test_empty_report_is_distinct_from_malformed_report(self):
        self.assertEqual(
            J.segment_result({"checks": []}), {"status": "no qualifying timed path"}
        )
        for report in ({}, {"checks": None}):
            with self.subTest(report=report), self.assertRaises(TypeError):
                J.segment_result(report)

    def test_require_ordered_pins_at_track_endpoint(self):
        path = self.check["source_path"]
        for bad in (
            path[:1] + path[2:],
            [path[i] for i in (0, 2, 1, 3)],
            path + path[:1],
        ):
            with self.subTest(path=bad), self.assertRaises(ValueError):
                J.segment_result({"checks": [dict(self.check, source_path=bad)]})

    def test_require_constrained_max_path_and_finite_arrivals(self):
        for update in (
            {"slack": None},
            {"path_type": "min"},
            {"target_clock": None},
            {"endpoint": "e_out[1]"},
        ):
            with self.subTest(update=update), self.assertRaises(ValueError):
                J.segment_result({"checks": [dict(self.check, **update)]})
        self.check["source_path"][1]["arrival"] = float("nan")
        with self.assertRaises(ValueError):
            J.segment_result({"checks": [self.check]})

    def test_empty_pilot_preserves_result_and_stops_before_other_corners(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            (out / J.PILOT).mkdir()
            deck = out / "test.lib"
            deck.touch()
            manifest = {
                "shipped": {},
                "liberty": {deck.name: S.sha256_of(deck)},
                "bel_to_track": {
                    "files": {},
                    "liberty_paths": {"other": str(deck), J.PILOT: str(deck)},
                },
            }
            empty = {"status": "no qualifying timed path"}
            with (
                patch.object(J, "OUT", out),
                patch.object(J, "LOG", out / "sta.log"),
                patch.object(J, "measure_corner", return_value=empty) as measure,
                self.assertRaisesRegex(ValueError, "nominal pilot"),
            ):
                J.run_bel_to_track(manifest)
            measure.assert_called_once_with(J.PILOT, str(deck), {})
            self.assertEqual(J.load_json(out / J.PILOT / "result.json"), empty)


class DefScan(unittest.TestCase):
    def setUp(self):
        self.pins = S.def_pins(MINIMAL_DEF)

    def test_multi_line_records_and_escaped_names(self):
        self.assertEqual(self.pins, {
            "VGND": "INOUT", "cfg[10]": "INPUT", "cfg[2]": "INPUT",
            "w_in[1]": "INPUT", "e_out[0]": "OUTPUT",
        })

    def test_bus_bits_are_numeric_not_lexicographic(self):
        self.assertEqual(S.exclusion_list(self.pins), ["cfg[2]", "cfg[10]"])
        self.assertEqual(S.report_ports_list(self.pins), ["e_out[0]"])

    def test_record_without_direction_is_an_error(self):
        with self.assertRaises(ValueError):
            S.def_pins(NO_DIRECTION_DEF)

    def test_committed_def_pins(self):
        pins = S.def_pins(COMMITTED_DEF.read_text(encoding="utf-8"))
        self.assertEqual(len(pins), 193)
        counts = {}
        for direction in pins.values():
            counts[direction] = counts.get(direction, 0) + 1
        self.assertEqual(counts, {"INPUT": 175, "OUTPUT": 16, "INOUT": 2})
        exclusion = S.exclusion_list(pins)
        self.assertEqual(len(exclusion), 158)
        self.assertEqual((exclusion[0], exclusion[-1]), ("cfg[0]", "cfg[157]"))
        self.assertEqual(exclusion[2:4], ["cfg[2]", "cfg[3]"])
        self.assertEqual(S.report_ports_list(pins), [
            f"{d}_out[{i}]" for d in "ensw" for i in range(4)
        ])


class Requests(unittest.TestCase):
    def setUp(self):
        self.pins = S.def_pins(COMMITTED_DEF.read_text(encoding="utf-8"))
        self.requests = S.build_requests(self.pins)

    def test_differ_only_in_false_path_from(self):
        plain, excluded = copy.deepcopy(self.requests["unexcluded"]), self.requests["cfg-excluded"]
        self.assertEqual(excluded["constraints"].pop("false_path_from"), S.exclusion_list(self.pins))
        self.assertEqual(plain, excluded)

    def test_shape(self):
        request = self.requests["cfg-excluded"]
        self.assertEqual(request["schema"], "klt.sta.request/1")
        self.assertEqual(request["def"], S.DEF_NAME)
        self.assertEqual(request["spef"], S.SPEF_NAME)
        self.assertEqual(request["pdk"], {"cell_library": "sky130_fd_sc_hd", "corners": list(S.CORNERS)})
        self.assertEqual(len(request["pdk"]["corners"]), 18)
        self.assertEqual(request["constraints"]["clock_period_ns"], 20)
        self.assertEqual(request["constraints"]["input_delay_ns"], 0)
        self.assertEqual(request["constraints"]["output_delay_ns"], 0)
        self.assertEqual(len(request["constraints"]["report_ports"]), 16)

    def test_corners_are_the_committed_envelope_corners(self):
        envelope = json.loads((REPO / S.COMMITTED_ENVELOPE).read_text(encoding="utf-8"))
        self.assertEqual(list(S.CORNERS), [c["corner"] for c in envelope["corners"]])


class PathKinds(unittest.TestCase):
    def setUp(self):
        self.pins = S.def_pins(COMMITTED_DEF.read_text(encoding="utf-8"))

    def test_startpoints(self):
        k = lambda name: S.startpoint_kind(name, self.pins)  # noqa: E731
        self.assertEqual(k("cfg[5]"), "cfg-input")
        self.assertEqual(k("cfg[157]"), "cfg-input")
        self.assertEqual(k("w_in[2]"), "track-input")
        self.assertEqual(k("e_in[0]"), "track-input")
        self.assertEqual(k("clk"), "clock-input")
        self.assertEqual(k("g_slice_0__u_slice___19_/CLK"), "register")
        self.assertEqual(k("u_sm___001_/A"), "other")
        self.assertEqual(k(None), None)

    def test_endpoints(self):
        k = lambda name: S.endpoint_kind(name, self.pins)  # noqa: E731
        self.assertEqual(k("e_out[1]"), "track-output")
        self.assertEqual(k("w_out[3]"), "track-output")
        self.assertEqual(k("g_slice_0__u_slice___19_/D"), "register-D")
        self.assertEqual(k("g_slice_0__u_slice___19_/RESET_B"), "register-control")
        self.assertEqual(k("cfg[3]"), "other")
        self.assertEqual(k(None), None)

    def test_boundary_delay_only_for_track_in_to_out(self):
        def rec(start, end, slack):
            return S.path_record(
                {"worst_setup_path": path(start, end, slack)}, "worst_setup_path", self.pins)

        datapath = rec("w_in[1]", "e_out[2]", 17.3558)
        self.assertTrue(S.is_datapath(datapath))
        self.assertEqual(S.boundary_delay_ns(datapath), round(20 - 17.3558, 5))
        self.assertIsNone(S.boundary_delay_ns(rec("cfg[7]", "e_out[2]", -4.68)))
        self.assertIsNone(S.boundary_delay_ns(rec("w_in[1]", "g_slice_0__u_slice___19_/D", 12.0)))
        self.assertIsNone(S.boundary_delay_ns(rec("g_slice_0__u_slice___19_/CLK", "e_out[0]", 18.0)))
        self.assertIsNone(S.boundary_delay_ns(rec(None, None, None)))


def fixture(pins, *, unexcluded_start="cfg[7]", excluded_start="w_in[1]"):
    outputs = outputs_for(pins)
    entries = lambda start: [  # noqa: E731
        corner_entry(corner, start=start, end="e_out[1]", slack=-4.0 if corner == "ss_n40C_1v28" else 17.0,
                     outputs=outputs)
        for corner in S.CORNERS
    ]
    return (response(entries(unexcluded_start)),
            response(entries(excluded_start), false_path_from=S.exclusion_list(pins)))


class GateAndSummary(unittest.TestCase):
    def setUp(self):
        self.pins = S.def_pins(COMMITTED_DEF.read_text(encoding="utf-8"))

    def test_gate_passes_the_fixture(self):
        self.assertEqual(S.gate(*fixture(self.pins), self.pins), [])

    def test_gate_rejects_each_defect(self):
        def mutate(fn):
            plain, excluded = fixture(self.pins)
            fn(plain, excluded)
            return S.gate(plain, excluded, self.pins)

        self.assertTrue(mutate(lambda p, e: p.update(status="error")))
        self.assertTrue(mutate(lambda p, e: e["corners"].pop()))
        self.assertTrue(mutate(lambda p, e: e["corners"][3].update(timing_status="unconstrained")))
        self.assertTrue(mutate(lambda p, e: p["corners"][0]["spef_annotation"].update(
            annotation_complete=False)))
        self.assertTrue(mutate(lambda p, e: e["corners"][5]["worst_setup_path"].update(
            status="unavailable")))
        self.assertTrue(mutate(lambda p, e: p["corners"][2]["worst_hold_path"].update(
            consistent_with_aggregate=False)))
        self.assertTrue(mutate(lambda p, e: e.pop("false_path_from")))
        self.assertTrue(mutate(lambda p, e: e["false_path_from"].pop()))
        self.assertTrue(mutate(lambda p, e: p.update(false_path_from=S.exclusion_list(self.pins))))
        self.assertTrue(mutate(lambda p, e: e["corners"][1]["port_paths"].pop("w_out[3]")))
        self.assertTrue(mutate(lambda p, e: e["corners"][0]["deck"].update(content_hash="sha256:other")))

    def test_summary_attributes_the_binding_path(self):
        plain, excluded = fixture(self.pins)
        summary = S.summarize(plain, excluded, self.pins)
        self.assertEqual([c["corner"] for c in summary["corners"]], list(S.CORNERS))
        self.assertEqual(summary["binding_startpoint_tally"], {
            "unexcluded": {"cfg-input": 18}, "cfg_excluded": {"track-input": 18},
        })
        slow = next(c for c in summary["corners"] if c["corner"] == "ss_n40C_1v28")
        self.assertFalse(slow["unexcluded"]["binding_is_datapath"])
        self.assertIsNone(slow["unexcluded"]["binding_delay_ns"])
        self.assertTrue(slow["cfg_excluded"]["binding_is_datapath"])
        self.assertEqual(slow["cfg_excluded"]["binding_delay_ns"], 24.0)
        self.assertEqual(slow["cfg_excluded"]["setup_violation_count"], 0)
        self.assertEqual(len(slow["track_in_to_out"]["per_output"]), 16)
        self.assertEqual(slow["track_in_to_out"]["worst"]["delay_ns"], 3.0)
        self.assertEqual(slow["track_in_to_out"]["worst"]["startpoint"], "w_in[1]")

    def test_table_rows_name_both_startpoints(self):
        table = S.markdown_table(S.summarize(*fixture(self.pins), self.pins))
        self.assertIn("`cfg[7]` -> `e_out[1]`", table)
        self.assertIn("`w_in[1]` -> `e_out[1]`", table)
        self.assertEqual(len(table.splitlines()), 2 + len(S.CORNERS))

    def test_deck_hash_comparison(self):
        plain, excluded = fixture(self.pins)
        committed = {"corners": [{"corner": c, "deck": {"content_hash": "sha256:deck"}}
                                 for c in S.CORNERS]}
        self.assertTrue(S.deck_hash_comparison({"a": plain, "b": excluded}, committed)["all_match"])
        committed["corners"][0]["deck"]["content_hash"] = "sha256:old"
        result = S.deck_hash_comparison({"a": plain, "b": excluded}, committed)
        self.assertFalse(result["all_match"])
        self.assertEqual(result["per_corner"][S.CORNERS[0]], {"a": False, "b": False})


def synthetic_job_dir(root: Path, pins, *, break_request=False):
    """A collected build/sta in the shape the shard leaves: the two requests
    as sent and the two responses. The gate()/summarize() tests above hand
    the fixture straight to those functions; this is the only path through
    summarize_command(), which indexes by the RUNS keys and writes."""
    job_dir = root / "build" / "sta"
    job_dir.mkdir(parents=True)
    plain, excluded = fixture(pins)
    responses = {"unexcluded": plain, "cfg-excluded": excluded}
    for run, _ in S.RUNS:
        request = copy.deepcopy(S.build_requests(pins)[run])
        if break_request and run == "cfg-excluded":
            request["constraints"]["clock_period_ns"] += 1
        S.write_json(job_dir / f"request-{run}.json", request)
        S.write_json(job_dir / f"{run}.json", responses[run])
    return job_dir


class SummarizeCommand(unittest.TestCase):
    """summarize_command() end to end: the phase that reads the collected
    job directory, checks the sent requests, gates, trims and writes."""

    def setUp(self):
        self.pins = S.def_pins(COMMITTED_DEF.read_text(encoding="utf-8"))
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_gates_trims_and_writes_both_runs_and_the_summary(self):
        job_dir = synthetic_job_dir(self.root, self.pins)
        out_dir = self.root / "evidence"
        self.assertEqual(S.summarize_command(job_dir, out_dir, REPO / S.COMMITTED_ENVELOPE), 0)
        summary = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["schema"], "sky130-fpga.sta-path-identity/1")
        self.assertEqual(summary["issue"], 117)
        self.assertEqual([c["corner"] for c in summary["corners"]], list(S.CORNERS))
        self.assertEqual(summary["binding_startpoint_tally"], {
            "unexcluded": {"cfg-input": 18}, "cfg_excluded": {"track-input": 18},
        })
        self.assertEqual(sorted(p.name for p in out_dir.iterdir()),
                         ["cfg-excluded.sta.json", "summary.json", "unexcluded.sta.json"])
        for run, _ in S.RUNS:
            trimmed = json.loads((out_dir / f"{run}.sta.json").read_text(encoding="utf-8"))
            self.assertEqual(trimmed["layout_def_sha256"], S.sha256_of(COMMITTED_DEF))
            self.assertEqual(trimmed["spef_sha256"], S.sha256_of(REPO / S.TIMING_DIR / S.SPEF_NAME))
        excluded = json.loads((out_dir / "cfg-excluded.sta.json").read_text(encoding="utf-8"))
        self.assertEqual(excluded["false_path_from"], S.exclusion_list(self.pins))

    def test_refuses_a_sent_request_that_is_not_what_the_harness_builds(self):
        job_dir = synthetic_job_dir(self.root, self.pins, break_request=True)
        out_dir = self.root / "evidence"
        with self.assertRaises(SystemExit):
            S.summarize_command(job_dir, out_dir, REPO / S.COMMITTED_ENVELOPE)
        self.assertFalse(out_dir.exists())

    def test_gate_failure_writes_nothing(self):
        job_dir = synthetic_job_dir(self.root, self.pins)
        response = json.loads((job_dir / "cfg-excluded.json").read_text(encoding="utf-8"))
        response["corners"][0]["worst_setup_path"]["status"] = "unavailable"
        S.write_json(job_dir / "cfg-excluded.json", response)
        out_dir = self.root / "evidence"
        self.assertEqual(S.summarize_command(job_dir, out_dir, REPO / S.COMMITTED_ENVELOPE), 1)
        self.assertFalse(out_dir.exists())

    def test_missing_response_is_a_usage_error(self):
        job_dir = synthetic_job_dir(self.root, self.pins)
        (job_dir / "cfg-excluded.json").unlink()
        with self.assertRaises(SystemExit):
            S.summarize_command(job_dir, self.root / "evidence", REPO / S.COMMITTED_ENVELOPE)


class CommittedEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.summary = json.loads((EVIDENCE / "summary.json").read_text(encoding="utf-8"))
        cls.responses = {
            run: json.loads((EVIDENCE / f"{run}.sta.json").read_text(encoding="utf-8"))
            for run in ("unexcluded", "cfg-excluded")
        }
        cls.pins = S.def_pins(COMMITTED_DEF.read_text(encoding="utf-8"))

    def test_summary_covers_all_18_corners_with_every_cfg_bit_excluded(self):
        self.assertEqual(self.summary["schema"], "sky130-fpga.sta-path-identity/1")
        self.assertEqual(self.summary["issue"], 117)
        self.assertEqual([c["corner"] for c in self.summary["corners"]], list(S.CORNERS))
        excluded = self.summary["excluded_inputs"]
        self.assertEqual((excluded["count"], excluded["first"], excluded["last"]), (158, "cfg[0]", "cfg[157]"))
        self.assertNotIn("cfg-input", self.summary["binding_startpoint_tally"]["cfg_excluded"])

    def test_requests_are_what_the_harness_builds(self):
        self.assertEqual(self.summary["requests"], S.build_requests(self.pins))

    def test_deck_is_byte_identical_to_the_committed_envelope_deck(self):
        self.assertTrue(self.summary["deck_hash_comparison"]["all_match"])

    def test_responses_pass_the_gate_and_carry_the_exclusion(self):
        self.assertEqual(S.gate(self.responses["unexcluded"], self.responses["cfg-excluded"], self.pins), [])
        self.assertNotIn("false_path_from", self.responses["unexcluded"])
        self.assertEqual(self.responses["cfg-excluded"]["false_path_from"], S.exclusion_list(self.pins))
        for response in self.responses.values():
            self.assertEqual(response["provenance"]["pdk"]["name"], "sky130A")
            self.assertEqual(response["layout_def_sha256"], S.sha256_of(COMMITTED_DEF))
            self.assertEqual(response["spef_sha256"],
                             S.sha256_of(REPO / S.TIMING_DIR / S.SPEF_NAME))

    def test_summary_regenerates_from_the_committed_responses(self):
        again = S.summarize(self.responses["unexcluded"], self.responses["cfg-excluded"], self.pins)
        self.assertEqual(again["corners"], self.summary["corners"])
        self.assertEqual(again["binding_startpoint_tally"], self.summary["binding_startpoint_tally"])

    def test_record_table_is_the_generated_one(self):
        records = sorted((REPO / S.TIMING_DIR / "records").glob("*.md"))
        rows = S.markdown_table(self.summary).splitlines()[2:]
        self.assertEqual(len(rows), 18)
        carrying = [r for r in records
                    if all(row in r.read_text(encoding="utf-8") for row in rows)]
        self.assertEqual(len(carrying), 1, "exactly one record must carry the per-corner table "
                                           "summary.json regenerates")
        self.assertEqual(self.summary["harness"], "flow/sta_path_identity.py")
        self.assertTrue((REPO / self.summary["harness"]).is_file())
        self.assertTrue((REPO / self.summary["job"]).is_file())


if __name__ == "__main__":
    unittest.main()
