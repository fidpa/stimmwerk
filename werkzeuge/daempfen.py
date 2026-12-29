"""
daempfen.py - Wache für das Dämpfen anderer Tonquellen, solange Stimmwerk spricht (macOS)

Nur Standardbibliothek und ctypes, damit es mit jedem Python ab 3.9 läuft. Die Mac-App startet
die Wache über `claude_sprechen.py daempfen wache`, solange der Schalter an ist, und liest ihre
Zeilen auf stdout. Hier steht, wann gedämpft wird und wer davon ausgenommen ist. Gedämpft wird
auf einem von zwei Wegen:

- Ohne SoundSource dämpft die App selbst (Daempfer.swift): Ein Process-Tap von Core Audio nimmt
  allen anderen Programmen den Ton ab und gibt ihn leiser wieder aus.
- Mit SoundSource (Rogue Amoeba) dämpft die Wache selbst über zwei Kurzbefehle, die SoundSource
  bedienen (SoundSourceWeg). Ein Tap geht dann nicht: SoundSource fängt den Ton anderer Programme
  ab und spielt ihn über seinen eigenen Dienst arkaudiod aus, die Stimme eingeschlossen. Ein Tap
  auf alles außer Stimmwerk dämpfte sie mit, einer ohne arkaudiod lief gar nicht, einer nur auf
  Safari ließ Safari laut (gemessen 05.12.2026). Dieser Weg ruht, solange Live-Aktivitäten für
  Kurzbefehle an sind (soundsource_daempft(), Grund bei SOUNDSOURCE_DAEMPFT): Dann dämpft mit
  SoundSource nichts, und die Wache stellt nur zurück, was in SoundSource gedämpft und gesichert
  ist.

Wann: Ton von Stimmwerk klingt auf einem Gerät nur unter player.lock, beim Dienst, der selbst
spielt, und bei SPERRE_PY im Hook-Skript (Ton anderer Rechner, Nochmal). Die Wache fragt alle
RUNDE Sekunden mit fcntl(F_GETLK), ob jemand die Sperre hält, und nimmt sie nie selbst: Hielte sie
sie auch nur kurz, läsen Wartende den Inhalt des letzten Halters und schickten SIGTERM an eine PID,
die es nicht mehr gibt (STOPP_PY). Unter macOS sieht F_GETLK eine flock-Sperre, unter Linux nicht
(gemessen 05.12.2026).

- Gedämpft wird erst nach TREFFER Runden in Folge. SPERRE_PY hält die Sperre auch ohne Ton
  (Projekt stumm über ssh), gemessen 204 bis 216 ms; zwei Runden fingen das nicht sicher.
- Der Dienst sperrt schon vor dem Rechnen des ersten Satzes, rund 2,5 s vor dem ersten Ton
  (gemessen 05.12.2026). Bei ihm wartet die Wache deshalb VORLAUF Sekunden, außer der erste Ton
  liegt schon beim Player: Dann steht SPIELT in der Sperrdatei, und sie dämpft sofort.
- Still ist, wenn der Dienst die Sperre in einer Pause hält (mikrofon_belegt oder pause in
  sprechdienst.zustand) und wenn ein Halter mit PID sie länger als SPERRE_ALTER hält: Der
  hängt (abgerissene Verbindung) und gibt sie erst frei, wenn jemand anderes spielen will.
- Zurück erst nach NACHLAUF Sekunden ohne Klang, damit die Musik zwischen Rückfrage und Antwort
  oder zwei Antworten nicht pumpt; dazwischen ist die Sperre kurz frei.
- Ausgenommen sind die App (Elternprozess), die Wache, der Dienst (PID aus der Sperrdatei oder
  der Zustandsdatei) und der Halter der Sperre, jeweils mit ihren Kindern: der Player von
  SPERRE_PY ist ein Kind. Zwei Taps, die sich gegenseitig abgreifen, legten Core Audio lahm
  (05.12.2026); deshalb nimmt sich die App immer selbst aus, und es läuft nur eine Wache.
- Der Faktor kommt aus DAEMPFUNG neben player.lock (Regler der App, 0 bis 100 Prozent, ohne
  Datei STAERKE_VORGABE), quadratisch wie der Regler der Lautstärke.

Der Weg über SoundSource, gemessen im Durchstich vom 05.12.2026 (SoundSource 6.2.0, macOS 27.2):

- „Stimmwerk lesen“ gibt die aktiven Quellen aus (Ton in den letzten 60 s), Kopfzeile KOPFZEILE,
  dann je Quelle Name und Lautstärke. „Stimmwerk setzen“ bekommt {Name: Wert} über stdin und setzt
  jede aktive Quelle, deren Name darin steht. Gerechnet wird hier, nicht im Kurzbefehl.
- Aufruf über die Kennung aus `shortcuts list`, weil Kurzbefehle Namen in NFD führt; Ausgabe nur
  über -o in eine Datei, weil ein Kurzbefehl mit Eingabe nichts nach stdout schreibt.
- Auf die Rückmeldung von „setzen“ verlässt sich nichts: Sie fehlte in 11 von 12 Läufen, obwohl
  die Aktionen liefen. Deshalb erst lesen, die Normalwerte sichern (SICHERUNG), dann setzen und mit
  einem zweiten Lesen prüfen. Ein Name verlässt die Sicherung nur, wenn ein Lesen zeigt, dass er
  zurück ist oder der Nutzer seinen Regler bewegt hat.
- Die Namen der Stimme in SoundSource (quellen_namen): der Name der App, wenn der verantwortliche
  Prozess in einem App-Bundle liegt („T3 Code (Beta)“), sonst der Dateiname des Programms
  („python3.12“ beim Dienst aus dem Terminal und aus Stimmwerk.app, „ffmpeg“ beim Ton anderer
  Rechner). Fremde Programme mit demselben Dateinamen bleiben deshalb laut.
- Jeder Endpfad der Wache stellt zurück. Nur ein harter Absturz lässt andere Programme leise, bis
  die Wache wieder läuft und nachholt.

Usage:
    python3 -I werkzeuge/daempfen.py --sperre PFAD --zustand PFAD
        Für Tests und das Terminal; die App ruft das Hook-Skript, das die Pfade kennt.

Zeilen auf stdout, je eine JSON-Zeile:
    {"wache": "bereit", "version": 4}
    {"kurzbefehle": true|false|null}  bei jedem Wechsel: beide Kurzbefehle da; null, sobald der
                                      Weg über SoundSource ruht (ab VERSION 4), vorher keine Zeile
    {"daempfen": true, "ausnehmen": [PID, ...], "faktor": 0.25}   wieder, sobald sich etwas ändert
    {"daempfen": false}
    {"soundsource": true|false}       beim Start und bei jedem Wechsel; solange true, kein Tap
    {"soundsource_daempft": true|false}   der Weg über SoundSource hat gedämpft bzw. zurückgestellt
    {"kurzbefehle_fehler": true|false}    FEHLER_GRENZE Aufrufe in Folge gescheitert bzw. wieder gut
    {"lebt": true}                                                  jede Sekunde

Exit-Codes: 0 Ende (Schalter aus, Elternprozess fort, SIGTERM, stdout geschlossen), 1 geht hier
nicht (kein macOS) oder Fehler, 2 falscher Aufruf, 3 eine andere Wache läuft nach WACHE_WARTEN
Sekunden noch.
"""

# Ohne den Import scheitern die Annotationen mit X | None unter Python 3.9 (System-Python von macOS)
from __future__ import annotations

import argparse
import contextlib
import ctypes
import json
import math
import os
import plistlib
import signal
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import uuid
from pathlib import Path

RUNDE = 0.2  # Sekunden zwischen zwei Abfragen der Sperre, wie SPERRE_RUNDE im Dienst
TREFFER = 3  # Runden in Folge, bevor gedämpft wird (0,4 s, über dem Halt ohne Ton)
NACHLAUF = 1.0  # Sekunden ohne Klang, bevor der Ton zurückkommt; deckt die Lücke zwischen Ansagen
VORLAUF = 1.0  # Sekunden nach dem Sperren durch den Dienst, bevor gedämpft wird, ohne SPIELT
LEBT = 1.0  # Sekunden zwischen zwei Lebenszeichen; die App löst den Tap nach 3 s ohne auf
SPERRE_ALTER = 600  # wie im Hook-Skript: ein Halter mit PID, der länger hält, hängt
STAERKE_VORGABE = 50  # Prozent, quadratisch etwa -12 dB; Regler der App
SOUNDSOURCE_RUNDE = 2.0  # Sekunden zwischen zwei Blicken auf die Prozessliste
VERSION = 4  # Stand der Zeilen; die App prüft ihn nicht, er steht für die Fehlersuche
# Bis so lange wartet eine neue Wache, bis die alte zurückgestellt hat: ein laufendes Dämpfen
# (dreimal lesen mit Frist, setzen, prüfen) und danach das Zurückstellen
WACHE_WARTEN = 40.0

