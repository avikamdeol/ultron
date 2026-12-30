"""
J.A.R.V.I.S. Groq AI Brain — OpenAI-compatible Chat Completions + Full 50-Tool macOS Calling + Whisper STT
"""
import json
import re
import time
import uuid
from typing import Callable, Dict, List, Optional, Tuple

import requests

from config import (
    GROQ_DEFAULT_MODELS,
    SYSTEM_PROMPT,
    get_groq_api_key,
    load_settings,
)
from core.tools import TOOL_FUNCTIONS

GROQ_BASE = "https://api.groq.com/openai/v1"

# ─── Destructive / Risky Operation Classifier ───────────────────────────────
DESTRUCTIVE_TOOLS = {
    "delete_path": "Permanently deletes a file or directory.",
    "empty_trash": "Permanently empties macOS Trash.",
    "restart_system": "Restarts your Mac immediately.",
    "shutdown_system": "Shuts down your Mac immediately.",
    "force_quit_app": "Force-terminates an application without saving.",
    "kill_process": "Kills matching running processes.",
}

_RISKY_SHELL_PATTERNS = [
    r"\brm\s+-[a-zA-Z]*[rf]",
    r"\bsudo\b",
    r"\bmkfs\b",
    r"\bdd\s+if=",
    r"\bdiskutil\s+erase",
    r"\bshutdown\b",
    r"\breboot\b",
    r"\bhalt\b",
    r"\bkillall\b",
    r"\bpkill\s+-9\b",
    r"\bchmod\s+-R\s+777\b",
    r">\s*/dev/",
    r"\bcurl\b.*\|\s*(sh|bash|zsh)",
]


def is_destructive_call(tool_name: str, args: dict) -> Tuple[bool, str]:
    """Return (is_destructive, human_reason) for safety confirmation prompts."""
    if tool_name in DESTRUCTIVE_TOOLS:
        return True, DESTRUCTIVE_TOOLS[tool_name]
    if tool_name == "run_shell_command":
        cmd = str((args or {}).get("command", ""))
        for pat in _RISKY_SHELL_PATTERNS:
            if re.search(pat, cmd, re.IGNORECASE):
                return True, f"Potentially destructive shell command detected: {cmd}"
    return False, ""


def _fn(name: str, desc: str, props: dict = None, required: list = None) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": desc,
            "parameters": {
                "type": "object",
                "properties": props or {},
                "required": required or [],
            },
        },
    }


