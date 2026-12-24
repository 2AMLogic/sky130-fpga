# Claim traceability audit (T1 checklist item 9)

**Audited**: 2026-09-15, against `c3c6757` (issue #34, Epic #4 Phase 4).
**Re-audited**: 2026-09-21, for the post-PDN tree — rows 5–13 gained the
ERC claim and the successor records (issue #41), then were merged with PR
#54's item-11 registration (issues #41 + #51) into the single row 13 and
gap G-4 below. **Re-audited** 2026-10-09 for issue #68: rows 7, 8 and 12
point at the `timing_status` re-sweep record `20261008-234741-dc615b4`,
and row 8 adds the multi-corner item-5 envelope and the committed SPEF.
`./flow/audit-evidence.sh` re-derives this walk's machine half on every
run.
**Re-audited** 2026-10-27 for issue #228: the STA lineage is now record
`20261027-201500-9111a08` (klt 0.8.0, no number moved), and row 14 adds the
`klt functional-verification` envelope cited for T1 item 5.
**Re-audited** 2026-11-22 for issue #379: row 15 registers the item-7
claim (#360's grade, on #358/#359's paired evidence), and row 11 is
scoped to the `flow/sdf-resim.sh` leg it still describes.
**Re-derive with**: `./flow/audit-evidence.sh` — no toolchain, no PDK
install and no network needed; it reads only committed files.

T1 checklist item 9 of `docs/design-evidence-tiers.md` (in
`2AMLogic/klayout-tools`) requires that **every claimed measurement** has a
committed testbench or flow script and a **pinned PDK version**, so that a
claim's reproducibility does not depend on whichever PDK happened to be
installed when it was run. Epic #4's 2026-09-14 status update marked item 9
*partial*: the testbenches and the STA flow were committed and
`layout/logic_tile.par.json` pinned the PDK, but the claim set had never
been walked end-to-end. This file is that walk, and
`flow/audit-evidence.sh` is the part of it that stays true after today.

The repo's **single pinned PDK source** is `RECORDED_PDK_VERSION` in
`flow/tool_versions.sh`:

```
sky130A, open_pdks c6d73a35f524070e85faff4a6a9eef49553ebc2b
```

Every claim below either carries that revision in its own artifact, or
inherits it from that one source. The audit script fails if any committed
report pins a *different* revision, so the table and the tree cannot drift
apart silently.

## Every published claim, and what backs it

"Claim" here means a result this repo publishes as evidence — a pass/fail
verdict, a measured number, or a clean/match status — not a design
intention or a spec target.

| # | Claim (where published) | Committed harness / testbench | PDK pin |
|---|---|---|---|
| 1 | `PASS: tb_lut4_slice -- 79 checks, 0 failures` — LUT4 truth-table programmability, registered/combinational select, clock-enable, reset (`sim/README.md`) | `sim/tb_lut4_slice.v`, run by `sim/run.sh` against `design/rtl/lut4_slice.v` | **n/a by construction** — behavioral RTL under Icarus Verilog; no sky130 cell, liberty or PDK file is read. See "PDK-independent claims" below. |
| 2 | `PASS: tb_logic_tile -- 4 checks, 0 failures` — per-slice LUT config, per-slice clock-enable, shared reset (`sim/README.md`) | `sim/tb_logic_tile.v`, run by `sim/run.sh` against `design/rtl/logic_tile.v` | **n/a by construction** — same as #1. |
| 3 | Derived generic-cell netlist reproduces from RTL (`design/netlist/logic_tile_netlist.v`, `flow/README.md`) | `flow/synth.sh` (yosys, no liberty mapping) | **n/a by construction** — technology-independent synthesis; no PDK input. |
| 4 | Die/core area, utilization, wirelength, component counts; GDS+DEF+report regenerate byte-identically (`layout/README.md`, `layout/logic_tile.par.json`) | `flow/layout.sh` (+ `flow/gds_canonicalize.py`, `flow/par_report_trim.py`) | **In-artifact** — `layout/logic_tile.par.json` → `provenance.pdk.{name,version}`. |
| 5 | DRC `status: "clean"`, 0 violations, full-deck (`layout/README.md`, `layout/logic_tile.drc.json`) | `flow/drc.sh` (+ `flow/drc_report_trim.py`) | **In-artifact (since the klt build carrying the klayout-tools#1901 fix)** — `layout/logic_tile.drc.json` → `provenance.pdk.{name,version}`; `flow/drc.sh` resolves the PDK itself so the resolution-path `source` string stays deterministic. On pre-fix klt builds the report wrote `provenance.pdk: null` and inherited from the banner — the historic state G-1 below documents. |
| 6 | LVS `status: "match"` (signal-connectivity compare; 0 errors, two warnings: the PDN's tapcells pruned as `topology.power_only_pruned`, and `topology.top_level_pins_anchored`) and `power_connectivity.status: "match"` (layout-side VGND/VPB/VPWR pin consistency, re-enabled by issue #69 under klt `0.7.0+g4cbdfa769875`, which carries klayout-tools#2121) (`layout/README.md`, `layout/logic_tile.lvs.json`) | `flow/lvs.sh` (+ `flow/lvs_declared_pins.py`, `flow/lvs_report_trim.py`) | **In-artifact (same klt #1901-fix state as #5)** — `layout/logic_tile.lvs.json` → `provenance.pdk.{name,version}`, deterministic for the same reason (`flow/lvs.sh` resolves the PDK). This report pins `open_pdks f6eeac7d`, not the recorded revision (`spec/decisions/0008-lvs-reports-pdk-revision.md`). Supply islands and well ties, which this compare cannot see, are claim #13. |
| 7 | 18-corner STA: per-corner setup/hold WS and TNS, `timing_status`, violation counts, `fmax_mhz`, power, LEF-only vs. SPEF-annotated; binding setup corner `ss_n40C_1v28`, SPEF WNS 15.2145 ns under klt 0.7.0 (15.2146 ns under the 0.5.0 lineage of `20260921-062500-e8a37ad`; 15.1760 ns pre-PDN) (`measurements/timing-characterization/records/20261008-234741-dc615b4.md`) | `flow/sta-sweep.sh` (+ `flow/sta_sanitize_names.py`, `flow/sta_report_trim.py`, `flow/sta_envelope_check.py`), named as `harness` in the record's own `record-meta` | **In-artifact, three times** — the record's `record-meta.provenance.pdk.version`, `provenance.pdk` in each of the 36 per-corner reports, and `provenance.pdk` in the multi-corner envelope. Gap G-2 below. |
| 8 | Per-corner report set: 36 files (18 corners × LEF-only/SPEF) (`measurements/timing-characterization/corners/`), plus the multi-corner `klt sta` envelope cited for T1 item 5 (`measurements/timing-characterization/logic_tile.sta.json`: exactly the 18 ratified corners, each `timing_status: constrained` with non-negative setup/hold slack) and the sanitized SPEF both annotate (`measurements/timing-characterization/logic_tile.spef`) | `flow/sta-sweep.sh` regenerates and diffs all 36 reports, the envelope and the SPEF on every run; `flow/sta_envelope_check.py` gates the envelope (re-run by `signoff/verify-pins.sh`) | **In-artifact** — all 36 reports and the envelope carry the identical pinned revision (asserted by `flow/audit-evidence.sh`); the SPEF is pinned by the record's content hash. |
| 9 | Post-route SDF is real `klt place-and-route --post_route_sdf` output for the byte-identical committed DEF (`measurements/timing-characterization/logic_tile_route.sdf`) | `flow/sdf-resim.sh` (+ `flow/sdf_canonicalize.py`) | **Inherited** — SDF headers carry PVT but no PDK revision; pinned by record `20260921-062530-e8a37ad`'s `record-meta`, which also content-hashes this exact file. |
| 10 | Zero-delay gate-level `PASS: tb_logic_tile -- 4 checks, 0 failures` against the as-built `sky130_fd_sc_hd` netlist (`measurements/.../records/20260921-062530-e8a37ad.md`, `sim/README.md`) | `flow/sdf-resim.sh` re-running `sim/tb_logic_tile.v` **unmodified** (+ `flow/sdf_annotate_shim.py`) | **In-artifact** — record `record-meta.provenance.pdk.version`. Reads the PDK's `sky130_fd_sc_hd` behavioral models, so the pin is load-bearing here. |
| 11 | `flow/sdf-resim.sh`'s SDF-annotated leg **blocked** — the klayout-tools#1890 crash is closed (fail-loud guard since klt v0.6.0; successor gap klayout-tools#2897 closed upstream 2026-10-18 via klayout-tools#3293), and two blockers hold the leg: 28 of 179 port-sourced `INTERCONNECT` entries unapplied (klayout-tools#5002 open) and the characterized geometry non-reproducible (#162, #213). Scoped to this leg only: item 7 itself is `met` on row 15 (same record) | `flow/sdf-resim.sh`, which treats a *changed* crash signature as a failure | **In-artifact** — same record. |
| 12 | Ratified timing row: setup/hold-clean at all 18 corners, binding corner `ss_n40C_1v28`, SPEF WNS 15.2146 ns — the figure of record, re-ratified against the post-PDN geometry by ADR-0003 (was 15.1760 ns at ADR-0002's original ratification), **no Fmax ratified** (`spec/decisions/0002-tile-timing-spec-ratification.md`, `spec/decisions/0003-tile-timing-spec-re-ratification.md`, `spec/tile-spec.md`) | No harness of its own — a ruling **on** claim #7, citing it by path. Regenerate the underlying evidence with `./flow/sta-sweep.sh`. | **Inherited** — via the claim-#7 record lineage: ADR-0002 cites the 20260909 original, which remains committed as the superseded record; the post-PDN successor record `20260921-062500-e8a37ad` re-meets the ruling's criteria (WNS 15.2146 ns), and ADR-0003 (issue #42) records the figure-of-record move onto it. Its successor `20261008-234741-dc615b4` (issue #68, klt 0.7.0) re-meets the same criteria at WNS 15.2145 ns (-0.1 ps); the row's figure of record is unchanged. Its successor `20261027-201500-9111a08` (issue #228, klt 0.8.0) moves no number (see its record). |
| 13 | ERC supply-connectivity + antenna (T1 item 11, issues #51 + #4, **and the power half of T1 item 4**, issue #41): `erc_finding_count: 0` post-PDN — every supply one island, `missing_tie: 0` via the `nwell_tap` tie rule, 0 antenna `violate` across 232 gates; the pre-PDN baselines were 7 `missing_tie` + 2 `unconnected_net` findings under this spec and VPWR 7 / VGND 8 islands under PR #54's tie-less interim spec (`layout/README.md` "ERC scope, concretely", `layout/logic_tile.erc.json`) | `flow/erc.sh` (+ `flow/erc_report_trim.py`, against `flow/erc_supply_spec.json` and the committed GDS) | **Inherited, content-addressed** — `klt erc` opens no PDK install for the connectivity model (`flow/erc.sh` passes `--pdk sky130` only to select klt's built-in antenna-ratio table) and writes no provenance block (klayout-tools#2036); the trimmed report pins its analysed GDS and supply spec by content hash plus the producing klt build, and the PDK revision is pinned by `flow/erc.sh`'s banner plus the explicit `PDK_NULL_UPSTREAM_GAP` entry in `flow/audit_evidence.py`. Gap G-4 below. |
| 14 | Bitstream-level cocotb regression, 6/6 tests pass: the committed `sim/bitstream/top_io.bin` and `top_reg.bin` frame streams decode to their recorded 158-bit vectors, malformed streams are rejected, and `design/rtl/logic_tile_routed.v` configured from them implements the mapped combinational design (16 vectors, 4 patterns on unrouted tracks) and the registered design (64 start-state x vector cases, directed sequence, 300 seeded-random cycles); cited as the functional-verification member of T1 item 5 (`signoff/item-5-functional-verification.json`, issue #228). Zero-delay RTL, G1 harness fabric; no timing, no inter-tile routing | `flow/functional-verification.sh` (+ `sim/cocotb/test_bitstream_fabric.py`, `sim/cocotb/fv_request.json`) | **n/a by construction** — behavioral RTL under Icarus Verilog; no sky130 cell, liberty or PDK file is read (same as #1–#3). |
| 15 | T1 item 7 (post-layout verification) **`met`** (#360): the four `sim/tb_logic_tile.v` checks, ported one-to-one as named cocotb tests in `sim/cocotb/test_logic_tile.py`, pass identically against the as-built netlist `layout/logic_tile.asbuilt.v` (#358) at zero delay and with the committed `logic_tile_route.sdf` back-annotated — `environment.sdf.annotated: true` (corner `typ`, entries `all`; partial: 215/215 cell `IOPATH` arcs and 63/179 `INTERCONNECT` entries apply, no nonzero delay dropped, `TIMINGCHECK` not modelled — a functional check, no setup/hold claim rests on it). Envelopes `measurements/timing-characterization/logic_tile.fv-sdf.json` and its zero-delay twin `logic_tile.fv-zero-delay.json`, cited by `signoff/tier-report.json` item 7 and `signoff/README.md`; record `20261121-183351-787c7ca` (#359). The `flow/sdf-resim.sh` route is row 11, still blocked | `flow/tile-functional-verification.sh` (check mode byte-exact-reproduces both committed envelopes; bench `sim/cocotb/test_logic_tile.py`. Since #382 the same run also byte-exact-reproduces the SDF settle-time probe envelopes `logic_tile.sdf-probe-zero-delay.json` / `logic_tile.sdf-probe-sdf.json` and gates that the annotated leg settles at least 0.1 ns later on both probed paths — bench `sim/cocotb/test_logic_tile_sdf_probe.py`, gate `flow/tile_sdf_probe_gate.py` — so a silently no-op annotation fails the harness) | **In-artifact** — record `record-meta.provenance.pdk` (sky130A, open_pdks `c6d73a35f524070e85faff4a6a9eef49553ebc2b`); the harness also hash-gates the sky130 cell models against `flow/tool_versions.sh`'s recorded digests, refusing a non-matching PDK install. |

`spec/decisions/0001-fabric-framework-choice.md` publishes no measurement —
it is a framework-selection decision — so it has no row.

### PDK-independent claims (#1–#3)

Claims #1–#3 are marked "n/a by construction", not "unpinned". `sim/run.sh`
compiles behavioral RTL with Icarus Verilog and `flow/synth.sh` runs yosys
with no liberty file; neither opens a PDK path, so there is no PDK revision
that could change their result and nothing to pin. Every claim that *does*
read a sky130 file — liberty, LEF, GDS deck, or `sky130_fd_sc_hd`
behavioral models — is pinned in the table above. The gate-level re-run of
`tb_logic_tile.v` (claim #10) is the same testbench source as claim #2 but
a *different* claim precisely because it does read PDK cell models.

## Gaps found, and their disposition

### G-1 — `klt drc` / `klt lvs` record no PDK revision (fixed here; filed upstream)

`layout/logic_tile.drc.json` and `layout/logic_tile.lvs.json` both carry
`provenance.pdk: null`, even though `flow/drc.sh` invokes `klt drc ... --pdk
sky130A`. Confirmed live against klt 0.5.0 during this audit: a fresh `klt
drc layout/logic_tile.gds --deck sky130 --pdk sky130A` still emits
`"pdk": null` while populating `deck` and `input`. The DRC-clean and
LVS-match claims (T1 items 3 and 4) therefore recorded **no PDK revision at
all**, and their check-mode diffs could not notice a PDK swap.

- **Fixed in this PR**: `flow/tool_versions.sh` gains `RECORDED_PDK_VERSION`
  plus `print_pdk_version_banner`, and `flow/drc.sh` / `flow/lvs.sh` now
  print it and warn when the resolved PDK differs from the pinned revision.
  That makes `flow/tool_versions.sh` the single pinned source these two
  claims inherit from, and makes a PDK swap visible at run time.
- **Filed upstream** (per `CLAUDE.md`'s friction protocol, described
  generically): klayout-tools#1901 — `klt drc`/`klt lvs` leave
  `provenance.pdk` null despite an explicit `--pdk`, unlike `klt sta` and
  `klt place-and-route`. When that lands, these two reports will pin the PDK
  in-artifact like every other report and the allowance in
  `flow/audit_evidence.py`'s `PDK_NULL_UPSTREAM_GAP` can be dropped.
- **Landed for the current tree**: issue #41's 2026-09-21 re-stamps under
  the newer klt carry the fix — both `layout/logic_tile.drc.json` and
  `layout/logic_tile.lvs.json` now pin `provenance.pdk.{name,version}`
  in-artifact (rows 5–6). The `PDK_NULL_UPSTREAM_GAP` entries for those
  two files stay for as long as a null-era report could be re-stamped by a
  pre-fix klt build; the only live entry is now the ERC one (G-4 below).

### G-2 — a pinned harness hash had drifted (accounted for, not papered over)

Record `20260909-225431-86f71d2` content-hashes its own harness,
`flow/sta-sweep.sh`. That hash no longer matches the committed file: commit
`f38523e` (PR #25, issue #23) edited the harness after the record was
published, to add the `flow/tool_versions.sh` banner and one extra
check-mode error line. Records are append-only, so the record cannot be
edited to match.

The drift is **print-only** — the diff touches no part of the extraction,
the corner list, the SDC constraints, the report trimming or the diff logic,
so it cannot move the record's numbers. Since `0054e5e` (PR #55) the record
has been superseded by `20260921-062500-e8a37ad`, so the audit exempts its
stale hashes through that successor — the issue #150 policy in
`flow/audit_evidence.py`'s `_build_supersession`: a superseded record pins
the tree as it was, and the exemption holds only if its `supersedes` chain
reaches a surviving current record, which is checked in full — and no
`ALLOWED_INPUT_DRIFT` entry exists for it.

### G-3 — not a gap in item 9, but noted: toolchain drift is unresolved

Check-mode reproducibility (not claim traceability) is currently failing on
this machine for a reason already tracked: the installed klt is 0.5.0 while
the committed artifacts were produced with klt 0.3.0, and
`./flow/drc.sh`'s diff fails on klt's *own built-in deck* hash
(`sha256:5afac7…` → `sha256:a903ac…`, `released: false` → `true`) with
`status: "clean"`, 0 violations and an unchanged input hash. That is issue
#23's known toolchain drift, not a PDK or traceability problem, and
regenerating the committed evidence against a newer toolchain is out of
scope for this audit — it would need its own record. Item 9 asks whether a
claim's harness and PDK are pinned and committed; it does not ask whether
the *tool* is pinned, which this repo explicitly does not do (see
`flow/README.md`, "Toolchain versions").

### G-4 — `klt erc` records no provenance block (filed upstream)

`klt erc` (which postdates every klt version this repo has recorded)
writes no provenance block at all — no PDK revision, no analysed-input
hash. `flow/erc_report_trim.py` synthesizes the drc-shaped provenance
block the committed `layout/logic_tile.erc.json` carries, content-hashing
the exact GDS it analysed and the exact supply spec it resolved nets
against, and `flow/erc.sh` prints the PDK banner so a swap is visible at
run time. Filed upstream (per the friction protocol, described generically)
as klayout-tools#2036; the `PDK_NULL_UPSTREAM_GAP` entry in
`flow/audit_evidence.py` is the audit's half of the accommodation until
it lands. This is the power half of T1 item 4 — supply islands and well
ties, which `klt lvs` cannot check (its power-connectivity check, re-enabled
by issue #69, only asks whether each cell's power pins land on consistent
nets) — so the pin discipline here is load-bearing for the claim issue #41
re-substantiated.

## What this audit does not cover

- **It does not re-run the measurements.** It checks that each published
  claim names a committed harness, that the harness exists, that the hashes
  a record pins still describe the committed files, and that the PDK
  revision is pinned. Re-deriving the numbers is `./flow/sta-sweep.sh`,
  `./flow/sdf-resim.sh`, `./flow/layout.sh`, `./flow/drc.sh`,
  `./flow/lvs.sh` and `./sim/run.sh` — unchanged by this audit.
- **It does not grade the claims.** Whether a number is trustworthy is the
  business of each record's own "what these numbers do not claim" section
  and of `spec/decisions/`; this audit only asks whether the claim is
  traceable and pinned.
- **It does not extend to claims that do not exist yet.** Bitstream-level
  fabric verification (`spec/framework-gaps.md` G5), switch-matrix timing
  (G1/G2) and post-silicon measurement have no claims in the tree, so they
  have no rows. Adding one later means adding a record — which
  `flow/audit-evidence.sh` will immediately require to name a harness and
  pin the PDK.
