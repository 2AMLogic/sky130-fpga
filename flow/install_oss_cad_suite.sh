#!/usr/bin/env bash
# flow/install_oss_cad_suite.sh
#
# Shared open-flow setup, mapping and bitstream checks. Source the pins before
# either installer. Tools and scratch output default to flow/build/.
# nextpnr.sh and blinky.sh share model generation and registered synthesis.
# bitstream.sh and blinky.sh share the model snapshot and bit_gen comparison.
#
#   source "$REPO/flow/tool_versions.sh"
#   source "$REPO/flow/install_oss_cad_suite.sh"
#   install_oss_cad_suite                # optional arg: build dir
#
# install_oss_cad_suite reuses an unpacked tree with executable nextpnr and a
# matching .pin, including offline. If the tarball is present, it must also
# verify. A missing or corrupt archive needed for extraction is fetched and
# SHA-256 checked before the tree is replaced. The installer extracts the tool
# subset, puts its bin/ first on PATH and checks both tool versions.
#
# The caller gets OSS (tree path), OSS_FETCHED (1 on extraction, 0 on reuse)
# and YV / NV (yosys / nextpnr versions for the normalized log). blinky.sh and
# CI install before model generation so FABulous can use yosys. nextpnr.sh
# keeps its install after model generation. See flow/test_install_oss_cad_suite.sh.

OPEN_FLOW_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)" || return 1

install_oss_cad_suite() {
    local build="${1:-$OPEN_FLOW_DIR/build}" tgz
    OSS="$build/oss-cad-suite"
    # shellcheck disable=SC2034  # OSS_FETCHED is read by the caller (blinky.sh)
    OSS_FETCHED=0
    mkdir -p "$build/dl"
    tgz="$build/dl/$RECORDED_OSS_CAD_TARBALL"
    if [[ ! -x "$OSS/bin/nextpnr-generic" ]] || \
       [[ ! -f "$OSS/.pin" ]] || [[ "$(cat "$OSS/.pin")" != "$RECORDED_OSS_CAD_SHA256" ]] || \
       { [[ -f "$tgz" ]] && ! echo "$RECORDED_OSS_CAD_SHA256  $tgz" | sha256sum -c --quiet - >/dev/null 2>&1; }; then
        if [[ ! -f "$tgz" ]] || ! echo "$RECORDED_OSS_CAD_SHA256  $tgz" | sha256sum -c --quiet -; then
            curl -fsSL -o "$tgz" \
              "https://github.com/YosysHQ/oss-cad-suite-build/releases/download/${RECORDED_OSS_CAD_TAG}/${RECORDED_OSS_CAD_TARBALL}"
            echo "$RECORDED_OSS_CAD_SHA256  $tgz" | sha256sum -c --quiet -
        fi
        rm -rf "$OSS"; mkdir -p "$OSS"
        tar -xzf "$tgz" -C "$OSS" --strip-components=1 \
            oss-cad-suite/bin oss-cad-suite/lib oss-cad-suite/libexec \
            oss-cad-suite/share/yosys oss-cad-suite/share/nextpnr oss-cad-suite/etc
        echo "$RECORDED_OSS_CAD_SHA256" >"$OSS/.pin"
        # shellcheck disable=SC2034  # OSS_FETCHED is read by the caller (blinky.sh)
        OSS_FETCHED=1
    fi
    export PATH="$OSS/bin:$PATH"
    YV="$(yosys -V | awk '{print $2}')"
    NV="$(nextpnr-generic --version 2>&1 | grep -o 'nextpnr-[0-9][^)" ]*' | head -1)"
    echo "=== yosys $YV (pinned $RECORDED_YOSYS_VERSION), $NV (pinned $RECORDED_NEXTPNR_VERSION) ==="
    [[ "$YV" == "$RECORDED_YOSYS_VERSION" && "$NV" == "$RECORDED_NEXTPNR_VERSION" ]] || {
        echo "toolchain version mismatch" >&2; exit 1; }
}

# fabulous_venv_librelane: the librelane version installed in $VENV. Exit
# status 1 when it cannot be read (no python, or librelane absent).
fabulous_venv_librelane() {
    [[ -x "$VENV/bin/python" ]] || return 1
    "$VENV/bin/python" -c 'import importlib.metadata as m; print(m.version("librelane"))' 2>/dev/null
}

# install_fabulous_venv [build_dir] sets VENV and FAB_VENV_BUILT (1 on rebuild).
# FABulous's own pin does not reach librelane, which it imports a module that
# librelane 3.1.0 removed (issue #471), so RECORDED_LIBRELANE_VERSION is
# installed beside it -- a dependency FABulous already declares, so the
# install only narrows the resolution -- and a venv is reused only while both
# pins match.
install_fabulous_venv() {
    local build="${1:-$OPEN_FLOW_DIR/build}" version="" librelane=""
    local expected="FABulous CLI $RECORDED_FABULOUS_VERSION"
    VENV="$build/fab-venv"
    mkdir -p "$build" || return 1
    FAB_VENV_BUILT=0
    if [[ ! -x "$VENV/bin/FABulous" ]] ||
       ! version="$("$VENV/bin/FABulous" --version)" || [[ "$version" != "$expected" ]] ||
       ! librelane="$(fabulous_venv_librelane)" || [[ "$librelane" != "$RECORDED_LIBRELANE_VERSION" ]]; then
        UV_CACHE_DIR="$build/uv-cache" uv venv --clear --python python3 "$VENV" || return 1
        UV_CACHE_DIR="$build/uv-cache" uv pip install --python "$VENV/bin/python" \
            "fabulous-fpga==$RECORDED_FABULOUS_VERSION" "librelane==$RECORDED_LIBRELANE_VERSION" || return 1
        version="$("$VENV/bin/FABulous" --version)" || return 1
        if [[ "$version" != "$expected" ]]; then
            echo "FABulous version mismatch: expected '$expected', got '$version'" >&2
            return 1
        fi
        librelane="$(fabulous_venv_librelane)" || librelane=""
        if [[ "$librelane" != "$RECORDED_LIBRELANE_VERSION" ]]; then
            echo "librelane version mismatch: expected '$RECORDED_LIBRELANE_VERSION', got '${librelane:-unknown}'" >&2
            return 1
        fi
        # shellcheck disable=SC2034  # returned to the caller, like OSS_FETCHED
        FAB_VENV_BUILT=1
    fi
    echo "=== FABulous $version (pinned $RECORDED_FABULOUS_VERSION), librelane $librelane (pinned $RECORDED_LIBRELANE_VERSION) ==="
}

