#!/bin/bash
# sprechen.sh - Text sofort sprechen lassen, mit Qwen3-TTS lokal (Mac mit Apple Silicon, Linux mit
# NVIDIA, Windows 11 mit Vulkan-Grafikkarte; dort nur --liefern und --datei, das Hook-Skript spielt)
#
# Usage:
#   ./sprechen.sh "Hallo, ich bin gleich fertig."   # sprechen, sofort zurück
#   echo "Text" | ./sprechen.sh                     # Text von stdin
#   ./sprechen.sh -v dozent -t 1.1 "Text"           # andere Stimme, anderes Tempo
#   ./sprechen.sh --lauter 8 "Text"                 # 8 dB lauter, etwa gegen Musik
#   ./sprechen.sh --warten "Text"                   # warten und Zeiten zeigen
#   ./sprechen.sh --liefern "Text" | <player>       # Ton als PCM nach stdout, etwa über ssh
#   ./sprechen.sh --datei "Text"                    # als MP3 ablegen, Pfad ausgeben
#   ./sprechen.sh --quelle ID --ansage "Aus X." -   # Kennung des Aufrufers mitgeben
#   ./sprechen.sh --quelle ID --vorrang "Frage"     # vor wartende Antworten anderer Quellen
#   ./sprechen.sh --quelle ID --abloesen MS "Text"  # ältere Rückfragen der Quelle beenden
#                                                   # mit --subagent auch die eines Subagenten
#   ./sprechen.sh --quelle ID --zwischen MS "Text" # Zwischensatz, entfällt, wenn er zu spät kommt
#   ./sprechen.sh --bis-ergebnis ID --transkript DATEI [--nur-erfolg] [--ergebnis-ab MS] "Frage"
#                                                   # endet, sobald die Antwort im Transkript steht
#                                                   # --kennung-aus DATEI: ID kommt erst später
#   ./sprechen.sh --fest "Teil." "Text Teil."       # fester Teil aus dem Vorrat
#   ./sprechen.sh --markiert -                      # markierter Text: sofort, auch bei Stumm; noch
#                                                   # einmal derselbe beendet ihn, ebenso --stopp
#                                                   # --markiert
#   ./sprechen.sh --stopp [--quelle ID [--sonst-aktuell]] | --status | --beenden
#   ./sprechen.sh --pause | --weiter | --pause-umschalten   # anhalten, was hier klingt und wartet
#                                                   # mit --json das Ergebnis als JSON
#   ./sprechen.sh --vorstart                        # Dienst starten, sofort zurück
#
# Der erste Aufruf startet einen Dienst, der das Modell geladen hält; nach 20 Minuten
# ohne Auftrag beendet er sich (SPRECHDIENST_LEERLAUF in Sekunden setzt eine andere Zeit).
# Für lange Texte und MP3: vorlesen.sh.
# Alle Optionen: ./sprechen.sh -h
# Einmalig vorher: ./einrichten.sh

set -uo pipefail

ORDNER="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Windows-Python versteht /c/... nicht, C:/... versteht auch Git Bash
[[ "$(uname -s)" == MINGW* ]] && ORDNER="$(cygpath -m "${ORDNER}")"
readonly ORDNER
PY="${ORDNER}/.venv/bin/python"
# Im Bundle der App (app/bauen.sh): Python liegt neben dem Kern. Erkannt nur an VERSION und am
# Pfad im Bundle, damit ein Ordner python/ neben einem Klon nie gewählt wird. Die Umgebung des
# Nutzers bleibt draußen, und Python schreibt keinen Bytecode in das signierte Bundle
if [[ ! -x "${PY}" && -f "${ORDNER}/VERSION" && "${ORDNER}" == *.app/Contents/Resources/* \
      && -x "${ORDNER}/../python/bin/python3" ]]; then
    PY="$(cd "${ORDNER}/../python/bin" && pwd)/python3"
    unset PYTHONPATH PYTHONHOME
    export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
fi
WINDOWS=0
if [[ "$(uname -s)" == MINGW* ]]; then
    WINDOWS=1
    # venv unter Windows; Umlaute zwischen Git Bash und Python; Git Bash schreibt Argumente mit /
    # sonst in Windows-Pfade um, auch im Text (Pfade hier sind schon C:/...)
    PY="${ORDNER}/.venv/Scripts/python.exe"
    export PYTHONUTF8=1 MSYS2_ARG_CONV_EXCL='*'
fi
readonly PY WINDOWS

if [[ ! -x "${PY}" || "${WINDOWS}" == 1 ]]; then
    # Ohne Umgebung, etwa auf einem Linux-Server ohne MLX: --datei holt den Ton vom Mac aus
    # SPRECHEN_ENTFERNT und legt die Datei hier ab (claude_sprechen.py datei). So bleibt der
    # Aufruf in sprechen.md auf jedem Gerät derselbe. Unter Windows immer dort: Das Hook-Skript
    # liest SPRECHEN_ENTFERNT auch aus seiner Einstellungsdatei und rechnet sonst hier
    for arg in "$@"; do
        [[ "${arg}" == "--datei" ]] || continue
        [[ -x "${PY}" ]] && exec "${PY}" "${ORDNER}/integrationen/claude-code/claude_sprechen.py" datei "$@"
        # Unter Windows (Git Bash) ist python3 oft nur der Platzhalter des Microsoft Store; py ist
        # der Starter, den Python von python.org mitbringt
        if [[ "${WINDOWS}" == 1 ]] && command -v py >/dev/null 2>&1; then
            exec py -3 "${ORDNER}/integrationen/claude-code/claude_sprechen.py" datei "$@"
        fi
        # Gewollt: exec beendet die Schleife beim ersten --datei. shellcheck 0.12 hält den Rest
        # der Schleife für erreichbar (SC2093), ältere Fassungen wie in der CI nicht
        # shellcheck disable=SC2093
        exec python3 "${ORDNER}/integrationen/claude-code/claude_sprechen.py" datei "$@"
    done
    if [[ ! -x "${PY}" ]]; then
        echo "FEHLER: Umgebung fehlt, zuerst ./einrichten.sh ausführen" >&2
        exit 1
    fi
fi
# Modelle sind öffentlich; ohne das mahnt Hugging Face bei jedem Lauf einen Token an
export HF_HUB_VERBOSITY=error
# Über ssh und aus der App fehlt Homebrew im PATH. Ein so gestarteter Dienst fände ffmpeg nicht
# und spräche mit Tempo 1; er erbt den PATH dieses Aufrufs. Auch im Bundle: Klon und App teilen
# sich den Dienst, und wer ihn startet, soll nicht bestimmen, wie er für alle klingt
[[ -d /opt/homebrew/bin && ":${PATH}:" != *":/opt/homebrew/bin:"* ]] \
    && PATH="/opt/homebrew/bin:${PATH}"
exec "${PY}" "${ORDNER}/werkzeuge/sprechdienst.py" "$@"
