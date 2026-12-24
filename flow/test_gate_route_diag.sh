#!/usr/bin/env bash
# flow/test_gate_route_diag.sh (issue #189): failure-mode regression for the gate-level
# route diagnostic replay (flow/gate_route_diag.sh, used by flow/gate-sim-bitstream.sh).
#
# Uses the real LUT-input route suite (flow/route_diag.py + sim/tb_route_diag.v) against
# the committed synthesized netlist for the positive and negative legs and for manifest,
# readback and compile defects, and stub simulators with a canned log for simulator
# errors, timeouts, missing/conflicting verdicts and coverage-report defects: a report
# that is not the suite's FULL required set (a manifest, report and summary shortened
# together satisfy a count re-derived from the manifest), a summary line that lost the
# suite's own shape or checks, an INCOMPLETE route. The run, readback and coverage
# checks under test are flow/route_diag_helpers.sh, shared with the generated-tile
# replay (issue #260). Every defect must make the replay fail; the unmodified suite
# must pass and its legal-other-source negative control must be a completed functional
# FAIL on exactly one case.
# Needs iverilog/vvp and the sky130_fd_sc_hd Verilog models (PDK_ROOT, klt or ~/.volare),
# like flow/gate-sim-bitstream.sh. Exit nonzero on any mismatch.
set -uo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
BS_DIR="$REPO_ROOT/sim/bitstream"
NETLIST="$REPO_ROOT/layout/experimental/logic_tile_routed.synth.v"
# shellcheck source=flow/gate_sim_verdict.sh
source "$SCRIPT_DIR/gate_sim_verdict.sh"
# shellcheck source=flow/pdk_root.sh
source "$SCRIPT_DIR/pdk_root.sh"   # sky130_fd_sc_hd model resolution (issue #375)
for tool in iverilog vvp; do
    command -v "$tool" >/dev/null 2>&1 || { echo "error: $tool not found on PATH" >&2; exit 1; }
done
# sky130_fd_sc_hd behavioral models: klt's libs_ref, then $PDK_ROOT, then
# ~/.volare -- both model files required (shared helper, issue #375).
CELL_DIR="$(resolve_sky130_cell_models sky130A)" || exit 1

BUILD_DIR="$(mktemp -d)"; trap 'rm -rf "$BUILD_DIR"' EXIT
# shellcheck source=flow/route_diag_helpers.sh
source "$SCRIPT_DIR/route_diag_helpers.sh"
# shellcheck source=flow/gate_route_diag.sh
source "$SCRIPT_DIR/gate_route_diag.sh"
S=route
rc_all=0
ok()  { echo "ok   $1"; }
bad() { echo "FAIL $1"; rc_all=1; }
# must_fail <name> <cmd...>: the command must return nonzero (its stderr goes to a per-test log)
must_fail() {
    local name="$1"; shift
    if "$@" >"$BUILD_DIR/t.out" 2>"$BUILD_DIR/t.err"; then bad "$name: was ACCEPTED"; else ok "$name -> rejected ($(grep -m1 . "$BUILD_DIR/t.err" | cut -c1-110))"; fi
}
scratch() {  # scratch <name>: fresh copy of the generated suite directory
    rm -rf "$BUILD_DIR/x_$1"; cp -r "$(rd_dir "$S")" "$BUILD_DIR/x_$1"; echo "$BUILD_DIR/x_$1"
}

# ---- positive leg and its negative control (real simulator) ----
if rd_positive "$S" >"$BUILD_DIR/pos.out" 2>&1; then ok "unmodified route suite passes (${RD_N[$S]}/${RD_N[$S]} routes)"
else bad "unmodified route suite"; cat "$BUILD_DIR/pos.out"; echo "cannot continue"; exit 1; fi
# canned copies: later runs (real and stub) overwrite the original log paths
GOOD_LOG="$BUILD_DIR/canned_pass.log"; cp "$BUILD_DIR/${RD_BENCH[$S]}_gate.log" "$GOOD_LOG"
if rd_negative "$S" >"$BUILD_DIR/neg.out" 2>&1 && grep -q '^negative N7 \[route\] failing cases == predicted' "$BUILD_DIR/neg.out"; then
    ok "legal-other-source negative control: completed functional FAIL on exactly the altered case"
