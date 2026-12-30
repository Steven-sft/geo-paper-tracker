"""Recover evidence by stable identifiers, independently of discovery windows."""
import hashlib
import json
import os
import re
import time
from xml.etree import ElementTree as ET
from urllib.parse import urlsplit
import requests

from . import digest, evidence, figures, resources
from .extended import convert, identifier
from .sources import CACHE, get, plain, EPMC
from .sciencedirect import title_key

PRIVATE = ("_abstract","_sections","_inline","_pdf","_pdfUrl","_relations")
EXTRA = ("pmc","statement","restricted","request","supplement","appendix","checkedData")
LIMITED = set()
LAST = {}


def identity(f):
    return f["number"], f["url"], f["title"]


def combine(p, prior):
    """Add same-version results without losing newer readings or mixing captions."""
    if p["doi"]!=prior["doi"] or p.get("version")!=prior.get("version"):
        return
    if prior.get("title") and prior["title"]!=p["title"] and title_key(p["title"])!=title_key(prior["title"]):
        return
    for key in (*PRIVATE,*EXTRA):
        if prior.get(key) and not p.get(key):
            p[key]=prior[key]
    if not digest.done(p) and digest.done(prior):
        p.update(analysis=prior["analysis"],outline=prior["outline"])
        if prior.get("basis"):
            p["basis"]=prior["basis"]
    elif not p.get("analysis") and prior.get("_abstract") and len(prior["_abstract"])>=len(p.get("_abstract","")):
        p["_abstract"]=prior["_abstract"]
        if prior.get("basis"):
            p["basis"]=prior["basis"]
    for link in prior.get("links",[]):
        resources.add(p,link["kind"],link["url"],link["source"],link.get("label",""))
    old=prior.get("material",{})
    src=old.get("figures",[])
    cur=p.get("material",{}).get("figures",[])
    if old and (not p.get("material") or (len(src)>len(cur) and {identity(f) for f in cur}<={identity(f) for f in src})):
        p["material"]=old
        p.pop("_figureEvidence",None)
    targets=p.get("material",{}).get("figures",[])
    if prior.get("_figureEvidence") and list(map(identity,targets))==list(map(identity,src)):
        p["_figureEvidence"]=prior["_figureEvidence"]
    guides={identity(f):f["guide"] for f in src+cur if figures.ready(f.get("guide"))}
    for f in targets:
        if identity(f) in guides and not figures.ready(f.get("guide")):
            f["guide"]=guides[identity(f)]
    for key,state in prior.get("queue",{}).items():
        if state.get("at","")>p.get("queue",{}).get(key,{}).get("at",""):
            p.setdefault("queue",{})[key]=state


def remember(p):
    if not (digest.usable(p) or p.get("_figureEvidence")):
        return
    path=CACHE/"recovered"/(hashlib.sha256(p["doi"].encode()).hexdigest()+".json")
    path.parent.mkdir(exist_ok=True,parents=True)
    keys=("doi","title","version","basis","material","links","_figureEvidence",*PRIVATE,*EXTRA)
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps({k:p[k] for k in keys if k in p},ensure_ascii=False),encoding="utf8")
    tmp.replace(path)


def restore(rows):
    """Read private scan caches, never publishing full abstracts or captions."""
    scans=sorted(CACHE.glob("scan-v2-*.json"),key=lambda x:x.stem[-10:],reverse=True)
    for path in scans[:4]:
        try:
            source,_=json.loads(path.read_text(encoding="utf8"))
        except (OSError,ValueError):
            continue
        for doi,p in source.items():
            if doi in rows:
                combine(rows[doi],p)
    for folder in ("recovered","figure-papers"):
        for path in (CACHE/folder).glob("*.json"):
            try:
                saved=json.loads(path.read_text(encoding="utf8"))
                if saved["doi"] in rows:
                    combine(rows[saved["doi"]],saved)
            except (OSError,ValueError,KeyError):
                continue
    for p in rows.values():
        if not p.get("notice"):
            digest.restore(p)


def request(url,args=None,delay=1):
    host=urlsplit(url).hostname
    if host in LIMITED:
        raise requests.RequestException("Cooling down")
    time.sleep(max(0,delay-(time.monotonic()-LAST.get(host,0))))
    try:
        return get(url,args,timeout=18,tries=1)
    except requests.RequestException as e:
        if e.response is None or e.response.status_code in (401,403,429,503):
            LIMITED.add(host)
        raise
    finally:
        LAST[host]=time.monotonic()


