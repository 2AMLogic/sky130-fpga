#!/usr/bin/env python3
"""flow/sta_path_identity.py

Issue #117 (G4, composed-tile half): identify the binding path of the
experimental composed-tile STA -- a quasi-static `cfg[...]` input, or a
datapath -- by timing the committed geometry at all 18 corners twice and
reading klt's worst-path identity in both runs:

  unexcluded   exactly what `flow/sta-sweep.sh --routed` times: every
               non-clock input, the 158 `cfg[...]` bits included, timed as if
               it toggled every cycle (`input_delay_ns: 0`)
  cfg-excluded the same request plus `constraints.false_path_from` naming all
               158 `cfg[...]` bits (klayout-tools#2968, first in klt v0.9.0)

Both also name the 16 `*_out` track outputs in `constraints.report_ports`,
so the two requests differ in exactly one field and any difference in the
numbers is the exclusion. `worst_setup_path` / `worst_hold_path` give the
binding path per corner; the per-output records give the track-input ->
track-output delay through the composed tile once `cfg` is gone.

Why a fleet-routed harness rather than a `sta-sweep.sh` option: `klt sta` is
OpenROAD, a fleet worker has no OpenROAD it may run, and the execution route
is the Spot batch fleet's heavy image (2am#6548). `sta-sweep.sh` needs a
local OpenROAD and is unchanged; this script is the three phases around the
fleet run, and `flow/sta_path_identity_job.py` is what the shard runs.

  stage       build the `repo-script` tarball and print the submit command:
              the name-sanitized committed DEF (the `def-sanitize-hier`
              rewrite sta-sweep.sh applies, via flow/sta_sanitize_names.py),
              the committed SPEF, the two requests, a pruned sky130A deck cut
              from the host's install, and the job script
  summarize    gate the two collected responses, trim them the way
              flow/sta_report_trim.py trims the envelope, and write the
              committed evidence under
              measurements/timing-characterization-experimental/path-identity/
  table       print the record's per-corner markdown table from summary.json

For the fixed BEL-to-track segment, `stage --bel-to-track` prints the Spot
submit command. The shard validates tt_025C_1v80 first and reuses its row.
Each collected build/sta/<corner>/ contains the raw OpenSTA JSON, annotation
report, engine log and result.json with the two arrivals in seconds.

The SPEF is the committed one, not a re-extraction: the parasitics are then
pinned by committed bytes and shared with the record this one answers
(records/20261009-120000-5d440b8.md), so the comparison between the two runs
-- and against that record -- varies in the exclusion and the toolchain only.

What is NOT claimed: everything measurements/timing-characterization-
experimental/README.md already disclaims (stand-in matrix, single tile, no
ratified row) still holds; the 20 ns period is a reference, and the delay
figures are `clock_period_ns - slack_ns` under the zero I/O-delay convention,
which is a boundary-constrained path delay, not a characterized BEL pin delay.

Usage:
    sta_path_identity.py stage [--out DIR] [--bel-to-track]
    sta_path_identity.py summarize --job-dir DIR [--out-dir DIR]
    sta_path_identity.py table [--summary FILE]

Exit status: stage 0 iff the tarball was written; summarize 0 iff both
responses pass the gate and the evidence was written, 1 on a gate failure
(nothing is written), 2 on usage.
"""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent

