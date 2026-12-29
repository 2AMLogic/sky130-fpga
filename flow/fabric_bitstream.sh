#!/usr/bin/env bash
# Regenerate, assemble and simulate the experimental 2x2 fabric (#355, #477).
# All generated RTL, the full snapshot/map and the mutated streams stay in build/.
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$REPO/flow/tool_versions.sh"
source "$REPO/flow/install_oss_cad_suite.sh"
source "$REPO/flow/gate_sim_verdict.sh"
BUILD="$REPO/flow/build"
RUN="$BUILD/fabric-bitstream"
FIX="$REPO/sim/bitstream/fabric_2x2"
TOOL="$REPO/flow/fasm_to_bitstream.py"
install_oss_cad_suite "$BUILD"
install_fabulous_venv "$BUILD"

rm -rf "$RUN"
mkdir -p "$RUN/utils"
cd "$RUN"
cp -R "$REPO/design/fabulous/"{.FABulous,Tile,Fabric,FABulous.tcl} .
cp "$REPO/design/fabulous/fabric_2x2.csv" fabric.csv
# FABulous probes optional CAD programs too. Expose only the suite and the
# shell utilities its launchers need, even on hosts that provide OpenROAD.
for utility in bash sh dirname readlink; do ln -s "$(command -v "$utility")" "utils/$utility"; done
FAB_USER_CONFIG_DIR="$RUN/config" FAB_OSS_CAD_SUITE="$OSS" \
    FAB_YOSYS_PATH="$OSS/bin/yosys" FAB_IVERILOG_PATH="$OSS/bin/iverilog" \
    FAB_NEXTPNR_PATH="$OSS/bin/nextpnr-generic" FAB_VVP_PATH="$OSS/bin/vvp" \
    FAB_GHDL_PATH="$OSS/bin/ghdl" FAB_OPENSTA_PATH="$OSS/bin/sta" \
    FAB_OPENROAD_PATH="$OSS/bin/openroad" FAB_KLAYOUT_PATH="$OSS/bin/klayout" \
    PATH="$OSS/bin:$RUN/utils" "$VENV/bin/FABulous" -p . script FABulous.tcl > generator.log 2>&1 ||
    { tail -30 generator.log >&2; exit 1; }

SRC="$REPO/design/fabulous/nextpnr"
"$VENV/bin/python" "$TOOL" snapshot --spec .FABulous/bitStreamSpec.bin --configmem Tile/LOGIC4/LOGIC4_ConfigMem.v \
    --pips .FABulous/pips.txt --out . --fabulous-version "$RECORDED_FABULOUS_VERSION" --source flow/fabric_bitstream.sh

# map_and_assemble <design>: route, assemble, require equality with FABulous's
# own genBitstream on the same feature set: nextpnr's FASM plus the unused-mux
# selections the assembler added to keep the array loop-free (issue #484).
map_and_assemble() {
    local d="$1"
    yosys -Q -q -p "synth_fabulous -top top -noiopad -extra-plib \"$SRC/prims.v\" -json $d.json" "$SRC/$d.v"
    FAB_ROOT="$RUN" nextpnr-generic --uarch fabulous --json "$d.json" \
        --write "$d.post.json" -o "fasm=$d.fasm" > "$d.nextpnr.log" 2>&1 ||
        { tail -30 "$d.nextpnr.log" >&2; exit 1; }
    python3 "$TOOL" summary "$d.post.json" --out "$d.mapped.json"
    python3 "$TOOL" assemble --snapshot fabric_spec.json --mapped "$d.mapped.json" --fasm "$d.fasm" --out "$d" \
        --completed-fasm "$d.completed.fasm"
    "$VENV/bin/bit_gen" genBitstream "$d.completed.fasm" .FABulous/bitStreamSpec.bin "$d.reference.bin"
    cmp "$d.bin" "$d.reference.bin"
}

# compare_fixtures <design> <extension>...
compare_fixtures() {
    local d="$1" ext
    shift
    for ext in "$@"; do cmp "$d.$ext" "$FIX/$d.$ext"; done
    echo "PASS: $d pinned route reproduced, assembler equals bit_gen on completed FASM ($(wc -c < "$d.bin") bytes)"
}

map_and_assemble cross_tile
compare_fixtures cross_tile fasm mapped.json cfg wiring bin
# Issue #477: registered ring over all four tiles. tile_hops.py fails unless
# cell-to-cell nets cross LOGIC4 boundaries going N, E, S and W.
map_and_assemble tile_ring
python3 "$REPO/flow/tile_hops.py" --snapshot fabric_spec.json --mapped tile_ring.mapped.json --out tile_ring.hops
compare_fixtures tile_ring fasm mapped.json cfg wiring bin hops

