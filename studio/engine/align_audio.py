"""Find where each script unit starts in a narration MP3 (no speech-to-text needed).

usage: python3 align_audio.py narration.mp3 script.json cues.json

script.json: {"units": [{"text": "...", "show": "01_full"},
                        {"text": "...", "highlight": true},
                        {"text": "..."}, ...]}
  "show"      = frame id that appears when this unit starts (omit to keep the current frame)
  "highlight" = the five sample_1..5 frames are spread evenly across this unit (standard opening only)

Method: pauses from ffmpeg silencedetect; each unit's expected length from its word count and the
recording's speaking rate; dynamic programming picks the pause sequence that best fits, preferring
long pauses for unit breaks. The script must be exactly what was recorded: a paragraph cut or added
in the recording shifts every later cue, so build script.json from the doc's current text.
Switches happen at the middle of the pause before the unit.
"""
import json, re, subprocess, sys


def pauses(mp3):
    out = subprocess.run(["ffmpeg", "-hide_banner", "-i", mp3, "-af", "silencedetect=noise=-38dB:d=0.12",
                          "-f", "null", "-"], capture_output=True, text=True).stderr
    st = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", out)]
    en = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", out)]
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", mp3],
                               capture_output=True, text=True).stdout)
    sil = list(zip(st, en + [dur] * (len(st) - len(en))))
    return sil, dur


def align(mp3, units):
    sil, T = pauses(mp3)
    lead = sil[0][1] if sil and sil[0][0] < 0.05 else 0.0
    tail = sil[-1][0] if sil and sil[-1][1] >= T - 0.05 else T
    inner = [(s, e) for s, e in sil if s > lead + 0.01 and e < tail - 0.01]
    # boundary candidates: (time = middle of pause, pause length)
    B = [(lead, 9.0)] + [((s + e) / 2, e - s) for s, e in inner] + [(tail, 9.0)]
    # cumulative speech time at each candidate
    def speech_upto(t):
        sp = t - lead
        for s, e in inner:
            if e <= t: sp -= (e - s)
            elif s < t: sp -= (t - s)
        return sp
    S = [speech_upto(t) for t, _ in B]
    words = [max(1, len(u["text"].split())) for u in units]
    N, M = len(units), len(B)

    def bcost(j):
        if j == 0 or j == M - 1: return 0.0
        d = B[j][1]
        return 2.0 if d < 0.25 else (0.6 if d < 0.5 else (-0.4 if d < 0.8 else -1.2))

    def run(rate):
        INF = 1e18
        dp = [[INF] * M for _ in range(N + 1)]; bk = [[None] * M for _ in range(N + 1)]
        dp[0][0] = 0.0
        for i in range(N):
            exp = words[i] / rate
            for j in range(M):
                c0 = dp[i][j]
                if c0 >= INF: continue
                for b in range(j + 1, M):
                    dur = S[b] - S[j]
                    if dur > 2.2 * exp + 4: break
                    c = c0 + ((dur - exp) / (0.14 * exp + 0.6)) ** 2 + bcost(b)
                    if c < dp[i + 1][b]:
                        dp[i + 1][b] = c; bk[i + 1][b] = (j, True)
        # walk back
        j = M - 1; spans = [None] * N
        for i in range(N, 0, -1):
            pj, _ = bk[i][j]
            spans[i - 1] = (pj, j)
            j = pj
        return spans

    rate = sum(words) / max(S[-1], 1)
    spans = run(rate)
    res = []
    for u, w, (a, b) in zip(units, words, spans):
        res.append(dict(u, start=0.0 if a == 0 else B[a][0], end=B[b][0],
                        ratio=round((S[b] - S[a]) / (w / rate), 2)))
    return res, T, tail


if __name__ == "__main__":
    mp3, script, out = sys.argv[1:4]
    units = json.load(open(script))["units"]
    res, T, tail = align(mp3, units)
    cues, cur = [], None
    for u in res:
        if u.get("highlight"):
            a, b = u["start"], u["end"]; step = (b - a) / 5
            for k in range(1, 6): cues.append({"image": f"sample_{k}", "start": round(a + (k - 1) * step, 2)})
            cur = "sample_0"; cues.append({"image": cur, "start": round(b, 2)}); continue
        if u.get("show") and u["show"] != cur:
            cur = u["show"]; cues.append({"image": cur, "start": round(u["start"] if cues else 0.0, 2)})
    json.dump({"audio_duration": T, "speech_end": tail, "cues": cues}, open(out, "w"), indent=1)
    print(f"audio {T:.1f}s, speech ends {tail:.1f}s\n")
    for i, u in enumerate(res):
        tag = f"{int(u['start']//60)}:{u['start']%60:05.2f}  x{u['ratio']}"
        flag = "  <- check" if not 0.65 <= u["ratio"] <= 1.5 else ""
        print(f"{i:2d} {tag:16s} {u.get('show', ''):26s} {u['text'][:60]}{flag}")
    print(f"\n{len(cues)} cues written to {out}")
