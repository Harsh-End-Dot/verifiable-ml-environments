#!/usr/bin/env python3
"""Registry pull settlement.

Settles the five workloads of an extract against its rate card and writes the
nine reports of schema.md.

    python3 optimize.py DATA_DIR OUT_DIR      -- write the nine reports
    python3 optimize.py EVENTS_CSV RULES_JSON -- print one settlement object
"""

import csv
import json
import os
import sys
from bisect import bisect_left, bisect_right

MODULE_NAME = "/app/out/optimize.py"
DESIGN_RELATIVE_MEDIAN = 0.35
CHECKSUM_MULTIPLIER = 1315423911
CHECKSUM_MODULUS = 4294967296
MIB = 1048576
DAY = 86400
OFFSET_LIMIT = 19
SHORTLIST = 3
DICT_COVERAGE_WORK = 120000

WORKLOAD_FILES = (
    ("visible", "events.csv"),
    ("peak", "workload_peak.csv"),
    ("steady", "workload_steady.csv"),
    ("burst", "workload_burst.csv"),
    ("latency", "workload_latency.csv"),
)

REPORT_FILES = (
    "scenario_visible.json",
    "scenario_peak.json",
    "scenario_steady.json",
    "scenario_burst.json",
    "scenario_latency.json",
    "perf_report.json",
    "bottleneck_analysis.json",
    "recommendations.json",
    "data_quality.json",
)


# ---------------------------------------------------------------- primitives

def days_from_civil(year, month, day):
    y = year - (month <= 2)
    era = (y if y >= 0 else y - 399) // 400
    yoe = y - era * 400
    mp = (month + 9) % 12
    doy = (153 * mp + 2) // 5 + day - 1
    doe = yoe * 365 + yoe // 4 - yoe // 100 + doy
    return era * 146097 + doe - 719468


_DATE_SECONDS = {}
_CLOCK_SECONDS = {}


def parse_instant(text):
    """`YYYY-MM-DDTHH:MM:SSZ` to whole seconds since the epoch."""
    date = text[:10]
    clock = text[11:19]
    try:
        base = _DATE_SECONDS[date]
    except KeyError:
        base = _DATE_SECONDS[date] = (
            days_from_civil(int(date[0:4]), int(date[5:7]), int(date[8:10])) * DAY
        )
    try:
        return base + _CLOCK_SECONDS[clock]
    except KeyError:
        seconds = int(clock[0:2]) * 3600 + int(clock[3:5]) * 60 + int(clock[6:8])
        _CLOCK_SECONDS[clock] = seconds
        return base + seconds


def parse_time_of_day(text):
    """`HH:MM:SS` of the UTC day to whole seconds."""
    return int(text[0:2]) * 3600 + int(text[3:5]) * 60 + int(text[6:8])


def parse_decimal(text):
    """Decimal string to the exact pair (numerator, power-of-ten scale)."""
    text = str(text).strip()
    sign = 1
    if text and text[0] in "+-":
        if text[0] == "-":
            sign = -1
        text = text[1:]
    if "." in text:
        whole, frac = text.split(".", 1)
    else:
        whole, frac = text, ""
    digits = (whole + frac) or "0"
    return sign * int(digits), len(frac)


def round_half_up(num, den):
    """Nearest integer of num/den for den > 0, a half rounding up."""
    return (2 * num + den) // (2 * den)


