# OL Lateral Speed: a pass-protection tiebreaker, mostly for tackles

## The finding in one line
Offensive linemen who move faster in the combine's pass-protection drills allow slightly fewer pressures as rookies. The signal comes mostly from **tackles** and the **five-yard wave drill**. The 40, shuttle, 3-cone and arm length add nothing.

## What's measured
- **Combine trait:** each lineman's top speed (yd/s) in three pass-protection drills. Each is scored against other linemen in the same drill and draft year, then averaged (`ollat_s_max`).

  | Drill | What happens | Typical top speed (yd/s) |
  |---|---|---|
  | Mirror | Shadows a partner side to side | 6.0 (IQR 5.8–6.2) |
  | Five-yard wave | Slides and shuffles following a coach's hand | 7.4 (IQR 7.2–7.6) |
  | Pass-rush drop | Kick-slide drop | 6.1 (IQR 5.8–6.4) |

- **NFL outcome:** **pressure allowed over expected** (`pressure_oe`): the share of pass blocks where he allowed a pressure, minus what you'd expect from how long the QB held the ball, how many rushers he faced, and his line position. Negative = fewer pressures than expected. Linemen need at least 100 pass blocks.
- **Controls:** draft pick (log), undrafted status, NGS athleticism score, combine weight, draft class, T/G/C.

## The numbers

| Check | Result |
|---|---|
| Lateral speed → pressure over expected | **partial r = −0.25**, 95% CI −0.44 to −0.02, n = 89 |
| Direction in each draft class (raw r) | −0.10 (2023), −0.22 (2024), −0.50 (2025) |
| Held-out-class check (prediction error drop) | 12.7% (2023), 8.7% (2024), 9.5% (2025) |
| Placebo: sack rate allowed | +0.11 (not the same pattern) |

### Size of the effect

| Lateral drill speed | n | Pressure rate | vs expected |
|---|---|---|---|
| Slowest third | 30 | 8.6% | +0.5 pts |
| Middle third | 29 | 8.1% | +0.2 pts |
| Fastest third | 30 | 7.7% | −0.4 pts |

About one fewer pressure per 100 pass blocks from slowest to fastest third. That's roughly 5–6 per season for a starter (~600 pass blocks). Modest, which is why it's a tiebreaker.

### What it adds over traditional combine numbers
Same controls, same outcome:

| Measure | Partial r | n |
|---|---|---|
| **Lateral drill top speed** | **−0.25** | 89 |
| 40 | +0.12 | 72 |
| 10-yard split | 0.00 | 72 |
| Short shuttle | +0.08 | 47 |
| 3-cone | +0.11 | 44 |
| Arm length | +0.07 | 89 |

Lateral speed is only loosely related to the 40 (r = −0.38), the NGS athleticism score (0.29), weight (−0.13) and arm length (0.04). It measures something the usual numbers don't.

## Where the headline overstates it
1. **The wave drill does most of the work.** Wave alone: −0.27. Drop: −0.17. Mirror: −0.09. The three drills only loosely agree with each other (r = 0.20–0.37), so averaging them mixes signal with noise.
2. **It's mostly a tackle finding.** Raw r by position: tackles −0.45 (n = 36), guards −0.09 (n = 37), centers +0.16 (n = 16). That fits football sense, since tackles cover the most ground against speed rushers on an island, but the groups get small.
3. **Mirror and wave are reactive drills.** The follow-up study (`transformations/reactive_gap/offense/`) found that direction-change timing in these drills mostly reflects whoever gives the cue. Top speed is less exposed to that than timing, but it's a reason to trust mirror least. Pass-rush drop speed is consistent from rep to rep (r = 0.57, n = 118).
4. **Borderline evidence.** The interval only just excludes zero. Among 603 strict tests it was one of the stronger survivors, but not a standout.
5. **Not original for the competition.** It's close to the host's "Trench play" example prompt ("lateral agility… compared to pass-rush or run-blocking performance"). Use it as a supporting finding, not the hook.

## Examples
- **Troy Fautanu** (T, 2024, pick 20) had the fastest lateral speed in the sample. He allowed pressure on 7.5% of 691 pass blocks, better than expected (−1.1 pts).
- **Peter Skoronski** (G, 2023, pick 11) was among the slowest. He allowed 9.2% over 1,809 blocks, slightly worse than expected (+1.0 pt).
- **Dominick Puni** (G, 2024, pick 86) was also slow, yet beat his expected rate (−1.9 pts). A tiebreaker, not a verdict.

## How the OL drills differ between years
From `analysis/data/combine_tracking.csv`, offensive linemen (T, G, C).

| Drill | Difference | Used in `ollat`? |
|---|---|---|
| Mirror | Named `PASS_PRO_MIRROR_DRILL` in 2023 and `PASS_PRO-MIRROR_DRILL` in 2024–25 | Yes |
| Five-yard wave | Shorter in 2025: about 30 yd in 12 s, against 46–49 yd in 16 s in 2023–24 | Yes |
| Screen | Longer path in 2023: about 28 yd, against 23 yd in 2024–25 | No |
| Deep short pull and long pull | In 2024, 23 of 46 linemen have neither; in 2023, five have no long pull | No |

**Effect on this finding:** `scripts/build_combine_features.py` includes both mirror spellings and scores each drill within its draft year, so linemen are only compared with others who ran that year's version. Don't pool raw wave times, distances or speeds across years. The 2025 wave drill is also a different test from the earlier one, which matters when reading the per-class results.

## Rule for a coach or scout
> For offensive tackles, top speed in the five-yard wave and pass-rush drop drills is a useful pass-protection tiebreaker between similar prospects. The 40, shuttle, 3-cone and arm length tell you nothing extra here.

## Next step before using it in the writeup
Retest it as pre-registered: tackles only, wave + drop only (drop mirror). Report the CI, per-class signs and held-out check for that narrower version.

## Files
Scripts are in `scripts/`; outputs are in `transformations/`.

| What | Where |
|---|---|
| Drill metrics per rep | `scripts/build_combine_features.py` → `transformations/combine_event_metrics.csv`, `combine_player_features.csv` (`ollat_*` columns) |
| OL outcomes (`pressure_oe`, `pressure_rate`) | `scripts/build_outcomes.py` → `transformations/player_outcomes.csv`, `analysis_table.csv` |
| CI, per-class r, held-out check, placebo | `scripts/findings.py` → `transformations/findings_summary.csv`, `report_findings.csv` (row `ol_lateral`) |
| Full test grid | `scripts/screen.py` → `transformations/screen_results.csv` |
| Reactive-drill reliability (mirror/wave) | `transformations/reactive_gap/offense/README.md`, `reliability.csv` |
