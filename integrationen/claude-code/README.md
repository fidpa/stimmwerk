# Gesprächsmodus für Claude Code

Mit `/sprechen` liest Claude Code jede Antwort in einer kurzen, für das Ohr geschriebenen
Fassung vor, lokal mit den Stimmen dieses Repos und ohne Cloud. Die geschriebene Antwort mit
Tabellen, Code und Pfaden bleibt im Fenster stehen. Eine neue Eingabe lässt die laufende Antwort
zu Ende sprechen; „Psst“ als einzige Eingabe bricht sie ab.

## So arbeiten die Teile zusammen

| Teil | Datei | Aufgabe |
|---|---|---|
| Sprechdienst | `sprechen.sh`, `werkzeuge/sprechdienst.py` | hält das Modell geladen, spricht Satz für Satz, Stopp je Sitzung |
| Hook-Skript | `claude_sprechen.py` | Stop: Sprechmarke aus der Antwort an `sprechen.sh`, auf Wunsch über ssh und an das zuletzt benutzte Gerät; UserPromptSubmit: `--stopp` bei einem Stoppwort; StopFailure: Ansage, wenn ein Fehler der API den Zug abbricht; SessionStart (optional): Modus von Anfang an; PreToolUse, PermissionRequest und Notification (optional): Ansage, wenn Claude fragt oder auf eine Freigabe wartet; MessageDisplay (optional): Sprechmarke in Apps wie T3 Code als Zitatzeile zeigen und einen Zwischensatz vor längerer Arbeit sprechen; Stop und die Ansagen schreiben jede Sprechmarke in den Verlauf, Stop dazu die ganze Antwort; `nochmal --ganz`: die ganze Antwort zum Hören aufbereitet |
| Einrichtung | `hook_einrichtung.py` | `eintragen`, `austragen`, `einstellen` und `pruefen`; aufgerufen werden alle vier über `claude_sprechen.py`, das die Datei daneben braucht |
| Command | `sprechen.md` | `/sprechen` schaltet den Modus ein, `/sprechen datei` auf Audiodateien in der Antwort um, `/sprechen aus` wieder aus; `/sprechen ganz` lässt Claude die letzte Antwort einmal ausführlich sprechen |

Im Gesprächsmodus schreibt Claude ans Ende jeder Antwort einen HTML-Kommentar
`<!-- sprechen: … -->`. Nur dieser Text wird gesprochen. Ohne `/sprechen` gibt es keine Marke,
und die Hooks tun nichts. Die Regeln für die gesprochene Fassung (Länge, Satzbau, Zahlen
ausschreiben) stehen in `sprechen.md`.

## Voraussetzungen

- Mac mit Apple Silicon, Linux mit NVIDIA-Karte oder Windows 11 mit Vulkan-Karte (experimentell),
  wie für den Rest des Repos (ohne passende Karte: Fernbetrieb, unten; Windows: „Unter Windows“)
- `./einrichten.sh` einmal ausgeführt
- Claude Code mit Hooks (Stop-Hooks bekommen den Antworttext im Feld `last_assistant_message`);
  für `--anzeige` ab Version 2.1.152 (Hook MessageDisplay)

## Einrichten

**1. Dienst prüfen**, im Repo-Ordner:

```bash
./sprechen.sh --warten -v kollege -t 1.0 --lauter 8 "Der Sprechdienst funktioniert."
```

Der erste Aufruf lädt das Modell und braucht deshalb länger. Vorab, mit Fortschritt:
`.venv/bin/python werkzeuge/modelle.py laden` (rund 3 GB; `pruefen` statt `laden` zeigt, ob alles
da ist, ohne das Netz zu fragen). Bricht man ab, lädt der nächste Aufruf die angefangene Datei
neu; Hugging Face setzt eine Datei nicht fort.

**2. Hooks eintragen und Command verlinken, mit einem Befehl**, im Repo-Ordner:

```bash
.venv/bin/python integrationen/claude-code/claude_sprechen.py eintragen
```

