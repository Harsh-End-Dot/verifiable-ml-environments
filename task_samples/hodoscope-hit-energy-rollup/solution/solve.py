#!/usr/bin/env python3
"""Hodoscope run reducer.

python3 optimize.py EVENTS_CSV RULES_JSON   prints one run result
python3 optimize.py DATA_DIR OUT_DIR        writes the nine reports
"""

from __future__ import annotations

import csv
import json
import os
import sys
from fractions import Fraction

LOW_OFFSET, HIGH_OFFSET = -19, 19
SPAN = range(LOW_OFFSET, HIGH_OFFSET + 1)
SCENARIOS = (
    ("visible", "events.csv"),
    ("peak", "workload_peak.csv"),
    ("steady", "workload_steady.csv"),
    ("burst", "workload_burst.csv"),
    ("latency", "workload_latency.csv"),
)


class EvidenceError(RuntimeError):
    """The clock evidence of a run does not settle its instants."""


def _rows(path):
    with open(path, newline="", encoding="utf-8") as handle:
        reader = csv.reader(handle)
        header = next(reader, None)
        if header is None:
            return [], {}
        return list(reader), {name: i for i, name in enumerate(header)}


def _decimal_units(text, places):
    value = Fraction(text) * (10 ** places)
    if value.denominator != 1:
        raise ValueError(f"{text!r} has more than {places} decimals")
    return int(value)


