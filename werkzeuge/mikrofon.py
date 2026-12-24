"""
mikrofon.py - ob ein anderes Programm das Mikrofon benutzt, abgefragt über Core Audio (macOS)

Nur Standardbibliothek und ctypes, damit es mit jedem Python ab 3.9 läuft, auch mit dem
System-Python von macOS. Genutzt vom Sprechdienst (Pause, solange das Mikrofon belegt ist) und
von `pruefen` im Hook-Skript.

Die Abfrage hat zwei Stufen, weil die zweite teuer ist:
1. Gerät: Läuft ein Gerät mit Eingangsstrom (kAudioDevicePropertyDeviceIsRunningSomewhere)?
   Rund 1,5 ms für alle Geräte. Läuft keines, ist das Mikrofon frei.
2. Prozesse: Welche Prozesse nehmen gerade auf (kAudioProcessPropertyIsRunningInput, ab macOS
   14.2)? Rund 5 ms je Prozess, 280 ms für 55 Prozesse; im Sekundentakt belastet das coreaudiod
   und tccd spürbar (Minutes, Issue 1127). Ein Gerät mit Ein- und Ausgang läuft auch, wenn nur
   abgespielt wird; erst die Prozesse sagen, ob jemand aufnimmt.

Gemessen am 03.12.2026 auf einem Mac mini mit macOS 27.2.

Usage:
    python3 -I werkzeuge/mikrofon.py [--json] [--ignorieren "BUNDLE_ODER_NAME ..."]
        Gerät, Prozesse mit Eingang und das Ergebnis; fragt die Prozesse immer, auch ohne
        laufendes Gerät. Exit 0, auch wenn das Mikrofon belegt ist; Exit 1, wenn die Abfrage hier
        nicht geht (kein macOS, macOS vor 14.2); Exit 2 bei falschem Aufruf.
    python3 -I werkzeuge/mikrofon.py --probe [PID]
        Ob Core Audio antwortet: fragt nur die Liste der Geräte, gesund in 0,3 bis 0,4 s. Exit 0
        bei mindestens einem Gerät, sonst 1; ohne Frist, hängt coreaudiod, hängt auch der Aufruf.
        Mit PID endet er mit Exit 1, sobald dieser Prozess nicht mehr sein Elternprozess ist.
"""

# Ohne den Import scheitern die Annotationen mit X | None unter Python 3.9 (das System-Python von
# macOS), weil sie dort schon beim Definieren der Funktion ausgewertet werden
from __future__ import annotations

import argparse
import ctypes
import json
import os
import struct
import sys
import threading
import time
from typing import NamedTuple

# Prozesse, die das Mikrofon dauerhaft halten, ohne dass jemand spricht. arkaudiod (Audio
# Routing Kit von Rogue Amoeba, kommt mit Audio Hijack, Loopback, SoundSource) meldet ständig
# Eingang ohne Gerät. Die Mac-App meldet Eingang, solange sie andere Töne dämpft (sie liest dann
# einen Process-Tap, daempfen.py); ohne Ausnahme hielte die Pause an, das Dämpfen endete, der
# Dienst spräche weiter, und alles begänne von vorn (gemessen 05.12.2026)
IGNORIEREN_VORGABE = frozenset({"com.rogueamoeba.arkaudiod", "io.github.fidpa.stimmwerk"})

_COREAUDIO = "/System/Library/Frameworks/CoreAudio.framework/CoreAudio"
_COREFOUNDATION = "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
_SYSTEM = 1  # kAudioObjectSystemObject
ELTERN_RUNDE = 0.5  # Sekunden zwischen zwei Blicken der Probe auf ihren Elternprozess
_UTF8 = 0x08000100  # kCFStringEncodingUTF8


def _vier(code: str) -> int:
    """Vierzeichen-Code von Core Audio als Zahl, etwa "glob"."""
    return struct.unpack(">I", code.encode("ascii"))[0]


