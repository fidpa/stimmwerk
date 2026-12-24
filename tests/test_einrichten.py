"""
test_einrichten.py - einrichten.sh ersetzt die .venv erst, wenn die neue geprüft ist

Läuft gegen eine Kopie des Skripts in einem eigenen Ordner; uname, uv und ffmpeg sind Attrappen,
installiert wird nichts.

Aufruf: .venv/bin/python -m unittest tests.test_einrichten
"""

import os
import shutil
import signal
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

SKRIPT = Path(__file__).resolve().parent.parent / "einrichten.sh"

# uv venv legt ein Python an, das die Probe besteht; uv pip tut, was UV_PIP sagt
UV = """#!/bin/bash
for a; do ziel="$a"; done
if [[ "$1" == venv ]]; then
    [[ -e "$ziel" ]] && { echo "error: .venv existiert" >&2; exit 2; }
    mkdir -p "$ziel/bin" && printf '#!/bin/sh\\nexit "${PROBE:-0}"\\n' > "$ziel/bin/python"
    chmod 755 "$ziel/bin/python"; exit
fi
case "$UV_PIP" in
    ohne-netz) echo "error: Failed to fetch" >&2; exit 1;;
    haengt) touch "$BEREIT"; exec sleep 30;;
esac
"""


@unittest.skipUnless(os.name == "posix", "Windows fährt den echten Aufruf in lint.yml")
class Einrichten(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="einrichten"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.repo, self.bin = self.tmp / "repo", self.tmp / "bin"
        self.repo.mkdir()
        self.bin.mkdir()
        shutil.copy(SKRIPT, self.repo / "einrichten.sh")
        for name, inhalt in (("uv", UV), ("ffmpeg", "#!/bin/sh\n"), ("pandoc", "#!/bin/sh\n"),
                             ("uname", '#!/bin/sh\n[ "$1" = -s ] && echo Darwin || echo arm64\n')):
            (self.bin / name).write_text(inhalt, encoding="utf-8")
            (self.bin / name).chmod(0o755)
        self.bereit = self.tmp / "bereit"
        self.env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.tmp),
                    "BEREIT": str(self.bereit)}
        self.venv = self.repo / ".venv"

    def _umgebung(self, ordner: Path, inhalt: str = "alt") -> None:
        (ordner / "bin").mkdir(parents=True)
        (ordner / "marke").write_text(inhalt, encoding="utf-8")

    def _lauf(self, **env) -> subprocess.CompletedProcess:
        return subprocess.run(["/bin/bash", str(self.repo / "einrichten.sh")], text=True,
                              capture_output=True, timeout=30, env={**self.env, **env})

    def _uebrig(self) -> list[str]:
        return sorted(p.name for p in self.repo.iterdir() if p.name.startswith(".venv"))

    def _ist_alt(self) -> bool:
        return (self.venv / "marke").is_file()

    def test_erste_einrichtung_und_update(self):
        for _ in range(2):
            lauf = self._lauf()
            self.assertEqual(lauf.returncode, 0, lauf.stderr)
            self.assertTrue((self.venv / "bin" / "python").is_file())
            self.assertEqual(self._uebrig(), [".venv"])
            (self.venv / "marke").write_text("alt", encoding="utf-8")
        self._lauf()
        self.assertFalse(self._ist_alt())

    def test_gescheitertes_update_behaelt_die_alte(self):
        for env in ({"UV_PIP": "ohne-netz"}, {"PROBE": "1"}):
            with self.subTest(env=env):
                shutil.rmtree(self.venv, ignore_errors=True)
                self._umgebung(self.venv)
                lauf = self._lauf(**env)
                self.assertEqual(lauf.returncode, 1)
                self.assertIn("bisherige Umgebung bleibt", lauf.stderr)
                self.assertTrue(self._ist_alt())
                self.assertEqual(self._uebrig(), [".venv"])

    def test_gescheiterte_erste_einrichtung_laesst_nichts_halbes(self):
        self.assertEqual(self._lauf(UV_PIP="ohne-netz").returncode, 1)
        self.assertEqual(self._uebrig(), [])

    def test_strg_c_behaelt_die_alte(self):
        self._umgebung(self.venv)
        lauf = subprocess.Popen(["/bin/bash", str(self.repo / "einrichten.sh")],
                                env={**self.env, "UV_PIP": "haengt"}, start_new_session=True,
                                # Als Hintergrundprozess einer Shell erbte bash SIGINT ignoriert
                                preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL),
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        ende = time.monotonic() + 10
        while not self.bereit.exists() and time.monotonic() < ende:
            time.sleep(0.02)
        self.assertTrue(self.bereit.exists())
        os.killpg(lauf.pid, signal.SIGINT)
        self.assertEqual(lauf.wait(10), 130)
        self.assertTrue(self._ist_alt())
        self.assertEqual(self._uebrig(), [".venv"])

    def test_nach_hartem_ende_gilt_die_beiseitegelegte(self):
        self._umgebung(self.repo / ".venv.alt")
        self._umgebung(self.venv, "halb")
        self.assertEqual(self._lauf(UV_PIP="ohne-netz").returncode, 1)
        self.assertEqual((self.venv / "marke").read_text(encoding="utf-8"), "alt")
        self.assertEqual(self._uebrig(), [".venv"])

    def test_falscher_aufruf_fasst_nichts_an(self):
        self._umgebung(self.venv)
        lauf = subprocess.run(["/bin/bash", str(self.repo / "einrichten.sh"), "x"],
                              capture_output=True, timeout=30, env=self.env)
        self.assertEqual(lauf.returncode, 2)
        self.assertTrue(self._ist_alt())


if __name__ == "__main__":
    unittest.main()
