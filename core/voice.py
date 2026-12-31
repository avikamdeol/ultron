"""
J.A.R.V.I.S. Voice Module — Human-Like ElevenLabs Neural TTS + Prosody Pauses + Cross-Platform Fallback
Auto-detects macOS, Windows, and Linux for local playback and native voice fallback.
"""
import base64
import hashlib
import json
import os
import platform
import re
import subprocess
import tempfile
import threading
from pathlib import Path
from typing import Optional, Tuple

import requests

from config import (
    ELEVENLABS_FREE_VOICES,
    IS_LINUX,
    IS_MAC,
    IS_WINDOWS,
    VOICE_CACHE_DIR,
    ensure_config_dir,
    get_elevenlabs_api_key,
    load_settings,
)

try:
    import speech_recognition as sr
    SR_AVAILABLE = True
except ImportError:
    sr = None
    SR_AVAILABLE = False

ELEVENLABS_BASE = "https://api.elevenlabs.io/v1"


def humanize_for_speech(text: str, max_chars: int = 460) -> str:
    """
    Transform assistant text into warm, natural spoken dialogue with subtle
    conversational pauses (like ChatGPT Voice Mode) so ElevenLabs breathes
    and paces naturally instead of rushing through stiff text.
    """
    if not text:
        return ""
    s = str(text)
    s = re.sub(r"```[\s\S]*?```", " I've placed the code right on your screen. ", s)
    s = re.sub(r"https?://\S+", "", s)
    s = re.sub(r"`([^`]+)`", r"\1", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"\1", s)
    s = re.sub(r"\*([^*]+)\*", r"\1", s)
    s = re.sub(r"__([^_]+)__", r"\1", s)
    s = re.sub(r"_([^_]+)_", r"\1", s)
    s = re.sub(r"#{1,6}\s+", "", s)
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
    s = re.sub(r"^[\s•\-*]+", "", s, flags=re.MULTILINE)
    # Preserve ASCII + Hindi Devanagari (\u0900-\u097F) + natural punctuation (—, …, ।)
    s = re.sub(r"[^\x00-\x7F\u0900-\u097F—…।]+", " ", s)

    # Humanize common acronyms/symbols so speech sounds smooth in English & Hinglish
    s = s.replace("U.L.T.R.O.N.", "Ultron")
    s = s.replace("J.A.R.V.I.S.", "Jarvis")
    s = s.replace("CPU", "C P U")
    s = s.replace("RAM", "ram")
    s = s.replace("macOS", "Mac O S")
    s = s.replace("Wi-Fi", "Wi Fi")
    s = s.replace("%", " percent")
    s = re.sub(r"\s*;\s*", " — ", s)
    s = re.sub(r"\n+", "... ", s)

    # Natural breathing pause after introductory greetings/transitions
    s = re.sub(r"\b(Well|Alright|Okay|Sure|Got it|Done|Of course|Right|Look|Haan|Accha|Theek hai),\s+", r"\1... ", s, flags=re.IGNORECASE)
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"\.{4,}", "...", s)
    s = re.sub(r"\.\s*\.\.\.", "...", s)

    if max_chars and len(s) > max_chars:
        cut = s[:max_chars]
        last_stop = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "), cut.rfind("। "), cut.rfind("... "))
        if last_stop > max_chars * 0.45:
            s = cut[: last_stop + (3 if cut[last_stop : last_stop + 3] == "..." else 1)]
        else:
            s = cut.rsplit(" ", 1)[0] + "."
    return s.strip()


# Backwards-compat alias
clean_for_speech = humanize_for_speech


def _cache_path(text: str, voice_id: str, model_id: str, stability: float, similarity: float, style: float) -> Path:
    ensure_config_dir()
    digest = hashlib.sha256(
        f"{voice_id}|{model_id}|{stability:.2f}|{similarity:.2f}|{style:.2f}|{text}".encode("utf-8")
    ).hexdigest()[:24]
    return VOICE_CACHE_DIR / f"{digest}.mp3"


