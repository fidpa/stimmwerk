"""
webseite.py - lokale Webseite: Text einfügen, Stimme und Tempo wählen, anhören, als MP3 speichern

Wird von webseite.sh aufgerufen und läuft im venv .venv dieses Ordners. Der Server braucht kein
Web-Framework, nur die Standardbibliothek und qwen.py (das numpy und soundfile lädt, aber kein
Modell). Die Seite selbst steht in webseite.html.

Usage:
    .venv/bin/python werkzeuge/webseite.py [--port N] [--ohne-browser]
    .venv/bin/python werkzeuge/webseite.py --einrichten [--port N]
    .venv/bin/python werkzeuge/webseite.py --entfernen

Was passiert:
    - Vertonen: Je Auftrag läuft qwen.py als eigener Prozess, derselbe Weg wie in vorlesen.sh. Der
      Server lädt kein Modell. Es rechnet immer nur ein Auftrag.
    - Tempo: ffmpeg macht aus der fertigen WAV eine MP3 im gewünschten Tempo, mit denselben
      Einstellungen wie vorlesen.sh. Neu gerechnet wird dafür nichts.
    - Geänderter Text: Mit derselben Stimme übernimmt er die Stücke, die gleich
      geblieben sind (stuecke_uebernehmen). Ein unveränderter Text entsteht ganz neu.
    - Ablage: ~/.cache/stimmwerk/vertonungen/<kennung>/ mit text.txt, ton.wav, stuecke/,
      ausgabe.txt (Ausgabe von qwen.py) und auftrag.json. Nach AUFBEWAHREN Tagen gelöscht, unter
      macOS vom Backup ausgenommen. Die Dateien liest nur das eigene Konto. Eine Sperre sorgt
      dafür, dass nie zwei Server dieselbe Ablage bedienen (sperren).
    - Protokoll auf stderr: Kennung, Beginn, Ende und Exit-Code, nie Text oder Stimme.

Schutz: Jede im Browser geöffnete Webseite kann Anfragen an 127.0.0.1 schicken. Deshalb bindet der
Server nur dort, nimmt nur die eigene Adresse als Host an (gegen DNS-Rebinding) und verlangt für
alles außer der Seite selbst Sec-Fetch-Site: same-origin, für Änderungen dazu den eigenen Origin
und application/json (Anfragen.pruefen). Ein anderes Programm auf demselben Rechner hält das nicht
ab, auch nicht unter einem anderen Konto: Es setzt die Köpfe selbst, und eine Anmeldung gibt es
nicht (SECURITY.md).

Exit-Codes: 0 in Ordnung, 1 Fehler (Port belegt, launchctl gescheitert), 2 falscher Aufruf.
"""

from __future__ import annotations

import argparse
import contextlib
import errno
import hashlib
import http.client
import http.server
import json
import logging
import math
import os
import plistlib
import re
import secrets
import select
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.parse
import wave
import webbrowser
from pathlib import Path

import qwen
import sperre

SCRIPT_DIR = Path(__file__).resolve().parent
SEITE = SCRIPT_DIR / "webseite.html"
ADRESSE = "127.0.0.1"
PORT = 8095
DIENST = "io.github.fidpa.stimmwerk.webseite"  # Name des LaunchAgents
SERVERNAME = "Stimmwerk-Webseite"  # daran erkennt ein zweiter Aufruf den laufenden Server
MAX_ZEICHEN = 20_000
ZUSTAENDE = ("rechnet", "fertig", "fehler", "abgebrochen")
PROTOKOLL_GRENZE = 1024 * 1024  # Bytes; ein größeres Protokoll beginnt beim nächsten Start neu
# Bytes einer Anfrage: MAX_ZEICHEN in der längsten JSON-Schreibweise (\uXXXX\uXXXX), dazu Luft
MAX_ANFRAGE = MAX_ZEICHEN * 12 + 4096
AUFBEWAHREN = 30  # Tage
FRIST = 30  # Sekunden ohne Daten, danach schließt der Server die Verbindung
WARTEN = 25  # Sekunden, die eine Frage nach dem Ende einer Vertonung höchstens offen bleibt
TEMPO_MIN, TEMPO_MAX, TEMPO_SCHRITT = 0.5, 2.0, 0.05
# Für die Schätzung auf der Seite, gemessen auf einem Mac mini M4 Pro am 22.12.2026
ZEICHEN_JE_TONSEKUNDE = 13.8
ZEICHEN_JE_RECHENSEKUNDE = 30.0
LADEZEIT = 4.0  # Sekunden, bis qwen.py das Modell geladen hat

KENNUNG_RE = re.compile(r"[0-9a-f]{32}")
WEG_RE = re.compile(r"/vertonungen/([0-9a-f]{32})/(text|ton\.mp3|ende|tempo|erneut|"
                    r"abbrechen|loeschen)")
TEMPO_RE = re.compile(r"[0-2](\.[0-9]{1,2})?")
# Meldungen von qwen.main(); tests/test_webseite.py prüft sie an einem echten Lauf
STUECK_RE = re.compile(r"^Stück (\d+)/(\d+) \(", re.MULTILINE)
GESCHEITERT_RE = re.compile(r"^Stück (\d+)/(\d+) nach \d+ Versuchen fehlgeschlagen", re.MULTILINE)

log = logging.getLogger("webseite")


class Fehler(Exception):
    """Eine Anfrage, die nicht geht: HTTP-Status und ein Satz für die Seite."""

    def __init__(self, status: int, meldung: str):
        super().__init__(meldung)
        self.status = status
        self.meldung = meldung


def fassung_berechnen() -> str:
    """Prüfsumme über alles, was der Server beim Start lädt und danach nicht mehr ändert. Nach
    einem Update erkennt ein neuer Aufruf daran, dass noch der alte Server läuft: Der startet
    schon das neue qwen.py, deutet es aber mit dem alten Code."""
    summe = hashlib.sha256()
    for datei in (Path(__file__).resolve(), SEITE, Path(qwen.__file__).resolve()):
        with contextlib.suppress(OSError):  # eine fehlende Seite meldet bedienen()
            summe.update(datei.read_bytes())
    return summe.hexdigest()[:12]


FASSUNG = fassung_berechnen()


def plan(text: str) -> list[tuple[str, bool]]:
    """Die Stücke, in die qwen.main() den Text teilt, je mit der Angabe, ob ein Absatz endet."""
    stuecke = []
    for absatz in qwen.read_paragraphs(text):
        teile = qwen.split_paragraph(absatz)
        stuecke += [(teil, i == len(teile) - 1) for i, teil in enumerate(teile)]
    return stuecke


def stimme_bereit(stimme: str) -> bool:
    return qwen.stimme_pfad(stimme).with_suffix(".txt").is_file()


