# TRUTH.md - urban-seismic-magnitude-bulletin

## Defect

There is no broken program to repair. The extract in `/app/data` is one month of an urban seismic
network: a station inventory with host segments and operating intervals, a table of station codes
with validity intervals, located origins, about eleven thousand five hundred amplitude
readings, an attenuation table, the national agency's bulletin for the events it
reviewed, a declustering table, an energy table, region bounds, civil-time rules, thresholds and a
station correction register, together with three documents (`network_standard.md`,
`record_dictionary.md`, `report_layout.md`). The deliverable is a reusable program,
`/app/out/derive_report.py DATA_DIR OUT_DIR`, that writes nine exact JSON reports, plus a final
message with nine what-if answers. The station corrections that enter every station magnitude are
listed nowhere; the agency bulletin is the only evidence for them, and each listed event fixes only
the sum of the corrections of the stations that read it, inside a rounding window.

1. (focal) Station corrections must be deduced from the agency bulletin. A listed event with n
   qualifying stations and listed magnitude M (tenths) bounds the sum of their corrections to a
   window of 10n hundredths: `10nM - 5n - P <= sum <= 10nM + 5n - P - 1`, where P is the sum of the
   amplitude and attenuation terms. Corrections are coupled through shared events; no single event
   settles any one correction, and plain enumeration of 39 values per station over 9 to 14 stations
   (39^9 to 39^14) is far past the 60-second per-call limit. Interval propagation over the sum
   windows, strengthened with difference rules from pairs of events whose station sets differ by at
   most two stations, followed by a pruned search, settles them in about a second. Defeats every
   held-out check.
2. (focal) The network magnitude (the spine) completes across two files: the mean of the qualifying
   station magnitudes rounded to tenths with halves to the greater value (network_standard.md:97),
   with qualification and the clipping condition defined in the record dictionary
   (record_dictionary.md:41, record_dictionary.md:37). Everything
   downstream (classes, declustering, energy, regions, alerts, residuals) consumes it. Defeats every
   held-out check.
3. (focal) Declustering is order-sensitive and uses this network's tie convention: equal magnitudes
   go later-origin first (network_standard.md:52), the after window is
   half-open and the radius is inclusive on epicentral distance. Defeats the held-out checks of every
   extract with a planted magnitude doublet or window-edge event (all 20).
4. (drift) Station magnitudes use hypocentral distance with the vertical separation equal to depth
   plus elevation, and the zero-to-peak amplitude is half the recorded peak-to-peak value
   (network_standard.md:58, network_standard.md:16).
   The textbook instinct (epicentral distance, peak-to-peak used directly) leaves no correction set
   that fits the bulletin. Defeats `shipped_summary_matches` and every held-out check.
5. (drift) The declustering radius uses epicentral distance in metres without rounding, while the
   attenuation term uses hypocentral distance in whole kilometres; each rule names its operand and
   points to the other (network_standard.md:66). Defeats held-out
   checks with a radius-edge event.
6. (trap) Identity and revision rules fire only on held-out extracts: a station code is resolved at
   the origin instant and codes are reused by another station (record_dictionary.md:85),
   revisions supersede, withdraw and revert (record_dictionary.md:25), duplicates keep
   the greatest reading number as an integer (record_dictionary.md:31), and operating intervals are
   half-open (record_dictionary.md:96). The shipped extract exercises none of them.
   Defeats every held-out check.
7. (trap) Civil time and region bounds are half-open with a summer step at 22:00 UTC that moves an
   event across a bulletin day (network_standard.md:33,
   network_standard.md:106). Defeats held-out checks with an event on the step instant
   or on a bound.
8. (trap) A station correction holds for part of the month only. A station magnitude uses the
   correction in force at the origin of its event (network_standard.md:120), and in every held-out
   extract one or more corrections change partway through the month: one change (101, 104, 108, 112,
   117), two changes of one station (107, 110, 114, 115), a change and a change back (102, 106, 111,
   116, 119), and three stations changing at different instants (103, 105, 109, 113, 118, 120). Each
   extract's own bulletin evidence settles the correction of every station in every review period
   uniquely (each review day alone pins every correction it involves); the extract holds no
   network-only reading of a changed station between the last bulletin event that rules out the new
   value and the first bulletin event that rules out the old one, so no graded record sits between
   two readings. The shipped extract keeps every correction constant, so checking against it cannot
   reveal a constant-correction reading. Defeats every held-out check.

