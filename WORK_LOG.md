# Work Log

Chronological record of merged pull requests and closed issues, maintained by the Loom Guide role. Newest entries appear first.

## Archives

- [2026-09](work_log/WORK_LOG_2026-09.md)

## Entries

### 2026-12-07

- **PR #456**: ci(gate-sim): retry the pinned ciel PDK fetch on a transient download failure
- **PR #455**: sim: share the wiring-manifest reader across the four diagnostic benches
- **PR #454**: refactor(flow): share the pinned SKY130 model-pair hash check via tool_versions.sh
- **PR #449**: refactor(flow): share the guard-block replay setup between the stale-base-gate legs
- **PR #452**: ci(fabulous-nextpnr): check nextpnr.log through bitstream.sh instead of a standalone step
- **Issue #453** (closed): test flake: gate-sim's uncached, un-retried ciel PDK fetch fails the lane on a network read timeout
- **Issue #441** (closed): Share read_wiring across the four diagnostic benches: one manifest grammar, four hand-copied readers (revisits the #268/#384 boundary)
- **Issue #450** (closed): Share the pinned SKY130 model hash check between the SDF verification drivers
- **Issue #447** (closed): Share the guard-block extraction and replay setup between legs 2 and 3 of flow/test_stale_base_gate.sh: cc1b9d4 had to widen the same awk needle twice
- **Issue #448** (closed): Remove the standalone nextpnr step from FABulous CI
- **Issue #442** (closed): Replace gate-sim.yml's 37-entry hand-kept pull_request path list with the directory form flow-evidence.yml uses: six loaded files are not triggers and #243/#388/#427 skipped the lane
- **Issue #443** (closed): Share resolve_icarus13() between flow/sdf-resim.sh and sim/sdf_port_interconnect/run.sh: one contract, two hand-copied bodies already diverged, one tested
- **Issue #439** (closed): Remove the four ALLOWED_INPUT_DRIFT entries keyed on superseded records: the audit never reads them
- **Issue #428** (closed): Remove the redundant host Icarus prerequisite from the blinky quick start and FABulous CI
- **PR #445**: ci(gate-sim): trigger on directory roots instead of a hand-kept path list
- **PR #444**: refactor(flow): share resolve_icarus13() via tool_versions.sh
- **PR #440**: refactor(audit): drop drift allowances for superseded records
- **PR #437**: fix: use the bundled Icarus for blinky and FABulous CI

### 2026-12-04

- **PR #435**: Install Repo Skills 0.27.8

### 2026-12-03

- **PR #433**: refactor(flow): share LUT-basis coverage and step-5 replay helpers
- **PR #432**: refactor(flow): share FABulous synthesis and bitstream checks
- **Issue #426** (closed): Consolidate LUT-basis coverage check and step-5 replay scaffolding into flow/route_diag_helpers.sh and flow/generated_tile_replay.sh
- **Issue #429** (closed): Share open-flow synthesis, snapshot, and bit_gen cross-check helpers across nextpnr.sh, bitstream.sh, and blinky.sh
- **PR #430**: refactor(flow): hoist the shared --target/--update report lifecycle of drc.sh and erc.sh into report_check.sh
- **PR #427**: refactor(flow): share single-pass LUT4 assignment enumeration
- **PR #422**: docs: condense lvs.sh header, fix the LVS extract pattern in the guides
- **Issue #424** (closed): Consolidate shared --target/--update GDS report lifecycle of flow/drc.sh and flow/erc.sh into flow/report_check.sh
- **Issue #423** (closed): Simplify LUT4 assignment enumeration in the pin-equivalence checks
- **Issue #418** (closed): Consolidate the LVS driver instructions and correct the documented filler-cell pattern
- **PR #421**: fix(flow): share FABulous setup and create bitstream prerequisite logs on fresh builds
- **PR #420**: refactor(signoff): build each summary citation with one link() call
- **PR #417**: docs: mark sdf_sanitize_names.py retired, superseded by klt v0.8.0
- **Issue #419** (closed): Share FABulous venv bootstrap and bitstream.sh prerequisite runner in flow/install_oss_cad_suite.sh
- **Issue #416** (closed): Build characterization report links from one path at each call site
- **Issue #393** (closed): Remove flow/sdf_sanitize_names.py: unwired workaround superseded by klt v0.8.0

