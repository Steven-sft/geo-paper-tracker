"""python -m tracker [--days 31]"""
import argparse
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .analysis import enrich, priority, verify_inference
from .resources import clean_links, resources
from .reviews import apply_review
from .sources import collect, CACHE, set_publication
from .topics import classify, JOURNALS

INDEX = Path("site/feed.js")
PREFIX = "window.GEO_FEED="
TZ = timezone(timedelta(hours=8))
KEEP = ("analysis", "statement", "links", "request", "restricted", "supplement", "pmc", "excluded", "firstSeen", "basis")


def load_index(path=INDEX):
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8").removeprefix(PREFIX).rstrip(";\n"))


def merge(papers, previous, day):
    known = {p["doi"]: p for p in previous.get("papers", [])}
    fresh = 0
    for doi, p in papers.items():
        classify(p)
        old = known.get(doi, {})
        if not old:
            fresh += 1
        for k in KEEP:
            if k in old:
                p.setdefault(k, old[k])
        set_publication(p, old)
        p["sources"] = list(dict.fromkeys(p["sources"] + old.get("sources", [])))
        if old.get("analysis") and not p["tags"] and not p.get("notice"):
            p["tags"] = old["tags"]
            p["matches"] = old["matches"]
        if old.get("analysis") and old.get("basis"):
            p["basis"] = old["basis"]
        if p.get("notice"):
            p.pop("analysis", None)
        if old.get("excluded"):
            p["tags"] = []
        p.setdefault("firstSeen", day)
    return fresh


def publish(papers, previous, health, start, now, fresh, path=INDEX):
    # Keep all relevant history. Retain the four-journal unfiltered stream for one year.
    cutoff = (now.date() - timedelta(days=365)).isoformat()
    all_rows = {p["doi"]: p for p in previous.get("papers", []) if p["tags"] or p["date"] >= cutoff}
    for doi, p in papers.items():
        all_rows[doi] = {k: v for k, v in p.items() if not k.startswith("_")}
    for p in all_rows.values():
        set_publication(p)
        clean_links(p)
        apply_review(p)
    rows = sorted(all_rows.values(), key=priority, reverse=True)
    data = dict(updated=now.isoformat(timespec="minutes"), start=start, health=health, added=fresh,
                journals={key: fields[0] for key, fields in JOURNALS.items()}, papers=rows)
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    tmp = path.with_suffix(".tmp")
    tmp.write_text(PREFIX + text + ";\n", encoding="utf-8", newline="\n")
    tmp.replace(path)
    relevant = [p for p in rows if p["tags"]]
    summary = (f"检查窗口 {start} 至 {now.date()}（北京时间） · 新入库 {fresh} 篇 · "
               f"累计 {len(rows)} 篇 · 方向相关 {len(relevant)} 篇 · "
               f"有导读 {sum(bool(p.get('analysis')) for p in relevant)} 篇 · "
               f"有资源入口 {sum(bool(p.get('links')) for p in relevant)} 篇")
    print(summary, flush=True)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as log:
            log.write(summary + "\n")


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--days", type=int, default=31, choices=range(1, 91), metavar="1..90")
    cli.add_argument("--limit", type=int, default=40, help="Max new AI readings, 0 for metadata only")
    cli.add_argument("--pages", type=int, default=30, help="Max publisher pages")
    cli.add_argument("--resume", action="store_true", help="Reuse today's metadata and link checkpoint")
    cli.add_argument("--verify-live", action="store_true", help="Require live metadata for all journals and generate a fresh reading without changing saved readings")
    args = cli.parse_args()
    if args.resume and args.verify_live:
        cli.error("--verify-live must fetch current data, omit --resume")
    now = datetime.now(TZ)
    day = now.date().isoformat()
    start = (now.date() - timedelta(days=args.days - 1)).isoformat()
    previous = load_index()
    checkpoint = CACHE / f"scan-{start}-{day}.json"
    CACHE.mkdir(exist_ok=True)
    if args.resume and checkpoint.exists():
        papers, health = json.loads(checkpoint.read_text(encoding="utf-8"))
        fresh = merge(papers, previous, day)
    else:
        papers, health = collect(start, day)
        fresh = merge(papers, previous, day)
        rows = sorted([p for p in papers.values() if p["tags"]], key=priority, reverse=True)
        if args.verify_live:
            missing = [j for j, counts in health.items() if not any(n is not None for n in counts.values())]
            if missing:
                raise RuntimeError("No live service for " + ", ".join(missing))
            verify_inference(rows)
        resources(rows, max_pages=max(args.pages, 0))
        checkpoint.write_text(json.dumps([papers, health]), encoding="utf-8")
    for path in CACHE.glob("scan-????-??-??-????-??-??.json"):
        if path.stem[-10:] < (now.date() - timedelta(days=3)).isoformat():
            path.unlink()
    enrich(papers.values(), args.limit)
    publish(papers, previous, health, start, datetime.now(TZ), fresh)


if __name__ == "__main__":
    main()
