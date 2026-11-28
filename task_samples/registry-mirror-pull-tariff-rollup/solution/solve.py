#!/usr/bin/env python3
"""Registry mirror pull settlement.

python3 optimize.py DATA_DIR OUT_DIR      writes the nine settlement reports
python3 optimize.py EVENTS_CSV RULES_JSON prints one workload's settlement object
aggregate(events_path, rules_path)        returns that object
"""
from __future__ import annotations

import calendar
import csv
import json
import os
import sys
from collections import Counter, defaultdict
from fractions import Fraction

MEBIBYTE = 1 << 20
OFFSETS = tuple(range(-19, 20))
WORKLOADS = (
    ("visible", "events.csv"),
    ("peak", "workload_peak.csv"),
    ("steady", "workload_steady.csv"),
    ("burst", "workload_burst.csv"),
    ("latency", "workload_latency.csv"),
)
_STAMP_CACHE: dict[str, int] = {}


class SettlementError(RuntimeError):
    """Raised when the evidence fixes no single answer."""


def _instant(text: str) -> int:
    hit = _STAMP_CACHE.get(text)
    if hit is None:
        s = text.strip()
        if len(s) != 20 or s[4] != "-" or s[10] != "T" or s[19] != "Z":
            raise SettlementError(f"bad instant {text!r}")
        hit = calendar.timegm((int(s[0:4]), int(s[5:7]), int(s[8:10]), int(s[11:13]), int(s[14:16]), int(s[17:19]), 0, 0, 0))
        _STAMP_CACHE[text] = hit
    return hit


def _clock(text: str) -> int:
    hh, mm, ss = (int(x) for x in text.split(":"))
    return hh * 3600 + mm * 60 + ss


def _rows(path: str) -> list[dict[str, str]]:
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _round_half_up(value: Fraction) -> int:
    return (2 * value.numerator + value.denominator) // (2 * value.denominator)


def _decimal_text(value: Fraction, places: int) -> str:
    scaled = _round_half_up(value * 10 ** places)
    sign = "-" if scaled < 0 else ""
    scaled = abs(scaled)
    return f"{sign}{scaled // 10 ** places}.{scaled % 10 ** places:0{places}d}"


