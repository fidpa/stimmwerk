"""
test_webseite.py - die lokale Webseite: Schutz vor fremden Seiten, Aufträge, übernommene Stücke,
Tempo, Ablage, Start, LaunchAgent und webseite.sh. Ohne Modell und ohne ffmpeg

Gerechnet wird mit dem echten qwen.main() in einem eigenen Prozess, nur Modell, Referenz und
Atemerkennung sind ersetzt (QWEN_ATTRAPPE). So fällt auf, wenn sich seine Meldungen ändern.

Usage:
    .venv/bin/python -m unittest tests.test_webseite -v
"""

import argparse
import contextlib
import http.client
import importlib.util
import io
import json
import logging
import math
import os
import plistlib
import re
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "werkzeuge"))

ABHAENGIG = all(importlib.util.find_spec(m) for m in ("numpy", "soundfile"))
WINDOWS = sys.platform == "win32"

# Schreibt jedes gerechnete Stück nach gerechnet.txt. BREMSE im Text wartet, bis die Datei
# weiter existiert; KLEMMT scheitert, solange die Datei heil fehlt. Die Lautstärke hängt am Text,
# damit ein Stück an der falschen Stelle auffällt
QWEN_ATTRAPPE = '''
import sys, time, types
from pathlib import Path
sys.path.insert(0, {werkzeuge!r})
import numpy as np
import qwen
ORT = Path({ort!r})

def erzeugen(model, text, ref_audio, ref_text, abbruch=None, temperatur=None):
    if text.endswith(qwen.NACHLAUF):
        return None
    if "BREMSE" in text:
        while not (ORT / "weiter").exists():
            time.sleep(0.02)
    if "KLEMMT" in text and not (ORT / "heil").exists():
        return None
    with open(ORT / "gerechnet.txt", "a", encoding="utf-8") as f:
        f.write(text + "\\n")
    return np.full(2400, (sum(text.encode()) % 60 + 5) / 100, dtype=np.float32)

qwen.modell_laden = lambda: None
qwen.referenz_laden = lambda model, stimme: (None, "")
qwen.synthesize_chunk = erzeugen
sys.modules["atem"] = types.SimpleNamespace(attenuate=lambda audio, rate: (audio, 0))
sys.exit(qwen.main())
'''

# Merkt sich die Argumente, wartet auf Wunsch und schreibt sie als „MP3“ ins Ziel
FFMPEG_ATTRAPPE = '''
import sys, time
from pathlib import Path
ORT = Path({ort!r})
with open(ORT / "ffmpeg.txt", "a", encoding="utf-8") as f:
    f.write(" ".join(sys.argv[1:]) + "\\n")
while (ORT / "ffmpeg-bremse").exists():
    time.sleep(0.02)
if (ORT / "ffmpeg-kaputt").exists():
    print("Encoder nicht gefunden", file=sys.stderr)
    sys.exit(1)
Path(sys.argv[-1]).write_text("MP3 " + " ".join(sys.argv[1:-1]), encoding="utf-8")
'''


