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


def _speech_with_pauses(tmp_path, texts, secs_per_char=0.05, pause=0.4):
    """Noise for each paragraph, real silence between them, and character timings to match."""
    import subprocess
    parts, chars, st, en, t = [], [], [], [], 0.0
    for k, text in enumerate(texts):
        if k:
            for ch in "\n\n":
                chars.append(ch); st.append(t); en.append(t + pause / 2); t += pause / 2
            parts.append(("sil", pause))
        for ch in text:
            chars.append(ch); st.append(t); en.append(t + secs_per_char); t += secs_per_char
        parts.append(("tone", len(text) * secs_per_char))
    files = []
    for n, (kind, d) in enumerate(parts):
        f = tmp_path / f"p{n}.wav"
        src = f"anoisesrc=d={d}:a=0.3" if kind == "tone" else f"anullsrc=r=44100:cl=mono"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", src, "-t", f"{d:.3f}", "-ar", "44100",
                        "-ac", "1", str(f)], check=True)
        files.append(f.name)
    (tmp_path / "l.txt").write_text("".join(f"file '{x}'\n" for x in files))
    out = tmp_path / f"joined{len(texts)}.mp3"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(tmp_path / "l.txt"),
                    "-c:a", "libmp3lame", str(out)], check=True)
    return out.read_bytes(), {"characters": chars, "character_start_times_seconds": st, "character_end_times_seconds": en}


def test_each_section_is_voiced_in_one_go_and_cut_in_its_pauses(monkeypatch, tmp_path):
    script = {"title": "T", "frames": SCRIPT["frames"],
              "units": [dict(SCRIPT["units"][0], section="Intro"), SCRIPT["units"][1],
                        dict(SCRIPT["units"][2], section="Risk")]}
    calls = []

    def fake_tts(text, prev, nxt, voice_id):
        calls.append(text)
        return _speech_with_pauses(tmp_path, text.split("\n\n"))

    monkeypatch.setattr(voice, "_elevenlabs", fake_tts)
    pdir = db.project_dir(2)
    voice.narrate(pdir, script, voice_id="v")
    assert len(calls) == 2 and calls[0].count("\n\n") == 1 and "\n" not in calls[1]   # one request per section
    tl = json.loads((pdir / "timeline.json").read_text())
    lens = [len(u["text"]) * 0.05 for u in script["units"]]
    for k in range(3):
        assert tl[k]["end"] - tl[k]["start"] == pytest.approx(lens[k], abs=0.06)
    assert tl[1]["start"] - tl[0]["end"] == pytest.approx(voice.PAUSE, abs=0.08)
    assert tl[2]["start"] - tl[1]["end"] == pytest.approx(voice.SECTION_PAUSE, abs=0.08)
    cues = json.loads((pdir / "cues.json").read_text())["cues"]
    assert tl[1]["end"] < cues[1]["start"] < tl[2]["start"]
    # every paragraph keeps its last sound: there is speech right up to each paragraph's end, then quiet
    import subprocess, array
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(pdir / "narration.mp3"), "-f", "s16le", "-ac", "1",
                          "-ar", "44100", "pipe:1"], capture_output=True, check=True).stdout
    pcm = array.array("h"); pcm.frombytes(raw[:len(raw) // 2 * 2])
    level = lambda a, b: max(abs(x) for x in pcm[int(a * 44100):int(b * 44100)])
    for seg in tl:
        assert level(seg["end"] - 0.1, seg["end"] - 0.02) > 2000
    for seg in tl[:-1]:
        assert level(seg["end"] + 0.1, seg["end"] + 0.18) < 300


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


def _sent(monkeypatch, prev=""):
    """What the app would send to ElevenLabs with the current Settings."""
    sent = {}

    class Resp:
        status_code = 200
        def json(self):
            return {"audio_base64": "", "alignment": None}

    monkeypatch.setattr(requests, "post", lambda url, **kw: sent.update(kw["json"]) or Resp())
    REAL_ELEVENLABS("Hello.", prev, "", "v")
    return sent


def test_default_is_v4_with_the_voices_own_settings(monkeypatch):
    sent = _sent(monkeypatch)
    assert sent["model_id"] == "eleven_v4"
    assert "voice_settings" not in sent    # ElevenLabs then uses the ones saved with the voice


def test_custom_settings_send_only_what_the_model_has(monkeypatch):
    mine = {"custom": True, "stability": "35", "similarity": 80, "style": 10, "speed": 0.95, "boost": True}
    config.set_voice_prefs({**mine, "model": "eleven_v4"})
    assert _sent(monkeypatch)["voice_settings"] == {"stability": 0.35, "similarity_boost": 0.8}
    config.set_voice_prefs({**mine, "model": "eleven_multilingual_v2"})
    sent = _sent(monkeypatch)
    assert sent["model_id"] == "eleven_multilingual_v2"
    assert sent["voice_settings"] == {"stability": 0.35, "similarity_boost": 0.8, "style": 0.1, "speed": 0.95,
                                      "use_speaker_boost": True}


def test_context_fits_the_model(monkeypatch):
    prev = "word " * 60 + "the end."
    short = _sent(monkeypatch, prev)["previous_text"]
    assert len(short) <= 100 and prev.endswith(short) and short.startswith("word ")
    config.set_voice_prefs({"model": "eleven_multilingual_v2"})
    assert _sent(monkeypatch, prev)["previous_text"] == prev


def test_model_error_points_to_settings(monkeypatch):
    class Resp:
        status_code = 403; text = "model not available on your plan"
    monkeypatch.setattr(requests, "post", lambda url, **kw: Resp())
    with pytest.raises(RuntimeError, match="another voice model in Settings"):
        REAL_ELEVENLABS("Hi.", "", "", "v")
