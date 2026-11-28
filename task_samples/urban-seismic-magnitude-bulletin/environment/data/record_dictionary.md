# Record Dictionary

Every file of an extract is UTF-8 text. CSV files have a header row and comma-separated fields.
Instants are written `YYYY-MM-DDTHH:MM:SSZ` in UTC. Coordinates are whole metres on the network
grid: east and north are horizontal, depth is below the datum and elevation is above it. The bulletin
standard defines every quantity derived from these files.

## agency_bulletin.csv

The bulletin of the national agency. Columns: `event` (event number), `ml` (magnitude in magnitude
units with one decimal place). Rows are in no particular order.

## amplitudes.csv

Amplitude readings. Columns:

- `reading`: reading number, a positive integer unique within the file.
- `event`: event number.
- `code`: station code, resolved under station_codes.csv.
- `component`: `E` or `N` for the two horizontal components, `Z` for the vertical component.
- `amp_pp_nm`: peak-to-peak amplitude in whole nanometres; blank on a withdrawal.
- `clipped`: `Y` when the trace saturated, `N` otherwise.
- `replaces`: the reading number of the reading this row revises, or blank.

A row that names a reading in `replaces` supersedes that reading, and a superseded reading no longer
counts. A row with a blank amplitude is a withdrawal: it supersedes the reading it names and does not
count itself. A `replaces` value that names no reading of the file supersedes nothing. A reading is in
force when no row supersedes it and it is not a withdrawal.

When more than one in-force reading remains for the same event, station and component, the reading
with the greatest reading number counts and each of the others is set aside as a duplicate.

An in-force reading whose event is absent from origins.csv is an orphan of unknown event. An
in-force reading whose code names no station at the origin instant of its event is an orphan of
unknown code. Orphans enter no magnitude.

Clipping condition: a horizontal component marked clipped is set aside, and the station amplitude
then comes from the remaining horizontal component alone. A station whose horizontal components are
all set aside or absent does not qualify for that event.

Qualification: a station qualifies for an event when it has a horizontal component that the clipping
condition leaves usable, it is operating at the origin instant of the event (stations.csv), and its
hypocentral distance is at most the maximum distance in thresholds.json.

Set-aside counts: they are taken over every station and event pair that has at least one in-force
horizontal reading. Each horizontal reading that still counts after the duplicate rule and is
marked clipped counts once as a clipped component. A pair whose station is not operating at the
origin instant counts once as not operating. A pair whose hypocentral distance exceeds the maximum
distance counts once as beyond distance. The counts are independent of one another.

## attenuation.csv

Columns: `distance_km` (whole kilometres of hypocentral distance), `term_centi` (attenuation term in
hundredths of a magnitude unit).

## civil_time.json

Keys: `standard_offset_minutes`, `summer_offset_minutes`, `summer_from_utc` (summer start instant),
`summer_to_utc` (summer end instant).

## declustering.json

Key `bands`: a list of declustering bands. Each band has `from_tenths` (starting magnitude in tenths),
`before_s` (before window in seconds), `after_s` (after window in seconds) and `radius_m` (radius in
metres).

## energy_classes.csv

Columns: `tenths` (network magnitude in tenths), `energy_j` (radiated energy in whole joules).

## origins.csv

Located events. Columns: `event` (event number, a positive integer), `origin_utc` (origin instant),
`east_m`, `north_m` (epicentre), `depth_m` (depth below the datum). Rows are in no particular order.

## region_bounds.csv

Columns: `region`, `east_from_m`, `east_to_m`, `north_from_m`, `north_to_m`. The `from` values are
lower edges and the `to` values are upper edges.

## station_codes.csv

Columns: `code`, `station`, `valid_from_utc`, `valid_to_utc`. A code names the station from
`valid_from_utc`, which is included, until `valid_to_utc`, which is excluded; a blank `valid_to_utc`
leaves the interval open. A code may name different stations in different intervals. The code of a
reading is resolved at the origin instant of the reading's event.

## station_correction_register.csv

The register of adopted station corrections. Columns: `code`, `correction` (magnitude units),
`adopted` (date).

## stations.csv

Columns: `station` (station key), `host` (`commercial` or `public`), `east_m`, `north_m`, `elev_m`
(elevation above the datum), `opened_utc`, `closed_utc`. A station is operating from `opened_utc`,
which is included, until `closed_utc`, which is excluded; a blank `closed_utc` means the station is
still operating.

## thresholds.json

Keys: `min_stations` (minimum number of qualifying stations), `max_distance_km` (maximum distance in
whole kilometres), `residual_alert_centi` (residual alert threshold in hundredths),
`region_energy_alert_j` (region energy alert threshold in joules).
