#!/usr/bin/env bash
# flow/drc.sh
#
# Run a full sky130 foundry-rule-deck DRC check (`klt drc`, klayout-tools)
# against the committed tile layout (`layout/logic_tile.gds`, from #9 /
# flow/layout.sh) and check the result against the committed report under
# layout/. This is the reproducibility harness for T1 item 3 (DRC clean)
# of docs/design-evidence-tiers.md in 2AMLogic/klayout-tools, per issue
# #11: "latest `klt drc` JSON report with `status: clean`, fresh
# (provenance matching current sources)." Mirrors flow/layout.sh's and
# flow/synth.sh's "regenerate from source every run" pattern.
#
# Scope note: this is DRC only -- a full foundry sky130 rule-deck check via
# `klt drc`'s default headless curated engine. It does NOT run LVS (a
# separate follow-on, issue #12) or re-derive the layout itself (that is
# flow/layout.sh's job; this script only checks the layout already
# committed under layout/). See layout/README.md for what the committed
# DRC report does and does not claim.
#
# Usage:
#   ./flow/drc.sh            # rerun DRC against the committed layout and
#                             # diff the (trimmed) report against the
#                             # committed copy under layout/. Exit 0 if
#                             # identical and clean; non-zero otherwise.
#   ./flow/drc.sh --update   # rerun DRC and overwrite the committed report.
#                             # Run this (and commit the result) after an
#                             # intentional layout change (i.e. after
#                             # `flow/layout.sh --update`).
#   ./flow/drc.sh --target <dir>
#                            # rerun DRC against <dir>/logic_tile.gds (a
#                             # layout outside layout/, e.g. a regenerated
#                             # one under flow/build/) -- issue #259.
#                             # Strictly READ-ONLY: refuses --update, skips
#                             # the committed-report diff and the `klt drc
#                             # --check` freshness cross-check (they have no
#                             # committed counterpart), writes the trimmed
#                             # report into flow/build/ only, prints where
#                             # it landed, and exits 0 on a clean result.
#                             # `--target <repo>/layout` is the default
#                             # spelled explicitly.
#
# Requires on $PATH: `klt` (klayout-tools). Requires a resolvable sky130A
# PDK install (`klt pdk find --pdk sky130A`; $PDK_ROOT/$PDK, volare, or
# ciel) -- `klt drc`'s curated sky130 deck is PDK-install-independent for
# the check itself, but `--pdk` is required up front to resolve/report the
# PDK the deck is being run against.
#
# Exit status: 0 iff `klt drc` reports `status: clean` and (in the default,
# non-`--update` mode) the regenerated report (after volatile-field
# trimming -- see flow/drc_report_trim.py) matches the committed copy; 3 if
# the committed report has drifted from re-derived provenance (surfaced via
# `klt drc --check`, run last as a freshness cross-check); non-zero
# otherwise. Under `--target <dir>` (issue #259) the committed-copy
# comparison and the freshness cross-check are skipped, so exit 0 means the
# target layout measured clean -- never that any committed evidence changed.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
# LAYOUT_DIR and BUILD_DIR are consumed by report_check.sh's
# select_target_layout / init_report_paths, not by this file's own body
# (same SC2034 situation as report_check.sh's own MODE); a directive
# covers the next command only, hence one per assignment.
# shellcheck disable=SC2034
LAYOUT_DIR="$REPO_ROOT/layout"
# shellcheck disable=SC2034
BUILD_DIR="$SCRIPT_DIR/build"
GDS_NAME="logic_tile.gds"
REPORT_NAME="logic_tile.drc.json"
DECK="sky130"
PDK_VARIANT="sky130A"

# shellcheck source=./report_check.sh
source "$SCRIPT_DIR/report_check.sh"

# Issue #259: --target points the measurement at a GDS outside layout/,
# strictly read-only (--update is refused before anything is created or
# written). Parse, normalization and the refusal are report_check.sh's
# select_target_layout, shared with flow/erc.sh.
select_target_layout "$@"

require_klt

