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
    assert "Keiko&#39;s team" in page and "Module player" in page and "Download full video (MP4)" in page
    v = db.q("SELECT * FROM videos WHERE project_id=?", (pid,), one=True)
    assert v["filename"] == "Keiko leading the team persuading driving innovation and creating a sense of urgency v1.mp4" and v["duration"] > 15
    r = client.get(f"/projects/{pid}/videos/{v['id']}?download=1")
    assert r.status_code == 200 and r.mimetype == "video/mp4"
    assert "attachment" in r.headers["Content-Disposition"]
    assert "Keiko&#39;s team" in client.get("/").get_data(as_text=True)   # shows in the library
    assert "Keiko&#39;s team" not in client.get("/country").get_data(as_text=True)

    # the module player: sections on the play bar and Continue points, and a zip that works on its own
    player = client.get(f"/projects/{pid}/videos/{v['id']}/module").get_data(as_text=True)
    assert "Continue" in player and "const PAUSES = [" in player and "Download the full video" in player
    import json, re, zipfile
    pauses = json.loads(re.search(r"const PAUSES = (\[.*?\]);", player).group(1))
    assert pauses and all(0 < t < v["duration"] for t in pauses)
    r = client.get(f"/projects/{pid}/videos/{v['id']}/module.zip")
    assert r.status_code == 200
    z = zipfile.ZipFile(io.BytesIO(r.data))
    names = sorted(n.split("/", 1)[1] for n in z.namelist())
    assert "index.html" in names and "poster.jpg" in names and any(n.endswith(".mp4") for n in names)
    html = z.read(next(n for n in z.namelist() if n.endswith("index.html"))).decode()
    assert 'src="Keiko leading the team persuading driving innovation and creating a sense of urgency v1.mp4"' in html and "/projects/" not in html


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
    assert "doesn&#39;t look like a GlobeSmart team profile chart" in page and "Try this one again" in page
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


def test_missing_keys_are_explained_and_block_new_videos(client, monkeypatch):
    from studio import config
    monkeypatch.setattr(config, "ELEVENLABS_API_KEY", "")
    page = client.get("/").get_data(as_text=True)
    assert "ELEVENLABS_API_KEY" in page and "make videos yet" in page
    assert "add the key" in page and "Ctrl+C" in page
    r = client.post("/projects", data={"screenshot": (io.BytesIO(TED.read_bytes()), "t.png"), "kind": "leader"},
                    content_type="multipart/form-data")
    assert r.status_code == 302 and not db.q("SELECT 1 FROM projects")
    assert "ELEVENLABS_API_KEY missing" in client.get("/").get_data(as_text=True)


def test_no_demo_mode_anywhere(client):
    for url in ("/", "/country"):
        assert "demo" not in client.get(url).get_data(as_text=True).lower()


def test_tabs_are_team_and_individual_and_there_is_no_settings_page(client):
    page = client.get("/").get_data(as_text=True)
    assert ">Team</a>" in page and ">Individual</a>" in page and "Settings" not in page
    assert client.get("/settings").status_code == 404


def make_country(client, **extra):
    data = {"person": "Antonio", "pronoun": "he", "relation": "manage", **extra}
    r = client.post("/country", data=data, content_type="multipart/form-data")
    assert r.status_code == 302
    return int(r.headers["Location"].rstrip("/").split("/")[-1])


def test_country_needs_a_screenshot_or_values(client):
    r = client.post("/country", data={"person": "Antonio"}, content_type="multipart/form-data")
    assert r.status_code == 302 and not db.q("SELECT 1 FROM projects")
    assert "type all ten placements" in client.get("/country").get_data(as_text=True)


@pytest.mark.slow
def test_country_video_from_a_screenshot(client, fast_voice):
    pid = make_country(client, screenshot=(io.BytesIO(TED.read_bytes()), "me-and-brazil.png"))
    run_all_jobs()
    p = db.q("SELECT * FROM projects WHERE id=?", (pid,), one=True)
    assert p["kind"] == "country" and p["name"] == "Working with Antonio: You and the Brazil Profile"
    v = db.q("SELECT * FROM videos WHERE project_id=?", (pid,), one=True)
    assert v["filename"] == "Working with Antonio You and the Brazil Profile v1.mp4" and v["duration"] > 15
    assert "Working with Antonio" in client.get("/country").get_data(as_text=True)
    assert "Working with Antonio" not in client.get("/").get_data(as_text=True)
    player = client.get(f"/projects/{pid}/videos/{v['id']}/module").get_data(as_text=True)
    assert "Building Trust" in player and "Bridging the gaps" in player
    for step in ("values", "script"):
        assert client.get(f"/projects/{pid}?step={step}").status_code == 200
    s = db.read_json(pid, "script.json")
    fid = next(f["id"] for f in s["frames"] if f.get("kind") == "zoom")
    assert client.get(f"/projects/{pid}/frames/{fid}.png").mimetype == "image/png"

    # change the values and the tips, then make a new version
    form = {"action": "save", "country": "Brazil", "person": "Antonio", "pronoun": "he", "relation": "manage",
            **{f"you{r}": 10 for r in range(5)}, **{f"c{r}": 90 for r in range(5)}}
    client.post(f"/projects/{pid}/values", data=form)
    assert db.read_json(pid, "values.json")["people"][1]["values"] == [90] * 5
    form = {"title": s["title"], "action": "render", "hold": "1", "card0-tips": "First tip\nSecond tip"}
    for k, u in enumerate(s["units"]):
        form.update({f"u{k}-text": u["text"], f"u{k}-show": u["show"], f"u{k}-section": u["section"]})
        if u["pause"]:
            form[f"u{k}-pause"] = "1"
    client.post(f"/projects/{pid}/script", data=form)
    run_all_jobs()
    s2 = db.read_json(pid, "script.json")
    assert next(f for f in s2["frames"] if f.get("kind") == "bridge")["cards"][0]["tips"] == ["First tip", "Second tip"]
    assert db.q("SELECT COUNT(*) n FROM videos WHERE project_id=?", (pid,), one=True)["n"] == 2


def test_country_video_from_typed_values(client, monkeypatch):
    from studio import worker
    monkeypatch.setattr(worker, "_render", lambda *a, **k: None)   # the drawing and video are tested above
    pid = make_country(client, country="Japan", **{f"you{r}": 20 for r in range(5)}, **{f"c{r}": 80 for r in range(5)})
    run_all_jobs()
    v = db.read_json(pid, "values.json")
    assert v["country"] == "Japan" and v["people"][0]["values"] == [20] * 5
    assert db.read_json(pid, "script.json")["title"] == "Working with Antonio: You and the Japan Profile"


def test_delete_project(client):
    pid = upload(client, KEIKO)
    client.post(f"/projects/{pid}/delete")
    assert client.get(f"/projects/{pid}").status_code == 404
    assert not db.q("SELECT 1 FROM videos WHERE project_id=?", (pid,))


def io_png():
    """A screenshot the test stand-in for Claude can't read."""
    import pathlib, tempfile
    from PIL import Image
    p = pathlib.Path(tempfile.mkdtemp()) / "unknown.png"
    Image.new("RGB", (400, 300), "white").save(p)
    return p
