#!/usr/bin/env python3
"""Render a run's carousel as slides: PNGs for Instagram and one PDF for a LinkedIn document post.
Three looks, all following a brand theme (brand/themes or your own):
  statement  one sentence per slide, big type, a highlighted phrase, optional photo per slide
  showcase   large outline number, a visual, title and tagline (the collective's company carousel)
  guide      field-guide pages: label, headline, text and points
  python carousel.py out/<run>              writes out/<run>/carousel/slide-01.png ... and out/<run>/carousel.pdf
  python carousel.py out/<run> --size 1:1   square slides (default 4:5, 1080 x 1350)
Write *words* in a headline to highlight them."""
import argparse
import json
import math
import random
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
SIZES = {"4:5": (1080, 1350), "1:1": (1080, 1080)}
DESIGN = {"style": None, "theme": None, "size": "4:5", "logo": "auto", "label": False, "text": "M", "align": "left", "pos": "auto",
          "dashes": True, "counter": True, "motif": True}
LOGO_POS = ("auto", "top-right", "bottom-right", "top-left", "none")


def design_for(car, theme):
    d = dict(DESIGN)
    d.update({k: v for k, v in (car.get("design") or {}).items() if k in DESIGN and v is not None})
    d["style"] = d["style"] if d["style"] in ("statement", "showcase", "guide") else theme.get("carousel_style", "statement")
    d["size"] = d["size"] if d["size"] in SIZES else "4:5"
    if d["logo"] not in LOGO_POS:
        d["logo"] = "auto"
    if d["logo"] == "auto":
        d["logo"] = "top-right" if d["style"] == "statement" else "bottom-right"
    if d["align"] not in ("left", "center"):
        d["align"] = "left"
    return d


def mix(a, b, t):
    return tuple(int(x + (y - x) * t) for x, y in zip(a, b))


