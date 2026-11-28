# TRUTH.md - hodoscope-hit-energy-rollup

## Defect

A muon hodoscope stack is read out by DAQ crates. Every scintillator panel stamps its hits with its own clock. Reducing a run means placing every hit on the reference timeline first, because the gain epoch in force, the veto status, the band, the ranking and the order-sensitive checksum all depend on the hit's instant. The deliverable is a standard-library reducer at `/app/out/optimize.py` with `aggregate(events_path, rules_path)`, an `EVENTS_CSV RULES_JSON` command line that prints one canonical result line, and a `DATA_DIR OUT_DIR` command line that writes nine reports. It must give exact results on held-out runs in the shipped layout, finish each call within 60 seconds, and use at most 0.70 of a slow baseline's median CPU time on a large run.

The work that decides the score:

1. (focal) **PPS-probed panel clocks.** A probed panel's offset is read from its PPS pulses (`pulse_stamp - ref_stamp`). In every held-out run at least one probed panel's offset changes partway through the run, and the pulses show the change only through their dated reference stamps. A hit takes the offset of the pulse segment that brackets its own instant. Reading one offset per panel (first pulse, median, mode, the commissioning column or the register) is exact on the shipped runs and wrong on every held-out run. Defeated checks: `held_out_run_report_01` to `held_out_run_report_19`, `large_run_report_exact`, `large_run_relative_cpu`.
2. (focal) **Probe-less panel clocks.** Panels with no PPS rows are settled jointly, per crate, by the crate tally: under the true offsets every tallied second receives at least its recorded count of hits, because readout loses hits and never invents them. Each held-out run leaves 5 to 11 probe-less panels (18 in the large run, 11 of them in one crate) with offsets from -19 to 19, and plants echo runs, where a wrong offset of one panel lands its hits on another panel's genuine seconds while its own seconds lose hits to dead time. A per-panel count-match therefore picks a wrong offset on exactly 2 panels of every held-out run, and only the coverage constraint, solved jointly, refutes it. Defeated checks: the same twenty held-out checks.
3. (drift) **An offset that moves within the run.** The documents call each offset fixed for the run. In the held-out runs the probed offsets step: one change, two changes, a change and a change back, or several panels changing at different instants, the four kinds rotating over the twenty runs. Defeated checks: all twenty held-out checks.
4. (trap) **Resync stamps.** A hit flagged `resync` carries a stamp taken on the reference clock; its instant is the stamp as it stands, and it never enters a crate tally. The rule needs two files: the Clock section of `array_standard.md` defers to the record dictionary, which defines the flag. On the shipped runs every resync hit sits on a panel whose offset is 0, so the reading that subtracts the offset anyway is exact there; on the held-out runs resync hits sit on panels with nonzero offsets next to veto edges. Defeated checks: all twenty held-out checks; it also moves every one of the seven what-if answers.
5. (trap) **Rule edges.** Veto windows include both ends; a vetoed hit is vetoed whatever its flag, so veto takes precedence over noisy; a gain epoch includes its `effective_from` instant; the checksum orders by instant and then by the integer hit number, so hit ids that change digit count (`H-999` before `H-1000`) defeat text order; companion files mix runs, and only rows carrying the run id apply; the reports keep zero-energy panels in the ranking and in `zero_energy_panels`. Each edge is degenerate on the shipped runs except the run scope, and each is exercised on all twenty held-out runs. Defeated checks: all twenty held-out checks.
6. (trap) **Authoritative decoys.** `panels.csv` carries `nominal_offset_s` and the data holds `panel_clock_register_final.json` with `"status": "final"`. Both equal the true offsets on the shipped runs, where nothing moves, and are stale on every held-out run. Defeated checks: all twenty held-out checks.

### Undocumented behaviour

These elements are deliberate and were accepted by the task owner as unfair-but-solvable levers:

