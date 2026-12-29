"""Step 3: narration. Each script unit is voiced separately with ElevenLabs, then the clips are joined with
pauses, so every frame switch lands exactly between paragraphs (no guessing from silences).

Outputs in the project folder: narration.mp3, cues.json (for build_video.py), captions.srt, and timeline.json
(when each paragraph starts and ends, for the module player's sections and Continue buttons).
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


def _dur(path):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                 str(path)], capture_output=True, text=True, check=True).stdout)


def _silence(path, secs):
    _run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"anullsrc=r={RATE}:cl=mono",
                    "-t", f"{secs:.3f}", "-c:a", "pcm_s16le", str(path)])


def _to_wav(src, dst):
    _run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(src), "-ar", str(RATE), "-ac", "1",
                    "-c:a", "pcm_s16le", str(dst)])


def _voice_settings(prefs):
    """The voice_settings to send, or None to let ElevenLabs use the ones saved with the voice.
    Eleven v4 only has stability and similarity; the others belong to the older models."""
    if not prefs["custom"]:
        return None
    out = {"stability": prefs["stability"] / 100, "similarity_boost": prefs["similarity"] / 100}
    if not prefs["model"].startswith("eleven_v4"):
        out.update(style=prefs["style"] / 100, speed=prefs["speed"], use_speaker_boost=prefs["boost"])
    return out


def _context(prev_text, model):
    """The words spoken just before this request, so the tone carries on. v3 doesn't accept them; v4 is reported to
    take at most 100 characters, so it gets the last whole words that fit."""
    if not prev_text or model == "eleven_v3":
        return None
    if model.startswith("eleven_v4") and len(prev_text) > 100:
        return prev_text[-100:].partition(" ")[2] or None
    return prev_text


def _elevenlabs(text, prev_text, next_text, voice_id):
    prefs = config.voice_prefs()
    model = prefs["model"]
    body = {"text": text, "model_id": model,
            "previous_text": _context(prev_text, model), "next_text": next_text or None}
    settings = _voice_settings(prefs)
    if settings:
        body["voice_settings"] = settings
    r = requests.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/with-timestamps",
        params={"output_format": "mp3_44100_128"},
        headers={"xi-api-key": config.ELEVENLABS_API_KEY, "Content-Type": "application/json"},
        json=body, timeout=180)
    if r.status_code != 200:
        hint = " You can choose another voice model in Settings." if "model" in r.text.lower() else ""
        raise RuntimeError(f"ElevenLabs error {r.status_code}: {r.text[:300]}{hint}")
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


def _then_cues(u, start, dur, alignment, after_main, main_at=None):
    """Extra picture changes inside one paragraph: {"show": id, "after": seconds} or {"show": id, "at": "words"}
    (when those words are spoken: from ElevenLabs' character timings, or estimated from where they sit in the text)."""
    out = []
    text = u["text"]
    for c in u.get("then") or []:
        if "at" in c:
            i = text.lower().find(c["at"].lower())
            if i < 0:
                continue
            if alignment and alignment.get("characters") and i < len(alignment["character_start_times_seconds"]):
                at = start + alignment["character_start_times_seconds"][i]
            else:
                at = start + dur * i / max(len(text), 1)
        else:   # seconds after this paragraph's own picture change (or after it starts, if it has none)
            at = (main_at if main_at is not None else start) + float(c.get("after", 0))
        out.append({"image": c["show"], "start": round(max(at, after_main + 0.12), 2)})
        after_main = out[-1]["start"]
    return out


def _push(cues, cue):
    """Add a picture change, dropping earlier timed changes that would land after it (very short paragraphs)."""
    while len(cues) > 1 and cues[-1]["start"] >= cue["start"] - 0.1:
        cues.pop()
    cues.append(cue)


def _srt_time(t):
    ms = int(round(t * 1000)); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(path, spans):
    out = []
    for k, (a, b, s) in enumerate(spans, 1):
        out.append(f"{k}\n{_srt_time(a)} --> {_srt_time(b)}\n{s}\n")
    path.write_text("\n".join(out))


FADE = 0.012          # seconds of fade at every join, so no join clicks or snaps


def _read_pcm(path):
    import array, wave
    with wave.open(str(path), "rb") as w:
        a = array.array("h"); a.frombytes(w.readframes(w.getnframes()))
    return a


def _write_pcm(path, samples):
    import wave
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE); w.writeframes(samples.tobytes())


