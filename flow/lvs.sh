#!/usr/bin/env bash
# flow/lvs.sh
#
# Run LVS comparing the tile layout (layout/logic_tile.gds) against its
# as-built gate-level reference netlist -- the reproducibility harness for
# T1 item 4 (LVS clean) of docs/design-evidence-tiers.md in
# 2AMLogic/klayout-tools, per issue #12. The full operating instructions
# (the reference-netlist form, why the layout and its reference must come
# from the same run, the the
# power-connectivity gate, the $PDK_ROOT auto-export) live in
# flow/README.md's "flow/lvs.sh" section, and what the committed report
# does and does not claim lives in layout/README.md's "LVS scope,
# concretely". This header is the usage summary only (issue #418).
#
# Usage:
#   ./flow/lvs.sh            # check mode: regenerate the as-built reference
#                            # netlist (flow/layout.sh, check mode -- never
#                            # writes to layout/), run LVS on the committed
#                            # GDS, diff the trimmed report against the
#                            # committed copy. Exit 0 iff status "match"
#                            # and the report is unchanged.
#   ./flow/lvs.sh --update   # also commit a fresh, mutually consistent
#                            # logic_tile.gds, .par.json and .lvs.json.
#   ./flow/lvs.sh --update-report
#                            # as check mode, but commit only .lvs.json.
#   ./flow/lvs.sh --target <dir>
#                            # strictly read-only LVS of <dir>/logic_tile.gds
#                            # (issue #259): refuses both write modes and
#                            # writes the trimmed report into flow/build/lvs/
#                            # only. `<repo>/layout` is the default spelled
#                            # explicitly.
#
# Both write modes refuse a non-"match" report; every mode refuses one whose
# power_connectivity.status is not "match" (issue #69 -- T1 item 11 cites
# this report). Exit 0 under --target never means committed evidence changed.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
LAYOUT_DIR="$REPO_ROOT/layout"
BUILD_DIR="$SCRIPT_DIR/build"
LVS_BUILD_DIR="$BUILD_DIR/lvs"
TOP_MODULE="logic_tile"
GDS_NAME="logic_tile.gds"
REPORT_NAME="logic_tile.lvs.json"
STD_CELL_LIBRARY="sky130_fd_sc_hd"
PDK_VARIANT="sky130A"

# Shared driver-convention helpers (issue #265): sourced BEFORE the
# argument parse so the loop can validate --target's operand with
# target_dir_arg (issue #370). Sourcing defines functions only --
# parse_update_mode and friends execute nothing at source time.
# shellcheck source=./report_check.sh
source "$SCRIPT_DIR/report_check.sh"

MODE="check"
TARGET_DIR=""
while [[ $# -gt 0 ]]; do
    case "$1" in
        --update)
            MODE="update"
            ;;
        --update-report)
            MODE="update-report"
            ;;
        --target)
            if [[ $# -lt 2 ]]; then
                echo "error: --target requires a directory argument" >&2
                echo "usage: $0 [--target <dir> | --update | --update-report]" >&2
                exit 1
            fi
            target_dir_arg "$2"
            shift
            ;;
        "")
            MODE="check"
            ;;
        *)
            echo "usage: $0 [--target <dir> | --update | --update-report]" >&2
            exit 1
            ;;
    esac
    shift
done

# Issue #259: --target points the compare at a GDS outside layout/.
# Normalization via report_check.sh's resolve_target_mode (shared with
# flow/drc.sh and flow/erc.sh): the committed layout directory spelled
# explicitly behaves exactly as the default; anything else refuses both
# write modes before anything is written. The --update-report refusal is
# this script's own -- only it carries that mode.
resolve_target_mode
if [[ "$TARGET_MODE" == "target" && "$MODE" != "check" ]]; then
    echo "error: --target is read-only -- it measures a layout outside layout/ and never writes committed evidence; drop --update (or --update-report)" >&2
    exit 1
fi
if [[ "$TARGET_MODE" == "target" ]]; then
    LAYOUT_DIR="$TARGET_DIR"
fi

require_klt

COMMITTED_GDS="$LAYOUT_DIR/${GDS_NAME}"
# The committed copy always lives under layout/, even when --target points
# the compare elsewhere (issue #259); the diff against it is skipped in
# target mode, so the variable is simply unused there.
COMMITTED_REPORT="$REPO_ROOT/layout/${REPORT_NAME}"

