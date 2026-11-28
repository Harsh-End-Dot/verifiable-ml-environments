#!/usr/bin/env python3
"""Fraud alert evaluation over one period of scoring-fleet exports.

Run as `python3 transform.py DATA_DIR OUT_DIR`. When this file is run as the
reference installer (no arguments, under its own name) it copies itself to
/app/out/transform.py and runs once on /app/data.
"""
import bisect
import calendar
import csv
import json
import os
import shutil
import sys
import time

REPORT_NAMES = (
    "normalized.jsonl", "summary.json", "data_quality.json", "product_summary.json",
    "region_central.json", "region_east.json", "region_north.json", "region_south.json",
    "region_west.json", "segment_consumer.json", "segment_corporate.json",
    "segment_enterprise.json", "segment_smb.json",
)
REGION_NAMES = ("central", "east", "north", "south", "west")
SEGMENT_NAMES = ("consumer", "corporate", "enterprise", "smb")
OFFSET_LOW, OFFSET_HIGH = -19, 19
MAX_CHANGES = 3


class FitError(Exception):
    pass


def parse_instant(text):
    return calendar.timegm(time.strptime(text.strip(), "%Y-%m-%dT%H:%M:%SZ"))


def format_instant(seconds):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(seconds))


def load_csv(folder, name):
    with open(os.path.join(folder, name), encoding="utf-8", newline="") as handle:
        return [{k.strip(): (v if v is not None else "") for k, v in row.items()} for row in csv.DictReader(handle)]


def ppm(numerator, denominator):
    """Parts per million, half to even, None for an empty denominator."""
    if not denominator:
        return None
    whole, rest = divmod(numerator * 1_000_000, denominator)
    twice = rest * 2
    if twice > denominator or (twice == denominator and whole % 2):
        whole += 1
    return whole


# ---------------------------------------------------------------- offsets

