"""Draw every still for a team profile video (1920x1080 PNG).

usage: python3 team_frames.py team.json OUT_DIR [--sample SAMPLE.png] [--descriptions DESCRIPTIONS.png]

team.json:
{
  "title": "Sample Team Profile - A Brief Overview",     (optional; leave out for no title)
  "people": [{"name": "Keiko", "color": "#E4572E", "values": [2, 57, 21, 44, 34]}, ...],
  "frames": [{"id": "01_full", "focus": "all", "rows": []},
             {"id": "06_pair_direct", "focus": ["Simone-Eva", "Lisa"], "rows": [3]}, ...]
}
values: 0-100 per dimension, 0 = left end (Independent, Egalitarianism, Risk, Direct, Task).
rows: dimension indices to highlight (0 Independent ... 4 Task).

Writes: one PNG per team frame, plus (with --sample) sample_0.png (sample chart, no highlight) and
sample_1..5.png (one dimension highlighted, top to bottom), and (with --descriptions) descriptions.png.
"""
import json, sys, argparse, pathlib
from PIL import Image, ImageDraw, ImageFont

DIMS = [("Independent", "Interdependent"), ("Egalitarianism", "Status"), ("Risk", "Certainty"),
        ("Direct", "Indirect"), ("Task", "Relationship")]
W, H, SS = 1920, 1080, 2                       # supersample for smooth lines
BG = (246, 243, 238)
INK, MUTED = (31, 29, 26), (180, 171, 160)
TRACK, TRACK_DIM = (213, 206, 196), (230, 225, 217)
BAND, HILITE = (255, 240, 210), (232, 160, 40)
# Row centres of the five tracks in the packaged "Sample Team Profile.png" (1110 x 804 px).
SAMPLE_ROWS = [318, 423, 530, 637, 750]


# Font files to try when fontconfig (fc-match) is not installed, e.g. on a Mac or Windows. (path, face index)
FONT_FILES = {
    "bold": [("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 0), ("/Library/Fonts/Arial Bold.ttf", 0),
             ("/System/Library/Fonts/Helvetica.ttc", 1), ("C:/Windows/Fonts/arialbd.ttf", 0),
             ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 0)],
    "reg": [("/System/Library/Fonts/Supplemental/Arial.ttf", 0), ("/Library/Fonts/Arial.ttf", 0),
            ("/System/Library/Fonts/Helvetica.ttc", 0), ("C:/Windows/Fonts/arial.ttf", 0),
            ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 0)],
}
FONT_FILES["semi"] = FONT_FILES["bold"]
_font_cache = {}


def font(weight, size):
    key = (weight, size)
    if key in _font_cache:
        return _font_cache[key]
    import subprocess
    names = {"bold": ["Inter:bold", "DejaVu Sans:bold"], "semi": ["Inter:semibold", "DejaVu Sans:bold"],
             "reg": ["Inter", "DejaVu Sans"]}[weight]
    found = None
    for n in names:  # fontconfig, where it exists (Linux, or `brew install fontconfig` on a Mac)
        try:
            p = subprocess.run(["fc-match", "-f", "%{file}", n], capture_output=True, text=True).stdout.strip()
        except (FileNotFoundError, OSError):
            break
        if p:
            try:
                found = ImageFont.truetype(p, size * SS); break
            except OSError:
                pass
    if found is None:
        for path, idx in FONT_FILES[weight]:
            try:
                found = ImageFont.truetype(path, size * SS, index=idx); break
            except OSError:
                pass
    if found is None:
        try:
            found = ImageFont.load_default(size=size * SS)   # Pillow 10.1+
        except TypeError:
            found = ImageFont.load_default()
    _font_cache[key] = found
    return found


