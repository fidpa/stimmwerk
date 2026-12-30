"""
test_windows.py - Windows mit Vulkan-Grafikkarte ohne Windows und ohne Karte prüfen: einrichten.sh
mit Attrappen (uname, cygpath, ffmpeg, ffplay, uv, Python der .venv), die Sperre, der Vertrag von
qwen_gguf.py mit einer Attrappe des übernommenen Pakets, der Dienst über TCP mit Token, die
Befehle des Hook-Skripts und modelle.py mit Revision. Läuft überall; unter Windows prüft Sperre
dabei msvcrt statt fcntl, und Einrichten entfällt dort, weil der CI-Job den echten einrichten.sh
fährt. Importiert das Paket qwen3_tts_gguf nicht: Dafür fehlen in der CI außerhalb von Windows
onnxruntime, gguf und tokenizers.

Usage:
    .venv/bin/python -m unittest tests.test_windows -v
"""

import importlib.util
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
import unittest.mock
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "werkzeuge"))
sys.path.insert(0, str(REPO / "integrationen" / "claude-code"))

ABHAENGIG = all(importlib.util.find_spec(m) for m in ("numpy", "soundfile"))
BASH = shutil.which("bash") or "/bin/bash"


def attrappe(ordner: Path, name: str, inhalt: str) -> None:
    pfad = ordner / name
    pfad.write_text("#!/bin/sh\n" + inhalt + "\n", encoding="utf-8")
    pfad.chmod(0o755)


@unittest.skipIf(sys.platform == "win32", "Attrappen als Shell-Skripte; unter Windows läuft der "
                                          "echte einrichten.sh im CI-Job")
