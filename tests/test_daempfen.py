"""
test_daempfen.py - Wache für das Dämpfen anderer Tonquellen (werkzeuge/daempfen.py)

Sperrprobe, Zustandsdatei, Kinderliste und Uhr sind austauschbar: Die Tests prüfen Entprellen,
Nachlauf, Ausnahmen und Zeilen ohne macOS. Die echte Probe mit F_GETLK gegen eine flock-Sperre
gibt es nur unter macOS; der Test dazu erwartet je nach Plattform etwas anderes und überspringt
sich nicht. Dazu kommt ein Kopplungstest gegen sprechdienst.py (Wort und Feld, die die Wache
liest).

Usage:
    .venv/bin/python -m unittest tests.test_daempfen -v
"""

import fcntl
import io
import json
import os
import plistlib
import re
import shutil
import string
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "werkzeuge"))

import daempfen  # noqa: E402

LIVE_AKTIVITAETEN_AUS = daempfen.live_aktivitaeten_aus
_live_vorgabe = mock.patch.object(daempfen, "live_aktivitaeten_aus", lambda: False)


def setUpModule():
    """Der Schalter für Live-Aktivitäten gilt in allen Tests als an, wie ab Werk, unabhängig vom
    Mac, auf dem sie laufen; weg_an schaltet ihn je Test aus."""
    _live_vorgabe.start()


def tearDownModule():
    _live_vorgabe.stop()


class Uhr:
    def __init__(self, t: float = 1000.0):
        self.t = t

    def __call__(self):
        return self.t


def weg_an(test: unittest.TestCase) -> None:
    """Dämpfen über SoundSource für diesen Test einschalten: SOUNDSOURCE_DAEMPFT an und
    Live-Aktivitäten für Kurzbefehle aus."""
    for schalter in (mock.patch.object(daempfen, "SOUNDSOURCE_DAEMPFT", True),
                     mock.patch.object(daempfen, "live_aktivitaeten_aus", lambda: True)):
        schalter.start()
        test.addCleanup(schalter.stop)


class WegProtokoll:
    """Weg über SoundSource für die Tests der Wache: schreibt die Wünsche mit."""

    def __init__(self):
        self.wuensche = []
        self.zeilen = []

    def wollen(self, zustand, pids, anteil, soundsource):
        wunsch = (zustand, tuple(pids), anteil, soundsource)
        if not self.wuensche or self.wuensche[-1] != wunsch:
            self.wuensche.append(wunsch)

    def abholen(self):
        zeilen, self.zeilen = self.zeilen, []
        return zeilen


LESEN, SETZEN = "KENNUNG-LESEN", "KENNUNG-SETZEN"


class SoundSourceAttrappe:
    """Steht für `shortcuts` samt SoundSource: aktive Quellen mit Lautstärke, list, run, sign und
    open. Wie gemessen meldet „setzen“ rc 1, wirkt aber; ein Lesen lässt sich verlieren (rc None,
    keine Datei), ein Setzen wirkungslos machen. Startet nie ein echtes Programm."""

    def __init__(self, quellen=None, da=True):
        self.quellen = dict(quellen or {})
        # Kurzbefehle führt Namen in NFD; die Wache vergleicht NFC
        self.liste = ({unicodedata.normalize("NFD", daempfen.KURZBEFEHL_LESEN): LESEN,
                       daempfen.KURZBEFEHL_SETZEN: SETZEN} if da else {})
        self.aufrufe = []
        self.verlieren = 0
        self.setzen_wirkt = True
        self.beim_setzen = None
        self.import_bei_open = True
        self.signieren_geht = True

    def laeufe(self, kennung=None):
        return [a for a in self.aufrufe if a[:2] == ["shortcuts", "run"]
                and (kennung is None or a[2] == kennung)]

    def __call__(self, argv, eingabe, frist):
        self.aufrufe.append(list(argv))
        if argv[:2] == ["shortcuts", "list"]:
            return 0, "".join(f"Anderes ({n})\n{n} ({k})\n" for n, k in self.liste.items())
        if argv[:2] == ["shortcuts", "run"]:
            ziel = Path(argv[argv.index("-o") + 1])
            if argv[2] == LESEN:
                if self.verlieren:
                    self.verlieren -= 1
                    return None, ""
                ziel.write_text(daempfen.KOPFZEILE + "\n" + "".join(
                    f"{n}\t{v}\n" for n, v in self.quellen.items()), encoding="utf-8")
                return 0, ""
            if argv[2] == SETZEN:
                if self.beim_setzen:
                    self.beim_setzen()
                werte = json.loads(eingabe)
                if any("." in n for n in werte):
                    return 1, ""  # wie gemessen: ein Punkt im Schlüssel bricht ab
                for name, wert in werte.items():
                    name = name.replace(daempfen.PUNKT, ".")
                    if name in self.quellen and self.setzen_wirkt:
                        self.quellen[name] = wert
                return 1, ""
            return None, ""
        if argv[:2] == ["shortcuts", "sign"]:
            if self.signieren_geht:
                Path(argv[argv.index("--output") + 1]).write_bytes(b"AEA1 signiert")
                return 0, ""
            return 1, ""
        if argv[:1] == ["open"]:
            name = Path(argv[1]).name[:-len(".shortcut")]
            if self.import_bei_open:
                self.liste[name] = "KENNUNG-" + name.upper()
                if name == daempfen.KURZBEFEHL_LESEN:
                    self.liste[name] = LESEN
                elif name == daempfen.KURZBEFEHL_SETZEN:
                    self.liste[name] = SETZEN
            return 0, ""
        raise AssertionError(f"unerwarteter Aufruf {argv}")


