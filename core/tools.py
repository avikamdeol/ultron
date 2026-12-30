"""
J.A.R.V.I.S. Cross-Platform Core Tools — Auto-Detects macOS, Windows, and Linux
50+ native system operations covering files, apps, shell, hardware telemetry, media, and power.
"""
import datetime
import glob
import mimetypes
import os
import platform
import shutil
import signal
import subprocess
import sys
import zipfile
from pathlib import Path
from urllib.parse import quote_plus

SYSTEM_NAME = platform.system()
IS_MAC = SYSTEM_NAME == "Darwin"
IS_WINDOWS = SYSTEM_NAME == "Windows"
IS_LINUX = SYSTEM_NAME == "Linux"

_music_process = None


def _human_size(size_bytes: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(size_bytes) < 1024.0:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024.0
    return f"{size_bytes:.1f} PB"


def _root_drive() -> str:
    return os.path.splitdrive(os.path.expanduser("~"))[0] + "\\" if IS_WINDOWS else "/"


# ═══════════ FILE SYSTEM (Cross-Platform) ═══════════════════════════════════

def list_directory(path="~", show_hidden=False):
    path = os.path.expanduser(path)
    if not os.path.exists(path):
        return {"error": f"Path does not exist: {path}"}
    if not os.path.isdir(path):
        return {"error": f"Not a directory: {path}"}
    items = []
    try:
        for entry in sorted(os.scandir(path), key=lambda e: e.name.lower()):
            if not show_hidden and entry.name.startswith("."):
                continue
            try:
                stat = entry.stat()
                items.append({
                    "name": entry.name,
                    "type": "directory" if entry.is_dir() else "file",
                    "size": stat.st_size if entry.is_file() else None,
                    "modified": datetime.datetime.fromtimestamp(stat.st_mtime).isoformat(),
                })
            except (PermissionError, OSError):
                items.append({"name": entry.name, "type": "unknown", "error": "permission denied"})
    except PermissionError:
        return {"error": f"Permission denied: {path}"}
    return {"path": path, "count": len(items), "items": items}


def read_file(path, max_lines=200):
    path = os.path.expanduser(path)
    if not os.path.exists(path):
        return {"error": f"File does not exist: {path}"}
    if not os.path.isfile(path):
        return {"error": f"Not a file: {path}"}
    mime_type, _ = mimetypes.guess_type(path)
    file_size = os.path.getsize(path)
    if mime_type and not mime_type.startswith("text") and mime_type not in (
        "application/json", "application/xml", "application/javascript"
    ):
        return {"path": path, "type": mime_type, "size": file_size, "content": f"[Binary file — {mime_type}, {file_size} bytes]"}
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
        total = len(lines)
        return {"path": path, "size": file_size, "total_lines": total, "truncated": total > max_lines, "content": "".join(lines[:max_lines])}
    except Exception as e:
        return {"error": str(e)}


def write_file(path, content, create_dirs=True):
    path = os.path.expanduser(path)
    try:
        if create_dirs:
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return {"success": True, "path": path, "size": len(content)}
    except Exception as e:
        return {"error": str(e)}


def create_directory(path):
    path = os.path.expanduser(path)
    try:
        os.makedirs(path, exist_ok=True)
        return {"success": True, "path": path}
    except Exception as e:
        return {"error": str(e)}


def delete_path(path):
    path = os.path.expanduser(path)
    if not os.path.exists(path):
        return {"error": f"Path does not exist: {path}"}
    try:
        if os.path.isfile(path):
            os.remove(path)
            return {"success": True, "deleted": path, "type": "file"}
        shutil.rmtree(path)
        return {"success": True, "deleted": path, "type": "directory"}
    except Exception as e:
        return {"error": str(e)}


def move_path(source, destination):
    source, destination = os.path.expanduser(source), os.path.expanduser(destination)
    if not os.path.exists(source):
        return {"error": f"Source does not exist: {source}"}
    try:
        shutil.move(source, destination)
        return {"success": True, "from": source, "to": destination}
    except Exception as e:
        return {"error": str(e)}


def copy_path(source, destination):
    source, destination = os.path.expanduser(source), os.path.expanduser(destination)
    if not os.path.exists(source):
        return {"error": f"Source does not exist: {source}"}
    try:
        if os.path.isfile(source):
            os.makedirs(os.path.dirname(destination) or ".", exist_ok=True)
            shutil.copy2(source, destination)
        else:
            shutil.copytree(source, destination)
        return {"success": True, "from": source, "to": destination}
    except Exception as e:
        return {"error": str(e)}


def search_files(directory="~", pattern="*", recursive=True):
    directory = os.path.expanduser(directory)
    try:
        if recursive:
            matches = list(glob.glob(os.path.join(directory, "**", pattern), recursive=True))
        else:
            matches = list(glob.glob(os.path.join(directory, pattern)))
        total = len(matches)
        matches = matches[:50]
        return {"directory": directory, "pattern": pattern, "total_matches": total, "showing": len(matches), "matches": matches}
    except Exception as e:
        return {"error": str(e)}


def get_file_info(path):
    path = os.path.expanduser(path)
    if not os.path.exists(path):
        return {"error": f"Path does not exist: {path}"}
    stat = os.stat(path)
    mime_type, _ = mimetypes.guess_type(path)
    return {
        "path": os.path.abspath(path),
        "name": os.path.basename(path),
        "type": "directory" if os.path.isdir(path) else "file",
        "size": stat.st_size,
        "size_human": _human_size(stat.st_size),
        "modified": datetime.datetime.fromtimestamp(stat.st_mtime).isoformat(),
        "mime_type": mime_type,
    }


def search_with_spotlight(query, limit=20):
    """Uses Spotlight (`mdfind`) on macOS or recursive filename search on Windows/Linux."""
    if IS_MAC:
        try:
            res = subprocess.run(["mdfind", "-limit", str(limit), query], capture_output=True, text=True, timeout=15)
            matches = [m for m in res.stdout.strip().splitlines() if m]
            return {"query": query, "matches": matches, "count": len(matches)}
        except Exception as e:
            return {"error": str(e)}
    return search_files("~", f"*{query}*", recursive=True)


# ═══════════ APPLICATION CONTROL (macOS + Windows + Linux) ══════════════════

def open_application(app_name):
    try:
        if IS_MAC:
            res = subprocess.run(["open", "-a", app_name], capture_output=True, text=True, timeout=10)
            if res.returncode == 0:
                return {"success": True, "app": app_name, "action": "opened"}
            return {"error": f"Cannot open {app_name}: {res.stderr.strip()}"}
        if IS_WINDOWS:
            aliases = {
                "safari": "msedge", "chrome": "chrome", "google chrome": "chrome",
                "finder": "explorer", "explorer": "explorer", "terminal": "wt",
                "notes": "notepad", "notepad": "notepad", "calculator": "calc",
                "vs code": "code", "visual studio code": "code", "settings": "ms-settings:",
            }
            target = aliases.get(app_name.lower(), app_name)
            try:
                os.startfile(target)
                return {"success": True, "app": app_name, "target": target, "action": "opened"}
            except OSError:
                res = subprocess.run(["cmd", "/c", "start", "", target], capture_output=True, text=True, timeout=10)
                if res.returncode == 0:
                    return {"success": True, "app": app_name, "action": "opened"}
                return {"error": res.stderr.strip() or f"Cannot open {app_name}"}
        # Linux
        res = subprocess.Popen([app_name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"success": True, "app": app_name, "pid": res.pid}
    except Exception as e:
        return {"error": str(e)}


def close_application(app_name):
    try:
        if IS_MAC:
            res = subprocess.run(["osascript", "-e", f'tell application "{app_name}" to quit'], capture_output=True, text=True, timeout=10)
            return {"success": res.returncode == 0, "app": app_name, "stderr": res.stderr.strip()}
        if IS_WINDOWS:
            exe = app_name if app_name.lower().endswith(".exe") else f"{app_name}.exe"
            res = subprocess.run(["taskkill", "/IM", exe], capture_output=True, text=True, timeout=10)
            return {"success": res.returncode == 0, "app": app_name, "output": res.stdout.strip() or res.stderr.strip()}
        res = subprocess.run(["pkill", "-f", app_name], capture_output=True, text=True, timeout=5)
        return {"success": res.returncode == 0, "app": app_name}
    except Exception as e:
        return {"error": str(e)}


def force_quit_app(app_name):
    try:
        if IS_WINDOWS:
            exe = app_name if app_name.lower().endswith(".exe") else f"{app_name}.exe"
            subprocess.run(["taskkill", "/F", "/IM", exe], capture_output=True, text=True, timeout=8)
        else:
            subprocess.run(["pkill", "-9", "-f", app_name], capture_output=True, text=True, timeout=5)
        return {"success": True, "force_killed": app_name}
    except Exception as e:
        return {"error": str(e)}


def activate_application(app_name):
    try:
        if IS_MAC:
            subprocess.run(["osascript", "-e", f'tell application "{app_name}" to activate'], capture_output=True, text=True, timeout=10)
            return {"success": True, "app": app_name, "action": "activated"}
        if IS_WINDOWS:
            ps = f"(New-Object -ComObject WScript.Shell).AppActivate('{app_name}')"
            subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, timeout=6)
            return {"success": True, "app": app_name, "action": "activated"}
        return open_application(app_name)
    except Exception as e:
        return {"error": str(e)}


def list_running_apps():
    try:
        if IS_MAC:
            script = 'tell application "System Events" to return name of every application process whose background only is false'
            res = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=10)
            apps = [a.strip() for a in res.stdout.strip().split(",") if a.strip()]
            return {"running_apps": apps, "count": len(apps)}
        if IS_WINDOWS:
            ps = "Get-Process | Where-Object {$_.MainWindowTitle -ne ''} | Select-Object -ExpandProperty ProcessName | Sort-Object -Unique"
            res = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=10)
            apps = [a.strip() for a in res.stdout.splitlines() if a.strip()]
            return {"running_apps": apps, "count": len(apps)}
        import psutil
        apps = sorted({p.info["name"] for p in psutil.process_iter(["name"]) if p.info.get("name")})
        return {"running_apps": apps[:40], "count": len(apps)}
    except Exception as e:
        return {"error": str(e)}


