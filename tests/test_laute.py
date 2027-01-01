"""
test_laute.py - Aufgenommene Laute im Text (werkzeuge/laute.py) und ihr Einsatz im Sprechdienst

Ohne Modell: Das Rechnen ersetzt eine Attrappe, die Laute sind erzeugte Töne. Ohne numpy und
soundfile überspringt sich der Test.

Usage:
    .venv/bin/python -m unittest tests.test_laute -v
"""

import importlib.util
import itertools
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
import unittest.mock
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "werkzeuge"))

ABHAENGIG = all(importlib.util.find_spec(m) for m in ("numpy", "soundfile"))
SR = 24000
STIMME = "testerin"


def _sinus(dauer: float, hoehe: float = 0.3, still: float = 0.0):
    """Ton von dauer Sekunden bei 440 Hz mit still Sekunden Stille davor und dahinter."""
    import numpy as np
    ton = hoehe * np.sin(2 * np.pi * 440 * np.arange(int(dauer * SR)) / SR)
    rand = np.zeros(int(still * SR))
    return np.concatenate([rand, ton, rand]).astype(np.float32)


class MitStimme(unittest.TestCase):
    """Stimme mit eigenem Ordner: lachen_1, lachen_2, hm und gaehnen_1, je mit eigener Länge."""

    LAENGEN = (("lachen_1", 1.5), ("lachen_2", 2.0), ("hm", 0.4), ("gaehnen_1", 1.2))

    def setUp(self):
        import laute
        import numpy as np
        import qwen
        import soundfile
        self.laute, self.np, self.qwen, self.sf = laute, np, qwen, soundfile
        self.ordner = Path(tempfile.mkdtemp(prefix="laute"))
        self.addCleanup(shutil.rmtree, self.ordner, True)
        for patch in (unittest.mock.patch.object(qwen, "EIGENE_STIMMEN", self.ordner),):
            patch.start()
            self.addCleanup(patch.stop)
        soundfile.write(str(self.ordner / f"{STIMME}.wav"), _sinus(2.0, 0.1), SR)
        (self.ordner / f"{STIMME}.txt").write_text("Text.", encoding="utf-8")
        self.lautordner = self.ordner / STIMME / "laute"
        self.lautordner.mkdir(parents=True)
        for name, dauer in self.LAENGEN:
            self._schreiben(name, _sinus(dauer, still=0.3))

    def _schreiben(self, name: str, ton, rate: int = SR) -> Path:
        pfad = self.lautordner / f"{name}.wav"
        self.sf.write(str(pfad), ton, rate, subtype="FLOAT")
        return pfad


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class Zerlegen(unittest.TestCase):
    def setUp(self):
        import laute
        self.laute = laute

    def _teile(self, text: str, *vorhanden: str) -> list:
        return [t if isinstance(t, str) else t[0]
                for t in self.laute.zerlegen(text, lambda n: n if n in vorhanden else None)]

    def test_anfang_mitte_ende(self):
        self.assertEqual(self._teile("[lachen] Das ist gut.", "lachen"),
                         ["lachen", " Das ist gut."])
        self.assertEqual(self._teile("Das ist ja [lachen] verrückt.", "lachen"),
                         ["Das ist ja ", "lachen", " verrückt."])
        self.assertEqual(self._teile("Das ist gut. [lachen]", "lachen"),
                         ["Das ist gut. ", "lachen"])
        self.assertEqual(self._teile("[lachen] [hm]", "lachen", "hm"), ["lachen", "hm"])

    def test_satzzeichen_hinter_dem_laut_kommt_an_den_text_davor(self):
        for text, davor in (("Das ist gut [lachen].", "Das ist gut."),
                            ("Das ist gut, [lachen].", "Das ist gut."),
                            ("Das ist gut! [lachen].", "Das ist gut! "),
                            ("Na ja [lachen], schon.", "Na ja,")):
            with self.subTest(text=text):
                self.assertEqual(self._teile(text, "lachen")[:2], [davor, "lachen"])

    def test_unbekannter_laut_faellt_weg_und_der_satz_bleibt_ganz(self):
        for text, erwartet in (("Das ist ja [pfeifen] verrückt.", "Das ist ja verrückt."),
                               ("[pfeifen] Hallo.", "Hallo."),
                               ("[pfeifen]. Hallo.", "Hallo."),
                               ("Ja, [pfeifen], gut.", "Ja, gut."),
                               ("Gut [pfeifen].", "Gut."),
                               ("Eins. [pfeifen]\n\nZwei.", "Eins. \n\nZwei.")):
            with self.subTest(text=text):
                self.assertEqual(self._teile(text), [erwartet])
                self.assertEqual(self.laute.entfernen(text), erwartet)
        self.assertEqual(self._teile("[pfeifen]"), [])
        self.assertEqual(self._teile("Ja [pfeifen] so [lachen] gut.", "lachen"),
                         ["Ja so ", "lachen", " gut."])

    def test_was_kein_laut_ist(self):
        for text in ("Siehe [1] und [a].", "Ein [Link](https://example.org) hier.",
                     "Ein [x] und [zwei Wörter] und [a_b].", "Liste [ ] offen."):
            with self.subTest(text=text):
                self.assertEqual(self._teile(text), [text])

    def test_tonfall_gilt_fuer_genau_einen_satz(self):
        for text, erwartet in (
                ("[ernst] Eins. Zwei.", [("Eins.", True), (" Zwei.", False)]),
                ("Eins. [Ernst] Zwei! Drei.",
                 [("Eins. ", False), ("Zwei!", True), (" Drei.", False)]),
                ("[ernst] Eins. [ernst] Zwei.", [("Eins.", True), ("Zwei.", True)]),
                ("[ernst]: Achtung: Das löscht alles am 3. Mai. Gut.",
                 [("Achtung: Das löscht alles am 3. Mai.", True), (" Gut.", False)]),
                ("„Eins.“ [ernst] Zwei.", [("„Eins.“ ", False), ("Zwei.", True)]),
                ("[ernst] Eins\n\nZwei.", [("Eins", True), ("\n\nZwei.", False)]),
                ("Eins\n\n[ernst] Zwei.", [("Eins\n\n", False), ("Zwei.", True)]),
                ("[seufzen] [ernst] Eins.", [("[seufzen] ", False), ("Eins.", True)]),
                ("[ernst] [seufzen] Eins.", [("[seufzen] Eins.", True)]),
                ("[ernst] Der Test von Dr. Meyer ist z. B. weg. Gut.",
                 [("Der Test von Dr. Meyer ist z. B. weg.", True), (" Gut.", False)]),
                ("[ernst] Er meldet: „Alles weg.“ Gut.",
                 [("Er meldet: „Alles weg.“", True), (" Gut.", False)]),
                ("[ernst] Eins.\n\n[ernst] Zwei.", [("Eins.\n\n", True), ("Zwei.", True)]),
                ("Eins.", [("Eins.", False)]), ("Eins. [ernst]", [("Eins. ", False)]),
                ("[ernst]", []), ("", []),
                ("Ein [ernst](https://example.org).", [("Ein [ernst](https://example.org).", False)])):
            with self.subTest(text=text):
                self.assertEqual(self.laute.tonfall_teilen(text), erwartet)

    def test_tonfall_mitten_im_satz_entfaellt(self):
        with self.assertLogs("sprechdienst", "INFO"):
            self.assertEqual(self.laute.tonfall_teilen("Das ist [ernst] gemeint. Gut."),
                             [("Das ist gemeint. Gut.", False)])
            self.assertEqual(self.laute.tonfall_teilen("Gut [ernst]. Ja."), [("Gut. Ja.", False)])

    def test_schreibweise_egal(self):
        import unicodedata
        for wort in ("gähnen", "Gähnen", "gaehnen", unicodedata.normalize("NFD", "gähnen")):
            self.assertEqual(self.laute.laut_name(wort), "gaehnen")


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class Aufnahmen(MitStimme):
    def test_nur_der_ordner_laute(self):
        # Zusatzreferenzen liegen eine Ebene höher und sind keine Laute, und umgekehrt
        self.sf.write(str(self.ordner / STIMME / "fragend.wav"), _sinus(1.0), SR)
        self.assertEqual({n: len(p) for n, p in self.laute.aufnahmen(STIMME).items()},
                         {"lachen": 2, "hm": 1, "gaehnen": 1})
        self.assertEqual(self.laute.aufnahmen("gibtsnicht"), {})
        self.assertIn(STIMME, self.qwen.stimmen())
        self.assertNotIn("hm", self.qwen.stimmen())
        self.assertEqual(self.qwen.haltungen_laden(None, "gibtsnicht"), {})

    def test_nie_zweimal_dieselbe(self):
        wahl = self.laute.Laute()
        laengen = [len(wahl.ton(STIMME, "lachen")) for _ in range(20)]
        self.assertTrue(all(a != b for a, b in itertools.pairwise(laengen)))
        self._schreiben("lachen_3", _sinus(2.5))
        laengen = [len(wahl.ton(STIMME, "lachen")) for _ in range(60)]
        self.assertEqual(len(set(laengen)), 3)
        self.assertTrue(all(a != b for a, b in itertools.pairwise(laengen)))
        # Bei nur einer Aufnahme kommt eben diese
        self.assertEqual(len(wahl.ton(STIMME, "hm")), len(wahl.ton(STIMME, "hm")))

    def test_beschnitten_und_geblendet(self):
        ton = self.laute.Laute().ton(STIMME, "hm")
        self.assertAlmostEqual(len(ton) / SR, 0.4 + 2 * self.laute.RAND, delta=0.021)
        self.assertEqual((float(ton[0]), float(ton[-1])), (0.0, 0.0))
        self.assertAlmostEqual(float(self.np.abs(ton).max()), 0.3, places=2)

    def test_unlesbare_werden_uebergangen(self):
        (self.lautordner / "lachen_1.wav").write_bytes(b"kaputt")
        self._schreiben("hm", self.np.zeros(SR, self.np.float32))
        self._schreiben("gaehnen_1", _sinus(1.0), 48000)
        wahl = self.laute.Laute()
        with self.assertLogs("sprechdienst", "INFO") as log:
            for _ in range(4):
                self.assertAlmostEqual(len(wahl.ton(STIMME, "lachen")) / SR, 2.0, delta=0.1)
            self.assertIsNone(wahl.ton(STIMME, "hm"))
            self.assertIsNone(wahl.ton(STIMME, "gaehnen"))
        self.assertIn("nicht lesbar", "\n".join(log.output))
        self.assertIn("still", "\n".join(log.output))

    def test_fuellsatz_wird_in_der_pause_abgeschnitten(self):
        np = self.np
        stille = np.zeros(int(0.4 * SR), np.float32)
        ganz = np.concatenate([_sinus(0.5), stille, _sinus(1.2), stille[:2400]])
        ton = self.laute.fuellsatz_schneiden(ganz)
        self.assertAlmostEqual(len(ton) / SR, 0.6, delta=0.02)
        # Ohne Pause, ohne Ton und mit einer Pause an falscher Stelle gibt es keinen Schnitt
        for falsch in (_sinus(1.7), np.zeros(SR, np.float32),
                       np.concatenate([_sinus(1.2), stille, _sinus(0.2)])):
            self.assertIsNone(self.laute.fuellsatz_schneiden(falsch))

    def test_kurz_sprechen_versucht_es_wieder(self):
        np = self.np
        gut = np.concatenate([_sinus(0.5), np.zeros(int(0.4 * SR), np.float32), _sinus(1.2)])
        texte, antworten = [], [None, _sinus(0.08), gut]

        def erzeuge(text):
            texte.append(text)
            return antworten[len(texte) - 1]

        self.assertIsNotNone(self.laute.kurz_sprechen(erzeuge, "Das ist ja,"))
        self.assertEqual(texte, [f"Das ist ja. {self.laute.FUELLSATZ}"] * 3)
        self.assertIsNone(self.laute.kurz_sprechen(lambda _: None, "Ach!"))


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class ImDienst(MitStimme):
    """Der Weg eines Auftrags von _bearbeiten durch _sprecher, mit Attrappen statt MLX."""

    A = "Das hier ist ein ganz gewöhnlicher Satz davor"
    B = "und danach geht derselbe Satz einfach weiter."

    def setUp(self):
        super().setUp()
        import sprechdienst

        from tests.test_sprechdienst import PufferPlayer, ausreden_aus
        self.s, self.PufferPlayer = sprechdienst, PufferPlayer
        ausreden_aus(self.ordner)
        for name, wert in (("LETZTE_PCM", self.ordner / "letzte.pcm"),
                           ("VORRAT_ORDNER", self.ordner / "vorrat"),
                           ("VORRAT_SCHALTER", self.ordner / "vorrat-aus")):
            patch = unittest.mock.patch.object(sprechdienst, name, wert)
            patch.start()
            self.addCleanup(patch.stop)
        self.dienst = sprechdienst.Dienst(self.ordner / "unbenutzt.sock", 60)
        self.dienst.zustand = "bereit"
        self.gerechnet: list[str] = []

    def _auftrag(self, text: str, **weitere):
        return self.s.Auftrag(text=text, stimme=STIMME, tempo=1.0, mit_atem=True,
                              runde=self.dienst.runde, quelle="sitzung-a", **weitere)

    def _chunk(self, model, text, *_, **__):
        """Rechnen: 1 s Ton; mit Füllsatz dahinter kurz, Pause, Füllsatz."""
        np = self.np
        self.gerechnet.append(text)
        if text.endswith(self.laute.FUELLSATZ):
            return np.concatenate([_sinus(0.5, 0.1), np.zeros(int(0.4 * SR), np.float32),
                                   _sinus(1.2, 0.1)])
        return np.concatenate([np.zeros(int(0.5 * SR), np.float32), _sinus(1.0, 0.1)])

    def _sprecher(self, *auftraege) -> None:
        """Aufträge der Reihe nach durch den echten Sprecher schicken."""
        import types

        def modul(name, **inhalt):
            m = types.ModuleType(name)
            m.__dict__.update(inhalt)
            return m

        dienst, eingereiht = self.dienst, self.eingereiht = self.dienst, []

        class Player(self.PufferPlayer):
            def __init__(self, **_):
                super().__init__()

            def queue_audio(self, ton):
                super().queue_audio(ton)
                eingereiht.append(ton)

            def start_stream(self):
                super().start_stream()
                self.zu_ende()

        attrappen = {
            "mlx_audio": modul("mlx_audio"), "mlx_audio.tts": modul("mlx_audio.tts"),
            "mlx_audio.tts.audio_player": modul("mlx_audio.tts.audio_player", AudioPlayer=Player),
            "atem": modul("atem", attenuate=None, load=lambda: None)}
        for a in auftraege:
            dienst.auftraege.put(a)
        with unittest.mock.patch.dict(sys.modules, attrappen), \
                unittest.mock.patch.object(self.qwen, "modell_laden", return_value=None), \
                unittest.mock.patch.object(self.qwen, "_referenz", return_value="R"), \
                unittest.mock.patch.object(self.s, "ausgabe_waehlen"), \
                unittest.mock.patch.object(self.s, "strom_moeglich", return_value=False), \
                unittest.mock.patch.object(dienst, "plattform", "test"), \
                unittest.mock.patch.object(self.qwen, "synthesize_chunk", self._chunk), \
                self.assertLogs("sprechdienst", "INFO") as log:
            faden = threading.Thread(target=dienst._sprecher, daemon=True)
            faden.start()
            for a in auftraege:
                self.assertTrue(a.fertig.wait(10))
            dienst.ende.set()
            faden.join(timeout=5)
        self.protokoll = log.output
        self.zeilen = [json.loads(z.split("Auftrag: ", 1)[1]) for z in log.output
                       if "Auftrag: {" in z]
        self.assertFalse([a.ergebnis for a in auftraege if "fehler" in a.ergebnis])

    def _plan(self, text: str, **weitere) -> list:
        return [e[:2] for e in self.dienst._mit_lauten(self._auftrag(text, **weitere), text)]

    def test_plan_am_anfang_in_der_mitte_und_am_ende(self):
        self.assertEqual(self._plan(f"[lachen] {self.B}"), [("[lachen]", False), (self.B, True)])
        self.assertEqual(self._plan(f"{self.A} [lachen] {self.B}"),
                         [(self.A, False), ("[lachen]", False), (self.B, True)])
        self.assertEqual(self._plan(f"{self.A}. [lachen]"),
                         [(f"{self.A}.", False), ("[lachen]", True)])
        self.assertEqual(self._plan(f"{self.A}.\n\n[Gähnen]\n\n{self.B}"),
                         [(f"{self.A}.", True), ("[gaehnen]", True), (self.B, True)])

    def test_ganzer_weg_reihenfolge_pegel_und_pausen(self):
        np, s = self.np, self.s
        a = self._auftrag(f"{self.A} [hm] {self.B}", lauter=4.0)
        self._sprecher(a)
        self.assertEqual(self.gerechnet, [self.A, self.B])
        davor, hm, danach = self.eingereiht
        # Mitten im Satz nur LAUT_PAUSE, danach beginnt der Text ohne die Stille des Modells
        self.assertAlmostEqual(
            len(davor) / SR, 1.0 + s.vorrat.ANFANG_BEHALTEN + s.LAUT_PAUSE, delta=0.03)
        self.assertAlmostEqual(
            len(danach) / SR, 1.0 + s.vorrat.ANFANG_BEHALTEN + s.PAUSE_ABSATZ, delta=0.03)
        self.assertAlmostEqual(len(hm) / SR, 0.44 + s.LAUT_PAUSE, delta=0.03)
        # So laut wie die Stimme samt Anhebung
        ziel = s.lautheit(_sinus(2.0, 0.1)) + s.ANGLEICHEN_ABSTAND + 4.0
        self.assertAlmostEqual(s.lautheit(hm[:int(0.44 * SR)]), ziel, delta=0.6)
        self.assertEqual(self.zeilen[0]["laute"], {"hm": 1})
        # Nochmal spielt genau das
        self.assertEqual((self.ordner / "letzte.pcm").read_bytes(),
                         s.pcm(np.concatenate(self.eingereiht)))

    def test_ohne_aufnahme_wie_ohne_klammer(self):
        self._sprecher(self._auftrag(f"{self.A} [pfeifen] {self.B}"),
                       self._auftrag(f"{self.A} {self.B}"),
                       self._auftrag("[pfeifen]", ansage="Aus Test."))
        self.assertEqual(self.gerechnet, [f"{self.A} {self.B}"] * 2)
        self.assertEqual(len(self.eingereiht), 2)
        self.assertTrue(self.np.array_equal(*self.eingereiht))
        self.assertEqual([z["grund"] for z in self.zeilen], ["fertig"] * 3)

    def test_text_ohne_laut_nimmt_den_bisherigen_weg(self):
        with unittest.mock.patch.object(self.dienst, "_mit_lauten") as neu:
            a = self._auftrag("Siehe [1], das ist ein langer Satz mit einer Zahl in Klammern.")
            self._sprecher(a)
        neu.assert_not_called()
        self.assertIsNone(a.plan)
        self.assertFalse(a.mit_lauten)

    def test_kurzer_satzteil_mit_fuellsatz(self):
        self._sprecher(self._auftrag(f"Ach, [lachen] {self.B}"))
        self.assertEqual(self.gerechnet, [f"Ach. {self.laute.FUELLSATZ}", self.B])
        self.assertLess(len(self.eingereiht[0]) / SR, 0.8)
        # Ohne Laut bleibt es bei einem kurzen Text wie bisher
        self.gerechnet.clear()
        self.dienst.ende.clear()
        self._sprecher(self._auftrag("Ach ja."))
        self.assertEqual(self.gerechnet, ["Ach ja."])

    def test_kurzer_satzteil_ohne_trennbaren_fuellsatz(self):
        def chunk(model, text, *_, **__):
            self.gerechnet.append(text)
            return _sinus(1.0, 0.1)

        self._chunk = chunk
        self._sprecher(self._auftrag(f"Ach, [lachen] {self.B}"))
        self.assertEqual(self.gerechnet, [f"Ach. {self.laute.FUELLSATZ}"] * 3 + ["Ach,", self.B])
        self.assertEqual(len(self.eingereiht), 3)

    def test_ansage_vor_einem_laut_am_anfang(self):
        self.dienst.letzte_quelle = "sitzung-b"
        self._sprecher(self._auftrag(f"[lachen] {self.B}", ansage="Aus Test."))
        self.assertEqual(self.gerechnet, [f"Aus Test. {self.laute.FUELLSATZ}", self.B])

    def test_marke_vor_einer_rueckfrage(self):
        # Der feste Teil (fest) folgt der Marke; der Laut behält seinen Ton
        fest = "Claude hat eine Frage an dich."
        frage = "Soll das [hm] heute noch fertig werden oder reicht morgen?"
        a = self._auftrag(f"{self.A}. [hm] {fest} {frage}", vorrang=True, fest_text=fest)
        self._sprecher(a)
        self.assertEqual(self.gerechnet, [f"{self.A}.", fest, frage.replace("[hm] ", "")])
        self.assertEqual(len(self.eingereiht), 4)

    def test_haltungen_zaehlen_laute_nicht_mit(self):
        haltungen = {"erzaehlend": ("E", "e")}
        a = self._auftrag(f"{self.A}. [hm] {self.B}")
        a.plan = self.dienst._mit_lauten(a, a.text)
        self.dienst.player = self.PufferPlayer(startet_sofort=True)
        refs = []
        with unittest.mock.patch.object(
                self.qwen, "synthesize_chunk",
                side_effect=lambda m, t, r, w, **_: refs.append(r) or _sinus(0.5)), \
                unittest.mock.patch.object(self.dienst, "_ablaufen"):
            self.dienst._ausgeben(None, a, "G", "g", None, haltungen)
        self.assertEqual(refs, ["G", "E"])
        self.assertEqual(a.messung["haltungen"], {"aufnahme": 1, "erzaehlend": 1})

    def _mit_ernst(self, text: str, **weitere) -> list[tuple[str, str]]:
        """Auftrag durch den echten Sprecher, die Stimme hat ernst.wav; je Stück Text und
        Aufnahme („ernst“ oder „grund“)."""
        ordner = self.ordner / STIMME
        self.sf.write(str(ordner / "ernst.wav"), _sinus(2.0, 0.1), SR)
        (ordner / "ernst.txt").write_text("Ernster Text.", encoding="utf-8")
        original, paare = self._chunk, []

        def chunk(model, stueck, ref_audio, ref_text, **kw):
            paare.append((stueck, "ernst" if ref_text == "Ernster Text." else "grund"))
            return original(model, stueck)

        self._chunk = chunk
        self.auftrag = self._auftrag(text, **weitere)
        self._sprecher(self.auftrag)
        return paare

    def test_ernst_gilt_nur_fuer_den_satz_danach(self):
        # Der ernste Satz ist kürzer als MIN_SATZ und bleibt trotzdem allein
        ernst = "Der Release ist gescheitert."
        self.assertEqual(self._mit_ernst(f"{self.A}. [ernst] {ernst} {self.B}"),
                         [(f"{self.A}.", "grund"), (ernst, "ernst"), (self.B, "grund")])
        self.assertEqual(self.zeilen[0]["haltungen"], {"aufnahme": 2, "ernst": 1})
        self.assertNotIn("laute", self.zeilen[0])
        # Um den ernsten Satz liegt die Pause zwischen Sätzen, nicht die eines Absatzes
        self.assertEqual(self.auftrag.plan,
                         [(f"{self.A}.", False), (ernst, False), (self.B, True)])

    def test_ernst_ohne_aufnahme_wie_ohne_klammer(self):
        text = f"{self.A}. {{}}Der Release ist gescheitert. {self.B}"
        self._sprecher(self._auftrag(text.format("[ernst] ")), self._auftrag(text.format("")))
        self.assertEqual(self.gerechnet[:len(self.gerechnet) // 2],
                         self.gerechnet[len(self.gerechnet) // 2:])
        self.assertNotIn("[", " ".join(self.gerechnet))

    def test_ernst_im_zwischensatz_bleibt_bei_der_grundaufnahme(self):
        # Auch die Stücke bleiben dieselben wie ohne Klammer
        self.assertEqual(self._mit_ernst(f"[ernst] Das ging schief. {self.B}", angleichen=True),
                         [(f"Das ging schief. {self.B}", "grund")])

    def test_ernst_mit_ansage_und_kurzem_satz(self):
        self.dienst.letzte_quelle = "sitzung-b"
        self.assertEqual(
            self._mit_ernst(f"[ernst] Der Release ist gescheitert. {self.B}", ansage="Aus Test."),
            [("Aus Test. Der Release ist gescheitert.", "ernst"), (self.B, "grund")])

    def test_ernst_kurzer_satz_mit_fuellsatz(self):
        self.assertEqual(self._mit_ernst(f"[ernst] Das ging schief. {self.B}"),
                         [(f"Das ging schief. {self.laute.FUELLSATZ}", "ernst"),
                          (self.B, "grund")])

    def test_ernst_vor_einer_rueckfrage(self):
        fest = "Claude hat eine Frage an dich."
        frage = "Soll das heute noch fertig werden oder reicht morgen?"
        self.assertEqual(
            self._mit_ernst(f"[ernst] {self.A}. {fest} {frage}", vorrang=True, fest_text=fest),
            [(f"{self.A}.", "ernst"), (fest, "grund"), (frage, "grund")])

    def test_ernst_ueberlebt_das_anhalten(self):
        a = self._auftrag(f"{self.A}. [ernst] Der Release ist gescheitert.", ernst=set())
        a.plan = self.dienst._mit_lauten(a, a.text)
        self.dienst.player = self.PufferPlayer()
        self.dienst.auftraege.put(self._auftrag("Frage?", vorrang=True))
        self.dienst.auftraege.queue[0].quelle = "sitzung-b"
        self.assertTrue(self.dienst._anhalten(a, a.plan[1:], [], "vorrang"))
        self.assertIn(a.rest.plan[0][0], a.rest.ernst)

    def _anhalten(self, grund: str):
        """Plan mit Laut: Das erste Stück klingt, alles liegt im Puffer, dann hält er an."""
        a = self._auftrag(f"{self.A} [lachen] so. {self.B}")
        a.plan = self.dienst._mit_lauten(a, a.text)
        player = self.dienst.player = self.PufferPlayer()
        eingereiht = [[e[2] if len(e) > 2 else _sinus(1.0), e[0], e[1], False, False]
                      for e in a.plan]
        for e in eingereiht:
            player.queue_audio(e[0])
        player.start_stream()
        player.anspielen()
        self.dienst._eingereiht = eingereiht
        if grund == self.s.MIKROFON:
            with self.dienst._player_sperre, \
                    unittest.mock.patch.object(self.s, "MIKROFON_BLENDE_HOECHSTENS", 0.0):
                self.dienst._puffer_zuruecknehmen()
        else:
            self.dienst.auftraege.put(self._auftrag("Frage?", vorrang=True))
            self.dienst.auftraege.queue[0].quelle = "sitzung-b"
        self.assertTrue(self.dienst._anhalten(a, [], eingereiht, grund))
        return a, a.rest

    def test_vorrang_nimmt_den_laut_samt_ton_mit(self):
        a, rest = self._anhalten("vorrang")
        self.assertEqual([e[0] for e in rest.plan], [e[0] for e in a.plan[1:]])
        self.assertIs(rest.plan[0][2], a.plan[1][2])
        self.assertTrue(self.laute.ist_laut(rest.plan[0]))
        self.assertTrue(rest.mit_lauten)

    def test_mikrofonpause_beginnt_das_angespielte_stueck_von_vorn(self):
        a, rest = self._anhalten(self.s.MIKROFON)
        self.assertEqual([e[0] for e in rest.plan], [e[0] for e in a.plan])
        self.assertIs(rest.plan[1][2], a.plan[1][2])

    def test_stopp_vor_dem_laut(self):
        a = self._auftrag(f"{self.A} [lachen] {self.B}")
        original = self._chunk

        def chunk(*args, **kw):
            self.dienst._stoppen("sitzung-a")
            return original(*args, **kw)

        self._chunk = chunk
        self._sprecher(a)
        self.assertEqual((len(self.gerechnet), self.eingereiht), (1, []))

    def test_streaming_mit_laut(self):
        np = self.np
        a = self._auftrag(f"[hm] {self.A} [lachen] {self.B}")
        a.plan = self.dienst._mit_lauten(a, a.text)
        self.dienst.strom_an, self.dienst.nach_laden = True, False
        self.dienst.player = player = self.PufferPlayer()
        starts = []
        original = player.start_stream
        player.start_stream = lambda: (starts.append(player.buffered_samples()), original())
        ton = np.concatenate([np.zeros(int(0.5 * SR), np.float32), _sinus(1.5, 0.1)])
        with unittest.mock.patch.object(
                self.qwen, "synthesize_stream",
                side_effect=lambda m, satz, *_: (ton[i:i + 7680].copy()
                                                 for i in range(0, len(ton), 7680))), \
                unittest.mock.patch.object(self.dienst, "_ablaufen"):
            self.dienst._ausgeben(None, a, "R", "r", None)
        # Der kurze Laut am Anfang wartet auf den ersten Teil des Satzes
        self.assertGreater(starts[0], len(a.plan[0][2]))
        self.assertEqual(len(starts), 1)
        daten = np.frombuffer((self.ordner / "letzte.pcm").read_bytes(), "<i2") / 32767
        self.assertLess(len(daten) / SR, 0.56 + 2 * 1.7 + 0.12 + 2.2 + 0.7)
        still = np.abs(daten[:-int(0.7 * SR)]) < 0.001
        laengste = max(len(z) for z in "".join("1" if x else "0" for x in still[::24]).split("0"))
        self.assertLess(laengste, 350)  # ms; nirgends die 0,5 s Stille des Modells

    def test_auftrag_mit_laut_bremst_das_streaming_nicht_aus(self):
        # Kurze Satzteile rechnen je Sekunde Ton langsamer; das zählt nicht für STROM_HOECHSTENS
        self._sprecher(self._auftrag("Der erste Auftrag nach dem Laden zählt ohnehin nie mit."),
                       self._auftrag(f"{self.A} [hm] {self.B}"))
        self.assertEqual(len(self.dienst._strom_faktoren), 0)
        self.dienst.ende.clear()
        self._sprecher(self._auftrag("Aufwärmen nach dem zweiten Laden, das zählt auch nicht."),
                       self._auftrag(f"{self.A} {self.B}"))
        self.assertEqual(len(self.dienst._strom_faktoren), 1)

    def test_liefern(self):
        import socket
        hier, dort = socket.socketpair()
        self.addCleanup(hier.close)
        self.addCleanup(dort.close)
        gelesen = []

        def lesen():
            while teil := dort.recv(65536):
                gelesen.append(teil)

        leser = threading.Thread(target=lesen, daemon=True)
        leser.start()
        self._sprecher(self._auftrag(f"{self.A} [hm] {self.B}", ziel=hier),
                       self._auftrag("[pfeifen]", ziel=hier, ansage="Aus Test."))
        hier.shutdown(2)
        leser.join(timeout=5)
        self.assertEqual(self.eingereiht, [])
        sekunden = len(b"".join(gelesen)) / 2 / SR
        # Zwei Satzteile, der Laut, die Pausen und 0,1 s Stille für den leeren Auftrag, damit der
        # Player dort nicht an leerer Eingabe scheitert
        self.assertAlmostEqual(sekunden, 1.27 + 0.56 + 1.75 + 0.1, delta=0.08)


class ImHook(unittest.TestCase):
    """Eckige Klammern außerhalb der Marke: Das Wort bleibt Text."""

    def setUp(self):
        spec = importlib.util.spec_from_file_location(
            "claude_sprechen_laute", REPO / "integrationen" / "claude-code" / "claude_sprechen.py")
        self.h = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = self.h
        self.addCleanup(sys.modules.pop, spec.name, None)
        with unittest.mock.patch.dict(os.environ):
            spec.loader.exec_module(self.h)

    def test_marke_behaelt_den_laut(self):
        antwort = "Fertig.\n\n<!-- sprechen: Das war gut. [lachen] Und jetzt? -->"
        self.assertEqual(self.h.gesprochener_text(antwort), "Das war gut. [lachen] Und jetzt?")

    def test_ganze_antwort_und_rueckfrage_ohne_klammern(self):
        self.assertEqual(self.h.hoerbar("Siehe [Anhang] und Punkt [1]."),
                         "Siehe Anhang und Punkt [1].")
        self.assertEqual(self.h._sprechbar("Mit [ja] antworten?"), "Mit ja antworten?")


if __name__ == "__main__":
    unittest.main()
