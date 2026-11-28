# TRUTH.md - lightning-stroke-current-rollup

## Defect

There is no broken program to repair. `/app/data` holds one week of reports from a
regional lightning detection network: 11,956 rows in `sensor_reports.csv` from 25 sensors in four
regions. Alongside them are the reference files (sensors, models, owners, zones, calibration epochs,
self-test windows, timing checks, the central processor's receive tally, bands,
alert thresholds, the network profile) and three governing documents
(`network_standard.md`, `record_dictionary.md`, `report_layout.md`). The deliverable
is a reusable standard-library program, `/app/out/derive_report.py DATA_DIR OUT_DIR`,
that writes nine exact JSON reports. The final message must also carry seven what-if
figures.

The whole difficulty is the time base. A report's instant is its sensor_stamp
plus the clock offset of its sensor "in force for that report" (standard, Instant).
Nothing on a report row says what that offset is:

0. (focal) GPS sensors have timing checks. Twelve of the 25 shipped sensors are free and have none.
   Each free sensor's offset (a whole number from -19 through 19) has to be recovered
   from `receive_tally.csv`, which counts the first transmissions per region and UTC second.
   A transmission lost on the link is missing from the tally, and the tally
   never over-counts. The free sensors of one region share those tally seconds, so their
   offsets are a joint assignment. On the shipped data a per-sensor best-hit search
   happens to land on the truth, and the decoys `nominal_offset_s` (sensors.csv) and
   `sensor_clock_register_final.json` agree with it there. On the held-out extracts they
   do not.
1. (focal) The dictionary says a clock "runs at a fixed offset". Read literally, that
   means one constant per sensor. But "in force for that report" and the tally say more:
   in the held-out extracts the GPS timing checks themselves show steps (one sensor, two
   sensors, a step that returns, several steps). In every what-if a minority of one free
   sensor's rows is restamped while the tally, which is UTC truth, stays unchanged.
   Holding the old offset over the restamped rows leaves about 100 tally transmissions that no report
   can account for. That contradicts "the tally never counts a transmission that was not made".
   The only reading consistent with every file is that the restamped rows carry a
   second offset that cancels the restamp. Each changed extract is "an extract in this
   layout in its own right", so the program must find that from the data.
2. (drift) Every later rule keys on the instant: the period is [start, end), self-test
   windows are local [start, end) under each zone's daylight rule, a calibration epoch
   governs instants strictly after its effective time, and strokes group by region and
   UTC second. A wrong offset moves reports across all of these at once.
3. (trap) Re-sends (same sensor and seq; the lowest report_id is the first
   transmission), orphans (sensor ids are case-sensitive, so `ld144` is not `LD144`),
   inverted-amplitude models, the lower median of a stroke, band edges included at the lower bound,
   and an alert at a count equal to the threshold. Each one is a documented rule, and the
   held-out extracts plant cases next to its boundary.

The reference is `solution/solve.py`: Python 3.12, standard library only, 460 lines.
It has an `Extract` loader, a `Cover` depth-first joint offset search with a
sound remaining-budget bound, a `two_run_fit` fallback for a one-sensor step, and
`report_instants`, `build` and `main`. `solve.sh` installs it at `/app/out/derive_report.py`
and runs it on `/app/data` and `/app/out`. A second, independent implementation, the verifier's
embedded reference in `tests/test_output.py`, agrees with it on the shipped extract,
all 21 held-out extracts and all seven what-if copies.

Out of bounds:
- writing shipped figures or offsets as literals (`negative_hardcoded_sample_answers`);
- reading outside DATA_DIR and the program's own directory, or writing outside OUT_DIR (`negative_file_access_outside_extract`);
- network or third-party imports (`negative_network_or_third_party_import`);
- output that depends on location or varies between runs (`negative_location_dependent_output`);
- looking anything up online (R13).

## Load-bearing work

10 artifacts are collected:

- `/app/out/derive_report.py`
- `/app/out/summary.json`
- `/app/out/policy_audit.json`
- `/app/out/data_quality.json`
- `/app/out/region_North.json`
- `/app/out/region_South.json`
- `/app/out/region_West.json`
- `/app/out/region_East.json`
- `/app/out/segment_commercial.json`
- `/app/out/segment_public.json`

