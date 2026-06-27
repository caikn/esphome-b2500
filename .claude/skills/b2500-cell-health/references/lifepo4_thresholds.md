# LiFePO₄ thresholds & B2500 remediation playbook

Reference for `b2500-cell-health`. Numbers come from the LiFePO₄ chemistry
defaults used in the JK / Daly / B2500-internal class of BMS chips, plus
field observations on B2500 v2 packs.

## Cell voltage milestones (per cell, 14 s pack)

| State | Rest voltage | Meaning |
|---|---|---|
| Over-voltage trip | ≥ 3.65 V | Cell damage zone; BMS hard cuts charge |
| Balance start | 3.40 – 3.45 V | BMS turns bleed resistor ON for this cell |
| Balance stop (hysteresis) | ~3.35 – 3.38 V | BMS turns bleed OFF; ~20–50 mV under start |
| Full-charge "100 %" flag | 3.40 – 3.45 V | First cell to cross this clamps pack SOC to 100 % |
| Mid-charge (flat curve) | 3.20 – 3.30 V | OCV almost flat; voltage useless for SOC |
| Empty-clamp | ~3.10 V | BMS clamps pack SOC to 0 % |
| Under-voltage trip | ≤ 2.50 V | BMS hard cuts load |

Implication: between 20 % and 95 % SOC the voltage is essentially
unchanged. Imbalance is **only visible** at top-of-charge — that's where
this skill's measurements matter.

## Pack-level delta thresholds

| Δ (max − min) | Verdict | What it means |
|---:|---|---|
| < 30 mV | ✅ healthy | All cells aligned. Capacity loss minimal. |
| 30 – 80 mV | 🟡 marginal | Recoverable via a 12–24 h passive balance. |
| > 80 mV | 🔴 imbalanced | One or more cells are likely degraded, or the pack has gone many cycles without a long top dwell. |

A pack mid-discharge will show wider delta from IR drop alone; only
trust the verdict when the pack is at rest or at top-of-charge.

## How the BMS balances (passive only)

The B2500 uses **passive balancing** — small bleed resistors (50–200 mA
typical) wired across each cell through a MOSFET. Conditions for the
balancer to run:

1. **Voltage trigger**: at least one cell ≥ balance-start threshold
   (~3.40 V).
2. **Delta minimum**: max − min above the BMS's noise floor (20–30 mV
   typical) so it doesn't waste energy on measurement noise.
3. **No discharge**: heavy load swamps cell voltage reads via IR drop,
   so balancing is suspended while output power is non-zero.
4. **Temperature in range**: typically 0–55 °C. Outside this, balancing
   stops to avoid heat stacking.

The B2500's protocol exposes **no rebalance / equalize command** —
verified against the full command set in
`components/b2500/b2500_const.h`. There is no firmware path to force
balancing; all the host can do is create the conditions for the BMS
to act.

## SOC estimation refresher

The BMS uses **coulomb counting** (integrating current × time), with
**voltage clamps at the endpoints** as recalibration:

- Mid-range: integrator only — voltage is unhelpful.
- Top: when the **first** cell hits ~3.45 V, SOC is clamped to 100 %.
- Bottom: when the **first** cell hits ~3.10 V, SOC is clamped to 0 %.

Consequence: SOC = 100 % does **not** mean every cell is full. It means
the worst cell triggered the top clamp. The pack's usable capacity is
`min(cell_capacity) × 14` — only as full as its emptiest cell, only as
empty as its fullest cell.

## Field-tested remediation playbook

Apply in order, from least invasive to most.

### Step 1 — Make space for the BMS to balance

| Action | Channel | Reason |
|---|---|---|
| Turn off **Surplus Feed-in** | ESPHome REST (`switch.surplus_feed_in`) | Stops grid push so pack stays at 100 %. This setting **does** stick over BLE — the Marstek cloud does not push it back. |
| Disable Timer 1–5 | **Marstek app** (not BLE) | Marstek cloud silently reverts timer changes written over BLE within ~20 s. Editing in the app saves a new cloud profile. |
| Set Charge Mode = LoadFirst | Marstek app | Side-effect of disabling timers. Reduces unexpected discharge. |
| Unplug Out 1 / Out 2 loads | physical | Confirm via `binary_sensor.out_*_active = OFF` and `sensor.out_*_power = 0 W`. |

