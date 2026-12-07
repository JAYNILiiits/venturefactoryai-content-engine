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
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from cengine import tools  # noqa: E402
INK, SLATE, YEL = (31, 41, 51), (88, 101, 111), (245, 196, 0)
FONTS = {"bold": ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
                  "/System/Library/Fonts/HelveticaNeue.ttc", "/usr/share/fonts/opentype/inter/Inter-Bold.otf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"],
         "reg": ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf",
                 "/System/Library/Fonts/HelveticaNeue.ttc", "/usr/share/fonts/opentype/inter/Inter-Regular.otf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]}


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


class Scene:
    def __init__(self, shot, W, H):
        self.shot, self.W, self.H = shot, W, H
        self.dur = shot["seconds"]


class Painter:
    def __init__(self, W, H, n_scenes):
        from PIL import Image, ImageDraw, ImageFilter
        self.W, self.H, self.n = W, H, n_scenes
        self.u = min(W, H)
        self.Image, self.Draw, self.Filter = Image, ImageDraw, ImageFilter
        top, bot = (238, 241, 244), (214, 220, 226)
        g = Image.new("RGB", (1, H))
        g.putdata([tuple(int(lerp(top[k], bot[k], y / H)) for k in range(3)) for y in range(H)])
        self.bg = g.resize((W, H))
        self.cw, self.ch = int(self.u * 0.27), int(self.u * 0.36)
        self.y_tray = int(H * (0.70 if H > W else 0.74))
        self.card = self._card(False)
        self.crease = self._card(True)
        self.f_big = font("bold", int(self.u * (0.088 if H > W else 0.07)))
        self.f_cap = font("reg", int(self.u * 0.037))
        self.f_mark = font("bold", int(self.u * 0.032))
        self.tray = self._tray()

    def _card(self, crease):
        Image, Draw, Filter = self.Image, self.Draw, self.Filter
        pad = int(self.u * 0.05)
        im = Image.new("RGBA", (self.cw + 2 * pad, self.ch + 2 * pad), (0, 0, 0, 0))
        sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
        Draw.Draw(sh).rounded_rectangle([pad, pad + 10, pad + self.cw, pad + self.ch + 10], 14, fill=(40, 50, 60, 70))
        im.alpha_composite(sh.filter(Filter.GaussianBlur(10)))
        d = Draw.Draw(im)
        d.rounded_rectangle([pad, pad, pad + self.cw, pad + self.ch], 14, fill=(252, 252, 253, 255), outline=(222, 227, 232, 255), width=2)
        for i in range(3):  # faint text lines, like a task card
            y = pad + int(self.ch * (0.25 + 0.14 * i))
            d.rounded_rectangle([pad + 18, y, pad + self.cw - (30 if i == 2 else 18) - i * 14, y + 7], 3, fill=(226, 231, 236, 255))
        if crease:
            d.line([pad + self.cw * 0.15, pad + self.ch * 0.85, pad + self.cw * 0.85, pad + self.ch * 0.15], fill=(196, 203, 210, 255), width=3)
        return im

    def _tray(self):
        Image, Draw, Filter = self.Image, self.Draw, self.Filter
        w, h = int(self.W * 0.94), int(self.u * 0.045)
        im = Image.new("RGBA", (w + 40, h + 50), (0, 0, 0, 0))
        sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
        Draw.Draw(sh).rounded_rectangle([20, 26, 20 + w, 26 + h], h // 2, fill=(40, 50, 60, 80))
        im.alpha_composite(sh.filter(Filter.GaussianBlur(9)))
        d = Draw.Draw(im)
        d.rounded_rectangle([20, 14, 20 + w, 14 + h], h // 2, fill=(150, 160, 170, 255))
        d.rounded_rectangle([20, 14, 20 + w, 14 + h // 2], h // 2, fill=(176, 185, 194, 255))
        return im

    def paste_card(self, base, cx, bottom, sprite=None, scale=1.0, alpha=1.0):
        s = sprite or self.card
        if scale != 1.0:
            s = s.resize((int(s.width * scale), int(s.height * scale)))
        if alpha < 1.0:
            s = s.copy()
            a = s.getchannel("A").point(lambda v: int(v * alpha))
            s.putalpha(a)
        base.alpha_composite(s, (int(cx - s.width / 2), int(bottom - s.height + (s.height - self.ch * scale) / 2 - (s.height - self.ch * scale) / 2 + self.u * 0.05 * scale)))

    def glow(self, ov, pts, prog, width=1.0):
        d = self.Draw.Draw(ov, "RGBA")
        n = max(2, int(len(pts) * max(0.0, min(1.0, prog))))
        seg = pts[:n]
        if len(seg) >= 2:
            for w, a in ((int(18 * width), 40), (int(11 * width), 85), (int(5 * width), 255)):
                d.line(seg, fill=YEL + (a,), width=max(2, w), joint="curve")

    def frame(self, si, sh, t, dur):
        Image, Draw = self.Image, self.Draw
        W, H, u = self.W, self.H, self.u
        im = self.bg.convert("RGBA")
        p = t / dur
        beat = sh["beat"]
        yt = self.y_tray
        im.alpha_composite(self.tray, (int(W * 0.03) - 20, yt - 14))
        cy = yt - int(u * 0.005)
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        mid = cy - self.ch * 0.5
        line_y = int(mid)
        full = [(int(W * 0.03) + k * (W * 0.94) / 40, line_y) for k in range(41)]
        if beat == "hook":
            sp, n = int(W * 0.34), 5
            for i in range(n):
                x = (i * sp + t * W * 0.11) % (n * sp) - sp * 0.5
                self.paste_card(im, x, cy)
        elif beat == "setup":
            xs = [W * (0.2 + 0.2 * k) for k in range(4)]
            for x in xs:
                self.paste_card(im, x, cy)
            self.glow(ov, full, ease(p * 1.4))
        elif beat == "turn":
            move = ease((p - 0.35) / 0.5)
            xs = [W * (0.2 + 0.2 * k) for k in range(4)]
            for k, x in enumerate(xs):
                if k == 2:
                    self.paste_card(im, W * 0.5, cy, self.crease)
                else:
                    tx = W * (0.14 + 0.1 * (k if k < 2 else 2))
                    self.paste_card(im, lerp(x, tx, move), cy, scale=lerp(1.0, 0.8, move))
            pts = [(int(W * 0.03) + k * (W * 0.94) / 40, line_y) for k in range(41)]
            if p > 0.3:
                br = [(x, int(line_y - math.sin(min(1, (x - W * 0.3) / (W * 0.25)) * math.pi / 2) * u * 0.12)) if x > W * 0.3 else (x, line_y) for x, _ in pts]
                self.glow(ov, br[: int(len(br) * 0.55)], ease((p - 0.3) / 0.4))
            self.glow(ov, pts[: int(len(pts) * 0.45)], 1)
        elif beat == "payoff":
            lift = ease(p * 1.3)
            for k in (0, 1, 3):
                self.paste_card(im, W * (0.14 + 0.1 * (k if k < 2 else 2)), cy, scale=0.8, alpha=0.6)
            gx, gy = W * 0.5, cy - self.ch * (0.5 + lift * 0.45)
            r = int(self.u * (0.16 + 0.06 * lift))
            halo = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            Draw.Draw(halo).ellipse([gx - r, gy - r, gx + r, gy + r], fill=YEL + (int(70 * lift),))
            ov.alpha_composite(halo.filter(self.Filter.GaussianBlur(int(u * 0.07))))
            self.paste_card(im, W * 0.5, cy - lift * self.ch * 0.9, scale=lerp(1.0, 1.35, lift))
        else:  # cta
            self.paste_card(im, W * 0.5, cy, scale=1.3)
            wd = W * 0.34
            pts = [(W * 0.5 - wd / 2 + k * wd / 30, cy + u * 0.075 + math.sin(k / 30 * math.pi) * u * 0.02) for k in range(31)]
            self.glow(ov, pts, ease(p * 1.6))
        im.alpha_composite(ov)
        # on-screen text
        txt = sh["on_screen_text"].strip()
        if txt:
            a = min(1.0, t / 0.5) * min(1.0, (dur - t) / 0.3)
            off = (1 - ease(t / 0.6)) * u * 0.035
            layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            d = Draw.Draw(layer)
            lines = wrap(txt, self.f_big, W * 0.84, d)
            lh = self.f_big.size * 1.18
            y0 = H * (0.2 if H > W else 0.19) - lh * (len(lines) - 1) / 2 + off
            for k, ln in enumerate(lines):
                d.text((W / 2, y0 + k * lh), ln, font=self.f_big, fill=INK + (int(255 * a),), anchor="mm")
            uw = min(W * 0.2, 120)
            d.rounded_rectangle([W / 2 - uw / 2, y0 + lh * (len(lines) - 0.5) + 14, W / 2 - uw / 2 + uw * ease(t / 0.8), y0 + lh * (len(lines) - 0.5) + 20], 3, fill=YEL + (int(255 * a),))
            im.alpha_composite(layer)
        # caption
        vo = sh["voiceover"].strip()
        if vo and 0.3 < t < dur - 0.15:
            layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            d = Draw.Draw(layer)
            lines = wrap(vo, self.f_cap, W * 0.8, d)[:3]
            lh = self.f_cap.size * 1.35
            bw = max(d.textlength(l, font=self.f_cap) for l in lines) + u * 0.07
            bh = lh * len(lines) + u * 0.045
            cyc = H * 0.855
            d.rounded_rectangle([W / 2 - bw / 2, cyc - bh / 2, W / 2 + bw / 2, cyc + bh / 2], int(u * 0.03), fill=(255, 255, 255, 215))
            for k, ln in enumerate(lines):
                d.text((W / 2, cyc - lh * (len(lines) - 1) / 2 + k * lh), ln, font=self.f_cap, fill=INK + (255,), anchor="mm")
            im.alpha_composite(layer)
        # progress dots + wordmark
        d = Draw.Draw(im)
        for k in range(self.n):
            x = W / 2 + (k - (self.n - 1) / 2) * u * 0.04
            r = u * 0.009
            d.ellipse([x - r, H * 0.045 - r, x + r, H * 0.045 + r], fill=YEL if k == si else (190, 198, 205))
        d.text((W / 2, H * 0.955), "VentureFactory.AI", font=self.f_mark, fill=SLATE, anchor="mm")
        return im.convert("RGB")


# ------------------------------------------------------------------ audio
def _run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def duration(path):
    r = _run(["ffmpeg", "-i", str(path)])  # ffprobe is not always installed; ffmpeg prints the duration
    import re
    g = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr or "")
    return int(g.group(1)) * 3600 + int(g.group(2)) * 60 + float(g.group(3)) if g else 0.0


def tts(text, out_wav, tmp):
    """Voiceover from the computer's own voice. Returns a wav path or None. Kokoro (render.json) is used when configured."""
    try:
        import render as R
        cfg = json.loads((HERE / "render.json").read_text("utf-8"))
        k = R.os_tools(cfg).get("kokoro", {})
        if R.usable(k):
            if R.run(R.fill(k["cmd"], text=text, voice=k.get("voice", "af_sarah"), out=out_wav), False, cwd=R.expand(k.get("workdir") or "") or None) == 0 and Path(out_wav).exists():
                return out_wav
    except Exception:  # noqa: BLE001
        pass
    if sys.platform == "win32":
        ps = ("Add-Type -AssemblyName System.Speech; $s=New-Object System.Speech.Synthesis.SpeechSynthesizer; $s.Rate=-1; "
              "$s.SetOutputToWaveFile($env:VF_OUT); $s.Speak($env:VF_TEXT); $s.Dispose()")
        _run(["powershell", "-NoProfile", "-Command", ps], env=dict(os.environ, VF_OUT=str(out_wav), VF_TEXT=text))
    elif sys.platform == "darwin" and shutil.which("say"):
        aiff = Path(tmp) / "say.aiff"
        _run(["say", "-r", "165", "-o", str(aiff), text])
        _run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(aiff), str(out_wav)])
    else:
        exe = shutil.which("espeak-ng") or shutil.which("espeak")
        if exe:
            _run([exe, "-s", "150", "-w", str(out_wav), text])
    return out_wav if Path(out_wav).exists() and Path(out_wav).stat().st_size > 1000 else None


def build_audio(shots, tmp, music=True, voice=True):
    parts, have_voice = [], False
    for i, s in enumerate(shots):
        dur = s["seconds"]
        sc = Path(tmp) / f"a{i}.wav"
        raw = None
        if voice and s["voiceover"].strip():
            raw = tts(s["voiceover"].strip(), Path(tmp) / f"v{i}.wav", tmp)
        if raw:
            have_voice = True
            d = duration(raw)
            tempo = min(1.4, max(1.0, d / max(0.5, dur - 0.5)))
            _run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-af", f"atempo={tempo:.3f},adelay=350:all=1,aresample=44100,apad", "-t", str(dur), "-ac", "2", str(sc)])
        else:
            _run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", str(dur), str(sc)])
        parts.append(sc)
    lst = Path(tmp) / "al.txt"
    lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), "utf-8")
    vo = Path(tmp) / "voice.wav"
    _run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(vo)])
    total = sum(s["seconds"] for s in shots)
    mu = None
    if music:
        mu = Path(tmp) / "music.wav"
        _run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"sine=f=196:d={total}", "-f", "lavfi", "-i", f"sine=f=247:d={total}",
              "-f", "lavfi", "-i", f"sine=f=294:d={total}", "-filter_complex",
              f"[0][1][2]amix=inputs=3:normalize=0,volume=0.06,tremolo=f=0.2:d=0.4,afade=t=in:d=1.5,afade=t=out:st={max(0, total - 1.5)}:d=1.5,aformat=sample_rates=44100:channel_layouts=stereo",
              str(mu)])
        if not mu.exists():
            mu = None
    return vo, mu, have_voice


