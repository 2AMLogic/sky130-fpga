# flow

Synthesis and place-and-route tooling — the `yosys` + `nextpnr` flow
referenced by `CLAUDE.md` for the fabric itself, plus `klayout-tools` (`klt`)
for sky130 physical design (layout, DRC/LVS, place-and-route).

## Script index: script -> evidence / ledger -> CI workflow

Every non-`test_*` file in `flow/`. "CI" names the workflow that runs or
path-triggers on the file (`.github/workflows/`); "-" means it is not run in CI
(see "Not run in CI" below, or it is a helper of a script that is not).
Helpers are listed with their driver. `flow/test_*` files are the regression
tests of the file named after them and run in the same workflow as their
subject. Sections below document the main scripts; this table is the map.
The `sim/` ledgers are append-only (`flow/audit_sim_ledgers.py`).

| Script | Produces / checks | CI |
| --- | --- | --- |
| `tool_versions.sh` | single source of tool pins (sourced by the others); `resolve_icarus13`: the Icarus Verilog 13.0+ resolver (`$ICARUS13_BIN_DIR`, `/opt/iverilog-13/bin`, then `$PATH`; found/not-found by exit status only) shared by `sdf-resim.sh` and `sim/sdf_port_interconnect/run.sh` (issue #443); `sky130_pdk_models_match`: the one content check for the pinned `sky130_fd_sc_hd.v` / `primitives.v` pair (each file hashed through standard input so a path containing a backslash cannot leak a `sha256sum` escaping mark; acceptance by exit status, the observed digests on stdout) shared by `tile-functional-verification.sh` and `sim/sdf_port_interconnect/run.sh` (issue #450; regression: `sim/sdf_port_interconnect/test_pdk_gate.sh`) | all flow workflows |
| `install_oss_cad_suite.sh` | `install_oss_cad_suite` checks the archive SHA-256 and tool versions for `nextpnr.sh`, `blinky.sh`, `fabric_bitstream.sh` and CI. `install_fabulous_venv` sets up the pinned FABulous CLI for `fabulous.sh` and `fabric_bitstream.sh`, with `librelane` held at `RECORDED_LIBRELANE_VERSION` (issue #471: FABulous's own pin leaves that dependency open, and librelane 3.1.0 dropped a module FABulous 2.2.0 imports, so a fresh venv failed at `FABulous --version`; a reused venv whose `librelane` differs is rebuilt, a rebuild that resolves another fails, and every run prints the installed `librelane` beside the pin). `nextpnr.sh` and `blinky.sh` share `run_fabulous_model` and `synth_fabulous_reg` for model generation and implicit-clock synthesis. `bitstream.sh` and `blinky.sh` share `snapshot_fabulous_model` and `assemble_and_compare_bitgen` to freeze the model and compare the assembler's bytes with FABulous. `run_bitstream_prereq` runs `bitstream.sh` up to three times for `corpus.sh` and `pin_experiment.sh`. Covered by `test_install_oss_cad_suite.sh`. | `fabulous-nextpnr.yml` (tools), `flow-evidence.yml` (test) |
| `pdk_root.sh` | `$PDK_ROOT`/`$PDK` resolution and `sky130_fd_sc_hd` cell-model resolution (`resolve_sky130_cell_models`: klt `libs_ref`, `$PDK_ROOT`, `~/.volare`, both model files required), sourced by `drc.sh`, `layout.sh`, `lvs.sh`, `sta-sweep.sh`, `gate-sim-bitstream.sh`, `gate-sim-routed.sh`, `test_gate_route_diag.sh`, `tile-functional-verification.sh` (issues #45, #375; regression: `test_pdk_root.sh`) | `flow-evidence.yml` (test) |
| `fetch_pdk_models.sh` | the gate-sim lane's pinned `sky130_fd_sc_hd` model fetch: `ciel enable` into `$RUNNER_TEMP/pdk` with the bounded three-attempt retry (issue #453), then the two `RECORDED_PDK_*_SHA256` checks from `tool_versions.sh` that gate exporting `PDK_ROOT` to `$GITHUB_ENV`; sets errexit, nounset and pipefail itself. The workflow's fetch step runs it and `test_gate_sim_retry.sh` replays the same file with a stub `uvx`, so the regression reads no workflow YAML (issue #460) | `gate-sim.yml` |
| `report_check.sh` | `--update`/check argument parse (`parse_update_mode`), shared `--target <dir>` validation (`target_dir_arg`, `parse_target_update_mode`, `resolve_target_mode` — an empty operand is a directory error, never an omitted flag, issue #370), the `--target`/`--update` GDS-report lifecycle `drc.sh` and `erc.sh` share (`select_target_layout` read-only refusal and `LAYOUT_DIR` switch, `init_report_paths` paths plus `build/target/` scratch isolation and missing-GDS check, `finish_report` write/read-only-exit/missing-committed-report dispatch; issue #424), `require_klt` PATH guard and `sha256_of` provenance hash, sourced by `drc.sh`, `synth.sh`, `layout.sh`, `erc.sh`, `lvs.sh`, `routed_checks.sh`, `sta-sweep.sh` (issue #265; regression: `test_report_check.sh`) | - |
| `klt_artifact.sh` | `.klt/<stage>/` artifact resolver (flat path vs. newest `run-*` copy), sourced by `layout.sh`, `sdf-resim.sh`, `layout_routed.sh`, `lvs.sh` (issue #261) | - |
| `synth_request.py` | the `klt.synthesize.request/1` body shared by `layout.sh`, `sdf-resim.sh` and `layout_routed.sh` (issue #261, the synthesize-stage sibling of `par_request.py`) | - |
| `fabulous.sh` | `design/fabulous/generator.log` and generated-versus-repository checks | `fabulous-nextpnr.yml` |
| `fabulous_summary.py` | summary of a FABulous run directory (emitted files, config-bit layout); run by `fabulous.sh` | `fabulous-nextpnr.yml` |
| `nextpnr.sh` | `design/fabulous/nextpnr.log` | `fabulous-nextpnr.yml` |
| `nextpnr_io_overlay.py` | harness-only pad model applied to a scratch copy of the nextpnr model (ADR-0005); run by `nextpnr.sh` | `fabulous-nextpnr.yml` |
| `bitstream.sh` | `sim/bitstream/` fixtures | `fabulous-nextpnr.yml` |
| `fasm_to_bitstream.py` | FASM -> frame stream assembler used by the fixtures, corpus and gate replays | `fabulous-nextpnr.yml`, `gate-sim.yml` |
| `configmem_frames.py` | frame adapter for `design/fabulous/tb_configmem_equiv.v` | `fabulous-nextpnr.yml` |
| `configmem_bad_inputs.py` | malformed map / vector cases (and valid controls) for `design/fabulous/tb_configmem_equiv.v`; run by `fabulous.sh` and `test_gate_sim_verdict.sh` (issue #200) | `fabulous-nextpnr.yml`, `gate-sim.yml` |
| `generated_tile_replay.sh` | `sim/generated_tile_replay.txt`, `sim/configmem_fabulous_equiv.txt` | `fabulous-nextpnr.yml` |
| `gate_sim_verdict.sh` | PASS / FUNC_FAIL / INFRA classifier and `SIM_TIMEOUT_SECONDS` budget helpers, sourced by the gate and replay scripts | `gate-sim.yml`, `fabulous-nextpnr.yml` |
| `sim_budget.py` | the same wall-clock budget for the Python drivers (reads the default from `gate_sim_verdict.sh`) | `gate-sim.yml` |
| `corpus.sh`, `corpus_run.py` | `design/fabulous/corpus/results.txt` (routability corpus, opt-in) | - |
| `blinky.sh` | one-command blinky demo: RTL -> bitstream -> simulated blink (issue #324); measured wall clock in `README.md`'s quick start | `fabulous-nextpnr.yml` |
| `check_regbel_fixtures.py` | registered-BEL fixture metadata check (`design/fabulous/corpus/corpus.json`) | `gate-sim.yml`, `fabulous-nextpnr.yml` |
| `pin_experiment.sh`, `pin_experiment.py` | `design/fabulous/corpus/pin_experiment_results.txt` (opt-in pin-index experiment, issue #137) | `pin_experiment.py` path-triggers `fabulous-nextpnr.yml`; the `.sh` driver is not run. `pin_experiment.py` is also loaded by `pin_fixtures.py verify`, so `gate-sim.yml` runs it in the pin-fixture replays (issue #442) |
| `pin_fixtures.py` | index/provenance check of `sim/bitstream/pin_experiment/` fixtures | `fabulous-nextpnr.yml`, `gate-sim.yml` (`sim/pin_fixture_replay.sh` and `sim/pin_fixture_negative.sh` run its `verify` / `corrupt` modes from `gate-sim-bitstream.sh`) |
| `lut_basis.py` | 73-stream LUT-address basis for `sim/tb_lut_basis.v` | `gate-sim.yml`, `fabulous-nextpnr.yml` |
| `route_diag.py`, `ctrl_route.py`, `output_route.py` | route diagnostic suites for `sim/tb_route_diag.v`, `sim/tb_ctrl_route.v`, `sim/tb_output_route.v` | `gate-sim.yml`, `fabulous-nextpnr.yml` |
| `route_diag_negative.py` | legal-other-source negative controls N7/N8/N9 for those suites | `gate-sim.yml` |
| `route_diag_helpers.sh` | sourced helper holding the shared per-case diagnostic replay run, cfg readback, coverage and failing-case checks (`rd_run`, `rd_cfg_ok`, `rd_cov_ok`, `rd_failing_cases`) and the `RD_COUNT` (73 / 64 / 20 / 112) / `RD_SUMMARY` contract for the LUT basis and the three route suites (`RD_SUITES="route ctrl outroute"`), sourced by `generated_tile_replay.sh`, `gate-sim-bitstream.sh` and `gate_route_diag.sh` (issues #260, #409, #426) | `gate-sim.yml`, `fabulous-nextpnr.yml` |
| `gate-sim-bitstream.sh` | `sim/logic_tile_bitstream_gate_results.txt` (EXPERIMENTAL, zero-delay) | `gate-sim.yml` |
| `gate_route_diag.sh` | sourced by `gate-sim-bitstream.sh` (`flow/route_diag_helpers.sh` must be sourced first; refuses otherwise); route diagnostic replay (feeds the same ledger) | `gate-sim.yml` |
| `gate-sim-routed.sh` | `sim/logic_tile_routed_gate_results.txt` (EXPERIMENTAL, zero-delay) | `gate-sim.yml` |
| `sdf-resim.sh`, `sdf_annotate_shim.py`, `sdf_canonicalize.py` | SDF-annotated gate-level re-simulation | `sdf_annotate_shim.py`: `gate-sim.yml` (`sim/sdf_port_interconnect/run.sh` generates its annotation shim with it); the others: - |
| `sdf_sanitize_names.py`, `test_sdf_sanitize_names.py` | retired evidence harness: paired netlist + SDF escaped-identifier rename tried under issue #213 for klayout-tools#2897, never wired into `sdf-resim.sh` and superseded by the escaped-divider rename `klt` itself performs since v0.8.0 ([klayout-tools#3293](https://github.com/2AMLogic/klayout-tools/pull/3293)). Kept checked in only as the harness of the append-only record [`20261017-sdf-sanitize-d811bcd`](../measurements/timing-characterization/records/20261017-sdf-sanitize-d811bcd.md), which pins its SHA-256; see the #213 note under `sdf-resim.sh` below | `flow-evidence.yml` (unit test) |
| `synth.sh` | generic-cell netlist | - |
| `layout.sh`, `synth_request.py`, `par_request.py`, `par_report_trim.py`, `gds_canonicalize.py` | `layout/logic_tile.gds`, `.def`, `.par.json` | - |
| `drc.sh`, `drc_report_trim.py` | `layout/logic_tile.drc.json` | - |
| `lvs.sh`, `lvs_report_trim.py`, `lvs_declared_pins.py` | `layout/logic_tile.lvs.json` | - |
| `erc.sh`, `erc_report_trim.py`, `erc_supply_spec.json` | `layout/logic_tile.erc.json` | - |
| `sta-sweep.sh`, `sta_report_trim.py`, `sta_sanitize_names.py`, `sta_envelope_check.py` | `measurements/timing-characterization/logic_tile.sta.json` | - |
| `sta_path_identity.py`, `sta_path_identity_job.py`, `bel_to_track.tcl` | `measurements/timing-characterization-experimental/path-identity/` and `bel-to-track/` (EXPERIMENTAL, issue #117): the composed tile's binding-path identity -- two 18-corner `klt sta` requests over the committed DEF and SPEF, one with every `cfg[...]` input excluded -- and the BEL-output-to-track-output segment, one native OpenSTA `report_checks -through` query per corner (`bel_to_track.tcl`) on a fixed route. Both run on the Spot heavy image (`repo-script`, 2am#6548); `stage` / `summarize` / `publish` / `table` are the worker-side phases | `flow-evidence.yml` (unit test only; the fleet run is not run in CI) |
| `test_signoff_target.sh` | the read-only `--target <dir>` flag on `drc.sh`/`erc.sh`/`lvs.sh`/`sta-sweep.sh` (issue #259): default-path `klt` argv+cwd fixture, target argv, write-mode refusals, `--routed` alias, and the explicit empty-operand refusal on every driver incl. write modes (issue #370). Stubs `klt`/`openroad`/`yosys` on `PATH` — needs no klt, PDK or network (run manually: `./flow/test_signoff_target.sh`) | `signoff.yml` |
| `layout_routed.sh`, `layout_routed_record.py`, `routed_checks.sh`, `routed_pitch.py` | `layout/experimental/` composed-tile canary (EXPERIMENTAL) | - |
| `_report_trim.py` | shared driver of the `*_report_trim.py` scripts | - |
| `audit-evidence.sh`, `audit_evidence.py` | `measurements/claim-traceability.md` audit | `flow-evidence.yml` |
| `audit_sim_ledgers.py` | append-only guard for the `sim/*.txt` ledgers | `flow-evidence.yml` |
| `check_status_claims.py` | README/framework-gaps status drift check | `flow-evidence.yml` |
| `gen_bitstream_format.py` | `design/bitstream-format.md` drift check | `flow-evidence.yml` |
| `def_to_netlist.py`, `test_def_to_netlist.py` | `layout/logic_tile.asbuilt.v`: signal-only Verilog recovered from the routed `layout/logic_tile.def` (no PDK, SDF or klt needed); `--check` fails on drift (issue #358) | `flow-evidence.yml` |
| <a name="tile-functional-verification"></a>`tile-functional-verification.sh`, `tile_sdf_probe_gate.py` | Runs the four `sim/tb_logic_tile.v` checks from `sim/cocotb/test_logic_tile.py` on `layout/logic_tile.asbuilt.v` with `klt functional-verification` 0.9.1, first at zero delay and then with SDF annotation. Checks `$PDK_ROOT` then `klt pdk find` for `sky130_fd_sc_hd` models whose two file hashes match `flow/tool_versions.sh`. Keeps bare names for the result and log artifacts, drops their digests and scope, zeroes each test’s `real_time_s` and makes the SDF path repo-relative. Check mode diffs the results against `logic_tile.fv-zero-delay.json` and `logic_tile.fv-sdf.json` in `measurements/timing-characterization/`. `--update` rewrites both. Issue #360 cites the annotated envelope for T1 item 7, with BEL-level coverage only. See the [issue #359 record](../measurements/timing-characterization/records/20261121-183351-787c7ca.md) and the [cocotb tile regression](../sim/README.md#cocotb-tile-regression-zero-delay-vs-sdf-annotated-issue-359). Because those four checks pass identically on both legs, the driver then runs the SDF settle-time probe `sim/cocotb/test_logic_tile_sdf_probe.py` on the same two requests and commits `logic_tile.sdf-probe-zero-delay.json` / `logic_tile.sdf-probe-sdf.json` beside the pair; `tile_sdf_probe_gate.py` refuses a missing or malformed reading and requires the annotated leg to settle at least 0.1 ns later on both probed paths (issue #382; regression: `test_tile_sdf_probe_gate.py`). | `flow-evidence.yml` (the gate’s unit test only; the cocotb runs are not run in CI) |
| `fabric_bitstream.sh` | multi-tile 2x2 fabric bitstream replay: `sim/bitstream/fabric_2x2/` goldens, `sim/fabric_bitstream_results.txt` (EXPERIMENTAL, issues #355, #477; see `sim/README.md`); run by `bitstream.sh` | `fabulous-nextpnr.yml` |
| `fabric_loop_checks.py` | no combinational cycle in the configured 2x2 array, routed selections and BEL bits kept, focused feedback fixtures (issue #484); needs the generated 2x2 snapshot, so `fabric_bitstream.sh` runs it | `fabulous-nextpnr.yml` |
| `tile_hops.py`, `test_tile_hops.py` | fails unless a routed design has a cell-to-cell LOGIC4-to-LOGIC4 hop going each of N, E, S and W; used by `fabric_bitstream.sh` (issue #477) | `fabulous-nextpnr.yml` (checker), `rtl-sim.yml` (test) |
| `functional-verification.sh` | `signoff/item-5-functional-verification.json`: `klt functional-verification` of `sim/cocotb/test_bitstream_fabric.py` over the committed `sim/bitstream/*.bin` (issue #228) | - |
| `_modload.py` | shared `load_module(name, path)` helper for the `flow/` scripts and their unit tests (imported by e.g. `_stream_gen.py`, `pin_experiment.py`) | `gate-sim.yml` (every file under `flow/` and `sim/` triggers it, issue #442); `fabulous-nextpnr.yml` with its callers |
| `_stream_gen.py` | shared scaffolding of the frame-stream generators `ctrl_route.py`, `output_route.py`, `route_diag.py`, `lut_basis.py` and `route_diag_negative.py` | `gate-sim.yml` (every file under `flow/` and `sim/` triggers it, issue #442); `fabulous-nextpnr.yml` with its callers |

## Toolchain versions

`flow/layout.sh`'s and `flow/sta-sweep.sh`'s check mode (the `./flow/*.sh`
default, no-argument invocation) diffs freshly regenerated output against
the artifacts committed under `layout/` and
`measurements/timing-characterization/`. That diff is only a meaningful
reproducibility check against the **same** `klt` (klayout-tools) and
OpenROAD versions that produced the committed copies — `klt`/OpenROAD make
no output-format stability guarantee across releases, and neither this repo
nor klayout-tools currently pins one.

**Recorded toolchain** (produced the artifacts currently committed under
`layout/` and `measurements/timing-characterization/`, per
`layout/logic_tile.erc.json`'s own `provenance.klt_version` pin and the
successor records
`measurements/timing-characterization/records/20260921-062500-e8a37ad.md` /
`20260921-062530-e8a37ad.md`):

| Tool | Version |
|------|---------|
| `klt` (klayout-tools) | `0.5.0+g2b7caa9939af` |
| OpenROAD | `26Q3-1278-g4421880472` |
| KLayout (via `klt`) | `0.30.12` (last recorded under the 0.3.0 pin; not re-pinnable from the current reports, which do not echo it) |

**Recorded STA toolchain** (issue #68). This produced the timing evidence
`flow/sta-sweep.sh` currently commits under
`measurements/timing-characterization/`:
- the 36 per-corner reports;
- the multi-corner item-5 envelope `logic_tile.sta.json`;
- the sanitized SPEF `logic_tile.spef`.

Record:
`measurements/timing-characterization/records/20261027-201500-9111a08.md`
(issue #228, klt 0.8.0; supersedes `20261008-234741-dc615b4`).

| Tool | Version |
|------|---------|
| `klt` (klayout-tools) | `0.8.0` (`RECORDED_STA_KLT_VERSION`; PyPI `klayout-tools==0.8.0`) |
| OpenROAD | `26Q3-1510-g6cb3f2b704` (`RECORDED_STA_OPENROAD_VERSION`; image pinned by digest in the host wrapper) |

This was a deliberate design-flow upgrade. Only a `klt sta` that emits
`timing_status` (klayout-tools#1865) and accepts `pdk.corners`
(klayout-tools#1871) produces an envelope `klt signoff` can grade for T1
item 5. It is pinned **separately** from `RECORDED_KLT_VERSION` because the
layout artifacts were not regenerated, and they do not regenerate
byte-identically under the newer toolchain (record
`20261008-233733-23e6b5e`). Bumping the shared pin would misstate their
lineage. Measured drift against the 0.5.0 lineage:
- every LEF-only WNS is unchanged;
- SPEF-annotated WNS moves by -0.1 to +0.9 ps;
- the binding corner `ss_n40C_1v28` moves 15.2146 -> 15.2145 ns, -0.1 ps
  against ADR-0003's figure of record;
- every verdict is unchanged.

Issue #228 re-ran the sweep under `klayout-tools==0.8.0`: no metric or verdict
moved; only `schema_version`, the SPEF `*VERSION` header (and so `spef_sha256`)
and fields the 0.8.0 response adds changed (record `20261027-201500-9111a08`).

`flow/sta-sweep.sh` prints its banner against this pair.

**Recorded LVS toolchain** (issue #69). This produced the committed
`layout/logic_tile.lvs.json`:

| Tool | Version |
|------|---------|
| `klt` (klayout-tools) | `0.8.0` (`RECORDED_LVS_KLT_VERSION`; PyPI `klayout-tools==0.8.0`) |
| OpenROAD (reference-netlist regeneration only) | `26Q3-1510-g6cb3f2b704` |

Bump rule, as for the STA pin: a deliberate design-flow upgrade, pinned
**separately** from `RECORDED_KLT_VERSION`. Re-enabling `klt lvs`'s
power-connectivity check needs a klt carrying klayout-tools#2121 (merge
commit `fa034fb670d8`, 2026-09-19). The 0.5.0 layout pin is 30 commits
behind that merge; `0.7.0+g4cbdfa769875` is 725 commits past it (checked
with the GitHub compare API). The GDS, DEF and par report were not
regenerated: `./flow/lvs.sh --update-report` rewrites only the LVS report,
and `layout/logic_tile.gds` stayed byte-identical. ERC and PAR keep
their own lineages (`provenance.klt_version` in the ERC report;
`RECORDED_KLT_VERSION` for PAR). Reproduce in a throwaway env without
touching the host klt:
`uvx --from "klayout-tools==0.8.0" klt ...`, or put that klt first on
`$PATH` and run `./flow/lvs.sh` (with `PDK_ROOT=~/.volare PDK=sky130A` on a host
whose default PDK root resolves a different revision than `RECORDED_PDK_VERSION`). `flow/lvs.sh` prints its klt banner
against this value. The `flow/layout.sh` it calls prints its own banner
against `RECORDED_KLT_VERSION`, and that one warns.

**0.8.0 (issues #227, #228).** The signoff grader moved to
`klayout-tools==0.8.0` in #227. #228 re-ran the LVS and STA evidence under it
and moved `RECORDED_LVS_KLT_VERSION` and `RECORDED_STA_KLT_VERSION`
accordingly. `./flow/lvs.sh` under 0.8.0 reports `status: match` and
`power_connectivity.status: match` with top-level pin anchoring on
(`topology.top_level_pins_anchored`, 94 pins, no `hints.rejected`); the
`status: mismatch` with 28 `hints.rejected` seen in #227 did **not**
reproduce against the committed GDS with the recorded PDK
(`PDK_ROOT=~/.volare PDK=sky130A`). `RECORDED_KLT_VERSION` (layout/PAR/ERC/DRC
lineage) is **not** moved: `flow/layout.sh` under 0.8.0 does not reproduce the
committed GDS or routed DEF, so those artifacts were not regenerated.
Issue #245 measured that drift: against the committed klt-0.5.0 layout, a
check-mode `flow/layout.sh` run is **physical**, not cosmetic (45 of 47 logic
cells and all 137 nets differ, independent of the PDK revision), though every
verdict in `par.json` still passes. See
`measurements/layout-reproducibility/records/20261107-213000-9e83907.md`.
Issue #252 then re-ran that regeneration under the **pinned `0.8.0` release**
and measured it: the regenerated layout is DRC-, LVS- (including power
connectivity) and ERC-clean and setup/hold-clean at all 18 corners, with the
binding setup corner still `ss_n40C_1v28` and its SPEF WNS moving
15.2145 -> 15.0971 ns (-117.4 ps). An **observation only** -- no spec row,
decision record or `signoff/` pin changes, and nothing under `layout/` was
regenerated or committed. See
`measurements/layout-reproducibility/records/20261114-043307-515714f.md`,
which also lists what a full re-stamp would have to regenerate.
Item 5's functional-verification envelope comes from
`flow/functional-verification.sh` (cocotb, run as
`uvx --from "klayout-tools[functional-verification]==0.8.0" klt`).

`flow/layout.sh`, `flow/sta-sweep.sh` and `flow/sdf-resim.sh` all source
`flow/tool_versions.sh` and print the installed `klt`/OpenROAD versions at
the top of every run, with a warning if they differ from the table above
(`RECORDED_KLT_VERSION` / `RECORDED_OPENROAD_VERSION` in that file;
`flow/sta-sweep.sh` compares against `RECORDED_STA_KLT_VERSION` /
`RECORDED_STA_OPENROAD_VERSION` instead). This is
**informational, not enforced** — there is no pinned container image, so a
mismatch does not abort the script. (CI exists: see "Continuous integration"
below for what it does and does not reproduce.)

### Recorded PDK revision

The same file also pins the **PDK** revision the committed artifacts were
produced against (`RECORDED_PDK_VERSION`, issue #34):

| | Revision |
|---|---|
| sky130A | `open_pdks c6d73a35f524070e85faff4a6a9eef49553ebc2b` |

Unlike the tool versions, this one is mostly redundant — `klt
place-and-route` and `klt sta` write `provenance.pdk.{name,version}` into
their own reports, so `layout/logic_tile.par.json` and all 36 per-corner
reports under `measurements/timing-characterization/corners/` already carry
it, and check mode's diff fails if the installed PDK differs. **`klt drc`
and `klt lvs` now pin it in-artifact too**: on klt builds after the
klayout-tools#1901 fix both write a real `provenance.pdk.{name,version}`
(pre-fix builds wrote `provenance.pdk: null` even when invoked with
`--pdk sky130A`), and the committed `layout/logic_tile.drc.json` /
`layout/logic_tile.lvs.json` have carried the in-artifact pin since the
2026-09-21 re-stamp (issue #41, PR #55). The one committed report that
still records no PDK revision is `layout/logic_tile.erc.json` — `klt erc`
writes no provenance block at all and reads no PDK install
(klayout-tools#2036) — so that claim inherits its pin from
`RECORDED_PDK_VERSION`. `flow/drc.sh` and `flow/lvs.sh` therefore print
`print_pdk_version_banner` — the same warn-on-mismatch shape, now a
double-check on top of the in-artifact pins and the stated pin for the
ERC claim. T1 checklist item 9 ("every claimed measurement has a
committed testbench and a pinned PDK version") is what this is for; the
full claim-by-claim walk is `measurements/claim-traceability.md`.

**The two LVS reports** (`layout/logic_tile.lvs.json`,
`layout/experimental/logic_tile_routed.lvs.json`) pin `open_pdks f6eeac7d` under
[ADR-0008](../spec/decisions/0008-lvs-reports-pdk-revision.md), so their check
mode reports a `provenance.pdk` difference on the recorded revision.

**The one deliberate exception (issue #117):** the composed-tile
path-identity evidence under
`measurements/timing-characterization-experimental/path-identity/` and its
record pin `open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7` -- the ciel
install the fleet moved to (2am#4541) and the only sky130A deck on the Spot
heavy image, where that measurement has to run because no worker may run
OpenROAD; the volare `c6d73a35…` build is no longer fetchable.
`flow/audit_evidence.py`'s `ALLOWED_PDK_DRIFT` admits exactly those paths at
exactly that revision, and the two `*.sta.json` reports only while every
corner's `deck.content_hash` equals the committed `c6d73a35` envelope's --
the 18 `sky130_fd_sc_hd` liberty files are byte-identical between the two
builds, so the timing decks are the pinned ones by content. Bumping
`RECORDED_PDK_VERSION` is a repo-wide re-stamp and stays a separate
decision.

**Known drift (issue #23, unverified byte-level root cause):** running
check mode against `klt 0.4.0` instead of the recorded toolchain has been
observed to report `flow/layout.sh` non-reproducibility (differing
`wirelength_um`, plus a fill-cell placement diff) and `flow/sta-sweep.sh`
`spef.sta.json` diffs confined to the `spef_sha256` provenance field —
while every *numeric* field in both reports (worst-case slack, total
negative slack, nets-annotated counts, status) reproduced exactly at every
corner. This looks like a `klt place-and-route` / `klt extract --spef`
output-formatting change between those two `klt` releases, not a
correctness regression, but that has not been confirmed by a byte-level
diff against an archived `0.3.0` run. **If your check-mode run fails and
the toolchain-version warning above fired, rule out toolchain drift before
treating the failure as a design regression** — re-run against the recorded
toolchain if available, or inspect whether the diff is confined to
provenance/byte-format fields (as in the known case above) versus an actual
numeric/status change.

**2026-09-21 re-stamp and its verification (issue #41).** The post-PDN
artifacts were produced under klt `0.5.0+g2b7caa9939af`; the check-mode
diffs of `flow/layout.sh`, `flow/lvs.sh`, `flow/drc.sh` and `flow/erc.sh`
were then re-verified byte-reproducible on the same tree under klt
`0.5.0+g2b1e55e51bb8.dirty` — the GDS and DEF regenerate byte-identical,
and every verdict field (DRC clean/0, LVS match/1-warning,
ERC 0 findings/0 antenna violations, par slacks/wirelength/utilization)
is unchanged. Two envelope-only differences of the newer klt were
normalized rather than papered over: `flow/par_report_trim.py` now strips
the per-run `engine_logs[]` bookkeeping (random invocation ids), and
`flow/drc.sh` / `flow/lvs.sh` resolve the PDK themselves so the
resolution-path `provenance.pdk.source` string the newer klt writes stays
deterministic. One moving part is **outside** this repo's control and is
currently blocking re-runs of the SPEF-annotated legs of
`flow/sta-sweep.sh` and the SDF-update gate of `flow/sdf-resim.sh` on the
verifying host: the operator-local `openroad` wrapper runs an unpinned
`openroad/orfs:latest` image (now `26Q3-2276-g4a7cf9b22a`, recorded
toolchain `26Q3-1278`), under whose OpenSTA build the SPEF annotation of
this design's escaped-identifier nets regresses to incomplete
(klayout-tools#1623/#1624 family — `partially_unannotated_driver_count:
40`, `annotation_complete: false` at the first corner). Both harnesses
correctly refuse to record on such a run; the committed per-corner
reports and the committed SDF remain the recorded-toolchain evidence,
and the successor records under
`measurements/timing-characterization/records/` document that lineage.
**Correction (issue #68).** The annotation regression on the
`flow/sta-sweep.sh` legs was misattributed to the OpenROAD image. Under
OpenROAD `26Q3-1510` it is fully explained by a `klt extract` change:
since klayout-tools#2145, dotted net names are written as `_` in the SPEF.
`--def-net-connections` still keys its pin table by the dotted DEF names,
so the 40 hierarchical nets lost their `*CONN` blocks. Filed as
klayout-tools#2903, and worked around by
`flow/sta_sanitize_names.py def-connections`. With the workaround the
sweep runs annotation-complete at every corner (record
`20261008-234741-dc615b4`). The `26Q3-2276` image was not re-tested, and
the `flow/sdf-resim.sh` leg was not re-examined.

## Continuous integration

`.github/workflows/flow-evidence.yml` (issue #109) runs
`flow/audit-evidence.sh` on pull requests touching `flow/`, `sim/`,
`design/rtl/logic_tile.v`, `layout/` or `measurements/` (and, in the same job,
`flow/check_status_claims.py` and the `sim/` ledger append-only guard
`flow/audit_sim_ledgers.py`, both below). It needs no
toolchain, so it is exactly reproducible on a stock runner and fails on a
drifted claim or pinned script hash (the #53 failure mode). Other workflows:
`signoff.yml` (manifest re-grade), `rtl-sim.yml` (Icarus testbenches),
`gate-sim.yml` (issues #130, #189: zero-delay gate-level re-sims on pull
requests touching anything under `flow/`, `sim/`, `design/rtl/`,
`layout/experimental/` or `measurements/timing-characterization/`, or
`design/fabulous/tb_configmem_equiv.v` -- the directory form, so every helper
these scripts load from `flow/` or `sim/` triggers the lane without an entry
of its own (issue #442); runs `flow/gate-sim-bitstream.sh --negative`,
`flow/gate-sim-routed.sh`, `flow/test_gate_sim_verdict.sh`,
`flow/test_sim_budget.sh`, `flow/test_gate_sim_retry.sh`,
`flow/test_route_diag_negative.py` and
`flow/test_gate_route_diag.sh`; EXPERIMENTAL, functional only, see below),
`fabulous-nextpnr.yml` (G1 logs, plus the generated-versus-repository
replay: `flow/fabulous.sh` runs `flow/generated_tile_replay.sh`, which replays
every committed stream on the FABulous-generated LOGIC4 tile and on the
repository composition `design/rtl/logic_tile_routed.v`, so the workflow's
`pull_request` paths list names both composition RTL files
(`logic_tile_routed.v`, `logic_tile_switch_matrix.v`), `lut4_slice.v`, the
testbench, the fixtures, and every helper the replay runs or sources
(`gate_sim_verdict.sh`, `check_regbel_fixtures.py`, `pin_fixtures.py` (which loads `pin_experiment.py`),
`fasm_to_bitstream.py`, `configmem_frames.py`, `configmem_bad_inputs.py`). A change to any one of them
alone selects the job; extend that list when the scripts gain an input).

Not run in CI, and why (recorded as the finding of issue #109 rather than
weakening any check mode):

- `flow/layout.sh` (and `flow/lvs.sh`, which re-runs its check mode)
  regenerates GDS/DEF byte-for-byte against artifacts produced by klt
  `RECORDED_KLT_VERSION` and OpenROAD `RECORDED_OPENROAD_VERSION`. Those are
  development builds (git-suffixed klt; a specific OpenROAD build) with no
  published package or download this repo can fetch from the pins: PyPI
  carries only plain `klayout-tools` releases, which per
  `RECORDED_*_KLT_VERSION` notes do not regenerate byte-identically.
- `flow/layout_routed.sh` likewise needs the pinned `openroad`.
- All klt flows also need a sky130A install at `RECORDED_PDK_VERSION`
  (an open_pdks commit); no reproducible, pinned fetch of that revision is
  recorded in `flow/tool_versions.sh`.
- `flow/sta-sweep.sh` (18 corners) and `flow/sdf-resim.sh` are too heavy for
  per-PR CI; a scheduled job is a possible later step.

Unblocking these requires published artifacts for the pinned OpenROAD and PDK
revisions (or re-stamping the committed artifacts under a fetchable
toolchain); pins would still live only in `flow/tool_versions.sh`.

## Current contents

### `flow/generated_tile_replay.sh` - committed streams through the generated LOGIC4 tile (issue #140)

Run by `flow/fabulous.sh` after it has generated into `flow/build/fabulous-run/`
(by hand: `flow/generated_tile_replay.sh flow/build/fabulous-run flow/build`).
It compiles `sim/tb_logic_tile_bitstream.v` with `-DGEN_TILE` against the
generated `LOGIC4.v` and its generated ConfigMem, matrix and BELs, and also
against `design/rtl/logic_tile_routed.v`. Every baseline, corpus and
pin-experiment stream is replayed through the generated tile's
`FrameData`/`FrameStrobe` ports and checked with the independent oracles.
Three scratch composition mutations must each fail functionally. It then runs
the LUT basis diagnostic (issue #172): `flow/lut_basis.py <out dir>` assembles
73 diagnostic streams (one-hot INIT for every address of every BEL, plus
all-ones/all-zero clearing cases) through the existing assembler, and
`sim/tb_lut_basis.v` checks every BEL output against the selected address on
both compositions, with three scratch mutants (LUT-input permutation, BEL
INIT-bit swap, BEL A/B slice swap) that must fail on the predicted cases.
Then the LUT-input route diagnostic (issue #176): `flow/route_diag.py`
assembles 64 streams (4 BELs x 4 input pins x 4 edges, the required set read
from the frozen pip model) and `sim/tb_route_diag.v` drives each selected
boundary track against the disagreeing unselected tracks on both compositions,
with three scratch matrix source-permutation mutants that must fail on the
predicted routes. Then the control-jump route diagnostic (issue #181):
`flow/ctrl_route.py` assembles 20 streams (4 enables x 4 edges + the shared
reset x 4 edges, read from the frozen pip model) and `sim/tb_ctrl_route.v`
checks FF capture/hold/reset/reset-over-enable against a stimulus-driven
register model on both compositions, with five scratch matrix mutants
(source permutations and enable-destination aliases) that must fail on the
predicted cases. Then the boundary output-route diagnostic (issue #180):
`flow/output_route.py` assembles 112 streams (16 output tracks x 7 sources,
read from the frozen pip model) and `sim/tb_output_route.v` observes the tile
boundary directly (no CAP loopbacks) on both compositions, with four scratch
matrix mutants (two source permutations, two sink select-field aliases) that
must fail on the cases `flow/output_route.py predict` derives independently.
Unit tests: `flow/test_lut_basis.py`, `flow/test_route_diag.py`,
`flow/test_ctrl_route.py`, `flow/test_output_route.py` (run by `sim/run.sh`).
Takes about 4 minutes, iverilog only, run serially. EXPERIMENTAL; details and non-claims
are in `sim/README.md`, evidence in `sim/generated_tile_replay.txt`.

### `flow/nextpnr.sh` - nextpnr on the generated LOGIC4 model (G1, issue #87)

Runs `flow/fabulous.sh` (with `FABULOUS_SKIP_TILE_REPLAY=1`: only the model is
needed, so the integrated replay above is skipped there), then pinned yosys + `nextpnr-generic --uarch fabulous`
via the shared installer `flow/install_oss_cad_suite.sh` (YosysHQ OSS CAD
Suite tarball, sha256-verified, unpacked into the untracked
`flow/build/oss-cad-suite/`; pins in `flow/tool_versions.sh`) on
`design/fabulous/nextpnr/top.v`, and diffs the normalized log against the
committed `design/fabulous/nextpnr.log` (`--update-log` rewrites it). Needs
network on first run (~750 MB download); nothing is installed host-wide.

### `flow/bitstream.sh` - FASM to bitstream fixtures (G5/G6 harness, issue #74)

Runs `flow/nextpnr.sh` (which now also maps the registered example
`design/fabulous/nextpnr/top_reg.v`), freezes the generated bitStreamSpec /
ConfigMem / pip model, assembles each design's FASM with
`flow/fasm_to_bitstream.py`, requires FABulous's own `bit_gen genBitstream` to
produce a byte-identical stream, and diffs the result against the committed
`sim/bitstream/` fixtures (`--update` rewrites them). `./sim/run.sh` uses the
committed fixtures only (no mapping tool). Experimental single-LOGIC4 harness
coverage; see `sim/README.md`. `python3 flow/test_fasm_to_bitstream.py` runs the
assembler/decoder unit tests (stdlib only).

### `flow/corpus.sh` - bounded single-tile routability corpus (issue #115)

EXPERIMENTAL decision evidence for ADR-0004 item 3. Runs `flow/bitstream.sh`
(pinned toolchain, model, baseline fixtures), then `flow/corpus_run.py`:
every (case, seed) of `design/fabulous/corpus/corpus.json` is synthesized,
topology-checked, mapped with the pinned nextpnr, and classified (`success`,
`route_fail`, `route_nonconvergent`, `capacity_packing`; synthesis, topology
and tool problems fail the run and are never reported as unroutability). Each
success is assembled, byte-compared with FABulous `bit_gen genBitstream` and
simulated against an independent oracle; any deviation from the recorded
`expect` fails the run with an evidence-review message. `--update` rewrites
`sim/bitstream/corpus/`; `--append-record FILE` appends a dated record. Needs
the `flow/nextpnr.sh` prerequisites plus Icarus Verilog. See
`design/fabulous/corpus/README.md`.

### `flow/blinky.sh` - the one-command blinky demo (issue #324)

Takes `design/fabulous/nextpnr/blinky.v` (a one-bit divider: after a
synchronous reset the output toggles on every rising edge with `en` held high,
so the blink period is two input clocks) from RTL to a simulated blink in one
command: the pinned OSS CAD Suite is installed by the shared
`flow/install_oss_cad_suite.sh` *before* `flow/fabulous.sh` (FABulous shells
out to yosys -- the CI workflow's order, so a clean checkout with an empty
`flow/build/` works), the harness pad
overlay is applied, yosys + `nextpnr-generic --uarch fabulous` map the design
at a fixed recorded seed, `flow/fasm_to_bitstream.py` freezes the spec
snapshot (byte-checked against the committed `sim/bitstream/` copies) and
assembles the FASM into a frame stream (byte-compared with FABulous
`bit_gen genBitstream`), and `sim/tb_logic_tile_bitstream.v` runs
`+design=blinky` with `+mutate`. Exits 0 only on the bench's terminal PASS
line (`flow/gate_sim_verdict.sh` PASS/FUNC_FAIL/INFRA classifier under the
`SIM_TIMEOUT_SECONDS` budget) with the cfg cross-check (sim loader == python
decoder == recorded cfg) agreeing. EXPERIMENTAL single-LOGIC4 harness. Needs
the `flow/nextpnr.sh` prerequisites, `uv` and `timeout`. The pinned OSS CAD
Suite provides Icarus Verilog. The measured wall clock and tool versions are
in `README.md`'s quick start.

### `flow/synth.sh` — generic-cell netlist (T1 item 1 follow-up)

`flow/synth.sh` derives a **generic-cell** (technology-independent) netlist
from the committed tile RTL under `design/rtl/` via `yosys`
(`proc; opt; memory; opt; techmap; opt` — no sky130 standard-cell/liberty
mapping). This is the second half of the T1 "Design sources" pass condition
(per `docs/design-evidence-tiers.md` in `2AMLogic/klayout-tools`, quoted in
issue #5/#7): *"committed design sources plus the derived netlist,
regenerated on design change — presence AND reproducibility, not a one-off
drop."*

The derived netlist is checked in at `design/netlist/logic_tile_netlist.v`
(**presence**), and `flow/synth.sh` re-derives it from `design/rtl/` on every
invocation and diffs the result against that committed copy
(**reproducibility**) — mirroring `sim/run.sh`'s "recompile from source every
run" pattern rather than trusting a one-off hand-run artifact.

Running:

```
./flow/synth.sh            # regenerate the netlist, diff against the
                            # committed copy under design/netlist/.
                            # Exit 0 if identical (RTL and netlist are in
                            # sync); non-zero if they differ or synthesis
                            # fails.

./flow/synth.sh --update   # regenerate the netlist and overwrite the
                            # committed copy. Run this (and commit the
                            # result) after an intentional design/rtl/
                            # change.
```

Requires [yosys](https://github.com/YosysHQ/yosys) on `PATH`. Scratch output
(the yosys script, log, and raw netlist before the header-comment strip
described below) lands in `flow/build/` (gitignored) — same
non-committed-scratch shape as `sim/build/`.

The regenerated netlist's `/* Generated by Yosys <version> */` header comment
is stripped before comparing/writing, so upgrading the yosys version alone
does not produce a spurious diff — only an actual RTL/netlist-shape change
does.

Exit status is `0` iff synthesis succeeds and (in the default, non-`--update`
mode) the regenerated netlist matches the committed copy.

**Out of scope here**: sky130 standard-cell mapping / physical design (this
is a plain generic-cell netlist — `$_MUX_`/`$_SDFFE_PP0P_`-class primitives,
not liberty-mapped), and the FABulous-style tile/fabric description (switch
matrix, routing — unconfirmed pending `spec/framework-gaps.md` item G1).
sky130 mapping and place-and-route are `flow/layout.sh`'s job, below.

### `flow/layout.sh` — sky130 GDS layout (T1 item 2)

`flow/layout.sh` takes the same committed RTL under `design/rtl/` through
klayout-tools' (`klt`) digital flow — `klt synthesize` (Yosys, mapped
against `sky130_fd_sc_hd`) followed by `klt place-and-route` (OpenROAD:
floorplan through detailed route, plus the DEF->GDS merge) — producing a
placed-and-routed sky130 GDS. This is the T1 "Layout" pass condition (item 2
of `docs/design-evidence-tiers.md` in `2AMLogic/klayout-tools`, per issue
#9): *"committed layout, reproducible from sources — presence AND
reproducibility, not a one-off drop."*

The liberty-mapped netlist `klt synthesize` produces here is **not** the
same artifact as `design/netlist/logic_tile_netlist.v` above (that one stays
generic-cell only, per its own scope) — it is regenerated fresh into
`flow/build/` (gitignored scratch) on every `flow/layout.sh` run, never
committed on its own. The committed deliverables are the GDS, the routed
DEF and the place-and-route report, all three under `layout/` and all three
from the same run — see `layout/README.md` for what they contain and what
they deliberately do not claim (no DRC/LVS signoff, no timing/Fmax claim,
no power delivery network — all separate follow-on work; the DEF exists so
`flow/sta-sweep.sh` below can characterize that exact geometry).

The `klt.place_and_route.request/1` document submitted to `klt
place-and-route` is generated by `flow/par_request.py`, shared with
`flow/sdf-resim.sh` below — both scripts describe the *same* run (issue
#44), so the request body is single-sourced there rather than duplicated as
a second hand-written heredoc; see that script's own header comment. The
`klt.synthesize.request/1` document feeding it is single-sourced the same
way, in `flow/synth_request.py` (issue #261, shared also with
`flow/layout_routed.sh`), and the `.klt/<stage>/` artifact path resolver
all four layout-family scripts share is the sourced helper
`flow/klt_artifact.sh` — same rationale, one divergence path fewer.

Running:

```
./flow/layout.sh            # regenerate the GDS + DEF + report, diff
                            # against the committed copies under layout/.
                            # Exit 0 if identical; non-zero if they differ
                            # or the flow fails.

./flow/layout.sh --update  # regenerate and overwrite the committed copies
                            # under layout/. Run this (and commit the
                            # result) after an intentional design/rtl/
                            # change.
```

Requires `klt` (klayout-tools), a native `yosys` build, and `openroad` on
`PATH`, plus a resolvable sky130A PDK install (`klt pdk find --pdk
sky130A`). Scratch output (generated request JSON, raw `klt` responses, the
synthesized netlist, and every P&R stage artifact) lands in `flow/build/`
(gitignored), same non-committed-scratch shape as `flow/synth.sh`'s own.

Two post-processing steps happen before comparing/committing, mirroring
`flow/synth.sh`'s own version-header strip:

- `flow/gds_canonicalize.py` zeroes the wall-clock timestamps `klt`'s
  DEF->GDS merge embeds in every GDSII structure, so two runs of the
  identical seeded request compare as byte-identical (verified: the
  underlying DEF is already byte-identical across runs — this is purely a
  GDS-container-format artifact). See `layout/README.md`'s "Reproducibility
  note" and the filed tool gap,
  [`2AMLogic/klayout-tools#1367`](https://github.com/2AMLogic/klayout-tools/issues/1367).
- `flow/par_report_trim.py` strips local-absolute-path and bare
  tool-version fields out of `klt place-and-route`'s JSON response before it
  is committed as `layout/logic_tile.par.json`, so a toolchain upgrade alone
  does not produce a spurious diff (same rationale as the Yosys-version
  header strip above).

**Friction encountered**: the default `yosys` this environment resolved on
`PATH` was a WASI-sandboxed (YoWASP) build, which cannot open a `klt
synthesize`-generated `.ys` script living outside its sandbox — `klt
synthesize` fails with a confusing "No such file or directory" for a file
that plainly exists. `flow/layout.sh` works around this by preferring a
native `/usr/bin/yosys` when present (mirroring the same workaround already
used internally by klayout-tools' own `tests/corpus/*/regenerate.sh`
scripts). Filed generically as
[`2AMLogic/klayout-tools#1368`](https://github.com/2AMLogic/klayout-tools/issues/1368),
since neither the CLI nor `docs/cli/synthesize.md` warn about it.

**Out of scope here**: DRC/LVS signoff (`flow/drc.sh` / `flow/lvs.sh`
below), extracted-parasitics timing characterization (`flow/sta-sweep.sh`
below — `klt place-and-route`'s own built-in multi-corner sweep is a
pre-signoff *estimate*, not a characterization), and Monte Carlo. See
`layout/README.md` for the full list of what the committed artifacts do and
do not claim.

### `flow/layout_routed.sh` — EXPERIMENTAL composed-tile physical canary (G2, issue #102)

Additive sibling of `flow/layout.sh` for the composed tile
`design/rtl/logic_tile_routed.v` (4x `lut4_slice` + generated
`logic_tile_switch_matrix`, flat 158-bit `cfg`). It reuses
`flow/synth_request.py`, `flow/par_request.py`, `flow/klt_artifact.sh`,
`flow/par_report_trim.py` and `flow/gds_canonicalize.py`, but has its own
build directory
(`flow/build/routed/`) and artifact namespace (`layout/experimental/`); the
BEL-only `flow/layout.sh`, `layout/logic_tile.*` and the signoff pins are
untouched.

```
./flow/layout_routed.sh            # regenerate, compare every artifact, and
                                   # verify the latest run record pins them
./flow/layout_routed.sh --update   # overwrite artifacts, append a run record
```

Artifacts under `layout/experimental/`, all from one run:
`logic_tile_routed.gds` (canonicalized), `.def`, `.v` (klt's as-built
netlist), `.synth.v` (yosys netlist fed to place-and-route), `.par.json`
(trimmed report; `flow/layout_routed.sh` additionally drops the nested
`power.placed.def_path` local path) and `run-records/*.json` (append-only:
source and artifact sha256, tool versions, synthesis/P&R metrics, and a
structural analysis of the as-built netlist computed by
`flow/layout_routed_record.py` -- port widths, matrix/BEL hierarchy
prefixes, and a cell-level combinational-cycle SCC check).

What it establishes: the composed RTL (same-index stand-in matrix, ADR-0004
still Proposed) synthesizes against `sky130_fd_sc_hd`, places and routes
through OpenROAD to the `route` stage, with the matrix (`u_sm/`) and four
BELs (`g_slice[i].u_slice/`) present in the as-built netlist and the `cfg`
(158) and 4x4 edge ports intact. What it does NOT establish: DRC/LVS/ERC
(see `flow/routed_checks.sh` below for the experimental observations), characterized or extracted timing (the klt slack
numbers are OpenROAD estimates against a placeholder 20 ns clock with no
I/O delays), nextpnr routability, or shared-reset compliance (the four BEL
reset pins are independently routed through the matrix). No programmable path
was pruned; the cycle check found no intra-tile cycle because matrix BEL
inputs select only from tile inputs and BEL outputs only reach tile outputs,
but inter-tile abutment loops are invisible to a single-tile run.

### `flow/drc.sh` — DRC clean report (T1 item 3)

`flow/drc.sh` runs a full sky130 foundry-rule-deck DRC check (`klt drc`,
klayout-tools' headless curated engine) against the committed tile GDS
(`layout/logic_tile.gds`, from `flow/layout.sh` above) and checks the
result against the committed report at `layout/logic_tile.drc.json`. This
is the T1 "DRC clean" pass condition (item 3 of
`docs/design-evidence-tiers.md` in `2AMLogic/klayout-tools`, per issue
#11): *"latest `klt drc` JSON report with `status: clean`, fresh
(provenance matching current sources)."*

Running:

```
./flow/drc.sh            # rerun DRC against the committed GDS, diff the
                          # (trimmed) report against the committed copy
                          # under layout/, and verify provenance freshness
                          # via `klt drc --check`. Exit 0 iff clean,
                          # reproducible, and fresh.
./flow/drc.sh --update   # rerun DRC and overwrite the committed report.
                          # Run this (and commit the result) after an
                          # intentional layout change (i.e. after
                          # `flow/layout.sh --update`).
./flow/drc.sh --target <dir>
                          # rerun DRC against <dir>/logic_tile.gds -- a
                          # layout outside layout/ (a regenerated one under
                          # flow/build/, say), issue #259. Strictly
                          # read-only: it never writes committed evidence
                          # (refuses --update, skips the committed-report
                          # diff and the `klt drc --check` cross-check --
                          # they have no committed counterpart), writes the
                          # trimmed report into flow/build/ only, prints
                          # where it landed, and exits 0 on a clean result.
                          # `--target <repo>/layout` is the default spelled
                          # explicitly. Regression: flow/test_signoff_target.sh.
```

Requires `klt` (klayout-tools) on `PATH`, plus a resolvable sky130A PDK
install (`klt pdk find --pdk sky130A`). Scratch output (the raw `klt drc`
response before trimming) lands in `flow/build/` (gitignored), same
non-committed-scratch shape as the other flow scripts.

`flow/drc_report_trim.py` strips bare tool-version fields
(`provenance.klt_version`/`klayout_version`) out of the response before
committing, mirroring `flow/par_report_trim.py`'s identical rationale — a
`klt`/KLayout upgrade alone should not produce a spurious diff. The
content-addressed provenance this issue's "freshness ... verifiable later"
acceptance criterion relies on (`provenance.input.content_hash`,
`provenance.deck.content_hash`) is left untouched, and `flow/drc.sh`'s last
step (`klt drc --check`) re-hashes the committed GDS and deck and confirms
they still match what the committed report recorded.

**No friction filed**: `klt drc` (curated engine, default) ran cleanly
end to end against this layout on the first attempt — no missing
capability, awkward interface, or incorrect result encountered. The one
alternate path tried, `--engine klayout` (a PDK-native DRC-DSL deck via a
standalone `klayout` binary), fails with a clear, documented error in this
environment (no standalone `klayout` binary on `PATH`) rather than a
confusing one — expected behavior per `klt drc --help`, not a tool gap. See
`layout/README.md`'s "DRC scope, concretely" section for exactly what the
curated-engine "clean" verdict does and does not cover.

**Out of scope here**: LVS (`klt lvs`, `spec/framework-gaps.md` item G3's
other half — see `flow/lvs.sh` below, issue #12) and the PDK-native
`--engine klayout` DRC-DSL signoff path (not exercised — see above).

### `flow/lvs.sh` — LVS clean report (T1 item 4)

`flow/lvs.sh` runs `klt lvs` comparing `layout/logic_tile.gds` against its
own as-built gate-level reference netlist and checks the result against the
committed report at `layout/logic_tile.lvs.json`. This is the T1 "LVS
clean" pass condition (item 4 of `docs/design-evidence-tiers.md` in
`2AMLogic/klayout-tools`, per issue #12): *"latest LVS report with `status:
match`, fresh, engine named."*

**Reference-netlist form**: `design/netlist/logic_tile_netlist.v`
(`flow/synth.sh`'s generic-cell netlist) cannot topologically match a
`sky130_fd_sc_hd`-built layout, so this uses `klt lvs`'s documented
"Digital gate-level LVS" path instead (`reference.form =
"gate-level-verilog"`, `docs/cli/lvs.md`): the layout side is `klt extract
--abstract-cells 'sky130_fd_sc_hd__[!f]*' --def-net-names` against
`layout/logic_tile.gds`, and the reference side is `klt place-and-route`'s
own as-built `verilog_path` netlist from the *same* synthesize +
place-and-route run (`flow/layout.sh`). That extraction pattern is the
literal argument `flow/lvs.sh` passes (`flow/test_signoff_target.sh`'s
default and target cases assert it, so copy it verbatim): `[!f]*` rather
than `*` keeps the physical-only `sky130_fd_sc_hd__fill_*` filler cells out
of the abstraction, because `klt place-and-route`'s as-built netlist never
emits them and a layout-side cell with no reference-side counterpart is a
`topology` mismatch, not a connectivity defect. The full rationale sits
beside the `klt extract` invocation in `flow/lvs.sh`.

**Why the same run, not the committed GDS as some independent artifact** (a
real, live finding from building this evidence): re-running
`flow/layout.sh`'s synth + place-and-route sequence in an environment whose
`yosys`/OpenROAD build differs from whatever produced the
currently-committed layout is not just *physically* non-reproducible
(differing wirelength/timing numbers) but can be *logically*
non-reproducible too — verified live: two independent place-and-route runs
in the *same* environment (same seed, same synthesized netlist) produce a
byte-identical as-built netlist, but comparing a netlist regenerated in a
*different* environment against a layout built by yet another environment
found 8 `sky130_fd_sc_hd__mux4_2` instances that could not be
topologically matched — two environments' synthesis genuinely picked a
different (if functionally equivalent) gate-level structure for those
instances. An LVS "match" is therefore only honest when the layout and its
reference netlist come from the identical run — `./flow/lvs.sh --update`
regenerates and commits `layout/logic_tile.gds` and
`layout/logic_tile.par.json` (via `flow/layout.sh --update`) together with
`layout/logic_tile.lvs.json`, so all three describe the same, LVS-proven
circuit. Since the GDS content changes, `layout/logic_tile.drc.json`'s own
provenance is re-derived (`flow/drc.sh --update`) in the same pass whenever
this happens, so all four committed layout artifacts stay mutually
consistent. **Exception (issue #69):** the committed LVS report came from
`./flow/lvs.sh --update-report`, a cross-run compare of the unchanged GDS
against a reference regenerated under the LVS klt pin. A restructuring
between runs would fail it as a topology mismatch, so its `match` stays
honest. See `layout/README.md`'s "LVS scope, concretely".

Running:

```
./flow/lvs.sh            # regenerate the as-built reference netlist, run
                          # LVS against the already-committed GDS, and diff
                          # the (trimmed) report against the committed copy
                          # under layout/. Does NOT touch layout/'s
                          # committed GDS/report.
./flow/lvs.sh --update   # regenerate AND commit a fresh, mutually
                          # consistent layout/logic_tile.gds,
                          # logic_tile.par.json, and logic_tile.lvs.json.
                          # Refuses to write a non-"match" report. Run
                          # ./flow/drc.sh --update afterward to keep the
                          # DRC report's provenance in sync with the new
                          # GDS.
./flow/lvs.sh --update-report
                          # as check mode, but overwrite only
                          # layout/logic_tile.lvs.json; GDS/DEF/par report
                          # untouched. For a klt change to the compare
                          # itself (issue #69).
./flow/lvs.sh --target <dir>
                          # run the same LVS against <dir>/logic_tile.gds
                          # instead of the committed GDS (issue #259). The
                          # reference netlist is still regenerated from this
                          # checkout's RTL exactly as in check mode. Strictly
                          # read-only: it never writes committed evidence
                          # (refuses --update and --update-report, skips the
                          # committed-report diff), writes the trimmed report
                          # into flow/build/lvs/ only, prints where it
                          # landed, and exits 0 on a "match".
                          # `--target <repo>/layout` is the default spelled
                          # explicitly. Regression: flow/test_signoff_target.sh.
```

Every mode refuses a report whose `power_connectivity.status` is not
`"match"` (issue #69). Under klt `>= 0.6.0`, stage artifacts land in
`.klt/<stage>/run-<id>/`; `flow/lvs.sh`, `flow/layout.sh`,
`flow/sdf-resim.sh` and `flow/layout_routed.sh` all resolve that through
the one shared `flow/klt_artifact.sh` helper (issue #261), so the reference
and regenerated sides of a compare can never select different runs'
artifacts.

Requires everything `flow/layout.sh` requires (`klt`, a native `yosys`
build, `openroad`, a resolvable sky130A PDK); LVS itself runs fully
headless via `klt`'s own bundled `klayout` Python package. `flow/lvs.sh`
also auto-exports `$PDK_ROOT`/`$PDK` (only when unset) from `klt pdk
find`'s own resolved root before delegating to `flow/layout.sh` — some
local `openroad` installs are thin Docker wrappers that only mount
`$PDK_ROOT` into the container when that variable is set in the invoking
shell, even when `klt pdk find` itself resolves the PDK fine via a
different search path.

**Escaped identifiers.** This design's `generate`-block RTL
(`design/rtl/logic_tile.v`'s `g_slice[N].u_slice`) produces an as-built
netlist whose internal net/instance names are Verilog *escaped* identifiers
containing `[`, `]`, `.`, `/`. Both LVS flows hand that netlist to `klt lvs`
unmodified. The rename pass that used to work around
[`2AMLogic/klayout-tools#1371`](https://github.com/2AMLogic/klayout-tools/issues/1371)
was removed once the gap was fixed upstream (issue #216).
`flow/lvs_declared_pins.py` derives the layout side's `--pins`
allow-list from the same as-built netlist's own port declarations, since a
flat `klt extract` promotes every DEF-recovered internal net name to a
top-level pin by default. `flow/lvs_report_trim.py` strips local-path and
tool-version fields out of the response before committing, and injects
`layout_gds_sha256`/`rtl_input_sha256` (content-addressed provenance tied
to the persistent, git-tracked GDS and RTL sources — not the ephemeral
scratch netlists `klt lvs`'s own `environment.*_sha256` hash) so freshness
is verifiable later without re-running the flow.

**Power connectivity (issue #69).** `klt lvs`'s inline
power-connectivity check is on, and the committed report says `match`:
power pins `VGND`/`VPB`/`VPWR`, 63 instances, 0 findings. It was disabled
by issue #49 because under `--abstract-cells` the pre-#2121 extraction
split each row's n-well into a row-local `VPB` net. klayout-tools#2082
showed that was an artifact; #2121 fixed it. This is layout-side pin
consistency, not a supply-integrity check: it does not count islands or
check well taps. That remains `flow/erc.sh`'s job.

**Out of scope here**: the `netgen` LVS engine (not exercised — this uses
`klt lvs`'s default `"klayout"` engine). The netlist compare itself is
**signal-connectivity only**, per `docs/cli/lvs.md`: the
`gate-level-verilog` reference is written without `-include_pwr_gnd`, so it
carries no supply pins and the comparer *drops* the layout's `VPWR`/`VGND`/
`VPB` nets rather than failing on them — 21 of the committed report's
`net_correspondence` entries have `reference: null` for exactly that
reason. This README previously called that "not a gap here, since there is
no power connectivity for this mode to miss", which stopped being true the
moment a PDN existed and was never a safe thing to assert anyway: a
signal-only `match` reads identically whether the layout is fully strapped
or has fifteen mutually isolated rails (issue #41). The supply-island and
well-tie half of the claim is `flow/erc.sh`, below.

### `flow/erc.sh` — supply connectivity + antenna (T1 items 11 and the power half of 4)

`flow/erc.sh` runs `klt erc` over the committed `layout/logic_tile.gds`
with `flow/erc_supply_spec.json` and commits the verdict as
`layout/logic_tile.erc.json`. It rebuilds the layer-by-layer connectivity
model from the GDS geometry alone — no reference netlist — so a supply net
that is drawn but not joined surfaces as `erc.unconnected_net` and a well
with no tap contact inside it surfaces as `erc.missing_tie`. This is the
T1 checklist **item 11 (power delivery, structural)** evidence — approved
as klt#2025 on 2026-09-17, tracked by issues #51 and #4, first committed
honestly unmet in PR #54 and met here — and the **power-connectivity half
of T1 item 4** (issue #41). Against the committed layout it reports **0
findings** and 0 antenna `violate` verdicts across 232 gates; against the
pre-PDN layout (GDS `sha256:a6dc076c…`) the same invocation reported **9
findings** — 7 `erc.missing_tie` plus 2 `erc.unconnected_net` — and PR
#54's tie-less spec measured that same layout at VPWR 7 / VGND 8 islands.
That gap is the whole reason this script exists.

Two things about the spec are load-bearing:

- **It must cover li1 through met5.** A spec that stops at met3 reports
  false islands on a correctly strapped layout, because the straps joining
  the met1 followpin rails live on met4/met5.
- **`VPB` is checked as a tie rule, not as a net.** The n-well body is not
  a drawn conductor on any routing layer, so it is covered by the
  `nwell_tap` entry (every `nwell` region must contain a `tap` contact
  reaching `li1` on `VPWR`) rather than by island analysis. `klt#2169`
  (well+tie collapse, filed from gf180-drone-fc F-034) prescribed
  tie-less specs as the interim and was fixed and closed upstream on
  2026-09-20; the committed report's gates stay intact (232/no false
  short/honest `missing_tie: 0`) precisely because the producing klt
  build carries that fix — the report pins the build in
  `provenance.klt_version`.

Running:

```
./flow/erc.sh            # rerun klt erc against the committed GDS +
                          # supply spec, gate on a clean verdict, diff the
                          # (trimmed) report against the committed copy
                          # under layout/, and verify the report still
                          # content-hash-pins both inputs
                          # (provenance.input ↔ GDS,
                          # provenance.spec ↔ supply spec).
./flow/erc.sh --update   # rerun and overwrite the committed report (run
                          # after ./flow/layout.sh --update, or after any
                          # supply-spec edit).
./flow/erc.sh --target <dir>
                          # rerun ERC against <dir>/logic_tile.gds instead
                          # of the committed GDS (issue #259). Strictly
                          # read-only: it never writes committed evidence
                          # (refuses --update, skips the committed-report
                          # diff -- no committed counterpart), writes the
                          # trimmed report into flow/build/ only, prints
                          # where it landed, and exits 0 on a 0-findings
                          # result. `--target <repo>/layout` is the default
                          # spelled explicitly. Regression:
                          # flow/test_signoff_target.sh.
```

Requires only `klt`, `python3` and a resolvable sky130A PDK rev on `$PATH`
(the `--pdk sky130` switch selects klt's *built-in antenna-ratio table*
only — the connectivity model itself is a pure geometry pass over the
committed GDS and spec JSON and opens no PDK install).

**Toolchain note**: `klt erc` postdates `RECORDED_KLT_VERSION`, so this
report cannot have been produced by the same klt as the committed GDS. The
script prints a klt-version banner and records the producing build in the
report's own `provenance.klt_version` rather than leaving the discrepancy
implicit. The verdict is a pure-geometry statement about the GDS whose hash
the same block pins, so it stays checkable independently of that.

**Out of scope here**: IR drop, electromigration and current density —
nothing in this repo computes them. `klt erc` answers "is every supply
shape actually joined, and is every well tapped", a topology question, not
"is the grid wide enough"; the LVS `power_connectivity` verdict is
`flow/lvs.sh`'s (re-enabled by issue #69 once klayout-tools#2121 fixed the
greybox well artifact), and the `klt signoff --manifest` grading pass is
issue #52's.

### `flow/sta-sweep.sh` — multi-corner timing characterization (G4)

`flow/sta-sweep.sh` extracts parasitics once from the committed
`layout/logic_tile.gds` and then re-times the committed
`layout/logic_tile.def` with `klt sta` (standalone OpenSTA) at **every**
`sky130_fd_sc_hd` liberty corner the installed sky130A PDK ships — 18 of
them — twice per corner: once with LEF-only (unannotated) parasitics and
once with the extracted SPEF annotated in. The trimmed per-corner reports
are committed under
`measurements/timing-characterization/corners/<corner>/{lef-only,spef}.sta.json`
and diff-checked on every run, with the human-readable account under
`measurements/timing-characterization/records/` (append-only).

This is `spec/framework-gaps.md` item **G4 — Timing characterization (no
inherited numbers)**, per issue #20. FABulous marks BEL timing as
placeholder-constant, so no delay, setup/hold or Fmax number can be
inherited; G4's verification bar is "a timing report under `measurements/`
... tracing each published number back to its extraction run".

Running:

```
./flow/sta-sweep.sh            # re-extract, re-sweep every corner, and
                                # diff every per-corner report against the
                                # committed copy. Exit 0 iff every corner
                                # ran, every SPEF run annotated completely,
                                # and nothing drifted.
./flow/sta-sweep.sh --update   # same, but overwrite the committed
                                # per-corner reports (then add a new record
                                # under
                                # measurements/timing-characterization/records/)
./flow/sta-sweep.sh --target <dir>
                                # same sweep against <dir>/logic_tile.{gds,def}
                                # -- a layout outside layout/ (a regenerated
                                # one, issue #259). Strictly read-only: it
                                # never writes committed evidence (refuses
                                # --update, skips every committed-copy diff),
                                # writes the trimmed reports into
                                # flow/build/sta_target/ only, prints where
                                # they landed, and exits 0 when the
                                # measurement passed its gates (the envelope
                                # gate runs with --observation, like
                                # --routed's). `--target <repo>/layout/
                                # experimental` is the exact alias of
                                # `--routed`; `--target <repo>/layout` is the
                                # default spelled explicitly. Regression:
                                # flow/test_signoff_target.sh.
```

Requires `klt` and `openroad` on `PATH` plus a resolvable sky130A PDK.
Notably it does **not** require `yosys`: unlike `flow/lvs.sh` this script
never re-runs synthesis or place-and-route. That is the point — `klt sta`
analyses *one fixed piece of geometry* at N corners, whereas re-running
`klt place-and-route` per corner would produce N different placements and
routings (global placement and detailed routing are seeded but not
corner-invariant), i.e. a sweep of N designs rather than a characterization
of one. Scratch output lands in `flow/build/sta/` (gitignored).

Why the routed DEF had to be committed for this: a GDS carries geometry but
no instance/net connectivity for OpenSTA to link against, so `klt sta`
needs the DEF. `flow/layout.sh` now writes and diff-checks
`layout/logic_tile.def` alongside the GDS and the P&R report, from the same
run — no canonicalization needed, since the DEF is already byte-reproducible
across runs of the identical seeded request (`layout/README.md`'s
"Reproducibility note").

`flow/sta_report_trim.py` strips local-path, tool-version and per-run
`engine_log` fields out of each `klt sta` response before committing (same
rationale as `flow/par_report_trim.py`). It also injects
`layout_def_sha256`, `layout_gds_sha256` and `spef_sha256`:
content-addressed provenance tying every published number back to the
git-tracked DEF, the GDS the SPEF was extracted from, and the SPEF it was
annotated with (mirroring what `flow/lvs_report_trim.py` does for LVS).

**The T1 item-5 envelope (issue #68).** After the per-corner loop the
sweep makes **one** multi-corner `klt sta` request. It uses `pdk.corners`
with all 18 corners, the same sanitized DEF and SPEF, and the same 20 ns
`clk` constraint. The trimmed response is committed as
`measurements/timing-characterization/logic_tile.sta.json`, the envelope
`signoff/block-manifest.json` cites for item 5. It is recorded only if
`flow/sta_envelope_check.py` passes, which requires:
- exactly the 18 ratified corners, with none missing, duplicated or extra;
- every corner `timing_status: "constrained"` with non-negative setup and
  hold slack, zero violations and zero TNS;
- complete SPEF annotation;
- `fmax_mhz` consistent with the 20 ns period;
- field-for-field agreement with that corner's single-corner SPEF report.

The sanitized SPEF is committed beside it (`logic_tile.spef`). Check mode
diffs both, and `signoff/verify-pins.sh` re-runs the gate and re-derives
the analysed DEF without klt.

**Friction encountered — escaped identifiers, again.** This design's
`generate`-block RTL (`design/rtl/logic_tile.v`'s `g_slice[N].u_slice`)
makes the flattened design carry net/instance names that are Verilog
*escaped* identifiers containing `[`, `]`, `.` and `/`. Five real
klayout-tools gaps fell out of building this harness, all filed
generically:

- [`klayout-tools#1623`](https://github.com/2AMLogic/klayout-tools/issues/1623)
  — `klt extract --def-net-connections` matches the DEF's net names
  literally, without removing the DEF's own backslash escapes, so every
  hierarchical net silently gets **no `*CONN` block**: a `*D_NET` whose RC
  network has no pin node and therefore contributes nothing to any delay.
  Measured here: 40 of 152 `*D_NET` blocks, including every net on the
  critical path. Same family as
  [`#1371`](https://github.com/2AMLogic/klayout-tools/issues/1371), the
  LVS-side gap klayout-tools#1371 covered, since fixed upstream.
- [`klayout-tools#1624`](https://github.com/2AMLogic/klayout-tools/issues/1624)
  — `klt sta` reported `spef_annotation.annotation_complete: true` for a
  SPEF whose annotation OpenSTA's `read_spef` then discarded entirely,
  leaving every setup/hold number bit-identical to the unannotated run (and
  `estimated_power_mw` moving, which makes it look even more like a real
  annotation). The correlation probe uses `get_nets`, which resolves these
  names; `read_spef` uses a different resolver, which does not.
- [`klayout-tools#1625`](https://github.com/2AMLogic/klayout-tools/issues/1625)
  — `klt sta` reports `hold_violation_count` but no hold-side WNS/TNS, so
  corners cannot be ranked by hold margin in a characterization sweep.
- [`klayout-tools#2903`](https://github.com/2AMLogic/klayout-tools/issues/2903)
  (issue #68): since the dotted-net-name rewrite of
  [`#2145`](https://github.com/2AMLogic/klayout-tools/issues/2145),
  `klt extract` writes `a.b/_n_` as `*D_NET a_b/_n_`. `--def-net-connections`
  still keys its pin table by the DEF's dotted name, so #1623's failure
  mode came back: the 40 hierarchical nets got no `*CONN` block, and every
  SPEF run failed the annotation guard (`partially_unannotated_driver_count:
  40`, `delay_changed: false`). `flow/sta_sanitize_names.py def-connections`
  hands the extractor a DEF whose NETS record names are spelled the way it
  now spells them.
- [`klayout-tools#1627`](https://github.com/2AMLogic/klayout-tools/issues/1627)
  — `klt extract --spef` stamps a wall-clock `*DATE` into the SPEF header,
  so two runs of the identical extraction against the identical GDS produce
  SPEFs that differ in exactly that one line. Same class of gap as
  [`#1367`](https://github.com/2AMLogic/klayout-tools/issues/1367) (the
  DEF->GDS merge timestamps `flow/gds_canonicalize.py` already zeroes).

`flow/sta_sanitize_names.py` works around #1623 and #1624 with
connectivity-preserving, name-only rewrites of the DEF and the SPEF (see
that script's header for the exact mapping and why it cannot change a
timing verdict), and works around #1627 by rewriting the SPEF's `*DATE`
line to a constant in the same pass. #1625 is not worked around — the
record simply states what it can and cannot say about hold.

**The workaround is not taken on trust.** `flow/sta-sweep.sh` runs the
unannotated analysis on the committed DEF *and* on the name-rewritten DEF
at every corner and refuses to record that corner's SPEF run unless every
timing and power metric is identical between them. So the rewrite is proven
timing-neutral in the same run that relies on it, at every corner, rather
than argued for in a comment.

**Out of scope here**: propagated-clock STA and a bisected (rather than
`1/(T−WNS)`-extrapolated) Fmax — both listed as tool follow-ups in
`docs/cli/sta.md`, and deliberately not hand-rolled as local OpenSTA
scripts; SDF-back-annotated gate-level re-simulation (a separate follow-on
that can cite this sweep's DEF/SPEF); and the switch matrix / inter-tile
routing, which has no implementation to characterize yet
(`spec/framework-gaps.md` G1/G2). See `measurements/README.md` for the full
list of what the committed numbers do and do not claim.

### `flow/sdf-resim.sh` — SDF-annotated gate-level re-simulation (T1 item 7, issue #29)

The follow-on named above. `flow/sdf-resim.sh` re-runs the same synthesize +
place-and-route request `flow/layout.sh` uses — both build their
`klt.place_and_route.request/1` document from the single shared
`flow/par_request.py` (issue #44), so this and `flow/layout.sh` cannot
silently diverge on the request they submit — and their
`klt.synthesize.request/1` document from the shared `flow/synth_request.py`
(issue #261), so the synthesis netlists cannot diverge either — adding
`post_route_spef` +
`post_route_sdf` (klayout-tools issue #1002) so that run's own post-route
`read_spef` OpenSTA session also writes a real IEEE-1497 SDF —
`measurements/timing-characterization/logic_tile_route.sdf` (canonicalized:
`flow/sdf_canonicalize.py` strips the volatile `(DATE ...)` header line, the
SDF sibling of `flow/sta_sanitize_names.py`'s SPEF `*DATE` rewrite). The
regenerated DEF is diffed **byte-identical** against the committed
`layout/logic_tile.def` before the SDF is trusted — same geometry
`flow/sta-sweep.sh` already characterized, not a different run.

`sim/tb_logic_tile.v` then runs gate-level, unmodified, against the as-built
netlist from that same run: zero delay (**passes**), and SDF-annotated via a
generated `$sdf_annotate`-carrying elaboration root
(`flow/sdf_annotate_shim.py`, mirroring `klt functional-verification`'s own
`_write_sdf_annotate_shim` idiom — used directly rather than through that
verb's CLI because `sim/tb_logic_tile.v` is a plain Verilog testbench, not
cocotb, and converting it is out of this issue's scope).

**Friction encountered — a crash, not a silent gap.** The SDF-annotated leg
deterministically crashes `vvp` (`ERROR: NULL handle passed to vpi_scan.` /
an assertion failure, SIGABRT) on this design's `generate`-block-flattened
escaped identifiers — the same `[`, `]`, `.`, `/` family as the
`flow/sta_sanitize_names.py` friction above, but hitting Icarus's
`$sdf_annotate`/`vvp` this time rather than OpenSTA's SPEF reader. Bisected
to a minimal, from-scratch, non-sky130 15-line reproduction (any
`INTERCONNECT` entry whose escaped identifier contains a literal `.` or
`[`/`]`, independent of file size) and confirmed reproducing identically
through `klt functional-verification`'s own `options.sdf` path, not just
this repo's hand-wired mechanism — filed generically as
[klayout-tools#1890](https://github.com/2AMLogic/klayout-tools/issues/1890) (closed 2026-09-16, but only as a fail-loud guard in klt v0.6.0 -- re-tried 2026-10-08 under #72, still blocked) and its successor gap [klayout-tools#2897](https://github.com/2AMLogic/klayout-tools/issues/2897) (**closed upstream on 2026-10-18** via [klayout-tools#3293](https://github.com/2AMLogic/klayout-tools/pull/3293), which has `klt` rewrite escaped-divider instance names to plain identifiers in build-directory copies of the SDF and of each source that declares them, reported in a new `environment.sdf.renamed` field; first contained in tag `v0.8.0`, which the pinned grader `0.9.1` postdates; the `v0.8.0` GitHub Release, published 2026-11-15, carries the note). Note: klt >= 0.6.0 also moved stage artifacts under `.klt/<stage>/run-<id>/`; `flow/sdf-resim.sh` resolves both layouts, but under klt 0.6.0 / OpenROAD 26Q3-1510 its DEF-reproducibility gate fails (toolchain drift, see record `20261008-233733-23e6b5e`).
Issue [#213](https://github.com/2AMLogic/sky130-fpga/issues/213) tried the
rename workaround: `flow/sdf_sanitize_names.py` rewrites the routed netlist and
the SDF with one injective name map (checked by inverse round-trip). That
workaround is now superseded and the script is retired: it was never wired
into `sdf-resim.sh`, and the escaped-divider rename shipped in `klt` v0.8.0
([klayout-tools#3293](https://github.com/2AMLogic/klayout-tools/pull/3293))
performs the rename today. It stays checked in only as the harness of the
append-only record
[`20261017-sdf-sanitize-d811bcd`](../measurements/timing-characterization/records/20261017-sdf-sanitize-d811bcd.md),
which pins its SHA-256; its unit test still runs in `flow-evidence.yml`.
**Item 7 is `met` since #360, but not through this script.** It is cited on
the paired BEL-level `logic_tile` cocotb suite of #359
(`./flow/tile-functional-verification.sh`, record
[`20261121-183351-787c7ca`](../measurements/timing-characterization/records/20261121-183351-787c7ca.md)),
which runs the four `tb_logic_tile.v` checks on the as-built netlist of the
committed geometry (`layout/logic_tile.asbuilt.v`, #358) at zero delay and
with the committed SDF back-annotated through `klt functional-verification`'s
`options.sdf` (`environment.sdf.annotated: true`; partial annotation,
BEL-level coverage -- `signoff/README.md`, item 7). Two blockers still hold
this script's own annotated leg, not re-recorded since. **(a) The
annotation is only partial.** With the rename workaround applied `vvp` no
longer aborts, but 28 of 179 `INTERCONNECT` entries -- every one sourced at a
top-level input port (`in[N]`, `ce[N]`) -- are rejected (record
[`20261017-sdf-sanitize-d811bcd`](../measurements/timing-characterization/records/20261017-sdf-sanitize-d811bcd.md);
the cause was isolated afterwards by
[#250](https://github.com/2AMLogic/sky130-fpga/issues/250), record
[`20261114-sdf-port-interconnect-564db73`](../measurements/timing-characterization/records/20261114-sdf-port-interconnect-564db73.md)),
and the matching upstream defect is still **open** as
[klayout-tools#5002](https://github.com/2AMLogic/klayout-tools/issues/5002)
(`vvp` aborts in `vpi_scan` on a flat post-route SDF, filed 2026-11-05,
successor to the `not_planned` klayout-tools#3740), whose own A/B isolates
top-level-port `INTERCONNECT` entries -- the same shape. **(b) The
characterized geometry no longer reproduces on the current toolchain**, so an
annotated run today would not be on the geometry that was characterized: record
[`20261107-213000-9e83907`](../measurements/layout-reproducibility/records/20261107-213000-9e83907.md)
measured that under the host's development build (klt
`0.9.2.dev246+g2faba5dec206`, **not** the pinned release), and record
[`20261114-043307-515714f`](../measurements/layout-reproducibility/records/20261114-043307-515714f.md)
confirmed it under the pinned `klayout-tools==0.8.0` -- that regenerated layout
is DRC-, LVS- and ERC-clean and setup/hold-clean at all 18 corners, but it
still does not reproduce the committed klt-0.5.0 GDS/DEF.
[#162](https://github.com/2AMLogic/sky130-fpga/issues/162) and
[#213](https://github.com/2AMLogic/sky130-fpga/issues/213) track this.
Not worked around with a fabricated SDF or a faked result:
`flow/sdf-resim.sh` re-attempts this leg every run and treats *reproducing
the cited crash* as the expected, checked-in outcome — a clean pass, a
different failure, or no crash at all is a script failure, since it would
mean the upstream issue's status changed and this evidence needs a fresh
look.

Running:

```
./flow/sdf-resim.sh            # regenerate, verify the DEF/SDF/record, and
                                # confirm both legs reproduce their recorded
                                # outcome. Exit 0 iff the zero-delay leg
                                # PASSes and the SDF-annotated leg reproduces
                                # the exact cited crash.
./flow/sdf-resim.sh --update   # same, but overwrite the committed SDF
                                # (then add a new record under
                                # measurements/timing-characterization/records/)
```

Requires `klt`, `openroad`, a native `yosys` build, a resolvable sky130A PDK,
**and Icarus Verilog 13.0+** for the gate-level legs (`options.sdf`'s own
documented minimum, for `-ginterconnect`) — a separate, newer requirement
than `sim/run.sh`'s plain RTL-level regression. See `resolve_icarus13()` in
`flow/tool_versions.sh` (the one resolver `sim/sdf_port_interconnect/run.sh`
shares, issue #443) for how a non-default install location
(`$ICARUS13_BIN_DIR`) is resolved. `sim/tb_lut4_slice.v` is not attempted:
`lut4_slice` has no independently placed-and-routed layout of its own (only
as a sub-instance flattened inside the routed `logic_tile`), so a literal
gate-level re-run of that testbench would need a new physical-design
artifact — out of scope here; see `spec/framework-gaps.md` G4 and
`sim/README.md`.

Full method, provenance and result:
`measurements/timing-characterization/records/20260915-133517-234b13b.md`.

### `flow/audit-evidence.sh` — claim → harness → pinned-PDK audit (T1 item 9, issue #34)

T1 checklist item 9 requires that **every claimed measurement** has a
committed testbench/harness and a pinned PDK version. The claim-by-claim
walk is published as `measurements/claim-traceability.md`; this script is
the part that does not go stale. It re-derives that audit from the committed
tree:

1. every record under `measurements/*/records/*.md` names a `harness` that
   exists, and pins `provenance.pdk.version` equal to
   `RECORDED_PDK_VERSION`;
2. every `content_hash` a record pins still describes the committed file
   (a mismatch fails unless it is an explicit, commit-cited entry in
   `flow/audit_evidence.py`'s `ALLOWED_INPUT_DRIFT`);
3. every committed report JSON under `layout/` (recursively, so the
   experimental composed tile's `layout/experimental/*.json` reports are
   covered, issue #149) and `measurements/` pins that
   same PDK revision — or is listed explicitly in
   `flow/audit_evidence.py`'s `PDK_NULL_UPSTREAM_GAP`. Only
   `layout/logic_tile.erc.json` is a live null gap there (`klt erc` writes
   no provenance block and reads no PDK install, klayout-tools#2036) plus
   the single scoped `layout/experimental/logic_tile_routed.erc.json`
   (same `klt erc` producer, spec and trimmer; it content-hash-pins its
   GDS; no other experimental report is exempt); the
   `klt drc`/`klt lvs` entries are retained as regression guards — those
   two reports have pinned the PDK in-artifact since the 2026-09-21
   re-stamp (klayout-tools#1901 was fixed upstream before klt 0.5.0) —
   and the explicit listing is what stops a *new* PDK-less report type
   from quietly joining them.

```
./flow/audit-evidence.sh   # exit 0 iff every claim is traceable and PDK-pinned
```

**Needs no toolchain at all** — no `klt`, no `openroad`, no `yosys`, no PDK
install, no network; it reads committed files plus
`flow/tool_versions.sh`'s `RECORDED_PDK_VERSION`. There is no `--update`
mode: `measurements/*/records/` is append-only, so a failure is fixed by
correcting the tree, by adding a new record, or — for a deliberate,
method-neutral change — by adding a cited allowance, never by rewriting a
published record.

### `flow/audit_sim_ledgers.py` — `sim/` ledgers are append-only (issue #183)

`sim/` results are append-only evidence (CLAUDE.md). This guard enforces it
at PR time for the ledger files under `sim/`: for every protected ledger, the
bytes at the PR's baseline must be a byte-for-byte **prefix** of the bytes at
the PR head. Appending passes; editing, reordering, truncating, deleting or
renaming away an existing ledger fails, naming the file and the first
differing line.

```
python3 -I flow/audit_sim_ledgers.py --base origin/main --head HEAD   # local
python3 -I flow/test_audit_sim_ledgers.py                             # unit tests
```

Exit 0 = clean, 1 = ledger violation, 2 = the check could not run (missing
ref, shallow or unrelated history, unreadable git object, unparseable table).
It reads git trees only, never the working tree, so commit before running it
locally.

**Baseline.** The baseline is `git merge-base <base> <head>`, compared with
`<head>` itself. In CI, `flow-evidence.yml` passes
`github.event.pull_request.base.sha` and `.head.sha` through environment
variables (quoted, never interpolated into the script), checks out with
`fetch-depth: 0`, and fetches either SHA if it is still missing. The actual PR
head is compared, not the synthetic merge commit `actions/checkout` leaves at
`HEAD`. There is no default `--head`. Missing history is an error (exit 2),
never an empty file and never a skip.

**Protection table.** `LEDGERS` in `flow/audit_sim_ledgers.py` is the single
list; today it holds the seven ledgers that declare the "Append-only evidence
record" header: `sim/configmem_fabulous_equiv.txt`,
`sim/generated_tile_replay.txt`, `sim/logic_tile_bitstream_gate_results.txt`,
`sim/logic_tile_bitstream_results.txt`,
`sim/logic_tile_routed_gate_results.txt`, `sim/rtl_mutation_results.txt`,
`sim/switch_matrix_fabulous_equiv.txt`. Candidates are discovered in both the
baseline and the head: every `sim/*results.txt`, plus every `sim/**/*.txt`
whose first 10 lines contain "append-only evidence record". Other `.txt`
assets (`sim/mutation_allowlist.txt`, `sim/bitstream/corpus/index.txt`) are
not ledgers. To maintain the table:

- a new ledger is added to `LEDGERS` in the PR that creates it. An unlisted
  candidate in the head fails with its path, and so does a listed path the
  head does not contain;
- entries are never removed. Protection is the union of the baseline's table,
  the head's table and the baseline's discovered candidates, so dropping an
  entry, stripping the header, or deleting the guard does not unprotect a
  ledger the baseline already had. A baseline that predates the guard (its
  first introduction) is detected as a proven absence of the file and is
  protected through discovery alone.

**Corrections (supersession).** A wrong entry is never edited. Append a new
dated entry that names the earlier one (its date and run line), says what
was wrong, and gives the corrected result, for example:

```
2026-10-12  SUPERSEDES 2026-10-09 "sim/tb_logic_tile_routed.v (gate-level, zero delay)":
  the check count quoted there was 40/41, not 41/41 (miscounted); corrected
  observation follows.
  PASS 40/41 ...
```

The original stays in place, byte for byte. A prefix edit fails even when a
supersession entry is appended in the same PR. Like `audit_evidence.py`'s
`supersedes` graph for `measurements/`, the earlier evidence is kept and a
newer entry is layered on top. That graph does not exempt anything from this
byte-prefix rule.

### `flow/routed_checks.sh` — EXPERIMENTAL DRC/LVS/ERC observations + routing-pitch measurement (G3, issue #108)

Runs the pinned `klt drc`, `klt extract` + `klt lvs`, and `klt erc` (existing
`flow/erc_supply_spec.json`, unchanged) against the **committed**
`layout/experimental/logic_tile_routed.gds` and its committed as-built
netlist, reusing `flow/drc_report_trim.py`, `lvs_report_trim.py`,
`erc_report_trim.py`, `lvs_declared_pins.py`,
`pdk_root.sh` and `tool_versions.sh` (no copies). It never regenerates the
layout. `flow/routed_pitch.py` additionally extracts the DEF track pitch,
routed segments/length per layer, via counts and utilization.

```
./flow/routed_checks.sh            # rerun; diff against committed reports and
                                   # verify the latest check-record pins them
./flow/routed_checks.sh --update   # overwrite reports, append a check-record
```

Outputs beside the GDS: `logic_tile_routed.{drc,lvs,erc,pitch}.json` and
append-only `check-records/*.json` (separate from `run-records/`). Verdicts
are recorded **as found** and do not affect the exit status: a dirty result
is a valid finding. Nothing is pruned or edited to get clean; this is an
observation of the ADR-0004-Proposed stand-in matrix, not signoff.

### `flow/sta-sweep.sh --routed` — EXPERIMENTAL composed-tile 18-corner STA (G4, issue #113)

Stand-in matrix, ADR-0004 Proposed -- observation, not spec. The same script
and 18 ratified corners as the BEL-only sweep above, re-targeted with
`--routed` (combinable with `--update`) at
`layout/experimental/logic_tile_routed.{def,gds}`; results land in
`measurements/timing-characterization-experimental/` (see its README for what
is and is not claimed), and the BEL-only paths, requests and gate are
unchanged. `--target <repo>/layout/experimental` (issue #259) selects the
same configuration -- the two spellings are the exact same target. Additive
differences, only active under `--routed`:

- `input_delay_ns`/`output_delay_ns` = 0 are added to every `klt sta`
  request, otherwise port-to-port paths are unconstrained.
- `flow/sta_sanitize_names.py def-sanitize-hier` also rewrites plain
  (unescaped) `u_sm/...` hierarchy names, which the composed tile has and
  the BEL-only DEF never did; without it OpenSTA drops ~1500 SPEF records and
  `annotation_complete` is false (the sweep refuses such a run).
- the envelope gate runs `flow/sta_envelope_check.py --observation`: exact
  corner set, decks, complete annotation and single-corner cross-check are
  still required, but non-negative slack is not -- the verdict is recorded
  as found.

Check mode (`./flow/sta-sweep.sh --routed`) regenerates everything and diffs
it against the committed files (about 2.5 minutes, single-process). It reads
only the committed experimental DEF/GDS and does not re-run synthesis or
place-and-route (`flow/layout_routed.sh` owns those; its artifacts already
include the DEF and GDS the SPEF is extracted from, so no SPEF step was needed
there).

### `flow/sta_path_identity.py` — EXPERIMENTAL composed-tile binding-path identity (G4, issue #117)

Answers the question the `--routed` sweep leaves open -- which path binds: a
quasi-static `cfg[...]` input timed as if it toggled, or a datapath -- by
timing the committed composed-tile geometry twice at the same 18 corners and
reading klt's `worst_setup_path` / `worst_hold_path` identity: once exactly
as `sta-sweep.sh --routed` times it, once with every `cfg[...]` input excluded
through `constraints.false_path_from` (klayout-tools#2968, first in klt
v0.9.0). Both requests name the 16 `*_out` track outputs in
`constraints.report_ports`, so they differ in one field only. The DEF is the
same `def-sanitize-hier` rewrite and the SPEF the committed one, so the
parasitics are pinned by committed bytes and shared with the record this one
answers.

`klt sta` is OpenROAD, which a fleet worker cannot run, so the measurement is
fleet-routed (2am#6548): `stage` builds the `repo-script` tarball (the
sanitized DEF, the committed SPEF, the two requests, a pruned sky130A deck cut
from the host's install, and `flow/sta_path_identity_job.py`) and prints the
submit command; the shard runs the two requests on the Spot heavy image;
`summarize` gates the collected responses (18 corners, constrained, complete
annotation, path identity `ok` and consistent with the aggregate, the
exclusion echoed exactly), trims them the way `sta_report_trim.py` trims the
envelope and writes
`measurements/timing-characterization-experimental/path-identity/`; `table`
reprints the record's per-corner table from `summary.json`. `sta-sweep.sh`
itself is unchanged. Regression: `test_sta_path_identity.py`.

The BEL-output-to-track-output segment the record above leaves open (the klt
report names endpoints, not instances) is measured by the same harness on the
same Spot route, with native OpenSTA instead of `klt sta`: `stage
--bel-to-track` ships the sanitized DEF, the committed SPEF, the pruned deck,
`flow/bel_to_track.tcl` and the job script, after pinning every input and all
18 Liberty decks against the #458 `path-identity/cfg-excluded.sta.json`
(`pin_problems`). The Tcl loads the LEF, DEF and one Liberty file per corner,
mirrors the #458 constraints (ideal 20 ns `clk`, zero I/O delays, 158
individual `cfg[...]` false paths), resolves the three selectors to exactly
one object each and runs `report_checks -through g_slice_1__u_slice___14_/X
-through u_sm___117_/A2 -to s_out[3]` (plus a `-to`-only control); the shard
times the nominal `tt_025C_1v80` pilot first and proceeds only if it is
measured, taking the segment as `(track arrival - BEL arrival)` of the
lowest-slack qualifying check (`segment_result`). `publish` gates the
collected `build/sta` -- the manifest still pinned to #458, an engine build
and tarball on record, all 18 corners present with complete annotation, a
clean SPEF read, the recorded engine and route in every log, every
`result.json` exactly what the shard's own parser yields from the raw report
beside it, the pilot measured -- and writes
`measurements/timing-characterization-experimental/bel-to-track/` (the raw
reports, annotation, engine logs and results verbatim, the manifest,
environment, log, the Spot `run.json`/`status.json`, and `summary.json`).
Submit with `--wait-for-capacity 600` from a host session carrying the
`cloud-profile:batch-runner-submit` profile; the local `openroad` wrapper
cannot take the job's environment, so no local run substitutes for the Spot
one. Regression: `test_sta_path_identity.py`.

### `flow/check_status_claims.py` — README/framework-gaps status drift check (issue #125)

Status facts quoted in `README.md` and `spec/framework-gaps.md` (ADR-0004/0005
status, DRC/LVS verdicts, corner count, binding corner, T1 met/item counts)
carry an explicit marker, e.g. `<!-- status-claim: adr-0004=Proposed -->`.
The checker compares each marker with its committed source (the ADR `Status`
line, `layout/logic_tile.{drc,lvs}.json`, `measurements/characterization-summary.md`,
`signoff/tier-report.json`). It does not parse free prose. `README.md` must
carry every key, so deleting a marker also fails; an unknown key fails.

```
python3 flow/check_status_claims.py          # exit 0 iff every marker holds
python3 flow/test_check_status_claims.py     # unit tests, incl. deliberately wrong fixtures
```

When evidence changes (e.g. an ADR is ratified), update the marker value and
its surrounding prose together; the check fails until you do. Needs no
toolchain; run in CI by `.github/workflows/flow-evidence.yml`.

### `flow/gen_bitstream_format.py` — as-built bitstream-format table + drift check (issue #131)

Renders `design/bitstream-format.md` (per-bit table: frame, frame bit,
position, owner BEL or switch-matrix mux, meaning; per-mux select encodings;
decoded `top_io.cfg` / `top_reg.cfg` fixtures) from
`sim/bitstream/logic4_configmem.map` plus the frozen `tile_specs` in
`sim/bitstream/fabric_spec.json` (the map alone only carries cfg-bit ->
position; field names come from the spec). Generation fails if any of the 158
bits has zero or two owners, if the split is not 68 BEL + 90 matrix, or if a
fixture does not decode through the tables. The document is an **experimental
as-built harness format**, not the ratified-fabric format; G6 stays OPEN.

```
python3 flow/gen_bitstream_format.py           # rewrite the document
python3 flow/gen_bitstream_format.py --check   # exit 1 (with a diff) if stale
python3 flow/test_gen_bitstream_format.py      # incl. changed-map-entry failure
```

Needs no toolchain; `--check` runs in `.github/workflows/flow-evidence.yml`.

### `flow/gate-sim-bitstream.sh` - EXPERIMENTAL zero-delay bitstream replay on the synthesized netlist (issues #119, #135, #177, #189)

**Label: experimental same-index switch matrix (ADR-0004/0005 Proposed),
zero-delay, functional observation only.** Replays the unmodified
`sim/tb_logic_tile_bitstream.v` for the baseline fixtures, every indexed
corpus fixture and the pin-experiment fixtures, then the LUT-address basis
(`flow/lut_basis.py`) and the three route diagnostic suites (via
`flow/gate_route_diag.sh`), all against the committed
`layout/experimental/logic_tile_routed.synth.v` and the `sky130_fd_sc_hd`
behavioral models. Inputs: `sim/bitstream/` (including
`corpus/index.txt`), the netlist, and the PDK models (found via `klt` or
`$PDK_ROOT`; needs `iverilog` and `vvp`). `--negative` additionally proves a
wrong bitstream and a corrupted netlist are rejected as completed functional
FAILs (infrastructure failures never count as rejections). Ledger:
`sim/logic_tile_bitstream_gate_results.txt` (append-only). Budget: each
simulator run is bounded by `SIM_TIMEOUT_SECONDS` (and
`SIM_KILL_AFTER_SECONDS`), helpers in `flow/gate_sim_verdict.sh`; a timeout is
an infrastructure failure. Scratch output: `flow/build/gate-sim-bitstream/`.
CI: `gate-sim.yml`. Scope, non-claims and the individual negative controls:
`sim/README.md`, "Bitstream-driven gate-level coverage (issue #119,
EXPERIMENTAL)". Regression of the classifier: `flow/test_gate_sim_verdict.sh`;
of the budget: `flow/test_sim_budget.sh`.

### `flow/gate-sim-routed.sh` - EXPERIMENTAL zero-delay composed-tile re-sim (issue #112)

**Label: composed tile, stand-in matrix (ADR-0004 Proposed), zero-delay,
functional-only; no timing claim.** Re-runs the unmodified
`sim/tb_logic_tile_routed.v` against the committed synthesized netlist
`layout/experimental/logic_tile_routed.synth.v` and the `sky130_fd_sc_hd`
models; needs only `iverilog`/`vvp` and the PDK models, no `klt` or OpenROAD.
Ledger: `sim/logic_tile_routed_gate_results.txt` (append-only). Budget:
`SIM_TIMEOUT_SECONDS` / `SIM_KILL_AFTER_SECONDS` (`flow/gate_sim_verdict.sh`).
Scratch output: `flow/build/gate-sim-routed/`. CI: `gate-sim.yml`. Details and
non-claims: `sim/README.md`, "Composed-tile gate-level coverage (issue #112,
EXPERIMENTAL)".

### `flow/gate_route_diag.sh` - EXPERIMENTAL route-diagnostic gate replay (issue #189)

A sourced helper, not a command (`flow/route_diag_helpers.sh` must be sourced
first): `flow/gate-sim-bitstream.sh` sources it to
replay the three route diagnostic suites (`flow/route_diag.py` ->
`sim/tb_route_diag.v`, `flow/ctrl_route.py` -> `sim/tb_ctrl_route.v`,
`flow/output_route.py` -> `sim/tb_output_route.v`) against the synthesized
netlist, with each suite's own generator, bench and oracle, coverage checked as
the suite's required set at its absolute size (64 / 20 / 112 from `RD_COUNT` in
`flow/route_diag_helpers.sh`, never re-derived from the manifest: the report
must list each route once with no `INCOMPLETE` entry, match the bench's full
summary line `RD_SUMMARY` in `flow/route_diag_helpers.sh`, and agree with the
`required.txt` manifest, which the case list must cover once), and (with
`--negative`) one legal-other-source negative control per suite built by
`flow/route_diag_negative.py`. Zero-delay, observation-only, functional only,
experimental same-index hardware. Inputs are the caller's `REPO_ROOT`,
`BUILD_DIR`, `NETLIST`, `CELL_DIR`; there is no ledger of its own, the result
is part of `sim/logic_tile_bitstream_gate_results.txt`. Each simulator run is
bounded by `SIM_TIMEOUT_SECONDS`. Failure modes are regression-tested by
`flow/test_gate_route_diag.sh`. Details: `sim/README.md`, "Route diagnostic
legs (issue #189)" under the bitstream-driven gate-level section.
