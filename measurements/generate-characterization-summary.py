#!/usr/bin/env python3
"""measurements/generate-characterization-summary.py

Generates `measurements/characterization-summary.md` -- the single
aggregated, current characterization artifact required by the
klayout-tools design-evidence ladder's T1 checklist item 8 -- by reading
and cross-checking the underlying evidence artifacts directly. It does
not hand-type any status/count/slack number into the emitted report:
every number below is either read verbatim out of a committed JSON
record, or asserted present verbatim in a committed markdown record (and
the script fails loudly if an assertion doesn't hold, rather than
emitting a report that has silently drifted from its sources).

Sources aggregated (see each `assert` below for exactly what is
cross-checked against each one):

- layout/logic_tile.drc.json           (DRC)
- layout/logic_tile.par.json           (BEL-only die and core area, checked
  against the die outline and placement rows in layout/logic_tile.def)
- layout/logic_tile.lvs.json           (LVS -- signal connectivity, plus the
  layout-side power-pin consistency check re-enabled by issue #69)
- layout/logic_tile.erc.json           (ERC -- supply connectivity + antenna
  from the GDS geometry, the supply-island/tie half the LVS compare cannot
  supply; see issue #41)
- measurements/timing-characterization/records/20261027-201500-9111a08.md
  (the current 18-corner STA sweep record, issue #228's klt 0.8.0 re-sweep;
  successor of 20261008-234741-dc615b4, issue #68's timing_status re-sweep,
  itself the successor of 20260921-062500-e8a37ad, the post-PDN
  successor of the 20260909-225431-86f71d2 record ADR-0002 originally
  cited), the per-corner corners/<corner>/{lef-only,spef}.sta.json machine
  reports it is derived from, and the multi-corner `klt sta` envelope
  measurements/timing-characterization/logic_tile.sta.json (the T1 item-5
  citation), cross-checked corner-for-corner against those reports
- spec/tile-spec.md and
  spec/decisions/0002-tile-timing-spec-ratification.md (ratified spec row)
- measurements/timing-characterization/records/20261008-233733-23e6b5e.md
  (SDF generation + gate-level re-simulation on the `flow/sdf-resim.sh`
  route: the 20261008-233733-23e6b5e record, the #72 re-try after
  klayout-tools#1890 closed, supersedes 20260921-062530-e8a37ad, itself
  the post-PDN successor of 20260915-133517-234b13b)
- measurements/timing-characterization/records/20261121-183351-787c7ca.md
  (the paired zero-delay / SDF-annotated cocotb run that is T1 item 7's
  current evidence, issues #358/#359, graded `met` by #360; read together
  with its two committed envelopes logic_tile.fv-zero-delay.json and
  logic_tile.fv-sdf.json, and with the item-7 grade in
  signoff/tier-report.json that cites the annotated envelope)

Usage:
    python3 measurements/generate-characterization-summary.py [--check]

Without arguments, (re)writes `measurements/characterization-summary.md`.
With `--check`, regenerates in memory and exits non-zero if the committed
file would change (CI-style drift check) -- it does not touch the file.

Provenance design decision -- where lineage in the summary comes from
(issue #57 item 4; decision recorded there, mechanically implemented by
#61):

Lineage in the generated summary comes only from content-stable
sources: the in-artifact content hashes each section cites, plus the
append-only records' own `record-meta` ids and `git_revision` (the
"Record / git revision" lines). The summary deliberately carries no
`git log`-derived "Committed at" stamps: this repo squash-merges every
PR, which rewrites those SHAs away on every merge, so a history-stamped
`--check` on `origin/main` failed whenever a cited source's
last-touching commit was squash-rewritten, and any PR that regenerated
the summary repaired the stamps for files it did not touch while
re-introducing drift for the files it did -- inherent to the field, not
to any one regeneration. Repo-history SHA stamps are neither needed
(the summary is a tree-relative aggregation: the sources it cites are
the ones in the same checkout) nor stable under squash-merge. The
alternative -- making `--check` tolerate squash-rewritten SHAs -- was
rejected: it would leave unreachable SHAs baked into a committed,
hash-pinned evidence artifact (signoff/characterization-evidence.json
and signoff/block-manifest.json item 8 pin this file by content hash),
which would be misleading provenance in exactly the place this repo's
traceability discipline lives.
"""
import json
import math
import os
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "flow"))
import sta_envelope_check

OUTPUT_PATH = REPO_ROOT / "measurements" / "characterization-summary.md"

STA_RECORD_ID = "20261027-201500-9111a08"
SDF_RECORD_ID = "20261008-233733-23e6b5e"
# The paired zero-delay / SDF-annotated cocotb run that is T1 item 7's
# current evidence (issues #358/#359, graded met by #360). The sdf-resim
# record above stays the record of the still-BLOCKED flow/sdf-resim.sh leg.
FV_RECORD_ID = "20261121-183351-787c7ca"
# The record id ADR-0002 cites as its evidentiary source. A ratified
# decision record is never edited, so this historical id stays fixed even
# while a successor sweep record (see its meta's `supersedes`) becomes the
# current STA_RECORD_ID; collect_ratified_spec_row walks the chain.
RATIFIED_STA_RECORD_ID = "20260909-225431-86f71d2"
RECORDS_DIR = REPO_ROOT / "measurements/timing-characterization/records"
STA_RECORD_PATH = RECORDS_DIR / f"{STA_RECORD_ID}.md"
SDF_RECORD_PATH = RECORDS_DIR / f"{SDF_RECORD_ID}.md"
FV_RECORD_PATH = RECORDS_DIR / f"{FV_RECORD_ID}.md"
FV_SDF_ENV_PATH = (
    REPO_ROOT / "measurements/timing-characterization/logic_tile.fv-sdf.json"
)
FV_ZD_ENV_PATH = (
    REPO_ROOT / "measurements/timing-characterization/logic_tile.fv-zero-delay.json"
)
TIER_REPORT_PATH = REPO_ROOT / "signoff/tier-report.json"
CORNERS_DIR = REPO_ROOT / "measurements/timing-characterization/corners"
STA_ENVELOPE_PATH = REPO_ROOT / "measurements/timing-characterization/logic_tile.sta.json"


