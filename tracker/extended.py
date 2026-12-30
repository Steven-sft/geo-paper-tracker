"""Normalize DOI and arXiv records. Fetch providers independently, then merge deterministically."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
import re
import time
from xml.etree.ElementTree import ParseError
import requests

from .catalog import ALIASES, CATALOG, CORE, GROUPS, PREPRINTS, REPOSITORIES
from .discovery import searches, window, alternate_topics
from .sources import collect as core_collect, plain, publication_date, set_publication
from .topics import classify, JOURNALS

CORE_IDS = {fields[2]: key for key, fields in JOURNALS.items()}
DOI = re.compile(r"10\.\d{4,9}/[a-z0-9][a-z0-9_\-./:;()+]{0,230}$")
ARXIV = re.compile(r"10\.48550/arxiv\.(\d{4}\.\d{4,5})(v\d+)?$")
PREFIXES = {"10.1016": "elsevier", "10.1109": "ieee", "10.1080": "taylor", "10.1029": "wiley",
            "10.1111": "wiley", "10.1002": "wiley", "10.1007": "springer", "10.1038": "nature",
            "10.5194": "copernicus", "10.3390": "mdpi", "10.1177": "sage", "10.3389": "frontiers",
            "10.1088": "iop", "10.1145": "acm", "10.1175": "ams", "10.1126": "science",
            "10.1073": "science", "10.31223": "earth", "10.21203": "square", "10.1101": "biorxiv"}


def identifier(value):
    text = re.sub(r"^(?:https?://(?:dx\.)?doi.org/|doi:\s*)", "", str(value or "").strip().lower())
    return text if DOI.fullmatch(text) else ""


def from_parts(obj):
    parts = (obj or {}).get("date-parts", [[]])[0]
    if len(parts) == 3:
        try:
            return date(*parts).isoformat()
        except (TypeError, ValueError):
            return None


def convert(src, x):
    if src == "arXiv":
        return x.copy()
    if src == "OpenAlex":
        source = (x.get("primary_location") or {}).get("source") or {}
        original = x.get("type")
        if original not in ("article", "review", "preprint", "proceedings-article"):
            return None
        group = REPOSITORIES.get((source.get("id") or "").split("/")[-1])
        index = x.get("abstract_inverted_index") or {}
        a = " ".join(word for _, word in sorted((i, word) for word, pos in index.items() for i in pos))
        return dict(doi=x["doi"], date=x.get("publication_date"), title=x["title"], abstract=a,
                    venue=source.get("display_name"), issns=source.get("issn"), group=group,
                    publisher=source.get("host_organization_name"), pmc=(x.get("ids") or {}).get("pmcid"),
                    kind="preprint" if original == "preprint" or group else
                         "conference" if source.get("type") == "conference" or original=="proceedings-article" else
                         "journal" if source.get("type") == "journal" else "other")
    if src == "Europe PMC":
        journal = (x.get("journalInfo") or {}).get("journal") or {}
        return dict(doi=x.get("doi"), title=x.get("title"), abstract=x.get("abstractText"),
                    date=x.get("firstPublicationDate"), venue=journal.get("title") or x.get("bookOrReportDetails",{}).get("publisher"),
                    issns=[journal.get("issn"), journal.get("essn")], pmc=x.get("pmcid"),
                    kind="preprint" if x.get("source")=="PPR" else "journal")
    if src == "Crossref":
        if x["type"] not in ("posted-content","journal-article","proceedings-article"):
            return None
        online = from_parts(x.get("published-online"))
        return dict(doi=x["DOI"], date=online or from_parts(x.get("published")), online=bool(online),
                    title=x["title"][0], venue=(x.get("container-title") or [""])[0], issns=x.get("ISSN"),
                    abstract=x.get("abstract"), publisher=x.get("publisher"), relations=x.get("relation"),
                    kind={"posted-content":"preprint", "proceedings-article":"conference"}.get(x["type"], "journal"))


def normalize(src, item, start, end):
    r = convert(src, item)
    if not r:
        return
    doi = identifier(r.get("doi"))
    day = publication_date(r.get("date"))
    title = plain(r.get("title")).rstrip(".")
    if not doi or not title or not day or not start <= day <= end:
        return
    if re.search(r"(?i)^(correction|erratum|retraction|corrigendum|peer review|supplement (?:of|to)|withdrawn|retracted|review of:)\b",title):
        return
    if re.match(r"(?i)^(?:issue information|front matter|back matter|table of contents|cover image|cover picture|cover page|editorial board)\b", title):
        return
    if doi.startswith("10.5194/") and re.search(r"-(?:supplement|rc\d+|ac\d+|cc\d+|atc\d+|ed\d+|rp\d+)$",doi):
        return
    kind = r.get("kind","journal")
    publisher = plain(r.get("publisher"))
    group = r.get("group") or PREFIXES.get(doi.split("/")[0], "other")
    venue = plain(r.get("venue"))[:210]
    subject = r.get("subject")
    issn = next((s for s in (r.get("issns") or []) if s in CATALOG),None)
    if issn:
        group, subject = CATALOG[issn]
        venue = ALIASES.get(issn, venue)
    elif re.search(r"\belsevier\b", publisher, re.I):
        group = "elsevier"
    if doi.startswith("10.5194/egusphere-"):
        if not re.fullmatch(r"10\.5194/egusphere-\d{4}-\d+(?:-v\d+)?",doi):
            return
        doi = re.sub(r"-v\d+$", "", doi)
        group, subject = "egu", "地球科学"
    if doi.startswith("10.20944/preprints"):
        kind, venue = "preprint", "Preprints.org"
    if group == "earth":
        subject = "地球科学"
    if doi.startswith("10.22541/essoar") or doi.startswith("10.1002/essoar"):
        group = "ess"
    if doi.startswith("10.1038/"):
        group = CORE_IDS.get(doi[8:].split("-")[0], group)
    match = ARXIV.fullmatch(doi)
    if match:
        group,venue,doi = "arxiv","arXiv","10.48550/arxiv."+match[1]
    if group in PREPRINTS:
        kind = "preprint"
        venue = GROUPS[group] if group != "biorxiv" else venue or GROUPS[group]
    if kind=="other" and not issn:
        return
    if group == "copernicus" and re.match(r"10\.5194/(?:essd|esd|tc|acp|hess|nhess|bg|gmd|os|se|esurf|amt|cp|angeo|wcd|gchron|gmd|soil)-",doi):
        subject = "地球科学"
    paper = dict(doi=doi, journal=group, title=title, date=day, sources=[src], publicationDates={src:day},
                 _abstract=plain(r.get("abstract")), kind=kind, venue=venue or publisher or GROUPS.get(group,""),
                 publisher=publisher[:110], subject=subject or "")
    if issn:
        paper["issn"] = issn
    if src=="Crossref":
        paper["online"] = r["online"]
    if group in CORE:
        paper.pop("venue")
    if match:
        paper["arxivId"] = match[1]
        paper["version"] = r.get("version") or match[2] or ""
        paper["category"] = r.get("category") or ""
        if publication_date(r.get("updatedAt")):
            paper["updatedAt"] = r["updatedAt"]
        target = identifier(r.get("journalDoi"))
        if target and target != doi:
            paper["journalDoi"] = target
    if paper["_abstract"]:
        paper["basis"] = src
    pmc = (r.get("pmc") or "").strip("/").split("/")[-1]
    if re.fullmatch(r"PMC\d+",pmc):
        paper["pmc"] = pmc
    if r.get("relations"):
        paper["_relations"] = r["relations"]
    return paper


def combine(current, p):
    if p["doi"] not in current:
        current[p["doi"]] = p
        return
    old = current[p["doi"]]
    old["sources"] = list(dict.fromkeys(old["sources"]+p["sources"]))
    old["publicationDates"].update(p["publicationDates"])
    if len(p["_abstract"]) > len(old["_abstract"]):
        old.update(_abstract=p["_abstract"],basis=p["basis"])
    if old["journal"] not in CORE:
        if old["journal"]=="other" or (p.get("subject") and not old.get("subject")):
            old["journal"] = p["journal"]
        if p.get("kind") in ("preprint","conference"):
            old["kind"]=p["kind"]
    for key in ("venue","subject","publisher","_relations","pmc","online","category","version","updatedAt","journalDoi","arxivId","issn"):
        if key in p and not old.get(key):
            old[key]=p[key]


def prune_versions(records):
    """Only collapse explicit version suffixes from known, versioned repositories."""
    latest = {}
    for doi in list(records):
        m = re.fullmatch(r"(10\.20944/preprints[\d.]+|10\.22541/essoar\.\d+|10\.21203/rs\.3\.rs-\d+)[./]v(\d+)", doi)
        if not m:
            continue
        key, number = m[1], int(m[2])
        if key in latest:
            n, prev = latest[key]
            if n >= number:
                del records[doi]
                continue
            del records[prev]
        latest[key] = number, doi


def collect(start, end, *, prepared=None):
    """One worker per additional API. Provider failures never clear the old archive."""
    try:
        core, health = prepared[0] if prepared is not None else core_collect(start,end)
    except RuntimeError:
        core, health = {}, {j: dict.fromkeys(["Crossref", "Europe PMC", "OpenAlex"]) for j in CORE}
    min_day = window(start,end)
    groups = defaultdict(list)
    for src, name, results in (prepared[1] if prepared is not None else searches(start, end)):
        groups[src].append((name, results))

    def worker(src):
        results, counts = {}, {}
        for i, (name, entries) in enumerate(groups[src]):
            if i and prepared is None:
                time.sleep(1)
            count = 0
            try:
                for item in entries:
                    try:
                        p = normalize(src,item,min_day,end)
                    except (KeyError, ValueError, IndexError, AttributeError, TypeError):
                        continue
                    if p:
                        combine(results,p)
                        count += 1
                counts[src+" · "+name] = count
                print(src, name, count,flush=True)
            except (requests.RequestException, ParseError, TypeError, IndexError, KeyError, ValueError) as e:
                counts[src+" · "+name] = None
                print(f"::warning::{src} {name} unavailable ({type(e).__name__})",flush=True)
        return results, counts

    health["expanded"] = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for group, counts in pool.map(worker,groups):
            health["expanded"].update(counts)
            for p in group.values():
                combine(core,p)
    # A failed keyword batch should not be confused with a successful empty search.
    # Wait for regular Crossref searches to finish before issuing additional requests.
    if prepared is None:
        retries = [i for i in range(2) if health["expanded"].get(f"OpenAlex · 专题检索 {i+1}", 0) is None]
        if retries:
            groups["Crossref"] = [(f"专题补检 {i+1}",alternate_topics(min_day,end,i)) for i in retries]
            group, counts = worker("Crossref")
            health["expanded"].update(counts)
            for p in group.values():
                combine(core,p)
    prune_versions(core)
    selected={}
    for key,p in core.items():
        set_publication(p)
        classify(p)
        if p["journal"] in CORE or p["tags"]:
            selected[key]=p
    if not selected:
        raise RuntimeError("No records. Retaining previous archive.")
    return selected,health
