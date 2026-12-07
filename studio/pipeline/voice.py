"""Step 3: narration. Each script unit is voiced separately with ElevenLabs, then the clips are joined with
pauses, so every frame switch lands exactly between paragraphs (no guessing from silences).

Outputs in the project folder: narration.mp3, cues.json (for build_video.py) and captions.srt.
Demo mode (no ElevenLabs key): silent clips timed at a normal speaking pace, so the video and its captions
show the real timing.
"""
import base64
import importlib.util
import json
import re
import subprocess

import requests

from .. import config

def _run(args):
    r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg failed: " + " | ".join((r.stderr or "").strip().splitlines()[-4:]))
    return r


RATE = 44100
PAUSE = 0.75          # between paragraphs
SECTION_PAUSE = 1.1   # before a paragraph that changes the visual
WORDS_PER_SEC = 2.6   # demo-mode speaking pace (about 155 words a minute)


def _dur(path):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                 str(path)], capture_output=True, text=True, check=True).stdout)


def _silence(path, secs):
    _run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"anullsrc=r={RATE}:cl=mono",
                    "-t", f"{secs:.3f}", "-c:a", "pcm_s16le", str(path)])


def _to_wav(src, dst):
    _run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(src), "-ar", str(RATE), "-ac", "1",
                    "-c:a", "pcm_s16le", str(dst)])


def _elevenlabs(text, prev_text, next_text, voice_id):
    r = requests.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/with-timestamps",
        params={"output_format": "mp3_44100_128"},
        headers={"xi-api-key": config.ELEVENLABS_API_KEY, "Content-Type": "application/json"},
        json={"text": text, "model_id": config.ELEVENLABS_MODEL,
              "previous_text": prev_text or None, "next_text": next_text or None},
        timeout=180)
    if r.status_code != 200:
        raise RuntimeError(f"ElevenLabs error {r.status_code}: {r.text[:300]}")
    j = r.json()
    return base64.b64decode(j["audio_base64"]), j.get("alignment")


def _sentences(text):
    return [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s]


def _caption_spans(text, start, dur, alignment):
    """Split one unit into sentence captions. Uses ElevenLabs character timings when we have them."""
    sents = _sentences(text)
    spans, pos = [], 0
    if alignment and alignment.get("characters"):
        chars = alignment["characters"]; st = alignment["character_start_times_seconds"]
        en = alignment["character_end_times_seconds"]; joined = "".join(chars)
        for s in sents:
            i = joined.find(s[:12], pos)
            if i < 0:
                spans = []; break
            j = min(i + len(s) - 1, len(en) - 1)
            spans.append((start + st[i], start + en[j], s)); pos = j + 1
        if spans:
            return spans
    total = sum(len(s) for s in sents) or 1
    t = start
    for s in sents:
        d = dur * len(s) / total
        spans.append((t, t + d, s)); t += d
    return spans


def _srt_time(t):
    ms = int(round(t * 1000)); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(path, spans):
    out = []
    for k, (a, b, s) in enumerate(spans, 1):
        out.append(f"{k}\n{_srt_time(a)} --> {_srt_time(b)}\n{s}\n")
    path.write_text("\n".join(out))


def narrate(pdir, script, voice_id=None, progress=lambda msg: None):
    units = script["units"]
    work = pdir / "voice"; work.mkdir(exist_ok=True)
    for old in work.glob("*"):
        old.unlink()
    mock = config.MOCK_VOICE
    parts, t, cues, spans, cur = [], 0.0, [], [], None
    for i, u in enumerate(units):
        progress(f"Voicing paragraph {i + 1} of {len(units)}" + (" (demo voice)" if mock else ""))
        if i > 0:
            gap = SECTION_PAUSE if u.get("show") and u["show"] != cur else PAUSE
            g = work / f"{i:03d}_gap.wav"; _silence(g, gap); parts.append(g)
            gap_start = t; t += gap
        clip = work / f"{i:03d}.wav"
        alignment = None
        if mock:
            _silence(clip, max(1.2, len(u["text"].split()) / WORDS_PER_SEC))
        else:
            audio, alignment = _elevenlabs(u["text"], units[i - 1]["text"] if i else "",
                                           units[i + 1]["text"] if i + 1 < len(units) else "",
                                           voice_id or config.ELEVENLABS_VOICE_ID)
            mp3 = work / f"{i:03d}.mp3"; mp3.write_bytes(audio); _to_wav(mp3, clip)
        d = _dur(clip); parts.append(clip)
        if u.get("show") and u["show"] != cur:
            cur = u["show"]
            cues.append({"image": cur, "start": 0.0 if not cues else round((gap_start + t) / 2, 2)})
        spans += _caption_spans(u["text"], t, d, alignment)
        t += d
    lst = work / "list.txt"
    lst.write_text("".join(f"file '{p.name}'\n" for p in parts))
    out = pdir / "narration.mp3"
    _run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-c:a", "libmp3lame", "-q:a", "2", str(out)])
    total = _dur(out)
    (pdir / "cues.json").write_text(json.dumps({"audio_duration": total, "speech_end": t, "cues": cues}, indent=1))
    write_srt(pdir / "captions.srt", spans)
    return {"duration": total, "mock": mock}


def align_uploaded(pdir, script, mp3_path):
    """A narration MP3 recorded elsewhere: find each paragraph from the pauses (the skill's align_audio.py)."""
    spec = importlib.util.spec_from_file_location("align_audio", config.ROOT / "studio" / "engine" / "align_audio.py")
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    res, total, tail = mod.align(str(mp3_path), script["units"])
    cues, cur, spans, report = [], None, [], []
    for u in res:
        if u.get("show") and u["show"] != cur:
            cur = u["show"]; cues.append({"image": cur, "start": round(u["start"] if cues else 0.0, 2)})
        spans += _caption_spans(u["text"], u["start"], u["end"] - u["start"], None)
        report.append({"start": round(u["start"], 2), "ratio": u["ratio"], "text": u["text"][:70],
                       "check": not 0.65 <= u["ratio"] <= 1.5})
    (pdir / "cues.json").write_text(json.dumps({"audio_duration": total, "speech_end": tail, "cues": cues}, indent=1))
    write_srt(pdir / "captions.srt", spans)
    return {"duration": total, "mock": False, "report": report}
