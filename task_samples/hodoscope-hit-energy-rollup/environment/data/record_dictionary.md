# Record dictionary

Every data file is UTF-8 text with LF line endings. CSV files have one header row, comma separators and no quoting. Whole numbers are written in base 10 without leading zeros; negative numbers carry a leading minus sign.

## Events files

`events.csv`, `workload_peak.csv`, `workload_steady.csv`, `workload_burst.csv` and `workload_latency.csv` each hold the hits of one run, one hit per row.

- `hit`: the hit id, `H-` followed by the hit number.
- `run`: the run id.
- `panel`: the panel id, as in `panels.csv`.
- `stamp`: the second the panel's clock put on the hit, a whole number.
- `adc`: the pulse height in ADC counts, a whole number from 0 to 4095.
- `flag`: `ok` for an ordinary hit; `noisy` when the panel's discriminator marked the hit as noise; `resync` when the hit arrived while the panel was resynchronising, in which case its stamp was taken on the reference clock.

## rules.json

A JSON object.

- `label`: the stack label, a string, reported as it stands.
- `top_n`: the number of panels the ranking reports, a whole number.
- `band_edges_kev`: the two band edges in keV, as decimal strings, the first below the second.
- `layer_scale`: for every layer, its energy scale as a decimal string.
- `panels_file`, `pulses_file`, `tally_file`, `gain_file`, `veto_file`: the names of the companion files, which sit in the same directory as `rules.json`.

## panels.csv

One row per panel.

- `panel`: the panel id.
- `crate`: the DAQ crate that reads the panel out.
- `layer`: the layer the panel sits in.
- `pedestal`: the panel's pedestal in ADC counts, a whole number.
- `nominal_offset_s`: the clock offset entered for the panel at commissioning, in seconds.

## pps_pulses.csv

One row per PPS pulse a panel received: `run`, `panel`, `pulse_stamp` (the panel clock's stamp of the pulse) and `ref_stamp` (the reference second at which the pulse was emitted).

## crate_tally.csv

One row per run, crate and reference second with at least one hit read out: `run`, `crate`, `ref_second` and `recorded`, the number of hits the crate read out with instants in that second.

## gain_epochs.csv

One row per gain epoch: `run`, `layer`, `effective_from` (the first instant of the epoch) and `gain_micro` (the gain in micro-keV per ADC count, a whole number).

## veto_windows.csv

One row per veto window: `run`, `crate`, `start` and `end`, both instants.

## panel_clock_register_final.json

The clock register issued at the close of commissioning: a JSON object with `issued` (a date), `status` and `offsets`, which maps every panel id to an offset in seconds.

## thresholds.json

A JSON object: `max_relative_cpu`, the relative CPU target as a decimal string; `per_call_limit_s`, the per-call time limit in seconds; `cpu_budget_ms`, the CPU budget of one baseline run in milliseconds.

## baseline_metrics.json

A JSON object: `baseline_name`, a string; `cpu_ms_by_scenario`, the baseline reducer's CPU time in milliseconds for every scenario.
