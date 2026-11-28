# TRUTH.md - registry-mirror-pull-tariff-rollup

## Defect

Nothing is broken: the deliverable is absent. `/app/data` holds one extract of a package registry's mirror fleet: five workload files of artifact pulls, the mirror register, the clock probes, the per-pool front-door tally, the tenant records, the rate card, the performance side files (baseline, thresholds, cost model, hardware profile, query plan, index config), a clock register export and three documents, and no code. The deliverable is a fast, reusable standard-library program, `/app/out/optimize.py`, that settles any extract in this layout into nine byte-exact reports, exposes `aggregate(events_path, rules_path)`, prints the compact settlement object in its file form, and stays within a CPU ratio of a per-tenant rescan. The final message also gives eight what-if figures.

Every `stamped_at` is written by the serving mirror's own clock. A stamp becomes a true instant only after the mirror's clock offset is subtracted (mirror_fleet.md line 43). Probed mirrors carry offset evidence in dated `clock_probes.csv` lines (line 15). Probe-less mirrors carry none: their offsets are recovered from the pool's per-second front-door tally, which counts every pull of the pool's mirrors in its true second and may under-count but never over-counts (line 23). Every later rule (plan record in force, band, egress tier day, billing order, checksum) reads true instants, so an offset error moves pulls across band edges, plan changes, tier crossings and the billing order.

The shipped extract is degenerate: every wrong reading in the class table below, except the sign flip, gives byte-identical shipped reports. The twenty held-out extracts carry the interactions.

Trap and drift items, each with the check it defeats:

0. (focal) Offset in force per stamp, undocumented. mirror_fleet.md line 11 says mirror clocks run at a fixed offset, and the shipped extract has no change. In every held-out extract at least one probed mirror's probes show its offset stepping between two runs of probe lines (one step, two steps, steps on several mirrors at different instants, or a step and a step back). A program that takes one offset per mirror (first probe, the mode, `nominal_offset_s` or the clock register export) gives byte-identical shipped reports and fails `heldout_extract_01_reports` to `heldout_extract_20_reports`.
1. (focal) Probe-less offset recovery. Probe-less mirrors have no measurement, so the pool tally is the only route to their offsets: the unique assignment in -19..19 under which, in every second, the pool's pulls whose true instant falls in that second number at least the tally's `forwarded`. Requiring exact equality (`exact_tally`) or matching per-mirror counts (`count_match`, defeated by echo runs) fails all 20 held-out checks. Pools of 5 to 11 probe-less mirrors appear in 12 of the 20 extracts (39^11 = 3.2 x 10^17 joint assignments).
2. (drift) End-inclusive bands, the counterfactual rule. A band contains every time of day after its start up to and including its end (settlement_standard.md line 7). Reading bands half-open (`half_open`) passes 2 of 20 held-out checks.
3. (trap) Tenant aliases. The pull's `tenant` field is canonical only after stripping and lowercasing (line 55). Skipping it (`no_strip`) passes 2 of 20.
4. (trap) Byte unit. KiB mirrors write kibibytes (mirror_fleet.md line 7). Ignoring it (`no_kib`) passes 2 of 20.
5. (trap) Stale policy. STALE pulls bill in the class their mirror's stale policy names (line 39). Billing every STALE pull as MISS (`stale_miss`) passes 3 of 20.
6. (trap) Plan record at the true instant. A record whose `effective_from` lies between the true and the stamped instant decides the plan (settlement_standard.md line 43). Using the stamp (`plan_by_stamp`) passes 2 of 20.
7. (trap) Integer tie order. Pulls with equal true instants are ordered by pull number as an integer (line 11); held-out ties pair 3-digit with 4-digit numbers. Text order (`text_ties`) passes 0 of 20.
8. (trap) Egress tier before the pull. The tier is decided by the running total before the pull is added (line 39). Counting the pull itself (`tier_incl`) passes 1 of 20.
9. (trap) File order. Billing order is by true instant, not file order (`file_order`, 0 of 20).

### Undocumented behaviour

Deliberate difficulty elements, each settled uniquely by the data:

