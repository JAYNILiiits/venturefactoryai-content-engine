"""Model profiles for the VentureFactory.AI Content Engine, chosen by the memory the computer has.
Every profile uses an Apache-2.0 model, so the ladder is safe for company use. (Qwen2.5 3B is left out on purpose:
Ollama lists it under the non-commercial 'Qwen license'.)
Run `python profiles.py` to see what suits this computer."""
import os
import platform
import subprocess
import sys

# est_gb = download size shown on the Ollama library page. min_mb / try_mb are planning estimates
# (model + context cache + overhead), not measurements: 'ok' = comfortable, 'tight' = may work, slower or may fall back.
PROFILES = [
    dict(id="cpu", name="Any PC", model="qwen2.5:1.5b", est_gb=0.99, min_mb=0, try_mb=0, think=None,
         licence="Apache-2.0 (Ollama page)", blurb="No usable GPU. Runs on the CPU, slower and plainer writing."),
    dict(id="lite", name="Lite", model="qwen3:1.7b", est_gb=1.4, min_mb=2500, try_mb=1800, think=False,
         licence="Apache-2.0 (Qwen3 family)", blurb="2 to 3 GB GPUs. Fast, simple copy."),
    dict(id="balanced", name="Balanced", model="qwen3:4b", est_gb=2.5, min_mb=3500, try_mb=2800, think=False,
         licence="Apache-2.0 (model card + Ollama page checked)", blurb="Default for 4 GB GPUs and 8 GB Macs."),
    dict(id="accurate", name="Accurate", model="qwen3:8b", est_gb=5.2, min_mb=7000, try_mb=5800, think=False,
         licence="Apache-2.0 (Qwen3 family)", blurb="8 GB GPUs, 16 GB Macs. Noticeably better writing and instruction following."),
    dict(id="pro", name="Pro", model="qwen3:14b", est_gb=9.3, min_mb=11500, try_mb=10000, think=False,
         licence="Apache-2.0 (Qwen3 family)", blurb="12 GB+ GPUs, 32 GB Macs. Best quality at a usable speed."),
    dict(id="max", name="Max", model="qwen3:32b", est_gb=20.0, min_mb=23000, try_mb=21000, think=False,
         licence="Apache-2.0 (Qwen3 family)", blurb="24 GB+ GPUs, 64 GB Macs. Highest quality, slow. Never picked automatically."),
]
NOT_AUTO = {"max"}
BY_ID = {p["id"]: p for p in PROFILES}
ALIASES = {"small": "lite", "default": "balanced", "best": "pro"}
MAC_USABLE = 0.60  # share of unified memory the GPU can use by default on Apple Silicon (estimate)


def load_selected(state_dir):
    """What the person chose in the dashboard: {'profile': id, 'eco': bool}."""
    try:
        import json
        return json.loads((state_dir / "selected.json").read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def _run(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=5).stdout.strip()
    except Exception:
        return ""


def detect_hw(force_cpu=False):
    """{'name', 'mb' (memory usable for a model), 'kind': nvidia|apple|cpu}"""
    if force_cpu:
        return {"name": "CPU only (forced)", "mb": 0.0, "kind": "cpu"}
    if sys.platform == "darwin":
        if platform.machine() == "arm64":
            ram = float(_run(["sysctl", "-n", "hw.memsize"]) or 0) / 1048576
            chip = _run(["sysctl", "-n", "machdep.cpu.brand_string"]) or "Apple Silicon"
            return {"name": f"{chip}, {ram / 1024:.0f} GB unified memory", "mb": ram * MAC_USABLE, "kind": "apple"}
        return {"name": "Intel Mac (CPU)", "mb": 0.0, "kind": "cpu"}
    out = _run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"])
    if out:
        try:
            name, mem = out.splitlines()[0].rsplit(",", 1)
            return {"name": name.strip(), "mb": float(mem), "kind": "nvidia"}
        except ValueError:
            pass
    return {"name": "No NVIDIA GPU found", "mb": 0.0, "kind": "cpu"}


def eco_profile(pid):
    """One step lighter, for people who want the computer left free for other work."""
    ids = [p["id"] for p in PROFILES]
    return ids[max(0, ids.index(pid) - 1)] if pid != "cpu" else "cpu"


def free_gb(path="."):
    import shutil
    try:
        return shutil.disk_usage(path).free / 1e9
    except OSError:
        return 1e9


def fit(p, hw):
    if p["id"] == "cpu":
        return "ok"
    return "ok" if hw["mb"] >= p["min_mb"] else ("tight" if hw["mb"] >= p["try_mb"] else "no")


def auto_profile(hw):
    best = "cpu"
    for p in PROFILES:
        if p["id"] not in NOT_AUTO and fit(p, hw) == "ok":
            best = p["id"]
    return best


def resolve(name, hw):
    name = ALIASES.get(name or "auto", name or "auto")
    return auto_profile(hw) if name == "auto" or name not in BY_ID else name


def fallback_chain(pid, hw):
    """The chosen profile, then each lighter one that is not 'no', ending on cpu."""
    i = [p["id"] for p in PROFILES].index(pid)
    chain = [pid] + [p["id"] for p in reversed(PROFILES[:i]) if p["id"] == "cpu" or fit(p, hw) != "no"]
    return chain if "cpu" in chain else chain + ["cpu"]


def table(hw):
    rec = auto_profile(hw)
    rows = []
    for p in PROFILES:
        f = fit(p, hw)
        flag = "suggested" if p["id"] == rec else {"ok": "fits", "tight": "tight fit", "no": "needs a GPU" if hw["kind"] == "cpu" else "too large"}[f]
        rows.append((p["id"], p["name"], p["model"], f"{p['est_gb']:.1f} GB", flag, p["blurb"]))
    return rows


def main():
    hw = detect_hw("--cpu" in sys.argv)
    print(f"Hardware: {hw['name']}" + (f"  (about {hw['mb'] / 1024:.1f} GB usable for a model)" if hw["mb"] else ""))
    print(f"{'id':9}{'name':10}{'model':14}{'download':10}{'for this PC':12}")
    for r in table(hw):
        print(f"{r[0]:9}{r[1]:10}{r[2]:14}{r[3]:10}{r[4]:12}{r[5]}")
    print(f"\nSuggested: {auto_profile(hw)}   Force one:  python content_engine.py --profile accurate \"idea\"")
    print("Figures are planning estimates, not measurements. Speed and writing quality per profile are not yet benchmarked.")


if __name__ == "__main__":
    main()