if [[ "$MODE" != "update" && ! -f "$COMMITTED_GDS" ]]; then
    if [[ "$TARGET_MODE" == "target" ]]; then
        echo "error: no ${GDS_NAME} in the --target directory $LAYOUT_DIR" >&2
    else
        echo "error: no committed GDS at $COMMITTED_GDS -- run flow/layout.sh --update first" >&2
    fi
    exit 1
fi

# Rationale: the $PDK_ROOT auto-export note in flow/README.md's
# "flow/lvs.sh" section, and flow/pdk_root.sh's own header comment for the
# full detail.
# shellcheck source=./pdk_root.sh
source "$SCRIPT_DIR/pdk_root.sh"
export_pdk_root_if_unset "$PDK_VARIANT"
require_pdk_resolvable "$PDK_VARIANT"

# The flow/layout.sh invocation below leaves its as-built netlist under
# .klt/place-and-route/; resolve it with the same helper layout.sh itself
# uses (issue #261) so this script and layout.sh cannot disagree on which
# run's netlist the LVS reference side compares against.
# shellcheck source=./klt_artifact.sh
source "$SCRIPT_DIR/klt_artifact.sh"

# Pin the PDK revision this run resolves against. On klt builds carrying
# the klayout-tools#1901 fix the report `klt lvs` writes pins the PDK
# revision in its own provenance block -- the committed
# layout/logic_tile.lvs.json has done so since the 2026-09-21 re-stamp
# (issue #41, PR #55); on older builds `klt lvs` wrote
# `provenance.pdk: null`, and even there this banner remained where a PDK
# swap became visible. See flow/tool_versions.sh (issue #34, T1 checklist
# item 9). The klt half is checked against RECORDED_LVS_KLT_VERSION -- the
# klt that produced the committed LVS report, a lineage separate from the
# layout's RECORDED_KLT_VERSION (issue #69). The flow/layout.sh invocation
# below prints its own full banner against the layout lineage, and that
# one is expected to warn under the LVS klt.
# shellcheck source=./tool_versions.sh
source "$SCRIPT_DIR/tool_versions.sh"
print_klt_version_banner "$RECORDED_LVS_KLT_VERSION" "LVS report (layout/${REPORT_NAME})"
print_pdk_version_banner "$PDK_VARIANT"

mkdir -p "$LVS_BUILD_DIR"

# --- 1. Regenerate the layout + as-built reference netlist (same run) ---

LAYOUT_LOG="$LVS_BUILD_DIR/layout_regenerate.log"
if [[ "$MODE" == "update" ]]; then
    echo "=== regenerating + committing ${TOP_MODULE}'s layout (flow/layout.sh --update) ==="
    "$SCRIPT_DIR/layout.sh" --update | tee "$LAYOUT_LOG"
else
    echo "=== regenerating ${TOP_MODULE}'s as-built netlist (flow/layout.sh, check mode) ==="
    set +e
    "$SCRIPT_DIR/layout.sh" >"$LAYOUT_LOG" 2>&1
    LAYOUT_STATUS=$?
    set -e
    if [[ "$LAYOUT_STATUS" -ne 0 ]]; then
        echo "note: flow/layout.sh's own committed-copy diff did not pass in this environment (see $LAYOUT_LOG)." >&2
        echo "      That means this environment's toolchain cannot reproduce the currently-committed layout --" >&2
        echo "      run './flow/lvs.sh --update' to regenerate and commit a fresh, mutually consistent" >&2
        echo "      layout/logic_tile.gds + logic_tile.par.json + logic_tile.lvs.json triple. Continuing to" >&2
        echo "      compare the already-committed GDS against this run's reference netlist -- a mismatch below" >&2
        echo "      is the expected, honest consequence of that same non-reproducibility, not a new defect." >&2
    fi
fi

SYNTH_RESPONSE="$BUILD_DIR/synth_response.json"
AS_BUILT_NETLIST="$BUILD_DIR/.klt/place-and-route/${TOP_MODULE}.v"

# klt >= 0.6.0 writes stage artifacts under .klt/<stage>/run-<id>/ (same
# fallback as flow/layout.sh / flow/sdf-resim.sh): flat path if present,
# else the newest run-* copy -- the one flow/layout.sh just wrote above.
# Single-sourced in flow/klt_artifact.sh (issue #261); resolving with the
# helper flow/layout.sh itself uses is what guarantees both sides of the
# LVS compare select the same run's netlist.
AS_BUILT_NETLIST="$(resolve_klt_artifact "$AS_BUILT_NETLIST")"

