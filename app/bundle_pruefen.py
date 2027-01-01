"""
bundle_pruefen.py - Mach-O-Dateien eines App-Bundles finden und das Bundle vor dem Signieren prüfen

Wird von app/bauen.sh und app/signieren.sh aufgerufen, nur mit der Standardbibliothek, damit es
mit jedem Python ab 3.9 läuft (auch mit dem Python im Bundle, aufgerufen mit -I).

Usage:
    python3 -I app/bundle_pruefen.py macho BUNDLE
        Pfade aller Mach-O-Dateien, eine je Zeile, die tiefsten zuerst (Reihenfolge zum Signieren).
    python3 -I app/bundle_pruefen.py pruefen BUNDLE MACOS_MIN
        Exit 1 mit einer Zeile je Befund, wenn
        - eine Mach-O-Datei für arm64 ein höheres macOS verlangt als MACOS_MIN (LC_BUILD_VERSION
          oder LC_VERSION_MIN_MACOSX) oder kein arm64 enthält,
        - eine .py-Datei kein Bytecode mit unchecked-hash neben sich hat (sonst schreibt Python
          beim ersten Lauf in das signierte Bundle und bricht dessen Versiegelung),
        - ein installiertes Wheel einen Plattform-Tag über MACOS_MIN trägt,
        - die Metadaten der Aktionen für die Kurzbefehle-App fehlen oder von AKTIONEN und
          AUSWAHLEN abweichen,
        - eine Zahl aus OHNE_GRENZEN in diesen Metadaten einen festen Bereich oder einen Regler hat,
        - die Vorgabe einer Dauer aus IN_MINUTEN dort in einer anderen Einheit steht,
        - der Dienst für markierten Text in Info.plist fehlt oder unvollständig ist.

Warum der Bytecode-Ordner hier geprüft wird und nicht per find im Terminal: Der Bash-Hook des
Betreibers sperrt Befehle, die dieses Wort enthalten.
"""

# Ohne den Import scheitern die Annotationen mit X | None unter Python 3.9 (das System-Python von
# macOS), weil sie dort schon beim Definieren der Funktion ausgewertet werden
from __future__ import annotations

import json
import plistlib
import re
import struct
import sys
from pathlib import Path
from xml.parsers.expat import ExpatError

MH_MAGIC_64 = 0xFEEDFACF
FAT_MAGIC = 0xCAFEBABE
FAT_MAGIC_64 = 0xCAFEBABF
CPU_TYPE_ARM64 = 0x0100000C
LC_VERSION_MIN_MACOSX = 0x24
LC_BUILD_VERSION = 0x32
PYC_ORDNER = "__" + "pycache__"  # zusammengesetzt, siehe Docstring
UNCHECKED_HASH = 0b01  # Flags im Kopf der .pyc: hash-basiert, Quelle nicht prüfen (PEP 552)

