#!/usr/bin/env python3
"""Render hourly progress rows into the rebalancing markdown doc.

Reads a CSV produced by poll.py and writes a Markdown table of one
row per hour (the sample nearest the top of each hour) between the
``<!-- PROGRESS:START -->`` and ``<!-- PROGRESS:END -->`` markers in
the target ``.md`` file. Idempotent — running it again rebuilds the
table from scratch.
"""
from __future__ import annotations
import csv
import sys
from datetime import datetime, timedelta
from pathlib import Path


def parse_rows(csv_path: Path) -> list[dict]:
    with csv_path.open() as f:
        return list(csv.DictReader(f))


def pick_hourly(rows: list[dict]) -> list[dict]:
    """Return one row per hour: the row whose timestamp is closest to HH:00."""
    if not rows:
        return []
    samples = [(datetime.fromisoformat(r["timestamp"]), r) for r in rows]
    samples.sort()
    first_hour = samples[0][0].replace(minute=0, second=0, microsecond=0)
    last_hour = samples[-1][0].replace(minute=0, second=0, microsecond=0)
    out = []
    h = first_hour
    while h <= last_hour:
        # Pick the sample with min |t - h| within a ±30 min window; otherwise skip.
        nearest = min(
            (s for s in samples if abs(s[0] - h) <= timedelta(minutes=30)),
            key=lambda s: abs(s[0] - h),
            default=None,
        )
        if nearest is not None:
            out.append(nearest[1])
        h += timedelta(hours=1)
    # Always include the latest sample even if the run is mid-hour, so the
    # current state is visible without waiting for the next hour boundary.
    last_row = samples[-1][1]
    if not out or out[-1] is not last_row:
        out.append(last_row)
    return out


def format_table(rows: list[dict]) -> str:
    lines = [
        "| Hour | Δ (mV) | min (mV) | max (mV) | cell 1 | cell 11 | temp ° |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for r in rows:
        ts = datetime.fromisoformat(r["timestamp"]).strftime("%Y-%m-%d %H:%M")
        delta = int(round(float(r["delta_v"]) * 1000))
        vmin = int(round(float(r["min_v"]) * 1000))
        vmax = int(round(float(r["max_v"]) * 1000))
        c1 = int(round(float(r["cell_1"]) * 1000))
        c11 = int(round(float(r["cell_11"]) * 1000))
        t_lo = r.get("temp_low_c", "")
        t_hi = r.get("temp_high_c", "")
        lines.append(
            f"| {ts} | {delta} | {vmin} | {vmax} | {c1} | {c11} | {t_lo}/{t_hi} |"
        )
    return "\n".join(lines)


def splice(md_path: Path, table: str) -> None:
    text = md_path.read_text()
    start = "<!-- PROGRESS:START -->"
    end = "<!-- PROGRESS:END -->"
    if start not in text or end not in text:
        sys.exit(f"Markers {start!r}/{end!r} not found in {md_path}")
    before, _, rest = text.partition(start)
    _, _, after = rest.partition(end)
    md_path.write_text(f"{before}{start}\n{table}\n{end}{after}")


def main() -> None:
    if len(sys.argv) != 3:
        sys.exit("usage: render_progress.py <cell_log.csv> <doc.md>")
    csv_path = Path(sys.argv[1])
    md_path = Path(sys.argv[2])
    rows = parse_rows(csv_path)
    hourly = pick_hourly(rows)
    splice(md_path, format_table(hourly))
    print(f"Wrote {len(hourly)} row(s) into {md_path}")


if __name__ == "__main__":
    main()
