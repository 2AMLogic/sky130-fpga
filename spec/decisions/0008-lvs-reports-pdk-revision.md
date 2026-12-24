# ADR-0008: The two LVS reports pin open_pdks `f6eeac7d`

- **Status**: Accepted. Operator ruling (@rjwalters, 2026-12-23,
  `/fleet:decide` round `20261223-r49`, question `r49-q56`, option `a`), given
  on PR #217. **No spec file is edited.** This is not a merge release.
- **Date**: 2026-12-24
- **Decided by**: operator; recorded by Doctor (PR #217)
- **Related**: #216, PR #217, `flow/tool_versions.sh`
  (`RECORDED_PDK_VERSION`), `flow/audit_evidence.py` (`ALLOWED_PDK_DRIFT`),
  klayout-tools#1371

## Question

#216 removes the escaped-identifier rename from both LVS flows, so
`layout/logic_tile.lvs.json` and
`layout/experimental/logic_tile_routed.lvs.json` must be regenerated from raw
reference netlists. The repository records `open_pdks c6d73a35`. When the
question was put, the Doctor pass that raised it found only
`open_pdks f6eeac7d` on its worker.

## Decision

Those two reports, and no others, pin `open_pdks f6eeac7d`, admitted by two
entries in `ALLOWED_PDK_DRIFT`. `RECORDED_PDK_VERSION` is unchanged. If the
as-built check had failed with a raw netlist, the matter would have returned
to the operator.

## What was run

- klt `0.8.0` with `klayout` `0.30.12`; OpenROAD `26Q3-1510-g6cb3f2b704`.
- As-built: `./flow/lvs.sh --update-report`. Routed: `flow/routed_checks.sh`.
- Both: `status: match`, `power_connectivity.status: match`, `error_count: 0`.
- As before (issue #69), the as-built check is a cross-run compare: the
  committed GDS against a reference netlist from a fresh `flow/layout.sh` run,
  which does not reproduce the committed layout byte for byte.
- From the routed run only the LVS report was committed. The DRC, ERC and
  pitch reports keep their previous files; the new check-record says so.

## A finding the ruling did not have

The host that ran the regeneration (`loom-crew-5`) does hold the recorded
`c6d73a35` install under `~/.volare`. Both flows were repeated on it in check
mode, writing nothing committed. Each LVS report differed from its committed
`f6eeac7d` counterpart only in the `provenance.pdk` block (version, source
paths and compatibility annotation). So the two reports can be re-stamped on
the recorded revision, and the two allowances removed, if the operator prefers
that to this decision.