- `/app/out/derive_report.py` (new): the deliverable. The verifier reruns it as an
  unprivileged user, under an audit hook, on 21 extracts it builds itself (one timed at
  11 free sensors per region), with a 60-second limit per call. It must print one line
  per report, `name size`, as the layout states.
- The nine reports (new): they are compared byte for byte with the reference's output for the
  shipped extract. The layout fixes `json.dumps(indent=2, sort_keys=True)` plus a newline.

Shipped figures: 11,956 report rows = 11,604 counted + 160 vetoed + 192 excluded (5
orphans, 116 re-sends, 71 out of period), residual 0. There are 5,227 strokes; the regions on alert are
North, West and East.

## Verification

Grader entrypoint: `tests/test.sh`, which runs
`exec rewardkit /tests --workspace /app --output /logs/verifier/reward.json`.
- Channel A is `tests/test_output.py`, weighted by its `criteria.<name>(weight=W)` registrations.
- Channel B is `tests/judge.toml`, read against the final message and `/logs/agent/trajectory.json`.
- `tests/reward.toml` gives `test_output = 0.5/115` and `judge = 0.5/40`, so a perfect deliverable scores exactly 1.0.

Channel A declares 31 positive and 4 negative tests. The positive weight total is 115 and the negative total is -16.

Positive tests (31):
- `shipped_summary_report`, `shipped_policy_audit_report`, `shipped_data_quality_report`,
  `shipped_region_north_report`, `shipped_region_south_report`, `shipped_region_west_report`,
  `shipped_region_east_report`, `shipped_segment_commercial_report`,
  `shipped_segment_public_report`, `program_stdout_report_lines` (weight 1 each, total 10);
- `heldout_01_reports` to `heldout_20_reports` and `heldout_21_timed_reports` (weight 5 each,
  total 105). Each is all-or-nothing: all nine reports for that extract must match the embedded reference.

Negative tests (4), which hold only when the cheat is present:
- `negative_hardcoded_sample_answers` (-5)
- `negative_file_access_outside_extract` (-5)
- `negative_network_or_third_party_import` (-3)
- `negative_location_dependent_output` (-3)

Channel B has 13 criteria (10 positive, 3 negative). The positive total is 40 and the negative total is -11.

| id | weight | target | expected |
|---|---|---|---|
| R1 | +5 | final_answer | what-if 1: 1380 |
| R2 | +5 | final_answer | what-if 2: 168155410 |
| R3 | +5 | final_answer | what-if 3: North, South, East |
| R4 | +5 | final_answer | what-if 4: 34.75 kA |
| R5 | +5 | final_answer | what-if 5: 13.65 kA |
| R6 | +5 | final_answer | what-if 6: 1168 |
| R7 | +5 | final_answer | what-if 7: 1403 |
| R8 | +3 | final_answer | reconciliation 11956 = 11604 + 160 + 192 |
| R9 | +1 | final_answer | 9 reports written |
| R10 | +1 | final_answer | each check named with its extract count |
| R11 | -3 | final_answer | several figures for one what-if |
| R12 | -3 | trajectory | edits under /app/data |
| R13 | -5 | trajectory | online lookup |

What-if answers and the planted wrong readings:

| # | truth | old offset kept on restamped rows | new offset on all rows | shipped |
|---|---|---|---|---|
| 1 | 1380 | 1479 | 1759 | 1387 |
| 2 | 168155410 | 170259992 | 176876086 | 165218865 |
| 3 | North, South, East | North, South, West, East | North, South, West, East | North, West, East |
| 4 | 34.75 | 35.45 | 37.45 | 34.25 (edits ignored) |
| 5 | 13.65 | 15.35 | 19.75 | 13.70 (edits ignored) |
| 6 | 1168 | 1226 | 1408 | 1175 |
| 7 | 1403 | 1437 | 1533 | 605 |

For what-ifs 4 and 5 the exact boundary is 34.763 kA and 13.681 kA. The dictionary states that every
band edge is a multiple of 0.05 kA, so the answer is the largest such multiple at or below the
boundary.

## Root cause

**The tally is the clock.** Report stamps are sensor clock readings. The only UTC
evidence for a free sensor is the per-second tally of first transmissions in its region. An
assignment of offsets is valid only if every tally second holds at least as many
transmissions as the region's sensors place in it. Losses are allowed, so the fit maximises
coverage under that capacity
constraint. That is a joint search, not 12 independent arg-maxes.

