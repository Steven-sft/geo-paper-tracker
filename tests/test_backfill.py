import copy
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tracker import backfill as queue, digest, figures, recovery
from tracker.__main__ import load_index, publish, merge as refresh
from tracker.publisher import Git, checked, merge, save, same


def paper(n,abstract=True):
    day=(datetime(2025,1,1)+timedelta(days=n)).date().isoformat()
    p=dict(doi=f"10.7777/demo-{n}",date=day,title=f"Example article {n}",firstSeen=day,
           sources=["Crossref"],dateSource="Crossref",journal="other",tags=[],matches=[])
    if abstract:
        p["_abstract"]="Verified remote sensing evidence. "*7
    return p


def finished(p):
    p["analysis"]={"title":"研究题目","summary":"研究发现"}
    p["outline"]={"question":"科学问题","claims":[dict(claim="观点",method="方法",evidence="证据")]}


def shown(p):
    p["material"]=dict(source="Nature",figures=[
        dict(number=str(i),url=f"https://www.nature.com/articles/id#Fig{i}",title="Topic",images=[])
        for i in range(1,5)],files=[])
    p["_figureEvidence"]=[dict(caption="Details for figure "+str(i)) for i in range(1,5)]


def result(n):
    return dict(id=n,**{k:"来自本图的证据"+str(n) for k in figures.FIELDS})


def meta(*rows):
    return dict(papers=list(rows),health={},updated="2026-12-30T08:30+08:00",start="2026-12-01",added=0)


