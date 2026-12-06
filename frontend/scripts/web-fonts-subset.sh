#!/usr/bin/env bash
# Q-01-T22 — subset Inter for the public website: Latin, Latin-1 and the punctuation the English
# and French copy uses (— ’ « » … · €, narrow no-break space), WOFF2. Four weights: 400, 600, 700,
# 800 (500 falls back to 400). Each file is ~21 kB instead of ~610 kB for the full OTF.
#
#   INTER_DIR=/usr/share/fonts/opentype/inter scripts/web-fonts-subset.sh
#
# Needs fonttools + brotli (`pip install fonttools brotli`). Inter is under the SIL Open Font
# License 1.1 (src/web/fonts/OFL.txt).
set -euo pipefail
INTER_DIR="${INTER_DIR:-/usr/share/fonts/opentype/inter}"
OUT="$(dirname "$0")/../src/web/fonts"
UNICODES="U+0020-007E,U+00A0-00FF,U+0152-0153,U+0178,U+2013-2014,U+2018-201A,U+201C-201E,U+2022,U+2026,U+2039-203A,U+202F,U+20AC,U+2190-2193,U+2212"
for weight in Regular SemiBold Bold ExtraBold; do
  pyftsubset "$INTER_DIR/Inter-$weight.otf" \
    --unicodes="$UNICODES" \
    --layout-features="kern,liga,calt,tnum,case" \
    --desubroutinize \
    --flavor=woff2 \
    --output-file="$OUT/inter-latin-$(echo "$weight" | tr '[:upper:]' '[:lower:]').woff2"
done
ls -l "$OUT"/*.woff2
