"""Local LLM through Ollama with schema-constrained JSON. No keys, no cloud."""
import json
import os
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path


class LLMError(RuntimeError):
    pass


def validate(o, s, path="$"):
    """Minimal JSON-schema check (type, required, items bounds, enum). Returns an error string or None."""
    t = s.get("type")
    if t == "object":
        if not isinstance(o, dict):
            return f"{path} must be an object"
        for k in s.get("required", []):
            if k not in o:
                return f"{path}.{k} is missing"
        for k, sub in s.get("properties", {}).items():
            if k in o:
                e = validate(o[k], sub, f"{path}.{k}")
                if e:
                    return e
    elif t == "array":
        if not isinstance(o, list):
            return f"{path} must be a list"
        if len(o) < s.get("minItems", 0):
            return f"{path} needs at least {s['minItems']} items"
        if len(o) > s.get("maxItems", 10 ** 9):
            return f"{path} allows at most {s['maxItems']} items"
        for i, x in enumerate(o):
            e = validate(x, s.get("items", {}), f"{path}[{i}]")
            if e:
                return e
    elif t == "string":
        if not isinstance(o, str):
            return f"{path} must be a string"
    elif t == "integer":
        if isinstance(o, bool) or not isinstance(o, int):
            return f"{path} must be an integer"
    elif t == "number":
        if isinstance(o, bool) or not isinstance(o, (int, float)):
            return f"{path} must be a number"
    if "enum" in s and o not in s["enum"]:
        return f"{path} must be one of {s['enum']}"
    return None


STATE = Path(__file__).resolve().parent.parent / "state"
OOM = re.compile(r"out of memory|more system memory|insufficient memory|cudamalloc|failed to allocate|cuda error", re.I)


