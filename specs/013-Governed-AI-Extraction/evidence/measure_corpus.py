"""Reproducible corpus measurements for spec 013 (T-01).

Usage (from the repository root):
    python specs/013-Governed-AI-Extraction/evidence/measure_corpus.py \
        --linkedin ../linkedin_jobs_scraper/data/output/jobs.csv \
        --multisite ../multi_site_job_scraper/data/merged/jobs_unified.csv

It reads the local scraper outputs, prints the distribution of
``description_full`` and the coverage of the structured fields. It does not
write files, call the network or include personal data in the output.
"""
import argparse
import csv
import datetime as dt
import hashlib
import statistics
from collections import Counter, defaultdict


def _rows(path):
    with open(path, encoding="utf-8-sig", errors="replace", newline="") as f:
        yield from csv.DictReader(f)


def _description(row):
    return (row.get("description_full") or row.get("description_snippet") or "").strip()


def _hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _pct(values, q):
    if not values:
        return 0
    return values[min(len(values) - 1, int(q * len(values)))]


def report(name, path, description_col="description_full"):
    rows = list(_rows(path))
    descriptions = [d for d in (_description(r) for r in rows) if d]
    hashes = {_hash(d) for d in descriptions}
    lengths = sorted(len(d) for d in descriptions)
    print(f"## {name}")
    print(f"rows={len(rows)} with_description={len(descriptions)} "
          f"unique_descriptions={len(hashes)} empty={len(rows) - len(descriptions)}")
    if lengths:
        print("chars: mean=%.0f median=%d p90=%d p95=%d p99=%d max=%d total=%.1fM" % (
            statistics.mean(lengths), _pct(lengths, .5), _pct(lengths, .9),
            _pct(lengths, .95), _pct(lengths, .99), max(lengths), sum(lengths) / 1e6))
        print("tokens_chars_div_4: mean=%.0f total=%.2fM" % (
            statistics.mean(lengths) / 4, sum(lengths) / 4 / 1e6))
    for field in ("skills", "requirements", "responsibilities", "benefits", "role_summary"):
        n = sum(1 for r in rows if (r.get(field) or "").strip())
        print(f"{field}={n} ({100 * n / len(rows):.1f}%)")

    by_week = defaultdict(list)
    for r in rows:
        d = _description(r)
        ts = (r.get("scraped_at") or "")[:10]
        if not d or len(ts) < 10:
            continue
        try:
            day = dt.date.fromisoformat(ts)
        except ValueError:
            continue
        iso = day.isocalendar()
        by_week[(iso.year, iso.week)].append(d)
    seen = set()
    print("new_unique_per_week:")
    for wk in sorted(by_week):
        uniq = {_hash(d) for d in by_week[wk]}
        new = uniq - seen
        seen |= uniq
        print(f"  {wk[0]}-W{wk[1]:02d}: rows={len(by_week[wk])} unique={len(uniq)} new={len(new)}")
    print()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--linkedin", required=True)
    parser.add_argument("--multisite", required=True)
    args = parser.parse_args()
    report("LinkedIn", args.linkedin)
    report("Multi-site", args.multisite)


if __name__ == "__main__":
    main()
