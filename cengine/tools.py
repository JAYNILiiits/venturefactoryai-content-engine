"""Find (or fetch) the video tools so the user never has to fix PATH by hand.
ffmpeg is looked for on PATH, in the usual Windows/Mac install places, and finally taken from the pip package imageio-ffmpeg."""
import glob
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
BIN = HERE / "state" / "bin"
EXE = ".exe" if os.name == "nt" else ""


def _candidates():
    home = Path.home()
    c = []
    if os.name == "nt":
        la = os.environ.get("LOCALAPPDATA", "")
        c += [f"{la}/Microsoft/WinGet/Links/ffmpeg.exe", "C:/ffmpeg/bin/ffmpeg.exe", "C:/Program Files/ffmpeg/bin/ffmpeg.exe",
              "C:/ProgramData/chocolatey/bin/ffmpeg.exe", str(home / "scoop/shims/ffmpeg.exe")]
        c += glob.glob(f"{la}/Microsoft/WinGet/Packages/*FFmpeg*/**/bin/ffmpeg.exe", recursive=True)
    else:
        c += ["/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg", "/usr/bin/ffmpeg"]
    return [x for x in c if x and os.path.isfile(x)]


def ensure_ffmpeg():
    """Return the path of a working ffmpeg (and put it on PATH for child processes), or None."""
    p = shutil.which("ffmpeg")
    if p:
        return p
    for x in _candidates():
        os.environ["PATH"] = str(Path(x).parent) + os.pathsep + os.environ.get("PATH", "")
        if shutil.which("ffmpeg"):
            return shutil.which("ffmpeg")
    try:
        import imageio_ffmpeg
        src = imageio_ffmpeg.get_ffmpeg_exe()
        BIN.mkdir(parents=True, exist_ok=True)
        dst = BIN / ("ffmpeg" + EXE)
        if not dst.exists():
            shutil.copy2(src, dst)
            dst.chmod(0o755)
        os.environ["PATH"] = str(BIN) + os.pathsep + os.environ.get("PATH", "")
        return str(dst)
    except Exception:  # noqa: BLE001
        return None


def have_pillow():
    try:
        import PIL  # noqa: F401
        import numpy  # noqa: F401
        return True
    except ImportError:
        return False


VOICE_DIR = HERE / "state" / "voice"
VOICE_URLS = ["https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.int8.onnx",
              "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin"]


def voice_ready():
    try:
        import kokoro_onnx  # noqa: F401
    except ImportError:
        return False
    return all((VOICE_DIR / u.rsplit("/", 1)[1]).exists() for u in VOICE_URLS)


def status():
    try:
        import pypdf  # noqa: F401
        pdf = True
    except ImportError:
        pdf = False
    return {"ffmpeg": bool(ensure_ffmpeg()), "pillow": have_pillow(), "pdf": pdf, "voice": "natural" if voice_ready() else "system"}


def install_voice(progress=None):
    """Natural offline voice: kokoro-onnx (MIT, Apache-2.0 model), about 90 MB of model files. Only runs when the user presses the button."""
    import urllib.request
    r = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--user", "kokoro-onnx"], capture_output=True, text=True)
    if r.returncode != 0:
        r = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--user", "--break-system-packages", "kokoro-onnx"], capture_output=True, text=True)
    if r.returncode != 0:
        return False, (r.stderr or "pip failed").strip().splitlines()[-1][:200]
    VOICE_DIR.mkdir(parents=True, exist_ok=True)
    for u in VOICE_URLS:
        dst = VOICE_DIR / u.rsplit("/", 1)[1]
        if dst.exists():
            continue
        try:
            with urllib.request.urlopen(u, timeout=30) as resp, open(str(dst) + ".part", "wb") as f:
                total, got = int(resp.headers.get("Content-Length") or 0), 0
                while True:
                    ch = resp.read(1 << 20)
                    if not ch:
                        break
                    f.write(ch)
                    got += len(ch)
                    if progress and total:
                        progress(f"Downloading voice {dst.name} {100 * got // total}%")
            os.replace(str(dst) + ".part", dst)
        except Exception as e:  # noqa: BLE001
            return False, "Could not download the voice files from GitHub (" + str(e)[:100] + "). Check the internet connection and try again."
    return True, "ready"


def install():
    """pip install Pillow + a bundled ffmpeg. Returns (ok, message)."""
    r = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--user", "pillow", "imageio-ffmpeg", "numpy", "pypdf"], capture_output=True, text=True)
    if r.returncode != 0 and "externally-managed" in (r.stderr or ""):
        r = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--user", "--break-system-packages", "pillow", "imageio-ffmpeg", "numpy", "pypdf"], capture_output=True, text=True)
    if r.returncode != 0:
        return False, (r.stderr or "pip failed").strip().splitlines()[-1][:200]
    import importlib
    importlib.invalidate_caches()
    s = status()
    return (s["ffmpeg"] and s["pillow"]), ("ready" if s["ffmpeg"] and s["pillow"] else "installed, but restart the dashboard once")
