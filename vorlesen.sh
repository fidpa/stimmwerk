#!/bin/bash
# vorlesen.sh - Text zu Hörbuch (MP3) mit Qwen3-TTS, lokal (Mac mit Apple Silicon, Linux mit NVIDIA,
# Windows 11 mit Vulkan-Grafikkarte in Git Bash)
#
# Usage:
#   ./vorlesen.sh text.txt                 # -> text.mp3 daneben
#   ./vorlesen.sh skript.pdf               # PDF: erst Hörfassung skript_hoerfassung.txt, dann MP3
#   ./vorlesen.sh -v dozent text.txt       # andere Stimme aus stimmen/ oder dem privaten Ordner
#   ./vorlesen.sh -t 1.0 text.txt          # ohne Beschleunigung
#   ./vorlesen.sh kapitel*.txt             # mehrere Dateien, je eine MP3
#   ./vorlesen.sh -z text.json text.txt    # dazu Beginn und Ende jedes Stücks in Sekunden
#
# Einmalig vorher: ./einrichten.sh

set -uo pipefail

ORDNER="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY_REL=".venv/bin/python"
if [[ "$(uname -s)" == MINGW* ]]; then
    # Windows-Python versteht /c/... nicht, C:/... versteht auch Git Bash. Andere
    # Pfade (Eingaben, Temp-Ordner) schreibt Git Bash beim Aufruf selbst um
    ORDNER="$(cygpath -m "${ORDNER}")"
    PY_REL=".venv/Scripts/python.exe"
    export PYTHONUTF8=1
fi
readonly ORDNER
readonly PY="${ORDNER}/${PY_REL}"
readonly STANDARD_STIMME="erzaehler"
# Private Stimmen außerhalb des Repos, wie EIGENE_STIMMEN in werkzeuge/qwen.py
EIGENE_STIMMEN="${STIMMWERK_STIMMEN:-${XDG_CONFIG_HOME:-${HOME}/.config}/stimmwerk/stimmen}"
readonly EIGENE_STIMMEN
# Qwen spricht rund 125 Wörter pro Minute; 1.20 ergibt rund 150 (Tonhöhe bleibt gleich)
readonly STANDARD_TEMPO="1.20"

TMP_DIR=""
TEIL=""  # MP3 im Entstehen, neben ihrem Ziel
# Modelle sind öffentlich; ohne das mahnt Hugging Face bei jedem Lauf einen Token an
export HF_HUB_VERBOSITY=error

info()   { echo "$(date '+%H:%M:%S') $*" >&2; }
fehler() { echo "$(date '+%H:%M:%S') FEHLER: $*" >&2; }

aufraeumen() {
    [[ -n "${TMP_DIR}" && -d "${TMP_DIR}" ]] && rm -rf "${TMP_DIR}"
    [[ -n "${TEIL}" ]] && rm -f "${TEIL}"
}
trap aufraeumen EXIT
trap 'exit 130' INT TERM

hilfe() {
    cat <<'EOF'
vorlesen.sh - Text zu Hörbuch (MP3) mit Qwen3-TTS

Verwendung:
  ./vorlesen.sh [-v STIMME] [-t TEMPO] [-o AUSGABE.mp3] [-z ZEITEN.json] [--mit-atem]
                [--stimme-pruefen MASS] [--pruefbefehl PROGRAMM] DATEI [DATEI ...]

Optionen:
  -v, --stimme NAME   Stimme aus stimmen/ oder dem privaten Ordner (Standard: erzaehler;
                      -l zeigt alle)
  -t, --tempo FAKTOR  Sprechtempo, 0.5 bis 2.0 (Standard: 1.20, rund 150 Wörter pro Minute)
  -o, --ausgabe DATEI Ausgabepfad (nur bei genau einer Eingabedatei)
  -z, --zeiten DATEI  Beginn und Ende jedes gesprochenen Stücks als JSON, in Sekunden
                      der MP3 (nur bei genau einer Eingabedatei)
      --mit-atem      Atemgeräusche nicht absenken
      --stimme-pruefen MASS
                      Stücke neu erzeugen, deren Stimme der Referenz weniger ähnelt
                      (0 bis 1, etwa 0.95; nicht unter Windows)
      --pruefbefehl PROGRAMM
                      eigenes Programm, je Stück aufgerufen mit WAV und Textdatei:
                      Exit 0 in Ordnung, 1 neu erzeugen, sonst nicht geprüft
  -l, --liste         vorhandene Stimmen zeigen
  -h, --hilfe         diese Hilfe

Eingabe: .txt direkt | .md .docx .odt .epub über pandoc | .pdf über werkzeuge/hoerfassung.py

Privater Ordner: $STIMMWERK_STIMMEN, sonst ~/.config/stimmwerk/stimmen (NAME.wav und NAME.txt).
Bei gleichem Namen gilt stimmen/.
EOF
}