_GLOBAL = _vier("glob")
_EINGANG = _vier("inpt")
_GERAETE = _vier("dev#")  # kAudioHardwarePropertyDevices
_PROZESSE = _vier("prs#")  # kAudioHardwarePropertyProcessObjectList
_STROEME = _vier("stm#")  # kAudioDevicePropertyStreams
_LAEUFT_IRGENDWO = _vier("gone")  # kAudioDevicePropertyDeviceIsRunningSomewhere
_GERAETENAME = _vier("lnam")  # kAudioObjectPropertyName
_PID = _vier("ppid")  # kAudioProcessPropertyPID
_BUNDLE = _vier("pbid")  # kAudioProcessPropertyBundleID
_NIMMT_AUF = _vier("piri")  # kAudioProcessPropertyIsRunningInput


class Prozess(NamedTuple):
    """Ein Prozess, der gerade aufnimmt. bundle ist leer bei Kommandozeilenprogrammen."""

    pid: int
    bundle: str
    name: str


class _Adresse(ctypes.Structure):
    _fields_ = [
        ("selector", ctypes.c_uint32),
        ("scope", ctypes.c_uint32),
        ("element", ctypes.c_uint32),
    ]


_bibliotheken: tuple | None = None


def _laden():
    """(CoreAudio, CoreFoundation, libproc) oder None außerhalb von macOS. Einmal geladen."""
    global _bibliotheken
    if sys.platform != "darwin":
        return None
    if _bibliotheken is None:
        ca = ctypes.CDLL(_COREAUDIO)
        zeiger = ctypes.POINTER(_Adresse)
        u32p = ctypes.POINTER(ctypes.c_uint32)
        ca.AudioObjectHasProperty.argtypes = [ctypes.c_uint32, zeiger]
        ca.AudioObjectHasProperty.restype = ctypes.c_ubyte
        ca.AudioObjectGetPropertyDataSize.argtypes = [
            ctypes.c_uint32, zeiger, ctypes.c_uint32, ctypes.c_void_p, u32p]
        ca.AudioObjectGetPropertyDataSize.restype = ctypes.c_int32
        ca.AudioObjectGetPropertyData.argtypes = [
            ctypes.c_uint32, zeiger, ctypes.c_uint32, ctypes.c_void_p, u32p, ctypes.c_void_p]
        ca.AudioObjectGetPropertyData.restype = ctypes.c_int32
        cf = ctypes.CDLL(_COREFOUNDATION)
        cf.CFStringGetCString.argtypes = [
            ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
        cf.CFStringGetCString.restype = ctypes.c_ubyte
        cf.CFRelease.argtypes = [ctypes.c_void_p]
        cf.CFRelease.restype = None
        libproc = ctypes.CDLL("/usr/lib/libproc.dylib")
        libproc.proc_name.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_uint32]
        libproc.proc_name.restype = ctypes.c_int
        _bibliotheken = (ca, cf, libproc)
    return _bibliotheken


def _roh(ca, objekt: int, selector: int, scope: int = _GLOBAL) -> bytes | None:
    """Wert einer Eigenschaft als Bytes, None bei einem Fehler (etwa ein beendeter Prozess)."""
    adresse = _Adresse(selector, scope, 0)
    groesse = ctypes.c_uint32(0)
    if ca.AudioObjectGetPropertyDataSize(objekt, ctypes.byref(adresse), 0, None,
                                         ctypes.byref(groesse)):
        return None
    puffer = ctypes.create_string_buffer(groesse.value)
    if ca.AudioObjectGetPropertyData(objekt, ctypes.byref(adresse), 0, None,
                                     ctypes.byref(groesse), puffer):
        return None
    return puffer.raw[:groesse.value]


def _zahlen(daten: bytes | None) -> list[int] | None:
    if daten is None:
        return None
    anzahl = len(daten) // 4
    return list(struct.unpack(f"<{anzahl}I", daten[:anzahl * 4]))


def _text(ca, cf, objekt: int, selector: int) -> str:
    """CFString-Eigenschaft als str, leer bei Fehler. Der Aufrufer von Core Audio besitzt den
    String und gibt ihn frei."""
    daten = _roh(ca, objekt, selector)
    if not daten or len(daten) < ctypes.sizeof(ctypes.c_void_p):
        return ""
    zeiger = struct.unpack("<Q", daten[:8])[0]
    if not zeiger:
        return ""
    try:
        puffer = ctypes.create_string_buffer(1024)
        if not cf.CFStringGetCString(zeiger, puffer, len(puffer), _UTF8):
            return ""
        return puffer.value.decode("utf-8", "replace")
    finally:
        cf.CFRelease(zeiger)


