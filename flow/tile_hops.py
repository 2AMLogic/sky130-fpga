#!/usr/bin/env python3
"""Which inter-tile wires carry each cell-to-cell net of a routed design (#477).

Reads the routed netlist summary (*.mapped.json, whose pips flow/
fasm_to_bitstream.py `assemble` has already required to equal the FASM's) and
the fabric snapshot (grid, tile types, pip model). For every driver/sink pair
of placed cells it walks the net's pips back from the sink pin to the driver
pin and lists the LOGIC4-to-LOGIC4 wire hops of that path.

A hop counts for direction coverage only if the sink cell is in a different
tile from the driver cell, and it survives erasing the loops in the path's tile
sequence: a detour that returns to a tile already visited (a CAP loop-back, or
a U-turn back to the driver's tile) carries nothing across and is dropped.

Exits 1 unless each of N, E, S and W has a counted hop.
"""
import argparse
import json
import sys
from pathlib import Path

DIRECTIONS = "NESW"


class HopError(Exception):
    pass


def net_paths(mapped, snap):
    """-> [(driver pin, sink pin, [(src tile, src wire, dst tile, dst wire)])]."""
    ext = {(st, sw): (dt, dw) for st, sw, dt, dw in snap["pips"] if st != dt}
    out = []
    for net in mapped["nets"]:
        drivers = [p for p in net["pins"] if p.endswith(".O")]
        sinks = [p for p in net["pins"] if not p.endswith(".O")]
        if not drivers or not sinks:
            continue
        if len(drivers) != 1:
            raise HopError(f"net with several drivers: {drivers}")
        tile, pin = drivers[0].split("/")
        source = (tile, f"L{pin.split('.')[0]}_O")
        pred = {}
        for pip in net["pips"]:
            t, s, d = pip.split(".")
            hop = ext.get((t, s))
            node = hop if hop and hop[1] == d else (t, d)
            if pred.setdefault(node, (t, s)) != (t, s):
                raise HopError(f"two drivers of {node[0]}.{node[1]}")
        for sink in sinks:
            tile, pin = sink.split("/")
            bel, port = pin.split(".")
            node, seen, hops = (tile, f"L{bel}_{port}"), set(), []
            while node != source:
                if node in seen or node not in pred:
                    raise HopError(f"no routed path from {drivers[0]} to {sink}")
                seen.add(node)
                prev = pred[node]
                if prev[0] != node[0]:
                    hops.append((*prev, *node))
                node = prev
            out.append((drivers[0], sink, hops[::-1]))
    return sorted(out)


def erase_loops(hops):
    """Drop every stretch of the path that returns to an already visited tile."""
    kept = []
    for hop in hops:
        visited = [h[0] for h in kept]
        if hop[2] in visited:
            del kept[visited.index(hop[2]):]
        elif hop[2] != hop[0]:
            kept.append(hop)
    return kept


def crossing_hops(mapped, snap):
    """-> [(driver pin, sink pin, counted hops)] for every cell-to-cell pair."""
    logic = {t for t, kind in snap["tile_map"].items() if kind == snap["logic_type"]}
    out = []
    for driver, sink, hops in net_paths(mapped, snap):
        counted = []
        if driver.split("/")[0] != sink.split("/")[0]:
            counted = [h for h in erase_loops(hops) if h[0] in logic and h[2] in logic]
        out.append((driver, sink, counted))
    return out


def report(rows):
    lines = []
    for driver, sink, hops in rows:
        wires = ", ".join(f"{st}.{sw}->{dt}.{dw}" for st, sw, dt, dw in hops)
        lines.append(f"NET {driver} -> {sink}: {wires or 'no counted hop'}")
    # Assumption: a wire's first letter (E1BEG0 -> E) is its compass direction.
    # It is not cross-checked against the tile coordinates, so a fabric with
    # transposed wire names would pass.
    found = {h[1][0] for _, _, hops in rows for h in hops}
    lines.append("DIRECTIONS " + " ".join(d for d in DIRECTIONS if d in found))
    return "\n".join(lines) + "\n", [d for d in DIRECTIONS if d not in found]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--snapshot", required=True)
    ap.add_argument("--mapped", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    try:
        text, missing = report(crossing_hops(json.loads(Path(args.mapped).read_text()),
                                             json.loads(Path(args.snapshot).read_text())))
    except HopError as err:
        print(f"ERROR: {err}", file=sys.stderr)
        return 1
    Path(args.out).write_text(text)
    print(text, end="")
    if missing:
        print(f"FAIL: no LOGIC4-to-LOGIC4 cell-to-cell hop going {' '.join(missing)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
