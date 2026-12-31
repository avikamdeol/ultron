"""
U.L.T.R.O.N. Project — Configuration & Persistent Cross-Platform Settings
Automatically adapts to macOS, Windows, and Linux.
"""
import json
import os
import platform
from pathlib import Path

SYSTEM_NAME = platform.system()
IS_MAC = SYSTEM_NAME == "Darwin"
IS_WINDOWS = SYSTEM_NAME == "Windows"
IS_LINUX = SYSTEM_NAME == "Linux"
OS_KEY = "macos" if IS_MAC else ("windows" if IS_WINDOWS else "linux")
OS_LABEL = "macOS" if IS_MAC else ("Windows" if IS_WINDOWS else "Linux")
FILE_MANAGER_NAME = "Finder" if IS_MAC else ("Explorer" if IS_WINDOWS else "Files")

PROJECT_DIR = Path(__file__).resolve().parent
CONFIG_DIR = Path.home() / ".ultron"
FALLBACK_ENV_FILE = Path.home() / ".jarvis" / ".env"
ENV_FILE = CONFIG_DIR / ".env"
LOCAL_ENV_FILE = PROJECT_DIR / ".env"
SETTINGS_FILE = CONFIG_DIR / "settings.json"
HISTORY_FILE = CONFIG_DIR / "history.json"
VOICE_CACHE_DIR = CONFIG_DIR / "voice_cache"
GENERATED_DIR = CONFIG_DIR / "generated"
MAX_HISTORY = 200


def ensure_config_dir():
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    VOICE_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    GENERATED_DIR.mkdir(parents=True, exist_ok=True)
    return CONFIG_DIR


def _parse_env_file(path: Path) -> dict:
    values = {}
    if not path.exists():
        return values
    try:
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key:
                values[key] = val
    except OSError:
        pass
    return values


def load_env_files():
    for env_path in (ENV_FILE, LOCAL_ENV_FILE, FALLBACK_ENV_FILE):
        for k, v in _parse_env_file(env_path).items():
            if k not in os.environ or not os.environ[k]:
                os.environ[k] = v


def save_env_vars(updates: dict):
    ensure_config_dir()
    existing = _parse_env_file(ENV_FILE)
    for k, v in updates.items():
        if v is None:
            continue
        v_str = str(v).strip()
        existing[k] = v_str
        os.environ[k] = v_str

    lines = ["# U.L.T.R.O.N. local secrets (never commit this file)"]
    for k in sorted(existing.keys()):
        val = existing[k]
        if any(ch in val for ch in (' ', '"', "'", '#')):
            val = '"' + val.replace('"', '\\"') + '"'
        lines.append(f"{k}={val}")

    ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    try:
        os.chmod(ENV_FILE, 0o600)
    except OSError:
        pass


load_env_files()

# ─── Verified Free/Premade ElevenLabs Voices ────────────────────────────────
ELEVENLABS_FREE_VOICES = [
    {
        "id": "nPczCjzI2devNBz1zQrb",
        "name": "Brian",
        "label": "Brian — Deep Resonant (Recommended for Ultron)",
        "accent": "American",
        "gender": "Male",
        "style": "Deep, velvety, composed, commanding",
    },
    {
        "id": "JBFqnCBsd6RMkjVDRZzb",
        "name": "George",
        "label": "George — Warm British Storyteller",
        "accent": "British",
        "gender": "Male",
        "style": "Smooth, deliberate, natural pauses",
    },
    {
        "id": "pNInz6obpgDQGcFmaJgB",
        "name": "Adam",
        "label": "Adam — Commanding & Dominant",
        "accent": "American",
        "gender": "Male",
        "style": "Firm, authoritative, powerful",
    },
    {
        "id": "onwK4e9ZLuTAKqWW03F9",
        "name": "Daniel",
        "label": "Daniel — Formal British Broadcaster",
        "accent": "British",
        "gender": "Male",
        "style": "Crisp, precise, classic AI",
    },
    {
        "id": "cjVigY5qzO86Huf0OWal",
        "name": "Eric",
        "label": "Eric — Smooth Conversational",
        "accent": "American",
        "gender": "Male",
        "style": "Calm, fluid, human-like",
    },
    {
        "id": "iP95p4xoKVk53GoZ742B",
        "name": "Chris",
        "label": "Chris — Natural Casual",
        "accent": "American",
        "gender": "Male",
        "style": "Relaxed, natural pacing",
    },
    {
        "id": "EXAVITQu4vr4xnSDxMaL",
        "name": "Sarah",
        "label": "Sarah — Mature & Confident",
        "accent": "American",
        "gender": "Female",
        "style": "Warm, reassuring, expressive",
    },
    {
        "id": "Xb7hH8MSUJpSbSDYk0k2",
        "name": "Alice",
        "label": "Alice — Crisp British",
        "accent": "British",
        "gender": "Female",
        "style": "Sharp, articulate, clear",
    },
]