def list_installed_apps():
    apps = []
    if IS_MAC:
        for app_dir in ("/Applications", os.path.expanduser("~/Applications")):
            if os.path.exists(app_dir):
                for item in os.listdir(app_dir):
                    if item.endswith(".app"):
                        apps.append(item[:-4])
    elif IS_WINDOWS:
        for sm in (
            r"C:\ProgramData\Microsoft\Windows\Start Menu\Programs",
            os.path.expandvars(r"%APPDATA%\Microsoft\Windows\Start Menu\Programs"),
        ):
            if os.path.exists(sm):
                for root, _, files in os.walk(sm):
                    for fn in files:
                        if fn.lower().endswith(".lnk"):
                            apps.append(fn[:-4])
    else:
        for d in ("/usr/share/applications", os.path.expanduser("~/.local/share/applications")):
            if os.path.exists(d):
                for fn in os.listdir(d):
                    if fn.endswith(".desktop"):
                        apps.append(fn[:-8])
    apps = sorted(set(apps))
    return {"installed_apps": apps[:80], "count": len(apps)}


def get_frontmost_app():
    try:
        if IS_MAC:
            script = 'tell application "System Events" to return name of first application process whose frontmost is true'
            res = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=5)
            return {"frontmost_app": res.stdout.strip()}
        if IS_WINDOWS:
            ps = (
                "Add-Type @'\nusing System; using System.Runtime.InteropServices; using System.Text;\n"
                "public class FW { [DllImport(\"user32.dll\")] public static extern IntPtr GetForegroundWindow(); "
                "[DllImport(\"user32.dll\")] public static extern int GetWindowText(IntPtr h, StringBuilder s, int c); }\n'@; "
                "$sb = New-Object System.Text.StringBuilder 256; [void][FW]::GetWindowText([FW]::GetForegroundWindow(), $sb, 256); $sb.ToString()"
            )
            res = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=6)
            return {"frontmost_app": res.stdout.strip() or "Desktop"}
        return {"frontmost_app": "Linux Desktop"}
    except Exception as e:
        return {"error": str(e)}


