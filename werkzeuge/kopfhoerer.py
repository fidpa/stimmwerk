"""
kopfhoerer.py - auf welchem Gerät der Ton landet und ob es ein Kopfhörer ist (Core Audio, macOS)

Nur Standardbibliothek und ctypes, ab Python 3.9, und ohne Import aus diesem Repo: Das Hook-Skript
schickt den Text dieser Datei über ssh an ein Gerät ohne Klon und führt ihn dort mit python3 -c
aus. Genutzt vom Sprechdienst (folgt dem Standardgerät, Schalter „nur mit Kopfhörer“), vom Halter
der Player-Sperre (SPERRE_PY im Hook-Skript) und vom Befehl kopfhoerer.

Als Kopfhörer gilt ein Gerät, dessen Ausgang sich so meldet (HOERER), oder eines, dessen UID der
Nutzer bestätigt hat (Datei GERAETE). Gemessen am 29.12.2026 auf einem Mac mini mit macOS 27.3:
AirPods Pro über Bluetooth melden 'hdph', ein Kabel in der Buchse 0x302 mit der Datenquelle
'hdpn', der eingebaute Lautsprecher 0x301 mit 'ispk', ein Lautsprecher an USB 'spkr'. Bluetooth
allein sagt nichts, auch Lautsprecher und Autos nutzen es. Was sich nicht bestimmen lässt, gilt
nicht als Kopfhörer.

Hängt coreaudiod, hängt auch jeder Aufruf hier. Wer eine Frist braucht, fragt in einem eigenen
Prozess oder Thread.

Usage:
    python3 -I werkzeuge/kopfhoerer.py [ORDNER]
        Eine Zeile JSON zum Standardgerät: name, uid, hoerer, index (Platz in der Geräteliste, wie
        ffmpeg -audio_device_index zählt). ORDNER enthält GERAETE. Exit 0; 1, wenn es kein Gerät
        gibt oder die Abfrage hier nicht geht; 2 bei falschem Aufruf.
    python3 -I werkzeuge/kopfhoerer.py --wache UID INDEX
        Schreibt alle WACHE_RUNDE Sekunden einen Punkt, solange das Gerät da ist, und endet mit
        Exit 1, sobald es fehlt oder in den ersten WACHE_INDEX Sekunden an einem anderen Platz
        steht. Endet auch mit seinem Elternprozess.
"""

from __future__ import annotations

import ctypes
import json
import os
import struct
import sys
import time
from collections.abc import Collection
from typing import Any, NamedTuple

GERAETE = "kopfhoerer-geraete"  # eine UID je Zeile, neben player.lock
WACHE_RUNDE = 0.3
WACHE_INDEX = 3.0

_COREAUDIO = "/System/Library/Frameworks/CoreAudio.framework/CoreAudio"
_COREFOUNDATION = "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
_SYSTEM = 1  # kAudioObjectSystemObject
_UTF8 = 0x08000100  # kCFStringEncodingUTF8


def _vier(code: str) -> int:
    """Vierzeichen-Code von Core Audio als Zahl, etwa "glob"."""
    return int(struct.unpack(">I", code.encode("ascii"))[0])


_GLOBAL = _vier("glob")
_AUSGANG = _vier("outp")
# kAudioStreamTerminalTypeHeadphones, dazu die Terminaltypen von USB: headphones und headset
HOERER = frozenset({_vier("hdph"), 0x302, 0x402})
# Datenquellen eines eingebauten Ausgangs. Ältere MacBooks haben für Buchse und Lautsprecher nur
# ein Gerät, dann unterscheidet sie allein die Quelle
_QUELLE_HOERER = _vier("hdpn")
_QUELLE_LAUTSPRECHER = _vier("ispk")


class Geraet(NamedTuple):
    """Ein Ausgabegerät. id vergibt Core Audio neu, wenn das Gerät wiederkommt; uid bleibt."""

    id: int
    uid: str
    name: str
    platz: int
    hoerer: bool


