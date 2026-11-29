"""
claude_sprechen.py - Claude-Code-Hooks für gesprochene Antworten über den Sprechdienst

Verbindet Claude Code mit dem Sprechdienst dieses Repos (sprechen.sh). Spricht nur, was
Claude ausdrücklich zum Sprechen markiert, nicht die ganze Antwort: Tabellen, Code und Pfade
lassen sich nicht vorlesen. Die Markierung schreibt Claude im Gesprächsmodus (/sprechen,
siehe sprechen.md daneben) als HTML-Kommentar ans Ende der Antwort:

    <!-- sprechen: Gesprochene Fassung der Antwort in ganzen Sätzen. -->

Usage (als Hook, Eingabe ist das Hook-JSON auf stdin; Einrichtung: README.md daneben):
    .venv/bin/python integrationen/claude-code/claude_sprechen.py stop     Marke sprechen
    .venv/bin/python integrationen/claude-code/claude_sprechen.py prompt   Stoppwort erkennen
    .venv/bin/python integrationen/claude-code/claude_sprechen.py start    Modus von Anfang an
    .venv/bin/python integrationen/claude-code/claude_sprechen.py notification  Ansage beim Warten
    .venv/bin/python integrationen/claude-code/claude_sprechen.py pruefen  Einrichtung prüfen
    python3 integrationen/claude-code/claude_sprechen.py taste-stopp  beenden, was hier klingt
    python3 integrationen/claude-code/claude_sprechen.py nochmal      letzte Antwort hier noch einmal
    python3 integrationen/claude-code/claude_sprechen.py taste-stumm  alle Geräte stumm oder laut
    python3 integrationen/claude-code/claude_sprechen.py datei TEXT   Datei ohne MLX, Ton vom Mac

Was die Hooks tun, wann sie stumm bleiben und wie Fernbetrieb und Gerätewahl zusammenspielen,
steht in README.md daneben; hier nur das Nötigste zum Lesen des Codes:

- Den Modus je Sitzung (an, aus, datei) hält eine Datei unter XDG_RUNTIME_DIR (sonst ~/.cache)
  fest. Der Prompt-Hook schreibt sie bei /sprechen, der SessionStart-Hook beim ersten Start der
  Sitzung, nach einem Fork aus dem Transkript. Ohne Datei gilt das Transkript.
- Stop im Modus an ohne Sprechmarke spricht ERSATZ und schreibt eine Zeile in wiedergabe.log,
  außer die Sitzung pausiert nur (pausiert).
- Notification spricht vor seinem Satz die Marke, die Claude vor einer Rückfrage schrieb
  (offene_marke); was ein Hook gesprochen hat, steht je Sitzung unter gesprochen/, bis der
  Prompt-Hook eine neue Eingabe sieht.
- Stop- und Prompt-Hook geben die session_id als --quelle mit, ein Stopp trifft die eigene
  Sitzung. Ein Stoppwort ohne eigene Ausgabe trifft, was gerade klingt (ausgabe_stoppen).
- Mit SPRECHEN_ENTFERNT oder SPRECHEN_GERAETE läuft die Wiedergabe in einem Hintergrundprozess
  (abspielen), damit der Stop-Hook sofort zurückkehrt. Sperren: wiedergabe.lock hier für die
  Sitzungen dieses Geräts, player.lock auf dem abspielenden Gerät (FERN_PLAYER).
- pruefen ist kein Hook, sondern ein Befehl für das Terminal: Er liest die Hook-Einträge aus
  ~/.claude/settings.json und meldet je Gerät, was fehlt (Exit 1).
- taste-stopp und nochmal sind für Tastenkürzel auf dem Gerät, das spielt: Sie wirken auf
  player.lock und LETZTE_PCM daneben, wo der Dienst läuft auch auf dessen eigene Wiedergabe.
- /sprechen stumm und /sprechen laut (oder taste-stumm) legen die Datei STUMM neben player.lock
  auf diesem Gerät, auf den Geräten der Gerätewahl und dem Mac, der rechnet, an oder löschen
  sie. Wo sie liegt, spielt nichts (SPERRE_PY, FERN_PLAYER, abspielen, sprechen_lassen, dazu
  der Dienst selbst, sprechdienst.py); der Modus der Sitzungen bleibt, wie er war.

Einstellungen über Umgebungsvariablen oder je Gerät in ~/.config/stimmwerk/sprechen.conf
(XDG_CONFIG_HOME, eine Zeile NAME=WERT je Variable, außer SPRECHEN_AUS); die Umgebung gilt vor
der Datei (konfig_anwenden):
    SPRECHEN_STIMME  Stimme aus stimmen/ (Standard: marketing, ein ruhiger Gesprächston)
    SPRECHEN_STIMMEN  eigene Stimme je Projekt, Paare Projekt=Stimme durch Leerzeichen getrennt
                     ("stimmwerk=dozent notizen=erzaehler"); Projekt ist der Ordnername wie bei
                     der Ansage, ohne Paar gilt SPRECHEN_STIMME (projekt_stimme)
    SPRECHEN_ANSAGE  0: kein „Aus <Projekt>.“ beim Wechsel der Sitzung (Standard: Ansage an)
    SPRECHEN_TEMPO   Sprechtempo 0.5 bis 2.0 (Standard: 1.1)
    SPRECHEN_LAUTER  Anhebung in dB, 0 bis 15 (Standard: 8). Die Stimmen liegen bei rund
                     -21 LUFS; 8 dB mit Limiter bringen sie auf rund -14 LUFS, so laut wie
                     Musik bei Streamingdiensten, damit sie daneben hörbar bleiben.
    SPRECHEN_UNTERBRECHEN  1: jede neue Eingabe bricht die laufende Ausgabe ab (bis v0.6.1
                     das Verhalten ohne Einstellung)
    SPRECHEN_AUS     1: alle Hooks tun nichts, für Dienste, die Claude ohne Nutzer starten
                     (Bots, zeitgesteuerte Läufe) und dabei die Einstellungen des Nutzers laden.
                     Kein Modus von Anfang an, kein Ton, kein Stoppwort; die Eingabe geht
                     unverändert an Claude
    SPRECHEN_ENTFERNT       ssh-Ziel eines Macs, der rechnet (sprechen.sh --liefern); der Ton
                            spielt hier
    SPRECHEN_ENTFERNT_REPO  Ort dieses Repos dort (Standard: derselbe Pfad unter ~ wie hier)
    SPRECHEN_PLAYER         Player-Befehl, der 16-Bit-PCM (24 kHz, mono) von stdin spielt
                            (Standard: der erste aus PLAYER)
    SPRECHEN_GERAETE   ssh-Ziele oder "hier", durch Leerzeichen getrennt; der Ton spielt auf
                       dem zuletzt benutzten. Das Stoppwort liest die Variable aus dem Stop-Hook
                       in settings.json, wenn der Prompt-Hook sie nicht hat
    SPRECHEN_LEERLAUF  Sekunden; ist jedes Gerät länger unbenutzt, bleibt die Antwort stumm
                       (Standard: 1800)
    SPRECHDIENST_LEERLAUF  Sekunden ohne Auftrag, nach denen der Sprechdienst auf diesem Gerät
                       endet (Standard: 1200, mindestens 60); liest der Dienst selbst

Hooks laufen außerhalb einer Bash-Sandbox; nur dort stehen Metal und Audio zur Verfügung.
Fehler gehen nach stderr und brechen die Sitzung nie ab (Exit 0). Nur Standardbibliothek.
"""

# Ein Hook-Eintrag mit dem System-Python (3.9 auf macOS) scheiterte sonst schon beim
# Laden an "str | None"; das Skript selbst braucht nur die Standardbibliothek
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import logging
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
# SessionStart: der Abschnitt von sprechen.md, den /sprechen ohne Argument lädt, ohne die
# Bestätigung; so bleibt sprechen.md die einzige Quelle der Regeln
COMMAND = Path(__file__).resolve().parent / "sprechen.md"
EINSCHALTEN = "## Sonst: Modus einschalten"
BESTAETIGEN = "Bestätige das Einschalten"
START_KENNUNG = "Der Gesprächsmodus ist in dieser Sitzung von Anfang an eingeschaltet"
VORSPANN = (START_KENNUNG + " (SessionStart-Hook von Stimmwerk), ohne Bestätigung. "
            "/sprechen aus schaltet ihn ab, /sprechen datei auf Audiodateien um. "
            "Bis dahin gilt:\n\n")
# Nach dem Kompaktieren im Datei-Modus: der Abschnitt „Bei datei“ statt der Regeln für Ton.
# Ohne START_KENNUNG, sonst läse modus() den Kontext im Transkript als „an“
DATEI_ABSCHNITT = "## Bei `datei`"
DATEI_BESTAETIGEN = "Bestätige mit genau dieser Antwort"
# Der Abschnitt verweist auf die Regeln „Knapp“ und „Natürlich“ weiter unten; die kommen mit
KNAPP = "### Knapp"
WAS_SONST = "### Was sonst gilt"
VORSPANN_DATEI = ("Der Gesprächsmodus dieser Sitzung steht auf Datei (/sprechen datei, vom "
                  "Hook von Stimmwerk festgehalten), ohne Bestätigung. /sprechen "
                  "schaltet auf Ton, /sprechen aus ab. Bis dahin gilt:\n\n")
# Der Prompt-Hook bekommt die Eingabe so, wie sie getippt wurde (Hook-Doku, UserPromptSubmit)
SPRECHEN_EINGABE = re.compile(r"\s*/sprechen(?:\s+(.*))?\Z", re.DOTALL)
# /sprechen stumm und laut: Stummschalter für alle Sitzungen, der Prompt-Hook erledigt sie
SCHALTER = ("stumm", "laut")
# Sekunden; ältere Dateien unter modus/ und gesprochen/ räumt das nächste Schreiben dort weg
MODUS_HALTEN = 30 * 24 * 3600
# Notification: ein fester Satz je Typ. idle_prompt fehlt mit Absicht: Er kommt rund 60 s nach
# jeder Antwort, die der Stop-Hook gerade gesprochen hat
HINWEISE = {
    "permission_prompt": "Claude wartet auf deine Freigabe.",
    "elicitation_dialog": "Claude wartet auf deine Eingabe.",
    "elicitation_url_dialog": "Claude wartet auf deine Eingabe.",
}
# Eine Rückfrage von Claude kommt in Oberflächen auf Basis des Agent SDK als permission_prompt mit
# "Claude needs your permission to use AskUserQuestion" (gemessen am 27.11.2026 in T3 Code)
RUECKFRAGE = "Claude hat eine Frage an dich."
# Vor einer Rückfrage oder Freigabe steht die Antwort samt Marke oft schon im Text, der Zug endet
# aber erst danach. Der Notification-Hook spricht sie deshalb vor seinem Satz (offene_marke) und
# hält fest, was er sprach, damit der Stop-Hook es nicht wiederholt. Gelesen wird das Ende des
# Transkripts; eine Antwort samt Werkzeugaufrufen seit der letzten Eingabe passt hinein
ZUG_FENSTER = 2 * 1024 * 1024  # Bytes
GESPROCHEN_HINWEIS = "hinweis"
GESPROCHEN_STOP = "stop"
# Stop im Gesprächsmodus ohne Sprechmarke; sonst bliebe offen, ob Claude noch arbeitet
ERSATZ = "Fertig, die Antwort steht im Text."
# So steht ein /sprechen-Aufruf im Transkript (gelesen am 27.11.2026, Claude Code 2.1.332)
SPRECHEN_COMMAND = "<command-name>/sprechen</command-name>"
COMMAND_ARGS = re.compile(r"<command-args>(.*?)</command-args>", re.DOTALL)
# Uhrzeit in jeder Zeile: wiedergabe.log sammelt Meldungen mehrerer Hintergrundprozesse
LOG_FORMAT = "%(asctime)s claude_sprechen: %(message)s"
LOG_ZEIT = "%Y-%m-%d %H:%M:%S"
# "speak" ist die Marke von voicemill, dem englischen Port. Wer mit diesen Hooks an dessen Code
# arbeitet, liest sie dort ueberall, und Claude uebernimmt sie dann oft (29.11.2026: 20 von 52).
MARKE = re.compile(r"<!--\s*(?:sprechen|speak)\s*:(.*?)-->", re.DOTALL | re.IGNORECASE)
STIMME = "marketing"
TEMPO = "1.1"
LAUTER = "8"
TIMEOUT = 30  # Sekunden; sprechen.sh kehrt nach dem Annehmen des Auftrags zurück
# Fernbetrieb: Der Prompt-Hook hat 10 s; ssh darf ihn nicht aufbrauchen, wenn der Mac schläft
# ServerAlive: Schläft ein Gerät mitten in der Wiedergabe ein, gibt ssh nach etwa 15 s auf. Sonst
# wartete es ohne Ende und hielte die Sperre, und jede spätere Antwort dieses Geräts bliebe stumm
SSH_OPTIONEN = ["-o", "BatchMode=yes", "-o", "ConnectTimeout=4",
                "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=3"]
