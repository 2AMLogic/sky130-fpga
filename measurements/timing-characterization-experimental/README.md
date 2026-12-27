# timing-characterization-experimental

**Stand-in matrix, ADR-0004 Proposed -- observation, not spec.**

Multi-corner extracted-parasitics STA of the EXPERIMENTAL composed tile
`logic_tile_routed` (4x `lut4_slice` + the generated stand-in
`logic_tile_switch_matrix`; `layout/experimental/logic_tile_routed.{def,gds}`,
issue #102). Issue #113, framework gap G4 (composed-tile half). It sits
beside, and is deliberately separate from, the ratified BEL-only evidence in
`../timing-characterization/`, which contains no switch matrix.

```
logic_tile_routed.sta.json                  18-corner pdk.corners envelope (trimmed klt sta response)
logic_tile_routed.spef                      the (name-sanitized) SPEF both annotate; pins spef_sha256
corners/<corner>/lef-only.sta.json          per-corner, unannotated (LEF pin caps only)
corners/<corner>/spef.sta.json              per-corner, SPEF-annotated
path-identity/unexcluded.sta.json           18-corner re-run of the envelope with path identity (cfg timed; issue #117)
path-identity/cfg-excluded.sta.json         the same with all 158 cfg[...] inputs excluded (false_path_from)
path-identity/summary.json                  per-corner and per-output path identity derived from the two
bel-to-track/summary.json                   BEL-output-to-track-output segment per corner, native OpenSTA (issue #117)
bel-to-track/<corner>/                      raw report_checks JSON, annotation, engine log and result from the Spot shard
records/<YYYYMMDD-HHMMSS>-<sha>.md          append-only records
```

Reproduce: `./flow/sta-sweep.sh --routed` (check mode: re-extracts, re-times
all 18 corners x {LEF-only, SPEF} plus the one multi-corner request, and
diffs against the committed files; exit 0 iff identical and every SPEF run
annotated completely). `./flow/sta-sweep.sh --routed --update` regenerates.
The `path-identity/` evidence is made by `flow/sta_path_identity.py` (`stage`
on a worker, the two `klt sta` requests on the Spot heavy image, then
`summarize`; see flow/README.md). The `bel-to-track/` evidence is made the
same way with `stage --bel-to-track` (the native OpenSTA query per corner,
pilot first) and `publish`, which gates the collected job before writing it.
The committed SPEF carries the extractor's `*VERSION` header, so check mode
is exact only under the `klt` build named in the latest record (the BEL-only
check behaves the same way under a drifted build; see `flow/README.md`).
The 18 corners are the ratified `sky130_fd_sc_hd` set the BEL-only sweep uses.

## What is measured

`timing_status` is recorded per corner exactly as in #68: every corner
reports `"constrained"` (the numbers are real measurements, not the `1e+39`
unconstrained sentinel). Each SPEF run has `annotation_complete: true`
(325/325 nets), and the name-rewrite neutrality control (unannotated committed
DEF vs. unannotated rewritten DEF) holds at every corner.

Constraints differ from the BEL-only sweep in one respect: ideal clock `clk`,
20 ns reference period, **plus `input_delay_ns: 0` and `output_delay_ns: 0`**
on all non-clock inputs/outputs. With a clock-only SDC every port-to-port
path is unconstrained; with zero delays, `worst_slack_ns` reads as
`20 ns - (longest boundary-constrained path)`, i.e. the longest of
input->register, register->output and input->output paths. These delays are
a reference convention, not an interface spec.

Headline observations (see the record for the full table): tt_025C_1v80
worst boundary path about 2.64 ns (WNS 17.3558 ns); the slowest corner
`ss_n40C_1v28` shows WNS **-4.6838 ns** with 16 setup-violating endpoints
(longest boundary path about 24.7 ns against the 20 ns reference), and
`ss_n40C_1v35` is the next-slowest at +3.498 ns. Hold slack is positive but
small (0.055 to 0.38 ns) at every corner.

## What is NOT claimed

- **Not spec.** `spec/tile-spec.md` timing rows and ADR-0002/0003 are
  untouched. The ratified BEL-only criteria (setup/hold-clean at 20 ns,
  18 corners) are NOT claimed for the composed tile; the 20 ns period is a
  reference, and a negative slack at the slowest corner here is a recorded
  observation, not a failure of anything ratified. Promoting any figure needs
  a decision record, as ADR-0002/0003 did for the BEL-only row.
- **Stand-in matrix.** The topology (same-index) is ADR-0004 Proposed. If
  ADR-0004 is ratified differently, these numbers are invalidated and must be
  regenerated.
- **Worst-path identity: a cfg-input path, not a datapath, at 15 of 18
  corners** (record `records/20261208-120000-4f6881d.md`, issue #117,
  experimental). The committed envelope's worst setup path is
  `cfg[132]` -> `s_out[3]` -- a quasi-static 158-bit config input timed as if
  it toggled every cycle -- at every corner except `ss_n40C_1v35`, `1v40` and
  `1v44`. Re-timed with all 158 `cfg[...]` inputs excluded
  (`constraints.false_path_from`, klayout-tools#2968), a track-input ->
  track-output datapath binds at all 18 corners and is 0.018 to 0.113 ns
  shorter: `tt_025C_1v80` 2.622 ns (`w_in[0]` -> `s_out[3]`), and
  `ss_n40C_1v28` 24.570 ns (`n_in[0]` -> `s_out[3]`), which still has 16
  violating endpoints. So the figures above are cfg-path figures, not
  datapath delays; the datapath figures are the record's. Even those are
  boundary-constrained port-to-port path delays through the composed tile as
  routed, NOT "a BEL-input-to-output path through the matrix": the klt v0.9.0
  report used here names each path's endpoints, not its instances; the
  BEL-output-to-track-output segment below is the native OpenSTA follow-up.
  No ratified claim changes.
  (Evidence under `path-identity/`; SPEF hierarchy-name mismatch: #2969.)
- **BEL-output-to-track-output segment: 0.697 ns at `tt_025C_1v80`**
  (record `records/20261227-164356-d5071ab.md`, issue #117, experimental).
  One native OpenSTA query per corner on the Spot heavy image (OpenROAD
  `26Q4-1310-g98c6045c72`): `report_checks -through g_slice_1__u_slice___14_/X
  -through u_sm___117_/A2 -to s_out[3]`, the ordered BEL output -> matrix
  input -> track output route, with the same ideal 20 ns clock, zero I/O
  delays and 158 `cfg[...]` false paths as the cfg-excluded run; the figure
  is the difference of the two same-path arrival times OpenSTA reports. The
  nominal pilot passed first and all 18 corners were measured: 0.399 ns
  (`ff_100C_1v95`) to 6.535 ns (`ss_n40C_1v28`), 26 to 28 % of the worst
  `s_out[3]` path at each corner. This is one routed segment through the
  stand-in matrix, not a characterized BEL pin delay, not a matrix-only
  delay (the nets' loads are in it), and not a bound on every
  BEL-to-track route. No ratified claim changes.
  (Evidence under `bel-to-track/`.)
- **Single-tile only.** No abutment, no inter-tile wire, no clock
  distribution (ideal clock, `clock_skew_ns` 0), no input slew/drive or
  output load model beyond the LEF pin capacitances.
- `fmax_mhz` is a `1/(T-WNS)` extrapolation from boundary slack, not a
  bisected or fabric Fmax. Parasitics are `klt extract` first-order lumped RC.
- No SDF/gate-level simulation, no bitstream-level timing test, and nothing
  here is cited by `signoff/`.