class _Adresse(ctypes.Structure):
    _fields_ = [("selector", ctypes.c_uint32), ("scope", ctypes.c_uint32),
                ("element", ctypes.c_uint32)]


_bibliotheken: tuple[Any, Any] | None = None


def _laden() -> tuple[Any, Any] | None:
    """(CoreAudio, CoreFoundation) oder None, wo es sie nicht gibt. Einmal geladen."""
    global _bibliotheken
    if sys.platform != "darwin":
        return None
    if _bibliotheken is None:
        try:
            ca, cf = ctypes.CDLL(_COREAUDIO), ctypes.CDLL(_COREFOUNDATION)
        except OSError:
            return None
        zeiger = ctypes.POINTER(_Adresse)
        u32p = ctypes.POINTER(ctypes.c_uint32)
        ca.AudioObjectGetPropertyDataSize.argtypes = [
            ctypes.c_uint32, zeiger, ctypes.c_uint32, ctypes.c_void_p, u32p]
        ca.AudioObjectGetPropertyDataSize.restype = ctypes.c_int32
        ca.AudioObjectGetPropertyData.argtypes = [
            ctypes.c_uint32, zeiger, ctypes.c_uint32, ctypes.c_void_p, u32p, ctypes.c_void_p]
        ca.AudioObjectGetPropertyData.restype = ctypes.c_int32
        cf.CFStringGetCString.argtypes = [
            ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
        cf.CFStringGetCString.restype = ctypes.c_ubyte
        cf.CFRelease.argtypes = [ctypes.c_void_p]
        cf.CFRelease.restype = None
        _bibliotheken = (ca, cf)
    return _bibliotheken


def _roh(objekt: int, code: str, scope: int = _GLOBAL) -> bytes | None:
    """Wert einer Eigenschaft, None bei einem Fehler (etwa ein Gerät, das eben verschwand)."""
    bib = _laden()
    if bib is None:
        return None
    adresse = _Adresse(_vier(code), scope, 0)
    groesse = ctypes.c_uint32(0)
    if bib[0].AudioObjectGetPropertyDataSize(objekt, ctypes.byref(adresse), 0, None,
                                             ctypes.byref(groesse)):
        return None
    puffer = ctypes.create_string_buffer(groesse.value)
    if bib[0].AudioObjectGetPropertyData(objekt, ctypes.byref(adresse), 0, None,
                                         ctypes.byref(groesse), puffer):
        return None
    return puffer.raw[:groesse.value]


def _zahlen(objekt: int, code: str, scope: int = _GLOBAL) -> list[int]:
    daten = _roh(objekt, code, scope) or b""
    anzahl = len(daten) // 4
    return list(struct.unpack(f"<{anzahl}I", daten[:anzahl * 4]))


def _text(objekt: int, code: str) -> str:
    """CFString-Eigenschaft als str, leer bei Fehler. Der Aufrufer besitzt sie und gibt sie frei."""
    bib = _laden()
    daten = _roh(objekt, code)
    if bib is None or not daten or len(daten) < 8:
        return ""
    zeiger = struct.unpack("<Q", daten[:8])[0]
    if not zeiger:
        return ""
    try:
        puffer = ctypes.create_string_buffer(1024)
        if not bib[1].CFStringGetCString(zeiger, puffer, len(puffer), _UTF8):
            return ""
        return puffer.value.decode("utf-8", "replace")
    finally:
        bib[1].CFRelease(zeiger)


def ist_hoerer(anschluesse: Collection[int], quellen: Collection[int], uid: str,
               bestaetigt: Collection[str]) -> bool:
    """anschluesse: Terminaltyp je Ausgangsstrom, quellen: die gewählte Datenquelle, leer ohne.
    Jeder Strom muss sich als Kopfhörer melden: Ein Sammelgerät aus Kopfhörer und Lautsprecher ist
    keiner."""
    if uid in bestaetigt or _QUELLE_HOERER in quellen:
        return True
    return (_QUELLE_LAUTSPRECHER not in quellen and bool(anschluesse)
            and all(a in HOERER for a in anschluesse))


def bestaetigte(ordner: str) -> frozenset[str]:
    """UIDs, die der Nutzer als Kopfhörer bestätigt hat. Ohne Datei oder unlesbar keine: Dann
    bleibt es im Zweifel still."""
    try:
        with open(os.path.join(ordner, GERAETE), encoding="utf-8", errors="replace") as datei:
            return frozenset(zeile.strip() for zeile in datei if zeile.strip())
    except OSError:
        return frozenset()


def ausgabe(wunsch: str = "", bestaetigt: Collection[str] = ()) -> Geraet | None:
    """Das Standardgerät oder das mit dem Namen wunsch (SPRECHEN_AUSGABE); None, wenn es das nicht
    eindeutig gibt. Eine Nummer zählt sounddevice in seiner eigenen Liste, sie bleibt offen."""
    alle = _zahlen(_SYSTEM, "dev#")
    if wunsch:
        namen = {g: _text(g, "lnam").lower() for g in alle if _roh(g, "stm#", _AUSGANG)}
        treffer = ([g for g, name in namen.items() if name == wunsch.lower()]
                   or [g for g, name in namen.items() if wunsch.lower() in name])
        if wunsch.isdigit() or len(treffer) != 1:
            return None
        gesucht = treffer[0]
    else:
        gesucht = (_zahlen(_SYSTEM, "dOut") or [0])[0]
    if gesucht not in alle:
        return None
    uid = _text(gesucht, "uid ")
    stroeme = _zahlen(gesucht, "stm#", _AUSGANG)
    if not uid or not stroeme:
        return None
    anschluesse = [(_zahlen(s, "term") or [0])[0] for s in stroeme]
    return Geraet(gesucht, uid, _text(gesucht, "lnam"), alle.index(gesucht),
                  ist_hoerer(anschluesse, _zahlen(gesucht, "ssrc", _AUSGANG), uid, bestaetigt))


def platz_von(uid: str) -> int | None:
    """Platz des Geräts in der Geräteliste, None, wenn es fehlt."""
    for platz, geraet in enumerate(_zahlen(_SYSTEM, "dev#")):
        if _text(geraet, "uid ") == uid:
            return platz
    return None


def _wache(uid: str, platz: int) -> int:
    eltern = os.getppid()
    beginn = time.monotonic()
    while os.getppid() == eltern:
        gefunden = platz_von(uid)
        # ffmpeg bekommt den Platz, nicht die UID: Verschiebt sich die Liste vor dem Öffnen,
        # landete der Ton auf einem anderen Gerät
        if gefunden is None or (time.monotonic() - beginn < WACHE_INDEX and gefunden != platz):
            return 1
        try:
            os.write(1, b".")
        except OSError:
            return 1
        time.sleep(WACHE_RUNDE)
    return 1


def main(argv: list[str]) -> int:
    if argv[:1] == ["--wache"] and len(argv) == 3 and argv[2].isdigit():
        return _wache(argv[1], int(argv[2]))
    if len(argv) > 1 or (argv and argv[0].startswith("-")):
        print("kopfhoerer.py: Aufruf [ORDNER] | --wache UID INDEX", file=sys.stderr)
        return 2
    geraet = ausgabe(bestaetigt=bestaetigte(argv[0]) if argv else ())
    if geraet is None:
        print("kopfhoerer.py: kein Ausgabegerät, oder die Abfrage geht hier nicht",
              file=sys.stderr)
        return 1
    print(json.dumps({"name": geraet.name, "uid": geraet.uid, "hoerer": geraet.hoerer,
                      "index": geraet.platz}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
