#!/bin/sh
# Installs everything into this folder. Usage: sh install.sh [en|uk]
# Safe to run again: finished steps are skipped. Run it again with another language to switch.
set -eu
cd "$(dirname "$0")"
BASE=$(pwd)
DATA="$BASE/data"
OLLAMA_VERSION=v0.40.25
OLLAMA_SHA256=156f23311c9c6fe4c103f9f8dcbb9333856993d670991ab77205cfe23eadd988

say() { printf '\n%s\n' "$*"; }
die() { printf '\n%s\n' "$*" >&2; exit 1; }

[ "$(uname -s)" = Darwin ] || die "This program works only on macOS. / Програма працює лише на macOS."
[ "$(uname -m)" = arm64 ] || die "A Mac with an Apple chip (M1 or newer) is required. / Потрібен Mac із чипом Apple (M1 або новішим)."
[ "$(sw_vers -productVersion | cut -d. -f1)" -ge 14 ] || die "macOS 14 or newer is required. / Потрібна macOS 14 або новіша."

L="${1:-}"
if [ -z "$L" ]; then
  printf 'Language / Мова:\n  1) English\n  2) Українська\n> '
  read -r n
  case "$n" in 1) L=en ;; 2) L=uk ;; *) die "Type 1 or 2. / Введи 1 або 2." ;; esac
fi
case "$L" in en | uk) ;; *) die "Usage: sh install.sh [en|uk]" ;; esac
m() { if [ "$L" = uk ]; then say "$2"; else say "$1"; fi; }
stop() { m "$1" "$2"; exit 1; }

xcode-select -p >/dev/null 2>&1 || {
  xcode-select --install 2>/dev/null || true
  stop "Apple's command line tools are needed. Install them in the window that opened, then run this again." \
    "Потрібні інструменти командного рядка Apple. Установи їх у вікні, що відкрилося, і запусти це ще раз."
}
PY=""
for p in python3.11 python3.12 python3.13 python3; do
  for d in "" /opt/homebrew/bin/ /usr/local/bin/; do
    c=$(command -v "$d$p" 2>/dev/null) || continue
    if "$c" -c 'import sys, platform; sys.exit(not ((3, 11) <= sys.version_info[:2] <= (3, 13) and platform.machine() == "arm64"))' 2>/dev/null; then
      PY=$c
      break 2
    fi
  done
done
[ -n "$PY" ] || [ -x "$DATA/venv/bin/python" ] || stop "Python 3.11, 3.12 or 3.13 is needed. Install it from https://www.python.org/downloads/macos/ and run this again." \
  "Потрібен Python 3.11, 3.12 або 3.13. Установи його з https://www.python.org/downloads/macos/ і запусти це ще раз."

umask 077
mkdir -p "$DATA/logs" "$DATA/thumbs" "$DATA/models"
if [ ! -e "$DATA/.installed" ]; then
  free=$(df -g "$DATA" | awk 'NR==2 {print $4}')
  [ "$free" -ge 18 ] || stop "At least 18 GB of free space is needed, now there are $free GB." "Потрібно щонайменше 18 ГБ вільного місця, зараз є $free ГБ."
fi

m "1/5 Python packages…" "1/5 Пакети Python…"
[ -x "$DATA/venv/bin/python" ] || "$PY" -m venv "$DATA/venv"
VPY="$DATA/venv/bin/python"
"$VPY" -m pip install --quiet --disable-pip-version-check -r requirements.txt
"$VPY" app/settings.py language "$L"

m "2/5 Text recognition…" "2/5 Розпізнавання тексту…"
if [ ! -x "$DATA/ocr_exif" ] || [ app/ocr_exif.swift -nt "$DATA/ocr_exif" ]; then
  swiftc -O app/ocr_exif.swift -o "$DATA/ocr_exif"
fi

m "3/5 Model server (Ollama $OLLAMA_VERSION)…" "3/5 Сервер моделі (Ollama $OLLAMA_VERSION)…"
if [ ! -x "$DATA/ollama/ollama" ]; then
  tgz="$DATA/ollama.tgz"
  curl -fL --progress-bar -o "$tgz" "https://github.com/ollama/ollama/releases/download/$OLLAMA_VERSION/ollama-darwin.tgz"
  echo "$OLLAMA_SHA256  $tgz" | shasum -a 256 -c - >/dev/null || { rm -f "$tgz"; stop "The download is damaged. Run this again." "Файл завантажився з помилкою. Запусти це ще раз."; }
  rm -rf "$DATA/ollama.new"
  mkdir "$DATA/ollama.new"
  tar -xzf "$tgz" -C "$DATA/ollama.new"
  mv "$DATA/ollama.new" "$DATA/ollama"
  rm "$tgz"
fi

m "4/5 Models, about 5 GB…" "4/5 Моделі, приблизно 5 ГБ…"
MODEL=$("$VPY" app/settings.py get MODEL)
OLLAMA_HOST="127.0.0.1:$("$VPY" app/settings.py get OLLAMA_PORT)"
export OLLAMA_HOST OLLAMA_MODELS="$DATA/models" OLLAMA_NO_CLOUD=1
if [ ! -e "$DATA/.installed" ] || ! grep -qxF "$MODEL" "$DATA/.installed"; then
  "$DATA/ollama/ollama" serve >"$DATA/logs/ollama.log" 2>&1 &
  server=$!
  trap 'kill $server 2>/dev/null || true' EXIT
  i=0
  until curl -sf --noproxy '*' "http://$OLLAMA_HOST/api/version" >/dev/null; do
    i=$((i + 1))
    if [ $i -gt 60 ] || ! kill -0 $server 2>/dev/null; then
      stop "The model server does not start. If a scan is running, stop it first. Details: data/logs/ollama.log" \
        "Сервер моделі не стартує. Якщо триває сканування, спершу зупини його. Подробиці: data/logs/ollama.log"
    fi
    sleep 1
  done
  "$DATA/ollama/ollama" pull "$MODEL"
  kill $server
  wait $server 2>/dev/null || true
  trap - EXIT
  "$VPY" app/download_model.py
  echo "$MODEL" >"$DATA/.installed"
fi

m "5/5 Files to double-click…" "5/5 Файли для запуску…"
"$VPY" app/make_launchers.py
pkill -f "$BASE/app/server.py" 2>/dev/null || true

m "Done. In the folder $BASE double-click “Add folder”." "Готово. У папці $BASE двічі клікни «Додати папку»."