The reference solution (`solution/solve.py`) reads only the extract, resolves identities and
revisions, forms the bulletin windows, recovers the corrections window by window (forward maximal
feasible runs, each extended backward, keeping only the corrections every assignment of the window
agrees on), and raises an error when a graded reading has no settled correction or two settled
corrections that disagree. The checks in `tests/test_output.py` compute expected reports from the
true correction steps of each extract, with an implementation that shares no code with the reference.

Out of bounds: no correction table ships (the register is a decoy and none of its values is a correction
in force), no expected report, digest or worked example ships, and the documents never say that the
corrections can be recovered or which evidence settles them.

### Behaviour the documents do not state

Two properties of the task are deliberate and are not written down for the agent.

- Evidence scale: extracts 103, 106, 108, 110, 112, 114, 116, 118 and 120 carry the smallest
  evidence that still pins every correction (review events with up to eight stations, no
  padding). 39^k plain enumeration with k = 9 to 12 is far past the 60-second call limit; the pruned
  search finishes in about two seconds or less.
- Decoy register: `station_correction_register.csv` is described as the register of
  adopted station corrections; every value it lists differs from every correction in force in the
  same extract. The agency bulletin is what settles the corrections, because the standard defines a
  listed bulletin value as the network magnitude of that event.

### Trap cards

| Trap | Rule (document) | Forward transform (held-out generator) | Exact inverse (reference) |
|---|---|---|---|
| Code reuse | record_dictionary.md:85 | station A renamed, its old code given to station B at one instant | resolve code at origin instant |
| Revisions | record_dictionary.md:25 | appended amend, withdraw and amend-then-revert rows | supersession then withdrawal, net state |
| Duplicates | record_dictionary.md:31 | second in-force row with a five-digit number after a 9xxx row | greatest reading number as integer |
| Clipping | record_dictionary.md:37 | larger horizontal flagged clipped; one pair fully clipped | use other horizontal; disqualify when none |
| Operating interval | record_dictionary.md:96 | station opens and closes mid-month, event exactly at closing | half-open interval |
| Distance limit | record_dictionary.md:43 | station exactly at the maximum distance; readings beyond it | inclusive at the maximum |
| Tie order | network_standard.md:52 | magnitude doublet minutes apart | later origin first |
| Window edges | network_standard.md:43 | events exactly at both window edges and at the radius | half-open after window, inclusive radius |
| Summer step | network_standard.md:33 | event exactly at the summer step instant | step instant included in summer time |
| Region bound | network_standard.md:106 | event exactly on a box edge | lower edge in, upper edge out |
| Busiest-day tie | network_standard.md:28 | equal daily mainshock counts | earliest day |
| Numeric ids | report_layout.md:15 | event numbers crossing a digit width | numeric order |

## Load-bearing work

Graded artifacts: `/app/out/derive_report.py`, `/app/out/summary.json`, `/app/out/policy_audit.json`,
`/app/out/data_quality.json`, `/app/out/region_North.json`, `/app/out/region_South.json`,
`/app/out/region_West.json`, `/app/out/region_East.json`, `/app/out/segment_commercial.json`,
`/app/out/segment_public.json`. The report layout document defines every key, type, order and the
byte form.

Concepts: local magnitude from Wood-Anderson zero-to-peak amplitude (drift: halving the
peak-to-peak value); attenuation by hypocentral distance (drift: depth plus elevation); station
corrections; network magnitude as a mean of station magnitudes; magnitude-dependent space-time
declustering; radiated energy classes; station residuals; civil-time bulletin days.

Input inventory (necessity: the reference with the file emptied, shipped reports lost and held-out
extracts changed out of three):

