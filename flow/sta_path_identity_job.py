#!/usr/bin/env python3
"""flow/sta_path_identity_job.py

What the `repo-script` shard runs on the Spot batch fleet's heavy image for
issue #117: the two 18-corner `klt sta` requests over the committed
composed-tile geometry and its committed SPEF -- one without and one with
all 158 `cfg[...]` inputs excluded by `constraints.false_path_from`.
With `stage --bel-to-track` the job instead makes one ordered native OpenSTA
query per corner, starting with a required nominal pilot.
Both original requests name the 16 `*_out` track outputs in
`constraints.report_ports`, so the two runs differ in exactly one field.

Why it runs there and not under `flow/sta-sweep.sh`: fleet workers have no
OpenROAD they may run (`klt sta` on a worker reaches for a Docker socket the
dispatch user cannot open), so the heavy batch image is the execution route
(2am#6548). The tarball it runs from is built by `flow/sta_path_identity.py
stage`; stdlib only, because nothing of this repo ships beside it.

The tarball carries its own pruned sky130A deck: the heavy image resolves no
open_pdks install through `klt pdk find` (the image bakes ORFS platforms, not
the layout `find_pdk()` reads), so the deck is passed as `--pdk-root`. What
the image's own search order does is recorded, never used, so the question
has a recorded answer rather than a presumed one.

Runs from the source root. Everything it learns lands under build/sta, the
job's declared `--output`, so a failed run still returns its evidence.

Exit status: 0 after both constrained klt runs or a successful native pilot
and its remaining 17 corner reports. Partial evidence stays under build/sta.
"""

import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

OUT = Path("build/sta")
PDK_ROOT = Path.cwd() / "pdk"
PDK_VARIANT = "sky130A"
RUNS = (
    ("unexcluded", "request-unexcluded.json"),
    ("cfg-excluded", "request-cfg-excluded.json"),
)
LOG = OUT / "sta.log"
BEL_PIN = "g_slice_1__u_slice___14_/X"
MATRIX_PIN = "u_sm___117_/A2"
TRACK_PORT = "s_out[3]"
PILOT = "tt_025C_1v80"


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def emit(text: str) -> None:
    line = text if text.endswith("\n") else text + "\n"
    sys.stdout.write(line)
    sys.stdout.flush()
    with LOG.open("a") as fh:
        fh.write(line)


def say(msg: str) -> None:
    emit(f"[sta {now()}] {msg}")


def run(argv, stdout_path: Path, stderr_path=None) -> int:
    with stdout_path.open("wb") as out:
        if stderr_path is None:
            proc = subprocess.run(argv, stdout=out, stderr=subprocess.STDOUT)
        else:
            with Path(stderr_path).open("wb") as err:
                proc = subprocess.run(argv, stdout=out, stderr=err)
    return proc.returncode


def first_line(argv) -> str:
    try:
        proc = subprocess.run(argv, capture_output=True, text=True)
    except OSError as exc:
        return str(exc)
    text = proc.stdout + proc.stderr
    return text.splitlines()[0] if text else ""


def load_json(path: Path) -> dict:
    try:
        with path.open() as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def head_bytes(path: Path, count: int) -> str:
    if not path.exists():
        return ""
    with path.open("rb") as fh:
        return fh.read(count).decode("utf-8", "replace")


