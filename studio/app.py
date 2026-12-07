"""Team Video Studio: a small web app that turns a team profile screenshot into a narrated video."""
import importlib.util
import re
import shutil
import time

from flask import Flask, abort, flash, jsonify, redirect, render_template, request, send_file, url_for

from . import config, db, worker

app = Flask(__name__)
app.secret_key = config.SECRET_KEY
app.config["MAX_CONTENT_LENGTH"] = 60 * 1024 * 1024

STEPS = [("done", "Video"), ("values", "Values"), ("script", "Script")]
BUSY = {"working": "Making the video"}

_tf = None


def team_frames():
    global _tf
    if _tf is None:
        spec = importlib.util.spec_from_file_location("team_frames", config.ROOT / "studio" / "engine" / "team_frames.py")
        _tf = importlib.util.module_from_spec(spec); spec.loader.exec_module(_tf)
    return _tf


def get_project(pid):
    p = db.q("SELECT * FROM projects WHERE id=?", (pid,), one=True)
    if not p:
        abort(404)
    return p


@app.context_processor
def globals_():
    return {"mock_claude": config.MOCK_CLAUDE, "mock_voice": config.MOCK_VOICE, "DIMS": config.DIMS,
            "STEPS": STEPS, "BUSY": BUSY}


@app.template_filter("ago")
def ago(ts):
    d = time.time() - ts
    if d < 90: return "just now"
    if d < 3600: return f"{int(d // 60)} min ago"
    if d < 86400: return f"{int(d // 3600)} h ago"
    return time.strftime("%d %b %Y", time.localtime(ts))


@app.template_filter("mmss")
def mmss(s):
    return f"{int(s // 60)}:{int(s % 60):02d}" if s else ""


# ------------------------------------------------------------------ library

@app.get("/")
def index():
    projects = db.q("SELECT * FROM projects ORDER BY updated DESC")
    videos = {}
    for v in db.q("SELECT * FROM videos ORDER BY version DESC"):
        videos.setdefault(v["project_id"], v)
    return render_template("index.html", projects=projects, videos=videos)


@app.post("/projects")
def create():
    f = request.files.get("screenshot")
    if not f or not f.filename:
        flash("Choose a screenshot to upload."); return redirect(url_for("index"))
    kind = "team" if request.form.get("kind") == "team" else "leader"
    now = time.time()
    pid = db.q("INSERT INTO projects (name, kind, leader, status, created, updated) VALUES (?,?,?,?,?,?)",
               ("New video", kind, None, "working", now, now))
    f.save(db.project_dir(pid) / "screenshot.png")
    worker.enqueue(pid, "make")
    return redirect(url_for("project", pid=pid))


@app.post("/projects/<int:pid>/retry")
def retry(pid):
    get_project(pid)
    db.set_status(pid, "working"); worker.enqueue(pid, "make")
    return redirect(url_for("project", pid=pid))


@app.post("/projects/<int:pid>/delete")
def delete(pid):
    get_project(pid)
    db.q("DELETE FROM videos WHERE project_id=?", (pid,)); db.q("DELETE FROM jobs WHERE project_id=?", (pid,))
    db.q("DELETE FROM projects WHERE id=?", (pid,))
    shutil.rmtree(db.project_dir(pid), ignore_errors=True)
    flash("Project deleted."); return redirect(url_for("index"))


# ------------------------------------------------------------------ one project

@app.get("/projects/<int:pid>")
def project(pid):
    p = get_project(pid)
    values = db.read_json(pid, "values.json")
    script = db.read_json(pid, "script.json")
    videos = db.q("SELECT * FROM videos WHERE project_id=? ORDER BY version DESC", (pid,))
    job = db.q("SELECT * FROM jobs WHERE project_id=? ORDER BY id DESC LIMIT 1", (pid,), one=True)
    alignment = db.read_json(pid, "alignment.json")
    words = sum(len(u["text"].split()) for u in script["units"]) if script else 0
    view = request.args.get("step") or "done"
    return render_template("project.html", p=p, values=values, script=script, videos=videos, job=job,
                           view=view, words=words, alignment=alignment)


@app.get("/projects/<int:pid>/status")
def status(pid):
    p = get_project(pid)
    job = db.q("SELECT * FROM jobs WHERE project_id=? ORDER BY id DESC LIMIT 1", (pid,), one=True)
    return jsonify(status=p["status"], busy=p["status"] in BUSY, message=job["message"] if job else None,
                   error=p["error"])


@app.get("/projects/<int:pid>/screenshot")
def screenshot(pid):
    get_project(pid)
    return send_file(db.project_dir(pid) / "screenshot.png")


def _parse_people(form):
    people, k = [], 0
    while f"p{k}-name" in form:
        if form.get(f"p{k}-keep") and form[f"p{k}-name"].strip():
            vals = []
            for r in range(5):
                try: vals.append(max(0, min(100, int(float(form.get(f"p{k}-v{r}", 50))))))
                except ValueError: vals.append(50)
            color = form.get(f"p{k}-color", "#888888")
            if not re.fullmatch(r"#[0-9A-Fa-f]{6}", color): color = "#888888"
            people.append({"name": form[f"p{k}-name"].strip(), "color": color.upper(), "values": vals})
        k += 1
    return people