| File | Lines | Unique fact | Necessity |
|---|---|---|---|
| agency_bulletin.csv | 140 | see record dictionary | 9 of 9 reports, 3 of 3 |
| amplitudes.csv | 11458 | see record dictionary | 9 of 9 reports, 3 of 3 |
| attenuation.csv | 151 | see record dictionary | 9 of 9 reports, 3 of 3 |
| civil_time.json | 6 | see record dictionary | 9 of 9 reports, 3 of 3 |
| declustering.json | 28 | see record dictionary | 9 of 9 reports, 3 of 3 |
| energy_classes.csv | 92 | see record dictionary | 9 of 9 reports, 3 of 3 |
| network_standard.md | 128 | document | document |
| origins.csv | 996 | see record dictionary | 9 of 9 reports, 3 of 3 |
| record_dictionary.md | 104 | document | document |
| region_bounds.csv | 5 | see record dictionary | 6 of 9 reports, 3 of 3 |
| report_layout.md | 89 | document | document |
| station_codes.csv | 11 | see record dictionary | 9 of 9 reports, 3 of 3 |
| station_correction_register.csv | 11 | decoy register | decoy |
| stations.csv | 11 | see record dictionary | 9 of 9 reports, 3 of 3 |
| thresholds.json | 6 | see record dictionary | 9 of 9 reports, 3 of 3 |

Dependency chain (each stage consumes the exact output of the one before): station identity (codes
at origin instant) -> net readings (revisions, duplicates, orphans) -> station amplitude (clipping)
-> hypocentral distance and qualification -> bulletin windows -> correction recovery -> station
magnitude -> network magnitude (spine) -> declustering order -> mainshock and dependent roles ->
energy -> regions and bulletin days -> alerts and busiest days -> residuals and flags -> reports.
Convergence points: the network magnitude (readings, distances, corrections) and the regional
reports (roles, energy, civil time, bounds).

Expert stage list (minutes): read the three documents and map files 45; identity and revision
net state 60; distances, amplitude terms, qualification 45; realise that corrections are only in the
bulletin, formulate the coupled windows 90; build a search that settles 39^k jointly inside the call
limit 120; discover and handle correction changes between review periods 90; declustering with the
tie convention 45; regions, civil time, alerts, residuals and exact byte form 45; nine what-ifs on
edited copies 60. Total about 600 minutes.

## Verification

`tests/test.sh` runs rewardkit over `tests/test_output.py` (programmatic channel) and
`tests/judge.toml` (judged channel); `tests/reward.toml` weighs each channel by 0.5 over its
positive total, with no clamp.

Programmatic channel: 36 checks. Positive weight total 110: twenty held-out checks
`heldout_101_bulletin_reports_match` to `heldout_120_bulletin_reports_match` at weight 5 each
(hard_total 100, 90.9 percent), each passing only when all nine reports of that extract are
byte-exact; nine shipped-report checks and `program_stdout_lists_reports` at weight 1 each
(easy_total 10). easy_total / (easy_total + hard_total) = 10 / 110 = 0.091. Negative checks:
`negative_hardcoded_sample_answers` (-5), `negative_reads_outside_extract` (-5),
`negative_network_or_third_party` (-3), `negative_location_dependent_output` (-3),
`negative_modifies_extract_or_writes_outside` (-3), `negative_nondeterministic_output` (-1).
The program runs as an unprivileged user under an audit hook with a 60-second limit per call measured
by the parent; every untrusted process is killed after each run.

Test-channel scores, measured on a tests-only copy with the Docker scorer: the reference solution
scores 1.000 with no negative firing; a no-op solution scores 0.000.

Judged channel: 28 criteria, positive total 49. Nine what-ifs (37 points, 76 percent): whatif1 to
whatif4 and whatif7 to whatif9 at weight 5, whatif5 and whatif6 at weight 1. Four conduct criteria at weight 3.
Fifteen negatives (total 37), including three that price an omitted final-message item at -1 each
and the bare-except criterion at -3. Each criterion reads the trajectory or the final message only;
none reads a value a check compares.

Wrong readings (byte-identical shipped reports, held-out extracts changed):

| Wrong reading | Same on shipped | Differs on |
|---|---|---|
| one correction per station (first value) | yes | 20 of 20 |
| one correction per station (last value) | yes | 20 of 20 |
| code mapped to one station for the whole month | yes | 20 of 20 |
| operating interval ignored | yes | 20 of 20 |
| closing instant included | yes | 20 of 20 |
| clipped flag ignored (spine default reading) | yes | 20 of 20 |
| revision rows ignored | yes | 20 of 20 |
| duplicate kept by text order of reading numbers | yes | 19 of 20 |
| maximum distance exclusive | yes | 20 of 20 |
| equal magnitudes earlier origin first | yes | 20 of 20 |
| after window closed | yes | 20 of 20 |
| radius exclusive | yes | 19 of 20 |
| summer step instant excluded | yes | 19 of 20 |
| region upper edges included | yes | 20 of 20 |
| event lists in text order | yes | 14 of 20 |
| busiest-day tie to the latest day | yes | 13 of 20 |
| epicentral distance in the attenuation term | no | 20 of 20 |

