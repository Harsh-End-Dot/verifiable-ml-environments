# Report layout

The program writes nine JSON reports: summary.json, policy_audit.json, data_quality.json, region_North.json, region_South.json, region_West.json, region_East.json, segment_commercial.json and segment_public.json. Each report is one JSON object serialized exactly as Python's json.dumps produces it with indent=2 and sort_keys=True and no other option, followed by a single newline. Keys therefore appear in sorted order at every level. Every count, current and charge is a JSON integer. A UTC instant is written YYYY-MM-DDTHH:MM:SSZ and a UTC minute YYYY-MM-DDTHH:MMZ. A local date is written YYYY-MM-DD. Each field's meaning is the rule of the processing standard (network_standard.md) that the field names.

On success the program writes to standard output one line per report, in the order the reports are listed in the first sentence above: the report's file name, one space, and the report's size in bytes. It writes nothing else to standard output.

## data_quality.json

- input_rows: object mapping the file name of every CSV file of the extract to its number of data rows, the header row not counted.
- orphan_report_ids: list of the report_id of every orphan, ascending.
- out_of_period_report_ids: list of the report_id of every report out of period, ascending.
- resent_report_ids: list of the report_id of every re-send, ascending.

## policy_audit.json

- alert_decisions: list with one object per region in the order North, South, West, East, each with region (name), strokes (the region's stroke count), threshold (its alert_policy.json entry) and on_alert (boolean, the alert decision).
- calibration_use: list with one object per row of calibration_epochs.csv, ordered by sensor_id in character order and then by effective_utc ascending, each with sensor_id, effective_utc (UTC instant) and reports (the number of counted reports for which that epoch is the one in force).
- vetoed_reports: list with one object per vetoed report, ascending by report_id, each with report_id, sensor_id and window_id (the window recorded by the self-test veto).

## region_North.json, region_South.json, region_West.json, region_East.json

A region on storm alert has the keys:

- busiest_minute: object with utc (the busiest minute, as a UTC minute) and strokes (its stroke count).
- charge_index_a: the charge index of the region's strokes.
- in_scope: true.
- local_days: list with one object per local date that holds at least one stroke of the region, ascending by date, each with date and strokes.
- peak_stroke: object with utc (the peak stroke's instant) and current_a (its signed peak current).
- region: the region name.
- sensors_reporting: the region's sensors reporting.
- strokes: the region's stroke count.
- strokes_by_band: object with faint, moderate and severe stroke counts.
- strokes_by_polarity: object with negative and positive stroke counts.

A region that is not on alert has exactly two keys: in_scope, false, and region, the region name.

## segment_commercial.json, segment_public.json

- charge_index_a: the charge index of the segment's counted reports.
- reports_counted: the number of counted reports from the segment's sensors.
- reports_vetoed: the number of vetoed reports from the segment's sensors.
- segment: commercial or public.
- sensors: list with one object per registered sensor of the segment, ordered by sensor_id in character order, each with sensor_id and reports_counted.
- strokes_joined: the segment's strokes joined.

## summary.json

- charge_index_a: the charge index of all strokes.
- period_end_utc and period_start_utc: the period bounds, as UTC instants.
- reconciliation: object with reports_in (the number of report rows), reports_counted, reports_vetoed, reports_excluded and residual, as the reconciliation rule defines them.
- regions_on_alert: list of the names of the regions on storm alert, in the order North, South, West, East.
- reports_counted, reports_in, reports_orphaned, reports_out_of_period, reports_resent and reports_vetoed: the numbers of counted reports, report rows, orphans, reports out of period, re-sends and vetoed reports.
- strokes: the number of strokes in all regions.
- strokes_by_band: object with faint, moderate and severe stroke counts over all regions.
- strokes_by_polarity: object with negative and positive stroke counts over all regions.