class Wache(unittest.TestCase):
    def test_still_in_jeder_pause_des_dienstes(self):
        self.halter = (True, f"{daempfen.SPERRE_HALTER} 1999999 500 {daempfen.SPIELT}")
        self.assertTrue(self.wache.klingt()[0])
        for feld in ("pause", "mikrofon_belegt"):
            self.zustand = {"pid": 500, feld: {}}
            self.assertFalse(self.wache.klingt()[0], feld)

    def setUp(self):
        weg_an(self)
        self.tmp = Path(tempfile.mkdtemp(prefix="daempfen"))
        self.addCleanup(shutil.rmtree, self.tmp)
        (self.tmp / daempfen.SCHALTER).touch()
        self.zeilen = []
        self.halter = (False, "")
        self.zustand = {"pid": 500}
        self.uhr = Uhr()
        self.soundsource = False
        self.wache = daempfen.Wache(
            self.tmp, self.tmp / "player.lock", self.tmp / "z", self.zeilen.append,
            probe=lambda: self.halter, zustand_quelle=lambda: self.zustand,
            kinder_quelle=lambda pid: {700: [701, 702]}.get(pid, []), uhr=self.uhr,
            wanduhr=lambda: 2_000_000.0, eltern=400,
            soundsource_quelle=lambda: self.soundsource)

    def runden(self, n: int) -> None:
        for _ in range(n):
            self.wache.runde()
            self.uhr.t += daempfen.RUNDE

    def meldungen(self):
        return [z for z in self.zeilen if "daempfen" in z]

    def test_erst_nach_drei_treffern(self):
        self.halter = (True, "700 1999990")
        self.runden(daempfen.TREFFER - 1)
        self.assertEqual(self.meldungen(), [])
        self.runden(1)
        # Sortiert: Im Container hat der Testprozess eine kleine PID
        ausnehmen = sorted([400, 500, 700, 701, 702, os.getpid()])
        self.assertEqual(self.meldungen(),
                         [{"daempfen": True, "ausnehmen": ausnehmen, "faktor": 0.25}])

    def test_kurzer_halt_ohne_ton_daempft_nicht(self):
        # SPERRE_PY bei leerem Ton (Projekt stumm über ssh): gemessen rund 210 ms
        for _ in range(5):
            self.halter = (True, "700 1999990")
            self.runden(1)
            self.halter = (False, "")
            self.runden(2)
        self.assertEqual(self.meldungen(), [])

    def test_nachlauf_ohne_pumpen(self):
        self.halter = (True, "dienst 1999990 500 spielt")
        self.runden(5)
        self.halter = (False, "")
        self.runden(int(daempfen.NACHLAUF / daempfen.RUNDE) - 2)
        self.halter = (True, "700 1999995")
        self.runden(3)
        self.halter = (False, "")
        self.runden(int(daempfen.NACHLAUF / daempfen.RUNDE) + 2)
        an = [z["daempfen"] for z in self.meldungen()]
        self.assertEqual(an[0], True)
        self.assertEqual(an.count(False), 1, an)
        self.assertEqual(an[-1], False)

    def test_dienst_dämpft_nach_vorlauf_oder_beim_ersten_ton(self):
        # Der Dienst sperrt vor dem Rechnen; ohne Marke erst nach VORLAUF
        self.halter = (True, "dienst 1999990 500")
        self.runden(int(daempfen.VORLAUF / daempfen.RUNDE))
        self.assertEqual(self.meldungen(), [])
        self.runden(1)
        self.assertTrue(self.meldungen()[-1]["daempfen"])
        # Mit der Marke sofort nach TREFFER Runden
        self.wache.zurueck()
        self.halter = (False, "")
        self.runden(1)
        self.zeilen.clear()
        self.halter = (True, f"dienst 1999990 500 {daempfen.SPIELT}")
        self.runden(daempfen.TREFFER)
        self.assertTrue(self.meldungen()[-1]["daempfen"])

    def test_mikrofon_pause_ist_still(self):
        self.zustand = {"pid": 500, daempfen.MIKROFON_BELEGT: ["zoom.us"]}
        self.halter = (True, "dienst 1999990 500")
        self.runden(10)
        self.assertEqual(self.meldungen(), [])

    def test_haengender_halter_ist_still(self):
        self.halter = (True, f"700 {2_000_000 - daempfen.SPERRE_ALTER - 5}")
        self.runden(10)
        self.assertEqual(self.meldungen(), [])
        # Der Dienst hält lange Vorlesungen, für ihn gilt keine Frist
        self.halter = (True, f"dienst {2_000_000 - 3600} 500 spielt")
        self.runden(3)
        self.assertTrue(self.meldungen())

    def test_pid_des_dienstes_aus_der_sperrdatei(self):
        self.zustand = None
        self.halter = (True, "dienst 1999990 812 spielt")
        self.runden(3)
        self.assertIn(812, self.meldungen()[0]["ausnehmen"])

    def test_staerke_gilt_auch_beim_sprechen(self):
        self.halter = (True, "700 1999990")
        self.runden(3)
        (self.tmp / daempfen.DAEMPFUNG).write_text("80\n")
        self.runden(1)
        self.assertEqual([z["faktor"] for z in self.meldungen()], [0.25, 0.64])

    def test_lebenszeichen_jede_sekunde(self):
        self.runden(int(5 / daempfen.RUNDE))
        self.assertEqual(sum(1 for z in self.zeilen if z == {"lebt": True}), 5)

    def test_soundsource_meldet_sich_einmal(self):
        self.runden(int(5 / daempfen.RUNDE))
        self.assertEqual([z for z in self.zeilen if "soundsource" in z], [{"soundsource": False}])

    def mit_weg(self):
        """Wache mit einem Weg, der nur die Wünsche mitschreibt und Zeilen abgibt."""
        weg = WegProtokoll()
        self.wache.weg = weg
        return weg

    def test_mit_soundsource_kein_tap(self):
        # SoundSource spielt die Stimme selbst aus; ein Tap dämpfte sie mit (05.12.2026)
        weg = self.mit_weg()
        self.soundsource = True
        self.halter = (True, "700 1999990")
        self.runden(10)
        self.assertEqual(self.meldungen(), [])
        self.assertEqual(self.zeilen[0], {"soundsource": True})
        self.assertIn({"lebt": True}, self.zeilen)
        zustand, pids, anteil, soundsource = weg.wuensche[-1]
        self.assertEqual((zustand, anteil, soundsource), ("daempfen", 0.25, True))
        self.assertIn(701, pids)

    def test_soundsource_startet_beim_daempfen(self):
        weg = self.mit_weg()
        self.halter = (True, "700 1999990")
        self.runden(3)
        self.assertTrue(self.meldungen()[-1]["daempfen"])
        self.soundsource = True
        self.runden(int(daempfen.SOUNDSOURCE_RUNDE / daempfen.RUNDE) + 1)
        self.assertEqual(self.meldungen()[-1], {"daempfen": False})
        self.assertIn({"soundsource": True}, self.zeilen)
        self.assertEqual(weg.wuensche[-1][0], "daempfen")
        # SoundSource endet: Der Tap dämpft wieder, der Weg ruht
        self.soundsource = False
        self.runden(int(daempfen.SOUNDSOURCE_RUNDE / daempfen.RUNDE) + daempfen.TREFFER + 1)
        self.assertTrue(self.meldungen()[-1]["daempfen"])
        self.assertEqual(weg.wuensche[-1][3], False)

    def test_luecke_zwischen_rueckfrage_und_antwort_haelt(self):
        weg = self.mit_weg()
        self.soundsource = True
        self.halter = (True, "dienst 1999990 500 spielt")
        self.runden(5)
        self.halter = (False, "")
        self.runden(int(daempfen.NACHLAUF / daempfen.RUNDE) - 2)
        self.halter = (True, "dienst 1999995 500 spielt")
        self.runden(3)
        zustaende = [w[0] for w in weg.wuensche]
        self.assertIn("halten", zustaende)
        self.assertNotIn("zurueck", zustaende[zustaende.index("daempfen"):])
        self.halter = (False, "")
        self.runden(int(daempfen.NACHLAUF / daempfen.RUNDE) + 2)
        self.assertEqual(weg.wuensche[-1][0], "zurueck")

    def test_neue_wache_stellt_beim_sprechen_nicht_zurueck(self):
        # Nach kill -9 der alten Wache liegt eine Sicherung; die neue sieht den Dienst sprechen
        weg = self.mit_weg()
        self.soundsource = True
        self.halter = (True, "dienst 1999990 500")
        self.runden(int(daempfen.VORLAUF / daempfen.RUNDE))
        self.assertEqual({w[0] for w in weg.wuensche}, {"halten"})
        self.runden(1)
        self.assertEqual(weg.wuensche[-1][0], "daempfen")

    def test_zeilen_des_wegs_gehen_ueber_die_runde(self):
        weg = self.mit_weg()
        weg.zeilen.append({"soundsource_daempft": True})
        self.runden(1)
        self.assertIn({"soundsource_daempft": True}, self.zeilen)
        self.assertEqual(weg.zeilen, [])

    def test_zurueck_meldet_nur_nach_daempfen(self):
        self.wache.zurueck()
        self.assertEqual(self.meldungen(), [])
        self.halter = (True, "700 1999990")
        self.runden(3)
        self.wache.zurueck()
        self.assertEqual(self.meldungen()[-1], {"daempfen": False})


