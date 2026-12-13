"""Background worker: one thread that takes queued jobs from the database and runs them in order.
Jobs survive a restart (anything left 'running' is re-queued at start-up).

'make'   = the whole thing from the screenshot (or typed values): read it, write the script, voice it, render.
'render' = voice and render again from the saved (possibly edited) values and script.
"""
import json
import threading
import time
import traceback

from . import config, db
from .pipeline import country, extract, module, render, script, voice

_wake = threading.Event()


def enqueue(pid, kind, **params):
    jid = db.q("INSERT INTO jobs (project_id, kind, params, created) VALUES (?,?,?,?)",
               (pid, kind, json.dumps(params), time.time()))
    _wake.set()
    return jid


def _msg(jid, text):
    db.q("UPDATE jobs SET message=? WHERE id=?", (text, jid))


def _render(pid, jid, pdir, proj, params):
    team = db.read_json(pid, "values.json")
    if proj["kind"] == "leader" and proj["leader"]:
        team = {**team, "leader": proj["leader"]}
    s = db.read_json(pid, "script.json")
    config.require_keys(voice=not params.get("uploaded_audio"))
    if params.get("uploaded_audio"):
        _msg(jid, "Lining up your recording with the script")
        info = voice.align_uploaded(pdir, s, pdir / "narration.mp3")
        db.write_json(pid, "alignment.json", info["report"])
    else:
        info = voice.narrate(pdir, s, params.get("voice_id"), progress=lambda m: _msg(jid, m))
    _msg(jid, "Drawing the chart")
    render.frames(pdir, team, s, proj["kind"])
    _msg(jid, "Putting the video together")
    version = (db.q("SELECT MAX(version) v FROM videos WHERE project_id=?", (pid,), one=True)["v"] or 0) + 1
    safe = "".join(ch for ch in (s.get("title") or proj["name"]) if ch.isalnum() or ch in " -_").strip()
    fname = f"{safe} v{version}.mp4"
    (pdir / "videos").mkdir(exist_ok=True)
    out = pdir / "videos" / fname
    dur = render.build(pdir, out, s.get("title"), captions=params.get("captions", False), hold=params.get("hold", 1.5))
    module.write(out, s, json.loads((pdir / "timeline.json").read_text()))
    db.q("INSERT INTO videos (project_id, version, filename, duration, mock_voice, created) VALUES (?,?,?,?,?,?)",
         (pid, version, fname, dur, 0, time.time()))


def match_names(typed, names):
    """Names typed on the upload form ("Janet, lisa") -> (names on the chart, names that weren't found)."""
    import re
    found, missing = [], []
    for t in re.split(r"[,;\n]+", typed or ""):
        t = " ".join(t.split()).strip(" .")
        if not t:
            continue
        low = t.lower()
        hit = next((n for n in names if n.lower() == low), None) or next(
            (n for n in names if n.lower().startswith(low) or low.startswith(n.lower())), None)
        if hit and hit not in found:
            found.append(hit)
        elif not hit:
            missing.append(t)
    return found, missing