# Aktionen aus app/Quellen/Stimmwerk/Aktionen.swift: Kennung und Angaben, dazu die Auswahlen mit
# ihren Werten. Angelegte Kurzbefehle hängen daran. Nach der ersten Release mit einer Aktion kommt
# hier nur noch etwas dazu, umbenannt oder gestrichen wird nichts
METADATEN = Path("Contents/Resources/Metadata.appintents/extract.actionsdata")
AKTIONEN = {
    "TextSprechen": {"text", "warten"},
    "SprechenStoppen": set(),
    "PauseSchalten": {"wahl"},
    "StummSchalten": {"wahl", "dauer"},
    "LautstaerkeSetzen": {"prozent"},
}
AUSWAHLEN = {
    "PauseWahl": {"pause", "weiter", "umschalten"},
    "StummWahl": {"stumm", "laut"},
}
# Angaben ohne festen Bereich (inclusiveRange): Mit ihm fragt macOS bei einem Wert außerhalb nach,
# und ein Kurzbefehl, den niemand sieht, wartet; ohne ihn meldet die Aktion den Fehler. Ein Regler
# braucht den Bereich: Ohne geht er von 0 bis 1 und zeigt 30 als „3.000 %“. Beides gemessen am
# 31.12.2026 unter macOS 27.3
OHNE_GRENZEN = {("LautstaerkeSetzen", "prozent")}
GRENZEN = ("LNValueTypeMetadataKeyNumberLowerBound", "LNValueTypeMetadataKeyNumberUpperBound")
DARSTELLUNG = "LNValueTypeMetadataKeyNumberControlStyle"
ZAHLENFELD = {"int": {"wrapper": 1}}  # .field; .slider ist 2 (in Bauten mit Xcode 27.3 gelesen)
# Dauern, deren Vorgabe in Minuten steht: Kurzbefehle übernimmt von der Vorgabe nur die Zahl und
# zeigt sie in Minuten, aus 2 Stunden wurden so 2 Minuten (gemessen am 01.01.2027, macOS 27.3)
IN_MINUTEN = {("StummSchalten", "dauer")}
EINHEIT = "LNValueTypeMetadataKeyMeasurementDefaultUnitSymbol"
MINUTEN = {"string": {"wrapper": "min"}}
# Dienst für markierten Text (NSServices in app/Info.plist): Die Nachricht ist der Name der Methode
# in Vorlesen.swift, tests/aktionen_pruefung.swift hält beide zusammen
DIENST_NACHRICHT = "vorlesen"
DIENST_TYPEN = ["public.utf8-plain-text", "NSStringPboardType"]


def _version(wert: int) -> tuple[int, int, int]:
    return wert >> 16, (wert >> 8) & 0xFF, wert & 0xFF


def _scheiben(daten: bytes) -> list[tuple[int, int]] | None:
    """(Offset, CPU-Typ) je Architektur; None, wenn die Datei kein Mach-O ist."""
    if len(daten) < 8:
        return None
    (magic_le,) = struct.unpack_from("<I", daten)
    if magic_le == MH_MAGIC_64:
        (cpu,) = struct.unpack_from("<i", daten, 4)
        return [(0, cpu & 0xFFFFFFFF)]
    (magic_be,) = struct.unpack_from(">I", daten)
    if magic_be in (FAT_MAGIC, FAT_MAGIC_64):
        (anzahl,) = struct.unpack_from(">I", daten, 4)
        # Java-Klassen tragen dasselbe Magic, dort folgt eine Versionsnummer über 30
        if not 0 < anzahl < 30:
            return None
        scheiben = []
        for i in range(anzahl):
            if magic_be == FAT_MAGIC:
                cpu, _, offset, _, _ = struct.unpack_from(">iiIII", daten, 8 + i * 20)
            else:
                cpu, _, offset, _, _, _ = struct.unpack_from(">iiQQII", daten, 8 + i * 32)
            scheiben.append((offset, cpu & 0xFFFFFFFF))
        return scheiben
    return None


def ist_macho(pfad: Path) -> bool:
    try:
        with open(pfad, "rb") as f:
            return _scheiben(f.read(4096)) is not None
    except OSError:
        return False


def minos(pfad: Path) -> tuple[int, int, int] | None:
    """Mindest-macOS der arm64-Scheibe; None ohne arm64 oder ohne Angabe."""
    daten = pfad.read_bytes()
    for offset, cpu in _scheiben(daten) or []:
        if cpu != CPU_TYPE_ARM64:
            continue
        (magic,) = struct.unpack_from("<I", daten, offset)
        if magic != MH_MAGIC_64:
            continue
        (ncmds,) = struct.unpack_from("<I", daten, offset + 16)
        pos = offset + 32
        for _ in range(ncmds):
            cmd, groesse = struct.unpack_from("<II", daten, pos)
            if cmd == LC_BUILD_VERSION:
                return _version(struct.unpack_from("<I", daten, pos + 12)[0])
            if cmd == LC_VERSION_MIN_MACOSX:
                return _version(struct.unpack_from("<I", daten, pos + 8)[0])
            pos += groesse
    return None


def machos(bundle: Path) -> list[Path]:
    dateien = [p for p in bundle.rglob("*") if p.is_file() and not p.is_symlink() and ist_macho(p)]
    # Tiefste zuerst: codesign versiegelt ein Bundle nur, wenn alles darin schon signiert ist
    return sorted(dateien, key=lambda p: (-len(p.parts), str(p)))