def stimmen_liste() -> list[dict]:
    """Alle Stimmen für die Auswahl. Erst zur Laufzeit gelesen: Die Namen privater Stimmen stehen
    nirgends sonst."""
    return [{"name": s, "eigen": qwen.stimme_pfad(s).parent != qwen.VOICES_DIR,
             "bereit": stimme_bereit(s)} for s in qwen.stimmen()]


def tempo_lesen(wert) -> float:
    """Tempo aus einer Anfrage, auf den Schritt des Reglers gerundet."""
    if isinstance(wert, str) and TEMPO_RE.fullmatch(wert):
        wert = float(wert)
    if isinstance(wert, bool) or not isinstance(wert, (int, float)):
        raise Fehler(400, "Das Tempo ist keine Zahl.")
    if not TEMPO_MIN <= wert <= TEMPO_MAX:
        raise Fehler(400, "Das Tempo muss zwischen 0,5 und 2,0 liegen.")
    return round(round(wert / TEMPO_SCHRITT) * TEMPO_SCHRITT, 2)


def ffmpeg_argumente(ffmpeg: str, wav: Path, tempo: float, mp3: Path) -> list[str]:
    """Wie in vorlesen.sh. Ziel ist eine Datei, keine Pipe: In einer Pipe kann ffmpeg den Kopf
    mit der Länge nicht nachtragen, und der Player kennt die Dauer nicht."""
    filter_ = [] if tempo == 1.0 else ["-af", f"atempo={tempo:.2f}"]
    return [ffmpeg, "-v", "error", "-nostdin", "-y", "-i", str(wav), *filter_,
            "-codec:a", "libmp3lame", "-q:a", "2", str(mp3)]


