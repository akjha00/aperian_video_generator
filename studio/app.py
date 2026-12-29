"""Team Video Studio: a small web app that turns a team profile screenshot into a narrated video."""
import datetime
import hashlib
import hmac
import importlib.util
import re
import shutil
import time

from flask import Flask, abort, flash, jsonify, redirect, render_template, request, send_file, session, url_for

from . import config, db, worker
from .pipeline import module, render

app = Flask(__name__)
if config.HOSTED:   # behind Render's proxy: trust its https and client-address headers
    from werkzeug.middleware.proxy_fix import ProxyFix
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
app.secret_key = config.SECRET_KEY
app.config["MAX_CONTENT_LENGTH"] = 60 * 1024 * 1024
app.config["PERMANENT_SESSION_LIFETIME"] = datetime.timedelta(days=30)
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = config.HOSTED   # Render serves the app over https

STEPS = [("done", "Video"), ("values", "Values"), ("script", "Script")]
BUSY = {"working": "Making the video"}

_tf = None
_cf = None


def country_frames():
    global _cf
    if _cf is None:
        spec = importlib.util.spec_from_file_location("country_frames", config.ROOT / "studio" / "engine" / "country_frames.py")
        _cf = importlib.util.module_from_spec(spec); spec.loader.exec_module(_cf)
    return _cf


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
    return {"missing_keys": config.missing_keys(), "DIMS": config.DIMS, "STEPS": STEPS, "BUSY": BUSY,
            "ai_name": config.ai_name(), "TOPICS": config.ADVICE_TOPICS, "HOSTED": config.HOSTED,
            "keys_place": config.keys_place(), "where_keys_go": config.where_keys_go,
            "signed_in": bool(config.PASSWORD) and session.get("ok") == _pw_tag()}


# ------------------------------------------------------------------ sign-in

def _pw_tag():
    """Changes when the password changes, so changing STUDIO_PASSWORD signs everyone out."""
    return hmac.new(config.SECRET_KEY.encode(), config.PASSWORD.encode(), hashlib.sha256).hexdigest()[:16]


OPEN = {"login", "healthz", "static"}


@app.before_request
def require_sign_in():
    if request.endpoint in OPEN:
        return None
    if not config.PASSWORD:
        if config.HOSTED:   # never run open on the internet
            return render_template("login.html", no_password=True), 503
        return None
    if session.get("ok") == _pw_tag():
        return None
    if request.method == "GET" and not request.path.endswith("/status"):
        return redirect(url_for("login", next=request.full_path.rstrip("?")))
    abort(401)


@app.route("/login", methods=["GET", "POST"])
def login():
    if not config.PASSWORD:
        if config.HOSTED:
            return render_template("login.html", no_password=True), 503
        return redirect(url_for("index"))
    wrong = False
    if request.method == "POST":
        if hmac.compare_digest(request.form.get("password", "").encode(), config.PASSWORD.encode()):
            session.clear(); session.permanent = True; session["ok"] = _pw_tag()
            nxt = request.args.get("next", "")
            return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else url_for("index"))
        time.sleep(1.5)   # slows down guessing
        wrong = True
    return render_template("login.html", wrong=wrong), (401 if wrong else 200)


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.get("/healthz")
def healthz():
    return "ok"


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

def _library(country):
    op = "=" if country else "!="
    projects = db.q(f"SELECT * FROM projects WHERE kind {op} 'country' ORDER BY updated DESC")
    videos = {}
    for v in db.q("SELECT * FROM videos ORDER BY version DESC"):
        videos.setdefault(v["project_id"], v)
    return projects, videos


@app.get("/")
def index():
    projects, videos = _library(False)
    return render_template("index.html", projects=projects, videos=videos, tab="team")


@app.get("/country")
def country_index():
    projects, videos = _library(True)
    return render_template("country.html", projects=projects, videos=videos, tab="country")


