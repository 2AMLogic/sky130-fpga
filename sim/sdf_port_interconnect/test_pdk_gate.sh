#!/usr/bin/env bash
# sim/sdf_port_interconnect/test_pdk_gate.sh (issue #269)
#
# Hermetic regression for run.sh's PDK-model resolution gate -- in particular
# the relaxed half added for CI: after the four path-pinned candidates miss,
# a flat-layout model directory (<root>/sky130A/libs.ref/sky130_fd_sc_hd/
# verilog) is accepted only when BOTH sky130_fd_sc_hd.v and primitives.v
# sha256-match flow/tool_versions.sh's recorded values.
#
# What the refusal direction proves hermetically against the committed
# digests: a wrong-hash flat directory (two of them, with different wrong
# bytes, or no models at all) must FAIL the run with the named
# pinned-revision error -- never a warning and never a substitution -- while
# the path-pinned candidates keep working exactly as before.
#
# The acceptance direction against the committed digests cannot be faked:
# fabricating files that hash to the recorded values is the one thing sha256
# prevents, so a hash-matching flat directory accepted by the real pair is
# exercised end-to-end by the gate-sim workflow step that runs the fixture
# against the fetched ciel models. What is proven here instead (issue #450)
# is the shared content check and both drivers' use of it, against a
# FABRICATED recorded pair: flow/tool_versions.sh's sky130_pdk_models_match
# reads the pair at call time, so checks 8-11 override the two variables for
# one call, and checks 12-14 bake the fabricated pair into a scratch copy of
# that one file and run both drivers -- this one and
# flow/tile-functional-verification.sh -- from a scratch tree that is
# otherwise a byte copy of the committed scripts. That covers a complete
# match, a mismatch in either file, a missing file, and the defect #450
# fixed: a matching pair under a path containing a literal backslash, which
# the inline `sha256sum FILE | cut` / `| awk` copies both drivers carried
# refused, because sha256sum marks a file name it has to escape with a
# leading backslash on the output line.
#
# Needs no iverilog, no klt and no PDK: a stub simulator pair is put on PATH
# via ICARUS13_BIN_DIR so run.sh's Icarus leg passes and the PDK leg is what
# is under test. Runs serially; finishes in seconds.
#
# Exit status: 0 iff every check passes; non-zero on any mismatch.

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"

rc_all=0
ok()  { echo "ok   $1"; }
bad() { echo "FAIL $1"; rc_all=1; }

T="$(mktemp -d)"
trap 'rm -rf "$T"' EXIT

source "$REPO/flow/tool_versions.sh"

# Stub simulators: -V reports 13.0 so resolve_icarus13() accepts the stub;
# a real compile/vvp invocation succeeds silently (the tests below assert on
# the PDK-resolution behaviour, which happens before either matters).
mkdir -p "$T/bin"
printf '#!/usr/bin/env bash\nif [[ "$1" == "-V" ]]; then echo "Icarus Verilog version 13.0 (stable) (v13_0)"; fi\nexit 0\n' >"$T/bin/iverilog"
printf '#!/usr/bin/env bash\nexit 0\n' >"$T/bin/vvp"
chmod +x "$T/bin/iverilog" "$T/bin/vvp"

FAKE_HOME="$T/fakehome"
mkdir -p "$FAKE_HOME"

# mk_flat <dir> <models-bytes> <primitives-bytes>: lay out a flat ciel model
# directory with the given file contents (their sha256 is therefore under
# the test's control).
mk_flat() {
    local d="$1/sky130A/libs.ref/sky130_fd_sc_hd/verilog"
    mkdir -p "$d"
    printf '%s' "$2" >"$d/sky130_fd_sc_hd.v"
    printf '%s' "$3" >"$d/primitives.v"
}

# digest <file>: sha256 over the file's bytes from an independent oracle, so
# a sha256sum output-escaping regression in the code under test (or in a
# sha256sum-based expectation) cannot hide.
digest() {
    python3 -c "import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())" "$1"
}

