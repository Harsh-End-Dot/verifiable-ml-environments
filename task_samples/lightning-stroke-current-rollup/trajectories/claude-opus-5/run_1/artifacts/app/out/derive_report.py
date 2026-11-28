#!/usr/bin/env python3
"""Derive the nine reports of a lightning detection network extract.

Usage: python3 derive_report.py DATA_DIR OUT_DIR
"""

import collections
import csv
import json
import os
import sys
from datetime import datetime, timedelta
from decimal import Decimal

REGION_ORDER = ["North", "South", "West", "East"]
SEGMENT_ORDER = ["commercial", "public"]
OFFSET_RANGE = range(-19, 20)
REPORT_NAMES = [
    "summary.json",
    "policy_audit.json",
    "data_quality.json",
    "region_North.json",
    "region_South.json",
    "region_West.json",
    "region_East.json",
    "segment_commercial.json",
    "segment_public.json",
]


def parse_instant(text):
    text = text.strip()
    if text.endswith("Z"):
        text = text[:-1]
    if len(text) != 19 or text[4] != "-" or text[7] != "-" or text[10] != "T" \
            or text[13] != ":" or text[16] != ":":
        raise ValueError("bad instant %r" % text)
    return datetime(
        int(text[0:4]), int(text[5:7]), int(text[8:10]),
        int(text[11:13]), int(text[14:16]), int(text[17:19]),
    )


def fmt_instant(dt):
    return "%04d-%02d-%02dT%02d:%02d:%02dZ" % (
        dt.year, dt.month, dt.day, dt.hour, dt.minute, dt.second)


def fmt_minute(dt):
    return "%04d-%02d-%02dT%02d:%02dZ" % (
        dt.year, dt.month, dt.day, dt.hour, dt.minute)


def fmt_date(dt):
    return "%04d-%02d-%02d" % (dt.year, dt.month, dt.day)


def ka_to_a(text):
    return int(Decimal(text.strip()) * 1000)