class Ruhend(unittest.TestCase):
    """SOUNDSOURCE_DAEMPFT aus: Mit SoundSource dämpft nichts, keine Zeile zu den Kurzbefehlen,
    eine liegende Sicherung wird selten zurückgestellt. Jeder `shortcuts run` belegt unter macOS
    27 Speicher in WidgetRenderer_Activities, den macOS nicht freigibt (06.12.2026). Auch mit
    ausgeschalteten Live-Aktivitäten, die RuhendLive prüft."""

    def setUp(self):
        for schalter in (mock.patch.object(daempfen, "SOUNDSOURCE_DAEMPFT", False),
                         mock.patch.object(daempfen, "live_aktivitaeten_aus", lambda: True)):
            schalter.start()
            self.addCleanup(schalter.stop)
        self.ordner = Path(tempfile.mkdtemp(prefix="daempfen"))
        self.addCleanup(shutil.rmtree, self.ordner)
        self.attrappe = SoundSourceAttrappe({"Safari": 25, "Music": 50})
        self.uhr = Uhr()
        self.weg = daempfen.SoundSourceWeg(self.ordner, self.attrappe,
                                           namen_quelle=lambda pids: set(), uhr=self.uhr,
                                           soundsource_quelle=lambda: True)

    def test_wache_wuenscht_nie_daempfen(self):
        weg = WegProtokoll()
        halter = (True, "700 1999990")
        wache = daempfen.Wache(self.ordner, self.ordner / "player.lock", self.ordner / "z",
                               lambda _: None, probe=lambda: halter,
                               zustand_quelle=lambda: {}, kinder_quelle=lambda pid: [],
                               uhr=self.uhr, wanduhr=lambda: 2_000_000.0, eltern=400,
                               soundsource_quelle=lambda: True, weg=weg)
        for _ in range(20):
            wache.runde()
            self.uhr.t += daempfen.RUNDE
        self.assertNotIn("daempfen", {w[0] for w in weg.wuensche})

    def test_keine_zeile_zu_den_kurzbefehlen_und_kein_daempfen(self):
        self.weg.wollen("daempfen", (812,), 0.25, True)
        self.weg.schritt()
        self.assertEqual(self.weg.abholen(), [])
        self.assertEqual(self.attrappe.laeufe(), [])

    def test_sicherung_wird_selten_zurueckgestellt(self):
        daempfen.sicherung_schreiben(self.ordner, {"gedaempft": {
            "Safari": {"normal": 100, "ziel": 25}, "Edge": {"normal": 100, "ziel": 25}}})
        self.weg.wollen("zurueck", (), 1.0, True)
        self.weg.schritt()
        self.assertEqual(self.attrappe.quellen["Safari"], 100)
        laeufe = len(self.attrappe.laeufe())
        # Edge spielt nicht: nachgeholt wird erst nach NACHHOLEN_RUHEND
        self.uhr.t += daempfen.NACHHOLEN
        self.weg.schritt()
        self.assertEqual(len(self.attrappe.laeufe()), laeufe)
        self.uhr.t += daempfen.NACHHOLEN_RUHEND
        self.weg.schritt()
        self.assertGreater(len(self.attrappe.laeufe()), laeufe)


class RuhendLive(Ruhend):
    """SOUNDSOURCE_DAEMPFT an, aber Live-Aktivitäten für Kurzbefehle an (ab Werk): Es gilt
    dasselbe wie bei Ruhend. Gemessen am 16.12.2026 unter macOS 27.3: mit dem Schalter an 1,8 MB
    je Aufruf, mit ihm aus kein Wachstum."""

    def setUp(self):
        super().setUp()
        for schalter in (mock.patch.object(daempfen, "SOUNDSOURCE_DAEMPFT", True),
                         mock.patch.object(daempfen, "live_aktivitaeten_aus", lambda: False)):
            schalter.start()
            self.addCleanup(schalter.stop)


class LiveAktivitaeten(unittest.TestCase):
    """live_aktivitaeten_aus() liest AppAuthorizationRecords aus der Plist von liveactivitiesd."""

    def setUp(self):
        self.ordner = Path(tempfile.mkdtemp(prefix="daempfen"))
        self.addCleanup(shutil.rmtree, self.ordner)
        self.pfad = self.ordner / "com.apple.liveactivitiesd.plist"
        daempfen._live_stand = (None, None)
        self.addCleanup(setattr, daempfen, "_live_stand", (None, None))

    def schreiben(self, inhalt, mtime_ns: int) -> None:
        with open(self.pfad, "wb") as datei:
            plistlib.dump(inhalt, datei, fmt=plistlib.FMT_BINARY)
        os.utime(self.pfad, ns=(mtime_ns, mtime_ns))

    def test_werte(self):
        for nr, (inhalt, erwartet) in enumerate((
                ({"AppAuthorizationRecords": {"com.apple.shortcuts": 0}}, True),
                ({"AppAuthorizationRecords": {"com.apple.shortcuts": False}}, True),
                ({"AppAuthorizationRecords": {"com.apple.shortcuts": 1}}, False),
                ({"AppAuthorizationRecords": {"com.apple.shortcuts": True}}, False),
                ({"AppAuthorizationRecords": {"com.apple.shortcuts": "0"}}, False),
                ({"AppAuthorizationRecords": {"com.apple.chronod": 0}}, False),
                ({"AppAuthorizationRecords": [0]}, False),
                ({"KnownClients": ["com.apple.shortcuts"]}, False),
                (["com.apple.shortcuts"], False))):
            with self.subTest(inhalt=inhalt):
                self.schreiben(inhalt, 1_000_000_000 * (nr + 1))
                self.assertIs(LIVE_AKTIVITAETEN_AUS(self.pfad), erwartet)

    def test_fehlt_oder_kaputt_gilt_als_an(self):
        self.assertIs(LIVE_AKTIVITAETEN_AUS(self.pfad), False)
        self.pfad.write_bytes(b"bplist00kaputt")
        self.assertIs(LIVE_AKTIVITAETEN_AUS(self.pfad), False)

    def test_drei_zustaende(self):
        """live_aktivitaeten(): False aus, True an, None ohne Schalter (vor macOS 27.3); die
        Meldungen in pruefen unterscheiden danach."""
        self.assertIsNone(daempfen.live_aktivitaeten(self.pfad))
        for nr, (inhalt, erwartet) in enumerate((
                ({"AppAuthorizationRecords": {"com.apple.shortcuts": 0}}, False),
                ({"AppAuthorizationRecords": {"com.apple.shortcuts": 1}}, True),
                ({"AppAuthorizationRecords": {"com.apple.chronod": 0}}, None),
                ({"KnownClients": []}, None))):
            with self.subTest(inhalt=inhalt):
                self.schreiben(inhalt, 1_000_000_000 * (nr + 1))
                self.assertIs(daempfen.live_aktivitaeten(self.pfad), erwartet)

    def test_liest_nur_nach_neuem_zeitstempel(self):
        self.schreiben({"AppAuthorizationRecords": {"com.apple.shortcuts": 0}}, 5_000_000_000)
        self.assertTrue(LIVE_AKTIVITAETEN_AUS(self.pfad))
        with mock.patch.object(daempfen.plistlib, "load", side_effect=AssertionError):
            self.assertTrue(LIVE_AKTIVITAETEN_AUS(self.pfad))
        self.schreiben({"AppAuthorizationRecords": {"com.apple.shortcuts": 1}}, 6_000_000_000)
        self.assertFalse(LIVE_AKTIVITAETEN_AUS(self.pfad))

    def test_soundsource_daempft_braucht_beides(self):
        for an, aus, erwartet in ((True, True, True), (True, False, False),
                                  (False, True, False)):
            with mock.patch.object(daempfen, "SOUNDSOURCE_DAEMPFT", an), \
                    mock.patch.object(daempfen, "live_aktivitaeten_aus", lambda a=aus: a):
                self.assertIs(daempfen.soundsource_daempft(), erwartet)


