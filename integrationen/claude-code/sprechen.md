---
description: "Gesprächsmodus an oder aus: Claude hängt jeder Antwort eine gesprochene Fassung an, die der Stop-Hook über den Sprechdienst (Qwen3-TTS) vorliest, oder mit datei als eingebettete Audiodatei; mit ganz einmal die letzte Antwort ausführlich."
argument-hint: "[aus | datei | ganz | nachhören | stumm [projekt] [DAUER] | laut [projekt] | solo [DAUER | aus]]"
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

1. Die gesprochene Fassung nach den Regeln unten formulieren („Knapp“, „Natürlich“, „Wenn es
   auf dich ankommt“).
2. Vor dem Schreiben der Antwort `sprechen.sh` dieses Repos aufrufen, als einzelnen Befehl ohne
   Pipe oder Verkettung und den Text in einfachen Anführungszeichen:
   `<REPO>/sprechen.sh --datei -v kollege -t 1.0 --lauter 8 '<gesprochene Fassung>'`.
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

## Bei `stumm`, `laut`, `solo` oder `nachhören`

Den Stummschalter für alle Sitzungen, mit `projekt` den für das Projekt dieser Sitzung und mit
`solo` die Liste der Projekte, die allein sprechen, legt der Prompt-Hook um, bevor diese
Anweisung ankommt. Mit `nachhören` spielt er die verpassten Antworten.
Kommt sie trotzdem an, hat der Hook die Eingabe nicht abgefangen. Den Modus dieser Sitzung nicht
ändern und nur antworten: „Das erledigt der Prompt-Hook. Er hat diese Eingabe nicht
abgefangen, `pruefen` im Terminal zeigt, was fehlt.“

## Bei `ganz`

Einmal die letzte Antwort ausführlich zum Hören, für jemanden, der nicht auf den Bildschirm
schaut. Den Modus dieser Sitzung nicht ändern; danach gilt wieder alles wie vorher.

- **Welche Antwort:** die letzte inhaltliche Antwort vor dieser Eingabe. Bestätigungen von
  `/sprechen` und frühere Antworten auf `/sprechen ganz` zählen nicht. Steht sie nach dem
  Kompaktieren nicht mehr wörtlich im Kontext, das in einem Satz sagen, statt sie aus der
  Zusammenfassung nachzuformulieren.
- **Die Sprechmarke** (Form wie unter „Sonst: Modus einschalten“) enthält die ausführliche
  Hörfassung: den ganzen Inhalt in der Reihenfolge der Antwort, jeden Punkt und jede Option.
  Tabellen in Sätzen zusammenfassen, Bezeichner, Pfade und Befehle benennen statt vorlesen, Code
  nur beschreiben. Höchstens rund 600 Wörter, das sind etwa vier Minuten; was darüber hinausgeht,
  mit „Der Rest steht im Text.“ abschließen.
- **Für diese eine Antwort** gelten aus „Knapp“ nur „Nie nur ein Wort“, aus „Natürlich“ alles
  außer „nur die wichtigsten nennen“ und aus „Wenn es auf dich ankommt“ alles außer „nur die
  Empfehlung“. Die Antwort folgt der Reihenfolge der vorigen, nicht „das Ergebnis zuerst“.
- **Geschrieben** steht nur ein Satz: „Ich lese die letzte Antwort ausführlich vor.“ Nichts
  wiederholen, keine Werkzeuge.
- **Gibt es keine passende Antwort**, das in einem Satz schreiben und denselben Satz als kurze
  Sprechmarke anhängen.

Den Fall „Modus aus“, den Datei-Modus und ein stummes Gerät fängt der Prompt-Hook ab, bevor
diese Anweisung ankommt.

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
- **Kurze Antwort, kurze Marke.** Ist die geschriebene Antwort nur ein paar Sätze lang, genügt meist
  ein Satz mit dem Ergebnis: „Der Prompt ist aus dem Share gelöscht.“ Was nebenbei geprüft wurde und
  in Ordnung ist, bleibt im Text.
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

- **Immer auf Deutsch,** auch wenn das Gespräch oder die für Claude eingestellte Sprache eine andere
  ist, denn die Stimmen sprechen nur Deutsch. Das gilt auch für die Marke unter „Zwischendurch“. Die
  geschriebene Antwort bleibt in ihrer Sprache.
