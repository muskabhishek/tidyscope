"""HTTP API tests (FastAPI TestClient, isolated temp storage)."""

import io
import json
import time

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

from .conftest import SAMPLES


def make_client(tmp_path, **overrides) -> TestClient:
    settings = Settings(data_dir=tmp_path / "uploads", samples_dir=SAMPLES, **overrides)
    return TestClient(create_app(settings))


@pytest.fixture
def client(tmp_path):
    with make_client(tmp_path) as c:
        yield c


def wait_ready(client: TestClient, sid: str, timeout: float = 15) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        body = client.get(f"/api/sessions/{sid}").json()
        if body["status"] in {"ready", "error"}:
            return body
        time.sleep(0.05)
    raise AssertionError("analysis did not finish in time")


def upload(client, data: bytes, name: str):
    return client.post("/api/sessions", files={"file": (name, data, "application/octet-stream")})


@pytest.fixture
def sleep_session(client):
    r = client.post("/api/samples/sleep_health.csv/sessions")
    assert r.status_code == 202
    sid = r.json()["id"]
    assert wait_ready(client, sid)["status"] == "ready"
    return sid


# --------------------------------------------------------------------------- #
def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_samples_listed(client):
    samples = client.get("/api/samples").json()
    sleep = next(s for s in samples if s["id"] == "sleep_health.csv")
    assert sleep["title"] == "Sleep Health & Lifestyle"


def test_sample_analysis(client, sleep_session):
    status = client.get(f"/api/sessions/{sleep_session}").json()
    assert status["n_rows"] == 374
    assert status["quality"]["grade"] == "B"
    assert any(w["code"] == "duplicates" for w in status["warnings"])

    a = client.get(f"/api/sessions/{sleep_session}/analysis").json()
    assert {"session", "meta", "quality", "schema", "plan", "log", "profile", "code"} <= a.keys()
    step = a["plan"][0]
    assert {"op_id", "kind", "title", "explanation", "code", "enabled", "confidence"} <= step.keys()
    assert set(step["explanation"]) == {"learn", "analyst", "business"}


def test_upload_flow_rows_code_download(client, messy_bytes):
    r = upload(client, messy_bytes, "messy.csv")
    assert r.status_code == 202
    sid = r.json()["id"]
    assert wait_ready(client, sid)["status"] == "ready"

    rows = client.get(f"/api/sessions/{sid}/rows", params={"limit": 3}).json()
    assert rows["total"] == 11 and len(rows["rows"]) == 3
    price = rows["columns"].index("Price")
    assert rows["rows"][0][price] == pytest.approx(1200.5)
    income = rows["columns"].index("Income")
    assert rows["rows"][1][income] is None  # "NA" -> JSON null

    raw = client.get(f"/api/sessions/{sid}/rows", params={"stage": "raw", "limit": 1}).json()
    assert raw["rows"][0][raw["columns"].index("Price")] == "$1,200.50"

    code = client.get(f"/api/sessions/{sid}/code", params={"download": True})
    assert "attachment" in code.headers["content-disposition"]
    assert "pd.read_csv" in code.text

    csv = client.get(f"/api/sessions/{sid}/download")
    assert csv.headers["content-type"].startswith("text/csv")
    assert pd.read_csv(io.BytesIO(csv.content)).shape == (11, 8)

    xlsx = client.get(f"/api/sessions/{sid}/download", params={"format": "xlsx"})
    assert pd.read_excel(io.BytesIO(xlsx.content)).shape == (11, 8)


def test_sse_stream_reports_progress_then_done(client):
    sid = client.post("/api/samples/sleep_health.csv/sessions").json()["id"]
    events = []
    with client.stream("GET", f"/api/sessions/{sid}/events") as resp:
        assert resp.headers["content-type"].startswith("text/event-stream")
        for line in resp.iter_lines():
            if line.startswith("event:"):
                events.append(line.split(":", 1)[1].strip())
            if line.startswith("data:") and events[-1] == "done":
                assert json.loads(line[5:])["status"] == "ready"
                break
    assert events[-1] == "done"


def test_toggle_reset_and_persistence(tmp_path):
    with make_client(tmp_path) as c:
        sid = c.post("/api/samples/sleep_health.csv/sessions").json()["id"]
        wait_ready(c, sid)
        plan = c.get(f"/api/sessions/{sid}/analysis").json()["plan"]
        merge = next(s for s in plan if s["kind"] == "merge_categories" and s["column"] == "BMI Category")

        r = c.patch(f"/api/sessions/{sid}/plan/{merge['op_id']}", json={"enabled": False})
        assert r.status_code == 200
        top = r.json()["profile"]["columns"]["BMI Category"]["top_values"]
        assert "Normal Weight" in {t["value"] for t in top}
        saved = json.loads((tmp_path / "uploads" / sid / "session.json").read_text())
        assert saved["overrides"] == {merge["op_id"]: False}

    # "Restart": a brand-new app on the same storage recomputes and keeps the toggle.
    with make_client(tmp_path) as c2:
        assert wait_ready(c2, sid)["status"] == "ready"
        plan = c2.get(f"/api/sessions/{sid}/analysis").json()["plan"]
        assert next(s for s in plan if s["op_id"] == merge["op_id"])["enabled"] is False

        reset = c2.post(f"/api/sessions/{sid}/plan/reset").json()
        assert next(s for s in reset["plan"] if s["op_id"] == merge["op_id"])["enabled"] is True


