"""보고서 추출 실행 — GitHub Actions(forecast-brief.yml)가 부른다.

    python -m domains.forecast.pipeline.brief_send --orgs BOK,KDI --to <봉인된 주소>
    python -m domains.forecast.pipeline.brief_send --orgs BOK,KDI --out brief.hwpx   # 메일 없이 파일만

환경: REPORT_KEY(봉인 해제), GMAIL_USER·GMAIL_APP_PASSWORD(발송), JUDGE_PROVIDER=cli·
CLAUDE_CODE_OAUTH_TOKEN(문장 초안). 설계: docs/superpowers/specs/2026-12-01-전망보고서추출-design.md
"""
from __future__ import annotations

import argparse
import html
import base64
import json
import os
import smtplib
import sys
from datetime import datetime, timedelta, timezone
from email.header import Header
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

from . import brief, brief_hwpx, brief_text, http

DATA = Path(__file__).resolve().parent.parent / "data"
KST = timezone(timedelta(hours=9))
# Gmail 한도는 25MB 지만 base64 로 1.37배 불어난다. 넘치는 원본은 본문 링크로.
ATTACH_BUDGET = 17 * 1024 * 1024
SUMMARY_PAGES = 6    # 문장 초안에 주는 원본 앞쪽(요약·성장 전망은 앞쪽에 있다)
EMP_PAGES = 6        # 그리고 고용 서술이 많은 쪽. KDI 본편은 176쪽이라 앞쪽엔 고용 얘기가 거의 없다(실측).


def pick_pages(pages: list[str]) -> list[str]:
    head = pages[:SUMMARY_PAGES]
    rest = sorted(range(SUMMARY_PAGES, len(pages)),
                  key=lambda i: -(pages[i].count("취업자") * 2 + pages[i].count("고용")))
    emp = sorted(i for i in rest[:EMP_PAGES] if pages[i].count("취업자") + pages[i].count("고용") >= 3)
    return head + [pages[i] for i in emp]


def unseal(token: str, key_b64: str) -> str:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    raw = base64.b64decode(token)
    return AESGCM(base64.b64decode(key_b64)).decrypt(raw[:12], raw[12:], None).decode()


def fetch_pdf(url: str) -> bytes | None:
    if not url:
        return None
    try:
        r = http.get(url)
    except Exception as exc:
        print(f"!! 원본 못 받음 {url}: {exc}")
        return None
    return r.content if r.content[:5] == b"%PDF-" else None


def build(orgs: list[str], today=None, call=None, year: int | None = None,
          start: int | None = None, end: int | None = None):
    today = today or datetime.now(KST).date()
    records = json.loads((DATA / "forecasts.json").read_text(encoding="utf-8"))
    rationales = json.loads((DATA / "rationales.json").read_text(encoding="utf-8"))
    year = year or brief.target_year(today)
    eds = [e for e in (brief.latest_edition(records, o) for o in orgs) if e]
    pdfs, blocks = {}, []
    for ed in eds:
        # 이 PC 가 받아 둔 보관본만 쓴다(tools/forecast_sources.py). 해외 러너는 고용정보원·기재부를
        # 못 받고, 원본 전체를 주면 OECD 중간전망·IMF 처럼 한국 서술이 없는 보고서에서 다른 나라
        # 얘기를 한국 근거로 쓴다. 보관본 본문은 근거 수집과 같은 규칙으로 읽은 쪽들이다.
        cache = brief.source_cache(ed.org, ed.published_at) or {}
        pages = pick_pages(cache["pages"]) if cache.get("pages") else None
        data = fetch_pdf(brief.SOURCES_RELEASE + cache["asset"]) if cache.get("asset") else None
        pdfs[ed.org] = data or fetch_pdf(ed.source_url)
        ph = brief_text.org_phrases(ed, year, rationales, pages, call=call)
        blocks.append({"org": ed.org, "short": brief.SHORT.get(ed.org, ed.org),
                       "label": brief.LABEL.get(ed.org, brief.SHORT.get(ed.org, ed.org)),
                       "full": brief.FULL.get(ed.org, ed.org),
                       "gdp": brief.fmt("gdp_growth", ed.value("gdp_growth", year)),
                       "growth": ph["growth"], "employment_line": brief.employment_line(ed, year),
                       "employment": ph["employment"], "source": ph["source"]})
    summary = [f"({b['short']}) {year}년 {b['gdp']}% 성장, {brief.plain(b['growth'])} / {brief.plain(b['employment_line'])} / {brief.plain(b['employment'])}"
               for b in blocks]
    content = {"year": year, "date": f"'{today.year % 100}. {today.month}. {today.day}.",
               "headline": brief_text.headline(summary, year, call=call),
               "table": brief.table(eds, start or (end or year) - brief.MAX_SPAN + 1, end or year), "blocks": blocks}
    return content, eds, pdfs


def _attachment(data: bytes, subtype: str, name: str) -> MIMEApplication:
    """한글 파일명을 RFC 2047 한 덩어리로 넣는다. EmailMessage 기본(RFC 2231)은 긴 이름을
    filename*0*·*1*·*2* 로 쪼개는데, 이를 못 잇는 메일 앱은 끝 조각의 확장자(.hwpx)를 잃는다(12/4)."""
    part = MIMEApplication(data, subtype)
    enc = Header(name, "utf-8").encode(maxlinelen=10000)
    part.set_param("name", enc)
    part.add_header("Content-Disposition", f'attachment; filename="{enc}"')
    return part