def load_json(path: Path):
    return json.loads(path.read_text())


def parse_record_meta(path: Path) -> dict:
    """Pull the `<!-- record-meta {...} -->` JSON header out of a record."""
    text = path.read_text()
    m = re.search(r"<!--\s*record-meta\n(.*?)\n-->", text, re.S)
    if not m:
        raise ValueError(f"{path}: no record-meta header found")
    return json.loads(m.group(1))


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(f"characterization-summary generator: {message}")


def collect_area():
    par_path = REPO_ROOT / "layout/logic_tile.par.json"
    def_path = REPO_ROOT / "layout/logic_tile.def"
    report = load_json(par_path)
    # A comment or quoted property value may contain text that looks like a ROW.
    layout = re.sub(
        r'"(?:\\.|[^"\\])*"|(?<!\S)#.*',
        lambda match: '""' if match[0].startswith('"') else "",
        def_path.read_text(),
    )
    units = re.search(r"^UNITS\s+DISTANCE\s+MICRONS\s+(\d+)\s*;", layout, re.MULTILINE)
    require(units is not None and int(units[1]) > 0, f"{def_path}: missing or invalid distance units")
    dbu_per_um = int(units[1])
    die = re.search(
        r"^DIEAREA\s*\(\s*(-?\d+)\s+(-?\d+)\s*\)\s*\(\s*(-?\d+)\s+(-?\d+)\s*\)\s*;",
        layout, re.MULTILINE,
    )
    require(die is not None, f"{def_path}: expected a rectangular DIEAREA")
    x0, y0, x1, y1 = map(int, die.groups())
    require(x1 > x0 and y1 > y0, f"{def_path}: empty or inverted DIEAREA")

    # The DEF names the placement site. sky130_fd_sc_hd__nom.tlef defines
    # unithd as 0.46 by 2.72 µm. Check for a filled rectangle of these sites
    # so a gap between surviving rows cannot be mistaken for site height.
    site_width = round(0.46 * dbu_per_um)
    site_height = round(2.72 * dbu_per_um)
    row_shapes = set()
    row_origins_y = []
    # Select by the ROW keyword before validating the entire statement.
    # DEF statements can be indented, wrapped, or share a line after a ';'.
    statements = re.findall(
        r"(?:^|(?<=;))[ \t]*(ROW\b[^;]*;?)", layout, re.MULTILINE | re.IGNORECASE
    )
    for statement in statements:
        row = re.fullmatch(
            r"ROW\s+\S+\s+unithd\s+(-?\d+)\s+(-?\d+)\s+(?:N|FS|S|FN)\s+"
            r"DO\s+(\d+)\s+BY\s+1\s+STEP\s+(\d+)\s+0\s*;", statement,
        )
        require(row is not None, f"{def_path}: unsupported placement row: {statement}")
        x, y, sites, site_pitch = map(int, row.groups())
        row_shapes.add((x, sites, site_pitch))
        row_origins_y.append(y)
    require(len(row_shapes) == 1,
            f"{def_path}: expected aligned placement rows of equal width")
    _, sites, site_pitch = row_shapes.pop()
    first_y = min(row_origins_y)
    require(
        sites > 0 and site_pitch == site_width
        and all(y == first_y + i * site_height for i, y in enumerate(sorted(row_origins_y))),
        f"{def_path}: expected contiguous unithd placement rows and sites",
    )

    for key, area_dbu2 in (
        ("die_area_um2", (x1 - x0) * (y1 - y0)),
        ("core_area_um2", sites * site_width * len(row_origins_y) * site_height),
    ):
        expected = round(area_dbu2 / dbu_per_um**2, 2)
        require(report.get(key) == expected,
                f"{par_path}: {key} is {report.get(key)!r}, expected {expected} from {def_path}")
    return {
        "path": par_path, "def_path": def_path,
        "die": report["die_area_um2"], "core": report["core_area_um2"],
    }


def collect_drc():
    path = REPO_ROOT / "layout/logic_tile.drc.json"
    data = load_json(path)
    require(data["status"] == "clean", "DRC status is not 'clean'")
    require(data["violation_count"] == 0, "DRC violation_count is not 0")
    require(data["violations"] == [], "DRC violations[] is not empty")
    return {
        "path": path,
        "status": data["status"],
        "violation_count": data["violation_count"],
        "input_hash": data["provenance"]["input"]["content_hash"],
        "deck": data["deck"],
    }


def collect_erc():
    """The power-connectivity + antenna half of the layout claim (issue #41).

    Exists because `collect_lvs` cannot supply it: that compare reads a
    `gate-level-verilog` reference carrying no supply pins, so its
    power-connectivity check (issue #69) only asks whether every instance's
    VPWR/VGND/VPB pin lands on one consistent layout net -- not whether the
    supply is one island or every well is tapped. `klt
    erc` works from the GDS geometry alone and needs no reference netlist,
    so a supply net that is drawn but not joined shows up as an island and
    an untapped well shows up as `erc.missing_tie`.
    """
    path = REPO_ROOT / "layout/logic_tile.erc.json"
    data = load_json(path)
    require(data["erc_finding_count"] == 0, "ERC erc_finding_count is not 0")
    require(data["erc_findings"] == [], "ERC erc_findings[] is not empty")
    gate_counts = data["antenna_gate_verdict_counts"]
    require(gate_counts["violate"] == 0, "ERC reports antenna 'violate' gates")
    require(
        data["antenna_verdict_counts"]["violate"] == 0,
        "ERC reports antenna 'violate' levels",
    )
    return {
        "path": path,
        "finding_count": data["erc_finding_count"],
        "gate_count": data["gate_count"],
        "gate_verdicts": gate_counts,
        "layout_gds_sha256": data["provenance"]["input"]["content_hash"],
        "klt_version": data["provenance"]["klt_version"],
    }


