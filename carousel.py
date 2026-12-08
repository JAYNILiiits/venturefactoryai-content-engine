#!/usr/bin/env python3
"""Render a run's carousel as slides: PNGs for Instagram and one PDF for a LinkedIn document post.
Looks like VentureFactory.AI's field guides: dark slate covers, warm paper pages, yellow squares, small spaced-out labels.
  python carousel.py out/<run>              writes out/<run>/carousel/slide-01.png ... and out/<run>/carousel.pdf
  python carousel.py out/<run> --size 1:1   square slides (default 4:5, 1080 x 1350)"""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DARK, DARK2 = (40, 50, 59), (52, 64, 75)
PAPER, CARD, LINE = (247, 245, 239), (238, 235, 226), (222, 218, 207)
INK, BODY, MUTE, SLATE = (28, 37, 44), (58, 69, 78), (112, 124, 134), (88, 101, 111)
YEL, WHITE, PALE = (255, 246, 78), (255, 255, 255), (184, 194, 202)
SIZES = {"4:5": (1080, 1350), "1:1": (1080, 1080)}


def _fonts():
    from motion import font
    return font


class Deck:
    def __init__(self, car, size="4:5", series="", logo=None):
        from PIL import Image, ImageDraw
        self.Image, self.Draw = Image, ImageDraw
        self.font = _fonts()
        self.W, self.H = SIZES.get(size, SIZES["4:5"])
        self.M = int(self.W * 0.078)
        self.car, self.series = car, series
        self.n = len(car["slides"])
        self.logo = None
        if logo and Path(logo).exists():
            self.logo = Image.open(logo).convert("RGBA")

    # -------------------------------------------------------------- text helpers
    def spaced(self, d, xy, text, f, fill, gap=0.16, anchor_right=False):
        text = text.upper()
        g = f.size * gap
        w = sum(d.textlength(c, font=f) for c in text) + g * max(0, len(text) - 1)
        x, y = xy
        if anchor_right:
            x -= w
        for c in text:
            d.text((x, y), c, font=f, fill=fill)
            x += d.textlength(c, font=f) + g
        return w

    def wrap(self, d, text, f, width):
        out = []
        for para in (text or "").split("\n"):
            cur = ""
            for w in para.split():
                t = (cur + " " + w).strip()
                if d.textlength(t, font=f) <= width or not cur:
                    cur = t
                else:
                    out.append(cur)
                    cur = w
            out.append(cur)
        return [x for x in out if x is not None]

    def fit(self, d, text, kind, width, max_lines, start, floor):
        s = start
        while s > floor:
            f = self.font(kind, s)
            ln = self.wrap(d, text, f, width)
            if len(ln) <= max_lines:
                return f, ln
            s -= 3
        f = self.font(kind, floor)
        return f, self.wrap(d, text, f, width)

    def para(self, d, x, y, lines, f, fill, lh=1.38):
        for ln in lines:
            d.text((x, y), ln, font=f, fill=fill)
            y += f.size * lh
        return y

    # -------------------------------------------------------------- frame
    def header(self, d, label, dark):
        y = int(self.H * 0.048)
        f = self.font("bold", int(self.W * 0.0205))
        self.spaced(d, (self.M, y), "VentureFactory.ai", f, WHITE if dark else INK, 0.2)
        if label:
            self.spaced(d, (self.W - self.M, y), label[:28], self.font("bold", int(self.W * 0.0185)), PALE if dark else SLATE, 0.18, anchor_right=True)

    def footer(self, d, i, dark):
        y = self.H - int(self.H * 0.06)
        f = self.font("reg", int(self.W * 0.02))
        left = (self.series or self.car.get("title", ""))[:48]
        d.text((self.M, y), left, font=f, fill=PALE if dark else MUTE)
        t = f"{i:02d} / {self.n:02d}"
        d.text((self.W - self.M - d.textlength(t, font=f), y), t, font=f, fill=PALE if dark else MUTE)
        # swipe progress, a thin yellow bar
        by = self.H - 10
        d.rectangle([0, by, self.W, self.H], fill=DARK2 if dark else LINE)
        d.rectangle([0, by, int(self.W * i / self.n), self.H], fill=YEL)

    def square(self, d, x, y, i, s=None):
        s = s or int(self.W * 0.058)
        d.rectangle([x, y, x + s, y + s], fill=YEL)
        f = self.font("bold", int(s * 0.42))
        d.text((x + s / 2, y + s / 2), f"{i:02d}", font=f, fill=INK, anchor="mm")
        return s

    def pill(self, d, x, y, text, bg=YEL, fg=INK, size=None):
        f = self.font("bold", size or int(self.W * 0.022))
        t = text.upper()
        g = f.size * 0.14
        w = sum(d.textlength(c, font=f) for c in t) + g * (len(t) - 1)
        ph, pw = int(f.size * 0.75), int(f.size * 1.1)
        d.rounded_rectangle([x, y, x + w + 2 * pw, y + f.size + 2 * ph], radius=4, fill=bg)
        self.spaced(d, (x + pw, y + ph - f.size * 0.08), t, f, fg, 0.14)
        return f.size + 2 * ph

    def paste_logo(self, im, x, y, h):
        if not self.logo:
            return
        lg = self.logo.resize((int(self.logo.width * h / self.logo.height), h), self.Image.LANCZOS)
        im.alpha_composite(lg, (int(x), int(y)))

    # -------------------------------------------------------------- slides
    def cover(self, s, i):
        im = self.Image.new("RGBA", (self.W, self.H), DARK + (255,))
        d = self.Draw.Draw(im)
        # soft glow line, the brand motif
        gy = int(self.H * 0.71)
        for k in range(18, 0, -1):
            d.rectangle([self.M, gy - k, self.M + int(self.W * 0.34), gy + k], fill=(DARK[0] + 4 * (18 - k) // 3, DARK[1] + 4 * (18 - k) // 3, DARK[2] + 3 * (18 - k) // 3))
        d.rectangle([self.M, gy - 3, self.M + int(self.W * 0.34), gy + 3], fill=YEL)
        self.header(d, "", True)
        y = int(self.H * 0.25)
        if s.get("label"):
            y += self.pill(d, self.M, y, s["label"][:34]) + int(self.H * 0.035)
        w = self.W - 2 * self.M
        f, ln = self.fit(d, s["headline"], "bold", w, 5, int(self.W * 0.088), int(self.W * 0.056))
        y = self.para(d, self.M, y, ln, f, WHITE, 1.12) + int(self.H * 0.02)
        if s.get("body"):
            fb, lb = self.fit(d, s["body"], "reg", w * 0.92, 3, int(self.W * 0.034), int(self.W * 0.027))
            self.para(d, self.M, y, lb, fb, PALE, 1.4)
        fs = self.font("bold", int(self.W * 0.026))
        sy = gy + int(self.H * 0.05)
        d.text((self.M, sy), "Swipe", font=fs, fill=YEL)
        ax = self.M + d.textlength("Swipe", font=fs) + 18
        d.polygon([(ax, sy + fs.size * 0.22), (ax + fs.size * 0.7, sy + fs.size * 0.6), (ax, sy + fs.size * 0.98)], fill=YEL)
        lh = int(self.H * 0.075)
        self.paste_logo(im, self.W - self.M - lh * 122 / 53, self.H - int(self.H * 0.19), lh)
        self.footer(d, i, True)
        return im

    def cta(self, s, i):
        im = self.Image.new("RGBA", (self.W, self.H), DARK + (255,))
        d = self.Draw.Draw(im)
        self.header(d, s.get("label", ""), True)
        y = int(self.H * 0.2)
        w = self.W - 2 * self.M
        f, ln = self.fit(d, s["headline"], "bold", w, 4, int(self.W * 0.07), int(self.W * 0.05))
        y = self.para(d, self.M, y, ln, f, WHITE, 1.14) + int(self.H * 0.025)
        if s.get("body"):
            fb, lb = self.fit(d, s["body"], "reg", w, 5, int(self.W * 0.034), int(self.W * 0.027))
            y = self.para(d, self.M, y, lb, fb, PALE, 1.42) + int(self.H * 0.02)
        fp = self.font("reg", int(self.W * 0.031))
        for p in s.get("points", [])[:4]:
            d.rectangle([self.M, y + fp.size * 0.35, self.M + fp.size * 0.55, y + fp.size * 0.9], fill=YEL)
            lp = self.wrap(d, p, fp, w - fp.size * 1.4)
            y = self.para(d, self.M + fp.size * 1.2, y, lp, fp, WHITE, 1.35) + fp.size * 0.45
        fb = self.font("bold", int(self.W * 0.034))
        bt = "venturefactory.ai"
        by = max(y + int(self.H * 0.04), int(self.H * 0.66))
        bw = d.textlength(bt, font=fb) + fb.size * 2
        d.rounded_rectangle([self.M, by, self.M + bw, by + fb.size * 2.3], radius=10, fill=YEL)
        d.text((self.M + bw / 2, by + fb.size * 1.15), bt, font=fb, fill=INK, anchor="mm")
        lh = int(self.H * 0.075)
        self.paste_logo(im, self.M, self.H - int(self.H * 0.2), lh)
        self.footer(d, i, True)
        return im

    def page(self, s, i):
        im = self.Image.new("RGBA", (self.W, self.H), PAPER + (255,))
        d = self.Draw.Draw(im)
        self.header(d, s.get("label", ""), False)
        top = int(self.H * 0.115)
        sq = self.square(d, self.M, top, i)
        w = self.W - 2 * self.M
        y = top + sq + int(self.H * 0.03)
        kind = s["kind"]
        if kind == "insight":
            y = int(self.H * 0.3)
            d.rectangle([self.M, y, self.M + 12, y + int(self.H * 0.3)], fill=YEL)
            f, ln = self.fit(d, s["headline"], "bold", w - 50, 6, int(self.W * 0.075), int(self.W * 0.05))
            yy = self.para(d, self.M + 50, y, ln, f, INK, 1.15) + int(self.H * 0.02)
            if s.get("body"):
                fb, lb = self.fit(d, s["body"], "reg", w - 50, 4, int(self.W * 0.034), int(self.W * 0.027))
                self.para(d, self.M + 50, yy, lb, fb, BODY, 1.4)
            self.footer(d, i, False)
            return im
        # a large faint page number fills the corner, like the field guides' chapter marks
        fw = self.font("bold", int(self.W * 0.36))
        d.text((self.W - self.M * 0.6, self.H - self.H * 0.075), f"{i:02d}", font=fw, fill=(236, 232, 221), anchor="rs")
        f, ln = self.fit(d, s["headline"], "bold", w, 4, int(self.W * 0.078), int(self.W * 0.05))
        y = self.para(d, self.M, y, ln, f, INK, 1.14) + int(self.H * 0.022)
        pts = [p for p in s.get("points", []) if p.strip()][:4]
        room = self.H * 0.86 - y
        # body size shrinks until body and points fit the page
        for bs in (0.044, 0.04, 0.036, 0.033, 0.030, 0.027, 0.025):
            fb = self.font("reg", int(self.W * bs))
            lb = self.wrap(d, s.get("body", ""), fb, w) if s.get("body") else []
            need = len(lb) * fb.size * 1.42 + self.points_height(d, kind, pts, fb, w)
            if need <= room:
                break
        if lb:
            y = self.para(d, self.M, y, lb, fb, BODY, 1.42) + int(self.H * 0.022)
        self.points(d, kind, pts, fb, self.M, y, w)
        self.footer(d, i, False)
        return im

    def _split(self, p):
        m = re.match(r"^\s*([A-Za-z][\w ]{1,18}):\s*(.+)$", p)
        return (m.group(1), m.group(2)) if m else ("", p)

    def points_height(self, d, kind, pts, f, w):
        h = 0
        for p in pts:
            lab, txt = self._split(p)
            n = len(self.wrap(d, txt, f, w - f.size * 3.0))
            h += n * f.size * 1.36 + f.size * (1.9 if lab and kind == "compare" else 1.3) + (f.size * 1.1 if kind == "chain" else f.size * 0.45)
        return h

    def points(self, d, kind, pts, f, x, y, w):
        pad = f.size * 0.65
        for k, p in enumerate(pts, 1):
            lab, txt = self._split(p)
            ix = x + (f.size * 2.3 if kind == "steps" else f.size * 0.9)
            txt = txt[:1].upper() + txt[1:]
            lines = self.wrap(d, txt, f, w - (ix - x) - pad)
            lab_h = f.size * 1.25 if (lab and kind == "compare") else 0
            h = len(lines) * f.size * 1.36 + 2 * pad + lab_h - f.size * 0.36
            bg = YEL if (kind == "compare" and k % 2 == 0 and len(pts) == 2) else CARD
            d.rounded_rectangle([x, y, x + w, y + h], radius=12, fill=bg)
            if kind == "steps":
                r = f.size * 0.72
                cx, cy = x + pad + r * 0.6, y + pad + f.size * 0.5
                d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=YEL if bg != YEL else INK)
                d.text((cx, cy), str(k), font=self.font("bold", int(f.size * 0.8)), fill=INK, anchor="mm")
            elif kind != "compare":
                d.rectangle([x, y + 10, x + 7, y + h - 10], fill=YEL if bg != YEL else INK)
            ty = y + pad
            if lab_h:
                self.spaced(d, (ix, ty), lab, self.font("bold", int(f.size * 0.62)), SLATE if bg != YEL else INK, 0.16)
                ty += lab_h
            self.para(d, ix, ty, lines, f, INK if bg == YEL else BODY, 1.36)
            y += h
            if kind == "chain" and k < len(pts):
                ax = x + w / 2
                d.polygon([(ax - f.size * 0.45, y + f.size * 0.25), (ax + f.size * 0.45, y + f.size * 0.25), (ax, y + f.size * 0.85)], fill=SLATE)
                y += f.size * 1.1
            else:
                y += f.size * 0.45
        return y

    def render(self, out_dir):
        out_dir.mkdir(parents=True, exist_ok=True)
        for old in out_dir.glob("slide-*.png"):
            old.unlink()
        ims = []
        for i, s in enumerate(self.car["slides"], 1):
            k = s.get("kind")
            im = self.cover(s, i) if (i == 1 or k == "cover") else self.cta(s, i) if (i == self.n or k == "cta") else self.page(s, i)
            im = im.convert("RGB")
            im.save(out_dir / f"slide-{i:02d}.png", optimize=True)
            ims.append(im)
        return ims


def render(run_dir, size="4:5"):
    """Write the slides and the PDF for a run folder. Returns the PDF path."""
    run_dir = Path(run_dir)
    pkg = json.loads((run_dir / "package.json").read_text("utf-8"))
    car = pkg.get("carousel")
    if not car or not car.get("slides"):
        raise SystemExit("This run has no carousel. Make one with the Carousel option.")
    brand = json.loads((HERE / "brand" / "venturefactory.json").read_text("utf-8"))
    logo = HERE / (brand.get("logo") or {}).get("png", "brand/logo.png")
    deck = Deck(car, size, series=car.get("title", ""), logo=logo)
    ims = deck.render(run_dir / "carousel")
    pdf = run_dir / "carousel.pdf"
    ims[0].save(pdf, "PDF", resolution=144, save_all=True, append_images=ims[1:], title=car.get("title", "Carousel"), author="VentureFactory.AI")
    ims[0].resize((ims[0].width // 2, ims[0].height // 2)).save(run_dir / "carousel-cover.jpg", quality=88)
    print(f"CAROUSEL={pdf}", file=sys.stderr, flush=True)
    return pdf


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run")
    ap.add_argument("--size", default="4:5", choices=list(SIZES))
    a = ap.parse_args(argv)
    sys.path.insert(0, str(HERE))
    render(a.run, a.size)
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(HERE))
    sys.exit(main())