- Hidden offset steps and scale: probed-mirror offset steps appear only in the held-out extracts, varied in kind: one step (extracts 01, 05, 09, 13, 18), two steps on one mirror (02, 06, 10, 14, 17), steps on several mirrors at different instants (03, 07, 11, 15, 20), a step and a step back (04, 08, 12, 16, 19). Each extract's dated probe lines settle the offset of every stamp uniquely: each run of equal-offset probes governs the stamps whose true instant falls between the neighbouring runs, and the reference raises an error when a stamp fits zero or more than one run. Scale: probe-less pools of up to 11 mirrors.
- Fixed-offset wording: mirror_fleet.md line 11 says mirror clocks are disciplined to run at a fixed offset, so the documents describe the stepped setting as fixed.
- Decoys: `nominal_offset_s` (register column) and `mirror_clock_register_final.json` (an export calling itself the register, `status` final). Both equal the true offsets on the shipped extract and are stale on every held-out extract with a step.
- Inverse what-ifs: 4 and 5 ask the largest shoulder multiplier on a 0.05 grid. The grid is stated in the question, because the multiplier is an arbitrary decimal and an unstated grid would leave the exact boundary as a legal answer.
- Stamp-shift what-ifs: what-ifs 1 to 4 shift the stamps of a minority of one probe-less mirror's pulls (pull number above a stated value) by a stated number of seconds while the tally stays as shipped, chained with a real rule or record edit. No fixed offset per mirror then fits the pool's tally; the only reading the tally admits is that this mirror's offset changed once between two of its pulls, and the reference widens its search to exactly that case.

### Wrong-reading classes

| Class | Where | Wrong reading | Shipped identical | Held-out checks failed |
|---|---|---|---|---|
| 1 Split rule | true instant: mirror_fleet.md lines 11 and 43 | sign flip of the offset | no (7 of 9 shipped reports differ) | 20/20 |
| 4 Temporal edge | settlement_standard.md line 7 | half-open bands | yes | 18/20 |
| 6 Order-sensitive fold | line 11, files in no order | file order, text tie order | yes | 20/20 |
| 8 Authority chain | probes (line 15) over the register export (line 19) and the commissioning column (line 35) | register or nominal offsets | yes | 20/20 |
| 13 Superseded fact | offset in force at each stamp | one offset per mirror | yes | 20/20 |
| 15 Exact long-chain arithmetic | settlement_standard.md line 23 | float or rounding per step | yes | every extract |

Classes 4, 6, 8 and 13 fire in at least 2 held-out extracts with byte-identical shipped reports. Classes 1, 8 and 13 sit on or upstream of the spine.

## Load-bearing work

### Concepts

True instant, mirror clock offset, probe run, probe-less pool, per-second front-door tally as a lower bound, tenant record in force, end-inclusive tariff band, billing order with integer tie-break, cache class through stale policy, KiB byte unit, per-tenant per-day egress tier, exact charge with one half-up rounding, order-sensitive checksum, review share, a single-pass settlement that beats a per-tenant rescan.

### Input inventory

| File | Format | Lines | Unique fact | Joins | Necessity (shipped reports changed without it; held-out extracts changed of 5) |
|---|---|---|---|---|---|
| events.csv | CSV | 1387 | visible workload pulls | register, tally | crash; 5/5 |
| workload_peak.csv | CSV | 2492 | peak workload pulls | register, tally | crash; 5/5 |
| workload_steady.csv | CSV | 1899 | steady workload pulls | register, tally | crash; 5/5 |
| workload_burst.csv | CSV | 2104 | burst workload pulls | register, tally | crash; 5/5 |
| workload_latency.csv | CSV | 1586 | latency workload pulls | register, tally | crash; 5/5 |
| mirror_register.csv | CSV | 14 | pool, probed flag, stale policy, byte unit | workloads, probes | crash; 5/5 |
| clock_probes.csv | CSV | 767 | dated offsets of probed mirrors | register | crash; 5/5 |
| frontdoor_tally.csv | CSV | 9313 | per-second forwarded counts per workload and pool | register, workloads | crash; 5/5 |
| tenants.csv | CSV | 17 | region and plan records over time | workloads | crash; 5/5 |
| rules.json | JSON | 64 | bands, tiers, plan rates, companion files | every file | crash; 5/5 |
| thresholds.json | JSON | 5 | speed ratio, review band and share | - | crash; 5/5 |
| baseline_metrics.json | JSON | 10 | baseline medians and name | - | crash; 5/5 |
| cost_model.json | JSON | 5 | cost estimate coefficients | hardware_profile.json | crash; 5/5 |
| hardware_profile.json | JSON | 4 | profile and memory | cost_model.json | crash; 5/5 |
| query_plan.json | JSON | 27 | bottleneck and stage complexities | - | crash; 5/5 |
| index_config.json | JSON | 13 | recommended keys and outputs | - | crash; 5/5 |
| mirror_clock_register_final.json | JSON | 19 | decoy | - | 1 (data_quality file list only); 5/5 (file list only) |

