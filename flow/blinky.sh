#!/usr/bin/env bash
# flow/blinky.sh -- the one-command blinky demo (issue #324): a newcomer's
# Verilog -> bitstream -> simulated blinking output, open tools only, on the
# EXPERIMENTAL single-LOGIC4 harness (sim/README.md; not the ratified fabric,
# no timing claim).
#
#   1. The pinned OSS CAD Suite (pins in flow/tool_versions.sh) is installed
#      by the shared flow/install_oss_cad_suite.sh -- downloaded to
#      flow/build/dl/, sha256-verified and unpacked (tool subset only) into
#      flow/build/oss-cad-suite/, yosys/nextpnr versions checked against the
#      pins -- BEFORE anything else: FABulous shells out to yosys (BEL
#      Verilog -> JSON), and this order -- the CI workflow's order, unlike
#      flow/nextpnr.sh's -- is what makes the command work from a clean
#      checkout with an empty flow/build/. Nothing is installed host-wide.
#   2. flow/fabulous.sh regenerates the fabric model (FABULOUS_SKIP_TILE_REPLAY=1,
#      throwaway venv flow/build/fab-venv, pinned FABulous), and
#      flow/nextpnr_io_overlay.py adds the harness pad model (ADR-0005, scratch
#      copy) used for placement.
#   3. yosys maps design/fabulous/nextpnr/blinky.v (a one-bit divider: after a
#      synchronous reset the output toggles on every rising edge with en held
#      high, so the blink period is two input clocks). The flop maps onto a
#      second BEL with FF=1 (ff_map.v) so rst/en are real routed nets -- the
#      same registered path as flow/nextpnr.sh's top_reg.v -- and `clk` is
#      stripped from the nextpnr JSON (the BEL's implicit UserCLK, a runtime
#      harness input). nextpnr-generic (--uarch fabulous, fixed seed) places
#      and routes it; a route failure exits nonzero.
#   4. flow/fasm_to_bitstream.py freezes the bitstream spec / ConfigMem map /
#      pip model (byte-checked against the committed sim/bitstream/ copies, so
#      a regenerated model that drifted fails here), turns the FASM into a
#      frame stream and requires FABulous's own `bit_gen genBitstream` to
#      produce a byte-identical stream.
#   5. sim/tb_logic_tile_bitstream.v (+design=blinky) loads the stream through
#      the frame-loader model into design/rtl/logic_tile_routed.v and checks
#      the output pad against an independent expected sequence: reset to 0,
#      then toggle on every clock edge. An unknown (X) value, a wrong phase or
#      a stuck output all FAIL; every used routing-select / BEL bit of the
#      loaded stream is also flipped (+mutate) and every flip must be detected,
#      so a green run means the bitstream itself is what blinks.
#
# Exit status: 0 iff the simulation reports the terminal
# PASS: tb_logic_tile_bitstream[blinky] line (classified by the
# flow/gate_sim_verdict.sh PASS/FUNC_FAIL/INFRA rules under the
# SIM_TIMEOUT_SECONDS wall-clock budget; a timed-out run is always INFRA) and
# the cfg cross-check (sim loader == python decoder == recorded cfg) holds.
#
# Prerequisites (host; see README "Quick start"): bash, python3, uv (FABulous
# venv), Icarus Verilog (iverilog + vvp), curl/tar/sha256sum for the first
# fetch (~750 MB download). Everything else lives under flow/build/.
# Usage: ./flow/blinky.sh
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=flow/tool_versions.sh
source "$REPO/flow/tool_versions.sh"
# shellcheck source=flow/install_oss_cad_suite.sh
source "$REPO/flow/install_oss_cad_suite.sh"
# shellcheck source=flow/gate_sim_verdict.sh
source "$REPO/flow/gate_sim_verdict.sh"
gs_budget_check || exit 1

for t in python3 uv curl tar sha256sum iverilog vvp timeout; do
    command -v "$t" >/dev/null 2>&1 || {
        echo "error: $t not found on PATH; blinky NOT RUN (see README 'Quick start' for the prerequisites)" >&2
        exit 2
    }
done

SRC="$REPO/design/fabulous/nextpnr"
BUILD="$REPO/flow/build"
W="$BUILD/blinky-run"
SECONDS=0

# 1. pinned OSS CAD Suite first: FABulous (step 2) shells out to yosys
# shellcheck disable=SC2119  # no args: the default build dir is correct here
install_oss_cad_suite

# 2. fabric model (pinned FABulous, throwaway venv) + harness pad overlay
run_fabulous_model fabulous-for-blinky.out "$BUILD"