### 2026-11-30

- **Issue #406** (closed): Guide WORK_PLAN docs PRs can never satisfy the Judge #15220 fast-path receipt: no renderer or receipt tooling exists in this repo
- **PR #410**: refactor(flow): adopt shared replay checks in tile-replay scripts
- **Issue #409** (closed): Adopt shared gate_sim_verdict.sh and route_diag_helpers.sh checks in flow/generated_tile_replay.sh and flow/gate-sim-routed.sh

### 2026-11-29

- **PR #403**: refactor(flow): share the cfg cross-check, corpus-index checks and gate compile across the bitstream replay drivers
- **Issue #401** (closed): Share bitstream cfg-readback, verdict, and corpus-index checks in flow/gate_sim_verdict.sh across the four shell replay drivers

### 2026-11-28

- **PR #405**: docs(flow): fix inverted swap index comment, drop RD_TB reference
- **PR #402**: refactor(flow): key tile-replay route drivers by suite, share helpers
- **Issue #404** (closed): Fix two stale comments in the tile-replay route-diagnostic helpers (inverted mux index convention, retired RD_TB cross-reference)
- **Issue #399** (closed): Simplify flow/generated_tile_replay.sh after #260: retire the 12 callback adapters, fold route-suite setup, and share rtl_compile/gen_compile

### 2026-11-26

- **Issue #65** (closed): README: embed the fleet burndown chart (one line)

### 2026-11-24

- **PR #394**: docs: document route_diag_helpers.sh and route-coverage contract
- **Issue #392** (closed): flow/README.md and sim/README.md still describe the route-diagnostic coverage as manifest-derived, and omit flow/route_diag_helpers.sh

### 2026-11-23

- **PR #391**: refactor(flow): share one run/readback/coverage check across the diagnostic replays
- **PR #373**: refactor: extract shared frame_records() reader for adapter and decoder
- **Issue #363** (closed): Share frame-stream validation between the ConfigMem adapter and Python decoder
- **Issue #260** (closed): Deduplicate the per-suite replay helpers in flow/generated_tile_replay.sh against gate_route_diag.sh's rd_* set
- **Issue #364** (closed): Remove the redundant GDS timestamp rewrite from both layout flows
- **Issue #384** (closed): Share the tile DUT hookup and diagnostic case-loader boilerplate across the five bitstream testbenches
- **PR #389**: sim: share the tile DUT hookup across the five bitstream testbenches
- **Issue #386** (closed): Deduplicate harness setup, per-seed trial execution, and dead locals across flow/corpus_run.py and flow/pin_experiment.py
- **PR #388**: refactor(flow): share harness setup and per-seed trial pipeline across corpus_run and pin_experiment

### 2026-11-22

- **Issue #367** (closed): Update the README verification row for the experimental 2×2 bitstream replay
- **PR #369**: docs: cover the 2x2 fabric replay in the README verification row
- **Issue #382** (closed): No committed test distinguishes the SDF-annotated logic_tile run from its zero-delay twin
- **PR #387**: test: add an SDF settle-time probe and gate to the tile harness
- **Issue #379** (closed): Pinned evidence docs lag the item-7 grade: characterization-summary.md still says item 7 is not met, claim-traceability.md has no row for it
- **PR #385**: measurements: bring the characterization summary current with the item-7 grade
- **Issue #380** (closed): Document flow/tile-functional-verification.sh and sim/cocotb/test_logic_tile.py in flow/README.md and sim/README.md
- **PR #383**: docs: map tile-functional-verification and remaining flow helpers in READMEs
- **Issue #357** (closed): T1 item 7 on the committed geometry: as-built netlist from the committed DEF + committed SDF through klt functional-verification options.sdf (no place-and-route re-run)
- **Issue #360** (closed): Reconcile the committed-geometry item-7 result with the pinned T1 grade
- **PR #381**: signoff: cite the SDF-annotated logic_tile suite for item 7 and grade the block T1
- **Issue #377** (closed): .gitignore: add .loom/account-ranking.codex (daemon state dirties the main checkout)
- **PR #378**: fix: ignore Loom daemon account-ranking.codex ranking state
- **Issue #370** (closed): Share signoff target validation and reject empty layout paths
- **PR #372**: flow: share --target validation across signoff drivers, reject empty operands
- **Issue #375** (closed): Share sky130_fd_sc_hd Verilog cell-model resolution in flow/pdk_root.sh and fix drifted fallbacks
- **PR #376**: refactor: share sky130_fd_sc_hd cell-model resolution in flow/pdk_root.sh
- **Issue #359** (closed): Measure the four tile checks on the as-built netlist at zero delay and with SDF
- **PR #374**: sim: pair the four tile checks at zero delay and under the committed SDF
- **Issue #366** (closed): Nine workflow step names are truncated by unquoted YAML '#' in issue references
- **PR #371**: fix: single-quote nine workflow step names so YAML '#' stops truncating them