class Deck:
    def __init__(self, car, theme, design, assets=None):
        from PIL import Image, ImageDraw, ImageFilter
        from motion import font
        from cengine.themes import rgb
        self.Image, self.Draw, self.Filter, self.font = Image, ImageDraw, ImageFilter, font
        self.car, self.t, self.d = car, theme, design
        self.W, self.H = SIZES[design["size"]]
        self.M = int(self.W * 0.074)
        self.n = len(car["slides"])
        self.c = {k: rgb(v) for k, v in theme["colors"].items() if isinstance(v, str) and v.startswith("#")}
        self.dark = bool(theme.get("dark"))
        self.assets = Path(assets) if assets else None
        self.scale = {"S": 0.86, "M": 1.0, "L": 1.14}.get(design.get("text"), 1.0)
        self.logo = None
        if theme.get("logo_path"):
            try:
                self.logo = Image.open(theme["logo_path"]).convert("RGBA")
            except OSError:
                self.logo = None

    # ------------------------------------------------------------------ text helpers
    def F(self, kind, frac):
        return self.font(kind, max(10, int(self.W * frac)))

    def spaced(self, d, xy, text, f, fill, gap=0.18, right=False, center=False):
        text = text.upper()
        g = f.size * gap
        w = sum(d.textlength(ch, font=f) for ch in text) + g * max(0, len(text) - 1)
        x, y = xy
        if right:
            x -= w
        elif center:
            x -= w / 2
        for ch in text:
            d.text((x, y), ch, font=f, fill=fill)
            x += d.textlength(ch, font=f) + g
        return w

    @staticmethod
    def words(text):
        """[(word, highlighted)] from text with *highlight* marks."""
        out, hi = [], False
        for part in re.split(r"(\*)", text or ""):
            if part == "*":
                hi = not hi
                continue
            toks = part.split()
            if toks and out and part[:1] not in (" ", "\n", "\t") and re.match(r"^[,.;:!?)\u2019'\"]", toks[0]):
                w0, h0 = out[-1]
                out[-1] = (w0 + toks[0], h0)   # punctuation right after a highlight stays on the word
                toks = toks[1:]
            for w in toks:
                out.append((w, hi))
        return out

    def rich_lines(self, d, ws, f, width):
        lines, cur, cw = [], [], 0
        sp = d.textlength(" ", font=f)
        for w, h in ws:
            ww = d.textlength(w, font=f)
            if cur and cw + sp + ww > width:
                lines.append(cur)
                cur, cw = [], 0
            cur.append((w, h, ww))
            cw += (sp if len(cur) > 1 else 0) + ww
        if cur:
            lines.append(cur)
        return lines

    def fit_rich(self, d, text, kind, width, max_lines, start, floor):
        s = start * self.scale
        ws = self.words(text)
        while True:
            f = self.F(kind, s)
            ln = self.rich_lines(d, ws, f, width)
            if len(ln) <= max_lines or s <= floor:
                return f, ln
            s -= 0.003

    def draw_rich(self, d, x, y, lines, f, color, hi_color, lh=1.22, align="left", width=0, marker=None):
        sp = d.textlength(" ", font=f)
        for ln in lines:
            lw = sum(w[2] for w in ln) + sp * (len(ln) - 1)
            cx = x + (width - lw) / 2 if align == "center" else x
            if marker:
                xx = cx
                for k, (_w, h, ww) in enumerate(ln):
                    if h:
                        nxt = k + 1 < len(ln) and ln[k + 1][1]
                        d.rectangle([xx - f.size * 0.06, y + f.size * 0.6, xx + ww + (sp if nxt else 0) + f.size * 0.06, y + f.size * 1.06], fill=marker)
                    xx += ww + sp
            for w, h, ww in ln:
                d.text((cx, y), w, font=f, fill=hi_color if (h and not marker) else color)
                cx += ww + sp
            y += f.size * lh
        return y

    def plain_lines(self, d, text, f, width):
        return self.rich_lines(d, [(w, False) for w in (text or "").replace("*", "").split()], f, width)

    def para(self, d, x, y, text, f, fill, width, lh=1.4, align="left", max_lines=99):
        for line in self.plain_lines(d, text, f, width)[:max_lines]:
            t = " ".join(w[0] for w in line)
            tx = x + (width - d.textlength(t, font=f)) / 2 if align == "center" else x
            d.text((tx, y), t, font=f, fill=fill)
            y += f.size * lh
        return y

    def _pale_accent(self):
        r, g, b = self.c["accent"]
        return (0.299 * r + 0.587 * g + 0.114 * b) > 170

    def on_accent(self):
        return self.c["ink"] if self._pale_accent() else (255, 255, 255)

    def marker(self, on_dark):
        """Pale accents (VentureFactory yellow) on light backgrounds read better as a marker under the words."""
        return self.c["accent"] if (not on_dark and self._pale_accent()) else None

    # ------------------------------------------------------------------ backgrounds, motifs, brand marks
    def base(self, slide, cover_dark=False):
        c = self.c
        top, bot = c["bg"], c["bg2"]
        if cover_dark and not self.dark:
            top = bot = c["ink"]
        im = self.Image.new("RGBA", (self.W, self.H), top + (255,))
        if top != bot:
            g = self.Image.linear_gradient("L").resize((self.W, self.H))
            im = self.Image.composite(self.Image.new("RGBA", im.size, bot + (255,)), im, g)
        photo = slide.get("image") and self.assets and (self.assets / Path(slide["image"]).name)
        if photo and photo.exists():
            try:
                ph = self.Image.open(photo).convert("RGB")
                s = max(self.W / ph.width, self.H / ph.height)
                ph = ph.resize((int(ph.width * s) + 1, int(ph.height * s) + 1), self.Image.LANCZOS)
                l, t = (ph.width - self.W) // 2, (ph.height - self.H) // 2
                return ph.crop((l, t, l + self.W, t + self.H)).convert("RGBA"), True
            except OSError:
                pass
        return im, False

    def shade(self, im, where):
        """Dark gradient over a photo where the text sits, so white text reads."""
        if where in ("middle", "full"):
            g = self.Image.new("L", (self.W, self.H), 175 if where == "middle" else 205)
        else:
            def ramp(v):                                   # clear over the top quarter, solid where the text sits
                t = min(1.0, max(0.0, (v / 255 - 0.12) / 0.45))
                return int(45 + 195 * t * t * (3 - 2 * t))
            g = self.Image.linear_gradient("L").resize((self.W, self.H)).point(ramp)
            if where == "top":
                g = g.transpose(self.Image.FLIP_TOP_BOTTOM)
        base = self.c["bg"] if self.dark else (16, 22, 28)
        im.alpha_composite(self.Image.composite(self.Image.new("RGBA", im.size, base + (255,)), self.Image.new("RGBA", im.size, (0, 0, 0, 0)), g))

    def glow(self, im, xy, r, color, strength=1.0):
        lay = self.Image.new("RGBA", im.size, (0, 0, 0, 0))
        x, y = xy
        self.Draw.Draw(lay).ellipse([x - r, y - r, x + r, y + r], fill=color + (int(210 * strength),))
        im.alpha_composite(lay.filter(self.Filter.GaussianBlur(r * 0.8)))
        self.Draw.Draw(im).ellipse([x - r * 0.3, y - r * 0.3, x + r * 0.3, y + r * 0.3], fill=color + (255,))

    def motif(self, im, box, seed, big=False):
        kind = self.t.get("motif", "none")
        if not self.d.get("motif") or kind == "none":
            return
        x0, y0, x1, y1 = [float(v) for v in box]
        w, h = x1 - x0, y1 - y0
        c, A, A2 = self.c, self.c["accent"], self.c.get("accent2", self.c["accent"])
        line = c["mute"] + (95,)
        lay = self.Image.new("RGBA", im.size, (0, 0, 0, 0))
        d = self.Draw.Draw(lay)
        rnd = random.Random(seed)
        lw = max(2, int(self.W * 0.0025))
        if kind == "network":
            pts = [(x0 + rnd.random() * w, y0 + rnd.random() * h) for _ in range(14 if big else 10)]
            for a in pts:
                for b in sorted(pts, key=lambda b: (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2)[1:4]:
                    d.line([a, b], fill=line, width=lw)
            im.alpha_composite(lay)
            for p in rnd.sample(pts, 4 if big else 3):
                self.glow(im, p, self.W * (0.03 if big else 0.022), A, 0.9)
            return
        if kind == "glowline":
            y = y0 + h * 0.6
            glow = self.Image.new("RGBA", im.size, (0, 0, 0, 0))
            self.Draw.Draw(glow).rectangle([x0, y - 10, x0 + w * 0.6, y + 10], fill=A + (160,))
            im.alpha_composite(glow.filter(self.Filter.GaussianBlur(14)))
            self.Draw.Draw(im).rectangle([x0, y - 3, x0 + w * 0.6, y + 3], fill=A + (255,))
            self.glow(im, (x0 + w * 0.6, y), self.W * 0.018, A)
            return
        if kind == "rings":
            cx, cy = x0 + w * 0.78, y0 + h * 0.55
            for k, r in enumerate((0.05, 0.1, 0.15, 0.2)):
                d.ellipse([cx - self.W * r, cy - self.W * r, cx + self.W * r, cy + self.W * r], outline=A + (210 - k * 45,), width=lw)
            for xx in range(int(x0), int(cx - self.W * 0.05), int(self.W * 0.02)):
                d.ellipse([xx - 3, cy - 3, xx + 3, cy + 3], fill=A + (170,))
            d.ellipse([cx - 12, cy - 12, cx + 12, cy + 12], fill=A + (255,))
            d.ellipse([x0 - 8, cy - 8, x0 + 8, cy + 8], fill=A + (255,))
        elif kind == "steps":
            pts, xx, yy = [], x0, y1 - h * 0.15
            for _ in range(5):
                pts += [(xx, yy), (xx + w * 0.15, yy)]
                xx += w * 0.15
                yy -= h * 0.13
            d.line(pts, fill=c["ink"] + (220,), width=lw + 1)
            for p in pts[1::2][:4]:
                d.ellipse([p[0] - 7, p[1] - 7, p[0] + 7, p[1] + 7], fill=c["ink"] + (255,))
            d.rectangle([xx - w * 0.02, yy - h * 0.02, x1, yy + h * 0.2], fill=A + (255,))
        elif kind == "arc":
            glow = self.Image.new("RGBA", im.size, (0, 0, 0, 0))
            self.Draw.Draw(glow).ellipse([x0 + w * 0.2, y0 + h * 0.4, x1 - w * 0.2, y0 + h * 0.7], fill=A + (120,))
            im.alpha_composite(glow.filter(self.Filter.GaussianBlur(int(self.W * 0.05))))
            d.arc([x0 + w * 0.05, y0 + h * 0.66, x1 - w * 0.05, y0 + h * 1.6], 200, 340, fill=A2 + (255,), width=lw + 2)
        elif kind == "hex":
            def hexa(cx, cy, r, fill=None, outline=None):
                pts = [(cx + r * math.cos(math.pi / 3 * k + math.pi / 6), cy + r * math.sin(math.pi / 3 * k + math.pi / 6)) for k in range(6)]
                d.polygon(pts, fill=fill, outline=outline, width=lw + 1)
            cx, cy, r = x0 + w / 2, y0 + h * 0.25, self.W * 0.035
            hexa(cx, cy, r, fill=A2 + (255,))
            for xx in (cx - w * 0.2, cx, cx + w * 0.2):
                d.line([(cx, cy + r), (cx, cy + h * 0.2), (xx, cy + h * 0.2), (xx, cy + h * 0.36)], fill=A + (230,), width=lw + 1)
                hexa(xx, cy + h * 0.36 + r * 0.8, r * 0.85, outline=A + (255,))
                hexa(xx, cy + h * 0.36 + r * 0.8, r * 0.4, fill=A + (255,))
        elif kind == "chat":
            yy = y0 + h * 0.5
            d.rounded_rectangle([x0, yy, x1, yy + h * 0.22], radius=int(h * 0.11), fill=(255, 255, 255, 250), outline=A + (150,), width=lw)
            d.rounded_rectangle([x0 + w * 0.05, yy + h * 0.075, x0 + w * 0.32, yy + h * 0.09], radius=4, fill=(190, 196, 200, 255))
            d.rounded_rectangle([x0 + w * 0.05, yy + h * 0.12, x0 + w * 0.2, yy + h * 0.135], radius=4, fill=(205, 210, 214, 255))
            r = h * 0.05
            d.ellipse([x1 - w * 0.06 - r, yy + h * 0.11 - r, x1 - w * 0.06 + r, yy + h * 0.11 + r], fill=A + (255,))
        elif kind == "lines":
            yy = y0 + h * 0.62
            for k, (a, b, col) in enumerate(((0.18, 0.82, A2), (0.09, 0.91, A2), (0.0, 1.0, A))):
                d.rectangle([x0 + w * a, yy + k * h * 0.07, x0 + w * b, yy + k * h * 0.07 + (lw + 6 if k == 2 else lw + 3)], fill=col + (255,))
        elif kind == "bars":
            base_y = y1 - h * 0.1
            d.line([(x0, base_y), (x1, base_y)], fill=c["mute"] + (160,), width=lw)
            pts = [(x0, base_y - h * 0.08), (x0 + w * 0.25, base_y - h * 0.12), (x0 + w * 0.5, base_y - h * 0.1), (x0 + w * 0.68, base_y - h * 0.22), (x1 - w * 0.02, base_y - h * 0.62)]
            d.line(pts, fill=A + (220,), width=lw)
            for k in range(5):
                bx = x0 + w * (0.6 + k * 0.08)
                d.rectangle([bx, base_y - h * (0.12 + k * 0.1), bx + w * 0.05, base_y], fill=(A2 if k < 3 else A) + (255,))
        elif kind == "curve":
            pts = [(x0 + w * k / 40, y0 + h * 0.75 - h * 0.28 * math.sin(math.pi * k / 40) ** 1.5) for k in range(41)]
            d.line(pts[20:], fill=c["mute"] + (150,), width=lw)
            d.line(pts[:21], fill=A + (255,), width=lw + 4)
        elif kind == "zigzag":
            d.line([(x0 - self.M, y0 + h * 0.2), (x0 + w * 0.2, y0 + h * 0.05), (x0 + w * 0.5, y0 + h * 0.12), (x1 + self.M, y0 - h * 0.25)], fill=A + (70,), width=lw)
            d.line([(x0 - self.M, y1), (x0 + w * 0.25, y1 - h * 0.15), (x0 + w * 0.55, y1 + h * 0.05), (x1 + self.M, y1 - h * 0.45)], fill=A + (110,), width=lw)
        elif kind == "dots":
            step = int(self.W * 0.037)
            for xx in range(step // 2, self.W, step):
                for yy in range(step // 2, self.H, step):
                    d.ellipse([xx - 1.6, yy - 1.6, xx + 1.6, yy + 1.6], fill=c["mute"] + (70,))
            yy = y0 + h * 0.72
            d.line([(x0, yy), (x0 + w * 0.35, yy), (x0 + w * 0.35, yy - h * 0.08), (x1, yy - h * 0.08)], fill=A + (255,), width=lw + 3)
            d.ellipse([x0 + w * 0.35 - 9, yy - h * 0.04 - 9, x0 + w * 0.35 + 9, yy - h * 0.04 + 9], outline=A + (255,), width=lw, fill=c["bg"] + (255,))
            d.polygon([(x1, yy - h * 0.08), (x1 - 22, yy - h * 0.08 - 14), (x1 - 22, yy - h * 0.08 + 14)], fill=A + (255,))
        im.alpha_composite(lay)

    def wordmark(self, d, x, y, h, on_dark, anchor="left"):
        """Text logo for themes without a logo file: name in ink, suffix in the accent colour (or in an accent box)."""
        wm = self.t.get("wordmark") or {"text": self.t.get("name", "")}
        ink = (255, 255, 255) if on_dark else self.c["ink"]
        text, suf = wm.get("text", ""), wm.get("suffix", "")
        room = self.W - 2 * self.M
        size = max(10, int(h))
        while True:                                       # long names shrink until they fit the slide
            f = self.font("serif" if wm.get("serif") else "bold", size)
            tw = d.textlength(text, font=f)
            pad = f.size * 0.16 if (wm.get("box") and suf) else 0
            sw = d.textlength(suf, font=f) + 2 * pad if suf else 0
            total = tw + sw + (4 if pad else 0)
            if total <= room or size <= 10:
                break
            size = max(10, int(size * room / total) - 1)
        x = x - total if anchor == "right" else (x - total / 2 if anchor == "center" else x)
        d.text((x, y), text, font=f, fill=ink)
        if suf:
            sx = x + tw + (4 if pad else 0)
            if pad:
                d.rectangle([sx, y + f.size * 0.12, sx + sw, y + f.size * 1.16], fill=self.c["accent"])
                d.text((sx + pad, y), suf, font=f, fill=self.on_accent())
            else:
                d.text((sx, y), suf, font=f, fill=self.c["accent"])
        if wm.get("sub"):
            fs = self.font("reg", max(8, int(h * 0.3)))
            col = (190, 198, 206) if on_dark else self.c["mute"]
            sy = y + f.size * 1.3
            if anchor == "right":
                self.spaced(d, (x + total, sy), wm["sub"], fs, col, 0.3, right=True)
            elif anchor == "center":
                self.spaced(d, (x + total / 2, sy), wm["sub"], fs, col, 0.3, center=True)
            else:
                self.spaced(d, (x, sy), wm["sub"], fs, col, 0.3)
        return total

    def brand_mark(self, im, pos, on_dark, h=None):
        if pos == "none":
            return
        h = int(h or self.H * 0.05)
        y = int(self.H * 0.05) if pos.startswith("top") else self.H - int(self.H * 0.065) - h
        if self.logo:
            lg = self.logo.resize((max(1, int(self.logo.width * h / self.logo.height)), h), self.Image.LANCZOS)
            x = self.M if pos.endswith("left") else self.W - self.M - lg.width
            im.alpha_composite(lg, (int(x), int(y)))
        else:
            d = self.Draw.Draw(im)
            if pos.endswith("left"):
                self.wordmark(d, self.M, y, h * 0.6, on_dark)
            else:
                self.wordmark(d, self.W - self.M, y, h * 0.6, on_dark, anchor="right")

    def footer(self, im, i, on_dark, show_domain=True):
        d = self.Draw.Draw(im)
        bg = self.c["bg"] if not on_dark else (20, 26, 32)
        mute = (205, 210, 216) if on_dark else self.c["mute"]
        y = self.H - int(self.H * 0.058)
        x = self.M
        if self.d.get("dashes"):
            seg, gap = self.W * 0.03, self.W * 0.009
            active = self.c["accent"] if (on_dark or not self._pale_accent()) else self.c["ink"]
            for k in range(self.n):
                d.rounded_rectangle([x, y + 8, x + seg, y + 13], radius=3, fill=active if k == i - 1 else mix(mute, bg, 0.45))
                x += seg + gap
            x += self.W * 0.02
        if self.d.get("counter"):
            d.text((x, y + 1), f"{i:02d} / {self.n:02d}", font=self.F("reg", 0.018), fill=mute)
        if show_domain and self.t.get("domain") and self.d["logo"] != "bottom-right":
            f = self.F("semi", 0.023)
            dom = self.t["domain"]
            d.text((self.W - self.M - d.textlength(dom, font=f), y - 4), dom, font=f, fill=(255, 255, 255) if on_dark else self.c["ink"])

    # ------------------------------------------------------------------ statement style
    def statement(self, s, i):
        im, photo = self.base(s)
        on_dark = self.dark or photo
        first, last = i == 1, i == self.n
        pos = self.d["pos"] if self.d["pos"] in ("top", "middle", "bottom") else ("top" if first else ("bottom" if photo else "middle"))
        if photo:
            self.shade(im, pos)
        else:
            area = (self.M, self.H * 0.56, self.W - self.M, self.H * 0.86) if pos == "top" else (self.M, self.H * 0.12, self.W - self.M, self.H * 0.36)
            if pos == "middle":
                area = (self.M, self.H * 0.66, self.W - self.M, self.H * 0.88)
            self.motif(im, area, i * 7 + 3, big=first)
        d = self.Draw.Draw(im)
        ink = (255, 255, 255) if on_dark else self.c["ink"]
        hi = self.c["accent"] if on_dark else self.c.get("hi", self.c["accent"])
        w = self.W - 2 * self.M
        labelled = bool(self.d.get("label") or (first and s.get("label")))
        words = len(s["headline"].replace("*", "").split())
        start = (0.072 if first else 0.064) if words < 14 else (0.06 if words < 22 else 0.052)
        f, ln = self.fit_rich(d, s["headline"], "bold" if first else "semi", w, 7, start, 0.04)
        fb = self.F("reg", 0.031 * self.scale)
        nb = len(self.plain_lines(d, s.get("body", ""), fb, w)) if s.get("body") else 0
        block = len(ln) * f.size * 1.22 + (nb * fb.size * 1.4 + f.size * 0.6 if nb else 0)
        if pos == "top":
            y = self.H * (0.25 if labelled else 0.17)
        elif pos == "bottom":
            y = self.H * 0.83 - block
        else:
            y = (self.H - block) / 2 - (self.H * 0.04 if self.t.get("motif") not in (None, "none") and self.d.get("motif") else 0)
        if labelled:
            lab = (s.get("label") or self.t.get("name", ""))[:40]
            fl = self.F("bold", 0.023)
            ly = y - fl.size * 3.2
            lw = self.spaced(d, (self.M, ly), lab, fl, ink, 0.24)
            d.rectangle([self.M, ly + fl.size * 1.45, self.M + lw, ly + fl.size * 1.45 + 5], fill=self.c["accent"])
        y = self.draw_rich(d, self.M, y, ln, f, ink, hi, 1.22, self.d["align"], w, self.marker(on_dark))
        if nb:
            self.para(d, self.M, y + f.size * 0.6, s["body"], fb, (214, 220, 226) if on_dark else self.c["body"], w, 1.4, self.d["align"])
        if last and self.d["logo"] == "none":
            self.wordmark(d, self.M, self.H * 0.76, self.H * 0.04, on_dark)
        self.brand_mark(im, self.d["logo"], on_dark)
        self.footer(im, i, on_dark)
        return im

    # ------------------------------------------------------------------ showcase style
    def outline_number(self, d, n):
        col = self.c["accent"] if (self.dark or not self._pale_accent()) else mix(self.c["ink"], self.c["bg"], 0.25)
        d.text((self.M - 6, self.H * 0.04), f"{n:02d}", font=self.F("light", 0.17), fill=self.c["bg"],
               stroke_width=max(2, int(self.W * 0.0026)), stroke_fill=col)

    def spaced_lines(self, d, text, f, width, gap):
        """Wrap letter-spaced uppercase text."""
        def wlen(t):
            t = t.upper()
            return sum(d.textlength(ch, font=f) for ch in t) + f.size * gap * max(0, len(t) - 1)
        lines, cur = [], ""
        for w in text.split():
            t = (cur + " " + w).strip()
            if cur and wlen(t) > width:
                lines.append(cur)
                cur = w
            else:
                cur = t
        return lines + ([cur] if cur else [])

    def showcase(self, s, i):
        first, last = i == 1, i == self.n
        on_dark = self.dark
        ink = (255, 255, 255) if on_dark else self.c["ink"]
        w = self.W - 2 * self.M
        if first or last:
            im, _ = self.base({})
            self.motif(im, (self.M, self.H * (0.47 if first else 0.5), self.W - self.M, self.H * (0.72 if first else 0.86)), i * 11, big=True)
            d = self.Draw.Draw(im)
            y = self.H * 0.15
            if self.logo:
                h = int(self.H * 0.1)
                lg = self.logo.resize((int(self.logo.width * h / self.logo.height), h), self.Image.LANCZOS)
                im.alpha_composite(lg, (self.M if first else (self.W - lg.width) // 2, int(y)))
                y += h + self.H * 0.06
            else:
                self.wordmark(d, self.M if first else self.W / 2, y, self.H * 0.055, on_dark, "left" if first else "center")
                y += self.H * 0.14
            if first:
                head = s["headline"].replace("*", "")
                for size in (0.042, 0.038, 0.034, 0.03, 0.027):
                    f = self.F("bold", size * self.scale)
                    ln = self.spaced_lines(d, head, f, w, 0.2)
                    if len(ln) <= 3:
                        break
                for line in ln:
                    lw = self.spaced(d, (self.M, y), line, f, ink, 0.2)
                    d.rectangle([self.M, y + f.size * 1.3, self.M + lw, y + f.size * 1.3 + 5], fill=self.c["accent"])
                    y += f.size * 2.0
                if s.get("body"):
                    fb = self.F("reg", 0.034 * self.scale)
                    self.para(d, self.M, self.H * 0.76, s["body"], fb, (214, 220, 226) if on_dark else self.c["body"], w, 1.35, max_lines=3)
            else:
                f, ln = self.fit_rich(d, s["headline"], "bold", w, 3, 0.05, 0.036)
                y = self.draw_rich(d, self.M, y, ln, f, ink, self.c["accent"], 1.2, "center", w, self.marker(on_dark))
                if s.get("body"):
                    self.para(d, self.M, y + self.H * 0.02, s["body"], self.F("reg", 0.032 * self.scale), (214, 220, 226) if on_dark else self.c["body"], w, 1.35, "center", 3)
            self.footer(im, i, on_dark)
            return im
        im, photo = self.base(s)
        if photo:
            ph = im
            im, _ = self.base({})
            bw, bh = int(self.W * 0.66), int(self.H * 0.31)
            crop = ph.crop(((self.W - bw) // 2, (self.H - bh) // 2, (self.W + bw) // 2, (self.H + bh) // 2))
            mask = self.Image.new("L", (bw, bh), 0)
            self.Draw.Draw(mask).rounded_rectangle([0, 0, bw, bh], radius=int(self.W * 0.04), fill=255)
            im.paste(crop, ((self.W - bw) // 2, int(self.H * 0.25)), mask)
        else:
            self.motif(im, (self.M, self.H * 0.25, self.W - self.M, self.H * 0.6), i * 13, big=True)
        d = self.Draw.Draw(im)
        self.outline_number(d, i - 1)
        # measure the text block first, then sit it above the footer and logo so nothing collides
        f, ln = self.fit_rich(d, s["headline"], "bold", w, 2, 0.054, 0.04)
        fb, bl = None, []
        if s.get("body", "").strip():
            for size in (0.033, 0.03, 0.027):
                fb = self.F("reg", size * self.scale)
                bl = self.plain_lines(d, s["body"], fb, w)
                if len(bl) <= 3:
                    break
        fl = self.F("reg", 0.023)
        need = len(ln) * f.size * 1.15 + (fb.size * 0.25 + min(len(bl), 3) * fb.size * 1.3 if bl else 0) + (fl.size * 1.6 if s.get("label") else 0)
        y = min(self.H * 0.735, self.H * 0.875 - need)
        y = self.draw_rich(d, self.M, y, ln, f, ink, self.c["accent"], 1.15, "left", w, self.marker(on_dark))
        if bl:
            tag = self.c["accent"] if (on_dark or not self._pale_accent()) else self.c["body"]
            y += fb.size * 0.25
            for k, line in enumerate(bl[:3]):
                t = " ".join(x[0] for x in line)
                if k == 2 and len(bl) > 3:
                    t = t.rstrip(".,;:") + "..."
                d.text((self.M, y), t, font=fb, fill=tag)
                y += fb.size * 1.3
        if s.get("label"):
            d.text((self.M, y + fl.size * 0.5), s["label"], font=fl, fill=(190, 198, 206) if on_dark else self.c["mute"])
        self.footer(im, i, on_dark, show_domain=False)
        self.brand_mark(im, "none" if self.d["logo"] == "none" else "bottom-right", on_dark, self.H * 0.04)
        return im

    # ------------------------------------------------------------------ guide style (field guides)
    def guide(self, s, i):
        first, last = i == 1, i == self.n
        cover = first or last
        im, photo = self.base(s, cover_dark=cover)
        on_dark = cover or self.dark or photo
        if photo:
            self.shade(im, "full")
        d = self.Draw.Draw(im)
        ink = (255, 255, 255) if on_dark else self.c["ink"]
        body = (204, 212, 218) if on_dark else self.c["body"]
        w = self.W - 2 * self.M
        A = self.c["accent"]
        if self.d.get("label"):
            self.spaced(d, (self.M, self.H * 0.05), self.t.get("name", ""), self.F("bold", 0.02), ink, 0.2)
        if cover:
            y = self.H * 0.24
            if s.get("label"):
                fl = self.F("bold", 0.0185)
                t = s["label"].upper()[:34]
                ph = int(fl.size * 0.75)
                tw = sum(d.textlength(ch, font=fl) for ch in t) + fl.size * 0.14 * (len(t) - 1)
                d.rounded_rectangle([self.M, y, self.M + tw + fl.size * 2.2, y + fl.size + 2 * ph], radius=4, fill=A)
                self.spaced(d, (self.M + fl.size * 1.1, y + ph - 2), t, fl, self.on_accent(), 0.14)
                y += fl.size + 2 * ph + self.H * 0.035
            f, ln = self.fit_rich(d, s["headline"], "bold", w, 5, 0.082 if first else 0.068, 0.05)
            y = self.draw_rich(d, self.M, y, ln, f, ink, A, 1.12, "left", w) + self.H * 0.02
            if s.get("body"):
                y = self.para(d, self.M, y, s["body"], self.F("reg", 0.033 * self.scale), body, w, 1.4, max_lines=4)
            for p in (s.get("points") or [])[:3]:
                fp = self.F("reg", 0.03)
                d.rectangle([self.M, y + fp.size * 0.4, self.M + fp.size * 0.5, y + fp.size * 0.9], fill=A)
                y = self.para(d, self.M + fp.size * 1.1, y, p, fp, ink, w - fp.size * 1.1, 1.35) + fp.size * 0.3
            gy = max(y + self.H * 0.04, self.H * 0.74)
            d.rectangle([self.M, gy - 3, self.M + w * 0.36, gy + 3], fill=A)
            if last and self.t.get("domain"):
                fb = self.F("bold", 0.032)
                bt = self.t["domain"]
                bw = d.textlength(bt, font=fb) + fb.size * 2
                by = gy + self.H * 0.035
                d.rounded_rectangle([self.M, by, self.M + bw, by + fb.size * 2.2], radius=10, fill=A)
                d.text((self.M + bw / 2, by + fb.size * 1.1), bt, font=fb, fill=self.on_accent(), anchor="mm")
            self.brand_mark(im, "none" if self.d["logo"] == "none" else "bottom-right", True, self.H * 0.05)
            self.footer(im, i, True, show_domain=False)
            return im
        if s.get("label"):
            self.spaced(d, (self.W - self.M, self.H * 0.05), s["label"][:28], self.F("bold", 0.0185), self.c["mute"], 0.18, right=True)
        sq = int(self.W * 0.058)
        top = int(self.H * 0.11)
        d.rectangle([self.M, top, self.M + sq, top + sq], fill=A)
        d.text((self.M + sq / 2, top + sq / 2), f"{i:02d}", font=self.F("bold", 0.024), fill=self.on_accent(), anchor="mm")
        mark = mix(self.c["bg2"], self.c["ink"], 0.06)
        d.text((self.W - self.M * 0.6, self.H - self.H * 0.075), f"{i:02d}", font=self.F("bold", 0.36), fill=mark, anchor="rs")
        y = top + sq + self.H * 0.03
        f, ln = self.fit_rich(d, s["headline"], "bold", w, 4, 0.075, 0.048)
        y = self.draw_rich(d, self.M, y, ln, f, ink, A, 1.14, "left", w, self.marker(on_dark)) + self.H * 0.02
        pts = [p for p in s.get("points", []) if p.strip()][:4]
        fb = self.F("reg", 0.03)
        for bs in (0.042, 0.038, 0.034, 0.031, 0.028, 0.025):
            fb = self.F("reg", bs * self.scale)
            nb = len(self.plain_lines(d, s.get("body", ""), fb, w)) if s.get("body") else 0
            need = nb * fb.size * 1.42 + sum(len(self.plain_lines(d, p, fb, w - fb.size * 3)) * fb.size * 1.36 + fb.size * 1.8 for p in pts)
            if need <= self.H * 0.86 - y:
                break
        if s.get("body"):
            y = self.para(d, self.M, y, s["body"], fb, body, w, 1.42)
        y += self.H * 0.015
        kind = s.get("kind")
        for k, p in enumerate(pts, 1):
            m = re.match(r"^\s*([A-Za-z][\w ]{1,18}):\s*(.+)$", p)
            lab, txt = (m.group(1), m.group(2)) if m else ("", p)
            txt = txt[:1].upper() + txt[1:]
            ix = self.M + (fb.size * 2.3 if kind == "steps" else fb.size * 0.9)
            lines = self.plain_lines(d, txt, fb, self.W - self.M - ix - fb.size * 0.6)
            pad = fb.size * 0.65
            labh = fb.size * 1.25 if lab else 0
            h = len(lines) * fb.size * 1.36 + 2 * pad + labh - fb.size * 0.36
            d.rounded_rectangle([self.M, y, self.W - self.M, y + h], radius=12, fill=self.c["card"])
            if kind == "steps":
                r = fb.size * 0.72
                cx, cy = self.M + pad + r * 0.6, y + pad + fb.size * 0.5
                d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=A)
                d.text((cx, cy), str(k), font=self.font("bold", int(fb.size * 0.8)), fill=self.on_accent(), anchor="mm")
            else:
                d.rectangle([self.M, y + 10, self.M + 7, y + h - 10], fill=A)
            ty = y + pad
            if lab:
                self.spaced(d, (ix, ty), lab, self.F("bold", 0.02), self.c["mute"], 0.16)
                ty += labh
            for line in lines:
                d.text((ix, ty), " ".join(x[0] for x in line), font=fb, fill=ink if on_dark else self.c["ink"])
                ty += fb.size * 1.36
            y += h + (fb.size * 1.1 if kind == "chain" else fb.size * 0.45)
            if kind == "chain" and k < len(pts):
                ax = self.W / 2
                d.polygon([(ax - fb.size * 0.45, y - fb.size * 0.85), (ax + fb.size * 0.45, y - fb.size * 0.85), (ax, y - fb.size * 0.25)], fill=self.c["mute"])
        pos = self.d["logo"] if self.d["logo"] in ("none", "top-left") else "bottom-right"
        self.brand_mark(im, pos, on_dark, self.H * 0.04)
        self.footer(im, i, on_dark, show_domain=False)
        return im

    def render(self, out_dir):
        out_dir.mkdir(parents=True, exist_ok=True)
        for old in out_dir.glob("slide-*.png"):
            old.unlink()
        draw = {"statement": self.statement, "showcase": self.showcase, "guide": self.guide}[self.d["style"]]
        ims = []
        for i, s in enumerate(self.car["slides"], 1):
            s = dict(s, headline=s.get("headline") or " ", body=s.get("body") or "", points=s.get("points") or [])
            im = draw(s, i).convert("RGB")
            im.save(out_dir / f"slide-{i:02d}.png", optimize=True)
            ims.append(im)
        return ims


PREVIEW_LINE = "Most of what a business knows *never makes it into a document.*"


def preview(theme, style=None, line=None, width=432):
    """A cover slide for one brand, as PNG bytes. Used for the brand cards in the dashboard."""
    import io
    style = style if style in ("statement", "showcase", "guide") else theme.get("carousel_style", "statement")
    car = {"title": theme.get("name", ""), "slides": [
        {"kind": "cover", "label": "Field guide" if style == "guide" else "", "headline": line or PREVIEW_LINE,
         "body": "A short line under the headline." if style != "statement" else "", "points": []}]}
    deck = Deck(car, theme, design_for(dict(car, design={"style": style}), theme), Path("."))
    draw = {"statement": deck.statement, "showcase": deck.showcase, "guide": deck.guide}[style]
    im = draw(dict(car["slides"][0]), 1).convert("RGB")
    im = im.resize((width, int(im.height * width / im.width)), deck.Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def render(run_dir, size=None, theme_id=None):
    """Write the slides and the PDF for a run folder. Returns the PDF path."""
    from cengine import themes as TH
    run_dir = Path(run_dir)
    pkg = json.loads((run_dir / "package.json").read_text("utf-8"))
    car = pkg.get("carousel")
    if not car or not car.get("slides"):
        raise SystemExit("This run has no carousel. Make one with the Carousel option.")
    des = dict(car.get("design") or {})
    if size in SIZES:
        des["size"] = size
    if theme_id:
        des["theme"] = theme_id
    theme = TH.get(des.get("theme") or pkg.get("theme") or (pkg.get("options") or {}).get("theme"))
    design = design_for(dict(car, design=des), theme)
    ims = Deck(car, theme, design, run_dir / "carousel" / "assets").render(run_dir / "carousel")
    pdf = run_dir / "carousel.pdf"
    ims[0].save(pdf, "PDF", resolution=144, save_all=True, append_images=ims[1:], title=car.get("title", "Carousel"), author=theme.get("name", ""))
    ims[0].resize((ims[0].width // 2, ims[0].height // 2)).save(run_dir / "carousel-cover.jpg", quality=88)
    print(f"CAROUSEL={pdf}", file=sys.stderr, flush=True)
    return pdf


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run")
    ap.add_argument("--size", choices=list(SIZES))
    ap.add_argument("--theme")
    a = ap.parse_args(argv)
    render(a.run, a.size, a.theme)
    return 0


if __name__ == "__main__":
    sys.exit(main())
