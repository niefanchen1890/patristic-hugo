#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -d public/pagefind ]; then
  ./build.sh
fi
PORT="${1:-1313}"
echo "啟動本機預覽伺服器：http://127.0.0.1:${PORT}/ （Ctrl+C 停止）"
python3 -m http.server "${PORT}" --bind 127.0.0.1 --directory public