STOPP_TIMEOUT = 8
TASTE_QUELLE = "tastenkuerzel"  # spricht nie, siehe taste_stopp
# Obergrenze einer Wiedergabe, falls trotzdem etwas hängt: Grundzeit für Warteschlange und
# Modellstart, dazu reichlich Zeit je Zeichen (die Stimme spricht rund 15 Zeichen je Sekunde)
OBERGRENZE_GRUND = 120
OBERGRENZE_JE_ZEICHEN = 0.25
NACHLAUF = 10  # Sekunden, die der Rechenteil nach dem Ende des Players noch bekommt
# Eine Eingabe, die nur aus einem dieser Wörter besteht, beendet die Ausgabe der Sitzung.
# „Stopp“ fehlt mit Absicht: Damit hält man oft Claude selbst an, etwa in T3 Code während
# einer laufenden Antwort, und das Wort soll dann bei Claude ankommen
STOPPWORTE = {"psst", "pst", "still", "ruhe"}
# Format von sprechen.sh --liefern
PLAYER = [
    ["paplay", "--raw", "--rate=24000", "--channels=1", "--format=s16le"],
    ["pw-play", "--raw", "--rate", "24000", "--channels", "1", "--format", "s16", "-"],
    ["aplay", "-q", "-t", "raw", "-f", "S16_LE", "-r", "24000", "-c", "1"],
    # Nur macOS: ffmpeg direkt über AudioToolbox. ffplay verwirft dort den Anfang eines Stroms,
    # der erst nach und nach kommt (gemessen am 27.11.2026: die ersten Wörter fehlten)
    ["ffmpeg", "-v", "error", "-f", "s16le", "-ar", "24000", "-ac", "1", "-i", "-",
     "-f", "audiotoolbox", "-"],
    ["ffplay", "-nodisp", "-nostats", "-autoexit", "-loglevel", "error",
     "-f", "s16le", "-ar", "24000", "-ch_layout", "mono", "-"],
]
NUR_MACOS = "audiotoolbox"
# Player über sounddevice mit dem Python des Kerns, nach den übrigen: Auf einem Mac ohne
# Homebrew, etwa nur mit der App, gibt es weder ffmpeg noch ffplay. Blockierendes Schreiben,
# kein Rückruf. Ohne Semikolon und ohne einfaches Anführungszeichen, weil SPIELER_WAHL ihn in
# einfachen Anführungszeichen an sh gibt und FERN_PLAYER_NAME bis zum nächsten Semikolon liest
SD_PLAYER_PY = (
    "import sys\n"
    "import sounddevice as sd\n"
    "rest = b\"\"\n"
    "with sd.RawOutputStream(samplerate=24000, channels=1, dtype=\"int16\") as strom:\n"
    "    while teil := sys.stdin.buffer.read(4800):\n"
    "        teil = rest + teil\n"
    "        ganz = len(teil) // 2 * 2\n"
    "        rest = teil[ganz:]\n"
    "        strom.write(teil[:ganz])\n")
# Python der App an ihrem Standardort, für ein Gerät, das über ssh abspielt
APP_PYTHON = "/Applications/Stimmwerk.app/Contents/Resources/python/bin/python3"
# Gerätewahl: "hier" ist dieses Gerät, alles andere ein ssh-Ziel
HIER = "hier"
LEERLAUF_MAX = 1800
ERKENNUNG_TIMEOUT = 6
# Sekunden seit der letzten Eingabe, als Shell-Befehl für das Gerät selbst. Über ssh fehlt die
# Session-Bus-Adresse, unter /run/user/<uid>/bus liegt sie bei systemd-Sitzungen
LEERLAUF = (
    "if command -v ioreg >/dev/null 2>&1; then "
    "ioreg -c IOHIDSystem | awk '/HIDIdleTime/ {print int($NF/1000000000); exit}'; "
    'else DBUS_SESSION_BUS_ADDRESS="${DBUS_SESSION_BUS_ADDRESS:-unix:path=/run/user/$(id -u)/bus}" '
    "gdbus call --session --dest org.gnome.Mutter.IdleMonitor "
    "--object-path /org/gnome/Mutter/IdleMonitor/Core "
    "--method org.gnome.Mutter.IdleMonitor.GetIdletime | awk '{print int($2/1000)}'; fi")
# Player auf einem anderen Gerät; über ssh fehlt Homebrew im PATH
FERN_BIN = ":/opt/homebrew/bin:/usr/local/bin"
FERN_PATH = f'PATH="$PATH{FERN_BIN}"; '
# Datei-Modus ohne MLX (datei): Frist der Ablage wie DATEI_ALTER im Dienst
DATEI_ALTER = 7 * 24 * 3600  # Sekunden
SPIELER_WAHL = (
    "if command -v paplay >/dev/null 2>&1; then "
    "exec paplay --raw --rate=24000 --channels=1 --format=s16le; "
    'elif [ "$(uname)" = Darwin ] && command -v ffmpeg >/dev/null 2>&1; then '
    "exec ffmpeg -v error -f s16le -ar 24000 -ac 1 -i - -f audiotoolbox -; "
    "elif command -v ffplay >/dev/null 2>&1; then "
    "exec ffplay -nodisp -nostats -autoexit -loglevel error -f s16le -ar 24000 -ch_layout mono -; "
    f"elif [ -x {shlex.quote(APP_PYTHON)} ]; then "
    f"exec {shlex.quote(APP_PYTHON)} -I -B -c '{SD_PLAYER_PY}'; "
    "else echo 'kein Player (paplay, ffmpeg, ffplay, Stimmwerk.app)' >&2; exit 127; fi")
# Sperre auf dem Gerät, das spielt: Antworten mehrerer Rechner, die dort landen, klängen sonst
# übereinander. Mehrere Rechner rechnen zwar auf demselben Mac, nacheinander; die Puffer von
# ssh fassen aber bis zu zwei MB, rund 40 Sekunden Ton. macOS hat kein flock(1), deshalb
# Python. Gesperrt wird erst, wenn Ton ankommt: Ein Player, der auf einen noch nicht
# gerechneten Auftrag wartet, hielte sonst die Sperre, während der Mac den Auftrag davor nicht
# loswird. Der Halter gibt die Sperre mit dem Ende des Players frei; die Datei nennt seine PID
# und den Beginn für das Stoppwort. Gewartet wird in Runden statt blockierend: Ist ssh
# fort (Stopp beim Warten), wechselt der Elternprozess, und der Wartende endet sofort still.
# Reißt die Verbindung ohne Abbau ab (Gerät schlief ein), wartet der Player ohne Ende auf
# Ton, und sshd merkt es erst nach Stunden; ein Halter älter als SPERRE_ALTER gilt deshalb als
# hängend und wird beendet. Ohne Sperrdatei spielt der Player ohne Sperre.
# Der Sprechdienst nimmt dieselbe Sperre, solange er selbst abspielt (sprechdienst.py, SPERRE).
# Statt einer PID steht dann ein Wort in der Datei: int() scheitert daran, und weder das Warten
# hier noch STOPP_PY beenden den Dienst. Was er spielt, stoppt der Hook über dessen Socket.
# Mit Sperre ist der Player ein Kind, und der Halter schreibt den Ton neben der Sperrdatei mit
# (LETZTE_PCM, auch abgebrochen): „Nochmal“ spielt ihn auf dem Gerät, das ihn gespielt hat.
# Liest der Halter eine Datei, ist das „Nochmal“, und er schreibt nicht mit: Ein Stopp
# mittendrin kürzte sonst die letzte Antwort. Ein SIGTERM an den Halter (Stoppwort,
# Tastenkürzel, hängender Halter) beendet auch den Player, ebenso das Ende des Elternprozesses
# (Stoppwort der eigenen Sitzung, ssh fort): Sonst spielte der Player noch die Puffer von
# Halter und Pipe aus, länger als einst mit exec
# Liegt STUMM neben der Sperrdatei, endet der Halter mit STUMM_RC, sobald er die Sperre hat,
# und der Player startet nicht (Stummschalter, stumm_schalten)
SPERRE_DATEI = "$HOME/.cache/stimmwerk/player.lock"
LETZTE_PCM = "letzte.pcm"
STUMM = "stumm"
STUMM_RC = 75  # kein Fehler des Players, abspielen meldet es als stumm
SPERRE_ALTER = 600  # Sekunden; eine gesprochene Antwort dauert selten eine Minute
SPERRE_PY = (
    "import fcntl, os, select, sys, time\n"
    "eltern = os.getppid()\n"
    "select.select([0], [], [])\n"
    "try:\n"
    "    os.makedirs(os.path.dirname(sys.argv[1]), exist_ok=True)\n"
    "    f = open(sys.argv[1], 'a+')\n"
    "except OSError:\n"
    "    f = None\n"
    "while f is not None:\n"
    "    try:\n"
    "        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)\n"
    "        break\n"
    "    except OSError:\n"
    "        pass\n"
    "    if os.getppid() != eltern or eltern == 1:\n"
    "        sys.exit(0)\n"
    "    try:\n"
    "        f.seek(0)\n"
    "        pid, seit = f.read().split()[:2]\n"
    f"        if time.time() - float(seit) > {SPERRE_ALTER}:\n"
    "            os.kill(int(pid), 15)\n"
    "    except (OSError, ValueError):\n"
    "        pass\n"
    "    time.sleep(0.2)\n"
    "if os.getppid() != eltern or eltern == 1:\n"
    "    sys.exit(0)\n"
    f"if os.path.exists(os.path.join(os.path.dirname(sys.argv[1]), {STUMM!r})):\n"
    f"    sys.exit({STUMM_RC})\n"
    "if f is None:\n"
    "    os.execvp(sys.argv[2], sys.argv[2:])\n"
    "f.seek(0); f.truncate(); f.write('%d %d' % (os.getpid(), time.time())); f.flush()\n"
    "import signal, stat, subprocess, threading\n"
    "def ende(*_):\n"
    "    raise SystemExit(143)\n"
    "signal.signal(signal.SIGTERM, ende)\n"
    "def wache():\n"
    "    while os.getppid() == eltern:\n"
    "        time.sleep(0.2)\n"
    "    signal.pthread_kill(threading.main_thread().ident, signal.SIGTERM)\n"
    "threading.Thread(target=wache, daemon=True).start()\n"
    f"ton = os.path.join(os.path.dirname(sys.argv[1]), {LETZTE_PCM!r})\n"
    "neu = '%s.%d' % (ton, os.getpid())\n"
    "aus = kind = None\n"
    "rc = 0\n"
    "try:\n"
    "    if not stat.S_ISREG(os.fstat(0).st_mode):\n"
    "        try:\n"
    "            aus = open(neu, 'wb')\n"
    "        except OSError:\n"
    "            pass\n"
    "    kind = subprocess.Popen(sys.argv[2:], stdin=subprocess.PIPE)\n"
    "    try:\n"
    "        while True:\n"
    "            block = os.read(0, 65536)\n"
    "            if not block:\n"
    "                break\n"
    "            if aus is not None:\n"
    "                aus.write(block)\n"
    "            kind.stdin.write(block)\n"
    "            kind.stdin.flush()\n"
    "        kind.stdin.close()\n"
    "    except BrokenPipeError:\n"
    "        pass\n"
    "    rc = kind.wait()\n"
    "except SystemExit as e:\n"
    "    if kind is not None:\n"
    "        kind.terminate()\n"
    "        kind.wait()\n"
    "        try:\n"
    "            kind.stdin.close()\n"
    "        except OSError:\n"
    "            pass\n"
    "    rc = e.code\n"
    "finally:\n"
    "    signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
    "    if aus is not None:\n"
    "        aus.close()\n"
    "        try:\n"
    "            if os.path.getsize(neu):\n"
    "                os.replace(neu, ton)\n"
    "            else:\n"
    "                os.unlink(neu)\n"
    "        except OSError:\n"
    "            pass\n"
    "sys.exit(rc)\n")
# Unter macOS ohne Command Line Tools ist /usr/bin/python3 nur ein Platzhalter: Er scheitert
# und öffnet bei jedem Aufruf den Dialog zur Installation. xcode-select -p fragt, ohne ihn
SPERRE_DA = ('{ [ "$(uname)" != Darwin ] || [ "$(command -v python3)" != /usr/bin/python3 ] '
             "|| xcode-select -p >/dev/null 2>&1; } && python3 -c 'import fcntl' >/dev/null 2>&1")
# Ohne python3 spielt der Player ohne Sperre; den Stummschalter prüft dann die Shell
FERN_STUMM = f'"$HOME/.cache/stimmwerk/{STUMM}"'
FERN_PLAYER = (
    f'{FERN_PATH}S="{SPERRE_DATEI}"; '
    f"if {SPERRE_DA}; then exec python3 -c {shlex.quote(SPERRE_PY)} \"$S\" "
    f"sh -c {shlex.quote(SPIELER_WAHL)}; fi; "
    f"if [ -e {FERN_STUMM} ]; then exit {STUMM_RC}; fi; {SPIELER_WAHL}")
# Stoppwort ohne eigene Ausgabe: den Player beenden, der dort gerade die Sperre hält. Ist sie
# frei, klingt dort nichts, und die PID in der Datei gehört einem beendeten Player
STOPP_PY = (
    "import fcntl, os, signal, sys\n"
    "f = open(sys.argv[1])\n"
    "try:\n"
    "    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)\n"
    "except OSError:\n"
    "    try:\n"
    "        os.kill(int(f.read().split()[0]), signal.SIGTERM)\n"
    "    except (OSError, ValueError, IndexError):\n"
    "        pass\n")
