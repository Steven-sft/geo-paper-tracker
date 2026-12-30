"""Match Elsevier's public RSS landing pages to independently dated DOI records."""
import re
import json
import os
import time
import unicodedata
from collections import defaultdict
from xml.etree import ElementTree as ET

import requests
from .catalog import CATALOG
from .sources import get, plain


def title_key(title):
    return re.sub(r"\W+", "", unicodedata.normalize("NFKC", plain(title)).casefold())


def matches(content):
    doc = ET.fromstring(content)
    if doc.find("channel") is None:
        raise ValueError("Invalid RSS")
    for item in doc.findall("channel/item"):
        link = item.findtext("link") or ""
        match = re.fullmatch(r"https://www\.sciencedirect\.com/science/article/pii/([A-Za-z0-9]+)(?:\?.*)?", link)
        key = title_key(item.findtext('title'))
        if match and len(key) >= 25:
            yield key,match[1]


def crossref_pii(rows):
    """Use DOI registration dates only to find identifiers, never as publication dates."""
    missing = {p["doi"]:p for p in rows if p["journal"]=="elsevier" and not p.get("pii")
               and p.get("issn") and p.get("date")}
    matched = 0
    if not missing:
        return matched
    ids = sorted({p["issn"] for p in missing.values()})
    lower = min(p["date"] for p in missing.values())
    try:
        for i in range(0,len(ids),20):
            clause = "from-created-date:"+lower+","+",".join("issn:"+v for v in ids[i:i+20])
            for offset in range(0,3000,500):
                opts = {"filter":clause,"select":"DOI,alternative-id,ISSN,resource","rows":500,"offset":offset}
                if os.getenv("CROSSREF_MAILTO"):
                    opts["mailto"]=os.environ["CROSSREF_MAILTO"]
                payload=json.loads(get("https://api.crossref.org/works",opts,timeout=24,tries=2))["message"]
                for work in payload["items"]:
                    p = missing.get(work["DOI"].lower())
                    if not p or p.get("pii") or p["issn"] not in work.get("ISSN",[]):
                        continue
                    url = ((work.get("resource") or {}).get("primary") or {}).get("URL","")
                    ident = url.rsplit("/",1)[-1]
                    if (re.fullmatch(r"https?://linkinghub\.elsevier\.com/retrieve/pii/S[A-Za-z0-9]{16}",url)
                            and ident in (work.get("alternative-id") or [])
                            and ident[1:9].upper()==p["issn"].replace("-","").upper()):
                        p["pii"] = ident
                        matched += 1
                if not payload["items"] or offset+len(payload["items"])>=payload["total-results"]:
                    break
                time.sleep(1)
    except (requests.RequestException,KeyError,ValueError,TypeError,AttributeError) as e:
        print("::warning::Alternate article identifiers unavailable",type(e).__name__,flush=True)
    return matched


def attach_pages(rows):
    crossref = crossref_pii(rows)
    by_issn = defaultdict(lambda: defaultdict(list))
    for p in rows:
        if p["journal"] == "elsevier" and not p.get("pii") and p.get('issn') in CATALOG:
            by_issn[p["issn"]][title_key(p["title"])].append(p)
    stats = dict(feeds=0, failed=0, matched=crossref, crossref=crossref)
    for issn, items in by_issn.items():
        if stats['failed'] >= 4:
            break
        try:
            path = "https://rss.sciencedirect.com/publication/science/" + issn.replace("-","")
            pairs = defaultdict(set)
            for k, pii in matches(get(path,tries=1,timeout=12)):
                if pii.lower().startswith('s'+issn.replace("-","").lower()):
                    pairs[k].add(pii)
            for key, refs in pairs.items():
                if len(items.get(key,[])) == len(refs) == 1:
                    items[key][0]["pii"]=next(iter(refs))
                    stats["matched"] += 1
            stats["feeds"] += 1
        except (requests.RequestException, ValueError, ET.ParseError) as e:
            stats["failed"] += 1
            if getattr(e, "response",None) is not None and e.response.status_code in (401,403,429):
                break
        time.sleep(1)
    print("ScienceDirect RSS", stats, flush=True)
    return stats