# shellcheck source=./pdk_root.sh
source "$SCRIPT_DIR/pdk_root.sh"
# Same Docker-wrapper/plain-env accommodation as flow/lvs.sh and
# flow/sta-sweep.sh: klt builds after the #1901 fix write a real
# `provenance.pdk` (name/source/version) into every `klt drc` report, and
# that block's `source` string varies with how the PDK was resolved
# ("PDK_ROOT environment variable" vs "search root: ~/.volare") -- so the
# report's committed bytes are only reproducible when every invocation
# resolves the PDK the same way. export_pdk_root_if_unset makes this
# script's own invocation deterministic regardless of the operator's shell,
# leaving an explicit $PDK_ROOT configuration authoritative as before.
export_pdk_root_if_unset "$PDK_VARIANT"
require_pdk_resolvable "$PDK_VARIANT"

# Pin the PDK revision this run resolves against. On klt builds carrying the
# klayout-tools#1901 fix the written `provenance.pdk` block above now pins
# the PDK revision inside the committed report itself; on older builds
# `klt drc` still writes `provenance.pdk: null`, and even there this banner
# remains where a PDK swap becomes visible. See flow/tool_versions.sh
# (issue #34, T1 checklist item 9). Only the PDK half of the banner is
# printed: this script needs no `openroad`.
# shellcheck source=./tool_versions.sh
source "$SCRIPT_DIR/tool_versions.sh"
print_pdk_version_banner "$PDK_VARIANT"

# GDS/report paths (target mode's scratch copy under build/target/), the
# missing-GDS refusal and the repo-relative vs absolute TARGET_GDS choice
# are report_check.sh's init_report_paths, shared with flow/erc.sh.
init_report_paths

echo "=== klt drc ${GDS_NAME} (deck: ${DECK}) ==="
if ! ( cd "$REPO_ROOT" && klt drc "$TARGET_GDS" --deck "$DECK" --pdk "$PDK_VARIANT" --format json | tee "$RAW_REPORT" ); then
    echo "error: klt drc failed (see $RAW_REPORT)" >&2
    exit 1
fi

if ! python3 -c "import json,sys; sys.exit(0 if json.load(open('$RAW_REPORT')).get('status') == 'clean' else 1)"; then
    echo "error: klt drc did not report status 'clean' against ${GDS_NAME} (see $RAW_REPORT)" >&2
    exit 1
fi

# Trim volatile (tool-version) fields out of the response before
# comparing/committing -- see flow/drc_report_trim.py's own header comment.
python3 "$SCRIPT_DIR/drc_report_trim.py" "$RAW_REPORT" "$GENERATED_REPORT"

# --update write / --target read-only completion / missing committed
# report are report_check.sh's finish_report, shared with flow/erc.sh;
# it returns only in default check mode, for the diff and the freshness
# cross-check below.
finish_report

status=0
if ! diff -u "$COMMITTED_REPORT" "$GENERATED_REPORT"; then
    echo "error: regenerated report differs from the committed copy at $COMMITTED_REPORT" >&2
    status=1
fi

if [[ "$status" -ne 0 ]]; then
    echo "       layout changed (or the flow is non-reproducible) without regenerating the report -- run '$0 --update' and commit the result" >&2
    exit 1
fi

# Freshness cross-check: klt drc's own --check verb re-hashes the input
# layout and deck named in the committed report's provenance block and
# compares against the recorded content_hash values -- the mechanism this
# issue's "provenance ... so freshness is verifiable later" acceptance
# criterion relies on. Cheap mode only (no --rerun) here; a full re-run
# already happened above.
echo "=== klt drc --check ${REPORT_NAME} (provenance freshness) ==="
if ! ( cd "$REPO_ROOT" && klt drc --check "layout/${REPORT_NAME}" ); then
    echo "error: committed report at $COMMITTED_REPORT has drifted from its recorded provenance (content hash mismatch)" >&2
    exit 1
fi

echo "=== committed DRC report matches regenerated output (reproducible, clean, fresh) ==="
