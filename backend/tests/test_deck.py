"""PowerPoint deck: structure, native charts, notes, honesty rules, API."""

import io
import time

import pytest
from fastapi.testclient import TestClient
from pptx import Presentation

from app.config import Settings
from app.main import create_app
from engine import analyze, with_target
from engine.deck import _findings, build_deck, recommendations
from engine.ml import train_models

from .conftest import SAMPLES


def slides_text(data: bytes) -> list[str]:
    prs = Presentation(io.BytesIO(data))
    out = []
    for s in prs.slides:
        parts = []
        for sh in s.shapes:
            if sh.has_text_frame:
                parts.append(sh.text_frame.text)
            elif sh.has_table:
                parts += [cell.text for row in sh.table.rows for cell in row.cells]
        out.append(" ".join(parts))
    return out


@pytest.fixture(scope="module")
def sleep(sleep_path):
    r = analyze(sleep_path)
    return r, train_models(r.clean, r.profile, r.eda)


@pytest.fixture(scope="module")
def retail():
    r = analyze(SAMPLES / "retail_orders_messy.csv")
    return r, train_models(r.clean, r.profile, r.eda)


def test_structure_and_native_charts(sleep):
    r, ml = sleep
    data = build_deck(r, "business", ml)
    prs = Presentation(io.BytesIO(data))
    texts = slides_text(data)
    assert prs.slide_width > prs.slide_height  # 16:9
    joined = " | ".join(texts)
    for heading in ("What drives Sleep Disorder?", "Executive summary", "About the data", "Data preparation",
                    "Which model works best", "Recommended next steps", "How this analysis was done", "Data dictionary"):
        assert heading.lower() in joined.lower(), heading
    charts = sum(1 for s in prs.slides for sh in s.shapes if sh.has_chart)
    assert charts >= 8  # real, editable PowerPoint charts — not pictures
    assert not any(sh.shape_type == 13 for s in prs.slides for sh in s.shapes)  # 13 = picture
    for s in prs.slides:
        assert s.has_notes_slide and s.notes_slide.notes_text_frame.text.strip()


def test_states_the_best_model(sleep):
    r, ml = sleep
    texts = slides_text(build_deck(r, "business", ml))
    model_slide = next(t for t in texts if "WHICH MODEL WORKS BEST" in t)
    assert "Logistic regression predicts Sleep Disorder best" in model_slide
    assert "Random forest" in model_slide and "Gradient boosting" in model_slide  # full comparison table
    assert any("Where it is right and wrong" in t for t in texts)  # confusion matrix


def test_findings_are_varied(sleep):
    r, ml = sleep
    shapes = [(f["kind"], (f.get("chart") or {}).get("type")) for f in _findings(r, ml)]
    assert len(shapes) == 5
    assert max(shapes.count(s) for s in set(shapes)) <= 2


def test_leakage_never_presented_as_insight(retail):
    r, ml = retail
    assert not any("Refund Amount" in f["columns"] for f in _findings(r, ml))
    recs = recommendations(r, ml)
    assert any("Never use 'Refund Amount'" in a for a, _ in recs)
    assert not any("Refund Amount" in a and "Never" not in a for a, _ in recs)
    texts = slides_text(build_deck(r, "business", ml))
    drivers = next(t for t in texts if "WHAT DRIVES THE OUTCOME" in t)
    assert "Left out: Refund Amount" in drivers


def test_moderate_model_recommends_prioritising_not_automating(retail):
    r, ml = retail
    assert any(a.startswith("Use the model to prioritise") for a, _ in recommendations(r, ml))


def test_quality_never_rounded_up_to_perfect(retail):
    r, ml = retail
    texts = slides_text(build_deck(r, "business", ml))
    about = next(t for t in texts if "ABOUT THE DATA" in t)
    assert "(100/100)" not in about and "/100)" in about


def test_regression_and_no_target(sleep):
    r, _ = sleep
    reg = with_target(r, "Sleep Duration")
    ml = train_models(reg.clean, reg.profile, reg.eda)
    texts = slides_text(build_deck(reg, "analyst", ml))
    assert any("Predicted vs actual" in t for t in texts)
    none = with_target(r, None)
    texts = slides_text(build_deck(none, "business", None))
    assert texts[0].strip().startswith("What sleep_health.csv tells us")
    assert not any("WHICH MODEL WORKS BEST" in t for t in texts)


def test_api_trains_models_if_needed(tmp_path):
    settings = Settings(data_dir=tmp_path / "uploads", samples_dir=SAMPLES, frontend_dist=tmp_path / "none")
    with TestClient(create_app(settings)) as c:
        sid = c.post("/api/samples/sleep_health.csv/sessions").json()["id"]
        for _ in range(200):
            if c.get(f"/api/sessions/{sid}").json()["status"] == "ready":
                break
            time.sleep(0.05)
        assert c.get(f"/api/sessions/{sid}/models").json()["status"] == "idle"
        r = c.get(f"/api/sessions/{sid}/export/deck")
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("application/vnd.openxmlformats-officedocument.presentationml")
        assert "presentation.pptx" in r.headers["content-disposition"]
        assert any("WHICH MODEL WORKS BEST" in t for t in slides_text(r.content))
        # the training done for the deck is reused by the Models tab
        state = c.get(f"/api/sessions/{sid}/models").json()
        assert state["status"] == "ready" and not state["stale"]
        assert c.get(f"/api/sessions/{sid}/export/deck", params={"mode": "nope"}).status_code == 422
