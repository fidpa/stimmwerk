#!/bin/bash
# einrichten.sh - Python-Umgebung .venv für vorlesen.sh und den Sprechdienst anlegen (einmalig)
#
# Aufruf: ./einrichten.sh (ohne Argumente)
# Exit:   0 fertig, 1 Fehler (Meldung auf stderr), 2 falscher Aufruf
#
# Braucht: einen Mac mit Apple Silicon oder Linux x86_64 mit NVIDIA-Karte (Treiber ab 580,
# Rechenfähigkeit ab 7.5), Python 3.10 bis 3.12 (oder uv), ffmpeg; unter Linux dazu PortAudio
# (libportaudio2). Die .venv belegt auf dem Mac rund 0,5 GB (gemessen 30.11.2026). Die
# Sprachmodelle (rund 3 GB) lädt erst der erste Aufruf von vorlesen.sh oder sprechen.sh.
#
# Windows 11 x64 (in Git Bash): Grafikkarte mit Vulkan und 2,5 GB freiem Grafikspeicher,
# Python 3.12 (py-Starter von python.org oder uv), ffmpeg mit ffplay, die Visual-C++-Laufzeit.
# Dort holt dieser Aufruf auch llama.cpp und die Modelldateien (rund 3 GB) und misst zum Schluss,
# wie schnell die Karte spricht. Ohne Vulkan-Karte endet er mit Exit 1 und nennt den Fernbetrieb.

set -uo pipefail

ORDNER="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Windows-Python versteht /c/... nicht, C:/... versteht auch Git Bash
[[ "$(uname -s)" == MINGW* ]] && ORDNER="$(cygpath -m "${ORDNER}")"
readonly ORDNER
readonly VENV="${ORDNER}/.venv"
readonly VENV_ALT="${VENV}.alt"  # die bisherige Umgebung, solange die neue entsteht
readonly TREIBER_MIN=580
readonly RECHEN_MIN=75  # Rechenfähigkeit 7.5 mal 10, Untergrenze von MLX über CUDA
readonly FREI_MIN=6000  # MiB auf der Karte, gemessen 7,2 GB in der Spitze (Hörbuch, 30.11.2026)
readonly GLIBC_MIN=235  # glibc 2.35 mal 100: Die Pakete mlx und mlx-cuda-13 sind manylinux_2_35

ANGELEGT=0
fehler() {
    echo "FEHLER: $*" >&2
    exit 1
}

# Beim Ende, auch nach Strg+C: Eine halbe .venv hielten sprechen.sh und das Hook-Skript für gültig,
# deshalb weg damit. Gab es vorher eine, gilt sie wieder
aufraeumen() {
    [[ "${ANGELEGT}" == 1 ]] || return 0
    rm -rf "${VENV}"
    if [[ -e "${VENV_ALT}" || -L "${VENV_ALT}" ]]; then
        mv "${VENV_ALT}" "${VENV}" && echo "Die bisherige Umgebung bleibt in Kraft." >&2
    fi
}
trap aufraeumen EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# Vor dem Anlegen: Die bisherige .venv wartet unter VENV_ALT, bis die neue geprüft ist. Liegt dort
# schon eine, wurde ein früherer Lauf hart beendet, und die .venv daneben ist halb
platz_machen() {
    if [[ -e "${VENV_ALT}" || -L "${VENV_ALT}" ]]; then
        rm -rf "${VENV}" || fehler "${VENV} nicht ersetzbar"
    elif [[ -e "${VENV}" || -L "${VENV}" ]]; then
        mv "${VENV}" "${VENV_ALT}" \
            || fehler "${VENV} nicht ersetzbar, benutzt sie noch ein Programm?"
    fi
    ANGELEGT=1
}

# Die neue Umgebung ist geprüft und bleibt, auch wenn danach noch etwas scheitert
uebernehmen() {
    ANGELEGT=0
    # Erst umbenennen: Endet der Lauf mitten im Löschen, hielte der nächste den Rest sonst für die
    # gute alte Umgebung
    if [[ -e "${VENV_ALT}" || -L "${VENV_ALT}" ]]; then
        rm -rf "${VENV}.weg"
        mv "${VENV_ALT}" "${VENV}.weg" && rm -rf "${VENV}.weg"
    fi
}

