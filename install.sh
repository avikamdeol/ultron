#!/usr/bin/env bash
set -e

REPO_URL="${ULTRON_REPO_URL:-https://github.com/avikamdeol/ultron.git}"
INSTALL_DIR="$HOME/.ultron"
BIN_DIR="$HOME/.local/bin"

echo ""
echo "  ╔════════════════════════════════════════════════════════╗"
echo "  ║         U.L.T.R.O.N. — Desktop Installer               ║"
echo "  ╚════════════════════════════════════════════════════════╝"
echo ""

if ! command -v python3 >/dev/null 2>&1; then
  echo "  [!] Python 3.10+ is required."
  exit 1
fi

if [ -d "$INSTALL_DIR/.git" ]; then
  echo "  [*] Updating existing U.L.T.R.O.N. in $INSTALL_DIR..."
  git -C "$INSTALL_DIR" pull --ff-only || true
elif [ ! -f "$INSTALL_DIR/main.py" ]; then
  echo "  [*] Cloning U.L.T.R.O.N. into $INSTALL_DIR..."
  git clone --depth 1 "$REPO_URL" "$INSTALL_DIR"
fi

if [ -L "$INSTALL_DIR/venv" ] || [ ! -d "$INSTALL_DIR/venv" ] || [ ! -w "$INSTALL_DIR/venv/bin/pip" ]; then
  echo "  [*] Creating fresh user-owned virtual environment..."
  rm -f "$INSTALL_DIR/venv" 2>/dev/null || true
  if [ -d "$INSTALL_DIR/venv" ] && [ ! -w "$INSTALL_DIR/venv" ]; then
    mv "$INSTALL_DIR/venv" "$INSTALL_DIR/venv.old.$(date +%s)"
  fi
  python3 -m venv "$INSTALL_DIR/venv"
fi

echo "  [*] Installing dependencies..."
"$INSTALL_DIR/venv/bin/python3" -m pip install --quiet --upgrade pip
"$INSTALL_DIR/venv/bin/python3" -m pip install --quiet -r "$INSTALL_DIR/requirements.txt"

mkdir -p "$BIN_DIR" "$INSTALL_DIR/voice_cache" "$INSTALL_DIR/generated" "$INSTALL_DIR/screenshots"
cat <<'LAUNCHER' > "$BIN_DIR/ultron"
#!/usr/bin/env bash
source "$HOME/.ultron/venv/bin/activate"
exec python3 "$HOME/.ultron/main.py" "$@"
LAUNCHER
chmod +x "$BIN_DIR/ultron"

for rc in "$HOME/.zshrc" "$HOME/.bashrc"; do
  if [ -f "$rc" ] && ! grep -q '.local/bin' "$rc"; then
    echo 'export PATH="$HOME/.local/bin:$PATH"' >> "$rc"
  fi
done

if [ ! -f "$INSTALL_DIR/.env" ]; then
  printf "GROQ_API_KEY=\nELEVENLABS_API_KEY=\n" > "$INSTALL_DIR/.env"
  chmod 600 "$INSTALL_DIR/.env"
fi

echo ""
echo "  ✔ U.L.T.R.O.N. installed! Open a new terminal and run: ultron"
echo ""