def get_elevenlabs_quota(api_key: Optional[str] = None) -> dict:
    key = (api_key if api_key is not None else get_elevenlabs_api_key()).strip()
    if not key:
        return {"ok": False, "configured": False, "error": "No ElevenLabs API key configured."}
    try:
        resp = requests.get(
            f"{ELEVENLABS_BASE}/user/subscription",
            headers={"xi-api-key": key},
            timeout=10,
        )
        if resp.status_code != 200:
            return {
                "ok": False,
                "configured": True,
                "status_code": resp.status_code,
                "error": f"ElevenLabs HTTP {resp.status_code}: {resp.text[:160]}",
            }
        data = resp.json()
        used = int(data.get("character_count", 0))
        limit = int(data.get("character_limit", 0))
        return {
            "ok": True,
            "configured": True,
            "tier": data.get("tier", "free"),
            "status": data.get("status", "active"),
            "character_count": used,
            "character_limit": limit,
            "remaining": max(0, limit - used),
            "voices": ELEVENLABS_FREE_VOICES,
        }
    except Exception as e:
        return {"ok": False, "configured": True, "error": str(e)}


def synthesize_elevenlabs(
    text: str,
    voice_id: Optional[str] = None,
    model_id: Optional[str] = None,
    stability: Optional[float] = None,
    similarity: Optional[float] = None,
    style: Optional[float] = None,
    api_key: Optional[str] = None,
    max_chars: Optional[int] = None,
) -> Tuple[Optional[bytes], dict]:
    """Generate expressive, human-like MP3 speech via ElevenLabs with SHA-256 disk caching."""
    settings = load_settings()
    key = (api_key if api_key is not None else get_elevenlabs_api_key()).strip()
    if not key:
        return None, {"error": "ElevenLabs API key is not set.", "provider": "none"}

    v_id = voice_id or settings.get("elevenlabs_voice_id", "JBFqnCBsd6RMkjVDRZzb")
    m_id = model_id or settings.get("elevenlabs_model", "eleven_multilingual_v2")
    stab = float(stability if stability is not None else settings.get("elevenlabs_stability", 0.36))
    sim = float(similarity if similarity is not None else settings.get("elevenlabs_similarity", 0.82))
    sty = float(style if style is not None else settings.get("elevenlabs_style", 0.38))
    limit_chars = int(max_chars if max_chars is not None else settings.get("max_speech_chars", 460))

    spoken = humanize_for_speech(text, max_chars=limit_chars)
    if not spoken:
        return None, {"error": "Nothing to speak.", "provider": "none"}

    c_path = _cache_path(spoken, v_id, m_id, stab, sim, sty)
    if c_path.exists() and c_path.stat().st_size > 200:
        return c_path.read_bytes(), {
            "provider": "elevenlabs",
            "cached": True,
            "voice_id": v_id,
            "model_id": m_id,
            "chars": len(spoken),
        }

    url = f"{ELEVENLABS_BASE}/text-to-speech/{v_id}?output_format=mp3_44100_128"
    payload = {
        "text": spoken,
        "model_id": m_id,
        "voice_settings": {
            "stability": stab,
            "similarity_boost": sim,
            "style": sty,
            "use_speaker_boost": True,
        },
    }
    try:
        resp = requests.post(
            url,
            json=payload,
            headers={
                "xi-api-key": key,
                "Content-Type": "application/json",
                "Accept": "audio/mpeg",
            },
            timeout=30,
        )
        # If multilingual_v2 hits an issue, fall back seamlessly to flash_v2_5
        if resp.status_code != 200 and m_id != "eleven_flash_v2_5":
            payload["model_id"] = "eleven_flash_v2_5"
            resp = requests.post(
                url,
                json=payload,
                headers={
                    "xi-api-key": key,
                    "Content-Type": "application/json",
                    "Accept": "audio/mpeg",
                },
                timeout=25,
            )
            m_id = "eleven_flash_v2_5"

        if resp.status_code != 200:
            return None, {
                "provider": "elevenlabs",
                "status_code": resp.status_code,
                "error": f"ElevenLabs HTTP {resp.status_code}: {resp.text[:220]}",
            }
        audio = resp.content
        if len(audio) > 200:
            try:
                c_path.write_bytes(audio)
            except OSError:
                pass
        return audio, {
            "provider": "elevenlabs",
            "cached": False,
            "voice_id": v_id,
            "model_id": m_id,
            "chars": len(spoken),
        }
    except Exception as e:
        return None, {"provider": "elevenlabs", "error": str(e)}


