"""
test_kopfhoerer.py - ob ein Ausgabegerät als Kopfhörer gilt (werkzeuge/kopfhoerer.py), ohne Gerät

Ersetzt ist nur _roh, die eine Stelle, an der das Modul Core Audio fragt. Die Werte der Geräte
sind am 29.12.2026 auf einem Mac mini mit macOS 27.3 abgelesen (AirPods Pro, Kabel in der Buchse,
eingebauter Lautsprecher, Lautsprecher an USB, BlackHole), die UID der AirPods ist erfunden.

Usage:
    .venv/bin/python -m unittest tests.test_kopfhoerer -v
"""

import contextlib
import io
import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "werkzeuge"))

import kopfhoerer as k  # noqa: E402

AIRPODS = "00-00-00-00-00-01:output"
# Kennung: (Name, UID, Terminaltyp je Strom, Datenquelle oder None); Ströme leer: nur Eingang
GERAETE = {
    184: ("nubert xCore USB Audio ", "AppleUSBAudioEngine:nubert", ["spkr"], None),
    131: ("BlackHole 2ch", "BlackHole2ch_UID", ["spkr"], None),
    314: ("Externe Kopfhörer", "BuiltInHeadphoneOutputDevice", [0x302], "hdpn"),
    125: ("Mac mini-Lautsprecher", "BuiltInSpeakerDevice", [0x301], "ispk"),
    90: ("AirPods Pro", "00-00-00-00-00-01:input", [], None),
    226: ("AirPods Pro", AIRPODS, ["hdph"], None),
}


def zahl(wert) -> int:
    return k._vier(wert) if isinstance(wert, str) else wert