def _keys_ok(back):
    if config.missing_keys():
        flash("Add your keys first: " + " and ".join(config.missing_keys()) + f" missing from {config.keys_place()}. "
              + config.where_keys_go())
        return False
    return True


@app.post("/country")
def create_country():
    if not _keys_ok("country_index"):
        return redirect(url_for("country_index"))
    from .pipeline import country
    f = request.files.get("screenshot")
    form = request.form
    person = form.get("person", "").strip()
    if not person:
        flash("Add the name of the person you work with."); return redirect(url_for("country_index"))
    info = {"person": person, "pronoun": form.get("pronoun", "they"), "relation": "manage"}
    tasks = country.chosen_tasks(form.getlist("tasks"))
    typed = None
    if not (f and f.filename):
        try:
            you = [max(0, min(100, int(form[f"you{r}"]))) for r in range(5)]
            them = [max(0, min(100, int(form[f"c{r}"]))) for r in range(5)]
        except (KeyError, ValueError):
            flash("Upload a screenshot of your profile next to the country profile, or type all ten placements.")
            return redirect(url_for("country_index"))
        if not form.get("country", "").strip():
            flash("Type the country's name."); return redirect(url_for("country_index"))
        typed = country.make_values(you, form["country"].strip(), them, person, info["pronoun"], info["relation"])
    now = time.time()
    pid = db.q("INSERT INTO projects (name, kind, leader, status, created, updated) VALUES (?,?,?,?,?,?)",
               (f"Working with {person}", "country", person, "working", now, now))
    if typed:
        db.write_json(pid, "values.json", typed)
    else:
        f.save(db.project_dir(pid) / "screenshot.png")
    db.write_json(pid, "person.json", info)
    db.write_json(pid, "brief.json", {"tasks": tasks})
    worker.enqueue(pid, "make")
    return redirect(url_for("project", pid=pid))


@app.post("/projects")
def create():
    if not _keys_ok("index"):
        return redirect(url_for("index"))
    f = request.files.get("screenshot")
    if not f or not f.filename:
        flash("Choose a screenshot to upload."); return redirect(url_for("index"))
    kind = "team" if request.form.get("kind") == "team" else "leader"
    now = time.time()
    pid = db.q("INSERT INTO projects (name, kind, leader, status, created, updated) VALUES (?,?,?,?,?,?)",
               ("New video", kind, None, "working", now, now))
    f.save(db.project_dir(pid) / "screenshot.png")
    from .pipeline import teamlead
    focus = " ".join(request.form.get("focus", "").split())[:300]
    db.write_json(pid, "brief.json", {"tasks": config.pick_topics(request.form.getlist("tasks"), teamlead.MAX_TASKS),
                                      "focus_typed": focus})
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


# ------------------------------------------------------------------ settings

@app.get("/settings")
def settings():
    keys = {name: config.has_key(name) for name in ("ANTHROPIC_API_KEY", "GEMINI_API_KEY", "ELEVENLABS_API_KEY")}
    return render_template("settings.html", provider=config.ai_provider(), keys=keys, tab="settings",
                           models={"claude": config.CLAUDE_MODEL, "gemini": config.GEMINI_MODEL},
                           voice=config.voice_prefs(), voice_models=config.voice_models())


@app.post("/settings")
def save_settings():
    choice = request.form.get("ai", "")
    if choice in config.PROVIDERS:
        config.set_ai_provider(choice)
        flash(f"Videos will now be written with {config.PROVIDERS[choice]}.")
    return redirect(url_for("settings"))


@app.post("/settings/voice")
def save_voice_settings():
    form = request.form
    config.set_voice_prefs({**{k: form[k] for k in config.VOICE_CONTROLS if k in form}, "model": form.get("model"),
                            "custom": form.get("source") == "custom", "boost": bool(form.get("boost"))})
    flash("Narration settings saved. They apply to videos made from now on.")
    return redirect(url_for("settings"))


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
    has_shot = (db.project_dir(pid) / "screenshot.png").exists()
    return render_template("project.html", p=p, values=values, script=script, videos=videos, job=job,
                           brief=db.read_json(pid, "brief.json", {}),
                           view=view, words=words, alignment=alignment, has_shot=has_shot,
                           tab="country" if p["kind"] == "country" else "team")