def json_schreiben(pfad: Path, inhalt: dict) -> None:
    tmp = pfad.with_name(pfad.name + ".tmp")
    tmp.write_text(json.dumps(inhalt, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, pfad)


def prozess_beenden(prozess: subprocess.Popen) -> None:
    if prozess.poll() is not None:
        return
    prozess.terminate()
    try:
        prozess.wait(timeout=5)
    except subprocess.TimeoutExpired:
        prozess.kill()
        prozess.wait()


def titel(text: str) -> str:
    """Der Anfang des Texts für die Liste, an einer Wortgrenze gekürzt."""
    zeile = " ".join(text.split())
    if len(zeile) <= 120:
        return zeile
    return (zeile[:121].rpartition(" ")[0] or zeile[:120]).rstrip(" ,;:") + " …"


def fehlergrund(ausgabe: str, rc: int, stuecke: list[str],
                vorhanden: frozenset[int] = frozenset()) -> tuple[str, str]:
    """Grund und Textstelle aus der Ausgabe von qwen.py; die Stelle ist leer, wenn der Fehler
    keinem Stück gilt. vorhanden sind die Nummern der Stücke, die schon als Datei liegen."""
    treffer = GESCHEITERT_RE.search(ausgabe)
    if treffer:
        nummer = int(treffer.group(1))
        stelle = stuecke[nummer - 1] if 0 < nummer <= len(stuecke) else ""
        return "Das Modell hat für diese Stelle keinen brauchbaren Ton geliefert.", stelle
    zeilen = [z.strip() for z in ausgabe.splitlines() if z.strip()]
    # Bricht der Lauf mitten im Text ab (etwa zu wenig Speicher), gilt das dem Stück danach
    fertig = STUECK_RE.findall(ausgabe)
    danach = int(fertig[-1][0]) if fertig else 0
    while danach and danach + 1 in vorhanden:
        danach += 1  # übernommene Stücke meldet qwen.py nicht
    stelle = stuecke[danach] if 0 < danach < len(stuecke) else ""
    if rc < 0:
        return f"Das Rechenprogramm wurde von außen beendet (Signal {-rc}).", stelle
    if not zeilen or STUECK_RE.match(zeilen[-1]):
        return f"Das Rechenprogramm endete mit Code {rc} und ohne Meldung.", stelle
    return zeilen[-1], stelle


class Lauf:
    """Der eine laufende Auftrag."""

    def __init__(self, kennung: str):
        self.kennung = kennung
        self.beginn = time.monotonic()
        self.prozess: subprocess.Popen | None = None
        self.faden: threading.Thread | None = None
        self.abgebrochen = False


class Umrechnung:
    """Die MP3 eines Auftrags: immer nur ein ffmpeg zugleich."""

    def __init__(self):
        self.schloss = threading.Lock()
        self.prozess: subprocess.Popen | None = None


class Vertonungen:
    """Ablage und Rechenweg. qwen_befehl, modell_befehl und ffmpeg sind für die Tests
    austauschbar."""

    def __init__(self, ordner: Path, qwen_befehl: list[str] | None = None,
                 modell_befehl: list[str] | None = None, ffmpeg: str = "ffmpeg"):
        self.ordner = ordner
        self.qwen_befehl = qwen_befehl or [sys.executable, str(SCRIPT_DIR / "qwen.py")]
        self.modell_befehl = modell_befehl or [
            sys.executable, str(SCRIPT_DIR / "modelle.py"), "pruefen", "--json"]
        self.ffmpeg = ffmpeg
        self.schloss = threading.RLock()  # schützt lauf, umrechnungen und auftrag.json
        self.lauf: Lauf | None = None
        self.umrechnungen: dict[str, Umrechnung] = {}
        self.sperrdatei = None  # offen, solange dieser Server die Ablage bedient

    # Ablage

    def sperren(self) -> bool:
        """Die Ablage für diesen Server belegen; False, wenn sie ein anderer hat. Ein zweiter
        Server (anderer Port) löschte sonst beim Start die halbe Tondatei des ersten. qwen.py erbt
        die Sperre: Stirbt der Server allein, gilt sie, bis auch das Rechnen endet."""
        self.ordner.mkdir(parents=True, exist_ok=True)
        datei = open(self.ordner / ".sperre", "a", encoding="utf-8")
        if not sperre.versuchen(datei):
            datei.close()
            return False
        self.sperrdatei = datei
        return True

    def vorbereiten(self) -> None:
        """Ordner anlegen und aufräumen, was ein Absturz hinterließ. Einmal beim Start."""
        self.ordner.mkdir(parents=True, exist_ok=True)
        self.ordner.chmod(0o700)
        for kennung in self.kennungen():
            pfad = self.ordner / kennung
            for rest in [*pfad.glob("mp3-*.mp3"), pfad / "ton.teil.wav"]:
                rest.unlink(missing_ok=True)
        self.alte_loeschen()

    def kennungen(self) -> list[str]:
        try:
            return [p.name for p in self.ordner.iterdir()
                    if KENNUNG_RE.fullmatch(p.name) and p.is_dir() and not p.is_symlink()]
        except FileNotFoundError:
            return []

    def lesen(self, kennung: str) -> dict | None:
        """auftrag.json oder None, wenn es fehlt oder kaputt ist. Steht dort „rechnet“, ohne
        dass der Auftrag läuft, hat ihn das Ende des Servers unterbrochen."""
        try:
            auftrag = json.loads((self.ordner / kennung / "auftrag.json").read_text("utf-8"))
        except (OSError, ValueError, RecursionError):
            return None
        if not self._vollstaendig(auftrag):
            return None
        if auftrag["zustand"] == "rechnet" and not self.laeuft(kennung):
            auftrag["zustand"] = "abgebrochen"
        return auftrag

    @staticmethod
    def _vollstaendig(auftrag) -> bool:
        """Ob alle Felder da sind und den richtigen Typ haben. Ein einziger kaputter Eintrag
        legte sonst die ganze Liste lahm und beim Start den Server."""
        if not isinstance(auftrag, dict) or auftrag.get("zustand") not in ZUSTAENDE:
            return False
        texte = ["stimme", "anfang"]
        zahlen = ["erstellt", "tempo", "zeichen", "gesamt", "uebernommen", "fassung"]
        if auftrag["zustand"] == "fertig":
            zahlen.append("dauer")
        if auftrag["zustand"] == "fehler":
            texte += ["grund", "stelle"]
        return (all(isinstance(auftrag.get(f), str) for f in texte)
                and all(type(auftrag.get(f)) in (int, float) and math.isfinite(auftrag[f])
                        for f in zahlen))

    def laeuft(self, kennung: str) -> bool:
        with self.schloss:
            return self.lauf is not None and self.lauf.kennung == kennung

    def schreiben(self, kennung: str, auftrag: dict) -> None:
        with self.schloss:
            json_schreiben(self.ordner / kennung / "auftrag.json", auftrag)

    def holen(self, kennung: str) -> dict:
        auftrag = self.lesen(kennung)
        if auftrag is None:
            raise Fehler(404, "Diese Vertonung gibt es nicht mehr.")
        return auftrag

    def text(self, kennung: str) -> str:
        self.holen(kennung)
        return (self.ordner / kennung / "text.txt").read_text(encoding="utf-8")

    def liste(self) -> list[dict]:
        """Alle Vertonungen, die neueste zuerst."""
        gefunden = [a | {"kennung": k} for k in self.kennungen() if (a := self.lesen(k))]
        return sorted(gefunden, key=lambda a: a["erstellt"], reverse=True)

    def alte_loeschen(self, jetzt: float | None = None) -> None:
        """Was älter als AUFBEWAHREN Tage ist, samt Ordnern ohne lesbares auftrag.json."""
        grenze = (time.time() if jetzt is None else jetzt) - AUFBEWAHREN * 86400
        for kennung in self.kennungen():
            auftrag = self.lesen(kennung)
            try:
                alter = auftrag["erstellt"] if auftrag else (self.ordner / kennung).stat().st_mtime
            except FileNotFoundError:
                continue
            if alter < grenze and not self.laeuft(kennung):
                try:
                    self._entfernen(kennung)
                except Fehler as e:
                    log.error("%s: %s", kennung, e.meldung)
                else:
                    log.info("%s nach %d Tagen gelöscht", kennung, AUFBEWAHREN)

    def _entfernen(self, kennung: str) -> None:
        """Erst eine laufende Umrechnung beenden, dann den Ordner löschen."""
        umrechnung = self._umrechnung(kennung)
        with self.schloss:
            if umrechnung.prozess:
                umrechnung.prozess.kill()
        with umrechnung.schloss, self.schloss:
            if self.laeuft(kennung):  # ein zweiter Tab hat ihn gerade wieder gestartet
                raise Fehler(409, "Diese Vertonung wird gerade gestartet. "
                                  "Bitte gleich noch einmal.")
            shutil.rmtree(self.ordner / kennung, ignore_errors=True)
            self.umrechnungen.pop(kennung, None)
            if (self.ordner / kennung).exists():
                raise Fehler(500, "Diese Vertonung ließ sich nicht ganz löschen. Sie liegt in "
                                  f"{self.ordner / kennung}.")

    def loeschen(self, kennung: str) -> None:
        self.holen(kennung)
        if self.laeuft(kennung):
            self.abbrechen(kennung)
        else:
            self._entfernen(kennung)

    def alle_loeschen(self) -> None:
        """Alles außer dem laufenden Auftrag. Scheitert einer, werden die übrigen trotzdem
        gelöscht, und der Fehler kommt danach."""
        gescheitert = None
        for kennung in self.kennungen():
            if not self.laeuft(kennung):
                try:
                    self._entfernen(kennung)
                except Fehler as e:
                    gescheitert = e
        if gescheitert:
            raise gescheitert

    # Rechnen

    def _belegen(self, kennung: str) -> Lauf:
        with self.schloss:
            if self.lauf is not None:
                raise Fehler(409, "Es läuft schon eine Vertonung. "
                                  "Bitte warten oder sie abbrechen.")
            self.lauf = Lauf(kennung)
            return self.lauf

    def _freigeben(self) -> None:
        with self.schloss:
            self.lauf = None

    def _modell_pruefen(self) -> None:
        """Vorab, weil qwen.py ein fehlendes Modell sonst still herunterlädt (rund 3 GB)."""
        try:
            ergebnis = subprocess.run(self.modell_befehl, capture_output=True, timeout=60,
                                      stdin=subprocess.DEVNULL)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise Fehler(500, "Das Sprachmodell ließ sich nicht prüfen "
                              f"({type(e).__name__}).") from e
        if ergebnis.returncode == 3:
            raise Fehler(409, "Das Sprachmodell fehlt oder ist unvollständig. Bitte einmal "
                              "./einrichten.sh im Ordner von Stimmwerk ausführen, das lädt es.")
        if ergebnis.returncode != 0:
            zeilen = ergebnis.stderr.decode("utf-8", "replace").strip().splitlines()
            raise Fehler(500, "Das Sprachmodell ließ sich nicht prüfen: "
                              + (zeilen[-1] if zeilen else f"Code {ergebnis.returncode}"))

    @staticmethod
    def _stimme_pruefen(stimme) -> None:
        if not isinstance(stimme, str) or stimme not in qwen.stimmen():
            raise Fehler(400, "Diese Stimme gibt es nicht (mehr). Bitte eine andere wählen.")
        if not stimme_bereit(stimme):
            raise Fehler(400, "Zu dieser Stimme fehlt die Textdatei neben der Aufnahme.")

    def anlegen(self, text, stimme, tempo, vorlage=None, uebernehmen: bool = True) -> str:
        """Einen Auftrag anlegen und starten; seine Kennung. vorlage ist die Vertonung, aus der
        unveränderte Stücke kommen dürfen."""
        if not isinstance(text, str) or not text.strip():
            raise Fehler(400, "Der Text ist leer.")
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        if len(text) > MAX_ZEICHEN:
            raise Fehler(400, "Der Text ist länger als 20.000 Zeichen. Für lange Texte ist "
                              "./vorlesen.sh da.")
        try:
            roh = text.encode("utf-8")
        except UnicodeEncodeError as e:
            raise Fehler(400, "Der Text enthält ein kaputtes Zeichen.") from e
        self._stimme_pruefen(stimme)
        tempo = tempo_lesen(tempo)
        kennung = secrets.token_hex(16)
        lauf = self._belegen(kennung)
        try:
            self._modell_pruefen()
            stuecke = plan(text)
            summe = hashlib.sha256(roh).hexdigest()
            fassung = 1 + max((a.get("fassung", 1) for a in self.liste()
                               if a.get("summe") == summe), default=0)
            ordner = self.ordner / kennung
            ordner.mkdir(mode=0o700, parents=True)
            (ordner / "stuecke").mkdir(mode=0o700)
            (ordner / "text.txt").write_bytes(roh)
            if uebernehmen and isinstance(vorlage, str) and KENNUNG_RE.fullmatch(vorlage):
                self.stuecke_uebernehmen(vorlage, ordner / "stuecke", stuecke, stimme)
            self.schreiben(kennung, {
                "zustand": "rechnet", "erstellt": time.time(), "stimme": stimme, "tempo": tempo,
                "anfang": titel(text), "zeichen": len(text), "summe": summe,
                "fassung": fassung, "gesamt": len(stuecke), "uebernommen": 0})
            self._starten(lauf)
        except BaseException as e:  # der Platz muss frei werden, egal was scheiterte
            shutil.rmtree(self.ordner / kennung, ignore_errors=True)
            self._freigeben()
            self._ablagefehler(e)
            raise
        return kennung

    def erneut(self, kennung: str) -> None:
        """Einen gescheiterten oder abgebrochenen Auftrag fortsetzen; fertige Stücke gelten."""
        auftrag = self.holen(kennung)
        if auftrag["zustand"] not in ("fehler", "abgebrochen"):
            raise Fehler(409, "Diese Vertonung ist schon fertig oder läuft noch.")
        self._stimme_pruefen(auftrag["stimme"])
        lauf = self._belegen(kennung)
        try:
            self._modell_pruefen()
            self._starten(lauf)
        except BaseException as e:  # wie in anlegen
            self._freigeben()
            self._ablagefehler(e)
            raise

    def _ablagefehler(self, e: BaseException) -> None:
        """Aus einem Schreibfehler einen Satz machen, mit dem man etwas anfangen kann."""
        if isinstance(e, OSError):
            fehler_protokollieren(e)
            grund = ("Der Speicherplatz ist voll." if e.errno in (errno.ENOSPC, errno.EDQUOT)
                     else f"Bitte die Rechte von {self.ordner} prüfen.")
            raise Fehler(500, f"Die Vertonung ließ sich nicht ablegen. {grund}") from e

    def stuecke_uebernehmen(self, vorlage: str, ziel: Path, stuecke: list[tuple[str, bool]],
                            stimme: str) -> int:
        """Fertige Stücke der Vorlage kopieren, die auch im neuen Text vorkommen; ihre Zahl.

        Der Dateiname eines Stücks ist Nummer und Prüfsumme aus Klang und Text (qwen.chunk_file).
        Verglichen wird nur die Prüfsumme, die Nummer kommt aus dem neuen Text: So passt der Rest
        auch dann, wenn vorn ein Absatz dazukommt. Eine andere Stimme ergibt andere Prüfsummen.
        Ist der Text gleich geblieben, wird nichts übernommen: Wer ihn noch einmal vertont, will
        eine neue Fassung."""
        auftrag = self.lesen(vorlage)
        if auftrag is None or auftrag.get("stimme") != stimme:
            return 0
        try:
            if plan(self.text(vorlage)) == stuecke:
                return 0
            vorhanden: dict[str, list[Path]] = {}
            for datei in sorted((self.ordner / vorlage / "stuecke").glob("*.wav")):
                if qwen.CHUNK_FILE_RE.match(datei.name):
                    vorhanden.setdefault(datei.name[6:], []).append(datei)
            wav = qwen.stimme_pfad(stimme)
            klang = qwen.sound_key(wav, wav.with_suffix(".txt").read_text("utf-8").strip(), False)
            zahl = 0
            for nummer, (stueck, _) in enumerate(stuecke, 1):
                name = qwen.chunk_file(nummer, stueck, klang)
                quellen = vorhanden.get(name[6:])
                if quellen:
                    # Kommt ein Stück mehrfach vor, der Reihe nach, das letzte notfalls öfter
                    quelle = quellen.pop(0) if len(quellen) > 1 else quellen[0]
                    shutil.copyfile(quelle, ziel / name)
                    zahl += 1
            return zahl
        except (OSError, Fehler):
            return 0  # die Vorlage wurde gerade gelöscht; dann entsteht alles neu

    def _starten(self, lauf: Lauf) -> None:
        """qwen.py starten. Der Prozess bleibt in der Gruppe des Servers, damit launchd ihn mit
        beendet, wenn der Server stirbt."""
        ordner = self.ordner / lauf.kennung
        auftrag = self.holen(lauf.kennung)
        fertig = sum(1 for d in (ordner / "stuecke").glob("*.wav"))
        for feld in ("grund", "stelle", "rechenzeit"):
            auftrag.pop(feld, None)
        self.schreiben(lauf.kennung, auftrag | {"zustand": "rechnet", "uebernommen": fertig})
        befehl = [*self.qwen_befehl, f"--voice={auftrag['stimme']}",
                  "--stuecke", str(ordner / "stuecke"),
                  str(ordner / "text.txt"), str(ordner / "ton.teil.wav")]
        # Modelle sind öffentlich; ohne das mahnt Hugging Face bei jedem Lauf einen Token an.
        # HF_HUB_OFFLINE bleibt weg: atem.py holt notfalls den geprüften Stand der Atemerkennung
        umgebung = os.environ | {"HF_HUB_VERBOSITY": "error", "PYTHONUTF8": "1"}
        erben = (self.sperrdatei.fileno(),) if self.sperrdatei else ()
        with open(ordner / "ausgabe.txt", "wb") as ausgabe:
            lauf.prozess = subprocess.Popen(befehl, stdin=subprocess.DEVNULL, stdout=ausgabe,
                                            stderr=subprocess.STDOUT, env=umgebung,
                                            pass_fds=erben)
        lauf.beginn = time.monotonic()
        log.info("%s beginnt", lauf.kennung)
        lauf.faden = threading.Thread(target=self._abwarten, args=(lauf,), daemon=True)
        lauf.faden.start()

    def _abwarten(self, lauf: Lauf) -> None:
        rc = lauf.prozess.wait()
        dauer = time.monotonic() - lauf.beginn
        log.info("%s endet nach %.0f s mit Code %d", lauf.kennung, dauer, rc)
        ordner = self.ordner / lauf.kennung
        teil = ordner / "ton.teil.wav"
        try:
            with self.schloss:
                if lauf.abgebrochen:
                    return  # abbrechen() löscht den Ordner
            auftrag = self.holen(lauf.kennung)
            if rc == 0:
                try:
                    with wave.open(str(teil)) as wav:
                        sekunden = wav.getnframes() / wav.getframerate()
                    os.replace(teil, ordner / "ton.wav")
                    neu = {"zustand": "fertig", "dauer": sekunden, "rechenzeit": dauer}
                except (OSError, EOFError, wave.Error) as e:
                    neu = {"zustand": "fehler", "stelle": "",
                           "grund": f"Die Tondatei ist nicht lesbar ({type(e).__name__})."}
            elif rc == 130:  # Strg+C im Terminal erreicht auch qwen.py
                neu = {"zustand": "abgebrochen"}
            else:
                teil.unlink(missing_ok=True)
                ausgabe = (ordner / "ausgabe.txt").read_text("utf-8", errors="replace")
                stuecke = [s for s, _ in plan(self.text(lauf.kennung))]
                vorhanden = frozenset(int(d.name[:5]) for d in (ordner / "stuecke").glob("*.wav")
                                      if qwen.CHUNK_FILE_RE.match(d.name))
                grund, stelle = fehlergrund(ausgabe, rc, stuecke, vorhanden)
                neu = {"zustand": "fehler", "grund": grund, "stelle": stelle}
            self.schreiben(lauf.kennung, auftrag | neu)
        except (OSError, Fehler) as e:
            log.error("%s nicht abgeschlossen: %s", lauf.kennung, type(e).__name__)
        finally:
            self._freigeben()

    def abbrechen(self, kennung: str) -> None:
        """Den laufenden Auftrag beenden und löschen."""
        with self.schloss:
            lauf = self.lauf
            if lauf is None or lauf.kennung != kennung:
                raise Fehler(409, "Diese Vertonung läuft nicht mehr.")
            if lauf.faden is None:
                raise Fehler(409, "Diese Vertonung wird gerade gestartet. "
                                  "Bitte gleich noch einmal.")
            lauf.abgebrochen = True
        prozess_beenden(lauf.prozess)
        lauf.faden.join()
        self._entfernen(kennung)

    def beenden(self) -> None:
        """Beim Ende des Servers: Der Auftrag bleibt als abgebrochen liegen und lässt sich
        fortsetzen (lesen)."""
        with self.schloss:
            lauf = self.lauf
            if lauf is None or lauf.prozess is None:
                return
            lauf.abgebrochen = True
        prozess_beenden(lauf.prozess)

    def ende_abwarten(self, kennung: str) -> None:
        """Kehrt zurück, wenn der Auftrag nicht mehr läuft, spätestens nach WARTEN Sekunden. Für
        Tabs im Hintergrund: Der Browser weckt deren Uhr nach einigen Minuten nur noch einmal je
        Minute, eine Antwort des Servers kommt dagegen sofort an."""
        with self.schloss:
            lauf = self.lauf
        if lauf and lauf.kennung == kennung and lauf.faden:
            lauf.faden.join(WARTEN)

    def fortschritt(self) -> dict | None:
        """Was die Seite während des Rechnens zeigt. qwen.py meldet ein Stück, wenn es fertig
        ist; bis dahin hilft nur die Zeit."""
        with self.schloss:
            lauf = self.lauf
        auftrag = self.lesen(lauf.kennung) if lauf else None
        if auftrag is None:
            return None
        ordner = self.ordner / lauf.kennung
        try:
            ausgabe = (ordner / "ausgabe.txt").read_text("utf-8", errors="replace")
        except OSError:
            ausgabe = ""
        gesamt, uebernommen = auftrag["gesamt"], auftrag["uebernommen"]
        # Übernommene Stücke kosten keine Rechenzeit; gerechnet wird mit gleich langen Stücken
        anteil = (gesamt - uebernommen) / gesamt if gesamt else 0
        return {"kennung": lauf.kennung, "seit": time.monotonic() - lauf.beginn,
                "geschaetzt": LADEZEIT + auftrag["zeichen"] * anteil / ZEICHEN_JE_RECHENSEKUNDE,
                "fertig": uebernommen + len(STUECK_RE.findall(ausgabe)), "gesamt": gesamt,
                "uebernommen": uebernommen}

    # Tempo

    def _umrechnung(self, kennung: str) -> Umrechnung:
        with self.schloss:
            return self.umrechnungen.setdefault(kennung, Umrechnung())

    def mp3(self, kennung: str, tempo: float, noch_da=lambda: True) -> bytes | None:
        """Die Vertonung als MP3 im gewünschten Tempo; None, wenn der Browser inzwischen nicht
        mehr wartet (noch_da), weil der Regler schon weiter ist."""
        self.holen(kennung)
        umrechnung = self._umrechnung(kennung)
        with umrechnung.schloss:
            if not noch_da():
                return None
            if self.holen(kennung)["zustand"] != "fertig":
                raise Fehler(409, "Diese Vertonung ist noch nicht fertig.")
            ordner = self.ordner / kennung
            griff, name = tempfile.mkstemp(prefix="mp3-", suffix=".mp3", dir=ordner)
            os.close(griff)
            ziel = Path(name)
            try:
                with self.schloss:
                    try:
                        umrechnung.prozess = subprocess.Popen(
                            ffmpeg_argumente(self.ffmpeg, ordner / "ton.wav", tempo, ziel),
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.PIPE)
                    except FileNotFoundError as e:
                        raise Fehler(500, "ffmpeg fehlt (unter macOS brew install ffmpeg, unter "
                                          "Linux apt install ffmpeg).") from e
                _, meldung = umrechnung.prozess.communicate()
                if umrechnung.prozess.returncode != 0:
                    zeilen = meldung.decode("utf-8", "replace").strip().splitlines()
                    raise Fehler(500, "Die MP3 ließ sich nicht erzeugen: "
                                      + (zeilen[-1] if zeilen else "ffmpeg wurde beendet"))
                return ziel.read_bytes()
            finally:
                with self.schloss:
                    umrechnung.prozess = None
                ziel.unlink(missing_ok=True)

    def tempo_merken(self, kennung: str, tempo) -> None:
        tempo = tempo_lesen(tempo)
        with self.schloss:
            self.schreiben(kennung, self.holen(kennung) | {"tempo": tempo})


class Anfragen(http.server.BaseHTTPRequestHandler):
    """HTTP. protocol_version bleibt HTTP/1.0: eine Anfrage je Verbindung."""

    timeout = FRIST
    server: Server

    def version_string(self) -> str:
        return f"{SERVERNAME}/{FASSUNG}"

    def log_message(self, format, *args):
        """Kein Zugriffsprotokoll: Eine fehlerhafte Anfrage stünde sonst mit ihrem Inhalt darin."""

    # Schutz

    def parse_request(self) -> bool:
        """Nach dem Lesen der Kopfzeilen, vor jeder Methode: Hier fällt durch, was nicht von der
        eigenen Seite kommt."""
        if not super().parse_request():
            return False
        try:
            return self.pruefen()
        except Fehler as e:
            self.fehler_senden(e)
            return False

    def pruefen(self) -> bool:
        eigene = f"{ADRESSE}:{self.server.server_port}"
        hosts = self.headers.get_all("Host") or []
        if hosts == [f"localhost:{self.server.server_port}"] and self.command == "GET":
            self.senden(302, b"", "text/plain", {"Location": f"http://{eigene}/"})
            return False
        if hosts != [eigene]:
            raise Fehler(403, "Diese Seite antwortet nur unter ihrer eigenen Adresse.")
        if self.command == "GET" and self.path == "/":
            return True
        herkunft = self.headers.get_all("Sec-Fetch-Site")
        if herkunft is None:
            raise Fehler(403, "Dieser Browser ist zu alt für die Seite. Es geht mit Safari "
                              "ab 16.4, Chrome ab 76 und Firefox ab 90.")
        if herkunft != ["same-origin"]:
            raise Fehler(403, "Diese Anfrage kommt nicht von der eigenen Seite.")
        if self.command not in ("GET", "POST"):
            raise Fehler(405, "Diese Methode gibt es hier nicht.")
        if self.command == "POST":
            if self.headers.get_all("Origin") != [f"http://{eigene}"]:
                raise Fehler(403, "Diese Anfrage kommt nicht von der eigenen Seite.")
            if self.headers.get("Content-Type", "").split(";")[0].strip() != "application/json":
                raise Fehler(415, "Erwartet wird application/json.")
        return True

    def inhalt(self) -> dict:
        laengen = self.headers.get_all("Content-Length") or []
        if self.headers.get("Transfer-Encoding") or len(laengen) != 1 \
                or not re.fullmatch(r"[0-9]{1,9}", laengen[0]):
            raise Fehler(400, "Die Anfrage nennt keine Länge.")
        if int(laengen[0]) > MAX_ANFRAGE:
            raise Fehler(413, "Die Anfrage ist zu groß.")
        roh = self.rfile.read(int(laengen[0]))
        try:
            inhalt = json.loads(roh)
        except (ValueError, RecursionError) as e:
            raise Fehler(400, "Die Anfrage ist kein gültiges JSON.") from e
        if not isinstance(inhalt, dict):
            raise Fehler(400, "Die Anfrage ist kein JSON-Objekt.")
        return inhalt

    # Antworten

    def senden(self, status: int, inhalt: bytes, art: str, kopf: dict | None = None) -> None:
        self.send_response(status)
        for name, wert in {
                "Content-Type": art, "Content-Length": str(len(inhalt)),
                "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer", "Cross-Origin-Resource-Policy": "same-origin",
                "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
                **(kopf or {})}.items():
            self.send_header(name, wert)
        self.end_headers()
        self.wfile.write(inhalt)

    def json_senden(self, inhalt: dict, status: int = 200) -> None:
        self.senden(status, json.dumps(inhalt, ensure_ascii=False).encode(),
                    "application/json; charset=utf-8")

    def fehler_senden(self, e: Fehler) -> None:
        self.json_senden({"fehler": e.meldung}, e.status)

    def send_error(self, code, message=None, explain=None):
        """Fehler aus http.server selbst (kaputte Anfragezeile), im eigenen Format und ohne den
        Text der Anfrage zu wiederholen."""
        self.json_senden({"fehler": "Diese Anfrage ist nicht lesbar."}, int(code))

    def noch_da(self) -> bool:
        """Ob der Browser die Verbindung noch hält."""
        try:
            lesbar, _, _ = select.select([self.connection], [], [], 0)
            return not lesbar or bool(self.connection.recv(1, socket.MSG_PEEK))
        except OSError:
            return False

    def do_GET(self):
        self.ausfuehren(self.lesen)

    def do_POST(self):
        self.ausfuehren(self.aendern)

    def ausfuehren(self, weg) -> None:
        try:
            weg()
        except Fehler as e:
            self.fehler_senden(e)
        except (ConnectionError, TimeoutError):
            pass  # der Browser hat aufgelegt
        except Exception as e:  # jeder Fehler soll als Satz auf der Seite ankommen
            fehler_protokollieren(e)
            self.fehler_senden(Fehler(500, f"Unerwarteter Fehler ({type(e).__name__})."))

    def lesen(self) -> None:
        v = self.server.vertonungen
        adresse = urllib.parse.urlsplit(self.path)
        if self.path == "/":
            self.seite()
            return
        if adresse.path == "/stand":
            self.json_senden({
                "stimmen": stimmen_liste(), "standard": qwen.DEFAULT_VOICE,
                "vertonungen": v.liste(), "laeuft": v.fortschritt(),
                "max_zeichen": MAX_ZEICHEN, "tage": AUFBEWAHREN, "ladezeit": LADEZEIT,
                "zeichen_je_tonsekunde": ZEICHEN_JE_TONSEKUNDE,
                "zeichen_je_rechensekunde": ZEICHEN_JE_RECHENSEKUNDE})
            return
        treffer = WEG_RE.fullmatch(adresse.path)
        if treffer and treffer.group(2) == "text":
            self.json_senden({"text": v.text(treffer.group(1))})
        elif treffer and treffer.group(2) == "ende":
            v.ende_abwarten(treffer.group(1))
            self.json_senden({})
        elif treffer and treffer.group(2) == "ton.mp3":
            tempo = tempo_lesen(urllib.parse.parse_qs(adresse.query).get("tempo", ["1.0"])[0])
            mp3 = v.mp3(treffer.group(1), tempo, self.noch_da)
            if mp3 is not None:
                self.senden(200, mp3, "audio/mpeg")
        else:
            raise Fehler(404, "Diese Adresse gibt es nicht.")

    def aendern(self) -> None:
        v = self.server.vertonungen
        inhalt = self.inhalt()
        treffer = WEG_RE.fullmatch(self.path)
        if self.path == "/vertonungen":
            kennung = v.anlegen(inhalt.get("text"), inhalt.get("stimme"), inhalt.get("tempo"),
                                inhalt.get("vorlage"), inhalt.get("uebernehmen") is not False)
            self.json_senden({"kennung": kennung}, 201)
            return
        if self.path == "/vertonungen/loeschen":
            v.alle_loeschen()
        elif treffer and treffer.group(2) == "tempo":
            v.tempo_merken(treffer.group(1), inhalt.get("tempo"))
        elif treffer and treffer.group(2) == "erneut":
            v.erneut(treffer.group(1))
        elif treffer and treffer.group(2) == "abbrechen":
            v.abbrechen(treffer.group(1))
        elif treffer and treffer.group(2) == "loeschen":
            v.loeschen(treffer.group(1))
        else:
            raise Fehler(404, "Diese Adresse gibt es nicht.")
        self.json_senden({})

    def seite(self) -> None:
        """Die Seite, mit frischem Nonce: Nur Skript und Stil aus der Datei selbst laufen."""
        nonce = secrets.token_urlsafe(16)
        self.senden(200, self.server.seite.replace(b"{{NONCE}}", nonce.encode()),
                    "text/html; charset=utf-8", {
                        "Content-Security-Policy": (
                            f"default-src 'none'; script-src 'nonce-{nonce}'; "
                            f"style-src 'nonce-{nonce}'; connect-src 'self'; media-src blob:; "
                            "img-src data:; frame-ancestors 'none'; base-uri 'none'; "
                            "form-action 'none'")})


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port: int, vertonungen: Vertonungen, seite: bytes):
        """seite ist webseite.html, beim Start gelesen: So passen Seite und Server nach einem
        Update zusammen."""
        super().__init__((ADRESSE, port), Anfragen)
        self.vertonungen = vertonungen
        self.seite = seite

    def handle_error(self, request, client_address):
        fehler = sys.exc_info()[1]
        if fehler and not isinstance(fehler, (ConnectionError, TimeoutError)):
            fehler_protokollieren(fehler)