# run_fixture: run.sh under the hermetic environment; stdout/stderr in
# $T/out / $T/err, status in $RC.
run_fixture() {
    RC=0
    ( cd "$REPO" \
      && HOME="$FAKE_HOME" ICARUS13_BIN_DIR="$T/bin" \
         env ${PDK_ROOT:+PDK_ROOT="$PDK_ROOT"} \
         ./sim/sdf_port_interconnect/run.sh ) \
      >"$T/out" 2>"$T/err" || RC=$?
}

REFUSAL="error: the pinned sky130A revision was not found."

# ---- 1. wrong-hash flat directory: must refuse, naming the mismatch -------
WRONG_ROOT="$T/wrong-hash"
mk_flat "$WRONG_ROOT" "not the real cell models" "not the real primitives"
# sanity: the fabricated bytes must genuinely differ from the recorded hashes
if [[ "$(sha256sum "$WRONG_ROOT/sky130A/libs.ref/sky130_fd_sc_hd/verilog/sky130_fd_sc_hd.v" | awk '{print $1}')" \
      == "$RECORDED_PDK_MODELS_SHA256" ]]; then
    bad "test bug: fabricated models hash to the recorded value"
fi

PDK_ROOT="$WRONG_ROOT" run_fixture
if [[ $RC -ne 0 ]]; then ok "wrong-hash flat dir refused (rc=$RC)"; else bad "wrong-hash flat dir ACCEPTED"; fi
if grep -qF "$REFUSAL" "$T/err"; then
    ok "wrong-hash refusal is the named pinned-revision error"
else
    bad "wrong-hash refusal missing the named error (fail, not warn)"
fi
if grep -q "refused on hash mismatch" "$T/err"; then
    ok "refusal names the refused directory"
else
    bad "refusal does not name the refused directory"
fi
if grep -q "cell models" "$T/out"; then
    bad "run proceeded past resolution despite the hash mismatch"
else
    ok "no simulation ran past the refused resolution"
fi

# ---- 2. second both-files-wrong flat dir (different bytes): refuse once ----
# Like check 1 but with different fabricated bytes, and asserting the
# refusal appears exactly once; a true models-match/primitives-wrong case
# cannot be built hermetically (see the header note above).
WRONG2_ROOT="$T/wrong-hash-2"
mk_flat "$WRONG2_ROOT" "not the real cell models" "not the real primitives either"
PDK_ROOT="$WRONG2_ROOT" run_fixture
if [[ $RC -ne 0 && "$(grep -cF "$REFUSAL" "$T/err")" -eq 1 ]]; then
    ok "second both-files-wrong flat dir refused exactly once"
else
    bad "second both-files-wrong flat dir not refused cleanly (rc=$RC)"
fi

# ---- 3. PDK_ROOT set but holds no models: the named refusal, not a crash ---
EMPTY_ROOT="$T/empty"
mkdir -p "$EMPTY_ROOT"
PDK_ROOT="$EMPTY_ROOT" run_fixture
if [[ $RC -ne 0 && "$(grep -cF "$REFUSAL" "$T/err")" -eq 1 ]]; then
    ok "empty PDK_ROOT refused with the named error"
else
    bad "empty PDK_ROOT not refused with the named error (rc=$RC)"
fi

# ---- 4. PDK_ROOT unset entirely: still the named error --------------------
unset PDK_ROOT
run_fixture
if [[ $RC -ne 0 && "$(grep -cF "$REFUSAL" "$T/err")" -eq 1 ]]; then
    ok "unset PDK_ROOT refused with the named error"
else
    bad "unset PDK_ROOT not refused with the named error (rc=$RC)"
fi

# ---- 5. path-pinned candidates are unchanged: accepted WITHOUT hashes -----
# A versions/<PDK_SHA>/ tree whose model files are deliberately wrong must
# still resolve (the path encodes the revision); run.sh then proceeds past
# resolution (and fails later on the stub-simulator transcripts, which is
# expected here). The assertions are: the banner names the pinned path, and
# the refusal never fires.
PINNED_ROOT="$T/pinned"
d="$PINNED_ROOT/sky130/versions/${RECORDED_PDK_VERSION##* }/sky130A/libs.ref/sky130_fd_sc_hd/verilog"
mkdir -p "$d"
printf 'wrong bytes, but the path is pinned\n' >"$d/sky130_fd_sc_hd.v"
printf 'wrong bytes, but the path is pinned\n' >"$d/primitives.v"
PDK_ROOT="$PINNED_ROOT" run_fixture
if grep -qF "cell models      : $d" "$T/out"; then
    ok "path-pinned candidate accepted without a hash check (unchanged)"
