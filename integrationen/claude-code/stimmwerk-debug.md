---
description: "Fehlersuche, wenn die Stimme von Stimmwerk still bleibt: prüft Stummschalter, Mikrofonpause, Ausgabe und Sprechdienst, startet einen hängenden Dienst neu und nennt die Ursache in einem Satz."
argument-hint: "[was auffiel, etwa „seit 23:54 kommt nichts“]"
disable-model-invocation: true
---

# Stimmwerk spricht nicht

Der Aufruf ist der Auftrag für diese Fehlersuche samt Neustart eines hängenden Dienstes. Sofort
beginnen, nicht zurückfragen. `$ARGUMENTS` beschreibt, was auffiel; ohne Angabe geht es um die
letzten Minuten.

Schritt 1 und 2 lesen nur. Geändert wird erst in Schritt 3, und nur, wenn der Dienst wirklich
hängt.

## 1. Lesen

`<REPO>` ist der Ordner von Stimmwerk. Diese Datei liegt dort unter
`integrationen/claude-code/stimmwerk-debug.md`; `readlink -f ~/.claude/commands/stimmwerk-debug.md`
liefert das Ziel, `<REPO>` ist der Teil davor. Ist die Datei eine Kopie, steht `<REPO>` in
`~/.claude/settings.json` im Stop-Hook, vor `/integrationen/claude-code/claude_sprechen.py`.

Beides zugleich aufrufen. `pruefen` fragt auch die anderen Geräte und dauert einige Sekunden:

```bash
python3 <REPO>/integrationen/claude-code/claude_sprechen.py pruefen
```

```bash
<REPO>/sprechen.sh --status; tail -n 400 ~/Library/Logs/stimmwerk/sprechdienst.log | grep -E '^[0-9:]{8} ' | tail -n 25 | cut -c1-700
```

Unter Linux steht das Protokoll in `~/.local/state/stimmwerk/sprechdienst.log`. Nur wenn die Tabelle
unten auf das Ausgabegerät oder seine Lautstärke zeigt, unter macOS dazu:

```bash
osascript -e 'get volume settings'; system_profiler SPAudioDataType | grep -B 8 'Default Output Device: Yes'
```

`missing value` heißt, das Gerät regelt seine Lautstärke selbst.

## 2. Ursache bestimmen

Von oben nach unten, die erste zutreffende Zeile gilt. Weitere Funde im Bericht nennen.

| Zeichen | Ursache | Was tun |
|---|---|---|
| `Rechnen` mit `FEHLER: Dienst mit Fehler` | Der Dienst kann nicht sprechen, der Text dahinter sagt, warum | Meldung nennen. Der nächste Auftrag startet ihn neu. Bei `No Metal device` startete er in einer Sandbox: Schritt 3b |
| `Ausgabe` mit `Core Audio antwortet seit … nicht`, `"core_audio"` nennt `"haengt": true` | Core Audio hängt; andere Geräte bekommen ihre Antworten weiter | Den Dienst nicht neu starten, das hilft nicht. Weiter mit „Core Audio hängt“ unter Schritt 4 |
| `Rechnen` mit `keine Antwort`, oder `"stillstand"` ist nicht `null`, oder `"ausgabe"` nennt `"haengt": true` | Der Dienst hängt | Schritt 3 |
| `Eingang` im Protokoll, aber seit über einer Minute keine Zeile `Auftrag` dazu, `"spricht": true` und das Mikrofon frei | Der Dienst hängt, ohne es zu melden (älterer Stand) | `--status` nach 10 s noch einmal; ist es unverändert, Schritt 3 |
| `Ausgabe` mit `Tonausgabe gestört` | Das Ausgabegerät fehlt oder öffnet nicht | Gerät nennen; ist es wieder da, Schritt 3b |
| `Stumm` nennt dieses Gerät | Global stumm geschaltet | Nicht aufheben, `/sprechen laut` nennen |
| `Stumm` nennt das Projekt oder ein Solo ohne dieses Projekt | Dieses Projekt schweigt | Nicht aufheben, `/sprechen laut projekt` oder `/sprechen solo aus` nennen |
| `Mikrofon` mit `angehalten` | Ein Programm nimmt auf, der Dienst wartet | Programm nennen; die Antwort kommt danach |
| `Rechnen` mit `von Hand angehalten`, `"pause"` ist nicht `null` | Jemand hat die Pause eingeschaltet | Nicht aufheben, „Weiter“ im Menü der App oder `taste-pause` nennen; sie endet spätestens nach 30 Minuten |
| `Kopfhörer` mit `bleibt alles still`, letzte Zeile `Auftrag` mit `"grund": "still"` | „Nur mit Kopfhörer sprechen“ ist an, und die Ausgabe ist keiner | Nicht aufheben. Das Gerät nennen, dazu `kopfhoerer aus`; ist es doch ein Kopfhörer, `kopfhoerer geraet-an` |
| `Lautstärke` mit 0 % | Der Regler von Stimmwerk steht auf null | `lautstaerke 100` nennen |
| `Hooks` mit `FEHLER` | Die Antwort erreicht den Dienst nicht | Fehlende Einträge nennen, `eintragen` vorschlagen |
| `Gerät` nennt für dieses Gerät eine Leerlaufzeit, bei der es nicht spräche, oder ein anderes Gerät ist aktiver | Die Antwort ging an ein anderes Gerät | Gerät nennen |
| Letzte Zeile `Auftrag` mit `"grund": "fertig"` und `audio_s` über 0 | Der Dienst hat gespielt, der Ton ging danach verloren | Ausgabegerät (`ausgabe` in der Zeile) gegen das Standardgerät halten, Lautstärke des Systems, dann ein Programm wie SoundSource, das den Ton umleitet |
| `Rechnen` mit `Dienst aus` und keine Zeile `Eingang` aus der fraglichen Zeit | Es kam kein Auftrag an | Ist die Sitzung im Gesprächsmodus? `/sprechen` nennen |

