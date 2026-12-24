"""
test_stillstand.py - der Sprechdienst steht: erkennen, neu starten, Aufträge übergeben, beenden

Der Hänger kommt aus einem Player, dessen stop_stream nicht zurückkehrt, wie am 24.12.2026 in Core
Audio. Ohne Modell und ohne Tongerät, läuft deshalb auch in der CI. Den echten Hänger prüft ein
Rauchtest über BlackHole von Hand.

Aufruf: .venv/bin/python -m unittest tests.test_stillstand
"""

import collections
import importlib.util
import json
import os
import shutil
import signal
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

ABHAENGIG = all(importlib.util.find_spec(m) for m in ("numpy", "soundfile"))

# Ein Prozess, der wie ein hängender Dienst die Sperre hält und auf nichts antwortet. Er heißt
# sprechdienst.py und läuft mit --dienst, daran erkennt ihn dienst_pid
STEHT = """
import fcntl, os, signal, sys, time
signal.signal(signal.SIGTERM, signal.SIG_IGN if sys.argv[3] == "taub" else signal.SIG_DFL)
f = open(sys.argv[2], "a+")
fcntl.flock(f, fcntl.LOCK_EX)
f.truncate(0)
f.write(str(os.getpid()))
f.flush()
print("bereit", flush=True)
time.sleep(60)
"""


def _warten_bis(bedingung, frist: float = 5.0) -> bool:
    ende = time.monotonic() + frist
    while time.monotonic() < ende:
        if bedingung():
            return True
        time.sleep(0.02)
    return False


class Basis:
    """Wie der AudioPlayer von mlx-audio, soweit Player aus mit_lautstaerke ihn braucht. haengt
    gesetzt: stop_stream kehrt erst zurück, wenn der Test es löst. ablauf merkt, was geschah."""

    def __init__(self, sample_rate=24000):
        self.sample_rate = sample_rate
        self.arrival_rate = sample_rate
        self.min_buffer_seconds = 1.5
        self.audio_buffer = collections.deque()
        self.buffer_lock = threading.Lock()
        self.drain_event = threading.Event()
        self.drain_event.set()
        self.playing = False
        self.stream = None
        self.frei = threading.Event()
        self.frei.set()
        self.ablauf = []

    def buffered_samples(self):
        return sum(map(len, self.audio_buffer))

    def start_stream(self):
        self.stream = object()
        self.drain_event.clear()
        self.playing = True

    def stop_stream(self, *, abort=False):
        self.ablauf.append(("stop_stream", self.drain_event.is_set()))
        self.frei.wait()
        self.stream = None
        self.playing = False
        self.drain_event.set()

    def flush(self):
        with self.buffer_lock:
            self.audio_buffer.clear()
        self.stop_stream(abort=True)


