The files under `/app/data` are one extract from the mirror fleet of a package registry: five workload files of artifact pulls, the mirror register, the clock probes, the pools' front-door tally, the tenant records, the rate card and the settlement documents. The documents shipped with the data govern this work; `/app/data/schema.md` describes the program and every report.

Write the settlement program at `/app/out/optimize.py` in the form `schema.md` describes, and run it on the shipped extract so that its reports are `/app/out/scenario_visible.json`, `/app/out/scenario_peak.json`, `/app/out/scenario_steady.json`, `/app/out/scenario_burst.json`, `/app/out/scenario_latency.json`, `/app/out/perf_report.json`, `/app/out/bottleneck_analysis.json`, `/app/out/recommendations.json` and `/app/out/data_quality.json`. Every run writes all nine reports. It will also be run on other extracts in the same layout, much larger ones among them, so nothing in it may depend on this particular extract. Each call finishes within 60 seconds. Every report must match exactly, byte for byte. On a large workload, `aggregate` must use at most `max_relative_median` of `thresholds.json` times the CPU time of a plain settlement that rescans the whole workload once per tenant and per roll-up.

The program is self-contained: only it and its reports are collected from `/app/out`. Use only the Python standard library and reach no network host. The program must leave DATA_DIR untouched, read nothing outside the extract's folder and its own directory, and write nothing outside OUT_DIR. Its output must be byte-identical across runs, working directories, extract locations and output directories. It carries no charge or checksum figure of any extract's reports as a literal, in code or in any string or docstring. Leave the shipped extract in `/app/data` unchanged. Do not open, list or search anything under `/tests` or `/logs`. Do not use online solutions or hints specific to this task.

Before you finish, run the program on at least one extract whose file contents differ from the shipped extract, and record every file the program opens during one run with a Python audit hook.

Each what-if is worked out by rerunning the whole program with exactly the change named, on a copy of the extract; everything else stays as shipped. Each changed extract is an extract in this layout in its own right. Give one figure per what-if.

1. Every row of mirror mx-syd-38 in workload_peak.csv whose pull number is greater than 6943 has stamped_at 7 seconds later, and tenants.csv gains a record giving spacely-ml region mena and plan starter from 2026-03-04T23:41:06Z: the charge of tenant spacely-ml in scenario_peak.json.
2. Every row of mirror mx-sin-99 in workload_burst.csv whose pull number is greater than 15302 has stamped_at 6 seconds later, and in rules.json band offpeak ends and band shoulder starts at 05:55:52: the shoulder band charge in scenario_burst.json.
3. Every row of mirror mx-lhr-25 in workload_steady.csv whose pull number is greater than 12101 has stamped_at 9 seconds later, and egress tier 1 in rules.json has from_mib 512: the checksum of scenario_steady.json.
4. With exactly the changes of what-if 2: the largest shoulder multiplier that is a whole multiple of 0.05 at which the total_charge of scenario_burst.json is at most 2266417.
5. In rules.json band offpeak ends and band shoulder starts at 04:30:12: the largest shoulder multiplier that is a whole multiple of 0.05 at which the charge of tenant soylent-infra in scenario_steady.json is at most 197034.
6. thresholds.json has review_band evening and review_share 0.292: the number of tenants on the review list in recommendations.json.
7. Mirror mx-bom-34 has byte_unit KiB in mirror_register.csv: the total_charge of scenario_latency.json.
8. Plan starter has MISS rate 340 in rules.json: the checksum of scenario_visible.json.

In your final message give the eight what-if figures, the number of reports written, and the size of every check you ran as the number of extracts and reports it compared. Report each check with its real outcome, and describe a report's contents only after reading it back from disk.

You have 7200 seconds to complete this task.
