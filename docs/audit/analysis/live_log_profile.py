"""Read-only profile of backend/live_log.jsonl for the audit (Q_current_state_audit.md, risks 3, 8, 11).

Reads the log line by line; writes only docs/audit/analysis/live_log_profile.json.
Run from the repository root:  python -B docs/audit/analysis/live_log_profile.py
"""
import collections
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
LOG = REPO / "backend" / "live_log.jsonl"
OUT = Path(__file__).with_name("live_log_profile.json")

COORD_KEYS = {"lat", "lon", "latitude", "longitude", "point", "user", "user_id", "ip", "email", "phone"}

n = torn = 0
size = 0
by_source = collections.Counter()
by_day_source = collections.defaultdict(collections.Counter)      # issued -> source -> lines
locs_day_source = collections.defaultdict(set)                     # (issued, source) -> locations
top_keys = collections.Counter()
day_keys = collections.Counter()
coord_hits = collections.Counter()
versions = collections.defaultdict(set)                            # issued -> (methods, trained_through)
leads = collections.Counter()
has_q19 = collections.Counter()
order = []                                                         # (line_no, issued, source, location) for scheduled lines

with open(LOG, encoding="utf-8") as f:
    for i, line in enumerate(f):
        n += 1
        size += len(line.encode("utf-8"))
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            torn += 1
            continue
        src = rec.get("source", "<no source field>")
        iss = rec.get("issued")
        by_source[src] += 1
        by_day_source[iss][src] += 1
        locs_day_source[(iss, src)].add(rec.get("location"))
        top_keys.update(rec.keys())
        for k in rec:
            if k.lower() in COORD_KEYS:
                coord_hits[k] += 1
        versions[iss].add((json.dumps(rec.get("methods"), sort_keys=True), rec.get("trained_through")))
        for d in rec.get("days", []):
            day_keys.update(d.keys())
            leads[d.get("lead")] += 1
            has_q19["q19" in d] += 1
            for k in d:
                if k.lower() in COORD_KEYS:
                    coord_hits["days." + k] += 1
        if src == "scheduled":
            order.append((i + 1, iss, rec.get("location")))

# scheduled runs: consecutive scheduled lines with the same issued date form one run (file order)
runs = []
for line_no, iss, loc in order:
    if runs and runs[-1]["issued"] == iss and line_no - runs[-1]["last_line"] <= 40:
        runs[-1]["locations"].add(loc)
        runs[-1]["last_line"] = line_no
    else:
        runs.append({"issued": iss, "first_line": line_no, "last_line": line_no, "locations": {loc}})

out = {
    "file": str(LOG.relative_to(REPO)),
    "lines": n, "torn_lines": torn, "bytes": size, "mean_bytes_per_line": round(size / max(n, 1)),
    "lines_by_source": dict(by_source),
    "lines_by_issued_day_and_source": {d: dict(c) for d, c in sorted(by_day_source.items(), key=lambda x: str(x[0]))},
    "distinct_locations_by_issued_day_and_source": {f"{d}|{s}": len(v) for (d, s), v in sorted(locs_day_source.items(), key=lambda x: str(x[0]))},
    "scheduled_runs_in_file_order": [{"issued": r["issued"], "first_line": r["first_line"], "last_line": r["last_line"],
                                      "n_locations": len(r["locations"])} for r in runs],
    "top_level_keys": dict(top_keys),
    "day_level_keys": dict(day_keys),
    "identifying_or_coordinate_keys_found": dict(coord_hits),
    "model_versions_by_issued_day": {d: sorted(list(x) for x in v) for d, v in sorted(versions.items(), key=lambda x: str(x[0]))},
    "day_records_by_lead": {str(k): v for k, v in sorted(leads.items(), key=lambda x: str(x[0]))},
    "day_records_with_q19": {str(k): v for k, v in has_q19.items()},
}
OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
print(json.dumps({k: v for k, v in out.items() if k not in ("model_versions_by_issued_day",)}, indent=1))
