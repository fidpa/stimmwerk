# Changelog

Alle nennenswerten Änderungen an diesem Projekt werden in dieser Datei
dokumentiert.

Das Format orientiert sich an [Keep a Changelog](https://keepachangelog.com/de/1.1.0/),
und dieses Projekt folgt [Semantic Versioning](https://semver.org/lang/de/).

## [0.67.0] - 2027-01-01: Ernster Tonfall für Fehlschläge und Warnungen

### Hinzugefügt

- **Claude kann einen Satz ernst sprechen lassen.** Steht in der Sprechmarke `[ernst]` vor einem Satz, bildet
  der Dienst genau diesen Satz aus einer ernst gesprochenen Aufnahme derselben Stimme. Die Regeln des
  Gesprächsmodus sehen das nur vor einem echten Fehlschlag oder einer Warnung vor. Mitgeliefert ist die
  Aufnahme für `kollegin-jung`; bei den übrigen Stimmen entfällt die Klammer, und der Satz klingt wie bisher.
  Eine eigene Stimme bekommt den Tonfall mit `<name>/ernst.wav` und `ernst.txt`.

### Behoben

- **„Stimmwerk stumm schalten“ schlägt 2 Stunden vor statt 2 Minuten.** Die Kurzbefehle-App übernahm von der
  Vorgabe nur die Zahl und zeigte sie in Minuten. Jetzt stehen dort 120 Minuten. In einem schon angelegten
  Kurzbefehl prüfst du die Dauer am besten einmal selbst.

### Geändert

- Die README sagt, wann „App geschlossen“ in einer Automation auslöst: erst beim Beenden der App, nicht beim
  Schließen ihres Fensters.
- **Eine Release entsteht nur noch aus einem Stand, dessen Prüfungen grün sind,** und eine ältere Version
  ersetzt in Homebrew keine neuere mehr. Alle Jobs der CI haben ein Zeitlimit.

### Gemessen

- Mit `kollegin-jung` sank der Grundton beim ernsten Tonfall im Mittel von 202 auf 188 Hz und der
  Tonhöhenumfang von 11,2 auf 8,0 Halbtöne (vier Sätze, je vier Läufe). Es bleibt eine Nuance.

## [0.66.1] - 2026-12-31: Fehler in Einrichtung, Dämpfen und Freigaben behoben

### Behoben

- **„Abbrechen“ beendet den Download der Modelle.** Der Balken blieb stehen, und im Hintergrund luden die
  rund 3 GB weiter, auch nach dem Beenden der App. Ein neuer Versuch meldete dann „wird schon geladen“.
  Dasselbe galt für Strg-C bei `modelle.py laden`.
- **„Eintragen“ wartet, bis die Änderung feststeht.** Ein schneller Klick, etwa zweimal Enter, schrieb in
  die Einstellungen von Claude Code, bevor das Fenster zeigen konnte, was sich ändert. Nach zwei schnellen
  Klicks auf die Schalter konnte die angezeigte Änderung zu den falschen gehören. Scheitert die Vorschau
  für „Auf die App umstellen“, nennt das Fenster jetzt den Grund.
- **Das Einrichtungsfenster schneidet nichts mehr ab.** Mit einer zweiten Installation oder offener „Änderung
  zeigen“ verschwanden Kopfzeile und „Zurück“. Der Inhalt lässt sich jetzt rollen, die Knöpfe stehen fest
  unten.
- **Eine kaputte `settings.json` wechselt nicht mehr still die Stimme.** Die App nahm dann ihren eigenen Kern
  und die Standardstimme und bot beim ersten Start die Einrichtung an. Jetzt behält sie, was galt, und die
  Statuszeile sagt „Gesprächsmodus nicht prüfbar“. `pruefen --json` meldet `hooks_kern: null` statt einer
  leeren Liste.
- **Die App bleibt nach einem Kurzbefehl offen, wenn du sie benutzt hast.** Startete eine Aktion die App,
  schloss macOS sie rund 30 Sekunden später, auch wenn du inzwischen ihr Menü geöffnet oder Text vorgelesen
  hattest. Hat nur der Kurzbefehl sie gebraucht, schließt sie sich weiterhin.
- **Eine Lautstärke über 100 hält keinen Kurzbefehl mehr an.** macOS fragte dann nach einem anderen Wert und
  wartete auf eine Antwort. Jetzt endet die Aktion sofort mit einem Fehler. Die Lautstärke ist dafür ein
  Zahlenfeld statt eines Reglers. Angelegte Kurzbefehle bleiben gültig.
- **Das Dämpfen anderer Töne meldet, wenn es nicht geht.** Lehnte Core Audio es ab, blieb die Musik laut, und
  das Menü zeigte nichts. Jetzt steht dort „Dämpfen gestört“, und ein neues Ausgabegerät versucht es noch
  einmal. Auch ein Hänger beim Auflösen oder beim Wechsel des Geräts fällt jetzt auf.
- **Musik bleibt nicht mehr leise, wenn das Ausgabegerät genau beim Ausblenden wechselt.**
- Endet die Wache des Dämpfens dreimal hintereinander, bleibt der Hinweis im Menü stehen, bis du aus- und
  wieder einschaltest. Bisher verschwand er beim Öffnen des Menüs. Abstürze, zwischen denen sie mindestens
  eine Minute lief, zählen nicht mehr zusammen.
- **Keine Ansage mehr für einen Befehl, der schon abgelehnt ist.** Claude Code lehnt manche Befehle selbst
  ab, etwa mit seiner Prüfung von Löschbefehlen. Trotzdem hieß es „Claude wartet auf deine Freigabe“, in
  einer Woche bei jeder vierten Freigabe.
- **Freigaben aus einem Workflow verstummen, sobald der Befehl fertig ist.** Bisher klang die Ansage weiter,
  weil der Hook das Transkript dieser Subagenten nicht fand.
- Während die Fragen zu „Entfernen“ und zu einem Update offen sind, laufen Menü und Mitteilungen weiter.
- Beendet sich der Dienst genau während einer Abfrage, endet die App nicht mehr mit.

## [0.66.0] - 2026-12-31: Markierten Text aus jedem Programm vorlesen

### Hinzugefügt

- **Markierten Text aus jedem Programm vorlesen.** Mit der Mac-App steht im Dienste-Menü und beim
  Rechtsklick auf markierten Text „Mit Stimmwerk vorlesen“, je nach Programm im Untermenü „Dienste“ oder
  „Services“. Bisher las Stimmwerk nur Antworten von Claude und Texte aus Terminal, Kurzbefehl oder
  Webseite vor. Was gerade klingt, endet, eine Rückfrage folgt nach dem Text. Derselbe Text noch einmal
  gewählt beendet das Vorlesen. Er klingt auch, wenn Stimmwerk stumm ist oder nur mit Kopfhörer sprechen
  soll. Zeilenumbrüche und Trennstriche aus PDFs und Mails werden zusammengefügt, Webadressen fallen weg.
  Muss erst das Modell laden, bestätigt ein leiser Ton den Klick. Die App nach dem Update einmal öffnen,
  sonst fehlt der Eintrag.
- **`sprechen.sh --markiert`** spricht einen Text auf demselben Weg, `--stopp --markiert` beendet nur ihn.
- **Anderer Name für ein Projekt.** `SPRECHEN_NAMEN='.claude=Leitstand'` ersetzt den Ordnernamen in
  Ansage, Menü, Verlauf, Stummliste und Solo. Bisher hieß ein Projekt immer wie sein Ordner, auch wenn
  der, wie `.claude`, nichts über das Projekt sagt. `pruefen` meldet einen Teil, der kein Paar ist.

### Geändert

- Im Protokoll des Sprechdienstes steht von markiertem Text nur die Länge, nie der Wortlaut.
- **Weniger Speicher beim Streaming.** Der Ton eines langen Textes lag doppelt im Speicher; bei 100.000
  Zeichen sind es auf einem M4 Pro jetzt 635 statt 1.231 MB.

## [0.65.0] - 2026-12-30: Aktionen für die Kurzbefehle-App

### Hinzugefügt

- **Fünf Aktionen für die Kurzbefehle-App.** Die Mac-App bietet „Mit Stimmwerk sprechen“, „Stimmwerk
  stoppen“, „Stimmwerk pausieren“, „Stimmwerk stumm schalten“ und „Stimmwerk-Lautstärke festlegen“ an.
  Bisher brauchte ein Kurzbefehl dafür einen Shell-Befehl. Stumm gilt für eine Dauer von 1 Minute bis
  24 Stunden (Vorgabe 2 Stunden) und wie Laut für alle eingerichteten Geräte. Ab macOS 26 lassen sich
  die Aktionen auch in Automationen setzen; ausprobiert sind sie bisher nur in Kurzbefehlen, die von
  Hand oder aus dem Terminal starten.
- „Mit Stimmwerk sprechen“ kann warten, bis der Text gesprochen ist. Ein Abbruch des Kurzbefehls stoppt
  dann genau diesen Text.
- **`taste-laut`** hebt den Stummschalter auf allen Geräten auf, ohne umzuschalten.
- `sprechen.sh --pause`, `--weiter` und `--pause-umschalten` geben mit `--json` das Ergebnis für ein
  Skript aus.

### Geändert

- **`taste-stumm` endet mit Exit 1, wenn sich dieses Gerät nicht schalten ließ.** Bisher meldete es auch
  dann Erfolg. Ein anderes Gerät, das nicht erreichbar ist, nennt wie bisher nur die Meldung.
- Der Bau der Mac-App braucht jetzt Xcode. Den Command Line Tools fehlt das Werkzeug, das die Aktionen
  beschreibt.

### Behoben

- **`taste-stumm` erreicht auch den Rechner, der rechnet, wenn er nur in `settings.json` steht.** Bisher
  wirkte es dort nur, wenn `SPRECHEN_ENTFERNT` in der Einstellungsdatei stand.
- **Die Pause sagt nicht mehr „es klingt nichts“, während hier ein anderer Rechner oder „Nochmal“
  spielt.** Das geschah auf Geräten, die nur abspielen. Anhalten kann sie diesen Ton weiterhin nicht,
  sie meldet das jetzt.

## [0.64.0] - 2026-12-30: Tastenkürzel in der Mac-App, Rechtsklick stoppt

### Hinzugefügt

- **Tastenkürzel in der Mac-App.** „Tastenkürzel …“ im Menü schaltet systemweite Kürzel für Stopp, Pause,
  Nochmal und Stumm ein. Vorgeschlagen sind ⌃⌥⌘S, ⌃⌥⌘P, ⌃⌥⌘N und ⌃⌥⌘M, jedes lässt sich im selben Fenster
  ändern oder entfernen. Ab Werk sind sie aus. Sie brauchen keine Freigabe in den Systemeinstellungen
  und gehen auch, während T3 Code vorn ist, das die Kürzel der Kurzbefehle-App verschluckt.
- Kürzel, die macOS oder ein anderer Befehl der App nutzt, lehnt das Fenster ab. Nutzt ein anderes
  Programm dasselbe Kürzel, reagiert meist nur noch Stimmwerk; erkennen kann die App das nicht.
- **Rechtsklick auf das Symbol stoppt.** Ein Rechtsklick oder ⌃-Klick auf das Symbol in der Menüleiste
  beendet, was gerade klingt, ohne das Menü zu öffnen.

### Geändert

- **„Quelltext“ unter „Über Stimmwerk“ öffnet den Quelltext.** Der Link in der Mac-App führt jetzt zur
  README und zu den Dateien der installierten Version statt zu deren Release-Seite.
- **Das Menü der Mac-App trennt Sprechen und Einrichtung.** Zwischen den Schaltern für das Sprechen
  („Antworten ausreden lassen“ bis „Andere Töne dämpfen“) und „Gesprächsmodus“, „Mitteilung, wenn Core
  Audio hängt“ und „Bei Anmeldung starten“ steht jetzt eine Linie.
- **Zu einer kurzen Antwort gehört eine kurze gesprochene Fassung.** Nach `sprechen.md` genügt bei einer
  geschriebenen Antwort von ein paar Sätzen jetzt meist ein gesprochener Satz mit dem Ergebnis. Bisher
  las Claude oft auch vor, was es nebenbei geprüft hatte.

### Behoben

- **Die gesprochene Fassung ist in jeder Sitzung deutsch.** `sprechen.md` sagte das nicht ausdrücklich.
  In einem Gespräch in einer anderen Sprache konnte Claude die Sprechmarke in dieser Sprache schreiben,
  und die deutsche Stimme las sie vor. Die geschriebene Antwort behält ihre Sprache.

## [0.63.0] - 2026-12-30: Alles ab einer Stelle im Verlauf abspielen

### Hinzugefügt

- **Alles ab einer Stelle abspielen.** „Alles abspielen ab …“ im Menü „Verlauf“ der Mac-App oder
  `claude_sprechen.py nachhoeren --ab N` (Nummer aus `verlauf`) spielt jede Antwort vom gewählten Eintrag
  bis zum neuesten, die ältesten zuerst, auch schon gehörte. Das hilft, wenn du nur kurz weg warst: Bis
  zu 30 Minuten ohne Eingabe gelten Antworten als gehört, und „Verpasstes nachhören“ findet sie nicht.
- Zwischensätze, die Ansagen von Rückfragen, Freigaben und Abbrüchen und stille Projekte bleiben aus; der
  Befehl nennt, wie viele Antworten aus stillen Projekten fehlen. Stopp und „Psst“ beenden alles. Gibt es
  ab der Stelle nichts zu spielen, endet der Befehl mit Exit 1.

### Geändert

- **Das Protokoll unterscheidet beide Wege.** In `wiedergabe.log` steht „Nachhören“ oder „Abspielen ab
  einer Stelle“.

### Behoben

- **Zwischensätze anderer Geräte sind im Verlauf gekennzeichnet.** Rechnet der Mac für ein anderes Gerät,
  fehlte das bisher. War der Zwischensatz der neueste Eintrag, meldete `nochmal --ganz`, es gebe nur eine
  Kurzfassung, statt die Antwort davor zu lesen. Ältere Einträge bleiben ohne Kennzeichen.

## [0.62.1] - 2026-12-30: Schnellere Hooks, Einrichtung in eigener Datei

### Geändert

- **Die Hooks von Claude Code starten schneller.** Der Hook für die Anzeige braucht auf einem Mac mini M4
  Pro im Median 84 statt 108 ms (je 41 Aufrufe mit Python 3.12). Python übersetzt das Hook-Skript bei jedem
  Aufruf neu, und die Datei ist um ein Siebtel kleiner.
- **`eintragen`, `austragen`, `einstellen` und `pruefen` stehen in `hook_einrichtung.py`** neben
  `claude_sprechen.py`. Aufgerufen werden sie wie bisher über `claude_sprechen.py`, vorhandene
  Hook-Einträge bleiben gültig. Wer das Hook-Skript von Hand kopiert hat, braucht für diese vier Befehle
  beide Dateien. Fehlt die zweite, melden sie es, und die Hooks sprechen weiter.
- **Der Hauptteil des Hook-Skripts ist nach Hooks geteilt.** Am Verhalten ändert sich nichts: In 733
  Vergleichsfällen mit Python 3.12 und 3.9 waren Ausgabe, Exit-Code, Aufrufe und geschriebene Dateien
  dieselben wie in v0.62.0.

### Behoben

- **Der Bau der Mac-App bemerkt fehlende Dateien.** Fehlt eine Datei der Kopierliste oder lädt ein Modul
  des Kerns im Bundle nicht, bricht `app/bauen.sh` ab. Bisher prüfte es nur neun Namen, die übrigen
  hätten erst beim Nutzer gefehlt.

## [0.62.0] - 2026-12-29: Pause, Nachhören und nur mit Kopfhörer sprechen

### Hinzugefügt

- **Verpasstes nachhören.** `/sprechen nachhören`, `claude_sprechen.py nachhoeren` oder „Verpasstes
  nachhören“ in der Mac-App spielt je Sitzung die letzte Antwort, wenn sie still blieb, weil kein Gerät in
  Benutzung oder das Gerät stumm war. Die älteste kommt zuerst, jede mit ihrem Projekt. Beantwortete
  Sitzungen und alles über zwölf Stunden bleiben aus, ebenso stumme Projekte. Stopp beendet es ganz.
- **Pause von Hand.** `claude_sprechen.py taste-pause`, „Pause“ in der Mac-App oder `sprechen.sh --pause`
  hält an, was der Sprechdienst spielt und was wartet. „Weiter“ beginnt mit dem angefangenen Satz. Nach 30
  Minuten endet die Pause. Wartende Antworten gelten dann als verpasst, nur die jüngste Rückfrage je
  Sitzung klingt noch.
- **Nur mit Kopfhörer sprechen** (nur macOS, ab Werk aus). `claude_sprechen.py kopfhoerer an` oder der
  Schalter in der Mac-App: Landet der Ton nicht auf einem Kopfhörer, bleibt auf diesem Mac alles still,
  auch Rückfragen, und gilt als verpasst. Trennst du den Kopfhörer mitten in der Antwort, wandert sie
  nicht auf den Lautsprecher. Ein Gerät, das sich nicht selbst als Kopfhörer meldet, bestätigt
  `kopfhoerer geraet-an`. Auf einem MacBook ist der Schalter noch nicht geprüft.

### Geändert

- **Der Sprechdienst folgt dem Ausgabegerät von macOS.** Verbindest du AirPods oder wählst eine andere
  Ausgabe, spricht er die nächste Antwort dort. Bisher blieb er bei dem Gerät, das bei seinem Start
  galt, bis dieses nicht mehr aufging.
- **Bricht die Tonausgabe mitten in einer Antwort ab,** meldet der Dienst sie als abgebrochen statt als
  fertig, und der Rest klingt nicht mehr mit der nächsten Antwort.
- **Stopp beendet auch einen Player, der hängt.** Bisher konnte er die Ausgabe auf dem Gerät danach
  blockieren.
- **Was in einer Pause verfällt, gilt als verpasst** und lässt sich nachhören, auch bei belegtem Mikrofon.
  Dasselbe gilt für Antworten, die beim Stummschalten noch warteten.
- **„Nochmal“ lehnt in einer Pause ab,** statt unbemerkt auf ihr Ende zu warten.
- **Ein Stoppwort beginnt keinen neuen Zug.** Bisher galt „Psst“ intern als Antwort auf die Sitzung.
- **Das README beginnt mit der Installation der Mac-App.** Der „Schnellstart“ folgt auf das Video und
  führt von Homebrew oder dem DMG bis zur ersten gesprochenen Antwort. Der Klon für Hörbücher kommt
  danach, die Beschreibung des App-Menüs steht unter „Verwendung“.

## [0.61.0] - 2026-12-28: Der Gesprächsmodus verwirft Sätze mit fremder Stimme

### Hinzugefügt

- **Der Sprechdienst vergleicht jeden Satz mit der Aufnahme der Stimme, bevor er klingt.** Selten spricht
  das Modell einen Satz mit einem anderen Sprecher. Der Dienst prüft die ersten 1,5 Sekunden und rechnet
  einen fremden Satz bis zu zweimal neu. Das kostet dann ein bis zwei Sekunden, sonst kommt der erste Ton
  so früh wie bisher (Mac mini M4 Pro, 28.12.2026).
- **Klingen alle drei Fassungen fremd,** spielt der Dienst die letzte und prüft diese Stimme bis zum
  Neustart nicht mehr. Das steht im Protokoll.
- Das Protokoll des Dienstes nennt je Auftrag die Ähnlichkeit der gesprochenen Sätze (`stimme`) und der
  verworfenen (`stimme_fremd`).

Nicht erkannt werden eine sehr ähnliche Stimme (`kollegin` statt `kollegin-jung`), ein Wechsel mitten im
Satz und Sätze unter 1,5 Sekunden. Unter Windows gibt es den Vergleich nicht.

### Gemessen

- Von 788 Stücken einer geklonten Stimme trifft die Regel genau die sieben, die im Ganzen auffällig sind.
  Untergeschobene Sätze von vier anderen Stimmen verwarf der Dienst. Ein von selbst entstandener fremder
  Satz kam im Gesprächsmodus während der Messung nicht vor.
- `vorlesen.sh --stimme-pruefen` erkennt bei Frauenstimmen weniger, das README nennt die Werte.

## [0.60.1] - 2026-12-27: Der Installer schaltet keine Hooks mehr stumm

### Behoben

- **`eintragen` machte Hooks mit `python3` ohne Pfad stumm.** Der Schutz davor suchte Python im Ordner
  des Projekts statt im Suchpfad, der Hook endete still, und keine Antwort klang mehr. So steht der
  Aufruf in der Anleitung für den Fernbetrieb. Wer betroffen ist, führt `eintragen --anwenden` mit
  denselben Optionen noch einmal aus, das repariert die Einträge.
- **`eintragen` erkannte zwei Formen von Einträgen nicht richtig.** Rief ein Hook das Skript ohne Python
  davor auf, legte jeder weitere Lauf einen neuen Hook daneben. Ein falscher Unterbefehl, etwa `Stop`
  statt `stop`, galt als „Nichts zu tun“, obwohl der Hook nie sprach. Jetzt wird er berichtigt. Ruft der
  Eintrag noch etwas anderes auf oder steht er mit `args` da, meldet `eintragen` einen Konflikt.
- **Ein halbes Emoji machte die Antwort stumm.** Stand in der Antwort nur eine Hälfte des Zeichens
  (`\ud83d`), brach der Hook ab. Er lässt sie jetzt weg, auch in Rückfragen, Freigaben und
  Zwischensätzen.

## [0.60.0] - 2026-12-27: Hörbücher mit saubereren Satzenden und Prüfung jedes Stücks

### Hinzugefügt

- **`vorlesen.sh --stimme-pruefen MASS`** vergleicht jedes Stück ab 1,5 Sekunden mit der Referenz der
  Stimme und erzeugt es bis zu dreimal neu, wenn es ihr weniger ähnelt. Selten klingt ein Stück nach
  einem fremden Sprecher. In einer blinden Hörprobe mit einer geklonten Stimme waren alle fünf Stücke
  unter 0,95 fremd, dazu eins mit 0,959. Bei anderen Stimmen kann der Wert abweichen. Unter Windows
  gibt es die Option nicht.
- **`vorlesen.sh --pruefbefehl PROGRAMM`** ruft je Stück ein eigenes Programm mit der WAV und dem Text
  auf, etwa eine Spracherkennung. Exit 0 heißt in Ordnung, 1 neu erzeugen, alles andere nicht geprüft.
- Bleibt ein Stück nach allen Fassungen auffällig, nimmt der Lauf die beste und nennt es im Log. Die
  Zusammenfassung zählt ersetzte und auffällige Stücke.

### Geändert

- **Beim Vertonen gilt auf dem Mac und unter Linux Temperatur 0,5 statt 0,9.** Satzenden gelingen damit
  öfter: Von 633 Stücken einer geklonten Stimme blieben 30 statt 88 ohne Nachlauf, und die Rechenzeit
  sank um 22 % (Mac mini M4 Pro). In blinden Hörproben mit drei Stimmen klang 0,5 nie schlechter.
  Gesprächsmodus und Windows behalten die Vorgabe des Modells. Angefangene Vertonungen rechnen ihre
  Stücke nach dem Update einmal neu.
- Die Sprechregeln für den Gesprächsmodus schreiben den Namen der App Paste als „Päist“, damit die
  Stimme ihn englisch ausspricht.

### Gemessen

- **Verworfen:** Temperatur 0,7 und `top_p` 0,9 halbierten die Stücke ohne Nachlauf nur. Eine längere
  Referenz und eine aus fertig vertonten Stücken senkten die Stimmähnlichkeit. Ein Verfahren, das
  störende Artefakte findet, ohne gute Stücke zu beanstanden, fand sich nicht.

## [0.59.0] - 2026-12-26: Antworten reden aus

### Geändert

- **Eine laufende Antwort redet aus, bevor eine Rückfrage oder Freigabe einer anderen Sitzung
  klingt.** Bisher hielt sie nach dem laufenden Satz an, und der Rest folgte danach. Die Rückfrage
  kommt weiter vor allen wartenden Antworten. Gemessen vom 07. bis 26.12.2026 auf einem Mac mini
  (M4 Pro): 91 Unterbrechungen; beim Ausreden hätte die Ansage im Median 12 Sekunden länger
  gewartet, im längsten Fall 97. Wer das alte Verhalten will, schaltet es mit `ausreden aus` ein.
  Nach dem Update gilt die neue Vorgabe, sobald der Dienst neu startet
  (`./sprechen.sh --beenden`).

### Hinzugefügt

- **Schalter „Antworten ausreden lassen“**, im Menü der Mac-App und als
  `claude_sprechen.py ausreden [an|aus] [--json]`. Er gilt für alle Projekte auf dem Gerät und wirkt
  ohne Neustart des Dienstes, auch während eine Antwort klingt. Ohne Angabe nennt der Befehl den
  Stand.
- `sprechen.sh --status` nennt den Schalter im Feld `ausreden`.
- `pruefen` meldet in der Zeile `Ausreden`, wenn der Schalter auf „aus“ steht, wenn er auf diesem
  Gerät nicht wirkt und wenn ein älterer Dienst noch läuft, der weiter unterbricht.

## [0.58.0] - 2026-12-25: Der Sprechdienst überlebt die Sitzung, die ihn gestartet hat

### Hinzugefügt

- **Der Sprechdienst protokolliert jedes Ende mit Grund**, in `sprechdienst.log` als Zeile
  „Dienst … endet: …“: `--beenden`, SIGTERM, Leerlauf, ersetzter Kern der Mac-App, Hänger der
  Tonausgabe oder Fehler. Bei `--beenden` nennt sie den aufrufenden Prozess und seine Vorfahren mit
  Namen und PID, ohne deren Argumente; unter Windows steht dort „unbekannt“. Bisher blieb offen, wer
  den Dienst beendet hatte. Ohne Zeile bleiben nur ein Absturz und SIGKILL von fremder Seite.
- **`sprechen.sh --kennung-aus DATEI`** statt `--bis-ergebnis ID`: Der Dienst liest die Kennung des
  Werkzeugaufrufs aus der Datei, sobald sie dort steht, auch während die Ansage schon klingt.
- Die Messpunkte einer Rückfrage oder Freigabe nennen den Modus der Sitzung (`permission_mode`).

### Geändert

- **Freigaben klingen bis zu zwei Sekunden früher.** Der Hook wartet höchstens eine Sekunde statt
  drei auf den Aufruf im Transkript. Claude Code schreibt eine Antwort erst, wenn sie vollständig
  ist, und fragt für ihre ersten Befehle schon vorher; die alte Frist lief vom 22. bis 24.12.2026
  deshalb in 128 von 469 Freigaben ganz ab. Den Aufruf sucht der Hook danach weiter, damit die
  Ansage auch dann mit dem Ende des Befehls verstummt. Rückfragen bleiben, wie sie sind.
- **`werkzeuge/kette.py` weist die Lücken nach einem Unterlauf getrennt aus**, für gestreamte
  Aufträge und für solche am Stück. Die gemeinsame Zeile bleibt.

### Behoben

- **Der Sprechdienst endet nicht mehr mit der Sitzung, die ihn gestartet hat** (macOS und Linux).
  T3 Code beendet am Ende einer Claude-Sitzung alle Prozesse, die aus ihr entstanden sind, mit
  SIGKILL. Das traf auch den Dienst, den alle Sitzungen gemeinsam nutzen: Eine laufende Ansage brach
  ab, und die nächste wartete, bis das Modell wieder geladen war. Der Dienst löst sich jetzt beim
  Start von der Sitzung.

## [0.57.0] - 2026-12-24: Hängt Core Audio, liefert der Dienst weiter und meldet es

### Hinzugefügt

- **Hängt Core Audio, liefert der Sprechdienst weiter an andere Geräte.** Er lädt das Modell jetzt
  getrennt von der Tonausgabe. Am 24.12.2026 hing coreaudiod von 01:47 bis 09:25 Uhr, und auch die
  zehn Antworten für andere Geräte blieben stumm. Antworten auf dem Mac selbst warten bis zu 5
  Minuten, Rückfragen bis zu 30; `--warten` endet mit Fehler.
- **Der Dienst prüft, ob Core Audio antwortet, und meldet einen Hänger nach gut 45 Sekunden**, im
  Protokoll, in `--status` (Feld `core_audio`), in `pruefen` und am Symbol der App. Die Meldung
  bleibt, bis Core Audio wirklich wieder antwortet. `pruefen` nennt sie auch für einen entfernten
  Rechner.
- **Mac-App: „Core Audio neu starten …“**, sichtbar nur bei einem Hänger, mit Warnung und dem
  Passwortdialog von macOS. Von selbst startet Stimmwerk Core Audio nie neu.
- **Mac-App: „Mitteilung, wenn Core Audio hängt“**, ab Werk aus, eine Mitteilung je Hänger.
- `werkzeuge/mikrofon.py --probe` prüft, ob Core Audio antwortet.

Geprüft ist das mit einem künstlich blockierten Laden der Tonausgabe, noch nicht an einem echten
Hänger von coreaudiod. Offen ist vor allem, ob der Passwortdialog dabei erscheint; den Befehl fürs
Terminal nennt `pruefen`.

### Geändert

- **`--status` nennt einen Hänger beim Laden unter `core_audio` statt als `"stillstand": "laden"`**,
  das es nur in 0.56.0 gab. `pruefen` versteht beides.
- **Lässt sich die Tonausgabe nicht laden, etwa weil PortAudio fehlt, bleibt der Dienst für
  Lieferungen bereit.** Bisher meldete er „Modell nicht ladbar“ und wies alles ab. Den Grund nennen
  `--status` und `pruefen`, der nächste lokale Auftrag versucht es neu.

## [0.56.0] - 2026-12-24: Weniger stille Fehler in Hörfassung, Dienst und Mac-App

### Hinzugefügt

- **`pruefen` meldet drei weitere Werte, mit denen die Stimme still bleibt oder anders spricht als
  eingestellt**: eine `SPRECHEN_STIMME`, die es nicht gibt, ein `SPRECHEN_LAUTER` außerhalb von 0
  bis 15 und ein `SPRECHEN_LEERLAUF`, das keine Zahl von Sekunden ist. `einstellen` lehnt die
  letzten beiden jetzt ab. `SPRECHEN_LEERLAUF=2h` galt bisher still als 1800 Sekunden.
- **Der Sprechdienst meldet, wenn Core Audio schon beim Laden nicht antwortet**, ab 30 Sekunden, im
  Protokoll, in `--status`, in `pruefen` und am Symbol der App. Am 24.12.2026 wartete er so 641
  Sekunden und meldete nur „lädt“. Neu startet er dann nicht: Er lädt weiter, sobald Core Audio
  antwortet.

### Geändert

- **Nach einem gescheiterten Laden des Modells startet der nächste Auftrag den Dienst neu.** Bisher
  wies der Dienst jeden Auftrag ab, bis er nach dem Leerlauf endete, auch wenn die Ursache weg war.
- **`sprechen.sh --warten` endet mit Exit 1, wenn der Auftrag an einem Fehler scheiterte.** Der
  Fehler stand bisher nur in der JSON-Ausgabe.
- **Die Hörfassung meldet, was sie vor dem ersten Kapitel und ab dem Glossar oder einem Verzeichnis
  auslässt**, mit Seite und Wortzahl (`hoerfassung.py` 1.5.0), ebenso den Umfang der Fußnoten.
  Beim ersten Kapitel beginnt sie nur noch, wenn danach „1.1 …“ oder „2 …“ folgt, sonst liest sie
  den ganzen Text.

### Behoben

- **Die Hörfassung verliert keinen Text mehr an sieben Stellen, an denen er bisher ohne Meldung
  wegfiel** (`hoerfassung.py` 1.5.0, `pdf_zu_text.py` 1.3.1):
  - Eine Fußnote „1 Vgl. …“ oder ein Satz wie „1 Million Euro …“ galt als erstes Kapitel, und alles
    davor fehlte. So war es bei allen drei geprüften Gutachten der Wissenschaftlichen Dienste des
    Bundestags.
  - Ein Eintrag „Glossar“ im Inhaltsverzeichnis oder ein Absatz, der mit „Glossare …“ beginnt,
    beendete den Text. Ohne Kapitelnummern tat das auch ein Abkürzungsverzeichnis vor dem Text.
  - Text neben einer Tabelle fehlte.
  - Hinweiskästen, die als Tabelle mit einer Zeile ankommen, fehlten.
  - Eine Überschrift ohne Nummer fehlte vor einem Satz wie „Abbildung 3 zeigt …“.
  - Scheiterte Tesseract, etwa ohne deutsche Sprachdaten, fehlten die gescannten Seiten. Jetzt
    nennt eine Meldung die Seiten und den Grund, und die Hinweise zur Installation nennen auch
    `tesseract-lang`.
  - Die letzten Zeilen einer Seite fehlten in PDFs mit vielen Fußnoten, weil deren Nummern als
    Seitenzahlen galten. Als Seitenzahl zählt jetzt nur noch, was mit den Seiten mitzählt.
- **Fußnoten entfallen auch, wenn der Fußnotenstrich als Linie gezeichnet ist** (`pdf_zu_text.py`
  1.3.1). Bisher erkannte die Hörfassung nur einen Strich aus Unterstrichen und las die übrigen
  Fußnoten mitten im Text vor. Ein Strich zählt nur, wenn darunter eine Fußnotennummer und nichts
  als kleinere Schrift steht, damit kein Haupttext wegfällt.
- **Einstellungen gehen nicht mehr verloren, wenn zwei Programme gleichzeitig schreiben.** Zwei
  Aufrufe von `eintragen`, `austragen` oder `einstellen`, etwa aus der App und einer Sitzung, laufen
  jetzt nacheinander; bisher fehlten danach Hooks oder Zeilen, und beide meldeten Erfolg. Ändert
  Claude Code die `settings.json` währenddessen, bricht `eintragen` ab und lässt dessen Fassung
  stehen. Hält ein anderer Aufruf die Sperre länger als 10 Sekunden, endet der Befehl mit einer
  Meldung.
- **Beim Vertonen geht keine fertige MP3 mehr verloren** (`vorlesen.sh`). Bricht ffmpeg oder der
  Lauf ab, bleibt die alte MP3 heil; bisher lag danach eine kürzere unter ihrem Namen. Ergäben zwei
  Eingaben wie `kapitel.txt` und `kapitel.md` dieselbe MP3, endet der Aufruf vor dem Rechnen mit
  einer Meldung; bisher überschrieb die zweite die erste.
- **Eine Hörfassung entsteht ganz oder gar nicht** (`hoerfassung.py` 1.5.0). War beim Schreiben der
  Datenträger voll, nahm der nächste Aufruf von `vorlesen.sh` die halbe Datei für fertig.
- **`sprechen.sh --datei` und `/sprechen datei` legen keine halbe Aufnahme mehr ab.** Stoppte
  jemand die Ausgabe, oder scheiterte das Rechnen mitten im Text, meldete der Aufruf die
  angefangene Datei als Erfolg. Rechnet ein anderer Rechner, braucht auch er diese Fassung.
- **Ein erneutes `einrichten.sh` behält die alte Umgebung, bis die neue geprüft ist.** Ohne Netz
  war sie bisher gelöscht, nach Strg+C blieb eine halbe liegen. Unter Windows ist das nur mit
  Attrappen geprüft.
- **Nimmt der Dienst eine Antwort nicht an, steht der Grund in `wiedergabe.log`.** Ohne
  Fernbetrieb und Gerätewahl sah die Zeile dort bisher aus wie eine geglückte Übergabe.
- **Die Mac-App zeigt Fehler, die sie bisher verschwieg.** „Prüfen“ meldete „Alles da.“, auch wenn
  die Prüfung nicht lief. „Entfernen“ behauptete bei einer kaputten `settings.json`, es gebe keinen
  Eintrag. Die Einrichtung sagte nichts, wenn Hörprobe, Eintragen oder Speichern der Stimme
  scheiterten.
- **`nochmal --ganz` liest nach einem erwähnten `<!--` weiter.** Bisher fiel der Rest der Antwort
  ohne Hinweis weg.
- **Der Filter für Zugangsdaten erkennt Namen wie `DB_PASSWORD=` und `OPENAI_API_KEY=`.** Bisher
  musste das Wort allein stehen, der Hook sprach einen solchen Wert in einer Sprechmarke oder einer
  Freigabe also mit. Dazu kommen `"password": "…"` in JSON und Schlüssel von Stripe und Google.
- **`nochmal --ganz` lässt auch Zugangsdaten in Backticks, Überschriften und nach fett gesetzten
  Namen aus.** Bisher las es etwa „Das Passwort: `…`“ samt Wert vor. In 6207 echten Antworten
  entfallen dadurch 5 Blöcke mehr als bisher (456 statt 451).
- **Die CI wird rot, wenn unter Linux ein Test scheitert.** Bisher zählte dort nur der Exit-Code
  von `tee`.
- **Die Tests des Sprechdienstes öffnen PortAudio nicht mehr.** Hing Core Audio, blieb die Suite
  ohne Zeitgrenze stehen.

## [0.55.0] - 2026-12-24: Ein hängender Dienst startet sich selbst neu

### Hinzugefügt

- **Der Sprechdienst erkennt einen Hänger und startet sich neu.** Kehrt ein Aufruf an die
  Tonausgabe 10 Sekunden lang nicht zurück oder kommt ein Auftrag, den der Dienst selbst spielt, 60
  Sekunden lang nicht weiter, übernimmt ein neuer Dienst und spricht, was noch wartete. Mit einem
  echten Hänger auf einem Mac mini M4 Pro lief der neue Dienst nach 13 Sekunden, alle drei wartenden
  Aufträge kamen an. Gerade laufende Lieferungen an andere Geräte brechen dabei ab. Nach zwei
  Neustarts in zehn Minuten startet erst der nächste Auftrag wieder einen Dienst. Hängt der Neustart
  von PortAudio, gilt dasselbe; bisher blieb die eigene Wiedergabe dann bis zu einem Neustart von
  Hand still. Dieser Fall ist nur mit den Tests geprüft.
- **Mitschnitt zu jedem Hänger.** Er liegt als `haenger-<Zeit>-<PID>.txt` neben dem Protokoll und
  nennt, wo jeder Thread stand. Die letzten drei bleiben.
- **`--status` nennt `stillstand` und `erholt`**: woran der Dienst seit wie vielen Sekunden steht,
  und den letzten Neustart samt Mitschnitt. `pruefen` meldet beides in Worten, die Mac-App zeigt
  einen Hänger wie eine gestörte Tonausgabe.
- **`/stimmwerk-debug`** sucht in Claude Code die Ursache, wenn die Stimme still bleibt: Es prüft
  Stummschalter, Solo, Mikrofonpause, Ausgabe und Dienst, startet einen hängenden Dienst neu und
  nennt die Ursache in einem Satz. Den Link auf `integrationen/claude-code/stimmwerk-debug.md` legt
  man einmal von Hand an, `eintragen` tut es nicht.
- **Laute im Gesprächsmodus.** Steht in einer Sprechmarke `[lachen]`, spielt der Dienst an dieser
  Stelle eine Aufnahme aus `<stimme>/laute/`, bei mehreren nie zweimal hintereinander dieselbe. Hat
  die Stimme den Laut nicht, entfällt die Klammer. Die mitgelieferten Stimmen haben keine Laute.
  `vorlesen.sh` und die Webseite lesen die Klammer weiter als Text.

### Geändert

- **`--beenden` beendet auch einen Dienst, der nicht antwortet.** Es bittet ihn zuerst und beendet
  ihn sonst hart; das dauert bis zu 20 Sekunden. Bisher endete der Befehl mit einem Fehler, und der
  Dienst lief weiter. Unter Windows bleibt es bei der Bitte.
- **Ein Wort in eckigen Klammern** liest die Stimme in einer Rückfrage und bei `nochmal --ganz` ohne
  die Klammern. In einer Sprechmarke gilt es als Laut und entfällt, wenn es keinen gibt; Zahlen,
  mehrere Wörter und Links bleiben.

### Behoben

- **Antworten blieben still, bis jemand den Dienst beendete.** Brach der Dienst eine Ausgabe genau
  in dem Moment ab, in dem sie von selbst endete, warteten in Core Audio zwei Threads aufeinander.
  In der Nacht zum 24.12.2026 blieb so neun Minuten lang jede Antwort still. Der Dienst wartet jetzt
  bis zu 0,5 Sekunden auf das eigene Ende, bevor er abbricht. In 1218 Abbrüchen über ein virtuelles
  Ausgabegerät hing keiner mehr, vorher 3 von 1045; bei gleicher Häufigkeit käme das zufällig in
  rund 3 von 100 Fällen vor. Ein Abbruch dauert dafür im Median 331 statt 215 Millisekunden, zu
  hören ist in dieser Zeit nichts.

## [0.54.0] - 2026-12-23: Rückfragen verstummen mit der Antwort

### Geändert

- **Eine Rückfrage verstummt, sobald sie beantwortet ist.** Bisher klang die Ansage weiter, bis
  dieselbe Sitzung die nächste Antwort schickte, im Median noch 10,5 Sekunden (110 Rückfragen und
  Pläne auf einem Mac mini M4 Pro). Jetzt endet sie rund 0,1 Sekunden nach der Antwort, auch mitten
  im Wort; der Satz davor bleibt im Verlauf. Ein neuer Hook ist nicht nötig. Im Terminal gilt das
  auch für einen angenommenen Plan, in T3 Code endet die Ansage eines Plans wie bisher mit der
  nächsten Antwort.
- **Die Ansage einer Freigabe endet mit dem freigegebenen Befehl.** Das Erteilen selbst meldet
  Claude Code nicht, bei einem langen Befehl klingt sie deshalb zu Ende. Lässt sich der Aufruf nicht
  eindeutig zuordnen, bleibt es beim bisherigen Verhalten.

### Hinzugefügt

- **`sprechen.sh --bis-ergebnis ID --transkript DATEI`** beendet einen Auftrag, sobald im Transkript
  von Claude Code das Ergebnis zu diesem Werkzeugaufruf steht, mit `--nur-erfolg` nur bei Erfolg,
  mit `--ergebnis-ab MS` nur ab diesem Zeitpunkt. Das Protokoll des Dienstes nennt solche Aufträge
  `erledigt`.
- **`sprechen.sh --subagent`** kennzeichnet einen Auftrag aus einem Subagenten. `--abloesen` beendet
  ihn nur, wenn der neue Auftrag ebenso gekennzeichnet ist.

### Behoben

- **Die Freigabe eines Subagenten klingt weiter, wenn der Hauptfaden fertig wird.** Bisher brach
  dessen Antwort die Ansage ab, obwohl der Subagent noch wartete (6 von 77 beendeten Freigaben).

## [0.53.0] - 2026-12-23: Sicherheitsupdates für transformers und PyMuPDF

### Geändert

- **transformers 5.25.1 statt 5.20.2.** Die neue Version schließt CVE-2026-145808: Der Server
  `transformers serve` ließ fremde Modelle laden und konnte dabei fremden Code ausführen.
  Stimmwerk startet diesen Server nicht und war darüber nicht angreifbar. Mit angehoben ist
  huggingface-hub (2.4.0 statt 2.3.0), neu dabei sind kernels und tomlkit, die transformers
  verlangt. Auf einem Mac mini M4 Pro und unter Ubuntu mit RTX 2000 Ada rechnet der Sprechdienst
  damit wie vorher.
- **PyMuPDF 1.26.7 statt 1.26.6.** Die neue Version schließt CVE-2026-3029: Der Befehl
  `embed-extract` von PyMuPDF konnte Dateien außerhalb des Zielordners schreiben. Stimmwerk ruft
  ihn nicht auf. In 28 PDFs mit 165 Seiten kam derselbe Text heraus wie mit 1.26.6.
- **Die neuen Pakete kommen mit `./einrichten.sh`.** Wer Stimmwerk als Klon nutzt, führt es nach
  dem Update einmal aus; die Mac-App bringt sie mit. Unter Windows sind huggingface-hub 2.4.0 und
  PyMuPDF 1.26.7 nicht mit Grafikkarte geprüft.
- **README: Webseite unter Linux.** Das Vertonen im Browser ist jetzt mit echtem Modell geprüft,
  auf Ubuntu mit RTX 2000 Ada über Skriptaufrufe: 84 Sekunden für die ersten 14 Sekunden Ton,
  danach 10 Sekunden für 10 Sekunden Ton.
- **Neues Fehlerbild: Der Anfang einer Ansage fehlt.** SoundSource kann den Anfang des ersten Tons
  eines neuen Prozesses verschlucken. Die Anleitung zum Gesprächsmodus nennt Ursache und Abhilfe.

## [0.52.0] - 2026-12-23: Texte im Browser vertonen

### Hinzugefügt

- **Webseite zum Vertonen.** `./webseite.sh` öffnet eine Seite, die nur auf diesem Rechner
  erreichbar ist: Text bis 20.000 Zeichen einfügen, Stimme wählen (auch eine private), anhören,
  das Tempo nachträglich verstellen, als MP3 speichern. Bisher ging das nur im Terminal. Wer
  danach ein Wort ändert, bekommt nur das betroffene Stück neu; scheitert eine Stelle, nennt die
  Seite sie und setzt mit den fertigen Stücken fort. Ein Signalton meldet das Ende, ein Haken
  schaltet ihn ab. Jede Vertonung bleibt 30 Tage in `~/.cache/stimmwerk/vertonungen/`, unter macOS
  ausgenommen von Time Machine. Mit `--einrichten` startet die Seite unter macOS beim Anmelden
  (LaunchAgent, Port 8095), `--entfernen` nimmt das zurück. Der Server bindet nur an 127.0.0.1 und
  weist Anfragen fremder Webseiten ab. Er braucht keine neuen Pakete. Solange er rechnet, beginnen
  Antworten des Sprechdienstes später. Unter Windows gibt es die Seite nicht, unter Linux ist sie
  nur mit den Tests geprüft.
- **SECURITY.md** mit dem Weg, eine Schwachstelle nicht öffentlich zu melden, und dem
  Sicherheitsmodell: was Verbindungen annimmt, was mit welchen Rechten auf der Platte liegt, was
  ins Netz geht und wovor Stimmwerk nicht schützt.
- **Stimme `kollegin-jung`.** Eine jüngere Frauenstimme mit herzlicherem Ton als `kollegin`. Im
  Gesprächsmodus wählbar mit `SPRECHEN_STIMME=kollegin-jung`, je Projekt über `SPRECHEN_STIMMEN`
  oder im Menü der Mac-App; Standard bleibt `kollege`. Beschreibung und Messwerte stehen im README
  unter „Eigene Stimme“.

### Behoben

- **Zugangsdaten im Verlauf bei Solo.** Sah eine Sprechmarke nach einem Schlüssel oder Passwort
  aus und schwieg das Projekt gerade wegen Solo, stand die ganze Antwort trotzdem im Verlauf.
  Jetzt steht dort nur der Ersatzsatz. Ältere Einträge entfernt `claude_sprechen.py verlauf
  --loeschen`, sonst verschwinden sie nach 7 Tagen.
- **Gesprochener Ton war für andere Konten lesbar.** Der zuletzt gesprochene Ton
  (`~/.cache/stimmwerk/letzte.pcm`) hat jetzt die Rechte 600, der Ordner der Audiodateien aus
  `--datei` und `/sprechen datei` 700. Beides greift ab der nächsten Antwort oder Datei, beim
  Sprechdienst nach dessen Neustart (`./sprechen.sh --beenden`).

## [0.51.0] - 2026-12-22: Solo, Zwischensätze und mehrere Stimmen je Projekt

### Hinzugefügt

- **Solo: nur ausgewählte Projekte hören.** `/sprechen solo 2h` nimmt das Projekt der Sitzung
  ins Solo, `/sprechen solo` in einer weiteren Sitzung nimmt deren Projekt mit der laufenden Frist
  dazu, `/sprechen solo aus` beendet es. Bis zur Frist schweigt aus allen anderen Projekten alles,
  auch Rückfragen, Freigaben, Abbrüche und ein Projekt, das zum ersten Mal antwortet. Bisher
  musste jedes andere Projekt einzeln stumm geschaltet werden. Still gebliebene Ansagen, auch
  feste Sätze wie „Claude wartet auf deine Freigabe.“, stehen mit dem Vermerk „Solo“ im Verlauf.
  Die Stummliste gilt weiter und gewinnt; wer ein Projekt ins Solo nimmt, nimmt es aus der
  Stummliste. Im Terminal `projekt-solo NAME [DAUER]` und `projekt-solo-aus NAME | --alle`,
  `projekte --json` mit den Feldern `solo_bis`, `solo` und `still`, `pruefen` meldet ein
  laufendes Solo. In der Mac-App wird ein Eintrag im Menü „Projekte“ mit ⌥ zu „Solo: Name“, oben
  steht dann „Solo beenden“, und im Symbol der Menüleiste bleibt nur die höchste Pfeife kräftig.
  Jede Ansage gibt ihr Projekt als `SPRECHEN_HERKUNFT` mit, über ssh als `env` vor `sprechen.sh`;
  das rechnende Gerät antwortet auf eine still gebliebene mit Exit 77. Ein Hook mit älterem
  Stand reicht `/sprechen solo` an Claude weiter, ohne Solo zu schalten; seine fertigen
  Antworten schweigen trotzdem (ab v0.38.0), seine Rückfragen klingen.
- **Zwischensatz vor längerer Arbeit.** Eine eigene Marke `<!-- zwischendurch: … -->` vor dem
  ersten Werkzeugaufruf spricht der Hook MessageDisplay sofort. Er entfällt, wenn die Antwort,
  eine Rückfrage oder ein neuerer Zwischensatz derselben Sitzung vor ihm dran ist oder er länger
  als 20 s wartet. Der Dienst bringt ihn auf den Pegel der Antworten derselben Stimme (EBU R 128,
  höchstens 6 dB), weil ein einzelner kurzer Satz dem Modell mal lauter, mal leiser gerät; dafür
  rechnet er ihn am Stück, und der erste Ton kam im Median nach 2,1 s statt nach 1,3 s (sieben
  Sätze, Mac mini M4 Pro, 22.12.2026). `SPRECHEN_ZWISCHENDURCH=0` schaltet ihn ab,
  `sprechen.sh --zwischen MS` ist der Weg dafür. Ohne MessageDisplay lässt der SessionStart-Hook
  die Regel weg.
- **Mehrere Stimmen je Projekt, Wahl je Antwort.** `SPRECHEN_STIMMEN='notizen=erzaehler,dozent'`
  gibt einem Projekt mehrere Stimmen; die erste spricht, eine Marke `<!-- sprechen dozent: … -->`
  wählt eine der übrigen für diese Antwort, auch für die Ansage vor einer Rückfrage und für
  `nochmal`. Eine Stimme, die nicht in der Liste des Projekts steht, zählt nicht.
- **Private Stimmen im Gesprächsmodus.** `SPRECHEN_STIMME` und `SPRECHEN_STIMMEN` kennen jetzt
  auch Stimmen aus dem privaten Ordner (`~/.config/stimmwerk/stimmen/` oder `$STIMMWERK_STIMMEN`),
  `pruefen` ebenso. Die Mac-App reicht `STIMMWERK_STIMMEN` an den Dienst weiter.
- **Zusatzreferenzen einer Stimme.** Im Ordner `<name>/` neben `<name>.wav` dürfen bis zu drei
  weitere Aufnahmen derselben Stimme liegen, `fragend`, `nachdenklich` und `erzaehlend`. Der
  Sprechdienst nimmt für ein Stück mit Frage die fragende, für die übrigen reihum die Aufnahme
  selbst, die erzählende und die nachdenkliche; mit nur einer Aufnahme beginnt jeder Satz mit
  derselben Melodie. In zwei Hörproben vom 22.12.2026 stieg bei einer Stimme mit wenig Tonumfang
  der Umfang um rund 1,5 Halbtöne, bei einer mit 7 bis 8 Halbtönen brachte es nichts. Die
  Endzeile `Auftrag:` im Protokoll zählt unter `haltungen`, welche Aufnahme wie oft sprach.
  `vorlesen.sh` nutzt weiter nur `<name>.wav`.

### Gemessen

- **Ganze Absätze und eine Wiederholungsstrafe von 1,2 statt 1,5** gegen den mechanischen Klang
  (README, „Verworfene Wege“): In einer blinden Hörprobe mit zwei Stimmen gewann die Strafe von
  1,2 nie, Absätze und der heutige Stand je einmal, der Tonumfang blieb gleich. Es bleibt bei Satz
  für Satz, weil Vorrang und Anhalten sonst erst am Absatzende greifen.

## [0.50.0] - 2026-12-20: Private Stimmen und weichere Satzenden

### Hinzugefügt

- **Privater Ordner für Stimmen außerhalb des Repos.** Stimmen, die nicht in ein öffentliches
  Repo gehören, etwa der Klon einer realen Person mit deren Erlaubnis, liegen in
  `~/.config/stimmwerk/stimmen/` (unter `$XDG_CONFIG_HOME`, wenn gesetzt) oder in einem Ordner
  aus `$STIMMWERK_STIMMEN`. `vorlesen.sh`, `qwen.py`, der Vorrat und der Sprechdienst finden sie
  über `qwen.stimme_pfad` und `qwen.stimmen`. Gibt es einen Namen in beiden Ordnern, gilt
  `stimmen/`, das Protokoll warnt einmal. Menü der App und Gesprächsmodus lesen weiter nur
  `stimmen/`. `vorlesen.sh -l` zeigt bei leerem oder fehlendem Ordner kein „*“.

### Geändert

- **Satzende mit Nachlauf beim Vorlesen.** Am Ende eines Stücks brach das Modell den letzten Laut
  ab: Der Ton fiel in 10 bis 40 ms auf Stille statt in 40 bis 100 ms wie zwischen zwei Sätzen,
  und das klang abgehackt. Jetzt spricht es hinter jedem Stück das Füllwort „Ja.“, und `qwen.py`
  schneidet in der Pause davor; die letzten 20 ms jedes Stücks werden ausgeblendet. Passt das
  Muster nicht, folgen zwei neue Versuche, danach der Weg ohne Füllwort. Die Zusammenfassung
  nennt diese Stücke. Kostet rund 15 % Rechenzeit (19.12.2026, Mac mini M4 Pro: 177 s statt
  153 s für 294 s Ton). Ein Ordner `*.stuecke/` von vorher wird nicht übernommen, sondern neu
  gerechnet. Der Sprechdienst bleibt ohne Nachlauf, dort zählt die Zeit bis zum ersten Ton.

### Gemessen

- **Aufnahmen mit Grundrauschen** (README, „Eigene Stimme“): Die nachgebildete Stimme übernimmt
  das Rauschen, und der Nachlauf am Satzende findet keine Pause mehr. An einem Ausschnitt aus
  einem Vortragsvideo griff er in 0 von 12 Stücken, mit entrauschter Aufnahme und Rauschsperre in
  10 (20.12.2026). Die Regel „Die Aufnahme nicht nachbearbeiten“ hat dafür eine Ausnahme.

## [0.49.0] - 2026-12-18: Kürzere Rückfragen

### Geändert

- **Eine lange Rückfrage nennt nur noch ihr Thema.** Der Hook `frage` sprach bisher jede Frage
  ganz, bevor er die Optionen ansagte. Jetzt klingt eine Frage nur bis 120 Zeichen ganz. Bei
  einer längeren sagt er „Claude fragt zu“ und das Thema aus dem Feld `header` der Rückfrage,
  ohne Thema „Claude hat eine Frage an dich.“ Die Optionen folgen wie bisher mit Ordnungszahl.
  Die Kennzeichen „(SC)“ und „(MC)“ am Ende einer Frage spricht er nicht mehr mit. Wer ohne
  Blick ins Fenster zuhört, erfährt bei einer langen Frage nur noch, worum es geht.
- **Vor einer Rückfrage hat die Sprechmarke höchstens einen kurzen Satz** (`sprechen.md`), und
  das Thema einer Rückfrage soll die Sache auf Deutsch in ein bis zwei Wörtern nennen. Während
  eine Rückfrage klingt, warten die Antworten anderer Sitzungen.

### Gemessen

- **Rückfragen klangen im Median 29 s, p90 48 s** (277 Rückfragen, die zu Ende klangen, 08. bis
  18.12.2026, Protokolle des Dienstes auf einem Mac). Die Sprechmarke davor trug 40 % der
  Zeichen, die Frage 39 %, die Optionen 21 %. Hinter Rückfragen lagen 40 % der Wartezeit im
  Dienst. Nach der Rechnung über die Zeichen sollten Rückfragen künftig im Median rund 16 s
  klingen; gemessen ist das noch nicht.

## [0.48.0] - 2026-12-18: Gerätewahl ohne Warten

### Geändert

- **Ein Gerät, an dem gerade getippt wird, gilt bei der Gerätewahl sofort.** Mit
  `SPRECHEN_GERAETE` fragt der Hook vor jeder Antwort alle Geräte nach der Zeit seit der letzten
  Eingabe und wartete bisher, bis alle geantwortet hatten. Das kostete auch dann rund 220 ms,
  wenn die Wahl ohnehin auf das eigene Gerät fiel, und 4 s, solange ein anderes Gerät schlief.
  Meldet jetzt ein Gerät höchstens 10 s, spielt es sofort, ohne die übrigen abzuwarten
  (höchstens `SPRECHEN_LEERLAUF`, falls kleiner). Sonst bleibt es bei der bisherigen Regel. Die
  nicht abgewarteten Abfragen sammelt der Hintergrundprozess nach der Übergabe ein und schreibt
  sie ins `wiedergabe.log`; war eines dieser Geräte kürzer unbenutzt als das gewählte, steht dort
  „Gerätewahl sofort verfehlt“. Wer zwei Geräte zugleich bedient, hört die Antwort auf dem, das
  zuerst antwortet, meist dem eigenen.
- **Die Zeile „Gerätewahl:“ nennt je Gerät die Antwortzeit in Millisekunden**, die Kette das
  Feld `wahl` (`sofort`, `alle` oder `frist`), und `werkzeuge/kette.py` teilt die Gerätewahl
  danach auf.
- **Die Angaben zum ersten Ton beim Streaming sind vereinheitlicht** auf den gemessenen Bereich
  von 0,7 bis 0,9 s; README, `app/README.md` und der Dienst nannten bisher 0,8 und 0,9 s.

### Gemessen

- **Vom 08. bis 18.12.2026, Mac mini mit einem MacBook als zweitem Gerät,** dauerte die
  Gerätewahl im Median 226 ms, p90 707 ms (1924 Antworten). In 63 % der Wahlen war der Mac mini
  vor höchstens 10 s benutzt, bei Freigaben in 48 von 57; nie waren beide Geräte binnen 60 s
  benutzt. Nach der Umstellung dauerten 9 Wahlen 38 bis 42 ms, in 8 davon hätte die alte Regel
  4 s auf das schlafende MacBook gewartet.

## [0.47.0] - 2026-12-17: Stumme Tonausgabe fällt auf

### Hinzugefügt

- **Der Dienst liest die Geräteliste neu, wenn sich die Tonausgabe nicht öffnen lässt.**
  PortAudio kennt nur die Geräte vom Start des Dienstes. Bekommt ein Gerät danach eine neue
  Kennung, etwa ein USB-Gerät, das aus- und wieder eingeschaltet wurde, scheiterte bisher jede
  Antwort, die der Dienst selbst spielen sollte, mit `PaErrorCode -9986`, bis er neu startete.
  Jetzt startet er PortAudio einmal je Auftrag neu, setzt das Ausgabegerät neu und versucht es
  noch einmal. Das kostet nur im Fehlerfall Zeit. Hängt Core Audio dabei länger als 5 s, fasst
  der Dienst PortAudio bis zu seinem Ende nicht mehr an.
- **Eine gestörte Tonausgabe wird gemeldet.** Öffnet sich auch so für zwei lokale Aufträge in
  Folge kein Stream, nennt `sprechen.sh --status` die Störung im neuen Feld `ausgabe`, die
  Zustandsdatei trägt `ausgabe_gestoert`, und `pruefen` meldet unter „Ausgabe“ einen Fehler mit
  Uhrzeit. Die Mac-App zeigt am Symbol ein Ausrufezeichen und in der Statuszeile „Tonausgabe
  gestört seit …“. Aufträge, die der Dienst an andere Geräte liefert, zählen nicht mit und
  laufen weiter. Der erste Stream, der wieder aufgeht, hebt die Meldung auf.
- **Protokolle mit Grenze.** `sprechdienst.log` und `wiedergabe.log` werden ab 2 MB zu `.1`, die
  älteren rücken auf, drei bleiben. Das Dienstprotokoll kürzt der Start des Dienstes, das
  Protokoll der Wiedergabe das Hook-Skript vor dem Schreiben. `werkzeuge/kette.py` liest alle
  Generationen und sagt es, wenn `--seit` weiter zurückreicht als das Protokoll.

### Behoben

- **Beim Kaltstart fehlte im Dienstprotokoll oft die Zeile `Eingang:` des ersten Auftrags.**
  sounddevice leitet beim Import die Fehlerausgabe kurz nach `/dev/null` um, und genau dann
  schrieb der Dienst die Zeile. Er schreibt sein Protokoll jetzt über eine Kopie der
  Fehlerausgabe.

### Gemessen

- **Auf einem Mac mini M4 Pro mit macOS 27.3** ergab ein Aggregatgerät, das gelöscht und neu
  angelegt wurde, dieselben Meldungen wie ein Ausfall, bei dem zwölf Stunden lang jede lokale
  Antwort still blieb. Der Neustart von PortAudio dauerte 10 bis 11 ms, danach spielte der
  Auftrag.

## [0.46.0] - 2026-12-17: Erledigte Rückfragen verstummen

### Hinzugefügt

- **Eine beantwortete Rückfrage hält die nächste Antwort nicht mehr auf.** Stop-Hook, `frage`,
  `freigabe` und `abbruch` geben dem Dienst mit `--abloesen` den Start des Hooks mit. Der Dienst
  beendet dann die Rückfragen und Freigaben derselben Sitzung, die vorher entstanden und noch
  klingen oder warten: Ein Stop, eine neue Rückfrage oder ein Abbruch kommt erst, wenn die
  Sitzung weitergegangen ist. Die Ansage bricht ab wie beim Stoppwort, danach folgt der neue
  Auftrag. Gewöhnliche Antworten derselben Sitzung spielen weiter zu Ende, ebenso alles aus
  anderen Sitzungen; `notification` löst nichts ab, weil sie die Marke einer noch offenen
  Rückfrage tragen kann. Wie `--vorrang` gilt es nur, wo der Dienst selbst spielt, nie über
  `--liefern`.
- **`sprechen.sh --abloesen MS`** (Epoch-Millisekunden, nur mit `--quelle`), Anfragefeld
  `abloesen` und Endgrund `abgeloest` im Protokoll des Dienstes. Kommt ein älterer Auftrag erst
  nach dem jüngeren an, endet er bei der Übernahme.
- **`werkzeuge/kette.py` zeigt die Wartezeit in der Schlange nach Verursacher**, über alle
  Eingänge im Dienst, auch die gelieferten anderer Geräte: gewöhnlich, Vorrang oder geliefert,
  eigene oder fremde Sitzung, die Zeit bis zum Ende des Verursachers getrennt. Dazu der Rest der
  eigenen Ansage, der beim Eingang eines Auftrags derselben Sitzung noch zu sprechen war.

### Gemessen

- **Vom 08. bis 17.12.2026 auf einem Mac mini M4 Pro** klangen Rückfragen samt Optionen im Median
  29 s. Von 5 005 s Warten in der Schlange lagen 934 s hinter einer Ansage der eigenen Sitzung,
  und 49-mal kam der nächste Auftrag einer Sitzung, während ihre Ansage noch im Median 6,9 s zu
  sprechen hatte.
- **Mit `--abloesen`** holte der Dienst den neuen Auftrag 112 und 114 ms nach seinem Eingang ab,
  einmal während die Rückfrage noch gerechnet wurde, einmal als sie schon ganz im Puffer lag; der
  erste Ton kam nach 1,1 s. Ein Auftrag einer anderen Sitzung löste nichts ab und wartete wie
  bisher.

## [0.45.0] - 2026-12-17: Erster Ton nach unter einer Sekunde

### Hinzugefügt

- **Der Sprechdienst streamt.** Beim Tempo 1,0 rechnet er jeden Satz in Blöcken von rund 0,32 s
  und spielt den ersten, sobald er bereitliegt, statt auf den ganzen ersten Satz zu warten. Atem
  und Limiter rechnen über 3 s Zusammenhang und halten 0,6 s zurück, damit ein Atemzug an einer
  Blockgrenze ganz erkannt wird. Den Player startet der Dienst selbst, sobald 0,5 s im Puffer
  liegen, auch nach einem Unterlauf. Ein Satz, dessen Ton länger wird als 0,13 s je Zeichen plus
  1,5 s, gilt als entgleist und bricht ab.
- **Ohne Streaming spricht der Dienst** bei jedem anderen Tempo (die Tempo-Änderung über ffmpeg gäbe
  an jeder Blockgrenze eine Naht), beim ersten Auftrag nach dem Laden des Modells, bei festen
  Ansagen aus dem Vorrat, unter Windows, mit mlx-audio unter 0.6.4 und wenn der Median der letzten
  zehn Aufträge über 0,8 s Rechenzeit je Sekunde Ton lag.
- **Messfelder in der Zeile `Auftrag:`:** `erstes_gestreamt`, `strom_faktor` (Rechenzeit je Sekunde
  Ton) und `luecken_ms` (Zeit ohne Ton nach einem Unterlauf). `werkzeuge/kette.py` zeigt das erste
  Stück und die Unterläufe getrennt nach Streaming, dazu die Lücken je Auftrag.

### Geändert

- **Das Standardtempo des Gesprächsmodus ist 1,0 statt 1,1**, weil nur damit gestreamt wird:
  Hook-Skript, `/sprechen datei`, das Menü „Tempo“ der Mac-App („1,00 (Standard)“) und ihre
  Hörprobe der Einrichtung. Wer das Tempo selbst eingestellt hat, auch über das Menü, behält
  seinen Wert und spricht dann ohne Streaming. `sprechen.sh` ohne `--tempo` bleibt bei 1,2.
- **Die Stille vor dem ersten Laut** kürzt der Dienst im ersten gerechneten Satz eines Auftrags auf
  0,15 s, wie bei den festen Ansagen. Spätere Sätze behalten ihre Pause.
- **mlx-audio 0.6.12 statt 0.6.1**, in `requirements.txt`, `requirements-linux.txt` und in der
  Mac-App. Erst seit 0.6.4 klingt Streaming mit einer geklonten Stimme in der ersten halben Sekunde
  wie am Stück (mlx-audio #1067). Neu in der App sind dadurch unter anderem requests, Jinja2 und
  certifi, aufgeführt in `THIRD_PARTY_LICENSES.md`.

### Gemessen

- **Auf einem Mac mini M4 Pro** kam der erste Ton gestreamt nach 0,69 bis 0,93 s statt nach 2,3 bis
  2,4 s, ohne Unterlauf in acht Antworten; aus dem signierten Bundle
  nach 0,75 und 0,85 s, über `--liefern` nach 0,77 und 0,90 s. Auf Linux mit RTX 2000 Ada (16 GB)
  nach 0,9 s. Die Stille am Anfang des Tons lag bei 155 ms statt um 430 ms.
- **Dieselben zwölf Töne, in Blöcken und am Stück bearbeitet,** unterscheiden sich in fünf Fällen um
  10 bis 40 ms an einem Rand eines Atemzugs; die Wörter sind gleich, angehört ohne hörbare Nähte.

## [0.44.0] - 2026-12-16: Andere Töne leiser, auch mit SoundSource

### Geändert

- **Mit SoundSource dämpft die Mac-App wieder**, ab macOS 27.3 und nur, wenn in den
  Systemeinstellungen unter Menüleiste > Live-Aktivitäten der Schalter für Kurzbefehle aus ist.
  Seit v0.40.1 ruhte der Weg, weil unter macOS 27 jeder Aufruf eines Kurzbefehls Speicher im
  Systemprozess `WidgetRenderer_Activities` belegt, den macOS nicht freigibt. Ab Werk ist der
  Schalter an; dann ruht das Dämpfen weiter, ebenso vor macOS 27.3, wo es den Schalter nicht gibt.
  Die Wache liest ihn laufend aus der Einstellungsdatei von macOS, ein Neustart ist nicht nötig.
- **`pruefen` und `daempfen kurzbefehle` nennen den Grund**, wenn das Dämpfen ruht: den Schalter
  samt Weg in den Systemeinstellungen oder dass es ihn auf diesem Mac nicht gibt. Die Wache meldet
  der App `kurzbefehle: null`, solange der Weg ruht (Protokoll `version` 4), und das Menü zeigt
  dann „ruht, SoundSource läuft“ mit einem Hilfetext, der den Schalter nennt.
- **Hörfassung für Qwen** (`hoerfassung.py` 1.4.0): „KI“ allein und vor einem Ergänzungsstrich
  wird „Ka-I“, weil Qwen „K-I“ allein englisch las; „Mail“ und „Web“ vorn im zusammengesetzten
  Wort bekommen einen Bindestrich („Mail-Entwurf“, „Web-Suche“). Deutsche Wörter wie „Webinar“,
  „Mailand“ oder „Weberei“ und Endungen wie in „E-Mails“, „Weben“ oder „Mailing“ bleiben.
- **Tabelle „Hörfassung prüfen“ im README** um sieben Fälle aus den Sprechtexten zweier
  Schulungsvideos ergänzt, etwa lange Ziffernfolgen, Namen in englischer Schreibung, kurze Wörter
  am Satzende und E-Mail-Adressen. Die Sprechmarke schreibt außerdem „gemörtscht“ und „Mörtsch
  Rikwest“ nach Gehör.

### Behoben

- **Das Wochenlimit nennt wieder, wann es weitergeht.** Claude Code schreibt es mit Datum
  („resets Dec 18 at 2pm“), das Muster kannte nur die Uhrzeit, und der Hook sagte den allgemeinen
  Satz. Jetzt heißt es etwa „Das Wochenlimit ist erreicht. Es geht am achtzehnten Dezember um
  vierzehn Uhr weiter.“

### Gemessen

- **Live-Aktivitäten unter macOS 27.3** (Mac mini M4 Pro, je 20 Aufrufe von „Stimmwerk lesen“ im
  Abstand von 3 s): Mit dem Schalter für Kurzbefehle an wuchs `WidgetRenderer_Activities` von 33,6
  auf 67,3 MB, rund 1,8 MB je Aufruf wie unter 27.2; mit ihm aus blieb er bei 68,1 MB.
- **Wortlaut des Abo-Limits am StopFailure-Hook**: 125 echte Limits vom 02. bis 15.12.2026, der
  Text stimmt mit dem Transkript überein; 12 Wochenlimits trugen ein Datum.

## [0.43.0] - 2026-12-07: Wartezeit bis zum ersten Ton messbar

### Hinzugefügt

- **Messpunkte der ganzen Kette.** Vom Ereignis in Claude Code bis zum ersten hörbaren Ton zerlegt
  jeder Auftrag seine Wartezeit in Glieder, in Millisekunden. Das Hook-Skript gibt eine Kennung
  mit (Umgebung `SPRECHEN_KETTE`, an den Dienst als Feld `kette`) und schreibt Zeilen `Kette:`
  in `wiedergabe.log`: stdin gelesen, Warten auf das Transkript samt Ausgang, Übergabe,
  Gerätewahl, Warten auf `wiedergabe.lock`, Aufruf von `sprechen.sh`. Text und Werte aus
  `tool_input` kommen nicht hinein.
- **Zeilen `Eingang:` und genau eine Endzeile je Auftrag im Protokoll des Dienstes.** Die Endzeile
  nennt den Grund (fertig, abgebrochen, angehalten, still, gestoppt, verfallen, fehler) und die
  Zeitpunkte ab dem Eingang: Warteschlange, Mikrofon-Abfrage, Sperre des Players, erstes Stück
  gerechnet, Start des Players samt Grund und Pufferstand, Stille am Anfang des Tons und den
  ersten Ton am DAC. Auch Aufträge ohne Kennung, etwa von anderen Geräten, bekommen beide Zeilen;
  so lässt sich sehen, hinter wem ein Auftrag wartete.
- **`werkzeuge/kette.py`** verbindet beide Protokolle und gibt je Glied und Ereignis Median und
  p90 aus, dazu den Anteil der Glieder an den langsamsten 10 % und was nicht in die Zahlen eingeht
  (ohne Partner, ohne Ende, negative Abstände). Nur Standardbibliothek; `--seit`, `--json`.

### Geändert

- **Die Zeile `Auftrag:` im Protokoll trägt die Messpunkte.** Die Antwort auf `--warten` und
  `letzter_auftrag` im Status bleiben wie bisher, `erster_ton_s` ebenso. Die Messung im Player
  fängt jeden eigenen Fehler, damit die Wiedergabe nie daran abbricht.

### Gemessen

- **Auf einem Mac mini M4 Pro mit USB-Lautsprechern**, je fünfmal Stop und Freigabe mit
  Gerätewahl „hier“ und einmal mit einem zweiten Gerät: Eine Stop-Antwort mit einem Satz unter 100
  Zeichen erreichte den ersten Ton im Median nach 2,4 s, davon 1,6 s für das erste Stück und 0,5 s
  Stille am Anfang des Tons. Eine Freigabe aus dem Vorrat klang nach 0,44 s. Die Gerätewahl mit
  einem zweiten Mac über ssh kostete 0,62 bis 0,66 s, nur „hier“ 0,03 s.

## [0.42.0] - 2026-12-07: Freigaben klingen sofort

### Hinzugefügt

- **Vorrat fester Ansagen.** Rückfragen, Freigaben, Abbrüche und der Ersatzsatz ohne Marke
  bestehen aus wenigen festen Sätzen. Das Hook-Skript gibt den festen Teil mit
  (`sprechen.sh --fest`), der Dienst rechnet ihn einmal und spielt ihn danach ohne Rechnen. Bei
  einer Freigabe mit Beschreibung kommt der Anfang („Claude wartet auf deine Freigabe für einen
  Befehl:“) aus dem Vorrat, die Beschreibung rechnet der Dienst, während er klingt. Die Stille
  vor dem ersten Laut kürzt der Vorrat auf 0,15 Sekunden. Neu gerechnet wird nach 30 Tagen und
  nach einem Wechsel von Stimme, Tempo, Lautheit oder der Version von mlx-audio.
- **Prüfung vor dem Ablegen.** Eine Aufnahme, die mitten im Laut endet oder deren Dauer nicht zum
  Text passt, kommt nicht in den Vorrat; der Satz wird beim nächsten Mal neu gerechnet.
- **Unterbefehl `vorrat [an|aus|leeren|letzte-neu] [--json]`** und in der Mac-App das Untermenü
  „Gesprächsmodus“ > „Feste Ansagen“: „Vorrätig halten“ (Datei `~/.cache/stimmwerk/vorrat-aus`,
  standardmäßig an), „Letzte neu vertonen“, „Alle neu vertonen“.

### Behoben

- **Freigaben aus Subagenten warteten drei Sekunden.** `freigabe` wartet, bis der Aufruf im
  Transkript steht, damit eine Marke davor mitklingt. Der Aufruf eines Subagenten steht aber
  nie in `transcript_path`, sondern in dessen eigenem Transkript; jede solche Freigabe lief in
  die volle Frist. `freigabe` sucht jetzt auch in den fünf jüngsten Transkripten von
  Subagenten. Im Hauptfaden bleibt das Warten.

### Gemessen

- **Erster Ton einer Freigabe** auf dem Mac mini M4 Pro, vom Aufruf des Hooks bis zum ersten Ton
  am Player, ohne Gerätewahl über ssh, je fünf Läufe: vorher 4,9 bis 5,7 Sekunden, mit Vorrat
  im Median 0,24 Sekunden. Vor der Änderung kamen 156 von 163 gesprochenen Freigaben aus
  Subagenten.
- **50 Probeaufnahmen der festen Sätze** (Stimme kollegin, Tempo 1,0, 8 dB lauter): 11 endeten
  ohne Stille mitten im letzten Laut (mlx-audio 0.6.1), ihr Ende lag 4 bis 19 dB unter dem
  Sprachpegel, bei allen übrigen 21 dB und mehr. Vor dem ersten Laut lagen 0,16 bis 0,8 Sekunden
  Stille.

## [0.41.1] - 2026-12-06: Menü der Mac-App neu geordnet

### Geändert

- **Das Menü der Mac-App ist neu geordnet.** Stopp, Nochmal und Verlauf stehen in einer eigenen
  Gruppe unter Lautstärke und Stummschalten. „Pause bei Mikrofon“ und „Andere Töne dämpfen“
  stehen jetzt unten bei „Gesprächsmodus“ und „Bei Anmeldung starten“, zu den Schaltern, die man
  einmal setzt. Kein Eintrag ist neu oder weggefallen.
- **Neue Sprechregel: Wörter ankündigen, über die gesprochen wird.** Anführungszeichen hört man
  nicht, ein Satz wie „nach gelang fehlt ein Komma“ ist beim Zuhören unverständlich. Die Marke
  sagt jetzt „nach dem Wort gelang fehlt ein Komma“.

### Gemessen

- **1829 Sprechmarken aus echten Sitzungen** (26.11. bis 06.12.2026) gegen die Regeln in
  `sprechen.md` gezählt: Länge im Median 37 Wörter, 2 % über 60; Sätze im Median 11 Wörter,
  0,8 % über 25; keine Klammern, Backticks, Gedankenstriche oder Abkürzungen mit Punkt. Die
  einzige Lücke waren zitierte Wörter. Eine Hörprobe mit Buchstabenkürzeln (CI, PDF, README,
  MLX) und Versionsnummern mit Ziffern klang richtig; dafür braucht es keine Regel.

## [0.41.0] - 2026-12-06: Sprechmarke in T3 Code sichtbar

### Hinzugefügt

- **Die Sprechmarke in Apps zeigen.** Apps, die Claude Code einbetten und Markdown darstellen,
  etwa T3 Code, blenden den HTML-Kommentar `<!-- sprechen: … -->` aus. Mit `marke an` steht
  dort unter der Antwort eine Zeile `> 🔊 …` mit dem Text, den Stimmwerk vorliest. In der
  Mac-App schaltet das der Eintrag „Gesprächsmodus“ > „Sprechmarke in Apps zeigen“,
  standardmäßig aus; `pruefen` meldet den Stand in der Zeile `Marke`.
- **Hook MessageDisplay (`anzeige`), eingetragen mit `eintragen --anzeige`**, in der
  Einrichtung der App „Sprechmarke in Apps zeigen können“. Er formt nur die Marke um, die auch
  gesprochen wird, und nur, wenn Claude Code eine Nachricht auf einmal schickt, wie über das
  Agent SDK. Text davor oder danach trennt eine Leerzeile. Eine leere Marke, eine in einem Zitat
  und eine nach einem nicht geschlossenen Kommentar bleiben, wie sie sind. Bei jedem Fehler
  zeigt Claude Code das Original. Braucht Claude Code ab 2.1.152.

### Geändert

- **Im Terminal bleibt die Marke roh.** Dort schickt Claude Code die Antwort Zeile für Zeile,
  und der Hook lässt sie unverändert. Er gehört deshalb nicht zur Grundeinrichtung: Claude Code
  wartet im Terminal bei jeder Zeile auf ihn, auch bei `marke aus`.

### Behoben

- **Zwei Tests des Sprechdienstes scheiterten unter Linux gelegentlich** (3 von 9 Läufen): Sie
  prüften die Sperre der Mikrofonpause und die Zustandsdatei, bevor der Dienst sie geschrieben
  hatte. Sie warten jetzt darauf; der Dienst selbst ist unverändert.

### Gemessen

- **Mit Claude Code 2.1.334 und 2.1.337 auf einem Mac mini M4 Pro:** T3 Code ruft den Hook einmal
  je Antwort auf und zeigt seinen Text. Das Terminal ruft ihn für jede Zeile, 4 bis 11 Mal je
  Antwort; mit `"verbose": true` zeichnet es die fertige Antwort danach aus dem Original. Der
  Start des Hook-Skripts dauert rund 0,06 s.

## [0.40.1] - 2026-12-06: Dämpfen mit SoundSource ruht wieder

### Geändert

- **Mit SoundSource ruht das Dämpfen wieder**, wie vor v0.40.0, und der Eintrag im Menü heißt
  wieder „Andere Töne dämpfen: ruht, SoundSource läuft“. Der Weg über die Regler in SoundSource
  braucht für jede Antwort mehrere Aufrufe von Kurzbefehlen. Unter macOS 27.2 legt jeder Aufruf
  eine Live-Aktivität an, deren Speicher der Systemprozess `WidgetRenderer_Activities` nie
  freigibt, auch bei Kurzbefehlen ohne SoundSource und beim Aufruf über „Shortcuts Events“. Der
  Code bleibt; er geht wieder an, wenn eine neue Fassung von macOS das behebt oder abschalten
  lässt und eine Messung das zeigt. Ohne SoundSource dämpft die App weiter mit dem Tap,
  unverändert.
- **Was v0.40.0 in SoundSource gedämpft und gesichert hat, stellt die Wache noch zurück**, sobald
  das Programm wieder spielt, jetzt höchstens einmal je Minute statt alle 5 s. `daempfen aus`
  tut es, wenn keine Wache läuft; `pruefen` nennt solche Programme samt Wert davor.
- **`daempfen kurzbefehle` richtet nichts mehr ein** und sagt, warum. Der Menüeintrag
  „Kurzbefehle für SoundSource einrichten“ erscheint nicht mehr.

### Gemessen

- **Auf einem Mac mini M4 Pro mit macOS 27.2:** je Aufruf von `shortcuts run` 1 bis 2 MB mehr
  in `WidgetRenderer_Activities`, ohne Aufrufe kein Zuwachs und 0 % CPU. Nach einem Tag mit
  vielen tausend Aufrufen hielt der Prozess 10,7 GB und zwei Kerne im Leerlauf, Fensterwechsel
  stockten. Beenden des Prozesses (macOS startet ihn neu) behob das. `shortcuts list` kostet
  nichts.

## [0.40.0] - 2026-12-06: Andere Töne leiser, solange Stimmwerk spricht

### Hinzugefügt

- **Mac-App: „Andere Töne dämpfen“.** Solange Stimmwerk auf diesem Mac spricht, spielen Musik,
  Videos und jeder andere Ton leiser, auch bei Antworten anderer Rechner, die hier klingen. Ein
  Regler „Andere Töne“ darunter sagt, wie laut sie bleiben: 0 stumm, 100 unverändert, Vorgabe 50
  (quadratisch wie der Regler der Lautstärke, rund 12 dB leiser); ein neuer Wert gilt auch beim
  Sprechen. Standardmäßig aus. Im Hook-Skript `daempfen an|aus` und `daempfung PROZENT`, in
  `pruefen` die Zeile `Dämpfen`. Nur macOS und nur mit laufender App.
- **So dämpft die App:** Eine Wache in Python (`werkzeuge/daempfen.py`) erkennt an
  `player.lock`, ob hier Stimmwerk klingt, ohne die Sperre zu nehmen. Die App legt dann einen
  Process-Tap von Core Audio über alle anderen Programme und gibt deren Ton leiser wieder aus.
  Beim ersten Mal fragt macOS nach der Berechtigung „Bildschirm- und Systemaudioaufnahme“ (nur
  Systemaudio). Endet die App, endet der Tap mit ihr. Protokoll in
  `~/Library/Logs/stimmwerk/daempfen.log`.
- **Mit SoundSource dämpft Stimmwerk über dessen Regler.** SoundSource spielt den Ton aller
  Programme selbst aus, auch die Stimme, deshalb geht dort kein Tap. Stattdessen stellt die Wache
  die Regler anderer Programme in SoundSource leiser und danach zurück, über zwei Kurzbefehle
  („Stimmwerk lesen“, „Stimmwerk setzen“). Der Menüeintrag „Kurzbefehle für SoundSource
  einrichten“ (`daempfen kurzbefehle`) erzeugt und signiert sie auf deinem Mac, die
  Kurzbefehle-App zeigt sie zum Import. Die Werte davor sichert die Wache in
  `~/.cache/stimmwerk/daempfen.soundsource`; jeder geordnete Weg stellt zurück, auch das Beenden
  der App. Ein Programm, das beim Sprechen pausiert, kommt zurück, sobald es wieder spielt. Nur
  nach einem Absturz bleiben Programme leise, bis die App wieder läuft; `pruefen` nennt sie dann
  in der Zeile `SoundSource` samt Wert davor, und `daempfen aus` stellt zurück.
- **Grenzen mit SoundSource:** Die Stimme erkennt Stimmwerk an ihrem Namen dort („python3.12“,
  „ffmpeg“, „sshd-session“ oder die App, die den Dienst startete); fremde Programme gleichen
  Namens bleiben laut. Ein Programm, das erst beim Sprechen anfängt, bleibt laut. Bis die Musik
  leiser ist, vergehen rund 0,6 s statt 0,3 s beim Tap. Programme über 100 % bleiben unberührt,
  und 0 heißt dort 1 %, weil 0 stumm schaltet.

### Geändert

- **Der Dienst markiert den ersten Ton in `player.lock`** (viertes Feld `spielt`). Er sperrt
  schon vor dem Rechnen des ersten Satzes; die Wache dämpft deshalb eine Sekunde nach dem
  Sperren oder bei dieser Marke, statt rund 2,5 s vor dem ersten Wort. Alle anderen Leser der
  Sperrdatei nehmen weiter nur die ersten Felder.
- **Die Pause bei belegtem Mikrofon nimmt die Mac-App aus**, damit ihr Tap nicht als Aufnahme
  zählt.

### Gemessen

- **Mit SoundSource 6.2.0 auf einem Mac mini M4 Pro mit macOS 27.2:** Musik rund 0,6 s nach
  Beginn des Dämpfens leiser, 1,2 bis 1,9 s nach dem letzten Ton zurück; hartes Beenden der App
  beim Dämpfen stellte in 2,1 s zurück. Auf macOS 15 ist das Dämpfen noch nicht geprüft.

## [0.39.0] - 2026-12-05: Die ganze Antwort auf Zuruf

### Hinzugefügt

- **`/sprechen ganz` liest die letzte Antwort einmal ausführlich vor**, für alle, die gerade
  nicht auf den Bildschirm schauen. Claude fasst sie in die Sprechmarke: der ganze Inhalt in der Reihenfolge der
  Antwort, Tabellen als Sätze, Bezeichner und Pfade benannt statt vorgelesen, höchstens rund 600
  Wörter, etwa vier Minuten. Geschrieben steht nur ein Satz, der Modus der Sitzung bleibt. Das
  kostet einen Zug. Im Modus aus, im Datei-Modus, bei stummem Gerät oder stummem Projekt und in
  Codex antwortet stattdessen der Prompt-Hook mit einem Satz, ohne Zug.
- **`claude_sprechen.py nochmal --ganz [N | --kennung ID]`** liest die ganze Antwort eines
  Eintrags im Verlauf vor, ohne Zug an Claude und auch für ältere Antworten. Das Hook-Skript
  bereitet sie selbst auf: ohne Sprechmarke und Codeblöcke („Ein Codeblock steht im Text.“),
  Tabellen bis acht Zeilen als Sätze, größere nur genannt, Listen und Überschriften als Sätze.
  Von Inline-Code bleiben Wörter und der letzte Teil eines Pfades; Befehle, Hashes und Ausdrücke
  mit Sonderzeichen fallen weg, im Satz bleibt dort eine Lücke. Ein Absatz, der nach
  Zugangsdaten aussieht, wird zu „Ein Absatz ist ausgelassen.“ Höchstens rund 600 Wörter, danach
  „Der Rest steht im Text.“, ab 300 Wörtern vorn die geschätzte Dauer. Fehlt dem Eintrag die
  ganze Antwort, sagt der Befehl das, statt eine ältere zu nehmen.
- **Mac-App: Mit ⌥ wird jeder Eintrag im Menü „Verlauf“ zu „ganz vorlesen“**, oder grau zu „nur
  Kurzfassung“, wo die ganze Antwort fehlt. Der Tooltip nennt die Taste.
- **Sprechregeln für Entscheidungen, Freigaben und Fehlschläge.** Bei einer Entscheidung im Text
  nennt die Sprechmarke die Optionen mit dem Unterschied, der sie trennt, und die Empfehlung mit
  Grund; bei einer Freigabe, was passiert und was schiefgehen kann; bei einem Fehlschlag, was
  nicht geht, was versucht wurde und was jetzt gebraucht wird. Wartet Claude auf dich, sagt der
  letzte Satz das. Dazu: Namen statt einer bloßen Anzahl (bis fünf alle), nie Zugangsdaten oder
  Logzeilen, ein Name für eine Sache.

### Geändert

- **Der Verlauf hält zur Sprechmarke die ganze Antwort** (Feld `antwort`), so wie sie im
  Transkript steht, auch bei einem stummen Projekt und nach einer Rückfrage, deren Marke schon
  klang. Nicht für den Zug von `/sprechen ganz` und nicht für Aufträge anderer Geräte: Deren
  Antwort liegt im Verlauf des Geräts, auf dem die Sitzung lief. `verlauf` markiert solche
  Einträge mit „+“, `verlauf --json` mit dem Feld `ganz`. „Verlauf löschen“ löscht sie mit.
- **Eine Antwort ohne Sprechmarke kommt mit dem Ersatzsatz in den Verlauf**, damit sich gerade
  sie ganz vorlesen lässt.
- **Ein Gerät mit älterem Hook** liest `/sprechen ganz` als Einschalten des Gesprächsmodus. Auf
  jedem Gerät mit eigenem Klon (etwa einem Linux-Rechner im Fernbetrieb) erst nachziehen.

## [0.38.0] - 2026-12-04: Projekte auf Zeit stumm

### Hinzugefügt

- **Ein Projekt eine Weile nicht hören, die anderen schon.** `/sprechen stumm projekt 30m`
  schaltet das Projekt der Sitzung stumm, mit allen Sitzungen darin; `/sprechen laut projekt`
  hebt es früher auf. Ein Projekt ist nie ohne Frist stumm: Ohne Dauer gilt
  `SPRECHEN_STUMM_DAUER`, sonst eine Stunde. Es schweigen nur fertige Antworten. Rückfragen,
  Freigaben und Abbrüche durch einen Fehler kommen durch, damit ein Projekt, das auf dich wartet,
  nicht unbemerkt steht. Die Stummschaltung gilt ab der nächsten Antwort, auch für eine, die beim
  Schalten noch auf den Dienst wartete; was gerade klingt, spielt zu Ende.
- **Mac-App: Menü „Projekte“** mit den Projekten der letzten 24 Stunden, neueste zuerst. Ein
  Klick schaltet ein Projekt für die Dauer stumm, die oben im Menü gewählt ist, ein zweiter
  wieder laut; ein Häkchen heißt stumm. Rechts steht, bis wann es stumm ist, „spricht“ oder wann
  es zuletzt sprach. Der Titel zählt die stummen Projekte, „Alle wieder laut“ hebt alle auf.
- **Mac-App: Die Statuszeile nennt das Projekt**, das gerade spricht („Dienst spricht:
  Notizen“), und der Verlauf vermerkt eine Antwort aus einem stummen Projekt als „Projekt
  stumm“.
- **`claude_sprechen.py projekte [--json]`, `projekt-stumm NAME DAUER` und `projekt-laut NAME |
  --alle`** für Menü und Terminal. Die Liste liegt als `~/.cache/stimmwerk/stumm-projekte` auf
  dem Gerät, das rechnet; ein Gerät mit `SPRECHEN_ENTFERNT` liest und schaltet sie dort über
  `sprechen.sh --projekte`, `--projekt-stumm`, `--projekt-laut` und `--projekte-laut`. `pruefen`
  nennt stumme Projekte und meldet eine unlesbare Liste.

### Geändert

- **Der Stop-Hook kennzeichnet fertige Antworten** mit `SPRECHEN_PROJEKT`, über ssh als `env`
  vor `sprechen.sh`. Nur eine so gekennzeichnete Antwort darf in einem stummen Projekt
  schweigen; ein älterer Stand auf dem Rechner, der rechnet, übergeht die Variable. Der
  Sprechdienst nimmt eine solche Antwort in einem stummen Projekt nicht an und endet mit Exit 76,
  noch bevor er startet, und verwirft sie, wenn das Projekt stumm wird, während sie wartet. Der
  Status des Dienstes nennt das Projekt des laufenden Auftrags (Feld `projekt`).
- **Projektnamen in Ansage und Menü** fassen Trennzeichen gleich zusammen: `dta-agent` und
  `Dta agent` sind dasselbe Projekt.
- **Ein Gerät mit einem älteren Hook** schickt die Kennzeichnung nicht mit; seine Antworten
  klingen trotz stummem Projekt. Dort liest der Hook `/sprechen stumm projekt 30m` als `stumm`
  für alle Geräte, ohne Frist.
- **Ein Mac, der nur abspielt** (Gerätewahl), zeigt im Menü „Projekte“ erst etwas, wenn seine
  Einstellungsdatei `SPRECHEN_ENTFERNT` und `SPRECHEN_ENTFERNT_REPO` auf den Rechner setzt, der
  rechnet. Damit wirkt auch „Stumm“ von dort aus auf diesem Rechner.
- **Gleichnamige Ordner** fallen zusammen; ein Worktree mit eigenem Ordnernamen oder eine
  Sitzung, die in einem Unterordner beginnt, ist ein eigenes Projekt.

## [0.37.0] - 2026-12-03: Pause, solange das Mikrofon belegt ist

### Hinzugefügt

- **Pause bei belegtem Mikrofon** (nur macOS ab 14.2, standardmäßig aus). Benutzt ein anderes
  Programm das Mikrofon, etwa für ein Telefonat, ein Meeting oder ein Diktat, blendet der
  Sprechdienst binnen rund einer Sekunde aus, auch wenn die Antwort noch gerechnet wird. Drei
  Sekunden nach dem Ende spricht er mit dem angefangenen Satz von vorn weiter. Kommt eine Antwort,
  während das Mikrofon schon belegt ist, klingt kein Satz an. In der Pause hält der Dienst die
  Sperre des Players: Antworten anderer Rechner, die hier spielen sollen, warten, und eine, die
  gerade spielt, bricht ab; ihr Text steht im Verlauf. Antworten, die länger als 5 Minuten
  warten, verfallen, Rückfragen nach 30 Minuten.
- **Mac-App: Eintrag „Pause bei Mikrofon“** mit Häkchen unter „Stumm für“. In der Pause heißt
  die Statuszeile etwa „Angehalten, Mikrofon belegt von zoom.us“.
- **`claude_sprechen.py mikrofon [an|aus] [--json]`** schaltet die Pause auf diesem Gerät über
  die Datei `~/.cache/stimmwerk/mikrofon`; wo die Abfrage nicht geht, lehnt `an` mit Exit 1 ab.
  Programme, die das Mikrofon dauerhaft halten, nimmt `SPRECHEN_MIKROFON_IGNORIEREN` in der
  Einstellungsdatei aus; `com.rogueamoeba.arkaudiod` zählt nie. `pruefen` meldet mit Schalter
  eine Zeile „Mikrofon“.
- **`werkzeuge/mikrofon.py`** fragt Core Audio in zwei Stufen: ob ein Gerät mit Eingang läuft,
  und nur dann, welche Programme aufnehmen. Mit `--json` für die Fehlersuche, nur
  Standardbibliothek, ab Python 3.9.

### Behoben

- **Stopp ohne Quelle meldete eine angehaltene Antwort als fertig.** Wer mit `--warten` auf eine
  Antwort wartete, die für eine Rückfrage angehalten war, bekam nach einem Stopp aller Aufträge
  `"abgebrochen": false`.

### Gemessen

- **Erkennung** am 03.12.2026 auf einem Mac mini M4 Pro mit macOS 27.2: Diktat von macOS
  (`corespeechd`), `/voice` in Claude Code, Diktat in T3 Code, Sprachmemos, Meetings in Edge und
  DuckDuckGo sowie Sprachmemos mit AirPods, jeweils binnen einer Sekunde erkannt. Musik über
  Lautsprecher und AirPods ließ kein Eingabegerät laufen. Ein Anruf über das iPhone am Mac ist
  nicht gemessen.
- **Kosten:** alle Geräte 1,5 bis 4 ms, alle Programme 60 bis 600 ms je nach Zahl der Programme
  mit Ton, unter Last bis 1,9 s. Die Programme fragt der Dienst deshalb nur, wenn ein Gerät läuft,
  und dann höchstens alle 2 s; mit dieser Abfrage im Takt lag coreaudiod bei 5 bis 15 % CPU.

## [0.36.0] - 2026-12-03: Lautstärke der Stimme in der Menüleiste

### Hinzugefügt

- **Mac-App: Regler für die Lautstärke**, oben im Menü zwischen einem leisen und einem lauten
  Lautsprecher. Er regelt nur die Stimme von Stimmwerk, nicht den Mac, von 0 bis 100 % und nur
  für dieses Gerät. Eine laufende Antwort wird beim Ziehen sofort leiser, auch wenn sie schon
  ganz gerechnet im Puffer liegt. Die Kurve ist quadratisch, in der Mitte ist die Stimme rund
  12 dB leiser. Zeigen die Hooks auf einen Klon, der den Befehl noch nicht kennt, meldet die App
  das und stellt den Regler zurück.
- **`claude_sprechen.py lautstaerke [PROZENT] [--json]`** liest oder setzt die Lautstärke dieses
  Geräts in `~/.cache/stimmwerk/lautstaerke`; 100 löscht die Datei. Eingerechnet wird beim
  Abspielen: im Sprechdienst, der selbst spielt, und im Player unter der Sperre, auch für
  Antworten anderer Rechner, deren Hook-Skript den Befehl kennt. Der Mitschnitt für „Nochmal“,
  gelieferter Ton und Audiodateien bleiben unverändert. Ohne `python3` auf dem Gerät und unter
  Windows wirkt sie nicht.
- **`pruefen` meldet eine Lautstärke unter 100 %** als Hinweis, bei 0 % mit „also still“: Anders
  als Stumm zeigt das kein Symbol in der Menüleiste.

### Gemessen

- **Lauter als 100 % gibt es nicht**, weil die Stimme dort schon an der Obergrenze des Limiters
  liegt (Spitzen −1,5 dBFS). An `stimmen/kollege.wav` ergab die Anhebung von 8 auf 15 dB nur
  1,7 dB mehr mittleren Pegel (RMS −16,6 auf −14,9 dBFS), der Rest klingt gepresst. Mehr
  Lautstärke kommt über den Mac.
- **Player unter der Sperre** mit dem System-Python 3.9 von macOS auf einem Mac mini M4 Pro:
  30 s Ton bei 50 % in 0,1 s umgerechnet, jedes Sample gleich der Erwartung.

## [0.35.0] - 2026-12-02: Stumm für eine gewählte Dauer

### Hinzugefügt

- **Mac-App: Menü „Stumm für“** mit 5, 15 und 30 Minuten, 1, 2 und 6 Stunden, direkt unter
  „Stumm“. Eine Wahl schaltet alle Geräte stumm, mit der Frist ab jetzt, auch über ein laufendes
  Stumm hinweg; aufgehoben wird wie bisher mit einem Klick auf „Stumm bis …“. „Stumm“ selbst
  schaltet weiter um und folgt `SPRECHEN_STUMM_DAUER`. Zeigen die Hooks auf einen Klon, der die
  Dauer noch nicht kennt, meldet die App das, statt still nichts zu tun.
- **`taste-stumm DAUER`**, etwa `taste-stumm 30m` oder `taste-stumm bis 17:30`, mit derselben
  Grammatik wie `/sprechen stumm`. Mit Dauer schaltet es immer stumm, nie um, und
  `SPRECHEN_STUMM_DAUER` zählt nicht. Was keine Dauer ist, schaltet nichts und endet mit Exit 2,
  damit ein Tippfehler in einem Kurzbefehl auffällt. Ohne Argument bleibt alles wie bisher.

### Behoben

- **Windows: Modelldateien offline gefunden.** `qwen_gguf.modell_ordner` fragt den Cache von
  Hugging Face mit denselben Mustern, mit denen `modelle.py` lädt. Ohne sie meldete
  huggingface_hub 2.3.0 den Snapshot als unvollständig, weil die Dateiliste des Modell-Repos auch
  `LICENSE` und `NOTICE` nennt.

### Gemessen

- **Ende zu Ende** am 02.12.2026 mit der neu gebauten App auf einem Mac mini M4 Pro und einem
  MacBook Pro M1 mit App 0.29.0 in der Gerätewahl: „Stumm für 5 Minuten“ mit Häkchen und Frist,
  von selbst laut nach Ablauf; eine Dauer über ein Stumm ohne Frist; „15 Minuten“ kam auf beiden
  Geräten mit derselben Frist an. Gegen einen Kern v0.34.0 meldete die App, dass er keine Dauer
  kennt, und die laufende Frist blieb.

## [0.34.0] - 2026-12-02: Stumm mit Frist

### Hinzugefügt

- **Stumm mit Frist.** Hinter `/sprechen stumm` darf eine Dauer oder Uhrzeit stehen: `30m`,
  `2 stunden`, `1h30`, `eine halbe stunde`, `bis 17`, `bis 17:30`, `bis morgen 7`. Eine Zahl
  ohne Einheit sind Minuten, eine Dauer liegt zwischen einer Minute und 24 Stunden, eine Uhrzeit,
  die heute schon erreicht ist, gilt morgen. Die Meldung nennt das Ende („stumm hier und auf
  macbook bis 17:30“). Was der Hook nicht versteht, schaltet trotzdem stumm, ohne Frist, und die
  Meldung sagt es. Die Frist steht als zweite Zeile in der Datei `stumm`; Player, Dienst, Hooks
  und App werten sie selbst aus, und wer auf dem Gerät spielen soll, räumt eine abgelaufene
  Datei weg. Einen Prozess, der zur Frist löscht, gibt es nicht.
- **`SPRECHEN_STUMM_DAUER`**: Frist für ein `stumm` ohne Dauer, auch für das Menü der App und
  `taste-stumm`. Gilt nur aus der Einstellungsdatei, weil die App `taste-stumm` ohne die Umgebung
  von Claude Code aufruft. Standard leer, also ohne Frist wie bisher. `einstellen` lehnt einen
  Wert ab, der keine Dauer ist, `pruefen` meldet ihn.
- **Mac-App:** Der Menüeintrag heißt bei Stumm mit Frist etwa „Stumm bis 17:30“. Zur Frist und
  nach dem Aufwachen liest die App den Stummschalter einmal neu; eine abgelaufene Frist gilt als
  laut.
- **`pruefen`** zeigt im Bereich `Stumm` das Ende der Frist und eine abgelaufene Datei, die noch
  liegt.

### Geändert

- **Die Datei `stumm` wird ersetzt statt überschrieben**, hier wie auf den anderen Geräten, damit
  ein Leser nie eine halbe Datei sieht und die App auch eine zweite Frist bemerkt.
- **Ein Gerät mit älterem Stand** liest nur, ob die Datei da ist. Es bleibt nach der Frist stumm,
  bis ein Rechner mit diesem Stand dort spielt und dabei aufräumt oder `/sprechen laut` es
  erreicht. Hooks vor dieser Version lesen `/sprechen stumm 30m` als `stumm` ohne Frist.

### Gemessen

- **Ende zu Ende** am 02.12.2026 mit der neu gebauten App auf einem Mac mini M4 Pro und einem
  MacBook Pro M1 mit App 0.29.0 in der Gerätewahl: Menüeintrag mit Frist, auch nach einer zweiten
  Frist; Symbol ohne Schrägstrich zur Frist; ein zweites `stumm` ohne Frist hält über die alte
  hinaus; auf dem MacBook räumte der Player die abgelaufene Datei weg. Die Befehle für die
  anderen Geräte liefen dort unter zsh als Login-Shell.

## [0.33.0] - 2026-12-02: Abbrüche ansagen, Rückfragen zuerst

### Hinzugefügt

- **`$sprechen` für die Codex CLI.** Der Prompt-Hook erkennt neben `/sprechen` auch `$sprechen`
  mit denselben Argumenten. Codex lehnt `/sprechen` als unbekannten Befehl ab, bevor ein Hook
  die Eingabe sieht; `$sprechen` reicht es unverändert weiter. Mit Codex 0.172.0 und 0.173.0
  sprachen die Hooks für Start, Eingabe und Ende, „Psst“ brach die Ausgabe ab, und
  `$sprechen aus` schaltete ab. Eingerichtet wird in Codex von Hand, siehe „In Codex“ in
  `integrationen/claude-code/README.md`.
- **Abbruch durch Fehler ansagen.** Endet ein Zug mit einem Fehler der API, läuft statt Stop der
  Hook StopFailure, und bisher blieb es still. Der Unterbefehl `abbruch` sagt einen festen Satz
  nach dem Fehler und nennt, was zu tun ist; beim Abo-Limit auch die Uhrzeit: „Das
  Fünf-Stunden-Limit ist erreicht. Es geht um dreiundzwanzig Uhr vierzig weiter.“ Den Fehlertext
  selbst spricht er nie. Ein Limit oder ein Fehler des Kontos klingt einmal in zehn Minuten für
  alle Sitzungen, die übrigen einmal je Sitzung; jeder Abbruch schreibt eine Zeile in
  `wiedergabe.log`.
- **Rückfragen und Freigaben zuerst.** `sprechen.sh --vorrang` stellt einen Auftrag vor die
  wartenden anderer Quellen und nimmt die wartenden seiner Quelle mit. Spricht der Dienst gerade
  eine Antwort einer anderen Sitzung, hält sie nach dem laufenden Satz an; was schon gerechnet,
  aber noch nicht zu hören war, nimmt er aus dem Puffer zurück und spielt es danach, ohne neu zu
  rechnen. `frage`, `freigabe` und `notification` mit festem Satz geben die Option mit. Gilt nur,
  wo der Dienst selbst spielt, nicht im Fernbetrieb, auf einem anderen Gerät der Gerätewahl und
  unter Windows.

### Geändert

- **`eintragen` trägt StopFailure immer ein**, mit dem Präfix des Stop-Hooks (etwa
  `SPRECHEN_ENTFERNT`). Eine bestehende Einrichtung braucht einmal `eintragen`; bis dahin meldet
  `pruefen` einen Hinweis.
- **Welche Sprechmarke zählt.** Nur eine Marke außerhalb eines Codeblocks, die eine Zeile beginnt
  oder die Antwort beendet; eine Marke in Backticks, in einem Zitat oder mitten im Text ist ein
  Beispiel und klingt nicht. Eine Erwähnung ohne `-->` verschluckt nicht mehr den Text bis zur
  echten Marke. Steht die Marke nur als Beispiel da, heißt die Zeile in `wiedergabe.log`
  „Sprechmarke nur als Beispiel“ statt „Antwort ohne Sprechmarke“. `sprechen.md` verlangt die
  Marke „allein auf der letzten Zeile“.
- **CI:** Der Job `hoerfassung` lässt drei übersprungene Tests zu statt zwei; der neue Test gegen
  den Player von mlx-audio überspringt sich dort wie der bestehende.

### Gemessen

- **Sprechmarken** am 02.12.2026 an rund 1 000 Antworten mit Marke aus einem Monat: Keine echte
  Marke stand anders als die neue Regel verlangt, vier Beispiele hätten bisher geklungen.
- **StopFailure** mit Claude Code 2.1.334 gegen einen nachgebauten Server der API: Im Modus des
  Agent SDK kommt StopFailure statt Stop, Notification kommt nicht; 429 ergibt `rate_limit`, 529
  `server_error`, 400 `unknown`. Mit `claude -p` beendet Claude Code den Hook, bevor Python
  startet (anthropics/claude-code#101420).
- **Vorrang** mit zwei Testquellen: Mac mini (M4 Pro) Rückfrage nach 4,4 bis 4,6 s, auch als die
  lange Antwort schon ganz gerechnet war; MacBook Pro M1 nach 11 s statt rund 60 s. Der M4 Pro
  rechnet eine Antwort in 0,43 ihrer Spieldauer (Median über 857 Aufträge), deshalb liegt sie oft
  schon ganz im Puffer des Players.

## [0.32.0] - 2026-12-02: Rückfragen und Freigaben sofort ansagen

### Hinzugefügt

- **Rückfragen sofort, mit Frage und Optionen.** Der Unterbefehl `frage` am PreToolUse-Hook
  (Matcher `AskUserQuestion|ExitPlanMode`) sagt eine Rückfrage an, sobald sie erscheint: „Claude
  fragt: Welche Farbe? Erstens: Rot, empfohlen. Zweitens: Blau.“ Die Nummern passen zu den
  Zifferntasten von Claude Code. Bei mehr als vier Optionen nennt er nur die Frage, bei weiteren
  Fragen ihre Anzahl, beim Plan „Claude möchte den Plan freigeben lassen.“ Bisher kam nach rund
  sechs Sekunden nur „Claude hat eine Frage an dich.“
- **Freigaben sofort, mit Zweck.** Der Unterbefehl `freigabe` am PermissionRequest-Hook sagt etwa
  „Claude wartet auf deine Freigabe für einen Befehl: Tests starten.“, mit der Beschreibung, die
  Claude dem Aufruf mitgibt. Den Befehl, einen Pfad oder eine Adresse spricht er nie.
- **Filter für Zugangsdaten.** Sieht eine Sprechmarke oder der Text einer Ansage nach
  Zugangsdaten aus (Schlüssel wie `sk-…` oder `ghp_…`, `Bearer` mit Wert, ein privater
  Schlüssel, `Passwort:` mit einem Wert samt Ziffer, lange Hex- oder Base64-Ketten), spricht der
  Hook den festen Satz statt des Textes. Eine solche Marke kommt nicht in den Verlauf, in
  `wiedergabe.log` steht eine Zeile dazu.

### Geändert

- **`eintragen --ansage-warten` trägt drei Hooks ein:** Notification wie bisher, dazu PreToolUse
  und PermissionRequest. Alle drei stimmen sich ab: `freigabe` lässt Rückfrage und Plan aus, und
  Notification schweigt bis zu zwei Minuten nach einer Ansage von `frage` oder `freigabe`. Wer
  bisher nur Notification eingetragen hat, bekommt von `pruefen` einen Hinweis; `eintragen
  --ansage-warten` ergänzt die beiden. Die Mac-App nennt den Schalter „Ansage, wenn Claude fragt
  oder auf eine Freigabe wartet“.
- **Die Sprechmarke vor einer Rückfrage wiederholt die Frage nicht mehr** (`sprechen.md`): Der
  Hook sagt Frage und Optionen selbst an, die Marke sagt, was davor zu wissen ist.

### Gemessen

- Am 02.12.2026 in T3 Code (Agent SDK) und im Terminal, mit einem Hook, der nur protokollierte:
  Bei einer Rückfrage kommt PreToolUse sofort, PermissionRequest für dieselbe Rückfrage 60 bis
  130 ms danach, Notification nach rund sechs Sekunden. PermissionRequest kommt nur, wenn ein
  Dialog erscheint; im Modus `auto` blieben sechs Befehle ohne Dialog ohne Aufruf. Eine
  unbeantwortete Rückfrage lief nach über zwei Minuten nicht von selbst weiter. Den Text vor dem
  Aufruf schreibt Claude Code verzögert ins Transkript; `frage` und `freigabe` warten deshalb bis
  zu drei Sekunden auf den Aufruf dort, bevor sie die Marke davor lesen.

## [0.31.0] - 2026-12-02: App-Icon mit Orgelpfeifen

### Hinzugefügt

- **App-Icon für die Mac-App.** Vier Orgelpfeifen aus Zinn auf Nachtblau, in der Form des
  Symbols der Menüleiste. Bisher zeigten Über-Fenster, Finder und DMG den Platzhalter von macOS.
  Die Quelle ist `app/icon.svg`; `app/icon.sh` erzeugt daraus die eingecheckte `app/icon.icns`,
  der Bau braucht dafür nichts Zusätzliches.

### Behoben

- **`nochmal N` im Fernbetrieb legte auf dem rechnenden Mac einen neuen Eintrag im Verlauf an.**
  Die Wiederholung kam über ssh mit der Quelle `verlauf` an, und der Mac schrieb sie wie eine
  neue Antwort in seinen Verlauf, ohne Projekt. Aufträge mit dieser Quelle kommen dort jetzt
  nicht mehr in den Verlauf; das Gerät, das spielt, braucht dafür kein Update.

## [0.30.0] - 2026-12-01: Verlauf der gesprochenen Antworten

### Hinzugefügt

- **Verlauf der gesprochenen Antworten.** Stop- und Notification-Hook schreiben den Text jeder
  Sprechmarke nach `~/.cache/stimmwerk/verlauf/`, bevor ein Gerät gewählt wird. Darin steht auch,
  was nicht klang, weil das Gerät stumm war, keines in Benutzung war oder die Antwort auf einem
  anderen Gerät lief; solche Einträge tragen den Vermerk „nicht gespielt“. Feste Sätze wie „Claude
  wartet auf deine Freigabe.“ und der Ersatzsatz ohne Marke kommen nicht hinein. Eine Datei je
  Antwort mit Rechten 600, der Ordner mit 700; was älter als sieben Tage ist, löscht das nächste
  Schreiben.
- **`claude_sprechen.py verlauf`** listet die Einträge, neueste zuerst; mit `--json` und
  `--anzahl N` als eine JSON-Zeile mit `ok`, `eintraege` und `weitere`, mit `--loeschen` löscht es
  den Verlauf. Ein nicht lesbarer Verlauf endet mit Exit 1 und `ok: false`, ein fehlender ist
  leer.
- **`nochmal N` und `nochmal --kennung ID`** vertonen einen Eintrag neu: mit der Stimme des
  Eintrags, Tempo und Lautstärke wie eingestellt, ohne Ansage, über die Gerätewahl wie eine
  Antwort. Die Wiederholung ist inhaltlich gleich, aber nicht wortgleich betont; eine
  abgebrochene Antwort kommt so ganz. `nochmal` ohne Argument spielt weiter den Ton der letzten
  Ausgabe dieses Geräts.
- **Antworten anderer Geräte im Verlauf des Rechners.** Rechnet ein Mac im Fernbetrieb für ein
  anderes Gerät, schreibt der Aufruf von `sprechen.sh --liefern` über ssh mit `--quelle` den Text
  in den Verlauf dieses Macs, das Projekt aus der Ansage „Aus …“. Das andere Gerät braucht dafür
  kein Update.
- **Menü „Verlauf“ in der Mac-App** mit den letzten 25 Einträgen: Uhrzeit, Projekt in Fettdruck
  und Textanfang, „(nicht gespielt)“ kursiv, der ganze Text im Tooltip. Ein Klick vertont neu,
  „Verlauf löschen …“ fragt vorher nach. Die Liste steht beim Öffnen sofort da und wird nur neu
  aufgebaut, wenn sich etwas änderte; ist der Verlauf nicht lesbar, sagt das Menü es, statt eine
  leere Liste zu zeigen.

### Geändert

- **Das Menü der Mac-App ist neu gegliedert.** Stimme und Tempo zeigen ihren Wert im Titel
  („Stimme: kollegin“, „Tempo: 1,00“), ein Trenner steht zwischen Wiedergabe und Klang, und jeder
  Eintrag trägt ein SF Symbol. „Dienst beenden“ und „Protokoll öffnen“ erscheinen nur, wenn das
  Menü mit gedrückter Wahltaste aufgeht. Die Statuszeile zeigt nur den Zustand; Version und Kern
  stehen im Tooltip und unter „Über Stimmwerk“.

## [0.29.0] - 2026-12-01: Windows rechnet selbst, über Vulkan

### Hinzugefügt

- **Windows 11 rechnet selbst (experimentell),** mit jeder Grafikkarte, die Vulkan kann. Talker
  und Predictor von Qwen3-TTS laufen über llama.cpp auf der Karte, der Decoder über ONNX Runtime
  auf der CPU in einem eigenen Prozess (`werkzeuge/qwen_gguf.py`). Der Code dafür ist aus
  Qwen3-TTS-GGUF übernommen und angepasst (`werkzeuge/qwen3_tts_gguf/`, MIT): Fehler des
  Decoder-Prozesses werfen, statt Sätze still auszulassen, der Prozess endet mit dem Dienst, und
  ein Stopp bricht schon den laufenden Satz ab.
- **`einrichten.sh` unter Windows** (Git Bash): installiert `requirements-windows.txt`, holt
  llama.cpp b10621 und prüft dessen SHA-256, prüft die Karte ohne Modell, lädt die Modelldateien
  (rund 3 GB aus `fidpa/stimmwerk-qwen3-tts-1.7b-base-gguf`, Revision gepinnt) und misst zum
  Schluss, wie schnell die Karte spricht. Ohne Vulkan-Karte endet es mit Exit 1 und nennt den
  Fernbetrieb.
- **Sprechdienst unter Windows:** lauscht auf 127.0.0.1 mit Token aus einer Adressdatei statt auf
  einem Unix-Socket und liefert nur (`--liefern`, `--datei`); das Hook-Skript spielt mit ffplay
  wie im Fernbetrieb. `/sprechen datei` rechnet dort ebenfalls lokal. `pruefen` zeigt den
  gemessenen Faktor in der Zeile `Tempo`.
- **`werkzeuge/sperre.py`:** eine Dateisperre für macOS, Linux und Windows (fcntl oder msvcrt),
  genutzt von Dienst und `modelle.py`.
- **Windows-Job in der CI:** 47 Tests (`tests/test_windows.py` neu, dazu Atem und Zeitmarken) und
  ein echter Lauf von `einrichten.sh` ohne Grafikkarte, der mit dem Hinweis auf den Fernbetrieb
  enden muss.

### Geändert

- **`modelle.py` lädt mit Revision.** Jedes Modell trägt eine Revision oder `None`; unter Windows
  ist die Dateiliste fest, weil eine fehlende Tabelle die übrigen still verschöbe.
- **Stücke des Hörbuchs kennen den Rechenweg.** Die Prüfsumme der Stücke enthält unter Windows
  Modell und Revision; auf Mac und Linux bleibt sie gleich, fertige Stücke gelten weiter.
- **Ein Stopp ohne Quelle markiert auch den laufenden Auftrag als abgebrochen.** Auf Mac und Linux
  ändert das nichts Hörbares; unter Windows endet so die Erzeugung mitten im Satz.

### Behoben

- **Ein zweiter Lauf von `einrichten.sh` scheiterte mit neueren uv-Versionen.** Sie ersetzen eine
  vorhandene `.venv` nur noch mit `--clear` und brachen sonst ab; damit ging auch kein Update.
  `einrichten.sh` setzt jetzt `UV_VENV_CLEAR=1`, ältere uv übergehen die Variable.

### Gemessen

Auf einer Intel Arc A310 (4 GB) unter Windows 11, 01.12.2026: 300 Sätze ohne Fehler und ohne
Entgleisung, 0,83 Sekunden Ton je Sekunde Rechenzeit (Satz für Satz 0,58 bis 0,92), erster Ton
eines Satzes im Rechenweg nach rund 2 Sekunden, 1,97 GB Grafikspeicher, 4,3 GB Arbeitsspeicher im
Dienst und 1,5 GB im Decoder-Prozess, beides ohne Anstieg über die 300 Sätze. Zwei Stücke mit
über 400 Zeichen: 0,92. Das reicht für Hörbücher; im Gesprächsmodus entstehen auf dieser Karte
Pausen zwischen den Sätzen. Stärkere Karten sind ungeprüft. Verworfen nach Messung: llama.cpp mit
eingebautem Qwen3-TTS (`llama-server`, `POST /tts`), das auf derselben Karte 0,48 erreichte, weil
es die Referenz bei jedem Satz neu kodiert.

## [0.28.0] - 2026-11-30: Sprechtempo im Menü der Mac-App

### Hinzugefügt

- **Menü „Tempo“ in der Mac-App.** Neun Werte von 0,85 bis 1,25 in Schritten von 0,05, der
  geltende mit Häkchen. Die Wahl schreibt `SPRECHEN_TEMPO` in die Einstellungsdatei, wie
  `einstellen` im Terminal; „1,10 (Standard)“ entfernt die Zeile, damit das Gerät einer
  späteren Änderung des Standards folgt. Ein von Hand gesetzter Wert außerhalb der Liste steht
  als eigener Eintrag darunter, ein ungültiger ohne Häkchen mit Verweis auf „Prüfen“.
- **Feld `gilt` in `einstellen --json`:** der Wert, mit dem der Stop-Hook nach dem Schreiben
  läuft (Einstellungsdatei, darüber `env` aus `settings.json`, darüber das Präfix vor dem
  Stop-Hook), `null`, wenn keines ihn setzt.

### Geändert

- **Die Probe im Menü spricht im eingestellten Tempo** und spielt nach der Wahl eines Tempos
  einmal, damit man es gleich hört. Bisher sprach sie immer mit 1,1. Die Hörprobe der
  Einrichtung bleibt bei 1,1.
- **Das Häkchen bei Stimme und Tempo folgt dem Wert, der gilt.** Überstimmt `env` oder das
  Präfix vor dem Stop-Hook die Wahl, bleibt es auf dem geltenden Wert, und die Meldung nennt die
  Quelle. Bisher sprang das Häkchen bei der Stimme auf die gewählte, auch wenn sie nicht galt.
  Steht der Wert nur vor einem anderen Hook, meldet die App kein Überstimmen mehr.

### Behoben

- **Ein ungültiges Tempo ließ jede Antwort still scheitern.** `SPRECHEN_TEMPO=1,0` mit Komma
  nahm `einstellen` an, und eine leere Zeile `SPRECHEN_TEMPO=` in der Datei wirkte ebenso: Der
  Sprechdienst lehnte danach jeden Auftrag ab. `einstellen` lehnt jetzt jeden Wert außerhalb von
  0.5 bis 2.0 ab, und `pruefen` meldet ein ungültiges Tempo als Fehler im Bereich `Tempo`.

### Gemessen

- **Tempo ohne ffmpeg an den Rändern der Auswahl:** Bei 0,85 und 1,25 klang das Tempo aus WSOLA
  (der Weg der App ohne Homebrew) im Hörvergleich mit ffmpeg atempo gut, je dieselbe Antwort
  der Stimme `kollegin` mit angeglichener Lautheit. Bisher war es nur bei 1,1 angehört.

## [0.27.0] - 2026-11-30: Atem-Absenkung ohne PyTorch, auch in der Mac-App

### Geändert

- **Die Atemerkennung rechnet mit numpy und scipy statt mit PyTorch.** Netz und Merkmale von
  Respiro-en sind nachgebaut, die Gewichte liest ein eingeschränkter Unpickler aus derselben
  Datei, nur nach geprüfter Prüfsumme; ändert sich die Datei auf Hugging Face, lädt
  `atem.py` den geprüften Stand. Damit senkt auch die Mac-App den Atem ab; bisher sprach sie
  mit Atem, weil ihr Bundle kein PyTorch mitbringt.
- **Kleinere Einrichtung.** torch, torchaudio und librosa fallen aus `requirements.txt` und
  `requirements-linux.txt`, scipy kommt dazu. Die `.venv` belegt auf dem Mac rund 0,5 statt
  1,3 GB, unter Linux 3,4 statt 4,5 GB; den CPU-Index von PyTorch braucht `einrichten.sh` nicht
  mehr. Eine vorhandene `.venv` läuft weiter; wer den Platz zurückhaben will, löscht sie und
  ruft `./einrichten.sh` erneut auf.
- **Der Sprechdienst lädt die Gewichte der Atemerkennung beim Start** und meldet erst danach
  `"atem": "an"`. Fehlen sie, etwa beim ersten Start ohne Netz, spricht er mit Atem und meldet
  `"fehler"`. In der Mac-App lädt der erste Start nach dem Update dafür einmal 34 MB.
- **`modelle.py` führt Respiro-en immer mit**, auch in der App.

### Hinzugefügt

- **Feld `atemzuege` im Ergebnis eines Auftrags** (`--warten`, `letzter_auftrag` im Status, Protokoll):
  die Zahl der abgesenkten Atemzüge, `null`, wenn nicht abgesenkt wurde.
- **Tests der Atemerkennung** (`tests/test_atem.py`): Unpickler mit geteiltem Speicher und
  fremden Inhalten, Merkmale und Netz gegen Werte aus dem Nachbau mit PyTorch und librosa
  (`tests/erwartet/atem_referenz.json`, erzeugt mit `tests/atem_referenz.py`), Tiefpass,
  kurze Eingaben, Absenkung.

### Behoben

- **Eingaben unter 30 ms** (480 Samples bei 16 kHz) brachen die Erkennung mit einem Fehler ab
  und schalteten die Absenkung im Dienst bis zum Neustart aus. Sie ergeben jetzt keine Treffer.

### Gemessen

- **Gleiche Erkennung wie mit PyTorch** auf einem Mac mini M4 Pro: in 25 Dateien (sechs
  Stimmen, elf Antworten des Dienstes, eine Datei mit 145 Sekunden, eine Stereo-MP3 mit
  44,1 kHz, Stille und sehr kurze Eingaben) dieselben Atemzüge, Grenzen höchstens 10 ms
  auseinander. Je Antwort von 8 bis 19 Sekunden braucht die Erkennung 0,05 bis 0,14 Sekunden,
  im Median so lange wie mit PyTorch. Das Resampling auf 16 kHz nimmt einen Filter nach den
  Kenndaten von soxr_hq; der Standardfilter von scipy fand in einer Antwort einen Atemzug mehr.
- **Blinder Hörvergleich** von zehn Antworten der Stimme `kollege`, je mit und ohne Absenkung
  aus derselben Aufnahme: Die abgesenkte Fassung klang nie schlechter und mehrmals besser, am
  deutlichsten bei einer Antwort mit vier Atemzügen.
- **Unter Linux** (Ubuntu, RTX 2000 Ada) findet die Erkennung auf den Stimmen dieselben
  Atemzüge wie auf dem Mac; `einrichten.sh` lief in 34 Sekunden.

## [0.26.0] - 2026-11-30: Stimme kollegin für den Gesprächsmodus

### Hinzugefügt

- **Stimme `kollegin`.** Das Gegenstück zu `kollege` mit einer Frauenstimme: derselbe sachliche
  Gesprächston, derselbe Referenztext. Im Gesprächsmodus wählbar mit `SPRECHEN_STIMME=kollegin`,
  je Projekt über `SPRECHEN_STIMMEN` oder im Menü der Mac-App; Standard bleibt `kollege`.
  Ausgewählt aus neun Läufen mit drei Beschreibungen. Die Beschreibung im README unter „Eigene
  Stimme“ steht auf Englisch, weil das Modell bei den beiden deutschen in vier von sechs Läufen
  eine Männerstimme lieferte, bei der englischen in keinem von drei.
- **Test für alle Stimmen.** Jede Aufnahme in `stimmen/` braucht ihren Text, mono 24 kHz und
  10 bis 20 Sekunden, und steht im README unter „Eigene Stimme“, in `THIRD_PARTY_LICENSES.md`
  und in der Liste der Stimmen im README des Gesprächsmodus.

### Gemessen

- **`kollegin` gegen `kollege`** auf einem Mac mini M4 Pro. Grundton 187 statt 110 Hz,
  Tonhöhenumfang über den Referenztext 10,7 statt 10,9 Halbtöne (`librosa.pyin`). Die Aufnahme
  ist um 2,9 dB abgesenkt, damit sie wie `kollege.wav` bei −23,1 LUFS liegt; mit Tempo 1.1 und
  8 dB Anhebung lagen zwei Antworten bei −16,6 und −15,9 LUFS, mit `kollege` bei −16,8 und
  −17,1. Die Atem-Absenkung fand in denselben 14 Sätzen 20 Atemzüge, bei `kollege` 16; keiner
  der abgesenkten Abschnitte enthielt Sprache.

## [0.25.0] - 2026-11-30: Gesprächsmodus unter Windows

### Hinzugefügt

- **Gesprächsmodus unter Windows im Fernbetrieb.** Das Hook-Skript läuft mit Python von
  python.org in Git Bash; ein Mac oder ein Linux-Rechner mit NVIDIA-Karte rechnet über ssh, und
  `ffplay` spielt. Einrichtung, Stoppwort, Stummschalter, `taste-stopp`, `/sprechen datei` und
  `hier` in `SPRECHEN_GERAETE` (Leerlauf über GetLastInputInfo) gehen; „Nochmal“ nicht.
  Einrichtung im Abschnitt „Unter Windows“ in `integrationen/claude-code/README.md`. Das ssh
  von Windows (OpenSSH 9.5) bekommt Named Pipes statt anonymer Pipes, an denen es nicht endet.
  Geprüft auf Windows 11 mit Python 3.12.10 und FFmpeg 9.0.2, gerechnet auf einem Mac mini M4
  Pro, Ton über Remotedesktop.

### Geändert

- **Unter Windows ist `/sprechen` eine Kopie** statt eines Links, weil ein Symlink dort
  Administratorrechte oder den Entwicklermodus braucht. `eintragen` erneuert eine ältere Kopie,
  `austragen` entfernt sie, `pruefen` meldet sie.
- **Hook-Einträge mit `python.exe`** und Windows-Pfaden mit `/` erkennt die Einrichtung als
  eigene.
- **`sprechen.sh --datei` ohne `.venv`** startet das Hook-Skript in Git Bash mit `py -3`, weil
  `python3` dort meist nur der Platzhalter des Microsoft Store ist.
- **`pruefen` liest die Antworten über ssh als UTF-8**, auch wo die Vorgabe des Systems eine
  andere Kodierung ist.

### Behoben

- **Das Hook-Skript brach unter Windows schon beim Start ab** (`import fcntl`), obwohl das
  README den Fernbetrieb für Windows nannte.
- **`/sprechen datei` findet das Repo auch über eine Kopie des Commands:** `sprechen.md` nennt
  als zweiten Weg den Pfad im Stop-Hook, weil `readlink -f` bei einer Kopie nur die Kopie liefert.

## [0.24.0] - 2026-11-30: Linux mit NVIDIA-Karte rechnet selbst

### Hinzugefügt

- **Linux x86_64 mit NVIDIA-Karte.** Derselbe Rechenweg wie auf dem Mac (mlx-audio), nur rechnet
  MLX über CUDA statt Metal. Gesprächsmodus, Sprechdienst, `--liefern`, `--datei` und Hörbücher
  laufen dort, ohne dass ein Mac rechnet. Voraussetzungen: Treiber ab 580, Karte ab RTX 20xx,
  glibc ab 2.35 (Ubuntu 22.04, Debian 12, Fedora 36 oder neuer), rund 7 GB freier
  Grafikspeicher. Geprüft auf Ubuntu 24.04; die eigene Wiedergabe über Lautsprecher an einem
  Linux-Desktop und WSL sind ungeprüft.
- **`requirements-linux.txt`** mit denselben Versionen wie `requirements.txt`, nur `mlx[cuda13]`
  und torch ohne CUDA (der Atem rechnet auf der CPU, torch mit CUDA brächte einen zweiten Satz
  CUDA-Bibliotheken). `einrichten.sh` holt torch dafür aus dem CPU-Index von PyTorch.
- **`einrichten.sh` unter Linux** prüft vorher glibc, Karte, Treiber, Rechenfähigkeit und
  PortAudio und nennt je einen Satz mit der Zahl; ohne Karte verweist es auf den Fernbetrieb.
  Die Probe am Ende rechnet einmal wirklich auf der Karte.
- **Gegenrichtung des Fernbetriebs.** `SPRECHEN_ENTFERNT` darf auf einen Linux-Rechner mit Karte
  zeigen, etwa damit ein Server ohne Lautsprecher rechnet und ein Mac oder Notebook spielt.
- **`SPRECHEN_AUSGABE`** wählt das Ausgabegerät des Sprechdienstes (Name oder Nummer aus
  sounddevice); unter Linux nimmt PortAudio sonst gern ein HDMI-Gerät.
- **Tests für Linux** (`tests/test_linux.py`): `einrichten.sh` mit Attrappen für Karte, Treiber,
  glibc und PortAudio, die Pfade von Dienst und Hook-Skript auf beiden Systemen, die Wahl des
  Ausgabegeräts. Der Job `hoerfassung` scheitert jetzt, wenn sich mehr als die zwei bekannten
  Tests überspringen.

### Geändert

- **Pfade unter Linux:** Socket, Sperre, Zustandsdatei und Ablage unter `~/.cache/stimmwerk/`,
  das Protokoll unter `~/.local/state/stimmwerk/`. Nicht unter `XDG_RUNTIME_DIR`, weil die
  Variable über ssh oft fehlt und die Sperre am Socketpfad hängt; sonst liefen zwei Dienste mit
  je mehreren GB auf der Karte. Auf dem Mac bleibt alles, wie es war.
- **Unter Linux dekodiert mlx-audio jedes Stück in Teilen** und leert danach den Speicher. Am
  Stück lief `vorlesen.sh` auf einer Karte mit 16 GB nach 30 bis 100 Stücken in „out of memory“,
  obwohl nur ein Prozess rechnete. Der Mac dekodiert weiter am Stück.
- **Unter Linux hält MLX seine übersetzten Kernel** in `~/.cache/stimmwerk/mlx-ptx`. Ohne festen
  Ordner dauerte der erste Satz nach jedem Neustart 83 s statt 7 s.
- **Meldungen nennen den rechnenden Rechner statt „den Mac“:** „Kein Rechner zum Rechnen“,
  „Kein Ton von <ziel>“, „<ziel> lieferte nach <n> s keinen vollständigen Ton“.
- **`einrichten.sh`** entfernt eine angefangene `.venv`, wenn die Einrichtung scheitert (sonst
  hielten `sprechen.sh` und das Hook-Skript sie für gültig), und endet bei falschem Aufruf mit 2.
  Hinweise zur Installation nennen `apt` und `dnf`, auch in `vorlesen.sh` und `pdf_zu_text.py`.
- **`lint.yml`** prüft die Pins beider Paketlisten und dass sie dieselben Versionen nennen.
- **„Veröffentlichen“ in `release.yml`** wertet HTTP 403 und 429 ohne Token als Rate-Limit der
  Runner und prüft dann mit Token, dass die Release kein Entwurf mehr ist (bei v0.23.0 brach der
  Job daran ab, obwohl die Release öffentlich war).

### Gemessen

- **RTX 2000 Ada (16 GB, Ubuntu 24.04) gegen Mac mini M4 Pro**, dasselbe Skript Satz für Satz
  wie der Dienst, Stimme `marketing`, 21 Sätze: 1.7B 8-bit 2,28 s Ton je Rechensekunde (Mac
  2,44), 0.6B 2,84 (Mac 3,18). 300 Sätze am Stück ohne Fehler, je 50 Sätze 2,18 bis 2,34. Ein
  Hörbuch aus dem README dieses Repos (182 Stücke, 41 Minuten Ton) in 990 s, höchstens 7,2 GB
  auf der Karte. Der Dienst hält in Ruhe 3,5 GB; der erste Ton kam beim zweiten Auftrag nach
  1,4 s. Zum Vergleich mit PyTorch: `qwen-tts` 0.1.1 schaffte auf derselben Karte 0,33,
  `faster-qwen3-tts` 0.5.4 1,82; auf der CPU 0,05.

## [0.23.0] - 2026-11-30: Stimme kollege für den Gesprächsmodus

### Hinzugefügt

- **Stimme `kollege`.** Ein sachlicher, gleichmäßiger Gesprächston wie ein Kollege, der vom
  Nebentisch kurz den Stand berichtet. Ihr Referenztext klingt wie eine Antwort in Claude Code,
  mit Fachwörtern wie Hook, Release und Commit und einer Frage am Ende, weil die nachgebildete
  Stimme die Satzmelodie der Aufnahme übernimmt. Ausgewählt aus sechs Läufen mit drei
  Beschreibungen; die Beschreibung steht im README unter „Eigene Stimme“.
- **Test der Vorgaben.** Er prüft, dass die Standardstimme des Hooks als `.wav` und `.txt` in
  `stimmen/` liegt und dass `Kennung.swift` dieselbe Stimme, dasselbe Tempo und dieselbe
  Anhebung nennt. `app/bauen.sh` übernimmt nur Dateien aus `git ls-files`; fehlte die Aufnahme
  im Commit, bliebe in der App jede Antwort stumm.

### Geändert

- **Standardstimme im Gesprächsmodus und in der Mac-App ist `kollege`** statt `marketing`. Der
  Name `marketing` passte nicht zu einer Stimme, die jede Antwort vorliest. Wer den bisherigen
  Klang behalten will, setzt `SPRECHEN_STIMME=marketing`. `marketing` bleibt für Erklär- und
  Produktvideos im Repo. Auch der Datei-Modus von `/sprechen` nutzt jetzt `kollege`.

### Gemessen

- **`kollege` gegen `marketing`** auf einem Mac mini M4 Pro, Tempo 1.1, Anhebung 8 dB, dieselbe
  Antwort von 33 Wörtern: 11,1 s statt 13,4 s, −17,5 statt −16,4 LUFS. Tonhöhenumfang über den
  Text in `stimmen/kollege.txt`: 11,1 statt 15,7 Halbtöne (5. bis 95. Perzentil der
  Grundfrequenz, `librosa.pyin`).

## [0.22.1] - 2026-11-29: Schutz auch für ältere Hooks

### Geändert

- **`eintragen` schützt ältere eigene Einträge.** Hooks dieses Skripts, die ohne den Schutz
  `[ -x PYTHON ] && [ -f SKRIPT ] || exit 0;` eingetragen sind (von Hand oder vor v0.21.0), bekommen
  ihn vorn dazu; ein älterer Schutz, der nur das Python prüft, wird ersetzt. Python und Skript
  übernimmt er so, wie der Befehl sie schreibt, damit `~` und `$HOME` aufgelöst werden; der Rest
  des Befehls bleibt unverändert. Fehlt später das Skript, etwa nach dem Verschieben des Klons,
  endet der Hook still, statt jede Eingabe in Claude Code zu blockieren.

### Behoben

- **Prüfung der Secrets für die Mac-App.** Der erste Schritt von `app.yml` prüft jetzt auch die
  Form der Issuer-ID (UUID) und der Schlüssel-ID der App-Store-Connect-API. Ein falscher Wert fiel
  sonst erst nach dem Bau bei der Notarisierung auf.
- **Installation aus dem Tap in der Release-Kette.** `brew audit --online` lief auf dem Runner ohne
  Token ins Rate-Limit der GitHub-API und machte den letzten Job von v0.22.0 rot; der Job setzt
  jetzt `HOMEBREW_GITHUB_API_TOKEN`.

## [0.22.0] - 2026-11-29: Mac-App für die Menüleiste

### Hinzugefügt

- **Mac-App für den Gesprächsmodus.** Stimmwerk.app bringt ein eigenes Python mit, braucht
  weder Homebrew noch ffmpeg und liegt als signiertes, notarisiertes DMG an der Release und als
  Cask im Tap `fidpa/stimmwerk` (`brew trust --tap fidpa/stimmwerk`, dann
  `brew install --cask stimmwerk`). Ein Fenster führt durch die Einrichtung: Mac prüfen, Modelle
  laden (rund 3 GB, mit Fortschritt), Hörprobe mit Wahl der Stimme, Gesprächsmodus nach einer
  Rückfrage eintragen. Das Menü hat Stumm, Stopp, Nochmal, Stimme, Probe, Prüfen, Entfernen,
  Dienst beenden, Start bei der Anmeldung und eine Suche nach Updates auf Klick. Das Symbol, vier
  Orgelpfeifen, zeigt den Zustand des Dienstes. Zeigen die Hooks auf einen Klon, benutzt die App
  dessen Kern. Aus dem DMG oder einem Übergangsordner von macOS richtet sie nichts ein. Nur Apple
  Silicon, ab macOS 15; geprüft in virtuellen Maschinen mit macOS 15.8 und 26.7, auf einem M1
  noch ungeprüft.
- **Tempo ohne ffmpeg.** Fehlt ffmpeg, rechnet der Sprechdienst das Tempo selbst (WSOLA in numpy,
  die Tonhöhe bleibt). In einem blinden Hörvergleich bei Tempo 1,1 klang es in drei von drei
  Paaren wie ffmpeg atempo.
- **Zustandsdatei des Dienstes.** Neben dem Socket liegt `sprechdienst.zustand` mit Zustand
  (lädt, bereit, spricht, Fehler) und Prozess, ersetzt bei jedem Wechsel; die App beobachtet sie.
- **Zeitmarken für Hörbücher.** `./vorlesen.sh -z text.json text.txt` schreibt neben der MP3 je
  Stück Text, Beginn und Ende in Sekunden, dazu Stimme, Tempo, Dauer und eine Prüfsumme des Texts
  (`werkzeuge/zeiten.py`).
- **`pruefen` meldet voicemill daneben.** Sind die Hooks von Stimmwerk und voicemill zugleich
  eingetragen, spräche jede Antwort zweimal; das ist jetzt ein Fehler.
- **`SPRECHEN_VORSTART=0`** schaltet den Vorstart des Dienstes aus Prompt- und SessionStart-Hook
  ab.

### Geändert

- **Release als Kette.** Der Tag legt die Release als Entwurf an, `app.yml` baut, signiert und
  notarisiert das DMG und hängt es an, erst dann wird veröffentlicht; danach setzt die CI Version
  und Prüfsumme im Tap und installiert die App von dort. Eine Release wird so erst nach dem DMG
  öffentlich. Bei Pull Requests baut `app.yml` ohne Signatur.
- **Atem nach einem Ladefehler „ungeprüft“** statt „fehlt“: Lädt schon das Modell nicht, hat der
  Dienst `atem.py` nie versucht.
- **`modelle.py`:** Die Meldung nach einem Abbruch sagt, dass fertige Dateien übernommen werden;
  `/dev/null` für die Fortschrittsleisten wird nach dem Download geschlossen.

### Behoben

- **Tests starteten echte Dienste.** Seit v0.21.0 lösten die Tests des Hook-Skripts auf einem
  Mac mit `.venv` den Vorstart aus und starteten den Dienst samt Modell mit dem Temp-HOME des
  Tests. Die Tests schalten den Vorstart jetzt ab.
- **Leeres `SPRECHDIENST_SOCKET`** gilt im Dienst wie im Hook-Skript als Vorgabe, nicht als Pfad.

## [0.21.0] - 2026-11-29: Gesprächsmodus mit einem Befehl einrichten

### Hinzugefügt

- **Hooks eintragen und austragen mit einem Befehl.** `claude_sprechen.py eintragen` zeigt, was
  in `~/.claude/settings.json` dazukäme und wohin `sprechen.md` verlinkt würde, und nennt einen
  Prüfwert; geschrieben wird erst mit `--anwenden <Prüfwert>`, und nur, wenn Datei, Link und
  Optionen noch so sind wie beim Zeigen. `--immer-an` und `--ansage-warten` nehmen den
  SessionStart- und den Notification-Hook dazu. Andere Hooks und Felder bleiben, vorher entsteht
  eine Sicherung mit Rechten 600 (die letzten fünf bleiben), und eine `settings.json` als Symlink
  bleibt ein Symlink. Einträge einer anderen Installation meldet der Befehl als Konflikt;
  `--umstellen` ersetzt darin nur Python und Skript, ein Präfix, `env` oder `cd x &&` davor
  bleiben. Doppelte Einträge werden zu einem. `austragen` nimmt die Einträge und den Link dieser
  Installation wieder heraus; einen Befehl, der außer dem Hook-Skript noch etwas aufruft, fasst
  keiner der beiden Befehle an. Mit `--json` antworten beide als JSON für die Mac-App.
- **Schutz vor toten Hooks.** Jeder eingetragene Befehl beginnt mit
  `[ -x PYTHON ] && [ -f SKRIPT ] || exit 0;`. Fehlt eines von beiden, etwa nach dem Löschen der
  App oder dem Verschieben des Klons, endet der Hook still, statt jede Eingabe in Claude Code zu
  blockieren.
- **Einstellungen mit einem Befehl.** `claude_sprechen.py einstellen NAME=WERT` setzt eine Zeile
  in `~/.config/stimmwerk/sprechen.conf`, lässt Kommentare und andere Zeilen stehen und meldet,
  wenn `settings.json` den Wert überstimmt; `NAME=` entfernt die Zeile.
- **`pruefen --json`** gibt die Prüfung als eine JSON-Zeile aus, mit dem Skript, auf das die
  Hooks zeigen (`hooks_kern`). `pruefen` meldet jetzt Hooks auf ein Python oder Skript, das es
  nicht gibt, mehrere Installationen und doppelte Einträge.
- **Modelle vorab laden.** `werkzeuge/modelle.py pruefen` sagt ohne Netz, ob die Modelle
  vollständig im Cache liegen; `laden` holt, was fehlt, mit Fortschritt (als JSON-Zeilen mit
  `--json`), prüft vorher den freien Platz und nennt ohne Verbindung einen Satz statt eines
  Tracebacks. Angefangene Dateien eines abgebrochenen Laufs räumt es weg, die eines laufenden
  Downloads nicht.
- **Vorstart des Dienstes.** `sprechen.sh --vorstart` startet den Dienst und kehrt sofort
  zurück. SessionStart- und Prompt-Hook rufen das im Modus an oder datei auf, wenn der Dienst
  aus ist; das Modell lädt dann, während Claude schreibt. Im Fernbetrieb und auf einem stummen
  Gerät startet nichts vor.

### Geändert

- **Modelle rund 3 GB statt 2 GB.** README, `einrichten.sh` und `qwen.py` nennen die gemessene
  Größe (2,9 GiB für Qwen3-TTS).
- **Anleitung für Claude** richtet den Gesprächsmodus mit `eintragen` ein; die JSON-Fassung von
  Hand bleibt als zweiter Weg in `integrationen/claude-code/README.md`.
- **Erkennung der eigenen Hooks** über den Pfad `integrationen/claude-code/claude_sprechen.py`
  mit einem Python davor statt nur über den Dateinamen. Ein anderes Projekt mit einer Datei
  gleichen Namens zählt nicht mehr als Installation.

## [0.20.0] - 2026-11-29: Sprechdienst ohne Homebrew, Bau der Mac-App

### Geändert

- **Lautstärke ohne ffmpeg.** `--lauter` hebt die Stimme jetzt im Sprechdienst selbst an, mit
  einem Limiter in numpy, der die Spitzen bei −1,5 dBFS hält. Bisher rechnete das ffmpeg, und
  ohne ffmpeg sprach der Dienst unverändert leise. Mit `--lauter 8` lag `marketing.wav` bei
  −14,0 LUFS und −1,3 dBTP, gemessen mit `ffmpeg -af ebur128` auf einem Mac mini M4 Pro; der
  Weg über ffmpeg ergab −14,1 LUFS und −1,2 dBTP. Für das Tempo braucht der Dienst weiter
  ffmpeg, ohne es spricht er mit Tempo 1,0 und vermerkt das einmal im Protokoll.
- **MP3 ohne ffmpeg.** `sprechen.sh --datei` schreibt die MP3 über soundfile (64 kbit/s), WAV
  bleibt der Rückfall.
- **Atem-Absenkung optional.** Fehlt die Atemerkennung, etwa ohne PyTorch, spricht der Dienst
  mit Atem, statt nicht zu starten. Scheitert sie während eines Auftrags, etwa weil ihr Modell
  ohne Netz nicht ladbar ist, klingt der Satz mit Atem, und die Absenkung bleibt bis zum
  Neustart des Dienstes aus.
- **Status mit Herkunft.** `sprechen.sh --status` nennt zusätzlich `version`, `kern` (Ort des
  Dienstes) und `atem`. `claude_sprechen.py pruefen` zeigt beides an und meldet ein Problem,
  wenn der Atem nicht abgesenkt wird.

### Hinzugefügt

- **Player über sounddevice.** Fehlen auf einem Mac ffmpeg und ffplay, spielt das Hook-Skript
  über sounddevice mit dem Python des Kerns ab, etwa für „Nochmal“ und die Gerätewahl `hier`.
  Geprüft auf dem Mac selbst; über ssh auf einem anderen Gerät ist der Weg ungeprüft.
- **Bau der Mac-App unter `app/`.** `app/bauen.sh` baut ein Bundle mit eigenem Python und dem
  Kern, `app/signieren.sh` signiert es, packt es als DMG und notarisiert es; Mindest-macOS 15,
  nur Apple Silicon. Die App ist noch nicht veröffentlicht. Im Bundle erkennen `sprechen.sh` und
  das Hook-Skript das Python neben dem Kern, halten `PYTHONPATH` und Bytecode aus dem signierten
  Bundle heraus und lesen die Version aus der Datei `VERSION` statt aus git.

## [0.19.1] - 2026-11-29: Stop-Hook liest auch die Marke von voicemill

### Behoben

- **Marke von voicemill.** Der Stop-Hook liest jetzt auch `<!-- speak: … -->`. Wer mit den
  Hooks von Stimmwerk am Code von voicemill arbeitet, liest diese Marke dort überall, und Claude
  übernahm sie oft: In einer Sitzung trugen 20 von 52 Marken `speak`. Der Hook sprach dann nur
  den Ersatzsatz „Fertig, die Antwort steht im Text.“

## [0.19.0] - 2026-11-29: Ordner und Variable heißen stimmwerk

### Geändert

- **Ordner heißen `stimmwerk`.** Einstellungen, Zwischenspeicher, Zustand und Protokolle liegen
  jetzt unter `~/.config/stimmwerk`, `~/.cache/stimmwerk`, `$XDG_RUNTIME_DIR/stimmwerk`,
  `~/Library/Caches/stimmwerk` und `~/Library/Logs/stimmwerk` statt unter `hoerbuch-generator`.
  Die Variable für einen abweichenden Ort des Repos heißt `STIMMWERK_DIR` statt
  `HOERBUCH_GENERATOR`. Damit ist die Umbenennung aus v0.16.1 abgeschlossen. Eine bestehende
  Einrichtung zieht von Hand um, auf jedem Gerät, bevor dort der neue Stand läuft:
  `./sprechen.sh --beenden`, danach je vorhandenen Ordner
  `mv ~/.config/hoerbuch-generator ~/.config/stimmwerk`, ebenso für `~/.cache` und unter macOS
  für `~/Library/Caches` und `~/Library/Logs`. Der Stummschalter wirkt über ssh auf den anderen
  Geräten; er greift erst wieder, wenn alle Geräte umgezogen sind.
- **README:** Ein Clip oben zeigt den Gesprächsmodus mit Ton, der Sprachhinweis verweist auf
  voicemill, den englischen Port.

## [0.18.1] - 2026-11-28: README beginnt mit dem Gesprächsmodus für Claude Code

### Geändert

- **README-Einstieg.** Der erste Absatz, „Warum es Stimmwerk gibt“ und die erste Funktion
  beginnen jetzt mit dem Gesprächsmodus für Claude Code; Hörbücher folgen als zweite Anwendung.
  „Alternativen“ nennt zwei Sprachprojekte für Claude Code, cc-vox (der nächste Ansatz) und
  mcp-voice-hooks. Am Code hat sich nichts geändert.

## [0.18.0] - 2026-11-28: Eigene Stimme je Projekt

### Hinzugefügt

- **`SPRECHEN_STIMMEN`:** Paare `Projekt=Stimme`, durch Leerzeichen getrennt, etwa
  `stimmwerk=dozent notizen=erzaehler`. Der Stop- und der Notification-Hook sprechen ein genanntes
  Projekt mit seiner Stimme, alle anderen mit `SPRECHEN_STIMME`. Projekt ist der Ordnername, den
  auch die Ansage nennt, groß oder klein geschrieben. Gibt es die Stimme in `stimmen/` nicht,
  spricht der Hook mit `SPRECHEN_STIMME` statt zu schweigen; `pruefen` meldet sie und Teile ohne
  `=` als Fehler. Im Fernbetrieb entscheidet `stimmen/` auf dem Mac, der rechnet.
- **`SPRECHEN_ANSAGE=0`** schaltet die Ansage „Aus <Projekt>.“ ab. Ohne die Einstellung bleibt sie,
  auch bei eigener Stimme je Projekt. Beide Variablen gelten in der Einstellungsdatei und gehören
  zu denen, die `pruefen` zwischen Stop- und Notification-Hook vergleicht.

## [0.17.1] - 2026-11-28: „Bug“ nach Gehör

### Geändert

- **`sprechen.md`, Regel „Nach Gehör schreiben“:** „Bug“ steht in der Sprechmarke als „Bak“; die
  Stimme sprach weder „Bug“ noch „Back“ oder „Bagg“ erkennbar aus. Fünfzehn Kandidaten aus den
  Sprechmarken der letzten Tage liefen durch eine Hörprobe mit Stimme und Tempo des Hooks. Alle
  anderen klangen in der heutigen Schreibung richtig, darunter Release, Mac, Commit, Hook, Peer,
  Workbench und Claude. Die Regel nennt einige davon, damit sie nicht umgeschrieben werden.

## [0.17.0] - 2026-11-28: Datei-Modus auch ohne MLX

### Hinzugefügt

- **`/sprechen datei` auf Geräten ohne MLX**, etwa einem Linux-Server: Fehlt die Umgebung,
  gibt `sprechen.sh --datei` an den neuen Befehl `claude_sprechen.py datei` weiter. Der holt den
  Ton wie der Fernbetrieb über ssh vom Mac aus `SPRECHEN_ENTFERNT` (`sprechen.sh --liefern`) und
  legt ihn auf dem Gerät ab: als MP3, wenn `ffmpeg` da ist, sonst als WAV mit 24 kHz, mono und
  16 Bit. Die WAV spielt T3 Code auf dem Handy ebenso ab. Ablage unter
  `${XDG_CACHE_HOME:-~/.cache}/hoerbuch-generator/dateien/`, auf macOS wie beim Dienst; ältere
  Dateien als sieben Tage löscht der nächste Aufruf. Der Aufruf in `sprechen.md` bleibt auf jedem
  Gerät derselbe. Den Mac liest der Befehl auch aus `settings.json`, aus env oder dem Präfix vor
  dem Stop-Hook, weil Claude ihn über Bash aufruft und dort das Präfix fehlt. Fehler meldet er als
  einen Satz auf stderr mit Exit 1, etwa „Kein Ton vom Mac“ samt der letzten Zeile von ssh.

## [0.16.3] - 2026-11-28: Die Antwort vor einer Rückfrage klingt

### Behoben

- **Vor einer Rückfrage klang nur „Claude hat eine Frage an dich.“** Schreibt Claude die Antwort
  samt Sprechmarke und stellt danach eine Frage (AskUserQuestion), endet der Zug erst nach der
  Antwort des Nutzers. Der Stop-Hook sah die Marke deshalb nie, sie ging verloren. Jetzt sucht
  der Notification-Hook die letzte Marke seit der letzten Eingabe im Ende des Transkripts und
  spricht sie vor seinem Satz, bei einer Rückfrage wie bei einer Freigabe. Was er gesprochen hat,
  hält er je Sitzung fest: Ein zweiter Hinweis im selben Zug wiederholt die Marke nicht, und der
  Stop-Hook schweigt, wenn nach der Rückfrage kein neuer Text mit Marke kam. Eine neue Eingabe
  löscht den Vermerk, damit eine gleichlautende Marke im nächsten Zug wieder klingt.
  `sprechen.md` sagt dazu, dass die Marke vor einer Rückfrage am Ende des Textes direkt vor dem
  Aufruf steht.

## [0.16.2] - 2026-11-28: Keine Antworten mehr übereinander auf dem Mac, der rechnet

### Behoben

- **Antworten zweier Rechner klangen auf dem Mac, der rechnet, übereinander.** Spielt ein anderer
  Rechner seine Antwort über die Gerätewahl auf diesem Mac, nimmt sein Player die Sperre
  `~/.cache/hoerbuch-generator/player.lock`. Der Sprechdienst nahm sie für die Antworten der
  Sitzungen auf dem Mac selbst nicht. Er hakt einen gelieferten Auftrag ab, sobald der Ton
  versendet ist, und rechnet schneller, als gesprochen wird (rund 9 Sekunden Rechnen für
  21 Sekunden Ton im Protokoll vom 28.11.2026). Die nächste eigene Antwort begann deshalb, während
  die gelieferte noch klang. Jetzt hält der Dienst dieselbe Sperre, solange er selbst abspielt.
  Statt einer PID steht dann `dienst` in der Datei, damit ein Stoppwort oder ein wartender Player
  nicht den ganzen Dienst beendet. Wie lange eine Antwort auf die Sperre wartete, steht im
  Protokoll des Dienstes. Ein Stoppwort oder das Tastenkürzel `taste-stopp` trifft in dieser Zeit
  den Player, der gerade spricht, nicht die wartende Antwort. Spielte der Dienst selbst, beendet
  ein Stopp nur ihn, und die nächste wartende Antwort bleibt. Ein Halter mit PID, der älter als
  zehn Minuten ist, gilt wie bisher als hängend und wird beendet. Ohne nutzbare Sperrdatei spielt
  der Dienst wie bisher ohne Sperre.

## [0.16.1] - 2026-11-28: Neuer Name Stimmwerk

### Geändert

- **Das Projekt heißt jetzt Stimmwerk**, das Repo auf GitHub `fidpa/stimmwerk`. Aus denselben
  Stimmen entstehen inzwischen Hörbücher und gesprochene Antworten für Claude Code, der alte Name
  nannte nur das Hörbuch. GitHub leitet die alten Adressen weiter, ein bestehender Klon zieht
  weiter ohne Änderung. README, Lizenzdatei, `/sprechen` und der Vorspann des SessionStart-Hooks
  nennen den neuen Namen. Ein Gesprächsmodus, der vor dem Update angeschaltet wurde, gilt weiter.
  Die Ordner für Einstellungen, Zwischenspeicher und Protokolle heißen weiter
  `hoerbuch-generator`, damit eine bestehende Einrichtung ohne Umzug weiterläuft. Auch der Ordner
  eines bestehenden Klons darf so heißen bleiben.

## [0.16.0] - 2026-11-28: Leerlaufzeit des Sprechdienstes einstellbar

### Hinzugefügt

- **Leerlaufzeit des Sprechdienstes einstellbar:** `SPRECHDIENST_LEERLAUF` (Sekunden, mindestens
  60) setzt, nach wie langer Zeit ohne Auftrag der Dienst endet; bisher fest 20 Minuten. Danach
  lädt der nächste Auftrag das Modell neu, und der erste Ton kam im Protokoll eines Macs nach
  rund 6 statt rund 2 Sekunden, bei etwa jeder vierzehnten Antwort (315 Antworten bis zum
  28.11.2026). Der Dienst liest den Wert aus der Umgebung oder aus
  `~/.config/hoerbuch-generator/sprechen.conf`, der Datei des Hook-Skripts, auch wenn ein anderes
  Gerät ihn über ssh startet. Dieselbe Zeile ergibt dort denselben Wert wie im Hook-Skript: Die
  letzte Zeile mit dem Namen gilt, `#` beginnt nur am Wortanfang einen Kommentar. Leer zählt wie
  nicht gesetzt. Ein Wert unter 60, keine Zahl oder `inf` gilt nicht; das steht im Protokoll des
  Dienstes, und es bleibt bei 20 Minuten. Das Hook-Skript nimmt die Zeile in der Datei an und
  zeigt den Wert in `pruefen`, auch aus `env` in `settings.json`.

## [0.15.0] - 2026-11-28: Stummschalter für alle Sitzungen

### Hinzugefügt

- **Stummschalter für alle Sitzungen:** `/sprechen stumm` macht jede Sitzung auf jedem Gerät
  still, etwa für ein Meeting, `/sprechen laut` hebt das wieder auf. Bisher musste jede Sitzung
  einzeln `/sprechen aus` bekommen und danach wieder `/sprechen`. Der Prompt-Hook legt die Datei
  `~/.cache/hoerbuch-generator/stumm` hier, auf den Geräten aus `SPRECHEN_GERAETE` und auf dem
  Mac aus `SPRECHEN_ENTFERNT` an und bricht ab, was dort klingt, samt Warteschlange des Dienstes.
  Wo die Datei liegt, spielt nichts, gleich aus welcher Sitzung: Der Player startet nicht, mit
  Sperre wie ohne (Gerät ohne `python3`), und der Dienst spielt selbst nichts ab, auch keinen
  Auftrag, der erst nach dem Umlegen ankam. Ton für andere Geräte liefert er weiter. Ein Dienst,
  der schon vor dem Update lief, braucht dafür einen Neustart. Der Modus der Sitzungen bleibt
  unberührt: Nach `/sprechen laut` sprechen genau die wieder, die vorher an waren. Claude bekommt
  beide Eingaben nicht. Die Meldung nennt Geräte, die ssh nicht erreichte. `pruefen` zeigt stumme
  Geräte als Hinweis, `nochmal` spielt dort nicht. Das Tastenkürzel `taste-stumm` legt den
  Schalter ebenso um.

### Behoben

- **Ein Test las die Einstellungsdatei des Geräts:** `test_fehlender_generator_bricht_nicht_ab`
  lief ohne eigenes HOME. Auf einem Gerät mit `sprechen.conf` und Gerätewahl ging sein Auftrag
  in den Hintergrund und per ssh hinaus, statt das fehlende `sprechen.sh` zu melden. Vier
  weitere Tests des Hook-Skripts bekommen ebenso ein eigenes HOME; sie lasen dort nur.

## [0.14.0] - 2026-11-28: Einstellungen je Gerät in einer Datei

### Hinzugefügt

- **Einstellungen je Gerät in einer Datei:** `~/.config/hoerbuch-generator/sprechen.conf` (unter
  `XDG_CONFIG_HOME`, wenn gesetzt) nimmt die `SPRECHEN_*`-Variablen auf, eine Zeile `NAME=WERT` je
  Variable. Bisher standen sie als Präfix vor bis zu vier Hook-Befehlen je Gerät, und `pruefen`
  musste vergleichen, ob sie übereinstimmen. Mit der Datei sind die Hook-Befehle auf allen
  Geräten gleich. Umgebung und Präfix gelten vor der Datei, bestehende Einträge wirken also
  unverändert; das gilt auch für das Stoppwort, das ein Präfix vor dem Stop-Hook weiter aus
  `settings.json` liest. `SPRECHEN_AUS` nimmt die Datei nicht an, weil sie das ganze Gerät stumm
  machte. Werte sind wie in der Shell gequotet, `#` beginnt nur am Wortanfang einen Kommentar;
  `~` und `$HOME` löst die Datei nicht auf. `pruefen` zeigt die Datei und meldet Zeilen, die
  nicht gelten, als Fehler.

## [0.13.0] - 2026-11-28: Stopp und Nochmal auf Tastendruck

### Hinzugefügt

- **Tastenkürzel für Stopp und Nochmal:** `claude_sprechen.py taste-stopp` beendet, was auf dem
  Gerät klingt, sofort und ohne Eingabe in einem Fenster: den Player, der dort die Sperre hält,
  und, wo der Dienst läuft, dessen eigene Wiedergabe. Wartende Antworten bleiben.
  `claude_sprechen.py nochmal` spielt die letzte Antwort des Geräts noch einmal. Dafür schreibt
  der Player unter der Sperre den Ton nach `~/.cache/hoerbuch-generator/letzte.pcm` mit, der
  Dienst ebenso, was er selbst abspielt. Die README beschreibt die Kurzbefehle-App unter macOS
  und eigene Tastenkürzel unter GNOME.

### Geändert

- **Der Player unter der Sperre ist ein Kind des Halters** statt ihn per `exec` zu ersetzen:
  Der Halter reicht den Ton weiter und schreibt ihn mit, außer bei „Nochmal“, damit ein Stopp
  mittendrin die letzte Antwort nicht kürzt. Ein Stopp an den Halter beendet auch den Player,
  ebenso das Ende seines Elternprozesses: Fällt beim Stoppwort der eigenen Sitzung ssh fort,
  verstummt der Player dort, statt seine Puffer auszuspielen. An der Obergrenze einer Wiedergabe
  bekommt der Halter erst SIGTERM und zwei Sekunden Zeit, damit kein hängender Player ohne
  Sperre stehen bleibt.

### Behoben

- **`sprechen.sh --beenden` wartet auf das Ende des Dienstes:** Der Dienst nahm nach dem Befehl
  bis zu einer Sekunde lang noch Verbindungen an und schloss sie ohne Antwort, ein Aufruf direkt
  danach meldete „unbekannter Fehler“. Jetzt kehrt `--beenden` erst zurück, wenn der Dienst seine
  Sperre freigegeben hat, höchstens nach zehn Sekunden (sonst Exit 1).

## [0.12.0] - 2026-11-28: Ein Satz statt Stille, und der Fork behält den Modus

### Hinzugefügt

- **Ersatzsatz, wenn die Sprechmarke fehlt:** Vergaß Claude im Gesprächsmodus die Marke, blieb
  die Antwort stumm, und am Ton war nicht zu erkennen, ob Claude noch arbeitet. Jetzt sagt der
  Stop-Hook „Fertig, die Antwort steht im Text.“ und schreibt eine Zeile in `wiedergabe.log`, die
  zählt, wie oft das vorkommt. Im Modus `aus` und `datei` bleibt es still, ebenso in Sitzungen
  ohne Hinweis auf den Gesprächsmodus und solange Hintergrundaufgaben laufen oder ein Weckruf
  geplant ist: Dann ist die Antwort eine Zwischenmeldung ohne Marke.

### Geändert

- **Ein Fork übernimmt den Modus:** Ein Fork (`--fork-session`, `/branch`, `/fork`) bekam eine
  neue Sitzungskennung und begann nach `/sprechen aus` wieder mit Ton. Jetzt liest der
  SessionStart-Hook bei `source` `fork`, `resume` und `compact` ohne Modus-Datei den letzten
  Aufruf von `/sprechen` aus dem Transkript. Beim ersten Start einer Sitzung legt er die Datei mit
  „an“ an.
- **Docstring des Hook-Skripts gekürzt:** Verhalten und Einrichtung stehen in der README der
  Integration, der Docstring nennt nur noch, was zum Lesen des Codes nötig ist, und die
  Umgebungsvariablen.
- **Test zur fremden PID** wird übersprungen, wo weder `/proc` noch `ps` eine Befehlszeile liefert,
  etwa in einer Sandbox.

## [0.11.0] - 2026-11-28: Zwei Rechner, ein Gerät, eine Antwort nach der anderen

### Hinzugefügt

- **Sperre auf dem Gerät, das spielt:** Landeten Antworten von zwei Rechnern auf demselben
  Gerät, etwa vom Server und vom Mac auf dem Notebook, klangen sie übereinander. Der Mac rechnet
  sie zwar nacheinander, die Puffer von ssh fassen aber bis zu 40 Sekunden Ton. Jetzt nimmt der
  Player dort eine Sperre, sobald der erste Ton ankommt, und gibt sie mit seinem Ende frei; der
  Player des Fernbetriebs auf dem Gerät selbst nimmt dieselbe. Ein Player, der die Sperre länger
  als zehn Minuten hält, gilt als hängend und wird abgelöst. Das braucht `python3` auf dem Gerät;
  ohne spielt es wie bisher, `pruefen` zeigt den Unterschied. Unter macOS ohne Command Line Tools
  zählt der Platzhalter `/usr/bin/python3` nicht, weil er bei jedem Aufruf einen
  Installationsdialog öffnete.
- **`sprechen.sh --stopp --quelle ID --sonst-aktuell`:** Hat die Quelle nichts laufen, bricht
  der Dienst den Auftrag einer anderen Quelle ab, den er gerade selbst abspielt, ohne die
  Warteschlange, und gibt aus, was er getroffen hat (`eigene`, `aktuell`, `nichts`). Einen
  gelieferten Auftrag (`--liefern`) trifft er nicht: Das ist oft die nächste Antwort, die auf dem
  Gerät noch auf die Sperre wartet.

### Geändert

- **Das Stoppwort trifft, was gerade klingt:** „Psst“ stoppte nur die eigene Sitzung. Man tippt
  es aber ins Fenster mit dem Fokus, und oft spricht gerade eine andere. Läuft für die eigene
  Sitzung nichts, stoppt es jetzt, was der Dienst selbst abspielt, und hier wie auf jedem Gerät
  aus `SPRECHEN_GERAETE` den Player, der die Sperre hält. Wartende Antworten bleiben. Steht
  `SPRECHEN_GERAETE` nur vor dem Stop-Hook, liest der Prompt-Hook den Wert aus `settings.json`.
  Dafür fragt das Stoppwort den Mac und die Geräte parallel, zusammen höchstens acht Sekunden;
  eine andere Eingabe baut weiter keine Verbindung auf.

## [0.10.0] - 2026-11-27: Der gewählte Modus übersteht das Kompaktieren

### Geändert

- **Der Modus übersteht das Kompaktieren:** `/sprechen aus` und `/sprechen datei` standen nur im
  Kontext der Sitzung. Nach dem Kompaktieren schaltete der SessionStart-Hook wieder auf Ton, und
  am Handy kam die Datei ohne Hinweis nicht mehr. Jetzt hält der UserPromptSubmit-Hook den Modus
  je Sitzung in einer Datei fest. Der SessionStart-Hook gibt danach nach `/sprechen aus` keinen
  Kontext aus und nach `/sprechen datei` die Regeln für Dateien samt „Knapp“ und „Natürlich“.
  Der Stop-Hook spricht in beiden Modi keine Marke, und der Notification-Hook liest den Modus aus
  der Datei, das Transkript nur noch ohne sie. Nach `/clear` und in einem Fork beginnt eine neue
  Sitzung, dann ist der Ton wieder an.
- **`sprechen.md`, Regel „Nach Gehör schreiben“:** Ein englisches Wort, das die Stimme deutsch
  liest, schreibt Claude in der Sprechmarke nach Gehör, etwa „Täg“ statt „Tag“ und „Mätter-Most“
  statt „Mattermost“.

## [0.9.0] - 2026-11-27: Gesprächsmodus für Dienste ohne Nutzer abschaltbar

### Hinzugefügt

- **`SPRECHEN_AUS=1`:** Startet ein Dienst Claude ohne Nutzer, etwa ein Bot über das Agent SDK
  oder ein zeitgesteuertes `claude -p`, und lädt dabei die Einstellungen des Nutzers, liefen
  bisher auch dessen Hooks: Der SessionStart-Hook schaltete den Gesprächsmodus ein, die Antworten
  des Dienstes endeten mit einer Sprechmarke, der Stop-Hook sprach sie auf dem Gerät des Nutzers,
  und ein „Psst“ in der Eingabe des Dienstes erreichte Claude nicht. Mit `SPRECHEN_AUS=1` in
  der Umgebung des Dienstes tun alle Hooks dieses Skripts nichts, die übrigen Sitzungen sprechen
  weiter. `pruefen` meldet die Variable als Hinweis.

## [0.8.0] - 2026-11-27: Ansage, wenn Claude wartet, und eine Prüfung der Einrichtung

### Hinzugefügt

- **Ansage bei Freigabe und Rückfrage:** Wartet Claude auf eine Freigabe, blieb es bisher still,
  weil kein Stop-Hook auslöst. Ein Notification-Hook mit dem neuen Unterbefehl `notification`
  spricht dann „Claude wartet auf deine Freigabe.“, bei einem Formular eines MCP-Servers „Claude
  wartet auf deine Eingabe.“, bei einer Rückfrage von Claude „Claude hat eine Frage an dich.“,
  über dieselbe Gerätewahl wie die Antworten. Claude Code meldet das, wenn eine Freigabe rund
  sechs Sekunden wartet. Den Hinweis nach 60 Sekunden ohne Eingabe
  (`idle_prompt`) spricht der Hook nicht, er folgte sonst auf jede gesprochene Antwort. Still
  bleibt er auch, wenn die Sitzung `/sprechen aus` oder `/sprechen datei` gesetzt hat; das liest
  er aus dem Transkript der Sitzung.
- **`claude_sprechen.py pruefen`:** meldet für ein Gerät, welche Hooks in
  `~/.claude/settings.json` eingetragen sind, mit welchen Variablen, ob der Mac zum Rechnen per
  ssh antwortet, welche Version sein Klon hat und ob der Dienst läuft, und je Gerät aus
  `SPRECHEN_GERAETE` die Leerlaufzeit und den Player. Er meldet auch, wenn Fernbetrieb oder
  Gerätewahl zwischen den Hooks abweichen, die sie nutzen. Fehlt etwas, endet er mit Exit 1; ein
  schlafendes Gerät ist nur ein Hinweis, solange ein anderes antwortet. Er ist ein Befehl für das
  Terminal, kein Hook.
- **Uhrzeit im Protokoll:** Jede Zeile von `wiedergabe.log` beginnt mit Datum und Uhrzeit, auch
  die Meldungen von ssh und Player, die bisher roh dazwischen standen. Dazu kommen Zeilen für den
  Auftrag, den Beginn der Wiedergabe und ihr Ende mit der Dauer.

## [0.7.1] - 2026-11-27: Ein schlafendes Gerät legt die Sprachausgabe nicht mehr still

### Behoben

- **Gerät verstummte nach einem Abbruch:** Schlief ein Gerät mitten in der Wiedergabe ein, etwa
  ein zugeklapptes MacBook, wartete die ssh-Verbindung zum Player ohne Ende. Der Prozess hielt
  dabei die Sperre der Wiedergabe, und jede spätere Antwort, die auf demselben Gerät rechnete,
  blieb stumm, bis der Prozess von Hand beendet wurde. ssh prüft die Verbindung jetzt alle fünf
  Sekunden und gibt nach drei ausbleibenden Antworten auf. Hängt trotzdem etwas, endet die
  Wiedergabe an einer Obergrenze von zwei Minuten plus einer Viertelsekunde je Zeichen, und der
  Rechenteil bekommt nach dem Ende des Players noch zehn Sekunden. Beides steht in
  `wiedergabe.log`.

## [0.7.0] - 2026-11-27: Antworten sprechen zu Ende, „Psst“ bricht ab

### Geändert

- **Eine neue Eingabe unterbricht nicht mehr:** Im Gesprächsmodus spricht die laufende Antwort
  zu Ende, die nächste reiht sich dahinter ein. Bisher brach jede Eingabe die Ausgabe ihrer
  Sitzung ab, auch der Bericht eines Hintergrund-Agenten. Abbrechen geht jetzt mit einer
  Eingabe, die nur aus einem Stoppwort besteht („Psst“, „Pst“, „Still“, „Ruhe“); Satzzeichen,
  Großschreibung und gedehnte Schreibweisen wie „Pssst!“ aus dem Diktat zählen nicht. Der Hook
  stoppt die Ausgabe der Sitzung, und Claude bekommt die Eingabe nicht. „Stopp“ ist bewusst
  kein Stoppwort, damit es Claude selbst anhalten kann. `SPRECHEN_UNTERBRECHEN=1` stellt das
  alte Verhalten wieder her.

## [0.6.1] - 2026-11-27: Antworten auf macOS-Geräten vom ersten Wort an

### Behoben

- **Anfang fehlte auf macOS-Geräten:** Im Fernbetrieb und bei der Gerätewahl verwarf `ffplay`
  unter macOS die ersten Sekunden, weil der Ton Satz für Satz nach und nach ankommt; zu hören
  waren Antworten erst ab dem dritten oder vierten Wort, auf Lautsprechern wie auf Kopfhörern.
  Unter macOS spielt jetzt `ffmpeg` direkt über AudioToolbox, `ffplay` bleibt der Rückfall.
  Nach einer neuen Eingabe klingt die Antwort dort auch kürzer nach, rund drei statt fünf
  Sekunden (gemessen auf einem Mac mini mit 20 Sekunden Ton, Zuleitung nach zwei Sekunden
  getrennt).

## [0.6.0] - 2026-11-27: Gesprächsmodus von Anfang an, ohne /sprechen

### Hinzugefügt

- **Gesprächsmodus von Anfang an:** `claude_sprechen.py start` für einen SessionStart-Hook gibt
  die Regeln aus `sprechen.md` als Kontext aus. Jede Sitzung beginnt dann im Gesprächsmodus,
  `/sprechen aus` schaltet ihn ab. Der Hook ist optional; ohne ihn bleibt es bei `/sprechen`.
  Er kostet rund 1 000 Tokens je Sitzung und schaltet den Modus auch beim Fortsetzen, nach
  `/clear` und nach dem Kompaktieren wieder ein. Die Regeln stehen weiter nur in `sprechen.md`;
  fehlt dort der Abschnitt, gibt der Hook nichts aus und endet mit Exit 0.

## [0.5.0] - 2026-11-27: Ton auf dem zuletzt benutzten Gerät, Sprache als Datei fürs Handy

### Hinzugefügt

- **Gerätewahl im Gesprächsmodus:** `SPRECHEN_GERAETE` nennt die Geräte, die den Ton abspielen
  dürfen (ssh-Ziele, `hier` für dieses Gerät). Vor jeder Antwort fragt der Hook ihre
  Leerlaufzeit ab (macOS `ioreg`, GNOME über D-Bus) und spielt auf dem zuletzt benutzten. Damit
  hört man Claude Code auch, wenn es auf einem Server oder einem anderen Mac läuft und nur die
  Oberfläche auf dem Notebook ist. Sind alle Geräte länger als `SPRECHEN_LEERLAUF` Sekunden
  (Standard 1800) unbenutzt, bleibt die Antwort stumm.
- **`sprechen.sh --datei` und `/sprechen datei`:** Der Sprechdienst legt die Sprache als MP3 in
  einem festen Ordner ab (ohne ffmpeg als WAV) und gibt den Pfad aus; Dateien älter als sieben
  Tage löscht der nächste Aufruf. Im Gesprächsmodus `/sprechen datei` bettet Claude die Datei in
  jede Antwort ein, für Oberflächen wie T3 Code auf dem Handy, die sie per Tippen abspielen.

### Behoben

- **`sprechen.sh` über ssh:** In einer ssh-Sitzung fehlt `/opt/homebrew/bin` im PATH. Startete
  ein solcher Aufruf den Sprechdienst, etwa im Fernbetrieb, fand der Dienst `ffmpeg` nicht und
  sprach ohne Tempo und ohne Anhebung der Lautstärke. `sprechen.sh` nimmt den Ordner jetzt in
  den PATH auf, wenn er existiert.
- **`ffplay` im Fernbetrieb:** Der Player schrieb trotz `-loglevel error` laufend seine
  Statuszeile nach `wiedergabe.log`. `-nostats` stellt das ab.

## [0.4.0] - 2026-11-27: Gesprächsmodus auch auf Geräten ohne MLX, der Mac rechnet über ssh

### Hinzugefügt

- **`sprechen.sh --liefern`:** Der Dienst spielt nichts ab, sondern schreibt den Ton Satz für
  Satz als 16-Bit-PCM (24 kHz, mono) nach stdout. Über ssh aufgerufen, rechnet ein Mac so für
  ein anderes Gerät, das den Ton selbst abspielt. Warteschlange und Stopp je Quelle gelten
  weiter.
- **Fernbetrieb im Gesprächsmodus:** Mit `SPRECHEN_ENTFERNT=<ssh-ziel>` nutzt das Hook-Skript
  den Sprechdienst eines Macs über ssh und spielt den Ton mit einem lokalen Player ab (paplay,
  pw-play, aplay oder ffplay, sonst `SPRECHEN_PLAYER`). Damit spricht Claude Code auch auf
  Linux-Geräten ohne MLX. Mehrere Sitzungen eines Geräts sprechen nacheinander, eine Eingabe
  beendet nur die Wiedergabe der eigenen Sitzung. Läuft für die Sitzung nichts, baut die
  Eingabe keine ssh-Verbindung auf.

### Gemessen

- **Fernbetrieb am 27.11.2026:** Ein Linux-Notebook spielte über `ssh` und `paplay` einen Satz
  ab, den ein Mac mini M4 Pro mit `--liefern` erzeugt hatte. Auf dem Mac selbst ergab
  `--liefern` für einen Satz mit neun Wörtern 2,94 s Ton. `ffplay` 9.1 lief mit den Optionen
  des Hook-Skripts; `pw-play`, `aplay` und die Hooks auf einem Linux-Gerät sind ungeprüft.

## [0.3.0] - 2026-11-27: Antworten sofort sprechen, mit Gesprächsmodus für Claude Code

### Hinzugefügt

- **`sprechen.sh` und Sprechdienst:** kurze Texte sofort aus dem Lautsprecher statt als MP3. Ein
  Dienst im Hintergrund hält das Modell geladen, nimmt Aufträge über einen Unix-Socket an und
  spricht Satz für Satz, während der nächste entsteht. `--stopp` bricht ab, nach 20 Minuten
  ohne Auftrag endet der Dienst. Gedacht für die Antworten eines KI-Assistenten.
- **`sprechen.sh --lauter DB`:** hebt die Stimme um bis zu 15 dB an, mit Limiter, damit sie neben
  Musik hörbar bleibt. Ohne die Option bleibt der Pegel unverändert.
- **`sprechen.sh --quelle ID`:** Aufträge tragen eine Kennung des Aufrufers, und
  `--stopp --quelle ID` bricht nur dessen Aufträge ab. So stoppt eine Eingabe in einer
  KI-Sitzung nicht die Antwort einer anderen. `--ansage TEXT` wird vorangestellt, wenn zuletzt
  eine andere Quelle sprach.
- **Gesprächsmodus für Claude Code** (`integrationen/claude-code/`): Hook-Skript für Stop und
  UserPromptSubmit, der Command `/sprechen` und eine Anleitung. Claude schreibt im Modus eine
  kurze gesprochene Fassung als HTML-Kommentar ans Ende jeder Antwort, die Hooks geben sie an
  `sprechen.sh`. Stimme, Tempo und Lautstärke über `SPRECHEN_STIMME`, `SPRECHEN_TEMPO`,
  `SPRECHEN_LAUTER`.
- **Tests für Sprechdienst und Hook-Skript:** Satzteilung, Protokoll samt Typprüfung, Stopp je
  Quelle und die Exit-Codes des Hook-Skripts. Die CI installiert dafür zusätzlich numpy und
  soundfile. Tests, die ffmpeg oder mlx-audio brauchen, überspringen sich ohne diese.
- **Anleitung für Claude:** Abschnitt zum Einrichten des Gesprächsmodus.

### Geändert

- **`requirements.txt` pinnt `sounddevice==0.5.6`.** Der Sprechdienst spielt darüber ab; bisher
  kam das Paket ohne feste Version über mlx-audio mit. Eingetragen in
  `THIRD_PARTY_LICENSES.md`, samt dem mitgelieferten PortAudio (MIT).

### Behoben

- **`vorlesen.sh` in einer Sandbox:** Das Temp-Verzeichnis entsteht jetzt unter `TMPDIR`.
  `mktemp -t` legte es auf macOS unter `/var/folders` an, was in einer Sandbox mit eigenem
  Temp-Verzeichnis scheiterte.

### Gemessen

- **Sprechdienst auf einem Mac mini M4 Pro**, Stimme `marketing`, ein Satz je Auftrag: Modell
  laden 4,2 bis 4,6 s je Dienststart, erster Ton 1,85 bis 1,94 s nach dem Auftrag bei schon
  geladenem Modell. Ein einzelnes Wort („Probe.“) ergab zweimal kein Audio, der Dienst ließ das
  Stück aus. Auf anderen Macs nicht gemessen.

## [0.2.0] - 2026-11-17: Zwei weitere Stimmen für Andacht und Marketing

### Hinzugefügt

- **Stimme `andacht`:** ruhiger, besinnlicher Sprecher für Andachten und Predigten, wie
  `erzaehler` und `dozent` mit VoiceDesign aus einer Beschreibung erzeugt. Die Beschreibung steht im
  README unter „Eigene Stimme“.
- **Stimme `marketing`:** freundlicher Gesprächston mit Du-Ansprache für kurze Erklär- und
  Produktvideos, empfohlen mit Tempo 1.1, ebenfalls mit VoiceDesign erzeugt. Beschreibung und
  ein Hinweis, dass sich das Modell nicht verlässlich an das Geschlecht in der Beschreibung
  hält, stehen im README unter „Eigene Stimme“.
- **Tabelle „Hörfassung prüfen“:** Bibelstellen wie „Jesaja 55,8–9“ las die Stimme als
  „fünfundfünfzig achtneun“; ausgeschrieben („Verse 8 bis 9“) stimmt es.

### Geändert

- **Anleitung für Claude:** Die Hörprobe läuft mit dem Erzähler und einer zweiten, zum Zweck
  passenden Stimme statt immer mit dem Dozenten.

## [0.1.2] - 2026-10-25: Zwei weitere Fälle zum Gegenhören

### Geändert

- **Tabelle „Hörfassung prüfen“ im README:** zwei Fälle, die die Hörfassung nicht selbst
  korrigiert und die erst beim Anhören auffielen. Zusammengesetzte Wörter, deren zweiter
  Teil mit „ie“ beginnt, klangen falsch („Inkassodienstes“ wurde „Inkasso-di-enstes“); mit
  Bindestrich spricht die Stimme sie richtig. Bei mehreren Geldbeträgen mit Komma in einem
  Satz verhaspelte sie sich; geschrieben wie gesprochen („51 Euro 50“) lief der Satz sauber.

## [0.1.1] - 2026-10-25: Gendersprache als generisches Maskulinum

### Geändert

- **Gendersprache als generisches Maskulinum:** Die Hörfassung liest „Kund*innen“ als
  „Kunden“, „jede*r“ als „jeder“ und „der*die“ als „der“, auch mit Doppelpunkt,
  Unterstrich, Schrägstrich, Klammer und Binnen-I („LehrerInnen“), und setzt nach dem Artikel die
  Fallendung („mit den Lehrern“, „einen Kollegen“). Bisher entstanden Doppelnennungen,
  und nur für neun fest eingetragene Wörter; andere kamen verstümmelt heraus
  („Lehrer oder innen“). Ausgeschriebene Paarformen wie „Kolleginnen und Kollegen“
  bleiben, wie sie dastehen.

## [0.1.0] - 2026-10-25: Deutsche Texte als Hörbuch, lokal auf dem Mac

### Hinzugefügt

- **Vertonung deutscher Texte und PDFs zu MP3** mit Qwen3-TTS über MLX, in Stücken
  bis 450 Zeichen, mit zweitem Versuch je Stück
- **Hörfassung für PDFs:** Inhaltsverzeichnis, Fußnoten, Seitenzahlen, Literaturliste
  und Internetadressen fallen weg, Abkürzungen, Datumsangaben und Ordnungszahlen werden
  ausgeschrieben, Tabellen als Sätze gelesen
- **Zwei künstlich erzeugte Stimmen** (`erzaehler`, `dozent`) und eigene Stimmen aus
  einer Aufnahme von 10 bis 20 Sekunden
- **Atemabsenkung** um 18 dB mit dem Erkennungsmodell Respiro-en
- **`pruefen.py`** listet typische Problemstellen und schätzt Länge und Rechenzeit
- **Fortsetzen nach Abbruch:** Fertige Stücke liegen in `<name>.stuecke/` neben der MP3;
  derselbe Aufruf übernimmt sie und erzeugt nur die fehlenden
- **Anleitung für Claude** im README für die geführte Einrichtung
- **Test der Hörfassung** mit einem selbst erzeugten Test-PDF und erwarteter Ausgabe von
  `hoerfassung.py` und `pruefen.py`, als eigener Job in der CI

[0.67.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.67.0
[0.66.1]: https://github.com/fidpa/stimmwerk/releases/tag/v0.66.1
[0.66.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.66.0
[0.65.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.65.0
[0.64.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.64.0
[0.63.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.63.0
[0.62.1]: https://github.com/fidpa/stimmwerk/releases/tag/v0.62.1
[0.62.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.62.0
[0.61.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.61.0
[0.60.1]: https://github.com/fidpa/stimmwerk/releases/tag/v0.60.1
[0.60.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.60.0
[0.59.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.59.0
[0.58.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.58.0
[0.57.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.57.0
[0.56.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.56.0
[0.55.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.55.0
[0.54.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.54.0
[0.53.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.53.0
[0.52.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.52.0
[0.51.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.51.0
[0.50.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.50.0
[0.49.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.49.0
[0.48.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.48.0
[0.47.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.47.0
[0.46.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.46.0
[0.45.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.45.0
[0.44.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.44.0
[0.43.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.43.0
[0.42.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.42.0
[0.41.1]: https://github.com/fidpa/stimmwerk/releases/tag/v0.41.1
[0.41.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.41.0
[0.40.1]: https://github.com/fidpa/stimmwerk/releases/tag/v0.40.1
[0.40.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.40.0
[0.39.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.39.0
[0.38.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.38.0
[0.37.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.37.0
[0.36.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.36.0
[0.35.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.35.0
[0.34.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.34.0
[0.33.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.33.0
[0.32.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.32.0
[0.31.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.31.0
[0.30.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.30.0
[0.29.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.29.0
[0.28.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.28.0
[0.27.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.27.0
[0.26.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.26.0
[0.25.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.25.0
[0.24.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.24.0
[0.23.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.23.0
[0.22.1]: https://github.com/fidpa/stimmwerk/releases/tag/v0.22.1
[0.22.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.22.0
[0.21.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.21.0
[0.20.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.20.0
[0.19.1]: https://github.com/fidpa/stimmwerk/releases/tag/v0.19.1
[0.19.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.19.0
[0.18.1]: https://github.com/fidpa/stimmwerk/releases/tag/v0.18.1
[0.18.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.18.0
[0.17.1]: https://github.com/fidpa/stimmwerk/releases/tag/v0.17.1
[0.17.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.17.0
[0.16.3]: https://github.com/fidpa/stimmwerk/releases/tag/v0.16.3
[0.16.2]: https://github.com/fidpa/stimmwerk/releases/tag/v0.16.2
[0.16.1]: https://github.com/fidpa/stimmwerk/releases/tag/v0.16.1
[0.16.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.16.0
[0.15.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.15.0
[0.14.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.14.0
[0.13.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.13.0
[0.12.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.12.0
[0.11.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.11.0
[0.10.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.10.0
[0.9.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.9.0
[0.8.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.8.0
[0.7.1]: https://github.com/fidpa/stimmwerk/releases/tag/v0.7.1
[0.7.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.7.0
[0.6.1]: https://github.com/fidpa/stimmwerk/releases/tag/v0.6.1
[0.6.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.6.0
[0.5.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.5.0
[0.4.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.4.0
[0.3.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.3.0
[0.2.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.2.0
[0.1.2]: https://github.com/fidpa/stimmwerk/releases/tag/v0.1.2
[0.1.1]: https://github.com/fidpa/stimmwerk/releases/tag/v0.1.1
[0.1.0]: https://github.com/fidpa/stimmwerk/releases/tag/v0.1.0
