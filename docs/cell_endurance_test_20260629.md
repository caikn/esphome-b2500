# B2500 cell-1 endurance test — 2026-06-29

Long, gentle 10-hour 100 W discharge to characterise cell 1's
**steady-state degradation slope** — the missing data point after
yesterday's diagnostics:

- [cell_rebalancing_20260627.md](cell_rebalancing_20260627.md) — 24-h passive top-balance → at-rest Δ 30 mV (absorption-stage)
- [cell_load_test_20260628.md](cell_load_test_20260628.md) — 23-min **400 W stress** test → cell 1 sagged 170 mV (high-current ESR)
- [cell_charge_test_20260628.md](cell_charge_test_20260628.md) — 4 h 18 min full recharge → confirmed knee-crossing at SOC 89%

The 400 W run revealed cell 1's behaviour at extreme current. This run
captures the **opposite end of the load spectrum** — a gentle, sustained
draw at the closest to "normal household use" the B2500 typically sees.

## Why this test matters

The 400 W discharge produced a dramatic but somewhat ambiguous result:
cell 1 dropped 170 mV in 23 min, but most of that came from the
combination of high ESR sag plus knee-proximity at high current.
We can't yet tell whether:

- (A) cell 1's degradation is purely **resistive** (sag scales linearly
  with current → small at 100 W, large at 400 W), or
- (B) cell 1 has lost **bulk discharge linearity** mid-curve (the cell
  loses voltage faster than peers regardless of load).

A 10 h run at 100 W answers this directly. At ~2.3 A pack current,
ESR sag on cell 1 is only ~80 mV. Any **additional** drift beyond
ESR sag, over 10 h, is the capacity-asymmetry signal isolated from
ESR.

## Setup