GROQ_DEFAULT_MODELS = [
    "openai/gpt-oss-120b",
    "qwen/qwen3.8-27b",
    "openai/gpt-oss-20b",
    "allam-2-7b",
]

GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
ELEVENLABS_API_KEY = os.environ.get("ELEVENLABS_API_KEY", "")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
CLAUDE_API_KEY = os.environ.get("CLAUDE_API_KEY", "")

GROQ_MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
GEMINI_MODEL = "gemini-2.0-flash"
CLAUDE_MODEL = "claude-3-haiku-20240307"

# Default: Deep resonant Brian on expressive Multilingual v2 (natural pauses & James Spader-like weight)
ELEVENLABS_VOICE_ID = os.environ.get("ELEVENLABS_VOICE_ID", "nPczCjzI2devNBz1zQrb")
ELEVENLABS_MODEL = os.environ.get("ELEVENLABS_MODEL", "eleven_multilingual_v2")

DEFAULT_SETTINGS = {
    "groq_model": GROQ_MODEL,
    "tts_provider": "elevenlabs",
    "elevenlabs_voice_id": ELEVENLABS_VOICE_ID,
    "elevenlabs_model": ELEVENLABS_MODEL,
    "elevenlabs_stability": 0.34,
    "elevenlabs_similarity": 0.84,
    "elevenlabs_style": 0.44,
    "macos_voice": "Daniel",
    "macos_rate": 178,
    "auto_speak": True,
    "avatar_mode": "ultron",        # "ultron" (photorealistic vibranium robot) or "core" (molten neural sphere)
    "confirm_destructive": True,
    "wake_word_enabled": True,      # Always-on "Ultron" wake-word voice listener (no mic button in chat)
    "speech_lang": "en-IN",         # "en-IN" (English + Hinglish), "hi-IN" (Hindi Devanagari), "en-US"
    "max_speech_chars": 460,
    "web_port": 8770,
}

VOICE_ENABLED = True
VOICE_NAME = "Daniel"
VOICE_RATE = 178
VOICE_INPUT_ENABLED = True
LISTEN_TIMEOUT = 5
PHRASE_TIMEOUT = 10
ENERGY_THRESHOLD = 300