# Programmdatei von SoundSource, am Ende des Pfads; gleich, wo die App liegt
SOUNDSOURCE = "/SoundSource.app/Contents/MacOS/SoundSource"
SOUNDSOURCE_BUNDLE = "com.rogueamoeba.soundsource"

# Kurzbefehle für SoundSource. Namen ohne Umlaut: „shortcuts run“ fand einen Namen mit „ä“ nicht.
# Ein neuer Formatstand bekommt neue Namen, damit alte Kurzbefehle nicht falsch antworten
KURZBEFEHL_LESEN = "Stimmwerk lesen"
KURZBEFEHL_SETZEN = "Stimmwerk setzen"
KOPFZEILE = "stimmwerk 1"
# Immer ausgenommen: der Name der App und die Namen, unter denen SoundSource den Ton anderer
# Rechner führt (gemessen „ffmpeg“ und „sshd-session“, je nach ssh-Sitzung). Er bleibt nach dem
# Sprechen 60 s aktiv und würde sonst beim nächsten Sprechen hier mitgedämpft (05.12.2026)
STIMMEN = ("Stimmwerk", "ffmpeg", "sshd", "sshd-session")
# „Wert aus Wörterbuch“ liest einen Punkt im Schlüssel als Pfad und bricht bei einem fehlenden
# Schlüssel wie „python3.12“ den ganzen Kurzbefehl ab (gemessen 05.12.2026). Deshalb tauschen
# „setzen“ und Kurzbefehle.setzen() den Punkt vor dem Nachschlagen gegen dieses Zeichen
PUNKT = "․"
LESEN_FRIST = 3.0  # Sekunden; warm 0,29 bis 0,38 s
LESEN_VERSUCHE = 3  # ein Lesen ohne Kopfzeile gilt als verloren und wird wiederholt
SETZEN_FRIST = 2.0  # Sekunden; die Aktionen brauchen 0,5 s, die Rückmeldung fehlt meist
NACHHOLEN = 5.0  # Sekunden zwischen zwei Versuchen, eine Quelle zurückzustellen
AUFGEBEN = 1800  # Sekunden ohne Erfolg, danach nennt nur noch pruefen die Quelle
# Ob die Wache über SoundSource dämpfen darf; wirksam nur zusammen mit live_aktivitaeten_aus(),
# zusammen soundsource_daempft(). Unter macOS 27 legt jeder `shortcuts run` eine Live-Aktivität
# an, die der Systemprozess WidgetRenderer_Activities nie freigibt: je Aufruf 1 bis 2 MB, auch
# ohne SoundSource und über „Shortcuts Events“; nach einem Testtag 10,7 GB und zwei volle Kerne
# im Leerlauf, der ganze Mac reagierte träge (gemessen 06.12.2026 unter 27.2). Seit 27.3 lassen
# sich Live-Aktivitäten je App abschalten (Systemeinstellungen > Menüleiste > Live-Aktivitäten).
# Mit dem Schalter für Kurzbefehle aus blieb der Renderer über 20 Aufrufe gleich, mit ihm an
# wuchs er um 1,8 MB je Aufruf (gemessen 16.12.2026). Ab Werk ist er an. Ruht der Weg, stellt die
# Wache nur eine liegende Sicherung zurück, und das selten
SOUNDSOURCE_DAEMPFT = True
# Zustand des Schalters: AppAuthorizationRecords, Schlüssel LIVE_KURZBEFEHLE, 0 heißt aus. Vor
# macOS 27.3 fehlt der Eintrag; dann ruht der Weg, weil dort niemand ohne Verlust gemessen hat
LIVE_AKTIVITAETEN = Path.home() / "Library" / "Preferences" / "com.apple.liveactivitiesd.plist"
LIVE_KURZBEFEHLE = "com.apple.shortcuts"
LIVE_HINWEIS = ("in den Systemeinstellungen unter Menüleiste > Live-Aktivitäten den Schalter für "
                "Kurzbefehle ausschalten")
NACHHOLEN_RUHEND = 60.0  # Sekunden zwischen zwei Versuchen, solange der Weg ruht
KURZBEFEHLE_RUNDE = 10.0  # Sekunden zwischen zwei Blicken auf die Kurzbefehle
FEHLER_GRENZE = 3  # gescheiterte Aufrufe in Folge, bevor die App „gestört“ zeigt
EINRICHTEN_FRIST = 30.0  # Sekunden je Aufruf beim Einrichten; die ersten nach dem Import hängen
EINRICHTEN_VERSUCHE = 5
EINRICHTEN_WARTEN = 300.0  # Sekunden, bis der Nutzer den Import bestätigt hat

# Namen der Dateien neben player.lock, wie im Hook-Skript (DAEMPFEN, DAEMPFUNG)
SCHALTER = "daempfen"
DAEMPFUNG = "daempfung"
WACHE_SPERRE = "daempfen.wache"
SICHERUNG = "daempfen.soundsource"
SICHERUNG_SPERRE = "daempfen.soundsource.lock"
SPERRE_HALTER = "dienst"  # wie in sprechdienst.py: der Dienst schreibt ein Wort statt einer PID
SPIELT = "spielt"  # wie SPERRE_SPIELT in sprechdienst.py: der erste Ton liegt beim Player
# Felder der Zustandsdatei in der Pause bei belegtem Mikrofon und in der von Hand
MIKROFON_BELEGT = "mikrofon_belegt"
PAUSE_VON_HAND = "pause"

RC_LAEUFT_SCHON = 3

# Ergebnis eines Schritts auf dem Weg über SoundSource
OK, NICHTS, FEHLER = "ok", "nichts", "fehler"

# struct flock unter macOS: off_t l_start, off_t l_len, pid_t l_pid, short l_type, short l_whence
_FLOCK_DARWIN = "qqihh"


def staerke_lesen(ordner: Path) -> int:
    """Prozent aus DAEMPFUNG: ohne Datei, unlesbar oder ohne Zahl in der ersten Zeile
    STAERKE_VORGABE, über 100 gilt 100 (100 heißt: nicht leiser)."""
    try:
        inhalt = (ordner / DAEMPFUNG).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return STAERKE_VORGABE
    zeile = (inhalt.splitlines()[:1] or [""])[0].strip()
    if not zeile or zeile.strip("0123456789"):
        return STAERKE_VORGABE
    return min(int(zeile), 100)


def faktor(prozent: int) -> float:
    """Amplitude des gedämpften Tons, quadratisch wie lautstaerke_faktor im Dienst."""
    return round((max(0, min(prozent, 100)) / 100.0) ** 2, 4)


def sperre_pruefen(pfad: Path) -> tuple[bool, str]:
    """(gehalten, Inhalt) über F_GETLK, ohne die Sperre zu nehmen. Nur macOS: Das Format von
    struct flock ist das von Darwin, und unter Linux sieht F_GETLK keine flock-Sperre."""
    import fcntl

    try:
        fd = os.open(pfad, os.O_RDWR)
    except OSError:
        return False, ""
    try:
        anfrage = struct.pack(_FLOCK_DARWIN, 0, 0, 0, fcntl.F_WRLCK, 0)
        typ = struct.unpack(_FLOCK_DARWIN, fcntl.fcntl(fd, fcntl.F_GETLK, anfrage))[3]
        if typ == fcntl.F_UNLCK:
            return False, ""
        return True, os.pread(fd, 200, 0).decode("utf-8", "replace")
    except OSError:
        return False, ""
    finally:
        os.close(fd)


def zustand_lesen(pfad: Path) -> dict | None:
    """Zustandsdatei des Dienstes, None, wenn sie fehlt oder kaputt ist."""
    try:
        inhalt = json.loads(pfad.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return inhalt if isinstance(inhalt, dict) else None


_libproc = None


def _proc():
    """libproc mit den Signaturen, die hier gebraucht werden (nur macOS)."""
    global _libproc
    if _libproc is None:
        lib = ctypes.CDLL("/usr/lib/libproc.dylib")
        lib.proc_listchildpids.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_int]
        lib.proc_listchildpids.restype = ctypes.c_int
        lib.proc_listallpids.argtypes = [ctypes.c_void_p, ctypes.c_int]
        lib.proc_listallpids.restype = ctypes.c_int
        lib.proc_pidpath.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
        lib.proc_pidpath.restype = ctypes.c_int
        _libproc = lib
    return _libproc


def kinder(pid: int) -> list[int]:
    """Alle Nachfahren eines Prozesses über proc_listchildpids (macOS); anderswo leer."""
    if sys.platform != "darwin" or pid <= 0:
        return []
    puffer = (ctypes.c_int * 256)()
    anzahl = _proc().proc_listchildpids(pid, puffer, ctypes.sizeof(puffer))
    direkt = [puffer[i] for i in range(max(0, min(anzahl, 256))) if puffer[i] > 0]
    return direkt + [n for k in direkt for n in kinder(k)]


