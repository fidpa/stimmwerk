"""
test_vorrat.py - Vorrat fester Ansagen (werkzeuge/vorrat.py) und sein Einsatz im Sprechdienst

Ohne Modell: Den gerechneten Ton ersetzt ein künstlicher (Stille, Sinus, Stille), der die
Prüfung vor dem Ablegen besteht. Ohne numpy und soundfile wird der Test übersprungen.

Usage:
    .venv/bin/python -m unittest tests.test_vorrat -v
"""

import importlib.util
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "werkzeuge"))

ABHAENGIG = all(importlib.util.find_spec(m) for m in ("numpy", "soundfile"))
ANFANG = "Claude wartet auf deine Freigabe für einen Befehl:"
BESCHREIBUNG = "Dateien im Ordner auflisten."


def _ton(sekunden: float = 2.5, still_vorn: float = 0.4, still_hinten: float = 0.2,
         abgeschnitten: bool = False):
    """Künstliche Aufnahme: Stille, Sinus mit 220 Hz, Stille; abgeschnitten endet im Laut."""
    import numpy as np
    rate = 24000
    t = np.arange(int(sekunden * rate)) / rate
    laut = (0.3 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
    teile = [np.zeros(int(still_vorn * rate), np.float32), laut]
    if not abgeschnitten:
        teile.append(np.zeros(int(still_hinten * rate), np.float32))
    return np.concatenate(teile)


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class Schluessel(unittest.TestCase):
    def setUp(self):
        import vorrat
        self.v = vorrat
        self.grund = dict(text=ANFANG, stimme="erzaehler", tempo=1.2, lauter=8.0, mit_atem=False,
                          tempo_weg="ffmpeg", atem_kennung="abc")

    def test_jeder_teil_aendert_den_schluessel(self):
        basis = self.v.schluessel(**self.grund)
        for name, wert in (("text", "Anderer Text."), ("stimme", "dozent"), ("tempo", 1.1),
                           ("lauter", 6.0), ("mit_atem", True), ("tempo_weg", "wsola"),
                           ("atem_kennung", "def")):
            self.assertNotEqual(self.v.schluessel(**{**self.grund, name: wert}), basis, name)

    def test_mit_atem_ohne_kennung_der_erkennung(self):
        # Ohne Absenkung spielt der Stand der Erkennung keine Rolle
        mit = {**self.grund, "mit_atem": True}
        self.assertEqual(self.v.schluessel(**mit),
                         self.v.schluessel(**{**mit, "atem_kennung": "anders"}))

    def test_text_der_stimme_zaehlt(self):
        ordner = Path(tempfile.mkdtemp(prefix="stimmen"))
        self.addCleanup(shutil.rmtree, ordner, True)
        for endung in (".wav", ".txt"):
            shutil.copy(REPO / "stimmen" / f"erzaehler{endung}", ordner / f"erzaehler{endung}")
        with unittest.mock.patch.object(self.v.qwen, "VOICES_DIR", ordner):
            vorher = self.v.schluessel(**self.grund)
            (ordner / "erzaehler.txt").write_text("Ein anderer Referenztext.", encoding="utf-8")
            self.assertNotEqual(self.v.schluessel(**self.grund), vorher)

    def test_nachlauf_aendert_den_schluessel_nicht(self):
        # Der Sprechdienst rechnet ohne Nachlauf; das Füllwort von qwen.py darf den Vorrat
        # nicht neu rechnen lassen
        vorher = self.v.schluessel(**self.grund)
        with unittest.mock.patch.object(self.v.qwen, "NACHLAUF", "Anders."):
            self.assertEqual(self.v.schluessel(**self.grund), vorher)

    def test_ohne_mlx_audio_bleibt_der_schluessel_rechenbar(self):
        self.v.rechenweg.cache_clear()
        self.addCleanup(self.v.rechenweg.cache_clear)
        fehlt = self.v.metadata.PackageNotFoundError
        with unittest.mock.patch.object(self.v.metadata, "version", side_effect=fehlt):
            self.assertEqual(self.v.rechenweg(), "")
            self.assertEqual(len(self.v.schluessel(**self.grund)), 64)


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class Pruefen(unittest.TestCase):
    def setUp(self):
        import vorrat
        self.v = vorrat

    def test_saubere_aufnahme_taugt(self):
        self.assertEqual(self.v.pruefen(_ton(), ANFANG, 1.0), "")

    def test_abgeschnittenes_ende(self):
        self.assertIn("Ende", self.v.pruefen(_ton(abgeschnitten=True), ANFANG, 1.0))

    def test_falsche_dauer(self):
        self.assertIn("Dauer", self.v.pruefen(_ton(sekunden=12.0), ANFANG, 1.0))
        self.assertIn("Dauer", self.v.pruefen(_ton(sekunden=0.5, still_vorn=0.1), ANFANG, 1.0))

    def test_lange_stille_am_anfang(self):
        self.assertIn("Stille", self.v.pruefen(_ton(sekunden=2.0, still_vorn=2.0), ANFANG, 1.0))

    def test_leer(self):
        import numpy as np
        self.assertEqual(self.v.pruefen(np.zeros(0, np.float32), ANFANG, 1.0), "leer")

    def test_zuschneiden_laesst_einen_rest_stille(self):
        ton = self.v.zuschneiden(_ton(still_vorn=0.6))
        rate = self.v.qwen.SAMPLE_RATE
        self.assertAlmostEqual(len(_ton(still_vorn=0.6)) - len(ton), int(0.45 * rate),
                               delta=int(0.02 * rate))
        self.assertTrue((ton[:int(0.14 * rate)] == 0).all())


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class Ablage(unittest.TestCase):
    def setUp(self):
        import vorrat
        self.v = vorrat
        self.tmp = Path(tempfile.mkdtemp(prefix="vorrat"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.vorrat = vorrat.Vorrat(self.tmp / "vorrat", self.tmp / "vorrat-aus")
        self.kennung = "a" * 64

    def test_ablegen_und_lesen(self):
        import numpy as np
        ton = _ton(still_vorn=0.1)
        self.assertTrue(self.vorrat.ablegen(self.kennung, ton))
        gelesen = self.vorrat.ton(self.kennung)
        self.assertEqual(gelesen.dtype, np.float32)
        np.testing.assert_array_equal(gelesen, ton)  # FLOAT: bitgleich
        self.assertIsNot(self.vorrat.ton(self.kennung), gelesen)
        datei = next((self.tmp / "vorrat").glob("*.wav"))
        self.assertEqual(datei.stat().st_mode & 0o777, 0o600)
        self.assertEqual((self.tmp / "vorrat").stat().st_mode & 0o777, 0o700)
        self.assertEqual((self.tmp / "vorrat" / "letzte").read_text(encoding="utf-8").strip(),
                         datei.name)

    def test_schalter_aus(self):
        self.vorrat.ablegen(self.kennung, _ton())
        (self.tmp / "vorrat-aus").touch()
        self.assertIsNone(self.vorrat.ton(self.kennung))
        self.assertFalse(self.vorrat.ablegen("b" * 64, _ton()))

    def test_unpassende_dateien(self):
        import numpy as np
        import soundfile as sf
        (self.tmp / "vorrat").mkdir()
        for name, daten, rate in (("stereo", np.zeros((2400, 2), np.float32), 24000),
                                  ("rate", np.zeros(2400, np.float32), 16000)):
            kennung = name.ljust(64, "x")
            sf.write(str(self.tmp / "vorrat" / f"{kennung[:32]}.wav"), daten, rate,
                     subtype="FLOAT")
            self.assertIsNone(self.vorrat.ton(kennung), name)
        kaputt = "k" * 64
        (self.tmp / "vorrat" / f"{kaputt[:32]}.wav").write_bytes(b"RIFF kaputt")
        self.assertIsNone(self.vorrat.ton(kaputt))
        self.assertIsNone(self.vorrat.ton("f" * 64))  # fehlt

    def test_alte_aufnahmen_gehen(self):
        self.vorrat.ablegen(self.kennung, _ton())
        alt = next((self.tmp / "vorrat").glob("*.wav"))
        vor_langem = time.time() - self.v.VORRAT_ALTER - 60
        os.utime(alt, (vor_langem, vor_langem))
        self.vorrat.ablegen("b" * 64, _ton())
        self.assertFalse(alt.exists())
        # Lesen frischt nicht auf: Eine Aufnahme wird auch dann neu gerechnet, wenn sie oft klingt
        neu = self.vorrat._pfad("b" * 64)
        os.utime(neu, (vor_langem, vor_langem))
        self.vorrat.ton("b" * 64)
        self.assertLess(neu.stat().st_mtime, time.time() - self.v.VORRAT_ALTER)


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class ImDienst(unittest.TestCase):
    """Plan mit festem Teil, Ablegen nach dem Rechnen und Spielen aus dem Vorrat."""

    def setUp(self):
        import sprechdienst
        self.s = sprechdienst
        self.tmp = Path(tempfile.mkdtemp(prefix="vorrat-dienst"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.dienst = sprechdienst.Dienst(Path(tempfile.gettempdir()) / "unbenutzt.sock", 60)
        self.dienst.vorrat = sprechdienst.vorrat.Vorrat(self.tmp / "vorrat",
                                                        self.tmp / "vorrat-aus")
        self.gerechnet: list[str] = []
        self.gespielt: list = []
        test = self

        def rechnen(model, satz, *args, **kwargs):
            test.gerechnet.append(satz)
            return _ton()

        class Player:
            playing = False

            def queue_audio(_, audio):
                test.gespielt.append(audio)

            def buffered_samples(_):
                return 0

            def start_stream(_):
                _.playing = True

            def wait_for_drain(_):
                pass

            def stop_stream(_, *, abort=False):
                _.playing = False

            def flush(_):
                pass

        self.dienst.player = Player()
        for patch in (unittest.mock.patch.object(sprechdienst, "LETZTE_PCM",
                                                 self.tmp / "letzte.pcm"),
                      unittest.mock.patch.object(sprechdienst, "SPERRE_RUNDE", 0.02),
                      unittest.mock.patch.object(sprechdienst.qwen, "synthesize_chunk",
                                                 side_effect=rechnen)):
            patch.start()
            self.addCleanup(patch.stop)

    def _auftrag(self, text: str, fest: str, **weitere):
        return self.s.Auftrag(text=text, stimme="erzaehler", tempo=1.0, mit_atem=True,
                              runde=self.dienst.runde, quelle="sitzung-a", fest_text=fest,
                              **weitere)

    def _sprechen(self, auftrag):
        auftrag.plan = self.dienst._plan_mit_vorrat(auftrag)
        if auftrag.plan is not None:
            auftrag.plan = self.s.plan_mit_ansage(auftrag, self.dienst.letzte_quelle,
                                                  self.dienst._vorrat_fuer(auftrag))
        self.dienst.aktuell = auftrag
        faden = threading.Thread(target=self.dienst._sprechen,
                                 args=(None, auftrag, None, "", None), daemon=True)
        faden.start()
        faden.join(10)
        self.assertFalse(faden.is_alive())
        return auftrag

    def test_fester_anfang_eigenes_stueck_mit_satzpause(self):
        marke = "Ich lösche jetzt den Ordner mit den alten Bauständen."
        auftrag = self._auftrag(f"{marke} {ANFANG} {BESCHREIBUNG}", ANFANG)
        plan = self.dienst._plan_mit_vorrat(auftrag)
        self.assertEqual([(e[0], e[1]) for e in plan],
                         [(marke, False), (ANFANG, False), (BESCHREIBUNG, True)])
        self.assertIn(ANFANG, auftrag.fest)

    def test_fester_satz_am_ende(self):
        satz = "Claude wartet auf deine Freigabe."
        auftrag = self._auftrag(f"Ich frage kurz nach, bevor ich weitermache. {satz}", satz)
        plan = self.dienst._plan_mit_vorrat(auftrag)
        self.assertEqual(plan[-1][:2], (satz, True))
        self.assertEqual(plan[0][1], False)

    def test_wie_bisher(self):
        # Nicht gefunden, kurze Beschreibung, Schalter aus: ein Text wie ohne fest
        self.assertIsNone(self.dienst._plan_mit_vorrat(
            self._auftrag("Ganz anderer Text.", ANFANG)))
        self.assertIsNone(self.dienst._plan_mit_vorrat(
            self._auftrag(f"{ANFANG} Liste zeigen.", ANFANG)))
        (self.tmp / "vorrat-aus").touch()
        self.assertIsNone(self.dienst._plan_mit_vorrat(
            self._auftrag(f"{ANFANG} {BESCHREIBUNG}", ANFANG)))

    def test_leeres_fest_wie_ohne(self):
        antwort = self.dienst._bearbeiten({"cmd": "sprich", "text": "Hallo du.", "fest": "  ",
                                           "stimme": "erzaehler"})
        self.assertTrue(antwort["ok"], antwort)
        self.assertEqual(self.dienst.auftraege.get_nowait().fest_text, "")

    def test_erst_rechnen_und_ablegen_dann_aus_dem_vorrat(self):
        text = f"{ANFANG} {BESCHREIBUNG}"
        self._sprechen(self._auftrag(text, ANFANG))
        self.assertEqual(self.gerechnet, [ANFANG, BESCHREIBUNG])
        self.assertEqual(len(list((self.tmp / "vorrat").glob("*.wav"))), 1)
        self.gerechnet.clear()
        self.gespielt.clear()
        self._sprechen(self._auftrag(text, ANFANG))
        self.assertEqual(self.gerechnet, [BESCHREIBUNG])
        # Gespielt mit gekürzter Stille am Anfang und Satzpause danach
        rate = self.s.qwen.SAMPLE_RATE
        erwartet = len(_ton()) - int(0.25 * rate) + int(self.s.PAUSE_SATZ * rate)
        self.assertAlmostEqual(len(self.gespielt[0]), erwartet, delta=int(0.02 * rate))

    def test_daempfen_bekommt_vorlauf(self):
        text = f"{ANFANG} {BESCHREIBUNG}"
        self._sprechen(self._auftrag(text, ANFANG))
        self.gespielt.clear()
        self._sprechen(self._auftrag(text, ANFANG))
        ohne = len(self.gespielt[0])
        (self.tmp / "daempfen").touch()
        self.gespielt.clear()
        self._sprechen(self._auftrag(text, ANFANG))
        self.assertEqual(len(self.gespielt[0]) - ohne,
                         int(self.s.DAEMPFEN_VORLAUF * self.s.qwen.SAMPLE_RATE))

    def test_abgeschnittene_aufnahme_kommt_nicht_in_den_vorrat(self):
        self.s.qwen.synthesize_chunk.side_effect = lambda *a, **k: _ton(abgeschnitten=True)
        self._sprechen(self._auftrag(f"{ANFANG} {BESCHREIBUNG}", ANFANG))
        self.assertEqual(list((self.tmp / "vorrat").glob("*.wav")), [])

    def test_ansage_verbindet_sich_mit_dem_festen_stueck(self):
        satz = "Claude wartet auf deine Freigabe."
        self.dienst.letzte_quelle = "sitzung-b"
        auftrag = self._auftrag(satz, satz, ansage="Aus stimmwerk.")
        self._sprechen(auftrag)
        self.assertEqual(self.gerechnet, [f"Aus stimmwerk. {satz}"])
        self.assertIn(f"Aus stimmwerk. {satz}", auftrag.fest)
        self.assertEqual(len(list((self.tmp / "vorrat").glob("*.wav"))), 1)

    def test_fortsetzung_behaelt_fest(self):
        auftrag = self._auftrag(f"{ANFANG} {BESCHREIBUNG}", ANFANG)
        auftrag.fest[ANFANG] = "c" * 64
        self.dienst._anhalten(auftrag, [(BESCHREIBUNG, True)], [], self.s.MIKROFON)
        self.assertEqual(self.dienst.auftraege.get_nowait().fest, auftrag.fest)


if __name__ == "__main__":
    unittest.main()
