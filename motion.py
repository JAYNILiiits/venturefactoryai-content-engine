"""VentureFactory.AI Content Engine: motion video. Turns a storyboard into a finished mp4 on ANY computer, no video model needed:
brand-style motion graphics (pale studio, white paper cards on a steel tray, one yellow glow line), animated on-screen text,
captions, a voiceover from the computer's own voice (or Kokoro if render.json has it) and a soft music bed.
  python motion.py out/<run-folder> --aspect 9:16
  python motion.py out/<run-folder> --draft          smaller and faster
Needs: Pillow (pip install pillow) and ffmpeg. Output: <run-folder>/video-9x16.mp4
This is designed motion graphics, not AI-generated footage. For AI footage use render.py with a video model."""
import argparse
import json
import math
import wave
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from cengine import tools  # noqa: E402
import numpy as np  # noqa: E402
INK, SLATE, YEL = (31, 41, 51), (88, 101, 111), (245, 196, 0)
ON_ACC = INK
BRAND = {"mark": "VentureFactory.AI", "name": "VENTUREFACTORY.AI", "domain": "venturefactory.ai", "tagline": "A collective of specialist AI companies", "logo": None}


def use_theme(theme_id):
    """Apply a brand theme to the video: accent colour, logo or name, tagline and web address. VentureFactory.AI keeps its own gold."""
    global YEL, ON_ACC
    try:
        from cengine import themes as TH
        t = TH.get(theme_id)
    except Exception:  # noqa: BLE001
        return
    if not t:
        return
    if t["id"] not in ("venturefactory", "venturefactory-dark"):
        YEL = TH.rgb(t["colors"]["accent"])
        r, g, b = YEL
        ON_ACC = INK if (0.299 * r + 0.587 * g + 0.114 * b) > 150 else (255, 255, 255)
    BRAND.update(mark=t["name"].replace(" (dark)", ""), name=t["name"].replace(" (dark)", "").upper(), domain=t.get("domain") or BRAND["domain"], tagline=t.get("tagline") or BRAND["tagline"], logo=t.get("logo_path"))
FONTS = {"bold": ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
                  "/System/Library/Fonts/HelveticaNeue.ttc", "/usr/share/fonts/opentype/inter/Inter-Bold.otf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"],
         "reg": ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf",
                 "/System/Library/Fonts/HelveticaNeue.ttc", "/usr/share/fonts/opentype/inter/Inter-Regular.otf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"],
         "semi": ["C:/Windows/Fonts/seguisb.ttf", "C:/Windows/Fonts/segoeuib.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
                  "/usr/share/fonts/opentype/inter/Inter-SemiBold.otf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"],
         "light": ["C:/Windows/Fonts/segoeuil.ttf", "C:/Windows/Fonts/segoeuisl.ttf", "/System/Library/Fonts/HelveticaNeue.ttc",
                   "/usr/share/fonts/opentype/inter/Inter-Light.otf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-ExtraLight.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"],
         "serif": ["C:/Windows/Fonts/georgia.ttf", "C:/Windows/Fonts/times.ttf", "/System/Library/Fonts/Supplemental/Georgia.ttf",
                   "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"]}


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def ease(x):
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def lerp(a, b, t):
    return a + (b - a) * t


def font(kind, size):
    from PIL import ImageFont
    for p in FONTS[kind]:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except OSError:
                continue
    return ImageFont.load_default(size=size)


def wrap(text, f, width, draw):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=f) <= width or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    return lines + ([cur] if cur else [])




SR = 44100
WHITE = (252, 252, 253)


def eob(x):  # ease out with a small overshoot
    x = max(0.0, min(1.0, x))
    c1 = 1.70158
    return 1 + (c1 + 1) * (x - 1) ** 3 + c1 * (x - 1) ** 2


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


