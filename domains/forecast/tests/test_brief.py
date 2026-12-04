from datetime import date

from domains.forecast.pipeline import brief


def rec(org, ind, year, value, pub="2026-11-26", period="annual"):
    return {"org": org, "indicator": ind, "target_year": year, "value": value,
            "published_at": pub, "report_title": "t", "source_url": "u", "target_period": period}


# 과 견본(2026-12-01) 한은 칸과 같은 값이 나와야 한다.
BOK = [rec("BOK", "gdp_growth", 2025, 1.1), rec("BOK", "gdp_growth", 2026, 3.9), rec("BOK", "gdp_growth", 2027, 4.1),
       rec("BOK", "emp_change", 2025, 19), rec("BOK", "emp_change", 2026, 13), rec("BOK", "emp_change", 2027, 20),
       rec("BOK", "emp_change", 2027, 99, period="h1"),
       rec("BOK", "emp_rate", 2026, 62.8), rec("BOK", "emp_rate", 2027, 63.0),
       rec("BOK", "unemp_rate", 2027, 2.8),
       rec("BOK", "gdp_growth", 2027, 1.0, pub="2026-08-27")]


def test_latest_edition_takes_newest_round_and_annual_only():
    ed = brief.latest_edition(BOK, "BOK")
    assert ed.published_at == "2026-11-26"
    assert ed.value("gdp_growth", 2027) == 4.1
    assert ed.value("emp_change", 2027) == 20


def test_employment_line_matches_sample():
    ed = brief.latest_edition(BOK, "BOK")
    line = brief.employment_line(ed, 2027)
    assert line.startswith("**(고용)** 2027년 취업자는 **20만 명 증가**")
    assert brief.plain(line) == (
        "(고용) 2027년 취업자는 20만 명 증가하여 2026년(+13만명)보다 증가폭 확대 전망, "
        "고용률은 63.0%(+0.2%p), 실업률은 2.8% 전망")


def test_table_dash_for_indicator_org_never_publishes_blank_for_missing():
    kdi = brief.latest_edition([rec("KDI", "gdp_growth", 2027, 3.9, pub="2026-11-18")], "KDI")
    kli = brief.latest_edition([rec("KLI", "emp_change", 2026, 12, pub="2026-08-06")], "KLI")
    t = brief.table([kdi, kli], 2025, 2027)
    assert t["headers"] == ["KDI('26.11)", "노동연('26.8)"]
    assert t["years"] == ["'25년", "'26년", "'27년"]
    emp_rate = dict(t["rows"])["고용률(%)"]
    assert emp_rate[:3] == ["-", "-", "-"]          # KDI 는 고용률을 안 낸다
    emp = dict(t["rows"])["취업자증가(만명)"]
    assert emp[3:] == ["", "12", ""]                # 노동연 2027 미공표는 빈칸


def test_target_year_and_attachment_name():
    assert brief.target_year(date(2026, 12, 1)) == 2027
    assert brief.target_year(date(2026, 5, 1)) == 2026
    ed = brief.latest_edition(BOK, "BOK")
    assert brief.attachment_name(ed) == "한국은행_경제전망보고서_2026-11-26.pdf"


def test_unseal_reads_what_the_worker_sealed():
    # domains/admin/worker 의 봉인()과 같은 형식(iv 0 으로 node 에서 만든 값).
    from domains.forecast.pipeline.brief_send import unseal
    import base64
    key = base64.b64encode(b"k" * 32).decode()
    assert unseal("AAAAAAAAAAAAAAAAgS6bxrXKdRREbChk8m9Z2y5dh2tTaJQjuME=", key) == "a@korea.kr"


def test_pick_pages_adds_employment_heavy_pages_from_deep_in_the_report():
    from domains.forecast.pipeline.brief_send import pick_pages
    pages = ["요약"] * 6 + ["물가"] * 50 + ["취업자 취업자 고용 고용"] + ["물가"] * 50
    got = pick_pages(pages)
    assert got[:6] == ["요약"] * 6 and got[6:] == ["취업자 취업자 고용 고용"]


