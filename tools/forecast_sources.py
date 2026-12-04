"""기관별 최신 전망 회차의 원본을 이 PC(국내)에서 받아 둔다 — 보고서 추출(brief_send)이 쓴다.

보고서 추출은 GitHub(해외)에서 돈다. 그런데 고용정보원·기재부는 해외 접속을 막고
(2026-09-15 확인), 고용정보원은 OCR 이 필요하고, OECD 는 한국 국가노트만 써야 한다.
그래서 매일 수집(collect-local.ps1) 끝에 근거 수집과 같은 규칙(documents.SOURCES)으로
본문을 읽어 저장소에 두고, PDF 는 GitHub 릴리스(forecast-sources)에 올린다.

    python -m tools.forecast_sources            # 없는 것만 받는다
    python -m tools.forecast_sources --dry-run  # 무엇을 받을지만

저장: domains/forecast/sources/{ORG}_{발표일}.json.gz = {"url", "pages", "asset"}.
기관마다 최신 회차 하나만 둔다(옛 것은 지운다). SOURCES 에 없는 회차(IMF, OECD 중간전망)는
한국 서술이 없어 본문을 두지 않는다 — PDF 만 올린다.
"""
from __future__ import annotations

import argparse
import gzip
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from domains.forecast.pipeline import brief, http
from domains.forecast.pipeline.documents import SOURCES

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "domains" / "forecast" / "data"
OUT = brief.SOURCES_DIR
RELEASE = "forecast-sources"
ORGS = ["BOK", "KDI", "KLI", "MOEF", "KIET", "IMF", "OECD", "KEIS"]


cache_path, load = brief.source_cache_path, brief.source_cache


def asset_name(org: str, published_at: str) -> str:
    return f"{org}_{published_at}.pdf"


def _upload(data: bytes, name: str) -> bool:
    if subprocess.run(["gh", "release", "view", RELEASE], capture_output=True).returncode != 0:
        subprocess.run(["gh", "release", "create", RELEASE, "--title", "전망 원본 보관",
                        "--notes", "tools/forecast_sources.py 가 올린다. 보고서 추출 첨부용."],
                       capture_output=True, check=True)
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / name
        f.write_bytes(data)
        r = subprocess.run(["gh", "release", "upload", RELEASE, str(f), "--clobber"], capture_output=True, text=True)
    if r.returncode != 0:
        print(f"!! {name} 올리기 실패: {r.stderr.strip()}")
    return r.returncode == 0


def run(dry_run: bool = False) -> int:
    records = json.loads((DATA / "forecasts.json").read_text(encoding="utf-8"))
    listed: dict[tuple[str, str], object] = {}
    for name, listing in SOURCES.items():
        try:
            for x in listing():
                listed[(x.org, x.published_at.isoformat())] = x
        except Exception as exc:
            print(f"!! {name} 목록: {type(exc).__name__}: {exc}")
    failed = 0
    for org in ORGS:
        ed = brief.latest_edition(records, org)
        if not ed or load(org, ed.published_at) is not None:
            continue
        doc = listed.get((org, ed.published_at))
        print(f"{org} {ed.published_at}: {'본문+PDF' if doc else 'PDF만(한국 서술 없는 회차)'}")
        if dry_run:
            continue
        try:
            url, pages = doc.fetch_pages() if doc else (ed.source_url, [])
        except Exception as exc:   # 본문을 못 읽으면 실패 — 다음 수집이 다시 한다
            print(f"!! {org} {ed.published_at}: {type(exc).__name__}: {exc}")
            failed += 1
            continue
        # PDF 를 못 받는 것은 실패로 치지 않는다 — IMF 원본은 PDF 가 아니라 웹페이지(403)다.
        # ponytail: 일시 장애로 못 받아도 다시 안 받는다. 그때 보고서 추출은 본문 링크로 보낸다.
        try:
            resp = http.get(ed.source_url) if ed.source_url else None
            pdf = resp.content if resp is not None and resp.content[:5] == b"%PDF-" else None
        except Exception as exc:
            print(f"   PDF 못 받음: {type(exc).__name__}: {exc}")
            pdf = None
        asset = asset_name(org, ed.published_at) if pdf and _upload(pdf, asset_name(org, ed.published_at)) else None
        OUT.mkdir(parents=True, exist_ok=True)
        for old in OUT.glob(f"{org}_*.json.gz"):
            old.unlink()
        cache_path(org, ed.published_at).write_bytes(gzip.compress(
            json.dumps({"url": url, "pages": pages, "asset": asset}, ensure_ascii=False).encode("utf-8"), mtime=0))
        print(f"   {len(pages)}쪽, PDF {'올림' if asset else '없음'}")
    return 1 if failed else 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    sys.exit(run(ap.parse_args().dry_run))