### 2026-11-21

- **Issue #358** (closed): Recover the logical tile netlist from its routed DEF and verify it against GDS
- **PR #365**: Generate the logic_tile Verilog reference from the routed DEF
- **Issue #355** (closed): Multi-tile support in flow/fasm_to_bitstream.py and an experimental fabric-level bitstream bench (N LOGIC4 tiles, 2x2 first)
- **PR #361**: feat: assemble multi-tile LOGIC4 streams and replay a routed 2x2 fabric

### 2026-11-19

- **Issue #350** (closed): Share the pinned OSS CAD Suite setup across blinky, nextpnr and CI
- **PR #352**: flow: share the pinned OSS CAD Suite install across nextpnr, blinky and CI
- **Issue #342** (closed): Verify when a surviving routing-select flip in +mutate is structurally redundant
- **PR #348**: Classify provably-redundant routing-select flips in the +mutate sweep
- **Issue #347** (closed): ConfigMem equivalence bench truncates map and vector paths longer than 128 bytes
- **PR #349**: fix: widen ConfigMem bench plusarg path regs to 4096 bytes
- **Issue #338** (closed): Share the bitstream frame parser with the corpus testbench
- **PR #345**: sim: share the frame-stream parser with the corpus testbench
- **PR #343**: docs: link the blinky divider demo from the nextpnr examples
- **Issue #341** (closed): design/README.md: record the #324 blinky nextpnr fixture alongside top.v / top_io.v / top_reg.v
- **PR #337**: feat: one-command blinky demo (RTL -> bitstream -> simulated blink)
- **Issue #324** (closed): A timed blinky from a clean checkout with the open flow
- **PR #340**: fix: drop dangling " at " from zero-match g_slice diagnostic
- **Issue #339** (closed): cost-per-LUT generator: the zero-header g_slice diagnostic ends in a dangling "at "
- **PR #336**: fix: require exactly one g_slice loop header in the cost-per-LUT divisor
- **Issue #335** (closed): collect_lut_count() still takes the first g_slice loop when the label is duplicated in a nested generate scope
- **PR #334**: fix: scope the LUT divisor to g_slice and check measurement notes in CI
- **Issue #331** (closed): Harden the cost-per-LUT divisor parse and wire generator --check into CI
- **PR #332**: docs(spec): mark ADR-0007 index entry as proposed
- **Issue #330** (closed): docs: ADR-0007's index entry reads as settled though the record is Proposed
- **PR #329**: docs: index proposed decision records ADR-0004 through ADR-0006
- **Issue #328** (closed): docs: backfill ADR-0004..0006 in spec/README.md decision index
- **PR #327**: docs: publish generated cost-per-LUT4 estimate from committed tile layout
- **Issue #323** (closed): Publish a cost-per-LUT estimate for the fabric
- **PR #326**: docs: record ADR-0007, standalone-FPGA configuration out of scope for now
- **Issue #325** (closed): Spec question: a small standalone-FPGA configuration

### 2026-11-17

- **PR #300**: docs: name .vh bench includes and cocotb request fixture in item-9 inventory row
- **Issue #299** (closed): signoff/README.md's item-9 row omits three inventoried members (two .vh includes + fv_request.json)
- **PR #317**: fix: make the signoff guard's conflict-diagnosis python block non-fatal so the remedy line survives
- **Issue #312** (closed): signoff guard: make the conflict-diagnosis python block non-fatal so the remedy line always survives