def read_csv(path):
    with open(path, "r", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def read_json(path):
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def round_half_away(milliamperes):
    sign = -1 if milliamperes < 0 else 1
    return sign * ((abs(milliamperes) + 500) // 1000)


class Extract:
    def __init__(self, data_dir):
        self.data_dir = data_dir
        self.csv_names = sorted(
            n for n in os.listdir(data_dir) if n.endswith(".csv")
        )
        self.profile = read_json(os.path.join(data_dir, "network_profile.json"))
        self.period_start = parse_instant(self.profile["period_start_utc"])
        self.period_end = parse_instant(self.profile["period_end_utc"])
        self.sensors = {}
        self.sensor_order = []
        for row in read_csv(os.path.join(data_dir, "sensors.csv")):
            sid = row["sensor_id"]
            self.sensors[sid] = {
                "sensor_id": sid,
                "region": row["region"],
                "owner": row["owner"],
                "model": row["model"],
                "timing": row["timing"],
                "nominal_offset_s": int(row["nominal_offset_s"]),
            }
            self.sensor_order.append(sid)
        self.models = read_json(os.path.join(data_dir, "sensor_models.json"))["models"]
        self.owners = read_json(os.path.join(data_dir, "owners.json"))["owners"]
        self.zones = read_json(os.path.join(data_dir, "region_zones.json"))["zones"]
        self.bands = read_json(os.path.join(data_dir, "current_bands.json"))["bands"]
        self.thresholds = read_json(
            os.path.join(data_dir, "alert_policy.json")
        )["alert_strokes"]

        self.reports = []
        for row in read_csv(os.path.join(data_dir, "sensor_reports.csv")):
            self.reports.append(
                {
                    "report_id": int(row["report_id"]),
                    "sensor_id": row["sensor_id"],
                    "seq": row["seq"],
                    "stamp": parse_instant(row["sensor_stamp"]),
                    "amplitude": int(row["amplitude"]),
                }
            )

        self.epochs = []  # (sensor_id, effective_utc, gain) in file order
        for row in read_csv(os.path.join(data_dir, "calibration_epochs.csv")):
            self.epochs.append(
                (
                    row["sensor_id"],
                    parse_instant(row["effective_utc"]),
                    int(row["gain_ma_per_count"]),
                )
            )

        self.windows = collections.defaultdict(list)
        for row in read_csv(os.path.join(data_dir, "selftest_windows.csv")):
            self.windows[row["sensor_id"]].append(
                (
                    row["window_id"],
                    parse_instant(row["local_start"]),
                    parse_instant(row["local_end"]),
                )
            )

        self.checks = collections.defaultdict(collections.Counter)
        for row in read_csv(os.path.join(data_dir, "timing_checks.csv")):
            delta = parse_instant(row["gps_utc"]) - parse_instant(row["sensor_stamp"])
            self.checks[row["sensor_id"]][int(delta.total_seconds())] += 1

        self.tally = collections.defaultdict(collections.Counter)
        for row in read_csv(os.path.join(data_dir, "receive_tally.csv")):
            self.tally[row["region"]][parse_instant(row["utc_second"])] += int(
                row["first_transmissions"]
            )

    def row_counts(self):
        counts = {}
        for name in self.csv_names:
            with open(os.path.join(self.data_dir, name), "r", encoding="utf-8",
                      newline="") as fh:
                n = sum(1 for _ in csv.reader(fh))
            counts[name] = max(0, n - 1)
        return counts

    def local_time(self, instant, region):
        zone = self.zones[region]
        start = zone["daylight_from_utc"]
        if start is not None and instant >= parse_instant(start):
            minutes = zone["daylight_offset_min"]
        else:
            minutes = zone["standard_offset_min"]
        return instant + timedelta(minutes=minutes)


def split_transmissions(extract):
    """Classify rows into orphans, re-sends and first transmissions."""
    orphans = []
    first_of = {}
    for rep in extract.reports:
        if rep["sensor_id"] not in extract.sensors:
            orphans.append(rep)
            continue
        key = (rep["sensor_id"], rep["seq"])
        held = first_of.get(key)
        if held is None or rep["report_id"] < held["report_id"]:
            first_of[key] = rep
    firsts_ids = {id(r) for r in first_of.values()}
    resends = [
        rep
        for rep in extract.reports
        if rep["sensor_id"] in extract.sensors and id(rep) not in firsts_ids
    ]
    firsts = sorted(first_of.values(), key=lambda r: r["report_id"])
    return orphans, resends, firsts


def resolve_offsets(extract, firsts):
    """Clock offset of every registered sensor, in whole seconds.

    A gps sensor's offset is measured by its timing checks.  A sensor without
    timing checks is pinned against the central processor's receive tally: the
    offset whose instants leave the tally least unexplained, since the tally
    never counts a transmission that was not made.
    """
    offsets = {}
    undetermined = []
    for sid in extract.sensor_order:
        counter = extract.checks.get(sid)
        nominal = extract.sensors[sid]["nominal_offset_s"]
        if counter:
            best = max(
                counter.items(), key=lambda kv: (kv[1], -abs(kv[0] - nominal), -kv[0])
            )
            offsets[sid] = best[0]
        else:
            offsets[sid] = nominal
            undetermined.append(sid)

    stamps = collections.defaultdict(list)
    for rep in firsts:
        stamps[rep["sensor_id"]].append(rep["stamp"])

    by_region = collections.defaultdict(list)
    for sid in undetermined:
        by_region[extract.sensors[sid]["region"]].append(sid)

    for region, free_ids in by_region.items():
        tally = extract.tally.get(region, {})
        if not tally:
            continue

        def seconds_of(sid, off):
            counts = collections.Counter()
            for stamp in stamps.get(sid, ()):
                instant = stamp + timedelta(seconds=off)
                if extract.period_start <= instant < extract.period_end:
                    counts[instant] += 1
            return counts

        placed = {
            sid: {off: seconds_of(sid, off) for off in OFFSET_RANGE}
            for sid in free_ids
        }
        fixed = collections.Counter()
        for sid in extract.sensor_order:
            if extract.sensors[sid]["region"] == region and sid not in free_ids:
                fixed.update(seconds_of(sid, offsets[sid]))

        for _ in range(len(free_ids) + 1):
            changed = False
            for sid in sorted(free_ids):
                others = collections.Counter(fixed)
                for other in free_ids:
                    if other != sid:
                        others.update(placed[other][offsets[other]])
                nominal = extract.sensors[sid]["nominal_offset_s"]
                scored = []
                for off in OFFSET_RANGE:
                    mine = placed[sid][off]
                    unexplained = 0
                    for second, wanted in tally.items():
                        have = others[second] + mine[second]
                        if have < wanted:
                            unexplained += wanted - have
                    scored.append((unexplained, abs(off - nominal), off))
                scored.sort()
                chosen = scored[0][2]
                if chosen != offsets[sid]:
                    offsets[sid] = chosen
                    changed = True
            if not changed:
                break
    return offsets


def gain_table(extract):
    table = collections.defaultdict(list)
    for sid, effective, gain in extract.epochs:
        table[sid].append((effective, gain))
    for sid in table:
        table[sid].sort(key=lambda item: item[0])
    return table


def epoch_in_force(entries, instant):
    """Index of the latest epoch effective strictly before instant."""
    lo, hi = 0, len(entries)
    while lo < hi:
        mid = (lo + hi) // 2
        if entries[mid][0] < instant:
            lo = mid + 1
        else:
            hi = mid
    return lo - 1


def classify(extract, firsts, offsets):
    out_of_period = []
    vetoed = []
    counted = []
    for rep in firsts:
        sensor = extract.sensors[rep["sensor_id"]]
        instant = rep["stamp"] + timedelta(seconds=offsets[rep["sensor_id"]])
        rep["instant"] = instant
        if not (extract.period_start <= instant < extract.period_end):
            out_of_period.append(rep)
            continue
        local = extract.local_time(instant, sensor["region"])
        hits = [
            w
            for w in extract.windows.get(rep["sensor_id"], ())
            if w[1] <= local < w[2]
        ]
        if hits:
            rep["window_id"] = min(hits, key=lambda w: w[0])[0]
            vetoed.append(rep)
            continue
        counted.append(rep)
    return out_of_period, vetoed, counted


def peak_currents(extract, counted, gains):
    """Peak current in amperes of every counted report, with its epoch."""
    for rep in counted:
        sensor = extract.sensors[rep["sensor_id"]]
        sign = extract.models[sensor["model"]]["amplitude_sign"]
        amplitude = rep["amplitude"] if sign == "as_recorded" else -rep["amplitude"]
        entries = gains[rep["sensor_id"]]
        idx = epoch_in_force(entries, rep["instant"])
        if idx < 0:
            raise ValueError("no calibration epoch in force for report %d"
                             % rep["report_id"])
        rep["epoch"] = (rep["sensor_id"], entries[idx][0])
        rep["peak_a"] = round_half_away(amplitude * entries[idx][1])


def build_strokes(extract, counted):
    grouped = collections.defaultdict(list)
    for rep in counted:
        grouped[(extract.sensors[rep["sensor_id"]]["region"], rep["instant"])].append(rep)
    strokes = []
    for (region, instant), reps in grouped.items():
        currents = sorted(r["peak_a"] for r in reps)
        median = currents[(len(currents) - 1) // 2]
        strokes.append(
            {
                "region": region,
                "instant": instant,
                "peak_a": median,
                "reports": reps,
            }
        )
    strokes.sort(key=lambda s: (s["region"], s["instant"]))
    return strokes


def band_of(extract, region, peak_a):
    edges = extract.bands[region]
    magnitude = abs(peak_a)
    if magnitude >= ka_to_a(edges["severe_from_ka"]):
        return "severe"
    if magnitude >= ka_to_a(edges["moderate_from_ka"]):
        return "moderate"
    return "faint"


def region_report(extract, region, strokes, counted, on_alert):
    if not on_alert:
        return {"in_scope": False, "region": region}
    mine = [s for s in strokes if s["region"] == region]
    minutes = collections.Counter(s["instant"].replace(second=0) for s in mine)
    top = max(minutes.values())
    busiest = min(m for m, n in minutes.items() if n == top)
    days = collections.Counter(
        fmt_date(extract.local_time(s["instant"], region)) for s in mine
    )
    peak = min(mine, key=lambda s: (-abs(s["peak_a"]), s["instant"]))
    bands = collections.Counter(band_of(extract, region, s["peak_a"]) for s in mine)
    negative = sum(1 for s in mine if s["peak_a"] < 0)
    sensors = {
        r["sensor_id"]
        for r in counted
        if extract.sensors[r["sensor_id"]]["region"] == region
    }
    return {
        "busiest_minute": {"utc": fmt_minute(busiest), "strokes": top},
        "charge_index_a": sum(abs(s["peak_a"]) for s in mine),
        "in_scope": True,
        "local_days": [
            {"date": d, "strokes": days[d]} for d in sorted(days)
        ],
        "peak_stroke": {
            "utc": fmt_instant(peak["instant"]),
            "current_a": peak["peak_a"],
        },
        "region": region,
        "sensors_reporting": len(sensors),
        "strokes": len(mine),
        "strokes_by_band": {
            "faint": bands["faint"],
            "moderate": bands["moderate"],
            "severe": bands["severe"],
        },
        "strokes_by_polarity": {
            "negative": negative,
            "positive": len(mine) - negative,
        },
    }


def segment_of(extract, sensor_id):
    return extract.owners[extract.sensors[sensor_id]["owner"]]["segment"]


def segment_report(extract, segment, strokes, counted, vetoed):
    members = [
        sid for sid in sorted(extract.sensors) if segment_of(extract, sid) == segment
    ]
    member_set = set(members)
    per_sensor = collections.Counter()
    charge = 0
    for rep in counted:
        if rep["sensor_id"] in member_set:
            per_sensor[rep["sensor_id"]] += 1
            charge += abs(rep["peak_a"])
    joined = sum(
        1
        for s in strokes
        if any(r["sensor_id"] in member_set for r in s["reports"])
    )
    return {
        "charge_index_a": charge,
        "reports_counted": sum(per_sensor.values()),
        "reports_vetoed": sum(
            1 for rep in vetoed if rep["sensor_id"] in member_set
        ),
        "segment": segment,
        "sensors": [
            {"sensor_id": sid, "reports_counted": per_sensor[sid]} for sid in members
        ],
        "strokes_joined": joined,
    }


def build_reports(extract):
    orphans, resends, firsts = split_transmissions(extract)
    offsets = resolve_offsets(extract, firsts)
    out_of_period, vetoed, counted = classify(extract, firsts, offsets)
    gains = gain_table(extract)
    peak_currents(extract, counted, gains)
    strokes = build_strokes(extract, counted)

    stroke_counts = collections.Counter(s["region"] for s in strokes)
    on_alert = {
        region: stroke_counts[region] >= extract.thresholds[region]
        for region in REGION_ORDER
    }

    bands = collections.Counter(
        band_of(extract, s["region"], s["peak_a"]) for s in strokes
    )
    negative = sum(1 for s in strokes if s["peak_a"] < 0)
    excluded = len(orphans) + len(resends) + len(out_of_period)
    reports_in = len(extract.reports)

    summary = {
        "charge_index_a": sum(abs(s["peak_a"]) for s in strokes),
        "period_end_utc": fmt_instant(extract.period_end),
        "period_start_utc": fmt_instant(extract.period_start),
        "reconciliation": {
            "reports_in": reports_in,
            "reports_counted": len(counted),
            "reports_vetoed": len(vetoed),
            "reports_excluded": excluded,
            "residual": reports_in - len(counted) - len(vetoed) - excluded,
        },
        "regions_on_alert": [r for r in REGION_ORDER if on_alert[r]],
        "reports_counted": len(counted),
        "reports_in": reports_in,
        "reports_orphaned": len(orphans),
        "reports_out_of_period": len(out_of_period),
        "reports_resent": len(resends),
        "reports_vetoed": len(vetoed),
        "strokes": len(strokes),
        "strokes_by_band": {
            "faint": bands["faint"],
            "moderate": bands["moderate"],
            "severe": bands["severe"],
        },
        "strokes_by_polarity": {
            "negative": negative,
            "positive": len(strokes) - negative,
        },
    }

    epoch_use = collections.Counter(
        rep["epoch"] for rep in counted if rep["epoch"] is not None
    )
    policy_audit = {
        "alert_decisions": [
            {
                "region": region,
                "strokes": stroke_counts[region],
                "threshold": extract.thresholds[region],
                "on_alert": on_alert[region],
            }
            for region in REGION_ORDER
        ],
        "calibration_use": [
            {
                "sensor_id": sid,
                "effective_utc": fmt_instant(effective),
                "reports": epoch_use[(sid, effective)],
            }
            for sid, effective, _gain in sorted(
                extract.epochs, key=lambda e: (e[0], e[1])
            )
        ],
        "vetoed_reports": [
            {
                "report_id": rep["report_id"],
                "sensor_id": rep["sensor_id"],
                "window_id": rep["window_id"],
            }
            for rep in sorted(vetoed, key=lambda r: r["report_id"])
        ],
    }

    data_quality = {
        "input_rows": extract.row_counts(),
        "orphan_report_ids": sorted(r["report_id"] for r in orphans),
        "out_of_period_report_ids": sorted(r["report_id"] for r in out_of_period),
        "resent_report_ids": sorted(r["report_id"] for r in resends),
    }

    reports = {
        "summary.json": summary,
        "policy_audit.json": policy_audit,
        "data_quality.json": data_quality,
    }
    for region in REGION_ORDER:
        reports["region_%s.json" % region] = region_report(
            extract, region, strokes, counted, on_alert[region]
        )
    for segment in SEGMENT_ORDER:
        reports["segment_%s.json" % segment] = segment_report(
            extract, segment, strokes, counted, vetoed
        )
    return reports


def main(argv):
    if len(argv) != 3:
        sys.stderr.write("usage: derive_report.py DATA_DIR OUT_DIR\n")
        return 2
    data_dir, out_dir = argv[1], argv[2]
    extract = Extract(data_dir)
    reports = build_reports(extract)
    if not os.path.isdir(out_dir):
        os.makedirs(out_dir)
    lines = []
    for name in REPORT_NAMES:
        body = json.dumps(reports[name], indent=2, sort_keys=True) + "\n"
        blob = body.encode("utf-8")
        with open(os.path.join(out_dir, name), "wb") as fh:
            fh.write(blob)
        lines.append("%s %d" % (name, len(blob)))
    sys.stdout.write("".join(line + "\n" for line in lines))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