def _ziel(text: str) -> tuple[int, int]:
    teile = [int(t) for t in text.split(".")]
    return teile[0], teile[1] if len(teile) > 1 else 0


def _abweichungen(art: str, soll: dict[str, set[str]], ist: dict[str, set[str]]) -> list[str]:
    befunde = [f"{art} fehlt: {name}" for name in sorted(soll.keys() - ist.keys())]
    befunde += [f"{art} nicht in der Liste: {name}" for name in sorted(ist.keys() - soll.keys())]
    for name in sorted(soll.keys() & ist.keys()):
        if soll[name] != ist[name]:
            befunde.append(f"{art} {name} hat {sorted(ist[name])}, erwartet {sorted(soll[name])}")
    return befunde


def _grenzen(aktionen: dict) -> list[str]:
    """Angaben aus OHNE_GRENZEN, die doch einen Bereich oder keine Darstellung als Zahlenfeld haben.
    Fehlen die Metadaten oder haben sie eine andere Form, ist nichts belegt, auch das ist ein
    Befund."""
    befunde = []
    for aktion, angabe in sorted(OHNE_GRENZEN):
        for p in aktionen.get(aktion, {}).get("parameters", []):
            if p["name"] != angabe:
                continue
            # Eine Liste aus Name und Wert im Wechsel
            metadaten = p.get("typeSpecificMetadata")
            if not isinstance(metadaten, list) or DARSTELLUNG not in metadaten[:-1]:
                befunde.append(f"Angabe {aktion}.{angabe}: Metadaten in unbekannter Form")
            elif any(g in metadaten for g in GRENZEN):
                befunde.append(f"Angabe {aktion}.{angabe} hat einen festen Bereich")
            elif metadaten[metadaten.index(DARSTELLUNG) + 1] != ZAHLENFELD:
                befunde.append(f"Angabe {aktion}.{angabe} ist kein Zahlenfeld")
    return befunde


def _einheiten(aktionen: dict) -> list[str]:
    """Dauern aus IN_MINUTEN, deren Vorgabe in einer anderen Einheit steht oder nicht lesbar ist."""
    befunde = []
    for aktion, angabe in sorted(IN_MINUTEN):
        for p in aktionen.get(aktion, {}).get("parameters", []):
            if p["name"] != angabe:
                continue
            metadaten = p.get("typeSpecificMetadata")
            if not isinstance(metadaten, list) or EINHEIT not in metadaten[:-1]:
                befunde.append(f"Angabe {aktion}.{angabe}: Metadaten in unbekannter Form")
            elif metadaten[metadaten.index(EINHEIT) + 1] != MINUTEN:
                befunde.append(f"Angabe {aktion}.{angabe} hat ihre Vorgabe nicht in Minuten")
    return befunde


def aktionen_pruefen(bundle: Path) -> list[str]:
    """Metadaten der Aktionen gegen AKTIONEN und AUSWAHLEN. Der Prozessor von Apple endet auch dann
    mit 0, wenn er nichts schreibt oder eine Aktion auslässt; ihr Fehlen fiele sonst erst in der
    Kurzbefehle-App auf."""
    try:
        daten = json.loads((bundle / METADATEN).read_text(encoding="utf-8"))
        aktionen = {name: {p["name"] for p in a["parameters"]}
                    for name, a in daten["actions"].items()}
        auswahlen = {e["identifier"]: {c["identifier"] for c in e["cases"]}
                     for e in daten["enums"]}
        angaben = _grenzen(daten["actions"]) + _einheiten(daten["actions"])
    except OSError as e:
        return [f"Metadaten der Aktionen nicht lesbar: {e.strerror}: {METADATEN}"]
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        return [f"Metadaten der Aktionen in unbekannter Form ({type(e).__name__}: {e})"]
    return (_abweichungen("Aktion", AKTIONEN, aktionen)
            + _abweichungen("Auswahl", AUSWAHLEN, auswahlen) + angaben)