### 2026-11-16

- **PR #315**: fix: shape_contract admits indented/local sha256_of assignments, rejects compound lines
- **Issue #309** (closed): flow/test_report_check.sh: shape_contract regex is line-anchored — indented assignments false-positive, compound lines false-negative
- **PR #311**: fix: guard conflict diagnosis survives a conflict inside an inventory JSON
- **PR #308**: test: make the sha256_of argument-position guard per-statement and cross-driver
- **Issue #307** (closed): signoff stale-base guard: conflict diagnosis dies when the conflicting file is itself an inventory JSON
- **Issue #303** (closed): flow/test_report_check.sh: argument_contract only guards the first sha256_of site (erc re-drift passes 8/8)
- **PR #306**: ci(signoff): gate PR runs against the live main tip (base-freshness guard, #304)
- **PR #305**: fix(signoff): emit directory-relative link targets in the characterization summary
- **PR #301**: fix: hoist routed_checks.sh sha256_of calls to assignment position
- **PR #298**: signoff: pin the sim/sdf_port_interconnect harness into item 9's attestation
- **PR #297**: ci: run the hermetic PDK gate regression in flow-evidence; fix mislabelled check
- **Issue #304** (closed): 45a1c3e re-attested item 10, but test_pdk_gate.sh is an item-9 attestation member (main signoff CI red)
- **Issue #296** (closed): flow/routed_checks.sh: a failed sha256_of in argument position is still silent (3 call sites)
- **Issue #294** (closed): sim/sdf_port_interconnect/ is absent from item 9's attestation inventory, which claims to cover every committed harness
- **Issue #293** (closed): test_pdk_gate.sh is run by no CI lane, and its "half-matching" check does not half-match
- **Issue #288** (closed): Generated characterization-summary.md's relative links do not resolve on the forge (17 of 18 targets)

### 2026-11-15

- **PR #279**: refactor(flow): single-source sha256 hash, --update parse and klt guard into report_check.sh
- **PR #278**: sim: deduplicate the frame-programming bitstream loader into one shared include
- **PR #275**: feat: add read-only --target <dir> to the signoff harnesses
- **Issue #268** (closed): Deduplicate the frame-programming bitstream loader: 101 identical lines copied across four sim/tb_*.v diagnostic benches
- **Issue #265** (closed): Hoist three hand-copied fragments out of the flow/*.sh drivers (7x sha256, 4x arg parse, 4x klt guard)
- **Issue #259** (closed): Signoff harnesses cannot measure a layout outside layout/, so every observation record re-implements their klt requests
- **PR #292**: fix: re-hash attestation.checks member hashes in verify-pins.sh
- **PR #289**: ci(gate-sim): run sdf_port_interconnect record guard on a shared model-hash gate
- **PR #287**: docs(signoff): re-attest item 8 with klayout-tools#2897 stated as closed
- **PR #274**: refactor: take route_diag_negative stream scaffolding from _stream_gen
- **PR #273**: refactor(sim): route every python-unittest suite in run.sh through one helper
- **Issue #286** (closed): verify-pins.sh never re-checks items 9/10's per-member hashes: a LICENSE or README drift passes clean
- **Issue #270** (closed): Collapse the seven hand-expanded python-unittest blocks in sim/run.sh into the helper form the file already uses
- **Issue #269** (closed): CI does not run sim/sdf_port_interconnect/run.sh: pinned-PDK gate vs gate-sim.yml's byte-identical revision
- **Issue #267** (closed): Remove duplicated stream scaffolding in flow/route_diag_negative.py: flow/_stream_gen.py already provides it
- **Issue #262** (closed): Pinned characterization-summary.md still names klayout-tools#2897 as the open gap; correcting it needs an item-8 signoff re-attestation
- **PR #290**: fix: correct false "same request bytes" drift clause and give synth_request.py the exec bit
- **PR #285**: fix(signoff): hash every multi-input envelope member in verify-pins.sh
- **PR #277**: refactor(flow): single-source the klt synthesize request and .klt artifact resolver
- **PR #272**: refactor(flow): share one driver across the three route diagnostics
- **Issue #283** (closed): flow/audit_evidence.py: one #261 drift entry claims "Same request bytes to klt", which is false (and give flow/synth_request.py the exec bit its siblings have)
- **Issue #281** (closed): verify-pins.sh checks only one member of item 1's new multi-input set: a design/rtl/*.v drift passes clean
- **Issue #261** (closed): Single-source the klt synthesize request and the .klt artifact resolver: three copies of each across layout.sh, sdf-resim.sh and layout_routed.sh
- **Issue #255** (closed): Factor the three near-identical route-diagnostic blocks in flow/generated_tile_replay.sh
- **PR #280**: signoff: regrade tier report under pinned klayout-tools 0.9.1 (-75% report size, verdicts unchanged)
- **PR #266**: sim: isolate the SDF INTERCONNECT rejection as a per-net fanout cap
- **Issue #256** (closed): Regenerate signoff/tier-report.json with the current klt: 183 KB of it is the pre-#4286 ungated coverage echo
- **Issue #250** (closed): Isolate why 28 port-sourced INTERCONNECT entries are not applied in the SDF-annotated run (minimal reproducer, no place-and-route)