GROQ_TOOLS = [
    # AI Image Generation
    _fn("generate_image", "Generate a high-resolution Groq-enhanced AI image from a text description. Use whenever the user asks to create, draw, design, render, or generate an image.",
        {
            "prompt": {"type": "string", "description": "Rich, descriptive prompt for the image."},
            "style": {"type": "string", "enum": ["photorealistic", "scifi", "cyberpunk", "cinematic", "anime", "minimal", "none"]},
            "quality": {"type": "string", "enum": ["ultra", "flux", "fast"]},
            "width": {"type": "integer", "description": "Width in pixels (512-1440, default 1024)."},
            "height": {"type": "integer", "description": "Height in pixels (512-1440, default 1024)."},
        }, ["prompt"]),
    # File System
    _fn("list_directory", "List files and folders in a directory.",
        {"path": {"type": "string", "description": "Directory path (~ for home)."},
         "show_hidden": {"type": "boolean", "description": "Show hidden files."}}),
    _fn("read_file", "Read contents of a text file.",
        {"path": {"type": "string", "description": "File path."},
         "max_lines": {"type": "integer", "description": "Max lines to read."}}, ["path"]),
    _fn("write_file", "Write content to a file. Creates parent dirs if needed.",
        {"path": {"type": "string"}, "content": {"type": "string"}}, ["path", "content"]),
    _fn("create_directory", "Create a new directory.",
        {"path": {"type": "string"}}, ["path"]),
    _fn("delete_path", "Permanently delete a file or directory. DESTRUCTIVE.",
        {"path": {"type": "string"}}, ["path"]),
    _fn("move_path", "Move or rename a file or directory.",
        {"source": {"type": "string"}, "destination": {"type": "string"}}, ["source", "destination"]),
    _fn("copy_path", "Copy a file or directory.",
        {"source": {"type": "string"}, "destination": {"type": "string"}}, ["source", "destination"]),
    _fn("search_files", "Search for files matching a glob pattern.",
        {"directory": {"type": "string"}, "pattern": {"type": "string"}, "recursive": {"type": "boolean"}}, ["pattern"]),
    _fn("get_file_info", "Get metadata for a file or directory.",
        {"path": {"type": "string"}}, ["path"]),
    _fn("search_with_spotlight", "Search files on macOS via Spotlight (mdfind).",
        {"query": {"type": "string"}, "limit": {"type": "integer"}}, ["query"]),
    _fn("compress_files", "Compress comma-separated paths into a zip archive.",
        {"paths": {"type": "string"}, "output_path": {"type": "string"}}, ["paths"]),
    # Applications
    _fn("open_application", "Open/launch a macOS application (e.g., Safari, Chrome, Notes, Finder, VS Code).",
        {"app_name": {"type": "string"}}, ["app_name"]),
    _fn("close_application", "Quit a macOS application gracefully.",
        {"app_name": {"type": "string"}}, ["app_name"]),
    _fn("force_quit_app", "Force kill an application immediately. DESTRUCTIVE.",
        {"app_name": {"type": "string"}}, ["app_name"]),
    _fn("activate_application", "Bring an open application to the foreground.",
        {"app_name": {"type": "string"}}, ["app_name"]),
    _fn("list_running_apps", "List all running visible macOS applications."),
    _fn("list_installed_apps", "List all installed macOS applications."),
    _fn("get_frontmost_app", "Get the currently focused macOS application."),
    # Shell
    _fn("run_shell_command", "Execute any macOS shell/terminal command (git, python, brew, npm, ls, etc.).",
        {"command": {"type": "string"}, "timeout": {"type": "integer"}}, ["command"]),
    # System Info
    _fn("get_system_info", "Get OS, CPU, RAM, disk, and battery info."),
    _fn("get_running_processes", "List top processes sorted by 'cpu' or 'memory'.",
        {"sort_by": {"type": "string", "enum": ["cpu", "memory"]}, "limit": {"type": "integer"}}),
    _fn("get_battery_status", "Get battery percentage and charging state."),
    _fn("get_disk_usage", "Get disk space usage for a path.",
        {"path": {"type": "string"}}),
    _fn("get_storage_breakdown", "Get storage usage breakdown by home folders."),
    _fn("get_current_datetime", "Get current local date and time."),
    _fn("get_screen_resolution", "Get display screen resolution."),
    _fn("get_wifi_info", "Get active Wi-Fi network info."),
    _fn("get_ip_address", "Get local and public IP addresses."),
    # Controls
    _fn("set_volume", "Set macOS output volume from 0 to 100.",
        {"level": {"type": "integer"}}, ["level"]),
    _fn("set_brightness", "Set screen brightness from 0 to 100.",
        {"level": {"type": "integer"}}, ["level"]),
    _fn("toggle_dark_mode", "Toggle macOS Dark Mode / Light Mode."),
    _fn("toggle_do_not_disturb", "Toggle Do Not Disturb / Focus mode."),
    _fn("take_screenshot", "Capture a screenshot to a PNG file.",
        {"save_path": {"type": "string", "description": "Optional path; defaults to ~/Desktop/jarvis_shot_<timestamp>.png"}}),
    _fn("send_notification", "Display a native macOS notification banner.",
        {"title": {"type": "string"}, "message": {"type": "string"}}, ["title", "message"]),
    _fn("open_url", "Open a URL in the default web browser.",
        {"url": {"type": "string"}}, ["url"]),
    _fn("open_finder_at", "Open Finder at a specific folder path.",
        {"path": {"type": "string"}}),
    _fn("get_clipboard", "Read current macOS clipboard text."),
    _fn("set_clipboard", "Copy text to the macOS clipboard.",
        {"text": {"type": "string"}}, ["text"]),
    _fn("empty_trash", "Empty macOS Trash permanently. DESTRUCTIVE."),
    _fn("lock_screen", "Lock/sleep the display."),
    _fn("kill_process", "Force kill a process by name. DESTRUCTIVE.",
        {"process_name": {"type": "string"}}, ["process_name"]),
    _fn("sleep_system", "Put the Mac to sleep."),
    _fn("restart_system", "Restart the Mac. DESTRUCTIVE."),
    _fn("shutdown_system", "Shut down the Mac. DESTRUCTIVE."),
    # Productivity & Input & Media
    _fn("create_reminder", "Create a reminder in Apple Reminders.",
        {"title": {"type": "string"}, "notes": {"type": "string"}}, ["title"]),
    _fn("get_calendar_events", "Get today's events from Apple Calendar."),
    _fn("type_text", "Type text into the currently focused macOS window.",
        {"text": {"type": "string"}}, ["text"]),
    _fn("play_youtube", "Search and play music or a video from YouTube.",
        {"query": {"type": "string"}}, ["query"]),
    _fn("stop_music", "Stop currently playing background music."),
    _fn("pause_resume_music", "Pause or resume background music playback."),
]


