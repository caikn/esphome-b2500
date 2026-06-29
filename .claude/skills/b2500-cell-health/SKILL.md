---
name: b2500-cell-health
description: Inspect the live cell health of a Marstek B2500 v2 battery storage system over the local ESPHome web_server. Reports SOC, capacity, per-cell mV with peak/straggler flags, pack delta, temperatures, charge/discharge state, and prescriptive remediation suggestions (rebalance run, threshold checks, app-vs-BLE settings). Use whenever the user asks to check, audit, diagnose, or rebalance their B2500 cells — including phrases like "check cell health", "are my cells balanced", "what's the cell delta", "cell voltage status", "B2500 BMS check", "should I rebalance", or asks why one cell is low/high. Requires the b2500 ESPHome component running locally with the `cell_voltage` text_sensor enabled, reachable at `http://b2500.local/events` (override with `--host`).
---

# B2500 Cell Health

## Overview

Pulls live data from a B2500 v2 pack via the ESPHome web_server v3 SSE
stream, evaluates pack balance against LiFePO₄ thresholds, and produces
a verdict plus prescriptive next-step suggestions.

## Quick start

```bash
python3 scripts/cell_health.py
```

Defaults to `http://b2500.local/events` with an 8-second SSE harvest
window. Add `--host <ip-or-name>` for a non-default address and
`--json` for machine-readable output (useful when chaining into another
tool or storing in a log).

The script:

1. Opens the SSE stream and harvests state events for SOC, capacity,
   per-cell voltage JSON blob, temperatures, PV input, and output power.
2. Computes pack delta, classifies each cell (peak / mid / straggler)
   **relative to the pack average** — not against an absolute threshold,
   because the meaningful voltage offset depends on SOC.
3. Renders a verdict (HEALTHY / MARGINAL / IMBALANCED), a per-cell
   table, and a context-aware suggestion list.

Pass the script's output back to the user verbatim or summarise the
verdict, delta, and suggestions section. Do not re-implement the
analysis in the conversation — call the script.

## When the script can't fetch data

- **Connection refused / DNS fail**: the host is wrong. Ask the user
  for the device IP or the ESPHome name (typically `b2500.local`).
- **`ERROR: ESPHome reports BLE Connected = OFF`** (exit code 3): the
  ESPHome node is reachable but its BLE link to the B2500 has dropped,
  so every reading is the last cached value from the prior poll —
  silently reporting them would lie about the live pack state. The most
  common cause is the **Marstek app** holding the BLE master role
  (B2500 only allows one). Tell the user to **force-close the Marstek
  app** (swipe it out of the app switcher, not just background it) and
  re-run after ~30–60 s. Confirm reconnect with
  `curl -s http://<host>/binary_sensor/B2500/B2500%20-%201%20-%20B2500%3A%20BLE%20Connected`
  → `state: "ON"`.
- **`ERROR: No cell-voltage data received`**: the `cell_voltage`
  text_sensor in `device.yaml` is `disabled_by_default: true` (the
  ESPHome default for that field). Tell the user to set it to `false`
  under `text_sensor → b2500 → cell_voltage` and re-flash.
- **Partial state** (script returns before all sensors arrive): bump
  `--timeout` to 15 or 20.

## Interpreting the output

Verdict thresholds (max − min cell voltage):

| Δ | Verdict | Typical interpretation |
|---:|---|---|
| < 30 mV | ✅ HEALTHY | Cells aligned; no action needed. |
| 30–80 mV | 🟡 MARGINAL | A 12–24 h passive balance run is recommended. |
| > 80 mV | 🔴 IMBALANCED | Real imbalance; schedule a full 24 h balance run; one or more cells may be degraded. |

For deeper context — chemistry thresholds, BMS trigger conditions,
the full remediation playbook, app-vs-BLE write quirks, and what each
cell-voltage classification implies — load
[references/lifepo4_thresholds.md](references/lifepo4_thresholds.md).

## When to read the reference

Read `references/lifepo4_thresholds.md` when the user asks any of:

- "Why is cell N stuck low?" or "Why won't this cell budge?"
- "How does the BMS decide when to balance?"
- "Should I unplug the MPPT during a rebalance?"
- "How is SOC computed?"
- "What does 100 % SOC actually mean?"
- The user wants to design or troubleshoot a multi-day balance run.

For a one-off "what's my delta right now" check, the script's output is
sufficient — no need to load the reference.

## Suggestion logic (what the script will recommend)

The suggestion engine is intentionally narrow — it composes lines from
a small set of rules:

- **Verdict-driven**: HEALTHY → no action; MARGINAL → 12–24 h balance
  run; IMBALANCED → 24 h run plus straggler explanation.
- **SOC < 95 %**: warn that the BMS won't balance until near 100 %.
- **Discharging now**: tell the user to turn off Surplus Feed-in (via
  REST — sticks) **and** disable timers via the **Marstek app**
  (BLE writes get reverted by the cloud within ~20 s).
- **At rest, no PV**: explain that the MPPT pushes lows up while highs
  bleed — leave PV connected overnight.
- **Temperature ≥ 60 °C**: flag critical heat and recommend cooling.
- **Temperature 55–59 °C with peaks present**: note it's expected
  bleed dissipation.

If the user asks "why this suggestion?" point them at the matching
section in `references/lifepo4_thresholds.md`.
