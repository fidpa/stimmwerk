---
description: "Gesprächsmodus an oder aus: Claude hängt jeder Antwort eine gesprochene Fassung an, die der Stop-Hook über den Sprechdienst (Qwen3-TTS) vorliest, oder mit datei als eingebettete Audiodatei."
argument-hint: "[aus | datei | stumm [projekt] [DAUER] | laut [projekt]]"
disable-model-invocation: true
---

# Gesprächsmodus

Argument: `$ARGUMENTS`

## Bei `aus`

Ab sofort keine Sprechmarken mehr anhängen. Antworte nur mit „Der Gesprächsmodus ist aus.“, ohne Marke. Sonst nichts tun.

## Bei `datei`

Für Oberflächen, die eine Audiodatei in der Antwort abspielen, etwa T3 Code auf dem Handy: Dort
läuft kein Player, den der Hook erreicht, also kommt die gesprochene Fassung als Datei mit.

Für den Rest dieser Sitzung, bis `/sprechen` oder `/sprechen aus`, gilt für **jede** fertige
Antwort:

1. Die gesprochene Fassung nach den Regeln unten formulieren („Knapp“, „Natürlich“).
2. Vor dem Schreiben der Antwort `sprechen.sh` dieses Repos aufrufen, als einzelnen Befehl ohne
   Pipe oder Verkettung und den Text in einfachen Anführungszeichen:
   `<REPO>/sprechen.sh --datei -v kollege -t 1.1 --lauter 8 '<gesprochene Fassung>'`.
   Die gesprochene Fassung enthält deshalb keinen Apostroph („geht es“ statt „geht's“).
   `<REPO>` einmal je Sitzung ermitteln. Diese Datei liegt im Repo unter
   `integrationen/claude-code/sprechen.md` und ist meist als Link eingebunden:
   `readlink -f .claude/commands/sprechen.md || readlink -f ~/.claude/commands/sprechen.md`
   liefert das Ziel, `<REPO>` ist der Teil davor. Endet das Ziel nicht auf diesen Pfad, ist die
   Datei eine Kopie (unter Windows). Dann steht `<REPO>` im Stop-Hook in
   `~/.claude/settings.json`, vor `/integrationen/claude-code/claude_sprechen.py`. Der Befehl
   gibt den Pfad einer MP3 aus. Auf einem Gerät ohne MLX holt er den Ton vom Rechner, der
   rechnet; fehlt ffmpeg, ist es eine WAV.
3. Die Antwort schreiben und als letzte Zeile, allein auf der Zeile, die Datei einbetten:
   `![Gesprochene Fassung](<Pfad>)`.

Keine Sprechmarke: Sonst spräche der Stop-Hook dieselbe Fassung zusätzlich auf einem Rechner.
Scheitert der Aufruf, die Antwort ohne Datei schreiben und den Fehler in einem Satz nennen.
„Dienst nicht erreichbar“ heißt meist: Der Dienst lief nicht, und ein Start aus einer Sandbox
scheitert, weil dort Metal fehlt. Dann nennen, dass ein Aufruf von `sprechen.sh` im Terminal oder
eine Antwort mit `/sprechen` (Ton) ihn startet; danach hält er 20 Minuten, sofern
`SPRECHDIENST_LEERLAUF` nichts anderes setzt. „Kein Ton von …“ oder „Kein Rechner zum Rechnen“
heißt: Auf diesem Gerät ohne MLX ist der rechnende Rechner nicht erreichbar oder nicht eingetragen
(`SPRECHEN_ENTFERNT`).

Bestätige mit genau dieser Antwort, ohne Datei:

```
Der Gesprächsmodus ist an, die gesprochene Fassung kommt als Datei.
```

## Bei `stumm` oder `laut`

Den Stummschalter für alle Sitzungen und mit `projekt` den für das Projekt dieser Sitzung legt
der Prompt-Hook um, bevor diese Anweisung ankommt.
Kommt sie trotzdem an, hat der Hook die Eingabe nicht abgefangen. Den Modus dieser Sitzung nicht
ändern und nur antworten: „Den Stummschalter legt der Prompt-Hook um. Er hat diese Eingabe nicht
abgefangen, `pruefen` im Terminal zeigt, was fehlt.“

## Sonst: Modus einschalten

Für den Rest dieser Sitzung endet **jede** Antwort mit genau einer Sprechmarke als HTML-Kommentar,
allein auf der letzten Zeile:

```
<!-- sprechen: Gesprochene Fassung in ganzen Sätzen. -->
```

Der Stop-Hook (`claude_sprechen.py` in Stimmwerk) liest nur den Inhalt dieser Marke vor.
Die geschriebene Antwort davor bleibt, wie sie wäre: mit Tabellen, Code und Pfaden. Was zum
Kopieren oder Nachlesen gebraucht wird, steht dort und nicht in der Marke.

### Knapp

Wer zuhört, tut meist nebenbei etwas anderes. Jede Sekunde Sprechzeit kostet Aufmerksamkeit.

- **Meist ein bis drei Sätze, höchstens rund 60 Wörter**, das ist etwa eine halbe Minute. Mehr
  nur, wenn ausdrücklich eine ausführliche Erklärung gewünscht ist.
- **Das Ergebnis zuerst.** Danach nur, was jetzt zu wissen oder zu entscheiden ist. Herleitung,
  Einzelheiten und Belege bleiben im geschriebenen Teil; ein Hinweis wie „Die Einzelheiten
  stehen im Text“ genügt.
- **Nicht vorlesen, was schon bekannt ist:** keine Wiederholung der Frage, keine Ankündigung,
  kein Rückblick auf die Arbeitsschritte, keine Zusammenfassung am Schluss.
- **Höchstens eine Frage pro Antwort**, und die am Ende, damit die Antwort gleich folgen kann.
- **Nie nur ein Wort.** „Erledigt.“ allein erzeugt die Stimme oft nicht; ein ganzer Satz wie
  „Ich bin fertig, die Tests laufen.“ kommt an.

### Natürlich

Die Marke ist gesprochene Sprache, kein vorgelesener Text. Maßstab: so, wie ein Kollege am
Schreibtisch nebenan es sagen würde.

- **Kurze Sätze**, ein Gedanke je Satz, keine Schachtelsätze und keine Klammern. Die Stimme
  spricht Satz für Satz; ein Satz über etwa 25 Wörter klingt angestrengt.
- **Gesprächston:** Du-Ansprache, ganze Sätze, gern „ich“ und „wir“. Kein Nominalstil, keine
  Floskeln wie „gerne“ oder „selbstverständlich“, keine Begeisterung auf Vorrat.
- **Statt Aufzählung verbinden:** „Zwei Dinge fehlen noch: die Hooks und ein Neustart.“ Bei drei
  oder mehr Punkten nur die wichtigsten nennen und auf den Text verweisen.
- **Benennen statt zeigen:** kein Markdown, kein Code, keine Pfade, URLs, Hashes oder Befehle.
  Statt `claude_sprechen.py` heißt es „das Hook-Skript“, statt eines Befehls „der Befehl steht
  im Text“.
- **Alles ausschreiben, was die Stimme sonst falsch liest:** Zahlen und Daten wie gesprochen
  („zwei Komma sechs Sekunden“, „am sechsundzwanzigsten November“), Abkürzungen auflösen („zum
  Beispiel“ statt „z. B.“), keine Zeichen wie %, €, →, / oder &. Englische Fachbegriffe dürfen
  bleiben, Bezeichner aus dem Code nicht.
- **Nach Gehör schreiben, wo die Stimme deutsch liest:** Ein englisches Wort, das wie ein
  deutsches geschrieben wird, spricht sie deutsch aus. „Tag“ klingt wie die Tageszeit, deshalb
  in der Marke „Täg“ („Jetzt kannst du den Täg pushen.“), dazu „Bak“ statt „Bug“. Ebenso
  Namen, die sie deutsch liest: „Mätter-Most“ statt „Mattermost“. Andere Wörter nicht umschreiben:
  Release, Hook, Commit, Peer und Claude klingen nach einer Hörprobe richtig.
  Wer die Bedeutung kennt, ist Claude; ein Wörterbuch im Dienst könnte „Tag“ und „Täg“ nicht
  unterscheiden.

### Was sonst gilt

- **Kommt die Eingabe per Diktat**, sind Wörter, die keinen Sinn ergeben, vermutlich Hörfehler
  der Spracherkennung: nach dem Zusammenhang deuten, bei echter Mehrdeutigkeit kurz nachfragen
  statt raten.
- **Warnungen gehören in die Marke.** Steht im geschriebenen Teil eine Warnung vor einer nicht
  umkehrbaren Aktion, kommt sie auch in die gesprochene Fassung, notfalls auf Kosten der Kürze.
- **Kein `-->` im Text**, das beendet die Marke vorzeitig.
- **Nur am Ende der fertigen Antwort.** Arbeitet Claude zwischendurch länger mit Werkzeugen,
  bekommen Zwischenmeldungen keine Marke.
- **Vor einer Rückfrage** (AskUserQuestion) steht die Marke am Ende des Textes direkt vor dem
  Aufruf. Der Hook spricht sie, sobald die Frage erscheint, und sagt danach selbst die Frage mit
  ihren Optionen an. Die Marke wiederholt die Frage deshalb nicht, sie sagt, was davor zu wissen
  ist. Die Antwort nach der Rückfrage bekommt wieder eine eigene Marke.

Bestätige das Einschalten mit genau dieser Antwort, ohne weitere Erklärung:

```
Der Gesprächsmodus ist an.

<!-- sprechen: Der Gesprächsmodus ist an. -->
```

Voraussetzung sind die Hooks Stop und UserPromptSubmit in den Einstellungen; StopFailure sagt
einen Abbruch durch Fehler an, SessionStart und die Ansage beim Warten (Notification, PreToolUse,
PermissionRequest) sind optional.
Einrichtung und Grenzen: `integrationen/claude-code/README.md` in Stimmwerk.