def _alignment_to_visemes(alignment: dict) -> list:
    """
    Convert ElevenLabs character-level millisecond timestamps into an expressive
    biomechanical viseme timeline for Pixar-grade robot lip-sync:
      open:  vertical jaw drop (0..1)
      wide:  horizontal mouth spread (0..1)
      round: lip rounding/pucker (0..1)
      teeth: upper synthetic edge / consonant crispness (0..1)
      seal:  firm bilabial closure (M, B, P)
    """
    chars = (alignment or {}).get("characters") or []
    starts = (alignment or {}).get("character_start_times_seconds") or []
    ends = (alignment or {}).get("character_end_times_seconds") or []
    n = min(len(chars), len(starts), len(ends))
    if n == 0:
        return []

    visemes = []
    i = 0
    while i < n:
        ch = (chars[i] or "").lower()
        t0 = float(starts[i])
        t1 = float(ends[i])

        # Check digraphs for realistic English articulation
        nxt = (chars[i + 1] or "").lower() if i + 1 < n else ""
        pair = ch + nxt

        if pair in ("th", "dh"):
            t1 = float(ends[i + 1])
            spec = ("th", 0.30, 0.56, 0.05, 0.85, 0.0)
            i += 2
        elif pair in ("sh", "ch"):
            t1 = float(ends[i + 1])
            spec = ("sh", 0.32, 0.25, 0.65, 0.72, 0.0)
            i += 2
        elif pair in ("oo", "ou", "ow"):
            t1 = float(ends[i + 1])
            spec = ("oo", 0.54, 0.14, 0.92, 0.0, 0.0)
            i += 2
        elif pair in ("ee", "ea", "ie"):
            t1 = float(ends[i + 1])
            spec = ("ee", 0.36, 0.92, 0.0, 0.45, 0.0)
            i += 2
        elif pair == "ph":
            t1 = float(ends[i + 1])
            spec = ("fv", 0.16, 0.62, 0.0, 0.92, 0.0)
            i += 2
        else:
            if ch in (" ", "\t", "\n", ".", ",", ";", ":", "!", "?", "—", "-", "…"):
                spec = ("rest", 0.0, 0.0, 0.0, 0.0, 0.0)
            elif ch in ("m", "b", "p"):
                spec = ("mbp", 0.02, 0.36, 0.08, 0.0, 1.0)
            elif ch in ("f", "v"):
                spec = ("fv", 0.16, 0.62, 0.0, 0.92, 0.0)
            elif ch in ("o",):
                spec = ("oh", 0.68, 0.18, 0.88, 0.0, 0.0)
            elif ch in ("u", "w", "q"):
                spec = ("oo", 0.40, 0.12, 0.95, 0.0, 0.0)
            elif ch in ("a",):
                spec = ("ah", 0.92, 0.60, 0.08, 0.18, 0.0)
            elif ch in ("e",):
                spec = ("eh", 0.56, 0.78, 0.0, 0.32, 0.0)
            elif ch in ("i", "y"):
                spec = ("ih", 0.42, 0.86, 0.0, 0.42, 0.0)
            elif ch in ("s", "z", "c", "x"):
                spec = ("sz", 0.18, 0.66, 0.0, 0.96, 0.0)
            elif ch in ("t", "d", "n", "l"):
                spec = ("td", 0.32, 0.52, 0.0, 0.58, 0.0)
            elif ch in ("r",):
                spec = ("rr", 0.34, 0.30, 0.52, 0.12, 0.0)
            elif ch in ("k", "g", "h", "j"):
                spec = ("kg", 0.44, 0.42, 0.16, 0.25, 0.0)
            # ─── Hindi Devanagari Lip-Sync Visemes ───
            elif ch in ("अ", "आ", "ा"):
                spec = ("ah", 0.90, 0.60, 0.08, 0.18, 0.0)
            elif ch in ("इ", "ई", "ि", "ी"):
                spec = ("ee", 0.36, 0.90, 0.0, 0.45, 0.0)
            elif ch in ("ए", "ऐ", "े", "ै"):
                spec = ("eh", 0.56, 0.78, 0.0, 0.32, 0.0)
            elif ch in ("ओ", "औ", "ो", "ौ"):
                spec = ("oh", 0.66, 0.18, 0.88, 0.0, 0.0)
            elif ch in ("उ", "ऊ", "ु", "ू"):
                spec = ("oo", 0.42, 0.12, 0.95, 0.0, 0.0)
            elif ch in ("प", "फ", "ब", "भ", "म"):
                spec = ("mbp", 0.02, 0.36, 0.08, 0.0, 1.0)
            elif ch in ("व",):
                spec = ("fv", 0.18, 0.62, 0.0, 0.88, 0.0)
            elif ch in ("त", "थ", "द", "ध", "न", "ट", "ठ", "ड", "ढ", "ण", "ल"):
                spec = ("td", 0.34, 0.52, 0.0, 0.56, 0.0)
            elif ch in ("स", "श", "ष", "ज", "ज़", "च", "छ"):
                spec = ("sz", 0.20, 0.66, 0.0, 0.92, 0.0)
            elif ch in ("र",):
                spec = ("rr", 0.34, 0.30, 0.52, 0.12, 0.0)
            elif ch in ("क", "ख", "ग", "घ", "ह", "य"):
                spec = ("kg", 0.46, 0.44, 0.14, 0.24, 0.0)
            elif "\u0900" <= ch <= "\u097f" and ch not in ("।", "्", "ं", "ँ", "ः"):
                spec = ("eh", 0.48, 0.56, 0.10, 0.25, 0.0)
            else:
                spec = ("rest", 0.0, 0.0, 0.0, 0.0, 0.0)
            i += 1

        visemes.append({
            "t0": round(t0, 3),
            "t1": round(max(t0 + 0.01, t1), 3),
            "v": spec[0],
            "open": spec[1],
            "wide": spec[2],
            "round": spec[3],
            "teeth": spec[4],
            "seal": spec[5],
        })

    # Merge adjacent identical visemes (reduces payload size cleanly)
    merged = []
    for item in visemes:
        if merged and merged[-1]["v"] == item["v"] and item["t0"] - merged[-1]["t1"] < 0.04:
            merged[-1]["t1"] = item["t1"]
        else:
            merged.append(item)
    return merged