def _fade(a):
    """Short fade in and out at the ends of a piece of audio (cuts are made in silence; this just removes clicks)."""
    n = min(int(FADE * RATE), len(a) // 2)
    for k in range(n):
        g = k / n
        a[k] = int(a[k] * g); a[-1 - k] = int(a[-1 - k] * g)
    return a


def _chunks(units, limit=2400):
    """Group paragraphs into requests: a new request at each section, or when one would get long. Voicing a whole
    section in one go keeps the voice's natural breath and fall between paragraphs (no clipped word endings)."""
    out = []
    for i, u in enumerate(units):
        size = sum(len(units[j]["text"]) for j in out[-1]) if out else 0
        if not out or (u.get("section") and i > 0) or size + len(u["text"]) > limit:
            out.append([])
        out[-1].append(i)
    return out


def _voice_units(units, voice_id, work, progress):
    """Voice the script. Returns, per paragraph, (pcm samples, speech start, speech end, alignment relative to the
    speech start) where start/end are positions inside the samples. Each section is one ElevenLabs request; the
    paragraphs are then cut apart in the middle of the natural pause between them, found from the character timings."""
    res = [None] * len(units)
    groups = _chunks(units)
    prev = ""
    for g, idx in enumerate(groups):
        progress(f"Voicing part {g + 1} of {len(groups)}")
        texts = [units[i]["text"].strip() for i in idx]
        joined = "\n\n".join(texts)
        audio, al = _elevenlabs(joined, prev, "", voice_id)
        mp3 = work / f"{g:03d}.mp3"; mp3.write_bytes(audio)
        wav = work / f"{g:03d}.wav"; _to_wav(mp3, wav)
        pcm = _read_pcm(wav)
        prev = joined[-600:]
        ok = bool(al and al.get("characters")) and len(al["characters"]) >= len(joined) - 2
        if not ok or len(idx) == 1:
            if len(idx) == 1:
                a = al if ok else None
                st = a["character_start_times_seconds"][0] if a else 0.0
                res[idx[0]] = (pcm, st, len(pcm) / RATE if not a else min(a["character_end_times_seconds"][-1] + 0.02, len(pcm) / RATE),
                               _shift(a, 0, len(texts[0]), st) if a else None, a is not None)
                continue
            # no character timings: voice these paragraphs one by one instead
            for i in idx:
                a2, al2 = _elevenlabs(units[i]["text"], prev, "", voice_id)
                m = work / f"{g:03d}_{i:03d}.mp3"; m.write_bytes(a2)
                w = work / f"{g:03d}_{i:03d}.wav"; _to_wav(m, w)
                pc = _read_pcm(w)
                res[i] = (pc, 0.0, len(pc) / RATE, al2, False)
            continue
        sts, ens = al["character_start_times_seconds"], al["character_end_times_seconds"]
        pos, spans = 0, []
        for t in texts:
            spans.append((pos, pos + len(t))); pos += len(t) + 2
        total = len(pcm) / RATE
        cuts = [0.0]
        for (a0, a1), (b0, b1) in zip(spans, spans[1:]):
            cuts.append((ens[a1 - 1] + sts[b0]) / 2)          # middle of the pause between two paragraphs
        cuts.append(total)
        for k, i in enumerate(idx):
            c0, c1 = cuts[k], cuts[k + 1]
            seg = pcm[int(c0 * RATE): int(c1 * RATE)]
            a0, a1 = spans[k]
            s0, e0 = sts[a0] - c0, ens[a1 - 1] - c0
            res[i] = (seg, max(0.0, s0), min(e0, len(seg) / RATE), _shift(al, a0, a1, sts[a0]), True)
    return res


def _shift(al, a0, a1, t0):
    return {"characters": al["characters"][a0:a1],
            "character_start_times_seconds": [x - t0 for x in al["character_start_times_seconds"][a0:a1]],
            "character_end_times_seconds": [x - t0 for x in al["character_end_times_seconds"][a0:a1]]}


def narrate(pdir, script, voice_id=None, progress=lambda msg: None):
    import array
    units = script["units"]
    work = pdir / "voice"; work.mkdir(exist_ok=True)
    for old in work.glob("*"):
        old.unlink()
    config.require_keys()
    pieces = _voice_units(units, voice_id or config.ELEVENLABS_VOICE_ID, work, progress)
    out_pcm = array.array("h")
    t, cues, spans, cur, timeline = 0.0, [], [], None, []
    tail = 0.0                                        # silence already at the end of what has been laid down
    for i, (u, (seg, s0, e0, alignment, natural)) in enumerate(zip(units, pieces)):
        changes = bool(u.get("show") and u["show"] != cur)
        lead = s0                                     # silence at the start of this piece
        if i > 0:
            want = SECTION_PAUSE if changes else PAUSE
            extra = max(0.0, want - tail - lead)
            gap_start = len(out_pcm) / RATE - tail
            out_pcm.extend(array.array("h", bytes(2 * int(extra * RATE))))
        else:
            gap_start = 0.0
        base = len(out_pcm) / RATE
        out_pcm.extend(_fade(array.array("h", seg)))
        start, end = base + s0, base + e0
        d = e0 - s0
        if changes:
            cur = u["show"]
            _push(cues, {"image": cur, "start": 0.0 if not cues else round((gap_start + start) / 2, 2)})
        extra_cues = _then_cues(u, start, d, alignment, cues[-1]["start"] if cues else 0.0,
                                cues[-1]["start"] if changes and cues else None)
        if extra_cues:
            cues += extra_cues; cur = extra_cues[-1]["image"]
        spans += _caption_spans(u["text"], start, d, alignment)
        timeline.append({"start": round(start, 2), "end": round(end, 2)})
        tail = len(out_pcm) / RATE - end
    wav = work / "all.wav"; _write_pcm(wav, out_pcm)
    out = pdir / "narration.mp3"
    _run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(wav), "-c:a", "libmp3lame", "-q:a", "2", str(out)])
    total = _dur(out)
    speech_end = timeline[-1]["end"] if timeline else 0.0
    (pdir / "cues.json").write_text(json.dumps({"audio_duration": total, "speech_end": speech_end, "cues": cues}, indent=1))
    write_srt(pdir / "captions.srt", spans)
    (pdir / "timeline.json").write_text(json.dumps(timeline))
    return {"duration": total}