### 2026-11-14

- **PR #271**: chore: drop the loom-workspace package.json scaffolding stub
- **PR #263**: docs: record klayout-tools#2897 as closed and name the two live item-7 blockers
- **Issue #264** (closed): Remove the root package.json: a Loom scaffolding stub whose five scripts are four exit-0 no-ops
- **Issue #251** (closed): Status text still names klayout-tools#2897 as the open blocker for T1 item 7; it closed
- **PR #257**: docs(flow): record why the klt erc coverage enumeration stays in full
- **PR #249**: docs: roadmap as of 2026-11-13
- **PR #258**: docs: record DRC/LVS/ERC/18-corner STA on the klt-0.8.0 regenerated layout
- **Issue #253** (closed): Summarize the klt erc coverage cross-product: 317 KB of the committed ERC evidence is derivable from gate_count
- **Issue #252** (closed): Measure the regenerated layout under pinned klayout-tools==0.8.0: DRC, LVS, ERC and 18-corner STA as a decision-input record
- **Issue #82** (closed): Auditor Capability Request: Python 3 for local evidence validation

### 2026-11-07

- **PR #246**: docs: record physical drift of flow/layout.sh vs committed layout
- **Issue #245** (closed): Diff flow/layout.sh output under the current klt against the committed klt-0.5.0 layout

### 2026-11-06

- **PR #243**: refactor(flow): use shared load_module for remaining module loaders
- **Issue #230** (closed): Finish #225: route the 8 remaining hand-rolled spec_from_file_location loaders through flow/_modload.py

### 2026-10-28

- **PR #237**: build: attest T1 items 1, 9 and 10 with klt --attest inventories and CI drift checks
- **Issue #236** (closed): T1 grading: attest items 1, 9 and 10 with klt signoff --attest inventories (each binding covers one file today)

### 2026-10-27

- **PR #235**: refactor: share stream-generator scaffolding in flow/_stream_gen.py
- **Issue #234** (closed): Consolidate duplicated scaffolding across the four flow/ stream generators
- **PR #233**: build: re-stamp LVS/STA evidence under klt 0.8.0, cite functional-verification for T1 item 5
- **Issue #228** (closed): Reconcile committed evidence with klt 0.8.0 (item 5 functional-verification, LVS anchor_top_level_pins)
- **PR #229**: build: pin signoff grader to klayout-tools 0.8.0 and regenerate tier report
- **Issue #227** (closed): Bump klayout-tools pin 0.5.0, 0.7.0, 7755612adb51 → 0.8.0
- **PR #226**: refactor: share one load_module helper across flow scripts and tests
- **Issue #225** (closed): Dedupe 14 copies of the _load() module-loader helper in flow/
- **PR #222**: docs(sim): document generated inputs and cold-clone runnability of benches
- **Issue #221** (closed): Stamped benches cannot run from a cold clone: case lists, streams and generated RTL are not in the stamp

### 2026-10-17

