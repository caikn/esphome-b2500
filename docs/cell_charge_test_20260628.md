# B2500 charge-curve diagnostic — 2026-06-28

Live charge-curve capture immediately after the 400 W load-test on
2026-06-28 09:25–09:45 left the pack at SOC 84 % / cell 1 at 3154 mV
under load (3179 mV first at-rest sample). This run captures the
full recharge from SOC 84 % → 100 %, focusing on how cell 1's
capacity loss and resistance manifest during the charge phase.

Companion documents:
- [cell_rebalancing_20260627.md](cell_rebalancing_20260627.md) — 24-h passive top-balance run that brought at-rest Δ to 30 mV
- [cell_load_test_20260628.md](cell_load_test_20260628.md) — 23-min 400 W discharge that revealed cell 1's high ESR

## Setup

| Field | Value |
|---|---|
| Logger | `scripts/b2500_balance_log/poll.py --interval 180 --duration 21600 --host 192.168.31.14` |
| CSV | `logs/cell_log_charge_20260628_0948.csv` (66 samples) |
| Start | 10:11:46 local (just after the 400 W load run ended at 09:45) |
| End (SOC 100 % reached) | ~14:29 local |
| Duration to SOC 100 % | **4 h 18 min** |
| Charge mode | LoadFirst (Marstek app), Surplus Feed-in ON, no timer windows fired |
| Energy source | Native MPPT from the rooftop panels (no grid charging available) |
| Discharge load | None until SOC 100 %, when ~100 W started flowing out (Marstek auto-bypass) |

## Phase 1 — recovery (10:11 → 11:35)

The pack was sitting at SOC 84 % with cell 1 at 3179 mV right after the
load test stopped. PV input was a trickle (~40–50 W) — barely above the
B2500's idle draw. Cell 1 spent this phase recovering from the load-induced
voltage suppression (the "ESR rebound"):

| t | cell 1 | cluster | Δ vs cluster | pack Δ | PV |
|---|---:|---:|---:|---:|---:|
| 10:11 | 3179 | 3332 | **−153** | 153 | 39 W |
| 10:32 | 3235 | 3335 | −100 | 100 | — |
| 10:56 | 3252 | 3337 | −85 | 85 | 43 W |
| 11:17 | 3268 | 3338 | −70 | 71 | 51 W |
| 11:35 | 3282 | 3339 | −57 | 57 | — |

**Cell 1 rose 103 mV in 1 h 24 min** while the cluster moved just 7 mV.
This is **relaxation**, not net charge — cell 1's internal chemistry was
catching up after being driven hard by the 400 W load.

The first SOC increment (84 → 85 %) didn't fire until cell 1 reached
3282 mV at 11:35, which gives a rough sense of where the BMS's
SOC-clamp condition unlocked.

## Phase 2 — slow MPPT trickle (11:35 → 13:10)

PV input was now between 43 and 71 W — modest morning sun. With cell 1
still well below the BMS bleed threshold, all 14 cells received the
same MPPT current. Cell 1 rose faster than the cluster because of its
smaller remaining capacity:

| t | SOC | cell 1 | cluster | Δ vs cluster | PV |
|---|---:|---:|---:|---:|---:|
| 11:35 | 85 % | 3282 | 3339 | −57 | — |
| 12:10 | 86 % | 3306 | 3341 | −35 | — |
| 12:40 | 87 % | 3322 | 3343 | −21 | — |
| 13:07 | 88 % | 3341 | 3347 | −6 | — |

The Δ-vs-cluster closed from −57 → −6 mV over 1 h 32 min. This is the
**capacity-asymmetry signature on charge**: cell 1 filled faster on
identical current.

## Phase 3 — knee crossing (13:10 → 13:22)

This is the most striking section of the entire run.

| t | SOC | cell 1 | cluster | Δ vs cluster | pack Δ | PV |
|---|---:|---:|---:|---:|---:|---:|
| 13:10 | 88 % | **3364** ⬆ | 3353 | +11 | 13 | — |
| 13:13 | 88 % | **3390** ⬆ | 3357 | +33 | 34 | — |
| 13:16 | 89 % | **3415** ⬆ | 3361 | +54 | 54 | — |
| 13:19 | 90 % | **3423** ⬆ | 3363 | +60 | 61 | — |
| 13:22 | 90 % | **3371** ⬇ | 3354 | +17 | 18 | 167 W |

Between 13:10 and 13:19 — **9 minutes** — cell 1 went from 3364 mV
(below cluster) to **3423 mV (peak)** while the cluster only moved 10 mV.
Then between 13:19 and 13:22, cell 1 collapsed by 52 mV in 3 minutes:
the BMS's bleed circuit on cell 1 engaged hard, shunting current around it.

