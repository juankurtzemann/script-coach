#!/bin/bash
# Renders docs/deck/deck.html into docs/ScriptCoach_deck.pdf (8 pages, 16:9) with headless Chrome,
# plus one PNG preview per page in docs/deck/pages/ (needs poppler's pdftoppm for the previews).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="$HERE/../ScriptCoach_deck.pdf"
CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
URL="file://$(python3 -c 'import sys, urllib.parse; print(urllib.parse.quote(sys.argv[1]))' "$HERE/deck.html")"

(cd "$HERE" && python3 crop.py listening score drill almost pass write done)

"$CHROME" --headless=new --disable-gpu --no-pdf-header-footer --virtual-time-budget=15000 \
  --print-to-pdf="$OUT" "$URL" 2>/dev/null
echo "pdf: $OUT"

if command -v pdftoppm >/dev/null; then
  mkdir -p "$HERE/pages"
  rm -f "$HERE"/pages/page-*.png
  pdftoppm -png -r 54 "$OUT" "$HERE/pages/page"
  ls "$HERE/pages"
fi