def record_environment() -> None:
    uname = os.uname()
    try:
        nproc = len(os.sched_getaffinity(0))
    except AttributeError:  # pragma: no cover - non-Linux
        nproc = os.cpu_count() or 0
    image_conf = ""
    try:
        image_conf = Path("/etc/eda-batch-runner/image.conf").read_text().replace("\n", ";")
    except OSError:
        pass
    docker_usable = "no"
    if shutil.which("docker"):
        probe = subprocess.run(["docker", "info"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        docker_usable = "yes" if probe.returncode == 0 else "no"
    lines = [
        f"host_uname={uname.sysname} {uname.release} {uname.machine}",
        f"nproc={nproc}",
        f"klt_version={first_line(['klt', '--version'])}",
        f"openroad_path={shutil.which('openroad') or 'MISSING'}",
        f"openroad_version={first_line(['openroad', '-version'])}",
        f"docker_path={shutil.which('docker') or 'ABSENT'}",
        f"docker_usable={docker_usable}",
        f"env_PDK_ROOT={os.environ.get('PDK_ROOT', '<unset>')}",
        f"env_PDK={os.environ.get('PDK', '<unset>')}",
        f"env_ORFS_ROOT={os.environ.get('ORFS_ROOT', '<unset>')}",
        f"rs_src_sha256={os.environ.get('RS_SRC_SHA256', '<unset>')}",
        f"rs_source_commit={os.environ.get('RS_SOURCE_COMMIT', '<unset>')}",
        f"image_conf={image_conf}",
    ]
    (OUT / "environment.txt").write_text("\n".join(lines) + "\n")
    emit("\n".join(lines))


def record_pdk_resolution() -> None:
    say("probing find_pdk() with the image's own search order (no --pdk-root)")
    rc = run(["klt", "pdk", "find", "--pdk", PDK_VARIANT, "--format", "json"],
             OUT / "pdk-find-image.json", OUT / "pdk-find-image.err")
    (OUT / "pdk-find-image.rc").write_text(f"{rc}\n")
    say(f"image find_pdk rc={rc}")
    emit(head_bytes(OUT / "pdk-find-image.err", 2000))

    found = OUT / "pdk-find-shipped.json"
    rc = run(["klt", "pdk", "find", "--pdk", PDK_VARIANT, "--pdk-root", str(PDK_ROOT),
              "--format", "json"], found, OUT / "pdk-find-shipped.err")
    if rc != 0:
        emit(head_bytes(OUT / "pdk-find-shipped.err", 2000))
        return False
    version = load_json(found).get("version") or "unknown"
    say(f"shipped deck resolves at {PDK_ROOT}: {version}")
    return True


def run_sta(name: str, request_name: str) -> bool:
    request = load_json(Path(request_name))
    if not request:
        say(f"FATAL: no request at {request_name}")
        return False
    # Relative to the source root on purpose; absolutized here so the run does
    # not depend on which directory klt resolves request paths from.
    for key in ("def", "spef"):
        if isinstance(request.get(key), str):
            request[key] = str(Path.cwd() / request[key])
    invoked = OUT / f"request-{name}.json"
    invoked.write_text(json.dumps(request, indent=2) + "\n")

    response = OUT / f"{name}.json"
    say(f"klt sta {name} ({len((request.get('pdk') or {}).get('corners') or [])} corners,"
        f" false_path_from={len((request.get('constraints') or {}).get('false_path_from') or [])})")
    rc = run(["klt", "sta", str(invoked), "--pdk", PDK_VARIANT, "--pdk-root", str(PDK_ROOT),
              "--format", "json"], response, OUT / f"{name}.err")
    (OUT / f"{name}.rc").write_text(f"{rc}\n")
    say(f"klt sta {name} rc={rc}")
    if rc != 0:
        emit(head_bytes(OUT / f"{name}.err", 4000))
        return False

    data = load_json(response)
    corners = data.get("corners") or []
    constrained = sum(1 for c in corners if c.get("timing_status") == "constrained")
    say(f"{name}: status={data.get('status')} corners={len(corners)} constrained={constrained}")
    for entry in corners:
        setup = entry.get("worst_setup_path") or {}
        say(f"  {entry.get('corner')}: worst_slack_ns={entry.get('worst_slack_ns')}"
            f" setup {setup.get('startpoint')} -> {setup.get('endpoint')}"
            f" ({setup.get('slack_ns')}, {setup.get('check_type')},"
            f" consistent={setup.get('consistent_with_aggregate')})")
    return data.get("status") == "ok" and len(corners) == 18 and constrained == 18


def collect_engine_logs() -> None:
    source = Path(".klt/sta")
    if not source.is_dir():
        say("no .klt/sta directory to collect")
        return
    target = OUT / "klt-sta"
    total = 0
    for path in sorted(source.rglob("*")):
        if not path.is_file():
            continue
        dest = target / path.relative_to(source)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, dest)
        total += path.stat().st_size
    say(f"collected .klt/sta -> {target} ({total} bytes)")


def finite_number(value) -> bool:
    return type(value) in (int, float) and math.isfinite(value)


def constrained_checks(report: dict) -> list:
    checks = report.get("checks")
    if not isinstance(checks, list):
        raise TypeError("OpenSTA report is missing its checks list")
    for check in checks:
        if (
            check.get("path_type") != "max"
            or check.get("target_clock") != "clk"
            or check.get("endpoint") != TRACK_PORT
            or not finite_number(check.get("slack"))
        ):
            raise ValueError(
                f"expected a constrained max check to {TRACK_PORT} against clk"
            )
    return checks


def segment_result(report: dict) -> dict:
    checks = constrained_checks(report)
    if not checks:
        return {"status": "no qualifying timed path"}
    check = min(checks, key=lambda c: c["slack"])
    path = check["source_path"]
    pins = [stage["pin"] for stage in path]
    route = (BEL_PIN, MATRIX_PIN, TRACK_PORT)
    if [pin for pin in pins if pin in route] != list(route) or pins[-1] != TRACK_PORT:
        raise ValueError(f"selected path does not traverse {route} in order: {pins}")
    bel = path[pins.index(BEL_PIN)].get("arrival")
    track = path[-1].get("arrival")
    if not finite_number(bel) or not finite_number(track):
        raise ValueError("selected BEL and track arrivals must both be finite seconds")
    return {
        "status": "measured",
        "startpoint": check["startpoint"],
        "route": route,
        "slack_s": check["slack"],
        "bel_arrival_s": bel,
        "track_arrival_s": track,
        "delay_ns": (track - bel) * 1e9,
    }


def measure_corner(corner: str, liberty: str, files: dict) -> dict:
    dest = OUT / corner
    dest.mkdir()
    env = dict(
        os.environ,
        **files,
        STA_OUT=str(dest),
        STA_LIBERTY=liberty,
        STA_BEL=BEL_PIN,
        STA_MATRIX=MATRIX_PIN,
    )
    log = dest / "openroad.log"
    with log.open("w") as fh:
        subprocess.run(
            ["openroad", "-no_init", "-exit", "scripts/bel_to_track.tcl"],
            env=env,
            stdout=fh,
            stderr=subprocess.STDOUT,
            check=True,
        )
    reader_log = log.read_text().partition("BEGIN read_spef\n")[2]
    reader, end, _ = reader_log.partition("END read_spef\n")
    if not end or "warning" in reader.lower() or "error" in reader.lower():
        raise ValueError(
            f"{corner}: SPEF read incomplete or reported a diagnostic (see {log})"
        )
    annotation = (dest / "annotation.txt").read_text().splitlines()
    if not {
        "Found 0 unannotated drivers.",
        "Found 0 partially unannotated drivers.",
    } <= set(annotation):
        raise ValueError(
            f"{corner}: incomplete SPEF annotation (see {dest}/annotation.txt)"
        )
    if not constrained_checks(json.loads((dest / "endpoint.json").read_text())):
        raise ValueError(f"{corner}: no constrained max path to {TRACK_PORT}")
    return segment_result(json.loads((dest / "bel-to-track.json").read_text()))


def run_bel_to_track(manifest: dict) -> int:
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    query = manifest["bel_to_track"]
    liberties = query["liberty_paths"]
    hashes = dict(manifest["shipped"])
    for path in liberties.values():
        hashes[path] = manifest["liberty"][Path(path).name]
    for path, expected in hashes.items():
        if "sha256:" + hashlib.sha256(Path(path).read_bytes()).hexdigest() != expected:
            raise ValueError(f"staged bytes differ from manifest: {path}")

    for corner in [PILOT, *(c for c in liberties if c != PILOT)]:
        say(f"measuring {corner}")
        row = measure_corner(corner, liberties[corner], query["files"])
        (OUT / corner / "result.json").write_text(json.dumps(row, indent=2) + "\n")
        say(f"{corner}: {row}")
        if corner == PILOT and row["status"] != "measured":
            raise ValueError("nominal pilot has no qualifying timed path")
    return 0


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    record_environment()
    manifest = load_json(Path("manifest.json"))
    if "bel_to_track" in manifest:
        try:
            return run_bel_to_track(manifest)
        except (KeyError, OSError, TypeError, ValueError, subprocess.CalledProcessError) as exc:
            say(f"BEL-to-track run error: {exc}")
            return 1
    if not record_pdk_resolution():
        say("FATAL: the shipped deck does not resolve")
        return 1

    verdicts = []
    for name, request_name in RUNS:
        verdicts.append(run_sta(name, request_name))
    collect_engine_logs()
    say("RESULT: " + ("PASS" if all(verdicts) else "FAIL"))
    return 0 if all(verdicts) else 1


if __name__ == "__main__":
    sys.exit(main())