# ═══════════ SHELL COMMANDS ═════════════════════════════════════════════════

def run_shell_command(command, timeout=30):
    try:
        res = subprocess.run(
            command, shell=True, capture_output=True, text=True,
            timeout=timeout, cwd=os.path.expanduser("~"),
        )
        return {
            "command": command,
            "exit_code": res.returncode,
            "stdout": res.stdout[:5000],
            "stderr": res.stderr[:2000],
            "success": res.returncode == 0,
        }
    except subprocess.TimeoutExpired:
        return {"error": f"Command timed out after {timeout}s", "command": command}
    except Exception as e:
        return {"error": str(e)}


# ═══════════ SYSTEM INFO & TELEMETRY ════════════════════════════════════════

def get_system_info():
    try:
        import psutil
    except ImportError:
        psutil = None
    info = {
        "os": SYSTEM_NAME,
        "os_version": platform.mac_ver()[0] if IS_MAC else platform.release(),
        "architecture": platform.machine(),
        "hostname": platform.node(),
        "user": os.environ.get("USER") or os.environ.get("USERNAME", "unknown"),
        "home": str(Path.home()),
    }
    if psutil:
        info["cpu_count"] = psutil.cpu_count()
        info["cpu_percent"] = psutil.cpu_percent(interval=0.5)
        mem = psutil.virtual_memory()
        info["memory_total"] = _human_size(mem.total)
        info["memory_available"] = _human_size(mem.available)
        info["memory_percent"] = mem.percent
        disk = psutil.disk_usage(_root_drive())
        info["disk_total"] = _human_size(disk.total)
        info["disk_free"] = _human_size(disk.free)
        info["disk_percent"] = disk.percent
        batt = psutil.sensors_battery()
        if batt:
            info["battery_percent"] = round(batt.percent)
            info["battery_charging"] = bool(batt.power_plugged)
    return info


def get_running_processes(sort_by="memory", limit=15):
    try:
        import psutil
    except ImportError:
        return {"error": "psutil not installed"}
    processes = []
    for proc in psutil.process_iter(["pid", "name", "cpu_percent", "memory_percent", "status"]):
        try:
            processes.append(proc.info)
        except Exception:
            continue
    key = "memory_percent" if sort_by == "memory" else "cpu_percent"
    processes.sort(key=lambda p: p.get(key, 0) or 0, reverse=True)
    return {"processes": processes[:limit], "total_count": len(processes)}