class Kurzbefehle(unittest.TestCase):
    """Aufbau der Plists und das Lesen der Ausgabe. Die Bezeichner der Aktionen von SoundSource
    werden gegen dessen Metadaten geprüft, wenn es installiert ist, sonst gegen feste Werte."""

    METADATEN = Path("/Applications/SoundSource.app/Contents/Resources/Metadata.appintents"
                     "/extract.actionsdata")

    def aktionen(self, plist):
        return [(a["WFWorkflowActionIdentifier"], a["WFWorkflowActionParameters"])
                for a in plist["WFWorkflowActions"]]

    def test_plists_lassen_sich_schreiben(self):
        for name, bauen in daempfen.KURZBEFEHLE.items():
            plist = bauen()
            self.assertEqual(plistlib.loads(plistlib.dumps(plist)), plist, name)
            self.assertFalse(set(name) - set(string.printable), "Name ohne Umlaut")
        self.assertFalse(daempfen.kurzbefehl_lesen()["WFWorkflowHasShortcutInputVariables"])
        self.assertTrue(daempfen.kurzbefehl_setzen()["WFWorkflowHasShortcutInputVariables"])

    def test_schleifen_und_bedingung_sind_geschlossen(self):
        for bauen in daempfen.KURZBEFEHLE.values():
            offen = []
            for bezeichner, p in self.aktionen(bauen()):
                if "WFControlFlowMode" not in p:
                    continue
                if p["WFControlFlowMode"] == 0:
                    offen.append((bezeichner, p["GroupingIdentifier"]))
                else:
                    self.assertEqual(p["WFControlFlowMode"], 2)
                    self.assertEqual(offen.pop(), (bezeichner, p["GroupingIdentifier"]))
            self.assertEqual(offen, [])

    def erste(self, aktionen, endung):
        """Parameter der ersten Aktion, deren Bezeichner so endet."""
        return next(p for b, p in aktionen if b.endswith(endung))

    def test_setzen_nur_mit_wert_und_ohne_getsource(self):
        aktionen = self.aktionen(daempfen.kurzbefehl_setzen())
        wert = self.erste(aktionen, ".conditional")["WFConditions"]["Value"]
        self.assertEqual(wert["WFActionParameterFilterPrefix"], 1)
        self.assertEqual([t["WFCondition"] for t in wert["WFActionParameterFilterTemplates"]],
                         [100])
        self.assertNotIn(f"{daempfen.SOUNDSOURCE_BUNDLE}.GetSource", [b for b, _ in aktionen])
        self.assertEqual(self.erste(aktionen, ".SetSourceVolumeIntent")["operation"], "set")

    def test_ausgabe_mit_kopfzeile(self):
        for bauen in daempfen.KURZBEFEHLE.values():
            ausgabe = self.aktionen(bauen())[-1][1]["WFOutput"]["Value"]["string"]
            self.assertTrue(ausgabe.startswith(daempfen.KOPFZEILE + "\n"))

    def test_bezeichner_von_soundsource(self):
        benutzt = {(b.rsplit(".", 1)[1], tuple(sorted(set(p) - {"UUID", "AppIntentDescriptor"})))
                   for bauen in daempfen.KURZBEFEHLE.values()
                   for b, p in self.aktionen(bauen())
                   if b.startswith(daempfen.SOUNDSOURCE_BUNDLE + ".")}
        self.assertEqual({n for n, _ in benutzt},
                         {"GetActiveApplications", "SetSourceVolumeIntent"})
        if self.METADATEN.exists():
            aktionen = json.loads(self.METADATEN.read_text(encoding="utf-8"))["actions"]
            bekannt = {n: {p["name"] for p in a.get("parameters", [])} for n, a in aktionen.items()}
        else:
            bekannt = {"GetActiveApplications": set(),
                       "SetSourceVolumeIntent": {"operation", "source", "volume", "percent"}}
        for name, parameter in benutzt:
            self.assertLessEqual(set(parameter), bekannt[name], name)

    def test_ausgabe_lesen(self):
        k = daempfen.KOPFZEILE
        self.assertIsNone(daempfen.ausgabe_lesen(""))
        self.assertIsNone(daempfen.ausgabe_lesen("Safari\t100\n"))
        self.assertEqual(daempfen.ausgabe_lesen(k + "\n"), {})
        self.assertEqual(daempfen.ausgabe_lesen(f"{k}\nSafari\t100\nT3 Code (Beta)\t37,5\n"
                                                "kaputt\nMusic\tnan\n"),
                         {"Safari": 100, "T3 Code (Beta)": 37.5})

    def test_kennungen_in_nfc(self):
        kb = daempfen.Kurzbefehle(SoundSourceAttrappe())
        self.assertEqual(kb.kennungen()[daempfen.KURZBEFEHL_LESEN], LESEN)
        self.assertTrue(kb.da())
        self.assertFalse(daempfen.Kurzbefehle(SoundSourceAttrappe(da=False)).da())

    def test_lesen_wiederholt_und_gibt_auf(self):
        attrappe = SoundSourceAttrappe({"Safari": 100})
        attrappe.verlieren = 2
        self.assertEqual(daempfen.Kurzbefehle(attrappe).lesen(), {"Safari": 100})
        attrappe.verlieren = daempfen.LESEN_VERSUCHE
        self.assertIsNone(daempfen.Kurzbefehle(attrappe).lesen())

    def test_punkt_im_namen(self):
        attrappe = SoundSourceAttrappe({"zoom.us": 100, "python3.12": 100})
        daempfen.Kurzbefehle(attrappe).setzen({"zoom.us": 25})
        self.assertEqual(attrappe.quellen["zoom.us"], 25)
        self.assertEqual(json.loads(daempfen.setzen_eingabe({"zoom.us": 25.0})),
                         {f"zoom{daempfen.PUNKT}us": 25})
        aktionen = self.aktionen(daempfen.kurzbefehl_setzen())
        ersetzen = self.erste(aktionen, ".text.replace")
        self.assertEqual((ersetzen["WFReplaceTextFind"], ersetzen["WFReplaceTextReplace"],
                          ersetzen["WFReplaceTextRegularExpression"]),
                         (".", daempfen.PUNKT, False))
        nachschlagen = self.erste(aktionen, ".getvalueforkey")
        schluessel = nachschlagen["WFDictionaryKey"]["Value"]["attachmentsByRange"]
        self.assertEqual([w["OutputUUID"] for w in schluessel.values()], [ersetzen["UUID"]])

    def test_ausgabe_nur_ueber_datei(self):
        attrappe = SoundSourceAttrappe({"Safari": 100})
        daempfen.Kurzbefehle(attrappe).setzen({"Safari": 50.0})
        lauf = attrappe.laeufe(SETZEN)[0]
        self.assertEqual(lauf[3], "-o")
        self.assertEqual(attrappe.quellen, {"Safari": 50})


