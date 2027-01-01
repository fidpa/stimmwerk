# Stimmwerk

[![Release](https://img.shields.io/github/v/release/fidpa/stimmwerk?style=flat-square)](https://github.com/fidpa/stimmwerk/releases)
[![Lint](https://github.com/fidpa/stimmwerk/actions/workflows/lint.yml/badge.svg)](https://github.com/fidpa/stimmwerk/actions/workflows/lint.yml)
![Lizenz: AGPL-3.0](https://img.shields.io/badge/Lizenz-AGPL--3.0-blue.svg?style=flat-square)
![Plattform](https://img.shields.io/badge/Plattform-Apple%20Silicon%20%7C%20Linux%20mit%20NVIDIA%20%7C%20Windows%20mit%20Vulkan-black?style=flat-square)
![Python](https://img.shields.io/badge/Python-3.10%20bis%203.12-blue?style=flat-square&logo=python&logoColor=white)
![Status](https://img.shields.io/badge/Status-Alpha-orange?style=flat-square)

Stimmwerk bringt Claude Code zum Sprechen. Im Gesprächsmodus schreibt Claude zu jeder Antwort eine kurze Fassung für das Ohr, und eine natürliche deutsche Stimme liest sie vor, während die geschriebene Antwort mit Code und Tabellen im Fenster stehen bleibt. Du hörst, wann eine lange Aufgabe fertig ist, ohne aufs Fenster zu schauen.

Die Sprache entsteht auf deinem eigenen Rechner über Qwen3-TTS, ohne Cloud-Stimme und ohne ein Konto dafür. Für Macs mit Apple Silicon gibt es eine App für die Menüleiste. Unter Linux mit einer NVIDIA-Grafikkarte nimmst du den Klon dieses Repos, ebenso unter Windows 11 mit einer Grafikkarte, die Vulkan kann; Windows ist noch experimentell. Dieselben Stimmen machen aus Büchern, Artikeln und eigenen Notizen Hörbücher als MP3.

https://github.com/user-attachments/assets/9d3b1532-f91e-436a-8d14-2f85a375be04

*Mit Ton ansehen: Claude behebt in T3 Code zwei Fehler. Die Stimme sagt, dass Claude auf eine Freigabe wartet, und fasst am Ende die Antwort zusammen. Die Ansage der Freigabe und die [Zeile mit dem Lautsprecher](integrationen/claude-code/README.md#sprechmarke-in-apps-zeigen) sind ab Werk aus und lassen sich einschalten. Wartezeiten sind geschnitten, die Schlussantwort stammt aus einem früheren Lauf desselben Auftrags.*

> **Sprachhinweis:** Diese Dokumentation ist durchgehend deutsch, weil Stimmwerk für deutsche Texte gebaut ist und sich an ein deutschsprachiges Publikum richtet. Für englische Texte gibt es [voicemill](https://github.com/fidpa/voicemill): Die Portierung folgt dem Code von Stimmwerk Datei für Datei und spricht mit englischen Stimmen.

> **Hinweis an Claude:** Lies diese Datei ganz, bevor du etwas startest, und folge dem Abschnitt [Anleitung für Claude](#anleitung-für-claude) am Ende. Alles, was du über Entscheidungen und Fallstricke wissen musst, steht in dieser Datei.

## Schnellstart

### Claude Code sprechen lassen (Mac-App)

Du brauchst einen Mac mit Apple Silicon, macOS 15 oder neuer, [Claude Code](https://claude.com/claude-code) und rund 4 GB freien Platz.

```bash
brew tap fidpa/stimmwerk
brew trust --tap fidpa/stimmwerk               # Homebrew ab 7 lädt fremde Taps erst danach
brew install --cask stimmwerk
```

Ohne Homebrew: das DMG der [neuesten Release](https://github.com/fidpa/stimmwerk/releases/latest) laden und die App in den Ordner Programme ziehen; aus dem DMG heraus richtet sie nichts ein.

1. **Stimmwerk öffnen.** Beim ersten Start führt ein Fenster durch die Einrichtung: Es lädt einmalig rund 3 GB Sprachmodelle, spielt eine Probe der gewählten Stimme und trägt die Hooks in Claude Code nach einer Rückfrage ein.
2. **Entscheiden, wann es spricht.** „Jede Sitzung spricht von Anfang an“ ist eingeschaltet und kostet rund 1 000 Tokens je Sitzung. Ohne das schaltet `/sprechen` die Stimme in der Sitzung ein, in der du gerade bist.
3. **Claude Code etwas fragen.** Die erste Antwort braucht einige Sekunden länger, weil das Modell lädt. „Psst“ als einzige Eingabe hält die Stimme an, `/sprechen aus` schaltet sie für die Sitzung ab.

Stimmwerk ist im Alpha-Stadium. Was auf welchen Rechnern geprüft ist, steht unter [Bekannte Grenzen](#bekannte-grenzen) und [Wie geprüft wurde](#wie-geprüft-wurde), was das Menü kann, unter [Mac-App für den Gesprächsmodus](#mac-app-für-den-gesprächsmodus).

**Unter Linux und Windows oder ohne die App** bringt der Klon denselben Gesprächsmodus mit: `./einrichten.sh` ausführen wie im nächsten Abschnitt, dann weiter nach [integrationen/claude-code/](integrationen/claude-code/README.md).

### Hörbücher machen (Klon)

Hörbücher macht nicht die App, sondern der Klon. Er braucht die Programme unter [Voraussetzungen](#voraussetzungen):

```bash
git clone https://github.com/fidpa/stimmwerk
cd stimmwerk
./einrichten.sh                                  # einmalig, einige Minuten
./vorlesen.sh text.txt                           # -> text.mp3 daneben
```

Ohne Git geht es auch: auf GitHub über „Code“ und „Download ZIP“ herunterladen und entpacken.

### Mit Claude

Den Klon kann auch Claude Code für dich einrichten. Den Ordner ablegen, wohin du willst, Claude Code in einem beliebigen Ordner öffnen und schreiben:

**„Im Ordner `<pfad>/stimmwerk` liegt Stimmwerk, eine deutsche Sprachausgabe für Hörbücher. Lies dort die README.md und richte ihn für mich ein.“**

Claude prüft deinen Rechner, richtet alles ein, fragt nach deinen Texten und macht zuerst eine Hörprobe. Erst wenn sie dir gefällt, wird der ganze Text vertont.

## Warum es Stimmwerk gibt

Claude Code antwortet in Text. Wer einer langen Aufgabe folgen will, muss also aufs Fenster schauen. Die geschriebene Antwort einfach vorzulesen hilft wenig: Tabellen, Pfade und Code werden zu Geräusch. In Stimmwerk schreibt Claude die gesprochene Fassung selbst, nach Regeln für das Ohr: ein bis drei Sätze, das Ergebnis zuerst, Zahlen ausgeschrieben, kein Code.

Antworten aus mehreren Sitzungen kommen nacheinander statt durcheinander. Auf Wunsch sagt Stimmwerk auch an, wenn Claude etwas fragt oder auf eine Freigabe wartet. Diese Ansage kommt als Nächstes, sobald die laufende Antwort ausgeredet hat.

Wer einen längeren Text hören statt lesen will, hat zwei schlechte Wege. Die Cloud-Dienste klingen gut, aber der Text geht an einen fremden Server. Schnelle lokale Sprachausgaben wie Piper klangen im Test hölzern und sprachen englische Fachbegriffe deutsch aus. Und ein PDF direkt vorzulesen scheitert an Fußnoten, Seitenzahlen und Abkürzungen, gleich mit welcher Stimme.

Stimmwerk verbindet eine natürliche Stimme, die vollständig auf deinem Rechner entsteht, mit einer Hörfassung für deutsche Texte. Die Hörfassung macht aus „z. B.“ „zum Beispiel“ und aus „am 3. Oktober“ „am dritten Oktober“ und lässt weg, was beim Hören stört.

## Funktionen

- **Gesprächsmodus für Claude Code:** Mit `/sprechen` schreibt Claude zu jeder Antwort eine gesprochene Fassung, und der Stop-Hook gibt sie an den Sprechdienst weiter. Dazu gehören Stoppwörter, ein Stummschalter für alle Sitzungen, auf Wunsch mit Frist (`/sprechen stumm 30m`), einzelne Projekte auf Zeit stumm (`/sprechen stumm projekt 30m`) oder nur ausgewählte Projekte hören (`/sprechen solo 2h`), Ton auf dem zuletzt benutzten Gerät, Rechnen auf einem anderen Gerät über ssh (Mac oder Linux mit NVIDIA-Karte, abgespielt auch unter Windows; mit Vulkan-Karte rechnet Windows auch selbst) und ein Datei-Modus für das Handy. Einrichtung: [integrationen/claude-code/](integrationen/claude-code/README.md).
- **Natürliche Stimme, lokal:** Qwen3-TTS über MLX auf dem Grafikprozessor des Macs (unter Linux über CUDA, unter Windows über llama.cpp mit Vulkan). Englische Fachbegriffe im deutschen Text spricht die Stimme englisch aus.
- **Hörfassung für PDFs:** lässt Inhaltsverzeichnis, Fußnoten, Seitenzahlen, Literaturliste und Internetadressen weg, schreibt Abkürzungen, Datumsangaben und Ordnungszahlen aus (`z. B.`, `vgl. S. 8-15`, `§ 2 Abs. 1`, `25.05.2018`) und liest Tabellen als Sätze. Gendersprache liest sie im generischen Maskulinum: Aus „Kund*innen“ wird „Kunden“, aus „jede*r“ „jeder“. Ausgeschriebene Paarformen wie „Kolleginnen und Kollegen“ bleiben, wie sie dastehen.
- **Sieben Stimmen im Repo:** `erzaehler` (Hörbuch-Erzähler, mittlere Tonlage, Standard für Hörbücher), `dozent` (engagierter Dozent, deutlich tiefer), `andacht` (ruhiger, besinnlicher Sprecher für Andachten und Predigten), `marketing` (freundlicher Gesprächston mit Du-Ansprache für kurze Erklär- und Produktvideos, empfohlen mit `-t 1.1`), `kollege` (sachlicher, gleichmäßiger Gesprächston, Standard im Gesprächsmodus), `kollegin` (dasselbe mit einer Frauenstimme, im Gesprächsmodus wählbar) und `kollegin-jung` (jüngere Frauenstimme mit herzlicherem Ton, im Gesprächsmodus wählbar). Alle sieben sind künstlich erzeugt und gehören keiner echten Person. Eigene Stimmen entstehen aus einer Aufnahme von 10 bis 20 Sekunden.
- **Im Browser vertonen:** `webseite.sh` öffnet eine Seite nur für diesen Rechner: Text einfügen, Stimme und Tempo wählen, anhören, als MP3 speichern. Siehe [Im Browser vertonen](#im-browser-vertonen).
- **Leisere Atemzüge:** Die künstliche Stimme atmet hörbar ein. Ein darauf trainiertes Erkennungsmodell findet die Atemzüge und senkt sie um 18 dB ab, ohne etwas herauszuschneiden.
- **Prüfung vorab:** `werkzeuge/pruefen.py` zeigt Stellen, die meist Nacharbeit brauchen, und schätzt Länge und Rechenzeit.
- **Fortsetzen nach Abbruch:** Fertige Stücke bleiben erhalten. Derselbe Aufruf macht nach einem Abbruch beim ersten fehlenden Stück weiter.
- **Sofort sprechen:** `sprechen.sh` spricht kurze Texte direkt aus dem Lautsprecher, Satz für Satz, über einen Dienst, der das Modell geladen hält. Mit dem Tempo 1,0 des Gesprächsmodus streamt er jeden Satz in Blöcken, und der erste Ton kommt nach 0,7 bis 0,9 Sekunden statt nach dem ganzen ersten Satz. Gedacht für die Antworten eines KI-Assistenten, siehe [Sofort sprechen statt vorlesen](#sofort-sprechen-statt-vorlesen); der Gesprächsmodus baut darauf auf.
- **Einrichtung mit Claude:** Wer Claude Code nutzt, lässt sich durch Einrichtung, Hörprobe und lange Läufe führen. Die Anleitung dafür steht am Ende dieser Datei.

## Bekannte Grenzen

- **Apple Silicon oder Linux mit NVIDIA-Karte.** Die Sprachausgabe läuft über MLX, auf dem Mac über Metal, unter Linux über CUDA. Getestet sind ein Mac mini M4 Pro und ein MacBook Pro M1 mit 16 GB sowie Ubuntu mit einer RTX 2000 Ada (16 GB); die Karte schafft 2,3 Sekunden Ton je Sekunde Rechenzeit, der M4 Pro 2,4. Macs mit M2 und M3 sollten laufen, sind aber nicht getestet. Unter Linux braucht es einen NVIDIA-Treiber ab 580 und eine Karte ab RTX 20xx; die Wiedergabe über Lautsprecher an einem Linux-Desktop und WSL sind ungeprüft. Intel-Macs, Linux ohne NVIDIA-Karte und Windows ohne Vulkan-Karte rechnen nicht selbst, können aber über ssh einen Rechner nutzen, der es kann; für Windows steht die Einrichtung in [integrationen/claude-code/](integrationen/claude-code/README.md#unter-windows).
- **Windows ist experimentell und nur auf einer schwachen Karte geprüft.** Dort rechnet Stimmwerk über llama.cpp mit Vulkan, also auf Karten von NVIDIA, AMD und Intel. Geprüft ist nur eine Intel Arc A310 mit 4 GB: 0,83 Sekunden Ton je Sekunde Rechenzeit. Für Hörbücher reicht das, im Gesprächsmodus entstehen Pausen zwischen den Sätzen. Stärkere Karten sind ungeprüft; `einrichten.sh` misst den Wert auf der Karte des Nutzers und sagt, wofür sie reicht. Unter Windows spielt das Hook-Skript den Ton mit ffplay ab, wie im Fernbetrieb; `sprechen.sh` liefert dort nur (`--liefern`, `--datei`). Laufen der Sprechdienst und `vorlesen.sh` gleichzeitig, hält jeder ein Modell (je rund 2 GB Grafikspeicher). Auf der A310 lagerte Vulkan dann ohne Meldung in den Arbeitsspeicher aus, und das Rechnen dauerte doppelt so lange (0,43 statt 0,80); vor einem Hörbuch deshalb `./sprechen.sh --beenden`.
- **Nur Deutsch geprüft.** Englische Zitate im deutschen Text liest die Stimme verständlich, ganze englische Texte sind nicht getestet. Einzelne englische Fachwörter klingen trotzdem falsch: „Bias“ kam in keiner der geprüften Schreibweisen richtig heraus, dort hilft nur das deutsche Wort (Tabelle unter [Hörfassung prüfen](#hörfassung-prüfen)).
- **Etwas gleichförmig im Vortrag.** Lebhaftere Beschreibungen der Stimme und andere Einstellungen haben im Test nicht geholfen. Wer einen ausdrucksstarken Vortrag braucht, kommt um einen Cloud-Anbieter kaum herum.
- **Die Hörfassung ist an gegliederten Sachtexten erprobt.** Hat das PDF eine nummerierte Gliederung („1 Einleitung“), beginnt die Hörfassung beim ersten Kapitel und lässt vom Deckblatt nur die Titelzeilen stehen. Was sie davor und ab dem Glossar oder Literaturverzeichnis auslässt, meldet sie mit Seite und Wortzahl, bei Fußnoten mit der Zahl der Seiten und Wörter. Bei anderen PDFs, etwa Romanen, die Hörfassung besonders genau ansehen. Fußnoten entfallen nur unter einem Fußnotenstrich und, wenn er gezeichnet ist, nur in kleinerer Schrift als der Text darüber; sonst liest die Stimme sie mit. **Zweispaltige PDFs eignen sich nicht:** Die Zeilen beider Spalten geraten ineinander.
- **Gescannte PDFs** ohne Textebene brauchen eine Texterkennung (`brew install tesseract tesseract-lang`). Danach erkennt `pdf_zu_text.py` Seiten ohne Text selbst, auf Deutsch. Scheitert die Erkennung, nennt eine Meldung die Seiten, die deshalb fehlen. Geprüft ist das nur an drei gescannten Seiten aus Drucksachen des Bundestags; einzelne Zeichen las Tesseract dort falsch („ı5. September“ statt „15. September“).

### Wofür Stimmwerk nicht gedacht ist

- **Hörbücher zum Verkauf oder Veröffentlichen fremder Texte.** Stimmwerk prüft keine Rechte. Wer ein Hörbuch weitergibt, braucht die Rechte am Text.
- **Fremde Stimmen nachbilden.** Eine Stimme aus der Aufnahme einer anderen Person nur mit deren Erlaubnis anlegen.
- **Belletristik mit verteilten Rollen.** Eine Stimme liest den ganzen Text, ohne Rollen und ohne Kapitelmarken in der MP3.

## Voraussetzungen

Diese Liste gilt für den Klon. Was die Mac-App braucht, steht unter [Schnellstart](#schnellstart).

- **Ein Mac mit Apple Silicon** (M1 oder neuer) **oder Linux x86_64 mit NVIDIA-Karte** (Treiber ab 580, RTX 20xx oder neuer, rund 7 GB freier Grafikspeicher, glibc ab 2.35: Ubuntu 22.04, Debian 12, Fedora 36 oder neuer, nicht RHEL 9 und nicht Alpine; geprüft ist Ubuntu 24.04)
- **Oder Windows 11 x64** mit einer Grafikkarte, die Vulkan kann, und 2,5 GB freiem Grafikspeicher, 8 GB freiem Arbeitsspeicher (gemessen 5,8 GB), [Git für Windows](https://git-scm.com/download/win) (Git Bash), Python 3.12 (`winget install Python.Python.3.12`) oder uv (`winget install astral-sh.uv`), ffmpeg mit ffplay (`winget install Gyan.FFmpeg`) und die Visual-C++-Laufzeit (`winget install Microsoft.VCRedist.2015+.x64`). Dort holt `einrichten.sh` auch llama.cpp (34 MB) und die Modelldateien (rund 3 GB) und misst zum Schluss, wie schnell die Karte spricht.
- **Platz:** rund 0,5 GB für die Programme (unter Linux 3,4 GB) und 3 GB für die Sprachmodelle
- **Internet für den Download der Modelle** beim ersten Lauf; danach geht alles auch ohne Netz. Mit Netz fragt Stimmwerk unter macOS und Linux bei jedem Laden des Sprachmodells nach einem neueren Stand, siehe [SECURITY.md](SECURITY.md#was-ins-netz-geht)
- [Homebrew](https://brew.sh) mit `ffmpeg` (`brew install ffmpeg`), für Word- und Markdown-Dateien zusätzlich `pandoc`; unter Linux `sudo apt install ffmpeg libportaudio2 pandoc` (Fedora: `sudo dnf install ffmpeg-free portaudio pandoc`)
- [uv](https://docs.astral.sh/uv/) (`brew install uv`, empfohlen, besorgt Python selbst) oder Python 3.10 bis 3.12 (`brew install python@3.12`)
- [Claude Code](https://claude.com/claude-code) für den Gesprächsmodus; für Hörbücher optional, für die geführte Einrichtung

## Verwendung

### Mac-App für den Gesprächsmodus

Die App für die Menüleiste bringt ein eigenes Python mit und braucht zum Laufen weder Homebrew noch ffmpeg. Das Menü bietet:

- **Stimme:** Auswahl, Tempo, Probe und ein Regler für die Lautstärke der Stimme (nicht des Macs).
- **Anhalten und wiederholen:** Pause und Weiter, Stopp, Nochmal und Verpasstes nachhören, dazu systemweite Tastenkürzel für Stopp, Pause, Nochmal und Stumm (ab Werk aus).
- **Verlauf:** vertont frühere Antworten neu, auch solche, die still blieben. Mit ⌥ liest er die ganze Antwort vor statt der Kurzfassung.
- **Stumm:** ganz, für eine gewählte Dauer oder für einzelne Projekte auf Zeit.
- **Rücksicht auf anderen Ton:** Pause, solange ein anderes Programm das Mikrofon benutzt, Sprechen nur über Kopfhörer, und Musik und Videos anderer Programme leiser, solange Stimmwerk spricht (ruht, solange SoundSource läuft).
- **Sprechmarke in Apps zeigen:** In Apps wie T3 Code steht unter der Antwort, was vorgelesen wird.
- **Vorrat fester Ansagen:** Daraus klingen Freigaben und Rückfragen ohne Rechnen. Einzelne Aufnahmen lassen sich neu vertonen.

**Markierten Text vorlesen:** Markiere in einem anderen Programm Text und wähle nach einem Rechtsklick „Mit Stimmwerk vorlesen“, je nach Programm im Untermenü „Dienste“, sonst im App-Menü unter „Dienste“. Der Text klingt sofort, mit Stimme und Tempo aus dem Menü, auch wenn Stimmwerk stumm geschaltet ist. Eine laufende Antwort endet dafür, Rückfragen von Claude folgen danach. Derselbe Text noch einmal beendet das Vorlesen. Zeilenumbrüche und Trennstriche aus PDFs und Mails fügt Stimmwerk zusammen, Webadressen lässt es weg. Öffne die App nach der Installation einmal, sonst fehlt der Eintrag.

**Kurzbefehle:** Die App bietet der Kurzbefehle-App fünf Aktionen an: „Mit Stimmwerk sprechen“, „Stimmwerk stoppen“, „Stimmwerk pausieren“, „Stimmwerk stumm schalten“ (stumm für eine Dauer, ab Werk 2 Stunden, oder laut) und „Stimmwerk-Lautstärke festlegen“. Ab macOS 26 lassen sie sich dort auch in eine Automation setzen, etwa „Nicht stören“ ein: stumm, „Nicht stören“ aus: laut. Stumm und Laut wirken auf allen eingerichteten Geräten, und Laut hebt auch ein Stumm auf, das du von Hand gesetzt hast. Die übrigen Aktionen gelten nur für diesen Mac.

- Öffne die App nach der Installation einmal, sonst kennt die Kurzbefehle-App ihre Aktionen nicht. Starte einen neuen Kurzbefehl einmal von Hand und wähle „Immer erlauben“, bevor er in einer Automation läuft.
- „App geschlossen“ löst erst aus, wenn die App beendet wird, nicht schon beim Schließen ihres Fensters.
- Läuft die App nicht, startet eine Aktion sie, und macOS schließt sie rund 30 Sekunden danach wieder. Hast du sie inzwischen selbst benutzt, etwa ihr Menü geöffnet, bleibt sie offen.
- Eine Lautstärke außerhalb von 0 bis 100 Prozent, etwa aus einer Variablen, meldet der Kurzbefehl als Fehler.
- Für Meetings gibt es schon „Pause bei Mikrofon“ im Menü der App. Sie hält Stimmwerk an, solange ein anderes Programm das Mikrofon benutzt, und braucht keinen Kurzbefehl.
- Unter macOS 27 belegt jeder Kurzbefehl, den das Terminal startet, dauerhaft 1 bis 2 MB Speicher, solange Live-Aktivitäten für Kurzbefehle eingeschaltet sind. Für Automationen ist das nicht gemessen. Laufen deine sehr oft, schalte sie in den Systemeinstellungen unter Menüleiste > Live-Aktivitäten für Kurzbefehle aus.

Liegen Klon und App auf einem Mac, nutzt die App den Kern, auf den die Hooks zeigen. Einzelheiten stehen in [app/README.md](app/README.md).

### Texte und PDFs vertonen

```bash
./vorlesen.sh skript.pdf                         # -> skript_hoerfassung.txt und skript.mp3
./vorlesen.sh -v dozent text.txt                 # andere Stimme
./vorlesen.sh -t 1.0 text.txt                    # ohne Beschleunigung (Standard 1.20)
./vorlesen.sh --mit-atem text.txt                # Atemgeräusche nicht absenken
./vorlesen.sh -o hoerbuch.mp3 text.txt           # eigener Name (nur bei einer Datei)
./vorlesen.sh kapitel*.txt                       # mehrere Dateien, je eine MP3
./vorlesen.sh -z text.json text.txt              # dazu Zeitmarken je Stück
./vorlesen.sh -l                                 # vorhandene Stimmen
.venv/bin/python werkzeuge/pruefen.py text.txt   # Problemstellen und Dauer vorab
```

Der erste Aufruf lädt die Sprachmodelle und braucht deshalb einige Minuten länger. Während der Vertonung meldet `vorlesen.sh` den Fortschritt als `Stück 12/470 (95 s)`.

**Eingaben:** `.txt` direkt; `.md`, `.docx`, `.odt` und `.epub` über pandoc; `.pdf` über die Hörfassung. In Textdateien trennen Leerzeilen die Absätze. Gibt es keine Leerzeilen, ist jede Zeile ein Absatz. Nach jedem Absatz macht die Stimme eine längere Pause.

Enthält eine Textdatei viele Abkürzungen, sie vorher durch die Hörfassung schicken: `.venv/bin/python werkzeuge/hoerfassung.py text.txt`. Die Hörfassung macht aus jedem nummerierten Kapitel („1 Einleitung“) einen Absatz. Hat der Text keine solchen Überschriften, wird er ein einziger Absatz.

**Dauer:** Auf einem Mac mini M4 Pro entstehen etwa 2,6 Sekunden Audio pro Sekunde Rechenzeit. Faustregel bei Tempo 1,2: Hörbuchminuten sind etwa Wörter durch 150, Rechenminuten etwa Wörter durch 325. Ein Text mit 22 000 Wörtern ergab 2,5 Stunden Hörbuch in gut einer Stunde Rechenzeit. Gemessen wurde das vor dem [Nachlauf am Satzende](#was-beim-vorlesen-passiert), der rund 15 % Rechenzeit dazukostet.

Ein MacBook Pro M1 mit 16 GB ist rund dreimal langsamer. Ein Testtext mit 5 100 Wörtern ergab dort 41 Minuten Hörbuch in 56 Minuten Rechenzeit, also 0,9 Sekunden Audio pro Sekunde Rechenzeit. Der M4 Pro brauchte für denselben Text 19 Minuten. Faustregel für den M1: Rechenminuten sind etwa Wörter durch 90.

Lange Texte am besten über Nacht laufen lassen. `caffeinate -i ./vorlesen.sh langer-text.txt` verhindert, dass der Mac einschläft. Bei einem MacBook das Netzteil anschließen und den Deckel offen lassen.

**Abbruch und Fortsetzen:** Jedes fertige Stück liegt sofort in einem Ordner neben der MP3, etwa `text.stuecke/` für `text.mp3`. Bricht der Lauf ab (Ctrl-C, Absturz, leerer Akku), setzt derselbe Aufruf beim ersten fehlenden Stück fort. Wer dazwischen die Stimme oder `--mit-atem` ändert, bekommt alle Stücke neu, damit sich keine zwei Stimmen mischen. Ist die MP3 fertig, löscht `vorlesen.sh` den Ordner. Bis dahin braucht er rund 170 MB je Stunde Audio.

**Zeitmarken:** `./vorlesen.sh -z text.json text.txt` schreibt neben der MP3 für jedes Stück den Text und die Sekunden, in denen es zu hören ist, dazu Stimme, Tempo, Gesamtdauer und eine Prüfsumme des Eingabetexts. Die Werte sind gezählte Samples, keine Erkennung. Bei Tempo 1,0 sind sie exakt, sonst durch das Tempo geteilt; in einer Probe vom 29.11.2026 wich die Gesamtdauer bei 1,0 und 1,2 um 0,02 Sekunden von der MP3 ab. Geschrieben wird die Datei erst nach der fertigen MP3. Daraus lassen sich Videos mit dem gerade gesprochenen Text im Bild bauen.

**Stücke prüfen:** Das Modell würfelt jedes Stück neu; selten klingt eines nach einem anderen Sprecher oder enthält ein falsches Wort. `--stimme-pruefen 0.95` vergleicht jedes Stück ab 1,5 Sekunden mit der Referenz der Stimme und erzeugt es bei Abweichung bis zu dreimal neu. Der Wert 0,95 ist mit einer einzigen geklonten Stimme gemessen (196 Stücke, 26.12.2026) und kann bei anderen Stimmen abweichen. In einer blinden Hörprobe mit ihr klangen alle fünf Stücke unter 0,95 fremd, dazu eins mit 0,959; 0,96 erkennt auch das und spricht rund 2 statt 0,7 von 100 Stücken neu. Bei Frauenstimmen erkennt das Maß weniger: Gegen `kollegin-jung` kam die Männerstimme `erzaehler` auf bis zu 0,965, `kollegin` auf bis zu 0,988 (28.12.2026). `--pruefbefehl PROGRAMM` ruft je Stück ein eigenes Programm mit der WAV und einer Datei mit dem Text auf, etwa eine Spracherkennung. Bleibt ein Stück auffällig, nimmt `vorlesen.sh` die beste Fassung und meldet es.

### Befehlsübersicht

Ausgabe von `./vorlesen.sh -h`:

```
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
```

### Im Browser vertonen

Für kurze und mittlere Texte bis 20 000 Zeichen gibt es eine Webseite, die nur auf diesem Rechner erreichbar ist:

```bash
./webseite.sh                  # starten und den Browser öffnen, Strg+C beendet
./webseite.sh --einrichten     # macOS: beim Anmelden starten, danach genügt ein Lesezeichen
./webseite.sh --entfernen      # den Start beim Anmelden wieder abschalten
./webseite.sh --port 8096      # anderer Port als 8095
```

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="bilder/webseite-dunkel.png">
  <img src="bilder/webseite-hell.png" alt="Die Webseite: links ein eingefügter Text mit Stimmwahl und dem Knopf „Vertonen“, rechts der Player mit Tempo-Regler und „MP3 speichern“, darunter die letzten Vertonungen" width="900">
</picture>

Links steht der Text (einfügen oder eine `.txt` hineinziehen; PDF und Word gehen nur mit `vorlesen.sh`), darunter die Stimme, auch eine eigene. Rechts lässt sich das Ergebnis anhören, im Tempo von 0,5 bis 2,0 verstellen und als MP3 speichern; darunter stehen die letzten Vertonungen. Ist die Vertonung fertig, klingt ein kurzer Signalton, auch wenn der Tab im Hintergrund liegt; ein Haken schaltet ihn ab. Ein anderes Tempo rechnet nur ffmpeg um, in ein bis zwei Sekunden auch bei 20 Minuten Ton. Die Vorgabe ist 1,0, nicht 1,2 wie bei `vorlesen.sh`.

**Eine Stelle ändern:** Nach dem Vertonen bleibt der Text stehen. Wer ein Wort ändert und wieder vertont, bekommt nur das betroffene Stück neu, meist einen Absatz (Stücke haben bis zu 450 Zeichen). Der Rest kommt aus der geladenen Vertonung, solange die Stimme dieselbe ist. Ein unveränderter Text entsteht ganz neu und heißt dann „Fassung 2“. Scheitert eine Stelle, zeigt die Seite sie, und „Erneut versuchen“ setzt mit den fertigen Stücken fort.

**Absätze:** wie bei `vorlesen.sh`, siehe „Eingaben“ oben. Hat ein Text ohne Leerzeilen Umbrüche mitten im Satz, etwa aus einer Mail, weist die Seite darauf hin und verbindet die Zeilen auf Klick. Abkürzungen und Daten schreibt sie nicht aus.

**Ablage:** Jede Vertonung liegt mit Text und Ton in `~/.cache/stimmwerk/vertonungen/` und wird nach 30 Tagen gelöscht. Die Dateien liest nur das eigene Benutzerkonto. Unter macOS nimmt die Seite den Ordner von Time Machine aus. Löschen geht jederzeit auf der Seite.

**Start beim Anmelden:** `--einrichten` legt einen LaunchAgent an (`~/Library/LaunchAgents/io.github.fidpa.stimmwerk.webseite.plist`). macOS führt ihn in den Systemeinstellungen unter „Anmeldeobjekte“; ist er dort abgeschaltet, startet die Seite nicht. Der Server lädt kein Sprachmodell, das übernimmt je Auftrag ein eigener Prozess. Nach einem Update und nach dem Verschieben des Ordners denselben Befehl noch einmal aufrufen, vor dem Löschen des Ordners `--entfernen`. Das Protokoll steht in `~/Library/Logs/stimmwerk/webseite.log` und nennt weder Text noch Stimme.

**Schutz:** Der Server nimmt nur Verbindungen von 127.0.0.1 an und weist Anfragen ab, die eine andere Webseite im Browser auslöst. Eine Anmeldung gibt es nicht: Andere Programme auf demselben Rechner können ihn ansprechen, auch unter einem anderen Benutzerkonto. Wer den Rechner teilt, startet die Seite deshalb besser nur bei Bedarf. Von einem anderen Gerät geht es über einen Tunnel mit demselben Port: `ssh -L 8095:127.0.0.1:8095 mac`, dann dort `http://127.0.0.1:8095/` öffnen. Was sonst auf der Platte liegt und ins Netz geht, steht in [SECURITY.md](SECURITY.md).

**Grenzen:** Der Browser muss `Sec-Fetch-Site` senden, das tun Safari ab 16.4, Chrome ab 76 und Firefox ab 90; geprüft ist die Seite in Chromium und WebKit, in Safari selbst nur Vertonen und Signalton, in Firefox nicht. Es rechnet immer nur eine Vertonung. Spricht währenddessen der [Sprechdienst](#sofort-sprechen-statt-vorlesen), teilen sich beide den Grafikprozessor, und seine Antworten beginnen einige Sekunden später. Unter Linux ist das Vertonen mit echtem Modell geprüft (23.12.2026, Ubuntu mit RTX 2000 Ada, über Skriptaufrufe statt in einem Browser): Die erste Vertonung brauchte 84 Sekunden für 14 Sekunden Ton, die zweite 10 Sekunden für 10 Sekunden Ton. Unter Windows gibt es die Seite nicht.

### Sofort sprechen statt vorlesen

Für kurze Texte, die gleich hörbar sein sollen, etwa die Antworten eines KI-Assistenten, gibt es `sprechen.sh`. Es schreibt keine MP3, sondern spricht direkt aus dem Lautsprecher:

```bash
./sprechen.sh "Ich bin fertig, die Tests laufen."   # sprechen, kehrt sofort zurück
echo "Text" | ./sprechen.sh -v dozent -t 1.1       # Text von stdin, andere Stimme
./sprechen.sh --lauter 8 "Auch bei Musik hörbar."   # 8 dB lauter, mit Limiter
./sprechen.sh --warten "Probe."                    # warten und Zeiten als JSON zeigen
./sprechen.sh --stopp                              # Ausgabe abbrechen, Warteschlange leeren
./sprechen.sh --status                             # Zustand, Ladezeit, letzter Auftrag
./sprechen.sh --vorstart                           # Dienst starten, sofort zurück
./sprechen.sh --beenden
```

Der erste Aufruf startet im Hintergrund einen Dienst (`werkzeuge/sprechdienst.py`), der das Modell geladen hält und über einen Unix-Socket Aufträge annimmt. Er teilt den Text in Sätze und erzeugt den nächsten, während der vorige klingt. Nach 20 Minuten ohne Auftrag beendet er sich und gibt den Speicher frei; `SPRECHDIENST_LEERLAUF` (Sekunden, in der Umgebung oder in `~/.config/stimmwerk/sprechen.conf`) setzt eine andere Zeit.

**Stimme, Tempo, Atem:** wie bei `vorlesen.sh`, ebenso die Prüfung je Stück. Ein Stück, das zweimal misslingt, wird übersprungen statt den Auftrag abzubrechen. Das Tempo rechnet ffmpeg (atempo); ohne ffmpeg, etwa in der Mac-App ohne Homebrew, rechnet es der Dienst selbst (WSOLA in numpy). Die Gewichte der Atemerkennung lädt er beim Start mit. Fehlen sie, etwa beim ersten Start ohne Netz, spricht er mit Atem, und `--status` nennt `"atem": "fehler"`.

**Protokoll:** `~/Library/Logs/stimmwerk/sprechdienst.log`, unter Linux und Windows `~/.local/state/stimmwerk/sprechdienst.log`. Ab 2 MB beginnt der nächste Start eine neue Datei, drei ältere bleiben als `.1` bis `.3`. Je Auftrag steht dort eine Zeile mit den abgesenkten Atemzügen (`atemzuege`) und den Zeitpunkten bis zum ersten hörbaren Ton, die `werkzeuge/kette.py` auswertet ([Wartezeiten messen](integrationen/claude-code/README.md#wartezeiten-messen)). Version und Ort des Dienstes nennt `--status` unter `version` und `kern`.

**Ausgabegerät:** Unter Linux spielt der Dienst über das Standardgerät von PortAudio; `SPRECHEN_AUSGABE` (Name oder Nummer aus `python -m sounddevice`) wählt ein anderes. Lässt sich die Ausgabe nicht öffnen, etwa weil ein USB-Gerät neu verbunden wurde, liest der Dienst die Geräteliste neu und versucht es noch einmal. Scheitern zwei Antworten in Folge, meldet `--status` die Störung unter `ausgabe`, ebenso `pruefen` und das Symbol der Mac-App.

**Wenn der Dienst hängt:** Kehrt ein Aufruf an die Tonausgabe 10 s lang nicht zurück oder kommt ein Auftrag 60 s lang nicht weiter, startet der Dienst sich selbst neu, und der neue spricht, was noch wartete. Neben dem Protokoll liegt dann ein Mitschnitt aller Threads (`haenger-<Zeit>-<PID>.txt`, die letzten drei bleiben). Nach zwei solchen Neustarts in zehn Minuten startet ihn erst der nächste Auftrag wieder. `--status` nennt einen Hänger unter `stillstand` und den letzten Neustart unter `erholt`; `--beenden` beendet auch einen Dienst, der nicht mehr antwortet.

**Unter Windows** gibt es keine Unix-Sockets. Der Dienst lauscht dort auf 127.0.0.1 an einem freien Port, den er mit einem Token in `~/.cache/stimmwerk/sprechdienst.adresse` ablegt, und weist jede Anfrage ohne dieses Token ab. Er spielt nichts selbst ab und nimmt nur Aufträge mit `--liefern` oder `--datei` an; ein Stopp bricht schon den laufenden Satz ab.

**Lautstärke:** Die Stimmen liegen bei rund −21 LUFS (Lautheit nach EBU R 128), Musik bei Streamingdiensten bei rund −14 LUFS. Neben Musik geht die Stimme deshalb unter. `--lauter DB` hebt sie um 0 bis 15 dB an, ein Limiter hält die Spitzen bei −1,5 dBFS. Beides rechnet der Dienst selbst, ohne ffmpeg. Mit `--lauter 8` lag `marketing.wav` bei −14,0 LUFS und einer Spitze von −1,3 dBTP (gemessen am 29.11.2026 mit `ffmpeg -af ebur128`). Ohne die Option bleibt der Pegel wie erzeugt. Eine Kurzform gibt es nicht, weil `-l` bei `vorlesen.sh` die Stimmen auflistet.

**Mehrere Aufrufer:** Nutzen mehrere Sitzungen eines Assistenten denselben Dienst, gibt jede mit `--quelle ID` eine Kennung mit, beim Sprechen wie beim Stoppen. Zeitangaben `MS` sind Epoch-Millisekunden.

- **`--stopp --quelle ID`** bricht nur die Aufträge dieser Sitzung ab, die Antworten der anderen laufen weiter. `--stopp` ohne `--quelle` bricht alles ab. Mit `--sonst-aktuell` dazu trifft ein Stopp, der für die Quelle nichts findet, den Auftrag einer anderen, den der Dienst gerade selbst abspielt (nicht einen mit `--liefern`). Der Aufruf gibt dann aus, was er getroffen hat (`eigene`, `aktuell`, `nichts`).
- **`--ansage "Aus Projekt X."`** stellt diesen Satz voran, wenn zuletzt eine andere Quelle sprach. So hört man, von wem die Antwort kommt.
- **`--vorrang`** ist für Rückfragen und Freigaben gedacht, auf die jemand antworten soll. Der Auftrag kommt vor die wartenden Aufträge anderer Quellen, die wartenden seiner eigenen Quelle nimmt er mit nach vorn. Was gerade klingt, spricht vorher zu Ende. Liegt die Datei `~/.cache/stimmwerk/ausreden-aus` (`claude_sprechen.py ausreden aus`), hält eine Antwort einer anderen Quelle, die der Dienst selbst spielt, stattdessen nach dem laufenden Satz an; der Rest folgt nach dem Auftrag mit Vorrang, wieder mit Ansage. Für einen Auftrag mit `--liefern` gilt `--vorrang` nicht, er klingt auf einem anderen Gerät.
- **`--abloesen MS`** beendet die Aufträge mit Vorrang derselben Quelle, die vor diesem Zeitpunkt entstanden, wartende und den, den der Dienst gerade selbst spielt. Denn eine Rückfrage ist erledigt, sobald dieselbe Sitzung weitergeht. Gewöhnliche Antworten und Aufträge anderer Quellen bleiben.
- **`--subagent`** kennzeichnet einen Auftrag aus einem Subagenten. Ihn beendet nur ein jüngerer, der ebenso gekennzeichnet ist, denn der Subagent wartet noch, wenn die Sitzung weitergeht.
- **`--bis-ergebnis ID --transkript DATEI`** beendet einen Auftrag, sobald im Transkript von Claude Code das Ergebnis zum Werkzeugaufruf `ID` steht, bei einer Rückfrage also mit der Antwort. Mit `--nur-erfolg` zählt ein Fehler nicht als Ergebnis, mit `--ergebnis-ab MS` keines von davor, außer einem Fehler aus den letzten 0,3 s. Kennt der Aufrufer die Kennung noch nicht, nennt er statt `--bis-ergebnis` mit `--kennung-aus DATEI` eine Datei, in die er sie später schreibt. Der Dienst sieht alle 0,1 s nach, solange der Auftrag wartet oder klingt; mit `--liefern` und `--datei` geht das nicht zusammen.
- **`--zwischen MS`** macht einen Auftrag zum Zwischensatz. Er wartet wie eine Antwort und verfällt nach 20 s Warten. Solange er nicht klingt, beenden ihn ein Auftrag mit `--abloesen` und ein jüngerer Zwischensatz derselben Quelle. Der Dienst bringt ihn auf den Pegel der Antworten mit derselben Stimme.

**Markierter Text:** Mit `--markiert` spricht der Dienst einen Text, den du in einem anderen Programm markiert hast, vor allem anderen; die Mac-App ruft es so auf. Was der Dienst gerade spielt, endet, eine Rückfrage oder Freigabe folgt danach, und eine Pause von Hand hört auf. `~/.cache/stimmwerk/stumm` und „Nur mit Kopfhörer“ gelten dafür nicht, erst wer danach stumm schaltet, beendet ihn. Der Aufruf gibt `angenommen` aus, mit dem Zusatz `Modell lädt`, wenn der erste Ton noch einige Sekunden dauert, oder `beendet`, wenn derselbe Text schon klang. Er endet mit Exit 1 bei belegtem Mikrofon („Pause bei Mikrofon“), ohne Tonausgabe und bei mehr als 100 000 Zeichen. `--stopp --markiert` beendet nur diesen Text. „Nochmal“ spielt ihn nicht, und im Verlauf steht er nicht.

**Vorrat fester Ansagen:** Mit `--fest TEIL` nennt der Aufrufer einen festen Teil des Textes, etwa „Claude wartet auf deine Freigabe für einen Befehl:“. Der Dienst rechnet ihn einmal, prüft die Aufnahme auf Dauer und ein sauberes Ende und legt sie unter `~/Library/Caches/stimmwerk/vorrat/` ab (unter Linux `~/.cache/stimmwerk/vorrat/`); danach spielt er sie ohne Rechnen, den Rest des Textes rechnet er, während sie klingt. Eine neue Stimme, ein anderes Tempo oder ein Update von mlx-audio ergibt neue Aufnahmen, nach 30 Tagen wird jede neu gerechnet. Liegt die Datei `~/.cache/stimmwerk/vorrat-aus`, spricht der Dienst wie ohne Vorrat. Einzelheiten stehen in [integrationen/claude-code/README.md](integrationen/claude-code/README.md#vorrat-fester-ansagen).

**Für ein anderes Gerät rechnen:** Mit `--liefern` spielt der Dienst nichts ab, sondern schreibt den Ton Satz für Satz als 16-Bit-PCM (24 kHz, mono) nach stdout. Über ssh aufgerufen, rechnet der Mac oder ein Linux-Rechner mit NVIDIA-Karte, und ein Player auf dem anderen Gerät spielt ab, auch auf einem Gerät, das selbst nicht rechnen kann:

```bash
echo "Das ist ein Satz vom Mac." | ssh mac '~/stimmwerk/sprechen.sh --liefern -' | aplay -q -t raw -f S16_LE -r 24000 -c 1
```

**Als Datei:** Mit `--datei` legt der Dienst die Sprache als MP3 (64 kbit/s, über soundfile, ohne ffmpeg) unter `~/Library/Caches/stimmwerk/dateien/` ab (unter Linux `~/.cache/stimmwerk/dateien/`) und gibt den Pfad aus, etwa zum Einbetten in eine Chat-Oberfläche. Bricht der Auftrag vorher ab, durch einen Stopp, `/sprechen stumm` oder einen Fehler beim Rechnen, endet der Aufruf mit Exit 1 und ohne Datei. Dateien älter als sieben Tage löscht der nächste Aufruf. Auf einem Gerät ohne eigene `.venv` holt `sprechen.sh --datei` den Ton über ssh von einem Rechner, der rechnen kann (`integrationen/claude-code/README.md`, „Ohne MLX“).

**Claude Code:** Fertig angebunden ist der Dienst an Claude Code. Mit `/sprechen` hängt Claude jeder Antwort eine kurze, für das Ohr geschriebene Fassung an. Ein Hook gibt sie an `sprechen.sh`, ein zweiter hält die Stimme bei einem Stoppwort an, und ein dritter sagt an, wenn ein Fehler der API Claude anhält, etwa am Nutzungslimit, mit der Uhrzeit, ab der es weitergeht. Optional sind ein Hook, der den Modus in jeder Sitzung von Anfang an einschaltet, drei, die Rückfragen samt Optionen und Freigaben sofort ansagen, und einer, der die Marke in Apps wie T3 Code als Zeile unter der Antwort zeigt. `claude_sprechen.py pruefen` meldet, ob auf einem Gerät alles dafür da ist. Hook-Skript, Command und Einrichtung: [integrationen/claude-code/](integrationen/claude-code/README.md). Dieselben Hooks laufen auch in der Codex CLI von OpenAI; dort heißt der Befehl `$sprechen`, und eingerichtet wird von Hand ([In Codex](integrationen/claude-code/README.md#in-codex)).

Aus einer macOS-Sandbox heraus (etwa aus dem Shell-Werkzeug eines KI-Agenten) läuft der Dienst nicht: Dort fehlen Metal und Unix-Sockets. Ein Hook oder ein Terminal startet ihn außerhalb.

**Ganze Sätze:** Für ein einzelnes Wort liefert das Modell oft kein Audio. `"Probe."` blieb im Test stumm, und `--warten` meldete `"ausgelassen": 1`; `"Der Gesprächsmodus ist an."` war nach knapp zwei Sekunden zu hören (gemessen am 26.11.2026 auf einem Mac mini M4 Pro, Dienst schon geladen).

## Was beim Vorlesen passiert

1. **Hörfassung (nur PDF):** `werkzeuge/hoerfassung.py` holt den Fließtext aus dem PDF und bereitet ihn auf, wie unter [Funktionen](#funktionen) beschrieben. Die Hörfassung landet als `<name>_hoerfassung.txt` neben dem PDF. **Liegt diese Datei schon dort, nutzt `vorlesen.sh` sie unverändert.** So bleiben Korrekturen von Hand erhalten. Zum Neuerzeugen die Datei löschen.
2. **Vertonung:** Die Stimme liest den Text in Stücken von bis zu 450 Zeichen, geteilt an Satzenden. Längere Stücke erzeugt das Modell unzuverlässig. Findet das Modell für ein Stück kein Ende oder liefert es kein Audio, versucht `qwen.py` das Stück ein zweites Mal und bricht sonst mit Fehler ab.
   **Satzende mit Nachlauf:** Am Ende eines Stücks bricht das Modell den letzten Laut ab, der Ton fällt in 10 bis 40 ms auf Stille statt in 40 bis 100 ms wie zwischen zwei Sätzen. Deshalb spricht es hinter jedem Stück das Füllwort „Ja.“, und `qwen.py` schneidet in der Pause davor. Passt das Muster nicht (Füllwort zu kurz, zu lang oder ohne Pause davor), folgen zwei neue Versuche, danach der Weg ohne Füllwort; die Zusammenfassung am Ende nennt diese Stücke. Kostet rund 15 % mehr Rechenzeit (19.12.2026 auf einem Mac mini M4 Pro: 177 s statt 153 s für 294 s Ton).
   **Temperatur 0,5:** Die Temperatur bestimmt, wie frei das Modell unter den nächsten Lauten wählt; seine Vorgabe ist 0,9. Beim Vertonen gilt auf dem Mac und unter Linux 0,5, weil der Nachlauf damit öfter gelingt: Von 633 Stücken einer geklonten Stimme blieben 30 statt 88 ohne Nachlauf, und die Rechenzeit sank um 22 %. Unter 0,95 Stimmähnlichkeit lag keins statt fünf; um seltenere fremde Stimmen zu beweisen, sind das zu wenige. In blinden Hörproben mit drei Stimmen klang 0,5 nie schlechter (26.12.2026). Der Gesprächsmodus und Windows behalten die Vorgabe des Modells.
3. **Atem absenken:** `werkzeuge/atem.py` erkennt die Atemzüge und macht sie um 18 dB leiser. Die Pausen bleiben gleich lang.
4. **Tempo und MP3:** Die Stimme spricht von sich aus rund 125 Wörter pro Minute. `vorlesen.sh` beschleunigt beim Umwandeln in MP3 auf das 1,2-Fache, also rund 150 Wörter pro Minute. Das ist ein übliches Hörbuchtempo. Die Tonhöhe bleibt gleich.

## Hörfassung prüfen

`werkzeuge/pruefen.py` listet die Stellen, an denen meist Nacharbeit nötig ist, und schätzt Länge und Rechenzeit. Die Korrektur passiert von Hand in der Hörfassung:

| Problem | Beispiel | Abhilfe |
|---------|----------|---------|
| Wörter, die das PDF an der Silbentrennung zerrissen hat | „AI GENERA-TED“ | zusammenschreiben |
| Einheiten als Kürzel | „945 TWh“ | ausschreiben, hier „Terawattstunden“ |
| Beschriftungen aus Grafiken, die als Text mitkommen | „Input Layer an Hidden Layern“ | Satz löschen |
| Eigennamen in Großbuchstaben | „LAION“ kam als „Leon“ heraus | probehalber vertonen und anhören, bei Bedarf nach Aussprache schreiben |
| Aufzählung falsch erkannt | „Nummer 19: Jh.“ | richtigstellen |
| Zusammengesetzte Wörter, deren zweiter Teil mit „ie“ beginnt | „Inkassodienstes“ kam als „Inkasso-di-enstes“ heraus | mit Bindestrich schreiben: „Inkasso-Dienstes“ |
| Mehrere Geldbeträge mit Komma in einem Satz | bei „51,50 Euro, die Hälfte davon 25,75 Euro“ verhaspelte sich die Stimme | wie gesprochen schreiben: „51 Euro 50“ |
| „KI“ allein | kam als englisches „Kej-I“ heraus, „KI-Verordnung“ dagegen richtig | korrigiert die Hörfassung selbst: „Ka-I“, auch in „KI- und …“; vor einem Wortteil wie in „KI-Verordnung“ bleibt „K-I“ |
| Englischer Wortteil in einem zusammengesetzten Wort | „Mailentwurf“ begann wie „Mai“, „Websuche“ klang merkwürdig | mit Bindestrich schreiben: „Mail-Entwurf“, „Web-Suche“; für Mail und Web macht das die Hörfassung selbst |
| Namen in englischer Schreibung | Vor- und Nachnamen mit „c“ am Ende oder „All-“ am Anfang kamen englisch heraus, mit „ö“ statt „a“ und englischem „all“ | nach Aussprache schreiben, also „k“ statt „c“ und „Al-“ statt „All-“; mehrere Schreibweisen im echten Satz vertonen und nach Gehör wählen, die Rücktranskription hört den Unterschied nicht |
| Lange Ziffernfolgen wie Kunden- oder Aktennummern | „40711“ klang falsch | Ziffer für Ziffer schreiben: „vier null sieben eins eins“ |
| Kurzes Wort am Satzende, vor allem einzelne Buchstaben und englische Kürzel | „Zwei Aussagen stimmen, B und C.“ klang wie „B und“, „als PDF.“ wie „als PD“ | Satz umstellen, damit das Wort nicht am Ende steht: „Die Aussagen B und C stimmen.“, „als PDF-Datei“ |
| Englisches Wort, das keine Schreibweise rettet | „Bias“ und „Automatisierungsbias“ klangen in allen Varianten falsch („Baias“, „Bai-as“, mit Bindestrich) | das deutsche Wort sprechen: „Verzerrung“, „blindes Vertrauen in die Technik“ |
| E-Mail-Adressen | eine vorgelesene Adresse eines Verteilers war unverständlich | nicht vorlesen, sondern benennen, etwa „den IT-Verteiler“ |
| Bibelstellen | „Jesaja 55,8–9“ kam als „fünfundfünfzig achtneun“ heraus | ausschreiben: „Jesaja 55, Verse 8 bis 9“, „Johannes 6, Vers 68“ |

Die ersten fünf Beispiele stammen aus den Testtexten, die neun folgenden aus den Sprechtexten zweier Schulungsvideos, die Bibelstellen aus einer Andacht. Die Fälle aus den Testtexten außer „LAION“ korrigiert die Hörfassung inzwischen selbst, Grafik-Beschriftungen aber nur direkt vor einer Bildunterschrift. Aus den Schulungsvideos korrigiert sie „KI“ sowie Mail und Web im zusammengesetzten Wort. Aufzählungszeichen mitten im Text und doppelte Bildunterschriften korrigiert sie ebenfalls. Ähnliche Fälle meldet `pruefen.py` weiterhin. Bildunterschriften („Abbildung 2: …“) werden bewusst mitgelesen.

Kürzel wie „DSGVO“ oder „LLM“ liest die Stimme ohne Hilfe als Buchstaben. Auch Prozentzeichen und Gedankenstriche liest sie richtig.

## Eigene Stimme

Jede Stimme besteht aus zwei Dateien in `stimmen/`: einer Aufnahme `<name>.wav` von 10 bis 20 Sekunden und dem darin gesprochenen Text `<name>.txt`, Wort für Wort. Die Stimme wird aus dieser Aufnahme nachgebildet. Danach `./vorlesen.sh -v <name> text.txt`.

- **Eigene Aufnahme:** ruhiger Raum, gleichmäßig gesprochen, kein Hall, keine Musik, am Ende ein vollständig ausgesprochenes Wort. Mono, 24 kHz, zum Beispiel mit `ffmpeg -i roh.m4a -ac 1 -ar 24000 stimmen/meinestimme.wav`.
- **Fremde Stimmen nur mit Erlaubnis** der Person.
- **Privater Ordner für Stimmen, die nicht ins Repo gehören**, etwa der Klon einer realen Person: `~/.config/stimmwerk/stimmen/` (unter `$XDG_CONFIG_HOME`, wenn gesetzt), oder ein Ordner in `$STIMMWERK_STIMMEN`. Darin liegen dieselben zwei Dateien. `vorlesen.sh -v <name>` und `vorlesen.sh -l` finden sie, ebenso der Sprechdienst über `./sprechen.sh -v <name>`. Gibt es einen Namen in beiden Ordnern, gilt `stimmen/`, und das Protokoll warnt. Im Gesprächsmodus spricht eine private Stimme über `SPRECHEN_STIMME` oder in den Projekten, die `SPRECHEN_STIMMEN` ihr zuordnet ([Integration](integrationen/claude-code/README.md), „Eigene Stimme je Projekt“). Im Menü der App erscheinen private Stimmen nicht, es liest nur `stimmen/`.
- **Zusatzreferenzen für den Gesprächsmodus**, freiwillig: Im Ordner `<name>/` neben `<name>.wav` liegen bis zu drei weitere Aufnahmen derselben Stimme samt Text, `fragend`, `nachdenklich` und `erzaehlend` (je `.wav` und `.txt`). Der Sprechdienst nimmt dann für ein Stück mit Frage die fragende Aufnahme, für die übrigen reihum `<name>.wav`, die erzählende und die nachdenkliche. Jeder Satz setzt die Aufnahme fort, aus der er entsteht; mit nur einer beginnt jeder Satz mit derselben Melodie. In zwei Hörproben vom 22.12.2026 mit je zwei Durchgängen stieg bei einer Stimme mit wenig Tonumfang der Umfang um rund 1,5 Halbtöne, und der Wechsel klang auch blind natürlicher; bei einer Stimme mit 7 bis 8 Halbtönen Umfang brachte er nichts. Die Aufnahmen entstehen am besten aus der Stimme selbst: einen passenden Text in einem Stück nachbilden lassen, mit einer Spracherkennung Wort für Wort prüfen und auf die Lautheit von `<name>.wav` bringen. Ein neuer Entwurf aus der Beschreibung klingt nach einer anderen Stimme. `vorlesen.sh`, feste Stücke aus dem Vorrat und Zwischensätze nutzen nur `<name>.wav`, und Stimmlisten zeigen den Ordner nicht. Der Dienst lädt die Aufnahmen einer Stimme einmal; neue oder geänderte gelten nach `./sprechen.sh --beenden`. Wie oft jede Aufnahme sprach, steht in der Endzeile `Auftrag:` des Protokolls unter `haltungen`. Eine vierte Aufnahme, `ernst`, nimmt der Dienst nie von selbst, sondern nur für einen Satz, vor dem `[ernst]` steht ([Integration](integrationen/claude-code/README.md#ernster-tonfall)).
- **Laute für den Gesprächsmodus**, freiwillig: Ein Lachen als gesprochenes „Hahaha“ klingt selten echt. Im Ordner `<name>/laute/` neben `<name>.wav` dürfen deshalb kurze Aufnahmen liegen, `<laut>_<nr>.wav` (mono, 24 kHz, höchstens 10 Sekunden), etwa `lachen_1.wav`, `lachen_2.wav` und `hm_1.wav`. Steht im Text `[lachen]`, spielt der Sprechdienst an dieser Stelle eine davon, bei mehreren nie zweimal hintereinander dieselbe. Er schneidet die Stille ab, blendet ein und aus und bringt den Laut auf die Lautheit der Stimme; die Dateien dürfen roh sein. Eine neue Datei gilt ab der nächsten Antwort. Wie man Laute schreibt, steht in der [Integration](integrationen/claude-code/README.md#laute-lachen-seufzen-hm). `vorlesen.sh` und die Webseite kennen sie nicht und lesen die Klammer als Text.
- **Die Aufnahme nicht nachbearbeiten.** Wer die Atemzüge in der Aufnahme durch Stille ersetzt, bekommt hörbar schlechtere Satzenden. Die Atemzüge senkt später ohnehin `atem.py` ab.
- **Ausnahme: Aufnahme mit Grundrauschen**, etwa der Ton eines Videos. Die nachgebildete Stimme übernimmt das Rauschen, und der Nachlauf am Satzende (siehe [Was beim Vorlesen passiert](#was-beim-vorlesen-passiert)) findet dann keine Pause unter −45 dB. Gemessen am 20.12.2026 an einem 17-Sekunden-Ausschnitt aus einem Vortragsvideo mit einem Probetext von 12 Stücken: In der Originalaufnahme griff der Nachlauf in keinem Stück, entrauscht in 6, entrauscht mit Rauschsperre in 10 (`ffmpeg -af "afftdn=nr=24:nf=-50:tn=1,agate=threshold=0.01:ratio=9:attack=5:release=120:range=0.003"`). Die Sperre dämpft auch die Atemzüge der Aufnahme; der Hörer nahm die Stimme trotzdem ab. Die Zusammenfassung von `vorlesen.sh` nennt die Stücke ohne Nachlauf; sind es viele, liegt es meist am Rauschen.

Die sieben mitgelieferten Stimmen entstanden mit dem Modell `mlx-community/Qwen3-TTS-12Hz-1.7B-VoiceDesign-8bit` aus einer Beschreibung; gesprochen wurde der Text in `stimmen/<name>.txt`.

- `erzaehler`: „Ein deutscher Hörbuch-Erzähler, männlich, mittleres Alter, sonore warme Stimme, klare Aussprache ohne Akzent. Ausdrucksstark und erzählend wie bei einem Sachbuch-Podcast: starke Satzmelodie, Fragen klingen wie Fragen, Wichtiges wird hervorgehoben.“
- `dozent`: „Ein deutscher Sprecher, männlich, mittleres Alter, warme Stimme, klare Aussprache ohne Akzent. Lebendiger, engagierter Vortrag wie ein begeisterter Dozent: betont Schlüsselwörter, variiert Tonhöhe und Tempo deutlich, macht kleine Spannungspausen vor wichtigen Punkten.“
- `andacht`: „Ein deutscher Sprecher, männlich, reifes Alter, tiefe, warme und sanfte Stimme, klare Aussprache ohne Akzent. Ruhiger, besinnlicher Vortrag wie ein Seelsorger bei einer Andacht: langsames Tempo, gelassene Satzmelodie, nachdenkliche Pausen, leise Eindringlichkeit, nie gehetzt und nie theatralisch.“ Gesprochen langsamer wird sie dadurch nicht: Bei Tempo 1.0 war eine Probe so lang wie mit `erzaehler` und `dozent`. Der Unterschied liegt im Ton.
- `marketing`: „Ein deutscher Sprecher, männlich, mittleres Alter, warme, natürliche Stimme, klare Aussprache ohne Akzent. Ruhiger Gesprächston, nah am Hörer, wie jemand, der einem Kollegen am Schreibtisch ein Werkzeug zeigt: freundlich, sicher und unaufgeregt.“ Gedacht für kurze Erklär- und Produktvideos mit Du-Ansprache, empfohlenes Tempo `-t 1.1`. Sie wurde aus sechs Läufen mit drei Beschreibungen ausgewählt. In einer Probe von 68 Wörtern lag ihr Tonhöhenumfang etwas über dem von `erzaehler` (11,9 statt 10,5 Halbtöne). An das Geschlecht in der Beschreibung hielt sich das Modell dabei nicht verlässlich: Ein Lauf mit der Beschreibung eines Mannes ergab eine Frauenstimme, beide Läufe mit der Beschreibung einer Frau ergaben Männerstimmen. Jeden Kandidaten also anhören, bevor man ihn ablegt.
- `kollege`: „Ein deutscher Sprecher, männlich, mittleres Alter, ruhige, tiefe und trockene Stimme, klare Aussprache ohne Akzent. Nüchterner, konzentrierter Ton wie ein erfahrener Entwickler, der einem Kollegen kurz den Stand berichtet: gleichmäßig, gelassen, wenig Tonhöhenschwankung, keine Spannungspausen, Fragen klingen wie Fragen.“ Sie ist die Standardstimme des Gesprächsmodus. Ihr Text klingt wie eine Antwort in Claude Code, mit Fachwörtern wie Hook, Release und Commit und einer Frage am Ende, weil die nachgebildete Stimme die Satzmelodie der Aufnahme übernimmt. Sie wurde aus sechs Läufen mit drei Beschreibungen ausgewählt. Über den Text in `stimmen/kollege.txt` lag ihr Tonhöhenumfang bei 11,1 Halbtönen, der von `marketing` über denselben Text bei 15,7 (Abstand zwischen 5. und 95. Perzentil der Grundfrequenz, gemessen am 30.11.2026 mit `librosa.pyin`). Mit der Messung oben ist dieser Wert nicht vergleichbar. Dieselbe Antwort von 33 Wörtern sprach sie bei Tempo 1.1 in 11,1 Sekunden, `marketing` in 13,4.
- `kollegin`: „A German woman in her late thirties speaking German, calm, natural female voice in a low to medium pitch, clear pronunciation without accent. Matter-of-fact, focused conversational tone, like an experienced software developer briefly telling a colleague the status: even, relaxed, little pitch variation, no dramatic pauses, questions sound like questions.“ Das Gegenstück zu `kollege` mit einer Frauenstimme, im Gesprächsmodus wählbar mit `SPRECHEN_STIMME=kollegin` oder im Menü der App; sie spricht denselben Text wie `kollege`. Sie wurde aus neun Läufen mit drei Beschreibungen ausgewählt. Die Beschreibung steht auf Englisch, weil sich das Modell an das Geschlecht in den beiden deutschen nicht hielt: Von sechs Läufen ergaben drei eine Männerstimme, ein vierter klonte sich als Männerstimme (Grundton 119 Hz). Alle drei Läufe mit der englischen Beschreibung ergaben eine Frauenstimme. Grundton 187 Hz, `kollege` 110 Hz; Tonhöhenumfang über den Text in `stimmen/kollegin.txt` 10,7 Halbtöne, `kollege` 10,9 (gemessen am 30.11.2026 wie oben, mit `fmax=500`). Die Aufnahme ist um 2,9 dB abgesenkt, sonst unbearbeitet, damit sie so laut ist wie `kollege.wav` (−23,1 LUFS); bei Tempo 1.1 und 8 dB Anhebung lagen zwei Antworten bei −16,6 und −15,9 LUFS, mit `kollege` bei −16,8 und −17,1. Die Atem-Absenkung fand in 14 Sätzen 20 Atemzüge, bei `kollege` 16; keiner der abgesenkten Abschnitte enthielt Sprache.
- `kollegin-jung`: „A German woman in her mid-twenties speaking German, warm, natural female voice in a low to medium pitch. Relaxed, friendly conversational tone, like a trusted colleague at the next desk telling you how things stand: awake and curious, calm and unhurried, lively melodic intonation, a gentle smile in the voice, questions sound like questions. Her voice is soft and round, full and mellow, not breathy. Clear standard German pronunciation without any regional accent.“ Eine jüngere Frauenstimme mit herzlicherem Ton als `kollegin`, im Gesprächsmodus wählbar mit `SPRECHEN_STIMME=kollegin-jung` oder im Menü der App. Ihr Text meldet eine gute Nachricht und endet mit einer Frage, damit die nachgebildete Stimme diese Satzmelodie übernimmt. Sie wurde aus 36 Läufen mit sechs englischen Beschreibungen ausgewählt. Die Tonlage hing an der Beschreibung: 24 Läufe mit vier Beschreibungen ohne „low to medium pitch“ lagen bei 225 bis 392 Hz, die zwölf mit dieser Angabe bei 190 bis 281 Hz. Die gewählte Aufnahme hat einen Grundton von 213 Hz und einen Tonhöhenumfang von 12,8 Halbtönen. Nachgebildet in sechs Antworten bei Tempo 1.0 lag der Grundton bei 203 bis 210 Hz und der Umfang bei 9,6 bis 11,9 Halbtönen; `kollegin` kam in drei davon auf 179 bis 187 Hz und 9,7 bis 10,1 Halbtöne (gemessen am 22.12.2026 wie bei `kollegin`). Beim Zurücklesen der sechs Antworten mit Whisper wich ein Wort ab, „ihr“ statt „dir“. Die Aufnahme ist um 0,3 dB abgesenkt, sonst unbearbeitet, und damit so laut wie `kollege.wav`; mit 8 dB Anhebung lagen die Antworten bei −15,8 bis −16,5 LUFS. Als einzige mitgelieferte Stimme hat sie eine ernste Aufnahme, `stimmen/kollegin-jung/ernst.wav`, aus acht Läufen mit der Stimme selbst nachgebildet und um 1,3 dB angehoben.

Dieselbe Beschreibung ergibt bei jedem Lauf eine etwas andere Stimme; exakt ist nur die abgelegte Datei.

## Aufbau

```
vorlesen.sh                 Text oder PDF -> MP3; der Weg im Terminal, für jede Länge
webseite.sh                 Text -> MP3 im Browser, bis 20 000 Zeichen: anhören, Tempo wählen, speichern
sprechen.sh                 kurzen Text sofort sprechen, über den Sprechdienst
einrichten.sh               legt die Python-Umgebung .venv an
requirements.txt            getestete Paketversionen
stimmen/<name>.wav, .txt    Stimmen: Aufnahme und gesprochener Text
werkzeuge/qwen.py           Vertonung in Stücken, mit Prüfung und zweitem Versuch je Stück
werkzeuge/webseite.py       Server der Webseite: Aufträge, Ablage, Schutz, LaunchAgent
werkzeuge/webseite.html     die Seite selbst, eine Datei ohne fremde Quellen
werkzeuge/sprechdienst.py   Dienst mit geladenem Modell: Satz für Satz in den Lautsprecher
werkzeuge/vorrat.py         Vorrat fester Ansagen des Dienstes: prüfen, ablegen, ohne Rechnen spielen
werkzeuge/laute.py          aufgenommene Laute im gesprochenen Text, etwa [lachen]
werkzeuge/stillstand.py     hängender Dienst oder hängendes Core Audio: erkennen, übergeben, beenden
werkzeuge/modelle.py        Sprachmodelle vorab prüfen und laden, mit Fortschritt
werkzeuge/atem.py           Atemzüge erkennen und absenken; auch einzeln für fertige Dateien
werkzeuge/zeiten.py         Zeitmarken je Stück in Sekunden der MP3 (vorlesen.sh -z)
werkzeuge/kette.py          Wartezeit vom Hook bis zum ersten Ton je Glied auswerten (Gesprächsmodus)
werkzeuge/hoerfassung.py    PDF oder Text -> vorlesbarer Text
werkzeuge/pdf_zu_text.py    Fließtext aus PDF (PyMuPDF, für Scans Tesseract)
werkzeuge/pruefen.py        Problemstellen finden, Länge und Rechenzeit schätzen
integrationen/claude-code/  Gesprächsmodus für Claude Code: Hook-Skript, Einrichtung, /sprechen, Anleitung
app/                        Mac-App für die Menüleiste: Bau, Signatur, Hülle in Swift, App-Icon
bilder/                     Bildschirmfotos für dieses README
SECURITY.md                 Sicherheitslücke melden, Sicherheitsmodell und seine Grenzen
tests/                      Test-PDF und erwartete Hörfassung; vorlesen.sh, Sprechdienst, Vorrat, Laute, hängender Dienst, Hook-Skript, Auswertung der Wartezeiten, modelle.py, Webseite und Atemerkennung ohne Modell
```

## Wie geprüft wurde

Geprüft wurde mit vier längeren Sachtexten (Skripte mit Fußnoten, Tabellen und vielen Abkürzungen) auf einem Mac mini M4 Pro, mit den Paketversionen aus `requirements.txt`. Die Rücktranskription mit einer Spracherkennung (Whisper) gab den Text vollständig wieder, und Hörproben wurden angehört.

Eine Spracherkennung schreibt aber oft die richtige Schreibweise zurück, auch wenn ein Wort nur ungefähr richtig klingt. Ein falsch betontes Wort findet nur, wer zuhört.

Die Mac-App wurde am 29.11.2026 in zwei virtuellen Maschinen (Parallels) mit macOS 15.8 und 26.7 geprüft, die zweite ohne Homebrew und zunächst ohne Command Line Tools: Download der Modelle über die App, Einrichtung im Fenster, eine echte Sitzung von Claude Code, die über die App sprach, das notarisierte DMG mit dem Quarantäne-Attribut eines Downloads. Die virtuelle Grafik ist deutlich langsamer als ein echter Mac (rund 0,5 Sekunden Audio je Sekunde Rechenzeit statt 2,6); auf einem M1 mit macOS 15 ist die App noch ungeprüft.

Auf einem MacBook Pro M1 mit macOS 15 liefen außerdem die Einrichtung ohne uv (mit Python 3.12 aus Homebrew), eine Hörprobe und ein Text mit 5 100 Wörtern, der nach der Hälfte abgebrochen und fortgesetzt wurde. Nicht ausprobiert sind Macs mit M2 und M3, echte Scans und erzählende Texte wie Romane.

Die Atemerkennung rechnet mit numpy und scipy. Gegen einen Nachbau desselben Netzes mit PyTorch und librosa fand sie am 30.11.2026 in 25 Dateien dieselben Atemzüge, die Grenzen lagen höchstens 10 ms auseinander: die damals sechs Stimmen, elf Antworten des Dienstes, eine Datei mit 145 Sekunden, eine Stereo-MP3 mit 44,1 kHz und Randfälle wie Stille und Eingaben unter 30 ms. In einem blinden Hörvergleich von zehn Antworten klang die abgesenkte Fassung nie schlechter als die mit Atem. Die Tests prüfen Merkmale und Netz gegen Werte aus jenem Nachbau (`tests/atem_referenz.py`).

Die Hörfassung prüft zusätzlich ein automatischer Test bei jeder Änderung. Ein selbst erzeugtes Test-PDF läuft durch `hoerfassung.py` und `pruefen.py`. Beide Ausgaben müssen Zeichen für Zeichen den Dateien in `tests/erwartet/` entsprechen. Die Vertonung prüft der Test nicht, weil die CI ohne Grafikkarte läuft. Die Zeitmarken prüft er trotzdem an einem echten Lauf von `qwen.py`: Liegen alle Stücke schon fertig im Stückordner, lädt `qwen.py` kein Modell, und der Test vergleicht jede Marke samt Pausen.

Für den Sprechdienst prüfen die Tests alles außer der Sprache selbst: wie der Text in Stücke zerfällt, wie der Dienst über den Socket antwortet und falsche Anfragen abweist, dass ein Stopp nur die eigene Quelle trifft und dass das Hook-Skript für Claude Code nie mit einem Fehlercode endet, der eine Eingabe sperren würde. Sie laufen ohne Modell und bis auf einen, der mlx-audio braucht, auch in der CI. Gesprochen hat der Dienst auf dem Mac mini M4 Pro; auf dem MacBook Pro M1 ist er nicht ausprobiert. Unter Linux (Ubuntu, RTX 2000 Ada) sind Einrichtung, Dienst, `--liefern` zu einem Mac, `--datei`, 300 Sätze am Stück und ein Hörbuch von 41 Minuten geprüft; die eigene Wiedergabe dort nicht, weil der Server kein Audiosystem hat.

Für die Webseite prüfen die Tests den Schutz vor fremden Seiten, den Weg vom Text zur MP3, übernommene Stücke, Abbruch, Fehler und Löschen, mit dem echten `qwen.py` und ersetztem Modell. Am 22.12.2026 lief der ganze Ablauf in Chromium und in WebKit, der Grundlage von Safari, samt Signalton, Springen, Tempowechsel während der Wiedergabe, Ausfall des Servers und gespeicherter Datei. In Safari selbst sind Vertonen und Signalton am selben Tag von Hand geprüft, der Rest nicht. Mit echtem Modell entstanden auf dem Mac mini M4 Pro aus 876 Zeichen 57 Sekunden Ton in 34 Sekunden. Ein kurzes Probestück rechnete über den LaunchAgent so schnell wie im Terminal (abwechselnd gemessen, im Median 5,6 Sekunden über den LaunchAgent und 5,8 im Terminal).

Den Vorrat fester Ansagen hat am 07.12.2026 eine Messung auf dem Mac mini M4 Pro geprüft, vom Aufruf des Hooks für eine Freigabe bis zum ersten Ton am Player, ohne Gerätewahl über ssh, je fünfmal: vorher 4,9 bis 5,7 Sekunden, mit Vorrat im Median 0,24 Sekunden, bei einer Freigabe für einen Befehl samt Beschreibung wie bei einer für eine Datei. Von 50 Probeaufnahmen der festen Sätze endeten 11 mitten im letzten Laut; die Prüfung vor dem Ablegen lässt solche Aufnahmen nicht in den Vorrat.

Die Messpunkte der Wartezeit hat am 07.12.2026 eine Wegwerf-Sitzung auf dem Mac mini M4 Pro geprüft, je fünfmal Stop und Freigabe und einmal mit Gerätewahl über ssh: Hook, Hintergrundprozess und Dienst tragen dieselbe Kennung, jede Zeitmarke liegt nach der vorigen, und der erste Ton kommt aus der Zeit am DAC, die PortAudio meldet. Mit einem Mikrofon nachgemessen ist er nicht.

Das Streaming hat am 17.12.2026 der Dienst selbst geprüft, auf dem Mac mini M4 Pro, aus dem signierten Bundle und auf Linux mit RTX 2000 Ada: erster Ton nach 0,69 bis 0,93 Sekunden statt nach 2,3 bis 2,4, ohne Unterlauf in acht Antworten, angehört und ohne hörbare Nähte. Dieselben zwölf Töne, in Blöcken und am Stück bearbeitet, unterscheiden sich in fünf Fällen um 10 bis 40 Millisekunden an einem Rand eines Atemzugs; die Wörter sind gleich.

Den Neustart eines hängenden Dienstes hat am 24.12.2026 ein echter Hänger in Core Audio auf dem Mac mini M4 Pro geprüft, ausgelöst über ein virtuelles Ausgabegerät: `--status` meldete ihn nach 5 Sekunden, der neue Dienst lief nach 13 Sekunden, und alle drei wartenden Aufträge kamen bei ihm an. Ein Hänger beim Neustart von PortAudio ist nur mit den Tests geprüft, unter Linux ebenso der ganze Neustart.

Unter Windows 11 lief am 01.12.2026 alles auf einer virtuellen Maschine mit einer Intel Arc A310 (4 GB) über Vulkan: `einrichten.sh` in Git Bash samt Download der Modelldateien und Probe, 300 Sätze am Stück ohne Fehler (0,83 Sekunden Ton je Sekunde Rechenzeit, 1,97 GB Grafikspeicher, rund 5,8 GB Arbeitsspeicher in zwei Prozessen), zwei Stücke mit über 400 Zeichen, `--liefern` mit Umlauten und mit Schrägstrichen im Text, `--datei`, ein Stopp mitten im Satz, ein hartes Ende des Dienstes mit `taskkill /F` (kein Prozess bleibt zurück) und eine verborgene Karte (Abbruch mit Hinweis auf den Fernbetrieb). In der Rücktranskription kamen die Sätze so vollständig an wie vom Mac, und der Klang war beim Anhören derselbe. Karten von NVIDIA und AMD unter Windows sind ungeprüft. Die CI richtet unter Windows ohne Grafikkarte ein und prüft, dass `einrichten.sh` dann mit dem Hinweis auf den Fernbetrieb endet.

## Alternativen

| Werkzeug | Stärke | Schwäche für deutsche Texte |
|----------|--------|---------------------------------|
| Stimmwerk (dieses Repo) | gesprochene Fassung, von Claude für das Ohr geschrieben, natürliche Stimme, Hörfassung für Abkürzungen, Fußnoten und Tabellen | braucht Apple Silicon, eine NVIDIA-Karte oder unter Windows eine Vulkan-Karte, etwas gleichförmig, langsamer als Echtzeit-Stimmen |
| [cc-vox](https://github.com/BestSithInEU/cc-vox) | der nächste Ansatz: Claude schreibt eine kurze Sprechfassung, die der Stop-Hook vorliest; als Plugin installierbar, mehrere Sprachausgaben (darunter Qwen3-TTS und Kokoro), auch ohne Apple Silicon | hier nicht getestet, auch nicht mit deutschen Texten |
| [mcp-voice-hooks](https://github.com/johnmatthewtennant/mcp-voice-hooks) | auch Spracheingabe: Claude während der Arbeit ansprechen, Sprachausgabe auf Wunsch | hier nicht getestet |
| macOS-Sprachausgabe (`say`, Stimme Anna) | eingebaut, sofort da, sehr schnell | keine Aufbereitung des Textes; Klang hier nicht verglichen |
| [Piper](https://github.com/rhasspy/piper) | sehr schnell, läuft auf fast jedem Rechner | im Test hölzern; englische Wörter nur mit Lautschrift brauchbar |
| [ebook2audiobook](https://github.com/DrewThomasson/ebook2audiobook) | ganze E-Books mit Kapiteln, Stimmklon, plattformübergreifend | keine Aufbereitung deutscher Abkürzungen bekannt; hier nicht getestet |
| Cloud-Dienste (etwa ElevenLabs) | ausdrucksstarker Vortrag | Text verlässt den Rechner, kostet pro Zeichen |

## Mitwirken

Fehlerberichte und Vorschläge bitte als Issue, Sicherheitslücken dagegen nicht öffentlich, sondern wie in [SECURITY.md](SECURITY.md) beschrieben. Besonders hilfreich sind Berichte von Macs mit M2 oder M3 (Chip, Rechengeschwindigkeit aus der Ausgabe von `vorlesen.sh`) und Stellen, die die Hörfassung falsch aufbereitet, jeweils mit einem kurzen Textausschnitt.

Wer eine Regel der Hörfassung ändert, lässt danach `.venv/bin/python -m unittest discover -s tests` laufen. Ist die neue Hörfassung gewollt, schreibt derselbe Befehl mit `ERWARTUNG_NEU=1` davor die Erwartung neu. Der Unterschied in `tests/erwartet/` gehört dann in den Pull Request.

Wer an der Atemerkennung in `werkzeuge/atem.py` etwas ändert, vergleicht gegen den Nachbau mit PyTorch: `tests/atem_referenz.py` schreibt die Referenzwerte neu und braucht dafür torch, torchaudio und librosa, die nicht in `requirements.txt` stehen (Aufruf im Kopf der Datei).

## Lizenz

GNU Affero General Public License 3.0 oder neuer, siehe [LICENSE](LICENSE). Grund ist PyMuPDF, das `pdf_zu_text.py` für die PDF-Auswertung nutzt und das unter dieser Lizenz steht.

Die Sprachmodelle sind nicht Teil des Repos. Sie werden beim ersten Lauf von Hugging Face geladen und landen in `~/.cache/huggingface/`. Modelle, Bibliotheken und die Herkunft der mitgelieferten Stimmen stehen in [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).

## Autor

**Marc Allgeier** ([@fidpa](https://github.com/fidpa))

**Warum ich das gebaut habe:** Ich wollte für Sprachausgabe nichts bezahlen.

## Anleitung für Claude

Dieser Abschnitt richtet sich an Claude. Du kennst die Vorgeschichte dieses Ordners nicht; alles Nötige steht in dieser Datei. Fachliches steht weiter oben, hier steht, wie du vorgehst.

### Wo du arbeitest

- **Pfade immer vom Ordner dieses Repos aus** (im Folgenden `<ordner>`), nicht vom Arbeitsverzeichnis. `<ordner>/vorlesen.sh` findet Umgebung, Stimmen und Werkzeuge selbst.
- **Nichts außerhalb des Ordners ändern** außer den Text- und MP3-Dateien des Nutzers. Hörfassungen und MP3s entstehen neben der Eingabedatei. Existiert dort schon eine MP3 gleichen Namens, vorher fragen; `vorlesen.sh` überschreibt sie ohne Rückfrage. Während eines Laufs liegt neben der MP3 der Ordner `<name>.stuecke/`. Ihn nicht löschen, solange die MP3 fehlt: Er hält den Fortschritt. `webseite.sh --einrichten` schreibt nach `~/Library/LaunchAgents`; nur aufrufen, wenn der Nutzer die Seite dauerhaft will. `webseite.sh` ohne Option läuft, bis jemand es beendet; das startet der Nutzer in seinem Terminal, nicht du. Schlage die Seite vor, wenn er kurze Texte selbst ausprobieren oder das Tempo nach Gehör wählen will.
- **Die Dateien in `stimmen/` und `werkzeuge/` nicht verändern,** solange der Nutzer nicht ausdrücklich eine Änderung an Stimmwerk will.
- **Ohne Befehlsausführung** (Chat im Browser) geht es nicht, weil die Vertonung auf dem Rechner des Nutzers läuft. Dann die Befehle zum Kopieren geben.

### Zuerst prüfen und fragen

**Nicht sofort einrichten oder vertonen.** Erkläre in zwei Sätzen, was Stimmwerk tut, und prüfe dann selbst, statt zu fragen:

- `uname -sm` muss `Darwin arm64` oder `Linux x86_64` ergeben, unter Linux muss `nvidia-smi` eine Karte zeigen. Unter Windows (Git Bash, `MINGW64_NT… x86_64`) prüft erst `einrichten.sh`, ob eine Vulkan-Karte da ist; sag vorher, dass Windows experimentell ist und auf schwachen Karten im Gespräch Pausen entstehen. Sonst sag deutlich, dass dieser Rechner nicht selbst rechnet und nur der Fernbetrieb über einen anderen Rechner geht (`integrationen/claude-code/README.md`, unter Windows der Abschnitt „Unter Windows“), und hör auf.
- Freier Platz (`df -h ~`, mindestens 4 GB), `ffmpeg`, `uv` oder Python 3.10 bis 3.12, bei Bedarf `pandoc`. Fehlt etwas, den `brew install`-Befehl nennen (unter Linux `sudo apt install`, dort auch `libportaudio2`) und vor dem Installieren um Erlaubnis fragen.
- Ob `<ordner>/.venv` schon existiert. Dann ist die Einrichtung bereits erledigt.

Dann in einer Runde fragen, jeweils mit Empfehlung:

- Welche Texte vertont werden sollen, in welchem Format und wo sie liegen.
- Wofür das Hörbuch gedacht ist: Lernen, Korrekturhören, Weitergeben. Beim Weitergeben auf die Rechte am Text hinweisen.
- Ob der Erzähler passt (Empfehlung) oder eine der anderen Stimmen aus [Funktionen](#funktionen) oder eine eigene Aufnahme gewünscht ist. Die Entscheidung fällt nach der Hörprobe.

### Ablauf

1. **Einrichten:** `<ordner>/einrichten.sh`. Dauert einige Minuten. Unter Windows lädt es dabei auch die Modelle und nennt am Ende den gemessenen Faktor; den dem Nutzer mitteilen. Dort heißt das Python der Umgebung `<ordner>/.venv/Scripts/python.exe` statt `<ordner>/.venv/bin/python`.
2. **Text vorbereiten:** Bei PDFs zuerst nur die Hörfassung erzeugen: `<ordner>/.venv/bin/python <ordner>/werkzeuge/hoerfassung.py <datei>.pdf` schreibt `<datei>_hoerfassung.txt`. Dann `<ordner>/.venv/bin/python <ordner>/werkzeuge/pruefen.py <datei>_hoerfassung.txt`, die Funde dem Nutzer zeigen und mit seinem Einverständnis in der Hörfassung korrigieren (Tabelle in [Hörfassung prüfen](#hörfassung-prüfen)). Bei Textdateien `pruefen.py` direkt auf die Datei anwenden.
3. **Hörprobe:** einen typischen Absatz von etwa 1 000 Zeichen in eine eigene Datei im Arbeitsordner des Nutzers kopieren und mit dem Erzähler und einer zweiten, zum Zweck passenden Stimme vertonen (etwa `-v erzaehler -o probe_erzaehler.mp3`, `-v dozent -o probe_dozent.mp3`). Der allererste Aufruf lädt etwa 3 GB Modelle; das vorher ankündigen. Vorab laden lässt es sich mit `<ordner>/.venv/bin/python <ordner>/werkzeuge/modelle.py laden`. Die Dateien mit `open <datei>` öffnen und fragen, was dem Nutzer gefällt. Für Tempo-Varianten die Probe einmal mit `-t 1.0` vertonen und daraus ohne Neuvertonung ableiten: `ffmpeg -i probe.mp3 -af atempo=1.1 probe_1.1.mp3`. Der gewählte Wert kommt als `-t` in den Aufruf; ohne `-t` gilt 1.20.
4. **Ganzer Text:** Dauer vorher nennen, aus der Ausgabe von `pruefen.py`. Bei einem PDF mit fertiger Hörfassung `vorlesen.sh <datei>.pdf` aufrufen; es nutzt die korrigierte Hörfassung und schreibt `<datei>.mp3`.
   - **Läufe über zwei Minuten im Hintergrund starten,** sonst bricht die Zeitgrenze deines Werkzeugs sie ab. In Claude Code mit der Option für Hintergrundbefehle: `caffeinate -i <ordner>/vorlesen.sh <datei> > <datei>.log 2>&1`. Fortschritt: `grep Stück <datei>.log | tail -1`.
   - **Soll der Lauf später starten** (etwa nachts), zuerst prüfen, ob der Mac in den Ruhezustand geht (`pmset -g | grep sleep`), und eine Lösung vorschlagen, die nicht von deiner Session abhängt. In der Nacht der Zeitumstellung (letzter Sonntag im Oktober) gibt es 02:00 bis 03:00 Uhr zweimal.
5. **Ergebnis prüfen:** Die Länge der MP3 (`ffprobe -v error -show_entries format=duration -of csv=p=0 <datei>.mp3`, Sekunden) mit der Schätzung von `pruefen.py` vergleichen. Liegt sie deutlich darunter, fehlt vermutlich Text. Steht eine Spracherkennung zur Verfügung, ein paar Minuten zurückschreiben und gegen den Text halten. Einen Ausschnitt zum Anhören schneiden: `ffmpeg -ss 600 -t 60 -i <datei>.mp3 -c copy ausschnitt.mp3`.
6. **Abschluss:** Länge und Ort der MP3 nennen und offene Punkte auflisten, etwa Stellen, die der Nutzer gegenhören sollte.

### Gesprächsmodus einrichten

Will der Nutzer Antworten gesprochen hören statt ein Hörbuch zu erzeugen, gilt die Anleitung in [integrationen/claude-code/README.md](integrationen/claude-code/README.md). Dabei:

- **Die Hooks in `~/.claude/settings.json` liegen außerhalb dieses Ordners.** Eintragen mit `<ordner>/.venv/bin/python <ordner>/integrationen/claude-code/claude_sprechen.py eintragen`: Ohne `--anwenden` zeigt der Befehl nur, was sich ändern würde, und nennt einen Prüfwert. Das dem Nutzer zeigen und erst mit seiner Zustimmung denselben Befehl mit `--anwenden <Prüfwert>` aufrufen; hat sich die Datei inzwischen geändert, schreibt er nichts. Bestehende Hooks bleiben stehen, vor dem Schreiben entsteht eine Sicherung. Ob jede Sitzung von Anfang an sprechen soll (`--immer-an`, rund 1 000 Tokens je Sitzung) und ob Claude ansagen soll, wenn es fragt oder auf eine Freigabe wartet (`--ansage-warten`), mit Empfehlung fragen. Arbeitet der Nutzer in einer App wie T3 Code, die die Sprechmarke ausblendet, und will er sie sehen, kommt `--anzeige` dazu, danach `marke an`; im Terminal kostet der Hook rund 0,06 s je Zeile. Meldet der Befehl einen Konflikt mit einer anderen Installation, nicht von selbst `--umstellen` nehmen, sondern fragen. Endet `--anwenden` mit „Schreiben gescheitert“, sperrt vermutlich die Sandbox deines Shell-Werkzeugs `~/.claude`; dann dem Nutzer den Befehl für das Terminal geben.
- **`sprechen.sh` nicht aus deinem eigenen Shell-Werkzeug starten,** wenn es in einer Sandbox läuft: Dort fehlen Metal und Unix-Sockets, und ein so gestarteter Dienst meldet nur Fehler. Den ersten Start übernimmt der Hook oder der Nutzer im Terminal (`<ordner>/sprechen.sh --warten "Probe."`). Lief der Dienst schon aus der Sandbox, beendet ihn `<ordner>/sprechen.sh --beenden` im Terminal.
- **Nach einem Update** `<ordner>/sprechen.sh --beenden`; der nächste Auftrag lädt dann den neuen Stand.

### Meldungen und was zu tun ist

| Meldung | Bedeutung, Abhilfe |
|---------|--------------------|
| `Umgebung fehlt, zuerst ./einrichten.sh ausführen` | `.venv` fehlt; einrichten |
| `Die bisherige Umgebung bleibt in Kraft.` | Ein erneutes `einrichten.sh` scheiterte, die Meldung davor nennt den Grund; Stimmwerk läuft mit den alten Paketen weiter |
| `… und … ergäben beide ….mp3; einzeln mit -o aufrufen` | Zwei Eingaben haben denselben Namen und nur eine andere Endung. Einzeln mit eigenem Ziel aufrufen: `./vorlesen.sh -o anderer-name.mp3 kapitel.md` |
| `Tesseract OCR scheiterte, ohne Text bleiben die PDF-Seiten …` | Diese Seiten fehlen in der Hörfassung. Meist fehlen die deutschen Sprachdaten: `brew install tesseract-lang`, dann die Hörfassung löschen und neu erzeugen |
| `Ausgelassen vor …`, `Ausgelassen ab …`, `Ausgelassen als Fußnoten …` | Kein Fehler: was die Hörfassung absichtlich weglässt. Ist die Wortzahl unerwartet hoch, die Hörfassung gegen das PDF lesen |
| `ffmpeg fehlt` / `pandoc fehlt` | `brew install ffmpeg` beziehungsweise `pandoc`, unter Linux `sudo apt install` |
| `cudaMallocAsync … out of memory` (Linux) | Die Grafikkarte ist voll, meist hält der Sprechdienst noch das Modell. `./sprechen.sh --beenden`, dann `vorlesen.sh` erneut |
| `Stimme '…' fehlt` | Name aus `vorlesen.sh -l` nehmen |
| `Stimme … liegt in … und …; es gilt stimmen/` | Der Name steht in `stimmen/` und im privaten Ordner. Die private Stimme umbenennen, sonst spricht die aus `stimmen/` |
| Viele `Stücke ohne Nachlauf` in der Zusammenfassung | Meist rauscht die Aufnahme der Stimme; siehe [Eigene Stimme](#eigene-stimme), „Aufnahme mit Grundrauschen“. Ohne Nachlauf klingen Satzenden härter, und jedes solche Stück kostet bis zu viermal Rechenzeit |
| `Auffällig nach … Fassungen, die beste bleibt: Stück …` | Eine Prüfung (`--stimme-pruefen`, `--pruefbefehl`) beanstandete alle Fassungen dieses Stücks. Die Stelle anhören und notfalls im Text umformulieren |
| `Prüfbefehl … Mal gescheitert` in der Zusammenfassung | Das eigene Programm endete weder mit 0 noch mit 1; diese Stücke sind ungeprüft. Den Grund nennt die Meldung `Prüfbefehl endete mit …` darüber |
| `Token-Grenze erreicht …` oder `Kein Audio für Stück …`, danach `Stück … fehlgeschlagen, Abbruch` | Das Modell kam mit einer Stelle nicht zurecht. Die Meldung zeigt den Anfang des Stücks: die Stelle im Text umformulieren (oft Zeichensalat oder eine sehr lange Aufzählung; bei PDFs in `<name>_hoerfassung.txt`), dann denselben Aufruf wiederholen. Er übernimmt die fertigen Stücke davor |
| `Abgebrochen, … Stücken sind fertig` | Der Lauf wurde unterbrochen. Derselbe Aufruf setzt beim ersten fehlenden Stück fort |
| `Port 8095 ist belegt` (`webseite.sh`) | Ein anderes Programm nutzt den Port. `./webseite.sh --port 8096`, ebenso mit `--einrichten`. Läuft die Seite selbst dort in einem Terminal, sagt es die Meldung; dann dort Strg+C |
| `Die Webseite läuft noch mit dem Stand vor dem letzten Update` | `./webseite.sh --einrichten`, oder im Terminal, in dem sie läuft, Strg+C und neu starten |
| `Die Vertonungen gehören schon einer laufenden Webseite` | Sie läuft unter einem anderen Port. Diese nutzen oder beenden |
| `launchctl bootstrap scheiterte` | Einmal ab- und wieder anmelden, dann `./webseite.sh --einrichten`. Über ssh ohne angemeldeten Benutzer am Mac geht es nicht |
| `Die Webseite antwortet nicht` nach `--einrichten` | Meist ist der Dienst unter „Anmeldeobjekte“ abgeschaltet; sonst steht der Grund in `~/Library/Logs/stimmwerk/webseite.log` |
| „Der Server antwortet nicht“ auf der Webseite | `./webseite.sh` starten oder `./webseite.sh --einrichten` erneut aufrufen |
| Download-Fehler beim ersten Lauf | Internetverbindung prüfen, erneut starten |
| `Keine Grafikkarte mit Vulkan gefunden` oder `… GB Grafikspeicher frei, nötig sind 2,5 GB` (Windows) | Keine passende Karte, oft fehlt nur der aktuelle Grafiktreiber des Herstellers. Sonst bleibt der Fernbetrieb |
| `Visual-C++-Laufzeit fehlt` (Windows) | `winget install Microsoft.VCRedist.2015+.x64`, dann `einrichten.sh` erneut |
| `… stammt nicht aus llama.cpp b10621` (Windows) | Die DLLs in `.venv/llama/` passen nicht; `einrichten.sh` erneut |
| `Rechenweg ausgefallen` oder `Decoder-Prozess …` im Protokoll (Windows) | Der Dienst hat sich beendet; der nächste Auftrag startet ihn neu. Wiederholt es sich, das Protokoll unter `~/.local/state/stimmwerk/sprechdienst.log` ansehen |
| Absturz beim Laden auf einer NVIDIA-Karte (Windows) | ungeprüft; Grafiktreiber aktualisieren, sonst Fernbetrieb |
| Hinweise von `transformers` zum Modelltyp | harmlos |

### Was schon ausprobiert wurde

Diese Wege wurden beim Bau getestet und verworfen. Nicht erneut vorschlagen, außer der Nutzer will es ausdrücklich:

- **Stimme je Textstück aus einer Beschreibung erzeugen** (VoiceDesign-Modell direkt): Die Stimme wechselt von Stück zu Stück, und es fielen ganze Sätze weg. Deshalb wird eine feste Aufnahme geklont.
- **Atem über die Lautstärke herausfiltern** (leise Stellen absenken oder abschneiden): klang abgehackt und beschädigte leise Wortenden. Deshalb das trainierte Erkennungsmodell und nur Absenken.
- **Atemzüge in der Referenzaufnahme stummschalten:** weniger Atem, aber schlechtere Satzenden.
- **Satzzeichen wie „…“ am Ende eines Stücks,** damit das letzte Wort sauber ausklingt: machte das Ende eher knapper. Ein Punkt statt keinem Satzzeichen ändert am Abbruch ebenfalls nichts (19.12.2026).
- **Stücke mit hartem Ende neu erzeugen** und das weichste behalten (gemessen an der Lautstärke der letzten 60 ms): halbierte die harten Enden nur, der Hörer fand sie weiter. Der Abbruch ist die Regel, nicht der Ausreißer. Deshalb der Nachlauf mit Füllwort (19.12.2026).
- **Die Atem-Absenkung als Ursache harter Enden:** roh und abgesenkt enden gleich, `atem.py` fasst das Ende nicht an.
- **Lebhaftere Stimmbeschreibungen, auch auf Englisch, und eine höhere Temperatur** gegen den gleichförmigen Vortrag: kein messbarer Gewinn.
- **Temperatur 0,7 oder `top_p` 0,9 statt 0,5 beim Vertonen:** halbierten die Stücke ohne Nachlauf nur (19 und 21 statt 38 von 211). Bei 0,5 waren es 6 (26.12.2026).
- **Eine längere Referenz (30 statt 17 Sekunden) oder eine aus fertig vertonten Stücken:** Beide senkten die Stimmähnlichkeit (je 92 Stücke, −0,012 und −0,003, 26.12.2026).
- **Artefakte automatisch finden,** etwa einen überzähligen Laut am Satzanfang oder ein Anschwellen: Eigene Merkmale und das Modell NISQA beanstandeten in blinden Hörproben 20 Stücke, die den Hörer nicht störten, und nur eins, das ihn störte (26.12.2026).
- **Ganze Absätze statt Satz für Satz rechnen und eine Wiederholungsstrafe von 1,2 statt 1,5** gegen den mechanischen Klang: In einer blinden Hörprobe mit zwei geklonten Stimmen gewann die Strafe von 1,2 nie, weder allein noch zusammen mit den Absätzen. Absätze und heutiger Stand gewannen je einmal, der Tonumfang blieb gleich. Absätze sparen rund ein Viertel Rechenzeit, aber Vorrang und Anhalten greifen dann erst am Absatzende. Deshalb bleibt es bei Satz für Satz (22.12.2026). Bei einer der beiden Stimmen half dagegen ein Wechsel der Referenz je Stück, siehe [Eigene Stimme](#eigene-stimme), Zusatzreferenzen.
- **Die Sprachausgabe Piper:** viel schneller, aber hölzern und nur mit Lautschrift für englische Wörter brauchbar. Daher stammt der Piper-Zweig in `hoerfassung.py` (`--engine piper`), der hier ungenutzt bleibt.

### Gesprächsregeln

- Mit Empfehlung fragen: „Ich würde den Erzähler nehmen, weil …; passt das?“ statt offener Auswahllisten.
- Was sich messen lässt, messen: Wörter, Dauer, Länge der MP3. Wie die Stimme klingt, beurteilt nur der Nutzer; nach dem Anhören fragen, nicht behaupten.
- Wünscht der Nutzer eine andere Stimme, eine neue anlegen statt die vorhandenen zu ändern (siehe [Eigene Stimme](#eigene-stimme)).