APP_URL = "https://seongapark.github.io/employ_archive/forecast/"


def _html(lines: list[str], eds) -> str:
    """글 본문과 같은 내용에 링크를 건 HTML. 긴 다운로드 주소(% 인코딩)는 메일 앱 자동 링크가
    중간에 끊기도 해서 파일 이름에 직접 건다."""
    urls = [ed.source_url for ed in eds if ed.source_url]
    out = []
    for line in lines:
        url = next((u for u in urls if line.endswith(": " + u)), None)
        if url:
            label = line[2:-len(url) - 2]
            out.append(f'- <a href="{html.escape(url)}">{html.escape(label)}</a>')
        elif line == APP_URL:
            out.append(f'<a href="{APP_URL}">고용데이터아카이브 고용전망</a>')
        else:
            out.append(html.escape(line))
    return "<div>" + "<br>".join(out) + "</div>"


def mail(to: str, content: dict, hwpx: bytes, eds, pdfs) -> None:
    # 붙여넣기에 섞인 공백·줄바꿈을 걷는다 — 앱 비밀번호는 16자 영문
    user = os.environ["GMAIL_USER"].strip()
    raw = os.environ["GMAIL_APP_PASSWORD"]
    pw = "".join(c for c in raw if c.isascii() and c.isalpha())   # 앱 비밀번호는 영문 16자뿐 — 따옴표 등 섞인 것을 걷는다
    junk = sorted({c for c in raw if not (c.isascii() and c.isalpha())} - {" "})
    if junk:
        print(f"앱 비밀번호에서 글자가 아닌 것을 뺐습니다: {[hex(ord(c)) for c in junk]}", file=sys.stderr)
    msg = MIMEMultipart()
    msg["Subject"] = Header(f"주요 기관의 {content['year']}년 경제 및 고용 전망 ({content['date'].strip()})", "utf-8")
    msg["From"] = user
    msg["To"] = to
    lines = ["고용데이터아카이브 보고서 추출입니다.", "",
             "□ 총평은 초안입니다. 확인 후 고쳐 쓰세요."]
    if any(b["source"] == "rationale" for b in content["blocks"]):
        lines.append("일부 기관 문장은 초안 생성에 실패해 원문 근거 문장을 그대로 넣었습니다.")
    bare = [b["short"] for b in content["blocks"] if b["source"] == "none"]
    if bare:
        lines.append(f"{'·'.join(bare)}: 보고서에 한국 서술이 없어(또는 원본 보관 전이라) 수치만 넣었습니다.")
    lines += ["", "기관 원본 보고서:"]
    attach, used = [], 0
    for ed in eds:
        data, name = pdfs.get(ed.org), brief.attachment_name(ed)
        if data and used + len(data) <= ATTACH_BUDGET:
            attach.append((data, name))
            used += len(data)
            lines.append(f"- {name} (첨부): {ed.source_url}")
        else:
            lines.append(f"- {name}: {ed.source_url}")
    lines += ["", APP_URL]
    body = MIMEMultipart("alternative")   # 글 + HTML(링크) — 메일 앱이 고른다
    body.attach(MIMEText("\n".join(lines), "plain", "utf-8"))
    body.attach(MIMEText(_html(lines, eds), "html", "utf-8"))
    msg.attach(body)
    msg.attach(_attachment(hwpx, "octet-stream", f"주요기관_{content['year']}년_경제및고용전망.hwpx"))
    for data, name in attach:
        msg.attach(_attachment(data, "pdf", name))
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as s:
        try:
            s.login(user, pw)
        except smtplib.SMTPException:
            # 값은 찍지 않고 모양만 — 시크릿을 잘못 넣었는지 가려낸다
            print(f"Gmail 로그인 실패: 주소 {len(user)}자 ascii={user.isascii()} gmail={user.endswith('@gmail.com')}, "
                  f"비밀번호 {len(pw)}자 ascii={pw.isascii()} alpha={pw.isalpha()}", file=sys.stderr)
            raise
        s.send_message(msg)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--orgs", required=True)
    ap.add_argument("--to")
    ap.add_argument("--out")
    # 워커가 빈 문자열을 넘길 수 있다 — 비면 기본값(보내는 날 기준 연도, 표는 그 연도까지 3개년)
    ap.add_argument("--year", default="")
    ap.add_argument("--start", default="")
    ap.add_argument("--end", default="")
    a = ap.parse_args(argv)
    orgs = [o for o in a.orgs.split(",") if o][:3]
    num = lambda v: int(v) if v.strip() else None
    content, eds, pdfs = build(orgs, year=num(a.year), start=num(a.start), end=num(a.end))
    hwpx = brief_hwpx.build(content)
    if a.out:
        Path(a.out).write_bytes(hwpx)
        Path(a.out).with_suffix(".json").write_text(json.dumps(content, ensure_ascii=False, indent=1), encoding="utf-8")
    if a.to:
        to = unseal(a.to, os.environ["REPORT_KEY"])
        print(f"::add-mask::{to}")
        mail(to, content, hwpx, eds, pdfs)
        print("보냄")
    return 0


if __name__ == "__main__":
    sys.exit(main())