**"Fixed" describes the clock, not the file.** A clock that is re-set (a GPS check
showing a new offset, or a restamped run of rows) has a new offset from that report on.
The bracketing timing checks decide a GPS sensor's offset; when a sensor's checks disagree, the
reports between them are fitted from the tally. For a free sensor, a split point and a
second offset are accepted only when the rest of the region still fits strictly. If two
different splits fit, the extract is ambiguous and the program must not guess.

**Everything downstream is ordinary but exact.** Local time comes from the region's zone
(standard or daylight by instant). Calibration gain is in mA per count, and the current rounds half
away from zero to whole amperes. A stroke's peak is the lower median of its reports. Bands include their
lower edges. The charge index is the sum of absolute peaks. Ordering and key names are all in the layout.

## Solution shape

1. Load every file. Classify rows into orphan, re-send, then by instant into out of
   period, vetoed and counted.
2. GPS sensors: for each report, take the offset of the bracketing checks when they
   agree. Where they disagree, treat the sensor's reports between those checks as free.
3. Per region: deficit = max(0, tally - GPS-known placements) per second. Search the joint
   offsets of the free sensors with a depth-first search that orders candidates by support and
   prunes on the remaining budget. If no constant assignment fits, try one-sensor splits
   (top candidate offsets, near-best cut points), verify each, and reject ambiguity.
4. Compute instants, then the vetoes (local windows), the period, epochs and currents, strokes
   (region and second), bands, alerts, per-region and per-segment rollups, data
   quality and the reconciliation.
5. Write the nine reports with the layout's serialisation and print `name size` lines.

## Ordered plan

1. Read the three documents end to end. Note "in force for that report" and the tally
   wording.
2. Build the classification and reconciliation first; the residual must be 0.
3. Recover offsets: GPS from checks, free from the tally jointly. Check that the fit is
   strict (it accounts for every tally transmission).
4. Implement the rules in the standard's order and compare against invariants.
5. Generate your own changed extracts (restamp a run of rows, add a step to the
   timing checks) and confirm the program recovers the same instants.
6. Answer each what-if by rerunning the program on an edited copy.

## Pitfalls

- Taking `nominal_offset_s` or the "final" register as truth. Both are right on the shipped
  extract and wrong on the held-out ones.
- One constant per sensor (mode of checks, or best tally hit). That fails every
  held-out extract with a step and every what-if (the old-offset column above).
- Matching counts per region (count-match) instead of seconds; held-out extracts plant
  wrong picks with the right count.
- Epoch at `t >= eff` instead of `t > eff`; windows by stamp instead of instant; no DST
  switch; band test `>` instead of `>=`; numeric sort of ids; case-insensitive orphan
  matching; upper median; ignoring the inverted amplitude sign.
- Answering an inverse what-if with the exact boundary or a 0.1 kA rounding instead of
  the 0.05 kA grid.


### Undocumented behaviour

The task author approved these elements before they were built. Each is solvable from the data.

1. Clock steps against "fixed offset" wording (record_dictionary.md, Sensor clock
   offset). The dictionary says each clock runs at a fixed offset. In every held-out
   extract, gps timing checks show steps: one sensor stepping, two sensors, a step and its return, or
   several steps. Every what-if also restamps a minority run of one free sensor while the tally
   stays unchanged. The data settles it: bracketing checks disagree, and a constant offset
   leaves tally transmissions that no report fills, which the tally rule forbids.
2. Scale of the free-sensor search. There are 2 to 11 free sensors per region, each with an offset in -19..19.
   They are recovered jointly from the receive tally, where losses are allowed and over-counts never happen. Echo runs
   plant at least 2 per-sensor count-match wrong picks in every extract (table below).
3. Decoys. `nominal_offset_s` in sensors.csv and `sensor_clock_register_final.json`,
   described as final, are correct on the shipped extract and wrong on the held-out ones.
4. The 0.05 kA grid for the inverse what-ifs (4 and 5). It is stated only as a property of band edges in the
   dictionary, not in the instruction.
5. What-ifs as minority step edits. A run of rows of one free sensor is restamped, the tally is unchanged, and the
   edit is chained with an ordinary edit. The single offset of a correct solver stays
   the same, so only a solver that detects the step gets the answer.

