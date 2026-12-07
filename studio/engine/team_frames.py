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


LEAD_BAND = (220, 231, 242)      # light blue band behind the rows being discussed
RING = (31, 29, 26)               # black ring around the markers being discussed
TRACK_J = (225, 221, 215)
ACCENT = (232, 80, 45)


def _dots(ld, x1, y1, x2, y2, col, s):
    steps = int(((x2 - x1) ** 2 + (y2 - y1) ** 2) ** .5 / (11 * s))
    for k in range(steps):
        t = k / max(steps, 1); px, py = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
        ld.ellipse([px - 2.4 * s, py - 2.4 * s, px + 2.4 * s, py + 2.4 * s], fill=col)


def title_text(d, title, s, y=62):
    """A section title at the top, with a short accent line under it."""
    f = font("bold", 44)
    d.text((W * s / 2, y * s), title, font=f, fill=INK, anchor="mm")
    w = d.textlength(title, font=f)
    d.rounded_rectangle([W * s / 2 - w / 2, (y + 30) * s, W * s / 2 + w / 2, (y + 34) * s], radius=2 * s, fill=ACCENT)


def team_frame(team, focus, rows, title, circles=None, leader=None):
    """One chart frame. focus: "all" or the names shown in full (the rest fade back); rows: the dimensions to
    highlight; circles: names whose markers get a ring on the highlighted rows (default: the people in focus, when
    not everyone is); leader: drawn as a large circle, with "- Team Lead" on the chip (everyone else is a square)."""
    people = team["people"]; names = [p["name"] for p in people]
    leader = leader if leader in names else team.get("leader") if team.get("leader") in names else None
    focus = names if focus == "all" else [n for n in focus if n in names] or names
    dim_all = len(focus) == len(names)
    if circles is None:
        circles = [] if dim_all else list(focus)
    rows = list(rows or [])
    s = SS
    X0, X1 = 400 * s, 1520 * s
    ROW_Y = [y * s for y in (384, 524, 664, 804, 944)]
    CH_Y, CH_H, GAP = 160 * s, 72 * s, 20 * s
    R, SQ = 20 * s, 17 * s
    xat = lambda v: X0 + (X1 - X0) * v / 100
    pos = {p["name"]: [xat(v) for v in p["values"]] for p in people}
    for r in range(5):                       # nudge overlapping markers apart
        order = sorted(names, key=lambda n: pos[n][r])
        for a, b in zip(order, order[1:]):
            if pos[b][r] - pos[a][r] < 2 * SQ + 2 * s:
                m = (pos[a][r] + pos[b][r]) / 2; pos[a][r], pos[b][r] = m - SQ - s, m + SQ + s

    base = Image.new("RGBA", (W * s, H * s), BG + (255,)); d = ImageDraw.Draw(base)
    if title:
        title_text(d, title, s)
    for r in rows:
        d.rounded_rectangle([110 * s, ROW_Y[r] - 48 * s, 1810 * s, ROW_Y[r] + 48 * s], radius=22 * s, fill=LEAD_BAND)
    lab_f, lab_fb = font("semi", 30), font("bold", 30)
    for r, (a, b) in enumerate(DIMS):
        hot = r in rows or not rows
        d.rounded_rectangle([X0, ROW_Y[r] - 6 * s, X1, ROW_Y[r] + 6 * s], radius=6 * s, fill=TRACK_J)
        f = lab_fb if r in rows else lab_f
        d.text((X0 - 40 * s, ROW_Y[r]), a, font=f, fill=INK if hot else MUTED, anchor="rm")
        d.text((X1 + 40 * s, ROW_Y[r]), b, font=f, fill=INK if hot else MUTED, anchor="lm")

    # chips, sized to their names, centred as one row
    name_f = font("semi", 26)
    labels = {n: (f"{n} - Team Lead" if n == leader else n) for n in names}
    widths = {n: max(170 * s, d.textlength(labels[n], font=name_f) + 74 * s) for n in names}
    total = sum(widths.values()) + GAP * (len(names) - 1)
    if total > 1840 * s:                     # a big team: smaller chips
        name_f = font("semi", 20); widths = {n: max(110 * s, d.textlength(labels[n], font=name_f) + 58 * s) for n in names}
        GAP = 10 * s; total = sum(widths.values()) + GAP * (len(names) - 1)
    x = W * s / 2 - total / 2
    chip_x = {}
    for p in people:
        n = p["name"]; w = widths[n]; chip_x[n] = x + w / 2
        on = n in focus; col = hex2rgb(p["color"])
        layer = Image.new("RGBA", base.size, (0, 0, 0, 0)); ld = ImageDraw.Draw(layer)
        thick = 5 if (n == leader or (on and not dim_all)) else 3
        ld.rounded_rectangle([x, CH_Y, x + w, CH_Y + CH_H], radius=14 * s, fill=(255, 255, 255), outline=col, width=thick * s)
        cy = CH_Y + CH_H / 2
        if n == leader:
            ld.ellipse([x + 20 * s, cy - 10 * s, x + 40 * s, cy + 10 * s], fill=col)
        else:
            ld.rounded_rectangle([x + 21 * s, cy - 9 * s, x + 39 * s, cy + 9 * s], radius=2 * s, fill=col)
        ld.text((x + 50 * s, cy), labels[n], font=name_f, fill=INK, anchor="lm")
        if not on:
            layer.putalpha(layer.getchannel("A").point(lambda a: int(a * 0.32)))
        base.alpha_composite(layer)
        x += w + GAP

    ordered = [p for p in people if p["name"] not in focus] + [p for p in people if p["name"] in focus and p["name"] != leader] \
        + [p for p in people if p["name"] == leader and p["name"] in focus]
    lead_strong = leader is not None and (dim_all or focus == [leader])
    for p in ordered:                       # lines and markers
        n = p["name"]; on = n in focus; col = hex2rgb(p["color"])
        layer = Image.new("RGBA", base.size, (0, 0, 0, 0)); ld = ImageDraw.Draw(layer)
        is_lead = n == leader
        _dots(ld, chip_x[n], CH_Y + CH_H + 2 * s, pos[n][0], ROW_Y[0] - (R if is_lead else SQ), col, s)
        pts = [(pos[n][r], ROW_Y[r]) for r in range(5)]
        width = (6 if lead_strong else 3.5) if is_lead else (3.5 if on and not dim_all else 2.5)
        ld.line(pts, fill=col, width=int(width * s), joint="curve")
        for r in range(5):
            cx, cy = pts[r]
            if is_lead:
                rr = R if lead_strong else 15 * s
                ld.ellipse([cx - rr - 3 * s, cy - rr - 3 * s, cx + rr + 3 * s, cy + rr + 3 * s], fill=(255, 255, 255))
                ld.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=col)
                ring = rr + 12 * s
            else:
                ld.rounded_rectangle([cx - SQ - 3 * s, cy - SQ - 3 * s, cx + SQ + 3 * s, cy + SQ + 3 * s], radius=5 * s, fill=(255, 255, 255))
                ld.rounded_rectangle([cx - SQ, cy - SQ, cx + SQ, cy + SQ], radius=3 * s, fill=col)
                ring = SQ + 11 * s
            if on and n in circles and r in rows:
                ld.ellipse([cx - ring, cy - ring, cx + ring, cy + ring], outline=RING, width=3 * s)
        if not on:
            layer.putalpha(layer.getchannel("A").point(lambda a: int(a * 0.22)))
        base.alpha_composite(layer)
    return base.resize((W, H), Image.LANCZOS).convert("RGB")