def fehler_protokollieren(fehler: BaseException) -> None:
    """Art und Stelle, nicht die Meldung: Darin könnten Text oder Name einer Stimme stehen."""
    stelle = traceback.extract_tb(fehler.__traceback__)[-1:]
    ort = f"{Path(stelle[0].filename).name}:{stelle[0].lineno}" if stelle else "unbekannt"
    log.error("Unerwarteter Fehler %s in %s", type(fehler).__name__, ort)


def laufend_aufraeumen(vertonungen: Vertonungen) -> None:
    """Stündlich, nicht täglich: Im Ruhezustand zählt sleep nicht weiter."""
    while True:
        time.sleep(3600)
        try:
            vertonungen.alte_loeschen()
        except Exception as e:  # der Faden darf nicht enden, sonst bliebe danach alles liegen
            fehler_protokollieren(e)


def vom_backup_ausnehmen(ordner: Path) -> None:
    """Gelöschte Texte sollen nicht im Backup weiterleben; ~/.cache sichert Time Machine mit.
    Die Ausnahme hängt am Ordner selbst, deshalb bei jedem Start neu."""
    if sys.platform != "darwin":
        return
    try:
        rc = subprocess.run(["/usr/bin/tmutil", "addexclusion", str(ordner)],
                            capture_output=True, timeout=30).returncode
    except (OSError, subprocess.TimeoutExpired):
        rc = -1
    if rc != 0:
        log.warning("Der Ordner der Vertonungen ließ sich nicht vom Backup ausnehmen.")