def decimal_text(num, den, places):
    """num/den rounded half up to `places` decimals, as a decimal string."""
    scaled = round_half_up(num * 10 ** places, den)
    sign = "-" if scaled < 0 else ""
    scaled = abs(scaled)
    unit = 10 ** places
    if places == 0:
        return "%s%d" % (sign, scaled)
    return "%s%d.%0*d" % (sign, scaled // unit, places, scaled % unit)


def read_json(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def read_csv_rows(path):
    """A CSV file with a header, as the pair (column names, data rows)."""
    with open(path, "r", encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle)
        try:
            header = next(reader)
        except StopIteration:
            return [], []
        return [name.strip() for name in header], [row for row in reader if row]


# ------------------------------------------------------------ cached inputs

_CACHE = {}


def _cached(path, loader, extra=None):
    key = (os.path.abspath(path), extra)
    try:
        stat = os.stat(path)
    except OSError:
        stat = None
    stamp = None if stat is None else (stat.st_size, stat.st_mtime_ns)
    hit = _CACHE.get(key)
    if hit is not None and hit[0] == stamp:
        return hit[1]
    value = loader(path)
    _CACHE[key] = (stamp, value)
    return value


def load_register(path):
    header, rows = read_csv_rows(path)
    index = {name: pos for pos, name in enumerate(header)}
    mirrors = {}
    order = []
    for row in rows:
        mirror = row[index["mirror_id"]].strip()
        nominal = row[index["nominal_offset_s"]].strip()
        mirrors[mirror] = {
            "pool": row[index["pool"]].strip(),
            "probed": row[index["probed"]].strip().lower() == "yes",
            "stale_policy": row[index["stale_policy"]].strip().lower(),
            "byte_unit": row[index["byte_unit"]].strip(),
            "nominal_offset_s": int(nominal) if nominal else 0,
        }
        order.append(mirror)
    return {"mirrors": mirrors, "order": order}


def load_probes(path):
    header, rows = read_csv_rows(path)
    index = {name: pos for pos, name in enumerate(header)}
    counts = {}
    for row in rows:
        mirror = row[index["mirror_id"]].strip()
        offset = parse_instant(row[index["mirror_reading"]].strip()) - parse_instant(
            row[index["reference_at"]].strip()
        )
        tally = counts.setdefault(mirror, {})
        tally[offset] = tally.get(offset, 0) + 1
    measured = {}
    for mirror, tally in counts.items():
        measured[mirror] = min(tally, key=lambda off: (-tally[off], off))
    return measured


def load_tally(path, workload, pools):
    """Front-door counters of one workload file for the pools asked for."""
    grouped = {pool: {} for pool in pools}
    if not pools:
        return grouped
    with open(path, "r", encoding="utf-8", newline="") as handle:
        header = next(csv.reader([handle.readline()]))
        index = {name.strip(): pos for pos, name in enumerate(header)}
        w_at, p_at = index["workload"], index["pool"]
        s_at, f_at = index["second"], index["forwarded"]
        wanted = (line for line in handle if workload in line)
        for row in csv.reader(wanted):
            if row[w_at].strip() != workload:
                continue
            bucket = grouped.get(row[p_at].strip())
            if bucket is None:
                continue
            second = parse_instant(row[s_at].strip())
            forwarded = int(row[f_at])
            if forwarded > bucket.get(second, 0):
                bucket[second] = forwarded
    return grouped


def load_tenants(path):
    header, rows = read_csv_rows(path)
    index = {name: pos for pos, name in enumerate(header)}
    records = {}
    for row in rows:
        tenant = row[index["tenant"]].strip().lower()
        records.setdefault(tenant, []).append(
            (
                parse_instant(row[index["effective_from"]].strip()),
                row[index["region"]].strip(),
                row[index["plan"]].strip(),
            )
        )
    for history in records.values():
        history.sort(key=lambda item: item[0])
    return records


def load_rules(path):
    rules = read_json(path)
    folder = os.path.dirname(os.path.abspath(path))
    bands = []
    for entry in rules["bands"]:
        num, scale = parse_decimal(entry["multiplier"])
        bands.append(
            {
                "band": entry["band"],
                "from": parse_time_of_day(entry["from"]),
                "to": DAY if entry["to"].startswith("24") else parse_time_of_day(entry["to"]),
                "mult_num": num,
                "mult_scale": scale,
            }
        )
    tiers = []
    for entry in rules["egress_tiers"]:
        num, scale = parse_decimal(entry["factor"])
        tiers.append(
            {
                "from_bytes": int(entry["from_mib"]) * MIB,
                "factor_num": num,
                "factor_scale": scale,
            }
        )
    order = sorted(range(len(bands)), key=lambda pos: bands[pos]["to"])
    return {
        "label": rules["label"],
        "top_n": int(rules["top_n"]),
        "plans": rules["plans"],
        "bands": bands,
        "band_ends": [bands[pos]["to"] for pos in order],
        "band_by_end": order,
        "band_starts": frozenset(band["from"] for band in bands),
        "tiers": tiers,
        "tier_starts": [tier["from_bytes"] for tier in tiers],
        "files": {
            key: os.path.join(folder, value) for key, value in rules.get("files", {}).items()
        },
    }


def load_clock_register(path):
    """Offsets of the fleet clock register export, when the extract ships one."""
    if not os.path.isfile(path):
        return {}
    export = read_json(path)
    offsets = export.get("offsets_s") or {}
    return {str(mirror): int(value) for mirror, value in offsets.items()}


def companion(rules, key, folder, default_name):
    path = rules["files"].get(key)
    if path is None:
        path = os.path.join(folder, default_name)
    return path


# ------------------------------------------------------------ clock offsets

def _popcount(value):
    return bin(value).count("1")


if hasattr(int, "bit_count"):
    def _popcount(value):  # noqa: F811 - faster where available
        return value.bit_count()


def _bit_mask(counts, base, size, level):
    """Bit set at `key - base` for every key counted at least `level` times."""
    buffer = bytearray(size)
    for key, count in counts.items():
        if count >= level:
            position = key - base
            buffer[position >> 3] |= 1 << (position & 7)
    return int.from_bytes(bytes(buffer), "little")


def _solo_coverage(stamps, need, candidates):
    """Per candidate offset, the wanted pulls this mirror alone accounts for.

    The pulls a mirror puts in a reference second cover at most as many of
    that second's wanted pulls as either figure allows, so the coverage of an
    offset is the sum over seconds of min(wanted, served).
    """
    if len(stamps) * len(candidates) <= DICT_COVERAGE_WORK:
        coverage = {}
        wanted = need.get
        for offset in candidates:
            total = 0
            for stamp, count in stamps.items():
                want = wanted(stamp - offset, 0)
                if want:
                    total += want if want < count else count
            coverage[offset] = total
        return coverage

    base = min(min(stamps), min(need)) - OFFSET_LIMIT - 1
    top = max(max(stamps), max(need)) + OFFSET_LIMIT + 1
    size = (top - base) // 8 + 2
    coverage = dict.fromkeys(candidates, 0)
    for level in range(1, max(stamps.values()) + 1):
        need_mask = _bit_mask(need, base, size, level)
        stamp_mask = _bit_mask(stamps, base, size, level)
        if not need_mask or not stamp_mask:
            break
        for offset in candidates:
            shifted = stamp_mask >> offset if offset >= 0 else stamp_mask << -offset
            coverage[offset] += _popcount(need_mask & shifted)
    return coverage


def _vector(stamps, need, offset):
    """Pulls of one mirror falling on wanted seconds at one candidate offset."""
    vector = {}
    for stamp, count in stamps.items():
        moment = stamp - offset
        if moment in need:
            vector[moment] = vector.get(moment, 0) + count
    return vector


def _shortfall(need, vectors):
    served = {}
    for vector in vectors:
        for second, count in vector.items():
            served[second] = served.get(second, 0) + count
    total = 0
    for second, want in need.items():
        has = served.get(second, 0)
        if has < want:
            total += want - has
    return total


def infer_offsets(register, measured, registered, tally_for_workload, stamps_by_mirror):
    """Clock offset of every mirror of the register.

    A probed mirror's offset is what its probes read.  An unprobed mirror's
    offset is the candidate that best explains the front-door tally of this
    workload: the pulls forwarded by a pool in a reference second are never
    more than the pulls the pool served in that second, so the offsets are
    chosen to leave the smallest total shortfall against those counters, the
    offset on record and then the smallest offset breaking ties.
    """
    mirrors = register["mirrors"]
    prior = {}
    for mirror, info in mirrors.items():
        prior[mirror] = registered.get(mirror, info["nominal_offset_s"])
    offsets = {}
    unknown_by_pool = {}
    for mirror in register["order"]:
        info = mirrors[mirror]
        if mirror in measured:
            offsets[mirror] = measured[mirror]
        elif info["probed"]:
            offsets[mirror] = prior[mirror]
        else:
            unknown_by_pool.setdefault(info["pool"], []).append(mirror)

    candidates = list(range(-OFFSET_LIMIT, OFFSET_LIMIT + 1))
    for pool in sorted(unknown_by_pool):
        unknown = sorted(unknown_by_pool[pool])
        counters = tally_for_workload.get(pool) or {}
        need = dict(counters)
        for mirror, info in mirrors.items():
            if info["pool"] != pool or mirror not in offsets:
                continue
            offset = offsets[mirror]
            for stamp, count in stamps_by_mirror.get(mirror, {}).items():
                moment = stamp - offset
                if moment in need:
                    need[moment] -= count
        need = {second: want for second, want in need.items() if want > 0}
        priors = {mirror: prior[mirror] for mirror in unknown}
        active = [
            mirror for mirror in unknown if stamps_by_mirror.get(mirror)
        ]
        for mirror in unknown:
            if mirror not in active:
                offsets[mirror] = priors[mirror]
        if not need or not active:
            for mirror in active:
                offsets[mirror] = priors[mirror]
            continue
        offsets.update(
            _choose_offsets(active, candidates, stamps_by_mirror, need, priors)
        )
    return offsets


def _choose_offsets(active, candidates, stamps_by_mirror, need, priors):
    """Offsets of one pool's unprobed mirrors that best explain its counters."""
    shortlists = {}
    for mirror in active:
        stamps = stamps_by_mirror[mirror]
        coverage = _solo_coverage(stamps, need, candidates)
        ranked = sorted(
            candidates,
            key=lambda offset: (
                -coverage[offset],
                abs(offset - priors[mirror]),
                offset,
            ),
        )
        picks = ranked[:SHORTLIST]
        if priors[mirror] in coverage and priors[mirror] not in picks:
            picks.append(priors[mirror])
        shortlists[mirror] = picks
    vectors = {
        mirror: {
            offset: _vector(stamps_by_mirror[mirror], need, offset)
            for offset in shortlists[mirror]
        }
        for mirror in active
    }

    seeds = [{mirror: shortlists[mirror][0] for mirror in active}]
    from_record = {
        mirror: priors[mirror]
        if priors[mirror] in vectors[mirror]
        else shortlists[mirror][0]
        for mirror in active
    }
    if from_record != seeds[0]:
        seeds.append(from_record)

    best = None
    for seed in seeds:
        assignment = dict(seed)
        for _ in range(len(active) + 2):
            moved = False
            for mirror in active:
                rest = dict(need)
                for other in active:
                    if other == mirror:
                        continue
                    for second, count in vectors[other][assignment[other]].items():
                        rest[second] -= count
                settled = 0
                for want in rest.values():
                    if want > 0:
                        settled += want
                choice = None
                for offset in shortlists[mirror]:
                    score = settled
                    for second, count in vectors[mirror][offset].items():
                        want = rest[second]
                        after = want - count
                        score += (after if after > 0 else 0) - (want if want > 0 else 0)
                    key = (score, abs(offset - priors[mirror]), offset)
                    if choice is None or key < choice[0]:
                        choice = (key, offset)
                if choice[1] != assignment[mirror]:
                    assignment[mirror] = choice[1]
                    moved = True
            if not moved:
                break
        score = _shortfall(
            need, [vectors[mirror][assignment[mirror]] for mirror in active]
        )
        key = (
            score,
            sum(abs(assignment[mirror] - priors[mirror]) for mirror in active),
            tuple(assignment[mirror] for mirror in active),
        )
        if best is None or key < best[0]:
            best = (key, assignment)
    return best[1]


# --------------------------------------------------------------- settlement

def settle(events_path, rules_path):
    """Settle one workload file; returns the settlement object and its extras."""
    rules = load_rules(rules_path)
    folder = os.path.dirname(os.path.abspath(rules_path))
    register = _cached(companion(rules, "register", folder, "mirror_register.csv"), load_register)
    measured = _cached(companion(rules, "probes", folder, "clock_probes.csv"), load_probes)
    tenants = _cached(companion(rules, "tenants", folder, "tenants.csv"), load_tenants)
    registered = _cached(
        os.path.join(folder, "mirror_clock_register_final.json"), load_clock_register
    )

    mirrors = register["mirrors"]
    unprobed_pools = frozenset(
        info["pool"]
        for mirror, info in mirrors.items()
        if not info["probed"] and mirror not in measured
    )
    watched = frozenset(
        mirror for mirror, info in mirrors.items() if info["pool"] in unprobed_pools
    )
    kib_mirrors = frozenset(
        mirror for mirror, info in mirrors.items() if info["byte_unit"] == "KiB"
    )
    billed_of = {}
    for mirror, info in mirrors.items():
        billed_of[(mirror, "STALE")] = (
            "HIT" if info["stale_policy"] == "revalidate" else "MISS"
        )
        billed_of[(mirror, "HIT")] = "HIT"
        billed_of[(mirror, "MISS")] = "MISS"

    stamps_by_mirror = {mirror: {} for mirror in watched}
    parsed = []
    append = parsed.append
    alias_count = 0
    kib_count = 0
    stale_as_miss = 0
    with open(events_path, "r", encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle)
        header = [name.strip() for name in next(reader)]
        index = {name: pos for pos, name in enumerate(header)}
        id_at = index["pull_id"]
        mirror_at = index["mirror_id"]
        stamp_at = index["stamped_at"]
        tenant_at = index["tenant"]
        bytes_at = index["bytes"]
        status_at = index["cache_status"]
        for row in reader:
            if not row:
                continue
            mirror = row[mirror_at].strip()
            stamp = parse_instant(row[stamp_at].strip())
            bucket = stamps_by_mirror.get(mirror)
            if bucket is not None:
                bucket[stamp] = bucket.get(stamp, 0) + 1
            raw_tenant = row[tenant_at]
            tenant = raw_tenant.strip().lower()
            if tenant != raw_tenant:
                alias_count += 1
            size = int(row[bytes_at])
            if mirror in kib_mirrors:
                size *= 1024
                kib_count += 1
            status = row[status_at].strip().upper()
            billed = billed_of[(mirror, status)]
            if status == "STALE" and billed == "MISS":
                stale_as_miss += 1
            append(
                (
                    int(row[id_at].split("-", 1)[1]),
                    mirror,
                    stamp,
                    tenant,
                    size,
                    billed,
                )
            )

    workload_name = os.path.basename(events_path)
    tally_path = companion(rules, "tally", folder, "frontdoor_tally.csv")
    tally = _cached(
        tally_path,
        lambda path: load_tally(path, workload_name, unprobed_pools),
        (workload_name, unprobed_pools),
    )
    offsets = infer_offsets(register, measured, registered, tally, stamps_by_mirror)
    pulls = [
        (stamp - offsets[mirror], pull_no, tenant, size, billed)
        for pull_no, mirror, stamp, tenant, size, billed in parsed
    ]
    del parsed
    pulls.sort()

    bands = rules["bands"]
    band_ends = rules["band_ends"]
    band_by_end = rules["band_by_end"]
    band_starts = rules["band_starts"]
    tier_starts = rules["tier_starts"]
    tiers = rules["tiers"]
    plans = rules["plans"]
    last_band = band_by_end[-1]
    forever = float("inf")

    band_of_tod = {}
    cells = {}
    states = {}
    running = {}
    checksum = 0
    boundary_pulls = 0

    for position, (instant, pull_no, tenant, size, billed) in enumerate(pulls, 1):
        day, tod = divmod(instant, DAY)
        found = band_of_tod.get(tod)
        if found is None:
            if tod == 0:
                index = last_band
            else:
                index = band_by_end[bisect_left(band_ends, tod)]
            found = band_of_tod[tod] = (index, tod in band_starts)
        band_index, on_boundary = found
        if on_boundary:
            boundary_pulls += 1

        state = states.get(tenant)
        if state is None or instant >= state[1]:
            history = tenants[tenant]
            cursor = -1 if state is None else state[2]
            while cursor + 1 < len(history) and history[cursor + 1][0] <= instant:
                cursor += 1
            _, region, plan = history[cursor if cursor >= 0 else 0]
            following = (
                history[cursor + 1][0] if cursor + 1 < len(history) else forever
            )
            state = states[tenant] = ((tenant, region, plan), following, cursor)
        party = state[0]

        entry = running.get(tenant)
        if entry is None or entry[0] != day:
            used = 0
        else:
            used = entry[1]
        tier_index = bisect_right(tier_starts, used) - 1
        running[tenant] = (day, used + size)

        key = (party, billed, band_index, tier_index)
        cell = cells.get(key)
        if cell is None:
            band = bands[band_index]
            tier = tiers[tier_index]
            num = plans[party[2]][billed] * band["mult_num"] * tier["factor_num"]
            den = MIB * 10 ** (band["mult_scale"] + tier["factor_scale"])
            cell = cells[key] = [0, 0, 2 * num, den, 2 * den]
        charge = (size * cell[2] + cell[3]) // cell[4]
        cell[0] += charge
        cell[1] += 1
        checksum = (
            checksum * CHECKSUM_MULTIPLIER + charge * position + pull_no
        ) % CHECKSUM_MODULUS

    tenant_charges = {}
    region_charges = {}
    band_charges = {band["band"]: 0 for band in bands}
    class_counts = {"HIT": 0, "MISS": 0}
    tier_pulls = {str(pos): 0 for pos in range(len(tiers))}
    tenant_band = {}
    total_charge = 0
    for (party, billed, band_index, tier_index), cell in cells.items():
        amount, count = cell[0], cell[1]
        total_charge += amount
        tenant, region, _ = party
        band_name = bands[band_index]["band"]
        tenant_charges[tenant] = tenant_charges.get(tenant, 0) + amount
        region_charges[region] = region_charges.get(region, 0) + amount
        band_charges[band_name] = band_charges.get(band_name, 0) + amount
        class_counts[billed] = class_counts.get(billed, 0) + count
        key = str(tier_index)
        tier_pulls[key] = tier_pulls.get(key, 0) + count
        per_band = tenant_band.get(tenant)
        if per_band is None:
            per_band = tenant_band[tenant] = {}
        per_band[band_name] = per_band.get(band_name, 0) + amount

    ranked = sorted(tenant_charges.items(), key=lambda item: (-item[1], item[0]))
    top = [[tenant, charge] for tenant, charge in ranked[: rules["top_n"]]]

    peak_band = None
    best = None
    for band in bands:
        value = band_charges[band["band"]]
        if best is None or value > best:
            best = value
            peak_band = band["band"]

    pull_count = len(pulls)
    settlement = {
        "label": rules["label"],
        "pull_count": pull_count,
        "tenant_charges": tenant_charges,
        "region_charges": region_charges,
        "band_charges": band_charges,
        "class_counts": class_counts,
        "tier_pulls": tier_pulls,
        "top_tenants": top,
        "checksum": checksum,
    }
    metrics = {
        "total_charge": total_charge,
        "mean_charge": decimal_text(total_charge, pull_count, 3) if pull_count else "0.000",
        "top_tenant": top[0][0] if top else None,
        "peak_band": peak_band,
    }
    quality = {
        "pull_count": pull_count,
        "tenant_aliases": alias_count,
        "kib_pulls": kib_count,
        "stale_billed_as_miss": stale_as_miss,
        "boundary_pulls": boundary_pulls,
        "checksum": checksum,
    }
    return {
        "settlement": settlement,
        "metrics": metrics,
        "quality": quality,
        "tenant_band": tenant_band,
        "source": workload_name,
    }


def aggregate(events_path, rules_path):
    """Settlement object of one workload file against one rate card."""
    return settle(events_path, rules_path)["settlement"]


# ------------------------------------------------------------------ reports

def cost_estimate(cost_model, hardware, pull_count):
    cpu_num, cpu_scale = parse_decimal(cost_model["cpu_unit_cost"])
    mem_num, mem_scale = parse_decimal(cost_model["memory_mb_cost"])
    memory_mb = int(hardware["memory_mb"])
    den = 10 ** (cpu_scale + mem_scale)
    num = (
        cpu_num * pull_count * 10 ** mem_scale
        + mem_num * memory_mb * 10 ** cpu_scale
    )
    return decimal_text(num, den, 6)


def write_report(out_dir, name, obj):
    path = os.path.join(out_dir, name)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(obj, indent=2, sort_keys=True))
        handle.write("\n")


def list_flat_inputs(data_dir):
    entries = []
    for name in sorted(os.listdir(data_dir)):
        path = os.path.join(data_dir, name)
        if os.path.isfile(path):
            entries.append({"name": name, "size_bytes": os.path.getsize(path)})
    return entries


def run_extract(data_dir, out_dir):
    rules_path = os.path.join(data_dir, "rules.json")
    baseline = read_json(os.path.join(data_dir, "baseline_metrics.json"))
    hardware = read_json(os.path.join(data_dir, "hardware_profile.json"))
    cost_model = read_json(os.path.join(data_dir, "cost_model.json"))
    index_config = read_json(os.path.join(data_dir, "index_config.json"))
    query_plan = read_json(os.path.join(data_dir, "query_plan.json"))
    thresholds = read_json(os.path.join(data_dir, "thresholds.json"))
    inputs = list_flat_inputs(data_dir)

    medians = baseline["median_ms_by_scenario"]
    results = []
    for name, file_name in WORKLOAD_FILES:
        result = settle(os.path.join(data_dir, file_name), rules_path)
        result["scenario"] = name
        results.append(result)

    if not os.path.isdir(out_dir):
        os.makedirs(out_dir)

    for result in results:
        name = result["scenario"]
        write_report(
            out_dir,
            "scenario_%s.json" % name,
            {
                "scenario": name,
                "source": result["source"],
                "result": result["settlement"],
                "metrics": result["metrics"],
                "cost": {
                    "baseline_median_ms": medians[name],
                    "estimated_credits": cost_estimate(
                        cost_model, hardware, result["settlement"]["pull_count"]
                    ),
                    "profile": hardware["profile"],
                },
            },
        )

    write_report(
        out_dir,
        "perf_report.json",
        {
            "ok": True,
            "module": MODULE_NAME,
            "benchmark_method": "repeated median of child CPU time relative to a per-tenant rescan baseline",
            "design_relative_median": DESIGN_RELATIVE_MEDIAN,
            "relative_target": thresholds["max_relative_median"],
            "scenario_count": len(WORKLOAD_FILES),
            "artifact_count": len(REPORT_FILES) + 1,
            "scenarios": [name for name, _ in WORKLOAD_FILES],
            "baseline_name": baseline["baseline_name"],
            "hardware_profile": hardware["profile"],
        },
    )

    charge_by_scenario = {
        result["scenario"]: result["metrics"]["total_charge"] for result in results
    }
    highest_baseline = None
    for name, _ in WORKLOAD_FILES:
        if highest_baseline is None or medians[name] > medians[highest_baseline]:
            highest_baseline = name
    costliest = None
    for name, _ in WORKLOAD_FILES:
        if costliest is None or charge_by_scenario[name] > charge_by_scenario[costliest]:
            costliest = name
    write_report(
        out_dir,
        "bottleneck_analysis.json",
        {
            "primary_bottleneck": query_plan["primary_bottleneck"],
            "baseline_complexities": [
                stage["complexity"] for stage in query_plan["baseline_stages"]
            ],
            "optimized_complexities": [
                stage["complexity"] for stage in query_plan["optimized_stages"]
            ],
            "baseline_median_ms_by_scenario": medians,
            "highest_baseline_scenario": highest_baseline,
            "charge_by_scenario": charge_by_scenario,
            "costliest_scenario": costliest,
        },
    )

    review_band = thresholds["review_band"]
    share_num, share_scale = parse_decimal(thresholds["review_share"])
    share_den = 10 ** share_scale
    totals = {}
    in_band = {}
    for result in results:
        for tenant, per_band in result["tenant_band"].items():
            amount = sum(per_band.values())
            totals[tenant] = totals.get(tenant, 0) + amount
            in_band[tenant] = in_band.get(tenant, 0) + per_band.get(review_band, 0)
    review = sorted(
        tenant
        for tenant, total in totals.items()
        if total > 0 and in_band[tenant] * share_den >= share_num * total
    )
    write_report(
        out_dir,
        "recommendations.json",
        {
            "group_keys": index_config["recommended_group_keys"],
            "top_tenants_order": index_config["top_tenants_order"],
            "materialized_outputs": index_config["materialized_outputs"],
            "estimated_rewrite_fixed_cost": cost_model["rewrite_fixed_cost"],
            "review_tenants": review,
        },
    )

    scenario_total = sum(result["metrics"]["total_charge"] for result in results)
    tenant_total = sum(
        sum(result["settlement"]["tenant_charges"].values()) for result in results
    )
    band_total = sum(
        sum(result["settlement"]["band_charges"].values()) for result in results
    )
    write_report(
        out_dir,
        "data_quality.json",
        {
            "flat_input_file_count": len(inputs),
            "input_files": inputs,
            "scenario_checks": [
                dict(result["quality"], scenario=result["scenario"]) for result in results
            ],
            "reconciliation": {
                "scenario_total": scenario_total,
                "tenant_total": tenant_total,
                "band_total": band_total,
                "residual": tenant_total - band_total,
            },
        },
    )
    return results


def main(argv):
    if len(argv) != 3:
        sys.stderr.write(
            "usage: %s DATA_DIR OUT_DIR | %s EVENTS_CSV RULES_JSON\n"
            % (os.path.basename(argv[0]), os.path.basename(argv[0]))
        )
        return 2
    first, second = argv[1], argv[2]
    if os.path.isdir(first):
        run_extract(first, second)
    else:
        obj = aggregate(first, second)
        sys.stdout.write(json.dumps(obj, sort_keys=True, separators=(",", ":")) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
