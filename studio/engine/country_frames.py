"""Draw the stills for a one-person country comparison video (1920x1080 PNG).

Frame kinds (from script.json):
  chart   the two profiles (You and the country), with some rows highlighted
  tasks   a numbered list of tasks
  zoom    the dimension descriptions, faded, with the chosen rows lifted out and enlarged ("step" 0-1 animates the
          lift), and none, the viewer's, or both ends circled ("circles")
  desc    the whole descriptions page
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

def tasks_frame(title, items, shown=None):
    """The task list; shown = how many items are visible so far (all when None), so the list builds up.
    Laid out like the example modules: the title near the top, large items well spaced below it."""
    im, d = _canvas()
    f_title, f_item, f_num = font("bold", 50), font("semi", 50), font("bold", 30)
    step = 120 if len(items) <= 5 else 100
    _text(d, (960, 180), title, f_title, INK, "mm")
    d.rounded_rectangle(S(920, 222, 1000, 227), radius=S(2), fill=ACCENT)
    width = max(d.textlength(t, font=f_item) for t in items) / SS + 84
    left = 960 - width / 2
    for k, t in enumerate(items):
        if shown is not None and k >= shown:
            break
        y = 340 + step * k
        d.ellipse(S(left, y - 30, left + 60, y + 30), fill=ACCENT)
        _text(d, (left + 30, y), str(k + 1), f_num, (255, 255, 255), "mm")
        _text(d, (left + 84, y), t, f_item, INK, "lm")
    return _done(im)


# ------------------------------------------------------------------ zoomed descriptions

def _side(v):
    """Which end to circle: none when the placement sits in the middle band (40-60)."""
    return None if 40 <= v <= 60 else (0 if v < 40 else 1)


def zoom_frame(desc_path, rows, you, country_vals, step=1.0, circles="both", title=None, keep_order=False):
    """The descriptions page, faded, with the chosen rows lifted out. step 0 = rows still in place on the page,
    1 = lifted, enlarged and centred (in between for the zoom-in). circles: none, you (the viewer's ends) or both.
    title: a section title over the top (team leader videos); keep_order: stack the rows in the order given."""
    src = Image.open(desc_path).convert("RGB")
    kx, ky = src.width / DESC_SIZE[0], src.height / DESC_SIZE[1]
    k_bg = H / src.height
    bg = src.resize((round(src.width * k_bg), H), Image.LANCZOS)
    bg = Image.blend(bg, Image.new("RGB", bg.size, (255, 255, 255)), 0.72)
    ox = (W - bg.width) // 2
    im = Image.new("RGB", (W, H), (255, 255, 255))
    im.paste(bg, (ox, 0))
    rows = (list(dict.fromkeys(rows)) if keep_order else sorted(rows))[:5] or [0]
    boxes = [(DESC_CARDS[r][0] * kx, DESC_CARDS[r][1] * ky, DESC_CARDS[r][2] * kx, DESC_CARDS[r][3] * ky) for r in rows]
    crops = [src.crop(tuple(round(v) for v in b)) for b in boxes]
    gap = 26
    natural_w = crops[0].width
    top = 140 if title else 30                              # room for the title
    s_end = min(1.12 * 1602 / natural_w, (W - 80) / natural_w,
                (H - top - 30 - gap * (len(crops) - 1)) / sum(c.height for c in crops))
    y_end = top + (H - top - 30 - sum(round(c.height * s_end) for c in crops) - gap * (len(crops) - 1)) / 2
    e = step * step * (3 - 2 * step)                      # ease in and out
    s = k_bg + (s_end - k_bg) * e
    # the faded page behind zooms in with the cards, so the first card's own place on the page stays behind it
    b0 = (DESC_CARDS[rows[0]][0] * kx, DESC_CARDS[rows[0]][1] * ky)
    x0_end, y0_end = (W - crops[0].width * s_end) / 2, y_end
    px = ox + (x0_end - b0[0] * s_end - ox) * e
    py = (y0_end - b0[1] * s_end) * e
    big = src.resize((round(src.width * s), round(src.height * s)), Image.LANCZOS)
    big = Image.blend(big, Image.new("RGB", big.size, (255, 255, 255)), 0.72 + 0.1 * e)
    im = Image.new("RGB", (W, H), (255, 255, 255))
    im.paste(big, (round(px), round(py)))
    if title:   # a clean strip for the title, fading into the page below it
        strip = Image.new("L", (W, 150), 0)
        sd = ImageDraw.Draw(strip)
        for yy in range(150):
            sd.line((0, yy, W, yy), fill=255 if yy < 108 else round(255 * (150 - yy) / 42))
        im.paste((255, 255, 255), (0, 0), strip)

    for r, b, c in zip(rows, boxes, crops):
        w_end, h_end = c.width * s_end, c.height * s_end
        x0, y0 = ox + b[0] * k_bg, b[1] * k_bg                 # where the row sits on the page
        x1, y1 = (W - w_end) / 2, y_end                         # where it ends up
        x, y = x0 + (x1 - x0) * e, y0 + (y1 - y0) * e
        w, h = round(c.width * s), round(c.height * s)
        x, y = round(x), round(y)
        shadow = Image.new("L", (w + 60, h + 60), 0)
        ImageDraw.Draw(shadow).rounded_rectangle((30, 34, w + 30, h + 34), radius=14, fill=round(90 * max(e, 0.35)))
        shadow = shadow.filter(ImageFilter.GaussianBlur(14))
        im.paste((60, 50, 40), (x - 30, y - 30), shadow)
        im.paste(c.resize((w, h), Image.LANCZOS), (x, y))
        d = ImageDraw.Draw(im)
        sides = set()
        if circles in ("you", "both"):
            sides.add(_side(you[r]))
        if circles == "both":
            sides.add(_side(country_vals[r]))
        for side in sides - {None}:
            lx0, ly0, lx1, ly1 = DESC_LABELS[r][side]
            bx0 = x + (lx0 * kx - b[0]) * s - 14; bx1 = x + (lx1 * kx - b[0]) * s + 14
            by0 = y + (ly0 * ky - b[1]) * s - 10; by1 = y + (ly1 * ky - b[1]) * s + 10
            d.ellipse((bx0, by0, bx1, by1), outline=ACCENT, width=4)
        y_end += h_end + gap
    if title:
        big = im.resize((W * SS, H * SS), Image.LANCZOS)
        tf.title_text(ImageDraw.Draw(big), title, SS)
        im = big.resize((W, H), Image.LANCZOS)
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


def bridge_column(cards, title="Bridging the gaps"):
    """Up to three wide cards, one under another: the task on the left, its tips on the right."""
    for size in (26, 24, 22, 20):
        im, d = _canvas()
        f_title, f_head, f_tip = font("bold", 44), font("bold", 32), font("reg", size)
        line_h = size + 12
        x0, x1, split = 200, 1720, 740
        hs = []
        for c in cards:
            n = sum(len(_wrap(d, t, f_tip, x1 - split - 70)) for t in c["tips"])
            hs.append(max(150, 48 + n * line_h))
        total = 90 + sum(hs) + 24 * (len(cards) - 1)
        if total <= 1000 or size == 21:
            break
    y = (H - total) // 2
    _text(d, (960, y), title, f_title, INK, "mt")
    y += 90
    for c, h in zip(cards, hs):
        d.rounded_rectangle(S(x0, y, x1, y + h), radius=S(14), fill=(255, 255, 255), outline=(227, 221, 212), width=S(2))
        _text(d, (x0 + 36, y + h / 2 - 6), c["title"], f_head, INK, "lm")
        d.rounded_rectangle(S(x0 + 36, y + h / 2 + 22, x0 + 96, y + h / 2 + 26), radius=S(2), fill=ACCENT)
        d.line(S(split, y + 24, split, y + h - 24), fill=(227, 221, 212), width=S(2))
        ty = y + (h - sum(len(_wrap(d, t, f_tip, x1 - split - 70)) for t in c["tips"]) * line_h) / 2
        for tip in c["tips"]:
            d.ellipse(S(split + 34, ty + line_h / 2 - 5, split + 44, ty + line_h / 2 + 5), fill=ACCENT)
            for ln in _wrap(d, tip, f_tip, x1 - split - 70):
                _text(d, (split + 58, ty), ln, f_tip, INK)
                ty += line_h
        y += h + 24
    return _done(im)


def bridge_frame(cards, title="Bridging the gaps"):
    cards = [c for c in cards if c.get("tips")][:6]
    if len(cards) <= 3:
        return bridge_column(cards, title)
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
            im = tasks_frame(f.get("title", "Common tasks"), f.get("items", []), f.get("shown"))
        elif kind == "zoom":
            im = zoom_frame(desc_path, f["rows"], you, them, f.get("step", 1.0), f.get("circles", "both"))
        elif kind == "desc":
            im = _desc_full(desc_path)
        elif kind == "bridge":
            im = bridge_frame(f.get("cards", []))
        else:
            im = chart_frame(you, them, country, f["rows"])
        im.save(out / f"{f['id']}.png")
    _desc_full(desc_path).save(out / "descriptions.png")
    return out


def _desc_full(desc_path):
    src = Image.open(desc_path).convert("RGB")
    end = Image.new("RGB", (W, H), (255, 255, 255))
    k = min(W / src.width, H / src.height)
    sm = src.resize((round(src.width * k), round(src.height * k)), Image.LANCZOS)
    end.paste(sm, ((W - sm.width) // 2, (H - sm.height) // 2))
    return end