if [[ ! -s "$AS_BUILT_NETLIST" ]]; then
    echo "error: no as-built netlist at $AS_BUILT_NETLIST -- flow/layout.sh did not reach place-and-route (see $LAYOUT_LOG)" >&2
    exit 1
fi
if [[ ! -s "$SYNTH_RESPONSE" ]]; then
    echo "error: no synth response at $SYNTH_RESPONSE (see $LAYOUT_LOG)" >&2
    exit 1
fi

# --- 2. Stage the reference netlist ---
#
# The as-built netlist goes to `klt lvs` unmodified: klayout-tools#1371
# (escaped identifiers in gate-level-verilog references) is fixed upstream,
# so no rename pass is needed (issue #216). It is copied beside the request
# file because `klt lvs` resolves relative paths against that directory.

REFERENCE_NETLIST="$LVS_BUILD_DIR/${TOP_MODULE}.reference.v"
cp "$AS_BUILT_NETLIST" "$REFERENCE_NETLIST"

DECLARED_PINS="$(python3 "$SCRIPT_DIR/lvs_declared_pins.py" "$AS_BUILT_NETLIST")"

# --- 3. Extract the layout side from layout/logic_tile.gds ---
#
# In --update mode this is the GDS step 1 just (re)wrote, so it is
# guaranteed to be from the same run as $AS_BUILT_NETLIST above. In the
# default check mode it is whatever is already committed -- see
# flow/README.md's "Why the same run" note ("flow/lvs.sh" section) for what
# a mismatch there means.

GATE_SPICE="$LVS_BUILD_DIR/${TOP_MODULE}.gate.spice"
EXTRACT_RESPONSE="$LVS_BUILD_DIR/extract_response.json"

# The `[!f]*` (rather than `*`) abstraction pattern excludes
# `sky130_fd_sc_hd__fill_*`, the physical-only filler cells klt's row-rail
# fix (klayout-tools#1442) now inserts unconditionally at the start of the
# "route" stage even when `request.power` is omitted, to give the router a
# real met1 obstruction over the standard-cell power rail. Filler cells
# carry no logical function, so `klt place-and-route`'s own as-built
# `write_verilog` netlist correctly never emits them -- abstracting them on
# the layout side with no reference-side counterpart is a `topology`
# mismatch ("circuit could not be matched to a counterpart"), not a
# connectivity defect. This is exactly the pattern docs/cli/lvs.md's own
# worked "Digital gate-level LVS" sequence prescribes. Safe here: this
# design instantiates no `sky130_fd_sc_hd__f*` logic cell (buf_4, dfxtp_1,
# inv_1, mux2_2, mux4_2, nor2_1, o21a_1 only).
echo "=== klt extract ${GDS_NAME} (abstracted non-filler ${STD_CELL_LIBRARY} cells) ==="
if ! klt extract "$COMMITTED_GDS" --deck sky130 \
    --abstract-cells "${STD_CELL_LIBRARY}__[!f]*" --def-net-names \
    --pins "$DECLARED_PINS" \
    -o "$GATE_SPICE" --format json | tee "$EXTRACT_RESPONSE"; then
    echo "error: klt extract failed (see $EXTRACT_RESPONSE)" >&2
    exit 1
fi
if ! python3 -c "import json,sys; sys.exit(0 if json.load(open('$EXTRACT_RESPONSE')).get('status') == 'extracted' else 1)"; then
    echo "error: klt extract did not report status 'extracted' (see $EXTRACT_RESPONSE)" >&2
    exit 1
fi

# --- 4. Run klt lvs ---

# Relative filenames (not absolute paths) here: `klt lvs` resolves a
# request file's relative paths against the request file's own directory
# (docs/cli/lvs.md's `<request>` bullet), and both netlists already live
# alongside $LVS_REQUEST in $LVS_BUILD_DIR.
LVS_REQUEST="$LVS_BUILD_DIR/lvs_request.json"
LVS_RESPONSE="$LVS_BUILD_DIR/lvs_response.json"
# Target mode keeps its scratch report out of the default mode's path
# (issue #259): a --target measurement must not overwrite the last
# default-mode scratch copy -- mirrors sta-sweep.sh's build/sta_target/.
GENERATED_REPORT="$LVS_BUILD_DIR/${REPORT_NAME}"
if [[ "$TARGET_MODE" == "target" ]]; then
    GENERATED_REPORT="$LVS_BUILD_DIR/target/${REPORT_NAME}"
    mkdir -p "$LVS_BUILD_DIR/target"