def _programmname(libproc, pid: int) -> str:
    puffer = ctypes.create_string_buffer(256)
    if libproc.proc_name(pid, puffer, len(puffer)) <= 0:
        return ""
    return puffer.value.decode("utf-8", "replace")


def verfuegbar() -> bool:
    """Kann dieses System die Prozesse fragen? Nur macOS ab 14.2 kennt die Prozessliste."""
    try:
        bib = _laden()
    except OSError:
        return False
    if bib is None:
        return False
    adresse = _Adresse(_PROZESSE, _GLOBAL, 0)
    return bool(bib[0].AudioObjectHasProperty(_SYSTEM, ctypes.byref(adresse)))


def geraete() -> list[str] | None:
    """Namen der Geräte mit Eingangsstrom, die gerade laufen; None, wenn unbekannt. Ein Gerät mit
    Ein- und Ausgang zählt auch, wenn es nur abspielt: Core Audio meldet beides zusammen."""
    try:
        bib = _laden()
    except OSError:
        return None
    if bib is None:
        return None
    ca, cf, _ = bib
    liste = _zahlen(_roh(ca, _SYSTEM, _GERAETE))
    if liste is None:
        return None
    laufend = []
    for geraet in liste:
        if not _roh(ca, geraet, _STROEME, _EINGANG):
            continue  # kein Eingang, oder das Gerät ist eben verschwunden
        wert = _zahlen(_roh(ca, geraet, _LAEUFT_IRGENDWO))
        if wert and wert[0]:
            laufend.append(_text(ca, cf, geraet, _GERAETENAME) or str(geraet))
    return laufend


def antwortet() -> bool:
    """Nennt Core Audio mindestens ein Gerät? Kehrt nicht zurück, solange coreaudiod hängt; der
    Sprechdienst fragt deshalb in einem eigenen Prozess (stillstand.CoreAudio)."""
    try:
        bib = _laden()
    except OSError:
        return False
    return bib is not None and bool(_zahlen(_roh(bib[0], _SYSTEM, _GERAETE)))


def _mit_eltern_enden(pid: int) -> None:
    """Eigener Thread der Probe: beendet sie, sobald pid nicht mehr ihr Elternprozess ist. Der
    Hauptthread kann in Core Audio hängen und merkt es selbst nicht, auch SIGKILL des Dienstes
    lässt so keine Probe zurück."""
    while os.getppid() == pid:
        time.sleep(ELTERN_RUNDE)
    os._exit(1)


def geraet_laeuft() -> bool | None:
    """Läuft irgendein Gerät mit Eingangsstrom? None, wenn unbekannt."""
    liste = geraete()
    return None if liste is None else bool(liste)


def roh_prozesse() -> list[Prozess] | None:
    """Alle Prozesse mit laufendem Eingang, ungefiltert; None, wenn unbekannt."""
    if not verfuegbar():
        return None
    ca, cf, libproc = _laden()
    liste = _zahlen(_roh(ca, _SYSTEM, _PROZESSE))
    if liste is None:
        return None
    gefunden = []
    for objekt in liste:
        wert = _zahlen(_roh(ca, objekt, _NIMMT_AUF))
        if not wert or not wert[0]:
            continue
        pid = _zahlen(_roh(ca, objekt, _PID))
        if not pid:
            continue
        gefunden.append(Prozess(pid[0], _text(ca, cf, objekt, _BUNDLE),
                                _programmname(libproc, pid[0])))
    return gefunden


def anzeigename(prozess: Prozess) -> str:
    """Name für Status und Menü. proc_name kürzt auf 32 Zeichen, und manche Programme heißen
    nach ihrer Version (Claude Code als „2.1.334“); dann der letzte Teil der Bundle-ID."""
    name = prozess.name
    if name and not name[0].isdigit():
        return name
    if prozess.bundle:
        return prozess.bundle.rsplit(".", 1)[-1]
    return name or f"pid {prozess.pid}"