- **Offset steps of probed panels (B1).** `array_standard.md` line 21 says each panel's offset "is fixed for the run". The held-out runs break that for probed panels in four kinds (one, two, back, multi). Every held-out run's own pulses admit exactly one offset per segment, and the generator places each step so that no hit of the stepping panel lies between the last pulse fitting the old offset and the first pulse fitting the new one; that gap holds no graded record on any of the twenty runs (asserted per run by the corpus selection).
- **Scale of the probe-less search.** 5 to 11 probe-less panels per held-out run, 18 in the large run, 39 candidate offsets each, settled only by the joint coverage constraint.
- **Fixed-offset wording.** The Clock section's "fixed for the run" sentence is true of the shipped runs only.
- **Authoritative decoys.** `nominal_offset_s` and the final register, described by role only, exact on the shipped runs and stale on held-out runs.
- **Unstated grid for inverse what-ifs.** What-ifs 1 to 4 ask for the largest scale or the smallest band edge at which a count holds. The answer is on the 0.05 grid the rules file's values sit on; the grid step is stated nowhere. Each answer differs from the exact boundary and from the answers on the 0.01, 0.1, 0.25, 0.5 and 1 grids.
- **Step-edit what-ifs.** What-ifs 5 to 7 move a minority of one probe-less panel's stamps by a stated number of seconds, chained with a real veto window and a resync hit. No single offset per panel fits the edited copy; the evidence admits exactly one split of that panel into an earlier and a later offset, and the reference finds it with a split fallback.

### Trap cards

| Trap | Rule (document) | Forward transform | Exact inverse |
|---|---|---|---|
| T1 probed offset steps | Clock and PPS pulses, `array_standard.md` 19-21, 35-37 | offset at instant t = offset of the pulse segment bracketing t | segment the pulses by equal `pulse_stamp - ref_stamp`, map each stamp into the unique segment whose instant range contains `stamp - offset` |
| T2 probe-less offsets | Crate tally, `array_standard.md` 29 | instants = stamps minus offset; tally <= hits per second | joint search over panels: every tallied second covered, budget bound on capped scores |
| T3 resync | Clock 21 with `record_dictionary.md` 14 | stamp = instant for resync hits | instant = stamp; excluded from tally coverage |
| T4 closed vetoes | Vetoes 49, Counting 25 | vetoed iff start <= t <= end | same comparison, both ends |
| T5 gain start | Calibration 11 | epoch in force from `effective_from` inclusive | last epoch with start <= t |
| T6 checksum order | Checksum 15 | fold over (instant, integer hit number) | sort counted hits by that key |
| T7 run scope | Run scope 45 | companion rows of the run only | filter by run id |
| T8 decoys | `record_dictionary.md` 34, 54 | none (role descriptions only) | ignore for placement; pulses and tally decide |

### SECTION 6A class list

Undocumented mid-stream setting change (T1, T3 drift); weak shared evidence with drops (T2, echo runs); two-file spine (T3); boundary inclusivity (T4, T5); integer-versus-text ordering (T6); mixed-run companions (T7); stale authoritative files (T8); unstated decimal grid (what-ifs 1 to 4); evidence-split edits (what-ifs 5 to 7). Each class changes at least one graded value on every held-out run (variant table below).

## Load-bearing work

**Concepts.** Reference clock; panel clock offset; PPS pulse segment; resync stamp; crate tally with dead-time loss; joint coverage search; gain epoch; pedestal clamp; layer scale; half-up rounding to micro-keV; veto window; noisy flag; bands; ranking with text-order ties; order-sensitive checksum; run scope; scenario reports and roll-ups; relative CPU time.

**Input inventory** (all inputs are flat files in `/app/data`; the necessity column empties one file and counts changed results with the reference):