def test_target_endpoint_and_persistence(tmp_path):
    with make_client(tmp_path) as c:
        sid = c.post("/api/samples/sleep_health.csv/sessions").json()["id"]
        wait_ready(c, sid)
        a = c.get(f"/api/sessions/{sid}/analysis").json()
        assert a["eda"]["target"]["column"] == "Sleep Disorder"

        r = c.put(f"/api/sessions/{sid}/target", json={"column": "Sleep Duration"})
        assert r.status_code == 200
        assert r.json()["eda"]["target"]["analysis"]["problem_type"] == "regression"
        assert c.put(f"/api/sessions/{sid}/target", json={"column": "Nope"}).status_code == 422

    with make_client(tmp_path) as c2:  # restart keeps the choice
        wait_ready(c2, sid)
        assert c2.get(f"/api/sessions/{sid}/analysis").json()["eda"]["target"]["column"] == "Sleep Duration"
        none = c2.put(f"/api/sessions/{sid}/target", json={"column": None}).json()
        assert none["eda"]["target"]["column"] is None
        auto = c2.put(f"/api/sessions/{sid}/target", json={"auto": True}).json()
        assert auto["eda"]["target"]["column"] == "Sleep Disorder"


def test_relationship_endpoint(client, sleep_session):
    r = client.get(f"/api/sessions/{sleep_session}/relationship", params={"a": "Stress Level", "b": "Quality of Sleep"})
    assert r.status_code == 200
    body = r.json()
    assert body["stat"]["measure"] == "pearson" and body["chart"]["type"] == "binned_line"
    assert "lower" in body["title"]["business"]
    # target is kept on the series axis
    r = client.get(f"/api/sessions/{sleep_session}/relationship", params={"a": "Sleep Disorder", "b": "BMI Category"}).json()
    assert r["chart"]["series_column"] == "Sleep Disorder"
    bad = client.get(f"/api/sessions/{sleep_session}/relationship", params={"a": "Person ID", "b": "Age"})
    assert bad.status_code == 422 and "identifier" in bad.json()["detail"]
    assert client.get(f"/api/sessions/{sleep_session}/relationship", params={"a": "Age", "b": "Age"}).status_code == 422


def wait_models(client, sid, timeout=120):
    deadline = time.time() + timeout
    while time.time() < deadline:
        body = client.get(f"/api/sessions/{sid}/models").json()
        if body["status"] in {"ready", "error"}:
            return body
        time.sleep(0.1)
    raise AssertionError("training did not finish in time")


def test_model_training_flow(client, sleep_session):
    sid = sleep_session
    assert client.get(f"/api/sessions/{sid}/models").json()["status"] == "idle"
    assert client.get(f"/api/sessions/{sid}/models/code").status_code == 409

    r = client.post(f"/api/sessions/{sid}/models")
    assert r.status_code == 202 and r.json()["status"] in {"running", "ready"}
    body = wait_models(client, sid)
    assert body["status"] == "ready" and body["stale"] is False
    assert body["result"]["target"] == "Sleep Disorder"
    assert any(row["is_best"] for row in body["result"]["leaderboard"])

    code = client.get(f"/api/sessions/{sid}/models/code")
    assert "make_pipeline" in code.text and "attachment" in code.headers["content-disposition"]

    # changing the target makes the trained result stale
    client.put(f"/api/sessions/{sid}/target", json={"column": "Sleep Duration"})
    assert client.get(f"/api/sessions/{sid}/models").json()["stale"] is True

    # no target -> can't train
    client.put(f"/api/sessions/{sid}/target", json={"column": None})
    bad = client.post(f"/api/sessions/{sid}/models")
    assert bad.status_code == 422 and "target" in bad.json()["detail"]


def test_exports(client, sleep_session):
    sid = sleep_session
    nb = client.get(f"/api/sessions/{sid}/export/notebook", params={"mode": "analyst"})
    assert nb.status_code == 200 and "attachment" in nb.headers["content-disposition"]
    body = json.loads(nb.content)
    assert body["nbformat"] == 4 and len(body["cells"]) > 10
    assert "Train models in the app" in nb.text  # not trained yet

    rep = client.get(f"/api/sessions/{sid}/export/report", params={"mode": "business", "download": False})
    assert rep.status_code == 200 and rep.headers["content-type"].startswith("text/html")
    assert "content-disposition" not in rep.headers
    assert "default-src 'none'" in rep.headers["content-security-policy"]
    assert "In short" in rep.text

    client.post(f"/api/sessions/{sid}/models")
    wait_models(client, sid)
    rep2 = client.get(f"/api/sessions/{sid}/export/report").text
    assert "Logistic regression" in rep2
    assert client.get(f"/api/sessions/{sid}/export/report", params={"mode": "nope"}).status_code == 422


