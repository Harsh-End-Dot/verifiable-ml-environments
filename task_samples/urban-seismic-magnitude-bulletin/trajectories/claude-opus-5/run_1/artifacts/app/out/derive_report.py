#!/usr/bin/env python3
"""Derive the monthly local-magnitude bulletin reports of an urban seismic network extract.

Usage: python3 derive_report.py DATA_DIR OUT_DIR
"""

import csv
import json
import math
import os
import sys
from decimal import Decimal
from fractions import Fraction
from math import isqrt

REGION_REPORT = "region_%s.json"
SEGMENT_REPORT = "segment_%s.json"
SEGMENTS = ("commercial", "public")

# ---------------------------------------------------------------- primitives


def read_csv(path):
    with open(path, "r", encoding="utf-8", newline="") as handle:
        return [dict(row) for row in csv.DictReader(handle)]


def read_json(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def days_from_civil(year, month, day):
    y = year - (1 if month <= 2 else 0)
    era = (y if y >= 0 else y - 399) // 400
    yoe = y - era * 400
    doy = (153 * (month + (-3 if month > 2 else 9)) + 2) // 5 + day - 1
    doe = yoe * 365 + yoe // 4 - yoe // 100 + doy
    return era * 146097 + doe - 719468


def civil_from_days(z):
    z += 719468
    era = (z if z >= 0 else z - 146096) // 146097
    doe = z - era * 146097
    yoe = (doe - doe // 1460 + doe // 36524 - doe // 146096) // 365
    year = yoe + era * 400
    doy = doe - (365 * yoe + yoe // 4 - yoe // 100)
    mp = (5 * doy + 2) // 153
    day = doy - (153 * mp + 2) // 5 + 1
    month = mp + (3 if mp < 10 else -9)
    return year + (1 if month <= 2 else 0), month, day


def parse_instant(text):
    """Parse YYYY-MM-DDTHH:MM:SSZ into whole seconds since the epoch."""
    text = text.strip()
    return (
        days_from_civil(int(text[0:4]), int(text[5:7]), int(text[8:10])) * 86400
        + int(text[11:13]) * 3600
        + int(text[14:16]) * 60
        + int(text[17:19])
    )


def parse_date(text):
    text = text.strip()
    return days_from_civil(int(text[0:4]), int(text[5:7]), int(text[8:10])) * 86400


def date_string(epoch_seconds):
    year, month, day = civil_from_days(epoch_seconds // 86400)
    return "%04d-%02d-%02d" % (year, month, day)


def round_half_up(value):
    """Round a Fraction to the nearest integer, exact halves towards +infinity."""
    return math.floor(value + Fraction(1, 2))


def magnitude_string(tenths):
    sign = "-" if tenths < 0 else ""
    whole, frac = divmod(abs(tenths), 10)
    return "%s%d.%d" % (sign, whole, frac)


_AMPLITUDE_TERMS = {}


def amplitude_term(amp_pp_nm):
    """One hundred times log10 of the zero-to-peak amplitude, rounded down.

    Computed exactly: the term is the greatest integer t with 10**t <= (amp/2)**100.
    """
    cached = _AMPLITUDE_TERMS.get(amp_pp_nm)
    if cached is not None:
        return cached
    power = Fraction(amp_pp_nm, 2) ** 100
    numerator, denominator = power.numerator, power.denominator
    term = int(math.floor(100.0 * math.log10(amp_pp_nm / 2.0)))

    def fits(candidate):
        if candidate >= 0:
            return 10 ** candidate * denominator <= numerator
        return denominator <= numerator * 10 ** (-candidate)

    while not fits(term):
        term -= 1
    while fits(term + 1):
        term += 1
    _AMPLITUDE_TERMS[amp_pp_nm] = term
    return term


def whole_km(squared_metres):
    """Round sqrt(squared_metres) / 1000 to a whole number, exact halves up."""
    candidate = isqrt(squared_metres) // 1000
    while squared_metres >= ((2 * candidate + 1) * 500) ** 2:
        candidate += 1
    return candidate


# ------------------------------------------------------------------- extract


class Extract(object):
    """An extract in the layout the record dictionary defines."""

    def __init__(self, data_dir):
        self.thresholds = read_json(os.path.join(data_dir, "thresholds.json"))
        self.civil_time = read_json(os.path.join(data_dir, "civil_time.json"))
        self.summer_from = parse_instant(self.civil_time["summer_from_utc"])
        self.summer_to = parse_instant(self.civil_time["summer_to_utc"])
        self.standard_offset = int(self.civil_time["standard_offset_minutes"]) * 60
        self.summer_offset = int(self.civil_time["summer_offset_minutes"]) * 60

        self.bands = sorted(
            (
                int(band["from_tenths"]),
                int(band["before_s"]),
                int(band["after_s"]),
                int(band["radius_m"]),
            )
            for band in read_json(os.path.join(data_dir, "declustering.json"))["bands"]
        )

        self.origins = {}
        origin_rows = read_csv(os.path.join(data_dir, "origins.csv"))
        self.origin_row_count = len(origin_rows)
        for row in origin_rows:
            event = int(row["event"])
            self.origins[event] = {
                "event": event,
                "origin": parse_instant(row["origin_utc"]),
                "east": int(row["east_m"]),
                "north": int(row["north_m"]),
                "depth": int(row["depth_m"]),
            }

        self.stations = {}
        for row in read_csv(os.path.join(data_dir, "stations.csv")):
            closed = row["closed_utc"].strip()
            self.stations[row["station"]] = {
                "station": row["station"],
                "host": row["host"],
                "east": int(row["east_m"]),
                "north": int(row["north_m"]),
                "elev": int(row["elev_m"]),
                "opened": parse_instant(row["opened_utc"]),
                "closed": parse_instant(closed) if closed else None,
            }

        self.code_intervals = {}
        for row in read_csv(os.path.join(data_dir, "station_codes.csv")):
            valid_to = row["valid_to_utc"].strip()
            self.code_intervals.setdefault(row["code"], []).append(
                (
                    parse_instant(row["valid_from_utc"]),
                    parse_instant(valid_to) if valid_to else None,
                    row["station"],
                )
            )

        self.corrections = {}
        for row in read_csv(os.path.join(data_dir, "station_correction_register.csv")):
            centi = int((Decimal(row["correction"]) * 100).to_integral_exact())
            self.corrections.setdefault(row["code"], []).append(
                (parse_date(row["adopted"]), centi)
            )
        for entries in self.corrections.values():
            entries.sort()

        self.attenuation = {}
        for row in read_csv(os.path.join(data_dir, "attenuation.csv")):
            self.attenuation[int(row["distance_km"])] = int(row["term_centi"])

        self.energy = {}
        for row in read_csv(os.path.join(data_dir, "energy_classes.csv")):
            self.energy[int(row["tenths"])] = int(row["energy_j"])

        self.regions = []
        for row in read_csv(os.path.join(data_dir, "region_bounds.csv")):
            self.regions.append(
                (
                    row["region"],
                    int(row["east_from_m"]),
                    int(row["east_to_m"]),
                    int(row["north_from_m"]),
                    int(row["north_to_m"]),
                )
            )

        self.bulletin = [
            int(row["event"])
            for row in read_csv(os.path.join(data_dir, "agency_bulletin.csv"))
        ]

        self.readings = []
        for row in read_csv(os.path.join(data_dir, "amplitudes.csv")):
            amp = row["amp_pp_nm"].strip()
            replaces = row["replaces"].strip()
            self.readings.append(
                {
                    "reading": int(row["reading"]),
                    "event": int(row["event"]),
                    "code": row["code"],
                    "component": row["component"],
                    "amp": int(amp) if amp else None,
                    "clipped": row["clipped"].strip() == "Y",
                    "replaces": int(replaces) if replaces else None,
                }
            )

    def resolve_code(self, code, instant):
        for valid_from, valid_to, station in self.code_intervals.get(code, ()):
            if instant >= valid_from and (valid_to is None or instant < valid_to):
                return station
        return None

    def correction_centi(self, code, instant):
        in_force = 0
        for adopted, centi in self.corrections.get(code, ()):
            if adopted <= instant:
                in_force = centi
        return in_force

    def operating(self, station, instant):
        if instant < station["opened"]:
            return False
        return station["closed"] is None or instant < station["closed"]

    def region_of(self, east, north):
        for name, east_from, east_to, north_from, north_to in self.regions:
            if east_from <= east < east_to and north_from <= north < north_to:
                return name
        return None

    def bulletin_day(self, instant):
        if self.summer_from <= instant < self.summer_to:
            return date_string(instant + self.summer_offset)
        return date_string(instant + self.standard_offset)

    def band_for(self, tenths):
        chosen = self.bands[0]
        for band in self.bands:
            if band[0] <= tenths:
                chosen = band
        return chosen


# ------------------------------------------------------------------ pipeline


def resolve_readings(extract):
    """Apply the supersede, withdrawal, orphan and duplicate rules."""
    ids = set(reading["reading"] for reading in extract.readings)
    superseded = set()
    withdrawn = 0
    for reading in extract.readings:
        if reading["amp"] is None:
            withdrawn += 1
        if reading["replaces"] is not None and reading["replaces"] in ids:
            superseded.add(reading["replaces"])

    in_force = [
        reading
        for reading in extract.readings
        if reading["reading"] not in superseded and reading["amp"] is not None
    ]

    orphan_event = 0
    orphan_code = 0
    resolved = []
    for reading in in_force:
        origin = extract.origins.get(reading["event"])
        if origin is None:
            orphan_event += 1
            continue
        station = extract.resolve_code(reading["code"], origin["origin"])
        if station is None or station not in extract.stations:
            orphan_code += 1
            continue
        entry = dict(reading)
        entry["station"] = station
        resolved.append(entry)

    groups = {}
    for reading in resolved:
        key = (reading["event"], reading["station"], reading["component"])
        groups.setdefault(key, []).append(reading)
    counting = []
    duplicates = 0
    for key in sorted(groups):
        members = sorted(groups[key], key=lambda item: item["reading"])
        duplicates += len(members) - 1
        counting.append(members[-1])

    return {
        "reading_rows": len(extract.readings),
        "readings_in_force": len(in_force),
        "superseded": len(superseded),
        "withdrawn": withdrawn,
        "orphan_unknown_event": orphan_event,
        "orphan_unknown_code": orphan_code,
        "duplicate": duplicates,
        "counting": counting,
    }


def station_magnitudes(extract, counting):
    """Qualify stations, form station magnitudes and the set-aside counts."""
    pairs = {}
    for reading in counting:
        if reading["component"] == "Z":
            continue
        pairs.setdefault((reading["event"], reading["station"]), []).append(reading)

    max_distance = int(extract.thresholds["max_distance_km"])
    set_aside = {"beyond_distance": 0, "clipped_component": 0, "not_operating": 0}
    qualifying = {}

    for key in sorted(pairs):
        event, station_key = key
        horizontals = pairs[key]
        origin = extract.origins[event]
        station = extract.stations[station_key]

        set_aside["clipped_component"] += sum(
            1 for reading in horizontals if reading["clipped"]
        )
        operating = extract.operating(station, origin["origin"])
        if not operating:
            set_aside["not_operating"] += 1

        vertical = origin["depth"] + station["elev"]
        east_delta = station["east"] - origin["east"]
        north_delta = station["north"] - origin["north"]
        distance_km = whole_km(
            east_delta * east_delta + north_delta * north_delta + vertical * vertical
        )
        if distance_km > max_distance:
            set_aside["beyond_distance"] += 1

        usable = [reading for reading in horizontals if not reading["clipped"]]
        if not usable or not operating or distance_km > max_distance:
            continue
        term = extract.attenuation.get(distance_km)
        if term is None:
            continue

        best = max(usable, key=lambda item: (item["amp"], item["reading"]))
        centi = (
            amplitude_term(best["amp"])
            + term
            + extract.correction_centi(best["code"], origin["origin"])
        )
        qualifying.setdefault(event, {})[station_key] = (centi, best["code"])

    return set_aside, qualifying


def network_magnitudes(extract, qualifying):
    min_stations = int(extract.thresholds["min_stations"])
    magnitudes = {}
    for event, stations in qualifying.items():
        if len(stations) < min_stations:
            continue
        total = sum(centi for centi, _ in stations.values())
        magnitudes[event] = round_half_up(Fraction(total, 10 * len(stations)))
    return magnitudes


def declustering_order(extract, magnitudes):
    """Greatest magnitude first, then the later origin, then the greater event."""
    return sorted(
        magnitudes,
        key=lambda event: (-magnitudes[event], -extract.origins[event]["origin"], -event),
    )


def decluster(extract, magnitudes, order):
    classification = {}
    for event in order:
        if event in classification:
            continue
        classification[event] = "mainshock"
        _, before_s, after_s, radius_m = extract.band_for(magnitudes[event])
        origin = extract.origins[event]
        radius_squared = radius_m * radius_m
        for other in order:
            if other in classification:
                continue
            other_origin = extract.origins[other]
            if not (
                origin["origin"] - before_s
                <= other_origin["origin"]
                < origin["origin"] + after_s
            ):
                continue
            east_delta = other_origin["east"] - origin["east"]
            north_delta = other_origin["north"] - origin["north"]
            if east_delta * east_delta + north_delta * north_delta <= radius_squared:
                classification[other] = "dependent"
    return classification


def residual_tally(extract, qualifying, magnitudes):
    listed = set(extract.bulletin)
    tally = {}
    for event in sorted(magnitudes):
        if event in listed:
            continue
        for station_key in sorted(qualifying[event]):
            centi = qualifying[event][station_key][0]
            entry = tally.setdefault(station_key, [0, 0])
            entry[0] += 1
            entry[1] += centi - 10 * magnitudes[event]
    return tally


# ------------------------------------------------------------------- reports


def build_reports(extract):
    resolution = resolve_readings(extract)
    set_aside, qualifying = station_magnitudes(extract, resolution["counting"])
    magnitudes = network_magnitudes(extract, qualifying)
    order = declustering_order(extract, magnitudes)
    classification = decluster(extract, magnitudes, order)
    rank = dict((event, index) for index, event in enumerate(order))
    energy_of = dict((event, extract.energy[magnitudes[event]]) for event in magnitudes)
    alert_threshold = int(extract.thresholds["region_energy_alert_j"])

    def largest_entry(events):
        event = min(events, key=lambda item: rank[item])
        return {"event": event, "magnitude": magnitude_string(magnitudes[event])}

    reports = {}

    region_members = {}
    unassigned = []
    for event in sorted(magnitudes):
        origin = extract.origins[event]
        name = extract.region_of(origin["east"], origin["north"])
        if name is None:
            unassigned.append(event)
        else:
            region_members.setdefault(name, []).append(event)

    regions_energy = 0
    for region in extract.regions:
        name = region[0]
        members = region_members.get(name, [])
        if not members:
            reports[REGION_REPORT % name] = {"region": name, "in_scope": False}
            continue
        daily = {}
        for event in members:
            if classification[event] == "mainshock":
                day = extract.bulletin_day(extract.origins[event]["origin"])
                daily[day] = daily.get(day, 0) + 1
        busiest = min(daily, key=lambda day: (-daily[day], day)) if daily else None
        energy = sum(energy_of[event] for event in members)
        regions_energy += energy
        mainshocks = sum(1 for event in members if classification[event] == "mainshock")
        reports[REGION_REPORT % name] = {
            "region": name,
            "in_scope": True,
            "event_count": len(members),
            "mainshock_count": mainshocks,
            "dependent_count": len(members) - mainshocks,
            "energy_j": energy,
            "largest_event": largest_entry(members),
            "daily_mainshocks": daily,
            "busiest_day": busiest,
            "energy_alert": energy >= alert_threshold,
        }

    by_unit = dict((str(unit), 0) for unit in range(4))
    mainshock_energy = 0
    mainshock_count = 0
    for event in sorted(magnitudes):
        if classification[event] != "mainshock":
            continue
        mainshock_count += 1
        mainshock_energy += energy_of[event]
        unit = magnitudes[event] // 10
        unit = 0 if unit < 0 else (3 if unit > 3 else unit)
        by_unit[str(unit)] += 1
    total_energy = sum(energy_of.values())
    reports["summary.json"] = {
        "event_count": extract.origin_row_count,
        "magnitude_event_count": len(magnitudes),
        "mainshock_count": mainshock_count,
        "dependent_count": len(magnitudes) - mainshock_count,
        "largest_event": largest_entry(magnitudes) if magnitudes else None,
        "total_energy_j": total_energy,
        "mainshock_energy_j": mainshock_energy,
        "mainshocks_by_unit": by_unit,
        "energy_reconciliation": {
            "regions_j": regions_energy,
            "unassigned_j": sum(energy_of[event] for event in unassigned),
            "total_j": total_energy,
        },
    }

    reports["data_quality.json"] = {
        "reading_rows": resolution["reading_rows"],
        "readings_in_force": resolution["readings_in_force"],
        "superseded": resolution["superseded"],
        "withdrawn": resolution["withdrawn"],
        "orphan_unknown_event": resolution["orphan_unknown_event"],
        "orphan_unknown_code": resolution["orphan_unknown_code"],
        "events_without_magnitude": sorted(
            event for event in extract.origins if event not in magnitudes
        ),
        "events_outside_regions": unassigned,
    }

    latest = {}
    for event in sorted(qualifying):
        origin = extract.origins[event]["origin"]
        for station_key, (_, code) in sorted(qualifying[event].items()):
            current = latest.get(station_key)
            if current is None or (origin, event) > current[:2]:
                latest[station_key] = (origin, event, code)
    audit_stations = {}
    for station_key in sorted(latest):
        origin, _, code = latest[station_key]
        audit_stations[station_key] = {
            "correction_centi": extract.correction_centi(code, origin)
        }
    audit_set_aside = dict(set_aside)
    audit_set_aside["duplicate"] = resolution["duplicate"]
    reports["policy_audit.json"] = {
        "bulletin_event_count": sum(
            1 for event in extract.bulletin if event in extract.origins
        ),
        "set_aside": audit_set_aside,
        "stations": audit_stations,
    }

    tally = residual_tally(extract, qualifying, magnitudes)
    alert_centi = int(extract.thresholds["residual_alert_centi"])
    for segment in SEGMENTS:
        listed = []
        flagged_count = 0
        for station_key in sorted(extract.stations):
            if extract.stations[station_key]["host"] != segment:
                continue
            if station_key not in tally:
                continue
            count, total = tally[station_key]
            mean = round_half_up(Fraction(total, count))
            flagged = abs(mean) >= alert_centi
            if flagged:
                flagged_count += 1
            listed.append(
                {
                    "station": station_key,
                    "readings": count,
                    "residual_sum_centi": total,
                    "mean_residual_centi": mean,
                    "flagged": flagged,
                }
            )
        if listed:
            reports[SEGMENT_REPORT % segment] = {
                "segment": segment,
                "in_scope": True,
                "stations": listed,
                "flagged_count": flagged_count,
            }
        else:
            reports[SEGMENT_REPORT % segment] = {"segment": segment, "in_scope": False}

    return reports


def main(argv):
    if len(argv) != 3:
        sys.stderr.write("usage: derive_report.py DATA_DIR OUT_DIR\n")
        return 2
    data_dir, out_dir = argv[1], argv[2]
    reports = build_reports(Extract(data_dir))
    os.makedirs(out_dir, exist_ok=True)
    for name in sorted(reports):
        text = json.dumps(reports[name], indent=2, sort_keys=True) + "\n"
        with open(os.path.join(out_dir, name), "w", encoding="utf-8", newline="\n") as out:
            out.write(text)
        sys.stdout.write(name + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