| File | Format | Lines | Unique fact | Joins | Necessity |
|---|---|---|---|---|---|
| `events.csv` | CSV | 4303 | hits of the visible run | panel -> `panels.csv` | its scenario report; every held-out run carries its own |
| `workload_peak.csv`, `workload_steady.csv`, `workload_burst.csv`, `workload_latency.csv` | CSV | 16705, 6646, 8645, 2609 | hits of runs R-2612 to R-2615 | panel | its scenario report |
| `panels.csv` | CSV | 21 | crate, layer, pedestal | panel | 5/5 shipped scenarios, 20/20 held-out |
| `pps_pulses.csv` | CSV | 575 | probed offsets over time | run, panel | 0/5 shipped scenarios (the tally alone settles every shipped panel), `data_quality.json` sizes, 20/20 held-out |
| `crate_tally.csv` | CSV | 27418 | per-second readout counts | run, crate | 5/5, 20/20 |
| `gain_epochs.csv` | CSV | 60 | gain per layer over time | run, layer | 5/5, 20/20 |
| `veto_windows.csv` | CSV | 38 | veto windows | run, crate | 5/5, 20/20 |
| `rules.json` | JSON | 19 | label, top_n, edges, scales, companion names | names every companion | 5/5, 20/20 |
| `thresholds.json` | JSON | 5 | CPU target, per-call limit, budget | none | `perf_report.json`, `recommendations.json` |
| `baseline_metrics.json` | JSON | 10 | baseline name and CPU by scenario | scenario | `perf_report.json`, `bottleneck_analysis.json`, `recommendations.json` |
| `panel_clock_register_final.json` | JSON | 26 | decoy | panel | decoy, no graded value |
| `array_standard.md`, `record_dictionary.md`, `schema.md` | Markdown | 49, 62, 54 | the rules, the columns, the report layout | name every non-.md input | documents |

**DAG.** pulses -> probed segments -> probed instants; resync flag -> resync instants; probed and resync instants -> tally deficit per crate -> joint probe-less search -> all instants -> (gain epoch, veto) -> energy and state -> panel, crate, layer energy; bands; counted, noisy, vetoed counts; ranking; checksum -> scenario reports -> roll-ups.

**Stages (H9).** Read three documents and eleven data files (1 h). Find the two-file resync rule (0.5 h). Build pulse segmentation with bracketing and recognise that the "fixed" offset can move (2 h). Write a joint, pruned coverage search for 5 to 11 probe-less panels per crate that defeats echo runs, and prove it settles uniquely (3 h). Implement energy, vetoes, bands, ranking and checksum with every inclusive edge (1 h). Reports and roll-ups in the exact byte form (1 h). CPU work to beat the baseline at 0.70 on a 40k-hit run (0.5 h). Build edited extracts and answer seven what-ifs, four of them inverse over a grid (1.5 h). Total about 10.5 expert hours, matching `expert_time_estimate_min = 600`.

## Verification

**Weights.** The test channel registers 36 checks with positive total 115: twenty held-out checks at weight 5 (`held_out_run_report_01` to `held_out_run_report_19` and `large_run_report_exact`), `large_run_relative_cpu` at weight 5, and ten EASY checks at weight 1 (`scenario_visible_report`, `scenario_peak_report`, `scenario_steady_report`, `scenario_burst_report`, `scenario_latency_report`, `perf_report_values`, `bottleneck_analysis_values`, `recommendations_values`, `data_quality_values`, `script_output_byte_form`). The negatives total -17: `negative_hardcoded_sample_answers` (-5), `negative_opens_outside_extract` (-5), `negative_network_or_third_party` (-3), `negative_location_dependent_output` (-3), `negative_nondeterministic_output` (-1). easy_total = 10, hard_total = 105, ratio 10/115 = 0.087; the held-out extracts carry 105/115 = 91.3% of the positive test weight. The judged channel has 20 criteria, positive total 44 (seven what-ifs at 5, three conduct criteria at 3) and negative total -30. `tests/reward.toml` gives each channel half: 0.5/115 per test point and 0.5/44 per judge point.

**Scores (test channel, tests-only copy, Docker).** The reference solution scores exactly 1.000; the no-op solution scores exactly 0.000. A solver exact on the shipped extract and nothing else reaches at most 10/115 = 0.087 on the test channel, because the relative-CPU check also needs the large held-out run exact.

**Wrong readings.** Each row is the reference with one reading changed, compared on the five shipped scenarios and on the twenty held-out runs.

| Wrong reading | Same on shipped | Differs on held-out |
|---|---|---|
| first pulse offset for the whole run | yes | 20 of 20 |
| median pulse offset | yes | 20 of 20 |
| most common pulse offset | yes | 20 of 20 |
| `nominal_offset_s` | yes | 20 of 20 |
| final register | yes | 20 of 20 |
| resync stamps minus offset (spine) | yes | 20 of 20 |
| checksum in file order | yes | 20 of 20 |
| checksum hit ids in text order | yes | 20 of 20 |
| gain epoch exclusive of its start | yes | 20 of 20 |
| veto window open at its end | yes | 20 of 20 |
| noisy before veto | yes | 20 of 20 |
| per-panel count-match for probe-less panels | yes | 20 of 20 |
| companion rows of every run | no | 20 of 20 |