- **PR #215**: feat: add paired netlist/SDF identifier sanitizer and item 7 retry record
- **PR #214**: feat(signoff): record item 6 as not_applicable and bump klt grader pin
- **Issue #212** (closed): T1 item 6: record the not_applicable outcome (klayout-tools#2865) instead of leaving the item uncited

### 2026-10-14

- **PR #208**: refactor: drop unused env_unused parameter from _value
- **Issue #206** (closed): Consolidate 13 duplicated _load() importers in flow/ and drop dead param

### 2026-10-13

- **PR #132**: ci: reproduce routability-corpus fixtures with flow/corpus.sh (#129)
- **Issue #129** (closed): CI: reproduce the routability-corpus fixtures with flow/corpus.sh on pull requests
- **PR #205**: fix(corpus_run): children of sh() die with the runner (#204)
- **Issue #204** (closed): corpus_run: vvp/nextpnr outlive a dead runner — orphaned CPU-hours on a dispatch worker

### 2026-10-10

- **PR #201**: verification: validate ConfigMem map and transaction input before functional verdicts (#200)
- **Issue #200** (closed): Verification: validate ConfigMem transaction and map inputs before functional verdicts
- **PR #198**: Verification: require completed functional summaries for ConfigMem mutation kills
- **PR #199**: G5: verify ConfigMem latch transparency while FrameStrobe is asserted
- **Issue #196** (closed): Verification: require completed functional summaries for ConfigMem mutation kills
- **Issue #195** (closed): G5: verify ConfigMem latch transparency while FrameStrobe remains asserted
- **PR #194**: docs(flow): document gate-sim scripts and add script-to-evidence index
- **PR #191**: G5: verify generated tile clock and frame forwarding ports (#188)
- **PR #192**: Gate verification: replay route diagnostics on the synthesized tile (#189)
- **PR #190**: feat(flow): enforce append-only on sim/ evidence ledgers at PR time (#183)
- **PR #187**: feat(sim): boundary output-track source diagnostic through frame programming (#180)
- **PR #186**: feat(flow): strict ConfigMem frame adapter validation (#169)
- **PR #185**: feat(sim): control-jump directional route diagnostic through frame programming (#181)
- **Issue #193** (closed): flow/README: document gate-sim scripts and add a script-to-evidence index
- **Issue #188** (closed): G5: verify generated tile clock and frame forwarding ports
- **Issue #189** (closed): Gate verification: replay directional and control route diagnostics on the synthesized tile
- **Issue #183** (closed): Evidence: enforce append-only on sim/*results.txt ledgers at PR time
- **Issue #180** (closed): G5: verify every boundary output-track source through generated-tile frame programming
- **Issue #169** (closed): Verification: reject malformed streams in the ConfigMem frame adapter
- **Issue #181** (closed): G5: verify every directional reset and enable source through generated-tile frame programming
- **Issue #168** (closed): Guard telemetry: retain worktree-write-confinement check
- **PR #182**: Pin-index experiment: registered regcasc case with one-register transition equivalence (#160)
- **PR #179**: feat(sim): LUT-input directional route diagnostic through frame programming (#176)
- **PR #178**: Gate verification: replay the LUT-address basis against the synthesized composed tile
- **PR #175**: G5: LUT basis diagnostic, every truth-table address on every BEL through the generated tile (#172)
- **PR #174**: ci: select generated-tile differential replay on its RTL and helper dependencies
- **PR #171**: ci: trigger harness-format drift check on document and fixture changes
- **PR #167**: fix(sim): distinguish RTL mutation kills from simulator infrastructure failures
- **PR #166**: spec: draft ADR-0006 (Proposed) for mapper-side LUT pin-assignment policy
- **Issue #160** (closed): Routability: test whether the LUT pin-index confounder also explains the regcasc seed-2 non-convergence
- **Issue #176** (closed): G5: cover every LUT-input directional route through generated-tile frame programming
- **Issue #177** (closed): Gate verification: replay the LUT-address basis against the synthesized composed tile
- **Issue #163** (closed): Guard telemetry: retain stash-scope:create-redirect check
- **Issue #172** (closed): G5: prove all LUT truth-table addresses on every BEL through generated-tile frame replay
- **Issue #173** (closed): CI: select generated-tile differential replay for its RTL and runtime dependencies
- **Issue #170** (closed): CI: trigger harness-format drift checks on document and fixture changes
- **Issue #164** (closed): Verification: distinguish RTL mutation kills from simulator infrastructure failures
- **Issue #161** (closed): Spec: draft ADR-0006 (Proposed) for mapper-side LUT pin-assignment policy
- **PR #159**: Bound simulator processes; timeouts are infrastructure failures (#157)
- **PR #158**: G5: exercise registered control wiring on every generated-tile BEL (#156)
- **PR #155**: G5: replay committed streams through the integrated FABulous-generated tile
- **Issue #157** (closed): Verification: bound simulator processes and reject timeouts as infrastructure failures
- **Issue #156** (closed): G5: exercise registered control wiring on every generated-tile BEL
- **Issue #140** (closed): G5: replay committed streams through the integrated FABulous-generated tile