def fetch_groq_models(api_key: Optional[str] = None) -> dict:
    """Validate a Groq API key and return available chat models."""
    key = (api_key if api_key is not None else get_groq_api_key()).strip()
    if not key:
        return {"ok": False, "configured": False, "models": GROQ_DEFAULT_MODELS, "error": "No Groq API key configured."}
    try:
        resp = requests.get(
            f"{GROQ_BASE}/models",
            headers={"Authorization": f"Bearer {key}"},
            timeout=10,
        )
        if resp.status_code != 200:
            return {
                "ok": False,
                "configured": True,
                "status_code": resp.status_code,
                "models": GROQ_DEFAULT_MODELS,
                "error": f"Groq HTTP {resp.status_code}: {resp.text[:200]}",
            }
        raw = resp.json().get("data", [])
        skip_tokens = ("whisper", "guard", "tts", "playai", "embed", "rerank", "orpheus")
        chat_models = sorted([
            m["id"] for m in raw
            if m.get("id") and not any(tok in m["id"].lower() for tok in skip_tokens)
        ])
        # Put preferred models first
        ordered = [m for m in GROQ_DEFAULT_MODELS if m in chat_models]
        for m in chat_models:
            if m not in ordered:
                ordered.append(m)
        return {
            "ok": True,
            "configured": True,
            "models": ordered or GROQ_DEFAULT_MODELS,
        }
    except Exception as e:
        return {"ok": False, "configured": True, "models": GROQ_DEFAULT_MODELS, "error": str(e)}


def transcribe_audio_groq(audio_bytes: bytes, filename: str = "speech.webm", mime_type: str = "audio/webm") -> dict:
    """Transcribe recorded browser audio via Groq Whisper (whisper-large-v3-turbo)."""
    key = get_groq_api_key()
    if not key:
        return {"ok": False, "error": "GROQ_API_KEY not configured for Whisper transcription."}
    try:
        resp = requests.post(
            f"{GROQ_BASE}/audio/transcriptions",
            headers={"Authorization": f"Bearer {key}"},
            files={"file": (filename, audio_bytes, mime_type)},
            data={"model": "whisper-large-v3-turbo", "response_format": "json"},
            timeout=25,
        )
        if resp.status_code != 200:
            return {"ok": False, "error": f"Whisper HTTP {resp.status_code}: {resp.text[:200]}"}
        text = (resp.json().get("text") or "").strip()
        return {"ok": True, "text": text}
    except Exception as e:
        return {"ok": False, "error": str(e)}


