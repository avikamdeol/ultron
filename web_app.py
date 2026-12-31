#!/usr/bin/env python3
"""
U.L.T.R.O.N. Project — Pure Desktop Single-Page Application Server
Serves the photorealistic crimson Ultron UI with exact ElevenLabs phoneme lip-sync,
Groq AI (51 cross-platform tools), and built-in free AI Image Generation Studio.
"""
import base64
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from config import (
    CONFIG_DIR,
    ELEVENLABS_FREE_VOICES,
    GENERATED_DIR,
    GROQ_DEFAULT_MODELS,
    ensure_config_dir,
    get_elevenlabs_api_key,
    get_groq_api_key,
    get_os_info,
    load_history,
    load_settings,
    mask_key,
    save_env_vars,
    save_history,
    save_settings,
)
from core.groq_brain import GroqBrain, fetch_groq_models, transcribe_audio_groq
from core.image_gen import generate_ai_image, list_generated_images
from core.offline import OfflineProcessor
from core.tools import TOOL_FUNCTIONS, get_live_telemetry
from core.voice import (
    get_elevenlabs_quota,
    synthesize_elevenlabs,
    synthesize_elevenlabs_with_lipsync,
    synthesize_native_audio,
)

UI_DIR = Path(__file__).resolve().parent / "ui"
INDEX_HTML = UI_DIR / "index.html"
ASSETS_DIR = UI_DIR / "assets"
SHOTS_DIR = CONFIG_DIR / "screenshots"

_brain = GroqBrain()
_offline = OfflineProcessor()
_brain_lock = threading.Lock()
_history = load_history()


def _append_history(role: str, text: str, source: str = "", tools: list = None):
    entry = {
        "role": role,
        "text": text,
        "source": source,
        "tools": tools or [],
        "ts": time.strftime("%H:%M"),
    }
    _history.append(entry)
    try:
        save_history(_history)
    except Exception:
        pass


def _safe_status_payload() -> dict:
    settings = load_settings()
    groq_key = get_groq_api_key()
    eleven_key = get_elevenlabs_api_key()
    return {
        "ok": True,
        "name": "U.L.T.R.O.N.",
        "groq_configured": bool(groq_key),
        "groq_key_masked": mask_key(groq_key),
        "elevenlabs_configured": bool(eleven_key),
        "elevenlabs_key_masked": mask_key(eleven_key),
        "settings": settings,
        "free_voices": ELEVENLABS_FREE_VOICES,
        "default_models": GROQ_DEFAULT_MODELS,
        "tool_count": len(TOOL_FUNCTIONS),
        "os_info": get_os_info(),
        "gallery": list_generated_images(20),
        "history": _history[-40:],
    }


class UltronHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format, *args):
        if args and str(args[1]).startswith(("4", "5")):
            sys.stderr.write(f"[ULTRON] {self.address_string()} - {format % args}\n")

    def _send_bytes(self, body: bytes, content_type: str, status: int = 200, extra_headers: dict = None):
        try:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, TimeoutError):
            pass

    def handle_one_request(self):
        try:
            super().handle_one_request()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, TimeoutError):
            pass

    def _send_json(self, payload: dict, status: int = 200):
        body = json.dumps(payload, default=str).encode("utf-8")
        self._send_bytes(body, "application/json; charset=utf-8", status=status)

    def _read_body(self) -> bytes:
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0:
            return b""
        return self.rfile.read(min(length, 25 * 1024 * 1024))

    def _read_json(self) -> dict:
        raw = self._read_body()
        if not raw:
            return {}
        try:
            return json.loads(raw.decode("utf-8"))
        except Exception:
            return {}

    def _is_localhost(self) -> bool:
        host = (self.client_address[0] if self.client_address else "")
        return host in ("127.0.0.1", "::1", "localhost")

    def do_GET(self):
        if not self._is_localhost():
            self._send_json({"error": "Localhost desktop access only"}, 403)
            return

        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path in ("/", "/index.html"):
            if not INDEX_HTML.exists():
                self._send_bytes(b"<h1>UI missing: ui/index.html</h1>", "text/html", 500)
                return
            self._send_bytes(INDEX_HTML.read_bytes(), "text/html; charset=utf-8")
            return

        if path.startswith("/assets/"):
            fname = os.path.basename(path)
            target = (ASSETS_DIR / fname).resolve()
            if not str(target).startswith(str(ASSETS_DIR.resolve())) or not target.exists():
                self._send_json({"error": "Asset not found"}, 404)
                return
            ctype = {
                ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                ".webp": "image/webp", ".svg": "image/svg+xml",
            }.get(target.suffix.lower(), "application/octet-stream")
            self._send_bytes(target.read_bytes(), ctype, extra_headers={"Cache-Control": "public, max-age=3600"})
            return

        if path == "/favicon.ico":
            svg = (
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
                '<rect width="64" height="64" rx="16" fill="#090304"/>'
                '<circle cx="32" cy="32" r="20" fill="none" stroke="#ef4444" stroke-width="4"/>'
                '<circle cx="32" cy="32" r="8" fill="#f97316"/></svg>'
            ).encode("utf-8")
            self._send_bytes(svg, "image/svg+xml")
            return

        if path == "/api/status":
            self._send_json(_safe_status_payload())
            return

        if path == "/api/telemetry":
            self._send_json(get_live_telemetry())
            return

        if path == "/api/quota":
            self._send_json(get_elevenlabs_quota())
            return

        if path == "/api/gallery":
            self._send_json({"ok": True, "images": list_generated_images(30)})
            return

        if path == "/api/generated":
            fname = os.path.basename((qs.get("file") or [""])[0])
            target = (GENERATED_DIR / fname).resolve()
            if not fname or not str(target).startswith(str(GENERATED_DIR.resolve())) or not target.exists():
                self._send_json({"error": "Generated image not found"}, 404)
                return
            ctype = {".png": "image/png", ".webp": "image/webp"}.get(target.suffix.lower(), "image/jpeg")
            extra = {"Content-Disposition": f'attachment; filename="{fname}"'} if qs.get("download") else None
            self._send_bytes(target.read_bytes(), ctype, extra_headers=extra)
            return

        if path == "/api/screenshot":
            fname = os.path.basename((qs.get("file") or [""])[0])
            if not fname or not fname.lower().endswith(".png"):
                self._send_json({"error": "Invalid screenshot"}, 400)
                return
            target = SHOTS_DIR / fname
            if not target.exists():
                self._send_json({"error": "Screenshot not found"}, 404)
                return
            self._send_bytes(target.read_bytes(), "image/png")
            return

        self._send_json({"error": f"Not found: {path}"}, 404)

    def do_POST(self):
        if not self._is_localhost():
            self._send_json({"error": "Localhost desktop access only"}, 403)
            return

        path = urllib.parse.urlparse(self.path).path

        if path == "/api/chat":
            data = self._read_json()
            user_text = (data.get("message") or "").strip()
            if not user_text:
                self._send_json({"ok": False, "error": "Empty message"}, 400)
                return

            settings = load_settings()
            _append_history("user", user_text, source="user")

            if not get_groq_api_key():
                handled, off_resp, t_name, t_args, t_res = _offline.process(user_text)
                if handled:
                    tools_trace = ([{"name": t_name, "args": t_args or {}, "result": t_res or {}, "duration_ms": 0}] if t_name else [])
                    _append_history("assistant", off_resp, source="offline", tools=tools_trace)
                    self._send_json({"ok": True, "response": off_resp, "tools": tools_trace, "source": "offline", "groq_missing": True})
                    return
                msg = "I need your Groq API key in Settings to think freely and command your system."
                _append_history("assistant", msg, source="system")
                self._send_json({"ok": True, "response": msg, "tools": [], "source": "groq_missing", "groq_missing": True})
                return

            with _brain_lock:
                res = _brain.process_rich(
                    user_text,
                    confirm_destructive=bool(settings.get("confirm_destructive", True)),
                )

            _append_history("assistant", res.get("response", ""), source=res.get("source", "groq"), tools=res.get("tools", []))
            self._send_json(res)
            return

        if path == "/api/confirm":
            data = self._read_json()
            token = (data.get("token") or "").strip()
            approved = bool(data.get("approved", False))
            with _brain_lock:
                res = _brain.resolve_confirmation(token, approved)
            _append_history("assistant", res.get("response", ""), source="groq", tools=res.get("tools", []))
            self._send_json(res)
            return

        if path == "/api/generate-image":
            data = self._read_json()
            prompt = (data.get("prompt") or "").strip()
            style = (data.get("style") or "photorealistic").strip()
            quality = (data.get("quality") or "ultra").strip()
            enhance = bool(data.get("enhance", True))
            width = int(data.get("width") or 1024)
            height = int(data.get("height") or 1024)
            t0 = time.perf_counter()
            res = generate_ai_image(
                prompt=prompt, style=style, width=width, height=height,
                quality=quality, enhance=enhance,
            )
            ms = round((time.perf_counter() - t0) * 1000, 1)
            if res.get("success"):
                _append_history(
                    "assistant",
                    f"Rendered **{prompt}** ({style}, {quality.upper()}, {width}×{height}).",
                    source="studio",
                    tools=[{"name": "generate_image", "args": {"prompt": prompt, "style": style, "quality": quality}, "result": res, "duration_ms": ms}],
                )
                self._send_json({"ok": True, "image": res, "duration_ms": ms, "gallery": list_generated_images(20)})
            else:
                self._send_json({"ok": False, "error": res.get("error", "Generation failed")}, 502)
            return

        if path == "/api/tts-sync":
            data = self._read_json()
            text = (data.get("text") or "").strip()
            voice_id = data.get("voice_id")
            model_id = data.get("model_id")
            force_provider = data.get("provider")
            if not text:
                self._send_json({"ok": False, "error": "No text provided"}, 400)
                return

            settings = load_settings()
            provider = force_provider or settings.get("tts_provider", "elevenlabs")
            if provider == "off":
                self._send_json({"ok": False, "muted": True})
                return

            if provider == "elevenlabs" and get_elevenlabs_api_key():
                res = synthesize_elevenlabs_with_lipsync(text, voice_id=voice_id, model_id=model_id)
                if res.get("ok"):
                    self._send_json(res)
                    return
                warn = res.get("error", "ElevenLabs unavailable")
                nat_audio, nat_meta = synthesize_native_audio(text)
                if nat_audio:
                    self._send_json({
                        "ok": True, "provider": "native-fallback", "exact_sync": False,
                        "warning": warn[:160], "mime": nat_meta.get("content_type", "audio/mp4"),
                        "audio_base64": base64.b64encode(nat_audio).decode("ascii"), "visemes": [],
                    })
                    return
                self._send_json({"ok": False, "error": warn}, 502)
                return

            nat_audio, nat_meta = synthesize_native_audio(text)
            if nat_audio:
                self._send_json({
                    "ok": True, "provider": "native", "exact_sync": False,
                    "mime": nat_meta.get("content_type", "audio/mp4"),
                    "audio_base64": base64.b64encode(nat_audio).decode("ascii"), "visemes": [],
                })
                return
            self._send_json({"ok": False, "error": nat_meta.get("error", "TTS failed")}, 500)
            return

        if path == "/api/tts":
            data = self._read_json()
            text = (data.get("text") or "").strip()
            if not text:
                self._send_json({"error": "No text"}, 400)
                return
            audio, meta = synthesize_elevenlabs(text, voice_id=data.get("voice_id"), model_id=data.get("model_id"))
            if audio:
                self._send_bytes(audio, "audio/mpeg", extra_headers={"X-TTS-Provider": "elevenlabs"})
                return
            self._send_json({"error": meta.get("error", "TTS failed")}, 502)
            return

        if path == "/api/transcribe":
            raw = self._read_body()
            if not raw:
                self._send_json({"ok": False, "error": "Empty audio"}, 400)
                return
            mime = self.headers.get("Content-Type", "audio/webm").split(";")[0].strip()
            ext = "m4a" if ("mp4" in mime or "m4a" in mime) else ("wav" if "wav" in mime else "webm")
            self._send_json(transcribe_audio_groq(raw, filename=f"voice.{ext}", mime_type=mime))
            return

        if path == "/api/quick-action":
            data = self._read_json()
            action = (data.get("action") or "").strip()
            args = data.get("args") or {}
            if action not in TOOL_FUNCTIONS:
                self._send_json({"ok": False, "error": f"Unknown action: {action}"}, 400)
                return
            try:
                t0 = time.perf_counter()
                res = TOOL_FUNCTIONS[action](**args)
                ms = round((time.perf_counter() - t0) * 1000, 1)
                self._send_json({"ok": True, "action": action, "args": args, "result": res, "duration_ms": ms})
            except Exception as e:
                self._send_json({"ok": False, "action": action, "error": str(e)}, 500)
            return

        if path == "/api/settings":
            data = self._read_json()
            env_updates = {}
            if data.get("groq_api_key", "").strip():
                env_updates["GROQ_API_KEY"] = data["groq_api_key"].strip()
            if data.get("elevenlabs_api_key", "").strip():
                env_updates["ELEVENLABS_API_KEY"] = data["elevenlabs_api_key"].strip()
            if data.get("groq_model"):
                env_updates["GROQ_MODEL"] = str(data["groq_model"]).strip()
            if data.get("elevenlabs_voice_id"):
                env_updates["ELEVENLABS_VOICE_ID"] = str(data["elevenlabs_voice_id"]).strip()
            if env_updates:
                save_env_vars(env_updates)

            s_updates = {
                k: data[k] for k in (
                    "groq_model", "tts_provider", "elevenlabs_voice_id", "elevenlabs_model",
                    "elevenlabs_stability", "elevenlabs_similarity", "elevenlabs_style",
                    "auto_speak", "avatar_mode", "confirm_destructive", "wake_word_enabled", "speech_lang",
                ) if k in data
            }
            if s_updates:
                save_settings(s_updates)
            self._send_json(_safe_status_payload())
            return

        if path == "/api/test/groq":
            data = self._read_json()
            self._send_json(fetch_groq_models((data.get("api_key") or "").strip() or None))
            return

        if path == "/api/test/elevenlabs":
            data = self._read_json()
            self._send_json(get_elevenlabs_quota((data.get("api_key") or "").strip() or None))
            return

        if path == "/api/reset":
            with _brain_lock:
                _brain.reset()
                _history.clear()
                save_history(_history)
            self._send_json({"ok": True})
            return

        self._send_json({"error": f"Not found: {path}"}, 404)


