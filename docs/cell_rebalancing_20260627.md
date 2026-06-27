# B2500 cell rebalancing run — 2026-06-27

Tracking a top-of-charge passive-balance attempt on the B2500 v2 pack `7C:E7:12:19:A4:94`.

## Why a rebalance

At the moment the ESPHome firmware first read the BMS (13:31 local), the cell delta was **122 mV** — well above the healthy LiFePO₄ top-of-charge target of <30 mV. Two cells (cell 1 and cell 11) were clearly low; the rest sat in a tight band 50–120 mV above them. This is the classic "stragglers" pattern: the BMS's passive balancer hasn't had enough top-of-charge dwell time to bleed the high cells down to match the low ones.

## Initial cell state — 2026-06-27 13:31 local

Captured directly from the `text_sensor.cell_voltage` JSON blob published by the b2500 component.

| Field | Value |
|---|---|
| SOC | 100 % |
| Pack capacity reported | 2240 Wh |
| Pack voltage (sum) | 47.84 V |
| Temperature 1 / 2 | 38 °C / 39 °C |
| Cell min | **3.333 V** (cell 1) |
| Cell max | **3.455 V** (cell 2) |
| Cell avg | 3.417 V |
| **Delta** | **122 mV** |

### Cell map (mV)

| Cell | mV | Note |
|---|---:|---|
| 1 | **3333** | 🔴 straggler #1 — lowest, ~120 mV below peak |
| 2 | 3455 | 🟠 peak |
| 3 | 3383 | |
| 4 | 3444 | |
| 5 | 3447 | |
| 6 | 3445 | |
| 7 | 3455 | 🟠 peak |
| 8 | 3383 | |
| 9 | 3454 | 🟠 peak |
| 10 | 3443 | |
| 11 | **3339** | 🔴 straggler #2 |
| 12 | 3448 | |
| 13 | 3421 | |
| 14 | 3387 | |

The two stragglers are far enough below the pack average to suggest **real cell-level imbalance**, not just measurement noise. If passive balancing can't close the gap below ~30 mV after sustained top-of-charge, those two cells are likely weaker than the rest.

## Method

Passive top-of-charge balancing only runs when:

1. The pack is at or very near 100 % SOC.
2. The pack is **not** discharging.
3. The high cells cross the BMS's per-cell trigger voltage (~3.45 V for LiFePO₄).

The BMS chip dissipates excess charge through internal bleed resistors on whichever cells are above the threshold, slowly pulling them down toward the low cells. With small bleed currents (typically 50–200 mA) closing a 120 mV gap can take **8–48 hours of cumulative balance time**.

The B2500 BLE protocol exposes **no rebalance/equalize command** — see `components/b2500/b2500_const.h` for the full command set. All we can do is create the conditions for the BMS to do its own thing.

### Steps taken

1. **Disabled "Surplus Feed-in"** via the ESPHome REST API so the B2500 won't push energy to the grid:
   ```bash
   curl -X POST --data "" \
     "http://b2500.local/switch/B2500/B2500%20-%201%20-%20B2500%3A%20Surplus%20Feed-in%20Enabled/turn_off"
   ```
   This setting stuck (the Marstek cloud doesn't push it back).

2. **Disabled Timer 1–5** via the Marstek app. Earlier attempts to disable the timers via the ESPHome REST API returned `HTTP 200` but the Marstek cloud reverted the change within ~20 s. Editing in the app saved a new profile to the cloud which now matches the BLE state.

3. **Charge mode set to `LoadFirst`** (also via the Marstek app, side-effect of disabling timers).

4. **No load connected to Out 1 / Out 2** — confirmed via `binary_sensor.out_*_active` reporting `OFF` and `sensor.out_*_power` at `0 W`.

5. **Cell voltage logger** running in the background:
   - Script: `scripts/b2500_balance_log/poll.py` (5-min interval, 24-hour duration).
   - Output: `logs/cell_log_20260627_134906.csv` — one row per poll, 14 cell columns plus summary stats.

This is the entirety of what the host side can influence — the BMS does the rest autonomously.

## Hourly progress

Each row is the cell-log sample nearest the top of the hour. Generate / refresh with:

```bash
.venv/bin/python scripts/b2500_balance_log/render_progress.py \
  logs/cell_log_20260627_134906.csv docs/cell_rebalancing_20260627.md
```

<!-- PROGRESS:START -->
| Hour | Δ (mV) | min (mV) | max (mV) | cell 1 | cell 11 | temp ° |
|---|---:|---:|---:|---:|---:|---:|
| 2026-06-27 13:59 | 114 | 3330 | 3444 | 3330 | 3338 | 39/40 |
| 2026-06-27 14:04 | 114 | 3329 | 3443 | 3329 | 3338 | 39/40 |
<!-- PROGRESS:END -->

### How to read the table

- **Δ (mV)**: max − min cell voltage. Health target after a full balance: under 30 mV.
- **min (mV)** / **max (mV)**: extremes of the 14-cell pack. Min should creep up as the BMS lets the low cells rest; max should creep down as bleeders run.
- **cell 1 / cell 11**: the two known stragglers — these are the cells we're hoping see their gap to the pack average shrink.
- **temp °**: `Temperature 1 / Temperature 2`. Passive balancing dissipates ~50–200 mW per balanced cell; a few °C bump while balancing is active is normal.

### Outcome thresholds

| Δ after 24 h | Verdict |
|---|---|
| < 30 mV | ✅ Healthy pack — BMS works fine, capacity loss minimal. |
| 30–80 mV | 🟡 Marginal — repeat the test in a few weeks; trend should improve. |
| > 80 mV | 🔴 One or more cells are degraded; replacing them is the only firmware-independent fix. |
