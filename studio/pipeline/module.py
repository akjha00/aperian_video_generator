"""The module player: every video can be watched as a module that pauses at the end of each main section with a
Continue button, with section marks on the play bar. The full MP4 stays available to download as it is.

For each video version we keep <video>.module.json: {"sections": [[start, name], ...], "pauses": [t, ...]}.
"""
import json
import subprocess
import zipfile

from .script import sections as script_sections


def chapters(script, timeline):
    """Section starts and Continue points (in seconds) from the script and when each paragraph was spoken."""
    units = script["units"]
    if len(timeline) != len(units):
        return {"sections": [[0, "Start"]], "pauses": []}
    # stop in the middle of the quiet after the paragraph, well clear of its last sound
    pause_after = {}
    for i, u in enumerate(units):
        if u.get("pause"):
            end = timeline[i]["end"]
            nxt = timeline[i + 1]["start"] if i + 1 < len(timeline) else end + 1.0
            pause_after[i] = round(max(end + 0.3, (end + nxt) / 2), 2)
    secs = []
    for name, idx in script_sections(units):
        start = 0.0 if not secs else max(0.0, timeline[idx[0]]["start"] - 0.4)
        if idx[0] - 1 in pause_after:   # a section starts just after its Continue point, never before it
            start = max(start, pause_after[idx[0] - 1] + 0.05)
        secs.append([round(start, 2), name])
    pauses = sorted(pause_after.values())
    return {"sections": secs, "pauses": pauses}


def write(video_path, script, timeline):
    data = chapters(script, timeline)
    video_path.with_suffix(".module.json").write_text(json.dumps(data))
    return data


def read(video_path):
    p = video_path.with_suffix(".module.json")
    return json.loads(p.read_text()) if p.exists() else {"sections": [[0, "Start"]], "pauses": []}


def poster(video_path, out):
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", "0.5", "-i", str(video_path), "-frames:v", "1",
                    "-q:v", "3", str(out)], check=True)
    return out


def package(video_path, title, render_page, out_zip):
    """A zip that works on its own (any web server or LMS): index.html, the MP4 and a poster image."""
    folder = video_path.stem.replace(" ", "-")
    jpg = video_path.with_suffix(".poster.jpg")
    if not jpg.exists():
        poster(video_path, jpg)
    html = render_page(src=video_path.name, poster="poster.jpg", title=title, data=read(video_path), standalone=True)
    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(f"{folder}/index.html", html)
        z.write(jpg, f"{folder}/poster.jpg")
        z.write(video_path, f"{folder}/{video_path.name}", compress_type=zipfile.ZIP_STORED)
    return out_zip