else bad "negative control"; cat "$BUILD_DIR/neg.out"; fi
NEG_LOG="$BUILD_DIR/canned_neg.log"; cp "$BUILD_DIR/neg_${RD_BENCH[$S]}_other_source.log" "$NEG_LOG"
grep -q '^  case R_C_I2_E: [0-9]* mismatches$' "$NEG_LOG" || bad "canned negative log lacks the R_C_I2_E failure line"

# ---- rd_failing_cases (issue #409): the one failing-case list of the per-case
# diagnostics, shared by the generated-tile replay (LUT basis and the three route
# suites) and gate_route_diag.sh. It must come from flow/route_diag_helpers.sh
# alone (a driver that sources only the shared helpers still has it) and list
# ANY case id: an unexpected failing id -- another prefix, lower case -- must
# surface against the prediction, never be dropped by a prefix filter. ----
if bash -c 'source "$1/gate_sim_verdict.sh"; source "$1/route_diag_helpers.sh"; declare -F rd_failing_cases >/dev/null' \
        _ "$SCRIPT_DIR" 2>/dev/null; then
    ok "rd_failing_cases is defined by flow/route_diag_helpers.sh alone"
else bad "rd_failing_cases is not defined by flow/route_diag_helpers.sh alone (a fresh shell, only the shared helpers sourced)"; fi
fc="$(rd_failing_cases "$NEG_LOG")"
[[ "$fc" == "R_C_I2_E" ]] || bad "rd_failing_cases: negative log -> '$fc', want R_C_I2_E"
printf '  case R_C_I2_E: 3 mismatches\n  case r_lower: 1 mismatches\n  case X_no_prefix: 2 mismatches\n  case R_trailing: 1 mismatches (extra)\n' >"$BUILD_DIR/fc.log"
fc="$(rd_failing_cases "$BUILD_DIR/fc.log")"
fc_want="$(printf 'R_C_I2_E\nX_no_prefix\nr_lower\n' | sort | xargs)"
[[ "$fc" == "$fc_want" ]] || bad "rd_failing_cases: ids without the suite prefix must surface -> '$fc', want '$fc_want'"

# ---- LUT-basis table entries and rd_cov_ok basis (issue #426): shared by
# generated_tile_replay.sh and gate-sim-bitstream.sh while RD_SUITES stays the
# three route suites. Requires BEL A, B, C, D at 16/16 addresses once each
# (closing the duplicate-BEL grep -c gap) plus the full 73-case summary line. ----
if [[ "$RD_SUITES" == "route ctrl outroute" && "${RD_BENCH[basis]:-}" == "tb_lut_basis" \
      && "${RD_WIRE[basis]:-}" == "basis.wiring" && "${RD_COUNT[basis]:-}" == "73" ]]; then
    ok "basis table entries registered while RD_SUITES stays 'route ctrl outroute'"
else
    bad "basis table entries or RD_SUITES drifted (RD_SUITES='$RD_SUITES' bench='${RD_BENCH[basis]:-}' wire='${RD_WIRE[basis]:-}' count='${RD_COUNT[basis]:-}')"
fi
BASIS_GOOD="$BUILD_DIR/basis_good.log"
cat >"$BASIS_GOOD" <<'EOF'
COVERAGE: BEL A: 16/16 addresses, each one-hot case checked on all 16 input vectors x 6 unrouted-track values x 4 BEL outputs
COVERAGE: BEL B: 16/16 addresses, each one-hot case checked on all 16 input vectors x 6 unrouted-track values x 4 BEL outputs
COVERAGE: BEL C: 16/16 addresses, each one-hot case checked on all 16 input vectors x 6 unrouted-track values x 4 BEL outputs
COVERAGE: BEL D: 16/16 addresses, each one-hot case checked on all 16 input vectors x 6 unrouted-track values x 4 BEL outputs
COVERAGE: 4 BELs x 16 addresses = 64/64 one-hot cases; 4 all-ones, 5 all-zero cases; 73 cases loaded in sequence into one live tile
PASS: tb_lut_basis[basis] (28032 checks, 0 failures; 73/73 cases)
EOF
if rd_cov_ok basis "$BUILD_DIR" "$BASIS_GOOD" >"$BUILD_DIR/t.out" 2>"$BUILD_DIR/t.err"; then
    ok "rd_cov_ok basis accepts valid 4-BEL + 73-case coverage report"
