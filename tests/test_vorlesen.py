"""
test_vorlesen.py - vorlesen.sh verliert keine fertige MP3

Läuft gegen eine Kopie des Skripts in einem eigenen Ordner. Das Python der .venv und ffmpeg sind
Attrappen, gerechnet und abgespielt wird nichts.

Aufruf: .venv/bin/python -m unittest tests.test_vorlesen
"""

import os
import shutil
import signal
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

SKRIPT = Path(__file__).resolve().parent.parent / "vorlesen.sh"

# qwen.py ... TEXT WAV: Der „Ton“ ist der Text selbst
PYTHON = """#!/bin/bash
echo "$1" >> "$AUFRUFE"
while [[ $# -gt 2 ]]; do shift; done
cp "$1" "$2"
"""
# ffmpeg ... -i WAV ... ZIEL; MODUS sagt, was beim Schreiben schiefgeht
FFMPEG = """#!/bin/bash
for a; do [[ "$vor" == -i ]] && wav="$a"; vor="$a"; done
case "$MODUS" in
    bricht-ab) printf halb > "$a"; exit 1;;
    haengt) printf halb > "$a"; touch "$BEREIT"; exec sleep 30;;
esac
cp "$wav" "$a"
"""


@unittest.skipUnless(os.name == "posix", "die Attrappen sind Shell-Skripte")
class Vorlesen(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="vorlesen"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        repo, self.texte = self.tmp / "repo", self.tmp / "texte"
        for ordner in (repo / ".venv" / "bin", repo / "stimmen", self.tmp / "bin", self.texte):
            ordner.mkdir(parents=True)
        self.skript = repo / "vorlesen.sh"
        shutil.copy(SKRIPT, self.skript)
        (repo / "stimmen" / "erzaehler.wav").touch()
        for pfad, inhalt in ((repo / ".venv" / "bin" / "python", PYTHON),
                             (self.tmp / "bin" / "ffmpeg", FFMPEG)):
            pfad.write_text(inhalt, encoding="utf-8")
            pfad.chmod(0o755)
        self.aufrufe, self.bereit = self.tmp / "aufrufe", self.tmp / "bereit"
        self.env = {"PATH": f"{self.tmp / 'bin'}:/usr/bin:/bin", "HOME": str(self.tmp),
                    "TMPDIR": str(self.tmp), "LC_ALL": "en_US.UTF-8",
                    "AUFRUFE": str(self.aufrufe), "BEREIT": str(self.bereit)}

    def _text(self, name: str, inhalt: str = "neu") -> Path:
        pfad = self.texte / name
        pfad.write_text(inhalt, encoding="utf-8")
        return pfad

    def _lauf(self, *argumente, **env) -> subprocess.CompletedProcess:
        return subprocess.run(["/bin/bash", str(self.skript), *map(str, argumente)], text=True,
                              capture_output=True, timeout=30, env={**self.env, **env})

    def _mp3s(self) -> dict[str, str]:
        return {p.name: p.read_text(encoding="utf-8")
                for p in self.texte.iterdir() if ".mp3" in p.name}

    def test_neue_mp3_ersetzt_die_alte(self):
        text = self._text("buch.txt")
        self._text("buch.mp3", "alt")
        lauf = self._lauf(text)
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        self.assertEqual(self._mp3s(), {"buch.mp3": "neu"})
        self.assertFalse((self.texte / "buch.stuecke").exists())

    def test_pruefungen_erreichen_qwen(self):
        python = self.skript.parent / ".venv" / "bin" / "python"
        python.write_text(PYTHON.replace('echo "$1"', 'echo "$*"'), encoding="utf-8")
        text = self._text("buch.txt")
        self.assertEqual(self._lauf(text).returncode, 0)
        self.assertNotIn("pruef", self.aufrufe.read_text(encoding="utf-8"))
        lauf = self._lauf("--stimme-pruefen", "0.95", "--pruefbefehl", "/ein/programm", text)
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        self.assertIn("--stimme-pruefen 0.95 --pruefbefehl /ein/programm",
                      self.aufrufe.read_text(encoding="utf-8"))

    def test_alte_mp3_bleibt_wenn_ffmpeg_abbricht(self):
        text = self._text("buch.txt")
        self._text("buch.mp3", "alt")
        lauf = self._lauf(text, MODUS="bricht-ab")
        self.assertEqual(lauf.returncode, 1)
        self.assertIn("MP3 scheiterte", lauf.stderr)
        self.assertEqual(self._mp3s(), {"buch.mp3": "alt"})

    def test_alte_mp3_bleibt_wenn_der_lauf_beendet_wird(self):
        text = self._text("buch.txt")
        self._text("buch.mp3", "alt")
        # Eigene Prozessgruppe, damit das Signal wie bei Strg+C auch ffmpeg erreicht. In einem
        # Hintergrundprozess wäre SIGINT ignoriert, deshalb SIGTERM
        lauf = subprocess.Popen(["/bin/bash", str(self.skript), str(text)],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                start_new_session=True, env={**self.env, "MODUS": "haengt"})
        ende = time.monotonic() + 10
        while not self.bereit.exists() and time.monotonic() < ende:
            time.sleep(0.02)
        self.assertEqual(len(self._mp3s()), 2)  # die alte und die angefangene
        os.killpg(lauf.pid, signal.SIGTERM)
        self.assertEqual(lauf.wait(10), 130)
        self.assertEqual(self._mp3s(), {"buch.mp3": "alt"})

    def test_zwei_eingaben_fuer_dieselbe_mp3(self):
        eins, zwei = self._text("kapitel.txt", "eins"), self._text("kapitel.text", "zwei")
        lauf = self._lauf(self._text("anfang.txt"), eins, zwei)
        self.assertEqual(lauf.returncode, 1)
        self.assertIn("kapitel.txt", lauf.stderr)
        self.assertIn("kapitel.text", lauf.stderr)
        self.assertFalse(self.aufrufe.exists(), "hat vor dem Abbruch gerechnet")
        self.assertEqual(self._mp3s(), {})

    def test_gleicher_name_bis_auf_grossbuchstaben(self):
        eins, zwei = self._text("Kapitel.txt", "eins"), self._text("kapitel.text", "zwei")
        gleich = (self.texte / "KAPITEL.TXT").exists()  # Dateisystem ohne Groß und Klein
        lauf = self._lauf(eins, zwei)
        self.assertEqual(lauf.returncode, 1 if gleich else 0, lauf.stderr)
        self.assertEqual(self._mp3s(), {} if gleich else {"Kapitel.mp3": "eins",
                                                          "kapitel.mp3": "zwei"})

    def test_erlaubte_eingaben(self):
        (self.texte / "teil2").mkdir()
        eins, zwei = self._text("kapitel.txt", "eins"), self._text("teil2/kapitel.txt", "zwei")
        # Gleicher Name in zwei Ordnern, und dieselbe Datei zweimal: nichts geht verloren
        lauf = self._lauf(eins, zwei, self.texte / "teil2" / ".." / "kapitel.txt")
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        self.assertEqual((self.texte / "kapitel.mp3").read_text(encoding="utf-8"), "eins")
        self.assertEqual((self.texte / "teil2" / "kapitel.mp3").read_text(encoding="utf-8"),
                         "zwei")


if __name__ == "__main__":
    unittest.main()
