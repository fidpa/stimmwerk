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
im `stimmen/` des Klons liegen. Den Atem senkt er ab wie der Klon; fehlen die Gewichte der
Atemerkennung (34 MB, geladen beim Start des Dienstes), meldet `pruefen` das.
Ffmpeg nutzt er wie der Klon, wenn es unter `/opt/homebrew/bin` liegt, sonst rechnet er das Tempo selbst (WSOLA in numpy).

## Bauen

```bash
app/bauen.sh                 # Bundle unter ~/Library/Caches/stimmwerk-bau/Stimmwerk.app
app/signieren.sh             # signieren, DMG, notarisieren, stapeln
app/signieren.sh --ohne-notar
app/bauen.sh --lock          # pakete.lock neu, nach einem geänderten Pin in requirements.txt
```

Braucht einen Mac mit Apple Silicon, uv und Xcode. Den Command Line Tools fehlt
`appintentsmetadataprocessor`, der die [Aktionen für Kurzbefehle](#aktionen-für-kurzbefehle)
beschreibt. Gebaut wird außerhalb des Repos (`STIMMWERK_BAU`), damit die Prüfungen vor einer Release das Bundle nicht
mitlesen.

| Datei | Aufgabe |
|---|---|
| `bauen.sh` | Python kopieren und ausdünnen, Pakete installieren, Kern kopieren (jede Datei mit Namen in `KERN_CODE`), Bytecode, Module des Kerns probeweise laden, Hülle, Metadaten der Aktionen, Info.plist, Prüfung |
| `aktionen_protokolle.json` | Protokolle von App Intents, deren Typen `swiftc` für die Metadaten mitschreibt |
| `signieren.sh` | jede Mach-O-Datei signieren, dann das Bundle; DMG; Notarisierung mit Frist |
| `bundle_pruefen.py` | Mach-O-Dateien finden; prüfen, dass nichts mehr als das Mindest-macOS verlangt, jede `.py` Bytecode hat, die Metadaten genau die Aktionen, Angaben und Auswahlwerte aus der Liste enthalten und der Dienst für markierten Text vollständig in Info.plist steht |
| `pakete.txt` | Namen der Pakete; die Versionen stehen in `../requirements.txt` |
| `icon.svg`, `icon.sh`, `icon.icns` | App-Icon: Orgelpfeifen wie in der Menüleiste; `icon.sh` erzeugt die eingecheckte `icon.icns` aus dem SVG (braucht `rsvg-convert`) |
| `pakete.lock` | alle Pakete samt Abhängigkeiten und Prüfsummen, erzeugt von `bauen.sh --lock` |
| `Info.plist` | Vorlage, `bauen.sh` setzt Name, Version und Mindest-macOS ein |
| `Quellen/Stimmwerk/` | Hülle in Swift |

## Die Hülle in Swift

Die Hülle hat keine eigene Logik für Hooks, Einstellungen oder Modelle. Jeder Menüpunkt und jeder
Schritt der Einrichtung ruft einen Befehl des Kerns auf und liest dessen JSON:

| Hülle | Befehl des Kerns |
|---|---|
| Einrichtung, Modelle | `werkzeuge/modelle.py pruefen --json`, `laden --json` |
| Einrichtung, Hörprobe; Menü „Probe sprechen“, „Dienst beenden“ (nur mit ⌥ beim Öffnen, wie „Protokoll öffnen“) | `sprechen.sh` |
| Einrichtung, Gesprächsmodus; Menü „Entfernen …“ | `claude_sprechen.py eintragen`, `austragen`, je mit `--json` |
| Menü „Stimme“ | `claude_sprechen.py einstellen SPRECHEN_STIMME=… --json` |
| Menü „Tempo“ | `claude_sprechen.py einstellen SPRECHEN_TEMPO=… --json` |
| Menü „Stumm“, „Stopp“, „Nochmal“ | `claude_sprechen.py taste-stumm`, `taste-stopp`, `nochmal` |
| Rechtsklick oder ⌃-Klick auf das Symbol | `claude_sprechen.py taste-stopp`, das Menü bleibt zu |
| Tastenkürzel | dieselben Befehle wie „Stopp“, „Pause“, „Nochmal“ und „Stumm“ im Menü; Anmeldung und Einstellungen ohne den Kern (`Tastenkuerzel.swift`) |
| Menü „Pause“ und „Weiter“ | `claude_sprechen.py taste-pause`; der Titel aus der Zustandsdatei des Dienstes (Feld `pause`), was wartet, aus seinem Status |
| Menü „Verpasstes nachhören“ | `claude_sprechen.py nachhoeren --json` für die Anzahl, ein Klick `nachhoeren` |
| Menü „Stumm für“ | `claude_sprechen.py taste-stumm 5m` bis `taste-stumm 360m` |
| Menü „Projekte“ | `claude_sprechen.py projekte --json`; ein Klick auf ein Projekt `projekt-stumm NAME 60m` (Dauer aus dem Kopf des Menüs, 5m bis 360m) oder `projekt-laut NAME`, „Alle wieder laut“ `projekt-laut --alle`; mit ⌥ `projekt-solo NAME 60m`, ohne Dauer, wenn schon ein Solo gilt (Feld `solo_bis`), oder `projekt-solo-aus NAME`, „Solo beenden“ `projekt-solo-aus --alle`; rechte Spalte aus den Feldern `solo` und `still`; das Projekt in der Statuszeile aus dem Status des Dienstes (Feld `projekt`) |
| Symbol bei Solo | die Datei `solo-projekte` unter `~/.cache/stimmwerk`, beobachtet wie `stumm`; nur die höchste Pfeife bleibt kräftig, solange die späteste Frist darin nicht vorbei ist |
| Regler „Lautstärke“ | `claude_sprechen.py lautstaerke 0` bis `lautstaerke 100`, je mit `--json` |
| Menü „Antworten ausreden lassen“ | `claude_sprechen.py ausreden an --json`, `ausreden aus --json` |
| Menü „Pause bei Mikrofon“ | `claude_sprechen.py mikrofon an --json`, `mikrofon aus --json` |
| Menü „Nur mit Kopfhörer sprechen“ | `claude_sprechen.py kopfhoerer an --json`, `kopfhoerer aus --json`; „… ist ein Kopfhörer“ `kopfhoerer geraet-an --json`, `geraet-aus --json`, sichtbar nur bei eingeschaltetem Schalter und einem Gerät, das sich nicht selbst so meldet |
| Menü „Andere Töne dämpfen“ | `claude_sprechen.py daempfen an --json`, `daempfen aus --json`; solange an, läuft `daempfen wache` aus dem Bundle |
| Regler „Andere Töne“ | `claude_sprechen.py daempfung 0` bis `daempfung 100`, je mit `--json` |
| Menü „Gesprächsmodus“ > „Sprechmarke in Apps zeigen“ | `claude_sprechen.py marke an --json`, `marke aus --json`; eingetragen wird der Hook dazu in der Einrichtung („Sprechmarke in Apps zeigen können“, `eintragen --anzeige`) |
| Menü „Gesprächsmodus“ > „Feste Ansagen“ | „Vorrätig halten“ `claude_sprechen.py vorrat an --json`, `vorrat aus --json`; „Letzte neu vertonen“ `vorrat letzte-neu --json`; „Alle neu vertonen“ `vorrat leeren --json` |
| Menü „Verlauf“ | `claude_sprechen.py verlauf --json --anzahl 25`, ein Klick `nochmal --kennung …`, mit ⌥ `nochmal --ganz --kennung …` (die ganze Antwort; grau „nur Kurzfassung“, wo das Feld `ganz` falsch ist; ein Kern ohne das Feld zeigt keine Alternative), „Alles abspielen ab …“ `nachhoeren --ab-kennung …` (grau, solange ein Nachhören läuft oder der Verlauf leer oder nicht lesbar ist), „Verlauf löschen …“ `verlauf --loeschen --json` |
| „Core Audio neu starten …“, nur solange der Dienst es als hängend meldet | kein Befehl des Kerns: `osascript` mit dem Passwortdialog von macOS (`CoreAudio.swift`) |
| Menü „Mitteilung, wenn Core Audio hängt“ | kein Befehl des Kerns: Mitteilungen von macOS (`CoreAudio.swift`) |
| Menü „Prüfen“; beim Start Wahl des Kerns, Stimme und Tempo | `claude_sprechen.py pruefen --json` |
| Aktion „Mit Stimmwerk sprechen“ | `modelle.py pruefen --json`, dann `sprechen.sh -v STIMME -t TEMPO --lauter 8 --quelle kurzbefehl-UUID`, mit „Warten bis zum Ende“ dazu `--warten`; der Text über stdin |
| Aktionen „Stimmwerk stoppen“, „Stimmwerk stumm schalten“, „Stimmwerk-Lautstärke festlegen“ | `claude_sprechen.py taste-stopp`; `taste-stumm 120m` oder `taste-laut`; `lautstaerke N --json` |
| Aktion „Stimmwerk pausieren“ | `sprechen.sh --pause`, `--weiter` oder `--pause-umschalten`, je mit `--json` |
| Dienst „Mit Stimmwerk vorlesen“ | wie „Mit Stimmwerk sprechen“, mit `--quelle markiert-UUID` und `--markiert` |

**Welcher Kern spricht:** Zeigen die Hooks auf einen Klon (`hooks_kern` aus `pruefen --json`),
ruft die App für Probe, Stumm, Pause, Stopp, Nochmal, Nachhören, Verlauf, Stimme, Tempo, Lautstärke, „Antworten
ausreden lassen“, die Pause bei Mikrofon, „Nur mit Kopfhörer sprechen“, die Sprechmarke in Apps und die festen Ansagen diesen
auf, ebenso für markierten Text, sonst den Kern im Bundle. Von den Aktionen für Kurzbefehle gilt das nur für „Mit Stimmwerk
sprechen“; die übrigen starten keinen Dienst und nehmen immer den Kern im Bundle. Einrichten und Entfernen betreffen immer die Einträge der App. Den Kern startet sie mit
einem `PATH` ohne Homebrew (`/usr/bin:/bin:/usr/sbin:/sbin`) und nur den Variablen, die er braucht.
Ist `settings.json` nicht lesbar (`hooks_kern` ist dann `null`) oder scheitert `pruefen`, behält die App
Kern, Stimme und Tempo, und die Statuszeile heißt „Gesprächsmodus nicht prüfbar“, mit dem Grund im
Tooltip. Beim nächsten Öffnen des Menüs prüft sie noch einmal.

**Stimme und Tempo:** Die App liest beide beim Start aus den Zeilen von `pruefen --json`
(Bereich `Variable`). Das Häkchen steht auf dem Wert, mit dem der Stop-Hook läuft; nach einer Wahl
übernimmt sie ihn aus `gilt` von `einstellen --json`. Überstimmt `env` oder ein Präfix in
`settings.json` die Wahl, bleibt das Häkchen, und eine Meldung nennt die Quelle.

Das Menü „Tempo“ bietet neun Werte von 0,85 bis 1,25 (`Kennung.tempoWerte`). „1,00 (Standard)“
entfernt die Zeile aus der Einstellungsdatei. Ein anderer Wert steht als eigener Eintrag
darunter, ein ungültiger ohne Häkchen mit Verweis auf „Prüfen“. Die Probe im Menü spricht mit
Stimme und Tempo, die gelten, und spielt nach der Wahl eines Tempos einmal. Die Hörprobe der
Einrichtung spricht mit 1,0. Nur mit 1,00 streamt der Dienst, dann kommt der erste Ton nach 0,7
bis 0,9 s statt nach dem ganzen ersten Satz (`integrationen/claude-code/README.md`, „Streaming“).

Grenzen: Was im Terminal per `einstellen` geändert wird, zeigt das Menü erst nach einem Neustart
der App. Die App liest die Einstellungsdatei unter ihrem eigenen `XDG_CONFIG_HOME`, und
`SPRECHEN_TEMPO` oder `SPRECHEN_STIMME` in der Umgebung des Terminals, aus dem Claude Code startet,
sieht sie nicht. Im Fernbetrieb gilt das Tempo des Geräts, auf dem die Sitzung läuft, nicht das
des Macs mit der App.

**Zustand am Symbol:** Der Dienst schreibt bei jedem Wechsel `sprechdienst.zustand` neben seinen
Socket (Docstring von `werkzeuge/sprechdienst.py`); die App beobachtet diesen Ordner und
`~/.cache/stimmwerk/stumm`, statt im Takt zu fragen. Die vier Pfeifen stehen als Umriss für
„aus“, gefüllt für „bereit“, mit Punkt für „lädt“ oder „spricht“, mit Schrägstrich für „stumm“,
mit Ausrufezeichen rechts oben, solange der Dienst seine Tonausgabe als gestört oder Core Audio als
hängend meldet; die Statuszeile nennt dann die Uhrzeit, ab der Antworten auf diesem Mac still
bleiben, oder „Core Audio hängt, hier kommt kein Ton“.
Hat der Stummschalter eine Frist (`/sprechen stumm 30m`), heißt der Menüeintrag etwa „Stumm bis
17:30“. Zur Frist löscht niemand die Datei; die App liest sie dann einmal neu, mit einem Timer
auf die Wanduhr, der den Ruhezustand übersteht, und nach dem Aufwachen. Eine abgelaufene Frist
gilt als laut.

**Stumm mit Dauer:** „Stumm“ schaltet um und folgt dabei `SPRECHEN_STUMM_DAUER` aus der
Einstellungsdatei; ist sie gesetzt, gibt es unbefristetes Stumm nur über `/sprechen stumm`.
„Stumm für“ bietet 5, 15 und 30 Minuten, 1, 2 und 6 Stunden (`Kennung.stummMinuten`) und schaltet
immer stumm, auch über eine laufende Frist hinweg; die neue gilt ab jetzt. Aufgehoben wird mit
einem Klick auf „Stumm bis …“. Die Wahl erreicht dieselben Geräte wie `/sprechen stumm`. Ein Gerät
mit einem Stand vor v0.34.0 kennt die Frist nicht und bleibt danach stumm, bis ein neuerer Rechner
dort spielt oder „Stumm“ es wieder laut schaltet. Zeigen die Hooks auf einen Klon, der die Dauer
noch nicht kennt, meldet die App das, statt still nichts zu tun. Welche Geräte ssh nicht erreicht
hat, zeigt das Menü nicht; das steht in `wiedergabe.log`.

**Tastenkürzel:** „Tastenkürzel …“ öffnet ein Fenster mit einem Schalter (ab Werk aus) und je einem
Kürzel für Stopp, Pause und Weiter, Nochmal und Stumm. Vorgeschlagen sind ⌃⌥⌘S, ⌃⌥⌘P, ⌃⌥⌘N und
⌃⌥⌘M. Ein Klick auf ein Kürzel nimmt neue Tasten auf, ⎋ bricht ab, ⌫ oder das Kreuz entfernt es. Die
Kürzel gelten in jedem Programm, solange die App läuft, und brauchen keine Freigabe in den
Systemeinstellungen. Verlangt sind mindestens zwei der Tasten ⌃, ⌥ und ⌘ oder eine Funktionstaste, sonst
fehlten in anderen Programmen Befehle wie ⌘C oder Zeichen wie @.

Die App meldet die Kürzel exklusiv an (`RegisterEventHotKey` mit `kEventHotKeyExclusive`). Ohne das
reagierten zwei Programme auf denselben Druck, und „Stumm“ höbe sich selbst auf. Was dabei gilt,
gemessen am 30.12.2026 unter macOS 27.3.1:

| Das Kürzel nutzt schon | Was geschieht |
|---|---|
| macOS selbst, etwa ⌃← | Das Fenster lehnt es ab und nennt den Ort in den Systemeinstellungen |
| ein anderer Befehl der App | Das Fenster lehnt es ab und nennt ihn |
| ein Programm, das es exklusiv angemeldet hat | Das Fenster lehnt es ab |
| ein Programm, das es ohne diese Option angemeldet hat, etwa Alfred | Nur Stimmwerk reagiert, das andere Programm merkt es nicht. Bei der Aufnahme kommt ein solches Kürzel gar nicht im Fenster an, solange das andere Programm läuft; das betrifft die Vorschläge nicht, sie stehen schon da |

Gilt ein Kürzel trotz Schalter nicht, etwa weil ein Programm es vor dem Start der App exklusiv
angemeldet hat, zählt der Menüeintrag mit („Tastenkürzel … (1 ohne Wirkung)“), und das Fenster nennt den Grund. Beim Öffnen
von Menü oder Fenster versucht die App es erneut. Gespeichert wird in den UserDefaults der App
(`tastenkuerzelAn`, `tastenkuerzelBelegung`), als Platz auf der Tastatur: Nach einem Wechsel der
Tastaturbelegung bleibt die Taste, und das Fenster zeigt ihr neues Zeichen.

**Hängendes Core Audio:** Antwortet der Tondienst von macOS (coreaudiod) nicht, klingt auf dem Mac
nichts mehr, und ein Neustart des Sprechdienstes hilft nicht. Der Dienst stellt das fest und
schreibt es als `core_audio` in die Zustandsdatei. Dann steht unter der Statuszeile „Core Audio neu
starten …“. Der Eintrag warnt zuerst, denn der Neustart kappt laufende Anrufe und Aufnahmen; danach
fragt macOS nach dem Passwort. Die App sieht und speichert es nicht. Der Befehl ist ein fester Text:
Er beendet coreaudiod mit SIGTERM, wartet bis zu 5 s und nimmt SIGKILL nur, wenn derselbe Prozess
noch läuft; macOS startet ihn von selbst neu. Von sich aus startet die App coreaudiod nie neu.
„Mitteilung, wenn Core Audio hängt“ ist ab Werk aus. Beim Einschalten fragt macOS nach der Erlaubnis;
danach kommt je Hänger eine Mitteilung ohne Ton, solange die App läuft. Meldet ein Dienst, dass Core
Audio wieder antwortet, verschwindet sie. Ob der Passwortdialog erscheint, während coreaudiod hängt,
ist nicht erprobt; der Befehl fürs Terminal steht in `pruefen`.

**Lautstärke:** Der Regler oben im Menü stellt nur die Stimme von Stimmwerk leiser, nicht die
Lautstärke des Macs. Er schreibt über `lautstaerke` eine Zahl von 0 bis 100 nach
`~/.cache/stimmwerk/lautstaerke`; 100 löscht die Datei. Der Dienst rechnet sie beim Abspielen ein
und liest sie neu, solange er spricht, deshalb wird auch eine laufende Antwort binnen rund 0,3 s
leiser. Beim Ziehen läuft höchstens ein Aufruf, der letzte Wert wartet. Der Regler wirkt
quadratisch auf die Amplitude: Die Mitte ist rund 12 dB leiser. Er gilt nur für diesen Mac, auch
für Antworten anderer Rechner, die hier unter der Sperre spielen, sofern deren Hook-Skript ihn
schon kennt. Nicht betroffen sind Audiodateien (`--datei`) und die Anhebung `SPRECHEN_LAUTER`, die
der Regler nur absenkt. Zeigen die Hooks auf einen Klon ohne den Befehl, meldet die App das und
stellt den Regler zurück.

**Antworten ausreden lassen:** Der Eintrag über „Pause bei Mikrofon“ schaltet über `ausreden an`
oder `aus`; das Häkchen liest die App beim Öffnen des Menüs. Standard ist an, die Datei
`~/.cache/stimmwerk/ausreden-aus` gibt es nur im Zustand „aus“. Mit Häkchen warten Rückfragen und
Freigaben anderer Sitzungen, bis die laufende Antwort zu Ende ist, ohne Häkchen unterbrechen sie
nach dem laufenden Satz. Der Schalter gilt für alle Projekte und wirkt sofort. Wo er nicht greift,
steht im [README des Gesprächsmodus](../integrationen/claude-code/README.md#benutzen). Zeigen die
Hooks auf einen Klon ohne den Befehl, meldet die App das.

**Pause und Nachhören:** „Pause“ hält an, was der Dienst auf diesem Mac spricht und was wartet. Der
Eintrag heißt dann „Weiter“, und die Statuszeile zählt, was wartet („Angehalten, 4 warten, 1
Rückfrage“). „Verpasstes nachhören (3)“ spielt je Sitzung die letzte Antwort, die still blieb. Im
Menü „Verlauf“ spielt „Alles abspielen ab …“ jede Antwort vom gewählten Eintrag bis zum neuesten,
auch schon gehörte. Kennt der Klon, auf den die Hooks zeigen, das noch nicht, meldet die App es. Die
Regeln stehen im README des Gesprächsmodus unter
[Pause von Hand](../integrationen/claude-code/README.md#pause-von-hand) und
[Verlauf](../integrationen/claude-code/README.md#verlauf-frühere-antworten-noch-einmal).

**Pause bei Mikrofon:** Der Eintrag im unteren Teil des Menüs, bei den Schaltern, schaltet über
`mikrofon an` oder `aus` die Datei `~/.cache/stimmwerk/mikrofon`; das Häkchen liest die App beim
Öffnen des Menüs aus ihr.
Standard ist aus. Solange sie liegt, hält der Dienst auf diesem Mac an, wenn ein anderes Programm
das Mikrofon benutzt (Telefonat, Meeting, Diktat), und spricht danach mit dem angefangenen Satz
von vorn weiter. Die Statuszeile heißt dann etwa „Angehalten, Mikrofon belegt von zoom.us“. Wie
die Pause wirkt und wo sie nicht greift, steht im [README des Gesprächsmodus](../integrationen/claude-code/README.md#pause-bei-belegtem-mikrofon).
Zeigen die Hooks auf einen Klon ohne den Befehl, meldet die App das.

**Nur mit Kopfhörer sprechen:** Der Eintrag unter „Pause bei Mikrofon“ schaltet über `kopfhoerer an`
oder `aus` die Datei `~/.cache/stimmwerk/nur-kopfhoerer`, standardmäßig aus. Ist kein Kopfhörer die
Ausgabe, bekommt das Symbol denselben Schrägstrich wie bei Stumm, und die Statuszeile heißt „Kein
Kopfhörer, Antworten hier bleiben still“. Beides kommt vom Dienst und fehlt, solange er nicht läuft.
Was als Kopfhörer gilt und wo der Schalter nicht greift, steht im
[README des Gesprächsmodus](../integrationen/claude-code/README.md#nur-mit-kopfhörer).

**Sprechmarke in Apps zeigen:** Der Eintrag im Untermenü „Gesprächsmodus“ schaltet über
`marke an` oder `aus` die Datei `~/.cache/stimmwerk/marke`, standardmäßig aus; das Häkchen liest
die App beim Öffnen des Menüs. Solange sie liegt, steht in Apps wie T3 Code unter jeder Antwort
eine Zeile mit 🔊 und dem gesprochenen Text. Dafür braucht es den Hook MessageDisplay, den die
Einrichtung nur mit „Sprechmarke in Apps zeigen können“ einträgt: Er lässt im Terminal jede Zeile
kurz warten. Fehlt er, sagt die App das beim Einschalten. Wo die Zeile erscheint und wo nicht,
steht im [README des Gesprächsmodus](../integrationen/claude-code/README.md#sprechmarke-in-apps-zeigen).

**Feste Ansagen:** Das Untermenü im Gesprächsmodus steuert den Vorrat, aus dem der Dienst
Rückfragen, Freigaben und Abbrüche ohne Rechnen spielt. „Vorrätig halten“ schaltet über `vorrat
an` oder `aus` die Datei `~/.cache/stimmwerk/vorrat-aus`, standardmäßig an; das Häkchen liest die
App beim Öffnen des Menüs. „Letzte neu vertonen“ löscht die zuletzt gespielte Aufnahme, etwa wenn
sie verwaschen klingt, „Alle neu vertonen“ alle; eine Meldung nennt die Anzahl. Gelöschtes rechnet
der Dienst beim nächsten Vorkommen neu. Was in den Vorrat kommt und wann er nichts bringt, steht
im [README des Gesprächsmodus](../integrationen/claude-code/README.md#vorrat-fester-ansagen).
Zeigen die Hooks auf einen Klon ohne den Befehl, meldet die App das.

**Andere Töne dämpfen:** Der Eintrag unter „Pause bei Mikrofon“ schaltet über `daempfen an` oder
`aus` die Datei `~/.cache/stimmwerk/daempfen`, standardmäßig aus. Solange sie liegt, macht die
App Musik, Videos und jeden anderen Ton leiser, während Stimmwerk auf diesem Mac spricht, auch bei
Antworten anderer Rechner, die hier spielen. Der Regler darunter sagt, wie laut die anderen Töne
dabei bleiben: 0 stumm, 100 unverändert, Vorgabe 50 (quadratisch wie der Regler der Lautstärke,
also rund 12 dB leiser); er schreibt über `daempfung` nach `~/.cache/stimmwerk/daempfung`, und ein
neuer Wert gilt auch beim Sprechen binnen 0,2 s.

So funktioniert es: Die App startet aus ihrem Bundle die Wache `daempfen wache`
(`werkzeuge/daempfen.py`). Die erkennt an der Sperre `player.lock`, ob hier Stimmwerk klingt, und
meldet das samt der Programme von Stimmwerk selbst. Der Dienst sperrt schon, bevor er den ersten
Satz berechnet; bei ihm dämpft die Wache deshalb eine Sekunde nach dem Sperren oder sobald der
erste Ton bereitliegt, je nachdem, was früher kommt. Die App legt dann einen Process-Tap von Core
Audio über alle anderen Programme: deren Ton geht nicht mehr direkt an den Lautsprecher, die App
gibt ihn leiser wieder aus. Eine Sekunde nach dem letzten Ton von Stimmwerk kommt er wieder
direkt. Beim ersten Mal fragt macOS nach der Berechtigung „Bildschirm- und Systemaudioaufnahme“
(nur Systemaudio); ohne sie liefert macOS dem Tap laut Apple-Entwicklerforum nur Stille, die
anderen Programme wären beim Sprechen dann stumm statt leiser. Die Berechtigung steht in den
Systemeinstellungen unter Datenschutz & Sicherheit. Endet die App, endet der Tap mit ihr.
Protokoll: `~/Library/Logs/stimmwerk/daempfen.log`.

Der Eintrag heißt „Dämpfen gestört, siehe Protokoll“, wenn ein Aufruf an Core Audio länger als eine Minute
läuft, wenn Core Audio den Tap ablehnt oder wenn die Wache dreimal hintereinander endet, ohne dazwischen
eine Minute gelaufen zu sein. Einen abgelehnten Tap versucht die App beim nächsten Sprechen und nach einem
Wechsel des Ausgabegeräts noch einmal, die Wache startet erst nach Aus- und wieder Einschalten neu.
Geprüft mit nachgebautem Core Audio von `tests/test_app_fehler.py`.

**Mit SoundSource** von Rogue Amoeba geht ein Tap nicht: SoundSource spielt den Ton aller
Programme selbst aus, auch die Stimme von Stimmwerk, und ein Tap dämpfte sie mit. Solange es
läuft, stellt die Wache deshalb beim Sprechen die Regler anderer Programme in SoundSource leiser
und danach zurück. Dafür ruft sie Kurzbefehle auf, mehrmals je Antwort. Unter macOS 27 legt jeder
Aufruf eine Live-Aktivität an, und der Systemprozess `WidgetRenderer_Activities` gibt ihren
Speicher nie wieder frei, rund 1,8 MB je Aufruf. Nach einem Tag wurde der ganze Mac träge.
Abschalten lässt sich das erst ab macOS 27.3: in den Systemeinstellungen unter Menüleiste >
Live-Aktivitäten den Schalter für Kurzbefehle ausschalten. Ab Werk ist er an. Solange er an ist
oder fehlt, ruht das Dämpfen, und der Eintrag heißt „Andere Töne dämpfen: ruht, SoundSource
läuft“; `pruefen` nennt den Grund. Mit dem Schalter aus blieb der Speicher über 20 Aufrufe
gleich (gemessen am 16.12.2026 unter macOS 27.3). Die Wache liest den Schalter laufend aus der
Einstellungsdatei, ein Neustart ist nicht nötig; dort stand das Umlegen binnen zwei Minuten.

Die Wache braucht zwei Kurzbefehle, „Stimmwerk lesen“ und „Stimmwerk setzen“. Fehlen sie, heißt
der Eintrag „Andere Töne dämpfen: ruht, Kurzbefehle fehlen“, und darunter steht „Kurzbefehle für
SoundSource einrichten“ (`daempfen kurzbefehle`). Der Eintrag erzeugt die Kurzbefehle auf diesem
Mac, die Kurzbefehle-App zeigt sie zum Import, und nach zwei Klicks ruft Stimmwerk sie einmal auf.

Was dabei anders ist als beim Tap:

- Stimmwerk ändert die Regler in SoundSource und sichert die Werte davor in
  `~/.cache/stimmwerk/daempfen.soundsource`. Jeder geordnete Weg stellt zurück, auch das Beenden
  der App. Nur nach einem Absturz des Macs bleiben die Programme leise, bis die App wieder läuft;
  `pruefen` nennt sie samt Wert davor. Das gilt auch, solange das Dämpfen ruht.
- Gedämpft wird, was SoundSource als aktiv führt, also was in den letzten 60 Sekunden Ton hatte.
  Ein Programm, das erst beim Sprechen anfängt, bleibt laut; eines, das beim Sprechen pausiert,
  kommt zurück, sobald es wieder spielt.
- Die Stimme erkennt Stimmwerk am Namen in SoundSource. Läuft der Dienst aus dem Terminal oder aus
  der App, heißt sie dort „python3.12“, beim Ton anderer Rechner „ffmpeg“ oder „sshd-session“.
  Fremde Programme mit demselben Namen bleiben beim Sprechen laut.
- Bis die Musik leiser ist, vergehen rund 0,6 s statt 0,3 s, und ohne Übergang. Der Regler
  wirkt auf den Wert in SoundSource; Programme über 100 % (Boost) bleiben unberührt, und 0 heißt
  1 %, weil 0 dort stumm schaltet.
- Bleibt die Musik trotzdem laut, zuerst ins Fenster von SoundSource sehen: Bewegt sich der Pegel
  neben dem Programm nicht, obwohl es hörbar spielt, sieht SoundSource den Ton selbst nicht und
  meldet den Kurzbefehlen keine aktive Quelle. So war es nach dem Update auf macOS 27.3 mit
  SoundSource 6.3.1, ohne Warnung im Fenster; ein Neustart von SoundSource behob es.

Ohne laufende App dämpft nichts, auch wenn die Datei liegt; `pruefen` meldet das. Unter Linux und
Windows gibt es das Dämpfen nicht.

Aus dem DMG oder einem Übergangsordner von macOS (App Translocation) richtet die App nichts ein:
Der Pfad verschwindet nach dem Auswerfen, und die Hooks endeten dann still. `eintragen` lehnt
solche Pfade ebenfalls ab.

| Datei | Inhalt |
|---|---|
| `main.swift` | Start |
| `Menue.swift` | Symbol, Menü, Wahl des Kerns |
| `Einrichtung.swift` | Fenster in fünf Schritten (SwiftUI). Geprüft von `tests/test_app_fehler.py` |
| `Kern.swift` | Aufrufe des Kerns, Umgebung, Antwort von `pruefen` zum Kern der Hooks |
| `Beenden.swift` | ob macOS die App nach einer Aktion schließen darf. Geprüft von `tests/test_app_fehler.py` |
| `Dialog.swift` | modale Fenster, ohne die Hauptwarteschlange anzuhalten |
| `Zustand.swift` | Zustandsdatei, Stummschalter, Status über den Socket |
| `Tastenkuerzel.swift`, `TastenkuerzelFenster.swift` | systemweite Tastenkürzel: Anmeldung, Belegung und Prüfung; das Fenster dazu (SwiftUI). Geprüft von `tests/test_tastenkuerzel_app.py` |
| `Aktionen.swift`, `AktionenAblauf.swift` | Aktionen für Kurzbefehle: Titel, Angaben und Kennungen; Aufruf des Kerns, Fehler und Abbruch. Geprüft von `tests/test_aktionen_app.py` |
| `Vorlesen.swift` | Dienst für markierten Text und seine Hinweise. Geprüft von `tests/test_aktionen_app.py` |
| `Symbol.swift` | Orgelpfeifen als Template-Bild |
| `Texte.swift`, `Kennung.swift` | sichtbare Texte; Namen und Pfade, für den Port nach voicemill an einer Stelle |

## Aktionen für Kurzbefehle

Die App bietet der Kurzbefehle-App fünf Aktionen an (App Intents): „Mit Stimmwerk sprechen“,
„Stimmwerk stoppen“, „Stimmwerk pausieren“, „Stimmwerk stumm schalten“ und „Stimmwerk-Lautstärke
festlegen“. Welchen Befehl des Kerns jede aufruft, steht in der Tabelle oben.

| Lage | Ergebnis der Aktion |
|---|---|
| Der Kern meldet einen Fehler | Fehler mit dem Satz des Kerns |
| Stumm oder Laut, und dieser Mac folgte nicht | Fehler |
| Stumm oder Laut, und ein anderes Gerät war nicht erreichbar | gelungen; das Gerät steht in `wiedergabe.log` |
| Pause, obwohl nichts klingt; Weiter ohne Pause | gelungen |
| Pause, während hier ein anderer Rechner oder „Nochmal“ spielt | Fehler |
| Sprechen, während Stimmwerk stumm ist | gelungen, bleibt still |
| Sprechen ohne „Warten bis zum Ende“, Fehler erst nach der Annahme | gelungen, der Fehler steht nur im Protokoll des Dienstes |
| Stoppen, obwohl der Dienst nicht antwortet | gelungen, weil `taste-stopp` immer mit 0 endet |

Startet die Aktion „Mit Stimmwerk sprechen“ die App erst, wartet sie bis zu 60 Sekunden, bis Kern,
Stimme und Tempo bestimmt sind (`Kennung.aktionKernFrist`). Das Einrichtungsfenster bleibt bei einem
solchen Start zu. Es erscheint, sobald jemand die laufende App selbst öffnet, sonst beim nächsten Start.

Eine App, die eine Aktion gestartet hat, bittet `linkd` 30 Sekunden nach der letzten Aktion per
AppleEvent, sich zu beenden. Die App folgt dem, außer sie wurde seit dem Start selbst benutzt: Menü,
Klick auf das Symbol, Tastenkürzel, „Mit Stimmwerk vorlesen“ oder noch einmal geöffnet
(`Beenden.swift`). Jede Ablehnung steht im Systemprotokoll:
`log show --last 1h --predicate 'subsystem == "io.github.fidpa.stimmwerk"'`. Gemessen am
31.12.2026 unter macOS 27.3; dokumentiert ist das Verhalten von `linkd` nicht, und unter macOS 15 und
26 ist es nicht geprüft.

`prozent` in „Stimmwerk-Lautstärke festlegen“ hat keinen festen Bereich (`inclusiveRange`). Mit ihm fragt
macOS bei einem Wert über 100 nach, und ein Kurzbefehl ohne jemanden am Mac wartet; so meldet die Aktion
den Fehler sofort. Die Angabe ist deshalb ein Zahlenfeld: Ein Regler ohne Bereich geht von 0 bis 1 und
zeigt 30 als „3.000 %“. `bundle_pruefen.py` lehnt Bereich und Regler ab.

Die Vorgabe von `dauer` in „Stimmwerk stumm schalten“ steht als 120 Minuten im Code, nicht als 2 Stunden:
Kurzbefehle übernimmt nur die Zahl und zeigt sie in Minuten. `bundle_pruefen.py` lehnt eine andere Einheit
ab.

In einer Automation löst „App geschlossen“ erst aus, wenn die App beendet wird, nicht schon beim Schließen
ihres Fensters. Beides gemessen am 01.01.2027 unter macOS 27.3.

`swiftc` schreibt die festen Werte der Aktionen heraus, `appintentsmetadataprocessor` macht daraus
`Contents/Resources/Metadata.appintents`. Deshalb stehen Titel und Vorgaben in `Aktionen.swift` und
nicht in `Texte.swift`. Angelegte Kurzbefehle hängen an den Kennungen, den Namen der Angaben und den
Auswahlwerten; `bundle_pruefen.py` lässt den Bau scheitern, wenn eines davon abweicht. Kurzbefehle
führt die Aktionen nur aus, wenn die App mit einer Team-ID signiert ist.

## Markierten Text vorlesen

Den Eintrag „Mit Stimmwerk vorlesen“ meldet `NSServices` in `Info.plist` an, `Vorlesen.swift` nimmt den
Text entgegen. Er steht in jedem Programm im App-Menü unter „Dienste“ und dort, wo das Programm Dienste
im Kontextmenü zeigt, auch beim Rechtsklick auf markierten Text. Bei mehr als fünf passenden Diensten
fasst macOS sie im Untermenü „Dienste“ zusammen, in Programmen mit englischer Oberfläche heißt es
„Services“. Mit einer Probe-App geprüft am 31.12.2026 unter macOS 27.3, jeweils bis zum übergebenen Text:

| Programm | Rechtsklick auf markierten Text |
|---|---|
| Safari, Mail, TextEdit | Eintrag im Untermenü „Dienste“ |
| Vorschau (PDF) | ebenso. Ohne Auswahl steht der Eintrag trotzdem da, dann kommt der Hinweis, dass in der Auswahl kein Text steht |
| T3 Code (Electron) | Eintrag im Untermenü „Services“ |

| Lage | Was geschieht |
|---|---|
| Die App läuft nicht | macOS startet sie und übergibt den Text |
| Der Dienst muss das Modell erst laden | ein leiser, kurzer Ton bestätigt den Klick, der Text folgt nach rund 8 s statt 1 s |
| Menü oder Dialog der App ist offen | Der Text klingt, sobald es zu ist; das andere Programm wartet nicht |
| Eine Antwort klingt | sie endet |
| Eine Rückfrage oder Freigabe klingt | ihr Rest folgt nach dem Text |
| Derselbe Text klingt oder wartet schon | er endet; ein anderer Text ersetzt ihn |
| Stumm, oder „Nur mit Kopfhörer sprechen“ ohne Kopfhörer | er klingt trotzdem |
| „Stumm“, während er klingt | er endet; war Stimmwerk vorher schon stumm, bleibt es stumm |
| Pause von Hand | sie endet, nach dem Text folgt, was angehalten war |
| Mikrofon belegt und „Pause bei Mikrofon“ an | er wird abgelehnt, der Hinweis nennt das Programm |
| Kein Text, mehr als 100.000 Zeichen, Klon älter als die App | Hinweis mit dem Grund |
| Modelle fehlen | das Einrichtungsfenster öffnet |

macOS holt die App für den Dienst nach vorne und lässt sie dort. `FokusRueckgabe` in `Vorlesen.swift`
gibt den Fokus deshalb gleich an das Programm zurück, in dem der Text steht.

Hinweise kommen als Mitteilung, denn ein Dialog nähme dem Programm, in dem du liest, den Fokus. Ohne
Erlaubnis für Mitteilungen klingt ein kurzer Ton, und die Statuszeile nennt den Grund, wenn das Menü das
nächste Mal aufgeht. „Nochmal“ spielt den Text nicht, und im Verlauf steht er nicht.

`NSUpdateDynamicServices()` beim Start meldet den Eintrag nach rund 1 s an, ohne den Aufruf dauerte es 11 s
(gemessen am 31.12.2026 unter macOS 27.3). `NSRequiredContext` steht leer in `Info.plist`: Ohne das Feld
meldet macOS den Dienst an, zeigt ihn aber in keinem Menü. `bundle_pruefen.py` lässt den Bau scheitern, wenn
es fehlt. Ob der Name der Methode zu `NSMessage` passt, prüft `tests/test_aktionen_app.py`.

**Abschalten:** Systemeinstellungen > Tastatur > Tastaturkurzbefehle > Dienste, Abschnitt „Text“. Dort lässt
sich dem Eintrag auch ein Tastenkürzel geben.

## CI und Release

`.github/workflows/app.yml` baut bei Pull Requests und Pushes auf `main` ohne Signatur und prüft
das Bundle. Per `workflow_dispatch` auf `main` baut es mit Signatur und Notarisierung und legt das
DMG als Artefakt ab, als Testbau vor einem Tag. `release.yml` ruft es für jeden Tag auf: Entwurf
aus dem Changelog, DMG und `.sha256` an den Entwurf, veröffentlichen, dann Version und Prüfsumme
im Tap `fidpa/homebrew-stimmwerk` setzen und die App aus dem Tap installieren. Scheitert der Bau,
bleibt die Release Entwurf. Ob sie öffentlich ist, prüft der Job „Veröffentlichen“ über die API
ohne Token. Antwortet sie mit 403 oder 429, ist das das Rate-Limit der Runner; dann genügt, dass
die Release mit Token kein Entwurf mehr ist, und der Job für den Tap lädt das DMG danach ohne
Anmeldung über github.com.

Den Entwurf gibt es nur, wenn `lint.yml` für den Commit des Tags auf `main` grün ist; läuft es noch,
wartet der Job bis zu 20 Minuten. Steht im Tap schon eine neuere Version, bleibt sie dort, mit einer
Warnung im Lauf, und die Installation aus dem Tap entfällt.

Die Secrets liegen in der Environment `signieren` (erlaubt für `main` und Tags `v*`):
`DEVELOPER_ID_CERT_BASE64`, `DEVELOPER_ID_CERT_PASSWORD`, `ASC_API_KEY_ID`, `ASC_API_ISSUER_ID`,
`ASC_API_PRIVATE_KEY_BASE64` und `TAP_GITHUB_TOKEN` (fein granuliert, nur `Contents: write` auf
den Tap). Zertifikat und API-Schlüssel landen nur unter `RUNNER_TEMP` und werden am Ende des Jobs
gelöscht, auch nach einem Fehler.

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