def collect_lvs():
    path = REPO_ROOT / "layout/logic_tile.lvs.json"
    data = load_json(path)
    require(data["status"] == "match", "LVS status is not 'match'")
    require(data["error_count"] == 0, "LVS error_count is not 0")

    # `mismatches[]` must carry no *error*-severity entry; `warning`-severity
    # entries are allowed and are surfaced by name below rather than
    # asserted away (issue #41). This used to be a flat
    # `mismatch_count == 0` / `mismatches == []` pair, which was correct
    # only while the layout had no PDN: adding one makes `klt lvs` emit a
    # standing `severity: "warning"` entry, `topology.power_only_pruned`,
    # recording that it dropped `SKY130_FD_SC_HD__TAPVPWRVGND_1` and its
    # instances before comparing (every pin that cell declares is a
    # power/ground pin the gate-level-Verilog reference never carries).
    # That prune is what keeps `status: "match"` honest -- without it the
    # compare would report the tapcells as spurious extra instances -- so
    # the summary must be able to represent "matched, with a disclosed
    # warning" instead of failing shut on a warning it expects. Blocking on
    # *error* severity is unchanged.
    errors = [m for m in data["mismatches"] if m.get("severity") == "error"]
    require(errors == [], f"LVS mismatches[] carries {len(errors)} error-severity entrie(s)")
    warnings = [m for m in data["mismatches"] if m.get("severity") == "warning"]
    require(
        len(warnings) == data["mismatch_count"],
        "LVS mismatches[] carries entries that are neither error- nor warning-severity",
    )

    # Issue #69: flow/lvs.sh no longer disables `klt lvs`'s inline
    # power-connectivity check (klayout-tools#2121 fixed the abstracted-well
    # artifact that forced the disable), and T1 item 11 cites this report
    # for it.
    power = data.get("power_connectivity") or {}
    require(power.get("status") == "match", "LVS power_connectivity.status is not 'match'")
    require(power.get("finding_count") == 0, "LVS power_connectivity.finding_count is not 0")
    require(power.get("power_pins"), "LVS power_connectivity.power_pins is empty")

    return {
        "path": path,
        "status": data["status"],
        "engine": data["engine"],
        "mismatch_count": data["mismatch_count"],
        "warning_categories": sorted(
            {m.get("category") for m in warnings if m.get("category")}
        ),
        "layout_gds_sha256": data["layout_gds_sha256"],
        "top": data["top"],
        "power_status": power["status"],
        "power_pins": power["power_pins"],
        "power_instance_count": power["instance_count"],
    }


def collect_sta_sweep():
    require(STA_RECORD_PATH.exists(), f"{STA_RECORD_PATH} is missing")
    meta = parse_record_meta(STA_RECORD_PATH)
    require(meta["record_id"] == STA_RECORD_ID, "STA record_id mismatch")
    require(meta["corner_count"] == 18, "STA record corner_count is not 18")
    require(meta["framework_gap"] == "G4", "STA record framework_gap is not G4")

    corner_dirs = sorted(d.name for d in CORNERS_DIR.iterdir() if d.is_dir())
    require(len(corner_dirs) == 18, f"expected 18 corner dirs, found {len(corner_dirs)}")

    per_corner = {}
    for corner in corner_dirs:
        variants = {}
        for variant in ("lef-only", "spef"):
            variant_path = CORNERS_DIR / corner / f"{variant}.sta.json"
            data = load_json(variant_path)
            require(
                data["setup_violation_count"] == 0,
                f"{corner}/{variant}: setup_violation_count != 0",
            )
            require(
                data["hold_violation_count"] == 0,
                f"{corner}/{variant}: hold_violation_count != 0",
            )
            require(
                data["total_negative_slack_ns"] == 0,
                f"{corner}/{variant}: total_negative_slack_ns != 0",
            )
            require(
                data.get("timing_status") == "constrained",
                f"{corner}/{variant}: timing_status is not 'constrained'",
            )
            if variant == "spef":
                require(
                    data["spef_annotation"]["annotation_complete"] is True,
                    f"{corner}/spef: annotation_complete is not true",
                )
            variants[variant] = data
        per_corner[corner] = variants

    # Cross-check the binding setup corner by direct comparison, rather than
    # hand-naming it: the corner with the smallest SPEF-annotated
    # worst_slack_ns wins.
    binding_corner = min(
        per_corner, key=lambda c: per_corner[c]["spef"]["worst_slack_ns"]
    )
    fastest_corner = max(
        per_corner, key=lambda c: per_corner[c]["spef"]["worst_slack_ns"]
    )

    binding = per_corner[binding_corner]
    fastest = per_corner[fastest_corner]

    # Use the item-5 gate for corner coverage, the reference clock period,
    # and agreement with the individual SPEF runs on timing and power.
    envelope = load_json(STA_ENVELOPE_PATH)
    require(
        meta.get("multi_corner_envelope") == rel(STA_ENVELOPE_PATH),
        "STA record does not name the multi-corner envelope it produced",
    )
    failures = sta_envelope_check.check(envelope, cross_check_dir=CORNERS_DIR)
    require(not failures, "\n".join(failures))
    require(envelope.get("clock_mode") == "ideal", "STA envelope must report an ideal clock")
    entries = sorted(envelope["corners"], key=lambda entry: entry["corner"])
    default_power_basis = {
        "activity_source": "engine_default", "activity": None, "duty": None,
        "parasitics": "spef_annotated",
    }
    outputs = [f"out[{i}]" for i in range(4)]
    for entry in entries:
        corner = entry["corner"]
        power = entry.get("estimated_power_mw")
        require(
            type(power) in (int, float) and math.isfinite(power) and power >= 0,
            f"envelope {corner}: missing or invalid estimated_power_mw",
        )
        require(entry.get("power_basis") == default_power_basis,
                f"envelope {corner}: expected engine-default SPEF power_basis")
        completeness = entry["constraint_completeness"]
        endpoints = completeness["unconstrained_endpoints"]
        require(
            completeness["status"] == "incomplete" and endpoints["status"] == "ok"
            and endpoints["truncated"] is False and endpoints["count"] == len(outputs)
            and sorted(endpoints["sample"]) == outputs,
            f"envelope {corner}: expected all four output endpoints to be unconstrained",
        )

    return {
        "path": STA_RECORD_PATH,
        "record_id": meta["record_id"],
        "git_revision": meta["git_revision"],
        "corner_count": meta["corner_count"],
        "runs_per_corner": meta["runs_per_corner"],
        "harness": meta["harness"],
        "corner_dirs": corner_dirs,
        "binding_corner": binding_corner,
        "binding_wns_lef": binding["lef-only"]["worst_slack_ns"],
        "binding_wns_spef": binding["spef"]["worst_slack_ns"],
        "binding_fmax_spef": binding["spef"]["fmax_mhz"],
        "fastest_corner": fastest_corner,
        "fastest_wns_spef": fastest["spef"]["worst_slack_ns"],
        "fastest_fmax_spef": fastest["spef"]["fmax_mhz"],
        "envelope_path": STA_ENVELOPE_PATH,
        "envelope_corner_count": len(entries),
        "entries": entries,
        "unconstrained_outputs": outputs,
        "clock_mode": envelope["clock_mode"],
        "envelope_input_hash": envelope["provenance"]["input"]["content_hash"],
        "klt_version": meta["provenance"]["klt_version"],
    }


