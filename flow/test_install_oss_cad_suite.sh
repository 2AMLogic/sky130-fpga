#!/usr/bin/env bash
# flow/test_install_oss_cad_suite.sh (issue #350): regression for the shared
# pinned-OSS-CAD-Suite installer. Needs no network and no real toolchain: the
# transport is a stub `curl` that copies a tiny fixture tarball (or corrupts
# it, on demand), the tool binaries inside the fixture are stub scripts whose
# version strings the test pins, and tar/sha256sum run for real. Covers the
# caller scenarios: empty cache (fetch + extract + stamp), second run over a
# valid unpacked tree (reuse), a matching stamp with the archive absent
# (offline reuse), a corrupt cached archive beside a valid tree (refetch and
# verify before use), a refetch that fails verification (abort, tree kept),
# re-extraction from a cached archive without a refetch, and the yosys /
# nextpnr version guard. Stub uv and bitstream.sh also exercise FABulous
# installation and the prerequisite runner used by the experiment drivers.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# The fixture runs its own executables. Use the flow scratch tree by default
# so hosts that mount /tmp noexec can run the test too.
scratch_root="${TMPDIR:-$HERE/build}"
mkdir -p "$scratch_root" || exit 1
T="$(mktemp -d "$scratch_root/test-install.XXXXXX")" || exit 1
trap 'rm -rf "$T"' EXIT
rc_all=0
expect() {  # expect <name> <want> <got>
    if [[ "$3" == "$2" ]]; then echo "ok   $1"; else echo "FAIL $1: want $2 got $3"; rc_all=1; fi
}
val() {  # val <var-name> <declare -p output> -> its value
    sed -n "s/^declare -- $1=\"\(.*\)\"\$/\1/p" <<<"$2"
}

# --- fixture: a miniature oss-cad-suite tarball with stub version strings
FIX="$T/fixture"
mkdir -p "$FIX/oss-cad-suite/bin" "$FIX/oss-cad-suite/lib" \
         "$FIX/oss-cad-suite/libexec" "$FIX/oss-cad-suite/share/yosys" \
         "$FIX/oss-cad-suite/share/nextpnr" "$FIX/oss-cad-suite/etc"
cat >"$FIX/oss-cad-suite/bin/yosys" <<'S'
#!/usr/bin/env bash
echo "Yosys TESTYOSYS (stub install_oss_cad_suite fixture)"
S
cat >"$FIX/oss-cad-suite/bin/nextpnr-generic" <<'S'
#!/usr/bin/env bash
echo "stub nextpnr-9.9.9-STUB (fixture)"
S
chmod +x "$FIX/oss-cad-suite/bin/yosys" "$FIX/oss-cad-suite/bin/nextpnr-generic"
touch "$FIX/oss-cad-suite/lib/l" "$FIX/oss-cad-suite/libexec/x" \
      "$FIX/oss-cad-suite/share/yosys/y" "$FIX/oss-cad-suite/share/nextpnr/n" \
      "$FIX/oss-cad-suite/etc/e"
TGZ="$T/oss-cad-suite-fake.tgz"
tar -czf "$TGZ" -C "$FIX" oss-cad-suite
SHA="$(sha256sum "$TGZ" | cut -d' ' -f1)"

# --- test pins: callers source the real flow/tool_versions.sh first, then
# --- this file replaces the release pins with the fixture's
cat >"$T/test-pins.sh" <<EOF
RECORDED_OSS_CAD_TAG="local-fixture"
RECORDED_OSS_CAD_TARBALL="oss-cad-suite-fake.tgz"
RECORDED_OSS_CAD_SHA256="$SHA"
RECORDED_YOSYS_VERSION="TESTYOSYS"
RECORDED_NEXTPNR_VERSION="nextpnr-9.9.9-STUB"
EOF

# --- stub curl: copies the fixture to the -o target; corrupts on demand and
# --- logs every invocation so the tests can count fetches
STUBS="$T/stubs"; mkdir -p "$STUBS"
cat >"$STUBS/curl" <<'S'
#!/usr/bin/env bash
target=""; prev=""
for a in "$@"; do
    [[ "$prev" == "-o" ]] && target="$a"
    prev="$a"
done
if [[ -z "$target" ]]; then echo "curl stub: no -o target" >&2; exit 2; fi
if [[ "${CURL_STUB_CORRUPT:-0}" == 1 ]]; then
    printf 'not a tarball; the sha256 will not match\n' >"$target"
else
    cp "$CURL_STUB_FIXTURE" "$target"