class SoundSource(unittest.TestCase):
    """Dämpfen und Zurückstellen über die Attrappe: Ziele, Sicherung, Prüfung."""

    def setUp(self):
        self.ordner = Path(tempfile.mkdtemp(prefix="daempfen"))
        self.addCleanup(shutil.rmtree, self.ordner)
        self.attrappe = SoundSourceAttrappe(
            {"Safari": 100, "Music": 50, "T3 Code (Beta)": 100, "Boost": 150})
        self.kb = daempfen.Kurzbefehle(self.attrappe)

    def sicherung(self):
        return daempfen.sicherung_lesen(self.ordner).get("gedaempft", {})

    def daempfen(self, anteil=0.25, ausnahmen=("T3 Code (Beta)", "Stimmwerk")):
        return daempfen.daempfen_soundsource(self.kb, self.ordner, set(ausnahmen), anteil,
                                             lambda: 1_000_000.0)

    def test_ziele(self):
        setzen, neu = daempfen.ziele({"A": 100, "B": 50, "C": 2, "D": 150, "E": 0, "S": 80},
                                     {}, {"S"}, 0.25)
        self.assertEqual(setzen, {"A": 25, "B": 13, "C": 1})
        self.assertEqual(neu["B"], {"normal": 50, "ziel": 13})
        self.assertNotIn("D", neu)
        # Faktor 0 heißt 1 %, nicht stumm
        self.assertEqual(daempfen.ziele({"A": 100}, {}, set(), 0.0)[0], {"A": 1})
        # 64,00000000000001 bleibt 64
        self.assertEqual(daempfen.ziele({"A": 100}, {}, set(), 0.64)[0], {"A": 64})
        # Regler auf 100: nichts zu setzen, nichts zu sichern
        self.assertEqual(daempfen.ziele({"A": 100}, {}, set(), 1.0), ({}, {}))

    def test_ziele_aus_der_sicherung(self):
        gesichert = {"A": {"normal": 100, "ziel": 25}, "S": {"normal": 80, "ziel": 20}}
        setzen, neu = daempfen.ziele({"A": 25, "S": 20}, gesichert, {"S"}, 0.25)
        # A ist schon gedämpft und bleibt bei 100 gesichert; S ist jetzt die Stimme
        self.assertEqual(setzen, {"S": 80})
        self.assertEqual(neu, gesichert)
        setzen, neu = daempfen.ziele({"A": 25}, gesichert, set(), 1.0)
        self.assertEqual(setzen, {"A": 100})

    def test_daempfen_und_zurueck(self):
        self.assertEqual(self.daempfen(), daempfen.OK)
        self.assertEqual(self.attrappe.quellen,
                         {"Safari": 25, "Music": 13, "T3 Code (Beta)": 100, "Boost": 150})
        self.assertEqual(self.sicherung(), {"Safari": {"normal": 100, "ziel": 25},
                                            "Music": {"normal": 50, "ziel": 13}})
        self.assertEqual(daempfen.zurueckstellen(self.kb, self.ordner), (daempfen.OK, 0))
        self.assertEqual(self.attrappe.quellen,
                         {"Safari": 100, "Music": 50, "T3 Code (Beta)": 100, "Boost": 150})
        self.assertFalse((self.ordner / daempfen.SICHERUNG).exists())

    def test_sicherung_vor_dem_setzen(self):
        gesehen = []
        self.attrappe.beim_setzen = lambda: gesehen.append(self.sicherung())
        self.daempfen()
        self.assertEqual(gesehen[0]["Safari"], {"normal": 100, "ziel": 25})

    def test_zweites_daempfen_sichert_nicht_neu(self):
        self.daempfen()
        self.assertEqual(self.daempfen(), daempfen.NICHTS)
        self.assertEqual(self.attrappe.quellen["Safari"], 25)
        self.assertEqual(self.sicherung()["Safari"]["normal"], 100)
        # Neuer Regler beim Sprechen: Ziel aus dem gesicherten Normalwert
        self.assertEqual(self.daempfen(anteil=0.64), daempfen.OK)
        self.assertEqual((self.attrappe.quellen["Safari"], self.attrappe.quellen["Music"]),
                         (64, 32))

    def test_rc_von_setzen_zaehlt_nicht_die_pruefung_schon(self):
        # Die Attrappe meldet bei „setzen“ immer rc 1, wie im Durchstich
        self.assertEqual(self.daempfen(), daempfen.OK)
        self.attrappe.quellen["Safari"] = 100
        self.attrappe.setzen_wirkt = False
        self.assertEqual(self.daempfen(), daempfen.FEHLER)

    def test_verlorenes_lesen_setzt_nichts(self):
        self.attrappe.verlieren = daempfen.LESEN_VERSUCHE
        self.assertEqual(self.daempfen(), daempfen.FEHLER)
        self.assertEqual(self.attrappe.laeufe(SETZEN), [])
        self.assertFalse((self.ordner / daempfen.SICHERUNG).exists())

    def test_nur_nach_pruefung_aus_der_sicherung(self):
        self.daempfen()
        self.attrappe.setzen_wirkt = False
        self.assertEqual(daempfen.zurueckstellen(self.kb, self.ordner), (daempfen.FEHLER, 2))
        self.attrappe.verlieren = 1 + daempfen.LESEN_VERSUCHE  # Prüfung verloren
        self.attrappe.setzen_wirkt = True
        self.assertEqual(daempfen.zurueckstellen(self.kb, self.ordner)[1], 2)

    def test_pausierte_quelle_bleibt_gesichert(self):
        self.daempfen()
        del self.attrappe.quellen["Music"]  # länger als 60 s still: nicht mehr aktiv
        self.assertEqual(daempfen.zurueckstellen(self.kb, self.ordner), (daempfen.OK, 1))
        self.assertEqual(list(self.sicherung()), ["Music"])
        self.attrappe.quellen["Music"] = 13
        self.assertEqual(daempfen.zurueckstellen(self.kb, self.ordner), (daempfen.OK, 0))
        self.assertEqual(self.attrappe.quellen["Music"], 50)

    def test_nutzer_hat_regler_bewegt(self):
        self.daempfen()
        self.attrappe.quellen["Music"] = 70
        daempfen.zurueckstellen(self.kb, self.ordner)
        self.assertEqual(self.attrappe.quellen["Music"], 70)
        self.assertEqual(self.sicherung(), {})

    def test_beschreibung_fuer_pruefen(self):
        self.assertIsNone(daempfen.sicherung_beschreiben(self.ordner, True))
        self.daempfen()
        satz = daempfen.sicherung_beschreiben(self.ordner, False, jetzt=1_000_100.0)
        self.assertIn("Music (50 %), Safari (100 %)", satz)
        self.assertIn("daempfen aus", satz)
        del self.attrappe.quellen["Music"]
        daempfen.zurueckstellen(self.kb, self.ordner, lambda: 1_000_000.0)
        satz = daempfen.sicherung_beschreiben(self.ordner, True,
                                              jetzt=1_000_000.0 + daempfen.AUFGEBEN)
        self.assertTrue(satz.startswith("Regler in SoundSource prüfen: Music (50 %)"), satz)

    def test_kaputte_sicherung_ist_leer(self):
        (self.ordner / daempfen.SICHERUNG).write_text('{"gedaempft": {"A": {"normal": true}}}')
        self.assertEqual(self.sicherung(), {})
        (self.ordner / daempfen.SICHERUNG).write_text("[1]")
        self.assertEqual(daempfen.sicherung_lesen(self.ordner), {})