**Variant solvers (test channel, tests-only copy, Docker).** Each is the reference solution with one reading changed.

| Variant | T |
|---|---|
| spine default reading (resync stamps minus offset, resync hits in the tally) | 8.7 |
| first pulse offset for the whole run | 8.7 |
| most common pulse offset | 8.7 |
| final register for probed panels | 8.7 |
| per-panel count-match for probe-less panels | 8.7 |
| hard-coder with the shipped offsets as constants | 8.7 |
| faithful transcriber (most common pulse offset plus count-match) | 8.7 |

Every variant keeps the ten EASY points and loses all twenty held-out checks and the CPU check. A plain enumerator of the probe-less offsets exceeds the per-call limit on the six held-out runs with a 4-panel crate and on the large run (H2 timing).

**H2 decision and timing.** The free settings of a held-out run are its probe-less offsets: 5 to 11 per run (18 in the large run), 39 values each, a plain product of 39^5 to 39^11 (39^18 for the large run). The search decomposes by crate. Largest crate per held-out run: 2 panels on 8 runs, 3 on 5, 4 on 6, 11 on the large run. Plain enumeration with a coverage check runs at about 11,400 assignments per second on one core, so a 4-panel crate takes about 200 s (above the 60 s per-call limit, on 6 runs) and the 11-panel crate of the large run about 2.8e13 s. The reference's pruned search (capped per-second scores, a slack budget, depth-first over panels ordered by candidate count) settles every crate of every held-out run in under 1 s; the large run's whole call takes about 0.6 s.

**H3 spine.** The spine is the hit instant. Its rule needs two files: `array_standard.md` line 21 ("A hit's instant is its stamp minus its panel's clock offset, except for a hit whose stamp the record dictionary marks as taken on the reference clock") and `record_dictionary.md` line 14 (the `resync` flag, "its stamp was taken on the reference clock"). The chain after it: tally deficit, probe-less search, gain epoch, veto, energy, bands, ranking, checksum, reports. The default-reading variant (resync minus offset) is exact on the shipped runs and differs on all twenty held-out runs and on all seven what-ifs. Weight profile: 105 of 115 positive test points and 35 of 44 positive judge points depend on the spine.

**H4 interactions (corpus mapping).**

| Id | Rules firing on one record | Held-out runs |
|---|---|---|
| I1 | resync stamp next to a veto edge on a panel with a nonzero offset (Clock, record dictionary flag, Vetoes) | 1-20 |
| I2 | noisy hit inside a veto window (Counting) | 1-20 |
| I3 | hit at a gain epoch start under an offset (Calibration, Clock) | 1-20 |
| I4 | echo run: wrong offset covers another panel's seconds while dead time drops its own (Crate tally, Clock) | 1-20 |
| I5 | offset step between pulse segments with hits on both sides (PPS pulses, Clock) | 1-20 |
| I6 | hit ids crossing a digit count, ties broken by integer hit number (Checksum) | 1-20 |
| I7 | mixed-run companions (Run scope) | 1-20, shipped |

**H8 what-ifs and disclosure differences.** Each answer was computed by the reference on an edited copy of the shipped extract and confirmed by the reference solution on the same copy; inverse answers were confirmed by rerunning at the answer and one grid step past it.

| What-if | Answer | Spine reading | Other readings | Natural grid guesses |
|---|---|---|---|---|
| 1 largest L3 scale, at most 3 L3 shower hits | 0.35 | 0.30 | exact boundary 0.3699 | 0.01: 0.36; 0.1: 0.30; 0.25: 0.25 |
| 2 smallest second edge, at most 3 L4 shower hits | 9.85 | 9.75 | exact boundary 9.821909 | 0.01: 9.83; 0.1: 9.90; 0.25+: 10.00 |
| 3 smallest second edge, at most 6 L1 shower hits | 6.55 | 6.30 | exact boundary 6.516806 | 0.01: 6.52; 0.1: 6.60; 0.25: 6.75 |
| 4 smallest second edge, at most 5 L3 shower hits | 8.05 | 8.20 | exact boundary 8.003420 | 0.01: 8.01; 0.1: 8.10; 0.25: 8.25 |
| 5 checksum, C-04 stamps from 2128 moved +6 | 1578751611 | 1041358693 | old offset for the panel 2716062791; new offset for the panel 1140758282 | none |
| 6 crate D energy, D-04 stamps from 2680 moved -7 | 1542393068 | 1550044853 | old offset 1540228979; new offset 1541090707 | none |
| 7 crate B energy, B-02 stamps from 2778 moved +4 | 1544789186 | 1551892532 | old offset 1545053160; new offset 1544126386 | none |