Der Befehl zeigt, was er in `~/.claude/settings.json` eintragen und wohin er `sprechen.md`
verlinken würde (unter Windows kopieren, siehe „Unter Windows“), und nennt einen Prüfwert.
Ändern tut er nichts. Geschrieben wird erst mit `--anwenden <Prüfwert>` und denselben Optionen,
und nur, wenn Datei und Link noch so sind wie beim Zeigen; Claude Code schreibt die Datei
zwischendurch selbst. Das prüft der Befehl direkt vor dem Schreiben noch einmal, auch ohne
Prüfwert, und bricht bei einer Abweichung ab. Vor dem Schreiben legt er eine
Sicherung `settings.json.stimmwerk-<Datum>-<Uhrzeit>` daneben (Rechte 600, die letzten fünf
bleiben). Ist `settings.json` ein Symlink, etwa aus einem Repo mit Dotfiles, schreibt er dessen
Ziel, und der Link bleibt. Laufende Sitzungen übernehmen geänderte Hooks meist sofort
([Hook-Doku](https://code.claude.com/docs/en/hooks.md)), sonst eine neue starten.

| Option | Wirkung |
|---|---|
| `--immer-an` | zusätzlich der SessionStart-Hook (siehe „Optional: immer an“ unten) |
| `--ansage-warten` | zusätzlich die Hooks PreToolUse, PermissionRequest und Notification (siehe „Optional: Ansage, wenn Claude wartet“) |
| `--anzeige` | zusätzlich der Hook MessageDisplay (siehe „Sprechmarke in Apps zeigen“ und „Zwischensatz“) |
| `--umstellen` | Einträge einer anderen Installation (ein zweiter Klon, die Mac-App) auf diese umstellen; ohne die Option meldet der Befehl sie als Konflikt und ändert nichts |
| `--anwenden [PRÜFWERT]` | schreiben; ohne Prüfwert mit dem Stand beim Aufruf |
| `--json` | Ergebnis als JSON, für die Mac-App |

Eingetragen werden das Python und das Skript dieser Installation, mit einem Schutz davor: Fehlt
eines von beiden, etwa nach dem Löschen oder Verschieben des Ordners, endet der Hook still, statt
bei jeder Eingabe einen Fehler zu melden. Eigene Einträge ohne diesen Schutz, etwa von Hand
eingetragen, bekommen ihn nachträglich; der Befehl dahinter bleibt, wie er ist. Steht dort `python3`
ohne Pfad, sucht der Schutz es im Suchpfad. Ein falscher Unterbefehl, etwa `Stop` statt `stop`, wird
berichtigt; ruft der Eintrag noch etwas anderes auf, meldet `eintragen` ihn als Konflikt. Andere Hooks
und Felder wie `async` bleiben, wie sie sind. `--umstellen` ersetzt in einem fremden Eintrag Python
und Skript und berichtigt ebenso den Unterbefehl; ein Präfix wie `SPRECHEN_GERAETE='hier macbook'`,
ein `env` oder `cd x &&` davor bleiben. Stehen zwei Einträge für dasselbe Ereignis da, bleibt einer,
sonst spräche jede Antwort doppelt.
`austragen` (ebenfalls erst mit `--anwenden`) nimmt die Einträge und den Link dieser Installation
wieder heraus. Einen Eintrag, der außer diesem Skript noch etwas aufruft
(`afplay x && … stop`), entfernt keiner der beiden Befehle; sie melden ihn als Konflikt.

Von Hand geht es so, in `~/.claude/settings.json` unter `hooks`; bestehende Einträge bleiben.
`<REPO>` durch den absoluten Pfad dieses Repos ersetzen:

```json
"hooks": {
  "Stop": [{"hooks": [{"type": "command", "async": true,
    "command": "<REPO>/.venv/bin/python <REPO>/integrationen/claude-code/claude_sprechen.py stop"}]}],
  "UserPromptSubmit": [{"hooks": [{"type": "command", "timeout": 10,
    "command": "<REPO>/.venv/bin/python <REPO>/integrationen/claude-code/claude_sprechen.py prompt"}]}],
  "StopFailure": [{"hooks": [{"type": "command", "async": true,
    "command": "<REPO>/.venv/bin/python <REPO>/integrationen/claude-code/claude_sprechen.py abbruch"}]}]
}
```

Mit `--anzeige` kommt `"MessageDisplay": [{"hooks": [{"type": "command", "timeout": 2,
"command": "… claude_sprechen.py anzeige"}]}]` dazu, ohne `async`: Claude Code zeigt, was der
Hook ausgibt.

`async` beim Stop-Hook hält Claude Code nicht auf, während der Auftrag abgegeben wird.
StopFailure ist nicht nötig, `eintragen` trägt ihn aber immer ein (siehe „Abbruch durch Fehler“);
steht vor dem Stop-Hook ein Präfix wie `SPRECHEN_ENTFERNT=…`, bekommt StopFailure dasselbe.

**Abbruch durch Fehler.** Endet ein Zug mit einem Fehler der API, etwa am Nutzungslimit, läuft
statt Stop der Hook StopFailure, und ohne ihn bliebe es still. `abbruch` sagt dann einen festen
Satz nach dem Feld `error` und nennt, was zu tun ist:

| `error` | Gesprochen |
|---|---|
| `rate_limit` mit Uhrzeit (Abo-Limit) | „Das Fünf-Stunden-Limit ist erreicht. Es geht um dreiundzwanzig Uhr vierzig weiter.“, ebenso beim Wochenlimit |
| `rate_limit` sonst | „Claude ist am Nutzungslimit stehen geblieben. Wann es weitergeht, steht im Fenster.“ |
| `server_error` (auch Überlast und abgerissene Verbindung) | „Claude ist wegen eines Fehlers der API stehen geblieben. Schreib weiter, dann versucht Claude es neu.“ |
| `max_output_tokens` | „Claudes Antwort wurde zu lang und ist abgebrochen. Schreib weiter, dann setzt Claude fort.“ |
| Anmeldung, Konto, Abrechnung | „Claude ist stehen geblieben, es gibt ein Problem mit Anmeldung oder Konto. Einzelheiten stehen im Fenster.“ |
| alle anderen | „Claude ist mit einem Fehler stehen geblieben. Einzelheiten stehen im Fenster.“ |

Den Fehlertext selbst spricht der Hook nie, er liest daraus nur die Uhrzeit des Limits aus dem
englischen Wortlaut („You've hit your 5-hour limit · resets 11:40pm“); passt er nicht, kommt der
allgemeine Satz. Stand vor dem Fehler schon eine Marke im Zug, die noch nicht klang, kommt sie
zuerst. StopFailure kommt oft mehrfach: für interne Hilfsabfragen von Claude Code mit derselben
Sitzung ([Issue 91419](https://github.com/anthropics/claude-code/issues/91419)), und ein Limit
trifft alle Sitzungen binnen Minuten. Ein Limit und ein Fehler des Kontos klingen deshalb einmal
in zehn Minuten für alle Sitzungen, die übrigen einmal je Sitzung; eine neue Eingabe gibt die
Sitzung wieder frei. Jeder Abbruch schreibt eine Zeile `Abbruch durch Fehler …` in
`wiedergabe.log`, mit „angesagt“ oder dem Grund, warum es still blieb. Den Satz spricht er nur im
Gesprächsmodus `an`.

Gemessen am 02.12.2026 mit Claude Code 2.1.334 gegen einen nachgebauten Server der API: Im Modus
des Agent SDK (T3 Code und andere Oberflächen) kommt StopFailure statt Stop, Notification kommt
nicht; 429 ergibt `rate_limit`, 529 `server_error`, 400 `unknown`. Mit `claude -p` beendet Claude
Code den Hook, bevor Python startet ([Issue 101420](https://github.com/anthropics/claude-code/issues/101420)),
dort bleibt ein Abbruch still. StopFailure gibt es seit Claude Code 2.1.78.

**Optional: immer an.** Ein dritter Hook lässt jede Sitzung im Gesprächsmodus beginnen, ohne
`/sprechen`; `/sprechen aus` schaltet ihn für die Sitzung ab:

```json
"SessionStart": [{"hooks": [{"type": "command",
  "command": "<REPO>/.venv/bin/python <REPO>/integrationen/claude-code/claude_sprechen.py start"}]}]
```

Er gibt den Abschnitt „Modus einschalten“ aus `sprechen.md` als Kontext aus, rund 1 000 Tokens
je Sitzung. SessionStart feuert auch beim Fortsetzen einer Sitzung (`--resume`, `--continue`),
nach `/clear` und nach dem Kompaktieren. Ohne Aufruf von `/sprechen` spricht deshalb jede
Sitzung, auch Sitzungen, die im Hintergrund arbeiten; der Hook erkennt sie nicht.

Den Modus, den `/sprechen` setzt, hält der UserPromptSubmit-Hook je Sitzung in einer Datei fest
(`stimmwerk/modus/` unter `XDG_RUNTIME_DIR`, sonst `~/.cache`; Dateien älter als 30 Tage
räumt das nächste Schreiben weg). Beim Kompaktieren und beim Fortsetzen bleibt die
Sitzungskennung gleich, und der SessionStart-Hook gibt den gesetzten Modus aus: nach
`/sprechen aus` keinen Kontext, nach `/sprechen datei` den Abschnitt „Bei datei“ samt den Regeln
„Knapp“, „Natürlich“ und „Wenn es auf dich ankommt“. Beim ersten Start einer Sitzung legt der SessionStart-Hook die Datei mit
„an“ an. Ein Fork (`--fork-session`, `/branch`, `/fork`, eine Sitzung, die in den Hintergrund
wandert) bekommt eine neue Sitzungskennung, sein Transkript enthält aber den Verlauf der
Ausgangssitzung; der Hook liest den Modus dann von dort. Ebenso beim Fortsetzen und Kompaktieren,
wenn die Datei fehlt, etwa bei einer Sitzung, die vor v0.10.0 begann. Nach `/clear` beginnt eine
neue Sitzung, dann ist der Ton wieder an.

Bricht man `/sprechen aus` mit Esc ab, während Claude schon antwortet, bleibt der Aufruf im
Verlauf und die Datei passt dazu. Bricht man ab, solange die Hooks die Eingabe noch prüfen,
kommt sie nicht bei Claude an
([Hook-Doku](https://code.claude.com/docs/en/hooks.md#userpromptsubmit)); hat der Hook die Datei
in diesen Millisekunden schon geschrieben, gilt sie trotzdem. Dann `/sprechen` oder
`/sprechen aus` noch einmal eingeben.

Startet ein Dienst Claude ohne Nutzer und lädt dabei die Einstellungen des Nutzers (ein Bot
über das Agent SDK mit `settingSources: ["user", …]`, ein zeitgesteuertes `claude -p` ohne
`--setting-sources`), setzt er `SPRECHEN_AUS=1`. Dann tun alle Hooks dieses Skripts nichts, etwa
in einer systemd-Unit mit `Environment=SPRECHEN_AUS=1`. Claude Code reicht seine Umgebung an die
Hooks weiter ([Hook-Doku](https://code.claude.com/docs/en/hooks.md#common-input-fields)). Setzt ein
Bot im Agent SDK die Option `env` selbst, ersetzt sie die Umgebung ganz; dann muss `SPRECHEN_AUS`
dort stehen. Lädt der Dienst die Einstellungen des Nutzers gar nicht (`--setting-sources project`),
erreicht ihn kein Hook des Nutzers, er verliert dann aber auch dessen Berechtigungen und MCP-Server.

**Optional: Ansage, wenn Claude wartet.** Stellt Claude eine Rückfrage oder wartet es auf eine
Freigabe, gibt es keine Antwort und damit nichts zu sprechen. Drei Hooks sagen dann an, worauf
Claude wartet, `eintragen --ansage-warten` trägt alle drei ein:

| Hook | Unterbefehl | Wann | Gesprochen |
|---|---|---|---|
| PreToolUse, Matcher `AskUserQuestion\|ExitPlanMode` | `frage` | sofort beim Aufruf | „Claude fragt: Welche Farbe? Erstens: Rot, empfohlen. Zweitens: Blau.“; beim Plan „Claude möchte den Plan freigeben lassen.“ |
| PermissionRequest | `freigabe` | sofort, wenn ein Dialog erscheint | „Claude wartet auf deine Freigabe für einen Befehl: Tests starten.“ |
| Notification, Matcher `permission_prompt\|elicitation_dialog\|elicitation_url_dialog` | `notification` | nach rund sechs Sekunden | „Claude wartet auf deine Freigabe.“, bei einem Formular eines MCP-Servers „Claude wartet auf deine Eingabe.“ |

```json
"PreToolUse": [{"matcher": "AskUserQuestion|ExitPlanMode",
  "hooks": [{"type": "command", "async": true,
    "command": "<REPO>/.venv/bin/python <REPO>/integrationen/claude-code/claude_sprechen.py frage"}]}],
"PermissionRequest": [{"hooks": [{"type": "command", "async": true,
    "command": "<REPO>/.venv/bin/python <REPO>/integrationen/claude-code/claude_sprechen.py freigabe"}]}],
"Notification": [{"matcher": "permission_prompt|elicitation_dialog|elicitation_url_dialog",
  "hooks": [{"type": "command", "async": true,
    "command": "<REPO>/.venv/bin/python <REPO>/integrationen/claude-code/claude_sprechen.py notification"}]}]
```

Im Fernbetrieb und mit Gerätewahl (unten) stehen dieselben Variablen davor wie beim Stop-Hook.
Alle drei laufen asynchron und entscheiden nichts: Sie geben nichts aus, eine Freigabe bleibt
beim Nutzer.

**Was wann kommt, gemessen am 02.12.2026** in T3 Code (Agent SDK) und im Terminal: Bei einer
Rückfrage kommt PreToolUse sofort, PermissionRequest für dieselbe Rückfrage 60 bis 130 ms danach
und Notification nach rund sechs Sekunden. Ohne Abstimmung klänge sie dreimal. Deshalb lässt
`freigabe` Rückfrage und Plan aus, und `notification` schweigt bei `permission_prompt`, wenn
`frage` oder `freigabe` in den zwei Minuten davor angesagt hat (Ordner `angesagt` neben `modus`,
eine neue Eingabe löscht den Vermerk). Den Text mit der Marke vor dem Aufruf schreibt Claude Code
verzögert ins Transkript, beim Aufruf von PreToolUse stand er noch nicht dort. `frage` wartet
deshalb bis zu drei Sekunden, bis der Aufruf im Transkript steht, `freigabe` höchstens eine; steht
er dann noch nicht da, sprechen sie ohne Marke, und `notification` spricht die Marke danach allein.
Die kürzere Frist hat einen Grund: Claude Code schreibt eine Antwort erst, wenn sie vollständig ist,
und fragt für ihre ersten Befehle schon vorher (gemessen am 24.12.2026 mit Claude Code 2.1.356).
Eine Freigabe kam so oft erst nach vollen drei Sekunden. Eine Rückfrage steht am Ende der Antwort
und wartet im Median 0,1 Sekunden.
Eine Freigabe aus einem Subagenten steht nie dort, sondern in dessen eigenem Transkript
(`<sitzung>/subagents/agent-*.jsonl`); `freigabe` sucht auch in den fünf jüngsten davon und
wartet nicht weiter, sobald der Aufruf dort steht. Steht dort nur ein früherer gleicher, wartet
sie noch höchstens eine halbe Sekunde auf ihren eigenen. Am 07.12.2026 kamen 156 von 163
gesprochenen Freigaben aus Subagenten, und jede wartete bis dahin die vollen drei Sekunden.
Nennt Claude Code den Subagenten (`agent_id`), zählt nur dessen eigenes Transkript, auch das eines
Workflows (`<sitzung>/subagents/workflows/<lauf>/agent-*.jsonl`).
PermissionRequest kommt nicht für Befehle, die ohne Dialog laufen: Im Modus `auto` blieben sechs
davon ohne Aufruf. Es kommt aber auch für Befehle, die Claude Code selbst ablehnt. Eine
unbeantwortete Rückfrage lief nach über zwei Minuten nicht von selbst weiter.
Notification löst Claude Code aus, wenn eine
Freigabe rund sechs Sekunden wartet; im Terminal schiebt jede Taste die Frist auf, in Oberflächen
auf Basis des Agent SDK nicht
([Hook-Doku](https://code.claude.com/docs/en/hooks.md#notification)). Ist nur Notification
eingetragen, sagt es bei einer Rückfrage „Claude hat eine Frage an dich.“, ohne die Frage.

**Was die Ansage enthält.** `frage` spricht die erste Frage mit nummerierten Optionen, damit man
mit der Zifferntaste antworten kann. Eine Frage über 120 Zeichen spricht er nicht, sondern nur
ihr Thema aus dem Feld `header`: „Claude fragt zu Farbe.“, ohne Thema „Claude hat eine Frage an
dich.“ Die Kennzeichen „(SC)“ und „(MC)“ am Ende einer Frage spricht er nicht mit. Während eine
Rückfrage klingt, warten die Antworten anderer Sitzungen; vom 08. bis 18.12.2026 klangen
Rückfragen im Median 29 s, und hinter ihnen lagen 40 % der Wartezeit im Dienst. Bei mehr als
vier Optionen sagt er statt ihrer „Die Optionen stehen im Fenster.“, bei weiteren Fragen ihre
Anzahl. Ist die Ansage länger als 400 Zeichen, spricht er „Claude hat eine Frage an dich.“
`freigabe` nennt, wofür die Freigabe gilt
(Befehl, Datei, Webseite, Werkzeug eines MCP-Servers) und die Beschreibung, die Claude dem Aufruf
mitgibt, bis 150 Zeichen. Den Befehl, einen Pfad oder eine Adresse spricht er nie.

**Zugangsdaten.** Sieht der Text einer Ansage oder einer Sprechmarke nach Zugangsdaten aus
(Schlüssel wie `sk-…` oder `ghp_…`, `Bearer` mit Wert, ein privater Schlüssel, ein Name wie
`Passwort:` oder `DB_PASSWORD=` mit einem Wert ab acht Zeichen samt Ziffer, lange Hex- oder
Base64-Ketten), spricht der Hook stattdessen den festen
Satz: „Claude hat eine Frage an dich.“, bei einer Freigabe den Satz ohne Beschreibung, bei einer
Antwort „Fertig, die Antwort steht im Text.“ Eine solche Marke kommt nicht in den Verlauf, in
`wiedergabe.log` steht eine Zeile dazu; nach `/sprechen ganz` ersetzt der Satz so die ganze lange
Fassung. `nochmal --ganz` prüft je Absatz, Überschrift, Liste und Tabelle, auch was in Backticks
steht, und lässt nur aus, was verdächtig aussieht („Ein Absatz ist ausgelassen.“). Die Muster sind eine Liste bekannter Formen; was keinem
davon gleicht, spricht der Hook.

Alle drei sprechen nur, wenn die Sitzung im Gesprächsmodus ist. Das lesen sie aus der Datei des
UserPromptSubmit-Hooks (oben), und nur ohne sie aus dem Transkript: Dort zählt der letzte Aufruf
von `/sprechen` (ohne `stumm`, `laut` und `ganz`, die den Modus nicht ändern) oder der Kontext
des SessionStart-Hooks. Nach `/sprechen aus` und `/sprechen datei`
bleiben sie still. Grenze des Rückwegs: Das Format des Transkripts ist nicht dokumentiert, und
ändert es sich, bleibt die Ansage ohne Datei stumm. Den Hinweis nach 60 Sekunden ohne Eingabe
(`idle_prompt`) spricht `notification` nicht, er folgte sonst auf jede gesprochene Antwort.

Vor einer Rückfrage steht die Antwort samt Marke oft schon im Text, der Zug endet aber erst nach
der Antwort des Nutzers. Bis v0.16.2 klang deshalb nur der feste Satz, und die Marke davor ging
verloren. Seit v0.16.3 sucht der Hook im Ende des Transkripts die letzte Marke seit der letzten
Eingabe und spricht sie vor seinem Satz; das tun `frage`, `freigabe`, `notification` und
`abbruch`. Was sie
gesprochen haben, halten sie je Sitzung fest (Ordner `gesprochen` neben `modus`): Ein zweiter
Hinweis im selben Zug wiederholt die Marke nicht, und der Stop-Hook schweigt, wenn nach der
Rückfrage kein neuer Text mit Marke kam. Eine neue Eingabe löscht den Vermerk (Prompt-Hook), eine
gleichlautende Marke im nächsten Zug klingt also wieder. Ohne `session_id` halten sie nichts fest
und sprechen die Marke eher doppelt. Die Regel dazu steht in `sprechen.md` („Vor einer
Rückfrage“). Der Eintrag mit dem Text steht im Transkript, bevor der Hinweis kommt: Am 28.11.2026
lag er sechs Sekunden davor.

**3. Command verlinken** (erledigt `eintragen` schon für alle Projekte), von Hand für alle
Projekte oder nur für eines:

```bash
ln -s <REPO>/integrationen/claude-code/sprechen.md ~/.claude/commands/sprechen.md
ln -s <REPO>/integrationen/claude-code/sprechen.md <PROJEKT>/.claude/commands/sprechen.md
```

Freiwillig dazu `/stimmwerk-debug`, die Fehlersuche, wenn die Stimme still bleibt; `eintragen`
legt diesen Link nicht an:

```bash
ln -s <REPO>/integrationen/claude-code/stimmwerk-debug.md ~/.claude/commands/stimmwerk-debug.md
```

Ein Link statt einer Kopie: Ein `git pull` in diesem Repo bringt dann Hook-Skript und Command
auf denselben Stand. Ein laufender Dienst behält den alten Stand, bis `./sprechen.sh --beenden`
ihn beendet; den nächsten Start übernimmt der Hook.

## Benutzen

| Was | Wie |
|---|---|
| Gesprächsmodus an | `/sprechen` |
| Gesprächsmodus aus | `/sprechen aus` |
| Audiodatei in der Antwort statt Ton, etwa am Handy | `/sprechen datei`; zurück mit `/sprechen` |
| Ausgabe abbrechen | nur ein Stoppwort eingeben: „Psst“, „Pst“, „Still“ oder „Ruhe“, Satzzeichen egal; Claude bekommt es nicht. Oder `./sprechen.sh --stopp` |
| Alle Sitzungen auf allen Geräten still, etwa für ein Meeting | `/sprechen stumm`, mit Frist `/sprechen stumm 1h` oder `/sprechen stumm bis 17:30`; zurück mit `/sprechen laut`. Claude bekommt beides nicht, siehe unten |
| Ein Projekt eine Weile nicht hören, die anderen schon | `/sprechen stumm projekt 30m` für das Projekt dieser Sitzung, zurück mit `/sprechen laut projekt`; in der Mac-App das Menü „Projekte“. Rückfragen, Freigaben und Abbrüche kommen durch, siehe unten |
| Eine Weile nur ein Projekt hören, auch neue schweigen | `/sprechen solo 2h` in einer Sitzung dieses Projekts, `/sprechen solo` in einer weiteren nimmt deren Projekt dazu; zurück mit `/sprechen solo aus`. In der Mac-App ⌥ im Menü „Projekte“. Aus allen anderen Projekten schweigt alles, auch Rückfragen, siehe unten |
| Die letzte Antwort ganz hören, etwa wenn du nicht vor dem Bildschirm sitzt | `/sprechen ganz`: Claude spricht sie einmal ausführlich, bis rund 600 Wörter, Tabellen als Sätze; der Modus bleibt. Im Modus aus, im Datei-Modus, bei stummem Gerät oder Projekt antwortet nur der Hook. Ohne Zug an Claude: `nochmal --ganz` (siehe Verlauf) oder in der Mac-App ⌥ im Menü „Verlauf“ |
| Hören, was du verpasst hast, während du weg warst oder das Gerät stumm war | `/sprechen nachhören` oder in der Mac-App „Verpasstes nachhören“; „Psst“ oder Stopp beendet es ganz, siehe Verlauf. Alles seit einem Zeitpunkt, auch schon Gespieltes: in der Mac-App „Verlauf“ > „Alles abspielen ab …“ |
| Kurz anhalten und später weiterhören | `claude_sprechen.py taste-pause` als Tastenkürzel oder in der Mac-App „Pause“, siehe Pause von Hand |
| Nur hören, wenn du einen Kopfhörer trägst, etwa im Büro | `claude_sprechen.py kopfhoerer an` oder in der Mac-App „Nur mit Kopfhörer sprechen“; zurück mit `kopfhoerer aus`, siehe Nur mit Kopfhörer |
| Weiterfragen | einfach eingeben: Die laufende Antwort spricht zu Ende, die nächste folgt danach |
| Rückfragen anderer Sitzungen sollen eine laufende Antwort unterbrechen | `claude_sprechen.py ausreden aus` oder in der Mac-App „Antworten ausreden lassen“ ausschalten; zurück mit `ausreden an`. Standard ist an, siehe unten |
| Die Stimme bleibt still, und der Grund ist unklar | `/stimmwerk-debug` (verlinkt wie oben unter 3.): prüft Stummschalter, Mikrofonpause, Ausgabe und Dienst, startet einen hängenden Dienst neu und nennt die Ursache |
| Dienst beenden | `./sprechen.sh --beenden`; sonst endet er 20 Minuten nach dem letzten Auftrag (Eingaben ohne gesprochene Antwort zählen nicht; einstellbar mit `SPRECHDIENST_LEERLAUF`) |

Der Modus gilt je Sitzung.

**Marke von voicemill:** Der Stop-Hook liest auch `<!-- speak: … -->`, die Marke von
[voicemill](https://github.com/fidpa/voicemill), dem englischen Port. Wer mit diesen Hooks am Code
von voicemill arbeitet, liest sie dort in Doku, Command und Tests, und Claude übernimmt sie dann
oft. Gesprochen wird weiter mit den Stimmen von Stimmwerk.

**Was als Marke zählt:** die letzte Marke außerhalb eines Codeblocks, die eine Zeile beginnt oder
die Antwort beendet. Eine Marke in Backticks, in einem Zitat, mitten im Text oder in einem
Codeblock ist ein Beispiel und klingt nicht, etwa wenn Claude an diesem Repo arbeitet und die
Marke erklärt. Gemessen am 02.12.2026 an rund 1 000 Antworten mit Marke aus einem Monat: Keine
echte Marke stand anders, und vier Beispiele, die vorher geklungen hätten, bleiben still. Ein
offener Codeblock reicht bis zum Ende der Antwort, eine Marke dahinter zählt dann nicht.

**Antwort ohne Sprechmarke:** Vergisst Claude im Gesprächsmodus die Marke, etwa nach einer langen
Kette von Werkzeugaufrufen, sagt der Stop-Hook „Fertig, die Antwort steht im Text.“ und schreibt
eine Zeile `Antwort ohne Sprechmarke` in `wiedergabe.log` (im Zustandsordner wie die Modus-Datei).
Die Zeilen zeigen, wie oft das vorkommt. Steht die Marke nur als Beispiel da, heißt die Zeile
`Sprechmarke nur als Beispiel (Codeblock oder Erwähnung)`, bei einer leeren Marke
`Leere Sprechmarke`. Im Modus `aus` und `datei` und in Sitzungen, für die
weder Datei noch Transkript den Gesprächsmodus belegen, bleibt es still. Still bleibt es auch,
wenn Claude nur pausiert: Meldet der Stop-Hook laufende Hintergrundaufgaben oder einen geplanten
Weckruf (`background_tasks`, `session_crons`), ist die Antwort eine Zwischenmeldung, und die
trägt keine Marke.

**Mehrere Sitzungen:** Antworten aus verschiedenen Sitzungen spricht der Dienst nacheinander.
Ein Stoppwort bricht die Ausgabe der eigenen Sitzung ab. Läuft für sie nichts, trifft es die
Antwort, die gerade klingt, auch aus einer anderen Sitzung: Man tippt „Psst“ ins Fenster mit dem
Fokus, gesprochen hat vielleicht ein anderes. Wartende Antworten anderer Sitzungen bleiben.
Wechselt die sprechende Sitzung, beginnt die Antwort mit dem Namen des Projektordners, etwa
„Aus Notizen.“ für einen Ordner `notizen`. Einen anderen Namen gibt `SPRECHEN_NAMEN` (unten).

**Rückfragen und Freigaben zuerst:** `frage`, `freigabe` und `notification` mit festem Satz geben
den Auftrag mit `--vorrang` an den Dienst (`sprechen.sh`, oben). Er kommt vor die wartenden
Antworten anderer Sitzungen, die wartenden Antworten der eigenen Sitzung nimmt er mit nach vorn.
Was gerade klingt, redet vorher aus (nächster Absatz). Zum Auftrag mit Vorrang gehört auch
die offene Marke der Sitzung, die vor dem festen Satz klingt; eine Marke allein, etwa wenn
`notification` nach einer Ansage nur noch sie spricht, hat keinen Vorrang, ebenso `abbruch` und
der Stop-Hook. Grenze: Der Vorrang gilt nur, wo der Dienst selbst spielt (ohne Gerätewahl, oder
die Gerätewahl wählt `hier`). Im Fernbetrieb, auf einem anderen Gerät der Gerätewahl und unter
Windows ordnen die Sperren am Player die Reihenfolge, dort bleibt es bei nacheinander.

**Antworten ausreden lassen:** Eine Antwort, die gerade klingt, spricht zu Ende, und die Rückfrage
oder Freigabe einer anderen Sitzung folgt direkt danach. Der Schalter gilt für alle Projekte auf
diesem Gerät und wirkt ohne Neustart des Dienstes:

```bash
python3 <REPO>/integrationen/claude-code/claude_sprechen.py ausreden aus   # unterbrechen lassen
python3 <REPO>/integrationen/claude-code/claude_sprechen.py ausreden an    # Standard
```

In der Mac-App heißt er „Antworten ausreden lassen“; er liegt als Datei
`~/.cache/stimmwerk/ausreden-aus`, die nur im Zustand „aus“ existiert. Mit `ausreden aus` hält eine
Antwort einer anderen Sitzung nach dem Satz an, der gerade klingt. Der Rest folgt nach der Ansage,
wieder mit „Aus <Projekt>.“; was schon gerechnet, aber noch nicht zu hören war, rechnet der Dienst
nicht neu.

Gemessen vom 07. bis 26.12.2026 auf einem Mac mini (M4 Pro): In 91 Fällen kam eine Rückfrage oder
Freigabe mitten in eine fremde Antwort. Hätte die ausgeredet, wäre die Ansage im Median 12 Sekunden
später gekommen, im längsten Fall 97. Mit `ausreden aus` klang sie am 02.12.2026 dort 4,4 bis 4,6
Sekunden nach ihrem Eingang, auf einem MacBook Pro M1 nach 11 Sekunden statt nach rund 60.

Grenzen:

- Der Schalter gilt innerhalb einer Antwort. Zwischen zwei Antworten derselben Sitzung sprechen
  andere Sitzungen weiter; für ein ungestörtes Gespräch gibt es `/sprechen solo 2h`.
- Eine ganze Antwort (`/sprechen ganz`, `nochmal --ganz`) dauert bis rund vier Minuten, so lange
  wartet eine Rückfrage dahinter.
- „Stopp“ im Menü der App beendet immer, was gerade klingt, danach folgt die Rückfrage. „Psst“
  trifft zuerst die eigene Sitzung: Wartet für sie selbst etwas, verwirft es dieses, und die fremde
  Antwort spricht weiter.
- Erteilst du eine Freigabe, während die Antwort noch klingt, wird sie danach trotzdem angesagt,
  solange der freigegebene Befehl noch läuft.
- Wartet eine Antwort noch darauf, dass ein anderer Rechner auf diesem Gerät zu Ende spielt, kommt
  sie vor der Rückfrage und redet aus.
- Nach der Pause bei belegtem Mikrofon klingt eine wartende Rückfrage vor dem Rest der Antwort.
- Mit `ausreden aus` spielt „Nochmal“ nach einer angehaltenen Antwort nur deren letzten Teil; die
  ganze steht im Verlauf (`nochmal --kennung`). Ein Stoppwort in der Sitzung der angehaltenen
  Antwort trifft ihren Rest, nicht die Ansage, die gerade klingt.

**Erledigte Rückfragen verstummen:** Stop, `frage`, `freigabe` und `abbruch` geben dem Dienst
mit `--abloesen` den Start des Hooks mit. Er beendet dann die Rückfragen und Freigaben derselben
Sitzung, die vorher entstanden und noch klingen oder warten, denn die Sitzung ist weitergegangen:
Ein Stop, eine neue Rückfrage oder ein Abbruch kommt erst, wenn die Rückfrage beantwortet ist.
Eine Ausnahme ist die Freigabe eines Subagenten im Hintergrund. Sie kann noch offen sein, wenn der
Hauptfaden fertig wird; der Hook kennzeichnet sie deshalb mit `--subagent`, und nur die Freigabe
eines Subagenten beendet sie. Die Ansage bricht ab wie beim Stoppwort, danach folgt der neue
Auftrag. Gewöhnliche Antworten derselben Sitzung spielen weiter zu Ende, ebenso alles aus anderen
Sitzungen; `notification` löst nichts ab, weil sie die Marke einer noch offenen Rückfrage tragen
kann. Gemessen vom 08. bis 17.12.2026: Rückfragen klingen im Median 29 Sekunden, und 49-mal kam der
nächste Auftrag derselben Sitzung, während ihre Ansage noch klang, mit im Median 6,9 Sekunden Rest.
Grenzen: Wie `--vorrang` nur, wo der Dienst selbst spielt, nie über `--liefern`. Fragen zwei
Subagenten gleichzeitig, beendet die jüngere Freigabe die Ansage der älteren; die neue Ansage sagt
dann ebenfalls, dass Claude auf eine Freigabe wartet. Die Marke vor einer Rückfrage fällt mit weg,
wenn sie noch nicht zu Ende klang; sie steht im Verlauf.

**Beantwortete Rückfragen verstummen sofort:** `frage` nennt dem Dienst zusätzlich das Transkript
der Sitzung und die Kennung des Aufrufs (`--bis-ergebnis`). Solange die Ansage wartet oder klingt,
sieht der Dienst alle 0,1 Sekunden nach, ob dort das Ergebnis dieses Aufrufs steht, und beendet
dann genau diese Ansage, auch mitten im Wort und samt der Marke davor. Eine wartende entfällt. Ein
weiterer Hook ist dafür nicht nötig. Das Ergebnis steht 0,03 bis 0,12 Sekunden nach der Antwort im
Transkript (gemessen am 23.12.2026 mit Claude Code 2.1.356 im Terminal und in T3 Code). Findet der
Dienst es nicht, klingt die Ansage zu Ende.

- **Pläne** zählen nur mit Erfolg: Im Terminal verstummt die Ansage, wenn du den Plan annimmst,
  nicht, wenn du ihn ablehnst. T3 Code beendet den Aufruf sofort mit einem Fehler, lange vor deiner
  Entscheidung; dort endet die Ansage mit der nächsten Antwort.
- **Freigaben** verstummen mit dem Ende des freigegebenen Befehls, denn das Erteilen selbst meldet
  Claude Code nicht. Die Freigabe nennt keine Kennung; der Hook sucht den Aufruf mit gleichem
  Werkzeug und gleicher Eingabe aus den letzten 10 Sekunden, bei einem Subagenten in dessen
  Transkript. Steht der Aufruf nach einer Sekunde noch nicht dort, klingt die Ansage schon, und der
  Hook sucht bis zu 30 Sekunden weiter und reicht dem Dienst die Kennung über eine Datei nach
  (`--kennung-aus`). Findet er keinen oder mehrere, klingt die Ansage zu Ende, ebenso
  wenn sie eine Marke
  voranstellt. Jeder Aufruf gehört zu höchstens einer Freigabe (Ordner `freigaben` neben
  `modus`), damit eine offene nicht mit dem Ende eines gleichen, früheren Befehls verstummt.
- **Schon abgelehnte Befehle** sagt `freigabe` nicht an, dort wartet niemand auf dich. Claude Code
  lehnt manche selbst ab, etwa mit seiner Prüfung von Löschbefehlen, und ruft den Hook danach
  trotzdem auf (vom 25. bis 31.12.2026 bei 59 von 235 Freigaben, 0,05 bis 0,07 Sekunden später).
  Ein Fehler, der höchstens 0,3 Sekunden vor dem Start des Hooks entstand, zählt deshalb als
  Ergebnis dieses Befehls. Kommt er erst nach dem Blick des Hooks ins Transkript, beendet der
  Dienst die Ansage. Eine Marke davor klingt trotzdem. In `wiedergabe.log` steht dann „Freigabe
  nicht angesagt“.
- **Grenzen** wie bei `--abloesen`: nur, wo der Dienst selbst spielt, nie über `--liefern`.

**Stummschalter für alle Sitzungen:** `/sprechen stumm` in irgendeiner Sitzung legt die Datei
`~/.cache/stimmwerk/stumm` an, und zwar auf diesem Gerät, auf jedem Gerät aus
`SPRECHEN_GERAETE` und auf dem Mac aus `SPRECHEN_ENTFERNT`. Was dort gerade klingt, bricht ab,
und der Dienst leert seine Warteschlange. Solange die Datei gilt, spielt das Gerät nichts: Der
Player unter der Sperre startet nicht, und der Dienst spielt selbst nichts ab, gleich aus
welcher Sitzung und von welchem Rechner der Auftrag kommt, auch nicht über `./sprechen.sh` im
Terminal. Ton für andere Geräte liefert er weiter. `/sprechen laut` löscht die Datei auf
denselben Geräten. Den Modus der Sitzungen fasst keiner der beiden an. Wer vorher an war,
spricht danach wieder, und eine Sitzung, die während der Stille beginnt, ist ebenso gedeckt.
Der Prompt-Hook fängt beide Eingaben ab und nennt die Geräte, die er erreicht hat. Ein Gerät,
das ssh nicht erreicht, etwa ein schlafendes, behält seinen alten Zustand; das steht in der
Meldung, und `pruefen` zeigt ein stummes Gerät als Hinweis. Auf einem Gerät, auf dem der Player
ohne `python3` und damit ohne Sperre spielt, bricht `/sprechen stumm` nicht ab, was dort gerade
klingt; die nächste Antwort spielt es aber nicht mehr. Ein Dienst, der schon vor dem Update auf
v0.15.0 lief, kennt die Datei bis zu seinem Neustart nicht (`./sprechen.sh --beenden`). Als
Tastenkürzel:
`taste-stumm` (siehe unten).

Eine Ausnahme ist [markierter Text](../../app/README.md#markierten-text-vorlesen), den du in einem anderen
Programm selbst zum Vorlesen wählst: Er klingt auch auf einem stummen Gerät und ohne Kopfhörer. Stumm
schalten, während er klingt, beendet ihn, auch von einem anderen Gerät aus. War das Gerät schon stumm,
beendet `taste-stumm` nur ihn, und es bleibt stumm.

**Stumm mit Frist:** Hinter `stumm` darf eine Dauer oder eine Uhrzeit stehen, etwa
`/sprechen stumm 30m`, `stumm 2 stunden`, `stumm 1h30`, `stumm eine halbe stunde`,
`stumm bis 17`, `stumm bis 17:30` oder `stumm bis morgen 7`. Eine Zahl ohne Einheit sind
Minuten. Eine Uhrzeit, die heute schon erreicht ist, gilt morgen, und die Meldung nennt das Ende
(„stumm hier und auf macbook bis 17:30“). Eine Dauer liegt zwischen einer Minute und 24 Stunden.
Was der Hook nicht versteht, schaltet trotzdem stumm, ohne Frist, und die Meldung sagt es. Ein
`stumm` ohne Dauer bekommt die Frist aus `SPRECHEN_STUMM_DAUER`, sofern die Einstellungsdatei
sie setzt; das gilt auch für den Menüeintrag „Stumm“ der App und `taste-stumm` ohne Dauer. Die
Variable wirkt nur aus der Datei, weil die App `taste-stumm` ohne die Umgebung von Claude Code
aufruft; steht sie in `settings.json`, meldet `pruefen` das. Ein zweites `stumm` ersetzt die
Frist, mit oder ohne eigene. `taste-stumm 30m` (oder `taste-stumm bis 17:30`) schaltet mit dieser
Frist stumm, auch wenn schon stumm ist; das Menü „Stumm für“ der App ruft es so auf.

Die Frist steht in der zweiten Zeile der Datei. Zur Frist löscht niemand die Datei; wer sie
liest, wertet die Frist selbst aus: Player, Dienst, Hooks und die App ab v0.34.0. Eine
abgelaufene Datei räumt weg, wer auf dem Gerät spielen soll. Ein Gerät mit älterem Stand liest
nur, ob die Datei da ist: Seine App zeigt den Schrägstrich, und seine eigenen Sitzungen bleiben
still, bis ein neuerer Rechner dort spielt und dabei aufräumt oder `/sprechen laut` es erreicht.
Hooks vor v0.34.0 lesen `/sprechen stumm 30m` als `stumm` ohne Frist. `pruefen` zeigt eine
abgelaufene Datei, die noch liegt, als Hinweis.

**Ein Projekt auf Zeit stumm:** `/sprechen stumm projekt 30m` schaltet das Projekt dieser
Sitzung stumm, alle Sitzungen darin, auf jedem Gerät. Die Dauer versteht dieselben Formen wie
oben. Ohne Dauer und bei einer Dauer, die der Hook nicht versteht, gilt `SPRECHEN_STUMM_DAUER`,
sonst eine Stunde: Ein Projekt ist nie ohne Frist stumm. `/sprechen laut projekt` hebt es früher
auf. In der Mac-App zeigt das Menü „Projekte“ die Projekte, die in den letzten 24 Stunden
gesprochen haben, neueste zuerst und mit dem Namen aus der Ansage. Ein Klick schaltet ein
Projekt für die Dauer stumm, die oben im Menü gewählt ist (Vorgabe eine Stunde), ein zweiter
wieder laut; ein Häkchen heißt stumm. Rechts steht, bis wann es stumm ist, „spricht“ oder wann
es zuletzt sprach. Der Titel zählt die stummen, und die Statuszeile nennt das Projekt, das gerade
spricht. Im Terminal: `projekte`, `projekt-stumm NAME DAUER` und `projekt-laut NAME` (oder
`--alle`) des Hook-Skripts.

- **Was schweigt:** nur fertige Antworten. Rückfragen, Freigaben und Abbrüche durch einen Fehler
  kommen durch, damit ein Projekt, das auf dich wartet, nicht unbemerkt steht. `nochmal` und der
  Verlauf spielen auch eine stumme Antwort; der Verlauf nennt sie „Projekt stumm“.
- **Ab wann:** ab der nächsten Antwort, auch wenn sie beim Schalten noch auf den Dienst
  wartete. Was gerade klingt, spielt zu Ende; „Stopp“ oder ein Stoppwort beendet es. Ebenso
  eine Antwort, die schon gerechnet ist und auf dem Gerät, das spielt, hinter der Antwort eines
  anderen Rechners wartet. Verwirft der Dienst eine Antwort, die bei ihm wartete und die er
  selbst abspielen sollte, steht sie im Verlauf ohne den Vermerk „Projekt stumm“.
- **Wo es gilt:** Die Liste liegt als `~/.cache/stimmwerk/stumm-projekte` auf dem Gerät, das
  rechnet. Ein Gerät mit `SPRECHEN_ENTFERNT` liest und schaltet sie dort, über `sprechen.sh`;
  ein Gerät, das nur spielt (Gerätewahl), braucht dafür `SPRECHEN_ENTFERNT` und
  `SPRECHEN_ENTFERNT_REPO` in seiner Einstellungsdatei. Damit wirkt auch `stumm` von dort aus
  auf dem Rechner, der rechnet.
- **Welches Projekt:** der Ordnername des Projekts, wie bei der Ansage „Aus Notizen.“.
  `dta-agent` und `Dta agent` sind dasselbe Projekt. Gleichnamige Ordner fallen zusammen; ein
  Worktree mit eigenem Ordnernamen oder eine Sitzung, die in einem Unterordner beginnt, ist ein
  eigenes Projekt.
- **Ältere Stände:** Ein Gerät mit einem Hook vor v0.38.0 schickt das Merkmal einer fertigen
  Antwort nicht mit; seine Antworten klingen trotz stummem Projekt. Dort liest der Hook
  `/sprechen stumm projekt 30m` als `stumm` für alle Geräte, ohne Frist.

**Nur ausgewählte Projekte: Solo.** `/sprechen solo 2h` nimmt das Projekt dieser Sitzung ins
Solo. Bis zur Frist sprechen nur Projekte im Solo, alle anderen schweigen, auch ein Projekt, das
in dieser Zeit zum ersten Mal antwortet. `/sprechen solo` in einer Sitzung eines anderen
Projekts nimmt es dazu. Ohne Dauer gilt dann die laufende Frist, mit Dauer eine neue für alle.
Läuft noch kein Solo, gilt ohne Dauer `SPRECHEN_STUMM_DAUER`, sonst eine Stunde. Die Dauer
versteht dieselben Formen wie oben, und Solo gilt nie ohne Frist. `/sprechen solo aus` beendet
Solo, aus jeder Sitzung, auch aus einer stillen. In der Mac-App wird im Menü „Projekte“ jeder
Eintrag mit gedrückter Wahltaste ⌥ zu „Solo: Name“. Gilt Solo schon, nimmt ein Klick das Projekt
mit der laufenden Frist dazu, sonst für die Dauer oben im Menü. „Solo beenden“ steht dann ganz
oben, der Titel nennt die Frist („Projekte (Solo bis 17:30)“), und rechts steht „solo“ oder bei
einem Projekt, das deshalb schweigt, „still“ mit der Zeit seiner letzten Antwort. Im Symbol der
Menüleiste bleibt nur die höchste Pfeife kräftig. Im Terminal: `projekt-solo NAME [DAUER]` und
`projekt-solo-aus NAME` (oder `--alle`).

- **Was schweigt:** aus jedem anderen Projekt alles: fertige Antworten, Zwischensätze,
  Rückfragen, Freigaben und Abbrüche. Ein Projekt, das auf dich wartet, hörst du also nicht.
  Jede still gebliebene Ansage steht deshalb im Verlauf mit dem Vermerk „Solo“, auch ein fester
  Satz wie „Claude wartet auf deine Freigabe.“. `nochmal` und der Verlauf spielen sie, `nochmal
  --ganz` ohne Nummer übergeht sie. Was kein Projekt hat (`nochmal`, der Verlauf, `vorlesen.sh`,
  `sprechen.sh` von Hand), klingt immer.
- **Mit stumm:** Die Stummliste gilt weiter, und stumm gewinnt: Ein Projekt im Solo, das stumm
  ist, schweigt bei fertigen Antworten. Wer ein Projekt ins Solo nimmt, nimmt es aus der
  Stummliste. `/sprechen laut` und `/sprechen laut projekt` heben Solo nicht auf; in einer
  stillen Sitzung sagen sie und `/sprechen ganz` dazu, dass Solo gilt.
- **Ab wann und wo es gilt:** wie oben beim stummen Projekt. Die Liste liegt als
  `~/.cache/stimmwerk/solo-projekte` auf dem Gerät, das rechnet; jede Ansage gibt ihr Projekt
  dafür als Merkmal `SPRECHEN_HERKUNFT` mit, über ssh als `env` vor `sprechen.sh`. Verwirft der
  Dienst eine Ansage, die bei ihm wartete und die er selbst abspielen sollte, steht sie im
  Verlauf ohne den Vermerk „Solo“; still bleibt sie trotzdem.
- **Welches Projekt:** der Ordnername, wie oben. Ein Worktree mit eigenem Ordnernamen ist ein
  eigenes Projekt und schweigt, bis du es dazunimmst. Das Menü zeigt höchstens 20 Projekte; ein
  weiteres nimmst du mit `/sprechen solo` in seiner Sitzung dazu.
- **Ältere Stände:** Ein Hook ohne Solo schickt das Merkmal nicht mit. Seine fertigen Antworten
  schweigen trotzdem, wenn er das Merkmal der stummen Projekte schickt (ab v0.38.0), seine
  Rückfragen, Freigaben und Abbrüche klingen. Dort geht `/sprechen solo` an Claude, ohne Solo
  zu schalten.

**Warum „Stopp“ kein Stoppwort ist:** Mit „Stopp“ hält man oft Claude selbst an, etwa in einer
Oberfläche, die Eingaben während einer laufenden Antwort weiterreicht. Das Wort soll dann bei
Claude ankommen und nicht vom Hook abgefangen werden. Bis v0.6.1 brach jede neue Eingabe die
Ausgabe ab; `SPRECHEN_UNTERBRECHEN=1` stellt das wieder her.

## In Codex

Die Hooks laufen auch in der Codex CLI von OpenAI. Deren Hooks kennen dieselben Ereignisse und
Felder wie Claude Code. Geprüft am 30.11. und 02.12.2026 mit Codex 0.172.0 und 0.173.0 auf dem
Mac: Codex übernahm die Regeln aus dem SessionStart-Hook und schrieb die Sprechmarke, der
Stop-Hook sprach sie, „Psst“ brach die Ausgabe ab, und `$sprechen aus` schaltete ab. In Codex
gilt Folgendes anders:

- **`$sprechen` statt `/sprechen`.** Codex nimmt jede Eingabe mit `/` am Anfang als eigenen
  Befehl und lehnt `/sprechen` ab, bevor ein Hook sie sieht. `$sprechen` mit denselben Argumenten
  (`aus`, `datei`, `stumm`, `laut`, auch `stumm projekt` und `solo`) reicht Codex unverändert weiter. Das Hook-Skript erkennt beide
  Formen, wenn sie die ganze Eingabe sind. `$sprechen ganz` gibt es in Codex nicht, der Hook
  antwortet darauf mit einem Satz.
- **Der SessionStart-Hook ist Pflicht.** Den Command `sprechen.md` kennt Codex nicht, die Regeln
  für die Marke kommen nur über den SessionStart-Hook. `$sprechen` schaltet deshalb nur in einer
  Sitzung wieder ein, die sie schon kennt.
- **Einrichtung von Hand.** `eintragen` und `pruefen` kennen nur `settings.json` von Claude Code.
  Codex liest Hooks aus `~/.codex/hooks.json` oder unter `[hooks]` aus `config.toml` und führt
  sie erst aus, wenn du sie in `/hooks` geprüft und freigegeben hast.
- **Keine Ansage beim Warten.** Notification gibt es in Codex nicht. `frage` und `freigabe` sind
  dort nicht geprüft.
- **Keine Sprechmarke als Zitatzeile und kein Zwischensatz.** MessageDisplay gibt es in Codex
  nicht: `marke an` wirkt dort nicht, und eine Marke `zwischendurch` bleibt still.
- **Hooks in `~/.codex` gelten auch für `codex exec`.** Ein Skript, das Codex ohne Oberfläche
  aufruft, bekäme dann die Regeln und spräche seine Antworten. Solche Aufrufe setzen
  `SPRECHEN_AUS=1`; Codex reicht seine Umgebung an die Hooks weiter.

Ohne Eintrag in `~/.codex` lassen sich die Hooks einer einzelnen Sitzung mitgeben. So lief der
Test, mit dem Pfad deines Klons statt `<klon>`:

```bash
K=<klon>; PY="$K/.venv/bin/python"; SK="$K/integrationen/claude-code/claude_sprechen.py"
h() { printf '{type="command", command="%s %s %s", timeout=30}' "$PY" "$SK" "$1"; }
codex --dangerously-bypass-hook-trust \
  -c "hooks.SessionStart=[{matcher=\"startup|resume\", hooks=[$(h start)]}]" \
  -c "hooks.UserPromptSubmit=[{hooks=[$(h prompt)]}]" \
  -c "hooks.Stop=[{hooks=[$(h stop)]}]"
```

`--dangerously-bypass-hook-trust` überspringt die Freigabe in `/hooks` für diesen einen Aufruf.
Ungeprüft ist, ob Codex Hooks aus `-c` ohne die Option zur Freigabe vorlegt.

## Einstellungen

Über eine Datei je Gerät oder über Umgebungsvariablen, etwa vor dem Befehl im Hook
(`SPRECHEN_LAUTER=12 <REPO>/.venv/bin/python …`) oder unter `env` in den Einstellungen von
Claude Code.

**Einstellungsdatei:** `~/.config/stimmwerk/sprechen.conf` (unter `XDG_CONFIG_HOME`, wenn
gesetzt), eine Zeile `NAME=WERT` je Variable, Werte wie in der Shell gequotet, `#` beginnt einen
Kommentar:

```sh
# Server ohne MLX: der Mac rechnet, gespielt wird auf dem zuletzt benutzten Gerät
SPRECHEN_ENTFERNT=<MAC>
SPRECHEN_ENTFERNT_REPO='~/<Pfad des Repos auf dem Mac>'
SPRECHEN_GERAETE='notebook <MAC>'
```

Dann sind die Hook-Befehle auf allen Geräten gleich, ohne Präfix, und alle Hooks lesen
dieselben Werte. Eine Variable in der Umgebung oder als Präfix gilt vor
der Datei. `SPRECHEN_AUS` gehört nicht in die Datei, sie machte das ganze Gerät stumm; sie bleibt
in der Umgebung des Dienstes ohne Nutzer. Zeilen, die nicht gelten (unbekannter Name, offenes
Anführungszeichen, `export` davor), meldet der Hook auf stderr und `pruefen` als Fehler; die
übrigen gelten weiter. Ein Tempo, das keine Zahl von 0.5 bis 2.0 ist (etwa `1,0` mit Komma),
lehnt der Sprechdienst ab, und jede Antwort bliebe stumm; `pruefen` meldet es im Bereich `Tempo`.
Ebenso meldet es eine `SPRECHEN_STIMME`, die es nicht gibt, ein `SPRECHEN_LAUTER` außerhalb von 0
bis 15 und ein `SPRECHEN_LEERLAUF`, das keine Zahl ist; dort gilt bis dahin die Vorgabe.
`einstellen` nimmt solche Werte nicht an.

Die Datei liest keine Shell: `~` und `$HOME` bleiben stehen, wie sie geschrieben sind. Für
`SPRECHEN_ENTFERNT_REPO` ist das richtig, `~/` meint dort das Home auf dem Mac. Einen eigenen
Player in `SPRECHEN_PLAYER` mit vollem Pfad angeben, `~/bin/player` fände der Hook nicht.

| Variable | Standard | Bedeutung |
|---|---|---|
| `SPRECHEN_STIMME` | `kollege` | Stimme aus `stimmen/` oder dem privaten Ordner, sachlicher Gesprächston; `kollegin` klingt ebenso mit einer Frauenstimme, `kollegin-jung` jünger und herzlicher |
| `SPRECHEN_STIMMEN` | leer | eigene Stimme je Projekt, Paare `Projekt=Stimme` oder `Projekt=Stimme,Stimme` zur Wahl je Antwort, siehe unten |
| `SPRECHEN_NAMEN` | leer | anderer Name für ein Projekt, Paare `Ordner=Name`, siehe unten |
| `SPRECHEN_ANSAGE` | leer | `0`: kein „Aus <Projekt>.“, wenn eine andere Sitzung spricht als zuletzt |
| `SPRECHEN_TEMPO` | `1.0` | Sprechtempo, 0.5 bis 2.0; nur mit 1.0 streamt der Dienst; in der Mac-App im Menü „Tempo“ wählbar |
| `SPRECHEN_LAUTER` | `8` | Anhebung in dB, 0 bis 15, mit Limiter |
| `SPRECHEN_UNTERBRECHEN` | leer | `1`: jede neue Eingabe bricht die laufende Ausgabe ab, wie bis v0.6.1 |
| `SPRECHEN_ZWISCHENDURCH` | leer | `0`: kein Zwischensatz vor längerer Arbeit, auch ohne die Regel dazu beim Sitzungsbeginn, siehe „Zwischensatz“ unten |
| `SPRECHEN_AUS` | leer | `1`: alle Hooks tun nichts, für Dienste ohne Nutzer: kein Modus von Anfang an, kein Ton, kein Stoppwort |
| `SPRECHEN_ENTFERNT`, `SPRECHEN_ENTFERNT_REPO`, `SPRECHEN_PLAYER` | leer | Fernbetrieb, siehe unten |
| `SPRECHEN_GERAETE`, `SPRECHEN_LEERLAUF` | leer, `1800` | Gerätewahl, der Leerlauf in Sekunden, siehe unten |
| `SPRECHDIENST_LEERLAUF` | `1200` | Sekunden ohne Auftrag, nach denen der Sprechdienst endet, mindestens 60 |
| `SPRECHEN_STUMM_DAUER` | leer | Frist für ein `stumm` ohne Dauer, etwa `2h`, auch für den Menüeintrag „Stumm“ und `taste-stumm` ohne Dauer; gilt nur in dieser Datei, siehe „Stumm mit Frist“ oben |
| `SPRECHEN_MIKROFON_IGNORIEREN` | leer | Bundle-IDs oder Programmnamen, die bei der Pause bei belegtem Mikrofon nicht zählen, durch Leerzeichen getrennt; gilt nur in dieser Datei, siehe „Pause bei belegtem Mikrofon“ unten |

**Anderer Name für ein Projekt:** `SPRECHEN_NAMEN='.claude=Leitstand dta-agent=Rechnungs-Agent'`
ersetzt den Ordnernamen. Die Ansage heißt dann „Aus Leitstand.“ statt „Aus Claude.“, und auch Menü,
Verlauf, stumm und Solo führen das Projekt unter dem neuen Namen. Links steht der Ordnername genau
wie auf der Platte, mit Punkt am Anfang, groß oder klein geschrieben. Ein Bindestrich im Namen
rechts wird zum Leerzeichen („Aus Rechnungs Agent.“). In `SPRECHEN_STIMMEN` steht weiter der
Ordnername. War das Projekt beim Umbenennen stumm oder im Solo, gilt das für den alten Namen;
danach neu schalten. Einen Teil ohne `=` meldet `pruefen` als Fehler, der Hook übergeht ihn. Die
Zeile gehört auf jedes Gerät, auf dem Sitzungen dieses Projekts laufen.

**Eigene Stimme je Projekt:** `SPRECHEN_STIMMEN='stimmwerk=dozent notizen=erzaehler'` lässt
jedes genannte Projekt mit seiner Stimme sprechen, alle anderen mit `SPRECHEN_STIMME`. Projekt ist
der Ordnername, den auch die Ansage nennt (letzter Teil von `CLAUDE_PROJECT_DIR`), groß oder klein
geschrieben. Mitgeliefert sind sieben Stimmen, `andacht`, `dozent`, `erzaehler`, `kollege`, `kollegin`, `kollegin-jung` und `marketing`;
eigene kommen nach `stimmen/` dazu. Eine Stimme, die nicht ins Repo gehört, liegt im privaten Ordner
(`~/.config/stimmwerk/stimmen/` oder `$STIMMWERK_STIMMEN`, README, „Eigene Stimme“); dann steht ihr
Name nur dort und in dieser Zeile. Ein Ordner aus `$STIMMWERK_STIMMEN` muss auch in der Umgebung des
Sprechdienstes stehen (die App gibt die Variable weiter, ein Dienst, den ein anderes Gerät über ssh
startet, liest `.zshrc` nicht); sonst kennt der Dienst die Stimme nicht, und die Antwort bleibt
stumm. Der Ordner unter `~/.config` braucht keine Variable. Die Ansage „Aus <Projekt>.“ bleibt, solange
`SPRECHEN_ANSAGE=0` sie nicht abschaltet. Ein Teil ohne `=` oder eine Stimme, die es weder in
`stimmen/` noch im privaten Ordner gibt, meldet `pruefen` als Fehler; der Hook spricht dann mit
`SPRECHEN_STIMME`, statt zu schweigen. Im Fernbetrieb prüft keiner der beiden die Stimme, denn sie
liegt auf dem Mac aus `SPRECHEN_ENTFERNT`. Die Zeile gehört auf jedes Gerät, auf dem die Sitzungen laufen, denn der Stop-Hook dort
wählt die Stimme. Der Datei-Modus nutzt weiter die Stimme und das Tempo, die `sprechen.md` nennt.

**Stimme je Antwort:** Ein Projekt darf mehrere Stimmen haben, durch Komma getrennt:
`SPRECHEN_STIMMEN='notizen=erzaehler,dozent'`. Die erste spricht. Nennt die Sprechmarke eine der
übrigen vor dem Doppelpunkt, spricht diese Antwort mit ihr:

```
<!-- sprechen dozent: Die Gliederung steht, das erste Kapitel fehlt noch. -->
```

Eine Stimme, die nicht in der Liste des Projekts steht, zählt nicht; dann spricht die erste. So
zieht eine Marke in einem anderen Projekt keine private Stimme. Wann welche Stimme passt, sagt
die `CLAUDE.md` des Projekts; `sprechen.md` erwähnt die Wahl nicht, weil sie nur in Projekten mit
mehreren Stimmen gilt. Auch die Ansage vor einer Rückfrage und `nochmal` nutzen die gewählte
Stimme.

**Dienst länger warm halten:** Nach dem Ende des Dienstes lädt der nächste Auftrag das Modell
neu. Der erste Ton kam dann im Protokoll eines Macs nach rund 6 Sekunden statt nach rund 2
(gemessen über 315 Antworten, 28.11.2026). `SPRECHDIENST_LEERLAUF=3600` hält den Dienst eine
Stunde, solange belegt er rund 2 GB Speicher. Die Zeile gehört in die Datei des Macs, auf dem der
Dienst läuft: Der Dienst liest sie selbst, auch wenn ein anderes Gerät ihn über ssh startet. Sie
gilt ab dem nächsten Start, `./sprechen.sh --beenden` beendet den laufenden. Eine Zahl unter 60,
keine Zahl oder `inf` gilt nicht; das steht dann im Protokoll des Dienstes.

Ohne längeren Leerlauf hilft der **Vorstart**: Ist eine Sitzung im Modus an oder datei, starten der
SessionStart- und der Prompt-Hook den Dienst, wenn er auf diesem Mac aus ist
(`./sprechen.sh --vorstart`, kehrt sofort zurück). Das Modell lädt dann, während Claude schreibt,
statt erst mit der Antwort. Ohne Auftrag endet der Dienst wie sonst nach dem Leerlauf, und nicht
schon mit der Sitzung, die ihn startete: Er spricht für alle Sitzungen. Im
Fernbetrieb und auf einem stummen Gerät startet der Hook nichts vor; `SPRECHEN_VORSTART=0` in der
Umgebung schaltet den Vorstart ganz ab.

**Streaming:** Beim Standardtempo 1,0 rechnet der Dienst jeden Satz in Blöcken von rund 0,32 s
und spielt den ersten, sobald er bereitliegt, statt auf den ganzen ersten Satz zu warten. Auf
einem Mac mini M4 Pro kam der erste Ton so nach 0,7 bis 0,9 s statt nach rund 2,4 s (gemessen am
17.12.2026, auch über `--liefern` und auf Linux mit NVIDIA-Karte). Bei jedem anderen Tempo bleibt
es beim Satz am Stück: Die Tempo-Änderung über ffmpeg gäbe an jeder Blockgrenze eine Naht. Wer
`SPRECHEN_TEMPO` auf einen anderen Wert setzt, etwa 1.1, verzichtet damit aufs Streaming. Ohne
Streaming sprechen außerdem der erste Auftrag nach dem Laden des Modells, feste Ansagen aus dem
Vorrat und alles, wenn der Dienst zuletzt kaum schneller rechnete, als die Stimme spricht (mehr
als 0,8 s Rechenzeit je Sekunde Ton), und unter Windows. Den Atem senkt der Dienst auch beim
Streaming ab; er hält dafür 0,6 s zurück, damit ein Atemzug, der über eine Blockgrenze reicht,
ganz erkannt wird.

**Fremde Stimme:** Selten spricht das Modell einen Satz mit einem anderen Sprecher. Der Dienst
vergleicht deshalb die ersten 1,5 s jedes Satzes mit der Aufnahme der Stimme und rechnet ihn neu,
bevor etwas zu hören ist, höchstens zweimal. Ein verworfener Anfang kostet ein bis zwei Sekunden, sonst
kommt der erste Ton so früh wie ohne Vergleich (Mac mini M4 Pro, 28.12.2026). Klingen alle drei
Fassungen fremd, spielt er die letzte und lässt die Stimme bis zum Neustart ungeprüft; das steht im
Protokoll. Nicht erkannt werden eine sehr ähnliche Stimme (`kollegin` statt `kollegin-jung`), ein
Wechsel mitten im Satz und Sätze unter 1,5 s. Unter Windows gibt es den Vergleich nicht.

**Lautstärke:** Die Stimmen liegen bei rund −21 LUFS, Musik bei Streamingdiensten bei rund
−14 LUFS. Mit 8 dB lag `marketing.wav` bei −14,0 LUFS (gemessen am 26.11.2026). Geht die Stimme
neben lauter Musik trotzdem unter, `SPRECHEN_LAUTER` auf 12 setzen; darüber klingt sie zunehmend
gepresst, weil der Limiter mehr abfangen muss.

## Auf einem Gerät ohne MLX (Fernbetrieb)

Auf einem Gerät, das selbst nicht rechnet (Linux ohne NVIDIA-Karte, ein Intel-Mac), rechnet ein
anderer Rechner im Netz: ein Mac mit Apple Silicon oder ein Linux-Rechner mit NVIDIA-Karte. Das
Gerät, an dem du arbeitest, spielt den Ton selbst ab. Der Weg läuft über ssh, ein offener Port
ist nicht nötig.

```
dieses Gerät: Stop-Hook ──ssh──► Rechner: sprechen.sh --liefern ──► Sprechdienst
              Player    ◄── Ton Satz für Satz oder in Blöcken, 16-Bit-PCM, 24 kHz mono (48 KB/s)
```

**Voraussetzungen auf dem Rechner:** dieses Repo mit `./einrichten.sh`, Anmeldung per
ssh-Schlüssel ohne Rückfrage (die Hooks nutzen `BatchMode=yes`). Ob MLX in einer ssh-Sitzung die
GPU bekommt:

```bash
ssh <RECHNER> '<REPO>/.venv/bin/python -c "import mlx.core as mx; print(mx.default_device())"'
```

Erwartet wird `Device(gpu, 0)`. Unter Linux hält der Dienst das Modell auf der Karte (gemessen
3,8 GB in Ruhe, bis rund 7 GB beim Rechnen), 20 Minuten über den letzten Auftrag hinaus. Rechnet die
Karte auch anderes, setzt `SPRECHDIENST_LEERLAUF` eine kürzere Zeit. Der erste Satz nach der
Einrichtung dauert dort über eine Minute, weil MLX seine Kernel einmal übersetzt
(`~/.cache/stimmwerk/mlx-ptx`); danach wie auf dem Mac.

**Auf diesem Gerät:**

1. Dieses Repo klonen, nur für das Hook-Skript; `./einrichten.sh` ist hier nicht nötig. Das
   Skript braucht Python ab 3.9 und nur die Standardbibliothek.
2. Einen Player bereithalten. Das Skript nimmt den ersten vorhandenen von `paplay`, `pw-play`,
   `aplay`, `ffmpeg` (nur unter macOS, Ausgabe über AudioToolbox) und `ffplay`, oder den
   Befehl aus `SPRECHEN_PLAYER`, der 16-Bit-PCM mit 24 kHz mono von stdin spielt. `ffplay`
   braucht FFmpeg 5.1 oder neuer (Option `-ch_layout`) und verwirft unter macOS die ersten
   Sekunden eines Stroms, der erst nach und nach ankommt; deshalb dort zuerst `ffmpeg`. Geprüft
   sind `paplay` unter Linux, `ffmpeg` 9.1 unter macOS und `ffplay` 9.0.2 unter Windows;
   `pw-play` und `aplay` sind ungeprüft (Stand 30.11.2026). Fehlen auf einem Mac `ffmpeg` und `ffplay`, spielt das
   Python des Kerns über sounddevice, im Klon aus `.venv`; geprüft am 29.11.2026 direkt auf
   dem Mac. Auf einem Gerät aus `SPRECHEN_GERAETE` nimmt der Player das Python der Mac-App,
   wenn sie dort unter `/Applications` liegt; dieser Weg über ssh ist ungeprüft.
3. Die Hooks wie oben eintragen, mit `python3` statt `.venv/bin/python` und den Variablen davor:

   ```json
   "command": "SPRECHEN_ENTFERNT=<RECHNER> python3 <REPO>/integrationen/claude-code/claude_sprechen.py stop"
   ```

   Ebenso für `prompt`. Liegt das Repo auf dem Rechner an einem anderen Ort als unter demselben
   Pfad in `~`, gibt `SPRECHEN_ENTFERNT_REPO` ihn an. Hat dieses Gerät eine eigene `.venv` und
   soll trotzdem fern rechnen, rechnet `/sprechen datei` hier selbst; wer ganz auf den anderen
   Rechner wechselt, entfernt dann besser die `.venv` oder das Präfix.
4. Optional in `~/.ssh/config` für den Rechner `ControlMaster auto`, `ControlPath` und
   `ControlPersist 10m`: Jeder Aufruf nutzt dann die offene Verbindung und spart den Aufbau.

| Variable | Bedeutung |
|---|---|
| `SPRECHEN_ENTFERNT` | ssh-Ziel des Rechners, etwa ein Host aus `~/.ssh/config`; ohne sie rechnet dieses Gerät selbst |
| `SPRECHEN_ENTFERNT_REPO` | Ort des Repos auf dem Rechner (Standard: derselbe Pfad unter `~` wie hier) |
| `SPRECHEN_PLAYER` | eigener Player-Befehl, etwa `aplay -q -t raw -f S16_LE -r 24000 -c 1` |

**So verhält es sich:** Der Stop-Hook übergibt die Wiedergabe einem Hintergrundprozess und
kehrt sofort zurück. Mehrere Sitzungen dieses Geräts sprechen nacheinander, eine Sperre unter
`$XDG_RUNTIME_DIR/stimmwerk/` (sonst `~/.cache/stimmwerk/`) hält sie in der
Reihe. Rückfragen und Freigaben bekommen hier keinen Vorrang (siehe „Rückfragen und Freigaben
zuerst“). Ein Stoppwort beendet die Wiedergabe der eigenen Sitzung hier sofort und stoppt den
Auftrag auf dem Mac. Läuft für die Sitzung nichts, stoppt es die Wiedergabe, die hier gerade
klingt, was der Dienst auf dem Mac selbst abspielt, und, mit Gerätewahl, den Player auf jedem Gerät
(unten); dafür baut es Verbindungen auf, parallel und je höchstens acht Sekunden. Eine andere
Eingabe baut nie eine auf. Fehler der Wiedergabe stehen in `wiedergabe.log` im selben Ordner, jede Zeile mit Datum und Uhrzeit, dazu Auftrag, Beginn und Ende jeder Wiedergabe. Ab 2 MB wird die Datei zu `wiedergabe.log.1`, die älteren rücken auf, mehr als drei fallen weg; ebenso `sprechdienst.log` beim Start des Dienstes. Der Mac
muss wach und erreichbar sein; ist er es nicht, bleibt es still, und die Sitzung läuft weiter.

### Unter Windows

Unter Windows gibt es zwei Wege. In beiden spielt `ffplay` den Ton hier ab, und die Hook-Einträge
sind dieselben Shell-Befehle wie auf Mac und Linux, die Git Bash ausführt.

**Selbst rechnen (experimentell)**, mit einer Grafikkarte, die Vulkan kann: Talker und Predictor
rechnen über llama.cpp auf der Karte, der Decoder auf der CPU. Geprüft ist nur eine Intel Arc A310
mit 4 GB; sie schafft 0,83 Sekunden Ton je Sekunde Rechenzeit, im Gespräch entstehen damit Pausen
zwischen den Sätzen. Stärkere Karten sind ungeprüft. In Git Bash im Repo-Ordner:

```bash
winget install Python.Python.3.12 Gyan.FFmpeg Git.Git Microsoft.VCRedist.2015+.x64
./einrichten.sh                      # Pakete, llama.cpp, 3 GB Modelle, misst zum Schluss die Karte
.venv/Scripts/python.exe integrationen/claude-code/claude_sprechen.py eintragen
.venv/Scripts/python.exe integrationen/claude-code/claude_sprechen.py eintragen --anwenden <PRUEFWERT>
.venv/Scripts/python.exe integrationen/claude-code/claude_sprechen.py pruefen
```

`einrichten.sh` endet ohne passende Karte mit Exit 1 und nennt den Fernbetrieb. Am Ende nennt es
den gemessenen Faktor und ordnet ihn ein; `pruefen` zeigt ihn in der Zeile `Tempo`. Der Dienst
lauscht auf 127.0.0.1 (Port und Token in `%USERPROFILE%\.cache\stimmwerk\sprechdienst.adresse`)
und liefert nur, das Hook-Skript spielt ab. Ist zusätzlich `SPRECHEN_ENTFERNT` gesetzt, rechnet der
Rechner dort, und der Dienst hier bleibt aus. Update: `git pull`, `./einrichten.sh` erneut (es
beendet einen laufenden Dienst vorher), dann `eintragen` erneut für die Kopie von `/sprechen`.
Deinstallation: `austragen`,
dann `.venv`, `%USERPROFILE%\.cache\stimmwerk` und im Cache von Hugging Face
(`%USERPROFILE%\.cache\huggingface\hub`) die Ordner `models--fidpa--stimmwerk-qwen3-tts-1.7b-base-gguf`
und `models--DongYANG--Respiro-en` löschen.

**Fernbetrieb**, ohne passende Karte: Ein Mac mit Apple Silicon oder ein Linux-Rechner mit
NVIDIA-Karte rechnet über ssh:

1. Python, FFmpeg und Git installieren (Git bringt Git Bash mit, das Claude Code unter Windows
   ohnehin braucht):

   ```
   winget install Python.Python.3.12 Gyan.FFmpeg Git.Git
   ```

   Danach ein neues Terminal öffnen. Das Skript mit `py -3` starten, nicht mit `python`: Ohne
   weitere Einstellung ist `python` unter Windows nur ein Platzhalter, der den Microsoft Store
   öffnet.
2. Dieses Repo klonen. Für den Rechner einen ssh-Schlüssel und einen Eintrag in
   `%USERPROFILE%\.ssh\config` anlegen; `ssh <RECHNER> true` muss ohne Rückfrage durchlaufen.
3. In Git Bash im Repo-Ordner einstellen, eintragen und prüfen. Den Pfad dort in einfache
   Anführungszeichen setzen, sonst macht Git Bash aus `~` den Ordner hier:

   ```bash
   py -3 integrationen/claude-code/claude_sprechen.py einstellen SPRECHEN_ENTFERNT=<RECHNER>
   py -3 integrationen/claude-code/claude_sprechen.py einstellen SPRECHEN_ENTFERNT_REPO='~/<REPO DORT>'
   py -3 integrationen/claude-code/claude_sprechen.py eintragen    # zeigt den Plan und den Prüfwert
   py -3 integrationen/claude-code/claude_sprechen.py eintragen --anwenden <PRUEFWERT>
   py -3 integrationen/claude-code/claude_sprechen.py pruefen
   ```

Was unter Windows anders ist:

- **`/sprechen` ist eine Kopie**, kein Link: Einen Symlink darf unter Windows nur ein Administrator
  oder der Entwicklermodus anlegen. Nach einem Update des Repos `eintragen` noch einmal ausführen;
  `pruefen` meldet eine ältere Kopie.
- **Kein „Nochmal“ für die letzte Ausgabe.** `taste-stopp` und `taste-stumm` wirken, Stoppwort und
  Stummschalter ebenso, und der Verlauf (unten) vertont frühere Antworten neu.
- **Windows ist kein Gerät für andere.** In `SPRECHEN_GERAETE` darf `hier` stehen (die Leerlaufzeit
  kommt aus Windows selbst), ein Mac oder Linux-Rechner kann aber nicht über ssh hier abspielen.
- **`/sprechen datei`** holt den Ton über ssh (oder vom Dienst hier, wenn er selbst rechnet) und
  legt die Datei unter `%USERPROFILE%\.cache\stimmwerk\dateien\` ab.
- Einstellungen und Zustand liegen wie unter Linux unter `%USERPROFILE%\.config\stimmwerk\` und
  `%USERPROFILE%\.cache\stimmwerk\`.

Geprüft am 30.11.2026 auf Windows 11 (Build 26300) mit Python 3.12.10, FFmpeg 9.0.2 aus winget
und dem ssh von Windows (OpenSSH 9.5p2), gerechnet auf einem Mac mini M4 Pro: Einrichtung,
`pruefen`, `/sprechen datei`, das Stoppwort für die eigene und eine fremde Sitzung, `taste-stopp`,
`/sprechen stumm` und `laut`, die Gerätewahl mit `hier` und mit einem Mac als Gerät, jeweils über
Git Bash aufgerufen. Claude Code 2.1.322 startet die Hooks dort mit
`C:\Program Files\Git\bin\bash.exe`. In einer echten Sitzung mit `/sprechen` klang die Antwort,
über Remotedesktop mit dem Ton auf dem Mac; ein lokaler Lautsprecher ist ungeprüft.

Das Selbstrechnen ist am 01.12.2026 auf derselben Windows-11-Maschine mit einer Intel Arc A310
geprüft: `einrichten.sh`, `pruefen`, `/sprechen datei` mit dem Dienst hier, `sprechen.sh --liefern`
mit Umlauten und Schrägstrichen im Text, Stopp mitten im Satz, ein hartes Ende des Dienstes und
eine verborgene Karte.

## Ton auf dem Gerät, an dem du gerade arbeitest

Läuft Claude Code auf einem Server oder einem anderen Mac und du arbeitest von einem Notebook
aus (Terminal per ssh, eine Oberfläche wie T3 Code), gehört der Ton auf das Notebook.
`SPRECHEN_GERAETE` nennt die Geräte, die ihn abspielen dürfen, als ssh-Ziele; `hier` steht für
das Gerät, auf dem Claude Code läuft:

```json
"command": "SPRECHEN_GERAETE='hier macbook' <REPO>/.venv/bin/python <REPO>/integrationen/claude-code/claude_sprechen.py stop"
```

Vor jeder Antwort fragt der Hook die Geräte parallel, wie lange die letzte Eingabe an Tastatur
oder Maus zurückliegt (macOS: `ioreg`, Linux mit GNOME: Mutter IdleMonitor über D-Bus, Windows
nur für `hier`: GetLastInputInfo), und
spielt auf dem zuletzt benutzten. Meldet ein Gerät höchstens zehn Sekunden seit der letzten
Eingabe, gilt es sofort, ohne die übrigen abzuwarten: Wer gerade tippt, sitzt dort. Vom 08. bis
18.12.2026 traf das 63 % der Antworten auf dem Mac mini; die Wahl dauerte dann rund 40 ms statt
im Median 220 ms, und nie war zugleich ein zweites Gerät binnen 60 s benutzt. Sind alle länger
als `SPRECHEN_LEERLAUF` Sekunden unbenutzt (Standard 1800), bleibt die Antwort stumm: Dann wird
woanders gearbeitet, etwa am Handy, und kein Rechner soll in einen leeren Raum sprechen. Ein
schlafendes Gerät antwortet nicht und verzögert die Antwort um höchstens sechs Sekunden, außer
ein anderes Gerät ist gerade benutzt.

| Fall | Einstellung |
|---|---|
| Claude Code auf dem Mac mit MLX, Ton auch auf einem Notebook | `SPRECHEN_GERAETE='hier macbook'` |
| Claude Code auf einem Server ohne Ton, ein Mac rechnet | `SPRECHEN_ENTFERNT=<MAC>` und `SPRECHEN_GERAETE='macbook <MAC>'` |
| Claude Code auf einem Linux-Server mit NVIDIA-Karte und ohne Ton, er rechnet selbst | `SPRECHEN_GERAETE='macbook <MAC>'` ohne `hier` und ohne `SPRECHEN_ENTFERNT`; der Mac muss dann nicht rechnen |

Auf dem gewählten Gerät spielt `paplay`, unter macOS `ffmpeg` aus Homebrew über AudioToolbox
(sonst `ffplay`), aufgerufen über ssh; ein Repo-Klon ist dort nur für die Tastenkürzel (unten)
nötig. Fällt die Wahl auf `hier` und rechnet dieses Gerät selbst, spielt der Dienst wie ohne
Gerätewahl. Die Wahl steht mit den gemessenen Zeiten in `wiedergabe.log` (Ordner wie oben). Ein
Stoppwort der eigenen Sitzung bricht die Wiedergabe auch auf dem anderen Gerät ab. Ohne Sperre
(unten) klingt dort noch aus, was der Player schon gepuffert hat, bei `ffmpeg` unter macOS rund
drei Sekunden, bei `ffplay` rund fünf (gemessen am 27.11.2026). Mit Sperre beendet der Halter
den Player, sobald die Verbindung fort ist.

**Mehrere Rechner, ein Gerät:** Landen Antworten von zwei Rechnern auf demselben Gerät, etwa vom
Server und vom Mac auf dem Notebook, spielt das Gerät sie nacheinander. Der Player dort nimmt eine
Sperre (`~/.cache/stimmwerk/player.lock`), sobald der erste Ton ankommt, und gibt sie
mit seinem Ende frei. Genauer hält ein kleiner Python-Prozess die Sperre, startet den Player als
Kind, reicht ihm den Ton weiter und schreibt ihn für das Tastenkürzel „Nochmal“ mit (unten).
Ohne die Sperre klangen die Antworten übereinander: Der Mac rechnet sie
zwar nacheinander, aber die Puffer von ssh fassen bis zu 40 Sekunden Ton. Der Player des
Fernbetriebs auf dem Gerät selbst nimmt dieselbe Sperre. Die Sperre braucht `python3` auf dem
Gerät; `pruefen` zeigt „mit Sperre“ oder „ohne Sperre“, ohne `python3` spielt das Gerät wie
bisher. Unter macOS ohne Command Line Tools gilt `/usr/bin/python3` nicht als `python3`: Es ist
dort nur ein Platzhalter, der bei jedem Aufruf den Dialog zur Installation öffnet. Hält ein
Player die Sperre länger als zehn Minuten, gilt er als hängend, und der nächste beendet ihn; so
endet etwa ein Player, dessen Verbindung abriss, als das Gerät einschlief. Der Sprechdienst auf
dem Mac, der rechnet, nimmt seit v0.16.2 dieselbe Sperre, solange er eine Antwort der Sitzungen
dort selbst abspielt. Bis dahin klangen eine Antwort, die ein anderer Rechner auf diesem Mac
spielte, und die nächste eigene übereinander: Der Dienst hakt einen gelieferten Auftrag ab,
sobald der Ton versendet ist, und das geht schneller, als der Player spricht. Wartet eine
eigene Antwort auf die Sperre, steht das mit der Wartezeit im Protokoll des Dienstes, und ein
Stoppwort trifft dann den Player, der gerade spricht, nicht die wartende Antwort.

Für das Stoppwort fragt der Prompt-Hook dieselben Geräte. Steht `SPRECHEN_GERAETE` wie im
Beispiel oben nur vor dem Stop-Hook, liest er den Wert dort aus `settings.json`. Mit der
Einstellungsdatei (oben, „Einstellungen“) braucht es diesen Umweg nicht; steht die Variable
an beiden Stellen, gilt auch für das Stoppwort das Präfix vor dem Stop-Hook.

## Tastenkürzel: Stopp, Nochmal und Stumm

**Mit der Mac-App** genügt „Tastenkürzel …“ im Menü: Ein Fenster schaltet systemweite Kürzel für
Stopp, Pause, Nochmal und Stumm ein und ändert sie (ab Werk aus, vorgeschlagen ⌃⌥⌘S, P, N und M). Ein
Rechtsklick auf das Symbol in der Menüleiste stoppt ohne Kürzel. Einzelheiten stehen im
[README der App](../../app/README.md#die-hülle-in-swift).

Ohne die App gibt es Befehle für Tastenkürzel auf dem Gerät, das spielt. Sie lesen kein stdin und
brauchen nur `python3` (ab 3.9) und einen Klon dieses Repos auf dem Gerät:

| Befehl | Wirkung |
|---|---|
| `python3 <REPO>/integrationen/claude-code/claude_sprechen.py taste-stopp` | beendet, was auf diesem Gerät klingt: den Player, der die Sperre hält, und, wo der Dienst läuft, dessen eigene Wiedergabe. Wartende Antworten bleiben |
| `python3 <REPO>/integrationen/claude-code/claude_sprechen.py nochmal` | spielt die letzte Antwort, die dieses Gerät gespielt hat, noch einmal, unter derselben Sperre; kehrt sofort zurück. Bei stummem Gerät nicht. Ältere Antworten: Verlauf (unten) |
| `python3 <REPO>/integrationen/claude-code/claude_sprechen.py nochmal --ganz` | liest die ganze neueste Antwort im Verlauf vor, aufbereitet zum Hören (Verlauf, unten); auf dem Rechner, auf dem Claude Code läuft |
| `python3 <REPO>/integrationen/claude-code/claude_sprechen.py taste-pause` | hält an, was der Dienst dieses Geräts spielt und was bei ihm wartet, und spricht beim nächsten Mal weiter (Pause von Hand, unten) |
| `python3 <REPO>/integrationen/claude-code/claude_sprechen.py nachhoeren` | spielt nacheinander, was still blieb (Verlauf, unten); auf dem Rechner, auf dem Claude Code läuft. Kehrt sofort zurück |
| `python3 <REPO>/integrationen/claude-code/claude_sprechen.py taste-stumm` | legt den Stummschalter um wie `/sprechen stumm` und `/sprechen laut`, je nachdem, ob dieses Gerät gerade stumm ist (eine abgelaufene Frist gilt als laut), und gibt die Meldung aus. Stumm schaltet es mit `SPRECHEN_STUMM_DAUER` aus der Einstellungsdatei, sonst ohne Frist. Mit Dauer (`taste-stumm 30m`, `taste-stumm bis 17:30`, wie bei `/sprechen stumm`) schaltet es immer stumm, mit dieser Frist ab jetzt; was keine Dauer ist, schaltet nichts und endet mit Exit 2. Die Geräte liest es aus der Einstellungsdatei und aus `settings.json`; ssh muss ohne Rückfrage durchgehen. Ließ sich dieses Gerät nicht schalten, endet es mit Exit 1; ein anderes, das ssh nicht erreicht, nennt nur die Meldung |
| `python3 <REPO>/integrationen/claude-code/claude_sprechen.py taste-laut` | hebt den Stummschalter auf allen Geräten auf wie `/sprechen laut`, auch wenn dieses Gerät schon laut ist; Exit 1 wie bei `taste-stumm` |

Die Lautstärke dieses Geräts stellt
`python3 <REPO>/integrationen/claude-code/claude_sprechen.py lautstaerke 60` ein (0 bis 100, ohne
Zahl nur lesen, mit `--json` als JSON; 100 ist der Standard und löscht die Datei
`~/.cache/stimmwerk/lautstaerke`). Sie gilt nur für die Stimme, nicht für den Mac, und nur auf dem
Gerät, auf dem der Befehl läuft. Angewendet wird sie beim Abspielen: vom Dienst, der selbst
spielt, binnen rund 0,3 s auch mitten in einer Antwort, und vom Player unter der Sperre je Block.
Mitschnitt für „Nochmal“, gelieferter Ton und Audiodateien bleiben unverändert. Ohne `python3`
auf dem Gerät und unter Windows wirkt sie nicht. Die Mac-App hat dafür einen Regler im Menü.

Für „Nochmal“ schreibt der Player unter der Sperre den Ton mit
(`~/.cache/stimmwerk/letzte.pcm`, Rechte 600, rund 50 KB je Sekunde), ebenso der Dienst, was er
selbst abspielt. Eine abgebrochene Antwort liegt dort nur bis zur Stelle des Abbruchs; ein
abgebrochenes „Nochmal“ kürzt sie nicht. Ohne `python3` auf dem Gerät gibt es weder Sperre noch
Mitschnitt. Anders als ein Stoppwort muss das Kürzel nicht erst als Eingabe in einem Fenster
abgeschickt werden. Die Grenze von oben gilt auch hier: Auf dem Mac, der rechnet, kann sich
„Nochmal“ mit einer Antwort überlagern, die der Dienst dort selbst spielt.

**macOS, Kurzbefehle-App:** je Befehl einen Kurzbefehl mit der Aktion „Shell-Skript ausführen“
anlegen, den Befehl oben eintragen und in den Details des Kurzbefehls ein Tastenkürzel vergeben.
Als `python3` den aus Homebrew (`/opt/homebrew/bin/python3`) oder `/usr/bin/python3` eintragen;
Letzteres nur mit installierten Command Line Tools, sonst öffnet jeder Tastendruck den Dialog
zur Installation. In den Einstellungen der App unter
„Erweitert“ muss das Ausführen von Skripten erlaubt sein. `nochmal` ergänzt Homebrew selbst im
PATH, weil die App ohne startet. Die Bezeichnungen in der Oberfläche können je nach macOS-Version
abweichen. Manche Programme verschlucken diese Kürzel, solange sie vorn sind, etwa T3 Code; die der
Mac-App kommen dort an.

**Linux mit GNOME:** Einstellungen, Tastatur, „Eigene Tastenkürzel“, mit demselben Befehl.

## Sprechmarke in Apps zeigen

Im Terminal steht die Sprechmarke als HTML-Kommentar unter der Antwort. Apps, die Claude Code
einbetten und Markdown darstellen, etwa T3 Code, blenden sie aus. Wer dort sehen will, was
Stimmwerk vorliest, schaltet die Zitatzeile ein:

```bash
.venv/bin/python integrationen/claude-code/claude_sprechen.py eintragen --anzeige   # zeigen
.venv/bin/python integrationen/claude-code/claude_sprechen.py eintragen --anzeige --anwenden <Prüfwert>
.venv/bin/python integrationen/claude-code/claude_sprechen.py marke an
```

`eintragen --anzeige` trägt den Hook MessageDisplay ein (mit den übrigen Optionen, die schon
gelten, etwa `--immer-an`), `marke an` und `marke aus` schalten ihn, in der Mac-App der Eintrag
„Sprechmarke in Apps zeigen“ unter „Gesprächsmodus“. Dann steht in der App unter der Antwort
statt der unsichtbaren Marke eine Zeile `> 🔊 …` mit dem gesprochenen Text. Umgeformt wird nur
die Marke, die auch gesprochen wird; Text davor oder danach trennt eine Leerzeile. Eine leere
Marke, eine in einem Zitat und eine nach einem nicht geschlossenen Kommentar bleiben, wie sie
sind.

- **Nur in Apps.** Der Hook handelt nur, wenn Claude Code eine Nachricht auf einmal schickt, wie
  über das Agent SDK. Das Terminal schickt Zeile für Zeile, dort bleibt die Marke roh. Mit
  `"verbose": true` zeichnet das Terminal die fertige Antwort ohnehin aus dem Original (gemessen
  am 06.12.2026 mit Claude Code 2.1.337).
- **Kosten.** Claude Code wartet bei jedem Zeilenstapel im Terminal auf den Hook, auch wenn
  `marke aus` gilt: rund 0,06 s je Zeile, unter Windows mehr. Deshalb ist `--anzeige` nicht
  Teil der Grundeinrichtung.
- **Gilt dort, wo Claude Code läuft.** Die Datei `~/.cache/stimmwerk/marke` liest der Hook auf
  dem Gerät der Sitzung. Arbeitet T3 Code in einer Umgebung auf einem Server, gilt der Schalter
  dort, nicht auf dem Mac.
- **Programme über das Agent SDK** bekommen bei `marke an` den umgeformten Text. Ein Dienst mit
  `SPRECHEN_AUS=1` bleibt unberührt.
- **Grenzen.** Bei `--resume` läuft der wiederhergestellte Verlauf nicht durch den Hook. Trägt
  ein anderes Programm einen zweiten MessageDisplay-Hook ein, gewinnt der, der zuletzt antwortet.
- **Nur diesen Hook entfernen:** den Eintrag `MessageDisplay` in `~/.claude/settings.json` von
  Hand löschen; `austragen` nimmt alle Hooks heraus.

## Zwischensatz: ein kurzer Satz vor längerer Arbeit

Beginnt Claude längere Arbeit mit Werkzeugen, kann davor ein kurzer Satz sofort klingen, etwa „Ich
schaue kurz nach, was du dort schon probiert hast.“ Claude schreibt ihn als eigene Marke vor dem
ersten Werkzeugaufruf:

```
<!-- zwischendurch: Ich schaue kurz nach, was du dort schon probiert hast. -->
<!-- zwischendurch dozent: Ich schaue kurz nach, was du dort schon probiert hast. -->
```

Die zweite Form nennt eine Stimme; sie gilt nur, wenn `SPRECHEN_STIMMEN` sie dem Projekt zuordnet.
Den Satz spricht der Hook MessageDisplay, den `eintragen --anzeige` einträgt (Abschnitt oben),
unabhängig von `marke an`. Mit `marke an` steht er in Apps ebenso als Zeile mit 🔊. Fehlt der Hook,
lässt der SessionStart-Hook die Regel dazu weg. `SPRECHEN_ZWISCHENDURCH=0` schaltet die Sätze ab.

- **Er entfällt, wenn er zu spät käme.** Solange er noch nicht klingt, verwerfen ihn die fertige
  Antwort, eine Rückfrage, eine Freigabe und ein neuerer Zwischensatz derselben Sitzung, ebenso
  eine Wartezeit von mehr als 20 s. Klingt er schon, spielt er zu Ende. Spielt ein anderes Gerät
  (Fernbetrieb, Gerätewahl), prüft der Hook das zuletzt, bevor die Übertragung beginnt.
- **Er klingt so laut wie eine Antwort.** Ein einzelner kurzer Satz gerät dem Modell mal lauter, mal
  leiser. Der Dienst misst deshalb seine Lautheit (EBU R 128) und bringt ihn auf den Pegel, den
  Antworten mit dieser Stimme haben, um höchstens 6 dB nach oben oder unten. `SPRECHEN_LAUTER` und
  der Lautstärkeregler gelten wie sonst. Dafür rechnet der Dienst den Satz am Stück statt zu
  streamen: Der erste Ton kam im Median nach 2,1 s statt nach 1,3 s (gemessen am 22.12.2026 mit
  sieben Sätzen auf einem Mac mini M4 Pro).
- **Er ersetzt keine Antwort.** Die Sprechmarke am Ende bleibt Pflicht; fehlt sie, spricht der
  Stop-Hook den Ersatzsatz. Trägt eine Nachricht beide Marken, klingt nur die Sprechmarke.
- **Stumm und `/sprechen aus` gelten auch hier**, ebenso `/sprechen datei`. Im Verlauf steht der
  Satz mit; `nochmal --ganz` ohne Nummer übergeht ihn.
- **Die Nachricht muss kurz sein**, Text und Marke zusammen unter 200 Zeichen. Längerer Text vor
  einem Werkzeugaufruf kommt bei Claude Code nur als Zusammenfassung an, und die Marke fehlt darin
  (gemessen am 22.12.2026 an Transkripten aus acht Tagen und in T3 Code mit Claude Code 2.1.353).
- **Subagenten sprechen keine Zwischensätze:** Ihr Text löst MessageDisplay nicht aus.
- **Im Terminal** muss die Marke in einer Zeile stehen, weil der Hook dort Zeile für Zeile läuft.

## Laute: Lachen, Seufzen, Hm

Hat eine Stimme aufgenommene Laute ([README](../../README.md), „Eigene Stimme“), spielt der Dienst
sie an jeder Stelle einer Sprechmarke oder eines Zwischensatzes. Der Laut steht als ein Wort in
eckigen Klammern:

```
<!-- sprechen: Der Test ist grün. [lachen] Es lag wirklich nur an einem Komma. -->
```

- **Der Name ist der Dateiname ohne Nummer.** Groß- und Kleinschreibung zählen nicht, `[gähnen]`
  findet auch `gaehnen_1.wav`. Die mitgelieferten Stimmen haben keine Laute.
- **Fehlt der Laut, entfällt die Klammer** samt überzähligem Leerzeichen, und der Satz klingt am
  Stück. Das gilt für jedes einzelne Wort in eckigen Klammern. Zahlen (`[1]`), mehrere Wörter und
  Links bleiben im Text.
- **Am besten steht er zwischen zwei Sätzen oder an einem Komma.** Mitten im Satz rechnet das
  Modell beide Hälften einzeln, und jede bekommt ihre eigene Satzmelodie.
- **Kurze Satzteile kosten Zeit.** Ein Teil unter 20 Zeichen neben einem Laut („Ach, [seufzen] …“)
  bliebe allein oft stumm. Der Dienst rechnet ihn deshalb mit einem Füllsatz dahinter und schneidet
  den in der Pause ab; das dauert rund eine Sekunde (Mac mini M4 Pro).
- **Kein einzelner Ausruf direkt danach.** Beginnt ein Satz mit einem Namen und Ausrufezeichen
  („Anna! Stell dir vor, …“), rutscht die Stimme manchmal hoch und klingt fremd, auch ohne Laut
  davor: in 4 von 17 Läufen mit einer Stimme, mit Komma statt Ausrufezeichen in keinem von 12
  (23.12.2026).
- **Mehrere Aufnahmen unterscheidet der Dienst nach Dateien.** Liegt dieselbe Aufnahme unter zwei
  Nummern, kommt sie öfter dran, kann dann aber zweimal hintereinander klingen.
- **Das Tempo gilt nicht für den Laut**, `SPRECHEN_LAUTER` und der Lautstärkeregler schon.
- **In einer Rückfrage und bei `nochmal --ganz`** ist ein Wort in Klammern gewöhnlicher Text und
  wird ohne die Klammern gelesen.
- **Im Fernbetrieb** liegen die Aufnahmen auf dem Rechner, der rechnet.

## Ernster Tonfall

Vor einem Fehlschlag oder einer Warnung schreibt Claude `[ernst]` in die Sprechmarke. Der Dienst
bildet diesen einen Satz dann aus einer ernst gesprochenen Aufnahme derselben Stimme, der nächste
klingt wieder normal:

```
<!-- sprechen: [ernst] Der Release ist gescheitert. Die Ursache steht im Text. -->
```

- **Mitgeliefert ist die Aufnahme für `kollegin-jung`.** Bei den übrigen Stimmen entfällt die
  Klammer, und der Satz klingt wie ohne sie. Eine eigene Stimme bekommt den Tonfall mit
  `<name>/ernst.wav` und `ernst.txt` ([README](../../README.md), „Zusatzreferenzen“).
- **Der Unterschied ist eine Nuance.** Mit `kollegin-jung` sank der Grundton im Mittel von 202 auf
  188 Hz und der Tonhöhenumfang von 11,2 auf 8,0 Halbtöne (vier Sätze, je vier Läufe, 01.01.2027).
  Eine ebenso erzeugte frohe Aufnahme klang nach diesen Werten nicht froher und fehlt deshalb.
- **Nur am Satzanfang.** Mitten im Satz entfällt die Klammer. In einem Zwischensatz wirkt sie nicht.
- **Apps zeigen sie nicht:** In der Zitatzeile aus „Sprechmarke in Apps zeigen“ fehlt `[ernst]`.
  Der Verlauf zeigt sie.
- **Ob sie ankam,** steht in der Endzeile `Auftrag:` des Protokolls unter `haltungen`.

## Andere Töne dämpfen

Nur mit der Mac-App, standardmäßig aus. Eingeschaltet im Menü der App („Andere Töne dämpfen“)
oder mit `claude_sprechen.py daempfen an`; der Regler „Andere Töne“ oder `daempfung 0` bis
`daempfung 100` sagt, wie laut andere Programme bleiben, solange Stimmwerk spricht (Vorgabe 50,
rund 12 dB leiser). Beides gilt nur für das Gerät, auf dem die Dateien liegen, und dort für alles,
was unter der Sperre des Players klingt: eigene Antworten, Antworten anderer Rechner und Nochmal.
Wie die App dämpft, steht in [app/README.md](../../app/README.md). Solange SoundSource läuft,
dämpft die Wache über dessen Regler, aber nur mit ausgeschalteten Live-Aktivitäten für
Kurzbefehle (ab macOS 27.3, Grund ebenda); sonst ruht das Dämpfen. `daempfen kurzbefehle` richtet
die beiden Kurzbefehle dafür ein; solange das Dämpfen ruht, richtet es nichts ein und sagt warum.
Hat die Wache dort Programme gedämpft, stellt `daempfen aus` sie zurück, wenn keine Wache läuft,
sonst die Wache. Ohne laufende App, unter Linux und unter Windows dämpft nichts.

## Vorrat fester Ansagen

Standardmäßig an. Rückfragen, Freigaben, Abbrüche und der Ersatzsatz ohne Marke bestehen aus
wenigen festen Sätzen, etwa „Claude wartet auf deine Freigabe für einen Befehl:“. Der Hook gibt
den festen Teil mit (`sprechen.sh --fest`), der Dienst rechnet ihn einmal, prüft die Aufnahme
und legt sie ab; danach klingt er ohne Rechnen. Bei einer Freigabe mit Beschreibung kommt der
Anfang aus dem Vorrat, die Beschreibung rechnet der Dienst, während der Anfang klingt.

- **Prüfung vor dem Ablegen:** Qwen3-TTS spricht jeden Satz etwas anders, und rund jede vierte
  Aufnahme endete am 07.12.2026 mitten im letzten Laut (11 von 50). Solche Aufnahmen und welche,
  deren Dauer nicht zum Text passt, kommen nicht in den Vorrat; der Satz wird beim nächsten Mal
  neu gerechnet. Eine falsche Betonung erkennt die Prüfung nicht.
- **Neu vertont** wird von selbst nach 30 Tagen, nach einem Wechsel von Stimme, Tempo, Lautheit
  (`SPRECHEN_LAUTER`) oder der Version von mlx-audio. Von Hand: `claude_sprechen.py vorrat
  letzte-neu` löscht die zuletzt gespielte Aufnahme, `vorrat leeren` alle; in der Mac-App
  „Gesprächsmodus“ > „Feste Ansagen“.
- **Ausschalten:** `claude_sprechen.py vorrat aus` oder der Schalter „Vorrätig halten“ in der
  App; das ist die Datei `~/.cache/stimmwerk/vorrat-aus`. Aus klingt alles wie ohne Vorrat.
- **Ort:** `~/Library/Caches/stimmwerk/vorrat/` auf dem Mac, `~/.cache/stimmwerk/vorrat/` unter
  Linux, auf dem Gerät, das rechnet. Je Aufnahme eine WAV-Datei von rund 300 KB.
- **Wann er nichts bringt:** im Fernbetrieb (`SPRECHEN_ENTFERNT`), denn ein älteres `sprechen.sh`
  auf dem rechnenden Rechner kennte `--fest` nicht; unter Windows; bei einer Beschreibung unter
  20 Zeichen, die bleibt mit dem Anfang ein Stück wie bisher. Steht vor dem festen Teil eine
  Marke, wird sie zuerst gerechnet; der feste Teil spart dann nur seine eigene Rechenzeit.

## Pause bei belegtem Mikrofon

Nur unter macOS ab 14.2, standardmäßig aus. Eingeschaltet mit
`python3 <REPO>/integrationen/claude-code/claude_sprechen.py mikrofon an` oder im Menü der Mac-App
(„Pause bei Mikrofon“); `mikrofon aus` schaltet ab, ohne Argument liest es den Stand, mit
`--json` als `{"mikrofon": true}`. Der Schalter ist die Datei `~/.cache/stimmwerk/mikrofon` und
gilt nur für das Gerät, auf dem er liegt. Wo die Abfrage nicht geht, lehnt `mikrofon an` mit
Exit 1 ab.

Solange er liegt, hält der Sprechdienst an, wenn ein anderes Programm das Mikrofon benutzt:
Telefonat, Meeting, Diktat. Die Stimme blendet binnen rund einer Sekunde aus, auch wenn die
Antwort noch gerechnet wird, und in ein Gespräch, das schon läuft, kommt kein Satz. Drei Sekunden
nach dem Ende spricht der Dienst mit dem angefangenen Satz von vorn weiter. Während der Pause hält
er die Sperre des Players: Auch Antworten anderer Rechner, die hier spielen sollen, warten, und
eine, die gerade spielt, bricht ab; ihr Text steht im Verlauf.

**Woran der Dienst es merkt:** Alle 0,25 s fragt er Core Audio, ob ein Gerät mit Eingang läuft
(rund 2 ms). Läuft eines, fragt er höchstens alle 2 s, welche Programme aufnehmen (60 bis 600 ms,
je nach Zahl der Programme mit Ton); zwei Treffer im Abstand von einer halben Sekunde halten an.
Ein Kopfhörer mit Mikrofon, auf dem nur abgespielt wird, hält nicht an. Gefragt wird nur, solange
der Dienst etwas zu tun hat oder vor weniger als einer Minute hatte. Gesehen am 03.12.2026 mit
dem Diktat von macOS (`corespeechd`), `/voice` in Claude Code, dem Diktat in T3 Code, Sprachmemos,
Meetings im Browser (Edge, DuckDuckGo als `com.apple.WebKit.GPU`) und AirPods.

**Ausnahmen:** Programme, die das Mikrofon dauerhaft halten, ohne dass jemand spricht, kommen mit
`einstellen SPRECHEN_MIKROFON_IGNORIEREN='<Bundle-ID> <Bundle-ID>'` auf die Liste; die Bundle-ID
nennt `pruefen` oder `python3 <REPO>/werkzeuge/mikrofon.py`. Der Wert gilt nur aus der
Einstellungsdatei, und der Dienst liest ihn bei jeder Abfrage neu. `com.rogueamoeba.arkaudiod`
(Audio Hijack, Loopback, SoundSource) zählt nie.

**Grenzen:**
- Ein Gerät, das nur abspielt (Gerätewahl oder Fernbetrieb ohne eigenen Dienst), hält nicht an;
  dort fragt niemand. Ebenso ein Player, der hier spielt, dessen Ton aber ein anderer Rechner
  gerechnet hat, solange die Pause nicht schon läuft.
- Während der Pause wartet die ganze Warteschlange, auch Antworten, die hier nie klingen
  (`/sprechen datei`, Antworten für ein anderes Gerät), und „Nochmal“ lehnt ab.
  Antworten, die länger als 5 Minuten warten, verfallen, Rückfragen nach 30 Minuten, Antworten für
  ein anderes Gerät nach zwei bis drei. Sie gelten als verpasst, `nachhoeren` spielt sie.
- Ein anderer Rechner, dessen Player auf die Sperre wartet, gibt nach seiner eigenen Frist auf,
  rund zwei bis drei Minuten. Endet die Pause knapp davor, bricht die Antwort mitten im Satz ab.
- Wird ein Auftrag für ein anderes Gerät beim Beginn der Pause gerade gerechnet, rechnet er
  weiter; reichen die Puffer von ssh nicht, bricht er nach 120 s ab.
- Ein Anruf über das iPhone am Mac ist noch nicht gemessen. Meldet ein Gerät seinen Lauf nicht,
  merkt der Dienst nichts; ohne laufendes Gerät fragt er die Programme nicht, weil `corespeechd`
  bei „Hey Siri“ den Eingang dauerhaft hält.
- Hängt Core Audio (gesehen nach dem Trennen von AirPods), endet die Pause nach 5 s ohne Antwort,
  und der Dienst spricht ohne Abfrage weiter.

## Pause von Hand

`python3 <REPO>/integrationen/claude-code/claude_sprechen.py taste-pause` oder „Pause“ im Menü der
Mac-App hält an, was der Sprechdienst dieses Geräts spielt und was bei ihm wartet. Derselbe Befehl
oder „Weiter“ spricht mit dem angefangenen Satz von vorn weiter. Wartet eine Rückfrage, kommt sie
zuerst. Aus einem Terminal geht es auch mit `./sprechen.sh --pause` und `--weiter`; `--json` dazu
gibt `pause`, `grund` und `fehler` für ein Skript aus.

- Klingt und wartet nichts, sagt der Befehl das und schaltet nichts. Ebenso, wenn hier gerade ein
  anderer Rechner oder „Nochmal“ spielt: Dessen Ton liegt schon im Player.
- Stopp und „Psst“ verwerfen in der Pause die angehaltene Antwort. Die Pause bleibt, sonst spräche
  sofort die nächste Sitzung los. Stumm verwirft alles, was wartet, und beendet die Pause. Was dabei
  verworfen wird, gilt als verpasst.
- Nach 30 Minuten endet eine vergessene Pause. Die wartenden Antworten verfallen dann und gelten als
  verpasst. Je Sitzung klingt nur die jüngste offene Rückfrage oder Freigabe, die eines Subagenten
  getrennt von der des Hauptfadens.
- Auch Antworten, die dieses Gerät für ein anderes rechnet, warten. Nach zwei bis drei Minuten
  verfallen sie und stehen im Verlauf der sendenden Sitzung als verpasst.
- „Nochmal“ und `nachhoeren` lehnen in der Pause ab. Beginnt sie, während das Nachhören läuft, geht
  es danach weiter.
- `./sprechen.sh --beenden` verwirft die Pause samt allem, was wartet.
- Die Pause gibt es nur, wo der Dienst selbst spielt, also nicht auf einem Gerät, das nur abspielt,
  und nicht unter Windows. Die Medientaste der Tastatur steuert weiter die Musik.

## Nur mit Kopfhörer

`python3 <REPO>/integrationen/claude-code/claude_sprechen.py kopfhoerer an` oder „Nur mit Kopfhörer
sprechen“ in der Mac-App (nur macOS, ab Werk aus). Solange der Schalter an ist, klingt auf diesem Mac
nur etwas, wenn der Ton auf einem Kopfhörer landet. Sonst bleibt alles still, auch Rückfragen und
Freigaben. Was still blieb, gilt als verpasst und lässt sich nachhören. `kopfhoerer` ohne Angabe nennt
den Stand und das Ausgabegerät, mit `--json` für die Mac-App.

- Der Schalter ist die Datei `~/.cache/stimmwerk/nur-kopfhoerer` und gilt nur für das Gerät, auf dem er
  liegt. Er wirkt ab der nächsten Antwort, was schon klingt, spielt zu Ende.
- Es zählt das Gerät, das macOS als Ausgabe benutzt, nicht, ob irgendwo ein Kopfhörer steckt. Als
  Kopfhörer gilt, was sich bei Core Audio so meldet. Geprüft sind AirPods Pro und ein Kabel in der
  Buchse eines Mac mini (macOS 27.3, 29.12.2026). Bluetooth allein genügt nicht, auch Lautsprecher und
  Autos nutzen es.
- Meldet sich dein Kopfhörer nicht als solcher, wähle ihn als Ausgabe und bestätige ihn mit `kopfhoerer
  geraet-an` oder in der Mac-App mit „… ist ein Kopfhörer“; `geraet-aus` nimmt es zurück. Die Liste liegt
  mit Rechten 600 in `~/.cache/stimmwerk/kopfhoerer-geraete`, bei Bluetooth enthält sie die Adresse des
  Geräts.
- Trennst du den Kopfhörer mitten in der Antwort, wandert der Ton nicht auf den Lautsprecher. Die Antwort
  endet und gilt als verpasst.
- Lässt sich das Ausgabegerät nicht bestimmen, bleibt es still.

**Grenzen:**

- Liegen AirPods neben dem Ohr, bleiben sie verbunden, und die Antwort klingt in ihnen. Auch im
  geschlossenen Etui sprechen sie noch weiter, bis macOS sie trennt. Klingt sie dort zu Ende, gilt sie als
  gespielt.
- SoundSource kann Stimmwerk auf ein anderes Gerät umleiten. Das sieht der Schalter nicht, `pruefen` weist
  darauf hin.
- Antworten, die ein anderer Rechner über ssh hierher spielt, prüft dieses Gerät nur, wenn der Rechner
  einen Stand mit dem Schalter hat. Ein älterer spielt trotzdem. Nötig sind hier `python3` und `ffmpeg`
  oder die Mac-App, mit `ffplay` allein bleibt es still.
- Auf einem MacBook ist der Schalter noch nicht geprüft.

**Der Dienst folgt dem Ausgabegerät**, auch ohne den Schalter: Verbindest du AirPods oder wählst in macOS
eine andere Ausgabe, spricht er die nächste Antwort dort. Eine laufende bleibt, wo sie ist. Mit
`SPRECHEN_AUSGABE` bleibt er bei dem Gerät, das dort steht.

## Verlauf: frühere Antworten noch einmal

Der Stop-Hook und die Ansagen beim Warten schreiben den Text jeder Sprechmarke in einen Verlauf,
bevor sie ein Gerät wählen. Im Verlauf steht deshalb auch, was nicht klang: bei stummem Gerät, wenn kein
Gerät in Benutzung war oder wenn die Antwort auf einem anderen Gerät der Gerätewahl lief. Solche
Einträge tragen den Vermerk „nicht gespielt“, eine Antwort aus einem stummen Projekt den Vermerk
„Projekt stumm“. Rechnet der Mac im Fernbetrieb für ein anderes Gerät
(`SPRECHEN_ENTFERNT` dort), schreibt er dessen Antworten zusätzlich in seinen eigenen Verlauf, mit
dem Projekt aus der Ansage „Aus …“. Das andere Gerät braucht dafür kein Update, ohne Ansage
(`SPRECHEN_ANSAGE=0` dort) fehlt nur das Projekt. Vertont das andere Gerät einen Eintrag seines
Verlaufs neu (`nochmal N`), legt der Mac dafür keinen neuen an. Antworten, die dort still
blieben, rechnet der Mac nicht und kennt sie deshalb nicht. Feste Sätze wie „Claude wartet auf deine Freigabe.“
kommen nicht hinein. Der Ersatzsatz einer Antwort ohne Marke kommt hinein, damit sich gerade
diese Antwort ganz vorlesen lässt. Ebenso ein fester Satz, der wegen Solo still bleibt: Er ist
dann der einzige Hinweis, dass ein Projekt auf dich wartet.

**Ganze Antwort.** Der Stop-Hook schreibt zur Marke die ganze Antwort in den Eintrag, auch bei
einem stummen Projekt und nach einer Rückfrage, deren Marke schon klang. Nicht für den Zug von
`/sprechen ganz`, dessen Antwort nur aus einem Satz besteht, und nicht für Aufträge anderer
Geräte: Deren ganze Antwort liegt im Verlauf des Geräts, auf dem die Sitzung lief.
`nochmal --ganz` bereitet sie zum Hören auf: ohne Sprechmarke und Codeblöcke („Ein Codeblock
steht im Text.“), Tabellen bis acht Zeilen als Sätze (größere nur genannt), Listen und
Überschriften als Sätze. Von Inline-Code bleiben Wörter, von Pfaden der letzte Teil; Befehle,
Hashes und Ausdrücke mit Sonderzeichen fallen weg, im Satz bleibt dort eine Lücke. Gelesen werden
höchstens rund 600 Wörter, etwa vier Minuten, danach „Der Rest steht im Text.“; ab 300 Wörtern
nennt ein Satz vorab die Dauer. In der Mac-App wird mit ⌥ jeder Eintrag im Menü „Verlauf“ zu
„ganz vorlesen“, oder zu „nur Kurzfassung“, wo die ganze Antwort fehlt.

| Befehl | Wirkung |
|---|---|
| `claude_sprechen.py verlauf` | listet die Einträge, neueste zuerst, mit Nummer, Zeit, Projekt und Textanfang; „+“ hinter der Nummer heißt: ganze Antwort da |
| `claude_sprechen.py verlauf --json [--anzahl N]` | dasselbe als eine JSON-Zeile, für die Mac-App, mit dem Feld `ganz` |
| `claude_sprechen.py nochmal N` | vertont Eintrag N neu (1 ist der neueste) |
| `claude_sprechen.py nochmal --kennung ID` | vertont den Eintrag mit dieser Kennung neu |
| `claude_sprechen.py nochmal --ganz [N \| --kennung ID]` | liest die ganze Antwort des Eintrags vor, ohne N die des neuesten; fehlt sie dort, sagt der Befehl das, statt eine ältere zu nehmen |
| `claude_sprechen.py nachhoeren [--json]` | spielt die verpassten Antworten, siehe unten; mit `--json` nur die Liste |
| `claude_sprechen.py nachhoeren --ab N \| --ab-kennung ID` | spielt alle Antworten von diesem Eintrag bis zum neuesten, auch schon gehörte, siehe unten |
| `claude_sprechen.py verlauf --loeschen` | löscht den ganzen Verlauf |

Abgespielt wird nicht der Ton von damals, sondern der Text neu vertont: mit der Stimme des
Eintrags, Tempo und Lautstärke wie jetzt eingestellt. `nochmal` sagt das Projekt nicht an,
`nachhoeren` schon. Qwen3-TTS spricht
nie zweimal gleich, die Wiederholung ist also inhaltlich gleich, aber nicht wortgleich betont.
Eine abgebrochene Antwort kommt so ganz. Gespielt wird über die Gerätewahl wie eine Antwort, also
auf dem Gerät, das zuletzt benutzt wurde, und das ist bei einem Klick im Menü dieses. Ein Stumm
gilt auch hier, Stoppwort und `taste-stopp` brechen ab. Unter Windows geht der Verlauf ebenso, nur
`nochmal` ohne Argument nicht.

**Verpasstes nachhören.** `nachhoeren` spielt je Sitzung die letzte Antwort, wenn sie still blieb,
weil kein Gerät in Benutzung, das Gerät stumm oder kein Kopfhörer da war, oder wenn sie in einer Pause verfiel. Die
älteste kommt zuerst, vor jeder steht „Aus Projekt X.“, vor der ersten auch die Anzahl.

- Eine Sitzung fällt heraus, sobald du dort etwas eingegeben oder eine neuere Antwort gehört hast,
  ebenso nach zwölf Stunden. Im Verlauf steht die Antwort weiter.
- Projekte, die du stumm geschaltet oder per Solo ausgeblendet hast, bleiben aus. Der Befehl und der
  Tooltip in der Mac-App nennen, wie viele das sind.
- Stopp, „Psst“ und Stumm beenden das Nachhören ganz. Nur was zu Ende klang, gilt danach als gehört.
- Es fehlt, was auf einem anderen Rechner verpasst wurde, denn das steht nur in dessen Verlauf. Es
  fehlen auch Antworten ohne Sprechmarke und die Ansagen von Rückfragen und Freigaben.

**Alles ab einer Stelle.** Wer nur kurz weg war, findet unter „Verpasstes nachhören“ nichts: Bis
`SPRECHEN_LEERLAUF` (30 Minuten) gilt das Gerät als benutzt, und die Antworten klangen im leeren
Raum. `nachhoeren --ab N` spielt deshalb alles von Eintrag N (Nummer aus `verlauf`) bis zu dem, der
beim Start der neueste war, die ältesten zuerst, auch schon Gehörtes. In der Mac-App steht das im Menü
„Verlauf“ unter „Alles abspielen ab …“. Was währenddessen dazukommt, spricht wie sonst von selbst.

- Vor der ersten Antwort steht die Anzahl. „Aus Projekt X.“ kommt nur dazu, wenn das Projekt wechselt.
- Zwischensätze und die Ansagen von Rückfragen, Freigaben und Abbrüchen bleiben aus. Zwischensätze,
  die der Mac bis v0.62.1 für ein anderes Gerät gerechnet hat, sind im Verlauf nicht gekennzeichnet
  und klingen mit.
- Stumme und per Solo ausgeblendete Projekte bleiben aus, der Befehl nennt ihre Zahl. Gibt es ab der
  Stelle sonst nichts zu spielen, endet er mit Exit 1.
- Stopp, „Psst“ und Stumm beenden alles, und es läuft höchstens ein Nachhören oder Abspielen zugleich.

Der Verlauf liegt in `~/.cache/stimmwerk/verlauf/` auf dem Rechner, auf dem Claude Code läuft,
eine Datei je Antwort mit Rechten 600, der Ordner mit 700. Was älter als sieben Tage ist, löscht
das nächste Schreiben. Gemessen am 05.12.2026 waren es 877 Einträge in sieben Tagen, 3,5 MB auf
der Platte, weil jede Datei mindestens einen Block belegt; mit der ganzen Antwort (im Median rund
1,6 KB) wird es etwas mehr. Die Texte sind Antworten von Claude aus deinen Projekten, die ganze
Antwort so, wie sie auch im Transkript steht. Sie verlassen den Rechner nicht, eine Sicherung wie Time Machine
nimmt sie aber mit, solange `~/.cache` darin eingeschlossen ist. Was sonst auf der Platte liegt und
wer es lesen kann, steht in [SECURITY.md](../../SECURITY.md).

## Am Handy: Datei statt Ton (`/sprechen datei`)

Ein Handy erreicht der Hook nicht, es hat kein ssh. Manche Oberflächen spielen aber eine
Audiodatei ab, die in der Antwort eingebettet ist; T3 Code zeigt eine Markdown-Einbettung auf
eigener Zeile als Player, auf dem iPhone seit Version 2.2.0 (28.10.2026), gestartet per Tippen.
`/sprechen datei` schaltet dafür um: Claude ruft vor jeder Antwort `sprechen.sh --datei` auf,
das die gesprochene Fassung als MP3 unter `~/Library/Caches/stimmwerk/dateien/` ablegt (unter
Linux `~/.cache/stimmwerk/dateien/`; auf einem Gerät ohne MLX siehe unten) und den Pfad ausgibt, und bettet die Datei am Ende der
Antwort ein. Eine Sprechmarke gibt es in diesem Modus nicht, der Stop-Hook bleibt still, auch
wenn doch eine Marke dasteht. Der Modus
übersteht das Kompaktieren (Datei je Sitzung, oben unter „Einrichten“). MP3-Dateien älter als
sieben Tage löscht der nächste Aufruf; ältere Antworten zeigen dann keinen Player mehr.

Auf einem Mac mit Apple Silicon oder unter Linux mit NVIDIA-Karte rechnet der Sprechdienst dort,
wo Claude Code läuft. In einer
Sandbox braucht `sprechen.sh` eine Ausnahme, weil Metal dort fehlt; der feste Ablageordner sorgt
dafür, dass der Aufruf mit Ausnahme nirgendwo sonst schreibt. Gemessen am 27.11.2026: rund drei
Sekunden für zwei Sätze bei geladenem Modell.

**Ohne MLX**, etwa auf einem Linux-Server ohne NVIDIA-Karte: Fehlt die Umgebung (`.venv`), gibt
`sprechen.sh --datei` an `claude_sprechen.py datei` weiter. Der Aufruf in `sprechen.md` bleibt
so auf jedem Gerät derselbe. `datei` holt den Ton wie der Fernbetrieb mit `sprechen.sh --liefern`
über ssh vom Rechner aus `SPRECHEN_ENTFERNT` und legt ihn hier ab: als MP3, wenn `ffmpeg` da ist,
sonst als WAV (24 kHz, mono, 16 Bit). Die WAV spielt T3 Code auf dem Handy ebenso ab (geprüft am
28.11.2026). Ablage unter `${XDG_CACHE_HOME:-~/.cache}/stimmwerk/dateien/`, auf macOS
wie beim Dienst, mit derselben Frist von sieben Tagen. Stimme, Tempo und Anhebung kommen aus den
Optionen, sonst wie beim Stop-Hook aus `SPRECHEN_STIMME`, `SPRECHEN_TEMPO` und `SPRECHEN_LAUTER`.
Diese Variablen, `SPRECHEN_ENTFERNT` und `SPRECHEN_ENTFERNT_REPO` gelten wie im Stop-Hook: eine
echte Umgebungsvariable zuerst, dann das Präfix vor dem Stop-Hook in `settings.json`, dann env
dort, zuletzt die Einstellungsdatei. `datei` liest das Präfix selbst, weil Claude den Befehl über
Bash aufruft und dort das Präfix fehlt. ssh muss aus der Shell von Claude Code
hinausdürfen; in einer Sandbox braucht der Aufruf eine Ausnahme wie `sprechen.sh` auf dem Mac.

Fehler meldet `datei` als einen Satz auf stderr mit Exit 1, die Hooks enden weiter immer mit 0:

| Meldung | Bedeutung |
|---|---|
| `Kein Rechner zum Rechnen: SPRECHEN_ENTFERNT fehlt …` | Auf diesem Gerät ist kein rechnender Rechner eingetragen; auf einem Gerät, das selbst rechnen kann, fehlt stattdessen die Umgebung (`./einrichten.sh`) |
| `Kein Ton von <ziel>: <letzte Zeile von ssh>` | ssh scheiterte, oder der Dienst dort meldete einen Fehler, etwa „Dienst nicht erreichbar“ |
| `<ziel> lieferte nach <n> s keinen vollständigen Ton` | Frist wie bei der Wiedergabe überschritten |

## Einrichtung prüfen

```bash
python3 <REPO>/integrationen/claude-code/claude_sprechen.py pruefen
```

Auf jedem Gerät im Terminal, nicht aus einer Sandbox (dort scheitern ssh und der Socket des
Dienstes). Der Befehl liest die Hook-Einträge aus `~/.claude/settings.json` und rechnet mit den
Variablen, die der Stop-Hook sieht: die Umgebung des Terminals, darüber die `SPRECHEN_*`-Variablen
unter `env`, darüber die vor dem Befehl des Stop-Hooks. Je Zeile meldet er:

| Bereich | Inhalt |
|---|---|
| `Hooks` | welche Ereignisse dieses Skript aufrufen, Stop und UserPromptSubmit sind Pflicht; dazu Variablen, die zwischen den Hooks abweichen (siehe unten), Hooks, deren Python oder Skript es nicht gibt, mehrere eingetragene Installationen, doppelte Einträge und Hooks von voicemill daneben (dann spräche jede Antwort doppelt) |
| `Command` | nur unter Windows und nur als Fehler: `/sprechen` ist eine ältere Kopie, `eintragen` erneuert sie |
| `Variable` | die Einstellungen, mit denen der Stop-Hook läuft |
| `Tempo` | nur als Fehler: `SPRECHEN_TEMPO` ist keine Zahl von 0.5 bis 2.0, jede Antwort scheitert |
| `Version` | Stand dieses Klons (`git describe`), in der Mac-App aus der Datei `VERSION` |
| `Rechnen` | mit `SPRECHEN_ENTFERNT`: ob ssh antwortet, Stand des Klons dort und Zustand des Dienstes; sonst der Dienst hier. `aus` ist kein Fehler, der erste Auftrag startet ihn |
| `Player` | im Fernbetrieb der Player hier |
| `Gerät` | je Gerät aus `SPRECHEN_GERAETE`: Leerlaufzeit und Player, oder dass ssh nicht antwortet. Ein schlafendes Gerät ist nur ein Hinweis, solange ein anderes antwortet |
| `Stumm` | als Hinweis jedes stumme Gerät, seit wann und bis wann, und eine abgelaufene Frist, deren Datei noch liegt; als Hinweis jedes stumme Projekt mit Frist (nur auf dem Gerät, das rechnet), als Fehler eine unlesbare `stumm-projekte`; als Hinweis ein laufendes Solo mit Frist und Projekten, als Fehler eine unlesbare `solo-projekte`; als Fehler ein `SPRECHEN_STUMM_DAUER` in der Datei, das keine Dauer ist, als Hinweis eines in `settings.json`, wo es nicht gilt |
| `Lautstärke` | als Hinweis eine Lautstärke dieses Geräts unter 100 %, bei 0 % mit „also still“ |
| `Mikrofon` | nur mit `mikrofon an`: ob der Dienst hier gerade angehalten hat und von wem, sonst was `mikrofon.py` meldet; als Hinweis, wo die Pause nicht wirkt (kein eigener Dienst, kein macOS ab 14.2) oder ein laufender Dienst sie noch nicht kennt; als Fehler ein Kern ohne `mikrofon.py` |
| `Kopfhörer` | nur mit `kopfhoerer an`: das Ausgabegerät; als Hinweis, wenn es kein Kopfhörer oder nicht bestimmbar ist und deshalb alles still bleibt, wenn SoundSource läuft oder der laufende Dienst den Schalter noch nicht kennt; als Fehler ein Kern ohne `kopfhoerer.py` |
| `Ausreden` | nur als Hinweis: bei `ausreden aus`, dass Rückfragen und Freigaben laufende Antworten unterbrechen, oder dass der Schalter hier nicht wirkt, weil kein eigener Dienst spielt; bei `ausreden an`, dass der laufende Dienst älter ist und noch unterbricht |
| `Dämpfen` | nur mit `daempfen an`, als Hinweis: wie laut andere Töne beim Sprechen bleiben und ob die Mac-App gerade dämpft; ohne laufende Wache, dass es nur mit der App wirkt; bei laufendem SoundSource, dass es ruht und warum; außerhalb von macOS, dass es dort nicht geht |
| `Marke` | nur mit `marke an`: dass die Sprechmarke in Apps als Zitatzeile erscheint, als Hinweis, wenn der Hook MessageDisplay fehlt |
| `SoundSource` | auch ohne `daempfen an`, als Hinweis: Programme, die in SoundSource gedämpft gesichert sind, mit dem Wert davor, und wer sie zurückstellt; nach 30 Minuten ohne Erfolg, dass die Regler von Hand zu prüfen sind |

Verglichen wird je Variable zwischen den Hooks, die sie nutzen: `SPRECHEN_ENTFERNT` und
`SPRECHEN_ENTFERNT_REPO` zwischen Stop, StopFailure, UserPromptSubmit und den Ansagen beim Warten
(Notification, PreToolUse, PermissionRequest; der Prompt-Hook braucht sie für den Stopp auf dem
Mac), `SPRECHEN_GERAETE` und `SPRECHEN_LEERLAUF` zwischen Stop, StopFailure und den Ansagen. Weichen
sie ab, ist das ein Fehler. Weichen Stimme, Tempo oder Lautstärke zwischen Stop, StopFailure und den
Ansagen ab, ist das nur ein Hinweis. Ist die Ansage beim Warten nur zum Teil eingetragen, etwa nur
Notification, meldet `pruefen` das als Hinweis; `eintragen --ansage-warten` ergänzt die fehlenden
Hooks. Fehlt neben Stop der Hook StopFailure, etwa bei einer älteren Einrichtung, ist das
ebenfalls ein Hinweis; `eintragen` ergänzt ihn.

Fehlt etwas, steht `FEHLER:` in der Zeile, und der Befehl endet mit Exit 1; `Hinweis:` ändert den
Exit-Code nicht. `pruefen --json` gibt dasselbe als eine JSON-Zeile aus, mit `zeilen` (Bereich,
Stufe, Text), `kern` (dieses Skript) und `hooks_kern` (die Skripte, die `settings.json` aufruft; leer ohne
Einträge oder ohne Datei, `null`, wenn die Datei nicht lesbar ist).
Grenze: Hooks in den Einstellungen eines Projekts (`.claude/settings.json`) und in
`settings.local.json` liest `pruefen` nicht; stehen sie nur dort, meldet er sie als fehlend.

**Einstellungen setzen:** `claude_sprechen.py einstellen NAME=WERT` schreibt eine Zeile in die
Einstellungsdatei (siehe „Einstellungen“), lässt Kommentare und andere Zeilen stehen und meldet,
wenn `env` oder ein Präfix in `settings.json` den Wert überstimmt; `NAME=` ohne Wert entfernt die
Zeile. Ist die Datei ein Symlink, schreibt der Befehl ihr Ziel. Eine Stimme, die es nicht gibt,
ein Tempo außerhalb von 0.5 bis 2.0 und ein `SPRECHEN_STUMM_DAUER`, das keine Dauer von einer
Minute bis 24 Stunden ist, lehnt er mit Exit 1 ab. Mit `--json` nennt `gilt` den Wert, mit dem
der Stop-Hook danach läuft (Datei, darüber `env`, darüber das Präfix vor dem Stop-Hook; `null`,
wenn keines ihn setzt); danach setzt die Mac-App ihr Häkchen. Für `SPRECHEN_STUMM_DAUER` gilt
nur die Datei.

## Wartezeiten messen

Wie lange es vom Ereignis in Claude Code bis zum ersten Ton dauert, zerlegt jeder Auftrag selbst in
Glieder. Der Hook gibt ihm eine Kennung mit (Umgebung `SPRECHEN_KETTE`, an den Dienst als Feld
`kette`) und schreibt Zeitpunkte in Millisekunden:

- **`wiedergabe.log`:** eine Zeile `Kette:` des Hooks (stdin gelesen, Warten auf das Transkript
  samt Ausgang, Übergabe, bei einer Freigabe mit `aufruf`, ob der Hook ihren Aufruf fand:
  `gefunden`, `spaeter`, `keiner`, `mehrere` oder `marke`; `abgelehnt` steht dort nur, wenn eine
  Marke davor klang, sonst fehlt die Zeile `Kette:`; nach `spaeter` folgt eine Zeile
  `nachgereicht`; dazu `permission_mode`, der Modus der Sitzung), bei Gerätewahl eine des
  Hintergrundprozesses
  (Gerätewahl samt Art `wahl`: `sofort`, `alle` oder `frist`, Warten auf `wiedergabe.lock`, Aufruf
  von `sprechen.sh`, Weg), beim Weg über ein anderes Gerät eine weitere zum Ende. Text und Werte
  aus `tool_input` kommen nicht hinein, nur Name und Kennung des Werkzeugaufrufs.
- **`sprechdienst.log`:** je Auftrag eine Zeile `Eingang:` und genau eine Endzeile `Auftrag:` mit
  `grund` (fertig, abgebrochen, angehalten, still, gestoppt, abgeloest, verfallen, fehler) und
  den Zeitpunkten ab dem Eingang: Warteschlange, Mikrofon-Abfrage, Sperre des Players, erstes Stück gerechnet,
  Start des Players samt Grund und Pufferstand, erster hörbarer Ton am DAC (`ton_ms`) und die
  Stille am Anfang des Tons. Dazu `erstes_gestreamt`, die Rechenzeit je Sekunde Ton, nach der der
  Dienst über das Streaming entscheidet (`strom_faktor`), die Starts des Players (`starts`, mehr
  als einer heißt Unterlauf) und die Zeit ohne Ton danach (`luecken_ms`). `stimme` nennt je Satz die
  Ähnlichkeit mit der Aufnahme der Stimme, roh und ohne das Gemeinsame aller Stimmen, `stimme_fremd`
  dieselben Werte der verworfenen Fassungen. Wartet der Dienst auf
  das Ergebnis eines Aufrufs, steht im Eingang `beobachtet`; hat es die Ansage beendet, trägt die
  Endzeile `abgeloest` zusätzlich `erledigt`, und `ergebnis_ms` sagt, wann er es fand. Die Freigabe
  eines Subagenten trägt im Eingang `subagent`. Auch Aufträge ohne Kennung, etwa von anderen
  Geräten, bekommen beide Zeilen; so zeigt die Auswertung, hinter wem ein Auftrag wartete.

`werkzeuge/kette.py` verbindet beide und gibt je Glied und Ereignis Median und p90 aus, dazu den
Anteil der Glieder an den langsamsten 10 %, das erste Stück und die Unterläufe getrennt nach
Streaming und was nicht in die Zahlen eingeht. Über alle Eingänge im Dienst, auch die gelieferten
anderer Geräte, zeigt es die Wartezeit in der Schlange nach Verursacher (gewöhnlich, Vorrang,
geliefert; eigene oder fremde Sitzung; die Zeit bis zum Ende des Verursachers getrennt) und den
Rest der eigenen Ansage, der beim Eingang eines Auftrags derselben Sitzung noch klang:

```bash
.venv/bin/python werkzeuge/kette.py --seit 2026-12-08     # Tabelle
.venv/bin/python werkzeuge/kette.py --json                # maschinenlesbar
```

Es liest beide Protokolle samt den älteren Generationen (`.1` bis `.3`). Reicht `--seit` weiter
zurück als die früheste Zeile, sagt es das, weil die Zahlen sonst unvollständig wären, ohne es zu
zeigen.

Wo der Ton auf einem anderen Gerät klingt, endet die Messung beim Senden des ersten Stücks; ein
Dienst auf einem anderen Gerät schreibt sein eigenes Protokoll ohne die Kennung dieses Hooks.

## Fehlerbilder

| Fehlerbild | Ursache | Lösung |
|---|---|---|
| Lokale Antworten bleiben still, `pruefen` meldet „Tonausgabe gestört“, das Symbol der App trägt ein Ausrufezeichen | Der Dienst konnte für mehrere Aufträge in Folge keinen Stream öffnen, auch nicht nach einem Neustart von PortAudio: Das Ausgabegerät fehlt, oder Core Audio hängt. Gelieferte Aufträge anderer Geräte laufen weiter. Am 10.12.2026 blieb so jede lokale Antwort zwölf Stunden still (`PaErrorCode -9986`, davor `'!obj'`); damals gab es den Neustart noch nicht, der eine tote Gerätekennung behebt | Ausgabegerät prüfen; `./sprechen.sh --beenden` oder in der App mit ⌥ „Dienst beenden“, der nächste Auftrag startet ihn neu. Hängt schon der Neustart von PortAudio, startet der Dienst sich als Ganzes neu; hängt Core Audio selbst, nennt `pruefen` das in einer eigenen Meldung (unten) |
| Keine Antwort klingt mehr, `--status` meldet dauerhaft `"spricht": true` | Ein Aufruf an die Tonausgabe kam nicht zurück. In der Nacht zum 24.12.2026 blieben so neun Minuten lang alle Antworten still: Der Dienst brach einen Stream in dem Moment ab, in dem dieser von selbst endete, und zwei Threads warteten in Core Audio aufeinander | Der Dienst erkennt das und startet sich nach rund 10 s selbst neu, was wartete, klingt danach. `pruefen` nennt den Neustart und den Mitschnitt dazu. Bleibt es still: `/stimmwerk-debug` oder `./sprechen.sh --beenden` |
| Nichts zu hören, obwohl `sprechdienst.log` jeden Auftrag mit `audio_s` über 0 und `"abgebrochen": false` meldet | Die Tonausgabe des Macs hängt unterhalb von Stimmwerk. Am 07.12.2026 war es SoundSource: Music und Browser klangen, Python, `afplay` und Telegram blieben stumm, auch über den eingebauten Lautsprecher | SoundSource beenden und neu starten; danach klang der laufende Dienst ohne eigenen Neustart wieder. Gegenprobe: `afplay /System/Library/Sounds/Ping.aiff` |
| Der Anfang einer Ansage fehlt, vor allem kurz nach dem Start des Dienstes, obwohl `sprechdienst.log` den Auftrag mit `"grund": "fertig"` meldet | SoundSource schaltet den Ton jedes Programms stumm und spielt ihn selbst weiter. Bei einem neuen Prozess ging dabei der Anfang verloren, bis zu ganzen Tönen von 3 s (gemessen am 23.12.2026 über BlackHole, SoundSource 6.3.1, macOS 27.3) | In SoundSource unter Einstellungen > Audio das Programm ausschließen, aus dem der Dienst startet, etwa das Terminal oder T3 Code; danach kam jeder Ton aus T3 Code vollständig an. Lautstärke und Effekte aus SoundSource gelten für dieses Programm dann nicht mehr. Mit einem Dienst aus dem Terminal oder der Mac-App, der in SoundSource „python3.12“ heißt, ist der Ausschluss nicht erprobt |
| Keine Ansage, wenn Claude fragt oder auf eine Freigabe wartet | Hooks PreToolUse und PermissionRequest fehlen und die Freigabe kam vor Ablauf von rund sechs Sekunden, oder die Sitzung ist nicht im Gesprächsmodus | `pruefen`; den Grund nennen die Zeilen `Ansage … ohne Ton` und `Hinweis … ohne Ton` auf stderr der Hooks. Im Fernbetrieb brauchen sie dieselben Variablen wie der Stop-Hook |
| Eine Rückfrage oder Freigabe klingt erst nach einer langen Antwort einer anderen Sitzung | Antworten reden aus, das ist der Standard | „Stopp“ in der App beendet die Antwort; `ausreden aus` lässt Rückfragen künftig unterbrechen |
| Rückfragen unterbrechen laufende Antworten, obwohl „Antworten ausreden lassen“ an ist | Der laufende Dienst startete vor dem Update | `pruefen` (Zeile `Ausreden`); `./sprechen.sh --beenden`, der nächste Auftrag startet ihn neu |
| Rückfrage nur als „Claude hat eine Frage an dich.“ | PreToolUse-Hook fehlt, die Ansage wäre länger als 400 Zeichen, oder der Text sah nach Zugangsdaten aus (dann eine Zeile in `wiedergabe.log`) | `pruefen`, `eintragen --ansage-warten` |
| Kein Ton, wenn Claude am Nutzungslimit oder an einem Fehler der API stehen bleibt | StopFailure-Hook fehlt (ältere Einrichtung), derselbe Abbruch klang in den zehn Minuten davor schon, oder Claude läuft mit `claude -p` | `pruefen` (Hinweis), `eintragen`; die Zeilen `Abbruch durch Fehler …` in `wiedergabe.log` nennen den Grund |
| „Fertig, die Antwort steht im Text.“, obwohl eine Marke dasteht | Die Marke steht in Backticks, in einem Codeblock, in einem Zitat oder mitten im Text und gilt als Beispiel; oder ein Codeblock davor ist nicht geschlossen | Zeile `Sprechmarke nur als Beispiel` in `wiedergabe.log`; die Marke gehört allein auf die letzte Zeile |
| Ein Bot oder ein zeitgesteuerter Lauf spricht, oder seine Antworten enden mit `<!-- sprechen: … -->` | Der Dienst lädt die Einstellungen des Nutzers, und der SessionStart-Hook schaltet den Modus ein | `SPRECHEN_AUS=1` in der Umgebung des Dienstes, etwa `Environment=` in seiner systemd-Unit; danach den Dienst neu starten |
| Kein Ton, `./sprechen.sh --status` meldet `"zustand": "aus"` | Hooks fehlen oder greifen nicht | Hook-Einträge prüfen; Protokoll `~/Library/Logs/stimmwerk/sprechdienst.log` |
| `Modell nicht ladbar: … No Metal device available` | Der Dienst wurde aus einer Sandbox gestartet | Nichts weiter: Der nächste Auftrag ersetzt den Dienst. Kommt er wieder aus der Sandbox, den Dienst einmal im Terminal starten |
| `Modell nicht ladbar: … no CUDA-capable device is detected` (Linux) | Karte nicht sichtbar, etwa in einer Sandbox, in einem Container ohne Grafikkarte oder mit leerem `CUDA_VISIBLE_DEVICES` | `nvidia-smi` im selben Kontext prüfen; der nächste Auftrag startet den Dienst neu |
| `… out of memory` (Linux) | Die Grafikkarte ist voll, etwa weil `vorlesen.sh` und der Dienst gleichzeitig rechnen | Platz schaffen, dann erneut. Scheiterte das Laden, startet der nächste Auftrag den Dienst neu; scheitert ein laufender Dienst, vorher `./sprechen.sh --beenden` |
| Auf diesem Mac bleibt alles still, `pruefen` meldet „Core Audio antwortet seit … nicht“, `--status` nennt unter `core_audio` `"haengt": true` | Der Tondienst von macOS (coreaudiod) hängt. Am 24.12.2026 dauerte das von 01:47 bis 09:25 Uhr. Der Dienst fragt ihn in einem eigenen Prozess, sobald die Tonausgabe länger als 10 s zum Laden braucht oder als gestört gilt, und meldet den Hänger nach gut 45 s, bei Fehlern erst nach einer zweiten Probe | Antworten für andere Geräte laufen weiter. Hier warten Antworten 5 Minuten und Rückfragen 30, `--warten` endet mit Fehler. Ein Neustart des Dienstes hilft nicht. Zuerst nachsehen, ob macOS auf eine Erlaubnis wartet; sonst in der App „Core Audio neu starten …“ oder `sudo killall coreaudiod`, beides kappt laufende Anrufe und Aufnahmen. Nur wenn die Meldung bleibt: `sudo killall -9 coreaudiod`. Von selbst startet Stimmwerk Core Audio nie neu |
| Kein Ton, in `wiedergabe.log` steht `Antwort ohne Ton, sprechen.sh: …` | Der Dienst nahm die Antwort nicht an | Der Grund steht dahinter, etwa eine unbekannte Stimme; `pruefen` nennt falsche Einstellungen |
| Kein Ton, obwohl der Dienst läuft | Die Antwort trägt keine Sprechmarke | `/sprechen` erneut aufrufen |
| Ausgabe bricht mitten im Satz ab | Stoppwort, oder `SPRECHEN_UNTERBRECHEN=1` und eine neue Eingabe oder der Bericht eines Hintergrund-Agenten in derselben Sitzung | gewollt beim Stoppwort; sonst `SPRECHEN_UNTERBRECHEN` entfernen |
| Die Stimme hängt dem Text hinterher | Mehrere Eingaben kurz hintereinander, die Antworten stehen in der Reihe | „Psst“ leert die Reihe der Sitzung |
| Die Sprechmarke steht sichtbar im Fenster | Das Terminal blendet HTML-Kommentare nicht aus | nur Darstellung; in Apps wie T3 Code ist sie unsichtbar, außer mit `marke an` |
| `marke an`, aber in T3 Code keine Zeile mit 🔊 | Hook MessageDisplay fehlt, Claude Code älter als 2.1.152, oder die Marke steht in einem Zitat oder nach einem offenen Kommentar | `pruefen` (Zeile `Marke`), `eintragen --anzeige` |
| Eine Marke `zwischendurch` bleibt still | Text und Marke zusammen über 200 Zeichen, Hook MessageDisplay fehlt, die Sitzung war schon weiter, oder die Marke steht nicht in einer Zeile | Abschnitt „Zwischensatz“; im Protokoll des Dienstes steht `"zwischen": true` und als `grund` `abgeloest` oder `verfallen` |
| Fernbetrieb: kein Ton | Mac nicht erreichbar, ssh fragt nach einem Passwort, oder kein Player gefunden | `wiedergabe.log` lesen; `echo "Das ist ein Satz vom Mac." \| ssh <MAC> '<REPO>/sprechen.sh --liefern -' \| <Player>` von Hand |
| Gerätewahl: Ton auf dem falschen Gerät oder keiner | Leerlaufzeiten anders als gedacht, Gerät antwortet nicht, alle über `SPRECHEN_LEERLAUF`, oder zwei Geräte zugleich benutzt (dann gilt das, das zuerst antwortet) | Zeilen `Gerätewahl:` in `wiedergabe.log` lesen, mit Leerlauf und Antwortzeit je Gerät; `Gerätewahl sofort verfehlt` nennt ein Gerät, das kürzer unbenutzt war als das sofort gewählte |
| `wiedergabe.log`: `Wiedergabe auf … abgebrochen (Obergrenze)`, `Player ssh endete mit 255` oder `sprechen.sh auf … nach dem Player nicht, beendet` | Das Gerät schlief während der Wiedergabe ein, oder die Verbindung brach ab. ssh gibt nach etwa 15 s auf, sonst endet die Wiedergabe spätestens an der Obergrenze (zwei Minuten plus eine Viertelsekunde je Zeichen) | nichts zu tun, die nächste Antwort spielt wieder; tritt es oft auf, Schlafeinstellungen des Geräts prüfen |
| Gerätewahl: Gerät gewählt, aber nichts zu hören | Der Player nimmt die Standardausgabe des Geräts, etwa einen Monitor statt der eingebauten Lautsprecher | Ausgabe am Gerät umstellen (macOS: Systemeinstellungen > Ton > Ausgabe) |
| Erster Ton kommt nicht früher, obwohl mlx-audio ab 0.6.4 installiert ist | Tempo nicht 1,0, erster Auftrag nach dem Laden, oder der Dienst rechnete zuletzt zu langsam | `SPRECHEN_TEMPO=1.0`; Zeile `Auftrag:` im Protokoll des Dienstes zeigt `erstes_gestreamt` und `strom_faktor` |
| Ein Satz klingt nach einer fremden Stimme | Der Vergleich mit der Stimme bemerkte es nicht, weil sie ihr zu ähnlich ist, erst mitten im Satz wechselte oder der Satz unter 1,5 s lang ist; oder die Stimme ist nach drei fremden Fassungen ausgenommen | Im Protokoll des Dienstes die Zeile `Auftrag:` lesen (`stimme`, `stimme_fremd`); steht dort „klingt auch nach 3 Fassungen fremd“, prüft `./sprechen.sh --beenden` ab dem nächsten Auftrag wieder |
| Streaming: kurze Lücken mitten im Satz | Der Dienst rechnet kaum schneller, als die Stimme spricht | `kette.py`, Zeilen `unterlauf` und Lücken; bleibt es dabei, ein anderes Tempo als 1,0 schaltet das Streaming ab |
| Windows, selbst gerechnet: Pausen zwischen den Sätzen | Die Karte rechnet langsamer, als der Ton klingt (`pruefen`, Zeile `Tempo`, Faktor unter 1,3) | hinnehmen, `SPRECHEN_TEMPO` senken oder Fernbetrieb |
| Windows, selbst gerechnet: `Rechnen hier: … aus` und kein Ton | Der Dienst startete nicht oder endete wegen eines Fehlers im Rechenweg | Protokoll `%USERPROFILE%\.local\state\stimmwerk\sprechdienst.log`; `./sprechen.sh --datei 'Test.'` in Git Bash zeigt den Fehler direkt |
| `/sprechen datei`: kein Player in der Antwort | Die Einbettung steht nicht allein auf ihrer Zeile, oder die Oberfläche spielt keine Einbettungen ab | Zeile prüfen; ältere T3-Code-Versionen auf dem iPhone zeigen „Image unavailable“ |

## Tests

```bash
.venv/bin/python -m unittest tests.test_claude_code -v
```

Die Tests starten den Dienst nicht. Sie ersetzen `sprechen.sh` durch ein Skript, das seine
Argumente mitschreibt, und laufen auch ohne MLX.
