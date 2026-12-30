import json
import os
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

import requests

from tracker.__main__ import TZ, load_index, main, merge, publish
from tracker.analysis import enrich, generate, risky, valid, verify_inference
from tracker.sources import collect, crossref, plain, publication_date, set_publication
from tracker.resources import add, clean_links, extract, valid_url
from tracker.topics import classify

DOI = "10.1038/s41467-026-12345-x"
DAY = "2026-03-01"


def record():
    return dict(doi=DOI, journal="comm", title="Satellite imagery of urban expansion",
                date=DAY, sources=["Crossref"], _abstract="public evidence " * 24)


class TestTracker(unittest.TestCase):
    def test_classifier(self):
        p = record()
        classify(p)
        self.assertIn("测绘遥感", p["tags"])
        self.assertIn("空间分析", p["tags"])
        for title in ("Mapping satellite cells in Oceania", "Spatial transcriptomics", "Author Correction: urban expansion"):
            p["title"] = title
            classify(p)
            self.assertEqual(p["tags"], [])
        self.assertTrue(p["notice"])

    def test_text(self):
        self.assertEqual(plain("<jats:p>CO&lt;sub&gt;2&lt;/sub&gt;</jats:p>"), "CO2")

    def test_publication_date_precision(self):
        self.assertEqual(publication_date("2024-02-29"), "2024-02-29")
        for value in (None, "2026", "2026-03", "2026-02-29", "2026-03-01T15:00", "20260301"):
            self.assertIsNone(publication_date(value))

    def test_publication_sources_stable_when_crossref_is_unavailable(self):
        old = record()
        old["firstSeen"] = "2026-03-07"
        row = {**record(), "date": "2026-03-02", "sources": ["OpenAlex"]}
        merge({DOI: row}, {"papers": [old]}, "2026-03-08")
        self.assertEqual(row["date"], DAY)
        self.assertEqual(row["dateSource"], "Crossref")
        self.assertEqual(row["firstSeen"], old["firstSeen"])
        self.assertEqual(row["publicationDates"], {"OpenAlex": "2026-03-02", "Crossref": DAY})
        new = {**record(), "date": "2026-02-28"}
        set_publication(new, row)
        self.assertEqual(new["date"], "2026-02-28")
        self.assertEqual(new["publicationDates"]["OpenAlex"], "2026-03-02")

    @patch("tracker.analysis.generate")
    @patch.dict("os.environ", {"GITHUB_STEP_SUMMARY": ""})
    def test_live_verification_does_not_reuse_or_overwrite_existing_text(self, generate_mock):
        p = {**record(), "dateSource": "Crossref", "analysis": {"title": "原有校订"}}
        generate_mock.return_value = dict(title="新测试", summary="摘要", method="方法",
                                          surprise="反差", idea="灵感", limit="局限", relevant=True,
                                          steps=["下载", "分析", "核对"])
        verify_inference([p])
        generate_mock.assert_called_once()
        self.assertEqual(p["analysis"], {"title": "原有校订"})
        generate_mock.return_value = {}
        with self.assertRaises(RuntimeError):
            verify_inference([p])

    def test_xml_notes_and_merge(self):
        xml = f"""<article><article-id pub-id-type="doi">{DOI}</article-id>
        <notes><title>Data availability</title><p>10.5281/zenodo.123. Extra files available upon request.</p></notes>
        <sec><title>Code availability</title><p>https://doi.org/10.5281/zenodo.123.</p></sec>
        <ref-list>https://github.com/other/paper</ref-list></article>"""
        p = record()
        self.assertTrue(extract(p, xml))
        self.assertEqual(len(p["links"]), 1)
        self.assertEqual(p["links"][0]["kind"], "both")
        self.assertTrue(p["request"])
        self.assertFalse(extract(p, xml.replace(DOI, "wrong")))

    def test_html_permissions_and_untrusted_links(self):
        html = f"""<meta name="citation_doi" content="{DOI}"><section><h2>Data availability</h2>
        <p>Available under license <a href="https://example.org/download">here</a>.</p></section>"""
        p = record()
        self.assertTrue(extract(p, html, xml=False))
        self.assertTrue(p["restricted"])
        for link in ("javascript:alert(5)", "https://foo@example.org", "file:///tmp/x", "https://doi.org/10.1038/s1234"):
            add(p, "code", link, "Test")
        self.assertEqual(len(p["links"]), 1)

    @patch("tracker.sources.get")
    @patch("tracker.sources.time.sleep")
    def test_pagination(self, sleep, get):
        row = {"DOI": DOI, "title": ["X"], "published-online": {"date-parts": [[2026, 3, 1]]}}
        get.return_value = json.dumps({"message": {"total-results": 2, "items": [row]}})
        self.assertEqual(len(list(crossref("2041-1723", DAY, DAY))), 2)
        self.assertEqual(get.call_args.args[1]["offset"], 1)

    @patch("builtins.print")
    def test_three_sources_dedup_and_failure(self, output):
        item = (DOI, DAY, "Satellite data", "abstract", "PMC1234", None)
        with patch("tracker.sources.crossref", return_value=[item]), \
             patch("tracker.sources.europe", return_value=[item]), \
             patch("tracker.sources.openalex", side_effect=requests.Timeout):
            found, status = collect(DAY, DAY)
        self.assertEqual(list(found), [DOI])
        self.assertEqual(found[DOI]["sources"], ["Crossref", "Europe PMC"])
        self.assertIsNone(status["comm"]["OpenAlex"])
        with patch("tracker.sources.get", side_effect=requests.Timeout):
            with self.assertRaises(RuntimeError):
                collect(DAY, DAY)

    @patch.dict("os.environ", {"GITHUB_STEP_SUMMARY": ""})
    def test_archive(self):
        p = record()
        p["title"] += " </script>"
        records = {DOI: p}
        self.assertEqual(merge(records, {}, DAY), 1)
        p["analysis"] = {"title": "测试"}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "feed.js"
            publish(records, {}, {}, DAY, datetime.fromisoformat(DAY).replace(tzinfo=TZ), 1, path)
            self.assertTrue(path.read_bytes().endswith(b";\n"))
            self.assertNotIn("</script>", path.read_text(encoding="utf-8"))
            last = load_index(path)
        self.assertNotIn("_abstract", last["papers"][0])
        new = {DOI: record()}
        self.assertEqual(merge(new, last, DAY), 0)
        self.assertEqual(new[DOI]["analysis"]["title"], "测试")

    def test_no_abstract_no_speculation(self):
        with patch("tracker.analysis.generate") as generate_mock:
            enrich([{"tags": ["GIS"], "_abstract": ""}], 5)
            generate_mock.assert_not_called()
        self.assertFalse(valid({"summary": "https://example.org"}))

    @patch.dict("os.environ", {"GITHUB_STEP_SUMMARY": ""})
    @patch("tracker.__main__.build_outlines", new=lambda *args: None)
    @patch("sys.argv", ["tracker", "--resume"])
    @patch("tracker.__main__.resources")
    @patch("tracker.digest.make")
    @patch("tracker.__main__.collect")
    @patch("tracker.__main__.datetime")
    def test_daily_resume_and_new_day(self, clock, fetch, model, resources):
        tomorrow = "2026-03-02"
        newer = DOI.replace("12345", "12346")
        fetch.side_effect = [
            ({DOI: record()}, {}),
            ({DOI: record(), newer: {**record(), "doi": newer, "date": tomorrow}}, {}),
        ]
        model.side_effect = lambda p: p.update(outline={"claims":[{"claim":"城镇"}]},analysis=dict(title="城镇", summary="摘要", method="方法", surprise="反差",
                                           idea="灵感", limit="局限", relevant=True, steps=["下载", "分析", "核对"]))
        cwd = Path.cwd()
        with tempfile.TemporaryDirectory() as tmp:
            try:
                os.chdir(tmp)
                Path("site").mkdir()
                for day in [DAY, DAY, tomorrow]:
                    clock.now.return_value = datetime.fromisoformat(day).replace(tzinfo=TZ)
                    main()
                data = load_index()
            finally:
                os.chdir(cwd)
        self.assertEqual(fetch.call_count, 2)
        self.assertEqual(model.call_count, 2)
        self.assertEqual(data["added"], 1)
        self.assertEqual([(x["doi"], x["firstSeen"]) for x in data["papers"]], [(newer, tomorrow), (DOI, DAY)])
        self.assertTrue(all(p.get("analysis") for p in data["papers"]))

    def test_resource_hostname(self):
        p = {"links": [{"url": "https://github/author/project"}, {"url": "https://doi.org/10.5281/zenodo.123"}]}
        clean_links(p)
        self.assertEqual(p["links"], [{"url": "https://doi.org/10.5281/zenodo.123"}])
        for link in ("https://github/user/code", "http://localhost/a", "https://example.org:abc/a"):
            add(p, "code", link, "Test")
        self.assertEqual(len(p["links"]), 1)

    def test_units(self):
        claims = dict(title="单位检查", summary="145亿吨", surprise="未说明")
        self.assertTrue(risky("14.5 Gg yr −1", claims))
        self.assertFalse(risky("14.5 Gg yr −1", dict(claims, summary="每年 14.5 Gg")))
        self.assertTrue(risky("33.3 L kg −1", dict(claims, summary="产水33.3千克")))

    def test_review(self):
        obj = dict(title="研究", summary="减排幅度达79-89%", surprise="概率不同", relevant=True)
        self.assertTrue(risky("reduction with 79-89% probability", obj))
        with patch("tracker.analysis.infer", return_value=obj) as model:
            with self.assertRaises(ValueError):
                generate(dict(title="paper", _abstract="reduction with 79-89% probability"))
            self.assertEqual(model.call_count, 2)

    def test_published_structure(self):
        data = load_index()
        rows = data["papers"]
        self.assertTrue(rows)
        self.assertEqual(len(rows), len({r["doi"] for r in rows}))
        for row in rows:
            self.assertEqual(publication_date(row["date"]), row["date"])
            self.assertIsNotNone(publication_date(row["firstSeen"]))
            self.assertIn(row["dateSource"], row["sources"])
            self.assertEqual(row["publicationDates"][row["dateSource"]], row["date"])
            self.assertTrue(row["journal"] in data["journals"])
            self.assertNotIn("_abstract", row)
            if "analysis" in row:
                self.assertTrue(valid(dict(row["analysis"], relevant=True)))
            for r in row.get("links", []):
                self.assertTrue(valid_url(r["url"]))


if __name__ == "__main__":
    unittest.main()