def batch(rows):
    missing={p["doi"]:p for p in rows if not digest.usable(p) and identifier(p["doi"]) and not p.get("arxivId")}
    for src in ("OpenAlex","Europe PMC","Crossref"):
        ids=[doi for doi,p in missing.items() if not digest.usable(p) and re.fullmatch(r"[\w./:()\-]+",doi)]
        if not ids:
            break
        try:
            if src=="OpenAlex":
                args={"filter":"doi:"+"|".join(ids),"per_page":len(ids),"select":"doi,title,type,ids,abstract_inverted_index"}
                if os.getenv("OPENALEX_API_KEY"):
                    args["api_key"]=os.environ["OPENALEX_API_KEY"]
                items=json.loads(request("https://api.openalex.org/works",args))["results"]
            elif src=="Europe PMC":
                args={"query":" OR ".join('DOI:"'+s+'"' for s in ids),"format":"json","resultType":"core","pageSize":50}
                items=json.loads(request(EPMC+"search",args))["resultList"]["result"]
            else:
                args={"filter":",".join("doi:"+s for s in ids),"rows":len(ids),"select":"DOI,title,type,abstract"}
                if os.getenv("CROSSREF_MAILTO"):
                    args["mailto"]=os.environ["CROSSREF_MAILTO"]
                items=json.loads(request("https://api.crossref.org/works",args))["message"]["items"]
            for obj in items:
                art=convert(src,obj)
                if not art:
                    continue
                p=missing.get(identifier(art["doi"]))
                if not p or (art.get("title") and title_key(art["title"])[:45]!=title_key(p["title"])[:45]):
                    continue
                pmc=str(art.get("pmc") or "").rstrip("/").split("/")[-1]
                if re.fullmatch("PMC[0-9]+",pmc):
                    p["pmc"]=pmc
                abstract=plain(art.get("abstract"))
                if len(abstract)>=140:
                    p.update(_abstract=abstract[:10000],basis=src)
                    remember(p)
        except (requests.RequestException,ValueError,KeyError,TypeError,AttributeError,IndexError) as e:
            print("Metadata retry",src,type(e).__name__,flush=True)
    pre={p["arxivId"]+p.get("version",""):p for p in rows if p.get("arxivId") and not digest.usable(p)}
    if pre:
        try:
            doc=ET.fromstring(request("https://export.arxiv.org/api/query",{"id_list":",".join(pre),"max_results":len(pre)},3.3))
            for entry in doc.findall("{*}entry"):
                p=pre.get(entry.findtext("{*}id","").split("/")[-1])
                if p and title_key(entry.findtext("{*}title",""))==title_key(p["title"]):
                    p.update(_abstract=plain(entry.findtext("{*}summary","")),basis="arXiv")
                    remember(p)
        except (requests.RequestException,ET.ParseError):
            pass


def can_visit(p):
    return bool(p.get("arxivId") or p.get("pmc") or re.fullmatch(r"10\.1038/[a-zA-Z0-9.-]+",p["doi"]))


def visit(p):
    """Read only verified public pages. Stop querying restricted providers this run."""
    if p.get("_visited"):
        return
    p["_visited"]=True
    source=p.get("material",{}).get("source")
    urls=[]
    if re.fullmatch(r"PMC\d+",p.get("pmc","")):
        urls.append(("Europe PMC",EPMC+p["pmc"]+"/fullTextXML",CACHE/(p["pmc"]+".xml"),1))
    if re.fullmatch(r"10\.1038/[\w.-]+",p["doi"]):
        url="https://www.nature.com/articles/"+p["doi"][8:]
        urls.append(("Nature",url,evidence.file_for(url),2.5))
    if re.fullmatch(r"\d{4}\.\d{4,5}(v\d+)?",p.get("arxivId","")+p.get("version","")):
        url="https://arxiv.org/html/"+p["arxivId"]+p.get("version","")
        urls.append(("arXiv",url,evidence.file_for(url),3.3))
    for src,url,path,delay in sorted(urls,key=lambda x:x[0]!=source):
        try:
            cached=path.is_file() and time.time()-path.stat().st_mtime<7*86400
            content=path.read_bytes() if cached else request(url,delay=delay)
            if len(content)>12000000:
                continue
            if src=="arXiv":
                evidence.read_preprint(p,content)
            else:
                resources.extract(p,content,xml=src=="Europe PMC")
            if p.get("_figureEvidence") or p.get("_sections"):
                if not cached:
                    path.parent.mkdir(parents=True,exist_ok=True)
                    path.write_bytes(content)
                break
        except requests.RequestException:
            continue
    remember(p)