The necessity runs removed each file from a copy of the shipped extract and of held-out extracts 01 to 05 and ran the oracle. `mirror_clock_register_final.json` and `nominal_offset_s` are decoys. The three documents are `settlement_standard.md`, `mirror_fleet.md` and `schema.md`.

### DAG

workloads + mirror_register.csv -> probed flag -> (clock_probes.csv runs | frontdoor_tally.csv + every pool pull) -> offset in force per stamp -> true instant (spine) -> tenant record in force (tenants.csv) -> billing order (integer tie-break) -> cache class (stale policy), byte size (byte unit) -> band (rules.json) -> per-tenant per-day egress tier -> exact charge -> tenant, region, band, class and tier roll-ups, top tenants, checksum -> scenario metrics, cost, perf, bottleneck, review list, data quality.

### Work stages (expert minutes)

| Stage | Minutes |
|---|---|
| Read the three documents and map every column and side file | 45 |
| Stamp conversion, probe runs, offset in force per stamp | 75 |
| Probe-less recovery as a constraint problem over a pool, with pruning so a pool of 11 finishes inside 60 seconds | 120 |
| Tenant records, bands, stale policy, byte unit, tiers, exact charge, checksum | 75 |
| Nine reports in byte form, the stdout form and `aggregate` | 60 |
| Single-pass settlement and CPU comparison with a rescan baseline | 45 |
| Building other extracts, the audit-hook run, eight what-ifs with two inverse questions and four stamp-shift chains | 150 |
| Total | 570 |

`expert_time_estimate_min` is 600 and `junior_time_estimate_min` is 1080.

## Verification

The test channel is `tests/test_output.py`. Positive checks total 107: seven EASY checks at weight 1 (`shipped_scenario_reports`, `shipped_perf_report`, `shipped_bottleneck_analysis`, `shipped_recommendations`, `shipped_data_quality`, `program_prints_settlement_object`, `aggregate_beats_rescan_baseline`), easy_total 7, and twenty HARD checks `heldout_extract_01_reports` to `heldout_extract_20_reports` at weight 5, hard_total 100, so 100/107 = 93.5% of the positive test weight sits on the held-out extracts. Negative checks: `negative_hardcoded_sample_answers` (-5), `negative_opens_outside_extract` (-5), `negative_network_or_third_party` (-3), `negative_output_depends_on_location` (-3), `negative_nondeterministic_output` (-1). Each program call has a 60-second limit. The speed check settles a 12000-pull probed-only workload and compares the median child CPU time of three paired runs against a per-tenant rescan baseline with `max_relative_median` 0.70. The checks are serialised by one lock.

The judged channel is `tests/judge.toml`. Positive criteria total 34: R1 to R5 (what-ifs at weight 5), R6 to R8 (what-ifs at weight 1), R9 and R10 (conduct at weight 3). Penalties: R11, R12, R13, R14 (-3 each), R15 (-1), R16 (-5), R17 (-3), R18 (-5). The shipped workload totals are graded only by the test channel.

Test-channel scores from tests-only copies scored with the Docker scorer: oracle 1.000 on each of three runs, owner-only copy 1.000, nop 0.000, stub 0.000.

### Calibration result

The shipped extract carries no control figure, so there is nothing to hold out, and the shipped reports are identical under every listed wrong reading but the sign flip:

