#!/bin/zsh
# macOS 跨海高速斷點續傳下載器 · 一鍵啟動腳本（零外部 Python 套件依賴）
set -e

cd "$(dirname "$0")"
APP_DIR="$(pwd)"

echo "=========================================================="
echo "  macOS Resumable Downloader · 自動偵測環境與啟動程序"
echo "=========================================================="

# 1. 自動尋找可用的 Python 3.9+
PYTHON_BIN=""
for cand in \
  "/opt/homebrew/bin/python3" \
  "/usr/local/bin/python3" \
  "/usr/bin/python3" \
  "$(command -v python3 2>/dev/null || true)"; do
  if [ -n "$cand" ] && [ -x "$cand" ]; then
    if "$cand" -c "import sys; assert sys.version_info >= (3, 9)" 2>/dev/null; then
      PYTHON_BIN="$cand"
      break
    fi
  fi
done

if [ -z "$PYTHON_BIN" ]; then
  echo "[提示] 找不到 Python 3.9+，嘗試引導安裝 Apple Command Line Tools..."
  xcode-select --install 2>/dev/null || true
  echo "請完成工具安裝，或前往 https://www.python.org/downloads/macos/ 安裝 Python 3 後再雙擊本檔案。"
  read -r "?按 Enter 結束..."
  exit 1
fi
echo "[1/3] 偵測到 Python：$PYTHON_BIN（零外部套件依賴，無需 pip 安裝）"

# 2. 自動偵測或選用安裝 aria2c（無 Homebrew 時自動使用內建純 Python 8 執行緒斷點續傳引擎）
ARIA2_BIN="$(command -v aria2c 2>/dev/null || true)"
for cand in "$APP_DIR/bin/aria2c" "/opt/homebrew/bin/aria2c" "/usr/local/bin/aria2c"; do
  if [ -z "$ARIA2_BIN" ] && [ -x "$cand" ]; then
    ARIA2_BIN="$cand"
  fi
done

if [ -z "$ARIA2_BIN" ]; then
  BREW_BIN=""
  for bc in "/opt/homebrew/bin/brew" "/usr/local/bin/brew" "$(command -v brew 2>/dev/null || true)"; do
    if [ -n "$bc" ] && [ -x "$bc" ]; then BREW_BIN="$bc"; break; fi
  done
  if [ -n "$BREW_BIN" ]; then
    echo "[2/3] 偵測到 Homebrew，嘗試安裝 aria2 多執行緒引擎..."
    "$BREW_BIN" install aria2 || true
  else
    echo "[2/3] 未偵測到 aria2c，將自動使用內建純 Python 8 執行緒 HTTP Range 斷點續傳引擎。"
  fi
else
  echo "[2/3] 偵測到加速引擎：$ARIA2_BIN"
fi

# 3. 自動挑選可用本機連接埠並搭配 caffeinate -i（防休眠）啟動視覺化 Web 介面
PORT=8770
while lsof -iTCP:"$PORT" -sTCP:LISTEN >/dev/null 2>&1; do
  PORT=$((PORT + 1))
done

echo "[3/3] 正在啟動本機視覺化介面：http://127.0.0.1:$PORT （已啟用防休眠保護）"
echo "      關閉此視窗即可安全停止服務（斷點進度會自動保留）。"
echo "=========================================================="

export MAC_DL_PORT="$PORT"
exec caffeinate -i "$PYTHON_BIN" "$APP_DIR/web_ui.py"