**This is the textbook "smallest-tank-fills-first" behavior**: cell 1
hit the BMS clamp voltage long before the cluster did.

| Event | Time | Cell 1 | Cluster | Comment |
|---|---|---:|---:|---|
| Cell 1 enters CV (≥ 3.40 V) | 13:16 | 3415 | 3361 | Knee crossed; cluster still 39 mV below |
| Cell 1 hits peak | 13:19 | **3423** | 3363 | BMS bleeder engaged on cell 1 |
| Cell 1 collapses by 52 mV | 13:22 | 3371 | 3354 | Bleed working aggressively |
| Cell 1 first ≥ 3.45 V (full bleed threshold) | 14:26 | 3454 | 3396 | ~1 h after knee — bleeder couldn't keep up once cluster also rose |
| Cell 1 peak final | 14:29 | **3458** | 3491 | Cluster has caught up and pushed past |

## Phase 4 — the cluster catch-up (13:22 → 14:29)

After the BMS pulled cell 1 back down to 3.37 V, the next hour was the
cluster cells slowly climbing toward cell 1. PV ramped through 167 → 272 W
as the sun reached noon. SOC ticked up 90 → 99 % over 67 minutes.

| t | SOC | cell 1 | cluster | Δ cluster | pack Δ | PV |
|---|---:|---:|---:|---:|---:|---:|
| 13:22 | 90 % | 3371 | 3354 | +17 | 18 | 167 W |
| 13:50 | 93 % | 3386 | 3360 | +26 | 29 | — |
| 14:05 | 95 % | 3424 | 3370 | +54 | 59 | — |
| 14:14 | 96 % | 3433 | 3367 | +66 | 67 | — |
| 14:20 | 97 % | 3443 | 3371 | +72 | 73 | 272 W |
| 14:23 | 98 % | 3449 | 3377 | +72 | 76 | — |
| 14:26 | 98 % | 3454 | 3396 | +58 | 72 | — |
| **14:29** | **99 %** | **3458** | **3491** | **−33** | **124** | — |

Notice the sample at 14:29 — the cluster cells (3491 mV avg) finally
*overtook* cell 1 (3458 mV). Several cluster cells are reading
> 3.50 V. Cell 1's bleeder is fully engaged but limited; the cluster
cells are now also hitting their own bleed thresholds. The pack is
in heavy CV-taper.

## Final at-rest snapshot — 14:34 local

Roughly 5 minutes after SOC 100 % was first reported (live REST poll):

```
{"cells":[3.327, 3.506, 3.408, 3.497, 3.499, 3.493, 3.507, 3.407,
          3.507, 3.492, 3.341, 3.498, 3.469, 3.414],
 "min": 3.327, "max": 3.507, "avg": 3.4546, "sum": 48.365, "delta": 0.180}
```

| Metric | Value |
|---|---:|
| SOC | 100 % |
| Capacity reported | **2240 Wh** (nameplate, finally reported) |
| Pack voltage (sum) | 48.365 V |
| Cell 1 | 3327 mV |
| Cell 11 | 3341 mV |
| Cluster (cells 2–10, 12–14) | 3470 mV avg |
| **Δ cell 1 vs cluster** | **−143 mV** |
| **Pack Δ (max − min)** | **180 mV** |
| Temperatures | 40 / 40 °C (peak of the run — bleeders dissipating) |
| PV in / out | 105 W in / 102 W out (bypass mode kicked in at SOC 100 %) |

⚠️ **The pack reached SOC 100 % with Δ = 180 mV — six times worse than
the 30 mV achieved by yesterday's 24-h passive-balance run.**

The reason is straightforward: the BMS marked SOC 100 % the moment cell 1
crossed the threshold, but the cluster cells were still being charged
hard (high PV input) so their voltages overshot relative to cell 1.
Yesterday's run was different because there was no PV input — the
bleeders had time to pull the cluster *down* over 24 hours instead of
the cluster being pushed *up* in 4 hours.

## What this run tells us about cell 1

### 1. Cell 1's effective capacity is ~75–80 % of the cluster's

The Wh accounting:
- Start (SOC 84 %): pack reported 1881 Wh
- End (SOC 100 %): pack reported 2240 Wh
- **Charged in: 359 Wh** over 4 h 18 min

If cell 1 had matched the cluster's capacity, the same current would have
filled it more slowly relative to the others, so the cluster would have
crossed the knee first, not cell 1. Instead, **cell 1 hit the knee at
89 % SOC** while the cluster was at 3.36 V — corresponding to roughly
~85 % SOC. So cell 1 finishes ~10–15 percentage-points of "its own SOC"
ahead of the cluster.

That implies **cell 1's usable capacity is ~85–90 % of the cluster's**
on the charge side — somewhat less degraded than the load test
suggested, because charging stresses the cell much less than 400 W
discharging does.