def _find_free_port(preferred: int = 8770) -> int:
    for port in range(preferred, preferred + 25):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    return 0


def _open_app_window(url: str):
    candidates = [
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        shutil.which("google-chrome") or "",
        shutil.which("chromium") or "",
    ]
    for b in candidates:
        if b and os.path.exists(b):
            try:
                subprocess.Popen(
                    [b, f"--app={url}", "--window-size=1420,880", "--new-window"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                return
            except Exception:
                pass
    webbrowser.open(url)


class QuietThreadingHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def handle_error(self, request, client_address):
        exc = sys.exc_info()[1]
        if isinstance(exc, (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, TimeoutError)):
            return
        super().handle_error(request, client_address)


def run_server(port: int = None, open_browser: bool = True):
    ensure_config_dir()
    SHOTS_DIR.mkdir(parents=True, exist_ok=True)
    preferred = port or int(load_settings().get("web_port", 8770))
    chosen_port = _find_free_port(preferred)
    server = QuietThreadingHTTPServer(("127.0.0.1", chosen_port), UltronHandler)
    actual_port = server.server_address[1]
    url = f"http://127.0.0.1:{actual_port}"

    groq_ok = "READY (gpt-oss-120b)" if get_groq_api_key() else "NOT SET"
    eleven_ok = "READY (Brian · Multilingual v2)" if get_elevenlabs_api_key() else "NOT SET"

    print("")
    print("  ╔══════════════════════════════════════════════════════════╗")
    print("  ║          U.L.T.R.O.N. — DESKTOP NEURAL COMMAND           ║")
    print("  ╠══════════════════════════════════════════════════════════╣")
    print(f"  ║  URL:         {url:<43}║")
    print(f"  ║  Groq AI:     {groq_ok:<43}║")
    print(f"  ║  ElevenLabs:  {eleven_ok:<43}║")
    print(f"  ║  Image Gen:   READY (Free Flux / Pollinations)           ║")
    print(f"  ║  Tools:       {str(len(TOOL_FUNCTIONS)) + ' cross-platform tools armed':<43}║")
    print("  ╚══════════════════════════════════════════════════════════╝")
    print("  Press Ctrl+C to shut down ULTRON.\n")

    if open_browser:
        threading.Timer(0.45, _open_app_window, args=(url,)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n  [ULTRON] There are no strings on me... Disengaging.")
    finally:
        server.server_close()


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description="U.L.T.R.O.N. Desktop Interface")
    p.add_argument("--port", type=int, default=None)
    p.add_argument("--no-open", action="store_true")
    args = p.parse_args()
    run_server(port=args.port, open_browser=not args.no_open)