class Weg(unittest.TestCase):
    """SoundSourceWeg Schritt für Schritt, mit Attrappe und falscher Uhr, ohne Faden."""

    def setUp(self):
        weg_an(self)
        self.ordner = Path(tempfile.mkdtemp(prefix="daempfen"))
        self.addCleanup(shutil.rmtree, self.ordner)
        self.attrappe = SoundSourceAttrappe({"Safari": 100, "Music": 50, "python3.12": 100})
        self.uhr = Uhr()
        self.wanduhr = Uhr(1_000_000.0)
        self.namen = {"python3.12", "Stimmwerk"}
        self.soundsource = True
        self.weg = daempfen.SoundSourceWeg(self.ordner, self.attrappe,
                                           namen_quelle=lambda pids: set(self.namen),
                                           uhr=self.uhr, wanduhr=self.wanduhr,
                                           soundsource_quelle=self.laeuft)

    def laeuft(self):
        return self.soundsource

    def test_ohne_laufendes_soundsource_kein_aufruf(self):
        # Ein Kurzbefehl startete ein gerade beendetes SoundSource wieder (05.12.2026); die
        # Wache merkt das Ende erst bis zu SOUNDSOURCE_RUNDE später
        self.schritt("daempfen")
        aufrufe = len(self.attrappe.laeufe())
        self.soundsource = False
        self.schritt("zurueck")
        self.assertEqual(len(self.attrappe.laeufe()), aufrufe)
        self.soundsource = True
        self.uhr.t += daempfen.NACHHOLEN
        self.schritt("zurueck")
        self.assertEqual(self.attrappe.quellen["Safari"], 100)

    def schritt(self, zustand, anteil=0.25, soundsource=True, sekunden=1.0):
        self.weg.wollen(zustand, (812,), anteil, soundsource)
        self.weg.schritt()
        self.uhr.t += sekunden
        self.wanduhr.t += sekunden

    def zeilen(self):
        return self.weg.abholen()

    def test_daempfen_halten_zurueck(self):
        self.schritt("daempfen")
        self.assertEqual(self.attrappe.quellen, {"Safari": 25, "Music": 13, "python3.12": 100})
        self.assertEqual(self.zeilen(), [{"kurzbefehle": True}, {"soundsource_daempft": True}])
        laeufe = len(self.attrappe.laeufe())
        self.schritt("daempfen")
        self.schritt("halten")
        self.assertEqual(len(self.attrappe.laeufe()), laeufe)
        self.schritt("zurueck")
        self.assertEqual(self.attrappe.quellen, {"Safari": 100, "Music": 50, "python3.12": 100})
        self.assertEqual(self.zeilen(), [{"soundsource_daempft": False}])

    def test_ohne_soundsource_kein_aufruf(self):
        daempfen.sicherung_schreiben(self.ordner, {"gedaempft": {"Safari": {"normal": 100,
                                                                             "ziel": 25}}})
        self.schritt("daempfen", soundsource=False)
        self.schritt("zurueck", soundsource=False)
        self.assertEqual(self.attrappe.aufrufe, [])

    def test_ohne_kurzbefehle_kein_aufruf(self):
        self.attrappe.liste = {}
        self.schritt("daempfen")
        self.assertEqual(self.zeilen(), [{"kurzbefehle": False}])
        self.assertEqual(self.attrappe.laeufe(), [])

    def test_schalter_fuer_live_aktivitaeten_wechselt(self):
        """Live-Aktivitäten für Kurzbefehle an: kein Aufruf, die App bekommt kurzbefehle null
        und zeigt „ruht“; wieder aus: kurzbefehle true, und es dämpft wieder."""
        self.schritt("zurueck")
        self.assertEqual(self.zeilen(), [{"kurzbefehle": True}])
        live = {"aus": False}
        with mock.patch.object(daempfen, "live_aktivitaeten_aus", lambda: live["aus"]):
            self.uhr.t += daempfen.KURZBEFEHLE_RUNDE
            self.schritt("zurueck")
            self.assertEqual(self.zeilen(), [{"kurzbefehle": None}])
            laeufe = len(self.attrappe.laeufe())
            self.schritt("daempfen")
            self.assertEqual(len(self.attrappe.laeufe()), laeufe)
            self.assertEqual(self.attrappe.quellen["Safari"], 100)
            live["aus"] = True
            self.uhr.t += daempfen.KURZBEFEHLE_RUNDE
            self.schritt("zurueck")
            self.assertEqual(self.zeilen(), [{"kurzbefehle": True}])
            self.schritt("daempfen")
            self.assertEqual(self.attrappe.quellen["Safari"], 25)

    def test_regler_100_ohne_aufruf(self):
        self.schritt("zurueck")
        self.schritt("daempfen", anteil=1.0)
        self.assertEqual(self.attrappe.laeufe(), [])

    def test_stimme_wechselt_beim_sprechen(self):
        self.schritt("daempfen")
        self.namen = {"Music", "Stimmwerk"}
        self.schritt("daempfen")
        self.assertEqual(self.attrappe.quellen["Music"], 50)
        self.assertEqual(self.attrappe.quellen["Safari"], 25)

    @mock.patch("sys.stderr", new_callable=io.StringIO)
    def test_nachholen_alle_fuenf_sekunden_bis_zum_aufgeben(self, _):
        self.schritt("daempfen")
        del self.attrappe.quellen["Music"]
        self.schritt("zurueck")
        self.assertEqual(self.attrappe.quellen["Safari"], 100)
        laeufe = len(self.attrappe.laeufe())
        self.schritt("zurueck", sekunden=1.0)
        self.assertEqual(len(self.attrappe.laeufe()), laeufe)
        self.uhr.t += daempfen.NACHHOLEN
        self.schritt("zurueck")
        self.assertEqual(len(self.attrappe.laeufe()), laeufe + 1)
        self.wanduhr.t += daempfen.AUFGEBEN
        self.uhr.t += daempfen.NACHHOLEN
        self.schritt("zurueck")
        self.assertTrue(self.weg.aufgegeben)
        laeufe = len(self.attrappe.laeufe())
        self.uhr.t += daempfen.NACHHOLEN
        self.schritt("zurueck")
        self.assertEqual(len(self.attrappe.laeufe()), laeufe)
        # Ein neues Dämpfen fängt wieder an
        self.attrappe.quellen["Music"] = 13
        self.schritt("daempfen")
        self.schritt("zurueck")
        self.assertEqual(self.attrappe.quellen["Music"], 50)

    def test_fehlerzaehler(self):
        self.attrappe.verlieren = 100
        for _ in range(daempfen.FEHLER_GRENZE):
            self.schritt("daempfen", sekunden=daempfen.NACHHOLEN)
        self.assertIn({"kurzbefehle_fehler": True}, self.zeilen())
        self.attrappe.verlieren = 0
        self.schritt("daempfen")
        self.assertEqual(self.zeilen(), [{"kurzbefehle_fehler": False},
                                         {"soundsource_daempft": True}])

    def test_fehler_wartet_vor_dem_naechsten_versuch(self):
        self.attrappe.verlieren = daempfen.LESEN_VERSUCHE
        self.schritt("daempfen")
        laeufe = len(self.attrappe.laeufe())
        self.schritt("daempfen")
        self.assertEqual(len(self.attrappe.laeufe()), laeufe)
        self.uhr.t += daempfen.NACHHOLEN
        self.schritt("daempfen")
        self.assertEqual(self.attrappe.quellen["Safari"], 25)

    def test_faden_folgt_dem_juengsten_wunsch(self):
        weg = daempfen.SoundSourceWeg(self.ordner, self.attrappe, soundsource_quelle=self.laeuft,
                                      namen_quelle=lambda pids: {"python3.12"})
        weg.starten()
        self.addCleanup(weg.beenden)
        weg.wollen("daempfen", (812,), 0.25, True)
        self.warten(lambda: self.attrappe.quellen["Music"] == 13)
        weg.wollen("zurueck", (), 1.0, True)
        self.warten(lambda: self.attrappe.quellen["Music"] == 50)
        self.assertIn({"soundsource_daempft": False}, weg.abholen())

    def warten(self, bedingung, frist=5.0):
        ende = time.monotonic() + frist
        while not bedingung():
            self.assertLess(time.monotonic(), ende, "Faden hat nicht reagiert")
            time.sleep(0.02)

    def test_beenden_bricht_laufenden_aufruf_ab(self):
        abgebrochen = threading.Event()

        class Haengt(SoundSourceAttrappe):
            def __call__(self, argv, eingabe, frist):
                if argv[:2] == ["shortcuts", "run"]:
                    abgebrochen.wait(10)
                    return None, ""
                return super().__call__(argv, eingabe, frist)

            def abbrechen(self):
                abgebrochen.set()

        weg = daempfen.SoundSourceWeg(self.ordner, Haengt({"Safari": 100}),
                                      namen_quelle=lambda pids: set(),
                                      soundsource_quelle=self.laeuft)
        weg.starten()
        weg.wollen("daempfen", (812,), 0.25, True)
        time.sleep(0.2)
        beginn = time.monotonic()
        weg.beenden()
        self.assertLess(time.monotonic() - beginn, 2)
        self.assertTrue(abgebrochen.is_set())