else bad "rd_cov_ok basis rejected valid 4-BEL + 73-case log: $(cat "$BUILD_DIR/t.err")"; fi
grep -v '^COVERAGE: BEL D:' "$BASIS_GOOD" >"$BUILD_DIR/basis_miss.log"
must_fail "rd_cov_ok basis: missing BEL D" rd_cov_ok basis "$BUILD_DIR" "$BUILD_DIR/basis_miss.log"
sed 's/^COVERAGE: BEL D:/COVERAGE: BEL A:/' "$BASIS_GOOD" >"$BUILD_DIR/basis_dup_replace.log"
must_fail "rd_cov_ok basis: duplicate BEL A replacing BEL D (4 BEL lines)" rd_cov_ok basis "$BUILD_DIR" "$BUILD_DIR/basis_dup_replace.log"
awk '{print} /^COVERAGE: BEL B:/{print}' "$BASIS_GOOD" >"$BUILD_DIR/basis_dup_extra.log"
must_fail "rd_cov_ok basis: extra duplicate BEL B" rd_cov_ok basis "$BUILD_DIR" "$BUILD_DIR/basis_dup_extra.log"
sed 's/^COVERAGE: BEL C: 16\/16/COVERAGE: BEL C: 15\/16/' "$BASIS_GOOD" >"$BUILD_DIR/basis_short_bel.log"
must_fail "rd_cov_ok basis: BEL C 15/16 addresses" rd_cov_ok basis "$BUILD_DIR" "$BUILD_DIR/basis_short_bel.log"
{ cat "$BASIS_GOOD"; echo "COVERAGE: BEL D: 15/16 addresses, each one-hot case checked on all 16 input vectors x 6 unrouted-track values x 4 BEL outputs"; } >"$BUILD_DIR/basis_extra_bel.log"
must_fail "rd_cov_ok basis: extra partial BEL line alongside 4 full BEL lines" rd_cov_ok basis "$BUILD_DIR" "$BUILD_DIR/basis_extra_bel.log"
sed 's/; 73 cases loaded/; 72 cases loaded/' "$BASIS_GOOD" >"$BUILD_DIR/basis_cnt.log"
must_fail "rd_cov_ok basis: wrong case count in summary" rd_cov_ok basis "$BUILD_DIR" "$BUILD_DIR/basis_cnt.log"
sed 's/4 all-ones, 5 all-zero cases/4 all-ones, 4 all-zero cases/' "$BASIS_GOOD" >"$BUILD_DIR/basis_sum.log"
must_fail "rd_cov_ok basis: altered summary line" rd_cov_ok basis "$BUILD_DIR" "$BUILD_DIR/basis_sum.log"

# ---- manifest defects ----
d="$(scratch miss)"; sed -i '5d' "$d/cases.txt"
must_fail "missing case (manifest)" rd_manifest_ok "$S" "$d"
must_fail "missing case (simulated anyway)" rd_check "$S" "$d" "$BUILD_DIR/miss.log"
d="$(scratch dup)"; head -n1 "$d/cases.txt" >>"$d/cases.txt"
must_fail "duplicate case (manifest)" rd_manifest_ok "$S" "$d"
must_fail "duplicate case (simulated anyway)" rd_check "$S" "$d" "$BUILD_DIR/dup.log"
d="$(scratch dupid)"; sed -i '2s/^[^ ]*/R_A_I0_N/' "$d/cases.txt"
must_fail "duplicate case id with another route" rd_manifest_ok "$S" "$d"
d="$(scratch req)"; sed -i '3d' "$d/required.txt"
must_fail "case list != required set" rd_manifest_ok "$S" "$d"
d="$(scratch bin)"; rm "$d/$(awk 'NR==7{print $1}' "$d/cases.txt").bin"
must_fail "missing stream file" rd_manifest_ok "$S" "$d"
must_fail "missing stream file (simulated anyway: loader setup failure)" rd_check "$S" "$d" "$BUILD_DIR/bin.log"

