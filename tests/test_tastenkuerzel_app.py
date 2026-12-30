"""
test_tastenkuerzel_app.py - Tastenkürzel der Mac-App: Schalter, Aufnahme, Belegtes

Übersetzt app/Quellen/Stimmwerk/Tastenkuerzel.swift mit den Prüfungen aus
tests/tastenkuerzel_pruefung.swift und startet sie. Die Anmeldung bei macOS ist dort eine Attrappe,
die Einstellungen liegen in einem eigenen Ordner. Braucht einen Mac mit swiftc; in der CI läuft der
Test deshalb im Bau der App (app.yml).

Aufruf: .venv/bin/python -m unittest tests.test_tastenkuerzel_app
"""

import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
QUELLEN = REPO / "app" / "Quellen" / "Stimmwerk"


@unittest.skipUnless(sys.platform == "darwin", "Swift und Carbon gibt es nur auf dem Mac")
class Tastenkuerzel(unittest.TestCase):
    def test_pruefungen_in_swift(self):
        with tempfile.TemporaryDirectory(prefix="tastenkuerzel") as ordner:
            programm = Path(ordner) / "pruefung"
            bau = subprocess.run(
                ["xcrun", "swiftc", "-parse-as-library", "-o", str(programm),
                 *(str(QUELLEN / f"{name}.swift") for name in ("Tastenkuerzel", "Kennung", "Texte")),
                 str(REPO / "tests" / "tastenkuerzel_pruefung.swift")],
                capture_output=True, text=True, encoding="utf-8", timeout=300)
            self.assertEqual(bau.returncode, 0, bau.stderr)
            # Mit einem Pfad als Namen bleiben die UserDefaults aus ~/Library/Preferences heraus
            lauf = subprocess.run([str(programm), str(Path(ordner) / "einstellungen")],
                                  capture_output=True, text=True, encoding="utf-8",
                                  timeout=60)
        self.assertEqual(lauf.returncode, 0, lauf.stdout + lauf.stderr)
        self.assertRegex(lauf.stdout, re.compile(r"^[1-9]\d* geprüft, 0 falsch$", re.M))


if __name__ == "__main__":
    unittest.main()
