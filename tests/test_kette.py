"""
test_kette.py - Auswertung der Messpunkte der Kette (werkzeuge/kette.py)

Beispielzeilen von Hook-Skript und Dienst in einem Testordner; geprüft werden die Glieder, die
Zuordnung über die Kennung und was gezählt statt gerechnet wird. Nur Standardbibliothek; der
Vergleich mit dem Pfad des Dienstes braucht numpy und soundfile.

Usage:
    .venv/bin/python -m unittest tests.test_kette -v
"""

import contextlib
import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "werkzeuge"))
sys.path.insert(0, str(REPO / "integrationen" / "claude-code"))

import kette  # noqa: E402

ABHAENGIG = all(importlib.util.find_spec(m) for m in ("numpy", "soundfile"))

HOOK = {"kette": "aaaa0001", "teil": "hook", "t0_ms": 1_000_000, "mono_ms": 500_000,
        "stdin_ms": 40, "transkript_ms": 60, "vor_popen_ms": 70, "uebergabe_ms": 75,
        "ereignis": "freigabe", "transkript": "haupt", "werkzeug": "Bash"}
ABSPIELEN = {"kette": "aaaa0001", "teil": "abspielen", "t0_ms": 1_000_080, "mono_ms": 500_080,
             "beginn_ms": 50, "geraete_ms": 900, "aufruf_ms": 901, "angenommen_ms": 1100,
             "weg": "hier", "geraet": "hier"}
EINGANG = {"nr": 1, "kette": "aaaa0001", "eingang_ms": 1_001_000, "client_ms": 120,
           "quelle_k": "q1", "geliefert": False, "in_arbeit": True, "vor_ihm": 0,
           "kalt": False}
ENDE = {"nr": 1, "grund": "fertig", "eingang_ms": 1_001_000, "kette": "aaaa0001",
        "abgeholt_ms": 5, "mikrofon_ms": 30, "uebernahme_ms": 31, "plan_ms": 40,
        "sperre_ms": 41, "gerechnet_ms": 1500, "eingereiht_ms": 1501, "start_ms": 1600,
        "ton_ms": 1700, "stille_ms": 50, "faktor": 0.41, "ton_quelle": "dac",
        "erstes_zeichen": 80, "erstes_vorrat": False, "start_grund": "kurz"}
# Ein gelieferter Auftrag eines anderen Geräts belegte den Sprecher, als die Freigabe einging
FREMD_EINGANG = {"nr": 2, "eingang_ms": 1_000_500, "quelle_k": "q9", "geliefert": True}
FREMD_ENDE = {"nr": 2, "grund": "fertig", "eingang_ms": 1_000_500, "abgeholt_ms": 0,
              "ende_ms": 1000}


def _zeile(zeit: str, quelle: str, art: str, werte: dict) -> str:
    return f"{zeit} {quelle}{art}: {json.dumps(werte, ensure_ascii=False)}\n"