def test_mail_builds_body_and_attachments_without_smtp(monkeypatch):
    # 12/4 첫 시험 발송이 첨부 뒤 set_content 로 TypeError — 메시지 조립을 끝까지 돌려 본다.
    from domains.forecast.pipeline import brief_send
    sent = []

    class FakeSMTP:
        def __init__(self, *a): pass
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def login(self, *a): pass
        def send_message(self, m): sent.append(m)

    monkeypatch.setattr(brief_send.smtplib, "SMTP_SSL", FakeSMTP)
    monkeypatch.setenv("GMAIL_USER", "me@gmail.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "x")
    eds = [brief.latest_edition(BOK, "BOK")]
    content = {"year": 2027, "date": "'26. 12. 4.", "blocks": [{"source": "llm"}]}
    brief_send.mail("a@korea.kr", content, b"PK", eds, {"BOK": b"%PDF-1"})
    import email
    import email.policy
    wire = sent[0].as_string()
    assert "filename*" not in wire and 'filename="=?utf-8?b?' in wire   # 쪼갠 RFC 2231 이 아니라 한 덩어리
    m = email.message_from_string(wire, policy=email.policy.default)
    names = [p.get_filename() for p in m.iter_attachments()]
    assert names == ["주요기관_2027년_경제및고용전망.hwpx", "한국은행_경제전망보고서_2026-11-26.pdf"]
    assert "(첨부)" in m.get_body(("plain",)).get_content()
    page = m.get_body(("html",)).get_content()
    assert '<a href="u">한국은행_경제전망보고서_2026-11-26.pdf (첨부)</a>' in page


def test_table_runs_from_chosen_start_to_end_year_at_most_three():
    ed = brief.latest_edition(BOK, "BOK")
    t = brief.table([ed], 2026, 2027)
    assert t["years"] == ["'26년", "'27년"]
    assert t["rows"][0][1] == ["3.9", "4.1"]
    assert brief.table([ed], 2025, 2026)["rows"][0][1] == ["1.1", "3.9"]
    assert brief.table([ed], 2020, 2027)["years"] == ["'25년", "'26년", "'27년"]


def test_build_uses_saved_source_pages_and_numbers_only_without_korea_text(tmp_path, monkeypatch):
    # 보관본이 있으면 그 본문을 AI 에게 주고, 한국 서술 없는 회차(빈 pages, 근거 없음)는 문장을 안 만든다.
    import gzip
    import json
    from domains.forecast.pipeline import brief_send
    data = tmp_path / "data"
    data.mkdir()
    recs = BOK + [rec("IMF", "gdp_growth", 2027, 2.8, pub="2026-10-13")]
    (data / "forecasts.json").write_text(json.dumps(recs), encoding="utf-8")
    (data / "rationales.json").write_text("[]", encoding="utf-8")
    src = tmp_path / "sources"
    src.mkdir()
    for org, pub, pages in [("BOK", "2026-11-26", ["반도체 수출 호조로 성장 확대"]), ("IMF", "2026-10-13", [])]:
        (src / f"{org}_{pub}.json.gz").write_bytes(gzip.compress(json.dumps({"url": "u", "pages": pages, "asset": None}).encode()))
    monkeypatch.setattr(brief_send, "DATA", data)
    monkeypatch.setattr(brief, "SOURCES_DIR", src)
    monkeypatch.setattr(brief_send, "fetch_pdf", lambda url: None)
    seen = []

    def call(prompt):
        seen.append(prompt)
        return '{"growth": "**반도체 수출** 호조", "employment": ""}' if "growth" in prompt else "총평"

    content, _, _ = brief_send.build(["BOK", "IMF"], today=date(2026, 12, 4), call=call)
    bok, imf = content["blocks"]
    assert bok["growth"] == "**반도체 수출** 호조" and "반도체 수출 호조로 성장 확대" in seen[0]
    assert imf["source"] == "none" and imf["growth"] == "" and imf["gdp"] == "2.8"