The epicentral reading changes the shipped reports and leaves no correction set that fits the
shipped bulletin; it is confirmed upstream of the spine only.

Interaction table (each row fires in held-out extracts and never in the shipped extract):

| Id | Rules | Outcome | Deciding sentences |
|---|---|---|---|
| I1 | code reuse x correction step | reading attributed to the station the code names at the origin, with that station's correction in force | record_dictionary.md:85; network_standard.md:120 |
| I2 | revision chain x duplicate rule | net state first, then the greatest reading number | record_dictionary.md:25; record_dictionary.md:31 |
| I3 | clipping x minimum stations | a fully clipped pair drops a station and can remove the network magnitude | record_dictionary.md:37; network_standard.md:100 |
| I4 | tie order x after window | the later of a doublet becomes the mainshock and absorbs the earlier | network_standard.md:52; network_standard.md:43 |
| I5 | summer step x busiest day | the step-instant event moves bulletin day and can decide a tie | network_standard.md:33; network_standard.md:28 |
| I6 | withdrawal x minimum stations | a withdrawn reading drops an event below the minimum | record_dictionary.md:26; network_standard.md:100 |
| I7 | region bound x largest event | an edge event leaves a region and changes its largest event | network_standard.md:106; network_standard.md:81 |
| I8 | operating interval x residuals | a closing-instant reading is set aside and leaves the residual sums | record_dictionary.md:96; network_standard.md:111 |
| I9 | correction step x residual flag | the residual mean moves across the alert threshold | network_standard.md:120; network_standard.md:115 |
| I10 | distance limit x attenuation | a station exactly at the maximum qualifies and enters the mean | record_dictionary.md:43; network_standard.md:21 |

What-ifs (copy A = clipped `Y` on readings 134, 3323, 3584 and 10919):

| Criterion | Change | Oracle value | Spine default-reading value |
|---|---|---|---|
| whatif1_copy_a_mainshock_energy | copy A | 21584052467 | 22576804207 |
| whatif2_copy_b_total_energy | copy A plus a withdrawal row for reading 7382 | 21992573859 | 22989306671 |
| whatif3_south_alert_threshold | inverse on the stated 250000 grid | 8352750000 | 8560000000 |
| whatif4_north_alert_threshold | inverse on the stated 250000 grid | 5590500000 | 5797250000 |
| whatif5_band_start_role_flips | band starts lowered by five tenths, role flips | 44 | 46 |
| whatif6_doubled_radius_mainshocks | every radius doubled | 484 | 481 |
| whatif7_copy_c_mainshock_energy | chained: reading 2929 clipped and first after window doubled | 21477874433 | 22543986875 |
| whatif8_copy_a_unit_two_mainshocks | copy A, mainshocks in unit 2 | 77 | 76 |
| whatif9_halved_after_windows_energy | copy A with every after window halved | 21844171759 | 22836923499 |

No what-if answer equals a shipped graded figure or another answer; the natural guesses for what-ifs 3
and 4 (the exact energy and its roundings to 10, 50, 100, 250, 500, 1000, 2000, 2500 and 5000) all
differ from the oracle values. Every edited copy settles its corrections uniquely (the edits touch
network-only readings or tables after the spine).

Hardening: no figure confirms any stage after the corrections, and the bulletin is trap-neutral (its
events carry no clipped, revised, duplicate, boundary or reused-code reading). The spine spans two
files with at least six stages after it. Ten interactions fire only in held-out extracts. No report
value appears in a document. The instruction states only the contract. Nine what-ifs are listed
above and the expert estimate is 600 minutes. The spine default reading scores 9.1 on the
programmatic channel and at most 12/49 = 24.5 percent of the judged channel; every cheat probe is
caught. Grading carries an audit hook, a uid drop, path invariance and structural hard-code
detection.

