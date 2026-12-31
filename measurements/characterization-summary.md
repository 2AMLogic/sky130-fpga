<!-- GENERATED FILE -- do not hand-edit.
     Regenerate with: python3 measurements/generate-characterization-summary.py
     Every number below is read from, or asserted present in, the source
     artifacts cited in each section -- see
     measurements/generate-characterization-summary.py for the checks. -->

# Characterization summary

One aggregated, current snapshot of the tile's design-evidence artifacts -- klayout-tools design-evidence ladder T1 checklist **item 8**. Each row below names a piece of append-only evidence that lives elsewhere in this repo; this file does not introduce any new claim, spec change, or number -- it names, cross-checks, and cites what already exists.

## At a glance

| Evidence | Status | Source | Derived from |
| --- | --- | --- | --- |
| BEL-only `logic_tile` area (excludes the composed tile and its switch matrix) | Die **1965.15 µm²**, core **1523.96 µm²** | [`layout/logic_tile.par.json`](../layout/logic_tile.par.json) | Checked against the die outline and placement rows in [`layout/logic_tile.def`](../layout/logic_tile.def) |
| DRC | **clean** (0 violations) | [`layout/logic_tile.drc.json`](../layout/logic_tile.drc.json) | content hash `sha256:38498092805e` |
| LVS | **match** (2 mismatches, engine `klayout`) | [`layout/logic_tile.lvs.json`](../layout/logic_tile.lvs.json) | layout GDS hash `sha256:38498092805e` |
| ERC (supply connectivity + antenna) | **0 findings**, 0 antenna `violate` across 232 gates | [`layout/logic_tile.erc.json`](../layout/logic_tile.erc.json) | layout GDS hash `sha256:38498092805e` |
| 18-corner STA sweep | **setup/hold-clean at all 18 corners** (binding setup corner `ss_n40C_1v28`, SPEF WNS 15.2145 ns) | [`measurements/timing-characterization/records/20261027-201500-9111a08.md`](timing-characterization/records/20261027-201500-9111a08.md) | record `20261027-201500-9111a08`, git revision `9111a08` |
| Multi-corner `klt sta` envelope (T1 item 5 citation) | **18 corners, every one `timing_status: constrained`, setup/hold slack >= 0** | [`measurements/timing-characterization/logic_tile.sta.json`](timing-characterization/logic_tile.sta.json) | analysed-DEF hash `sha256:6e1bb79d924d` |
| Ratified timing spec row | **RATIFIED** (ADR-0002) | [`spec/tile-spec.md`](../spec/tile-spec.md), [`spec/decisions/0002-tile-timing-spec-ratification.md`](../spec/decisions/0002-tile-timing-spec-ratification.md) | decision record ADR-0002 |
| SDF-generation + gate-level re-sim | **T1 item 7 `met`: paired zero-delay + SDF-annotated `logic_tile` suite passes** (4/4 in both legs; `environment.sdf.annotated: true`, corner `typ`, entries `all`; partial -- 215/215 cell `IOPATH` arcs and 63/179 `INTERCONNECT` entries apply, no nonzero delay dropped, SDF `TIMINGCHECK` not modelled by Icarus, so no setup/hold claim rests on it); the `flow/sdf-resim.sh` leg stays **BLOCKED** (28 of 179 port-sourced `INTERCONNECT` entries unapplied, upstream klayout-tools#5002 open; characterized geometry non-reproducible, #162/#213) | [`measurements/timing-characterization/records/20261121-183351-787c7ca.md`](timing-characterization/records/20261121-183351-787c7ca.md) | record `20261121-183351-787c7ca`, git revision `787c7ca` |

## DRC

- **Status**: `clean`, `violation_count`: 0, deck: `sky130`
- **Source**: [`layout/logic_tile.drc.json`](../layout/logic_tile.drc.json) (analysed-input hash `sha256:38498092805ec6a6f23cf9e13f57a055f765412595b422b66cf3a24ae6722a7f`)

## LVS

- **Status**: `match`, `mismatch_count`: 2, engine: `klayout`, top: `LOGIC_TILE`
- **Source**: [`layout/logic_tile.lvs.json`](../layout/logic_tile.lvs.json) (layout GDS hash `sha256:38498092805ec6a6f23cf9e13f57a055f765412595b422b66cf3a24ae6722a7f`)
- **Warning-severity entries** (0 error-severity): `topology.power_only_pruned`, `topology.top_level_pins_anchored`
- **Power connectivity**: `match` -- power pins `VGND`, `VPB`, `VPWR` consistent across all 63 instances, 0 findings
- **Scope**: the netlist compare is signal-connectivity -- it comes from a `gate-level-verilog` reference carrying no supply pins. The power-connectivity check is layout-side: each standard-cell power pin lands on one consistent net. Supply islands and well ties are ERC, below. See `layout/README.md`'s "LVS scope, concretely".

## ERC (supply connectivity + antenna)

- **Findings**: 0 (no floating supply island, no `erc.missing_tie`)
- **Antenna**: 0 `violate` across 232 gates (232 `pass_partial`, 0 `pass`, 0 `unchecked`). `pass_partial` is the expected sky130 verdict, not a violation: that PDK's antenna-limit table has no met3-met5 entries, so some graded level of every gate is necessarily `unchecked`.
- **Source**: [`layout/logic_tile.erc.json`](../layout/logic_tile.erc.json) (layout GDS hash `sha256:38498092805ec6a6f23cf9e13f57a055f765412595b422b66cf3a24ae6722a7f`, produced by klt `0.5.0+g2b1e55e51bb8.dirty`)
- **Why this is separate from LVS**: the LVS run above checks that each cell's power pins land on consistent nets, but not that each supply is one island or that every well is tapped. This is the check that binds those from the GDS geometry -- against the pre-PDN layout the same invocation reported 9 findings (7 `erc.missing_tie`, 2 `erc.unconnected_net`). See `layout/README.md`'s "Power delivery network".

## 18-corner STA sweep

- **Coverage**: all 18 `sky130_fd_sc_hd` liberty corners the sky130A PDK ships, 4 runs per corner (LEF-only on the committed DEF, LEF-only on a name-rewritten control DEF, SPEF-annotated on the name-rewritten DEF, and that corner's entry in one multi-corner `pdk.corners` request over the same DEF and SPEF). Cross-checked directly against the 18 per-corner `corners/<corner>/{lef-only,spef}.sta.json` reports: every run is `timing_status: constrained`, setup-violation count, hold-violation count and total negative slack are 0 at every corner in both the LEF-only and SPEF-annotated run, and every SPEF run reports `spef_annotation.annotation_complete: true`.
- **Multi-corner envelope** (the T1 item-5 citation, [`measurements/timing-characterization/logic_tile.sta.json`](timing-characterization/logic_tile.sta.json)): one `klt sta` response covering exactly these 18 corners, each `timing_status: constrained` with non-negative setup and hold slack, and identical corner-for-corner to the per-corner SPEF reports on WNS, hold WS, `fmax_mhz` and `timing_status`.
- **Binding setup corner** (minimum SPEF-annotated `worst_slack_ns` across all 18 corners): **`ss_n40C_1v28`** -- WNS 15.465 ns (LEF-only) / 15.2145 ns (SPEF-annotated), extrapolated `fmax_mhz` 208.966 (SPEF-annotated).
- **Against the ratified figure of record**: the spec row's binding-corner SPEF WNS is 15.2146 ns (ADR-0003); this sweep, under klt `0.8.0`, measures 15.2145 ns (-0.1 ps). The ratified criteria (setup/hold-clean at all corners, same binding corner) hold; the row itself is unchanged (a figure-of-record move is an ADR decision).
- **Fastest corner**: `ff_n40C_1v95` -- WNS 19.5926 ns (SPEF-annotated), `fmax_mhz` 2454.84.
- **Source**: [`measurements/timing-characterization/records/20261027-201500-9111a08.md`](timing-characterization/records/20261027-201500-9111a08.md), harness `flow/sta-sweep.sh`.
- **Record / git revision**: `20261027-201500-9111a08`, produced at git revision `9111a0849b7ab340c923cb2ebefe503005a835be`.

### BEL-only power and Fmax by corner

The STA envelope estimates power with SPEF-annotated parasitics and a 20 ns ideal clock. It uses engine-default switching activity with no workload or simulation activity input and no specified duty cycle. [`measurements/timing-characterization/logic_tile.sta.json`](timing-characterization/logic_tile.sta.json)

Fmax is an unratified, single-period `1/(T-WNS)` extrapolation from constrained paths. Every corner reports incomplete constraints with 4 unconstrained output endpoints (`out[0]`, `out[1]`, `out[2]`, `out[3]`).

| Corner | Estimated power (mW) | Extrapolated Fmax (MHz) |
| --- | ---: | ---: |
| `ff_100C_1v65` | 0.0276 | 1922.25 |
| `ff_100C_1v95` | 0.0409 | 2443.48 |
| `ff_n40C_1v56` | 0.0222 | 1546.35 |
| `ff_n40C_1v65` | 0.025 | 1774.14 |
| `ff_n40C_1v76` | 0.0287 | 2039.35 |
| `ff_n40C_1v95` | 0.036 | 2454.84 |
| `ff_n40C_1v95_ccsnoise` | 0.036 | 2454.84 |
| `ss_100C_1v40` | 0.0188 | 515.139 |
| `ss_100C_1v60` | 0.0253 | 762.361 |
| `ss_n40C_1v28` | 0.0128 | 208.966 |
| `ss_n40C_1v35` | 0.015 | 298.856 |
| `ss_n40C_1v40` | 0.017 | 367.71 |
| `ss_n40C_1v44` | 0.0184 | 427.3 |
| `ss_n40C_1v60` | 0.0238 | 677.301 |
| `ss_n40C_1v60_ccsnoise` | 0.0238 | 677.301 |
| `ss_n40C_1v76` | 0.029 | 938.259 |
| `tt_025C_1v80` | 0.031 | 1548.86 |
| `tt_100C_1v80` | 0.0324 | 1561.77 |

## Ratified timing spec row

- **Status**: ratified (ADR-0002). Current `spec/tile-spec.md` Timing row (read live from the file, not retyped here):

  > **RATIFIED 2026-09-15 (ADR-0002, #28); WNS figure of record re-ratified 2026-09-21 (ADR-0003, #42)** — tile BEL logic only (no switch matrix): setup- and hold-clean (0 violations, 0 TNS) at all 18 `sky130_fd_sc_hd` PVT corners, LEF-only and SPEF-annotated, against a 20 ns non-propagated-clock SDC period on `clk`; binding setup corner `ss_n40C_1v28`, SPEF WNS 15.2146 ns, from the post-PDN successor record `20260921-062500-e8a37ad`. **No Fmax/MHz number ratified** — see `spec/decisions/0003-tile-timing-spec-re-ratification.md`.

- **Source**: [`spec/tile-spec.md`](../spec/tile-spec.md) (summary table), decision record [`spec/decisions/0002-tile-timing-spec-ratification.md`](../spec/decisions/0002-tile-timing-spec-ratification.md).

## SDF-generation + gate-level re-simulation

- **T1 item 7 status**: **met** (graded `met` by `klt signoff` since issue #360). The four tile-level checks of `sim/tb_logic_tile.v`, ported one-to-one as named cocotb tests in `sim/cocotb/test_logic_tile.py`, **pass identically** against the as-built netlist `layout/logic_tile.asbuilt.v` in a paired `flow/tile-functional-verification.sh` run (issues #358/#359): 4 of 4 passed, 0 failed, 0 skipped in both legs -- once at zero delay, once with the committed post-route SDF back-annotated by `klt functional-verification` (Icarus `$sdf_annotate`, corner `typ`, entry mode `all`). The annotation is **partial**: all 215 cell `IOPATH` arcs and 63 of 179 `INTERCONNECT` entries apply; the 116 bit-selected-port entries dropped are all `0.000:0.000:0.000`, so no nonzero delay is dropped, and the 4 SDF `TIMINGCHECK` sections are not modelled by Icarus -- a functional check only; no setup/hold claim rests on it. Scope: the 4 BEL-level `logic_tile` checks, not the bitstream-level post-layout criterion of #213.
- **`flow/sdf-resim.sh` leg**: BLOCKED, unchanged by the item-7 grade above. klayout-tools#1890 (`$sdf_annotate` crash on escaped identifiers containing `.`/`[]`, which this design's flattened `generate`-block RTL produces) is closed, but its fix (klt v0.6.0) is only a fail-loud guard on `klt functional-verification`'s `options.sdf` path; a raw `$sdf_annotate` still aborts `vvp` identically (re-verified 2026-10-08). Its successor gap [klayout-tools#2897](https://github.com/2AMLogic/klayout-tools/issues/2897) **closed upstream on 2026-10-18** via [klayout-tools#3293](https://github.com/2AMLogic/klayout-tools/pull/3293) (first contained in tag `v0.8.0`; the pinned grader `0.9.1` postdates it). Two blockers hold this leg: the renamed pair leaves 28 of 179 `INTERCONNECT` entries, every one sourced at a top-level input port, unapplied (record [`timing-characterization/records/20261017-sdf-sanitize-d811bcd.md`](timing-characterization/records/20261017-sdf-sanitize-d811bcd.md), worked as [#250](https://github.com/2AMLogic/sky130-fpga/issues/250), with the matching upstream defect still **open** as [klayout-tools#5002](https://github.com/2AMLogic/klayout-tools/issues/5002)), and the characterized geometry no longer reproduces on the current toolchain ([#162](https://github.com/2AMLogic/sky130-fpga/issues/162), [#213](https://github.com/2AMLogic/sky130-fpga/issues/213)). Not worked around with a fabricated result; the latest re-try's full run under klt 0.6.0 stops at the DEF-reproducibility gate (toolchain drift), and its zero-delay PASS was run by hand on a non-matching netlist, so supporting only.
- **Source**: [`measurements/timing-characterization/records/20261121-183351-787c7ca.md`](timing-characterization/records/20261121-183351-787c7ca.md); paired envelopes [`measurements/timing-characterization/logic_tile.fv-zero-delay.json`](timing-characterization/logic_tile.fv-zero-delay.json) and [`measurements/timing-characterization/logic_tile.fv-sdf.json`](timing-characterization/logic_tile.fv-sdf.json); `flow/sdf-resim.sh` leg record [`measurements/timing-characterization/records/20261008-233733-23e6b5e.md`](timing-characterization/records/20261008-233733-23e6b5e.md); post-route SDF artifact: [`measurements/timing-characterization/logic_tile_route.sdf`](timing-characterization/logic_tile_route.sdf).
- **Record / git revision**: `20261121-183351-787c7ca`, produced at git revision `787c7caec60a81dd04d2637c9983128810db3c06` (`flow/sdf-resim.sh` leg: `20261008-233733-23e6b5e`, produced at git revision `23e6b5e0c87d2e6306a4b72aad86475dafd85c46`).

## Regenerating

```
python3 measurements/generate-characterization-summary.py
```

Reads and cross-checks the JSON/markdown sources named above; fails loudly (non-zero exit, no file written) rather than emitting a report that has drifted from them. It does not re-run any tool -- run `./flow/layout.sh`, `./flow/sta-sweep.sh`, `./flow/tile-functional-verification.sh` and/or `./flow/sdf-resim.sh` first if you need to regenerate the underlying evidence itself (see `measurements/README.md`).
