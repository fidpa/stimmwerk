"""
stillstand.py - Hängender Sprechdienst: Fristen, Mitschnitt, Übergabe an den Nachfolger, hartes Ende

Gehört zu sprechdienst.py. Hier steht, was ohne Player und Modell auskommt; wann der Dienst steht
und was dann geschieht, entscheidet Dienst._aufsicht dort.

Anlass (24.12.2026): Ein Aufruf an die Tonausgabe kam nicht zurück und hielt dabei die Sperre des
Players. flush leerte den Puffer und brach den Stream sofort ab, der leere Puffer beendete ihn
zugleich von selbst. Treffen beide zusammen, warten in Core Audio zwei Threads über Kreuz: der
Abbruch mit der Sperre der Audio-Unit auf die des Geräts, der Ton-Thread umgekehrt. Nachgestellt
mit einem stillen Stream über BlackHole, drei Hänger in 1045 Abbrüchen. flush wartet deshalb erst
auf das eigene Ende (Player._ausklingen in sprechdienst.py); was trotzdem hängt, fängt dieser Teil
auf.

Im Prozess lässt sich ein Hänger nicht lösen (an einem davon gemessen): Ein Signal beendet den
Aufruf nicht, ein zweiter Stream hängt ebenfalls, Pa_Terminate auch, und damit jedes Ende über
sys.exit, weil sounddevice es dort aufruft. Es bleibt os._exit und ein neuer Prozess.
"""

import faulthandler
import json
import logging
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import sperre

log = logging.getLogger("sprechdienst")

# Ein Aufruf an die Tonausgabe (Stream öffnen, starten, beenden, abbrechen) gilt ab AUFRUF_MELDEN
# Sekunden im Status als hängend, ab AUFRUF_FRIST startet der Dienst neu. Vom Start bis zum ersten
# Block vergingen bis zum 24.12.2026 höchstens 2,3 s (2638 Aufträge), ein Abbruch dauert rund 0,2 s
AUFRUF_MELDEN = 5.0
AUFRUF_FRIST = 10.0
# So lange darf ein Auftrag, den der Dienst selbst spielt, ohne Fortschritt bleiben: kein Satz und
# kein Block gerechnet, keiner an das Gerät gegeben
FORTSCHRITT_FRIST = 60.0
# Beim Laden: So lange darf der Import von sounddevice samt der Wahl des Ausgabegeräts dauern, bis
# der Dienst es meldet. Pa_Initialize wartet dort ohne Frist auf coreaudiod. Neu gestartet wird
# dann nicht: Am 24.12.2026 hing auch jeder neue Prozess an derselben Stelle, und der wartende lud
# von selbst weiter, sobald coreaudiod neu gestartet war (nach 641 s)
LADEN_MELDEN = 30.0
LADEN = "laden"  # Name dieses Stillstands im Status
RUNDE = 1.0  # Sekunden zwischen zwei Blicken der Aufsicht
# Höchstens so viele Neustarts in NEUSTART_FENSTER Sekunden; danach startet erst der nächste Auftrag
# wieder einen Dienst
NEUSTART_HOECHSTENS = 2
NEUSTART_FENSTER = 600.0
NACHFOLGER = "SPRECHDIENST_NACHFOLGER"  # Umgebung: Der neue Dienst wartet auf die Sperre
NACHFOLGER_WARTEN = 10.0
UEBERGABE_ALTER = 120.0  # Sekunden; eine ältere Übergabe verfällt ungesprochen
AUSSTIEG_RC = 70  # Exit-Code des hängenden Dienstes, EX_SOFTWARE
MITSCHNITTE = 3  # so viele Mitschnitte bleiben
MITSCHNITT_FRIST = 15.0
# So lange hält ein Auftrag still, dessen Neustart von PortAudio hing, bis die Aufsicht den Dienst
# neu startet; sonst endete er als Fehler und käme nicht mit zum Nachfolger
AUFSICHT_WARTEN = MITSCHNITT_FRIST + 5.0
TERM_WARTEN = 5.0  # Sekunden nach SIGTERM bis SIGKILL
KILL_WARTEN = 3.0


def mitschnitt(ordner: Path) -> Path | None:
    """Stapel aller Threads nach ordner/haenger-<Zeit>-<PID>.txt: unter macOS mit sample auch die
    aus Core Audio, dahinter überall die aus Python. Die ältesten über MITSCHNITTE hinaus löscht
    er, nur nach diesem Muster. None, wenn nichts entstand; ein Fehler hält den Neustart nicht
    auf."""
    ziel = ordner / f"haenger-{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}.txt"
    try:
        ordner.mkdir(parents=True, exist_ok=True)
        if sys.platform == "darwin":
            try:
                subprocess.run(["/usr/bin/sample", str(os.getpid()), "1", "-file", str(ziel)],
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, timeout=MITSCHNITT_FRIST, check=False)
            except subprocess.TimeoutExpired:
                log.warning("sample nach %g s nicht fertig", MITSCHNITT_FRIST)
        with open(ziel, "a", encoding="utf-8") as datei:
            datei.write("\nStapel aus Python:\n")
            datei.flush()
            faulthandler.dump_traceback(datei, all_threads=True)
        for alt in sorted(ordner.glob("haenger-*.txt"))[:-MITSCHNITTE]:
            alt.unlink(missing_ok=True)
    except (OSError, ValueError) as e:
        log.warning("Kein Mitschnitt: %s", e)
        return None
    return ziel