class Painter:
    """Draws every frame: moving studio background, animated hero objects per beat, kinetic title,
    word-by-word captions, wipe transitions, slow camera push."""

    def __init__(self, W, H, shots, vo_len):
        from PIL import Image, ImageDraw, ImageFilter
        self.W, self.H, self.u = W, H, min(W, H)
        self.vert = H > W
        self.Image, self.Draw, self.Filter = Image, ImageDraw, ImageFilter
        self.shots, self.vo_len, self.n = shots, vo_len, len(shots)
        self.starts = [sum(s["seconds"] for s in shots[:i]) for i in range(len(shots))]
        self.var = [sum(1 for x in shots[:i] if x["beat"] == s["beat"]) for i, s in enumerate(shots)]
        self.total = sum(s["seconds"] for s in shots)
        u = self.u
        self.cw, self.ch = int(u * (0.30 if self.vert else 0.27)), int(u * (0.40 if self.vert else 0.36))
        self.hy = int(H * (0.56 if self.vert else 0.57))
        self.f_cap = font("bold", int(u * (0.05 if self.vert else 0.043)))
        self.f_mark = font("bold", int(u * 0.03))
        self.f_btn = font("bold", int(u * 0.04))
        # static layers
        g = np.linspace(0, 1, H)[:, None, None]
        top, bot = np.array([240, 243, 246]), np.array([208, 215, 222])
        self.bg = Image.fromarray(np.broadcast_to((top + (bot - top) * g).astype("uint8"), (H, W, 3)).copy())
        dt, db = np.array([34, 44, 52]), np.array([18, 24, 30])
        self.bg_dark = Image.fromarray(np.broadcast_to((dt + (db - dt) * g).astype("uint8"), (H, W, 3)).copy())
        self.dark = [s["beat"] in ("turn", "intro", "outro") or (s["beat"] == "payoff" and i % 2 == 0) for i, s in enumerate(shots)]
        self.f_big = font("bold", int(u * 0.075))
        self.f_sm = font("reg", int(u * 0.034))
        self.blob_y = self._blob(YEL, int(u * 0.75), 120)
        self.blob_g = self._blob((150, 170, 190), int(u * 0.9), 80)
        self.grid = self._grid()
        self.vig = self._vignette()
        self.card = {k: self._card(k) for k in ("plain", "check", "gold")}
        self.halo = self._blob(YEL, int(u * 0.5), 200)
        self.star = self._star()
        rng = np.random.default_rng(7)
        self.parts = [(rng.random(), rng.random(), 0.004 + rng.random() * 0.007, 0.02 + rng.random() * 0.05, rng.random() * 6.3) for _ in range(28)]
        self.cache = {}
        self.tagline = BRAND["tagline"]
        self.end_title = "Start with one task"

    # ---------- sprites
    def _blob(self, rgb, r, a):
        Image = self.Image
        im = Image.new("RGBA", (r * 2, r * 2), rgb + (0,))
        y, x = np.ogrid[-r:r, -r:r]
        d = np.sqrt(x * x + y * y) / r
        alpha = (np.clip(1 - d, 0, 1) ** 2 * a).astype("uint8")
        arr = np.zeros((r * 2, r * 2, 4), "uint8")
        arr[..., :3] = rgb
        arr[..., 3] = alpha
        return Image.fromarray(arr, "RGBA")

    def _grid(self):
        Image, Draw = self.Image, self.Draw
        sp = int(self.u * 0.06)
        im = Image.new("RGBA", (self.W + sp * 2, self.H + sp * 2), (0, 0, 0, 0))
        d = Draw.Draw(im)
        for x in range(0, im.width, sp):
            for y in range(0, im.height, sp):
                d.ellipse([x - 1.5, y - 1.5, x + 1.5, y + 1.5], fill=(120, 134, 146, 70))
        self.gsp = sp
        return im

    def _vignette(self):
        r, W, H = self.Image, self.W, self.H
        y, x = np.mgrid[0:H, 0:W]
        d = np.sqrt(((x - W / 2) / (W / 2)) ** 2 + ((y - H / 2) / (H / 2)) ** 2)
        a = (np.clip(d - 0.75, 0, 1) ** 1.6 * 110).astype("uint8")
        arr = np.zeros((H, W, 4), "uint8")
        arr[..., :3] = (40, 52, 64)
        arr[..., 3] = a
        return r.fromarray(arr, "RGBA")

    def _star(self):
        Image, Draw = self.Image, self.Draw
        s = int(self.u * 0.07)
        im = Image.new("RGBA", (s * 2, s * 2), (0, 0, 0, 0))
        d = Draw.Draw(im)
        c = s
        d.polygon([(c, 0), (c + s * 0.14, c - s * 0.14), (s * 2, c), (c + s * 0.14, c + s * 0.14), (c, s * 2), (c - s * 0.14, c + s * 0.14), (0, c), (c - s * 0.14, c - s * 0.14)], fill=YEL + (255,))
        return im.filter(self.Filter.GaussianBlur(0.8))

    def _card(self, kind):
        Image, Draw, Filter = self.Image, self.Draw, self.Filter
        u, cw, ch = self.u, self.cw, self.ch
        pad = int(u * 0.06)
        im = Image.new("RGBA", (cw + 2 * pad, ch + 2 * pad), (0, 0, 0, 0))
        sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
        Draw.Draw(sh).rounded_rectangle([pad, pad + 14, pad + cw, pad + ch + 14], 18, fill=(30, 42, 54, 95))
        im.alpha_composite(sh.filter(Filter.GaussianBlur(int(u * 0.016))))
        d = Draw.Draw(im)
        out = YEL + (255,) if kind == "gold" else (221, 226, 232, 255)
        d.rounded_rectangle([pad, pad, pad + cw, pad + ch], 18, fill=WHITE + (255,), outline=out, width=5 if kind == "gold" else 2)
        d.rounded_rectangle([pad + 16, pad + 18, pad + 16 + cw * 0.22, pad + 18 + cw * 0.22], 10, fill=(31, 41, 51, 255) if kind != "plain" else (214, 220, 227, 255))
        for i in range(4):
            y = pad + int(ch * (0.36 + 0.13 * i))
            d.rounded_rectangle([pad + 16, y, pad + cw - 16 - (30 if i == 3 else 0) - i * 6, y + 9], 4, fill=(226, 231, 236, 255))
        if kind in ("check", "gold"):
            r = int(cw * 0.15)
            cx, cy = pad + cw - r - 4, pad + r + 4
            d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=YEL + (255,))
            d.line([(cx - r * 0.45, cy), (cx - r * 0.1, cy + r * 0.38), (cx + r * 0.5, cy - r * 0.38)], fill=(31, 41, 51, 255), width=max(3, int(r * 0.26)), joint="curve")
        return im

    # ---------- helpers
    def put(self, base, spr, cx, cy, scale=1.0, rot=0.0, alpha=1.0):
        if scale != 1.0:
            spr = spr.resize((max(1, int(spr.width * scale)), max(1, int(spr.height * scale))), self.Image.BILINEAR)
        if rot:
            spr = spr.rotate(rot, resample=self.Image.BICUBIC, expand=True)
        if alpha < 1.0:
            spr = spr.copy()
            spr.putalpha(spr.getchannel("A").point(lambda v: int(v * alpha)))
        base.paste(spr, (int(cx - spr.width / 2), int(cy - spr.height / 2)), spr)

    def ring(self, ov, cx, cy, r, a, w=4):
        if a <= 0:
            return
        d = self.Draw.Draw(ov)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=YEL + (int(a),), width=w)

    def glowline(self, ov, x0, x1, y, prog, w=1.0):
        d = self.Draw.Draw(ov)
        xe = lerp(x0, x1, clamp(prog))
        if xe - x0 < 3:
            return
        for ww, a in ((int(20 * w), 38), (int(12 * w), 90), (int(5 * w), 255)):
            d.line([(x0, y), (xe, y)], fill=YEL + (a,), width=max(2, ww))
        d.ellipse([xe - 9, y - 9, xe + 9, y + 9], fill=tuple(min(255, v + 60) for v in YEL) + (255,))

    # ---------- background
    def background(self, T, dark=False):
        W, H, u = self.W, self.H, self.u
        im = (self.bg_dark if dark else self.bg).copy()
        ox, oy = int(T * 9) % self.gsp, int(T * 14) % self.gsp
        im.paste(self.grid.crop((ox, oy, ox + W, oy + H)), (0, 0), self.grid.crop((ox, oy, ox + W, oy + H)))
        bx = W * (0.5 + 0.28 * math.sin(T * 0.45))
        by = H * (0.42 + 0.14 * math.cos(T * 0.37))
        self.put(im, self.blob_g, W * 0.2 + W * 0.15 * math.cos(T * 0.3), H * 0.75, alpha=0.8)
        self.put(im, self.blob_y, bx, by)
        ov = self.Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = self.Draw.Draw(ov)
        for x, y0, sz, sp, ph in self.parts:
            yy = (y0 - T * sp) % 1.0
            r = sz * u * 1.4
            xx = (x + 0.02 * math.sin(T + ph)) * W
            d.ellipse([xx - r, yy * H - r, xx + r, yy * H + r], fill=YEL + (int(60 + 50 * math.sin(T * 1.7 + ph)),))
        im.paste(ov, (0, 0), ov)
        return im

    # ---------- heroes
    def hero(self, base, beat, t, dur, T):
        W, H, u = self.W, self.H, self.u
        hy = self.hy
        p = t / dur
        ov = self.Image.new("RGBA", (W, H), (0, 0, 0, 0))
        cards = self.card
        cw, ch = self.cw, self.ch
        if beat == "stack":  # cards drop onto a pile and get ticked one by one
            n = 4
            for k in range(n):
                e = eob((t - 0.15 - k * 0.32) / 0.5)
                if e <= 0:
                    continue
                y = lerp(-H * 0.2, hy + ch * 0.32 - k * ch * 0.2, e)
                done = t > 0.9 + k * 0.32 + 0.5
                self.put(base, cards["check" if done else "plain"], W / 2 + (k % 2 * 2 - 1) * cw * 0.08, y, scale=0.82, rot=(k % 2 * 2 - 1) * 5 * (1 - e) + (k - 1.5) * 2)
            self.glowline(ov, W * 0.15, W * 0.85, hy + ch * 0.78, ease((t - 0.4) / max(0.5, dur - 1.4)), 0.8)
            base.paste(ov, (0, 0), ov)
            return
        if beat == "compare":  # before (grey, crowded) vs after (one clear gold card)
            e = ease((t - 0.2) / 0.6)
            d = self.Draw.Draw(ov)
            d.rounded_rectangle([W * 0.5 - 2, hy - ch * 0.8, W * 0.5 + 2, hy + ch * 0.8], 2, fill=(160, 172, 184, int(180 * e)))
            base.paste(ov, (0, 0), ov)
            for k in range(5):
                self.put(base, cards["plain"], W * 0.25 + math.sin(k * 2.1) * cw * 0.3, hy + math.cos(k * 1.7) * ch * 0.25, scale=0.5, rot=k * 13 - 25 + math.sin(T * 2 + k) * 3, alpha=0.75)
            e2 = eob((t - 0.6) / 0.6)
            if e2 > 0:
                self.put(base, self.halo, W * 0.75, hy, scale=0.6 * e2, alpha=clamp(e2))
                self.put(base, cards["gold"], W * 0.75, hy + math.sin(T * 2.2) * u * 0.006, scale=lerp(0.4, 0.82, e2))
            return
        if beat == "hook":
            for k in range(3):
                rp = ((t * 0.9 - k * 0.3) % 1.0)
                self.ring(ov, W / 2, hy, u * 0.12 + rp * u * 0.5, (1 - rp) * 130)
            base.paste(ov, (0, 0), ov)
            tg = [(-0.30 * W, 14, -13), (0, -16, 0), (0.30 * W, 14, 13)]
            fr = [(-W, 0, -50), (0, H * 0.6, 20), (W, 0, 50)]
            order = [0, 2, 1]
            for idx in order:
                e = eob((t - 0.1 * order.index(idx)) / 0.7)
                x = lerp(W / 2 + fr[idx][0], W / 2 + tg[idx][0], e)
                y = lerp(hy + fr[idx][1], hy + tg[idx][1], e) + math.sin(T * 2.2 + idx) * u * 0.009
                self.put(base, cards["plain"] if idx != 1 else cards["check"], x, y, scale=lerp(0.7, 1.0, clamp(e)), rot=lerp(fr[idx][2], tg[idx][2], e))
            return
        if beat == "setup":
            sp = cw * 1.42
            off = (t * u * 0.32) % sp
            n = int(W / sp) + 3
            for k in range(-1, n):
                x = k * sp - off + sp * 0.5
                ready = x < W * 0.5 - sp * 0.3
                self.put(base, cards["check" if ready else "plain"], x, hy, scale=0.92)
            self.glowline(ov, 0, W, hy + ch * 0.1, ease(p * 1.6), 1.0)
            base.paste(ov, (0, 0), ov)
            return
        if beat == "turn":
            e = eob((p - 0.12) / 0.5)
            self.put(base, self.halo, W / 2, hy, scale=0.5 + e * 0.9, alpha=clamp(e))
            for k, dx in enumerate((-1.6, -0.8, 0.8, 1.6)):
                x = W / 2 + dx * cw * lerp(1.0, 1.15, e) * 0.78
                y = hy + (abs(dx) * 5) * e
                self.put(base, cards["plain"], x, y, scale=lerp(0.9, 0.7, e), rot=dx * 4 * e, alpha=lerp(1.0, 0.55, e))
            self.put(base, cards["gold"], W / 2, hy - e * u * 0.05 + math.sin(T * 2.4) * u * 0.006, scale=lerp(0.95, 1.25, e))
            for k in range(2):
                rp = clamp((p - 0.2 - k * 0.12) / 0.5)
                self.ring(ov, W / 2, hy, u * 0.1 + rp * u * 0.55, (1 - rp) * 160 * (rp > 0))
            base.paste(ov, (0, 0), ov)
            return
        if beat == "payoff":
            e = eob(p * 1.5)
            self.put(base, self.halo, W / 2, hy - e * u * 0.04, scale=0.9 + 0.1 * math.sin(T * 3), alpha=clamp(e))
            d = self.Draw.Draw(ov)
            for k in range(14):
                a = T * 0.35 + k * math.tau / 14
                r1, r2 = u * 0.18, u * (0.62 + 0.04 * math.sin(T * 2 + k))
                d.polygon([(W / 2 + math.cos(a) * r1, hy + math.sin(a) * r1), (W / 2 + math.cos(a + 0.07) * r2, hy + math.sin(a + 0.07) * r2),
                           (W / 2 + math.cos(a - 0.07) * r2, hy + math.sin(a - 0.07) * r2)], fill=YEL + (int(48 * clamp(e)),))
            base.paste(ov, (0, 0), ov)
            self.put(base, cards["gold"], W / 2, hy - e * u * 0.05 + math.sin(T * 2.2) * u * 0.008, scale=lerp(0.9, 1.3, e), rot=math.sin(T * 1.6) * 2)
            for k in range(9):
                a = T * 0.8 + k * math.tau / 9
                rr = u * (0.30 + 0.07 * (k % 3))
                tw = 0.5 + 0.5 * math.sin(T * 5 + k * 1.7)
                self.put(base, self.star, W / 2 + math.cos(a) * rr * 1.25, hy + math.sin(a) * rr, scale=0.45 + 0.6 * tw, alpha=clamp(e) * (0.4 + 0.6 * tw))
            return
        # cta
        e = eob(p * 2.0)
        self.put(base, self.halo, W / 2, hy - u * 0.04, scale=0.8, alpha=0.8 * clamp(e))
        self.put(base, cards["gold"], W / 2, hy - u * 0.08 + math.sin(T * 2.2) * u * 0.008, scale=lerp(0.7, 1.12, e))
        bw, bh = int(u * 0.64), int(u * 0.11)
        pulse = 1 + 0.035 * math.sin(T * 5.5)
        spr = self.Image.new("RGBA", (bw + 40, bh + 40), (0, 0, 0, 0))
        d = self.Draw.Draw(spr)
        d.rounded_rectangle([20, 20, 20 + bw, 20 + bh], bh // 2, fill=YEL + (255,))
        d.text((20 + bw / 2, 20 + bh / 2), BRAND["domain"], font=self.f_btn, fill=ON_ACC + (255,), anchor="mm")
        self.put(base, spr, W / 2, hy + ch * 0.62, scale=pulse * clamp(e * 1.2, 0.01), alpha=clamp(e * 1.5))

    # ---------- text
    def title_layout(self, txt):
        key = ("t", txt)
        if key in self.cache:
            return self.cache[key]
        W, u = self.W, self.u
        probe = self.Draw.Draw(self.Image.new("RGB", (4, 4)))
        words = txt.split()
        size = int(u * (0.108 if self.vert else 0.09))
        while True:
            f = font("bold", size)
            lines, cur = [], []
            for w in words:
                trial = " ".join(cur + [w])
                if probe.textlength(trial, font=f) <= W * 0.86 or not cur:
                    cur.append(w)
                else:
                    lines.append(cur)
                    cur = [w]
            lines.append(cur)
            if len(lines) <= 3 or size < u * 0.05:
                break
            size = int(size * 0.9)
        space = probe.textlength(" ", font=f)
        lay, hi = [], max(range(len(words)), key=lambda i: len(words[i].strip(".,!?")) if len(words[i].strip(".,!?")) >= 4 else 0, default=0)
        k = 0
        for ln in lines:
            ws = [probe.textlength(w, font=f) for w in ln]
            tot = sum(ws) + space * (len(ln) - 1)
            x = (W - tot) / 2
            row = []
            for w, wd in zip(ln, ws):
                row.append((w, x, wd, k == hi))
                x += wd + space
                k += 1
            lay.append(row)
        self.cache[key] = (f, lay, size)
        return self.cache[key]

    def title(self, base, txt, t, dur, dark=False):
        if not txt:
            return
        ink = (255, 255, 255) if dark else INK
        f, lay, size = self.title_layout(txt)
        W, H = self.W, self.H
        lh = size * 1.2
        y0 = H * (0.17 if self.vert else 0.2) - lh * (len(lay) - 1) / 2
        out = clamp((dur - t) / 0.3)
        ov = self.Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = self.Draw.Draw(ov)
        k = 0
        for r, row in enumerate(lay):
            cy = y0 + r * lh
            for w, x, wd, hi in row:
                st = 0.12 + k * 0.17
                e = eob((t - st) / 0.38)
                k += 1
                if e <= 0:
                    continue
                if hi:
                    bar = ease((t - st - 0.1) / 0.45)
                    d.rounded_rectangle([x - 8, cy - size * 0.02, x - 8 + (wd + 16) * bar, cy + size * 0.84], 8, fill=YEL + (int(255 * out),))
                tmp = self.Image.new("RGBA", (int(wd + size), int(size * 1.6)), (0, 0, 0, 0))
                self.Draw.Draw(tmp).text((tmp.width / 2, tmp.height / 2), w, font=f, fill=(ON_ACC if hi else ink) + (255,), anchor="mm")
                sc = lerp(0.55, 1.0, clamp(e)) if e < 1 else 1.0 + max(0, 0.05 * math.sin(clamp(e - 1, 0, 1) * 3))
                tmp = tmp.resize((max(1, int(tmp.width * sc)), max(1, int(tmp.height * sc))), self.Image.BILINEAR)
                tmp.putalpha(tmp.getchannel("A").point(lambda v: int(v * clamp(e * 1.8) * out)))
                ov.alpha_composite(tmp, (max(0, int(x + wd / 2 - tmp.width / 2)), max(0, int(cy + size * 0.4 - tmp.height / 2 + (1 - clamp(e)) * size * 0.35))))
        base.paste(ov, (0, 0), ov)

    def captions(self, base, si, t):
        sh = self.shots[si]
        words = sh["voiceover"].split()
        if not words:
            return
        d0, dl = 0.35, self.vo_len[si]
        if t < d0 or t > d0 + dl + 0.4:
            return
        wts = [len(w) + 2.5 for w in words]
        tot, acc, times = sum(wts), 0.0, []
        for w in wts:
            times.append(d0 + dl * acc / tot)
            acc += w
        cur = max(i for i, x in enumerate(times) if x <= t) if t >= times[0] else 0
        size = self.vert and 4 or 6
        c0 = cur // size * size
        chunk = words[c0:c0 + size]
        W, H, u = self.W, self.H, self.u
        probe = self.Draw.Draw(self.Image.new("RGB", (4, 4)))
        f = self.f_cap
        sp = probe.textlength(" ", font=f) * 1.1
        ws = [probe.textlength(w, font=f) for w in chunk]
        lines, row, rw = [], [], 0
        for i, (w, wd) in enumerate(zip(chunk, ws)):
            if row and rw + wd > W * 0.84:
                lines.append(row)
                row, rw = [], 0
            row.append((c0 + i, w, wd))
            rw += wd + sp
        lines.append(row)
        lh = f.size * 1.5
        yb = H * (0.80 if self.vert else 0.84) - lh * (len(lines) - 1) / 2
        ov = self.Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = self.Draw.Draw(ov)
        pop = eob((t - times[min(cur, len(times) - 1)]) / 0.18)
        for r, row in enumerate(lines):
            tw = sum(x[2] for x in row) + sp * (len(row) - 1)
            x = (W - tw) / 2
            cy = yb + r * lh
            d.rounded_rectangle([(W - tw) / 2 - u * 0.03, cy - lh * 0.5, (W + tw) / 2 + u * 0.03, cy + lh * 0.5], int(u * 0.03), fill=(255, 255, 255, 225))
            for i, w, wd in row:
                if i == cur:
                    s = 1.0 + 0.06 * (1 - clamp(pop))
                    d.rounded_rectangle([x - 8, cy - lh * 0.4 * s, x + wd + 8, cy + lh * 0.4 * s], int(u * 0.022), fill=YEL + (255,))
                d.text((x, cy), w, font=f, fill=ON_ACC + (255,), anchor="lm")
                x += wd + sp
        base.paste(ov, (0, 0), ov)

    # ---------- frame
    def zoom(self, im, s):
        if s <= 1.0005:
            return im
        W, H = self.W, self.H
        return im.transform((W, H), self.Image.AFFINE, (1 / s, 0, W / 2 - W / (2 * s), 0, 1 / s, H / 2 - H / (2 * s)), resample=self.Image.BILINEAR)

    def _logo(self):
        """The company logo (brand/logo.png), sized for the intro card. None if missing."""
        if not hasattr(self, "_lg"):
            self._lg = None
            p = Path(BRAND["logo"]) if BRAND.get("logo") else None
            if p and p.exists():
                lg = self.Image.open(p).convert("RGBA")
                h = int(self.u * (0.13 if self.vert else 0.15))
                self._lg = lg.resize((int(lg.width * h / lg.height), h), self.Image.LANCZOS)
        return self._lg

    def bookend(self, kind, t, dur, gT):
        """Branded intro sting and end card."""
        W, H, u = self.W, self.H, self.u
        im = self.background(gT, True)
        ov = self.Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = self.Draw.Draw(ov)
        if kind == "intro":
            e = ease(t / 0.9)
            self.glowline(ov, W * 0.12, W * 0.88, H * 0.53, e, 1.2)
            a = int(255 * clamp((t - 0.35) / 0.5) * clamp((dur - t) / 0.35))
            logo = self._logo()
            if logo is not None:
                lg = logo.copy()
                lg.putalpha(lg.getchannel("A").point(lambda v: v * a // 255))
                im.paste(lg, (int(W / 2 - lg.width / 2), int(H * 0.53 - lg.height - self.u * 0.04)), lg)
            else:
                d.text((W / 2, H * 0.47), BRAND["name"], font=self.f_big, fill=(255, 255, 255, a), anchor="mm")
            d.text((W / 2, H * 0.58), self.tagline, font=self.f_sm, fill=(170, 182, 192, a), anchor="mm")
        else:
            e = eob(t / 0.8)
            self.put(im, self.halo, W / 2, H * 0.42, scale=0.9, alpha=0.7 * clamp(e))
            self.put(im, self.card["gold"], W / 2, H * 0.42 + math.sin(gT * 2) * u * 0.006, scale=lerp(0.6, 1.0, e))
            a = int(255 * clamp((t - 0.4) / 0.5))
            lines = wrap(self.end_title, self.f_big, W * 0.84, d)[:2]
            for k, ln in enumerate(lines):
                d.text((W / 2, H * 0.63 + k * self.f_big.size * 1.15), ln, font=self.f_big, fill=(255, 255, 255, a), anchor="mm")
            bw, bh = int(u * 0.56), int(u * 0.1)
            y = H * 0.63 + len(lines) * self.f_big.size * 1.15 + bh * 0.4
            d.rounded_rectangle([W / 2 - bw / 2, y, W / 2 + bw / 2, y + bh], bh // 2, fill=YEL + (a,))
            d.text((W / 2, y + bh / 2), BRAND["domain"], font=self.f_btn, fill=ON_ACC + (a,), anchor="mm")
        im.paste(ov, (0, 0), ov)
        im.paste(self.vig, (0, 0), self.vig)
        return im

    def frame(self, si, t, gT):
        sh = self.shots[si]
        dur = sh["seconds"]
        W, H, u = self.W, self.H, self.u
        if sh["beat"] in ("intro", "outro"):
            return self.bookend(sh["beat"], t, dur, gT)
        dk = self.dark[si]
        im = self.background(gT, dk)
        b = sh["beat"]
        if self.var[si] % 2 == 1 and b in ("setup", "turn", "hook", "payoff"):
            b = {"setup": "stack", "turn": "compare", "hook": "stack", "payoff": "compare"}[b]
        self.hero(im, b, t, dur, gT)
        self.title(im, sh["on_screen_text"].strip(), t, dur, dk)
        im = self.zoom(im, 1.0 + 0.045 * (t / dur) + 0.07 * (1 - ease(t / 0.45)))
        im.paste(self.vig, (0, 0), self.vig)
        self.captions(im, si, t)
        d = self.Draw.Draw(im)
        d.rectangle([0, 0, W * (self.starts[si] + t) / self.total, max(4, int(u * 0.007))], fill=YEL)
        d.text((W / 2, H * 0.958), BRAND.get("mark") or BRAND["name"].title(), font=self.f_mark, fill=(150, 162, 172) if dk else SLATE, anchor="mm")
        if t < 0.34:  # yellow wipe between scenes
            q = t / 0.34
            ov = self.Image.new("RGBA", (W, H), (0, 0, 0, 0))
            dd = self.Draw.Draw(ov)
            x = lerp(-W * 0.4, W * 1.25, ease(q))
            dd.polygon([(x - W * 0.35, 0), (x + W * 0.1, 0), (x - W * 0.05, H), (x - W * 0.5, H)], fill=YEL + (int(255 * (1 - q * q)),))
            dd.polygon([(x - W * 0.5, 0), (x - W * 0.35, 0), (x - W * 0.5, H), (x - W * 0.65, H)], fill=(255, 255, 255, int(200 * (1 - q))))
            im.paste(ov, (0, 0), ov)
        return im


# ------------------------------------------------------------------ audio
def _run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def duration(path):
    r = _run(["ffmpeg", "-i", str(path)])  # ffprobe is not always installed; ffmpeg prints the duration
    import re
    g = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr or "")
    return int(g.group(1)) * 3600 + int(g.group(2)) * 60 + float(g.group(3)) if g else 0.0


PREFS_FILE = HERE / "state" / "render_prefs.json"
DEFAULT_PREFS = {"voice": "auto", "speed": 1.0, "voice_on": True, "music": True}


def load_prefs():
    p = dict(DEFAULT_PREFS)
    try:
        p.update(json.loads(PREFS_FILE.read_text("utf-8")))
    except (OSError, ValueError):
        pass
    p["speed"] = max(0.8, min(1.25, float(p.get("speed") or 1.0)))
    return p


def save_prefs(p):
    PREFS_FILE.parent.mkdir(exist_ok=True)
    clean = {"voice": str(p.get("voice", "auto"))[:80], "speed": max(0.8, min(1.25, float(p.get("speed", 1.0)))),
             "voice_on": bool(p.get("voice_on", True)), "music": bool(p.get("music", True))}
    PREFS_FILE.write_text(json.dumps(clean), "utf-8")
    return clean


PREFIX = {"af": "US female", "am": "US male", "bf": "UK female", "bm": "UK male"}


# Kokoro's own quality grades (hexgrad/Kokoro-82M VOICES.md). Voices graded D or lower are hidden.
GRADE = {"af_heart": "A", "af_bella": "A-", "af_nicole": "B-", "bf_emma": "B-", "af_aoede": "C+", "af_kore": "C+", "af_sarah": "C+", "am_fenrir": "C+",
         "am_michael": "C+", "am_puck": "C+", "af_alloy": "C", "af_nova": "C", "bf_isabella": "C", "bm_fable": "C", "bm_george": "C", "af_sky": "C-"}
ORDER = ["A", "A-", "B-", "C+", "C", "C-"]


def list_voices():
    """Voices this computer can use right now: natural (Kokoro) when installed, best first, plus the system voices."""
    out = []
    d = HERE / "state" / "voice" / "voices-v1.0.bin"
    if voice_engine() == "kokoro" and d.exists():
        try:
            have = set(np.load(str(d), allow_pickle=True).files)
            for n in sorted((x for x in have if x in GRADE), key=lambda x: (ORDER.index(GRADE[x]), x)):
                out.append({"id": "kokoro:" + n, "label": f"{n[3:].title()} ({PREFIX[n[:2]]}), natural" + (", top pick" if GRADE[n] in ("A", "A-") else "")})
        except Exception:  # noqa: BLE001
            pass
    try:
        if sys.platform == "win32":
            r = _run(["powershell", "-NoProfile", "-Command", "Add-Type -AssemblyName System.Speech; (New-Object System.Speech.Synthesis.SpeechSynthesizer).GetInstalledVoices()|Where-Object{$_.Enabled}|ForEach-Object{$_.VoiceInfo.Name+'|'+$_.VoiceInfo.Culture.Name}"])
            for ln in r.stdout.splitlines():
                if "|" in ln and ln.split("|")[1].startswith("en"):
                    out.append({"id": "system:" + ln.split("|")[0].strip(), "label": ln.split("|")[0].strip() + " (this computer)"})
        elif sys.platform == "darwin" and shutil.which("say"):
            for ln in _run(["say", "-v", "?"]).stdout.splitlines():
                if " en_" in ln:
                    nm = ln.split(" en_")[0].strip()
                    out.append({"id": "system:" + nm, "label": nm + " (this computer)"})
    except Exception:  # noqa: BLE001
        pass
    return out


_KOKORO = {}


def _kokoro(text, out_wav, voice, speed=1.0):
    """Natural voice. Needs `pip install kokoro-onnx` and the model files in state/voice (the dashboard's 'Get natural voice' button)."""
    d = HERE / "state" / "voice"
    m, v = d / "kokoro-v1.0.int8.onnx", d / "voices-v1.0.bin"
    if not (m.exists() and v.exists()):
        return None
    try:
        if "k" not in _KOKORO:
            from kokoro_onnx import Kokoro
            _KOKORO["k"] = Kokoro(str(m), str(v))
        samples, sr = _KOKORO["k"].create(text, voice=voice, speed=speed, lang="en-gb" if voice[:1] == "b" else "en-us")
        a = (np.clip(np.asarray(samples, dtype="float32"), -1, 1) * 32767).astype("<i2")
        with wave.open(str(out_wav), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(int(sr))
            w.writeframes(a.tobytes())
        return out_wav
    except Exception as e:  # noqa: BLE001
        log("  natural voice failed, using the system voice:", str(e)[:120])
        return None


def voice_engine():
    d = HERE / "state" / "voice"
    try:
        import kokoro_onnx  # noqa: F401
        if (d / "kokoro-v1.0.int8.onnx").exists() and (d / "voices-v1.0.bin").exists():
            return "kokoro"
    except ImportError:
        pass
    return "system"


def tts(text, out_wav, tmp, prefs=None):
    """Voiceover. Order: fake (tests) > Kokoro from render.json > Kokoro natural voice > the computer's own voice."""
    if os.environ.get("VF_FAKE_TTS"):
        n = int(SR * max(1.0, len(text.split()) * 0.36))
        t = np.arange(n) / SR
        a = (np.sin(2 * np.pi * (140 + 30 * np.sin(t * 3)) * t) * (0.5 + 0.5 * np.sin(t * 9)) ** 2 * 0.4 * 32767).astype("<i2")
        with wave.open(str(out_wav), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(a.tobytes())
        return out_wav
    try:
        import render as R
        cfg = json.loads((HERE / "render.json").read_text("utf-8"))
        k = R.os_tools(cfg).get("kokoro", {})
        if R.usable(k):
            if R.run(R.fill(k["cmd"], text=text, voice=k.get("voice", "af_sarah"), out=out_wav), False, cwd=R.expand(k.get("workdir") or "") or None) == 0 and Path(out_wav).exists():
                return out_wav
    except Exception:  # noqa: BLE001
        pass
    prefs = prefs or load_prefs()
    pv, speed = prefs["voice"], prefs["speed"]
    if pv.startswith("kokoro:") or (pv == "auto" and voice_engine() == "kokoro"):
        if voice_engine() == "kokoro" and _kokoro(text, out_wav, pv.split(":", 1)[1] if ":" in pv else "af_heart", speed):
            return out_wav
    sysname = pv.split(":", 1)[1] if pv.startswith("system:") else ""
    if sys.platform == "win32":
        ps = ("Add-Type -AssemblyName System.Speech; $s=New-Object System.Speech.Synthesis.SpeechSynthesizer; "
              "$v=$s.GetInstalledVoices()|Where-Object{$_.Enabled -and $_.VoiceInfo.Culture.Name -like 'en-*'}|Select-Object -ExpandProperty VoiceInfo; "
              "if($env:VF_VOICE){$s.SelectVoice($env:VF_VOICE)}else{$p=$v|Where-Object{$_.Name -match 'Zira|Aria|Jenny|Natural'}|Select-Object -First 1; if($p){$s.SelectVoice($p.Name)}}; "
              "$s.Rate=[int]$env:VF_RATE; $s.SetOutputToWaveFile($env:VF_OUT); $s.Speak($env:VF_TEXT); $s.Dispose()")
        _run(["powershell", "-NoProfile", "-Command", ps], env=dict(os.environ, VF_OUT=str(out_wav), VF_TEXT=text, VF_VOICE=sysname, VF_RATE=str(max(-10, min(10, round((speed - 1) * 12))))))
    elif sys.platform == "darwin" and shutil.which("say"):
        voice = sysname or "Samantha"
        vl = _run(["say", "-v", "?"]).stdout if not sysname else ""
        for pref in ("(Premium)", "(Enhanced)"):
            for ln in vl.splitlines():
                if "en_US" in ln and pref in ln.split("en_US")[0]:
                    voice = ln.split("en_US")[0].strip()
                    break
            else:
                continue
            break
        aiff = Path(tmp) / "say.aiff"
        _run(["say", "-v", voice, "-r", str(int(170 * speed)), "-o", str(aiff), text])
        _run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(aiff), str(out_wav)])
    else:
        exe = shutil.which("espeak-ng") or shutil.which("espeak")
        if exe:
            _run([exe, "-s", str(int(150 * speed)), "-w", str(out_wav), text])
    return out_wav if Path(out_wav).exists() and Path(out_wav).stat().st_size > 1000 else None


def read_wav(path):
    with wave.open(str(path), "rb") as w:
        a = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype("float32") / 32768
        if w.getnchannels() == 2:
            a = a.reshape(-1, 2).mean(axis=1)
    return a


def write_wav(path, arr):
    a = (np.clip(arr, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(a.tobytes())


def _note(f, dur, amp):
    t = np.arange(int(SR * dur)) / SR
    env = np.exp(-t * 2.8) * (1 - np.exp(-t * 500))
    s = sum(a * np.sin(2 * np.pi * f * k * t) for k, a in ((1, .6), (2, .26), (3, .12), (4, .05)))
    return s * env * amp


def _add(buf, arr, at):
    i = int(at * SR)
    if i >= len(buf):
        return
    j = min(len(buf), i + len(arr))
    buf[i:j] += arr[: j - i]


def make_music(total, bpm=100):
    n = int(total * SR)
    L, R = np.zeros(n, "float32"), np.zeros(n, "float32")
    beat = 60 / bpm
    prog = [((220.0, 261.63, 329.63), 110.0), ((174.61, 220.0, 261.63), 87.31), ((261.63, 329.63, 392.0), 130.81), ((196.0, 246.94, 293.66), 98.0)]
    pat = [0, 1, 2, 1, 0, 1, 2, 1]
    nb = int(total / beat) + 4
    rng = np.random.default_rng(3)
    for b in range(nb):
        t0 = b * beat
        chord, bass = prog[(b // 4) % 4]
        if b % 4 == 0:
            _add(L, _note(bass, 2.2, .5), t0)
            _add(R, _note(bass, 2.2, .5), t0)
            for c in chord:
                _add(L, _note(c / 2, 2.3, .09), t0)
                _add(R, _note(c / 2, 2.3, .09), t0)
        for h in range(2):  # 8th-note arpeggio
            f = chord[pat[(b * 2 + h) % 8]] * 2
            nt = _note(f, 0.9, .16)
            _add(L, nt, t0 + h * beat / 2 + 0.003)
            _add(R, nt, t0 + h * beat / 2 + 0.011)
        if b % 2 == 0:  # soft kick
            tk = np.arange(int(0.22 * SR)) / SR
            ph = 2 * np.pi * np.cumsum(48 + 90 * np.exp(-tk * 26)) / SR
            k = np.sin(ph) * np.exp(-tk * 13) * .55
            _add(L, k, t0)
            _add(R, k, t0)
        hat = rng.standard_normal(int(0.05 * SR)).astype("float32")
        hat = np.diff(hat, prepend=0) * np.exp(-np.arange(len(hat)) / SR * 70) * .07
        _add(L, hat, t0 + beat / 2)
        _add(R, hat, t0 + beat / 2 + 0.002)
    m = np.stack([L, R], 1)
    return m / (np.abs(m).max() + 1e-9)


def make_sfx(total, starts, pops):
    n = int(total * SR)
    buf = np.zeros(n, "float32")
    rng = np.random.default_rng(11)
    for s in starts[1:]:  # whoosh at each cut
        m = int(0.5 * SR)
        x = np.linspace(0, 1, m)
        env = np.sin(np.pi * x ** 0.7) ** 2
        w = np.convolve(rng.standard_normal(m), np.ones(18) / 18, "same") * env * 1.6
        _add(buf, w.astype("float32") * .3, max(0, s - 0.18))
    for s in pops:  # soft thump as the title lands
        tk = np.arange(int(0.25 * SR)) / SR
        ph = 2 * np.pi * np.cumsum(60 + 120 * np.exp(-tk * 22)) / SR
        _add(buf, (np.sin(ph) * np.exp(-tk * 11) * .4).astype("float32"), s + 0.12)
    return buf


def build_audio(shots, tmp, music=True, voice=True, prefs=None):
    """Returns (wav path, had_voice, per-scene voice seconds)."""
    total = sum(s["seconds"] for s in shots)
    n = int(total * SR) + SR
    vtrack = np.zeros(n, "float32")
    vlen, have = [], False
    start = 0.0
    for i, s in enumerate(shots):
        dur = s["seconds"]
        words = len(s["voiceover"].split())
        est = words / 2.6
        raw = tts(s["voiceover"].strip(), Path(tmp) / f"v{i}.wav", tmp, prefs) if voice and s["voiceover"].strip() else None
        if raw:
            have = True
            d = duration(raw)
            avail = dur - 0.8
            tempo = min(1.3, max(1.0, d / avail)) if d > avail else 1.0
            fo = Path(tmp) / f"p{i}.wav"
            _run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-af",
                  f"atempo={tempo:.3f},highpass=f=75,lowpass=f=11000,acompressor=threshold=-20dB:ratio=3:attack=4:release=90:makeup=3,aresample={SR}", "-ac", "1", str(fo)])
            a = read_wav(fo) if fo.exists() else np.zeros(0, "float32")
            a = a[: int(avail * SR)]
            if len(a):
                fade = int(0.03 * SR)
                a[-fade:] *= np.linspace(1, 0, min(fade, len(a)))
            _add(vtrack, a, start + 0.35)
            vlen.append(len(a) / SR if len(a) else est)
        else:
            vlen.append(min(est, dur - 0.8))
        start += dur
    out = np.zeros((n, 2), "float32")
    pk = np.abs(vtrack).max()
    if pk > 0:
        vtrack = vtrack / pk * 0.88
    out[:, 0] += vtrack
    out[:, 1] += vtrack
    if music:
        m = make_music(total + 1)
        m = np.pad(m, ((0, max(0, n - len(m))), (0, 0)))[:n]
        env = np.convolve(np.abs(vtrack), np.ones(int(0.15 * SR)) / int(0.15 * SR), "same")
        g = 1 - (0.62 if pk > 0 else 0.0) * np.clip(env / 0.1, 0, 1)
        g = np.convolve(g, np.ones(2000) / 2000, "same")
        fade = np.ones(n, "float32")
        fi, fo_ = int(1.2 * SR), int(1.8 * SR)
        fade[:fi] = np.linspace(0, 1, fi)
        e = int(total * SR)
        fade[max(0, e - fo_):e] = np.linspace(1, 0, min(fo_, e))
        fade[e:] = 0
        out += m * (g * fade * 0.20)[:, None]
    starts, acc = [], 0.0
    for s in shots:
        starts.append(acc)
        acc += s["seconds"]
    sf = make_sfx(total + 1, starts, starts)
    sf = np.pad(sf, (0, max(0, n - len(sf))))[:n]
    out += np.stack([sf, sf], 1) * 0.55
    peak = np.abs(out).max()
    if peak > 0.95:
        out = out / peak * 0.95
    wav = Path(tmp) / "mix.wav"
    write_wav(wav, out[: int(total * SR)])
    return wav, have, vlen


SIZES = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080), "4:5": (1080, 1350)}


def render(run_dir, aspect=None, draft=False, music=None, voice=None, fps=None, quality=None, size=None):
    """aspect = which storyboard to use; size = output shape (defaults to the same). A 9:16 storyboard renders fine as 1:1 or 4:5."""
    prefs = load_prefs()
    music = prefs["music"] if music is None else music
    voice = prefs["voice_on"] if voice is None else voice
    d = Path(run_dir)
    pkg = json.loads((d / "package.json").read_text("utf-8"))
    use_theme(pkg.get("theme") or (pkg.get("options") or {}).get("theme") or "venturefactory")
    size = size or aspect
    src = aspect if aspect in pkg["videos"] else ("9:16" if "9:16" in pkg["videos"] and size in ("1:1", "4:5", "9:16") else next(iter(pkg["videos"])))
    aspect = size or src
    core = pkg["videos"][src]["script"]["shots"]
    blank = {"voiceover": "", "on_screen_text": "", "subject_action": "", "setting": "", "camera": "", "lighting": "", "sfx": ""}
    shots = [dict(blank, beat="intro", seconds=2)] + core + [dict(blank, beat="outro", seconds=3)]
    quality = quality or ("draft" if draft else "full")
    W, H = SIZES[aspect]
    W, H = {"full": (W, H), "hd": (W * 2 // 3 // 2 * 2, H * 2 // 3 // 2 * 2), "draft": (W * 2 // 5 // 2 * 2, H * 2 // 5 // 2 * 2)}[quality]
    fps = fps or (30 if quality == "full" else 24)
    if not tools.ensure_ffmpeg():
        raise SystemExit("ffmpeg not found. Press 'Install video tools' in the dashboard, or run: python -m pip install pillow imageio-ffmpeg numpy")
    if not tools.have_pillow():
        raise SystemExit("Pillow not found. Press 'Install video tools' in the dashboard, or run: python -m pip install pillow imageio-ffmpeg numpy")
    out = d / f"video-{aspect.replace(':', 'x')}.mp4"
    tmp = tempfile.mkdtemp(prefix="vfmotion_")
    try:
        total = sum(s["seconds"] for s in shots)
        log(f"Motion video {aspect}, {W}x{H}, {total} s, {len(shots)} scenes")
        log("  voice and music (" + (voice_engine() if voice else "no voice") + ")")
        wav, have_voice, vlen = build_audio(shots, tmp, music, voice, prefs)
        if voice and not have_voice:
            log("  no voice engine found on this computer; the video will have captions and music only")
        silent = Path(tmp) / "silent.mp4"
        pr = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
                               "-c:v", "libx264", "-preset", "veryfast", "-crf", "18" if quality == "full" else "20", "-pix_fmt", "yuv420p", str(silent)], stdin=subprocess.PIPE)
        P = Painter(W, H, shots, vlen)
        ttl = pkg["videos"][src]["script"].get("title", "").strip()
        P.end_title = ttl if 0 < len(ttl.split()) <= 8 else "Start with one task"
        done, gT = 0, 0.0
        for si, sh in enumerate(shots):
            for f in range(int(sh["seconds"] * fps)):
                t = f / fps
                pr.stdin.write(P.frame(si, t, gT + t).convert("RGB").tobytes())
                done += 1
                if done % (fps * 2) == 0:
                    log(f"  drawing {int(100 * done / (total * fps))}%")
            gT += sh["seconds"]
        pr.stdin.close()
        if pr.wait() != 0:
            raise SystemExit("ffmpeg could not encode the video.")
        r = _run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(silent), "-i", str(wav), "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                  "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out)])
        if r.returncode != 0 or not out.exists():
            raise SystemExit("Could not join audio and video: " + r.stderr[-200:])
        _run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "1.6", "-i", str(out), "-frames:v", "1", "-q:v", "3", str(out.with_suffix(".jpg"))])  # poster
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    log(f"VIDEO={out}")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_dir", nargs="?")
    ap.add_argument("--preview", help="say this sentence with the saved voice settings and write state/preview.wav")
    ap.add_argument("--aspect")
    ap.add_argument("--draft", action="store_true")
    ap.add_argument("--size", choices=list(SIZES), help="output shape; default = same as --aspect")
    ap.add_argument("--quality", choices=["draft", "hd", "full"], help="draft 432p, hd 720p, full 1080p (default)")
    ap.add_argument("--no-music", action="store_true")
    ap.add_argument("--no-voice", action="store_true")
    a = ap.parse_args(argv)
    if a.preview:
        tmp = tempfile.mkdtemp(prefix="vfprev_")
        try:
            tools.ensure_ffmpeg()
            out = HERE / "state" / "preview.wav"
            out.parent.mkdir(exist_ok=True)
            got = tts(a.preview, Path(tmp) / "p.wav", tmp)
            if not got:
                raise SystemExit("No voice engine found on this computer.")
            shutil.copy2(got, out)
            log("PREVIEW=" + str(out))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        return 0
    if not a.run_dir:
        ap.error("give a run folder")
    render(a.run_dir, a.aspect, a.draft, False if a.no_music else None, False if a.no_voice else None, quality=a.quality, size=a.size)
    return 0


if __name__ == "__main__":
    sys.exit(main())