else
    bad "path-pinned candidate no longer resolves from its path"
fi
if grep -qF "$REFUSAL" "$T/err"; then
    bad "path-pinned candidate was refused"
else
    ok "path-pinned candidate not refused"
fi

# ---- 6. strict-refusal text still documents how to satisfy the gate -------
PDK_ROOT="$EMPTY_ROOT" run_fixture
if grep -q "hash-matching flat" "$T/err"; then
    ok "refusal text mentions the hash-matching flat-layout option"
else
    bad "refusal text no longer mentions the hash-matching flat-layout option"
fi

# ---- 7. wrong-hash flat dir under a backslash path: refused, digests bare --
# sha256sum escapes a file name containing a backslash and prefixes its
# output line with a backslash. The refusal must still fire and the
# observed digests it reports must be the bare hex (issue #450: the inline
# `sha256sum FILE | awk` copy carried that escaping backslash into the
# pair it compared and printed).
BS_ROOT="$T/back\\slash"
mk_flat "$BS_ROOT" "not the real cell models" "not the real primitives"
BS_V="$BS_ROOT/sky130A/libs.ref/sky130_fd_sc_hd/verilog"
PDK_ROOT="$BS_ROOT" run_fixture
if [[ $RC -ne 0 && "$(grep -cF "$REFUSAL" "$T/err")" -eq 1 ]]; then
    ok "wrong-hash flat dir under a backslash path refused with the named error"
else
    bad "wrong-hash flat dir under a backslash path not refused with the named error (rc=$RC)"
fi
if grep -qF "refused on hash mismatch: $BS_V" "$T/err" \
   && grep -qF "its models:  sha256 $(digest "$BS_V/sky130_fd_sc_hd.v") $(digest "$BS_V/primitives.v")" "$T/err"; then
    ok "that refusal names the directory and the bare observed digests"
else
    bad "that refusal does not report the directory and the bare observed digests"
fi

# ---- 8-11. the shared content check, against a fabricated recorded pair ----
# sky130_pdk_models_match (flow/tool_versions.sh) is the one digest
# calculation both drivers use (issue #450). It reads the recorded pair at
# call time, so `RECORDED_...=<hex> sky130_pdk_models_match <dir>` exercises
# the acceptance direction with fabricated bytes; checks 1-7 ran against the
# committed pair and are not affected.
GOOD_ROOT="$T/good"
mk_flat "$GOOD_ROOT" "fabricated cell models" "fabricated primitives"
GOOD_V="$GOOD_ROOT/sky130A/libs.ref/sky130_fd_sc_hd/verilog"
GOOD_M="$(digest "$GOOD_V/sky130_fd_sc_hd.v")"
GOOD_P="$(digest "$GOOD_V/primitives.v")"

# gate <recorded models> <recorded primitives> <dir>: the shared check
# against that recorded pair -- rc 0 means accepted; the pair it observed
# and printed is left in GATE_OBSERVED.
gate() {
    GATE_OBSERVED="$(RECORDED_PDK_MODELS_SHA256="$1" RECORDED_PDK_PRIMITIVES_SHA256="$2" \
        sky130_pdk_models_match "$3")"
}

# ---- 8. complete matching pair: accepted, the observed pair printed -------
if gate "$GOOD_M" "$GOOD_P" "$GOOD_V" && [[ "$GATE_OBSERVED" == "$GOOD_M $GOOD_P" ]]; then
    ok "matching pair accepted; observed pair printed"
else
    bad "matching pair not accepted cleanly (observed='$GATE_OBSERVED')"
fi