class Einrichten(unittest.TestCase):
    """Zweig MINGW64 von einrichten.sh in einem Temp-Ordner, mit einem Python der .venv, das jeden
    Aufruf ins Log schreibt."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="einrichten"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.repo = self.tmp / "repo"
        (self.repo / "werkzeuge").mkdir(parents=True)
        for name in ("einrichten.sh", "requirements-windows.txt"):
            shutil.copy2(REPO / name, self.repo / name)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.log = self.tmp / "aufrufe.log"
        self.windir = self.tmp / "Windows"
        (self.windir / "System32").mkdir(parents=True)
        for dll in ("msvcp140.dll", "vcruntime140_1.dll"):
            (self.windir / "System32" / dll).touch()
        attrappe(self.bin, "uname", '[ "$1" = -m ] && echo x86_64 || echo MINGW64_NT-10.0-26100')
        attrappe(self.bin, "cygpath", 'eval "echo \\"\\${$#}\\""')  # letzter Parameter
        for name in ("ffmpeg", "ffplay", "pandoc"):
            attrappe(self.bin, name, "exit 0")
        # uv legt .venv/Scripts/python.exe an; jeder Aufruf davon landet im Log. Scheitern lässt
        # sich je Unterbefehl über eine Datei im Temp-Ordner
        python = (f'echo "python $*" >> "{self.log}"\n'
                  f'for a; do n="$a"; done\n'
                  f'[ -f "{self.tmp}/scheitert-$(basename "$1")-$n" ] && exit 1\n'
                  'exit 0')
        attrappe(self.bin, "uv", f'''echo "uv $*" >> "{self.log}"
if [ "$1" = venv ]; then
  for a; do ziel="$a"; done
  [ -e "$ziel" ] && exit 2  # wie uv ohne --clear
  mkdir -p "$ziel/Scripts"
  cat > "$ziel/Scripts/python.exe" <<'PY'
#!/bin/sh
{python}
PY
  chmod 755 "$ziel/Scripts/python.exe"
fi
exit 0''')

    def scheitern(self, skript: str, befehl: str) -> None:
        (self.tmp / f"scheitert-{skript}-{befehl}").touch()

    def lauf(self) -> subprocess.CompletedProcess:
        umgebung = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.tmp),
                    "SYSTEMROOT": str(self.windir)}
        return subprocess.run([BASH, str(self.repo / "einrichten.sh")], env=umgebung,
                              capture_output=True, text=True, timeout=60)

    def aufrufe(self) -> list[str]:
        return [z for z in self.log.read_text(encoding="utf-8").splitlines()
                if z.startswith("python ") and "-c" not in z.split()[:2]]

    def test_alles_da_in_der_richtigen_reihenfolge(self):
        r = self.lauf()
        self.assertEqual(r.returncode, 0, r.stderr)
        log = self.log.read_text(encoding="utf-8")
        self.assertIn("requirements-windows.txt", log)
        befehle = [z.split()[-1] for z in self.aufrufe()]
        self.assertEqual(befehle, ["llama", "geraete", "laden", "probe"])
        # Update: beendet erst den Dienst, dann ersetzt es die .venv
        self.log.unlink()
        r = self.lauf()
        self.assertEqual(r.returncode, 0, r.stderr)
        befehle = [z.split()[-1] for z in self.aufrufe()]
        self.assertEqual(befehle, ["--beenden", "llama", "geraete", "laden", "probe"])
        self.assertEqual([p.name for p in self.repo.glob(".venv*")], [".venv"])

    def test_ohne_vulkan_karte_fernbetrieb_und_keine_venv(self):
        self.scheitern("qwen_gguf.py", "geraete")
        r = self.lauf()
        self.assertEqual(r.returncode, 1)
        self.assertIn("Fernbetrieb", r.stderr)
        self.assertFalse((self.repo / ".venv").exists())

    def test_modelle_scheitern_venv_bleibt_und_meldung_nennt_nachholen(self):
        self.scheitern("modelle.py", "laden")
        r = self.lauf()
        self.assertEqual(r.returncode, 1)
        self.assertIn("modelle.py laden", r.stderr)
        self.assertTrue((self.repo / ".venv" / "Scripts" / "python.exe").exists())

    def test_ohne_ffplay(self):
        (self.bin / "ffplay").unlink()
        r = self.lauf()
        self.assertEqual(r.returncode, 1)
        self.assertIn("Gyan.FFmpeg", r.stderr)

    def test_ohne_vc_laufzeit(self):
        (self.windir / "System32" / "msvcp140.dll").unlink()
        r = self.lauf()
        self.assertEqual(r.returncode, 1)
        self.assertIn("VCRedist", r.stderr)


class Sperre(unittest.TestCase):
    """sperre.py: Ein zweiter Halter bekommt die Sperre nicht, nach freigeben schon; auch mit
    einem Deskriptor aus os.open (so nutzt sie modelle.py)."""

    def setUp(self):
        import sperre
        self.s = sperre
        self.tmp = Path(tempfile.mkdtemp(prefix="sperre"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_zweiter_halter_wartet_bis_freigabe(self):
        pfad = self.tmp / "x.lock"
        with open(pfad, "w") as a, open(pfad, "a") as b:
            self.assertTrue(self.s.versuchen(a))
            self.assertFalse(self.s.versuchen(b))
            self.s.freigeben(a)
            self.assertTrue(self.s.versuchen(b))

    def test_deskriptor(self):
        pfad = self.tmp / "y.lock"
        pfad.touch()
        fd = os.open(pfad, os.O_RDWR)
        try:
            with open(pfad, "a") as andere:
                self.assertTrue(self.s.versuchen(andere))
                self.assertFalse(self.s.versuchen(fd))
        finally:
            os.close(fd)


def paket_attrappe(config_log: list) -> dict:
    """Module qwen3_tts_gguf.* als Attrappen: TTSConfig hält nur die Felder fest."""

    class TTSConfig:
        def __init__(self, **felder):
            self.__dict__.update(felder)
            config_log.append(felder)

    inference = types.ModuleType("qwen3_tts_gguf.inference")
    inference.TTSConfig = TTSConfig
    paket = types.ModuleType("qwen3_tts_gguf")
    paket.inference = inference
    return {"qwen3_tts_gguf": paket, "qwen3_tts_gguf.inference": inference}


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen (qwen.py braucht sie)")
class RechenwegVertrag(unittest.TestCase):
    """qwen_gguf.erzeugen und qwen.synthesize_chunk unter Windows gegen einen Stream-Ersatz."""

    def setUp(self):
        import numpy as np
        import qwen
        import qwen_gguf
        self.np, self.qwen, self.g = np, qwen, qwen_gguf
        self.configs: list[dict] = []
        self.antwort = {"codes": np.zeros((50, 16)), "audio": np.full(96000, 0.5, np.float32)}
        test = self

        class Stream:
            voice = None
            abbruch = None

            def clone(self, text, language, config):
                test.sprache, test.anker = language, self.voice
                return types.SimpleNamespace(**test.antwort)

        decoder = types.SimpleNamespace(check_alive=lambda: None)
        self.modell = qwen_gguf.Modell(engine=types.SimpleNamespace(decoder=decoder),
                                       stream=Stream(), geraet="Testkarte")
        self.patches = [unittest.mock.patch.dict(sys.modules, paket_attrappe(self.configs)),
                        unittest.mock.patch.object(qwen, "WINDOWS", True)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def test_anker_je_aufruf_sprache_und_zwei_zufaellige_seeds(self):
        audio = self.qwen.synthesize_chunk(self.modell, "Hallo Welt.", "anker-a", "")
        self.assertEqual(len(audio), 96000)
        self.qwen.synthesize_chunk(self.modell, "Hallo Welt.", "anker-b", "")
        self.assertEqual(self.anker, "anker-b")
        self.assertEqual(self.sprache, "german")
        erster, zweiter = self.configs
        self.assertNotEqual(erster["seed"], zweiter["seed"])
        self.assertNotEqual(erster["seed"], erster["sub_seed"])
        self.assertEqual(erster["max_steps"], self.qwen.MIN_TOKENS)
        self.assertTrue(erster["streaming"])

    def test_grenze_ergibt_none(self):
        self.antwort["codes"] = self.np.zeros((self.qwen.MIN_TOKENS, 16))
        with self.assertLogs("qwen", "WARNING"):
            self.assertIsNone(self.qwen.synthesize_chunk(self.modell, "Hallo.", "a", ""))

    def test_ohne_ton_none(self):
        self.antwort["audio"] = None
        with self.assertLogs("qwen", "WARNING"):
            self.assertIsNone(self.qwen.synthesize_chunk(self.modell, "Hallo.", "a", ""))

    def test_fehler_wird_geworfen_nicht_none(self):
        def tot():
            raise RuntimeError("Decoder-Prozess lebt nicht mehr")
        self.modell.engine.decoder.check_alive = tot
        with self.assertRaises(RuntimeError):
            self.qwen.synthesize_chunk(self.modell, "Hallo.", "a", "")

    def test_zu_langes_stueck_wirft(self):
        with self.assertRaises(ValueError):
            self.qwen.synthesize_chunk(self.modell, "x" * 700, "a", "")

    def test_laengstes_stueck_passt_in_den_kontext(self):
        max_tokens = self.qwen.MAX_CHARS * self.qwen.TOKENS_PER_CHAR
        self.assertLessEqual(max_tokens + self.g.ERZEUGEN_RESERVE, self.g.KONTEXT)

    def test_kennung_trennt_die_stuecke_der_rechenwege(self):
        self.assertIn(self.g.MODEL_REVISION, self.qwen.modell_kennung())


class Geraetenachweis(unittest.TestCase):
    def test_schichten(self):
        import qwen_gguf
        self.assertTrue(qwen_gguf._alle_schichten("load_tensors: offloaded 29/29 layers to GPU"))
        self.assertFalse(qwen_gguf._alle_schichten("load_tensors: offloaded 20/29 layers to GPU"))

    def test_einordnen(self):
        import qwen_gguf
        self.assertIn("flüssig", qwen_gguf.einordnen(1.5))
        self.assertIn("Pausen", qwen_gguf.einordnen(0.83))
        self.assertIn("Abgeraten", qwen_gguf.einordnen(0.4))

    def test_dateiliste_vollstaendig(self):
        import qwen_gguf
        npy = [d for d in qwen_gguf.MODELL_DATEIEN if d.endswith(".npy")]
        self.assertEqual(len(qwen_gguf.MODELL_DATEIEN), 25)
        self.assertEqual(len(npy), 19)

    def test_modell_ordner_fragt_mit_den_mustern_von_modelle(self):
        # Ohne Muster meldet huggingface_hub 2.3.0 den Snapshot offline als unvollständig: Die
        # Dateiliste nennt auch LICENSE und NOTICE, die modelle.py nicht lädt (win11, 02.12.2026)
        import qwen_gguf
        gerufen = {}

        def snapshot_download(repo, **optionen):
            gerufen.update(optionen, repo=repo)
            return "C:/cache/snapshot"
        hub = types.SimpleNamespace(snapshot_download=snapshot_download)
        with unittest.mock.patch.dict(sys.modules, {"huggingface_hub": hub}):
            qwen_gguf.modell_ordner()
        self.assertEqual(gerufen["allow_patterns"], list(qwen_gguf.MODELL_DATEIEN))
        self.assertTrue(gerufen["local_files_only"])
        self.assertEqual(gerufen["revision"], qwen_gguf.MODEL_REVISION)


class AnkerCache(unittest.TestCase):
    """referenz_laden: erst rechnen und ablegen, dann aus dem Cache; ein kaputter Cache wird
    verworfen und neu gerechnet."""

    def setUp(self):
        import qwen_gguf
        self.g = qwen_gguf
        self.tmp = Path(tempfile.mkdtemp(prefix="anker"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.wav = self.tmp / "s.wav"
        self.wav.write_bytes(b"RIFF....")
        self.gerechnet = 0
        test = self

        class Anker:
            def save_json(self, pfad, light=False):
                Path(pfad).write_text('{"ok": true}', encoding="utf-8")

        class Stream:
            def set_voice(self, quelle, text=None):
                if str(quelle).endswith(".json"):
                    if json.loads(Path(quelle).read_text(encoding="utf-8")).get("ok"):
                        return "aus-cache"
                    raise ValueError("Ungültiger Stimmanker")
                test.gerechnet += 1
                return Anker()

        self.modell = qwen_gguf.Modell(engine=None, stream=Stream(), geraet="")
        self.patch = unittest.mock.patch.object(qwen_gguf, "ANKER_ORDNER", self.tmp / "anker")
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_rechnen_dann_cache_dann_kaputt(self):
        self.g.referenz_laden(self.modell, self.wav, "Text")
        self.assertEqual(self.gerechnet, 1)
        self.assertEqual(self.g.referenz_laden(self.modell, self.wav, "Text"), "aus-cache")
        self.assertEqual(self.gerechnet, 1)
        cache = next((self.tmp / "anker").glob("*.json"))
        cache.write_text('{"ok": false}', encoding="utf-8")
        with self.assertLogs("qwen", "WARNING"):
            self.g.referenz_laden(self.modell, self.wav, "Text")
        self.assertEqual(self.gerechnet, 2)
        self.assertEqual(list((self.tmp / "anker").glob("*.tmp")), [])


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class DienstUeberTcp(unittest.TestCase):
    """Der Weg von Windows (TCP auf 127.0.0.1, Adressdatei, Token, nur liefern) mit WINDOWS
    vorgetäuscht, ohne Modell."""

    def setUp(self):
        import sprechdienst
        self.s = sprechdienst
        self.tmp = tempfile.mkdtemp(prefix="sdw")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.pfad = Path(self.tmp) / "s.sock"
        self.patches = [unittest.mock.patch.object(sprechdienst, "WINDOWS", True),
                        unittest.mock.patch.dict(os.environ,
                                                 {"SPRECHDIENST_SOCKET": str(self.pfad)})]
        for p in self.patches:
            p.start()
        self.dienst = sprechdienst.Dienst(self.pfad, leerlauf=60)

        def ohne_modell():
            self.dienst.zustand = "bereit"

        self.dienst._sprecher = ohne_modell
        self.thread = threading.Thread(target=self.dienst.laufen, daemon=True)
        self.thread.start()
        frist = time.monotonic() + 5
        while not self.s._erreichbar(self.pfad) and time.monotonic() < frist:
            time.sleep(0.05)

    def tearDown(self):
        self.dienst.ende.set()
        self.thread.join(timeout=5)
        for p in self.patches:
            p.stop()

    def roh(self, zeile: str) -> dict:
        adresse = json.loads(self.s.adresse_pfad().read_text(encoding="utf-8"))
        with socket.create_connection(("127.0.0.1", adresse["port"]), timeout=5) as c:
            c.sendall(zeile.encode() + b"\n")
            return json.loads(self.s._zeile_lesen(c))

    def test_adressdatei_und_kein_unix_socket(self):
        adresse = json.loads(self.s.adresse_pfad().read_text(encoding="utf-8"))
        self.assertEqual(set(adresse), {"port", "token", "pid"})
        self.assertFalse(self.pfad.exists())
        self.assertEqual(self.s.senden({"cmd": "status"})["zustand"], "bereit")

    def test_ohne_oder_mit_falschem_token_abgewiesen(self):
        for zeile in ('{"cmd": "status"}', '{"cmd": "status", "token": "falsch"}',
                      '{"cmd": "beenden", "token": 5}'):
            antwort = self.roh(zeile)
            self.assertFalse(antwort["ok"])
            self.assertIn("Token", antwort["fehler"])
        self.assertTrue(self.thread.is_alive())

    def test_ohne_liefern_abgewiesen(self):
        antwort = self.s.senden({"cmd": "sprich", "text": "Hallo."})
        self.assertFalse(antwort["ok"])
        self.assertIn("liefern", antwort["fehler"])

    def test_liefern(self):
        import numpy as np

        def sprecher_attrappe():
            auftrag = self.dienst.auftraege.get(timeout=5)
            self.s._pcm_senden(auftrag.ziel, np.full(1000, 0.25, np.float32))
            auftrag.fertig.set()

        threading.Thread(target=sprecher_attrappe, daemon=True).start()
        ausgabe = io.BytesIO()
        self.assertEqual(self.s.empfangen({"cmd": "sprich", "text": "Größe."}, ausgabe), 0)
        self.assertEqual(len(ausgabe.getvalue()), 2000)

    def test_ende_entfernt_adressdatei(self):
        self.assertEqual(self.s.senden({"cmd": "beenden"})["ok"], True)
        self.thread.join(timeout=5)
        self.assertFalse(self.s.adresse_pfad().exists())


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class StoppSetztAbbruch(unittest.TestCase):
    def test_stopp_ohne_quelle_bricht_laufende_erzeugung_ab(self):
        import sprechdienst
        dienst = sprechdienst.Dienst(Path(tempfile.gettempdir()) / "unbenutzt.sock", 60)
        auftrag = sprechdienst.Auftrag(text="x", stimme="erzaehler", tempo=1.0, mit_atem=True,
                                       runde=0)
        dienst.aktuell = auftrag
        dienst._stoppen()
        self.assertTrue(auftrag.abbruch.is_set())


class HookSkript(unittest.TestCase):
    """kern_befehl und aufrufen unter vorgetäuschtem Windows."""

    def setUp(self):
        import claude_sprechen
        self.c = claude_sprechen
        self.patches = [unittest.mock.patch.object(claude_sprechen, "WINDOWS", True),
                        unittest.mock.patch.dict(os.environ, {})]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def test_kern_befehl_ohne_bash_mit_utf8(self):
        python = Path("C:/repo/.venv/Scripts/python.exe")
        with unittest.mock.patch.object(self.c, "kern_python", return_value=python):
            befehl = self.c.kern_befehl(["--stopp"])
        self.assertEqual(befehl[0], str(python))
        self.assertTrue(befehl[1].endswith("sprechdienst.py"))
        self.assertEqual(befehl[2:], ["--stopp"])
        self.assertEqual(os.environ.get("PYTHONUTF8"), "1")

    def test_aufrufen_schickt_utf8_ohne_fenster(self):
        gesehen = {}

        def run(befehl, **optionen):
            gesehen.update(optionen, befehl=befehl)
            return subprocess.CompletedProcess(befehl, 0, "", "")

        python = Path(sys.executable)
        with unittest.mock.patch.object(self.c, "kern_python", return_value=python), \
                unittest.mock.patch.object(self.c.subprocess, "run", run), \
                unittest.mock.patch.object(self.c.subprocess, "CREATE_NO_WINDOW", 0x08000000,
                                           create=True):
            self.assertEqual(self.c.aufrufen(["--stopp"], "Größe"), 0)
        self.assertEqual(gesehen["encoding"], "utf-8")
        self.assertEqual(gesehen["creationflags"], 0x08000000)
        self.assertNotIn("/bin/bash", gesehen["befehl"])

    def test_ohne_venv_fernbetrieb_noetig(self):
        with unittest.mock.patch.object(self.c, "kern_python", return_value=None), \
                self.assertLogs(self.c.log, "ERROR") as protokoll:
            self.assertEqual(self.c.aufrufen(["--stopp"]), 1)
        self.assertIn("einrichten.sh", protokoll.output[0])

    def test_eintragen_als_prozess(self):
        # Der einzige Test, der hook_einrichtung.py unter Windows lädt: als Programm wie von Hand,
        # mit eigenen Ordnern statt der echten settings.json
        tmp = Path(tempfile.mkdtemp(prefix="eintragen"))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        skript = REPO / "integrationen" / "claude-code" / "claude_sprechen.py"
        umgebung = {k: v for k, v in os.environ.items() if not k.startswith("SPRECHEN_")}
        umgebung.update(CLAUDE_CONFIG_DIR=str(tmp / "claude"), XDG_CONFIG_HOME=str(tmp / "xdg"),
                        XDG_RUNTIME_DIR=str(tmp / "run"), HOME=str(tmp), USERPROFILE=str(tmp))
        for zusatz, geschrieben in ((), False), (("--anwenden",), True):
            r = subprocess.run([sys.executable, "-B", str(skript), "eintragen", "--json", *zusatz],
                               capture_output=True, encoding="utf-8", timeout=60, env=umgebung)
            self.assertEqual(r.returncode, 0, r.stderr)
            ergebnis = json.loads(r.stdout)
            self.assertEqual([s["ereignis"] for s in ergebnis["schritte"]],
                             ["Stop", "UserPromptSubmit", "StopFailure"])
            self.assertEqual((tmp / "claude" / "settings.json").exists(), geschrieben)


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen (qwen.py braucht sie)")
class ModelleMitRevision(unittest.TestCase):
    def test_windows_nimmt_feste_liste_und_revision(self):
        import modelle
        import qwen
        import qwen_gguf
        with unittest.mock.patch.object(qwen, "WINDOWS", True):
            liste = modelle.modelle()
        repo, muster, revision = liste[0]
        self.assertEqual(repo, qwen_gguf.MODEL)
        self.assertEqual(revision, qwen_gguf.MODEL_REVISION)
        self.assertEqual(muster, list(qwen_gguf.MODELL_DATEIEN))
        self.assertEqual(liste[1], modelle.ATEM_MODELL)


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class ImportOhneNebenwirkung(unittest.TestCase):
    """Unter Windows lädt der Decoder-Prozess das Hauptmodul neu (spawn). Der Import von Dienst,
    qwen.py und qwen_gguf.py darf deshalb nichts starten."""

    def test_import_startet_nichts(self):
        code = ("import sys, threading; sys.path.insert(0, {!r}); "
                "import sprechdienst, qwen, qwen_gguf; "
                "print(threading.active_count())").format(str(REPO / "werkzeuge"))
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                           timeout=60, check=True)
        self.assertEqual(r.stdout.strip(), "1")


if __name__ == "__main__":
    unittest.main()
