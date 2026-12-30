"""Extract bounded, page-attributed snippets in a short-lived process."""
import io
import json
import re
import sys


def main():
    if sys.platform.startswith("linux"):
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (768*1024**2,768*1024**2))
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(sys.stdin.buffer.read(15000001)), strict=False)
    count = len(reader.pages)
    rows = []
    for n in range(min(60,count)):
        page = reader.pages[n]
        text = re.sub(r"\s+"," ",page.extract_text()).strip().encode("utf8","replace").decode("utf8")
        if len(text)>24:
            rows.append([n+1,text[:350]])
    sys.stdout.buffer.write(json.dumps({"count":count,"snippets":rows}).encode())


if __name__ == "__main__":
    main()
