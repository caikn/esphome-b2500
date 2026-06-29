#!/usr/bin/env python3
"""Snapshot B2500 cell health via the ESPHome web_server v3 SSE stream.

Connects to ``http://<host>/events``, harvests the next batch of state
updates from the b2500 component (SOC, capacity, temperatures, per-cell
voltages), and prints a health report:

    * pack summary (SOC, capacity, temps, sum voltage)
    * per-cell voltage table with deviation from average
    * derived flags (peak / mid / straggler) using the LiFePO4 thresholds
    * verdict + suggested next action

Run directly:
    python3 cell_health.py                    # b2500.local, 8 s timeout
    python3 cell_health.py --host b2500.local --timeout 10
    python3 cell_health.py --json             # machine-readable output

The b2500 component publishes the cell-voltage JSON blob through a
text_sensor named ``B2500 - 1 - B2500: Cell Voltage``. The blob looks
like:
    {"cells":[3.331,3.449,...],"min":3.331,"max":3.449,"avg":3.412,
     "sum":47.77,"delta":0.118}
The other fields (SOC, capacity, temps) arrive as separate sensor events
on the same stream.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
from typing import Optional

# ---------- LiFePO4 thresholds (see references/lifepo4_thresholds.md) ----------

# Cell delta verdicts (millivolts).
DELTA_HEALTHY_MV = 30
DELTA_MARGINAL_MV = 80

# Per-cell classification thresholds (volts).
# These are RELATIVE to the pack average — at top-of-charge a 14s pack will
# sit around 3.40 V/cell, so an absolute threshold would mis-classify a pack
# resting at 50% SOC.
PEAK_DELTA_FROM_AVG_V = 0.020       # ≥20 mV above avg → "peak" (being bled)
STRAGGLER_DELTA_FROM_AVG_V = -0.030  # ≤−30 mV below avg → "straggler"

# Temperature warning thresholds (°C). LiFePO4 operating range is 0–60 °C.
TEMP_WARN_C = 55
TEMP_CRIT_C = 60

# SSE event names we care about (the b2500 component publishes these).
SENSOR_NAMES = {
    "ble_connected": "B2500 - 1 - B2500: BLE Connected",
    "cell": "B2500 - 1 - B2500: Cell Voltage",
    "soc": "B2500 - 1 - B2500: Battery Level",
    "capacity": "B2500 - 1 - B2500: Battery Capacity",
    "temp_lo": "B2500 - 1 - B2500: Temperature 1",
    "temp_hi": "B2500 - 1 - B2500: Temperature 2",
    "in1": "B2500 - 1 - B2500: In 1 - Power",
    "in2": "B2500 - 1 - B2500: In 2 - Power",
    "out_total": "B2500 - 1 - B2500: Total Power Out",
}

# Message shown when the ESPHome node has lost its BLE link to the B2500.
# In this state all other sensor readings are last-known cached values from
# the last successful poll — silently returning them would lie about what the
# pack is doing right now. The most common cause is the Marstek app holding
# the BLE master role (B2500 only allows one BLE master at a time).
STALE_MSG = (
    "ERROR: ESPHome reports BLE Connected = OFF. All other readings are "
    "stale (cached from the last successful BLE poll).\n"
    "Most likely cause: the Marstek app is currently connected over BLE — "
    "the B2500 only allows one BLE master at a time. Force-close the "
    "Marstek app on your phone (swipe it out of the app switcher) and the "
    "ESPHome bridge will reclaim the link within ~30–60 s. Then re-run."
)


# ---------- SSE harvest ----------------------------------------------------

def harvest_events(host: str, timeout: float) -> dict:
    """Read /events until every key is seen or timeout expires."""
    url = f"http://{host}/events"
    wanted = set(SENSOR_NAMES.values())
    state: dict[str, object] = {}
    deadline = time.monotonic() + timeout
    with urllib.request.urlopen(url, timeout=timeout) as resp:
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
            if name in wanted:
                # text_sensor publishes the JSON blob in "state"; numeric
                # sensors publish their reading in "value".
                if event.get("domain") == "text_sensor":
                    state[name] = event.get("state")
                else:
                    state[name] = event.get("value")
                if wanted.issubset(state):
                    return state
    return state


# ---------- analysis -------------------------------------------------------

def classify_cell(v: float, avg: float) -> str:
    if v - avg >= PEAK_DELTA_FROM_AVG_V:
        return "peak"
    if v - avg <= STRAGGLER_DELTA_FROM_AVG_V:
        return "straggler"
    return "mid"


def verdict(delta_mv: float) -> tuple[str, str]:
    if delta_mv < DELTA_HEALTHY_MV:
        return "HEALTHY", "✅"
    if delta_mv < DELTA_MARGINAL_MV:
        return "MARGINAL", "🟡"
    return "IMBALANCED", "🔴"


def temp_flag(t: Optional[float]) -> str:
    if t is None:
        return ""
    if t >= TEMP_CRIT_C:
        return "🔴 CRITICAL"
    if t >= TEMP_WARN_C:
        return "🟡 warm"
    return "🟢 ok"


def is_charging(in1: Optional[float], in2: Optional[float]) -> bool:
    return (in1 or 0) + (in2 or 0) > 5  # >5 W = real PV input


def is_discharging(out: Optional[float]) -> bool:
    return (out or 0) > 5


# ---------- suggestions ---------------------------------------------------

def build_suggestions(delta_mv: float, soc: Optional[float],
                      charging: bool, discharging: bool,
                      temp_hi: Optional[float],
                      stragglers: list[int], peaks: list[int]) -> list[str]:
    s: list[str] = []
    label, _ = verdict(delta_mv)

    if label == "HEALTHY":
        s.append(
            "Pack is balanced. No action needed. Re-check after a few full "
            "charge cycles to confirm the trend."
        )

    elif label == "MARGINAL":
        s.append(
            f"Delta {delta_mv:.0f} mV is in the marginal band (30–80 mV). "
            "Common for a pack that hasn't seen a long top-of-charge dwell "
            "recently. Recommended: trigger a passive-balance run."
        )
        s.append(
            "How: leave the pack at 100 % SOC with no load and no manual "
            "discharge for 12–24 h. The BMS bleeds high cells at top-of-"
            "charge automatically — there is no BLE rebalance command."
        )

    else:  # IMBALANCED
        s.append(
            f"Delta {delta_mv:.0f} mV is high (>80 mV). One or more cells "
            "are likely weaker, or the pack hasn't been top-balanced in a "
            "while. Schedule a full 24 h passive balance run."
        )
        if len(stragglers) >= 2:
            s.append(
                f"{len(stragglers)} stragglers detected (cells "
                f"{', '.join(str(i) for i in stragglers)}). They sit well "
                "below the BMS balance threshold so passive bleeding will "
                "only narrow the gap, not close it. If delta stays >50 mV "
                "after a 24 h run, those cells are mildly degraded."
            )

    # SOC-conditional advice — voltage-triggered balancing only runs near 100 %.
    if soc is not None and soc < 95 and label != "HEALTHY":
        s.append(
            f"SOC is {soc:.0f} % — balancer will not run until the pack is "
            "near 100 %. Charge to full first (sun or grid feed) before "
            "starting a rebalance run."
        )

    # Steady-state advice for the balance run.
    if label != "HEALTHY" and discharging:
        s.append(
            "Pack is discharging right now. The BMS does not balance during "
            "discharge. Turn off Surplus Feed-in and disable timers in the "
            "Marstek app (BLE writes get reverted by the cloud) so the pack "
            "can sit at rest."
        )

    if label != "HEALTHY" and not charging and not discharging:
        s.append(
            "Pack is at rest — ideal for passive bleed. Once the sun returns "
            "the MPPT will push the low cells up while the BMS still bleeds "
            "the high cells, narrowing the gap from both sides. Leave PV "
            "connected overnight."
        )

    # Temperature flags.
    if temp_hi is not None and temp_hi >= TEMP_CRIT_C:
        s.append(
            f"Temperature {temp_hi:.0f} °C is at/above the BMS critical "
            "threshold. Balancer may have disabled itself. Move the unit "
            "somewhere cooler and re-check."
        )
    elif temp_hi is not None and temp_hi >= TEMP_WARN_C and len(peaks) > 0:
        s.append(
            f"Temperature {temp_hi:.0f} °C is elevated — consistent with "
            "active bleeding. Will subside as the high cells fall below "
            "the BMS stop threshold."
        )

    return s


# ---------- rendering -----------------------------------------------------

def render_report(state: dict) -> str:
    if state.get(SENSOR_NAMES["ble_connected"]) is False:
        return STALE_MSG

    cell_raw = state.get(SENSOR_NAMES["cell"])
    if not cell_raw:
        return (
            "ERROR: No cell-voltage data received. The b2500 component "
            "publishes cell voltages through a text_sensor that may be "
            "disabled by default. Enable it in device.yaml under text_sensor / "
            "b2500 / cell_voltage (disabled_by_default: false) and re-flash."
        )

    try:
        cells_data = json.loads(cell_raw)
    except json.JSONDecodeError as e:
        return f"ERROR: cell voltage JSON could not be parsed: {e}\nRaw: {cell_raw!r}"

    cells = cells_data.get("cells") or []
    if not cells:
        return f"ERROR: cell list empty in payload: {cells_data!r}"

    cmin = float(cells_data.get("min", min(cells)))
    cmax = float(cells_data.get("max", max(cells)))
    cavg = float(cells_data.get("avg", sum(cells) / len(cells)))
    csum = float(cells_data.get("sum", sum(cells)))
    delta_v = float(cells_data.get("delta", cmax - cmin))
    delta_mv = delta_v * 1000

    soc = _to_float(state.get(SENSOR_NAMES["soc"]))
    capacity = _to_float(state.get(SENSOR_NAMES["capacity"]))
    t_lo = _to_float(state.get(SENSOR_NAMES["temp_lo"]))
    t_hi = _to_float(state.get(SENSOR_NAMES["temp_hi"]))
    in1 = _to_float(state.get(SENSOR_NAMES["in1"]))
    in2 = _to_float(state.get(SENSOR_NAMES["in2"]))
    out_total = _to_float(state.get(SENSOR_NAMES["out_total"]))

    label, icon = verdict(delta_mv)
    peaks = [i + 1 for i, v in enumerate(cells) if classify_cell(v, cavg) == "peak"]
    stragglers = [i + 1 for i, v in enumerate(cells) if classify_cell(v, cavg) == "straggler"]
    charging = is_charging(in1, in2)
    discharging = is_discharging(out_total)

    lines: list[str] = []
    lines.append(f"{icon} B2500 CELL HEALTH — verdict: {label}")
    lines.append("")
    lines.append("Pack summary")
    lines.append("-" * 60)
    lines.append(f"  SOC                  : {_fmt(soc, '%', 0)}")
    lines.append(f"  Capacity reported    : {_fmt(capacity, 'Wh', 0)}")
    lines.append(f"  Pack voltage (sum)   : {csum:.2f} V")
    lines.append(f"  Min cell             : {cmin*1000:.0f} mV (cell {cells.index(cmin)+1})")
    lines.append(f"  Max cell             : {cmax*1000:.0f} mV (cell {cells.index(cmax)+1})")
    lines.append(f"  Avg cell             : {cavg*1000:.0f} mV")
    lines.append(f"  DELTA (max − min)    : {delta_mv:.0f} mV")
    lines.append(
        f"  Temperatures         : "
        f"{_fmt(t_lo, '°C', 0)} / {_fmt(t_hi, '°C', 0)} {temp_flag(t_hi)}"
    )
    lines.append(
        f"  PV input             : "
        f"{(in1 or 0) + (in2 or 0):.0f} W "
        f"({'charging' if charging else 'no PV'})"
    )
    lines.append(
        f"  Output power         : {(out_total or 0):.0f} W "
        f"({'discharging' if discharging else 'no load'})"
    )
    lines.append("")

    # Cell table
    lines.append("Per-cell voltages")
    lines.append("-" * 60)
    lines.append(f"  {'cell':>4}  {'mV':>5}  {'Δ avg':>6}  flag")
    for i, v in enumerate(cells, 1):
        mv = v * 1000
        diff_mv = (v - cavg) * 1000
        kind = classify_cell(v, cavg)
        flag = {"peak": "🔴 peak (bleeding)",
                "straggler": "🟢 straggler",
                "mid": ""}[kind]
        lines.append(f"  {i:>4}  {mv:>5.0f}  {diff_mv:>+6.0f}  {flag}")
    lines.append("")

    # Suggestions
    suggestions = build_suggestions(
        delta_mv=delta_mv, soc=soc, charging=charging, discharging=discharging,
        temp_hi=t_hi, stragglers=stragglers, peaks=peaks,
    )
    lines.append("Suggestions")
    lines.append("-" * 60)
    for i, s in enumerate(suggestions, 1):
        lines.append(f"  {i}. {s}")

    return "\n".join(lines)


def _to_float(x: object) -> Optional[float]:
    if x is None or x == "":
        return None
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _fmt(x: Optional[float], unit: str, prec: int) -> str:
    return "n/a" if x is None else f"{x:.{prec}f} {unit}"


# ---------- machine-readable output ---------------------------------------

def build_json_report(state: dict) -> dict:
    if state.get(SENSOR_NAMES["ble_connected"]) is False:
        return {"error": "ble_disconnected", "message": STALE_MSG}

    cell_raw = state.get(SENSOR_NAMES["cell"])
    if not cell_raw:
        return {"error": "no cell voltage data"}
    cells_data = json.loads(cell_raw)
    cells = cells_data["cells"]
    cavg = float(cells_data.get("avg", sum(cells) / len(cells)))
    delta_mv = float(cells_data.get("delta", max(cells) - min(cells))) * 1000
    label, _ = verdict(delta_mv)
    return {
        "verdict": label,
        "delta_mv": round(delta_mv, 1),
        "soc": _to_float(state.get(SENSOR_NAMES["soc"])),
        "capacity_wh": _to_float(state.get(SENSOR_NAMES["capacity"])),
        "temp_lo_c": _to_float(state.get(SENSOR_NAMES["temp_lo"])),
        "temp_hi_c": _to_float(state.get(SENSOR_NAMES["temp_hi"])),
        "min_mv": round(min(cells) * 1000, 0),
        "max_mv": round(max(cells) * 1000, 0),
        "avg_mv": round(cavg * 1000, 0),
        "cells_mv": [round(v * 1000, 0) for v in cells],
        "peaks": [i + 1 for i, v in enumerate(cells)
                  if classify_cell(v, cavg) == "peak"],
        "stragglers": [i + 1 for i, v in enumerate(cells)
                       if classify_cell(v, cavg) == "straggler"],
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--host", default="b2500.local",
                    help="mDNS hostname or IP of the B2500 ESPHome node "
                         "(default: b2500.local)")
    ap.add_argument("--timeout", type=float, default=8.0,
                    help="Seconds to wait for SSE state (default: 8)")
    ap.add_argument("--json", action="store_true",
                    help="Emit machine-readable JSON instead of a report")
    args = ap.parse_args()

    try:
        state = harvest_events(args.host, args.timeout)
    except Exception as e:
        print(f"ERROR: could not reach {args.host}/events: {type(e).__name__}: {e}",
              file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(build_json_report(state), indent=2))
    else:
        print(render_report(state))
    # Non-zero exit on BLE disconnect so callers (cron loggers, CI) notice the
    # sample is stale rather than treating it as fresh data.
    if state.get(SENSOR_NAMES["ble_connected"]) is False:
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