@app.get("/projects/<int:pid>/status")
def status(pid):
    p = get_project(pid)
    job = db.q("SELECT * FROM jobs WHERE project_id=? ORDER BY id DESC LIMIT 1", (pid,), one=True)
    return jsonify(status=p["status"], busy=p["status"] in BUSY, message=job["message"] if job else None,
                   error=p["error"])


@app.get("/projects/<int:pid>/screenshot")
def screenshot(pid):
    get_project(pid)
    path = db.project_dir(pid) / "screenshot.png"
    if not path.exists():
        abort(404)
    return send_file(path)


@app.get("/projects/<int:pid>/thumb")
def thumb(pid):
    get_project(pid)
    d = db.project_dir(pid)
    for path in (d / "frames" / "01_full.png", d / "screenshot.png"):
        if path.exists():
            return send_file(path, max_age=0)
    abort(404)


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


def _save_country_values(pid, p):
    from .pipeline import country
    form = request.form
    old = db.read_json(pid, "values.json", {})

    def num(k, default):
        try: return max(0, min(100, int(float(form.get(k, default)))))
        except ValueError: return default
    you = [num(f"you{r}", old["people"][0]["values"][r]) for r in range(5)]
    them = [num(f"c{r}", old["people"][1]["values"][r]) for r in range(5)]
    v = country.make_values(you, form.get("country", old.get("country", "")).strip() or old.get("country", ""), them,
                            form.get("person", old.get("person", "")), form.get("pronoun", old.get("pronoun", "they")),
                            "manage", old.get("notes", ""))
    db.write_json(pid, "values.json", v)
    if form.get("topics_sent"):
        db.write_json(pid, "brief.json", {**db.read_json(pid, "brief.json", {}),
                                          "tasks": country.chosen_tasks(form.getlist("tasks"))})
    db.q("UPDATE projects SET name=?, leader=?, updated=? WHERE id=?", (country.title_for(v), v["person"], time.time(), pid))
    if form.get("action") == "script":
        db.set_status(pid, "working"); worker.enqueue(pid, "rescript")
        return redirect(url_for("project", pid=pid))
    flash("Values saved."); return redirect(url_for("project", pid=pid, step="values"))


@app.post("/projects/<int:pid>/values")
def save_values(pid):
    p = get_project(pid)
    if p["kind"] == "country":
        return _save_country_values(pid, p)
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
    if request.form.get("topics_sent"):
        from .pipeline import teamlead
        names = [x["name"] for x in people]
        db.write_json(pid, "brief.json", {
            "tasks": config.pick_topics(request.form.getlist("tasks"), teamlead.MAX_TASKS),
            "focus": [n for n in names if n in request.form.getlist("focus")]})
    if request.form.get("action") == "script":
        db.set_status(pid, "working"); worker.enqueue(pid, "rescript")
        return redirect(url_for("project", pid=pid))
    flash("Values saved."); return redirect(url_for("project", pid=pid, step="values"))


def _parse_script(form, names, old=None):
    frames, k = [], 0
    if old and any(f.get("kind") for f in old["frames"]):   # country video: views are fixed, tips are editable
        frames = [dict(f) for f in old["frames"]]
        for f in frames:
            for c, card in enumerate(f.get("cards", [])):
                if f"card{c}-tips" in form:
                    card["tips"] = [t.strip() for t in form[f"card{c}-tips"].splitlines() if t.strip()][:4]
    while f"f{k}-id" in form:
        fid = form[f"f{k}-id"].strip()
        if fid and not form.get(f"f{k}-remove"):
            focus = form.getlist(f"f{k}-focus")
            frames.append({"id": fid, "focus": "all" if (not focus or "__all__" in focus) else focus,
                           "rows": [int(r) for r in form.getlist(f"f{k}-rows") if r.isdigit()]})
        k += 1
    units, k = [], 0
    while f"u{k}-text" in form:
        units.append({"text": form[f"u{k}-text"], "show": form.get(f"u{k}-show", ""),
                      "section": form.get(f"u{k}-section", ""), "pause": bool(form.get(f"u{k}-pause"))})
        k += 1
    from .pipeline.script import normalise
    return normalise({"title": form.get("title", "").strip(), "frames": frames, "units": units}, names)


