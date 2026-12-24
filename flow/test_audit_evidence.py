#!/usr/bin/env python3
"""Unit tests for flow/audit_evidence.py: supersession-graph validation
(issue #150) and report PDK pins incl. nested layout reports (issue #149).
stdlib only, temp trees; no committed record is touched.

    python3 -I flow/test_audit_evidence.py
"""
import hashlib
import io
import json
import shutil
import tempfile
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _modload import load_module as _load  # noqa: E402

A = _load("audit_evidence", REPO / "flow" / "audit_evidence.py")

PDK = "test-pdk"
DATA = b"current contents\n"
GOOD = "sha256:" + hashlib.sha256(DATA).hexdigest()
STALE = "sha256:" + "0" * 64


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        (self.tmp / "h.sh").write_text("#!/bin/sh\n")
        (self.tmp / "in.txt").write_bytes(DATA)
        (self.tmp / "measurements/m/records").mkdir(parents=True)

    def rec(self, fname, rid, supersedes=None, h=GOOD, **extra):
        meta = {"harness": "h.sh",
                "provenance": {"pdk": {"version": PDK},
                               "inputs": [{"path": "in.txt", "content_hash": h}]}}
        if rid is not None:
            meta["record_id"] = rid
        if supersedes is not None:
            meta["supersedes"] = supersedes
        meta.update(extra)
        (self.tmp / "measurements/m/records" / fname).write_text(
            f"<!-- record-meta {json.dumps(meta)} -->\n")

    def run_audit(self):
        a = A.Audit(self.tmp, PDK)
        with redirect_stdout(io.StringIO()):
            a.audit_records()
        return a

    def fails(self, a, needle):
        self.assertTrue(any(needle in f for f in a.failures), a.failures)

    def test_valid_chain_tolerates_old_mismatch(self):
        self.rec("a.md", "A", h=STALE)
        self.rec("b.md", "B", supersedes="A")
        a = self.run_audit()
        self.assertEqual(a.failures, [])
        self.assertEqual(a.superseded_by, {"A": "B"})

    def test_valid_chain_list_form_and_three_deep(self):
        self.rec("a.md", "A", h=STALE)
        self.rec("b.md", "B", supersedes=["A"], h=STALE)
        self.rec("c.md", "C", supersedes=["B"])
        self.assertEqual(self.run_audit().failures, [])

    def test_stale_current_successor_still_fails(self):
        self.rec("a.md", "A", h=STALE)
        self.rec("b.md", "B", supersedes="A", h=STALE)
        a = self.run_audit()
        self.assertEqual(len(a.failures), 1)
        self.fails(a, "B: in.txt no longer hashes")

    def test_self_supersession(self):
        self.rec("a.md", "A", supersedes="A", h=STALE)
        a = self.run_audit()
        self.fails(a, "supersedes itself")
        self.fails(a, "A: in.txt no longer hashes")

    def test_two_cycle(self):
        self.rec("a.md", "A", supersedes="B", h=STALE)
        self.rec("b.md", "B", supersedes="A", h=STALE)
        a = self.run_audit()
        self.fails(a, "supersession cycle")
        self.fails(a, "A: in.txt no longer hashes")
        self.fails(a, "B: in.txt no longer hashes")
        self.assertEqual(a.superseded_by, {})

    def test_duplicate_identity(self):
        self.rec("a.md", "A", h=STALE)
        self.rec("a2.md", "A")
        self.rec("b.md", "B", supersedes="A")
        a = self.run_audit()
        self.fails(a, "duplicate record_id 'A'")
        self.fails(a, "A: in.txt no longer hashes")

    def test_unknown_target(self):
        self.rec("a.md", "A", supersedes="ghost", h=STALE)
        a = self.run_audit()
        self.fails(a, "unknown record_id 'ghost'")
        self.fails(a, "A: in.txt no longer hashes")

    def test_missing_identity(self):
        self.rec("a.md", None, supersedes="X")
        self.fails(self.run_audit(), "missing or invalid record_id")

    def test_conflicting_successors_rejected_deterministically(self):
        self.rec("a.md", "A", h=STALE)
        self.rec("b.md", "B", supersedes="A")
        self.rec("c.md", "C", supersedes="A")
        a = self.run_audit()
        self.fails(a, "conflicting supersession of 'A': declared by B, C")
        self.fails(a, "A: in.txt no longer hashes")

    def test_chain_into_cycle_not_exempt(self):
        self.rec("a.md", "A", h=STALE)
        self.rec("b.md", "B", supersedes=["A", "C"], h=STALE)
        self.rec("c.md", "C", supersedes="B", h=STALE)
        a = self.run_audit()
        self.assertNotIn("A", a.superseded_by)
        self.fails(a, "A: in.txt no longer hashes")

    def test_allowed_drift_preserved(self):
        self.rec("a.md", "20260909-225431-86f71d2", h=STALE)
        (self.tmp / "in.txt").write_bytes(DATA)
        orig = dict(A.ALLOWED_INPUT_DRIFT)
        A.ALLOWED_INPUT_DRIFT[("20260909-225431-86f71d2", "in.txt")] = "reviewed"
        self.addCleanup(lambda: (A.ALLOWED_INPUT_DRIFT.clear(), A.ALLOWED_INPUT_DRIFT.update(orig)))
        self.assertEqual(self.run_audit().failures, [])

    def test_digest_scoped_drift_allows_only_reviewed_bytes(self):
        self.rec("a.md", "A", h=STALE)
        orig = dict(A.ALLOWED_INPUT_DRIFT)
        self.addCleanup(lambda: (A.ALLOWED_INPUT_DRIFT.clear(), A.ALLOWED_INPUT_DRIFT.update(orig)))
        A.ALLOWED_INPUT_DRIFT[("A", "in.txt")] = {"reviewed_hash": GOOD, "reason": "reviewed"}
        self.assertEqual(self.run_audit().failures, [])
        (self.tmp / "in.txt").write_bytes(b"a later, unreviewed edit\n")
        self.fails(self.run_audit(), "A: in.txt no longer hashes")


