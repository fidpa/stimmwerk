# Mac-App für die Menüleiste

Bau und Signatur der App, die den Sprechdienst von Stimmwerk samt eigenem Python bündelt.
Zurück zum [README von Stimmwerk](../README.md).

Die App ist eine kleine Hülle in Swift um den Kern dieses Repos. Sie bringt ein eigenes Python
(python-build-standalone) und die Pakete aus `pakete.lock` mit und ruft `sprechen.sh` aus einer
Teilkopie des Kerns in `Contents/Resources/stimmwerk/` auf. Dort liegt auch das Hook-Skript, das
Claude Code dann direkt aufruft. Hörbücher (`vorlesen.sh`, Hörfassung) gehören nicht dazu, sie
bleiben im Klon. Was Klon und App teilen (Sprechdienst, Einstellungen, Stummschalter) und was
gilt, wenn beide auf einem Mac liegen, steht unter [Klon und App](#klon-und-app).

## Klon und App

Beide nutzen denselben Sprechdienst über `~/Library/Caches/stimmwerk/sprechdienst.sock`. Es läuft
immer nur einer; wer zuerst spricht, startet ihn aus seinem Kern, und er bedient danach alle.
`sprechen.sh --status` nennt ihn im Feld `kern`. Der Dienst aus der App kennt keine Stimmen, die nur
im `stimmen/` des Klons liegen, und senkt ohne PyTorch den Atem nicht ab; `pruefen` meldet das.
Ffmpeg nutzt er wie der Klon, wenn es unter `/opt/homebrew/bin` liegt, sonst spricht er mit Tempo 1.

## Bauen

```bash
app/bauen.sh                 # Bundle unter ~/Library/Caches/stimmwerk-bau/Stimmwerk.app
app/signieren.sh             # signieren, DMG, notarisieren, stapeln
app/signieren.sh --ohne-notar
app/bauen.sh --lock          # pakete.lock neu, nach einem geänderten Pin in requirements.txt
```

Braucht einen Mac mit Apple Silicon, uv und swiftc (Xcode oder Command Line Tools). Gebaut wird
außerhalb des Repos (`STIMMWERK_BAU`), damit die Prüfungen vor einer Release das Bundle nicht
mitlesen.

| Datei | Aufgabe |
|---|---|
| `bauen.sh` | Python kopieren und ausdünnen, Pakete installieren, Kern kopieren, Bytecode, Hülle, Info.plist, Prüfung |
| `signieren.sh` | jede Mach-O-Datei signieren, dann das Bundle; DMG; Notarisierung mit Frist |
| `bundle_pruefen.py` | Mach-O-Dateien finden; prüfen, dass nichts mehr als das Mindest-macOS verlangt und jede `.py` Bytecode hat |
| `pakete.txt` | Namen der Pakete; die Versionen stehen in `../requirements.txt` |
| `pakete.lock` | alle Pakete samt Abhängigkeiten und Prüfsummen, erzeugt von `bauen.sh --lock` |
| `Info.plist` | Vorlage, `bauen.sh` setzt Name, Version und Mindest-macOS ein |
| `Quellen/Stimmwerk/` | Hülle in Swift |

## Mindest-macOS 15

MLX liefert Wheels für macOS 14, 15 und 26. Das Wheel für 26 verlangt in seinen Bibliotheken
macOS 26.2, für 14 baut MLX künftig nicht mehr, und geprüft wird auf macOS 15 und neuer. `bauen.sh`
setzt deshalb `MACOSX_DEPLOYMENT_TARGET=15.0` und installiert mit `--python-platform`, sonst nähme
uv das Wheel für das macOS des Bau-Rechners. `bundle_pruefen.py` lehnt jede Mach-O-Datei ab, die
mehr verlangt.

## Warum der Bytecode vorab entsteht

Python schreibt beim ersten Import Bytecode neben die Quellen. Im signierten Bundle bräche das die
Versiegelung, sobald die App beschreibbar liegt (Homebrew macht die Dateien beschreibbar).
`bauen.sh` kompiliert deshalb alles mit `--invalidation-mode unchecked-hash`, und `sprechen.sh`
setzt im Bundle `PYTHONDONTWRITEBYTECODE=1`.

## Signatur

Jede Mach-O-Datei einzeln mit Developer ID, Hardened Runtime und Zeitstempel, danach das Bundle,
ohne `--deep` und ohne Entitlements. Weil alle Bibliotheken danach dieselbe Team-ID tragen, braucht
es keine Ausnahme von der Library Validation. Die Identität kommt aus dem Schlüsselbund
(`SIGNATUR_ID` oder die erste „Developer ID Application“), ihr Name steht nicht im Repo.
Notarisiert wird das DMG, lokal über ein Profil im Schlüsselbund (`NOTAR_PROFIL`), in der CI über
einen Schlüssel der App-Store-Connect-API (`NOTAR_SCHLUESSEL`, `NOTAR_SCHLUESSEL_ID`,
`NOTAR_AUSSTELLER`).

### Wenn der Zeitstempel fehlt

Jede Signatur braucht einen sicheren Zeitstempel von `timestamp.apple.com`, sonst lehnt die
Notarisierung sie ab („The signature does not include a secure timestamp“). macOS nimmt nur diesen
Dienst an ([Apple](https://developer.apple.com/documentation/security/resolving-common-notarization-issues)).
Der Dienst lehnt manchmal einzelne Anfragen ab: `codesign` meldet dann „A timestamp was expected but
was not found“, am 29.11.2026 bei 8 von 141 parallel signierten Dateien.

- `signieren.sh` prüft danach jede Datei mit `codesign -dvv` auf die Zeile `Timestamp=` und
  signiert fehlende einzeln nach, bis zu dreimal mit fünf Sekunden Pause; danach bricht es ab.
- Scheitert es wiederholt, zuerst die Verbindung prüfen:
  `curl -4 -s -o /dev/null -w '%{http_code}\n' http://timestamp.apple.com/ts01` gibt `302` aus.
  Mit `-I` (Anfrage nur nach dem Kopf) antwortet der Dienst mit `401`; das ist kein Fehler. Über IPv6 ist der Dienst nach Berichten aus den Foren von Apple öfter
  unzuverlässig als über IPv4 ([Forum](https://developer.apple.com/forums/thread/704231)). Was der
  Dienst auf dem Mac tut, zeigt
  `/usr/bin/log show --last 10m --predicate 'process == "XPCTimeStampingService"'`.
- Liegt es am Netz (Firewall, Proxy), hilft ein anderes, etwa über das Handy
  ([Forum](https://developer.apple.com/forums/thread/654794)).
- Nicht `--timestamp=none`: Das Bundle lässt sich dann nicht notarisieren. Auch kein anderer Dienst
  für Zeitstempel, macOS nimmt keinen an.
- Ein abgebrochenes `codesign` hinterlässt `*.cstemp` im Bundle. `signieren.sh` verweigert dann
  und verlangt einen neuen Bau mit `bauen.sh`.
