# Record dictionary

Every file of an extract is UTF-8 text with LF line endings. CSV files have one header row and use commas without quoting. Instants written with a trailing Z are UTC; sensor clock readings and local wall times carry no zone letter. All instants are written as YYYY-MM-DDTHH:MM:SS. The files are described in alphabetical order.

## alert_policy.json

Object with key alert_strokes, mapping each region name (North, South, West, East) to an integer threshold used by the alert decision of the standard.

## calibration_epochs.csv

One row per calibration epoch of a sensor, in no particular order. Columns: sensor_id; effective_utc, the UTC instant at which the epoch's calibration was applied; gain_ma_per_count, a positive integer in milliamperes per count. Every sensor has an epoch whose effective_utc lies before the period.

## current_bands.json

Object with key bands, mapping each region name to an object with moderate_from_ka and severe_from_ka: the region's moderate and severe band edges, written as decimal text with two decimals in kiloamperes. Every band edge is a multiple of 0.05 kiloamperes.

## network_profile.json

Object with the network name and the period bounds period_start_utc and period_end_utc.

## owners.json

Object with key owners, mapping each owner code to an object with name and segment. A segment is commercial or public.

## receive_tally.csv

The network central processor's receive tally. One row per region and UTC second in which the processor received at least one first transmission from a registered sensor of that region; a second with no row had none. Columns: region; utc_second; first_transmissions, the number of first transmissions from registered sensors of the region whose instant falls in that second. The tally covers the seconds of the period only. A transmission lost on the link is missing from the tally, and the tally never counts a transmission that was not made. Re-sends are not transmissions for the tally.

## region_zones.json

Object with key zones, mapping each region name to an object with standard_offset_min and daylight_offset_min (integer minutes east of UTC) and daylight_from_utc (the UTC instant from which daylight_offset_min applies, or null).

## selftest_windows.csv

One row per self-test window. Columns: window_id; sensor_id; local_start and local_end, wall-clock times in the local time of the sensor's region.

## sensor_clock_register_final.json

The clock offset register issued by network operations before the period. Keys: register, status, issued_utc, and offsets_s, mapping sensor ids to whole seconds.

## sensor_models.json

Object with key models, mapping each sensor model to an object with amplitude_sign. A model whose amplitude_sign is as_recorded writes amplitudes with their physical sign; a model whose amplitude_sign is inverted writes them with the opposite sign. A report's corrected amplitude is its amplitude for an as_recorded model and its amplitude with the sign reversed for an inverted model.

## sensor_reports.csv

One row per received report, in archive order. Columns: report_id, a positive integer unique to the row; sensor_id; seq, the sensor's own report sequence number, increasing with the sensor's clock; sensor_stamp, the sensor clock reading of the detected stroke, in whole seconds; amplitude, a signed integer in counts.

## sensors.csv

One row per registered sensor. Columns: sensor_id; region (North, South, West or East); owner, an owner code of owners.json; model, a model of sensor_models.json; timing, gps for a sensor with a GPS timing receiver and free for a sensor without one; nominal_offset_s, the clock offset entered for the sensor at commissioning, in whole seconds.

## Sensor clock offset

A sensor's clock offset is UTC minus the sensor clock reading, in whole seconds, and is a whole number from -19 through 19. Each sensor's clock runs at a fixed offset from UTC: the offset is the same for every report the sensor makes. For a gps sensor, a timing check measures the offset as gps_utc minus sensor_stamp. A free sensor has no timing checks.

## timing_checks.csv

One row per timing check of a gps sensor, in no particular order. Columns: check_id; sensor_id; sensor_stamp, the sensor clock reading at the check; gps_utc, the GPS time of the same moment.