# ---- 9. a mismatch in either file: refused, the observed pair printed -----
for which in models primitives; do
    BAD_ROOT="$T/bad-$which"
    BAD_V="$BAD_ROOT/sky130A/libs.ref/sky130_fd_sc_hd/verilog"
    if [[ "$which" == models ]]; then
        mk_flat "$BAD_ROOT" "other cell models" "fabricated primitives"
        want="$(digest "$BAD_V/sky130_fd_sc_hd.v") $GOOD_P"
    else
        mk_flat "$BAD_ROOT" "fabricated cell models" "other primitives"
        want="$GOOD_M $(digest "$BAD_V/primitives.v")"
    fi
    if ! gate "$GOOD_M" "$GOOD_P" "$BAD_V" && [[ "$GATE_OBSERVED" == "$want" ]]; then
        ok "$which mismatch refused; observed pair printed"
    else
        bad "$which mismatch not refused cleanly (observed='$GATE_OBSERVED')"
    fi
done

# ---- 10. an incomplete pair (either file missing): refused ----------------
MISS_ROOT="$T/missing"
MISS_V="$MISS_ROOT/sky130A/libs.ref/sky130_fd_sc_hd/verilog"
for f in sky130_fd_sc_hd.v primitives.v; do
    mk_flat "$MISS_ROOT" "fabricated cell models" "fabricated primitives"
    rm "$MISS_V/$f"
    if ! gate "$GOOD_M" "$GOOD_P" "$MISS_V"; then
        ok "pair without $f refused"
    else
        bad "pair without $f accepted"
    fi
done

# ---- 11. under a path containing a literal backslash ----------------------
# The defect #450 fixed: the inline copies hashed by naming the file, so a
# matching pair here was refused and a mismatch was reported with an extra
# backslash on each digest.
BS_GOOD="$T/back\\slash-good"
BS_GOOD_V="$BS_GOOD/sky130A/libs.ref/sky130_fd_sc_hd/verilog"
mk_flat "$BS_GOOD" "fabricated cell models" "fabricated primitives"
if gate "$GOOD_M" "$GOOD_P" "$BS_GOOD_V" && [[ "$GATE_OBSERVED" == "$GOOD_M $GOOD_P" ]]; then
    ok "matching pair under a backslash path accepted; observed pair is bare hex"
else
    bad "matching pair under a backslash path not accepted cleanly (observed='$GATE_OBSERVED')"
fi
BS_BAD="$T/back\\slash-bad"
BS_BAD_V="$BS_BAD/sky130A/libs.ref/sky130_fd_sc_hd/verilog"
mk_flat "$BS_BAD" "other cell models" "fabricated primitives"
if ! gate "$GOOD_M" "$GOOD_P" "$BS_BAD_V" \
   && [[ "$GATE_OBSERVED" == "$(digest "$BS_BAD_V/sky130_fd_sc_hd.v") $GOOD_P" ]]; then
    ok "mismatching pair under a backslash path refused; observed pair is bare hex"
else
    bad "mismatching pair under a backslash path not refused cleanly (observed='$GATE_OBSERVED')"
fi

# ---- 12-14. both entry points, from a scratch tree with the fabricated pair
# run.sh and flow/tile-functional-verification.sh read the recorded pair by
# sourcing flow/tool_versions.sh themselves, so that one file is copied with
# the fabricated pair in place of the committed one, and both drivers run
# from a scratch tree that is otherwise a byte copy of the committed
# scripts. Each names the directory it selected before it needs anything
# beyond that: run.sh stops at its first missing case SDF, and
# KLT_FV_CMD=false ends the tile harness at its first klt leg.
S="$T/scratch"
mkdir -p "$S/sim/sdf_port_interconnect"
tar -C "$REPO" -cf - flow/tool_versions.sh flow/pdk_root.sh \
        flow/tile-functional-verification.sh | tar -C "$S" -xf -
cp "$HERE/run.sh" "$S/sim/sdf_port_interconnect/run.sh"
sed -i -e "s/^RECORDED_PDK_MODELS_SHA256=.*/RECORDED_PDK_MODELS_SHA256=\"$GOOD_M\"/" \
       -e "s/^RECORDED_PDK_PRIMITIVES_SHA256=.*/RECORDED_PDK_PRIMITIVES_SHA256=\"$GOOD_P\"/" \
    "$S/flow/tool_versions.sh"
