#!/usr/bin/env python3
"""Evaluate one period of fraud-scoring fleet exports and write the reports."""

import bisect
import calendar
import collections
import csv
import json
import os
import re
import sys
import time

INSTANT_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})Z$")
DIGITS_RE = re.compile(r"^[0-9]+$")
OFFSET_LO = -19
OFFSET_HI = 19
REGIONS = ("central", "east", "north", "south", "west")
SEGMENTS = ("consumer", "corporate", "enterprise", "smb")
REASONS = ("bad_score", "no_model", "orphan_account", "unknown_node", "unknown_product")
SEARCH_BUDGET = 4000000


def parse_instant(text):
    m = INSTANT_RE.match(text.strip())
    if not m:
        raise ValueError("bad instant: %r" % (text,))
    y, mo, d, h, mi, s = (int(g) for g in m.groups())
    return calendar.timegm((y, mo, d, h, mi, s, 0, 0, 0))


def fmt_instant(ts):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))


def read_csv(path):
    with open(path, "r", encoding="utf-8", newline="") as fh:
        reader = csv.reader(fh)
        try:
            header = [c.strip() for c in next(reader)]
        except StopIteration:
            return []
        out = []
        for row in reader:
            if not row or (len(row) == 1 and row[0].strip() == ""):
                continue
            out.append(dict(zip(header, row)))
        return out


def ppm(num, den):
    if den == 0:
        return None
    neg = (num < 0) != (den < 0)
    n, d = abs(num) * 1000000, abs(den)
    q, r = divmod(n, d)
    if 2 * r > d or (2 * r == d and q % 2 == 1):
        q += 1
    return -q if neg else q


class Agg(object):
    __slots__ = ("events", "alerts", "suppressed", "tp", "fp", "fn", "tn",
                 "fraud_cents", "caught_cents", "accounts")

    def __init__(self):
        self.events = 0
        self.alerts = 0
        self.suppressed = 0
        self.tp = 0
        self.fp = 0
        self.fn = 0
        self.tn = 0
        self.fraud_cents = 0
        self.caught_cents = 0
        self.accounts = set()

    def add(self, rec):
        self.events += 1
        if rec["decision"] == "alert":
            self.alerts += 1
        elif rec["decision"] == "suppressed":
            self.suppressed += 1
        setattr(self, rec["outcome"], getattr(self, rec["outcome"]) + 1)
        self.fraud_cents += rec["fraud_cents"]
        if rec["outcome"] == "tp":
            self.caught_cents += rec["fraud_cents"]
        self.accounts.add(rec["account_id"])


def probe_intervals(probes):
    bounds = {}
    for row in probes:
        node = row["node_id"].strip()
        sent = parse_instant(row["sent_utc"])
        recv = parse_instant(row["received_utc"])
        reading = parse_instant(row["node_reading"])
        cur = bounds.get(node, (OFFSET_LO, OFFSET_HI))
        bounds[node] = (max(cur[0], reading - recv), min(cur[1], reading - sent))
    return bounds