# --- Übergabe an den Nachfolger ----------------------------------------------------------

def uebergabe_datei(socket_pfad: Path) -> Path:
    return socket_pfad.with_suffix(".uebergabe")


def uebergeben(socket_pfad: Path, inhalt: dict) -> bool:
    """inhalt für den Nachfolger ablegen, nur für den eigenen Benutzer lesbar, weil die Texte der
    wartenden Aufträge darin stehen."""
    ziel = uebergabe_datei(socket_pfad)
    neu = ziel.with_name(f".{ziel.name}.{os.getpid()}")
    try:
        with open(neu, "w", encoding="utf-8",
                  opener=lambda p, f: os.open(p, f, 0o600)) as datei:
            json.dump({**inhalt, "zeit": time.time()}, datei, ensure_ascii=False)
        os.replace(neu, ziel)
        return True
    except (OSError, TypeError, ValueError) as e:
        log.error("Wartende Aufträge nicht übergeben: %s", e)
        neu.unlink(missing_ok=True)
        return False


def uebernehmen(socket_pfad: Path) -> dict:
    """Übergabe eines hängenden Vorgängers, sonst {}. Die Datei ist danach weg, auch eine zu alte
    oder unlesbare: Ihr Inhalt soll nie zweimal klingen."""
    datei = uebergabe_datei(socket_pfad)
    try:
        roh = datei.read_text(encoding="utf-8")
        datei.unlink()
        inhalt = json.loads(roh)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        log.warning("Übergabe nicht lesbar: %s", e)
        return {}
    zeit = inhalt.get("zeit") if isinstance(inhalt, dict) else None
    if not isinstance(zeit, (int, float)) or not 0 <= time.time() - zeit <= UEBERGABE_ALTER:
        log.info("Übergabe zu alt, verworfen")
        return {}
    return inhalt


# --- Hartes Ende von außen ---------------------------------------------------------------

def _befehl(pid: str) -> list[str]:
    """Befehlszeile eines Prozesses, unter Linux aus /proc (schlanke Systeme haben kein ps), sonst
    über ps; leer, wenn es ihn nicht gibt."""
    try:
        return Path(f"/proc/{pid}/cmdline").read_bytes().decode("utf-8", "replace").split("\0")
    except OSError:
        pass
    try:
        return subprocess.run(["ps", "-ww", "-p", pid, "-o", "command="], capture_output=True,
                              text=True, check=False).stdout.split()
    except OSError:
        return []


def dienst_pid(socket_pfad: Path) -> int | None:
    """PID des Dienstes zu diesem Socket: aus der Sperrdatei, die er beim Start beschreibt, sonst
    aus der Zustandsdatei (ein Dienst vor dieser Fassung). Nur, wenn unter der PID wirklich ein
    Sprechdienst läuft: Eine liegengebliebene Datei kann auf einen fremden Prozess zeigen."""
    kandidaten = []
    try:
        kandidaten.append(socket_pfad.with_suffix(".lock").read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        pass
    try:
        zustand = json.loads(socket_pfad.with_suffix(".zustand").read_text(encoding="utf-8"))
        kandidaten.append(str(zustand["pid"]))
    except (OSError, ValueError, KeyError, TypeError):
        pass
    for wert in kandidaten:
        if wert.isdigit() and int(wert) > 1 and int(wert) != os.getpid():
            befehl = _befehl(wert)
            if "--dienst" in befehl and any("sprechdienst.py" in teil for teil in befehl):
                return int(wert)
    return None


def sperre_frei(socket_pfad: Path, frist: float) -> bool:
    """Warten, bis der Dienst seine Sperre freigibt, höchstens frist Sekunden. Er nimmt nach
    ende.set() bis zu einer Sekunde lang noch Verbindungen an und schließt sie ohne Antwort, ein
    Aufruf direkt danach meldete sonst „unbekannter Fehler“. Den Socket entfernt er vor der
    Sperre, auf ihn allein zu warten genügte nicht: Ein neuer Dienst in dieser Lücke fand die
    Sperre noch belegt und endete."""
    ende = time.monotonic() + frist
    while True:
        try:
            with open(socket_pfad.with_suffix(".lock"), "a") as datei:
                if sperre.versuchen(datei):
                    return True
        except OSError:
            return not socket_pfad.exists()
        if time.monotonic() > ende:
            return False
        time.sleep(0.1)


def hart_beenden(socket_pfad: Path) -> bool:
    """Dienst, der auf beenden nicht antwortet oder danach nicht endet: SIGTERM, nach TERM_WARTEN
    SIGKILL. Der Kernel gibt seine Sperre frei. Socket und Zustandsdatei bleiben nach SIGKILL
    liegen; hier räumt sie niemand weg, denn sie könnten schon dem nächsten Dienst gehören, und
    der ersetzt sie selbst. True, wenn die Sperre danach frei ist."""
    pid = dienst_pid(socket_pfad)
    if pid is None:
        log.error("Der Dienst antwortet nicht, und seine PID ist nicht zu ermitteln")
        return False
    for name, warten in (("SIGTERM", TERM_WARTEN), ("SIGKILL", KILL_WARTEN)):
        log.warning("Dienst %d endet nicht, %s", pid, name)
        try:
            os.kill(pid, getattr(signal, name))
        except ProcessLookupError:
            pass
        except OSError as e:
            log.error("%s an %d scheiterte: %s", name, pid, e)
            return False
        if sperre_frei(socket_pfad, warten):
            return True
    return False
