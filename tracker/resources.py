"""Find links in availability statements. Never use model-generated URLs."""
import json
import re
from datetime import datetime, timezone
from .catalog import CORE
from .evidence import extract_doc, preprints
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

from .sources import CACHE, EPMC, get

DOI = re.compile(r"(?i)\b10\.\d{4,9}/[a-z0-9_.:/+-]+")
URL = re.compile(r"https?://[^\s<>\[\]\"'()]+", re.I)
DATA_REPOS = re.compile(r"^10\.(?:5281|6084|5061|1594|7910|17632|18150|18738|24381|24433|15485|4121|5285|7294)/", re.I)
HEADING = re.compile(r"^(?:availability of )?(?:data|code|software|data and code|data and materials|code and data)(?: availability)?(?: statement)?\s*:?$", re.I)
RESOURCE_KINDS = {"Dataset": "data", "Software": "code"}


def valid_url(url):
    """Drop malformed addresses, including truncated hostnames printed in papers."""
    if not isinstance(url, str) or len(url) > 600 or re.search(r'[\s<>"\\]', url):
        return False
    try:
        parts = urlparse(url)
        host = parts.hostname or ""
        if parts.scheme not in ("http", "https") or parts.username is not None or parts.password is not None:
            return False
        if not re.fullmatch(r"(?:[a-z0-9][a-z0-9-]*\.)+[a-z]{2,63}", host) or parts.port == 0:
            return False
        if host in ("doi.org", "dx.doi.org") and re.match(r"^/10\.(1038|1111|1073|1017|1002|1016|1126|1029|5194|1007|1088|3389|1371|1175|1093)/", parts.path):
            return False
    except ValueError:
        return False
    return url.rstrip("/") != "https://www.nature.com"


def clean_links(paper):
    if "links" in paper:
        paper["links"] = [entry for entry in paper["links"] if valid_url(entry.get("url"))]


def add(p, kind, url, source, label=""):
    url = url.strip().rstrip(".,;:]）")
    if DOI.fullmatch(url):
        url = "https://doi.org/" + url
    if not valid_url(url):
        return
    if urlparse(url).hostname in ("github.com", "gitlab.com") and kind == "data":
        kind = "project"
    links = p.setdefault("links", [])
    for link in links:
        if link["url"].rstrip("/") == url.rstrip("/"):
            if kind != link["kind"] and {link["kind"], kind} <= {"data", "code", "both"}:
                link["kind"] = "both"
            if label and not link.get("label"):
                link["label"] = label[:125]
            return
    entry = {"kind": kind, "url": url, "source": source}
    if label:
        entry["label"] = label[:125]
    links.append(entry)


def extract(p, content, xml=True):
    doc = BeautifulSoup(content, "xml" if xml else "html.parser", from_encoding="utf-8" if isinstance(content, bytes) else None)
    if xml:
        ident = doc.find("article-id", {"pub-id-type": "doi"})
        if not ident or ident.get_text(strip=True).lower() != p["doi"]:
            return False
    else:
        ident = doc.find("meta", {"name": "citation_doi"})
        if not ident or ident.get("content", "").lower() != p["doi"]:
            return False
    if not p.get("_abstract"):
        abstract = doc.find("abstract") if xml else doc.select_one('#Abs1-content')
        if abstract:
            p["_abstract"] = abstract.get_text(" ", strip=True)
            p["basis"] = "Europe PMC" if xml else "Nature"
    source = "Europe PMC" if xml else "Nature"
    extract_doc(p, doc, source)
    found = False
    for head in doc.find_all("title" if xml else ["h2", "h3"]):
        heading = head.get_text(" ", strip=True).lower()
        if not HEADING.fullmatch(heading):
            continue
        sec = head.find_parent(["sec", "notes"] if xml else "section")
        if not sec or (found and sec.get("sec-type") == "data-availability-statement"):
            continue
        found = True
        kind = "data" if "data" in heading else "code"
        if ("code" in heading and "data" in heading) or re.search(r"code and data|data and code", sec.get_text(" ", strip=True), re.I):
            kind = "both"
        body = sec.get_text(" ", strip=True)
        p["statement"] = source
        if re.search(r"(?:upon|on) (?:reasonable )?request|contact the|from the corresponding author", body, re.I):
            p["request"] = True
        if re.search(r"not (?:publicly |freely )?available|under licen[cs]e|restricted|proprietary|confidential|commercial licen[cs]|subscription", body, re.I):
            p["restricted"] = True
        if re.search(r"source data|supplementary (?:data|information|material|table|file|code)", body, re.I):
            p["supplement"] = True
        for a in sec.find_all(["ext-link", "a", "uri"]):
            href = a.get("xlink:href") or a.get("href") or ""
            if not href.startswith("#"):
                add(p, kind, href, source)
        for url in URL.findall(body):
            add(p, kind, url, source)
        for doi in DOI.findall(URL.sub(" ", body)):
            add(p, kind, doi.rstrip("."), source)
        for ref in sec.find_all("xref", {"ref-type": "bibr"}):
            target = doc.find("ref", id=ref.get("rid", ""))
            if target:
                cited = target.get_text(" ", strip=True)
                for doi in DOI.findall(cited):
                    if DATA_REPOS.search(doi):
                        add(p, kind, doi.rstrip("."), source)
        for project in re.findall(r"\bPRJ[NDE][A-Z]\d+\b", body):
            if not any(project in x["url"] for x in p.get("links", [])):
                add(p, "data", "https://www.ncbi.nlm.nih.gov/bioproject/" + project, source, project)
    return found


