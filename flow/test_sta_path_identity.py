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

The BEL-to-track half (the native OpenSTA segment query, PR #461 and the
live Spot run): the shard's parser, then publish_command() over a synthetic
collected job directory (the gate and what it writes, every defect it
names), and the committed evidence under bel-to-track/: the job passes the
gate, every row is what the shard's parser yields from the committed raw
report, the `-to`-only control reproduces the #458 `s_out[3]` path, and the
record carries the generated table.

    python3 -I flow/test_sta_path_identity.py
"""
import copy
import json
import shutil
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
REFERENCE = EVIDENCE / "cfg-excluded.sta.json"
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


def segment_manifest(reference):
    """A staged manifest in the shape stage_bel_to_track writes, pinned to
    the #458 response: the PDK revision, DEF, SPEF and all 18 Liberty decks."""
    return {
        "issue": 117,
        "pdk": dict(reference["provenance"]["pdk"]),
        "inputs": {"layout/experimental/logic_tile_routed.def": reference["layout_def_sha256"]},
        "shipped": {
            S.DEF_NAME: reference["provenance"]["input"]["content_hash"],
            S.SPEF_NAME: reference["spef_sha256"],
        },
        "liberty": {f"sky130_fd_sc_hd__{c['corner']}.lib": c["deck"]["content_hash"]
                    for c in reference["corners"]},
        "bel_to_track": {"files": {}, "liberty_paths": {}},
    }


def segment_report(start, slack, bel, track):
    """An OpenSTA report_checks JSON: one constrained max path on the fixed
    route, with the two same-path arrivals in seconds."""
    return {"checks": [{
        "type": "output_delay", "path_group": "clk", "path_type": "max",
        "startpoint": start, "endpoint": J.TRACK_PORT, "source_clock": "clk",
        "target_clock": "clk", "slack": slack,
        "source_path": [
            {"pin": start, "arrival": 0.0},
            {"pin": J.BEL_PIN, "arrival": bel},
            {"pin": J.MATRIX_PIN, "arrival": bel},
            {"pin": "u_sm___117_/X", "arrival": (bel + track) / 2},
            {"pin": J.TRACK_PORT, "arrival": track},
        ],
    }]}


def segment_log(engine, *, excluded=158, diagnostic=False):
    return (
        f"OpenROAD {engine} \n[INFO ODB-0134] Finished DEF file: x.def\n"
        f"Selected {J.BEL_PIN} -> {J.MATRIX_PIN} -> {J.TRACK_PORT}; excluded {excluded} cfg inputs\n"
        "BEGIN read_spef\n" + ("[WARNING STA-xxxx] a diagnostic\n" if diagnostic else "")
        + "END read_spef\n"
    )


def synthetic_segment_job_dir(root: Path, *, engine="26Q4-1310-g98c6045c72"):
    """A collected build/sta in the shape the shard leaves after a
    BEL-to-track run: the manifest, environment.txt, sta.log and the 18
    corner directories, each result.json written by the shard's own parser
    from the raw report beside it. This is the only path through
    publish_command(), which gates and writes."""
    reference = json.loads(REFERENCE.read_text(encoding="utf-8"))
    job_dir = root / "build" / "sta"
    job_dir.mkdir(parents=True)
    S.write_json(job_dir / "manifest.json", segment_manifest(reference))
    (job_dir / "environment.txt").write_text(
        f"klt_version=klt 0.10.0\nopenroad_version={engine} \nrs_src_sha256=d1dc9596\n",
        encoding="utf-8")
    (job_dir / "sta.log").write_text("[sta] measuring\n", encoding="utf-8")
    for i, corner in enumerate(S.CORNERS):
        dest = job_dir / corner
        dest.mkdir()
        report = segment_report("w_in[0]", 17e-9 + i * 1e-9, 1e-9, 2e-9)
        S.write_json(dest / "bel-to-track.json", report)
        control = copy.deepcopy(report)
        control["checks"][0]["slack"] -= 1e-9
        S.write_json(dest / "endpoint.json", control)
        (dest / "annotation.txt").write_text("\n".join(S.ANNOTATION_COMPLETE) + "\n", encoding="utf-8")
        (dest / "openroad.log").write_text(segment_log(engine), encoding="utf-8")
        S.write_json(dest / "result.json", J.segment_result(report))
    return job_dir, reference


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