fi

# Power connectivity (issue #69): the request leaves `options` unset, so
# `klt lvs` runs its inline power-connectivity check over the layout-side
# netlist (default on). It was disabled (issue #49) while abstracted-cell
# extraction split each row's well into row-local VPB nets -- the
# extraction artifact klayout-tools#2082 confirmed and klayout-tools#2121
# fixed by preserving abstracted well continuity. Under
# RECORDED_LVS_KLT_VERSION (which contains #2121) the check reports
# "match"; the gate after `klt lvs` below refuses any other status.
cat > "$LVS_REQUEST" <<EOF
{
  "schema": "klt.lvs.request/1",
  "engine": "klayout",
  "layout": { "netlist": "$(basename "$GATE_SPICE")", "top": "${TOP_MODULE}" },
  "reference": {
    "netlist": "$(basename "$REFERENCE_NETLIST")",
    "top": "${TOP_MODULE}",
    "form": "gate-level-verilog",
    "library": "${STD_CELL_LIBRARY}"
  }
}
EOF

echo "=== klt lvs ${TOP_MODULE} (layout/${GDS_NAME} vs. as-built gate-level-verilog reference) ==="
if ! klt lvs "$LVS_REQUEST" --format json | tee "$LVS_RESPONSE"; then
    echo "error: klt lvs failed (see $LVS_RESPONSE)" >&2
    exit 1
fi
if ! python3 -c "import json,sys; sys.exit(0 if json.load(open('$LVS_RESPONSE')).get('status') == 'match' else 1)"; then
    echo "error: klt lvs did not report status 'match' (see $LVS_RESPONSE) -- refusing to commit a non-clean LVS report" >&2
    if [[ "$MODE" == "check" ]]; then
        echo "       if this is due to the non-reproducibility note above, run './flow/lvs.sh --update' instead" >&2
    fi
    exit 1
fi
PC_STATUS="$(python3 -c "import json,sys; print((json.load(open(sys.argv[1])).get('power_connectivity') or {}).get('status'))" "$LVS_RESPONSE")"
if [[ "$PC_STATUS" != "match" ]]; then
    echo "error: klt lvs power_connectivity.status is '${PC_STATUS}', not 'match' (see $LVS_RESPONSE) -- T1 item 11 cites" >&2
    echo "       this report for structural power delivery; refusing a report that does not verify it." >&2
    echo "       A klt older than RECORDED_LVS_KLT_VERSION (${RECORDED_LVS_KLT_VERSION}) predates klayout-tools#2121." >&2
    exit 1
fi

# --- 5. Trim + record content-addressed provenance ---

LAYOUT_GDS_SHA256="$(sha256_of "$COMMITTED_GDS")"
RTL_INPUT_SHA256="$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['provenance']['input']['content_hash'])" "$SYNTH_RESPONSE")"

python3 "$SCRIPT_DIR/lvs_report_trim.py" "$LVS_RESPONSE" "$LAYOUT_GDS_SHA256" "$RTL_INPUT_SHA256" "$GENERATED_REPORT"

if [[ "$MODE" == "update" || "$MODE" == "update-report" ]]; then
    cp "$GENERATED_REPORT" "$COMMITTED_REPORT"
    echo "=== LVS report written to ${COMMITTED_REPORT} (status: match, power_connectivity: match) ==="
    exit 0
fi

if [[ "$TARGET_MODE" == "target" ]]; then
    # Issue #259: a clean compare of an uncommitted layout against a freshly
    # regenerated reference. No committed counterpart to diff against --
    # print where the trimmed report landed and stop, having touched nothing
    # under layout/ or signoff/.
    echo "=== --target LVS measurement written to ${GENERATED_REPORT} (status: match, power_connectivity: match; read-only: nothing under layout/ or signoff/ was touched) ==="
    exit 0
fi

if [[ ! -f "$COMMITTED_REPORT" ]]; then
    echo "error: no committed LVS report at $COMMITTED_REPORT -- run '$0 --update' to create it" >&2
    exit 1
fi

status=0
if ! diff -u "$COMMITTED_REPORT" "$GENERATED_REPORT"; then
    echo "error: regenerated LVS report differs from the committed copy at $COMMITTED_REPORT" >&2
    status=1
fi

if [[ "$status" -ne 0 ]]; then
    echo "       run '$0 --update' and commit the result" >&2
    exit 1
fi

echo "=== committed LVS report matches regenerated output (reproducible, status: match, power_connectivity: match) ==="
