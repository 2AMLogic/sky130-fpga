#!/usr/bin/env bash
# flow/erc.sh
#
# Run a supply-connectivity ERC check (`klt erc`, klayout-tools) against the
# committed tile layout (`layout/logic_tile.gds`, from flow/layout.sh) and
# check the result against the committed report under layout/.
#
# Why this exists (issue #41). `flow/lvs.sh`'s `status: "match"` is a
# **signal-connectivity-only** compare: `klt place-and-route`'s as-built
# `verilog_path` reference netlist carries no supply pins (it is written
# without `-include_pwr_gnd`, per `docs/cli/lvs.md`), so the comparer drops
# the layout's VPWR/VGND/VPB nets rather than failing on them. That is
# harmless when a layout has no power grid to check -- and it is exactly
# what let this repo carry a layout with 15 mutually isolated met1 rails,
# no straps, no vias and no tapcells while citing an LVS "match" toward T1
# item 4. `klt erc` is the check that actually binds the claim: it rebuilds
# the layer-by-layer connectivity model from the GDS geometry alone, so a
# supply net that is drawn but not joined shows up as an island, and a well
# with no tap contact inside it shows up as `erc.missing_tie`.
#
# The supply spec (`flow/erc_supply_spec.json`) must cover **li1 through
# met5**. A spec that stops at met3 reports false islands on a correctly
# strapped layout, because the straps that join the met1 followpin rails
# live on met4/met5 and a stackup that omits them cannot see the join.
#
# Recorded baseline, for reference -- against the pre-PDN layout this issue
# replaced (GDS sha256:a6dc076c...), the same invocation reported 9
# findings: 7 x `erc.missing_tie` (nwell regions with no tap contact inside
# them) and 2 x `erc.unconnected_net` (VPWR and VGND each resolving to
# multiple mutually isolated islands). Against the committed layout it
# reports 0.
#
# Scope note: this is the *supply* half of ERC plus `klt erc`'s per-gate
# antenna-ratio verdict against the PDK's real limit table. It is not
# IR-drop / electromigration analysis (no current densities are computed
# anywhere in this repo -- see layout/README.md's "Power delivery network"
# section for what the PDN claim does and does not cover), and it does not
# re-derive the layout itself (that is flow/layout.sh's job).
#
# Usage:
#   ./flow/erc.sh            # rerun ERC against the committed layout and
#                             # diff the (trimmed) report against the
#                             # committed copy under layout/. Exit 0 iff
#                             # identical and 0 findings; non-zero otherwise.
#   ./flow/erc.sh --update   # rerun ERC and overwrite the committed report.
#                             # Run this (and commit the result) after an
#                             # intentional layout change (i.e. after
#                             # `flow/lvs.sh --update`).
#   ./flow/erc.sh --target <dir>
#                            # rerun ERC against <dir>/logic_tile.gds (a
#                             # layout outside layout/) -- issue #259.
#                             # Strictly READ-ONLY: refuses --update, skips
#                             # the committed-report diff (no committed
#                             # counterpart), writes the trimmed report into
#                             # flow/build/ only, prints where it landed, and
#                             # exits 0 on a 0-findings result.
#                             # `--target <repo>/layout` is the default
#                             # spelled explicitly.
#
# Requires on $PATH: `klt` (klayout-tools). Requires a resolvable sky130A
# PDK install (`klt pdk find --pdk sky130A`) -- not for the connectivity
# model itself (that is pure geometry) but so the PDK-revision banner below
# can pin what the antenna-limit table was resolved against.
#
# Exit status: 0 iff `klt erc` reports `erc_finding_count: 0` and no
# antenna `violate` verdict, and (in the default, non-`--update` mode) the
# regenerated report matches the committed copy; non-zero otherwise. Under
# `--target <dir>` (issue #259) the committed-copy comparison is skipped, so
# exit 0 means the target layout measured clean -- never that any committed
# evidence changed.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
# LAYOUT_DIR, BUILD_DIR and REPORT_NAME are consumed by report_check.sh's
# select_target_layout / init_report_paths / finish_report, not by this
# file's own body (same SC2034 situation as report_check.sh's own MODE);
# a directive covers the next command only, hence one per assignment.
# shellcheck disable=SC2034
LAYOUT_DIR="$REPO_ROOT/layout"
# shellcheck disable=SC2034
BUILD_DIR="$SCRIPT_DIR/build"
GDS_NAME="logic_tile.gds"
SPEC_NAME="erc_supply_spec.json"
# shellcheck disable=SC2034
REPORT_NAME="logic_tile.erc.json"
TOP_CELL="logic_tile"
PDK_VARIANT="sky130A"
ERC_PDK="sky130"

# shellcheck source=./report_check.sh
source "$SCRIPT_DIR/report_check.sh"

# Issue #259: --target points the measurement at a GDS outside layout/,
# strictly read-only (--update is refused before anything is written).
# Parse, normalization and the refusal are report_check.sh's
# select_target_layout, shared with flow/drc.sh.
select_target_layout "$@"

require_klt