def warten_bis(bedingung, frist=20.0):
    ende = time.monotonic() + frist
    while not (wert := bedingung()):
        if time.monotonic() > ende:
            raise AssertionError("Frist abgelaufen")
        time.sleep(0.02)
    return wert


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen (qwen.py braucht sie)")
@unittest.skipIf(WINDOWS, "die Webseite läuft unter macOS und Linux")
class MitServer(unittest.TestCase):
    """Ein echter Server auf einem freien Port, mit eigener Ablage und erfundenen Stimmen."""

    def setUp(self):
        import qwen
        import webseite
        self.w = webseite
        self.tmp = Path(tempfile.mkdtemp(prefix="webseite"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.eigene = self.tmp / "stimmen"
        self.eigene.mkdir()
        for name in ("probe-a", "probe-b"):
            shutil.copy(REPO / "stimmen" / "erzaehler.wav", self.eigene / f"{name}.wav")
            (self.eigene / f"{name}.txt").write_text(f"Referenz {name}.", encoding="utf-8")
        (self.eigene / "probe-ohne-text.wav").write_bytes(b"RIFF")
        for ersatz in (unittest.mock.patch.object(qwen, "EIGENE_STIMMEN", self.eigene),
                       unittest.mock.patch.dict(os.environ, STIMMWERK_STIMMEN=str(self.eigene))):
            ersatz.start()
            self.addCleanup(ersatz.stop)

        attrappe = self.tmp / "qwen_attrappe.py"
        attrappe.write_text(QWEN_ATTRAPPE.format(werkzeuge=str(REPO / "werkzeuge"),
                                                 ort=str(self.tmp)), encoding="utf-8")
        skript = self.tmp / "ffmpeg_attrappe.py"
        skript.write_text(FFMPEG_ATTRAPPE.format(ort=str(self.tmp)), encoding="utf-8")
        ffmpeg = self.tmp / "ffmpeg"
        ffmpeg.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{skript}" "$@"\n', encoding="utf-8")
        ffmpeg.chmod(0o755)
        maske = os.umask(0o077)  # wie in webseite.main()
        self.addCleanup(os.umask, maske)
        self.protokoll = io.StringIO()
        handler = logging.StreamHandler(self.protokoll)
        webseite.log.addHandler(handler)
        self.addCleanup(webseite.log.removeHandler, handler)
        stufe, weiter = webseite.log.level, webseite.log.propagate
        webseite.log.setLevel(logging.INFO)
        webseite.log.propagate = False
        self.addCleanup(webseite.log.setLevel, stufe)
        self.addCleanup(setattr, webseite.log, "propagate", weiter)

        self.befehle = {"qwen_befehl": [sys.executable, str(attrappe)],
                        "modell_befehl": [sys.executable, "-c", ""], "ffmpeg": str(ffmpeg)}
        self.v = self.ablage()
        self.v.vorbereiten()
        self.server = webseite.Server(0, self.v, webseite.SEITE.read_bytes())
        self.port = self.server.server_port
        faden = threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True)
        faden.start()
        self.addCleanup(faden.join)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.v.beenden)

    def ablage(self):
        """Vertonungen über demselben Ordner, wie ein (neu) gestarteter Server sie anlegt."""
        return self.w.Vertonungen(self.tmp / "ablage", **self.befehle)

    # Anfragen

    def roh(self, methode, weg, koepfe, inhalt=b""):
        """Anfrage mit genau diesen Kopfzeilen: (Status, Kopfzeilen, Inhalt)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        self.addCleanup(c.close)
        c.putrequest(methode, weg, skip_host=True, skip_accept_encoding=True)
        for name, wert in koepfe:
            c.putheader(name, wert)
        c.endheaders(inhalt)
        a = c.getresponse()
        return a.status, a.headers, a.read()

    def koepfe(self, **ersetzt):
        """Kopfzeilen der eigenen Seite; ein Wert None lässt die Zeile weg."""
        alle = {"Host": f"127.0.0.1:{self.port}", "Sec-Fetch-Site": "same-origin",
                "Origin": f"http://127.0.0.1:{self.port}", "Content-Type": "application/json"}
        alle |= {k.replace("_", "-"): w for k, w in ersetzt.items()}
        return [(k, w) for k, w in alle.items() if w is not None]

    def holen(self, weg):
        status, _, inhalt = self.roh("GET", weg, self.koepfe(Origin=None, Content_Type=None))
        return status, inhalt

    def stand(self):
        return json.loads(self.holen("/stand")[1])

    def senden(self, weg, **felder):
        inhalt = json.dumps(felder).encode()
        status, _, antwort = self.roh(
            "POST", weg, [*self.koepfe(), ("Content-Length", str(len(inhalt)))], inhalt)
        return status, json.loads(antwort)

    # Aufträge

    def starten(self, text, stimme="probe-a", **felder):
        status, antwort = self.senden("/vertonungen", text=text, stimme=stimme,
                                      **{"tempo": 1.0, **felder})
        self.assertEqual(status, 201, antwort)
        return antwort["kennung"]

    def ende(self, kennung):
        warten_bis(lambda: self.v.lauf is None)
        return self.v.lesen(kennung)

    def fertig(self, text, stimme="probe-a", **felder):
        kennung = self.starten(text, stimme, **felder)
        auftrag = self.ende(kennung)
        self.assertEqual(auftrag["zustand"], "fertig", auftrag)
        return kennung

    def gerechnet(self):
        """Die seit dem letzten Aufruf gerechneten Stücke."""
        datei = self.tmp / "gerechnet.txt"
        zeilen = datei.read_text(encoding="utf-8").splitlines() if datei.exists() else []
        datei.unlink(missing_ok=True)
        return zeilen


class Schutz(MitServer):
    def test_seite_nur_unter_der_eigenen_adresse(self):
        eigene = f"127.0.0.1:{self.port}"
        self.assertEqual(self.roh("GET", "/", [("Host", eigene)])[0], 200)
        for koepfe in ([], [("Host", "fremd.example")], [("Host", f"fremd.example:{self.port}")],
                       [("Host", "127.0.0.1")], [("Host", eigene), ("Host", eigene)],
                       [("Host", eigene), ("Host", "fremd.example")]):
            for methode, weg in (("GET", "/"), ("GET", "/stand"), ("POST", "/vertonungen"),
                                 ("HEAD", "/"), ("OPTIONS", "/vertonungen")):
                with self.subTest(koepfe=koepfe, methode=methode):
                    status = self.roh(methode, weg, [*koepfe, ("Sec-Fetch-Site", "same-origin")])[0]
                    self.assertEqual(status, 403)

    def test_localhost_leitet_um(self):
        status, kopf, _ = self.roh("GET", "/", [("Host", f"localhost:{self.port}")])
        self.assertEqual((status, kopf["Location"]), (302, f"http://127.0.0.1:{self.port}/"))

    def test_lesen_nur_von_der_eigenen_seite(self):
        kennung = self.fertig("Ein Satz.")
        for weg in ("/stand", f"/vertonungen/{kennung}/text",
                    f"/vertonungen/{kennung}/ton.mp3?tempo=1.0",
                    f"/vertonungen/{kennung}/ende", "/?x=1", "/gibtsnicht"):
            for herkunft in (None, "none", "same-site", "cross-site"):
                with self.subTest(weg=weg, herkunft=herkunft):
                    status, _, inhalt = self.roh("GET", weg, self.koepfe(Sec_Fetch_Site=herkunft))
                    self.assertEqual(status, 403)
                    self.assertNotIn(b"probe-a", inhalt)

    def test_aendern_braucht_herkunft_und_json(self):
        inhalt = json.dumps({"text": "Fremd.", "stimme": "probe-a", "tempo": 1.0}).encode()
        for ersetzt, erwartet in (({"Origin": None}, 403), ({"Origin": "null"}, 403),
                                  ({"Origin": "http://fremd.example"}, 403),
                                  ({"Origin": f"http://localhost:{self.port}"}, 403),
                                  ({"Sec_Fetch_Site": None}, 403),
                                  ({"Sec_Fetch_Site": "same-site"}, 403),
                                  ({"Content_Type": None}, 415),
                                  ({"Content_Type": "text/plain"}, 415),
                                  ({"Content_Type": "application/x-www-form-urlencoded"}, 415)):
            with self.subTest(ersetzt=ersetzt):
                koepfe = [*self.koepfe(**ersetzt), ("Content-Length", str(len(inhalt)))]
                self.assertEqual(self.roh("POST", "/vertonungen", koepfe, inhalt)[0], erwartet)
        self.assertEqual(self.v.kennungen(), [])

    def test_andere_methoden(self):
        for methode in ("PUT", "DELETE", "HEAD", "OPTIONS"):
            with self.subTest(methode=methode):
                self.assertEqual(self.roh(methode, "/stand", self.koepfe())[0], 405)

    def test_laenge_der_anfrage(self):
        zu_gross = str(self.w.MAX_ANFRAGE + 1)
        for koepfe, erwartet in (([], 400), ([("Content-Length", "-1")], 400),
                                 ([("Content-Length", "2"), ("Content-Length", "3")], 400),
                                 ([("Transfer-Encoding", "chunked")], 400),
                                 ([("Content-Length", zu_gross)], 413)):
            with self.subTest(koepfe=koepfe):
                self.assertEqual(
                    self.roh("POST", "/vertonungen", [*self.koepfe(), *koepfe])[0], erwartet)

    def test_kaputtes_json(self):
        for inhalt in (b"{", b"[]", b"\xff\xfe", b"[" * 100_000, b"null"):
            with self.subTest(inhalt=inhalt[:10]):
                koepfe = [*self.koepfe(), ("Content-Length", str(len(inhalt)))]
                self.assertEqual(self.roh("POST", "/vertonungen", koepfe, inhalt)[0], 400)

    def test_alter_browser_bekommt_einen_eigenen_satz(self):
        _, _, inhalt = self.roh("GET", "/stand", self.koepfe(Sec_Fetch_Site=None))
        self.assertIn("zu alt", json.loads(inhalt)["fehler"])

    def test_kennung_verlaesst_die_ablage_nicht(self):
        for kennung in ("..", "../..", "%2e%2e", "0" * 31, "0" * 33, "A" * 32):
            for weg in (f"/vertonungen/{kennung}/text", f"/vertonungen/{kennung}/ton.mp3"):
                with self.subTest(weg=weg):
                    self.assertEqual(self.holen(weg)[0], 404)
            self.assertEqual(self.senden(f"/vertonungen/{kennung}/loeschen")[0], 404)
        self.assertEqual(self.holen(f"/vertonungen/{'0' * 32}/text")[0], 404)

    def test_kopfzeilen_und_nonce(self):
        host = [("Host", f"127.0.0.1:{self.port}")]
        nonces = set()
        for _ in range(2):
            _, kopf, inhalt = self.roh("GET", "/", host)
            csp = kopf["Content-Security-Policy"]
            nonce = re.search(r"script-src 'nonce-([\w-]+)'", csp).group(1)
            nonces.add(nonce)
            self.assertEqual(inhalt.decode().count(f'nonce="{nonce}"'), 2)
            self.assertNotIn(b"{{NONCE}}\"", inhalt)
            for teil in ("default-src 'none'", "media-src blob:", "frame-ancestors 'none'",
                         "base-uri 'none'", "form-action 'none'"):
                self.assertIn(teil, csp)
            self.assertNotIn("unsafe", csp)
        self.assertEqual(len(nonces), 2)
        for _, kopf, _ in (self.roh("GET", "/", host), self.roh("GET", "/stand", self.koepfe()),
                           self.roh("GET", "/stand", host)):
            self.assertEqual(kopf["Cross-Origin-Resource-Policy"], "same-origin")
            self.assertEqual(kopf["X-Content-Type-Options"], "nosniff")
            self.assertEqual(kopf["Cache-Control"], "no-store")
            self.assertIsNone(kopf["Access-Control-Allow-Origin"])

    def test_seite_laedt_nichts_von_aussen(self):
        seite = (REPO / "werkzeuge" / "webseite.html").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"https?://(?!www\.w3\.org/2000/svg)", seite), [])
        for verboten in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write",
                         " style=", " onclick="):
            self.assertNotIn(verboten, seite)

    def test_kaputte_anfragezeile(self):
        with socket.create_connection(("127.0.0.1", self.port), timeout=20) as s:
            s.sendall(b"GET / zwei drei HTTP/1.1\r\n\r\n")
            antwort = b"".join(iter(lambda: s.recv(4096), b""))
        self.assertIn(b" 400 ", antwort.splitlines()[0])
        self.assertNotIn(b"zwei", antwort)


class Auftrag(MitServer):
    def test_bis_zur_mp3(self):
        kennung = self.fertig("Erster Absatz.\n\nZweiter Absatz.", tempo=1.25)
        self.assertEqual(self.gerechnet(), ["Erster Absatz.", "Zweiter Absatz."])
        (eintrag,) = self.stand()["vertonungen"]
        # zwei Stücke zu 0,1 s und zweimal die Pause nach einem Absatz
        self.assertAlmostEqual(eintrag["dauer"], 2 * (0.1 + 0.8))
        self.assertEqual([eintrag[f] for f in ("kennung", "stimme", "tempo", "anfang")],
                         [kennung, "probe-a", 1.25, "Erster Absatz. Zweiter Absatz."])
        status, mp3 = self.holen(f"/vertonungen/{kennung}/ton.mp3?tempo=1.25")
        self.assertEqual(status, 200)
        self.assertIn(b"atempo=1.25", mp3)
        text = json.loads(self.holen(f"/vertonungen/{kennung}/text")[1])["text"]
        self.assertEqual(text, "Erster Absatz.\n\nZweiter Absatz.")

    def test_stimmen(self):
        stimmen = {s["name"]: s for s in self.stand()["stimmen"]}
        self.assertEqual(stimmen["probe-a"], {"name": "probe-a", "eigen": True, "bereit": True})
        self.assertFalse(stimmen["probe-ohne-text"]["bereit"])
        self.assertFalse(stimmen["erzaehler"]["eigen"])

    def test_ungueltige_eingaben(self):
        gut = {"text": "Ein Satz.", "stimme": "probe-a", "tempo": 1.0}
        for falsch in ({"text": ""}, {"text": " \n "}, {"text": None}, {"text": "\ud800"},
                       {"text": "a" * (self.w.MAX_ZEICHEN + 1)}, {"stimme": "gibtsnicht"},
                       {"stimme": "../probe-a"}, {"stimme": None}, {"stimme": "probe-ohne-text"},
                       {"tempo": 0.45}, {"tempo": 2.1}, {"tempo": "nan"}, {"tempo": None},
                       {"tempo": True}):
            with self.subTest(falsch=str(falsch)[:40]):
                status, antwort = self.senden("/vertonungen", **gut | falsch)
                self.assertEqual(status, 400)
                self.assertTrue(antwort["fehler"])
        self.assertEqual((self.v.kennungen(), self.v.lauf), ([], None))

    def test_laengster_text_passt_in_die_anfrage(self):
        """Auch wenn jedes Zeichen als zwei \\u-Folgen ankommt."""
        text = "\U0001f600" * self.w.MAX_ZEICHEN
        self.assertLess(len(json.dumps({"text": text})), self.w.MAX_ANFRAGE)

    def test_zweiter_auftrag_wird_abgewiesen(self):
        erster = self.starten("BREMSE eins.")
        status, antwort = self.senden("/vertonungen", text="Zwei.", stimme="probe-a", tempo=1.0)
        self.assertEqual(status, 409)
        self.assertIn("läuft schon", antwort["fehler"])
        laeuft = self.stand()["laeuft"]
        self.assertEqual((laeuft["kennung"], laeuft["fertig"], laeuft["gesamt"]), (erster, 0, 1))
        (self.tmp / "weiter").touch()
        self.assertEqual(self.ende(erster)["zustand"], "fertig")
        self.fertig("Zwei.")

    def test_fortschritt_zaehlt_fertige_stuecke(self):
        kennung = self.starten("Eins.\n\nBREMSE zwei.")
        warten_bis(lambda: self.stand()["laeuft"]["fertig"] == 1)
        (self.tmp / "weiter").touch()
        self.ende(kennung)

    def test_ende_abwarten(self):
        """Die Antwort kommt mit dem Ende der Vertonung, spätestens nach WARTEN Sekunden."""
        kennung = self.starten("BREMSE eins.")
        with unittest.mock.patch.object(self.w, "WARTEN", 0.1):
            self.assertEqual(self.holen(f"/vertonungen/{kennung}/ende")[0], 200)
        self.assertTrue(self.v.laeuft(kennung))
        faden = threading.Timer(0.3, (self.tmp / "weiter").touch)
        faden.start()
        self.assertEqual(self.holen(f"/vertonungen/{kennung}/ende")[0], 200)
        self.assertEqual(self.v.lesen(kennung)["zustand"], "fertig")
        self.assertEqual(self.holen(f"/vertonungen/{kennung}/ende")[0], 200)

    def test_abbrechen(self):
        kennung = self.starten("Eins.\n\nBREMSE zwei.")
        prozess = self.v.lauf.prozess
        self.assertEqual(self.senden(f"/vertonungen/{kennung}/abbrechen")[0], 200)
        self.assertIsNotNone(prozess.returncode)
        self.assertEqual((self.v.kennungen(), self.v.lauf), ([], None))
        self.assertEqual(self.senden(f"/vertonungen/{kennung}/abbrechen")[0], 409)
        self.fertig("Danach geht es weiter.")

    def test_fehler_mit_stelle_dann_erneut(self):
        kennung = self.starten("Eins.\n\nKLEMMT hier.\n\nDrei.")
        auftrag = self.ende(kennung)
        self.assertEqual(auftrag["zustand"], "fehler")
        self.assertIn("keinen brauchbaren Ton", auftrag["grund"])
        self.assertEqual(auftrag["stelle"], "KLEMMT hier.")
        self.assertEqual(self.holen(f"/vertonungen/{kennung}/ton.mp3")[0], 409)
        self.assertEqual(self.gerechnet(), ["Eins."])
        (self.tmp / "heil").touch()
        self.assertEqual(self.senden(f"/vertonungen/{kennung}/erneut")[0], 200)
        auftrag = self.ende(kennung)
        self.assertEqual((auftrag["zustand"], auftrag["uebernommen"]), ("fertig", 1))
        self.assertNotIn("grund", auftrag)
        self.assertEqual(self.gerechnet(), ["KLEMMT hier.", "Drei."])
        self.assertEqual(self.senden(f"/vertonungen/{kennung}/erneut")[0], 409)

    def test_fehlergrund(self):
        stuecke = ["Eins.", "Zwei."]
        for ausgabe, rc, grund, stelle in (
                ("Stück 1/2 (3 s)\nMemoryError: voll\n", 1, "MemoryError: voll", "Zwei."),
                ("ImportError: mlx fehlt\n", 1, "ImportError: mlx fehlt", ""),
                ("Stück 1/2 (3 s)\n", -9, "Signal 9", "Zwei."), ("", 1, "Code 1", "")):
            with self.subTest(ausgabe=ausgabe):
                gefunden = self.w.fehlergrund(ausgabe, rc, stuecke)
                self.assertIn(grund, gefunden[0])
                self.assertEqual(gefunden[1], stelle)
        # Das zweite Stück ist übernommen, gescheitert ist also das dritte
        self.assertEqual(self.w.fehlergrund("Stück 1/3 (3 s)\n", -9, [*stuecke, "Drei."],
                                            frozenset({1, 2}))[1], "Drei.")

    def test_titel_endet_an_einer_wortgrenze(self):
        self.assertEqual(self.w.titel("Eins\n\n zwei."), "Eins zwei.")
        self.assertEqual(self.w.titel("Wort, " * 40), "Wort, " * 19 + "Wort …")
        self.assertEqual(self.w.titel("x" * 200), "x" * 120 + " …")

    def test_nach_einem_neustart_fortsetzen(self):
        kennung = self.starten("Eins.\n\nBREMSE zwei.")
        warten_bis(lambda: self.stand()["laeuft"]["fertig"] == 1)
        self.v.beenden()
        self.assertEqual(self.ende(kennung)["zustand"], "abgebrochen")
        (self.v.ordner / kennung / "ton.teil.wav").touch()
        self.v = self.server.vertonungen = self.ablage()
        self.v.vorbereiten()
        self.assertEqual(self.stand()["vertonungen"][0]["zustand"], "abgebrochen")
        self.assertFalse((self.v.ordner / kennung / "ton.teil.wav").exists())
        (self.tmp / "weiter").touch()
        self.gerechnet()
        self.assertEqual(self.senden(f"/vertonungen/{kennung}/erneut")[0], 200)
        self.assertEqual(self.ende(kennung)["zustand"], "fertig")
        self.assertEqual(self.gerechnet(), ["BREMSE zwei."])

    def test_modell_fehlt(self):
        self.v.modell_befehl = [sys.executable, "-c", "raise SystemExit(3)"]
        status, antwort = self.senden("/vertonungen", text="Eins.", stimme="probe-a", tempo=1.0)
        self.assertEqual(status, 409)
        self.assertIn("einrichten.sh", antwort["fehler"])
        self.assertEqual((self.v.kennungen(), self.v.lauf), ([], None))

    def test_modell_nicht_pruefbar(self):
        for befehl, meldung in (([sys.executable, "-c", "raise SystemExit('Cache kaputt')"],
                                 "Cache kaputt"),
                                ([str(self.tmp / "gibtsnicht")], "FileNotFoundError")):
            self.v.modell_befehl = befehl
            status, antwort = self.senden("/vertonungen", text="Eins.", stimme="probe-a", tempo=1)
            self.assertEqual((status, self.v.lauf), (500, None))
            self.assertIn(meldung, antwort["fehler"])

    def test_ende_ohne_brauchbaren_ton(self):
        """Exit 0 ohne lesbare Tondatei ist ein Fehler, Exit 130 (Strg+C) ein Abbruch."""
        for code, zustand in ((0, "fehler"), (130, "abgebrochen")):
            with self.subTest(code=code):
                self.v.qwen_befehl = [sys.executable, "-c", f"raise SystemExit({code})"]
                auftrag = self.ende(self.starten("Eins."))
                self.assertEqual(auftrag["zustand"], zustand)

    def test_ablage_nicht_beschreibbar(self):
        with unittest.mock.patch.object(self.v, "schreiben",
                                        side_effect=OSError(self.w.errno.ENOSPC, "voll")):
            status, antwort = self.senden("/vertonungen", text="Eins.", stimme="probe-a", tempo=1)
        self.assertEqual((status, self.v.kennungen(), self.v.lauf), (500, [], None))
        self.assertIn("Speicherplatz ist voll", antwort["fehler"])


class Stuecke(MitServer):
    """Der zweite Versuch: Was gleich bleibt, wird übernommen."""

    def setUp(self):
        super().setUp()
        self.vorlage = self.fertig("Eins.\n\nZwei.\n\nDrei.")
        self.gerechnet()

    def nochmal(self, text, stimme="probe-a", **felder):
        kennung = self.fertig(text, stimme, vorlage=self.vorlage, **felder)
        return self.gerechnet(), self.v.lesen(kennung)

    def test_geaendertes_wort(self):
        gerechnet, auftrag = self.nochmal("Eins.\n\nZwo.\n\nDrei.")
        self.assertEqual((gerechnet, auftrag["uebernommen"]), (["Zwo."], 2))

    def test_eingefuegter_absatz_verschiebt_die_nummern(self):
        gerechnet, auftrag = self.nochmal("Null.\n\nEins.\n\nZwei.\n\nDrei.")
        self.assertEqual((gerechnet, auftrag["uebernommen"]), (["Null."], 3))
        self.assertAlmostEqual(auftrag["dauer"], 4 * 0.9)
        # Jedes Stück steht an seiner Stelle: Derselbe Text ganz neu gerechnet klingt gleich
        neu = self.fertig("Null.\n\nEins.\n\nZwei.\n\nDrei.", uebernehmen=False)
        toene = {(self.v.ordner / k / "ton.wav").read_bytes() for k in self.v.kennungen()
                 if self.v.lesen(k)["summe"] == auftrag["summe"]}
        self.assertEqual((len(self.gerechnet()), self.v.lesen(neu)["fassung"]), (4, 2))
        self.assertEqual(len(toene), 1)

    def test_mehrfaches_stueck(self):
        self.assertEqual(self.nochmal("Eins.\n\nEins.\n\nEins.")[0], [])

    def test_andere_stimme(self):
        gerechnet, auftrag = self.nochmal("Eins.\n\nZwo.\n\nDrei.", "probe-b")
        self.assertEqual((len(gerechnet), auftrag["uebernommen"]), (3, 0))

    def test_neue_aufnahme_unter_demselben_namen(self):
        (self.eigene / "probe-a.txt").write_text("Andere Referenz.", encoding="utf-8")
        self.assertEqual(len(self.nochmal("Eins.\n\nZwo.\n\nDrei.")[0]), 3)

    def test_unveraenderter_text_ist_eine_neue_fassung(self):
        gerechnet, auftrag = self.nochmal("Eins.\n\nZwei.\n\nDrei.")
        self.assertEqual((len(gerechnet), auftrag["fassung"]), (3, 2))

    def test_abgeschaltet(self):
        self.assertEqual(len(self.nochmal("Eins.\n\nZwo.\n\nDrei.", uebernehmen=False)[0]), 3)

    def test_vorlage_geloescht_oder_unsinnig(self):
        self.senden(f"/vertonungen/{self.vorlage}/loeschen")
        self.assertEqual(len(self.nochmal("Eins.\n\nZwo.")[0]), 2)
        self.vorlage = "../../etc"
        self.assertEqual(len(self.nochmal("Eins.\n\nDrei.")[0]), 2)


class Tempo(MitServer):
    def aufrufe(self):
        datei = self.tmp / "ffmpeg.txt"
        return datei.read_text(encoding="utf-8").splitlines() if datei.exists() else []

    def test_wie_vorlesen_sh(self):
        for tempo, filter_ in ((1.0, ""), (1.25, "-af atempo=1.25 "), (0.5, "-af atempo=0.50 ")):
            befehl = " ".join(
                self.w.ffmpeg_argumente("ffmpeg", Path("a.wav"), tempo, Path("b.mp3")))
            self.assertEqual(befehl, f"ffmpeg -v error -nostdin -y -i a.wav {filter_}"
                                     "-codec:a libmp3lame -q:a 2 b.mp3")
        self.assertIn("-codec:a libmp3lame -q:a 2", (REPO / "vorlesen.sh").read_text("utf-8"))

    def test_lesen_und_grenzen(self):
        for wert, erwartet in (("1.25", 1.25), (1.2500001, 1.25), ("0.5", 0.5), (2, 2.0),
                              (1.02, 1.0)):
            self.assertEqual(self.w.tempo_lesen(wert), erwartet)
        for wert in ("", "nan", "inf", "1e0", "0.49", "2.01", "1.0;ls", float("nan"), [],
                     None, True):
            with self.subTest(wert=wert), self.assertRaises(self.w.Fehler):
                self.w.tempo_lesen(wert)

    def test_neues_tempo_rechnet_nicht_neu(self):
        kennung = self.fertig("Ein Satz.")
        self.gerechnet()
        for tempo in ("0.50", "1.00", "2.00"):
            self.assertEqual(self.holen(f"/vertonungen/{kennung}/ton.mp3?tempo={tempo}")[0], 200)
        self.assertEqual(self.holen(f"/vertonungen/{kennung}/ton.mp3?tempo=3")[0], 400)
        self.assertEqual((len(self.aufrufe()), self.gerechnet()), (3, []))
        self.assertEqual(list((self.v.ordner / kennung).glob("*.mp3")), [])

    def test_tempo_wird_gemerkt(self):
        kennung = self.fertig("Ein Satz.")
        self.assertEqual(self.senden(f"/vertonungen/{kennung}/tempo", tempo=1.4)[0], 200)
        self.assertEqual(self.senden(f"/vertonungen/{kennung}/tempo", tempo=9)[0], 400)
        self.assertEqual(self.v.lesen(kennung)["tempo"], 1.4)

    def test_ueberholte_anfrage_startet_kein_ffmpeg(self):
        """Der Regler ist schon weiter: Wer nicht mehr wartet, kostet keine Umrechnung, und die
        letzte Anfrage bekommt ihr eigenes Tempo."""
        kennung = self.fertig("Ein Satz.")
        bremse = self.tmp / "ffmpeg-bremse"
        bremse.touch()
        antworten = {}

        def fragen(tempo):
            antworten[tempo] = self.holen(f"/vertonungen/{kennung}/ton.mp3?tempo={tempo}")

        erste = threading.Thread(target=fragen, args=("1.10",))
        erste.start()
        warten_bis(lambda: len(self.aufrufe()) == 1)
        weg = http.client.HTTPConnection("127.0.0.1", self.port)
        weg.request("GET", f"/vertonungen/{kennung}/ton.mp3?tempo=1.20",
                    headers={"Sec-Fetch-Site": "same-origin"})
        time.sleep(0.2)
        weg.close()
        letzte = threading.Thread(target=fragen, args=("1.30",))
        letzte.start()
        time.sleep(0.2)
        bremse.unlink()
        erste.join()
        letzte.join()
        self.assertIn(b"atempo=1.10", antworten["1.10"][1])
        self.assertIn(b"atempo=1.30", antworten["1.30"][1])
        self.assertNotIn("atempo=1.20", " ".join(self.aufrufe()))

    def test_fehler_von_ffmpeg(self):
        kennung = self.fertig("Ein Satz.")
        (self.tmp / "ffmpeg-kaputt").touch()
        status, inhalt = self.holen(f"/vertonungen/{kennung}/ton.mp3")
        self.assertEqual(status, 500)
        self.assertIn("Encoder nicht gefunden", inhalt.decode())
        self.v.ffmpeg = str(self.tmp / "gibtsnicht")
        self.assertIn("ffmpeg fehlt", self.holen(f"/vertonungen/{kennung}/ton.mp3")[1].decode())

    def test_loeschen_waehrend_der_umrechnung(self):
        kennung = self.fertig("Ein Satz.")
        (self.tmp / "ffmpeg-bremse").touch()
        antwort = []
        faden = threading.Thread(
            target=lambda: antwort.append(self.holen(f"/vertonungen/{kennung}/ton.mp3")))
        faden.start()
        warten_bis(self.aufrufe)
        self.assertEqual(self.senden(f"/vertonungen/{kennung}/loeschen")[0], 200)
        faden.join()
        self.assertEqual(antwort[0][0], 500)
        self.assertFalse((self.v.ordner / kennung).exists())


class Ablage(MitServer):
    def test_rechte(self):
        kennung = self.fertig("Ein Satz.")
        for pfad in [self.v.ordner, *self.v.ordner.rglob("*")]:
            erwartet = 0o700 if pfad.is_dir() else 0o600
            self.assertEqual(stat.S_IMODE(pfad.stat().st_mode), erwartet, pfad.name)
        self.assertEqual({p.name for p in (self.v.ordner / kennung).iterdir()},
                         {"auftrag.json", "ausgabe.txt", "stuecke", "text.txt", "ton.wav"})

    def test_loeschen(self):
        a, b = self.fertig("Eins."), self.fertig("Zwei.")
        self.assertEqual(self.senden(f"/vertonungen/{a}/loeschen")[0], 200)
        self.assertEqual(self.v.kennungen(), [b])
        self.assertEqual(self.senden(f"/vertonungen/{a}/loeschen")[0], 404)

    def test_alle_loeschen_laesst_den_laufenden(self):
        self.fertig("Eins.")
        laeuft = self.starten("BREMSE zwei.")
        self.assertEqual(self.senden("/vertonungen/loeschen")[0], 200)
        self.assertEqual(self.v.kennungen(), [laeuft])

    def test_nach_dreissig_tagen(self):
        alt, neu = self.fertig("Alt."), self.fertig("Neu.")
        self.v.schreiben(alt, self.v.lesen(alt) | {"erstellt": time.time() - 31 * 86400})
        kaputt = self.v.ordner / ("0" * 32)
        kaputt.mkdir()
        os.utime(kaputt, (0, 0))
        fremd = self.v.ordner / "notizen"
        fremd.mkdir()
        os.utime(fremd, (0, 0))
        self.v.alte_loeschen()
        self.assertEqual(self.v.kennungen(), [neu])
        self.assertTrue(fremd.exists())

    def test_kaputter_eintrag_stoert_die_uebrigen_nicht(self):
        heil, kaputt = self.fertig("Heil."), self.fertig("Kaputt.")
        gut = self.v.lesen(kaputt)
        datei = self.v.ordner / kaputt / "auftrag.json"
        for inhalt in ("", "[]", "null", "{}", json.dumps(gut | {"erstellt": "gestern"}),
                       json.dumps(gut | {"erstellt": None}),
                       json.dumps(gut | {"erstellt": math.nan}),
                       json.dumps(gut | {"zustand": "unbekannt"}),
                       json.dumps(gut | {"zustand": []}),
                       json.dumps(gut | {"tempo": True}), json.dumps(gut | {"anfang": 3}),
                       json.dumps({k: w for k, w in gut.items() if k != "dauer"})):
            with self.subTest(inhalt=inhalt[:60]):
                datei.write_text(inhalt, encoding="utf-8")
                self.assertEqual([v["kennung"] for v in self.stand()["vertonungen"]], [heil])
                self.ablage().vorbereiten()

    def test_ein_server_je_ablage(self):
        self.assertTrue(self.v.sperren())
        self.assertFalse(self.ablage().sperren())
        self.v.sperrdatei.close()
        zweiter = self.ablage()
        self.assertTrue(zweiter.sperren())
        zweiter.sperrdatei.close()

    def test_sperre_gilt_bis_auch_das_rechnen_endet(self):
        """Stirbt nur der Server, schreibt qwen.py noch in die Ablage."""
        self.assertTrue(self.v.sperren())
        kennung = self.starten("BREMSE eins.")
        self.v.sperrdatei.close()
        zweiter = self.ablage()
        self.assertFalse(zweiter.sperren())
        (self.tmp / "weiter").touch()
        self.ende(kennung)
        self.assertTrue(zweiter.sperren())
        zweiter.sperrdatei.close()

    def test_loeschen_scheitert_nicht_still(self):
        kennung = self.fertig("Eins.")
        with unittest.mock.patch.object(self.w.shutil, "rmtree"):
            status, antwort = self.senden(f"/vertonungen/{kennung}/loeschen")
        self.assertEqual(status, 500)
        self.assertIn("nicht ganz löschen", antwort["fehler"])

    def test_laufender_auftrag_veraltet_nicht(self):
        kennung = self.starten("BREMSE eins.")
        self.v.alte_loeschen(time.time() + 31 * 86400)
        self.assertEqual(self.v.kennungen(), [kennung])

    def test_protokoll_ohne_text_und_stimme(self):
        self.fertig("Geheimer Satz.")
        self.ende(self.starten("KLEMMT geheim."))
        fehler = RuntimeError("Geheim probe-a")
        with unittest.mock.patch.object(self.v, "liste", side_effect=fehler):
            self.assertEqual(self.holen("/stand")[0], 500)
        protokoll = self.protokoll.getvalue()
        self.assertIn("beginnt", protokoll)
        self.assertIn("RuntimeError", protokoll)
        for verboten in ("eheim", "probe-a", "KLEMMT"):
            self.assertNotIn(verboten, protokoll)


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen (qwen.py braucht sie)")
class LaunchAgent(unittest.TestCase):
    def test_plist(self):
        import webseite
        werte = {"STIMMWERK_STIMMEN": "/irgendwo/stimmen", "HF_HOME": "", "GEHEIM": "x"}
        with unittest.mock.patch.dict(os.environ, werte):
            for name in ("XDG_CONFIG_HOME", "XDG_CACHE_HOME", "HF_HUB_CACHE"):
                os.environ.pop(name, None)
            inhalt = webseite.plist_inhalt(8123, "/opt/homebrew/bin/ffmpeg")
        self.assertEqual(plistlib.loads(plistlib.dumps(inhalt)), inhalt)
        self.assertEqual(inhalt["ProgramArguments"][-3:], ["--ohne-browser", "--port", "8123"])
        self.assertEqual((inhalt["KeepAlive"], inhalt["ProcessType"], inhalt["Umask"]),
                         ({"SuccessfulExit": False}, "Interactive", 0o077))
        self.assertEqual(inhalt["EnvironmentVariables"], {
            "PATH": "/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin",
            "STIMMWERK_STIMMEN": "/irgendwo/stimmen"})

    def test_nur_macos(self):
        import webseite
        with unittest.mock.patch.object(sys, "platform", "linux"), \
                unittest.mock.patch.object(webseite, "launchctl") as launchctl, \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual((webseite.einrichten(8095), webseite.entfernen()), (1, 1))
        launchctl.assert_not_called()

    def test_port_zahl(self):
        import webseite
        self.assertEqual(webseite.port_zahl("8096"), 8096)
        for wert in ("80", "08096", "70000", "acht", "-8096", ""):
            with self.subTest(wert=wert), self.assertRaises(argparse.ArgumentTypeError):
                webseite.port_zahl(wert)


class Launchd:
    """Attrappe für launchctl: merkt sich die Aufrufe und ob der Dienst geladen ist."""

    def __init__(self, geladen=False, bootstrap=0):
        self.geladen, self.bootstrap, self.aufrufe = geladen, bootstrap, []

    def __call__(self, befehl, *_):
        self.aufrufe.append(befehl)
        rc = 0
        if befehl == "print":
            rc = 0 if self.geladen else 113
        elif befehl == "bootout":
            self.geladen = False
        elif befehl == "bootstrap":
            rc = self.bootstrap
            self.geladen = rc == 0
        return subprocess.CompletedProcess([], rc, "", "5: Input/output error" if rc else "")


@unittest.skipUnless(ABHAENGIG, "numpy und soundfile fehlen (qwen.py braucht sie)")
@unittest.skipIf(WINDOWS, "die Webseite läuft unter macOS und Linux")
class Einrichten(unittest.TestCase):
    """--einrichten und --entfernen mit nachgebildetem launchctl und eigenem HOME."""

    def setUp(self):
        import webseite
        self.w = webseite
        tmp = tempfile.TemporaryDirectory(prefix="webseite")
        self.addCleanup(tmp.cleanup)
        self.meldungen = io.StringIO()
        for ersatz in (unittest.mock.patch.dict(os.environ, HOME=tmp.name),
                       unittest.mock.patch.object(sys, "platform", "darwin"),
                       unittest.mock.patch.object(webseite.shutil, "which",
                                                  return_value="/x/ffmpeg"),
                       unittest.mock.patch.object(webseite, "laufende_fassung",
                                                  return_value=webseite.FASSUNG),
                       contextlib.redirect_stderr(self.meldungen)):
            ersatz.__enter__()
            self.addCleanup(ersatz.__exit__, None, None, None)

    def mit(self, launchd, tat, *argumente, frei=True):
        with unittest.mock.patch.object(self.w, "launchctl", launchd), \
                unittest.mock.patch.object(self.w, "port_frei", return_value=frei):
            return tat(*argumente)

    def test_einrichten_und_entfernen(self):
        launchd = Launchd()
        self.assertEqual(self.mit(launchd, self.w.einrichten, 8123), 0)
        self.assertEqual(launchd.aufrufe[-2:], ["enable", "bootstrap"])
        inhalt = plistlib.loads(self.w.plist_pfad().read_bytes())
        self.assertEqual(inhalt["ProgramArguments"][-1], "8123")
        self.assertEqual(self.mit(launchd, self.w.entfernen), 0)
        self.assertEqual((launchd.geladen, self.w.plist_pfad().exists()), (False, False))

    def test_entfernen_ohne_einrichtung(self):
        launchd = Launchd()
        self.assertEqual(self.mit(launchd, self.w.entfernen), 0)
        self.assertEqual(launchd.aufrufe, ["print"])
        self.assertIn("nicht eingerichtet", self.meldungen.getvalue())

    def test_belegter_port_laesst_den_alten_dienst_laufen(self):
        self.mit(Launchd(), self.w.einrichten, 8123)
        vorher = self.w.plist_pfad().read_bytes()
        launchd = Launchd(geladen=True)
        self.assertEqual(self.mit(launchd, self.w.einrichten, 8124, frei=False), 1)
        self.assertTrue(launchd.geladen)
        self.assertEqual(self.w.plist_pfad().read_bytes(), vorher)
        self.assertIn("8124 ist belegt", self.meldungen.getvalue())

    def test_bootstrap_scheitert(self):
        self.assertEqual(self.mit(Launchd(bootstrap=5), self.w.einrichten, 8123), 1)
        self.assertIn("Input/output error", self.meldungen.getvalue())


class Start(MitServer):
    """bedienen(), soweit es vor dem Bedienen endet."""

    def bedienen(self, port, **ersetzt):
        meldungen = io.StringIO()
        with contextlib.ExitStack() as stapel:
            for name, wert in {"ablage": lambda: self.v.ordner, "protokoll_kuerzen": lambda: None,
                               **ersetzt}.items():
                stapel.enter_context(unittest.mock.patch.object(self.w, name, wert))
            oeffnen = stapel.enter_context(unittest.mock.patch.object(self.w.webbrowser, "open"))
            stapel.enter_context(contextlib.redirect_stderr(meldungen))
            rc = self.w.bedienen(port, True)
        return rc, meldungen.getvalue(), oeffnen.called

    def test_laeuft_schon(self):
        rc, meldung, offen = self.bedienen(self.port)
        self.assertEqual((rc, offen), (0, True))
        self.assertIn("läuft schon", meldung)

    def test_laeuft_in_aelterer_fassung(self):
        vorher = self.w.FASSUNG
        with unittest.mock.patch.object(self.w, "laufende_fassung", return_value="alt"):
            rc, meldung, offen = self.bedienen(self.port)
        self.assertEqual((rc, offen), (1, False))
        self.assertIn("--einrichten", meldung)
        self.assertEqual(self.w.laufende_fassung(self.port), vorher)

    def test_port_gehoert_einem_anderen_programm(self):
        with socket.create_server(("127.0.0.1", 0)) as fremd:
            port = fremd.getsockname()[1]
            self.assertFalse(self.w.port_frei(port))
            with unittest.mock.patch.object(self.w.http.client.HTTPConnection, "getresponse",
                                            side_effect=TimeoutError):
                rc, meldung, offen = self.bedienen(port)
        self.assertEqual((rc, offen), (1, False))
        self.assertIn(f"Port {port} ist belegt", meldung)

    def test_seite_fehlt(self):
        rc, meldung, _ = self.bedienen(self.port, SEITE=self.tmp / "gibtsnicht.html")
        self.assertEqual(rc, 1)
        self.assertIn("nicht lesbar", meldung)

    def test_protokoll_wird_gekuerzt(self):
        """Nur das eigene Protokoll und nur, wenn es zu groß ist."""
        datei = self.tmp / "webseite.log"
        eigenes = unittest.mock.patch.object(self.w, "protokoll_pfad", return_value=datei)
        for inhalt, pfad, erwartet in ((b"x" * 11, eigenes, 0), (b"x" * 9, eigenes, 9),
                                       (b"x" * 11, contextlib.nullcontext(), 11)):
            datei.write_bytes(inhalt)
            stderr = os.dup(2)
            with open(datei, "ab") as f, pfad, \
                    unittest.mock.patch.object(self.w, "PROTOKOLL_GRENZE", 10):
                os.dup2(f.fileno(), 2)
                try:
                    self.w.protokoll_kuerzen()
                finally:
                    os.dup2(stderr, 2)
                    os.close(stderr)
            self.assertEqual(datei.stat().st_size, erwartet)

    def test_ablage_gehoert_einem_anderen_server(self):
        self.assertTrue(self.v.sperren())
        self.addCleanup(self.v.sperrdatei.close)
        with socket.create_server(("127.0.0.1", 0)) as s:
            port = s.getsockname()[1]
        rc, meldung, offen = self.bedienen(port)
        self.assertEqual((rc, offen), (1, False))
        self.assertIn("gehören schon einer laufenden Webseite", meldung)


@unittest.skipIf(WINDOWS, "webseite.sh läuft unter macOS und Linux")
class Aufruf(unittest.TestCase):
    def rufen(self, *argumente):
        return subprocess.run(["/bin/bash", str(REPO / "webseite.sh"), *argumente],
                              capture_output=True, text=True, timeout=30)

    def test_falscher_aufruf(self):
        for argumente in (["--gibtsnicht"], ["text.txt"], ["--port"], ["--port", "80"],
                          ["--port", "70000"], ["--port", "acht"], ["--einrichten", "--entfernen"],
                          ["--entfernen", "--port", "8096"]):
            with self.subTest(argumente=argumente):
                ergebnis = self.rufen(*argumente)
                self.assertEqual((ergebnis.returncode, ergebnis.stdout), (2, ""))
                self.assertIn("FEHLER", ergebnis.stderr)

    def test_hilfe(self):
        ergebnis = self.rufen("-h")
        self.assertEqual(ergebnis.returncode, 0)
        self.assertIn("--einrichten", ergebnis.stdout)


if __name__ == "__main__":
    unittest.main()
