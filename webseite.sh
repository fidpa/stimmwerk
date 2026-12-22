#!/bin/bash
# webseite.sh - Texte im Browser vertonen, anhören und als MP3 speichern, nur auf diesem Rechner
#
# Usage:
#   ./webseite.sh                  # starten und den Browser öffnen, Strg+C beendet
#   ./webseite.sh --einrichten     # beim Anmelden starten (macOS), auch nach einem Update
#   ./webseite.sh --entfernen      # den Start beim Anmelden wieder abschalten
#   ./webseite.sh --port 8096      # anderer Port, auch zusammen mit --einrichten
#
# Exit-Codes: 0 in Ordnung, 1 Fehler, 2 falscher Aufruf
# Einmalig vorher: ./einrichten.sh

set -uo pipefail

ORDNER="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
readonly ORDNER
readonly PY="${ORDNER}/.venv/bin/python"

fehler() { echo "FEHLER: $*" >&2; }

hilfe() {
    cat <<'EOF'
webseite.sh - Texte im Browser vertonen, anhören und als MP3 speichern

Verwendung:
  ./webseite.sh [--port PORT] [--ohne-browser]
  ./webseite.sh --einrichten [--port PORT]
  ./webseite.sh --entfernen

Optionen:
      --einrichten    beim Anmelden starten (LaunchAgent, nur macOS); nach einem Update
                      derselbe Aufruf
      --entfernen     den Start beim Anmelden wieder abschalten
      --port PORT     Port auf 127.0.0.1 (Standard: 8095)
      --ohne-browser  den Browser nicht öffnen
  -h, --hilfe         diese Hilfe

Ohne Option läuft die Seite im Vordergrund, Strg+C beendet sie. Erreichbar ist sie nur auf
diesem Rechner. Die Vertonungen liegen 30 Tage in ~/.cache/stimmwerk/vertonungen.
EOF
}

main() {
    local modus="" port=""
    local -a opts=()
    while [[ $# -gt 0 ]]; do
        case "$1" in
            --einrichten|--entfernen)
                [[ -z "${modus}" ]] || { fehler "Nur eines von --einrichten und --entfernen"; exit 2; }
                modus="$1"; opts+=("$1"); shift ;;
            --port)
                [[ "${2:-}" =~ ^[1-9][0-9]{3,4}$ && "${2}" -ge 1024 && "${2}" -le 65535 ]] \
                    || { fehler "--port braucht eine Zahl von 1024 bis 65535"; exit 2; }
                port="$2"; opts+=(--port "$2"); shift 2 ;;
            --ohne-browser) opts+=("$1"); shift ;;
            -h|--hilfe)     hilfe; exit 0 ;;
            *)              fehler "Unbekannte Option: $1"; hilfe >&2; exit 2 ;;
        esac
    done
    [[ "${modus}" != "--entfernen" || -z "${port}" ]] || { fehler "--port gehört nicht zu --entfernen"; exit 2; }

    if [[ "$(uname -s)" == MINGW* ]]; then
        fehler "Die Webseite läuft unter macOS und Linux. Unter Windows geht ./vorlesen.sh"
        exit 1
    fi
    [[ -x "${PY}" ]] || { fehler "Umgebung fehlt, zuerst ./einrichten.sh ausführen"; exit 1; }
    if [[ "${modus}" != "--entfernen" ]]; then
        command -v ffmpeg >/dev/null 2>&1 || { fehler "ffmpeg fehlt (brew install ffmpeg, unter Linux apt install ffmpeg)"; exit 1; }
    fi
    exec "${PY}" "${ORDNER}/werkzeuge/webseite.py" "${opts[@]+"${opts[@]}"}"
}

main "$@"