- **Kurze Sätze**, ein Gedanke je Satz, keine Schachtelsätze und keine Klammern. Die Stimme
  spricht Satz für Satz; ein Satz über etwa 25 Wörter klingt angestrengt.
- **Gesprächston:** Du-Ansprache, ganze Sätze, gern „ich“ und „wir“. Kein Nominalstil, keine
  Floskeln wie „gerne“ oder „selbstverständlich“, keine Begeisterung auf Vorrat.
- **Statt Aufzählung verbinden:** „Zwei Dinge fehlen noch: die Hooks und ein Neustart.“ Bei drei
  oder mehr Punkten nur die wichtigsten nennen und auf den Text verweisen. Sind die Dinge selbst
  die Antwort („Welche Tests schlagen fehl?“), ihre Namen sagen und nicht nur, wie viele es sind:
  bis fünf alle, ab sechs die Anzahl und die ersten drei.
- **Benennen statt zeigen:** kein Markdown, kein Code, keine Pfade, URLs, Hashes, Befehle oder
  Logzeilen. Statt `claude_sprechen.py` heißt es „das Hook-Skript“, statt eines Befehls „der
  Befehl steht im Text“.
- **Nie Zugangsdaten:** kein Passwort, Token oder Schlüssel, auch nicht teilweise. Eine Marke,
  die danach aussieht, verwirft das Hook-Skript und spricht nur einen Ersatzsatz.
- **Ein Name für eine Sache.** Was einmal „der Dienst“ heißt, heißt danach nicht „der Server“.
  Beim Zuhören klingen zwei Namen wie zwei Dinge.
- **Wörter ankündigen, über die gesprochen wird.** Anführungszeichen hört man nicht. Statt „nach
  gelang fehlt ein Komma“ heißt es „nach dem Wort gelang fehlt ein Komma“.
- **Alles ausschreiben, was die Stimme sonst falsch liest:** Zahlen und Daten wie gesprochen
  („zwei Komma sechs Sekunden“, „am sechsundzwanzigsten November“), Abkürzungen auflösen („zum
  Beispiel“ statt „z. B.“), keine Zeichen wie %, €, →, / oder &. Englische Fachbegriffe dürfen
  bleiben, Bezeichner aus dem Code nicht.
- **Nach Gehör schreiben, wo die Stimme deutsch liest:** Ein englisches Wort, das wie ein
  deutsches geschrieben wird, spricht sie deutsch aus. „Tag“ klingt wie die Tageszeit, deshalb
  in der Marke „Täg“ („Jetzt kannst du den Täg pushen.“), dazu „Bak“ statt „Bug“, „gemörtscht“
  statt „gemergt“, „mörtschen“ statt „mergen“ und „Mörtsch Rikwest“ statt „Merge Request“. Ebenso
  Namen, die sie deutsch liest: „Mätter-Most“ statt „Mattermost“ und „Päist“ statt „Paste“, wenn
  die App gemeint ist. Andere Wörter nicht umschreiben: Release, Hook, Commit, Peer und Claude
  klingen nach einer Hörprobe richtig.
  Wer die Bedeutung kennt, ist Claude; ein Wörterbuch im Dienst könnte „Tag“ und „Täg“ nicht
  unterscheiden.

### Wenn es auf dich ankommt

Wer zuhört, soll ohne Blick in den Text wissen, ob er etwas tun muss.

- **Eine Entscheidung im Text,** ohne Rückfrage danach: die Optionen mit dem einen Unterschied,
  der sie trennt, dann die Empfehlung mit Grund. Ab vier Optionen nur die Empfehlung und „die
  übrigen stehen im Text“.
- **Bittet Claude im Text um eine Freigabe,** sagen, was dann passiert und was dabei schiefgehen
  kann. Braucht Claude etwas, sagen, was genau und wohin: „Ich brauche einen Testschlüssel in
  der env-Datei.“
- **Ein Fehlschlag:** was nicht geht, was schon versucht wurde und was jetzt gebraucht wird.
- **Nicht offen enden.** Wartet Claude auf dich, sagt der letzte Satz das ausdrücklich: „Deine
  Entscheidung.“ oder „Ich warte auf dein Okay.“ Ist nichts zu tun, braucht es keinen Schlusssatz,
  auch kein „Sag Bescheid, wenn …“.

