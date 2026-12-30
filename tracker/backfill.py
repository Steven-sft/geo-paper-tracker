"""An archive-wide reading queue. A batch limit never removes remaining work."""
from argparse import ArgumentParser
from collections import deque
from datetime import datetime, timedelta, timezone
from pathlib import Path
import subprocess
import time
import requests

from . import digest, evidence, figures, recovery

TZ=timezone(timedelta(hours=8))
ERRORS=(requests.RequestException,ValueError,TypeError,KeyError,AttributeError,IndexError,subprocess.TimeoutExpired,OSError)


def stamp():
    return datetime.now(TZ).isoformat(timespec="seconds")


def images(p):
    return p.get("material",{}).get("figures",[])


def unfinished(p):
    return any(not figures.ready(f.get("guide")) for f in images(p))


def needs_appendix(p):
    return not p.get("appendix") and any(
        f.get("inline") or (evidence.trusted(f["url"],evidence.PDF_HOSTS) and f["url"].lower().endswith(".pdf")
        and not any(word in f["name"].lower() for word in ("peer review","reporting summary","referee")))
        for f in p.get("material",{}).get("files",[]))


def clean(p):
    q=p.get("queue",{})
    if digest.done(p) or (digest.usable(p) and q.get("paper",{}).get("reason")=="source"):
        q.pop("paper",None)
    if not unfinished(p):
        q.pop("figure",None)
    if not needs_appendix(p):
        q.pop("appendix",None)
    if images(p):
        q.pop("search",None)
    if not q or p.get("notice"):
        p.pop("queue",None)


def progress(rows, refreshed=None):
    papers=[p for p in rows if not p.get("notice")]
    latest=max((p["date"] for p in papers),default=None)
    newest=[p for p in papers if p["date"]==latest]
    all_figs=[f for p in papers for f in images(p)]
    count=sum(digest.done(p) for p in papers)
    return dict(refreshed=refreshed or stamp(),total=len(papers),complete=count,remaining=len(papers)-count,
                latest=latest,latestTotal=len(newest),latestComplete=sum(digest.done(p) for p in newest),
                waitingSource=sum(p.get("queue",{}).get("paper",{}).get("reason")=="source" for p in papers),
                figures=len(all_figs),explained=sum(bool(figures.ready(f.get("guide"))) for f in all_figs),
                illustrated=sum(bool(images(p)) for p in papers),
                appendix=sum(bool(p.get("appendix")) for p in papers))


def due(p,job,now):
    return p.get("queue",{}).get(job,{}).get("nextAt","")<=now


def postpone(p,job,reason):
    now=datetime.now(TZ)
    q=p.setdefault("queue",{})
    n=q.get(job,{}).get("attempts",0)+1
    delay={"source":24,"model":1,"caption":12,"document":48,"network":2}[reason]
    delta=timedelta(hours=min(delay*2**min(n-1,4),168))
    q[job]=dict(attempts=n,reason=reason,at=now.isoformat(timespec="seconds"),
                nextAt=(now+delta).isoformat(timespec="seconds"))


def ordered(rows,offset=0):
    """Four newest by publication date, one from the oldest end, then repeat."""
    pending=deque(sorted(rows,key=lambda p:(p["date"],bool(p.get("tags")),len(p.get("tags",[])),p["doi"])))
    i=offset
    while pending:
        yield pending.popleft() if i%5==4 else pending.pop()
        i+=1


def study(p):
    if not digest.usable(p):
        recovery.visit(p)
    if not digest.usable(p):
        postpone(p,"paper","source")
        return
    digest.make(p)
    if not digest.done(p):
        postpone(p,"paper","model")


def describe(p):
    if not figures.pending_pairs(p):
        recovery.visit(p)
    pairs=figures.pending_pairs(p)
    if not pairs:
        postpone(p,"figure","caption")
        return
    n=1 if p.get("queue",{}).get("figure") else 3
    made=figures.explain(p,pairs[:n])
    if made<min(n,len(pairs)):
        postpone(p,"figure","model")
    else:
        p.get("queue",{}).pop("figure",None)


