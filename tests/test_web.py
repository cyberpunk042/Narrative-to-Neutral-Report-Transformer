"""Web UI: it loads, and saved narratives stay private to it."""

import pytest

pytest.importorskip("flask")

from web import server  # noqa: E402

pytestmark = pytest.mark.integration


@pytest.fixture
def client(tmp_path, monkeypatch):
    history = tmp_path / "history"
    history.mkdir()
    monkeypatch.setattr(server, "HISTORY_DIR", history)
    return server.app.test_client()


@pytest.mark.parametrize("path", ["/", "/styles.css", "/app.js", "/api/examples"])
def test_page_and_assets_are_served(client, path):
    assert client.get(path).status_code == 200


def test_other_files_are_not_served(client):
    assert client.get("/server.py").status_code == 404


@pytest.mark.parametrize("item_id", ["../escaped", "/tmp/escaped", "a/b", "", None])
def test_history_cannot_write_outside_its_directory(client, tmp_path, item_id):
    assert client.post("/api/history", json={"id": item_id}).status_code == 400
    assert not list(tmp_path.rglob("*.json"))


def test_history_round_trip(client):
    assert client.post("/api/history", json={"id": "ab12cd34", "input": "x"}).status_code == 200
    assert client.get("/api/history/ab12cd34").json["input"] == "x"


def test_no_cross_origin_access(client):
    response = client.get("/api/history", headers={"Origin": "https://example.com"})
    assert "Access-Control-Allow-Origin" not in response.headers


def test_transform(client):
    response = client.post("/api/transform", json={"text": "I did not hit Officer Smith."})
    assert response.json["status"] == "success"
    assert "Reporter hit" not in response.json["rendered_text"]