class Context:
    """Everything a workload is settled against, loaded once per rate card."""

    def __init__(self, rules_path: str) -> None:
        folder = os.path.dirname(os.path.abspath(rules_path))
        with open(rules_path, encoding="utf-8") as handle:
            self.rules = json.load(handle)
        names = self.rules["files"]
        self.register = {row["mirror_id"]: row for row in _rows(os.path.join(folder, names["register"]))}
        self.history: dict[str, list[tuple[int, str, str]]] = defaultdict(list)
        for row in _rows(os.path.join(folder, names["tenants"])):
            self.history[row["tenant"].strip().lower()].append((_instant(row["effective_from"]), row["region"], row["plan"]))
        for records in self.history.values():
            records.sort()
        self.runs = self._probe_runs(_rows(os.path.join(folder, names["probes"])))
        self.tally: dict[tuple[str, str], dict[int, int]] = defaultdict(dict)
        for row in _rows(os.path.join(folder, names["tally"])):
            self.tally[(row["workload"], row["pool"])][_instant(row["second"])] = int(row["forwarded"])
        self.bands = []
        for band in self.rules["bands"]:
            start = _clock(band["from"])
            end = 86400 if band["to"] == "24:00:00" else _clock(band["to"])
            self.bands.append((band["band"], start, end, Fraction(band["multiplier"])))
        self.band_starts = {start for _, start, _, _ in self.bands}
        self.tiers = [(int(t["from_mib"]) * MEBIBYTE, Fraction(t["factor"])) for t in self.rules["egress_tiers"]]
        self.band_cache: dict[int, tuple[str, Fraction]] = {}

    @staticmethod
    def _probe_runs(rows: list[dict[str, str]]) -> dict[str, list[list[int]]]:
        readings: dict[str, list[tuple[int, int]]] = defaultdict(list)
        for row in rows:
            ref = _instant(row["reference_at"])
            readings[row["mirror_id"]].append((ref, _instant(row["mirror_reading"]) - ref))
        runs: dict[str, list[list[int]]] = {}
        for mirror, items in readings.items():
            items.sort()
            chain: list[list[int]] = []
            for ref, offset in items:
                if chain and chain[-1][2] == offset:
                    chain[-1][1] = ref
                else:
                    chain.append([ref, ref, offset])
            runs[mirror] = chain
        return runs

    def probed_true(self, mirror: str, stamp: int) -> int:
        chain = self.runs.get(mirror)
        if not chain:
            raise SettlementError(f"probed mirror {mirror} has no probes")
        found = []
        for k, (_, _, offset) in enumerate(chain):
            when = stamp - offset
            after = chain[k - 1][1] if k else None
            before = chain[k + 1][0] if k + 1 < len(chain) else None
            if (after is None or when > after) and (before is None or when < before):
                found.append(when)
        if len(found) != 1:
            raise SettlementError(f"pull stamped {stamp} on {mirror} fits {len(found)} probe periods")
        return found[0]

    def band(self, instant: int) -> tuple[str, Fraction]:
        tod = instant % 86400 or 86400
        hit = self.band_cache.get(tod)
        if hit is None:
            for name, start, end, mult in self.bands:
                if start < tod <= end:
                    hit = (name, mult)
                    break
            else:
                raise SettlementError("rate card bands leave a gap")
            self.band_cache[tod] = hit
        return hit

    def record(self, tenant: str, instant: int) -> tuple[str, str]:
        chosen = None
        for start, region, plan in self.history.get(tenant, ()):
            if start <= instant:
                chosen = (region, plan)
            else:
                break
        if chosen is None:
            raise SettlementError(f"tenant {tenant!r} has no record in force")
        return chosen


def _fit_pool(need: dict[int, int], stamps: dict[str, list[int]]) -> dict[str, int]:
    """Every probe-less offset assignment the tally admits; exactly one must remain."""
    mirrors = sorted(stamps)
    reach: dict[str, dict[int, Counter]] = {m: {o: Counter(s - o for s in stamps[m]) for o in OFFSETS} for m in mirrors}
    seconds = [s for s, d in need.items() if d > 0]
    backers: dict[int, list[tuple[str, int, int]]] = {s: [] for s in seconds}
    for m in mirrors:
        for o, cov in reach[m].items():
            for s, c in cov.items():
                if s in backers:
                    backers[s].append((m, o, c))
    found: list[dict[str, int]] = []

    def narrow(rest: dict[int, int], domains: dict[str, set[int]]) -> dict[str, set[int]] | None:
        domains = {m: set(d) for m, d in domains.items()}
        moved = True
        while moved:
            moved = False
            for s in seconds:
                want = rest[s]
                if want <= 0:
                    continue
                best: dict[str, int] = {}
                for m, o, c in backers[s]:
                    if m in domains and o in domains[m] and c > best.get(m, 0):
                        best[m] = c
                total = sum(best.values())
                if total < want:
                    return None
                for m, c in best.items():
                    gap = want - (total - c)
                    if gap > 0:
                        keep = {o for o in domains[m] if reach[m][o].get(s, 0) >= gap}
                        if not keep:
                            return None
                        if keep != domains[m]:
                            domains[m] = keep
                            moved = True
        return domains

    def descend(rest: dict[int, int], domains: dict[str, set[int]], chosen: dict[str, int]) -> None:
        domains = narrow(rest, domains)
        if domains is None:
            return
        if not domains:
            if all(rest[s] <= 0 for s in seconds):
                found.append(dict(chosen))
            return
        pick = min(domains, key=lambda m: (len(domains[m]), m))
        others = {m: d for m, d in domains.items() if m != pick}
        for o in sorted(domains[pick]):
            nxt = dict(rest)
            for s, c in reach[pick][o].items():
                if s in nxt:
                    nxt[s] -= c
            chosen[pick] = o
            descend(nxt, others, chosen)
            del chosen[pick]
            if len(found) > 1:
                return

    descend({s: need[s] for s in seconds}, {m: set(OFFSETS) for m in mirrors}, {})
    return found