def get_battery_status():
    try:
        import psutil
        batt = psutil.sensors_battery()
        if batt:
            return {
                "percent": round(batt.percent),
                "charging": bool(batt.power_plugged),
                "secs_left": None if batt.secsleft in (-1, -2) else int(batt.secsleft),
                "battery_info": f"{round(batt.percent)}% ({'charging' if batt.power_plugged else 'discharging'})",
            }
    except Exception:
        pass
    if IS_MAC:
        res = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, timeout=5)
        return {"battery_info": res.stdout.strip()}
    return {"battery_info": "Desktop AC power (no battery detected)"}


def get_disk_usage(path=None):
    target = path or _root_drive()
    try:
        import psutil
        usage = psutil.disk_usage(target)
        return {"path": target, "total": _human_size(usage.total), "used": _human_size(usage.used), "free": _human_size(usage.free), "percent": usage.percent}
    except Exception as e:
        return {"error": str(e)}


def get_current_datetime():
    now = datetime.datetime.now()
    return {"date": now.strftime("%A, %B %d, %Y"), "time": now.strftime("%I:%M:%S %p"), "unix": int(now.timestamp())}


# ═══════════ SYSTEM CONTROLS (macOS + Windows + Linux) ══════════════════════

def get_volume():
    try:
        if IS_MAC:
            res = subprocess.run(["osascript", "-e", "output volume of (get volume settings)"], capture_output=True, text=True, timeout=3)
            val = res.stdout.strip()
            return int(val) if val.isdigit() else None
        if IS_LINUX:
            res = subprocess.run(["amixer", "get", "Master"], capture_output=True, text=True, timeout=3)
            import re
            m = re.search(r"(\d+)%", res.stdout)
            return int(m.group(1)) if m else None
    except Exception:
        pass
    return None


def set_volume(level):
    level = max(0, min(100, int(level)))
    try:
        if IS_MAC:
            subprocess.run(["osascript", "-e", f"set volume output volume {level}"], capture_output=True, timeout=5)
            return {"success": True, "volume": level}
        if IS_WINDOWS:
            # Windows volume step via PowerShell SendKeys (no extra deps)
            ps = (
                "$w = New-Object -ComObject WScript.Shell; "
                "1..50 | ForEach-Object { $w.SendKeys([char]174) }; "
                f"$steps = [math]::Round({level} / 2); "
                "1..$steps | ForEach-Object { $w.SendKeys([char]175) }"
            )
            subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, timeout=10)
            return {"success": True, "volume": level}
        if IS_LINUX:
            subprocess.run(["amixer", "-D", "pulse", "sset", "Master", f"{level}%"], capture_output=True, timeout=5)
            return {"success": True, "volume": level}
    except Exception as e:
        return {"error": str(e)}
    return {"error": "Unsupported OS"}


def get_dark_mode():
    try:
        if IS_MAC:
            script = 'tell application "System Events" to tell appearance preferences to return dark mode'
            res = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=3)
            return res.stdout.strip().lower() == "true"
        if IS_WINDOWS:
            ps = "(Get-ItemProperty -Path 'HKCU:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize' -Name AppsUseLightTheme).AppsUseLightTheme"
            res = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=4)
            return res.stdout.strip() == "0"
    except Exception:
        pass
    return None


def toggle_dark_mode():
    try:
        if IS_MAC:
            script = 'tell application "System Events" to tell appearance preferences to set dark mode to not dark mode\nreturn dark mode of appearance preferences of application "System Events"'
            res = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=5)
            return {"success": True, "dark_mode": res.stdout.strip() == "true"}
        if IS_WINDOWS:
            cur = get_dark_mode()
            new_light = 1 if cur else 0
            ps = (
                f"Set-ItemProperty -Path 'HKCU:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize' -Name AppsUseLightTheme -Value {new_light}; "
                f"Set-ItemProperty -Path 'HKCU:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize' -Name SystemUsesLightTheme -Value {new_light}"
            )
            subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, timeout=5)
            return {"success": True, "dark_mode": not bool(cur)}
    except Exception as e:
        return {"error": str(e)}
    return {"error": "Dark mode toggle not supported on this OS"}