# ---- readback mismatch (stream and oracle intact, recorded decode differs) ----
d="$(scratch cfg)"; id="$(awk 'NR==9{print $1}' "$d/cases.txt")"
python3 -I -c 'import sys; p=sys.argv[1]; v=int(open(p).read(),16)^1; open(p,"w").write(f"{v:040x}\n")' "$d/$id.cfg"
must_fail "readback != decode" rd_check "$S" "$d" "$BUILD_DIR/cfg.log"
grep -q "readback" "$BUILD_DIR/t.err" || bad "readback mismatch was not reported as a readback mismatch"
# a valid stream substituted under another case's name: loaded cfg != that case's decode
d="$(scratch swap)"; a="$(awk 'NR==10{print $1}' "$d/cases.txt")"; b="$(awk 'NR==11{print $1}' "$d/cases.txt")"
cp "$d/$b.bin" "$d/$a.bin"
must_fail "stream swapped without its decode" rd_check "$S" "$d" "$BUILD_DIR/swap.log"

# ---- compile error ----
head -n 40 "$NETLIST" >"$BUILD_DIR/broken.synth.v"
must_fail "compile error" rd_compile "$S" "$BUILD_DIR/broken.synth.v" "$BUILD_DIR/broken.vvp"

# ---- stub simulators: errors, timeouts, verdict and coverage-report defects ----
STUB="$BUILD_DIR/stub_vvp"
cat >"$STUB" <<'EOF'
#!/usr/bin/env bash
cat "$STUB_SRC"
case "$STUB_MODE" in
    exit) exit 3 ;;
    sleep) sleep 30 ;;
esac
exit 0
EOF
chmod +x "$STUB"
D="$(rd_dir "$S")"
stub() {  # stub <name> <mode> <canned log> <fn> : fn must fail with the stub simulator
    local name="$1" mode="$2" src="$3" fn="$4"
    STUB_MODE="$mode" STUB_SRC="$src" GATE_SIM_VVP="$STUB" must_fail "$name" "$fn"
}
pos_check() { rd_check "$S" "$D" "$BUILD_DIR/stub.log"; }
neg_leg()   { rd_negative "$S"; }
export STUB_MODE STUB_SRC
if STUB_MODE=cat STUB_SRC="$GOOD_LOG" GATE_SIM_VVP="$STUB" pos_check >/dev/null 2>&1; then ok "stub replaying the good log passes (harness sanity)"
else bad "stub harness sanity"; fi
if STUB_MODE=cat STUB_SRC="$NEG_LOG" GATE_SIM_VVP="$STUB" neg_leg >/dev/null 2>&1; then ok "stub replaying the negative log is a detection (harness sanity)"
else bad "stub negative harness sanity"; fi
stub "simulator error (nonzero exit after PASS)" exit "$GOOD_LOG" pos_check
SIM_TIMEOUT_SECONDS=1 SIM_KILL_AFTER_SECONDS=1 stub "timeout after PASS" sleep "$GOOD_LOG" pos_check
grep -v '^PASS' "$GOOD_LOG" >"$BUILD_DIR/noverdict.log"
stub "missing verdict" cat "$BUILD_DIR/noverdict.log" pos_check
{ cat "$GOOD_LOG"; grep '^FAIL' "$NEG_LOG"; } >"$BUILD_DIR/conflict.log"
stub "conflicting verdicts" cat "$BUILD_DIR/conflict.log" pos_check
{ cat "$GOOD_LOG"; grep '^PASS' "$GOOD_LOG"; } >"$BUILD_DIR/twopass.log"
stub "repeated verdict" cat "$BUILD_DIR/twopass.log" pos_check
grep -v '^COVERAGE: ROUTE C 2 E:' "$GOOD_LOG" >"$BUILD_DIR/covmiss.log"
stub "coverage report misses a route" cat "$BUILD_DIR/covmiss.log" pos_check
awk '{print} /^COVERAGE: ROUTE C 2 E:/{print}' "$GOOD_LOG" >"$BUILD_DIR/covdup.log"
stub "coverage report duplicates a route" cat "$BUILD_DIR/covdup.log" pos_check
# ---- the suite's FULL required set (issue #260): the absolute count and the suite's own
# summary line, not a count re-derived from the manifest nor a wildcarded summary ----
sed 's/(4 BELs x 4 pins x 4 edges)/(4 edges x 4 pins x 4 BELs)/' "$GOOD_LOG" >"$BUILD_DIR/covshape.log"
stub "coverage summary with the wrong route shape" cat "$BUILD_DIR/covshape.log" pos_check
sed 's/adversarial selected-vs-all-unselected-disagree checks; 0 duplicate case ids/other checks; 0 duplicate case ids/' "$GOOD_LOG" >"$BUILD_DIR/covseg.log"
stub "coverage summary without the adversarial-check segment" cat "$BUILD_DIR/covseg.log" pos_check
{ cat "$GOOD_LOG"; echo "COVERAGE: ROUTE D 3 W: INCOMPLETE (cases=0 patterns=0 toggled=0)"; } >"$BUILD_DIR/covinc.log"
stub "coverage report lists an INCOMPLETE route" cat "$BUILD_DIR/covinc.log" pos_check
# the case list, the required set, the report and the readbacks shortened to 63, consistently:
# only the absolute 64 can tell this from a 63-route suite
d="$(scratch short)"; sed -i '/^R_C_I2_E /d' "$d/cases.txt"; sed -i '/^C 2 E$/d' "$d/required.txt"
rd_manifest_ok "$S" "$d" || bad "shortened manifest setup (63 cases == 63 required routes)"
grep -v -e '^COVERAGE: ROUTE C 2 E:' -e '^CFG R_C_I2_E ' "$GOOD_LOG" \
    | sed 's/^COVERAGE: 64\/64 routes/COVERAGE: 63\/63 routes/; s/; 64 cases loaded in sequence/; 63 cases loaded in sequence/' >"$BUILD_DIR/covshort.log"
