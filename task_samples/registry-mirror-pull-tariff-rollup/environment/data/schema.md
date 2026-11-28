# Settlement program and report layout

## Program

The settlement program is one Python file. Run as `python3 PROGRAM DATA_DIR OUT_DIR`, where `DATA_DIR` is a folder holding an extract in this layout, it settles the extract's five workloads and writes the nine reports below into `OUT_DIR`, creating `OUT_DIR` when it is missing. Run as `python3 PROGRAM EVENTS_CSV RULES_JSON`, where `EVENTS_CSV` is a workload file and `RULES_JSON` a rate card, it prints the settlement object of that workload to standard output. The file also defines `aggregate(events_path, rules_path)`, which returns the settlement object of the workload file `events_path` settled against the rate card `rules_path` as a dict. In both forms the rate card's companion files are found through its `files` key.

## Byte form

Each report is a JSON document written as UTF-8 by `json.dumps(obj, indent=2, sort_keys=True)` followed by one newline character. The settlement object printed to standard output is written by `json.dumps(obj, sort_keys=True, separators=(",", ":"))` followed by one newline character. Integers are JSON integers, decimal figures named below as strings are JSON strings, and an absent value is JSON `null`. Object keys appear in sorted order as the byte form gives them; list orders are stated per list.

## Settlement object

Keys:

- `label`: string, the rate card's `label`.
- `pull_count`: integer, the workload's number of pulls.
- `tenant_charges`: object, one key per canonical tenant id with at least one pull in the workload, value the tenant's total charge (integer micro-units, as the settlement standard's Charge section defines).
- `region_charges`: object, one key per region that at least one pull is settled under, value the total charge of those pulls.
- `band_charges`: object, one key per band of the rate card, zero included, value the total charge of the pulls in that band.
- `class_counts`: object with keys `HIT` and `MISS`, value the number of pulls billed in that class.
- `tier_pulls`: object, one key per egress tier written as its index in decimal (`"0"`, `"1"`, ...), zero included, value the number of pulls in that tier.
- `top_tenants`: list of `[tenant, charge]` pairs, the top-tenant list in its stated order.
- `checksum`: integer, the workload's checksum.

## Reports

`scenario_<name>.json` for each workload name (`scenario_visible.json`, `scenario_peak.json`, `scenario_steady.json`, `scenario_burst.json`, `scenario_latency.json`), keys:

- `scenario`: string, the workload name.
- `source`: string, the workload's file name.
- `result`: the settlement object of the workload.
- `metrics`: object with keys `total_charge` (integer), `mean_charge` (string with 3 decimal places), `top_tenant` (string or null) and `peak_band` (string), the scenario metrics.
- `cost`: object with keys `baseline_median_ms` (integer, the workload's entry in `baseline_metrics.json` key `median_ms_by_scenario`), `estimated_credits` (string with 6 decimal places, the cost estimate) and `profile` (string, `profile` of `hardware_profile.json`).

`perf_report.json`, keys:

- `ok`: `true`.
- `module`: `"/app/out/optimize.py"`.
- `benchmark_method`: `"repeated median of child CPU time relative to a per-tenant rescan baseline"`.
- `design_relative_median`: `0.35`, the fixed design goal.
- `relative_target`: the number `max_relative_median` of `thresholds.json`.
- `scenario_count`: `5`.
- `artifact_count`: `10`.
- `scenarios`: list of the five workload names in the order `visible`, `peak`, `steady`, `burst`, `latency`.
- `baseline_name`: string, `baseline_name` of `baseline_metrics.json`.
- `hardware_profile`: string, `profile` of `hardware_profile.json`.

`bottleneck_analysis.json`, keys:

- `primary_bottleneck`: string, `primary_bottleneck` of `query_plan.json`.
- `baseline_complexities`: list of the `complexity` strings of `query_plan.json` `baseline_stages`, in file order.
- `optimized_complexities`: the same for `optimized_stages`.
- `baseline_median_ms_by_scenario`: the object `median_ms_by_scenario` of `baseline_metrics.json`.
- `highest_baseline_scenario`: string, the workload with the greatest baseline median, the earliest in workload order among equal values.
- `charge_by_scenario`: object, one key per workload name, value its total charge.
- `costliest_scenario`: string, the workload with the greatest total charge, the earliest in workload order among equal totals.

`recommendations.json`, keys:

- `group_keys`, `top_tenants_order`, `materialized_outputs`: the values of `recommended_group_keys`, `top_tenants_order` and `materialized_outputs` of `index_config.json`.
- `estimated_rewrite_fixed_cost`: `rewrite_fixed_cost` of `cost_model.json`.
- `review_tenants`: list of the canonical tenant ids on the review list, ascending.

`data_quality.json`, keys:

- `flat_input_file_count`: integer, the number of files directly in `DATA_DIR`.
- `input_files`: list of objects with keys `name` (file name) and `size_bytes` (integer), one per file directly in `DATA_DIR`, ascending by name.
- `scenario_checks`: list of objects, one per workload in workload order, keys `scenario`, `pull_count`, `tenant_aliases`, `kib_pulls`, `stale_billed_as_miss`, `boundary_pulls` (integers, the data-quality counts) and `checksum` (integer).
- `reconciliation`: object with keys `scenario_total` (the sum of the five `total_charge` values), `tenant_total` (the sum of every `tenant_charges` value of the five workloads), `band_total` (the sum of every `band_charges` value of the five workloads) and `residual` (`tenant_total` minus `band_total`), integers.

Workload order is `visible`, `peak`, `steady`, `burst`, `latency`.