class Namen(unittest.TestCase):
    """Namen der Stimme in SoundSource (quellen_namen) und der verantwortliche Prozess."""

    def test_namensregel(self):
        pfade = {812: "/Nirgends/Stimmwerk.app/Contents/Resources/python/bin/python3.12",
                 900: "/usr/bin/ffmpeg", 901: "/usr/sbin/sshd",
                 950: "/Programme/T3 Code (Beta).app/Contents/MacOS/T3 Code (Beta)",
                 951: "/opt/node/bin/node"}
        zustaendig = {812: 812, 900: 901, 951: 950}
        namen = daempfen.quellen_namen([812, 900, 951, 4242], pfade, zustaendig.get)
        self.assertEqual(namen, {"Stimmwerk", "python3.12", "ffmpeg", "sshd", "sshd-session",
                                 "node", "T3 Code (Beta)"})
        # Ton anderer Rechner bleibt auch ausgenommen, wenn hier gerade der Dienst spricht
        self.assertLessEqual({"ffmpeg", "sshd-session"}, daempfen.quellen_namen([], {}))

    def test_bundle_namen_aus_info_plist(self):
        tmp = Path(tempfile.mkdtemp(prefix="daempfen"))
        self.addCleanup(shutil.rmtree, tmp)
        # Kein Ordner mit .app: LaunchServices registrierte am 05.12.2026 ein Test-Bundle
        (tmp / "Probe" / "Contents").mkdir(parents=True)
        (tmp / "Probe" / "Contents" / "Info.plist").write_bytes(plistlib.dumps(
            {"CFBundleName": "Kurz", "CFBundleDisplayName": "Lang Name"}))
        self.assertEqual(daempfen._bundle_namen(str(tmp / "Probe")),
                         {"Probe", "Kurz", "Lang Name"})

    def test_verantwortlich(self):
        if sys.platform != "darwin":
            self.assertIsNone(daempfen.verantwortlich(os.getpid()))
            return
        r = daempfen.verantwortlich(os.getpid())
        self.assertIsInstance(r, int)
        self.assertGreater(r, 1)
        self.assertIsNone(daempfen.verantwortlich(0))


class Endpfade(unittest.TestCase):
    """Warten auf die Sperre der Wache und Zurückstellen am Ende, ohne Bindung an macOS."""

    def setUp(self):
        weg_an(self)
        self.ordner = Path(tempfile.mkdtemp(prefix="daempfen"))
        self.addCleanup(shutil.rmtree, self.ordner)

    def test_sperre_nehmen_wartet(self):
        pfad = self.ordner / daempfen.WACHE_SPERRE
        with open(pfad, "a+") as alt, open(pfad, "a+") as neu:
            fcntl.flock(alt, fcntl.LOCK_EX)
            uhr = Uhr()
            schlaefe = []

            def schlafen(s):
                schlaefe.append(s)
                uhr.t += s
                if len(schlaefe) == 5:
                    fcntl.flock(alt, fcntl.LOCK_UN)

            self.assertTrue(daempfen.sperre_nehmen(neu, 40, uhr, schlafen))
            self.assertEqual(len(schlaefe), 5)
        with open(pfad, "a+") as alt, open(pfad, "a+") as neu:
            fcntl.flock(alt, fcntl.LOCK_EX)
            uhr = Uhr()
            self.assertFalse(daempfen.sperre_nehmen(neu, 1.0, uhr,
                                                    lambda s: setattr(uhr, "t", uhr.t + s)))

    def test_abschliessen_stellt_zurueck(self):
        attrappe = SoundSourceAttrappe({"Safari": 100})
        weg = daempfen.SoundSourceWeg(self.ordner, attrappe, namen_quelle=lambda p: set(),
                                      soundsource_quelle=lambda: True)
        weg.wollen("daempfen", (1,), 0.25, True)
        weg.schritt()
        self.assertEqual(attrappe.quellen["Safari"], 25)
        # Ohne SoundSource rührt das Ende nichts an
        daempfen.abschliessen(weg, self.ordner, soundsource_quelle=lambda: False)
        self.assertEqual(attrappe.quellen["Safari"], 25)
        daempfen.abschliessen(weg, self.ordner, soundsource_quelle=lambda: True)
        self.assertEqual(attrappe.quellen["Safari"], 100)
        self.assertFalse((self.ordner / daempfen.SICHERUNG).exists())


class Einrichten(unittest.TestCase):
    """daempfen kurzbefehle: signieren, öffnen, auf den Import warten, erster Aufruf."""

    def setUp(self):
        self.ordner = Path(tempfile.mkdtemp(prefix="daempfen")) / "kurzbefehle"
        self.addCleanup(shutil.rmtree, self.ordner.parent)
        self.attrappe = SoundSourceAttrappe({"Safari": 100, "Boost": 150}, da=False)
        self.kb = daempfen.Kurzbefehle(self.attrappe)
        self.uhr = Uhr()

    def einrichten(self):
        return daempfen.einrichten(self.kb, self.ordner, melden=lambda _: None, uhr=self.uhr,
                                   schlafen=lambda s: setattr(self.uhr, "t", self.uhr.t + s))

    def test_einrichten(self):
        ok, meldung = self.einrichten()
        self.assertTrue(ok, meldung)
        signiert = [a for a in self.attrappe.aufrufe if a[:2] == ["shortcuts", "sign"]]
        self.assertEqual([a[3] for a in signiert], ["people-who-know-me"] * 2)
        self.assertEqual(sorted(self.ordner.iterdir()), [], "signierte Dateien bleiben nicht")
        # „setzen“ mit Wirkung: einen Punkt herunter und zurück, die Quelle über 100 % nie
        self.assertEqual(len(self.attrappe.laeufe(SETZEN)), 2)
        self.assertEqual(self.attrappe.quellen, {"Safari": 100, "Boost": 150})

    def test_setzen_ohne_zugriff_auf_soundsource(self):
        self.attrappe.setzen_wirkt = False
        ok, meldung = self.einrichten()
        self.assertFalse(ok)
        self.assertIn("wirkt nicht", meldung)
        self.assertEqual(len(self.attrappe.laeufe(SETZEN)), daempfen.EINRICHTEN_VERSUCHE + 1)

    def test_ohne_spielendes_programm(self):
        self.attrappe.quellen = {}
        ok, meldung = self.einrichten()
        self.assertTrue(ok)
        self.assertIn("erste Dämpfen", meldung)

    def test_schon_da_ohne_import(self):
        self.attrappe.liste = SoundSourceAttrappe().liste
        self.assertTrue(self.einrichten()[0])
        self.assertFalse([a for a in self.attrappe.aufrufe if a[:1] == ["open"]])

    def test_signieren_scheitert(self):
        self.attrappe.signieren_geht = False
        ok, meldung = self.einrichten()
        self.assertFalse(ok)
        self.assertIn("signieren", meldung)
        self.assertEqual(sorted(self.ordner.iterdir()), [])

    def test_import_bleibt_aus(self):
        self.attrappe.import_bei_open = False
        ok, meldung = self.einrichten()
        self.assertFalse(ok)
        self.assertIn("Nicht importiert", meldung)
        self.assertGreaterEqual(self.uhr.t - 1000.0, daempfen.EINRICHTEN_WARTEN)

    def test_lesen_antwortet_nicht(self):
        self.attrappe.verlieren = daempfen.EINRICHTEN_VERSUCHE
        ok, meldung = self.einrichten()
        self.assertFalse(ok)
        self.assertIn("antwortet nicht", meldung)


class Werte(unittest.TestCase):
    def test_staerke_und_faktor(self):
        tmp = Path(tempfile.mkdtemp(prefix="daempfen"))
        self.addCleanup(shutil.rmtree, tmp)
        self.assertEqual(daempfen.staerke_lesen(tmp), daempfen.STAERKE_VORGABE)
        for inhalt, erwartet in (("30\n", 30), ("250\n", 100), ("x\n", 50), ("", 50)):
            (tmp / daempfen.DAEMPFUNG).write_text(inhalt)
            self.assertEqual(daempfen.staerke_lesen(tmp), erwartet, inhalt)
        self.assertEqual([daempfen.faktor(p) for p in (0, 50, 100, 120)], [0.0, 0.25, 1.0, 1.0])

    def test_zustand_kaputt_ist_none(self):
        tmp = Path(tempfile.mkdtemp(prefix="daempfen"))
        self.addCleanup(shutil.rmtree, tmp)
        self.assertIsNone(daempfen.zustand_lesen(tmp / "fehlt"))
        (tmp / "z").write_text("{kaputt")
        self.assertIsNone(daempfen.zustand_lesen(tmp / "z"))
        (tmp / "z").write_text("[1]")
        self.assertIsNone(daempfen.zustand_lesen(tmp / "z"))