### 2026-10-09

- **Issue #148** (closed): Guard telemetry: retain unresolved worktree write confinement check

- **PR #151**: Evidence audit: validate supersession graphs before exempting stale hashes
- **PR #152**: fix(flow): audit nested layout reports for PDK provenance (#149)
- **PR #147**: Replay distinct-pin fan4 fixtures in RTL and gate suites (#145)
- **PR #146**: Gate-sim negative controls: require completed functional rejection (#141)
- **PR #142**: Routability: opt-in LUT pin-index experiment for fan4 (#137)
- **Issue #150** (closed): Evidence audit: validate supersession graphs before exempting stale hashes
- **Issue #149** (closed): Evidence audit: include nested experimental layout reports
- **Issue #145** (closed): G5: preserve successful pin-aligned fan4 streams for RTL and gate replay
- **Issue #144** (closed): Guard telemetry: retain raw-field body literal-at check
- **Issue #141** (closed): Verification: require completed functional rejection in gate bitstream negative controls
- **Issue #137** (closed): Routability: isolate LUT pin-index assignment in the single-tile fanout failure
- **PR #139**: G5: replay routability corpus against composed-tile gate netlist
- **PR #138**: G5: verify generated FABulous ConfigMem RTL against recorded configuration map
- **PR #134**: G6: generate as-built harness bitstream-format table with drift check
- **PR #133**: ci: run zero-delay gate-level re-sims on PRs (#130)
- **PR #128**: G5: bounded single-tile routability corpus to inform ADR-0004 (#115)
- **PR #127**: docs: single-source README status claims and add drift check (#125)
- **PR #126**: sim: RTL mutation check proving the testbenches can fail (#124)
- **Issue #135** (closed): G5: replay the routability corpus against the composed-tile gate netlist
- **Issue #136** (closed): G5: verify generated FABulous ConfigMem RTL against the recorded configuration map
- **Issue #131** (closed): G6: generate the as-built harness bitstream-format table from the config-bit map with a drift check
- **Issue #94** (closed): Guard telemetry: retain rm-scope-unresolved-var containment check
- **Issue #130** (closed): CI: run the zero-delay gate-level bitstream and routed re-sims on pull requests
- **Issue #115** (closed): G5: bounded single-tile routability corpus to inform ADR-0004
- **Issue #125** (closed): Docs: single-source README/framework-gaps status claims and add a drift check
- **Issue #124** (closed): Verification: RTL mutation check proving the sim/ testbenches can fail
- **PR #122**: docs: reconcile stale composed-tile status prose (#120)
- **PR #121**: feat(sim): gate-level bitstream-driven run on composed-tile netlist (#119)
- **PR #118**: feat(timing): experimental 18-corner STA of composed tile (G4, #113)
- **PR #116**: feat(sim): gate-level zero-delay re-sim of composed tile (#112)
- **PR #114**: feat(sim): experimental bitstream-driven single-LOGIC4 harness test (G5/G6, #74)
- **PR #111**: feat(layout): experimental DRC/LVS/ERC observations + routing pitch on composed tile (G3, #108)
- **PR #110**: ci: run flow/audit-evidence.sh on PRs (#109)
- **PR #107**: feat(layout): experimental composed-tile physical canary (G2, #102)
- **PR #106**: feat(lvs): re-enable LVS power connectivity under klt 0.7.0; T1 item 11 met (#69)
- **PR #105**: Guard generated switch-matrix RTL against drift in sim/run.sh
- **PR #104**: Verify switch-matrix RTL against FABulous; fix generator select order (#96)
- **PR #103**: docs(readme): G1 status reflects nextpnr result (#87) and Proposed ADR-0004/0005
- **PR #101**: ci: reproduce FABulous and nextpnr G1 logs on description/flow changes
- **Issue #120** (closed): Docs: reconcile composed-tile status with experimental physical and bitstream evidence
- **Issue #119** (closed): G5: run existing bitstream fixtures against the experimental composed-tile netlist
- **Issue #113** (closed): G4: multi-corner STA of the experimental composed tile (observation, separate from BEL-only row)
- **Issue #112** (closed): Gate-level zero-delay re-simulation of the experimental composed tile
- **Issue #109** (closed): CI: reproduce the klt flow check modes and flow/audit-evidence.sh on pull requests
- **Issue #108** (closed): G3: run DRC/LVS on the experimental composed-tile layout and record routing pitch
- **Issue #102** (closed): G2: produce a separate physical canary for the composed logic tile
- **Issue #99** (closed): Guard generated switch-matrix RTL against drift in sim/run.sh
- **Issue #98** (closed): README: G1 status still says nextpnr has not been run (stale since #87)
- **Issue #97** (closed): CI job to reproduce the FABulous and nextpnr G1 logs on flow/description changes
- **Issue #96** (closed): Verify the repo switch-matrix RTL against FABulous's generated switch matrix and config-bit order
- **Issue #74** (closed): G5/G6: bitstream-driven functional test and format doc for the single logic tile
- **Issue #69** (closed): T1 item 11: klayout-tools#2121 has landed — re-enable LVS power connectivity and reach power_connectivity "match"