FERN_STOPP = (f'{FERN_PATH}S="{SPERRE_DATEI}"; if [ -f "$S" ] && {SPERRE_DA}; then '
              f'python3 -c {shlex.quote(STOPP_PY)} "$S"; fi; true')
# Stummschalter auf einem anderen Gerät: Exit 0 nur, wenn die Datei angelegt oder fort ist
FERN_STUMM_AN = (f'mkdir -p "$HOME/.cache/stimmwerk" && date +%s > {FERN_STUMM} '
                 f"|| exit 1; {FERN_STOPP}")
FERN_STUMM_AUS = f"rm -f {FERN_STUMM}"
FERN_STUMM_LESEN = f'if [ -e {FERN_STUMM} ]; then echo "stumm $(head -c 20 {FERN_STUMM})"; fi'
# Für pruefen: dieselbe Suche, nur den Namen ausgeben statt abzuspielen, dazu die Sperre
FERN_PLAYER_NAME = (FERN_PATH + re.sub(r"exec (\S+)[^;]*;", r"printf %s \1;", SPIELER_WAHL)
                    + f"; if {SPERRE_DA}; then echo ' mit Sperre'; "
                    "else echo ' ohne Sperre (kein python3)'; fi")
# Einträge in settings.json und der Unterbefehl, den jedes Ereignis aufruft
HOOKS = {"Stop": "stop", "UserPromptSubmit": "prompt", "SessionStart": "start",
         "Notification": "notification"}
HOOKS_NOETIG = ("Stop", "UserPromptSubmit")
# Was in der Einstellungsdatei je Gerät stehen darf (konfig_pfad); SPRECHEN_AUS nicht, es gilt
# für einen Dienst, nicht für das Gerät
KONFIG_NAMEN = ("SPRECHEN_STIMME", "SPRECHEN_STIMMEN", "SPRECHEN_ANSAGE", "SPRECHEN_TEMPO",
                "SPRECHEN_LAUTER", "SPRECHEN_UNTERBRECHEN",
                "SPRECHEN_ENTFERNT", "SPRECHEN_ENTFERNT_REPO", "SPRECHEN_PLAYER",
                "SPRECHEN_GERAETE", "SPRECHEN_LEERLAUF", "SPRECHDIENST_LEERLAUF")
# Gilt für den Sprechdienst, nicht für die Hooks: Er liest die Datei selbst (sprechdienst.py,
# leerlauf_vorgabe), hier steht der Name nur, damit konfig_lesen die Zeile annimmt
LEERLAUF_DIENST = "SPRECHDIENST_LEERLAUF"
# Variablen, die zwischen den Hooks gleich sein müssen, die sie nutzen; True: sonst ein Fehler.
# Der Prompt-Hook braucht den Fernbetrieb für den Stopp auf dem Mac, die Gerätewahl nicht
VERGLEICH = (
    (("SPRECHEN_ENTFERNT", "SPRECHEN_ENTFERNT_REPO"), ("Stop", "UserPromptSubmit", "Notification"),
     True),
    (("SPRECHEN_GERAETE", "SPRECHEN_LEERLAUF"), ("Stop", "Notification"), True),
    (("SPRECHEN_STIMME", "SPRECHEN_STIMMEN", "SPRECHEN_ANSAGE", "SPRECHEN_TEMPO",
      "SPRECHEN_LAUTER"), ("Stop", "Notification"), False),
)

log = logging.getLogger("claude_sprechen")


def gesprochener_text(antwort: str) -> str:
    """Inhalt der letzten Sprechmarke, Leerraum zusammengezogen; leer ohne Marke."""
    treffer = MARKE.findall(antwort or "")
    return " ".join(treffer[-1].split()) if treffer else ""


def regeln(von: str = EINSCHALTEN, bis: str = BESTAETIGEN) -> str:
    """Abschnitt aus sprechen.md von der Überschrift bis vor die Bestätigung, ohne beide;
    leer, wenn eine fehlt. Ohne Argumente die Regeln für Ton."""
    text = COMMAND.read_text(encoding="utf-8")
    anfang = text.find(von)
    ende = text.find(bis, anfang)
    if anfang < 0 or ende < 0:
        return ""
    return text[anfang + len(von):ende].strip()


def _erstes_wort(argumente: str) -> str:
    """Erstes Wort der Argumente von /sprechen, klein und ohne Satzzeichen: „/sprechen aus.“
    schaltet auch aus."""
    worte = argumente.split()
    return re.sub(r"\W+", "", worte[0].casefold()) if worte else ""


def _modus_wort(argumente: str) -> str | None:
    """Modus aus den Argumenten von /sprechen: "aus", "datei", sonst "an"; None für stumm und
    laut, die den Modus der Sitzung nicht ändern."""
    erstes = _erstes_wort(argumente)
    if erstes in SCHALTER:
        return None
    return erstes if erstes in ("aus", "datei") else "an"


def modus_aus_eingabe(prompt: str) -> str | None:
    """Modus, den eine Eingabe /sprechen [aus | datei] setzt; None bei jeder anderen Eingabe."""
    treffer = SPRECHEN_EINGABE.match(prompt or "")
    return _modus_wort(treffer.group(1) or "") if treffer else None


def schalter_aus_eingabe(prompt: str) -> str | None:
    """"stumm" oder "laut" bei /sprechen stumm und /sprechen laut, sonst None."""
    treffer = SPRECHEN_EINGABE.match(prompt or "")
    wort = _erstes_wort(treffer.group(1) or "") if treffer else ""
    return wort if wort in SCHALTER else None


def _modus_pfad(sitzung: str) -> Path:
    return zustand_ordner() / "modus" / _kennung(sitzung)


def _alte_wegraeumen(ordner: Path) -> None:
    """Dateien je Sitzung, die älter als MODUS_HALTEN sind; sonst sammelte sich unter ~/.cache
    eine Datei je Sitzung an."""
    grenze = time.time() - MODUS_HALTEN
    for alt in ordner.iterdir():
        try:
            if alt.stat().st_mtime < grenze:
                alt.unlink()
        except OSError:
            pass  # eine zweite Sitzung räumt gerade dieselbe Datei weg


def modus_schreiben(sitzung: str, wert: str) -> None:
    """Hält den Modus der Sitzung in einer Datei fest; das Kompaktieren behält die
    session_id, der SessionStart-Hook findet ihn danach wieder."""
    ziel = _modus_pfad(sitzung)
    ziel.parent.mkdir(parents=True, exist_ok=True)
    _alte_wegraeumen(ziel.parent)
    neu = ziel.with_name(f"{ziel.name}.{os.getpid()}")
    neu.write_text(wert + "\n", encoding="utf-8")
    os.replace(neu, ziel)


def modus_lesen(sitzung: str) -> str | None:
    """Festgehaltener Modus der Sitzung: "an", "aus", "datei" oder None ohne Datei."""
    if not sitzung:
        return None
    try:
        wert = _modus_pfad(sitzung).read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return None
    return wert if wert in ("an", "aus", "datei") else None


def modus(transcript: str) -> str | None:
    """Gesprächsmodus der Sitzung aus ihrem Transkript: "an", "aus", "datei" oder None ohne
    Hinweis. Es zählt der letzte Eintrag, der Kontext des SessionStart-Hooks (an) oder ein
    Aufruf von /sprechen. Das Transkript-Format ist nicht dokumentiert; ändert es sich, gibt es
    keinen Hinweis mehr, und Ansage und Ersatzsatz bleiben stumm."""
    zustand = None
    with open(transcript, encoding="utf-8", errors="replace") as datei:
        for zeile in datei:
            if START_KENNUNG not in zeile and SPRECHEN_COMMAND not in zeile:
                continue  # spart das Parsen der übrigen Zeilen, Transkripte werden groß
            try:
                eintrag = json.loads(zeile)
            except ValueError:
                continue
            if not isinstance(eintrag, dict):
                continue
            nachricht = eintrag.get("message")
            inhalt = nachricht.get("content") if isinstance(nachricht, dict) else None
            anhang = eintrag.get("attachment")
            # Nur die Eingabe selbst; Werkzeugergebnisse, die den Text zitieren, sind Listen
            if (eintrag.get("type") == "user" and isinstance(inhalt, str)
                    and SPRECHEN_COMMAND in inhalt):
                treffer = COMMAND_ARGS.search(inhalt)
                zustand = _modus_wort(treffer.group(1) if treffer else "") or zustand
            elif (isinstance(anhang, dict) and anhang.get("type") == "hook_additional_context"
                  and START_KENNUNG in str(anhang.get("content"))):
                zustand = "an"
    return zustand


def gespraechsmodus(eingabe: dict) -> str | None:
    """Modus der Sitzung: zuerst die Datei des Prompt-Hooks, sonst das Transkript (etwa eine
    Sitzung, die vor dem Update begann, oder eine Oberfläche, die /sprechen anders an den Hook
    gibt); None, wenn beide nichts sagen."""
    zustand = modus_lesen(str(eingabe.get("session_id") or ""))
    transcript = str(eingabe.get("transcript_path") or "")
    if zustand is None and transcript:
        try:
            zustand = modus(transcript)
        except (OSError, ValueError) as e:  # ValueError: Nullbyte im Pfad
            log.error("Transkript nicht lesbar: %s", e)
    return zustand


def pausiert(eingabe: dict) -> bool:
    """Ob der Stop-Hook eine Pause meldet statt eines Endes: Hintergrundaufgaben laufen oder ein
    Weckruf ist geplant (background_tasks, session_crons). Eine Zwischenmeldung trägt keine
    Sprechmarke, der Ersatzsatz „Fertig“ wäre dann falsch."""
    return any(isinstance(eingabe.get(feld), list) and bool(eingabe.get(feld))
               for feld in ("background_tasks", "session_crons"))


def protokollieren(meldung: str) -> None:
    """Eine Zeile in wiedergabe.log, auch ohne Hintergrundprozess, der dorthin schreibt."""
    ordner = zustand_ordner()
    try:
        ordner.mkdir(parents=True, exist_ok=True)
        with open(ordner / "wiedergabe.log", "a", encoding="utf-8") as datei:
            datei.write(f"{time.strftime(LOG_ZEIT)} claude_sprechen: {meldung}\n")
    except OSError as e:
        log.error("wiedergabe.log nicht beschreibbar: %s", e)


def projekt(eingabe: dict) -> str:
    """Ordnername des Projekts: der letzte Teil von CLAUDE_PROJECT_DIR, das Claude Code den
    Hooks setzt; das cwd der Eingabe kann nach einem cd ein Unterordner sein."""
    ordner = os.environ.get("CLAUDE_PROJECT_DIR") or str(eingabe.get("cwd") or "")
    return Path(ordner).name if ordner else ""


def ansage(eingabe: dict) -> str:
    """„Aus <Projekt>.“ für den Sprechdienst, der sie nur beim Wechsel der Sitzung spricht."""
    name = re.sub(r"[-_.]+", " ", projekt(eingabe)).strip()
    return f"Aus {name[:1].upper()}{name[1:]}." if name else ""


def stimmen_paare(wert: str) -> tuple[dict[str, str], list[str]]:
    """SPRECHEN_STIMMEN als Projekt (klein geschrieben) zu Stimme, dazu die Teile, die kein
    Paar Projekt=Stimme sind."""
    paare: dict[str, str] = {}
    falsch = []
    for teil in wert.split():
        name, gleich, stimme = teil.partition("=")
        if name and gleich and stimme:
            paare[name.casefold()] = stimme
        else:
            falsch.append(teil)
    return paare, falsch


def vorhandene_stimmen() -> set[str]:
    """Namen der Stimmen in stimmen/ dieses Klons; leer, wenn der Ordner fehlt. Im Fernbetrieb
    ebenso leer: Dann rechnet der Mac aus SPRECHEN_ENTFERNT mit seinem eigenen stimmen/, und
    eine Stimme, die nur dort liegt, fiele hier sonst auf SPRECHEN_STIMME zurück."""
    if os.environ.get("SPRECHEN_ENTFERNT"):
        return set()
    ordner = sprechen_sh().parent / "stimmen"
    try:
        return {p.stem for p in ordner.glob("*.wav")}
    except OSError:
        return set()


def projekt_stimme(eingabe: dict) -> str:
    """Stimme für das Projekt der Sitzung aus SPRECHEN_STIMMEN, sonst SPRECHEN_STIMME. Eine
    Stimme, die es in stimmen/ nicht gibt, wiese der Dienst ab, und die Antwort bliebe stumm;
    dann gilt auch SPRECHEN_STIMME."""
    standard = os.environ.get("SPRECHEN_STIMME", STIMME)
    paare, _ = stimmen_paare(os.environ.get("SPRECHEN_STIMMEN", ""))
    stimme = paare.get(projekt(eingabe).casefold(), standard)
    vorhanden = vorhandene_stimmen()
    if stimme != standard and vorhanden and stimme not in vorhanden:
        log.error("SPRECHEN_STIMMEN: Stimme %s gibt es nicht, es spricht %s", stimme, standard)
        return standard
    return stimme


def sprechen_sh() -> Path:
    # STIMMWERK_DIR nur für Tests und abweichende Aufstellungen; sonst dieses Repo
    return Path(os.environ.get("STIMMWERK_DIR", REPO)) / "sprechen.sh"