TOP_MODULE = "logic_tile_routed"
STD_CELL_LIBRARY = "sky130_fd_sc_hd"
PDK_VARIANT = "sky130A"
CLOCK_PORT = "clk"
CLOCK_PERIOD_NS = 20
LAYOUT_DIR = "layout/experimental"
TIMING_DIR = "measurements/timing-characterization-experimental"
EVIDENCE_DIR = f"{TIMING_DIR}/path-identity"
COMMITTED_ENVELOPE = f"{TIMING_DIR}/{TOP_MODULE}.sta.json"
DEF_NAME = f"{TOP_MODULE}.sanitized.def"
SPEF_NAME = f"{TOP_MODULE}.spef"
JOB_SCRIPT = "sta_path_identity_job.py"
RUNS = (
    ("unexcluded", "request-unexcluded.json"),
    ("cfg-excluded", "request-cfg-excluded.json"),
)
CFG_PREFIX = "cfg"
TRACK_IN_SUFFIX = "_in"
TRACK_OUT_SUFFIX = "_out"
DEFAULT_STAGE_DIR = SCRIPT_DIR / "build" / "sta_path_identity"
STAGE_MARKER = ".sta-path-identity-stage"
STAGE_MARKER_TEXT = "Written by flow/sta_path_identity.py stage.\n"

# The same 18-corner sky130_fd_sc_hd set flow/sta-sweep.sh sweeps (and the
# test asserts it against the committed envelope's corner list).
CORNERS = (
    "ff_100C_1v65", "ff_100C_1v95", "ff_n40C_1v56", "ff_n40C_1v65",
    "ff_n40C_1v76", "ff_n40C_1v95", "ff_n40C_1v95_ccsnoise",
    "tt_025C_1v80", "tt_100C_1v80",
    "ss_100C_1v40", "ss_100C_1v60", "ss_n40C_1v28", "ss_n40C_1v35",
    "ss_n40C_1v40", "ss_n40C_1v44", "ss_n40C_1v60", "ss_n40C_1v60_ccsnoise",
    "ss_n40C_1v76",
)

_BUS_BIT_RE = re.compile(r"^(?P<base>.*)\[(?P<index>\d+)\]$")


