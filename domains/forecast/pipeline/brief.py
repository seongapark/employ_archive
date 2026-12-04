"""「주요 기관의 Y년 경제 및 고용 전망」 1쪽 보고서의 내용 조립.

수치로 정해지는 것(표, '- (고용)' 줄)만 여기서 만든다. 문장 생성(총평·○·▸)은
brief_text.py, hwpx 는 brief_hwpx.py 가 맡는다. 설계:
docs/superpowers/specs/2026-12-01-전망보고서추출-design.md
"""
from __future__ import annotations

import gzip
import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

ROWS = [("gdp_growth", "경제성장률(%)"), ("emp_change", "취업자증가(만명)"),
        ("emp_rate", "고용률(%)"), ("unemp_rate", "실업률(%)")]

# 보고서 표기(과 견본 기준). orgs.json 의 short_ko 는 앱 화면용이라 따로 둔다.
# 보고서 ㅇ 줄 기관 표기 — 과 원본은 한은만 정식 이름으로 쓴다
LABEL = {"BOK": "한국은행"}
SHORT = {"BOK": "한은", "KDI": "KDI", "KLI": "노동연", "MOEF": "기재부", "KIET": "산업연",
         "IMF": "IMF", "OECD": "OECD", "KEIS": "고용정보원"}
FULL = {"BOK": "한국은행", "KDI": "한국개발연구원", "KLI": "한국노동연구원", "MOEF": "기획재정부",
        "KIET": "산업연구원", "IMF": "IMF", "OECD": "OECD", "KEIS": "한국고용정보원"}
# 기관이 원래 안 내는 지표는 '-', 낼 수 있는데 이 회차에 없으면 빈칸.
NOT_PUBLISHED_BY_ORG = {"KDI": {"emp_rate"}, "KIET": {"emp_change", "emp_rate", "unemp_rate"},
                        "IMF": {"emp_change", "emp_rate"}, "OECD": {"emp_rate"}}


@dataclass
class Edition:
    org: str
    published_at: str
    title: str
    source_url: str
    values: dict = field(default_factory=dict)   # (indicator, year) -> float

    def value(self, indicator: str, year: int):
        return self.values.get((indicator, year))


def latest_edition(records: list[dict], org: str) -> Edition | None:
    mine = [r for r in records if r["org"] == org]
    if not mine:
        return None
    last = max(r["published_at"] for r in mine)
    recs = [r for r in mine if r["published_at"] == last]
    ed = Edition(org, last, recs[0]["report_title"], recs[0].get("source_url") or "")
    for r in recs:
        if r.get("target_period", "annual") == "annual":
            ed.values[(r["indicator"], r["target_year"])] = r["value"]
    # 최근 회차가 다루지 않는 지난해(예: 한은 11월호는 2026~2028)는 그 기관의 가장 최근
    # 회차 값으로 채운다 — 과 견본도 '25년 칸을 채워 둔다. (내 판단, 설계 문서 참고)
    for r in sorted(mine, key=lambda r: r["published_at"], reverse=True):
        key = (r["indicator"], r["target_year"])
        if r.get("target_period", "annual") == "annual" and key not in ed.values:
            ed.values[key] = r["value"]
    return ed


def target_year(today: date) -> int:
    # ponytail: 10월부터는 다음 해 전망 보고서로 본다(기관들이 하반기에 다음 해 전망을 낸다).
    return today.year + 1 if today.month >= 10 else today.year


def fmt(indicator: str, v) -> str:
    if v is None:
        return ""
    if indicator == "emp_change":
        return str(int(v)) if float(v).is_integer() else f"{v:.1f}"
    return f"{v:.1f}"


def cell(ed: Edition, indicator: str, year: int) -> str:
    v = ed.value(indicator, year)
    if v is None and indicator in NOT_PUBLISHED_BY_ORG.get(ed.org, ()):
        return "-"
    return fmt(indicator, v)


def header(ed: Edition) -> str:
    return f"{SHORT.get(ed.org, ed.org)}('{ed.published_at[2:4]}.{int(ed.published_at[5:7])})"


MAX_SPAN = 3   # 양식 표가 기관마다 3칸이다


def table(editions: list[Edition], start: int, end: int) -> dict:
    """표에 넣을 값. 작성자가 고른 시작~끝 연도(최대 MAX_SPAN 개 — 넘치면 끝 연도 쪽을 남긴다)."""
    years = list(range(max(min(start, end), end - MAX_SPAN + 1), end + 1))
    return {
        "headers": [header(e) for e in editions],
        "years": [f"'{y % 100:02d}년" for y in years],
        "rows": [(label, [cell(e, code, y) for e in editions for y in years]) for code, label in ROWS],
    }


def employment_line(ed: Edition, year: int) -> str:
    """'- (고용)' 줄. 수치만으로 조립한다 — 생성하지 않는다. 취업자 전망이 없으면 빈 문자열.
    과 원본처럼 핵심어를 **굵게** 표시한다(hwpx 가 굵은 글자로 바꾼다, 글로 쓸 때는 plain())."""
    now, prev = ed.value("emp_change", year), ed.value("emp_change", year - 1)
    if now is None:
        return ""
    s = f"**(고용)** {year}년 취업자는 **{fmt('emp_change', now)}만 명 증가**하여 "
    if prev is not None:
        d = now - prev
        trend = "증가폭 확대" if d >= 1 else "증가폭 축소" if d <= -1 else "비슷한 수준"
        s += f"{year - 1}년(+{fmt('emp_change', prev)}만명)보다 **{trend}** 전망"
    else:
        s += "증가 전망"
    tail = []
    rate, rate_prev = ed.value("emp_rate", year), ed.value("emp_rate", year - 1)
    if rate is not None:
        t = f"**고용률**은 **{rate:.1f}%**"
        if rate_prev is not None:
            t += f"({rate - rate_prev:+.1f}%p)"
        tail.append(t)
    un = ed.value("unemp_rate", year)
    if un is not None:
        tail.append(f"**실업률**은 **{un:.1f}%**")
    if tail:
        s += ", " + ", ".join(tail) + " 전망"
    return s


# 원본 보관본 — 이 PC 가 tools/forecast_sources.py 로 만든다. 보고서 추출은 해외에서 돌아
# 국내 사이트를 못 받으므로 이것만 쓴다.
SOURCES_DIR = Path(__file__).resolve().parent.parent / "sources"
SOURCES_RELEASE = "https://github.com/seongapark/employ_archive/releases/download/forecast-sources/"


def source_cache_path(org: str, published_at: str) -> Path:
    return SOURCES_DIR / f"{org}_{published_at}.json.gz"


def source_cache(org: str, published_at: str) -> dict | None:
    """{"url", "pages", "asset"} — pages 가 비면 한국 서술이 없는 회차(IMF, OECD 중간전망)."""
    p = source_cache_path(org, published_at)
    return json.loads(gzip.decompress(p.read_bytes())) if p.exists() else None


def plain(text: str) -> str:
    return text.replace("**", "")


def attachment_name(ed: Edition) -> str:
    return f"{FULL.get(ed.org, ed.org)}_경제전망보고서_{ed.published_at}.pdf"
