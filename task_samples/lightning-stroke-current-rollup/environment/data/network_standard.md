# Lightning detection network: stroke processing standard

This standard governs how the network centre turns the sensor reports of one extract into strokes and roll-ups. Its sections are in alphabetical order. Field names refer to the record dictionary (record_dictionary.md), and the report layout (report_layout.md) gives the shape of every report.

## Alert decision

A region is on storm alert when its stroke count is equal to or greater than the region's entry in alert_policy.json. A region that is not on alert is out of scope for its regional report.

## Band classification

A stroke's band follows from the magnitude of its peak current, compared with the two band edges of the stroke's region in current_bands.json. The band is faint when the magnitude is below the moderate edge, moderate when it is equal to or above the moderate edge and below the severe edge, and severe when it is equal to or above the severe edge. Band edges are written in kiloamperes; one kiloampere is 1000 amperes.

## Busiest minute

A region's busiest minute is the UTC minute, from second 00 through second 59, that holds the most strokes of the region. When several minutes hold the same largest number, the earliest of them is the busiest minute.

## Calibration

A report's peak current, in amperes, is its corrected amplitude multiplied by the gain in force for the report, divided by 1000, and rounded to the nearest whole ampere, with an exact half rounded away from zero. The corrected amplitude is defined in the record dictionary under sensor_models.json. The gain in force for a report is the gain_ma_per_count of the calibration epoch of the report's sensor that has the latest effective_utc strictly earlier than the report's instant. An epoch therefore governs the instants after its effective_utc, up to and including the effective_utc of the sensor's next epoch.

## Charge index

The charge index of a set of strokes is the sum of the magnitudes of their peak currents, in amperes. The charge index of a set of counted reports is the sum of the magnitudes of the reports' peak currents, in amperes.

## Counted report

A counted report is a first transmission from a registered sensor whose instant lies inside the period and which is not vetoed. Only counted reports form strokes and enter the counts of counted reports.

## Instant

A report's instant is its sensor_stamp plus the clock offset of its sensor in force for that report, as the record dictionary defines the sensor clock offset. Every rule of this standard that refers to the time of a report uses its instant.

## Local time

The local time of an instant in a region is the instant plus the UTC offset of the region in force at that instant, from region_zones.json. The offset in force is standard_offset_min before daylight_from_utc and daylight_offset_min from daylight_from_utc on, that instant included. A region whose daylight_from_utc is null keeps standard_offset_min throughout. The local date of an instant is the calendar date of its local time.

## Orphan

A report whose sensor_id is not a sensor_id of sensors.csv is an orphan. Sensor ids are compared character by character, with upper and lower case distinct. An orphan belongs to no region, no segment and no stroke.

## Out of period

The period runs from period_start_utc, included, to period_end_utc, excluded (network_profile.json). A first transmission from a registered sensor whose instant lies outside the period is out of period.

## Peak stroke

A region's peak stroke is its stroke with the largest peak-current magnitude. When several strokes share that magnitude, the one with the earliest instant is the peak stroke.

## Reconciliation

Every report row of sensor_reports.csv is exactly one of: an orphan, a re-send, out of period, vetoed, or counted. The reconciliation residual is the number of report rows minus the counted reports, the vetoed reports and the excluded reports, where the excluded reports are the orphans, the re-sends and the reports out of period together.

## Re-send

A sensor may transmit the same report more than once. Reports from a registered sensor that share sensor_id and seq are copies of one report: the copy with the lowest report_id is the first transmission, and every other copy is a re-send.

## Segment

A sensor belongs to the segment of its owner in owners.json. A segment's strokes joined are the strokes that contain at least one counted report from a sensor of that segment.

## Self-test veto

A first transmission from a registered sensor, with its instant inside the period, is vetoed when the local time of its instant, in the sensor's region, lies inside a self-test window of the same sensor in selftest_windows.csv: at or after local_start and before local_end. When several windows of the sensor contain it, the window with the smallest window_id is the one recorded.

## Strokes

Counted reports from one region whose instants fall in the same UTC second form one stroke at that second. A stroke's peak current is the lower median of the peak currents of its reports: the middle value when their number is odd, and the lower of the two middle values when it is even. A stroke is negative when its peak current is below zero and positive otherwise.

## Sensors reporting

A region's sensors reporting is the number of distinct sensors of the region with at least one counted report.
