#!/bin/bash
# bauen.sh - Stimmwerk.app bauen: Hülle in Swift, gebündeltes Python, Teilkopie des Kerns
#
# Usage:
#   app/bauen.sh [--version vX.Y.Z]   # Bundle unter $STIMMWERK_BAU bauen und prüfen
#   app/bauen.sh --lock               # app/pakete.lock aus app/pakete.txt und requirements.txt neu
#
# Gebaut wird außerhalb des Repos (STIMMWERK_BAU, Standard in app/kennung.sh), damit
# ruff, Strings-Scan und gitleaks im Release-Ablauf das Bundle nicht mitprüfen. Ohne --version
# gilt git describe. Signieren, Notarisieren und das DMG übernimmt app/signieren.sh.
#
# Exit-Codes: 0 fertig und geprüft, 1 Fehler (Meldung auf stderr), 2 falscher Aufruf.
#
# Braucht: Mac mit Apple Silicon, uv, Xcode oder Command Line Tools (swiftc).

set -uo pipefail

APP_ORDNER="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)" || exit 1
readonly APP_ORDNER
readonly REPO="${APP_ORDNER%/app}"
# shellcheck source=app/kennung.sh
source "${APP_ORDNER}/kennung.sh" || exit 1

fehler() { echo "FEHLER: $*" >&2; exit 1; }
schritt() { echo "== $*" >&2; }

[[ "$(uname -s)" == "Darwin" && "$(uname -m)" == "arm64" ]] || fehler "Nur auf einem Mac mit Apple Silicon"
command -v uv >/dev/null 2>&1 || fehler "uv fehlt: brew install uv"

export MACOSX_DEPLOYMENT_TARGET="${MACOS_MIN}"