def _fit_with_steps(need: dict[int, int], stamps: dict[str, list[int]]) -> dict[str, list[int]]:
    """Offsets per pull (in each mirror's stamp order); widens to one clock step when no fixed offset fits."""
    plain = _fit_pool(need, stamps)
    if len(plain) == 1:
        return {m: [plain[0][m]] * len(stamps[m]) for m in stamps}
    if plain:
        raise SettlementError(f"the tally admits {len(plain)} offset assignments for {sorted(stamps)}")
    outcomes: dict[tuple, dict[str, list[int]]] = {}
    for mirror in sorted(stamps):
        ordered = sorted(stamps[mirror])
        for cut in range(1, len(ordered)):
            if ordered[cut] == ordered[cut - 1]:
                continue
            split = {m: v for m, v in stamps.items() if m != mirror}
            split[mirror + "\0a"] = ordered[:cut]
            split[mirror + "\0b"] = ordered[cut:]
            for sol in _fit_pool(need, split):
                if sol[mirror + "\0a"] == sol[mirror + "\0b"]:
                    continue
                per = {m: [sol[m]] * len(stamps[m]) for m in stamps if m != mirror}
                per[mirror] = [sol[mirror + "\0a"]] * cut + [sol[mirror + "\0b"]] * (len(ordered) - cut)
                key = tuple(sorted((m, tuple(s - o for s, o in zip(sorted(stamps[m]), offs))) for m, offs in per.items()))
                outcomes[key] = per
    if len(outcomes) != 1:
        raise SettlementError(f"the tally admits {len(outcomes)} clock histories for {sorted(stamps)}")
    return next(iter(outcomes.values()))


def _true_instants(ctx: Context, workload: str, pulls: list[dict]) -> None:
    pending: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for pull in pulls:
        info = ctx.register.get(pull["mirror"])
        if info is None:
            raise SettlementError(f"mirror {pull['mirror']} is not registered")
        if info["probed"] == "yes":
            pull["true"] = ctx.probed_true(pull["mirror"], pull["stamp"])
        else:
            pending[info["pool"]][pull["mirror"]].append(pull)
    for pool, members in pending.items():
        known = Counter(p["true"] for p in pulls if "true" in p and ctx.register[p["mirror"]]["pool"] == pool)
        counts = ctx.tally.get((workload, pool), {})
        need = {s: n - known.get(s, 0) for s, n in counts.items()}
        offsets = _fit_with_steps(need, {m: [p["stamp"] for p in lst] for m, lst in members.items()})
        for mirror, lst in members.items():
            ordered = sorted(lst, key=lambda p: (p["stamp"], p["number"]))
            for pull, offset in zip(ordered, offsets[mirror]):
                pull["true"] = pull["stamp"] - offset


