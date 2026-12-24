#!/usr/bin/env bash
# flow/test_report_check.sh: regression tests for the report_check.sh
# helpers (issue #265). Needs no klt/PDK/network: sha256_of runs against a
# temp file and a directory, the other negative paths run in subshells.
# Exit nonzero on any mismatch.
#
# The load-bearing case is sha256_of's exit status (PR #279 review): the
# hash command must be the function's last command so its failure reaches
# the caller. Under set -euo pipefail a driver that assigns
# V="$(sha256_of ...)" must abort on an existing-but-unreadable input --
# the echo-prefixed form returned echo's status (always 0) and recorded
# the empty "sha256:" string in a provenance field while every gate
# passed. A directory is used as the bad input because it exists but
# cannot be opened as a file for any uid, which is exactly the read
# failure an existence precheck cannot catch.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./report_check.sh
source "$HERE/report_check.sh"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
rc_all=0
ok() { echo "ok   $1"; }
bad() { echo "FAIL $1: $2"; rc_all=1; }

# sha256_of: value and format must equal the inline expression it replaced,
# byte-for-byte (PR #279 acceptance criterion), now including the failure
# path.
printf 'hello' > "$T/f"
want="sha256:$(python3 -c "import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())" "$T/f")"
got="$(sha256_of "$T/f")"
if [[ "$got" == "$want" && "$got" =~ ^sha256:[0-9a-f]{64}$ ]]; then
    ok "sha256_of value+format"
else
    bad "sha256_of value+format" "want $want got $got"
fi

out="$(sha256_of "$T" 2>/dev/null)"; src=$?
if [[ $src -ne 0 && -z "$out" ]]; then
    ok "sha256_of existing-but-unreadable input: rc=$src, no sha256: line"
else
    bad "sha256_of existing-but-unreadable input" "rc=$src out=$out"
fi

# The driver contract itself: under set -euo pipefail the assignment must
# abort, not continue past the failed hash.
assign_contract() (
    set -euo pipefail
    # shellcheck source=./report_check.sh
    . "$HERE/report_check.sh"
    # shellcheck disable=SC2034  # the assignment's exit status under set -e
    V="$(sha256_of "$T")"       # is the contract; the value is never read.
)
if assign_contract 2>/dev/null; then
    bad "set -e assignment aborts" "assignment continued past a failed hash"
else
    ok "set -e assignment aborts under set -euo pipefail"
fi