def run(files):
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        for rel, doc in files.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(json.dumps(doc))
        a = A.Audit(root, PIN_PDK)
        a.audit_report_pdk_pins()
        return a.failures


PIN_PDK = "abc123"


def prov(version):
    return {"provenance": {"pdk": {"name": "sky130", "version": version}}}


NULL = {"provenance": {"pdk": None}}


class ReportPins(unittest.TestCase):
    def test_top_level_match_passes(self):
        self.assertEqual(run({"layout/a.json": prov(PIN_PDK)}), [])

    def test_top_level_wrong_fails(self):
        f = run({"layout/a.json": prov("bad")})
        self.assertEqual(len(f), 1)
        self.assertIn("layout/a.json", f[0])

    def test_top_level_null_fails(self):
        self.assertEqual(len(run({"layout/a.json": NULL})), 1)

    def test_nested_match_passes(self):
        self.assertEqual(run({"layout/experimental/x.drc.json": prov(PIN_PDK)}), [])

    def test_nested_wrong_fails_with_path(self):
        f = run({"layout/experimental/x.drc.json": prov("bad")})
        self.assertEqual(len(f), 1)
        self.assertIn("layout/experimental/x.drc.json", f[0])

    def test_nested_null_fails_unless_listed(self):
        f = run({"layout/experimental/other.erc.json": NULL})
        self.assertEqual(len(f), 1)
        self.assertIn("layout/experimental/other.erc.json", f[0])
        self.assertEqual(run({"layout/experimental/logic_tile_routed.erc.json": NULL}), [])

    def test_deeper_nesting_reached(self):
        self.assertEqual(len(run({"layout/experimental/run-records/y.json": prov("bad")})), 1)


def decks(version, corner_hash):
    doc = prov(version)
    doc["corners"] = [{"corner": "tt_025C_1v80", "deck": {"content_hash": corner_hash}}]
    return doc


OTHER = "open_pdks fleet"


class AllowedPdkDrift(unittest.TestCase):
    """ALLOWED_PDK_DRIFT (issue #117): one named path may pin one named
    revision, and only while its decks hash-match the pinned-revision
    envelope the entry names."""

    def setUp(self):
        orig = dict(A.ALLOWED_PDK_DRIFT)
        self.addCleanup(lambda: (A.ALLOWED_PDK_DRIFT.clear(), A.ALLOWED_PDK_DRIFT.update(orig)))
        A.ALLOWED_PDK_DRIFT.clear()
        A.ALLOWED_PDK_DRIFT["measurements/m/plain.json"] = {"version": OTHER, "reason": "reviewed"}
        A.ALLOWED_PDK_DRIFT["measurements/m/decks.json"] = {
            "version": OTHER, "reason": "reviewed",
            "deck_hashes_from": "measurements/m/envelope.json"}

    def envelope(self):
        return {"corners": [{"corner": "tt_025C_1v80", "deck": {"content_hash": "sha256:pinned"}}]}

    def test_listed_path_at_listed_revision_passes(self):
        self.assertEqual(run({"measurements/m/plain.json": prov(OTHER)}), [])

    def test_same_path_at_a_third_revision_fails(self):
        self.assertEqual(len(run({"measurements/m/plain.json": prov("open_pdks third")})), 1)

    def test_other_path_at_the_listed_revision_fails(self):
        f = run({"measurements/m/other.json": prov(OTHER)})
        self.assertEqual(len(f), 1)
        self.assertIn("measurements/m/other.json", f[0])

    def test_decks_must_hash_match_the_named_envelope(self):
        files = {"measurements/m/envelope.json": self.envelope()}
        good = dict(files, **{"measurements/m/decks.json": decks(OTHER, "sha256:pinned")})
        self.assertEqual(run(good), [])
        bad = dict(files, **{"measurements/m/decks.json": decks(OTHER, "sha256:other")})
        self.assertEqual(len(run(bad)), 1)
        missing = {"measurements/m/decks.json": decks(OTHER, "sha256:pinned")}
        self.assertEqual(len(run(missing)), 1)

    def test_record_may_pin_the_listed_revision(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "h.sh").write_text("#!/bin/sh\n")
            (root / "measurements/m/records").mkdir(parents=True)
            meta = {"record_id": "R", "harness": "h.sh",
                    "provenance": {"pdk": {"version": OTHER}, "inputs": []}}
            (root / "measurements/m/records/r.md").write_text(
                f"<!-- record-meta {json.dumps(meta)} -->\n")
            A.ALLOWED_PDK_DRIFT["measurements/m/records/r.md"] = {"version": OTHER, "reason": "reviewed"}
            audit = A.Audit(root, PIN_PDK)
            with redirect_stdout(io.StringIO()):
                audit.audit_records()
            self.assertEqual(audit.failures, [])
            A.ALLOWED_PDK_DRIFT["measurements/m/records/r.md"]["version"] = "open_pdks third"
            audit = A.Audit(root, PIN_PDK)
            with redirect_stdout(io.StringIO()):
                audit.audit_records()
            self.assertEqual(len(audit.failures), 1)


if __name__ == "__main__":
    unittest.main()