def auswerten(roh: list[Prozess], ignorieren=(), ohne_pid: int | None = None) -> list[Prozess]:
    """Prozesse ohne den eigenen und ohne die ignorierten (Bundle-ID oder Programmname, genau;
    IGNORIEREN_VORGABE gilt immer)."""
    weg = IGNORIEREN_VORGABE | set(ignorieren)
    return [p for p in roh
            if p.pid != ohne_pid and p.bundle not in weg and p.name not in weg]


def prozesse(ignorieren=(), ohne_pid: int | None = None) -> list[Prozess] | None:
    """Prozesse, die gerade aufnehmen, ohne den eigenen und die ignorierten; None, wenn unbekannt.
    Teuer, siehe Docstring des Moduls."""
    roh = roh_prozesse()
    return None if roh is None else auswerten(roh, ignorieren, ohne_pid)


def belegt(ignorieren=(), ohne_pid: int | None = None) -> list[Prozess] | None:
    """Wer das Mikrofon belegt: leere Liste heißt frei, None heißt unbekannt. Fragt die Prozesse
    nur, wenn ein Gerät läuft. Ohne laufendes Gerät zählt auch ein Prozess mit Eingang nicht:
    corespeechd hält ihn bei „Hey Siri“ dauerhaft (heard, Issue 31), und AirPods melden ihren
    Lauf (gemessen 03.12.2026)."""
    if ohne_pid is None:
        ohne_pid = os.getpid()
    laeuft = geraet_laeuft()
    if laeuft is None:
        return None
    if not laeuft:
        return []
    return prozesse(ignorieren, ohne_pid)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="mikrofon.py", description="Ob ein anderes Programm das Mikrofon benutzt (macOS).")
    parser.add_argument("--json", action="store_true", help="Ausgabe als JSON")
    parser.add_argument("--ignorieren", default="",
                        help="Bundle-IDs oder Programmnamen, durch Leerzeichen getrennt")
    parser.add_argument("--probe", type=int, nargs="?", const=0, metavar="PID",
                        help="nur prüfen, ob Core Audio antwortet; endet mit dem Elternprozess PID")
    args = parser.parse_args(argv)
    if args.probe is not None:
        if args.probe:
            threading.Thread(target=_mit_eltern_enden, args=(args.probe,), daemon=True).start()
        return 0 if antwortet() else 1
    ignorieren = set(args.ignorieren.split())
    beginn = time.perf_counter()
    laufend = geraete()
    roh = roh_prozesse()
    dauer_ms = round((time.perf_counter() - beginn) * 1000)
    if roh is None:
        ergebnis = None
    else:
        ergebnis = auswerten(roh, ignorieren, os.getpid()) if laufend else []
    gefiltert = set(auswerten(roh or [], ignorieren, os.getpid()))
    if args.json:
        print(json.dumps({
            "verfuegbar": roh is not None,
            "geraete": laufend,
            "prozesse": [dict(p._asdict(), anzeige=anzeigename(p), ignoriert=p not in gefiltert)
                         for p in roh or []],
            "belegt": None if ergebnis is None else [dict(p._asdict(), anzeige=anzeigename(p))
                                                     for p in ergebnis],
            "dauer_ms": dauer_ms,
        }, ensure_ascii=False))
    else:
        if laufend is None:
            print("Gerät: unbekannt")
        else:
            print("Gerät: " + (", ".join(laufend) if laufend else "keines läuft"))
        if roh is None:
            print("Prozesse: Abfrage geht hier nicht (nur macOS ab 14.2)")
        for p in roh or []:
            vermerk = "" if p in gefiltert else " (ignoriert)"
            print(f"Prozess: {anzeigename(p)} {p.bundle or '-'} pid {p.pid}{vermerk}")
        if ergebnis is not None:
            namen = ", ".join(anzeigename(p) for p in ergebnis)
            print("Ergebnis: " + ("belegt von " + namen if ergebnis else "frei"))
        print(f"Dauer: {dauer_ms} ms")
    return 0 if roh is not None else 1


if __name__ == "__main__":
    sys.exit(main())
