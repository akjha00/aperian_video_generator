"""Step 4: draw the chart frames and assemble the MP4 with the skill's team_frames.py and build_video.py."""
import json
import subprocess
import sys

from .. import config, knowledge

ENGINE = config.ROOT / "studio" / "engine"


def run(args, what):
    """Run a command; on failure raise an error that includes the end of its error output."""
    r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode != 0:
        tail = (r.stderr or r.stdout or "").strip().splitlines()[-6:]
        raise RuntimeError(f"{what} failed: " + " | ".join(tail))
    return r


def end_screen():
    desc = config.DATA_DIR / "assets" / "descriptions.png"   # uploaded under Settings
    return desc if desc.exists() else knowledge.END_SCREEN    # the GlobeSmart dimension descriptions


def frames(pdir, team, script, kind="leader"):
    if kind == "country":
        import importlib.util
        spec = importlib.util.spec_from_file_location("country_frames", ENGINE / "country_frames.py")
        mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
        out = pdir / "frames"
        for old in out.glob("*.png") if out.exists() else []:
            old.unlink()
        mod.draw_all(team, script, out, end_screen())
        return out
    spec = {"people": team["people"], "frames": script["frames"]}
    if script.get("title") and team.get("show_title", True):
        spec["title"] = script["title"]
    (pdir / "team.json").write_text(json.dumps(spec, indent=1, ensure_ascii=False))
    args = [sys.executable, str(ENGINE / "team_frames.py"), str(pdir / "team.json"), str(pdir / "frames")]
    desc = end_screen()
    if desc.exists():
        args += ["--descriptions", str(desc)]
    run(args, "Drawing the chart frames")
    return pdir / "frames"


def build(pdir, out_path, title, captions=False, hold=1.5):
    desc = (pdir / "frames" / "descriptions.png").exists()
    tmp = out_path.with_suffix(".tmp.mp4") if captions else out_path
    run([sys.executable, str(ENGINE / "build_video.py"), str(pdir / "cues.json"), str(pdir / "frames"),
                    str(pdir / "narration.mp3"), str(tmp), "--title", title or "", "--after-audio", str(hold),
                    "--end-image", "descriptions" if desc else "", "--end-hold", "15"],
        "Assembling the video")
    if captions:
        srt = str(pdir / "captions.srt").replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
        # shrink the picture a little and put the captions in a band underneath, so they never cover the chart
        style = "FontName=Inter,FontSize=10,PrimaryColour=&H001A1D1F,OutlineColour=&H00EEF3F6,BorderStyle=1,Outline=0,Shadow=0,MarginV=12"
        run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(tmp), "-vf",
                        f"scale=1680:945,pad=1920:1080:120:0:color=0xF6F3EE,subtitles='{srt}':force_style='{style}'", "-c:v", "libx264", "-preset", "medium",
                        "-crf", "20", "-tune", "stillimage", "-c:a", "copy", "-movflags", "+faststart",
                        str(out_path)], "Adding captions")
        tmp.unlink()
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                 str(out_path)], capture_output=True, text=True).stdout)
