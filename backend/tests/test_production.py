"""Production behaviour: serving the UI, security headers, session expiry, demo dataset."""

import json
import time

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.store import SessionStore
from engine import analyze
from engine.ml import train_models

from .conftest import SAMPLES


@pytest.fixture
def dist(tmp_path):
    d = tmp_path / "dist"
    (d / "assets").mkdir(parents=True)
    (d / "index.html").write_text("<!doctype html><title>Tidyscope</title><div id=root></div>", encoding="utf-8")
    (d / "assets" / "index-abc123.js").write_text("console.log(1)", encoding="utf-8")
    return d


def client_for(tmp_path, **kw) -> TestClient:
    return TestClient(create_app(Settings(data_dir=tmp_path / "uploads", samples_dir=SAMPLES, **kw)))


def test_serves_ui_with_security_headers(tmp_path, dist):
    with client_for(tmp_path, frontend_dist=dist) as c:
        home = c.get("/")
        assert home.status_code == 200 and "Tidyscope" in home.text
        assert "script-src 'self'" in home.headers["content-security-policy"]
        assert home.headers["x-frame-options"] == "DENY"
        assert home.headers["cache-control"] == "no-cache"
        asset = c.get("/assets/index-abc123.js")
        assert "immutable" in asset.headers["cache-control"]
        api = c.get("/api/health")
        assert api.json() == {"status": "ok"} and api.headers["x-content-type-options"] == "nosniff"
        assert "content-security-policy" not in api.headers  # API responses aren't documents


def test_unknown_api_paths_are_json_404(tmp_path, dist):
    with client_for(tmp_path, frontend_dist=dist) as c:
        for method in ("get", "post"):
            r = getattr(c, method)("/api/does/not/exist")
            assert r.status_code == 404 and r.json()["detail"] == "Not found."


def test_api_only_without_build(tmp_path):
    with client_for(tmp_path, frontend_dist=tmp_path / "missing") as c:
        assert c.get("/").status_code == 404
        assert c.get("/api/health").status_code == 200


def test_cors_can_be_disabled(tmp_path, monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "")
    assert Settings.from_env().cors_origins == []
    monkeypatch.setenv("CORS_ORIGINS", "https://a.example, https://b.example")
    assert Settings.from_env().cors_origins == ["https://a.example", "https://b.example"]


def test_session_expiry(tmp_path):
    store = SessionStore(tmp_path, ttl_hours=1)
    old = store.create(b"a,b\n1,2\n", "old.csv")
    fresh = store.create(b"a,b\n1,2\n", "new.csv")
    meta = tmp_path / old.id / "session.json"
    data = json.loads(meta.read_text())
    data["created_at"] = time.time() - 2 * 3600
    meta.write_text(json.dumps(data))
    assert store.cleanup() == 1
    assert not (tmp_path / old.id).exists() and (tmp_path / fresh.id).exists()
    assert store.get(old.id) is None


def test_expiry_disabled_by_default(tmp_path):
    store = SessionStore(tmp_path)
    s = store.create(b"a\n1\n", "x.csv")
    assert store.cleanup(now=time.time() + 10 * 365 * 86400) == 0
    assert (tmp_path / s.id).exists()


def test_samples_listed_with_demo(tmp_path):
    with client_for(tmp_path) as c:
        ids = {s["id"] for s in c.get("/api/samples").json()}
        assert {"sleep_health.csv", "retail_orders_messy.csv"} <= ids


# --------------------------------------------------------------------------- #
# The synthetic demo dataset exercises the planted problems
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="module")
def retail():
    return analyze(SAMPLES / "retail_orders_messy.csv")


def test_demo_cleaning_catches_planted_problems(retail):
    titles = [op.title() for op in retail.plan if op.enabled]
    assert any("'Wets' → 'West'" in t for t in titles)  # transposition typo
    assert any("'NORTH' → 'North'" in t for t in titles)
    assert any("Mark '?', '-', (blank) as missing in 'Delivery Days'" in t for t in titles)
    assert "Drop column 'Country'" in titles
    assert "Remove duplicate rows" in titles
    assert retail.clean["Unit Price"].dtype == "float64"
    assert set(retail.clean["Region"].cat.categories) == {"North", "South", "East", "West"}
    assert retail.schema.columns["Order ID"].role == "identifier"


def test_demo_leakage_excluded(retail):
    m = train_models(retail.clean, retail.profile, retail.eda)
    leak = next(e for e in m["excluded"] if e["column"] == "Refund Amount")
    assert "leakage" in leak["reason"]
    assert "Refund Amount" not in {f["column"] for f in m["features"]}
    best = next(r for r in m["leaderboard"] if r["is_best"])
    assert best["scores"]["balanced_accuracy"]["mean"] < 0.9  # honest, not a leaked "perfect" score


def test_demo_summary_admits_weak_model(retail):
    m = train_models(retail.clean, retail.profile, retail.eda)
    text = m["summary"]["business"]
    # better than guessing on balanced accuracy, but not on plain accuracy: the summary must say both
    assert "doesn't beat that on plain accuracy" in text and "signal is moderate" in text