class PoolEvidence:
    """Tally boundaries of one pool and the stamps that can fall on either side."""

    def __init__(self, node_ids, stamps_by_node, tally, probes):
        self.nodes = sorted(node_ids)
        self.stamps = {n: sorted(stamps_by_node.get(n, [])) for n in self.nodes}
        self.probes = probes
        minutes = sorted(tally)
        running = 0
        cumulative = {}
        for m in minutes:
            cumulative[m] = running
            running += tally[m]
        self.total = running
        marks = minutes
        all_stamps = sorted(s for n in self.nodes for s in self.stamps[n])
        if len(all_stamps) != running:
            raise FitError("tally total differs from the pool's scored events")
        # constraint per boundary b: events with b-19 <= s <= b+18 are open
        self.bounds = {}
        for n in self.nodes:
            for s in self.stamps[n]:
                b = ((s + 19) // 60) * 60
                if b - 19 <= s <= b + 18:
                    self.bounds.setdefault(b, {}).setdefault(n, []).append(s - b)
        self.need = {}
        for b, per in self.bounds.items():
            for lst in per.values():
                lst.sort()
            before = bisect.bisect_left(marks, b)
            counted = cumulative[marks[before]] if before < len(marks) else running
            certain = bisect.bisect_left(all_stamps, b - 19)
            self.need[b] = counted - certain
            if not 0 <= self.need[b] <= sum(len(v) for v in per.values()):
                raise FitError("tally inconsistent at %s" % format_instant(b))
        self.check_closed(marks, cumulative, all_stamps)
        self.node_bounds = {n: [] for n in self.nodes}
        for b, per in self.bounds.items():
            for n in per:
                self.node_bounds[n].append(b)

    def check_closed(self, marks, cumulative, all_stamps):
        for m in marks:
            if m in self.bounds:
                continue
            if bisect.bisect_left(all_stamps, m - 19) != cumulative[m] or bisect.bisect_left(all_stamps, m + 19) != cumulative[m]:
                raise FitError("tally contradicts stamps at %s" % format_instant(m))

    def probe_window(self, node):
        lo, hi = OFFSET_LOW, OFFSET_HIGH
        for (_reading, a, b) in self.probes.get(node, []):
            lo, hi = max(lo, a), min(hi, b)
        return lo, hi


def before_count(ds, value):
    return bisect.bisect_right(ds, value - 1)


def propagate(ev, dom, free, queue):
    """Bounds consistency on every tally boundary; returns False on a wipe-out."""
    pending = set(queue)
    work = list(queue)
    while work:
        b = work.pop()
        pending.discard(b)
        per = ev.bounds[b]
        lows = {}
        highs = {}
        for n, ds in per.items():
            lo, hi = (OFFSET_LOW, OFFSET_HIGH) if n == free else dom[n]
            lows[n] = before_count(ds, lo)
            highs[n] = before_count(ds, hi)
        sum_lo = sum(lows.values())
        sum_hi = sum(highs.values())
        need = ev.need[b]
        if need < sum_lo or need > sum_hi:
            return False
        for n, ds in per.items():
            if n == free:
                continue
            lo, hi = dom[n]
            want_lo = need - (sum_hi - highs[n])
            want_hi = need - (sum_lo - lows[n])
            new_lo, new_hi = lo, hi
            if want_lo > 0:
                new_lo = max(lo, ds[want_lo - 1] + 1) if want_lo <= len(ds) else hi + 1
            if want_hi < len(ds):
                new_hi = min(hi, ds[want_hi]) if want_hi >= 0 else lo - 1
            if new_lo > new_hi:
                return False
            if (new_lo, new_hi) != (lo, hi):
                dom[n] = (new_lo, new_hi)
                for other in ev.node_bounds[n]:
                    if other not in pending:
                        pending.add(other)
                        work.append(other)
    return True


def history_count(ev, node, residual, changes):
    """Count per-stamp offset sequences of `node` with exactly `changes` changes.

    A state is (offset, changes used, open-boundary count). Returns the count
    capped at 2 and, when it is 1, the offsets stamp by stamp."""
    stamps = ev.stamps[node]
    limit = {}
    for (reading, a, b) in ev.probes.get(node, []):
        idx = max(0, bisect.bisect_right(stamps, reading) - 1)
        lo, hi = limit.get(idx, (OFFSET_LOW, OFFSET_HIGH))
        limit[idx] = (max(lo, a), min(hi, b))
    groups = []
    for s in stamps:
        b = ((s + 19) // 60) * 60
        groups.append((b, s - b) if b - 19 <= s <= b + 18 else None)
    n = len(stamps)

    def advance(i, prev_p, value):
        """Stored count after stamp i takes `value`, or None if a boundary fails."""
        grp = groups[i]
        if grp is None:
            return 0
        opens = i == 0 or groups[i - 1] is None or groups[i - 1][0] != grp[0]
        p = (0 if opens else prev_p) + (1 if value >= grp[1] + 1 else 0)
        closes = i + 1 == n or groups[i + 1] is None or groups[i + 1][0] != grp[0]
        if closes:
            return 0 if p == residual.get(grp[0], 0) else None
        return p

    values = range(OFFSET_LOW, OFFSET_HIGH + 1)
    tables = []
    layer = {}
    for i in range(n):
        lo, hi = limit.get(i, (OFFSET_LOW, OFFSET_HIGH))
        new = {}
        if i == 0:
            for o in values:
                if lo <= o <= hi:
                    q = advance(0, 0, o)
                    if q is not None:
                        new[(o, 0, q)] = 1
        else:
            totals = {}
            for (o, j, p), c in layer.items():
                totals[(j, p)] = totals.get((j, p), 0) + c
            for o in values:
                if not lo <= o <= hi:
                    continue
                for (j, p), tot in totals.items():
                    stay = layer.get((o, j, p), 0)
                    for jj, c in ((j, stay), (j + 1, tot - stay)):
                        if c <= 0 or jj > changes:
                            continue
                        q = advance(i, p, o)
                        if q is None:
                            continue
                        key = (o, jj, q)
                        new[key] = new.get(key, 0) + c
        tables.append(new)
        layer = new
    finals = [(k, c) for k, c in layer.items() if k[1] == changes]
    count = min(2, sum(c for _, c in finals))
    if count != 1:
        return count, None
    key = next(k for k, c in finals if c)
    path = [key[0]]
    for i in range(n - 1, 0, -1):
        o, j, q = key
        prev = None
        for (po, pj, pp), c in tables[i - 1].items():
            if c and ((po == o and pj == j) or (po != o and pj == j - 1)) and advance(i, pp, o) == q:
                prev = (po, pj, pp)
                break
        if prev is None:
            raise FitError("offset history walk failed")
        key = prev
        path.append(prev[0])
    path.reverse()
    return 1, path


def recover_pool(ev):
    """Offsets per stamp for every node of the pool, fewest changes first."""
    base = {}
    for n in ev.nodes:
        base[n] = ev.probe_window(n)
        if base[n][0] > base[n][1]:
            raise FitError("probes of %s admit no offset" % n)
    for changes in range(0, MAX_CHANGES + 1):
        found = []
        candidates = [None] if changes == 0 else list(ev.nodes)
        for free in candidates:
            dom = dict(base)
            if not propagate(ev, dom, free, list(ev.bounds)):
                continue
            search(ev, dom, free, changes, found)
            if len(found) > 1:
                raise FitError("more than one offset history fits pool")
        if len(found) == 1:
            return found[0]
    raise FitError("no offset history fits pool")


def search(ev, dom, free, changes, found):
    open_nodes = [n for n in ev.nodes if n != free and dom[n][0] < dom[n][1]]
    if not open_nodes:
        fixed = {n: dom[n][0] for n in ev.nodes if n != free}
        if free is None:
            found.append({n: [v] * len(ev.stamps[n]) for n, v in fixed.items()})
            return
        residual = {}
        for b in ev.node_bounds[free]:
            per = ev.bounds[b]
            residual[b] = ev.need[b] - sum(before_count(ds, fixed[n]) for n, ds in per.items() if n != free)
        count, path = history_count(ev, free, residual, changes)
        if count >= 2:
            found.extend([None, None])
        elif count == 1:
            sol = {n: [v] * len(ev.stamps[n]) for n, v in fixed.items()}
            sol[free] = path
            found.append(sol)
        return
    pick = min(open_nodes, key=lambda n: (dom[n][1] - dom[n][0], n))
    lo, hi = dom[pick]
    for v in range(lo, hi + 1):
        trial = dict(dom)
        trial[pick] = (v, v)
        if propagate(ev, trial, free, ev.node_bounds[pick]):
            search(ev, trial, free, changes, found)
            if len(found) > 1:
                return


# ---------------------------------------------------------------- pipeline

def run(data_dir, out_dir):
    period = json.load(open(os.path.join(data_dir, "period.json"), encoding="utf-8"))
    node_rows = load_csv(data_dir, "nodes.csv")
    pool_of = {r["node_id"].strip(): r["pool_id"].strip() for r in node_rows}
    product_names = {r["product_code"].strip().upper(): r["product_name"].strip() for r in load_csv(data_dir, "card_products.csv")}
    account_home = {}
    for r in load_csv(data_dir, "accounts.csv"):
        account_home[r["account_id"].strip()] = (r["region"].strip().lower(), r["segment"].strip().lower())
    alias_rows = {}
    for r in load_csv(data_dir, "account_aliases.csv"):
        alias_rows.setdefault(r["account_ref"].strip(), []).append((parse_instant(r["effective_utc"]), r["account_id"].strip()))
    rollout = {}
    for r in load_csv(data_dir, "model_rollout.csv"):
        rollout.setdefault(r["pool_id"].strip(), []).append(
            (parse_instant(r["effective_utc"]), r["model_version"].strip(), int(r["threshold"].strip()), int(r["cooldown_s"].strip())))
    for lst in rollout.values():
        lst.sort()
    score_rows = load_csv(data_dir, "score_events.csv")
    governing = {}
    for r in score_rows:
        key = r["event_id"].strip()
        if key not in governing or int(r["attempt"]) > int(governing[key]["attempt"]):
            governing[key] = r

    # offsets from probes and the per-minute tally
    probes = {}
    for r in load_csv(data_dir, "clock_probes.csv"):
        reading = parse_instant(r["node_reading"])
        probes.setdefault(r["node_id"].strip(), []).append(
            (reading, reading - parse_instant(r["received_utc"]), reading - parse_instant(r["sent_utc"])))
    tallies = {}
    for r in load_csv(data_dir, "feature_fetch_tally.csv"):
        tallies.setdefault(r["pool_id"].strip(), {})[parse_instant(r["minute_utc"])] = int(r["fetches"])
    stamps = {}
    for eid, r in governing.items():
        node = r["node_id"].strip()
        if node in pool_of:
            stamps.setdefault(pool_of[node], {}).setdefault(node, []).append(parse_instant(r["node_stamp"]))
    true_of = {}
    for pool in sorted(set(pool_of.values())):
        members = [n for n, p in pool_of.items() if p == pool]
        ev = PoolEvidence(members, stamps.get(pool, {}), tallies.get(pool, {}),
                          {n: probes.get(n, []) for n in members})
        offsets = recover_pool(ev)
        for n in members:
            seq = ev.stamps[n]
            for idx, s in enumerate(seq):
                true_of[(n, s)] = s - offsets[n][idx]

    reasons = {"bad_score": 0, "no_model": 0, "orphan_account": 0, "unknown_node": 0, "unknown_product": 0}
    rejected_rows = 0
    events = []
    for eid, r in governing.items():
        problems = set()
        raw_score = r["score"].strip()
        score = int(raw_score) if raw_score.isdigit() and int(raw_score) <= 999 else None
        if score is None:
            problems.add("bad_score")
        product = r["product_code"].strip().upper()
        if product not in product_names:
            problems.add("unknown_product")
        node = r["node_id"].strip()
        version = account = None
        if node not in pool_of:
            problems.add("unknown_node")
        else:
            instant = true_of[(node, parse_instant(r["node_stamp"]))]
            live = [v for v in rollout.get(pool_of[node], []) if v[0] <= instant]
            if live:
                version = live[-1]
            else:
                problems.add("no_model")
            ref = r["account_ref"].strip()
            in_force = [a for a in alias_rows.get(ref, []) if a[0] <= instant]
            if in_force:
                target = max(in_force)[1]
                account = target if target in account_home else None
            elif ref in account_home:
                account = ref
            if account is None:
                problems.add("orphan_account")
        if problems:
            rejected_rows += 1
            for p in problems:
                reasons[p] += 1
            continue
        events.append({"event_id": eid, "node": node, "pool": pool_of[node], "t": instant, "version": version,
                       "account": account, "product": product, "amount": int(r["amount_cents"]), "score": score})

    events.sort(key=lambda e: (e["t"], e["event_id"]))
    last_alert = {}
    for e in events:
        _eff, _name, threshold, cooldown = e["version"]
        if e["score"] <= threshold:
            e["decision"] = "clear"
            continue
        prior = last_alert.get(e["account"])
        if prior and e["t"] < prior[0] + prior[1]:
            e["decision"] = "suppressed"
        else:
            e["decision"] = "alert"
            last_alert[e["account"]] = (e["t"], cooldown)

    cutoff = parse_instant(period["label_cutoff"])
    journal = []
    late = 0
    with open(os.path.join(data_dir, "label_journal.jsonl"), encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            entry = json.loads(line)
            when = parse_instant(entry["recorded_utc"])
            if when >= cutoff:
                late += 1
            else:
                journal.append((when, entry["entry_id"], entry))
    journal.sort(key=lambda x: (x[0], x[1]))
    known = {e["event_id"] for e in events}
    label = {}
    unmatched = 0
    for _w, _i, entry in journal:
        if entry["event_id"] not in known:
            unmatched += 1
        elif entry["action"] == "reverse":
            label.pop(entry["event_id"], None)
        else:
            label[entry["event_id"]] = int(entry["fraud_cents"])
    for e in events:
        e["fraud_cents"] = label.get(e["event_id"], 0)
        e["label"] = "fraud" if e["event_id"] in label else "legit"
        alerted = e["decision"] == "alert"
        e["outcome"] = {(True, True): "tp", (True, False): "fp", (False, True): "fn", (False, False): "tn"}[(alerted, e["label"] == "fraud")]

    def tallies_of(group):
        t = dict.fromkeys(("events", "alerts", "suppressed", "tp", "fp", "fn", "tn", "fraud_cents", "caught_cents"), 0)
        for e in group:
            t["events"] += 1
            t[e["outcome"]] += 1
            t["alerts"] += e["decision"] == "alert"
            t["suppressed"] += e["decision"] == "suppressed"
            t["fraud_cents"] += e["fraud_cents"]
            if e["outcome"] == "tp":
                t["caught_cents"] += e["fraud_cents"]
        t["precision_ppm"] = ppm(t["tp"], t["tp"] + t["fp"])
        t["recall_ppm"] = ppm(t["tp"], t["tp"] + t["fn"])
        t["dollar_recall_ppm"] = ppm(t["caught_cents"], t["fraud_cents"])
        return t

    reports = {}
    rows = []
    for e in events:
        home = account_home[e["account"]]
        rows.append(json.dumps({
            "account_id": e["account"], "amount_cents": e["amount"], "decision": e["decision"],
            "event_id": e["event_id"], "fraud_cents": e["fraud_cents"], "label": e["label"],
            "model_version": e["version"][1], "node_id": e["node"], "outcome": e["outcome"],
            "pool_id": e["pool"], "product_code": e["product"], "region": home[0], "score": e["score"],
            "segment": home[1], "true_utc": format_instant(e["t"]),
        }, sort_keys=True, separators=(",", ":")))
    reports["normalized.jsonl"] = "".join(r + "\n" for r in rows)
    for e in events:
        e["region"], e["segment"] = account_home[e["account"]]
    threshold_events = int(period["segment_min_events"])
    scope = [s for s in SEGMENT_NAMES if sum(1 for e in events if e["segment"] == s) >= threshold_events]
    summary = tallies_of(events)
    groups = {}
    for e in events:
        groups.setdefault("%s/%s" % (e["pool"], e["version"][1]), []).append(e)
    keep = ("events", "alerts", "suppressed", "tp", "fp", "fn", "tn")
    summary["by_model_version"] = {k: {f: tallies_of(v)[f] for f in keep} for k, v in sorted(groups.items())}
    summary["period_start"] = period["period_start"]
    summary["period_end"] = period["period_end"]
    summary["segments_in_scope"] = scope
    reports["summary.json"] = summary
    region_sum = 0
    for name in REGION_NAMES:
        chosen = [e for e in events if e["region"] == name]
        region_sum += len(chosen)
        body = {"in_scope": False}
        if chosen:
            body = tallies_of(chosen)
            body["accounts"] = len({e["account"] for e in chosen})
            body["in_scope"] = True
        body["region"] = name
        reports["region_%s.json" % name] = body
    for name in SEGMENT_NAMES:
        body = {"in_scope": False}
        if name in scope:
            chosen = [e for e in events if e["segment"] == name]
            body = tallies_of(chosen)
            body["accounts"] = len({e["account"] for e in chosen})
            body["in_scope"] = True
        body["segment"] = name
        reports["segment_%s.json" % name] = body
    products = []
    product_sum = 0
    for code in sorted(product_names):
        chosen = [e for e in events if e["product"] == code]
        product_sum += len(chosen)
        t = tallies_of(chosen)
        products.append({"product_code": code, "product_name": product_names[code],
                         **{f: t[f] for f in ("events", "alerts", "tp", "fp", "fn", "precision_ppm", "recall_ppm", "dollar_recall_ppm")}})
    reports["product_summary.json"] = {"products": products}
    duplicates = len(score_rows) - len(governing)
    reports["data_quality.json"] = {
        "duplicate_rows": duplicates, "late_label_entries": late, "rejected_by_reason": reasons,
        "rejected_rows": rejected_rows, "rows_read": len(score_rows), "unmatched_label_entries": unmatched,
        "reconciliation": {
            "accepted_events": len(events), "duplicate_rows": duplicates, "product_event_total": product_sum,
            "region_event_total": region_sum, "rejected_rows": rejected_rows, "rows_read": len(score_rows),
            "residual": len(score_rows) - len(events) - rejected_rows - duplicates,
        },
    }
    os.makedirs(out_dir, exist_ok=True)
    for name in REPORT_NAMES:
        body = reports[name]
        text = body if isinstance(body, str) else json.dumps(body, indent=2, sort_keys=True) + "\n"
        with open(os.path.join(out_dir, name), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        print("%s %d" % (name, len(text.encode("utf-8"))))


def main(argv):
    if len(argv) == 1 and os.path.basename(os.path.abspath(__file__)) == "solve.py":
        target = "/app/out/transform.py"
        os.makedirs("/app/out", exist_ok=True)
        shutil.copyfile(os.path.abspath(__file__), target)
        os.chmod(target, 0o755)
        run("/app/data", "/app/out")
        return 0
    data_dir = argv[1] if len(argv) > 1 else "/app/data"
    out_dir = argv[2] if len(argv) > 2 else "/app/out"
    try:
        run(data_dir, out_dir)
    except FitError as problem:
        print("offset recovery failed: %s" % problem, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