STUB_MODE=cat STUB_SRC="$BUILD_DIR/covshort.log" GATE_SIM_VVP="$STUB" must_fail "consistently shortened manifest, report and summary (63/63)" rd_check "$S" "$d" "$BUILD_DIR/short.log"
grep -q "63 routes, not the suite's full 64" "$BUILD_DIR/t.err" || bad "shortened report was not rejected by the absolute 64-route requirement"
rd_manifest_ok "$S" "$(rd_dir "$S")" || bad "restoring RD_N after the shortened-manifest test"
grep -v '^CFG R_B_I1_S ' "$GOOD_LOG" >"$BUILD_DIR/cfgmiss.log"
stub "missing cfg readback" cat "$BUILD_DIR/cfgmiss.log" pos_check
awk '{print} /^CFG R_B_I1_S /{print}' "$GOOD_LOG" >"$BUILD_DIR/cfgdup.log"
stub "duplicate cfg readback" cat "$BUILD_DIR/cfgdup.log" pos_check
stub "negative control accepted (PASS)" cat "$GOOD_LOG" neg_leg
SIM_TIMEOUT_SECONDS=1 SIM_KILL_AFTER_SECONDS=1 stub "negative control timeout after FAIL" sleep "$NEG_LOG" neg_leg
stub "negative control simulator error after FAIL" exit "$NEG_LOG" neg_leg
sed 's/^  case R_C_I2_E: \([0-9]*\) mismatches$/  case R_C_I2_N: \1 mismatches/' "$NEG_LOG" >"$BUILD_DIR/negwrong.log"
stub "negative control fails on the wrong case" cat "$BUILD_DIR/negwrong.log" neg_leg
{ cat "$NEG_LOG"; echo "  case R_A_I0_N: 3 mismatches"; } >"$BUILD_DIR/negextra.log"
stub "negative control fails on an extra case" cat "$BUILD_DIR/negextra.log" neg_leg
{ echo "FAIL: tb_route_diag: loader rejected case R_C_I2_E: bad sync header"; } >"$BUILD_DIR/negsetup.log"
stub "negative control setup/loader FAIL" cat "$BUILD_DIR/negsetup.log" neg_leg

# ---- negative-control setup failure: an illegal replacement source is never a detection ----
RD_NEG[$S]="R_C_I2_E X1Y1.E1END2.LC_I2 X1Y1.N1END1.LC_I2"
must_fail "negative control with an illegal source (setup failure)" rd_negative "$S"
grep -q 'setup failure' "$BUILD_DIR/t.err" || bad "illegal-source negative not reported as a setup failure"

if [[ "$rc_all" -ne 0 ]]; then echo "test_gate_route_diag: FAIL"; exit 1; fi
echo "test_gate_route_diag: PASS"
