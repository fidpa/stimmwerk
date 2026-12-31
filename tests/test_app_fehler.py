"""
test_app_fehler.py - Einrichtung, Kernwahl, Beenden, Dialoge, Socket und Dämpfen der Mac-App

Übersetzt alle Quellen der App außer main.swift mit den Prüfungen aus
tests/app_fehler_pruefung.swift und tests/daempfer_pruefung.swift und startet sie neben einem
Ersatzkern: Kein Dienst, keine Kurzbefehle-App, kein Fenster auf dem Bildschirm, kein echtes Core
Audio, und das Menü entsteht nie. Kennung.home nimmt das echte Benutzerverzeichnis, HOME ändert
daran nichts; der Test übersetzt deshalb eine Kopie von Kennung.swift, die HOME folgt und kürzer wartet.
Braucht einen Mac mit swiftc; in der CI läuft der Test im Bau der App (app.yml).

Nur eine Testmethode davon braucht den Mac: lint.yml zählt die übersprungenen Tests.

Aufruf: .venv/bin/python -m unittest tests.test_app_fehler
Bilder der Einrichtung: BILDER=ORDNER davor schreibt je Schritt ein PNG dorthin.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
QUELLEN = REPO / "app" / "Quellen" / "Stimmwerk"
# Stellen in Kennung.swift und ihr Ersatz im Test: ohne die erste läse und schriebe er beim
# Betreiber, mit den übrigen dauerte er Minuten
KENNUNG_IM_TEST = {
    "let home = FileManager.default.homeDirectoryForCurrentUser":
        'let home = URL(fileURLWithPath: ProcessInfo.processInfo.environment["HOME"]!)',
    "daempfenStabil: TimeInterval = 60": "daempfenStabil: TimeInterval = 1",
    "daempfenHaengt: TimeInterval = 60": "daempfenHaengt: TimeInterval = 1",
    "daempfenNeustart: TimeInterval = 5": "daempfenNeustart: TimeInterval = 0.3",
}

# Schreibt den Aufruf nach $HOME und tut dann, was dort in verhalten steht; $N ist seine Nummer
ERSATZ = """#!/bin/bash
echo "$*" >> "$HOME/aufrufe"
N=$(grep -c '' "$HOME/aufrufe")
. "$HOME/verhalten"
"""


class Dialoge(unittest.TestCase):
    def test_jeder_dialog_aus_einem_ergebnis_geht_ueber_den_runloop(self):
        """runModal darf nur in einer Aktion des Menüs stehen (@objc) oder in einer Funktion, die
        Dialog.oeffnen aufruft; sonst steht die Hauptwarteschlange, bis der Nutzer schließt."""
        text = (QUELLEN / "Menue.swift").read_text(encoding="utf-8")
        funktionen = re.findall(r"^    ((?:@objc )?(?:private )?func (\w+)\(.*?)^    }$", text,
                                re.M | re.S)
        mit_dialog = [(name, rumpf) for rumpf, name in funktionen if "runModal()" in rumpf]
        self.assertGreater(len(mit_dialog), 3)
        for name, rumpf in mit_dialog:
            with self.subTest(funktion=name):
                if not rumpf.startswith("@objc"):
                    self.assertRegex(text, r"Dialog\.oeffnen \{\s*self\." + name + r"\(")
                # In einem Block einer Aktion wäre es wieder die Hauptwarteschlange
                davor = rumpf.split("runModal()")[0]
                self.assertNotIn("Aufruf.starten", davor)
                self.assertNotIn("{ lauf in", davor)


@unittest.skipUnless(sys.platform == "darwin", "Swift und AppKit gibt es nur auf dem Mac")
class AppFehler(unittest.TestCase):
    def test_pruefungen_in_swift(self):
        # Kurzer Ordner: Der Pfad eines Unix-Sockets darf höchstens 103 Byte lang sein
        with tempfile.TemporaryDirectory(prefix="af", dir="/tmp") as name:
            ordner = Path(name).resolve()
            kennung = (QUELLEN / "Kennung.swift").read_text(encoding="utf-8")
            for zeile, ersatz in KENNUNG_IM_TEST.items():
                self.assertEqual(kennung.count(zeile), 1, zeile)
                kennung = kennung.replace(zeile, ersatz)
            (ordner / "Kennung.swift").write_text(kennung, encoding="utf-8")
            # Das Bundle eines Programms ohne .app ist sein Ordner, dort sucht Kern.bundle; ohne
            # den Ordner des Kerns startet kein Aufruf. Der zweite Lauf hat alles für sich
            zweiter = ordner / "ton"
            for kern in (ordner, zweiter):
                (kern / "stimmwerk").mkdir(parents=True)
            for python in (ordner / "python" / "bin" / "python3",
                           ordner / "klon" / ".venv" / "bin" / "python",
                           zweiter / "python" / "bin" / "python3"):
                python.parent.mkdir(parents=True)
                python.write_text(ERSATZ, encoding="utf-8")
                python.chmod(0o755)
            programm = ordner / "pruefung"
            quellen = [p for p in sorted(QUELLEN.glob("*.swift"))
                       if p.name not in ("main.swift", "Kennung.swift")]
            self.assertGreater(len(quellen), 10)
            bau = subprocess.run(
                ["xcrun", "swiftc", "-parse-as-library", "-o", str(programm),
                 *map(str, quellen), str(ordner / "Kennung.swift"),
                 str(REPO / "tests" / "app_fehler_pruefung.swift"),
                 str(REPO / "tests" / "daempfer_pruefung.swift")],
                capture_output=True, text=True, encoding="utf-8", timeout=300)
            self.assertEqual(bau.returncode, 0, bau.stderr)
            umgebung = {"PATH": os.defpath}
            if "BILDER" in os.environ:
                umgebung["BILDER"] = os.environ["BILDER"]
            shutil.copy2(programm, zweiter)

            def starten(home: Path, *argumente: str) -> subprocess.CompletedProcess:
                return subprocess.run([str(home / programm.name), *argumente],
                                      capture_output=True, text=True, encoding="utf-8",
                                      timeout=120, env={**umgebung, "HOME": str(home)})

            # Nebeneinander, weil beide vor allem warten
            with ThreadPoolExecutor(2) as laeufe:
                ergebnisse = [laeufe.submit(starten, ordner),
                              laeufe.submit(starten, zweiter, "daempfer")]
        for ergebnis in ergebnisse:
            lauf = ergebnis.result()
            self.assertEqual(lauf.returncode, 0, lauf.stdout + lauf.stderr)
            self.assertRegex(lauf.stdout, re.compile(r"^[1-9]\d* geprüft, 0 falsch$", re.M))


if __name__ == "__main__":
    unittest.main()