class PublishCommand(unittest.TestCase):
    """publish_command() end to end: the phase that reads a collected
    BEL-to-track job directory, gates it and writes the committed evidence."""

    ENGINE = "26Q4-1310-g98c6045c72"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def gate(self, job_dir, reference):
        environment = S.environment_map((job_dir / "environment.txt").read_text(encoding="utf-8"))
        return S.segment_gate(job_dir, read(job_dir / "manifest.json"), reference, environment, 158)

    def test_gates_and_writes_the_evidence(self):
        job_dir, _ = synthetic_segment_job_dir(self.root)
        shard_dir = self.root / "s00"
        shard_dir.mkdir()
        S.write_json(shard_dir / "run.json", {"exit_code": 0, "shard": "s00", "kind": "repo-script"})
        S.write_json(shard_dir / "status.json", {"state": "done", "job_id": "rs-test-s00"})
        out_dir = self.root / "evidence"
        self.assertEqual(S.publish_command(job_dir, out_dir, shard_dir, REFERENCE), 0)

        summary = read(out_dir / "summary.json")
        self.assertEqual(summary["schema"], S.SEGMENT_SCHEMA)
        self.assertEqual(summary["issue"], 117)
        self.assertEqual(summary["harness"], "flow/sta_path_identity.py")
        self.assertEqual([c["corner"] for c in summary["corners"]], list(S.CORNERS))
        self.assertTrue(all(c["status"] == "measured" for c in summary["corners"]))
        row = summary["corners"][0]
        self.assertEqual(row["route"], [J.BEL_PIN, J.MATRIX_PIN, J.TRACK_PORT])
        self.assertEqual((row["bel_arrival_s"], row["track_arrival_s"]), (1e-9, 2e-9))
        self.assertAlmostEqual(row["delay_ns"], 1.0)
        self.assertEqual(row["to_port_only"], {"startpoint": "w_in[0]", "slack_s": 16e-9, "delay_ns": 4.0})
        self.assertEqual(row["deck"]["content_hash"], read(job_dir / "manifest.json")["liberty"]["sky130_fd_sc_hd__ff_100C_1v65.lib"])
        self.assertEqual(summary["route"], {"bel_pin": J.BEL_PIN, "matrix_pin": J.MATRIX_PIN, "track_port": J.TRACK_PORT})
        self.assertEqual(summary["pilot_corner"], J.PILOT)
        self.assertEqual(summary["excluded_inputs"], {"prefix": "cfg", "count": 158, "first": "cfg[0]", "last": "cfg[157]"})
        provenance = summary["provenance"]
        self.assertEqual(provenance["openroad_version"], self.ENGINE)
        self.assertEqual(provenance["source_tarball_sha256"], "d1dc9596")
        self.assertEqual(provenance["spot"]["status.json"]["job_id"], "rs-test-s00")
        self.assertEqual(provenance["inputs"][0]["path"], "layout/experimental/logic_tile_routed.def")

        entries = sorted(out_dir.iterdir())
        self.assertEqual([p.name for p in entries if p.is_file()],
                         sorted([*S.JOB_FILES, *S.SHARD_FILES.values(), "summary.json"]))
        self.assertEqual(sorted(p.name for p in entries if p.is_dir()), sorted(S.CORNERS))
        for corner in S.CORNERS:
            self.assertEqual(sorted(p.name for p in (out_dir / corner).iterdir()), sorted(S.CORNER_FILES))
            self.assertEqual((out_dir / corner / "bel-to-track.json").read_bytes(),
                             (job_dir / corner / "bel-to-track.json").read_bytes())
        self.assertEqual(S.segment_table(summary).splitlines()[2].split("|")[2].strip(), "measured")

    def test_gate_rejects_each_defect(self):
        engine = self.ENGINE

        def edit_json(path, **update):
            doc = read(path)
            doc.update(update)
            S.write_json(path, doc)

        def result_tampered(job_dir):
            path = job_dir / "ss_n40C_1v44" / "result.json"
            edit_json(path, delay_ns=99.0)

        def raw_swapped(job_dir):
            S.write_json(job_dir / "ff_n40C_1v56" / "bel-to-track.json",
                         segment_report("w_in[0]", 17e-9, 1e-9, 3e-9))

        def annotation_incomplete(job_dir):
            (job_dir / "tt_100C_1v80" / "annotation.txt").write_text(
                "Found 1 unannotated drivers.\n", encoding="utf-8")

        def other_engine(job_dir):
            (job_dir / "ff_100C_1v95" / "openroad.log").write_text(
                segment_log("26Q3-1510-g6cb3f2b704"), encoding="utf-8")

        def reader_diagnostic(job_dir):
            (job_dir / "ff_n40C_1v76" / "openroad.log").write_text(
                segment_log(engine, diagnostic=True), encoding="utf-8")

        def fewer_exclusions(job_dir):
            (job_dir / "ss_100C_1v60" / "openroad.log").write_text(
                segment_log(engine, excluded=157), encoding="utf-8")

        def missing_file(job_dir):
            (job_dir / "ff_100C_1v65" / "endpoint.json").unlink()

        def missing_corner(job_dir):
            shutil.rmtree(job_dir / "ff_n40C_1v65")

        def pilot_not_measured(job_dir):
            empty = {"status": "no qualifying timed path"}
            S.write_json(job_dir / J.PILOT / "result.json", empty)
            S.write_json(job_dir / J.PILOT / "bel-to-track.json", {"checks": []})

        def no_engine_on_record(job_dir):
            (job_dir / "environment.txt").write_text("klt_version=klt 0.10.0\nrs_src_sha256=x\n", encoding="utf-8")

        def no_tarball_on_record(job_dir):
            (job_dir / "environment.txt").write_text(f"klt_version=klt\nopenroad_version={engine}\n", encoding="utf-8")

        def liberty_drifted(job_dir):
            path = job_dir / "manifest.json"
            doc = read(path)
            doc["liberty"]["sky130_fd_sc_hd__tt_025C_1v80.lib"] = "sha256:other"
            S.write_json(path, doc)

        def no_query(job_dir):
            path = job_dir / "manifest.json"
            doc = read(path)
            del doc["bel_to_track"]
            S.write_json(path, doc)

        for name, mutate, expected in (
            ("result", result_tampered, "ss_n40C_1v44: result.json is not what the raw report yields"),
            ("raw", raw_swapped, "ff_n40C_1v56: result.json is not what the raw report yields"),
            ("annotation", annotation_incomplete, "tt_100C_1v80: SPEF annotation is not complete"),
            ("engine", other_engine, f"ff_100C_1v95: engine log is not from OpenROAD {engine}"),
            ("reader", reader_diagnostic, "ff_n40C_1v76: SPEF read incomplete or reported a diagnostic"),
            ("excluded", fewer_exclusions, "ss_100C_1v60: engine log does not record"),
            ("file", missing_file, "ff_100C_1v65: no endpoint.json"),
            ("corner", missing_corner, "corners are ["),
            ("pilot", pilot_not_measured, f"{J.PILOT}: the nominal pilot has no qualifying timed path"),
            ("engine-record", no_engine_on_record, "environment.txt records no openroad_version"),
            ("tarball-record", no_tarball_on_record, "environment.txt records no rs_src_sha256"),
            ("liberty", liberty_drifted, "tt_025C_1v80: Liberty differs from #458"),
            ("query", no_query, "the manifest carries no bel_to_track query"),
        ):
            with self.subTest(defect=name):
                job_dir, reference = synthetic_segment_job_dir(self.root / name)
                mutate(job_dir)
                problems = self.gate(job_dir, reference)
                self.assertEqual(len(problems), 1, problems)
                self.assertIn(expected, problems[0])

    def test_a_non_pilot_corner_without_a_qualifying_path_is_recordable(self):
        job_dir, reference = synthetic_segment_job_dir(self.root)
        empty = {"status": "no qualifying timed path"}
        S.write_json(job_dir / "ss_n40C_1v76" / "result.json", empty)
        S.write_json(job_dir / "ss_n40C_1v76" / "bel-to-track.json", {"checks": []})
        self.assertEqual(self.gate(job_dir, reference), [])
        out_dir = self.root / "evidence"
        self.assertEqual(S.publish_command(job_dir, out_dir, None, REFERENCE), 0)
        summary = read(out_dir / "summary.json")
        row = summary["corners"][-1]
        self.assertEqual(row["status"], "no qualifying timed path")
        self.assertIsNone(row["delay_ns"])
        self.assertEqual(row["to_port_only"]["startpoint"], "w_in[0]")
        self.assertNotIn("spot", [p.name for p in out_dir.iterdir()])
        self.assertIn("`ss_n40C_1v76` | no qualifying timed path | n/a | n/a | n/a | n/a | n/a |",
                      S.segment_table(summary))

    def test_publishing_twice_over_the_same_tree_is_a_no_op(self):
        """The default --out-dir is the committed directory, so the documented
        command is re-run over the tree it just wrote (judge review, #481)."""
        job_dir, _ = synthetic_segment_job_dir(self.root)
        out_dir = self.root / "evidence"
        self.assertEqual(S.publish_command(job_dir, out_dir, None, REFERENCE), 0)
        before = {p.relative_to(out_dir): p.read_bytes() for p in out_dir.rglob("*") if p.is_file()}
        self.assertEqual(S.publish_command(job_dir, out_dir, None, REFERENCE), 0)
        after = {p.relative_to(out_dir): p.read_bytes() for p in out_dir.rglob("*") if p.is_file()}
        self.assertEqual(after, before)
        self.assertEqual(len(after), len(S.CORNERS) * len(S.CORNER_FILES) + len(S.JOB_FILES) + 1)

    def test_gate_failure_writes_nothing(self):
        job_dir, _ = synthetic_segment_job_dir(self.root)
        (job_dir / "ff_100C_1v95" / "annotation.txt").write_text("", encoding="utf-8")
        out_dir = self.root / "evidence"
        self.assertEqual(S.publish_command(job_dir, out_dir, None, REFERENCE), 1)
        self.assertFalse(out_dir.exists())

    def test_missing_manifest_or_shard_record_is_a_usage_error(self):
        job_dir, _ = synthetic_segment_job_dir(self.root)
        (job_dir / "manifest.json").unlink()
        with self.assertRaises(SystemExit):
            S.publish_command(job_dir, self.root / "evidence", None, REFERENCE)
        job_dir, _ = synthetic_segment_job_dir(self.root / "again")
        shard_dir = self.root / "s00"
        shard_dir.mkdir()
        S.write_json(shard_dir / "run.json", {"exit_code": 0})
        with self.assertRaises(SystemExit):
            S.publish_command(job_dir, self.root / "evidence", shard_dir, REFERENCE)
        self.assertFalse((self.root / "evidence").exists())


