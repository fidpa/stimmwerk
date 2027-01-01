"""
test_bundle_pruefen.py - app/bundle_pruefen.py: Aktionen für Kurzbefehle und Dienst im Bundle

Der Ordner des Tests heißt mit Absicht nicht *.app, sonst trüge LaunchServices ihn als App ein.
Läuft überall, auch ohne Mac.

Aufruf: .venv/bin/python -m unittest tests.test_bundle_pruefen
"""

import json
import plistlib
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

# Aus extract.actionsdata eines Baus vom 30.12.2026 (Xcode 27.3), auf die gelesenen Felder gekürzt;
# prozent aus einem vom 31.12.2026
AUFGEZEICHNET = {
    "actions": {
        "LautstaerkeSetzen": {"identifier": "LautstaerkeSetzen",
                              "parameters": [{"name": "prozent", "typeSpecificMetadata": [
                                  "LNValueTypeMetadataKeyNumberControlStyle",
                                  {"int": {"wrapper": 1}},
                                  "LNValueTypeSpecificMetadataKeyDefaultValue",
                                  {"double": {"wrapper": 50}}]}]},
        "PauseSchalten": {"identifier": "PauseSchalten", "parameters": [{"name": "wahl"}]},
        "SprechenStoppen": {"identifier": "SprechenStoppen", "parameters": []},
        "StummSchalten": {"identifier": "StummSchalten",
                          "parameters": [{"name": "wahl"}, {"name": "dauer", "typeSpecificMetadata": [
                              "LNValueTypeSpecificMetadataKeyDefaultValue",
                              {"double": {"wrapper": 120}},
                              "LNValueTypeMetadataKeyMeasurementDefaultUnitSymbol",
                              {"string": {"wrapper": "min"}}]}]},
        "TextSprechen": {"identifier": "TextSprechen",
                         "parameters": [{"name": "text"}, {"name": "warten"}]},
    },
    "enums": [
        {"identifier": "PauseWahl", "cases": [{"identifier": "pause"}, {"identifier": "weiter"},
                                              {"identifier": "umschalten"}]},
        {"identifier": "StummWahl", "cases": [{"identifier": "stumm"}, {"identifier": "laut"}]},
    ],
    "version": 1,
}


class AktionenImBundle(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(REPO / "app"))
        self.addCleanup(sys.path.remove, str(REPO / "app"))
        import bundle_pruefen
        self.b = bundle_pruefen
        ordner = tempfile.TemporaryDirectory(prefix="bundle")
        self.addCleanup(ordner.cleanup)
        self.bundle = Path(ordner.name)
        self.datei = self.bundle / self.b.METADATEN
        self.daten = json.loads(json.dumps(AUFGEZEICHNET))

    def _befunde(self) -> list:
        self.datei.parent.mkdir(parents=True, exist_ok=True)
        self.datei.write_text(json.dumps(self.daten), encoding="utf-8")
        return self.b.aktionen_pruefen(self.bundle)

    def test_vollstaendig(self):
        self.assertEqual(self._befunde(), [])

    def test_fehlende_metadaten_scheitern_auch_in_der_ganzen_pruefung(self):
        aktionen, dienst = self.b.pruefen(self.bundle, "15.0")
        self.assertIn("Aktionen nicht lesbar", aktionen)
        self.assertIn("Info.plist nicht lesbar", dienst)

    def test_leere_metadaten(self):
        self.daten.update(actions={}, enums=[])
        self.assertEqual(len(self._befunde()), 7)

    def test_jede_abweichung_ist_ein_befund(self):
        aktionen, auswahlen = self.daten["actions"], self.daten["enums"]
        faelle = {
            "TextSprechen": lambda: aktionen.pop("TextSprechen"),
            "Neu": lambda: aktionen.update(Neu={"parameters": []}),
            "dauer": lambda: aktionen["StummSchalten"]["parameters"][1].update(name="frist"),
            "umschalten": lambda: auswahlen[0]["cases"].pop(),
            "StummWahl": lambda: auswahlen[1].update(identifier="Schalter"),
        }
        for name, aendern in faelle.items():
            with self.subTest(name=name):
                self.daten = json.loads(json.dumps(AUFGEZEICHNET))
                aktionen, auswahlen = self.daten["actions"], self.daten["enums"]
                aendern()
                self.assertIn(name, " ".join(self._befunde()))

    def test_fester_bereich_an_der_lautstaerke(self):
        # So standen die Grenzen in v0.66.0
        for grenze in ("Lower", "Upper"):
            with self.subTest(grenze=grenze):
                self.daten = json.loads(json.dumps(AUFGEZEICHNET))
                [prozent] = self.daten["actions"]["LautstaerkeSetzen"]["parameters"]
                prozent["typeSpecificMetadata"] += [
                    f"LNValueTypeMetadataKeyNumber{grenze}Bound", {"double": {"wrapper": 0}}]
                [befund] = self._befunde()
                self.assertIn("prozent hat einen festen Bereich", befund)

    def test_regler_an_der_lautstaerke(self):
        [prozent] = self.daten["actions"]["LautstaerkeSetzen"]["parameters"]
        prozent["typeSpecificMetadata"][1] = {"int": {"wrapper": 2}}
        [befund] = self._befunde()
        self.assertIn("kein Zahlenfeld", befund)

    def test_ohne_metadaten_ist_kein_bereich_nicht_belegt(self):
        for metadaten in (None, [], {}, ["anders", {}],
                          ["LNValueTypeMetadataKeyNumberControlStyle"]):
            with self.subTest(metadaten=metadaten):
                self.daten = json.loads(json.dumps(AUFGEZEICHNET))
                [prozent] = self.daten["actions"]["LautstaerkeSetzen"]["parameters"]
                if metadaten is None:
                    del prozent["typeSpecificMetadata"]
                else:
                    prozent["typeSpecificMetadata"] = metadaten
                [befund] = self._befunde()
                self.assertIn("unbekannter Form", befund)

    def test_vorgabe_der_dauer_nicht_in_minuten(self):
        # So stand sie in v0.66.1: 2 Stunden, in Kurzbefehle wurden daraus 2 Minuten
        dauer = self.daten["actions"]["StummSchalten"]["parameters"][1]
        dauer["typeSpecificMetadata"][1] = {"double": {"wrapper": 2}}
        dauer["typeSpecificMetadata"][3] = {"string": {"wrapper": "hr"}}
        [befund] = self._befunde()
        self.assertIn("dauer hat ihre Vorgabe nicht in Minuten", befund)

    def test_ohne_metadaten_ist_die_einheit_nicht_belegt(self):
        for metadaten in (None, [], {}, ["LNValueTypeMetadataKeyMeasurementDefaultUnitSymbol"]):
            with self.subTest(metadaten=metadaten):
                self.daten = json.loads(json.dumps(AUFGEZEICHNET))
                dauer = self.daten["actions"]["StummSchalten"]["parameters"][1]
                if metadaten is None:
                    del dauer["typeSpecificMetadata"]
                else:
                    dauer["typeSpecificMetadata"] = metadaten
                [befund] = self._befunde()
                self.assertIn("unbekannter Form", befund)

    def test_unbekannte_form(self):
        self.datei.parent.mkdir(parents=True)
        for inhalt in ("", "[]", '{"actions": []}', '{"actions": {}}'):
            with self.subTest(inhalt=inhalt):
                self.datei.write_text(inhalt, encoding="utf-8")
                [befund] = self.b.aktionen_pruefen(self.bundle)
                self.assertIn("unbekannter Form", befund)


