"""
test_linux.py - Linux mit NVIDIA-Karte ohne Karte prüfen: einrichten.sh mit Attrappen für
uname, nvidia-smi, ldconfig, ffmpeg und uv in einer Kopie des Skripts, die Pfade von Dienst und
Hook-Skript unter Linux und auf dem Mac, die Wahl des Ausgabegeräts

Usage:
    .venv/bin/python -m unittest tests.test_linux -v
"""

import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
import unittest.mock
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "werkzeuge"))

ABHAENGIG = all(importlib.util.find_spec(m) for m in ("numpy", "soundfile"))
# Auf dem Mac die Bash 3.2 des Systems, wie bei Nutzern
BASH = "/bin/bash"


def attrappe(ordner: Path, name: str, inhalt: str) -> None:
    pfad = ordner / name
    pfad.write_text("#!/bin/sh\n" + inhalt + "\n", encoding="utf-8")
    pfad.chmod(0o755)


class Einrichten(unittest.TestCase):
    """einrichten.sh in einem Temp-Ordner: Es legt dort .venv an, nicht im Repo."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="einrichten"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        for name in ("einrichten.sh", "requirements.txt", "requirements-linux.txt"):
            shutil.copy2(REPO / name, self.repo / name)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.log = self.tmp / "aufrufe.log"
        # uv legt .venv mit einem Python an, das jede Probe besteht; pip-Aufrufe landen im Log
        attrappe(self.bin, "uv", f'''echo "uv $*" >> "{self.log}"
if [ "$1" = venv ]; then
  for a; do ziel="$a"; done
  mkdir -p "$ziel/bin"
  printf '#!/bin/sh\\nexit 0\\n' > "$ziel/bin/python"; chmod 755 "$ziel/bin/python"
fi
[ "$1" = pip ] && [ -f "{self.tmp}/pip_scheitert" ] && exit 1
exit 0''')
        attrappe(self.bin, "ffmpeg", "exit 0")
        attrappe(self.bin, "pandoc", "exit 0")
        self.system("Linux", "x86_64")
        self.karte("595.99.02, 8.9, 15000")
        attrappe(self.bin, "ldconfig", 'echo "libportaudio.so.2 (libc6,x86-64) => /usr/lib/x"')
        self.glibc("glibc 2.39")

    def glibc(self, ausgabe: str | None) -> None:
        attrappe(self.bin, "getconf", "exit 1" if ausgabe is None else f'echo "{ausgabe}"')

    def system(self, name: str, maschine: str) -> None:
        attrappe(self.bin, "uname", f'[ "$1" = -m ] && echo {maschine} || echo {name}')

    def karte(self, zeile: str | None) -> None:
        if zeile is None:
            (self.bin / "nvidia-smi").unlink(missing_ok=True)
        else:
            attrappe(self.bin, "nvidia-smi", f'echo "{zeile}"')

    def lauf(self) -> subprocess.CompletedProcess:
        umgebung = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.tmp)}
        return subprocess.run([BASH, str(self.repo / "einrichten.sh")], env=umgebung,
                              capture_output=True, text=True, timeout=60)

    def test_linux_mit_karte_nimmt_linux_pins_ohne_index(self):
        # Alle Pakete kommen von PyPI; ein zweiter Index (etwa der von PyTorch) ist nicht nötig
        r = self.lauf()
        self.assertEqual(r.returncode, 0, r.stderr)
        aufrufe = self.log.read_text(encoding="utf-8")
        self.assertIn("requirements-linux.txt", aufrufe)
        self.assertNotIn("extra-index-url", aufrufe)
        self.assertNotIn("index-strategy", aufrufe)

    def test_mac_ohne_index(self):
        self.system("Darwin", "arm64")
        r = self.lauf()
        self.assertEqual(r.returncode, 0, r.stderr)
        aufrufe = self.log.read_text(encoding="utf-8")
        self.assertIn("/requirements.txt", aufrufe)
        self.assertNotIn("extra-index-url", aufrufe)
        self.assertNotIn("index-strategy", aufrufe)

    def test_ohne_karte_verweist_auf_fernbetrieb(self):
        self.karte(None)
        r = self.lauf()
        self.assertEqual(r.returncode, 1)
        self.assertIn("NVIDIA-Grafikkarte", r.stderr)
        self.assertIn("Fernbetrieb", r.stderr)
        self.assertFalse((self.repo / ".venv").exists())

    def test_alter_treiber(self):
        self.karte("550.54.14, 8.9, 15000")
        r = self.lauf()
        self.assertEqual(r.returncode, 1)
        self.assertIn("550.54.14 ist zu alt", r.stderr)

    def test_alte_karte(self):
        self.karte("595.99.02, 6.1, 15000")
        r = self.lauf()
        self.assertEqual(r.returncode, 1)
        self.assertIn("Rechenfähigkeit 6.1", r.stderr)

    def test_wenig_freier_speicher_nur_hinweis(self):
        self.karte("595.99.02, 8.9, 3000")
        r = self.lauf()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("nur 3000 MiB frei", r.stderr)

    def test_alte_glibc(self):
        self.glibc("glibc 2.34")
        r = self.lauf()
        self.assertEqual(r.returncode, 1)
        self.assertIn("glibc 2.34 ist zu alt", r.stderr)

    def test_glibc_genau_an_der_grenze(self):
        self.glibc("glibc 2.35")
        self.assertEqual(self.lauf().returncode, 0)

    def test_ohne_glibc(self):
        self.glibc(None)
        r = self.lauf()
        self.assertEqual(r.returncode, 1)
        self.assertIn("musl", r.stderr)

    def test_ohne_portaudio(self):
        attrappe(self.bin, "ldconfig", 'echo "libc.so.6 (libc6,x86-64) => /lib/x"')
        r = self.lauf()
        self.assertEqual(r.returncode, 1)
        self.assertIn("libportaudio2", r.stderr)

    def test_anderes_system(self):
        self.system("Linux", "aarch64")
        r = self.lauf()
        self.assertEqual(r.returncode, 1)
        self.assertIn("Nicht unterstützt (Linux/aarch64)", r.stderr)

    def test_gescheiterte_installation_raeumt_venv_weg(self):
        (self.tmp / "pip_scheitert").touch()
        r = self.lauf()
        self.assertEqual(r.returncode, 1)
        self.assertIn("Installation scheiterte", r.stderr)
        self.assertFalse((self.repo / ".venv").exists())

    def test_falscher_aufruf(self):
        r = subprocess.run([BASH, str(self.repo / "einrichten.sh"), "x"], capture_output=True,
                           text=True, timeout=30)
        self.assertEqual(r.returncode, 2)


class Pfade(unittest.TestCase):
    """Dienst und Hook-Skript müssen denselben Socket nehmen, unter Linux auch mit
    XDG_RUNTIME_DIR in der Umgebung (die über ssh oft fehlt) unter ~/.cache."""

    def pfade(self, plattform: str, modul: str, namen: tuple[str, ...]) -> dict[str, str]:
        tmp = tempfile.mkdtemp(prefix="pfade")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        ordner = REPO / ("integrationen/claude-code" if modul == "claude_sprechen" else "werkzeuge")
        # soundfile wählt seine Bibliothek nach sys.platform; deshalb vor dem Vortäuschen laden
        vorab = "import numpy, soundfile; " if modul != "claude_sprechen" else ""
        code = (f"{vorab}import sys; sys.platform = {plattform!r}; "
                f"sys.path.insert(0, {str(ordner)!r}); import {modul} as m; "
                f"print('\\n'.join(str(getattr(m, n)) for n in {namen!r}))")
        umgebung = dict(os.environ, HOME=tmp, XDG_RUNTIME_DIR=f"{tmp}/run",
                        XDG_STATE_HOME=f"{tmp}/state")
        r = subprocess.run([sys.executable, "-c", code], env=umgebung, capture_output=True,
                           text=True, timeout=60, check=True)
        werte = r.stdout.strip().splitlines()
        return {n: w.replace(tmp, "~") for n, w in zip(namen, werte, strict=True)}

    def test_hook_skript(self):
        linux = self.pfade("linux", "claude_sprechen", ("DIENST_SOCKET",))
        mac = self.pfade("darwin", "claude_sprechen", ("DIENST_SOCKET",))
        self.assertEqual(linux["DIENST_SOCKET"], "~/.cache/stimmwerk/sprechdienst.sock")
        self.assertEqual(mac["DIENST_SOCKET"], "~/Library/Caches/stimmwerk/sprechdienst.sock")

    @unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen (qwen.py braucht sie)")
    def test_dienst_gleich_wie_hook_skript(self):
        namen = ("DEFAULT_SOCKET", "DEFAULT_LOG", "DATEI_ORDNER")
        linux = self.pfade("linux", "sprechdienst", namen)
        mac = self.pfade("darwin", "sprechdienst", namen)
        self.assertEqual(linux["DEFAULT_SOCKET"], "~/.cache/stimmwerk/sprechdienst.sock")
        self.assertEqual(linux["DEFAULT_LOG"], "~/state/stimmwerk/sprechdienst.log")
        self.assertEqual(linux["DATEI_ORDNER"], "~/.cache/stimmwerk/dateien")
        self.assertEqual(mac["DEFAULT_SOCKET"], "~/Library/Caches/stimmwerk/sprechdienst.sock")
        self.assertEqual(mac["DEFAULT_LOG"], "~/Library/Logs/stimmwerk/sprechdienst.log")
        hook = self.pfade("linux", "claude_sprechen", ("DIENST_SOCKET",))
        self.assertEqual(hook["DIENST_SOCKET"], linux["DEFAULT_SOCKET"])

    @unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen (qwen.py braucht sie)")
    def test_jit_cache_nur_unter_linux(self):
        linux = self.pfade("linux", "qwen", ("PTX_ORDNER",))
        self.assertEqual(linux["PTX_ORDNER"], "~/.cache/stimmwerk/mlx-ptx")
        code = ("import numpy, soundfile, os, sys; sys.platform = {!r}; "
                "sys.path.insert(0, {!r}); import qwen; "
                "print(os.environ.get('MLX_PTX_CACHE_DIR', '-'))")
        for plattform, erwartet in (("linux", "mlx-ptx"), ("darwin", "-")):
            umgebung = {k: v for k, v in os.environ.items() if k != "MLX_PTX_CACHE_DIR"}
            r = subprocess.run([sys.executable, "-c",
                                code.format(plattform, str(REPO / "werkzeuge"))],
                               env=umgebung, capture_output=True, text=True, timeout=60,
                               check=True)
            self.assertTrue(r.stdout.strip().endswith(erwartet), r.stdout)


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen (qwen.py braucht sie)")
class Ausgabe(unittest.TestCase):
    def setUp(self):
        import sprechdienst
        self.d = sprechdienst
        self.sd = types.SimpleNamespace(default=types.SimpleNamespace(device=(None, None)))
        tmp = tempfile.mkdtemp(prefix="ausgabe")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        patcher = unittest.mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": tmp})
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("SPRECHEN_AUSGABE", None)

    def waehlen(self, **umgebung):
        with unittest.mock.patch.dict(sys.modules, {"sounddevice": self.sd}), \
                unittest.mock.patch.dict(os.environ, umgebung):
            self.d.ausgabe_waehlen()
        return self.sd.default.device

    def test_ohne_wert_bleibt_standard(self):
        self.assertEqual(self.waehlen(), (None, None))

    def test_nummer(self):
        self.assertEqual(self.waehlen(SPRECHEN_AUSGABE="3"), (None, 3))

    def test_name(self):
        self.assertEqual(self.waehlen(SPRECHEN_AUSGABE="pipewire"), (None, "pipewire"))

    def test_aus_der_einstellungsdatei(self):
        conf = Path(os.environ["XDG_CONFIG_HOME"]) / "stimmwerk" / "sprechen.conf"
        conf.parent.mkdir(parents=True)
        conf.write_text("SPRECHEN_AUSGABE=pulse\n", encoding="utf-8")
        self.assertEqual(self.waehlen(), (None, "pulse"))


if __name__ == "__main__":
    unittest.main()
