"""
test_stimmen.py - Stimmen aus stimmen/ und dem privaten Ordner (EIGENE_STIMMEN)

Ohne Modell und ohne ffmpeg: qwen.stimme_pfad, qwen.stimmen und vorlesen.sh -l gegen
Wegwerf-Ordner. Ohne numpy und soundfile (Import von qwen) wird der Python-Teil übersprungen.

Usage:
    .venv/bin/python -m unittest tests.test_stimmen -v
"""

import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "werkzeuge"))

ABHAENGIG = all(importlib.util.find_spec(m) for m in ("numpy", "soundfile"))


def _ordner(test: unittest.TestCase, *namen: str) -> Path:
    """Wegwerf-Ordner mit leeren NAME.wav und NAME.txt."""
    ordner = Path(tempfile.mkdtemp(prefix="stimmen"))
    test.addCleanup(shutil.rmtree, ordner, True)
    for name in namen:
        (ordner / f"{name}.wav").write_bytes(b"")
        (ordner / f"{name}.txt").write_text(name, encoding="utf-8")
    return ordner


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class StimmePfad(unittest.TestCase):
    def setUp(self):
        import qwen
        self.q = qwen
        self.repo = _ordner(self, "erzaehler", "doppelt")
        self.eigen = _ordner(self, "privat", "doppelt")
        for name, wert in (("VOICES_DIR", self.repo), ("EIGENE_STIMMEN", self.eigen)):
            p = unittest.mock.patch.object(qwen, name, wert)
            p.start()
            self.addCleanup(p.stop)
        p = unittest.mock.patch.object(qwen, "_DOPPELT_GEMELDET", set())
        p.start()
        self.addCleanup(p.stop)

    def test_privat_gefunden(self):
        self.assertEqual(self.q.stimme_pfad("privat"), self.eigen / "privat.wav")

    def test_repo_hat_vorrang_und_warnt_einmal(self):
        with self.assertLogs("qwen", "WARNING") as protokoll:
            self.assertEqual(self.q.stimme_pfad("doppelt"), self.repo / "doppelt.wav")
            self.q.stimme_pfad("doppelt")
        self.assertEqual(len(protokoll.records), 1)

    def test_unbekannt_zeigt_auf_stimmen(self):
        pfad = self.q.stimme_pfad("gibtsnicht")
        self.assertEqual(pfad, self.repo / "gibtsnicht.wav")
        self.assertFalse(pfad.is_file())

    def test_liste_vereinigt_ohne_doppelte(self):
        self.assertEqual(self.q.stimmen(), ["doppelt", "erzaehler", "privat"])

    def test_fehlender_privater_ordner(self):
        with unittest.mock.patch.object(self.q, "EIGENE_STIMMEN", self.eigen / "fehlt"):
            self.assertEqual(self.q.stimmen(), ["doppelt", "erzaehler"])
            self.assertEqual(self.q.stimme_pfad("privat"), self.repo / "privat.wav")

    def test_vorgabe_aus_umgebung(self):
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import qwen; "
                "print(qwen.EIGENE_STIMMEN)")
        for umgebung, erwartet in (
                ({"STIMMWERK_STIMMEN": "/x/stimmen"}, "/x/stimmen"),
                ({"STIMMWERK_STIMMEN": "", "XDG_CONFIG_HOME": "/cfg"}, "/cfg/stimmwerk/stimmen")):
            env = {k: v for k, v in os.environ.items()
                   if k not in ("STIMMWERK_STIMMEN", "XDG_CONFIG_HOME")}
            env.update(umgebung)
            aus = subprocess.run([sys.executable, "-I", "-c", code, str(REPO / "werkzeuge")],
                                 env=env, capture_output=True, text=True, check=True)
            self.assertEqual(aus.stdout.strip(), erwartet)


class VorlesenListe(unittest.TestCase):
    """vorlesen.sh -l liest beide Ordner, bevor es nach .venv oder ffmpeg fragt."""

    def _liste(self, privat: str) -> list[str]:
        env = {**os.environ, "STIMMWERK_STIMMEN": privat}
        aus = subprocess.run(["bash", str(REPO / "vorlesen.sh"), "-l"], env=env,
                             capture_output=True, text=True, check=True)
        return aus.stdout.split()

    def test_mit_privatem_ordner(self):
        eigen = _ordner(self, "zzprivat")
        namen = self._liste(str(eigen))
        self.assertIn("zzprivat", namen)
        self.assertIn("erzaehler", namen)
        self.assertEqual(namen, sorted(set(namen)))

    def test_leerer_und_fehlender_ordner_ohne_stern(self):
        leer = _ordner(self)
        for privat in (str(leer), str(leer / "fehlt")):
            namen = self._liste(privat)
            self.assertNotIn("*", namen)
            self.assertIn("erzaehler", namen)


if __name__ == "__main__":
    unittest.main()
