"""
test_zeiten.py - Zeitmarken je Stück: Umrechnung in zeiten.py und die Verdrahtung in qwen.py,
ohne Modell (qwen.py lädt es nur, wenn Stücke fehlen; hier liegen alle schon bereit)

Usage:
    .venv/bin/python -m unittest tests.test_zeiten -v
"""

import hashlib
import importlib.util
import json
import shutil
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "werkzeuge"))

ABHAENGIG = all(importlib.util.find_spec(m) for m in ("numpy", "soundfile"))

ROH = {"abtastrate": 24000, "gesamt": 72000,
       "stuecke": [{"text": "Eins.", "absatzende": False, "beginn": 0, "ende": 24000},
                   {"text": "Zwei.", "absatzende": True, "beginn": 32400, "ende": 52800}]}


class Umrechnen(unittest.TestCase):
    def setUp(self):
        import zeiten
        self.z = zeiten

    def test_tempo_eins_ist_exakt(self):
        e = self.z.umrechnen(ROH, 1.0, "andacht", b"Eins. Zwei.\n")
        self.assertEqual(e["dauer"], 3.0)
        self.assertEqual([(s["beginn"], s["ende"]) for s in e["stuecke"]], [(0.0, 1.0), (1.35, 2.2)])
        self.assertEqual(e["stimme"], "andacht")
        self.assertEqual(e["pruefsumme"], hashlib.sha256(b"Eins. Zwei.\n").hexdigest())

    def test_tempo_teilt_alle_werte(self):
        e = self.z.umrechnen(ROH, 1.2, "andacht", b"")
        self.assertEqual(e["dauer"], 2.5)
        self.assertEqual([(s["beginn"], s["ende"]) for s in e["stuecke"]], [(0.0, 0.833), (1.125, 1.833)])
        self.assertEqual([s["absatzende"] for s in e["stuecke"]], [False, True])


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen (qwen.py braucht sie)")
class Verdrahtung(unittest.TestCase):
    """Jede Zeitmarke aus einem echten Lauf von main(), mit fertigen Stücken in --stuecke."""

    def test_jede_marke_samt_pausen(self):
        import numpy as np
        import qwen
        import soundfile as sf

        tmp = Path(tempfile.mkdtemp(prefix="zeiten"))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        text = tmp / "text.txt"
        text.write_text("Erster Satz. Zweiter Satz.\n\nDritter Satz.\n", encoding="utf-8")
        stuecke = tmp / "stuecke"
        stuecke.mkdir()

        stimme = "erzaehler"
        ref_text = (qwen.VOICES_DIR / f"{stimme}.txt").read_text(encoding="utf-8").strip()
        key = qwen.sound_key(qwen.VOICES_DIR / f"{stimme}.wav", ref_text, False)
        plan = [c for p in qwen.read_paragraphs(text.read_text(encoding="utf-8"))
                for c in qwen.split_paragraph(p)]
        laengen = [12000, 30000]
        self.assertEqual(plan, ["Erster Satz. Zweiter Satz.", "Dritter Satz."])
        for n, (chunk, laenge) in enumerate(zip(plan, laengen, strict=True), 1):
            sf.write(stuecke / qwen.chunk_file(n, chunk, key), np.zeros(laenge, np.float32),
                     qwen.SAMPLE_RATE, subtype="PCM_16", format="WAV")

        ziel = tmp / "zeiten.json"
        argv = ["qwen.py", "--voice", stimme, "--stuecke", str(stuecke), "--zeiten", str(ziel),
                str(text), str(tmp / "audio.wav")]
        with unittest.mock.patch.object(sys, "argv", argv):
            self.assertEqual(qwen.main(), 0)

        roh = json.loads(ziel.read_text(encoding="utf-8"))
        absatzpause = int(qwen.SAMPLE_RATE * qwen.PAUSE_PARAGRAPH)
        self.assertEqual(roh["stuecke"], [
            {"text": plan[0], "absatzende": True, "beginn": 0, "ende": 12000},
            {"text": plan[1], "absatzende": True, "beginn": 12000 + absatzpause,
             "ende": 12000 + absatzpause + 30000},
        ])
        self.assertEqual(roh["gesamt"], 12000 + 30000 + 2 * absatzpause)
        self.assertEqual(sf.info(tmp / "audio.wav").frames, roh["gesamt"])


if __name__ == "__main__":
    unittest.main()