def laufende_fassung(port: int) -> str | None:
    """FASSUNG der Webseite, die unter diesem Port läuft; None, wenn dort keine antwortet."""
    verbindung = http.client.HTTPConnection(ADRESSE, port, timeout=2)
    try:
        verbindung.request("GET", "/")
        name, _, fassung = (verbindung.getresponse().getheader("Server") or "").partition("/")
        return fassung if name == SERVERNAME else None
    except (OSError, http.client.HTTPException):
        return None
    finally:
        verbindung.close()


def port_frei(port: int) -> bool:
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind((ADRESSE, port))
            return True
        except OSError:
            return False


def melden(text: str) -> None:
    print(text, file=sys.stderr, flush=True)


def ablage() -> Path:
    return Path.home() / ".cache" / "stimmwerk" / "vertonungen"


def protokoll_pfad() -> Path:
    """Wohin launchd die Ausgabe des Servers schreibt."""
    return Path.home() / "Library" / "Logs" / "stimmwerk" / "webseite.log"


def protokoll_kuerzen() -> None:
    """Das Protokoll des LaunchAgents leeren, wenn es zu groß ist. Nur wenn stderr diese Datei ist;
    launchd hängt an, deshalb genügt das Abschneiden."""
    with contextlib.suppress(OSError):
        stand = os.fstat(2)
        if (stand.st_size > PROTOKOLL_GRENZE
                and os.path.samestat(stand, os.stat(protokoll_pfad()))):
            os.ftruncate(2, 0)


