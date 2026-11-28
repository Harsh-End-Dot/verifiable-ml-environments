#!/usr/bin/env python3
"""Reference derivation for the lightning stroke current roll-up.

Usage: python3 derive_report.py DATA_DIR OUT_DIR
"""
import bisect
import calendar
import csv
import json
import os
import sys

REGION_ORDER = ["North", "South", "West", "East"]
OUTPUTS = ["summary.json", "policy_audit.json", "data_quality.json", "region_North.json",
           "region_South.json", "region_West.json", "region_East.json",
           "segment_commercial.json", "segment_public.json"]
OFFSET_RANGE = list(range(-19, 20))


class Unresolved(RuntimeError):
    """Raised when the evidence of an extract does not settle the clock offsets."""


def epoch_seconds(text):
    t = text.strip()
    if t.endswith("Z"):
        t = t[:-1]
    date_part, clock_part = t.split("T")
    y, m, d = (int(x) for x in date_part.split("-"))
    hh, mm, ss = (int(x) for x in clock_part.split(":"))
    return calendar.timegm((y, m, d, hh, mm, ss, 0, 0, 0))


def utc_text(sec):
    y, m, d, hh, mm, ss = __import__("time").gmtime(sec)[:6]
    return "%04d-%02d-%02dT%02d:%02d:%02dZ" % (y, m, d, hh, mm, ss)


def read_table(folder, name):
    with open(os.path.join(folder, name), encoding="utf-8", newline="") as handle:
        return [dict(row) for row in csv.DictReader(handle)]


def read_json(folder, name):
    with open(os.path.join(folder, name), encoding="utf-8") as handle:
        return json.load(handle)


def kilo_to_amps(text):
    head, _, tail = text.partition(".")
    return int(head) * 1000 + int((tail + "000")[:3])


def nearest_ampere(numerator):
    """numerator / 1000 to the nearest integer, exact halves away from zero."""
    magnitude = abs(numerator)
    whole, rest = divmod(magnitude, 1000)
    if rest * 2 >= 1000:
        whole += 1
    return -whole if numerator < 0 else whole


class Extract:
    def __init__(self, folder):
        self.folder = folder
        self.sensor = {row["sensor_id"]: row for row in read_table(folder, "sensors.csv")}
        self.owner_segment = {code: info["segment"] for code, info in read_json(folder, "owners.json")["owners"].items()}
        self.flip = {name: info["amplitude_sign"] == "inverted" for name, info in read_json(folder, "sensor_models.json")["models"].items()}
        self.rows = read_table(folder, "sensor_reports.csv")
        self.checks = read_table(folder, "timing_checks.csv")
        self.tally_rows = read_table(folder, "receive_tally.csv")
        self.epoch_rows = read_table(folder, "calibration_epochs.csv")
        self.window_rows = read_table(folder, "selftest_windows.csv")
        self.zones = read_json(folder, "region_zones.json")["zones"]
        self.bands = read_json(folder, "current_bands.json")["bands"]
        profile = read_json(folder, "network_profile.json")
        self.lo = epoch_seconds(profile["period_start_utc"])
        self.hi = epoch_seconds(profile["period_end_utc"])
        self.threshold = read_json(folder, "alert_policy.json")["alert_strokes"]
        self.csv_names = sorted(n for n in os.listdir(folder) if n.endswith(".csv"))

    def utc_offset(self, region, sec):
        zone = self.zones[region]
        switch = zone.get("daylight_from_utc")
        if switch is not None and sec >= epoch_seconds(switch):
            return 60 * int(zone["daylight_offset_min"])
        return 60 * int(zone["standard_offset_min"])


def split_reports(ex):
    """Return (first transmissions in report_id order, status by report_id)."""
    status = {}
    seen = set()
    firsts = []
    for row in sorted(ex.rows, key=lambda r: int(r["report_id"])):
        rid = int(row["report_id"])
        if row["sensor_id"] not in ex.sensor:
            status[rid] = "orphan"
        elif (row["sensor_id"], int(row["seq"])) in seen:
            status[rid] = "resent"
        else:
            seen.add((row["sensor_id"], int(row["seq"])))
            firsts.append(row)
    return firsts, status


def checked_offsets(ex):
    marks = {}
    for row in ex.checks:
        local = epoch_seconds(row["sensor_stamp"])
        marks.setdefault(row["sensor_id"], []).append((local, epoch_seconds(row["gps_utc"]) - local))
    return {sid: sorted(v) for sid, v in marks.items()}


def offset_from_marks(marks, stamp):
    stamps = [m[0] for m in marks]
    pos = bisect.bisect_right(stamps, stamp)
    candidates = set()
    if pos > 0:
        candidates.add(marks[pos - 1][1])
    if pos < len(marks):
        candidates.add(marks[pos][1])
    if len(candidates) != 1:
        raise Unresolved("timing checks around a report disagree")
    return candidates.pop()