class CommittedSegmentEvidence(unittest.TestCase):
    """The committed bel-to-track/ evidence (issue #117): the collected Spot
    job passes the gate, covers all 18 corners on the fixed route with the
    same-path subtraction, times decks byte-identical to the committed
    envelope's, carries the engine and Spot provenance, and its `-to`-only
    control reproduces the #458 `s_out[3]` path at every corner."""

    @classmethod
    def setUpClass(cls):
        cls.dir = REPO / S.SEGMENT_EVIDENCE_DIR
        cls.summary = read(cls.dir / "summary.json")
        cls.reference = read(EVIDENCE / "cfg-excluded.sta.json")
        cls.environment = S.environment_map((cls.dir / "environment.txt").read_text(encoding="utf-8"))
        cls.pins = S.def_pins(COMMITTED_DEF.read_text(encoding="utf-8"))

    def test_committed_job_passes_the_gate(self):
        self.assertEqual(S.pin_problems(read(self.dir / "manifest.json"), self.reference), [])
        self.assertEqual(S.segment_gate(self.dir, read(self.dir / "manifest.json"), self.reference,
                                        self.environment, len(S.exclusion_list(self.pins))), [])

    def test_summary_covers_all_18_corners_on_the_fixed_route(self):
        self.assertEqual(self.summary["schema"], S.SEGMENT_SCHEMA)
        self.assertEqual(self.summary["issue"], 117)
        self.assertEqual(self.summary["design"], S.TOP_MODULE)
        self.assertEqual([c["corner"] for c in self.summary["corners"]], list(S.CORNERS))
        self.assertEqual(self.summary["route"], {"bel_pin": J.BEL_PIN, "matrix_pin": J.MATRIX_PIN, "track_port": J.TRACK_PORT})
        self.assertEqual(self.summary["pilot_corner"], J.PILOT)
        self.assertEqual(self.summary["clock_period_ns"], 20)
        self.assertEqual(self.summary["excluded_inputs"]["count"], 158)
        for c in self.summary["corners"]:
            self.assertEqual(c["status"], "measured", c["corner"])
            self.assertEqual(c["route"], [J.BEL_PIN, J.MATRIX_PIN, J.TRACK_PORT])
            self.assertAlmostEqual((c["track_arrival_s"] - c["bel_arrival_s"]) * 1e9, c["delay_ns"])
            self.assertLess(c["bel_arrival_s"], c["track_arrival_s"])

    def test_every_row_is_what_the_shard_parser_yields_from_the_committed_report(self):
        for c in self.summary["corners"]:
            again = J.segment_result(read(self.dir / c["corner"] / "bel-to-track.json"))
            again["route"] = list(again["route"])
            self.assertEqual(again, read(self.dir / c["corner"] / "result.json"), c["corner"])
            for key in ("startpoint", "slack_s", "bel_arrival_s", "track_arrival_s", "delay_ns", "status"):
                self.assertEqual(c[key], again[key], (c["corner"], key))

    def test_deck_is_byte_identical_to_the_committed_envelope_deck(self):
        envelope = read(REPO / S.COMMITTED_ENVELOPE)
        pinned = {c["corner"]: c["deck"]["content_hash"] for c in envelope["corners"]}
        for c in self.summary["corners"]:
            self.assertEqual(c["deck"]["content_hash"], pinned[c["corner"]], c["corner"])

    def test_to_port_only_control_reproduces_the_458_track_output_path(self):
        by_corner = {e["corner"]: e for e in self.reference["corners"]}
        for c in self.summary["corners"]:
            setup = by_corner[c["corner"]]["port_paths"][J.TRACK_PORT]["setup"]
            self.assertEqual(c["to_port_only"]["startpoint"], setup["startpoint"], c["corner"])
            self.assertAlmostEqual(c["to_port_only"]["delay_ns"], 20 - setup["slack_ns"], places=4)

    def test_engine_and_spot_provenance_are_recorded(self):
        provenance = self.summary["provenance"]
        self.assertEqual(provenance["pdk"], self.reference["provenance"]["pdk"])
        self.assertEqual(provenance["openroad_version"], "26Q4-1310-g98c6045c72")
        self.assertEqual(provenance["klt_version"], "klt 0.10.0")
        self.assertEqual(provenance["source_tarball_sha256"], self.environment["rs_src_sha256"])
        run, status = read(self.dir / "spot-run.json"), read(self.dir / "spot-status.json")
        self.assertEqual((run["exit_code"], run["retry_count"], run["kind"]), (0, 0, "repo-script"))
        self.assertEqual(run["input_sha256"]["source_tarball"], provenance["source_tarball_sha256"])
        self.assertEqual(status["state"], "done")
        self.assertEqual(status["job_id"], "rs-20261227T163135Z-s00")
        self.assertEqual((status["lifecycle"], status["instance_type"]), ("spot", "m6i.4xlarge"))
        for corner in S.CORNERS:
            self.assertIn(provenance["openroad_version"],
                          (self.dir / corner / "openroad.log").read_text(encoding="utf-8").splitlines()[0])

    def test_record_table_is_the_generated_one(self):
        records = sorted((REPO / S.TIMING_DIR / "records").glob("*.md"))
        rows = S.segment_table(self.summary).splitlines()[2:]
        self.assertEqual(len(rows), 18)
        carrying = [r for r in records
                    if all(row in r.read_text(encoding="utf-8") for row in rows)]
        self.assertEqual(len(carrying), 1, "exactly one record must carry the per-corner table "
                                           "summary.json regenerates")


if __name__ == "__main__":
    unittest.main()