# The argument-position contract (issue #296; replay strengthened per
# issue #303): routed_checks.sh passed "$(sha256_of ...)" straight into
# lvs_report_trim.py / erc_report_trim.py. A command substitution in
# argument position never reaches set -e, so a failed hash passed the
# empty string through as layout_gds_sha256 /
# provenance.input.content_hash while every gate passed -- the same class
# the assignment contract above forecloses, reached through a different
# call shape.
#
# Per-statement isolation is the load-bearing property (issue #303): the
# original guard eval'd the extracted statements as one block, so under
# set -e the first failing statement aborted the whole replay and no later
# statement was ever reached -- re-introducing the #296 defect at the erc
# site left the suite green, and which site was guarded depended on file
# order. Each extracted statement therefore replays in its OWN subshell
# and is judged on its own.
#
# The per-statement assertion is "no consumer output", not "every
# statement fails": with GDS/SPEC set to directories every assignment
# statement fails on the hash (expected), but the invariant that matters
# is that no trim-script consumer ever receives a digest derived from a
# failed hash.
argument_contract() (
    set -euo pipefail
    # shellcheck source=./report_check.sh
    . "$HERE/report_check.sh"
    # Stub the trim-script consumers (invoked as `python3 <script>`) and
    # the read-only `klt --version` probe a consumer statement carries, so
    # the suite needs neither a trim script nor klt; sha256_of's own
    # `python3 -c` hashing call goes through to the real interpreter so the
    # hash genuinely fails on the directory input.
    # Invoked only via the eval'd statements below; shellcheck cannot see that.
    # shellcheck disable=SC2317
    python3() {
        if [[ "${1:-}" == "-c" ]]; then command python3 "$@"
        else echo "consumer saw args: $*"; fi
    }
    # shellcheck disable=SC2317
    klt() { echo "klt-stub 0.0"; }
    # Consumed by the eval'd statements below; shellcheck cannot see that.
    # shellcheck disable=SC2034
    SCRIPT_DIR="$HERE" BUILD_DIR="$T/build" TOP="t"
    # shellcheck disable=SC2034
    GDS="$T" SPEC="$T" RTL_HASH="unused"  # unreadable input = a directory
    # In per-statement isolation a consumer statement no longer sees an
    # earlier assignment's digest: pre-set the placeholders or set -u
    # aborts it on an unbound variable before the consumer stub runs --
    # a vacuous pass indistinguishable from the guard working.
    # shellcheck disable=SC2034
    GDS_SHA="fixture-placeholder" SPEC_SHA="fixture-placeholder"
    # Extract non-comment sha256_of-bearing statements (line continuations
    # joined), each prefixed with its first physical line number so a
    # failure names the site. The non-empty assertion keeps a future
    # extraction change that matches nothing from passing vacuously.
    lines=()
    mapfile -t lines < <(awk '
        { s = $0; lnr = NR
          while (s ~ /\\$/) { sub(/\\$/, "", s); if ((getline nxt) <= 0) break; s = s nxt }
          if (s ~ /^[[:space:]]*#/) next
          if (s ~ /sha256_of/) print lnr ":" s
        }' "$HERE/routed_checks.sh")
    if (( ${#lines[@]} == 0 )); then
        echo "FAIL argument_contract: extracted zero sha256_of statements from routed_checks.sh" >&2
        exit 1
    fi
    for entry in "${lines[@]}"; do
        lineno="${entry%%:*}"
        stmt="${entry#*:}"
        # shellcheck disable=SC2294  # replaying the driver's real statements is the test
        out_stmt="$(eval "$stmt" 2>/dev/null)" || :
        if [[ -n "$out_stmt" ]]; then
            echo "FAIL argument_contract: routed_checks.sh:$lineno reached a consumer on a failed hash: $out_stmt" >&2
            exit 1
        fi
    done
)
out="$(argument_contract 2>&1)"; src=$?
if [[ $src -eq 0 && -z "$out" ]]; then
    ok "argument-position sha256_of never reaches the trim-script consumer (per-statement replay)"
else
    bad "argument-position sha256_of replay" "rc=$src out=$out"
fi

# Static shape assertion (issue #303): the behavioural replay above is
# scoped to routed_checks.sh by its variable fixture, but sha256_of is
# called from every driver. Assert across every report_check.sh-sourcing
# driver under flow/ that every non-comment sha256_of call site is in
# VAR="$(sha256_of ...)" assignment form. No ordering or fixture
# dependence, and the file list comes from the grep itself rather than a
# hardcoded set of names, so a new driver is covered on arrival.
#
# Per-line policy (issue #309): the anchor admits leading whitespace and
# an optional local/declare prefix so an assignment inside an if block or
# function is not a false positive, and the greedy .* is closed off by
# rejecting any line that still carries sha256_of after the assignment's
# closing `)"` -- the regex alone would otherwise backtrack across
# `; cmd "$(sha256_of ...)"` and accept a compound statement.
shape_line_ok() {
    local line="$1"
    local re='^[[:space:]]*((local|declare)[[:space:]]+)?[A-Za-z_][A-Za-z0-9_]*[[:space:]]*=[[:space:]]*"\$\(sha256_of .*\)"[\\[:space:]]*$'
    [[ "$line" =~ $re ]] || return 1
    local rest="${line#*\)\"}"   # text after the first `)"`, i.e. past the assignment
    [[ "$rest" != *sha256_of* ]]
}
shape_contract() (
    set -euo pipefail
    self="$(basename "${BASH_SOURCE[0]}")"
    bad=0
    while IFS= read -r f; do
        base="$(basename "$f")"
        # report_check.sh defines sha256_of (no call sites) and this
        # harness is the checker itself; neither is a driver.
        if [[ "$base" == "report_check.sh" || "$base" == "$self" ]]; then continue; fi
        while IFS= read -r entry; do
            lineno="${entry%%:*}"
            line="${entry#*:}"
            # comment lines carry the policy, not a call shape
            if [[ "$line" =~ ^[[:space:]]*# ]]; then continue; fi
            if ! shape_line_ok "$line"; then
                echo "FAIL shape_contract: $base:$lineno sha256_of not in VAR=\"\$(sha256_of ...)\" assignment form" >&2
                bad=1
            fi
        done < <(grep -n 'sha256_of' "$f")
    done < <(grep -ln 'report_check\.sh' "$HERE"/*.sh)
    exit "$bad"
)
out="$(shape_contract 2>&1)"; src=$?
if [[ $src -eq 0 && -z "$out" ]]; then
    ok "sha256_of call sites across all report_check.sh drivers are in assignment form"
else
    bad "sha256_of assignment-form shape across drivers" "rc=$src out=$out"
fi

# shape_line_ok probes (issue #309): the per-line policy must accept the
# shapes the column-0-only anchor false-positived on (indented, local- and
# declare-prefixed, continuation) and must still reject bare argument
# position and the compound statement shapes the greedy .* used to accept.
# Probe lines are intentionally literal data (no expansion); shellcheck
# cannot see that each is fed to the shape policy as text, not run.
# shellcheck disable=SC2016
while IFS='|' read -r expect desc line; do
    if shape_line_ok "$line"; then got=pass; else got=fail; fi
    if [[ "$got" == "$expect" ]]; then
        ok "shape_line_ok $desc"
    else
        bad "shape_line_ok $desc" "expected $expect, got $got"
    fi
done <<'EOF'
pass|column-0 assignment|GDS_SHA="$(sha256_of "$GDS")"
pass|indented assignment|    GDS_SHA="$(sha256_of "$GDS")"
pass|local-prefixed assignment|local GDS_SHA="$(sha256_of "$GDS")"
pass|declare-prefixed assignment|declare GDS_SHA="$(sha256_of "$GDS")"
pass|continuation line|GDS_SHA="$(sha256_of "$GDS")" \
pass|nested substitution|X="$(sha256_of "$(dirname "$F")/g")"
fail|bare argument position|python3 trim.py "$(sha256_of "$SPEC")"
fail|compound ; second call|X="$(sha256_of a)"; python3 trim.py "$(sha256_of b)"
fail|compound env-prefix call|X="$(sha256_of a)" python3 trim.py "$(sha256_of b)"
EOF

# parse_update_mode: check (no argument), update (--update), and the
# negative path (usage line + exit 1).
m="$(parse_update_mode; echo "$MODE")"
if [[ "$m" == "check" ]]; then ok "parse_update_mode default -> check"; else bad "parse_update_mode default" "got $m"; fi
m="$(parse_update_mode --update; echo "$MODE")"
if [[ "$m" == "update" ]]; then ok "parse_update_mode --update -> update"; else bad "parse_update_mode --update" "got $m"; fi
out="$(parse_update_mode --bogus 2>&1)"; src=$?
if [[ $src -eq 1 && "$out" == "usage: $0 [--update]" ]]; then
    ok "parse_update_mode bad arg -> usage, rc=1"
else
    bad "parse_update_mode bad arg" "rc=$src out=$out"
fi

# require_klt: negative path in a subshell with klt stripped from PATH.
out="$(PATH=/nonexistent require_klt 2>&1)"; src=$?
if [[ $src -eq 1 && "$out" == "error: klt not found on PATH" ]]; then
    ok "require_klt off PATH -> message, rc=1"
else
    bad "require_klt off PATH" "rc=$src out=$out"
fi

# target_dir_arg / parse_target_update_mode / resolve_target_mode
# (issue #370): the shared --target validation. The load-bearing case is
# the empty operand: the pre-#370 drivers stored it and later treated it
# as an omitted flag, so an empty shell variable in a write-mode
# invocation refreshed the committed layout.
TARGET_DIR=""
target_dir_arg "$T"
if [[ "$TARGET_DIR" == "$T" ]]; then
    ok "target_dir_arg records the operand"
else
    bad "target_dir_arg records the operand" "got ${TARGET_DIR:-<unset>}"
fi
out="$(TARGET_DIR="" target_dir_arg "" 2>&1)"; src=$?
if [[ $src -eq 1 && "$out" == *"non-empty directory"* ]]; then
    ok "target_dir_arg empty operand -> directory diagnostic, rc=1"
else
    bad "target_dir_arg empty operand" "rc=$src out=$out"
fi
out="$(TARGET_DIR="$T" target_dir_arg "$T" 2>&1)"; src=$?
if [[ $src -eq 1 && "$out" == "error: --target given twice" ]]; then
    ok "target_dir_arg second --target -> refused"
else
    bad "target_dir_arg second --target" "rc=$src out=$out"
fi
out="$(TARGET_DIR="" target_dir_arg "$T/missing" 2>&1)"; src=$?
if [[ $src -eq 1 && "$out" == *"does not exist"* ]]; then
    ok "target_dir_arg nonexistent directory -> diagnostic, rc=1"
else
    bad "target_dir_arg nonexistent directory" "rc=$src out=$out"
fi

parse_target_update_mode
if [[ "$MODE" == "check" && -z "$TARGET_DIR" ]]; then
    ok "parse_target_update_mode default -> check"
else
    bad "parse_target_update_mode default" "mode=$MODE target=${TARGET_DIR:-<unset>}"
fi
parse_target_update_mode --update
if [[ "$MODE" == "update" ]]; then
    ok "parse_target_update_mode --update -> update"
else
    bad "parse_target_update_mode --update" "mode=$MODE"
fi
mkdir -p "$T/tlayout"
parse_target_update_mode --target "$T/tlayout"
if [[ "$MODE" == "check" && "$TARGET_DIR" == "$T/tlayout" ]]; then
    ok "parse_target_update_mode --target <dir> recorded"
else
    bad "parse_target_update_mode --target" "mode=$MODE target=${TARGET_DIR:-<unset>}"
fi
out="$(parse_target_update_mode --target "" 2>&1)"; src=$?
if [[ $src -eq 1 && "$out" == *"non-empty directory"* ]]; then
    ok "parse_target_update_mode empty --target operand -> diagnostic, rc=1"
else
    bad "parse_target_update_mode empty --target" "rc=$src out=$out"
fi
out="$(parse_target_update_mode --bogus 2>&1)"; src=$?
if [[ $src -eq 1 && "$out" == "usage: $0 [--target <dir>] [--update]" ]]; then
    ok "parse_target_update_mode bad arg -> usage, rc=1"
else
    bad "parse_target_update_mode bad arg" "rc=$src out=$out"
fi

# resolve_target_mode: the committed-layout alias collapses to the
# default; any other directory becomes target mode, absolutized.
# Consumed by the sourced resolve_target_mode, which standalone
# analysis cannot see.
# shellcheck disable=SC2034
REPO_ROOT="$T"
mkdir -p "$T/layout" "$T/other"
TARGET_DIR="$T/layout"; resolve_target_mode
if [[ "$TARGET_MODE" == "default" && -z "$TARGET_DIR" ]]; then
    ok "resolve_target_mode committed-layout alias -> default"
else
    bad "resolve_target_mode committed-layout alias" "mode=$TARGET_MODE target=${TARGET_DIR:-<unset>}"
fi
TARGET_DIR="$T/other/"; resolve_target_mode
if [[ "$TARGET_MODE" == "target" && "$TARGET_DIR" == "$T/other" ]]; then
    ok "resolve_target_mode other directory -> target, absolutized"
else
    bad "resolve_target_mode other directory" "mode=$TARGET_MODE target=${TARGET_DIR:-<unset>}"
fi
TARGET_DIR=""; resolve_target_mode
if [[ "$TARGET_MODE" == "default" && -z "$TARGET_DIR" ]]; then
    ok "resolve_target_mode omitted -> default"
else
    bad "resolve_target_mode omitted" "mode=$TARGET_MODE target=${TARGET_DIR:-<unset>}"
fi

# select_target_layout / init_report_paths / finish_report (issue #424):
# the --target/--update GDS-report lifecycle flow/drc.sh and flow/erc.sh
# share, hoisted whole the way #265/#370 hoisted its parsing half. The
# helpers exit on every refusal and on each completed mode, so each case
# runs in its own command-substitution subshell against a fixture repo:
# $T/layout is the committed layout, $T/other a --target directory,
# $T/empty a directory without the GDS, $T/flow/build the BUILD_DIR.
printf 'gds' > "$T/layout/logic_tile.gds"
printf 'gds' > "$T/other/logic_tile.gds"
mkdir -p "$T/empty"
rm -rf "$T/flow"
# fixture <target-mode> <layout-dir> <command...>: run a helper with the
# driver-side variables the helpers consume, as plain assignments on
# purpose -- a prefix assignment on a function call (`VAR=x func`) is
# restored when the function returns, so the caller's echo after the call
# would not see an input the helper leaves untouched (LAYOUT_DIR in
# default mode). Always invoked inside a command-substitution subshell,
# so nothing leaks into this script's own shell. The inputs are consumed
# by the sourced helpers, which standalone analysis cannot see.
# shellcheck disable=SC2034
fixture() {
    local in_mode="$1" in_layout="$2"; shift 2
    REPO_ROOT="$T"
    BUILD_DIR="$T/flow/build"
    GDS_NAME="logic_tile.gds"
    REPORT_NAME="logic_tile.x.json"
    TARGET_MODE="$in_mode"
    LAYOUT_DIR="$in_layout"
    "$@"
}

got="$(fixture default "$T/layout" select_target_layout --update; echo "$MODE|$TARGET_MODE|$LAYOUT_DIR")"
if [[ "$got" == "update|default|$T/layout" ]]; then
    ok "select_target_layout --update -> update mode on the default layout"
else
    bad "select_target_layout --update" "got $got"
fi
got="$(fixture default "$T/layout" select_target_layout --target "$T/other/"; echo "$MODE|$TARGET_MODE|$LAYOUT_DIR")"
if [[ "$got" == "check|target|$T/other" ]]; then
    ok "select_target_layout --target <dir> -> target mode, LAYOUT_DIR switched (absolutized)"
else
    bad "select_target_layout --target <dir>" "got $got"
fi
got="$(fixture default "$T/layout" select_target_layout --target "$T/layout"; echo "$MODE|$TARGET_MODE|$LAYOUT_DIR")"
if [[ "$got" == "check|default|$T/layout" ]]; then
    ok "select_target_layout --target <repo>/layout -> default, LAYOUT_DIR unchanged"
else
    bad "select_target_layout --target <repo>/layout" "got $got"
fi
out="$(fixture default "$T/layout" select_target_layout --target "$T/other" --update 2>&1)"; src=$?
if [[ $src -eq 1 && "$out" == "error: --target is read-only"*"drop --update" ]]; then
    ok "select_target_layout --target + --update -> read-only refusal, rc=1"
else
    bad "select_target_layout --target + --update" "rc=$src out=$out"
fi
out="$(fixture default "$T/layout" select_target_layout --target "$T/nope" 2>&1)"; src=$?
if [[ $src -eq 1 && "$out" == *"does not exist"* ]]; then
    ok "select_target_layout nonexistent --target dir -> refused by target_dir_arg, rc=1"
else
    bad "select_target_layout nonexistent --target dir" "rc=$src out=$out"
fi

got="$(fixture default "$T/layout" init_report_paths && \
       echo "$COMMITTED_GDS|$COMMITTED_REPORT|$RAW_REPORT|$GENERATED_REPORT|$TARGET_GDS")"
want="$T/layout/logic_tile.gds|$T/layout/logic_tile.x.json|$T/flow/build/logic_tile.x.json.raw|$T/flow/build/logic_tile.x.json|layout/logic_tile.gds"
if [[ "$got" == "$want" ]]; then
    ok "init_report_paths default -> committed/raw/generated paths, repo-relative TARGET_GDS"
else
    bad "init_report_paths default" "want $want got $got"
fi
got="$(fixture target "$T/other" init_report_paths && echo "$GENERATED_REPORT|$TARGET_GDS")"
if [[ "$got" == "$T/flow/build/target/logic_tile.x.json|$T/other/logic_tile.gds" && -d "$T/flow/build/target" ]]; then
    ok "init_report_paths target -> scratch under build/target/ (created), absolute TARGET_GDS"
else
    bad "init_report_paths target" "got $got"
fi
out="$(fixture default "$T/empty" init_report_paths 2>&1)"; src=$?
if [[ $src -eq 1 && "$out" == "error: no committed GDS at $T/empty/logic_tile.gds -- run flow/layout.sh --update first" ]]; then
    ok "init_report_paths default, missing GDS -> committed-GDS diagnostic, rc=1"
else
    bad "init_report_paths default, missing GDS" "rc=$src out=$out"
fi
out="$(fixture target "$T/empty" init_report_paths 2>&1)"; src=$?
if [[ $src -eq 1 && "$out" == "error: no logic_tile.gds in the --target directory $T/empty" ]]; then
    ok "init_report_paths target, missing GDS -> --target directory diagnostic, rc=1"
else
    bad "init_report_paths target, missing GDS" "rc=$src out=$out"
fi

# finish_fixture <target-mode> <mode>: finish_report between a generated
# and a committed fixture report; the subshell is what contains its exit.
finish_fixture() (
    TARGET_MODE="$1" MODE="$2" GENERATED_REPORT="$T/gen.json" \
        COMMITTED_REPORT="$T/committed.json" finish_report
)
printf 'generated' > "$T/gen.json"
rm -f "$T/committed.json"
out="$(finish_fixture default update 2>&1)"; src=$?
if [[ $src -eq 0 && "$out" == "=== report written to $T/committed.json ===" \
      && "$(cat "$T/committed.json" 2>/dev/null)" == "generated" ]]; then
    ok "finish_report --update -> copies over the committed report, exit 0"
else
    bad "finish_report --update" "rc=$src out=$out"
fi
rm -f "$T/committed.json"
out="$(finish_fixture target check 2>&1)"; src=$?
if [[ $src -eq 0 && "$out" == *"=== --target measurement written to $T/gen.json (read-only: nothing under layout/ or signoff/ was touched) ==="* \
      && ! -e "$T/committed.json" ]]; then
    ok "finish_report --target -> read-only completion printed, exit 0, nothing committed"
else
    bad "finish_report --target" "rc=$src out=$out"
fi
out="$(finish_fixture default check 2>&1)"; src=$?
if [[ $src -eq 1 && "$out" == *"error: no committed report at $T/committed.json -- run '$0 --update' to create it"* ]]; then
    ok "finish_report default, no committed report -> refused before the diff, rc=1"
else
    bad "finish_report default, no committed report" "rc=$src out=$out"
fi
printf 'committed' > "$T/committed.json"
out="$(finish_fixture default check 2>&1)"; src=$?
if [[ $src -eq 0 && -z "$out" && "$(cat "$T/committed.json")" == "committed" ]]; then
    ok "finish_report default, committed report present -> returns silently for the driver's diff"
else
    bad "finish_report default, committed report present" "rc=$src out=$out"
fi

# Drift guard (issue #424), same shape as shape_contract above: flow/drc.sh
# and flow/erc.sh must run the lifecycle through the three helpers and carry
# none of the former hand-copied blocks, so a change to the refusal, the
# scratch-path isolation or the completion message stays a one-file edit.
lifecycle_contract() (
    set -euo pipefail
    bad=0
    for base in drc.sh erc.sh; do
        f="$HERE/$base"
        for helper in select_target_layout init_report_paths finish_report; do
            n="$(grep -c -E "^${helper}([[:space:]]|$)" "$f" || true)"
            if [[ "$n" -ne 1 ]]; then
                echo "FAIL lifecycle_contract: $base calls $helper $n times (want exactly 1)" >&2
                bad=1
            fi
        done
        if grep -q -e '--target is read-only' -e 'in the --target directory' \
                  -e 'no committed GDS at' -e 'no committed report at' \
                  -e '--target measurement written to' -e 'report written to' "$f"; then
            echo "FAIL lifecycle_contract: $base re-inlines a block report_check.sh owns" >&2
            bad=1
        fi
    done
    exit "$bad"
)
out="$(lifecycle_contract 2>&1)"; src=$?
if [[ $src -eq 0 && -z "$out" ]]; then
    ok "drc.sh/erc.sh run the --target/--update lifecycle through the shared helpers only"
else
    bad "lifecycle helper contract across drc.sh/erc.sh" "rc=$src out=$out"
fi

exit "$rc_all"
