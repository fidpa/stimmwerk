"""
test_hoerfassung.py - Hoerfassung und Pruefung gegen erwartete Ausgaben

Erzeugt das Test-PDF (beispiel_pdf.py), schickt es wie vorlesen.sh durch
hoerfassung.py, danach durch pruefen.py, und vergleicht beide Ausgaben Zeichen
fuer Zeichen mit tests/erwartet/. Die Vertonung bleibt aussen vor: Sie braucht
MLX und rund 3 GB Modelle, die Hoerfassung nur PyMuPDF.

Usage:
    .venv/bin/python -m unittest discover -s tests -v
    ERWARTUNG_NEU=1 .venv/bin/python -m unittest discover -s tests

ERWARTUNG_NEU=1 schreibt die erwarteten Ausgaben neu, nach einer gewollten
Aenderung an der Hoerfassung. Danach den Unterschied mit git diff lesen: Jede
geaenderte Zeile muss genau diese Aenderung sein, sonst ist es ein Fehler.
"""

import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import ClassVar

from beispiel_pdf import erzeuge, erzeuge_seiten, gitter, scan

REPO = Path(__file__).resolve().parent.parent
ERWARTET = REPO / "tests" / "erwartet"
NEU = os.environ.get("ERWARTUNG_NEU") == "1"


def _werkzeug(name: str, *args: str) -> str:
    lauf = subprocess.run([sys.executable, str(REPO / "werkzeuge" / name), *args],
                          capture_output=True, text=True, check=False)
    if lauf.returncode != 0:
        raise AssertionError(f"{name} endete mit {lauf.returncode}:\n{lauf.stderr}")
    return lauf.stdout


class Hoerfassung(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls._tmp.name)
        pdf = tmp / "beispiel.pdf"
        erzeuge(pdf)
        cls.hoerfassung_pfad = tmp / "beispiel_hoerfassung.txt"
        _werkzeug("hoerfassung.py", str(pdf), "-o", str(cls.hoerfassung_pfad))

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def _vergleiche(self, ist: str, datei: str) -> None:
        pfad = ERWARTET / datei
        if NEU:
            pfad.write_text(ist, encoding="utf-8")
            return
        self.assertEqual(pfad.read_text(encoding="utf-8"), ist)

    def test_hoerfassung(self) -> None:
        self._vergleiche(self.hoerfassung_pfad.read_text(encoding="utf-8"), "hoerfassung.txt")

    def test_pruefen(self) -> None:
        self._vergleiche(_werkzeug("pruefen.py", str(self.hoerfassung_pfad)), "pruefen.txt")


def _absatz(marke: str) -> str:
    return (f"<p>{marke} beginnt dieser Absatz. Er ist lang genug, damit die Seite als Seite mit "
            "Text gilt, und er endet mit einem Punkt.</p>")


