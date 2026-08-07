import pytest

from app import app


@pytest.fixture
def client():
    app.config["TESTING"] = True
    with app.test_client() as client:
        yield client


def test_index_returns_200(client):
    response = client.get("/")
    assert response.status_code == 200


def test_trace_without_url_returns_parse_error(client):
    response = client.get("/api/trace")
    assert response.status_code == 200
    assert response.mimetype == "text/event-stream"
    body = response.get_data(as_text=True)
    assert '"stage": "parse"' in body
    assert '"status": "error"' in body
    assert "No URL given" in body


def test_full_trace_against_a_real_host(client):
    # Deliberately hits the real network (example.com is IANA-reserved for
    # exactly this kind of example/testing use) -- this app's entire purpose
    # is real DNS/TCP/HTTP calls, so a pure-mock test wouldn't actually prove
    # the feature works.
    response = client.get("/api/trace?url=http://example.com")
    body = response.get_data(as_text=True)
    assert '"stage": "dns"' in body
    assert '"stage": "tcp"' in body
    assert '"stage": "done"' in body
    assert '"status": "error"' not in body


def test_healthz_returns_200(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}