rm -rf "$W"; mkdir -p "$W"
python3 "$REPO/flow/nextpnr_io_overlay.py" "$BUILD/fabulous-run/.FABulous" "$W/io-model/.FABulous"

# 3. synth + place + route (registered path as flow/nextpnr.sh's top_reg.v;
#    fixed seed so the recorded result is reproducible. Seed 2 is recorded
#    because the seed-0 placement routes the feedback net onto two branches
#    whose loopback twin makes one S1BEG0 mux select redundant (a flip of it
#    survives the bench's perturbation sweep); at seed 2 every flip of every
#    used bit is detected.)
(
synth_fabulous_reg "$SRC/blinky.v" "$W/blinky.json" "$SRC" || exit 1
echo "\$ FAB_ROOT=<blinky-run>/io-model nextpnr-generic --uarch fabulous --json blinky.json -o pcf=blinky.pcf -o fasm=blinky.fasm --seed 2"
FAB_ROOT="$W/io-model" nextpnr-generic --uarch fabulous --json "$W/blinky.json" \
    -o pcf="$SRC/blinky.pcf" -o fasm="$W/blinky.fasm" --write "$W/blinky.post.json" --seed 2
) >"$W/run.log" 2>&1 || { echo "yosys/nextpnr FAILED on blinky.v; see $W/run.log" >&2; tail -20 "$W/run.log" >&2; exit 1; }
grep -q "Routing complete" "$W/run.log" || { echo "blinky did not route; see $W/run.log" >&2; tail -20 "$W/run.log" >&2; exit 1; }
grep -q "Program finished normally" "$W/run.log" || { echo "nextpnr did not finish normally; see $W/run.log" >&2; tail -20 "$W/run.log" >&2; exit 1; }
grep -E "^(Info: Device utilisation|^Info: Max frequency|Info: Critical path)" "$W/run.log" || true

# 4. spec snapshot + FASM -> frame stream (== FABulous bit_gen, byte-identical)
snapshot_fabulous_model "$W/io-model/.FABulous/pips.txt" "$W" "$BUILD"
cmp "$W/logic4_configmem.map" "$REPO/sim/bitstream/logic4_configmem.map" || {
    echo "error: regenerated ConfigMem map differs from committed sim/bitstream/logic4_configmem.map (model drift)" >&2; exit 1; }
cmp "$W/fabric_spec.json" "$REPO/sim/bitstream/fabric_spec.json" || {
    echo "error: regenerated bitstream spec differs from committed sim/bitstream/fabric_spec.json (model drift)" >&2; exit 1; }
assemble_and_compare_bitgen blinky "$W/blinky.post.json" "$W/blinky.fasm" "$W/fabric_spec.json" "$W" "$BUILD"

# 5. load into the simulated tile; the bench is self-checking (+mutate)
TB="$W/tb_logic_tile_bitstream.vvp"
iverilog -g2012 -Wall -I "$REPO/sim" -o "$TB" \
    "$REPO/design/rtl/lut4_slice.v" "$REPO/design/rtl/logic_tile_switch_matrix.v" \
    "$REPO/design/rtl/logic_tile_routed.v" "$REPO/sim/tb_logic_tile_bitstream.v"
rc=0
gs_run_bounded "blinky.bin[blinky]" "$W/blinky-sim.log" \
    vvp "$TB" +bin="$W/blinky.bin" +map="$W/logic4_configmem.map" \
    +wiring="$W/blinky.wiring" +design=blinky +mutate || rc=$?
v="$(gs_classify "$rc" "$W/blinky-sim.log" tb_logic_tile_bitstream blinky)"
if [[ "$v" != "PASS" ]]; then
    if [[ "$v" == "FUNC_FAIL" ]]; then
        echo "error: blinky FAILED its self-checks (see $W/blinky-sim.log):" >&2
    else
        echo "error: blinky simulation did not complete (INFRA; see $W/blinky-sim.log):" >&2
    fi
    grep -E '^(FAIL|TIMEOUT|  mismatch|  SURVIVED)' "$W/blinky-sim.log" | head -15 >&2 || true
    exit 1
fi
# three-way cfg cross-check: simulation loader == python decoder == recorded cfg
gs_cfg_ok "blinky" "$W/blinky-sim.log" "$W/blinky.bin" "$W/blinky.cfg" "$W/fabric_spec.json" || exit 1
grep -E "^(PASS|baseline)" "$W/blinky-sim.log"
echo "=== blinky PASS: RTL -> FASM -> frame stream -> simulated blink ($SECONDS s wall clock, tools $([[ "$OSS_FETCHED" -eq 1 ]] && echo fetched-this-run || echo cached)) ==="