class Auswertung(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kette"))
        self.addCleanup(shutil.rmtree, self.tmp)
        self.hook = self.tmp / "wiedergabe.log"
        self.dienst = self.tmp / "sprechdienst.log"

    def _schreiben(self, hooks: list[dict], dienst: list[tuple[str, dict]]) -> None:
        with open(self.hook, "w", encoding="utf-8") as datei:
            datei.write("2026-12-08 10:00:00 claude_sprechen: Auftrag: 50 Zeichen\n")
            for werte in hooks:
                datei.write(_zeile("2026-12-08 10:00:00", "claude_sprechen: ", "Kette", werte))
        with open(self.dienst, "w", encoding="utf-8") as datei:
            # Fortschrittsbalken ohne Zeilenende und eine Zeile aus der Zeit vor den Messpunkten
            datei.write("Fetching 12 files: 100%|██████████| 12/12 [00:00<00:00]")
            datei.write(_zeile("10:00:00", "", "Auftrag", {"stuecke": 1, "erster_ton_s": 2.1}))
            datei.write("kaputt: Auftrag: {nicht json\n")
            for art, werte in dienst:
                datei.write(_zeile("10:00:01", "", art, werte))

    def _auswerten(self, *argv: str) -> dict:
        ausgabe = io.StringIO()
        with contextlib.redirect_stdout(ausgabe):
            rc = kette.main(["--json", "--hook-log", str(self.hook), "--dienst-log",
                             str(self.dienst), *argv])
        self.assertEqual(rc, 0)
        return json.loads(ausgabe.getvalue())

    def test_glieder_einer_freigabe(self):
        self._schreiben([HOOK, ABSPIELEN], [("Eingang", EINGANG), ("Auftrag", ENDE)])
        ergebnis = self._auswerten()
        werte = {k.split("|")[0]: v["median"] for k, v in ergebnis["glieder"].items()
                 if k.endswith("|freigabe")}
        self.assertEqual(werte, {
            "hook_stdin": 40, "transkript": 20, "hook_uebergabe": 15, "abspielen_start": 60,
            "geraetewahl": 850, "client": 120, "schlange": 5, "mikrofon": 25, "uebernahme": 1,
            "stimme_plan": 9, "sperre_player": 1, "erstes_stueck": 1459, "startschwelle": 99,
            "stream_dac": 50, "stille": 50, "summe": 2700, "summe_eingereiht": 2501,
            "eigen": 2669})
        self.assertIn("schwanz_prozent", ergebnis)
        self.assertEqual(ergebnis["glieder"]["transkript|ausgang haupt"]["median"], 20)
        self.assertEqual(ergebnis["glieder"]["startschwelle|grund kurz"]["median"], 99)

    def test_streaming_und_unterlaeufe(self):
        gestreamt = {**ENDE, "erstes_gestreamt": True, "starts": 2, "luecken_ms": 420}
        zweiter = {**EINGANG, "nr": 5, "kette": "eeee0005", "eingang_ms": 1_004_000}
        am_stueck = {**ENDE, "nr": 5, "kette": "eeee0005", "eingang_ms": 1_004_000,
                     "erstes_gestreamt": False, "starts": 1}
        # Ohne das Feld erstes_gestreamt: Der Dienst rechnete zuletzt zu langsam zum Streamen
        dritter = {**EINGANG, "nr": 6, "kette": "eeee0007", "eingang_ms": 1_008_000}
        langsam = {**ENDE, "nr": 6, "kette": "eeee0007", "eingang_ms": 1_008_000, "starts": 2,
                   "luecken_ms": 3000}
        self._schreiben([HOOK, ABSPIELEN, {**HOOK, "kette": "eeee0005"}],
                        [("Eingang", EINGANG), ("Auftrag", gestreamt),
                         ("Eingang", zweiter), ("Auftrag", am_stueck),
                         ("Eingang", dritter), ("Auftrag", langsam)])
        ergebnis = self._auswerten()
        glieder, zaehler = ergebnis["glieder"], ergebnis["zaehler"]
        self.assertEqual((glieder["erstes_stueck|gestreamt"]["n"],
                          glieder["erstes_stueck|am stück"]["n"]), (1, 1))
        self.assertEqual((zaehler["unterlauf:gestreamt/ja"], zaehler["unterlauf:am stück/nein"]),
                         (1, 1))
        self.assertEqual([glieder[f"luecken|{g}"]["werte"]
                          for g in ("je auftrag mit lücke", "gestreamt", "am stück")],
                         [[420, 3000], [420], [3000]])

    def test_geraetewahl_nach_art(self):
        sofort = {**ABSPIELEN, "kette": "eeee0006", "wahl": "sofort", "geraete_ms": 90}
        self._schreiben([HOOK, ABSPIELEN, {**HOOK, "kette": "eeee0006"}, sofort], [])
        glieder = self._auswerten()["glieder"]
        self.assertEqual(glieder["geraetewahl|wahl sofort"]["median"], 40)
        self.assertEqual(glieder["geraetewahl|wahl unbekannt"]["median"], 850)

    def test_warteschlange_nach_ursache(self):
        self._schreiben([HOOK, ABSPIELEN], [("Eingang", FREMD_EINGANG), ("Eingang", EINGANG),
                                            ("Auftrag", FREMD_ENDE), ("Auftrag", ENDE)])
        glieder = self._auswerten()["glieder"]
        self.assertEqual(glieder["schlange|hinter_geliefert"]["n"], 1)
        self.assertNotIn("schlange|frei", glieder)

    def test_wartezeit_nach_verursacher_und_rest_der_eigenen_ansage(self):
        # Eine Rückfrage (30 s Ton) der Sitzung q1; während sie klingt, kommen ein gelieferter
        # Auftrag einer anderen Sitzung und der Stop von q1. Der Stop wartet 25 s, davon 20 s
        # bis zum Ende der Rückfrage; ihr Rest beim Eingang des Stops sind 20 s. Ein Warten
        # über zehn Minuten (Pause am Mikrofon) zählt nicht
        frage = {"nr": 10, "eingang_ms": 2_000_000, "quelle_k": "q1", "vorrang": True}
        stop = {"nr": 11, "eingang_ms": 2_010_000, "quelle_k": "q1"}
        fremd = {"nr": 12, "eingang_ms": 2_005_000, "quelle_k": "q2", "geliefert": True}
        pause = {"nr": 13, "eingang_ms": 2_001_000, "quelle_k": "q3"}
        dienst = [("Eingang", e) for e in (frage, fremd, stop, pause)] + [
            ("Auftrag", {"nr": 10, "grund": "fertig", "eingang_ms": 2_000_000,
                         "abgeholt_ms": 0, "ende_ms": 30_000}),
            ("Auftrag", {"nr": 12, "grund": "fertig", "eingang_ms": 2_005_000,
                         "abgeholt_ms": 25_000, "ende_ms": 26_000}),
            ("Auftrag", {"nr": 11, "grund": "fertig", "eingang_ms": 2_010_000,
                         "abgeholt_ms": 25_000, "ende_ms": 40_000}),
            ("Auftrag", {"nr": 13, "grund": "fertig", "eingang_ms": 2_001_000,
                         "abgeholt_ms": 700_000, "ende_ms": 710_000})]
        self._schreiben([], dienst)
        ergebnis = self._auswerten()
        self.assertEqual(ergebnis["verursacher"], {
            "geliefert hinter vorrang, fremde Sitzung":
                {"n": 1, "summe_s": 25, "bis_ende_s": 25, "anteil_prozent": 50.0},
            "normal hinter vorrang, eigene Sitzung":
                {"n": 1, "summe_s": 25, "bis_ende_s": 20, "anteil_prozent": 50.0}})
        self.assertEqual(ergebnis["rest_eigener_ansage"],
                         {"n": 1, "summe_s": 20, "median_ms": 20_000})
        ausgabe = io.StringIO()
        with contextlib.redirect_stdout(ausgabe):
            kette.main(["--hook-log", str(self.hook), "--dienst-log", str(self.dienst)])
        self.assertIn("Rest der eigenen Ansage beim Eingang: 1 Fälle, Summe 20 s, Median 20000 ms",
                      ausgabe.getvalue())
        self.assertIn("normal hinter vorrang, eigene Sitzung", ausgabe.getvalue())

    def test_gezaehlt_statt_gerechnet(self):
        stop = {**HOOK, "kette": "bbbb0002", "ereignis": "stop", "transkript_ms": None}
        still = {**HOOK, "kette": "cccc0003", "ereignis": "stop"}
        still_ab = {**ABSPIELEN, "kette": "cccc0003", "weg": "kein_geraet", "geraet": "keins"}
        offen = {**EINGANG, "nr": 3, "kette": "bbbb0002", "eingang_ms": 1_002_000}
        ohne_hook = {**EINGANG, "nr": 4, "kette": "dddd0004", "eingang_ms": 1_003_000}
        rueckwaerts = {**ABSPIELEN, "mono_ms": 400_000}  # Start von abspielen vor dem Hook
        self._schreiben([HOOK, rueckwaerts, stop, still, still_ab],
                        [("Eingang", EINGANG), ("Auftrag", ENDE), ("Eingang", offen),
                         ("Eingang", ohne_hook)])
        zaehler = self._auswerten()["zaehler"]
        self.assertEqual(zaehler["dienst_ohne_ende"], 2)
        self.assertEqual(zaehler["dienst_ohne_hook"], 1)
        self.assertEqual(zaehler["weg:stop/kein_geraet"], 1)
        self.assertEqual(zaehler["weg:stop/direkt"], 1)
        self.assertEqual(zaehler["negativ:abspielen_start"], 1)
        self.assertEqual(zaehler["ende:fertig"], 1)
        self.assertNotIn("hook_ohne_dienst", zaehler)  # still und offen haben ihren Grund

    def test_kleine_gruppen_mit_werten_grosse_mit_p90(self):
        hooks, dienst = [], []
        for i in range(25):
            kennung = f"{i:08x}"
            hooks.append({**HOOK, "kette": kennung, "stdin_ms": i})
            dienst += [("Eingang", {**EINGANG, "nr": i, "kette": kennung,
                                    "eingang_ms": 1_001_000 + i})]
        hooks.append({**HOOK, "kette": "eeee0005", "ereignis": "abbruch"})
        self._schreiben(hooks, dienst)
        glieder = self._auswerten()["glieder"]
        self.assertEqual((glieder["hook_stdin|freigabe"]["median"],
                          glieder["hook_stdin|freigabe"]["p90"]), (12, 22))
        self.assertEqual(glieder["hook_stdin|abbruch"]["werte"], [40])
        self.assertNotIn("p90", glieder["hook_stdin|abbruch"])

    def test_abgebrochen_und_leise_ohne_ton(self):
        for ende in ({**ENDE, "grund": "abgebrochen"}, {**ENDE, "faktor": 0}):
            self._schreiben([HOOK, ABSPIELEN], [("Eingang", EINGANG), ("Auftrag", ende)])
            glieder = self._auswerten()["glieder"]
            self.assertNotIn("summe|alle", glieder)
            self.assertIn("summe_eingereiht|alle", glieder)

    def test_fortsetzung_zaehlt_nicht_fuer_den_ersten_ton(self):
        fortsetzung = {**ENDE, "fortsetzung": True, "ton_ms": 99_000}
        self._schreiben([HOOK, ABSPIELEN], [("Eingang", EINGANG),
                                            ("Auftrag", {**ENDE, "grund": "angehalten"}),
                                            ("Auftrag", fortsetzung)])
        ergebnis = self._auswerten()
        self.assertEqual(ergebnis["glieder"]["summe|alle"]["median"], 2700)
        self.assertEqual((ergebnis["zaehler"]["ende:angehalten"],
                          ergebnis["zaehler"]["ende:fertig"]), (1, 1))

    def test_seit_filtert_nach_tag(self):
        self._schreiben([HOOK], [("Eingang", EINGANG)])
        self.assertEqual(self._auswerten("--seit", "2026-12-08")["glieder"], {})
        self.assertNotEqual(self._auswerten("--seit", "01.01.1970")["glieder"], {})

    def test_liest_aeltere_generationen(self):
        # Hook und Eingang in der Generation .1, das Ende in der jüngsten Datei: so, wie es nach
        # dem Kürzen mitten in einem Auftrag aussieht
        self._schreiben([HOOK, ABSPIELEN], [("Eingang", EINGANG)])
        self.hook.rename(self.tmp / "wiedergabe.log.1")
        self.dienst.rename(self.tmp / "sprechdienst.log.1")
        self.hook.write_text("", encoding="utf-8")
        self.dienst.write_text(_zeile("10:00:02", "", "Auftrag", ENDE), encoding="utf-8")
        self.assertEqual(kette.protokolle(self.dienst),
                         [self.tmp / "sprechdienst.log.1", self.dienst])
        self.assertEqual(self._auswerten()["glieder"]["summe|freigabe"]["median"], 2700)

    def test_nennt_den_anfang_wenn_seit_davor_liegt(self):
        t0 = int(time.mktime((2026, 12, 10, 12, 0, 0, 0, 0, -1)) * 1000)
        self._schreiben([{**HOOK, "t0_ms": t0}], [("Eingang", {**EINGANG, "eingang_ms": t0})])
        fehler = io.StringIO()
        with contextlib.redirect_stderr(fehler):
            self.assertEqual(self._auswerten("--seit", "2026-12-08")["protokolle_ab"],
                             "10.12.2026")
        self.assertIn("reichen nur bis 10.12.2026", fehler.getvalue())
        with contextlib.redirect_stderr(io.StringIO()) as fehler:
            self.assertNotIn("protokolle_ab", self._auswerten("--seit", "2026-12-10"))
        self.assertEqual(fehler.getvalue(), "")

    def test_falscher_aufruf_und_fehlendes_protokoll(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as ende:
                kette.main(["--seit", "gestern"])
            self.assertEqual(ende.exception.code, 2)
            self.assertEqual(kette.main(["--hook-log", str(self.tmp / "fehlt.log")]), 1)

    def test_tabelle_ohne_fehler(self):
        self._schreiben([HOOK, ABSPIELEN], [("Eingang", EINGANG), ("Auftrag", ENDE)])
        ausgabe = io.StringIO()
        with contextlib.redirect_stdout(ausgabe):
            self.assertEqual(kette.main(["--hook-log", str(self.hook), "--dienst-log",
                                         str(self.dienst)]), 0)
        self.assertIn("Summe: Hook bis erster Ton", ausgabe.getvalue())


class Pfade(unittest.TestCase):
    def test_wiedergabe_log_wie_im_hook_skript(self):
        import claude_sprechen
        with tempfile.TemporaryDirectory() as ordner, \
                mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": ordner}):
            self.assertEqual(kette.hook_log(),
                             claude_sprechen.zustand_ordner() / "wiedergabe.log")
        self.assertEqual(set(kette.EREIGNISSE), set(claude_sprechen.KETTE_EREIGNISSE))

    @unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
    def test_sprechdienst_log_wie_im_dienst(self):
        import sprechdienst
        self.assertEqual(kette.dienst_log(), sprechdienst.DEFAULT_LOG)


if __name__ == "__main__":
    unittest.main()