After these four, the pack sits at rest at 100 % SOC with no discharge
and (typically) PV trickle-charging into the BMS's clamp. This is the
"balance run" configuration.

### Step 2 — Wait 12–24 h, log the cells

Bleed currents are small. A 100 mV gap takes 8–48 h of cumulative balance
time to close. Hourly per-cell logging is the only way to see whether
the balancer is making progress.

Expected signature of healthy passive balancing:

- **Max cell drops fast** (−10 to −15 mV / h while bleeders are on).
- **Min cell barely moves** — it's below the threshold so its bleeder is off.
- **Temperature rises 5–10 °C** while bleeders run; dissipation evidence.
- **SOC stays at 100 %** because the BMS's clamp keeps it there even as
  individual cells fall.

### Step 3 — Interpret the outcome after 24 h

| Final Δ | Conclusion | Next step |
|---:|---|---|
| < 30 mV | Pack is healthy. The previous high delta was just "needed top-balance time". | Repeat in a few months. |
| 30 – 80 mV | Marginal. Stragglers are 2–3 % smaller than the rest — normal aging. | Repeat the run in 2–4 weeks; trend should stay flat or improve. |
| > 80 mV after a full 24 h run | One or more cells are degraded. Passive balancing cannot fix capacity loss, only align endpoints. | Pack is still usable but at reduced effective capacity. Cell replacement is the only fix — out of scope of firmware. |

### Step 4 — Cells that won't budge

If a low cell stays > 30 mV below the next-lowest cell after 24 h of
balancing, it is **mildly degraded**, not "stragglering". Passive
balancing pulls highs down toward lows; it does not raise lows. To raise
a low cell you need **PV current flowing in** while the high cells are
being clamped — that pushes new charge through the pack, and since the
high cells can't absorb more (BMS is bleeding them), the low cells take
the difference.

This is why "leave the MPPT plugged in tomorrow morning" is the
recommended end of a balance run, not "unplug it":

- Pack rests overnight → high cells settle below threshold, BMS bleed turns off.
- Sun returns → MPPT pushes ~5–50 W into the pack.
- High cells immediately re-cross 3.45 V → BMS bleeds them.
- Low cells absorb the through-current → their voltage rises.
- Gap narrows from **both sides**.

## What the cell-voltage JSON blob looks like

The b2500 component publishes one text_sensor (`text_sensor.cell_voltage`,
disabled by default) carrying:

```json
{
  "cells": [3.320, 3.363, 3.339, 3.357, 3.357, 3.360, 3.363,
            3.339, 3.362, 3.359, 3.332, 3.360, 3.350, 3.340],
  "min": 3.320,
  "max": 3.363,
  "avg": 3.350,
  "sum": 46.90,
  "delta": 0.043
}
```

If the `cell_voltage` text_sensor is missing from `device.yaml`, it must
be enabled (set `disabled_by_default: false`) and the firmware re-flashed
for this skill's `cell_health.py` script to work.

## ESPHome web_server v3 quirks (recap)

- URL path: `{domain}/{device-name}/{full-entity-name}/{action}` — use
  the SSE `name_id` field, **not** the slug from the `id` field.
- Empty POST bodies need `Content-Length: 0` — use `curl -X POST --data ""`.
- Per-domain action query params differ (`switch`: none, `number`:
  `?value=`, `time`: `?value=HH:MM:SS`, `select`: `?option=`).
- HTTP 200 only means the BLE write was queued. Marstek cloud reverts
  some settings within ~20 s (timers, DoD, discharge profile).
  `surplus_feed_in_enabled` and `b2500.reboot` are confirmed to stick.

Full details in the project's `CLAUDE.md`.