def sha256_of(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def unescape(token: str) -> str:
    return token.replace("\\", "")


def def_pins(def_text: str) -> dict:
    """Top-level port name -> DIRECTION, from the DEF's PINS section."""
    pins = {}
    in_pins = False
    record: list[str] = []

    def flush() -> None:
        if not record:
            return
        name = unescape(record[0].split()[1])
        direction = None
        for line in record:
            parts = line.split()
            for i in range(len(parts) - 2):
                if parts[i] == "+" and parts[i + 1] == "DIRECTION":
                    direction = parts[i + 2]
        if direction is None:
            raise ValueError(f"PINS record for {name} carries no DIRECTION")
        pins[name] = direction
        record.clear()

    for line in def_text.split("\n"):
        stripped = line.strip()
        if not in_pins:
            if stripped.startswith("PINS ") and stripped.endswith(";"):
                in_pins = True
            continue
        if stripped.startswith("END PINS"):
            break
        if stripped.startswith("- "):
            flush()
        if stripped:
            record.append(stripped)
    flush()
    return pins


def bus_bit(name: str, base: str) -> int:
    """The bit index of `base[N]`, or -1 when `name` is not such a bit."""
    match = _BUS_BIT_RE.match(name)
    if match and match.group("base") == base:
        return int(match.group("index"))
    return -1


def bus_bits(pins: dict, base: str, direction: str) -> list:
    """Every `base[N]` port of `direction`, in bit-index order."""
    found = [(bus_bit(name, base), name) for name, d in pins.items()
             if d == direction and bus_bit(name, base) >= 0]
    return [name for _, name in sorted(found)]


def exclusion_list(pins: dict) -> list:
    return bus_bits(pins, CFG_PREFIX, "INPUT")


def report_ports_list(pins: dict) -> list:
    """The output ports, grouped by base name then bit index (e_out[0..3],
    n_out[0..3], ...), which is also the module's port order."""
    found = []
    for name, direction in pins.items():
        if direction != "OUTPUT":
            continue
        match = _BUS_BIT_RE.match(name)
        base = match.group("base") if match else name
        found.append((base, bus_bit(name, base) if match else -1, name))
    return [name for _, _, name in sorted(found)]


def build_request(pins: dict, *, false_path_from=None) -> dict:
    constraints = {
        "clock_port": CLOCK_PORT,
        "clock_period_ns": CLOCK_PERIOD_NS,
        "input_delay_ns": 0,
        "output_delay_ns": 0,
        "report_ports": report_ports_list(pins),
    }
    if false_path_from is not None:
        constraints["false_path_from"] = list(false_path_from)
    return {
        "schema": "klt.sta.request/1",
        "def": DEF_NAME,
        "hdl_toplevel": TOP_MODULE,
        "pdk": {"cell_library": STD_CELL_LIBRARY, "corners": list(CORNERS)},
        "spef": SPEF_NAME,
        "constraints": constraints,
    }


def build_requests(pins: dict) -> dict:
    return {
        "unexcluded": build_request(pins),
        "cfg-excluded": build_request(pins, false_path_from=exclusion_list(pins)),
    }


def startpoint_kind(name, pins: dict, clock_port: str = CLOCK_PORT):
    if name is None:
        return None
    if name in pins:
        if bus_bit(name, CFG_PREFIX) >= 0:
            return "cfg-input"
        if name == clock_port:
            return "clock-input"
        return "track-input" if pins[name] == "INPUT" else "other"
    if name.rpartition("/")[2] in ("CLK", "CLK_N", "CK"):
        return "register"
    return "other"


def endpoint_kind(name, pins: dict):
    if name is None:
        return None
    if name in pins:
        return "track-output" if pins[name] == "OUTPUT" else "other"
    pin = name.rpartition("/")[2]
    if pin == "D":
        return "register-D"
    if pin in ("RESET_B", "SET_B", "RESET", "SET", "CLK", "CLK_N", "CK"):
        return "register-control"
    return "other"


def path_record(entry: dict, key: str, pins: dict) -> dict:
    path = entry.get(key) or {}
    start = path.get("startpoint")
    end = path.get("endpoint")
    return {
        "status": path.get("status"),
        "check_type": path.get("check_type"),
        "startpoint": start,
        "startpoint_kind": startpoint_kind(start, pins),
        "endpoint": end,
        "endpoint_kind": endpoint_kind(end, pins),
        "slack_ns": path.get("slack_ns"),
        "consistent_with_aggregate": path.get("consistent_with_aggregate"),
    }


def is_datapath(record: dict) -> bool:
    """A track-input -> track-output path: the composed tile's datapath."""
    return (record.get("startpoint_kind") == "track-input"
            and record.get("endpoint_kind") == "track-output")


def boundary_delay_ns(record: dict, period_ns: int = CLOCK_PERIOD_NS):
    """Delay of an input-port -> output-port path under the zero I/O-delay
    convention (required time is the whole period), or None for any other
    path, whose slack is measured against a different required time."""
    slack = record.get("slack_ns")
    if not is_datapath(record) or not isinstance(slack, (int, float)):
        return None
    return round(period_ns - slack, 5)


def corner_metrics(entry: dict, pins: dict) -> dict:
    setup = path_record(entry, "worst_setup_path", pins)
    hold = path_record(entry, "worst_hold_path", pins)
    return {
        "worst_slack_ns": entry.get("worst_slack_ns"),
        "total_negative_slack_ns": entry.get("total_negative_slack_ns"),
        "setup_violation_count": entry.get("setup_violation_count"),
        "worst_hold_slack_ns": entry.get("worst_hold_slack_ns"),
        "hold_violation_count": entry.get("hold_violation_count"),
        "worst_setup_path": setup,
        "worst_hold_path": hold,
        "binding_startpoint_kind": setup.get("startpoint_kind"),
        "binding_is_datapath": is_datapath(setup),
        "binding_delay_ns": boundary_delay_ns(setup),
    }


def per_output(entry: dict, pins: dict, period_ns: int = CLOCK_PERIOD_NS) -> dict:
    """Per track output: the worst setup-side path ending at that port."""
    out = {}
    for port, paths in (entry.get("port_paths") or {}).items():
        record = path_record({"worst_setup_path": (paths or {}).get("setup")},
                             "worst_setup_path", pins)
        record["delay_ns"] = boundary_delay_ns(record, period_ns)
        out[port] = record
    return out


def worst_datapath(per_output_map: dict) -> dict:
    datapaths = [r for r in per_output_map.values() if is_datapath(r)
                 and isinstance(r.get("slack_ns"), (int, float))]
    if not datapaths:
        return {}
    return min(datapaths, key=lambda r: r["slack_ns"])


def gate(unexcluded: dict, cfg_excluded: dict, pins: dict) -> list:
    problems = []

    def check_response(label, response, expect_exclusion):
        if response.get("status") != "ok":
            problems.append(f"{label}: status is {response.get('status')!r}, not 'ok'")
        corners = [c.get("corner") for c in response.get("corners") or []]
        if corners != list(CORNERS):
            problems.append(f"{label}: corners are {corners}, expected the 18-corner list")
        for entry in response.get("corners") or []:
            corner = entry.get("corner")
            if entry.get("timing_status") != "constrained":
                problems.append(f"{label}/{corner}: timing_status is {entry.get('timing_status')!r}")
            annotation = entry.get("spef_annotation") or {}
            if annotation.get("annotation_complete") is not True:
                problems.append(f"{label}/{corner}: SPEF annotation is not complete")
            if not (entry.get("deck") or {}).get("content_hash"):
                problems.append(f"{label}/{corner}: no deck content_hash")
            for key in ("worst_setup_path", "worst_hold_path"):
                path = entry.get(key) or {}
                if path.get("status") != "ok":
                    problems.append(f"{label}/{corner}: {key} status is {path.get('status')!r}"
                                    f" ({path.get('reason')})")
                elif path.get("consistent_with_aggregate") is not True:
                    problems.append(f"{label}/{corner}: {key} is not consistent_with_aggregate"
                                    f" ({path.get('consistent_with_aggregate')!r})")
            if sorted(entry.get("port_paths") or {}) != sorted(report_ports_list(pins)):
                problems.append(f"{label}/{corner}: port_paths do not cover the 16 track outputs")
        echoed = response.get("false_path_from")
        if expect_exclusion is None:
            if echoed:
                problems.append(f"{label}: false_path_from was echoed but not requested")
        elif echoed != expect_exclusion:
            problems.append(f"{label}: false_path_from echo differs from the requested list"
                            f" ({len(echoed or [])} of {len(expect_exclusion)} entries)")

    check_response("unexcluded", unexcluded, None)
    check_response("cfg-excluded", cfg_excluded, exclusion_list(pins))

    by_corner = {c.get("corner"): c for c in cfg_excluded.get("corners") or []}
    for entry in unexcluded.get("corners") or []:
        other = by_corner.get(entry.get("corner")) or {}
        if entry.get("deck") != other.get("deck"):
            problems.append(f"{entry.get('corner')}: the two runs timed different decks")
    return problems


def deck_hash_comparison(responses: dict, committed_envelope: dict) -> dict:
    """Per corner, whether the liberty deck this run timed is byte-identical
    to the one the committed envelope timed (klt's deck content_hash is the
    liberty file's sha256). The committed envelope was produced against the
    repo-pinned open_pdks revision; this is what makes a deck resolved at
    another revision comparable to it."""
    committed = {c.get("corner"): (c.get("deck") or {}).get("content_hash")
                 for c in committed_envelope.get("corners") or []}
    per_corner = {}
    for label, response in responses.items():
        for entry in response.get("corners") or []:
            corner = entry.get("corner")
            actual = (entry.get("deck") or {}).get("content_hash")
            per_corner.setdefault(corner, {})[label] = actual == committed.get(corner)
    return {
        "all_match": bool(per_corner) and all(all(v.values()) for v in per_corner.values()),
        "per_corner": per_corner,
    }


def summarize(unexcluded: dict, cfg_excluded: dict, pins: dict) -> dict:
    excluded_by_corner = {c.get("corner"): c for c in cfg_excluded.get("corners") or []}
    corners = []
    for entry in unexcluded.get("corners") or []:
        corner = entry.get("corner")
        excluded = excluded_by_corner.get(corner) or {}
        outputs = per_output(excluded, pins)
        corners.append({
            "corner": corner,
            "deck": entry.get("deck"),
            "unexcluded": corner_metrics(entry, pins),
            "cfg_excluded": corner_metrics(excluded, pins),
            "track_in_to_out": {
                "worst": worst_datapath(outputs),
                "per_output": outputs,
            },
        })

    def tally(key):
        counts = {}
        for c in corners:
            kind = c[key]["binding_startpoint_kind"]
            counts[kind] = counts.get(kind, 0) + 1
        return counts

    return {
        "corners": corners,
        "binding_startpoint_tally": {
            "unexcluded": tally("unexcluded"),
            "cfg_excluded": tally("cfg_excluded"),
        },
    }


def markdown_table(summary: dict) -> str:
    def path(cell):
        setup = cell["worst_setup_path"]
        if setup.get("startpoint") is None:
            return "n/a"
        return f"`{setup['startpoint']}` -> `{setup['endpoint']}`"

    def number(value, digits=4):
        return "n/a" if not isinstance(value, (int, float)) else f"{value:.{digits}f}"

    lines = [
        "| Corner | Unexcluded worst setup path | Unexcluded WNS (ns) | "
        "cfg-excluded worst setup path | cfg-excluded WNS (ns) | cfg-excluded violations | "
        "track-in -> track-out (ns) |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for c in summary["corners"]:
        worst = c["track_in_to_out"].get("worst") or {}
        lines.append(
            f"| `{c['corner']}` | {path(c['unexcluded'])} | "
            f"{number(c['unexcluded']['worst_slack_ns'])} | {path(c['cfg_excluded'])} | "
            f"{number(c['cfg_excluded']['worst_slack_ns'])} | "
            f"{c['cfg_excluded']['setup_violation_count']} | "
            f"{number(worst.get('delay_ns'))} |"
        )
    return "\n".join(lines)


def write_json(path: Path, doc) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2, sort_keys=True)
        fh.write("\n")


def load_json(path: Path):
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


# --- stage -----------------------------------------------------------------

def resolve_pdk() -> dict:
    found = subprocess.run(
        ["klt", "pdk", "find", "--pdk", PDK_VARIANT, "--format", "json"],
        capture_output=True, text=True,
    )
    if found.returncode != 0:
        sys.exit(f"error: klt pdk find --pdk {PDK_VARIANT} failed: no {PDK_VARIANT} install on this host")
    pdk = json.loads(found.stdout)
    assets = pdk.get("assets") or {}
    if not assets.get("libs_ref") or not assets.get("klayout"):
        sys.exit(f"error: the resolved {PDK_VARIANT} install ships no libs.ref or no libs.tech/klayout")
    return pdk


def stage_bel_to_track(src: Path, cell_ref: Path, manifest: dict) -> None:
    """Pin the native query to the actual layout and Liberty bytes timed in #458."""
    reference = load_json(REPO_ROOT / EVIDENCE_DIR / "cfg-excluded.sta.json")
    if manifest["pdk"]["version"] != reference["provenance"]["pdk"]["version"]:
        raise ValueError("the LEF source PDK revision differs from #458")
    if (
        manifest["inputs"][f"{LAYOUT_DIR}/{TOP_MODULE}.def"]
        != reference["layout_def_sha256"]
        or manifest["shipped"][DEF_NAME]
        != reference["provenance"]["input"]["content_hash"]
        or manifest["shipped"][SPEF_NAME] != reference["spef_sha256"]
    ):
        raise ValueError("the DEF or SPEF differs from the #458 inputs")
    liberties = {entry["corner"]: entry["deck"] for entry in reference["corners"]}
    if set(liberties) != set(CORNERS):
        raise ValueError("the #458 Liberty corner set differs from CORNERS")
    for corner in CORNERS:
        if (
            manifest["liberty"][f"{STD_CELL_LIBRARY}__{corner}.lib"]
            != liberties[corner]["content_hash"]
        ):
            raise ValueError(f"{corner}: Liberty differs from #458")

    tcl = Path("scripts/bel_to_track.tcl")
    shutil.copy2(SCRIPT_DIR / tcl.name, src / tcl)
    cell_ref = cell_ref.relative_to(src)
    files = {
        "STA_DEF": DEF_NAME,
        "STA_SPEF": SPEF_NAME,
        "STA_TECH_LEF": str(cell_ref / "techlef" / f"{STD_CELL_LIBRARY}__nom.tlef"),
        "STA_CELL_LEF": str(cell_ref / "lef" / f"{STD_CELL_LIBRARY}.lef"),
    }
    for path in (tcl, files["STA_TECH_LEF"], files["STA_CELL_LEF"]):
        manifest["shipped"][str(path)] = sha256_of(src / path)
    manifest["bel_to_track"] = {
        "files": files,
        "liberty_paths": {
            c: str(cell_ref / "lib" / f"{STD_CELL_LIBRARY}__{c}.lib") for c in CORNERS
        },
    }


def stage(out: Path, *, bel_to_track: bool = False) -> int:
    committed_def = REPO_ROOT / LAYOUT_DIR / f"{TOP_MODULE}.def"
    committed_spef = REPO_ROOT / TIMING_DIR / SPEF_NAME
    for path in (committed_def, committed_spef):
        if not path.is_file():
            sys.exit(f"error: no committed {path}")
    pdk = resolve_pdk()
    libs_ref = Path(pdk["assets"]["libs_ref"])
    klayout_tech = Path(pdk["assets"]["klayout"])
    variant_root = libs_ref.parent
    lib_dir = libs_ref / STD_CELL_LIBRARY / "lib"
    shipped_libs = sorted(p.name for p in lib_dir.glob(f"{STD_CELL_LIBRARY}__*.lib"))
    if shipped_libs != sorted(f"{STD_CELL_LIBRARY}__{c}.lib" for c in CORNERS):
        sys.exit(f"error: the installed {STD_CELL_LIBRARY} liberty set differs from CORNERS: {shipped_libs}")

    src = out / "src"
    tarball = out / "source.tar.gz"
    marker = out / STAGE_MARKER
    if out.exists():
        if not out.is_dir():
            sys.exit(f"error: --out {out} exists and is not a directory")
        if any(out.iterdir()) and not marker.is_file():
            sys.exit(f"error: --out {out} is not empty and carries no {STAGE_MARKER}; "
                     "pass a fresh --out")
        shutil.rmtree(src) if src.is_dir() and not src.is_symlink() else src.unlink(missing_ok=True)
        tarball.unlink(missing_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    marker.write_text(STAGE_MARKER_TEXT)

    sanitized = src / DEF_NAME
    sanitized.parent.mkdir(parents=True)
    subprocess.run(
        [sys.executable, str(SCRIPT_DIR / "sta_sanitize_names.py"), "def-sanitize-hier",
         str(committed_def), str(sanitized)],
        check=True,
    )
    shutil.copy2(committed_spef, src / SPEF_NAME)
    runs = () if bel_to_track else RUNS
    if runs:
        requests = build_requests(def_pins(sanitized.read_text(encoding="utf-8")))
        for run, request_name in runs:
            write_json(src / request_name, requests[run])
    (src / "scripts").mkdir(parents=True)
    shutil.copy2(SCRIPT_DIR / JOB_SCRIPT, src / "scripts" / JOB_SCRIPT)
    (src / "scripts" / JOB_SCRIPT).chmod(0o755)

    deck = src / "pdk" / PDK_VARIANT
    deck.mkdir(parents=True)
    for name in ("SOURCES", ".config"):
        meta = variant_root / name
        if meta.is_dir():
            shutil.copytree(meta, deck / name, symlinks=True)
        elif meta.exists():
            shutil.copy2(meta, deck / name)
    shutil.copytree(klayout_tech, deck / "libs.tech" / "klayout", symlinks=True)
    cell_ref = deck / "libs.ref" / STD_CELL_LIBRARY
    for view in ("lef", "techlef", "gds"):
        shutil.copytree(libs_ref / STD_CELL_LIBRARY / view, cell_ref / view, symlinks=True)
    (cell_ref / "lib").mkdir(parents=True)
    for corner in CORNERS:
        shutil.copy2(lib_dir / f"{STD_CELL_LIBRARY}__{corner}.lib", cell_ref / "lib")

    manifest = {
        "issue": 117,
        "pdk": {"name": PDK_VARIANT, "version": pdk.get("version")},
        "inputs": {
            f"{LAYOUT_DIR}/{TOP_MODULE}.def": sha256_of(committed_def),
            f"{LAYOUT_DIR}/{TOP_MODULE}.gds": sha256_of(REPO_ROOT / LAYOUT_DIR / f"{TOP_MODULE}.gds"),
            f"{TIMING_DIR}/{SPEF_NAME}": sha256_of(committed_spef),
        },
        "shipped": {
            DEF_NAME: sha256_of(sanitized),
            SPEF_NAME: sha256_of(src / SPEF_NAME),
            **{name: sha256_of(src / name) for _, name in runs},
            f"scripts/{JOB_SCRIPT}": sha256_of(src / "scripts" / JOB_SCRIPT),
        },
        "liberty": {
            f"{STD_CELL_LIBRARY}__{corner}.lib": sha256_of(cell_ref / "lib" / f"{STD_CELL_LIBRARY}__{corner}.lib")
            for corner in CORNERS
        },
    }
    if bel_to_track:
        stage_bel_to_track(src, cell_ref, manifest)
    write_json(src / "manifest.json", manifest)
    with tarfile.open(tarball, "w:gz") as tar:
        tar.add(src, arcname=".")
    print(f"=== tarball {tarball} ({tarball.stat().st_size} bytes) sha256 {sha256_of(tarball)} ===")
    print(f"=== deck {variant_root} ({pdk.get('version')}) ===")
    print("Submit it (heavy is the default image profile):\n")
    print(f"  infra/aws/repo-script-submit.py --tarball {tarball} \\\n"
          f"      --script scripts/{JOB_SCRIPT} --output build/sta \\\n"
          f"      --issue 117 --repo 2AMLogic/sky130-fpga --out {out}/run \\\n"
          f"      --wait-for-capacity 600")
    return 0


# --- summarize -------------------------------------------------------------

def summarize_command(job_dir: Path, out_dir: Path, committed_envelope: Path) -> int:
    responses = {}
    for run, _ in RUNS:
        path = job_dir / f"{run}.json"
        if not path.is_file():
            sys.exit(f"error: no collected response at {path}")
        responses[run] = load_json(path)

    committed_def = REPO_ROOT / LAYOUT_DIR / f"{TOP_MODULE}.def"
    pins = def_pins(committed_def.read_text(encoding="utf-8"))
    expected = build_requests(pins)
    for run, _ in RUNS:
        sent = load_json(job_dir / f"request-{run}.json")
        for key in ("hdl_toplevel", "pdk", "constraints"):
            if sent.get(key) != expected[run].get(key):
                sys.exit(f"error: the {run} request sent differs from build_requests() in {key}")

    problems = gate(responses["unexcluded"], responses["cfg-excluded"], pins)
    if problems:
        for problem in problems:
            print(f"error: {problem}", file=sys.stderr)
        print(f"error: the collected responses fail the gate -- refusing to record them", file=sys.stderr)
        return 1

    hashes = {
        "def": sha256_of(committed_def),
        "gds": sha256_of(REPO_ROOT / LAYOUT_DIR / f"{TOP_MODULE}.gds"),
        "spef": sha256_of(REPO_ROOT / TIMING_DIR / SPEF_NAME),
    }
    sys.path.insert(0, str(SCRIPT_DIR))
    from sta_report_trim import trim

    for run, _ in RUNS:
        write_json(out_dir / f"{run}.sta.json",
                   trim(responses[run], hashes["def"], hashes["gds"], hashes["spef"]))

    unexcluded_provenance = responses["unexcluded"].get("provenance") or {}
    summary = {
        "schema": "sky130-fpga.sta-path-identity/1",
        "issue": 117,
        "design": TOP_MODULE,
        "namespace": "experimental (stand-in matrix, ADR-0004 Proposed; observation, not spec)",
        "harness": "flow/sta_path_identity.py",
        "job": f"flow/{JOB_SCRIPT}",
        "provenance": {
            "pdk": unexcluded_provenance.get("pdk"),
            "klt_version": unexcluded_provenance.get("klt_version"),
            "openroad_version": responses["unexcluded"].get("engine_version"),
            "inputs": [
                {"path": f"{LAYOUT_DIR}/{TOP_MODULE}.def", "content_hash": hashes["def"]},
                {"path": f"{LAYOUT_DIR}/{TOP_MODULE}.gds", "content_hash": hashes["gds"]},
                {"path": f"{TIMING_DIR}/{SPEF_NAME}", "content_hash": hashes["spef"]},
            ],
            "responses": {run: f"{EVIDENCE_DIR}/{run}.sta.json" for run, _ in RUNS},
        },
        "clock_period_ns": CLOCK_PERIOD_NS,
        "excluded_inputs": {
            "prefix": CFG_PREFIX,
            "count": len(exclusion_list(pins)),
            "first": exclusion_list(pins)[0],
            "last": exclusion_list(pins)[-1],
        },
        "requests": build_requests(pins),
        "deck_hash_comparison": deck_hash_comparison(responses, load_json(committed_envelope)),
        **summarize(responses["unexcluded"], responses["cfg-excluded"], pins),
    }
    write_json(out_dir / "summary.json", summary)
    print(f"=== evidence written under {out_dir} ===")
    print(markdown_table(summary))
    return 0


def table(summary_path: Path) -> int:
    print(markdown_table(load_json(summary_path)))
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="flow/sta_path_identity.py", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p_stage = sub.add_parser("stage", help="build the repo-script tarball")
    p_stage.add_argument("--out", default=str(DEFAULT_STAGE_DIR))
    p_stage.add_argument("--bel-to-track", action="store_true",
                         help="stage the native OpenSTA segment query, with a nominal pilot first")
    p_summarize = sub.add_parser("summarize", help="gate, trim and write the evidence")
    p_summarize.add_argument("--job-dir", required=True,
                             help="the collected build/sta directory (run/s00/files/build/sta)")
    p_summarize.add_argument("--out-dir", default=str(REPO_ROOT / EVIDENCE_DIR))
    p_summarize.add_argument("--committed-envelope", default=str(REPO_ROOT / COMMITTED_ENVELOPE))
    p_table = sub.add_parser("table", help="print the record's per-corner table")
    p_table.add_argument("--summary", default=str(REPO_ROOT / EVIDENCE_DIR / "summary.json"))
    args = parser.parse_args(argv)

    if args.command == "stage":
        return stage(Path(args.out).resolve(), bel_to_track=args.bel_to_track)
    if args.command == "summarize":
        return summarize_command(Path(args.job_dir).resolve(), Path(args.out_dir).resolve(),
                                 Path(args.committed_envelope).resolve())
    return table(Path(args.summary).resolve())


if __name__ == "__main__":
    sys.exit(main())