def datacite(rows):
    by_doi = {p["doi"]: p for p in rows}
    for start in range(0, len(rows), 20):
        dois = [p["doi"] for p in rows[start:start + 20]]
        q = "relatedIdentifiers.relatedIdentifier:(" + " OR ".join('"' + d + '"' for d in dois) + ")"
        try:
            data = json.loads(get("https://api.datacite.org/dois", {"query": q, "page[size]": 100}, timeout=18, tries=2))
            for item in data["data"]:
                attr = item["attributes"]
                kind = RESOURCE_KINDS.get(attr["types"]["resourceTypeGeneral"])
                if not kind:
                    continue
                for ref in attr.get("relatedIdentifiers", []):
                    d = str(ref.get("relatedIdentifier", "")).lower().removeprefix("https://doi.org/")
                    if d in by_doi and ref.get("relationType") in {"IsSupplementTo", "IsReferencedBy", "IsSourceOf", "IsPartOf", "IsDocumentedBy", "IsCitedBy"}:
                        add(by_doi[d], kind, item["id"], "DataCite", attr["titles"][0]["title"])
            for d in dois:
                by_doi[d]["checkedData"] = datetime.now(timezone.utc).date().isoformat()
        except (requests.RequestException, KeyError, IndexError, ValueError, TypeError):
            print("::warning::DataCite lookup incomplete", flush=True)
            break


def pmc_lookup(p):
    file = CACHE / (p["pmc"] + ".xml")
    try:
        content = file.read_bytes() if file.exists() else get(EPMC + p["pmc"] + "/fullTextXML", timeout=40, tries=2)
        if extract(p, content):
            file.parent.mkdir(exist_ok=True)
            file.write_bytes(content)
    except requests.RequestException:
        print("PMC full text unavailable", p["pmc"], flush=True)


def resources(rows, max_pages=30):
    for p in rows:
        # Only trust literal repository links, never infer a repository from a paper title.
        abstract = p.get("_abstract","")
        for url in URL.findall(abstract):
            try:
                host = urlparse(url).hostname
            except ValueError:
                continue
            if host in {"github.com","gitlab.com","codeberg.org","huggingface.co"}:
                add(p, "project", url, "公开摘要")
            elif host in {"zenodo.org","figshare.com","datadryad.org","data.mendeley.com","osf.io","doi.pangaea.de"}:
                add(p, "related", url, "公开摘要")
        for doi in DOI.findall(abstract):
            if DATA_REPOS.search(doi):
                add(p,"related",doi.rstrip("."),"公开摘要")
        for key in ("is-supplemented-by", "has-part", "references"):
            for ref in p.get("_relations", {}).get(key, []):
                val = ref.get("id", "")
                if DATA_REPOS.search(val):
                    add(p, "related", val, "Crossref")
    with ThreadPoolExecutor(max_workers=3) as pool:
        ordered = sorted(rows,key=lambda p: p.get("checkedData",""))
        lookup = pool.submit(datacite, ordered[:320])
        arxiv = pool.submit(preprints, rows, min(15,max_pages))
        list(pool.map(pmc_lookup, [p for p in rows if p.get("pmc") and not p.get("material")][:48]))
        lookup.result()
        arxiv.result()
    # Serial public landing pages only. Stop on a site restriction or repeated service failure.
    import time
    for p in [x for x in rows if not x.get("material") and (x["journal"] in CORE or x["journal"]=="nature") and x["doi"].startswith("10.1038/")][:max_pages]:
        try:
            page = get("https://www.nature.com/articles/" + p["doi"].split("/")[-1], timeout=16, tries=1)
            extract(p, page, xml=False)
            time.sleep(1.5)
        except requests.RequestException as error:
            if error.response is None or error.response.status_code in (401, 403, 429, 503):
                print("::warning::Publisher access limited, using indexed records and open repositories.")
                break