fi
echo fetched >>"$CURL_STUB_LOG"
S
chmod +x "$STUBS/curl"
[[ -x "$STUBS/curl" ]] || { echo "test stubs need an executable TMPDIR: $scratch_root" >&2; exit 1; }
export PATH="$STUBS:$PATH"
export CURL_STUB_FIXTURE="$TGZ"

# run_install <build-dir> [corrupt-fetch]: sources the real pins, then the
# fixture pins, then the installer, under the caller-side set -euo pipefail
# the real callers run with. Prints the version banner plus a declare -p line
# for each state variable the installer sets.
run_install() {  # run_install <build-dir> [CURL_STUB_CORRUPT]
    local build="$1" corrupt="${2:-0}"
    (
        set -euo pipefail
        export CURL_STUB_LOG CURL_STUB_CORRUPT="$corrupt"
        # shellcheck source=flow/tool_versions.sh
        source "$HERE/tool_versions.sh"
        # shellcheck source=/dev/null
        source "$T/test-pins.sh"
        # shellcheck source=flow/install_oss_cad_suite.sh
        source "$HERE/install_oss_cad_suite.sh"
        install_oss_cad_suite "$build"
        declare -p OSS OSS_FETCHED YV NV
    )
}
fresh_curl_log() {  # set CURL_STUB_LOG (in the current shell) to a fresh log
    CURL_LOG="$T/$1.log"; : >"$CURL_LOG"; export CURL_STUB_LOG="$CURL_LOG"
}
LOG="$T/curl1.log"; fresh_curl_log curl1

# --- 1. empty cache: fetch, verify, extract, stamp, put on PATH, check pins
B1="$T/build1"; fresh_curl_log curl1; LOG="$CURL_LOG"
out="$(run_install "$B1")"; rc=$?
expect "empty cache: exit 0" 0 "$rc"
expect "empty cache: version banner" \
    "=== yosys TESTYOSYS (pinned TESTYOSYS), nextpnr-9.9.9-STUB (pinned nextpnr-9.9.9-STUB) ===" \
    "$(head -1 <<<"$out")"
expect "empty cache: fetched flag" 1 "$(val OSS_FETCHED "$out")"
expect "empty cache: OSS path" "$B1/oss-cad-suite" "$(val OSS "$out")"
expect "empty cache: yosys version parsed" "TESTYOSYS" "$(val YV "$out")"
expect "empty cache: nextpnr version parsed" "nextpnr-9.9.9-STUB" "$(val NV "$out")"
expect "empty cache: one fetch" 1 "$(wc -l <"$LOG")"
expect "empty cache: .pin stamp" "$SHA" "$(cat "$B1/oss-cad-suite/.pin")"
[[ -x "$B1/oss-cad-suite/bin/nextpnr-generic" ]]; expect "empty cache: tree extracted" 0 "$?"
expect "empty cache: archive verified into dl" "$SHA" \
    "$(sha256sum "$B1/dl/oss-cad-suite-fake.tgz" | cut -d' ' -f1)"

# --- 2. second run over the valid tree + valid cached archive: reuse, no fetch
fresh_curl_log curl2; LOG="$CURL_LOG"
out="$(run_install "$B1")"; rc=$?
expect "second run: exit 0" 0 "$rc"
expect "second run: reuse flag" 0 "$(val OSS_FETCHED "$out")"
expect "second run: no fetch" 0 "$(wc -l <"$LOG")"

# --- 3. matching stamp with the archive absent: offline reuse, no fetch
B3="$T/build3"; mkdir -p "$B3"
cp -a "$B1/oss-cad-suite" "$B3/oss-cad-suite"
fresh_curl_log curl3; LOG="$CURL_LOG"
out="$(run_install "$B3")"; rc=$?
expect "offline reuse: exit 0" 0 "$rc"
expect "offline reuse: reuse flag" 0 "$(val OSS_FETCHED "$out")"
expect "offline reuse: no fetch" 0 "$(wc -l <"$LOG")"

# --- 3b. tree present but .pin missing, valid cached archive: re-extract
# --- from the cache WITHOUT a refetch
B4="$T/build4"; mkdir -p "$B4/dl"
cp -a "$B1/oss-cad-suite" "$B4/oss-cad-suite"
rm "$B4/oss-cad-suite/.pin"
cp "$B1/dl/oss-cad-suite-fake.tgz" "$B4/dl/"
fresh_curl_log curl4; LOG="$CURL_LOG"
out="$(run_install "$B4")"; rc=$?
expect "stampless tree: exit 0" 0 "$rc"
expect "stampless tree: re-extracted" 1 "$(val OSS_FETCHED "$out")"
expect "stampless tree: no refetch" 0 "$(wc -l <"$LOG")"
expect "stampless tree: .pin rewritten" "$SHA" "$(cat "$B4/oss-cad-suite/.pin")"