def im_bundle(ordner: Path) -> bool:
    """Liegt der Kern im Bundle der App (app/bauen.sh)? Erkannt wie in sprechen.sh an VERSION
    und am Pfad, damit ein Ordner python/ neben einem Klon nie zählt."""
    return (ordner / "VERSION").is_file() and ".app/Contents/Resources/" in f"{ordner}/"


def kern_python() -> Path | None:
    """Python, mit dem sprechen.sh den Dienst startet: .venv im Klon, im Bundle das Python
    neben dem Kern. None, wenn auf diesem Gerät kein Dienst laufen kann (etwa Linux)."""
    ordner = sprechen_sh().parent
    venv = ordner / ".venv" / "bin" / "python"
    if venv.exists():
        return venv
    gebuendelt = ordner.parent / "python" / "bin" / "python3"
    if im_bundle(ordner) and gebuendelt.exists():
        return gebuendelt
    return None


def bundle_abschirmen() -> None:
    """Im Bundle: Die Umgebung des Nutzers bleibt draußen, und kein Python dieses Skripts, auch
    keins seiner Kinder mit sys.executable, schreibt Bytecode in das signierte Bundle."""
    if not im_bundle(REPO):
        return
    for name in ("PYTHONPATH", "PYTHONHOME"):
        os.environ.pop(name, None)
    os.environ["PYTHONNOUSERSITE"] = "1"
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    sys.dont_write_bytecode = True


def aufrufen(args: list[str], text: str | None = None) -> int:
    skript = sprechen_sh()
    if not skript.is_file():
        log.error("sprechen.sh fehlt: %s", skript)
        return 1
    try:
        lauf = subprocess.run(["/bin/bash", str(skript), *args], input=text or "", text=True,
                              capture_output=True, timeout=TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as e:
        log.error("sprechen.sh scheiterte: %s", e)
        return 1
    if lauf.returncode != 0:
        log.error("sprechen.sh: %s", lauf.stderr.strip())
    return lauf.returncode


# --- Fernbetrieb -------------------------------------------------------------------------

def entfernter_befehl(ziel: str, args: list[str]) -> list[str]:
    """ssh-Aufruf von sprechen.sh auf dem Mac. ssh fügt die Argumente zu einer Zeile für die
    Shell dort zusammen, deshalb ist jedes einzeln gequotet; ~ wird zu "$HOME", damit es
    dort aufgelöst wird und nicht hier."""
    return ["ssh", *SSH_OPTIONEN, ziel,
            " ".join([_fern_pfad("sprechen.sh"), *map(shlex.quote, args)])]


def _fern_pfad(name: str) -> str:
    """Pfad einer Datei im Repo auf dem Mac, gequotet für die Shell dort."""
    repo = os.environ.get("SPRECHEN_ENTFERNT_REPO") or _repo_unter_home()
    if repo.startswith("~/"):
        return '"$HOME"/' + shlex.quote(repo[2:].rstrip("/") + "/" + name)
    return shlex.quote(repo.rstrip("/") + "/" + name)


def _repo_unter_home() -> str:
    try:
        return "~/" + str(REPO.relative_to(Path.home()))
    except ValueError:
        return str(REPO)


def player_befehl() -> list[str] | None:
    eigener = os.environ.get("SPRECHEN_PLAYER")
    if eigener:
        return shlex.split(eigener)
    gefunden = next((p for p in PLAYER if shutil.which(p[0])
                     and (NUR_MACOS not in p or sys.platform == "darwin")), None)
    if gefunden is None and sys.platform == "darwin" and (py := kern_python()) is not None:
        # Mac ohne ffmpeg, etwa nur mit der App: sounddevice aus dem Python des Kerns
        # -I: Mit -c stünde sonst das Arbeitsverzeichnis vorn in sys.path, und eine Datei
        # sounddevice.py im Projekt von Claude Code würde statt der echten importiert
        return [str(py), "-I", "-B", "-c", SD_PLAYER_PY]
    return gefunden


def rechen_befehl(args: list[str]) -> list[str]:
    """sprechen.sh mit --liefern: auf dem Mac aus SPRECHEN_ENTFERNT, sonst auf diesem Gerät."""
    ziel = os.environ.get("SPRECHEN_ENTFERNT", "")
    return entfernter_befehl(ziel, args) if ziel else ["/bin/bash", str(sprechen_sh()), *args]


# --- Gerätewahl --------------------------------------------------------------------------

def geraete() -> list[str]:
    return os.environ.get("SPRECHEN_GERAETE", "").split()


def _leerlauf_befehl(geraet: str) -> list[str]:
    return ["/bin/sh", "-c", LEERLAUF] if geraet == HIER else ["ssh", *SSH_OPTIONEN, geraet, LEERLAUF]


def geraet_waehlen(kandidaten: list[str]) -> str | None:
    """Das Gerät mit der kürzesten Zeit seit der letzten Eingabe; None, wenn keines antwortet
    oder alle länger als SPRECHEN_LEERLAUF unbenutzt sind. Die Geräte antworten parallel,
    ein schlafendes kostet höchstens ERKENNUNG_TIMEOUT."""
    laeufe = {}
    for geraet in kandidaten:
        try:
            laeufe[geraet] = subprocess.Popen(_leerlauf_befehl(geraet), stdin=subprocess.DEVNULL,
                                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        except OSError as e:
            log.error("Leerlauf von %s nicht abfragbar: %s", geraet, e)
    werte: dict[str, int] = {}
    frist = time.monotonic() + ERKENNUNG_TIMEOUT
    for geraet, lauf in laeufe.items():
        try:
            aus, _ = lauf.communicate(timeout=max(0.1, frist - time.monotonic()))
            werte[geraet] = int(aus.split()[0])
        except subprocess.TimeoutExpired:
            lauf.kill()
            lauf.wait()
        except (ValueError, IndexError):
            pass  # keine Zahl: kein ioreg, kein GNOME, oder ssh scheiterte
    try:
        grenze = float(os.environ.get("SPRECHEN_LEERLAUF", LEERLAUF_MAX))
    except ValueError:
        grenze = LEERLAUF_MAX
    if not werte:
        log.info("Gerätewahl: kein Gerät antwortet")
        return None
    geraet, sekunden = min(werte.items(), key=lambda w: w[1])
    log.info("Gerätewahl: %s", ", ".join(f"{g} {s} s" for g, s in werte.items()))
    return geraet if sekunden <= grenze else None


def zustand_ordner() -> Path:
    basis = os.environ.get("XDG_RUNTIME_DIR") or str(Path.home() / ".cache")
    return Path(basis) / "stimmwerk"


def player_sperre() -> Path:
    """SPERRE_DATEI auf diesem Gerät. Nicht unter XDG_RUNTIME_DIR: FERN_PLAYER kommt über
    ssh, und dort fehlt die Variable oft."""
    return Path.home() / ".cache" / "stimmwerk" / "player.lock"


def _kennung(quelle: str) -> str:
    return hashlib.sha256(quelle.encode()).hexdigest()[:16] if quelle else "ohne"


def wiedergabe_starten(args: list[str], text: str, quelle: str) -> None:
    """Wiedergabe an einen eigenen Prozess in eigener Sitzung übergeben und zurückkehren:
    Ein Hook, der bis zum Ende der Ausgabe liefe, stieße an das Zeitlimit von Claude Code."""
    ordner = zustand_ordner()
    ordner.mkdir(parents=True, exist_ok=True)
    with open(ordner / "wiedergabe.log", "a", encoding="utf-8") as protokoll:
        kind = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "abspielen"],
                                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                stderr=protokoll, start_new_session=True)
    kind.stdin.write(json.dumps({"args": args, "text": text, "quelle": quelle}).encode())
    kind.stdin.close()


def abspielen(auftrag: dict) -> int:
    """Im Hintergrundprozess: Gerät wählen, der Reihe nach warten, dann den gelieferten Ton in
    den Player leiten. Die Marke mit der eigenen PID lässt den Prompt-Hook diesen Prozess samt
    ssh und Player beenden; sie fallen in dieselbe Prozessgruppe."""
    ziel = os.environ.get("SPRECHEN_ENTFERNT", "")
    ordner = zustand_ordner()
    ordner.mkdir(parents=True, exist_ok=True)
    marke = ordner / f"laeuft-{_kennung(auftrag.get('quelle', ''))}-{os.getpid()}"
    marke.touch()
    beginn = time.monotonic()
    log.info("Auftrag: %d Zeichen", len(auftrag.get("text", "")))
    try:
        geraet = None
        if geraete():
            geraet = geraet_waehlen(geraete())
            if geraet is None:
                log.info("kein Gerät in Benutzung, die Antwort bleibt stumm")
                return 0
        if geraet in (None, HIER) and stumm_seit() is not None:
            # Spielt ein anderes Gerät, prüft dessen Halter (SPERRE_PY) seine eigene Datei
            log.info("stumm geschaltet, die Antwort bleibt still")
            return 0
        if geraet == HIER and not ziel:
            # Rechnet und spielt dieses Gerät, spielt der Dienst selbst wie ohne Gerätewahl
            rc = aufrufen([*auftrag["args"], "-"], auftrag["text"])
            if rc == 0:
                log.info("an den Dienst hier übergeben")
            return rc
        player = player_befehl() if geraet in (None, HIER) else ["ssh", *SSH_OPTIONEN, geraet,
                                                                 FERN_PLAYER]
        if not player:
            log.error("kein Player (paplay, pw-play, aplay, ffmpeg, ffplay, sounddevice, "
                      "SPRECHEN_PLAYER)")
            return 1
        name = player[0]
        if geraet in (None, HIER):
            # Dieselbe Sperre wie FERN_PLAYER: Spielt ein anderer Rechner über ssh auf diesem
            # Gerät, bleiben beide in der Reihe, und ein Stoppwort trifft hier den Halter
            player = [sys.executable, "-c", SPERRE_PY, str(player_sperre()), *player]
        with open(ordner / "wiedergabe.lock", "w") as sperre:
            # Zwei Sitzungen auf diesem Gerät: Der Mac liefert schneller, als der Player
            # spielt, und beide Antworten klängen sonst übereinander
            fcntl.flock(sperre, fcntl.LOCK_EX)
            log.info("Wiedergabe auf %s, gerechnet auf %s", geraet or HIER, ziel or HIER)
            ssh = subprocess.Popen(rechen_befehl([*auftrag["args"], "--liefern", "-"]),
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE)
            spieler = subprocess.Popen(player, stdin=ssh.stdout, stderr=subprocess.PIPE)
            ssh.stdout.close()  # nur der Player liest; endet er, bekommt ssh SIGPIPE
            faeden = [_weiterleiten(ssh.stderr, f"Rechnen auf {ziel or HIER}"),
                      _weiterleiten(spieler.stderr, f"Player auf {geraet or HIER}")]
            try:
                try:
                    ssh.stdin.write(auftrag["text"].encode())
                    ssh.stdin.close()
                except BrokenPipeError:
                    pass
                frist = OBERGRENZE_GRUND + OBERGRENZE_JE_ZEICHEN * len(auftrag["text"])
                # Erst SIGTERM: Der Halter der Sperre beendet dann seinen Player und gibt den
                # Mitschnitt frei, ein SIGKILL ließe einen hängenden Player ohne Sperre stehen
                if not _warten(spieler, frist, gnade=2):
                    log.error("Wiedergabe auf %s nach %d s abgebrochen (Obergrenze)",
                              geraet or HIER, frist)
                    _warten(ssh, 0)
                    return 0
                if not _warten(ssh, NACHLAUF):
                    log.error("sprechen.sh auf %s endete %d s nach dem Player nicht, beendet",
                              ziel or HIER, NACHLAUF)
                    return 0
                # Endet der Player vorzeitig, stirbt ssh an SIGPIPE; kein Fehler des Macs
                if spieler.returncode == STUMM_RC:
                    log.info("%s ist stumm geschaltet, die Antwort bleibt still", geraet or HIER)
                elif spieler.returncode == 0 and ssh.returncode != 0:
                    log.error("sprechen.sh auf %s endete mit %s", ziel or HIER, ssh.returncode)
                elif spieler.returncode != 0:
                    log.error("Player %s endete mit %s", name, spieler.returncode)
                else:
                    log.info("Wiedergabe auf %s fertig nach %.1f s", geraet or HIER,
                             time.monotonic() - beginn)
            finally:
                for faden in faeden:
                    faden.join(timeout=2)
    finally:
        marke.unlink(missing_ok=True)
    return 0


def _weiterleiten(strom, name: str) -> threading.Thread:
    """Meldungen von ssh oder Player mit Uhrzeit ins Protokoll, statt roh auf stderr."""
    def lesen() -> None:
        with strom:
            for zeile in strom:
                text = zeile.decode(errors="replace").rstrip()
                if text:
                    log.warning("%s: %s", name, text)
    faden = threading.Thread(target=lesen, daemon=True)
    faden.start()
    return faden


def _warten(prozess: subprocess.Popen, frist: float, gnade: float = 0) -> bool:
    """Auf das Ende warten; nach Ablauf der Frist den Prozess beenden und False liefern. Mit
    gnade erst SIGTERM und so viele Sekunden Zeit, dann SIGKILL."""
    try:
        prozess.wait(timeout=frist)
        return True
    except subprocess.TimeoutExpired:
        if gnade:
            prozess.terminate()
            try:
                prozess.wait(timeout=gnade)
                return False
            except subprocess.TimeoutExpired:
                pass
        prozess.kill()
        prozess.wait()
        return False