def test_chat_endpoints(client, sleep_session):
    sid = sleep_session
    sug = client.get(f"/api/sessions/{sid}/chat/suggestions").json()
    assert len(sug) >= 3 and sug[0] == "What affects Sleep Disorder?"
    a = client.post(f"/api/sessions/{sid}/chat", json={"question": "how many nurses have insomnia?"}).json()
    assert a["intent"] == "count" and "73 records" in a["answer"]["business"] and a["code"]
    assert client.post(f"/api/sessions/{sid}/chat", json={"question": "x" * 501}).status_code == 422
    # cleaning change -> engine rebuilt with the new data
    plan = client.get(f"/api/sessions/{sid}/analysis").json()["plan"]
    merge = next(s for s in plan if s["kind"] == "merge_categories" and s["column"] == "Occupation")
    client.patch(f"/api/sessions/{sid}/plan/{merge['op_id']}", json={"enabled": True})
    after = client.post(f"/api/sessions/{sid}/chat", json={"question": "how many software engineers"}).json()
    assert "Software Engineer" not in after["understood"]


def test_delete(client, sleep_session):
    assert client.delete(f"/api/sessions/{sleep_session}").status_code == 204
    assert client.get(f"/api/sessions/{sleep_session}").status_code == 404


# --------------------------------------------------------------------------- #
# Errors
# --------------------------------------------------------------------------- #
def test_rejects_bad_uploads(tmp_path):
    with make_client(tmp_path, max_upload_mb=1) as c:
        assert upload(c, b"a,b\n1,2", "data.json").status_code == 415
        assert upload(c, b"", "data.csv").status_code == 400
        assert upload(c, b"a,b\n" + b"1,2\n" * 300_000, "big.csv").status_code == 413


def test_corrupt_excel_reports_error(client):
    sid = upload(client, b"this is not a spreadsheet", "broken.xlsx").json()["id"]
    status = wait_ready(client, sid)
    assert status["status"] == "error"
    assert "Excel" in status["error"]
    assert client.get(f"/api/sessions/{sid}/analysis").status_code == 422


def test_not_found_cases(client, sleep_session):
    assert client.get("/api/sessions/" + "0" * 32).status_code == 404
    assert client.get("/api/sessions/not-a-valid-id").status_code == 404
    assert client.post("/api/samples/..%2F..%2Fsecrets.csv/sessions").status_code == 404
    assert client.post("/api/samples/nope.csv/sessions").status_code == 404
    r = client.patch(f"/api/sessions/{sleep_session}/plan/doesnotexist", json={"enabled": True})
    assert r.status_code == 404


# --------------------------------------------------------------------------- dashboard filters
def test_filters_explore_and_filtered_chat(client, sleep_session):
    sid = sleep_session
    opts = client.get(f"/api/sessions/{sid}/filters").json()
    gender = next(o for o in opts if o["column"] == "Gender")
    assert gender["kind"] == "values" and {v["value"] for v in gender["values"]} == {"Male", "Female"}

    flt = [{"column": "Gender", "values": ["Female"]}, {"column": "Age", "min": 30, "max": 50}]
    dash = client.post(f"/api/sessions/{sid}/explore", json={"filters": flt}).json()
    assert 0 < dash["n"] < dash["total"] == 374
    assert dash["panels"] and dash["kpis"][0]["value"] == dash["n"]

    a = client.post(f"/api/sessions/{sid}/chat", json={"question": "How many records?", "filters": flt}).json()
    assert a["filters"] and "WITH data AS" in a["sql"]
    assert a["answer"]["business"].startswith(f"The data has {dash['n']:,} rows")

    rows = client.get(f"/api/sessions/{sid}/rows", params={"filters": json.dumps(flt), "limit": 5}).json()
    assert rows["total"] == dash["n"] and len(rows["rows"]) == 5

    # chat without filters still works the old way
    assert "filters" not in client.post(f"/api/sessions/{sid}/chat", json={"question": "How many records?"}).json()


def test_bad_filters_get_a_clear_error(client, sleep_session):
    sid = sleep_session
    r = client.post(f"/api/sessions/{sid}/explore", json={"filters": [{"column": "Nope", "values": ["x"]}]})
    assert r.status_code == 422 and "Nope" in r.json()["detail"]
    r = client.get(f"/api/sessions/{sid}/rows", params={"filters": "not json"})
    assert r.status_code == 422


def test_limits_report_the_configured_upload_size(tmp_path):
    with make_client(tmp_path, max_upload_mb=25) as c:
        assert c.get("/api/limits").json() == {"max_upload_mb": 25}
