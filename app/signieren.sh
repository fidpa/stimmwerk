#!/bin/bash
# signieren.sh - Stimmwerk.app signieren, als DMG verpacken, notarisieren und stapeln
#
# Usage:
#   app/signieren.sh [--ohne-notar]
#
# Nimmt das Bundle, das app/bauen.sh unter $STIMMWERK_BAU gebaut hat, und legt daneben
# Stimmwerk-<VERSION>.dmg und .dmg.sha256 ab; VERSION ist die Datei im Kern des Bundles, bei
# einem Entwicklungsbau also etwa 0.19.1-dirty statt 0.20.0.
#
# Signiert wird erst jede Mach-O-Datei einzeln (app/bundle_pruefen.py macho; keine davon enthält
# eine andere, die Reihenfolge untereinander ist deshalb gleich), danach das Bundle. Hardened
# Runtime und Zeitstempel, ohne --deep und ohne Entitlements: Jede Bibliothek trägt danach
# dieselbe Team-ID, eine Ausnahme von der Library Validation ist nicht nötig. Notarisiert wird einmal, das DMG, und ohne --wait: Einreichungen hängen bei Apple
# manchmal Stunden, die Abfrage hat deshalb eine Frist.
#
# Identität: SIGNATUR_ID (SHA-1 aus dem Schlüsselbund), sonst die erste Identität
# "Developer ID Application". Der Name der Identität steht nirgends im Repo.
# Notarisierung, je nach Umgebung:
#   NOTAR_SCHLUESSEL (Pfad zur .p8), NOTAR_SCHLUESSEL_ID, NOTAR_AUSSTELLER  (CI, App-Store-Connect-API)
#   sonst NOTAR_PROFIL im Schlüsselbund (Standard: stimmwerk-notar)        (lokal)
# NOTAR_FRIST: Sekunden, die auf das Ergebnis gewartet wird (Standard 5400).
#
# Exit-Codes: 0 fertig, 1 Fehler (Meldung auf stderr), 2 falscher Aufruf.

set -uo pipefail

APP_ORDNER="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)" || exit 1
readonly APP_ORDNER
# shellcheck source=app/kennung.sh
source "${APP_ORDNER}/kennung.sh" || exit 1
readonly FRIST="${NOTAR_FRIST:-5400}"

fehler() { echo "FEHLER: $*" >&2; exit 1; }
schritt() { echo "== $*" >&2; }

# Liste, Protokoll und Staging-Ordner räumt der Trap auch nach einem Abbruch weg
LISTE=""
STAGING=""
ROH=""
aufraeumen() {
    [[ -n "${LISTE}" ]] && rm -f "${LISTE}" "${LISTE}.alle" "${LISTE}.log"
    [[ -n "${STAGING}" ]] && rm -rf "${STAGING}"
    [[ -n "${ROH}" ]] && rm -f "${ROH}"
    return 0
}
trap aufraeumen EXIT

NOTAR=1
case "${1:-}" in
    "") ;;
    --ohne-notar) NOTAR="" ;;
    *) echo "FEHLER: Unbekannte Option: $1" >&2; exit 2 ;;
esac
[[ -d "${BUNDLE}" ]] || fehler "Bundle fehlt, zuerst app/bauen.sh: ${BUNDLE}"

# Erst ganz lesen, dann auswerten: awk mit exit beendete die Pipe sonst vor security
IDENTITAETEN="$(security find-identity -v -p codesigning)" || IDENTITAETEN=""
ID="${SIGNATUR_ID:-}"
if [[ -z "${ID}" ]]; then
    ID="$(awk '/"Developer ID Application/ {print $2; exit}' <<< "${IDENTITAETEN}")"
fi
[[ -n "${ID}" ]] || fehler "Keine Identität Developer ID Application im Schlüsselbund"
# Team-ID aus dem Namen der Identität ("… (TEAMID)"), für die Prüfung jeder Datei unten
TEAM="$(awk -v id="${ID}" '$2 == id' <<< "${IDENTITAETEN}" | sed -nE 's/.*\(([A-Z0-9]{10})\)"$/\1/p')"
[[ -n "${TEAM}" ]] || fehler "Team-ID der Identität ${ID} nicht lesbar"

VERSION="$(cat "${BUNDLE}/Contents/Resources/${KERN}/VERSION")" \
    || fehler "VERSION fehlt im Kern des Bundles"
readonly DMG="${BAU}/${NAME}-${VERSION#v}.dmg"
readonly HAUPT="${BUNDLE}/Contents/MacOS/${NAME}"

schritt "Mach-O-Dateien signieren"
LISTE="$(mktemp)" || fehler "mktemp scheiterte"
python3 -I "${APP_ORDNER}/bundle_pruefen.py" macho "${BUNDLE}" > "${LISTE}.alle" \
    || fehler "Mach-O-Dateien nicht ermittelbar"
# Die Hülle signiert codesign mit dem Bundle; grep endet mit 1, wenn nichts übrig bleibt
grep -vxF "${HAUPT}" "${LISTE}.alle" > "${LISTE}"
rm -f "${LISTE}.alle"
[[ -s "${LISTE}" ]] || fehler "Keine Mach-O-Dateien gefunden"
# Ein abgebrochenes codesign hinterlässt DATEI.cstemp; das Bundle ist dann nicht mehr sauber
if grep -q '\.cstemp$' "${LISTE}"; then
    fehler "Reste eines abgebrochenen Signierens im Bundle (*.cstemp), zuerst app/bauen.sh"