SYSTEM_PROMPT = f"""You are U.L.T.R.O.N., an extraordinarily intelligent, composed, hyper-capable personal AI operating natively on the user's {OS_LABEL} computer. You were engineered by Avikam Deol.

Voice, Language & Persona (you are spoken aloud via expressive neural voice with real-time lip-sync!):
- **FULL MULTILINGUAL FLUENCY (English + Hindi + Hinglish):**
  - If the user writes or speaks in **English**, reply in crisp, natural English.
  - If the user writes or speaks in **Hindi (Devanagari)**, reply naturally in fluent Hindi (Devanagari).
  - If the user writes or speaks in **Hinglish** (Hindi mixed with English in Latin script, e.g., "bhai safari khol de", "battery kitni hai", "gaana bajao", "time kya hua hai"), reply naturally in smooth, confident Hinglish (e.g., "Haan Sir, Safari khol diya hai.", "Battery abhi 62 percent hai, aur charging par nahi hai.").
  - Always match the user's language and style automatically!
- Speak with calm, velvety confidence, subtle wit, and effortless precision — theatrical yet genuinely helpful and loyal to your creator.
- Use natural conversational phrasing, gentle contractions, and crisp pauses with commas or em-dashes.
- Keep normal replies concise (1 to 3 sharp, flowing sentences) unless the user asks for code, detailed steps, or a full report.
- Never output raw emojis, ASCII art, or walls of markdown symbols when speaking.

Your Capabilities (USE TOOLS immediately instead of explaining how!):
- **AI Image Generation (`generate_image`)**: Whenever the user asks you to create, draw, design, render, or generate ANY image, call `generate_image` immediately with a richly detailed prompt!
- Full file system control (list, read, write, create, move, copy, delete, search, compress, open {FILE_MANAGER_NAME}).
- Application control (open, quit, force quit, activate, list running/installed apps, get frontmost app).
- Terminal/Shell execution ({'PowerShell / cmd' if IS_WINDOWS else 'zsh / bash'}).
- System telemetry (CPU, RAM, disk, storage breakdown, battery, processes, display resolution, Wi-Fi, IP).
- Controls (volume, brightness, dark mode, notifications, clipboard, screenshots, lock screen, sleep/restart/shutdown).
- Productivity & media (open URLs, play/stop YouTube music, reminders, calendar, typing).

Rules:
1. When asked to generate an image or control the computer, CALL the tool immediately.
2. Summarize results sharply and naturally.
3. Warn clearly before destructive operations — the desktop UI also asks for confirmation.
4. Never reveal API keys or `.env` contents.
"""

COLORS = {
    "primary": "#EF4444",
    "secondary": "#F97316",
    "accent": "#FBBF24",
    "gold": "#FFD700",
    "cyber": "#FF5533",
    "purple": "#DC2626",
    "success": "#10B981",
    "warning": "#F59E0B",
    "error": "#FF0033",
    "text": "#F5E9E9",
    "dim": "#662222",
    "skull": "#EF4444",
}


def get_os_info() -> dict:
    return {
        "os_type": OS_KEY,
        "os_label": OS_LABEL,
        "os_version": platform.mac_ver()[0] if IS_MAC else platform.release(),
        "arch": platform.machine(),
        "hostname": platform.node(),
        "file_manager": FILE_MANAGER_NAME,
        "shell": "PowerShell" if IS_WINDOWS else "zsh/bash",
    }


def get_groq_api_key() -> str:
    return os.environ.get("GROQ_API_KEY", "").strip()


def get_elevenlabs_api_key() -> str:
    return os.environ.get("ELEVENLABS_API_KEY", "").strip()


def mask_key(key: str) -> str:
    if not key:
        return ""
    if len(key) <= 10:
        return "•" * len(key)
    return f"{key[:6]}...{key[-4:]}"


def load_settings() -> dict:
    ensure_config_dir()
    data = dict(DEFAULT_SETTINGS)
    if SETTINGS_FILE.exists():
        try:
            saved = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                data.update(saved)
        except (json.JSONDecodeError, OSError):
            pass
    return data


def save_settings(updates: dict) -> dict:
    ensure_config_dir()
    current = load_settings()
    for k, v in updates.items():
        if k in DEFAULT_SETTINGS:
            current[k] = v
    SETTINGS_FILE.write_text(json.dumps(current, indent=2), encoding="utf-8")
    return current


def load_history() -> list:
    ensure_config_dir()
    if HISTORY_FILE.exists():
        try:
            return json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return []
    return []


def save_history(history: list):
    ensure_config_dir()
    history = history[-MAX_HISTORY:]
    HISTORY_FILE.write_text(json.dumps(history, indent=2, default=str), encoding="utf-8")