# run_bitstream_prereq <label> <log_name> [build_dir]
run_bitstream_prereq() {
    local label="$1" build="${3:-$OPEN_FLOW_DIR/build}" log tool attempt
    for tool in iverilog vvp python3; do
        if ! command -v "$tool" >/dev/null 2>&1; then
            echo "error: $tool not found on PATH; $label NOT RUN" >&2
            return 2
        fi
    done
    mkdir -p "$build" || return 2
    log="$build/$2"
    # The nextpnr baseline includes placer sub-timings that can vary under load.
    for attempt in 1 2 3; do
        if "$OPEN_FLOW_DIR/bitstream.sh" >"$log" 2>&1; then return 0; fi
        echo "note: flow/bitstream.sh attempt $attempt failed" >&2
    done
    echo "error: flow/bitstream.sh (toolchain/baseline) failed 3 times:" >&2
    tail -15 "$log" >&2
    return 2
}

# run_fabulous_model <log_name> [build_dir]
run_fabulous_model() {
    local build="${2:-$OPEN_FLOW_DIR/build}"
    local log="$build/$1"
    mkdir -p "$build" || return 1
    FABULOUS_SKIP_TILE_REPLAY=1 "$OPEN_FLOW_DIR/fabulous.sh" >"$log" 2>&1 || {
        echo "flow/fabulous.sh failed:" >&2
        tail -20 "$log" >&2
        return 1
    }
}

# synth_fabulous_reg <src_v> <out_json> <nextpnr_src_dir>
synth_fabulous_reg() (
    local src="$1" out="$2"
    # Resolve caller-relative input/output before using the mapping files by name.
    [[ $src == /* ]] || src="$PWD/$src"
    [[ $out == /* ]] || out="$PWD/$out"
    cd "$3" || return 1
    local raw="${out%.json}.raw.json"
    local synth="synth_fabulous -top top -ff \$_SDFFE_PP0P_ x -extra-plib prims.v -extra-plib io_prims.v -extra-map io_map.v -extra-map ff_map.v -cells-map cells_map.v"
    echo "\$ yosys -p '$synth -json ${out##*/}' ${src##*/}"
    yosys -q -p "$synth -json \"$raw\"" "$src" || return $?
    python3 - "$raw" "$out" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
m = d["modules"]["top"]
bits = set(m["ports"]["clk"]["bits"])
if any(bits & set(b) for c in m["cells"].values() for b in c["connections"].values()):
    sys.exit("clk is connected to a cell")
del m["ports"]["clk"]
json.dump(d, open(sys.argv[2], "w"))
print("stripped the unconnected top-level port clk (implicit UserCLK)")
PY
)

# snapshot_fabulous_model <pips_txt> <out_dir> [build_dir]
snapshot_fabulous_model() {
    local build="${3:-$OPEN_FLOW_DIR/build}"
    local model="$build/fabulous-run" py="$build/fab-venv/bin/python" version
    version="$("$py" -c 'import importlib.metadata as m; print(m.version("fabulous-fpga"))')" || return $?
    "$py" "$OPEN_FLOW_DIR/fasm_to_bitstream.py" snapshot --spec "$model/.FABulous/bitStreamSpec.bin" \
        --configmem "$model/Tile/LOGIC4/LOGIC4_ConfigMem.v" --pips "$1" --out "$2" --fabulous-version "$version"
}

# assemble_and_compare_bitgen <name> <post_json> <fasm> <snapshot> <out_dir> [build_dir]
assemble_and_compare_bitgen() {
    local name="$1" post_json="$2" fasm="$3" snapshot="$4" stem="$5/$1"
    local build="${6:-$OPEN_FLOW_DIR/build}" tool="$OPEN_FLOW_DIR/fasm_to_bitstream.py" rc sha
    python3 "$tool" summary "$post_json" --out "$stem.mapped.json" || return $?
    python3 "$tool" assemble --fasm "$fasm" --snapshot "$snapshot" --mapped "$stem.mapped.json" \
        --out "$stem" --filtered-fasm "$stem.logic.fasm" || return $?
    "$build/fab-venv/bin/bit_gen" genBitstream "$stem.logic.fasm" \
        "$build/fabulous-run/.FABulous/bitStreamSpec.bin" "$stem.fabulous.bin" >"$stem.bit_gen.log" 2>&1 || {
        rc=$?
        cat "$stem.bit_gen.log" >&2
        return "$rc"
    }
    cmp "$stem.bin" "$stem.fabulous.bin" || return $?
    echo "bit_gen genBitstream (FABulous) output is byte-identical to the assembler's ($name.bin)"
    sha="$(sha256sum "$stem.bin" | cut -d' ' -f1)" || return $?
    echo "$name.bin sha256 $sha"
}
