# Report layout

This document gives the shape of every report. Each field is defined by the rule it names in the reduction standard or the record dictionary.

## Byte form

Every report file and every line the program prints is one JSON value written with keys in sorted order, no spaces, a comma between items, a colon between a key and its value, and non-ASCII characters written as they are, followed by a single LF. Whole numbers are JSON integers. A decimal figure this layout derives is a JSON string with exactly three digits after the point; a figure copied from an input file is written as it stands there. A missing panel is JSON null.

## Run result

The result object of one run has these keys.

- `band_counts`: an object with `low`, `mip` and `shower`, the number of counted hits in each band (Bands).
- `checksum`: the run checksum (Checksum), an integer.
- `counted_hits`: the number of counted hits (Counting).
- `crate_energy`: an object mapping every crate with at least one hit in the run to its counted energy in micro-keV.
- `flag_counts`: an object mapping every flag that occurs in the run to the number of hits carrying it.
- `hit_count`: the number of rows of the events file.
- `label`: the rules file's label.
- `layer_energy`: an object mapping every layer with at least one hit in the run to its counted energy in micro-keV.
- `noisy_hits`: the number of noisy hits (Counting).
- `panel_energy`: an object mapping every panel with at least one hit in the run to its counted energy in micro-keV.
- `run`: the run id.
- `top_panels`: the reported ranking (Ranking), a list of two-item lists, panel id then counted energy in micro-keV.
- `vetoed_hits`: the number of vetoed hits (Counting).

Counted energy is the sum of the energies of counted hits (Energy, Counting).

## Scenario reports

There is one scenario report per events file: `scenario_visible.json` for `events.csv`, `scenario_peak.json` for `workload_peak.csv`, `scenario_steady.json` for `workload_steady.csv`, `scenario_burst.json` for `workload_burst.csv` and `scenario_latency.json` for `workload_latency.csv`. Each is an object with these keys.

- `scenario`: the scenario name, the part of the report name between `scenario_` and `.json`.
- `source`: the events file name.
- `result`: the run result of that events file.
- `metrics`: an object with `mean_energy_kev`, the counted energy of the run divided by its counted hits and expressed in keV, rounded half up to three decimals, `0.000` when there is no counted hit; `top_panel`, the first panel of the reported ranking, null when the ranking is empty; `top_panel_energy`, that panel's counted energy in micro-keV, 0 when the ranking is empty.

The scenario order is visible, peak, steady, burst, latency.

## perf_report.json

An object with `artifact_count` (10), `baseline_name` (from the baseline metrics), `module` (`/app/out/optimize.py`), `per_call_limit_s` and `relative_cpu_target` (the thresholds' `per_call_limit_s` and `max_relative_cpu`, as they stand), `scenario_count` (5) and `scenarios` (the scenario names in scenario order).

## bottleneck_analysis.json

An object with `baseline_cpu_ms_by_scenario` (the baseline metrics' object, as it stands), `busiest_crate_by_scenario` (for every scenario, the crate with the most hits in its run, the first in text order on a tie), `highest_baseline_scenario` (the scenario with the largest baseline CPU time, the first in text order on a tie) and `hits_by_scenario` (for every scenario, its run's `hit_count`).

## recommendations.json

An object with `over_budget_scenarios` (the scenarios, in scenario order, whose baseline CPU time is above the thresholds' `cpu_budget_ms`) and `zero_energy_panels` (for every scenario, the panels taking part in its ranking whose counted energy is zero, in text order).

## data_quality.json

An object with `input_files` (one object with `name` and `size_bytes` for every file directly inside the data directory, in text order of name) and `scenario_checks` (one object per scenario, in scenario order, with `scenario`, `hit_count`, `counted_hits`, `noisy_hits`, `vetoed_hits` and `residual`, the hit count minus the counted, noisy and vetoed hits).
