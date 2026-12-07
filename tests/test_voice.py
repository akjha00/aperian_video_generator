"""Narration: timing (with a stand-in voice), the ElevenLabs request (faked), and lining up an uploaded recording."""
import base64
import json

import pytest
import requests

from studio import config, db
from studio.pipeline import voice

from conftest import REAL_ELEVENLABS, duration, tone_mp3

SCRIPT = {"title": "T", "frames": [{"id": "01_full", "focus": "all", "rows": []},
                                   {"id": "02_risk", "focus": "all", "rows": [2]}],
          "units": [{"text": "One two three four five six seven eight nine ten.", "show": "01_full"},
                    {"text": "Eleven twelve thirteen. Fourteen fifteen sixteen seventeen.", "show": ""},
                    {"text": "Now the risk row, with a few more words to say here.", "show": "02_risk"}]}


def test_narration_timing_and_timeline():
    pdir = db.project_dir(1)
    info = voice.narrate(pdir, SCRIPT)
    cues = json.loads((pdir / "cues.json").read_text())
    assert [c["image"] for c in cues["cues"]] == ["01_full", "02_risk"]
    assert cues["cues"][0]["start"] == 0.0
    # paragraphs 1 and 2 (stand-in voice: 2.6 words a second), one normal pause, then the switch mid-way through
    # the longer pause
    p1, p2 = 10 / 2.6, 7 / 2.6
    expected = p1 + voice.PAUSE + p2 + voice.SECTION_PAUSE / 2
    assert cues["cues"][1]["start"] == pytest.approx(expected, abs=0.15)
    assert duration(pdir / "narration.mp3") == pytest.approx(info["duration"], abs=0.1)
    timeline = json.loads((pdir / "timeline.json").read_text())
    assert len(timeline) == 3 and timeline[0]["start"] == 0 and timeline[1]["start"] > timeline[0]["end"]
    srt = (pdir / "captions.srt").read_text()
    assert srt.startswith("1\n00:00:00,000 --> ") and "Fourteen fifteen" in srt
    assert srt.count(" --> ") == 4   # one caption per sentence


def test_narration_needs_the_elevenlabs_key(monkeypatch):
    monkeypatch.setattr(config, "ELEVENLABS_API_KEY", "")
    with pytest.raises(config.MissingKey, match="ELEVENLABS_API_KEY"):
        voice.narrate(db.project_dir(1), SCRIPT)


def test_elevenlabs_request_is_well_formed(monkeypatch, tmp_path):
    sent = {}
    audio = tone_mp3(tmp_path / "a.mp3", 0.5).read_bytes()

    class Resp:
        status_code = 200
        def json(self):
            return {"audio_base64": base64.b64encode(audio).decode(), "alignment": None}

    def fake_post(url, **kw):
        sent.update(url=url, **kw); return Resp()

    monkeypatch.setattr(requests, "post", fake_post)
    monkeypatch.setattr(voice, "_elevenlabs", REAL_ELEVENLABS)
    data, _ = voice._elevenlabs("Hello there.", "Before.", "", "voice123")
    assert data == audio
    assert sent["url"].endswith("/v1/text-to-speech/voice123/with-timestamps")
    assert sent["headers"]["xi-api-key"] == config.ELEVENLABS_API_KEY
    assert sent["json"]["text"] == "Hello there." and sent["json"]["previous_text"] == "Before."
    assert sent["json"]["next_text"] is None


def test_elevenlabs_error_is_reported(monkeypatch):
    class Resp:
        status_code = 401; text = "invalid api key"
    monkeypatch.setattr(requests, "post", lambda url, **kw: Resp())
    monkeypatch.setattr(voice, "_elevenlabs", REAL_ELEVENLABS)
    with pytest.raises(RuntimeError, match="ElevenLabs error 401: invalid api key"):
        voice._elevenlabs("Hi.", "", "", "v")


def test_real_voice_path_uses_clip_lengths_and_alignment(monkeypatch, tmp_path):
    lengths = iter([2.0, 1.5, 1.0])

    def fake_tts(text, prev, nxt, voice_id):
        secs = next(lengths)
        chars = list(text)
        step = secs / len(chars)
        align = {"characters": chars, "character_start_times_seconds": [i * step for i in range(len(chars))],
                 "character_end_times_seconds": [(i + 1) * step for i in range(len(chars))]}
        return tone_mp3(tmp_path / f"{secs}.mp3", secs).read_bytes(), align

    monkeypatch.setattr(voice, "_elevenlabs", fake_tts)
    pdir = db.project_dir(2)
    info = voice.narrate(pdir, SCRIPT, voice_id="v")
    cues = json.loads((pdir / "cues.json").read_text())["cues"]
    assert cues[1]["start"] == pytest.approx(2.0 + voice.PAUSE + 1.5 + voice.SECTION_PAUSE / 2, abs=0.1)
    assert info["duration"] == pytest.approx(2.0 + 1.5 + 1.0 + voice.PAUSE + voice.SECTION_PAUSE, abs=0.15)


def test_uploaded_recording_is_lined_up(tmp_path):
    # three bursts of "speech" with pauses, roughly matching the paragraph lengths
    import subprocess
    parts = []
    for i, secs in enumerate([3.8, 2.7, 4.2]):
        tone_mp3(tmp_path / f"s{i}.mp3", secs)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(tmp_path / f"s{i}.mp3"), "-ar", "44100",
                        "-ac", "1", str(tmp_path / f"s{i}.wav")], check=True)
        parts.append(f"s{i}.wav")
        if i < 2:
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
                            "-t", "0.9", str(tmp_path / f"g{i}.wav")], check=True)
            parts.append(f"g{i}.wav")
    (tmp_path / "l.txt").write_text("".join(f"file '{p}'\n" for p in parts))
    pdir = db.project_dir(3)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(tmp_path / "l.txt"),
                    "-c:a", "libmp3lame", str(pdir / "narration.mp3")], check=True)
    info = voice.align_uploaded(pdir, SCRIPT, pdir / "narration.mp3")
    cues = json.loads((pdir / "cues.json").read_text())["cues"]
    assert [c["image"] for c in cues] == ["01_full", "02_risk"]
    assert cues[1]["start"] == pytest.approx(3.8 + 0.9 + 2.7 + 0.45, abs=0.3)
    assert len(info["report"]) == 3