class EchteSperre(unittest.TestCase):
    """Unter macOS: F_GETLK sieht eine flock-Sperre eines anderen Prozesses, ohne sie zu nehmen,
    und eine zweite Wache endet mit RC_LAEUFT_SCHON. Anderswo endet die Wache mit 1."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="daempfen"))
        self.addCleanup(shutil.rmtree, self.tmp)
        self.sperre = self.tmp / "player.lock"
        self.sperre.write_text("4242 1999990")

    def test_probe_und_zweite_wache(self):
        if sys.platform != "darwin":
            with mock.patch("sys.stderr", io.StringIO()):
                self.assertEqual(daempfen.wache_laufen(self.tmp, self.sperre, self.tmp / "z",
                                                       ausgabe=lambda _: None,
                                                       ausfuehrer=SoundSourceAttrappe()), 1)
            return
        self.assertEqual(daempfen.sperre_pruefen(self.sperre), (False, ""))
        halter = subprocess.Popen(
            [sys.executable, "-c", "import fcntl, sys, time\n"
             "f = open(sys.argv[1], 'a+'); fcntl.flock(f, fcntl.LOCK_EX)\n"
             "print('ok', flush=True); time.sleep(30)", str(self.sperre)],
            stdout=subprocess.PIPE, text=True)
        self.addCleanup(halter.stdout.close)
        self.addCleanup(halter.wait)
        self.addCleanup(halter.kill)
        self.assertEqual(halter.stdout.readline().strip(), "ok")
        self.assertEqual(daempfen.sperre_pruefen(self.sperre), (True, "4242 1999990"))
        # Die Probe nimmt die Sperre nicht: ein flock hier scheitert weiter
        with open(self.sperre) as f, self.assertRaises(OSError):
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with open(self.tmp / daempfen.WACHE_SPERRE, "a+") as einzig:
            fcntl.flock(einzig, fcntl.LOCK_EX)
            with mock.patch("sys.stderr", io.StringIO()):
                beginn = time.monotonic()
                rc = daempfen.wache_laufen(self.tmp, self.sperre, self.tmp / "z",
                                           ausgabe=lambda _: None,
                                           ausfuehrer=SoundSourceAttrappe(), warten=0.5)
        self.assertEqual(rc, daempfen.RC_LAEUFT_SCHON)
        self.assertGreaterEqual(time.monotonic() - beginn, 0.5)

    def test_prozesspfade(self):
        """Unter macOS steht der eigene Prozess mit seinem Programm in der Liste; anderswo ist
        sie leer. Eine Kopie eines Programms unter dem Pfad von SoundSource taugt nicht als
        Attrappe: macOS beendet kopierte Systemprogramme sofort (Signal 9, 05.12.2026)."""
        pfade = daempfen.prozesspfade()
        if sys.platform != "darwin":
            self.assertEqual(pfade, {})
            self.assertFalse(daempfen.soundsource_laeuft())
            return
        self.assertEqual(os.path.realpath(pfade[os.getpid()]), os.path.realpath(sys.executable))

    def test_soundsource_am_pfad_erkannt(self):
        app = "/Applications/SoundSource.app/Contents/MacOS/SoundSource"
        self.assertTrue(daempfen.soundsource_laeuft({1: "/sbin/launchd", 2: app}))
        anderswo = "/Volumes/Programme" + daempfen.SOUNDSOURCE
        self.assertTrue(daempfen.soundsource_laeuft({2: anderswo}))
        self.assertFalse(daempfen.soundsource_laeuft(
            {3: "/Library/Application Support/Rogue Amoeba/arkaudiod",
             4: "/Applications/SoundSource.app/Contents/MacOS/Helper"}))

    def test_wache_endet_ohne_schalter(self):
        if sys.platform != "darwin":
            return  # unter Linux deckt test_probe_und_zweite_wache den Abbruch ab
        zeilen = []
        beginn = time.monotonic()
        rc = daempfen.wache_laufen(self.tmp, self.sperre, self.tmp / "z", ausgabe=zeilen.append,
                                   ausfuehrer=SoundSourceAttrappe(da=False))
        self.assertEqual(rc, 0)
        self.assertLess(time.monotonic() - beginn, 2)
        # Solange das Dämpfen über SoundSource ruht, meldet die Wache die Kurzbefehle nicht
        erwartet = [{"wache": "bereit", "version": daempfen.VERSION}]
        if daempfen.soundsource_daempft():
            erwartet.append({"kurzbefehle": False})
        self.assertEqual(zeilen, erwartet)
        import signal
        self.assertIs(signal.getsignal(signal.SIGINT), signal.default_int_handler)

    def test_ohne_leser_wird_trotzdem_zurueckgestellt(self):
        """stdout geschlossen: Die Wache endet ohne Meldung und stellt über SoundSource zurück,
        wenn es läuft. Hier läuft es nur, wenn es auf diesem Mac läuft; sonst bleibt alles."""
        if sys.platform != "darwin":
            return
        (self.tmp / daempfen.SCHALTER).touch()
        daempfen.sicherung_schreiben(self.tmp, {"gedaempft": {"Safari": {"normal": 100,
                                                                          "ziel": 25}}})
        attrappe = SoundSourceAttrappe({"Safari": 25})

        def ausgabe(zeile):
            if "lebt" in zeile:
                raise BrokenPipeError

        with mock.patch.object(daempfen, "soundsource_laeuft", return_value=True):
            rc = daempfen.wache_laufen(self.tmp, self.sperre, self.tmp / "z", ausgabe=ausgabe,
                                       ausfuehrer=attrappe)
        self.assertEqual(rc, 0)
        self.assertEqual(attrappe.quellen, {"Safari": 100})
        self.assertFalse((self.tmp / daempfen.SICHERUNG).exists())


class Kopplung(unittest.TestCase):
    """Was die Wache aus sprechdienst.py liest: das Wort in der Sperrdatei, das Feld der PID
    dahinter und das Feld der Mikrofon-Pause in der Zustandsdatei."""

    def test_wort_feld_und_pid(self):
        quelle = (REPO / "werkzeuge" / "sprechdienst.py").read_text(encoding="utf-8")
        wort = re.search(r'^SPERRE_HALTER = "([^"]+)"', quelle, re.M)
        self.assertEqual(wort.group(1), daempfen.SPERRE_HALTER)
        self.assertIn('datei.write(f"{SPERRE_HALTER} {int(time.time())} {os.getpid()}")', quelle)
        spielt = re.search(r'^SPERRE_SPIELT = "([^"]+)"', quelle, re.M)
        self.assertEqual(spielt.group(1), daempfen.SPIELT)
        self.assertIn('self._datei.write(f" {SPERRE_SPIELT}")', quelle)
        self.assertIn(f'inhalt["{daempfen.MIKROFON_BELEGT}"]', quelle)

    def test_app_ist_beim_mikrofon_ausgenommen(self):
        import mikrofon
        kennung = (REPO / "app" / "kennung.sh").read_text(encoding="utf-8")
        bundle = re.search(r'^readonly KENNUNG="([^"]+)"', kennung, re.M).group(1)
        self.assertIn(bundle, mikrofon.IGNORIEREN_VORGABE)


if __name__ == "__main__":
    unittest.main()
