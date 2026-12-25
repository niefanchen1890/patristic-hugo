#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
echo "[1/3] 轉換典籍（一章一 md）..."
python3 scripts/convert_from_patristic_site.py
echo "[2/3] Hugo 建置全站 HTML..."
rm -rf public
hugo --minify
echo "[3/3] 建立 Pagefind 分片全文檢索索引..."
npx pagefind --site public --output-subdir pagefind --force-language zh-hant
echo "完成！輸出位於 public/，可執行 ./serve.sh 在本機預覽。"
