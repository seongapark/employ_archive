import io
import re
import zipfile

from domains.forecast.pipeline import brief_hwpx


def content(n):
    return {"year": 2027, "date": "'26. 12. 1.", "headline": "**총평** & 초안",
            "table": {"headers": [f"기관{i}('26.11)" for i in range(n)], "years": ["'25년", "'26년", "'27년"],
                      "rows": [(lbl, [f"{lbl}{i}" for i in range(3 * n)]) for lbl in "abcd"]},
            "blocks": [{"short": f"기관{i}", "label": f"기관{i}", "gdp": "4.1", "growth": "성장 <요인>",
                        "employment_line": "" if i else "**(고용)** 2026년(+13만명)보다",
                        "employment": "고용 요인", "source": "llm"} for i in range(n)]}


def section(n):
    z = zipfile.ZipFile(io.BytesIO(brief_hwpx.build(content(n))))
    assert z.infolist()[0].filename == "mimetype" and z.infolist()[0].compress_type == zipfile.ZIP_STORED
    return z.read("Contents/section0.xml").decode("utf-8")


def test_two_orgs_shrinks_table_and_blocks():
    s = section(2)
    assert "{{" not in s and "**" not in s
    assert 'colCnt="7"' in s
    assert "기관2" not in s
    assert "&amp; 초안" in s and "성장 &lt;요인&gt;" in s
    assert re.findall(r">(a\d)<", s) == ["a0", "a1", "a2", "a3", "a4", "a5"]


def test_last_column_keeps_right_edge_and_yellow_cells():
    # 가운데 묶음을 지우므로 끝 칸 테두리(13·16·41·18)와 기관마다 노란 칸(40·41)이 남는다
    s = section(2)
    assert all(f'borderFillIDRef="{b}"' in s for b in ("13", "16", "41", "18", "40"))


def test_bold_and_small_runs():
    s = section(1)
    assert '<hp:run charPrIDRef="121"><hp:t>총평</hp:t>' in s
    assert '<hp:run charPrIDRef="125"><hp:t>(고용)</hp:t>' in s
    assert '<hp:run charPrIDRef="100"><hp:t>(+13만명)</hp:t>' in s
    assert '<hp:run charPrIDRef="125"><hp:t>2027년 4.1% 성장</hp:t>' in s


def test_empty_employment_line_drops_paragraph():
    s = section(2)
    assert s.count("(고용)") == 1
    assert s.count("‣") == 2          # 고용 요인은 둘 다 남는다


def test_three_orgs_keeps_full_table():
    assert 'colCnt="10"' in section(3)


def test_two_years_keeps_target_year_column_per_org():
    c = content(2)
    c["table"]["years"] = ["'26년", "'27년"]
    c["table"]["rows"] = [(lbl, [f"{lbl}{i}" for i in range(4)]) for lbl in "abcd"]
    s = zipfile.ZipFile(io.BytesIO(brief_hwpx.build(c))).read("Contents/section0.xml").decode("utf-8")
    assert 'colCnt="5"' in s and s.count('colSpan="2"') == 2
    assert s.count('borderFillIDRef="40"') == 1 and 'borderFillIDRef="41"' in s   # 기관마다 노란 칸 하나
    assert re.findall(r">(a\d)<", s) == ["a0", "a1", "a2", "a3"]