class MitDienst(unittest.TestCase):
    def setUp(self):
        import sprechdienst
        import stillstand
        self.s, self.st = sprechdienst, stillstand
        self.ordner = Path(tempfile.mkdtemp(prefix="still"))
        self.addCleanup(shutil.rmtree, self.ordner, True)
        self.pfad = self.ordner / "s.sock"
        for ziel, name, wert in ((sprechdienst, "LOG_ORDNER", self.ordner),
                                 (sprechdienst, "DEFAULT_LOG", self.ordner / "s.log"),
                                 (sprechdienst, "LETZTE_PCM", self.ordner / "letzte.pcm"),
                                 (sprechdienst, "FLUSH_FRIST", 0.2),
                                 (sprechdienst, "BEENDEN_STOPP", 0.3),
                                 (sprechdienst, "BEENDEN_PLAYER", 0.3),
                                 (stillstand, "RUNDE", 0.05),
                                 (stillstand, "mitschnitt", lambda _: None)):
            patch = unittest.mock.patch.object(ziel, name, wert)
            patch.start()
            self.addCleanup(patch.stop)
        self.dienst = sprechdienst.Dienst(self.pfad, 60)
        self.player = self.dienst.player = sprechdienst.mit_lautstaerke(Basis)()
        self.addCleanup(self.player.frei.set)
        self.ausstiege = []
        # Wie os._exit, soweit es die Aufsicht betrifft: Sie läuft danach nicht weiter
        self.dienst.aussteigen = lambda rc: (self.ausstiege.append(rc), self.dienst.ende.set())
        self.addCleanup(self.dienst.ende.set)

    def _anfrage(self, text="Ein Satz.", quelle="a", **mehr):
        return {"cmd": "sprich", "text": text, "stimme": "erzaehler", "tempo": 1.0,
                "quelle": quelle, **mehr}

    def _haengen(self):
        """Der Stream läuft, dann hängt ein Stopp in einem eigenen Thread und hält die
        Player-Sperre."""
        self.player.start_stream()
        self.player.frei.clear()

        def stopp():
            with self.dienst._player_sperre:
                self.player.flush()

        threading.Thread(target=stopp, daemon=True).start()
        self.assertTrue(_warten_bis(lambda: self.player.ablauf))


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class SanftesEnde(MitDienst):
    """flush lässt den Stream erst von selbst enden: Zwei Stopps zugleich hängen in Core Audio."""

    def test_flush_wartet_auf_das_eigene_ende(self):
        self.player.start_stream()
        self.player.audio_buffer.append([0.0] * 10)

        def callback():
            _warten_bis(lambda: not self.player.audio_buffer)
            self.player.playing = False
            self.player.drain_event.set()

        threading.Thread(target=callback, daemon=True).start()
        self.player.flush()
        self.assertEqual(self.player.ablauf, [("stop_stream", True)])
        self.assertIsNone(self.player.stream)

    def test_ohne_eigenes_ende_bricht_flush_nach_der_frist_ab(self):
        self.player.start_stream()
        beginn = time.monotonic()
        with self.assertLogs("sprechdienst", "INFO"):
            self.player.flush()
        self.assertEqual(self.player.ablauf, [("stop_stream", False)])
        # Einmal je Stream, nicht in flush und stop_stream
        self.assertLess(time.monotonic() - beginn, 0.38)

    def test_stopp_nach_unterlauf_wartet_ebenso(self):
        self.player.start_stream()
        self.player.playing = False  # CallbackStop ist geworfen, das Ende steht noch aus
        threading.Timer(0.05, self.player.drain_event.set).start()
        self.player.stop_stream()
        self.assertEqual(self.player.ablauf, [("stop_stream", True)])

    def test_aufrufe_nur_solange_sie_laufen(self):
        self.player.start_stream()
        self.player.drain_event.set()
        self.player.flush()
        self.assertEqual(self.player.aufrufe, {})


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class Erkennen(MitDienst):
    def test_haengender_aufruf_im_status(self):
        self.assertIsNone(self.dienst._stillstand())
        self._haengen()
        with unittest.mock.patch.object(self.st, "AUFRUF_MELDEN", 0.0):
            self.assertEqual(self.dienst._stillstand(0.0)["aufruf"], "abbrechen")
        ich, (name, _) = next(iter(self.player.aufrufe.items()))
        self.player.aufrufe[ich] = (name, time.monotonic() - 7)
        status = self.dienst._bearbeiten({"cmd": "status"})
        self.assertEqual(status["stillstand"], {"aufruf": "abbrechen", "seit_s": 7})
        self.assertTrue(status["ausgabe"]["haengt"])
        self.dienst._zustand_melden()
        inhalt = json.loads(self.dienst.zustand_datei().read_text(encoding="utf-8"))
        self.assertIn("ausgabe_gestoert", inhalt)
        self.player.frei.set()
        self.assertTrue(_warten_bis(lambda: self.dienst._stillstand() is None))
        self.assertFalse(self.dienst._bearbeiten({"cmd": "status"})["ausgabe"]["haengt"])

    def _laufend(self, **mehr):
        auftrag = self.s.Auftrag(text="x", stimme="erzaehler", tempo=1.0, mit_atem=True,
                                 runde=self.dienst.runde, **mehr)
        self.dienst.in_arbeit = auftrag
        self.dienst._fortschritt = time.monotonic() - 61
        return auftrag

    def test_auftrag_ohne_fortschritt(self):
        auftrag = self._laufend()
        self.assertEqual(self.dienst._stillstand()["aufruf"], "auftrag")
        # Der Ton läuft noch: Der Dienst hat fertig gerechnet und spricht eine lange Antwort
        self.player.letzter_block = time.monotonic()
        self.assertIsNone(self.dienst._stillstand())
        self.player.letzter_block = 0.0
        auftrag.wartet = True  # ein anderes Gerät spricht
        self.assertIsNone(self.dienst._stillstand())
        auftrag.wartet = False
        self.dienst.pause = True
        self.assertIsNone(self.dienst._stillstand())
        self.dienst.pause = False
        self.dienst.in_arbeit = None
        self.assertIsNone(self.dienst._stillstand())

    def test_tonausgabe_haengt_beim_laden(self):
        # Wie am 24.12.2026: Der Import des Players kehrt nicht zurück, weil Pa_Initialize auf
        # coreaudiod wartet. Der Dienst meldet es, startet nicht neu und lädt danach weiter
        frei = threading.Event()

        class Haengt(types.ModuleType):
            def __getattr__(self, name):
                if name != "AudioPlayer":
                    raise AttributeError(name)
                frei.wait(10)
                raise ImportError("Ende der Probe")

        self.addCleanup(frei.set)
        name = "mlx_audio.tts.audio_player"
        module = {"mlx_audio": types.ModuleType("mlx_audio"),
                  "mlx_audio.tts": types.ModuleType("mlx_audio.tts"), name: Haengt(name)}
        erholt = []
        with unittest.mock.patch.dict(sys.modules, module), \
                unittest.mock.patch.object(self.s, "WINDOWS", False), \
                unittest.mock.patch.object(self.st, "LADEN_MELDEN", 0.2), \
                unittest.mock.patch.object(self.st, "AUFRUF_FRIST", 0.1), \
                unittest.mock.patch.object(self.dienst, "_erholen", erholt.append), \
                self.assertLogs("sprechdienst", "ERROR") as protokoll:
            sprecher = threading.Thread(target=self.dienst._sprecher, daemon=True)
            sprecher.start()
            self.assertIsNone(self.dienst._stillstand())
            threading.Thread(target=self.dienst._aufsicht, daemon=True).start()
            self.assertTrue(_warten_bis(lambda: self.dienst.zustand_datei().exists()))
            status = self.dienst._bearbeiten({"cmd": "status"})
            self.assertEqual((status["zustand"], status["stillstand"]["aufruf"]),
                             ("lädt", "laden"))
            self.assertIn("ausgabe_gestoert", json.loads(
                self.dienst.zustand_datei().read_text(encoding="utf-8")))
            time.sleep(0.3)  # mehrere Runden der Aufsicht
            frei.set()
            sprecher.join(5)
            self.assertIsNone(self.dienst._stillstand())
        self.assertEqual(erholt, [])
        self.assertEqual(sum("beim Laden" in z for z in protokoll.output), 1)

    def test_gelieferter_auftrag_steht_nie(self):
        self._laufend(ziel=object())
        self.assertIsNone(self.dienst._stillstand())


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class Erholen(MitDienst):
    def setUp(self):
        super().setUp()
        self.nachfolger = []
        for ziel, name, wert in (
                (self.s, "_dienst_prozess", lambda _, leerlauf: self.nachfolger.append(leerlauf)),
                (self.st, "AUFRUF_MELDEN", 0.1), (self.st, "AUFRUF_FRIST", 0.3)):
            patch = unittest.mock.patch.object(ziel, name, wert)
            patch.start()
            self.addCleanup(patch.stop)
        # _stillstand trägt AUFRUF_MELDEN als Vorgabe, die ein Patch nicht mehr ändert
        echt = self.dienst._stillstand
        self.dienst._stillstand = lambda frist=0.1: echt(frist)

    def _aufsicht(self):
        thread = threading.Thread(target=self.dienst._aufsicht, daemon=True)
        thread.start()
        return thread

    def _annehmen(self, *anfragen):
        """Wie über den Socket, je Anfrage ein Thread: Wer die Player-Sperre braucht, hängt."""
        for anfrage in anfragen:
            nr = len(self.dienst._angenommen)
            threading.Thread(target=self.dienst._bearbeiten, args=(anfrage,), daemon=True).start()
            self.assertTrue(_warten_bis(
                lambda n=nr: len(self.dienst._angenommen) > n
                and all(a.nr for a in list(self.dienst._angenommen.values()))))

    def _uebergabe(self) -> dict:
        return json.loads(self.st.uebergabe_datei(self.pfad).read_text(encoding="utf-8"))

    def test_neustart_mit_allen_wartenden(self):
        with self.assertLogs("sprechdienst", "INFO") as protokoll:
            self._haengen()
            self.dienst.letzte_quelle = "z"
            jetzt = int(time.time() * 1000)
            # Der zweite bleibt in _abloesen an der Player-Sperre, vor der Warteschlange
            self._annehmen(self._anfrage("Eins.", "a"),
                           self._anfrage("Zwei.", "b", abloesen=jetzt),
                           self._anfrage("Drei.", "c", vorrang=True))
            self.assertEqual(self.dienst.auftraege.qsize(), 2)
            self._aufsicht().join(5)
        self.assertEqual(self.ausstiege, [self.st.AUSSTIEG_RC])
        self.assertEqual(self.nachfolger, [60])
        inhalt = self._uebergabe()
        self.assertEqual([a["text"] for a in inhalt["auftraege"]], ["Eins.", "Zwei.", "Drei."])
        self.assertEqual(inhalt["letzte_quelle"], "z")
        self.assertEqual(inhalt["erholt"]["aufruf"], "abbrechen")
        self.assertEqual(self.st.uebergabe_datei(self.pfad).stat().st_mode & 0o777, 0o600)
        self.assertEqual(sum('"grund": "uebergeben"' in z for z in protokoll.output), 3)

    def _neustart_haengt(self):
        """Der Stream geht nicht auf, und der Neustart von PortAudio kehrt nicht zurück; der
        Auftrag im Sprecher öffnet ihn unter der Player-Sperre."""
        frei = threading.Event()
        self.addCleanup(frei.set)
        sd = types.ModuleType("sounddevice")
        sd._terminate, sd._initialize = frei.wait, lambda: None

        def kaputt(_):
            raise OSError("PaErrorCode -9986")

        for patch in (unittest.mock.patch.dict(sys.modules, {"sounddevice": sd}),
                      unittest.mock.patch.object(Basis, "start_stream", kaputt),
                      unittest.mock.patch.object(self.s, "PORTAUDIO_FRIST", 0.2),
                      unittest.mock.patch.object(self.st, "AUFSICHT_WARTEN", 3.0)):
            patch.start()
            self.addCleanup(patch.stop)
        self.player.neu_starten = self.dienst._portaudio_neu
        self._laufender()
        fehler = []

        def sprecher():
            try:
                with self.dienst._player_sperre:
                    self.player.start_stream()
            except OSError as e:
                fehler.append(e)

        thread = threading.Thread(target=sprecher, daemon=True)
        thread.start()
        return thread, fehler

    def test_haengender_neustart_von_portaudio(self):
        with self.assertLogs("sprechdienst", "INFO"):
            aufsicht = self._aufsicht()
            self.assertTrue(_warten_bis(lambda: self.dienst._beaufsichtigt))
            self._neustart_haengt()
            self._annehmen(self._anfrage("Wartet.", "b"))
            aufsicht.join(5)
        self.assertEqual((self.ausstiege, self.nachfolger), ([self.st.AUSSTIEG_RC], [60]))
        inhalt = self._uebergabe()
        # Auch der Auftrag, der den Stream öffnen wollte: Er klang noch nicht
        self.assertEqual([a["text"] for a in inhalt["auftraege"]], ["Läuft.", "Wartet."])
        self.assertEqual(inhalt["erholt"]["aufruf"], "neustart")

    def test_gegenprobe_neustart_haengt_ohne_aufsicht(self):
        with self.assertLogs("sprechdienst", "INFO"):
            thread, fehler = self._neustart_haengt()
            thread.join(2)
        self.assertEqual(len(fehler), 1)  # endet als Fehler, statt zu warten
        self.assertEqual((self.ausstiege, self.nachfolger), ([], []))
        self.assertEqual(self.dienst._stillstand()["aufruf"], "neustart")

    def test_gegenprobe_ohne_aufsicht_bleibt_der_dienst_stehen(self):
        self._haengen()
        with self.assertLogs("sprechdienst", "INFO"):
            self._annehmen(self._anfrage())
        time.sleep(0.6)
        self.assertEqual((self.ausstiege, self.nachfolger), ([], []))
        self.assertIsNotNone(self.dienst._stillstand())

    def test_gestoppte_und_gelieferte_kommen_nicht_mit(self):
        with self.assertLogs("sprechdienst", "INFO"):
            self._annehmen(self._anfrage("Eins.", "a"), self._anfrage("Zwei.", "b"))
            geliefert = self.s.Auftrag(text="x", stimme="erzaehler", tempo=1.0, mit_atem=True,
                                       runde=0, ziel=object(), anfrage=self._anfrage())
            self.dienst.auftraege.put(geliefert)
            self._haengen()
            # Der Stopp kommt nicht an die Sperre, gilt aber trotzdem
            threading.Thread(target=self.dienst._stoppen, args=("a",), daemon=True).start()
            self.assertTrue(_warten_bis(lambda: "a" in self.dienst._gestoppt))
            self.assertEqual([a["text"] for a in self.dienst._offene_auftraege()], ["Zwei."])

    def test_stopp_fuer_alle_gilt_auch_an_der_sperre(self):
        with self.assertLogs("sprechdienst", "INFO"):
            self._annehmen(self._anfrage("Eins.", "a"))
            self._haengen()
            threading.Thread(target=self.dienst._stoppen, daemon=True).start()
            self.assertTrue(_warten_bis(lambda: self.dienst._stopp_alle > 0))
            self.assertEqual(self.dienst._offene_auftraege(), [])

    def _laufender(self, **mehr):
        self._annehmen(self._anfrage("Läuft.", "a", **mehr))
        self.dienst.in_arbeit = self.dienst.auftraege.get_nowait()

    def test_laufender_auftrag_einmal_wiederholt(self):
        with self.assertLogs("sprechdienst", "INFO"):
            self._laufender()
            self.assertEqual([(a["text"], a["wiederholt"])
                              for a in self.dienst._offene_auftraege()], [("Läuft.", True)])
            self._laufender(wiederholt=True)
            self.assertEqual(self.dienst._offene_auftraege(), [])

    def test_laufender_auftrag_der_schon_klang_bleibt_weg(self):
        with self.assertLogs("sprechdienst", "INFO") as protokoll:
            self._laufender()
            self.player.erster_block = (0.0, 0.0, 0.0)
            self.assertEqual(self.dienst._offene_auftraege(), [])
        self.assertIn('"grund": "abgebrochen"', protokoll.output[-1])

    def test_fortsetzung_nur_mit_ihrem_rest(self):
        self.dienst.auftraege.put(self.s.Auftrag(
            text="Der Rest.", stimme="erzaehler", tempo=1.0, mit_atem=True, runde=0,
            fortsetzung=True, plan=[("Der Rest.", True)],
            anfrage=self._anfrage("Der Anfang. Der Rest.")))
        with self.assertLogs("sprechdienst", "INFO"):
            self.assertEqual([a["text"] for a in self.dienst._offene_auftraege()], ["Der Rest."])

    def test_kommt_der_aufruf_zurueck_kein_neustart(self):
        with unittest.mock.patch.object(self.st, "mitschnitt",
                                        lambda _: self.player.frei.set() or time.sleep(0.2)), \
                self.assertLogs("sprechdienst", "INFO") as protokoll:
            self._haengen()
            thread = self._aufsicht()
            self.assertTrue(_warten_bis(lambda: any("kam doch zurück" in z
                                                    for z in protokoll.output)))
            self.dienst.ende.set()
            thread.join(5)
        self.assertEqual((self.ausstiege, self.nachfolger), ([], []))

    def test_nach_zwei_neustarts_kein_nachfolger(self):
        jetzt = time.time()
        for frueher, erwartet in (([jetzt - 700, jetzt - 100], [60]),
                                  ([jetzt - 200, jetzt - 100], [])):
            with self.subTest(erwartet=erwartet):
                self.nachfolger.clear()
                self.dienst._neustarts = frueher
                self.dienst._stillstand = lambda *_: {"aufruf": "abbrechen", "seit_s": 10}
                with self.assertLogs("sprechdienst", "WARNING"):
                    self.dienst._erholen(self.dienst._stillstand())
                self.dienst.ende.clear()
                self.assertEqual(self.nachfolger, erwartet)
                # Die Zählung geht mit, auch wenn erst der nächste Auftrag startet
                self.assertGreaterEqual(len(self._uebergabe()["neustarts"]), 2)


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class Uebernehmen(MitDienst):
    def _schreiben(self, **mehr):
        self.assertTrue(self.st.uebergeben(self.pfad, {
            "auftraege": [self._anfrage("Eins.", "a"), self._anfrage("Zwei.", "b", vorrang=True)],
            "letzte_quelle": "z", "neustarts": [1.5],
            "erholt": {"zeit_ms": 5, "aufruf": "abbrechen", "mitschnitt": ""}, **mehr}))

    def test_nachfolger_spricht_weiter(self):
        self._schreiben()
        with self.assertLogs("sprechdienst", "INFO"):
            self.dienst._uebernehmen_vom_vorgaenger()
        # Vorrang ordnet wie sonst
        self.assertEqual([a.text for a in self.dienst.auftraege.queue], ["Zwei.", "Eins."])
        self.assertEqual((self.dienst.letzte_quelle, self.dienst._neustarts), ("z", [1.5]))
        self.assertEqual(self.dienst._bearbeiten({"cmd": "status"})["erholt"]["zeit_ms"], 5)
        self.assertFalse(self.st.uebergabe_datei(self.pfad).exists())

    def test_alte_und_kaputte_uebergabe_klingt_nie(self):
        self._schreiben()
        datei = self.st.uebergabe_datei(self.pfad)
        inhalt = json.loads(datei.read_text(encoding="utf-8"))
        for text in (json.dumps({**inhalt, "zeit": time.time() - 121}), "{kaputt", "[]"):
            with self.subTest(text=text[:10]), self.assertLogs("sprechdienst", "INFO"):
                datei.write_text(text, encoding="utf-8")
                self.dienst._uebernehmen_vom_vorgaenger()
                self.assertEqual(self.dienst.auftraege.qsize(), 0)
                self.assertFalse(datei.exists())

    def test_nachfolger_wartet_auf_die_sperre(self):
        import sperre
        with open(self.pfad.with_suffix(".lock"), "a+") as halter:
            self.assertTrue(sperre.versuchen(halter))
            threading.Timer(0.3, lambda: sperre.freigeben(halter)).start()
            with unittest.mock.patch.object(self.dienst, "_sprecher", lambda: None):
                thread = threading.Thread(target=self.dienst.laufen, args=(True,), daemon=True)
                thread.start()
                self.assertTrue(_warten_bis(lambda: self.s._erreichbar(self.pfad)))
                if sys.platform != "win32":
                    self.assertEqual(self.pfad.with_suffix(".lock").read_text(), str(os.getpid()))
                self.dienst.ende.set()
                thread.join(5)


