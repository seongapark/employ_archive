"""과 원본 hwpx(1쪽 보고서 + 2쪽 통계수첩) 에서 보고서 추출 양식 template.hwpx 를 만든다.

    python -m domains.forecast.report.make_template 원본.hwpx

과가 양식을 바꿔 새 원본을 주면 이걸 다시 돌린다. 원본 1쪽의 문단 순서를 가정한다:
0 제목 띠 표, 1 날짜 줄, 2 □ 총평, 3 표, 4~12 기관 블록 셋(ㅇ 성장 / - 고용 / ‣ 요인).
13번째 문단부터(2쪽)는 버린다. 글자 모양 번호는 brief_hwpx.STYLE 과 맞아야 한다.
"""
from __future__ import annotations

import re
import sys
import zipfile
from pathlib import Path

from lxml import etree

HP = "http://www.hancom.co.kr/hwpml/2011/paragraph"
NS = {"hp": HP}
OUT = Path(__file__).resolve().parent / "template.hwpx"


def q(tag):
    return f"{{{HP}}}{tag}"


def set_runs(p, runs):
    """문단의 글 run 들을 (charPr, 글) 목록으로 갈아 끼운다. 글 없는 run(secPr·ctrl)은 둔다."""
    old = [r for r in p.findall("hp:run", NS) if r.find("hp:t", NS) is not None or len(r) == 0]
    proto = old[0] if old else etree.SubElement(p, q("run"))
    at = list(p).index(proto)
    for r in old:
        p.remove(r)
    for i, (cp, text) in enumerate(runs):
        r = etree.Element(q("run"), charPrIDRef=cp)
        etree.SubElement(r, q("t")).text = text
        p.insert(at + i, r)
    for ls in p.findall("hp:linesegarray", NS):
        p.remove(ls)


def main(src: str) -> None:
    zin = zipfile.ZipFile(src)
    root = etree.fromstring(zin.read("Contents/section0.xml"))
    paras = list(root)
    for p in paras[13:]:
        root.remove(p)

    title = paras[0]
    for t in title.iter(q("t")):
        if t.text and "전망" in t.text:
            t.text = "주요 기관의 {{YEAR}}년 경제 및 고용 전망"
    for p in title.iter(q("p")):
        for ls in p.findall("hp:linesegarray", NS):
            p.remove(ls)
    set_runs(paras[1], [("108", "< {{DATE}} 미래고용분석과 >")])
    set_runs(paras[2], [("79", "□"), ("82", " "), ("116", "{{HEADLINE}}")])

    tbl = paras[3].find(".//hp:tbl", NS)
    for tc in tbl.iter(q("tc")):
        label = tc.find("hp:cellAddr", NS).get("colAddr") == "0"
        for p in tc.iter(q("p")):
            first = p.find("hp:run", NS)
            cp = first.get("charPrIDRef") if label else "86"
            set_runs(p, [(cp, "".join(p.itertext()) if label else "")])

    for k, (a, b, c) in enumerate([(4, 5, 6), (7, 8, 9), (10, 11, 12)], 1):
        set_runs(paras[a], [("83", " ㅇ "), ("107", f"({{{{B{k}_LABEL}}}})"), ("90", " "), ("90", f"{{{{B{k}_GROWTH}}}}")])
        set_runs(paras[b], [("80", "  - "), ("90", f"{{{{B{k}_EMP}}}}")])
        set_runs(paras[c], [("90", "  ‣ "), ("90", f"{{{{B{k}_FACTOR}}}}")])

    xml = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
    with zipfile.ZipFile(OUT, "w") as z:
        for info in zin.infolist():
            if info.filename.startswith("Preview/"):
                continue   # 원본 내용이 박힌 미리보기는 버린다
            data = xml if info.filename == "Contents/section0.xml" else zin.read(info)
            if info.filename == "Contents/content.hpf":   # 옛 문서 제목이 남아 있다
                data = re.sub(rb"<opf:title>.*?</opf:title>", "<opf:title>주요 기관의 경제 및 고용 전망</opf:title>".encode(), data)
            z.writestr(info, data, compress_type=zipfile.ZIP_STORED if info.filename == "mimetype" else zipfile.ZIP_DEFLATED)
    print(OUT)


if __name__ == "__main__":
    main(sys.argv[1])