def run_job(job):
    pid, jid, kind = job["project_id"], job["id"], job["kind"]
    params = json.loads(job["params"] or "{}")
    pdir = db.project_dir(pid)
    proj = db.q("SELECT * FROM projects WHERE id=?", (pid,), one=True)
    db.set_status(pid, "working")

    if kind == "make" and proj["kind"] == "country":
        config.require_keys()
        v = db.read_json(pid, "values.json")
        if not v:   # values come from the screenshot
            _msg(jid, "Reading the screenshot")
            ex = extract.extract_country(pdir / "screenshot.png")
            info = db.read_json(pid, "person.json", {})
            v = country.make_values(ex["you"], ex["country"], ex["country_values"], info.get("person", ""),
                                    info.get("pronoun", "they"), info.get("relation", "manage"), ex["notes"])
            db.write_json(pid, "values.json", v)
        db.q("UPDATE projects SET name=?, leader=? WHERE id=?", (country.title_for(v), v["person"], pid))
        _msg(jid, "Writing the script")
        db.write_json(pid, "script.json", country.write_script(v, db.read_json(pid, "brief.json", {}).get("tasks")))
        _render(pid, jid, pdir, proj, params)

    elif kind == "make":
        config.require_keys()
        _msg(jid, "Reading the screenshot")
        team = extract.extract(pdir / "screenshot.png")
        db.write_json(pid, "values.json", team)
        kind_, leader = proj["kind"], team.get("leader") or None
        if kind_ == "leader" and not leader:
            raise extract.UnreadableScreenshot(
                "No one is highlighted as the leader on this chart, so it isn't clear who the video is for. "
                "Upload a screenshot taken from the leader's own profile, or choose \"Team overview\".")
        name = f"{leader}'s team" if leader else "Team overview"
        db.q("UPDATE projects SET leader=?, name=? WHERE id=?", (leader if kind_ == "leader" else None, name, pid))
        proj = db.q("SELECT * FROM projects WHERE id=?", (pid,), one=True)
        brief = db.read_json(pid, "brief.json", {})
        if brief.get("focus_typed"):   # names typed on the upload form -> people on the chart
            brief["focus"], brief["focus_missing"] = match_names(brief["focus_typed"],
                                                                 [p["name"] for p in team["people"]])
            db.write_json(pid, "brief.json", brief)
        _msg(jid, "Writing the script")
        s = script.write_script(team, kind_, leader, brief.get("tasks"), brief.get("focus"))
        db.write_json(pid, "script.json", s)
        _render(pid, jid, pdir, proj, params)

    elif kind == "rescript":  # edited values: write a new script, then render
        team = db.read_json(pid, "values.json")
        _msg(jid, "Writing the script")
        if proj["kind"] == "country":
            db.q("UPDATE projects SET name=?, leader=? WHERE id=?", (country.title_for(team), team["person"], pid))
            db.write_json(pid, "script.json", country.write_script(team, db.read_json(pid, "brief.json", {}).get("tasks")))
        else:
            brief = db.read_json(pid, "brief.json", {})
            db.write_json(pid, "script.json", script.write_script(team, proj["kind"], proj["leader"],
                                                                 brief.get("tasks"), brief.get("focus")))
        _render(pid, jid, pdir, proj, params)

    elif kind == "render":
        _render(pid, jid, pdir, proj, params)

    db.set_status(pid, "done")


def run_next():
    """Run the oldest queued job, if any. Returns True if a job ran (whether it worked or not)."""
    job = db.q("SELECT * FROM jobs WHERE status='queued' ORDER BY id LIMIT 1", one=True)
    if not job:
        return False
    db.q("UPDATE jobs SET status='running' WHERE id=?", (job["id"],))
    try:
        run_job(job)
        db.q("UPDATE jobs SET status='done', message=NULL, finished=? WHERE id=?", (time.time(), job["id"]))
    except Exception as e:  # keep the worker alive; show the error on the project page
        plain = isinstance(e, (extract.UnreadableScreenshot, config.MissingKey))
        if not plain:
            traceback.print_exc()
        msg = str(e) if plain else f"Something went wrong: {str(e)[:600]}"
        db.q("UPDATE jobs SET status='failed', message=?, finished=? WHERE id=?", (msg, time.time(), job["id"]))
        has_video = db.q("SELECT 1 FROM videos WHERE project_id=?", (job["project_id"],), one=True)
        db.set_status(job["project_id"], "done" if has_video else "failed", error=msg)
    return True


def loop():
    while True:
        if not run_next():
            _wake.wait(2); _wake.clear()


def start():
    db.q("UPDATE jobs SET status='queued' WHERE status='running'")
    threading.Thread(target=loop, daemon=True, name="studio-worker").start()
