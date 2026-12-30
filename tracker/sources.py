"""Fetch only public metadata. Per-service pagination, retries and error reporting."""
import html
import json
import os
import re
import time
from datetime import date
from pathlib import Path

import requests

from .topics import JOURNALS

CACHE = Path(".cache")
EPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest/"
SOURCES = ("arXiv", "Crossref", "Europe PMC", "OpenAlex")


def publication_date(value):
    """Accept calendar dates only. Never substitute a fetch timestamp or fill missing months."""
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return None
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        return None


def set_publication(p, previous=None):
    # Older versions stored only the preferred day and ordered list of sources.
    reported = {}
    for row in (previous or {}, p):
        if not row:
            continue
        dates = row.get("publicationDates") or {row.get("dateSource") or row["sources"][0]: row["date"]}
        reported.update({name: stamp for name, stamp in dates.items()
                         if name in SOURCES and publication_date(stamp)})
    if not reported:
        raise ValueError("Missing publication date")
    source = next(name for name in SOURCES if name in reported)
    p.update(date=reported[source], dateSource=source, publicationDates=reported)


def get(url, params=None, timeout=55, tries=3):
    for attempt in range(tries):
        try:
            resp = requests.get(url, params=params, headers={"User-Agent": "GeoPaperTracker/1.0 (daily research metadata)"}, timeout=(10, timeout))
            resp.raise_for_status()
            return resp.content
        except requests.RequestException as error:
            if attempt == tries - 1 or (error.response is not None and error.response.status_code in (400, 401, 403, 404)):
                raise
            time.sleep(5 * (attempt + 1))


def plain(x):
    return " ".join(re.sub(r"<[^>]{1,150}>", "", html.unescape(x or "")).split()).strip()


def crossref(issn, start, end):
    offset = 0
    while True:
        params = {"filter": f"from-online-pub-date:{start},until-online-pub-date:{end}",
                  "sort": "published-online", "order": "desc", "rows": 500,
                  "select": "DOI,title,published-online,abstract,relation,license", "offset": offset}
        if os.getenv("CROSSREF_MAILTO"):
            params["mailto"] = os.environ["CROSSREF_MAILTO"]
        d = json.loads(get(f"https://api.crossref.org/journals/{issn}/works", params))["message"]
        for item in d["items"]:
            parts = item.get("published-online", {}).get("date-parts", [[]])[0]
            if len(parts) == 3 and item.get("title"):
                try:
                    pub = date(*parts).isoformat()
                except (TypeError, ValueError):
                    continue
                yield item["DOI"], pub, item["title"][0], item.get("abstract"), "", item.get("relation")
        offset += len(d["items"])
        if offset >= d["total-results"] or not d["items"]:
            break
        time.sleep(1.5)


def europe(issn, start, end):
    cursor = "*"
    total = 0
    while True:
        params = {"query": f"ISSN:{issn} AND FIRST_PDATE:[{start} TO {end}]", "format": "json",
                  "resultType": "core", "pageSize": 500, "cursorMark": cursor}
        d = json.loads(get(EPMC + "search", params))
        rows = d["resultList"]["result"]
        for i in rows:
            yield i.get("doi"), i.get("firstPublicationDate"), i.get("title"), i.get("abstractText"), i.get("pmcid"), None
        total += len(rows)
        if not rows or total >= d["hitCount"] or cursor == d.get("nextCursorMark"):
            break
        cursor = d["nextCursorMark"]


def openalex(issn, start, end):
    page = 1
    while True:
        params = {"filter": f"primary_location.source.issn:{issn},from_publication_date:{start},to_publication_date:{end}",
                  "select": "doi,title,publication_date,abstract_inverted_index,ids,open_access,topics",
                  "sort": "publication_date:desc", "per_page": 200, "page": page}
        if os.getenv("OPENALEX_API_KEY"):
            params["api_key"] = os.environ["OPENALEX_API_KEY"]
        d = json.loads(get("https://api.openalex.org/works", params))
        for item in d["results"]:
            index = item.get("abstract_inverted_index") or {}
            abstract = " ".join(w for _, w in sorted((n, w) for w, indices in index.items() for n in indices))
            pmc = (item.get("ids", {}).get("pmcid") or "").strip("/").split("/")[-1]
            yield item.get("doi"), item.get("publication_date"), item.get("title"), abstract, pmc, None
        if not d["results"] or page * 200 >= d["meta"]["count"]:
            break
        page += 1
        time.sleep(1)


def collect(start, end):
    papers, health = {}, {}
    for j, (_, issn, prefix) in JOURNALS.items():
        health[j] = {}
        for name, fetch in zip(("Crossref", "Europe PMC", "OpenAlex"), (crossref, europe, openalex)):
            count = 0
            try:
                for doi, pub, title, abstract, pmc, relation in fetch(issn, start, end):
                    doi = (doi or "").lower().removeprefix("https://doi.org/")
                    if not re.fullmatch(r"10\.1038/" + prefix + r"-\d{3}-\d{5}-[a-z0-9]", doi):
                        continue
                    if not title or not publication_date(pub) or not start <= pub <= end:
                        continue
                    count += 1
                    p = papers.setdefault(doi, {"doi": doi, "journal": j, "date": pub,
                                               "title": plain(title).rstrip("."), "sources": [], "_abstract": ""})
                    if name not in p["sources"]:
                        p["sources"].append(name)
                    p.setdefault("publicationDates", {})[name] = pub
                    a = plain(abstract)
                    if len(a) > len(p["_abstract"]):
                        p["_abstract"] = a
                        p["basis"] = name
                    if pmc and re.fullmatch(r"PMC\d+", pmc):
                        p["pmc"] = pmc
                    if relation:
                        p["_relations"] = relation
                health[j][name] = count
                print(j, name, count, flush=True)
            except (requests.RequestException, ValueError, KeyError, TypeError) as e:
                health[j][name] = None
                print(f"::warning::{j} {name} unavailable ({type(e).__name__})", flush=True)
    if not papers:
        raise RuntimeError("No valid records returned. Retaining the last published index.")
    for p in papers.values():
        set_publication(p)
    return papers, health
