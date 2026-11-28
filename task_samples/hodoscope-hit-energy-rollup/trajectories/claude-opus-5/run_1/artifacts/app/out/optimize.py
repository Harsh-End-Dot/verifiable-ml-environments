#!/usr/bin/env python3
"""Reduce one run of the muon hodoscope per call.

Usage:
    optimize.py EVENTS_CSV RULES_JSON   print the run result as one JSON line
    optimize.py DATA_DIR OUT_DIR        write the reports of an extract
"""

import json
import os
import sys
from bisect import bisect_right
from collections import deque

SCENARIOS = (
    ("visible", "events.csv"),
    ("peak", "workload_peak.csv"),
    ("steady", "workload_steady.csv"),
    ("burst", "workload_burst.csv"),
    ("latency", "workload_latency.csv"),
)
MODULE_PATH = "/app/out/optimize.py"
RULES_NAME = "rules.json"
THRESHOLDS_NAME = "thresholds.json"
BASELINE_NAME = "baseline_metrics.json"
OFFSETS = tuple(range(-19, 20))
OFFSET_SPAN = 19
MICRO_PER_KEV = 1000000
DFS_NODE_BUDGET = 20000
ARTIFACT_COUNT = 10


def _read_rows(path):
    with open(path, "r", encoding="utf-8") as handle:
        text = handle.read()
    lines = text.split("\n")
    if not lines:
        return [], []
    header = lines[0].split(",")
    return header, [line.split(",") for line in lines[1:] if line]