# --- 5. corrupt cached archive beside a valid tree: refetch and verify
# --- before use; the tree is re-extracted from the good archive
B5="$T/build5"; mkdir -p "$B5/dl"
cp -a "$B1/oss-cad-suite" "$B5/oss-cad-suite"
printf 'corrupt cached archive\n' >"$B5/dl/oss-cad-suite-fake.tgz"
fresh_curl_log curl5; LOG="$CURL_LOG"
out="$(run_install "$B5")"; rc=$?
expect "corrupt cache: exit 0" 0 "$rc"
expect "corrupt cache: refetched+extracted" 1 "$(val OSS_FETCHED "$out")"
expect "corrupt cache: one refetch" 1 "$(wc -l <"$LOG")"
expect "corrupt cache: cache repaired" "$SHA" \
    "$(sha256sum "$B5/dl/oss-cad-suite-fake.tgz" | cut -d' ' -f1)"
expect "corrupt cache: .pin stamp" "$SHA" "$(cat "$B5/oss-cad-suite/.pin")"

# --- 6. refetch that fails verification: abort, keep the valid tree
B6="$T/build6"; mkdir -p "$B6/dl"
cp -a "$B1/oss-cad-suite" "$B6/oss-cad-suite"
printf 'corrupt cached archive\n' >"$B6/dl/oss-cad-suite-fake.tgz"
fresh_curl_log curl6; LOG="$CURL_LOG"
out="$(run_install "$B6" 1 2>&1)"; rc=$?
expect "bad refetch: nonzero exit" 1 "$rc"
expect "bad refetch: fetch attempted then rejected" 1 "$(wc -l <"$LOG")"
[[ -x "$B6/oss-cad-suite/bin/nextpnr-generic" ]] \
    && [[ "$(cat "$B6/oss-cad-suite/.pin")" == "$SHA" ]]
expect "bad refetch: existing tree untouched" 0 "$?"
grep -q "sha256sum\|FAILED\|WARNING" <<<"$out" || grep -qi "hash" <<<"$out"
expect "bad refetch: names the verification failure" 0 "$?"

# --- 7. version guard: a reused tree whose tools report unpinned versions
B7="$T/build7"; mkdir -p "$B7"
cp -a "$B1/oss-cad-suite" "$B7/oss-cad-suite"
cat >"$B7/oss-cad-suite/bin/yosys" <<'S'
#!/usr/bin/env bash
echo "Yosys DRIFTED (wrong version)"
S
chmod +x "$B7/oss-cad-suite/bin/yosys"
fresh_curl_log curl7; LOG="$CURL_LOG"
out="$(run_install "$B7" 2>&1)"; rc=$?
expect "version guard: nonzero exit" 1 "$rc"
expect "version guard: no fetch (reuse path first)" 0 "$(wc -l <"$LOG")"
grep -q "toolchain version mismatch" <<<"$out"
expect "version guard: mismatch message" 0 "$?"