[[ $# -eq 0 ]] || { echo "Aufruf: $0 (ohne Argumente)" >&2; exit 2; }

# Linux: glibc, dann Karte, Treiber und Rechenfähigkeit aus nvidia-smi (erst in eine Variable,
# dann prüfen). Geprüft ist nur Ubuntu 24.04; die Paketnamen gelten für Debian und Ubuntu, in
# Klammern für Fedora
linux_pruefen() {
    local ausgabe zeile treiber faehig frei glibc
    glibc="$(getconf GNU_LIBC_VERSION 2>/dev/null)" \
        || fehler "Keine glibc gefunden (etwa Alpine mit musl); Stimmwerk braucht glibc 2.35 oder neuer."
    glibc="${glibc##* }"
    [[ "${glibc}" =~ ^[0-9]+\.[0-9]+ ]] || fehler "glibc-Version nicht lesbar: ${glibc}"
    local neben="${glibc#*.}"
    (( ${glibc%%.*} * 100 + ${neben%%.*} >= GLIBC_MIN )) \
        || fehler "glibc ${glibc} ist zu alt, MLX braucht 2.35 oder neuer (ab Ubuntu 22.04, Debian 12, Fedora 36)."
    command -v nvidia-smi >/dev/null 2>&1 \
        || fehler "Unter Linux braucht Stimmwerk eine NVIDIA-Grafikkarte mit Treiber (nvidia-smi fehlt); ohne sie geht der Fernbetrieb über einen Mac (integrationen/claude-code/README.md)."
    ausgabe="$(nvidia-smi --query-gpu=driver_version,compute_cap,memory.free \
        --format=csv,noheader,nounits 2>&1)" \
        || fehler "nvidia-smi meldet keine Karte: ${ausgabe}"
    zeile="${ausgabe%%$'\n'*}"
    IFS=', ' read -r treiber faehig frei <<< "${zeile}"
    [[ "${treiber%%.*}" =~ ^[0-9]+$ && "${faehig}" =~ ^[0-9]+\.[0-9]+$ ]] \
        || fehler "nvidia-smi lieferte unerwartet: ${zeile}"
    (( ${treiber%%.*} >= TREIBER_MIN )) \
        || fehler "NVIDIA-Treiber ${treiber} ist zu alt, MLX über CUDA 13 braucht ${TREIBER_MIN} oder neuer."
    (( ${faehig%%.*} * 10 + ${faehig#*.} >= RECHEN_MIN )) \
        || fehler "Die Karte hat Rechenfähigkeit ${faehig}, MLX über CUDA braucht 7.5 oder mehr (ab RTX 20xx)."
    if [[ "${frei}" =~ ^[0-9]+$ ]] && (( frei < FREI_MIN )); then
        echo "Hinweis: Auf der Karte sind nur ${frei} MiB frei, Stimmwerk braucht bis rund 7 GB." >&2
    fi
    if grep -qi microsoft /proc/version 2>/dev/null; then
        echo "Hinweis: WSL erkannt. Rechnen geht, die Wiedergabe unter WSL ist ungeprüft." >&2
    fi
    local libs
    libs="$(ldconfig -p 2>/dev/null)"
    [[ "${libs}" == *libportaudio.so.2* ]] \
        || fehler "PortAudio fehlt: sudo apt install libportaudio2 (Fedora: sudo dnf install portaudio)"
    command -v ffmpeg >/dev/null 2>&1 \
        || fehler "ffmpeg fehlt: sudo apt install ffmpeg (Fedora: sudo dnf install ffmpeg-free)"
    command -v pandoc >/dev/null 2>&1 || echo "Hinweis: pandoc fehlt (sudo apt install pandoc, Fedora: sudo dnf install pandoc), nur nötig für .md, .docx, .odt, .epub" >&2
}

# Windows (Git Bash): ffmpeg samt ffplay (das Hook-Skript spielt damit ab) und die
# Visual-C++-Laufzeit, die llama.cpp braucht. Die Karte prüft qwen_gguf.py nach der Installation
windows_pruefen() {
    command -v ffmpeg >/dev/null 2>&1 && command -v ffplay >/dev/null 2>&1 \
        || fehler "ffmpeg mit ffplay fehlt: winget install Gyan.FFmpeg (danach Git Bash neu öffnen)"
    local system32="${SYSTEMROOT:-C:\\Windows}"
    system32="$(cygpath -u "${system32}")/System32"
    [[ -f "${system32}/msvcp140.dll" && -f "${system32}/vcruntime140_1.dll" ]] \
        || fehler "Visual-C++-Laufzeit fehlt: winget install Microsoft.VCRedist.2015+.x64"
    command -v pandoc >/dev/null 2>&1 || echo "Hinweis: pandoc fehlt (winget install JohnMacFarlane.Pandoc), nur nötig für .md, .docx, .odt, .epub" >&2
}

VENV_PY="${VENV}/bin/python"
SYSTEM="$(uname -s)/$(uname -m)"
case "${SYSTEM}" in
    Darwin/arm64)
        PAKETE="${ORDNER}/requirements.txt"
        PROBE='import mlx_audio, scipy.signal, soundfile, fitz'
        command -v ffmpeg >/dev/null 2>&1 || fehler "ffmpeg fehlt: brew install ffmpeg"
        command -v pandoc >/dev/null 2>&1 || echo "Hinweis: pandoc fehlt (brew install pandoc), nur nötig für .md, .docx, .odt, .epub" >&2
        PY_HINWEIS="brew install python@3.12 (oder uv: brew install uv)"
        ;;
    Linux/x86_64)
        linux_pruefen
        PAKETE="${ORDNER}/requirements-linux.txt"
        # Rechnet einmal wirklich auf der Karte: import mlx_audio allein lädt mlx noch nicht
        PROBE='import mlx.core as mx, mlx_audio, scipy.signal, soundfile, fitz, sounddevice; mx.eval(mx.ones(4).sum())'
        PY_HINWEIS="sudo apt install python3.12 python3.12-venv (Fedora: sudo dnf install python3.12), oder uv"
        ;;
    MINGW64_NT*/x86_64)
        windows_pruefen
        PAKETE="${ORDNER}/requirements-windows.txt"
        PROBE='import onnxruntime, gguf, tokenizers, scipy.signal, soundfile, fitz'
        PY_HINWEIS="winget install Python.Python.3.12 (oder uv: winget install astral-sh.uv)"
        VENV_PY="${VENV}/Scripts/python.exe"
        # Umlaute zwischen Git Bash und Python
        export PYTHONUTF8=1
        # Ein laufender Dienst hält DLLs und Dateien der .venv offen
        if [[ -x "${VENV_PY}" ]]; then
            "${VENV_PY}" "${ORDNER}/werkzeuge/sprechdienst.py" --beenden >/dev/null 2>&1 || true
        fi
        ;;
    *)
        fehler "Nicht unterstützt (${SYSTEM}): Stimmwerk rechnet auf einem Mac mit Apple Silicon, unter Linux x86_64 mit NVIDIA-Karte oder unter Windows 11 mit Vulkan-Grafikkarte."
        ;;
esac
readonly VENV_PY

if command -v uv >/dev/null 2>&1; then
    echo "Lege ${VENV} mit uv an ..."
    platz_machen
    uv venv -q --python 3.12 "${VENV}" || fehler "uv venv scheiterte"
    uv pip install -q --python "${VENV_PY}" -r "${PAKETE}" || fehler "Installation scheiterte"
else
    py=()
    if [[ "${SYSTEM}" == MINGW* ]]; then
        # Unter Windows ist python3 oft nur der Platzhalter des Microsoft Store (WindowsApps);
        # py ist der Starter von python.org. Nur 3.12: für 3.10 und 3.11 fehlen geprüfte Pakete
        if command -v py >/dev/null 2>&1 && py -3.12 -c '' >/dev/null 2>&1; then
            py=(py -3.12)
        else
            for kandidat in python3.12 python; do
                pfad="$(command -v "${kandidat}" 2>/dev/null)" || continue
                [[ "${pfad}" == *WindowsApps* ]] && continue
                "${kandidat}" -c 'import sys; sys.exit(sys.version_info[:2] != (3, 12))' \
                    >/dev/null 2>&1 && { py=("${kandidat}"); break; }
            done
        fi
    else
        for kandidat in python3.12 python3.11 python3.10; do
            command -v "${kandidat}" >/dev/null 2>&1 && { py=("${kandidat}"); break; }
        done
    fi
    [[ ${#py[@]} -gt 0 ]] || fehler "Python fehlt: ${PY_HINWEIS}"
    echo "Lege ${VENV} mit ${py[*]} an ..."
    platz_machen
    "${py[@]}" -m venv "${VENV}" || fehler "venv scheiterte (unter Linux fehlt oft das Paket ${py[*]}-venv)"
    "${VENV_PY}" -m pip install -q --upgrade pip \
        && "${VENV_PY}" -m pip install -q -r "${PAKETE}" \
        || fehler "Installation scheiterte"
fi

"${VENV_PY}" -c "${PROBE}" || fehler "Pakete nicht importierbar oder die Karte rechnet nicht"

if [[ "${SYSTEM}" == MINGW* ]]; then
    "${VENV_PY}" "${ORDNER}/werkzeuge/qwen_gguf.py" llama || fehler "llama.cpp nicht eingerichtet"
    "${VENV_PY}" "${ORDNER}/werkzeuge/qwen_gguf.py" geraete \
        || fehler "Ohne Vulkan-Grafikkarte rechnet Stimmwerk unter Windows nicht selbst. Der Fernbetrieb über einen Mac oder Linux-Rechner geht weiter (integrationen/claude-code/README.md, Abschnitt Unter Windows)."
    # Ab hier bleibt die .venv auch bei einem Fehler: Nur der Download fehlt dann
    uebernehmen
    "${VENV_PY}" "${ORDNER}/werkzeuge/modelle.py" laden \
        || fehler "Modelldateien nicht geladen. Nachholen: ${VENV_PY} ${ORDNER}/werkzeuge/modelle.py laden"
    "${VENV_PY}" "${ORDNER}/werkzeuge/qwen_gguf.py" probe || fehler "Probe gescheitert, siehe oben"
    echo "Fertig. Test: ${ORDNER}/sprechen.sh --datei 'Das ist ein Test.'"
    exit 0
fi
uebernehmen
echo "Fertig. Test: echo 'Das ist ein Test.' > /tmp/test.txt && ${ORDNER}/vorlesen.sh /tmp/test.txt"
echo "Der erste Aufruf lädt die Sprachmodelle (rund 3 GB) und dauert deshalb einige Minuten."