def prozesspfade() -> dict[int, str]:
    """Programmpfad je PID über proc_listallpids und proc_pidpath (macOS); anderswo leer.
    Prozesse, deren Pfad nicht lesbar ist (anderer Nutzer), fehlen."""
    if sys.platform != "darwin":
        return {}
    lib = _proc()
    puffer = (ctypes.c_int * 8192)()
    anzahl = lib.proc_listallpids(puffer, ctypes.sizeof(puffer))
    pfad = ctypes.create_string_buffer(4096)
    pfade = {}
    for i in range(max(0, min(anzahl, 8192))):
        if puffer[i] > 0 and lib.proc_pidpath(puffer[i], pfad, ctypes.sizeof(pfad)) > 0:
            pfade[puffer[i]] = pfad.value.decode("utf-8", "replace")
    return pfade


def soundsource_laeuft(pfade=None) -> bool:
    """Ob SoundSource läuft, nach den Programmpfaden aller Prozesse; außerhalb von macOS False.
    Gefragt wird nach der App, nicht nach arkaudiod: Der Dienst gehört auch zu anderen
    Programmen von Rogue Amoeba und läuft weiter, wenn SoundSource beendet ist."""
    pfade = prozesspfade() if pfade is None else pfade
    return any(p.endswith(SOUNDSOURCE) for p in pfade.values())


_live_stand: tuple = (None, None)


def live_aktivitaeten(pfad: Path | None = None) -> bool | None:
    """Schalter für Live-Aktivitäten von Kurzbefehlen (LIVE_AKTIVITAETEN): False heißt aus,
    True an, None kein Schalter (Datei oder Eintrag fehlt, etwa vor macOS 27.3, oder nicht
    lesbar). Die Wache fragt jede Runde; gelesen wird die Datei nur, wenn sich ihr Zeitstempel
    ändert. Sie liest die Datei, nicht cfprefsd: Am 16.12.2026 stand ein Umlegen des Schalters
    dort binnen zwei Minuten, vor dem nächsten Messlauf; schneller gemessen ist es nicht."""
    pfad = pfad or LIVE_AKTIVITAETEN
    global _live_stand
    try:
        stand = (str(pfad), pfad.stat().st_mtime_ns)
    except OSError:
        return None
    if _live_stand[0] == stand:
        return _live_stand[1]
    try:
        with open(pfad, "rb") as datei:
            inhalt = plistlib.load(datei)
    except (OSError, plistlib.InvalidFileException, ValueError):
        return None
    eintraege = inhalt.get("AppAuthorizationRecords") if isinstance(inhalt, dict) else None
    wert = eintraege.get(LIVE_KURZBEFEHLE) if isinstance(eintraege, dict) else None
    # 0 und False heißen aus; True ist zwar == 1, aber nie == 0
    zustand = None if not isinstance(wert, (int, bool)) else wert != 0
    _live_stand = (stand, zustand)
    return zustand


def live_aktivitaeten_aus(pfad: Path | None = None) -> bool:
    """Ob Live-Aktivitäten für Kurzbefehle aus sind; ohne Schalter False."""
    return live_aktivitaeten(pfad) is False


def soundsource_daempft() -> bool:
    """Ob die Wache über SoundSource dämpfen darf: SOUNDSOURCE_DAEMPFT und der Schalter für
    Live-Aktivitäten von Kurzbefehlen aus."""
    return SOUNDSOURCE_DAEMPFT and live_aktivitaeten_aus()


_verantwortlich_fn = None


def verantwortlich(pid: int) -> int | None:
    """PID des Prozesses, dem macOS den Prozess zurechnet (Datenschutz, Ton in SoundSource),
    über responsibility_get_pid_responsible_for_pid aus libSystem. Die Funktion ist nicht
    öffentlich; fehlt sie, außerhalb von macOS und bei Prozessen anderer Nutzer None."""
    global _verantwortlich_fn
    if sys.platform != "darwin" or pid <= 0:
        return None
    if _verantwortlich_fn is None:
        try:
            lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
            fn = lib.responsibility_get_pid_responsible_for_pid
        except (OSError, AttributeError):
            return None
        fn.argtypes = [ctypes.c_int]
        fn.restype = ctypes.c_int
        _verantwortlich_fn = fn
    r = _verantwortlich_fn(pid)
    return r if r > 0 else None


def _nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def _bundle_namen(bundle: str) -> set[str]:
    """Ordnername, CFBundleName und CFBundleDisplayName eines App-Bundles."""
    namen = {Path(bundle).stem}
    try:
        info = plistlib.loads((Path(bundle) / "Contents" / "Info.plist").read_bytes())
    except (OSError, ValueError):
        return namen
    if isinstance(info, dict):
        for k in ("CFBundleName", "CFBundleDisplayName"):
            wert = info.get(k)
            if isinstance(wert, str) and wert:
                namen.add(wert)
    return namen


def quellen_namen(pids, pfade=None, verantwortlich_quelle=None) -> set[str]:
    """Namen, unter denen der Ton dieser PIDs in SoundSource erscheinen kann, NFC-normalisiert:
    je PID der Dateiname ihres Programms, der Dateiname des Programms des verantwortlichen
    Prozesses und, wenn der in einem App-Bundle liegt, dessen Namen; dazu immer STIMMEN.
    Gemessen 05.12.2026: Dienst aus T3 Code „T3 Code (Beta)“, aus dem Terminal und aus
    Stimmwerk.app „python3.12“, Ton anderer Rechner „ffmpeg“ oder „sshd-session“."""
    pfade = prozesspfade() if pfade is None else pfade
    verantwortlich_quelle = verantwortlich_quelle or verantwortlich
    namen = set(STIMMEN)
    for pid in pids:
        eigen = pfade.get(pid)
        if eigen:
            namen.add(Path(eigen).name)
        r = verantwortlich_quelle(pid)
        zustaendig = pfade.get(r) if r else None
        if zustaendig:
            namen.add(Path(zustaendig).name)
            if ".app/" in zustaendig:
                namen |= _bundle_namen(zustaendig[:zustaendig.index(".app/") + 4])
    return {_nfc(n) for n in namen if n}


# Kurzbefehle als Plist. Kodierung nach dem Quellcode von Cherri (shortcut.go): Bedingung 100
# heißt „hat einen Wert“, Präfix 1 „alle Bedingungen“; Schleife und Bedingung bestehen aus Anfang
# (WFControlFlowMode 0) und Ende (2) mit derselben GroupingIdentifier; Eigenschaften eines
# Elements über WFPropertyVariableAggrandizement. Import ohne rote Aktion am 05.12.2026.

_PLATZHALTER = "￼"  # steht im Text für einen eingesetzten Wert


def _kennung() -> str:
    return str(uuid.uuid4()).upper()


def _aktion(bezeichner: str, parameter: dict) -> dict:
    return {"WFWorkflowActionIdentifier": bezeichner, "WFWorkflowActionParameters": parameter}


def _soundsource(intent: str, parameter: dict) -> dict:
    deskriptor = {"AppIntentIdentifier": intent, "BundleIdentifier": SOUNDSOURCE_BUNDLE,
                  "Name": "SoundSource"}
    return _aktion(f"{SOUNDSOURCE_BUNDLE}.{intent}",
                   dict(parameter, AppIntentDescriptor=deskriptor))


def _anhang(wert: dict) -> dict:
    return {"Value": wert, "WFSerializationType": "WFTextTokenAttachment"}


def _ausgabe(name: str, kennung: str) -> dict:
    return {"OutputName": name, "OutputUUID": kennung, "Type": "ActionOutput"}


def _variable(name: str) -> dict:
    return {"Type": "Variable", "VariableName": name}


def _element(eigenschaft: str | None = None) -> dict:
    """Das Element der laufenden Schleife, auf Wunsch eine Eigenschaft davon."""
    wert = _variable("Repeat Item")
    if eigenschaft:
        wert["Aggrandizements"] = [{"Type": "WFPropertyVariableAggrandizement",
                                    "PropertyName": eigenschaft}]
    return wert


def _text(*teile) -> dict:
    """Text aus Zeichenketten und eingesetzten Werten; Positionen in UTF-16-Einheiten."""
    s, werte = "", {}
    for t in teile:
        if isinstance(t, str):
            s += t
        else:
            werte[f"{{{len(s.encode('utf-16-le')) // 2}, 1}}"] = t
            s += _PLATZHALTER
    return {"Value": {"string": s, "attachmentsByRange": werte},
            "WFSerializationType": "WFTextTokenString"}


def _ende(bezeichner: str, gruppe: str, kennung: str | None = None) -> dict:
    return _aktion(bezeichner, {"GroupingIdentifier": gruppe, "WFControlFlowMode": 2,
                                "UUID": kennung or _kennung()})


