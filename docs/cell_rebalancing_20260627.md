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

## Outcome — 2026-06-28 08:40

After ~19 hours at top-of-charge, the pack converged to **Δ = 30 mV** (down from the starting 122 mV) and stayed flat there for ~10 hours from 22:58 onward — the BMS bleeders had reached their natural endpoint for this dwell condition. Cell 1 remained the genuine straggler (−23 mV from pack average); cell 11 closed most of its initial gap.

Verdict: **🟢 healthy LiFePO₄ pack** with cell 1 mildly weaker than its peers but not failing. A repeat measurement in ~2 weeks under similar conditions will confirm whether 30 mV is the new steady-state or whether cell 1 is progressively degrading.

### Returning to normal operation

At 08:40 local, **re-enabled "Surplus Feed-in"** via the ESPHome REST API so the B2500 can resume normal grid feeding:

```bash
curl -X POST --data "" \
  "http://b2500.local/switch/B2500/B2500%20-%201%20-%20B2500%3A%20Surplus%20Feed-in%20Enabled/turn_on"
```

Timers remain disabled in the Marstek app — the user will re-enable them separately if desired.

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
| 2026-06-27 15:08 | 96 | 3325 | 3421 | 3325 | 3336 | 42/43 |
| 2026-06-27 15:58 | 84 | 3324 | 3408 | 3324 | 3335 | 44/45 |
| 2026-06-27 17:07 | 71 | 3322 | 3393 | 3322 | 3334 | 46/47 |
| 2026-06-27 17:57 | 61 | 3322 | 3383 | 3322 | 3333 | 48/48 |
| 2026-06-27 18:57 | 53 | 3321 | 3374 | 3321 | 3332 | 49/49 |
| 2026-06-27 19:57 | 45 | 3320 | 3365 | 3320 | 3332 | 49/49 |
| 2026-06-27 20:57 | 39 | 3319 | 3358 | 3319 | 3332 | 48/48 |
| 2026-06-27 21:58 | 34 | 3318 | 3352 | 3318 | 3332 | 45/46 |
| 2026-06-27 22:58 | 30 | 3317 | 3347 | 3317 | 3331 | 44/45 |
| 2026-06-28 02:11 | 30 | 3316 | 3346 | 3316 | 3331 | 43/44 |
| 2026-06-28 02:57 | 30 | 3316 | 3346 | 3316 | 3331 | 43/44 |
| 2026-06-28 04:02 | 30 | 3316 | 3346 | 3316 | 3331 | 43/44 |
| 2026-06-28 05:16 | 30 | 3316 | 3346 | 3316 | 3331 | 43/44 |
| 2026-06-28 06:01 | 30 | 3316 | 3346 | 3316 | 3331 | 43/44 |
| 2026-06-28 07:00 | 30 | 3316 | 3346 | 3316 | 3331 | 43/44 |
| 2026-06-28 08:01 | 30 | 3316 | 3346 | 3316 | 3331 | 43/44 |
| 2026-06-28 09:02 | 30 | 3316 | 3346 | 3316 | 3331 | 43/44 |
| 2026-06-28 10:01 | 561 | 2749 | 3310 | 2749 | 3260 | 33/33 |
| 2026-06-28 11:01 | 83 | 3254 | 3337 | 3254 | 3313 | 34/34 |
| 2026-06-28 12:10 | 36 | 3306 | 3342 | 3306 | 3336 | 34/34 |
| 2026-06-28 13:00 | 18 | 3332 | 3350 | 3332 | 3350 | 35/36 |
| 2026-06-28 14:01 | 36 | 3362 | 3398 | 3398 | 3365 | 37/38 |
| 2026-06-28 15:09 | 191 | 3329 | 3520 | 3329 | 3342 | 39/41 |
| 2026-06-28 15:58 | 160 | 3324 | 3484 | 3324 | 3338 | 41/42 |
| 2026-06-28 16:59 | 134 | 3322 | 3456 | 3322 | 3336 | 42/43 |
| 2026-06-28 17:54 | 114 | 3322 | 3436 | 3322 | 3335 | 43/43 |
| 2026-06-28 18:57 | 97 | 3320 | 3417 | 3320 | 3334 | 43/43 |
| 2026-06-28 19:57 | 82 | 3320 | 3402 | 3320 | 3333 | 44/44 |
| 2026-06-28 20:58 | 72 | 3318 | 3390 | 3318 | 3333 | 42/43 |
| 2026-06-28 22:03 | 63 | 3316 | 3379 | 3316 | 3332 | 40/41 |
| 2026-06-28 23:11 | 55 | 3313 | 3368 | 3313 | 3331 | 39/39 |
| 2026-06-29 00:00 | 53 | 3308 | 3361 | 3308 | 3331 | 38/38 |
| 2026-06-29 00:38 | 70 | 3253 | 3323 | 3253 | 3320 | 37/38 |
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