def port_belegt(port: int, browser: bool) -> int:
    """Wer den Port hat, und was dann zu tun ist; Exit-Code von bedienen."""
    adresse = f"http://{ADRESSE}:{port}/"
    fassung = laufende_fassung(port)
    if fassung is None:
        melden(f"FEHLER: Port {port} ist belegt. Einen anderen wählen, etwa --port {port + 1}.")
        return 1
    if fassung != FASSUNG:
        melden("FEHLER: Die Webseite läuft noch mit dem Stand vor dem letzten Update. Startet sie "
               "beim Anmelden, dann ./webseite.sh --einrichten aufrufen; läuft sie in einem "
               "Terminal, sie dort mit Strg+C beenden und neu starten.")
        return 1
    melden(f"Die Webseite läuft schon: {adresse}")
    if browser:
        webbrowser.open(adresse)
    return 0


def bedienen(port: int, browser: bool) -> int:
    """Der Server im Vordergrund, auch unter launchd."""
    protokoll_kuerzen()
    adresse = f"http://{ADRESSE}:{port}/"
    try:
        seite = SEITE.read_bytes()
    except OSError as e:
        melden(f"FEHLER: {SEITE} ist nicht lesbar ({type(e).__name__}).")
        return 1
    vertonungen = Vertonungen(ablage())
    try:
        server = Server(port, vertonungen, seite)
    except OSError as e:
        if e.errno == errno.EADDRINUSE:
            return port_belegt(port, browser)
        melden(f"FEHLER: Port {port} lässt sich nicht öffnen ({e.strerror}).")
        return 1
    try:
        if not vertonungen.sperren():
            melden("FEHLER: Die Vertonungen gehören schon einer laufenden Webseite, vermutlich mit "
                   "einem anderen Port. Diese zuerst beenden.")
            server.server_close()
            return 1
    except OSError as e:
        melden(f"FEHLER: {vertonungen.ordner} ist nicht beschreibbar ({type(e).__name__}).")
        server.server_close()
        return 1
    vertonungen.vorbereiten()
    vom_backup_ausnehmen(vertonungen.ordner)
    threading.Thread(target=laufend_aufraeumen, args=(vertonungen,), daemon=True).start()

    def beenden(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, beenden)
    log.info("Webseite bereit: %s", adresse)
    if browser:
        melden("Beenden mit Strg+C.")
        webbrowser.open(adresse)
    with contextlib.suppress(KeyboardInterrupt):
        server.serve_forever()
    server.server_close()
    vertonungen.beenden()
    log.info("Webseite beendet")
    return 0


