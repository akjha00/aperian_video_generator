"""Draw the stills for a one-person country comparison video (1920x1080 PNG).

Frame kinds (from script.json):
  chart   the two profiles (You and the country), with some rows highlighted
  tasks   a numbered list of tasks
  zoom    the dimension descriptions, faded, with the chosen rows lifted out and enlarged, and the viewer's end and
          the country's end circled
  bridge  "Bridging the gaps": one card of short tips per task
"""
import importlib.util
import pathlib
import textwrap

from PIL import Image, ImageDraw, ImageFilter

_spec = importlib.util.spec_from_file_location("team_frames", pathlib.Path(__file__).with_name("team_frames.py"))
tf = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(tf)
font, hex2rgb, DIMS = tf.font, tf.hex2rgb, tf.DIMS

W, H, SS = 1920, 1080, 2
BG = (246, 243, 238)
INK, MUTED, FAINT = (31, 29, 26), (122, 114, 106), (200, 192, 182)
TRACK = (213, 206, 196)
BAND = (255, 240, 210)
ACCENT = (232, 80, 45)

# Geometry of "Descriptions of the GlobeSmart Dimensions" (1662 x 1296): each dimension's card, and the bounding
# box of its left and right end labels. Measured from the image; scaled if a different-sized copy is used.
DESC_SIZE = (1662, 1296)
DESC_CARDS = [(32, 105, 1634, 312), (32, 327, 1634, 552), (32, 570, 1634, 777), (32, 793, 1634, 1045),
              (32, 1061, 1634, 1274)]
DESC_LABELS = [((49, 121, 214, 149), (1415, 121, 1616, 149)), ((48, 343, 190, 372), (1535, 343, 1614, 365)),
               ((48, 586, 105, 608), (1493, 586, 1615, 614)), ((48, 811, 129, 832), (1514, 810, 1616, 832)),
               ((48, 1078, 109, 1100), (1451, 1078, 1614, 1106))]


def _canvas():
    im = Image.new("RGB", (W * SS, H * SS), BG)
    return im, ImageDraw.Draw(im)


def _done(im):
    return im.resize((W, H), Image.LANCZOS)


def S(*v):
    return [x * SS for x in v] if len(v) > 1 else v[0] * SS


def _text(d, xy, s, f, fill, anchor="la"):
    d.text((xy[0] * SS, xy[1] * SS), s, font=f, fill=fill, anchor=anchor)


# ------------------------------------------------------------------ chart

def chart_frame(you, country_vals, country, rows=()):
    im, d = _canvas()
    x0, x1 = 400, 1524
    ys = [384, 524, 664, 804, 944]
    rows = set(rows)
    for r, y in enumerate(ys):
        if r in rows:
            d.rounded_rectangle(S(130, y - 28, 1790, y + 28), radius=S(10), fill=BAND)
    you_c, c_c = hex2rgb("#F4532B"), hex2rgb("#F5A05A")
    for r, ((a, b), y) in enumerate(zip(DIMS, ys)):
        dim = rows and r not in rows
        col = FAINT if dim else INK
        d.rounded_rectangle(S(x0, y - 5, x1, y + 5), radius=S(5), fill=TRACK)
        _text(d, (360, y), a, font("semi", 30), col, "rm")
        _text(d, (1560, y), b, font("semi", 30), col, "lm")
    px = lambda v: x0 + (x1 - x0) * v / 100
    pts_you = [(px(v), y) for v, y in zip(you, ys)]
    pts_c = [(px(v), y) for v, y in zip(country_vals, ys)]
    d.line([tuple(S(*p)) for p in pts_c], fill=c_c, width=S(3))
    d.line([tuple(S(*p)) for p in pts_you], fill=you_c, width=S(3))
    # legend chips, joined to the first markers with dotted lines
    chips = [("You", you_c, 714, pts_you[0], "circle"), (country, c_c, 974, pts_c[0], "square")]
    for label, col, cx, p0, shape in chips:
        d.rounded_rectangle(S(cx, 162, cx + 232, 230), radius=S(10), fill=(255, 255, 255), outline=col, width=S(3))
        if shape == "circle":
            d.ellipse(S(cx + 22, 186, cx + 42, 206), fill=col)
        else:
            d.rectangle(S(cx + 22, 186, cx + 42, 206), fill=col)
        _text(d, (cx + 56, 196), label, font("semi", 28), INK, "lm")
        sx, sy, ex, ey = cx + 116, 230, p0[0], p0[1] - 14
        n = 22
        for k in range(n):
            if k % 2 == 0:
                a_, b_ = k / n, (k + 1) / n
                d.line(S(sx + (ex - sx) * a_, sy + (ey - sy) * a_, sx + (ex - sx) * b_, sy + (ey - sy) * b_),
                       fill=col, width=S(3))
    for (x, y) in pts_c:
        d.rectangle(S(x - 17, y - 17, x + 17, y + 17), fill=(255, 255, 255))
        d.rectangle(S(x - 14, y - 14, x + 14, y + 14), fill=c_c)
    for (x, y) in pts_you:
        d.ellipse(S(x - 18, y - 18, x + 18, y + 18), fill=(255, 255, 255))
        d.ellipse(S(x - 15, y - 15, x + 15, y + 15), fill=you_c)
    return _done(im)


