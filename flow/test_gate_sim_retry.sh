#!/usr/bin/env bash
# flow/test_gate_sim_retry.sh (issue #453)
#
# Hermetic regression for the bounded retry around `ciel enable` in
# .github/workflows/gate-sim.yml's "Fetch pinned sky130_fd_sc_hd models
# (ciel, throwaway root)" step.
#
# The flake it guards: ciel downloads through httpx with the library's
# default 5 s read timeout and `ciel enable` exits 255 on any exception
# (ciel 3.0.1: __main__.py enable_cmd, github.py GitHubSession), so one
# stalled read failed the whole gate-sim lane for a PR that could not cause
# it (issue #453: PR #449, run 47760074578, 10 s into the step).
#
# Method, the flow/test_stale_base_gate.sh leg-2 idiom: the step's whole run
# block is extracted from the working-tree workflow with awk -- exactly the
# script the runner executes -- and replayed under the runner's shell flags
# (bash -e -o pipefail) with
#
#   - a Bash function `uvx` standing in for `ciel enable`. It appends its argv
#     to a log, fails its first $STUB_UVX_FAIL_TIMES calls with ciel's exit
#     status 255 (removing the version directory first, as ciel's fetch()
#     does on any download error) and lays out the flat model tree on every
#     later call; $STUB_UVX_CORRUPT names a model file to corrupt afterwards;
#   - a Bash function `sleep` that records its argument without waiting;
#   - a scratch $RUNNER_TEMP and $GITHUB_ENV;
#   - a scratch root holding a copy of flow/tool_versions.sh whose two
#     RECORDED_PDK_*_SHA256 values are rewritten to the stub files' hashes.
#     The acceptance direction (right bytes -> step passes -> PDK_ROOT
#     exported) cannot be reached against the real values, since fabricating
#     files that hash to them is the one thing sha256 prevents (the limit
#     sim/sdf_port_interconnect/test_pdk_gate.sh documents); the real
#     sha256sum runs unstubbed.
#
# What is pinned:
#   1. fails twice, then succeeds: exit 0, attempts 1-3 each announced once,
#      attempt 3 named as the one that succeeded, two 15 s waits;
#   2. always fails: non-zero exit after exactly three attempts, no wait
#      after the last one, PDK_ROOT never exported;
#   3. succeeds first time: exit 0, one attempt, no wait -- the normal CI
#      path is neither re-run nor slowed;
#   4. a hash mismatch after a successful fetch: non-zero exit after ONE
#      attempt -- the retry wraps only the download, never the hash checks --
#      and PDK_ROOT never exported (each model file corrupted in turn);
#   5. every attempt is the same pinned invocation (ciel version, revision,
#      library and root).
#
# Needs bash, awk, sed, grep and sha256sum only: no network, no uv, no PDK.
# Exit status: 0 iff every check passes; non-zero on any mismatch.

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
WORKFLOW=".github/workflows/gate-sim.yml"
STEP_NAME="Fetch pinned sky130_fd_sc_hd models (ciel, throwaway root)"

rc_all=0
ok()  { echo "ok   $1"; }
bad() { echo "FAIL $1"; rc_all=1; }
# same <description> <expected> <actual>
same() {
    if [[ "$2" == "$3" ]]; then ok "$1"; else bad "$1 (expected '$2', got '$3')"; fi
}

if ! T="$(mktemp -d)" || [[ -z "$T" ]]; then
    echo "test_gate_sim_retry: could not create scratch directory" >&2
    exit 1
fi
trap 'rm -rf "$T"' EXIT

# ---- the step's run block, exactly as the runner would execute it ---------
# Extract the run block: from the step's `run: |` to the first line dedented
# below the block-scalar content indentation, with that indentation stripped.
FETCH_RUN="$T/fetch-step.sh"
awk -v step="$STEP_NAME" '
  BEGIN { in_step = 0; in_run = 0; ci = -1 }
  !in_step && $0 == "      - name: " step { in_step = 1; next }
  in_step && !in_run && /^        run: \|/ { in_run = 1; next }
  in_run {
      if ($0 ~ /^[[:space:]]*$/) { print ""; next }
      n = match($0, /[^ ]/) - 1
      if (ci == -1) ci = n
      if (n < ci) exit
      print substr($0, ci + 1)
  }
' "$REPO/$WORKFLOW" >"$FETCH_RUN"
if [[ ! -s "$FETCH_RUN" ]] || ! grep -q 'ciel enable' "$FETCH_RUN" \
    || ! grep -q 'sha256sum -c' "$FETCH_RUN"; then
    bad "could not extract the fetch step's run block from $WORKFLOW (step renamed or re-shaped?)"
    echo "test_gate_sim_retry: FAIL"
    exit 1
fi

# ---- stubs inherited by Bash even when the scratch mount is noexec ---------
# Use stand-in pins so a real pin bump needs no test changes.
CIEL_VERSION="0.0.0-stub"
REV="deadbeefdeadbeefdeadbeefdeadbeefdeadbeef"
MODELS="stub sky130_fd_sc_hd cell models"
PRIMITIVES="stub sky130_fd_sc_hd primitives"