class Ollama:
    def __init__(self, model, url="http://127.0.0.1:11434", temperature=0.6, num_ctx=4096, timeout=900, think=None, num_thread=None, keep_alive="5m"):
        self.model, self.url, self.temperature, self.num_ctx, self.timeout = model, url.rstrip("/"), temperature, num_ctx, timeout
        self.think = think  # False for Qwen3 (turns reasoning off); None for models that do not take the flag
        self.num_thread, self.keep_alive = num_thread, keep_alive
        self.calls = 0
        self.out_tokens, self.out_seconds, self.last_stats = 0, 0.0, {}

    def _req(self, path, body=None, stream=False, method=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.url + path, data=data, headers={"Content-Type": "application/json"}, method=method)
        try:
            r = urllib.request.urlopen(req, timeout=self.timeout)
            return r if stream else json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", "replace")[:300]
            err = LLMError(f"Ollama said {e.code}: {msg}")
            err.oom = bool(OOM.search(msg))
            raise err from e
        except (urllib.error.URLError, OSError) as e:
            err = LLMError(f"Cannot reach Ollama at {self.url} ({e}). Install it from ollama.com and keep it running.")
            err.oom = False
            raise err from e

    def reachable(self):
        try:
            self._req("/api/tags")
            return True
        except LLMError:
            return False

    def ensure_server(self, wait=25):
        """Start `ollama serve` if the server is down and the binary exists."""
        if self.reachable():
            return
        exe = shutil.which("ollama")
        if not exe:
            raise LLMError("Ollama is not installed. Windows: winget install Ollama.Ollama   Mac: brew install ollama   or ollama.com/download")
        kw = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "stdin": subprocess.DEVNULL}
        if os.name == "nt":
            kw["creationflags"] = 0x08000000  # CREATE_NO_WINDOW
        env = dict(os.environ)
        env.setdefault("OLLAMA_FLASH_ATTENTION", "1")      # less memory and faster attention where the GPU supports it
        env.setdefault("OLLAMA_KV_CACHE_TYPE", "q8_0")     # half-size context cache
        env.setdefault("OLLAMA_MAX_LOADED_MODELS", "1")
        subprocess.Popen([exe, "serve"], env=env, **kw)
        for _ in range(wait):
            time.sleep(1)
            if self.reachable():
                return
        raise LLMError("Started Ollama but it did not answer in time. Open the Ollama app, then run again.")

    def installed(self):
        return [m.get("name", "") for m in self._req("/api/tags").get("models", [])]

    def has(self, model):
        return any(n == model or (":" not in model and n.split(":")[0] == model) for n in self.installed())

    def pull(self, model, progress=None):
        """Download a model. Recorded in state/pulled.json so uninstall removes only what this tool added."""
        last = ""
        with self._req("/api/pull", {"model": model, "stream": True}, stream=True) as r:
            for line in r:
                if not line.strip():
                    continue
                d = json.loads(line)
                if d.get("error"):
                    err = LLMError(f"Pull failed: {d['error']}")
                    err.oom = False
                    raise err
                tot, done = d.get("total"), d.get("completed")
                txt = f"{d.get('status', '')} {100 * done // tot}%" if tot and done is not None else d.get("status", "")
                if progress and txt != last:
                    progress(txt)
                    last = txt
        try:
            f = STATE / "pulled.json"
            have = json.loads(f.read_text("utf-8")) if f.exists() else []
            if model not in have:
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(json.dumps(have + [model]), "utf-8")
        except OSError:
            pass

    def _opts(self, **kw):
        o = {"num_ctx": self.num_ctx, **kw}
        if self.num_thread:
            o["num_thread"] = self.num_thread
        return o

    def unload(self):
        """Free the model's memory right now (keep_alive 0). Best effort."""
        try:
            self._req("/api/generate", {"model": self.model, "keep_alive": 0, "stream": False})
        except LLMError:
            pass

    def delete(self, model):
        self._req("/api/delete", {"model": model}, method="DELETE")
        try:
            f = STATE / "pulled.json"
            have = json.loads(f.read_text("utf-8")) if f.exists() else []
            f.write_text(json.dumps([m for m in have if m != model]), "utf-8")
        except OSError:
            pass

    def warm(self):
        """Load the model into memory now, so an out-of-memory failure shows up before any real work."""
        body = {"model": self.model, "stream": False, "keep_alive": self.keep_alive,
                "options": self._opts(num_predict=1),
                "messages": [{"role": "user", "content": "ping"}]}
        if self.think is not None:
            body["think"] = self.think
        self._req("/api/chat", body)

    def _chat_stream(self, body, progress=None):
        """Stream a chat reply. Returns (text, stats). progress(chars_so_far) is called as text arrives."""
        parts, stats, n = [], {}, 0
        with self._req("/api/chat", dict(body, stream=True), stream=True) as r:
            for line in r:
                if not line.strip():
                    continue
                d = json.loads(line)
                if d.get("error"):
                    err = LLMError(f"Ollama said: {str(d['error'])[:300]}")
                    err.oom = bool(OOM.search(str(d["error"])))
                    raise err
                parts.append(d.get("message", {}).get("content", ""))
                n += 1
                if progress and n % 6 == 0:
                    progress(sum(len(p) for p in parts))
                if d.get("done"):
                    stats = {k: d.get(k) for k in ("eval_count", "eval_duration", "prompt_eval_count", "prompt_eval_duration", "done_reason")}
        if progress:
            progress(sum(len(p) for p in parts))
        return "".join(parts), stats

    def bench(self):
        """Measure real speed on this computer: output tokens per second and prompt tokens per second."""
        body = {"model": self.model, "stream": False, "keep_alive": self.keep_alive,
                "options": self._opts(num_predict=100, temperature=0.2),
                "messages": [{"role": "user", "content": "Describe a stack of white paper cards on a steel tray in plain words. " * 6}]}
        if self.think is not None:
            body["think"] = self.think
        d = self._req("/api/chat", body)
        out = (d.get("eval_count") or 0) / max((d.get("eval_duration") or 1) / 1e9, 1e-9)
        pre = (d.get("prompt_eval_count") or 0) / max((d.get("prompt_eval_duration") or 1) / 1e9, 1e-9)
        return {"out_tps": round(out, 1), "prompt_tps": round(pre, 1)}

    def json(self, system, user, schema, retries=2, max_tokens=None, progress=None):
        err = None
        prompt = user
        cap = max_tokens
        for _ in range(retries + 1):
            body = {"model": self.model, "format": schema, "keep_alive": self.keep_alive,
                    "options": self._opts(temperature=self.temperature, **({"num_predict": cap} if cap else {})),
                    "messages": [{"role": "system", "content": system},
                                 {"role": "user", "content": prompt + ("\n/no_think" if self.think is False else "")}]}
            if self.think is not None:
                body["think"] = self.think
            self.calls += 1
            txt, st = self._chat_stream(body, progress)
            self.last_stats = st
            if st.get("eval_count") and st.get("eval_duration"):
                self.out_tokens += st["eval_count"]
                self.out_seconds += st["eval_duration"] / 1e9
            if st.get("done_reason") == "length" and cap:
                cap *= 2  # the reply was cut off by the token cap: allow more on the retry
            try:
                obj = json.loads(txt)
            except ValueError:
                err = "not valid JSON"
                prompt = user + "\n\nYour previous reply was not valid JSON. Reply with the JSON object only."
                continue
            err = validate(obj, schema)
            if not err:
                return obj
            prompt = user + f"\n\nYour previous JSON was rejected: {err}. Fix it and reply with JSON only."
        e = LLMError(f"Model returned unusable JSON for '{schema.get('title', '?')}': {err}")
        e.oom = False
        raise e