@unittest.skipUnless(ABHAENGIG and sys.platform != "win32", "numpy und soundfile fehlen")
class Beenden(MitDienst):
    def test_dienst_endet_trotz_haengender_ausgabe(self):
        with unittest.mock.patch.object(self.dienst, "_sprecher", lambda: None), \
                unittest.mock.patch.dict(os.environ, {"SPRECHDIENST_SOCKET": str(self.pfad)}), \
                self.assertLogs("sprechdienst", "INFO") as protokoll:
            thread = threading.Thread(target=self.dienst.laufen, daemon=True)
            thread.start()
            self.assertTrue(_warten_bis(lambda: self.s._erreichbar(self.pfad)))
            self._haengen()
            self.assertEqual(self.s.beenden(self.pfad), 0)
            thread.join(5)
        self.assertEqual(self.ausstiege, [0])
        self.assertTrue(any("endet ohne sie" in z for z in protokoll.output))
        self.assertFalse(self.pfad.exists())

    def _stehender(self, art: str) -> subprocess.Popen:
        skript = self.ordner / "sprechdienst.py"
        skript.write_text(STEHT, encoding="utf-8")
        prozess = subprocess.Popen([sys.executable, str(skript), "--dienst",
                                    str(self.pfad.with_suffix(".lock")), art],
                                   stdout=subprocess.PIPE, text=True)
        self.addCleanup(prozess.stdout.close)
        self.addCleanup(prozess.wait)
        self.addCleanup(prozess.kill)
        self.assertEqual(prozess.stdout.readline().strip(), "bereit")
        return prozess

    def test_ohne_antwort_sigterm_dann_sigkill(self):
        # Ohne Socket, wie ein Dienst, der ihn beim Ende entfernte und dann hängen blieb
        for art, erwartet in (("hört", signal.SIGTERM), ("taub", signal.SIGKILL)):
            with self.subTest(art=art), self.assertLogs("sprechdienst", "WARNING"), \
                    unittest.mock.patch.object(self.st, "TERM_WARTEN", 0.5):
                prozess = self._stehender(art)
                self.assertEqual(self.s.beenden(self.pfad), 0)
                self.assertEqual(prozess.wait(5), -erwartet)

    def test_fremder_prozess_bleibt_am_leben(self):
        import sperre
        fremd = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        self.addCleanup(fremd.wait)
        self.addCleanup(fremd.kill)
        with open(self.pfad.with_suffix(".lock"), "a+") as halter:
            self.assertTrue(sperre.versuchen(halter))
            halter.write(str(fremd.pid))
            halter.flush()
            with self.assertLogs("sprechdienst", "ERROR"):
                self.assertEqual(self.s.beenden(self.pfad), 1)
        self.assertIsNone(fremd.poll())

    def test_ohne_dienst_nichts_zu_tun(self):
        self.assertEqual(self.s.beenden(self.pfad), 0)


class Mitschnitt(unittest.TestCase):
    def test_eigene_alte_weg_fremde_bleiben(self):
        import stillstand
        ordner = Path(tempfile.mkdtemp(prefix="still"))
        self.addCleanup(shutil.rmtree, ordner, True)
        for name in ("haenger-20260101-000000-1.txt", "haenger-20260102-000000-1.txt",
                     "haenger-20260103-000000-1.txt", "haenger_2026-12-24_sample.txt"):
            (ordner / name).write_text("x", encoding="utf-8")
        with unittest.mock.patch.object(stillstand.sys, "platform", "linux"):
            datei = stillstand.mitschnitt(ordner)
        self.assertIn("test_eigene_alte_weg_fremde_bleiben", datei.read_text(encoding="utf-8"))
        self.assertEqual(sorted(p.name for p in ordner.iterdir()),
                         ["haenger-20260102-000000-1.txt", "haenger-20260103-000000-1.txt",
                          datei.name, "haenger_2026-12-24_sample.txt"])


if __name__ == "__main__":
    unittest.main()