if grep -qF "RECORDED_PDK_MODELS_SHA256=\"$GOOD_M\"" "$S/flow/tool_versions.sh" \
   && grep -qF "RECORDED_PDK_PRIMITIVES_SHA256=\"$GOOD_P\"" "$S/flow/tool_versions.sh"; then
    :
else
    bad "test bug: the scratch flow/tool_versions.sh does not carry the fabricated pair"
fi
# A failing `klt` for the scratch runs: the tile harness asks it for a
# fallback candidate and for the installed revision, and a real klt on PATH
# would answer with the host's own PDK install.
printf '#!/usr/bin/env bash\nexit 1\n' >"$T/bin/klt"
chmod +x "$T/bin/klt"

# scratch_run / scratch_tile <pdk-root>: run that driver from the scratch
# tree under the hermetic environment; rc in RC (the runs are expected to
# end non-zero after their banner), the directory the driver selected in
# SELECTED -- empty when it refused before selecting one.
scratch_run() {
    RC=0
    SELECTED="$( ( cd "$S" && HOME="$FAKE_HOME" ICARUS13_BIN_DIR="$T/bin" PATH="$T/bin:$PATH" \
        PDK_ROOT="$1" ./sim/sdf_port_interconnect/run.sh ) 2>"$T/serr" \
        | sed -n 's/^cell models      : //p' )" || RC=$?
}
scratch_tile() {
    RC=0
    SELECTED="$( ( cd "$S" && HOME="$FAKE_HOME" PATH="$T/bin:$PATH" KLT_FV_CMD=false \
        PDK_ROOT="$1" ./flow/tile-functional-verification.sh ) 2>"$T/serr" \
        | sed -n 's/^=== models: \(.*\) (installed PDK: .* ===$/\1/p' )" || RC=$?
}

# ---- 12. an ordinary hash-matching flat directory: both select it ---------
scratch_run "$GOOD_ROOT"; SEL_RUN="$SELECTED"
scratch_tile "$GOOD_ROOT"; SEL_TILE="$SELECTED"
if [[ "$SEL_RUN" == "$GOOD_V" && "$SEL_TILE" == "$GOOD_V" ]]; then
    ok "both entry points select the hash-matching flat directory"
else
    bad "entry points disagree on the hash-matching flat directory (run.sh='$SEL_RUN', tile='$SEL_TILE')"
fi

# ---- 13. a versioned path AND a matching flat path: effective precedence ---
# run.sh's pass 2 is evaluated even after its pass 1 (path-pinned candidates)
# matched, so a hash-matching flat directory is what a run with both
# actually selects. That is the effective precedence issue #450 preserves,
# pinned here so the shared check cannot quietly reorder it.
MIX_ROOT="$T/mixed"
mk_flat "$MIX_ROOT" "fabricated cell models" "fabricated primitives"
MIX_V="$MIX_ROOT/sky130/versions/${RECORDED_PDK_VERSION##* }/sky130A/libs.ref/sky130_fd_sc_hd/verilog"
mkdir -p "$MIX_V"
printf 'wrong bytes, but the path is pinned\n' >"$MIX_V/sky130_fd_sc_hd.v"
printf 'wrong bytes, but the path is pinned\n' >"$MIX_V/primitives.v"
scratch_run "$MIX_ROOT"
if [[ "$SELECTED" == "$MIX_ROOT/sky130A/libs.ref/sky130_fd_sc_hd/verilog" ]]; then
    ok "matching flat directory keeps its precedence over the versioned path"
else
    bad "effective precedence changed (selected '$SELECTED')"
fi

# ---- 14. a matching directory under a backslash path: both select it -----
scratch_run "$BS_GOOD"; SEL_RUN="$SELECTED"
scratch_tile "$BS_GOOD"; SEL_TILE="$SELECTED"
if [[ "$SEL_RUN" == "$BS_GOOD_V" && "$SEL_TILE" == "$BS_GOOD_V" ]]; then
    ok "both entry points select the matching directory under a backslash path"
else
    bad "matching directory under a backslash path refused (run.sh='$SEL_RUN', tile='$SEL_TILE')"
fi

if [[ $rc_all -eq 0 ]]; then
    echo "PASS: test_pdk_gate"
else
    echo "FAIL: test_pdk_gate"
fi
exit "$rc_all"
