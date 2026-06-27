#!/usr/bin/env python3
"""Snapshot B2500 cell voltages from the ESPHome web server every N seconds.

Writes one row per poll to a CSV file with columns:
  timestamp, soc, capacity, temp_low, temp_high, min, max, avg, sum, delta,
  cell_1, ..., cell_N

Designed to run as a background process for ~24h to capture BMS balancing.

Usage:
    python3 poll.py [--host b2500.local] [--interval 300] [--out cell_log.csv]
"""
from __future__ import annotations
import argparse
import csv
import json
import time
import urllib.request
from datetime import datetime
from pathlib import Path


def stream_events(host: str, timeout: float = 6.0) -> dict:
    """Open /events, read until we have cell + soc + capacity + temps, return them."""
    url = f"http://{host}/events"
    state: dict[str, object] = {}
    keys_we_want = {
        "B2500 - 1 - B2500: Cell Voltage",
        "B2500 - 1 - B2500: Battery Level",
        "B2500 - 1 - B2500: Battery Capacity",
        "B2500 - 1 - B2500: Temperature 1",
        "B2500 - 1 - B2500: Temperature 2",
    }
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        deadline = time.monotonic() + timeout
        for raw in resp:
            if time.monotonic() > deadline:
                break
            line = raw.decode("utf-8", "replace")
            if not line.startswith("data: ") or '"domain"' not in line:
                continue
            try:
                event = json.loads(line[6:])
            except json.JSONDecodeError:
                continue
            name = event.get("name")
            if name in keys_we_want:
                state[name] = event.get("state") if event.get("domain") == "text_sensor" else event.get("value")
                if all(k in state for k in keys_we_want):
                    return state
    return state


def parse_cells(raw: str) -> dict:
    """Parse the JSON blob from the Cell Voltage text sensor."""
    return json.loads(raw)


def write_row(out_path: Path, state: dict) -> None:
    cell_raw = state.get("B2500 - 1 - B2500: Cell Voltage")
    if not cell_raw:
        return
    cells = parse_cells(cell_raw)
    cell_values = cells.get("cells", [])
    n_cells = len(cell_values)

    header = (
        ["timestamp", "soc", "capacity_wh", "temp_low_c", "temp_high_c",
         "min_v", "max_v", "avg_v", "sum_v", "delta_v"]
        + [f"cell_{i + 1}" for i in range(n_cells)]
    )
    row = [
        datetime.now().isoformat(timespec="seconds"),
        state.get("B2500 - 1 - B2500: Battery Level"),
        state.get("B2500 - 1 - B2500: Battery Capacity"),
        state.get("B2500 - 1 - B2500: Temperature 1"),
        state.get("B2500 - 1 - B2500: Temperature 2"),
        cells.get("min"),
        cells.get("max"),
        cells.get("avg"),
        cells.get("sum"),
        cells.get("delta"),
        *cell_values,
    ]

    new_file = not out_path.exists()
    with out_path.open("a", newline="") as f:
        writer = csv.writer(f)
        if new_file:
            writer.writerow(header)
        writer.writerow(row)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="b2500.local")
    ap.add_argument("--interval", type=int, default=300, help="Seconds between polls.")
    ap.add_argument("--out", default="cell_log.csv")
    ap.add_argument("--duration", type=int, default=86400, help="Total run time in seconds (default 24h).")
    args = ap.parse_args()

    out_path = Path(args.out).expanduser().resolve()
    print(f"Logging to {out_path} every {args.interval}s for {args.duration}s")

    end = time.monotonic() + args.duration
    while time.monotonic() < end:
        start = time.monotonic()
        try:
            state = stream_events(args.host)
            write_row(out_path, state)
            cells = parse_cells(state["B2500 - 1 - B2500: Cell Voltage"])
            soc = state.get("B2500 - 1 - B2500: Battery Level")
            print(
                f"{datetime.now():%H:%M:%S}  SOC={soc}%  "
                f"min={cells['min']:.3f}V  max={cells['max']:.3f}V  "
                f"delta={cells['delta']*1000:.0f}mV"
            )
        except Exception as e:
            print(f"{datetime.now():%H:%M:%S}  ERROR: {type(e).__name__}: {e}")

        sleep_for = args.interval - (time.monotonic() - start)
        if sleep_for > 0:
            time.sleep(sleep_for)


if __name__ == "__main__":
    main()