@app.post("/projects/<int:pid>/values")
def save_values(pid):
    p = get_project(pid)
    old = db.read_json(pid, "values.json", {})
    people = _parse_people(request.form)
    if not people:
        flash("Keep at least one person."); return redirect(url_for("project", pid=pid, step="values"))
    db.write_json(pid, "values.json", {**old, "people": people})
    kind = "leader" if request.form.get("kind") == "leader" else "team"
    leader = request.form.get("leader") if kind == "leader" else None
    if kind == "leader" and leader not in [x["name"] for x in people]:
        flash("Pick who the leader is."); return redirect(url_for("project", pid=pid, step="values"))
    db.q("UPDATE projects SET kind=?, leader=?, name=?, updated=? WHERE id=?",
         (kind, leader, request.form.get("name") or p["name"], time.time(), pid))
    if request.form.get("action") == "script":
        db.set_status(pid, "working"); worker.enqueue(pid, "rescript")
        return redirect(url_for("project", pid=pid))
    flash("Values saved."); return redirect(url_for("project", pid=pid, step="values"))


def _parse_script(form, names):
    frames, k = [], 0
    while f"f{k}-id" in form:
        fid = form[f"f{k}-id"].strip()
        if fid and not form.get(f"f{k}-remove"):
            focus = form.getlist(f"f{k}-focus")
            frames.append({"id": fid, "focus": "all" if (not focus or "__all__" in focus) else focus,
                           "rows": [int(r) for r in form.getlist(f"f{k}-rows") if r.isdigit()]})
        k += 1
    units, k = [], 0
    while f"u{k}-text" in form:
        units.append({"text": form[f"u{k}-text"], "show": form.get(f"u{k}-show", "")})
        k += 1
    from .pipeline.script import normalise
    return normalise({"title": form.get("title", "").strip(), "frames": frames, "units": units}, names)


@app.post("/projects/<int:pid>/script")
def save_script(pid):
    get_project(pid)
    values = db.read_json(pid, "values.json")
    s = _parse_script(request.form, [x["name"] for x in values["people"]])
    values["show_title"] = bool(request.form.get("show_title"))
    db.write_json(pid, "values.json", values)
    db.write_json(pid, "script.json", s)
    action = request.form.get("action")
    if action == "rewrite":
        db.set_status(pid, "working"); worker.enqueue(pid, "rescript")
        return redirect(url_for("project", pid=pid))
    if action == "render":
        params = {"voice_id": request.form.get("voice_id", "").strip() or None,
                  "captions": bool(request.form.get("captions")),
                  "hold": float(request.form.get("hold") or 1.5)}
        mp3 = request.files.get("narration")
        if mp3 and mp3.filename:
            mp3.save(db.project_dir(pid) / "narration.mp3"); params["uploaded_audio"] = True
        db.set_status(pid, "working"); worker.enqueue(pid, "render", **params)
        return redirect(url_for("project", pid=pid))
    flash("Script saved."); return redirect(url_for("project", pid=pid, step="script"))


@app.get("/projects/<int:pid>/frames/<fid>.png")
def frame_preview(pid, fid):
    get_project(pid)
    values = db.read_json(pid, "values.json"); s = db.read_json(pid, "script.json")
    fr = next((f for f in s["frames"] if f["id"] == fid), None)
    if not fr:
        abort(404)
    names = [x["name"] for x in values["people"]]
    focus = fr["focus"] if fr["focus"] == "all" else [n for n in fr["focus"] if n in names] or "all"
    title = s.get("title") if values.get("show_title", True) else None
    import hashlib, json
    key = hashlib.sha1(json.dumps([values["people"], focus, fr["rows"], title]).encode()).hexdigest()[:16]
    cache = db.project_dir(pid) / "previews"; cache.mkdir(exist_ok=True)
    path = cache / f"{key}.png"
    if not path.exists():
        im = team_frames().team_frame({"people": values["people"]}, focus, fr["rows"], title)
        im.resize((960, 540)).save(path, "PNG")
    return send_file(path, mimetype="image/png", max_age=0)


@app.get("/projects/<int:pid>/videos/<int:vid>")
def video(pid, vid):
    get_project(pid)
    v = db.q("SELECT * FROM videos WHERE id=? AND project_id=?", (vid, pid), one=True)
    if not v:
        abort(404)
    return send_file(db.project_dir(pid) / "videos" / v["filename"], mimetype="video/mp4",
                     as_attachment=bool(request.args.get("download")), download_name=v["filename"],
                     conditional=True)


# ------------------------------------------------------------------ settings

@app.route("/settings", methods=["GET", "POST"])
def settings():
    assets = config.DATA_DIR / "assets"; assets.mkdir(parents=True, exist_ok=True)
    if request.method == "POST":
        f = request.files.get("descriptions")
        if f and f.filename:
            f.save(assets / "descriptions.png"); flash("End screen saved. New videos will finish on it.")
        if request.form.get("remove"):
            (assets / "descriptions.png").unlink(missing_ok=True); flash("End screen removed.")
        return redirect(url_for("settings"))
    return render_template("settings.html", has_desc=(assets / "descriptions.png").exists(),
                           voice_id=config.ELEVENLABS_VOICE_ID, model=config.CLAUDE_MODEL)


@app.get("/settings/descriptions.png")
def descriptions_png():
    return send_file(config.DATA_DIR / "assets" / "descriptions.png")


def create_app(start_worker=True):
    db.init()
    if start_worker:
        worker.start()
    return app