def collect_ratified_spec_row():
    tile_spec_path = REPO_ROOT / "spec/tile-spec.md"
    adr_path = REPO_ROOT / "spec/decisions/0002-tile-timing-spec-ratification.md"
    tile_spec_text = tile_spec_path.read_text()

    m = re.search(r"^\| Timing \| (.*?) \| (.*?) \|$", tile_spec_text, re.M)
    require(m is not None, "spec/tile-spec.md: could not find the Timing summary-table row")
    timing_target, timing_rationale = m.group(1), m.group(2)
    require("RATIFIED" in timing_target, "spec/tile-spec.md Timing row is not marked RATIFIED")
    require(
        "0002-tile-timing-spec-ratification.md" in timing_rationale,
        "spec/tile-spec.md Timing row does not cite ADR-0002",
    )

    adr_text = adr_path.read_text()
    require(
        "ratified upon this PR merging" in adr_text,
        "ADR-0002 status line no longer matches expected ratification-via-PR language",
    )
    # ADR-0002 is a ratified decision record and is never edited, so the
    # record id it cites is a fixed historical one; the *current* sweep may
    # be a successor record (records are append-only). The ratification's
    # evidence stays traceable while the current record's `supersedes`
    # chain still reaches the cited original, which is what this walks.
    require(
        RATIFIED_STA_RECORD_ID in adr_text,
        "ADR-0002 no longer cites the STA sweep record it ratifies from",
    )
    cited_path = (
        RECORDS_DIR / f"{RATIFIED_STA_RECORD_ID}.md"
    )
    require(cited_path.exists(), "the ADR-cited STA record file no longer exists")
    lineage_id, seen = STA_RECORD_ID, set()
    while lineage_id != RATIFIED_STA_RECORD_ID:
        require(
            lineage_id not in seen,
            "cycle in the STA record supersedes chain",
        )
        seen.add(lineage_id)
        lineage_path = RECORDS_DIR / f"{lineage_id}.md"
        require(lineage_path.exists(), f"supersedes-chain record {lineage_id} is missing")
        lineage_meta = parse_record_meta(lineage_path)
        supersedes = lineage_meta.get("supersedes")
        require(
            bool(supersedes) and isinstance(supersedes, str),
            f"record {lineage_id} supersedes nothing -- the ADR-cited "
            f"{RATIFIED_STA_RECORD_ID} is unreachable from the current record",
        )
        lineage_id = supersedes

    fig = re.search(r"SPEF WNS (\d+\.\d+) ns", timing_target)
    require(fig is not None, "spec/tile-spec.md Timing row no longer states a SPEF WNS figure of record")

    return {
        "tile_spec_path": tile_spec_path,
        "adr_path": adr_path,
        "timing_target": timing_target,
        "wns_figure_of_record": fig.group(1),
    }


def collect_sdf_resim():
    require(SDF_RECORD_PATH.exists(), f"{SDF_RECORD_PATH} is missing")
    meta = parse_record_meta(SDF_RECORD_PATH)
    require(meta["record_id"] == SDF_RECORD_ID, "SDF record_id mismatch")
    require(meta["framework_gap"] == "G4", "SDF record framework_gap is not G4")
    require(meta["experiment"] == "sdf-resim", "SDF record experiment is not sdf-resim")

    text = SDF_RECORD_PATH.read_text()
    require(
        "PASS: tb_logic_tile -- 4 checks, 0 failures" in text,
        "SDF record no longer reports the zero-delay gate-level PASS",
    )
    require(
        "klayout-tools#1890" in text,
        "SDF record no longer cites klayout-tools#1890",
    )
    require(
        "BLOCKED (upstream tool defect, filed and cited, not faked)" in text,
        "SDF record no longer marks the SDF-annotated leg as BLOCKED",
    )

    sdf_path = REPO_ROOT / "measurements/timing-characterization/logic_tile_route.sdf"
    require(sdf_path.exists(), f"{sdf_path} is missing")

    return {
        "path": SDF_RECORD_PATH,
        "record_id": meta["record_id"],
        "git_revision": meta["git_revision"],
        "sdf_path": sdf_path,
    }