def _kurzbefehl(aktionen: list, eingabe: bool) -> dict:
    return {
        "WFWorkflowActions": aktionen,
        "WFWorkflowClientVersion": "4711.1.1",
        "WFWorkflowMinimumClientVersion": 900,
        "WFWorkflowMinimumClientVersionString": "900",
        "WFWorkflowHasShortcutInputVariables": eingabe,
        "WFWorkflowInputContentItemClasses": ["WFStringContentItem"],
        "WFWorkflowOutputContentItemClasses": ["WFStringContentItem"],
        "WFWorkflowTypes": [],
        "WFWorkflowImportQuestions": [],
        "WFQuickActionSurfaces": [],
        "WFWorkflowIcon": {"WFWorkflowIconGlyphNumber": 59511,
                           "WFWorkflowIconStartColor": 4282601983},
    }


def kurzbefehl_lesen() -> dict:
    """„Stimmwerk lesen“: KOPFZEILE, dann je aktive Quelle Name, Tabulator, Lautstärke."""
    quellen, gruppe, schleife, zusammen = (_kennung() for _ in range(4))
    return _kurzbefehl([
        _soundsource("GetActiveApplications", {"UUID": quellen}),
        _aktion("is.workflow.actions.repeat.each",
                {"GroupingIdentifier": gruppe, "WFControlFlowMode": 0,
                 "WFInput": _anhang(_ausgabe("Active Applications", quellen))}),
        _aktion("is.workflow.actions.gettext",
                {"UUID": _kennung(),
                 "WFTextActionText": _text(_element("Name"), "\t", _element("Volume"))}),
        _ende("is.workflow.actions.repeat.each", gruppe, schleife),
        _aktion("is.workflow.actions.text.combine",
                {"UUID": zusammen, "WFTextSeparator": "New Lines",
                 "text": _anhang(_ausgabe("Repeat Results", schleife))}),
        _aktion("is.workflow.actions.output",
                {"WFOutput": _text(KOPFZEILE + "\n", _ausgabe("Combined Text", zusammen)),
                 "WFNoOutputSurfaceBehavior": "Respond"}),
    ], False)


def kurzbefehl_setzen() -> dict:
    """„Stimmwerk setzen“: Eingabe {Name: Wert}, im Namen PUNKT statt Punkt; setzt jede aktive
    Quelle, deren Name darin steht. Kein GetSource per Name, das hing im Durchstich bis zum
    Abbruch."""
    eingabe, quellen, wert, name, zusammen, schluessel = (_kennung() for _ in range(6))
    schleife, bedingung = _kennung(), _kennung()
    hat_wert = {"WFCondition": 100, "WFInput": {
        "Type": "Variable", "Variable": _anhang(_ausgabe("Dictionary Value", wert))}}
    return _kurzbefehl([
        _aktion("is.workflow.actions.detect.dictionary",
                {"UUID": eingabe, "WFInput": _anhang({"Type": "ExtensionInput"})}),
        _soundsource("GetActiveApplications", {"UUID": quellen}),
        _aktion("is.workflow.actions.repeat.each",
                {"GroupingIdentifier": schleife, "WFControlFlowMode": 0,
                 "WFInput": _anhang(_ausgabe("Active Applications", quellen))}),
        _aktion("is.workflow.actions.text.replace",
                {"UUID": schluessel, "WFInput": _text(_element("Name")),
                 "WFReplaceTextFind": ".", "WFReplaceTextReplace": PUNKT,
                 "WFReplaceTextCaseSensitive": True, "WFReplaceTextRegularExpression": False}),
        _aktion("is.workflow.actions.getvalueforkey",
                {"UUID": wert, "WFDictionaryKey": _text(_ausgabe("Updated Text", schluessel)),
                 "WFInput": _anhang(_ausgabe("Dictionary", eingabe))}),
        _aktion("is.workflow.actions.conditional", {
            "GroupingIdentifier": bedingung, "WFControlFlowMode": 0,
            "WFConditions": {"Value": {"WFActionParameterFilterPrefix": 1,
                                       "WFActionParameterFilterTemplates": [hat_wert]},
                             "WFSerializationType": "WFContentPredicateTableTemplate"}}),
        _soundsource("SetSourceVolumeIntent",
                     {"UUID": _kennung(), "operation": "set", "source": _anhang(_element()),
                      "volume": _anhang(_ausgabe("Dictionary Value", wert))}),
        _aktion("is.workflow.actions.gettext",
                {"UUID": name, "WFTextActionText": _text(_element("Name"))}),
        _aktion("is.workflow.actions.appendvariable",
                {"WFVariableName": "gesetzt", "WFInput": _anhang(_ausgabe("Text", name))}),
        _ende("is.workflow.actions.conditional", bedingung),
        _ende("is.workflow.actions.repeat.each", schleife),
        _aktion("is.workflow.actions.text.combine",
                {"UUID": zusammen, "WFTextSeparator": "New Lines",
                 "text": _anhang(_variable("gesetzt"))}),
        _aktion("is.workflow.actions.output",
                {"WFOutput": _text(KOPFZEILE + "\n", _ausgabe("Combined Text", zusammen)),
                 "WFNoOutputSurfaceBehavior": "Respond"}),
    ], True)


KURZBEFEHLE = {KURZBEFEHL_LESEN: kurzbefehl_lesen, KURZBEFEHL_SETZEN: kurzbefehl_setzen}


def _zahl(wert: float):
    """Ganze Zahl, wo es eine ist: SoundSource bekommt 50, nicht 50.0."""
    return int(wert) if float(wert).is_integer() else wert


def _gleich(a: float, b: float) -> bool:
    return abs(a - b) < 0.5


def ausgabe_lesen(text: str) -> dict | None:
    """Lautstärke je Name aus der Ausgabe von „lesen“; None ohne Kopfzeile (Ausgabe verloren,
    nicht „keine Quelle“). Namen bleiben, wie SoundSource sie liefert, weil „setzen“ genau sie
    vergleicht. Zahlen auch mit Dezimalkomma."""
    zeilen = text.splitlines()
    if not zeilen or zeilen[0].strip() != KOPFZEILE:
        return None
    werte = {}
    for zeile in zeilen[1:]:
        name, _, wert = zeile.rpartition("\t")
        try:
            zahl = float(wert.strip().replace(",", "."))
        except ValueError:
            continue
        if name and math.isfinite(zahl):
            werte[name] = _zahl(zahl)
    return werte


def setzen_eingabe(werte: dict) -> str:
    """Eingabe für „setzen“: JSON, im Namen PUNKT statt Punkt, ganze Zahlen ohne „.0“."""
    return json.dumps({n.replace(".", PUNKT): _zahl(v) for n, v in werte.items()},
                      ensure_ascii=False)


class Ausfuehrer:
    """Startet ein Programm mit Eingabe auf stdin und Frist; abbrechen() beendet den laufenden
    Aufruf aus einem anderen Faden. Eigene Prozessgruppe, damit ein SIGINT im Terminal ihn nicht
    trifft; stderr geht dorthin, wohin das der Wache geht (Protokoll der App)."""

    def __init__(self):
        self._sperre = threading.Lock()
        self._prozess = None

    def __call__(self, argv: list, eingabe: str | None, frist: float) -> tuple[int | None, str]:
        try:
            p = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 start_new_session=True)
        except OSError as e:
            print(f"{argv[0]} nicht startbar: {e}", file=sys.stderr)
            return None, ""
        with self._sperre:
            self._prozess = p
        try:
            aus, _ = p.communicate((eingabe or "").encode("utf-8"), timeout=frist)
            return p.returncode, aus.decode("utf-8", "replace")
        except subprocess.TimeoutExpired:
            p.kill()
            p.communicate()
            return None, ""
        finally:
            with self._sperre:
                self._prozess = None

    def abbrechen(self) -> None:
        with self._sperre:
            p = self._prozess
        if p is not None and p.poll() is None:
            p.kill()


class Kurzbefehle:
    """Aufrufe von „lesen“ und „setzen“ über `shortcuts`. Der Ausführer ist austauschbar, damit
    kein Test ein echtes `shortcuts` startet. halt() sagt, ob kein Aufruf mehr beginnen soll."""

    def __init__(self, ausfuehrer=None, halt=None):
        self.ausfuehrer = ausfuehrer or Ausfuehrer()
        self.halt = halt or (lambda: False)

    def kennungen(self) -> dict:
        """Kennung je Name (NFC) aus `shortcuts list --show-identifiers`, Zeilen „Name (UUID)“."""
        rc, aus = self.ausfuehrer(["shortcuts", "list", "--show-identifiers"], None, 10.0)
        if rc != 0:
            return {}
        ergebnis = {}
        for zeile in aus.splitlines():
            name, _, rest = zeile.rstrip().rpartition(" (")
            if name and rest.endswith(")"):
                ergebnis[_nfc(name)] = rest[:-1]
        return ergebnis

    def da(self) -> bool:
        vorhanden = self.kennungen()
        return all(n in vorhanden for n in KURZBEFEHLE)

    def lauf(self, name: str, eingabe: str | None, frist: float) -> tuple[int | None, str]:
        """rc und Inhalt der Datei hinter -o; (None, "") ohne Kurzbefehl oder nach halt."""
        if self.halt():
            return None, ""
        kennung = self.kennungen().get(name)
        if not kennung:
            return None, ""
        with tempfile.TemporaryDirectory(prefix="stimmwerk-kurzbefehl") as tmp:
            ziel = Path(tmp) / "ausgabe.txt"
            rc, _ = self.ausfuehrer(["shortcuts", "run", kennung, "-o", str(ziel)], eingabe,
                                    frist)
            try:
                return rc, ziel.read_text(encoding="utf-8", errors="replace")
            except OSError:
                return rc, ""

    def lesen(self, frist: float = LESEN_FRIST, versuche: int = LESEN_VERSUCHE) -> dict | None:
        """Aktive Quellen mit Lautstärke; None, wenn kein Versuch eine Kopfzeile lieferte."""
        for _ in range(versuche):
            if self.halt():
                return None
            werte = ausgabe_lesen(self.lauf(KURZBEFEHL_LESEN, None, frist)[1])
            if werte is not None:
                return werte
        return None

    def setzen(self, werte: dict, frist: float = SETZEN_FRIST) -> None:
        """Setzt die Quellen und beendet den Aufruf nach der Frist. Rückmeldung und rc zählen
        nicht (fehlten im Durchstich meist, obwohl es wirkte); geprüft wird mit lesen()."""
        if werte:
            self.lauf(KURZBEFEHL_SETZEN, setzen_eingabe(werte), frist)

    def abbrechen(self) -> None:
        abbrechen = getattr(self.ausfuehrer, "abbrechen", None)
        if abbrechen:
            abbrechen()


