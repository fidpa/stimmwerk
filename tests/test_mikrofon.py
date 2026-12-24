"""
test_mikrofon.py - Erkennung eines belegten Mikrofons (werkzeuge/mikrofon.py) ohne Mikrofon

Die Abfrage an Core Audio ist austauschbar: Die Tests ersetzen geraet_laeuft und roh_prozesse
und prüfen Auswertung, Stufen und Ausgabe. Sie laufen auch unter Linux und überspringen sich
dort nicht; die echte Abfrage prüft ein Test, der je nach Plattform etwas anderes erwartet.

Usage:
    .venv/bin/python -m unittest tests.test_mikrofon -v
"""

import contextlib
import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "werkzeuge"))

import mikrofon  # noqa: E402
from mikrofon import Prozess  # noqa: E402

ARK = Prozess(5144, "com.rogueamoeba.arkaudiod", "arkaudiod")
MEMOS = Prozess(27998, "com.apple.VoiceMemos", "VoiceMemos")
CLAUDE = Prozess(8893, "com.anthropic.claude-code", "2.1.334")
SOX = Prozess(4242, "", "rec")


class Auswerten(unittest.TestCase):
    def test_vorgabe_und_eigene_pid_fallen_weg(self):
        roh = [ARK, MEMOS, Prozess(os.getpid(), "", "python3")]
        self.assertEqual(mikrofon.auswerten(roh, (), os.getpid()), [MEMOS])

    def test_ignorieren_nach_bundle_und_nach_name(self):
        roh = [MEMOS, CLAUDE, SOX]
        self.assertEqual(mikrofon.auswerten(roh, {"com.apple.VoiceMemos", "rec"}), [CLAUDE])

    def test_ignorieren_nur_genau(self):
        # Ein Teil der Bundle-ID nimmt nichts aus, sonst fiele mit „com.apple“ alles weg
        self.assertEqual(mikrofon.auswerten([MEMOS], {"com.apple", "Voice"}), [MEMOS])

    def test_corespeechd_zaehlt(self):
        # Das Diktat von macOS läuft über corespeechd (Messung 03.12.2026)
        diktat = Prozess(1234, "com.apple.CoreSpeech", "corespeechd")
        self.assertEqual(mikrofon.auswerten([diktat]), [diktat])


class Anzeigename(unittest.TestCase):
    def test_name(self):
        self.assertEqual(mikrofon.anzeigename(MEMOS), "VoiceMemos")

    def test_version_als_name_nimmt_bundle(self):
        self.assertEqual(mikrofon.anzeigename(CLAUDE), "claude-code")

    def test_ohne_bundle(self):
        self.assertEqual(mikrofon.anzeigename(SOX), "rec")
        self.assertEqual(mikrofon.anzeigename(Prozess(7, "", "")), "pid 7")


class Stufen(unittest.TestCase):
    def setUp(self):
        self.geraet = mock.patch.object(mikrofon, "geraet_laeuft")
        self.roh = mock.patch.object(mikrofon, "roh_prozesse")
        self.laeuft = self.geraet.start()
        self.prozesse = self.roh.start()
        self.addCleanup(self.geraet.stop)
        self.addCleanup(self.roh.stop)

    def test_ohne_geraet_frei_ohne_prozessabfrage(self):
        self.laeuft.return_value = False
        self.assertEqual(mikrofon.belegt(), [])
        self.prozesse.assert_not_called()

    def test_geraet_unbekannt(self):
        self.laeuft.return_value = None
        self.assertIsNone(mikrofon.belegt())
        self.prozesse.assert_not_called()

    def test_geraet_laeuft_nur_fuer_ignorierte(self):
        # Ein Headset läuft auch beim Abspielen; ohne aufnehmenden Prozess ist es frei
        self.laeuft.return_value = True
        self.prozesse.return_value = [ARK]
        self.assertEqual(mikrofon.belegt(), [])

    def test_geraet_laeuft_mit_aufnahme(self):
        self.laeuft.return_value = True
        self.prozesse.return_value = [ARK, MEMOS]
        self.assertEqual(mikrofon.belegt(), [MEMOS])

    def test_eigene_pid_als_vorgabe(self):
        self.laeuft.return_value = True
        self.prozesse.return_value = [Prozess(os.getpid(), "", "python3")]
        self.assertEqual(mikrofon.belegt(), [])

    def test_prozesse_unbekannt(self):
        self.laeuft.return_value = True
        self.prozesse.return_value = None
        self.assertIsNone(mikrofon.belegt())

    def test_hey_siri_ohne_geraet_frei(self):
        # corespeechd hält den Eingang bei „Hey Siri“ dauerhaft, ohne dass ein Gerät läuft
        self.laeuft.return_value = False
        self.prozesse.return_value = [Prozess(1234, "com.apple.CoreSpeech", "corespeechd")]
        self.assertEqual(mikrofon.belegt(), [])