def render(run_dir, aspect=None, draft=False, music=True, voice=True, fps=24):
    d = Path(run_dir)
    pkg = json.loads((d / "package.json").read_text("utf-8"))
    aspect = aspect or next(iter(pkg["videos"]))
    shots = pkg["videos"][aspect]["script"]["shots"]
    W, H = {"9:16": (720, 1280), "16:9": (1280, 720)}[aspect]
    if draft:
        W, H = int(W * 0.6) // 2 * 2, int(H * 0.6) // 2 * 2
    if not tools.ensure_ffmpeg():
        raise SystemExit("ffmpeg not found. Press 'Install video tools' in the dashboard, or run: python -m pip install pillow imageio-ffmpeg")
    if not tools.have_pillow():
        raise SystemExit("Pillow not found. Press 'Install video tools' in the dashboard, or run: python -m pip install pillow imageio-ffmpeg")
    out = d / f"video-{aspect.replace(':', 'x')}.mp4"
    tmp = tempfile.mkdtemp(prefix="vfmotion_")
    try:
        log(f"Motion video {aspect}, {W}x{H}, {sum(s['seconds'] for s in shots)} s, {len(shots)} scenes")
        log("  voice and music")
        vo, mu, have_voice = build_audio(shots, tmp, music, voice)
        if voice and not have_voice:
            log("  no voice engine found on this computer; the video will have captions and music only")
        silent = Path(tmp) / "silent.mp4"
        pr = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
                               "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", str(silent)], stdin=subprocess.PIPE)
        P = Painter(W, H, len(shots))
        total = sum(s["seconds"] for s in shots)
        done = 0
        for si, sh in enumerate(shots):
            for f in range(int(sh["seconds"] * fps)):
                pr.stdin.write(P.frame(si, sh, f / fps, sh["seconds"]).tobytes())
                done += 1
                if done % (fps * 2) == 0:
                    log(f"  drawing {int(100 * done / (total * fps))}%")
        pr.stdin.close()
        if pr.wait() != 0:
            raise SystemExit("ffmpeg could not encode the video.")
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(silent), "-i", str(vo)]
        if mu:
            cmd += ["-i", str(mu), "-filter_complex", "[1:a]volume=1.0[v];[2:a]volume=1.0[m];[v][m]amix=inputs=2:duration=first:normalize=0[a]", "-map", "0:v", "-map", "[a]"]
        else:
            cmd += ["-map", "0:v", "-map", "1:a"]
        cmd += ["-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(out)]
        r = _run(cmd)
        if r.returncode != 0 or not out.exists():
            raise SystemExit("Could not join audio and video: " + r.stderr[-200:])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    log(f"VIDEO={out}")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_dir")
    ap.add_argument("--aspect")
    ap.add_argument("--draft", action="store_true")
    ap.add_argument("--no-music", action="store_true")
    ap.add_argument("--no-voice", action="store_true")
    a = ap.parse_args(argv)
    render(a.run_dir, a.aspect, a.draft, not a.no_music, not a.no_voice)
    return 0


if __name__ == "__main__":
    sys.exit(main())
