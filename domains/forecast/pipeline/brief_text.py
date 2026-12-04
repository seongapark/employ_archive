"""보고서 문장 초안 — ㅇ(성장 요인)·‣(고용 요인)·□ 총평. 핵심어는 **굵게** 표시해 받는다.

근거(rationales.json)는 원문 그대로라 화면용이다. 보고서 문장은 과 문체(개조식, 명사형
종결)로 다듬어야 해서 여기서 생성한다. 지어낸 수치를 막으려고, 생성 문장의 숫자는
원문(근거·요약 쪽)이나 표 값에 있는 것만 허용하고 아니면 그 문장을 버린다.

실패하면(토큰 만료 등) 근거 원문으로 물러선다 — 표와 '- (고용)' 줄은 생성과 무관하게 나간다.
"""
from __future__ import annotations

import json
import re

from . import brief, llm_select

# 과 견본의 노동연 블록. 노동연 2027 수치는 미공표라 보고서에 안 들어가므로 시험 대상(한은·KDI)과
# 겹치지 않는 문체 예시로 쓴다.
STYLE_EXAMPLE = """ㅇ (노동연) 2027년 2.7~3.1% 성장 전망, **반도체 중심의 성장**에도 **비반도체 부문과 내수 회복은 제한적**
‣ 반도체 성장의 고용 파급효과가 제한적인 가운데 **청년층 부진과 여성·고령층의 고용 개선세 둔화**가 제약 요인"""

PROMPT = """너는 고용노동부 미래고용분석과 보고서 작성자다. 아래 기관 전망 보고서 원문에서
두 문장을 개조식으로 쓴다.

growth: "ㅇ ({short}) {year}년 {gdp}% 성장 전망," 뒤에 붙일 성장 요인 구절.
  수요 부문(수출·설비투자·소비·건설투자) 가운데 무엇이 성장을 이끄는지(또는 제약하는지)를 쓴다.
  끝은 "~이 성장세 견인" 또는 "~ 확대 예상" 꼴.
employment: "‣" 뒤에 붙일 고용 요인 구절.
  어느 산업(제조업·서비스업·건설업 등)·어떤 수요(소비 등) 때문에 고용이 그렇게 전망되는지.
  계층(청년·여성·고령층) 부진이나 제약이 원문에 있으면 "다만 ~ 지속" 꼴로 덧붙인다.
  끝은 "~ 예상" 꼴.

규칙:
- 명사형 종결. 한 구절 35~55자. 부차적인 내용(물가·정책 등)은 빼고 핵심 요인 둘 정도만.
- 원문에 있는 내용만. 원문에 없는 숫자를 쓰지 않는다. 숫자는 가급적 쓰지 않는다.
- 기관명·연도·성장률 수치는 이미 앞에 있으니 반복하지 않는다.
- 원문에 해당 내용이 없으면 빈 문자열.
- 과 보고서처럼 핵심어 1~2곳을 **굵게** 감싼다(예시 참고). 조사·어미는 밖에 둔다.

문체 예시(다른 기관):
{example}

원문({title}, {published}):
{source}

JSON 한 개로만 답한다: {{"growth": "...", "employment": "..."}}"""

HEADLINE_PROMPT = """아래 기관별 {year}년 전망 요약을 종합해 보고서 맨 위 □ 총평 한 문장을 쓴다.
형식 예: "**주요 기관 전망**을 종합하면, **'27년 고용**은 **'26년 보다 개선**되나, **반도체 중심 성장**의 **노동시장 확산 정도**에 따라 회복폭은 상이"
- 80자 안팎, 명사형 종결. 요약에 없는 내용·숫자를 쓰지 않는다.
- 예처럼 핵심어를 **굵게** 감싼다.

{blocks}

문장만 답한다."""

_NUM = re.compile(r"\d+(?:\.\d+)?")


def _numbers_ok(text: str, allowed: str) -> bool:
    have = set(_NUM.findall(allowed))
    return all(n in have for n in _NUM.findall(text))


def _parse(body: str) -> dict:
    s, e = body.find("{"), body.rfind("}")
    return json.loads(body[s:e + 1]) if s >= 0 else {}


def org_phrases(ed: brief.Edition, year: int, rationales: list[dict],
                pages: list[str] | None = None, call=None) -> dict:
    """{'growth','employment','source'} — source 는 'llm' 또는 'rationale'."""
    call = call or llm_select._call_cli
    mine = [r for r in rationales if r["org"] == ed.org and r["published_at"] == ed.published_at]
    by = {r["indicator"]: r["text"] for r in mine}
    fallback = {"growth": by.get("gdp_growth", ""),
                "employment": by.get("emp_change", "") or by.get("unemp_rate", ""),
                "source": "rationale"}
    source = "\n".join(r["text"] for r in mine)
    if pages:
        source += "\n\n" + "\n".join(pages)[:30000]
    if not source.strip():   # 근거도 보관 본문도 없다 — 한국 서술이 없는 회차. 수치만 나간다
        return {"growth": "", "employment": "", "source": "none"}
    gdp = brief.fmt("gdp_growth", ed.value("gdp_growth", year))
    try:
        out = _parse(call(PROMPT.format(short=brief.SHORT.get(ed.org, ed.org), year=year, gdp=gdp,
                                        example=STYLE_EXAMPLE, title=ed.title,
                                        published=ed.published_at, source=source)))
    except Exception:
        return fallback
    res = {"source": "llm"}
    for k in ("growth", "employment"):
        t = (out.get(k) or "").strip()
        res[k] = t if t and _numbers_ok(t, source) else fallback[k]
    return res


def headline(blocks: list[str], year: int, call=None) -> str:
    call = call or llm_select._call_cli
    joined = "\n".join(blocks)
    try:
        t = call(HEADLINE_PROMPT.format(year=year, blocks=joined)).strip().strip('"').lstrip('□ ').strip()
    except Exception:
        return ""
    return t if _numbers_ok(t, joined + f" {year} {year - 1} {year % 100} {(year - 1) % 100}") else ""