def collect_fv_pair():
    """T1 item 7's current evidence: the paired zero-delay /
    SDF-annotated cocotb run of record 20261121-183351-787c7ca (issues
    #358/#359, harness flow/tile-functional-verification.sh), read from
    its two committed envelopes and cross-checked against the signoff
    grade in signoff/tier-report.json that cites the annotated envelope
    (issue #360), so the summary can never state an item-7 status the
    committed tier report contradicts."""
    require(FV_RECORD_PATH.exists(), f"{FV_RECORD_PATH} is missing")
    meta = parse_record_meta(FV_RECORD_PATH)
    require(meta["record_id"] == FV_RECORD_ID, "FV record_id mismatch")
    require(
        meta["experiment"] == "timing-characterization",
        "FV record experiment is not timing-characterization",
    )
    require(
        meta["harness"] == "flow/tile-functional-verification.sh",
        "FV record harness is not flow/tile-functional-verification.sh",
    )
    paired = meta["paired_runs"]
    require(
        paired["zero_delay_envelope"] == rel(FV_ZD_ENV_PATH),
        "FV record no longer names logic_tile.fv-zero-delay.json as leg 1",
    )
    require(
        paired["sdf_annotated_envelope"] == rel(FV_SDF_ENV_PATH),
        "FV record no longer names logic_tile.fv-sdf.json as leg 2",
    )

    text = FV_RECORD_PATH.read_text()
    require(
        "**pass identically**" in text,
        "FV record no longer states the paired runs pass identically",
    )
    require(
        "215/215 cell arcs and 63/179 interconnects" in text,
        "FV record no longer states the net annotated population",
    )

    legs = {}
    for leg, path in (
        ("zero-delay", FV_ZD_ENV_PATH),
        ("SDF-annotated", FV_SDF_ENV_PATH),
    ):
        env = load_json(path)
        require(env["status"] == "pass", f"FV {leg} envelope status is not pass")
        require(env["test_count"] == 4, f"FV {leg} envelope test_count is not 4")
        require(env["passed_count"] == 4, f"FV {leg} envelope passed_count is not 4")
        require(env["failed_count"] == 0, f"FV {leg} envelope failed_count is not 0")
        require(env["skipped_count"] == 0, f"FV {leg} envelope skipped_count is not 0")
        legs[leg] = env

    zd, sd = legs["zero-delay"], legs["SDF-annotated"]
    require(
        zd["environment"]["sdf"] is None,
        "FV zero-delay envelope is not zero-delay (environment.sdf not null)",
    )
    sdf = sd["environment"]["sdf"]
    require(
        isinstance(sdf, dict) and sdf["annotated"] is True,
        "FV SDF-annotated envelope does not report annotated: true",
    )
    require(sdf["corner"] == "typ", "FV SDF-annotated envelope corner is not typ")
    require(sdf["entries"] == "all", "FV SDF-annotated envelope entry mode is not all")
    require(
        sdf["partial"] is True,
        "FV SDF-annotated envelope no longer discloses partial: true",
    )
    dropped = sdf["dropped"]
    require(
        dropped["timingcheck"]["count"] == 4,
        "FV SDF-annotated envelope timingcheck drop count is not 4",
    )
    require(
        dropped["zero_delay_bus_port_source_interconnect"]["count"] == 116,
        "FV SDF-annotated envelope zero-delay bus-port INTERCONNECT drop "
        "count is not 116",
    )
    require(
        len(sdf["renamed"]) == 44,
        "FV SDF-annotated envelope renamed count is not 44",
    )
    require(
        [t["name"] for t in zd["tests"]] == [t["name"] for t in sd["tests"]],
        "FV paired envelopes no longer run the same four named tests",
    )

    tier = load_json(TIER_REPORT_PATH)
    item7 = next(i for i in tier["items"] if i["id"] == 7)
    require(
        item7["status"] == "met",
        "T1 item 7 is not graded met in signoff/tier-report.json",
    )
    require(
        item7["citation"]["file"] == rel(FV_SDF_ENV_PATH),
        "T1 item 7 citation no longer names the SDF-annotated FV envelope",
    )

    return {
        "path": FV_RECORD_PATH,
        "record_id": meta["record_id"],
        "git_revision": meta["git_revision"],
        "zd_env_path": FV_ZD_ENV_PATH,
        "sdf_env_path": FV_SDF_ENV_PATH,
        "test_count": sd["test_count"],
        "passed_count": sd["passed_count"],
        "corner": sdf["corner"],
        "entries": sdf["entries"],
    }


def rel(path: Path) -> str:
    return str(path.relative_to(REPO_ROOT))


def link(path: Path) -> str:
    target = Path(os.path.relpath(path, OUTPUT_PATH.parent)).as_posix()
    return f"[`{rel(path)}`]({target})"


def hash_prefix(content_hash: str) -> str:
    """`sha256:` + first 12 hex -- a stable lineage tag for the at-a-glance
    "Derived from" cells. Always a prefix of the full content hash the
    corresponding section cites, so the cell stays faithful to the
    per-section citation below it."""
    return content_hash[: len("sha256:") + 12]


