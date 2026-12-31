# Sicherheit

## Schwachstelle melden

Bitte kein öffentliches Issue. Stattdessen
[hier vertraulich melden](https://github.com/fidpa/stimmwerk/security/advisories/new), auf Deutsch
oder Englisch; dafür braucht es ein GitHub-Konto. Hilfreich sind Beschreibung, Schritte zum
Nachstellen, die vermutete Wirkung und, falls vorhanden, ein Vorschlag zur Behebung.

Eine erste Antwort kommt innerhalb von 72 Stunden, ein Stand innerhalb von 7 Tagen. Wie schnell
die Behebung folgt, hängt von der Schwere ab. Ist sie veröffentlicht, erscheint die Schwachstelle
als [Security Advisory](https://github.com/fidpa/stimmwerk/security/advisories), auf Wunsch mit
deinem Namen.

Dazu gehören die Skripte, der Sprechdienst, die Webseite, die Hooks und die Mac-App. Schwachstellen
in Claude Code, MLX, ffmpeg oder den Sprachmodellen bitte dort melden; hierher gehören sie, wenn
Stimmwerk sie erst ausnutzbar macht.

## Unterstützte Versionen

Behoben wird nur in der jeweils neuesten
[Release](https://github.com/fidpa/stimmwerk/releases). Ältere Versionen bekommen keine
Korrekturen.

## Sicherheitsmodell

Stimmwerk läuft unter deinem Benutzerkonto und schützt vor anderen Webseiten und, mit den unten
genannten Lücken, vor anderen Konten auf demselben Rechner. Gegen Programme, die unter deinem
eigenen Konto laufen, schützt es nicht: Sie könnten dieselben Dateien auch direkt lesen.

### Was Verbindungen annimmt

| Teil | Wo | Wer herankommt |
|---|---|---|
| Sprechdienst unter macOS und Linux | Unix-Socket `sprechdienst.sock` in `~/Library/Caches/stimmwerk/`, unter Linux in `~/.cache/stimmwerk/` | nur dein Benutzerkonto, über die Rechte der Socket-Datei |
| Sprechdienst unter Windows | 127.0.0.1 an einem freien Port | wer das Token aus `%USERPROFILE%\.cache\stimmwerk\sprechdienst.adresse` kennt; es ist bei jedem Start ein neues |
| Webseite (`webseite.sh`, nur wenn du sie startest) | `http://127.0.0.1:8095/` | jedes Programm auf diesem Rechner, auch unter einem anderen Konto; eine Anmeldung gibt es nicht |

Kein Teil von Stimmwerk lauscht im Netzwerk. Der Fernbetrieb im Gesprächsmodus läuft über das ssh
des Systems mit deiner Konfiguration und deinen Schlüsseln.

**Die Webseite** ist auch für fremde Seiten erreichbar: Was du im Browser geöffnet hast, kann
Anfragen an 127.0.0.1 schicken. Deshalb prüft der Server jede Anfrage:

- Der Kopf `Host` muss genau `127.0.0.1:<port>` lauten. Das wehrt DNS-Rebinding ab, bei dem ein
  fremder Name auf den eigenen Rechner zeigt. `localhost` leitet er dorthin um.
- Alles außer der Seite selbst verlangt `Sec-Fetch-Site: same-origin`, auch beim Lesen. Fehlt der
  Kopf, lehnt er ab.
- Was etwas ändert, braucht dazu den eigenen `Origin` und `application/json`.
- Eine Content-Security-Policy lässt nur das eigene Skript zu und verbietet das Einbetten in
  andere Seiten. Eingegebene Texte zeigt die Seite nur als Text, nie als HTML.

Programme außerhalb des Browsers setzen diese Köpfe selbst. Auf einem Rechner mit mehreren Konten
kann deshalb ein anderes Konto Texte und Ton abrufen, die Namen deiner Stimmen lesen, selbst
vertonen und Vertonungen löschen, solange die Seite läuft. Nach `--einrichten` läuft sie, solange
du angemeldet bist. Läuft sie nicht, kann ein anderes Konto den Port selbst belegen und dir dort
eine nachgebaute Seite zeigen. Wer den Rechner mit Menschen teilt, denen er nicht vertraut,
startet die Webseite nur bei Bedarf und beendet sie danach.

### Was auf der Platte liegt

| Inhalt | Ort | Rechte | Wie lange |
|---|---|---|---|
| Verlauf: die Antworten von Claude im Gesprächsmodus, bis 32.000 Zeichen je Antwort im Wortlaut | `~/.cache/stimmwerk/verlauf/` | Ordner 700, Dateien 600 | 7 Tage, früher mit `claude_sprechen.py verlauf --loeschen`; aufgeräumt wird beim nächsten Eintrag |
| Vertonungen der Webseite, Text und Ton | `~/.cache/stimmwerk/vertonungen/` | Ordner 700, Dateien 600 | 30 Tage, früher auf der Seite; aufgeräumt wird, solange der Server läuft, und bei jedem Start |
| der zuletzt gesprochene Ton | `~/.cache/stimmwerk/letzte.pcm` | Datei 600 | bis zur nächsten gesprochenen Antwort |
| Audiodateien aus `--datei` und `/sprechen datei` | `~/Library/Caches/stimmwerk/dateien/`, unter Linux `~/.cache/stimmwerk/dateien/` | Ordner 700 | 7 Tage; aufgeräumt wird bei der nächsten Datei |
| Protokolle von Sprechdienst und Webseite; Meldungen des Sprechdienstes können den Anfang eines Satzes enthalten (nicht bei markiertem Text), und wer ihn beendet, steht dort mit Name und PID samt übergeordneten Prozessen | `~/Library/Logs/stimmwerk/`, unter Linux und Windows `~/.local/state/stimmwerk/` | Vorgabe des Systems | der Sprechdienst behält höchstens vier Dateien zu 2 MB, die Webseite leert ihre ab 1 MB beim Start |
| Mitschnitte eines hängenden Sprechdienstes: Stapel aller Threads mit Pfaden und geladenen Bibliotheken, ohne die gesprochenen Texte | `haenger-<Zeit>-<PID>.txt` neben den Protokollen | Vorgabe des Systems | die letzten drei |
| Übergabe an den Nachfolger eines hängenden Sprechdienstes: die Texte der wartenden Aufträge im Wortlaut | `sprechdienst.uebergabe` neben dem Socket | Datei 600 | bis zum nächsten Start des Dienstes, meist wenige Sekunden; älter als zwei Minuten verfällt sie dort ungesprochen |
| Zustand des Gesprächsmodus: Modus je Sitzung, stumme und Solo-Projekte mit Namen, Protokoll `wiedergabe.log` ohne die gesprochenen Texte | `~/.cache/stimmwerk/`, unter Linux zum Teil `$XDG_RUNTIME_DIR/stimmwerk/` | Vorgabe des Systems | `wiedergabe.log` höchstens vier Dateien zu 2 MB |
| Kopfhörer, die du mit `kopfhoerer geraet-an` bestätigt hast: ihre Kennung, bei Bluetooth mit der Adresse des Geräts; ins Protokoll kommt sie nicht | `~/.cache/stimmwerk/kopfhoerer-geraete` | Datei 600 | bis `kopfhoerer geraet-aus` |
| eigene Stimmen: Aufnahme und gesprochener Text | `~/.config/stimmwerk/stimmen/` | wie von dir angelegt | bis du sie löschst |

„Vorgabe des Systems“ heißt meist: Andere Konten dürfen die Datei lesen, sofern sie in dein
Benutzerverzeichnis hineinkommen. Unter macOS ist `~/Library` für sie gesperrt, `~/.cache` und
`~/.config` in der Regel nicht. Wer den Rechner teilt, sperrt beide Ordner von Stimmwerk einmal;
die Rechte bleiben danach so:

```bash
chmod 700 ~/.cache/stimmwerk ~/.config/stimmwerk
```

Die Rechte 600 und 700 gelten unter macOS und Linux. Unter Windows gelten die Rechte des
Benutzerordners.

### Was ins Netz geht

Texte, Ton und Stimmen gehen an keinen fremden Dienst, und es gibt keine Telemetrie. Zwischen
deinen eigenen Geräten überträgt sie der Fernbetrieb über ssh; der Verlauf liegt dann auch auf dem
Gerät, das rechnet. Ins Netz geht Stimmwerk für:

- **Pakete und Modelle bei der Einrichtung.** Die Python-Pakete kommen in festen Versionen von
  PyPI, ohne Prüfsummen. Die Modelle kommen von Hugging Face, unter Windows dazu llama.cpp von
  GitHub.
  - Das Sprachmodell lädt Stimmwerk unter macOS und Linux im aktuellen Stand und ohne eigene
    Prüfsumme. Damit verlässt es sich auf Hugging Face und das Konto, das es dort veröffentlicht.
    Unter Windows ist es auf einen festen Stand festgelegt.
  - Die Gewichte der Atemerkennung nimmt Stimmwerk nur mit der hinterlegten SHA-256-Prüfsumme an.
    Sie sind eine Pickle-Datei, ein Format, das beim Laden Code ausführen könnte;
    `werkzeuge/atem.py` liest daraus nur Tensoren und weist alles andere ab.
  - llama.cpp ist auf SHA-256-Prüfsummen festgelegt.
- **Die Frage nach einem neueren Stand der Modelle** unter macOS und Linux, bei jedem Laden des
  Sprachmodells, also beim Start des Sprechdienstes und bei jeder Vertonung. Hugging Face sieht
  dabei deine IP-Adresse und den Namen des Modells, keine Texte. Gibt es einen neueren Stand, lädt
  Stimmwerk ihn. Mit `HF_HUB_OFFLINE=1` in der Umgebung unterbleibt beides; ohne Netz nimmt
  Stimmwerk von selbst, was da ist.
- **Die Suche nach Updates in der Mac-App,** nur auf Klick, bei der GitHub-API. Die App
  installiert nichts selbst. Das DMG ist signiert und von Apple notarisiert, die Prüfsumme liegt
  als `.sha256` an der Release.

### Gesprächsmodus

- **Hooks:** `eintragen` zeigt zuerst nur, was sich in `~/.claude/settings.json` ändern würde, und
  schreibt erst mit `--anwenden`. Mit dem Prüfwert aus der Vorschau schreibt es nur, wenn die Datei
  seitdem gleich geblieben ist, ohne Prüfwert nur, wenn sie sich während des Aufrufs nicht ändert.
  Danach startet Claude Code das Hook-Skript in jeder Sitzung. Wer in den Ordner von Stimmwerk
  schreiben darf, bestimmt also, was dort läuft.
- **Zugangsdaten:** Sieht eine Sprechmarke nach einem Schlüssel oder Passwort aus, spricht der
  Hook stattdessen einen festen Satz und nimmt die Antwort nicht in den Verlauf auf. Ebenso prüft
  er Zwischensätze und was er bei Rückfragen und Freigaben ansagt. Er erkennt nur verbreitete
  Formen, und den geschriebenen Teil einer Antwort prüft er nicht. Steht ein Schlüssel allein im
  geschriebenen Teil, liegt er mit der Antwort bis zu 7 Tage im Verlauf. Beim Vorlesen der
  ganzen Antwort lässt der Hook verdächtige Absätze aus.
- **Mithören:** Claude spricht laut. Wer im Raum ist, hört Projektnamen und Inhalte mit.
  `/sprechen stumm` schaltet den Ton ab.

### Markierter Text aus anderen Programmen

Der Dienst „Mit Stimmwerk vorlesen“ der Mac-App bekommt den Text nur, wenn du ihn wählst; die App liest
weder die Zwischenablage noch andere Programme mit. Der Text kommt nicht in den Verlauf, sein Ton nicht nach
`letzte.pcm`, und Meldungen des Sprechdienstes nennen nur seine Länge. Einzige Ausnahme ist die Übergabe an
den Nachfolger eines hängenden Dienstes (Tabelle oben). Auf Zugangsdaten prüft Stimmwerk ihn nicht: Was du
markierst, liest es laut vor, auch bei stumm geschaltetem Gerät.

### Erhöhte Rechte

Stimmwerk läuft ohne Administratorrechte und richtet keine ein, weder in `sudoers` noch als
Hilfsdienst. Die einzige Ausnahme ist „Core Audio neu starten …“ in der Mac-App: Der Eintrag
erscheint nur, wenn der Tondienst von macOS hängt, und wirkt nur auf Klick. Das Passwort fragt macOS
ab, Stimmwerk sieht und speichert es nicht. Mit den Rechten läuft ein fester Befehl ohne eingesetzte
Werte, der nur den Prozess `coreaudiod` beendet (`app/Quellen/Stimmwerk/CoreAudio.swift`).

## Wovor Stimmwerk nicht schützt

- **Präparierte Dokumente.** PDFs liest PyMuPDF, bei Scans dazu Tesseract, Word- und E-Book-Dateien
  liest pandoc, alle mit deinen Rechten und ohne Sandbox. Dateien aus unsicherer Quelle gehören
  nicht hinein. PyMuPDF kommt in der Version aus `requirements.txt`; Tesseract, pandoc
  und ffmpeg aktualisierst du selbst, etwa mit Homebrew oder apt.
- **Sicherungen.** Time Machine nimmt den Verlauf, den zuletzt gesprochenen Ton und eigene Stimmen mit, solange du die Ordner
  nicht ausschließt. Nur die Vertonungen der Webseite nimmt Stimmwerk selbst aus.
- **Missbrauch einer Stimme.** Eine kurze Aufnahme genügt für einen Klon, und Stimmwerk prüft
  nicht, ob die Person zugestimmt hat. Klone nur Stimmen, für die du die Erlaubnis hast, und lege
  sie in den privaten Ordner statt nach `stimmen/`, sonst landet sie beim nächsten Push in deinem Fork.
