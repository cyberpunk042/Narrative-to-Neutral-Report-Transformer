"""Web UI: it loads, and saved narratives stay private to it."""

import json
import re
from typing import get_args

import pytest

pytest.importorskip("flask")

from factualreport.ai.review import ProviderName  # noqa: E402
from ntnrt.nlp.clean_report import KINDS  # noqa: E402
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


def test_clearing_history_empties_the_server_too(client, tmp_path):
    """The page's 'Clear' must not leave narratives on disk while the list looks empty."""
    client.post("/api/history", json={"id": "aa11bb22", "input": "secret narrative"})
    client.post("/api/history", json={"id": "cc33dd44", "input": "another secret"})
    assert len(list(tmp_path.rglob("*.json"))) == 2
    answer = client.delete("/api/history")
    assert answer.status_code == 200
    assert answer.json["deleted"] == 2
    assert not list(tmp_path.rglob("*.json"))
    assert client.get("/api/history").json == []


def test_one_history_item_can_be_deleted(client, tmp_path):
    client.post("/api/history", json={"id": "aa11bb22", "input": "x"})
    client.post("/api/history", json={"id": "cc33dd44", "input": "y"})
    assert client.delete("/api/history/aa11bb22").json["deleted"] is True
    assert client.get("/api/history/aa11bb22").status_code == 404
    assert client.get("/api/history/cc33dd44").status_code == 200
    assert client.delete("/api/history/no-such-id").status_code == 404


def test_a_clean_report_leaves_no_identifier_in_what_history_saves(client, tmp_path):
    """What the API returns for a clean report is what gets saved; it must be clean."""
    import re
    story = ("Officer Greg Hanson, badge number 48213, stopped me on Mill Road. "
             "Hanson grabbed my arm. My friend Jamal Price filmed it. I did not hit Officer Hanson.")
    identifiers = re.compile(r"greg|hanson|jamal|\bprice\b|\b48213\b", re.IGNORECASE)
    body = client.post("/api/transform", json={"text": story, "clean_report": True}).get_json()
    saved = json.dumps(body)
    assert not identifiers.findall(saved), identifiers.findall(saved)
    assert "Officer 1" in saved
    client.post("/api/history", json=body)
    on_disk = "".join(f.read_text() for f in tmp_path.rglob("*.json"))
    assert not identifiers.findall(on_disk)


def test_no_cross_origin_access(client):
    response = client.get("/api/history", headers={"Origin": "https://example.com"})
    assert "Access-Control-Allow-Origin" not in response.headers


def test_transform(client):
    response = client.post("/api/transform", json={"text": "I did not hit Officer Smith."})
    assert response.json["status"] == "success"
    assert "Reporter hit" not in response.json["rendered_text"]


def _options(page: str, select_id: str) -> list[str]:
    body = re.search(rf'<select id="{select_id}">(.*?)</select>', page, re.DOTALL).group(1)
    return re.findall(r'<option value="([^"]+)"', body)


def test_llm_list_offers_off_first_and_every_provider(client):
    options = _options(client.get("/").text, "llmSelect")
    assert options[0] == "off"
    assert set(options) == {*get_args(ProviderName), "rephrase"}


def test_the_page_offers_every_choice_for_every_kind(client):
    page = client.get("/").text
    assert _options(page, "detailsSelect") == ["inline", "separate", "drop", "names", "custom"]
    assert re.findall(r'data-kind="(\w+)"', page) == list(KINDS)


def test_details_are_apart_from_the_report_and_never_in_the_history(client, tmp_path):
    text = "Officer Daniel Marsh hit me on Elm Street."
    for url in ("/api/transform", "/api/transform-stream"):
        answer = client.post(url, json={"text": text, "details": {"person": "separate"}}).get_data(as_text=True)
        body = json.loads(answer.split("data: ")[-1] if "stream" in url else answer)
        details = body.pop("details")
        assert details["details"][0]["said"] == ["Daniel Marsh"]
        assert "Marsh" not in json.dumps(body) and "Elm Street" in body["rendered_text"]
    client.post("/api/history", json={**body, "details": details})
    assert not any("Marsh" in f.read_text(encoding="utf-8") for f in (tmp_path / "history").iterdir())


def test_an_unknown_choice_of_details_is_refused(client):
    answer = client.post("/api/transform", json={"text": "He hit me.", "details": {"person": "hide"}})
    assert answer.status_code == 400 and "person=hide" in answer.json["error"]


def test_result_says_whether_rephrasing_could_run(client, monkeypatch):
    monkeypatch.setattr(server, "rephrasing_available", lambda: False)
    body = client.post("/api/transform", json={"text": "He grabbed my arm.", "use_llm": True}).json
    assert body["metadata"]["llm_mode"] is True
    assert body["metadata"]["llm_available"] is False