class GroqBrain:
    """Stateful multi-turn Groq brain with macOS tool execution and safety confirmation hooks."""

    def __init__(self, model: Optional[str] = None, max_history_messages: int = 28):
        self.model_override = model
        self.max_history_messages = max_history_messages
        self.messages: List[dict] = []
        # Pending destructive tool calls awaiting user approval in the Web UI: {token: {...}}
        self.pending_confirmations: Dict[str, dict] = {}

    @property
    def model(self) -> str:
        if self.model_override:
            return self.model_override
        return load_settings().get("groq_model", "openai/gpt-oss-120b")

    def reset(self):
        self.messages = []
        self.pending_confirmations.clear()

    def _trim_history(self):
        if len(self.messages) <= self.max_history_messages:
            return
        trimmed = self.messages[-self.max_history_messages:]
        # Ensure we don't start mid-tool sequence
        while trimmed and trimmed[0].get("role") == "tool":
            trimmed.pop(0)
        self.messages = trimmed

    def _call_groq(self, messages: List[dict], use_tools: bool = True, model_override: Optional[str] = None) -> dict:
        key = get_groq_api_key()
        if not key:
            raise RuntimeError("GROQ_API_KEY is not configured. Open Settings and enter your Groq API key.")

        active_model = model_override or self.model
        payload = {
            "model": active_model,
            "messages": [{"role": "system", "content": SYSTEM_PROMPT}] + messages,
            "temperature": 0.6,
            "max_tokens": 1100,
        }
        if use_tools:
            payload["tools"] = GROQ_TOOLS
            payload["tool_choice"] = "auto"

        resp = requests.post(
            f"{GROQ_BASE}/chat/completions",
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=45,
        )
        # Retry once cleanly on Groq rate limit (429) or fall back to fast 20B model
        if resp.status_code == 429 and active_model != "openai/gpt-oss-20b":
            wait_s = min(float(resp.headers.get("retry-after", "1.2") or 1.2), 2.5)
            time.sleep(wait_s)
            return self._call_groq(messages, use_tools=use_tools, model_override="openai/gpt-oss-20b")

        if resp.status_code != 200:
            body = resp.text[:400]
            # Retry once without tools if the selected model rejects tool schema
            if use_tools and resp.status_code == 400 and ("tool" in body.lower() or "function" in body.lower()):
                return self._call_groq(messages, use_tools=False, model_override=active_model)
            raise RuntimeError(f"Groq API HTTP {resp.status_code}: {body}")
        return resp.json()

    def _execute_tool(self, name: str, args: dict) -> Tuple[dict, float]:
        t0 = time.perf_counter()
        if name not in TOOL_FUNCTIONS:
            return {"error": f"Unknown tool: {name}"}, 0.0
        try:
            result = TOOL_FUNCTIONS[name](**(args or {}))
            if not isinstance(result, dict):
                result = {"result": result}
        except Exception as e:
            result = {"error": str(e)}
        ms = round((time.perf_counter() - t0) * 1000, 1)
        return result, ms

    def process(
        self,
        user_input: str,
        on_tool_call: Optional[Callable[[str, dict], None]] = None,
        on_tool_result: Optional[Callable[[str, dict], None]] = None,
        confirm_destructive: bool = False,
    ) -> str:
        """Simple string-returning interface (compatible with CLI main.py)."""
        result = self.process_rich(
            user_input=user_input,
            on_tool_call=on_tool_call,
            on_tool_result=on_tool_result,
            confirm_destructive=confirm_destructive,
        )
        return result.get("response", "Operation complete, Sir.")

    def process_rich(
        self,
        user_input: str,
        on_tool_call: Optional[Callable[[str, dict], None]] = None,
        on_tool_result: Optional[Callable[[str, dict], None]] = None,
        confirm_destructive: bool = True,
    ) -> dict:
        """
        Process a user prompt via Groq with full tool-calling trace and optional
        destructive-action confirmation pausing.
        """
        self.messages.append({"role": "user", "content": user_input})
        self._trim_history()
        tool_trace = []

        for _ in range(8):
            try:
                data = self._call_groq(self.messages, use_tools=True)
            except Exception as e:
                # Roll back dangling user prompt on hard API error if no progress made
                return {
                    "ok": False,
                    "response": f"Communication error, Sir: {e}",
                    "tools": tool_trace,
                    "model": self.model,
                    "source": "groq_error",
                }

            choice = (data.get("choices") or [{}])[0]
            msg = choice.get("message") or {}
            tool_calls = msg.get("tool_calls") or []

            assistant_entry = {"role": "assistant", "content": msg.get("content") or ""}
            if tool_calls:
                assistant_entry["tool_calls"] = tool_calls
            self.messages.append(assistant_entry)

            if not tool_calls:
                reply = (msg.get("content") or "Operation complete, Sir.").strip()
                # Strip accidental <think>...</think> blocks from reasoning models like Qwen3
                reply = re.sub(r"<think>[\s\S]*?</think>", "", reply).strip() or "Operation complete, Sir."
                return {
                    "ok": True,
                    "response": reply,
                    "tools": tool_trace,
                    "model": self.model,
                    "source": "groq",
                }

            # Execute tool calls (or pause if destructive and confirmation is enabled)
            for idx, tc in enumerate(tool_calls):
                tc_id = tc.get("id") or f"call_{uuid.uuid4().hex[:8]}"
                fn_info = tc.get("function") or {}
                name = fn_info.get("name", "")
                raw_args = fn_info.get("arguments") or "{}"
                try:
                    args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
                except json.JSONDecodeError:
                    args = {}

                destructive, reason = is_destructive_call(name, args)
                if confirm_destructive and destructive:
                    token = uuid.uuid4().hex[:12]
                    remaining = tool_calls[idx + 1:]
                    self.pending_confirmations[token] = {
                        "token": token,
                        "tool_call_id": tc_id,
                        "name": name,
                        "args": args,
                        "reason": reason,
                        "remaining_tool_calls": remaining,
                        "tool_trace": list(tool_trace),
                    }
                    return {
                        "ok": True,
                        "needs_confirmation": True,
                        "confirmation": {
                            "token": token,
                            "name": name,
                            "args": args,
                            "reason": reason,
                        },
                        "response": f"Before I proceed, Sir: {reason} Please confirm if you'd like me to execute {name}.",
                        "tools": tool_trace,
                        "model": self.model,
                        "source": "groq_confirm",
                    }

                if on_tool_call:
                    on_tool_call(name, args)
                result, ms = self._execute_tool(name, args)
                if on_tool_result:
                    on_tool_result(name, result)
                tool_trace.append({
                    "name": name,
                    "args": args,
                    "result": result,
                    "duration_ms": ms,
                })
                self.messages.append({
                    "role": "tool",
                    "tool_call_id": tc_id,
                    "name": name,
                    "content": json.dumps(result, default=str)[:4500],
                })

        return {
            "ok": True,
            "response": "I completed the requested sequence of operations, Sir.",
            "tools": tool_trace,
            "model": self.model,
            "source": "groq",
        }

    def resolve_confirmation(self, token: str, approved: bool) -> dict:
        """Approve or deny a paused destructive tool call and let Groq wrap up naturally."""
        pending = self.pending_confirmations.pop(token, None)
        if not pending:
            return {"ok": False, "response": "That confirmation request has expired, Sir.", "tools": []}

        tool_trace = list(pending.get("tool_trace") or [])
        tc_id = pending["tool_call_id"]
        name = pending["name"]
        args = pending["args"]

        if approved:
            result, ms = self._execute_tool(name, args)
            tool_trace.append({"name": name, "args": args, "result": result, "duration_ms": ms, "confirmed": True})
            self.messages.append({
                "role": "tool",
                "tool_call_id": tc_id,
                "name": name,
                "content": json.dumps(result, default=str)[:4500],
            })
        else:
            result = {"cancelled": True, "reason": "User declined destructive operation."}
            tool_trace.append({"name": name, "args": args, "result": result, "duration_ms": 0, "cancelled": True})
            self.messages.append({
                "role": "tool",
                "tool_call_id": tc_id,
                "name": name,
                "content": json.dumps(result),
            })

        # Complete any remaining non-destructive tool calls from the same assistant turn
        for tc in pending.get("remaining_tool_calls") or []:
            r_id = tc.get("id") or f"call_{uuid.uuid4().hex[:8]}"
            fn_info = tc.get("function") or {}
            r_name = fn_info.get("name", "")
            try:
                r_args = json.loads(fn_info.get("arguments") or "{}")
            except json.JSONDecodeError:
                r_args = {}
            if approved:
                r_res, r_ms = self._execute_tool(r_name, r_args)
            else:
                r_res, r_ms = {"skipped": True, "reason": "Previous action declined."}, 0.0
            tool_trace.append({"name": r_name, "args": r_args, "result": r_res, "duration_ms": r_ms})
            self.messages.append({
                "role": "tool",
                "tool_call_id": r_id,
                "name": r_name,
                "content": json.dumps(r_res, default=str)[:4500],
            })

        # Let Groq deliver a crisp final summary
        try:
            data = self._call_groq(self.messages, use_tools=False)
            msg = (data.get("choices") or [{}])[0].get("message") or {}
            reply = re.sub(r"<think>[\s\S]*?</think>", "", (msg.get("content") or "")).strip()
            if not reply:
                reply = f"Confirmed and executed {name}, Sir." if approved else f"Understood, Sir. I cancelled {name}."
            self.messages.append({"role": "assistant", "content": reply})
            return {"ok": True, "response": reply, "tools": tool_trace, "model": self.model, "source": "groq"}
        except Exception:
            fallback = f"Executed {name}, Sir." if approved else f"Cancelled {name}, Sir."
            return {"ok": True, "response": fallback, "tools": tool_trace, "model": self.model, "source": "groq"}