def take_screenshot(save_path=None):
    shot_dir = os.path.expanduser("~/.jarvis/screenshots")
    os.makedirs(shot_dir, exist_ok=True)
    if not save_path:
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        save_path = os.path.join(shot_dir, f"jarvis_shot_{stamp}.png")
    else:
        save_path = os.path.expanduser(save_path)
        os.makedirs(os.path.dirname(save_path) or ".", exist_ok=True)

    try:
        if IS_MAC:
            subprocess.run(["screencapture", "-x", save_path], capture_output=True, timeout=10)
        elif IS_WINDOWS:
            try:
                from PIL import ImageGrab
                ImageGrab.grab().save(save_path)
            except ImportError:
                ps = (
                    "Add-Type -AssemblyName System.Windows.Forms,System.Drawing; "
                    "$b = [System.Windows.Forms.SystemInformation]::VirtualScreen; "
                    "$bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height; "
                    "$g = [System.Drawing.Graphics]::FromImage($bmp); "
                    "$g.CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size); "
                    f"$bmp.Save('{save_path}'); $g.Dispose(); $bmp.Dispose();"
                )
                subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, timeout=15)
        else:
            subprocess.run(["scrot", save_path], capture_output=True, timeout=10)

        if os.path.exists(save_path):
            return {
                "success": True,
                "path": save_path,
                "filename": os.path.basename(save_path),
                "preview_url": f"/api/screenshot?file={os.path.basename(save_path)}",
            }
        return {"error": "Screenshot failed (check screen recording permissions)."}
    except Exception as e:
        return {"error": str(e)}


def send_notification(title, message):
    try:
        if IS_MAC:
            t_esc = title.replace('"', '\\"')
            m_esc = message.replace('"', '\\"')
            subprocess.run(["osascript", "-e", f'display notification "{m_esc}" with title "{t_esc}"'], capture_output=True, timeout=5)
            return {"success": True, "title": title}
        if IS_WINDOWS:
            ps = (
                "Add-Type -AssemblyName System.Windows.Forms; "
                "$n = New-Object System.Windows.Forms.NotifyIcon; "
                "$n.Icon = [System.Drawing.SystemIcons]::Information; $n.Visible = $true; "
                f"$n.ShowBalloonTip(4000, '{title}', '{message}', 'Info')"
            )
            subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, timeout=8)
            return {"success": True, "title": title}
        subprocess.run(["notify-send", title, message], capture_output=True, timeout=5)
        return {"success": True, "title": title}
    except Exception as e:
        return {"error": str(e)}


def open_url(url):
    try:
        import webbrowser
        webbrowser.open(url)
        return {"success": True, "url": url}
    except Exception as e:
        return {"error": str(e)}


def get_clipboard():
    try:
        if IS_MAC:
            res = subprocess.run(["pbpaste"], capture_output=True, text=True, timeout=5)
            return {"clipboard": res.stdout[:2000]}
        if IS_WINDOWS:
            res = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Clipboard"], capture_output=True, text=True, timeout=5)
            return {"clipboard": res.stdout[:2000]}
        import pyperclip
        return {"clipboard": pyperclip.paste()[:2000]}
    except Exception as e:
        return {"error": str(e)}


def set_clipboard(text):
    try:
        if IS_MAC:
            p = subprocess.Popen(["pbcopy"], stdin=subprocess.PIPE)
            p.communicate(text.encode("utf-8"))
            return {"success": True, "copied_length": len(text)}
        if IS_WINDOWS:
            p = subprocess.Popen(["clip"], stdin=subprocess.PIPE)
            p.communicate(text.encode("utf-8"))
            return {"success": True, "copied_length": len(text)}
        import pyperclip
        pyperclip.copy(text)
        return {"success": True, "copied_length": len(text)}
    except Exception as e:
        return {"error": str(e)}


def get_wifi_info():
    try:
        if IS_MAC:
            res = subprocess.run(["networksetup", "-getairportnetwork", "en0"], capture_output=True, text=True, timeout=5)
            return {"wifi_info": res.stdout.strip()}
        if IS_WINDOWS:
            res = subprocess.run(["netsh", "wlan", "show", "interfaces"], capture_output=True, text=True, timeout=5)
            return {"wifi_info": res.stdout.strip()[:600]}
        res = subprocess.run(["iwgetid", "-r"], capture_output=True, text=True, timeout=5)
        return {"wifi_info": res.stdout.strip()}
    except Exception as e:
        return {"error": str(e)}


def get_ip_address():
    import socket
    info = {}
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        info["local_ip"] = s.getsockname()[0]
        s.close()
    except Exception:
        info["local_ip"] = "unknown"
    try:
        import requests
        info["public_ip"] = requests.get("https://api.ipify.org", timeout=6).text.strip()
    except Exception:
        info["public_ip"] = "unknown"
    return info


def empty_trash():
    try:
        if IS_MAC:
            subprocess.run(["osascript", "-e", 'tell application "Finder" to empty trash'], capture_output=True, timeout=30)
            return {"success": True, "action": "Trash emptied"}
        if IS_WINDOWS:
            subprocess.run(["powershell", "-NoProfile", "-Command", "Clear-RecycleBin -Force -ErrorAction SilentlyContinue"], capture_output=True, timeout=30)
            return {"success": True, "action": "Recycle Bin emptied"}
        return {"error": "Unsupported on this OS"}
    except Exception as e:
        return {"error": str(e)}