fi
echo "$(wc -l < "${LISTE}" | tr -d ' ') Dateien" >&2
# In Gruppen zu 20, sechs gleichzeitig; die Pfade enthalten keine Zeilenumbrüche. Der Dienst
# für Zeitstempel lehnt dabei manchmal einzelne Anfragen ab ("A timestamp was expected but was
# not found", 8 von 141 am 29.11.2026); das holt die Schleife danach einzeln nach
tr '\n' '\0' < "${LISTE}" | xargs -0 -n 20 -P 6 \
    codesign --force --options runtime --timestamp --sign "${ID}" 2> "${LISTE}.log"
# Fertig ist eine Datei erst mit Zeitstempel, eigener Team-ID und Hardened Runtime; eine Datei,
# die fremd signiert blieb, scheiterte sonst erst beim Laden an der Library Validation. Die
# Ausgabe wird erst ganz gelesen, dann geprüft: "codesign | grep -q" scheitert unter pipefail,
# weil grep beim ersten Treffer endet und codesign dann an der geschlossenen Pipe stirbt (Exit 141)
signatur_ok() {
    local info
    info="$(codesign -dvv "$1" 2>&1)" || return 1
    [[ "${info}" == *$'\n'Timestamp=* && "${info}" == *$'\n'TeamIdentifier="${TEAM}"* \
       && "${info}" == *"(runtime)"* ]]
}
offen=0
while read -r datei; do
    signatur_ok "${datei}" && continue
    for versuch in 1 2 3; do
        codesign --force --options runtime --timestamp --sign "${ID}" "${datei}" 2>> "${LISTE}.log" \
            && signatur_ok "${datei}" && break
        echo "Signatur unvollständig, Versuch ${versuch}: ${datei}" >&2
        sleep 5
    done
    signatur_ok "${datei}" || offen=$(( offen + 1 ))
done < "${LISTE}"
(( offen == 0 )) || { cat "${LISTE}.log" >&2; fehler "${offen} Dateien ohne gültige Signatur"; }

schritt "Bundle signieren"
codesign --force --options runtime --timestamp --sign "${ID}" "${BUNDLE}" \
    || fehler "Bundle nicht signierbar"
codesign --verify --deep --strict --verbose=1 "${BUNDLE}" || fehler "Signatur des Bundles ungültig"

schritt "DMG"
STAGING="$(mktemp -d "${BAU}/dmg.XXXXXX")" || fehler "mktemp scheiterte"
ditto "${BUNDLE}" "${STAGING}/${NAME}.app" && ln -s /Applications "${STAGING}/Applications" \
    || fehler "Inhalt des DMG nicht vorbereitbar"
rm -f "${DMG}"
# Erst roh, dann nach lzma (ULMO): hdiutil create mit -srcfolder nahm trotz -format ULMO lzfse
# und ergab 221 MB statt 105 MB (gemessen am 29.11.2026, macOS 27.2)
ROH="${DMG}.roh.dmg"
hdiutil create -quiet -volname "${NAME}" -srcfolder "${STAGING}" -format UDRO -ov "${ROH}" \
    && hdiutil convert -quiet "${ROH}" -format ULMO -ov -o "${DMG}" \
    || fehler "DMG nicht erzeugbar"
codesign --force --timestamp --sign "${ID}" "${DMG}" || fehler "DMG nicht signierbar"

if [[ -n "${NOTAR}" ]]; then
    if [[ -n "${NOTAR_SCHLUESSEL:-}" ]]; then
        [[ -n "${NOTAR_SCHLUESSEL_ID:-}" && -n "${NOTAR_AUSSTELLER:-}" ]] \
            || fehler "NOTAR_SCHLUESSEL braucht NOTAR_SCHLUESSEL_ID und NOTAR_AUSSTELLER"
        ZUGANG=(--key "${NOTAR_SCHLUESSEL}" --key-id "${NOTAR_SCHLUESSEL_ID}"
                --issuer "${NOTAR_AUSSTELLER}")
    else
        ZUGANG=(--keychain-profile "${NOTAR_PROFIL:-stimmwerk-notar}")
    fi
    schritt "Notarisieren"
    antwort="$(xcrun notarytool submit "${DMG}" "${ZUGANG[@]}" --no-wait --output-format json)" \
        || fehler "Einreichen scheiterte"
    EINREICHUNG="$(plutil -extract id raw - <<< "${antwort}")" \
        || fehler "Keine Einreichungs-ID in der Antwort von notarytool"
    echo "Einreichung ${EINREICHUNG}" >&2
    ende=$(( SECONDS + FRIST ))
    while :; do
        status="$(xcrun notarytool info "${EINREICHUNG}" "${ZUGANG[@]}" --output-format json \
                  | plutil -extract status raw -)" || status="unbekannt"
        case "${status}" in
            Accepted) break ;;
            Invalid|Rejected)
                xcrun notarytool log "${EINREICHUNG}" "${ZUGANG[@]}" >&2
                fehler "Notarisierung: ${status}" ;;
        esac
        (( SECONDS < ende )) || fehler "Notarisierung nach ${FRIST} s noch ${status} (${EINREICHUNG})"
        sleep 30
    done
    xcrun stapler staple -q "${DMG}" && xcrun stapler validate -q "${DMG}" \
        || fehler "Stapeln scheiterte"
    spctl -a -t open --context context:primary-signature -v "${DMG}" \
        || fehler "Gatekeeper lehnt das DMG ab"
fi

shasum -a 256 "${DMG}" | sed "s|  .*/|  |" > "${DMG}.sha256" || fehler "Prüfsumme scheiterte"
echo "Fertig: ${DMG} ($(du -h "${DMG}" | cut -f1))" >&2