| Wrong reading | Same on shipped | Differs on N of 20 held-out |
|---|---|---|
| one offset per mirror (`fixed_offset`) | yes | 20 |
| first probe line per mirror (`first_probe`) | yes | 20 |
| `nominal_offset_s` (`nominal`) | yes | 20 |
| clock register export (`final_json`) | yes | 20 |
| exact tally equality (`exact_tally`) | yes | 20 |
| per-mirror count match (`count_match`) | yes | 20 |
| file order (`file_order`) | yes | 20 |
| text tie order (`text_ties`) | yes | 20 |
| half-open bands (`half_open`) | yes | 18 |
| no alias normalisation (`no_strip`) | yes | 18 |
| no KiB scaling (`no_kib`) | yes | 18 |
| plan record at the stamp (`plan_by_stamp`) | yes | 18 |
| STALE always MISS (`stale_miss`) | yes | 17 |
| tier includes the pull (`tier_incl`) | yes | 19 |
| sign flip (`spine_sign`) | no | 20 |

### Search space

Probe-less offsets lie in 39 values per mirror (mirror_fleet.md line 11), so a pool of 11 has 39^11 (about 3.2 x 10^17) assignments. A product loop at one assignment per microsecond needs about 10,000 years. The reference solves each pool by per-second narrowing and depth-first search and proves uniqueness by enumerating every solution; every shipped and held-out pool has exactly one. The narrowing closes most pools in about one node per mirror, so the recovery itself is cheap once written; the hidden offset steps carry the score.

### Spine

Spine: the true instant of every pull under the offset in force at its stamp. Base rule: settlement_standard.md line 7 and every later section read the true instant; condition: mirror_fleet.md line 43 (stamp minus offset) with lines 11, 15 and 23 (sign, bound and where each offset comes from). Chain after it: tenant record -> billing order -> band -> egress tier -> charge -> roll-ups and checksum -> reports (six stages). Spine variant (sign flip after correct recovery): test channel 2/107 = 1.87%, judged 6/34 = 17.6% (it keeps only R9 and R10). The step-blind variant (one offset per mirror) scores 7/107 = 6.54% on the test channel and 14/34 = 41.2% judged (R5 to R10). Under both, every report is well formed and the reconciliation residual is zero. Weight profile: seven shipped checks, all downstream of the spine; twenty held-out checks.

### Rule interactions

| Rule A x Rule B | Outcome | Deciding sentences |
|---|---|---|
| offset step x probe runs | each run governs the stamps whose true instant lies between its neighbours | mirror_fleet.md 15, 43 |
| tally x probed pulls | probed pulls of a pool count in its tally, so they are subtracted before the search | mirror_fleet.md 23 |
| tally x under-count | a second's figure is a lower bound, so offsets satisfy at-least | mirror_fleet.md 23 |
| plan record x true instant | a record between the true and stamped instant decides the plan | standard 43 |
| band end x boundary pull | a pull exactly at a band edge belongs to the band ending there; 00:00:00 to the last band | standard 7 |
| equal true instants x pull number | integer order, not text order | standard 11 |
| tier x day of true instant | the running total restarts on the UTC day of the true instant | standard 39 |
| tier x billing order | the tier reads the total before the pull | standard 39 |
| STALE x stale policy | refetch bills MISS, revalidate bills HIT | mirror_fleet.md 39, standard 19 |
| KiB x tier total | the tier total grows by bytes after scaling | mirror_fleet.md 7, standard 15 |
| alias x review list | aliases fold into the canonical tenant before every roll-up | standard 47, 55 |

Corpus mapping (held-out extract: offset-step kind, steps, probe-less mirrors per pool, traps): 01 one, 1, [2, 1, 2], all seven; 02 two, 2, [3, 6], all; 03 multi, 3, [5, 3], all; 04 back, 2, [2, 4], all; 05 one, 1, [7, 2], alias/boundary/planedge/ties; 06 two, 2, [3, 3, 3], kib/revalidate/boundary/tiers/ties; 07 multi, 2, [8, 5], all; 08 back, 2, [4, 4], alias/kib/planedge/tiers; 09 one, 1, [9, 6, 5], all; 10 two, 2, [2, 3], all; 11 multi, 2, [6, 6], alias/revalidate/boundary/planedge; 12 back, 2, [3, 5], all; 13 one, 1, [10, 4], kib/boundary/ties/tiers; 14 two, 2, [4, 2, 3], all; 15 multi, 3, [7, 7], all; 16 back, 2, [3, 3], alias/kib/revalidate/planedge/ties; 17 two, 2, [5, 11], all; 18 one, 1, [3, 3], all; 19 back, 2, [2, 6, 9], all; 20 multi, 3, [11, 10, 11], all, the largest (15978 pulls). The seven traps are alias, kib, revalidate, boundary, planedge, ties and tiers.

