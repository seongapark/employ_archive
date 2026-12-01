import io
import zipfile

from domains.forecast.pipeline import brief_hwpx


def content(n):
    return {"year": 2027, "date": "'26. 12. 1.", "headline": "총평 & 초안",
            "table": {"headers": [f"기관{i}('26.11)" for i in range(n)], "years": ["'25년", "'26년", "'27년"],
                      "rows": [(lbl, [str(i) for i in range(3 * n)]) for lbl in "abcd"]},
            "blocks": [{"short": f"기관{i}", "gdp": "4.1", "growth": "성장 <요인>", "employment_line": "" if i else "(고용) 줄",
                        "employment": "고용 요인", "source": "llm"} for i in range(n)]}


def section(n):
    z = zipfile.ZipFile(io.BytesIO(brief_hwpx.build(content(n))))
    assert z.infolist()[0].filename == "mimetype" and z.infolist()[0].compress_type == zipfile.ZIP_STORED
    return z.read("Contents/section0.xml").decode("utf-8")


def test_two_orgs_shrinks_table_and_blocks():
    s = section(2)
    assert "{{" not in s
    assert 'colCnt="7"' in s
    assert s.count('colSpan="3"') == 2
    assert "기관2" not in s
    assert "총평 &amp; 초안" in s and "성장 &lt;요인&gt;" in s


def test_empty_employment_line_drops_paragraph():
    s = section(2)
    assert s.count("(고용) 줄") == 1
    assert s.count("▸") == 2          # 고용 요인은 둘 다 남는다
    assert s.count("고용 요인") == 2


def test_three_orgs_keeps_full_table():
    assert 'colCnt="10"' in section(3)