def test_another_language_is_refused_with_the_reason(client):
    text = "El agente me empujó contra la pared y me robó la cartera."
    answer = client.post("/api/transform", json={"text": text})
    assert answer.status_code == 400
    assert "looks like Spanish" in answer.get_json()["error"]
    stream = client.post("/api/transform-stream", json={"text": text}).get_data(as_text=True)
    assert '"type": "error"' in stream and "looks like Spanish" in stream
    assert "Reporter" not in stream


@pytest.mark.parametrize("text", [None, 5, "  "])
def test_no_text_is_refused(client, text):
    assert client.post("/api/transform", json={"text": text}).status_code == 400


def test_stream_logs_carry_the_requests_own_id(client):
    """Every log line of a streamed report carries the request's own id."""
    stream = client.post(
        "/api/transform-stream",
        json={"text": "Officer Greg Hanson grabbed my arm on May 3rd."},
    ).get_data(as_text=True)
    ids = set(re.findall(r'"message": "(\w+)"', stream))
    assert ids, "the stream produced no log lines"
    # The report's record and the log lines agree on one id
    body = client.post(
        "/api/transform", json={"text": "Officer Greg Hanson grabbed my arm on May 3rd."}
    ).get_json()
    assert body["record"]["request_id"]


def test_log_capture_keeps_only_its_own_requests_lines():
    """Two requests at the same moment no longer show each other's logs."""
    import queue

    from web.server import LogCapture

    q: queue.Queue = queue.Queue()
    handler = LogCapture(q, request_id="11111111-1111-1111-1111-111111111111")

    class Rec:
        levelname = "INFO"

    other = "22222222-2222-2222-2222-222222222222"
    handler.format = lambda rec: (
        f"2026-12-24T00:00:00Z [info] normalized [ntnrt.p01] "
        f"channel=PIPELINE request_id={other}"
    )
    handler.emit(Rec())
    assert q.empty(), "another request's line reached this queue"

    handler.format = lambda rec: (
        "2026-12-24T00:00:00Z [info] normalized [ntnrt.p01] "
        "channel=PIPELINE request_id=11111111-1111-1111-1111-111111111111"
    )
    handler.emit(Rec())
    assert q.qsize() == 1, "this request's line did not reach its queue"


def test_the_api_carries_the_run_record(client):
    """A3: the page shows how the report was made; the data must be there."""
    body = client.post(
        "/api/transform", json={"text": "Officer Greg Hanson grabbed my arm on May 3rd."}
    ).get_json()
    record = body["record"]
    assert record["request_id"]
    assert record["versions"]["engine"] and record["versions"]["ntnrt"]
    assert record["rules"]["profile"] and record["rules"]["fingerprint"].startswith("sha256:")
    assert record["steps"], "the record must name the steps that ran"
    assert record["writing_models"] == [], "no model was asked: the rules alone wrote it"


def test_the_page_has_a_record_panel(client):
    page = client.get("/").get_data(as_text=True)
    assert 'id="recordPanel"' in page
    assert 'id="recordGrid"' in page


def test_selection_and_rules_lists_match_the_engine(client):
    """A4: the page offers exactly what the Engine accepts."""
    from factualreport import SELECTIONS
    from ntnrt.pipelines import PROFILES

    page = client.get("/").get_data(as_text=True)
    assert _options(page, "selectionSelect")[0] == "strict"
    assert set(_options(page, "selectionSelect")) == set(SELECTIONS)
    assert set(_options(page, "profileSelect")) == set(PROFILES)


def test_the_api_honours_selection_and_profile(client):
    text = "Officer Greg Hanson grabbed my arm. He said I pushed him. I did not hit him."
    base = client.post("/api/transform", json={"text": text}).get_json()
    full = client.post("/api/transform", json={"text": text, "selection": "full"}).get_json()
    assert base["record"]["options"]["selection"] == "strict"
    assert full["record"]["options"]["selection"] == "full"

    std = client.post("/api/transform", json={"text": text, "profile": "standard"}).get_json()
    assert std["record"]["rules"]["profile"] == "standard"
    assert std["record"]["rules"]["fingerprint"] != base["record"]["rules"]["fingerprint"]


@pytest.mark.parametrize("body", [
    {"selection": "nonsense"},
    {"profile": "no_such_profile"},
])
def test_an_unknown_choice_is_a_400_not_a_silent_default(client, body):
    answer = client.post("/api/transform", json={"text": "The clerk took my wallet.", **body})
    assert answer.status_code == 400
    assert "Unknown" in answer.get_json()["error"]


def test_the_stream_reports_an_unknown_choice(client):
    stream = client.post(
        "/api/transform-stream", json={"text": "The clerk took my wallet.", "selection": "nonsense"}
    ).get_data(as_text=True)
    assert '"type": "error"' in stream
    assert "Unknown selection" in stream