`Ausgabe` mit `hat sich selbst neu gestartet` ist kein Fehler: Der Dienst hing und hat sich
erholt. War das zur fraglichen Zeit, ist es die Ursache; der Mitschnitt steht in der Zeile.

## 3. Hängender Dienst

Ein Dienst, der den Hänger meldet, startet sich nach rund 10 s selbst neu und spricht, was wartet.
Nennt `"stillstand"` weniger als 20 s, einmal 15 s warten und den Status erneut lesen. Ist er
danach frei, weiter mit Schritt 4.

**a) Mitschnitt sichern**, bevor der Prozess weg ist (macOS). Nach dem Neustart ist die Ursache
nicht mehr zu finden:

```bash
D=~/Library/Logs/stimmwerk; PID=$(python3 -c 'import json,os; print(json.load(open(os.path.expanduser("~/Library/Caches/stimmwerk/sprechdienst.zustand")))["pid"])') && ps -p "$PID" -o command= | grep -q 'sprechdienst.py --dienst' && sample "$PID" 2 -file "$D/haenger_$(date +%Y-%m-%d_%H%M%S).txt" >/dev/null 2>&1; ls -t "$D" | grep '^haenger' | head -n 1
```

Kommt nichts, ohne Mitschnitt weitermachen und das im Bericht sagen.

**b) Neu starten.** Der Befehl bittet den Dienst zuerst und beendet ihn sonst hart, erst mit
SIGTERM, dann mit SIGKILL; das dauert bis zu 20 s. Aufträge, die warteten, gehen dabei verloren.

```bash
<REPO>/sprechen.sh --beenden; echo "Exit $?"
```

Exit 1 heißt: Der Dienst läuft noch. Dann nicht selbst nach Prozessen suchen und sie beenden,
sondern die Meldung zitieren.

## 4. Probesatz

Nur nach Schritt 3, und nicht, solange dieses Gerät stumm ist. Der Aufruf startet den Dienst; das
Laden dauert einige Sekunden:

```bash
<REPO>/sprechen.sh --warten -t 1.0 "Die Stimme ist wieder da."
```

Scheitert das in einer Sandbox (`No Metal device`), den Befehl für das Terminal nennen. In der
Ausgabe müssen `"abgebrochen": false` und `audio_s` über 0 stehen. Das belegt, dass der Ton am
Gerät ankam, nicht, dass jemand ihn gehört hat. Bleibt der Dienst wieder hängen, nicht noch einmal
neu starten: Dann dürfte Core Audio selbst hängen.

**Core Audio hängt.** Neu starten kann es nur der Nutzer, Claude führt keinen dieser Befehle aus. Der
Bericht nennt sie in dieser Reihenfolge:

1. Nachsehen, ob macOS auf eine Erlaubnis wartet, etwa für das Mikrofon. Core Audio kann auch darauf
   warten.
2. In der Mac-App im Menü „Core Audio neu starten …“, oder im Terminal `sudo killall coreaudiod`.
   Beides kappt laufende Anrufe und Aufnahmen.
3. Nur wenn die Meldung danach bleibt: `sudo killall -9 coreaudiod`.

Danach spricht der Dienst von selbst weiter. Meldet er keinen Hänger mehr und es bleibt trotzdem
still, SoundSource oder ein ähnliches Programm neu starten.

## 5. Berichten

Der erste Satz nennt die Ursache: „Die Stimme schwieg, weil …“. Ist sie nur wahrscheinlich, steht
„dürfte“ da. Danach knapp, was geändert wurde (Neustart, sonst nichts), wo der Mitschnitt liegt und
was der Nutzer selbst tun kann. Passt keine Zeile der Tabelle, das sagen und die auffälligste Zeile
aus `pruefen` oder dem Protokoll zitieren.

Mitschnitt und Protokoll nennen Pfade und Programme dieses Rechners. Sie bleiben dort liegen und
kommen in kein Repository.
