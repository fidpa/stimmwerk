"""
test_modelle.py - modelle.py ohne Netz und ohne Hugging Face: Größen im Cache, Reste eines
abgebrochenen Downloads, Ausgabe als JSON, Fehler ohne Verbindung und bei zu wenig Platz

Usage:
    .venv/bin/python -m unittest tests.test_modelle -v
"""

import importlib.util
import io
import json
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock
from contextlib import redirect_stdout
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "werkzeuge"))

ABHAENGIG = all(importlib.util.find_spec(m) for m in ("numpy", "soundfile"))


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen (qwen.py braucht sie)")
class Modelle(unittest.TestCase):
    def setUp(self):
        import modelle
        self.m = modelle
        self.tmp = Path(tempfile.mkdtemp(prefix="modelle"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.ordner = self.tmp / "models--a--b"
        (self.ordner / "blobs").mkdir(parents=True)

    def test_groesse_samt_angefangener_dateien(self):
        (self.ordner / "blobs" / "fertig").write_bytes(b"x" * 100)
        (self.ordner / "blobs" / "halb.incomplete").write_bytes(b"x" * 30)
        self.assertEqual(self.m.geladen(self.ordner), 130)
        self.assertEqual(self.m.geladen(self.tmp / "gibt-es-nicht"), 0)

    def test_reste_eines_abbruchs_weg(self):
        (self.ordner / "blobs" / "fertig").write_bytes(b"x")
        (self.ordner / "blobs" / "halb.incomplete").write_bytes(b"x")
        self.assertEqual(self.m.reste_wegraeumen(self.ordner), 1)
        self.assertEqual([p.name for p in (self.ordner / "blobs").iterdir()], ["fertig"])

    def test_laufender_download_bleibt(self):
        # Wie huggingface_hub: blobs/ETAG.ZUFALL.incomplete, gesperrt über .locks/ORDNER/ETAG.lock
        import fcntl
        laeuft = self.ordner / "blobs" / "abc123.1f2e3d4c.incomplete"
        laeuft.write_bytes(b"x")
        verwaist = self.ordner / "blobs" / "def456.0a0b0c0d.incomplete"
        verwaist.write_bytes(b"x")
        sperren = self.tmp / ".locks" / self.ordner.name
        sperren.mkdir(parents=True)
        (sperren / "def456.lock").touch()
        with open(sperren / "abc123.lock", "w") as sperre:
            fcntl.flock(sperre, fcntl.LOCK_EX)
            self.assertEqual(self.m.reste_wegraeumen(self.ordner), 1)
        self.assertTrue(laeuft.exists())
        self.assertFalse(verwaist.exists())

    def test_zaehler_trennt_geschrieben_und_uebertragen(self):
        # Ein nachgebautes tqdm reicht: gezählt wird in der Unterklasse
        class Leiste:
            def __init__(self, *args, **kwargs):
                self.kwargs = kwargs

            def update(self, n=1):
                return None

        stand: dict = {}
        with unittest.mock.patch.dict(sys.modules, {"tqdm": type(sys)("tqdm")}):
            sys.modules["tqdm"].tqdm = Leiste
            zaehler = self.m.zaehler_klasse(stand, io.StringIO())
        zaehler(total=100, unit="B", desc="Reconstructing (1 file)").update(30)
        zaehler(total=100, unit="B", desc="Downloading bytes").update(20)
        zaehler(total=3, desc="Fetching 3 files").update(1)  # Dateien, keine Bytes
        self.assertEqual(stand, {"geschrieben": 30, "uebertragen": 20})

    def test_freier_platz_auch_fuer_einen_ordner_den_es_noch_nicht_gibt(self):
        self.assertGreater(self.m.frei(self.tmp / "noch" / "nicht" / "da"), 0)

    def test_json_je_ereignis(self):
        aus = io.StringIO()
        with redirect_stdout(aus):
            self.m.Ausgabe(True).melden("fortschritt", modell="a/b", geladen=1, gesamt=2)
        self.assertEqual(json.loads(aus.getvalue()),
                         {"ereignis": "fortschritt", "modell": "a/b", "geladen": 1, "gesamt": 2})

    def _laden(self, **ersatz) -> tuple[int, list[dict]]:
        aus = io.StringIO()
        standard = {"modelle": lambda: [("a/b", ["*.json"], "abc123")],
                    "cache_ordner": lambda repo: self.ordner,
                    "vollstaendig": lambda repo, muster, revision=None: False}
        with unittest.mock.patch.multiple(self.m, **{**standard, **ersatz}), redirect_stdout(aus):
            rc = self.m.laden(True)
        return rc, [json.loads(z) for z in aus.getvalue().splitlines()]

    def test_ohne_netz_ein_satz_und_exit_1(self):
        def kein_netz(repo, muster, revision=None):
            raise OSError("getaddrinfo failed")
        rc, ereignisse = self._laden(gesamt=kein_netz, hub_erreichbar=lambda frist=5: False)
        self.assertEqual(rc, 1)
        self.assertEqual(ereignisse[-1]["ereignis"], "fehler")
        self.assertIn("Keine Verbindung", ereignisse[-1]["meldung"])

    def test_zu_wenig_platz(self):
        rc, ereignisse = self._laden(gesamt=lambda repo, muster, revision=None: (10 ** 15, 0))
        self.assertEqual(rc, 1)
        self.assertIn("Zu wenig Platz", ereignisse[-1]["meldung"])

    def _mit_hub(self, snapshot_download, **ersatz) -> tuple[int, list[dict]]:
        hub = type(sys)("huggingface_hub")
        hub.snapshot_download = snapshot_download
        with unittest.mock.patch.dict(sys.modules, {"huggingface_hub": hub}):
            return self._laden(zaehler_klasse=lambda stand, stumm: None, **ersatz)

    def test_fortschritt_beginnt_bei_dem_was_schon_da_ist(self):
        # Kurz warten, damit die erste Meldung kommt, solange der Download noch läuft
        revisionen = []

        def holen(repo, revision, allow_patterns, tqdm_class):
            revisionen.append(revision)
            time.sleep(0.2)
        rc, ereignisse = self._mit_hub(holen, gesamt=lambda repo, muster, revision=None: (100, 60))
        self.assertEqual(rc, 0)
        self.assertEqual(revisionen, ["abc123"])  # die gepinnte Revision kommt beim Hub an
        fortschritt = [e["geladen"] for e in ereignisse if e["ereignis"] == "fortschritt"]
        self.assertEqual(fortschritt[0], 60)
        self.assertEqual(fortschritt[-1], 100)
        self.assertEqual(ereignisse[-1], {"ereignis": "fertig"})

    def test_gescheiterter_download_ein_satz(self):
        def scheitert(repo, revision, allow_patterns, tqdm_class):
            raise RuntimeError("Prüfsumme falsch")
        rc, ereignisse = self._mit_hub(scheitert, gesamt=lambda repo, muster, revision=None: (100, 0),
                                       hub_erreichbar=lambda frist=5: True)
        self.assertEqual(rc, 1)
        self.assertIn("gescheitert: Prüfsumme falsch", ereignisse[-1]["meldung"])

    def test_vollstaendig_laedt_nichts(self):
        rc, ereignisse = self._laden(vollstaendig=lambda repo, muster, revision=None: True)
        self.assertEqual(rc, 0)
        self.assertEqual(ereignisse, [{"ereignis": "fertig"}])

    def test_zweiter_lauf_gleichzeitig_wird_abgewiesen(self):
        import fcntl
        with open(self.ordner / ".stimmwerk-laden.lock", "w") as sperre:
            fcntl.flock(sperre, fcntl.LOCK_EX)
            rc, ereignisse = self._laden()
        self.assertEqual(rc, 1)
        self.assertIn("schon geladen", ereignisse[-1]["meldung"])

    def _abbruch(self, abbrechen) -> tuple[int, float]:
        """modelle.py als Programm, der Download ist nachgebaut: Ein Thread aus einem Pool wie in
        huggingface_hub arbeitet noch 30 s weiter. Exit-Code und Dauer nach abbrechen."""
        (self.tmp / "nachbau.py").write_text(NACHBAU, encoding="utf-8")
        # Ein Hintergrundjob der Shell vererbt „SIGINT ignorieren“, dann käme der Abbruch nie an
        vorher = signal.signal(signal.SIGINT, signal.default_int_handler)
        self.addCleanup(signal.signal, signal.SIGINT, vorher)
        prozess = subprocess.Popen(
            [sys.executable, "-B", str(self.tmp / "nachbau.py"), str(REPO / "werkzeuge"),
             str(self.ordner)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(prozess.stderr.close)
        self.addCleanup(prozess.stdout.close)
        self.addCleanup(prozess.wait, 5)
        self.addCleanup(prozess.kill)
        for zeile in prozess.stdout:
            if json.loads(zeile)["ereignis"] == "fortschritt":
                break
        else:
            self.fail(prozess.stderr.read())
        beginn = time.monotonic()
        abbrechen(prozess)
        try:
            rc = prozess.wait(10)
        except subprocess.TimeoutExpired:
            self.fail("der Download läuft nach dem Abbruch weiter")
        return rc, time.monotonic() - beginn

    @unittest.skipIf(sys.platform == "win32", "SIGINT geht dort nicht an einen einzelnen Prozess")
    def test_abbrechen_beendet_den_download(self):
        rc, dauer = self._abbruch(lambda p: p.send_signal(signal.SIGINT))
        self.assertEqual(rc, 130)
        self.assertLess(dauer, 5)

    @unittest.skipIf(sys.platform == "win32", "Pipes brechen dort mit einem anderen Fehler")
    def test_ende_der_app_beendet_den_download(self):
        rc, dauer = self._abbruch(lambda p: p.stdout.close())
        self.assertEqual(rc, 1)
        self.assertLess(dauer, 5)


# Läuft durch den echten Einstieg von modelle.py; ersetzt sind nur das Netz und die Modellliste
NACHBAU = """
import sys, time, types
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
werkzeuge, ordner = sys.argv[1:]
sys.path.insert(0, werkzeuge)
pool = ThreadPoolExecutor(1)

def snapshot_download(*args, **kwargs):
    return pool.submit(time.sleep, 30).result()

hub = types.ModuleType("huggingface_hub")
hub.snapshot_download = snapshot_download
hub.constants = types.SimpleNamespace(HF_HUB_CACHE=ordner)
sys.modules["huggingface_hub"] = hub
sys.modules["tqdm"] = types.ModuleType("tqdm")
sys.modules["tqdm"].tqdm = type("tqdm", (), {})
sys.argv = ["modelle.py", "laden", "--json"]
quelle = open(werkzeuge + "/modelle.py", encoding="utf-8").read()
kopf, einstieg = quelle.split('if __name__ == "__main__":')
modul = types.ModuleType("__main__")
modul.__file__ = werkzeuge + "/modelle.py"
exec(compile(kopf, "modelle.py", "exec"), modul.__dict__)
modul.modelle = lambda: [("a/b", ["*"], "abc")]
modul.cache_ordner = lambda repo: Path(ordner)
modul.gesamt = lambda repo, muster, revision=None: (100, 0)
modul.vollstaendig = lambda repo, muster, revision=None: False
exec(compile("if True:" + einstieg, "modelle.py", "exec"), modul.__dict__)
"""


if __name__ == "__main__":
    unittest.main()