def _dump(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


class Calibration:
    """Companion data of one run, read through the rules file."""

    def __init__(self, rules_path, run):
        base = os.path.dirname(os.path.abspath(rules_path))
        with open(rules_path, encoding="utf-8") as handle:
            self.rules = json.load(handle)
        r = self.rules
        self.edges = [_decimal_units(e, 6) for e in r["band_edges_kev"]]
        self.scale = {k: _decimal_units(v, 2) for k, v in r["layer_scale"].items()}
        self.top_n = int(r["top_n"])
        rows, col = _rows(os.path.join(base, r["panels_file"]))
        self.crate_of, self.layer_of, self.pedestal = {}, {}, {}
        for row in rows:
            pid = row[col["panel"]]
            self.crate_of[pid] = row[col["crate"]]
            self.layer_of[pid] = row[col["layer"]]
            self.pedestal[pid] = int(row[col["pedestal"]])
        rows, col = _rows(os.path.join(base, r["pulses_file"]))
        pulses = {}
        for row in rows:
            if row[col["run"]] == run:
                ref = int(row[col["ref_stamp"]])
                pulses.setdefault(row[col["panel"]], []).append((ref, int(row[col["pulse_stamp"]]) - ref))
        self.segments = {}
        for pid, items in pulses.items():
            items.sort()
            segs = []
            for ref, off in items:
                if segs and segs[-1][2] == off:
                    segs[-1][1] = ref
                else:
                    segs.append([ref, ref, off])
            self.segments[pid] = segs
        rows, col = _rows(os.path.join(base, r["tally_file"]))
        self.tally = {}
        for row in rows:
            if row[col["run"]] == run:
                self.tally.setdefault(row[col["crate"]], {})[int(row[col["ref_second"]])] = int(row[col["recorded"]])
        rows, col = _rows(os.path.join(base, r["gain_file"]))
        gains = {}
        for row in rows:
            if row[col["run"]] == run:
                gains.setdefault(row[col["layer"]], []).append((int(row[col["effective_from"]]), int(row[col["gain_micro"]])))
        self.gain_starts, self.gain_values = {}, {}
        for layer, seq in gains.items():
            seq.sort()
            self.gain_starts[layer] = [s for s, _ in seq]
            self.gain_values[layer] = [g for _, g in seq]
        rows, col = _rows(os.path.join(base, r["veto_file"]))
        self.windows = {}
        for row in rows:
            if row[col["run"]] == run:
                self.windows.setdefault(row[col["crate"]], []).append((int(row[col["start"]]), int(row[col["end"]])))

    def probed_instant(self, pid, stamp):
        segs = self.segments[pid]
        if len(segs) == 1:
            return stamp - segs[0][2]
        hits = []
        last = len(segs) - 1
        for i, (first_ref, last_ref, off) in enumerate(segs):
            t = stamp - off
            if (i == 0 or t >= first_ref) and (i == last or t <= last_ref):
                hits.append(t)
        if len(hits) != 1:
            raise EvidenceError(f"stamp {stamp} of {pid} falls between clock segments")
        return hits[0]

    def gain(self, layer, instant):
        starts = self.gain_starts[layer]
        lo, hi = 0, len(starts)
        while lo < hi:
            mid = (lo + hi) // 2
            if starts[mid] <= instant:
                lo = mid + 1
            else:
                hi = mid
        return self.gain_values[layer][max(0, lo - 1)]

    def vetoed(self, crate, instant):
        for start, end in self.windows.get(crate, ()):
            if start <= instant <= end:
                return True
        return False


def fit_offsets(need, stamps_by_panel, cap=2):
    """Every assignment (up to cap) of offsets to the panels in stamps_by_panel
    under which each second in need receives at least need[s] hits."""
    total = sum(need.values())
    panels = sorted(stamps_by_panel)
    gains, best = {}, {}
    for pid in panels:
        stamps = stamps_by_panel[pid]
        table = {}
        for off in SPAN:
            hit = {}
            for st in stamps:
                sec = st - off
                if sec in need:
                    hit[sec] = hit.get(sec, 0) + 1
            table[off] = (hit, sum(min(c, need[s]) for s, c in hit.items()))
        gains[pid] = table
        best[pid] = max(v[1] for v in table.values())
    spare = sum(best.values()) - total
    if spare < 0:
        return []
    options = {}
    for pid in panels:
        opts = [(best[pid] - gains[pid][off][1], off) for off in SPAN if best[pid] - gains[pid][off][1] <= spare]
        opts.sort()
        options[pid] = opts
    panels.sort(key=lambda p: (len(options[p]), p))
    found = []
    chosen = {}

    def covered():
        acc = {}
        for pid in panels:
            for sec, c in gains[pid][chosen[pid]][0].items():
                acc[sec] = acc.get(sec, 0) + c
        return all(acc.get(s, 0) >= n for s, n in need.items())

    def walk(depth, left):
        if len(found) >= cap:
            return
        if depth == len(panels):
            if covered():
                found.append(dict(chosen))
            return
        pid = panels[depth]
        for loss, off in options[pid]:
            if loss > left:
                break
            chosen[pid] = off
            walk(depth + 1, left - loss)
            del chosen[pid]

    walk(0, spare)
    return found


def jump_fit(need, stamps_by_panel):
    """One clock jump on one panel: its hits split in stamp order into an
    earlier and a later part with different offsets."""
    results = {}
    for pid in sorted(stamps_by_panel):
        stamps = sorted(stamps_by_panel[pid])
        for cut in sorted(set(stamps))[1:]:
            trial = {q: s for q, s in stamps_by_panel.items() if q != pid}
            trial[(pid, 0)] = [s for s in stamps if s < cut]
            trial[(pid, 1)] = [s for s in stamps if s >= cut]
            for sol in fit_offsets(need, {str(k): v for k, v in trial.items()}, cap=3):
                a, b = sol[str((pid, 0))], sol[str((pid, 1))]
                if a == b:
                    continue
                plan = {q: sol[q] for q in stamps_by_panel if q != pid}
                plan[pid] = (cut, a, b)
                key = []
                for q in sorted(stamps_by_panel):
                    o = plan[q]
                    if isinstance(o, tuple):
                        key.append(tuple(s - (o[1] if s < o[0] else o[2]) for s in sorted(stamps_by_panel[q])))
                    else:
                        key.append(tuple(s - o for s in sorted(stamps_by_panel[q])))
                results[tuple(key)] = plan
    if len(results) != 1:
        raise EvidenceError(f"{len(results)} clock readings fit the crate tally")
    return next(iter(results.values()))


def aggregate(events_path, rules_path):
    rows, col = _rows(events_path)
    ih, ir, ip, ist, ia, ifl = (col[k] for k in ("hit", "run", "panel", "stamp", "adc", "flag"))
    runs = {row[ir] for row in rows}
    if len(runs) > 1:
        raise EvidenceError("an events file holds one run")
    run = runs.pop() if runs else ""
    cal = Calibration(rules_path, run)
    n = len(rows)
    instant = [None] * n
    pending = {}
    for i, row in enumerate(rows):
        pid = row[ip]
        stamp = int(row[ist])
        if row[ifl] == "resync":
            instant[i] = stamp
        elif pid in cal.segments:
            instant[i] = cal.probed_instant(pid, stamp)
        else:
            pending.setdefault(cal.crate_of[pid], {}).setdefault(pid, []).append(i)
    for crate, members in pending.items():
        need = dict(cal.tally.get(crate, {}))
        for i, row in enumerate(rows):
            t = instant[i]
            if t is not None and row[ifl] != "resync" and cal.crate_of[row[ip]] == crate and t in need:
                need[t] -= 1
        need = {s: c for s, c in need.items() if c > 0}
        stamps = {pid: [int(rows[i][ist]) for i in idx] for pid, idx in members.items()}
        fits = fit_offsets(need, stamps)
        if len(fits) > 1:
            raise EvidenceError(f"crate {crate}: several clock readings fit the tally")
        plan = fits[0] if fits else jump_fit(need, stamps)
        for pid, idx in members.items():
            o = plan[pid]
            for i in idx:
                st = int(rows[i][ist])
                if isinstance(o, tuple):
                    instant[i] = st - (o[1] if st < o[0] else o[2])
                else:
                    instant[i] = st - o
    panel_e, crate_e, layer_e, flags = {}, {}, {}, {}
    bands = {"low": 0, "mip": 0, "shower": 0}
    noisy = vetoed = 0
    order = []
    e1, e2 = cal.edges
    for i, row in enumerate(rows):
        pid = row[ip]
        crate = cal.crate_of[pid]
        layer = cal.layer_of[pid]
        flag = row[ifl]
        flags[flag] = flags.get(flag, 0) + 1
        panel_e.setdefault(pid, 0)
        crate_e.setdefault(crate, 0)
        layer_e.setdefault(layer, 0)
        t = instant[i]
        if cal.vetoed(crate, t):
            vetoed += 1
            continue
        if flag == "noisy":
            noisy += 1
            continue
        raw = int(row[ia]) - cal.pedestal[pid]
        if raw < 0:
            raw = 0
        prod = raw * cal.gain(layer, t) * cal.scale[layer]
        energy = (2 * prod + 100) // 200
        panel_e[pid] += energy
        crate_e[crate] += energy
        layer_e[layer] += energy
        if energy < e1:
            bands["low"] += 1
        elif energy < e2:
            bands["mip"] += 1
        else:
            bands["shower"] += 1
        order.append((t, int(row[ih][2:]), energy))
    order.sort()
    checksum = 0
    for k, (_, number, energy) in enumerate(order, 1):
        checksum = (checksum * 1000003 + energy * k + number) % 4294967296
    ranking = sorted(panel_e.items(), key=lambda kv: (-kv[1], kv[0]))[: cal.top_n]
    return {
        "band_counts": bands,
        "checksum": checksum,
        "counted_hits": len(order),
        "crate_energy": crate_e,
        "flag_counts": flags,
        "hit_count": n,
        "label": cal.rules["label"],
        "layer_energy": layer_e,
        "noisy_hits": noisy,
        "panel_energy": panel_e,
        "run": run,
        "top_panels": [[pid, e] for pid, e in ranking],
        "vetoed_hits": vetoed,
    }


def _mean_kev(result):
    count = result["counted_hits"]
    if not count:
        return "0.000"
    total = sum(result["panel_energy"].values())
    scaled = Fraction(total, count * 1000)
    whole = int(scaled + Fraction(1, 2))
    return f"{whole // 1000}.{whole % 1000:03d}"


def write_reports(data_dir, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    rules = os.path.join(data_dir, "rules.json")
    with open(os.path.join(data_dir, "thresholds.json"), encoding="utf-8") as handle:
        thresholds = json.load(handle)
    with open(os.path.join(data_dir, "baseline_metrics.json"), encoding="utf-8") as handle:
        baseline = json.load(handle)
    results = {}
    reports = {}
    for name, source in SCENARIOS:
        res = aggregate(os.path.join(data_dir, source), rules)
        results[name] = res
        top = res["top_panels"][0] if res["top_panels"] else None
        reports[f"scenario_{name}.json"] = {
            "scenario": name,
            "source": source,
            "result": res,
            "metrics": {
                "mean_energy_kev": _mean_kev(res),
                "top_panel": top[0] if top else None,
                "top_panel_energy": top[1] if top else 0,
            },
        }
    names = [name for name, _ in SCENARIOS]
    cpu = baseline["cpu_ms_by_scenario"]
    reports["perf_report.json"] = {
        "artifact_count": 10,
        "baseline_name": baseline["baseline_name"],
        "module": "/app/out/optimize.py",
        "per_call_limit_s": thresholds["per_call_limit_s"],
        "relative_cpu_target": thresholds["max_relative_cpu"],
        "scenario_count": len(names),
        "scenarios": names,
    }
    busiest = {}
    for name in names:
        counts = _crate_hits(os.path.join(data_dir, dict(SCENARIOS)[name]), rules)
        busiest[name] = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[0][0] if counts else None
    reports["bottleneck_analysis.json"] = {
        "baseline_cpu_ms_by_scenario": cpu,
        "busiest_crate_by_scenario": busiest,
        "highest_baseline_scenario": sorted(cpu.items(), key=lambda kv: (-kv[1], kv[0]))[0][0],
        "hits_by_scenario": {name: results[name]["hit_count"] for name in names},
    }
    reports["recommendations.json"] = {
        "over_budget_scenarios": [name for name in names if cpu[name] > thresholds["cpu_budget_ms"]],
        "zero_energy_panels": {name: sorted(p for p, e in results[name]["panel_energy"].items() if e == 0) for name in names},
    }
    files = sorted(entry for entry in os.listdir(data_dir) if os.path.isfile(os.path.join(data_dir, entry)))
    reports["data_quality.json"] = {
        "input_files": [{"name": f, "size_bytes": os.path.getsize(os.path.join(data_dir, f))} for f in files],
        "scenario_checks": [
            {
                "counted_hits": results[name]["counted_hits"],
                "hit_count": results[name]["hit_count"],
                "noisy_hits": results[name]["noisy_hits"],
                "residual": results[name]["hit_count"] - results[name]["counted_hits"] - results[name]["noisy_hits"] - results[name]["vetoed_hits"],
                "scenario": name,
                "vetoed_hits": results[name]["vetoed_hits"],
            }
            for name in names
        ],
    }
    for fname, payload in reports.items():
        with open(os.path.join(out_dir, fname), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(_dump(payload) + "\n")
    return len(reports)


def _crate_hits(events_path, rules_path):
    with open(rules_path, encoding="utf-8") as handle:
        rules = json.load(handle)
    rows, col = _rows(os.path.join(os.path.dirname(os.path.abspath(rules_path)), rules["panels_file"]))
    crate_of = {row[col["panel"]]: row[col["crate"]] for row in rows}
    hits, hcol = _rows(events_path)
    counts = {}
    for row in hits:
        c = crate_of[row[hcol["panel"]]]
        counts[c] = counts.get(c, 0) + 1
    return counts


def main(argv):
    if len(argv) != 3:
        sys.stderr.write("usage: optimize.py EVENTS_CSV RULES_JSON | DATA_DIR OUT_DIR\n")
        return 2
    first, second = argv[1], argv[2]
    if os.path.isdir(first):
        write_reports(first, second)
        return 0
    sys.stdout.write(_dump(aggregate(first, second)) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