class NichtsGehtVerloren(unittest.TestCase):
    """Text, den die Hörfassung einmal ohne Meldung wegließ, je Fall mit eigenem PDF."""

    def _lauf(self, seiten: list, **umgebung: str) -> tuple[str, str]:
        """Hörfassung und Meldungen zu einem PDF aus diesen Seiten."""
        with tempfile.TemporaryDirectory() as tmp:
            pdf, ziel = Path(tmp) / "fall.pdf", Path(tmp) / "fall.txt"
            erzeuge_seiten(pdf, seiten)
            lauf = subprocess.run(
                [sys.executable, str(REPO / "werkzeuge" / "hoerfassung.py"), str(pdf),
                 "-o", str(ziel)],
                capture_output=True, encoding="utf-8", check=False,
                env={**os.environ, "PYTHONUTF8": "1", **umgebung})
            self.assertEqual(lauf.returncode, 0, lauf.stderr)
            return ziel.read_text(encoding="utf-8"), lauf.stderr

    def _enthaelt(self, text: str, *stellen: str) -> None:
        for stelle in stellen:
            with self.subTest(stelle=stelle):
                self.assertEqual(text.count(stelle), 1, text)

    def test_glossar_im_inhaltsverzeichnis(self) -> None:
        for punkte in (" ............ ", " "):
            with self.subTest(punkte=punkte):
                text, meldung = self._lauf([
                    "<h1>Handbuch für den Betrieb</h1>" + _absatz("Vorab"),
                    "<h1>Inhalt</h1>" + "".join(
                        f"<p>{titel}{punkte}{seite}</p>"
                        for titel, seite in (("Einleitung", 3), ("Betrieb", 4), ("Glossar", 5))),
                    "<h1>Einleitung</h1>" + _absatz("Eingangs"),
                    "<h1>Betrieb</h1>" + _absatz("Anschließend"),
                    "<h1>Glossar</h1><p>Akte: eine Sammlung von Papieren.</p>"])
                self._enthaelt(text, "Eingangs beginnt", "Anschließend beginnt")
                self.assertNotIn("Sammlung von Papieren", text)
                self.assertRegex(meldung,
                                 r"Ausgelassen ab „Glossar“ \(PDF-Seite 5\): \d+ Wörter")

    def test_satz_mit_glossar_am_anfang(self) -> None:
        text, meldung = self._lauf([
            "<h1>Leitfaden</h1>",
            "<h1>1 Einleitung</h1>" + _absatz("Eingangs")
            + "<p>Glossare helfen beim Lesen.</p>",
            "<h1>2 Betrieb</h1>" + _absatz("Anschließend")])
        self._enthaelt(text, "Glossare helfen beim Lesen.", "Kapitel 2: Betrieb.",
                       "Anschließend beginnt")
        self.assertNotIn("Ausgelassen ab", meldung)

    def test_verzeichnis_vor_dem_text_ohne_kapitelnummern(self) -> None:
        text, _ = self._lauf([
            "<h1>Handbuch</h1>",
            "<h1>Abkürzungsverzeichnis</h1><p>BGB: Bürgerliches Gesetzbuch</p>",
            "<h1>Einleitung</h1>" + _absatz("Eingangs") * 3,
            "<h1>Betrieb</h1>" + _absatz("Anschließend")])
        self._enthaelt(text, "Anschließend beginnt")

    def test_fussnote_ist_kein_erstes_kapitel(self) -> None:
        def fussnoten(*zeilen: str):
            def zeichnen(seite) -> None:  # ohne Strich, damit die Fußnoten im Text bleiben
                for k, zeile in enumerate(zeilen):
                    seite.insert_text((70, 735 + 30 * k), zeile, fontsize=9)
            return zeichnen
        # Ohne Punkt am Ende sieht eine Fußnote aus wie eine Überschrift
        for name, auf_drei, auf_vier in (
                ("je Seite eine", ["1 Vgl. Müller, Der Hafen."], ["2 Vgl. Schulze, Der Kai."]),
                ("ohne Punkt", ["1 Müller, Der Hafen, Seite 14 f", "2 Schulze, Der Kai"], [])):
            with self.subTest(name=name):
                text, meldung = self._lauf([
                    "<h1>Die Geschichte des Hafens</h1>", _absatz("Eingangs"),
                    [_absatz("Mittendrin"), fussnoten(*auf_drei)],
                    [_absatz("Schließlich"), fussnoten(*auf_vier)]])
                self._enthaelt(text, "Eingangs beginnt", "Mittendrin beginnt",
                               "Schließlich beginnt")
                self.assertNotIn("Ausgelassen", meldung)

    def test_satz_mit_eins_am_anfang(self) -> None:
        text, _ = self._lauf([
            "<h1>Die Halle</h1>", _absatz("Eingangs"),
            "<p>1 Million Euro kostete die Halle, die Stadt zahlte die Hälfte.</p>"])
        self._enthaelt(text, "Eingangs beginnt", "1 Million Euro")

    def test_beginn_beim_ersten_kapitel_bleibt_und_wird_gemeldet(self) -> None:
        for zweite in ("<h2>1.1 Anlass</h2>", "<h1>2 Wie geht es weiter?</h1>"):
            with self.subTest(zweite=zweite):
                text, meldung = self._lauf([
                    "<h1>Leitfaden</h1>", "<h1>Vorwort</h1><p>Dank gilt allen Helfern.</p>",
                    "<h1>1 Was ist ein Archiv?</h1>" + _absatz("Eingangs"),
                    zweite + _absatz("Anschließend")])
                self.assertNotIn("Helfern", text)
                self._enthaelt(text, "1 Was ist ein Archiv?", "Anschließend beginnt")
                self.assertRegex(meldung, r"Ausgelassen vor „1 Was ist ein Archiv\?“ "
                                          r"\(PDF-Seite 3\): 6 Wörter")

    def test_text_neben_einer_tabelle(self) -> None:
        def tabelle(seite) -> None:
            gitter(seite, [70, 170, 270], [300, 330, 360, 390])
            for k, zeile in enumerate([("Ort", "Menge"), ("Kiel", "12"), ("Emden", "30")]):
                for x, wort in zip((75, 175), zeile, strict=True):
                    seite.insert_text((x, 320 + 30 * k), wort, fontsize=10)
            seite.insert_text((300, 320), "Daneben steht ein Hinweis.", fontsize=10)
            seite.insert_text((300, 440), "Darunter geht es weiter.", fontsize=10)
        text, _ = self._lauf([[_absatz("Eingangs"), tabelle]])
        self._enthaelt(text, "Eingangs beginnt", "Ort: Emden. Menge: 30.",
                       "Daneben steht ein Hinweis.", "Darunter geht es weiter.")

    def test_hinweiskasten_aus_einer_zeile(self) -> None:
        def kasten(seite) -> None:
            gitter(seite, [70, 170, 420], [300, 330, 360], verbunden=True)
            seite.insert_text((75, 320), "Wichtig", fontsize=10)
            seite.insert_text((175, 320), "Der Notausgang bleibt frei.", fontsize=10)
            seite.insert_text((175, 350), "Das gilt auch nachts.", fontsize=10)
        text, _ = self._lauf([[_absatz("Eingangs"), kasten]])
        self._enthaelt(text, "Wichtig. Der Notausgang bleibt frei. Das gilt auch nachts.")

    def test_zahlen_aus_einem_diagramm_entfallen(self) -> None:
        def balken(seite) -> None:
            gitter(seite, [70, 170, 420], [300, 330, 360], verbunden=True)
            seite.insert_text((75, 320), "3,7 %", fontsize=10)
            seite.insert_text((175, 320), "22,1 %", fontsize=10)
            seite.insert_text((175, 350), "34,6 %", fontsize=10)
        text, _ = self._lauf([[_absatz("Eingangs"), balken]])
        self.assertNotIn("34,6", text)

    def test_ueberschrift_vor_einem_satz_ueber_eine_abbildung(self) -> None:
        text, _ = self._lauf([
            _absatz("Eingangs") + "<h2>Ergebnisse der Befragung</h2>"
            "<p>Abbildung 3 zeigt, dass die Zufriedenheit stieg.</p>"
            "<h2>Input Layer</h2><p>Abbildung 4: Aufbau des Netzes</p>"
            + _absatz("Danach") + "<h2>Hidden Layer</h2><p>Abbildung 5 Ablauf im Netz</p>"])
        self._enthaelt(text, "Ergebnisse der Befragung. Abbildung 3 zeigt",
                       "Abbildung 4: Aufbau", "Abbildung 5 Ablauf")
        self.assertNotIn("Layer", text)

    def _seiten_mit_rand(self, anzahl: int, rand, tiefe=lambda k: 752) -> str:
        """Seiten mit einer Schlusszeile auf Höhe tiefe(k); rand(k) nennt weitere (x, y, Text)."""
        def seite(k: int):
            def zeichnen(blatt) -> None:
                blatt.insert_text((70, tiefe(k)), f"Schlusszeile {k} gehört zum Text.", fontsize=11)
                for x, y, text in rand(k):
                    blatt.insert_text((x, y), text, fontsize=9)
            return [_absatz(f"Seite{k}"), zeichnen]
        return self._lauf([seite(k) for k in range(1, anzahl + 1)])[0]

    def test_letzte_zeile_vor_fussnoten(self) -> None:
        # Je Seite die nächste Nummer: Sie zählt mit wie eine Seitenzahl, steht aber vor Text.
        # Auf Seiten ohne Fußnote reicht der Haupttext tiefer als sonst ihre Nummer
        text = self._seiten_mit_rand(5, lambda k: [
            (500, 50, f"Seite {k}"),
            *([(70, 756, str(k + 3)), (95, 756, "Müller, Der Hafen.")] if k < 4 else [])],
            tiefe=lambda k: 730 if k < 4 else 775)
        self._enthaelt(text, *(f"Schlusszeile {k} gehört" for k in range(1, 6)))
        self.assertNotIn("Seite 4", text)

    def test_letzte_zeile_vor_zahlen_einer_tabelle(self) -> None:
        werte = [40, 7, 95, 23, 61, 12, 88, 5, 34, 70, 19, 52]
        text = self._seiten_mit_rand(12, lambda k: [(500, 756, str(werte[k - 1]))],
                                     tiefe=lambda k: 775)
        self._enthaelt(text, *(f"Schlusszeile {k} gehört" for k in range(1, 13)))

    def _mit_strich(self, zeichnen) -> tuple[str, str]:
        """Zwei Seiten Haupttext in 11 Punkt, auf die zweite zeichnet der Testfall."""
        return self._lauf([_absatz("Eingangs"), [_absatz("Mittendrin"), zeichnen]])

    def test_fussnoten_unter_gezeichnetem_strich_entfallen(self) -> None:
        def fussnoten(seite, y: int = 690) -> None:
            seite.insert_text((70, y + 15), "3", fontsize=5)
            seite.insert_text((90, y + 17), "Vgl. Müller, Der Hafen, S. 14.", fontsize=8)
            seite.insert_text((90, y + 29), "Dort auch zur Kaimauer.", fontsize=8)

        def linie(seite) -> None:
            seite.draw_line((70, 690), (180, 690))
            fussnoten(seite)

        def flaches_rechteck(seite) -> None:
            seite.draw_rect((70, 690, 180, 690.7), fill=(0, 0, 0), width=0)
            fussnoten(seite)
        for strich in (linie, flaches_rechteck):
            with self.subTest(strich=strich.__name__):
                text, meldung = self._mit_strich(strich)
                self._enthaelt(text, "Eingangs beginnt", "Mittendrin beginnt")
                self.assertNotIn("Müller", text)
                self.assertNotIn("Kaimauer", text)
                self.assertIn("Ausgelassen als Fußnoten: 11 Wörter auf 1 Seite\n", meldung)

    def test_andere_striche_beenden_die_seite_nicht(self) -> None:
        def zeile(seite, x: int, y: int, text: str, groesse: int = 8) -> None:
            seite.insert_text((x, y), text, fontsize=groesse)

        def haupttext_darunter(seite) -> None:
            seite.draw_line((70, 600), (180, 600))
            zeile(seite, 70, 617, "3 Kisten standen am Kai.")
            zeile(seite, 70, 650, "Bleibt im Text.", 11)

        def zweite_spalte(seite) -> None:
            seite.draw_line((70, 600), (180, 600))
            zeile(seite, 70, 617, "3 Vgl. Müller.")
            zeile(seite, 320, 640, "Bleibt im Text.", 11)

        def keine_nummer(seite) -> None:
            seite.draw_line((70, 600), (180, 600))
            zeile(seite, 70, 617, "Bleibt im Text.")

        def nummer_eingerueckt(seite) -> None:
            seite.draw_line((70, 600), (180, 600))
            zeile(seite, 90, 617, "3 Kisten. Bleibt im Text.")

        def langer_strich(seite) -> None:
            seite.draw_line((70, 600), (525, 600))
            zeile(seite, 70, 617, "3 Kisten. Bleibt im Text.")

        def tabellenlinie(seite) -> None:
            for x in (70, 180):
                seite.draw_line((x, 600), (x + 110, 600))
            zeile(seite, 70, 617, "3 Kisten. Bleibt im Text.")

        def tabelle_darunter(seite) -> None:
            seite.draw_line((70, 600), (180, 600))
            zeile(seite, 70, 617, "3 Kisten standen am Kai.")
            gitter(seite, [70, 170, 300], [640, 660, 680])
            for x, y, wort in ((75, 654, "Ort"), (175, 654, "Lage"), (75, 674, "Kai"),
                               (175, 674, "Bleibt im Text.")):
                zeile(seite, x, y, wort)
        for fall in (haupttext_darunter, zweite_spalte, keine_nummer, nummer_eingerueckt,
                     langer_strich, tabellenlinie, tabelle_darunter):
            with self.subTest(fall=fall.__name__):
                text, meldung = self._mit_strich(fall)
                self._enthaelt(text, "Mittendrin beginnt", "Bleibt im Text.")
                self.assertNotIn("Ausgelassen", meldung)

    def test_wert_einer_seitenzahl(self) -> None:
        sys.path.insert(0, str(REPO / "werkzeuge"))
        import pdf_zu_text
        for text, wert in (("12", 12), ("iv", 4), ("XIV", 14), ("xl", 40), ("viii", 8)):
            with self.subTest(text=text):
                self.assertEqual(pdf_zu_text._number_value(text), wert)

    def test_seitenzahl_unten_entfaellt_mit_ihrer_fusszeile(self) -> None:
        faelle = {
            "arabisch": lambda k: [(290, 800, str(k + 6))],
            "erst römisch": lambda k: [(290, 800, ["iv", "v", "vi"][k - 1] if k < 4
                                        else str(k - 3))],
            "zwei Buchseiten je Seite": lambda k: [(150, 800, str(2 * k)),
                                                   (440, 800, str(2 * k + 1))]}
        for name, zahlen in faelle.items():
            with self.subTest(name=name):
                text = self._seiten_mit_rand(
                    12, lambda k, zahlen=zahlen: [*zahlen(k), (70, 815, f"Fußzeile {k}")])
                self._enthaelt(text, "Schlusszeile 5 gehört")
                self.assertNotIn("Fußzeile", text)
                self.assertNotRegex(text, r"Text\. \d")

    @unittest.skipIf(os.name == "nt", "die Attrappe für tesseract ist ein Shell-Skript")
    def test_gescheiterte_texterkennung_wird_gemeldet(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            attrappe = Path(tmp) / "tesseract"
            attrappe.write_text("#!/bin/sh\necho \"Failed loading language 'deu'\" >&2\nexit 1\n",
                                encoding="utf-8")
            attrappe.chmod(0o755)
            text, meldung = self._lauf(
                [_absatz("Eingangs")] + [lambda s: scan(s, _absatz("Gescannt"))] * 2,
                PATH=f"{tmp}{os.pathsep}{os.environ['PATH']}")
        self._enthaelt(text, "Eingangs beginnt")
        self.assertIn("ohne Text bleiben die PDF-Seiten 2, 3.", meldung)
        self.assertIn("tesseract-lang", meldung)
        self.assertEqual(meldung.count("Failed loading language 'deu'"), 1, meldung)


@unittest.skipUnless(os.name == "posix", "braucht resource und /dev/stdout")
class GanzOderGarNicht(unittest.TestCase):
    """vorlesen.sh nutzt eine vorhandene Hörfassung weiter, deshalb darf keine halbe entstehen."""

    def _lauf(self, *args: str, hoechstens: int | None = None) -> subprocess.CompletedProcess:
        def grenze() -> None:  # wie ein voller Datenträger: Schreiben scheitert mitten in der Datei
            import resource
            import signal
            signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
            resource.setrlimit(resource.RLIMIT_FSIZE, (hoechstens, hoechstens))
        return subprocess.run([sys.executable, "-B", str(REPO / "werkzeuge" / "hoerfassung.py"),
                               *args], capture_output=True, encoding="utf-8", check=False,
                              timeout=30, preexec_fn=grenze if hoechstens else None)

    def test_abbruch_beim_schreiben(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            quelle, ziel = Path(tmp) / "buch.txt", Path(tmp) / "buch_hoerfassung.txt"
            quelle.write_text("Der Satz füllt Platz. " * 4000, encoding="utf-8")
            for vorher in (None, "von Hand korrigiert"):
                with self.subTest(vorher=vorher):
                    if vorher:
                        ziel.write_text(vorher, encoding="utf-8")
                    lauf = self._lauf(str(quelle), hoechstens=40960)
                    self.assertEqual(lauf.returncode, 1, lauf.stderr)
                    self.assertIn("Fehler (buch.txt)", lauf.stderr)
                    self.assertEqual(ziel.read_text(encoding="utf-8") if ziel.exists() else None,
                                     vorher)
                    self.assertEqual(len(list(Path(tmp).iterdir())), 2 if vorher else 1)
            self.assertEqual(self._lauf(str(quelle)).returncode, 0)
            self.assertTrue(ziel.read_text(encoding="utf-8").endswith("Platz.\n"))

    def test_ausgabe_nach_stdout(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            quelle = Path(tmp) / "buch.txt"
            quelle.write_text("Ein Satz.", encoding="utf-8")
            lauf = self._lauf(str(quelle), "-o", "/dev/stdout")
            self.assertEqual((lauf.returncode, lauf.stdout), (0, "Ein Satz.\n"), lauf.stderr)


class QwenSchreibweisen(unittest.TestCase):
    """Ersatzschreibungen nur für Qwen, nach Hörproben vom 13.12.2026."""

    @classmethod
    def setUpClass(cls) -> None:
        sys.path.insert(0, str(REPO / "werkzeuge"))
        import hoerfassung
        cls.hoerfassung = hoerfassung
        cls._engine = hoerfassung._ENGINE
        hoerfassung._ENGINE = "qwen"

    @classmethod
    def tearDownClass(cls) -> None:
        cls.hoerfassung._ENGINE = cls._engine

    def _sprich(self, text: str) -> str:
        return self.hoerfassung.speakable(text)

    def test_ki_allein(self) -> None:
        self.assertIn("nutzt Ka-I wahrscheinlich",
                      self._sprich("Er nutzt KI wahrscheinlich trotzdem."))
        self.assertIn("Hochrisiko-Ka-I?", self._sprich("Ist das Hochrisiko-KI?"))
        self.assertIn("Ka-I- und", self._sprich("Die KI- und Datenstrategie steht."))

    def test_ki_vor_bindestrich_bleibt(self) -> None:
        self.assertIn("K-I-Verordnung", self._sprich("Die KI-Verordnung gilt."))
        self.assertIn("E-U-K-I-Verordnung", self._sprich("Die EU-KI-Verordnung gilt."))

    def test_mail_und_web_im_kompositum(self) -> None:
        self.assertIn("Mail-Entwurf", self._sprich("Der Mailentwurf ist fertig."))
        self.assertIn("Web-Suche", self._sprich("Die Websuche ist aus."))
        self.assertIn("E-Mail-Adresse", self._sprich("Die E-Mailadresse fehlt."))
        self.assertIn("Mail-Server", self._sprich("Der Mailserver antwortet."))
        self.assertIn("Web-Seite", self._sprich("Die Webseite lädt."))

    def test_deutsche_woerter_bleiben(self) -> None:
        for wort in ("Webinar", "Weber", "Webstuhl", "Mailand", "Rundmail", "E-Mail", "Mail",
                     "E-Mails", "Mails", "Mailing", "Mailinglisten", "Mailen", "Weben", "Webs",
                     "Weberei", "Webereien"):
            with self.subTest(wort=wort):
                self.assertIn(wort, self._sprich(f"Das Wort {wort} bleibt."))


class MarkierterText(unittest.TestCase):
    """markierten_text_aufbereiten für sprechen.sh --markiert: Umbrüche aus PDF und Mail lösen, ohne
    Absätze und Listen zusammenzuziehen. Die Erwartung ist von Hand geschrieben."""

    PDF = ("Die Stimme liest den mar-\nkierten Text vor. Das ist ein Absatz, der über mehrere "
           "Zei-\nlen geht und am Ende kurz ist.\nEin neuer Absatz beginnt hier und ist "
           "ebenfalls lang genug für\nzwei Zeilen.")
    LANG = ("Ein Browser liefert jeden Absatz als eine einzige Zeile, und die ist dann oft "
            "deutlich länger als alles, was ein Umbruch ergäbe.")
    FAELLE: ClassVar[dict] = {
        "PDF mit Trennstrichen": (PDF, [
            "Die Stimme liest den markierten Text vor. Das ist ein Absatz, der über mehrere Zeilen "
            "geht und am Ende kurz ist.",
            "Ein neuer Absatz beginnt hier und ist ebenfalls lang genug für zwei Zeilen."]),
        "Ergänzungsstrich und Kopplung": (
            "Das betrifft Wirtschaftsgüter sowie alle übrigen Steuer-, Rechts-\n"
            "und Wirtschaftsfragen, die jemand im Rahmen eines neuen KI-\nChatbots stellt.",
            ["Das betrifft Wirtschaftsgüter sowie alle übrigen Steuer-, Rechts- und "
             "Wirtschaftsfragen, die jemand im Rahmen eines neuen KI-Chatbots stellt."]),
        "Mail mit Aufzählung": (
            "Hallo Herr Beispiel,\n\nanbei die Unterlagen für das Treffen am Montag um neun Uhr, "
            "bitte\nbringen Sie außerdem mit:\n- den Vertrag in der unterschriebenen Fassung samt "
            "allen Anlagen und\n  Nachträgen\n- Ihren Ausweis\n\nViele Grüße\nErika",
            ["Hallo Herr Beispiel,",
             "anbei die Unterlagen für das Treffen am Montag um neun Uhr, bitte bringen Sie "
             "außerdem mit:",
             "den Vertrag in der unterschriebenen Fassung samt allen Anlagen und Nachträgen",
             "Ihren Ausweis", "Viele Grüße", "Erika"]),
        "Liste ohne Zeichen": ("Äpfel\nBirnen\nKirschen und Pflaumen",
                               ["Äpfel", "Birnen", "Kirschen und Pflaumen"]),
        "Liste mit Nummern": (
            "1. Der erste Punkt füllt eine ganze Zeile und geht dann noch weiter bis\nin die "
            "zweite.\n2. Der zweite Punkt füllt ebenfalls eine ganze Zeile, ohne ein Ende\n"
            "3. Dritter",
            ["1. Der erste Punkt füllt eine ganze Zeile und geht dann noch weiter bis in die "
             "zweite.", "2. Der zweite Punkt füllt ebenfalls eine ganze Zeile, ohne ein Ende",
             "3. Dritter"]),
        "Datum am Zeilenanfang": (
            "Die nächste Sitzung des Ausschusses findet voraussichtlich erst am\n3. Januar statt.",
            ["Die nächste Sitzung des Ausschusses findet voraussichtlich erst am 3. Januar "
             "statt."]),
        "überlange Adresse im Absatz": (
            "Mehr dazu steht auf der Seite des Herstellers, die wir hier verlinken:\n"
            "https://www.example.org/ein/langer/pfad/mit/vielen/teilen/und/noch/mehr/teilen/und/"
            "einer/abfrage?eins=1&zwei=2&drei=1234567890\nDort finden sich auch die Preise "
            "(https://example.org/preise).",
            ["Mehr dazu steht auf der Seite des Herstellers, die wir hier verlinken: Dort finden "
             "sich auch die Preise."]),
        "umbrochene Adresse": (
            "Die Quelle steht unter https://www.example.org/publikationen/2026/\n"
            "bericht_final.pdf?seite=3 und wurde am Montag geprüft.",
            ["Die Quelle steht unter und wurde am Montag geprüft."]),
        "Preis, Datum und Schrägstrich nach der Adresse": (
            "Die Tickets für den ganzen Abend gibt es unter https://example.org/tickets/\n"
            "12.50 Euro kosten sie, alles Weitere steht auf https://example.org/abend/\n"
            "und/oder im Aushang neben der Tür, die Karten gelten bis https://example.org/\n"
            "31.12.2026 und danach nicht mehr.",
            ["Die Tickets für den ganzen Abend gibt es unter 12.50 Euro kosten sie, alles Weitere "
             "steht auf und/oder im Aushang neben der Tür, die Karten gelten bis 31.12.2026 und "
             "danach nicht mehr."]),
        "Ordnungszahl und Gedankenstrich am Zeilenanfang": (
            "Die Lage der Arbeiter in den Städten änderte sich grundlegend im Laufe des\n"
            "19. Jahrhunderts, und sie änderte sich noch einmal, als an diesem Abend\n"
            "– wie immer, wenn es regnete – niemand kam.",
            ["Die Lage der Arbeiter in den Städten änderte sich grundlegend im Laufe des 19. "
             "Jahrhunderts, und sie änderte sich noch einmal, als an diesem Abend – wie immer, "
             "wenn es regnete – niemand kam."]),
        "Adresse vor dem Gruß": ("Siehe https://example.org/\nGruß aus Bonn",
                                 ["Siehe", "Gruß aus Bonn"]),
        "nur eine Adresse": ("https://www.example.org/a\n", ["https://www.example.org/a"]),
        "ein Absatz je Zeile": (f"{LANG}\n{LANG}", [LANG, LANG]),
        "weiches Trennzeichen und Bild": ("Donau\u00addampf\u00ad\nschiff \ufffc fährt",
                                          ["Donaudampfschiff fährt"]),
        "Zeichen allein auf der Zeile": ("Zwei Dinge:\n•\nErstens\n•\nZweitens",
                                         ["Zwei Dinge:", "Erstens", "Zweitens"]),
        "Zeilenenden von Windows": ("Hallo\r\n\r\nWelt", ["Hallo", "Welt"]),
        "leer": (" \n\ufffc\n", []),
    }

    def setUp(self) -> None:
        sys.path.insert(0, str(REPO / "werkzeuge"))
        import pdf_zu_text
        self.aufbereiten = pdf_zu_text.markierten_text_aufbereiten

    def test_faelle(self) -> None:
        for name, (text, erwartet) in self.FAELLE.items():
            with self.subTest(name=name):
                self.assertEqual([a for a in self.aufbereiten(text).split("\n\n") if a], erwartet)

    def test_grenzen_der_zeilenlaenge(self) -> None:
        # Wörter zu neun Buchstaben: 39 und 121 Zeichen sind kein Umbruch, 40 und 120 schon; ab
        # 70 % der üblichen Länge geht der Absatz weiter
        def zeile(n: int) -> str:
            return ("abcdefghi " * 13)[:n - 1].replace(" ", "x") + "z"
        for laenge, umbrochen in ((39, False), (40, True), (120, True), (121, False)):
            with self.subTest(laenge=laenge):
                text = self.aufbereiten("\n".join([zeile(laenge)] * 3))
                self.assertEqual(text.count("\n\n"), 0 if umbrochen else 2)
        for laenge, weiter in ((69, False), (70, True)):
            with self.subTest(laenge=laenge):
                text = self.aufbereiten("\n".join([zeile(100), zeile(laenge), "Ende"]))
                self.assertEqual(text.count("\n\n"), 0 if weiter else 1)

    def test_gedicht_und_schmale_spalte_verlieren_kein_wort(self) -> None:
        # Bekannte Grenze: Gedichtzeilen können zusammenrutschen, es fehlt dann die Pause
        for text in ("Der Abend senkt sich still und leise nieder,\nund über Feld und Wiese "
                     "liegt ein Duft,\nes klingen aus der Ferne alte Lieder\nund ziehen langsam "
                     "durch die milde Luft.",
                     "Der Rat der Stadt hat am\nDienstag über den Haus-\nhalt beraten."):
            with self.subTest(text=text[:20]):
                self.assertEqual("".join(self.aufbereiten(text).split()),
                                 "".join(text.replace("Haus-\n", "Haus").split()))

    @unittest.skipUnless(importlib.util.find_spec("soundfile"), "numpy und soundfile fehlen")
    def test_ergibt_die_stuecke_die_der_dienst_spricht(self) -> None:
        import sprechdienst
        for name in ("PDF mit Trennstrichen", "Mail mit Aufzählung", "ein Absatz je Zeile"):
            text, erwartet = self.FAELLE[name]
            with self.subTest(name=name):
                stuecke = sprechdienst.stuecke(self.aufbereiten(text))
                self.assertEqual(sum(ende for _, ende in stuecke), len(erwartet))
                self.assertEqual(" ".join(s for s, _ in stuecke), " ".join(erwartet))


if __name__ == "__main__":
    unittest.main()
