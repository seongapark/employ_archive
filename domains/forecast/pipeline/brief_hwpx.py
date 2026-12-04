"""보고서 내용(brief_send.build 의 content)을 hwpx 로.

양식 domains/forecast/report/template.hwpx 는 과 원본 1쪽에서 make_template.py 로 만든 3기관판이다.
기관이 적으면 표에서 가운데 기관 묶음부터, 연도가 적으면 묶음 앞쪽 칸부터 지운다 — 오른쪽 끝 칸의 테두리와 기관마다 '27년
취업자 칸의 노란 바탕을 그대로 두기 위해서다. 표 칸은 자리 순서대로 값을 넣는다.

글 자리 {{B1_GROWTH}} 같은 run 은 값의 **굵게** 표시와 (+13만명) 같은 괄호 수치를 보고
여러 run 으로 쪼갠다. 글자 모양 번호(STYLE)는 원본 header.xml 의 것이다.
"""
from __future__ import annotations

import copy
import io
import re
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

from lxml import etree

TEMPLATE = Path(__file__).resolve().parent.parent / "report" / "template.hwpx"
HP = "http://www.hancom.co.kr/hwpml/2011/paragraph"
NS = {"hp": HP}
# (보통, 굵게, 괄호 수치) 글자 모양
STYLE = {"HEADLINE": ("116", "121", "116")}
BODY = ("90", "125", "100")
SMALL = re.compile(r"(\([+\-−][^)]*\))")


def _q(tag):
    return f"{{{HP}}}{tag}"


def _cell_text(tc, text: str) -> None:
    p = tc.find(".//hp:p", NS)
    runs = p.findall("hp:run", NS)
    for r in runs[1:]:
        p.remove(r)
    t = runs[0].find("hp:t", NS)
    if t is None:
        t = etree.SubElement(runs[0], _q("t"))
    t.text = text


def _fill_table(root, table: dict) -> None:
    tbl = next(t for t in root.iter(_q("tbl")) if t.get("rowCnt") == "6")
    n, m = len(table["headers"]), len(table["years"])   # 기관 수, 기관마다 연도 칸 수(1~3)
    rows = tbl.findall("hp:tr", NS)
    total = int(tbl.find("hp:sz", NS).get("width"))
    label_w = int(rows[0].find("hp:tc/hp:cellSz", NS).get("width"))
    keep = list(range(n - 1)) + [2]   # 기관 묶음 번호(0..2): 가운데부터 지운다
    col_w = (total - label_w) // (m * n)
    last_w = total - label_w - col_w * (m * n - 1)

    head = rows[0].findall("hp:tc", NS)[1:]
    for k, tc in enumerate(head):
        if k not in keep:
            rows[0].remove(tc)
    for i, (k, tc) in enumerate(zip(keep, [head[k] for k in keep])):
        tc.find("hp:cellAddr", NS).set("colAddr", str(1 + m * i))
        tc.find("hp:cellSpan", NS).set("colSpan", str(m))
        tc.find("hp:cellSz", NS).set("width", str(col_w * (m - 1) + (last_w if i == n - 1 else col_w)))
        _cell_text(tc, table["headers"][i])

    for ri, tr in enumerate(rows[1:], 1):
        cells = tr.findall("hp:tc", NS)
        data = cells if ri == 1 else cells[1:]   # 1행은 머리 칸이 rowSpan 이라 칸 수가 하나 적다
        # 묶음마다 뒤쪽 m 칸을 남긴다 — 기준 연도 칸(노란 취업자 칸)이 묶음 끝에 있다
        kept = [tc for j, tc in enumerate(data) if j // 3 in keep and j % 3 >= 3 - m]
        for tc in data:
            if tc not in kept:
                tr.remove(tc)
        values = table["years"] * n if ri == 1 else table["rows"][ri - 2][1]
        for j, tc in enumerate(kept):
            tc.find("hp:cellAddr", NS).set("colAddr", str(1 + j))
            tc.find("hp:cellSz", NS).set("width", str(last_w if j == len(kept) - 1 else col_w))
            _cell_text(tc, values[j])
    tbl.set("colCnt", str(1 + m * n))


def _drop_blocks(root, n: int, vals: dict) -> None:
    for p in list(root.iter(_q("p"))):
        keys = re.findall(r"\{\{(B(\d)_\w+)\}\}", "".join(p.itertext()))
        if not keys:
            continue
        if int(keys[0][1]) > n or all(not vals.get(k) for k, _ in keys if not k.endswith("_LABEL")):
            p.getparent().remove(p)


def _segments(text: str):
    """'**굵게** 보통(+1만명)' → [(굵게?, 괄호?, 글)]"""
    out = []
    for i, part in enumerate(re.split(r"\*\*", text)):
        for piece in SMALL.split(part):
            if piece:
                out.append((i % 2 == 1, bool(SMALL.fullmatch(piece)), piece))
    return out


def _rich(root, vals: dict) -> None:
    for run in list(root.iter(_q("run"))):
        t = run.find("hp:t", NS)
        m = re.fullmatch(r"\{\{(\w+)\}\}", (t.text or "") if t is not None else "")
        if not m or m.group(1).endswith("_LABEL") or m.group(1) in ("YEAR", "DATE"):
            continue
        normal, bold, small = STYLE.get(m.group(1), BODY)
        parent, at = run.getparent(), run.getparent().index(run)
        parent.remove(run)
        for i, (b, s, piece) in enumerate(_segments(vals.get(m.group(1), ""))):
            r = copy.deepcopy(run)
            r.set("charPrIDRef", bold if b else small if s else normal)
            r.find("hp:t", NS).text = piece
            parent.insert(at + i, r)


def _values(content: dict) -> dict:
    v = {"YEAR": str(content["year"]), "DATE": content["date"], "HEADLINE": content["headline"]}
    for k, b in enumerate(content["blocks"], 1):
        v[f"B{k}_LABEL"] = b.get("label") or b["short"]
        head = f"**{content['year']}년 {b['gdp']}% 성장** 전망" if b["gdp"] else ""
        v[f"B{k}_GROWTH"] = ", ".join(x for x in (head, b["growth"]) if x)
        v[f"B{k}_EMP"] = b["employment_line"]
        v[f"B{k}_FACTOR"] = b["employment"]
    return v


def build(content: dict, template: Path = TEMPLATE) -> bytes:
    n = len(content["blocks"])
    src = zipfile.ZipFile(template)
    root = etree.fromstring(src.read("Contents/section0.xml"))
    vals = _values(content)
    _fill_table(root, content["table"])
    _drop_blocks(root, n, vals)
    _rich(root, vals)
    for p in root.iter(_q("p")):   # 글이 바뀐 문단의 줄 배치 캐시는 한글이 다시 계산하게 지운다
        for ls in p.findall("hp:linesegarray", NS):
            p.remove(ls)
    xml = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True).decode("utf-8")
    xml = re.sub(r"\{\{(\w+)\}\}", lambda m: escape(vals.get(m.group(1), "")), xml)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for info in src.infolist():
            data = xml.encode("utf-8") if info.filename == "Contents/section0.xml" else src.read(info)
            z.writestr(info, data, compress_type=zipfile.ZIP_STORED if info.filename == "mimetype" else zipfile.ZIP_DEFLATED)
    return out.getvalue()