@app.post("/projects/<int:pid>/script")
def save_script(pid):
    get_project(pid)
    values = db.read_json(pid, "values.json")
    p = get_project(pid)
    s = _parse_script(request.form, [x["name"] for x in values["people"]], db.read_json(pid, "script.json"))
    if any(f.get("kind") for f in s["frames"]):   # individual and team leader videos
        from .pipeline import country
        s = country.timed_changes(s)
    values["show_title"] = bool(request.form.get("show_title"))
    db.write_json(pid, "values.json", values)
    db.write_json(pid, "script.json", s)
    action = request.form.get("action")
    if action == "rewrite":
        db.set_status(pid, "working"); worker.enqueue(pid, "rescript")
        return redirect(url_for("project", pid=pid))
    if action == "render":
        uploading = bool(request.files.get("narration") and request.files["narration"].filename)
        if config.missing_keys(voice=not uploading):
            flash("Add your keys first: " + " and ".join(config.missing_keys(voice=not uploading)) +
                  f" missing from {config.keys_place()}. " + config.where_keys_go())
            return redirect(url_for("project", pid=pid, step="script"))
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
    key = hashlib.sha1(json.dumps([values["people"], focus, fr, title]).encode()).hexdigest()[:16]
    cache = db.project_dir(pid) / "previews"; cache.mkdir(exist_ok=True)
    path = cache / f"{key}.png"
    if not path.exists():
        if fr.get("kind"):
            tmp = cache / f"tmp_{key}"
            country_frames().draw_all(values, {"frames": [fr]}, tmp, render.end_screen())
            im = __import__("PIL.Image", fromlist=["Image"]).open(tmp / f"{fr['id']}.png")
            shutil.rmtree(tmp, ignore_errors=True)
        else:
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


def _video_row(pid, vid):
    get_project(pid)
    v = db.q("SELECT * FROM videos WHERE id=? AND project_id=?", (vid, pid), one=True)
    if not v:
        abort(404)
    return v, db.project_dir(pid) / "videos" / v["filename"]


@app.get("/projects/<int:pid>/videos/<int:vid>/module")
def module_player(pid, vid):
    v, path = _video_row(pid, vid)
    s = db.read_json(pid, "script.json") or {}
    return render_template("module.html", src=url_for("video", pid=pid, vid=vid),
                           download=url_for("video", pid=pid, vid=vid, download=1),
                           poster=url_for("video_poster", pid=pid, vid=vid), title=s.get("title") or v["filename"],
                           data=module.read(path))


@app.get("/projects/<int:pid>/videos/<int:vid>/poster.jpg")
def video_poster(pid, vid):
    v, path = _video_row(pid, vid)
    jpg = path.with_suffix(".poster.jpg")
    if not jpg.exists():
        module.poster(path, jpg)
    return send_file(jpg, mimetype="image/jpeg")


@app.get("/projects/<int:pid>/videos/<int:vid>/module.zip")
def module_zip(pid, vid):
    v, path = _video_row(pid, vid)
    s = db.read_json(pid, "script.json") or {}
    title = s.get("title") or path.stem
    out = path.with_suffix(".module.zip")
    module.package(path, title, lambda **kw: render_template("module.html", **kw), out)
    return send_file(out, as_attachment=True, download_name=f"{path.stem} (module).zip")


def create_app(start_worker=True):
    db.init()
    if start_worker:
        worker.start()
    return app
