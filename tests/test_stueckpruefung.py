"""
test_stueckpruefung.py - --stimme-pruefen und --pruefbefehl in qwen.py: Ein beanstandetes Stück
entsteht neu, sonst bleibt die beste Fassung. Ohne Modell; Töne und Stimmvektoren sind gebaut.

Usage:
    .venv/bin/python -m unittest tests.test_stueckpruefung -v
"""

import importlib.util
import os
import shutil
import sys
import tempfile
import types
import unittest
import unittest.mock
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "werkzeuge"))

ABHAENGIG = all(importlib.util.find_spec(m) for m in ("numpy", "soundfile"))


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen (qwen.py braucht sie)")
class BesteFassung(unittest.TestCase):
    def setUp(self):
        import qwen
        self.qwen = qwen

    def _lauf(self, *fassungen, versuche=3):
        """Fassungen sind (Name, Rang); Rang 9 ist ohne Mangel."""
        rest = list(fassungen)
        return self.qwen.beste_fassung(lambda: rest.pop(0),
                                       lambda f: ([] if f[1] == 9 else ["Mangel"], f[1]), versuche)

    def test_ohne_mangel_bleibt_es_bei_einer(self):
        self.assertEqual(self._lauf(("a", 9), ("b", 9)), (("a", 9), [], 1))

    def test_mangel_bringt_eine_neue_fassung(self):
        self.assertEqual(self._lauf(("a", 1), ("b", 9), ("c", 9)), (("b", 9), [], 2))

    def test_nach_allen_versuchen_die_beste(self):
        self.assertEqual(self._lauf(("a", 1), ("b", 3), ("c", 2), ("d", 0)), (("b", 3), ["Mangel"], 4))

    def test_ohne_audio(self):
        self.assertIsNone(self._lauf(None)[0])
        # Scheitert erst die zweite, bleibt die erste
        self.assertEqual(self._lauf(("a", 1), None)[:2], (("a", 1), ["Mangel"]))


