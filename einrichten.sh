#!/bin/bash
# einrichten.sh - Python-Umgebung .venv für vorlesen.sh und den Sprechdienst anlegen (einmalig)
#
# Aufruf: ./einrichten.sh (ohne Argumente)
# Exit:   0 fertig, 1 Fehler (Meldung auf stderr), 2 falscher Aufruf
#
# Braucht: einen Mac mit Apple Silicon oder Linux x86_64 mit NVIDIA-Karte (Treiber ab 580,
# Rechenfähigkeit ab 7.5), Python 3.10 bis 3.12 (oder uv), ffmpeg; unter Linux dazu PortAudio
# (libportaudio2). Die .venv belegt auf dem Mac rund 1,5 GB. Die Sprachmodelle (rund 3 GB) lädt
# erst der erste Aufruf von vorlesen.sh oder sprechen.sh.

set -uo pipefail

ORDNER="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
readonly ORDNER
readonly VENV="${ORDNER}/.venv"
readonly TORCH_CPU="https://download.pytorch.org/whl/cpu"
readonly TREIBER_MIN=580
readonly RECHEN_MIN=75  # Rechenfähigkeit 7.5 mal 10, Untergrenze von MLX über CUDA
readonly FREI_MIN=6000  # MiB auf der Karte, gemessen 7,2 GB in der Spitze (Hörbuch, 30.11.2026)
readonly GLIBC_MIN=235  # glibc 2.35 mal 100: Die Pakete mlx und mlx-cuda-13 sind manylinux_2_35

ANGELEGT=0
# Eine halbe .venv hielten sprechen.sh und das Hook-Skript für gültig; deshalb weg damit
fehler() {
    echo "FEHLER: $*" >&2
    [[ "${ANGELEGT}" == 1 ]] && rm -rf "${VENV}"
    exit 1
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

SYSTEM="$(uname -s)/$(uname -m)"
case "${SYSTEM}" in
    Darwin/arm64)
        PAKETE="${ORDNER}/requirements.txt"
        INDEX=()
        PROBE='import mlx_audio, torch, librosa, soundfile, fitz'
        command -v ffmpeg >/dev/null 2>&1 || fehler "ffmpeg fehlt: brew install ffmpeg"
        command -v pandoc >/dev/null 2>&1 || echo "Hinweis: pandoc fehlt (brew install pandoc), nur nötig für .md, .docx, .odt, .epub" >&2
        PY_HINWEIS="brew install python@3.12 (oder uv: brew install uv)"
        ;;
    Linux/x86_64)
        linux_pruefen
        PAKETE="${ORDNER}/requirements-linux.txt"
        INDEX=(--extra-index-url "${TORCH_CPU}")
        # Rechnet einmal wirklich auf der Karte: import mlx_audio allein lädt mlx noch nicht
        PROBE='import mlx.core as mx, mlx_audio, torch, librosa, soundfile, fitz, sounddevice; mx.eval(mx.ones(4).sum())'
        PY_HINWEIS="sudo apt install python3.12 python3.12-venv (Fedora: sudo dnf install python3.12), oder uv"
        ;;
    *)
        fehler "Nicht unterstützt (${SYSTEM}): Stimmwerk rechnet auf einem Mac mit Apple Silicon oder unter Linux x86_64 mit NVIDIA-Karte."
        ;;
esac

if command -v uv >/dev/null 2>&1; then
    echo "Lege ${VENV} mit uv an ..."
    uv venv -q --python 3.12 "${VENV}" || fehler "uv venv scheiterte"
    ANGELEGT=1
    # uv nimmt jedes Paket sonst nur aus dem ersten Index, der es führt; der CPU-Index von
    # PyTorch führt auch requests, numpy und andere in älteren Fassungen
    uv pip install -q --python "${VENV}/bin/python" ${INDEX[@]+"${INDEX[@]}"} \
        ${INDEX[@]+--index-strategy unsafe-best-match} -r "${PAKETE}" || fehler "Installation scheiterte"
else
    py=""
    for kandidat in python3.12 python3.11 python3.10; do
        command -v "${kandidat}" >/dev/null 2>&1 && { py="${kandidat}"; break; }
    done
    [[ -n "${py}" ]] || fehler "Python 3.10 bis 3.12 fehlt: ${PY_HINWEIS}"
    echo "Lege ${VENV} mit ${py} an ..."
    "${py}" -m venv "${VENV}" || fehler "venv scheiterte (unter Linux fehlt oft das Paket ${py}-venv)"
    ANGELEGT=1
    "${VENV}/bin/pip" install -q --upgrade pip \
        && "${VENV}/bin/pip" install -q ${INDEX[@]+"${INDEX[@]}"} -r "${PAKETE}" \
        || fehler "Installation scheiterte"
fi

"${VENV}/bin/python" -c "${PROBE}" || fehler "Pakete nicht importierbar oder die Karte rechnet nicht"
echo "Fertig. Test: echo 'Das ist ein Test.' > /tmp/test.txt && ${ORDNER}/vorlesen.sh /tmp/test.txt"
echo "Der erste Aufruf lädt die Sprachmodelle (rund 3 GB) und dauert deshalb einige Minuten."