def lock_screen():
    try:
        if IS_MAC:
            subprocess.run(["pmset", "displaysleepnow"], capture_output=True, timeout=5)
            return {"success": True, "action": "Screen locked"}
        if IS_WINDOWS:
            subprocess.run(["rundll32.exe", "user32.dll,LockWorkStation"], capture_output=True, timeout=5)
            return {"success": True, "action": "Workstation locked"}
        subprocess.run(["loginctl", "lock-session"], capture_output=True, timeout=5)
        return {"success": True, "action": "Session locked"}
    except Exception as e:
        return {"error": str(e)}


def kill_process(process_name):
    return force_quit_app(process_name)


def set_brightness(level):
    level = max(0, min(100, int(level)))
    try:
        if IS_WINDOWS:
            ps = f"(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods).WmiSetBrightness(1,{level})"
            subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, timeout=6)
            return {"success": True, "brightness": level}
        if IS_MAC:
            res = subprocess.run(["which", "brightness"], capture_output=True)
            if res.returncode == 0:
                subprocess.run(["brightness", str(level / 100.0)], capture_output=True, timeout=5)
                return {"success": True, "brightness": level}
            return {"info": f"Install brightness CLI (`brew install brightness`). Requested: {level}%"}
    except Exception as e:
        return {"error": str(e)}
    return {"info": f"Brightness control requested: {level}%"}


def create_reminder(title, notes=""):
    try:
        if IS_MAC:
            script = f'tell application "Reminders" to tell list "Reminders" to make new reminder with properties {{name:"{title}", body:"{notes}"}}'
            subprocess.run(["osascript", "-e", script], capture_output=True, timeout=10)
            return {"success": True, "reminder": title}
        # Cross-platform local reminder log fallback
        rem_file = Path.home() / ".jarvis" / "reminders.txt"
        rem_file.parent.mkdir(parents=True, exist_ok=True)
        with open(rem_file, "a", encoding="utf-8") as f:
            f.write(f"[{datetime.datetime.now().isoformat()}] {title} — {notes}\n")
        return {"success": True, "reminder": title, "saved_to": str(rem_file)}
    except Exception as e:
        return {"error": str(e)}


def get_calendar_events():
    try:
        if IS_MAC:
            script = '''set today to current date
set tomorrow to today + 1 * days
tell application "Calendar"
    set todayEvents to {}
    repeat with cal in calendars
        set evts to (every event of cal whose start date >= today and start date < tomorrow)
        repeat with evt in evts
            set end of todayEvents to {summary of evt, start date of evt as string}
        end repeat
    end repeat
    return todayEvents
end tell'''
            res = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=10)
            return {"events": res.stdout.strip()}
        return {"info": "Calendar integration is currently native on macOS."}
    except Exception as e:
        return {"error": str(e)}


def type_text(text):
    try:
        if IS_MAC:
            escaped = text.replace('"', '\\"')
            subprocess.run(["osascript", "-e", f'tell application "System Events" to keystroke "{escaped}"'], capture_output=True, timeout=5)
            return {"success": True, "typed": text[:50]}
        if IS_WINDOWS:
            esc = text.replace("'", "''")
            ps = f"Add-Type -AssemblyName System.Windows.Forms; [System.Windows.Forms.SendKeys]::SendWait('{esc}')"
            subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, timeout=6)
            return {"success": True, "typed": text[:50]}
        return {"error": "Typing requires macOS or Windows"}
    except Exception as e:
        return {"error": str(e)}


# ═══════════ YOUTUBE MUSIC ══════════════════════════════════════════════════

