# Report Layout

The program writes nine JSON reports into the output directory: `summary.json`,
`policy_audit.json`, `data_quality.json`, `region_North.json`, `region_South.json`,
`region_West.json`, `region_East.json`, `segment_commercial.json` and `segment_public.json`.

## Byte form

Every report is a single JSON object serialized with keys sorted at every level, an indent of two
spaces per level, each item ending with a comma and a line break except the last item of its
container, a colon and one space between a key and its value, non-ASCII characters escaped, and one
newline after the closing brace. This is the form Python's `json.dumps(value, indent=2,
sort_keys=True)` produces, followed by a newline. Integers are JSON integers. A magnitude is a JSON string holding the network magnitude in magnitude
units with exactly one decimal place, a leading `-` for negative values and a leading `0` before the
decimal point when the whole part is zero. A missing value is JSON `null`. Lists of event numbers are
in ascending numeric order.

On standard output the program writes the name of each report it wrote, one per line, in ascending
byte order of the names, and nothing else.

## data_quality.json

- `reading_rows`: integer, the number of data rows of amplitudes.csv.
- `readings_in_force`: integer, the number of in-force readings.
- `superseded`: integer, the number of superseded readings.
- `withdrawn`: integer, the number of withdrawals.
- `orphan_unknown_event`: integer, the number of orphans of unknown event.
- `orphan_unknown_code`: integer, the number of orphans of unknown code.
- `events_without_magnitude`: list of event numbers of origins without a network magnitude.
- `events_outside_regions`: list of event numbers of unassigned magnitude-bearing events.

## policy_audit.json

- `bulletin_event_count`: integer, the number of agency bulletin rows whose event appears in
  origins.csv.
- `set_aside`: object with integer keys `beyond_distance`, `clipped_component`, `duplicate` and
  `not_operating`, as the set-aside counts and the duplicate rule of the record dictionary define them.
- `stations`: object keyed by station key, holding one entry for every station that qualifies for at
  least one event; each entry is an object with the integer `correction_centi`, the station
  correction in force at the origin of the latest event the station qualifies for.

## region_East.json, region_North.json, region_South.json, region_West.json

A region is in scope when at least one magnitude-bearing event belongs to it. An out-of-scope region
report holds exactly `region` (the region name) and `in_scope` (`false`). An in-scope region report
holds:

- `region`: string, the region name.
- `in_scope`: `true`.
- `event_count`: integer, the magnitude-bearing events of the region.
- `mainshock_count`: integer, the mainshocks among them.
- `dependent_count`: integer, the dependents among them.
- `energy_j`: integer, their radiated energy summed.
- `largest_event`: object with `event` (integer) and `magnitude` (magnitude string), the largest
  event of the region.
- `daily_mainshocks`: object keyed by bulletin day `YYYY-MM-DD`, holding the number of mainshocks
  of the region on that day, for every day with at least one.
- `busiest_day`: string `YYYY-MM-DD` or `null`, the busiest day of the region.
- `energy_alert`: boolean, whether the region raises an energy alert.

## segment_commercial.json, segment_public.json

A segment holds the stations whose host matches its name. A segment is in scope when at least one of
its stations has at least one residual. An out-of-scope segment report holds exactly `segment` (the
segment name) and `in_scope` (`false`). An in-scope segment report holds:

- `segment`: string, the segment name.
- `in_scope`: `true`.
- `stations`: list of objects, one for every station of the segment with at least one residual, in
  ascending order of station key, each holding `station` (string), `readings` (integer, the number
  of its residuals), `residual_sum_centi` (integer, their sum), `mean_residual_centi` (integer, its
  mean residual) and `flagged` (boolean).
- `flagged_count`: integer, the number of flagged stations listed.

## summary.json

- `event_count`: integer, the number of data rows of origins.csv.
- `magnitude_event_count`: integer, the number of magnitude-bearing events.
- `mainshock_count`: integer, the number of mainshocks.
- `dependent_count`: integer, the number of dependents.
- `largest_event`: object with `event` and `magnitude`, the largest of all magnitude-bearing events,
  or `null` when there is none.
- `total_energy_j`: integer, the radiated energy of all magnitude-bearing events summed.
- `mainshock_energy_j`: integer, the radiated energy of all mainshocks summed.
- `mainshocks_by_unit`: object with integer keys `0`, `1`, `2` and `3`, as the section Mainshocks by
  unit defines them.
- `energy_reconciliation`: object with `regions_j` (the `energy_j` of the in-scope region reports
  summed), `unassigned_j` (the radiated energy of unassigned magnitude-bearing events summed) and
  `total_j` (equal to `total_energy_j`).