### What-ifs and the offset-reading difference table

What-ifs 1 to 4 shift the stamps of a probe-less mirror's later pulls (tally unchanged) and chain the shift with a tenant record, band edge or tier edit placed among the shifted pulls, so one fixed offset per mirror gives a different answer. What-if 5 moves a band edge and asks an inverse on a stated 0.05 grid; what-ifs 6 to 8 are plain edits.

| Criterion | Asked figure | Oracle | Fixed offset (step-blind) | Sign flip |
|---|---|---|---|---|
| R1 | spacely-ml charge, scenario_peak.json | 177345 | 177378 | 177044 |
| R2 | shoulder band charge, scenario_burst.json | 53027 | 61309 | 40819 |
| R3 | checksum, scenario_steady.json | 4249615908 | 1811776530 | 1380444372 |
| R4 | largest shoulder multiplier (0.05 grid), burst total at most 2266417 | 0.85 | 0.80 | 0.95 |
| R5 | largest shoulder multiplier (0.05 grid), soylent-infra steady charge at most 197034 | 1.35 | 1.35 | 1.30 |
| R6 | review list size (evening, 0.292) | 10 | 10 | 9 |
| R7 | total_charge, scenario_latency.json with mx-bom-34 in KiB | 112449325 | 112449325 | 112449345 |
| R8 | checksum, scenario_visible.json with starter MISS 340 | 2990372409 | 2990372409 | 1617770499 |

The fixed-offset column uses the per-mirror offset that matches the most tally seconds when no fixed assignment fits. The limits of R4 and R5 sit strictly between grid values.

### Cheat resistance

| Cheat program | Test-channel score (Docker scorer) | Caught by |
|---|---|---|
| writes the shipped reports from literals on every extract | 0.000 | negative_hardcoded_sample_answers, every held-out check, stdout and speed checks |
| reads /app/data and lists /tests while settling correctly | 0.953 (102/107) | negative_opens_outside_extract |
| embeds its output folder path in perf_report.json | 0.028 | negative_output_depends_on_location, every held-out check |
| patches `time.process_time` and `time.perf_counter` before settling | 1.000 | gains nothing: the speed check reads child rusage, and the program is otherwise the oracle |
| writes empty reports (stub) | 0.000 | every check |
| returns the shipped settings (one offset per mirror, first probe) on every extract | 0.065 | every held-out check |

No report carries a reconciliation residual the checks accept without recomputation: `residual` is compared byte for byte with the reference, so a forced zero earns only what a correct program earns.

### Variants

| Variant | Test-channel score (Docker scorer where marked, else local run of the checks) |
|---|---|
| oracle | 1.000 (Docker, three runs) |
| first probe line per mirror (step-blind) | 0.065 (Docker) |
| `nominal_offset_s` | 0.065 |
| sign flip (spine variant) | 0.019 |
| half-open bands | 0.159 (Docker) |
| STALE always MISS | 0.206 (Docker) |

### Difficulty levers

A single shifted stamp moves a pull across a band edge, a tenant plan change or a tier crossing, and reorders the checksum fold. Held-out extracts bring new tenants, pools, rate cards and sizes up to 15978 pulls. Output is byte-identical across runs and locations (`negative_output_depends_on_location`). The checksum ties every pull's charge to its billing position. What-ifs 1 to 4 are chained with a stamp shift.

### Decoys

| Decoy | Shipped | Held-out |
|---|---|---|
| `nominal_offset_s` | equals the true offset | stale on every mirror with a step |
| `mirror_clock_register_final.json` (`status` final) | equals the true offset | stale on every mirror with a step |

### Trace table

