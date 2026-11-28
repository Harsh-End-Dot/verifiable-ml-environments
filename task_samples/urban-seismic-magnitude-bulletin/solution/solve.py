#!/usr/bin/env python3
"""Monthly local-magnitude bulletin for the urban network.

Usage: python3 derive_report.py DATA_DIR OUT_DIR
"""
import csv
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

CORR_LO, CORR_HI = -19, 19
AREAS = ("North", "South", "West", "East")
HOSTS = ("commercial", "public")


class EvidenceError(Exception):
    pass


def table(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return [dict(r) for r in csv.DictReader(fh)]


def instant(text):
    stamp = datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ")
    return int(stamp.replace(tzinfo=timezone.utc).timestamp())


def log_term(peak_to_peak):
    """Whole hundredths of log10 of the zero-to-peak amplitude, rounded down."""
    lhs = peak_to_peak ** 100
    guess = int(math.floor(100 * math.log10(peak_to_peak / 2.0)))
    scale = 1 << 100
    while pow(10, guess + 1) * scale <= lhs:
        guess += 1
    while guess > 0 and pow(10, guess) * scale > lhs:
        guess -= 1
    return guess


def km_between(dx, dy, dz):
    metres = math.isqrt(dx * dx + dy * dy + dz * dz)
    return (metres + 500) // 1000


def tenths_of(total_centi, count):
    return (2 * total_centi + 10 * count) // (20 * count)


def mag_string(tenths):
    neg = tenths < 0
    q, r = divmod(abs(tenths), 10)
    return ("-" if neg else "") + "%d.%d" % (q, r)


def parse_mag(text):
    text = text.strip()
    neg = text.startswith("-")
    whole, frac = text.lstrip("-+").split(".")
    v = int(whole) * 10 + int(frac[:1] or "0")
    return -v if neg else v


class Network:
    def __init__(self, root):
        root = Path(root)
        self.limits = json.loads((root / "thresholds.json").read_text(encoding="utf-8"))
        self.civil = json.loads((root / "civil_time.json").read_text(encoding="utf-8"))
        self.bands = sorted(
            (int(b["from_tenths"]), int(b["before_s"]), int(b["after_s"]), int(b["radius_m"]))
            for b in json.loads((root / "declustering.json").read_text(encoding="utf-8"))["bands"]
        )
        self.sites = {}
        for r in table(root / "stations.csv"):
            self.sites[r["station"]] = {
                "host": r["host"],
                "xyz": (int(r["east_m"]), int(r["north_m"]), int(r["elev_m"])),
                "open": instant(r["opened_utc"]),
                "close": instant(r["closed_utc"]) if r["closed_utc"].strip() else None,
            }
        self.aliases = []
        for r in table(root / "station_codes.csv"):
            end = r["valid_to_utc"].strip()
            self.aliases.append((r["code"], r["station"], instant(r["valid_from_utc"]), instant(end) if end else None))
        self.quakes = {}
        for r in table(root / "origins.csv"):
            self.quakes[int(r["event"])] = {
                "t": instant(r["origin_utc"]),
                "xyz": (int(r["east_m"]), int(r["north_m"]), int(r["depth_m"])),
            }
        self.rows = table(root / "amplitudes.csv")
        self.terms = {int(r["distance_km"]): int(r["term_centi"]) for r in table(root / "attenuation.csv")}
        self.joules = {int(r["tenths"]): int(r["energy_j"]) for r in table(root / "energy_classes.csv")}
        self.areas = [
            (r["region"], int(r["east_from_m"]), int(r["east_to_m"]), int(r["north_from_m"]), int(r["north_to_m"]))
            for r in table(root / "region_bounds.csv")
        ]
        self.agency = {}
        for r in table(root / "agency_bulletin.csv"):
            self.agency[int(r["event"])] = parse_mag(r["ml"])

    # ---------------------------------------------------------------- readings
    def station_for(self, code, when):
        for c, st, start, stop in self.aliases:
            if c == code and start <= when and (stop is None or when < stop):
                return st
        return None

    def net_readings(self):
        known = {int(r["reading"]) for r in self.rows}
        replaced, voided = set(), set()
        for r in self.rows:
            target = r["replaces"].strip()
            if target and int(target) in known:
                replaced.add(int(target))
            if not r["amp_pp_nm"].strip():
                voided.add(int(r["reading"]))
        tally = dict(superseded=0, withdrawn=0, in_force=0, unknown_event=0, unknown_code=0, duplicate=0)
        chosen = {}
        for r in self.rows:
            num = int(r["reading"])
            if num in replaced:
                tally["superseded"] += 1
                continue
            if num in voided:
                tally["withdrawn"] += 1
                continue
            if not r["amp_pp_nm"].strip():
                continue
            tally["in_force"] += 1
            ev = int(r["event"])
            if ev not in self.quakes:
                tally["unknown_event"] += 1
                continue
            st = self.station_for(r["code"], self.quakes[ev]["t"])
            if st is None or st not in self.sites:
                tally["unknown_code"] += 1
                continue
            slot = (ev, st, r["component"])
            if slot in chosen:
                tally["duplicate"] += 1
                if num < chosen[slot][2]:
                    continue
            chosen[slot] = (int(r["amp_pp_nm"]), r["clipped"].strip() == "Y", num)
        grouped = {}
        for (ev, st, comp), val in chosen.items():
            grouped.setdefault((ev, st), {})[comp] = val
        return grouped, tally

    def station_terms(self):
        """Per event: {station: amplitude term + attenuation term} for qualifying stations."""
        grouped, tally = self.net_readings()
        reach = int(self.limits["max_distance_km"])
        aside = dict(clipped_component=0, beyond_distance=0, not_operating=0, duplicate=tally["duplicate"])
        partial = {}
        for (ev, st), comps in grouped.items():
            horiz = [comps[c] for c in ("E", "N") if c in comps]
            if not horiz:
                continue
            q = self.quakes[ev]
            site = self.sites[st]
            when = q["t"]
            running = site["open"] <= when and (site["close"] is None or when < site["close"])
            sx, sy, se = site["xyz"]
            qx, qy, qz = q["xyz"]
            dist = km_between(qx - sx, qy - sy, qz + se)
            aside["clipped_component"] += sum(1 for h in horiz if h[1])
            if not running:
                aside["not_operating"] += 1
            if dist > reach:
                aside["beyond_distance"] += 1
            if not running or dist > reach:
                continue
            good = [h[0] for h in horiz if not h[1]]
            if not good or dist not in self.terms:
                continue
            partial.setdefault(ev, {})[st] = log_term(max(good)) + self.terms[dist]
        return partial, aside, tally


# -------------------------------------------------------------------- recovery
class System:
    """Linear rules sum(c_i * x_i) in [low, high] with c_i in {+1, -1} over bounded integers."""

    def __init__(self, nvar, rules, guess=None):
        self.nvar = nvar
        self.rules = rules
        self.guess = guess or [0] * nvar
        self.touch = [[] for _ in range(nvar)]
        for k, (terms, _low, _high) in enumerate(rules):
            for i, _c in terms:
                self.touch[i].append(k)

    def tighten(self, lo, hi, pending):
        rules = self.rules
        queued = set(pending)
        work = list(pending)
        while work:
            k = work.pop()
            queued.discard(k)
            terms, low, high = rules[k]
            smin = smax = 0
            for i, c in terms:
                if c > 0:
                    smin += lo[i]
                    smax += hi[i]
                else:
                    smin -= hi[i]
                    smax -= lo[i]
            if smin > high or smax < low:
                return False
            for i, c in terms:
                if c > 0:
                    nl = low - (smax - hi[i])
                    nh = high - (smin - lo[i])
                else:
                    nl = -(high - (smin + hi[i]))
                    nh = -(low - (smax + lo[i]))
                moved = False
                if nl > lo[i]:
                    if c > 0:
                        smin += nl - lo[i]
                    else:
                        smax -= nl - lo[i]
                    lo[i] = nl
                    moved = True
                if nh < hi[i]:
                    if c > 0:
                        smax -= hi[i] - nh
                    else:
                        smin += hi[i] - nh
                    hi[i] = nh
                    moved = True
                if lo[i] > hi[i]:
                    return False
                if moved:
                    for k2 in self.touch[i]:
                        if k2 != k and k2 not in queued:
                            queued.add(k2)
                            work.append(k2)
        return True

    def solve(self, cap):
        found = []
        lo = [CORR_LO] * self.nvar
        hi = [CORR_HI] * self.nvar
        if getattr(self, "bounds", None):
            i, low, high = self.bounds
            lo[i], hi[i] = low, high
        if not self.tighten(lo, hi, range(len(self.rules))):
            return found

        def walk(lo, hi):
            open_vars = [i for i in range(self.nvar) if lo[i] < hi[i]]
            if not open_vars:
                found.append(list(lo))
                return
            pick = min(open_vars, key=lambda i: (hi[i] - lo[i], -len(self.touch[i])))
            aim = self.guess[pick]
            for v in sorted(range(lo[pick], hi[pick] + 1), key=lambda v: (abs(v - aim), v)):
                l2, h2 = list(lo), list(hi)
                l2[pick] = h2[pick] = v
                if self.tighten(l2, h2, self.touch[pick]):
                    walk(l2, h2)
                if len(found) >= cap:
                    return

        walk(lo, hi)
        return found


def build_system(items):
    names = sorted({s for it in items for s in it["terms"]})
    pos = {s: i for i, s in enumerate(names)}
    base = []
    for it in items:
        n = len(it["terms"])
        total = sum(it["terms"].values())
        low = 10 * n * it["ml"] - 5 * n - total
        high = 10 * n * it["ml"] + 5 * n - total - 1
        base.append((frozenset(pos[s] for s in it["terms"]), low, high))
    rules = [([(i, 1) for i in sorted(a)], low, high) for a, low, high in base]
    seen = {}
    for x in range(len(base)):
        a, la, ha = base[x]
        for y in range(len(base)):
            if x == y:
                continue
            b, lb, hb = base[y]
            plus, minus = a - b, b - a
            if not plus or len(plus) + len(minus) > 2:
                continue
            key = (tuple(sorted(plus)), tuple(sorted(minus)))
            low, high = la - hb, ha - lb
            if key in seen:
                old = seen[key]
                seen[key] = (max(old[0], low), min(old[1], high))
            else:
                seen[key] = (low, high)
    for (plus, minus), (low, high) in sorted(seen.items()):
        rules.append(([(i, 1) for i in plus] + [(i, -1) for i in minus], low, high))
    return names, System(len(names), rules, least_squares(len(names), base))


def least_squares(nvar, base):
    """Coordinate-descent fit of the window centres; used only to order the search."""
    est = [0.0] * nvar
    rows = [(sorted(a), (low + high) / 2.0) for a, low, high in base]
    member = [[] for _ in range(nvar)]
    for r, (idx, _c) in enumerate(rows):
        for i in idx:
            member[i].append(r)
    for _sweep in range(60):
        for i in range(nvar):
            if not member[i]:
                continue
            acc = 0.0
            for r in member[i]:
                idx, centre = rows[r]
                acc += centre - sum(est[j] for j in idx if j != i)
            est[i] = min(CORR_HI, max(CORR_LO, acc / len(member[i])))
    return [int(round(v)) for v in est]


def recover(net, partial):
    """Piecewise-constant station corrections from the dated agency bulletin."""
    minimum = int(net.limits["min_stations"])
    items = []
    for ev, ml in net.agency.items():
        if ev not in net.quakes:
            continue
        terms = partial.get(ev, {})
        if len(terms) < minimum:
            raise EvidenceError("bulletin event %d has too few qualifying stations" % ev)
        items.append({"ev": ev, "t": net.quakes[ev]["t"], "ml": ml, "terms": terms})
    items.sort(key=lambda it: (it["t"], it["ev"]))
    if not items:
        raise EvidenceError("the agency bulletin holds no usable event")

    def feasible(a, b):
        _names, system = build_system(items[a:b])
        return bool(system.solve(1))

    cuts = [0]
    start = 0
    while start < len(items):
        if not feasible(start, start + 1):
            raise EvidenceError("no correction fits bulletin event %d" % items[start]["ev"])
        good, bad = start + 1, len(items)
        if feasible(start, bad):
            good = bad
        while bad - good > 1:
            mid = (good + bad) // 2
            if feasible(start, mid):
                good = mid
            else:
                bad = mid
        cuts.append(good)
        start = good
    runs = []
    for i in range(1, len(cuts)):
        stop = cuts[i]
        floor = cuts[i - 2] if i >= 2 else 0
        lo, hi = floor, cuts[i - 1]
        while lo < hi:
            mid = (lo + hi) // 2
            if feasible(mid, stop):
                hi = mid
            else:
                lo = mid + 1
        names, system = build_system(items[lo:stop])
        runs.append({"first": items[lo]["t"], "last": items[stop - 1]["t"],
                     "values": pinned_values(names, system)})
    return runs


def pinned_values(names, system):
    """Corrections that every assignment of this window agrees on."""
    sols = system.solve(1)
    if not sols:
        raise EvidenceError("a feasible window lost its solution")
    sol = sols[0]
    fixed = {}
    for i, name in enumerate(names):
        alone = True
        for low, high in ((CORR_LO, sol[i] - 1), (sol[i] + 1, CORR_HI)):
            if low > high:
                continue
            probe = System(system.nvar, system.rules, system.guess)
            probe.bounds = (i, low, high)
            if probe.solve(1):
                alone = False
                break
        if alone:
            fixed[name] = sol[i]
    return fixed


class Corrections:
    def __init__(self, runs):
        self.per_station = {}
        for run in runs:
            for st, v in run["values"].items():
                self.per_station.setdefault(st, []).append((run["first"], run["last"], v))

    def value(self, station, when):
        spans = self.per_station.get(station)
        if not spans:
            raise EvidenceError("station %s has no bulletin evidence" % station)
        inside = {v for first, last, v in spans if first <= when <= last}
        if len(inside) > 1:
            raise EvidenceError("station %s has two corrections at %d" % (station, when))
        if inside:
            return inside.pop()
        earlier = [s for s in spans if s[1] < when]
        later = [s for s in spans if s[0] > when]
        near = {earlier[-1][2]} if earlier else set()
        if later:
            near.add(later[0][2])
        if len(near) > 1:
            raise EvidenceError("station %s changes between bulletin windows around %d" % (station, when))
        return near.pop()


# ------------------------------------------------------------------ reporting
def build_reports(net):
    partial, aside, tally = net.station_terms()
    corr = Corrections(recover(net, partial))
    minimum = int(net.limits["min_stations"])
    station_ml = {}
    latest = {}
    mags = {}
    for ev, terms in partial.items():
        when = net.quakes[ev]["t"]
        for st in terms:
            if st not in latest or when > latest[st]:
                latest[st] = when
        if ev in net.agency:
            mags[ev] = net.agency[ev]
            continue
        station_ml[ev] = {st: base + corr.value(st, when) for st, base in terms.items()}
        if len(terms) >= minimum:
            mags[ev] = tenths_of(sum(station_ml[ev].values()), len(terms))

    s_from = instant(net.civil["summer_from_utc"])
    s_to = instant(net.civil["summer_to_utc"])

    def civil_day(t):
        minutes = net.civil["summer_offset_minutes"] if s_from <= t < s_to else net.civil["standard_offset_minutes"]
        return datetime.fromtimestamp(t + 60 * int(minutes), timezone.utc).strftime("%Y-%m-%d")

    def area_of(x, y):
        for name, x0, x1, y0, y1 in net.areas:
            if x0 <= x < x1 and y0 <= y < y1:
                return name
        return None

    def window(m):
        chosen = net.bands[0]
        for band in net.bands:
            if m >= band[0]:
                chosen = band
        return chosen

    queue = sorted(mags, key=lambda e: (mags[e], net.quakes[e]["t"], e), reverse=True)
    position = {e: i for i, e in enumerate(queue)}
    chrono = sorted(mags, key=lambda e: net.quakes[e]["t"])
    role = {}
    for e in queue:
        if e in role:
            continue
        role[e] = "main"
        _, before, after, radius = window(mags[e])
        t0 = net.quakes[e]["t"]
        x0, y0, _ = net.quakes[e]["xyz"]
        for f in chrono:
            if f in role:
                continue
            tf = net.quakes[f]["t"]
            if tf < t0 - before or tf >= t0 + after:
                continue
            fx, fy, _ = net.quakes[f]["xyz"]
            if (fx - x0) ** 2 + (fy - y0) ** 2 <= radius * radius:
                role[f] = "dependent"

    def top(evs):
        if not evs:
            return None
        e = min(evs, key=position.get)
        return {"event": e, "magnitude": mag_string(mags[e])}

    where = {e: area_of(net.quakes[e]["xyz"][0], net.quakes[e]["xyz"][1]) for e in mags}
    joule = {e: net.joules[mags[e]] for e in mags}
    reports = {}
    threshold = int(net.limits["region_energy_alert_j"])
    region_sum = 0
    for name in AREAS:
        members = [e for e in mags if where[e] == name]
        if not members:
            reports["region_%s.json" % name] = {"region": name, "in_scope": False}
            continue
        mains = [e for e in members if role[e] == "main"]
        per_day = {}
        for e in mains:
            day = civil_day(net.quakes[e]["t"])
            per_day[day] = per_day.get(day, 0) + 1
        busiest = None
        if per_day:
            peak = max(per_day.values())
            busiest = min(d for d, c in per_day.items() if c == peak)
        total = sum(joule[e] for e in members)
        region_sum += total
        reports["region_%s.json" % name] = {
            "region": name,
            "in_scope": True,
            "event_count": len(members),
            "mainshock_count": len(mains),
            "dependent_count": len(members) - len(mains),
            "energy_j": total,
            "largest_event": top(members),
            "daily_mainshocks": dict(sorted(per_day.items())),
            "busiest_day": busiest,
            "energy_alert": total >= threshold,
        }
    units = {"0": 0, "1": 0, "2": 0, "3": 0}
    for e in mags:
        if role[e] == "main":
            units[str(min(3, max(0, mags[e] // 10)))] += 1
    all_j = sum(joule.values())
    reports["summary.json"] = {
        "event_count": len(net.quakes),
        "magnitude_event_count": len(mags),
        "mainshock_count": sum(1 for e in mags if role[e] == "main"),
        "dependent_count": sum(1 for e in mags if role[e] == "dependent"),
        "largest_event": top(list(mags)),
        "total_energy_j": all_j,
        "mainshock_energy_j": sum(joule[e] for e in mags if role[e] == "main"),
        "mainshocks_by_unit": units,
        "energy_reconciliation": {
            "regions_j": region_sum,
            "unassigned_j": sum(joule[e] for e in mags if where[e] is None),
            "total_j": all_j,
        },
    }
    reports["policy_audit.json"] = {
        "stations": {st: {"correction_centi": corr.value(st, latest[st])} for st in sorted(latest)},
        "set_aside": aside,
        "bulletin_event_count": sum(1 for e in net.agency if e in net.quakes),
    }
    reports["data_quality.json"] = {
        "reading_rows": len(net.rows),
        "readings_in_force": tally["in_force"],
        "superseded": tally["superseded"],
        "withdrawn": tally["withdrawn"],
        "orphan_unknown_event": tally["unknown_event"],
        "orphan_unknown_code": tally["unknown_code"],
        "events_without_magnitude": sorted(e for e in net.quakes if e not in mags),
        "events_outside_regions": sorted(e for e in mags if where[e] is None),
    }
    gap = {}
    for ev, per in station_ml.items():
        if ev not in mags or ev in net.agency:
            continue
        for st, ml in per.items():
            acc = gap.setdefault(st, [0, 0])
            acc[0] += 1
            acc[1] += ml - 10 * mags[ev]
    alarm = int(net.limits["residual_alert_centi"])
    for host in HOSTS:
        lines = []
        for st in sorted(gap):
            if net.sites[st]["host"] != host:
                continue
            n, total = gap[st]
            avg = (2 * total + n) // (2 * n)
            lines.append({"station": st, "readings": n, "residual_sum_centi": total,
                          "mean_residual_centi": avg, "flagged": abs(avg) >= alarm})
        if lines:
            reports["segment_%s.json" % host] = {"segment": host, "in_scope": True, "stations": lines,
                                                 "flagged_count": sum(1 for x in lines if x["flagged"])}
        else:
            reports["segment_%s.json" % host] = {"segment": host, "in_scope": False}
    return reports


def main(argv):
    if len(argv) != 3:
        sys.stderr.write("usage: derive_report.py DATA_DIR OUT_DIR\n")
        return 2
    net = Network(argv[1])
    reports = build_reports(net)
    out = Path(argv[2])
    out.mkdir(parents=True, exist_ok=True)
    for name in sorted(reports):
        (out / name).write_text(json.dumps(reports[name], indent=2, sort_keys=True) + "\n", encoding="utf-8")
        sys.stdout.write(name + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
