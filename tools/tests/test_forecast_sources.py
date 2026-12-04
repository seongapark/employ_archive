import json
from datetime import date

from domains.forecast.pipeline import brief
from domains.forecast.pipeline.documents import Listed
from tools import forecast_sources as fs


def rec(org, pub):
    return {"org": org, "indicator": "gdp_growth", "target_year": 2027, "value": 1.0,
            "published_at": pub, "report_title": "t", "source_url": f"https://x/{org}.pdf", "target_period": "annual"}


def test_saves_latest_round_pages_and_pdf_failure_is_not_fatal(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    (data / "forecasts.json").write_text(json.dumps([rec("BOK", "2026-08-27"), rec("BOK", "2026-11-26"),
                                                     rec("IMF", "2026-10-13")]), encoding="utf-8")
    monkeypatch.setattr(fs, "DATA", data)
    monkeypatch.setattr(fs, "OUT", tmp_path / "src")
    monkeypatch.setattr(brief, "SOURCES_DIR", tmp_path / "src")
    monkeypatch.setattr(fs, "ORGS", ["BOK", "IMF"])
    bok = Listed("BOK", "t", date(2026, 11, 26), ("gdp_growth",), lambda: ("u", ["본문"]))
    monkeypatch.setattr(fs, "SOURCES", {"bok": lambda: [bok]})

    class R:
        content = b"%PDF-1"

    def get(url):
        if "IMF" in url:
            raise OSError("403")
        return R()

    monkeypatch.setattr(fs.http, "get", get)
    uploads = []
    monkeypatch.setattr(fs, "_upload", lambda data, name: uploads.append(name) or True)
    assert fs.run() == 0
    assert brief.source_cache("BOK", "2026-11-26") == {"url": "u", "pages": ["본문"], "asset": "BOK_2026-11-26.pdf"}
    assert brief.source_cache("IMF", "2026-10-13")["asset"] is None
    assert uploads == ["BOK_2026-11-26.pdf"]
    assert fs.run() == 0 and len(uploads) == 1   # 받은 것은 다시 안 받는다