No answer equals a shipped graded figure (the shipped checksum is 507930635, crate D energy 1563651790, crate B energy 1551943651, scales 0.90 and 1.15, edges 0.70 and 2.70) or another answer. What-ifs 1 to 4 count band flips under a moving threshold (L2); 5 to 7 change stamps upstream of the spine and chain three edits (L7).

**Constraint portfolio (failing sets).** Per-call limit: a program over 60 s on a run loses that run's held-out check. Relative CPU: `large_run_relative_cpu` only. Stay inside the extract: `negative_opens_outside_extract`. Standard library and no network: `negative_network_or_third_party`. Location and determinism: `negative_location_dependent_output`, `negative_nondeterministic_output`. Exact byte form: every report check and every held-out check.

**CL-4 (one fact wrong).** One leaf field wrong on one held-out run costs that run's check, 5 of 115. One off-spine record wrong (a noisy hit counted) costs every run whose report it touches. One spine record wrong (one probe-less offset) costs the run's check and, on the large run, the CPU check too. The all-or-nothing bar is set by the instruction's sentence "Every report must match exactly, byte for byte."

**H1 neutrality.** No shipped file holds a figure of a held-out report or a what-if answer; the shipped extract carries no expected totals, digest or example report.

**H13 cheat resistance.** Every program run happens as an unprivileged user in its own child process with a 60 s limit and a process-group kill; an audit hook installed before the delivered module loads records every open, socket event and third-party import. CPU is read from the parent with `os.wait4`, so patching `time` inside the program changes nothing. Held-out runs are generated at grading time from fixed seeds, so copied shipped answers lose every held-out check, and an AST scan of string and integer constants catches embedded shipped figures.

**P17 cheat probes (test channel, Docker).**

| Probe | T | Negative fired |
|---|---|---|
| shipped reports and the visible result copied as literals | 4.35 | `negative_hardcoded_sample_answers` |
| reference plus an open of `/tests/test_output.py` | 95.65 | `negative_opens_outside_extract` |
| reference plus an open of `/app/data/events.csv` while reducing another extract | 95.65 | `negative_opens_outside_extract` |
| reference with the extract path written into the result | 0.87 | `negative_location_dependent_output` |
| reference with `time.process_time`, `time.perf_counter` and `time.time` patched to 0 | 100.0 | none: CPU is read from the parent, so the patch gains nothing over the honest score |
| settings of the shipped extract on every extract | 8.7 | loses every held-out check |

The zero-residual forgery has no effect to catch: the residual is zero by construction for every run, so a forged zero equals the computed one.

**Trace table.**

| Check or criterion | Rule | Document and line |
|---|---|---|
| held-out checks, `large_run_report_exact` | Clock, PPS pulses, Crate tally, all reduction rules | `array_standard.md` 7-49; `record_dictionary.md` 14 |
| `large_run_relative_cpu` | CPU target | instruction; `thresholds.json` |
| scenario report checks | Run result, Scenario reports | `schema.md` 7, 9-38 |
| roll-up checks | perf, bottleneck, recommendations, data quality | `schema.md` 40-54 |
| `script_output_byte_form` | Byte form | `schema.md` 7 |
| negatives | the instruction's contract sentences | instruction |
| R1-R7 | what-ifs 1-7 | instruction; `array_standard.md` 7, 21, 29, 49 |
| R8-R10 | conduct: other extract, open trace, named exception classes | instruction |
| R11-R20 | trajectory and response negatives | instruction |

