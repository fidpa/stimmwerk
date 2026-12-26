"""
test_ausklang.py - Nachlauf in qwen.py: Füllwort hinter dem Stück, Schnitt in der Pause davor,
Rückweg ohne Füllwort, Ausblenden. Ohne Modell; erzeuge() liefert gebaute Töne.

Usage:
    .venv/bin/python -m unittest tests.test_ausklang -v
"""

import importlib.util
import sys
import unittest
import unittest.mock
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "werkzeuge"))

ABHAENGIG = all(importlib.util.find_spec(m) for m in ("numpy", "soundfile"))


def _ton(*teile):
    """Folge aus (Sekunden, laut): laut ist ein Sinus mit 0,5 Amplitude, sonst Stille."""
    import numpy as np
    import qwen
    stuecke = []
    for sekunden, laut in teile:
        n = int(sekunden * qwen.SAMPLE_RATE)
        t = np.arange(n) * 2 * np.pi * 220 / qwen.SAMPLE_RATE
        stuecke.append((0.5 * np.sin(t) if laut else np.zeros(n)).astype(np.float32))
    return np.concatenate(stuecke)


SATZ = (1.0, True)
STILL_ANFANG = (0.15, False)


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen (qwen.py braucht sie)")
class Nachlauf(unittest.TestCase):
    def setUp(self):
        import qwen
        self.qwen = qwen

    def test_schnitt_in_der_pause_vor_dem_fuellwort(self):
        ton = _ton(STILL_ANFANG, SATZ, (0.40, False), (0.25, True), (0.10, False))
        aus = self.qwen.nachlauf_schneiden(ton)
        self.assertIsNotNone(aus)
        # Satzende bei 1,15 s, Schnitt NACHLAUF_SCHNITT dahinter, mitten in der Pause
        erwartet = 1.15 + self.qwen.NACHLAUF_SCHNITT
        self.assertAlmostEqual(len(aus) / self.qwen.SAMPLE_RATE, erwartet, delta=0.011)
        self.assertGreater(float(abs(aus[:int(1.1 * self.qwen.SAMPLE_RATE)]).max()), 0.4)
        self.assertEqual(float(abs(aus[-int(0.1 * self.qwen.SAMPLE_RATE):]).max()), 0.0)

    def test_kurze_pause_schneidet_in_der_mitte(self):
        ton = _ton(STILL_ANFANG, SATZ, (0.20, False), (0.25, True))
        aus = self.qwen.nachlauf_schneiden(ton)
        self.assertAlmostEqual(len(aus) / self.qwen.SAMPLE_RATE, 1.25, delta=0.011)

    def test_muster_passt_nicht(self):
        # keine Pause vor dem Füllwort
        self.assertIsNone(self.qwen.nachlauf_schneiden(_ton(STILL_ANFANG, (1.3, True))))
        # Pause zu kurz
        self.assertIsNone(self.qwen.nachlauf_schneiden(_ton(SATZ, (0.05, False), (0.25, True))))
        # „Füllwort“ zu lang: wohl Satzende nach einem Komma, ein Schnitt träfe Text
        self.assertIsNone(self.qwen.nachlauf_schneiden(_ton(SATZ, (0.3, False), (0.8, True))))
        # nur Stille
        self.assertIsNone(self.qwen.nachlauf_schneiden(_ton((0.5, False))))

    def _erzeuge(self, *toene):
        rest = list(toene)
        texte = []

        def erzeuge(text):
            texte.append(text)
            return rest.pop(0)
        return erzeuge, texte

    def test_erst_mit_fuellwort(self):
        gut = _ton(STILL_ANFANG, SATZ, (0.40, False), (0.25, True))
        erzeuge, texte = self._erzeuge(gut)
        audio, ohne = self.qwen.stueck_erzeugen(erzeuge, "Amen.")
        self.assertEqual(texte, [f"Amen. {self.qwen.NACHLAUF}"])
        self.assertFalse(ohne)
        self.assertLess(len(audio), len(gut))

    def test_neuer_versuch_dann_rueckweg(self):
        schlecht = _ton(STILL_ANFANG, (1.3, True))
        allein = _ton(SATZ)
        erzeuge, texte = self._erzeuge(schlecht, None, schlecht, allein)
        audio, ohne = self.qwen.stueck_erzeugen(erzeuge, "Amen.", nachlauf_versuche=3)
        self.assertEqual(len(texte), 4)
        self.assertEqual(texte[-1], "Amen.")
        self.assertTrue(ohne)
        self.assertIs(audio, allein)

    def test_ohne_audio_none(self):
        erzeuge, _ = self._erzeuge(None, None, None, None)
        audio, ohne = self.qwen.stueck_erzeugen(erzeuge, "Amen.", versuche=2, nachlauf_versuche=2)
        self.assertIsNone(audio)
        self.assertTrue(ohne)

    def test_schluessel_der_stuecke_kennt_den_nachlauf(self):
        # Ein Ordner *.stuecke/ von vor dem Nachlauf wird nicht übernommen, der Vorrat schon
        wav = REPO / "stimmen" / "erzaehler.wav"
        mit = self.qwen.sound_key(wav, "Text", False)
        self.assertNotEqual(self.qwen.sound_key(wav, "Text", False, nachlauf=False), mit)
        with unittest.mock.patch.object(self.qwen, "NACHLAUF", "Anders."):
            self.assertNotEqual(self.qwen.sound_key(wav, "Text", False), mit)

    def test_schluessel_kennt_die_temperatur_nur_beim_vertonen(self):
        wav = REPO / "stimmen" / "erzaehler.wav"

        def schluessel(temperatur, windows=False, **weitere):
            with unittest.mock.patch.multiple(self.qwen, TEMPERATUR=temperatur, WINDOWS=windows), \
                    unittest.mock.patch.object(self.qwen, "modell_kennung", return_value="m"):
                return self.qwen.sound_key(wav, "Text", False, **weitere)

        self.assertNotEqual(schluessel(0.5), schluessel(0.7))
        # Sprechdienst und Windows rechnen ohne sie, ihre Schlüssel bleiben
        self.assertEqual(schluessel(0.5, nachlauf=False), schluessel(0.7, nachlauf=False))
        self.assertEqual(schluessel(0.5, windows=True), schluessel(0.7, windows=True))

    def test_ausklingen_blendet_nur_das_ende_aus(self):
        ton = _ton(SATZ)
        aus = self.qwen.ausklingen(ton)
        n = int(self.qwen.AUSKLANG * self.qwen.SAMPLE_RATE)
        self.assertEqual(float(aus[-1]), 0.0)
        self.assertTrue((aus[:-n] == ton[:-n]).all())
        self.assertIsNot(aus, ton)


if __name__ == "__main__":
    unittest.main()