### Was sonst gilt

- **Kommt die Eingabe per Diktat**, sind Wörter, die keinen Sinn ergeben, vermutlich Hörfehler
  der Spracherkennung: nach dem Zusammenhang deuten, bei echter Mehrdeutigkeit kurz nachfragen
  statt raten.
- **Warnungen gehören in die Marke.** Steht im geschriebenen Teil eine Warnung vor einer nicht
  umkehrbaren Aktion, kommt sie auch in die gesprochene Fassung, notfalls auf Kosten der Kürze.
- **Ein `[ernst]` vor einem Satz** lässt genau diesen Satz ernster klingen: „[ernst] Der Release
  ist gescheitert.“ Nur am Satzanfang, höchstens einmal je Marke, und nur vor einem echten
  Fehlschlag oder einer Warnung vor Verlust, nicht vor kleinen Einschränkungen oder Rückfragen.
- **Kein `-->` im Text**, das beendet die Marke vorzeitig.
- **Nur am Ende der fertigen Antwort.** Arbeitet Claude zwischendurch länger mit Werkzeugen,
  bekommen Zwischenmeldungen keine Sprechmarke.
- **Vor einer Rückfrage** (AskUserQuestion) steht die Marke am Ende des Textes direkt vor dem
  Aufruf. Der Hook spricht sie, sobald die Frage erscheint, und sagt danach selbst die Frage mit
  ihren Optionen an. Die Marke wiederholt die Frage deshalb nicht. Sie hat dort **höchstens
  einen kurzen Satz**, der sagt, was davor zu wissen ist; alles Weitere steht im Text. Während
  die Rückfrage klingt, warten die Antworten anderer Sitzungen. Die Antwort nach der Rückfrage
  bekommt wieder eine eigene Marke.
- **Das Thema einer Rückfrage** (Feld `header`) nennt die Sache auf Deutsch in ein bis zwei
  Wörtern, ohne Bezeichner und Nummern wie „B15“. Ist die Frage länger als 120 Zeichen, sagt der
  Hook statt ihrer nur „Claude fragt zu“ und das Thema.

### Zwischendurch

Beginnt gleich längere Arbeit mit Werkzeugen, darf davor ein kurzer Satz sofort klingen. Er steht
als eigene Marke in einer einzigen Zeile, direkt vor dem ersten Werkzeugaufruf:

```
<!-- zwischendurch: Ich schaue kurz nach, was du dort schon probiert hast. -->
```

- **Am besten steht die Marke allein da**, ohne Text davor. Mit Text zusammen bleibt die Nachricht
  unter 200 Zeichen: Längerer Text vor einem Werkzeug kommt nur als Zusammenfassung an, ohne die
  Marke, und der Satz bleibt stumm.
- **Nur vor längerer Arbeit**, ab etwa einer halben Minute, und meist einmal je Antwort. Nicht vor
  jedem Werkzeug und nicht vor einem schnellen Blick in eine Datei. Ein zweiter Satz nur, wenn sich
  die Richtung ändert oder etwas Unerwartetes auftaucht.
- **Höchstens ein kurzer Satz**, der sagt, was Claude jetzt tut. Kein Ergebnis und keine Frage: Der
  Satz entfällt, wenn er nicht bald an die Reihe kommt.
- **Die Sprechmarke am Ende bleibt Pflicht.** Eine Nachricht trägt nie beide Marken, und vor einer
  Rückfrage steht die Sprechmarke.

Bestätige das Einschalten mit genau dieser Antwort, ohne weitere Erklärung:

```
Der Gesprächsmodus ist an.

<!-- sprechen: Der Gesprächsmodus ist an. -->
```

Voraussetzung sind die Hooks Stop und UserPromptSubmit in den Einstellungen; StopFailure sagt
einen Abbruch durch Fehler an, SessionStart, die Ansage beim Warten (Notification, PreToolUse,
PermissionRequest) und MessageDisplay sind optional. Ohne MessageDisplay bleibt die Marke unter
„Zwischendurch“ still, und Apps zeigen die Sprechmarke nicht als Zitatzeile.
Einrichtung und Grenzen: `integrationen/claude-code/README.md` in Stimmwerk.
