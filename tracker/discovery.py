"""Public, paginated searches. Each provider uses one connection at a time."""
import json
import os
import re
import time
from datetime import date, timedelta
from xml.etree import ElementTree as ET

from .catalog import CATALOG, REPOSITORIES
from .sources import get, EPMC, plain

TERMS = ['geospatial', 'remote sensing', 'satellite imagery', 'earth observation', 'geodesy',
         'GeoAI', 'photogrammetry', 'InSAR', 'urban expansion', 'land use change',
         'spatial econometrics', 'geographic information system', 'spatial autocorrelation',
         'land cover', 'urban heat island', 'digital elevation model', 'GNSS', 'geoinformatics',
         'hyperspectral image', 'geographic information science', 'synthetic aperture radar',
         'satellite altimetry', 'urban mobility', 'geographic accessibility', 'OpenStreetMap']
EXT_DAYS = 14


def window(start, end):
    return max(start, (date.fromisoformat(end) - timedelta(days=EXT_DAYS - 1)).isoformat())


def oa_search(clause, start, end):
    for page in range(1, 51):
        args = {"filter": f"from_publication_date:{start},to_publication_date:{end},{clause}",
                "select": "doi,title,publication_date,abstract_inverted_index,primary_location,type,ids",
                "sort": "publication_date:desc", "per_page": 200, "page": page}
        if os.getenv("OPENALEX_API_KEY"):
            args["api_key"] = os.environ["OPENALEX_API_KEY"]
        data = json.loads(get("https://api.openalex.org/works", args, timeout=35, tries=2))
        yield from data["results"]
        if not data["results"] or page * 200 >= data["meta"]["count"]:
            return
        time.sleep(.5)
    print("::warning::OpenAlex pagination limit reached")


def arxiv_search(start, end):
    terms = ['ti:"' + t + '"' for t in TERMS + ["Landsat", "Sentinel-2", "Earth foundation", "satellite image",
                                                "geographic", "urban planning", "spatio-temporal forecasting",
                                                "spatial analysis", "landslide", "hydrology", "wildfire", "glacier"]]
    terms += ["cat:physics.geo-ph", "cat:physics.ao-ph", 'abs:"remote sensing"', 'abs:"geospatial"']
    period = f"submittedDate:[{start.replace('-', '')}0000 TO {end.replace('-', '')}2359]"
    for offset in range(0, 4000, 200):
        if offset:
            time.sleep(3.3)
        args = {"search_query": "(" + " OR ".join(terms) + ") AND " + period, "start": offset,
                "max_results": 200, "sortBy": "submittedDate", "sortOrder": "descending"}
        doc = ET.fromstring(get("https://export.arxiv.org/api/query", args, timeout=45, tries=2))
        entries = doc.findall("{*}entry")
        total = int(doc.findtext("{*}totalResults", "-1"))
        if total < 0 or any(e.findtext("{*}title") == "Error" for e in entries):
            raise ValueError("Invalid arXiv feed")
        for entry in entries:
            def field(name):
                return (entry.findtext("{*}"+name) or "").strip()
            match = re.fullmatch(r"https?://arxiv.org/abs/(\d{4}\.\d{4,5})(v\d+)?", field("id"))
            if not match:
                continue
            category = entry.find("{*}primary_category")
            yield dict(doi="10.48550/arxiv."+match[1], date=field("published")[:10],
                       title=field("title"), abstract=field("summary"), group="arxiv",
                       venue="arXiv", subject={"physics.geo-ph": "地球科学","physics.ao-ph":"地球科学"}.get(
                           category.get("term") if category is not None else "", ""),
                       version=match[2], journalDoi=field("doi"), updatedAt=field("updated")[:10],
                       category=category.get("term") if category is not None else "", kind="preprint")
        if not entries or offset + len(entries) >= total:
            return
    print("::warning::arXiv pagination limit reached")


def cross_search(clause, start, end):
    for offset in range(0, 10000, 500):
        args = {"filter": f"from-pub-date:{start},until-pub-date:{end},{clause}",
                "select": "DOI,title,ISSN,container-title,publisher,published-online,published,abstract,type,relation",
                "sort": "published", "order": "desc", "rows": 500, "offset": offset}
        if os.getenv("CROSSREF_MAILTO"):
            args["mailto"] = os.environ["CROSSREF_MAILTO"]
        d = json.loads(get("https://api.crossref.org/works", args, timeout=40, tries=2))["message"]
        yield from d["items"]
        if not d["items"] or offset + len(d["items"]) >= d["total-results"]:
            return
        time.sleep(1)
    print("::warning::Crossref pagination limit reached")


def epmc_search(start, end):
    query = "(" + " OR ".join('TITLE:"'+t+'"' for t in TERMS) + f") AND FIRST_PDATE:[{start} TO {end}]"
    cursor, count = "*", 0
    for _ in range(20):
        args = dict(query=query, format="json", resultType="core", pageSize=300, cursorMark=cursor)
        data = json.loads(get(EPMC + "search", args, timeout=40, tries=2))
        entries = data["resultList"]["result"]
        yield from entries
        count += len(entries)
        if not entries or count >= data["hitCount"] or cursor == data.get("nextCursorMark"):
            return
        cursor = data["nextCursorMark"]
    print("::warning::Europe PMC pagination limit reached")


def alternate_topics(start, end, batch):
    """When title search is unavailable, look for exact topic phrases in Crossref results."""
    for word in TERMS[batch*13:(batch+1)*13]:
        args = {"query.title":word,"rows":100,
                "filter":f"from-pub-date:{start},until-pub-date:{end},type:journal-article,type:proceedings-article,type:posted-content",
                "select":"DOI,title,ISSN,container-title,publisher,published-online,published,abstract,type,relation"}
        if os.getenv("CROSSREF_MAILTO"):
            args["mailto"]=os.environ["CROSSREF_MAILTO"]
        page=json.loads(get("https://api.crossref.org/works",args,timeout=20,tries=2))["message"]
        phrase = re.compile(r"\b"+re.escape(word).replace(r"\ ",r"[\s-]+")+r"s?\b",re.I)
        for item in page["items"]:
            if phrase.search(plain((item.get("title") or [""])[0])):
                yield item
        time.sleep(1)


def searches(start, end):
    start = window(start, end)
    ids = list(CATALOG)
    yield "arXiv", "arXiv", arxiv_search(start, end)
    yield "Europe PMC", "专题检索", epmc_search(start, end)
    yield "Crossref", "Copernicus", cross_search("prefix:10.5194,type:journal-article,type:posted-content", start, end)
    yield "OpenAlex", "地学预印本", oa_search("primary_location.source.id:"+"|".join(list(REPOSITORIES)[:3]), start, end)
    for i in range(0, len(ids), 46):
        batch = ids[i:i+46]
        yield "OpenAlex", f"期刊组 {i//46+1}", oa_search("primary_location.source.issn:"+"|".join(batch), start, end)
    for i in range(0, len(ids), 25):
        batch = ids[i:i+25]
        yield "Crossref", f"期刊组 {i//25+1}", cross_search(",".join("issn:"+s for s in batch), start, end)
    for i in range(0, len(TERMS), 13):
        words = " OR ".join('"'+w+'"' for w in TERMS[i:i+13])
        yield "OpenAlex", f"专题检索 {i//13+1}", oa_search('title.search:'+words, start, end)