class Cover:
    """Joint search of free-sensor offsets against the per-second shortfall."""

    def __init__(self, units, shortfall, lo, hi):
        self.units = units
        self.shortfall = shortfall
        self.lo, self.hi = lo, hi
        live = {sec for sec, need in shortfall.items() if need > 0}
        self.order = sorted(units, key=lambda u: (-len(units[u]), u))
        self.choices = {}
        self.best = {}
        for unit in self.order:
            ranked = sorted(OFFSET_RANGE, key=lambda o: (-sum(1 for s in units[unit] if s + o in live), abs(o), o))
            self.choices[unit] = ranked
            self.best[unit] = sum(1 for s in units[unit] if s + ranked[0] in live)

    def solve(self, cap=1):
        found = []
        got = {}
        missing = [sum(v for v in self.shortfall.values() if v > 0)]
        spare = [0] * (len(self.order) + 1)
        for i in range(len(self.order) - 1, -1, -1):
            spare[i] = spare[i + 1] + self.best[self.order[i]]
        pick = {}

        def apply(unit, off, step):
            for s in self.units[unit]:
                sec = s + off
                if sec < self.lo or sec >= self.hi:
                    continue
                need = self.shortfall.get(sec, 0)
                have = got.get(sec, 0)
                if step == 1:
                    if have < need:
                        missing[0] -= 1
                    got[sec] = have + 1
                else:
                    got[sec] = have - 1
                    if have - 1 < need:
                        missing[0] += 1

        def walk(depth):
            if len(found) >= cap or missing[0] > spare[depth]:
                return
            if depth == len(self.order):
                if missing[0] == 0:
                    found.append(dict(pick))
                return
            unit = self.order[depth]
            for off in self.choices[unit]:
                pick[unit] = off
                apply(unit, off, 1)
                walk(depth + 1)
                apply(unit, off, -1)
                if len(found) >= cap:
                    return
            del pick[unit]

        walk(0)
        return found


def two_run_fit(free, shortfall, lo, hi):
    """One free sensor carries a second offset from some sequence number on."""
    live = {sec for sec, need in shortfall.items() if need > 0}
    answers = []
    for sid in sorted(free):
        seq_stamps = sorted(free[sid])
        n = len(seq_stamps)
        if n < 6:
            continue
        hits = {off: [1 if stamp + off in live else 0 for _, stamp in seq_stamps] for off in OFFSET_RANGE}
        leaders = sorted(OFFSET_RANGE, key=lambda off: (-sum(hits[off]), off))[:3]
        for early in leaders:
            for late in leaders:
                if early == late:
                    continue
                agree = []
                head = 0
                tail = sum(hits[late])
                for cut in range(n + 1):
                    agree.append(head + tail)
                    if cut < n:
                        head += hits[early][cut]
                        tail -= hits[late][cut]
                top = max(agree[3:n - 2])
                for cut in range(3, n - 2):
                    if agree[cut] + 2 < top:
                        continue
                    rest = dict(shortfall)
                    for idx, (_, stamp) in enumerate(seq_stamps):
                        sec = stamp + (early if idx < cut else late)
                        if lo <= sec < hi and rest.get(sec, 0) > 0:
                            rest[sec] -= 1
                    others = {u: [st for _, st in v] for u, v in free.items() if u != sid}
                    if others:
                        sol = Cover(others, rest, lo, hi).solve(1)
                        if not sol:
                            continue
                        plan = {u: {"base": o, "cut": None, "late": None} for u, o in sol[0].items()}
                    elif any(v > 0 for v in rest.values()):
                        continue
                    else:
                        plan = {}
                    plan[sid] = {"base": early, "cut": seq_stamps[cut][0], "late": late}
                    answers.append(plan)
    if not answers:
        raise Unresolved("no offset plan fits the receive tally")
    shapes = set()
    for plan in answers:
        shape = []
        for u in sorted(plan):
            for seq, stamp in sorted(free[u]):
                p = plan[u]
                shape.append(stamp + (p["late"] if p["cut"] is not None and seq >= p["cut"] else p["base"]))
        shapes.add(tuple(shape))
    if len(shapes) != 1:
        raise Unresolved("more than one offset plan fits the receive tally")
    return answers[0]


