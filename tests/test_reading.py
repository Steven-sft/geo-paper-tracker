from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch
from tracker.reading import organize
from tracker.evidence import read_preprint, pdf_index, summarize_appendix, trusted, IMAGE_HOSTS
from tracker.resources import extract
from tracker.__main__ import load_index

DOI="10.1038/s41467-026-12345-x"
HTML=f"""<meta name="citation_doi" content="{DOI}"><figure><figcaption><b id="Fig1">Fig. 1: Land cover.</b></figcaption>
<img src="//media.springernature.com/fig.jpg"><img src="//unknown.example/test">
</figure><div data-test="supp-item"><a href="https://static-content.springer.com/esm/s41467-026-12345-x/a_MOESM1_ESM.pdf">Supplementary information</a></div>"""


class ReadingTests(TestCase):
    def test_authoritative_source(self):
        p={"doi":DOI}
        extract(p,HTML,False)
        self.assertEqual(p["material"]["figures"][0]["images"],["https://media.springernature.com/fig.jpg"])
        self.assertEqual(p["material"]["files"][0]["name"],"Supplementary information")
        other={"doi":DOI+"a"}
        extract(other,HTML,False)
        self.assertNotIn("material",other)
        self.assertFalse(trusted("https://arxiv.org@evil.example/x",IMAGE_HOSTS))

    def test_arxiv(self):
        p=dict(arxivId="2603.12345",version="v2",title="Earth observations")
        read_preprint(p,b"""<title>Earth observations</title><figure id="S1.F1"><figcaption>Figure 1: Map.</figcaption>
        <object data="2603.12345v2/fig.svg"></object></figure><section class="ltx_appendix" id="A1"><h2>Appendix A</h2>Details.</section>""")
        self.assertEqual(p["material"]["figures"][0]["images"],["https://arxiv.org/html/2603.12345v2/fig.svg"])
        self.assertEqual(p["_inline"][0][0],1)

    @patch("tracker.reading.infer")
    def test_claim_must_have_evidence(self,model):
        p=dict(doi=DOI,title="Maps",_abstract="One result.")
        model.return_value=dict(question="影响是什么？",gap="数据有限",claims=[
            dict(claim="变化快",method="时序分析",evidence="时间变化",ref=12)])
        with tempfile.TemporaryDirectory() as tmp,patch("tracker.reading.CACHE",Path(tmp)):
            with self.assertRaises(ValueError):
                organize(p)
            model.return_value["claims"][0]["ref"]=1
            organize(p)
        self.assertEqual(p["outline"]["claims"][0]["method"],"时序分析")

    @patch("tracker.evidence.infer")
    def test_appendix_must_be_read(self,model):
        self.assertFalse(pdf_index(b"<html>Blocked</html>"))
        p={"_pdf":[[2,"Measurement details"]]}
        model.return_value={"items":[{"n":8,"content":"不存在的页面"},{"n":2,"content":"测量方法"}]}
        summarize_appendix(p)
        self.assertEqual(p["appendix"]["items"],[{"n":2,"content":"测量方法"}])

    def test_public_fields(self):
        for p in load_index()["papers"]:
            self.assertFalse(any(k.startswith("_") for k in p))
            for c in p.get("outline",{}).get("claims",[]):
                self.assertTrue(c["claim"] and c["method"] and c["evidence"] and c["source"])
            for f in p.get("material",{}).get("figures",[]):
                self.assertTrue(all(trusted(u,IMAGE_HOSTS) for u in f["images"]))
            if p.get("appendix",{}).get("pdf"):
                self.assertIn(p["appendix"]["pdf"],[f["url"] for f in p["material"]["files"]])