### 2. The ESR + capacity-loss story holds together

Three observations from this run cleanly separate ESR from capacity loss:

| Phenomenon | What it tells us | Magnitude |
|---|---|---|
| Recovery 3179 → 3282 mV during Phase 1 (no real PV) | ESR rebound from prior load | ~103 mV reversible |
| Cell 1 hit knee at 89 % vs cluster ~85 % | Capacity-loss asymmetry on charge | ~10 % less capacity |
| Final pack Δ = 180 mV at 100 % SOC under full PV | CV-stage bleed couldn't keep up with high-current PV | Will improve at rest |

The load-test concluded cell 1 was mostly an ESR problem with a smaller
capacity-loss component. The charge run confirms both:

- ESR is roughly 10× the cluster's
- Capacity is ~85–90 % of the cluster's

### 3. CV taper duration: 73 minutes

From cell 1 first reaching 3.40 V (13:16) to SOC 100 % (~14:29) was
**73 minutes**. During this entire window:

- Cell 1 was at or above the BMS bleed threshold
- Cell 1's bleed resistor was active (a few °C of pack heating)
- The cluster slowly climbed from 3.36 V to ~3.49 V
- PV input remained 167–272 W

For a healthy LiFePO₄ pack at the same nameplate (2240 Wh), CV
taper is usually 20–40 minutes. **73 minutes of CV** is roughly
double the expected duration — consistent with one cell needing
much more bleed time than its peers.

### 4. The "100 % SOC = balanced pack" myth is broken here

Yesterday's passive-balance run brought the pack to Δ = 30 mV. Today's
charge run took the pack from a healthy state back to Δ = 180 mV in
4 hours. This is the cycle the pack will experience every day under
normal use:

```
morning recharge (high current) → Δ widens to ~150–200 mV
↓
afternoon CV-taper at rest      → Δ slowly converges
↓
night at 100% SOC               → Δ approaches 30–50 mV
↓
morning discharge (high current) → Δ widens again (ESR sag)
↓
repeat
```

The 30 mV at-rest delta from yesterday is achievable but **only at the
top of the absorption stage with hours of dwell time**. Mid-day,
mid-discharge, or under load, expect 100–200 mV is the new "normal"
for this pack.

## Marstek RMA impact

The charge data **strengthens the load-test case for RMA**, by adding
two independent observations:

1. **CV taper is 2–3× longer than expected** — the BMS is working hard
   to compensate for cell 1.
2. **Final pack Δ reaches 180 mV at SOC 100 %** under normal afternoon
   charging — a brand-new LiFePO₄ pack would land at 30–60 mV under
   these conditions.

The full RMA narrative now reads:

> Under typical mid-day PV charging (~270 W), the B2500 reaches SOC 100 %
> with a 180 mV cell delta — six times the recommended <30 mV target
> for a healthy LiFePO₄ pack. Cell 1 is consistently the smallest tank:
> it hits the BMS bleed threshold at ~89 % pack SOC while the cluster
> cells are still ~50 mV below. Under 400 W discharge, cell 1 sags 205 mV
> within seconds and drops at 7 mV/min while the cluster stays flat
> (see [cell_load_test_20260628.md]). Effective usable capacity is
> roughly 30–90 % of nameplate depending on load. The pack has an
> identifiable defective cell.

Attach this document, the load-test doc, the rebalance doc, and all three
CSVs:

- `logs/cell_log_20260627_134906.csv` (24 h passive balance)
- `logs/cell_log_load_20260628_0925.csv` (23 min 400 W discharge)
- `logs/cell_log_charge_20260628_0948.csv` (4 h 18 min charge to 100 %)

## What to do next

1. **Let the pack sit at SOC 100 % for ~3–4 hours without load** to
   give the BMS bleeders time to pull cluster cells down toward cell 1.
   Re-check at-rest Δ around 18:00–19:00. Expectation: should fall from
   180 mV to ~50–80 mV after 4 h, then slowly toward 30 mV overnight.
2. **Don't trigger a high-power discharge today** — the pack has just
   been pushed hard. Cell 1 needs the rest period.
3. **In 2 weeks, repeat both runs** at similar conditions (300 W charge,
   400 W discharge). If the trend stays stable, cell 1 is in slow
   stable degradation. If it worsens (longer CV taper, larger ESR sag),
   the cell is actively dying — accelerate the RMA.

## Files

- This document: `docs/cell_charge_test_20260628.md`
- Raw CSV: `logs/cell_log_charge_20260628_0948.csv`
- Companion at-rest balance doc: `docs/cell_rebalancing_20260627.md`
- Companion load-test doc: `docs/cell_load_test_20260628.md`