def report_instants(ex, firsts):
    marks = checked_offsets(ex)
    instant = {}
    free_by_region = {}
    for row in firsts:
        sid = row["sensor_id"]
        stamp = epoch_seconds(row["sensor_stamp"])
        if ex.sensor[sid]["timing"] == "gps":
            instant[int(row["report_id"])] = stamp + offset_from_marks(marks[sid], stamp)
        else:
            free_by_region.setdefault(ex.sensor[sid]["region"], {}).setdefault(sid, []).append((int(row["seq"]), stamp, int(row["report_id"])))
    received = {}
    for row in ex.tally_rows:
        received[(row["region"], epoch_seconds(row["utc_second"]))] = int(row["first_transmissions"])
    for region in REGION_ORDER:
        placed = {}
        for row in firsts:
            sid = row["sensor_id"]
            if ex.sensor[sid]["region"] == region and ex.sensor[sid]["timing"] == "gps":
                sec = instant[int(row["report_id"])]
                if ex.lo <= sec < ex.hi:
                    placed[sec] = placed.get(sec, 0) + 1
        shortfall = {}
        for (reg, sec), count in received.items():
            if reg == region and count > placed.get(sec, 0):
                shortfall[sec] = count - placed.get(sec, 0)
        free = free_by_region.get(region, {})
        if not free:
            if shortfall:
                raise Unresolved("receive tally exceeds the timing-checked reports")
            continue
        plain = Cover({u: [st for _, st, _ in v] for u, v in free.items()}, shortfall, ex.lo, ex.hi).solve(1)
        if plain:
            plan = {u: {"base": o, "cut": None, "late": None} for u, o in plain[0].items()}
        else:
            plan = two_run_fit({u: [(q, st) for q, st, _ in v] for u, v in free.items()}, shortfall, ex.lo, ex.hi)
        for u, items in free.items():
            p = plan[u]
            for seq, stamp, rid in items:
                late = p["cut"] is not None and seq >= p["cut"]
                instant[rid] = stamp + (p["late"] if late else p["base"])
    return instant


