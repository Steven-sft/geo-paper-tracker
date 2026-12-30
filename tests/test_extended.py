"""Offline integration tests for extended discovery, reuse and daily scheduling."""
from datetime import datetime
from unittest import TestCase
from unittest.mock import patch

import requests

from tracker.__main__ import main, merge, TZ
from tracker.analysis import balanced
from tracker.discovery import arxiv_search, window, alternate_topics
from tracker.extended import normalize, collect, prune_versions
from tracker.sciencedirect import attach_pages, crossref_pii
import json

START, END = "2026-03-01", "2026-03-31"
TITLE = "Remote sensing of ice sheets in Greenland"
DOI = "10.1016/j.rse.2026.101"
ENTRY = {"type": "journal-article", "ISSN": ["0034-4257"], "title": [TITLE],
         "DOI": DOI, "published-online": {"date-parts": [[2026,3,25]]},
         "published": {"date-parts": [[2027,4,2]]}}
ATOM = """<feed xmlns="http://www.w3.org/2005/Atom"
 xmlns:a="http://arxiv.org/schemas/atom" xmlns:o="http://a9.com/-/spec/opensearch/1.1/">
 <o:totalResults>1</o:totalResults><entry><id>https://arxiv.org/abs/2603.12345v2</id>
 <published>2026-03-22T07:00:00Z</published><updated>2026-03-30T07:00:00Z</updated>
 <title>Remote sensing of land cover</title><summary>Geospatial imagery</summary>
 <a:primary_category term="cs.CV"/><a:doi>10.1016/j.rse.2026.101</a:doi></entry></feed>"""


class DiscoveryTests(TestCase):
    @patch("tracker.discovery.get", return_value=ATOM.encode())
    def test_preprint_version_and_journal_are_distinct(self, get):
        rows = list(arxiv_search(START,END))
        self.assertIn("submittedDate:[202603010000 TO 202603312359]",get.call_args.args[1]["search_query"])
        papers, _ = collect(START,END,prepared=(({},{}),[("arXiv","atom",rows),("Crossref","journals",[ENTRY])]))
        p = papers["10.48550/arxiv.2603.12345"]
        self.assertEqual((p["kind"],p["date"],p["updatedAt"],p["version"],p["journalDoi"]),
                         ("preprint","2026-03-22","2026-03-30","v2",DOI))
        self.assertEqual(len(papers),2)
        merge(papers,{"papers":[dict(p,version="v1",analysis={"title":"old"})]},END)
        self.assertNotIn("analysis",p)

    @patch("tracker.sciencedirect.time.sleep")
    @patch("tracker.sciencedirect.get")
    def test_sciencedirect_matches_title_and_issn_only(self,get,_):
        p = normalize("Crossref",ENTRY,START,END)
        self.assertEqual((p["journal"],p["date"]),("elsevier","2026-03-25"))
        get.return_value = (f"<rss><channel><item><title>{TITLE}</title><pubDate>2027-05-01</pubDate>"
                            "<link>https://www.sciencedirect.com/science/article/pii/S0034425726123?via=rss</link>"
                            "</item></channel></rss>").encode()
        self.assertEqual(attach_pages([p])["matched"],1)
        self.assertEqual((p["pii"],p["date"]),("S0034425726123","2026-03-25"))

    def test_dates_and_notices(self):
        self.assertEqual(window(START,END),"2026-03-18")
        for entry in (dict(ENTRY,published=None,**{"published-online":{"date-parts":[[2026,3]]}}),
                      dict(ENTRY,title=["Issue Information"]),dict(ENTRY,DOI='10.1234/bad"href')):
            self.assertIsNone(normalize("Crossref",entry,START,END))

    @patch("tracker.sciencedirect.get")
    def test_elsevier_pii_does_not_change_date(self,get):
        p = normalize("Crossref",ENTRY,START,END)
        ident="S0034425726100234"
        record={"DOI":DOI,"ISSN":["0034-4257"],"alternative-id":[ident],
                "resource":{"primary":{"URL":"https://linkinghub.elsevier.com/retrieve/pii/"+ident}}}
        get.return_value=json.dumps({"message":{"items":[record],"total-results":1}})
        self.assertEqual(crossref_pii([p]),1)
        self.assertEqual((p["date"],p["pii"]),("2026-03-25",ident))
        record["alternative-id"]=["other"]
        get.return_value=json.dumps({"message":{"items":[record],"total-results":1}})
        self.assertEqual(crossref_pii([normalize("Crossref",ENTRY,START,END)]),0)

    @patch("tracker.discovery.TERMS",["remote sensing"])
    @patch("tracker.discovery.time.sleep")
    @patch("tracker.discovery.get")
    def test_fallback_search_requires_title_phrase(self,get,_):
        get.return_value=json.dumps({"message":{"items":[ENTRY,dict(ENTRY,title=["Remote work"])]}})
        self.assertEqual(list(alternate_topics(START,END,0)),[ENTRY])

    def test_versions(self):
        rows = {x:{} for x in ("10.20944/preprints202603.1.v1","10.20944/preprints202603.1.v10",DOI)}
        prune_versions(rows)
        self.assertEqual(set(rows),{"10.20944/preprints202603.1.v10",DOI})
        self.assertEqual(normalize("Crossref",dict(ENTRY,DOI="10.5194/egusphere-2026-110-v1"),START,END)["doi"],
                         "10.5194/egusphere-2026-110")

    def test_partial_outage(self):
        def outage():
            raise requests.Timeout()
            yield
        rows,h = collect(START,END,prepared=(({},{}),[("OpenAlex","a",outage()),("Crossref","b",[ENTRY,ENTRY])]))
        self.assertIsNone(h["expanded"]["OpenAlex · a"])
        self.assertEqual(list(rows),[DOI])
        with self.assertRaises(RuntimeError):
            collect(START,END,prepared=(({},{}),[("OpenAlex","a",outage())]))

    def test_balanced_sources(self):
        rows = [dict(journal=j, doi=str(i),date=END,tags=["GIS"])
                for i,j in enumerate(["elsevier"]*20+["arxiv","cities","ieee"])]
        self.assertEqual({p["journal"] for p in list(balanced(rows))[:5]},{"elsevier","arxiv","cities","ieee"})

    @patch("sys.argv", ["tracker","--retry-missing"])
    @patch("tracker.__main__.load_index")
    @patch("tracker.__main__.collect")
    def test_successful_day_skips_retry(self, fetch, load):
        load.return_value = {"updated":datetime.now(TZ).isoformat(),
                             "health":{"expanded":{"arXiv · arXiv":10},"complete":True}}
        main()
        fetch.assert_not_called()
