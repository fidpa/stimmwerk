"""
test_core_audio_app.py - Neustart von Core Audio aus der Mac-App, an einem Ersatzprozess

Der Shell-Text aus app/Quellen/Stimmwerk/CoreAudio.swift läuft in der App als root. Hier läuft er
ohne erhöhte Rechte gegen Ersatzprozesse; statt pgrep nennt ein Skript deren PIDs. So berührt kein
Test das echte Core Audio, und er läuft auch in der CI unter Linux.

Aufruf: .venv/bin/python -m unittest tests.test_core_audio_app
"""

import re
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
QUELLE = REPO / "app" / "Quellen" / "Stimmwerk" / "CoreAudio.swift"


def befehl() -> str:
    """Der feste Text aus der Swift-Datei, zusammengesetzt wie dort."""
    text = QUELLE.read_text(encoding="utf-8")
    block = re.search(r"static let befehl = (.*?)\n\n", text, re.S).group(1)
    return "".join(re.findall(r'"([^"]*)"', block))


class Text(unittest.TestCase):
    def test_passt_unveraendert_in_den_applescript(self):
        # Ein Anführungszeichen oder Backslash beendete den Text, der als root läuft
        self.assertNotRegex(befehl(), r'["\\]')
        self.assertIn("coreaudiod", befehl())
        # SIGTERM vor SIGKILL
        self.assertLess(befehl().index("-TERM"), befehl().index("-KILL"))


class Neustart(unittest.TestCase):
    def setUp(self):
        self.ordner = Path(tempfile.mkdtemp(prefix="neustart"))
        self.addCleanup(shutil.rmtree, self.ordner, True)
        self.pids = self.ordner / "pids"
        self.pids.touch()
        self.pgrep = self.ordner / "pgrep"
        self.pgrep.write_text(f"#!/bin/sh\nfor p in $(cat '{self.pids}'); do "
                              "kill -0 $p 2>/dev/null && echo $p; done\n", encoding="utf-8")
        self.pgrep.chmod(0o755)

    def _ersatz(self, taub=False) -> subprocess.Popen:
        fang = "trap '' TERM; " if taub else ""
        prozess = subprocess.Popen(
            ["/bin/sh", "-c", f"{fang}echo bereit; while :; do sleep 0.1; done"],
            stdout=subprocess.PIPE, text=True)
        self.addCleanup(prozess.stdout.close)
        self.addCleanup(prozess.wait, 5)
        self.addCleanup(prozess.kill)
        self.assertEqual(prozess.stdout.readline(), "bereit\n")
        with open(self.pids, "a", encoding="utf-8") as datei:
            datei.write(f"{prozess.pid}\n")
        return prozess

    def _lauf(self, ersatz=()) -> int:
        text = befehl().replace("/usr/bin/pgrep -x coreaudiod", str(self.pgrep))
        text = text.replace("/bin/kill", "kill")  # fehlt in schlanken Linux-Systemen
        self.assertNotIn("coreaudiod", text)  # nie das echte
        lauf = subprocess.Popen(["/bin/sh", "-c", text])
        while lauf.poll() is None:
            for prozess in ersatz:
                prozess.poll()  # abholen, ein Zombie gälte noch als laufend
            time.sleep(0.05)
        return lauf.returncode

    def test_sigterm_genuegt(self):
        prozess = self._ersatz()
        beginn = time.monotonic()
        self.assertEqual(self._lauf([prozess]), 0)
        self.assertEqual(prozess.wait(5), -15)
        self.assertLess(time.monotonic() - beginn, 3)

    def test_taub_endet_mit_sigkill(self):
        prozess = self._ersatz(taub=True)
        self.assertEqual(self._lauf([prozess]), 0)
        self.assertEqual(prozess.wait(5), -9)

    def test_ohne_oder_mit_zwei_prozessen_kein_signal(self):
        self.assertEqual(self._lauf(), 3)
        beide = [self._ersatz(), self._ersatz()]
        self.assertEqual(self._lauf(beide), 3)
        self.assertEqual([p.poll() for p in beide], [None, None])


if __name__ == "__main__":
    unittest.main()