def _read_json(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def _parse_decimal(text):
    text = text.strip()
    sign = 1
    if text[:1] in "+-":
        if text[0] == "-":
            sign = -1
        text = text[1:]
    if "." in text:
        whole, frac = text.split(".")
    else:
        whole, frac = text, ""
    return sign * int((whole or "0") + frac), 10 ** len(frac)


class Context(object):
    """Rules and companion tables of one extract."""

    def __init__(self, rules_path):
        base = os.path.dirname(os.path.abspath(rules_path))
        self.rules = rules = _read_json(rules_path)
        self.label = rules["label"]
        self.top_n = rules["top_n"]
        edge_one = _parse_decimal(rules["band_edges_kev"][0])
        edge_two = _parse_decimal(rules["band_edges_kev"][1])
        self.edge_one = (edge_one[0] * MICRO_PER_KEV, edge_one[1])
        self.edge_two = (edge_two[0] * MICRO_PER_KEV, edge_two[1])
        self.scale = {}
        for layer, text in rules["layer_scale"].items():
            self.scale[layer] = _parse_decimal(text)

        self.panel_crate = {}
        self.panel_layer = {}
        self.panel_pedestal = {}
        self.panel_nominal = {}
        header, rows = _read_rows(os.path.join(base, rules["panels_file"]))
        col = {name: i for i, name in enumerate(header)}
        for row in rows:
            panel = row[col["panel"]]
            self.panel_crate[panel] = row[col["crate"]]
            self.panel_layer[panel] = row[col["layer"]]
            self.panel_pedestal[panel] = int(row[col["pedestal"]])
            self.panel_nominal[panel] = int(row[col["nominal_offset_s"]])

        self.pulses = {}
        header, rows = _read_rows(os.path.join(base, rules["pulses_file"]))
        col = {name: i for i, name in enumerate(header)}
        for row in rows:
            key = (row[col["run"]], row[col["panel"]])
            offset = int(row[col["pulse_stamp"]]) - int(row[col["ref_stamp"]])
            seen = self.pulses.get(key)
            if seen is None:
                self.pulses[key] = {offset: 1}
            else:
                seen[offset] = seen.get(offset, 0) + 1

        self.tally = {}
        header, rows = _read_rows(os.path.join(base, rules["tally_file"]))
        col = {name: i for i, name in enumerate(header)}
        for row in rows:
            key = (row[col["run"]], row[col["crate"]])
            table = self.tally.get(key)
            if table is None:
                table = self.tally[key] = {}
            table[int(row[col["ref_second"]])] = int(row[col["recorded"]])

        epochs = {}
        header, rows = _read_rows(os.path.join(base, rules["gain_file"]))
        col = {name: i for i, name in enumerate(header)}
        for row in rows:
            key = (row[col["run"]], row[col["layer"]])
            epochs.setdefault(key, []).append(
                (int(row[col["effective_from"]]), int(row[col["gain_micro"]]))
            )
        self.epochs = {}
        for key, items in epochs.items():
            items.sort()
            self.epochs[key] = ([i[0] for i in items], [i[1] for i in items])

        windows = {}
        header, rows = _read_rows(os.path.join(base, rules["veto_file"]))
        col = {name: i for i, name in enumerate(header)}
        for row in rows:
            key = (row[col["run"]], row[col["crate"]])
            windows.setdefault(key, []).append(
                (int(row[col["start"]]), int(row[col["end"]]))
            )
        self.vetoes = {}
        for key, items in windows.items():
            items.sort()
            starts = []
            ends = []
            for start, end in items:
                if starts and start <= ends[-1] + 1:
                    if end > ends[-1]:
                        ends[-1] = end
                else:
                    starts.append(start)
                    ends.append(end)
            self.vetoes[key] = (starts, ends)


_CONTEXTS = {}


def _context(rules_path):
    key = os.path.abspath(rules_path)
    ctx = _CONTEXTS.get(key)
    if ctx is None:
        ctx = _CONTEXTS[key] = Context(rules_path)
    return ctx


def _window_max(hist, seconds):
    """Largest count of hist within the offset span of each queried second."""
    stamps = sorted(hist)
    best = {}
    window = deque()
    index = 0
    total = len(stamps)
    for second in seconds:
        high = second + OFFSET_SPAN
        low = second - OFFSET_SPAN
        while index < total and stamps[index] <= high:
            stamp = stamps[index]
            count = hist[stamp]
            while window and window[-1][1] <= count:
                window.pop()
            window.append((stamp, count))
            index += 1
        while window and window[0][0] < low:
            window.popleft()
        best[second] = window[0][1] if window else 0
    return best


def _prior(ctx, run, panel):
    """Offsets of a panel in the order the inference prefers them."""
    nominal = ctx.panel_nominal.get(panel, 0)
    pulses = ctx.pulses.get((run, panel), {})
    return sorted(
        OFFSETS, key=lambda off: (-pulses.get(off, 0), abs(off - nominal), off)
    )


def _solve_crate(unknown, priors, hists, deficits):
    """Offsets of the unknown panels of one crate that fit the crate tally."""
    seconds = sorted(deficits)
    if not seconds:
        return {panel: priors[panel][0] for panel in unknown}

    best_of = {panel: _window_max(hists[panel], seconds) for panel in unknown}
    reach = {}
    for second in seconds:
        reach[second] = sum(best_of[panel][second] for panel in unknown)

    candidates = {}
    for panel in unknown:
        hist = hists[panel]
        panel_best = best_of[panel]
        hard = []
        for second in seconds:
            need = deficits[second] - reach[second] + panel_best[second]
            if need > 0:
                hard.append((second, need))
        keep = []
        for off in priors[panel]:
            for second, need in hard:
                if hist.get(second + off, 0) < need:
                    break
            else:
                keep.append(off)
        candidates[panel] = keep

    if all(candidates[panel] for panel in unknown):
        order = sorted(unknown)
        ahead = [{second: 0 for second in seconds}]
        for panel in reversed(order[1:]):
            previous = ahead[-1]
            panel_best = best_of[panel]
            ahead.append({s: previous[s] + panel_best[s] for s in seconds})
        ahead.reverse()
        chosen = {}
        budget = [DFS_NODE_BUDGET]
        depth_last = len(order) - 1

        def walk(depth, running):
            panel = order[depth]
            hist = hists[panel]
            spare = ahead[depth]
            for off in candidates[panel]:
                budget[0] -= 1
                if budget[0] <= 0:
                    return False
                reached = {}
                for second in seconds:
                    have = running[second] + hist.get(second + off, 0)
                    if have + spare[second] < deficits[second]:
                        break
                    reached[second] = have
                else:
                    chosen[panel] = off
                    if depth == depth_last or walk(depth + 1, reached):
                        return True
            return False

        if walk(0, {second: 0 for second in seconds}):
            return chosen

    # No fixed set of offsets fits the tally: keep the offsets that leave the
    # least of it unexplained, starting from the preferred ones.
    offsets = {panel: priors[panel][0] for panel in unknown}
    for _ in range(4):
        moved = False
        for panel in sorted(unknown):
            others = {}
            for second in seconds:
                total = 0
                for other in unknown:
                    if other != panel:
                        total += hists[other].get(second + offsets[other], 0)
                others[second] = total
            hist = hists[panel]
            best = None
            for off in priors[panel]:
                short = 0
                for second in seconds:
                    gap = deficits[second] - others[second] - hist.get(second + off, 0)
                    if gap > 0:
                        short += gap
                if best is None or short < best[0]:
                    best = (short, off)
            if best[1] != offsets[panel]:
                offsets[panel] = best[1]
                moved = True
        if not moved:
            break
    return offsets


def _offsets(ctx, run, hists, panels_present):
    """Clock offset of every panel with a hit in the run."""
    offsets = {}
    crates = {}
    for panel in panels_present:
        crates.setdefault(ctx.panel_crate[panel], []).append(panel)
    for crate in sorted(crates):
        known = {}
        unknown = []
        for panel in crates[crate]:
            pulses = ctx.pulses.get((run, panel))
            if pulses is not None and len(pulses) == 1:
                known[panel] = next(iter(pulses))
            else:
                unknown.append(panel)
        offsets.update(known)
        if not unknown:
            continue
        priors = {panel: _prior(ctx, run, panel) for panel in unknown}
        deficits = {}
        tally = ctx.tally.get((run, crate))
        if tally:
            for second, recorded in tally.items():
                have = 0
                for panel, off in known.items():
                    have += hists[panel].get(second + off, 0)
                if recorded > have:
                    deficits[second] = recorded - have
        offsets.update(_solve_crate(unknown, priors, hists, deficits))
    return offsets


def _reduce(events_path, rules_path):
    ctx = _context(rules_path)
    header, rows = _read_rows(events_path)
    col = {name: i for i, name in enumerate(header)}
    i_hit = col["hit"]
    i_run = col["run"]
    i_panel = col["panel"]
    i_stamp = col["stamp"]
    i_adc = col["adc"]
    i_flag = col["flag"]

    run = rows[0][i_run] if rows else ""
    hits = []
    hists = {}
    flag_counts = {}
    panel_hits = {}
    append = hits.append
    for row in rows:
        panel = row[i_panel]
        stamp = int(row[i_stamp])
        flag = row[i_flag]
        append((int(row[i_hit][2:]), panel, stamp, int(row[i_adc]), flag))
        flag_counts[flag] = flag_counts.get(flag, 0) + 1
        if panel in panel_hits:
            panel_hits[panel] += 1
        else:
            panel_hits[panel] = 1
            hists[panel] = {}
        if flag != "resync":
            hist = hists[panel]
            hist[stamp] = hist.get(stamp, 0) + 1

    offsets = _offsets(ctx, run, hists, sorted(panel_hits))

    panel_energy = {}
    crate_energy = {}
    layer_energy = {}
    for panel in panel_hits:
        panel_energy[panel] = 0
        crate_energy[ctx.panel_crate[panel]] = 0
        layer_energy[ctx.panel_layer[panel]] = 0

    coefficients = {}
    for layer in layer_energy:
        scale_num, scale_den = ctx.scale[layer]
        cuts, gains = ctx.epochs[(run, layer)]
        coefficients[layer] = (cuts, [g * scale_num for g in gains], scale_den)

    panel_setup = {}
    for panel in panel_hits:
        layer = ctx.panel_layer[panel]
        cuts, coeffs, scale_den = coefficients[layer]
        panel_setup[panel] = (
            ctx.panel_crate[panel],
            layer,
            ctx.panel_pedestal[panel],
            offsets[panel],
            cuts,
            coeffs,
            scale_den,
            2 * scale_den,
            ctx.vetoes.get((run, ctx.panel_crate[panel]), ([], [])),
        )

    edge_one_num, edge_one_den = ctx.edge_one
    edge_two_num, edge_two_den = ctx.edge_two
    low = mip = shower = 0
    vetoed_hits = 0
    noisy_hits = 0
    counted = []
    keep = counted.append

    for hit_number, panel, stamp, adc, flag in hits:
        (
            crate,
            layer,
            pedestal,
            offset,
            cuts,
            coeffs,
            scale_den,
            twice_den,
            windows,
        ) = panel_setup[panel]
        instant = stamp if flag == "resync" else stamp - offset
        starts, ends = windows
        index = bisect_right(starts, instant) - 1
        if index >= 0 and instant <= ends[index]:
            vetoed_hits += 1
            continue
        if flag == "noisy":
            noisy_hits += 1
            continue
        difference = adc - pedestal
        if difference < 0:
            difference = 0
        epoch = bisect_right(cuts, instant) - 1
        if epoch < 0:
            epoch = 0
        energy = (2 * difference * coeffs[epoch] + scale_den) // twice_den
        panel_energy[panel] += energy
        crate_energy[crate] += energy
        layer_energy[layer] += energy
        if energy * edge_one_den < edge_one_num:
            low += 1
        elif energy * edge_two_den < edge_two_num:
            mip += 1
        else:
            shower += 1
        keep((instant, hit_number, energy))

    counted.sort()
    checksum = 0
    rank = 1
    for _, hit_number, energy in counted:
        checksum = (checksum * 1000003 + energy * rank + hit_number) % 4294967296
        rank += 1

    ranking = sorted(panel_energy.items(), key=lambda item: (-item[1], item[0]))
    result = {
        "band_counts": {"low": low, "mip": mip, "shower": shower},
        "checksum": checksum,
        "counted_hits": len(counted),
        "crate_energy": crate_energy,
        "flag_counts": flag_counts,
        "hit_count": len(hits),
        "label": ctx.label,
        "layer_energy": layer_energy,
        "noisy_hits": noisy_hits,
        "panel_energy": panel_energy,
        "run": run,
        "top_panels": [[panel, energy] for panel, energy in ranking[: ctx.top_n]],
        "vetoed_hits": vetoed_hits,
    }
    return result, panel_hits


def aggregate(events_path, rules_path):
    """Return the run result of one events file."""
    return _reduce(events_path, rules_path)[0]


def _round_half_up(numerator, denominator):
    return (2 * numerator + denominator) // (2 * denominator)


def _decimal_string(thousandths):
    sign = "-" if thousandths < 0 else ""
    thousandths = abs(thousandths)
    return "%s%d.%03d" % (sign, thousandths // 1000, thousandths % 1000)


def _mean_energy_kev(result):
    hits = result["counted_hits"]
    if not hits:
        return "0.000"
    total = sum(result["crate_energy"].values())
    return _decimal_string(_round_half_up(total * 1000, hits * MICRO_PER_KEV))


def _scenario_report(scenario, source, result):
    panels = result["top_panels"]
    return {
        "scenario": scenario,
        "source": source,
        "result": result,
        "metrics": {
            "mean_energy_kev": _mean_energy_kev(result),
            "top_panel": panels[0][0] if panels else None,
            "top_panel_energy": panels[0][1] if panels else 0,
        },
    }


def _dump(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _largest(counts):
    if not counts:
        return None
    return min(counts.items(), key=lambda item: (-item[1], item[0]))[0]


def run_reports(data_dir, out_dir):
    """Write every report of the extract in data_dir into out_dir."""
    rules_path = os.path.join(data_dir, RULES_NAME)
    ctx = _context(rules_path)
    thresholds = _read_json(os.path.join(data_dir, THRESHOLDS_NAME))
    baseline = _read_json(os.path.join(data_dir, BASELINE_NAME))

    names = [name for name, _ in SCENARIOS]
    results = {}
    busiest = {}
    for scenario, source in SCENARIOS:
        result, panel_hits = _reduce(os.path.join(data_dir, source), rules_path)
        results[scenario] = result
        crate_hits = {}
        for panel, count in panel_hits.items():
            crate = ctx.panel_crate[panel]
            crate_hits[crate] = crate_hits.get(crate, 0) + count
        busiest[scenario] = _largest(crate_hits)

    input_files = []
    for entry in sorted(os.listdir(data_dir)):
        path = os.path.join(data_dir, entry)
        if os.path.isfile(path):
            input_files.append({"name": entry, "size_bytes": os.path.getsize(path)})

    if not os.path.isdir(out_dir):
        os.makedirs(out_dir)
    written = []

    def write(name, obj):
        with open(os.path.join(out_dir, name), "w", encoding="utf-8") as handle:
            handle.write(_dump(obj) + "\n")
        written.append(name)

    for scenario, source in SCENARIOS:
        write(
            "scenario_%s.json" % scenario,
            _scenario_report(scenario, source, results[scenario]),
        )

    write(
        "perf_report.json",
        {
            "artifact_count": ARTIFACT_COUNT,
            "baseline_name": baseline["baseline_name"],
            "module": MODULE_PATH,
            "per_call_limit_s": thresholds["per_call_limit_s"],
            "relative_cpu_target": thresholds["max_relative_cpu"],
            "scenario_count": len(SCENARIOS),
            "scenarios": names,
        },
    )

    cpu = baseline["cpu_ms_by_scenario"]
    write(
        "bottleneck_analysis.json",
        {
            "baseline_cpu_ms_by_scenario": cpu,
            "busiest_crate_by_scenario": busiest,
            "highest_baseline_scenario": _largest(cpu),
            "hits_by_scenario": {name: results[name]["hit_count"] for name in names},
        },
    )

    budget = thresholds["cpu_budget_ms"]
    write(
        "recommendations.json",
        {
            "over_budget_scenarios": [
                name for name in names if cpu.get(name, 0) > budget
            ],
            "zero_energy_panels": {
                name: sorted(
                    panel
                    for panel, energy in results[name]["panel_energy"].items()
                    if energy == 0
                )
                for name in names
            },
        },
    )

    checks = []
    for name in names:
        result = results[name]
        checks.append(
            {
                "scenario": name,
                "hit_count": result["hit_count"],
                "counted_hits": result["counted_hits"],
                "noisy_hits": result["noisy_hits"],
                "vetoed_hits": result["vetoed_hits"],
                "residual": result["hit_count"]
                - result["counted_hits"]
                - result["noisy_hits"]
                - result["vetoed_hits"],
            }
        )
    write(
        "data_quality.json",
        {"input_files": input_files, "scenario_checks": checks},
    )
    return written


def main(argv):
    if len(argv) != 3:
        sys.stderr.write(
            "usage: optimize.py EVENTS_CSV RULES_JSON | optimize.py DATA_DIR OUT_DIR\n"
        )
        return 2
    first, second = argv[1], argv[2]
    if os.path.isdir(first):
        run_reports(first, second)
    else:
        sys.stdout.write(_dump(aggregate(first, second)) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