def hex2rgb(h):
    h = h.lstrip("#"); return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def team_frame(team, focus, rows, title):
    people = team["people"]; names = [p["name"] for p in people]
    focus = names if focus == "all" else focus
    dim_all = len(focus) == len(names)
    s = SS
    X0, X1 = 400 * s, 1520 * s
    ROW_Y = [y * s for y in (385, 525, 665, 805, 945)]
    CH_Y, CH_H, CH_W, GAP = 160 * s, 74 * s, 236 * s, 24 * s
    R = 17 * s
    xat = lambda v: X0 + (X1 - X0) * v / 100
    # nudge overlapping markers apart
    pos = {p["name"]: [xat(v) for v in p["values"]] for p in people}
    for r in range(5):
        order = sorted(names, key=lambda n: pos[n][r])
        for a, b in zip(order, order[1:]):
            if pos[b][r] - pos[a][r] < 2 * R - 4 * s:
                m = (pos[a][r] + pos[b][r]) / 2; pos[a][r], pos[b][r] = m - R + s, m + R - s

    base = Image.new("RGBA", (W * s, H * s), BG + (255,)); d = ImageDraw.Draw(base)
    if title:
        d.text((W * s / 2, 78 * s), title, font=font("bold", 40), fill=INK, anchor="ms")
    for r in rows:
        d.rounded_rectangle([X0 - 290 * s, ROW_Y[r] - 48 * s, X1 + 290 * s, ROW_Y[r] + 48 * s], radius=20 * s, fill=BAND)
    lab_f, lab_fb = font("semi", 30), font("bold", 30)
    for r, (a, b) in enumerate(DIMS):
        hot = r in rows or not rows
        d.line([X0, ROW_Y[r], X1, ROW_Y[r]], fill=TRACK if hot else TRACK_DIM, width=12 * s)
        for x in (X0, X1):
            d.ellipse([x - 6 * s, ROW_Y[r] - 6 * s, x + 6 * s, ROW_Y[r] + 6 * s], fill=TRACK if hot else TRACK_DIM)
        f = lab_fb if r in rows else lab_f
        d.text((X0 - 40 * s, ROW_Y[r]), a, font=f, fill=INK if hot else MUTED, anchor="rm")
        d.text((X1 + 40 * s, ROW_Y[r]), b, font=f, fill=INK if hot else MUTED, anchor="lm")

    total = len(people) * CH_W + (len(people) - 1) * GAP
    cx0 = (X0 + X1) / 2 - total / 2
    chip_x = {}
    name_f = font("semi", 26)
    ordered = [p for p in people if p["name"] not in focus] + [p for p in people if p["name"] in focus]
    for p in people:  # chips
        i = names.index(p["name"]); x = cx0 + i * (CH_W + GAP); chip_x[p["name"]] = x + CH_W / 2
        on = p["name"] in focus; col = hex2rgb(p["color"])
        layer = Image.new("RGBA", base.size, (0, 0, 0, 0)); ld = ImageDraw.Draw(layer)
        ld.rounded_rectangle([x, CH_Y, x + CH_W, CH_Y + CH_H], radius=16 * s, fill=(255, 255, 255),
                             outline=col, width=(4 if on and not dim_all else 3) * s)
        ld.ellipse([x + 23 * s, CH_Y + CH_H / 2 - 11 * s, x + 45 * s, CH_Y + CH_H / 2 + 11 * s], fill=col)
        ld.text((x + 56 * s, CH_Y + CH_H / 2), p["name"], font=name_f, fill=INK, anchor="lm")
        if not on:
            layer.putalpha(layer.getchannel("A").point(lambda a: int(a * 0.28)))
        base.alpha_composite(layer)
    for p in ordered:  # lines and markers
        n = p["name"]; on = n in focus; col = hex2rgb(p["color"])
        layer = Image.new("RGBA", base.size, (0, 0, 0, 0)); ld = ImageDraw.Draw(layer)
        # dotted connector from chip to first row
        x1, y1, x2, y2 = chip_x[n], CH_Y + CH_H, pos[n][0], ROW_Y[0] - R
        steps = int(((x2 - x1) ** 2 + (y2 - y1) ** 2) ** .5 / (10 * s))
        for k in range(steps):
            t = k / max(steps, 1); px, py = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
            ld.ellipse([px - 2 * s, py - 2 * s, px + 2 * s, py + 2 * s], fill=col)
        pts = [(pos[n][r], ROW_Y[r]) for r in range(5)]
        ld.line(pts, fill=col, width=int((5 if on and not dim_all else 3.5) * s), joint="curve")
        for r in range(5):
            big = on and r in rows and not dim_all
            rr = R + 5 * s if big else R
            cx, cy = pts[r]
            if big:
                ld.ellipse([cx - rr - 9 * s, cy - rr - 9 * s, cx + rr + 9 * s, cy + rr + 9 * s], fill=col + (56,))
            ld.ellipse([cx - rr - 3 * s, cy - rr - 3 * s, cx + rr + 3 * s, cy + rr + 3 * s], fill=(255, 255, 255))
            ld.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=col)
        if not on:
            layer.putalpha(layer.getchannel("A").point(lambda a: int(a * 0.16)))
        base.alpha_composite(layer)
    return base.resize((W, H), Image.LANCZOS).convert("RGB")


def sample_frames(sample_path, title, out):
    im = Image.open(sample_path).convert("RGBA")
    top_room = 135 if title else 60
    ih = (H - top_room - 40) if title else 960
    sc = ih / im.height; iw = round(im.width * sc); x0 = (W - iw) // 2; y0 = top_room
    base = Image.new("RGBA", (W, H), BG + (255,)); base.alpha_composite(im.resize((iw, ih), Image.LANCZOS), (x0, y0))
    if title:
        ImageDraw.Draw(base).text((W / 2, 78), title, font=font("bold", 20), fill=INK, anchor="ms")
    base.convert("RGB").save(out / "sample_0.png")
    ky = im.height / 804  # row positions were measured on the 804 px tall original
    for k, ry in enumerate(SAMPLE_ROWS):
        ry *= ky; up, dn = 62 * ky, (40 if k < 4 else 36) * ky   # extra room above the dimension labels
        top, bot = y0 + int((ry - up) * sc), y0 + int((ry + dn) * sc)
        f = base.copy(); ov = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
        d.rectangle([x0 + 6, y0 + int(250 * ky * sc), x0 + iw - 6, top], fill=BG + (175,))
        d.rectangle([x0 + 6, bot, x0 + iw - 6, y0 + ih - 8], fill=BG + (175,))
        d.rounded_rectangle([x0 + 12, top, x0 + iw - 12, bot], radius=22, outline=HILITE, width=6)
        f.alpha_composite(ov); f.convert("RGB").save(out / f"sample_{k + 1}.png")


def descriptions_frame(path, out):
    doc = Image.open(path).convert("RGBA")
    s = min(1840 / doc.width, 1040 / doc.height); dw, dh = round(doc.width * s), round(doc.height * s)
    end = Image.new("RGBA", (W, H), (255, 255, 255, 255)); end.alpha_composite(doc.resize((dw, dh), Image.LANCZOS), ((W - dw) // 2, (H - dh) // 2))
    end.convert("RGB").save(out / "descriptions.png")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("team"); ap.add_argument("out")
    ap.add_argument("--sample"); ap.add_argument("--descriptions")
    a = ap.parse_args()
    team = json.load(open(a.team)); out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    for fr in team["frames"]:
        team_frame(team, fr.get("focus", "all"), fr.get("rows", []), team.get("title")).save(out / f"{fr['id']}.png")
    if a.sample: sample_frames(a.sample, team.get("title"), out)
    if a.descriptions: descriptions_frame(a.descriptions, out)
    print("frames written to", out)
