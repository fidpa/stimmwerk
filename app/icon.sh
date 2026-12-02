#!/bin/bash
# icon.sh - app/icon.icns aus app/icon.svg erzeugen
#
# Usage:
#   app/icon.sh    # nach einer Änderung an icon.svg; das Ergebnis wird mit eingecheckt
#
# Die .icns liegt im Repo, damit bauen.sh und die CI ohne librsvg auskommen. bauen.sh kopiert sie
# ins Bundle, Info.plist nennt sie unter CFBundleIconFile. Jede Größe wird aus dem SVG gerechnet,
# nicht aus der größten verkleinert.
#
# Exit-Codes: 0 geschrieben, 1 Fehler (Meldung auf stderr), 2 falscher Aufruf.
#
# Braucht: macOS (iconutil), rsvg-convert (brew install librsvg).

set -uo pipefail

APP_ORDNER="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)" || exit 1
readonly APP_ORDNER

fehler() { echo "FEHLER: $*" >&2; exit 1; }

[[ $# -eq 0 ]] || { echo "FEHLER: icon.sh nimmt keine Argumente" >&2; exit 2; }
command -v rsvg-convert >/dev/null 2>&1 || fehler "rsvg-convert fehlt: brew install librsvg"
command -v iconutil >/dev/null 2>&1 || fehler "iconutil fehlt, nur unter macOS"

ARBEIT=""
trap '[[ -n "${ARBEIT}" ]] && rm -rf "${ARBEIT}"' EXIT
ARBEIT="$(mktemp -d)" || fehler "mktemp scheiterte"
readonly SATZ="${ARBEIT}/icon.iconset"
mkdir "${SATZ}" || fehler "mkdir scheiterte"

# Die zehn Bilder, die iconutil für eine vollständige .icns erwartet
for groesse in 16 32 128 256 512; do
    doppelt=$(( groesse * 2 ))
    rsvg-convert -w "${groesse}" -h "${groesse}" "${APP_ORDNER}/icon.svg" \
        -o "${SATZ}/icon_${groesse}x${groesse}.png" || fehler "rsvg-convert ${groesse} scheiterte"
    rsvg-convert -w "${doppelt}" -h "${doppelt}" "${APP_ORDNER}/icon.svg" \
        -o "${SATZ}/icon_${groesse}x${groesse}@2x.png" || fehler "rsvg-convert ${doppelt} scheiterte"
done
iconutil -c icns "${SATZ}" -o "${APP_ORDNER}/icon.icns" || fehler "iconutil scheiterte"
echo "app/icon.icns geschrieben" >&2
