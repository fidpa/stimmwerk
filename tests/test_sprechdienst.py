"""
test_sprechdienst.py - Satzteilung und Protokoll des Sprechdienstes, ohne Modell

Die Sprachausgabe selbst bleibt aussen vor: Sie braucht MLX, eine GPU und rund 3 GB
Modelle. Geprueft wird, wie der Text in Stuecke zerfaellt und wie der Dienst ueber den
Socket antwortet. Dafuer ersetzt der Test den Sprecher-Thread durch einen, der nichts
laedt. Ohne numpy und soundfile (CI-Lauf nur mit PyMuPDF) wird der Test uebersprungen.

Usage:
    .venv/bin/python -m unittest discover -s tests -v
"""

import contextlib
import importlib.util
import io
import json
import os
import shutil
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


def _mp3() -> bool:
    if not ABHAENGIG:
        return False
    import soundfile
    return "MPEG_LAYER_III" in soundfile.available_subtypes("MP3")


MP3 = _mp3()


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class Stuecke(unittest.TestCase):
    def setUp(self):
        import sprechdienst
        self.s = sprechdienst

    def test_kurze_saetze_werden_zusammengefasst(self):
        plan = self.s.stuecke("Ja. Gut. Das ist ein Satz, der lang genug ist, um allein zu stehen.")
        self.assertEqual(plan, [("Ja. Gut. Das ist ein Satz, der lang genug ist, um allein zu stehen.",
                                 True)])

    def test_lange_saetze_bleiben_getrennt(self):
        a = "Der erste Satz ist lang genug, um ein eigenes Stück zu bilden."
        b = "Der zweite Satz ist ebenfalls lang genug für ein eigenes Stück."
        self.assertEqual(self.s.stuecke(f"{a} {b}"), [(a, False), (b, True)])

    def test_kurzer_schlusssatz_haengt_am_vorigen(self):
        a = "Der erste Satz ist lang genug, um ein eigenes Stück zu bilden."
        b = "Der zweite Satz ist ebenfalls lang genug für ein eigenes Stück."
        self.assertEqual(self.s.stuecke(f"{a} {b} Soll ich das vorbereiten?"),
                         [(a, False), (f"{b} Soll ich das vorbereiten?", True)])

    def test_absaetze_markieren_ihr_ende(self):
        plan = self.s.stuecke("Erster Absatz.\n\nZweiter Absatz.")
        self.assertEqual(plan, [("Erster Absatz.", True), ("Zweiter Absatz.", True)])

    def test_ordnungszahl_teilt_den_satz_nicht(self):
        satz = ("Der Termin, über den wir gestern gesprochen haben, ist am 26. November "
                "um zehn Uhr im großen Raum im dritten Stock.")
        self.assertEqual(self.s.stuecke(satz), [(satz, True)])

    def test_nur_leerraum_ergibt_nichts(self):
        self.assertEqual(self.s.stuecke(""), [])
        self.assertEqual(self.s.stuecke("  \n\n  "), [])
        self.assertEqual(self.s.stuecke("Ja."), [("Ja.", True)])

    def test_ueberlange_saetze_werden_geteilt(self):
        satz = ", ".join(["ein Glied der Aufzählung"] * 40) + "."
        plan = self.s.stuecke(satz)
        self.assertGreater(len(plan), 1)
        self.assertTrue(all(len(t) <= self.s.qwen.MAX_CHARS for t, _ in plan))


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class Nachbearbeitung(unittest.TestCase):
    def setUp(self):
        import sprechdienst
        self.s = sprechdienst

    def test_neutral_ohne_filter(self):
        self.assertEqual(self.s.filterkette(1.0), "")

    def test_filterkette(self):
        self.assertEqual(self.s.filterkette(1.1), "atempo=1.1")

    def test_ohne_anhebung_unveraendert(self):
        import numpy as np
        ton = np.linspace(-1, 1, 1000, dtype=np.float32)
        self.assertIs(self.s.anheben(ton, 0.0), ton)

    def test_lauter_hebt_an_und_begrenzt_spitzen(self):
        # Ohne ffmpeg: Die App spricht ohne Homebrew so laut wie der Klon
        import numpy as np
        rate = self.s.qwen.SAMPLE_RATE
        t = np.arange(rate) / rate
        leise = (0.3 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
        with unittest.mock.patch.dict(os.environ, {"PATH": ""}):
            laut = self.s.nachbearbeiten(leise, 1.0, 12.0)
        grenze = 10 ** (self.s.LIMIT_DB / 20)
        self.assertEqual(len(laut), len(leise))
        self.assertGreater(np.sqrt(np.mean(laut ** 2)), 2 * np.sqrt(np.mean(leise ** 2)))
        self.assertLessEqual(np.max(np.abs(laut)), grenze + 1e-6)

    def test_leise_stelle_bekommt_die_volle_anhebung(self):
        # Der Limiter senkt nur um eine Spitze herum ab: eine Sekunde danach gilt wieder +6 dB
        import numpy as np
        rate = self.s.qwen.SAMPLE_RATE
        ton = np.full(2 * rate, 0.1, dtype=np.float32)
        ton[100] = 0.99
        laut = self.s.anheben(ton, 6.0)
        self.assertLessEqual(np.max(np.abs(laut)), 10 ** (self.s.LIMIT_DB / 20) + 1e-6)
        self.assertAlmostEqual(float(laut[rate]), 0.1 * 10 ** (6 / 20), places=4)

    def test_negativ_macht_leiser(self):
        import numpy as np
        ton = np.full(1000, 0.5, np.float32)
        self.assertTrue(np.allclose(self.s.anheben(ton, -6.0), 0.5 * 10 ** (-6 / 20)))

    def test_lautheit_nach_ebu_r128(self):
        # Ein Sinus mit 997 Hz und Vollausschlag hat in Mono -3,01 LUFS (ITU-R BS.1770)
        import numpy as np
        for rate in (24000, 48000):
            sinus = np.sin(2 * np.pi * 997 * np.arange(2 * rate) / rate)
            for db in (0, -20):
                wert = self.s.lautheit((sinus * 10 ** (db / 20)).astype(np.float32), rate)
                self.assertAlmostEqual(wert, db - 3.01, delta=0.1)
            # Stille zählt nicht mit, tiefes Brummen kaum
            mit_stille = np.concatenate([sinus * 0.1, np.zeros(3 * rate)])
            self.assertAlmostEqual(self.s.lautheit(mit_stille, rate), -23.0, delta=0.6)
            brummen = np.sin(2 * np.pi * 20 * np.arange(2 * rate) / rate)
            self.assertLess(self.s.lautheit(brummen, rate), -12)
        self.assertIsNone(self.s.lautheit(np.zeros(24000, np.float32)))
        self.assertIsNone(self.s.lautheit(np.zeros(0, np.float32)))
        self.assertIsNotNone(self.s.lautheit(np.full(2400, 0.5, np.float32)))

    def test_tempo_ohne_ffmpeg_ueber_wsola_und_meldet_es(self):
        import numpy as np
        ton = np.zeros(2400, dtype=np.float32)
        with unittest.mock.patch.dict(os.environ, {"PATH": ""}), \
                unittest.mock.patch.object(self.s, "_tempo_gemeldet", False), \
                self.assertLogs("sprechdienst", "WARNING"):
            self.assertEqual(len(self.s.nachbearbeiten(ton, 1.2, 0.0)), 2000)

    def test_wsola_haelt_tonhoehe_und_pegel(self):
        # Ein Sinus von 180 Hz bleibt 180 Hz und so laut wie vorher, die Länge folgt dem Tempo
        import numpy as np
        rate = self.s.qwen.SAMPLE_RATE
        t = np.arange(3 * rate) / rate
        ton = (0.5 * np.sin(2 * np.pi * 180 * t)).astype(np.float32)
        for tempo in (0.8, 1.1, 1.2, 1.5):
            schnell = self.s.wsola(ton, tempo)
            self.assertEqual(len(schnell), round(len(ton) / tempo))
            spektrum = np.abs(np.fft.rfft(schnell))
            frequenz = np.fft.rfftfreq(len(schnell), 1 / rate)[np.argmax(spektrum)]
            self.assertAlmostEqual(frequenz, 180, delta=1)
            mitte = schnell[rate // 2:-rate // 2]
            self.assertAlmostEqual(float(np.sqrt(np.mean(mitte ** 2))), 0.5 / np.sqrt(2),
                                   delta=0.01)
        self.assertIs(self.s.wsola(ton, 1.0), ton)
        self.assertEqual(len(self.s.wsola(ton[:10], 1.2)), 8)  # kürzer als ein Rahmen


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class StoppJeQuelle(unittest.TestCase):
    """Ohne Socket und Modell: Dienst direkt, Auftraege von Hand in die Warteschlange."""

    def setUp(self):
        import sprechdienst
        self.s = sprechdienst
        self.dienst = sprechdienst.Dienst(Path(tempfile.gettempdir()) / "unbenutzt.sock", 60)

    def _auftrag(self, quelle: str):
        a = self.s.Auftrag(text="Hallo.", stimme="erzaehler", tempo=1.0, mit_atem=False,
                           runde=self.dienst.runde, quelle=quelle)
        self.dienst.auftraege.put(a)
        return a

    def test_stopp_mit_quelle_trifft_nur_diese(self):
        a, b = self._auftrag("sitzung-a"), self._auftrag("sitzung-b")
        self.dienst.aktuell = self.s.Auftrag(text="x", stimme="erzaehler", tempo=1.0,
                                             mit_atem=False, runde=self.dienst.runde,
                                             quelle="sitzung-b")
        self.dienst._stoppen("sitzung-a")
        self.assertTrue(a.vorbei(self.dienst.runde))
        self.assertFalse(b.vorbei(self.dienst.runde))
        self.assertFalse(self.dienst.aktuell.vorbei(self.dienst.runde))

    def test_stopp_mit_quelle_bricht_laufenden_auftrag_ab(self):
        laufend = self.s.Auftrag(text="x", stimme="erzaehler", tempo=1.0, mit_atem=False,
                                 runde=self.dienst.runde, quelle="sitzung-a")
        self.dienst.aktuell = laufend
        self.dienst._stoppen("sitzung-a")
        self.assertTrue(laufend.vorbei(self.dienst.runde))

    def test_stopp_zwischen_entnahme_und_uebernahme_greift(self):
        # Der Sprecher hat den Auftrag schon aus der Warteschlange genommen, ihn aber noch
        # nicht als aktuell gesetzt: Der Stopp findet ihn an keiner der beiden Stellen
        a = self._auftrag("sitzung-a")
        self.assertIs(self.dienst.auftraege.get_nowait(), a)
        self.dienst._stoppen("sitzung-a")
        self.assertFalse(self.dienst._uebernehmen(a))
        self.assertTrue(a.fertig.is_set())
        self.assertIsNone(self.dienst.aktuell)
        self.assertEqual(a.ergebnis, {"abgebrochen": True})

    def test_auftrag_nach_dem_stopp_laeuft(self):
        self.dienst._stoppen("sitzung-a")
        b = self._auftrag("sitzung-a")
        self.assertTrue(self.dienst._uebernehmen(self.dienst.auftraege.get_nowait()))
        self.assertIs(self.dienst.aktuell, b)

    def test_ansage_nur_beim_wechsel_der_quelle(self):
        a = self.s.Auftrag(text="Fertig.", stimme="erzaehler", tempo=1.0, mit_atem=False,
                           runde=0, quelle="sitzung-a", ansage="Aus Notizen.")
        self.assertEqual(self.s.text_mit_ansage(a, "sitzung-b"), "Aus Notizen. Fertig.")
        self.assertEqual(self.s.text_mit_ansage(a, "sitzung-a"), "Fertig.")
        self.assertEqual(self.s.text_mit_ansage(a, ""), "Fertig.")  # erster Auftrag

    def _laufend(self, quelle: str):
        self.dienst.aktuell = self.s.Auftrag(text="x", stimme="erzaehler", tempo=1.0,
                                             mit_atem=False, runde=self.dienst.runde,
                                             quelle=quelle)
        return self.dienst.aktuell

    def test_sonst_aktuell_trifft_die_laufende_fremde_ausgabe(self):
        # Ein Stoppwort im Fenster mit dem Fokus, gesprochen hat eine andere Sitzung
        wartend, laufend = self._auftrag("sitzung-b"), self._laufend("sitzung-b")
        self.assertEqual(self.dienst._stoppen("sitzung-a", sonst_aktuell=True), "aktuell")
        self.assertTrue(laufend.vorbei(self.dienst.runde))
        self.assertFalse(wartend.vorbei(self.dienst.runde))

    def test_sonst_aktuell_nur_ohne_eigene_ausgabe(self):
        laufend = self._laufend("sitzung-b")
        eigen = self._auftrag("sitzung-a")
        self.assertEqual(self.dienst._stoppen("sitzung-a", sonst_aktuell=True), "eigene")
        self.assertTrue(eigen.vorbei(self.dienst.runde))
        self.assertFalse(laufend.vorbei(self.dienst.runde))
        self._laufend("sitzung-a")
        self.assertEqual(self.dienst._stoppen("sitzung-a", sonst_aktuell=True), "eigene")

    def test_sonst_aktuell_trifft_keinen_gelieferten_auftrag(self):
        # Geliefert wird oft die nächste Antwort, die am Gerät noch auf die Sperre wartet
        laufend = self._laufend("sitzung-b")
        laufend.ziel = unittest.mock.Mock()
        self.assertEqual(self.dienst._stoppen("sitzung-a", sonst_aktuell=True), "nichts")
        self.assertFalse(laufend.vorbei(self.dienst.runde))
        laufend.ziel.shutdown.assert_not_called()

    def test_ohne_sonst_aktuell_bleibt_die_fremde_ausgabe(self):
        laufend = self._laufend("sitzung-b")
        self.assertEqual(self.dienst._stoppen("sitzung-a"), "nichts")
        self.assertFalse(laufend.vorbei(self.dienst.runde))
        self.dienst.aktuell = None
        self.assertEqual(self.dienst._stoppen("sitzung-a", sonst_aktuell=True), "nichts")

    def test_stopp_antwortet_mit_dem_treffer(self):
        self._laufend("sitzung-b")
        antwort = self.dienst._bearbeiten({"cmd": "stopp", "quelle": "sitzung-a",
                                           "sonst_aktuell": True})
        self.assertEqual(antwort, {"ok": True, "getroffen": "aktuell"})
        self.assertFalse(self.dienst._bearbeiten({"cmd": "stopp", "sonst_aktuell": "ja"})["ok"])

    def test_stopp_ohne_quelle_trifft_alle(self):
        a, b = self._auftrag("sitzung-a"), self._auftrag("")
        self.assertEqual(self.dienst._stoppen(), "alle")
        self.assertTrue(a.vorbei(self.dienst.runde))
        self.assertTrue(b.vorbei(self.dienst.runde))
        self.assertEqual(self.dienst.auftraege.qsize(), 0)


MLX_AUDIO = ABHAENGIG and all(importlib.util.find_spec(m) for m in ("mlx_audio", "sounddevice"))


def echter_player() -> type:
    """Der AudioPlayer von mlx-audio, ohne Core Audio zu berühren. Dessen Modul importiert
    sounddevice, und das ruft dabei Pa_Initialize auf: Hängt coreaudiod, kehrt der Import nie
    zurück, und jeder Lauf der Suite meldet dort einen weiteren Client an, neben dem Dienst, der
    gerade spricht. Die Attrappe hat kein OutputStream, ein Zugriff auf ein Gerät fällt so auf."""
    import mlx_audio.tts  # noqa: F401  (vor dem Ersatz: patch.dict nähme das Paket sonst mit)

    sd = types.ModuleType("sounddevice")
    sd.CallbackStop = type("CallbackStop", (Exception,), {})
    name = "mlx_audio.tts.audio_player"
    with unittest.mock.patch.dict(sys.modules, {"sounddevice": sd}):
        sys.modules.pop(name, None)
        return importlib.import_module(name).AudioPlayer


@unittest.skipUnless(MLX_AUDIO, "mlx-audio fehlt (nur in der .venv auf dem Mac)")
class PlayerNurUnterSperre(unittest.TestCase):
    """Der echte AudioPlayer von mlx-audio, nur ohne Geraet: Wer den Stream startet oder
    schliesst, muss die Player-Sperre halten, sonst schliesst ein Stopp aus einem
    Verbindungs-Thread den Stream mitten im Start."""

    def test_kurzer_auftrag_startet_den_stream_unter_der_sperre(self):
        import numpy as np
        import sprechdienst

        dienst = sprechdienst.Dienst(Path(tempfile.gettempdir()) / "unbenutzt.sock", 60)
        ohne_sperre: list[str] = []

        class OhneGeraet(echter_player()):
            def start_stream(self):
                if not dienst._player_sperre.locked():
                    ohne_sperre.append("start_stream")
                # wie ein Geraet, das alles abgespielt hat
                with self.buffer_lock:
                    self.audio_buffer.clear()
                self.playing = False
                self.drain_event.set()

            def stop_stream(self, *, abort=False):
                if not dienst._player_sperre.locked():
                    ohne_sperre.append("stop_stream")
                self.playing = False
                self.drain_event.set()

        dienst.player = OhneGeraet(sample_rate=sprechdienst.qwen.SAMPLE_RATE)
        kurz = np.zeros(sprechdienst.qwen.SAMPLE_RATE // 5, np.float32)  # unter 1,5 s Puffer
        auftrag = sprechdienst.Auftrag(text="Ja.", stimme="erzaehler", tempo=1.0,
                                       mit_atem=False, runde=dienst.runde)
        with tempfile.TemporaryDirectory() as ordner, \
                unittest.mock.patch.object(sprechdienst, "LETZTE_PCM", Path(ordner) / "l.pcm"), \
                unittest.mock.patch.object(sprechdienst.qwen, "synthesize_chunk",
                                           return_value=kurz):
            dienst._sprechen(None, auftrag, None, "", None)
            # Für „Nochmal“: der Ton samt Pause, wie ihn der Lautsprecher bekam
            self.assertGreater((Path(ordner) / "l.pcm").stat().st_size, len(kurz) * 2)
        self.assertEqual(ohne_sperre, [])
        self.assertFalse(auftrag.ergebnis["abgebrochen"])
        self.assertGreater(auftrag.ergebnis["audio_s"], 0)


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class LetzteAusgabe(unittest.TestCase):
    def test_schreibt_ersetzend_und_nichts_ohne_ton(self):
        import sprechdienst
        with tempfile.TemporaryDirectory() as ordner:
            ziel = Path(ordner) / "unter" / "letzte.pcm"
            with unittest.mock.patch.object(sprechdienst, "LETZTE_PCM", ziel):
                sprechdienst.letzte_schreiben(b"")
                self.assertFalse(ziel.exists())
                sprechdienst.letzte_schreiben(b"\x01\x00")
                sprechdienst.letzte_schreiben(b"\x02\x00\x03\x00")
            self.assertEqual(ziel.read_bytes(), b"\x02\x00\x03\x00")
            if os.name == "posix":
                self.assertEqual(ziel.stat().st_mode & 0o777, 0o600)
            self.assertEqual([p.name for p in ziel.parent.iterdir()], ["letzte.pcm"])

    def test_ohne_schreibrecht_nur_eine_warnung(self):
        import sprechdienst
        with tempfile.TemporaryDirectory() as ordner:
            (Path(ordner) / "datei").write_text("", encoding="utf-8")
            ziel = Path(ordner) / "datei" / "letzte.pcm"
            with unittest.mock.patch.object(sprechdienst, "LETZTE_PCM", ziel), \
                    self.assertLogs("sprechdienst", "WARNING"):
                sprechdienst.letzte_schreiben(b"\x01\x00")


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class Leerlaufzeit(unittest.TestCase):
    """SPRECHDIENST_LEERLAUF aus der Umgebung oder der Einstellungsdatei unter
    XDG_CONFIG_HOME im Testordner."""

    def setUp(self):
        import sprechdienst
        self.s = sprechdienst
        self.tmp = tempfile.TemporaryDirectory()
        self.datei = Path(self.tmp.name) / "stimmwerk" / "sprechen.conf"
        self.datei.parent.mkdir()
        umgebung = {k: v for k, v in os.environ.items() if k != "SPRECHDIENST_LEERLAUF"}
        self.env = unittest.mock.patch.dict(os.environ, {**umgebung,
                                                         "XDG_CONFIG_HOME": self.tmp.name},
                                            clear=True)
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_ohne_einstellung_die_vorgabe(self):
        self.assertEqual(self.s.leerlauf_vorgabe(), self.s.LEERLAUF)

    def test_aus_der_datei_und_die_umgebung_davor(self):
        self.datei.write_text("SPRECHEN_GERAETE='hier buero'\n"
                              "SPRECHDIENST_LEERLAUF='3600'  # eine Stunde\n", encoding="utf-8")
        self.assertEqual(self.s.leerlauf_vorgabe(), 3600.0)
        os.environ["SPRECHDIENST_LEERLAUF"] = "7200"
        self.assertEqual(self.s.leerlauf_vorgabe(), 7200.0)

    def test_unbrauchbar_gilt_nicht(self):
        for wert in ("30", "eine Stunde", "nan", "-5", "inf", "1e400", "3600 7200"):
            self.datei.write_text(f"SPRECHDIENST_LEERLAUF={wert}\n", encoding="utf-8")
            with self.assertLogs("sprechdienst", "WARNING"):
                self.assertEqual(self.s.leerlauf_vorgabe(), self.s.LEERLAUF, wert)
        # Eine Zeile, die shlex nicht lesen kann, zählt wie keine
        self.datei.write_text("SPRECHDIENST_LEERLAUF='3600\n", encoding="utf-8")
        self.assertEqual(self.s.leerlauf_vorgabe(), self.s.LEERLAUF)

    def test_leer_zaehlt_wie_nicht_gesetzt(self):
        # Leer in der Datei setzt der Hook als leere Umgebung; beides ohne Warnung
        self.datei.write_text("SPRECHDIENST_LEERLAUF=\n", encoding="utf-8")
        os.environ["SPRECHDIENST_LEERLAUF"] = ""
        with self.assertNoLogs("sprechdienst", "WARNING"):
            self.assertEqual(self.s.leerlauf_vorgabe(), self.s.LEERLAUF)
        # Leer in der Umgebung lässt die Datei gelten
        self.datei.write_text("SPRECHDIENST_LEERLAUF=3600\n", encoding="utf-8")
        self.assertEqual(self.s.leerlauf_vorgabe(), 3600.0)

    def test_keine_datei_an_der_stelle(self):
        self.datei.mkdir()
        self.assertEqual(self.s.leerlauf_vorgabe(), self.s.LEERLAUF)
        self.datei.rmdir()
        # Eine Pipe hielte den Start beim Lesen fest
        os.mkfifo(self.datei)
        self.assertEqual(self.s.leerlauf_vorgabe(), self.s.LEERLAUF)

    def test_dieselbe_zeile_ergibt_denselben_wert_wie_im_hook_skript(self):
        sys.path.insert(0, str(REPO / "integrationen" / "claude-code"))
        import claude_sprechen
        name = "SPRECHDIENST_LEERLAUF"
        for text in ("SPRECHDIENST_LEERLAUF=3600\n",
                     "﻿SPRECHDIENST_LEERLAUF=3600\n",
                     "SPRECHDIENST_LEERLAUF = \"3600\"  # eine Stunde\n",
                     "SPRECHDIENST_LEERLAUF=3600#x\n",
                     "SPRECHDIENST_LEERLAUF=3600 7200\n",
                     "SPRECHDIENST_LEERLAUF='36 00'\n",
                     "SPRECHDIENST_LEERLAUF=\n",
                     "# SPRECHDIENST_LEERLAUF=60\n",
                     "SPRECHDIENST_LEERLAUF=600\nSPRECHDIENST_LEERLAUF=3600\n",
                     "SPRECHDIENST_LEERLAUF=600\nSPRECHDIENST_LEERLAUF='3600\n",
                     "SPRECHDIENST_LEERLAUF=600\nSPRECHDIENST_LEERLAUF=36\x0000\n"):
            self.datei.write_text(text, encoding="utf-8")
            self.assertEqual(self.s._aus_konfig(name),
                             claude_sprechen.konfig_lesen(self.datei)[0].get(name), repr(text))
        self.datei.write_text("SPRECHDIENST_LEERLAUF=3600\n", encoding="utf-8")
        self.assertEqual(claude_sprechen.konfig_lesen(self.datei),
                         ({"SPRECHDIENST_LEERLAUF": "3600"}, []))


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class Stummschalter(unittest.TestCase):
    """Liegt die Datei stumm neben LETZTE_PCM, spielt der Dienst nichts selbst ab, auch einen
    Auftrag nicht, der nach dem Stopp des Stummschalters ankam. Geliefert wird weiter."""

    def setUp(self):
        import socket

        import numpy as np
        import sprechdienst
        self.s = sprechdienst
        self.dienst = sprechdienst.Dienst(Path(tempfile.gettempdir()) / "unbenutzt.sock", 60)
        self.gespielt: list[int] = []

        class Player:
            playing = False

            def queue_audio(_, audio):
                self.gespielt.append(len(audio))

            def buffered_samples(_):
                return 0

            def start_stream(_):
                pass

            def wait_for_drain(_):
                pass

            def stop_stream(_, *, abort=False):
                pass

        self.dienst.player = Player()
        self.ordner = Path(tempfile.mkdtemp(prefix="stumm"))
        self.stumm = self.ordner / "stumm"
        self.stumm.write_text("1700000000\n", encoding="utf-8")
        self.dienst_seite, self.aufrufer = socket.socketpair()
        self.ton = np.zeros(sprechdienst.qwen.SAMPLE_RATE // 5, np.float32)
        self.patches = [
            unittest.mock.patch.object(sprechdienst, "LETZTE_PCM", self.ordner / "letzte.pcm"),
            unittest.mock.patch.object(sprechdienst.qwen, "synthesize_chunk",
                                       return_value=self.ton)]
        for patch in self.patches:
            patch.start()

    def tearDown(self):
        for patch in self.patches:
            patch.stop()
        self.dienst_seite.close()
        self.aufrufer.close()
        shutil.rmtree(self.ordner, ignore_errors=True)

    def _auftrag(self, **weitere):
        return self.s.Auftrag(text="Ein Satz, der lang genug für ein eigenes Stück ist.",
                              stimme="erzaehler", tempo=1.0, mit_atem=True,
                              runde=self.dienst.runde, **weitere)

    def test_stumm_spielt_nichts_ab(self):
        auftrag = self._auftrag()
        with self.assertLogs("sprechdienst", "INFO"):
            self.dienst._sprechen(None, auftrag, None, "", None)
        self.assertEqual(self.gespielt, [])
        self.assertTrue(auftrag.ergebnis["abgebrochen"])
        self.assertFalse((self.ordner / "letzte.pcm").exists())
        self.stumm.unlink()
        auftrag = self._auftrag()
        self.dienst._sprechen(None, auftrag, None, "", None)
        self.assertNotEqual(self.gespielt, [])
        self.assertFalse(auftrag.ergebnis["abgebrochen"])

    def test_frist_in_der_zweiten_zeile(self):
        # Wie stumm_lesen im Hook-Skript: vorbei heißt laut, laufend oder kaputt heißt stumm.
        # Wegräumen tut der Dienst die Datei nicht
        for inhalt, stumm in (("1700000000\n1700000100\n", False),
                              (f"1700000000\n{int(time.time()) + 600}\n", True),
                              ("1700000000\nbald\n", True), ("", True)):
            with self.subTest(inhalt=inhalt):
                self.stumm.write_text(inhalt, encoding="utf-8")
                self.assertEqual(self.s._stumm(), stumm)
                self.assertTrue(self.stumm.exists())
        self.stumm.unlink()
        self.assertFalse(self.s._stumm())

    def test_geliefert_wird_trotzdem(self):
        auftrag = self._auftrag(ziel=self.dienst_seite)
        # Lesen in einem eigenen Thread wie bei Liefern: Der Puffer eines socketpair fasst nur
        # wenige KB
        empfangen: list[bytes] = []

        def lesen():
            while teil := self.aufrufer.recv(65536):
                empfangen.append(teil)

        leser = threading.Thread(target=lesen, daemon=True)
        leser.start()
        self.dienst._sprechen(None, auftrag, None, "", None)
        self.dienst_seite.shutdown(2)
        leser.join(timeout=5)
        self.assertFalse(auftrag.ergebnis["abgebrochen"])
        self.assertGreater(len(b"".join(empfangen)), 0)
        self.assertEqual(self.gespielt, [])


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class Lautstaerke(unittest.TestCase):
    """Die Datei lautstaerke neben LETZTE_PCM macht leiser, was der Dienst selbst abspielt, erst
    im callback des Players: Auch Ton, der schon im Puffer liegt, wird leiser."""

    def setUp(self):
        import sprechdienst
        self.s = sprechdienst
        self.ordner = Path(tempfile.mkdtemp(prefix="lautstaerke"))
        self.addCleanup(shutil.rmtree, self.ordner)
        patch = unittest.mock.patch.object(sprechdienst, "LETZTE_PCM",
                                           self.ordner / "letzte.pcm")
        patch.start()
        self.addCleanup(patch.stop)

    def test_lesen_wie_das_hook_skript(self):
        sys.path.insert(0, str(REPO / "integrationen" / "claude-code"))
        import claude_sprechen
        datei = self.ordner / self.s.LAUTSTAERKE
        self.assertEqual(self.s.LAUTSTAERKE, claude_sprechen.LAUTSTAERKE)
        with unittest.mock.patch.object(claude_sprechen, "player_sperre",
                                        return_value=self.ordner / "player.lock"):
            for inhalt in (None, "55\nRest", "", "laut", " 7 \n", "250", "-3", "0"):
                with self.subTest(inhalt=inhalt):
                    if inhalt is None:
                        datei.unlink(missing_ok=True)
                    else:
                        datei.write_text(inhalt, encoding="utf-8")
                    self.assertEqual(self.s.lautstaerke_lesen(),
                                     claude_sprechen.lautstaerke_lesen())

    def test_kurve(self):
        self.assertEqual([self.s.lautstaerke_faktor(p) for p in (0, 50, 100, 150, -5)],
                         [0.0, 0.25, 1.0, 1.0, 0.0])

    def _player(self):
        import numpy as np

        class Ende(Exception):
            pass

        class Basis:
            """Wie der callback des AudioPlayer: füllt den Block, beim letzten mit Ende."""

            def __init__(self, sample_rate=24000):
                self.letzter = False

            def callback(self, outdata, frames, time_info, status):
                outdata.fill(1.0)
                if self.letzter:
                    raise Ende()

        player = self.s.mit_lautstaerke(Basis)(sample_rate=24000)
        return player, Ende, np

    def test_callback_macht_leiser_und_blendet_ueber(self):
        player, ende, np = self._player()
        block = np.zeros((8, 1), np.float32)
        player.callback(block, 8, None, None)
        self.assertTrue(np.all(block == 1.0))
        player.faktor = 0.25
        player.callback(block, 8, None, None)
        # Übergang von 1 nach 0,25 innerhalb des Blocks, ohne Sprung am Anfang
        self.assertAlmostEqual(float(block[0, 0]), 1.0)
        self.assertAlmostEqual(float(block[-1, 0]), 0.25)
        self.assertTrue(np.all(np.diff(block[:, 0]) < 0))
        player.callback(block, 8, None, None)
        self.assertTrue(np.allclose(block, 0.25))
        # Auch der letzte Block, mit dem der callback endet
        player.letzter = True
        with self.assertRaises(ende):
            player.callback(block, 8, None, None)
        self.assertTrue(np.allclose(block, 0.25))

    def test_vor_jedem_auftrag_gelesen(self):
        player, _, _ = self._player()
        dienst = self.s.Dienst(Path(tempfile.gettempdir()) / "unbenutzt.sock", 60)
        dienst.player = player
        (self.ordner / self.s.LAUTSTAERKE).write_text("50\n", encoding="utf-8")
        dienst._lautstaerke_setzen()
        self.assertEqual(player.faktor, 0.25)


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class SperreDesPlayers(unittest.TestCase):
    """Was der Dienst selbst abspielt, spielt er unter der Sperre neben LETZTE_PCM, die auch der
    Player des Hook-Skripts nimmt: Antworten anderer Rechner auf diesem Gerät klingen davor oder
    danach, nicht darüber. Andere Halter stellt der Test mit eigenen Deskriptoren dar."""

    def setUp(self):
        import fcntl
        import socket

        import numpy as np
        import sprechdienst
        self.s = sprechdienst
        self.fcntl = fcntl
        self.dienst = sprechdienst.Dienst(Path(tempfile.gettempdir()) / "unbenutzt.sock", 60)
        self.gespielt: list[int] = []
        self.beim_spielen: list[str] = []  # Inhalt der Sperrdatei und ob sie belegt war
        test = self

        class Player:
            playing = False

            def queue_audio(_, audio):
                test.gespielt.append(len(audio))
                if test.sperre.exists():
                    test.beim_spielen.append(test.sperre.read_text(encoding="utf-8"))
                    test.beim_spielen.append("belegt" if test._belegt() else "frei")

            def buffered_samples(_):
                return 0

            def start_stream(_):
                pass

            def wait_for_drain(_):
                pass

            def stop_stream(_, *, abort=False):
                pass

            def flush(_):
                pass

        self.dienst.player = Player()
        self.ordner = Path(tempfile.mkdtemp(prefix="sperre"))
        self.sperre = self.ordner / "player.lock"
        self.dienst_seite, self.aufrufer = socket.socketpair()
        ton = np.zeros(sprechdienst.qwen.SAMPLE_RATE // 5, np.float32)
        self.patches = [
            unittest.mock.patch.object(sprechdienst, "LETZTE_PCM", self.ordner / "letzte.pcm"),
            unittest.mock.patch.object(sprechdienst, "SPERRE_RUNDE", 0.02),
            unittest.mock.patch.object(sprechdienst.qwen, "synthesize_chunk", return_value=ton)]
        for patch in self.patches:
            patch.start()

    def tearDown(self):
        for patch in self.patches:
            patch.stop()
        self.dienst_seite.close()
        self.aufrufer.close()
        shutil.rmtree(self.ordner, ignore_errors=True)

    def _belegt(self) -> bool:
        with open(self.sperre, "a") as f:
            try:
                self.fcntl.flock(f, self.fcntl.LOCK_EX | self.fcntl.LOCK_NB)
                return False
            except BlockingIOError:
                return True

    def _halten(self, inhalt: str = "4242 1700000000"):
        """Ein anderer Player hält die Sperre; schließen gibt sie frei."""
        f = open(self.sperre, "a+")
        self.fcntl.flock(f, self.fcntl.LOCK_EX)
        f.seek(0)
        f.truncate()
        f.write(inhalt)
        f.flush()
        self.addCleanup(f.close)
        return f

    def _auftrag(self, **weitere):
        return self.s.Auftrag(text="Ein Satz, der lang genug für ein eigenes Stück ist.",
                              stimme="erzaehler", tempo=1.0, mit_atem=True,
                              runde=self.dienst.runde, quelle="sitzung-a", **weitere)

    def _im_hintergrund(self, auftrag) -> threading.Thread:
        self.dienst.aktuell = auftrag
        faden = threading.Thread(target=self.dienst._sprechen,
                                 args=(None, auftrag, None, "", None), daemon=True)
        faden.start()
        return faden

    def _warten_bis(self, bedingung, frist: float = 5.0) -> None:
        ende = time.monotonic() + frist
        while not bedingung():
            self.assertLess(time.monotonic(), ende, "Bedingung trat nicht ein")
            time.sleep(0.01)

    def test_haelt_die_sperre_waehrend_der_wiedergabe(self):
        auftrag = self._auftrag()
        self.dienst._sprechen(None, auftrag, None, "", None)
        self.assertNotEqual(self.gespielt, [])
        # Ein Wort statt einer PID: Das Stoppwort schickt SIGTERM an die PID dort
        self.assertEqual(self.beim_spielen[0].split()[0], self.s.SPERRE_HALTER)
        # Liegt der erste Ton beim Player, dämpft die Wache sofort (daempfen.py, SPIELT)
        self.assertEqual(self.beim_spielen[0].split()[2:], [str(os.getpid()),
                                                             self.s.SPERRE_SPIELT])
        self.assertEqual(self.beim_spielen[1], "belegt")
        self.assertFalse(self._belegt())
        self.assertFalse(auftrag.ergebnis["abgebrochen"])

    def test_wartet_bis_der_andere_player_fertig_ist(self):
        halter = self._halten(f"4242 {int(time.time())}")
        auftrag = self._auftrag()
        with self.assertLogs("sprechdienst", "INFO") as protokoll:
            faden = self._im_hintergrund(auftrag)
            self._warten_bis(lambda: auftrag.wartet)
            time.sleep(0.1)
            self.assertEqual(self.gespielt, [])
            # Ein Stoppwort trifft, was klingt, nicht die wartende Antwort
            self.assertEqual(self.dienst._stoppen("sitzung-b", sonst_aktuell=True), "nichts")
            self.assertFalse(auftrag.vorbei(self.dienst.runde))
            halter.close()
            faden.join(timeout=5)
        self.assertFalse(faden.is_alive())
        self.assertNotEqual(self.gespielt, [])
        self.assertFalse(auftrag.wartet)
        self.assertTrue(any("auf die Sperre des Players gewartet" in z for z in protokoll.output))

    def test_stopp_beendet_das_warten(self):
        self._halten(f"4242 {int(time.time())}")
        auftrag = self._auftrag()
        faden = self._im_hintergrund(auftrag)
        self._warten_bis(lambda: auftrag.wartet)
        self.assertEqual(self.dienst._stoppen("sitzung-a"), "eigene")
        faden.join(timeout=5)
        self.assertFalse(faden.is_alive())
        self.assertEqual(self.gespielt, [])
        self.assertTrue(auftrag.ergebnis["abgebrochen"])

    def test_haengender_halter_wird_beendet(self):
        # Ein Player, dessen Verbindung abriss: hält die Sperre, seit über SPERRE_ALTER
        code = ("import fcntl, sys, time\n"
                "f = open(sys.argv[1], 'a+')\n"
                "fcntl.flock(f, fcntl.LOCK_EX)\n"
                "f.seek(0); f.truncate(); f.write('%d 1700000000' % __import__('os').getpid())\n"
                "f.flush(); print('bereit', flush=True); time.sleep(30)\n")
        haengend = subprocess.Popen([sys.executable, "-c", code, str(self.sperre)],
                                    stdout=subprocess.PIPE, text=True)
        self.addCleanup(haengend.stdout.close)
        self.addCleanup(haengend.kill)
        self.assertEqual(haengend.stdout.readline().strip(), "bereit")
        auftrag = self._auftrag()
        self.dienst._sprechen(None, auftrag, None, "", None)
        self.assertEqual(haengend.wait(timeout=5), -15)
        self.assertNotEqual(self.gespielt, [])

    def test_der_dienst_als_halter_wird_nie_beendet(self):
        # Ein altes Wort in der Datei: int() scheitert, kein Signal an irgendwen
        halter = self._halten(f"{self.s.SPERRE_HALTER} 1700000000")
        auftrag = self._auftrag()
        with unittest.mock.patch.object(self.s.os, "kill") as kill:
            faden = self._im_hintergrund(auftrag)
            self._warten_bis(lambda: auftrag.wartet)
            time.sleep(0.1)
            halter.close()
            faden.join(timeout=5)
        kill.assert_not_called()
        self.assertNotEqual(self.gespielt, [])

    def test_geliefert_wird_ohne_sperre(self):
        # Den gelieferten Ton spielt ein Player unter der Sperre, nicht der Dienst
        self._halten()
        auftrag = self._auftrag(ziel=self.dienst_seite)
        empfangen: list[bytes] = []

        def lesen():
            while teil := self.aufrufer.recv(65536):
                empfangen.append(teil)

        leser = threading.Thread(target=lesen, daemon=True)
        leser.start()
        self.dienst._sprechen(None, auftrag, None, "", None)
        self.dienst_seite.shutdown(2)
        leser.join(timeout=5)
        self.assertFalse(auftrag.ergebnis["abgebrochen"])
        self.assertGreater(len(b"".join(empfangen)), 0)

    def test_ohne_sperrdatei_wie_bisher(self):
        (self.ordner / "datei").write_text("", encoding="utf-8")
        with unittest.mock.patch.object(self.s, "LETZTE_PCM", self.ordner / "datei" / "l.pcm"), \
                self.assertLogs("sprechdienst", "WARNING"):
            auftrag = self._auftrag()
            self.dienst._sprechen(None, auftrag, None, "", None)
        self.assertNotEqual(self.gespielt, [])
        self.assertFalse(auftrag.ergebnis["abgebrochen"])


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class SprecherUebersteht(unittest.TestCase):
    """Ein Fehler in einem Auftrag (etwa kein Ausgabegeraet) darf den Sprecher-Thread nicht
    beenden; der Dienst naehme sonst weiter Auftraege an, ohne je zu sprechen. MLX und
    das Atem-Modell ersetzt der Test durch leere Module."""

    def test_fehler_im_auftrag_beendet_den_sprecher_nicht(self):
        import types

        import numpy as np
        import sprechdienst

        class Player:
            def __init__(self, **_):
                pass

            def flush(self):
                pass

        def modul(name, **inhalt):
            m = types.ModuleType(name)
            m.__dict__.update(inhalt)
            return m

        attrappen = {
            "mlx_audio": modul("mlx_audio"),
            "mlx_audio.tts": modul("mlx_audio.tts"),
            "mlx_audio.tts.audio_player": modul("mlx_audio.tts.audio_player", AudioPlayer=Player),
            "mlx_audio.tts.utils": modul("mlx_audio.tts.utils", load_model=lambda _: object()),
            "mlx_audio.utils": modul("mlx_audio.utils",
                                     load_audio=lambda *_, **__: np.zeros(10, np.float32)),
            "atem": modul("atem", attenuate=None, load=lambda: None),
        }
        dienst = sprechdienst.Dienst(Path(tempfile.gettempdir()) / "unbenutzt.sock", 60)
        gesprochen: list[str] = []

        def sprechen(_model, auftrag, *_):
            if auftrag.text == "kaputt":
                raise RuntimeError("kein Ausgabegerät")
            gesprochen.append(auftrag.text)
            auftrag.ergebnis = {"abgebrochen": False, "audio_s": 1.0}

        auftraege = [sprechdienst.Auftrag(text=t, stimme="erzaehler", tempo=1.0,
                                          mit_atem=True, runde=0) for t in ("kaputt", "gut")]
        for a in auftraege:
            dienst.auftraege.put(a)
        with unittest.mock.patch.dict(sys.modules, attrappen), \
                unittest.mock.patch.object(dienst, "_sprechen", sprechen), \
                self.assertLogs("sprechdienst", "ERROR"):
            thread = threading.Thread(target=dienst._sprecher, daemon=True)
            thread.start()
            self.assertTrue(auftraege[1].fertig.wait(5))
            dienst.ende.set()
            thread.join(timeout=5)
        self.assertEqual(gesprochen, ["gut"])
        self.assertTrue(auftraege[0].ergebnis["abgebrochen"])
        self.assertIn("kein Ausgabegerät", auftraege[0].ergebnis["fehler"])


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class Ausgabe(unittest.TestCase):
    """Tonausgabe (Backlog E, Fehler am 10.12.2026): Scheitert das Öffnen des Streams, startet
    der Dienst PortAudio einmal je Auftrag neu und versucht es noch einmal. Scheitern
    AUSGABE_GESTOERT_AB lokale Aufträge in Folge, melden Status und Zustandsdatei die Ausgabe
    als gestört, bis ein Stream wieder aufgeht. Gelieferte Aufträge öffnen keinen Stream und
    zählen nicht. sounddevice, mlx-audio und das Atem-Modell ersetzt der Test; die Aufträge
    laufen durch _sprecher, so wie der Dienst den Player verdrahtet."""

    def setUp(self):
        import types

        import numpy as np
        import sprechdienst
        self.s = sprechdienst
        self.ordner = Path(tempfile.mkdtemp(prefix="ausgabe"))
        self.addCleanup(shutil.rmtree, self.ordner, True)
        # kaputt: Öffnen scheitert wie am 10.12.; heilt: der Neustart von PortAudio behebt es
        # (tote Gerätekennung), sonst nicht (Gerät fehlt)
        self.geraet = {"kaputt": False, "heilt": False, "geoeffnet": 0, "neustarts": 0}
        self.haengt = threading.Event()
        self.haengt.set()
        self.addCleanup(self.haengt.set)
        geraet, haengt = self.geraet, self.haengt

        class Basis:
            """Wie der AudioPlayer von mlx-audio, soweit start_stream und flush."""

            def __init__(self, sample_rate=24000):
                self.sample_rate = sample_rate
                self.arrival_rate = sample_rate
                self.min_buffer_seconds = 1.5
                self.playing = False
                self.stream = None

            def buffered_samples(self):
                return 0

            def start_stream(self):
                if geraet["kaputt"]:
                    raise OSError("Error opening OutputStream: Internal PortAudio error "
                                  "[PaErrorCode -9986]")
                geraet["geoeffnet"] += 1
                self.playing = True
                self.stream = types.SimpleNamespace(latency=0.01, device=4)

            def stop_stream(self, *, abort=False):
                self.playing = False
                self.stream = None

            def flush(self):
                self.stop_stream()

        def initialize():
            haengt.wait()
            geraet["neustarts"] += 1
            if geraet["heilt"]:
                geraet["kaputt"] = False

        def modul(name, **inhalt):
            m = types.ModuleType(name)
            m.__dict__.update(inhalt)
            return m

        self.basis = Basis
        self.sd = modul("sounddevice", _terminate=lambda: None, _initialize=initialize,
                        default=types.SimpleNamespace(device=(None, None)),
                        query_devices=lambda *_: {"name": "Attrappe"})
        attrappen = {
            "sounddevice": self.sd,
            "mlx_audio": modul("mlx_audio"),
            "mlx_audio.tts": modul("mlx_audio.tts"),
            "mlx_audio.tts.audio_player": modul("mlx_audio.tts.audio_player", AudioPlayer=Basis),
            "mlx_audio.tts.utils": modul("mlx_audio.tts.utils", load_model=lambda _: object()),
            "mlx_audio.utils": modul("mlx_audio.utils",
                                     load_audio=lambda *_, **__: np.zeros(10, np.float32)),
            "atem": modul("atem", attenuate=None, load=lambda: None),
        }
        umgebung = {k: v for k, v in os.environ.items() if k != sprechdienst.AUSGABE_NAME}
        for patch in (unittest.mock.patch.dict(sys.modules, attrappen),
                      unittest.mock.patch.dict(os.environ, umgebung, clear=True),
                      unittest.mock.patch.object(sprechdienst, "_aus_konfig", lambda _: None),
                      unittest.mock.patch.object(sprechdienst, "PORTAUDIO_FRIST", 0.3)):
            patch.start()
            self.addCleanup(patch.stop)
        self.dienst = sprechdienst.Dienst(self.ordner / "s.sock", 60)
        self.dienst.plattform = "linux"  # ohne Wache des Mikrofons, die Core Audio fragt

    def _sprecher_starten(self):
        dienst = self.dienst

        def sprechen(_model, auftrag, *_):
            # Wie _ausgeben, soweit es den Player betrifft: Ein gelieferter Auftrag öffnet
            # keinen Stream; scheitert er, dann an etwas anderem
            if auftrag.ziel is not None:
                if auftrag.text == "kaputt":
                    raise BrokenPipeError("Aufrufer nimmt keinen Ton mehr an")
            else:
                dienst._player_messung_zuruecksetzen()
                with dienst._player_sperre:
                    dienst.player.start_stream()
                dienst.player.stop_stream()
            auftrag.ergebnis = {"abgebrochen": False, "audio_s": 1.0}

        patch = unittest.mock.patch.object(dienst, "_sprechen", sprechen)
        patch.start()
        self.addCleanup(patch.stop)
        thread = threading.Thread(target=dienst._sprecher, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(dienst.ende.set)
        self.assertTrue(_warten_bis(lambda: dienst.zustand == "bereit"))

    def _auftrag(self, text="Ein Satz.", geliefert=False):
        auftrag = self.s.Auftrag(text=text, stimme="erzaehler", tempo=1.0, mit_atem=True,
                                 runde=self.dienst.runde, quelle="sitzung-a")
        if geliefert:
            auftrag.ziel = object()
        self.dienst.auftraege.put(auftrag)
        self.assertTrue(auftrag.fertig.wait(5))
        return auftrag

    def _status(self) -> dict:
        return self.dienst._bearbeiten({"cmd": "status"})["ausgabe"]

    def _datei(self, gestoert: bool) -> dict:
        """Zustandsdatei, sobald sie gestoert zeigt: Der Sprecher schreibt sie erst nach dem
        Ende des Auftrags (fertig)."""
        datei = self.dienst.zustand_datei()

        def passt():
            try:
                inhalt = json.loads(datei.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return False
            return ("ausgabe_gestoert" in inhalt) == gestoert

        self.assertTrue(_warten_bis(passt, 2))
        return json.loads(datei.read_text(encoding="utf-8"))

    def test_tote_kennung_heilt_der_neustart(self):
        self._sprecher_starten()
        self.geraet.update(kaputt=True, heilt=True)
        with self.assertLogs("sprechdienst", "INFO") as protokoll:
            auftrag = self._auftrag()
        self.assertFalse(auftrag.ergebnis["abgebrochen"])
        self.assertEqual((self.geraet["neustarts"], self.geraet["geoeffnet"]), (1, 1))
        self.assertEqual(self._status(), {"gestoert": False, "fehler_in_folge": 0,
                                          "seit_ms": None, "meldung": "", "neustarts": 1,
                                          "haengt": False})
        self.assertTrue(any("PortAudio neu gestartet" in z and "Attrappe" in z
                            for z in protokoll.output))

    def test_gestoert_nach_zwei_auftraegen_bis_ein_stream_aufgeht(self):
        self._sprecher_starten()
        self.geraet["kaputt"] = True
        with self.assertLogs("sprechdienst", "INFO"):
            erster = self._auftrag()
        self.assertTrue(erster.ergebnis["abgebrochen"])
        self.assertIn("-9986", erster.ergebnis["fehler"])
        status = self._status()
        self.assertEqual((status["gestoert"], status["fehler_in_folge"]), (False, 1))
        self.assertIsInstance(status["seit_ms"], int)
        self._datei(gestoert=False)
        with self.assertLogs("sprechdienst", "INFO") as protokoll:
            self._auftrag()
        self.assertTrue(any("ERROR" in z and "Tonausgabe gestört: 2 lokale Aufträge" in z
                            for z in protokoll.output))
        self.assertEqual(self._datei(gestoert=True)["ausgabe_gestoert"],
                         {"seit_ms": status["seit_ms"], "fehler_in_folge": 2})
        self.assertTrue(self._status()["gestoert"])
        # Je Auftrag ein Neustart, keiner half
        self.assertEqual((self.geraet["neustarts"], self.geraet["geoeffnet"]), (2, 0))
        self.geraet["kaputt"] = False
        with self.assertLogs("sprechdienst", "INFO") as protokoll:
            self.assertFalse(self._auftrag().ergebnis["abgebrochen"])
        self.assertTrue(any("Tonausgabe wieder da nach 2" in z for z in protokoll.output))
        self._datei(gestoert=False)
        self.assertEqual(self._status()["fehler_in_folge"], 0)

    def test_gelieferte_auftraege_zaehlen_nicht(self):
        self._sprecher_starten()
        self.geraet["kaputt"] = True
        with self.assertLogs("sprechdienst", "INFO"):
            self._auftrag()
            self._auftrag("kaputt", geliefert=True)
            self._auftrag(geliefert=True)
            self.assertEqual(self._status()["fehler_in_folge"], 1)
            self._auftrag()
        self.assertTrue(self._status()["gestoert"])

    def test_ein_neustart_je_auftrag(self):
        player = self.s.mit_lautstaerke(self.basis)(sample_rate=24000)
        neustarts = []
        player.neu_starten = lambda e: neustarts.append(e) or True
        self.geraet["kaputt"] = True
        for _ in range(2):  # etwa ein Neustart nach einem Unterlauf im selben Auftrag
            with self.assertRaises(OSError):
                player.start_stream()
        self.assertEqual(len(neustarts), 1)
        self.assertIs(player.oeffnen_fehler.__class__, OSError)
        self.dienst.player = player
        self.dienst._player_messung_zuruecksetzen()
        self.assertIsNone(player.oeffnen_fehler)
        with self.assertRaises(OSError):
            player.start_stream()
        self.assertEqual(len(neustarts), 2)

    def test_haengt_der_neustart_bleibt_portaudio_unberuehrt(self):
        self.haengt.clear()
        player = self.dienst.player = self.s.mit_lautstaerke(self.basis)(sample_rate=24000)
        player.neu_starten = self.dienst._portaudio_neu
        self.geraet["kaputt"] = True
        with self.assertLogs("sprechdienst", "ERROR") as protokoll, \
                self.assertRaises(OSError):
            player.start_stream()
        self.assertTrue(any("antwortet nach 0.3 s nicht" in z for z in protokoll.output))
        self.assertTrue(self.dienst.portaudio_haengt and player.gesperrt)
        self.assertTrue(self._status()["haengt"])
        # Auch ein Gerät, das wieder da wäre, öffnet nicht mehr: PortAudio steckt im Neustart
        self.geraet["kaputt"] = False
        self.dienst._player_messung_zuruecksetzen()
        with self.assertRaises(OSError) as fehler:
            player.start_stream()
        self.assertIn("sprechen.sh --beenden", str(fehler.exception))
        self.assertIs(fehler.exception, player.oeffnen_fehler)
        self.assertEqual(self.geraet["geoeffnet"], 0)

    def test_ohne_schalter_kein_neustart(self):
        self._sprecher_starten()
        self.geraet.update(kaputt=True, heilt=True)
        with unittest.mock.patch.object(self.s, "AUSGABE_NEUSTART", False), \
                self.assertLogs("sprechdienst", "ERROR"):
            self.assertTrue(self._auftrag().ergebnis["abgebrochen"])
        self.assertEqual(self.geraet["neustarts"], 0)


class Geraete:
    """Ersatz für kopfhoerer.py im Dienst: jetzt ist das Ausgabegerät, None: keines. Mit haengt
    antwortet die Abfrage nicht mehr, wie bei hängendem coreaudiod."""

    def __init__(self):
        from kopfhoerer import Geraet
        self.lautsprecher = Geraet(184, "usb", "Lautsprecher", 4, False)
        self.airpods = Geraet(226, "airpods", "AirPods", 5, True)
        self.jetzt = self.lautsprecher
        self.frei = threading.Event()
        self.frei.set()

    def ausgabe(self, wunsch="", bestaetigt=()):
        self.frei.wait(20)
        return self.jetzt

    def bestaetigte(self, ordner):
        return frozenset()


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class AusgabeFolgen(Ausgabe):
    """Der Dienst folgt dem Standardgerät, und mit NUR_KOPFHOERER spricht er nur auf einem
    Kopfhörer. Wie Ausgabe, dazu die echte Wache mit Geraete statt Core Audio."""

    def setUp(self):
        super().setUp()
        self.g = Geraete()
        self.addCleanup(self.g.frei.set)
        for name, wert in (("LETZTE_PCM", self.ordner / "letzte.pcm"), ("AUSGABE_RUNDE", 0.02),
                           ("AUSGABE_RUHE", 0.04), ("AUSGABE_FRISCH", 0.5),
                           ("AUSGABE_WARTEN", 1.0)):
            patch = unittest.mock.patch.object(self.s, name, wert)
            patch.start()
            self.addCleanup(patch.stop)
        self.dienst.plattform = "darwin"
        self.dienst.kopfhoerer_abfrage = self.g
        self.dienst.mikrofon_abfrage = unittest.mock.Mock(geraet_laeuft=lambda: False)
        self.dienst.core_audio.befehl = [sys.executable, "-c", ""]  # nie die echte Probe
        self.schalter = self.ordner / self.s.NUR_KOPFHOERER
        self.vermerkt = []
        patch = unittest.mock.patch.object(self.s, "_still_vermerken",
                                           lambda a, grund: self.vermerkt.append((a.text, grund)))
        patch.start()
        self.addCleanup(patch.stop)

    def _bereit(self):
        self._sprecher_starten()
        self.assertTrue(_warten_bis(lambda: self.dienst._ausgabe_stand is not None))

    def _wechseln(self, geraet):
        self.g.jetzt = geraet
        self.assertTrue(_warten_bis(lambda: self.dienst._ausgabe_stand.geraet == geraet))

    def test_nach_dem_gemeldeten_ende_kommt_kein_ton_mehr(self):
        # Verschwindet das Gerät, ruft macOS den callback womöglich für den Lautsprecher weiter auf
        import numpy as np
        aufrufe = []

        class Basis(self.basis):
            def callback(self, outdata, frames, time_info, status):
                aufrufe.append(frames)
                outdata.fill(0.5)

            def _on_stream_finished(self):
                self.playing = False
        player = self.s.mit_lautstaerke(Basis)()
        player.start_stream()
        aus = np.zeros((8, 1), np.float32)
        player.callback(aus, 8, None, None)
        self.assertEqual((aufrufe, float(aus.max())), ([8], 0.5))
        player._on_stream_finished()
        player.callback(aus, 8, None, None)
        self.assertEqual((aufrufe, float(aus.max()), player.nach_ende), ([8], 0.0, 1))
        # Ein neuer Stream klingt wieder
        player.start_stream()
        player.callback(aus, 8, None, None)
        self.assertEqual(float(aus.max()), 0.5)

    def test_ohne_wechsel_kein_neustart(self):
        self._bereit()
        self._auftrag()
        self._auftrag()
        self.assertEqual((self.geraet["neustarts"], self.geraet["geoeffnet"]), (0, 2))

    def test_folgt_dem_neuen_geraet_ohne_auftrag(self):
        self._bereit()
        self._wechseln(self.g.airpods)
        self.assertTrue(_warten_bis(lambda: self.geraet["neustarts"] == 1))
        self._auftrag()
        self.assertEqual(self.geraet["neustarts"], 1)
        # Dasselbe Gerät kommt mit neuer Kennung wieder: PortAudio kennt nur die alte
        self._wechseln(self.g.airpods._replace(id=300))
        self.assertTrue(_warten_bis(lambda: self.geraet["neustarts"] == 2))

    def test_kurzes_flackern_und_offener_stream_loesen_nichts_aus(self):
        self._bereit()
        self.dienst.ende.set()  # nur _ausgabe_folgen, von Hand
        jetzt = time.monotonic()
        stand = self.s.Ausgabestand
        self.dienst._ausgabe_stand = stand(self.g.airpods, jetzt, jetzt)
        self.dienst._ausgabe_folgen()
        self.assertEqual(self.geraet["neustarts"], 0)
        self.dienst._ausgabe_stand = stand(self.g.airpods, jetzt - 1, jetzt)
        self.dienst.player.stream = object()
        self.dienst._ausgabe_folgen()
        self.dienst.player.stream = None
        with unittest.mock.patch.object(self.dienst.core_audio, "offen", lambda: True):
            self.dienst._ausgabe_folgen()
        self.assertEqual(self.geraet["neustarts"], 0)
        self.dienst._ausgabe_folgen()
        self.assertEqual(self.geraet["neustarts"], 1)

    def test_ohne_schalter_spricht_er_auch_wenn_core_audio_schweigt(self):
        self._bereit()
        self.g.frei.clear()
        time.sleep(0.6)
        self.assertFalse(self._auftrag().ergebnis["abgebrochen"])
        self.assertIsNone(self._kopfhoerer()["da"])

    def _kopfhoerer(self) -> dict:
        return self.dienst._bearbeiten({"cmd": "status"})["kopfhoerer"]

    def _bleibt_still(self, text="Ein Satz.", **felder):
        auftrag = self._auftrag(text, **felder)
        self.assertEqual(auftrag.ergebnis, {"abgebrochen": True, "still": "kopfhoerer"})
        self.assertEqual(self.vermerkt[-1], (text, "kopfhoerer"))

    def test_nur_mit_kopfhoerer(self):
        self.schalter.touch()
        self._bereit()
        self._bleibt_still()
        self.assertEqual((self.geraet["geoeffnet"], self.dienst.ausgabe_fehler), (0, 0))
        self.assertEqual(self._kopfhoerer(), {"an": True, "da": False, "geraet": "Lautsprecher"})
        datei = self.dienst.zustand_datei()

        def fehlt():
            return json.loads(datei.read_text(encoding="utf-8")).get("kopfhoerer_fehlt")
        self.assertTrue(_warten_bis(fehlt))
        # Er kommt eben erst: Der Auftrag wartet auf die Ruhe und klingt dann auf ihm
        self.g.jetzt = self.g.airpods
        self.assertTrue(_warten_bis(lambda: self.dienst._ausgabe_stand.geraet.hoerer))
        self.assertFalse(self._auftrag().ergebnis["abgebrochen"])
        self.assertEqual((self.geraet["neustarts"], self.geraet["geoeffnet"]), (1, 1))
        self.assertTrue(_warten_bis(lambda: not fehlt()))
        self.assertEqual(self._kopfhoerer(), {"an": True, "da": True, "geraet": "AirPods"})
        # Und wieder fort; eine Lieferung klingt anderswo und läuft weiter
        self._wechseln(self.g.lautsprecher)
        self._bleibt_still("Fort.")
        self.assertFalse(self._auftrag(geliefert=True).ergebnis["abgebrochen"])
        self.schalter.unlink()
        self.assertFalse(self._auftrag().ergebnis["abgebrochen"])
        self.assertEqual(len(self.vermerkt), 2)

    def test_ohne_frische_antwort_still(self):
        self.schalter.touch()
        self.g.jetzt = self.g.airpods
        self._bereit()
        self.g.frei.clear()
        self.assertTrue(_warten_bis(lambda: self.dienst._ausgabe_frisch() is None))
        self._bleibt_still()
        self.g.frei.set()
        self.g.jetzt = None
        self.assertTrue(_warten_bis(lambda: self.dienst._ausgabe_stand.geraet is None))
        self._bleibt_still()

    def test_wechsel_zwischen_pruefung_und_oeffnen(self):
        self.schalter.touch()
        self.g.jetzt = self.g.airpods
        self._bereit()
        self.dienst.kopfhoerer_abfrage = self.g
        echt = self.dienst._player_messung_zuruecksetzen

        def dann_weg():
            echt()
            self.g.jetzt = self.g.lautsprecher
            self.assertTrue(_warten_bis(
                lambda: not self.dienst._ausgabe_stand.geraet.hoerer))
        with unittest.mock.patch.object(self.dienst, "_player_messung_zuruecksetzen", dann_weg):
            self._bleibt_still()
        self.assertEqual((self.geraet["geoeffnet"], self.dienst.ausgabe_fehler), (0, 0))

    def test_verschwindet_er_vor_dem_naechsten_satz_wird_erst_geschlossen(self):
        # Der alte Stream ist noch da: Den Puffer zuerst zu leeren, hinge in Core Audio
        self._bereit()
        player = self.dienst.player
        player.buffer_lock, player.audio_buffer = threading.Lock(), [[0.0] * 10]
        beim_stopp = []
        echt = player.stop_stream

        def sprechen(*_):
            player.stream = object()
            raise self.s.KeinKopfhoerer("fort")

        def stopp(**kw):
            beim_stopp.append(len(player.audio_buffer))
            echt(**kw)
        with unittest.mock.patch.object(self.dienst, "_sprechen", sprechen), \
                unittest.mock.patch.object(player, "stop_stream", stopp):
            self._bleibt_still()
            self.assertTrue(_warten_bis(lambda: beim_stopp))
        self.assertGreater(beim_stopp[0], 1)

    def test_neustart_beim_oeffnen_prueft_noch_einmal(self):
        # Der Kopfhörer verschwand: Das Öffnen scheitert, und das neue PortAudio nähme den
        # Lautsprecher
        self.schalter.touch()
        self.g.jetzt = self.g.airpods
        self._bereit()
        self.geraet.update(kaputt=True, heilt=True)
        with unittest.mock.patch.object(self.dienst, "_ausgabe_lesen", lambda: (184, "usb")):
            self._bleibt_still()
        self.assertEqual((self.geraet["neustarts"], self.geraet["geoeffnet"]), (1, 0))
        self.assertIsNone(self.dienst.player.oeffnen_fehler)

    def test_gestoppter_auftrag_wartet_nicht_auf_core_audio(self):
        self.schalter.touch()
        self._bereit()
        self.g.frei.clear()
        self.assertTrue(_warten_bis(lambda: self.dienst._ausgabe_frisch() is None))
        auftrag = self.s.Auftrag(text="x", stimme="erzaehler", tempo=1.0, mit_atem=True,
                                 runde=self.dienst.runde, quelle="a")
        auftrag.abbruch.set()
        self.assertFalse(self.dienst._kopfhoerer_still(auftrag))
        self.assertEqual(self.vermerkt, [])


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class ProtokollKuerzen(unittest.TestCase):
    """sprechdienst.log ohne Grenze (Backlog E): Vor dem Start des Dienstes wird es ab
    PROTOKOLL_GRENZE zur Generation .1, die älteren rücken auf, mehr als PROTOKOLL_ALTE fallen
    weg."""

    def setUp(self):
        import sprechdienst
        self.s = sprechdienst
        self.ordner = Path(tempfile.mkdtemp(prefix="kuerzen"))
        self.addCleanup(shutil.rmtree, self.ordner, True)
        self.log = self.ordner / "sprechdienst.log"

    def _generationen(self) -> dict:
        return {p.name: p.read_text(encoding="utf-8") for p in sorted(self.ordner.iterdir())
                if not p.name.endswith(".lock")}

    def test_generationen_ruecken_auf(self):
        for name, inhalt in (("sprechdienst.log", "jetzt" * 10), ("sprechdienst.log.1", "eins"),
                             ("sprechdienst.log.2", "zwei"), ("sprechdienst.log.3", "drei")):
            (self.ordner / name).write_text(inhalt, encoding="utf-8")
        self.s.protokoll_kuerzen(self.log, grenze=20, alte=3)
        self.assertEqual(self._generationen(), {"sprechdienst.log.1": "jetzt" * 10,
                                                "sprechdienst.log.2": "eins",
                                                "sprechdienst.log.3": "zwei"})

    def test_klein_oder_gesperrt_bleibt(self):
        self.log.write_text("kurz", encoding="utf-8")
        self.s.protokoll_kuerzen(self.log, grenze=20)
        self.log.write_text("lang" * 10, encoding="utf-8")
        with open(self.ordner / "sprechdienst.log.lock", "a") as sperre:
            self.assertTrue(self.s.sperre.versuchen(sperre))
            self.s.protokoll_kuerzen(self.log, grenze=20)
        self.assertEqual(self._generationen(), {"sprechdienst.log": "lang" * 10})
        self.s.protokoll_kuerzen(self.ordner / "fehlt.log", grenze=20)

    def test_dienst_starten_kuerzt_vorher(self):
        import functools
        self.log.write_text("alt" * 10, encoding="utf-8")
        kuerzen = functools.partial(self.s.protokoll_kuerzen, grenze=20)
        with unittest.mock.patch.object(self.s, "DEFAULT_LOG", self.log), \
                unittest.mock.patch.object(self.s, "protokoll_kuerzen", kuerzen), \
                unittest.mock.patch.object(self.s, "_erreichbar", lambda _: False), \
                unittest.mock.patch.object(self.s, "_dienst_prozess",
                                           lambda datei: datei.write("neu\n")):
            self.assertTrue(self.s.dienst_starten(warten=False))
        self.assertEqual(self._generationen(), {"sprechdienst.log": "neu\n",
                                                "sprechdienst.log.1": "alt" * 10})


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class ProtokollAbgekoppelt(unittest.TestCase):
    """Backlog B15, Nebenbefund: Beim Kaltstart fehlte oft die Zeile Eingang des ersten
    Auftrags. sounddevice leitet beim Import (und bei jedem Neustart von PortAudio) stderr für
    die Dauer von Pa_Initialize nach /dev/null um; der Dienst schreibt sein Protokoll deshalb
    über eine Kopie. Gegenprobe ohne Kopie: die Zeile fehlt."""

    SKRIPT = (
        "import logging, os, sys\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "import sprechdienst\n"
        "logging.basicConfig(stream=sys.stderr, level=logging.WARNING)\n"
        "if sys.argv[2] == 'ja':\n"
        "    sprechdienst._protokoll_abkoppeln()\n"
        "alt = os.dup(2)\n"
        "leer = os.open(os.devnull, os.O_WRONLY)\n"
        "os.dup2(leer, 2)\n"
        "sprechdienst.log.warning('Zeile im Fenster')\n"
        "os.dup2(alt, 2)\n"
        "sprechdienst.log.warning('Zeile danach')\n")

    def _lauf(self, abkoppeln: str) -> str:
        with tempfile.TemporaryFile("w+", encoding="utf-8") as fehler:
            subprocess.run([sys.executable, "-c", self.SKRIPT, str(REPO / "werkzeuge"),
                            abkoppeln], stderr=fehler, check=True, timeout=60)
            fehler.seek(0)
            return fehler.read()

    def test_zeile_im_fenster_kommt_an(self):
        self.assertIn("Zeile im Fenster", self._lauf("ja"))
        ohne = self._lauf("nein")
        self.assertNotIn("Zeile im Fenster", ohne)
        self.assertIn("Zeile danach", ohne)


class PufferPlayer:
    """Wie der AudioPlayer von mlx-audio 0.6.1, soweit _anhalten und _ablaufen ihn nutzen:
    Puffer als deque unter einer Sperre, drain_event, stream. Abgespielt wird nur, was der Test
    abspielt: anspielen schneidet den vordersten Satz an wie der callback, zu_ende leert den
    Puffer wie das Ende des Streams."""

    def __init__(self, startet_sofort: bool = False):
        import collections
        self.audio_buffer = collections.deque()
        self.buffer_lock = threading.Lock()
        self.drain_event = threading.Event()
        self.drain_event.set()
        self.stream = None
        self.playing = False
        self.startet_sofort = startet_sofort  # langsames Gerät: spielt, sobald etwas da ist
        # Wie die Unterklasse aus mit_lautstaerke und der Stream von sounddevice, für die Pause
        # bei belegtem Mikrofon (_puffer_zuruecknehmen)
        self.blende = 1.0
        self.buffer_size = 2048

    def queue_audio(self, audio):
        with self.buffer_lock:
            self.audio_buffer.append(audio)
        if self.startet_sofort and not self.playing:
            self.start_stream()
            self.anspielen()

    def anspielen(self, n: int = 10):
        with self.buffer_lock:
            self.audio_buffer[0] = self.audio_buffer[0][n:]

    def zu_ende(self):
        with self.buffer_lock:
            self.audio_buffer.clear()
        self.playing = False
        self.drain_event.set()

    def buffered_samples(self):
        with self.buffer_lock:
            return sum(map(len, self.audio_buffer))

    def start_stream(self):
        import types
        self.stream = types.SimpleNamespace(latency=0.0)
        self.playing = True
        self.drain_event.clear()

    def stop_stream(self, *, abort=False):
        self.stream = None
        self.playing = False
        self.drain_event.set()

    def wait_for_drain(self):
        self.drain_event.wait()

    def flush(self):
        with self.buffer_lock:
            self.audio_buffer.clear()
        self.stop_stream()


def _warten_bis(bedingung, frist: float = 5.0) -> bool:
    ende = time.monotonic() + frist
    while time.monotonic() < ende:
        if bedingung():
            return True
        time.sleep(0.02)
    return False


def ausreden_aus(ordner: Path) -> Path:
    """„Antworten ausreden lassen“ für einen Test ausschalten: die echte Schalterdatei neben dem
    verlegten LETZTE_PCM. Nur so hält der Dienst eine laufende Antwort für einen Vorrang an."""
    datei = ordner / "ausreden-aus"
    datei.write_text("", encoding="utf-8")
    return datei


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class Vorrang(unittest.TestCase):
    """Rückfragen und Freigaben (vorrang) vor wartenden Antworten anderer Sitzungen; mit
    „ausreden aus“ hält eine Antwort, die der Dienst gerade selbst spielt, nach dem laufenden
    Satz an, und ihr Rest folgt als Fortsetzung. Der Dienst rechnet schneller, als er spricht
    (M4 Pro 0,43 der Spieldauer): Was schon im Puffer liegt und nicht begonnen hat, geht in die
    Fortsetzung. Die Vorgabe, dass sie ausredet, prüft Ausreden."""

    S1 = "Satz eins ist lang genug für ein eigenes Stück im Plan."
    S2 = "Satz zwei ist ebenfalls lang genug für ein eigenes Stück."
    S3 = "Satz drei beendet die Antwort und ist auch lang genug."

    def setUp(self):
        import numpy as np
        import sprechdienst
        self.np = np
        self.s = sprechdienst
        self.dienst = sprechdienst.Dienst(Path(tempfile.gettempdir()) / "unbenutzt.sock", 60)
        self.ordner = Path(tempfile.mkdtemp(prefix="vorrang"))
        self.schalter = ausreden_aus(self.ordner)
        self.patches = [unittest.mock.patch.object(sprechdienst, "LETZTE_PCM",
                                                   self.ordner / "letzte.pcm")]
        for patch in self.patches:
            patch.start()

    def tearDown(self):
        for patch in self.patches:
            patch.stop()
        shutil.rmtree(self.ordner, ignore_errors=True)

    def _auftrag(self, quelle: str, text: str = "", **weitere):
        return self.s.Auftrag(text=text or f"{self.S1}\n\n{self.S2} {self.S3}", stimme="erzaehler",
                              tempo=1.0, mit_atem=True, runde=self.dienst.runde, quelle=quelle,
                              **weitere)

    def _reihe(self) -> list:
        with self.dienst.auftraege.mutex:
            return list(self.dienst.auftraege.queue)

    # Warteschlange

    def test_vorrang_zieht_die_wartenden_seiner_quelle_mit(self):
        a1, b0 = self._auftrag("a"), self._auftrag("b")
        bv = self._auftrag("b", "Claude fragt.", vorrang=True)
        for x in (a1, b0, bv):
            self.dienst.auftraege.put(x)
        # Die Rückfrage nie vor der Antwort ihrer Sitzung, beide vor der fremden
        self.assertEqual(self._reihe(), [b0, bv, a1])

    def test_fortsetzung_vor_neueren_auftraegen_ihrer_quelle(self):
        a = self._auftrag("a")
        self.dienst.auftraege.put(a)
        self.assertIs(self.dienst.auftraege.get_nowait(), a)
        a2, bv = self._auftrag("a"), self._auftrag("b", "Claude fragt.", vorrang=True)
        self.dienst.auftraege.put(a2)
        self.dienst.auftraege.put(bv)
        rest = self._auftrag("a", fortsetzung=True, plan=[(self.S2, False)], nummer=a.nummer)
        self.dienst.auftraege.put(rest)
        self.assertEqual(self._reihe(), [bv, rest, a2])

    def test_vorrang_ohne_quelle_zieht_nichts_mit(self):
        x, y = self._auftrag(""), self._auftrag("")
        self.dienst.auftraege.put(x)
        self.dienst.auftraege.put(y)
        v = self._auftrag("", "Ansage.", vorrang=True)
        self.dienst.auftraege.put(v)
        self.assertEqual(self._reihe(), [v, x, y])

    def test_stopp_je_quelle_trifft_eine_wartende_fortsetzung(self):
        rest = self._auftrag("a", fortsetzung=True, plan=[(self.S2, False)])
        self.dienst.auftraege.put(rest)
        self.dienst._stoppen("a")
        self.assertFalse(self.dienst._uebernehmen(self.dienst.auftraege.get_nowait()))
        self.assertTrue(rest.fertig.is_set())

    def test_verworfene_fortsetzung_meldet_abgebrochen_im_gemeinsamen_ergebnis(self):
        a = self._auftrag("a")
        a.ergebnis.clear()
        a.ergebnis.update({"abgebrochen": False, "audio_s": 3.0, "angehalten": True})
        rest = self._auftrag("a", fortsetzung=True, plan=[(self.S2, False)], fertig=a.fertig,
                             ergebnis=a.ergebnis, eingang=a.eingang)
        self.dienst._stoppen("a")
        with self.assertLogs("sprechdienst", "INFO") as protokoll:
            self.assertFalse(self.dienst._uebernehmen(rest))
        self.assertTrue(a.ergebnis["abgebrochen"])
        self.assertTrue(a.fertig.is_set())
        self.assertIn("Fortsetzung verworfen", "\n".join(protokoll.output))

    def test_protokoll_nimmt_vorrang_nur_als_wahrheitswert(self):
        antwort = self.dienst._bearbeiten({"cmd": "sprich", "text": "Hallo.", "vorrang": "ja"})
        self.assertFalse(antwort["ok"])
        self.assertIn("vorrang", antwort["fehler"])

    def test_ansage_vor_dem_ersten_satz_der_fortsetzung(self):
        rest = self._auftrag("a", ansage="Aus A.", fortsetzung=True,
                             plan=[(self.S2, False), (self.S3, True)])
        self.assertEqual(self.s.plan_mit_ansage(rest, "b")[0], (f"Aus A. {self.S2}", False))
        self.assertEqual(self.s.plan_mit_ansage(rest, "a"), rest.plan)
        lang = "x" * self.s.qwen.MAX_CHARS
        rest.plan = [(lang, True)]
        self.assertEqual(self.s.plan_mit_ansage(rest, "b"), [("Aus A.", False), (lang, True)])

    # Anhalten

    def _ausgeben(self, auftrag, player, beim_rechnen=None):
        """auftrag in einem Thread ausgeben; beim_rechnen läuft beim Rechnen des n-ten Satzes."""
        self.dienst.player = player
        # Wie im Dienst über die Warteschlange, die die Eingangsnummer vergibt
        self.dienst.auftraege.put(auftrag)
        self.assertIs(self.dienst.auftraege.get_nowait(), auftrag)
        aufrufe = []

        def rechnen(*_, **__):
            aufrufe.append(1)
            if beim_rechnen:
                beim_rechnen(len(aufrufe))
            return self.np.ones(2400, self.np.float32)

        patch = unittest.mock.patch.object(self.s.qwen, "synthesize_chunk", side_effect=rechnen)
        patch.start()
        self.addCleanup(patch.stop)
        faden = threading.Thread(target=self.dienst._ausgeben,
                                 args=(None, auftrag, None, "", None), daemon=True)
        faden.start()
        return faden

    def test_im_ablaufen_geht_der_nicht_begonnene_rest_zurueck(self):
        # Schnelles Gerät: alles gerechnet, der Player spielt noch den ersten Satz
        a, player = self._auftrag("a", ansage="Aus A."), PufferPlayer()
        faden = self._ausgeben(a, player)
        self.assertTrue(_warten_bis(lambda: player.stream is not None))
        player.anspielen()
        b = self._auftrag("b", "Claude fragt.", vorrang=True)
        self.dienst.auftraege.put(b)
        self.assertTrue(_warten_bis(lambda: a.angehalten))
        self.assertEqual(len(player.audio_buffer), 1)  # der begonnene erste Satz bleibt
        player.zu_ende()
        faden.join(timeout=5)
        b_, rest = self._reihe()
        self.assertIs(b_, b)
        self.assertEqual([e[:2] for e in rest.plan], [(self.S2, False), (self.S3, True)])
        # Der zurückgenommene Ton geht mit, die Fortsetzung rechnet ihn nicht neu
        self.assertTrue(all(len(e) == 3 for e in rest.plan))
        self.assertTrue(rest.fortsetzung)
        self.assertIs(rest.fertig, a.fertig)
        self.assertIs(rest.ergebnis, a.ergebnis)
        self.assertEqual(rest.nummer, a.nummer)
        self.assertTrue(a.ergebnis["angehalten"])
        self.assertFalse(a.ergebnis["abgebrochen"])
        # Für „Nochmal“ nur, was der Lautsprecher bekam
        self.assertEqual((self.ordner / "letzte.pcm").stat().st_size, a.ergebnis["audio_s"] *
                         self.s.qwen.SAMPLE_RATE * 2)

    def test_vor_dem_naechsten_satz_auf_langsamem_geraet(self):
        # Langsames Gerät (M1, Arc A310): Der Player spielt, sobald etwas da ist, der Dienst
        # rechnet noch; die Ansage kommt, während der erste Satz gerechnet wird
        a, player = self._auftrag("a"), PufferPlayer(startet_sofort=True)
        b = self._auftrag("b", "Claude fragt.", vorrang=True)
        faden = self._ausgeben(a, player,
                               lambda n: n == 1 and self.dienst.auftraege.put(b))
        self.assertTrue(_warten_bis(lambda: a.angehalten))
        player.zu_ende()
        faden.join(timeout=5)
        self.assertEqual(self._reihe()[1].plan, [(self.S2, False), (self.S3, True)])
        self.assertEqual(self.dienst.auftraege.qsize(), 2)  # nur ein Anhalten je Teil

    def test_fortsetzung_spielt_den_zurueckgenommenen_ton_ohne_neu_zu_rechnen(self):
        ton = self.np.ones(4800, self.np.float32)
        rest = self._auftrag("a", ansage="Aus A.", fortsetzung=True,
                             plan=[(self.S2, False, ton), (self.S3, True)])
        player = PufferPlayer()
        rest.plan = self.s.plan_mit_ansage(rest, "b")
        # Die Ansage kann nicht in einen fertigen Ton, sie wird ein eigenes Stück
        self.assertEqual(rest.plan[0], ("Aus A.", False))
        gerechnet = []
        faden = self._ausgeben(rest, player, gerechnet.append)
        self.assertTrue(_warten_bis(lambda: len(player.audio_buffer) == 3))
        self.assertIs(player.audio_buffer[1], ton)
        player.zu_ende()
        faden.join(timeout=5)
        self.assertEqual(len(gerechnet), 2)  # Ansage und dritter Satz, nicht der zweite

    def _ohne_anhalten(self, a, b):
        player = PufferPlayer(startet_sofort=True)
        faden = self._ausgeben(a, player, lambda n: n == 1 and self.dienst.auftraege.put(b))
        fertig = _warten_bis(lambda: a.angehalten or len(player.audio_buffer) == 3)
        time.sleep(0.3)  # eine Runde von _ablaufen
        # Zuerst: Wer anhält, reiht das dritte Stück nie ein
        self.assertFalse(a.angehalten)
        self.assertTrue(fertig)
        player.zu_ende()
        faden.join(timeout=5)
        self.assertFalse(a.angehalten)
        self.assertEqual(self._reihe(), [b])

    def test_kein_anhalten_fuer_vorrang_derselben_quelle(self):
        self._ohne_anhalten(self._auftrag("a"), self._auftrag("a", "Frage.", vorrang=True))

    def test_kein_anhalten_fuer_einen_gestoppten_vorrang(self):
        b = self._auftrag("b", "Frage.", vorrang=True)
        b.abbruch.set()
        self._ohne_anhalten(self._auftrag("a"), b)

    def test_kein_anhalten_einer_laufenden_ansage(self):
        self._ohne_anhalten(self._auftrag("a", vorrang=True),
                            self._auftrag("b", "Frage.", vorrang=True))

    def test_sprecher_setzt_fertig_erst_nach_der_fortsetzung(self):
        # Über _sprecher mit Attrappen statt MLX: A hält an, B spricht, dann der Rest von A mit
        # Ansage, weil zuletzt B sprach; wer mit --warten auf A wartet, kehrt erst danach zurück
        import types

        def modul(name, **inhalt):
            m = types.ModuleType(name)
            m.__dict__.update(inhalt)
            return m

        class Player(PufferPlayer):
            # Eine Klasse, keine Fabrik: Der Dienst bildet davon eine Unterklasse (mit_lautstaerke)
            def __init__(self, **_):
                super().__init__()

        stille = self.np.zeros(10, self.np.float32)
        attrappen = {
            "mlx_audio": modul("mlx_audio"), "mlx_audio.tts": modul("mlx_audio.tts"),
            "mlx_audio.tts.audio_player": modul("mlx_audio.tts.audio_player",
                                                AudioPlayer=Player),
            "mlx_audio.tts.utils": modul("mlx_audio.tts.utils", load_model=lambda _: object()),
            "mlx_audio.utils": modul("mlx_audio.utils", load_audio=lambda *_, **__: stille),
            "atem": modul("atem", attenuate=None, load=lambda: None)}
        a = self._auftrag("a", ansage="Aus A.")
        b = self._auftrag("b", "Claude fragt.", ansage="Aus B.", vorrang=True)
        gesprochen = []

        def sprechen(_model, auftrag, *_):
            gesprochen.append((auftrag.text if auftrag.plan is None else auftrag.plan,
                               a.fertig.is_set()))
            if auftrag is a:
                self.dienst.auftraege.put(b)
                rest = self._auftrag("a", ansage="Aus A.", fortsetzung=True,
                                     plan=[(self.S3, True)], fertig=a.fertig,
                                     ergebnis=a.ergebnis, nummer=a.nummer, eingang=a.eingang)
                self.dienst.auftraege.put(rest)
                a.angehalten = True
            auftrag.ergebnis.update({"abgebrochen": False, "audio_s": 1.0})

        self.dienst.auftraege.put(a)
        with unittest.mock.patch.dict(sys.modules, attrappen), \
                unittest.mock.patch.object(self.dienst, "_sprechen", sprechen):
            faden = threading.Thread(target=self.dienst._sprecher, daemon=True)
            faden.start()
            self.assertTrue(a.fertig.wait(5))
            self.dienst.ende.set()
            faden.join(timeout=5)
        self.assertEqual(gesprochen, [
            (a.text, False), ("Aus B. Claude fragt.", False),
            ([(f"Aus A. {self.S3}", True)], False)])


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class Ausreden(unittest.TestCase):
    """„Antworten ausreden lassen“: Ohne Schalterdatei redet eine laufende Antwort aus, der
    Vorrang folgt direkt danach und vor wartenden fremden Antworten. Die Datei wirkt im
    laufenden Betrieb, in beide Richtungen."""

    S1, S2, S3 = Vorrang.S1, Vorrang.S2, Vorrang.S3

    setUp = Vorrang.setUp
    tearDown = Vorrang.tearDown
    _auftrag = Vorrang._auftrag
    _reihe = Vorrang._reihe
    _ausgeben = Vorrang._ausgeben
    _ohne_anhalten = Vorrang._ohne_anhalten

    def test_vorgabe_haelt_vor_dem_naechsten_satz_nicht_an(self):
        self.schalter.unlink()
        self._ohne_anhalten(self._auftrag("a"), self._auftrag("b", "Frage.", vorrang=True))

    def test_vorgabe_haelt_im_ablaufen_nicht_an_und_der_vorrang_folgt_zuerst(self):
        self.schalter.unlink()
        a, player = self._auftrag("a"), PufferPlayer()
        faden = self._ausgeben(a, player)
        self.assertTrue(_warten_bis(lambda: player.stream is not None))
        player.anspielen()
        c, b = self._auftrag("c"), self._auftrag("b", "Claude fragt.", vorrang=True)
        self.dienst.auftraege.put(c)
        self.dienst.auftraege.put(b)
        time.sleep(3 * self.s.ABLAUF_RUNDE)
        self.assertFalse(a.angehalten)
        self.assertEqual(len(player.audio_buffer), 3)  # nichts zurückgenommen
        player.zu_ende()
        faden.join(timeout=5)
        self.assertFalse(faden.is_alive())
        self.assertFalse(a.ergebnis["abgebrochen"])
        self.assertEqual(self._reihe(), [b, c])

    def test_umschalten_auf_aus_haelt_an_waehrend_der_vorrang_schon_wartet(self):
        self.schalter.unlink()
        a, player = self._auftrag("a"), PufferPlayer()
        faden = self._ausgeben(a, player)
        self.assertTrue(_warten_bis(lambda: player.stream is not None))
        player.anspielen()
        self.dienst.auftraege.put(self._auftrag("b", "Claude fragt.", vorrang=True))
        time.sleep(3 * self.s.ABLAUF_RUNDE)
        self.assertFalse(a.angehalten)
        ausreden_aus(self.ordner)
        self.assertTrue(_warten_bis(lambda: a.angehalten))
        player.zu_ende()
        faden.join(timeout=5)

    def test_umschalten_auf_an_verhindert_das_naechste_anhalten(self):
        # setUp hat den Schalter auf aus gestellt; der Wechsel kommt, während Satz eins rechnet
        a, player = self._auftrag("a"), PufferPlayer(startet_sofort=True)
        b = self._auftrag("b", "Claude fragt.", vorrang=True)

        def beim_rechnen(n):
            if n == 1:
                self.schalter.unlink()
                self.dienst.auftraege.put(b)

        faden = self._ausgeben(a, player, beim_rechnen)
        _warten_bis(lambda: a.angehalten or len(player.audio_buffer) == 3)
        time.sleep(2 * self.s.ABLAUF_RUNDE)
        self.assertFalse(a.angehalten)
        player.zu_ende()
        faden.join(timeout=5)
        self.assertEqual(self._reihe(), [b])

    def test_stopp_ohne_eigene_auftraege_beendet_die_laufende_antwort(self):
        # Der Ausweg, wenn eine lange Antwort die Rückfrage aufhält: Stopp trifft, was klingt
        self.schalter.unlink()
        a, player = self._auftrag("a"), PufferPlayer()
        self.dienst.aktuell = a
        faden = self._ausgeben(a, player)
        self.assertTrue(_warten_bis(lambda: player.stream is not None))
        b = self._auftrag("b", "Claude fragt.", vorrang=True)
        self.dienst.auftraege.put(b)
        self.assertEqual(self.dienst._stoppen("d", True), "aktuell")
        faden.join(timeout=5)
        self.assertFalse(faden.is_alive())
        self.assertTrue(a.abbruch.is_set())
        self.assertEqual(self._reihe(), [b])
        self.assertTrue(self.dienst._uebernehmen(self.dienst.auftraege.get_nowait()))

    def test_status_nennt_den_schalter(self):
        self.assertIs(self.dienst._bearbeiten({"cmd": "status"})["ausreden"], False)
        self.schalter.unlink()
        self.assertIs(self.dienst._bearbeiten({"cmd": "status"})["ausreden"], True)

    def test_gesperrter_ordner_gilt_als_an_und_wirft_nichts(self):
        # Als root (Docker) sperrt chmod nichts, deshalb zählt nur, dass keine Ausnahme kommt
        self.ordner.chmod(0)
        try:
            ausreden = self.s._ausreden()
        finally:
            self.ordner.chmod(0o700)
        if os.geteuid():
            self.assertTrue(ausreden)


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class Abloesen(unittest.TestCase):
    """Ein Auftrag mit abloesen (Stop, Rückfrage, Freigabe, Abbruch einer Sitzung) beendet die
    älteren Aufträge mit Vorrang derselben Quelle: Sie sind erledigt. Gewöhnliche Antworten,
    fremde Quellen, gelieferte und jüngere Aufträge bleiben (Backlog B15)."""

    T = 1_797_500_000_000  # Epoch-ms, Start eines Hooks

    def setUp(self):
        import numpy as np
        import sprechdienst
        self.np = np
        self.s = sprechdienst
        self.dienst = sprechdienst.Dienst(Path(tempfile.gettempdir()) / "unbenutzt.sock", 60)
        self.ordner = Path(tempfile.mkdtemp(prefix="abloesen"))
        ausreden_aus(self.ordner)
        patch = unittest.mock.patch.object(sprechdienst, "LETZTE_PCM", self.ordner / "letzte.pcm")
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(shutil.rmtree, self.ordner, ignore_errors=True)

    def _auftrag(self, quelle: str = "a", zeit: int = 0, vorrang: bool = False, **weitere):
        """Auftrag, der zur Zeit T + zeit (ms) entstand."""
        return self.s.Auftrag(text=weitere.pop("text", "Claude fragt, welche Farbe es sein soll."),
                              stimme="erzaehler", tempo=1.0, mit_atem=True,
                              runde=self.dienst.runde, quelle=quelle, vorrang=vorrang,
                              eingang_ms=self.T + 60_000, abloesen_ms=self.T + zeit, **weitere)

    def _reihe(self) -> list:
        with self.dienst.auftraege.mutex:
            return list(self.dienst.auftraege.queue)

    def _endzeilen(self, protokoll) -> list[dict]:
        return [json.loads(z.split("Auftrag: ", 1)[1]) for z in protokoll.output
                if "Auftrag: " in z]

    def test_trifft_wartende_abgeholte_und_laufende_mit_vorrang_derselben_quelle(self):
        frage = self._auftrag(vorrang=True)
        antwort = self._auftrag(zeit=1)  # gewöhnlich, bleibt (entschieden v0.7.0)
        fremd = self._auftrag("b", zeit=2, vorrang=True)
        for x in (antwort, frage, fremd):
            self.dienst.auftraege.put(x)
        # Gewöhnlich, aber vom Vorrang seiner Quelle auf Stufe VORRANG gezogen: zählt nicht
        self.assertEqual(antwort.stufe, self.s.VORRANG)
        abgeholt = self.dienst.in_arbeit = self._auftrag(zeit=3, vorrang=True)
        laufend = self.dienst.aktuell = self._auftrag(zeit=4, vorrang=True)
        player = self.dienst.player = PufferPlayer()
        player.queue_audio(self.np.ones(10, self.np.float32))
        player.start_stream()
        with self.assertLogs("sprechdienst", "INFO") as protokoll:
            self.dienst._abloesen(self._auftrag(zeit=10))
        for x in (frage, abgeholt, laufend):
            self.assertTrue(x.abgeloest and x.vorbei(self.dienst.runde))
        for x in (antwort, fremd):
            self.assertFalse(x.abgeloest or x.vorbei(self.dienst.runde))
        self.assertEqual(player.buffered_samples(), 0)  # der laufende ist stumm
        self.assertIn("3 Auftrag/Aufträge", "\n".join(protokoll.output))

    def test_kein_flush_ohne_eigenen_laufenden_auftrag(self):
        # Gerade spielt eine andere Sitzung: Ihr Ton bleibt, auch wenn Wartende abgelöst werden
        self.dienst.auftraege.put(self._auftrag(vorrang=True))
        self.dienst.aktuell = self._auftrag("b", vorrang=True)
        player = self.dienst.player = PufferPlayer()
        player.queue_audio(self.np.ones(10, self.np.float32))
        self.dienst._abloesen(self._auftrag(zeit=10))
        self.assertEqual(player.buffered_samples(), 10)

    def test_juengere_und_gelieferte_bleiben(self):
        juenger = self._auftrag(zeit=20, vorrang=True)
        self.dienst.auftraege.put(juenger)
        geliefert = self.dienst.aktuell = self._auftrag(ziel=unittest.mock.Mock())
        self.dienst._abloesen(self._auftrag(zeit=10))
        self.assertFalse(juenger.vorbei(self.dienst.runde))
        self.assertFalse(geliefert.vorbei(self.dienst.runde))
        geliefert.ziel.shutdown.assert_not_called()

    def test_aelterer_der_spaeter_eintrifft_endet_bei_der_uebernahme(self):
        # Zwei Freigaben derselben Sitzung haben sich auf dem Weg überholt
        self.dienst._abloesen(self._auftrag(zeit=10))
        aelter = self._auftrag(zeit=5, vorrang=True)
        juenger = self._auftrag(zeit=15, vorrang=True)
        gewoehnlich = self._auftrag(zeit=5)
        with self.assertLogs("sprechdienst", "INFO") as protokoll:
            self.assertFalse(self.dienst._uebernehmen(aelter))
        self.assertTrue(aelter.fertig.is_set())
        self.assertEqual([z["grund"] for z in self._endzeilen(protokoll)], ["abgeloest"])
        self.assertTrue(self.dienst._uebernehmen(juenger))
        self.assertTrue(self.dienst._uebernehmen(gewoehnlich))
        # Die Grenze geht nie zurück
        self.dienst._abloesen(self._auftrag(zeit=1))
        self.assertEqual(self.dienst._abgeloest["a"], self.T + 10)

    def test_freigabe_eines_subagenten_bleibt_beim_stop_des_hauptfadens(self):
        # Der Subagent wartet noch, auch wenn Claude selbst fertig ist
        frage = self._auftrag(vorrang=True)
        wartend = self._auftrag(vorrang=True, subagent=True)
        for x in (frage, wartend):
            self.dienst.auftraege.put(x)
        laufend = self.dienst.aktuell = self._auftrag(vorrang=True, subagent=True)
        player = self.dienst.player = PufferPlayer()
        player.queue_audio(self.np.ones(10, self.np.float32))
        self.dienst._abloesen(self._auftrag(zeit=10))
        self.assertTrue(frage.abgeloest)
        for x in (wartend, laufend):
            self.assertFalse(x.abgeloest or x.vorbei(self.dienst.runde))
        self.assertEqual(player.buffered_samples(), 10)
        # Auch bei der Übernahme, wenn der Stop sie überholt hat
        self.assertTrue(self.dienst._uebernehmen(self._auftrag(zeit=5, vorrang=True,
                                                               subagent=True)))
        # Eine jüngere Freigabe aus einem Subagenten löst sie weiter ab
        self.dienst.aktuell = laufend
        self.dienst._abloesen(self._auftrag(zeit=20, subagent=True))
        self.assertTrue(wartend.abgeloest and laufend.abgeloest)
        self.assertEqual(player.buffered_samples(), 0)
        self.assertFalse(self.dienst._uebernehmen(self._auftrag(zeit=15, vorrang=True,
                                                                subagent=True)))

    def test_angehaltene_freigabe_bleibt_gekennzeichnet(self):
        frage = self.dienst.aktuell = self._auftrag(subagent=True)
        self.dienst.player = PufferPlayer()
        self.dienst.auftraege.put(self._auftrag("b", vorrang=True))
        self.assertTrue(self.dienst._anhalten(frage, [("Rest.", True, None)], []))
        self.assertTrue(frage.rest.subagent)

    def test_luecke_zwischen_abholen_und_in_arbeit(self):
        frage = self._auftrag(vorrang=True)
        self.dienst.auftraege.put(frage)
        self.assertIs(self.dienst.auftraege.get_nowait(), frage)  # in keiner Liste
        self.dienst._abloesen(self._auftrag(zeit=10))
        self.assertFalse(frage.vorbei(self.dienst.runde))
        self.assertFalse(self.dienst._uebernehmen(frage))
        self.assertTrue(frage.abgeloest)

    def test_fortsetzung_teilt_den_abbruch(self):
        frage = self._auftrag(vorrang=True)
        rest = self._auftrag(vorrang=True, fortsetzung=True, plan=[("Satz.", True)],
                             abbruch=frage.abbruch, fertig=frage.fertig,
                             ergebnis=frage.ergebnis)
        self.dienst.auftraege.put(rest)
        self.dienst._abloesen(self._auftrag(zeit=10))
        self.assertTrue(frage.vorbei(self.dienst.runde) and rest.vorbei(self.dienst.runde))
        with self.assertLogs("sprechdienst", "INFO") as protokoll:
            self.assertFalse(self.dienst._uebernehmen(self.dienst.auftraege.get_nowait()))
        zeile, = self._endzeilen(protokoll)
        self.assertEqual((zeile["grund"], zeile.get("fortsetzung")), ("abgeloest", True))
        self.assertTrue(frage.ergebnis["abgebrochen"])

    def test_zeit_ms(self):
        a = self.s.Auftrag(text="x", stimme="erzaehler", tempo=1.0, mit_atem=True, runde=0,
                           eingang_ms=self.T)
        self.assertEqual(a.zeit_ms, self.T)
        a.kette_aufruf_ms = self.T - 5
        self.assertEqual(a.zeit_ms, self.T - 5)
        a.abloesen_ms = self.T - 9
        self.assertEqual(a.zeit_ms, self.T - 9)
        a.abloesen_ms = self.T + 9  # nie nach dem Eingang
        self.assertEqual(a.zeit_ms, self.T)

    def test_protokoll_und_eingang(self):
        stimme = self.s.qwen.DEFAULT_VOICE
        for wert in ("1", True, -1, 1.5):
            antwort = self.dienst._bearbeiten({"cmd": "sprich", "text": "Hallo.", "quelle": "a",
                                               "stimme": stimme, "abloesen": wert})
            self.assertFalse(antwort["ok"], wert)
        self.assertEqual(self.dienst.auftraege.qsize(), 0)
        frage = self._auftrag(vorrang=True)
        self.dienst.auftraege.put(frage)
        with self.assertLogs("sprechdienst", "INFO") as protokoll:
            antwort = self.dienst._bearbeiten({"cmd": "sprich", "text": "Fertig.", "quelle": "a",
                                               "stimme": stimme, "abloesen": self.T + 10})
        self.assertTrue(antwort["ok"])
        self.assertTrue(frage.abgeloest)
        eingang = json.loads(next(z for z in protokoll.output if "Eingang: " in z)
                             .split("Eingang: ", 1)[1])
        self.assertTrue(eingang["abloesen"])
        # Ohne Quelle wirkt abloesen nicht: Es gäbe nichts, dem es gehört
        andere = self._auftrag("", vorrang=True)
        self.dienst.auftraege.put(andere)
        self.dienst._bearbeiten({"cmd": "sprich", "text": "Fertig.", "stimme": stimme,
                                 "abloesen": self.T + 10})
        self.assertFalse(andere.abgeloest)
        self.assertNotIn("", self.dienst._abgeloest)

    def test_im_ablaufen_eines_vorrangs(self):
        # Ein Vorrang läuft ohne Prüfstellen ab (wait_for_drain); flush beendet das Warten
        frage = self._auftrag(vorrang=True,
                              text="Claude fragt, welche Farbe es sein soll. Erstens Rot.")
        player = self.dienst.player = PufferPlayer()
        self.dienst.auftraege.put(frage)
        self.assertIs(self.dienst.auftraege.get_nowait(), frage)
        self.dienst.aktuell = frage
        patch = unittest.mock.patch.object(self.s.qwen, "synthesize_chunk",
                                           return_value=self.np.ones(2400, self.np.float32))
        patch.start()
        self.addCleanup(patch.stop)
        with self.assertLogs("sprechdienst", "INFO") as protokoll:
            faden = threading.Thread(target=self.dienst._ausgeben,
                                     args=(None, frage, None, "", None), daemon=True)
            faden.start()
            self.assertTrue(_warten_bis(lambda: player.stream is not None))
            self.dienst._abloesen(self._auftrag(zeit=10))
            faden.join(timeout=5)
        self.assertFalse(faden.is_alive())
        zeile, = self._endzeilen(protokoll)
        self.assertEqual(zeile["grund"], "abgeloest")
        self.assertTrue(frage.ergebnis["abgebrochen"])
        self.assertEqual(player.buffered_samples(), 0)

    def test_fertig_gespielt_bleibt_fertig(self):
        frage = self._auftrag(vorrang=True)
        frage.abgeloest = True
        with self.assertLogs("sprechdienst", "INFO") as protokoll:
            self.dienst._ende(frage, "fertig")
        self.assertEqual(self._endzeilen(protokoll)[0]["grund"], "fertig")

    def _zwischensatz(self, quelle: str = "a", zeit: int = 0, **weitere):
        return self.s.Auftrag(text="Ich sehe nach.", stimme="erzaehler", tempo=1.0, mit_atem=True,
                              runde=self.dienst.runde, quelle=quelle, eingang_ms=self.T + 60_000,
                              zwischen_ms=self.T + zeit, **weitere)

    def test_zwischensatz_entfaellt_wenn_die_sitzung_weiter_ist(self):
        wartend, fremd = self._zwischensatz(), self._zwischensatz("b")
        for x in (wartend, fremd):
            self.dienst.auftraege.put(x)
        # Übernommen, aber noch ohne Ton: Auch er entfällt
        rechnet = self.dienst.aktuell = self._zwischensatz(zeit=1)
        self.dienst._abloesen(self._auftrag(zeit=10))
        for x in (wartend, rechnet):
            self.assertTrue(x.abgeloest and x.vorbei(self.dienst.runde))
        self.assertFalse(fremd.vorbei(self.dienst.runde))
        # Einer, der den Stop überholt hat, endet bei der Übernahme
        spaet = self._zwischensatz(zeit=5)
        with self.assertLogs("sprechdienst", "INFO") as protokoll:
            self.assertFalse(self.dienst._uebernehmen(spaet))
        self.assertEqual(self._endzeilen(protokoll)[0]["grund"], "abgeloest")

    def test_klingender_zwischensatz_spielt_zu_ende(self):
        klingt = self.dienst.aktuell = self._zwischensatz()
        klingt.zeiten["eingereiht"] = time.monotonic()
        player = self.dienst.player = PufferPlayer()
        player.queue_audio(self.np.ones(10, self.np.float32))
        self.dienst._abloesen(self._auftrag(zeit=10))
        self.assertFalse(klingt.vorbei(self.dienst.runde))
        self.assertEqual(player.buffered_samples(), 10)

    def test_juengerer_zwischensatz_ersetzt_nur_zwischensaetze(self):
        alt, frage, antwort = (self._zwischensatz(), self._auftrag(vorrang=True),
                               self._auftrag(zeit=1))
        for x in (alt, frage, antwort):
            self.dienst.auftraege.put(x)
        self.dienst._abloesen(self._zwischensatz(zeit=10))
        self.assertTrue(alt.vorbei(self.dienst.runde))
        for x in (frage, antwort):
            self.assertFalse(x.vorbei(self.dienst.runde))
        self.assertTrue(self.dienst._uebernehmen(frage))  # keine Grenze für spätere Rückfragen

    def test_zwischensatz_verfaellt(self):
        for alter, uebernommen in ((1, True), (self.s.ZWISCHEN_HOECHSTENS + 1, False)):
            with self.subTest(alter=alter), \
                    unittest.mock.patch.object(self.s, "_ms_epoch",
                                               return_value=self.T + alter * 1000), \
                    self.assertLogs("sprechdienst", "INFO") as protokoll:
                self.s.log.info("damit assertLogs auch ohne Endzeile etwas hat")
                self.assertEqual(self.dienst._uebernehmen(self._zwischensatz()), uebernommen)
                self.assertEqual([z["grund"] for z in self._endzeilen(protokoll)],
                                 [] if uebernommen else ["verfallen"])
        # Beim Warten auf den Player eines anderen Rechners ebenso
        self.dienst.geraetesperre = unittest.mock.Mock()
        self.dienst.geraetesperre.nehmen.return_value = (False, "")
        satz = self._zwischensatz()  # T liegt lange zurück
        self.assertFalse(self.dienst._sperre_nehmen(satz))
        self.assertTrue(satz.abbruch.is_set())

    def test_zwischensatz_im_protokoll(self):
        anfrage = {"cmd": "sprich", "text": "Ich sehe nach.", "quelle": "a",
                   "stimme": self.s.qwen.DEFAULT_VOICE}
        for wert in ("1", True, -1):
            self.assertFalse(self.dienst._bearbeiten({**anfrage, "zwischen": wert})["ok"], wert)
        with self.assertLogs("sprechdienst", "INFO") as protokoll:
            self.assertTrue(self.dienst._bearbeiten({**anfrage, "zwischen": self.T})["ok"])
        self.assertIn('"zwischen": true', "\n".join(protokoll.output))
        self.dienst._bearbeiten({**anfrage, "quelle": "", "zwischen": self.T})
        self.assertEqual([(a.zwischen_ms, a.angleichen) for a in self._reihe()],
                         [(self.T, True), (0, False)])

    def test_gelieferter_zwischensatz_wird_nur_angeglichen(self):
        # Ob er noch gilt, entscheidet das Hook-Skript; der Dienst löst ihn nicht ab
        auftraege = []
        with unittest.mock.patch.object(self.dienst, "_liefern",
                                        side_effect=lambda a, conn: auftraege.append(a)):
            self.dienst._bearbeiten({"cmd": "sprich", "text": "Ich sehe nach.", "quelle": "a",
                                     "stimme": self.s.qwen.DEFAULT_VOICE, "liefern": True,
                                     "zwischen": self.T}, unittest.mock.Mock())
        self.assertEqual([(a.zwischen_ms, a.angleichen) for a in auftraege], [(0, True)])

    def test_zeitpunkt_aus_der_umgebung_nur_mit_liefern(self):
        def anfrage(*args, wert="1797000000000"):
            with unittest.mock.patch.object(self.s, "dienst_starten", return_value=True), \
                    unittest.mock.patch.object(self.s, "fremden_auftrag_merken",
                                               return_value=""), \
                    unittest.mock.patch.object(self.s, "empfangen", return_value=0) as liefern, \
                    unittest.mock.patch.object(self.s, "senden",
                                               return_value={"ok": True}) as spielen, \
                    unittest.mock.patch.dict(os.environ, {self.s.ZWISCHEN_VARIABLE: wert}), \
                    unittest.mock.patch.object(sys, "argv", ["sprechdienst.py", *args,
                                                             "Ich sehe nach."]):
                self.s.main()
            return (liefern if liefern.called else spielen).call_args.args[0]

        self.assertEqual(anfrage("--quelle", "a", "--liefern")["zwischen"], 1797000000000)
        self.assertNotIn("zwischen", anfrage("--quelle", "a"))
        self.assertNotIn("zwischen", anfrage("--quelle", "a", "--liefern", wert="morgen"))


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class Ergebnis(unittest.TestCase):
    """--bis-ergebnis: Ein Auftrag endet, sobald das Ergebnis seines Werkzeugaufrufs im
    Transkript steht, und nur dann. In den Gegenproben klingt er weiter: Eine offene Rückfrage
    darf nie verstummen."""

    ID = "toolu_01Frage"

    _endzeilen = Abloesen._endzeilen

    def setUp(self):
        import numpy as np
        import sprechdienst
        self.np = np
        self.s = sprechdienst
        self.dienst = sprechdienst.Dienst(Path(tempfile.gettempdir()) / "unbenutzt.sock", 60)
        self.dienst.zustand = "bereit"
        self.ordner = Path(tempfile.mkdtemp(prefix="ergebnis"))
        ausreden_aus(self.ordner)
        self.addCleanup(shutil.rmtree, self.ordner, ignore_errors=True)
        self.addCleanup(self.dienst.ende.set)
        self.datei = self.ordner / "sitzung.jsonl"
        self._schreiben(self._eintrag("assistant", {"type": "tool_use", "id": self.ID,
                                                    "name": "AskUserQuestion", "input": {}}))
        for name, wert in (("LETZTE_PCM", self.ordner / "letzte.pcm"), ("ERGEBNIS_TAKT", 0.01)):
            patch = unittest.mock.patch.object(sprechdienst, name, wert)
            patch.start()
            self.addCleanup(patch.stop)

    @staticmethod
    def _eintrag(art: str, *bloecke: dict) -> str:
        return json.dumps({"type": art, "message": {"content": list(bloecke)}},
                          ensure_ascii=False) + "\n"

    def _ergebnis(self, kennung: str = ID, **weitere) -> str:
        return self._eintrag("user", {"type": "tool_result", "tool_use_id": kennung,
                                      "content": "Blau", **weitere})

    def _schreiben(self, text: str) -> None:
        with open(self.datei, "a", encoding="utf-8") as datei:
            datei.write(text)

    def _auftrag(self, quelle: str = "a", **weitere):
        return self.s.Auftrag(text="Claude fragt, welche Farbe es sein soll. Erstens Rot.",
                              stimme="erzaehler", tempo=1.0, mit_atem=True,
                              runde=self.dienst.runde, quelle=quelle, vorrang=True, **weitere)

    def _beobachten(self, auftrag, nur_erfolg: bool = False) -> threading.Thread:
        faden = threading.Thread(target=self.dienst._ergebnis_abwarten, daemon=True,
                                 args=(auftrag, self.s.ErgebnisLeser(str(self.datei), self.ID),
                                       nur_erfolg))
        faden.start()
        return faden

    def _klingt_weiter(self, auftrag, faden, lebt: bool = True) -> None:
        time.sleep(0.1)  # zehn Runden
        self.assertFalse(auftrag.vorbei(self.dienst.runde) or auftrag.erledigt)
        self.assertEqual(faden.is_alive(), lebt)

    def test_wartender_auftrag_entfaellt_nur_er_selbst(self):
        frage, zweite, antwort = self._auftrag(), self._auftrag(), self._auftrag()
        antwort.vorrang = False
        for x in (frage, zweite, antwort):
            self.dienst.auftraege.put(x)
        fremd = self.dienst.aktuell = self._auftrag("b")
        player = self.dienst.player = PufferPlayer()
        player.queue_audio(self.np.ones(10, self.np.float32))
        faden = self._beobachten(frage)
        self._klingt_weiter(frage, faden)
        self._schreiben(self._ergebnis())
        self.assertTrue(_warten_bis(frage.abbruch.is_set))
        faden.join(timeout=5)
        self.assertFalse(faden.is_alive())
        for x in (zweite, antwort, fremd):
            self.assertFalse(x.vorbei(self.dienst.runde) or x.erledigt)
        self.assertEqual(player.buffered_samples(), 10)  # die fremde Ansage klingt weiter
        with self.assertLogs("sprechdienst", "INFO") as protokoll:
            self.assertFalse(self.dienst._uebernehmen(frage))
        zeile, = self._endzeilen(protokoll)
        self.assertEqual((zeile["grund"], zeile["erledigt"]), ("abgeloest", True))
        self.assertGreaterEqual(zeile["ergebnis_ms"], 0)

    def test_klingender_auftrag_verstummt(self):
        frage = self.dienst.aktuell = self._auftrag()
        player = self.dienst.player = PufferPlayer()
        patch = unittest.mock.patch.object(self.s.qwen, "synthesize_chunk",
                                           return_value=self.np.ones(2400, self.np.float32))
        patch.start()
        self.addCleanup(patch.stop)
        with self.assertLogs("sprechdienst", "INFO") as protokoll:
            spieler = threading.Thread(target=self.dienst._ausgeben,
                                       args=(None, frage, None, "", None), daemon=True)
            spieler.start()
            self.assertTrue(_warten_bis(lambda: player.stream is not None))
            self._beobachten(frage)
            self._schreiben(self._ergebnis())
            spieler.join(timeout=5)
        self.assertFalse(spieler.is_alive())
        self.assertEqual(player.buffered_samples(), 0)
        zeile, = self._endzeilen(protokoll)
        self.assertEqual((zeile["grund"], zeile.get("erledigt")), ("abgeloest", True))

    def test_abgeholter_auftrag_endet_bei_der_uebernahme(self):
        frage = self._auftrag()  # in keiner Liste, wie zwischen get und in_arbeit
        self._schreiben(self._ergebnis())
        self._beobachten(frage).join(timeout=5)
        self.assertFalse(self.dienst._uebernehmen(frage))
        self.assertTrue(frage.fertig.is_set())

    def test_fortsetzung_nach_der_mikrofonpause_verstummt_mit(self):
        frage = self._auftrag()
        rest = self._auftrag(fortsetzung=True, plan=[("Satz.", True)], abbruch=frage.abbruch,
                             fertig=frage.fertig, ergebnis=frage.ergebnis,
                             erledigt=frage.erledigt)
        self.dienst.aktuell = rest
        player = self.dienst.player = PufferPlayer()
        player.queue_audio(self.np.ones(10, self.np.float32))
        self._schreiben(self._ergebnis())
        self._beobachten(frage).join(timeout=5)
        self.assertEqual(player.buffered_samples(), 0)
        with self.assertLogs("sprechdienst", "INFO") as protokoll:
            self.dienst._ende(rest, "abgebrochen")
        zeile, = self._endzeilen(protokoll)
        self.assertEqual((zeile["grund"], zeile["erledigt"], zeile["fortsetzung"]),
                         ("abgeloest", True, True))

    def test_angehaltener_auftrag_gibt_erledigt_weiter(self):
        # _anhalten legt die Fortsetzung selbst an; sie muss dieselbe Liste tragen
        frage = self.dienst.aktuell = self._auftrag()
        frage.vorrang = False
        self.dienst.player = PufferPlayer()
        self.dienst.auftraege.put(self._auftrag("b"))
        self.assertTrue(self.dienst._anhalten(frage, [("Rest.", True, None)], []))
        self.assertIs(frage.rest.erledigt, frage.erledigt)

    def test_anderes_ergebnis_und_blosse_nennung_beenden_nichts(self):
        frage = self._auftrag()
        faden = self._beobachten(frage)
        self._schreiben(self._ergebnis("toolu_02Anderer"))
        self._schreiben(self._ergebnis("toolu_02Anderer", content=f"nennt {self.ID}"))
        self._schreiben(self._eintrag("user", {"type": "text", "text": self.ID}))
        self._schreiben(self._eintrag("assistant", {"type": "tool_result",
                                                    "tool_use_id": self.ID}))
        self._schreiben(f"{self.ID} kein JSON\n[\"{self.ID}\"]\n")
        self._klingt_weiter(frage, faden)
        self._schreiben(self._ergebnis())
        self.assertTrue(_warten_bis(frage.abbruch.is_set))

    def test_fehler_zaehlt_ausser_mit_nur_erfolg(self):
        # Plan in T3 Code: Der Aufruf endet sofort mit einem Fehler, entschieden ist noch nichts
        plan, frage = self._auftrag(), self._auftrag()
        self._schreiben(self._ergebnis(is_error=True))
        faden = self._beobachten(plan, nur_erfolg=True)
        self._klingt_weiter(plan, faden, lebt=False)
        self._beobachten(frage).join(timeout=5)  # mit Esc abgebrochene Rückfrage
        self.assertTrue(frage.erledigt)

    def test_nicht_lesbare_datei_beendet_nur_die_beobachtung(self):
        self.datei.unlink()
        frage = self._auftrag()
        with self.assertLogs("sprechdienst", "ERROR") as protokoll:
            self._klingt_weiter(frage, self._beobachten(frage), lebt=False)
        self.assertNotIn(str(self.ordner), "\n".join(protokoll.output))

    def test_angebrochene_zeile_und_neu_geschriebene_datei(self):
        leser = self.s.ErgebnisLeser(str(self.datei), self.ID)
        self.assertEqual(leser.lesen(), "")
        zeile = self._ergebnis(content="Größe „M“")
        self._schreiben(zeile[:40])
        self.assertEqual(leser.lesen(), "")
        self._schreiben(zeile[40:-1])
        self.assertEqual(leser.lesen(), "")  # ohne Zeilenende noch nicht fertig
        self._schreiben("\n")
        self.assertEqual(leser.lesen(), "erfolg")
        self.datei.write_text(self._ergebnis(is_error=True), encoding="utf-8")
        self.assertEqual(leser.lesen(), "fehler")

    def test_fenster_am_ende_grosser_dateien(self):
        with unittest.mock.patch.object(self.s, "ERGEBNIS_FENSTER", 400):
            self._schreiben(self._eintrag("user", {"type": "text", "text": "ä" * 1000}))
            self._schreiben(self._ergebnis())
            self.assertEqual(self.s.ErgebnisLeser(str(self.datei), self.ID).lesen(), "erfolg")

    def test_faden_endet_mit_auftrag_dienst_und_ladefehler(self):
        fertig, ende, fehler = self._auftrag(), self._auftrag(), self._auftrag()
        faden = self._beobachten(fertig)
        fertig.fertig.set()
        faden.join(timeout=5)
        self.assertFalse(faden.is_alive())
        faden = self._beobachten(fehler)
        self.dienst.zustand = "fehler"
        faden.join(timeout=5)
        self.assertFalse(faden.is_alive())
        self.dienst.zustand = "bereit"
        faden = self._beobachten(ende)
        self.dienst.ende.set()
        faden.join(timeout=5)
        self.assertFalse(faden.is_alive())
        for x in (fertig, ende, fehler):
            self.assertFalse(x.erledigt)

    def test_nachgereichte_kennung(self):
        # --kennung-aus: Die Ansage klingt schon, die Kennung kommt später. Eine unbrauchbare
        # zählt nicht, und ein Ergebnis ohne sie auch nicht
        kennung = self.ordner / "kennung"
        frage = self._auftrag()
        self._schreiben(self._ergebnis())
        faden = threading.Thread(target=self.dienst._ergebnis_abwarten, daemon=True,
                                 args=(frage, self.s.ErgebnisLeser(str(self.datei), ""), False,
                                       str(kennung)))
        faden.start()
        self._klingt_weiter(frage, faden)
        for falsch in ("", "--stopp\n", f"{self.ID} {self.ID}", "x" * 250):
            kennung.write_text(falsch, encoding="utf-8")
            self._klingt_weiter(frage, faden)
        kennung.write_text(self.ID + "\n", encoding="utf-8")
        self.assertTrue(_warten_bis(frage.abbruch.is_set))
        self.assertTrue(frage.erledigt)

    def test_anfrage_mit_nachgereichter_kennung(self):
        kennung = self.ordner / "kennung"
        with self.assertLogs("sprechdienst", "INFO") as protokoll:
            self.assertTrue(self.dienst._bearbeiten({
                "cmd": "sprich", "text": "Claude wartet.", "quelle": "a",
                "stimme": self.s.qwen.DEFAULT_VOICE, "ergebnis_datei": str(self.datei),
                "kennung_datei": str(kennung)})["ok"])
        self.assertIn('"beobachtet": true', "\n".join(protokoll.output))
        auftrag = self.dienst.auftraege.get_nowait()
        self._schreiben(self._ergebnis())
        kennung.write_text(self.ID, encoding="utf-8")
        self.assertTrue(_warten_bis(auftrag.abbruch.is_set))

    def test_anfrage_startet_die_beobachtung(self):
        anfrage = {"cmd": "sprich", "text": "Claude fragt.", "quelle": "a",
                   "stimme": self.s.qwen.DEFAULT_VOICE, "ergebnis_datei": str(self.datei),
                   "ergebnis_id": self.ID}
        with self.assertLogs("sprechdienst", "INFO") as protokoll:
            self.assertTrue(self.dienst._bearbeiten(anfrage)["ok"])
            ohne = {k: w for k, w in anfrage.items() if k != "ergebnis_id"}
            self.assertTrue(self.dienst._bearbeiten(ohne)["ok"])
        zeilen = [json.loads(z.split("Eingang: ", 1)[1]) for z in protokoll.output
                  if "Eingang: " in z]
        self.assertEqual([z.get("beobachtet") for z in zeilen], [True, None])
        mit, ohne = (self.dienst.auftraege.get_nowait() for _ in range(2))
        self._schreiben(self._ergebnis())
        self.assertTrue(_warten_bis(mit.abbruch.is_set))
        self.assertFalse(ohne.vorbei(self.dienst.runde))
        for feld, wert in (("ergebnis_id", 1), ("ergebnis_datei", True), ("nur_erfolg", "nein"),
                           ("ergebnis_ab", "1"), ("ergebnis_ab", -1), ("kennung_datei", 1)):
            self.assertFalse(self.dienst._bearbeiten({**anfrage, feld: wert})["ok"], feld)

    def test_aufruf_schickt_die_felder_nur_zusammen(self):
        def anfrage(*args):
            with unittest.mock.patch.object(self.s, "dienst_starten", return_value=True), \
                    unittest.mock.patch.object(self.s, "senden",
                                               return_value={"ok": True}) as spielen, \
                    unittest.mock.patch.object(sys, "argv", ["sprechdienst.py", *args, "Frage."]):
                self.s.main()
            return spielen.call_args.args[0]

        mit = anfrage("--bis-ergebnis", self.ID, "--transkript", str(self.datei), "--nur-erfolg")
        self.assertEqual((mit["ergebnis_id"], mit["ergebnis_datei"], mit["nur_erfolg"]),
                         (self.ID, str(self.datei), True))
        self.assertEqual(mit["ergebnis_ab"], 0)
        paar = ("--bis-ergebnis", self.ID, "--transkript", str(self.datei))
        self.assertEqual(anfrage(*paar, "--ergebnis-ab", "1700000000000")["ergebnis_ab"],
                         1700000000000)
        self.assertNotIn("ergebnis_id", anfrage())
        aus = ("--kennung-aus", str(self.ordner / "kennung"))
        spaeter = anfrage(*aus, *paar[2:])
        self.assertEqual((spaeter["kennung_datei"], spaeter["ergebnis_datei"]),
                         (aus[1], str(self.datei)))
        self.assertNotIn("ergebnis_id", spaeter)
        # Unvollständig oder ohne Wirkung: ein Fehler statt einer Ansage, die still weiterklingt
        for falsch in (paar[:2], paar[2:], ("--nur-erfolg",), ("--ergebnis-ab", "5"),
                       (*paar, "--liefern"), (*paar, "--datei"), aus, (*paar, *aus),
                       (*aus, *paar[2:], "--liefern")):
            with self.subTest(args=falsch), \
                    unittest.mock.patch.object(self.s, "dienst_starten") as starten, \
                    unittest.mock.patch.object(sys, "argv", ["sprechdienst.py", *falsch, "F."]), \
                    self.assertLogs("sprechdienst", "ERROR"):
                self.assertEqual(self.s.main(), 1)
                starten.assert_not_called()

    def test_ergebnis_von_vor_der_freigabe_zaehlt_nicht(self):
        # Der frühere gleiche Befehl war beim Start des Hooks schon fertig, sein Ergebnis kommt
        # nur verspätet in die Datei: Die offene Freigabe klingt weiter
        def ergebnis(zeit) -> str:
            return json.dumps({**json.loads(self._ergebnis()), "timestamp": zeit}) + "\n"

        ab = 1766500000000  # 2025-12-23T14:26:40Z
        for zeit, erwartet in (("2025-12-23T14:26:39.900Z", ""), (None, ""), ("gestern", ""),
                               ("2025-12-23T14:26:40.100Z", "erfolg")):
            self.datei.write_text(ergebnis(zeit), encoding="utf-8")
            leser = self.s.ErgebnisLeser(str(self.datei), self.ID, ab)
            self.assertEqual(leser.lesen(), erwartet, zeit)

    def test_ablehnung_kurz_vor_der_freigabe_zaehlt(self):
        # Claude Code lehnt den Befehl selbst ab und ruft den Hook erst danach auf. Der Hook sieht
        # die Ablehnung nicht immer, sie kommt womöglich erst nach ihm ins Transkript
        ab = 1766500000000  # 2025-12-23T14:26:40Z
        for zeit, fehler, erwartet in (("2025-12-23T14:26:39.940Z", True, "fehler"),
                                       ("2025-12-23T14:26:39.700Z", True, "fehler"),
                                       ("2025-12-23T14:26:39.699Z", True, ""),
                                       ("2025-12-23T14:26:39.940Z", False, ""),
                                       (None, True, "")):
            self.datei.write_text(json.dumps({**json.loads(self._ergebnis(is_error=fehler)),
                                              "timestamp": zeit}) + "\n", encoding="utf-8")
            leser = self.s.ErgebnisLeser(str(self.datei), self.ID, ab)
            self.assertEqual(leser.lesen(), erwartet, (zeit, fehler))


class Abfrage:
    """Ersatz für mikrofon.py in der Wache: Gerät und Prozesse stellt der Test. Mit einmal
    liefert die Prozessabfrage ihren Treffer nur beim ersten Mal (ein kurzer Zugriff)."""

    def __init__(self, anzeigename):
        self.anzeigename = anzeigename
        self.geraet = False
        self.liste: list | None = []
        self.einmal = False
        self.geraet_fragen = 0
        self.prozess_fragen = 0
        self.ignoriert: set | None = None

    def geraet_laeuft(self):
        self.geraet_fragen += 1
        return self.geraet

    def prozesse(self, ignorieren, ohne_pid):
        self.prozess_fragen += 1
        self.ignoriert = ignorieren
        if self.liste is None:
            return None
        gefunden = [p for p in self.liste if p.bundle not in ignorieren and p.pid != ohne_pid]
        if self.einmal:
            self.liste = []
        return gefunden


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class MikrofonPause(unittest.TestCase):
    """Pause, solange ein anderes Programm das Mikrofon benutzt. Die Abfrage ersetzt Abfrage,
    die Plattform ist darwin gesetzt; so laufen die Tests ohne Mikrofon auch unter Linux. Die
    Zeiten sind verkürzt."""

    S1, S2, S3 = Vorrang.S1, Vorrang.S2, Vorrang.S3

    def setUp(self):
        import numpy as np
        import sprechdienst
        from mikrofon import Prozess, anzeigename
        self.np = np
        self.s = sprechdienst
        self.memos = Prozess(27998, "com.apple.VoiceMemos", "VoiceMemos")
        self.ordner = Path(tempfile.mkdtemp(prefix="mikrofon"))
        ausreden_aus(self.ordner)
        self.addCleanup(shutil.rmtree, self.ordner, ignore_errors=True)
        werte = {"LETZTE_PCM": self.ordner / "letzte.pcm", "MIKROFON_RUNDE": 0.02,
                 "MIKROFON_PROZESSE": 0.05, "MIKROFON_ENTPRELLEN": 0.05,
                 "MIKROFON_NACHLAUF": 0.1, "MIKROFON_BLENDE_HOECHSTENS": 0.01}
        for name, wert in werte.items():
            patch = unittest.mock.patch.object(sprechdienst, name, wert)
            patch.start()
            self.addCleanup(patch.stop)
        umgebung = unittest.mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.ordner)})
        umgebung.start()
        self.addCleanup(umgebung.stop)
        self.dienst = sprechdienst.Dienst(Path(tempfile.gettempdir()) / "unbenutzt.sock", 60)
        self.dienst.pfad = self.ordner / "dienst.sock"  # für die Zustandsdatei
        self.dienst.plattform = "darwin"
        self.abfrage = self.dienst.mikrofon_abfrage = Abfrage(anzeigename)
        self.schalter = self.ordner / sprechdienst.MIKROFON
        self.schalter.write_text("", encoding="utf-8")
        self.faeden: list[threading.Thread] = []
        self.addCleanup(self._aufraeumen)

    def _aufraeumen(self):
        # Erst die Wache beenden: Sie liest LETZTE_PCM bei jedem Zugriff, und ein Faden, der in
        # den nächsten Test hineinläuft, nähme dort dessen Sperre
        self.dienst.ende.set()
        for faden in self.faeden:
            faden.join(timeout=5)
        for halter in list(self.dienst.geraetesperre.halter):
            self.dienst.geraetesperre.freigeben(halter)

    def _wache(self) -> threading.Thread:
        faden = threading.Thread(target=self.dienst._mikrofon_wache, daemon=True)
        faden.start()
        self.faeden.append(faden)
        return faden

    def _belegen(self):
        self.abfrage.geraet = True
        self.abfrage.liste = [self.memos]

    def _freigeben(self):
        self.abfrage.geraet = False
        self.abfrage.liste = []

    def _auftrag(self, quelle: str = "a", text: str = "", **weitere):
        return self.s.Auftrag(text=text or f"{self.S1}\n\n{self.S2} {self.S3}", stimme="erzaehler",
                              tempo=1.0, mit_atem=True, runde=self.dienst.runde, quelle=quelle,
                              **weitere)

    def _reihe(self) -> list:
        with self.dienst.auftraege.mutex:
            return list(self.dienst.auftraege.queue)

    def _ausgeben(self, auftrag, player, beim_rechnen=None) -> threading.Thread:
        self.dienst.player = player
        self.dienst.auftraege.put(auftrag)
        self.assertIs(self.dienst.auftraege.get_nowait(), auftrag)
        aufrufe = []

        def rechnen(*_, **__):
            aufrufe.append(1)
            if beim_rechnen:
                beim_rechnen(len(aufrufe))
            return self.np.ones(2400, self.np.float32)

        patch = unittest.mock.patch.object(self.s.qwen, "synthesize_chunk", side_effect=rechnen)
        patch.start()
        self.addCleanup(patch.stop)
        faden = threading.Thread(target=self.dienst._ausgeben,
                                 args=(None, auftrag, None, "", None), daemon=True)
        faden.start()
        return faden

    def _belegt_fuer_andere(self) -> bool:
        """Ob ein fremder Player die Sperre bekäme; eine eigene Öffnung zählt wie ein fremder
        Prozess, weil flock je offener Datei gilt."""
        import fcntl
        with open(self.ordner / self.s.SPERRE, "a") as f:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return False
            except BlockingIOError:
                return True

    def _stream_reisst_ab(self) -> tuple:
        """Der Stream endet, während noch Ton im Puffer liegt, wie beim Ziehen des Kabels."""
        player = PufferPlayer(startet_sofort=True)
        auftrag = self._auftrag()
        ergebnis = []

        def lauf():
            try:
                ergebnis.append(self.dienst._ausgeben(None, auftrag, None, "", None))
            except self.s.KeinKopfhoerer as e:
                ergebnis.append(e)
        self.dienst.player = player
        self.beim_stopp = []
        echt = player.stop_stream

        def stopp(**kw):
            self.beim_stopp.append(player.buffered_samples())
            echt(**kw)
        player.stop_stream = stopp
        with unittest.mock.patch.object(self.s.qwen, "synthesize_chunk",
                                        return_value=self.np.ones(2400, self.np.float32)):
            faden = threading.Thread(target=lauf, daemon=True)
            faden.start()
            self.assertTrue(_warten_bis(lambda: len(player.audio_buffer) == 3))
            player.playing = False
            player.drain_event.set()
            faden.join(5)
        self.assertFalse(faden.is_alive())
        return auftrag, player, ergebnis[0]

    def test_abgerissener_stream_zaehlt_nicht_als_gesprochen(self):
        auftrag, player, _ = self._stream_reisst_ab()
        self.assertTrue(auftrag.ergebnis["abgebrochen"])
        # Der Rest klänge sonst mit dem nächsten Auftrag
        self.assertEqual(player.buffered_samples(), 0)
        # Geschlossen wird vor dem Leeren, sonst hängen callback und Abbruch in Core Audio
        self.assertGreater(self.beim_stopp[0], 24000)

    def test_abgerissener_stream_mit_nur_kopfhoerer_endet_still(self):
        (self.ordner / self.s.NUR_KOPFHOERER).touch()
        self.assertIsInstance(self._stream_reisst_ab()[2], self.s.KeinKopfhoerer)
        self.assertGreater(self.beim_stopp[0], 24000)

    def _halter(self, inhalt: str | None = None) -> subprocess.Popen:
        """Ein Player eines anderen Rechners hält die Sperre; inhalt sonst mit seiner PID."""
        code = ("import fcntl, os, sys, time\n"
                "f = open(sys.argv[1], 'a+')\n"
                "fcntl.flock(f, fcntl.LOCK_EX)\n"
                "f.seek(0); f.truncate()\n"
                "eigen = '%d %d' % (os.getpid(), time.time())\n"
                "f.write(sys.argv[2] if len(sys.argv) > 2 else eigen)\n"
                "f.flush(); print('bereit', flush=True); time.sleep(30)\n")
        argumente = [sys.executable, "-c", code, str(self.ordner / self.s.SPERRE)]
        halter = subprocess.Popen(argumente + ([inhalt] if inhalt else []),
                                  stdout=subprocess.PIPE, text=True)
        self.addCleanup(halter.stdout.close)
        self.addCleanup(halter.wait)
        self.addCleanup(halter.kill)
        self.assertEqual(halter.stdout.readline().strip(), "bereit")
        return halter

    # Wache

    def test_schalter_aus_fragt_nie(self):
        self.schalter.unlink()
        self._belegen()
        self._wache()
        time.sleep(0.2)
        self.assertEqual((self.abfrage.geraet_fragen, self.abfrage.prozess_fragen), (0, 0))
        self.assertFalse(self.dienst.pause)

    def test_ohne_geraet_keine_prozessabfrage(self):
        # Ohne laufendes Gerät zählt kein Prozess, etwa corespeechd bei „Hey Siri“
        self.abfrage.liste = [self.memos]
        self._wache()
        self.assertTrue(_warten_bis(lambda: self.abfrage.geraet_fragen > 5))
        self.assertEqual(self.abfrage.prozess_fragen, 0)
        self.assertFalse(self.dienst.pause)

    def test_kurzer_treffer_haelt_nicht_an(self):
        self._belegen()
        self.abfrage.einmal = True
        with self.assertLogs("sprechdienst", "INFO") as protokoll:
            self._wache()
            self.assertTrue(_warten_bis(lambda: self.abfrage.prozess_fragen >= 3))
        self.assertFalse(self.dienst.pause)
        self.assertIn("nur kurz belegt", "\n".join(protokoll.output))

    def test_pause_beginnt_und_endet(self):
        self._belegen()
        self._wache()
        self.assertTrue(_warten_bis(lambda: self.dienst.pause))
        self.assertEqual(self.dienst.mikrofon_belegt, ["VoiceMemos"])
        # Die Sperre nimmt _pause_beginnen erst nach pause = True; sofort gefragt, scheiterte der
        # Test unter Linux in rund einem von drei Läufen
        self.assertTrue(_warten_bis(self._belegt_fuer_andere))
        status = self.dienst._bearbeiten({"cmd": "status"})["mikrofon"]
        self.assertEqual((status["an"], status["abfrage"], status["belegt"]),
                         (True, "ok", ["VoiceMemos"]))
        self._freigeben()
        self.assertTrue(_warten_bis(lambda: not self.dienst.pause))
        self.assertFalse(self._belegt_fuer_andere())
        self.assertEqual(self.dienst._mikrofon_status()["seit_s"], None)

    def test_dieselben_namen_wie_das_hook_skript(self):
        sys.path.insert(0, str(REPO / "integrationen" / "claude-code"))
        import claude_sprechen
        self.assertEqual(self.s.MIKROFON, claude_sprechen.MIKROFON)
        self.assertEqual(self.s.MIKROFON_IGNORIEREN, claude_sprechen.MIKROFON_IGNORIEREN)
        # Derselbe Ordner: Der Dienst liest den Schalter neben LETZTE_PCM (hier verlegt), das
        # Hook-Skript neben player.lock
        self.assertEqual(claude_sprechen.player_sperre().parent, Path.home() / ".cache"
                         / "stimmwerk")

    def test_ignorieren_aus_der_einstellungsdatei(self):
        (self.ordner / "stimmwerk").mkdir()
        (self.ordner / "stimmwerk" / "sprechen.conf").write_text(
            'SPRECHEN_MIKROFON_IGNORIEREN="com.apple.VoiceMemos zoom.us"\n', encoding="utf-8")
        self._belegen()
        self._wache()
        self.assertTrue(_warten_bis(lambda: self.abfrage.prozess_fragen >= 3))
        self.assertEqual(self.abfrage.ignoriert, {"com.apple.VoiceMemos", "zoom.us"})
        self.assertFalse(self.dienst.pause)

    def test_unbekannt_gilt_als_frei(self):
        self.abfrage.geraet = None
        self._wache()
        self.assertTrue(_warten_bis(lambda: self.dienst.mikrofon_stand == "unbekannt"))
        self.abfrage.geraet = True
        self.abfrage.liste = None
        time.sleep(0.2)
        self.assertFalse(self.dienst.pause)
        self.assertEqual(self.dienst.mikrofon_stand, "unbekannt")

    def test_schalter_aus_in_der_pause(self):
        self.dienst.player = PufferPlayer()
        self._belegen()
        self._wache()
        self.assertTrue(_warten_bis(lambda: self.dienst.pause))
        self.schalter.unlink()
        self.assertTrue(_warten_bis(lambda: not self.dienst.pause))
        self.assertFalse(self._belegt_fuer_andere())
        self.assertEqual(self.dienst.player.blende, 1.0)

    def test_fehler_in_der_abfrage_beendet_die_pause(self):
        self._belegen()
        self._wache()
        self.assertTrue(_warten_bis(lambda: self.dienst.pause))
        with self.assertLogs("sprechdienst", "ERROR"):
            self.abfrage.geraet_laeuft = unittest.mock.Mock(side_effect=OSError("kaputt"))
            self.assertTrue(_warten_bis(lambda: not self.dienst.pause))
        self.assertFalse(self._belegt_fuer_andere())

    def test_tote_wache(self):
        # Hängt Core Audio, meldet sich die Wache nicht mehr; der Sprecher spricht weiter
        player = self.dienst.player = PufferPlayer()
        self.dienst._pause_beginnen(["zoom.us"])
        player.blende = 0.0
        self.dienst.mikrofon_bestaetigt = time.monotonic() - self.s.MIKROFON_VERALTET - 1
        with self.assertLogs("sprechdienst", "WARNING"):
            self.assertFalse(self.dienst._mikrofon_haelt_an())
        self.assertFalse(self.dienst.pause)
        self.assertEqual(player.blende, 1.0)
        self.assertFalse(self._belegt_fuer_andere())

    # Vor dem Auftrag

    def test_belegt_vor_dem_auftrag_klingt_nichts(self):
        self._belegen()
        self._wache()
        a = self._auftrag()
        self.assertTrue(self.dienst._zurueckstellen(a))
        self.assertEqual(self._reihe(), [a])
        self.assertTrue(self.dienst._mikrofon_haelt_an())
        self.assertTrue(_warten_bis(lambda: self.dienst.pause))

    def test_frei_vor_dem_auftrag(self):
        self._wache()
        a = self._auftrag()
        self.assertFalse(self.dienst._zurueckstellen(a))
        self.assertEqual(self._reihe(), [])
        self.assertFalse(self.dienst._mikrofon_haelt_an())

    def test_treffer_vor_dem_auftrag_beendet_keinen_fremden_player(self):
        # Nur ein Treffer, kein zweiter: keine Pause und kein Signal an den Player dort
        halter = self._halter()
        self._belegen()
        self.abfrage.einmal = True
        self._wache()
        with self.assertLogs("sprechdienst", "INFO"):
            self.assertTrue(self.dienst._zurueckstellen(self._auftrag()))
            self.assertTrue(_warten_bis(lambda: not self.dienst._mikrofon_treffer))
        self.assertFalse(self.dienst.pause)
        self.assertIsNone(halter.poll())

    def test_ohne_mikrofon_py_spielt_der_dienst(self):
        self.dienst.mikrofon_abfrage = None
        with unittest.mock.patch.dict(sys.modules, {"mikrofon": None}), \
                self.assertLogs("sprechdienst", "WARNING"):
            self.assertIsNone(self.dienst._mikrofon_laden())
        self.assertEqual(self.dienst.mikrofon_stand, "fehlt")
        self.assertFalse(self.dienst._zurueckstellen(self._auftrag()))

    # Mitten im Auftrag

    def _pause_beim_rechnen(self, n_pause: int):
        """Langsames Gerät: Der Player spielt, sobald etwas da ist; beim Rechnen des Satzes
        n_pause wird das Mikrofon belegt, und das Rechnen wartet, bis die Pause gilt."""
        a, player = self._auftrag(), PufferPlayer(startet_sofort=True)
        self._wache()

        def beim_rechnen(n):
            if n == n_pause:
                self._belegen()
                self.assertTrue(_warten_bis(lambda: self.dienst.pause))

        faden = self._ausgeben(a, player, beim_rechnen)
        faden.join(timeout=5)
        self.assertFalse(faden.is_alive())
        return a, player

    def test_belegt_waehrend_gerechnet_wird(self):
        a, player = self._pause_beim_rechnen(2)
        self.assertEqual(len(player.audio_buffer), 0)
        self.assertEqual(player.blende, 0.0)
        (rest,) = self._reihe()
        # Der angespielte erste Satz kommt von vorn, der zweite mit fertigem Ton, kein Satz doppelt
        self.assertEqual([e[:2] for e in rest.plan],
                         [(self.S1, True), (self.S2, False), (self.S3, True)])
        self.assertEqual([len(e) for e in rest.plan], [3, 3, 2])
        self.assertTrue(a.angehalten)
        self.assertIs(self.dienst._pausiert, rest)
        self.assertEqual(rest.stufe, self.s.FORTSETZUNG)
        # Was nicht klang, steht nicht in „Nochmal“, und audio_s zählt es nicht
        self.assertFalse((self.ordner / "letzte.pcm").exists())
        self.assertEqual(a.ergebnis["audio_s"], 0.0)

    def _pause_im_ablaufen(self, a):
        player = PufferPlayer()
        self._wache()
        faden = self._ausgeben(a, player)
        self.assertTrue(_warten_bis(lambda: player.stream is not None))
        player.anspielen()
        self._belegen()
        faden.join(timeout=5)
        self.assertFalse(faden.is_alive())
        self.assertEqual(len(player.audio_buffer), 0)
        return player

    def test_alles_gerechnet_pause_im_ablaufen(self):
        a = self._auftrag()
        self._pause_im_ablaufen(a)
        (rest,) = self._reihe()
        self.assertEqual([e[:2] for e in rest.plan],
                         [(self.S1, True), (self.S2, False), (self.S3, True)])
        self.assertTrue(all(len(e) == 3 for e in rest.plan))
        self.assertTrue(a.angehalten)
        self.assertFalse(a.ergebnis["abgebrochen"])

    def test_rueckfrage_pausiert_und_behaelt_vorrang(self):
        a = self._auftrag(vorrang=True, text=f"{self.S1} {self.S2}")
        self._pause_im_ablaufen(a)
        (rest,) = self._reihe()
        self.assertTrue(rest.vorrang)
        self.assertEqual(rest.stufe, self.s.VORRANG)
        # Eine neue Antwort einer anderen Quelle kommt danach
        b = self._auftrag("b")
        self.dienst.auftraege.put(b)
        self.assertEqual(self._reihe(), [rest, b])

    def test_vorrang_vor_der_pause_kein_satz_doppelt(self):
        # Erst hält eine Rückfrage die Antwort an, dann das Mikrofon den Satz, der noch klang
        a, player = self._auftrag(), PufferPlayer()
        self._wache()
        faden = self._ausgeben(a, player)
        self.assertTrue(_warten_bis(lambda: player.stream is not None))
        player.anspielen()
        b = self._auftrag("b", "Claude fragt.", vorrang=True)
        self.dienst.auftraege.put(b)
        self.assertTrue(_warten_bis(lambda: a.angehalten))
        self._belegen()
        faden.join(timeout=5)
        self.assertFalse(faden.is_alive())
        b_, rest = self._reihe()
        self.assertIs(b_, b)
        self.assertEqual([e[:2] for e in rest.plan],
                         [(self.S1, True), (self.S2, False), (self.S3, True)])
        self.assertIs(self.dienst._pausiert, rest)

    # In der Pause

    def _in_der_pause(self) -> tuple:
        """Pause mit einer angehaltenen Antwort von a in der Warteschlange."""
        a = self._auftrag()
        self.dienst.auftraege.put(a)
        self.dienst.auftraege.get_nowait()
        self.dienst.pause = True
        self.dienst.mikrofon_bestaetigt = time.monotonic() + 60
        self.assertTrue(self.dienst._anhalten(a, [(self.S2, False), (self.S3, True)], [],
                                              self.s.MIKROFON))
        return a, a.rest

    def test_fortsetzung_traegt_das_projekt(self):
        # Wird das Projekt während der Pause stumm, verwirft die Übernahme den Rest
        a = self._auftrag(projekt="notizen")
        self.dienst.auftraege.put(a)
        self.dienst.auftraege.get_nowait()
        self.dienst.pause = True
        self.dienst.mikrofon_bestaetigt = time.monotonic() + 60
        self.assertTrue(self.dienst._anhalten(a, [(self.S2, False), (self.S3, True)], [],
                                              self.s.MIKROFON))
        self.assertEqual(a.rest.projekt, "notizen")
        self.assertFalse(self.dienst._projekt_still(a.rest))
        (self.ordner / self.s.STUMM_PROJEKTE).write_text(f"{int(time.time()) + 600}\tnotizen\n",
                                                         encoding="utf-8")
        self.assertTrue(self.dienst._projekt_still(a.rest))
        self.assertTrue(a.fertig.is_set())
        self.assertTrue(a.ergebnis["abgebrochen"])

    def test_stoppwort_einer_anderen_sitzung_trifft_die_angehaltene_antwort(self):
        a, rest = self._in_der_pause()
        self.assertEqual(self.dienst._stoppen("b", sonst_aktuell=True), "aktuell")
        self.assertTrue(rest.vorbei(self.dienst.runde))
        self.assertTrue(self.dienst._mikrofon_haelt_an())
        self.assertEqual(self._reihe(), [])
        # --warten kehrt zurück, mit abgebrochen
        self.assertTrue(a.fertig.is_set())
        self.assertTrue(a.ergebnis["abgebrochen"])

    def test_stopp_der_eigenen_quelle_in_der_pause(self):
        a, _ = self._in_der_pause()
        self.assertEqual(self.dienst._stoppen("a"), "eigene")
        self.dienst._mikrofon_haelt_an()
        self.assertTrue(a.fertig.is_set())
        self.assertTrue(a.ergebnis["abgebrochen"])

    def test_stopp_ohne_quelle_meldet_abgebrochen(self):
        a, _ = self._in_der_pause()
        self.assertEqual(self.dienst._stoppen(), "alle")
        self.assertTrue(a.fertig.is_set())
        self.assertTrue(a.ergebnis["abgebrochen"])

    def test_verfallen_nach_wartezeit_rueckfrage_bleibt_laenger(self):
        self.dienst.pause = True
        self.dienst.mikrofon_bestaetigt = time.monotonic() + 60
        alt = time.monotonic() - self.s.MIKROFON_HOECHSTENS - 1
        antwort = self._auftrag("a", wartet_seit=alt)
        frage_alt = self._auftrag("b", "Erste Frage.", vorrang=True, wartet_seit=alt)
        frage_neu = self._auftrag("b", "Zweite Frage.", vorrang=True, wartet_seit=alt)
        frisch = self._auftrag("c")
        for x in (antwort, frage_alt, frage_neu, frisch):
            self.dienst.auftraege.put(x)
        with self.assertLogs("sprechdienst", "INFO") as protokoll:
            self.dienst._pause_aufraeumen()
        self.assertEqual(self._reihe(), [frage_neu, frisch])
        self.assertTrue(antwort.fertig.is_set() and frage_alt.fertig.is_set())
        self.assertEqual(sum("Pause verfallen" in z for z in protokoll.output), 2)
        # Je verfallenem Auftrag genau eine Endzeile, nicht zusätzlich gestoppt
        enden = [json.loads(z.split("Auftrag: ", 1)[1]) for z in protokoll.output
                 if "Auftrag: {" in z]
        self.assertEqual(sorted(e["grund"] for e in enden), ["verfallen", "verfallen"])
        frage_neu.wartet_seit = time.monotonic() - self.s.MIKROFON_HOECHSTENS_VORRANG - 1
        with self.assertLogs("sprechdienst", "INFO"):
            self.dienst._pause_aufraeumen()
        self.assertEqual(self._reihe(), [frisch])

    def test_zustandsdatei_traegt_belegt_nur_in_der_pause(self):
        def lesen():
            return json.loads(self.dienst.zustand_datei().read_text(encoding="utf-8"))

        self.dienst._zustand_melden()
        self.assertNotIn("mikrofon_belegt", lesen())
        self.dienst._pause_beginnen(["zoom.us"])
        self.assertEqual(lesen()["mikrofon_belegt"], ["zoom.us"])
        self.dienst._pause_beenden("frei")
        self.assertNotIn("mikrofon_belegt", lesen())

    # Sperre des Players

    def test_sperre_bleibt_vom_auftrag_zur_pause(self):
        sperre = self.dienst.geraetesperre
        self.assertTrue(sperre.nehmen("auftrag")[0])
        self.dienst._pause_beginnen(["zoom.us"])
        sperre.freigeben("auftrag")
        self.assertTrue(self._belegt_fuer_andere())
        self.dienst._pause_beenden("frei")
        self.assertFalse(self._belegt_fuer_andere())

    def test_fremder_player_bekommt_sigterm(self):
        halter = self._halter()
        with self.assertLogs("sprechdienst", "INFO") as protokoll:
            self.dienst._pause_beginnen(["zoom.us"])
        self.assertEqual(halter.wait(timeout=5), -15)
        self.assertIn("pause", self.dienst.geraetesperre.halter)
        self.assertTrue(self._belegt_fuer_andere())
        self.assertIn("für die Pause beendet", "\n".join(protokoll.output))

    def test_kein_signal_an_null_eigene_pid_und_dienst(self):
        for inhalt in ("0 1700000000", f"{os.getpid()} 1700000000",
                       f"{self.s.SPERRE_HALTER} 1700000000"):
            with self.subTest(inhalt=inhalt):
                halter = self._halter(inhalt)
                with unittest.mock.patch.object(self.s, "MIKROFON_SPERRE_FRIST", 0.1), \
                        unittest.mock.patch.object(self.s.os, "kill") as kill, \
                        self.assertLogs("sprechdienst", "INFO"):
                    self.dienst._pause_beginnen(["zoom.us"])
                kill.assert_not_called()
                self.assertNotIn("pause", self.dienst.geraetesperre.halter)
                self.dienst._pause_beenden("frei")
                halter.kill()
                halter.wait()

    def test_blende_im_callback(self):
        class Basis:
            def __init__(self, sample_rate=24000):
                pass

            def callback(self, outdata, frames, time_info, status):
                outdata.fill(1.0)

        player = self.s.mit_lautstaerke(Basis)()
        block = self.np.zeros((8, 1), self.np.float32)
        player.faktor = 0.25
        player.blende = 0.0
        player.callback(block, 8, None, None)
        self.assertAlmostEqual(float(block[0, 0]), 1.0)
        self.assertAlmostEqual(float(block[-1, 0]), 0.0)
        player.callback(block, 8, None, None)
        self.assertTrue(self.np.all(block == 0.0))
        player.blende = 1.0
        player.callback(block, 8, None, None)
        self.assertAlmostEqual(float(block[-1, 0]), 0.25)


class HandPause(unittest.TestCase):
    """Pause von Hand (Befehl pause). Aufbau und Hilfen wie MikrofonPause; der Verlauf liegt im
    Testordner."""

    S1, S2, S3 = Vorrang.S1, Vorrang.S2, Vorrang.S3
    _aufraeumen, _wache = MikrofonPause._aufraeumen, MikrofonPause._wache
    _belegen, _freigeben = MikrofonPause._belegen, MikrofonPause._freigeben
    _auftrag, _reihe = MikrofonPause._auftrag, MikrofonPause._reihe
    _ausgeben, _halter = MikrofonPause._ausgeben, MikrofonPause._halter
    _belegt_fuer_andere = MikrofonPause._belegt_fuer_andere

    def setUp(self):
        MikrofonPause.setUp(self)
        umgebung = unittest.mock.patch.dict(os.environ, {"HOME": str(self.ordner)})
        umgebung.start()
        self.addCleanup(umgebung.stop)
        self.verlauf = self.ordner / ".cache" / "stimmwerk" / "verlauf"
        self.verlauf.mkdir(parents=True)

    def _schalten(self, aktion: str = "um") -> tuple:
        antwort = self.dienst._bearbeiten({"cmd": "pause", "aktion": aktion})
        self.assertTrue(antwort["ok"], antwort)
        return antwort["pause"], antwort["grund"]

    def _wartet(self, quelle: str = "a", text: str = "Hallo.", kennung: str = "", **weitere):
        """Ein angenommener Auftrag in der Warteschlange, mit kennung samt Eintrag im Verlauf."""
        if kennung:
            (self.verlauf / f"{kennung}.json").write_text(json.dumps(
                {"zeit": time.time(), "text": text, "quelle": quelle, "still": ""}),
                encoding="utf-8")
        a = self._auftrag(quelle, text, anfrage={"text": text, "verlauf_kennung": kennung},
                          **weitere)
        self.dienst._angenommen[id(a)] = a
        self.dienst.auftraege.put(a)
        return a

    def _still(self, kennung: str) -> str:
        return json.loads((self.verlauf / f"{kennung}.json").read_text(encoding="utf-8"))["still"]

    def _zustand(self) -> dict:
        return json.loads(self.dienst.zustand_datei().read_text(encoding="utf-8"))

    def test_ohne_etwas_zu_tun_keine_pause(self):
        self.assertEqual(self._schalten(), (False, "leer"))
        self.assertEqual(self._schalten("aus"), (False, "schon"))
        self.assertFalse(self.dienst.pause)
        self.assertFalse(self._belegt_fuer_andere())
        self.assertFalse(self.dienst._bearbeiten({"cmd": "pause", "aktion": "x"})["ok"])
        self.assertFalse(self.dienst._bearbeiten({"cmd": "pause"})["ok"])

    def test_haelt_an_und_beginnt_den_satz_von_vorn(self):
        # Auch ohne Mikrofonschalter und ohne Wache
        self.schalter.unlink()
        a, player = self._auftrag(), PufferPlayer()
        self.dienst._angenommen[id(a)] = a
        faden = self._ausgeben(a, player)
        self.assertTrue(_warten_bis(lambda: player.stream is not None))
        player.anspielen()
        self.assertEqual(self._schalten(), (True, ""))
        faden.join(timeout=5)
        self.assertFalse(faden.is_alive())
        self.assertEqual(len(player.audio_buffer), 0)
        (rest,) = self._reihe()
        self.assertEqual([e[:2] for e in rest.plan],
                         [(self.S1, True), (self.S2, False), (self.S3, True)])
        self.assertTrue(self.dienst._mikrofon_haelt_an())
        self.assertTrue(self._belegt_fuer_andere())
        self.assertIn("pause", self._zustand())
        self.assertNotIn("mikrofon_belegt", self._zustand())
        self.assertEqual(self._schalten("an"), (True, "schon"))
        self.assertEqual(self._schalten(), (False, ""))
        self.assertFalse(self.dienst._mikrofon_haelt_an())
        self.assertFalse(self._belegt_fuer_andere())
        self.assertEqual(player.blende, 1.0)
        self.assertNotIn("pause", self._zustand())

    def test_status_zaehlt_wartende_und_rueckfragen(self):
        self.assertIsNone(self.dienst._bearbeiten({"cmd": "status"})["pause"])
        self._wartet("a")
        self._wartet("b")
        self._wartet("c", vorrang=True)
        self._schalten()
        status = self.dienst._bearbeiten({"cmd": "status"})
        self.assertEqual((status["pause"]["warten"], status["pause"]["rueckfragen"]), (2, 1))
        self.assertEqual(status["pause"]["bis_ms"] - status["pause"]["seit_ms"],
                         self.s.HAND_HOECHSTENS * 1000)
        self.assertEqual((status["mikrofon"]["belegt"], status["mikrofon"]["seit_s"]), ([], None))
        self.assertEqual(self._reihe()[0].quelle, "c")  # nach Weiter kommt die Rückfrage zuerst

    def test_schon_abgeholter_auftrag_wartet_auch(self):
        self.schalter.unlink()
        self._wartet()
        a = self.dienst.auftraege.get_nowait()
        self._schalten()
        self.assertTrue(self.dienst._zurueckstellen(a))
        self.assertEqual(self._reihe(), [a])

    def test_ein_anderer_rechner_spielt(self):
        halter = self._halter()
        self._wartet()
        self.assertEqual(self._schalten(), (False, "fremd"))
        self.assertFalse(self.dienst.pause)
        self.assertIsNone(halter.poll())  # und bekommt kein Signal

    def test_stopp_verwirft_die_antwort_die_pause_bleibt(self):
        a = self._wartet("a")
        self.dienst.auftraege.get_nowait()
        b = self._wartet("b")
        self._schalten()
        self.assertTrue(self.dienst._anhalten(a, [(self.S2, False)], [], self.s.MIKROFON))
        antwort = self.dienst._bearbeiten({"cmd": "stopp", "quelle": "taste",
                                           "sonst_aktuell": True})
        self.assertEqual(antwort["getroffen"], "aktuell")
        self.assertTrue(self.dienst._mikrofon_haelt_an())
        self.assertTrue(self.dienst.pause)
        self.assertEqual(self._reihe(), [b])

    def test_stumm_verwirft_alles_beendet_sie_und_vermerkt(self):
        self._wartet("a", kennung="1-1")
        self._schalten()
        (self.ordner / self.s.STUMM).write_text("0\n", encoding="utf-8")
        self.dienst._bearbeiten({"cmd": "stopp"})
        self.assertEqual((self._reihe(), self.dienst.pause), ([], False))
        self.assertFalse(self._belegt_fuer_andere())
        self.assertEqual(self._still("1-1"), "stumm")
        # Ein Stopp für alle ohne Stummschalter war gewollt: kein Vermerk
        (self.ordner / self.s.STUMM).unlink()
        self._wartet("a", kennung="2-1")
        self.dienst._bearbeiten({"cmd": "stopp"})
        self.assertEqual(self._still("2-1"), "")

    def test_fristen_des_mikrofons_gelten_nicht(self):
        self._wartet("a")
        alt = time.monotonic() - self.s.MIKROFON_HOECHSTENS_VORRANG - 1
        b = self._wartet("b", wartet_seit=alt)
        self._schalten()
        self.assertTrue(self.dienst._mikrofon_haelt_an())
        self.assertIn(b, self._reihe())
        # Nach der Pause zählt die Frist am Mikrofon neu, sonst verfiele b beim nächsten Telefonat
        self._schalten()
        self.dienst.pause = True
        self.dienst._pause_aufraeumen()
        self.assertIn(b, self._reihe())

    def test_ablauf_nach_der_hoechstdauer(self):
        self._wartet("a", kennung="1-1")
        self._schalten()
        self._wartet("b", "Aus Minute 29.", kennung="2-1")
        self._wartet("c", "Erste Frage.", kennung="3-1", vorrang=True)
        neu = self._wartet("c", "Zweite Frage.", vorrang=True)
        subagent = self._wartet("c", "Freigabe des Subagenten.", vorrang=True, subagent=True)
        andere = self._wartet("d", "Frage.", vorrang=True)
        self._wartet("d", "Antwort danach.", kennung="4-1")
        self.dienst.hand_seit -= self.s.HAND_HOECHSTENS - 5
        self.assertTrue(self.dienst._mikrofon_haelt_an())
        self.assertEqual(len(self._reihe()), 7)
        self.dienst.hand_seit -= 5
        beim_freigeben = []
        frei = self.dienst.geraetesperre.freigeben
        with unittest.mock.patch.object(
                self.dienst.geraetesperre, "freigeben",
                lambda halter: beim_freigeben.append(len(self._reihe())) or frei(halter)):
            self.assertFalse(self.dienst._mikrofon_haelt_an())
        self.assertEqual(beim_freigeben, [3])  # geleert, bevor jemand spielen kann
        self.assertEqual(self._reihe(), [neu, subagent, andere])
        self.assertFalse(self.dienst.pause)
        self.assertEqual([self._still(k) for k in ("1-1", "2-1", "3-1", "4-1")], ["pause"] * 4)

    def test_gestopptes_gilt_beim_ablauf_nicht_als_verpasst(self):
        self._wartet("a", kennung="1-1")
        self._schalten()
        self.dienst._stoppen("a")
        self.dienst.hand_seit -= self.s.HAND_HOECHSTENS
        self.dienst._mikrofon_haelt_an()
        self.assertEqual((self._reihe(), self._still("1-1")), ([], ""))

    def test_telefonat_waehrend_der_pause(self):
        self._wartet()
        self._wache()
        self._schalten()
        self._belegen()
        self.assertTrue(_warten_bis(lambda: "mikrofon_belegt" in self._zustand()))
        self.assertIn("pause", self._zustand())
        # Weiter während des Telefonats: Es bleibt still, bis das Mikrofon frei ist
        self._schalten()
        self.assertTrue(self.dienst.pause)
        self.assertNotIn("pause", self._zustand())
        self.assertTrue(self._belegt_fuer_andere())
        self._freigeben()
        self.assertTrue(_warten_bis(lambda: not self.dienst.pause))
        # Andersherum: Das Telefonat endet, die Pause von Hand bleibt
        self._belegen()
        self.assertTrue(_warten_bis(lambda: self.dienst.pause))
        self._schalten("an")
        self._freigeben()
        self.assertTrue(_warten_bis(lambda: "mikrofon_belegt" not in self._zustand()))
        self.assertTrue(self.dienst.pause)
        self.assertTrue(self._belegt_fuer_andere())

    def test_tote_wache_beendet_sie_nicht(self):
        self._wartet()
        self._schalten()
        self.dienst._pause_beginnen(["zoom.us"])
        self.dienst.mikrofon_bestaetigt = time.monotonic() - self.s.MIKROFON_VERALTET - 1
        with self.assertLogs("sprechdienst", "WARNING"):
            self.assertTrue(self.dienst._mikrofon_haelt_an())
        self.assertEqual(self.dienst.pause_gruende, {self.s.HAND})

    def test_ohne_wache_keine_warnung(self):
        # Etwa ohne mikrofon.py: Die Wache lief nie, und die Pause von Hand braucht sie nicht
        self._wartet()
        self._schalten()
        with self.assertNoLogs("sprechdienst", "WARNING"):
            self.assertTrue(self.dienst._mikrofon_haelt_an())

    def test_kurzer_treffer_waehrend_der_pause_wird_vergessen(self):
        # Bliebe er stehen, hielte nach Weiter schon der nächste einzelne Treffer an
        self._wartet()
        self._schalten()
        self._belegen()
        self.abfrage.einmal = True
        self._wache()
        self.assertTrue(_warten_bis(lambda: self.abfrage.prozess_fragen >= 3))
        self.assertTrue(_warten_bis(lambda: not self.dienst._mikrofon_treffer))
        self.assertEqual(self.dienst.pause_gruende, {self.s.HAND})

    def test_kein_leerlauf_und_kein_wechsel_des_kerns(self):
        self._wartet()
        self._schalten()
        self.dienst.auftraege.get_nowait()
        self.dienst.aktiv = time.monotonic() - 10_000
        self.dienst.version = "alt"
        self.assertFalse(self.dienst._leerlauf_vorbei())
        self.assertFalse(self.dienst._kern_ersetzt())
        self._schalten()
        self.assertTrue(self.dienst._leerlauf_vorbei())
        self.assertTrue(self.dienst._kern_ersetzt())

    def test_lieferung_verfaellt_vor_der_frist_des_aufrufers(self):
        sys.path.insert(0, str(REPO / "integrationen" / "claude-code"))
        import claude_sprechen as hook
        self.assertEqual((self.s.LIEFER_GRUND, self.s.LIEFER_JE_ZEICHEN, self.s.PAUSE_RC,
                          self.s.STILL_PAUSE, self.s.STILL_STUMM, self.s.STILL_KOPFHOERER,
                          self.s.NUR_KOPFHOERER),
                         (hook.OBERGRENZE_GRUND, hook.OBERGRENZE_JE_ZEICHEN, hook.PAUSE_RC,
                          hook.STILL_PAUSE, hook.STILL_STUMM, hook.STILL_KOPFHOERER,
                          hook.NUR_KOPFHOERER))
        self.assertLess(self.s._lieferfrist("x" * 100), hook.OBERGRENZE_GRUND + 25)
        self._wartet()
        self._schalten()
        a = self._wartet("b", ziel=unittest.mock.Mock(),
                         wartet_seit=time.monotonic() - self.s._lieferfrist("Hallo.") + 5)
        self.dienst._pause_aufraeumen()
        self.assertIn(a, self._reihe())
        a.wartet_seit -= 5
        self.dienst._pause_aufraeumen()
        self.assertNotIn(a, self._reihe())
        self.assertTrue(a.fertig.is_set())

    def test_aufrufer_meldet_die_verfallene_lieferung(self):
        # Ohne Ton nach der Frist heißt Pause, ohne Ton davor hat jemand gestoppt
        argv = ["sprechdienst.py", "--liefern", "--quelle", "a", "Hallo."]
        for frist, rc in ((0.0, self.s.PAUSE_RC), (60.0, 0)):
            with self.subTest(frist=frist), unittest.mock.patch.object(sys, "argv", argv), \
                    unittest.mock.patch.object(self.s, "dienst_starten", return_value=True), \
                    unittest.mock.patch.object(self.s, "_lieferfrist", return_value=frist), \
                    unittest.mock.patch.object(self.s, "empfangen", return_value=0):
                self.assertEqual(self.s.main(), rc)

    def test_nachfolger_uebernimmt_die_pause(self):
        self._wartet()
        self._schalten()
        self.dienst.hand_seit -= 600
        uebergabe = {}
        with unittest.mock.patch.object(self.s.stillstand, "mitschnitt", return_value=None), \
                unittest.mock.patch.object(self.dienst, "_stillstand", return_value={}), \
                unittest.mock.patch.object(self.s, "_dienst_prozess"), \
                unittest.mock.patch.object(self.dienst, "aussteigen"), \
                unittest.mock.patch.object(self.s, "DEFAULT_LOG", self.ordner / "log"), \
                unittest.mock.patch.object(self.s.stillstand, "uebergeben",
                                           lambda pfad, inhalt: uebergabe.update(inhalt)):
            self.dienst._erholen({"seit_s": 1, "aufruf": "auftrag"})
        self.dienst.geraetesperre.freigeben("pause")
        self.assertAlmostEqual(uebergabe["hand_rest_s"], 1200, delta=5)
        neu = self.s.Dienst(self.ordner / "neu.sock", 60)
        with unittest.mock.patch.object(self.s.stillstand, "uebernehmen",
                                        return_value={**uebergabe, "auftraege": []}):
            neu._uebernehmen_vom_vorgaenger()
        self.addCleanup(neu.geraetesperre.freigeben, "pause")
        self.assertEqual(neu.pause_gruende, {self.s.HAND})
        self.assertAlmostEqual(time.monotonic() - neu.hand_seit, 600, delta=5)

    def test_kennung_die_keine_ist(self):
        for wert in ("../x", "1-1/..", "", None, 5, "1-1\n"):
            with self.subTest(wert=wert):
                a = self._auftrag(anfrage={"verlauf_kennung": wert})
                self.assertEqual(a.verlauf_kennung, "")

    def test_befehl_sagt_was_geschah(self):
        faelle = (({"ok": True, "pause": True, "grund": ""}, 0, "Angehalten"),
                  ({"ok": True, "pause": False, "grund": ""}, 0, "weiter"),
                  ({"ok": True, "pause": False, "grund": "leer"}, 1, "wartet nichts"),
                  ({"ok": True, "pause": False, "grund": "fremd"}, 1, "anderer Rechner"),
                  ({"ok": False, "fehler": "Unbekannter Befehl: pause"}, 1, "--beenden"))
        for antwort, rc, teil in faelle:
            aus = io.StringIO()
            with self.subTest(antwort=antwort), \
                    unittest.mock.patch.object(self.s, "_erreichbar", return_value=True), \
                    unittest.mock.patch.object(self.s, "senden", return_value=antwort), \
                    contextlib.redirect_stdout(aus), \
                    unittest.mock.patch.object(self.s.log, "error") as fehler:
                self.assertEqual(self.s.pause_befehl("um"), rc)
                self.assertIn(teil, aus.getvalue() + str(fehler.call_args))
        with unittest.mock.patch.object(self.s, "_erreichbar", return_value=False), \
                contextlib.redirect_stdout(io.StringIO()), \
                unittest.mock.patch.object(self.s.log, "error"):
            self.assertEqual((self.s.pause_befehl("um"), self.s.pause_befehl("aus")), (1, 0))

    def _json_lauf(self, argument: str, erreichbar: bool, antwort) -> tuple[int, dict]:
        """main() mit --json; antwort ist die des Dienstes oder ein Fehler beim Senden."""
        aus = io.StringIO()
        senden = {"side_effect": antwort} if isinstance(antwort, Exception) \
            else {"return_value": antwort}
        with unittest.mock.patch.object(sys, "argv", ["sprechdienst.py", argument, "--json"]), \
                unittest.mock.patch.object(self.s, "_erreichbar", return_value=erreichbar), \
                unittest.mock.patch.object(self.s, "senden", **senden), \
                unittest.mock.patch.object(self.s.log, "error"), \
                contextlib.redirect_stdout(aus):
            rc = self.s.main()
        return rc, json.loads(aus.getvalue())

    def test_befehl_mit_json_trennt_leer_von_gescheitert(self):
        faelle = (
            ("--pause", True, {"ok": True, "pause": True, "grund": ""}, (0, True, "", False)),
            ("--weiter", True, {"ok": True, "pause": False, "grund": ""}, (0, False, "", False)),
            ("--pause", True, {"ok": True, "pause": False, "grund": "leer"},
             (1, False, "leer", True)),
            ("--pause-umschalten", True, {"ok": True, "pause": False, "grund": "fremd"},
             (1, False, "fremd", True)),
            ("--pause", False, None, (1, False, "leer", True)),
            ("--weiter", False, None, (0, False, "schon", False)),
            # Ob eine Pause gilt, ist dann nicht bekannt
            ("--weiter", True, OSError("weg"), (1, None, "", True)),
            ("--pause", True, {"ok": False, "fehler": "Unbekannter Befehl: pause"},
             (1, None, "", True)))
        for argument, erreichbar, antwort, (rc, pause, grund, fehler) in faelle:
            with self.subTest(argument=argument, antwort=antwort):
                ist, aus = self._json_lauf(argument, erreichbar, antwort)
                self.assertEqual((ist, aus["pause"], aus["grund"], bool(aus["fehler"])),
                                 (rc, pause, grund, fehler))

    def test_leer_heisst_nicht_still_wenn_ein_anderer_player_spielt(self):
        # Ein Gerät, das nur abspielt: Der Dienst ist aus oder hat nichts, der Ton klingt trotzdem
        leer = {"ok": True, "pause": False, "grund": "leer"}
        for erreichbar in (False, True):
            self.assertEqual(self._json_lauf("--pause", erreichbar, leer)[1]["grund"], "leer")
        halter = self._halter()
        for erreichbar in (False, True):
            with self.subTest(erreichbar=erreichbar):
                rc, aus = self._json_lauf("--pause", erreichbar, leer)
                self.assertEqual((rc, aus["pause"], aus["grund"]), (1, False, "fremd"))
        self.assertIsNone(halter.poll())

    def test_leer_auch_wenn_der_dienst_selbst_die_sperre_haelt(self):
        # In der Pause bei belegtem Mikrofon hält er sie, ohne dass etwas klingt
        self._halter(f"{self.s.SPERRE_HALTER} {int(time.time())} 1")
        leer = {"ok": True, "pause": False, "grund": "leer"}
        self.assertEqual(self._json_lauf("--pause", True, leer)[1]["grund"], "leer")

    def test_json_gilt_nur_fuer_die_pause(self):
        with unittest.mock.patch.object(sys, "argv", ["sprechdienst.py", "--stopp", "--json"]), \
                unittest.mock.patch.object(self.s, "_erreichbar", return_value=True), \
                unittest.mock.patch.object(self.s, "senden") as senden, \
                contextlib.redirect_stderr(io.StringIO()), \
                self.assertRaises(SystemExit) as ende:
            self.s.main()
        self.assertEqual(ende.exception.code, 2)
        senden.assert_not_called()


class KlangPlayer(PufferPlayer):
    """PufferPlayer mit den Messpunkten, an denen der Dienst erkennt, ob schon etwas klang. gespielt
    nennt je eingereihtem Stück seinen Wert, an ihm erkennt der Test den Satz."""

    def __init__(self):
        super().__init__()
        self.start_info = self.erster_block = self.start_grund = None
        self.gespielt: list[float] = []

    def queue_audio(self, audio):
        self.gespielt.append(round(float(audio[0]), 2))
        super().queue_audio(audio)

    def klingt(self):
        """Der erste Block ist am Gerät."""
        self.erster_block = (None, None, time.monotonic())
        self.anspielen()


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class Markiert(unittest.TestCase):
    """Markierter Text aus einem anderen Programm (Feld markiert). Der Sprecher-Thread ist der
    echte, ersetzt sind Modell, Player und Core Audio. Jeder Satz hat im Ton einen eigenen Wert,
    so zeigt sich, was in welcher Reihenfolge beim Player ankam. tor hält das Rechnen an: Damit
    stellen die Tests Wettläufe nach, statt auf Zeiten zu hoffen."""

    A = "Die Antwort beginnt mit einem Satz, der für sich allein steht."
    A2 = "Danach folgt in derselben Antwort noch ein zweiter langer Satz."
    B = "Eine andere Sitzung hat inzwischen auch etwas zu erzählen hier."
    F = "Claude wartet auf deine Freigabe für einen Befehl in diesem Ordner."
    T = "Dieser Text wurde in einem ganz anderen Programm markiert, eben."
    U = "Der zweite markierte Text soll den ersten ohne Umweg ersetzen."
    _aufraeumen, _wache = MikrofonPause._aufraeumen, MikrofonPause._wache
    _belegen, _freigeben = MikrofonPause._belegen, MikrofonPause._freigeben
    _reihe, _halter = MikrofonPause._reihe, MikrofonPause._halter
    _belegt_fuer_andere = MikrofonPause._belegt_fuer_andere

    def setUp(self):
        MikrofonPause.setUp(self)
        self.schalter.unlink()  # Pause bei Mikrofon nur, wo ein Test sie braucht
        (self.ordner / "ausreden-aus").unlink()
        umgebung = unittest.mock.patch.dict(os.environ, {"HOME": str(self.ordner)})
        umgebung.start()
        self.addCleanup(umgebung.stop)
        self.player = KlangPlayer()
        self.tor = threading.Event()
        self.tor.set()
        self.addCleanup(self.tor.set)
        self.gerechnet: list[str] = []
        self.addCleanup(self.player.drain_event.set)

    def _rechnen(self, _model, text, *_, **__):
        self.gerechnet.append(text)
        self.tor.wait(10)
        return self.np.full(2400, self._wert(text), self.np.float32)

    def _wert(self, text: str) -> float:
        return round(0.1 * (1 + (self.A, self.A2, self.B, self.F, self.T, self.U).index(text)), 2)

    def _sprecher(self, laden=None) -> None:
        def player_bauen():
            self.dienst.player = self.player
            return True
        namen = {"mlx_audio": types.ModuleType("mlx_audio"),
                 "mlx_audio.tts": types.ModuleType("mlx_audio.tts")}
        qwen, d = self.s.qwen, self.dienst
        for patch in (unittest.mock.patch.dict(sys.modules, namen),
                      unittest.mock.patch.object(qwen, "modell_laden", laden or object),
                      unittest.mock.patch.object(qwen, "referenz_laden", return_value=(None, "")),
                      unittest.mock.patch.object(qwen, "haltungen_laden", return_value={}),
                      unittest.mock.patch.object(qwen, "synthesize_chunk", self._rechnen),
                      unittest.mock.patch.object(self.s, "strom_moeglich", return_value=False),
                      unittest.mock.patch.object(d, "_ton_importieren"),
                      unittest.mock.patch.object(d, "_ton_abwarten"),
                      unittest.mock.patch.object(d, "_atem_laden", return_value=None),
                      unittest.mock.patch.object(d, "_player_bauen", player_bauen)):
            patch.start()
            self.addCleanup(patch.stop)
        faden = threading.Thread(target=d._sprecher, daemon=True)
        self.faeden.append(faden)
        # Zuletzt angemeldet, zuerst ausgeführt: Der Sprecher endet, bevor die Ersetzungen fallen
        self.addCleanup(self._sprecher_beenden, faden)
        faden.start()
        if laden is None:
            self._bis(lambda: d.zustand == "bereit")

    def _sprecher_beenden(self, faden):
        self.dienst.ende.set()
        self.tor.set()
        # Ein schon gestoppter Auftrag weckt ihn, sonst wartet er bis zu 1 s an der Schlange
        self.dienst.auftraege.put(self.s.Auftrag(text="", stimme="", tempo=1.0, mit_atem=True,
                                                 runde=-1))
        self.assertTrue(_warten_bis(lambda: self.player.zu_ende() or not faden.is_alive()),
                        "Der Sprecher endet nicht")

    def _bis(self, bedingung, was: str = ""):
        self.assertTrue(_warten_bis(bedingung), was or f"gespielt: {self.player.gespielt}")

    def _sprich(self, text: str, quelle: str = "a", **felder) -> dict:
        antwort = self.dienst._bearbeiten({"cmd": "sprich", "text": text, "stimme": "erzaehler",
                                           "tempo": 1.0, "mit_atem": True, "quelle": quelle,
                                           **felder})
        return antwort

    def _markieren(self, text: str = "", **felder) -> str | None:
        antwort = self._sprich(text or self.T, "markiert-1", markiert=True, **felder)
        self.assertTrue(antwort["ok"], antwort)
        return antwort["markiert"]

    def _klingt(self, *texte: str):
        """Wartet, bis der Player läuft und zuletzt diese Sätze bekam, und spielt sie an."""
        werte = [self._wert(t) for t in texte]
        self._bis(lambda: self.player.stream is not None
                  and self.player.gespielt[-len(werte):] == werte)
        self.player.klingt()

    def _frei(self):
        self._bis(lambda: self.dienst.in_arbeit is None and not self._reihe()
                  and not self.dienst.pause and not self.dienst.geraetesperre.halter,
                  f"nicht frei: {self.dienst.pause_gruende}, {self.dienst.geraetesperre.halter}")

    def _folge(self, *texte: str):
        self.assertEqual(self.player.gespielt, [self._wert(t) for t in texte])

    def test_beendet_die_klingende_antwort_und_klingt_vor_den_wartenden(self):
        self._sprecher()
        self._sprich(f"{self.A}\n\n{self.A2}")
        self._klingt(self.A, self.A2)
        a = self.dienst.aktuell
        self._sprich(self.B, "b")
        self._sprich(self.F, "c", vorrang=True)
        self.assertEqual(self._markieren(), "angenommen")
        self._klingt(self.T)
        self.assertTrue(a.ergebnis["abgebrochen"])
        self.assertTrue(self._belegt_fuer_andere())
        self.player.zu_ende()
        self._klingt(self.F)
        self.player.zu_ende()
        self._klingt(self.B)
        self.player.zu_ende()
        self._frei()
        self._folge(self.A, self.A2, self.T, self.F, self.B)

    def test_klingende_freigabe_folgt_danach_von_vorn(self):
        self._sprecher()
        self._sprich(self.F, vorrang=True)
        self._klingt(self.F)
        self._markieren()
        self._klingt(self.T)
        self.player.zu_ende()
        self._klingt(self.F)
        self.player.zu_ende()
        self._frei()
        self._folge(self.F, self.T, self.F)

    def test_antwort_die_noch_nicht_klang_bleibt(self):
        # Einmal liegt sie schon im Puffer, einmal rechnet der Sprecher noch
        for rechnet in (False, True):
            with self.subTest(rechnet=rechnet):
                self.dienst.ende.clear()
                self.player = KlangPlayer()
                self.gerechnet.clear()
                if rechnet:
                    self.tor.clear()
                self._sprecher()
                self._sprich(self.A)
                self._bis(lambda: self.gerechnet == [self.A])
                if not rechnet:
                    self._bis(lambda: self.player.stream is not None)
                self._markieren()
                self.tor.set()
                self._klingt(self.T)
                self.player.zu_ende()
                self._klingt(self.A)
                self.player.zu_ende()
                self._frei()
                self.assertEqual(self.player.gespielt[-2:], [self._wert(self.T),
                                                             self._wert(self.A)])
                self._sprecher_beenden(self.faeden[-1])

    def test_schon_abgeholte_antwort_spielt_nicht_davor(self):
        self._sprecher()
        frei, abgeholt = threading.Event(), threading.Event()
        self.addCleanup(frei.set)
        echt = self.dienst._zurueckstellen

        def zurueckstellen(auftrag):
            abgeholt.set()
            frei.wait(5)
            return echt(auftrag)

        with unittest.mock.patch.object(self.dienst, "_zurueckstellen", zurueckstellen):
            self._sprich(self.A)
            self.assertTrue(abgeholt.wait(5))
            self._markieren()
            frei.set()
            self._klingt(self.T)
            self.player.zu_ende()
            self._klingt(self.A)
            self.player.zu_ende()
            self._frei()
        self._folge(self.T, self.A)

    def test_schon_abgeholte_lieferung_wartet_auf_den_text(self):
        # Eine Antwort legte auch _ausgeben noch zurück, eine Lieferung nicht
        lieferung = self.s.Auftrag(text=self.A, stimme="erzaehler", tempo=1.0, mit_atem=True,
                                   runde=0, ziel=unittest.mock.Mock())
        self._markieren()
        self.assertTrue(self.dienst._zurueckstellen(lieferung))
        self.assertEqual([a.text for a in self._reihe()], [self.T, self.A])

    def test_nichts_klingt(self):
        self._sprecher()
        self._markieren()
        self._klingt(self.T)
        self.assertFalse(self.dienst.pause)
        self.player.zu_ende()
        self._frei()
        self._folge(self.T)
        # Nach dem Ende ist derselbe Text ein neuer
        self.assertEqual(self._markieren(), "angenommen")
        self._klingt(self.T)
        self.player.zu_ende()
        self._frei()

    def test_derselbe_text_beendet_ein_anderer_ersetzt(self):
        self._sprecher()
        self._sprich(self.B, "b")
        self._bis(lambda: self.player.stream is not None)
        self._markieren()
        self._klingt(self.T)
        self.assertEqual(self._markieren(self.U), "angenommen")
        self._klingt(self.U)
        self.assertEqual(self._markieren(self.U), "beendet")
        self._klingt(self.B)
        self.player.zu_ende()
        self._frei()
        self._folge(self.B, self.T, self.U, self.B)

    def test_zwei_klicks_solange_der_sprecher_rechnet(self):
        self.tor.clear()
        self._sprecher()
        self._sprich(self.A)
        self._bis(lambda: self.gerechnet == [self.A])
        self._markieren()
        self.assertIn(self.s.MARKIERT, self.dienst.pause_gruende)
        self._markieren(self.U)
        self.tor.set()
        self._klingt(self.U)
        self.player.zu_ende()
        self._klingt(self.A)
        self.player.zu_ende()
        self._frei()
        self._folge(self.U, self.A)

    def test_klick_solange_gerechnet_wird_und_derselbe_noch_einmal(self):
        self.tor.clear()
        self._sprecher()
        self._sprich(self.A)
        self._bis(lambda: self.gerechnet == [self.A])
        self._markieren()
        self.assertEqual(self._markieren(), "beendet")
        self.tor.set()
        self._klingt(self.A)
        self.player.zu_ende()
        self._frei()
        self._folge(self.A)

    def test_klingt_bei_stumm_eine_antwort_daneben_nicht(self):
        self._sprecher()
        stumm = self.ordner / self.s.STUMM
        stumm.write_text("0\n", encoding="utf-8")
        self._markieren()
        self._klingt(self.T)
        self._sprich(self.A)
        self.player.zu_ende()
        self._frei()
        self._folge(self.T)

    def test_stumm_mittendrin_beendet_auch_von_einem_anderen_geraet(self):
        # Ein anderes Gerät legt nur die Datei an. Der Inhalt ist derselbe wie vorher, in derselben
        # Sekunde: Entscheidend ist, dass die Datei neu ist
        self._sprecher()
        stumm = self.ordner / self.s.STUMM
        for vorher_stumm in (False, True):
            with self.subTest(vorher_stumm=vorher_stumm):
                stumm.unlink(missing_ok=True)
                if vorher_stumm:
                    stumm.write_text("0\n", encoding="utf-8")
                self._markieren()
                self._klingt(self.T)
                neu = stumm.with_name("neu")
                neu.write_text("0\n", encoding="utf-8")
                os.replace(neu, stumm)
                self._frei()
        self._folge(self.T, self.T)

    def test_stumm_solange_noch_gerechnet_wird_leert_den_puffer(self):
        # Von einem anderen Gerät kommt kein Stopp. Bliebe der Rest im Puffer, klänge er vor der
        # nächsten Antwort
        self._sprecher()
        self.tor.clear()
        # Drei Sätze: Vor dem dritten sieht der Sprecher nach, nicht erst beim Ablaufen
        self._markieren(f"{self.T}\n\n{self.U}\n\n{self.B}")
        self._bis(lambda: self.gerechnet == [self.T])
        self.tor.set()
        self.tor.clear()
        self._bis(lambda: self.gerechnet == [self.T, self.U])
        self.player.start_stream()
        self.player.klingt()
        (self.ordner / self.s.STUMM).write_text("0\n", encoding="utf-8")
        text = self.dienst.aktuell
        self.tor.set()
        self.assertTrue(text.fertig.wait(5))
        self.assertEqual((self.player.buffered_samples(), self.player.stream), (0, None))

    def test_ohne_kopfhoerer(self):
        self._sprecher()
        (self.ordner / self.s.NUR_KOPFHOERER).touch()
        pruefungen = []
        self.player.start_stream = lambda echt=self.player.start_stream: (
            self.dienst._ausgabe_pruefen(), pruefungen.append(1), echt())
        # Auch ohne auf eine Antwort der Wache zu warten: Die Frist ist länger als die des Tests
        with unittest.mock.patch.object(self.s, "AUSGABE_WARTEN", 30.0):
            self._markieren()
            self._klingt(self.T)
            self.player.zu_ende()
            self._frei()
        with unittest.mock.patch.object(self.s, "AUSGABE_WARTEN", 0.0):
            self._sprich(self.A)
            self._frei()
        self._folge(self.T)
        self.assertEqual(pruefungen, [1])

    def test_pause_von_hand_endet_und_die_angehaltene_antwort_folgt(self):
        for rechnet in (False, True):
            with self.subTest(rechnet=rechnet):
                self.dienst.ende.clear()
                self.player = KlangPlayer()
                self.gerechnet.clear()
                if rechnet:
                    self.tor.clear()
                self._sprecher()
                self._sprich(self.A)
                if rechnet:
                    self._bis(lambda: self.gerechnet == [self.A])
                else:
                    self._klingt(self.A)
                self.assertTrue(self.dienst._bearbeiten({"cmd": "pause", "aktion": "an"})["pause"])
                self._markieren()
                self.tor.set()
                self._klingt(self.T)
                self.assertEqual(self.dienst.pause_gruende, set())
                self.player.zu_ende()
                self._klingt(self.A)
                self.player.zu_ende()
                self._frei()
                self._sprecher_beenden(self.faeden[-1])

    def test_pause_und_stopp_nach_dem_klick_waehrend_einer_lieferung(self):
        self.tor.clear()
        self._sprecher()
        a, b = self.s.socket.socketpair()
        self.addCleanup(a.close)
        self.addCleanup(b.close)

        def mitlesen():
            while b.recv(65536):
                pass
        threading.Thread(target=mitlesen, daemon=True).start()
        faden = threading.Thread(target=self._sprich, args=(self.A, "fern"), daemon=True,
                                 kwargs={"liefern": True})
        with unittest.mock.patch.object(self.dienst, "_bearbeiten",
                                        lambda anfrage, echt=self.dienst._bearbeiten:
                                        echt(anfrage, a)):
            faden.start()
            self._bis(lambda: self.gerechnet == [self.A])
        self._markieren()
        lieferung = self.dienst.aktuell
        self.assertTrue(self.dienst._bearbeiten({"cmd": "pause", "aktion": "an"})["pause"])
        self.tor.set()
        self._bis(lambda: self.s.MARKIERT not in self.dienst.pause_gruende)
        self.assertFalse(lieferung.abbruch.is_set())  # nicht gekappt
        self.assertEqual(self.dienst.pause_gruende, {self.s.HAND})  # später als der Klick
        self.assertEqual([x.text for x in self._reihe()], [self.T])
        antwort = self.dienst._bearbeiten({"cmd": "stopp", "quelle": "taste",
                                           "sonst_aktuell": True})
        self.assertEqual(antwort["getroffen"], "aktuell")
        self.dienst._bearbeiten({"cmd": "pause", "aktion": "aus"})
        self._frei()
        self._folge()

    def test_taste_stopp_trifft_den_wartenden_text(self):
        self.tor.clear()
        self._sprecher()
        self._sprich(self.A)
        self._bis(lambda: self.gerechnet == [self.A])
        self._markieren()
        antwort = self.dienst._bearbeiten({"cmd": "stopp", "quelle": "taste",
                                           "sonst_aktuell": True})
        self.assertEqual(antwort["getroffen"], "aktuell")
        self.tor.set()
        self._klingt(self.A)
        self.player.zu_ende()
        self._frei()
        self._folge(self.A)

    def test_stopp_nur_fuer_markierten_text(self):
        self._sprecher()
        stopp = {"cmd": "stopp", "quelle": self.s.MARKIERT_QUELLE, "markiert": True}
        self._sprich(self.A)
        self._klingt(self.A)
        self.assertEqual(self.dienst._bearbeiten(stopp)["markiert"], "nichts")
        self.assertFalse(self.dienst.aktuell.abbruch.is_set())
        self._markieren()
        self._klingt(self.T)
        self.assertEqual(self.dienst._bearbeiten(stopp)["markiert"], "beendet")
        self._frei()
        # Ein Dienst, der das Feld nicht kennt, trifft mit der Quelle nichts
        del stopp["markiert"]
        self._sprich(self.B)
        self._klingt(self.B)
        self.assertEqual(self.dienst._bearbeiten(stopp)["getroffen"], "nichts")
        self.player.zu_ende()
        self._frei()

    def test_mikrofon_belegt_wird_abgelehnt_mit_namen(self):
        self.schalter.write_text("", encoding="utf-8")
        self._belegen()
        # Die Wache ruht: Der letzte Auftrag ist lange her, und sie läuft hier gar nicht
        self.dienst.aktiv = time.monotonic() - 1000
        antwort = self._sprich(self.T, markiert=True)
        self.assertFalse(antwort["ok"])
        self.assertIn("VoiceMemos", antwort["fehler"].replace(" ", "").replace("Sprachmemos",
                                                                               "VoiceMemos"))
        self.assertEqual((self._reihe(), self.dienst.pause), ([], False))
        self.assertFalse(self.dienst._angenommen)
        # Antwortet das Mikrofon in der Pause nicht, gilt, was die Wache zuletzt wusste
        self.dienst._pause_beginnen(["zoom.us"])
        self.abfrage.geraet = None
        self.assertIn("zoom.us", self._sprich(self.T, markiert=True)["fehler"])
        # Nach dem Diktat läuft die Pause noch nach: Der Text wartet nur dieses Ende ab
        self._freigeben()
        self.assertEqual(self._markieren(), "angenommen")
        self.assertEqual([a.text for a in self._reihe()], [self.T])
        self.assertIn(self.s.MIKROFON, self.dienst.pause_gruende)

    def test_mikrofon_ohne_den_schalter(self):
        self._belegen()
        self.assertEqual(self._markieren(), "angenommen")
        self.assertEqual(self.abfrage.geraet_fragen, 0)

    def test_mikrofon_antwortet_nicht(self):
        self.schalter.write_text("", encoding="utf-8")
        halt = threading.Event()
        self.addCleanup(halt.set)
        self.abfrage.geraet_laeuft = lambda: halt.wait(5)
        with unittest.mock.patch.object(self.s, "MIKROFON_VORAB", 0.05), \
                self.assertLogs("sprechdienst", "WARNING"):
            self.assertEqual(self._markieren(), "angenommen")

    def test_mikrofon_kommt_dazu(self):
        self.tor.clear()
        self._sprecher()
        self._sprich(self.A)
        self._bis(lambda: self.gerechnet == [self.A])
        self._markieren()
        self.dienst._pause_beginnen(["zoom.us"])
        self.dienst.mikrofon_bestaetigt = time.monotonic()
        self.tor.set()
        self._bis(lambda: self.dienst.pause_gruende == {self.s.MIKROFON})
        zustand = json.loads(self.dienst.zustand_datei().read_text(encoding="utf-8"))
        self.assertEqual(zustand["mikrofon_belegt"], ["zoom.us"])
        self.dienst._pause_beenden("Mikrofon frei")
        self._klingt(self.T)
        self.player.zu_ende()
        self._klingt(self.A)
        self.player.zu_ende()
        self._frei()
        self._folge(self.T, self.A)

    def test_rueckfrage_unterbricht_nur_mit_dem_schalter(self):
        ausreden_aus(self.ordner)
        self._sprecher()
        self._markieren(f"{self.T}\n\n{self.U}")
        self._klingt(self.T, self.U)
        self.dienst.auftraege.put(self.s.Auftrag(  # eine ältere angehaltene Antwort
            text=self.A, plan=[(self.A, True)], fortsetzung=True, stimme="erzaehler", tempo=1.0,
            mit_atem=True, runde=self.dienst.runde, quelle="a", nummer=0))
        self._sprich(self.F, "c", vorrang=True)
        self._bis(lambda: len(self.player.audio_buffer) == 1)
        self.player.zu_ende()
        self._klingt(self.F)
        self.player.zu_ende()
        self._klingt(self.U)
        self.player.zu_ende()
        self._klingt(self.A)
        self.player.zu_ende()
        self._frei()
        self._folge(self.T, self.U, self.F, self.U, self.A)

    def test_fremder_player_draengt_sich_nicht_dazwischen(self):
        halter = self._halter()
        self._sprecher()
        self._markieren()
        self.assertIsNotNone(halter.wait(5))  # beendet, wie in der Pause bei Mikrofon
        gesehen = []
        echt = self.dienst.geraetesperre.freigeben
        with unittest.mock.patch.object(
                self.dienst.geraetesperre, "freigeben",
                lambda name: (echt(name), gesehen.append(self.dienst.geraetesperre.halter.copy()))):
            self._klingt(self.T)
            self.assertNotIn(set(), gesehen)
        self.assertEqual(self.dienst.geraetesperre.halter, {"auftrag"})
        self.player.zu_ende()
        self._frei()

    def test_letzte_ausgabe_und_protokoll_bleiben_ohne_den_text(self):
        self._sprecher()
        self._sprich(self.A)
        self._klingt(self.A)
        self.player.zu_ende()
        self._frei()
        vorher = self.s.LETZTE_PCM.read_bytes()
        self.assertTrue(vorher)
        ohne_ton = unittest.mock.patch.object(self.s.qwen, "synthesize_chunk", return_value=None)
        with self.assertLogs("sprechdienst", "INFO") as log:
            self._markieren()
            self._klingt(self.T)
            self.player.zu_ende()
            self._frei()
            with ohne_ton:  # Stück ausgelassen: eine der Zeilen, die sonst den Satz nennen
                self._markieren()
                self._frei()
        self.assertEqual(self.s.LETZTE_PCM.read_bytes(), vorher)
        self.assertIn("Stück ausgelassen: (64 Zeichen)", "\n".join(log.output))
        self.assertNotIn(self.T[:15], "\n".join(log.output))

    def test_verfallen_ohne_wortlaut(self):
        self._markieren()
        (a,) = self._reihe()
        a.wartet_seit -= self.s.MIKROFON_HOECHSTENS + 1
        with self.assertLogs("sprechdienst", "INFO") as log:
            self.dienst._pause_aufraeumen()
        self.assertTrue(a.fertig.is_set())
        self.assertNotIn(self.T[:15], "\n".join(log.output))

    def test_ladefehler_nach_der_annahme(self):
        weiter = threading.Event()
        self.addCleanup(weiter.set)

        def laden():
            weiter.wait(5)
            raise RuntimeError("kein Modell")

        with self.assertLogs("sprechdienst", "ERROR"):
            self._sprecher(laden)
            self._markieren()
            (a,) = self._reihe()
            self.assertTrue(self._belegt_fuer_andere())
            weiter.set()
            self.assertTrue(a.fertig.wait(5))
        self._bis(lambda: not self.dienst.geraetesperre.halter)
        self.assertEqual((self.dienst.pause, a.ergebnis["fehler"]), (False, self.dienst.fehler))
        self.assertFalse(self._belegt_fuer_andere())

    def test_ohne_tonausgabe_abgelehnt(self):
        self.dienst.ohne_ton = True
        antwort = self._sprich(self.T, markiert=True)
        self.assertFalse(antwort["ok"])
        self.assertIn("Tonausgabe", antwort["fehler"])
        self.assertEqual(self._reihe(), [])

    def test_haenger_waehrend_des_platzmachens_faellt_auf(self):
        a = self.dienst.in_arbeit = self.s.Auftrag(text=self.A, stimme="erzaehler", tempo=1.0,
                                                   mit_atem=True, runde=0)
        self.dienst._fortschritt = time.monotonic() - self.s.stillstand.FORTSCHRITT_FRIST - 1
        self._markieren()
        self.assertEqual(self.dienst._stillstand()["aufruf"], "auftrag")
        self.assertIsNone(a.ziel)
        self.dienst._pause_beginnen([], self.s.HAND)
        self.assertIsNone(self.dienst._stillstand())

    def test_uebergabe_an_einen_nachfolger(self):
        self._sprich(self.A)
        self._markieren()
        offen = self.dienst._offene_auftraege()
        self.assertEqual([a["text"] for a in offen], [self.A, self.T])
        neu = self.s.Dienst(self.ordner / "neu.sock", 60)
        with unittest.mock.patch.object(self.s.stillstand, "uebernehmen",
                                        return_value={"auftraege": offen}):
            neu._uebernehmen_vom_vorgaenger()
        self.assertFalse(neu.pause)
        with neu.auftraege.mutex:
            self.assertEqual([a.text for a in neu.auftraege.queue], [self.T, self.A])

    def test_annahme_sagt_ob_das_modell_noch_laedt(self):
        for zustand, laedt in (("lädt", True), ("bereit", False)):
            with self.subTest(zustand=zustand):
                self.dienst.zustand = zustand
                antwort = self._sprich(f"{self.T} {zustand}", "markiert-1", markiert=True)
                self.assertEqual((antwort["markiert"], antwort["laedt"]), ("angenommen", laedt))

    def test_unvertraegliche_felder(self):
        for feld, wert in (("vorrang", True), ("zwischen", 1)):
            with self.subTest(feld=feld):
                self.assertFalse(self._sprich(self.T, markiert=True, **{feld: wert})["ok"])
        self.assertFalse(self._sprich(self.T, markiert="ja")["ok"])

    def _aufruf(self, *argumente, antwort=None, text: str = "Hallo Welt.") -> tuple:
        """main() bis zum Senden: (Exit, stdout, gesendete Anfrage, Meldungen)."""
        aus = io.StringIO()
        with unittest.mock.patch.object(sys, "argv", ["sprechdienst.py", *argumente]), \
                unittest.mock.patch.object(sys, "stdin", io.StringIO(text)), \
                unittest.mock.patch.object(self.s, "dienst_starten", return_value=True), \
                unittest.mock.patch.object(self.s, "_erreichbar", return_value=True), \
                unittest.mock.patch.object(self.s, "_nachhoeren_beenden") as nachhoeren, \
                unittest.mock.patch.object(self.s, "senden", return_value=antwort) as senden, \
                unittest.mock.patch.object(self.s.log, "error") as fehler, \
                contextlib.redirect_stdout(aus):
            rc = self.s.main()
        self.nachhoeren = nachhoeren.called
        return (rc, aus.getvalue().strip(), senden.call_args and senden.call_args.args[0],
                " ".join(str(z.args) for z in fehler.call_args_list))

    def test_aufrufer(self):
        angenommen = {"ok": True, "markiert": "angenommen"}
        # Stumme Projekte und Solo gelten nicht, auch wenn die Umgebung eines nennt
        with unittest.mock.patch.dict(os.environ, {self.s.PROJEKT_VARIABLE: "x",
                                                   self.s.HERKUNFT_VARIABLE: "x"}), \
                unittest.mock.patch.object(self.s, "_projekt_stumm", return_value=True), \
                unittest.mock.patch.object(self.s, "_solo_schweigt", return_value=True):
            rc, aus, anfrage, _ = self._aufruf("--markiert", "-", antwort=angenommen,
                                               text="Ein mar-\nkierter Text.")
        self.assertEqual((rc, aus, anfrage["markiert"], anfrage["text"]),
                         (0, "angenommen", True, "Ein markierter Text."))
        self.assertEqual(self._aufruf("--markiert", "-", antwort={**angenommen, "laedt": True})[1],
                         "angenommen, Modell lädt")
        self.assertNotIn("projekt", anfrage)
        self.assertTrue(self.nachhoeren)
        # Ein Dienst von vor dem Update übergeht das Feld
        rc, aus, _, meldung = self._aufruf("--markiert", antwort={"ok": True, "warteschlange": 1})
        self.assertEqual((rc, aus), (1, ""))
        self.assertIn("--beenden", meldung)
        rc, aus, _, _ = self._aufruf("--markiert", antwort={"ok": True, "markiert": "beendet"})
        self.assertEqual((rc, aus), (0, "beendet"))
        # Abgelehnt: Das Nachhören läuft weiter
        rc, aus, _, meldung = self._aufruf("--markiert", antwort={
            "ok": False, "fehler": "Mikrofon belegt von zoom.us"})
        self.assertEqual((rc, aus, self.nachhoeren), (1, "", False))
        self.assertIn("zoom.us", meldung)
        rc, aus, anfrage, _ = self._aufruf("--stopp", "--markiert",
                                           antwort={"ok": True, "markiert": "beendet"})
        self.assertEqual((rc, aus, anfrage["quelle"]), (0, "beendet", self.s.MARKIERT_QUELLE))
        rc, aus, _, _ = self._aufruf("--stopp", "--markiert",
                                     antwort={"ok": True, "getroffen": "nichts"})
        self.assertEqual((rc, aus), (0, "nichts"))

    def test_aufrufer_weist_zu_langen_text_ab(self):
        for laenge, rc in ((self.s.MARKIERT_HOECHSTENS, 0), (self.s.MARKIERT_HOECHSTENS + 1, 1)):
            with self.subTest(laenge=laenge):
                self.assertEqual(self._aufruf("--markiert", text="x" * laenge, antwort={
                    "ok": True, "markiert": "angenommen"})[0], rc)

    def test_aufrufer_lehnt_andere_wege_ab(self):
        for argumente in (("--liefern",), ("--datei",), ("--warten",), ("--vorrang",),
                          ("--fest", "x"), ("--abloesen", "5"),
                          ("--zwischen", "5"), ("--stopp", "--quelle", "a")):
            with self.subTest(argumente=argumente), contextlib.redirect_stderr(io.StringIO()), \
                    self.assertRaises(SystemExit) as ende:
                self._aufruf("--markiert", *argumente)
            self.assertEqual(ende.exception.code, 2)


@unittest.skipUnless(MLX_AUDIO, "mlx-audio fehlt (nur in der .venv auf dem Mac)")
class VorrangMitEchtemPlayer(unittest.TestCase):
    """_anhalten gegen den AudioPlayer von mlx-audio selbst: Der callback ersetzt einen
    angespielten Satz durch einen Ausschnitt (neues Objekt) und entfernt einen ganz gespielten.
    Bricht ein Update von mlx-audio diese Annahmen, schlägt der Test an."""

    def setUp(self):
        import sprechdienst
        ordner = Path(tempfile.mkdtemp(prefix="echterplayer"))
        self.addCleanup(shutil.rmtree, ordner, ignore_errors=True)
        ausreden_aus(ordner)
        patch = unittest.mock.patch.object(sprechdienst, "LETZTE_PCM", ordner / "letzte.pcm")
        patch.start()
        self.addCleanup(patch.stop)

    def _fall(self, gespielt: int) -> tuple:
        import numpy as np
        import sprechdienst

        class OhneGeraet(echter_player()):
            def start_stream(self):
                self.playing = True

            def stop_stream(self, *, abort=False):
                self.playing = False

        dienst = sprechdienst.Dienst(Path(tempfile.gettempdir()) / "unbenutzt.sock", 60)
        player = dienst.player = OhneGeraet(sample_rate=sprechdienst.qwen.SAMPLE_RATE)
        saetze = [("eins", False), ("zwei", False), ("drei", True)]
        eingereiht = []
        for satz, ende in saetze:
            ton = np.ones(1000, np.float32)
            player.queue_audio(ton)
            eingereiht.append([ton, satz, ende, False])
        player.callback(np.zeros((gespielt, 1), np.float32), gespielt, None, None)
        a = sprechdienst.Auftrag(text="x", stimme="erzaehler", tempo=1.0, mit_atem=True,
                                 runde=dienst.runde, quelle="a")
        dienst.auftraege.put(sprechdienst.Auftrag(text="Frage.", stimme="erzaehler", tempo=1.0,
                                                  mit_atem=True, runde=dienst.runde, quelle="b",
                                                  vorrang=True))
        self.assertTrue(dienst._anhalten(a, [], eingereiht))
        with dienst.auftraege.mutex:
            rest = list(dienst.auftraege.queue)[1]
        return len(player.audio_buffer), [e[:2] for e in rest.plan]

    def _pause(self, gespielt: int) -> tuple:
        """Wie _fall, aber die Pause bei belegtem Mikrofon: Sie nimmt auch den angespielten Satz
        zurück, erkannt am Ausschnitt (base) seines Tons im Puffer."""
        import numpy as np
        import sprechdienst

        class OhneGeraet(echter_player()):
            def start_stream(self):
                self.playing = True

            def stop_stream(self, *, abort=False):
                self.playing = False

        dienst = sprechdienst.Dienst(Path(tempfile.gettempdir()) / "unbenutzt.sock", 60)
        player = dienst.player = OhneGeraet(sample_rate=sprechdienst.qwen.SAMPLE_RATE)
        dienst._eingereiht = []
        for satz in ("eins", "zwei", "drei"):
            ton = np.ones(1000, np.float32)
            player.queue_audio(ton)
            dienst._eingereiht.append([ton, satz, False, False, False])
        player.callback(np.zeros((gespielt, 1), np.float32), gespielt, None, None)
        with dienst._player_sperre:
            dienst._puffer_zuruecknehmen()
        return len(player.audio_buffer), [e[1] for e in dienst._eingereiht if e[4]]

    def test_angespielter_satz_bleibt_ein_unberuehrter_geht_zurueck(self):
        # Ein Test, nicht zwei: Ohne mlx-audio (CI) überspringt er sich, und lint.yml zählt das
        with self.subTest("angespielt"):
            self.assertEqual(self._fall(300), (1, [("zwei", False), ("drei", True)]))
        with self.subTest("ganz gespielt, der nächste unberührt"):
            self.assertEqual(self._fall(1000), (0, [("zwei", False), ("drei", True)]))
        with self.subTest("Pause: der angespielte Satz kommt mit zurück"):
            self.assertEqual(self._pause(300), (0, ["eins", "zwei", "drei"]))
        with self.subTest("Pause: ein ganz gespielter nicht"):
            self.assertEqual(self._pause(1000), (0, ["zwei", "drei"]))


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class FremderVerlauf(unittest.TestCase):
    """Aufträge anderer Geräte (über ssh, mit Quelle) schreibt der Aufruf mit --liefern in den
    Verlauf dieses Rechners, über verlauf_merken aus dem Hook-Skript. HOME im Testordner."""

    def setUp(self):
        import sprechdienst
        self.s = sprechdienst
        self.tmp = Path(tempfile.mkdtemp(prefix="fremd"))
        self.ordner = self.tmp / ".cache" / "stimmwerk" / "verlauf"
        umgebung = {k: v for k, v in os.environ.items() if k != sprechdienst.VERLAUF_GEMERKT}
        self.env = unittest.mock.patch.dict(os.environ, {**umgebung, "HOME": str(self.tmp),
                                                         "SSH_CONNECTION": "192.0.2.2 5 192.0.2.1 22"},
                                            clear=True)
        self.env.start()
        # Wie im echten Aufruf: Das Hook-Skript ist noch nicht importiert (am 01.12.2026 ging
        # es nur im Test, weil test_claude_code es schon geladen hatte)
        self.module = unittest.mock.patch.dict(sys.modules)
        self.module.start()
        sys.modules.pop("claude_sprechen", None)

    def tearDown(self):
        self.module.stop()
        self.env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _eintraege(self) -> list[dict]:
        return [json.loads(p.read_text(encoding="utf-8")) for p in self.ordner.glob("*.json")]

    def test_auftrag_eines_anderen_geraets(self):
        self.s.fremden_auftrag_merken(" Hallo. ", "dozent", "sitzung-b", "Aus Mein Projekt.")
        [eintrag] = self._eintraege()
        self.assertEqual({k: eintrag[k] for k in ("projekt", "stimme", "quelle", "text", "still")},
                         {"projekt": "Mein Projekt", "stimme": "dozent", "quelle": "sitzung-b",
                          "text": "Hallo.", "still": ""})
        # Ohne Ansage (SPRECHEN_ANSAGE=0 dort) fehlt nur das Projekt
        self.s.fremden_auftrag_merken("Zwei.", "kollege", "sitzung-b", "")
        self.assertEqual(sorted(e["projekt"] for e in self._eintraege()), ["", "Mein Projekt"])

    def test_nur_ueber_ssh_mit_quelle_und_nicht_vom_eigenen_hook(self):
        self.s.fremden_auftrag_merken("Probe.", "kollege", "", "")
        with unittest.mock.patch.dict(os.environ, {self.s.VERLAUF_GEMERKT: "1"}):
            self.s.fremden_auftrag_merken("Hook.", "kollege", "abc", "Aus X.")
        del os.environ["SSH_CONNECTION"]
        self.s.fremden_auftrag_merken("Lokal.", "kollege", "abc", "Aus X.")
        self.assertEqual(self._eintraege(), [])

    def test_wiederholung_aus_dem_verlauf_kein_neuer_eintrag(self):
        # nochmal N auf dem anderen Gerät: --liefern über ssh mit der Quelle, die das Hook-Skript
        # beim Neuvertonen setzt. Der Wert kommt aus dem Hook-Skript selbst, damit der Test
        # auseinanderlaufende Konstanten bemerkt
        spec = importlib.util.spec_from_file_location("claude_sprechen", self.s.VERLAUF_SKRIPT)
        hook = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = hook
        spec.loader.exec_module(hook)
        for quelle in (hook.VERLAUF_QUELLE, hook.NACHHOEREN_QUELLE):
            argv = ["sprechdienst.py", "--liefern", "--quelle", quelle, "Hallo."]
            with self.subTest(quelle=quelle), unittest.mock.patch.object(sys, "argv", argv), \
                    unittest.mock.patch.object(self.s, "dienst_starten", return_value=True), \
                    unittest.mock.patch.object(self.s, "empfangen", return_value=0) as empfangen:
                self.assertEqual(self.s.main(), 0)
                empfangen.assert_called_once()
                self.assertEqual(self._eintraege(), [])

    def test_fehlendes_hook_skript_kostet_nur_den_eintrag(self):
        with unittest.mock.patch.object(self.s, "VERLAUF_SKRIPT", self.tmp / "fehlt.py"), \
                self.assertLogs("sprechdienst", "WARNING"):
            self.s.fremden_auftrag_merken("Hallo.", "kollege", "abc", "Aus X.")
        self.assertEqual(self._eintraege(), [])

    def test_liefern_schreibt_vor_dem_ton(self):
        argv = ["sprechdienst.py", "--liefern", "--quelle", "abc", "--ansage", "Aus Notizen.",
                "Hallo."]
        with unittest.mock.patch.object(sys, "argv", argv), \
                unittest.mock.patch.object(self.s, "dienst_starten", return_value=True), \
                unittest.mock.patch.object(self.s, "empfangen", return_value=0) as empfangen:
            self.assertEqual(self.s.main(), 0)
        empfangen.assert_called_once()
        self.assertEqual([(e["projekt"], e["text"]) for e in self._eintraege()],
                         [("Notizen", "Hallo.")])

    def test_zwischensatz_ist_im_verlauf_gekennzeichnet(self):
        # Beide Wege, die ein anderes Gerät nimmt: die Variable vor dem Aufruf und --zwischen.
        # Dazu die drei Stellen, an denen der Aufruf den Eintrag schreibt
        def aufruf(text, *optionen, umgebung=None, **ersatz):
            argv = ["sprechdienst.py", "--liefern", "--quelle", "abc", *optionen, text]
            ersatz = {"_projekt_stumm": False, "_solo_schweigt": False, **ersatz}
            with unittest.mock.patch.object(sys, "argv", argv), \
                    unittest.mock.patch.dict(os.environ, umgebung or {}), \
                    unittest.mock.patch.object(self.s, "dienst_starten", return_value=True), \
                    unittest.mock.patch.object(self.s, "empfangen", return_value=0), \
                    unittest.mock.patch.multiple(self.s, **{
                        name: unittest.mock.Mock(return_value=wert)
                        for name, wert in ersatz.items()}):
                self.s.main()

        variable = {self.s.ZWISCHEN_VARIABLE: "1700000000000"}
        aufruf("Antwort.")
        aufruf("Variable.", umgebung=variable)
        aufruf("Option.", "--zwischen", "1700000000000")
        aufruf("Stumm.", umgebung={**variable, self.s.PROJEKT_VARIABLE: "x"}, _projekt_stumm=True)
        aufruf("Solo.", umgebung={**variable, self.s.HERKUNFT_VARIABLE: "x"}, _solo_schweigt=True)
        self.assertEqual({e["text"]: (e.get("zwischen", False), e["still"])
                          for e in self._eintraege()},
                         {"Antwort.": (False, ""), "Variable.": (True, ""), "Option.": (True, ""),
                          "Stumm.": (True, "projekt"), "Solo.": (True, "solo")})


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class ProjektStumm(FremderVerlauf):
    """Projekte auf Zeit stumm: Nur ein Aufruf mit dem Merkmal SPRECHEN_PROJEKT schweigt, noch
    vor dem Start des Dienstes; der Dienst verwirft einen wartenden Auftrag bei der Übernahme.
    Erbt Umgebung und Verlauf von FremderVerlauf, nicht dessen Tests."""

    def setUp(self):
        super().setUp()
        self.datei = self.tmp / ".cache" / "stimmwerk" / self.s.STUMM_PROJEKTE
        self.datei.parent.mkdir(parents=True, exist_ok=True)
        self.datei.write_text(f"{int(time.time()) + 600}\tDta agent\n", encoding="utf-8")
        patch = unittest.mock.patch.object(self.s, "LETZTE_PCM", self.datei.with_name("letzte.pcm"))
        patch.start()
        self.addCleanup(patch.stop)

    # Die geerbten Tests liefen sonst doppelt
    test_auftrag_eines_anderen_geraets = None
    test_nur_ueber_ssh_mit_quelle_und_nicht_vom_eigenen_hook = None
    test_wiederholung_aus_dem_verlauf_kein_neuer_eintrag = None
    test_fehlendes_hook_skript_kostet_nur_den_eintrag = None
    test_liefern_schreibt_vor_dem_ton = None
    test_zwischensatz_ist_im_verlauf_gekennzeichnet = None

    def _main(self, *argv: str, projekt: str | None = None):
        umgebung = {self.s.PROJEKT_VARIABLE: projekt} if projekt is not None else {}
        with unittest.mock.patch.object(sys, "argv", ["sprechdienst.py", *argv]), \
                unittest.mock.patch.dict(os.environ, umgebung), \
                unittest.mock.patch.object(self.s, "dienst_starten", return_value=True) as start, \
                unittest.mock.patch.object(self.s, "empfangen", return_value=0) as empfangen:
            return self.s.main(), start, empfangen

    def test_schluessel_wie_im_hook_skript(self):
        hook = self.s._hook_modul()
        for name in ("dta-agent", "Dta agent", "DTA_Agent", "a--b", " x  y "):
            self.assertEqual(self.s._projekt_schluessel(name), hook.projekt_schluessel(name))
        self.assertEqual((hook.STUMM_PROJEKTE, hook.PROJEKT_VARIABLE, hook.STUMM_PROJEKT_RC,
                          hook.STILL_PROJEKT),
                         (self.s.STUMM_PROJEKTE, self.s.PROJEKT_VARIABLE,
                          self.s.STUMM_PROJEKT_RC, self.s.STILL_PROJEKT))

    def test_stummes_projekt_ueber_ssh(self):
        rc, start, empfangen = self._main("--liefern", "--quelle", "abc", "--ansage", "Aus X.",
                                          "Hallo.", projekt="dta-agent")
        self.assertEqual(rc, self.s.STUMM_PROJEKT_RC)
        start.assert_not_called()
        empfangen.assert_not_called()
        [eintrag] = self._eintraege()
        self.assertEqual((eintrag["projekt"], eintrag["still"], eintrag["text"]),
                         ("dta-agent", "projekt", "Hallo."))

    def test_ohne_merkmal_oder_anderes_projekt_normal(self):
        for projekt in (None, "", "notizen"):
            rc, start, empfangen = self._main("--liefern", "--quelle", "abc", "Hallo.",
                                              projekt=projekt)
            self.assertEqual(rc, 0, projekt)
            start.assert_called_once()
            anfrage = empfangen.call_args.args[0]
            self.assertEqual(anfrage.get("projekt"), projekt or None, projekt)
        # Der Verlauf nimmt den Namen aus dem Merkmal vor der Ansage
        self.assertIn("notizen", [e["projekt"] for e in self._eintraege()])

    def test_in_der_warteschlange_verworfen(self):
        # Beim Aufruf laut, dann stumm geschaltet: Der Dienst verwirft den Auftrag ohne Ton,
        # der Aufruf meldet es mit STUMM_PROJEKT_RC und vermerkt seinen Eintrag
        frist = int(time.time()) + 600

        def verworfen(anfrage, ausgabe, gezaehlt):
            self.datei.write_text(f"{frist}\tnotizen\n", encoding="utf-8")
            return 0

        def mit_ton(anfrage, ausgabe, gezaehlt):
            gezaehlt.append(4800)
            return 0

        for empfang, erwartet, still in ((verworfen, self.s.STUMM_PROJEKT_RC, "projekt"),
                                         (mit_ton, 0, "")):
            for p in self.ordner.glob("*.json"):
                p.unlink()
            self.datei.write_text("", encoding="utf-8")
            argv = ["sprechdienst.py", "--liefern", "--quelle", "abc", "Hallo."]
            with unittest.mock.patch.object(sys, "argv", argv), \
                    unittest.mock.patch.dict(os.environ, {self.s.PROJEKT_VARIABLE: "notizen"}), \
                    unittest.mock.patch.object(self.s, "dienst_starten", return_value=True), \
                    unittest.mock.patch.object(self.s, "empfangen", side_effect=empfang):
                self.assertEqual(self.s.main(), erwartet)
            [eintrag] = self._eintraege()
            self.assertEqual(eintrag["still"], still)

    def test_abgelaufene_frist_klingt(self):
        self.datei.write_text(f"{int(time.time()) - 1}\tDta agent\n", encoding="utf-8")
        rc, start, _ = self._main("--liefern", "--quelle", "abc", "Hallo.", projekt="dta-agent")
        self.assertEqual(rc, 0)
        start.assert_called_once()

    def test_status_nennt_das_sprechende_projekt(self):
        dienst = self.s.Dienst(Path(tempfile.gettempdir()) / "unbenutzt.sock", 60)
        self.assertEqual(dienst._sprechendes_projekt(), "")
        hook = self.s._hook_modul()
        for projekt, ansage, erwartet in (("dta-agent", "", "Dta agent"),
                                          ("", "Aus Notizen.", "Notizen"), ("", "", "")):
            dienst.aktuell = self.s.Auftrag(text="Hallo.", stimme="erzaehler", tempo=1.0,
                                            mit_atem=True, runde=dienst.runde, quelle="abc",
                                            ansage=ansage, projekt=projekt)
            dienst.spricht = True
            self.assertEqual(dienst._sprechendes_projekt(), erwartet, (projekt, ansage))
            if projekt:
                self.assertEqual(self.s._projekt_anzeige(projekt), hook.projekt_anzeige(projekt))
        dienst.spricht = False
        self.assertEqual(dienst._sprechendes_projekt(), "")

    def test_dienst_verwirft_wartenden_auftrag(self):
        dienst = self.s.Dienst(Path(tempfile.gettempdir()) / "unbenutzt.sock", 60)
        auftrag = self.s.Auftrag(text="Hallo.", stimme="erzaehler", tempo=1.0, mit_atem=True,
                                 runde=dienst.runde, quelle="abc", projekt="Dta agent")
        self.assertTrue(dienst._projekt_still(auftrag))
        self.assertTrue(auftrag.fertig.is_set())
        self.assertTrue(auftrag.ergebnis["abgebrochen"])
        ohne = self.s.Auftrag(text="Hallo.", stimme="erzaehler", tempo=1.0, mit_atem=True,
                              runde=dienst.runde, quelle="abc")
        self.assertFalse(dienst._projekt_still(ohne))

    def test_dienst_startet_ohne_merkmal(self):
        with unittest.mock.patch.dict(os.environ, {self.s.PROJEKT_VARIABLE: "notizen"}), \
                unittest.mock.patch.object(self.s.subprocess, "Popen") as popen:
            popen.return_value.wait.return_value = 0
            self.s._dienst_prozess(None)
        self.assertNotIn(self.s.PROJEKT_VARIABLE, popen.call_args.kwargs["env"])

    def test_optionen_fuer_das_hook_skript(self):
        with unittest.mock.patch.object(sys, "argv", ["sprechdienst.py", "--projekte"]), \
                unittest.mock.patch("builtins.print") as ausgabe:
            self.assertEqual(self.s.main(), 0)
        liste = json.loads(ausgabe.call_args.args[0])
        self.assertEqual([p["name"] for p in liste["projekte"]], ["Dta agent"])
        frist = str(int(time.time()) + 900)
        with unittest.mock.patch.object(sys, "argv", ["sprechdienst.py", "--projekt-stumm",
                                                      "notizen", frist]), \
                unittest.mock.patch("builtins.print") as ausgabe:
            self.assertEqual(self.s.main(), 0)
        self.assertIn("notizen stumm bis", ausgabe.call_args.args[0])
        self.assertIn(f"{frist}\tnotizen", self.datei.read_text(encoding="utf-8"))
        with unittest.mock.patch.object(sys, "argv", ["sprechdienst.py", "--projekt-stumm",
                                                      "notizen", "bald"]):
            self.assertEqual(self.s.main(), 1)
        with unittest.mock.patch.object(sys, "argv", ["sprechdienst.py", "--projekt-laut",
                                                      "notizen"]), \
                unittest.mock.patch("builtins.print"):
            self.assertEqual(self.s.main(), 0)
        self.assertNotIn("notizen", self.datei.read_text(encoding="utf-8"))
        with unittest.mock.patch.object(sys, "argv", ["sprechdienst.py", "--projekte-laut"]), \
                unittest.mock.patch("builtins.print"):
            self.assertEqual(self.s.main(), 0)
        self.assertFalse(self.datei.exists())


class Solo(FremderVerlauf):
    """Solo: Ein Aufruf mit Projekt (SPRECHEN_HERKUNFT, von einem Hook ohne Solo
    SPRECHEN_PROJEKT), das nicht in der Liste steht, schweigt vor dem Start des Dienstes; der
    Dienst verwirft einen wartenden Auftrag bei der Übernahme, und ein stiller Vorrang hält
    nichts an. Erbt Umgebung und Verlauf von FremderVerlauf, nicht dessen Tests."""

    def setUp(self):
        super().setUp()
        self.datei = self.tmp / ".cache" / "stimmwerk" / self.s.SOLO_PROJEKTE
        self.datei.parent.mkdir(parents=True, exist_ok=True)
        ausreden_aus(self.datei.parent)
        self.datei.write_text(f"{int(time.time()) + 600}\tDta agent\n", encoding="utf-8")
        patch = unittest.mock.patch.object(self.s, "LETZTE_PCM", self.datei.with_name("letzte.pcm"))
        patch.start()
        self.addCleanup(patch.stop)

    # Die geerbten Tests liefen sonst doppelt
    test_auftrag_eines_anderen_geraets = None
    test_nur_ueber_ssh_mit_quelle_und_nicht_vom_eigenen_hook = None
    test_wiederholung_aus_dem_verlauf_kein_neuer_eintrag = None
    test_fehlendes_hook_skript_kostet_nur_den_eintrag = None
    test_liefern_schreibt_vor_dem_ton = None
    test_zwischensatz_ist_im_verlauf_gekennzeichnet = None

    def _main(self, *argv: str, **umgebung: str):
        with unittest.mock.patch.object(sys, "argv", ["sprechdienst.py", *argv]), \
                unittest.mock.patch.dict(os.environ, umgebung), \
                unittest.mock.patch.object(self.s, "dienst_starten", return_value=True) as start, \
                unittest.mock.patch.object(self.s, "empfangen", return_value=0) as empfangen:
            return self.s.main(), start, empfangen

    def _auftrag(self, dienst, **felder):
        return self.s.Auftrag(text="Hallo.", stimme="erzaehler", tempo=1.0, mit_atem=True,
                              runde=dienst.runde, quelle="abc", **felder)

    def test_konstanten_wie_im_hook_skript(self):
        hook = self.s._hook_modul()
        self.assertEqual((hook.SOLO_PROJEKTE, hook.HERKUNFT_VARIABLE, hook.SOLO_RC,
                          hook.STILL_SOLO),
                         (self.s.SOLO_PROJEKTE, self.s.HERKUNFT_VARIABLE, self.s.SOLO_RC,
                          self.s.STILL_SOLO))
        # Dieselbe Regel: späteste Frist, Schlüssel wie beim Projekt
        jetzt = int(time.time())
        self.datei.write_text(f"{jetzt - 5}\ta\n{jetzt + 600}\tDta agent\n", encoding="utf-8")
        for name in ("a", "dta-agent", "b", ""):
            self.assertEqual(self.s._solo_schweigt(name), hook.solo_schweigt(name), name)

    def test_herkunft_ausserhalb_ueber_ssh(self):
        rc, start, empfangen = self._main("--liefern", "--quelle", "abc", "--ansage", "Aus B.",
                                          "Welche Farbe?", SPRECHEN_HERKUNFT="b")
        self.assertEqual(rc, self.s.SOLO_RC)
        start.assert_not_called()
        empfangen.assert_not_called()
        [eintrag] = self._eintraege()
        self.assertEqual((eintrag["projekt"], eintrag["still"], eintrag["text"]),
                         ("b", "solo", "Welche Farbe?"))

    def test_hook_ohne_solo_bekommt_den_bekannten_code(self):
        # Nur das Merkmal einer fertigen Antwort: still, aber mit STUMM_PROJEKT_RC
        rc, start, _ = self._main("--liefern", "--quelle", "abc", "Hallo.", SPRECHEN_PROJEKT="b")
        self.assertEqual(rc, self.s.STUMM_PROJEKT_RC)
        start.assert_not_called()
        self.assertEqual(self._eintraege()[0]["still"], "solo")

    def test_im_solo_ohne_projekt_oder_abgelaufen_normal(self):
        for umgebung in ({"SPRECHEN_HERKUNFT": "dta-agent"}, {}, {"SPRECHEN_HERKUNFT": ""}):
            rc, start, empfangen = self._main("--liefern", "--quelle", "abc", "Hallo.",
                                              **umgebung)
            self.assertEqual(rc, 0, umgebung)
            start.assert_called_once()
            self.assertEqual(empfangen.call_args.args[0].get("herkunft"),
                             umgebung.get("SPRECHEN_HERKUNFT") or None, umgebung)
        self.datei.write_text(f"{int(time.time()) - 1}\tDta agent\n", encoding="utf-8")
        rc, start, _ = self._main("--liefern", "--quelle", "abc", "Hallo.", SPRECHEN_HERKUNFT="b")
        self.assertEqual(rc, 0)

    def test_in_der_warteschlange_verworfen(self):
        def verworfen(anfrage, ausgabe, gezaehlt):
            self.datei.write_text(f"{int(time.time()) + 600}\tDta agent\n", encoding="utf-8")
            return 0

        self.datei.write_text("", encoding="utf-8")
        argv = ["sprechdienst.py", "--liefern", "--quelle", "abc", "Hallo."]
        with unittest.mock.patch.object(sys, "argv", argv), \
                unittest.mock.patch.dict(os.environ, {self.s.HERKUNFT_VARIABLE: "b"}), \
                unittest.mock.patch.object(self.s, "dienst_starten", return_value=True), \
                unittest.mock.patch.object(self.s, "empfangen", side_effect=verworfen):
            self.assertEqual(self.s.main(), self.s.SOLO_RC)
        [eintrag] = self._eintraege()
        self.assertEqual(eintrag["still"], "solo")

    def test_dienst_verwirft_auch_eine_fortsetzung(self):
        dienst = self.s.Dienst(Path(tempfile.gettempdir()) / "unbenutzt.sock", 60)
        auftrag = self._auftrag(dienst, herkunft="b")
        self.assertTrue(dienst._projekt_still(auftrag))
        self.assertTrue(auftrag.ergebnis["abgebrochen"])
        self.assertFalse(dienst._projekt_still(self._auftrag(dienst, herkunft="dta-agent")))
        self.assertFalse(dienst._projekt_still(self._auftrag(dienst)))
        # Ein älterer Hook: nur das Merkmal einer fertigen Antwort
        self.assertTrue(dienst._projekt_still(self._auftrag(dienst, projekt="b")))
        # Die Fortsetzung einer angehaltenen Antwort behält die Herkunft
        original = self._auftrag(dienst, herkunft="b")
        with unittest.mock.patch.object(dienst, "auftraege") as auftraege, \
                unittest.mock.patch.object(dienst, "_vorrang_wartet", return_value=True):
            auftraege.mutex = threading.Lock()
            auftraege.queue = []
            self.assertTrue(dienst._anhalten(original, [("Zwei.", False)], []))
        fortsetzung = auftraege.put.call_args.args[0]
        self.assertEqual(fortsetzung.herkunft, "b")

    def test_stiller_vorrang_haelt_nichts_an(self):
        dienst = self.s.Dienst(Path(tempfile.gettempdir()) / "unbenutzt.sock", 60)
        laufend = self._auftrag(dienst, herkunft="dta-agent")
        wartend = self._auftrag(dienst, herkunft="b", vorrang=True)
        wartend.quelle = "xyz"
        dienst.auftraege.put(wartend)
        self.assertFalse(dienst._vorrang_wartet(laufend))
        self.datei.unlink()
        self.assertTrue(dienst._vorrang_wartet(laufend))

    def test_status_nennt_die_herkunft(self):
        dienst = self.s.Dienst(Path(tempfile.gettempdir()) / "unbenutzt.sock", 60)
        dienst.aktuell = self._auftrag(dienst, herkunft="dta-agent")
        dienst.spricht = True
        self.assertEqual(dienst._sprechendes_projekt(), "Dta agent")

    def test_dienst_startet_ohne_herkunft(self):
        with unittest.mock.patch.dict(os.environ, {self.s.HERKUNFT_VARIABLE: "b"}), \
                unittest.mock.patch.object(self.s.subprocess, "Popen") as popen:
            popen.return_value.wait.return_value = 0
            self.s._dienst_prozess(None)
        self.assertNotIn(self.s.HERKUNFT_VARIABLE, popen.call_args.kwargs["env"])

    def test_optionen_fuer_das_hook_skript(self):
        def aufruf(*argv: str):
            with unittest.mock.patch.object(sys, "argv", ["sprechdienst.py", *argv]), \
                    unittest.mock.patch("builtins.print") as ausgabe:
                rc = self.s.main()
            return rc, ausgabe.call_args.args[0] if ausgabe.call_args else ""

        frist = int(time.time()) + 900
        rc, satz = aufruf("--projekt-solo", "notizen", str(frist))
        self.assertEqual(rc, 0)
        self.assertIn("Solo für Dta agent und Notizen", satz)
        rc, _ = aufruf("--projekt-solo", "b")
        self.assertEqual(rc, 0)
        self.assertEqual({z.split("\t")[0] for z in
                          self.datei.read_text(encoding="utf-8").splitlines()}, {str(frist)})
        self.assertEqual(aufruf("--projekt-solo", "b", "bald")[0], 1)
        self.assertEqual(aufruf("--projekt-solo", "b", "1", "2")[0], 1)
        self.assertEqual(aufruf("--projekt-solo-aus", "b")[0], 0)
        self.assertNotIn("\tb\n", self.datei.read_text(encoding="utf-8"))
        rc, liste = aufruf("--projekte")
        self.assertEqual(json.loads(liste)["solo_bis"], frist)
        rc, satz = aufruf("--solo-aus")
        self.assertEqual((rc, satz), (0, "Gesprächsmodus: Solo beendet, alle Projekte sprechen "
                                         "wieder."))
        self.assertFalse(self.datei.exists())


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class Datei(unittest.TestCase):
    """--datei: Der gelieferte Ton landet als MP3 (über soundfile, ohne MP3 dort als WAV) im
    festen Ordner,
    alte Dateien verschwinden. empfangen ist ersetzt, ein Dienst läuft nicht."""

    def setUp(self):
        import sprechdienst
        self.s = sprechdienst
        self.ordner = Path(tempfile.mkdtemp(prefix="dateien"))
        self.ton = (b"\x00\x10" * sprechdienst.qwen.SAMPLE_RATE)  # eine Sekunde
        self.patches = [
            unittest.mock.patch.object(sprechdienst, "DATEI_ORDNER", self.ordner),
            unittest.mock.patch.object(sprechdienst, "empfangen",
                                       lambda anfrage, aus, **_: aus.write(self.ton) and 0),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        shutil.rmtree(self.ordner, ignore_errors=True)

    @unittest.skipUnless(MP3, "libsndfile ohne MP3")
    def test_mp3_im_festen_ordner(self):
        # Ohne ffmpeg: soundfile schreibt das MP3 selbst
        pfad = self.s.datei_schreiben({"cmd": "sprich", "text": "Hallo."})
        self.assertEqual(pfad.parent, self.ordner)
        self.assertEqual(pfad.suffix, ".mp3")
        self.assertGreater(pfad.stat().st_size, 1000)

    def test_ohne_mp3_wav(self):
        import wave

        import soundfile
        with unittest.mock.patch.object(soundfile, "write", side_effect=RuntimeError("kein MP3")), \
                self.assertLogs("sprechdienst", "WARNING"):
            pfad = self.s.datei_schreiben({"cmd": "sprich", "text": "Hallo."})
        self.assertEqual(pfad.suffix, ".wav")
        with wave.open(str(pfad)) as w:
            self.assertEqual(w.getnframes(), self.s.qwen.SAMPLE_RATE)

    def test_datei_schliesst_liefern_und_warten_aus(self):
        # Die Prüfung greift vor dem Start des Dienstes, ein Modell braucht es nicht
        for option in ("--liefern", "--warten"):
            lauf = subprocess.run([sys.executable, str(REPO / "werkzeuge" / "sprechdienst.py"),
                                   "--datei", option, "Hallo."],
                                  capture_output=True, text=True, timeout=60)
            self.assertEqual(lauf.returncode, 1, option)
            self.assertIn("schließen sich aus", lauf.stderr)

    def test_alte_dateien_verschwinden(self):
        alt = self.ordner / "sprechen-alt.mp3"
        alt.write_bytes(b"x")
        os.utime(alt, (0, 0))
        self.ordner.chmod(0o755)
        with unittest.mock.patch.object(self.s.subprocess, "run", side_effect=OSError("fehlt")):
            self.s.datei_schreiben({"cmd": "sprich", "text": "Hallo."})
        self.assertFalse(alt.exists())
        if os.name == "posix":
            self.assertEqual(self.ordner.stat().st_mode & 0o777, 0o700)


@unittest.skipUnless(ABHAENGIG and os.name == "posix", "braucht numpy, soundfile und Unix-Sockets")
class GanzerTon(unittest.TestCase):
    """Aufrufe über main gegen einen echten Dienst im selben Prozess: Bricht ein Auftrag mitten im
    Text ab, endet der Aufruf mit Exit 1 statt mit einer halben Datei. Modell, Atem-Modell und
    Player sind ersetzt."""

    TEXT = " ".join(f"Das ist der Satz Nummer {n}, lang genug für ein Stück."
                    for n in ("eins", "zwei", "drei", "vier", "fünf"))

    def setUp(self):
        import numpy as np
        import sprechdienst
        self.np, self.s = np, sprechdienst
        self.ordner = Path(tempfile.mkdtemp(prefix="ganz"))
        self.addCleanup(shutil.rmtree, self.ordner, True)

        class Player:
            def __init__(self, **_):
                pass

            def flush(self):
                pass

        def modul(name, **inhalt):
            m = types.ModuleType(name)
            m.__dict__.update(inhalt)
            return m

        self.stuecke = 0
        self.beim_stueck = lambda nr: None
        self.ladeversuche = 0
        self.ladefehler: list[str] = []
        qwen = sprechdienst.qwen
        for patch in (
                unittest.mock.patch.dict(sys.modules, {
                    "mlx_audio": modul("mlx_audio"), "mlx_audio.tts": modul("mlx_audio.tts"),
                    "mlx_audio.tts.audio_player": modul("mlx_audio.tts.audio_player",
                                                        AudioPlayer=Player),
                    "atem": modul("atem", attenuate=None, load=lambda: None)}),
                unittest.mock.patch.dict(os.environ, {
                    "SPRECHDIENST_SOCKET": str(self.ordner / "s.sock")}),
                unittest.mock.patch.object(sprechdienst, "LOG_ORDNER", self.ordner),
                unittest.mock.patch.object(sprechdienst, "DEFAULT_LOG", self.ordner / "s.log"),
                unittest.mock.patch.object(sprechdienst, "DATEI_ORDNER", self.ordner / "dateien"),
                unittest.mock.patch.object(sprechdienst, "VORRAT_ORDNER", self.ordner / "vorrat"),
                # Daneben liegen auch Stummschalter, Solo und Lautstärke dieses Rechners
                unittest.mock.patch.object(sprechdienst, "LETZTE_PCM", self.ordner / "letzte.pcm"),
                unittest.mock.patch.object(sprechdienst, "ausgabe_waehlen", lambda: None),
                unittest.mock.patch.object(sprechdienst, "fremden_auftrag_merken",
                                           lambda *_, **__: ""),
                unittest.mock.patch.object(sprechdienst.Dienst, "_mikrofon_laden", lambda _: None),
                unittest.mock.patch.object(sprechdienst, "_dienst_prozess", self._starten),
                unittest.mock.patch.object(qwen, "modell_laden", self._modell),
                unittest.mock.patch.object(qwen, "referenz_laden", lambda *_: ("G", "g")),
                unittest.mock.patch.object(qwen, "haltungen_laden", lambda *_: {}),
                unittest.mock.patch.object(qwen, "synthesize_chunk", self._stueck)):
            patch.start()
            self.addCleanup(patch.stop)
        self.dienste: list = []
        self.addCleanup(self._beenden)

    def _beenden(self):
        for dienst, thread in self.dienste:
            dienst.ende.set()
            thread.join(5)

    def _starten(self, *_):
        dienst = self.s.Dienst(self.s.socket_pfad(), 60)
        thread = threading.Thread(target=dienst.laufen, daemon=True)
        self.dienste.append((dienst, thread))
        thread.start()

    def _modell(self):
        self.ladeversuche += 1
        if self.ladefehler:
            # Erst, wenn ein Auftrag wartet: Er soll den Grund im Ergebnis tragen
            ende = time.monotonic() + 5
            while self.dienste[-1][0].auftraege.empty() and time.monotonic() < ende:
                time.sleep(0.01)
            raise RuntimeError(self.ladefehler.pop())
        return object()

    def _stueck(self, *_, **__):
        self.stuecke += 1
        self.beim_stueck(self.stuecke)
        return self.np.full(2400, 0.2, self.np.float32)

    def _main(self, *argumente) -> tuple[int, bytes]:
        aus = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
        with unittest.mock.patch.object(sys, "argv", ["sprechdienst.py", *argumente]), \
                unittest.mock.patch.object(sys, "stdout", aus), \
                unittest.mock.patch.object(sys, "stderr", io.StringIO()):
            rc = self.s.main()
        aus.flush()
        return rc, aus.buffer.getvalue()

    def _fehler_beim_ersten(self, _nr):
        raise RuntimeError("out of memory")

    def _fehler_beim_dritten(self, nr):
        if nr == 3:
            raise RuntimeError("out of memory")

    def _stopp_beim_dritten(self, nr):
        if nr == 3:
            self.s.senden({"cmd": "stopp"})

    def test_datei_nur_mit_dem_ganzen_ton(self):
        rc, aus = self._main("--datei", self.TEXT)
        self.assertEqual(rc, 0)
        self.assertTrue(Path(aus.decode().strip()).is_file())
        for abbruch in (self._fehler_beim_dritten, self._stopp_beim_dritten):
            with self.subTest(abbruch=abbruch.__name__):
                self.stuecke, self.beim_stueck = 0, abbruch
                self.assertEqual(self._main("--datei", self.TEXT), (1, b""))
                self.assertEqual(len(list((self.ordner / "dateien").iterdir())), 1)

    def test_liefern_fuer_eine_datei_auf_einem_anderen_geraet(self):
        rc, ganz = self._main("--liefern", self.TEXT)
        self.assertEqual(rc, 0)
        with unittest.mock.patch.dict(os.environ, {self.s.GANZ_VARIABLE: "1"}):
            self.stuecke = 0
            # Derselbe Ton, ohne das Ende dahinter
            self.assertEqual(self._main("--liefern", self.TEXT), (0, ganz))
            self.stuecke, self.beim_stueck = 0, self._fehler_beim_dritten
            self.assertEqual(self._main("--liefern", self.TEXT), (1, b""))
        # Ein Player hat den Anfang schon gespielt: wie bisher Exit 0
        self.stuecke = 0
        rc, teil = self._main("--liefern", self.TEXT)
        self.assertEqual(rc, 0)
        self.assertTrue(0 < len(teil) < len(ganz))

    def test_aelterer_dienst_ohne_schluss(self):
        def empfangen(_anfrage, ausgabe, kopfzeile=None, **__):
            kopfzeile.update({"ok": True})
            ausgabe.write(b"\x00\x10")
            return 0

        with unittest.mock.patch.object(self.s, "empfangen", empfangen):
            self.assertEqual(self.s.ganz_holen({}), b"\x00\x10")

    def test_warten_endet_nach_einem_fehler_mit_1(self):
        self.beim_stueck = self._fehler_beim_ersten
        rc, aus = self._main("--warten", self.TEXT)
        self.assertEqual((rc, json.loads(aus)["fehler"]), (1, "out of memory"))

    def test_auftrag_waehrend_das_laden_scheitert(self):
        # Zwischen der Prüfung und dem Einreihen: Niemand leerte die Schlange mehr, --warten kehrte
        # nie zurück
        dienst = self.s.Dienst(self.ordner / "t.sock", 60)

        def scheitert(*_):
            dienst.zustand, dienst.fehler = "fehler", "Karte voll"

        antworten: list = []
        with unittest.mock.patch.object(dienst, "_eingang_melden", scheitert):
            thread = threading.Thread(daemon=True, target=lambda: antworten.append(
                dienst._bearbeiten({"cmd": "sprich", "text": "Satz.", "warten": True})))
            thread.start()
            thread.join(3)
        self.assertEqual([a["auftrag"].get("fehler") for a in antworten], ["Karte voll"])

    def test_nach_einem_ladefehler_laedt_der_naechste_auftrag_neu(self):
        self.ladefehler = ["Karte voll"]
        rc, aus = self._main("--warten", "Der erste Satz.")
        self.assertEqual(rc, 1)
        self.assertIn("Karte voll", json.loads(aus)["fehler"])
        # Der Grund bleibt sichtbar, bis der nächste Auftrag kommt
        self.assertEqual(self.s.senden({"cmd": "status"})["zustand"], "fehler")
        self.assertEqual(self._main("--datei", self.TEXT)[0], 0)
        self.assertEqual((self.ladeversuche, len(self.dienste)), (2, 2))
        # Ein zweiter Aufruf, der den Fehler noch gesehen hatte, trifft den neuen Dienst nicht
        self.assertFalse(self.s.senden({"cmd": "beenden", "nur_fehler": True})["ok"])
        self.assertFalse(self.dienste[1][0].ende.is_set())


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class Liefern(unittest.TestCase):
    """--liefern: Der Ton geht als 16-Bit-PCM an den Aufrufer statt in den Lautsprecher.
    socketpair statt eines gebundenen Sockets, das geht auch in einer Sandbox; Modell und
    Player braucht der Weg nicht."""

    def setUp(self):
        import socket

        import numpy as np
        import sprechdienst
        self.np, self.s = np, sprechdienst
        self.dienst = sprechdienst.Dienst(Path(tempfile.gettempdir()) / "unbenutzt.sock", 60)
        self.dienst_seite, self.aufrufer = socket.socketpair()
        self.rate = sprechdienst.qwen.SAMPLE_RATE

    def tearDown(self):
        self.dienst_seite.close()
        self.aufrufer.close()

    def _auftrag(self, text="Ein Satz, der lang genug für ein eigenes Stück ist."):
        return self.s.Auftrag(text=text, stimme="erzaehler", tempo=1.0, mit_atem=True,
                              runde=self.dienst.runde, ziel=self.dienst_seite)

    def test_ton_kommt_als_pcm_beim_aufrufer_an(self):
        stueck = self.np.full(self.rate // 10, 0.5, self.np.float32)
        auftrag = self._auftrag()
        # Lesen in einem eigenen Thread: Der Puffer eines socketpair fasst nur wenige KB,
        # sendall wartete sonst ewig auf einen Leser
        empfangen: list[bytes] = []

        def lesen():
            while teil := self.aufrufer.recv(65536):
                empfangen.append(teil)

        leser = threading.Thread(target=lesen, daemon=True)
        leser.start()
        with unittest.mock.patch.object(self.s.qwen, "synthesize_chunk", return_value=stueck):
            self.dienst._sprechen(None, auftrag, None, "", None)
        self.dienst_seite.shutdown(2)  # SHUT_RDWR: der Leser sieht dann das Ende
        leser.join(timeout=5)
        daten = b"".join(empfangen)
        pause = int(self.rate * self.s.PAUSE_ABSATZ)
        self.assertEqual(len(daten), (len(stueck) + pause) * 2)
        werte = self.np.frombuffer(daten, "<i2")
        self.assertEqual(int(werte[0]), 16383)
        self.assertEqual(int(werte[-1]), 0)  # Pause am Ende
        self.assertTrue(auftrag.ergebnis["geliefert"])
        self.assertFalse(auftrag.ergebnis["abgebrochen"])

    def _referenzen(self, auftrag) -> list[str]:
        """Auftrag mit Zusatzreferenzen ausgeben; die ref_audio je gerechnetem Stück."""
        def lesen():
            while self.aufrufer.recv(65536):
                pass

        leser = threading.Thread(target=lesen, daemon=True)
        leser.start()
        haltungen = {"fragend": ("F", "f"), "erzaehlend": ("E", "e"),
                     "nachdenklich": ("N", "n")}
        stueck = self.np.zeros(self.rate // 10, self.np.float32)
        with unittest.mock.patch.object(self.s.qwen, "synthesize_chunk",
                                        return_value=stueck) as chunk:
            self.dienst._sprechen(None, auftrag, "G", "g", None, haltungen)
        self.dienst_seite.shutdown(2)  # SHUT_RDWR: der Leser sieht dann das Ende
        leser.join(timeout=5)
        for aufruf in chunk.call_args_list:
            self.assertEqual(aufruf.args[3], aufruf.args[2].lower())
        return [aufruf.args[2] for aufruf in chunk.call_args_list]

    HALTUNGEN_TEXT = ("Das ist der erste Satz, lang genug für ein Stück. Und hier kommt ein "
                      "zweiter, ebenso langer Satz. Passt dir das morgen, oder lieber übermorgen "
                      "früh? Dann schreibe ich es mir gleich in den Kalender.")

    def test_referenz_je_stueck(self):
        auftrag = self._auftrag(self.HALTUNGEN_TEXT)
        self.assertEqual(self._referenzen(auftrag), ["G", "E", "F", "N"])
        self.assertEqual(auftrag.messung["haltungen"],
                         {"aufnahme": 1, "erzaehlend": 1, "fragend": 1, "nachdenklich": 1})

    def test_zwischensatz_bei_der_grundaufnahme(self):
        auftrag = self._auftrag(self.HALTUNGEN_TEXT)
        auftrag.angleichen = True
        self.assertEqual(self._referenzen(auftrag), ["G"] * 4)
        self.assertNotIn("haltungen", auftrag.messung)

    def test_festes_stueck_bei_der_grundaufnahme(self):
        # Sein Ton geht in den Vorrat, dessen Schlüssel die Aufnahme der Stimme hasht; die
        # übrigen Stücke behalten ihre Wahl
        auftrag = self._auftrag(self.HALTUNGEN_TEXT)
        auftrag.fest = {"Und hier kommt ein zweiter, ebenso langer Satz.": "kennung"}
        with self.assertLogs("sprechdienst", "INFO"):
            self.assertEqual(self._referenzen(auftrag), ["G", "G", "F", "N"])
        self.assertEqual(auftrag.messung["haltungen"],
                         {"aufnahme": 2, "fragend": 1, "nachdenklich": 1})

    def test_geschlossener_aufrufer_bricht_den_auftrag_ab(self):
        self.aufrufer.close()
        stueck = self.np.zeros(self.rate // 10, self.np.float32)
        auftrag = self._auftrag()
        with unittest.mock.patch.object(self.s.qwen, "synthesize_chunk", return_value=stueck), \
                self.assertLogs("sprechdienst", "INFO"):
            self.dienst._sprechen(None, auftrag, None, "", None)
        self.assertTrue(auftrag.ergebnis["abgebrochen"])

    def _atemzuege(self, attenuate):
        # Geschlossener Aufrufer: Nach dem ersten Stück endet der Auftrag, abgesenkt ist es da
        self.aufrufer.close()
        stueck = self.np.zeros(self.rate // 10, self.np.float32)
        auftrag = self._auftrag()
        with unittest.mock.patch.object(self.s.qwen, "synthesize_chunk", return_value=stueck), \
                self.assertLogs("sprechdienst", "INFO"):
            self.dienst._sprechen(None, auftrag, None, "", attenuate)
        return auftrag.ergebnis["atemzuege"]

    def test_ergebnis_zaehlt_die_atemzuege(self):
        self.assertEqual(self._atemzuege(lambda audio, sr: (audio, 2)), 2)

    def test_ohne_absenkung_sind_die_atemzuege_null(self):
        # null, nicht 0: „nicht gesucht“ ist etwas anderes als „nichts gefunden“
        self.assertIsNone(self._atemzuege(None))

    def test_gescheiterte_absenkung_setzt_die_atemzuege_auf_null(self):
        def kaputt(audio, sr):
            raise RuntimeError("Gewichte nicht ladbar")

        self.assertIsNone(self._atemzuege(kaputt))
        self.assertEqual(self.dienst.atem, "fehler")

    def test_stopp_loest_ein_haengendes_senden(self):
        # Liest der Aufrufer nicht mehr (Netz weg, Player haengt), wartete sendall bis
        # LIEFERN_TIMEOUT, und der Sprecher stuende so lange auch fuer alle anderen still
        import socket
        self.dienst_seite.settimeout(30)
        # Kleine Puffer und 10 s Ton (480 KB): Unter Linux fasst ein socketpair sonst rund
        # 200 KB, und 96 KB liefen durch, ohne dass sendall je wartete (CI zu v0.4.0)
        self.dienst_seite.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4096)
        self.aufrufer.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
        stueck = self.np.zeros(self.rate * 10, self.np.float32)
        auftrag = self._auftrag()
        auftrag.quelle = "sitzung-a"
        self.dienst.aktuell = auftrag
        fertig = threading.Event()

        def sprechen():
            self.dienst._sprechen(None, auftrag, None, "", None)
            fertig.set()

        with unittest.mock.patch.object(self.s.qwen, "synthesize_chunk", return_value=stueck), \
                self.assertLogs("sprechdienst", "INFO"):
            threading.Thread(target=sprechen, daemon=True).start()
            self.assertFalse(fertig.wait(0.5))  # haengt wirklich in sendall
            self.dienst._stoppen("sitzung-a")
            self.assertTrue(fertig.wait(5))
        self.assertTrue(auftrag.ergebnis["abgebrochen"])

    def test_pcm_begrenzt_auf_16_bit(self):
        werte = self.np.frombuffer(self.s.pcm(self.np.array([2.0, -2.0, 0.0], self.np.float32)),
                                   "<i2")
        self.assertEqual(werte.tolist(), [32767, -32767, 0])


def _sockets_erlaubt() -> bool:
    """Agenten-Sandboxen (Seatbelt auf macOS) verbieten oft das Binden von Unix-Sockets."""
    import socket
    pfad = Path(tempfile.mkdtemp(prefix="sd")) / "probe.sock"
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.bind(str(pfad))
        return True
    except PermissionError:
        return False
    finally:
        pfad.unlink(missing_ok=True)
        pfad.parent.rmdir()


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
@unittest.skipUnless(_sockets_erlaubt(), "Unix-Sockets sind hier gesperrt (Sandbox)")
class Protokoll(unittest.TestCase):
    def setUp(self):
        import sprechdienst
        self.s = sprechdienst
        # Kurzer Pfad: Unix-Sockets vertragen auf macOS nur rund 100 Zeichen
        self.tmp = tempfile.mkdtemp(prefix="sd")
        self.pfad = Path(self.tmp) / "s.sock"
        os.environ["SPRECHDIENST_SOCKET"] = str(self.pfad)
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
        os.environ.pop("SPRECHDIENST_SOCKET", None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_liefern_schickt_kopfzeile_und_ton(self):
        import io

        import numpy as np

        def sprecher_attrappe():
            auftrag = self.dienst.auftraege.get(timeout=5)
            self.s._pcm_senden(auftrag.ziel, np.full(1000, 0.25, np.float32))
            auftrag.fertig.set()

        threading.Thread(target=sprecher_attrappe, daemon=True).start()
        ausgabe = io.BytesIO()
        rc = self.s.empfangen({"cmd": "sprich", "text": "Hallo.", "quelle": "a"}, ausgabe)
        self.assertEqual(rc, 0)
        self.assertEqual(len(ausgabe.getvalue()), 2000)  # Kopfzeile nicht im Ton
        self.assertEqual(int(np.frombuffer(ausgabe.getvalue(), "<i2")[0]), 8191)

    def test_liefern_endet_still_wenn_der_player_schliesst(self):
        # Der Normalfall beim Stopp im Fernbetrieb: Der Player endet mitten im Ton. Ohne
        # Vorkehrung endete der Client mit Exit 120 und "Exception ignored" auf stderr
        import numpy as np

        def sprecher_attrappe():
            auftrag = self.dienst.auftraege.get(timeout=10)
            for _ in range(50):
                if not self.s._pcm_senden(auftrag.ziel, np.zeros(12000, np.float32)):
                    break
            auftrag.fertig.set()

        threading.Thread(target=sprecher_attrappe, daemon=True).start()
        skript = REPO / "werkzeuge" / "sprechdienst.py"
        lauf = subprocess.run(
            ["/bin/bash", "-c", f'echo "Ein Satz." | "{sys.executable}" "{skript}" --liefern - '
                                '| head -c 100 > /dev/null; exit "${PIPESTATUS[1]}"'],
            capture_output=True, text=True, timeout=30, env={**os.environ})
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        self.assertNotIn("Exception ignored", lauf.stderr)

    def test_status(self):
        antwort = self.s.senden({"cmd": "status"})
        self.assertTrue(antwort["ok"])
        self.assertEqual(antwort["zustand"], "bereit")

    def test_auftrag_wird_angenommen_und_stopp_leert(self):
        self.assertTrue(self.s.senden({"cmd": "sprich", "text": "Hallo."})["ok"])
        self.assertEqual(self.dienst.auftraege.qsize(), 1)
        self.assertTrue(self.s.senden({"cmd": "stopp"})["ok"])
        self.assertEqual(self.dienst.auftraege.qsize(), 0)

    def test_fehlerhafte_auftraege(self):
        for anfrage in ({"cmd": "sprich", "text": ""},
                        {"cmd": "sprich", "text": "Hallo.", "stimme": "gibtesnicht"},
                        {"cmd": "sprich", "text": "Hallo.", "tempo": 5},
                        {"cmd": "sprich", "text": "Hallo.", "lauter": 30},
                        {"cmd": "sprich", "text": "Hallo.", "lauter": -3},
                        {"cmd": "sprich", "text": "Hallo.", "lauter": "laut"},
                        {"cmd": "sprich", "text": "Hallo.", "liefern": True, "warten": True},
                        {"cmd": "sprich", "text": "Hallo.", "liefern": "ja"},
                        {"cmd": "unbekannt"},
                        ["kein", "objekt"],
                        # falsche Typen: frueher als "None", "['a']" oder True durchgereicht
                        {"cmd": "sprich", "text": None},
                        {"cmd": "sprich", "text": ["a"]},
                        {"cmd": "sprich", "text": "Hallo.", "tempo": True},
                        {"cmd": "sprich", "text": "Hallo.", "tempo": "1.2"},
                        {"cmd": "sprich", "text": "Hallo.", "tempo": 10**400},
                        {"cmd": "sprich", "text": "Hallo.", "mit_atem": "false"},
                        {"cmd": "sprich", "text": "Hallo.", "warten": 1},
                        {"cmd": "sprich", "text": "Hallo.", "quelle": {"x": 1}},
                        {"cmd": "stopp", "quelle": 7}):
            antwort = self.s.senden(anfrage)
            self.assertFalse(antwort["ok"], anfrage)
            self.assertTrue(antwort.get("fehler"), anfrage)
        self.assertEqual(self.dienst.auftraege.qsize(), 0)

    def test_nur_auftraege_halten_den_dienst_wach(self):
        # Der Hook fuer Claude Code stoppt bei jeder Eingabe; das darf den Leerlauf nicht
        # zuruecksetzen, sonst bliebe das Modell geladen, solange jemand tippt
        vorher = self.dienst.aktiv
        self.assertTrue(self.s.senden({"cmd": "status"})["ok"])
        self.assertTrue(self.s.senden({"cmd": "stopp", "quelle": "x"})["ok"])
        self.assertEqual(self.dienst.aktiv, vorher)
        self.assertTrue(self.s.senden({"cmd": "sprich", "text": "Hallo."})["ok"])
        self.assertGreater(self.dienst.aktiv, vorher)

    def test_zweiter_dienst_endet_sofort(self):
        zweiter = self.s.Dienst(self.pfad, leerlauf=60)
        self.assertEqual(zweiter.laufen(), 0)
        self.assertTrue(self.s._erreichbar(self.pfad))

    def test_zustandsdatei_fuer_die_app(self):
        # Die Mac-App zeigt den Zustand am Symbol, ohne den Dienst im Takt zu fragen
        datei = self.pfad.with_suffix(".zustand")
        # setUp wartet nur auf den Socket; die Datei schreibt laufen() erst danach, sofort
        # gelesen scheiterte der Test unter Linux in einem von neun Läufen
        self.assertTrue(_warten_bis(datei.exists))
        inhalt = json.loads(datei.read_text(encoding="utf-8"))
        self.assertEqual(inhalt["pid"], os.getpid())
        self.assertIn(inhalt["zustand"], ("lädt", "bereit"))
        self.dienst.zustand, self.dienst.spricht = "bereit", True
        self.dienst._zustand_melden()
        self.assertEqual(json.loads(datei.read_text(encoding="utf-8"))["zustand"], "spricht")
        self.assertEqual([p.name for p in Path(self.tmp).iterdir() if p.name.startswith(".")], [])
        self.assertTrue(self.s.senden({"cmd": "beenden"})["ok"])
        self.thread.join(timeout=5)
        self.assertFalse(datei.exists())

    def test_beenden_raeumt_den_socket_weg(self):
        # Solange der Dienst läuft, hält er die Sperre
        self.assertFalse(self.s.ende_abwarten(self.pfad, frist=0.3))
        self.assertTrue(self.s.senden({"cmd": "beenden"})["ok"])
        # --beenden kehrt erst zurück, wenn ein neuer Dienst starten kann: Socket weg und
        # Sperre frei, ohne auf den Thread zu warten
        self.assertTrue(self.s.ende_abwarten(self.pfad, frist=5))
        self.assertFalse(self.pfad.exists())
        self.thread.join(timeout=5)


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class Bundle(unittest.TestCase):
    """Was der Kern für das Bundle der Mac-App kann: Limiter ohne ffmpeg auch bei kaputtem Ton,
    Statusfelder, Atem ohne atem.py, Neustart nach einem ersetzten Kern. Ohne Modell."""

    def setUp(self):
        import sprechdienst
        self.s = sprechdienst
        self.dienst = sprechdienst.Dienst(Path(tempfile.gettempdir()) / "unbenutzt.sock", 60)

    def test_anheben_haelt_nan_und_inf_aus_dem_rest(self):
        import numpy as np
        ton = np.full(self.s.qwen.SAMPLE_RATE, 0.1, dtype=np.float32)
        ton[5000], ton[6000] = np.nan, np.inf
        laut = self.s.anheben(ton, 8.0)
        self.assertTrue(np.isfinite(laut).all())
        self.assertLessEqual(np.max(np.abs(laut)), 10 ** (self.s.LIMIT_DB / 20) + 1e-6)
        # Weit hinter der Störung wieder die volle Anhebung
        self.assertAlmostEqual(float(laut[-1]), 0.1 * 10 ** (8 / 20), places=4)

    def test_anheben_mit_einer_probe(self):
        import numpy as np
        laut = self.s.anheben(np.array([0.9], dtype=np.float32), 12.0)
        self.assertEqual(len(laut), 1)
        self.assertLessEqual(abs(float(laut[0])), 10 ** (self.s.LIMIT_DB / 20) + 1e-6)

    def test_status_nennt_version_kern_und_atem(self):
        antwort = self.dienst._bearbeiten({"cmd": "status"})
        self.assertEqual(antwort["kern"], str(self.s.SCRIPT))
        self.assertEqual(antwort["atem"], "lädt")
        self.assertIn("version", antwort)

    def test_ohne_atem_py_spricht_der_dienst_mit_atem(self):
        # None in sys.modules lässt den Import scheitern, wie ein kaputtes scipy im Bundle
        with unittest.mock.patch.dict(sys.modules, {"atem": None}), \
                self.assertLogs("sprechdienst", "WARNING"):
            self.assertIsNone(self.dienst._atem_laden())
        self.assertEqual(self.dienst.atem, "fehlt")

    def _atem_attrappe(self, load):
        import types
        attrappe = types.ModuleType("atem")
        attrappe.load = load
        attrappe.attenuate = lambda audio, sr: (audio, 0)
        return attrappe

    def test_ohne_gewichte_spricht_der_dienst_mit_atem(self):
        # Etwa nach einem Update ohne Netz: Die Gewichte fehlen im Cache
        def laden():
            raise OSError("keine Verbindung zu Hugging Face")

        with unittest.mock.patch.dict(sys.modules, {"atem": self._atem_attrappe(laden)}), \
                self.assertLogs("sprechdienst", "WARNING"):
            self.assertIsNone(self.dienst._atem_laden())
        self.assertEqual(self.dienst.atem, "fehler")

    def test_atem_an_erst_nach_den_gewichten(self):
        geladen: list[bool] = []
        attrappe = self._atem_attrappe(lambda: geladen.append(True))
        with unittest.mock.patch.dict(sys.modules, {"atem": attrappe}):
            self.assertIs(self.dienst._atem_laden(), attrappe.attenuate)
        self.assertEqual((geladen, self.dienst.atem), ([True], "an"))

    def test_ohne_modell_bleibt_der_atem_ungeprueft(self):
        # atem.py lädt erst nach dem Modell; „fehlt“ behauptete etwas, das keiner geprüft hat
        tmp = tempfile.mkdtemp(prefix="ohnemodell")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        self.dienst.pfad = Path(tmp) / "s.sock"  # Zustandsdatei dorthin, nicht nach /tmp
        module = {"mlx_audio": types.ModuleType("mlx_audio"), "mlx_audio.tts": None}
        with unittest.mock.patch.dict(sys.modules, module), \
                self.assertLogs("sprechdienst", "ERROR"):
            self.dienst._sprecher()
        self.assertEqual((self.dienst.zustand, self.dienst.atem), ("fehler", "ungeprüft"))

    def test_im_klon_kein_neustart_wegen_des_kerns(self):
        # Ohne VERSION (Klon) bleibt version leer, und der Dienst endet nie deswegen
        self.dienst.version = ""
        self.dienst.aktiv = time.monotonic() - 3600
        with unittest.mock.patch.object(self.s, "kern_version", return_value="v9.9.9"):
            self.assertFalse(self.dienst._kern_ersetzt())

    def test_im_bundle_neustart_erst_nach_ruhe(self):
        self.dienst.version = "v1.0.0"
        with unittest.mock.patch.object(self.s, "kern_version", return_value="v1.1.0"):
            self.dienst.aktiv = time.monotonic()
            self.assertFalse(self.dienst._kern_ersetzt())  # eben kam ein Auftrag
            self.dienst.aktiv = time.monotonic() - self.s.KERN_RUHE - 1
            self.assertTrue(self.dienst._kern_ersetzt())
        with unittest.mock.patch.object(self.s, "kern_version", return_value="v1.0.0"):
            self.assertFalse(self.dienst._kern_ersetzt())  # derselbe Stand


class _Ende(Exception):
    """Wie CallbackStop des AudioPlayer: der letzte Block."""


def _zeit_info(dac: float, jetzt: float):
    """Zeitangaben des callbacks als echtes cffi-Objekt wie bei sounddevice. cffi kommt mit
    soundfile, auch in der CI ohne PortAudio."""
    import cffi
    ffi = cffi.FFI()
    ffi.cdef("typedef struct { double inputBufferAdcTime; double currentTime; "
             "double outputBufferDacTime; } PaStreamCallbackTimeInfo;")
    return ffi.new("PaStreamCallbackTimeInfo *",
                   {"inputBufferAdcTime": 0.0, "currentTime": jetzt, "outputBufferDacTime": dac})


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class KetteImDienst(unittest.TestCase):
    """Messpunkte der Kette im Dienst: Zeile Eingang je Auftrag, genau eine Endzeile Auftrag mit
    grund und Zeitpunkten bis zum ersten Ton am DAC. Die Messung im callback und an start_stream
    darf die Wiedergabe nie stören (sounddevice bricht bei einer Ausnahme mit paAbort ab)."""

    def setUp(self):
        import numpy as np
        import sprechdienst
        self.s = sprechdienst
        self.np = np
        self.ordner = Path(tempfile.mkdtemp(prefix="kette"))
        self.addCleanup(shutil.rmtree, self.ordner, True)
        self.dienst = sprechdienst.Dienst(self.ordner / "unbenutzt.sock", 60)
        self.dienst.zustand = "bereit"
        for patch in (unittest.mock.patch.object(sprechdienst, "LETZTE_PCM",
                                                 self.ordner / "letzte.pcm"),):
            patch.start()
            self.addCleanup(patch.stop)

    def _basis(self, zeit_info=None, start_fehler=None):
        np = self.np
        test = self

        class Basis:
            """Wie der AudioPlayer von mlx-audio, ohne Gerät: start_stream ruft den callback
            einmal wie ein Gerät, das den ersten Block anfordert."""

            def __init__(self, sample_rate=24000):
                self.sample_rate = sample_rate
                self.arrival_rate = 2 * sample_rate
                self.min_buffer_seconds = 1.5
                self.playing = False
                self.stream = None
                self.puffer = []
                self.letzter = False

            def queue_audio(self, audio):
                self.puffer.append(audio)
                if not self.playing and (self.buffered_samples()
                                         >= self.arrival_rate * self.min_buffer_seconds):
                    self.start_stream()

            def buffered_samples(self):
                return sum(map(len, self.puffer))

            def start_stream(self):
                if start_fehler is not None:
                    raise start_fehler
                self.playing = True
                self.stream = unittest.mock.Mock(latency=0.012, device=0)
                self.callback(np.zeros((8, 1), np.float32), 8, test.zeit_info, None)

            def callback(self, outdata, frames, time_info, status):
                outdata.fill(1.0)
                if self.letzter:
                    raise _Ende()

            def wait_for_drain(self):
                if not self.playing and self.puffer:
                    self.start_stream()
                self.puffer.clear()

            def stop_stream(self, *, abort=False):
                self.playing = False
                self.stream = None

            def flush(self):
                self.puffer.clear()

        self.zeit_info = zeit_info
        return self.s.mit_lautstaerke(Basis)(sample_rate=24000)

    def _auftrag(self, **weitere):
        return self.s.Auftrag(text="Ein Satz, der lang genug für ein eigenes Stück ist.",
                              stimme="erzaehler", tempo=1.0, mit_atem=True,
                              runde=self.dienst.runde, quelle="sitzung-a", **weitere)

    def _zeilen(self, protokoll, art: str) -> list[dict]:
        return [json.loads(z.split(f"{art}: ", 1)[1]) for z in protokoll.output
                if f"{art}: {{" in z]

    def _sprechen(self, auftrag, zeit_info=None) -> dict:
        np = self.np
        self.dienst.player = self._basis(zeit_info)
        # 10 ms Stille, dann Stimme: stille_ms ist 10
        ton = np.concatenate([np.zeros(240, np.float32), np.full(24000, 0.5, np.float32)])
        with unittest.mock.patch.object(self.s.qwen, "synthesize_chunk", return_value=ton), \
                self.assertLogs("sprechdienst", "INFO") as protokoll:
            self.dienst._sprechen(None, auftrag, None, "", None)
        zeilen = self._zeilen(protokoll, "Auftrag")
        self.assertEqual(len(zeilen), 1)
        return zeilen[0]

    def test_callback_merkt_den_ersten_block_und_wirft_nie(self):
        np = self.np
        player = self._basis()
        block = np.zeros((8, 1), np.float32)
        player.callback(block, 8, None, None)
        dac, jetzt, mono = player.erster_block
        self.assertEqual((dac, jetzt), (None, None))
        self.assertIsInstance(mono, float)
        # Nur der erste Block zählt
        player.callback(block, 8, _zeit_info(5.0, 4.9), None)
        self.assertEqual(player.erster_block[2], mono)
        # Ein echtes cffi-Objekt wie bei sounddevice
        player.erster_block = None
        player.callback(block, 8, _zeit_info(5.0, 4.9), None)
        self.assertEqual(player.erster_block[:2], (5.0, 4.9))

        class Kaputt:
            @property
            def outputBufferDacTime(self):
                raise ValueError("kaputt")

        player.erster_block = None
        player.faktor = 0.25
        player.callback(block, 8, Kaputt(), None)  # kein Fehler, Lautstärke wirkt weiter
        self.assertTrue(np.allclose(block[-1], 0.25))
        # Auch der letzte Block mit CallbackStop des Players kommt durch wie bisher
        player.letzter = True
        with self.assertRaises(_Ende):
            player.callback(block, 8, None, None)

    def test_start_stream_merkt_den_ersten_start_und_den_grund(self):
        player = self._basis()
        player.puffer.append(self.np.zeros(12000, self.np.float32))
        player.start_grund = "vorrat"
        player.start_stream()
        info = player.start_info
        self.assertEqual((info["grund"], info["puffer_ms"], info["noetig_ms"], info["latenz_ms"]),
                         ("vorrat", 500, 3000, 12))
        self.assertIsNone(player.start_grund)
        player.start_stream()  # Unterlauf: ein zweiter Start ändert die Werte nicht
        self.assertEqual((player.starts, player.start_info), (2, info))

    def test_fehler_der_messung_verhindern_den_start_nicht(self):
        player = self._basis()
        player.buffered_samples = unittest.mock.Mock(side_effect=RuntimeError("kaputt"))
        player.start_stream()
        self.assertTrue(player.playing)

    def test_fehler_beim_start_kommt_beim_aufrufer_an(self):
        self.dienst.player = self._basis(start_fehler=OSError("kein Ausgabegerät"))
        with self.assertRaises(OSError):
            self.dienst.player.start_stream()

    def test_endzeile_mit_zeiten_bis_zum_ton(self):
        auftrag = self._auftrag(kette="0a1b2c3d")
        zeile = self._sprechen(auftrag)
        self.assertEqual((zeile["grund"], zeile["kette"], zeile["start_grund"],
                          zeile["stille_ms"], zeile["ton_quelle"], zeile["erstes_vorrat"]),
                         ("fertig", "0a1b2c3d", "kurz", 10, "callback", False))
        reihe = [zeile[f"{n}_ms"] for n in ("sperre", "gerechnet", "eingereiht", "start",
                                            "callback")]
        self.assertEqual(reihe, sorted(reihe))
        self.assertGreaterEqual(zeile["ton_ms"], zeile["callback_ms"])
        # Die Schnittstelle (ergebnis, status) bleibt ohne die Messpunkte
        self.assertNotIn("grund", auftrag.ergebnis)
        self.assertNotIn("ton_ms", self.dienst.letzter)

    def test_ton_am_dac_wenn_die_uhr_passt(self):
        jetzt = time.monotonic()
        zeile = self._sprechen(self._auftrag(), _zeit_info(jetzt + 0.05, jetzt))
        self.assertEqual((zeile["ton_quelle"], zeile["dac_ms"]), ("dac", 50))
        # DAC plus 10 ms Stille, gegen den Aufruf des callbacks: rund 60 ms später
        self.assertAlmostEqual(zeile["ton_ms"] - zeile["callback_ms"], 60, delta=15)
        # Eine andere Uhr: Rückfall auf den callback
        zeile = self._sprechen(self._auftrag(), _zeit_info(1000.05, 1000.0))
        self.assertEqual(zeile["ton_quelle"], "callback")
        self.assertNotIn("dac_ms", zeile)

    def _gekuerzt(self, auftrag, vorher_s: float) -> tuple[list, dict]:
        """Spricht auftrag mit vorher_s Stille vor jedem gerechneten Stück; die eingereihten
        Töne und die Endzeile."""
        np = self.np
        self.dienst.player = self._basis()
        eingereiht = []
        original = self.dienst.player.queue_audio
        self.dienst.player.queue_audio = lambda ton: (eingereiht.append(ton), original(ton))
        ton = np.concatenate([np.zeros(int(24000 * vorher_s), np.float32),
                              np.full(24000, 0.5, np.float32)])
        with unittest.mock.patch.object(self.s.qwen, "synthesize_chunk", return_value=ton), \
                self.assertLogs("sprechdienst", "INFO") as protokoll:
            self.dienst._sprechen(None, auftrag, None, "", None)
        return eingereiht, self._zeilen(protokoll, "Auftrag")[0]

    def test_stille_nur_im_ersten_stueck_gekuerzt(self):
        auftrag = self._auftrag()
        auftrag.text = ("Der erste Satz ist lang genug für ein eigenes Stück. "
                        "Der zweite Satz ist ebenfalls lang genug für ein Stück.")
        eingereiht, zeile = self._gekuerzt(auftrag, 0.5)
        self.assertEqual(len(eingereiht), 2)
        # Bis auf ANFANG_BEHALTEN, auf einen Rahmen der Pegelmessung genau
        behalten = round(self.s.vorrat.ANFANG_BEHALTEN * 1000)
        self.assertAlmostEqual(self.s._stille_ms(eingereiht[0]), behalten, delta=20)
        self.assertAlmostEqual(zeile["stille_ms"], behalten, delta=20)
        # Das zweite Stück behält seine Stille, sie gehört zum Rhythmus zwischen den Sätzen
        self.assertEqual(self.s._stille_ms(eingereiht[1]), 500)

    def test_kurze_stille_bleibt(self):
        # Unter ANFANG_BEHALTEN schneidet nichts: wie in test_endzeile_mit_zeiten_bis_zum_ton
        eingereiht, zeile = self._gekuerzt(self._auftrag(), 0.05)
        self.assertEqual((self.s._stille_ms(eingereiht[0]), zeile["stille_ms"]), (50, 50))

    def test_vorrat_bleibt_ungekuerzt(self):
        np = self.np
        # Ein Ton aus dem Vorrat vorn: schon gekürzt abgelegt, und danach ist das gerechnete
        # Stück nicht mehr das erste
        vorab = np.concatenate([np.zeros(7200, np.float32), np.full(24000, 0.5, np.float32)])
        auftrag = self._auftrag()
        auftrag.plan = [("Claude wartet auf deine Freigabe für einen Befehl.", False, vorab),
                        ("Danach folgt eine Beschreibung, die gerechnet wird.", True)]
        eingereiht, zeile = self._gekuerzt(auftrag, 0.5)
        self.assertIs(eingereiht[0], vorab)
        self.assertEqual((zeile["stille_ms"], self.s._stille_ms(eingereiht[1])), (300, 500))

    def test_aufnahme_fuer_den_vorrat_ungekuerzt(self):
        # Der Vorrat prüft und kürzt seine Aufnahmen selbst (vorrat.pruefen, zuschneiden)
        satz = "Claude wartet auf deine Freigabe für einen Befehl."
        auftrag = self._auftrag()
        auftrag.text = satz
        auftrag.fest = {satz: "kennung"}
        with unittest.mock.patch.object(self.dienst, "_vorrat_ablegen") as ablegen:
            eingereiht, _ = self._gekuerzt(auftrag, 0.5)
        roh = ablegen.call_args.args[2]
        self.assertEqual(self.s._stille_ms(roh), 500)
        self.assertLess(self.s._stille_ms(eingereiht[0]), 200)

    def test_stille_leer_wenn_nichts_hoerbar_ist(self):
        self.assertIsNone(self.s._stille_ms(self.np.zeros(100, self.np.float32)))
        self.assertEqual(self.s._stille_ms(self.np.r_[self.np.zeros(48), 0.5]), 2)

    def test_eingang_mit_kennung_und_ohne(self):
        jetzt = self.s._ms_epoch()
        anfrage = {"cmd": "sprich", "text": "Hallo Welt.", "quelle": "sitzung-a",
                   "kette": f"0a1b2c3d {jetzt - 300}", "kette_senden_ms": jetzt - 20,
                   "kette_dienst_gestartet": True}
        with self.assertLogs("sprechdienst", "INFO") as protokoll:
            self.assertTrue(self.dienst._bearbeiten(anfrage)["ok"])
            # Eine Kennung, die nicht passt, weist den Auftrag nicht ab
            self.assertTrue(self.dienst._bearbeiten({**anfrage, "kette": "x; rm"})["ok"])
            self.assertTrue(self.dienst._bearbeiten({**anfrage, "kette": 5})["ok"])
        mit, ohne, zahl = self._zeilen(protokoll, "Eingang")
        self.assertEqual((mit["nr"], mit["kette"], mit["dienst_gestartet"], mit["vor_ihm"],
                          mit["in_arbeit"], mit["quelle_k"]),
                         (1, "0a1b2c3d", True, 0, False,
                          self.s._quelle_kennung("sitzung-a")))
        self.assertGreaterEqual(mit["client_ms"], 300)
        self.assertGreaterEqual(mit["senden_ms"], 20)
        self.assertEqual((ohne["nr"], ohne["vor_ihm"]), (2, 1))
        self.assertNotIn("kette", ohne)
        self.assertNotIn("kette", zahl)
        self.assertNotIn("x; rm", "".join(protokoll.output))

    def test_fortsetzung_erbt_nr_und_kennung(self):
        auftrag = self._auftrag(kette="0a1b2c3d", nr=7)
        auftrag.zeiten["abgeholt"] = time.monotonic()
        self.assertTrue(self.dienst._anhalten(auftrag, [("Noch ein Satz.", True)], [],
                                              self.s.MIKROFON))
        fortsetzung = self.dienst.auftraege.get_nowait()
        self.assertEqual((fortsetzung.nr, fortsetzung.kette, fortsetzung.zeiten),
                         (7, "0a1b2c3d", {}))

    def test_eine_endzeile_je_auftrag(self):
        auftrag = self._auftrag()
        with self.assertLogs("sprechdienst", "INFO") as protokoll:
            self.dienst._ende(auftrag, "verfallen")
            self.dienst._ende(auftrag, "gestoppt")
        self.assertEqual([z["grund"] for z in self._zeilen(protokoll, "Auftrag")],
                         ["verfallen"])

    def test_client_reicht_die_kennung_weiter(self):
        gesendet = []

        def starten(warten=True, gestartet=None):
            if gestartet is not None:
                gestartet.append(True)
            return True

        def senden(anfrage, timeout=10.0):
            gesendet.append(anfrage)
            return {"ok": True}

        for umgebung in ({self.s.KETTE_VARIABLE: "0a1b2c3d 1796676022944"}, {}):
            with unittest.mock.patch.object(sys, "argv", ["sprechdienst.py", "Hallo."]), \
                    unittest.mock.patch.dict(os.environ, umgebung), \
                    unittest.mock.patch.object(self.s, "dienst_starten", side_effect=starten), \
                    unittest.mock.patch.object(self.s, "senden", side_effect=senden):
                if not umgebung:
                    os.environ.pop(self.s.KETTE_VARIABLE, None)
                self.assertEqual(self.s.main(), 0)
        mit, ohne = gesendet
        self.assertEqual((mit["kette"], mit["kette_dienst_gestartet"]),
                         ("0a1b2c3d 1796676022944", True))
        self.assertIsInstance(mit["kette_senden_ms"], int)
        self.assertFalse({"kette", "kette_senden_ms", "kette_dienst_gestartet"} & set(ohne))

    def test_dienst_erbt_die_kennung_nicht(self):
        with unittest.mock.patch.dict(os.environ, {self.s.KETTE_VARIABLE: "0a1b2c3d 1"}), \
                unittest.mock.patch.object(self.s.subprocess, "Popen") as popen:
            popen.return_value.wait.return_value = 0
            self.s._dienst_prozess(None)
        self.assertNotIn(self.s.KETTE_VARIABLE, popen.call_args.kwargs["env"])


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class Streamen(unittest.TestCase):
    """Streaming (Strom, Dienst._streamen): Ein Stück kommt in Blöcken, jeder Teil geht an den
    Player, sobald Strom ihn freigibt. Das Modell ersetzt ein Generator über Blöcke; der Player
    ist der aus KetteImDienst (ohne Gerät, mit Messpunkten)."""

    BLOCK = 7680  # 0,32 s

    def setUp(self):
        import numpy as np
        import sprechdienst
        self.s, self.np = sprechdienst, np
        self.ordner = Path(tempfile.mkdtemp(prefix="strom"))
        self.addCleanup(shutil.rmtree, self.ordner, True)
        self.dienst = sprechdienst.Dienst(self.ordner / "unbenutzt.sock", 60)
        self.dienst.zustand = "bereit"
        self.dienst.strom_an = True
        self.zeit_info = None
        patch = unittest.mock.patch.object(sprechdienst, "LETZTE_PCM", self.ordner / "letzte.pcm")
        patch.start()
        self.addCleanup(patch.stop)

    def _ton(self, still: float = 0.5, laut: float = 2.0, wert: float = 0.5):
        np = self.np
        return np.concatenate([np.zeros(int(24000 * still), np.float32),
                               np.full(int(24000 * laut), wert, np.float32)])

    def _bloecke(self, ton):
        return [ton[i:i + self.BLOCK].copy() for i in range(0, len(ton), self.BLOCK)]

    def _gen(self, ton):
        """Generator wie qwen.synthesize_stream (mit close)."""
        yield from self._bloecke(ton)

    def _auftrag(self, text="Ein Satz, der lang genug für ein eigenes Stück ist.", **weitere):
        return self.s.Auftrag(text=text, stimme="erzaehler", tempo=weitere.pop("tempo", 1.0),
                              mit_atem=True, runde=self.dienst.runde, quelle="sitzung-a",
                              **weitere)

    def _sprechen(self, auftrag, quelle, chunk=None):
        """quelle(satz) liefert die Blöcke; chunk ersetzt synthesize_chunk. Eingereihte Teile
        und die Endzeile."""
        self.dienst.player = KetteImDienst._basis(self)
        eingereiht = []
        original = self.dienst.player.queue_audio
        self.dienst.player.queue_audio = lambda ton: (eingereiht.append(ton), original(ton))
        strom = unittest.mock.patch.object(
            self.s.qwen, "synthesize_stream",
            side_effect=lambda model, satz, ref_audio, ref_text: quelle(satz))
        am_stueck = unittest.mock.patch.object(self.s.qwen, "synthesize_chunk",
                                               return_value=chunk)
        with strom, am_stueck as chunk_mock, self.assertLogs("sprechdienst", "INFO") as log:
            self.dienst._sprechen(None, auftrag, None, "", None)
        self.chunk_mock, self.protokoll = chunk_mock, log.output
        zeilen = [json.loads(z.split("Auftrag: ", 1)[1]) for z in log.output
                  if "Auftrag: {" in z]
        return eingereiht, zeilen[0]

    def test_teile_ergeben_das_stueck_und_sind_eigene_arrays(self):
        np = self.np
        ton = self._ton()
        eingereiht, zeile = self._sprechen(self._auftrag(), lambda satz: self._gen(ton))
        self.assertGreater(len(eingereiht), 2)
        erwartet = np.concatenate([self.s.vorrat.zuschneiden(ton),
                                   np.zeros(int(24000 * self.s.PAUSE_ABSATZ), np.float32)])
        self.assertTrue(np.array_equal(np.concatenate(eingereiht), erwartet))
        self.assertTrue(all(t.base is None for t in eingereiht))
        self.assertEqual((zeile["erstes_gestreamt"], zeile["start_grund"], zeile["grund"]),
                         (True, "strom", "fertig"))
        self.chunk_mock.assert_not_called()
        # Vorlauf: Der erste Teil trägt nach dem ersten Laut mindestens STROM_VORLAUF
        laut = np.flatnonzero(np.abs(eingereiht[0]) > self.s.TON_SCHWELLE)[0]
        self.assertGreaterEqual(len(eingereiht[0]) - laut, self.s.STROM_VORLAUF * 24000)
        self.assertAlmostEqual(zeile["stille_ms"], 150, delta=20)

    def test_zwischensatz_am_stueck_und_so_laut_wie_die_stimme(self):
        np, s = self.np, self.s
        sinus = np.sin(2 * np.pi * 440 * np.arange(48000) / 24000).astype(np.float32)
        ziel = -23.0 + s.ANGLEICHEN_ABSTAND
        self.dienst._stimme_lufs["erzaehler"] = -23.0
        for daneben, rest in ((0, 0), (-4, 0), (4, 0), (-10, -10 + s.ANGLEICHEN_HOECHSTENS),
                              (10, 10 - s.ANGLEICHEN_HOECHSTENS)):
            for lauter in (0.0, 8.0):
                with self.subTest(daneben=daneben, lauter=lauter):
                    ton = sinus * 10 ** ((ziel + daneben - s.lautheit(sinus)) / 20)
                    eingereiht, zeile = self._sprechen(
                        self._auftrag(angleichen=True, zwischen_ms=1, lauter=lauter),
                        lambda satz: self.fail("gestreamt"), ton)
                    # lauter kommt wie bei jeder Antwort dazu
                    self.assertAlmostEqual(s.lautheit(eingereiht[0][:48000]), ziel + rest + lauter,
                                           delta=0.2)
                    self.assertAlmostEqual(zeile["angleichen_db"][0], rest - daneben, delta=0.1)
        # Eine Antwort bleibt, wie sie ist
        eingereiht, zeile = self._sprechen(self._auftrag(), lambda satz: self._gen(sinus * 0.05))
        self.assertAlmostEqual(float(np.abs(np.concatenate(eingereiht)).max()), 0.05, places=3)
        self.assertNotIn("angleichen_db", zeile)

    def test_angleichen_ohne_messbaren_pegel(self):
        np, s = self.np, self.s
        with self.assertLogs("sprechdienst", "WARNING"):
            self.assertEqual(self.dienst._angleichen(self._ton(), "gibt-es-nicht"), 0.0)
        self.dienst._stimme_lufs["erzaehler"] = -23.0
        self.assertEqual(self.dienst._angleichen(np.zeros(24000, np.float32), "erzaehler"), 0.0)
        # Die Aufnahme jeder Stimme im Repo ist messbar
        for stimme in sorted(p.stem for p in s.qwen.VOICES_DIR.glob("*.wav")):
            self.dienst._angleichen(self._ton(), stimme)
            self.assertTrue(-30 < self.dienst._stimme_lufs[stimme] < -14, stimme)

    def test_letzte_ausgabe_und_audio_wie_eingereiht(self):
        ton = self._ton()
        eingereiht, zeile = self._sprechen(self._auftrag(), lambda satz: self._gen(ton))
        gespielt = sum(map(len, eingereiht)) / 24000
        self.assertAlmostEqual(zeile["audio_s"], round(gespielt, 1), places=1)
        self.assertEqual(len(self.s.LETZTE_PCM.read_bytes()), 2 * sum(map(len, eingereiht)))

    def test_ohne_streaming(self):
        ton = self._ton()
        faelle = {
            "Tempo 1,1": (self._auftrag(tempo=1.1), {}),
            "aus": (self._auftrag(), {"strom_an": False}),
            "erster nach dem Laden": (self._auftrag(), {"nach_laden": True}),
        }
        for name, (auftrag, setzen) in faelle.items():
            with self.subTest(name):
                self.dienst.strom_an, self.dienst.nach_laden = True, False
                for k, v in setzen.items():
                    setattr(self.dienst, k, v)
                _, zeile = self._sprechen(auftrag, lambda satz: self.fail("gestreamt"), ton)
                self.chunk_mock.assert_called()
                self.assertNotEqual(zeile.get("erstes_gestreamt"), True)
        with self.subTest("zu langsam"):
            self.dienst.nach_laden = False
            self.dienst._strom_faktoren.extend([0.9] * 10)
            _, zeile = self._sprechen(self._auftrag(), lambda satz: self.fail("gestreamt"), ton)
            self.assertEqual(zeile["strom_faktor"], 0.9)
        with self.subTest("fester Satz"):
            self.dienst._strom_faktoren.clear()
            satz = "Claude wartet auf deine Freigabe für einen Befehl."
            auftrag = self._auftrag(text=satz)
            auftrag.fest = {satz: "kennung"}
            with unittest.mock.patch.object(self.dienst, "_vorrat_ablegen"):
                self._sprechen(auftrag, lambda satz: self.fail("gestreamt"), ton)

    def test_faktor_nach_fertigem_auftrag_und_erster_nach_dem_laden(self):
        # Der erste nach dem Laden streamt nicht und zählt nicht für den Faktor (Modell kalt)
        self.dienst.nach_laden = True
        self._sprechen(self._auftrag(), lambda satz: self.fail("gestreamt"), self._ton())
        self.assertFalse(self.dienst.nach_laden)
        self.assertEqual(len(self.dienst._strom_faktoren), 0)
        _, zeile = self._sprechen(self._auftrag(), lambda satz: self._gen(self._ton()))
        self.assertTrue(zeile["erstes_gestreamt"])
        self.assertEqual(len(self.dienst._strom_faktoren), 1)

    def test_kein_block_faellt_auf_das_ganze_stueck_zurueck(self):
        ton = self._ton()
        eingereiht, zeile = self._sprechen(self._auftrag(), lambda satz: (b for b in ()), ton)
        self.chunk_mock.assert_called_once()
        self.assertEqual((len(eingereiht), zeile["erstes_gestreamt"]), (1, False))

    def test_fehler_nach_dem_ersten_block_ohne_zweiten_versuch(self):
        ton = self._ton()

        def quelle(satz):
            yield from self._bloecke(ton)[:4]
            raise RuntimeError("Modell kaputt")

        self.dienst.player = KetteImDienst._basis(self)
        with unittest.mock.patch.object(self.s.qwen, "synthesize_stream",
                                        side_effect=lambda *a: quelle(a[1])), \
                unittest.mock.patch.object(self.s.qwen, "synthesize_chunk") as chunk, \
                self.assertRaises(RuntimeError):
            self.dienst._sprechen(None, self._auftrag(), None, "", None)
        chunk.assert_not_called()

    def test_entgleistes_stueck_bricht_ab_und_schliesst_den_generator(self):
        geschlossen = []

        def endlos(satz):
            try:
                while True:
                    yield self.np.full(self.BLOCK, 0.5, self.np.float32)
            finally:
                geschlossen.append(True)

        auftrag = self._auftrag(text="Kurz, aber lang genug für ein Stück allein.")
        eingereiht, zeile = self._sprechen(auftrag, endlos)
        self.assertTrue(any("WARNING" in z and "entgleist" in z for z in self.protokoll))
        self.assertEqual((zeile["ausgelassen"], geschlossen), (1, [True]))
        grenze = (self.s.vorrat.S_JE_ZEICHEN_MAX * len(auftrag.text)
                  + self.s.vorrat.ANFANG_STILL_MAX)
        self.assertLessEqual(sum(map(len, eingereiht)) / 24000, grenze)

    def test_abbruch_zwischen_bloecken_schliesst_den_generator(self):
        geschlossen = []
        auftrag = self._auftrag()

        def quelle(satz):
            try:
                for i, block in enumerate(self._bloecke(self._ton(laut=4.0))):
                    if i == 5:
                        auftrag.abbruch.set()
                    yield block
            finally:
                geschlossen.append(True)

        _, zeile = self._sprechen(auftrag, quelle)
        self.assertEqual((zeile["grund"], geschlossen), ("abgebrochen", [True]))

    def test_lieferweg_sendet_je_teil_mit_vorlauf(self):
        gesendet = []
        auftrag = self._auftrag()
        auftrag.ziel = unittest.mock.Mock()
        ton = self._ton()
        with unittest.mock.patch.object(self.s, "_pcm_senden",
                                        side_effect=lambda ziel, ton: gesendet.append(ton) or True):
            _, zeile = self._sprechen(auftrag, lambda satz: self._gen(ton))
        self.assertGreater(len(gesendet), 2)
        laut = self.np.flatnonzero(self.np.abs(gesendet[0]) > self.s.TON_SCHWELLE)[0]
        self.assertGreaterEqual(len(gesendet[0]) - laut, self.s.STROM_VORLAUF * 24000)
        self.assertTrue(zeile["geliefert"])

    def test_daempfen_bekommt_vorlauf(self):
        (self.ordner / self.s.DAEMPFEN).touch()
        ton = self._ton()
        eingereiht, _ = self._sprechen(self._auftrag(), lambda satz: self._gen(ton))
        still = self.s.DAEMPFEN_VORLAUF + self.s.vorrat.ANFANG_BEHALTEN
        self.assertAlmostEqual(self.s._stille_ms(eingereiht[0]), still * 1000, delta=20)

    def test_mikrofon_pause_mitten_im_stueck(self):
        np = self.np
        ton = self._ton(laut=3.0)

        def quelle(satz):
            for i, block in enumerate(self._bloecke(ton)):
                if i == 7:
                    self.dienst.pause = True
                yield block

        with unittest.mock.patch.object(self.dienst, "_anhalten", return_value=True) as anhalten:
            eingereiht, zeile = self._sprechen(self._auftrag(), quelle)
        # Der erste Aufruf; danach ruft das Ende von _ausgeben während der Pause noch einmal
        aufruf = anhalten.call_args_list[0]
        rest = aufruf.args[1]
        satz, absatzende, ganz = rest[0]
        self.assertEqual((satz, absatzende), (self._auftrag().text, True))
        erwartet = np.concatenate([self.s.vorrat.zuschneiden(ton),
                                   np.zeros(int(24000 * self.s.PAUSE_ABSATZ), np.float32)])
        self.assertTrue(np.array_equal(ganz, erwartet))
        self.assertEqual(aufruf.args[3], self.s.MIKROFON)
        # Der Eintrag ist zurückgenommen, sonst käme das Stück doppelt
        self.assertEqual(zeile["audio_s"], 0.0)
        self.assertGreater(len(eingereiht), 0)

    def test_starten_nach_vorlauf_und_luecke_messen(self):
        np = self.np
        player = self.dienst.player = KetteImDienst._basis(self)
        player.puffer.append(np.zeros(int(0.4 * 24000), np.float32))
        with self.dienst._player_sperre:
            self.dienst._strom_starten()
        self.assertFalse(player.playing)
        player.puffer.append(np.zeros(int(0.2 * 24000), np.float32))
        with self.dienst._player_sperre:
            self.dienst._strom_starten()
        self.assertEqual((player.playing, player.start_info["grund"]), (True, "strom"))
        # Unterlauf: Der callback meldet den leeren Puffer, der nächste Start misst die Lücke
        player.playing = False
        player.callback(np.zeros((8, 1), np.float32), 8, None, None)
        player.leer_seit -= 0.25
        with self.dienst._player_sperre:
            self.dienst._strom_starten()
        self.assertEqual(player.starts, 2)
        self.assertAlmostEqual(player.luecken, 0.25, delta=0.05)

    def _mit_vergleich(self, vektor=None):
        """Vergleich mit der Stimme an: Pegel 0,5 ist die eigene, alles andere fremd."""
        np = self.np
        self.dienst.stimme_pruefen = True

        def nach_pegel(model, audio):
            laut = float(np.abs(audio).max()) if audio.ndim else 0.5
            return np.array([1.0, 0.0] if abs(laut - 0.5) < 0.01 else [0.9, 0.436])

        for name, ersatz in (("stimmvektor", vektor or nach_pegel),
                             ("stimmen_mitte", lambda model: np.zeros(2))):
            patch = unittest.mock.patch.object(self.s.qwen, name, side_effect=ersatz)
            patch.start()
            self.addCleanup(patch.stop)

    def _fassungen(self, *pegel):
        """Quelle, die je Aufruf die nächste Fassung liefert; geschlossen zählt die Enden."""
        self.gerechnet, self.geschlossen = 0, 0

        def quelle(satz):
            wert = pegel[self.gerechnet]
            self.gerechnet += 1
            try:
                yield from self._bloecke(self._ton(wert=wert))
            finally:
                self.geschlossen += 1

        return quelle

    def test_fremder_anfang_klingt_nie(self):
        self._mit_vergleich()
        eingereiht, zeile = self._sprechen(self._auftrag(), self._fassungen(0.2, 0.5))
        ton = self.np.concatenate(eingereiht)
        self.assertFalse((abs(ton - 0.2) < 0.01).any())
        self.assertEqual(int((abs(ton - 0.5) < 0.01).sum()), 48000)  # ganz und nur einmal
        self.assertEqual((self.gerechnet, self.geschlossen), (2, 2))
        self.assertEqual((len(zeile["stimme_fremd"]), len(zeile["stimme"])), (1, 1))
        self.assertEqual(zeile["grund"], "fertig")

    def test_eigene_stimme_ohne_zweite_fassung(self):
        self._mit_vergleich()
        _, zeile = self._sprechen(self._auftrag(), self._fassungen(0.5))
        self.assertEqual(self.gerechnet, 1)
        self.assertNotIn("stimme_fremd", zeile)

    def test_lauter_fremde_fassungen_die_letzte_klingt_und_die_stimme_ist_ausgenommen(self):
        self._mit_vergleich()
        eingereiht, zeile = self._sprechen(self._auftrag(), self._fassungen(0.2, 0.3, 0.4))
        self.assertAlmostEqual(float(self.np.concatenate(eingereiht).max()), 0.4, places=5)
        self.assertEqual((len(zeile["stimme_fremd"]), zeile["grund"]), (3, "fertig"))
        self._sprechen(self._auftrag(), self._fassungen(0.2))
        self.assertEqual(self.gerechnet, 1)

    def test_gescheiterter_vergleich_laesst_den_satz_klingen(self):
        def kaputt(model, audio):
            raise RuntimeError("Encoder fehlt")

        self._mit_vergleich(kaputt)
        eingereiht, zeile = self._sprechen(self._auftrag(), self._fassungen(0.2))
        self.assertGreater(len(eingereiht), 2)
        self.assertEqual(zeile["grund"], "fertig")
        self.assertFalse(self.dienst.stimme_pruefen)

    def test_abbruch_waehrend_des_vergleichs(self):
        self._mit_vergleich()
        auftrag = self._auftrag()

        def quelle(satz):
            self.gerechnet = getattr(self, "gerechnet", 0) + 1
            for nummer, block in enumerate(self._bloecke(self._ton(wert=0.2))):
                self.block = nummer
                if nummer == 2:
                    auftrag.abbruch.set()
                yield block

        eingereiht, zeile = self._sprechen(auftrag, quelle)
        self.assertEqual((eingereiht, zeile["grund"], self.gerechnet), ([], "abgebrochen", 1))
        self.assertEqual(self.block, 2)  # der Stopp wartet nicht auf genug Ton

    def test_fremde_stimme_am_stueck(self):
        self._mit_vergleich()
        fassungen = [self._ton(wert=0.2), None, self._ton(wert=0.5)]
        with unittest.mock.patch.object(self.s.qwen, "synthesize_chunk",
                                        side_effect=fassungen) as chunk:
            ton = self.dienst._am_stueck(None, self._auftrag(), "Ein Satz.", None, "")
        self.assertEqual((float(ton.max()), chunk.call_count), (0.5, 3))
        # Bringt ein späterer Versuch keinen Ton, bleibt die fremde Fassung statt Stille
        with unittest.mock.patch.object(self.s.qwen, "synthesize_chunk",
                                        side_effect=[self._ton(wert=0.2), None, None]):
            ton = self.dienst._am_stueck(None, self._auftrag(), "Ein Satz.", None, "")
        self.assertAlmostEqual(float(ton.max()), 0.2, places=5)

    def test_grenzen_des_vergleichs(self):
        """Roh und ohne das Gemeinsame: unter 0,945 fremd, unter 0,965 nur bei eigen unter 0,4."""
        np = self.np

        def fremd(roh, eigen, sekunden=1.5):
            # Mitte m auf der ersten Achse. ref und ist auf Länge 1, sodass ihr Skalarprodukt roh
            # und der Kosinus ihrer Abstände zu m eigen ist
            self.dienst.stimme_pruefen = True
            self.dienst._stimme_vektoren.clear()
            c = (roh - eigen) / (1 - eigen)  # m = (sqrt(c), 0, 0), beide Abstände gleich lang
            m, r = np.sqrt(c), np.sqrt(1 - c)
            ref = np.array([m, r, 0.0])
            ist = np.array([m, r * eigen, r * np.sqrt(1 - eigen ** 2)])
            self.dienst._stimmen_mitte = np.array([m, 0.0, 0.0])
            ton = np.ones(int(sekunden * 24000), np.float32)
            with unittest.mock.patch.object(self.s.qwen, "stimmvektor",
                                            side_effect=lambda model, a: ref if len(a) == 7
                                            else ist):
                return self.dienst._stimme_fremd(None, self._auftrag(), ton, np.zeros(7))

        for roh, eigen, erwartet in ((0.944, 0.8, True), (0.946, 0.8, False), (0.964, 0.39, True),
                                     (0.964, 0.41, False), (0.966, 0.1, False)):
            with self.subTest(roh=roh, eigen=eigen):
                self.assertIs(fremd(roh, eigen), erwartet)
        self.assertFalse(fremd(0.8, 0.1, sekunden=1.4))

    def test_strom_moeglich_nach_version(self):
        meta = self.s.importlib.metadata
        for stand, erwartet in (("0.6.1", False), ("0.6.4", True), ("0.6.12", True),
                                ("0.7.0rc1", True)):
            with self.subTest(stand), unittest.mock.patch.object(meta, "version",
                                                                 return_value=stand):
                self.assertIs(self.s.strom_moeglich(), erwartet)
        with unittest.mock.patch.object(meta, "version",
                                        side_effect=meta.PackageNotFoundError("mlx-audio")):
            self.assertFalse(self.s.strom_moeglich())
        with unittest.mock.patch.object(self.s, "WINDOWS", True):
            self.assertFalse(self.s.strom_moeglich())


@unittest.skipUnless(MLX_AUDIO, "mlx-audio fehlt (nur in der .venv auf dem Mac)")
class StromMitEchtemPlayer(unittest.TestCase):
    """Gestreamte Stücke im AudioPlayer von mlx-audio: Ein angespielter Teil liegt im Puffer als
    Ausschnitt (base), ein ganz gespielter fehlt. Vorrang nimmt nur Stücke zurück, deren Teile
    alle unverändert im Puffer liegen; die Pause bei belegtem Mikrofon erkennt ein Stück an
    jedem seiner Teile, auch am Ausschnitt."""

    setUp = VorrangMitEchtemPlayer.setUp

    def _fall(self, gespielt: int):
        import numpy as np
        import sprechdienst

        class OhneGeraet(echter_player()):
            def start_stream(self):
                self.playing = True

            def stop_stream(self, *, abort=False):
                self.playing = False

        dienst = sprechdienst.Dienst(Path(tempfile.gettempdir()) / "unbenutzt.sock", 60)
        player = dienst.player = OhneGeraet(sample_rate=sprechdienst.qwen.SAMPLE_RATE)
        eingereiht = []
        for satz in ("eins", "zwei"):
            teile = [np.ones(500, np.float32) for _ in range(3)]
            for t in teile:
                player.queue_audio(t)
            eingereiht.append([np.concatenate(teile), satz, False, False, False, teile])
        player.callback(np.zeros((gespielt, 1), np.float32), gespielt, None, None)
        return sprechdienst, dienst, player, eingereiht

    def test_vorrang_nimmt_nur_ganze_stuecke_zurueck(self):
        s, dienst, player, eingereiht = self._fall(700)  # Stück eins klingt im zweiten Teil
        a = s.Auftrag(text="x", stimme="erzaehler", tempo=1.0, mit_atem=True,
                      runde=dienst.runde, quelle="a")
        dienst.auftraege.put(s.Auftrag(text="Frage.", stimme="erzaehler", tempo=1.0,
                                       mit_atem=True, runde=dienst.runde, quelle="b",
                                       vorrang=True))
        self.assertTrue(dienst._anhalten(a, [], eingereiht))
        self.assertEqual([e[3] for e in eingereiht], [False, True])
        # Im Puffer bleibt der Rest von Stück eins: ein Ausschnitt und ein ganzer Teil
        self.assertEqual(sum(map(len, player.audio_buffer)), 800)
        with dienst.auftraege.mutex:
            rest = list(dienst.auftraege.queue)[1]
        self.assertEqual([e[0] for e in rest.plan], ["zwei"])
        self.assertEqual(len(rest.plan[0][2]), 1500)

    def test_pause_erkennt_ein_stueck_am_ausschnitt(self):
        _, dienst, player, eingereiht = self._fall(700)
        dienst._eingereiht = eingereiht
        with dienst._player_sperre:
            dienst._puffer_zuruecknehmen()
        self.assertEqual([e[4] for e in eingereiht], [True, True])
        self.assertEqual(len(player.audio_buffer), 0)


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class StromFenster(unittest.TestCase):
    """Strom allein: Atem und Limiter über ein Fenster ergeben dasselbe wie am ganzen Stück."""

    def setUp(self):
        import numpy as np
        import sprechdienst
        self.s, self.np = sprechdienst, np

    def _verstaerkung(self, y, sr):
        """Wie atem.verstaerkung, mit einem erkennbaren Atemzug: jede Folge von mindestens 0,2 s
        mit Pegel um 0,2, abgesenkt auf ein Achtel, ohne Rampe."""
        np = self.np
        atem = (np.abs(y) > 0.15) & (np.abs(y) < 0.25)
        gain = np.ones(len(y), np.float32)
        segs = []
        kanten = np.flatnonzero(np.diff(np.r_[0, atem.astype(np.int8), 0]))
        for a, b in zip(kanten[::2], kanten[1::2], strict=True):
            if b - a >= 0.2 * sr:
                gain[a:b] = 0.125
                segs.append((a / sr, b / sr))
        return gain, segs

    def _blockweise(self, strom, ton, block=7680):
        teile = [strom.dazu(ton[i:i + block]) for i in range(0, len(ton), block)]
        teile.append(strom.ende())
        return self.np.concatenate([t for t in teile if t is not None])

    def test_atemzug_ueber_eine_blockgrenze_wie_am_stueck(self):
        np = self.np
        # Stimme, Atemzug von 1,0 bis 1,4 s (über die Grenze bei 1,28 s), wieder Stimme
        ton = np.concatenate([np.full(24000, 0.5, np.float32), np.full(9600, 0.2, np.float32),
                              np.full(36000, 0.5, np.float32)])
        strom = self.s.Strom(self._verstaerkung, 0.0, False)
        gain, _ = self._verstaerkung(ton, 24000)
        self.assertTrue(np.allclose(self._blockweise(strom, ton), ton * gain))
        self.assertEqual(strom.atemzuege, 1)

    def test_limiter_wie_am_stueck(self):
        np = self.np
        ton = np.concatenate([np.full(24000, 0.3, np.float32), np.full(4800, 0.95, np.float32),
                              np.full(30000, 0.3, np.float32)])
        strom = self.s.Strom(None, 8.0, False)
        ganz = self.s.anheben(ton, 8.0)
        self.assertLess(float(np.abs(self._blockweise(strom, ton) - ganz).max()), 1e-3)

    def test_fehler_der_erkennung_laesst_den_atem(self):
        def kaputt(y, sr):
            raise ValueError("kaputt")

        strom = self.s.Strom(kaputt, 0.0, False)
        ton = self.np.full(24000, 0.5, self.np.float32)
        self.assertTrue(self.np.array_equal(self._blockweise(strom, ton), ton))
        self.assertIsInstance(strom.fehler, ValueError)


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen")
class QwenStrom(unittest.TestCase):
    """qwen.synthesize_stream mit einem Ersatz für das Modell von mlx-audio."""

    def setUp(self):
        import numpy as np
        import qwen
        self.q, self.np = qwen, np
        # Der Weg des Macs; unter Linux räumt der Generator danach mit mlx.core auf (eigener Test)
        patch = unittest.mock.patch.object(qwen, "IN_TEILEN", False)
        patch.start()
        self.addCleanup(patch.stop)

    def test_unter_linux_leert_er_danach_den_speicher(self):
        mx = unittest.mock.Mock()
        modul = unittest.mock.Mock(core=mx)
        with unittest.mock.patch.object(self.q, "IN_TEILEN", True), \
                unittest.mock.patch.dict(sys.modules, {"mlx": modul, "mlx.core": mx}):
            list(self.q.synthesize_stream(self._modell([self.np.ones(4, self.np.float32)]),
                                          "Ein Satz.", None, ""))
        mx.clear_cache.assert_called_once()

    def _modell(self, bloecke, tokens=1, schluss=None):
        modell = unittest.mock.Mock()

        def generate(**kwargs):
            self.kwargs = kwargs
            try:
                for b in bloecke:
                    yield unittest.mock.Mock(audio=b, token_count=tokens)
            finally:
                if schluss is not None:
                    schluss.append(True)

        modell.generate = generate
        return modell

    def test_bloecke_gekappt_eigen_leere_weg(self):
        np = self.np
        quelle = [np.array([0.5, 2.0], np.float32), np.zeros(0, np.float32),
                  np.array([-3.0], np.float32)]
        bloecke = list(self.q.synthesize_stream(self._modell(quelle), "Ein Satz.", None, ""))
        self.assertEqual([b.tolist() for b in bloecke], [[0.5, 1.0], [-1.0]])
        self.assertIsNot(bloecke[0], quelle[0])
        self.assertEqual((self.kwargs["stream"], self.kwargs["streaming_interval"]),
                         (True, self.q.STREAM_INTERVAL))

    def test_vorzeitiges_ende_schliesst_den_generator_des_modells(self):
        schluss = []
        modell = self._modell([self.np.ones(4, self.np.float32)] * 5, schluss=schluss)
        strom = self.q.synthesize_stream(modell, "Ein Satz.", None, "")
        next(strom)
        strom.close()
        self.assertEqual(schluss, [True])

    def test_token_grenze_nur_warnung(self):
        modell = self._modell([self.np.ones(4, self.np.float32)], tokens=10_000)
        with self.assertLogs("qwen", "WARNING"):
            self.assertEqual(len(list(self.q.synthesize_stream(modell, "Satz.", None, ""))), 1)


if __name__ == "__main__":
    unittest.main()