class Ausgabe(unittest.TestCase):
    def lauf(self, argv, geraete, roh):
        aus = io.StringIO()
        with mock.patch.object(mikrofon, "geraete", return_value=geraete), \
                mock.patch.object(mikrofon, "roh_prozesse", return_value=roh), \
                contextlib.redirect_stdout(aus):
            code = mikrofon.main(argv)
        return code, aus.getvalue()

    def test_json_belegt(self):
        code, aus = self.lauf(["--json", "--ignorieren", "rec"], ["marcPods"], [ARK, MEMOS, SOX])
        self.assertEqual(code, 0)
        daten = json.loads(aus)
        self.assertTrue(daten["verfuegbar"])
        self.assertEqual(daten["geraete"], ["marcPods"])
        self.assertEqual([p["anzeige"] for p in daten["belegt"]], ["VoiceMemos"])
        self.assertEqual({p["name"]: p["ignoriert"] for p in daten["prozesse"]},
                         {"arkaudiod": True, "VoiceMemos": False, "rec": True})

    def test_json_ohne_geraet_frei(self):
        _, aus = self.lauf(["--json"], [], [MEMOS])
        self.assertEqual(json.loads(aus)["belegt"], [])

    def test_json_unbekannt_endet_mit_1(self):
        code, aus = self.lauf(["--json"], None, None)
        self.assertEqual(code, 1)
        daten = json.loads(aus)
        self.assertFalse(daten["verfuegbar"])
        self.assertIsNone(daten["belegt"])

    def test_text(self):
        _, aus = self.lauf([], ["Logi"], [CLAUDE])
        self.assertIn("Gerät: Logi", aus)
        self.assertIn("Ergebnis: belegt von claude-code", aus)

    def test_probe(self):
        for geraete_da, code in ((True, 0), (False, 1)):
            with mock.patch.object(mikrofon, "antwortet", return_value=geraete_da):
                self.assertEqual(mikrofon.main(["--probe"]), code)

    def test_probe_ohne_geraet_oder_mit_fehler_antwortet_nicht(self):
        for roh, erwartet in ((b"", False), (None, False), (b"\x01\x00\x00\x00", True)):
            with mock.patch.object(mikrofon, "_laden", return_value=(None, None, None)), \
                    mock.patch.object(mikrofon, "_roh", return_value=roh):
                self.assertIs(mikrofon.antwortet(), erwartet)
        with mock.patch.object(mikrofon, "_laden", return_value=None):
            self.assertFalse(mikrofon.antwortet())

    def test_falscher_aufruf(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as e:
            mikrofon.main(["--unbekannt"])
        self.assertEqual(e.exception.code, 2)


class Plattform(unittest.TestCase):
    def test_ausserhalb_von_macos_unbekannt(self):
        with mock.patch.object(mikrofon.sys, "platform", "linux"):
            self.assertFalse(mikrofon.verfuegbar())
            self.assertIsNone(mikrofon.geraete())
            self.assertIsNone(mikrofon.roh_prozesse())
            self.assertIsNone(mikrofon.belegt())

    def test_echte_abfrage(self):
        # Unter macOS fragt das Core Audio wirklich, anderswo muss es None sein; kein Skip,
        # damit der Test in der CI unter Linux läuft
        laeuft = mikrofon.geraet_laeuft()
        if sys.platform == "darwin":
            self.assertIsInstance(laeuft, bool)
            self.assertIsInstance(mikrofon.roh_prozesse(), list)
        else:
            self.assertIsNone(laeuft)

    def test_zahlen(self):
        self.assertEqual(mikrofon._zahlen(b"\x01\x00\x00\x00\x02\x00\x00\x00"), [1, 2])
        self.assertIsNone(mikrofon._zahlen(None))
        self.assertEqual(mikrofon._vier("glob"), 0x676C6F62)


if __name__ == "__main__":
    unittest.main()
