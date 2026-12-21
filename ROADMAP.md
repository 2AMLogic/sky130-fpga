# Roadmap

The project scope is one verified, DRC/LVS-clean, timing-characterized LUT4-class
logic tile on SkyWater sky130, plus a small demonstration fabric (2×2 to 4×4
tiles), built with klayout-tools and the open yosys + nextpnr + FABulous flow.
The tile has reached the T1 evidence tier. Delivering the demonstration fabric
requires a ratified switch matrix, bitstream-level verification of inter-tile
routing on the grid, and a documented open bitstream format (gaps G5 and G6).

**Status as of 2026-12-21, `main` @ `3a5468ca`.**

This file orders the work. [`WORK_PLAN.md`](WORK_PLAN.md) is the generated view
of issue labels, [`spec/framework-gaps.md`](spec/framework-gaps.md) the
narrative for gaps G1 to G6, and
[`signoff/tier-report.json`](signoff/tier-report.json) the graded verdict of
record. Where they disagree with this file, they win.

This file is unguarded prose: it carries none of the drift markers that
`flow/check_status_claims.py` enforces, so the markered documents (`README.md`,
`spec/framework-gaps.md`) win on every number they guard. The issue and PR
states below are a snapshot of the date above.

## Where it stands

On the README's maturity ladder, the rungs through "tile timing characterized"
are done for the BEL-only tile. Bitstream-level tests exist only on
experimental harnesses, and "demonstration fabric assembled and re-verified"
and the rungs after it are not started.

T1 evidence tier, graded by `klt signoff` 0.9.1: **10 of 11 items met, 1 not
applicable, 0 unmet**; the grader's verdict is `tier: "T1"`
([`signoff/tier-report.json`](signoff/tier-report.json)).

