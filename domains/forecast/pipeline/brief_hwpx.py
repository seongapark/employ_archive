"""보고서 내용(brief_send.build 의 content)을 hwpx 로.

양식은 domains/forecast/report/template.hwpx 한 벌이다 — 3기관판(표 10열, 기관 블록 셋).
기관이 적으면 표 열과 블록을 지워 맞춘다. 칸 글은 {{자리}} 를 바꿔 넣는다.
양식을 바꿀 때 지켜야 할 것: 머리 1행은 기관마다 [이름, 빈칸, 빈칸] 세 칸, 블록 문단은
{{Bk_SHORT}}·{{Bk_EMP}}·{{Bk_FACTOR}} 를 품는다(k=1..3).
"""
from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

from lxml import etree

TEMPLATE = Path(__file__).resolve().parent.parent / "report" / "template.hwpx"
HP = "http://www.hancom.co.kr/hwpml/2011/paragraph"
NS = {"hp": HP}
CENTER_PARA = "9"   # 양식 header.xml 의 가운데 정렬 문단 모양
LABEL_W = 10400


def _q(tag):
    return f"{{{HP}}}{tag}"


def _shrink_table(root, n: int) -> None:
    tbl = next(t for t in root.iter(_q("tbl")) if "{{H1}}" in "".join(t.itertext()))   # 맨 앞 표는 제목 띠
    rows = tbl.findall("hp:tr", NS)
    label_w = LABEL_W   # '취업자증가(만명)' 이 한 줄에 들어가는 폭
    total = int(tbl.find("hp:sz", NS).get("width"))
    for tr in rows:
        tr.find("hp:tc/hp:cellSz", NS).set("width", str(label_w))
    keep = 3 * n
    col_w = (total - label_w) // keep
    for ri, tr in enumerate(rows):
        cells = tr.findall("hp:tc", NS)
        for tc in cells[1 + keep:]:
            tr.remove(tc)
        data = cells[1:1 + keep]
        if ri == 0:   # 기관 머리: 세 칸을 하나로
            for k in range(n):
                first, rest = data[3 * k], data[3 * k + 1:3 * k + 3]
                first.find("hp:cellSpan", NS).set("colSpan", "3")
                first.find("hp:cellSz", NS).set("width", str(col_w * 3))
                first.find("hp:cellAddr", NS).set("colAddr", str(1 + 3 * k))
                for tc in rest:
                    tr.remove(tc)
        else:
            for ci, tc in enumerate(data):
                tc.find("hp:cellSz", NS).set("width", str(col_w))
                tc.find("hp:cellAddr", NS).set("colAddr", str(1 + ci))
                for p in tc.iter(_q("p")):
                    p.set("paraPrIDRef", CENTER_PARA)
    tbl.set("colCnt", str(1 + keep))


def _drop_blocks(root, n: int) -> None:
    for p in list(root.iter(_q("p"))):
        text = "".join(p.itertext())
        m = re.search(r"\{\{B(\d)_", text)
        if m and int(m.group(1)) > n:
            p.getparent().remove(p)


def _drop_empty(root, empty: set) -> None:
    # 내용이 빈 블록 줄('- (고용)' 줄이 없는 기관 등)은 부호만 남지 않게 문단째 지운다.
    for p in list(root.iter(_q("p"))):
        keys = re.findall(r"\{\{(\w+)\}\}", "".join(p.itertext()))
        if keys and all(k in empty for k in keys) and keys[0].startswith("B"):
            p.getparent().remove(p)


def _values(content: dict) -> dict:
    t = content["table"]
    v = {"YEAR": str(content["year"]), "DATE": content["date"], "HEADLINE": content["headline"]}
    for i, h in enumerate(t["headers"], 1):
        v[f"H{i}"] = h
    for i, y in enumerate(t["years"], 1):
        v[f"Y{i}"] = y
    for r, (_, cells) in enumerate(t["rows"], 1):
        for c, x in enumerate(cells, 1):
            v[f"R{r}C{c}"] = x
    for k, b in enumerate(content["blocks"], 1):
        v[f"B{k}_SHORT"] = b["short"]
        v[f"B{k}_GROWTH"] = f"{content['year']}년 {b['gdp']}% 성장 전망, {b['growth']}".rstrip(", ") if b["gdp"] else b["growth"]
        v[f"B{k}_EMP"] = b["employment_line"]
        v[f"B{k}_FACTOR"] = b["employment"]
    return v


def build(content: dict, template: Path = TEMPLATE) -> bytes:
    n = len(content["blocks"])
    src = zipfile.ZipFile(template)
    root = etree.fromstring(src.read("Contents/section0.xml"))
    _shrink_table(root, n)
    _drop_blocks(root, n)
    vals = _values(content)
    _drop_empty(root, {k for k, v in vals.items() if not v})
    xml = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True).decode("utf-8")
    xml = re.sub(r"\{\{(\w+)\}\}", lambda m: escape(vals.get(m.group(1), "")), xml)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for info in src.infolist():
            data = xml.encode("utf-8") if info.filename == "Contents/section0.xml" else src.read(info)
            z.writestr(info, data, compress_type=zipfile.ZIP_STORED if info.filename == "mimetype" else zipfile.ZIP_DEFLATED)
    return out.getvalue()