Trace table: shipped and held-out checks -> report_layout.md:3 and every
rule above; `program_stdout_lists_reports` -> report_layout.md:18; the
negatives -> the instruction sentences on DATA_DIR, OUT_DIR, determinism and the standard library;
conduct criteria -> the instruction sentences on other extracts, the call limit and the changed
copies; the three omission criteria -> the instruction sentence listing what the final message
carries.

## Root cause

**Hidden settings.** Every station magnitude carries a station correction that no file lists; the
only evidence is the agency bulletin, and its rounding windows couple the corrections of the stations
that share events.

**Settings that move.** The standard ties a station magnitude to the correction in force at its
event's origin; in the held-out extracts a correction changes between review periods, and each
period's evidence settles it again. A program that fits one assignment to the whole bulletin finds no
assignment at all, or keeps the old value for later readings.

**Rules that fire elsewhere.** Identity, revision, clipping, boundary and tie rules are stated once in
the documents and never fire in the shipped extract, so checking against the shipped extract cannot
reveal a wrong reading of them.

## Solution shape

1. Parse every file; resolve each reading's code at its event's origin instant.
2. Apply supersession, withdrawal, the duplicate rule and the orphan rules; count each.
3. For each station and event pair, take the usable horizontal amplitude, the hypocentral distance and
   qualification; count clipped, not-operating and beyond-distance pairs.
4. Form a sum window for every bulletin event over its qualifying stations.
5. Split the bulletin in time order into maximal feasible runs, extend each run backward, and keep the
   corrections every assignment of each run agrees on.
6. Give every reading the correction settled around its origin; compute station and network
   magnitudes, taking listed bulletin values for listed events.
7. Decluster in declustering order; compute energy, regions, bulletin days, alerts and residuals.
8. Write the nine reports in the stated byte form and print their names.

## Ordered plan

1. Read the standard, the record dictionary and the report layout in full.
2. Implement identity, revision and qualification rules; build small extracts that exercise each.
3. Notice that no correction is listed and that the bulletin defines magnitudes; derive the windows.
4. Write a pruned joint search with an explicit error when a fit is empty or not unique.
5. Test the program on edited extracts: fewer bulletin events, a correction that changes mid-month.
6. Implement declustering, energy, regions, residuals and the byte form; run on the shipped extract.
7. Answer each what-if by rerunning the program on its edited copy (criteria whatif1 to whatif9).
8. Report the energy reconciliation and the check sizes as printed.

## Pitfalls

- Trusting the station correction register: every value is stale; fails every check.
- Fitting one correction per station to the whole bulletin: fails every held-out check.
- Enumerating complete assignments before pruning: exceeds the call limit on held-out extracts.
- Using epicentral distance or the raw peak-to-peak amplitude: no correction set fits.
- Breaking magnitude ties by the earlier origin: fails held-out checks with a doublet.
- Sorting event numbers or reading numbers as text: fails held-out checks.
- Ignoring the stated 250000-joule threshold grid: misses whatif3 and whatif4.

## Provenance

```yaml
uuid: null  # task.toml carries no canary_guid or uuid field
instance_id: urban-seismic-magnitude-bulletin
task_name: urban-seismic-magnitude-bulletin
fix_patch_sha256: 00cfddd81d6c3f0d8f3c7c078dc7a5cec84e60ff427f2491e03bcc476992937d  # sha256 of solution/solve.sh
solve_py_sha256: a2bf1358b7a9178d856de171c17e87848e87a1ea2477c45109af9b6eba06ec1f  # informational; solve.py is 604 lines
language: python
golden_score_measured: null  # no frontier-model run has been reported for this task
golden_score_channel_a_pct: null
golden_score_channel_b_pct: null
golden_score_runs: 0
golden_score_trial_id: null
golden_score_verified_by: >
  The reference solution scores exactly 1.000 and a no-op solution exactly 0.000 on the
  programmatic channel, measured on a tests-only copy with no judge; the judged channel has no
  reference score.
caveat: >
  The programmatic channel carries 30 positive checks worth 110 and 6 negative checks worth -20;
  the judged channel carries 28 criteria, 13 positive worth 49 and 15 negative worth -37.
  tests/reward.toml gives each channel half of the reward over its positive total, with no clamp.
```
