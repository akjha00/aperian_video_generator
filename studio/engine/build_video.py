"""Assemble the stills and the narration into an MP4.

usage: python3 build_video.py cues.json FRAMES_DIR narration.mp3 OUT.mp4 \
         [--title "Suggestions for a Team Leader"] [--after-audio 1.5] [--end-image descriptions] [--end-hold 15]

cues.json comes from align_audio.py (or trim_opening.py). The first frame shows from 0:00 (no fade from black).
Each switch is a 0.5 s cross-fade (0.35 s between the opening dimension highlights). After the narration the last
frame holds for --after-audio seconds, then fades (0.8 s) to --end-image, which holds for --end-hold seconds;
the video stops on it (no fade to black). --title only sets the file's metadata title.
"""
import argparse, json, subprocess

ap = argparse.ArgumentParser()
ap.add_argument("cues"); ap.add_argument("frames"); ap.add_argument("audio"); ap.add_argument("out")
ap.add_argument("--title", default=""); ap.add_argument("--after-audio", type=float, default=1.5)
ap.add_argument("--end-image", default="descriptions"); ap.add_argument("--end-hold", type=float, default=15.0)
a = ap.parse_args()
c = json.load(open(a.cues))
cues = [(x["image"], x["start"]) for x in c["cues"]]
end_at = c["audio_duration"] + a.after_audio
if a.end_image:
    cues.append((a.end_image, end_at)); T = end_at + a.end_hold
else:
    T = end_at
durs = [(cues[i + 1][1] if i + 1 < len(cues) else T) - cues[i][1] for i in range(len(cues))]
xf = [0.35 if n.startswith("sample_") and n != "sample_0" or (i > 0 and cues[i - 1][0].startswith("sample_") and cues[i - 1][0] != "sample_0" and n == "sample_0") else 0.5
      for i, (n, _) in enumerate(cues)]
# country comparison videos: the zoom-in is a run of quick steps, circles and list items fade in
for i, (n, _) in enumerate(cues):
    prev = cues[i - 1][0] if i else ""
    if n.endswith("__s1"): xf[i] = 0.4
    elif "__s" in n or "__s" in prev: xf[i] = 0.12
    elif n.endswith(("_you", "_both")): xf[i] = 0.3
    elif n.startswith("03_tasks_") and prev.startswith("03_tasks_"): xf[i] = 0.25
if a.end_image: xf[-1] = 0.8
for i in range(1, len(cues)):   # a fade can't be longer than the pictures either side of it
    xf[i] = max(0.04, min(xf[i], 0.9 * durs[i - 1], 0.9 * durs[i]))
inp = []
for (n, _), d in zip(cues, durs):
    inp += ["-loop", "1", "-framerate", "25", "-t", f"{d + 0.8:.3f}", "-i", f"{a.frames}/{n}.png"]
inp += ["-i", a.audio]
fc, prev, off = [], "0:v", 0.0
for i in range(1, len(cues)):
    off += durs[i - 1]; X = xf[i]
    fc.append(f"[{prev}][{i}:v]xfade=transition=fade:duration={X}:offset={off - X / 2:.3f}[v{i}]"); prev = f"v{i}"
fc.append(f"[{prev}]format=yuv420p[vout]")
cmd = ["ffmpeg", "-loglevel", "error", "-y", *inp, "-filter_complex", ";".join(fc), "-map", "[vout]", "-map", f"{len(cues)}:a",
       "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-tune", "stillimage", "-r", "25", "-c:a", "aac", "-b:a", "160k",
       "-af", "apad", "-t", f"{T:.2f}", "-movflags", "+faststart"]
if a.title: cmd += ["-metadata", f"title={a.title}"]
subprocess.run(cmd + [a.out], check=True)
print(f"wrote {a.out}, {T:.1f}s")
for n, t in cues:
    print(f"  {int(t // 60)}:{t % 60:04.1f}  {n}")
