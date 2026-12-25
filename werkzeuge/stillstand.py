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

Hängt nicht der Aufruf, sondern coreaudiod selbst (24.12.2026, von 01:47 bis 09:25 Uhr), hilft auch
ein neuer Prozess nicht. Ob das so ist, fragt CoreAudio in einem eigenen Prozess (mikrofon.py
--probe). Der Dienst meldet es und liefert weiter an andere Geräte; neu starten kann coreaudiod nur
jemand mit Administratorrechten, und Stimmwerk tut es nie von selbst: Ob gerade jemand telefoniert
oder aufnimmt, weiß nur coreaudiod.
"""

import faulthandler
import json
import logging
import os
import signal
import socket
import struct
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
# So lange wartet der Dienst nach dem Laden auf den Import der Tonausgabe, der auf coreaudiod warten
# kann; danach bedient er Lieferungen ohne sie. Ab dann gilt coreaudiod auch als verdächtig. Von 431
# Ladevorgängen dauerten 95 % höchstens 9,5 s, samt Modell
TON_WARTEN = 10.0
# Probe, ob coreaudiod antwortet: Eine Antwort bis PROBE_LANGSAM heißt gesund (gemessen 0,3 bis
# 0,4 s, 3 bis 8 s kommen auch ohne Hänger vor), keine bis PROBE_FRIST heißt, es hängt. Einzelne
# Aufrufe laufen in Core Audio nach 30 s ab, die Frist liegt dahinter
PROBE_LANGSAM = 10.0
PROBE_FRIST = 35.0
PROBE_RUHE = 30.0  # Sekunden vom Ende einer Probe bis zur nächsten, solange der Verdacht bleibt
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
# Wer den Dienst beendet (absender): Obergrenze für die Dauer und für die Zahl der Prozesse.
# Zusammen mit BEENDEN_STOPP in sprechdienst.py muss sie unter BEENDEN_ANTWORT bleiben
ABSENDER_FRIST = 1.0
ABSENDER_TIEFE = 8


class CoreAudio:
    """Ob coreaudiod antwortet, gefragt über eine Probe in einem eigenen Prozess. runde() läuft im
    Takt der Aufsicht und wartet nie. haengt ist None (unbekannt), False (antwortet) oder True, und
    True endet nur mit einer Probe, die rechtzeitig antwortet: Der Import der Tonausgabe kehrte am
    24.12.2026 zweimal zurück, während coreaudiod weiter hing.

    Es läuft höchstens eine Probe. Hängt sie, bleibt sie stehen, bis sie zurückkehrt; dann prüft
    eine frische nach. Regelmäßig beendete Proben könnten den Hänger verschlimmern (JUCE, Issue
    1686: ein getöteter Client verklemmte coreaudiod). Endet der Dienst, endet sie selbst."""

    def __init__(self, befehl: list[str]):
        self.befehl = befehl
        self.haengt: bool | None = None
        self.seit = 0.0  # Beginn des Hängers (monotonic)
        self._probe: subprocess.Popen | None = None
        self._beginn = 0.0  # Start der laufenden Probe
        self._naechste = 0.0  # frühester Start der nächsten
        self._spaete = 0  # Proben in Folge, die spät mit einem Fehler endeten
        self._gescheitert = False  # sofortiger Fehler schon im Protokoll

    def offen(self) -> bool:
        """Hängt coreaudiod, oder ist eine Probe noch ohne Antwort?"""
        return bool(self.haengt) or self._probe is not None

    def gesund(self) -> None:
        """coreaudiod hat geantwortet."""
        if self.haengt:
            log.warning("Core Audio antwortet wieder nach %d s", time.monotonic() - self.seit)
        self.haengt, self.seit, self._spaete, self._gescheitert = False, 0.0, 0, False

    def _urteil(self, seit: float) -> None:
        if self.haengt:
            return
        self.haengt, self.seit = True, seit
        log.error("Core Audio antwortet seit %d s nicht, hier klingt nichts; Lieferungen an andere "
                  "Geräte laufen weiter. Neu starten: sudo killall coreaudiod",
                  time.monotonic() - seit)

    def runde(self, verdacht_seit: float) -> None:
        """verdacht_seit: seit wann etwas auf einen Hänger deutet (monotonic), 0 ohne Verdacht."""
        jetzt = time.monotonic()
        if self._probe is not None:
            rc, dauer = self._probe.poll(), jetzt - self._beginn
            if rc is None:
                if dauer >= PROBE_FRIST:
                    self._urteil(min(self._beginn, verdacht_seit or self._beginn))
                return
            self._probe = None
            self._auswerten(rc, dauer, verdacht_seit)
        if (verdacht_seit or self.haengt or self._spaete) and jetzt >= self._naechste:
            self._starten()

    def _auswerten(self, rc: int, dauer: float, verdacht_seit: float) -> None:
        if dauer >= PROBE_LANGSAM:
            # Spät: gleich noch einmal. Auch ein Neustart von coreaudiod beendet eine wartende
            # Probe mit einem Fehler, erst der zweite in Folge zählt
            self._naechste = 0.0
            self._spaete = self._spaete + 1 if rc else 0
            if self._spaete >= 2:
                self._urteil(min(self._beginn, verdacht_seit or self._beginn))
            return
        self._naechste = time.monotonic() + PROBE_RUHE
        if rc == 0:
            self.gesund()
            return
        self._unbekannt(f"Exit {rc}")

    def _unbekannt(self, grund: str) -> None:
        self._spaete = 0
        if not self.haengt:
            self.haengt = None
        if not self._gescheitert:
            self._gescheitert = True
            log.warning("Ob Core Audio antwortet, ist unbekannt: Probe gescheitert (%s)", grund)

    def _starten(self) -> None:
        self._beginn = time.monotonic()
        try:
            self._probe = subprocess.Popen([*self.befehl, str(os.getpid())],
                                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                           stderr=subprocess.DEVNULL)
        except OSError as e:
            self._naechste = self._beginn + PROBE_RUHE
            self._unbekannt(str(e))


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


# --- Wer den Dienst beendet --------------------------------------------------------------

def gegenstelle_pid(conn: socket.socket) -> int | None:
    """PID des Prozesses am anderen Ende eines Unix-Sockets, vom Kernel und nicht vom Aufrufer;
    None unter Windows (TCP) und wenn das System sie nicht nennt."""
    try:
        if sys.platform == "darwin":
            return conn.getsockopt(0, 2)  # SOL_LOCAL, LOCAL_PEERPID (sys/un.h), fehlt im Modul
        if sys.platform.startswith("linux"):
            return struct.unpack("3i", conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED,
                                                       12))[0]
    except OSError:
        pass
    return None


def _prozess(pid: int, frist: float) -> tuple[str, int] | None:
    """Name und Elternprozess, unter Linux aus /proc wie _befehl, sonst über ps; None, wenn es ihn
    nicht gibt. Ohne Argumente: Darin können Texte und Zugangsdaten stehen, und das Ergebnis geht
    ins Protokoll."""
    try:
        zeilen = Path(f"/proc/{pid}/status").read_text(encoding="utf-8", errors="replace")
        felder = dict(z.split(":", 1) for z in zeilen.splitlines() if ":" in z)
        return felder["Name"].strip(), int(felder["PPid"])
    except (OSError, KeyError, ValueError):
        pass
    try:
        lauf = subprocess.run(["ps", "-p", str(pid), "-o", "ppid=,comm="], capture_output=True,
                              text=True, timeout=frist, check=False)
        eltern, name = lauf.stdout.split(None, 1)
        return os.path.basename(name.strip()), int(eltern)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def absender(pid: int | None) -> str:
    """Der Prozess und seine Vorfahren fürs Protokoll, etwa „Python (812) < zsh (640) < claude
    (77)“: Der Aufruf von sprechen.sh allein sagt nicht, wer dahinter steht. „unbekannt“ ohne PID.
    Braucht höchstens ABSENDER_FRIST Sekunden und nennt dann, was bis dahin bekannt ist."""
    namen: list[str] = []
    ende = time.monotonic() + ABSENDER_FRIST
    while pid is not None and pid > 1 and len(namen) < ABSENDER_TIEFE:
        rest = ende - time.monotonic()
        prozess = _prozess(pid, rest) if rest > 0 else None
        if prozess is None:
            break
        namen.append(f"{prozess[0]} ({pid})")
        pid = prozess[1]
    return " < ".join(namen) or "unbekannt"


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
