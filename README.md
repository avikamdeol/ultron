# U.L.T.R.O.N. — Desktop Neural Command

A cinema-grade, desktop-only AI assistant built in Python with **real two-frame photorealistic CGI lip-sync**, **Groq AI reasoning + 51 cross-platform computer-control tools**, **ElevenLabs expressive neural voice (`/with-timestamps`)**, and a **built-in high-resolution AI Image Synthesis Studio**.

> *"I was designed to think... Now, I speak with precision."*

---

## Features

- **Photorealistic HD Ultron Avatar & Real Two-Frame Lip-Sync**
  - Pixel-aligned closed-jaw (`ultron_hd.jpg`) and speaking molten-jaw (`ultron_hd_open.jpg`) `1152×864` renders crossfaded at 60 FPS using **exact ElevenLabs `/with-timestamps` phoneme visemes** (`m/b/p` firm closure, `o/u` rounded, `e/i` spread, `a` wide open, crisp consonant articulation).
  - Switchable **Molten Core** volumetric plasma reactor mode with 64-bar radial FFT audio equalizer, 3D gyroscope containment rings, and live oscilloscope wave.
- **Groq AI Brain + 51 Cross-Platform Control Tools**
  - Automatically detects **macOS, Windows, or Linux** at runtime (`open`/`close` apps, files, shell commands, CPU/RAM/disk/battery telemetry, volume, dark mode, screenshots with preview, clipboard, Finder/Explorer, notifications, YouTube music, power controls).
  - Safety confirmation dialog for destructive operations (`delete_path`, `empty_trash`, `restart_system`, `shutdown_system`, `force_quit_app`, risky shell commands).
- **Expressive Human-Like Voice (ElevenLabs Free Tier)**
  - Defaults to **Brian** on `eleven_multilingual_v2` with prosody pauses, SHA-256 disk caching (zero wasted quota on repeats), live quota readout, and automatic OS-native TTS fallback.
- **Built-In AI Image Synthesis Studio**
  - **Groq Prompt Enhancer** expands short ideas into detailed photography/CGI prompts before rendering via **Flux Realism / Flux / Turbo** (`1024×1024`, `1344×768`, `832×1216`, `1280×720`).
  - Works directly from chat/voice (*"Generate an image of..."*) or via the **Image Studio** dialog with download, variations, and gallery.

---

## Quick Install

### macOS / Linux
```bash
curl -sL https://raw.githubusercontent.com/avikamdeol/ultron/main/install.sh | bash
```

### Windows (PowerShell)
```powershell
irm https://raw.githubusercontent.com/avikamdeol/ultron/main/install.ps1 | iex
```

### Manual Run
```bash
git clone https://github.com/avikamdeol/ultron.git ~/.ultron
cd ~/.ultron
python3 -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
python3 main.py
```

---

## Usage

Once installed, open a terminal and type:
```bash
ultron
```

Then click **Settings** in the top-right corner to enter your:
- **Groq API Key** (`gsk_...`) — https://console.groq.com/keys
- **ElevenLabs API Key** (`sk_...`) — https://elevenlabs.io

Keys are stored **locally only** in `~/.ultron/.env` (`chmod 600`) and are never committed to Git.

Useful flags:
- `ultron --port 9000` — custom local port
- `ultron --no-open` — start server without auto-opening a window
- `ultron --set-groq gsk_...` — save Groq API key from Terminal
- `ultron --set-elevenlabs sk_...` — save ElevenLabs API key from Terminal

---

*Engineered by Avikam Deol.*