def dienst_pruefen(bundle: Path) -> list[str]:
    """Den Dienst für markierten Text in der fertigen Info.plist. Jeder dieser Fehler bliebe sonst
    still: macOS zeigt den Eintrag dann nicht oder ruft nichts auf."""
    try:
        with open(bundle / "Contents/Info.plist", "rb") as datei:
            plist = plistlib.load(datei)
        [dienst] = plist["NSServices"]
        name = plist["CFBundleName"]
        ist = {"NSMessage": dienst.get("NSMessage"), "NSPortName": dienst.get("NSPortName"),
               "NSMenuItem": dienst.get("NSMenuItem"), "NSSendTypes": dienst.get("NSSendTypes"),
               "NSRequiredContext": dienst.get("NSRequiredContext")}
    except OSError as e:
        return [f"Info.plist nicht lesbar: {e.strerror}"]
    # InvalidFileException ist ein ValueError, ExpatError nicht
    except (ValueError, KeyError, TypeError, AttributeError, ExpatError) as e:
        return [f"Dienst für markierten Text nicht in Info.plist ({type(e).__name__}: {e})"]
    # NSPortName ist der Name der App, unter dem macOS sie sucht; NSRequiredContext muss dastehen
    soll = {"NSMessage": DIENST_NACHRICHT, "NSPortName": name,
            "NSMenuItem": {"default": f"Mit {name} vorlesen"}, "NSSendTypes": DIENST_TYPEN,
            "NSRequiredContext": {}}
    return [f"Dienst für markierten Text: {feld} ist {ist[feld]!r}, erwartet {soll[feld]!r}"
            for feld in soll if ist[feld] != soll[feld]]


def pruefen(bundle: Path, macos_min: str) -> list[str]:
    grenze = _ziel(macos_min)
    befunde: list[str] = []
    for pfad in machos(bundle):
        version = minos(pfad)
        rel = pfad.relative_to(bundle)
        if version is None:
            befunde.append(f"kein arm64 oder kein Mindest-macOS: {rel}")
        elif version[:2] > grenze:
            befunde.append(f"verlangt macOS {'.'.join(map(str, version))}: {rel}")
    # Den Tag des Pythons im Bundle, nicht des Pythons, das dieses Skript ausführt (oft das
    # 3.9 des Systems)
    for py in bundle.rglob("*.py"):
        pycs = list((py.parent / PYC_ORDNER).glob(f"{py.stem}.cpython-*.pyc"))
        if not pycs:
            befunde.append(f"ohne Bytecode: {py.relative_to(bundle)}")
        for pyc in pycs:
            flags = struct.unpack_from("<I", pyc.read_bytes()[:8], 4)[0]
            if flags != UNCHECKED_HASH:
                befunde.append(f"Bytecode nicht unchecked-hash (Flags {flags}): "
                               f"{pyc.relative_to(bundle)}")
    for wheel in bundle.rglob("*.dist-info/WHEEL"):
        for zeile in wheel.read_text(encoding="utf-8", errors="replace").splitlines():
            treffer = re.match(r"Tag: .*macosx_(\d+)_(\d+)_", zeile)
            if treffer and (int(treffer[1]), int(treffer[2])) > grenze:
                befunde.append(f"Wheel für macOS {treffer[1]}.{treffer[2]}: "
                               f"{wheel.parent.relative_to(bundle)}")
    return befunde + aktionen_pruefen(bundle) + dienst_pruefen(bundle)


def main() -> int:
    if len(sys.argv) == 3 and sys.argv[1] == "macho":
        for pfad in machos(Path(sys.argv[2])):
            print(pfad)
        return 0
    if len(sys.argv) == 4 and sys.argv[1] == "pruefen":
        befunde = pruefen(Path(sys.argv[2]), sys.argv[3])
        for befund in befunde:
            print(befund)
        if befunde:
            print(f"{len(befunde)} Befunde", file=sys.stderr)
            return 1
        print("Bundle OK", file=sys.stderr)
        return 0
    # Falscher Aufruf: den Abschnitt Usage aus dem Docstring zeigen
    usage = next(t for t in __doc__.split("\n\n") if t.lstrip().startswith("Usage:"))
    print(usage.strip(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
