#!/usr/bin/env bash
# flow/fetch_pdk_models.sh (issue #460)
#
# The gate-sim lane's fetch of the pinned sky130_fd_sc_hd Verilog models
# (issue #130): `ciel enable` into a throwaway root under $RUNNER_TEMP, the
# bounded retry around that download (issue #453), and the two sha256 checks
# against flow/tool_versions.sh that gate exporting PDK_ROOT to $GITHUB_ENV.
#
# The one copy of the fetch code. .github/workflows/gate-sim.yml's "Fetch
# pinned sky130_fd_sc_hd models (ciel, throwaway root)" step runs this file,
# and flow/test_gate_sim_retry.sh replays this same file with a stub uvx, so
# the regression executes the script the runner executes. Until issue #460
# the code was inline in the workflow and the test recovered it from the
# YAML, which made the step's display name, its `run: |` line and its
# indentation load-bearing for the test.
#
# Inputs, all read from the CI environment and none set here:
#   CIEL_VERSION, PDK_OPEN_PDKS_REV  the pins (the workflow's env: block)
#   RUNNER_TEMP                      PDK_ROOT is created below it
#   GITHUB_ENV                       receives PDK_ROOT once both hashes pass
#
# Run from the repository root: flow/tool_versions.sh is sourced by that
# relative path. Needs bash, uvx (ciel), sha256sum and the network.
# Exit status: 0 once both model hashes are verified, non-zero otherwise --
# and then PDK_ROOT was not written to $GITHUB_ENV.

# Set here, not inherited from the caller (issue #460). The runner starts a
# step's shell with its own options, but a script the step launches through
# its shebang runs in a fresh bash without them: with no errexit of its own,
# a failed sha256 check below would not stop the PDK_ROOT export after it.
# nounset turns a missing CI variable into an immediate error instead of a
# `ciel enable` with an empty pin or a root at /pdk.
set -euo pipefail

PDK_ROOT="$RUNNER_TEMP/pdk"
# Bounded retry (issue #453). ciel downloads through httpx with the
# library's default 5 s read timeout and `ciel enable` exits 255 on
# any exception, so a single stalled read used to fail this step --
# and the whole lane -- for a PR that could not cause it (PR #449,
# run 47760074578). A failed attempt leaves nothing behind that the
# next one could mistake for a complete install: ciel stages the
# tarball in a system temp dir and removes the affected version
# directory on any download error before it exits (ciel 3.0.1,
# manage.py fetch). Only this download is retried, so a retry
# cannot mask model drift: the two sha256 checks below still run
# once, after the loop. flow/test_gate_sim_retry.sh replays this
# script with a stub uvx.
max_attempts=3
retry_delay=15
for ((attempt = 1; attempt <= max_attempts; attempt++)); do
  echo "ciel enable: attempt ${attempt} of ${max_attempts}"
  rc=0
  uvx --from "ciel==${CIEL_VERSION}" ciel enable \
    --pdk-root "$PDK_ROOT" --pdk-family sky130 \
    -l sky130_fd_sc_hd "$PDK_OPEN_PDKS_REV" || rc=$?
  if [ "$rc" -eq 0 ]; then
    echo "ciel enable: attempt ${attempt} of ${max_attempts} succeeded"
    break
  fi
  if [ "$attempt" -lt "$max_attempts" ]; then
    echo "ciel enable: attempt ${attempt} of ${max_attempts} failed (exit ${rc}); retrying in ${retry_delay} s" >&2
    sleep "$retry_delay"
  else
    echo "ciel enable: attempt ${attempt} of ${max_attempts} failed (exit ${rc}); no attempts left" >&2
    exit "$rc"
  fi
done
# Expected hashes from the shared committed source, not env:
# flow/tool_versions.sh defines variables and functions only; it
# runs no tool (issue #269).
# shellcheck source=flow/tool_versions.sh
source flow/tool_versions.sh
d="$PDK_ROOT/sky130A/libs.ref/sky130_fd_sc_hd/verilog"
echo "${RECORDED_PDK_MODELS_SHA256}  $d/sky130_fd_sc_hd.v" | sha256sum -c -
echo "${RECORDED_PDK_PRIMITIVES_SHA256}  $d/primitives.v" | sha256sum -c -
echo "PDK_ROOT=$PDK_ROOT" >> "$GITHUB_ENV"
