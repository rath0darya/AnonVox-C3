#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BUILD="$ROOT/build"
DIST="$ROOT/dist"
TOOLS="$BUILD/toolchain"
CLASSES="$BUILD/classes"
PREVERIFIED="$BUILD/preverified"
VERSION="${BROWSER_VERSION:-0.1.0}"
VERSION="${VERSION#browser-v}"

# Public, version-pinned Java ME toolchain. No private SDK URL or repository secret.
ECJ_VERSION="3.38.0"
API_VERSION="2.0.4"
PROGUARD_VERSION="7.8.2"
ECJ="$TOOLS/ecj-$ECJ_VERSION.jar"
CLDC="$TOOLS/cldcapi11-$API_VERSION.jar"
MIDP="$TOOLS/midpapi20-$API_VERSION.jar"
PROGUARD_ZIP="$TOOLS/proguard-$PROGUARD_VERSION.zip"
PROGUARD_HOME="$TOOLS/proguard-$PROGUARD_VERSION"

mkdir -p "$TOOLS" "$CLASSES" "$PREVERIFIED" "$DIST"
command -v java >/dev/null
command -v javac >/dev/null
command -v jar >/dev/null
command -v curl >/dev/null
command -v unzip >/dev/null
command -v rsvg-convert >/dev/null

download() {
  local url="$1" target="$2"
  if [[ ! -s "$target" ]]; then
    curl --fail --location --retry 3 --retry-delay 2 "$url" -o "$target.tmp"
    mv "$target.tmp" "$target"
  fi
}

download "https://repo.maven.apache.org/maven2/org/eclipse/jdt/ecj/$ECJ_VERSION/ecj-$ECJ_VERSION.jar" "$ECJ"
download "https://repo.maven.apache.org/maven2/org/microemu/cldcapi11/$API_VERSION/cldcapi11-$API_VERSION.jar" "$CLDC"
download "https://repo.maven.apache.org/maven2/org/microemu/midpapi20/$API_VERSION/midpapi20-$API_VERSION.jar" "$MIDP"
download "https://github.com/Guardsquare/proguard/releases/download/v$PROGUARD_VERSION/proguard-$PROGUARD_VERSION.zip" "$PROGUARD_ZIP"

if [[ ! -x "$PROGUARD_HOME/bin/proguard.sh" ]]; then
  rm -rf "$PROGUARD_HOME"
  unzip -q "$PROGUARD_ZIP" -d "$TOOLS"
fi

rm -rf "$CLASSES" "$PREVERIFIED" "$DIST"
mkdir -p "$CLASSES" "$PREVERIFIED" "$DIST"
find "$ROOT/midlet/src" -type f -name '*.java' -print > "$BUILD/sources.txt"
[[ -s "$BUILD/sources.txt" ]] || { echo "No Java sources found" >&2; exit 2; }

java -jar "$ECJ" -nowarn -source 1.3 -target 1.1 \
  -bootclasspath "$CLDC:$MIDP" -classpath "$CLDC:$MIDP" \
  -d "$CLASSES" @"$BUILD/sources.txt"

jar cf "$BUILD/unverified.jar" -C "$CLASSES" .
bash "$PROGUARD_HOME/bin/proguard.sh" \
  -injars "$BUILD/unverified.jar" \
  -outjars "$BUILD/preverified.jar" \
  -libraryjars "$CLDC" \
  -libraryjars "$MIDP" \
  -microedition -dontshrink -dontoptimize -dontobfuscate -dontwarn \
  -keep 'public class * extends javax.microedition.midlet.MIDlet { public *; }'

# MIDP launcher icon is a PNG resource referenced by MIDlet-1 in the manifest/JAD.
rsvg-convert --width=32 --height=32 "$ROOT/midlet/resources/icon.svg" > "$PREVERIFIED/icon.png"
unzip -q "$BUILD/preverified.jar" -d "$PREVERIFIED"
cp "$ROOT/midlet/resources/icon.svg" "$PREVERIFIED/icon.svg"
cp "$ROOT/midlet/resources/MANIFEST.MF" "$BUILD/MANIFEST.MF"
jar cfm "$DIST/AnonVoxBrowser.jar" "$BUILD/MANIFEST.MF" -C "$PREVERIFIED" .

JAR_SIZE="$(wc -c < "$DIST/AnonVoxBrowser.jar" | tr -d ' ')"
sed -e "s/@VERSION@/$VERSION/g" -e "s/@JAR_SIZE@/$JAR_SIZE/g" \
  "$ROOT/midlet/resources/AnonVoxBrowser.jad.template" > "$DIST/AnonVoxBrowser.jad"

jar tf "$DIST/AnonVoxBrowser.jar" | grep -q '^AnonVoxBrowser.class$'
jar tf "$DIST/AnonVoxBrowser.jar" | grep -q '^icon.png$'
grep -q "^MIDlet-Jar-Size: $JAR_SIZE$" "$DIST/AnonVoxBrowser.jad"
grep -q "^MIDlet-Version: $VERSION$" "$DIST/AnonVoxBrowser.jad"
echo "Built $DIST/AnonVoxBrowser.jar ($JAR_SIZE bytes) and matching JAD for version $VERSION."