def synthesize_elevenlabs_with_lipsync(
    text: str,
    voice_id: Optional[str] = None,
    model_id: Optional[str] = None,
    stability: Optional[float] = None,
    similarity: Optional[float] = None,
    style: Optional[float] = None,
    api_key: Optional[str] = None,
    max_chars: Optional[int] = None,
) -> dict:
    """
    Generate MP3 speech + exact millisecond-accurate viseme timeline via ElevenLabs
    `/with-timestamps` endpoint. Caches both audio and visemes on disk.
    """
    settings = load_settings()
    key = (api_key if api_key is not None else get_elevenlabs_api_key()).strip()
    if not key:
        return {"ok": False, "error": "ElevenLabs API key not configured.", "provider": "none"}

    v_id = voice_id or settings.get("elevenlabs_voice_id", "JBFqnCBsd6RMkjVDRZzb")
    m_id = model_id or settings.get("elevenlabs_model", "eleven_multilingual_v2")
    stab = float(stability if stability is not None else settings.get("elevenlabs_stability", 0.36))
    sim = float(similarity if similarity is not None else settings.get("elevenlabs_similarity", 0.82))
    sty = float(style if style is not None else settings.get("elevenlabs_style", 0.38))
    limit_chars = int(max_chars if max_chars is not None else settings.get("max_speech_chars", 460))

    spoken = humanize_for_speech(text, max_chars=limit_chars)
    if not spoken:
        return {"ok": False, "error": "Nothing to speak.", "provider": "none"}

    base_cache = _cache_path(spoken, v_id, m_id, stab, sim, sty)
    vis_cache = base_cache.with_suffix(".visemes.json")

    if base_cache.exists() and vis_cache.exists() and base_cache.stat().st_size > 200:
        try:
            visemes = json.loads(vis_cache.read_text(encoding="utf-8"))
            return {
                "ok": True,
                "provider": "elevenlabs",
                "cached": True,
                "exact_sync": True,
                "mime": "audio/mpeg",
                "voice_id": v_id,
                "model_id": m_id,
                "chars": len(spoken),
                "audio_base64": base64.b64encode(base_cache.read_bytes()).decode("ascii"),
                "visemes": visemes,
            }
        except Exception:
            pass

    url = f"{ELEVENLABS_BASE}/text-to-speech/{v_id}/with-timestamps?output_format=mp3_44100_128"
    payload = {
        "text": spoken,
        "model_id": m_id,
        "voice_settings": {
            "stability": stab,
            "similarity_boost": sim,
            "style": sty,
            "use_speaker_boost": True,
        },
    }
    try:
        resp = requests.post(
            url,
            json=payload,
            headers={"xi-api-key": key, "Content-Type": "application/json"},
            timeout=35,
        )
        if resp.status_code != 200 and m_id != "eleven_flash_v2_5":
            payload["model_id"] = "eleven_flash_v2_5"
            resp = requests.post(
                url,
                json=payload,
                headers={"xi-api-key": key, "Content-Type": "application/json"},
                timeout=28,
            )
            m_id = "eleven_flash_v2_5"

        if resp.status_code != 200:
            # Fallback to plain audio endpoint if timestamps endpoint ever rejects
            audio, meta = synthesize_elevenlabs(text, voice_id=v_id, model_id=m_id, stability=stab, similarity=sim, style=sty, api_key=key)
            if audio:
                return {
                    "ok": True,
                    "provider": "elevenlabs",
                    "cached": meta.get("cached", False),
                    "exact_sync": False,
                    "mime": "audio/mpeg",
                    "voice_id": v_id,
                    "model_id": m_id,
                    "chars": len(spoken),
                    "audio_base64": base64.b64encode(audio).decode("ascii"),
                    "visemes": [],
                }
            return {"ok": False, "provider": "elevenlabs", "error": f"ElevenLabs HTTP {resp.status_code}: {resp.text[:220]}"}

        data = resp.json()
        audio_b64 = data.get("audio_base64") or ""
        if not audio_b64:
            return {"ok": False, "provider": "elevenlabs", "error": "Empty audio_base64 from ElevenLabs."}

        audio_bytes = base64.b64decode(audio_b64)
        alignment = data.get("alignment") or data.get("normalized_alignment") or {}
        visemes = _alignment_to_visemes(alignment)

        try:
            base_cache.write_bytes(audio_bytes)
            vis_cache.write_text(json.dumps(visemes), encoding="utf-8")
        except OSError:
            pass

        return {
            "ok": True,
            "provider": "elevenlabs",
            "cached": False,
            "exact_sync": bool(visemes),
            "mime": "audio/mpeg",
            "voice_id": v_id,
            "model_id": m_id,
            "chars": len(spoken),
            "audio_base64": audio_b64,
            "visemes": visemes,
        }
    except Exception as e:
        return {"ok": False, "provider": "elevenlabs", "error": str(e)}