# LaunchAgent (nur macOS)


def plist_pfad() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{DIENST}.plist"


def plist_inhalt(port: int, ffmpeg: str) -> dict:
    """Der LaunchAgent. Ohne ProcessType drosselt launchd CPU und Ein-/Ausgabe, und qwen.py erbt
    das. launchd gibt keine Umgebung des Terminals weiter, deshalb stehen der Ordner von ffmpeg
    und gesetzte Pfade für Stimmen und Modelle hier. Neu gestartet wird nur nach einem Fehler und
    höchstens einmal je Minute."""
    protokoll = str(protokoll_pfad())
    pfade = dict.fromkeys([str(Path(ffmpeg).parent), "/usr/bin", "/bin", "/usr/sbin", "/sbin"])
    umgebung = {"PATH": ":".join(pfade)}
    for name in ("STIMMWERK_STIMMEN", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "HF_HOME",
                 "HF_HUB_CACHE"):
        if os.environ.get(name):
            umgebung[name] = os.environ[name]
    return {"Label": DIENST,
            "ProgramArguments": [sys.executable, str(Path(__file__).resolve()),
                                 "--ohne-browser", "--port", str(port)],
            "RunAtLoad": True, "KeepAlive": {"SuccessfulExit": False}, "ThrottleInterval": 60,
            "ProcessType": "Interactive", "Umask": 0o077, "EnvironmentVariables": umgebung,
            "StandardOutPath": protokoll, "StandardErrorPath": protokoll}