| Item | State | Evidence |
|---|---|---|
| 1 Design sources, 9 Testbenches shipped, 10 Repo hygiene | met | `signoff/item-{1,9,10}-inventory.json` |
| 2 Layout, 3 DRC clean, 4 LVS clean | met | `layout/logic_tile.{gds,drc.json,lvs.json}` |
| 5 Full corner verification | met | 18 `sky130_fd_sc_hd` corners, binding corner `ss_n40C_1v28` |
| 6 Monte Carlo evidence | not applicable | `signoff/item-6-not-applicable.json` |
| 7 Post-layout verification | met (#360) | SDF-annotated `logic_tile` cocotb suite on the as-built netlist, record `20261121-183351-787c7ca` (#358, #359); partial annotation, BEL-level scope only, see [`signoff/README.md`](signoff/README.md) |
| 8 Characterization report | met | [`measurements/characterization-summary.md`](measurements/characterization-summary.md) |
| 11 Power delivery (structural) | met | `layout/logic_tile.erc.json` |

Framework gaps: G1 largely closed (FABulous 2.2.0 pinned, nextpnr accepts the
model). G2 to G4 are closed for the BEL-only tile and *experimental only* for
the composed tile with the stand-in switch matrix (`layout/experimental/`,
`measurements/timing-characterization-experimental/`). G5 and G6 are open for
the ratified fabric.

Landed since the previous edition of this file (2026-11-14):

- **The three "Now" items closed.** #250 isolated the port-sourced
  `INTERCONNECT` rejection (record `20261114-sdf-port-interconnect-564db73`),
  #251 brought the status text current, and #252 measured a re-layout under
  the pinned `klayout-tools==0.8.0`: DRC, LVS and ERC clean, setup/hold-clean
  at all 18 corners, binding corner unchanged, SPEF WNS 15.2145 → 15.0971 ns
  (record
  [`20261114-043307-515714f`](measurements/layout-reproducibility/records/20261114-043307-515714f.md),
  an observation; nothing under `layout/` changed).
- **A one-command RTL-to-simulated-blink demo** on the experimental
  single-tile harness (`./flow/blinky.sh`, #324), and **a routed cross-tile
  replay on an experimental 2×2 LOGIC4 fabric** (#355; 96/96 golden-stream
  checks, ledger [`sim/fabric_bitstream_results.txt`](sim/fabric_bitstream_results.txt)).
  Both use the stand-in switch matrix and carry no timing or layout claim.
  A generated cost-per-LUT4 estimate from the experimental composed tile
  landed too ([`measurements/cost-per-lut.md`](measurements/cost-per-lut.md), #323).
- **The composed-tile binding path is identified** (#117, record
  [`20261208-120000-4f6881d`](measurements/timing-characterization-experimental/records/20261208-120000-4f6881d.md)):
  a `cfg`-input path at 15 of 18 corners; with the 158 `cfg` bits excluded a
  track-input to track-output datapath binds at every corner.
- **ADR-0007** records that a small standalone-FPGA configuration is out of
  scope for now (#325; Proposed).
- **Upstream SDF release check.** klayout-tools#5002 closed on December 6
  after klt 0.10.0 passed all three tests at zero delay and with typical SDF
  on the routed gf180-tmds-tx design.
  [Upstream release results](https://github.com/2AMLogic/klayout-tools/issues/5002#issuecomment-7453129181)

What is still not true:

- **The committed layout does not reproduce under the current toolchain.**
  The committed geometry is from klt 0.5.0; a regeneration differs physically
  (records under `measurements/layout-reproducibility/records/`). The #252
  record shows a re-layout would be clean, but no decision adopts it.
- **Item 7's evidence is BEL-level and partially annotated.** All 215 cell
  arcs and 63 of 179 interconnects apply; Icarus does not model the SDF timing
  checks, so no setup/hold claim rests on it. Bitstream-level post-layout
  verification is still missing for this tile. The separate `flow/sdf-resim.sh`
  run still needs a reproducible layout (#162).
- **The ratified fabric has never been assembled or verified.** Every
  bitstream-level result is on the stand-in matrix.

## Now

Nothing is drawable. All six open issues carry `loom:blocked`, and one of them
(#3) is an auto-maintained digest, not a work item. The work that would move
the project sits behind the decisions under "Blocked and waiting" and the
questions at the end of this file.

## Next (each is filed and held)

- **BEL-pin to track-output delay through the stand-in matrix** (#117). The
  query is staged and gated on a nominal pilot (#461). What remains is the
  live 18-corner run, one append-only record under
  `measurements/timing-characterization-experimental/records/` and the
  experimental README update. Held for placement on a host that can submit
  the run (see the issue).
- **Raw LVS reference netlists** (#216, PR #217). Done when both the as-built
  and routed LVS checks pass on unsanitized reference netlists and
  `flow/lvs_sanitize_verilog.py` is removed. Both recorded upstream blockers
  are closed; PR #217 conflicts with `main` and waits on a human decision
  (rebase and re-run, or release the hold). #254 (remove the stranded
  `def-unescape` CLI mode) is parked behind #216.
- **Bound `flow/sdf-resim.sh` with `SIM_TIMEOUT_SECONDS`** (#162). Done per the
  issue's acceptance list. Unblocked once the layout decision gives the script
  a geometry it can reproduce.

## Later (each waits on the decision it names)

- **Ratified composed tile (G2 to G4).** Waits on the switch-matrix topology
  in ADR-0004; the composed-tile layout and timing stay experimental until it
  is ruled on.
- **Physical routing pitch (G3 item a).** The observed pitch in
  `layout/README.md` is an input; no decision record commits the spec to one.
- **Bitstream verification of the ratified fabric, including inter-tile
  routing on the demonstration grid (G5).** Depends on ADR-0004 and ADR-0005.
  The experimental 2×2 replay (#355) is the harness to carry over.
- **Bitstream format document for the ratified fabric (G6).** Follows G5;
  the harness format is in `design/bitstream-format.md`.
- **Characterized BEL timing model, propagated-clock and bisected-Fmax
  analysis (G4).** Waits on the layout of record.

## Blocked and waiting

- **Layout of record: re-layout and re-stamp, or freeze.** No issue is filed
  for it. The ratified timing row in `spec/tile-spec.md` quotes a figure from
  the committed geometry (ADR-0003), so a re-layout ends in a re-ratification.
  Gates #162 and the G4 items above.
- **Scope of #213.** The BEL-level run met T1 item 7 (#359, #360). The issue
  also asked for the same bitstream-level tests at zero delay and with SDF.
  A human or Curator must decide whether to close the issue as delivered
  or keep it open with a narrower scope.
  [Triage note on #213](https://github.com/2AMLogic/sky130-fpga/issues/213#issuecomment-7682367185)
- **ADR-0004, ADR-0005, ADR-0006 and ADR-0007** are Proposed, pending operator
  ratification. ADR-0004 gates everything about the ratified fabric.
- **PR #217** (see #216 above) and **PR #63** (dependency update policy, open
  with no review label). PR #446 is a demonstration marked do-not-merge.

## Not planned

- A production-size FPGA, more tile types, a carry chain in v1, or wider
  routing: fabric growth before the tile is verified is declined
  ([`CLAUDE.md`](CLAUDE.md), [`README.md`](README.md)).
- A small standalone-FPGA configuration: out of scope for now
  ([ADR-0007](spec/decisions/0007-standalone-fpga-configuration.md), Proposed),
  which lists what it waits on.
- Relaxing the ratified spec to make a result pass ([`CLAUDE.md`](CLAUDE.md)).

## Open direction questions

1. Layout of record: regenerate the tile with the current pinned toolchain and
   re-stamp every dependent report, pin and the ratified timing row, or keep
   the klt-0.5.0 geometry as frozen evidence? The #252 record is the input.
2. ADR-0004 to ADR-0007 are all still Proposed. Which of them are ratified,
   and in particular which switch-matrix topology is the fabric's (ADR-0004)?
3. With T1 graded and every open issue blocked, is the next goal the ratified
   demonstration fabric (G5, G6), or does the canary rest at the verified
   tile until the two decisions above are made?
4. PR #217: rebase it and re-run the raw-netlist LVS checks now that both
   upstream blockers are closed, or release the hold and close #216?
5. The README's maturity ladder ends in "shuttle seat → measured silicon".
   Nothing in the repository says whether this canary seeks one. Is it in
   scope, and what would have to be true first?