def _country_frames():
    import importlib.util
    spec = importlib.util.spec_from_file_location("country_frames", pathlib.Path(__file__).with_name("country_frames.py"))
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


def draw_team(team, script, out_dir, desc_path=None, leader=None, title=None):
    """Every frame of a team video. Frames without a kind are chart frames; the leader video also has a task list
    (kind tasks), zoomed description cards (zoom), the "Bridging the gaps" cards (bridge) and the full
    descriptions page (desc), drawn as in the one-person videos."""
    out = pathlib.Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    cf = None
    for fr in script["frames"]:
        kind = fr.get("kind", "chart")
        if kind == "chart":
            im = team_frame(team, fr.get("focus", "all"), fr.get("rows", []), fr.get("title", title),
                            fr.get("circles"), leader)
        else:
            cf = cf or _country_frames()
            if kind == "tasks":
                im = cf.tasks_frame(fr.get("title", "Common leadership tasks"), fr.get("items", []), fr.get("shown"))
            elif kind == "zoom":
                im = cf.zoom_frame(desc_path, fr.get("order") or fr["rows"], [50] * 5, [50] * 5, fr.get("step", 1.0), "none",
                                   title=fr.get("title"), keep_order=True)
            elif kind == "bridge":
                im = cf.bridge_frame(fr.get("cards", []))
            else:
                im = cf._desc_full(desc_path)
        im.save(out / f"{fr['id']}.png")
    if desc_path:
        descriptions_frame(desc_path, out)
    return out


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
        team_frame(team, fr.get("focus", "all"), fr.get("rows", []), team.get("title"), fr.get("circles"),
                   team.get("leader")).save(out / f"{fr['id']}.png")
    if a.sample: sample_frames(a.sample, team.get("title"), out)
    if a.descriptions: descriptions_frame(a.descriptions, out)
    print("frames written to", out)
