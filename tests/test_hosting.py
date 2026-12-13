"""Hosting on Render: the password sign-in, the health check, and messages that point to Render's settings."""
import pytest

from studio import app as studio_app
from studio import config


@pytest.fixture
def client():
    flask_app = studio_app.create_app(start_worker=False)
    flask_app.config["TESTING"] = True
    return flask_app.test_client()


@pytest.fixture
def hosted(monkeypatch):
    monkeypatch.setattr(config, "HOSTED", True)
    monkeypatch.setattr(config, "PASSWORD", "open sesame")


def test_on_your_computer_there_is_no_sign_in(client):
    assert client.get("/").status_code == 200
    assert client.get("/login").status_code == 302


def test_hosted_pages_need_the_password(client, hosted, monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)
    r = client.get("/settings")
    assert r.status_code == 302 and "/login" in r.headers["Location"]
    assert client.post("/projects").status_code == 401
    assert client.get("/projects/1/status").status_code == 401
    assert client.get("/healthz").get_data(as_text=True) == "ok"

    r = client.post("/login?next=/settings", data={"password": "wrong"})
    assert r.status_code == 401 and "isn't right" in r.get_data(as_text=True)
    r = client.post("/login?next=/settings", data={"password": "open sesame"})
    assert r.status_code == 302 and r.headers["Location"].endswith("/settings")
    page = client.get("/settings").get_data(as_text=True)
    assert "Sign out" in page and "Render" in page

    client.post("/logout")
    assert client.get("/").status_code == 302


def test_sign_in_does_not_redirect_to_another_site(client, hosted):
    r = client.post("/login?next=//evil.example", data={"password": "open sesame"})
    assert r.headers["Location"] == "/"


def test_changing_the_password_signs_everyone_out(client, hosted, monkeypatch):
    client.post("/login", data={"password": "open sesame"})
    assert client.get("/").status_code == 200
    monkeypatch.setattr(config, "PASSWORD", "new one")
    assert client.get("/").status_code == 302


def test_hosted_without_a_password_stays_closed(client, monkeypatch):
    monkeypatch.setattr(config, "HOSTED", True)
    r = client.get("/")
    assert r.status_code == 503 and "STUDIO_PASSWORD" in r.get_data(as_text=True)
    assert client.post("/projects").status_code == 503


def test_missing_keys_point_to_render(client, hosted, monkeypatch):
    client.post("/login", data={"password": "open sesame"})
    monkeypatch.setattr(config, "ELEVENLABS_API_KEY", "")
    page = client.get("/").get_data(as_text=True)
    assert "ELEVENLABS_API_KEY" in page and "Environment" in page and ".env" not in page