def align_uploaded(pdir, script, mp3_path):
    """A narration MP3 recorded elsewhere: find each paragraph from the pauses (the skill's align_audio.py)."""
    spec = importlib.util.spec_from_file_location("align_audio", config.ROOT / "studio" / "engine" / "align_audio.py")
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    res, total, tail = mod.align(str(mp3_path), script["units"])
    cues, cur, spans, report, timeline = [], None, [], [], []
    for u in res:
        timeline.append({"start": round(u["start"], 2), "end": round(u["end"], 2)})
        if u.get("show") and u["show"] != cur:
            cur = u["show"]; _push(cues, {"image": cur, "start": round(u["start"] if cues else 0.0, 2)})
        extra = _then_cues(u, u["start"], u["end"] - u["start"], None, cues[-1]["start"] if cues else 0.0,
                           cues[-1]["start"] if u.get("show") and cues else None)
        if extra:
            cues += extra; cur = extra[-1]["image"]
        spans += _caption_spans(u["text"], u["start"], u["end"] - u["start"], None)
        report.append({"start": round(u["start"], 2), "ratio": u["ratio"], "text": u["text"][:70],
                       "check": not 0.65 <= u["ratio"] <= 1.5})
    (pdir / "cues.json").write_text(json.dumps({"audio_duration": total, "speech_end": tail, "cues": cues}, indent=1))
    write_srt(pdir / "captions.srt", spans)
    (pdir / "timeline.json").write_text(json.dumps(timeline))
    return {"duration": total, "report": report}