def minute_hist(stamps, off):
    return collections.Counter(((s - off) // 60) * 60 for s in stamps)


def solve_pool(nodes_in_pool, stamps, candidates, target):
    """One offset assignment for a pool that reproduces its fetch tally exactly.

    Candidates are tried in the order given, so the first assignment found is
    the one closest to the clock register the caller prefers.
    """
    hist = {}
    cands = {}
    for node in nodes_in_pool:
        keep = []
        for off in candidates[node]:
            h = minute_hist(stamps[node], off)
            if all(c <= target.get(m, 0) for m, c in h.items()):
                hist[(node, off)] = h
                keep.append(off)
        cands[node] = keep
    order = sorted(nodes_in_pool, key=lambda n: (-len(stamps[n]), n))
    found = []
    steps = [0]

    def rec(i, acc, assign):
        if found or steps[0] > SEARCH_BUDGET:
            return
        if i == len(order):
            if acc == target:
                found.append(dict(assign))
            return
        node = order[i]
        for off in cands[node]:
            steps[0] += 1
            h = hist[(node, off)]
            if any(acc.get(m, 0) + c > target.get(m, 0) for m, c in h.items()):
                continue
            for m, c in h.items():
                acc[m] = acc.get(m, 0) + c
            assign.append((node, off))
            rec(i + 1, acc, assign)
            assign.pop()
            for m, c in h.items():
                acc[m] -= c
                if acc[m] == 0:
                    del acc[m]
            if found:
                return

    rec(0, {}, [])
    return found[0] if found else None


def determine_offsets(data_dir, node_pool, nominal, pool_stamps):
    bounds = probe_intervals(read_csv(os.path.join(data_dir, "clock_probes.csv")))
    register = {}
    reg_path = os.path.join(data_dir, "node_clock_register_final.json")
    if os.path.exists(reg_path):
        with open(reg_path, "r", encoding="utf-8") as fh:
            blob = json.load(fh)
        for node, off in (blob.get("offsets_s") or {}).items():
            register[node.strip()] = int(off)

    def interval(node):
        lo, hi = bounds.get(node, (OFFSET_LO, OFFSET_HI))
        return max(lo, OFFSET_LO), min(hi, OFFSET_HI)

    def preferred(node):
        lo, hi = interval(node)
        for value in (register.get(node), nominal.get(node)):
            if value is not None and lo <= value <= hi:
                return value
        if lo > hi:
            return register.get(node, nominal.get(node, 0))
        return lo if abs(lo) <= abs(hi) else hi

    tally = collections.defaultdict(dict)
    for row in read_csv(os.path.join(data_dir, "feature_fetch_tally.csv")):
        tally[row["pool_id"].strip()][parse_instant(row["minute_utc"])] = \
            int(row["fetches"].strip())

    offsets = {}
    for pool in sorted(set(node_pool.values())):
        nodes_in_pool = sorted(n for n, p in node_pool.items()
                               if p == pool and pool_stamps.get(n))
        if not nodes_in_pool:
            continue
        target = tally.get(pool, {})
        pref = dict((n, preferred(n)) for n in nodes_in_pool)
        combined = collections.Counter()
        for node in nodes_in_pool:
            combined.update(minute_hist(pool_stamps[node], pref[node]))
        if dict(combined) == target:
            offsets.update(pref)
            continue
        candidates = {}
        for node in nodes_in_pool:
            lo, hi = interval(node)
            candidates[node] = sorted(range(lo, hi + 1),
                                      key=lambda o: (abs(o - pref[node]), o))
        solution = solve_pool(nodes_in_pool, pool_stamps, candidates, target)
        offsets.update(solution if solution else pref)
    for node in node_pool:
        if node not in offsets:
            offsets[node] = preferred(node)
    return offsets


def main(argv):
    if len(argv) != 3:
        sys.stderr.write("usage: transform.py DATA_DIR OUT_DIR\n")
        return 2
    data_dir, out_dir = argv[1], argv[2]

    with open(os.path.join(data_dir, "period.json"), "r", encoding="utf-8") as fh:
        period = json.load(fh)
    period_start = period["period_start"].strip()
    period_end = period["period_end"].strip()
    label_cutoff = parse_instant(period["label_cutoff"])
    segment_min_events = int(period["segment_min_events"])

    node_pool, nominal = {}, {}
    for row in read_csv(os.path.join(data_dir, "nodes.csv")):
        node = row["node_id"].strip()
        node_pool[node] = row["pool_id"].strip()
        nominal[node] = int(row["nominal_offset_s"].strip())

    accounts = {}
    for row in read_csv(os.path.join(data_dir, "accounts.csv")):
        accounts[row["account_id"].strip()] = (row["region"].strip().lower(),
                                               row["segment"].strip().lower())

    alias_index = {}
    grouped = collections.defaultdict(list)
    for row in read_csv(os.path.join(data_dir, "account_aliases.csv")):
        grouped[row["account_ref"].strip()].append(
            (parse_instant(row["effective_utc"]), row["account_id"].strip()))
    for ref, items in grouped.items():
        items.sort()
        alias_index[ref] = ([i[0] for i in items], [i[1] for i in items])

    products = []
    product_names = {}
    for row in read_csv(os.path.join(data_dir, "card_products.csv")):
        code = row["product_code"].strip().upper()
        products.append(code)
        product_names[code] = row["product_name"].strip()
    products.sort()

    rollout_index = {}
    grouped = collections.defaultdict(list)
    for row in read_csv(os.path.join(data_dir, "model_rollout.csv")):
        grouped[row["pool_id"].strip()].append(
            (parse_instant(row["effective_utc"]), row["model_version"].strip(),
             int(row["threshold"].strip()), int(row["cooldown_s"].strip())))
    for pool, items in grouped.items():
        items.sort(key=lambda x: (x[0], x[1]))
        rollout_index[pool] = ([i[0] for i in items], items)

    rows = read_csv(os.path.join(data_dir, "score_events.csv"))
    rows_read = len(rows)
    governing = {}
    duplicate_rows = 0
    for row in rows:
        event_id = row["event_id"].strip()
        attempt = int(row["attempt"].strip())
        prev = governing.get(event_id)
        if prev is None:
            governing[event_id] = (attempt, row)
        else:
            duplicate_rows += 1
            if attempt > prev[0]:
                governing[event_id] = (attempt, row)

    pool_stamps = collections.defaultdict(list)
    for attempt, row in governing.values():
        node = row["node_id"].strip()
        if node in node_pool:
            pool_stamps[node].append(parse_instant(row["node_stamp"]))
    offsets = determine_offsets(data_dir, node_pool, nominal, pool_stamps)

    def resolve_account(ref, true_ts):
        index = alias_index.get(ref)
        if index is not None:
            pos = bisect.bisect_right(index[0], true_ts)
            if pos:
                return index[1][pos - 1]
        return ref

    def find_version(pool, true_ts):
        index = rollout_index.get(pool)
        if index is None:
            return None
        pos = bisect.bisect_right(index[0], true_ts)
        return index[1][pos - 1] if pos else None

    rejected_by_reason = dict((r, 0) for r in REASONS)
    rejected_rows = 0
    accepted = []
    for event_id in sorted(governing):
        row = governing[event_id][1]
        node = row["node_id"].strip()
        score_text = row["score"].strip()
        code = row["product_code"].strip().upper()
        defects = []
        if not DIGITS_RE.match(score_text) or int(score_text) > 999:
            defects.append("bad_score")
        if code not in product_names:
            defects.append("unknown_product")
        if node not in node_pool:
            defects.append("unknown_node")
            true_ts = version = account_id = None
        else:
            true_ts = parse_instant(row["node_stamp"]) - offsets[node]
            version = find_version(node_pool[node], true_ts)
            if version is None:
                defects.append("no_model")
            account_id = resolve_account(row["account_ref"].strip(), true_ts)
            if account_id not in accounts:
                defects.append("orphan_account")
        if defects:
            rejected_rows += 1
            for defect in defects:
                rejected_by_reason[defect] += 1
            continue
        region, segment = accounts[account_id]
        accepted.append({
            "account_id": account_id,
            "amount_cents": int(row["amount_cents"].strip()),
            "event_id": event_id,
            "node_id": node,
            "pool_id": node_pool[node],
            "product_code": code,
            "region": region,
            "score": int(score_text),
            "segment": segment,
            "true_ts": true_ts,
            "model_version": version[1],
            "threshold": version[2],
            "cooldown_s": version[3],
        })

    accepted.sort(key=lambda r: (r["true_ts"], r["event_id"]))

    cooling_until = {}
    for rec in accepted:
        if rec["score"] > rec["threshold"]:
            until = cooling_until.get(rec["account_id"])
            if until is not None and until > rec["true_ts"]:
                rec["decision"] = "suppressed"
            else:
                rec["decision"] = "alert"
                if rec["cooldown_s"] > 0:
                    end = rec["true_ts"] + rec["cooldown_s"]
                    if until is None or end > until:
                        cooling_until[rec["account_id"]] = end
        else:
            rec["decision"] = "clear"

    accepted_ids = set(r["event_id"] for r in accepted)
    entries = []
    late_label_entries = 0
    with open(os.path.join(data_dir, "label_journal.jsonl"), "r",
              encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            entry = json.loads(line)
            recorded = parse_instant(entry["recorded_utc"])
            if recorded >= label_cutoff:
                late_label_entries += 1
            else:
                entries.append((recorded, entry["entry_id"].strip(), entry))
    entries.sort(key=lambda x: (x[0], x[1]))
    labels = {}
    unmatched_label_entries = 0
    for recorded, entry_id, entry in entries:
        event_id = entry["event_id"].strip()
        if event_id not in accepted_ids:
            unmatched_label_entries += 1
            continue
        action = entry["action"].strip()
        if action in ("confirm", "reinstate"):
            labels[event_id] = ("fraud", int(entry["fraud_cents"]))
        elif action == "reverse":
            labels[event_id] = ("legit", 0)

    for rec in accepted:
        label, cents = labels.get(rec["event_id"], ("legit", 0))
        rec["label"] = label
        rec["fraud_cents"] = cents
        if rec["decision"] == "alert":
            rec["outcome"] = "tp" if label == "fraud" else "fp"
        else:
            rec["outcome"] = "fn" if label == "fraud" else "tn"

    total = Agg()
    by_version = collections.defaultdict(Agg)
    by_region = collections.defaultdict(Agg)
    by_segment = collections.defaultdict(Agg)
    by_product = collections.defaultdict(Agg)
    for rec in accepted:
        total.add(rec)
        by_version["%s/%s" % (rec["pool_id"], rec["model_version"])].add(rec)
        by_region[rec["region"]].add(rec)
        by_segment[rec["segment"]].add(rec)
        by_product[rec["product_code"]].add(rec)

    os.makedirs(out_dir, exist_ok=True)
    sizes = {}

    def write_json(name, value):
        text = json.dumps(value, indent=2, sort_keys=True) + "\n"
        with open(os.path.join(out_dir, name), "w", encoding="utf-8",
                  newline="") as fh:
            fh.write(text)
        sizes[name] = len(text.encode("utf-8"))

    size = 0
    with open(os.path.join(out_dir, "normalized.jsonl"), "w", encoding="utf-8",
              newline="") as fh:
        for rec in accepted:
            line = json.dumps({
                "account_id": rec["account_id"],
                "amount_cents": rec["amount_cents"],
                "decision": rec["decision"],
                "event_id": rec["event_id"],
                "fraud_cents": rec["fraud_cents"],
                "label": rec["label"],
                "model_version": rec["model_version"],
                "node_id": rec["node_id"],
                "outcome": rec["outcome"],
                "pool_id": rec["pool_id"],
                "product_code": rec["product_code"],
                "region": rec["region"],
                "score": rec["score"],
                "segment": rec["segment"],
                "true_utc": fmt_instant(rec["true_ts"]),
            }, sort_keys=True, separators=(",", ":")) + "\n"
            fh.write(line)
            size += len(line.encode("utf-8"))
    sizes["normalized.jsonl"] = size

    write_json("summary.json", {
        "alerts": total.alerts,
        "by_model_version": dict(
            (key, {
                "alerts": agg.alerts,
                "events": agg.events,
                "fn": agg.fn,
                "fp": agg.fp,
                "suppressed": agg.suppressed,
                "tn": agg.tn,
                "tp": agg.tp,
            }) for key, agg in by_version.items()),
        "caught_cents": total.caught_cents,
        "dollar_recall_ppm": ppm(total.caught_cents, total.fraud_cents),
        "events": total.events,
        "fn": total.fn,
        "fp": total.fp,
        "fraud_cents": total.fraud_cents,
        "period_end": period_end,
        "period_start": period_start,
        "precision_ppm": ppm(total.tp, total.tp + total.fp),
        "recall_ppm": ppm(total.tp, total.tp + total.fn),
        "segments_in_scope": [s for s in SEGMENTS
                              if by_segment[s].events >= segment_min_events],
        "suppressed": total.suppressed,
        "tn": total.tn,
        "tp": total.tp,
    })

    write_json("data_quality.json", {
        "duplicate_rows": duplicate_rows,
        "late_label_entries": late_label_entries,
        "reconciliation": {
            "accepted_events": total.events,
            "duplicate_rows": duplicate_rows,
            "product_event_total": sum(by_product[p].events for p in products),
            "region_event_total": sum(by_region[r].events for r in REGIONS),
            "rejected_rows": rejected_rows,
            "residual": rows_read - total.events - rejected_rows - duplicate_rows,
            "rows_read": rows_read,
        },
        "rejected_by_reason": rejected_by_reason,
        "rejected_rows": rejected_rows,
        "rows_read": rows_read,
        "unmatched_label_entries": unmatched_label_entries,
    })

    write_json("product_summary.json", {"products": [
        {
            "alerts": by_product[code].alerts,
            "dollar_recall_ppm": ppm(by_product[code].caught_cents,
                                     by_product[code].fraud_cents),
            "events": by_product[code].events,
            "fn": by_product[code].fn,
            "fp": by_product[code].fp,
            "precision_ppm": ppm(by_product[code].tp,
                                 by_product[code].tp + by_product[code].fp),
            "product_code": code,
            "product_name": product_names[code],
            "recall_ppm": ppm(by_product[code].tp,
                              by_product[code].tp + by_product[code].fn),
            "tp": by_product[code].tp,
        } for code in products]})

    def group_report(kind, name, agg, in_scope):
        if not in_scope:
            return {"in_scope": False, kind: name}
        return {
            "accounts": len(agg.accounts),
            "alerts": agg.alerts,
            "caught_cents": agg.caught_cents,
            "dollar_recall_ppm": ppm(agg.caught_cents, agg.fraud_cents),
            "events": agg.events,
            "fn": agg.fn,
            "fp": agg.fp,
            "fraud_cents": agg.fraud_cents,
            "in_scope": True,
            "precision_ppm": ppm(agg.tp, agg.tp + agg.fp),
            "recall_ppm": ppm(agg.tp, agg.tp + agg.fn),
            kind: name,
            "suppressed": agg.suppressed,
            "tn": agg.tn,
            "tp": agg.tp,
        }

    for region in REGIONS:
        agg = by_region[region]
        write_json("region_%s.json" % region,
                   group_report("region", region, agg, agg.events > 0))
    for segment in SEGMENTS:
        agg = by_segment[segment]
        write_json("segment_%s.json" % segment,
                   group_report("segment", segment, agg,
                                agg.events >= segment_min_events))

    order = ["normalized.jsonl", "summary.json", "data_quality.json",
             "product_summary.json"]
    order += ["region_%s.json" % r for r in REGIONS]
    order += ["segment_%s.json" % s for s in SEGMENTS]
    sys.stdout.write("".join("%s %d\n" % (n, sizes[n]) for n in order))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