stimmen_liste() {
    local f
    # Ohne Treffer bliebe das Muster stehen und ergäbe den Namen „*“
    for f in "${ORDNER}"/stimmen/*.wav "${EIGENE_STIMMEN}"/*.wav; do
        [ -e "${f}" ] || continue
        basename "${f}" .wav
    done | sort -u
}

# Eingabe -> Pfad ohne Endung, gleich für alle Eingaben, die dieselbe MP3 ergäben
ziel_kennung() {
    local ordner pfad klein
    ordner="$(cd "$(dirname "$1")" 2>/dev/null && pwd -P)"
    pfad="${ordner}/$(basename "$1")"
    # Das Dateisystem von macOS und Windows unterscheidet Groß- und Kleinbuchstaben meist nicht
    klein="$(printf '%s' "${pfad}" | tr '[:upper:]' '[:lower:]')"
    [[ "${pfad}" -ef "${klein}" ]] && pfad="${klein}"
    printf '%s' "${pfad%.*}"
}

# Bricht vor dem ersten Rechnen ab, wenn zwei Eingaben dieselbe MP3 ergäben
ziele_pruefen() {
    local src kennung i
    local -a gesehen=() quellen=()
    for src in "$@"; do
        kennung="$(ziel_kennung "${src}")"
        for ((i = 0; i < ${#gesehen[@]}; i++)); do
            [[ "${gesehen[i]}" == "${kennung}" ]] || continue
            [[ "${quellen[i]}" -ef "${src}" ]] && continue  # doppelt genannt, dasselbe Ergebnis
            fehler "${quellen[i]} und ${src} ergäben beide ${src%.*}.mp3; einzeln mit -o aufrufen"
            return 1
        done
        gesehen+=("${kennung}")
        quellen+=("${src}")
    done
}

# Eingabe -> Textdatei für qwen.py; Pfad auf stdout
text_aus() {
    local src="$1" ext
    ext="$(printf '%s' "${src##*.}" | tr '[:upper:]' '[:lower:]')"
    case "${ext}" in
        pdf)
            local hoer="${src%.*}_hoerfassung.txt"
            # Vorhandene Hoerfassung nutzen: sie kann von Hand korrigiert sein
            if [[ -s "${hoer}" ]]; then
                info "Nutze vorhandene Hörfassung ${hoer} (zum Neuerzeugen löschen)"
            else
                info "Hörfassung: ${hoer}"
                "${PY}" "${ORDNER}/werkzeuge/hoerfassung.py" "${src}" -o "${hoer}" >&2 || return 1
            fi
            echo "${hoer}"
            ;;
        md|markdown|docx|odt|epub)
            command -v pandoc >/dev/null 2>&1 || { fehler "pandoc fehlt (brew install pandoc, unter Linux apt install pandoc), nötig für .${ext}"; return 1; }
            # --wrap=none: eine Zeile je Absatz; qwen.py liest Zeilen als Absätze
            pandoc "${src}" -t plain --wrap=none -o "${TMP_DIR}/text.txt" 2>/dev/null || { fehler "pandoc scheiterte: ${src}"; return 1; }
            echo "${TMP_DIR}/text.txt"
            ;;
        *)
            echo "${src}"
            ;;
    esac
}

vertonen() {
    local src="$1" ziel="$2" stimme="$3" tempo="$4" atem="$5" zeiten="$6" stimmmass="$7" pruefbefehl="$8" text
    [[ -s "${src}" ]] || { fehler "Datei fehlt oder ist leer: ${src}"; return 1; }
    text="$(text_aus "${src}")" || return 1

    # Fertige Stücke neben der MP3, nicht im Temp-Verzeichnis: Nach einem Abbruch setzt
    # derselbe Aufruf dort fort. Gelöscht wird der Ordner erst mit der fertigen MP3.
    local stuecke="${ziel%.*}.stuecke"
    local -a opts=(--voice "${stimme}" --stuecke "${stuecke}")
    [[ "${atem}" == "1" ]] && opts+=(--keep-breath)
    [[ -n "${zeiten}" ]] && opts+=(--zeiten "${TMP_DIR}/zeiten.json")
    [[ -n "${stimmmass}" ]] && opts+=(--stimme-pruefen "${stimmmass}")
    [[ -n "${pruefbefehl}" ]] && opts+=(--pruefbefehl "${pruefbefehl}")
    info "Vertonung: ${src} (Stimme ${stimme}, Tempo ${tempo})"
    "${PY}" "${ORDNER}/werkzeuge/qwen.py" "${opts[@]}" "${text}" "${TMP_DIR}/audio.wav" || { fehler "Vertonung scheiterte: ${src}"; return 1; }

    local -a filter=()
    [[ "${tempo}" != "1" && "${tempo}" != "1.0" && "${tempo}" != "1.00" ]] && filter=(-af "atempo=${tempo}")
    # Erst daneben schreiben, dann umbenennen: Bricht ffmpeg ab, bleibt eine vorhandene MP3 heil.
    # Die Endung bleibt am Schluss, daran erkennt ffmpeg das Format
    TEIL="${ziel%.*}.teil-$$.${ziel##*.}"
    ffmpeg -v error -y -i "${TMP_DIR}/audio.wav" "${filter[@]+"${filter[@]}"}" -codec:a libmp3lame -q:a 2 "${TEIL}" \
        && mv -f "${TEIL}" "${ziel}" \
        || { fehler "MP3 scheiterte: ${src}"; rm -f "${TEIL}"; TEIL=""; return 1; }
    TEIL=""
    # Erst nach der fertigen MP3, damit keine neue Zeitdatei neben einer alten MP3 liegt
    if [[ -n "${zeiten}" ]]; then
        "${PY}" "${ORDNER}/werkzeuge/zeiten.py" --stimme "${stimme}" --tempo "${tempo}" \
            "${TMP_DIR}/zeiten.json" "${text}" "${zeiten}" || { fehler "Zeitmarken scheiterten: ${src}"; return 1; }
    fi
    rm -f "${TMP_DIR}/audio.wav" "${TMP_DIR}/text.txt" "${TMP_DIR}/zeiten.json"
    rm -rf "${stuecke}"
    info "Fertig: ${ziel} ($(du -h "${ziel}" | cut -f1))"
}

main() {
    local stimme="${STANDARD_STIMME}" tempo="${STANDARD_TEMPO}" ausgabe="" atem=0 zeiten="" stimmmass="" pruefbefehl=""
    local -a eingaben=()
    while [[ $# -gt 0 ]]; do
        case "$1" in
            -v|--stimme)  stimme="${2:?Stimme fehlt nach $1}"; shift 2 ;;
            -t|--tempo)   tempo="${2:?Tempo fehlt nach $1}"; shift 2 ;;
            -o|--ausgabe) ausgabe="${2:?Ausgabepfad fehlt nach $1}"; shift 2 ;;
            -z|--zeiten)  zeiten="${2:?Pfad fehlt nach $1}"; shift 2 ;;
            --mit-atem)   atem=1; shift ;;
            --stimme-pruefen) stimmmass="${2:?Maß fehlt nach $1}"; shift 2 ;;
            --pruefbefehl) pruefbefehl="${2:?Programm fehlt nach $1}"; shift 2 ;;
            -l|--liste)   stimmen_liste; exit 0 ;;
            -h|--hilfe)   hilfe; exit 0 ;;
            -*)           fehler "Unbekannte Option: $1"; hilfe; exit 1 ;;
            *)            eingaben+=("$1"); shift ;;
        esac
    done

    [[ ${#eingaben[@]} -gt 0 ]] || { hilfe; exit 1; }
    [[ -z "${ausgabe}" || ${#eingaben[@]} -eq 1 ]] || { fehler "-o geht nur bei genau einer Eingabedatei"; exit 1; }
    [[ -z "${zeiten}" || ${#eingaben[@]} -eq 1 ]] || { fehler "-z geht nur bei genau einer Eingabedatei"; exit 1; }
    [[ -x "${PY}" ]] || { fehler "Umgebung fehlt, zuerst ./einrichten.sh ausführen"; exit 1; }
    command -v ffmpeg >/dev/null 2>&1 || { fehler "ffmpeg fehlt (brew install ffmpeg, unter Linux apt install ffmpeg)"; exit 1; }
    [[ -f "${ORDNER}/stimmen/${stimme}.wav" || -f "${EIGENE_STIMMEN}/${stimme}.wav" ]] || { fehler "Stimme '${stimme}' fehlt; vorhanden: $(stimmen_liste | tr '\n' ' ')"; exit 1; }
    awk -v t="${tempo}" 'BEGIN { exit !(t+0 >= 0.5 && t+0 <= 2.0) }' || { fehler "Tempo ${tempo} liegt nicht zwischen 0.5 und 2.0"; exit 1; }

    ziele_pruefen "${eingaben[@]}" || exit 1

    # Ausdrücklich unter TMPDIR: macOS-mktemp legt -t unter /var/folders an und übergeht
    # TMPDIR, was in einer Sandbox mit eigenem Temp-Verzeichnis scheitert
    TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/vorlesen.XXXXXX")" || { fehler "Temp-Verzeichnis nicht anlegbar"; exit 1; }

    local rc=0 src
    for src in "${eingaben[@]}"; do
        vertonen "${src}" "${ausgabe:-${src%.*}.mp3}" "${stimme}" "${tempo}" "${atem}" "${zeiten}" "${stimmmass}" "${pruefbefehl}" || rc=1
    done
    exit "${rc}"
}

main "$@"