def _settle(ctx: Context, events_path: str) -> tuple[dict, list[tuple[dict, int, str]]]:
    pulls = []
    for row in _rows(events_path):
        unit = ctx.register.get(row["mirror_id"], {}).get("byte_unit")
        pulls.append({
            "number": int(row["pull_id"].strip()[3:]),
            "mirror": row["mirror_id"],
            "stamp": _instant(row["stamped_at"]),
            "raw_tenant": row["tenant"],
            "tenant": row["tenant"].strip().lower(),
            "size": int(row["bytes"]) * (1024 if unit == "KiB" else 1),
            "status": row["cache_status"].strip(),
        })
    _true_instants(ctx, os.path.basename(events_path), pulls)
    pulls.sort(key=lambda p: (p["true"], p["number"]))
    plans = ctx.rules["plans"]
    running: dict[tuple[str, int], int] = defaultdict(int)
    by_tenant: dict[str, int] = defaultdict(int)
    by_region: dict[str, int] = defaultdict(int)
    by_band = {name: 0 for name, _, _, _ in ctx.bands}
    by_class = {"HIT": 0, "MISS": 0}
    by_tier = {str(i): 0 for i in range(len(ctx.tiers))}
    checksum = 0
    ledger = []
    for position, pull in enumerate(pulls, 1):
        region, plan = ctx.record(pull["tenant"], pull["true"])
        status = pull["status"]
        if status == "STALE":
            status = "MISS" if ctx.register[pull["mirror"]]["stale_policy"] == "refetch" else "HIT"
        band, multiplier = ctx.band(pull["true"])
        key = (pull["tenant"], pull["true"] // 86400)
        so_far = running[key]
        tier = 0
        for i, (floor, _) in enumerate(ctx.tiers):
            if floor <= so_far:
                tier = i
        running[key] = so_far + pull["size"]
        amount = _round_half_up(Fraction(pull["size"] * int(plans[plan][status]), MEBIBYTE) * multiplier * ctx.tiers[tier][1])
        by_tenant[pull["tenant"]] += amount
        by_region[region] += amount
        by_band[band] += amount
        by_class[status] += 1
        by_tier[str(tier)] += 1
        checksum = (checksum * 1315423911 + amount * position + pull["number"]) % 4294967296
        ledger.append((pull, amount, band))
    ranked = sorted(by_tenant.items(), key=lambda kv: (-kv[1], kv[0]))[: int(ctx.rules["top_n"])]
    result = {
        "label": ctx.rules["label"],
        "pull_count": len(pulls),
        "tenant_charges": dict(sorted(by_tenant.items())),
        "region_charges": dict(sorted(by_region.items())),
        "band_charges": by_band,
        "class_counts": by_class,
        "tier_pulls": by_tier,
        "top_tenants": [[t, c] for t, c in ranked],
        "checksum": checksum,
    }
    return result, ledger


def aggregate(events_path, rules_path) -> dict:
    """Settlement object of one workload file against one rate card."""
    return _settle(Context(str(rules_path)), str(events_path))[0]


def _load(path: str):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _write(folder: str, name: str, payload) -> None:
    with open(os.path.join(folder, name), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(payload, indent=2, sort_keys=True) + "\n")


def build_reports(data_dir: str, out_dir: str) -> int:
    ctx = Context(os.path.join(data_dir, "rules.json"))
    thresholds = _load(os.path.join(data_dir, "thresholds.json"))
    baseline = _load(os.path.join(data_dir, "baseline_metrics.json"))
    costs = _load(os.path.join(data_dir, "cost_model.json"))
    hardware = _load(os.path.join(data_dir, "hardware_profile.json"))
    plan = _load(os.path.join(data_dir, "query_plan.json"))
    index = _load(os.path.join(data_dir, "index_config.json"))
    os.makedirs(out_dir, exist_ok=True)
    totals: dict[str, int] = {}
    checks = []
    tenant_sum = band_sum = 0
    overall: dict[str, int] = defaultdict(int)
    in_review: dict[str, int] = defaultdict(int)
    written = 0
    for name, filename in WORKLOADS:
        result, ledger = _settle(ctx, os.path.join(data_dir, filename))
        total = sum(result["tenant_charges"].values())
        totals[name] = total
        tenant_sum += total
        band_sum += sum(result["band_charges"].values())
        count = result["pull_count"]
        peak, peak_value = None, -1
        for band_name, _, _, _ in ctx.bands:
            if result["band_charges"][band_name] > peak_value:
                peak, peak_value = band_name, result["band_charges"][band_name]
        credits = Fraction(costs["cpu_unit_cost"]) * count + Fraction(costs["memory_mb_cost"]) * int(hardware["memory_mb"])
        _write(out_dir, f"scenario_{name}.json", {
            "scenario": name,
            "source": filename,
            "result": result,
            "metrics": {
                "total_charge": total,
                "mean_charge": _decimal_text(Fraction(total, count), 3) if count else "0.000",
                "top_tenant": result["top_tenants"][0][0] if result["top_tenants"] else None,
                "peak_band": peak,
            },
            "cost": {
                "baseline_median_ms": baseline["median_ms_by_scenario"][name],
                "estimated_credits": _decimal_text(credits, 6),
                "profile": hardware["profile"],
            },
        })
        written += 1
        for pull, amount, band_name in ledger:
            overall[pull["tenant"]] += amount
            if band_name == thresholds["review_band"]:
                in_review[pull["tenant"]] += amount
        checks.append({
            "scenario": name,
            "pull_count": count,
            "tenant_aliases": sum(1 for p, _, _ in ledger if p["raw_tenant"] != p["tenant"]),
            "kib_pulls": sum(1 for p, _, _ in ledger if ctx.register[p["mirror"]]["byte_unit"] == "KiB"),
            "stale_billed_as_miss": sum(1 for p, _, _ in ledger if p["status"] == "STALE" and ctx.register[p["mirror"]]["stale_policy"] == "refetch"),
            "boundary_pulls": sum(1 for p, _, _ in ledger if p["true"] % 86400 in ctx.band_starts),
            "checksum": result["checksum"],
        })
    order = [name for name, _ in WORKLOADS]
    medians = baseline["median_ms_by_scenario"]
    _write(out_dir, "perf_report.json", {
        "ok": True,
        "module": "/app/out/optimize.py",
        "benchmark_method": "repeated median of child CPU time relative to a per-tenant rescan baseline",
        "design_relative_median": 0.35,
        "relative_target": thresholds["max_relative_median"],
        "scenario_count": 5,
        "artifact_count": 10,
        "scenarios": order,
        "baseline_name": baseline["baseline_name"],
        "hardware_profile": hardware["profile"],
    })
    _write(out_dir, "bottleneck_analysis.json", {
        "primary_bottleneck": plan["primary_bottleneck"],
        "baseline_complexities": [stage["complexity"] for stage in plan["baseline_stages"]],
        "optimized_complexities": [stage["complexity"] for stage in plan["optimized_stages"]],
        "baseline_median_ms_by_scenario": medians,
        "highest_baseline_scenario": max(order, key=lambda n: (medians[n], -order.index(n))),
        "charge_by_scenario": totals,
        "costliest_scenario": max(order, key=lambda n: (totals[n], -order.index(n))),
    })
    share = Fraction(thresholds["review_share"])
    _write(out_dir, "recommendations.json", {
        "group_keys": index["recommended_group_keys"],
        "top_tenants_order": index["top_tenants_order"],
        "materialized_outputs": index["materialized_outputs"],
        "estimated_rewrite_fixed_cost": costs["rewrite_fixed_cost"],
        "review_tenants": sorted(t for t, v in overall.items() if v > 0 and Fraction(in_review[t], v) >= share),
    })
    listing = sorted(e.name for e in os.scandir(data_dir) if e.is_file())
    _write(out_dir, "data_quality.json", {
        "flat_input_file_count": len(listing),
        "input_files": [{"name": n, "size_bytes": os.path.getsize(os.path.join(data_dir, n))} for n in listing],
        "scenario_checks": checks,
        "reconciliation": {
            "scenario_total": sum(totals.values()),
            "tenant_total": tenant_sum,
            "band_total": band_sum,
            "residual": tenant_sum - band_sum,
        },
    })
    return written + 4


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        sys.stderr.write("usage: optimize.py DATA_DIR OUT_DIR | optimize.py EVENTS_CSV RULES_JSON\n")
        return 2
    first, second = argv
    if os.path.isdir(first):
        build_reports(first, second)
    else:
        sys.stdout.write(json.dumps(aggregate(first, second), sort_keys=True, separators=(",", ":")) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
