"""The web app from end to end: upload a screenshot, get a video, and the error page when it can't be read.
The background worker is run by hand here (worker.run_next), so each test is predictable."""
import io

import pytest

from studio import app as studio_app
from studio import db, worker

from conftest import KEIKO, TED


@pytest.fixture
def client():
    flask_app = studio_app.create_app(start_worker=False)
    flask_app.config["TESTING"] = True
    return flask_app.test_client()


def upload(client, path, kind="leader", name="shot.png"):
    data = {"screenshot": (io.BytesIO(path.read_bytes()), name), "kind": kind}
    r = client.post("/projects", data=data, content_type="multipart/form-data")
    assert r.status_code == 302
    return int(r.headers["Location"].rstrip("/").split("/")[-1])


def run_all_jobs():
    while worker.run_next():
        pass


@pytest.mark.slow
def test_upload_to_video(client, fast_voice):
    pid = upload(client, KEIKO)
    page = client.get(f"/projects/{pid}").get_data(as_text=True)
    assert "Making the video" in page                       # busy page while the job waits
    assert client.get(f"/projects/{pid}/status").get_json()["busy"] is True

    run_all_jobs()

    st = client.get(f"/projects/{pid}/status").get_json()
    assert st == {"status": "done", "busy": False, "message": None, "error": None}
    page = client.get(f"/projects/{pid}").get_data(as_text=True)
    assert "Keiko&#39;s team" in page and "<video" in page and "Download MP4" in page
    v = db.q("SELECT * FROM videos WHERE project_id=?", (pid,), one=True)
    assert v["filename"] == "Suggestions for a Team Leader - Keiko v1.mp4" and v["duration"] > 15
    r = client.get(f"/projects/{pid}/videos/{v['id']}?download=1")
    assert r.status_code == 200 and r.mimetype == "video/mp4"
    assert "attachment" in r.headers["Content-Disposition"]
    assert "Keiko&#39;s team" in client.get("/").get_data(as_text=True)   # shows in the library


@pytest.mark.slow
def test_team_overview(client, fast_voice):
    pid = upload(client, TED, kind="team")
    run_all_jobs()
    v = db.q("SELECT * FROM videos WHERE project_id=?", (pid,), one=True)
    assert v["filename"] == "Team Profile - A Brief Overview v1.mp4"


def test_unreadable_screenshot_shows_why(client):
    pid = upload(client, io_png())
    run_all_jobs()
    page = client.get(f"/projects/{pid}").get_data(as_text=True)
    assert "couldn't be made into a video" in page
    assert "demo mode" in page and "Try this one again" in page
    assert client.get(f"/projects/{pid}/status").get_json()["status"] == "failed"


def test_leader_video_needs_a_highlighted_person(client, monkeypatch):
    from studio.pipeline import extract
    team = extract.extract(TED) | {"leader": ""}
    monkeypatch.setattr(extract, "extract", lambda path: team)
    pid = upload(client, TED)
    run_all_jobs()
    assert "No one is highlighted" in client.get(f"/projects/{pid}").get_data(as_text=True)


@pytest.mark.slow
def test_new_version_after_changing_the_script(client, fast_voice):
    pid = upload(client, KEIKO)
    run_all_jobs()
    s = db.read_json(pid, "script.json")
    form = {"title": "My own title", "show_title": "1", "action": "render", "hold": "1"}
    for k, f in enumerate(s["frames"]):
        form[f"f{k}-id"] = f["id"]
    for k, u in enumerate(s["units"]):
        form[f"u{k}-text"] = u["text"] if k else "A new first paragraph."
        form[f"u{k}-show"] = u["show"]
    assert client.post(f"/projects/{pid}/script", data=form).status_code == 302
    run_all_jobs()
    versions = db.q("SELECT filename FROM videos WHERE project_id=? ORDER BY version", (pid,))
    assert [v["filename"] for v in versions][-1] == "My own title v2.mp4"
    assert db.read_json(pid, "script.json")["units"][0]["text"] == "A new first paragraph."


def test_settings_page_explains_demo_mode(client):
    page = client.get("/settings").get_data(as_text=True)
    assert "How to leave demo mode" in page and "ANTHROPIC_API_KEY" in page


def test_delete_project(client):
    pid = upload(client, KEIKO)
    client.post(f"/projects/{pid}/delete")
    assert client.get(f"/projects/{pid}").status_code == 404
    assert not db.q("SELECT 1 FROM videos WHERE project_id=?", (pid,))


def io_png():
    """A screenshot the demo doesn't know."""
    import pathlib, tempfile
    from PIL import Image
    p = pathlib.Path(tempfile.mkdtemp()) / "unknown.png"
    Image.new("RGB", (400, 300), "white").save(p)
    return p