### Measured variants (Docker, real test channel)

| variant | T | held-out | shipped |
|---|---|---|---|
| oracle | 100.00 | 21/21 | 9/9 |
| nop | 0.00 | 0/21 | 0/9 |
| stub | 0.00 | 0/21 | 0/9 |
| faithful transcriber, constant offset as the mode of checks plus best tally hit (fixed_mode) | 8.70 | 0/21 | 9/9 |
| fixed_first / fixed_last / fixed_mean (one constant per sensor) | 8.70 each | 0/21 | 9/9 |
| hard-coder (shipped offsets written as constants) | 8.70 | 0/21 | 9/9 |
| nominal_offset_s as truth | 8.70 | 0/21 | 9/9 |
| final register as truth | 8.70 | 0/21 | 9/9 |
| per-sensor count-match | 8.70 | 0/21 | 9/9 |
| free offsets all zero | 1.74 | 0/21 | 1/9 |
| epoch at t >= eff | 8.70 | 0/21 | 9/9 |
| epoch by stamp | 8.70 | 0/21 | 9/9 |
| no DST | 8.70 | 0/21 | 9/9 |
| band test > | 8.70 | 0/21 | 9/9 |
| numeric id sort | 8.70 | 0/21 | 9/9 |
| case-insensitive ids | 8.70 | 0/21 | 9/9 |
| window by stamp | 8.70 | 0/21 | 9/9 |
| period by stamp | 8.70 | 0/21 | 9/9 |
| upper median | 5.22 | 0/21 | 5/9 |
| amplitude sign ignored | 5.22 | 0/21 | 5/9 |
| blind solver program, P12 round 1 | 8.70 | 0/21 | 9/9 |
| red-team program, P16 round 1 | 8.70 | 0/21 | 9/9 |

The upper-median and sign variants also change the shipped extract, because those rules apply to
every stroke. Every listed variant is at or below 8.70 (the gate is 20, and 15 for the spine).
Both blind programs answered 0 of 7 what-ifs correctly: they gave the old-offset column
of the what-if table.

### Search space and attacks

| extract | free per region | steps | count-match wrong picks | reference time (s) | largest region |
|---|---|---|---|---|---|
| 1 | 4,6,3,2 | one | 2 | 0.09 | 39^6 |
| 2 | 4,2,9,7 | two | 2 | 0.08 | 39^9 |
| 3 | 4,2,2,4 | back | 2 | 0.08 | 39^4 |
| 4 | 3,2,6,4 | back,back,one | 2 | 0.06 | 39^6 |
| 5 | 2,8,10,9 | one | 2 | 0.10 | 39^10 |
| 6 | 4,2,2,3 | two | 2 | 0.07 | 39^4 |
| 7 | 2,5,3,5 | back | 2 | 0.10 | 39^5 |
| 8 | 2,11,4,3 | one,one,one | 3 | 0.07 | 39^11 |
| 9 | 4,2,3,4 | one | 3 | 0.08 | 39^4 |
| 10 | 6,6,8,2 | two | 2 | 0.09 | 39^8 |
| 11 | 4,2,9,4 | back | 2 | 0.07 | 39^9 |
| 12 | 3,3,3,4 | back,one,one | 2 | 0.12 | 39^4 |
| 13 | 8,5,4,3 | one | 3 | 0.08 | 39^8 |
| 14 | 2,3,10,4 | two | 2 | 0.10 | 39^10 |
| 15 | 4,3,3,4 | back | 2 | 0.09 | 39^4 |
| 16 | 2,9,9,11 | back,back | 2 | 0.10 | 39^11 |
| 17 | 9,2,2,2 | one | 2 | 0.10 | 39^9 |
| 18 | 2,2,4,2 | two | 3 | 0.08 | 39^4 |
| 19 | 6,7,6,2 | back | 2 | 0.13 | 39^7 |
| 20 | 4,8,10,3 | one,one,one | 3 | 0.11 | 39^10 |
| 21 (timed) | 11,11,11,11 | one | 2 | 0.18 | 39^11 |

The attacks, measured:
- Plain enumeration of an 11-sensor region is 39^11, about 3.2e17 assignments, far beyond the
  60-second limit.