lock_schreiben() {
    # Direkte Pins aus requirements.txt für die Namen aus pakete.txt; den Rest löst uv auf. Über
    # stdin statt über eine Temp-Datei: deren Pfad stünde sonst in den Herkunftszeilen der Datei
    local pins="" name zeile
    while read -r name; do
        [[ -z "${name}" || "${name}" == \#* ]] && continue
        zeile="$(grep -iE "^${name}==" "${REPO}/requirements.txt")" \
            || fehler "${name} fehlt in requirements.txt"
        pins+="${zeile}"$'\n'
    done < "${APP_ORDNER}/pakete.txt"
    printf '%s' "${pins}" | uv pip compile -q - --python-version 3.12 \
        --python-platform aarch64-apple-darwin --generate-hashes \
        --custom-compile-command "app/bauen.sh --lock" -o "${APP_ORDNER}/pakete.lock" \
        || fehler "uv pip compile scheiterte"
    echo "app/pakete.lock neu geschrieben" >&2
}

VERSION=""
while [[ $# -gt 0 ]]; do
    case "$1" in
        --lock) lock_schreiben; exit 0 ;;
        --version)
            [[ $# -ge 2 && -n "$2" ]] || { echo "FEHLER: --version braucht vX.Y.Z" >&2; exit 2; }
            VERSION="$2"; shift 2 ;;
        *) echo "FEHLER: Unbekannte Option: $1" >&2; exit 2 ;;
    esac
done
if [[ -z "${VERSION}" ]]; then
    VERSION="$(git -C "${REPO}" describe --tags --always --dirty 2>/dev/null)" || VERSION="v0.0.0"
fi
[[ -f "${APP_ORDNER}/pakete.lock" ]] || fehler "app/pakete.lock fehlt: app/bauen.sh --lock"

# CFBundleShortVersionString braucht X.Y.Z, CFBundleVersion eine wachsende Zahl
KURZ="$(echo "${VERSION#v}" | grep -oE '^[0-9]+\.[0-9]+\.[0-9]+')" || KURZ="0.0.0"
IFS=. read -r X Y Z <<< "${KURZ}"
BUILD=$(( X * 10000 + Y * 100 + Z ))

schritt "Bundle ${VERSION} nach ${BUNDLE}"
rm -rf "${BUNDLE}" || fehler "altes Bundle nicht löschbar: ${BUNDLE}"
mkdir -p "${BUNDLE}/Contents/MacOS" "${BUNDLE}/Contents/Resources" || fehler "mkdir scheiterte"
readonly RES="${BUNDLE}/Contents/Resources"

schritt "Python ${PY_VERSION}"
uv python install -q "${PY_VERSION}" || fehler "uv python install ${PY_VERSION} scheiterte"
UV_PYTHON="$(uv python dir)" || fehler "uv python dir scheiterte"
readonly QUELLE="${UV_PYTHON}/cpython-${PY_VERSION}-macos-aarch64-none"
[[ -x "${QUELLE}/bin/python3" ]] || fehler "python-build-standalone fehlt: ${QUELLE}"
ditto "${QUELLE}" "${RES}/python" || fehler "Python nicht kopierbar"
readonly PY="${RES}/python/bin/python3"
readonly LIB="${RES}/python/lib/python3.12"
# Nie gebraucht: Tcl/Tk, IDLE, Tests der Standardbibliothek, pip und Werkzeuge zum Bauen
rm -rf "${RES}/python/lib/"{libtcl,libtk,tcl,tk,itcl,thread}* "${RES}/python/lib/pkgconfig" \
       "${RES}/python/include" "${RES}/python/share" \
       "${LIB}/"{test,idlelib,tkinter,turtledemo,ensurepip,lib2to3,config-3.12-darwin} \
       "${LIB}/lib-dynload/_tkinter"* "${LIB}/site-packages/pip" "${LIB}/site-packages/pip-"* \
       "${RES}/python/bin/"{2to3,idle,pip,pydoc,python3-config,python3.12-config}* \
    || fehler "Ausdünnen scheiterte"
# uv kennzeichnet seine Pythons als extern verwaltet; im Bundle verwaltet nur dieses Skript
rm -f "${LIB}/EXTERNALLY-MANAGED"

schritt "Pakete aus app/pakete.lock"
uv pip install -q --python "${PY}" --python-platform aarch64-apple-darwin --no-deps \
    -r "${APP_ORDNER}/pakete.lock" || fehler "Pakete nicht installierbar"
# Testmodule der Pakete: nie geladen, aber Platz und Signaturen
find "${LIB}/site-packages" -type d -name tests -prune -exec rm -rf {} + \
    || fehler "Testmodule nicht löschbar"
rm -f "${LIB}/site-packages/numpy/_core/"_*_tests*.so
# sounddevice bringt PortAudio für alle Plattformen mit; auf dem Mac gilt nur die .dylib
rm -f "${LIB}/site-packages/_sounddevice_data/portaudio-binaries/"*.dll

schritt "Kern"
readonly ZIEL="${RES}/${KERN}"
# Code auch, wenn er noch nicht committet ist (ein Entwicklungsbau braucht eine neue Datei
# sofort); Stimmen nur, wenn git sie kennt: Eigene, ungetrackte Stimmen im Arbeitsbaum gehören
# nicht in ein DMG, das öffentlich wird. Jede Datei steht hier mit Namen, denn ein Muster wie *.py
# nähme auch Entwürfe mit. Der Rechenweg für Windows (werkzeuge/qwen_gguf.py,
# werkzeuge/qwen3_tts_gguf/) fehlt mit Absicht: Auf dem Mac importiert ihn nichts, und jede Datei
# müsste einzeln signiert werden
readonly KERN_CODE=(
    sprechen.sh LICENSE THIRD_PARTY_LICENSES.md
    werkzeuge/sprechdienst.py werkzeuge/qwen.py werkzeuge/atem.py werkzeuge/modelle.py
    werkzeuge/sperre.py werkzeuge/mikrofon.py werkzeuge/daempfen.py werkzeuge/vorrat.py
    werkzeuge/laute.py werkzeuge/stillstand.py werkzeuge/kopfhoerer.py
    integrationen/claude-code/claude_sprechen.py integrationen/claude-code/hook_einrichtung.py
    integrationen/claude-code/sprechen.md integrationen/claude-code/README.md
)
CODE="$(git -C "${REPO}" ls-files --cached --others --exclude-standard -- "${KERN_CODE[@]}")" \
    || fehler "git ls-files scheiterte"
STIMMEN="$(git -C "${REPO}" ls-files -- stimmen)" || fehler "git ls-files scheiterte"
for datei in "${KERN_CODE[@]}"; do
    [[ $'\n'"${CODE}"$'\n' == *$'\n'"${datei}"$'\n'* ]] || fehler "Kern unvollständig, es fehlt ${datei}"
done
KERN_DATEIEN="${CODE}"$'\n'"${STIMMEN}"
while read -r datei; do
    mkdir -p "${ZIEL}/$(dirname "${datei}")" && cp "${REPO}/${datei}" "${ZIEL}/${datei}" \
        || fehler "nicht kopierbar: ${datei}"
done <<< "${KERN_DATEIEN}"
# Format wie git describe, damit der Vergleich der Versionen in pruefen passt
echo "${VERSION}" > "${ZIEL}/VERSION" || fehler "VERSION nicht schreibbar"

schritt "Lizenzen"
mkdir -p "${RES}/Lizenzen/python" || fehler "mkdir scheiterte"
cp "${QUELLE}/lib/python3.12/LICENSE.txt" "${RES}/Lizenzen/python/" 2>/dev/null \
    || echo "Hinweis: keine LICENSE.txt in python-build-standalone" >&2
for info in "${LIB}/site-packages/"*.dist-info; do
    paket="$(basename "${info}" .dist-info)"
    for lizenz in "${info}"/LICENSE* "${info}"/COPYING* "${info}"/licenses/*; do
        [[ -f "${lizenz}" ]] || continue
        mkdir -p "${RES}/Lizenzen/${paket}" && cp "${lizenz}" "${RES}/Lizenzen/${paket}/" \
            || fehler "Lizenz nicht kopierbar: ${lizenz}"
    done
done

schritt "Bytecode (unchecked-hash)"
# Über alles, nicht nur den Kern: Auch Kindprozesse ohne -B fänden sonst veralteten Bytecode und
# schrieben neuen in das signierte Bundle
"${PY}" -I -m compileall -q -f -j 0 --invalidation-mode unchecked-hash "${LIB}" "${ZIEL}" \
    >/dev/null || fehler "compileall scheiterte"

schritt "Module des Kerns laden"
# Eine Datei, die ein Modul importiert und die in KERN_CODE fehlt, fiele sonst erst beim Nutzer auf
"${PY}" -I -B -c '
import importlib, sys
from pathlib import Path
dateien = [Path(d) for d in sys.argv[1:] if d.endswith(".py")]
sys.path[:0] = dict.fromkeys(str(d.parent) for d in dateien)
for datei in dateien:
    importlib.import_module(datei.stem)
# Das Hook-Skript lädt dieses Modul erst im Befehl
if sys.modules["claude_sprechen"]._einrichtung([]) is None:
    sys.exit(1)
print(len(dateien), "Module geladen", file=sys.stderr)
' "${KERN_CODE[@]/#/${ZIEL}/}" || fehler "Ein Modul des Kerns lädt im Bundle nicht"

schritt "Hülle in Swift"
xcrun swiftc -O -target "arm64-apple-macos${MACOS_MIN}" \
    "${APP_ORDNER}/Quellen/${NAME}/"*.swift -o "${BUNDLE}/Contents/MacOS/${NAME}" \
    || fehler "swiftc scheiterte"
sed -e "s/@NAME@/${NAME}/g" -e "s/@KENNUNG@/${KENNUNG}/g" -e "s/@VERSION@/${KURZ}/g" \
    -e "s/@BUILD@/${BUILD}/g" -e "s/@MACOS_MIN@/${MACOS_MIN}/g" \
    "${APP_ORDNER}/Info.plist" > "${BUNDLE}/Contents/Info.plist" || fehler "Info.plist scheiterte"
plutil -lint -s "${BUNDLE}/Contents/Info.plist" || fehler "Info.plist ungültig"
# Erzeugt von app/icon.sh aus icon.svg, eingecheckt, damit der Bau ohne librsvg auskommt
cp "${APP_ORDNER}/icon.icns" "${RES}/icon.icns" || fehler "icon.icns fehlt: app/icon.sh"

schritt "Prüfen"
"${PY}" -I -c "import mlx.core, mlx_audio, sounddevice, soundfile, numpy, scipy.signal, transformers" \
    || fehler "Pakete im Bundle nicht importierbar"
python3 -I "${APP_ORDNER}/bundle_pruefen.py" pruefen "${BUNDLE}" "${MACOS_MIN}" \
    || fehler "Bundle hält die Vorgaben nicht ein (Befunde oben)"

echo "Fertig: ${BUNDLE} ($(du -sh "${BUNDLE}" | cut -f1))" >&2