- **PR #95**: ADR-0005: IO and constant handling for single-tile nextpnr flow (#92)
- **PR #93**: feat(rtl): composed LOGIC4 tile (BELs + switch matrix), RTL-only (#90)
- **PR #91**: G1: run pinned nextpnr on the generated LOGIC4 model (#87)
- **PR #89**: ci: run RTL testbench suite on pull requests
- **PR #88**: Generate LOGIC4 switch-matrix RTL and verify in sim/
- **PR #84**: spec: ADR-0004 for the five G1 tile-description discrepancies
- **PR #83**: docs: README and RTL headers no longer say G1 is open (#79)
- **PR #81**: feat(timing): cite a multi-corner klt sta envelope for T1 item 5 (#68)
- **Issue #92** (closed): Decision record: IO and constant-driver handling for the single-tile nextpnr bitstream flow
- **Issue #90** (closed): Compose the tile: instantiate the switch matrix with the BELs and verify the composed RTL in sim/
- **Issue #87** (closed): G1 follow-up: run nextpnr on the generated LOGIC4 model (startable subset of #74)
- **Issue #86** (closed): CI: run sim/run.sh testbenches on every PR and main push
- **Issue #85** (closed): CI: run the existing tile RTL regression suite on pull requests
- **Issue #79** (closed): Docs: README and RTL headers still say G1 is open after #73 closed it
- **Issue #78** (closed): Tile switch matrix: generate RTL from the FABulous description and verify it in sim/
- **Issue #77** (closed): spec: write decision record for the five G1 tile-description discrepancies (ADR-0004)
- **Issue #68** (closed): T1 item 5: re-run the 18-corner timing sweep under a klt sta that emits timing_status, and cite it

### 2026-10-08

- **PR #76**: feat(design): pin FABulous 2.2.0 and commit LOGIC4 tile description (G1)
- **PR #75**: docs(measurements): re-try SDF-annotated leg after klayout-tools#1890 closed; still BLOCKED (#72)
- **PR #71**: feat(signoff): bind T1 items 1, 2, 9, 10 to audited artifacts
- **Issue #73** (closed): G1: pin FABulous and commit a tile description for the logic tile
- **Issue #72** (closed): Re-run the SDF-annotated gate-level leg now that klayout-tools#1890 is closed
- **Issue #67** (closed): T1 items 1, 2, 9, 10: bind each to its audited artifact now that klayout-tools#2718 has landed