def play_youtube(query):
    global _music_process
    stop_music()
    player = shutil.which("mpv") or shutil.which("ffplay")
    if player and shutil.which("yt-dlp"):
        try:
            res = subprocess.run(
                ["yt-dlp", "--get-url", "--get-title", "-f", "bestaudio", f"ytsearch1:{query}"],
                capture_output=True, text=True, timeout=30,
            )
            if res.returncode == 0 and res.stdout.strip():
                lines = res.stdout.strip().splitlines()
                title = lines[0] if len(lines) >= 2 else query
                url = lines[-1]
                cmd = (["mpv", "--no-video", "--really-quiet", url] if "mpv" in player
                       else ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", url])
                _music_process = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return {"success": True, "playing": title, "method": "stream"}
        except Exception:
            pass
    import webbrowser
    search_url = f"https://www.youtube.com/results?search_query={quote_plus(query)}"
    webbrowser.open(search_url)
    return {"success": True, "query": query, "method": "browser", "message": f"Opened YouTube search for: {query}"}


def stop_music():
    global _music_process
    if _music_process:
        try:
            _music_process.terminate()
            _music_process.wait(timeout=3)
        except Exception:
            try:
                _music_process.kill()
            except Exception:
                pass
        _music_process = None
        return {"success": True, "action": "Music stopped"}
    return {"info": "No music currently playing"}


def pause_resume_music():
    global _music_process
    if _music_process and _music_process.poll() is None and not IS_WINDOWS:
        try:
            os.kill(_music_process.pid, signal.SIGSTOP)
            return {"success": True, "action": "Music paused"}
        except Exception:
            return {"error": "Cannot pause music"}
    return {"info": "No pausable stream active"}


# ═══════════ POWER & DISPLAY ════════════════════════════════════════════════

def sleep_system():
    try:
        if IS_MAC:
            subprocess.run(["pmset", "sleepnow"], capture_output=True, timeout=5)
        elif IS_WINDOWS:
            subprocess.run(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"], capture_output=True, timeout=5)
        else:
            subprocess.run(["systemctl", "suspend"], capture_output=True, timeout=5)
        return {"success": True, "action": "System sleeping"}
    except Exception as e:
        return {"error": str(e)}


def restart_system():
    try:
        if IS_MAC:
            subprocess.run(["osascript", "-e", 'tell application "System Events" to restart'], capture_output=True, timeout=5)
        elif IS_WINDOWS:
            subprocess.run(["shutdown", "/r", "/t", "5"], capture_output=True, timeout=5)
        else:
            subprocess.run(["systemctl", "reboot"], capture_output=True, timeout=5)
        return {"success": True, "action": "System restarting"}
    except Exception as e:
        return {"error": str(e)}


def shutdown_system():
    try:
        if IS_MAC:
            subprocess.run(["osascript", "-e", 'tell application "System Events" to shut down'], capture_output=True, timeout=5)
        elif IS_WINDOWS:
            subprocess.run(["shutdown", "/s", "/t", "5"], capture_output=True, timeout=5)
        else:
            subprocess.run(["systemctl", "poweroff"], capture_output=True, timeout=5)
        return {"success": True, "action": "System shutting down"}
    except Exception as e:
        return {"error": str(e)}


def toggle_do_not_disturb():
    try:
        if IS_MAC:
            script = 'tell application "System Events" to tell process "ControlCenter" to click menu bar item "Focus" of menu bar 1'
            subprocess.run(["osascript", "-e", script], capture_output=True, timeout=5)
            return {"success": True, "action": "Toggled Do Not Disturb"}
        return {"info": "Focus toggle is currently native on macOS."}
    except Exception as e:
        return {"error": str(e)}


def open_finder_at(path="~"):
    path = os.path.expanduser(path)
    try:
        if IS_MAC:
            subprocess.run(["open", path], capture_output=True, timeout=5)
        elif IS_WINDOWS:
            subprocess.run(["explorer", path], capture_output=True, timeout=5)
        else:
            subprocess.run(["xdg-open", path], capture_output=True, timeout=5)
        return {"success": True, "opened": path}
    except Exception as e:
        return {"error": str(e)}


def get_screen_resolution():
    try:
        if IS_MAC:
            res = subprocess.run(["system_profiler", "SPDisplaysDataType"], capture_output=True, text=True, timeout=10)
            for line in res.stdout.splitlines():
                if "Resolution" in line:
                    return {"resolution": line.strip()}
            return {"display_info": res.stdout[:400]}
        if IS_WINDOWS:
            ps = "Add-Type -AssemblyName System.Windows.Forms; $b=[System.Windows.Forms.Screen]::PrimaryScreen.Bounds; \"$($b.Width) x $($b.Height)\""
            res = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=6)
            return {"resolution": res.stdout.strip()}
        return {"resolution": "unknown"}
    except Exception as e:
        return {"error": str(e)}


def compress_files(paths, output_path="~/Desktop/archive.zip"):
    output_path = os.path.expanduser(output_path)
    try:
        with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for raw_p in paths.split(","):
                p = os.path.expanduser(raw_p.strip())
                if os.path.isfile(p):
                    zf.write(p, os.path.basename(p))
                elif os.path.isdir(p):
                    for root, _, files in os.walk(p):
                        for fn in files:
                            full = os.path.join(root, fn)
                            zf.write(full, os.path.relpath(full, os.path.dirname(p)))
        return {"success": True, "archive": output_path}
    except Exception as e:
        return {"error": str(e)}


def get_storage_breakdown():
    folders = {
        "Desktop": "~/Desktop", "Downloads": "~/Downloads", "Documents": "~/Documents",
        "Pictures": "~/Pictures", "Music": "~/Music", "Videos": "~/Movies" if IS_MAC else "~/Videos",
    }
    breakdown = {}
    for name, raw_p in folders.items():
        p = os.path.expanduser(raw_p)
        if not os.path.exists(p):
            continue
        if not IS_WINDOWS:
            try:
                res = subprocess.run(["du", "-sh", p], capture_output=True, text=True, timeout=15)
                breakdown[name] = res.stdout.split("\t")[0].strip()
                continue
            except Exception:
                pass
        try:
            total = 0
            for root, _, files in os.walk(p):
                for fn in files:
                    try:
                        total += os.path.getsize(os.path.join(root, fn))
                    except OSError:
                        pass
            breakdown[name] = _human_size(total)
        except Exception:
            breakdown[name] = "unknown"
    return {"breakdown": breakdown}


def get_live_telemetry():
    """Fast non-blocking cross-platform telemetry snapshot for the single-page HUD."""
    try:
        import psutil
    except ImportError:
        psutil = None

    data = {
        "os_type": "macos" if IS_MAC else ("windows" if IS_WINDOWS else "linux"),
        "os_label": "macOS" if IS_MAC else ("Windows" if IS_WINDOWS else "Linux"),
        "file_manager": "Finder" if IS_MAC else ("Explorer" if IS_WINDOWS else "Files"),
        "hostname": platform.node(),
        "os_version": platform.mac_ver()[0] if IS_MAC else platform.release(),
        "arch": platform.machine(),
        "timestamp": datetime.datetime.now().strftime("%H:%M:%S"),
        "date": datetime.datetime.now().strftime("%a, %b %d"),
        "cpu_percent": 0.0,
        "memory_percent": 0.0,
        "memory_used": "--",
        "memory_total": "--",
        "disk_percent": 0.0,
        "disk_free": "--",
        "battery_percent": None,
        "battery_charging": None,
        "volume": get_volume(),
        "dark_mode": get_dark_mode(),
        "frontmost_app": "",
        "music_playing": _music_process is not None and _music_process.poll() is None,
    }
    if psutil:
        try:
            data["cpu_percent"] = round(psutil.cpu_percent(interval=None), 1)
            mem = psutil.virtual_memory()
            data["memory_percent"] = round(mem.percent, 1)
            data["memory_used"] = _human_size(mem.used)
            data["memory_total"] = _human_size(mem.total)
            disk = psutil.disk_usage(_root_drive())
            data["disk_percent"] = round(disk.percent, 1)
            data["disk_free"] = _human_size(disk.free)
            batt = psutil.sensors_battery()
            if batt:
                data["battery_percent"] = round(batt.percent)
                data["battery_charging"] = bool(batt.power_plugged)
        except Exception:
            pass
    try:
        fm = get_frontmost_app()
        data["frontmost_app"] = fm.get("frontmost_app", "")
    except Exception:
        pass
    return data


# ═══════════ AI IMAGE GENERATION ════════════════════════════════════════════

def generate_image(prompt, style="photorealistic", width=1024, height=1024, quality="ultra", enhance=True):
    """Generate a high-resolution Groq-enhanced AI image using Flux-Realism/Pollinations."""
    from core.image_gen import generate_ai_image
    return generate_ai_image(prompt=prompt, style=style, width=width, height=height, quality=quality, enhance=enhance)


# ═══════════ TOOL REGISTRY (51 Tools) ═══════════════════════════════════════

TOOL_FUNCTIONS = {
    "generate_image": generate_image,
    "list_directory": list_directory, "read_file": read_file, "write_file": write_file,
    "create_directory": create_directory, "delete_path": delete_path, "move_path": move_path,
    "copy_path": copy_path, "search_files": search_files, "get_file_info": get_file_info,
    "search_with_spotlight": search_with_spotlight,
    "open_application": open_application, "close_application": close_application,
    "list_running_apps": list_running_apps, "activate_application": activate_application,
    "list_installed_apps": list_installed_apps, "force_quit_app": force_quit_app,
    "get_frontmost_app": get_frontmost_app,
    "run_shell_command": run_shell_command,
    "get_system_info": get_system_info, "get_running_processes": get_running_processes,
    "get_battery_status": get_battery_status, "get_disk_usage": get_disk_usage,
    "get_current_datetime": get_current_datetime,
    "set_volume": set_volume, "toggle_dark_mode": toggle_dark_mode,
    "take_screenshot": take_screenshot, "send_notification": send_notification,
    "open_url": open_url, "get_clipboard": get_clipboard, "set_clipboard": set_clipboard,
    "get_wifi_info": get_wifi_info, "get_ip_address": get_ip_address,
    "empty_trash": empty_trash, "lock_screen": lock_screen, "kill_process": kill_process,
    "set_brightness": set_brightness, "create_reminder": create_reminder,
    "get_calendar_events": get_calendar_events, "type_text": type_text,
    "play_youtube": play_youtube, "stop_music": stop_music, "pause_resume_music": pause_resume_music,
    "sleep_system": sleep_system, "restart_system": restart_system, "shutdown_system": shutdown_system,
    "toggle_do_not_disturb": toggle_do_not_disturb, "open_finder_at": open_finder_at,
    "get_screen_resolution": get_screen_resolution, "compress_files": compress_files,
    "get_storage_breakdown": get_storage_breakdown,
}
