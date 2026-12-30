"""python -m tracker [--days 31]"""
import argparse
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .analysis import balanced, priority, verify_inference
from .resources import clean_links, resources
from .reviews import apply_review
from .reading import build_outlines
from .backfill import clean, progress, work
from .recovery import combine, remember
from .sources import CACHE, set_publication
from .extended import collect, prune_versions
from .discovery import window
from .catalog import GROUPS, CORE, CATALOG
from .sciencedirect import attach_pages
from .topics import classify, JOURNALS

INDEX = Path("site/feed.js")
PREFIX = "window.GEO_FEED="
TZ = timezone(timedelta(hours=8))
KEEP = ("queue","analysis","material","outline","appendix", "statement", "links", "request", "restricted", "supplement", "pmc", "excluded", "firstSeen", "basis",
        "venue", "publisher", "subject", "kind", "pii", "version", "updatedAt", "journalDoi", "category","arxivId","issn","online","checkedData")


def load_index(path=INDEX):
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8").removeprefix(PREFIX).rstrip(";\n"))


def merge(papers, previous, day):
    known = {p["doi"]: p for p in previous.get("papers", [])}
    fresh = 0
    for doi, p in papers.items():
        old = known.get(doi, {})
        changed = bool(old.get("version") and p.get("version") and old["version"] != p["version"])
        if not old:
            fresh += 1
        for k in KEEP:
            if changed and k in ("queue","analysis","excluded","basis","material","outline","appendix","links","checkedData"):
                continue
            if k in old and not p.get(k):
                p[k] = old[k]
        if old and not changed:
            combine(p,old)
        classify(p)
        set_publication(p, old)
        p["sources"] = list(dict.fromkeys(p["sources"] + old.get("sources", [])))
        if old.get("analysis") and not p["tags"] and not p.get("notice"):
            p["tags"] = old["tags"]
            p["matches"] = old["matches"]
        if old.get("analysis") and old.get("basis") and not changed:
            p["basis"] = old["basis"]
        if p.get("notice"):
            p.pop("analysis", None)
        if p.get("excluded"):
            p["tags"] = []
        p.setdefault("firstSeen", day)
    return fresh


def publish(papers, previous, health, start, now, fresh, path=INDEX, quiet=False):
    # Discovery dates limit new searches, never the persistent reading queue.
    all_rows = {p["doi"]: p for p in previous.get("papers", [])}
    all_rows.update(papers)
    for p in all_rows.values():
        clean(p)
    all_rows = {doi:{k:v for k,v in p.items() if not k.startswith("_")} for doi,p in all_rows.items()}
    prune_versions(all_rows)
    for p in all_rows.values():
        set_publication(p)
        clean_links(p)
        apply_review(p)
    rows = sorted(all_rows.values(), key=priority, reverse=True)
    journals = {key: fields[0] for key, fields in JOURNALS.items()}
    data = dict(updated=now.isoformat(timespec="minutes"), start=start, expandedStart=window(start,now.date().isoformat()),
                catalogSize=len(CATALOG), health=health, added=fresh, journals={**journals, **GROUPS}, progress=progress(rows),cursor=previous.get("cursor",0), papers=rows)
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    tmp = path.with_suffix(".tmp")
    tmp.write_text(PREFIX + text + ";\n", encoding="utf-8", newline="\n")
    tmp.replace(path)
    if quiet:
        return
    relevant = [p for p in rows if p["tags"]]
    summary = (f"检查窗口 {start} 至 {now.date()}（北京时间） · 新入库 {fresh} 篇 · "
               f"累计 {len(rows)} 篇 · 方向相关 {len(relevant)} 篇 · "
               f"有导读 {sum(bool(p.get('analysis')) for p in relevant)} 篇 · "
               f"有资源入口 {sum(bool(p.get('links')) for p in relevant)} 篇")
    summary += (f" · 逐条论点 {sum(bool(p.get('outline')) for p in rows)} 篇"
                f" · 附录导读 {sum(bool(p.get('appendix')) for p in rows)} 篇")
    stats=data["progress"]
    summary += (f" · 全库精读 {stats['complete']}/{stats['total']} 篇 · 已解读 {stats['explained']}/{stats['figures']} 张图")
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
    cli.add_argument("--verify-live", action="store_true", help="Verify live core, Elsevier and arXiv metadata and model inference")
    cli.add_argument("--retry-missing", action="store_true", help="Skip if today's multi-source refresh already succeeded")
    args = cli.parse_args()
    if args.resume and args.verify_live:
        cli.error("--verify-live must fetch current data, omit --resume")
    now = datetime.now(TZ)
    day = now.date().isoformat()
    start = (now.date() - timedelta(days=args.days - 1)).isoformat()
    previous = load_index()
    if args.retry_missing and previous.get("updated", "")[:10] == day and previous.get("health",{}).get("expanded"):
        if previous["health"].get("complete"):
            print("Today's multi-source scan is already complete.")
            return
    checkpoint = CACHE / f"scan-v2-{start}-{day}.json"
    CACHE.mkdir(exist_ok=True)
    if args.resume and checkpoint.exists():
        papers, health = json.loads(checkpoint.read_text(encoding="utf-8"))
        fresh = merge(papers, previous, day)
    else:
        papers, health = collect(start, day)
        fresh = merge(papers, previous, day)
        rows = list(balanced(p for p in papers.values() if p["tags"]))
        expanded = health.get("expanded", {})
        health["complete"] = (all(any(n is not None for n in health.get(j,{}).values()) for j in CORE)
                              and all(n is not None for n in expanded.values())
                              and any(p["journal"]=="elsevier" for p in rows)
                              and any(p["journal"]=="arxiv" for p in rows))
        if args.verify_live:
            missing = [j for j in CORE if not any(n is not None for n in health.get(j,{}).values())]
            missing += [j for j in ("elsevier","arxiv") if not any(p['journal']==j for p in rows)]
            if missing:
                raise RuntimeError("No live service for " + ", ".join(missing))
            for group in ("elsevier", "arxiv"):
                verify_inference([p for p in rows if p["journal"]==group])
        if any(p["journal"]=="elsevier" for p in rows):
            health['scienceDirect'] = attach_pages(rows)
        resources(rows, max_pages=max(args.pages, 0))
        if health["complete"] or not expanded:
            checkpoint.write_text(json.dumps([papers, health]), encoding="utf-8")
    for path in CACHE.glob("scan-v2-????-??-??-????-??-??.json"):
        if path.stem[-10:] < (now.date() - timedelta(days=3)).isoformat():
            # Retain private evidence past the scan window while a paper is pending.
            archived,_=json.loads(path.read_text(encoding="utf8"))
            for p in archived.values():
                if not p.get("notice") and not p.get("outline") and p["doi"] not in papers:
                    remember(p)
            path.unlink()
    if args.verify_live:
        build_outlines(papers.values(),2)
    elif args.limit>0:
        for p in previous.get("papers",[]):
            papers.setdefault(p["doi"],p)
        work(papers,args.limit,2100,discover=False)
    publish(papers, previous, health, start, datetime.now(TZ), fresh)


if __name__ == "__main__":
    main()
