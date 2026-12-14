"""Render an offline studio. User catalog data never becomes executable markup."""
import json
from pathlib import Path
from benchmark import load
from panel import TITLES
from catalog import GROUPS


def build(snapshot,output):
    data=load(snapshot)
    if data.get("schema")!="usc-catalog-1" or not isinstance(data.get("rows"),list):
        raise ValueError("Expected a USC catalog")
    if output.suffix.lower()!=".html":
        raise ValueError("Use an HTML output path")
    base=Path(__file__).resolve().parent.parent/"assets"
    page=(base/"studio.html").read_text(encoding="utf8")
    embedded=json.dumps(dict(data=data,titles=TITLES,groups=GROUPS),ensure_ascii=False).replace("<","\\u003c")
    page=page.replace("<!--logo-->",(base/"icon.svg").read_text(encoding="utf8")).replace("/*snapshot*/",embedded)
    with output.open("x",encoding="utf8") as handle:
        handle.write(page)
    return {"studio":str(output),"skills":len(data["rows"])}