def wiedergabe_stoppen(quelle: str) -> int:
    """Laufende und wartende Wiedergaben dieser Quelle auf diesem Gerät beenden; gibt zurück,
    wie viele Marken es gab."""
    marken = list(zustand_ordner().glob(f"laeuft-{_kennung(quelle)}-*"))
    for marke in marken:
        try:
            pid = int(marke.name.rsplit("-", 1)[1])
            if _gehoert_uns(pid):
                os.killpg(pid, signal.SIGTERM)
        except (ValueError, ProcessLookupError, PermissionError):
            pass
        marke.unlink(missing_ok=True)
    return len(marken)


def _gehoert_uns(pid: int) -> bool:
    """Schutz gegen eine wiederverwendete PID nach einem Absturz: Der Prozess muss noch
    dieses Skript sein. Unter Linux steht das in /proc, sonst (macOS) fragt ps."""
    cmdline = Path(f"/proc/{pid}/cmdline")
    if cmdline.exists():
        try:
            return b"claude_sprechen" in cmdline.read_bytes()
        except OSError:
            return False
    try:
        aus = subprocess.run(["ps", "-p", str(pid), "-o", "command="], capture_output=True,
                             timeout=2)
    except (OSError, subprocess.TimeoutExpired):
        return True  # ohne ps bleibt nur die Marke
    return b"claude_sprechen" in aus.stdout


def ist_stoppwort(prompt: str) -> bool:
    """Eingabe, die nur aus einem Stoppwort besteht; Groß- und Kleinschreibung und
    Satzzeichen zählen nicht, damit es auch per Diktat klappt („Psst.“). Ein Buchstabe, der
    drei- oder mehrmals steht, zählt doppelt: Die Spracherkennung schreibt auch „Pssst!“."""
    wort = re.sub(r"\W+", "", prompt.casefold())
    return re.sub(r"(.)\1{2,}", r"\1\1", wort) in STOPPWORTE


def _stopp_hier(args: list[str], frist: float) -> str:
    """sprechen.sh --stopp mit --sonst-aktuell; liefert, was der Dienst getroffen hat."""
    skript = sprechen_sh()
    try:
        lauf = subprocess.run(["/bin/bash", str(skript), "--stopp", *args], text=True,
                              stdin=subprocess.DEVNULL, capture_output=True, timeout=frist)
    except (OSError, subprocess.TimeoutExpired) as e:
        log.error("sprechen.sh scheiterte: %s", e)
        return ""
    if lauf.returncode != 0:
        log.error("sprechen.sh: %s", lauf.stderr.strip())
    return lauf.stdout.strip()


def stopp_geraete() -> list[str]:
    """Geräte für das Stoppwort. Die Gerätewahl braucht nur der Stop-Hook, deshalb steht
    SPRECHEN_GERAETE oft nur vor ihm; fehlt die Variable im Prompt-Hook, gilt sein Wert aus
    settings.json."""
    if "SPRECHEN_GERAETE" in os.environ and "SPRECHEN_GERAETE" not in AUS_DATEI:
        return geraete()
    # Wie im Stop-Hook gilt die Einstellungsdatei erst nach settings.json
    try:
        daten = json.loads(settings_pfad().read_text(encoding="utf-8"))
        if not isinstance(daten, dict):
            return geraete()
        umgebung, _, praefixe = hooks_lesen(daten)
    except (OSError, ValueError, AttributeError, TypeError):
        return geraete()
    return {**umgebung, **praefixe.get("Stop", {})}.get(
        "SPRECHEN_GERAETE", os.environ.get("SPRECHEN_GERAETE", "")).split()


def fremd_stoppen(weitere: list[tuple[str, list[str]]] | None = None,
                  ende: float | None = None, hier: bool = True) -> None:
    """Stoppwort, während für die eigene Sitzung nichts läuft: beenden, was gerade klingt, also
    hier und auf jedem Gerät der Gerätewahl den Player, der die Sperre hält. Wartende bleiben.
    weitere sind Befehle (Ziel, Befehl), die gleichzeitig mit denen für die Geräte laufen; ende
    ist der Zeitpunkt (time.monotonic), bis zu dem alle fertig sein müssen. Ohne hier bleibt
    die Sperre auf diesem Gerät unberührt."""
    befehle = [(g, ["ssh", *SSH_OPTIONEN, g, FERN_STOPP]) for g in stopp_geraete() if g != HIER]
    if hier and player_sperre().is_file():
        # Auch ohne "hier" in der Gerätewahl: Eine andere Sitzung oder ein anderer Rechner
        # kann hier spielen
        befehle.insert(0, (HIER, [sys.executable, "-c", STOPP_PY, str(player_sperre())]))
    laeufe = []
    for geraet, befehl in [*befehle, *(weitere or [])]:
        try:
            laeufe.append((geraet, subprocess.Popen(befehl, stdin=subprocess.DEVNULL,
                                                    stdout=subprocess.DEVNULL,
                                                    stderr=subprocess.DEVNULL)))
        except OSError as e:
            log.error("Stopp auf %s nicht startbar: %s", geraet, e)
    # Parallel, damit ein schlafendes Gerät die übrigen nicht aufhält
    ende = time.monotonic() + STOPP_TIMEOUT if ende is None else ende
    for geraet, lauf in laeufe:
        if not _warten(lauf, max(0.0, ende - time.monotonic())):
            log.error("Stopp auf %s nicht rechtzeitig fertig, abgebrochen", geraet)


