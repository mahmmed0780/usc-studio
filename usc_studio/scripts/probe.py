"""Fixed artifact checks. No plugin entry points, embedded scripts or external commands."""
import json
import sys
import math
from pathlib import Path
from html.parser import HTMLParser


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags=set()
        self.rtl=False

    def handle_starttag(self,tag,attrs):
        self.tags.add(tag)
        if tag=="html":
            self.rtl=dict(attrs).get("dir")=="rtl"


def examine(kind,raw):
    if kind=="pdf":
        from io import BytesIO
        from pypdf import PdfReader
        pages=PdfReader(BytesIO(raw)).pages
        return {"nonempty":len(pages)>0},len(pages)
    if kind=="html":
        page=Page()
        page.feed(raw.decode("utf8"))
        page.close()
        return {"title":"title" in page.tags,"main":"main" in page.tags,"rtl":page.rtl},len(page.tags)
    rows=json.loads(raw)
    if not isinstance(rows,list) or not rows:
        raise ValueError("Expected nonempty caption list")
    end=0
    for row in rows:
        a,b=row["startMs"],row["endMs"]
        if (not all(type(v) in (int,float) and math.isfinite(v) for v in (a,b))
                or not end<=a<b or not isinstance(row["text"],str) or not row["text"].strip()):
            raise ValueError("Invalid caption or overlapping intervals")
        end=b
    return {"ordered_nonoverlapping":True},len(rows)


if __name__=="__main__":
    try:
        if sys.platform.startswith("linux"):
            import resource
            resource.setrlimit(resource.RLIMIT_CPU,(4,4))
            resource.setrlimit(resource.RLIMIT_AS,(512*1024**2,)*2)
        checks,count=examine(sys.argv[1],Path("input").read_bytes())
        if sys.argv[2]!="-":
            checks["expected_count"]=count==int(sys.argv[2])
        print(json.dumps(dict(checks=checks,count=count,passed=all(checks.values()))))
    except Exception as exc:
        print(json.dumps(dict(passed=False,error=type(exc).__name__)))
