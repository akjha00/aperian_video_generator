"""Drawing the chart frames (including on a Mac without fontconfig) and assembling a video."""
import importlib.util
import json
import subprocess

import pytest
from PIL import Image, ImageFont

from studio import config, db
from studio.pipeline import extract, render, script, voice

from conftest import KEIKO, duration

ENGINE = config.ROOT / "studio" / "engine"


def load_team_frames():
    spec = importlib.util.spec_from_file_location("team_frames_under_test", ENGINE / "team_frames.py")
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


_real_run = subprocess.run


def no_fc_match(*args, **kwargs):
    if args and args[0] and args[0][0] == "fc-match":
        raise FileNotFoundError("fc-match")   # what a Mac without fontconfig does
    return _real_run(*args, **kwargs)


def test_fonts_without_fontconfig_use_system_files(monkeypatch, tmp_path):
    tf = load_team_frames()
    real = tmp_path / "Arial Bold.ttf"
    dejavu = [p for p, _ in tf.FONT_FILES["bold"] if p.endswith("DejaVuSans-Bold.ttf")]
    if not dejavu or not __import__("os").path.exists(dejavu[0]):
        pytest.skip("no TrueType font on this machine to stand in for the Mac font")
    real.write_bytes(open(dejavu[0], "rb").read())
    monkeypatch.setattr(subprocess, "run", no_fc_match)
    monkeypatch.setitem(tf.FONT_FILES, "bold", [("/System/Library/Fonts/Missing.ttf", 0), (str(real), 0)])
    f = tf.font("bold", 30)
    assert isinstance(f, ImageFont.FreeTypeFont) and f.path == str(real)


def test_fonts_fall_back_to_pillow_default(monkeypatch):
    tf = load_team_frames()
    monkeypatch.setattr(subprocess, "run", no_fc_match)
    monkeypatch.setattr(tf, "FONT_FILES", {"bold": [], "semi": [], "reg": []})
    f = tf.font("semi", 26)
    assert f is not None
    im = tf.team_frame({"people": [{"name": "Ann", "color": "#E4572E", "values": [1, 2, 3, 4, 5]},
                                   {"name": "Bo", "color": "#508FC8", "values": [90, 80, 70, 60, 50]}]},
                       ["Ann"], [2], "A title")
    assert im.size == (1920, 1080)


def test_mac_font_paths_are_listed():
    tf = load_team_frames()
    paths = [p for p, _ in tf.FONT_FILES["bold"] + tf.FONT_FILES["reg"]]
    assert any(p.startswith("/System/Library/Fonts") for p in paths)


def test_frames_are_drawn_for_every_view():
    team = extract.extract(KEIKO)
    s = script.write_script(team, "leader", "Keiko")
    pdir = db.project_dir(1)
    out = render.frames(pdir, team, s)
    for f in s["frames"]:
        im = Image.open(out / f"{f['id']}.png")
        assert im.size == (1920, 1080)
    spec = json.loads((pdir / "team.json").read_text())
    assert spec["title"] == "Suggestions for a Team Leader - Keiko"


@pytest.mark.slow
def test_end_screen_is_used_when_uploaded(fast_voice):
    assets = config.DATA_DIR / "assets"; assets.mkdir(parents=True)
    Image.new("RGB", (800, 600), "white").save(assets / "descriptions.png")
    team = extract.extract(KEIKO)
    s = script.write_script(team, "leader", "Keiko")
    pdir = db.project_dir(2)
    info = voice.narrate(pdir, s)
    render.frames(pdir, team, s)
    assert (pdir / "frames" / "descriptions.png").exists()
    out = pdir / "v.mp4"
    total = render.build(pdir, out, s["title"], captions=False, hold=1.5)
    assert total == pytest.approx(info["duration"] + 1.5 + 15, abs=0.5)
    assert duration(out) == pytest.approx(total, abs=0.1)


def test_render_errors_include_the_reason(tmp_path):
    with pytest.raises(RuntimeError, match="Drawing failed: .*No such file"):
        render.run(["python3", "-c", "open('/no/such/file')"], "Drawing")
