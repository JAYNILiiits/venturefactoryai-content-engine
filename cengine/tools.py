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
        return True
    except ImportError:
        return False


def status():
    return {"ffmpeg": bool(ensure_ffmpeg()), "pillow": have_pillow()}


def install():
    """pip install Pillow + a bundled ffmpeg. Returns (ok, message)."""
    r = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--user", "pillow", "imageio-ffmpeg"], capture_output=True, text=True)
    if r.returncode != 0 and "externally-managed" in (r.stderr or ""):
        r = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--user", "--break-system-packages", "pillow", "imageio-ffmpeg"], capture_output=True, text=True)
    if r.returncode != 0:
        return False, (r.stderr or "pip failed").strip().splitlines()[-1][:200]
    import importlib
    importlib.invalidate_caches()
    s = status()
    return (s["ffmpeg"] and s["pillow"]), ("ready" if s["ffmpeg"] and s["pillow"] else "installed, but restart the dashboard once")
