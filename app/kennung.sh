# kennung.sh - Namen der Mac-App an einer Stelle, gelesen von bauen.sh und signieren.sh
#
# Wird mit source eingebunden, nicht ausgeführt. Für den Port nach voicemill ist das die Stelle,
# an der Name, Bundle-ID und Ordner wechseln.
# shellcheck shell=bash
# Die Werte nutzen bauen.sh und signieren.sh; für diese Datei allein sähen sie unbenutzt aus
# shellcheck disable=SC2034

readonly NAME="Stimmwerk"
readonly KENNUNG="io.github.fidpa.stimmwerk"
readonly KERN="stimmwerk"                  # Unterordner des Kerns in Contents/Resources
readonly PY_VERSION="3.12.13"              # python-build-standalone über uv
readonly MACOS_MIN="15.0"                  # Wheels und Hülle; siehe app/README.md
# Gebaut wird außerhalb des Repos, damit die Prüfungen vor einer Release das Bundle nicht mitlesen
readonly BAU="${STIMMWERK_BAU:-${HOME}/Library/Caches/stimmwerk-bau}"
readonly BUNDLE="${BAU}/${NAME}.app"