def supplement(p):
    if not p.get("_inline") and any(f.get("inline") for f in p["material"]["files"]):
        recovery.visit(p)
    if p.get("_inline") or p.get("_pdf") or evidence.read_pdf(p):
        evidence.summarize_appendix(p)
        if not p.get("appendix"):
            postpone(p,"appendix","model")
    else:
        postpone(p,"appendix","document")


def search(p):
    recovery.visit(p)
    if not images(p):
        postpone(p,"search","document")


def work(rows,limit,seconds,checkpoint=None,discover=True,state=None):
    if state is None:
        state={}
    stop=time.monotonic()+seconds
    when=stamp()
    items=[p for p in rows.values() if not p.get("notice")]
    for p in items:
        clean(p)
    def select(job,pred):
        return deque(ordered([p for p in items if pred(p) and due(p,job,when)],state.get("cursor",0)))
    queues=dict(paper=select("paper",lambda p:not digest.done(p)),
                figure=select("figure",unfinished),appendix=select("appendix",needs_appendix),
                search=select("search",lambda p:discover and not images(p) and not p.get("material") and recovery.can_visit(p)))
    handlers=dict(paper=study,figure=describe,appendix=supplement,search=search)
    checked=set()
    total=failed=0
    # Alternate independent jobs. Requeue partially explained papers in this batch.
    cadence=["paper","figure","paper","paper","figure","paper","appendix","paper","search"]
    while any(queues.values()) and total<limit and time.monotonic()<stop:
        for job in cadence:
            if total>=limit or time.monotonic()>=stop or failed>=3:
                return total
            if not queues[job]:
                continue
            p=queues[job].popleft()
            if job=="search" and (p.get("material") or p.get("_visited")):
                continue
            if job=="paper" and not digest.usable(p) and p["doi"] not in checked:
                batch=[p]+[q for q in list(queues["paper"])[:25] if q["doi"] not in checked and not digest.usable(q)][:14]
                recovery.batch(batch)
                checked.update(q["doi"] for q in batch)
            had_fig=bool(images(p))
            had_files=needs_appendix(p)
            try:
                handlers[job](p)
                if job in ("paper","figure") and not p.get("queue",{}).get(job):
                    failed=0
            except ERRORS as exc:
                print("::warning::",job,p["doi"],type(exc).__name__,flush=True)
                net=isinstance(exc,requests.RequestException)
                postpone(p,job,"network" if net else "model")
                if net and job in ("paper","figure"):
                    failed+=1
            clean(p)
            if (not had_fig or job=="figure") and unfinished(p) and due(p,"figure",stamp()):
                queues["figure"].append(p)
            if not had_files and needs_appendix(p):
                queues["appendix"].append(p)
            if job=="paper":
                state["cursor"]=(state.get("cursor",0)+1)%5
            total+=1
            print(total,job,p["date"],p["doi"],p.get("queue",{}).get(job,{}).get("reason","ok"),flush=True)
            if checkpoint and total%10==0:
                checkpoint()
    return total


def run(data,path,limit=160,seconds=1350,import_cache=True):
    from .__main__ import publish
    rows={p["doi"]:p for p in data["papers"]}
    if import_cache:
        recovery.restore(rows)
    def save(quiet=True):
        publish(rows,data,data["health"],data["start"],datetime.fromisoformat(data["updated"]),
                data["added"],path,quiet=quiet)
    n=work(rows,limit,seconds,lambda:save(),state=data)
    save(False)
    return n


def main():
    from .__main__ import INDEX,load_index
    cli=ArgumentParser()
    cli.add_argument("--limit",type=int,default=160,help="Work units per invocation, never a daily cap")
    cli.add_argument("--seconds",type=int,default=1350)
    cli.add_argument("--index",type=Path,default=INDEX)
    args=cli.parse_args()
    run(load_index(args.index),args.index,args.limit,args.seconds)


if __name__=="__main__":
    main()