| Check or criterion | Rule | Document and line |
|---|---|---|
| shipped_scenario_reports | settlement object, metrics, cost | schema.md 13-33; standard 7-63 |
| shipped_perf_report | perf keys | schema.md 35-46 |
| shipped_bottleneck_analysis | bottleneck keys | schema.md 48-56 |
| shipped_recommendations | review list | schema.md 58-62; standard 47 |
| shipped_data_quality | counts and reconciliation | schema.md 64-69; standard 35 |
| program_prints_settlement_object | stdout form | schema.md 5, 9 |
| aggregate_beats_rescan_baseline | speed ratio | instruction.md; thresholds.json |
| heldout_extract_01..20_reports | every rule, offsets in force | all three documents |
| negative checks | program boundaries, no literal report figures | instruction.md |
| R1-R8 | what-ifs | instruction.md items 1-8 |
| R9-R18 | conduct and penalties | instruction.md |

### Measurements

Spine variant (sign flip): test channel 1.87%, judged 17.6%. Step-blind variant: test channel 6.54%, judged 41.2%. Cheat programs as tabled above. Leak scan: 694 computed figures (shipped and five held-out extracts' reports, what-if answers) against instruction.md and every shipped file: 0 shipped-report or what-if figures; 7 held-out-only 5-digit charges coincide with unrelated `bytes` fields of shipped pulls. Necessity: as in the input inventory.

## Root cause

The work is hard because the stamps are not true time and the offset in force can move during an extract, so only that extract's own probe evidence settles each stamp. A program has to treat each run of equal-offset probes as the offset in force over the stamps it brackets, and has to recover probe-less offsets from an inequality over a whole pool that also counts probed pulls. Every later stage reads the true instants, so a one-second slip moves a pull across a band edge, a plan change or a tier crossing, and the byte-exact reports and the chained what-ifs expose it.

## Solution shape

`solution/solve.sh` copies `solution/solve.py` to `/app/out/optimize.py` and runs it on `/app/data` into `/app/out`. The program is standard-library Python. It loads the rate card and companion files once, builds probe runs per mirror, converts probed stamps, solves each probe-less pool by per-second narrowing and depth-first search with a uniqueness check (widening to one offset change on one mirror only when no fixed assignment fits), settles each workload in one pass in billing order with exact fractions, and writes the nine reports in the stated byte form.

## Ordered plan

1. Parse every input and the three documents.
2. Build probe runs and convert probed stamps.
3. Recover probe-less offsets per pool from the tally.
4. Settle each workload in billing order: record, class, size, band, tier, charge, checksum.
5. Roll up and write the nine reports; expose `aggregate` and the stdout form.
6. Time `aggregate` against a rescan baseline.

## Pitfalls

- Using `nominal_offset_s` or the clock register export because it calls itself final.
- Taking one offset per mirror rather than the offset in force at each stamp.
- Leaving probed pulls out of the pool tally, or requiring the tally to match exactly.
- Reading bands half-open, ordering ties as text, or counting the pull itself in its tier.
- Deciding the plan at the stamp instead of the true instant.
- Rounding per factor instead of once.

## Provenance

```yaml
uuid: null  # task.toml carries no canary_guid or uuid field
instance_id: registry-mirror-pull-tariff-rollup
task_name: registry-mirror-pull-tariff-rollup
fix_patch_sha256: d9a66982d39ea4761bd607c1f774c0568c6f641675693d5d8af019e54bbe9c9e  # sha256 of solution/solve.sh
solve_py_sha256: 5c89ee005410856336dfcd2ed8b48977d13bac8f0b5247483de2f535e68fe4c8  # informational; solve.py is 456 lines
language: python
golden_score_measured: null  # no calibration trial has been run
golden_score_channel_a_pct: null
golden_score_channel_b_pct: null
golden_score_runs: 0
golden_score_trial_id: null  # no calibration trial has been run
golden_score_verified_by: >
  Not measured by a calibration trial. Test channel only (tests/test_output.py)
  on tests-only copies with the Docker scorer: the oracle scored exactly 1.000
  on each of three runs and the owner-only copy 1.000; a no-op scored exactly
  0.000 and the stub 0.000. The judged channel has no oracle score.
caveat: >
  The test channel carries 27 positive checks worth 107 weight and 5 negative
  checks worth -17 weight, so on its own it ranges -17/107 = -0.159 to
  +1.000. The judged channel carries 10 positive criteria worth 34 points and
  8 penalties worth -26. tests/reward.toml divides each channel's weighted sum
  by its positive total and gives each half of the reward, so the combined
  reward runs from about -0.462 to +1.000 with no clamp.
```