def synthesize_native_audio(text: str, voice_name: Optional[str] = None, rate: Optional[int] = None) -> Tuple[Optional[bytes], dict]:
    """Cross-platform native offline TTS synthesizer (macOS `say`, Windows SAPI, Linux `espeak`)."""
    settings = load_settings()
    spoken = humanize_for_speech(text, max_chars=520)
    if not spoken:
        return None, {"error": "Nothing to speak.", "provider": "none"}

    tmp_path = None
    try:
        if IS_MAC:
            v_name = voice_name or settings.get("macos_voice", "Daniel")
            v_rate = int(rate or settings.get("macos_rate", 188))
            fd, tmp_path = tempfile.mkstemp(suffix=".m4a", prefix="jarvis_tts_")
            os.close(fd)
            res = subprocess.run(
                ["say", "-v", v_name, "-r", str(v_rate), "--data-format=aac", "-o", tmp_path, spoken],
                capture_output=True, text=True, timeout=20,
            )
            if res.returncode != 0 or os.path.getsize(tmp_path) < 100:
                res = subprocess.run(
                    ["say", "-r", str(v_rate), "--data-format=aac", "-o", tmp_path, spoken],
                    capture_output=True, text=True, timeout=20,
                )
            if res.returncode == 0 and os.path.getsize(tmp_path) > 100:
                return Path(tmp_path).read_bytes(), {"provider": "native-macos", "content_type": "audio/mp4"}
            return None, {"provider": "native-macos", "error": res.stderr.strip() or "macOS say failed"}

        if IS_WINDOWS:
            fd, tmp_path = tempfile.mkstemp(suffix=".wav", prefix="jarvis_tts_")
            os.close(fd)
            esc = spoken.replace("'", "''")
            ps = (
                "Add-Type -AssemblyName System.Speech; "
                "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                f"$s.SetOutputToWaveFile('{tmp_path}'); "
                f"$s.Speak('{esc}'); $s.Dispose();"
            )
            res = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=25)
            if res.returncode == 0 and os.path.exists(tmp_path) and os.path.getsize(tmp_path) > 200:
                return Path(tmp_path).read_bytes(), {"provider": "native-windows", "content_type": "audio/wav"}
            return None, {"provider": "native-windows", "error": res.stderr.strip() or "Windows SAPI failed"}

        if IS_LINUX:
            fd, tmp_path = tempfile.mkstemp(suffix=".wav", prefix="jarvis_tts_")
            os.close(fd)
            for bin_name in ("espeak-ng", "espeak"):
                res = subprocess.run([bin_name, "-w", tmp_path, spoken], capture_output=True, timeout=20)
                if res.returncode == 0 and os.path.getsize(tmp_path) > 200:
                    return Path(tmp_path).read_bytes(), {"provider": "native-linux", "content_type": "audio/wav"}
        return None, {"provider": "native", "error": "No native TTS engine found on this OS."}
    except Exception as e:
        return None, {"provider": "native", "error": str(e)}
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