# Issue #484: no combinational cycle in either configured array, checked against
# this run's generated connectivity, plus the focused loop fixtures.
python3 "$REPO/flow/fabric_loop_checks.py" "$RUN"

# flip_bit <in.bin> <out.bin> <global cfg bit>: edit one payload bit of a stream,
# using its frame position in the generated loader map.
flip_bit() {
    python3 - "$@" <<'PY'
import sys
from pathlib import Path
src, dst, cfg_bit = sys.argv[1], sys.argv[2], int(sys.argv[3])
rows = (list(map(int, line.split())) for line in Path("logic4_configmem.map").read_text().splitlines())
(x, y, pos), = [(x, y, pos) for x, y, cb, pos in rows if cb == cfg_bit]
frame, bit = divmod(pos, 32)
data = bytearray(Path(src).read_bytes())
# 20-byte sync, then per column 20 frames of select + Y2 + Y1 words, big endian.
offset = 20 + (x * 20 + frame) * 12 + (4 if y == 2 else 8) + (3 - bit // 8)
data[offset] ^= 1 << (bit % 8)
Path(dst).write_bytes(data)
PY
}

# Invert INIT[0] of u2, the BEL driving the crossing (tile 1, BEL D).
flip_bit cross_tile.bin perturbed.bin $((158 + 3 * 17))
# Ring negative controls: clear u2's flip-flop select (tile 3, BEL A), and flip
# one select bit of the X1Y1 track mux that drives the eastward crossing.
flip_bit tile_ring.bin ring_ff.bin $((3 * 158 + 16))
ROUTE_BIT="$(python3 - <<'PY'
import json
s = json.load(open("fabric_spec.json"))
cb_of_pos = {int(p): cb for cb, p in enumerate(s["cb_pos"])}
print(min(cb_of_pos[int(p)] for p in s["tile_specs"]["X1Y1"]["LA_O.E1BEG0"]))
PY
)"
flip_bit tile_ring.bin ring_route.bin "$ROUTE_BIT"
for design in perturbed ring_ff ring_route; do
    python3 "$TOOL" decode "$design.bin" --snapshot fabric_spec.json > "$design.cfg"
done
printf '`timescale 1ps/1ps\n' > timescale.v
CONFIG_RTL="$("$VENV/bin/python" -c 'from importlib.resources import files; print(files("fabulous") / "fabric_files/FABulous_project_template_verilog/Fabric")')"
# build_bench <testbench module> <output>
build_bench() {
    iverilog -g2012 -s "$1" -o "$2" \
        "$CONFIG_RTL/"{eFPGA_Config,ConfigFSM,bitbang,config_UART,Frame_Data_Reg,Frame_Select}.v \
        Fabric/models_pack.v Tile/LOGIC4/lut4_ff_bel.v timescale.v \
        Tile/LOGIC4/LOGIC4{,_ConfigMem,_switch_matrix}.v Tile/CAP*/*.v Fabric/eFPGA{,_top}.v "$REPO/sim/$1.v"
}
# replay <bench> <design>
replay() {
    gs_run_bounded_tee "$2" "$2.sim.log" vvp "$1" "+bin=$2.bin" "+cfg=$2.cfg"
}
build_bench tb_fabric_bitstream bench
build_bench tb_fabric_ring ring_bench
replay bench cross_tile
replay bench perturbed
grep -Fxq 'PASS: tb_fabric_bitstream (96 checks, 0 failures)' cross_tile.sim.log
grep -Fxq 'FAIL: tb_fabric_bitstream (96 checks, 32 failures)' perturbed.sim.log
echo "PASS: one-bit perturbation detected"
for design in tile_ring ring_ff ring_route; do
    replay ring_bench "$design"
done
grep -Fxq 'PASS: tb_fabric_ring (316 checks, 0 failures, 0 off-edge changes)' tile_ring.sim.log
grep -Fxq 'FAIL: tb_fabric_ring (316 checks, 147 failures, 14 off-edge changes)' ring_ff.sim.log
grep -Fxq 'FAIL: tb_fabric_ring (316 checks, 272 failures, 0 off-edge changes)' ring_route.sim.log
echo "PASS: flip-flop-select and crossing-route perturbations detected"