def lower_median(values):
    ordered = sorted(values)
    return ordered[(len(ordered) - 1) // 2]


def band_of(ex, region, current):
    size = abs(current)
    if size >= kilo_to_amps(ex.bands[region]["severe_from_ka"]):
        return "severe"
    if size >= kilo_to_amps(ex.bands[region]["moderate_from_ka"]):
        return "moderate"
    return "faint"


def build(folder):
    ex = Extract(folder)
    firsts, status = split_reports(ex)
    instant = report_instants(ex, firsts)
    windows = {}
    for row in ex.window_rows:
        windows.setdefault(row["sensor_id"], []).append((row["window_id"], epoch_seconds(row["local_start"]), epoch_seconds(row["local_end"])))
    epochs = {}
    for row in ex.epoch_rows:
        epochs.setdefault(row["sensor_id"], []).append((epoch_seconds(row["effective_utc"]), int(row["gain_ma_per_count"])))
    use = {}
    for sid in epochs:
        epochs[sid].sort()
        for eff, _ in epochs[sid]:
            use[(sid, eff)] = 0
    counted = []
    vetoes = []
    for row in firsts:
        rid = int(row["report_id"])
        sid = row["sensor_id"]
        sec = instant[rid]
        if not ex.lo <= sec < ex.hi:
            status[rid] = "out_of_period"
            continue
        region = ex.sensor[sid]["region"]
        wall = sec + ex.utc_offset(region, sec)
        inside = sorted(w for w in windows.get(sid, []) if w[1] <= wall < w[2])
        if inside:
            status[rid] = "vetoed"
            vetoes.append({"report_id": rid, "sensor_id": sid, "window_id": inside[0][0]})
            continue
        status[rid] = "counted"
        governing = [e for e in epochs[sid] if e[0] < sec]
        if not governing:
            raise Unresolved("report %d precedes every calibration epoch" % rid)
        eff, gain = governing[-1]
        use[(sid, eff)] += 1
        amplitude = int(row["amplitude"])
        if ex.flip[ex.sensor[sid]["model"]]:
            amplitude = -amplitude
        counted.append({"id": rid, "sensor": sid, "sec": sec, "region": region,
                        "segment": ex.owner_segment[ex.sensor[sid]["owner"]],
                        "amps": nearest_ampere(amplitude * gain)})

    strokes = {}
    for rep in counted:
        strokes.setdefault((rep["region"], rep["sec"]), []).append(rep)
    stroke_list = []
    for (region, sec), members in strokes.items():
        stroke_list.append({"region": region, "sec": sec, "amps": lower_median(m["amps"] for m in members),
                            "segments": sorted({m["segment"] for m in members})})

    def tallies(items):
        bands = dict.fromkeys(["faint", "moderate", "severe"], 0)
        signs = dict.fromkeys(["negative", "positive"], 0)
        for st in items:
            bands[band_of(ex, st["region"], st["amps"])] += 1
            signs["negative" if st["amps"] < 0 else "positive"] += 1
        return bands, signs

    reports = {}
    per_region = {r: [s for s in stroke_list if s["region"] == r] for r in REGION_ORDER}
    alerting = [r for r in REGION_ORDER if len(per_region[r]) >= int(ex.threshold[r])]
    for region in REGION_ORDER:
        mine = per_region[region]
        if region not in alerting:
            reports["region_%s.json" % region] = {"region": region, "in_scope": False}
            continue
        bands, signs = tallies(mine)
        top = min(mine, key=lambda s: (-abs(s["amps"]), s["sec"]))
        minute_counts = {}
        day_counts = {}
        for st in mine:
            minute_counts[st["sec"] // 60 * 60] = minute_counts.get(st["sec"] // 60 * 60, 0) + 1
            local_day = utc_text(st["sec"] + ex.utc_offset(region, st["sec"]))[:10]
            day_counts[local_day] = day_counts.get(local_day, 0) + 1
        busiest = min(minute_counts, key=lambda m: (-minute_counts[m], m))
        reports["region_%s.json" % region] = {
            "region": region, "in_scope": True, "strokes": len(mine),
            "strokes_by_band": bands, "strokes_by_polarity": signs,
            "charge_index_a": sum(abs(s["amps"]) for s in mine),
            "peak_stroke": {"utc": utc_text(top["sec"]), "current_a": top["amps"]},
            "busiest_minute": {"utc": utc_text(busiest)[:16] + "Z", "strokes": minute_counts[busiest]},
            "local_days": [{"date": d, "strokes": day_counts[d]} for d in sorted(day_counts)],
            "sensors_reporting": len({c["sensor"] for c in counted if c["region"] == region}),
        }
    for segment in ("commercial", "public"):
        members = sorted(sid for sid, row in ex.sensor.items() if ex.owner_segment[row["owner"]] == segment)
        mine = [c for c in counted if c["segment"] == segment]
        per_sensor = {sid: 0 for sid in members}
        for c in mine:
            per_sensor[c["sensor"]] += 1
        reports["segment_%s.json" % segment] = {
            "segment": segment,
            "reports_counted": len(mine),
            "reports_vetoed": sum(1 for v in vetoes if ex.owner_segment[ex.sensor[v["sensor_id"]]["owner"]] == segment),
            "strokes_joined": sum(1 for s in stroke_list if segment in s["segments"]),
            "charge_index_a": sum(abs(c["amps"]) for c in mine),
            "sensors": [{"sensor_id": sid, "reports_counted": per_sensor[sid]} for sid in members],
        }

    def ids_with(kind):
        return sorted(rid for rid, k in status.items() if k == kind)

    reports["policy_audit.json"] = {
        "alert_decisions": [{"region": r, "strokes": len(per_region[r]), "threshold": int(ex.threshold[r]),
                             "on_alert": r in alerting} for r in REGION_ORDER],
        "calibration_use": [{"sensor_id": sid, "effective_utc": utc_text(eff), "reports": use[(sid, eff)]}
                            for sid, eff in sorted(use)],
        "vetoed_reports": sorted(vetoes, key=lambda v: v["report_id"]),
    }
    reports["data_quality.json"] = {
        "input_rows": {name: len(read_table(folder, name)) for name in ex.csv_names},
        "orphan_report_ids": ids_with("orphan"),
        "out_of_period_report_ids": ids_with("out_of_period"),
        "resent_report_ids": ids_with("resent"),
    }
    bands, signs = tallies(stroke_list)
    excluded = len(ids_with("orphan")) + len(ids_with("resent")) + len(ids_with("out_of_period"))
    total = len(ex.rows)
    reports["summary.json"] = {
        "period_start_utc": utc_text(ex.lo), "period_end_utc": utc_text(ex.hi),
        "reports_in": total, "reports_counted": len(counted), "reports_vetoed": len(vetoes),
        "reports_resent": len(ids_with("resent")), "reports_orphaned": len(ids_with("orphan")),
        "reports_out_of_period": len(ids_with("out_of_period")),
        "strokes": len(stroke_list), "strokes_by_band": bands, "strokes_by_polarity": signs,
        "charge_index_a": sum(abs(s["amps"]) for s in stroke_list),
        "regions_on_alert": alerting,
        "reconciliation": {"reports_in": total, "reports_counted": len(counted), "reports_vetoed": len(vetoes),
                           "reports_excluded": excluded,
                           "residual": total - len(counted) - len(vetoes) - excluded},
    }
    return reports


def main(argv):
    if len(argv) != 3:
        sys.stderr.write("usage: derive_report.py DATA_DIR OUT_DIR\n")
        return 2
    data_dir, out_dir = argv[1], argv[2]
    reports = build(data_dir)
    os.makedirs(out_dir, exist_ok=True)
    lines = []
    for name in OUTPUTS:
        text = json.dumps(reports[name], indent=2, sort_keys=True) + "\n"
        with open(os.path.join(out_dir, name), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        lines.append("%s %d" % (name, len(text.encode("utf-8"))))
    sys.stdout.write("".join(line + "\n" for line in lines))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