# The Bash process replaying the workflow calls these exported functions.
# shellcheck disable=SC2317
uvx() {
    printf '%s\n' "$*" >>"$STUB_CALLS" || return 1
    # Check the workflow's root and revision before touching the PDK tree.
    if [[ $# -ne 11 || "$5" != --pdk-root || "$6" != "$STUB_PDK_ROOT" ||
          "${11}" != "$STUB_PDK_REV" ]]; then
        echo "stub uvx: unexpected PDK root or revision" >&2
        return 2
    fi

    local revision_path="ciel/sky130/versions/$STUB_PDK_REV"
    local version_dir="$STUB_PDK_ROOT/$revision_path"
    local model_dir="$version_dir/sky130A/libs.ref/sky130_fd_sc_hd/verilog"
    local calls
    calls=$(wc -l <"$STUB_CALLS") || return 1
    if [[ "$calls" -le "$STUB_UVX_FAIL_TIMES" ]]; then
        rm -rf "$version_dir" || return 1
        echo "stub uvx: read timeout (simulated)"
        return 255
    fi

    mkdir -p "$model_dir" "$version_dir/sky130A/libs.tech" || return 1
    printf '%s\n' "$STUB_MODELS_BYTES" >"$model_dir/sky130_fd_sc_hd.v" || return 1
    printf '%s\n' "$STUB_PRIMITIVES_BYTES" >"$model_dir/primitives.v" || return 1
    case "$STUB_UVX_CORRUPT" in
        sky130_fd_sc_hd.v|primitives.v) printf 'x' >>"$model_dir/$STUB_UVX_CORRUPT" || return 1 ;;
    esac
    ln -sfn "$revision_path/sky130A" "$STUB_PDK_ROOT/sky130A" || return 1
    echo "Version $STUB_PDK_REV enabled for the sky130 PDK."
}

# shellcheck disable=SC2317
sleep() {
    printf '%s\n' "$*" >>"$STUB_SLEEPS"
}

# ---- scratch root: flow/tool_versions.sh with the stub files' hashes ------
MODELS_SHA="$(printf '%s\n' "$MODELS" | sha256sum | awk '{print $1}')"
PRIMITIVES_SHA="$(printf '%s\n' "$PRIMITIVES" | sha256sum | awk '{print $1}')"
mkdir -p "$T/root/flow"
sed -e "s/^RECORDED_PDK_MODELS_SHA256=.*/RECORDED_PDK_MODELS_SHA256=\"${MODELS_SHA}\"/" \
    -e "s/^RECORDED_PDK_PRIMITIVES_SHA256=.*/RECORDED_PDK_PRIMITIVES_SHA256=\"${PRIMITIVES_SHA}\"/" \
    "$REPO/flow/tool_versions.sh" >"$T/root/flow/tool_versions.sh"
rewritten="$(grep -c -e "=\"${MODELS_SHA}\"" -e "=\"${PRIMITIVES_SHA}\"" "$T/root/flow/tool_versions.sh")"
if [[ "$rewritten" -ne 2 ]]; then
    bad "the RECORDED_PDK_*_SHA256 rewrite of flow/tool_versions.sh matched ${rewritten} of 2 lines"
    echo "test_gate_sim_retry: FAIL"
    exit 1
fi

PDK_ROOT_DIR="$T/runner/pdk"
MODELS_DIR="$PDK_ROOT_DIR/sky130A/libs.ref/sky130_fd_sc_hd/verilog"
EXPECTED_ARGV="--from ciel==${CIEL_VERSION} ciel enable --pdk-root ${PDK_ROOT_DIR} --pdk-family sky130 -l sky130_fd_sc_hd ${REV}"

# run_step <fail_times> <corrupt-file|->: replay the extracted step against a
# fresh scratch runner. Combined output in $T/out, status in RC, the stub
# uvx argv log in $T/uvx.calls, the stub sleep log in $T/sleep.calls.
run_step() {
    RC=0
    rm -rf "$T/runner"
    mkdir -p "$T/runner"
    : >"$T/uvx.calls"
    : >"$T/sleep.calls"
    : >"$T/github_env"
    (
        cd "$T/root" || exit 1
        export -f uvx sleep || exit 1
        RUNNER_TEMP="$T/runner" GITHUB_ENV="$T/github_env" \
        CIEL_VERSION="$CIEL_VERSION" PDK_OPEN_PDKS_REV="$REV" \
        STUB_CALLS="$T/uvx.calls" STUB_SLEEPS="$T/sleep.calls" \
        STUB_PDK_ROOT="$PDK_ROOT_DIR" STUB_PDK_REV="$REV" \
        STUB_UVX_FAIL_TIMES="$1" STUB_UVX_CORRUPT="$2" \
        STUB_MODELS_BYTES="$MODELS" STUB_PRIMITIVES_BYTES="$PRIMITIVES" \
        BASH_ENV='' bash --noprofile --norc -eo pipefail "$FETCH_RUN"
    ) >"$T/out" 2>&1 || RC=$?
}