| Field | Value |
|---|---|
| App configured power | 100 W (Out 2 timer slot) |
| Out 1 (no inverter wired) | 0 W (channel idle) |
| Out 2 delivered (to grid) | ~100 W |
| Battery actually delivers | ~105 W (100 W load + ~5 W idle) |
| Pack current | ~2.3 A (105 W ÷ 46 V) |
| Logger | 20-min `b2500-cell-health` cron job (existing) |
| Start (planned) | 2026-06-29 00:00 local |
| End (planned) | 2026-06-29 10:00 local |
| Duration | 10 h |
| Pack starting SOC | 99 % (after overnight rest from yesterday's full charge) |
| Pack starting capacity | 2217 Wh |

## Pre-test pack state (00:22 local)

The pack had just dropped off the absorption plateau (SOC 100 → 99 %)
when the discharge started. This is **important context**: the cluster
had already snapped onto the flat at-rest LiFePO₄ curve, isolating
cell-1's chemistry-driven offset.

| Cell | mV | Δ vs cluster avg (3322 mV) |
|---|---:|---:|
| 1 | **3257** | **−65** (true straggler) |
| 2 | 3322 | 0 |
| 3 | 3322 | 0 |
| 4 | 3322 | 0 |
| 5 | 3322 | 0 |
| 6 | 3322 | 0 |
| 7 | 3322 | 0 |
| 8 | 3323 | +1 |
| 9 | 3322 | 0 |
| 10 | 3322 | 0 |
| 11 | 3320 | −2 |
| 12 | 3322 | 0 |
| 13 | 3322 | 0 |
| 14 | 3321 | −1 |

- Pack Δ: **66 mV** (entirely cell-1's offset)
- Cluster Δ (excluding cell 1): **3 mV** — essentially perfectly converged
- Temps: 37 / 38 °C
- This is the **most clinically separated** pack state we've seen:
  cell 1 stands alone, cluster is one voltage.

## Expected behaviour (forecast)

### Energy budget

| Quantity | Value |
|---|---:|
| Delivered to grid (10 h × 100 W) | 1000 Wh |
| Battery delivers (incl. ~5 W idle) | ~1050 Wh |
| SOC drop | ~47 % |
| **Expected end SOC** | **~52 %** |

### Cell-1 voltage trajectory under load

At 2.3 A pack current, projected steady-state ESR sag on cell 1 ≈
**80 mV** (from 400 W test: ~33 mΩ × 2.3 A). Mid-discharge on the
LiFePO₄ flat plateau, all cells lose voltage slowly with SOC.
Cell 1's **additional** drift from capacity loss adds another
~30–50 mV over 10 h.

| Marker | SOC | Cluster (under load) | Cell 1 (under load) | Δ vs cluster | Margin to 2900 mV LVC |
|---|---:|---:|---:|---:|---:|
| Start + 1 min | 99 % | ~3320 mV | ~3177 mV | −143 | +277 mV |
| t + 2 h | ~89 % | ~3290 mV | ~3170 mV | −120 | +270 mV |
| t + 5 h | ~76 % | ~3260 mV | ~3155 mV | −105 | +255 mV |
| t + 8 h | ~62 % | ~3240 mV | ~3140 mV | −100 | +240 mV |
| **t + 10 h** | **~52 %** | **~3230 mV** | **~3120 mV** | **−110** | **+220 mV** |

### Verdict criteria (read after the run)

Compare end-of-run cell-1 to the projection:

| End-of-run signature | Verdict |
|---|---|
| Δ cell 1 vs cluster stays between −100 and −150 mV throughout | 🟢 **Bounded ESR**. Cell 1 is degraded but stable. The 400 W test result was current-dominated, not capacity-dominated. RMA case is solid but no urgency. |
| Δ widens steadily past −150 mV by hour 5; reaches −200+ mV by hour 10 | 🟡 **ESR + mid-curve capacity loss**. Cell 1 is losing discharge linearity. Pack DoD must be capped at ~30 % to keep cell 1 above its knee. RMA priority. |
| Δ exceeds −250 mV at any point, or cell 1 voltage approaches 2900 mV | 🔴 **Severe degradation**. Cell 1 hits LVC well before pack SOC reaches 30 %. Immediate RMA / replacement; do not high-current discharge again. |

The first outcome is the most likely given the at-rest behaviour
captured pre-test. Cell 1 is clearly degraded, but yesterday's run
showed it can still hold rest voltage cleanly off the absorption knee.

## Live tracking

The existing 20-min cron job `b2500-cell-health` will continue firing
through the discharge — ~30 samples over 10 h, plenty of resolution.
Key thresholds the operator should watch for:

- **Slope inflection** — Δ cell 1 vs cluster should be steady or
  gradually growing. A sudden acceleration (e.g. > 15 mV/h) means
  cell 1 has hit a mid-curve transition point.
- **Cell 1 below 3000 mV** — early warning; review the run.
- **Cell 1 approaching 2900 mV** — abort the test immediately
  (Marstek app → set Out 2 to 0 W or disable timer).

## Notes on test interpretation

This is a **clean follow-up** to the 400 W stress test because:

1. **Pack starts in its most-converged state** — cluster Δ = 3 mV.
   Any divergence during the run is unambiguously cell-1's signature.
2. **Load level (1.0 C-equivalent) is far below the 400 W test
   level (4.5 C-equivalent)** — isolates capacity from impedance.
3. **Duration covers 47 % of pack capacity** — enough SOC traverse
   to see if cell 1's voltage curve diverges anywhere along the
   plateau, not just at the endpoints.
4. **Test ends at SOC ~52 %** — still well above any worry zone;
   cell 1 should have ample headroom even in the pessimistic case.

After the run, write the per-sample table from the cron JSON
captures (currently going to stdout — pipe to a CSV next time)
and append the verdict section here.

## Files

- This document: `docs/cell_endurance_test_20260629.md`
- Companion 400 W stress test: `docs/cell_load_test_20260628.md`
- Companion charge curve: `docs/cell_charge_test_20260628.md`
- Companion passive balance: `docs/cell_rebalancing_20260627.md`
- Cell-health cron job: `python3 .claude/skills/b2500-cell-health/scripts/cell_health.py`