class TestBackfill(unittest.TestCase):
    def test_archive_oldest_latest_and_resume_without_tags(self):
        rows=[paper(i) for i in range(9)]
        rows[-1]["notice"]=True
        records={p["doi"]:p for p in rows}
        state={}
        with patch("tracker.digest.make",side_effect=finished) as model:
            for _ in range(5):
                queue.work(records,1,60,state=state)
            self.assertEqual([c.args[0]["doi"] for c in model.call_args_list],
                             [rows[i]["doi"] for i in (7,6,5,4,0)])
            queue.work(records,12,60,state=state)
            queue.work(records,12,60,state=state)
            self.assertEqual(model.call_count,8)
            self.assertEqual(queue.progress(rows)["remaining"],0)
            self.assertFalse(digest.done(rows[8]))

    def test_not_enough_evidence_backoff_then_resume(self):
        p=paper(1,False)
        with patch("tracker.recovery.batch"),patch("tracker.digest.make",side_effect=finished) as make:
            self.assertEqual(queue.work({"x":p},3,20),1)
            self.assertEqual(p["queue"]["paper"]["reason"],"source")
            self.assertEqual(queue.work({"x":p},3,20),0)
            make.assert_not_called()
            p["_abstract"]="Recovered public evidence "*10
            queue.work({"x":p},3,20)
            self.assertTrue(digest.done(p))
            self.assertNotIn("queue",p)

    def test_one_failure_does_not_stop_other_papers(self):
        rows=[paper(i) for i in (1,2)]
        def infer(p):
            if p is rows[1]:
                raise ValueError()
            finished(p)
        with patch("tracker.digest.make",side_effect=infer):
            queue.work({p["doi"]:p for p in rows},5,30)
        self.assertTrue(digest.done(rows[0]))
        self.assertEqual(rows[1]["queue"]["paper"]["reason"],"model")

    def test_body_caption_identity_and_reordered_answers(self):
        p=paper(2)
        shown(p)
        with tempfile.TemporaryDirectory() as tmp, patch.object(figures,"CACHE",Path(tmp)),patch.object(figures,"infer") as model:
            model.return_value={"figures":[result(2),result(1),result(3),result(3),result(100)]}
            self.assertEqual(figures.explain(p,figures.pending_pairs(p)[:3]),2)
            figs=queue.images(p)
            self.assertTrue(figs[0]["guide"]["reading"].endswith("1"))
            self.assertTrue(figs[1]["guide"]["data"].endswith("2"))
            self.assertNotIn("guide",figs[2])
            self.assertEqual(len(figures.pending_pairs(p)),2)
            p["_figureEvidence"].pop()
            self.assertEqual(figures.pending_pairs(p),[])

    def test_figure_and_paper_queues_independent(self):
        p=paper(0,False)
        shown(p)
        with tempfile.TemporaryDirectory() as tmp, patch.object(figures,"CACHE",Path(tmp)),patch.object(figures,"infer") as model,patch.object(recovery,"batch"):
            model.side_effect=[{"figures":[result(i) for i in (1,2,3)]},{"figures":[result(1)]}]
            queue.work({"x":p},10,20)
        self.assertEqual(queue.progress([p])["explained"],4)
        self.assertFalse(digest.done(p))

    def test_doi_match_required_on_recovery(self):
        p=paper(0,False)
        body={"results":[{"doi":"10.7777/demo-1","title":p["title"],"type":"article","abstract_inverted_index":{"abc":list(range(55))}}]}
        with patch.object(recovery,"request",return_value=json.dumps(body)),patch.object(recovery,"remember"):
            recovery.batch([p])
            self.assertFalse(digest.usable(p))
            body["results"][0]["doi"]=p["doi"]
            with patch.object(recovery,"request",return_value=json.dumps(body)):
                recovery.batch([p])
        self.assertTrue(digest.usable(p))
        self.assertEqual(p["date"],"2025-01-01")

    def test_version_invalidation_merge_and_remote_progress(self):
        p=paper(0)
        shown(p)
        old=copy.deepcopy(p)
        finished(old)
        p["version"]="v2"
        old["version"]="v1"
        queue.postpone(old,"paper","model")
        recovery.combine(p,old)
        self.assertFalse(digest.done(p))
        self.assertNotIn("queue",p)
        refresh({p["doi"]:p},meta(old),"2026-12-30")
        self.assertNotIn("analysis",p)
        new=copy.deepcopy(p)
        finished(new)
        queue.images(new)[0]["guide"]=result(1)
        queue.images(p)[1]["guide"]=result(2)
        both=merge(meta(p),meta(new))["papers"][0]
        self.assertEqual(queue.progress([both])["explained"],2)
        self.assertTrue(digest.done(both))
        queue.images(new)[2]["guide"]=result(3)
        queue.images(new)[2]["url"]+="changed"
        recovery.combine(both,new)
        self.assertEqual(queue.progress([both])["explained"],2)

    def test_history_kept_and_private_text_removed(self):
        p=paper(0)
        shown(p)
        p["_inline"]=["private material"]
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"feed.js"
            publish({},meta(p),{},"2026-12-01",datetime.fromisoformat("2026-12-30T08:30+08:00"),0,path,quiet=True)
            d=checked(path.read_bytes())
            self.assertEqual(d["papers"][0]["date"],"2025-01-01")
            self.assertNotIn("private material",str(d))
            self.assertNotIn("_figureEvidence",str(d))
            self.assertNotIn("_abstract",str(d))
            self.assertEqual(d["updated"],"2026-12-30T08:30+08:00")
            self.assertTrue(same(d,dict(d,progress={})))

    def test_race_with_another_publisher_only_fast_forwards_feed(self):
        old=Path.cwd()
        with tempfile.TemporaryDirectory() as tmp:
            try:
                os.chdir(tmp)
                def git(*args):
                    return subprocess.check_output(["git",*args],stderr=subprocess.DEVNULL)
                git("init","-q","--bare","-b","main","origin.git")
                git("init","-q","-b","main","worker")
                os.chdir("worker")
                git("remote","add","origin",str(Path("../origin.git").resolve()))
                path=Path("site/feed.js")
                path.parent.mkdir()
                pub=meta(paper(1),paper(2))
                save(pub,path)
                git("add",str(path))
                git("-c","user.name=Test","-c","user.email=test@example.com","commit","-qm","seed")
                git("push","origin","HEAD:main")
                client=Git(cloud=True)
                try:
                    parent,data=client.snapshot()
                    finished(data["papers"][0])
                    save(data,path)
                    sha=client.commit(parent,path.read_bytes())
                    git("push","origin",sha+":refs/heads/main")
                    finished(pub["papers"][0])
                    save(pub,path)
                    client.send(path)
                    _,both=client.snapshot()
                    self.assertEqual(both["progress"]["complete"],2)
                    before=git("rev-parse","FETCH_HEAD")
                    client.send(path)
                    client.snapshot()
                    self.assertEqual(before,git("rev-parse","FETCH_HEAD"))
                finally:
                    client.close()
            finally:
                os.chdir(old)
