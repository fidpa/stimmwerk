"""
test_aktionen_app.py - Aktionen der Mac-App für Kurzbefehle und ihr Dienst für markierten Text

Übersetzt aus app/Quellen/Stimmwerk Aktionen, AktionenAblauf und Vorlesen mit den Prüfungen aus
tests/aktionen_pruefung.swift und startet sie neben einem Ersatzkern, mit eigenem HOME: Nichts
spricht, schaltet oder startet einen Dienst, und die Kurzbefehle-App bleibt außen vor. Braucht
einen Mac mit swiftc; in der CI läuft der Test deshalb im Bau der App (app.yml). Ob der Bau die
Aktionen in das Bundle schreibt, prüft app/bundle_pruefen.py.

Nur eine Testmethode: lint.yml zählt die übersprungenen Tests.

Aufruf: .venv/bin/python -m unittest tests.test_aktionen_app
"""

import os
import plistlib
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
QUELLEN = REPO / "app" / "Quellen" / "Stimmwerk"

# Schreibt Aufruf und stdin nach $HOME und tut dann, was dort in verhalten steht. Die beiden
# Schalterdateien stellen einen Kern nach, der stdin nicht liest oder vorher viel ausgibt
ERSATZ = """#!/bin/bash
echo "@KERN@ @ART@ $*" >> "$HOME/aufrufe"
if [ "@ART@" = sprechen ] && [ ! -e "$HOME/ungelesen" ]; then
    [ -e "$HOME/erstschreiben" ] && head -c 200000 /dev/zero | tr '\\0' x
    case "$*" in *--stopp*) ;; *) cat > "$HOME/eingabe" ;; esac
fi
. "$HOME/verhalten"
"""


@unittest.skipUnless(sys.platform == "darwin", "Swift und App Intents gibt es nur auf dem Mac")
class Aktionen(unittest.TestCase):
    def _ersatzkern(self, kern: Path, python: Path) -> None:
        for datei, art in ((kern / "sprechen.sh", "sprechen"), (python, "python")):
            datei.parent.mkdir(parents=True, exist_ok=True)
            datei.write_text(ERSATZ.replace("@KERN@", kern.name).replace("@ART@", art),
                             encoding="utf-8")
            datei.chmod(0o755)

    def test_pruefungen_in_swift(self):
        with tempfile.TemporaryDirectory(prefix="aktionen") as name:
            # Aufgelöst, weil Swift /var als /private/var kennt
            ordner = Path(name).resolve()
            programm = ordner / "pruefung"
            # Das Bundle eines Programms ohne .app ist sein Ordner, dort sucht Kern.bundle
            self._ersatzkern(ordner / "stimmwerk", ordner / "python" / "bin" / "python3")
            self._ersatzkern(ordner / "klon", ordner / "klon" / ".venv" / "bin" / "python")
            bau = subprocess.run(
                ["xcrun", "swiftc", "-parse-as-library", "-o", str(programm),
                 *(str(QUELLEN / f"{datei}.swift") for datei in
                   ("Aktionen", "AktionenAblauf", "Beenden", "Kern", "Kennung", "Texte",
                    "Vorlesen")),
                 str(REPO / "tests" / "aktionen_pruefung.swift")],
                capture_output=True, text=True, encoding="utf-8", timeout=300)
            self.assertEqual(bau.returncode, 0, bau.stderr)
            dienst = plistlib.loads((REPO / "app" / "Info.plist").read_bytes())["NSServices"][0]
            lauf = subprocess.run([str(programm)], capture_output=True, text=True,
                                  encoding="utf-8", timeout=120,
                                  env={"PATH": os.defpath, "HOME": str(ordner),
                                       "DIENST": dienst["NSMessage"]})
        self.assertEqual(lauf.returncode, 0, lauf.stdout + lauf.stderr)
        self.assertRegex(lauf.stdout, re.compile(r"^[1-9]\d* geprüft, 0 falsch$", re.M))


if __name__ == "__main__":
    unittest.main()