# Shared with flow/drc.sh, flow/layout.sh, flow/lvs.sh and
# flow/sta-sweep.sh (issue #45). Only `require_pdk_resolvable` is used here:
# this script's connectivity model is pure geometry and never shells out to
# `openroad`, so it has no need for `export_pdk_root_if_unset`'s Docker-
# wrapper accommodation.
# shellcheck source=./pdk_root.sh
source "$SCRIPT_DIR/pdk_root.sh"
require_pdk_resolvable "$PDK_VARIANT"

# `klt erc` writes no provenance block at all (klayout-tools#2036, fixed
# upstream after the klt build this repo pins), so -- exactly as for
# flow/drc.sh and flow/lvs.sh -- this banner is the only place a PDK swap
# becomes visible at run time. The committed report's own
# `layout_gds_sha256`/`supply_spec_sha256` (injected by
# flow/erc_report_trim.py) cover input freshness.
# shellcheck source=./tool_versions.sh
source "$SCRIPT_DIR/tool_versions.sh"
print_klt_version_banner
print_pdk_version_banner "$PDK_VARIANT"

# The klt build actually producing this report, recorded into the committed
# report's own provenance (see erc_report_trim.py). `klt erc` postdates
# RECORDED_KLT_VERSION, so this WILL differ from the klt that produced the
# committed GDS -- that is expected, and recording it is how the committed
# evidence stays honest about it rather than implying one toolchain
# produced everything. The verdict itself is a pure-geometry statement
# about the GDS whose hash the report also pins, so it stays checkable
# regardless of which klt computed it.
KLT_VERSION="$(klt --version 2>/dev/null | awk '{print $2}')"

# GDS/report paths (target mode's scratch copy under build/target/), the
# missing-GDS refusal and the repo-relative vs absolute TARGET_GDS choice
# are report_check.sh's init_report_paths, shared with flow/drc.sh.
init_report_paths
COMMITTED_SPEC="$SCRIPT_DIR/${SPEC_NAME}"
if [[ ! -f "$COMMITTED_SPEC" ]]; then
    echo "error: no supply spec at $COMMITTED_SPEC" >&2
    exit 1
fi

# The supply spec is always this script's own committed one -- it is
# part of the harness, not part of the measured layout.
echo "=== klt erc ${GDS_NAME} (spec: flow/${SPEC_NAME}, top: ${TOP_CELL}) ==="
if ! ( cd "$REPO_ROOT" && klt erc "$TARGET_GDS" "flow/${SPEC_NAME}" \
        --top "$TOP_CELL" --pdk "$ERC_PDK" --format json > "$RAW_REPORT" ); then
    echo "error: klt erc failed (see $RAW_REPORT)" >&2
    exit 1
fi

# Verdict gate, before any diffing: a finding list that is not empty, or any
# gate whose antenna verdict is `violate`, is a failure regardless of
# whether it happens to reproduce the committed copy.
python3 - "$RAW_REPORT" <<'PY' || exit 1
import json
import sys

report = json.load(open(sys.argv[1], encoding="utf-8"))
findings = report.get("erc_findings", []) or []
violating = [g for g in report.get("gates", []) or [] if g.get("antenna_verdict") == "violate"]

print(f"erc findings: {len(findings)}")
print(f"gates: {report.get('gate_count')} (antenna 'violate': {len(violating)})")
for finding in findings[:20]:
    print(f"  {finding.get('rule')}: net={finding.get('net')} layer={finding.get('layer')}")
if len(findings) > 20:
    print(f"  ... and {len(findings) - 20} more")

if findings or violating:
    print(
        "error: klt erc reported findings -- the layout's supply nets are not "
        "fully connected, or a gate exceeds its antenna limit",
        file=sys.stderr,
    )
    sys.exit(1)
PY

LAYOUT_SHA="$(sha256_of "$COMMITTED_GDS")"
SPEC_SHA="$(sha256_of "$COMMITTED_SPEC")"

python3 "$SCRIPT_DIR/erc_report_trim.py" "$RAW_REPORT" "$LAYOUT_SHA" "$SPEC_SHA" \
    "${KLT_VERSION:-unknown}" "$GENERATED_REPORT"

# --update write / --target read-only completion / missing committed
# report are report_check.sh's finish_report, shared with flow/drc.sh;
# it returns only in default check mode, for the diff below.
finish_report

if ! diff -u "$COMMITTED_REPORT" "$GENERATED_REPORT"; then
    echo "error: regenerated report differs from the committed copy at $COMMITTED_REPORT" >&2
    echo "       layout changed (or the flow is non-reproducible) without regenerating the report -- run '$0 --update' and commit the result" >&2
    echo "       if the klt-version banner above fired, rule out toolchain drift before assuming a design regression:" >&2
    echo "       this report pins provenance.klt_version, and the verdict fields themselves ('erc_finding_count'," >&2
    echo "       antenna 'violate' counts) are what a regression would move -- a diff confined to provenance.klt_version" >&2
    echo "       or to how a passing antenna verdict is *labelled* is a different klt build, not a different layout." >&2
    echo "       See flow/README.md's 'Toolchain versions' section (issue #23)." >&2
    exit 1
fi

echo "=== committed ERC report matches regenerated output (reproducible, 0 findings) ==="