@unittest.skipUnless(ABHAENGIG and os.name == "posix", "braucht numpy, soundfile und eine Shell")
class Lauf(unittest.TestCase):
    """main() mit einem Ersatz für das Modell: Die Tonhöhe je Fassung steht für die Stimme."""

    def setUp(self):
        import numpy as np
        import qwen
        self.np, self.qwen = np, qwen
        self.tmp = Path(tempfile.mkdtemp(prefix="stueckpruefung"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.text = self.tmp / "text.txt"
        self.text.write_text("Ein Satz.\n", encoding="utf-8")

    def _ton(self, pegel, sekunden=2.0):
        return self.np.full(int(sekunden * self.qwen.SAMPLE_RATE), pegel, self.np.float32)

    def _main(self, toene, *optionen):
        """Ein Lauf über einen Satz; liefert Exit-Code, den Pegel des Stücks und das Log."""
        import soundfile as sf
        rest = list(toene)
        self.erzeugt = 0

        def erzeugen(erzeuge, chunk):
            self.erzeugt += 1
            return rest.pop(0), False

        # Pegel 0,5 ist die Stimme der Referenz, alles andere fremd
        def vektor(model, audio):
            return self.np.array([1.0, 0.0] if abs(audio[0] - 0.5) < 0.01 else [0.9, 0.436])

        ziel = self.tmp / "aus.wav"
        argv = ["qwen.py", "--keep-breath", *optionen, str(self.text), str(ziel)]
        with unittest.mock.patch.object(sys, "argv", argv), \
                unittest.mock.patch.multiple(
                    self.qwen, WINDOWS=False, modell_laden=lambda: types.SimpleNamespace(),
                    referenz_laden=lambda m, s: (self._ton(0.5), "Referenz."),
                    stueck_erzeugen=erzeugen, stimmvektor=vektor), \
                self.assertLogs("qwen", "INFO") as log:
            rc = self.qwen.main()
        pegel = float(sf.read(ziel)[0][0]) if rc == 0 else None
        return rc, pegel, "\n".join(log.output)

    def test_vertonen_gibt_die_temperatur_an_das_modell(self):
        """Durch main(), stueck_erzeugen und synthesize_chunk bis zu model.generate."""
        aufrufe = []

        def generate(**angaben):
            aufrufe.append(angaben)
            yield types.SimpleNamespace(audio=self._ton(0.2), token_count=1)

        modell = types.SimpleNamespace(generate=generate)
        argv = ["qwen.py", "--keep-breath", str(self.text), str(self.tmp / "aus.wav")]
        with unittest.mock.patch.object(sys, "argv", argv), \
                unittest.mock.patch.multiple(
                    self.qwen, WINDOWS=False, IN_TEILEN=False, modell_laden=lambda: modell,
                    referenz_laden=lambda m, s: (self._ton(0.5), "Referenz."),
                    nachlauf_schneiden=lambda audio: audio), \
                self.assertLogs("qwen", "INFO"):
            self.assertEqual(self.qwen.main(), 0)
            # Der Sprechdienst ruft ohne Angabe auf und behält die Vorgabe des Modells
            self.qwen.synthesize_chunk(modell, "Ein Satz.", None, "Referenz.")
        self.assertEqual([a.get("temperature", "fehlt") for a in aufrufe],
                         [self.qwen.TEMPERATUR, "fehlt"])

    def _programm(self, inhalt):
        pfad = self.tmp / "pruefer.sh"
        pfad.write_text(f"#!/bin/bash\n{inhalt}\n", encoding="utf-8")
        pfad.chmod(0o755)
        return str(pfad)

    def test_ohne_option_wird_nicht_geprueft(self):
        rc, pegel, _ = self._main([self._ton(0.2), self._ton(0.5)])
        self.assertEqual((rc, self.erzeugt), (0, 1))
        self.assertAlmostEqual(pegel, 0.2, places=3)

    def test_fremde_stimme_wird_ersetzt(self):
        rc, pegel, log = self._main([self._ton(0.2), self._ton(0.5)], "--stimme-pruefen", "0.95")
        self.assertEqual((rc, self.erzeugt), (0, 2))
        self.assertAlmostEqual(pegel, 0.5, places=3)
        self.assertIn("1 Stücke ersetzt, 0 weiter auffällig", log)

    def test_kurzes_stueck_bleibt(self):
        rc, _, _ = self._main([self._ton(0.2, 1.0)], "--stimme-pruefen", "0.95")
        self.assertEqual((rc, self.erzeugt), (0, 1))

    def test_bleibt_auffaellig_und_laeuft_durch(self):
        rc, _, log = self._main([self._ton(0.2)] * 4, "--stimme-pruefen", "0.95")
        self.assertEqual((rc, self.erzeugt), (0, 4))
        self.assertIn("0 Stücke ersetzt, 1 weiter auffällig", log)

    def test_pruefbefehl_bekommt_text_und_ton(self):
        # Beanstandet beim ersten Mal; prüft dabei beide Argumente
        zaehler = self.tmp / "zaehler"
        befehl = self._programm(
            f'[[ -s "$1" && "$(cat "$2")" == "Ein Satz." ]] || exit 7\n'
            f'[[ -e "{zaehler}" ]] && exit 0\ntouch "{zaehler}"; exit 1')
        rc, pegel, log = self._main([self._ton(0.2), self._ton(0.3)], "--pruefbefehl", befehl)
        self.assertEqual((rc, self.erzeugt), (0, 2))
        self.assertAlmostEqual(pegel, 0.3, places=3)
        self.assertNotIn("gescheitert", log)

    def test_richtige_stimme_geht_dem_pruefbefehl_vor(self):
        befehl = self._programm("exit 1")
        rc, pegel, _ = self._main([self._ton(0.2), self._ton(0.5), self._ton(0.3), self._ton(0.4)],
                                  "--stimme-pruefen", "0.95", "--pruefbefehl", befehl)
        self.assertEqual((rc, self.erzeugt), (0, 4))
        self.assertAlmostEqual(pegel, 0.5, places=3)

    def test_gescheiterter_pruefbefehl_steht_im_log(self):
        rc, _, log = self._main([self._ton(0.2)], "--pruefbefehl", self._programm("exit 3"))
        self.assertEqual((rc, self.erzeugt), (0, 1))
        self.assertIn("Prüfbefehl endete mit 3", log)
        self.assertIn("Prüfbefehl 1 Mal gescheitert", log)

    def test_falsche_angaben_brechen_vorher_ab(self):
        for optionen in (["--stimme-pruefen", "95"], ["--pruefbefehl", str(self.tmp / "fehlt")]):
            with self.subTest(optionen=optionen):
                self.assertEqual(self._main([], *optionen)[0], 1)
                self.assertEqual(self.erzeugt, 0)

    def test_schluessel_der_stuecke_kennt_die_pruefung(self):
        wav = REPO / "stimmen" / "erzaehler.wav"
        ohne = self.qwen.sound_key(wav, "Text", False)
        self.assertEqual(self.qwen.sound_key(wav, "Text", False, pruefung=""), ohne)
        self.assertNotEqual(self.qwen.sound_key(wav, "Text", False, pruefung="0.95|"), ohne)


if __name__ == "__main__":
    unittest.main()