def ausgabe_stoppen(sitzung: str, quelle: list[str], entfernt: str,
                    fremd: bool = False) -> None:
    """Ausgabe der eigenen Sitzung beenden. Mit fremd (Stoppwort) und ohne eigene Ausgabe
    das, was gerade klingt, auch wenn es aus einer anderen Sitzung oder von einem anderen
    Rechner kommt."""
    # Mit Gerätewahl läuft die Wiedergabe womöglich als Hintergrundprozess; ohne Marke
    # kostet das nur einen Blick in den Ordner
    eigene = wiedergabe_stoppen(sitzung)
    sonst = fremd and bool(quelle) and not eigene
    if not entfernt:
        if not sonst:
            aufrufen(["--stopp", *quelle])
            return
        # Eine Frist für beides: Der Prompt-Hook hat zehn Sekunden. Der Dienst hier antwortet
        # sonst in einer Drittelsekunde, die Geräte bekommen den Rest
        ende = time.monotonic() + STOPP_TIMEOUT
        getroffen = _stopp_hier([*quelle, "--sonst-aktuell"], STOPP_TIMEOUT / 2)
        if getroffen != "eigene":
            # Spielte der Dienst („aktuell“), hielt er hier die Sperre, und wer sie nach dem
            # Abbruch nimmt, wartete nur. Fehlt eine nutzbare Sperrdatei, spielt der Dienst ohne
            # sie, und ein gleichzeitiger Player hier bliebe stehen; das steht in dessen Protokoll
            fremd_stoppen(ende=ende, hier=getroffen != "aktuell")
        return
    if sonst:
        # Den Mac zugleich mit den Geräten: Nacheinander passte ein schlafendes Gerät samt
        # ssh zum Mac nicht in die zehn Sekunden des Prompt-Hooks
        fremd_stoppen([(entfernt, entfernter_befehl(entfernt, ["--stopp", *quelle,
                                                               "--sonst-aktuell"]))])
        return
    # Erst hier verstummen, das geht sofort; dann den Auftrag auf dem Mac abbrechen. Ohne
    # Marke läuft für diese Sitzung nichts, auch dort nicht: Der Hintergrundprozess lebt, bis
    # ssh endet. ssh bei jedem Stopp kostete sonst den Aufbau, bei schlafendem Mac bis zum
    # ConnectTimeout
    if not eigene:
        return
    try:
        subprocess.run(entfernter_befehl(entfernt, ["--stopp", *quelle]),
                       capture_output=True, timeout=STOPP_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as e:
        log.error("Stopp auf %s gescheitert: %s", entfernt, e)


def taste_stopp() -> int:
    """Tastenkürzel: beenden, was auf diesem Gerät klingt. Das ist der Halter der Sperre
    (FERN_PLAYER, Fernbetrieb, „Nochmal“) und, wo der Dienst selbst spielt, dessen Auftrag.
    Wartende Antworten bleiben, wie beim Stoppwort ohne eigene Ausgabe."""
    # Der Dienst zuerst, wie beim Stoppwort: Wartet seine Antwort auf die Sperre, gibt ein
    # beendeter Halter sie frei, und ein Stopp danach träfe die wartende Antwort. Eine Quelle
    # ohne Aufträge: So trifft --sonst-aktuell nur, was der Dienst selbst abspielt. Ohne
    # Python für den Dienst (.venv im Klon, Python im Bundle der App) läuft hier keiner, etwa
    # auf einem Gerät, das nur abspielt
    getroffen = ""
    if kern_python() is not None:
        getroffen = _stopp_hier(["--quelle", TASTE_QUELLE, "--sonst-aktuell"], STOPP_TIMEOUT)
    sperre = player_sperre()
    # Spielte der Dienst, hielt er die Sperre; der nächste Halter darin wartete nur. Ohne
    # nutzbare Sperrdatei spielt der Dienst ohne sie (Warnung in seinem Protokoll)
    if sperre.exists() and getroffen != "aktuell":
        try:
            subprocess.run([sys.executable, "-c", STOPP_PY, str(sperre)], timeout=STOPP_TIMEOUT,
                           stdin=subprocess.DEVNULL, capture_output=True)
        except (OSError, subprocess.TimeoutExpired) as e:
            log.error("Sperre nicht prüfbar: %s", e)
    return 0


def nochmal() -> int:
    """Tastenkürzel: die letzte Antwort, die dieses Gerät gespielt hat, noch einmal, unter
    derselben Sperre. Kehrt sofort zurück; der Player läuft in eigener Sitzung."""
    ton = player_sperre().with_name(LETZTE_PCM)
    # Eine Kurzbefehle-App startet ohne Homebrew im PATH, wie ssh (FERN_PATH)
    os.environ["PATH"] = os.environ.get("PATH", "") + ":/opt/homebrew/bin:/usr/local/bin"
    player = player_befehl()
    if not ton.exists():
        log.error("Noch keine Antwort auf diesem Gerät gespielt (%s fehlt)", ton)
        return 1
    if not player:
        log.error("kein Player (paplay, pw-play, aplay, ffmpeg, ffplay, sounddevice, "
                  "SPRECHEN_PLAYER)")
        return 1
    if stumm_seit() is not None:
        # Der Halter spielte ohnehin nicht; so sagt es das Tastenkürzel
        log.error("Dieses Gerät ist stumm geschaltet, /sprechen laut hebt es auf")
        return 1
    ordner = zustand_ordner()
    try:
        ordner.mkdir(parents=True, exist_ok=True)
        with open(ton, "rb") as eingabe, open(ordner / "wiedergabe.log", "a") as protokoll:
            # Ein Zwischenprozess wartet auf SPERRE_PY: Endete dessen Elternprozess, hielte es
            # das für ein beendetes ssh und gäbe auf
            subprocess.Popen([sys.executable, "-c",
                              "import subprocess, sys; sys.exit(subprocess.call(sys.argv[1:]))",
                              sys.executable, "-c", SPERRE_PY, str(player_sperre()), *player],
                             stdin=eingabe, stdout=subprocess.DEVNULL, stderr=protokoll,
                             start_new_session=True)
    except OSError as e:
        log.error("Nochmal nicht startbar: %s", e)
        return 1
    return 0


# --- Datei-Modus auf einem Gerät ohne MLX ------------------------------------------------

def datei_ordner() -> Path:
    """Ablage wie DATEI_ORDNER im Dienst (sprechdienst.py); unter Linux im Cache nach XDG."""
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches" / "stimmwerk" / "dateien"
    basis = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(basis) / "stimmwerk" / "dateien"


def _aus_settings() -> None:
    """Variablen aus settings.json in die Umgebung: env, dann das Präfix vor dem Stop-Hook.
    datei ruft Claude über Bash auf, und dort fehlt das Präfix. Wie im Hook gilt es vor der
    Einstellungsdatei, aber nicht vor einer echten Umgebungsvariable. env aus settings.json
    setzt Claude Code auch in die Shell; ein Wert gleich env zählt deshalb nicht als echt, und
    das Präfix gilt wie im Hook davor."""
    try:
        daten = json.loads(settings_pfad().read_text(encoding="utf-8"))
        if not isinstance(daten, dict):
            return
        umgebung, _, praefixe = hooks_lesen(daten)
    except (OSError, ValueError, AttributeError, TypeError):
        return
    for name, wert in {**umgebung, **praefixe.get("Stop", {})}.items():
        if (name not in os.environ or name in AUS_DATEI
                or os.environ[name] == umgebung.get(name)):
            try:
                os.environ[name] = wert
            except ValueError:
                log.error("settings.json: %s enthält ein Nullzeichen", name)


def _datei_ablegen(pcm: bytes) -> Path:
    """PCM als MP3 in datei_ordner(), ohne ffmpeg als WAV; ältere Dateien als DATEI_ALTER
    verschwinden dabei, wie im Dienst."""
    ordner = datei_ordner()
    ordner.mkdir(parents=True, exist_ok=True)
    grenze = time.time() - DATEI_ALTER
    for alt in ordner.glob("sprechen-*"):
        try:
            if alt.stat().st_mtime < grenze:
                alt.unlink(missing_ok=True)
        except OSError:
            pass  # ein zweiter Aufruf war schneller; eine alte Datei hält die neue nicht auf
    ziel = ordner / f"sprechen-{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}.mp3"
    ffmpeg = shutil.which("ffmpeg", path=os.environ.get("PATH", "") + FERN_BIN)
    if ffmpeg:
        try:
            subprocess.run([ffmpeg, "-v", "error", "-f", "s16le", "-ar", "24000", "-ac", "1",
                            "-i", "pipe:0", "-b:a", "64k", "-y", str(ziel)],
                           input=pcm, capture_output=True, check=True, timeout=60)
            return ziel
        except (OSError, subprocess.SubprocessError) as e:
            log.warning("Kein MP3 (%s), lege WAV ab", e)
            ziel.unlink(missing_ok=True)  # ein abgebrochenes ffmpeg hinterlässt ein halbes MP3
    ziel = ziel.with_suffix(".wav")
    import wave
    with wave.open(str(ziel), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes(pcm)
    return ziel


def datei_befehl(argumente: list[str]) -> int:
    """Für /sprechen datei auf einem Gerät ohne MLX: Ton vom Mac aus SPRECHEN_ENTFERNT holen
    (sprechen.sh --liefern, wie der Fernbetrieb), hier als Datei ablegen und den Pfad ausgeben.
    Kein Hook, sondern ein Befehl, den Claude liest: Fehler als ein Satz auf stderr, Exit 1.
    sprechen.sh ruft ihn bei --datei auf, wenn dort keine Umgebung liegt."""
    _aus_settings()
    parser = argparse.ArgumentParser(prog="claude_sprechen.py datei",
                                     description="Gesprochene Fassung als Datei ablegen")
    parser.add_argument("-v", "--stimme", default=os.environ.get("SPRECHEN_STIMME", STIMME))
    parser.add_argument("-t", "--tempo", default=os.environ.get("SPRECHEN_TEMPO", TEMPO))
    parser.add_argument("--lauter", default=os.environ.get("SPRECHEN_LAUTER", LAUTER))
    parser.add_argument("--datei", action="store_true", help=argparse.SUPPRESS)  # sprechen.sh
    parser.add_argument("text", nargs="?", help="Text, - oder leer für stdin")
    try:
        args = parser.parse_args(argumente)
    except SystemExit as e:
        return 0 if e.code == 0 else 1
    text = sys.stdin.read() if args.text in (None, "-") else args.text
    if not text.strip():
        log.error("Kein Text")
        return 1
    ziel = os.environ.get("SPRECHEN_ENTFERNT", "")
    if not ziel:
        log.error("Kein Mac zum Rechnen: SPRECHEN_ENTFERNT fehlt in der Umgebung, in %s und "
                  "in %s; auf einem Mac mit Apple Silicon zuerst ./einrichten.sh ausführen",
                  konfig_pfad(), settings_pfad())
        return 1
    frist = OBERGRENZE_GRUND + OBERGRENZE_JE_ZEICHEN * len(text)
    try:
        lauf = subprocess.run(rechen_befehl(["-v", args.stimme, "-t", args.tempo,
                                             "--lauter", args.lauter, "--liefern", "-"]),
                              input=text.encode(), capture_output=True, timeout=frist)
    except subprocess.TimeoutExpired:
        log.error("Der Mac %s lieferte nach %d s keinen vollständigen Ton", ziel, frist)
        return 1
    except OSError as e:
        log.error("ssh zum Mac %s nicht startbar: %s", ziel, e)
        return 1
    fehler = lauf.stderr.decode("utf-8", "replace").strip().splitlines()
    if lauf.returncode != 0 or not lauf.stdout:
        grund = fehler[-1] if fehler else f"Exit {lauf.returncode}, kein Ton"
        log.error("Kein Ton vom Mac %s: %s", ziel, grund)
        return 1
    try:
        pfad = _datei_ablegen(lauf.stdout)
    except OSError as e:
        log.error("Datei nicht geschrieben: %s", e)
        return 1
    print(pfad)
    return 0


# --- Stummschalter für alle Sitzungen ------------------------------------------------------

def stumm_seit() -> float | None:
    """Seit wann dieses Gerät stumm ist (Sekunden seit 1970); 0.0, wenn die Datei keine Zeit
    nennt, None, wenn es nicht stumm ist."""
    try:
        inhalt = player_sperre().with_name(STUMM).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    try:
        return float(inhalt.split()[0])
    except (ValueError, IndexError):
        return 0.0


def _seit(sekunden: float) -> str:
    return f" seit {time.strftime('%d.%m. %H:%M', time.localtime(sekunden))}" if sekunden else ""


def stumm_ziele() -> list[str]:
    """Andere Geräte, auf denen der Stummschalter wirkt: die Gerätewahl, wie beim Stoppwort,
    und der Mac, der rechnet. Er spielt die Antworten seiner eigenen Sitzungen."""
    entfernt = os.environ.get("SPRECHEN_ENTFERNT", "")
    return [g for g in dict.fromkeys([*stopp_geraete(), entfernt]) if g and g != HIER]


def stumm_schalten(stumm: bool) -> str:
    """Alle Sitzungen stumm oder wieder laut: die Datei STUMM hier und auf jedem Gerät aus
    stumm_ziele anlegen oder löschen. Stumm beendet auch, was gerade klingt, und leert die
    Warteschlange des Dienstes. Liefert den Satz für den Nutzer, samt der Geräte, die ssh
    nicht erreichte: Dort gilt der alte Zustand weiter."""
    datei = player_sperre().with_name(STUMM)
    hier_ok = True
    try:
        if stumm:
            datei.parent.mkdir(parents=True, exist_ok=True)
            datei.write_text(f"{int(time.time())}\n", encoding="utf-8")
        else:
            datei.unlink(missing_ok=True)
    except OSError as e:
        log.error("Stummschalter hier nicht schreibbar: %s", e)
        hier_ok = False
    entfernt = os.environ.get("SPRECHEN_ENTFERNT", "")
    befehle = []
    for ziel in stumm_ziele():
        befehl = FERN_STUMM_AN if stumm else FERN_STUMM_AUS
        if stumm and ziel == entfernt:
            befehl += f"; {_fern_pfad('sprechen.sh')} --stopp >/dev/null 2>&1; true"
        befehle.append((ziel, ["ssh", *SSH_OPTIONEN, ziel, befehl]))
    if stumm and player_sperre().exists():
        befehle.append(("", [sys.executable, "-c", STOPP_PY, str(player_sperre())]))
    if stumm and kern_python() is not None:
        # Ohne Quelle trifft --stopp alle Aufträge, auch die wartenden
        befehle.append(("", ["/bin/bash", str(sprechen_sh()), "--stopp"]))
    erreicht, fehlt = [], []
    laeufe = []
    for ziel, befehl in befehle:
        try:
            laeufe.append((ziel, subprocess.Popen(befehl, stdin=subprocess.DEVNULL,
                                                  stdout=subprocess.DEVNULL,
                                                  stderr=subprocess.DEVNULL)))
        except OSError as e:
            log.error("Stummschalter auf %s nicht startbar: %s", ziel or HIER, e)
            if ziel:
                fehlt.append(ziel)
    # Parallel und mit einer Frist für alle: Der Prompt-Hook hat zehn Sekunden
    ende = time.monotonic() + STOPP_TIMEOUT
    for ziel, lauf in laeufe:
        fertig = _warten(lauf, max(0.0, ende - time.monotonic()))
        if ziel:
            (erreicht if fertig and lauf.returncode == 0 else fehlt).append(ziel)
    teile = ([HIER] if hier_ok else []) + ([f"auf {', '.join(erreicht)}"] if erreicht else [])
    orte = " und ".join(teile) or "nirgends"
    if stumm:
        satz = f"Gesprächsmodus: stumm {orte}. /sprechen laut hebt es auf."
        rest = "dort klingt es weiter"
    else:
        satz = f"Gesprächsmodus: wieder laut {orte}."
        rest = "dort bleibt es stumm, bis /sprechen laut es erreicht"
    if fehlt or not hier_ok:
        satz += f" Nicht erreicht: {', '.join([*([] if hier_ok else [HIER]), *fehlt])}; {rest}."
    protokollieren(f"Stummschalter {'an' if stumm else 'aus'}: {satz}")
    return satz


def taste_stumm() -> int:
    """Tastenkürzel: Stummschalter umlegen, je nachdem, ob dieses Gerät gerade stumm ist. Der
    Satz geht nach stdout, damit eine Kurzbefehle-App ihn anzeigen kann."""
    print(stumm_schalten(stumm_seit() is None))
    return 0


def sprechen_lassen(eingabe: dict, text: str) -> None:
    """Text mit Stimme, Sitzung und Ansage an den Dienst, über Gerätewahl oder Fernbetrieb in
    einem Hintergrundprozess, sonst direkt."""
    sitzung = str(eingabe.get("session_id") or "")
    quelle = ["--quelle", sitzung] if sitzung else []
    name = ansage(eingabe) if quelle and os.environ.get("SPRECHEN_ANSAGE") != "0" else ""
    sprechen = ["-v", projekt_stimme(eingabe),
                "-t", os.environ.get("SPRECHEN_TEMPO", TEMPO),
                "--lauter", os.environ.get("SPRECHEN_LAUTER", LAUTER), *quelle,
                *(["--ansage", name] if name else [])]
    if os.environ.get("SPRECHEN_ENTFERNT") or geraete():
        try:
            wiedergabe_starten(sprechen, text, sitzung)
        except OSError as e:
            log.error("Wiedergabe nicht startbar: %s", e)
    elif stumm_seit() is not None:
        log.info("stumm geschaltet, die Antwort bleibt still")
    else:
        aufrufen([*sprechen, "-"], text)


def hinweis(eingabe: dict) -> str:
    """Satz für einen Notification-Hook; leer, wenn der Typ keinen hat oder der
    Gesprächsmodus der Sitzung nicht erkennbar an ist."""
    satz = HINWEISE.get(str(eingabe.get("notification_type") or ""), "")
    if not satz:
        return ""
    zustand = gespraechsmodus(eingabe)
    if zustand != "an":
        log.info("Hinweis %s ohne Ton: Gesprächsmodus %s", eingabe.get("notification_type"),
                 zustand or "nicht erkennbar")
        return ""
    if "AskUserQuestion" in str(eingabe.get("message") or ""):
        return RUECKFRAGE
    return satz


def marke_im_zug(transcript: str) -> str:
    """Inhalt der letzten Sprechmarke in den Texten von Claude seit der letzten Eingabe; leer
    ohne Marke. Gelesen wird nur das Ende des Transkripts (ZUG_FENSTER): Vor einer Rückfrage
    steht die Marke im Text direkt davor. Eine Eingabe ist ein Eintrag des Nutzers, der kein
    Werkzeugergebnis ist; die Antwort auf AskUserQuestion kommt als Werkzeugergebnis."""
    with open(transcript, "rb") as datei:
        datei.seek(0, os.SEEK_END)
        datei.seek(max(0, datei.tell() - ZUG_FENSTER))
        # Getrennt nur an \n: JSON lässt U+2028 und U+0085 unmaskiert, und splitlines trennte
        # dort einen Eintrag in zwei unlesbare Hälften
        zeilen = datei.read().split(b"\n")
    for zeile in reversed(zeilen):
        try:
            eintrag = json.loads(zeile.decode("utf-8", errors="replace"))
        except ValueError:
            continue  # auch die angeschnittene erste Zeile des Fensters
        if not isinstance(eintrag, dict):
            continue
        nachricht = eintrag.get("message")
        inhalt = nachricht.get("content") if isinstance(nachricht, dict) else None
        if eintrag.get("type") == "user" and not eintrag.get("isMeta"):
            if isinstance(inhalt, str) or (isinstance(inhalt, list) and not any(
                    isinstance(b, dict) and b.get("type") == "tool_result" for b in inhalt)):
                return ""
        elif eintrag.get("type") == "assistant" and isinstance(inhalt, list):
            texte = [b.get("text", "") for b in inhalt
                     if isinstance(b, dict) and b.get("type") == "text"]
            text = gesprochener_text("\n".join(str(t) for t in texte))
            if text:
                return text
    return ""


def _gesprochen_pfad(sitzung: str) -> Path:
    return zustand_ordner() / "gesprochen" / _kennung(sitzung)


def gesprochen_merken(sitzung: str, text: str, quelle: str) -> None:
    """Hält fest, welche Marke zuletzt gesprochen wurde und von welchem Hook (GESPROCHEN_*);
    so spricht keiner der beiden Hooks dieselbe Marke ein zweites Mal."""
    if not sitzung:
        return
    ziel = _gesprochen_pfad(sitzung)
    try:
        ziel.parent.mkdir(parents=True, exist_ok=True)
        _alte_wegraeumen(ziel.parent)
        ziel.write_text(f"{quelle} {hashlib.sha256(text.encode()).hexdigest()}\n",
                        encoding="utf-8")
    except OSError as e:
        log.error("Gesprochene Marke nicht festgehalten: %s", e)


def gesprochen_vergessen(sitzung: str) -> None:
    """Für den Prompt-Hook: Mit einer neuen Eingabe beginnt ein neuer Zug. Eine gleichlautende
    Marke darin ist eine neue Antwort und klingt wieder, auch im Notification-Hook."""
    if not sitzung:
        return
    try:
        _gesprochen_pfad(sitzung).unlink(missing_ok=True)
    except OSError as e:
        log.error("Gesprochene Marke nicht vergessen: %s", e)


def gesprochen_von(sitzung: str, text: str) -> str:
    """Welcher Hook diese Marke zuletzt gesprochen hat (GESPROCHEN_*), sonst leer."""
    if not sitzung:
        return ""
    try:
        quelle, wert = _gesprochen_pfad(sitzung).read_text(encoding="utf-8").split()[:2]
    except (OSError, ValueError):
        return ""
    return quelle if wert == hashlib.sha256(text.encode()).hexdigest() else ""


def offene_marke(eingabe: dict) -> str:
    """Für den Notification-Hook: die Marke im laufenden Zug, die noch kein Hook gesprochen hat.
    Schreibt Claude vor einer Rückfrage die Antwort samt Marke, endet der Zug erst nach der
    Antwort des Nutzers, und der Stop-Hook käme zu spät oder sähe die Marke nie."""
    transcript = str(eingabe.get("transcript_path") or "")
    sitzung = str(eingabe.get("session_id") or "")
    if not transcript:
        return ""
    try:
        text = marke_im_zug(transcript)
    except (OSError, ValueError) as e:  # ValueError: Nullbyte im Pfad
        log.error("Transkript nicht lesbar: %s", e)
        return ""
    if not text or gesprochen_von(sitzung, text):
        return ""
    gesprochen_merken(sitzung, text, GESPROCHEN_HINWEIS)
    return text


# --- Einstellungen je Gerät ----------------------------------------------------------------

def konfig_pfad() -> Path:
    basis = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(basis) / "stimmwerk" / "sprechen.conf"


def konfig_lesen(pfad: Path) -> tuple[dict[str, str], list[str]]:
    """Werte aus der Einstellungsdatei und Meldungen zu Zeilen, die nicht gelten. Eine Zeile
    je Variable, NAME=WERT, Werte wie in der Shell gequotet; # beginnt einen Kommentar. Ohne
    Datei leer."""
    try:
        if pfad.exists() and not pfad.is_file():
            # Eine Pipe an dieser Stelle hielte den Hook beim Lesen fest
            return {}, [f"{pfad} ist keine Datei"]
        text = pfad.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return {}, []
    except (OSError, UnicodeDecodeError) as e:
        return {}, [f"{pfad} nicht lesbar: {e}"]
    werte: dict[str, str] = {}
    meldungen = []
    for nummer, zeile in enumerate(text.splitlines(), 1):
        zeile = zeile.strip()
        if not zeile or zeile.startswith("#"):
            continue
        name, gleich, wert = zeile.partition("=")
        name = name.strip()
        if name == "SPRECHEN_AUS":
            meldungen.append(f"Zeile {nummer}: SPRECHEN_AUS gehört in die Umgebung des "
                             "Dienstes ohne Nutzer, die Datei machte das ganze Gerät stumm")
            continue
        if not gleich or name not in KONFIG_NAMEN:
            meldungen.append(f"Zeile {nummer}: {name or zeile} ist keine Einstellung "
                             f"({', '.join(KONFIG_NAMEN)})")
            continue
        if "\0" in wert:
            # os.environ nähme den Wert nicht, der Hook endete mit einem Traceback
            meldungen.append(f"Zeile {nummer}: {name} enthält ein Nullzeichen")
            continue
        try:
            teile = shlex.split(_ohne_kommentar(wert))
            # Ein Wort, auch gequotet mit Leerzeichen ('a b'), gilt wie geschrieben; mehrere
            # bleiben ein Befehl, den SPRECHEN_PLAYER wieder zerlegt
            werte[name] = teile[0] if len(teile) == 1 else shlex.join(teile)
        except ValueError as e:
            meldungen.append(f"Zeile {nummer}: {name} nicht lesbar ({e})")
    return werte, meldungen


def _ohne_kommentar(wert: str) -> str:
    """Wert bis vor den Kommentar. # beginnt ihn wie in der Shell nur am Anfang eines Worts
    und außerhalb von Anführungszeichen; shlex sähe ihn auch mitten im Wort (a#b). Eine Kopie
    steht in sprechdienst.py (SPRECHDIENST_LEERLAUF), ein Test hält beide gleich."""
    offen = ""  # offenes Anführungszeichen
    maskiert = False
    wortanfang = True
    for i, zeichen in enumerate(wert):
        davor, wortanfang = wortanfang, False
        if maskiert:
            maskiert = False
        elif offen:
            if zeichen == offen:
                offen = ""
            elif zeichen == "\\" and offen == '"':
                maskiert = True
        elif zeichen == "\\":
            maskiert = True
        elif zeichen in "'\"":
            offen = zeichen
        elif zeichen == "#" and davor:
            return wert[:i]
        elif zeichen.isspace():
            wortanfang = True
    return wert


# Namen, die konfig_anwenden aus der Datei gesetzt hat: Für das Stoppwort gilt das Präfix des
# Stop-Hooks davor (stopp_geraete)
AUS_DATEI: set[str] = set()


def konfig_anwenden(melden: bool = True) -> None:
    """Einstellungsdatei als Vorgabe in die Umgebung: Was schon gesetzt ist (Präfix im
    Hook-Befehl, env in settings.json), gilt vor der Datei. Ohne melden schweigt es zu Zeilen,
    die nicht gelten; pruefen nennt sie selbst."""
    werte, meldungen = konfig_lesen(konfig_pfad())
    for meldung in meldungen if melden else ():
        log.error("Einstellungen: %s", meldung)
    for name, wert in werte.items():
        if name not in os.environ:
            os.environ[name] = wert
            AUS_DATEI.add(name)


# --- pruefen -----------------------------------------------------------------------------

def settings_pfad() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "settings.json"


def _eigene(name: str) -> bool:
    """Variable dieser Integration: SPRECHEN_* und die Leerlaufzeit des Dienstes, den der
    Stop-Hook startet und der seine Umgebung erbt."""
    return name.startswith("SPRECHEN_") or name == LEERLAUF_DIENST


def hooks_lesen(daten: dict) -> tuple[dict[str, str], dict[str, list[str]],
                                       dict[str, dict[str, str]]]:
    """Aus settings.json: die SPRECHEN_*-Variablen und SPRECHDIENST_LEERLAUF unter env, je
    Ereignis die Unterbefehle dieses Skripts, die dort eingetragen sind, und je Ereignis
    dieselben Variablen vor dem Befehl mit dem passenden Unterbefehl (beim ersten solchen
    Eintrag)."""
    env = daten.get("env")
    umgebung = {k: str(v) for k, v in (env.items() if isinstance(env, dict) else ())
                if _eigene(k)}
    eingetragen: dict[str, list[str]] = {}
    praefixe: dict[str, dict[str, str]] = {}
    hooks = daten.get("hooks") or {}
    for ereignis, gruppen in hooks.items() if isinstance(hooks, dict) else ():
        for gruppe in gruppen if isinstance(gruppen, list) else ():
            for hook in (gruppe.get("hooks") or []) if isinstance(gruppe, dict) else ():
                befehl = str(hook.get("command") or "") if isinstance(hook, dict) else ""
                if "claude_sprechen.py" not in befehl:
                    continue
                try:
                    teile = shlex.split(befehl)
                except ValueError:
                    teile = befehl.split()
                skript = next((i for i, t in enumerate(teile)
                               if t.endswith("claude_sprechen.py")), -1)
                unterbefehl = teile[skript + 1] if 0 <= skript < len(teile) - 1 else ""
                eingetragen.setdefault(ereignis, []).append(unterbefehl)
                if unterbefehl != HOOKS.get(ereignis) or ereignis in praefixe:
                    continue
                praefix = praefixe[ereignis] = {}
                for teil in teile:
                    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", teil):
                        break
                    name, wert = teil.split("=", 1)
                    if _eigene(name):
                        praefix[name] = wert
    return umgebung, eingetragen, praefixe


def _abweichungen(umgebung: dict[str, str], praefixe: dict[str, dict[str, str]],
                  datei: dict[str, str] | None = None) -> list[tuple[str, bool]]:
    """Variablen, die zwischen den Hooks abweichen, die sie nutzen, als Text und ob das ein
    Problem ist. Je Hook gilt die Einstellungsdatei, darüber env aus settings.json, darüber
    das Präfix."""
    meldungen = []
    for namen, ereignisse, problem in VERGLEICH:
        dabei = [e for e in ereignisse if e in praefixe]
        for name in namen:
            werte = {e: {**(datei or {}), **umgebung, **praefixe[e]}.get(name) for e in dabei}
            if len(set(werte.values())) > 1:
                meldungen.append((f"{name} weicht ab: " + ", ".join(
                    f"{e} {w if w is not None else '(nicht gesetzt)'}"
                    for e, w in werte.items()), problem))
    return meldungen


def _lauf(befehl: list[str], frist: float) -> tuple[int, str, str]:
    """Befehl mit Frist; Rückgabe Exit-Code (124 bei Zeitablauf), stdout, letzte stderr-Zeile."""
    try:
        lauf = subprocess.run(befehl, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              timeout=frist)
    except subprocess.TimeoutExpired:
        return 124, "", f"keine Antwort nach {frist:g} s"
    except OSError as e:
        return 127, "", str(e)
    fehler = lauf.stderr.strip().splitlines()
    return lauf.returncode, lauf.stdout, fehler[-1] if fehler else ""


def _version_hier() -> str:
    # Erst VERSION (Bundle der App): Ohne Command Line Tools öffnete git einen Dialog
    try:
        version = (REPO / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        version = ""
    if version:
        return version
    rc, aus, _ = _lauf(["git", "-C", str(REPO), "describe", "--tags", "--always", "--dirty"],
                       STOPP_TIMEOUT)
    return aus.strip() if rc == 0 and aus.strip() else "unbekannt"


def _dienst(rc: int, aus: str, fehler: str) -> tuple[str, bool]:
    """Ausgabe von sprechen.sh --status als Text und ob sie ein Problem zeigt."""
    try:
        status = json.loads(aus)
    except ValueError:
        return f"sprechen.sh scheiterte ({rc}): {fehler or 'keine Ausgabe'}", True
    if not isinstance(status, dict):
        return f"sprechen.sh --status lieferte kein JSON-Objekt: {aus.strip()[:80]}", True
    zustand = status.get("zustand")
    if zustand == "aus":
        return "Dienst aus, startet beim ersten Auftrag", False
    if zustand == "fehler" or not status.get("ok"):
        return f"Dienst mit Fehler: {status.get('fehler') or zustand}", True
    text = f"Dienst {zustand}"
    if status.get("version"):
        text += f", {status['version']}"
    if status.get("kern"):
        # Klon und App teilen sich den Dienst; welcher ihn gestartet hat, bestimmt, was klingt
        text += f", aus {status['kern']}"
    # Ohne Absenkung klingt jeder Atemzug; ein Dienst vor v0.20.0 kennt das Feld nicht
    if status.get("atem") in ("fehlt", "fehler"):
        return f"{text}; Atem wird nicht abgesenkt ({status['atem']}, siehe Protokoll)", True
    return text, False


def pruefen() -> int:
    """Einrichtung dieses Geräts prüfen und Zeile für Zeile melden; Exit 1, wenn etwas fehlt.
    Liest kein stdin und gehört in kein Hook-Ereignis."""
    probleme = 0
    hinweise = 0

    def melden(bereich: str, text: str, problem: bool = False, hinweis: bool = False) -> None:
        nonlocal probleme, hinweise
        probleme += problem
        hinweise += hinweis and not problem
        stufe = "FEHLER: " if problem else "Hinweis: " if hinweis else ""
        print(f"{bereich:<9} {stufe}{text}")

    pfad = settings_pfad()
    try:
        daten = json.loads(pfad.read_text(encoding="utf-8"))
        if not isinstance(daten, dict):
            raise ValueError("kein JSON-Objekt")
    except (OSError, ValueError) as e:
        melden("Hooks", f"{pfad} nicht lesbar: {e}", True)
        daten = {}
    umgebung, eingetragen, praefixe = hooks_lesen(daten)
    datei, meldungen = konfig_lesen(konfig_pfad())
    if datei or meldungen:
        melden("Datei", f"{konfig_pfad()}: {len(datei)} Einstellung(en)")
    for meldung in meldungen:
        melden("Datei", meldung, True)
    if daten:
        for ereignis, unterbefehl in HOOKS.items():
            gefunden = eingetragen.get(ereignis, [])
            if unterbefehl in gefunden:
                melden("Hooks", f"{ereignis}: {unterbefehl}")
            elif gefunden:
                melden("Hooks", f"{ereignis} ruft {', '.join(gefunden)} auf statt {unterbefehl}",
                       True)
            else:
                melden("Hooks", f"{ereignis} fehlt" +
                       ("" if ereignis in HOOKS_NOETIG else " (optional)"),
                       ereignis in HOOKS_NOETIG)
        for text, problem in _abweichungen(umgebung, praefixe, datei):
            melden("Hooks", text, problem, hinweis=True)
    # Wie beim Stop-Hook: Claude Code gibt ihm seine Umgebung samt env aus settings.json, das
    # Präfix vor dem Befehl gilt vor beidem. Die Umgebung hier steht für die von Claude Code;
    # die Einstellungsdatei hat main schon als Vorgabe eingetragen
    os.environ.update({**umgebung, **praefixe.get("Stop", {})})
    aus = os.environ.get("SPRECHEN_AUS") == "1"
    for name in sorted(k for k in os.environ if _eigene(k)):
        if not (aus and name == "SPRECHEN_AUS"):  # dafür folgt der Hinweis
            melden("Variable", f"{name}={os.environ[name]}")
    if aus:
        melden("Variable", "SPRECHEN_AUS=1: alle Hooks tun nichts, gedacht für Dienste ohne Nutzer",
               hinweis=True)
    paare, falsch = stimmen_paare(os.environ.get("SPRECHEN_STIMMEN", ""))
    vorhanden = vorhandene_stimmen()
    for teil in falsch:
        melden("Stimme", f"SPRECHEN_STIMMEN: {teil} ist kein Paar Projekt=Stimme", True)
    for name, stimme in paare.items():
        if vorhanden and stimme not in vorhanden:
            melden("Stimme", f"SPRECHEN_STIMMEN: {stimme} für {name} gibt es nicht "
                   f"({', '.join(sorted(vorhanden))}), dort spricht SPRECHEN_STIMME", True)

    hier = _version_hier()
    melden("Version", f"{hier} ({'diese App' if im_bundle(REPO) else 'dieser Klon'})")
    ziel = os.environ.get("SPRECHEN_ENTFERNT", "")
    if ziel:
        rc, aus, fehler = _lauf(entfernter_befehl(ziel, ["--status"]), STOPP_TIMEOUT)
        if rc == 255 or rc == 124:
            melden("Rechnen", f"{ziel}: ssh antwortet nicht ({fehler})", True)
        else:
            text, problem = _dienst(rc, aus, fehler)
            # Auf dem Mac erst VERSION, wie _version_hier: Zeigt SPRECHEN_ENTFERNT_REPO ins
            # Bundle der App, gibt es dort kein git-Repo
            rc_v, version, _ = _lauf(["ssh", *SSH_OPTIONEN, ziel,
                                      f"cat {_fern_pfad('VERSION')} 2>/dev/null || "
                                      f"git -C {_fern_pfad('')} describe --tags --always --dirty"],
                                     STOPP_TIMEOUT)
            version = version.strip() if rc_v == 0 and version.strip() else "unbekannt"
            abweichung = "" if version == hier else f", anders als hier ({hier})"
            melden("Rechnen", f"{ziel}: ssh ok, {version}{abweichung}, {text}", problem)
    else:
        rc, aus, fehler = _lauf(["/bin/bash", str(sprechen_sh()), "--status"], STOPP_TIMEOUT)
        text, problem = _dienst(rc, aus, fehler)
        melden("Rechnen", f"{HIER}: {text}", problem)

    # Einen Player hier braucht nur der Fernbetrieb; sonst spielt der Dienst selbst
    if ziel and (not geraete() or HIER in geraete()):
        player = player_befehl()
        melden("Player", f"{HIER}: {player[0] if player else 'keiner gefunden'}", not player)

    try:
        grenze = float(os.environ.get("SPRECHEN_LEERLAUF", LEERLAUF_MAX))
    except ValueError:
        grenze = LEERLAUF_MAX
    # Ein schlafendes Gerät ist der Normalfall der Gerätewahl, es spielt dann ein anderes.
    # Ein Fehler ist es erst, wenn keines antwortet
    befunde: list[tuple[str, bool, bool]] = []  # Text, Problem, ssh antwortet nicht
    # Ein Hinweis, kein Fehler: Wer im Meeting stumm schaltet und es vergisst, soll es hier sehen
    stille: list[tuple[str, float]] = []
    if stumm_seit() is not None:
        stille.append((HIER, stumm_seit() or 0.0))
    for geraet in geraete():
        if geraet == HIER:
            befehl = _leerlauf_befehl(HIER)
        else:
            befehl = ["ssh", *SSH_OPTIONEN, geraet,
                      f'echo "leerlauf $({LEERLAUF})"; echo "player $({FERN_PLAYER_NAME})"; '
                      f"{FERN_STUMM_LESEN}"]
        rc, aus, fehler = _lauf(befehl, ERKENNUNG_TIMEOUT)
        if geraet != HIER and rc in (124, 255):
            befunde.append((f"{geraet}: ssh antwortet nicht ({fehler})", True, True))
            continue
        werte = dict(zeile.split(" ", 1) for zeile in aus.splitlines() if " " in zeile)
        zeile = next((z for z in aus.splitlines() if z.startswith(STUMM)), None)
        if geraet != HIER and zeile is not None:
            zeit = zeile[len(STUMM):].strip()
            stille.append((geraet, float(zeit) if zeit.isdigit() else 0.0))
        sekunden = (werte.get("leerlauf", "") if geraet != HIER else aus).strip()
        teile = []
        problem = False
        if sekunden.isdigit():
            teile.append(f"Leerlauf {sekunden} s" +
                         (f", über {grenze:g} s: dort spräche es nicht" if int(sekunden) > grenze
                          else ""))
        else:
            teile.append("keine Leerlaufzeit (weder ioreg noch GNOME)")
            problem = True
        if geraet != HIER:
            name = werte.get("player", "").strip()
            teile.append(f"Player {name}" if name
                         else "kein Player (paplay, ffmpeg, ffplay, Stimmwerk.app)")
            problem = problem or not name
        befunde.append((f"{geraet}: {', '.join(teile)}", problem, False))
    keines = all(stumm for _, _, stumm in befunde)
    for text, problem, stumm in befunde:
        melden("Gerät", text, problem and (keines or not stumm), hinweis=stumm)
    for geraet, seit in stille:
        melden("Stumm", f"{geraet}{_seit(seit)}, /sprechen laut hebt es auf", hinweis=True)

    zusatz = f" ({hinweise} Hinweis{'e' if hinweise > 1 else ''})" if hinweise else ""
    print(f"Ergebnis: {'alles da' if not probleme else f'{probleme} Problem(e)'}{zusatz}")
    return 1 if probleme else 0


def main() -> int:
    bundle_abschirmen()
    if sys.argv[1:2] == ["datei"]:
        # Ein Befehl mit eigenen Optionen und Text, kein Hook
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")
        konfig_anwenden()
        return datei_befehl(sys.argv[2:])
    parser = argparse.ArgumentParser(description="Claude-Code-Hooks für den Sprechdienst")
    # abspielen ist intern: der Hintergrundprozess des Fernbetriebs
    parser.add_argument("ereignis", choices=["stop", "prompt", "start", "notification",
                                             "pruefen", "abspielen", "taste-stopp", "nochmal",
                                             "taste-stumm"])
    try:
        args = parser.parse_args()
    except SystemExit:
        # argparse endet bei falschem Argument mit Exit 2, und Exit 2 bei UserPromptSubmit
        # verwirft jede Eingabe. Ein Tippfehler im Hook-Eintrag (etwa "Stop") darf das nicht
        return 0
    logging.basicConfig(stream=sys.stderr, level=logging.INFO, format=LOG_FORMAT,
                        datefmt=LOG_ZEIT)
    konfig_anwenden(melden=args.ereignis != "pruefen")

    if args.ereignis == "pruefen":
        return pruefen()
    # Tastenkürzel lesen kein stdin: Eine Kurzbefehle-App reicht womöglich nichts herein
    if args.ereignis == "taste-stopp":
        return taste_stopp()
    if args.ereignis == "nochmal":
        return nochmal()
    if args.ereignis == "taste-stumm":
        return taste_stumm()

    try:
        eingabe = json.load(sys.stdin)
    except ValueError:
        eingabe = {}
    if not isinstance(eingabe, dict):
        eingabe = {}

    # Ein Dienst ohne Nutzer, der die Einstellungen des Nutzers lädt: kein Modus, kein Ton, und
    # ein „Psst“ in seiner Eingabe geht an Claude. stdin ist gelesen, damit Claude Code beim
    # Schreiben nicht auf ein geschlossenes Rohr trifft
    if os.environ.get("SPRECHEN_AUS") == "1" and args.ereignis != "abspielen":
        return 0

    # Hooks gelten meist global. Ohne Sitzungskennung bräche eine Eingabe in einer zweiten
    # Sitzung die Antwort der ersten ab
    sitzung = str(eingabe.get("session_id") or "")

    if args.ereignis == "start":
        # Nach dem Kompaktieren gilt der Modus, den /sprechen in dieser Sitzung gesetzt hat;
        # nach /clear beginnt eine neue Sitzung und mit ihr der Ton
        gesetzt = modus_lesen(sitzung)
        if gesetzt is None:
            if eingabe.get("source") in ("resume", "fork", "compact"):
                # Ein Fork hat eine neue Kennung und damit keine Datei, sein Transkript aber
                # den Verlauf der Ausgangssitzung; ebenso eine Sitzung von vor v0.10.0 oder
                # eine, deren Datei weggeräumt ist (MODUS_HALTEN, Neustart bei XDG_RUNTIME_DIR)
                gesetzt = gespraechsmodus(eingabe)
            if sitzung:
                # Auch "an": Ohne Datei läsen Stop- und Notification-Hook jedes Mal das
                # Transkript, um den Modus zu erfahren
                try:
                    modus_schreiben(sitzung, gesetzt or "an")
                except OSError as e:
                    log.error("Modus nicht festgehalten: %s", e)
        if gesetzt == "aus":
            return 0
        try:
            if gesetzt == "datei":
                datei, stil = regeln(DATEI_ABSCHNITT, DATEI_BESTAETIGEN), regeln(KNAPP, WAS_SONST)
                teil = f"{datei}\n\n{KNAPP}\n\n{stil}" if datei and stil else ""
            else:
                teil = regeln()
        except OSError as e:
            log.error("sprechen.md nicht lesbar: %s", e)
            return 0
        if not teil:
            log.error("Regeln in %s nicht gefunden", COMMAND)
            return 0
        vorspann = VORSPANN_DATEI if gesetzt == "datei" else VORSPANN
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart",
                                                 "additionalContext": vorspann + teil}},
                         ensure_ascii=False))
        return 0

    if args.ereignis == "abspielen":
        try:
            return abspielen(eingabe)
        except (OSError, KeyError, TypeError) as e:
            log.error("Wiedergabe gescheitert: %s", e)
            return 1

    quelle = ["--quelle", sitzung] if sitzung else []
    entfernt = os.environ.get("SPRECHEN_ENTFERNT", "")

    if args.ereignis == "prompt":
        prompt = str(eingabe.get("prompt", ""))
        schalter = schalter_aus_eingabe(prompt)
        if schalter:
            # Wie beim Stoppwort erreicht die Eingabe Claude nicht: Der Modus der Sitzung bleibt,
            # und eine Antwort mit Marke bliebe ohnehin still
            print(json.dumps({"decision": "block", "reason": stumm_schalten(schalter == "stumm")},
                             ensure_ascii=False))
            return 0
        gesprochen_vergessen(sitzung)
        neu = modus_aus_eingabe(prompt)
        if neu and sitzung:
            try:
                modus_schreiben(sitzung, neu)
            except OSError as e:
                log.error("Modus nicht festgehalten: %s", e)
        # Eine neue Eingabe lässt die laufende Antwort zu Ende sprechen; die nächste reiht sich
        # dahinter ein. Nur ein Stoppwort oder SPRECHEN_UNTERBRECHEN=1 bricht ab
        stoppwort = ist_stoppwort(prompt)
        if stoppwort or os.environ.get("SPRECHEN_UNTERBRECHEN") == "1":
            ausgabe_stoppen(sitzung, quelle, entfernt, fremd=stoppwort)
        if stoppwort:
            # Claude bekommt das Stoppwort nicht; der Grund steht nur für den Nutzer da
            print(json.dumps({"decision": "block", "reason": "Gesprächsmodus: Ausgabe gestoppt."},
                             ensure_ascii=False))
        return 0

    if args.ereignis == "notification":
        text = hinweis(eingabe)
        # Erst die Antwort, dann der Satz, warum Claude wartet; hinweis prüft den Modus
        marke = offene_marke(eingabe) if text else ""
        if marke:
            text = f"{marke} {text}"
    elif modus_lesen(sitzung) in ("aus", "datei"):
        # Eine Marke trotz /sprechen aus, etwa zitiert; im Datei-Modus käme sie doppelt
        text = ""
    else:
        text = gesprochener_text(str(eingabe.get("last_assistant_message", "")))
        if text and gesprochen_von(sitzung, text) == GESPROCHEN_HINWEIS:
            # Die Marke stand vor einer Rückfrage und klang schon; danach kam kein neuer Text.
            # Kein Ersatzsatz: Er sagte „Fertig“, obwohl die Antwort schon gesprochen ist
            log.info("Marke schon vor der Rückfrage gesprochen")
            gesprochen_merken(sitzung, text, GESPROCHEN_STOP)
            return 0
        if text:
            gesprochen_merken(sitzung, text, GESPROCHEN_STOP)
        if not text and not pausiert(eingabe) and gespraechsmodus(eingabe) == "an":
            # Die Zeile zählt, wie oft Claude die Marke vergisst
            protokollieren(f"Antwort ohne Sprechmarke, Ersatzsatz ({_kennung(sitzung)})")
            text = ERSATZ
    if text:
        sprechen_lassen(eingabe, text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