# --- FABulous install, reuse, stale environment and post-install version guard
export FAB_BUILD="$T/fab build"
cat >"$STUBS/uv" <<'S'
#!/usr/bin/env bash
set -eu
[[ "$UV_CACHE_DIR" == "$FAB_BUILD/uv-cache" ]]
venv="$FAB_BUILD/fab-venv"
echo "$1" >>"$FAB_BUILD/uv.calls"
case "$1" in
    venv)
        [[ $# == 5 && $2 == --clear && $3 == --python && $4 == python3 && $5 == "$venv" ]]
        mkdir -p "$venv/bin"
        ;;
    pip)
        [[ $# == 5 && $2 == install && $3 == --python && $4 == "$venv/bin/python" && $5 == fabulous-fpga==* ]]
        printf '#!/bin/sh\n[ "$1" = --version ] && echo "FABulous CLI %s"\n' \
            "${FAB_STUB_VERSION:-${5#fabulous-fpga==}}" >"$venv/bin/FABulous"
        chmod +x "$venv/bin/FABulous"
        ;;
    *) exit 2 ;;
esac
S
chmod +x "$STUBS/uv"
run_fab_install() (
    set -euo pipefail
    # shellcheck source=flow/install_oss_cad_suite.sh
    source "$HERE/install_oss_cad_suite.sh"
    RECORDED_FABULOUS_VERSION="$1" install_fabulous_venv "$FAB_BUILD"
    declare -p VENV FAB_VENV_BUILT
)
out="$(run_fab_install 1.0)"; rc=$?
expect "FABulous fresh install" 0 "$rc"
expect "FABulous install banner" "=== FABulous FABulous CLI 1.0 (pinned 1.0) ===" "$(head -1 <<<"$out")"
expect "FABulous venv path" "$FAB_BUILD/fab-venv" "$(val VENV "$out")"
expect "FABulous install flag" 1 "$(val FAB_VENV_BUILT "$out")"
out="$(run_fab_install 1.0)"; rc=$?
expect "FABulous matching pin" 0 "$rc"
expect "FABulous reuse flag" 0 "$(val FAB_VENV_BUILT "$out")"
expect "FABulous reuse skips uv" $'venv\npip' "$(cat "$FAB_BUILD/uv.calls")"
out="$(run_fab_install 2.0)"; rc=$?
expect "FABulous changed pin" 0 "$rc"
expect "FABulous rebuild flag" 1 "$(val FAB_VENV_BUILT "$out")"
expect "FABulous version after rebuild" "FABulous CLI 2.0" "$("$FAB_BUILD/fab-venv/bin/FABulous" --version)"
rm -f "$FAB_BUILD/fab-venv/bin/FABulous"
out="$(FAB_STUB_VERSION=wrong run_fab_install 2.0 2>&1)"; rc=$?
expect "FABulous rejects wrong version after install" 1 "$rc"
grep -Fq 'wrong' <<<"$out"
expect "FABulous mismatch reports installed version" 0 "$?"

# --- run both entry points in a scratch checkout with a controlled PATH
flow="$T/flow"; prereq_bin="$T/prereq-bin"
mkdir -p "$flow" "$prereq_bin"
cp "$HERE/"{corpus,pin_experiment,install_oss_cad_suite}.sh "$flow/"
for tool in bash dirname mkdir tail wc; do
    ln -s "$(command -v "$tool")" "$prereq_bin/$tool"
done
ln -s bash "$prereq_bin/iverilog"
ln -s bash "$prereq_bin/vvp"
cat >"$prereq_bin/python3" <<'S'
#!/usr/bin/env bash
printf '%s\n' "$@"
S
export ATTEMPTS="$T/attempts"
cat >"$flow/bitstream.sh" <<'S'
#!/usr/bin/env bash
echo attempt >>"$ATTEMPTS"
echo 'start of log'
for n in {1..15}; do echo "detail $n" >&2; done
[[ $(wc -l <"$ATTEMPTS") -ge ${PASS_ON:-1} ]]
S
chmod +x "$prereq_bin/python3" "$flow/bitstream.sh"

out="$(PATH="$prereq_bin" "$flow/corpus.sh" --cases 'a b')"; rc=$?
expect "corpus starts from a clean checkout" 0 "$rc"
expect "corpus forwards driver arguments" "$(printf '%s\n' "$flow/corpus_run.py" --cases 'a b')" "$out"
expect "clean checkout runs bitstream once" 1 "$(wc -l <"$ATTEMPTS")"
grep -Fxq 'detail 15' "$flow/build/corpus-prereq.log"
expect "corpus captures bitstream stderr" 0 "$?"

: >"$ATTEMPTS"
out="$(PATH="$prereq_bin" PASS_ON=2 "$flow/pin_experiment.sh" --case fan4 2>"$T/retry.err")"; rc=$?
expect "experiment recovers on retry" 0 "$rc"
expect "experiment forwards driver arguments" "$(printf '%s\n' "$flow/pin_experiment.py" --case fan4)" "$out"
expect "experiment stops after second attempt" 2 "$(wc -l <"$ATTEMPTS")"
grep -Fxq 'start of log' "$flow/build/pin-experiment-prereq.log"
expect "experiment captures bitstream stdout" 0 "$?"

: >"$ATTEMPTS"
out="$(PATH="$prereq_bin" PASS_ON=4 bash -euc '
    source "$1/install_oss_cad_suite.sh"
    run_bitstream_prereq experiment failed.log "$2"
' _ "$flow" "$T/alternate build" 2>&1)"; rc=$?
expect "persistent failure exits 2" 2 "$rc"
expect "persistent failure stops at three attempts" 3 "$(wc -l <"$ATTEMPTS")"
expect "failure prints final 15 log lines" "$(tail -15 "$T/alternate build/failed.log")" "$(tail -15 <<<"$out")"
[[ "$out" != *'start of log'* && "$out" == *'detail 15'* ]]
expect "failure omits earlier log lines" 0 "$?"

rm "$prereq_bin/vvp"
: >"$ATTEMPTS"
out="$(PATH="$prereq_bin" "$flow/pin_experiment.sh" 2>&1)"; rc=$?
expect "missing tool exits 2" 2 "$rc"
expect "missing tool names the experiment" "error: vvp not found on PATH; experiment NOT RUN" "$out"
expect "missing tool skips bitstream" 0 "$(wc -l <"$ATTEMPTS")"

exit "$rc_all"