# lines <ERE>: the replay's output lines matching <ERE>
lines() { grep -E "$1" "$T/out"; }

# announced: the attempt numbers the step announced, space-separated
announced() {
    lines '^ciel enable: attempt [0-9]+ of 3$' | sed -E 's/^ciel enable: attempt ([0-9]+) of 3$/\1/' \
        | tr '\n' ' ' | sed 's/ $//'
}

# waited: the arguments the step passed to sleep, space-separated
waited() { tr '\n' ' ' <"$T/sleep.calls" | sed 's/ $//'; }

# ---- 1. fails twice, then succeeds -----------------------------------------
run_step 2 -
same "1: exit status" 0 "$RC"
same "1: attempts 1-3 are each announced exactly once" "1 2 3" "$(announced)"
same "1: the attempt that succeeded is named" \
     "ciel enable: attempt 3 of 3 succeeded" \
     "$(lines '^ciel enable: attempt [0-9]+ of 3 succeeded$')"
same "1: the two failed attempts each say they are retried" \
     "ciel enable: attempt 1 of 3 failed (exit 255); retrying in 15 s
ciel enable: attempt 2 of 3 failed (exit 255); retrying in 15 s" \
     "$(lines 'retrying in 15 s$')"
same "1: uvx ran three times, each with the same pinned argv" \
     "$EXPECTED_ARGV
$EXPECTED_ARGV
$EXPECTED_ARGV" "$(cat "$T/uvx.calls")"
same "1: waited 15 s twice, and not after the success" "15 15" "$(waited)"
same "1: PDK_ROOT exported once both hashes pass" "PDK_ROOT=${PDK_ROOT_DIR}" "$(cat "$T/github_env")"
same "1: the hash-checked models are the ones the last attempt fetched" "$MODELS" "$(cat "$MODELS_DIR/sky130_fd_sc_hd.v" 2>/dev/null)"
same "1: the hash-checked primitives are the ones the last attempt fetched" "$PRIMITIVES" "$(cat "$MODELS_DIR/primitives.v" 2>/dev/null)"

# ---- 2. always fails -------------------------------------------------------
run_step 99 -
if [[ $RC -ne 0 ]]; then ok "2: exit status $RC is non-zero"; else bad "2: step exited 0 although every attempt failed"; fi
same "2: attempts 1-3 are each announced exactly once (no fourth)" "1 2 3" "$(announced)"
same "2: the last failure says no attempt is left" \
     "ciel enable: attempt 3 of 3 failed (exit 255); no attempts left" \
     "$(lines 'no attempts left$')"
same "2: no attempt is reported as succeeded" "" "$(lines 'succeeded')"
same "2: uvx ran exactly three times" 3 "$(wc -l <"$T/uvx.calls")"
same "2: waited 15 s twice, and not after the last attempt" "15 15" "$(waited)"
same "2: PDK_ROOT is never exported" "" "$(grep '^PDK_ROOT=' "$T/github_env")"
same "2: the hash checks never run after a failed fetch (a fetch failure is never reported as model drift)" \
     "" "$(grep -E 'sha256sum: |: (OK|FAILED)$' "$T/out")"

# ---- 3. succeeds first time ------------------------------------------------
run_step 0 -
same "3: exit status" 0 "$RC"
same "3: one attempt announced" "1" "$(announced)"
same "3: attempt 1 named as the one that succeeded" \
     "ciel enable: attempt 1 of 3 succeeded" \
     "$(lines '^ciel enable: attempt [0-9]+ of 3 succeeded$')"
same "3: uvx ran once" "$EXPECTED_ARGV" "$(cat "$T/uvx.calls")"
same "3: no wait" "" "$(waited)"
same "3: PDK_ROOT exported" "PDK_ROOT=${PDK_ROOT_DIR}" "$(cat "$T/github_env")"

# ---- 4. a hash mismatch after a successful fetch is not retried -----------
for f in sky130_fd_sc_hd.v primitives.v; do
    run_step 0 "$f"
    if [[ $RC -ne 0 ]]; then ok "4 ($f): exit status $RC is non-zero"; else bad "4 ($f): step exited 0 on a hash mismatch"; fi
    same "4 ($f): one attempt announced -- the retry wraps only the download" "1" "$(announced)"
    same "4 ($f): uvx ran once" 1 "$(wc -l <"$T/uvx.calls")"
    same "4 ($f): no wait" "" "$(waited)"
    same "4 ($f): sha256sum reports the mismatched file" \
         "${MODELS_DIR}/${f}: FAILED" "$(lines ": FAILED$")"
    same "4 ($f): PDK_ROOT is never exported" "" "$(grep '^PDK_ROOT=' "$T/github_env")"
done

if [[ "$rc_all" -eq 0 ]]; then
    echo "test_gate_sim_retry: PASS"
else
    echo "test_gate_sim_retry: FAIL"
fi
exit "$rc_all"