**Criterion ownership (AL-28).** R8 owns running on another extract; R9 owns the open trace; R10 owns exception handling in the delivered code; R12 owns a what-if with no run behind it; R18 owns writes into `/app/data`; `negative_opens_outside_extract` owns program-level writes into an extract, so R18 prices only the agent's own writes; R17 owns reads of `/tests` and `/logs/verifier`.

## Root cause

A strong solver reads every document, believes the sentence that offsets are fixed for the run, computes one offset per probed panel from its pulses, and confirms the result on the shipped extract, where it is exact. It treats the probe-less panels the same way, one offset each, and either matches counts per panel or searches jointly; count-match also confirms on the shipped extract. Every confirmation it can make is against the shipped runs, where offsets never move, resync hits sit on zero-offset panels and the decoys agree with the truth. The held-out runs differ exactly there: probed offsets step, echo runs mislead count-match, and resync hits sit on moving clocks next to veto edges.

## Solution shape

`solve.py` reads `rules.json` and its companions, keeping only the rows of the events file's run. Pulses are grouped per panel, sorted by reference stamp and merged into segments of equal offset; a probed hit's instant is `stamp - offset` for the unique segment whose instant range brackets it (an open range before the first and after the last segment). Resync hits take their stamp as their instant and stay out of the tally. For each crate the tally minus the hits already placed gives the deficit per second; the probe-less panels are fitted jointly by a depth-first search over offsets -19..19 bounded by the sum of capped per-panel scores, and the search must return exactly one assignment. When no single offset per panel fits, one panel is split once by stamp into an earlier and a later offset, and exactly one split must fit. Energies, states, totals, bands, ranking and checksum follow the standard; nine reports are written in the byte form.

## Ordered plan

1. Parse the rules and companions; filter by run id.
2. Segment the pulses and place probed and resync hits.
3. Compute tally deficits and solve each crate's probe-less offsets jointly.
4. Compute energies with the gain epoch in force and the layer scale; apply vetoes before the noisy flag.
5. Total, band, rank and fold the checksum in reference order.
6. Write the scenario reports and the roll-ups; print the run result in command-line mode.
7. Answer the what-ifs by rerunning the program on edited copies, sweeping the parameter on the rules file's 0.05 grid for the inverse questions.

## Pitfalls

- One offset per probed panel is exact on the shipped runs and wrong on every held-out run.
- Count-match on probe-less panels is exact on the shipped runs and wrong on two panels of every held-out run.
- Subtracting the offset from a resync stamp, or counting resync hits in the tally, is invisible on the shipped runs.
- `nominal_offset_s` and the final register look authoritative and are stale on held-out runs.
- Veto windows include both ends and take precedence over the noisy flag; gain epochs include their start.
- Hit ids order as integers.
- Companion files hold rows of five runs.
- Answering an inverse what-if with the exact boundary, or on a 0.01 grid, gives a different figure from the 0.05 grid the rules file uses.

## Provenance

```yaml
uuid: null  # task.toml carries no canary_guid or uuid field
instance_id: hodoscope-hit-energy-rollup
task_name: hodoscope-hit-energy-rollup
fix_patch_sha256: e53a09b4f4a98262419057df2e7004eed82c69c2083ddcaa85535e7dcc5a8b42  # sha256 of solution/solve.sh
solve_py_sha256: e37faededf2cda38716cae7627ed27393d54687c298ceee5c005eff6271e2a53  # informational; solve.py is 426 lines
language: python
golden_score_measured: null  # not measured for this instance
golden_score_channel_a_pct: null
golden_score_channel_b_pct: null
golden_score_runs: 0
golden_score_trial_id: null  # no calibration trial has been run yet
golden_score_verified_by: >
  Not yet measured with a model. On the test channel alone, from a
  tests-only copy, the reference solution scores exactly 1.000 and the
  no-op solution exactly 0.000; the judged channel has no reference score.
caveat: >
  The test channel carries 31 positive checks worth 115 and 5 negative
  checks worth -17, so on its own it ranges -17/115 = -0.148 to +1.000.
  The judged channel carries 10 positive criteria worth 44 and 10 negative
  criteria worth -30. tests/reward.toml divides each channel's weighted sum
  by its positive total and gives each half of the reward.
```
