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

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from beispiel_pdf import erzeuge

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


if __name__ == "__main__":
    unittest.main()