class DienstImBundle(unittest.TestCase):
    """app/Info.plist, wie bauen.sh sie einsetzt, gegen dienst_pruefen."""

    def setUp(self):
        sys.path.insert(0, str(REPO / "app"))
        self.addCleanup(sys.path.remove, str(REPO / "app"))
        import bundle_pruefen
        self.b = bundle_pruefen
        ordner = tempfile.TemporaryDirectory(prefix="bundle")
        self.addCleanup(ordner.cleanup)
        self.bundle = Path(ordner.name)
        self.datei = self.bundle / "Contents" / "Info.plist"
        self.datei.parent.mkdir()
        self.text = (REPO / "app" / "Info.plist").read_text(encoding="utf-8").replace(
            "@NAME@", "Probe")

    def _befunde(self, plist: dict) -> list:
        self.datei.write_bytes(plistlib.dumps(plist))
        return self.b.dienst_pruefen(self.bundle)

    def test_die_info_plist_des_repos(self):
        self.assertEqual(self._befunde(plistlib.loads(self.text.encode())), [])

    def test_jede_abweichung_ist_ein_befund(self):
        for feld, wert in (("NSRequiredContext", None), ("NSMessage", "vorlesn"),
                           ("NSPortName", "Stimmwerk"), ("NSSendTypes", ["NSStringPboardType"]),
                           ("NSMenuItem", {"default": "Vorlesen"})):
            with self.subTest(feld=feld):
                plist = plistlib.loads(self.text.encode())
                if wert is None:
                    del plist["NSServices"][0][feld]
                else:
                    plist["NSServices"][0][feld] = wert
                [befund] = self._befunde(plist)
                self.assertIn(feld, befund)

    def test_ohne_dienst_oder_unlesbar(self):
        plist = plistlib.loads(self.text.encode())
        for dienste in ([], plist["NSServices"] * 2):
            with self.subTest(anzahl=len(dienste)):
                self.assertEqual(len(self._befunde({**plist, "NSServices": dienste})), 1)
        del plist["NSServices"]
        self.assertEqual(len(self._befunde(plist)), 1)
        for inhalt in (b"", b"<plist><dict>", b"kein plist"):
            with self.subTest(inhalt=inhalt):
                self.datei.write_bytes(inhalt)
                self.assertEqual(len(self.b.dienst_pruefen(self.bundle)), 1)


if __name__ == "__main__":
    unittest.main()
