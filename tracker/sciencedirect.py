"""Match Elsevier's public RSS landing pages to independently dated DOI records."""
import re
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


def attach_pages(rows):
    by_issn = defaultdict(lambda: defaultdict(list))
    for p in rows:
        if p["journal"] == "elsevier" and not p.get("pii") and p.get('issn') in CATALOG:
            by_issn[p["issn"]][title_key(p["title"])].append(p)
    stats = dict(feeds=0, failed=0, matched=0)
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