# ------------------------------------------------------------------ tasks list

def tasks_frame(title, items):
    im, d = _canvas()
    f_title, f_item, f_num = font("bold", 46), font("semi", 40), font("bold", 26)
    top = 540 - (110 + 78 * len(items)) // 2
    _text(d, (960, top), title, f_title, INK, "mt")
    d.rounded_rectangle(S(925, top + 70, 995, top + 75), radius=S(2), fill=ACCENT)
    width = max(d.textlength(t, font=f_item) for t in items) / SS + 70
    left = 960 - width / 2
    for k, t in enumerate(items):
        y = top + 140 + 78 * k
        d.ellipse(S(left, y - 22, left + 44, y + 22), fill=ACCENT)
        _text(d, (left + 22, y), str(k + 1), f_num, (255, 255, 255), "mm")
        _text(d, (left + 70, y), t, f_item, INK, "lm")
    return _done(im)


# ------------------------------------------------------------------ zoomed descriptions

def _side(v):
    return None if v == 50 else (0 if v < 50 else 1)


def zoom_frame(desc_path, rows, you, country_vals):
    src = Image.open(desc_path).convert("RGB")
    kx, ky = src.width / DESC_SIZE[0], src.height / DESC_SIZE[1]
    scale_bg = H / src.height
    bg = src.resize((round(src.width * scale_bg), H), Image.LANCZOS)
    bg = Image.blend(bg, Image.new("RGB", bg.size, (255, 255, 255)), 0.72)
    im = Image.new("RGB", (W, H), (255, 255, 255))
    im.paste(bg, ((W - bg.width) // 2, 0))
    rows = sorted(rows)[:5] or [0]
    crops = []
    for r in rows:
        x0, y0, x1, y1 = DESC_CARDS[r]
        crops.append(src.crop((round(x0 * kx), round(y0 * ky), round(x1 * kx), round(y1 * ky))))
    gap = 26
    natural_w = crops[0].width
    s = min(1.12 * 1602 / natural_w, (W - 80) / natural_w,
            (H - 60 - gap * (len(crops) - 1)) / sum(c.height for c in crops))
    sizes = [(round(c.width * s), round(c.height * s)) for c in crops]
    y = (H - sum(h for _, h in sizes) - gap * (len(crops) - 1)) // 2
    for r, c, (w, h) in zip(rows, crops, sizes):
        x = (W - w) // 2
        shadow = Image.new("L", (w + 60, h + 60), 0)
        ImageDraw.Draw(shadow).rounded_rectangle((30, 34, w + 30, h + 34), radius=14, fill=90)
        shadow = shadow.filter(ImageFilter.GaussianBlur(14))
        im.paste((60, 50, 40), (x - 30, y - 30), shadow)
        im.paste(c.resize((w, h), Image.LANCZOS), (x, y))
        # circle the viewer's end and the country's end
        d = ImageDraw.Draw(im)
        cx0 = DESC_CARDS[r][0] * kx
        cy0 = DESC_CARDS[r][1] * ky
        for side in {_side(you[r]), _side(country_vals[r])} - {None}:
            lx0, ly0, lx1, ly1 = DESC_LABELS[r][side]
            bx0 = x + (lx0 * kx - cx0) * s - 14; bx1 = x + (lx1 * kx - cx0) * s + 14
            by0 = y + (ly0 * ky - cy0) * s - 10; by1 = y + (ly1 * ky - cy0) * s + 10
            d.ellipse((bx0, by0, bx1, by1), outline=ACCENT, width=4)
        y += h + gap
    return im


# ------------------------------------------------------------------ bridging the gaps

def _card_height(d, card, w, f_tip, line_h):
    n = 0
    for tip in card["tips"]:
        n += len(_wrap(d, tip, f_tip, w - 70))
    return 92 + n * line_h + len(card["tips"]) * 12 + 22


def _wrap(d, s, f, width):
    words, lines, cur = s.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) / SS <= width or not cur:
            cur = t
        else:
            lines.append(cur); cur = w
    if cur:
        lines.append(cur)
    return lines


def bridge_frame(cards, title="Bridging the gaps"):
    cards = [c for c in cards if c.get("tips")][:6]
    for size in (25, 23, 21, 19):
        im, d = _canvas()
        f_title, f_head, f_tip = font("bold", 46), font("bold", 30), font("reg", size)
        line_h = size + 9
        top_row, bottom_row = cards[:3], cards[3:]
        w = 590
        h1 = max([_card_height(d, c, w, f_tip, line_h) for c in top_row] or [0])
        h2 = max([_card_height(d, c, w, f_tip, line_h) for c in bottom_row] or [0])
        total = 80 + h1 + (24 + h2 if bottom_row else 0)
        if total <= 1000 or size == 19:
            break
    top = (H - total) // 2
    _text(d, (960, top), title, f_title, INK, "mt")
    for row, y, h in ((top_row, top + 80, h1), (bottom_row, top + 104 + h1, h2)):
        n = len(row)
        x = 960 - (n * w + (n - 1) * 24) / 2
        for c in row:
            d.rounded_rectangle(S(x, y, x + w, y + h), radius=S(14), fill=(255, 255, 255), outline=(227, 221, 212),
                                width=S(2))
            _text(d, (x + 28, y + 26), c["title"], f_head, INK)
            d.rounded_rectangle(S(x + 28, y + 70, x + 98, y + 74), radius=S(2), fill=ACCENT)
            ty = y + 96
            for tip in c["tips"]:
                lines = _wrap(d, tip, f_tip, w - 70)
                d.ellipse(S(x + 30, ty + line_h / 2 - 5, x + 40, ty + line_h / 2 + 5), fill=ACCENT)
                for ln in lines:
                    _text(d, (x + 54, ty), ln, f_tip, INK)
                    ty += line_h
                ty += 12
            x += w + 24
    return _done(im)


# ------------------------------------------------------------------ all frames for a project

def draw_all(values, script, out_dir, desc_path):
    out = pathlib.Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    you, them = values["people"][0]["values"], values["people"][1]["values"]
    country = values.get("country") or values["people"][1]["name"]
    for f in script["frames"]:
        kind = f.get("kind", "chart")
        if kind == "tasks":
            im = tasks_frame(f.get("title", "Common tasks"), f.get("items", []))
        elif kind == "zoom":
            im = zoom_frame(desc_path, f["rows"], you, them)
        elif kind == "bridge":
            im = bridge_frame(f.get("cards", []))
        else:
            im = chart_frame(you, them, country, f["rows"])
        im.save(out / f"{f['id']}.png")
    src = Image.open(desc_path).convert("RGB")
    end = Image.new("RGB", (W, H), (255, 255, 255))
    k = min(W / src.width, H / src.height)
    sm = src.resize((round(src.width * k), round(src.height * k)), Image.LANCZOS)
    end.paste(sm, ((W - sm.width) // 2, (H - sm.height) // 2))
    end.save(out / "descriptions.png")
    return out
