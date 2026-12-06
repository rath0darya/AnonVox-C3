#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/build"
DIST="$ROOT/dist"
SRC="$ROOT/midlet/src"
WTK_HOME="${WTK_HOME:-}"

if [[ -z "$WTK_HOME" || ! -d "$WTK_HOME" ]]; then
  echo "ERROR: Set WTK_HOME to an installed Java ME Wireless Toolkit / compatible MIDP SDK." >&2
  exit 2
fi

find_file() {
  local name="$1"
  find "$WTK_HOME" -type f -name "$name" -print -quit
}

CLDC_API="$(find_file cldcapi11.jar)"
MIDP_API="$(find_file midpapi20.jar)"
PREVERIFY="$(find "$WTK_HOME" -type f \( -name preverify -o -name preverify.exe \) -print -quit)"

[[ -n "$CLDC_API" && -f "$CLDC_API" ]] || { echo "Missing cldcapi11.jar in WTK_HOME" >&2; exit 2; }
[[ -n "$MIDP_API" && -f "$MIDP_API" ]] || { echo "Missing midpapi20.jar in WTK_HOME" >&2; exit 2; }
[[ -n "$PREVERIFY" && -x "$PREVERIFY" ]] || { echo "Missing executable preverify in WTK_HOME" >&2; exit 2; }

rm -rf "$OUT" "$DIST"
mkdir -p "$OUT/classes" "$OUT/preverified" "$DIST"

find "$SRC" -type f -name '*.java' -print > "$OUT/sources.txt"
[[ -s "$OUT/sources.txt" ]] || { echo "No Java sources found under $SRC" >&2; exit 2; }

BOOT="$CLDC_API:$MIDP_API"
javac -source 1.3 -target 1.1 -bootclasspath "$BOOT" -encoding UTF-8 \
  -d "$OUT/classes" @"$OUT/sources.txt"

"$PREVERIFY" -classpath "$BOOT" -d "$OUT/preverified" "$OUT/classes"

cp "$ROOT/midlet/resources/MANIFEST.MF" "$OUT/MANIFEST.MF"
rsvg-convert --width=32 --height=32 "$ROOT/midlet/resources/icon.svg" > "$OUT/preverified/icon.png"
jar cfm "$DIST/AnonVoxBrowser.jar" "$OUT/MANIFEST.MF" -C "$OUT/preverified" .

JAR_SIZE="$(wc -c < "$DIST/AnonVoxBrowser.jar" | tr -d ' ')"
VERSION="${BROWSER_VERSION:-0.1.0}"
VERSION="${VERSION#browser-v}"
sed -e "s/@VERSION@/$VERSION/g" -e "s/@JAR_SIZE@/$JAR_SIZE/g" \
  "$ROOT/midlet/resources/AnonVoxBrowser.jad.template" > "$DIST/AnonVoxBrowser.jad"

jar tf "$DIST/AnonVoxBrowser.jar" | grep -q '^AnonVoxBrowser.class$'
grep -q "^MIDlet-Jar-Size: $JAR_SIZE$" "$DIST/AnonVoxBrowser.jad"
echo "Built $DIST/AnonVoxBrowser.jar ($JAR_SIZE bytes) and matching JAD."