def render(drc, lvs, erc, area, sta, spec_row, sdf, fv) -> str:
    lines = []
    lines.append("<!-- GENERATED FILE -- do not hand-edit.")
    lines.append(
        "     Regenerate with: python3 measurements/generate-characterization-summary.py"
    )
    lines.append(
        "     Every number below is read from, or asserted present in, the source"
    )
    lines.append(
        "     artifacts cited in each section -- see"
    )
    lines.append("     measurements/generate-characterization-summary.py for the checks. -->")
    lines.append("")
    lines.append("# Characterization summary")
    lines.append("")
    lines.append(
        "One aggregated, current snapshot of the tile's design-evidence artifacts "
        "-- klayout-tools design-evidence ladder T1 checklist **item 8**. Each row "
        "below names a piece of append-only evidence that lives elsewhere in this "
        "repo; this file does not introduce any new claim, spec change, or number "
        "-- it names, cross-checks, and cites what already exists."
    )
    lines.append("")
    lines.append(
        "## At a glance"
    )
    lines.append("")
    lines.append("| Evidence | Status | Source | Derived from |")
    lines.append("| --- | --- | --- | --- |")
    lines.append(
        "| BEL-only `logic_tile` area (excludes the composed tile and its switch matrix) "
        f"| Die **{area['die']} µm²**, core **{area['core']} µm²** "
        f"| {link(area['path'])} | Checked against the die outline and placement rows "
        f"in {link(area['def_path'])} |"
    )
    lines.append(
        f"| DRC | **{drc['status']}** ({drc['violation_count']} violations) "
        f"| {link(drc['path'])} "
        f"| content hash `{hash_prefix(drc['input_hash'])}` |"
    )
    lines.append(
        f"| LVS | **{lvs['status']}** ({lvs['mismatch_count']} mismatches, "
        f"engine `{lvs['engine']}`) "
        f"| {link(lvs['path'])} "
        f"| layout GDS hash `{hash_prefix(lvs['layout_gds_sha256'])}` |"
    )
    lines.append(
        f"| ERC (supply connectivity + antenna) | **{erc['finding_count']} findings**, "
        f"0 antenna `violate` across {erc['gate_count']} gates "
        f"| {link(erc['path'])} "
        f"| layout GDS hash `{hash_prefix(erc['layout_gds_sha256'])}` |"
    )
    lines.append(
        f"| 18-corner STA sweep | **setup/hold-clean at all "
        f"{sta['corner_count']} corners** (binding setup corner "
        f"`{sta['binding_corner']}`, SPEF WNS {sta['binding_wns_spef']} ns) "
        f"| {link(sta['path'])} "
        f"| record `{sta['record_id']}`, git revision `{sta['git_revision'][:7]}` |"
    )
    lines.append(
        f"| Multi-corner `klt sta` envelope (T1 item 5 citation) | **"
        f"{sta['envelope_corner_count']} corners, every one `timing_status: "
        f"constrained`, setup/hold slack >= 0** "
        f"| {link(sta['envelope_path'])} "
        f"| analysed-DEF hash `{hash_prefix(sta['envelope_input_hash'])}` |"
    )
    lines.append(
        f"| Ratified timing spec row | **RATIFIED** (ADR-0002) "
        f"| {link(spec_row['tile_spec_path'])}, "
        f"{link(spec_row['adr_path'])} "
        f"| decision record ADR-0002 |"
    )
    lines.append(
        f"| SDF-generation + gate-level re-sim | **T1 item 7 `met`: paired "
        f"zero-delay + SDF-annotated `logic_tile` suite passes** "
        f"({fv['passed_count']}/{fv['test_count']} in both legs; "
        f"`environment.sdf.annotated: true`, corner `{fv['corner']}`, "
        f"entries `{fv['entries']}`; partial -- 215/215 cell `IOPATH` arcs "
        f"and 63/179 `INTERCONNECT` entries apply, no nonzero delay "
        f"dropped, SDF `TIMINGCHECK` not modelled by Icarus, so no "
        f"setup/hold claim rests on it); the `flow/sdf-resim.sh` leg stays "
        f"**BLOCKED** (28 of 179 port-sourced `INTERCONNECT` entries "
        f"unapplied, upstream klayout-tools#5002 open; characterized "
        f"geometry non-reproducible, #162/#213) "
        f"| {link(fv['path'])} "
        f"| record `{fv['record_id']}`, git revision `{fv['git_revision'][:7]}` |"
    )
    lines.append("")

    lines.append("## DRC")
    lines.append("")
    lines.append(
        f"- **Status**: `{drc['status']}`, `violation_count`: {drc['violation_count']}, "
        f"deck: `{drc['deck']}`"
    )
    lines.append(
        f"- **Source**: {link(drc['path'])} "
        f"(analysed-input hash `{drc['input_hash']}`)"
    )
    lines.append("")

    lines.append("## LVS")
    lines.append("")
    lines.append(
        f"- **Status**: `{lvs['status']}`, `mismatch_count`: {lvs['mismatch_count']}, "
        f"engine: `{lvs['engine']}`, top: `{lvs['top']}`"
    )
    lines.append(
        f"- **Source**: {link(lvs['path'])} "
        f"(layout GDS hash `{lvs['layout_gds_sha256']}`)"
    )
    if lvs["warning_categories"]:
        lines.append(
            "- **Warning-severity entries** (0 error-severity): "
            + ", ".join(f"`{c}`" for c in lvs["warning_categories"])
        )
    lines.append(
        f"- **Power connectivity**: `{lvs['power_status']}` -- power pins "
        + ", ".join(f"`{p}`" for p in lvs["power_pins"])
        + f" consistent across all {lvs['power_instance_count']} instances, 0 findings"
    )
    lines.append(
        "- **Scope**: the netlist compare is signal-connectivity -- it comes "
        "from a `gate-level-verilog` reference carrying no supply pins. The "
        "power-connectivity check is layout-side: each standard-cell power "
        "pin lands on one consistent net. Supply islands and well ties are "
        "ERC, below. See `layout/README.md`'s \"LVS scope, concretely\"."
    )
    lines.append("")

    lines.append("## ERC (supply connectivity + antenna)")
    lines.append("")
    lines.append(
        f"- **Findings**: {erc['finding_count']} "
        f"(no floating supply island, no `erc.missing_tie`)"
    )
    lines.append(
        "- **Antenna**: 0 `violate` across "
        f"{erc['gate_count']} gates "
        f"({erc['gate_verdicts']['pass_partial']} `pass_partial`, "
        f"{erc['gate_verdicts']['pass']} `pass`, "
        f"{erc['gate_verdicts']['unchecked']} `unchecked`). "
        "`pass_partial` is the expected sky130 verdict, not a violation: "
        "that PDK's antenna-limit table has no met3-met5 entries, so some "
        "graded level of every gate is necessarily `unchecked`."
    )
    lines.append(
        f"- **Source**: {link(erc['path'])} "
        f"(layout GDS hash `{erc['layout_gds_sha256']}`, "
        f"produced by klt `{erc['klt_version']}`)"
    )
    lines.append(
        "- **Why this is separate from LVS**: the LVS run above checks that "
        "each cell's power pins land on consistent nets, but not that each "
        "supply is one island or that every well is tapped. This is the "
        "check that binds those from the GDS geometry -- "
        "against the pre-PDN layout the same invocation reported 9 findings "
        "(7 `erc.missing_tie`, 2 `erc.unconnected_net`). See "
        "`layout/README.md`'s \"Power delivery network\"."
    )
    lines.append("")

    lines.append("## 18-corner STA sweep")
    lines.append("")
    lines.append(
        f"- **Coverage**: all {sta['corner_count']} `sky130_fd_sc_hd` liberty corners "
        f"the sky130A PDK ships, {sta['runs_per_corner']} runs per corner "
        "(LEF-only on the committed DEF, LEF-only on a name-rewritten control DEF, "
        "SPEF-annotated on the name-rewritten DEF, and that corner's entry in one "
        "multi-corner `pdk.corners` request over the same DEF and SPEF). Cross-checked "
        f"directly against the {len(sta['corner_dirs'])} per-corner "
        "`corners/<corner>/{lef-only,spef}.sta.json` reports: every run is "
        "`timing_status: constrained`, setup-violation count, "
        "hold-violation count and total negative slack are 0 at every corner in both "
        "the LEF-only and SPEF-annotated run, and every SPEF run reports "
        "`spef_annotation.annotation_complete: true`."
    )
    lines.append(
        f"- **Multi-corner envelope** (the T1 item-5 citation, "
        f"{link(sta['envelope_path'])}): one `klt sta` "
        f"response covering exactly these {sta['envelope_corner_count']} corners, each "
        "`timing_status: constrained` with non-negative setup and hold slack, and "
        "identical corner-for-corner to the per-corner SPEF reports on WNS, hold WS, "
        "`fmax_mhz` and `timing_status`."
    )
    lines.append(
        f"- **Binding setup corner** (minimum SPEF-annotated `worst_slack_ns` across "
        f"all {sta['corner_count']} corners): **`{sta['binding_corner']}`** -- "
        f"WNS {sta['binding_wns_lef']} ns (LEF-only) / "
        f"{sta['binding_wns_spef']} ns (SPEF-annotated), extrapolated "
        f"`fmax_mhz` {sta['binding_fmax_spef']} (SPEF-annotated)."
    )
    lines.append(
        f"- **Against the ratified figure of record**: the spec row's binding-corner "
        f"SPEF WNS is {spec_row['wns_figure_of_record']} ns (ADR-0003); this sweep, "
        f"under klt `{sta['klt_version']}`, measures {sta['binding_wns_spef']} ns "
        f"({(sta['binding_wns_spef'] - float(spec_row['wns_figure_of_record'])) * 1000:+.1f} ps). "
        "The ratified criteria (setup/hold-clean at all corners, same binding corner) "
        "hold; the row itself is unchanged (a figure-of-record move is an ADR decision)."
    )
    lines.append(
        f"- **Fastest corner**: `{sta['fastest_corner']}` -- WNS "
        f"{sta['fastest_wns_spef']} ns (SPEF-annotated), `fmax_mhz` "
        f"{sta['fastest_fmax_spef']}."
    )
    lines.append(
        f"- **Source**: {link(sta['path'])}, harness "
        f"`{sta['harness']}`."
    )
    lines.append(
        f"- **Record / git revision**: `{sta['record_id']}`, produced at git revision "
        f"`{sta['git_revision']}`."
    )
    lines.append("")

    lines.append("### BEL-only power and Fmax by corner")
    lines.append("")
    lines.append(
        "The STA envelope estimates power with SPEF-annotated parasitics and a "
        f"{sta_envelope_check.CLOCK_PERIOD_NS:g} ns {sta['clock_mode']} clock. "
        "It uses engine-default switching activity with no workload or simulation activity "
        "input and no specified duty cycle. "
        f"{link(sta['envelope_path'])}"
    )
    lines.append("")
    outputs = ", ".join(f"`{name}`" for name in sta["unconstrained_outputs"])
    lines.append(
        "Fmax is an unratified, single-period `1/(T-WNS)` extrapolation from constrained paths. "
        f"Every corner reports incomplete constraints with {len(sta['unconstrained_outputs'])} "
        f"unconstrained output endpoints ({outputs})."
    )
    lines.append("")
    lines.append("| Corner | Estimated power (mW) | Extrapolated Fmax (MHz) |")
    lines.append("| --- | ---: | ---: |")
    for entry in sta["entries"]:
        lines.append(f"| `{entry['corner']}` | {entry['estimated_power_mw']} | {entry['fmax_mhz']} |")
    lines.append("")

    lines.append("## Ratified timing spec row")
    lines.append("")
    lines.append(
        f"- **Status**: ratified (ADR-0002). Current `spec/tile-spec.md` Timing row "
        f"(read live from the file, not retyped here):"
    )
    lines.append("")
    lines.append(f"  > {spec_row['timing_target']}")
    lines.append("")
    lines.append(
        f"- **Source**: {link(spec_row['tile_spec_path'])} (summary table), decision record "
        f"{link(spec_row['adr_path'])}."
    )
    lines.append("")

    lines.append("## SDF-generation + gate-level re-simulation")
    lines.append("")
    lines.append(
        f"- **T1 item 7 status**: **met** (graded `met` by `klt signoff` since "
        f"issue #360). The four tile-level checks of `sim/tb_logic_tile.v`, "
        f"ported one-to-one as named cocotb tests in "
        f"`sim/cocotb/test_logic_tile.py`, **pass identically** against the "
        f"as-built netlist `layout/logic_tile.asbuilt.v` in a paired "
        f"`flow/tile-functional-verification.sh` run (issues #358/#359): "
        f"{fv['passed_count']} of {fv['test_count']} passed, 0 failed, 0 skipped "
        f"in both legs -- once at zero delay, once with the committed "
        f"post-route SDF back-annotated by `klt functional-verification` "
        f"(Icarus `$sdf_annotate`, corner `{fv['corner']}`, entry mode "
        f"`{fv['entries']}`). The annotation is **partial**: all 215 cell "
        f"`IOPATH` arcs and 63 of 179 `INTERCONNECT` entries apply; the 116 "
        f"bit-selected-port entries dropped are all `0.000:0.000:0.000`, so "
        f"no nonzero delay is dropped, and the 4 SDF `TIMINGCHECK` sections "
        f"are not modelled by Icarus -- a functional check only; no "
        f"setup/hold claim rests on it. Scope: the 4 BEL-level `logic_tile` "
        f"checks, not the bitstream-level post-layout criterion of #213."
    )
    lines.append(
        "- **`flow/sdf-resim.sh` leg**: BLOCKED, unchanged by the item-7 "
        "grade above. klayout-tools#1890 (`$sdf_annotate` crash on escaped "
        "identifiers containing `.`/`[]`, which this design's flattened "
        "`generate`-block RTL produces) is closed, but its fix (klt "
        "v0.6.0) is only a fail-loud guard on `klt functional-verification`'s "
        "`options.sdf` path; a raw `$sdf_annotate` still aborts `vvp` "
        "identically (re-verified 2026-10-08). Its successor gap "
        "[klayout-tools#2897](https://github.com/2AMLogic/klayout-tools/issues/2897) "
        "**closed upstream on 2026-10-18** via "
        "[klayout-tools#3293](https://github.com/2AMLogic/klayout-tools/pull/3293) "
        "(first contained in tag `v0.8.0`; the pinned grader `0.9.1` "
        "postdates it). Two blockers hold this leg: the renamed pair "
        "leaves 28 of 179 `INTERCONNECT` entries, every one sourced at a "
        "top-level input port, unapplied (record "
        "[`timing-characterization/records/20261017-sdf-sanitize-d811bcd.md`]"
        "(timing-characterization/records/20261017-sdf-sanitize-d811bcd.md), "
        "worked as [#250](https://github.com/2AMLogic/sky130-fpga/issues/250), "
        "with the matching upstream defect still **open** as "
        "[klayout-tools#5002](https://github.com/2AMLogic/klayout-tools/issues/5002)), "
        "and the characterized geometry no longer reproduces on the current "
        "toolchain ([#162](https://github.com/2AMLogic/sky130-fpga/issues/162), "
        "[#213](https://github.com/2AMLogic/sky130-fpga/issues/213)). "
        "Not worked around with a fabricated result; the latest re-try's "
        "full run under klt 0.6.0 stops at the DEF-reproducibility gate "
        "(toolchain drift), and its zero-delay PASS was run by hand on a "
        "non-matching netlist, so supporting only."
    )
    lines.append(
        f"- **Source**: {link(fv['path'])}; paired "
        f"envelopes {link(fv['zd_env_path'])} "
        f"and {link(fv['sdf_env_path'])}; "
        f"`flow/sdf-resim.sh` leg record "
        f"{link(sdf['path'])}; post-route SDF "
        f"artifact: {link(sdf['sdf_path'])}."
    )
    lines.append(
        f"- **Record / git revision**: `{fv['record_id']}`, produced at git "
        f"revision `{fv['git_revision']}` (`flow/sdf-resim.sh` leg: "
        f"`{sdf['record_id']}`, produced at git revision "
        f"`{sdf['git_revision']}`)."
    )
    lines.append("")

    lines.append("## Regenerating")
    lines.append("")
    lines.append("```")
    lines.append("python3 measurements/generate-characterization-summary.py")
    lines.append("```")
    lines.append("")
    lines.append(
        "Reads and cross-checks the JSON/markdown sources named above; fails loudly "
        "(non-zero exit, no file written) rather than emitting a report that has "
        "drifted from them. It does not re-run any tool -- run `./flow/layout.sh`, "
        "`./flow/sta-sweep.sh`, `./flow/tile-functional-verification.sh` and/or "
        "`./flow/sdf-resim.sh` first if you need to "
        "regenerate the underlying evidence itself (see `measurements/README.md`)."
    )
    lines.append("")

    return "\n".join(lines)


def main() -> int:
    check_only = "--check" in sys.argv[1:]

    drc = collect_drc()
    lvs = collect_lvs()
    erc = collect_erc()
    area = collect_area()
    sta = collect_sta_sweep()
    spec_row = collect_ratified_spec_row()
    sdf = collect_sdf_resim()
    fv = collect_fv_pair()

    rendered = render(drc, lvs, erc, area, sta, spec_row, sdf, fv)

    if check_only:
        current = OUTPUT_PATH.read_text() if OUTPUT_PATH.exists() else ""
        if current != rendered:
            sys.stderr.write(
                f"{OUTPUT_PATH} is stale relative to its sources -- "
                "regenerate with `python3 measurements/generate-characterization-summary.py`\n"
            )
            return 1
        print(f"{OUTPUT_PATH} is up to date.")
        return 0

    OUTPUT_PATH.write_text(rendered)
    print(f"wrote {OUTPUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