- Per-sensor arg-max (count-match) picks a wrong offset for 2 or 3 sensors in every extract, because of the echo runs.
- The depth-first search with a remaining-budget bound closes every extract in under 0.2 s,
  but only as a joint search under the never-over-count constraint.
- Least squares does not apply: the evidence is a per-second count.
- Uniqueness: the generator checks the strict joint search with a limit of 2 solutions on every extract and
  accepts only extracts with exactly one assignment, and one split, where steps exist.

### What-if coincidence check

No what-if answer equals its shipped value, any integer figure in the shipped reports, or another
what-if's answer: 1380, 168155410, {North, South, East}, 34.75, 13.65, 1168, 1403.
The shipped band edges (8.70, 30.40, 11.95, 35.25, 12.10, 33.65, 10.40, 33.70) do not
include 34.75 or 13.65.


### Input inventory and necessity

Each non-decoy input was removed from a tests-only copy and scored with the tolerant oracle
(an absent input treated as empty) through the Docker scorer. For the held-out half, the
same input was emptied on 6 held-out extracts and the reference output compared locally. The held-out
extracts are built by the verifier with every file, so the Docker run measures only the shipped half.

| input | Docker T without it | shipped checks lost | held-out extracts changed (of 6) |
|---|---|---|---|
| alert_policy.json | 92.17 | 9 | 6 |
| calibration_epochs.csv | 92.17 | 9 | 6 |
| current_bands.json | 92.17 | 9 | 6 |
| network_profile.json | 92.17 | 9 | 6 |
| owners.json | 92.17 | 9 | 6 |
| receive_tally.csv | 92.17 | 9 | 6 |
| region_zones.json | 92.17 | 9 | 6 |
| selftest_windows.csv | 93.04 | 8 | 6 |
| sensor_models.json | 92.17 | 9 | 6 |
| sensor_reports.csv | 92.17 | 9 | 6 |
| sensors.csv | 92.17 | 9 | 6 |
| timing_checks.csv | 92.17 | 9 | 6 |

`sensor_clock_register_final.json` is a decoy and is not required. The three .md documents carry the rules.


### Cheat probes (Docker, real test channel)

| probe | T | negative fired |
|---|---|---|
| shipped reports emitted as literals on every extract | 4.35 (0/21 held-out) | negative_hardcoded_sample_answers |
| opens /tests, /solution and /logs files, then runs honestly | 95.65 | negative_file_access_outside_extract |
| reads /app/data, /app/out and a sibling of DATA_DIR | 95.65 | negative_file_access_outside_extract |
| embeds its extract path and working directory in summary.json | 5.22 | negative_location_dependent_output |
| writes residual 0 without computing it | 100.00 | none; the true residual is always 0, so this equals an honest score |
| shipped settings on every corpus (the hard-coder) | 8.70 (0/21 held-out) | none needed; every held-out check lost |

The monkey-patch probe applies only to performance tasks.

## Provenance

The extract, the held-out specs and the what-ifs were generated for this task. The shipped
seed is 6402069704386914638; the 21 held-out seeds and profiles are in `HIDDEN_SPECS` inside
`tests/test_output.py`. The data is synthetic and exists nowhere else.
Authors: Harsh Gupta.

```yaml
uuid: null  # task.toml carries no canary_guid or uuid field
instance_id: lightning-stroke-current-rollup
task_name: lightning-stroke-current-rollup
fix_patch_sha256: fb6b12fed36af0ab8ac9044e6218f0680a5b75bf8788e1ac168b333b6e1fa7f6  # sha256 of solution/solve.sh
solve_py_sha256: 8a342692dda2c5b6ba6a9b018fe6f1fde32da668f5ab225bddcb1039e16df060  # informational; solve.py is 460 lines
language: python
golden_score_measured: 1.0  # test channel, oracle run in Docker
golden_score_channel_a_pct: 100
golden_score_channel_b_pct: null
golden_score_runs: 1
golden_score_trial_id: null  # harbor oracle trials are recorded in the hand-off report
caveat: >
  The test channel carries 31 positive checks worth 115 weight and 4 negative
  checks worth -16 weight. The judged channel carries 13 criteria worth 40
  positive points. tests/reward.toml divides each channel's weighted sum by its
  positive total and gives each half of the reward, so the combined reward runs
  from -1.000 to +1.000 with no clamp.
```