class CoreAudio:
    """Antwortet wie _roh aus GERAETE; Texte kommen über _text, das den Zeiger sonst auflöst."""

    def __init__(self, standard: int, geraete: dict | None = None):
        self.standard = standard
        self.geraete = dict(GERAETE if geraete is None else geraete)

    def roh(self, objekt, code, scope=k._GLOBAL):
        def packen(*zahlen):
            return struct.pack(f"<{len(zahlen)}I", *zahlen)
        if objekt == k._SYSTEM:
            return packen(*self.geraete) if code == "dev#" else packen(self.standard)
        if objekt >= 10_000:  # ein Strom: Gerät mal 10 000 plus Nummer
            return packen(zahl(self.geraete[objekt // 10_000][2][objekt % 10_000]))
        if objekt not in self.geraete:
            return None
        _, _, stroeme, quelle = self.geraete[objekt]
        if code == "stm#":
            return packen(*(objekt * 10_000 + i for i in range(len(stroeme))))
        return None if quelle is None else packen(zahl(quelle))

    def text(self, objekt, code):
        eintrag = self.geraete.get(objekt)
        return "" if eintrag is None else eintrag[0 if code == "lnam" else 1]


class MitGeraeten(unittest.TestCase):
    def _geraete(self, standard: int, geraete: dict | None = None) -> CoreAudio:
        ca = CoreAudio(standard, geraete)
        for name, ersatz in (("_roh", ca.roh), ("_text", ca.text)):
            patch = mock.patch.object(k, name, ersatz)
            patch.start()
            self.addCleanup(patch.stop)
        return ca


class Erkennen(MitGeraeten):
    def test_gemessene_geraete(self):
        ca = self._geraete(184)
        for kennung, erwartet in ((184, False), (131, False), (314, True), (125, False),
                                  (226, True)):
            with self.subTest(geraet=GERAETE[kennung][0]):
                ca.standard = kennung
                geraet = k.ausgabe()
                self.assertEqual((geraet.id, geraet.uid, geraet.hoerer),
                                 (kennung, GERAETE[kennung][1], erwartet))

    def test_platz_zaehlt_alle_geraete(self):
        # ffmpeg zählt auch die mit, die nur aufnehmen
        self._geraete(226)
        self.assertEqual((k.ausgabe().platz, k.platz_von(AIRPODS)), (5, 5))
        self.assertIsNone(k.platz_von("fort"))

    def test_sammelgeraet_mit_lautsprecher_ist_keiner(self):
        hoerer, lautsprecher = k._vier("hdph"), k._vier("spkr")
        self.assertTrue(k.ist_hoerer([hoerer, 0x402], [], "x", ()))
        self.assertTrue(k.ist_hoerer([0x302], [], "x", ()))
        self.assertFalse(k.ist_hoerer([hoerer, lautsprecher], [], "x", ()))
        self.assertFalse(k.ist_hoerer([], [], "x", ()))

    def test_ein_geraet_fuer_buchse_und_lautsprecher(self):
        # Ältere MacBooks: Nur die Datenquelle sagt, was gerade klingt
        self.assertTrue(k.ist_hoerer([k._vier("spkr")], [k._vier("hdpn")], "x", ()))
        self.assertFalse(k.ist_hoerer([k._vier("hdph")], [k._vier("ispk")], "x", ()))

    def test_bestaetigtes_geraet_gilt(self):
        self._geraete(184)
        self.assertFalse(k.ausgabe(bestaetigt={"andere"}).hoerer)
        self.assertTrue(k.ausgabe(bestaetigt={"AppleUSBAudioEngine:nubert"}).hoerer)


class Wahl(MitGeraeten):
    def test_nach_namen(self):
        self._geraete(184)
        self.assertEqual(k.ausgabe("blackhole 2CH").id, 131)
        self.assertEqual(k.ausgabe("Externe").id, 314)
        # Der Eingang gleichen Namens zählt nicht
        self.assertEqual(k.ausgabe("AirPods Pro").id, 226)

    def test_unbestimmbar(self):
        self._geraete(184)
        for wunsch in ("Gibt es nicht", "e", "4"):  # fehlt, mehrdeutig, Nummer von sounddevice
            with self.subTest(wunsch=wunsch):
                self.assertIsNone(k.ausgabe(wunsch))

    def test_standardgeraet_eben_verschwunden(self):
        self._geraete(999)
        self.assertIsNone(k.ausgabe())
        self._geraete(0, {})
        self.assertIsNone(k.ausgabe())


class Bestaetigt(unittest.TestCase):
    def test_datei(self):
        with tempfile.TemporaryDirectory() as ordner:
            self.assertEqual(k.bestaetigte(ordner), frozenset())
            (Path(ordner) / k.GERAETE).write_text("eins\n\n zwei \n", encoding="utf-8")
            self.assertEqual(k.bestaetigte(ordner), {"eins", "zwei"})


class Aufruf(MitGeraeten):
    def _main(self, *argumente: str) -> tuple[int, str]:
        aus = io.StringIO()
        with contextlib.redirect_stdout(aus), contextlib.redirect_stderr(io.StringIO()):
            return k.main(list(argumente)), aus.getvalue()

    def test_json(self):
        self._geraete(226)
        rc, aus = self._main()
        self.assertEqual((rc, json.loads(aus)), (0, {"name": "AirPods Pro", "uid": AIRPODS,
                                                     "hoerer": True, "index": 5}))
        with tempfile.TemporaryDirectory() as ordner:
            (Path(ordner) / k.GERAETE).write_text("BlackHole2ch_UID\n", encoding="utf-8")
            self._geraete(131)
            self.assertFalse(json.loads(self._main()[1])["hoerer"])
            self.assertTrue(json.loads(self._main(ordner)[1])["hoerer"])

    def test_ohne_geraet_und_falscher_aufruf(self):
        self._geraete(0, {})
        self.assertEqual(self._main(), (1, ""))
        for argumente in (("--foo",), ("a", "b"), ("--wache", "uid"), ("--wache", "uid", "x")):
            with self.subTest(argumente=argumente):
                self.assertEqual(self._main(*argumente), (2, ""))

    def _wache(self, ablauf: list, platz: int = 5) -> tuple[int, int]:
        """Exit-Code und Zahl der Punkte, wenn platz_von nacheinander ablauf liefert."""
        punkte = []
        with mock.patch.object(k, "platz_von", side_effect=ablauf), \
                mock.patch.object(k, "WACHE_RUNDE", 0), \
                mock.patch.object(k.os, "write", lambda _, b: punkte.append(b)):
            return k.main(["--wache", AIRPODS, str(platz)]), len(punkte)

    def test_wache_endet_mit_dem_geraet(self):
        self.assertEqual(self._wache([5, 5, 5, None]), (1, 3))
        self.assertEqual(self._wache([None]), (1, 0))

    def test_wache_sieht_die_verschobene_liste_nur_am_anfang(self):
        # Bis ffmpeg das Gerät geöffnet hat, träfe derselbe Platz ein anderes
        self.assertEqual(self._wache([5, 4]), (1, 1))
        with mock.patch.object(k, "WACHE_INDEX", 0):
            self.assertEqual(self._wache([5, 4, 4, None]), (1, 3))

    def test_wache_endet_ohne_leser(self):
        with mock.patch.object(k, "platz_von", return_value=5), \
                mock.patch.object(k.os, "write", side_effect=BrokenPipeError):
            self.assertEqual(k.main(["--wache", AIRPODS, "5"]), 1)


class Portabel(unittest.TestCase):
    def test_laeuft_als_text_ohne_dieses_repo(self):
        # So kommt es über ssh auf ein Gerät ohne Klon
        text = (REPO / "werkzeuge" / "kopfhoerer.py").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as ordner:
            lauf = subprocess.run([sys.executable, "-I", "-c", text, "--foo"], cwd=ordner,
                                  capture_output=True, timeout=30, check=False,
                                  env={"PATH": os.environ["PATH"]})
        self.assertEqual((lauf.returncode, lauf.stdout), (2, b""), lauf.stderr)

    def test_ausserhalb_von_macos_unbekannt(self):
        with mock.patch.object(k.sys, "platform", "linux"):
            self.assertIsNone(k.ausgabe())
            self.assertIsNone(k.platz_von("x"))


if __name__ == "__main__":
    unittest.main()