def launchctl(*argumente: str) -> subprocess.CompletedProcess:
    return subprocess.run(["/bin/launchctl", *argumente], capture_output=True, text=True)


def dienst_ziel() -> str:
    return f"gui/{os.getuid()}/{DIENST}"


def dienst_geladen() -> bool:
    return launchctl("print", dienst_ziel()).returncode == 0


def dienst_laden() -> subprocess.CompletedProcess:
    """plist_pfad() laden. enable davor: Eine früher abgeschaltete Kennung lehnt bootstrap sonst
    dauerhaft mit „5: Input/output error“ ab."""
    launchctl("enable", dienst_ziel())
    return launchctl("bootstrap", f"gui/{os.getuid()}", str(plist_pfad()))


def dienst_entladen() -> bool:
    """Den LaunchAgent beenden und warten, bis launchd ihn vergessen hat; bootout kehrt früher
    zurück, und ein bootstrap davor scheitert. False, wenn er nach 15 s noch da ist."""
    launchctl("bootout", dienst_ziel())
    ende = time.monotonic() + 15
    while dienst_geladen():
        if time.monotonic() > ende:
            melden("FEHLER: launchd beendet die laufende Webseite nicht. "
                   "Bitte ab- und wieder anmelden und es noch einmal versuchen.")
            return False
        time.sleep(0.2)
    return True


def nur_macos() -> bool:
    if sys.platform == "darwin":
        return True
    melden("FEHLER: --einrichten und --entfernen gibt es nur unter macOS. "
           "Ohne Option startet ./webseite.sh die Seite im Vordergrund.")
    return False


def einrichten(port: int) -> int:
    """Beim Anmelden starten. Nach einem Update derselbe Aufruf, er startet den Server neu."""
    if not nur_macos():
        return 1
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        melden("FEHLER: ffmpeg fehlt (brew install ffmpeg).")
        return 1
    lief = dienst_geladen()
    if not dienst_entladen():
        return 1
    if not port_frei(port):
        melden(f"FEHLER: Port {port} ist belegt"
               + (", die Webseite läuft dort in einem Terminal. Sie dort mit Strg+C beenden."
                  if laufende_fassung(port) is not None
                  else f". Einen anderen wählen, etwa --port {port + 1}."))
        if lief and plist_pfad().is_file():
            dienst_laden()  # wie vorher, die alte plist ist noch unberührt
        return 1
    inhalt = plist_inhalt(port, ffmpeg)
    Path(inhalt["StandardErrorPath"]).parent.mkdir(parents=True, exist_ok=True)
    pfad = plist_pfad()
    pfad.parent.mkdir(parents=True, exist_ok=True)
    with open(pfad, "wb") as datei:
        plistlib.dump(inhalt, datei)
    pfad.chmod(0o644)
    ergebnis = dienst_laden()
    if ergebnis.returncode != 0:
        melden(f"FEHLER: launchctl bootstrap scheiterte: {ergebnis.stderr.strip()}")
        return 1
    ende = time.monotonic() + 20
    while laufende_fassung(port) != FASSUNG:
        if time.monotonic() > ende:
            melden("FEHLER: Die Webseite antwortet nicht. "
                   f"Protokoll: {inhalt['StandardErrorPath']}")
            return 1
        time.sleep(0.2)
    melden(f"Eingerichtet: http://{ADRESSE}:{port}/ startet ab jetzt mit der Anmeldung. "
           "Am besten ein Lesezeichen anlegen.")
    return 0


def entfernen() -> int:
    if not nur_macos():
        return 1
    if not dienst_geladen() and not plist_pfad().exists():
        melden("Der Start beim Anmelden war nicht eingerichtet.")
        return 0
    if not dienst_entladen():
        return 1
    plist_pfad().unlink(missing_ok=True)
    melden(f"Entfernt. Die Vertonungen liegen noch in {ablage()}.")
    return 0


def port_zahl(wert: str) -> int:
    if not re.fullmatch(r"[1-9][0-9]{3,4}", wert) or not 1024 <= int(wert) <= 65535:
        raise argparse.ArgumentTypeError("Der Port muss zwischen 1024 und 65535 liegen.")
    return int(wert)


def main() -> int:
    parser = argparse.ArgumentParser(description="Lokale Webseite: Text vertonen und anhören")
    parser.add_argument("--port", type=port_zahl, default=PORT)
    parser.add_argument("--ohne-browser", action="store_true", help="den Browser nicht öffnen")
    parser.add_argument("--einrichten", action="store_true", help="beim Anmelden starten (macOS)")
    parser.add_argument("--entfernen", action="store_true", help="den Start wieder abschalten")
    args = parser.parse_args()
    logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(asctime)s %(message)s",
                        datefmt="%Y-%m-%d %H:%M:%S")
    # qwen warnt mit dem Namen der Stimme, wenn es sie doppelt gibt
    logging.getLogger("qwen").setLevel(logging.CRITICAL)
    if args.einrichten:
        return einrichten(args.port)
    if args.entfernen:
        return entfernen()
    os.umask(0o077)  # was Server, qwen.py und ffmpeg schreiben, nur für den Benutzer
    return bedienen(args.port, not args.ohne_browser)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
