#!/bin/sh
# PDF повного опису: docs/ПОВНИЙ-ОПИС.md → docs/ПОВНИЙ-ОПИС.pdf (A4, зі знімками екрана й змістом-закладками).
#
#   sh scripts/docs-pdf.sh
#
# Потрібні Node (npx — перший раз завантажить markdown-it) і Google Chrome або Chromium. Chrome запускається
# без вікна з тимчасовим профілем: вкладки, розширення й налаштування людини не зачіпаються.
set -eu
cd "$(dirname "$0")/.."

SRC=docs/ПОВНИЙ-ОПИС.md
OUT=docs/ПОВНИЙ-ОПИС.pdf
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

CHROME=""
for c in "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" "/Applications/Chromium.app/Contents/MacOS/Chromium" \
  "$(command -v chromium 2>/dev/null || true)" "$(command -v chromium-browser 2>/dev/null || true)" "$(command -v google-chrome 2>/dev/null || true)"; do
  if [ -n "$c" ] && [ -x "$c" ]; then CHROME="$c"; break; fi
done
[ -n "$CHROME" ] || { echo "Немає Chrome чи Chromium — PDF не зроблено." >&2; exit 1; }

# Посилання на сусідні .md — на GitHub: у PDF відносні стали б шляхами до тек цього комп'ютера й нікуди не вели б.
BLOB="${REPO_URL:-https://github.com/roman885-85/church-app-flutter-bible-sermons-songbook}/blob/main"
npx --yes markdown-it@14 --linkify "$SRC" \
  | sed -E -e "s#<a href=\"\.\./#<a href=\"$BLOB/#g" -e "s#<a href=\"([^\":\#]+\.md)#<a href=\"$BLOB/docs/\1#g" > "$TMP/body.html"

# Сторінка для друку: знімки екрана — відносно docs/ (base).
{
  cat <<EOF
<!doctype html><html lang="uk"><head><meta charset="utf-8"><title>Застосунок церкви «Відродження» — повний опис</title>
<base href="file://$PWD/docs/">
<style>
@page { size: A4; margin: 15mm 14mm 17mm 14mm; }
body { font-family: -apple-system, "Helvetica Neue", Arial, sans-serif; font-size: 10.5pt; line-height: 1.45; color: #111; margin: 0; }
h1 { font-size: 20pt; margin: 0 0 8pt; line-height: 1.2; color: #4a2a1c; }
h2 { font-size: 14pt; margin: 18pt 0 6pt; padding-bottom: 2pt; border-bottom: 1px solid #d8c9b8; color: #4a2a1c; break-after: avoid; }
h3 { font-size: 11.5pt; margin: 12pt 0 4pt; break-after: avoid; }
p { margin: 5pt 0; }
ul, ol { margin: 4pt 0 6pt; padding-left: 18pt; } li { margin: 2pt 0; }
table { border-collapse: collapse; width: 100%; margin: 6pt 0 8pt; font-size: 9.5pt; }
tr { break-inside: avoid; }
th, td { border: 1px solid #c9bcae; padding: 3pt 5pt; vertical-align: top; text-align: left; }
th { background: #f3ece3; }
td img { width: 100%; height: auto; border: 1px solid #ddd; border-radius: 4pt; }
img { max-width: 100%; }
code { font-family: Menlo, Consolas, monospace; font-size: 9pt; background: #f4efe9; padding: 0 2pt; border-radius: 2pt; overflow-wrap: anywhere; }
pre { background: #f4efe9; padding: 6pt 8pt; border-radius: 4pt; white-space: pre-wrap; overflow-wrap: anywhere; break-inside: avoid; }
pre code { background: none; padding: 0; }
blockquote { margin: 6pt 0; padding: 2pt 10pt; border-left: 3pt solid #d8c9b8; color: #444; }
a { color: #6d402c; text-decoration: none; }
</style></head><body>
EOF
  cat "$TMP/body.html"
  echo '</body></html>'
} > "$TMP/doc.html"

mkdir -p "$TMP/profile/tmp"
MAC_CHROMIUM_TMPDIR="$TMP/profile/tmp" TMPDIR="$TMP/profile/tmp/" \
  "$CHROME" --headless=new --disable-gpu --no-first-run --no-default-browser-check --disable-default-apps \
  --disable-extensions --disable-background-networking --disable-component-update --allow-file-access-from-files \
  --user-data-dir="$TMP/profile" --no-pdf-header-footer --generate-pdf-document-outline \
  --print-to-pdf="$TMP/out.pdf" "file://$TMP/doc.html" >/dev/null 2>&1 || true
head -c 4 "$TMP/out.pdf" 2>/dev/null | grep -q '%PDF' || { echo "PDF не вийшов." >&2; exit 1; }
mv "$TMP/out.pdf" "$OUT"
ls -la "$OUT"