# Backwards-compat alias
synthesize_macos_aiff = synthesize_native_audio


class JarvisVoice:
    """Handle CLI/local voice output (ElevenLabs + OS-native fallback) and STT input."""

    def __init__(self, enabled=True, voice_name="Daniel", rate=188):
        self.enabled = enabled
        self.voice_name = voice_name
        self.rate = rate
        self._current_process = None
        self._tmp_audio = None
        self._lock = threading.Lock()
        self.listening = False

        if SR_AVAILABLE:
            self.recognizer = sr.Recognizer()
            self.recognizer.energy_threshold = 300
            self.recognizer.dynamic_energy_threshold = True
            self.recognizer.pause_threshold = 1.0
        else:
            self.recognizer = None

    def speak(self, text: str, async_mode: bool = True):
        if not self.enabled:
            return
        spoken = humanize_for_speech(text)
        if not spoken:
            return
        self.stop()
        if async_mode:
            threading.Thread(target=self._speak_worker, args=(spoken,), daemon=True).start()
        else:
            self._speak_worker(spoken)

    def _speak_worker(self, text: str):
        settings = load_settings()
        provider = settings.get("tts_provider", "elevenlabs")

        if provider == "elevenlabs" and get_elevenlabs_api_key():
            audio, _ = synthesize_elevenlabs(text)
            if audio:
                self._play_bytes(audio, suffix=".mp3")
                return

        if provider != "off":
            self._speak_native_direct(text)

    def _play_bytes(self, audio_bytes: bytes, suffix: str = ".mp3"):
        tmp_path = None
        try:
            fd, tmp_path = tempfile.mkstemp(suffix=suffix, prefix="jarvis_play_")
            with os.fdopen(fd, "wb") as f:
                f.write(audio_bytes)
            if IS_MAC:
                cmd = ["afplay", tmp_path]
            elif IS_WINDOWS:
                ps = (
                    "Add-Type -AssemblyName presentationCore; "
                    "$m = New-Object System.Windows.Media.MediaPlayer; "
                    f"$m.Open('{tmp_path}'); $m.Play(); Start-Sleep -Milliseconds 300; "
                    "while ($m.Position -lt $m.NaturalDuration.TimeSpan) { Start-Sleep -Milliseconds 120 }; "
                    "$m.Close();"
                )
                cmd = ["powershell", "-NoProfile", "-Command", ps]
            else:
                cmd = ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", tmp_path]

            with self._lock:
                self._tmp_audio = tmp_path
                self._current_process = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                proc = self._current_process
            proc.wait()
        except Exception:
            pass
        finally:
            with self._lock:
                self._current_process = None
                if tmp_path and os.path.exists(tmp_path):
                    try:
                        os.remove(tmp_path)
                    except OSError:
                        pass
                self._tmp_audio = None

    def _speak_native_direct(self, text: str):
        try:
            if IS_MAC:
                cmd = ["say", "-v", self.voice_name, "-r", str(self.rate), text]
            elif IS_WINDOWS:
                esc = text.replace("'", "''")
                cmd = ["powershell", "-NoProfile", "-Command", f"Add-Type -AssemblyName System.Speech; (New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak('{esc}')"]
            else:
                cmd = ["espeak", text]
            with self._lock:
                self._current_process = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                proc = self._current_process
            proc.wait()
        except Exception:
            pass
        finally:
            with self._lock:
                self._current_process = None

    def stop(self):
        with self._lock:
            if self._current_process:
                try:
                    self._current_process.terminate()
                except Exception:
                    pass
                self._current_process = None
            if self._tmp_audio and os.path.exists(self._tmp_audio):
                try:
                    os.remove(self._tmp_audio)
                except OSError:
                    pass
                self._tmp_audio = None

    def can_listen(self) -> bool:
        return SR_AVAILABLE and self.recognizer is not None

    def listen(self, timeout=5, phrase_timeout=10):
        if not self.can_listen():
            return None, "Speech recognition not available. Install: pip install SpeechRecognition PyAudio"
        self.listening = True
        try:
            with sr.Microphone() as source:
                self.recognizer.adjust_for_ambient_noise(source, duration=0.5)
                audio = self.recognizer.listen(source, timeout=timeout, phrase_time_limit=phrase_timeout)
            try:
                return self.recognizer.recognize_google(audio), None
            except sr.UnknownValueError:
                return None, "Couldn't understand. Please speak clearly."
            except sr.RequestError as e:
                return None, f"Speech service error: {e}"
        except sr.WaitTimeoutError:
            return None, "No speech detected. Timed out."
        except OSError as e:
            return None, f"Microphone error: {e}"
        except Exception as e:
            return None, f"Voice input error: {e}"
        finally:
            self.listening = False

    def toggle(self) -> bool:
        self.enabled = not self.enabled
        return self.enabled

    def set_voice(self, name: str):
        self.voice_name = name