@contextlib.contextmanager
def sicherung_sperre(ordner: Path):
    """flock auf SICHERUNG_SPERRE um jedes Lesen, Setzen und Schreiben der Sicherung: Wache und
    `daempfen aus` im Hook-Skript könnten sonst zugleich zurückstellen."""
    import fcntl

    ordner.mkdir(parents=True, exist_ok=True)
    with open(ordner / SICHERUNG_SPERRE, "a+") as datei:
        fcntl.flock(datei, fcntl.LOCK_EX)
        yield


def sicherung_lesen(ordner: Path) -> dict:
    """{"seit", "gedaempft": {Name: {"normal", "ziel"}}, "zurueck_seit"}; ohne Datei leer.
    Einträge ohne zwei Zahlen fallen weg."""
    try:
        daten = json.loads((ordner / SICHERUNG).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(daten, dict):
        return {}
    roh = daten.get("gedaempft")
    gedaempft = {}
    for name, eintrag in (roh.items() if isinstance(roh, dict) else ()):
        if isinstance(eintrag, dict) and all(
                isinstance(eintrag.get(k), (int, float)) and not isinstance(eintrag.get(k), bool)
                for k in ("normal", "ziel")):
            gedaempft[name] = {"normal": eintrag["normal"], "ziel": eintrag["ziel"]}
    daten["gedaempft"] = gedaempft
    return daten


def sicherung_schreiben(ordner: Path, daten: dict) -> None:
    """Atomar über os.replace; ohne gedämpfte Quelle wird die Datei gelöscht."""
    pfad = ordner / SICHERUNG
    if not daten.get("gedaempft"):
        pfad.unlink(missing_ok=True)
        return
    tmp = pfad.with_name(f".{SICHERUNG}.{os.getpid()}")
    tmp.write_text(json.dumps(daten, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    os.replace(tmp, pfad)


def ziele(aktiv: dict, gedaempft: dict, ausnahmen, anteil: float) -> tuple[dict, dict]:
    """(setzen, Sicherung neu) für ein Dämpfen auf anteil (Faktor aus faktor()).

    - Ziel ist max(1, aufgerundet Normalwert mal anteil); 0 hieße in SoundSource stumm.
    - Normalwert ist der gelesene Wert, oder der gesicherte, wenn der Name schon gesichert ist:
      Sonst sicherte ein zweites Dämpfen den gedämpften Wert und dämpfte 100 auf 25 auf 6.
    - Quellen unter 0 oder über 100 % (Boost) bleiben unberührt.
    - Ausgenommene Namen, die gesichert sind (die Stimme läuft jetzt unter diesem Namen), und
      Namen, deren Ziel nicht unter dem Normalwert liegt (Regler auf 100), bekommen ihren
      Normalwert und bleiben gesichert, bis das Zurückstellen sie geprüft hat."""
    aus = {_nfc(n) for n in ausnahmen}
    neu = {n: dict(e) for n, e in gedaempft.items()}
    setzen = {}
    for name, wert in aktiv.items():
        alt = gedaempft.get(name)
        normal = alt["normal"] if alt else wert
        ziel = max(1, math.ceil(round(normal * anteil, 6)))
        if _nfc(name) in aus or ziel >= normal:
            if alt and not _gleich(wert, normal):
                setzen[name] = normal
            continue
        if not 0 < normal <= 100:
            continue
        neu[name] = {"normal": normal, "ziel": ziel}
        if not _gleich(wert, ziel):
            setzen[name] = ziel
    return setzen, neu


def daempfen_soundsource(kb: Kurzbefehle, ordner: Path, ausnahmen, anteil: float,
                         wanduhr=None) -> str:
    """Ein Dämpfen: lesen, Sicherung schreiben, setzen, mit lesen prüfen. OK, wenn die Prüfung
    die Ziele zeigt, NICHTS ohne Änderung, FEHLER ohne Kopfzeile oder wenn ein Ziel fehlt. Das
    Ergebnis der Prüfung ändert die Sicherung nie: Erst das Zurückstellen löscht Einträge."""
    wanduhr = wanduhr or time.time
    with sicherung_sperre(ordner):
        aktiv = kb.lesen()
        if aktiv is None:
            return FEHLER
        daten = sicherung_lesen(ordner)
        setzen, neu = ziele(aktiv, daten["gedaempft"] if daten else {}, ausnahmen, anteil)
        if neu and not daten.get("gedaempft"):
            daten["seit"] = round(wanduhr())
        daten["gedaempft"] = neu
        daten.pop("zurueck_seit", None)
        sicherung_schreiben(ordner, daten)  # vor dem Setzen: Bricht es ab, ist gesichert
        if not setzen:
            return NICHTS
        kb.setzen(setzen)
        geprueft = kb.lesen()
    if geprueft is None:
        return FEHLER
    return OK if all(_gleich(geprueft[n], w) for n, w in setzen.items() if n in geprueft) \
        else FEHLER


def zurueckstellen(kb: Kurzbefehle, ordner: Path, wanduhr=None) -> tuple[str, int]:
    """Ein Versuch, die gesicherten Quellen zurückzustellen: lesen, nur Quellen setzen, die noch
    ihr Ziel zeigen, mit lesen prüfen. Gibt (Ergebnis, Zahl der Quellen, die gesichert bleiben).

    Ein Name verlässt die Sicherung nur, wenn ein Lesen seinen Normalwert zeigt oder einen
    dritten Wert: Dann hat der Nutzer den Regler bewegt, und sein Wert gilt. Nicht aktive
    Quellen (pausiert, Programm beendet) und alles nach einem verlorenen Lesen bleiben."""
    wanduhr = wanduhr or time.time
    with sicherung_sperre(ordner):
        daten = sicherung_lesen(ordner)
        gedaempft = daten.get("gedaempft") or {}
        if not gedaempft:
            return NICHTS, 0
        daten.setdefault("zurueck_seit", round(wanduhr()))
        ergebnis = NICHTS
        aktiv = kb.lesen()
        if aktiv is None:
            ergebnis = FEHLER
        else:
            setzen = {}
            for name in [n for n in gedaempft if n in aktiv]:
                if _gleich(aktiv[name], gedaempft[name]["ziel"]):
                    setzen[name] = gedaempft[name]["normal"]
                else:
                    del gedaempft[name]
                    ergebnis = OK
            if setzen:
                kb.setzen(setzen)
                geprueft = kb.lesen()
                if geprueft is None:
                    ergebnis = FEHLER
                else:
                    ergebnis = OK
                    for name in setzen:
                        if name not in geprueft:
                            continue
                        if _gleich(geprueft[name], gedaempft[name]["ziel"]):
                            ergebnis = FEHLER
                        else:
                            del gedaempft[name]
        daten["gedaempft"] = gedaempft
        sicherung_schreiben(ordner, daten)
        return ergebnis, len(gedaempft)


def sicherung_beschreiben(ordner: Path, wache: bool, jetzt: float | None = None) -> str | None:
    """Satz für pruefen, wenn eine Sicherung liegt: welche Quellen mit welchem Normalwert, wer
    zurückstellt (wache: eine Wache läuft) und ob die Wache nach AUFGEBEN Sekunden aufgegeben
    hat. Ohne Sicherung None."""
    daten = sicherung_lesen(ordner)
    gedaempft = daten.get("gedaempft")
    if not gedaempft:
        return None
    jetzt = time.time() if jetzt is None else jetzt
    namen = ", ".join(f"{n} ({_zahl(e['normal'])} %)" for n, e in sorted(gedaempft.items()))
    zurueck = daten.get("zurueck_seit")
    if isinstance(zurueck, (int, float)) and jetzt - zurueck >= AUFGEBEN:
        return (f"Regler in SoundSource prüfen: {namen} ließen sich nicht zurückstellen; in "
                "Klammern der Wert vor dem Dämpfen")
    seit = daten.get("seit")
    wann = (f" seit {time.strftime('%H:%M', time.localtime(seit))}"
            if isinstance(seit, (int, float)) else "")
    wer = ("die Wache stellt sie zurück, sobald sie wieder spielen" if wache
           else "daempfen aus stellt sie zurück, wenn SoundSource läuft und sie spielen")
    return (f"in SoundSource gedämpft{wann}: {namen}, in Klammern der Wert vor dem Dämpfen; "
            f"{wer}")


def _signieren(kb: Kurzbefehle, ordner: Path, name: str) -> Path | None:
    """Plist schreiben und signieren, zuerst nur für Kontakte (ohne Upload an Apple), dann für
    alle. Die signierte Datei trägt Kennungen der Apple-ID: nie ins Repo, nie ins Protokoll."""
    roh = ordner / f"{name}.roh.shortcut"
    fertig = ordner / f"{name}.shortcut"
    roh.write_bytes(plistlib.dumps(KURZBEFEHLE[name](), fmt=plistlib.FMT_XML))
    try:
        for modus in ("people-who-know-me", "anyone"):
            fertig.unlink(missing_ok=True)
            rc, _ = kb.ausfuehrer(["shortcuts", "sign", "--mode", modus, "--input", str(roh),
                                   "--output", str(fertig)], None, 60.0)
            try:
                if rc == 0 and fertig.read_bytes()[:4] == b"AEA1":
                    return fertig
            except OSError:
                pass
        fertig.unlink(missing_ok=True)
        return None
    finally:
        roh.unlink(missing_ok=True)


def einrichten(kb: Kurzbefehle, ordner: Path, melden=None, uhr=None, schlafen=None,
               warten: float = EINRICHTEN_WARTEN) -> tuple[bool, str]:
    """Kurzbefehle erzeugen, signieren, zum Import öffnen und einmal im Vordergrund aufrufen.
    Gibt (eingerichtet, Satz für den Nutzer). Fehlt nur einer, kommt nur der. Danach „lesen“ mit
    langer Frist, bis es antwortet (die ersten Aufrufe nach einem Import hängen), und „setzen“
    mit Wirkung (_setzen_pruefen): Eine Frage von Kurzbefehle, ob es auf SoundSource zugreifen
    darf, kommt so jetzt und nicht beim Sprechen."""
    melden = melden or (lambda text: print(text, file=sys.stderr))
    uhr = uhr or time.monotonic
    schlafen = schlafen or time.sleep
    fehlen = [n for n in KURZBEFEHLE if n not in kb.kennungen()]
    if fehlen:
        try:
            ordner.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            return False, f"Ordner {ordner} nicht anlegbar: {e}"
        try:
            dateien = []
            for name in fehlen:
                datei = _signieren(kb, ordner, name)
                if datei is None:
                    return False, (f"„{name}“ ließ sich nicht signieren (shortcuts sign); ohne "
                                   "die Kurzbefehle ruht das Dämpfen, solange SoundSource läuft")
                dateien.append(datei)
            for datei in dateien:
                kb.ausfuehrer(["open", str(datei)], None, 10.0)
            melden("Kurzbefehle zeigt den Import: je Kurzbefehl auf „Kurzbefehl hinzufügen“ "
                   "klicken")
            ende = uhr() + warten
            while True:
                vorhanden = kb.kennungen()
                fehlen = [n for n in KURZBEFEHLE if n not in vorhanden]
                if not fehlen or uhr() >= ende:
                    break
                schlafen(1.0)
        finally:
            for name in KURZBEFEHLE:
                (ordner / f"{name}.shortcut").unlink(missing_ok=True)
        if fehlen:
            return False, (f"Nicht importiert: {', '.join(fehlen)}. daempfen kurzbefehle "
                           "versucht es noch einmal")
    melden("Erster Aufruf der Kurzbefehle; nach einem Import dauert er oft länger")
    werte = None
    for _ in range(EINRICHTEN_VERSUCHE):
        werte = kb.lesen(frist=EINRICHTEN_FRIST, versuche=1)
        if werte is not None:
            break
    if werte is None:
        return False, (f"„{KURZBEFEHL_LESEN}“ antwortet nicht. Läuft SoundSource? daempfen "
                       "kurzbefehle versucht es noch einmal")
    return _setzen_pruefen(kb, werte)


def _setzen_pruefen(kb: Kurzbefehle, werte: dict) -> tuple[bool, str]:
    """Teil von einrichten(): „setzen“ einmal mit Wirkung aufrufen. Eine Quelle zwischen 2 und
    100 % geht um einen Punkt herunter und gleich wieder zurück; das hört niemand. Ein Aufruf mit
    unveränderten Werten bewies nichts: Am 05.12.2026 fehlte dem neu importierten „setzen“ der
    Zugriff auf SoundSource, und die Einrichtung meldete trotzdem Erfolg. Die erste Frage nach
    dem Zugriff wartet auf den Nutzer, deshalb mehrere Versuche mit langer Frist."""
    name = next((n for n, v in sorted(werte.items()) if 1 < v <= 100), None)
    if name is None:
        kb.lauf(KURZBEFEHL_SETZEN, setzen_eingabe({}), EINRICHTEN_FRIST)
        return True, ("Kurzbefehle für SoundSource eingerichtet. Gerade spielt kein Programm; ob "
                      f"„{KURZBEFEHL_SETZEN}“ wirkt, zeigt das erste Dämpfen")
    normal = werte[name]
    gewirkt = False
    try:
        for _ in range(EINRICHTEN_VERSUCHE):
            kb.lauf(KURZBEFEHL_SETZEN, setzen_eingabe({name: normal - 1}), EINRICHTEN_FRIST)
            geprueft = kb.lesen(frist=EINRICHTEN_FRIST)
            if geprueft is not None and _gleich(geprueft.get(name, normal), normal - 1):
                gewirkt = True
                break
    finally:
        kb.lauf(KURZBEFEHL_SETZEN, setzen_eingabe({name: normal}), EINRICHTEN_FRIST)
    zurueck = kb.lesen(frist=EINRICHTEN_FRIST)
    if zurueck is not None and not _gleich(zurueck.get(name, normal), normal):
        return False, (f"„{name}“ steht in SoundSource auf {_zahl(zurueck[name])} statt auf "
                       f"{_zahl(normal)} %; bitte den Regler dort zurückstellen")
    if not gewirkt:
        return False, (f"„{KURZBEFEHL_SETZEN}“ wirkt nicht. Darf der Kurzbefehl auf SoundSource "
                       "zugreifen? In der Kurzbefehle-App unter den Informationen des "
                       "Kurzbefehls, Datenschutz; danach daempfen kurzbefehle noch einmal")
    return True, ("Kurzbefehle für SoundSource eingerichtet; andere Töne werden beim Sprechen "
                  "über SoundSource leiser")


class SoundSourceWeg:
    """Dämpfen über die Kurzbefehle von SoundSource in einem eigenen Faden, damit die Runde der
    Wache nie auf `shortcuts` wartet. Die Wache sagt mit wollen(), was sie will; es gilt der
    jüngste Wunsch. Zeilen für stdout legt der Faden ab, die Wache holt sie mit abholen().

    - „daempfen“: nur solange die Sperre gehalten wird. Neu gedämpft wird, wenn sich die Namen
      der Stimme oder der Faktor ändern; nach einem Fehler frühestens nach NACHHOLEN Sekunden.
    - „halten“: Nachlauf, nichts tun; die Lücke zwischen Rückfrage und Antwort stellt nicht zurück.
    - „zurueck“: zurückstellen, solange eine Sicherung liegt und SoundSource läuft, alle
      NACHHOLEN Sekunden, bis AUFGEBEN Sekunden ohne Erfolg vergangen sind.

    Vor jedem Aufruf fragt der Weg, ob SoundSource läuft (2,7 ms): Ein Kurzbefehl mit einer
    Aktion von SoundSource startet es, und die Wache sieht nur alle SOUNDSOURCE_RUNDE Sekunden
    nach. Ein gerade beendetes SoundSource lief am 05.12.2026 nach 5 s wieder.
    """

    def __init__(self, ordner: Path, ausfuehrer=None, namen_quelle=None, uhr=None, wanduhr=None,
                 soundsource_quelle=None):
        self.ordner = ordner
        self._stopp = threading.Event()
        soundsource_quelle = soundsource_quelle or soundsource_laeuft
        self.kb = Kurzbefehle(ausfuehrer,
                              halt=lambda: self._stopp.is_set() or not soundsource_quelle())
        self.namen_quelle = namen_quelle or quellen_namen
        self.uhr = uhr or time.monotonic
        self.wanduhr = wanduhr or time.time
        self._bedingung = threading.Condition()
        self._soll = ("zurueck", (), 1.0, False)
        self._neu = False
        self._zeilen: list = []
        self._faden: threading.Thread | None = None
        self.kurzbefehle: bool | None = None
        self.kurzbefehle_gemeldet: bool | None = None
        self.kurzbefehle_zuletzt: float | None = None
        self.angewandt = None
        self.pause_bis: float | None = None
        self.nachholen_zuletzt: float | None = None
        self.aufgegeben = False
        self.fehler = 0
        self.fehler_gemeldet = False
        self.daempft: bool | None = None

    def wollen(self, zustand: str, pids, anteil: float, soundsource: bool) -> None:
        soll = (zustand, tuple(pids), anteil, bool(soundsource))
        with self._bedingung:
            if soll != self._soll:
                self._soll = soll
                self._neu = True
                self._bedingung.notify()

    def abholen(self) -> list:
        with self._bedingung:
            zeilen, self._zeilen = self._zeilen, []
        return zeilen

    def _melden(self, zeile: dict) -> None:
        with self._bedingung:
            self._zeilen.append(zeile)

    def kurzbefehle_pruefen(self) -> None:
        da = self.kb.da()
        self.kurzbefehle_zuletzt = self.uhr()
        # Ohne Dämpfen über SoundSource steht kurzbefehle auf null: Die App zeigt dann „ruht,
        # SoundSource läuft“ wie bei einem Kern, der die Kurzbefehle nicht kennt, und keinen
        # Eintrag zum Einrichten. Gefragt wird auch, wenn sich nur der Schalter für
        # Live-Aktivitäten ändert
        self.kurzbefehle = da
        gemeldet = da if soundsource_daempft() else None
        if gemeldet != self.kurzbefehle_gemeldet:
            self.kurzbefehle_gemeldet = gemeldet
            self._melden({"kurzbefehle": gemeldet})

    def _zaehlen(self, ergebnis: str) -> None:
        if ergebnis == FEHLER:
            self.fehler += 1
            if self.fehler >= FEHLER_GRENZE and not self.fehler_gemeldet:
                self.fehler_gemeldet = True
                self._melden({"kurzbefehle_fehler": True})
        elif ergebnis == OK:
            self.fehler = 0
            if self.fehler_gemeldet:
                self.fehler_gemeldet = False
                self._melden({"kurzbefehle_fehler": False})

    def _daempft(self, wert: bool) -> None:
        if wert != self.daempft:
            self.daempft = wert
            self._melden({"soundsource_daempft": wert})

    def schritt(self) -> None:
        """Ein Durchgang nach dem jüngsten Wunsch; der Faden ruft ihn nach jedem Wunsch und
        sonst jede Sekunde."""
        with self._bedingung:
            zustand, pids, anteil, soundsource = self._soll
        jetzt = self.uhr()
        if not soundsource:
            self.angewandt = None
            return
        # Beim Dämpfen nur, wenn es noch nie geschah: `shortcuts list` soll es nicht verzögern
        if self.kurzbefehle_zuletzt is None or (
                zustand != "daempfen" and jetzt - self.kurzbefehle_zuletzt >= KURZBEFEHLE_RUNDE):
            self.kurzbefehle_pruefen()
        if not self.kurzbefehle:
            return
        if zustand == "daempfen" and soundsource_daempft():
            self.aufgegeben = False
            self.nachholen_zuletzt = None
            if self.pause_bis is not None and jetzt < self.pause_bis:
                return
            namen = self.namen_quelle(pids)
            schluessel = (frozenset(namen), anteil)
            if schluessel == self.angewandt:
                return
            self.angewandt = schluessel
            if anteil >= 1 and not sicherung_lesen(self.ordner).get("gedaempft"):
                return  # Regler auf 100: nichts zu tun, kein Aufruf
            ergebnis = daempfen_soundsource(self.kb, self.ordner, namen, anteil, self.wanduhr)
            self._zaehlen(ergebnis)
            if ergebnis == FEHLER:
                self.angewandt = None
                self.pause_bis = jetzt + NACHHOLEN
            else:
                self.pause_bis = None
                if ergebnis == OK:
                    self._daempft(True)
        elif zustand == "zurueck":
            self.angewandt = None
            self.pause_bis = None
            abstand = NACHHOLEN if soundsource_daempft() else NACHHOLEN_RUHEND
            if self.aufgegeben or (self.nachholen_zuletzt is not None
                                   and jetzt - self.nachholen_zuletzt < abstand):
                return
            if not sicherung_lesen(self.ordner).get("gedaempft"):
                if self.daempft:
                    self._daempft(False)
                return
            self.nachholen_zuletzt = jetzt
            ergebnis, rest = zurueckstellen(self.kb, self.ordner, self.wanduhr)
            self._zaehlen(ergebnis)
            if not rest:
                self._daempft(False)
                self.nachholen_zuletzt = None
                return
            seit = sicherung_lesen(self.ordner).get("zurueck_seit")
            if isinstance(seit, (int, float)) and self.wanduhr() - seit >= AUFGEBEN:
                self.aufgegeben = True
                print(f"{rest} Quelle(n) in SoundSource nicht zurückgestellt, gebe auf; "
                      "claude_sprechen.py pruefen nennt sie", file=sys.stderr)

    def _laufen(self) -> None:
        while not self._stopp.is_set():
            try:
                self.schritt()
            # Breit: Der Faden soll melden und weiterlaufen, nicht still enden und die Musik
            # leise lassen (etwa OSError beim Schreiben der Sicherung)
            except Exception as e:
                print(f"Weg über SoundSource: {e!r}", file=sys.stderr)
                self._zaehlen(FEHLER)
            with self._bedingung:
                if not self._neu and not self._stopp.is_set():
                    self._bedingung.wait(timeout=1.0)
                self._neu = False

    def starten(self) -> None:
        self._faden = threading.Thread(target=self._laufen, name="soundsource", daemon=True)
        self._faden.start()

    def beenden(self, frist: float = 5.0) -> None:
        """Faden beenden; ein laufender Aufruf endet sofort, kein neuer beginnt."""
        self._stopp.set()
        with self._bedingung:
            self._bedingung.notify_all()
        self.kb.abbrechen()
        if self._faden is not None:
            self._faden.join(timeout=frist)


class Wache:
    """Entscheidet je Runde, ob gedämpft wird, und meldet das über ausgabe. Alles, was das System
    fragt, ist austauschbar, damit die Tests ohne macOS und ohne echte Uhr laufen. Mit weg
    übernimmt der Weg über SoundSource, solange SoundSource läuft."""

    def __init__(self, ordner: Path, sperre: Path, zustand: Path, ausgabe,
                 probe=None, zustand_quelle=None, kinder_quelle=None, uhr=None, wanduhr=None,
                 eltern: int | None = None, soundsource_quelle=None, weg=None):
        self.ordner = ordner
        self.sperre = sperre
        self.zustand = zustand
        self.ausgabe = ausgabe
        self.probe = probe or (lambda: sperre_pruefen(self.sperre))
        self.zustand_quelle = zustand_quelle or (lambda: zustand_lesen(self.zustand))
        self.kinder_quelle = kinder_quelle or kinder
        self.soundsource_quelle = soundsource_quelle or soundsource_laeuft
        self.weg = weg
        self.soundsource: bool | None = None
        self.soundsource_zuletzt: float | None = None
        self.uhr = uhr or time.monotonic
        self.wanduhr = wanduhr or time.time
        self.eltern = os.getppid() if eltern is None else eltern
        self.treffer = 0
        self.klang_seit: float | None = None
        self.frei_seit: float | None = None
        self.gedaempft = False
        self.letzte: dict | None = None
        self.lebt_zuletzt: float | None = None

    def schalter_an(self) -> bool:
        return (self.ordner / SCHALTER).exists()

    def klingt(self) -> tuple[bool, str]:
        """Ob hier gerade Ton von Stimmwerk klingt, und der Inhalt der Sperrdatei."""
        gehalten, inhalt = self.probe()
        if not gehalten:
            return False, ""
        teile = inhalt.split()
        if teile[:1] == [SPERRE_HALTER]:
            zustand = self.zustand_quelle() or {}
            return MIKROFON_BELEGT not in zustand and PAUSE_VON_HAND not in zustand, inhalt
        if len(teile) >= 2 and teile[0].isdigit():
            try:
                if self.wanduhr() - float(teile[1]) > SPERRE_ALTER:
                    return False, inhalt
            except ValueError:
                pass
        return True, inhalt

    def vorlauf_vorbei(self, inhalt: str, jetzt: float) -> bool:
        """Beim Dienst erst VORLAUF Sekunden nach dem ersten Treffer oder sobald SPIELT in der
        Sperrdatei steht; jeder andere Halter (SPERRE_PY) sperrt erst beim Abspielen."""
        teile = inhalt.split()
        if teile[:1] != [SPERRE_HALTER] or SPIELT in teile[3:]:
            return True
        return self.klang_seit is not None and jetzt - self.klang_seit >= VORLAUF

    def ausnehmen(self, inhalt: str) -> list[int]:
        """PIDs, deren Ton nicht gedämpft wird: App, Wache, Dienst und Halter mit Kindern."""
        wurzeln = {self.eltern, os.getpid()}
        teile = inhalt.split()
        if teile[:1] == [SPERRE_HALTER]:
            if len(teile) >= 3 and teile[2].isdigit():
                wurzeln.add(int(teile[2]))
        elif teile[:1] and teile[0].isdigit():
            wurzeln.add(int(teile[0]))
        pid = (self.zustand_quelle() or {}).get("pid")
        if isinstance(pid, int):
            wurzeln.add(pid)
        alle = set(wurzeln)
        for w in wurzeln:
            alle.update(self.kinder_quelle(w))
        return sorted(p for p in alle if p > 1)

    def runde(self) -> None:
        jetzt = self.uhr()
        zuletzt = self.soundsource_zuletzt
        if zuletzt is None or jetzt - zuletzt >= SOUNDSOURCE_RUNDE:
            self.soundsource_zuletzt = jetzt
            laeuft = bool(self.soundsource_quelle())
            if laeuft != self.soundsource:
                self.soundsource = laeuft
                self.ausgabe({"soundsource": laeuft})
                if laeuft and self.letzte is not None:
                    # Startet SoundSource beim Dämpfen, endet der Tap sofort
                    self.ausgabe({"daempfen": False})
                    self.letzte = None
        klang, inhalt = self.klingt()
        if klang:
            if self.treffer == 0:
                self.klang_seit = jetzt
            self.treffer += 1
            self.frei_seit = None
        else:
            self.treffer = 0
            if self.frei_seit is None:
                self.frei_seit = jetzt
        if not self.gedaempft and self.treffer >= TREFFER and self.vorlauf_vorbei(inhalt, jetzt):
            self.gedaempft = True
        elif self.gedaempft and not klang and jetzt - self.frei_seit >= NACHLAUF:
            self.zurueck()
        if not self.soundsource:
            self.tap_melden(klang, inhalt)
        self.weg_wollen(klang, inhalt)
        self.zeilen_abholen()
        self.leben(jetzt)

    def tap_melden(self, klang: bool, inhalt: str) -> None:
        """Zeilen für den Tap der App."""
        if self.gedaempft and klang:
            meldung = {"daempfen": True, "ausnehmen": self.ausnehmen(inhalt),
                       "faktor": faktor(staerke_lesen(self.ordner))}
            if meldung != self.letzte:
                self.ausgabe(meldung)
                self.letzte = meldung
        elif self.gedaempft and self.letzte is not None:
            # Im Nachlauf gilt ein neuer Regler-Wert sofort, die Ausnahmen bleiben
            neu = dict(self.letzte, faktor=faktor(staerke_lesen(self.ordner)))
            if neu != self.letzte:
                self.ausgabe(neu)
                self.letzte = neu

    def weg_wollen(self, klang: bool, inhalt: str) -> None:
        """Wunsch an den Weg über SoundSource; ohne SoundSource tut er nichts."""
        if self.weg is None:
            return
        if not self.gedaempft and klang:
            # Treffer oder Vorlauf laufen noch: nicht zurückstellen, was gleich wieder gedämpft
            # wird (eine neue Wache nach kill -9 der alten pumpte so einmal, 05.12.2026)
            self.weg.wollen("halten", (), 1.0, bool(self.soundsource))
        elif not self.gedaempft:
            self.weg.wollen("zurueck", (), 1.0, bool(self.soundsource))
        elif klang and self.soundsource and soundsource_daempft():
            self.weg.wollen("daempfen", self.ausnehmen(inhalt), faktor(staerke_lesen(self.ordner)),
                            True)
        else:
            self.weg.wollen("halten", (), 1.0, bool(self.soundsource))

    def zeilen_abholen(self) -> None:
        if self.weg is not None:
            for zeile in self.weg.abholen():
                self.ausgabe(zeile)

    def leben(self, jetzt: float) -> None:
        if self.lebt_zuletzt is None or jetzt - self.lebt_zuletzt >= LEBT:
            self.ausgabe({"lebt": True})
            self.lebt_zuletzt = jetzt

    def zurueck(self) -> None:
        if self.letzte is not None:
            self.ausgabe({"daempfen": False})
        self.gedaempft = False
        self.letzte = None
        self.treffer = 0

    def eltern_fort(self) -> bool:
        return os.getppid() != self.eltern or os.getppid() == 1


def sperre_nehmen(datei, warten: float, uhr=None, schlafen=None) -> bool:
    """flock auf eine offene Datei, bis zu warten Sekunden lang: Eine Wache, die gerade endet,
    stellt womöglich noch zurück. False, wenn sie danach noch ein anderer hält."""
    import fcntl

    uhr = uhr or time.monotonic
    schlafen = schlafen or time.sleep
    ende = uhr() + warten
    while True:
        try:
            fcntl.flock(datei, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            if uhr() >= ende:
                return False
            schlafen(RUNDE)


def abschliessen(weg: SoundSourceWeg | None, ordner: Path, soundsource_quelle=None) -> None:
    """Endpfad der Wache, gleich wie sie endet: Faden beenden samt laufendem Aufruf, dann einmal
    zurückstellen, wenn eine Sicherung liegt und SoundSource läuft (ohne SoundSource startete
    ein Kurzbefehl es womöglich). Schreibt nichts nach stdout, der Leser ist womöglich fort.
    Was nicht zurückkommt (Quelle pausiert), holt die nächste Wache nach."""
    if weg is None:
        return
    weg.beenden()
    if not sicherung_lesen(ordner).get("gedaempft"):
        return
    if not (soundsource_quelle or soundsource_laeuft)():
        return
    try:
        _, rest = zurueckstellen(Kurzbefehle(weg.kb.ausfuehrer), ordner, weg.wanduhr)
    except OSError as e:
        print(f"Zurückstellen über SoundSource ging nicht: {e}", file=sys.stderr)
        return
    if rest:
        print(f"{rest} Quelle(n) in SoundSource noch gedämpft; die nächste Wache stellt sie "
              "zurück", file=sys.stderr)


def wache_laufen(ordner: Path, sperre: Path, zustand: Path, ausgabe=None, ausfuehrer=None,
                 warten: float = WACHE_WARTEN) -> int:
    """Hauptschleife; ausgabe schreibt eine JSON-Zeile (Standard: stdout), ausfuehrer startet
    `shortcuts` (Standard: Ausfuehrer). Jeder Endpfad stellt über abschliessen zurück, bevor
    die Sperre der Wache frei wird."""
    if sys.platform != "darwin":
        print("Dämpfen geht nur unter macOS", file=sys.stderr)
        return 1
    try:
        ordner.mkdir(parents=True, exist_ok=True)
        einzig = open(ordner / WACHE_SPERRE, "a+")
    except OSError as e:
        print(f"Sperre der Wache nicht nutzbar: {e}", file=sys.stderr)
        return 1
    if not sperre_nehmen(einzig, warten):
        einzig.close()
        print("Eine andere Wache läuft schon", file=sys.stderr)
        return RC_LAEUFT_SCHON

    def schreiben(zeile: dict) -> None:
        try:
            sys.stdout.write(json.dumps(zeile) + "\n")
            sys.stdout.flush()
        except BrokenPipeError:
            # Ohne Leser: stdout ins Leere, sonst scheitert auch das Leeren beim Beenden
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
            raise

    ausgabe = ausgabe or schreiben
    ende = []
    # SIGINT und SIGHUP für den Start aus dem Terminal; die alten Handler kommen am Ende zurück.
    # Ein Signal beim Zurückstellen landet nur in ende und bricht es nicht ab
    vorher = {s: signal.signal(s, lambda *_: ende.append(True))
              for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)}
    weg = SoundSourceWeg(ordner, ausfuehrer)
    wache = Wache(ordner, sperre, zustand, ausgabe, weg=weg)
    try:
        ausgabe({"wache": "bereit", "version": VERSION})
        weg.kurzbefehle_pruefen()
        wache.zeilen_abholen()
        weg.starten()
        while not ende and wache.schalter_an() and not wache.eltern_fort():
            wache.runde()
            time.sleep(RUNDE)
        wache.zurueck()
    except BrokenPipeError:
        pass  # die App liest nicht mehr; ohne Leser gibt es auch keinen Tap
    finally:
        abschliessen(weg, ordner)
        einzig.close()
        for s, handler in vorher.items():
            signal.signal(s, handler)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="daempfen.py", description="Wache für das Dämpfen anderer Tonquellen (macOS).")
    parser.add_argument("--sperre", required=True, help="Pfad von player.lock")
    parser.add_argument("--zustand", required=True, help="Pfad von sprechdienst.zustand")
    args = parser.parse_args(argv)
    sperre = Path(args.sperre).expanduser()
    return wache_laufen(sperre.parent, sperre, Path(args.zustand).expanduser())


if __name__ == "__main__":
    sys.exit(main())
