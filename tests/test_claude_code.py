"""
test_claude_code.py - Hook-Skript für Claude Code: Sprechmarke finden, Aufruf von sprechen.sh

Der Sprechdienst wird nicht gestartet. STIMMWERK_DIR zeigt auf ein Verzeichnis mit
einem falschen sprechen.sh, das seine Argumente und stdin mitschreibt. Nur Standardbibliothek,
läuft deshalb auch in der CI ohne MLX.

Usage:
    .venv/bin/python -m unittest tests.test_claude_code -v
"""

import ast
import datetime
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import symtable
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

SKRIPT = Path(__file__).resolve().parent.parent / "integrationen" / "claude-code" / "claude_sprechen.py"
sys.path.insert(0, str(SKRIPT.parent))
# Kein Vorstart aus Prompt- und SessionStart-Hook: Ohne STIMMWERK_DIR startete er den echten
# Dienst samt Modell, mit dem HOME des Tests (am 29.11.2026 liefen so zwei Dienste je
# 20 Minuten weiter). Die Klasse Vorstart schaltet ihn für sich wieder ein
os.environ["SPRECHEN_VORSTART"] = "0"

from claude_sprechen import (  # noqa: E402
    FRAGE_GANZ_MAX,
    ansage,
    geheimnis_verdacht,
    gesprochener_text,
    hoerbar,
)

# So steht der Kontext des SessionStart-Hooks im Transkript einer Sitzung
START = {"type": "attachment", "attachment": {"type": "hook_additional_context", "content": [
    "Der Gesprächsmodus ist in dieser Sitzung von Anfang an eingeschaltet (SessionStart-Hook "
    "von Stimmwerk) …"]}}
# tool_input einer Rückfrage, wie PreToolUse und PermissionRequest es für AskUserQuestion liefern
FARBE = {"questions": [{"question": "Welche Farbe?", "header": "Farbe", "multiSelect": False,
                        "options": [{"label": "Rot (Empfohlen)", "description": "warm"},
                                    {"label": "Blau", "description": "kalt"}]}]}


def _zeit(versatz: float = 0.0) -> str:
    """Zeitstempel wie in einem Transkript, versatz in Sekunden gegen jetzt."""
    zeit = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=versatz)
    return zeit.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _aufruf(kennung: str, werkzeug: str, werte: dict, versatz: float = 0.0) -> dict:
    """Werkzeugaufruf, wie er im Transkript steht."""
    return {"type": "assistant", "timestamp": _zeit(versatz),
            "message": {"role": "assistant", "content": [
                {"type": "tool_use", "id": kennung, "name": werkzeug, "input": werte}]}}


def _antwort(kennung: str, versatz: float = 0.0) -> dict:
    """Ergebnis eines Werkzeugaufrufs, wie es im Transkript steht."""
    return {"type": "user", "timestamp": _zeit(versatz), "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": kennung, "content": "ok"}]}}


def _ps_geht() -> bool:
    """Ob _gehoert_uns eine Befehlszeile lesen kann. Ohne beides gibt es True zurück, und der
    Test zur fremden PID schlüge fehl, ohne dass der Code falsch wäre."""
    if Path("/proc/self/cmdline").exists():
        return True
    try:
        return subprocess.run(["ps", "-p", str(os.getpid()), "-o", "command="],
                              capture_output=True, timeout=5).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


PS_GEHT = _ps_geht()

# Welche Sprechmarke zählt: Name, Antwort, gesprochener Text, erkannt (marke_finden nicht None).
# Nur eine erkannte Marke darf die Anzeige umformen (marke_als_zitat, ZITAT_FAELLE)
ZAUN3 = "```"
MARKEN_FAELLE = (
    ("einfach", "Text\n\n<!-- sprechen: Fertig. -->", "Fertig.", True),
    ("mehrzeilig", "Tabelle\n\n<!-- sprechen:\n  Erster Satz.\n  Zweiter Satz.\n-->",
     "Erster Satz. Zweiter Satz.", True),
    ("voicemill", "Text\n<!-- speak: Die Tests sind grün. -->", "Die Tests sind grün.", True),
    ("crlf", "Text\r\n" + ZAUN3 + "\r\n<!-- sprechen: Beispiel. -->\r\n" + ZAUN3
     + "\r\n<!-- sprechen: Echt. -->\r\n", "Echt.", True),
    ("eingerueckt", "- Punkt\n\n  <!-- sprechen: In der Liste. -->\n\nNoch Text.",
     "In der Liste.", True),
    ("inline", "Fertig. <!-- sprechen: Fertig. -->", "Fertig.", True),
    ("mention", "Die Marke `<!-- sprechen: … -->` steht am Ende.", "", False),
    ("mention-am-ende", "Sie sieht so aus: `<!-- sprechen: … -->`", "", False),
    ("mention-offen", "Die Marke `<!-- sprechen: …` beginnt so.\n\n<!-- sprechen: Echt. -->",
     "Echt.", True),
    ("offen-am-zeilenanfang", "Text\n<!-- sprechen: ohne Schluss\nmehr Text\n\n"
     "<!-- sprechen: Echt. -->", "Echt.", True),
    ("mention-nach-echter", "<!-- sprechen: Echt. -->\nDie Marke `<!-- sprechen: … -->` erklärt",
     "Echt.", True),
    ("zitat", "So stand es da:\n\n> `<!-- sprechen: Beispiel. -->`\n\nWeiter.", "", False),
    ("mitten-im-text", "Vorher <!-- sprechen: Beispiel. --> und danach Text.", "", False),
    ("unclosed-trailing", "Text\n<!-- sprechen: ohne Schluss", "", False),
    ("empty-body", "Text\n<!-- sprechen: -->", "", True),
    ("fenced", f"Beispiel:\n{ZAUN3}\n<!-- sprechen: Beispiel. -->\n{ZAUN3}\nText.", "", False),
    ("fenced-tilde", "~~~\n<!-- sprechen: Beispiel. -->\n~~~\n", "", False),
    ("fenced-offen", f"Text\n{ZAUN3}markdown\n<!-- sprechen: Beispiel. -->", "", False),
    ("fenced-langer-zaun", f"````\n{ZAUN3}\n<!-- sprechen: Beispiel. -->\n{ZAUN3}\n````", "",
     False),
    ("fenced-in-liste", f"1. Schritt\n\n       {ZAUN3}\n       <!-- sprechen: Beispiel. -->\n"
     f"       {ZAUN3}\n", "", False),
    ("keine-zaunzeile", f"{ZAUN3}x` ist kein Zaun\n<!-- sprechen: Echt. -->", "Echt.", True),
    ("fenced-dann-echt", f"{ZAUN3}\n<!-- sprechen: Beispiel. -->\n{ZAUN3}\n\n"
     "<!-- sprechen: Echt. -->", "Echt.", True),
    ("last-of-many", "<!-- sprechen: alt -->\nText\n<!-- Sprechen : neu -->", "neu", True),
    ("mit-stimme", "Text\n\n<!-- sprechen dozent: Fertig. -->", "Fertig.", True),
)
# Was der Hook anzeige aus einer erkannten Marke macht, ganzer Text; None: keine Ausgabe, die App
# zeigt das Original. Fälle aus MARKEN_FAELLE, die hier fehlen, sind nicht erkannt
ZITAT_FAELLE = {
    "einfach": "Text\n\n> 🔊 Fertig.",
    "mehrzeilig": "Tabelle\n\n> 🔊 Erster Satz. Zweiter Satz.",
    "voicemill": "Text\n> 🔊 Die Tests sind grün.",
    "crlf": "Text\r\n" + ZAUN3 + "\r\n<!-- sprechen: Beispiel. -->\r\n" + ZAUN3
            + "\r\n> 🔊 Echt.\r\n",
    "eingerueckt": "- Punkt\n\n  > 🔊 In der Liste.\n\nNoch Text.",
    # Text davor: eine Leerzeile, damit „Fertig.“ bleibt und die Zitatzeile eine eigene ist
    "inline": "Fertig.\n\n> 🔊 Fertig.",
    "mention-offen": "Die Marke `<!-- sprechen: …` beginnt so.\n\n> 🔊 Echt.",
    # Der offene Kommentar am Zeilenanfang beginnt einen HTML-Block, der am Schluss der Marke
    # endete; ohne Schluss verschluckte er die Zitatzeile
    "offen-am-zeilenanfang": None,
    # Text danach: eine Leerzeile, sonst gehörte er in Markdown noch zum Zitat
    "mention-nach-echter": "> 🔊 Echt.\n\nDie Marke `<!-- sprechen: … -->` erklärt",
    "empty-body": None,
    "keine-zaunzeile": f"{ZAUN3}x` ist kein Zaun\n> 🔊 Echt.",
    "fenced-dann-echt": f"{ZAUN3}\n<!-- sprechen: Beispiel. -->\n{ZAUN3}\n\n> 🔊 Echt.",
    "last-of-many": "<!-- sprechen: alt -->\nText\n> 🔊 neu",
    # Die Stimme erscheint nicht in der Anzeige
    "mit-stimme": "Text\n\n> 🔊 Fertig.",
}
# Fälle nur für die Anzeige: Name, Antwort, angezeigter Text oder None
ZITAT_EXTRA = (
    ("zitat-am-ende", "Text\n> <!-- sprechen: Im Zitat. -->", None),
    ("tab-am-ende", "Text\n\t<!-- sprechen: Eingerückt. -->", "Text\n> 🔊 Eingerückt."),
    ("text-in-der-zeile", "<!-- sprechen: Erst. --> und weiter", "> 🔊 Erst.\n\nund weiter"),
    ("ueber-codeblock", f"<!-- sprechen: a\n{ZAUN3}\nx\n{ZAUN3}\n-->", None),
    # Der Tonfall gilt dem Dienst, ein Laut bleibt zu sehen
    ("tonfall", "<!-- sprechen: [seufzen] [ernst]: Gescheitert. Gut. -->",
     "> 🔊 [seufzen] Gescheitert. Gut."),
)


def einrichtung():
    """hook_einrichtung.py, gebunden an das claude_sprechen dieses Testprozesses: Sonst wirkte eine
    Ersetzung wie mock.patch.object(claude_sprechen, …) auf eine andere Kopie, und ein Test könnte
    die echte settings.json lesen."""
    import claude_sprechen
    import hook_einrichtung
    if hook_einrichtung.claude_sprechen is not claude_sprechen:
        raise AssertionError("hook_einrichtung nutzt eine andere Kopie von claude_sprechen")
    return hook_einrichtung


def ohne_kennung(aufruf: str) -> str:
    """Aufruf von sprechen.sh ohne --verlauf-kennung: Ihr Wert ist die Uhrzeit des Laufs. Dass sie
    ankommt, prüft Pause.test_antwort_traegt_ihre_kennung."""
    return re.sub(r" --verlauf-kennung \d+-\d+", "", aufruf, count=1)


class Marke(unittest.TestCase):
    def test_faelle(self):
        from claude_sprechen import marke_finden
        for name, antwort, gesprochen, erkannt in MARKEN_FAELLE:
            with self.subTest(fall=name):
                self.assertEqual(gesprochener_text(antwort), gesprochen)
                self.assertEqual(marke_finden(antwort) is not None, erkannt)

    def test_stimme_vor_dem_doppelpunkt(self):
        from claude_sprechen import marke_stimme
        for antwort, stimme in (("Text\n<!-- sprechen dozent: Fertig. -->", "dozent"),
                                ("Text\n<!--sprechen  privat-2.b :Fertig.-->", "privat-2.b"),
                                ("Text\n<!-- speak dozent: Done. -->", "dozent"),
                                ("Text\n<!-- sprechen: Fertig. -->", ""),
                                # Die Stimme gehört zur Marke, die zählt
                                ("<!-- sprechen dozent: alt -->\nText\n<!-- sprechen: neu -->",
                                 ""),
                                (f"{ZAUN3}\n<!-- sprechen dozent: Beispiel. -->\n{ZAUN3}", ""),
                                ("Text ohne Marke", "")):
            with self.subTest(antwort=antwort):
                self.assertEqual(marke_stimme(antwort), stimme)

    def test_zitatzeile(self):
        from claude_sprechen import marke_als_zitat, marke_stelle
        for name, antwort, _, erkannt in MARKEN_FAELLE:
            with self.subTest(fall=name):
                self.assertEqual(name in ZITAT_FAELLE, erkannt)
                self.assertEqual(marke_als_zitat(antwort), ZITAT_FAELLE.get(name))
                stelle = marke_stelle(antwort)
                if stelle:
                    # Die Stelle passt auf den Originaltext, auch hinter Codeblöcken
                    self.assertRegex(antwort[stelle[0]:stelle[1]], r"(?is)^<!--.*-->$")
        for name, antwort, angezeigt in ZITAT_EXTRA:
            with self.subTest(fall=name):
                self.assertEqual(marke_als_zitat(antwort), angezeigt)

    def test_marken_in_sprechen_md_sind_beispiele(self):
        # Die Regeln zeigen die Marke in Codeblöcken; die Bestätigung, die Claude daraus
        # schreibt, ist der Inhalt des Blocks ohne Zaun
        text = (SKRIPT.parent / "sprechen.md").read_text(encoding="utf-8")
        self.assertEqual(gesprochener_text(text), "")
        block = text.split("Bestätige das Einschalten", 1)[1].split("```")[1]
        self.assertEqual(gesprochener_text(block), "Der Gesprächsmodus ist an.")

    def test_ohne_marke_nichts(self):
        self.assertEqual(gesprochener_text("Nur eine Antwort mit `code`."), "")
        self.assertEqual(gesprochener_text(""), "")

    def test_marke_wird_gefunden_und_zusammengezogen(self):
        antwort = "Tabelle …\n\n<!-- sprechen:\n  Erster Satz.\n  Zweiter Satz.\n-->"
        self.assertEqual(gesprochener_text(antwort), "Erster Satz. Zweiter Satz.")

    def test_marke_von_voicemill_zaehlt_auch(self):
        self.assertEqual(gesprochener_text("Text\n<!-- speak: Die Tests sind grün. -->"),
                         "Die Tests sind grün.")
        self.assertEqual(gesprochener_text("<!-- sprechen: alt -->\n<!-- Speak : neu -->"), "neu")

    def test_letzte_marke_gewinnt(self):
        self.assertEqual(gesprochener_text("<!-- sprechen: alt -->\nText\n<!-- Sprechen : neu -->"),
                         "neu")


# hoerbar: (Name, Antwort in Markdown, was vorgelesen wird). Von Hand geschrieben, nicht aus der
# Ausgabe übernommen; Absätze trennt eine Leerzeile wie beim Dienst (qwen.read_paragraphs)
HOERBAR_FAELLE = [
    ("marke-weg", "Hallo.\n\n<!-- sprechen: Kurz. -->", "Hallo."),
    ("marke-offen", "Hallo.\n<!-- sprechen: ohne Ende", "Hallo."),
    ("kommentar-nur-erwaehnt",
     "Er beginnt mit `<!--`.\n\nWarnung: Vorher sichern.\n\n<!-- sprechen: Fertig. -->",
     "Er beginnt mit.\n\nWarnung: Vorher sichern."),
    ("kommentar-im-codeblock", "```html\n<!-- offen\n```\n\nWarnung: Vorher sichern.",
     "Ein Codeblock steht im Text.\n\nWarnung: Vorher sichern."),
    ("codebloecke-ein-satz", "Vorher:\n\n```bash\nls -la\n```\n\n~~~\nx\n~~~\nNachher",
     "Vorher:\n\nEin Codeblock steht im Text.\n\nNachher."),
    ("codeblock-offen", "Text\n```\nohne Ende", "Text.\n\nEin Codeblock steht im Text."),
    ("tabelle-zwei-spalten",
     "| Ort | Änderung |\n|---|---|\n| `docs/a.md` | Neu |\n| Memory | ✅ |",
     "a: Neu. Memory: ja."),
    ("tabelle-drei-spalten",
     "| Punkt | Aufwand | Nutzen |\n|:--|--:|---|\n| B7 | klein | **gering** |\n| B8 | | ❌ |",
     "B7. Aufwand: klein. Nutzen: gering. B8. Nutzen: nein."),
    ("tabelle-gross", "| a | b |\n|---|---|\n" + "| x | y |\n" * 9,
     "Eine Tabelle mit 9 Zeilen steht im Text."),
    ("tabelle-maskierter-strich", "| a | b |\n|---|---|\n| x \\| y | z |", "x | y: z."),
    ("ueberschrift-mit-emoji", "## 🖥️ Mac-App\nText", "Mac-App.\n\nText."),
    ("liste", "Zwei Punkte:\n- erster Punkt\n- **zweiter**: fett\n  mit Fortsetzung\n1. dritter!",
     "Zwei Punkte:\n\nerster Punkt. zweiter: fett mit Fortsetzung. dritter!"),
    ("aufgaben", "- [x] Tests\n- [ ] Doku", "erledigt: Tests. offen: Doku."),
    ("link-bild-url-fussnote",
     "Siehe [die Doku](https://x.y/z), ![Bild](a.png) und https://a.b/c.[^1]",
     "Siehe die Doku, Bild und."),
    ("inline-code",
     "In `claude_sprechen.py:2590` ruft `verlauf_merken()` mit `git log --oneline` und "
     "`a1b2c3d4` um `17:30` die Option `--ganz` und `_privat`.",
     "In claude sprechen ruft verlauf merken mit und um 17:30 die Option ganz und privat."),
    ("inline-code-pfad", "Die Datei `~/.cache/stimmwerk/verlauf/` und `app/Menue.swift`.",
     "Die Datei verlauf und Menue."),
    ("inline-code-im-kompositum", "Die beiden `models--x=y`-Ordner und der Mac-mini-Ordner.",
     "Die beiden Ordner und der Mac-mini-Ordner."),
    ("hervorhebung-und-maskiert", "Kein \\*Stern\\* und *kursiv*, __fett__ und ~~weg~~.",
     "Kein *Stern* und kursiv, fett und weg."),
    ("zitat-linie-html", "> Zitat hier\n\n---\n\nZeile<br>zwei <b>fett</b>",
     "Zitat hier.\n\nZeile, zwei fett."),
    ("pfeil-und-anfuehrung", "A → B. Er sagte „Ja.“", "A, B. Er sagte „Ja.“"),
    ("zugangsdaten-absatz",
     "Normal.\n\nDer Wert ist token=ghp_abcdefghijklmnopqrstuvwxyz0123456789.\n\nWeiter.",
     "Normal.\n\nEin Absatz ist ausgelassen.\n\nWeiter."),
    ("zugangsdaten-tabelle", "| a | b |\n|---|---|\n| Passwort: geheim123 | x |",
     "Ein Absatz ist ausgelassen."),
    # Die Prüfung sieht, was in Backticks steht, und auch Überschriften
    ("zugangsdaten-inline-code", "Der Token ist `ghp_abcdefghijklmnopqrstuvwxyz0123`.\n\nWeiter.",
     "Ein Absatz ist ausgelassen.\n\nWeiter."),
    ("zugangsdaten-inline-code-passwort", "Das Passwort: `hunter2024x`.",
     "Ein Absatz ist ausgelassen."),
    ("zugangsdaten-maskiert", "Nimm ghp\\_abcdefghijklmnopqrstuvwxyz0123.",
     "Ein Absatz ist ausgelassen."),
    ("zugangsdaten-fett", "**Passwort:** hunter2024x", "Ein Absatz ist ausgelassen."),
    ("zugangsdaten-ueberschrift", "## Passwort: hunter2024x\n\nWeiter.",
     "Ein Absatz ist ausgelassen.\n\nWeiter."),
    ("zugangsdaten-liste", "- erster\n- Passwort: `hunter2024x`", "Ein Absatz ist ausgelassen."),
    ("zugangsdaten-tabelle-inline-code",
     "| Name | Wert |\n|---|---|\n| Passwort | `hunter2024x` |", "Ein Absatz ist ausgelassen."),
    # Was _inline_code ohnehin weglässt, nimmt den Absatz nicht mit
    ("commit-und-langer-pfad-bleiben",
     "Commit `0123456789abcdef0123456789abcdef01234567` ändert "
     "`/opt/Projekte/Stimmwerk2/integrationen/Menue.swift`.", "Commit ändert Menue."),
    ("abkuerzungen", "Das geht z. B. so, d. h. gut, usw. Danach etc.",
     "Das geht zum Beispiel so, das heißt gut, und so weiter. Danach et cetera."),
    ("nur-code", "```\nx\n```", "Ein Codeblock steht im Text."),
    ("leer", "<!-- sprechen: Nur die Marke. -->", ""),
]


class Hoerbar(unittest.TestCase):
    def test_faelle(self):
        for name, antwort, erwartet in HOERBAR_FAELLE:
            with self.subTest(fall=name):
                self.assertEqual(hoerbar(antwort), erwartet)

    def test_lange_antwort_mit_dauer_und_rest(self):
        satz = "Eins zwei drei vier fünf sechs sieben acht neun zehn."
        text = hoerbar("\n\n".join([satz] * 70))
        bloecke = text.split("\n\n")
        self.assertEqual(bloecke[0], "Die ganze Antwort, etwa vier Minuten.")
        self.assertEqual(bloecke[-1], "Der Rest steht im Text.")
        self.assertEqual(sum(len(b.split()) for b in bloecke[1:-1]), 600)
        # Darunter ohne Rest, ab 300 Wörtern mit Dauer
        self.assertNotIn("Rest", hoerbar("\n\n".join([satz] * 60)))
        self.assertTrue(hoerbar("\n\n".join([satz] * 30)).startswith("Die ganze Antwort, etwa"))
        self.assertFalse(hoerbar("\n\n".join([satz] * 29)).startswith("Die ganze Antwort"))


class Zugangsdaten(unittest.TestCase):
    def test_treffer(self):
        for text in ("Nimm sk-ant-api03-AbCdEfGhIjKlMnOp.", "ghp_abcdefghijklmnopqrstuvwxyz0123",
                     "github_pat_11ABCDEFG0123456789_abc", "glpat-abcdefghijklmnop12",
                     # Zusammengesetzt, damit gitleaks im Quelltext kein Muster findet
                     "xoxb-1234567890-abcdef", "AKIA" + "ABCDEFGHIJKLMNOP",
                     "-----BEGIN OPENSSH PRIVATE KEY-----", "Authorization: Bearer abc.def-123456789",
                     "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0In0.sig",
                     "api_key=abc12345def", "Passwort: Sommer2026!", "TOKEN = 'x9y8z7w6v5'",
                     "DB_PASSWORD=hunter2024x", "OPENAI_API_KEY=" + "abcd1234efgh",
                     "SECRET_KEY=" + "abcd1234efgh", "clientSecret: " + "abcd1234efgh",
                     "Datenbankpasswort: Sommer2026!", '{"password": "hunter2024x"}',
                     "sk_" + "live_abcdefghijklmnop1234", "AIza" + "B1c2D3e4F" * 3 + "g5H6i7J8",
                     "Prüfsumme 0123456789abcdef0123456789abcdef",
                     "Kette QWxhZGRpbjpvcGVuIHNlc2FtZQ9xYmNkZWZnaGlqa2xtbm9w"):
            self.assertTrue(geheimnis_verdacht(text), text)

    def test_deutsche_saetze_gehen_durch(self):
        for text in ("Der Token ist abgelaufen, bitte neu anmelden.", "Token: abgelaufen",
                     "Das Passwort steht in der Einstellungsdatei, nicht hier.",
                     "Version null Komma zweiunddreißig ist draußen, zwölf Prozent schneller.",
                     "Die Disk-Images liegen bereit.", "Bearer-Token im Header",
                     "Der Commit heißt abc1234.",
                     "Donaudampfschifffahrtsgesellschaftskapitänsmützenabzeichen"):
            self.assertFalse(geheimnis_verdacht(text), text)


class Abbruch(unittest.TestCase):
    """Sätze des StopFailure-Hooks; die Limit-Texte sind Wortlaute aus Transkripten vom
    November 2026."""

    def _satz(self, fehler: str, text: str = "") -> str:
        from claude_sprechen import abbruch_satz
        return abbruch_satz({"error": fehler, "last_assistant_message": text})

    def test_limit_mit_uhrzeit(self):
        for text, erwartet in (
                ("You've hit your 5-hour limit · resets 11:40pm (Europe/Berlin)",
                 "Das Fünf-Stunden-Limit ist erreicht. Es geht um dreiundzwanzig Uhr vierzig "
                 "weiter."),
                ("You've hit your weekly limit · resets 3am (Europe/Berlin)",
                 "Das Wochenlimit ist erreicht. Es geht um drei Uhr weiter."),
                ("You’ve hit your 5-hour limit · resets 1:05pm", "dreizehn Uhr fünf"),
                ("You've hit your 5-hour limit · resets 1am", "um ein Uhr weiter"),
                ("You've hit your 5-hour limit · resets 12am", "um null Uhr weiter"),
                ("You've hit your 5-hour limit · resets 12:30pm", "zwölf Uhr dreißig"),
                ("You've hit your 5-hour limit · resets 9:21pm",
                 "einundzwanzig Uhr einundzwanzig"),
                ("You've hit your weekly limit · resets Dec 18 at 2pm (Europe/Berlin)",
                 "Das Wochenlimit ist erreicht. Es geht am achtzehnten Dezember um vierzehn Uhr "
                 "weiter."),
                ("You've hit your weekly limit · resets Dec 11 at 10pm (Europe/Berlin)",
                 "am elften Dezember um zweiundzwanzig Uhr weiter"),
                ("You've hit your weekly limit · resets Nov 27 at 3am", "am siebenundzwanzigsten "
                 "November um drei Uhr"),
                ("You've hit your weekly limit · resets Jan 1 at 12:30am", "am ersten Januar um "
                 "null Uhr dreißig"),
                ("You've hit your weekly limit · resets Mar 3 at 7am", "am dritten März"),
                ("You've hit your weekly limit · resets Aug 8 at 7am", "am achten August"),
                ("You've hit your weekly limit · resets Jul 7 at 7am", "am siebten Juli"),
                ("You've hit your weekly limit · resets Oct 30 at 7am", "am dreißigsten Oktober"),
                ("You've hit your weekly limit · resets Sept 31 at 7am", "am "
                 "einunddreißigsten September")):
            with self.subTest(text=text):
                self.assertIn(erwartet, self._satz("rate_limit", text))

    def test_limit_ohne_uhrzeit_und_andere_fehler(self):
        from claude_sprechen import ABBRUCH_KONTO_SATZ, ABBRUCH_SAETZE, ABBRUCH_SONST
        limit = ABBRUCH_SAETZE["rate_limit"]
        for fehler, text, erwartet in (
                ("rate_limit", "You've hit your weekly limit · resets Foo 27 at 3am", limit),
                ("rate_limit", "You've hit your weekly limit · resets Dec 32 at 3am", limit),
                ("rate_limit", "You've hit your weekly limit · resets Dec 0 at 3am", limit),
                ("rate_limit", "Usage credits are required for this model", limit),
                ("rate_limit", "Fable 5.2 requires usage credits. Switch to another model, or "
                 "manage usage credits at https://claude.ai/settings/usage, to continue.", limit),
                ("rate_limit", "API Error: Request rejected (429) · Mock 429", limit),
                ("rate_limit", "You've hit your 5-hour limit · resets 13:70pm", limit),
                ("server_error", "", ABBRUCH_SAETZE["server_error"]),
                ("max_output_tokens", "", ABBRUCH_SAETZE["max_output_tokens"]),
                ("authentication_failed", "", ABBRUCH_KONTO_SATZ),
                ("billing_error", "", ABBRUCH_KONTO_SATZ),
                ("unknown", "API Error: 400 Mock 400", ABBRUCH_SONST),
                ("", "", ABBRUCH_SONST)):
            with self.subTest(fehler=fehler, text=text):
                self.assertEqual(self._satz(fehler, text), erwartet)


class Ansage(unittest.TestCase):
    def test_projektordner_und_geglaetteter_name(self):
        with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": "/x/repos/cc-telegram-bot"}):
            self.assertEqual(ansage({"cwd": "/x/repos/cc-telegram-bot/tests"}),
                             "Aus Cc telegram bot.")

    def test_anderer_name_aus_sprechen_namen(self):
        env = {"SPRECHEN_NAMEN": ".Claude=Leitstand dta-agent=Rechnungs-Agent kaputt leer= x=--"}
        with mock.patch.dict(os.environ, env, clear=True):
            for ordner, erwartet in ((".claude", "Aus Leitstand."), ("claude", "Aus Claude."),
                                     ("dta-agent", "Aus Rechnungs Agent."), ("leer", "Aus Leer."),
                                     ("x", "Aus X.")):
                with self.subTest(ordner=ordner):
                    self.assertEqual(ansage({"cwd": f"/x/{ordner}"}), erwartet)

    def test_ohne_ordner_keine_ansage(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(ansage({}), "")

    def test_stimmen_paare(self):
        from claude_sprechen import stimmen_paare
        self.assertEqual(stimmen_paare(" A=dozent  b=erzaehler =x y= z "),
                         ({"a": ("dozent",), "b": ("erzaehler",)}, ["=x", "y=", "z"]))
        self.assertEqual(stimmen_paare(""), ({}, []))
        # Mehrere Stimmen durch Komma, leere Teile fallen weg; nur Kommas sind kein Paar
        self.assertEqual(stimmen_paare("a=dozent,erzaehler, b=,kollege c=,"),
                         ({"a": ("dozent", "erzaehler"), "b": ("kollege",)}, ["c=,"]))


class Vorgaben(unittest.TestCase):
    """Hook und App nennen dieselbe Standardstimme, und sie liegt im Repo. Fehlt ihre Aufnahme
    im Commit, übernimmt app/bauen.sh sie nicht (git ls-files), und jede Antwort bliebe stumm."""

    def test_standardstimme_liegt_im_repo_und_gilt_auch_in_der_app(self):
        import re

        from claude_sprechen import LAUTER, STIMME, TEMPO
        repo = SKRIPT.parent.parent.parent
        for endung in (".wav", ".txt"):
            self.assertTrue((repo / "stimmen" / f"{STIMME}{endung}").is_file(), STIMME + endung)
        kennung = (repo / "app" / "Quellen" / "Stimmwerk" / "Kennung.swift").read_text(
            encoding="utf-8")
        werte = dict(re.findall(r'static let (\w+) = "([^"]*)"', kennung))
        self.assertEqual((werte.get("standardStimme"), werte.get("probeTempo"),
                          werte.get("probeLauter")), (STIMME, TEMPO, LAUTER))

    def test_tempo_werte_der_app(self):
        # Das Menü Tempo der App: neun Werte im Abstand 0,05, jeder gültig, der Standard
        # darunter (sonst fehlte der Eintrag „(Standard)“), und TEMPO_BEREICH wie im Dienst
        import re
        from decimal import Decimal
        from itertools import pairwise

        from claude_sprechen import TEMPO
        repo = SKRIPT.parent.parent.parent
        kennung = (repo / "app" / "Quellen" / "Stimmwerk" / "Kennung.swift").read_text(
            encoding="utf-8")
        liste = re.search(r"static let tempoWerte = \[([^\]]*)\]", kennung)
        self.assertIsNotNone(liste)
        werte = re.findall(r'"([^"]*)"', liste.group(1))
        self.assertEqual(len(werte), 9, werte)
        self.assertTrue(all(einrichtung().tempo_gueltig(w) for w in werte), werte)
        abstaende = {Decimal(b) - Decimal(a) for a, b in pairwise(werte)}
        self.assertEqual(abstaende, {Decimal("0.05")}, werte)
        self.assertIn(TEMPO, werte)
        dienst = (repo / "werkzeuge" / "sprechdienst.py").read_text(encoding="utf-8")
        grenzen = re.findall(r"if not (\S+) <= (?:args\.)?tempo <= (\S+):", dienst)
        self.assertEqual(len(grenzen), 2, grenzen)
        for unten, oben in grenzen:
            self.assertEqual((float(unten), float(oben)),
                             einrichtung().TEMPO_BEREICH)

    def test_werte_wie_im_dienst(self):
        # Hook-Skript und Dienst stehen getrennt; laufen diese Werte auseinander, meldet pruefen
        # „alles da“, oder datei hält einen halben Ton für den ganzen
        from claude_sprechen import GANZ_VARIABLE
        dienst = (SKRIPT.parent.parent.parent / "werkzeuge" / "sprechdienst.py").read_text(
            encoding="utf-8")
        self.assertIn(f"\nMAX_LAUTER = {einrichtung().LAUTER_BEREICH[1]:.1f}", dienst)
        self.assertIn(f'\nGANZ_VARIABLE = "{GANZ_VARIABLE}"', dienst)

    def test_stumm_dauern_der_app(self):
        # Das Menü „Stumm für“ der App ruft taste-stumm mit Minuten; jede Dauer muss der Parser
        # verstehen, sonst endete der Eintrag mit Exit 2
        import re

        from claude_sprechen import STUMM_DAUER_GRENZEN, dauer_sekunden
        repo = SKRIPT.parent.parent.parent
        kennung = (repo / "app" / "Quellen" / "Stimmwerk" / "Kennung.swift").read_text(
            encoding="utf-8")
        liste = re.search(r"static let stummMinuten = \[([^\]]*)\]", kennung)
        einheit = re.search(r'static let stummEinheit = "([^"]*)"', kennung)
        self.assertIsNotNone(liste)
        self.assertIsNotNone(einheit)
        minuten = [int(m) for m in re.findall(r"\d+", liste.group(1))]
        self.assertEqual(minuten, [5, 15, 30, 60, 120, 360])
        for m in minuten:
            self.assertEqual(dauer_sekunden(f"{m}{einheit.group(1)}"), m * 60, m)
        # Die Aktion für die Kurzbefehle-App weist andere Dauern selbst ab
        grenzen = re.search(r"static let stummMinutenGrenzen = (\d+)\.\.\.(\d+)", kennung)
        self.assertIsNotNone(grenzen)
        self.assertEqual(tuple(int(g) * 60 for g in grenzen.groups()), STUMM_DAUER_GRENZEN)

    def test_jede_stimme_vollstaendig_und_dokumentiert(self):
        # Jede Stimme braucht Aufnahme und Text, mono 24 kHz, 10 bis 20 Sekunden (README,
        # „Eigene Stimme“), und steht mit Beschreibung im README, in der Liste der Lizenzen und
        # in der Liste der mitgelieferten Stimmen im README des Gesprächsmodus
        import wave

        repo = SKRIPT.parent.parent.parent
        readme = (repo / "README.md").read_text(encoding="utf-8")
        lizenzen = (repo / "THIRD_PARTY_LICENSES.md").read_text(encoding="utf-8")
        gespraech = (repo / "integrationen" / "claude-code" / "README.md").read_text(
            encoding="utf-8")
        namen = sorted(p.stem for p in (repo / "stimmen").glob("*.wav"))
        self.assertIn("kollegin", namen)
        for name in namen:
            with self.subTest(stimme=name):
                text = (repo / "stimmen" / f"{name}.txt").read_text(encoding="utf-8").strip()
                self.assertTrue(text)
                with wave.open(str(repo / "stimmen" / f"{name}.wav"), "rb") as w:
                    self.assertEqual((w.getnchannels(), w.getframerate()), (1, 24000))
                    self.assertTrue(10 <= w.getnframes() / w.getframerate() <= 20)
                # assertTrue statt assertIn: Die Meldung gäbe sonst die ganze Datei aus
                self.assertTrue(f"- `{name}`: „" in readme, "README.md, Eigene Stimme")
                self.assertTrue(f"`stimmen/{name}.wav`" in lizenzen, "THIRD_PARTY_LICENSES.md")
                self.assertTrue(f"`{name}`" in gespraech, "integrationen/claude-code/README.md")

    def test_mitgelieferte_ernste_aufnahme_vollstaendig(self):
        import wave

        ordner = SKRIPT.parent.parent.parent / "stimmen" / "kollegin-jung"
        self.assertTrue((ordner / "ernst.txt").read_text(encoding="utf-8").strip())
        with wave.open(str(ordner / "ernst.wav"), "rb") as w:
            self.assertEqual((w.getnchannels(), w.getsampwidth(), w.getframerate()), (1, 2, 24000))
            self.assertTrue(8 <= w.getnframes() / w.getframerate() <= 20)


class ErgebnisDesAufrufs(unittest.TestCase):
    """Welchen Aufruf der Hook dem Dienst nennt (--bis-ergebnis). Eine falsche Zuordnung brächte
    eine offene Freigabe zum Schweigen; im Zweifel nennt er deshalb keinen."""

    def setUp(self):
        import claude_sprechen
        self.c = claude_sprechen
        self.WERTE = {"command": "ls"}
        self.tmp = Path(tempfile.mkdtemp(prefix="ergebnis"))
        self.addCleanup(shutil.rmtree, self.tmp)
        self.datei = self.tmp / "sitzung.jsonl"
        self.zustand: Path | None = None
        self.start = time.time_ns() // 1_000_000

    def _suche(self, *eintraege: dict, warten: float = 0, **weitere) -> tuple[str, str | None]:
        """Jede Suche für sich; self.zustand gibt den Ordner vor, wenn mehrere zusammenhängen."""
        self.datei.write_text("".join(json.dumps(e) + "\n" for e in eintraege), encoding="utf-8")
        eingabe = {"tool_name": "Bash", "tool_input": self.WERTE,
                   "transcript_path": str(self.datei), **weitere}
        ordner = self.zustand or Path(tempfile.mkdtemp(dir=self.tmp))
        with mock.patch.object(self.c, "zustand_ordner", return_value=ordner):
            ausgang, ergebnis = self.c.ergebnis_der_freigabe(eingabe, self.start,
                                                             time.monotonic() + warten)
        return ausgang, ergebnis.get("id")

    def test_ein_aufruf_gehoert_zu_einer_freigabe(self):
        # Der erste Befehl ist freigegeben und läuft noch. Für den zweiten, gleichen fragt Claude
        # schon, sein Aufruf fehlt aber noch im Transkript: Mit der Kennung des ersten verstummte
        # die offene Freigabe, sobald der erste fertig ist
        self.zustand = self.tmp / "zustand"
        erster = _aufruf("toolu_1", "Bash", self.WERTE, -3)
        self.assertEqual(self._suche(erster), ("gefunden", "toolu_1"))
        self.assertEqual(self._suche(erster), ("keiner", None))
        zweiter = _aufruf("toolu_2", "Bash", self.WERTE)
        self.assertEqual(self._suche(erster, zweiter), ("gefunden", "toolu_2"))

    def test_ohne_vermerk_keine_kennung(self):
        self.zustand = self.tmp / "datei"
        self.zustand.write_text("", encoding="utf-8")  # kein Ordner möglich
        with self.assertLogs(self.c.log, "ERROR"):
            self.assertEqual(self._suche(_aufruf("toolu_1", "Bash", self.WERTE)),
                             ("keiner", None))

    def test_genau_ein_offener_aufruf(self):
        neu = _aufruf("toolu_neu", "Bash", self.WERTE, -0.2)
        # Ein früherer gleicher Aufruf mit Ergebnis zählt nicht, auch wenn er gerade erst war
        self.assertEqual(self._suche(_aufruf("toolu_alt", "Bash", self.WERTE, -5),
                                     _antwort("toolu_alt", -4), neu), ("gefunden", "toolu_neu"))
        # Schnell erledigt: Das Ergebnis kam nach dem Start des Hooks, es ist das eigene
        self.assertEqual(self._suche(neu, _antwort("toolu_neu", 5)), ("gefunden", "toolu_neu"))

    def test_im_zweifel_keiner(self):
        alt = _aufruf("toolu_alt", "Bash", self.WERTE, -5)
        for name, eintraege, ausgang in (
                ("nur der frühere", (alt, _antwort("toolu_alt", -4)), "keiner"),
                ("zwei offene", (alt, _aufruf("toolu_neu", "Bash", self.WERTE)), "mehrere"),
                ("zu alt", (_aufruf("toolu_alt", "Bash", self.WERTE, -60),), "keiner"),
                # Die Nachsuche sieht auch, was nach dieser Freigabe kam
                ("ein späterer", (_aufruf("toolu_neu", "Bash", self.WERTE, 5),), "keiner"),
                ("andere Eingabe", (_aufruf("toolu_x", "Bash", {"command": "pwd"}),), "keiner"),
                ("anderes Werkzeug", (_aufruf("toolu_x", "Read", self.WERTE),), "keiner"),
                ("ohne Zeitstempel", ({**alt, "timestamp": None},), "keiner"),
                ("Kopie einer Anfrage", ({**alt, "type": "api-request-blob"},), "keiner")):
            with self.subTest(fall=name):
                self.assertEqual(self._suche(*eintraege), (ausgang, None))

    def test_kopie_einer_anfrage_ist_kein_ergebnis(self):
        # Sie trägt dieselben Blöcke ohne Zeitstempel (gemessen 23.12.2026)
        kopie = {"type": "api-request-blob", "message": _antwort("toolu_neu")["message"]}
        self.assertEqual(self._suche(_aufruf("toolu_neu", "Bash", self.WERTE), kopie),
                         ("gefunden", "toolu_neu"))

    def _ergebnis_vor(self, kennung: str, ms: int, **weitere) -> dict:
        """Ergebnis, das ms Millisekunden vor dem Start des Hooks entstand."""
        antwort = _antwort(kennung)
        zeit = datetime.datetime.fromtimestamp((self.start - ms) / 1000, datetime.timezone.utc)
        antwort["timestamp"] = zeit.isoformat().replace("+00:00", "Z")
        antwort["message"]["content"][0].update(weitere)
        return antwort

    def test_vor_dem_hook_abgelehnt(self):
        # Claude Code lehnt manche Befehle selbst ab und ruft den Hook erst danach auf
        # (gemessen 31.12.2026: 0,05 bis 0,07 s)
        eins = _aufruf("toolu_1", "Bash", self.WERTE, -0.5)
        zwei = _aufruf("toolu_2", "Bash", self.WERTE, -0.5)
        for name, eintraege, erwartet in (
                ("Fehler kurz davor", (eins, self._ergebnis_vor("toolu_1", 60, is_error=True)),
                 ("abgelehnt", "toolu_1")),
                ("genau an der Grenze", (eins, self._ergebnis_vor("toolu_1", 300, is_error=True)),
                 ("abgelehnt", "toolu_1")),
                ("knapp davor", (eins, self._ergebnis_vor("toolu_1", 301, is_error=True)),
                 ("keiner", None)),
                ("Erfolg", (eins, self._ergebnis_vor("toolu_1", 60, is_error=False)),
                 ("keiner", None)),
                ("ohne is_error", (eins, self._ergebnis_vor("toolu_1", 60)), ("keiner", None)),
                # Danach: Der Befehl war beim Start des Hooks offen, der Dienst beendet die Ansage
                ("Fehler danach", (eins, self._ergebnis_vor("toolu_1", -60, is_error=True)),
                 ("gefunden", "toolu_1")),
                ("ein gleicher ist offen",
                 (eins, zwei, self._ergebnis_vor("toolu_1", 60, is_error=True)),
                 ("gefunden", "toolu_2")),
                ("beide abgelehnt",
                 (eins, zwei, self._ergebnis_vor("toolu_1", 70, is_error=True),
                  self._ergebnis_vor("toolu_2", 60, is_error=True)), ("abgelehnt", "toolu_1"))):
            with self.subTest(fall=name), mock.patch.object(self.c, "AUFRUF_NACHWARTEN", 0):
                self.assertEqual(self._suche(*eintraege), erwartet)

    def test_neben_einem_abgelehnten_sucht_der_hook_nach_dem_offenen(self):
        # Der erste gleiche endete eben mit einem Fehler, ohne dass seine Freigabe ihn vermerkte.
        # Der eigene Aufruf kommt erst danach ins Transkript und ist offen
        eins = (_aufruf("toolu_1", "Bash", self.WERTE, -2),
                self._ergebnis_vor("toolu_1", 60, is_error=True))
        neu = json.dumps(_aufruf("toolu_2", "Bash", self.WERTE)) + "\n"

        def nachtragen(_sekunden):
            with open(self.datei, "a", encoding="utf-8") as datei:
                datei.write(neu)

        with mock.patch.object(self.c.time, "sleep", side_effect=nachtragen):
            self.assertEqual(self._suche(*eins), ("gefunden", "toolu_2"))
        # Auch noch beim letzten Blick, wenn die Frist schon um ist
        warten = threading.Event().wait
        with mock.patch.object(self.c, "AUFRUF_NACHWARTEN", 0.05), \
                mock.patch.object(self.c.time, "sleep",
                                  side_effect=lambda s: (nachtragen(s), warten(0.1))):
            self.assertEqual(self._suche(*eins), ("gefunden", "toolu_2"))
        # Bleibt er aus, endet die Suche nach AUFRUF_NACHWARTEN, auch die lange der Nachreiche
        beginn = time.monotonic()
        self.assertEqual(self._suche(*eins, warten=30), ("abgelehnt", "toolu_1"))
        self.assertLess(time.monotonic() - beginn, 5)

    def test_abgelehnter_einer_anderen_freigabe_zaehlt_nicht(self):
        # Den ersten hat der Betreiber eben abgelehnt; der zweite, gleiche fehlt noch im
        # Transkript und ist offen
        self.zustand = self.tmp / "zustand"
        eins = _aufruf("toolu_1", "Bash", self.WERTE, -3)
        self.assertEqual(self._suche(eins), ("gefunden", "toolu_1"))
        self.assertEqual(self._suche(eins, self._ergebnis_vor("toolu_1", 60, is_error=True)),
                         ("keiner", None))

    def test_abgelehnte_freigabe_bleibt_still(self):
        c = self.c
        werte = {"command": "ls", "description": "Dateien auflisten"}
        aufruf = _aufruf("toolu_1", "Bash", werte, -0.5)
        marke = {"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "text", "text": "<!-- sprechen: Zwei Wege. -->"}]}}
        abgelehnt = self._ergebnis_vor("toolu_1", 60, is_error=True)
        satz = "Claude wartet auf deine Freigabe für einen Befehl: Dateien auflisten."
        for name, eintraege, text, vorrang, ausgang in (
                ("abgelehnt", (aufruf, abgelehnt), "", False, "abgelehnt"),
                ("mit Marke davor", (marke, aufruf, abgelehnt), "Zwei Wege.", False, "abgelehnt"),
                ("offen", (aufruf,), satz, True, "gefunden"),
                ("offen mit Marke", (marke, aufruf), f"Zwei Wege. {satz}", True, "marke")):
            with self.subTest(fall=name):
                ordner = Path(tempfile.mkdtemp(dir=self.tmp))
                self.datei.write_text("".join(json.dumps(e) + "\n" for e in (START, *eintraege)),
                                      encoding="utf-8")
                with mock.patch.object(c, "zustand_ordner", return_value=ordner), \
                        mock.patch.object(c, "_GESTARTET", (self.start, 0)), \
                        mock.patch.object(c, "protokollieren") as protokoll:
                    c.modus_schreiben("abc", "an")
                    ansage = c._hook_warten(
                        {"session_id": "abc", "tool_name": "Bash", "tool_input": werte,
                         "transcript_path": str(self.datei)}, "abc", "freigabe")
                self.assertEqual((ansage.text, ansage.vorrang, ansage.aufruf),
                                 (text, vorrang, ausgang))
                self.assertEqual(bool(ansage.ergebnis), ausgang == "gefunden")
                self.assertEqual(protokoll.called, ausgang == "abgelehnt")
                # Blieb er still, darf Notification eine offene Freigabe noch ansagen
                with mock.patch.object(c, "zustand_ordner", return_value=ordner):
                    self.assertEqual(c._angesagt_pfad("abc").exists(), ausgang != "abgelehnt")
                # Die Marke allein beendet keine andere offene Freigabe
                with mock.patch.object(c, "sprechen_lassen") as sprechen, \
                        mock.patch.object(c, "_GESTARTET", (self.start, 0)):
                    c._aussprechen(ansage, "freigabe", {"agent_id": "a1"}, "abc")
                werte_dienst = sprechen.call_args.kwargs
                self.assertEqual((werte_dienst["abloesen"], werte_dienst["subagent"]),
                                 (0, False) if ausgang == "abgelehnt" else (self.start, True))

    def test_vorlauf_wie_im_dienst(self):
        dienst = (SKRIPT.parents[2] / "werkzeuge" / "sprechdienst.py").read_text(encoding="utf-8")
        self.assertIn(f"\nABLEHNUNG_VORLAUF = {self.c.ABLEHNUNG_VORLAUF}\n", dienst)

    def test_wartet_auf_den_neuen_trotz_eines_frueheren(self):
        alt = (_aufruf("toolu_alt", "Bash", self.WERTE, -5), _antwort("toolu_alt", -4))
        neu = json.dumps(_aufruf("toolu_neu", "Bash", self.WERTE)) + "\n"

        def nachtragen(_sekunden):
            with open(self.datei, "a", encoding="utf-8") as datei:
                datei.write(neu)

        with mock.patch.object(self.c.time, "sleep", side_effect=nachtragen) as schlaf:
            self.assertEqual(self._suche(*alt, warten=5), ("gefunden", "toolu_neu"))
        schlaf.assert_called_once()

    def test_transkript_des_subagenten(self):
        haupt = _aufruf("toolu_haupt", "Bash", self.WERTE)
        ordner = self.tmp / "sitzung" / "subagents"
        ordner.mkdir(parents=True)
        (ordner / "agent-a1.jsonl").write_text(
            json.dumps(_aufruf("toolu_sub", "Bash", self.WERTE)) + "\n", encoding="utf-8")
        self.assertEqual(self._suche(haupt, agent_id="a1"), ("gefunden", "toolu_sub"))
        # Fehlt dessen Datei oder passt die Kennung nicht, zählt der Hauptfaden nicht ersatzweise
        for agent in ("a2", "../../sitzung", 7):
            self.assertEqual(self._suche(haupt, agent_id=agent), ("keiner", None), agent)

    def test_transkript_eines_subagenten_im_workflow(self):
        # Das Werkzeug Workflow legt sie eine Ebene tiefer ab (gemessen 31.12.2026)
        haupt = _aufruf("toolu_haupt", "Bash", self.WERTE)
        laeufe = self.tmp / "sitzung" / "subagents" / "workflows"
        zeile = json.dumps(_aufruf("toolu_sub", "Bash", self.WERTE)) + "\n"
        eingabe = {"transcript_path": str(self.datei), "agent_id": "a1"}

        def ablegen(lauf: str) -> Path:
            (laeufe / lauf).mkdir(parents=True)
            pfad = laeufe / lauf / "agent-a1.jsonl"
            pfad.write_text(zeile, encoding="utf-8")
            return pfad

        # Die Datei entsteht erst, während der Hook sucht
        with mock.patch.object(self.c.time, "sleep", side_effect=lambda _s: ablegen("wf_1")):
            self.assertEqual(self._suche(haupt, warten=5, agent_id="a1"),
                             ("gefunden", "toolu_sub"))
        self.assertEqual(self.c.freigabe_transkript(eingabe),
                         str(laeufe / "wf_1" / "agent-a1.jsonl"))
        self.assertEqual(self._suche(haupt, agent_id="a2"), ("keiner", None))
        # Derselbe Name in zwei Läufen: Welcher es ist, bleibt offen
        ablegen("wf_2")
        self.assertEqual(self._suche(haupt, agent_id="a1"), ("keiner", None))

    def test_gleicher_aufruf_eines_anderen_subagenten(self):
        # Er beendete das Warten, und die Kennung des eigenen käme nie nach
        ordner = self.tmp / "sitzung" / "subagents"
        ordner.mkdir(parents=True)
        (ordner / "agent-a2.jsonl").write_text(
            json.dumps(_aufruf("toolu_sub", "Bash", self.WERTE)) + "\n", encoding="utf-8")
        eingabe = {"tool_name": "Bash", "tool_input": self.WERTE}
        for agent, gefunden in (("a1", False), ("a2", True), (None, True)):
            self.assertEqual(self.c.aufruf_eines_subagenten(
                str(self.datei), {**eingabe, "transcript_path": str(self.datei),
                                  "agent_id": agent}), gefunden, agent)
        # Ebenso ein gleicher im Hauptfaden
        self.datei.write_text(json.dumps(_aufruf("toolu_haupt", "Bash", self.WERTE)) + "\n",
                              encoding="utf-8")
        for agent, ausgang in (("a1", "zeitablauf"), ("a2", "subagent"), (None, "haupt")):
            self.assertEqual(self.c.transkript_abwarten(
                {**eingabe, "transcript_path": str(self.datei), "agent_id": agent}, 0),
                ausgang, agent)

    def test_nachreichen_nur_mit_kennung(self):
        ziel = self.tmp / "zustand" / "freigaben" / "spaeter-1"
        eingabe = {"tool_name": "Bash", "tool_input": self.WERTE,
                   "transcript_path": str(self.datei)}
        zwei = [_aufruf("toolu_a", "Bash", self.WERTE, -1), _aufruf("toolu_b", "Bash", self.WERTE)]
        with mock.patch.object(self.c, "zustand_ordner", return_value=self.tmp / "zustand"), \
                mock.patch.object(self.c, "AUFRUF_NACHWARTEN", 0), \
                mock.patch.object(self.c, "AUFRUF_SPAETER", 0):
            # Zwei gleiche offene: Welcher es ist, bleibt offen, die Ansage klingt zu Ende
            # Schon abgelehnt: Der Dienst braucht die Kennung, um die Ansage zu beenden
            abgelehnt = [_aufruf("toolu_c", "Bash", self.WERTE, -1),
                         self._ergebnis_vor("toolu_c", 60, is_error=True)]
            for eintraege, kennung in (([], ""), (zwei, ""), (abgelehnt, "toolu_c"),
                                       (zwei[:1], "toolu_a")):
                self.datei.write_text("".join(json.dumps(e) + "\n" for e in eintraege),
                                      encoding="utf-8")
                self.assertEqual(self.c.kennung_nachreichen(eingabe, self.start, ziel), kennung)
                self.assertEqual(ziel.exists(), bool(kennung))
                if kennung:
                    self.assertEqual(ziel.read_text(encoding="utf-8"), f"{kennung}\n")
        self.assertEqual(sorted(p.name for p in ziel.parent.iterdir() if "spaeter" in p.name),
                         ["spaeter-1"])

    def test_nachsuche_liest_nur_was_wuchs(self):
        # Bis zu 30 s alle 0,1 s zwei Megabyte zu lesen, kostete einen Kern
        uhr = iter(range(100))
        with mock.patch.object(self.c.time, "sleep"), \
                mock.patch.object(self.c.time, "monotonic", side_effect=lambda: next(uhr)), \
                mock.patch.object(self.c, "aufrufe_der_freigabe", return_value={}) as lesen:
            self.assertEqual(self._suche(START, warten=20), ("keiner", None))
        lesen.assert_called_once()

    def test_konstante_schaltet_ab(self):
        eingabe = {"tool_name": "AskUserQuestion", "tool_use_id": "toolu_1",
                   "transcript_path": str(self.datei)}
        self.assertTrue(self.c.ergebnis_optionen(self.c.ergebnis_der_frage(eingabe)))
        with mock.patch.object(self.c, "ERGEBNIS_BEOBACHTEN", False):
            self.assertEqual(self.c.ergebnis_der_frage(eingabe), {})
            self.assertEqual(self.c.ergebnis_spaeter(eingabe, self.start), {})
            self.assertEqual(self._suche(_aufruf("toolu_neu", "Bash", self.WERTE)),
                             ("keiner", None))

    def test_optionen_nur_mit_beiden_angaben(self):
        gut = {"id": "toolu_1", "datei": "/x/s.jsonl"}
        self.assertEqual(self.c.ergebnis_optionen(gut),
                         ["--bis-ergebnis", "toolu_1", "--transkript", "/x/s.jsonl"])
        spaeter = {"spaeter": "/x/k", "datei": "/x/s.jsonl", "ab": 5}
        self.assertEqual(self.c.ergebnis_optionen(spaeter),
                         ["--kennung-aus", "/x/k", "--transkript", "/x/s.jsonl",
                          "--ergebnis-ab", "5"])
        for falsch in (None, {}, "toolu_1", {"id": "toolu_1"}, {**gut, "datei": "s.jsonl"},
                       {**spaeter, "spaeter": "k"}, {**spaeter, "datei": None},
                       {**spaeter, "id": "--stopp"},
                       {**gut, "id": "--stopp"}, {**gut, "id": None}, {**gut, "datei": 3}):
            self.assertEqual(self.c.ergebnis_optionen(falsch), [], falsch)

    def test_nur_an_das_eigene_sprechen_sh(self):
        # Wie abloesen: Ein älteres sprechen.sh auf einem anderen Gerät bräche an der Option ab
        c, ergebnis = self.c, {"id": "toolu_1", "datei": "/x/s.jsonl", "nur_erfolg": True}
        auftrag = {"args": ["-v", "kollege"], "text": "Frage.", "quelle": "abc",
                   "ergebnis": ergebnis}
        gerufen, gerechnet = [], []

        def rechen_befehl(args):
            gerechnet.append(args)
            raise RuntimeError("Halt nach dem Aufbau des Befehls")

        with mock.patch.object(c, "aufrufen", side_effect=lambda a, t, *_: gerufen.append(a) or 0), \
                mock.patch.object(c, "rechen_befehl", side_effect=rechen_befehl), \
                mock.patch.object(c, "zustand_ordner", return_value=self.tmp), \
                mock.patch.object(c, "stumm_seit", return_value=None), \
                mock.patch.object(c, "geraete", return_value=["x"]), \
                mock.patch.object(c, "geraet_waehlen", side_effect=["hier", "macbook"]), \
                mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("SPRECHEN_ENTFERNT", None)
            c.abspielen(auftrag)
            with self.assertRaises(RuntimeError):
                c.abspielen(auftrag)
        self.assertEqual(gerufen, [["-v", "kollege", "--bis-ergebnis", "toolu_1", "--transkript",
                                    "/x/s.jsonl", "--nur-erfolg", "-"]])
        self.assertNotIn("--bis-ergebnis", gerechnet[0])
        with mock.patch.object(c, "wiedergabe_starten") as starten, \
                mock.patch.dict(os.environ, {"SPRECHEN_ENTFERNT": "mac"}):
            c.vertonen("Frage.", "kollege", "abc", ergebnis=ergebnis)
        self.assertNotIn("--bis-ergebnis", starten.call_args.args[0])
        self.assertEqual(starten.call_args.args[8], ergebnis)


class Hook(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="cc"))
        self.protokoll = self.tmp / "aufruf.txt"
        (self.tmp / "sprechen.sh").write_text(
            f'printf "%s\\n" "$*" > "{self.protokoll}"\ncat >> "{self.protokoll}"\n',
            encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def _env(self, env: dict | None = None) -> dict:
        # XDG_RUNTIME_DIR im Testordner: Die Modus-Dateien echter Sitzungen bleiben unberührt.
        # HOME ebenso: Das Stoppwort liest settings.json und beendet den Player, der die
        # Sperre unter ~/.cache hält
        return {"STIMMWERK_DIR": str(self.tmp), "PATH": "/usr/bin:/bin",
                "HOME": str(self.tmp), "XDG_RUNTIME_DIR": str(self.tmp / "run"), **(env or {})}

    def _lauf(self, ereignis: str, eingabe: dict, env: dict | None = None) -> tuple[int, str]:
        """Exit-Code und Aufruf von sprechen.sh. --abloesen trägt den Start des Hooks, der sich
        je Lauf ändert: Es fällt aus dem Aufruf heraus, sein Wert steht in self.abloesen
        (test_abloesen_je_ereignis)."""
        lauf = subprocess.run([sys.executable, str(SKRIPT), ereignis], input=json.dumps(eingabe),
                              text=True, capture_output=True, env=self._env(env))
        aufruf = self.protokoll.read_text(encoding="utf-8") if self.protokoll.exists() else ""
        teile = aufruf.split("\n", 1)
        kopf = teile[0].split(" ")
        self.abloesen = None
        if "--abloesen" in kopf:
            i = kopf.index("--abloesen")
            self.abloesen = int(kopf[i + 1])
            del kopf[i:i + 2]
            aufruf = "\n".join([" ".join(kopf), *teile[1:]])
        return lauf.returncode, ohne_kennung(aufruf)

    def test_stop_spricht_den_markierten_text(self):
        rc, aufruf = self._lauf("stop", {"last_assistant_message": "Text\n<!-- sprechen: Hallo. -->"})
        self.assertEqual(rc, 0)
        self.assertEqual(aufruf, "-v kollege -t 1.0 --lauter 8 -\nHallo.")

    def test_einstellungen_aus_der_umgebung(self):
        rc, aufruf = self._lauf("stop", {"last_assistant_message": "<!-- sprechen: Hallo. -->"},
                                {"SPRECHEN_STIMME": "dozent", "SPRECHEN_TEMPO": "1.2",
                                 "SPRECHEN_LAUTER": "12"})
        self.assertEqual(rc, 0)
        self.assertEqual(aufruf, "-v dozent -t 1.2 --lauter 12 -\nHallo.")

    def test_sprechen_aus_schaltet_jeden_hook_ab(self):
        # Ein Dienst wie ein Bot setzt SPRECHEN_AUS=1 und lädt trotzdem die Hooks des Nutzers
        aus = {"SPRECHEN_AUS": "1"}
        for ereignis, eingabe in (
                ("stop", {"last_assistant_message": "<!-- sprechen: Hallo. -->"}),
                ("notification", {"notification_type": "permission_prompt"}),
                ("start", {}),
                ("prompt", {"prompt": "Psst", "session_id": "abc"})):
            lauf = subprocess.run([sys.executable, str(SKRIPT), ereignis],
                                  input=json.dumps(eingabe), text=True, capture_output=True,
                                  env={"STIMMWERK_DIR": str(self.tmp),
                                       "PATH": "/usr/bin:/bin", "HOME": str(self.tmp), **aus})
            self.assertEqual((lauf.returncode, lauf.stdout), (0, ""), ereignis)
            self.assertFalse(self.protokoll.exists(), ereignis)
        # Nur "1" schaltet ab, wie bei SPRECHEN_UNTERBRECHEN
        rc, aufruf = self._lauf("stop", {"last_assistant_message": "<!-- sprechen: Hallo. -->"},
                                {"SPRECHEN_AUS": "0"})
        self.assertEqual((rc, aufruf), (0, "-v kollege -t 1.0 --lauter 8 -\nHallo."))

    def test_stop_ohne_marke_ruft_nichts_auf(self):
        rc, aufruf = self._lauf("stop", {"last_assistant_message": "Nur Text."})
        self.assertEqual(rc, 0)
        self.assertEqual(aufruf, "")

    def _prompt(self, text: str, env: dict | None = None) -> tuple[str, str]:
        lauf = subprocess.run([sys.executable, str(SKRIPT), "prompt"],
                              input=json.dumps({"prompt": text, "session_id": "abc"}),
                              text=True, capture_output=True, env=self._env(env))
        self.assertEqual(lauf.returncode, 0)
        aufruf = self.protokoll.read_text(encoding="utf-8") if self.protokoll.exists() else ""
        return aufruf, lauf.stdout

    def test_neue_eingabe_laesst_zu_ende_sprechen(self):
        self.assertEqual(self._prompt("Weiter"), ("", ""))

    def test_stoppwort_stoppt_die_eigene_sitzung_und_erreicht_claude_nicht(self):
        for wort in ("Psst.", "  still ", "RUHE!", "pst", "Pssst!", "Psssst..."):
            self.protokoll.unlink(missing_ok=True)
            aufruf, ausgabe = self._prompt(wort)
            # Läuft für die Sitzung hier nichts, darf der Dienst die laufende Ausgabe treffen
            self.assertEqual(aufruf, "--stopp --quelle abc --sonst-aktuell\n", wort)
            self.assertEqual(json.loads(ausgabe)["decision"], "block", wort)

    def test_stopp_und_saetze_sind_keine_stoppwoerter(self):
        # „Stopp“ soll Claude erreichen, etwa um eine laufende Arbeit anzuhalten
        for text in ("Stopp", "stop", "Psst, eine Frage noch", "still und leise"):
            self.assertEqual(self._prompt(text), ("", ""), text)

    def test_unterbrechen_wie_bis_0_6_1(self):
        aufruf, ausgabe = self._prompt("Weiter", {"SPRECHEN_UNTERBRECHEN": "1"})
        self.assertEqual(aufruf, "--stopp --quelle abc\n")
        self.assertEqual(ausgabe, "")

    def test_sitzung_und_projekt_beim_sprechen(self):
        rc, aufruf = self._lauf("stop", {"session_id": "abc", "cwd": "/x/projekte/notizen",
                                         "last_assistant_message": "<!-- sprechen: Hallo. -->"})
        self.assertEqual(rc, 0)
        self.assertEqual(aufruf, "-v kollege -t 1.0 --lauter 8 --quelle abc --ansage Aus Notizen. -\nHallo.")

    def _projekt(self, ordner: str, env: dict) -> str:
        rc, aufruf = self._lauf("stop", {"session_id": "abc", "cwd": f"/x/projekte/{ordner}",
                                         "last_assistant_message": "<!-- sprechen: Hallo. -->"},
                                env)
        self.assertEqual(rc, 0)
        return aufruf

    def test_eigene_stimme_je_projekt_mit_ansage(self):
        stimmen = {"SPRECHEN_STIMMEN": "Notizen=dozent andere=erzaehler"}
        self.assertEqual(self._projekt("notizen", stimmen),
                         "-v dozent -t 1.0 --lauter 8 --quelle abc --ansage Aus Notizen. -\nHallo.")
        # Ohne Paar gilt SPRECHEN_STIMME
        self.assertEqual(self._projekt("drittes", {**stimmen, "SPRECHEN_STIMME": "andacht"}),
                         "-v andacht -t 1.0 --lauter 8 --quelle abc --ansage Aus Drittes. -\nHallo.")

    def test_anderer_name_laesst_die_stimme_am_ordner(self):
        env = {"SPRECHEN_NAMEN": "notizen=Zettel", "SPRECHEN_STIMMEN": "notizen=dozent"}
        self.assertEqual(self._projekt("notizen", env),
                         "-v dozent -t 1.0 --lauter 8 --quelle abc --ansage Aus Zettel. -\nHallo.")

    def test_ansage_abschaltbar(self):
        env = {"SPRECHEN_STIMMEN": "notizen=dozent", "SPRECHEN_ANSAGE": "0"}
        self.assertEqual(self._projekt("notizen", env),
                         "-v dozent -t 1.0 --lauter 8 --quelle abc -\nHallo.")
        # Nur "0" schaltet ab
        self.assertIn("--ansage Aus Notizen.",
                      self._projekt("notizen", {"SPRECHEN_ANSAGE": "aus"}))

    def test_unbekannte_stimme_spricht_mit_der_vorgabe(self):
        # Der Dienst wiese die Stimme ab, und die Antwort bliebe stumm
        (self.tmp / "stimmen").mkdir()
        for name in ("kollege", "dozent"):
            (self.tmp / "stimmen" / f"{name}.wav").write_bytes(b"")
        aufruf = self._projekt("notizen", {"SPRECHEN_STIMMEN": "notizen=doznt kaputt"})
        self.assertTrue(aufruf.startswith("-v kollege "), aufruf)
        self.assertTrue(self._projekt("notizen", {"SPRECHEN_STIMMEN": "notizen=dozent"})
                        .startswith("-v dozent "))

    def test_private_stimme_je_projekt(self):
        # Der Sprechdienst kennt den privaten Ordner (qwen.stimmen), der Hook ebenso
        (self.tmp / "stimmen").mkdir()
        (self.tmp / "stimmen" / "kollege.wav").write_bytes(b"")
        privat = self.tmp / ".config" / "stimmwerk" / "stimmen"  # Vorgabe unter HOME
        privat.mkdir(parents=True)
        (privat / "erfunden.wav").write_bytes(b"")
        self.assertTrue(self._projekt("notizen", {"SPRECHEN_STIMMEN": "notizen=erfunden"})
                        .startswith("-v erfunden "))
        # $STIMMWERK_STIMMEN ersetzt den Ordner unter HOME
        anders = self.tmp / "anders"
        anders.mkdir()
        (anders / "zweite.wav").write_bytes(b"")
        env = {"SPRECHEN_STIMMEN": "notizen=zweite", "STIMMWERK_STIMMEN": str(anders)}
        self.assertTrue(self._projekt("notizen", env).startswith("-v zweite "))
        env["SPRECHEN_STIMMEN"] = "notizen=erfunden"
        self.assertTrue(self._projekt("notizen", env).startswith("-v kollege "))

    def test_fernbetrieb_prueft_die_stimme_nicht_hier(self):
        # Eine eigene Stimme liegt womöglich nur auf dem Mac, der rechnet
        from claude_sprechen import projekt_stimme
        (self.tmp / "stimmen").mkdir()
        (self.tmp / "stimmen" / "kollege.wav").write_bytes(b"")
        env = self._env({"SPRECHEN_STIMMEN": "notizen=eigene", "CLAUDE_PROJECT_DIR": "/x/notizen"})
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(projekt_stimme({}), "kollege")
            os.environ["SPRECHEN_ENTFERNT"] = "mac"
            self.assertEqual(projekt_stimme({}), "eigene")

    def test_marke_waehlt_eine_stimme_des_projekts(self):
        # Mehrere Stimmen je Projekt: die erste spricht, die Marke wählt eine der übrigen
        env = {"SPRECHEN_STIMMEN": "notizen=dozent,erzaehler", "SPRECHEN_ANSAGE": "0"}

        def stop(ordner: str, marke: str) -> str:
            self.protokoll.unlink(missing_ok=True)
            rc, aufruf = self._lauf("stop", {"session_id": "abc", "cwd": f"/x/projekte/{ordner}",
                                             "last_assistant_message": f"Text\n{marke}"}, env)
            self.assertEqual(rc, 0)
            return aufruf

        self.assertEqual(stop("notizen", "<!-- sprechen: Hallo. -->"),
                         "-v dozent -t 1.0 --lauter 8 --quelle abc -\nHallo.")
        self.assertEqual(stop("notizen", "<!-- sprechen erzaehler: Hallo. -->"),
                         "-v erzaehler -t 1.0 --lauter 8 --quelle abc -\nHallo.")
        # Nicht in der Liste des Projekts: die erste
        self.assertTrue(stop("notizen", "<!-- sprechen andacht: Hallo. -->")
                        .startswith("-v dozent "))
        # Ein anderes Projekt zieht keine Stimme aus der Marke
        self.assertTrue(stop("drittes", "<!-- sprechen erzaehler: Hallo. -->")
                        .startswith("-v kollege "))

    def test_marke_vor_rueckfrage_waehlt_die_stimme(self):
        # Vor einer Rückfrage spricht der Notification-Hook die Marke aus dem Transkript
        self.protokoll.unlink(missing_ok=True)
        rc, aufruf = self._lauf("notification", {
            "session_id": "abc", "cwd": "/x/projekte/notizen",
            "notification_type": "permission_prompt",
            "message": "Claude needs your permission to use AskUserQuestion",
            "transcript_path": self._transkript(
                START, self._claude("Fertig.\n<!-- sprechen erzaehler: Darf ich? -->"))},
            {"SPRECHEN_STIMMEN": "notizen=dozent,erzaehler"})
        self.assertEqual(rc, 0)
        self.assertTrue(aufruf.startswith("-v erzaehler "), aufruf)

    def test_falsches_ereignis_sperrt_keine_eingabe(self):
        # Exit 2 bei UserPromptSubmit verwirft die Eingabe; argparse endet bei einem
        # falschen Argument genau so
        for argumente in ([], ["Stop"], ["prompt", "zuviel"]):
            lauf = subprocess.run([sys.executable, str(SKRIPT), *argumente], input="{}",
                                  text=True, capture_output=True,
                                  env={"STIMMWERK_DIR": str(self.tmp), "PATH": "/usr/bin:/bin",
                                       "HOME": str(self.tmp)})
            self.assertEqual(lauf.returncode, 0, argumente)

    def test_kaputte_eingabe_bricht_nicht_ab(self):
        lauf = subprocess.run([sys.executable, str(SKRIPT), "stop"], input="[1, 2]", text=True,
                              capture_output=True,
                              env={"STIMMWERK_DIR": str(self.tmp), "PATH": "/usr/bin:/bin",
                                   "HOME": str(self.tmp)})
        self.assertEqual(lauf.returncode, 0)

    # --- notification: fester Satz, wenn Claude wartet und der Modus an ist ---------------

    def _transkript(self, *eintraege: dict) -> str:
        datei = self.tmp / "sitzung.jsonl"
        # Ein halbes Emoji steht wie bei Claude Code als \ud83d da
        datei.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in eintraege),
                         encoding="utf-8", errors="backslashreplace")
        return str(datei)

    @staticmethod
    def _command(argumente: str = "") -> dict:
        text = "<command-message>sprechen</command-message>\n<command-name>/sprechen</command-name>"
        if argumente:
            text += f"\n<command-args>{argumente}</command-args>"
        return {"type": "user", "message": {"role": "user", "content": text}}

    def _hinweis(self, *eintraege: dict, typ: str = "permission_prompt") -> str:
        rc, aufruf = self._lauf("notification", {
            "session_id": "abc", "hook_event_name": "Notification", "notification_type": typ,
            "message": "Claude needs your permission",
            "transcript_path": self._transkript(*eintraege)})
        self.assertEqual(rc, 0)
        return aufruf

    def test_freigabe_spricht_festen_satz(self):
        # Mit Vorrang: Wer auf eine Antwort wartet, kommt vor wartende Antworten anderer Sitzungen
        self.assertEqual(self._hinweis(START),
                         "-v kollege -t 1.0 --lauter 8 --quelle abc --vorrang --fest Claude wartet "
                         "auf deine Freigabe. -\nClaude wartet auf deine Freigabe.")

    def test_vorrang_nur_mit_festem_satz(self):
        # Hat frage schon angesagt, spricht notification nur noch die Marke: eine gewöhnliche
        # Antwort, ohne Vorrang. stop und abbruch nie
        self._start("abc", "startup")
        frage = self._lauf("frage", {"session_id": "abc", "tool_name": "AskUserQuestion",
                                     "tool_input": FARBE})[1]
        self.assertIn(" --vorrang -\n", frage)
        self.protokoll.unlink(missing_ok=True)
        eingabe = {"type": "user", "message": {"role": "user", "content": "Weiter"}}
        hinweis = self._hinweis(START, eingabe, self._claude("<!-- sprechen: Erst das hier. -->"))
        self.assertEqual(hinweis, "-v kollege -t 1.0 --lauter 8 --quelle abc -\nErst das hier.")
        self.assertNotIn("--vorrang", self._stop("<!-- sprechen: Fertig. -->"))
        self.assertNotIn("--vorrang", self._abbruch("abc", "server_error"))

    def test_kein_vorrang_im_weg_ueber_liefern(self):
        # Fernbetrieb und Gerätewahl auf ein anderes Gerät: Dort ordnen die Sperren, und ein
        # älteres sprechen.sh auf dem rechnenden Rechner kennte die Option nicht
        import claude_sprechen
        with mock.patch.object(claude_sprechen, "wiedergabe_starten") as starten, \
                mock.patch.dict(os.environ, {"SPRECHEN_ENTFERNT": "mac"}):
            claude_sprechen.vertonen("Frage.", "kollege", "abc", vorrang=True)
        args = starten.call_args.args
        self.assertNotIn("--vorrang", args[0])
        self.assertTrue(args[4])  # vorrang, für den Zweig hier in abspielen
        gerufen = []
        with mock.patch.object(claude_sprechen, "aufrufen",
                               side_effect=lambda a, t, *_: gerufen.append(a) or 0), \
                mock.patch.object(claude_sprechen, "geraete", return_value=["hier"]), \
                mock.patch.object(claude_sprechen, "geraet_waehlen", return_value="hier"), \
                mock.patch.object(claude_sprechen, "zustand_ordner", return_value=self.tmp), \
                mock.patch.object(claude_sprechen, "stumm_seit", return_value=None), \
                mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("SPRECHEN_ENTFERNT", None)
            claude_sprechen.abspielen({"args": ["-v", "kollege"], "text": "Frage.",
                                       "quelle": "abc", "vorrang": True})
        self.assertEqual(gerufen, [["-v", "kollege", "--vorrang", "-"]])

    def test_abloesen_je_ereignis(self):
        # Stop, frage, freigabe und abbruch lösen ältere Rückfragen und Freigaben derselben
        # Sitzung ab, mit dem Start des Hooks; notification nicht (sie trägt die Marke einer
        # offenen Rückfrage), und ohne Sitzung nichts
        self._start("abc", "startup")
        vorher = time.time_ns() // 1_000_000
        werte = {}
        self._warten("frage", "AskUserQuestion", FARBE)
        werte["frage"] = self.abloesen
        self._warten("freigabe", "Bash", {"command": "ls", "description": "Dateien zeigen"})
        werte["freigabe"] = self.abloesen
        self._stop("<!-- sprechen: Fertig. -->")
        werte["stop"] = self.abloesen
        self._abbruch("abc", "server_error")
        werte["abbruch"] = self.abloesen
        nachher = time.time_ns() // 1_000_000
        for ereignis, wert in werte.items():
            self.assertIsNotNone(wert, ereignis)
            self.assertTrue(vorher <= wert <= nachher, ereignis)
        self.assertLess(werte["frage"], werte["freigabe"])
        self.protokoll.unlink(missing_ok=True)
        eingabe = {"type": "user", "message": {"role": "user", "content": "Weiter"}}
        self.assertTrue(self._hinweis(START, eingabe,
                                      self._claude("<!-- sprechen: Erst das hier. -->")))
        self.assertIsNone(self.abloesen)
        self.protokoll.unlink(missing_ok=True)
        rc, aufruf = self._lauf("stop", {"last_assistant_message": "<!-- sprechen: Hallo. -->"})
        self.assertEqual((rc, aufruf), (0, "-v kollege -t 1.0 --lauter 8 -\nHallo."))
        self.assertIsNone(self.abloesen)

    def test_abloesen_nur_an_das_eigene_sprechen_sh(self):
        # Wie vorrang: nie über --liefern, ein älteres sprechen.sh dort bräche an der Option ab
        import claude_sprechen
        with mock.patch.object(claude_sprechen, "wiedergabe_starten") as starten, \
                mock.patch.dict(os.environ, {"SPRECHEN_ENTFERNT": "mac"}):
            claude_sprechen.vertonen("Fertig.", "kollege", "abc", abloesen=123)
        args = starten.call_args.args
        self.assertNotIn("--abloesen", args[0])
        self.assertEqual(args[6], 123)  # für den Zweig hier in abspielen
        gerufen = []

        def aufrufen(a, t, *_):
            gerufen.append(a)
            return 0

        with mock.patch.object(claude_sprechen, "aufrufen", side_effect=aufrufen), \
                mock.patch.object(claude_sprechen, "geraete", return_value=["hier"]), \
                mock.patch.object(claude_sprechen, "geraet_waehlen", return_value="hier"), \
                mock.patch.object(claude_sprechen, "zustand_ordner", return_value=self.tmp), \
                mock.patch.object(claude_sprechen, "stumm_seit", return_value=None), \
                mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("SPRECHEN_ENTFERNT", None)
            for wert in (123, 0, True, "123", None):
                claude_sprechen.abspielen({"args": ["-v", "kollege"], "text": "Fertig.",
                                           "quelle": "abc", "abloesen": wert})
            claude_sprechen.abspielen({"args": [], "text": "Frei?", "quelle": "abc",
                                       "abloesen": 5, "subagent": True})
        self.assertEqual(gerufen, [["-v", "kollege", "--abloesen", "123", "-"]]
                         + [["-v", "kollege", "-"]] * 4
                         + [["--abloesen", "5", "--subagent", "-"]])
        # Ein anderes Gerät spielt: Der Ton kommt über --liefern, ohne die Option
        gerechnet = []

        def rechen_befehl(a):
            gerechnet.append(a)
            raise RuntimeError("Halt nach dem Aufbau des Befehls")

        with mock.patch.object(claude_sprechen, "rechen_befehl", side_effect=rechen_befehl), \
                mock.patch.object(claude_sprechen, "geraete", return_value=["macbook"]), \
                mock.patch.object(claude_sprechen, "geraet_waehlen", return_value="macbook"), \
                mock.patch.object(claude_sprechen, "zustand_ordner", return_value=self.tmp), \
                mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("SPRECHEN_ENTFERNT", None)
            with self.assertRaises(RuntimeError):
                claude_sprechen.abspielen({"args": ["-v", "kollege"], "text": "Fertig.",
                                           "quelle": "abc", "abloesen": 123})
        self.assertEqual(len(gerechnet), 1)
        self.assertNotIn("--abloesen", gerechnet[0])
        # Direkt (ohne Gerätewahl und Fernbetrieb), nur mit Quelle
        gerufen.clear()
        with mock.patch.object(claude_sprechen, "aufrufen", side_effect=aufrufen), \
                mock.patch.object(claude_sprechen, "geraete", return_value=[]), \
                mock.patch.object(claude_sprechen, "stumm_seit", return_value=None), \
                mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("SPRECHEN_ENTFERNT", None)
            claude_sprechen.vertonen("Fertig.", "kollege", "abc", abloesen=123)
            claude_sprechen.vertonen("Fertig.", "kollege", "", abloesen=123)
        self.assertIn(["--abloesen", "123"], [a[i:i + 2] for a in gerufen[:1]
                                             for i in range(len(a))])
        self.assertNotIn("--abloesen", gerufen[1])

    def test_fester_teil(self):
        import claude_sprechen as c
        satz = "Claude wartet auf deine Freigabe für einen Befehl"
        for text, fest in (
                ("Claude wartet auf deine Freigabe.", "Claude wartet auf deine Freigabe."),
                (f"Ich lösche gleich. {satz}.", f"{satz}."),
                (f"{satz}: Dateien auflisten.", f"{satz}:"),
                (f"Erst das. {satz}: Dateien auflisten.", f"{satz}:"),
                ("Claude wartet auf deine Freigabe: Etwas tun.",
                 "Claude wartet auf deine Freigabe:"),
                ("Claude fragt: Welche Farbe?", ""),
                ("Fertig, die Antwort steht im Text.", "Fertig, die Antwort steht im Text."),
                ("Ganz normale Antwort.", "")):
            self.assertEqual(c.fester_teil(text), fest, text)
        self.assertEqual(len(c.feste_saetze()), 17)
        self.assertEqual(len(c.freigabe_anfaenge()), 8)

    def test_fest_nur_an_das_eigene_sprechen_sh(self):
        # Wie vorrang: ein älteres sprechen.sh auf dem rechnenden Rechner bräche an --fest ab
        import claude_sprechen
        fest = ["--fest", "Teil."]
        gerufen = []
        with mock.patch.object(claude_sprechen, "aufrufen",
                               side_effect=lambda a, t, *_: gerufen.append(a) or 0), \
                mock.patch.object(claude_sprechen, "geraete", return_value=[]), \
                mock.patch.object(claude_sprechen, "stumm_seit", return_value=None), \
                mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("SPRECHEN_ENTFERNT", None)
            claude_sprechen.vertonen("Text Teil.", "kollege", "", fest="Teil.")
        self.assertEqual(gerufen[0][-3:], [*fest, "-"])
        gerufen.clear()
        with mock.patch.object(claude_sprechen, "aufrufen",
                               side_effect=lambda a, t, *_: gerufen.append(a) or 0), \
                mock.patch.object(claude_sprechen, "geraete", return_value=["hier"]), \
                mock.patch.object(claude_sprechen, "geraet_waehlen", return_value="hier"), \
                mock.patch.object(claude_sprechen, "zustand_ordner", return_value=self.tmp), \
                mock.patch.object(claude_sprechen, "stumm_seit", return_value=None), \
                mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("SPRECHEN_ENTFERNT", None)
            claude_sprechen.abspielen({"args": ["-v", "kollege"], "text": "Text Teil.",
                                       "quelle": "abc", "fest": "Teil."})
        self.assertEqual(gerufen, [["-v", "kollege", *fest, "-"]])
        # abspielen ohne Gerätewahl liefert über rechen_befehl: lokal mit, über ssh ohne
        befehle = []
        for entfernt in ("", "mac"):
            with mock.patch.object(claude_sprechen, "rechen_befehl",
                                   side_effect=lambda a: befehle.append(a) or ["false"]), \
                    mock.patch.object(claude_sprechen, "geraete", return_value=[]), \
                    mock.patch.object(claude_sprechen, "zustand_ordner", return_value=self.tmp), \
                    mock.patch.object(claude_sprechen, "stumm_seit", return_value=None), \
                    mock.patch.object(claude_sprechen, "player_befehl", return_value=["true"]), \
                    mock.patch.object(claude_sprechen, "player_sperre",
                                      return_value=self.tmp / "player.lock"), \
                    mock.patch.dict(os.environ, {"SPRECHEN_ENTFERNT": entfernt}):
                if not entfernt:
                    os.environ.pop("SPRECHEN_ENTFERNT")
                claude_sprechen.abspielen({"args": ["-v", "kollege"], "text": "Text Teil.",
                                           "quelle": "abc", "fest": "Teil."})
        self.assertIn("--fest", befehle[0])
        self.assertNotIn("--fest", befehle[1])

    def test_rueckfrage_von_claude(self):
        # So kam AskUserQuestion am 27.11.2026 in T3 Code an
        rc, aufruf = self._lauf("notification", {
            "session_id": "abc", "notification_type": "permission_prompt",
            "message": "Claude needs your permission to use AskUserQuestion",
            "transcript_path": self._transkript(START)})
        self.assertEqual(rc, 0)
        self.assertTrue(aufruf.endswith("Claude hat eine Frage an dich."), aufruf)

    @staticmethod
    def _claude(text: str) -> dict:
        return {"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "text", "text": text},
            {"type": "tool_use", "name": "AskUserQuestion", "input": {}}]}}

    def _rueckfrage(self, *eintraege: dict) -> str:
        self.protokoll.unlink(missing_ok=True)
        rc, aufruf = self._lauf("notification", {
            "session_id": "abc", "notification_type": "permission_prompt",
            "message": "Claude needs your permission to use AskUserQuestion",
            "transcript_path": self._transkript(*eintraege)})
        self.assertEqual(rc, 0)
        return aufruf

    def _stop(self, antwort: str) -> str:
        self.protokoll.unlink(missing_ok=True)
        rc, aufruf = self._lauf("stop", {"session_id": "abc", "last_assistant_message": antwort})
        self.assertEqual(rc, 0)
        return aufruf

    def test_rueckfrage_spricht_zuerst_die_marke_davor(self):
        # Beobachtet am 28.11.2026: Antwort samt Marke, danach AskUserQuestion. Der Zug endet
        # erst nach der Antwort des Nutzers, und es klang nur der feste Satz
        frage = "Fertig. <!-- sprechen: Version null Komma fünfzehn ist draußen. Darf ich posten? -->"
        eingabe = {"type": "user", "message": {"role": "user", "content": "Weiter"}}
        aufruf = self._rueckfrage(START, eingabe, self._claude(frage))
        self.assertTrue(aufruf.endswith("Version null Komma fünfzehn ist draußen. Darf ich posten? "
                                        "Claude hat eine Frage an dich."), aufruf)
        # Ein zweiter Hinweis im selben Zug wiederholt die Marke nicht
        aufruf = self._rueckfrage(START, eingabe, self._claude(frage))
        self.assertTrue(aufruf.endswith("\nClaude hat eine Frage an dich."), aufruf)
        # Kommt danach kein neuer Text, schweigt der Stop-Hook, auch ohne Ersatzsatz
        self.assertEqual(self._stop(frage), "")
        # Die nächste Antwort mit Marke spricht er wieder, auch wenn sie gleich lautet
        self.assertTrue(self._stop(frage).endswith("Darf ich posten?"))
        self.assertTrue(self._stop("Danke. <!-- sprechen: Ist gepostet. -->")
                        .endswith("Ist gepostet."))

    def test_marke_aus_einem_frueheren_zug_zaehlt_nicht(self):
        # Die Eingabe des Nutzers trennt die Züge; die Antwort auf die Rückfrage ist ein
        # Werkzeugergebnis und trennt nicht
        alt = self._claude("<!-- sprechen: Alte Antwort. -->")
        eingabe = {"type": "user", "message": {"role": "user", "content": "Weiter"}}
        ohne = {"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "tool_use", "name": "AskUserQuestion", "input": {}}]}}
        self.assertTrue(self._rueckfrage(START, alt, eingabe, ohne)
                        .endswith("\nClaude hat eine Frage an dich."))
        ergebnis = {"type": "user", "message": {"role": "user", "content": [
            {"type": "tool_result", "content": "Antwort: Ja"}]}}
        aufruf = self._rueckfrage(START, eingabe, self._claude("<!-- sprechen: Erste Frage? -->"),
                                  ergebnis, ohne)
        self.assertTrue(aufruf.endswith("\nErste Frage? Claude hat eine Frage an dich."), aufruf)

    def test_gleiche_marke_im_naechsten_zug_klingt_wieder(self):
        # Der Stop-Hook sprach sie im Zug davor; die neue Eingabe löscht den Vermerk
        frage = "<!-- sprechen: Soll ich weitermachen? -->"
        self.assertTrue(self._stop(frage).endswith("Soll ich weitermachen?"))
        self.assertEqual(self._lauf("prompt", {"session_id": "abc", "prompt": "Ja"})[0], 0)
        eingabe = {"type": "user", "message": {"role": "user", "content": "Ja"}}
        self.assertTrue(self._rueckfrage(START, eingabe, self._claude(frage))
                        .endswith("\nSoll ich weitermachen? Claude hat eine Frage an dich."))

    def test_zeilentrenner_im_text_hebt_die_grenze_nicht_auf(self):
        # JSON lässt U+2028 unmaskiert; die Eingabe bleibt ein Eintrag und trennt die Züge
        alt = self._claude("<!-- sprechen: Alte Antwort. -->")
        eingabe = {"type": "user", "message": {"role": "user", "content": "Eins Zwei"}}
        ohne = {"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "tool_use", "name": "AskUserQuestion", "input": {}}]}}
        self.assertTrue(self._rueckfrage(START, alt, eingabe, ohne)
                        .endswith("\nClaude hat eine Frage an dich."))

    def test_freigabe_spricht_eine_offene_marke_ebenso(self):
        eingabe = {"type": "user", "message": {"role": "user", "content": "Mach"}}
        aufruf = self._hinweis(START, eingabe, self._claude("<!-- sprechen: Ich lösche jetzt. -->"))
        self.assertTrue(aufruf.endswith("\nIch lösche jetzt. Claude wartet auf deine Freigabe."),
                        aufruf)

    def test_ohne_gespraechsmodus_keine_marke(self):
        aufruf = self._rueckfrage({"type": "user", "message": {"content": "Hallo"}},
                                  self._claude("<!-- sprechen: Frage? -->"))
        self.assertEqual(aufruf, "")

    def test_mcp_formular_spricht_eingabe(self):
        self.assertTrue(self._hinweis(self._command(), typ="elicitation_dialog")
                        .endswith("Claude wartet auf deine Eingabe."))

    def test_aus_und_datei_bleiben_stumm(self):
        for argument in ("aus", "datei", " AUS ", "aus.", "Datei!"):
            self.protokoll.unlink(missing_ok=True)
            self.assertEqual(self._hinweis(START, self._command(argument)), "", argument)

    def test_der_letzte_aufruf_zaehlt(self):
        self.assertNotEqual(self._hinweis(START, self._command("aus"), self._command()), "")
        self.protokoll.unlink(missing_ok=True)
        # Steht der Kontext des SessionStart-Hooks nach dem Aufruf, gilt wieder an
        self.assertNotEqual(self._hinweis(self._command("aus"), START), "")

    def test_ohne_gespraechsmodus_stumm(self):
        self.assertEqual(self._hinweis({"type": "user", "message": {"content": "Hallo"}}), "")

    def test_zitat_in_einem_werkzeugergebnis_zaehlt_nicht(self):
        zitat = {"type": "user", "message": {"content": [
            {"type": "tool_result", "content": self._command("aus")["message"]["content"]}]}}
        self.assertNotEqual(self._hinweis(START, zitat), "")

    def test_leerlauf_hinweis_bleibt_stumm(self):
        # idle_prompt kommt nach jeder gesprochenen Antwort; ein Satz dazu wäre doppelt
        self.assertEqual(self._hinweis(START, typ="idle_prompt"), "")

    def test_fehlendes_transkript_bricht_nicht_ab(self):
        for eingabe in ({"notification_type": "permission_prompt",
                         "transcript_path": str(self.tmp / "fehlt.jsonl")},
                        {"notification_type": "permission_prompt", "transcript_path": "a\x00b"},
                        {"notification_type": "permission_prompt"}, {}):
            rc, aufruf = self._lauf("notification", eingabe)
            self.assertEqual((rc, aufruf), (0, ""), eingabe)

    # --- frage und freigabe: Rückfrage und Freigabe sofort ansagen ------------------------

    def _warten(self, ereignis: str, werkzeug: str, werte: dict, *eintraege: dict,
                aufruf_da: bool = True, **weitere) -> str:
        """frage oder freigabe; aufruf_da: Der Werkzeugaufruf steht schon im Transkript, sonst
        wartet frage TRANSKRIPT_WARTEN und freigabe FREIGABE_WARTEN Sekunden auf ihn. Die
        Optionen des Aufrufs stehen
        danach in self.optionen."""
        self.protokoll.unlink(missing_ok=True)
        aufruf = _aufruf("toolu_1", werkzeug, werte)
        eintraege = (*(eintraege or (START,)), *((aufruf,) if aufruf_da else ()))
        # Wie Claude Code: Eine Freigabe trägt keine tool_use_id
        kennung = {"tool_use_id": "toolu_1"} if ereignis == "frage" else {}
        rc, aufruf = self._lauf(ereignis, {
            "session_id": "abc", "tool_name": werkzeug, "tool_input": werte, **kennung,
            "transcript_path": self._transkript(*eintraege), **weitere})
        self.assertEqual(rc, 0)
        self.optionen, _, text = aufruf.partition("\n")
        return text  # nur der gesprochene Text

    def test_rueckfrage_nennt_dem_dienst_ihren_aufruf(self):
        beobachten = f"--bis-ergebnis toolu_1 --transkript {self.tmp / 'sitzung.jsonl'}"
        self._warten("frage", "AskUserQuestion", FARBE)
        self.assertIn(f" {beobachten} ", self.optionen)
        self.assertNotIn("--nur-erfolg", self.optionen)
        # T3 Code beendet einen Plan sofort mit einem Fehler
        self._warten("frage", "ExitPlanMode", {"plan": "Bauen"})
        self.assertIn(f" {beobachten} --nur-erfolg ", self.optionen)
        # Ohne Transkript klingt sie wie bisher
        self._warten("frage", "AskUserQuestion", FARBE, transcript_path="")
        self.assertNotIn("--bis-ergebnis", self.optionen)
        self._stop("<!-- sprechen: Fertig. -->")
        self.assertNotIn("--bis-ergebnis", self.protokoll.read_text(encoding="utf-8"))

    def test_freigabe_nennt_dem_dienst_ihren_aufruf(self):
        werte = {"command": "ls", "description": "Dateien auflisten"}
        self._warten("freigabe", "Bash", werte)
        # Ein Ergebnis von vor dem Start des Hooks gehört zu einem früheren gleichen Befehl
        self.assertIn(f" --bis-ergebnis toolu_1 --transkript {self.tmp / 'sitzung.jsonl'} "
                      f"--ergebnis-ab {self.abloesen} ", self.optionen)
        self.assertNotIn("--subagent", self.optionen)
        # Aus einem Subagenten: der Aufruf in dessen Transkript, nicht ein gleicher im Hauptfaden
        ordner = self.tmp / "sitzung" / "subagents"
        ordner.mkdir(parents=True)
        datei = ordner / "agent-a1.jsonl"
        datei.write_text(json.dumps(_aufruf("toolu_sub", "Bash", werte)) + "\n", encoding="utf-8")
        self._warten("freigabe", "Bash", werte, agent_id="a1")
        self.assertIn(f" --bis-ergebnis toolu_sub --transkript {datei} ", self.optionen)
        # Der Dienst verschont sie, wenn der Hauptfaden fertig wird
        self.assertIn(" --subagent ", self.optionen)

    def test_freigabe_nach_einer_marke_klingt_zu_ende(self):
        # Die Marke ist dort oft eine fertige Antwort, und Stop spricht sie nicht noch einmal
        eingabe = {"type": "user", "message": {"role": "user", "content": "Weiter"}}
        marke = {"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "text", "text": "<!-- sprechen: Zwei Wege. -->"}]}}
        text = self._warten("freigabe", "Bash", {"command": "ls"}, START, eingabe, marke)
        self.assertTrue(text.startswith("Zwei Wege. Claude wartet"), text)
        self.assertNotIn("--bis-ergebnis", self.optionen)
        # Der Aufruf ist trotzdem vergeben, die nächste Freigabe bekommt ihn nicht
        [vermerk] = (self.tmp / "run" / "stimmwerk" / "freigaben").iterdir()
        self.assertEqual(vermerk.name, hashlib.sha256(b"toolu_1").hexdigest()[:16])
        # Bei einer Rückfrage verstummt der Satz davor mit (entschieden 23.12.2026)
        self._lauf("prompt", {"session_id": "abc", "prompt": "Weiter"})
        text = self._warten("frage", "AskUserQuestion", FARBE, START, eingabe, marke)
        self.assertTrue(text.startswith("Zwei Wege. Claude fragt"), text)
        self.assertIn("--bis-ergebnis", self.optionen)

    def test_marke_noch_nicht_im_transkript_klingt_mit_der_notification(self):
        # Am 02.12.2026 stand der Text vor der Rückfrage beim Aufruf von PreToolUse noch nicht
        # auf der Platte. frage wartet, spricht ohne Marke; Notification holt sie nach
        eingabe = {"type": "user", "message": {"role": "user", "content": "Weiter"}}
        beginn = time.monotonic()
        self.assertEqual(self._warten("frage", "AskUserQuestion", FARBE, START, eingabe,
                                      aufruf_da=False),
                         "Claude fragt: Welche Farbe? Erstens: Rot, empfohlen. Zweitens: Blau.")
        self.assertGreaterEqual(time.monotonic() - beginn, 3)
        marke = {"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "text", "text": "<!-- sprechen: Zwei Wege. -->"}]}}
        self.assertTrue(self._rueckfrage(START, eingabe, marke).endswith("\nZwei Wege."))
        # Danach schweigt der Stop-Hook, und ohne neue Marke schweigt Notification ganz
        self.assertEqual(self._stop("<!-- sprechen: Zwei Wege. -->"), "")
        self.assertEqual(self._rueckfrage(START, eingabe, marke), "")

    def test_frage_wartet_auf_den_aufruf_im_transkript(self):
        # Steht der Aufruf da, steht auch der Text davor: keine Wartezeit
        eingabe = {"type": "user", "message": {"role": "user", "content": "Weiter"}}
        marke = {"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "text", "text": "<!-- sprechen: Zwei Wege. -->"}]}}
        beginn = time.monotonic()
        self.assertTrue(self._warten("frage", "AskUserQuestion", FARBE, START, eingabe, marke)
                        .startswith("Zwei Wege. Claude fragt:"))
        self.assertLess(time.monotonic() - beginn, 2.5)

    def test_halbes_emoji_macht_nichts_stumm(self):
        # Ein einzelnes Surrogat lässt sich nicht als UTF-8 schreiben: Der Hook endete mit
        # Traceback. Ein ganzes Emoji besteht im JSON aus zwei und bleibt
        halb, ganz = "\ud83d", "\U0001f600"
        rc, aufruf = self._lauf("stop", {"last_assistant_message":
            f"Text {halb}\n<!-- sprechen: Der Test {halb} ist fertig {ganz}. -->"})
        self.assertEqual((rc, aufruf.split("\n", 1)[1]), (0, f"Der Test ist fertig {ganz}."))
        rc, _ = self._lauf("prompt", {"session_id": "abc", "prompt": f"Psst {halb}"})
        self.assertEqual(rc, 0)
        # Aus dem Transkript, und in der Frage selbst
        marke = {"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "text", "text": f"<!-- sprechen: Zwei {halb} Wege. -->"}]}}
        werte = json.loads(json.dumps(FARBE))
        werte["questions"][0]["question"] = f"Welche {halb}Farbe?"
        eingabe = {"type": "user", "message": {"role": "user", "content": "Weiter"}}
        self.assertEqual(self._warten("frage", "AskUserQuestion", werte, START, eingabe, marke),
                         "Zwei Wege. Claude fragt: Welche Farbe? Erstens: Rot, empfohlen. "
                         "Zweitens: Blau.")

    def test_halbes_emoji_im_aufruf_wird_im_transkript_gefunden(self):
        # Hook-Eingabe und Transkript verlieren es beide, sonst passten sie nicht mehr zusammen
        import claude_sprechen
        befehl = {"command": "echo \ud83d", "liste": ["\ude00"]}
        zeit = datetime.datetime.now(datetime.timezone.utc)
        pfad = self.tmp / "t.jsonl"
        pfad.write_text(json.dumps({
            "type": "assistant", "timestamp": zeit.isoformat(),
            "message": {"content": [{"type": "tool_use", "id": "toolu_1", "name": "Bash",
                                     "input": befehl}]}}) + "\n", encoding="utf-8")
        eingabe = claude_sprechen.json_lesen(
            json.dumps({"tool_name": "Bash", "tool_input": befehl}))
        self.assertEqual(eingabe["tool_input"], {"command": "echo ", "liste": [""]})
        self.assertTrue(claude_sprechen.werkzeug_im_zug(str(pfad), eingabe))
        self.assertEqual(list(claude_sprechen.aufrufe_der_freigabe(
            pfad, eingabe, int(zeit.timestamp() * 1000))), ["toolu_1"])

    def test_frage_mit_nummerierten_optionen(self):
        self.assertEqual(self._warten("frage", "AskUserQuestion", FARBE),
                         "Claude fragt: Welche Farbe? Erstens: Rot, empfohlen. Zweitens: Blau.")

    def test_frage_mehrfachauswahl_und_weitere_fragen(self):
        werte = json.loads(json.dumps(FARBE))
        werte["questions"][0]["multiSelect"] = True
        werte["questions"] += [{"question": "Und die Form?", "options": []}] * 2
        self.assertEqual(self._warten("frage", "AskUserQuestion", werte),
                         "Claude fragt: Welche Farbe? Erstens: Rot, empfohlen. Zweitens: Blau. "
                         "Mehrere sind möglich. Dazu kommen zwei weitere Fragen im Fenster.")

    def test_lange_frage_nennt_ihr_thema(self):
        # Bis FRAGE_GANZ_MAX Zeichen klingt die Frage ganz, darüber nur das Feld header; die
        # Kennzeichen (SC) und (MC) klingen nie mit und zählen nicht zur Länge
        werte = json.loads(json.dumps(FARBE))
        grenze = FRAGE_GANZ_MAX
        werte["questions"][0]["question"] = "x" * (grenze - 1) + "? (SC)"
        self.assertEqual(self._warten("frage", "AskUserQuestion", werte),
                         f"Claude fragt: {'x' * (grenze - 1)}? Erstens: Rot, empfohlen. "
                         "Zweitens: Blau.")
        werte["questions"][0]["question"] = "x" * grenze + "? (MC)"
        werte["questions"][0]["multiSelect"] = True
        self.assertEqual(self._warten("frage", "AskUserQuestion", werte),
                         "Claude fragt zu Farbe. Erstens: Rot, empfohlen. Zweitens: Blau. "
                         "Mehrere sind möglich.")

    def test_lange_frage_ohne_thema(self):
        werte = json.loads(json.dumps(FARBE))
        werte["questions"][0]["question"] = "Lang " * 30
        del werte["questions"][0]["header"]
        self.assertEqual(self._warten("frage", "AskUserQuestion", werte),
                         "Claude hat eine Frage an dich. Erstens: Rot, empfohlen. Zweitens: Blau.")
        # Ohne Thema und ohne lesbare Optionen bleibt nur der feste Satz
        werte["questions"][0]["options"] = []
        self.assertEqual(self._warten("frage", "AskUserQuestion", werte),
                         "Claude hat eine Frage an dich.")

    def test_grenze_der_frage_wie_in_sprechen_md(self):
        text = (SKRIPT.parent / "sprechen.md").read_text(encoding="utf-8")
        self.assertIn(f"länger als {FRAGE_GANZ_MAX} Zeichen", text)

    def test_thema_mit_zugangsdaten_spricht_festen_satz(self):
        werte = json.loads(json.dumps(FARBE))
        werte["questions"][0]["question"] = "Lang " * 30
        werte["questions"][0]["header"] = "ghp_abcdefghijklmnopqrstuvwxyz0123456789"
        self.assertEqual(self._warten("frage", "AskUserQuestion", werte),
                         "Claude hat eine Frage an dich.")

    def test_frage_ohne_lesbare_optionen_nennt_das_fenster(self):
        werte = {"questions": [{"question": "Welche `Datei`?",
                                "options": [{"label": f"Nr. {i}"} for i in range(5)]}]}
        self.assertEqual(self._warten("frage", "AskUserQuestion", werte),
                         "Claude fragt: Welche Datei? Die Optionen stehen im Fenster.")

    def test_frage_zu_lang_oder_kaputt_spricht_festen_satz(self):
        lang = {"questions": [{"question": "Lang " * 100, "options": []}]}
        for werte in (lang, {}, {"questions": []}, {"questions": ["x"]}, {"questions": "x"}):
            self.assertEqual(self._warten("frage", "AskUserQuestion", werte),
                             "Claude hat eine Frage an dich.", werte)

    def test_frage_mit_zugangsdaten_spricht_festen_satz(self):
        werte = {"questions": [{"question": "Passt der Schlüssel sk-ant-api03-abcdefghijklmnop?",
                                "options": [{"label": "Ja"}, {"label": "Nein"}]}]}
        self.assertEqual(self._warten("frage", "AskUserQuestion", werte),
                         "Claude hat eine Frage an dich.")
        log = (self.tmp / "run" / "stimmwerk" / "wiedergabe.log").read_text(encoding="utf-8")
        self.assertIn("Rückfrage mit Verdacht auf Zugangsdaten", log)

    def test_plan_freigeben(self):
        self.assertEqual(self._warten("frage", "ExitPlanMode", {"plan": "Schritt 1"}),
                         "Claude möchte den Plan freigeben lassen.")

    def test_frage_bei_anderem_werkzeug_stumm(self):
        self.assertEqual(self._warten("frage", "Bash", {"command": "ls"}), "")

    # --- Messpunkte der Kette: Zeile „Kette:“ in wiedergabe.log ----------------------------

    def _ketten(self) -> list[dict]:
        return [json.loads(z.split("claude_sprechen: Kette: ", 1)[1])
                for z in self._log().splitlines() if "claude_sprechen: Kette: " in z]

    def test_kette_der_freigabe_mit_kennung_im_aufruf(self):
        kette_datei = self.tmp / "kette.txt"
        (self.tmp / "sprechen.sh").write_text(
            f'printf "%s" "$SPRECHEN_KETTE" > "{kette_datei}"\n'
            f'printf "%s\\n" "$*" > "{self.protokoll}"\ncat >> "{self.protokoll}"\n',
            encoding="utf-8")
        werte = {"command": "ls merkwort-verzeichnis", "description": "Liste das Merkwort auf"}
        self.assertIn("Merkwort", self._warten("freigabe", "Bash", werte))
        [zeile] = self._ketten()
        # werkzeug_id hat der Hook im Transkript gefunden, die Eingabe nennt sie nicht
        self.assertEqual((zeile["teil"], zeile["ereignis"], zeile["werkzeug"],
                          zeile["werkzeug_id"], zeile["transkript"], zeile["aufruf"],
                          zeile["sitzung_k"]),
                         ("hook", "freigabe", "Bash", "toolu_1", "haupt", "gefunden",
                          hashlib.sha256(b"abc").hexdigest()[:16]))
        reihe = [zeile[f"{n}_ms"] for n in ("stdin", "transkript", "vor_popen", "uebergabe")]
        self.assertEqual(reihe, sorted(reihe))
        # Dieselbe Kennung samt Uhrzeit des Aufrufs in der Umgebung von sprechen.sh
        kennung, ms = kette_datei.read_text(encoding="utf-8").split()
        self.assertEqual(kennung, zeile["kette"])
        self.assertGreaterEqual(int(ms), zeile["t0_ms"])
        # Nichts aus tool_input im Protokoll
        self.assertNotIn("merkwort", self._log().lower())

    def test_kette_nur_bei_einer_uebergabe(self):
        # Außerhalb des Gesprächsmodus spricht der Stop-Hook nicht: keine Zeile
        rc, aufruf = self._lauf("stop", {"session_id": "abc", "last_assistant_message": "Text."})
        self.assertEqual((rc, aufruf, self._log()), (0, "", ""))
        rc, _ = self._lauf("stop", {"session_id": "abc",
                                    "last_assistant_message": "<!-- sprechen: Hallo. -->"})
        [zeile] = self._ketten()
        self.assertEqual((zeile["ereignis"], zeile["teil"]), ("stop", "hook"))
        self.assertNotIn("werkzeug", zeile)
        self.assertNotIn("transkript", zeile)

    def test_frage_ohne_gespraechsmodus_stumm(self):
        self.assertEqual(self._warten("frage", "AskUserQuestion", FARBE,
                                      {"type": "user", "message": {"content": "Hallo"}}), "")

    def test_frage_spricht_zuerst_die_offene_marke(self):
        eingabe = {"type": "user", "message": {"role": "user", "content": "Weiter"}}
        frage = "Fertig. <!-- sprechen: Version eins ist draußen. Welche Farbe? -->"
        self.assertEqual(self._warten("frage", "AskUserQuestion", FARBE, START, eingabe,
                                      self._claude(frage)),
                         "Version eins ist draußen. Welche Farbe? Claude fragt: Welche Farbe? "
                         "Erstens: Rot, empfohlen. Zweitens: Blau.")
        # Der Stop-Hook nach der Antwort wiederholt die Marke nicht
        self.assertEqual(self._stop(frage), "")

    def test_nach_der_frage_schweigen_freigabe_und_notification(self):
        # Gemessen am 02.12.2026: PreToolUse, 60 ms später PermissionRequest für dieselbe
        # Rückfrage, nach 6 s Notification; nur die erste Ansage klingt
        self.assertNotEqual(self._warten("frage", "AskUserQuestion", FARBE), "")
        self.assertEqual(self._warten("freigabe", "AskUserQuestion", FARBE), "")
        self.assertEqual(self._warten("freigabe", "ExitPlanMode", {}), "")
        self.assertEqual(self._rueckfrage(START), "")
        # Ein Formular eines MCP-Servers sagt Notification weiter an
        self.assertTrue(self._hinweis(START, typ="elicitation_dialog")
                        .endswith("Claude wartet auf deine Eingabe."))

    def test_neue_eingabe_hebt_die_ansage_auf(self):
        self._warten("freigabe", "Bash", {"command": "ls"})
        self.assertEqual(self._lauf("prompt", {"session_id": "abc", "prompt": "Weiter"})[0], 0)
        self.assertTrue(self._rueckfrage(START).endswith("Claude hat eine Frage an dich."))

    def test_alte_ansage_haelt_notification_nicht_auf(self):
        self._warten("freigabe", "Bash", {"command": "ls"})
        datei = next((self.tmp / "run" / "stimmwerk" / "angesagt").iterdir())
        datei.write_text(f"{time.time() - 300:.0f}\n", encoding="utf-8")
        self.assertTrue(self._hinweis(START).endswith("Claude wartet auf deine Freigabe."))

    def test_freigabe_eines_subagenten_wartet_nicht(self):
        # Der Aufruf steht im Transkript des Subagenten, nie in transcript_path (gemessen
        # 07.12.2026); dort zu warten brächte keine Marke, nur drei Sekunden
        ordner = self.tmp / "sitzung" / "subagents"
        ordner.mkdir(parents=True)
        werte = {"command": "ls", "description": "Dateien auflisten"}
        aufruf = {"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "tool_use", "id": "toolu_1", "name": "Bash", "input": werte}]}}
        (ordner / "agent-a1.jsonl").write_text(
            json.dumps({"type": "user", "message": {"content": "Prüfe das"}}) + "\n"
            + json.dumps(aufruf) + "\n", encoding="utf-8")
        beginn = time.monotonic()
        self.assertEqual(self._warten("freigabe", "Bash", werte, aufruf_da=False),
                         "Claude wartet auf deine Freigabe für einen Befehl: Dateien auflisten.")
        self.assertLess(time.monotonic() - beginn, 0.9)  # unter FREIGABE_WARTEN

    def test_freigabe_mit_altem_gleichem_aufruf_wartet_nur_kurz(self):
        # Der gleiche Aufruf steht da, zählt aber nicht: AUFRUF_NACHWARTEN, keine Nachsuche
        werte = {"command": "ls", "description": "Dateien auflisten"}
        beginn = time.monotonic()
        self._warten("freigabe", "Bash", werte, START, _aufruf("toolu_alt", "Bash", werte, -60),
                     aufruf_da=False)
        self.assertLess(time.monotonic() - beginn, 2.5)
        self.assertNotIn("--bis-ergebnis", self.optionen)
        [zeile] = self._ketten()
        self.assertEqual((zeile["transkript"], zeile["aufruf"]), ("haupt", "keiner"))
        self.assertNotIn("werkzeug_id", zeile)

    def test_freigabe_ohne_lesbares_transkript_wartet_nicht(self):
        # Fehlende Datei und Nullbyte im Pfad: Die Ansage kommt sofort und klingt zu Ende. Den
        # Modus kennt der Hook dann nur aus seiner Datei
        import claude_sprechen
        with mock.patch.object(claude_sprechen, "zustand_ordner",
                               return_value=self.tmp / "run" / "stimmwerk"):
            claude_sprechen.modus_schreiben("abc", "an")
        werte = {"command": "ls", "description": "Dateien auflisten"}
        for pfad in (str(self.tmp / "fehlt.jsonl"), "/x\0.jsonl"):
            with self.subTest(pfad=pfad):
                beginn = time.monotonic()
                self.assertEqual(
                    self._warten("freigabe", "Bash", werte, transcript_path=pfad),
                    "Claude wartet auf deine Freigabe für einen Befehl: Dateien auflisten.")
                self.assertLess(time.monotonic() - beginn, 2)
                self.assertNotIn("--bis-ergebnis", self.optionen)

    def test_freigabe_klingt_vor_ihrem_aufruf_und_reicht_ihn_nach(self):
        # Claude Code schreibt eine Antwort erst ganz ins Transkript (gemessen 24.12.2026): Die
        # Ansage wartet nicht darauf, der Dienst bekommt die Kennung später
        werte = {"command": "ls", "description": "Dateien auflisten"}
        pfad = self._transkript(START)
        beginn = time.monotonic()
        hook = subprocess.Popen([sys.executable, str(SKRIPT), "freigabe"], stdin=subprocess.PIPE,
                                text=True, env=self._env(), stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL)
        self.addCleanup(hook.stdout.close)
        self.addCleanup(hook.kill)
        hook.stdin.write(json.dumps({
            "session_id": "abc", "tool_name": "Bash", "tool_input": werte,
            "transcript_path": pfad, "permission_mode": "default"}))
        hook.stdin.close()
        while not (self.protokoll.exists() and "auflisten" in self.protokoll.read_text("utf-8")):
            self.assertLess(time.monotonic() - beginn, 2.5)
            time.sleep(0.02)
        self.assertGreaterEqual(time.monotonic() - beginn, 1)
        kopf = self.protokoll.read_text(encoding="utf-8").split("\n", 1)[0].split(" ")
        ziel = Path(kopf[kopf.index("--kennung-aus") + 1])
        self.assertEqual(kopf[kopf.index("--transkript") + 1], pfad)
        # Ab dem Start des Hooks: Ein Ergebnis von davor gehört zu einem früheren gleichen Befehl
        self.assertEqual(kopf[kopf.index("--ergebnis-ab") + 1], kopf[kopf.index("--abloesen") + 1])
        self.assertNotIn("--bis-ergebnis", kopf)
        self.assertFalse(ziel.exists())
        with open(pfad, "a", encoding="utf-8") as datei:
            datei.write(json.dumps(_aufruf("toolu_1", "Bash", werte, -1.5)) + "\n")
        self.assertEqual(hook.wait(timeout=5), 0)
        self.assertEqual(ziel.read_text(encoding="utf-8"), "toolu_1\n")
        hook_zeile, danach = self._ketten()
        self.assertEqual((hook_zeile["transkript"], hook_zeile["aufruf"],
                          hook_zeile["permission_mode"]), ("zeitablauf", "spaeter", "default"))
        self.assertEqual((danach["teil"], danach["aufruf"], danach["werkzeug_id"],
                          danach["kette"]),
                         ("nachgereicht", "gefunden", "toolu_1", hook_zeile["kette"]))

    def test_freigabe_ohne_aufruf_beim_subagenten_wartet(self):
        # Ein anderer Aufruf im Subagenten zählt nicht: Im Hauptfaden bleibt das Warten
        ordner = self.tmp / "sitzung" / "subagents"
        ordner.mkdir(parents=True)
        fremd = {"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "tool_use", "id": "toolu_9", "name": "Bash", "input": {"command": "pwd"}}]}}
        (ordner / "agent-a2.jsonl").write_text(json.dumps(fremd) + "\n", encoding="utf-8")
        # Ohne die Nachsuche (AUFRUF_SPAETER) endet der Hook mit der Übergabe
        kurz = self.tmp / "kurz.py"
        kurz.write_text(f"import sys\nsys.path.insert(0, {str(SKRIPT.parent)!r})\n"
                        "import claude_sprechen as c\nc.AUFRUF_SPAETER = 0\nsys.exit(c.main())\n",
                        encoding="utf-8")
        beginn = time.monotonic()
        with mock.patch.dict(globals(), {"SKRIPT": kurz}):
            self._warten("freigabe", "Bash", {"command": "ls"}, aufruf_da=False)
        self.assertGreaterEqual(time.monotonic() - beginn, 1)
        zeile, danach = self._ketten()
        self.assertEqual((zeile["transkript"], danach["aufruf"]), ("zeitablauf", "keiner"))
        self.assertNotIn("werkzeug_id", danach)

    def test_freigabe_mit_beschreibung_ohne_befehl(self):
        aufruf = self._warten("freigabe", "Bash", {"command": "rm -rf build/",
                                                   "description": "Build-Ordner löschen"})
        self.assertEqual(aufruf, "Claude wartet auf deine Freigabe für einen Befehl: "
                                 "Build-Ordner löschen.")

    def test_freigabe_je_werkzeug(self):
        for werkzeug, werte, satz in (
                ("Bash", {"command": "ls"}, "Claude wartet auf deine Freigabe für einen Befehl."),
                ("Write", {"file_path": "/x/y.py"},
                 "Claude wartet auf deine Freigabe zum Schreiben einer Datei."),
                ("mcp__github__create_issue", {},
                 "Claude wartet auf deine Freigabe für ein Werkzeug eines MCP-Servers."),
                ("Unbekannt", {"description": "Etwas tun"},
                 "Claude wartet auf deine Freigabe: Etwas tun."),
                ("Bash", {"description": "x" * 200},
                 "Claude wartet auf deine Freigabe für einen Befehl.")):
            self.assertEqual(self._warten("freigabe", werkzeug, werte), satz, werkzeug)

    def test_freigabe_beschreibung_mit_zugangsdaten_bleibt_weg(self):
        aufruf = self._warten("freigabe", "Bash", {
            "command": "curl …", "description": "Abruf mit Bearer abcdefghijklmnopqrstuvwxyz"})
        self.assertEqual(aufruf, "Claude wartet auf deine Freigabe für einen Befehl.")

    def test_freigabe_ohne_gespraechsmodus_stumm(self):
        for argument in ("aus", "datei"):
            self.assertEqual(self._warten("freigabe", "Bash", {"command": "ls"}, START,
                                          self._command(argument)), "", argument)

    def test_marke_mit_zugangsdaten_wird_verworfen(self):
        aufruf = self._stop("Fertig. <!-- sprechen: Der Schlüssel ist "
                            "ghp_abcdefghijklmnopqrstuvwxyz0123. -->")
        self.assertTrue(aufruf.endswith("\nFertig, die Antwort steht im Text."), aufruf)
        log = (self.tmp / "run" / "stimmwerk" / "wiedergabe.log").read_text(encoding="utf-8")
        self.assertIn("Sprechmarke mit Verdacht auf Zugangsdaten verworfen", log)

    def test_offene_marke_mit_zugangsdaten_bleibt_still(self):
        eingabe = {"type": "user", "message": {"role": "user", "content": "Weiter"}}
        frage = "<!-- sprechen: Passwort: Sommer2026! Passt das? -->"
        self.assertEqual(self._rueckfrage(START, eingabe, self._claude(frage)),
                         "-v kollege -t 1.0 --lauter 8 --quelle abc --vorrang --fest Claude hat "
                         "eine Frage an dich. -\nClaude hat eine Frage an dich.")
        # Auch der Stop-Hook spricht sie danach nicht, und kein Ersatzsatz
        self.assertEqual(self._stop(frage), "")

    # --- Modus je Sitzung in einer Datei ------------------------------------------------

    def _modus(self) -> str | None:
        ordner = self.tmp / "run" / "stimmwerk" / "modus"
        dateien = list(ordner.iterdir()) if ordner.exists() else []
        return dateien[0].read_text(encoding="utf-8").strip() if len(dateien) == 1 else None

    def _start(self, sitzung: str = "abc", source: str = "compact", transcript: str = "") -> str:
        eingabe = {"session_id": sitzung, "source": source}
        if transcript:
            eingabe["transcript_path"] = transcript
        lauf = subprocess.run([sys.executable, str(SKRIPT), "start"], input=json.dumps(eingabe),
                              text=True, capture_output=True, env=self._env())
        self.assertEqual(lauf.returncode, 0)
        return lauf.stdout

    def test_sprechen_haelt_den_modus_fest(self):
        for eingabe, erwartet in (("/sprechen aus", "aus"), ("/sprechen datei", "datei"),
                                  ("  /sprechen  Aus.", "aus"), ("/sprechen", "an"),
                                  ("/sprechen bitte", "an"), ("$sprechen aus", "aus"),
                                  ("$sprechen", "an")):
            self.assertEqual(self._prompt(eingabe), ("", ""), eingabe)
            self.assertEqual(self._modus(), erwartet, eingabe)

    def test_stummschalter_aendert_den_modus_nicht(self):
        for eingabe in ("/sprechen stumm", "$sprechen stumm", "/sprechen Laut."):
            _, ausgabe = self._prompt(eingabe)
            self.assertEqual(json.loads(ausgabe)["decision"], "block", eingabe)
            self.assertIsNone(self._modus(), eingabe)
        # Im Transkript zählt der Aufruf davor, etwa wenn der Hook fehlte
        self.assertEqual(self._hinweis(START, self._command("aus"), self._command("stumm")), "")
        self.assertNotEqual(self._hinweis(START, self._command("laut")), "")

    def test_sprechen_ganz_geht_an_claude_und_aendert_den_modus_nicht(self):
        # Ohne Modusdatei spräche der Stop-Hook jede Marke: kein Block
        for eingabe in ("/sprechen ganz", "/sprechen Ganz.", "/sprechen ganz projekt"):
            self.assertEqual(self._prompt(eingabe), ("", ""), eingabe)
            self.assertIsNone(self._modus(), eingabe)
        # Nicht stumm und nicht laut geschaltet
        self.assertFalse((self.tmp / ".cache" / "stimmwerk" / "stumm").exists())
        self.assertFalse((self.tmp / ".cache" / "stimmwerk" / "stumm-projekte").exists())
        self._prompt("/sprechen datei")
        self._prompt("/sprechen")
        self._prompt("/sprechen ganz")
        self.assertEqual(self._modus(), "an")
        # Ohne Modusdatei zählt im Transkript der Modus davor
        shutil.rmtree(self.tmp / "run" / "stimmwerk" / "modus")
        self.assertEqual(self._hinweis(START, self._command("aus"), self._command("ganz")), "")
        self.assertNotEqual(self._hinweis(START, self._command("ganz")), "")

    def test_sprechen_ganz_blockt_wenn_niemand_hoerte(self):
        def block(eingabe: str) -> str:
            _, ausgabe = self._prompt(eingabe)
            return json.loads(ausgabe)["reason"] if ausgabe else ""

        self.assertIn("In Codex", block("$sprechen ganz"))
        self._prompt("/sprechen aus")
        self.assertIn("in dieser Sitzung aus", block("/sprechen ganz"))
        self.assertEqual(self._modus(), "aus")
        self._prompt("/sprechen datei")
        self.assertIn("Datei-Modus", block("/sprechen ganz"))
        self.assertEqual(self._modus(), "datei")
        self._prompt("/sprechen")
        stumm = self.tmp / ".cache" / "stimmwerk" / "stumm"
        stumm.parent.mkdir(parents=True, exist_ok=True)
        stumm.write_text("1700000000\n", encoding="utf-8")
        self.assertIn("stumm geschaltet", block("/sprechen ganz"))
        # Geblockt heißt auch: kein Vermerk für den Stop-Zweig
        vermerke = self.tmp / "run" / "stimmwerk" / "ganz"
        self.assertEqual(list(vermerke.iterdir()) if vermerke.exists() else [], [])
        stumm.unlink()
        self.assertEqual(block("/sprechen ganz"), "")
        self.assertEqual(len(list(vermerke.iterdir())), 1)

    def test_stumm_haelt_den_dienst_hier_an(self):
        stumm = self.tmp / ".cache" / "stimmwerk" / "stumm"
        stumm.parent.mkdir(parents=True)
        stumm.write_text("1700000000\n", encoding="utf-8")
        antwort = {"last_assistant_message": "<!-- sprechen: Hallo. -->"}
        self.assertEqual(self._lauf("stop", antwort), (0, ""))
        self.assertEqual(self._lauf("notification", {"notification_type": "permission_prompt",
                                                     "transcript_path": self._transkript(START)}),
                         (0, ""))
        stumm.unlink()
        self.assertEqual(self._lauf("stop", antwort), (0, "-v kollege -t 1.0 --lauter 8 -\nHallo."))

    def test_andere_eingaben_halten_nichts_fest(self):
        for eingabe in ("Weiter", "/sprechenx aus", "bitte /sprechen aus", "Psst",
                        "sprechen aus", "bitte $sprechen aus", "$sprechenx aus"):
            self.protokoll.unlink(missing_ok=True)
            self._prompt(eingabe)
            self.assertIsNone(self._modus(), eingabe)

    def test_aus_uebersteht_das_kompaktieren(self):
        self._prompt("/sprechen aus")
        self.assertEqual(self._start(), "")
        rc, aufruf = self._lauf("stop", {"session_id": "abc",
                                         "last_assistant_message": "<!-- sprechen: Hallo. -->"})
        self.assertEqual((rc, aufruf), (0, ""))
        # Eine andere Sitzung spricht weiter
        rc, aufruf = self._lauf("stop", {"session_id": "xyz",
                                         "last_assistant_message": "<!-- sprechen: Hallo. -->"})
        self.assertTrue(aufruf.endswith("Hallo."), aufruf)

    def test_datei_uebersteht_das_kompaktieren(self):
        self._prompt("/sprechen datei")
        kontext = json.loads(self._start())["hookSpecificOutput"]["additionalContext"]
        self.assertIn("steht auf Datei", kontext)
        self.assertIn("--datei", kontext)
        self.assertNotIn("von Anfang an eingeschaltet", kontext)
        self.assertNotIn("Bestätige", kontext)
        # Der Abschnitt verweist auf „Knapp“, „Natürlich“ und „Wenn es auf dich ankommt“; ohne sie
        # fehlten die Regeln für die gesprochene Fassung. Die Sprechmarke gehört nicht dazu
        self.assertIn("### Knapp", kontext)
        self.assertIn("### Natürlich", kontext)
        self.assertIn("### Wenn es auf dich ankommt", kontext)
        self.assertNotIn("<!-- sprechen:", kontext)
        self.assertNotIn("### Was sonst gilt", kontext)
        self.assertNotIn("Bei `ganz`", kontext)
        rc, aufruf = self._lauf("stop", {"session_id": "abc",
                                         "last_assistant_message": "<!-- sprechen: Hallo. -->"})
        self.assertEqual((rc, aufruf), (0, ""))

    def test_wieder_an_nach_aus(self):
        self._prompt("/sprechen aus")
        self._prompt("/sprechen")
        self.assertIn("von Anfang an eingeschaltet", self._start())

    def test_datei_geht_vor_dem_transkript(self):
        self._prompt("/sprechen aus")
        self.assertEqual(self._hinweis(START), "")
        self._prompt("/sprechen")
        self.assertTrue(self._hinweis(self._command("aus")).endswith("Freigabe."))

    def test_ohne_sitzung_und_ohne_schreibrecht_kein_abbruch(self):
        lauf = subprocess.run([sys.executable, str(SKRIPT), "prompt"],
                              input=json.dumps({"prompt": "/sprechen aus"}),
                              text=True, capture_output=True, env=self._env())
        self.assertEqual((lauf.returncode, lauf.stdout), (0, ""))
        self.assertIsNone(self._modus())
        (self.tmp / "datei").write_text("", encoding="utf-8")
        lauf = subprocess.run([sys.executable, str(SKRIPT), "prompt"],
                              input=json.dumps({"prompt": "/sprechen aus", "session_id": "abc"}),
                              text=True, capture_output=True,
                              env=self._env({"XDG_RUNTIME_DIR": str(self.tmp / "datei")}))
        self.assertEqual((lauf.returncode, lauf.stdout), (0, ""))
        self.assertIn("Modus nicht festgehalten", lauf.stderr)

    def test_alte_modus_dateien_werden_geraeumt(self):
        ordner = self.tmp / "run" / "stimmwerk" / "modus"
        ordner.mkdir(parents=True)
        alt = ordner / "0123456789abcdef"
        alt.write_text("aus\n", encoding="utf-8")
        os.utime(alt, (0, 0))
        self._prompt("/sprechen datei")
        self.assertFalse(alt.exists())
        self.assertEqual(self._modus(), "datei")

    # --- Fork: neue Kennung, Verlauf der Ausgangssitzung im Transkript ----------------------

    def test_fork_uebernimmt_den_modus_aus_dem_transkript(self):
        verlauf = self._transkript(START, self._command("aus"))
        self.assertEqual(self._start("fork1", "fork", verlauf), "")
        self.assertEqual(self._modus(), "aus")
        rc, aufruf = self._lauf("stop", {"session_id": "fork1",
                                         "last_assistant_message": "<!-- sprechen: Hallo. -->"})
        self.assertEqual((rc, aufruf), (0, ""))

    def test_fork_im_datei_modus(self):
        kontext = self._start("fork1", "fork", self._transkript(START, self._command("datei")))
        self.assertIn("steht auf Datei", kontext)
        self.assertEqual(self._modus(), "datei")

    def test_neue_sitzung_liest_kein_transkript_und_haelt_an_fest(self):
        # Nach /clear oder beim Start gehört ein Transkript nicht zu einem früheren Modus
        kontext = self._start("neu", "startup", self._transkript(START, self._command("aus")))
        self.assertIn("von Anfang an eingeschaltet", kontext)
        self.assertEqual(self._modus(), "an")

    def test_fork_ohne_hinweis_im_transkript_beginnt_mit_ton(self):
        kontext = self._start("fork1", "fork", self._transkript(self._command()))
        self.assertIn("von Anfang an eingeschaltet", kontext)
        self.assertIn("von Anfang an eingeschaltet",
                      self._start("fork2", "fork", str(self.tmp / "fehlt.jsonl")))

    # --- Ersatzsatz, wenn die Sprechmarke fehlt -------------------------------------------

    def _log(self) -> str:
        datei = self.tmp / "run" / "stimmwerk" / "wiedergabe.log"
        return datei.read_text(encoding="utf-8") if datei.exists() else ""

    def test_ohne_marke_im_gespraechsmodus_spricht_der_ersatzsatz(self):
        self._start("abc", "startup")
        rc, aufruf = self._lauf("stop", {"session_id": "abc", "last_assistant_message": "Text."})
        self.assertEqual(rc, 0)
        self.assertEqual(aufruf, "-v kollege -t 1.0 --lauter 8 --quelle abc --fest Fertig, die "
                                 "Antwort steht im Text. -\nFertig, die Antwort steht im Text.")
        self.assertRegex(self._log(), r"\d\d:\d\d:\d\d claude_sprechen: Antwort ohne Sprechmarke")

    def test_marke_nur_als_beispiel_spricht_den_ersatzsatz_mit_eigener_zeile(self):
        # Eine Marke in Backticks ist ein Beispiel; das Protokoll trennt sie von einer
        # vergessenen, damit die Zeilen „Antwort ohne Sprechmarke“ weiter zählen, was sie sollen
        self._start("abc", "startup")
        rc, aufruf = self._lauf("stop", {"session_id": "abc", "last_assistant_message":
                                         "Die Marke `<!-- sprechen: … -->` steht am Ende."})
        self.assertEqual(rc, 0)
        self.assertTrue(aufruf.endswith("Fertig, die Antwort steht im Text."), aufruf)
        self.assertIn("Sprechmarke nur als Beispiel (Codeblock oder Erwähnung), Ersatzsatz",
                      self._log())
        self.assertNotIn("Antwort ohne Sprechmarke", self._log())

    def _abbruch(self, sitzung: str, fehler: str, text: str = "", transcript: str = "") -> str:
        self.protokoll.unlink(missing_ok=True)
        eingabe = {"session_id": sitzung, "hook_event_name": "StopFailure", "error": fehler,
                   "last_assistant_message": text}
        if transcript:
            eingabe["transcript_path"] = transcript
        rc, aufruf = self._lauf("abbruch", eingabe)
        self.assertEqual(rc, 0)
        return aufruf

    def test_abbruch_spricht_den_satz_nie_den_fehlertext(self):
        # So kam StopFailure am 02.12.2026 bei einem 529 (Feld error, Fehlertext, ohne
        # error_details); der Fehlertext ist fremder Text und klingt nicht
        self._start("abc", "startup")
        aufruf = self._abbruch("abc", "server_error", "API Error: 529 Overloaded. Schlüssel x")
        satz = ("Claude ist wegen eines Fehlers der API stehen geblieben. Schreib weiter, dann "
                "versucht Claude es neu.")
        self.assertEqual(aufruf,
                         f"-v kollege -t 1.0 --lauter 8 --quelle abc --fest {satz} -\n{satz}")
        self.assertRegex(self._log(), r"Abbruch durch Fehler server_error \(\w+\), angesagt")

    def test_abbruch_ohne_gespraechsmodus_still_mit_zeile(self):
        self.assertEqual(self._abbruch("abc", "rate_limit"), "")
        self.assertIn("still: Gesprächsmodus nicht erkennbar", self._log())

    def test_abbruch_spricht_zuerst_eine_offene_marke(self):
        # Antwort samt Marke, dann ein Werkzeug, dann scheitert die nächste Anfrage. Der
        # Fehlereintrag im Transkript hat das am 02.12.2026 gemessene Format
        self._start("abc", "startup")
        transkript = self._transkript(
            {"type": "user", "message": {"role": "user", "content": "Mach weiter"}},
            {"type": "assistant", "message": {"role": "assistant", "content": [
                {"type": "text", "text": "Erledigt.\n\n<!-- sprechen: Die Tests sind grün. -->"},
                {"type": "tool_use", "id": "t1", "name": "Bash", "input": {}}]}},
            {"type": "user", "message": {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": "t1", "content": "ok"}]}},
            {"type": "assistant", "isApiErrorMessage": True, "error": "server_error",
             "message": {"role": "assistant", "content": [
                 {"type": "text", "text": "API Error: Connection lost mid-response."}]}})
        aufruf = self._abbruch("abc", "server_error", transcript=transkript)
        self.assertTrue(aufruf.endswith("-\nDie Tests sind grün. Claude ist wegen eines Fehlers "
                                        "der API stehen geblieben. Schreib weiter, dann versucht "
                                        "Claude es neu."), aufruf)

    def test_abbruch_einmal_je_konto_oder_sitzung(self):
        limit = "You've hit your 5-hour limit · resets 11:40pm (Europe/Berlin)"
        for sitzung in ("abc", "def"):
            self._start(sitzung, "startup")
        # Das Limit gilt für das Konto: die zweite Sitzung schweigt
        self.assertTrue(self._abbruch("abc", "rate_limit", limit).endswith(
            "Das Fünf-Stunden-Limit ist erreicht. Es geht um dreiundzwanzig Uhr vierzig weiter."))
        self.assertEqual(self._abbruch("def", "rate_limit", limit), "")
        self.assertIn("still: schon angesagt", self._log())
        # Ein Fehler der API gilt je Sitzung; eine neue Eingabe gibt ihn wieder frei
        self.assertTrue(self._abbruch("abc", "server_error"))
        self.assertEqual(self._abbruch("abc", "server_error"), "")
        self.assertTrue(self._abbruch("def", "server_error"))
        self._prompt("weiter")
        self.assertTrue(self._abbruch("abc", "server_error"))
        self.assertEqual(self._abbruch("def", "rate_limit", limit), "")  # das Konto bleibt

    def test_ersatzsatz_auch_nach_dem_transkript(self):
        # Eine Sitzung von vor dem Update hat keine Datei
        rc, aufruf = self._lauf("stop", {"session_id": "abc", "last_assistant_message": "",
                                         "transcript_path": self._transkript(START)})
        self.assertEqual(rc, 0)
        self.assertTrue(aufruf.endswith("Fertig, die Antwort steht im Text."), aufruf)

    def test_kein_ersatzsatz_wenn_die_sitzung_nur_pausiert(self):
        # Hintergrundarbeit oder ein Weckruf: Die Antwort ist eine Zwischenmeldung ohne Marke
        self._start("abc", "startup")
        for feld, wert in (("background_tasks", [{"id": "b1", "type": "shell"}]),
                           ("session_crons", [{"id": "c1", "recurring": False}])):
            rc, aufruf = self._lauf("stop", {"session_id": "abc", "last_assistant_message": "Text.",
                                             feld: wert})
            self.assertEqual((rc, aufruf), (0, ""), feld)
        self.assertEqual(self._log(), "")
        # Leere Listen heißen: nichts in Arbeit
        rc, aufruf = self._lauf("stop", {"session_id": "abc", "last_assistant_message": "Text.",
                                         "background_tasks": [], "session_crons": []})
        self.assertTrue(aufruf.endswith("Fertig, die Antwort steht im Text."), aufruf)

    def test_kompaktieren_ohne_datei_liest_das_transkript(self):
        # Die Datei ist weggeräumt, das Transkript sagt aus: Das Kompaktieren schaltet nicht an
        self.assertEqual(self._start("abc", "compact",
                                     self._transkript(START, self._command("aus"))), "")
        self.assertEqual(self._modus(), "aus")

    def test_kein_ersatzsatz_ausserhalb_des_gespraechsmodus(self):
        # Modus aus, Datei-Modus oder kein Hinweis auf den Modus: stumm, keine Zeile
        for vorher in ("/sprechen aus", "/sprechen datei", None):
            self.protokoll.unlink(missing_ok=True)
            shutil.rmtree(self.tmp / "run", ignore_errors=True)
            if vorher:
                self._prompt(vorher)
            rc, aufruf = self._lauf("stop", {"session_id": "abc",
                                             "last_assistant_message": "Text."})
            self.assertEqual((rc, aufruf), (0, ""), vorher)
            self.assertEqual(self._log(), "", vorher)

    def test_ersatzsatz_ohne_schreibrecht_fuer_das_protokoll(self):
        self._start("abc", "startup")
        log = self.tmp / "run" / "stimmwerk" / "wiedergabe.log"
        log.mkdir()  # ein Ordner statt der Datei: open scheitert
        rc, aufruf = self._lauf("stop", {"session_id": "abc", "last_assistant_message": "Text."})
        self.assertEqual(rc, 0)
        self.assertTrue(aufruf.endswith("Fertig, die Antwort steht im Text."), aufruf)

    def test_fehlender_generator_bricht_nicht_ab(self):
        lauf = subprocess.run([sys.executable, str(SKRIPT), "stop"],
                              input=json.dumps({"last_assistant_message": "<!-- sprechen: x -->"}),
                              text=True, capture_output=True,
                              env={"STIMMWERK_DIR": str(self.tmp / "fehlt"),
                                   "PATH": "/usr/bin:/bin", "HOME": str(self.tmp)})
        # HOME im Testordner: Sonst gölte die Einstellungsdatei des Geräts, auf dem der Test
        # läuft, und mit deren Gerätewahl ginge der Auftrag per ssh hinaus
        self.assertEqual(lauf.returncode, 0)
        self.assertIn("sprechen.sh fehlt", lauf.stderr)


class DateiOhneMlx(unittest.TestCase):
    """datei: Ton über ein falsches ssh holen, als Datei ablegen, Pfad ausgeben. Ein falsches
    ffmpeg im PATH ersetzt das echte, sonst fände der Test das aus Homebrew."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="datei"))
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.protokoll, self.eingabe = self.tmp / "ssh.txt", self.tmp / "stdin.txt"
        self._skript("ssh", 'printf "%s\\n" "$*" >> "$PROTOKOLL"\n'
                            'case "$*" in *--liefern*) cat > "$EINGABE"; printf PCMPCM;; esac\n')
        self._skript("ffmpeg", 'for a; do ziel="$a"; done; printf MP3 > "$ziel"\n')
        self._skript("python3", f'exec "{sys.executable}" "$@"\n')
        self.env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.tmp),
                    "XDG_CACHE_HOME": str(self.tmp / "cache"),
                    "XDG_CONFIG_HOME": str(self.tmp / "config"),
                    "XDG_RUNTIME_DIR": str(self.tmp / "run"), "SPRECHEN_ENTFERNT": "mac",
                    "PROTOKOLL": str(self.protokoll), "EINGABE": str(self.eingabe)}
        self.ordner = (self.tmp / "Library" / "Caches" / "stimmwerk" / "dateien"
                       if sys.platform == "darwin"
                       else self.tmp / "cache" / "stimmwerk" / "dateien")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _skript(self, name: str, rumpf: str) -> None:
        datei = self.bin / name
        datei.write_text("#!/bin/sh\n" + rumpf, encoding="utf-8")
        datei.chmod(0o755)

    def _lauf(self, *argumente: str, env: dict | None = None,
              befehl: list[str] | None = None) -> subprocess.CompletedProcess:
        return subprocess.run(befehl or [sys.executable, str(SKRIPT), "datei", *argumente],
                              text=True, capture_output=True, timeout=20,
                              env={**self.env, **(env or {})})

    def test_mp3_mit_ton_vom_mac(self):
        lauf = self._lauf("-v", "dozent", "Hallo, ich bin fertig.")
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        pfad = Path(lauf.stdout.strip())
        self.assertEqual((pfad.parent, pfad.suffix), (self.ordner, ".mp3"))
        self.assertEqual(self.ordner.stat().st_mode & 0o777, 0o700)
        self.assertEqual(pfad.read_bytes(), b"MP3")
        self.assertEqual(self.eingabe.read_text(encoding="utf-8"), "Hallo, ich bin fertig.")
        aufruf = self.protokoll.read_text(encoding="utf-8")
        for teil in ("-v dozent", "-t 1.0", "--lauter 8", "--liefern -"):
            self.assertIn(teil, aufruf)

    def test_ohne_ffmpeg_eine_wav(self):
        import wave
        self._skript("ffmpeg", 'for a; do ziel="$a"; done; printf halb > "$ziel"; exit 1\n')
        lauf = self._lauf("Hallo.")
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        pfad = Path(lauf.stdout.strip())
        self.assertEqual(pfad.suffix, ".wav")
        with wave.open(str(pfad)) as w:
            self.assertEqual((w.getnchannels(), w.getsampwidth(), w.getframerate()),
                             (1, 2, 24000))
            self.assertEqual(w.readframes(10), b"PCMPCM")
        # Kein halbes MP3 bleibt liegen
        self.assertEqual([p.suffix for p in self.ordner.iterdir()], [".wav"])

    def test_mac_nicht_erreichbar_ein_satz_und_exit_1(self):
        self._skript("ssh", 'echo "ssh: connect to host mac port 22: Connection refused" >&2; '
                            "exit 255\n")
        lauf = self._lauf("Hallo.")
        self.assertEqual(lauf.returncode, 1)
        self.assertEqual(lauf.stdout, "")
        self.assertIn("Kein Ton von mac: ssh: connect to host mac port 22: Connection refused",
                      lauf.stderr)
        self.assertFalse(self.ordner.exists() and any(self.ordner.iterdir()))

    def test_ohne_mac_ein_satz_und_exit_1(self):
        env = {k: v for k, v in self.env.items() if k != "SPRECHEN_ENTFERNT"}
        lauf = subprocess.run([sys.executable, str(SKRIPT), "datei", "Hallo."], text=True,
                              capture_output=True, timeout=20, env=env)
        self.assertEqual(lauf.returncode, 1)
        self.assertIn("Kein Rechner zum Rechnen", lauf.stderr)
        self.assertFalse(self.protokoll.exists())

    def test_mac_aus_dem_praefix_des_stop_hooks(self):
        # Claude ruft datei über Bash auf, dort fehlt das Präfix vor dem Hook-Befehl
        settings = self.tmp / ".claude" / "settings.json"
        settings.parent.mkdir()
        settings.write_text(json.dumps({"hooks": {"Stop": [{"hooks": [{
            "type": "command",
            "command": "SPRECHEN_ENTFERNT=rechner python3 "
                       "x/integrationen/claude-code/claude_sprechen.py stop"}]}]}}),
            encoding="utf-8")
        env = {k: v for k, v in self.env.items() if k != "SPRECHEN_ENTFERNT"}
        lauf = subprocess.run([sys.executable, str(SKRIPT), "datei", "Hallo."], text=True,
                              capture_output=True, timeout=20, env=env)
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        self.assertIn("rechner", self.protokoll.read_text(encoding="utf-8"))

    def test_praefix_vor_env_aus_settings_wie_im_hook(self):
        # env aus settings.json setzt Claude Code auch in die Shell; das Präfix gilt davor,
        # eine echte Umgebungsvariable mit anderem Wert vor beiden
        settings = self.tmp / ".claude" / "settings.json"
        settings.parent.mkdir()
        settings.write_text(json.dumps({"env": {"SPRECHEN_ENTFERNT": "ausenv"}, "hooks": {
            "Stop": [{"hooks": [{"type": "command", "command":
                                 "SPRECHEN_ENTFERNT=praefix python3 "
                                 "x/integrationen/claude-code/claude_sprechen.py stop"}]}]}}),
            encoding="utf-8")
        self.assertEqual(self._lauf("Hallo.", env={"SPRECHEN_ENTFERNT": "ausenv"}).returncode, 0)
        self.assertIn("praefix", self.protokoll.read_text(encoding="utf-8"))
        self.protokoll.unlink()
        self.assertEqual(self._lauf("Hallo.", env={"SPRECHEN_ENTFERNT": "echt"}).returncode, 0)
        aufruf = self.protokoll.read_text(encoding="utf-8")
        self.assertIn("echt", aufruf)
        self.assertNotIn("praefix", aufruf)

    def test_verlangt_den_ganzen_ton(self):
        # Das Merkmal geht als env über ssh; ein Abbruch dort endet damit mit Exit 1
        self.assertEqual(self._lauf("Hallo.").returncode, 0)
        self.assertIn("env SPRECHEN_GANZER_TON=1 ", self.protokoll.read_text(encoding="utf-8"))

    def test_text_von_stdin_und_leerer_text(self):
        lauf = subprocess.run([sys.executable, str(SKRIPT), "datei", "-"], input="Von stdin.",
                              text=True, capture_output=True, timeout=20, env=self.env)
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        self.assertEqual(self.eingabe.read_text(encoding="utf-8"), "Von stdin.")
        lauf = self._lauf("   ")
        self.assertEqual(lauf.returncode, 1)
        self.assertIn("Kein Text", lauf.stderr)

    def test_alte_dateien_verschwinden(self):
        self.ordner.mkdir(parents=True)
        alt = self.ordner / "sprechen-alt.mp3"
        alt.write_bytes(b"x")
        os.utime(alt, (1, 1))
        fremd = self.ordner / "andere.mp3"
        fremd.write_bytes(b"x")
        os.utime(fremd, (1, 1))
        self.assertEqual(self._lauf("Hallo.").returncode, 0)
        self.assertFalse(alt.exists())
        self.assertTrue(fremd.exists())

    def test_sprechen_sh_ohne_umgebung_leitet_weiter(self):
        # So ruft sprechen.md den Datei-Modus auf jedem Gerät auf; ohne .venv springt
        # sprechen.sh zu datei
        kopie = self.tmp / "repo"
        kopie.mkdir()
        shutil.copy(SKRIPT.parent.parent.parent / "sprechen.sh", kopie / "sprechen.sh")
        (kopie / "integrationen").symlink_to(SKRIPT.parent.parent)
        lauf = self._lauf(befehl=["/bin/bash", str(kopie / "sprechen.sh"), "--datei", "-v",
                                  "kollege", "-t", "1.0", "--lauter", "8", "Hallo."])
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        self.assertEqual(Path(lauf.stdout.strip()).suffix, ".mp3")
        # Ohne --datei bleibt es beim Hinweis auf die fehlende Umgebung
        lauf = self._lauf(befehl=["/bin/bash", str(kopie / "sprechen.sh"), "Hallo."])
        self.assertEqual(lauf.returncode, 1)
        self.assertIn("Umgebung fehlt", lauf.stderr)


class Fernbetrieb(unittest.TestCase):
    """SPRECHEN_ENTFERNT: ein falsches ssh schreibt seine Argumente mit und liefert "PCM",
    ein Player per SPRECHEN_PLAYER schreibt, was er bekommt, in eine Datei."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="fern"))
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.protokoll, self.eingabe, self.ausgabe = (self.tmp / n for n in
                                                      ("ssh.txt", "stdin.txt", "ton.raw"))
        ssh = self.bin / "ssh"
        ssh.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$PROTOKOLL"\n'
                       'case "$*" in *--liefern*) cat > "$EINGABE"; printf PCM;; esac\n',
                       encoding="utf-8")
        ssh.chmod(0o755)
        self.env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.tmp),
                    "XDG_RUNTIME_DIR": str(self.tmp / "run"), "SPRECHEN_ENTFERNT": "mac",
                    "SPRECHEN_PLAYER": "/bin/sh -c 'cat > \"$AUSGABE\"'",
                    "PROTOKOLL": str(self.protokoll), "EINGABE": str(self.eingabe),
                    "AUSGABE": str(self.ausgabe)}

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _lauf(self, ereignis: str, eingabe: dict) -> int:
        return subprocess.run([sys.executable, str(SKRIPT), ereignis], input=json.dumps(eingabe),
                              text=True, capture_output=True, env=self.env,
                              timeout=20).returncode

    def _warten_auf(self, datei: Path) -> bytes:
        import time
        frist = time.monotonic() + 10
        while time.monotonic() < frist:
            if datei.exists() and datei.stat().st_size:
                time.sleep(0.1)  # der Player schreibt noch zu Ende
                return datei.read_bytes()
            time.sleep(0.05)
        return b""

    def test_stop_rechnet_entfernt_und_spielt_hier(self):
        rc = self._lauf("stop", {"session_id": "abc",
                                 "last_assistant_message": "<!-- sprechen: Hallo. -->"})
        self.assertEqual(rc, 0)
        self.assertEqual(self._warten_auf(self.ausgabe), b"PCM")
        self.assertEqual(self.eingabe.read_text(encoding="utf-8"), "Hallo.")
        aufruf = self.protokoll.read_text(encoding="utf-8")
        self.assertIn("-o BatchMode=yes", aufruf)
        self.assertIn("--quelle abc", aufruf)
        self.assertTrue(aufruf.rstrip().endswith("--liefern -"), aufruf)

    def test_prompt_beendet_nur_die_eigene_wiedergabe_und_stoppt_dort(self):
        import claude_sprechen
        run = self.tmp / "run" / "stimmwerk"
        run.mkdir(parents=True)
        # "claude_sprechen" im Aufruf: Unter Linux prüft der Hook das per /proc
        laufend = {q: subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)",
                                        "claude_sprechen"], start_new_session=True)
                   for q in ("abc", "andere")}
        for q, p in laufend.items():
            (run / f"laeuft-{claude_sprechen._kennung(q)}-{p.pid}").touch()
        try:
            self.assertEqual(self._lauf("prompt", {"session_id": "abc", "prompt": "Psst"}), 0)
            self.assertIsNotNone(laufend["abc"].wait(timeout=5))
            self.assertIsNone(laufend["andere"].poll())
        finally:
            for p in laufend.values():
                p.kill()
                p.wait()
        self.assertIn("--stopp --quelle abc", self.protokoll.read_text(encoding="utf-8"))

    @unittest.skipUnless(PS_GEHT, "weder /proc noch ps (etwa in einer Sandbox)")
    def test_fremde_pid_wird_nicht_beendet(self):
        # Eine Marke, deren PID inzwischen einem anderen Prozess gehört, auf Linux wie macOS
        import claude_sprechen
        fremd = subprocess.Popen(["sleep", "30"])
        eigen = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)",
                                  "claude_sprechen"])
        try:
            self.assertFalse(claude_sprechen._gehoert_uns(fremd.pid))
            self.assertTrue(claude_sprechen._gehoert_uns(eigen.pid))
        finally:
            for p in (fremd, eigen):
                p.kill()
                p.wait()

    def test_prompt_ohne_wiedergabe_baut_keine_verbindung_auf(self):
        # Sonst kostete jede Eingabe einen ssh-Aufbau, bei schlafendem Mac bis zum Timeout
        self.assertEqual(self._lauf("prompt", {"session_id": "abc", "prompt": "Weiter"}), 0)
        with mock.patch.dict(self.env, {"SPRECHEN_UNTERBRECHEN": "1"}):
            self.assertEqual(self._lauf("prompt", {"session_id": "abc", "prompt": "Weiter"}), 0)
        self.assertFalse(self.protokoll.exists())

    def test_stoppwort_ohne_eigene_wiedergabe_trifft_was_gerade_klingt(self):
        # Nur ein Stoppwort fragt den Mac und die Geräte, was gerade läuft
        env = {"SPRECHEN_GERAETE": "macbook hier"}
        with mock.patch.dict(self.env, env):
            self.assertEqual(self._lauf("prompt", {"session_id": "abc", "prompt": "Psst"}), 0)
        # Der Stopp für das Gerät ist mehrzeilig (Python), deshalb Teile statt Zeilen
        aufrufe = self.protokoll.read_text(encoding="utf-8")
        self.assertEqual(aufrufe.count("-o BatchMode=yes"), 2, aufrufe)
        self.assertRegex(aufrufe, r" mac \S*sprechen\.sh --stopp --quelle abc --sonst-aktuell")
        self.assertRegex(aufrufe, r" macbook PATH=.*player\.lock")

    def test_stoppwort_holt_die_geraete_aus_dem_stop_hook(self):
        # So steht es in der Anleitung: SPRECHEN_GERAETE nur vor dem Stop-Hook
        claude = self.tmp / ".claude"
        claude.mkdir()
        befehl = f"{sys.executable} {SKRIPT}"
        (claude / "settings.json").write_text(json.dumps({"hooks": {
            "Stop": [{"hooks": [{"type": "command",
                                 "command": f"SPRECHEN_GERAETE='hier macbook' {befehl} stop"}]}],
            "UserPromptSubmit": [{"hooks": [{"type": "command", "command": f"{befehl} prompt"}]}],
        }}), encoding="utf-8")
        self.assertEqual(self._lauf("prompt", {"session_id": "abc", "prompt": "Psst"}), 0)
        aufrufe = self.protokoll.read_text(encoding="utf-8")
        self.assertRegex(aufrufe, r" macbook PATH=.*player\.lock")
        self.assertNotIn(" hier ", aufrufe)

    def test_stoppwort_trifft_den_player_hier_und_keine_wartende_sitzung(self):
        import claude_sprechen
        ordner = self.tmp / "run" / "stimmwerk"
        ordner.mkdir(parents=True)
        sperre = self.tmp / ".cache" / "stimmwerk" / "player.lock"
        # Hält die Sperre wie ein Player, der Ton bekommt: eine andere Sitzung oder ein
        # anderer Rechner über ssh
        halter = subprocess.Popen([sys.executable, "-c", claude_sprechen.SPERRE_PY, str(sperre),
                                   "sleep", "30"], stdin=subprocess.PIPE)
        halter.stdin.write(b"PCM")
        halter.stdin.flush()
        wartend = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)",
                                    "claude_sprechen"], start_new_session=True)
        try:
            frist = time.monotonic() + 5
            while time.monotonic() < frist and not (sperre.exists() and sperre.read_text()):
                time.sleep(0.05)
            (ordner / f"laeuft-{claude_sprechen._kennung('uvw')}-{wartend.pid}").touch()
            self.assertEqual(self._lauf("prompt", {"session_id": "abc", "prompt": "Psst"}), 0)
            self.assertNotEqual(halter.wait(timeout=5), 0)
            self.assertIsNone(wartend.poll())
        finally:
            for prozess in (halter, wartend):
                prozess.kill()
                prozess.wait()
            halter.stdin.close()

    def test_befehl_quotet_fuer_die_shell_dort(self):
        import claude_sprechen
        with mock.patch.dict(os.environ, {"SPRECHEN_ENTFERNT_REPO": "~/Repos/mein repo"}):
            befehl = claude_sprechen.entfernter_befehl("mac", ["--ansage", "Aus X.", "-"])
        self.assertEqual(befehl[-2], "mac")
        self.assertEqual(befehl[-1], "\"$HOME\"/'Repos/mein repo/sprechen.sh' --ansage 'Aus X.' -")

    def test_player_der_erste_vorhandene(self):
        import claude_sprechen
        aplay = self.bin / "aplay"
        aplay.write_text("#!/bin/sh\n", encoding="utf-8")
        aplay.chmod(0o755)
        with mock.patch.dict(os.environ, {"PATH": str(self.bin)}), \
                mock.patch.dict(os.environ, {}, clear=False) as umgebung:
            umgebung.pop("SPRECHEN_PLAYER", None)
            self.assertEqual(claude_sprechen.player_befehl()[0], "aplay")

    def test_ffmpeg_ueber_audiotoolbox_nur_auf_macos(self):
        import claude_sprechen
        for name in ("ffmpeg", "ffplay"):
            datei = self.bin / name
            datei.write_text("#!/bin/sh\n", encoding="utf-8")
            datei.chmod(0o755)
        with mock.patch.dict(os.environ, {"PATH": str(self.bin)}), \
                mock.patch.dict(os.environ, {}, clear=False) as umgebung:
            umgebung.pop("SPRECHEN_PLAYER", None)
            for plattform, erwartet in (("darwin", "ffmpeg"), ("linux", "ffplay")):
                with mock.patch.object(claude_sprechen.sys, "platform", plattform):
                    self.assertEqual(claude_sprechen.player_befehl()[0], erwartet, plattform)

    def _kern(self, ordner: Path) -> Path:
        """Kern wie im Bundle der App: sprechen.sh und VERSION, daneben python/bin/python3."""
        kern = ordner / "stimmwerk"
        kern.mkdir(parents=True)
        (kern / "sprechen.sh").write_text("#!/bin/sh\n", encoding="utf-8")
        (kern / "VERSION").write_text("v1.2.3\n", encoding="utf-8")
        py = ordner / "python" / "bin" / "python3"
        py.parent.mkdir(parents=True)
        py.write_text("#!/bin/sh\n", encoding="utf-8")
        py.chmod(0o755)
        return kern

    def test_ohne_ffmpeg_auf_macos_sounddevice_aus_dem_bundle(self):
        # Ein Mac nur mit der App hat weder ffmpeg noch ffplay
        import claude_sprechen
        kern = self._kern(self.tmp / "Stimmwerk.app" / "Contents" / "Resources")
        with mock.patch.dict(os.environ, {"PATH": str(self.bin), "STIMMWERK_DIR": str(kern)}), \
                mock.patch.object(claude_sprechen.sys, "platform", "darwin"):
            os.environ.pop("SPRECHEN_PLAYER", None)
            player = claude_sprechen.player_befehl()
        self.assertEqual(player[0], str(kern.parent / "python" / "bin" / "python3"))
        self.assertEqual(player[-1], claude_sprechen.SD_PLAYER_PY)

    def test_python_neben_einem_klon_zaehlt_nicht(self):
        # Ohne .app im Pfad ist ein Ordner python/ neben dem Kern kein Bundle
        import claude_sprechen
        kern = self._kern(self.tmp / "irgendwo")
        with mock.patch.dict(os.environ, {"PATH": str(self.bin), "STIMMWERK_DIR": str(kern)}), \
                mock.patch.object(claude_sprechen.sys, "platform", "darwin"):
            os.environ.pop("SPRECHEN_PLAYER", None)
            self.assertIsNone(claude_sprechen.kern_python())
            self.assertIsNone(claude_sprechen.player_befehl())

    def test_sounddevice_player_passt_in_einfache_anfuehrungszeichen(self):
        # SPIELER_WAHL gibt ihn in '…' an sh, FERN_PLAYER_NAME liest bis zum nächsten ;
        import claude_sprechen
        self.assertNotIn("'", claude_sprechen.SD_PLAYER_PY)
        self.assertNotIn(";", claude_sprechen.SD_PLAYER_PY)
        compile(claude_sprechen.SD_PLAYER_PY, "<player>", "exec")
        self.assertIn(claude_sprechen.APP_PYTHON, einrichtung().FERN_PLAYER_NAME)

    def test_version_aus_dem_bundle_ohne_git(self):
        # Ohne Command Line Tools öffnete git einen Dialog; im Bundle steht VERSION
        import claude_sprechen
        kern = self._kern(self.tmp / "Stimmwerk.app" / "Contents" / "Resources")
        with mock.patch.object(claude_sprechen, "REPO", kern), \
                mock.patch.object(claude_sprechen, "_lauf") as lauf:
            self.assertEqual(einrichtung()._version_hier(), "v1.2.3")
        lauf.assert_not_called()

    def test_ssh_gibt_eine_tote_verbindung_auf(self):
        import claude_sprechen
        befehl = claude_sprechen.entfernter_befehl("mac", ["-"])
        self.assertIn("ServerAliveInterval=5", befehl)
        self.assertIn("ServerAliveCountMax=3", befehl)

    def _abspielen_mit_grenzen(self, ssh_skript: str, player: str,
                               obergrenze: float = 0.5) -> tuple[float, list[str]]:
        """abspielen im selben Prozess, mit Fristen von einer halben Sekunde."""
        import time

        import claude_sprechen
        (self.bin / "ssh").write_text(ssh_skript, encoding="utf-8")
        umgebung = {**self.env, "SPRECHEN_PLAYER": player}
        with mock.patch.dict(os.environ, umgebung), \
                mock.patch.multiple(claude_sprechen, OBERGRENZE_GRUND=obergrenze,
                                    OBERGRENZE_JE_ZEICHEN=0, NACHLAUF=0.5), \
                self.assertLogs("claude_sprechen", "ERROR") as protokoll:
            os.environ.pop("SPRECHEN_GERAETE", None)
            beginn = time.monotonic()
            rc = claude_sprechen.abspielen({"args": ["--quelle", "abc"], "text": "Hallo.",
                                            "quelle": "abc"})
            dauer = time.monotonic() - beginn
        self.assertEqual(rc, 0)
        self.assertEqual(list((self.tmp / "run" / "stimmwerk").glob("laeuft-*")), [])
        return dauer, protokoll.output

    def test_protokoll_mit_uhrzeit_auch_fuer_fremde_meldungen(self):
        # Meldungen von ssh und Player stehen mit Uhrzeit im Protokoll, nicht roh dazwischen
        self.env["SPRECHEN_PLAYER"] = "/bin/sh -c 'cat > /dev/null; echo kaputt >&2; exit 3'"
        self.assertEqual(self._lauf("stop", {"session_id": "abc", "last_assistant_message":
                                             "<!-- sprechen: Hallo. -->"}), 0)
        log = self.tmp / "run" / "stimmwerk" / "wiedergabe.log"
        import time
        frist = time.monotonic() + 10
        while time.monotonic() < frist and not all(t in (
                log.read_text(encoding="utf-8") if log.exists() else "")
                for t in ("endete mit", "kaputt")):
            time.sleep(0.05)
        zeilen = log.read_text(encoding="utf-8").splitlines()
        self.assertTrue(any("Player auf hier: kaputt" in z for z in zeilen), zeilen)
        self.assertTrue(any("Auftrag: 6 Zeichen" in z for z in zeilen), zeilen)
        for zeile in zeilen:
            self.assertRegex(zeile, r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d claude_sprechen: ")

    def test_haengender_player_endet_an_der_obergrenze(self):
        # Wie ein MacBook, das während der Wiedergabe einschläft: Der Player liest nicht weiter
        dauer, meldungen = self._abspielen_mit_grenzen(
            '#!/bin/sh\ncat > /dev/null; printf PCM\n', "sleep 30")
        self.assertLess(dauer, 5)
        self.assertIn("Obergrenze", meldungen[0])

    def test_haengender_rechenteil_endet_nach_dem_player(self):
        # Der Player selbst endet; eine halbe Sekunde bis zur Obergrenze reichte ihm unter Last
        # samt Start der Sperre nicht immer, dann kam deren Meldung statt dieser
        dauer, meldungen = self._abspielen_mit_grenzen(
            '#!/bin/sh\ncat > /dev/null; printf PCM; exec >&-; exec sleep 30\n',
            "/bin/sh -c 'cat > /dev/null'", obergrenze=3)
        self.assertLess(dauer, 5)
        self.assertIn("nach dem Player nicht", meldungen[0])


class StoppwortNachDemDienst(unittest.TestCase):
    """Stoppwort ohne eigene Ausgabe auf dem Mac, der rechnet: Spielte der Dienst selbst, hielt
    er die Sperre hier, und wer sie nach dem Abbruch nimmt, wartete nur. Dann bleibt die Sperre
    hier unberührt, die Geräte der Gerätewahl bekommen den Stopp weiter."""

    def setUp(self):
        import claude_sprechen
        self.cs = claude_sprechen

    def _stoppwort(self, getroffen: str) -> mock.MagicMock:
        with mock.patch.object(self.cs, "wiedergabe_stoppen", return_value=False), \
                mock.patch.object(self.cs, "_stopp_hier", return_value=getroffen) as hier, \
                mock.patch.object(self.cs, "fremd_stoppen") as fremd:
            self.cs.ausgabe_stoppen("abc", ["--quelle", "abc"], "", fremd=True)
        hier.assert_called_once()
        return fremd

    def test_nur_ohne_eigene_wiedergabe_des_dienstes_die_sperre_hier(self):
        self.assertFalse(self._stoppwort("aktuell").call_args.kwargs["hier"])
        for getroffen in ("nichts", ""):
            self.assertTrue(self._stoppwort(getroffen).call_args.kwargs["hier"], getroffen)
        self._stoppwort("eigene").assert_not_called()

    def test_ohne_hier_bleiben_die_geraete(self):
        tmp = Path(tempfile.mkdtemp(prefix="stoppwort"))
        self.addCleanup(shutil.rmtree, tmp)
        sperre = tmp / "player.lock"
        sperre.write_text("", encoding="utf-8")
        for hier, erwartet in ((True, ["python", "ssh"]), (False, ["ssh"])):
            with mock.patch.object(self.cs, "player_sperre", return_value=sperre), \
                    mock.patch.object(self.cs, "stopp_geraete", return_value=["geraet"]), \
                    mock.patch.object(self.cs, "_warten", return_value=True), \
                    mock.patch.object(self.cs.subprocess, "Popen") as popen:
                self.cs.fremd_stoppen(hier=hier)
            befehle = [aufruf.args[0] for aufruf in popen.call_args_list]
            self.assertEqual(["ssh" if b[0] == "ssh" else "python" for b in befehle], erwartet)
            self.assertEqual(any(self.cs.STOPP_PY in b for b in befehle), hier)


class SperreAmPlayer(unittest.TestCase):
    """Die Sperre auf dem Gerät, das spielt (SPERRE_PY), und der Stopp dort (STOPP_PY), hier
    lokal mit einem Player, der Beginn und Ende in eine Datei schreibt."""

    def setUp(self):
        import claude_sprechen
        self.c = claude_sprechen
        self.tmp = Path(tempfile.mkdtemp(prefix="sperre"))
        self.sperre = self.tmp / "ordner" / "player.lock"
        self.ablauf = self.tmp / "ablauf.txt"
        self.prozesse: list[subprocess.Popen] = []

    def tearDown(self):
        for prozess in self.prozesse:
            # Erst SIGTERM: Der Halter beendet dann auch seinen Player, ein kill ließe ihn stehen
            prozess.terminate()
            try:
                prozess.wait(timeout=5)
            except subprocess.TimeoutExpired:
                prozess.kill()
                prozess.wait()
            if prozess.stdin:
                prozess.stdin.close()
        shutil.rmtree(self.tmp)

    def _player(self, name: str, dauer: float = 0.5, spieler: str = "") -> subprocess.Popen:
        spieler = spieler or (f'echo "start $1" >> "{self.ablauf}"; cat > /dev/null; '
                              f'sleep {dauer}; echo "ende $1" >> "{self.ablauf}"')
        prozess = subprocess.Popen([sys.executable, "-c", self.c.SPERRE_PY, str(self.sperre),
                                    "sh", "-c", spieler, "_", name], stdin=subprocess.PIPE)
        self.prozesse.append(prozess)
        return prozess

    def _ablauf(self) -> list[str]:
        return self.ablauf.read_text(encoding="utf-8").split() if self.ablauf.exists() else []

    def test_nacheinander_und_erst_wenn_ton_kommt(self):
        # b startet zuerst, bekommt aber noch keinen Ton: a darf nicht auf b warten
        b = self._player("b")
        time.sleep(0.3)
        a = self._player("a")
        a.stdin.write(b"PCM")
        a.stdin.close()
        time.sleep(0.2)
        b.stdin.write(b"PCM")
        b.stdin.close()
        self.assertEqual(a.wait(timeout=10), 0)
        self.assertEqual(b.wait(timeout=10), 0)
        self.assertEqual(self._ablauf(), ["start", "a", "ende", "a", "start", "b", "ende", "b"])

    def test_stopp_beendet_den_halter_und_sonst_nichts(self):
        stopp = [sys.executable, "-c", self.c.STOPP_PY, str(self.sperre)]
        # Der Prozess mit der PID aus der Datei ist der Halter, der Player sein Kind
        a = self._player("a", spieler=f'echo "start $1" >> "{self.ablauf}"; cat > /dev/null; '
                                      "exec sleep 30")
        a.stdin.write(b"PCM")
        a.stdin.close()
        frist = time.monotonic() + 5
        while "a" not in self._ablauf() and time.monotonic() < frist:
            time.sleep(0.05)
        self.assertEqual(subprocess.run(stopp, timeout=10).returncode, 0)
        self.assertNotEqual(a.wait(timeout=5), 0)
        # Sperre frei: Der Stopp findet niemanden und endet ohne Fehler
        self.assertEqual(subprocess.run(stopp, timeout=10).returncode, 0)

    def test_stumm_startet_keinen_player(self):
        self.sperre.parent.mkdir(parents=True)
        (self.sperre.parent / "stumm").write_text("1700000000\n", encoding="utf-8")
        a = self._player("a")
        a.stdin.write(b"PCM")
        a.stdin.close()
        self.assertEqual(a.wait(timeout=10), self.c.STUMM_RC)
        self.assertEqual(self._ablauf(), [])
        self.assertFalse((self.sperre.parent / "letzte.pcm").exists())

    def test_abgelaufene_frist_spielt_und_raeumt_auf(self):
        # Zweite Zeile: Frist in Sekunden seit 1970. Vorbei heißt laut, die Datei geht weg,
        # damit auch die App und ältere Hooks auf diesem Gerät wieder laut sind
        self.sperre.parent.mkdir(parents=True)
        stumm = self.sperre.parent / "stumm"
        stumm.write_text("1700000000\n1700000100\n", encoding="utf-8")
        a = self._player("a", dauer=0)
        a.stdin.write(b"PCM")
        a.stdin.close()
        self.assertEqual(a.wait(timeout=10), 0)
        self.assertEqual(self._ablauf(), ["start", "a", "ende", "a"])
        self.assertEqual(sorted(p.name for p in self.sperre.parent.iterdir()),
                         ["letzte.pcm", "player.lock"])

    def test_laufende_oder_kaputte_frist_bleibt_stumm(self):
        self.sperre.parent.mkdir(parents=True)
        stumm = self.sperre.parent / "stumm"
        for inhalt in (f"1700000000\n{int(time.time()) + 600}\n", "1700000000\nbald\n",
                       "1700000000\n-5\n", ""):
            with self.subTest(inhalt=inhalt):
                stumm.write_text(inhalt, encoding="utf-8")
                a = self._player("a", dauer=0)
                a.stdin.write(b"PCM")
                a.stdin.close()
                self.assertEqual(a.wait(timeout=10), self.c.STUMM_RC)
                self.assertEqual(stumm.read_text(encoding="utf-8"), inhalt)
        self.assertEqual(self._ablauf(), [])

    def _gespielt_mit(self, lautstaerke: str | None, teile: list[bytes]) -> bytes:
        """Gibt teile einzeln an einen Halter, dessen Player alles in eine Datei schreibt, und
        liefert, was der Player bekam."""
        self.sperre.parent.mkdir(parents=True, exist_ok=True)
        datei = self.sperre.parent / "lautstaerke"
        if lautstaerke is None:
            datei.unlink(missing_ok=True)
        else:
            datei.write_text(lautstaerke, encoding="utf-8")
        gespielt = self.tmp / "gespielt.pcm"
        a = self._player("a", spieler=f'cat > "{gespielt}"')
        for teil in teile:
            a.stdin.write(teil)
            a.stdin.flush()
            time.sleep(0.05)
        a.stdin.close()
        self.assertEqual(a.wait(timeout=10), 0)
        return gespielt.read_bytes()

    def test_lautstaerke_macht_den_ton_leiser_und_schreibt_ihn_unveraendert_mit(self):
        import array
        ton = array.array("h", [1000, -1000, 32767, -32768, 7, 0, 400, -400])
        roh = ton.tobytes()
        # Ungerade Teile: Ein Sample, das über zwei Blöcke reicht, darf nicht verrutschen
        gespielt = self._gespielt_mit("50\n", [roh[:3], roh[3:9], roh[9:]])
        self.assertEqual(list(array.array("h", gespielt)), [int(x * 0.25) for x in ton])
        self.assertEqual((self.sperre.parent / "letzte.pcm").read_bytes(), roh)
        self.assertEqual((self.sperre.parent / "letzte.pcm").stat().st_mode & 0o777, 0o600)

    def test_ohne_oder_mit_kaputter_lautstaerke_bleibt_der_ton_gleich(self):
        # Auch eine ungerade Länge kommt vollständig an, wie bisher
        for inhalt in (None, "", "laut\n", "-5\n", "100\n", "250\n"):
            with self.subTest(inhalt=inhalt):
                self.assertEqual(self._gespielt_mit(inhalt, [b"PC", b"M"]), b"PCM")

    def test_lautstaerke_null_ist_still(self):
        import array
        roh = array.array("h", [1000, -1000, 32767]).tobytes()
        self.assertEqual(self._gespielt_mit("0", [roh]), bytes(len(roh)))

    def test_ohne_python3_prueft_die_shell_den_stummschalter(self):
        # FERN_PLAYER auf einem Gerät, dessen python3 kein fcntl kennt: ohne Sperre, aber still
        bin_ = self.tmp / "bin"
        bin_.mkdir()
        gespielt = self.tmp / "gespielt.pcm"
        for name, inhalt in (("python3", "exit 1"), ("paplay", f'cat > "{gespielt}"')):
            (bin_ / name).write_text(f"#!/bin/sh\n{inhalt}\n", encoding="utf-8")
            (bin_ / name).chmod(0o755)
        umgebung = {"HOME": str(self.tmp), "PATH": f"{bin_}:/usr/bin:/bin"}
        stumm = self.tmp / ".cache" / "stimmwerk" / "stumm"
        stumm.parent.mkdir(parents=True)
        stumm.write_text("1700000000\n", encoding="utf-8")
        lauf = subprocess.run(["/bin/sh", "-c", self.c.FERN_PLAYER], input=b"PCM", env=umgebung,
                              capture_output=True, timeout=10)
        self.assertEqual(lauf.returncode, self.c.STUMM_RC, lauf.stderr)
        self.assertFalse(gespielt.exists())
        stumm.unlink()
        lauf = subprocess.run(["/bin/sh", "-c", self.c.FERN_PLAYER], input=b"PCM", env=umgebung,
                              capture_output=True, timeout=10)
        self.assertEqual((lauf.returncode, gespielt.read_bytes()), (0, b"PCM"), lauf.stderr)
        # Mit Frist: still, solange sie läuft oder keine Zahl ist; danach spielt die Shell,
        # räumt aber nicht auf, das tut der nächste Leser mit python3
        for inhalt, still in ((f"1700000000\n{int(time.time()) + 600}\n", True),
                              ("1700000000\nbald\n", True), ("1700000000\n1700000100\n", False)):
            with self.subTest(inhalt=inhalt):
                gespielt.unlink(missing_ok=True)
                stumm.write_text(inhalt, encoding="utf-8")
                lauf = subprocess.run(["/bin/sh", "-c", self.c.FERN_PLAYER], input=b"PCM",
                                      env=umgebung, capture_output=True, timeout=10)
                self.assertEqual((lauf.returncode, gespielt.exists()),
                                 (self.c.STUMM_RC, False) if still else (0, True), lauf.stderr)
                self.assertTrue(stumm.exists())

    def test_fern_stumm_lesen_nennt_beginn_und_frist(self):
        stumm = self.tmp / ".cache" / "stimmwerk" / "stumm"
        stumm.parent.mkdir(parents=True)
        umgebung = {"HOME": str(self.tmp), "PATH": "/usr/bin:/bin"}
        for inhalt, erwartet in (("1700000000\n1700000100\n", "stumm 1700000000 1700000100\n"),
                                 ("1700000000\n", "stumm 1700000000\n"), ("", "stumm\n")):
            with self.subTest(inhalt=inhalt):
                stumm.write_text(inhalt, encoding="utf-8")
                lauf = subprocess.run(["/bin/sh", "-c", einrichtung().FERN_STUMM_LESEN],
                                      env=umgebung,
                                      capture_output=True, text=True, timeout=10)
                self.assertEqual(lauf.stdout, erwartet)
        stumm.unlink()
        lauf = subprocess.run(["/bin/sh", "-c", einrichtung().FERN_STUMM_LESEN],
                                      env=umgebung,
                              capture_output=True, text=True, timeout=10)
        self.assertEqual((lauf.returncode, lauf.stdout), (0, ""))

    def test_der_ton_wird_fuer_nochmal_mitgeschrieben(self):
        ausgabe = self.tmp / "gespielt.pcm"
        a = self._player("a", spieler=f'cat > "{ausgabe}"')
        a.stdin.write(b"PCM-eins")
        a.stdin.close()
        self.assertEqual(a.wait(timeout=10), 0)
        self.assertEqual(ausgabe.read_bytes(), b"PCM-eins")
        self.assertEqual((self.sperre.parent / "letzte.pcm").read_bytes(), b"PCM-eins")
        # Ein leerer Auftrag überschreibt die letzte Antwort nicht
        b = self._player("b", spieler="cat > /dev/null")
        b.stdin.close()
        self.assertEqual(b.wait(timeout=10), 0)
        self.assertEqual((self.sperre.parent / "letzte.pcm").read_bytes(), b"PCM-eins")
        self.assertEqual(sorted(p.name for p in self.sperre.parent.iterdir()),
                         ["letzte.pcm", "player.lock"])

    def test_stopp_beendet_auch_den_player_und_behaelt_den_anfang(self):
        pid = self.tmp / "player.pid"
        a = self._player("a", spieler=f'echo $$ > "{pid}"; exec sleep 30')
        a.stdin.write(b"Anfang")
        a.stdin.flush()
        frist = time.monotonic() + 5
        while not (pid.exists() and pid.read_text().strip()) and time.monotonic() < frist:
            time.sleep(0.05)
        spieler = int(pid.read_text())
        time.sleep(0.2)  # der Halter hat den Block weitergereicht
        subprocess.run([sys.executable, "-c", self.c.STOPP_PY, str(self.sperre)], timeout=10)
        self.assertEqual(a.wait(timeout=5), 143)
        frist = time.monotonic() + 5
        while time.monotonic() < frist:
            try:
                os.kill(spieler, 0)
            except ProcessLookupError:
                break
            time.sleep(0.05)
        else:
            os.kill(spieler, 9)
            self.fail("der Player lebt nach dem Stopp noch")
        self.assertEqual((self.sperre.parent / "letzte.pcm").read_bytes(), b"Anfang")

    def test_endet_der_elternprozess_endet_auch_der_player(self):
        # Wie ssh, das beim Stoppwort der eigenen Sitzung fortfällt: stdin bleibt hier offen,
        # nur der Elternprozess endet. Der Player soll nicht erst die Puffer ausspielen
        pid = self.tmp / "player.pid"
        zwischen = subprocess.Popen(
            [sys.executable, "-c", "import subprocess, sys; sys.exit(subprocess.call(sys.argv[1:]))",
             sys.executable, "-c", self.c.SPERRE_PY, str(self.sperre),
             "sh", "-c", f'echo $$ > "{pid}"; exec cat > /dev/null'], stdin=subprocess.PIPE)
        self.prozesse.append(zwischen)
        zwischen.stdin.write(b"Anfang")
        zwischen.stdin.flush()
        frist = time.monotonic() + 5
        while not (pid.exists() and pid.read_text().strip()) and time.monotonic() < frist:
            time.sleep(0.05)
        spieler = int(pid.read_text())
        time.sleep(0.2)
        zwischen.kill()
        zwischen.wait()
        frist = time.monotonic() + 3
        while time.monotonic() < frist:
            try:
                os.kill(spieler, 0)
            except ProcessLookupError:
                break
            time.sleep(0.05)
        else:
            os.kill(spieler, 9)
            self.fail("der Player lebt nach dem Ende des Elternprozesses noch")
        frist = time.monotonic() + 3
        while not (self.sperre.parent / "letzte.pcm").exists() and time.monotonic() < frist:
            time.sleep(0.05)
        self.assertEqual((self.sperre.parent / "letzte.pcm").read_bytes(), b"Anfang")

    def test_obergrenze_beendet_auch_einen_haengenden_player(self):
        pid = self.tmp / "player.pid"
        a = self._player("a", spieler=f'echo $$ > "{pid}"; exec sleep 30')
        a.stdin.write(b"PCM")
        a.stdin.close()  # der Player liest nicht: Er hängt, auch wenn kein Ton mehr kommt
        frist = time.monotonic() + 5
        while not (pid.exists() and pid.read_text().strip()) and time.monotonic() < frist:
            time.sleep(0.05)
        spieler = int(pid.read_text())
        self.assertFalse(self.c._warten(a, 0.3, gnade=2))
        frist = time.monotonic() + 3
        while time.monotonic() < frist:
            try:
                os.kill(spieler, 0)
            except ProcessLookupError:
                break
            time.sleep(0.05)
        else:
            os.kill(spieler, 9)
            self.fail("der Player lebt nach der Obergrenze noch")

    def test_liest_der_halter_eine_datei_schreibt_er_nicht_mit(self):
        # „Nochmal“: Ein Stopp mittendrin soll die letzte Antwort nicht kürzen
        self.sperre.parent.mkdir(parents=True)
        (self.sperre.parent / "letzte.pcm").write_bytes(b"ganze Antwort")
        quelle = self.tmp / "quelle.pcm"
        quelle.write_bytes(b"Anfang")
        with open(quelle, "rb") as eingabe:
            lauf = subprocess.run([sys.executable, "-c", self.c.SPERRE_PY, str(self.sperre),
                                   "sh", "-c", "cat > /dev/null"], stdin=eingabe, timeout=10)
        self.assertEqual(lauf.returncode, 0)
        self.assertEqual((self.sperre.parent / "letzte.pcm").read_bytes(), b"ganze Antwort")
        self.assertEqual(sorted(p.name for p in self.sperre.parent.iterdir()),
                         ["letzte.pcm", "player.lock"])

    def _warten_auf_start(self, name: str) -> None:
        frist = time.monotonic() + 5
        while name not in self._ablauf() and time.monotonic() < frist:
            time.sleep(0.05)
        self.assertIn(name, self._ablauf())

    def test_ohne_ssh_endet_der_wartende_still(self):
        # Ein Stopp beim Warten beendet ssh; sshd baut ab, der Wartende verliert die Eltern
        a = self._player("a", spieler=f'echo "start $1" >> "{self.ablauf}"; exec sleep 30')
        a.stdin.write(b"PCM")
        a.stdin.flush()
        self._warten_auf_start("a")
        eltern = subprocess.Popen(
            [sys.executable, "-c",
             "import subprocess, sys\n"
             "p = subprocess.Popen(sys.argv[1:], stdin=subprocess.PIPE)\n"
             "p.stdin.write(b'PCM'); p.stdin.flush()\n"
             "print(p.pid, flush=True)\n"
             "import time; time.sleep(0.5)\n",  # erst sterben, wenn das Kind wartet
             sys.executable, "-c", self.c.SPERRE_PY, str(self.sperre), "sh", "-c",
             f'echo "start b" >> "{self.ablauf}"'], stdout=subprocess.PIPE, text=True)
        b = int(eltern.stdout.readline())
        eltern.wait(timeout=5)
        eltern.stdout.close()
        frist = time.monotonic() + 5
        while time.monotonic() < frist:
            try:
                os.kill(b, 0)
            except ProcessLookupError:
                break
            time.sleep(0.05)
        else:
            os.kill(b, 9)
            self.fail("der Wartende ohne Eltern lebt noch")
        self.assertIsNone(a.poll())  # der Halter spielt weiter
        self.assertEqual(self._ablauf(), ["start", "a"])

    def test_haengender_halter_wird_abgeloest(self):
        # Ein Player, dessen Verbindung ohne Abbau abriss, wartet ohne Ende auf Ton
        a = self._player("a", spieler=f'echo "start $1" >> "{self.ablauf}"; exec sleep 30')
        a.stdin.write(b"PCM")
        a.stdin.flush()
        self._warten_auf_start("a")
        alt = time.time() - self.c.SPERRE_ALTER - 5
        self.sperre.write_text(f"{a.pid} {alt:.0f}", encoding="utf-8")
        b = self._player("b", dauer=0)
        b.stdin.write(b"PCM")
        b.stdin.close()
        self.assertNotEqual(a.wait(timeout=5), 0)
        self.assertEqual(b.wait(timeout=10), 0)
        self.assertEqual(self._ablauf(), ["start", "a", "start", "b", "ende", "b"])

    def test_ohne_sperrdatei_spielt_er_trotzdem(self):
        self.sperre = self.tmp / "datei" / "player.lock"
        self.sperre.parent.write_text("kein Ordner", encoding="utf-8")
        a = self._player("a", dauer=0)
        a.stdin.write(b"PCM")
        a.stdin.close()
        self.assertEqual(a.wait(timeout=10), 0)
        self.assertEqual(self._ablauf(), ["start", "a", "ende", "a"])

    @unittest.skipUnless(Path("/usr/bin/python3").exists(), "kein /usr/bin/python3")
    def test_platzhalter_von_macos_gilt_nicht_als_python(self):
        # Ohne Command Line Tools öffnete jeder Aufruf von /usr/bin/python3 einen Dialog
        bin_ = self.tmp / "bin"
        bin_.mkdir()
        (bin_ / "uname").write_text("#!/bin/sh\necho Darwin\n", encoding="utf-8")
        for name, rc in (("ohne", 2), ("mit", 0)):
            (bin_ / "xcode-select").write_text(f"#!/bin/sh\nexit {rc}\n", encoding="utf-8")
            for datei in bin_.iterdir():
                datei.chmod(0o755)
            lauf = subprocess.run(["/bin/sh", "-c", f"{self.c.SPERRE_DA} && echo ja || echo nein"],
                                  env={"PATH": f"{bin_}:/usr/bin:/bin"}, capture_output=True,
                                  text=True, timeout=10)
            self.assertEqual(lauf.stdout.strip(), "nein" if name == "ohne" else "ja", name)


class Einstellungsdatei(unittest.TestCase):
    """~/.config/stimmwerk/sprechen.conf: Vorgaben je Gerät, die Umgebung gilt davor."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="konfig"))
        self.datei = self.tmp / ".config" / "stimmwerk" / "sprechen.conf"
        self.datei.parent.mkdir(parents=True)
        self.protokoll = self.tmp / "aufruf.txt"
        (self.tmp / "sprechen.sh").write_text(
            f'printf "%s\\n" "$*" > "{self.protokoll}"\ncat >> "{self.protokoll}"\n',
            encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def _stop(self, env: dict | None = None) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SKRIPT), "stop"],
                              input=json.dumps({"last_assistant_message": "<!-- sprechen: Ja. -->"}),
                              text=True, capture_output=True, timeout=30,
                              env={"HOME": str(self.tmp), "PATH": "/usr/bin:/bin",
                                   "STIMMWERK_DIR": str(self.tmp), **(env or {})})

    def _wiedergabe(self) -> str:
        return "".join(p.read_text(encoding="utf-8") for p in self.tmp.rglob("wiedergabe.log"))

    def test_gescheiterte_uebergabe_steht_im_protokoll(self):
        # stderr eines Hooks im Hintergrund zeigt Claude Code nicht
        ruhe = {"XDG_RUNTIME_DIR": str(self.tmp / "run")}
        self._stop(ruhe)
        self.assertIn('"uebergabe_ms"', self._wiedergabe())
        self.assertNotIn("ohne Ton", self._wiedergabe())
        (self.tmp / "sprechen.sh").write_text('echo "Dienst nicht erreichbar" >&2; exit 1\n',
                                              encoding="utf-8")
        for datei in self.tmp.rglob("wiedergabe.log"):
            datei.unlink()
        self.assertEqual(self._stop(ruhe).returncode, 0)
        self.assertIn("Antwort ohne Ton, sprechen.sh: Dienst nicht erreichbar",
                      self._wiedergabe())
        self.assertNotIn("Kette:", self._wiedergabe())  # sähe aus wie eine Übergabe

    def test_zeitlimit_ohne_befehlszeile_im_protokoll(self):
        import claude_sprechen as c
        gemeldet: list[str] = []
        ablauf = subprocess.TimeoutExpired(["sprechen.sh", "--ansage", "Geheimes Projekt"], 30)
        with mock.patch.object(c.subprocess, "run", side_effect=ablauf):
            self.assertEqual(c.aufrufen(["-"], "Text", gemeldet.append), 1)
        self.assertEqual(gemeldet, [f"sprechen.sh nach {c.TIMEOUT} s nicht fertig"])

    def test_datei_setzt_vorgaben_und_die_umgebung_gilt_davor(self):
        self.datei.write_text("# Stimme dieses Geräts\nSPRECHEN_STIMME=dozent\n"
                              "SPRECHEN_LAUTER = 12  # neben Musik\n", encoding="utf-8")
        lauf = self._stop()
        self.assertEqual(lauf.returncode, 0)
        self.assertEqual(ohne_kennung(self.protokoll.read_text(encoding="utf-8")),
                         "-v dozent -t 1.0 --lauter 12 -\nJa.")
        self._stop({"SPRECHEN_STIMME": "erzaehler"})
        self.assertTrue(self.protokoll.read_text(encoding="utf-8").startswith("-v erzaehler "))

    def test_werte_wie_in_der_shell(self):
        import claude_sprechen
        self.datei.write_text(
            "SPRECHEN_GERAETE='hier notebook'\n"
            'SPRECHEN_ENTFERNT_REPO="~/repos/stimmwerk"\n'
            "SPRECHEN_PLAYER=sh -c 'cat > /dev/null'\n"
            "SPRECHEN_UNTERBRECHEN=\n", encoding="utf-8")
        werte, meldungen = claude_sprechen.konfig_lesen(self.datei)
        self.assertEqual(meldungen, [])
        self.assertEqual(werte["SPRECHEN_GERAETE"], "hier notebook")
        self.assertEqual(werte["SPRECHEN_ENTFERNT_REPO"], "~/repos/stimmwerk")
        self.assertEqual(werte["SPRECHEN_UNTERBRECHEN"], "")
        import shlex
        self.assertEqual(shlex.split(werte["SPRECHEN_PLAYER"]), ["sh", "-c", "cat > /dev/null"])

    def test_falsche_zeilen_gelten_nicht_und_brechen_nichts_ab(self):
        import claude_sprechen
        self.datei.write_text("SPRECHEN_AUS=1\nSPRECHEN_STIMM=dozent\nkeine Zuweisung\n"
                              "SPRECHEN_STIMME='offen\nSPRECHEN_TEMPO=1.3\n", encoding="utf-8")
        werte, meldungen = claude_sprechen.konfig_lesen(self.datei)
        self.assertEqual(werte, {"SPRECHEN_TEMPO": "1.3"})
        self.assertEqual(len(meldungen), 4, meldungen)
        self.assertIn("SPRECHEN_AUS gehört in die Umgebung", meldungen[0])
        lauf = self._stop()
        self.assertEqual(lauf.returncode, 0)
        # SPRECHEN_AUS aus der Datei macht nicht stumm, der Rest gilt
        self.assertEqual(ohne_kennung(self.protokoll.read_text(encoding="utf-8")),
                         "-v kollege -t 1.3 --lauter 8 -\nJa.")
        self.assertIn("Einstellungen: Zeile 1", lauf.stderr)

    def test_ohne_datei_wie_bisher(self):
        self.datei.unlink(missing_ok=True)
        lauf = self._stop()
        self.assertEqual((lauf.returncode, lauf.stderr), (0, ""))
        self.assertEqual(ohne_kennung(self.protokoll.read_text(encoding="utf-8")),
                         "-v kollege -t 1.0 --lauter 8 -\nJa.")

    def test_unlesbare_datei(self):
        import claude_sprechen
        self.datei.write_bytes(b"\xff\xfe")
        werte, meldungen = claude_sprechen.konfig_lesen(self.datei)
        self.assertEqual(werte, {})
        self.assertIn("nicht lesbar", meldungen[0])
        self.datei.unlink()
        self.datei.mkdir()
        werte, meldungen = claude_sprechen.konfig_lesen(self.datei)
        self.assertEqual(werte, {})
        self.assertIn("keine Datei", meldungen[0])

    def test_kommentar_nur_am_wortanfang(self):
        import claude_sprechen
        # Mit BOM, wie ein Editor unter Windows die Datei schreibt
        self.datei.write_text("﻿SPRECHEN_ENTFERNT=mac#2 # Kommentar\n"
                              "SPRECHEN_PLAYER='a # b' c\\ #d\n"
                              "SPRECHEN_STIMME=#nur Kommentar\n", encoding="utf-8")
        werte, meldungen = claude_sprechen.konfig_lesen(self.datei)
        self.assertEqual(meldungen, [])
        self.assertEqual(werte, {"SPRECHEN_ENTFERNT": "mac#2",
                                 "SPRECHEN_PLAYER": "'a # b' 'c #d'",
                                 "SPRECHEN_STIMME": ""})

    def test_nullzeichen_endet_nicht_mit_traceback(self):
        self.datei.write_bytes(b"SPRECHEN_STIMME=a\x00b\nSPRECHEN_TEMPO=1.3\n")
        lauf = self._stop()
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        self.assertIn("Nullzeichen", lauf.stderr)
        self.assertEqual(ohne_kennung(self.protokoll.read_text(encoding="utf-8")),
                         "-v kollege -t 1.3 --lauter 8 -\nJa.")

    def test_stoppwort_nimmt_das_praefix_des_stop_hooks_vor_der_datei(self):
        import claude_sprechen
        self.datei.write_text("SPRECHEN_GERAETE='aus-datei'\n", encoding="utf-8")
        (self.tmp / ".claude").mkdir()
        settings = self.tmp / ".claude" / "settings.json"
        skript = "python3 x/integrationen/claude-code/claude_sprechen.py"
        settings.write_text(json.dumps({"hooks": {
            "Stop": [{"hooks": [{"type": "command",
                                 "command": f"SPRECHEN_GERAETE='notebook mac' {skript} stop"}]}],
            "UserPromptSubmit": [{"hooks": [{"type": "command",
                                             "command": f"{skript} prompt"}]}]}}),
            encoding="utf-8")
        umgebung = {"HOME": str(self.tmp), "PATH": "/usr/bin:/bin"}
        with mock.patch.dict(os.environ, umgebung, clear=True), \
                mock.patch.object(claude_sprechen, "AUS_DATEI", set()):
            claude_sprechen.konfig_anwenden()
            self.assertEqual(os.environ["SPRECHEN_GERAETE"], "aus-datei")
            self.assertEqual(claude_sprechen.stopp_geraete(), ["notebook", "mac"])
            # Ohne Präfix gilt die Datei, ohne lesbare settings.json ebenso
            settings.write_text("{}", encoding="utf-8")
            self.assertEqual(claude_sprechen.stopp_geraete(), ["aus-datei"])
            settings.unlink()
            self.assertEqual(claude_sprechen.stopp_geraete(), ["aus-datei"])
        # Die Umgebung des Prompt-Hooks selbst gilt vor beidem
        with mock.patch.dict(os.environ, {**umgebung, "SPRECHEN_GERAETE": "hier"}, clear=True), \
                mock.patch.object(claude_sprechen, "AUS_DATEI", set()):
            claude_sprechen.konfig_anwenden()
            self.assertEqual(claude_sprechen.stopp_geraete(), ["hier"])


class Tastenkuerzel(unittest.TestCase):
    """taste-stopp und nochmal auf dem Gerät, das spielt; HOME im Testordner, dort liegen
    player.lock und letzte.pcm."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="taste"))
        self.ordner = self.tmp / ".cache" / "stimmwerk"
        self.ordner.mkdir(parents=True)
        self.protokoll = self.tmp / "aufruf.txt"
        (self.tmp / "sprechen.sh").write_text(f'printf "%s\\n" "$*" >> "{self.protokoll}"\n',
                                              encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def _lauf(self, befehl: str, env: dict | None = None) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SKRIPT), befehl], stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=30,
                              env={"HOME": str(self.tmp), "PATH": "/usr/bin:/bin",
                                   "STIMMWERK_DIR": str(self.tmp), **(env or {})})

    def test_nochmal_spielt_die_letzte_antwort_unter_der_sperre(self):
        (self.ordner / "letzte.pcm").write_bytes(b"PCM-letzte")
        gespielt = self.tmp / "gespielt.pcm"
        lauf = self._lauf("nochmal", {"SPRECHEN_PLAYER": f"sh -c 'cat > {gespielt}'"})
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        frist = time.monotonic() + 10
        while (gespielt.read_bytes() if gespielt.exists() else b"") != b"PCM-letzte":
            if time.monotonic() > frist:
                self.fail("nochmal spielte nichts")
            time.sleep(0.05)
        # Der Halter hat die Sperre genommen: Seine PID steht in der Datei
        frist = time.monotonic() + 5
        while not (self.ordner / "player.lock").read_text().strip() and time.monotonic() < frist:
            time.sleep(0.05)
        self.assertRegex((self.ordner / "player.lock").read_text(), r"^\d+ \d+$")

    def test_nochmal_ohne_antwort(self):
        lauf = self._lauf("nochmal", {"SPRECHEN_PLAYER": "cat"})
        self.assertEqual(lauf.returncode, 1)
        self.assertIn("Noch keine Antwort", lauf.stderr)

    def test_stopp_trifft_den_halter_und_den_dienst_hier(self):
        import claude_sprechen
        halter = subprocess.Popen([sys.executable, "-c", claude_sprechen.SPERRE_PY,
                                   str(self.ordner / "player.lock"), "sleep", "30"],
                                  stdin=subprocess.PIPE)
        try:
            halter.stdin.write(b"PCM")
            halter.stdin.flush()
            frist = time.monotonic() + 5
            while (not (self.ordner / "player.lock").exists()
                   or not (self.ordner / "player.lock").read_text().strip()):
                if time.monotonic() > frist:
                    self.fail("der Halter nahm die Sperre nicht")
                time.sleep(0.05)
            # Ohne .venv läuft hier kein Dienst: kein Aufruf von sprechen.sh
            self.assertEqual(self._lauf("taste-stopp").returncode, 0)
            self.assertEqual(halter.wait(timeout=5), 143)
            self.assertFalse(self.protokoll.exists())
        finally:
            halter.kill()
            halter.wait()
            halter.stdin.close()
        (self.tmp / ".venv" / "bin").mkdir(parents=True)
        (self.tmp / ".venv" / "bin" / "python").write_text("", encoding="utf-8")
        self.assertEqual(self._lauf("taste-stopp").returncode, 0)
        self.assertEqual(self.protokoll.read_text(encoding="utf-8"),
                         "--stopp --quelle tastenkuerzel --sonst-aktuell\n")

    def test_spielte_der_dienst_bleibt_der_naechste_halter(self):
        # Der Dienst hielt die Sperre und gab sie mit dem Stopp frei; wer sie danach nimmt,
        # wartete nur und bleibt. Meldet der Dienst nichts, trifft der Stopp den Halter
        import claude_sprechen
        (self.tmp / ".venv" / "bin").mkdir(parents=True)
        (self.tmp / ".venv" / "bin" / "python").write_text("", encoding="utf-8")
        for antwort, rc in (("aktuell", None), ("nichts", 143)):
            with self.subTest(antwort=antwort):
                (self.tmp / "sprechen.sh").write_text(f"echo {antwort}\n", encoding="utf-8")
                (self.ordner / "player.lock").write_text("", encoding="utf-8")
                halter = subprocess.Popen([sys.executable, "-c", claude_sprechen.SPERRE_PY,
                                           str(self.ordner / "player.lock"), "sleep", "30"],
                                          stdin=subprocess.PIPE)
                try:
                    halter.stdin.write(b"PCM")
                    halter.stdin.flush()
                    frist = time.monotonic() + 5
                    while not (self.ordner / "player.lock").read_text().strip():
                        if time.monotonic() > frist:
                            self.fail("der Halter nahm die Sperre nicht")
                        time.sleep(0.05)
                    self.assertEqual(self._lauf("taste-stopp").returncode, 0)
                    if rc is None:
                        time.sleep(0.3)
                        self.assertIsNone(halter.poll())
                    else:
                        self.assertEqual(halter.wait(timeout=5), rc)
                finally:
                    halter.kill()
                    halter.wait()
                    halter.stdin.close()

    def test_taste_stumm_schaltet_um_und_nochmal_bleibt_still(self):
        lauf = self._lauf("taste-stumm")
        self.assertEqual((lauf.returncode, lauf.stdout.strip()),
                         (0, "Gesprächsmodus: stumm hier. /sprechen laut hebt es auf."))
        self.assertRegex((self.ordner / "stumm").read_text(encoding="utf-8"), r"^\d+\n$")
        (self.ordner / "letzte.pcm").write_bytes(b"PCM-letzte")
        lauf = self._lauf("nochmal", {"SPRECHEN_PLAYER": "cat"})
        self.assertEqual(lauf.returncode, 1)
        self.assertIn("stumm geschaltet", lauf.stderr)
        lauf = self._lauf("taste-stumm")
        self.assertEqual(lauf.stdout.strip(), "Gesprächsmodus: wieder laut hier.")
        self.assertFalse((self.ordner / "stumm").exists())


class Verlauf(unittest.TestCase):
    """Verlauf der Sprechmarken: Stop- und Notification-Hook schreiben, verlauf listet und
    löscht, nochmal N und --kennung vertonen neu. HOME im Testordner, ein falsches sprechen.sh
    schreibt Argumente und stdin mit."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="verlauf"))
        self.protokoll = self.tmp / "aufruf.txt"
        (self.tmp / "sprechen.sh").write_text(
            f'printf "%s\\n" "$*" > "{self.protokoll}"\ncat >> "{self.protokoll}"\n',
            encoding="utf-8")
        self.ordner = self.tmp / ".cache" / "stimmwerk" / "verlauf"

    def tearDown(self):
        for pfad in (self.ordner, self.ordner.parent):
            if pfad.exists():
                pfad.chmod(0o700)
        shutil.rmtree(self.tmp)

    def _env(self) -> dict:
        return {"STIMMWERK_DIR": str(self.tmp), "PATH": "/usr/bin:/bin", "HOME": str(self.tmp),
                "XDG_RUNTIME_DIR": str(self.tmp / "run")}

    def _lauf(self, *argumente: str, eingabe: dict | None = None) -> subprocess.CompletedProcess:
        self.protokoll.unlink(missing_ok=True)
        return subprocess.run([sys.executable, str(SKRIPT), *argumente],
                              input=json.dumps(eingabe or {}), text=True, capture_output=True,
                              env=self._env(), timeout=30)

    def _aufruf(self) -> str:
        return self.protokoll.read_text(encoding="utf-8") if self.protokoll.exists() else ""

    def _eintraege(self) -> list[dict]:
        if not self.ordner.exists():
            return []
        return [json.loads(p.read_text(encoding="utf-8"))
                for p in sorted(self.ordner.glob("*.json"))]

    def _anlegen(self, kennung: str, zeit: float, text: str, **felder) -> None:
        self.ordner.mkdir(parents=True, exist_ok=True)
        (self.ordner / f"{kennung}.json").write_text(json.dumps(
            {"zeit": zeit, "projekt": "notizen", "stimme": "kollege", "quelle": "abc",
             "text": text, "still": "", **felder}), encoding="utf-8")

    def _liste(self, *argumente: str) -> dict:
        lauf = self._lauf("verlauf", "--json", *argumente)
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        return json.loads(lauf.stdout)

    def test_stop_mit_marke_legt_einen_eintrag_an(self):
        lauf = self._lauf("stop", eingabe={"session_id": "abc", "cwd": "/x/projekte/notizen",
                                           "last_assistant_message": "Text <!-- sprechen: Hallo. -->"})
        self.assertEqual(lauf.returncode, 0)
        self.assertTrue(self._aufruf().endswith("\nHallo."))
        [eintrag] = self._eintraege()
        self.assertEqual({k: eintrag[k] for k in ("projekt", "stimme", "quelle", "text", "still")},
                         {"projekt": "notizen", "stimme": "kollege", "quelle": "abc",
                          "text": "Hallo.", "still": ""})
        self.assertAlmostEqual(eintrag["zeit"], time.time(), delta=60)
        self.assertEqual(self.ordner.stat().st_mode & 0o777, 0o700)
        [datei] = self.ordner.iterdir()
        self.assertEqual(datei.stat().st_mode & 0o777, 0o600)
        self.assertRegex(datei.name, r"^\d+-\d+\.json$")

    def test_marke_mit_zugangsdaten_kommt_nicht_in_den_verlauf(self):
        # Der Ersatzsatz klingt; weder die Marke noch die ganze Antwort darf gespeichert sein
        geheim = "ghp_abcdefghijklmnopqrstuvwxyz0123"
        self._lauf("start", eingabe={"session_id": "abc", "source": "startup"})
        self._lauf("stop", eingabe={
            "session_id": "abc", "cwd": "/x/projekte/notizen",
            "last_assistant_message": f"Der Token ist {geheim}.\n<!-- sprechen: Nimm {geheim}. -->"})
        self.assertTrue(self._aufruf().endswith("Fertig, die Antwort steht im Text."))
        self.assertEqual(self._eintraege(), [])

    def test_feste_saetze_kommen_nicht_in_den_verlauf(self):
        # Gesprächsmodus an, Antwort ohne Marke: Der Ersatzsatz klingt und kommt mit der ganzen
        # Antwort in den Verlauf, damit sich gerade diese ganz vorlesen lässt
        self._lauf("start", eingabe={"session_id": "abc", "source": "startup"})
        self._lauf("stop", eingabe={"session_id": "abc", "last_assistant_message": "Text."})
        self.assertTrue(self._aufruf().endswith("Fertig, die Antwort steht im Text."))
        self.assertEqual([(e["text"], e["antwort"]) for e in self._eintraege()],
                         [("Fertig, die Antwort steht im Text.", "Text.")])
        shutil.rmtree(self.ordner)
        # Ein Hinweis ohne Marke davor ebenso
        transkript = self.tmp / "sitzung.jsonl"
        transkript.write_text(json.dumps(START) + "\n", encoding="utf-8")
        hinweis = {"session_id": "abc", "notification_type": "permission_prompt",
                   "message": "Claude needs your permission", "transcript_path": str(transkript)}
        self._lauf("notification", eingabe=hinweis)
        self.assertTrue(self._aufruf().endswith("Claude wartet auf deine Freigabe."))
        self.assertEqual(self._eintraege(), [])
        # Mit Marke davor kommt nur die Marke hinein, nicht der feste Satz
        frage = {"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "text", "text": "Fertig. <!-- sprechen: Darf ich posten? -->"},
            {"type": "tool_use", "name": "AskUserQuestion", "input": {}}]}}
        transkript.write_text(json.dumps(START) + "\n" + json.dumps(frage) + "\n",
                              encoding="utf-8")
        self._lauf("notification", eingabe=hinweis)
        self.assertTrue(self._aufruf().endswith("Darf ich posten? Claude wartet auf deine Freigabe."))
        self.assertEqual([e["text"] for e in self._eintraege()], ["Darf ich posten?"])
        self.assertNotIn("antwort", self._eintraege()[0])
        # Der Stop-Hook danach spricht die Marke nicht noch einmal und merkt sie nicht doppelt;
        # die ganze Antwort trägt er in den Eintrag der Rückfrage nach
        self._lauf("stop", eingabe={"session_id": "abc", "last_assistant_message":
                                    "Fertig. <!-- sprechen: Darf ich posten? -->"})
        [eintrag] = self._eintraege()
        self.assertEqual(eintrag["antwort"], "Fertig. <!-- sprechen: Darf ich posten? -->")

    def test_stumm_vermerkt_die_stille_antwort(self):
        (self.tmp / ".cache" / "stimmwerk").mkdir(parents=True)
        (self.tmp / ".cache" / "stimmwerk" / "stumm").touch()
        self._lauf("stop", eingabe={"session_id": "abc",
                                    "last_assistant_message": "<!-- sprechen: Still. -->"})
        self.assertEqual(self._aufruf(), "")
        self.assertEqual([(e["text"], e["still"]) for e in self._eintraege()], [("Still.", "stumm")])
        lauf = self._lauf("verlauf")
        self.assertIn("(nicht gespielt) Still.", lauf.stdout)

    def test_verlauf_ohne_ordner_ist_leer(self):
        self.assertEqual(self._liste(), {"ok": True, "weitere": 0, "eintraege": []})
        self.assertIn("leer", self._lauf("verlauf").stdout)

    @unittest.skipIf(getattr(os, "geteuid", lambda: 1)() == 0, "root liest jeden Ordner")
    def test_nicht_lesbarer_verlauf_ist_ein_fehler(self):
        self._anlegen("1-1", 1.0, "Eins.")
        self.ordner.chmod(0)
        lauf = self._lauf("verlauf", "--json")
        self.assertEqual(lauf.returncode, 1)
        self.assertFalse(json.loads(lauf.stdout)["ok"])
        self.assertEqual(self._lauf("nochmal", "1").returncode, 1)

    def test_liste_neueste_zuerst_mit_anzahl_und_kurzem_anfang(self):
        jetzt = time.time()
        lang = "Das ist ein langer Satz, " * 6
        self._anlegen("1000-1", jetzt - 3 * 24 * 3600, "Alt.")
        self._anlegen("3000-1", jetzt, lang)
        self._anlegen("2000-1", jetzt - 60, "Mitte.", still="kein-geraet")
        (self.ordner / "4000-1.json").write_text("kaputt", encoding="utf-8")
        (self.ordner / "fremd.json").write_text("{}", encoding="utf-8")
        liste = self._liste()
        self.assertEqual([e["kennung"] for e in liste["eintraege"]], ["3000-1", "2000-1", "1000-1"])
        neu, mitte, alt = liste["eintraege"]
        self.assertRegex(neu["wann"], r"^\d\d:\d\d$")
        self.assertRegex(alt["wann"], r"^\d\d\.\d\d\. \d\d:\d\d$")
        self.assertEqual(neu["text"], lang)
        self.assertTrue(neu["anfang"].endswith(" …"), neu["anfang"])
        self.assertLessEqual(len(neu["anfang"]), 62)
        self.assertTrue(lang.startswith(neu["anfang"][:-2]))
        self.assertEqual((mitte["anfang"], mitte["still"], mitte["projekt"]),
                         ("Mitte.", "kein-geraet", "notizen"))
        teil = self._liste("--anzahl", "1")
        self.assertEqual(([e["kennung"] for e in teil["eintraege"]], teil["weitere"]),
                         (["3000-1"], 2))

    def test_falscher_aufruf_endet_mit_2(self):
        self.assertEqual(self._lauf("verlauf", "--anzahl", "-1").returncode, 2)
        self.assertEqual(self._lauf("verlauf", "--gibt-es-nicht").returncode, 2)
        self.assertEqual(self._lauf("nochmal", "2", "--kennung", "1-1").returncode, 2)

    def test_loeschen(self):
        self._anlegen("1-1", 1.0, "Eins.")
        self._anlegen("2-1", 2.0, "Zwei.")
        lauf = self._lauf("verlauf", "--loeschen", "--json")
        self.assertEqual((lauf.returncode, json.loads(lauf.stdout)),
                         (0, {"ok": True, "geloescht": 2}))
        self.assertFalse(self.ordner.exists())
        lauf = self._lauf("verlauf", "--loeschen")
        self.assertIn("0 Einträge gelöscht", lauf.stdout)

    def test_alte_eintraege_raeumt_das_naechste_schreiben_weg(self):
        self._anlegen("1-1", 1.0, "Alt.")
        alt = time.time() - 8 * 24 * 3600
        os.utime(self.ordner / "1-1.json", (alt, alt))
        self._lauf("stop", eingabe={"session_id": "abc",
                                    "last_assistant_message": "<!-- sprechen: Neu. -->"})
        self.assertEqual([e["text"] for e in self._eintraege()], ["Neu."])

    def test_hoechstzahl(self):
        import claude_sprechen
        with mock.patch.dict(os.environ, {"HOME": str(self.tmp)}), \
                mock.patch.object(claude_sprechen, "VERLAUF_MAX", 3):
            kennungen = [claude_sprechen.verlauf_merken({}, f"Text {i}.", "kollege")
                         for i in range(5)]
            self.assertEqual([e["kennung"] for e in claude_sprechen.verlauf_lesen()],
                             kennungen[:1:-1])

    def test_nochmal_vertont_einen_eintrag_neu(self):
        self._anlegen("1000-1", 1.0, "Älter.", stimme="dozent")
        self._anlegen("2000-1", 2.0, "Neuer.")
        lauf = self._lauf("nochmal", "--kennung", "1000-1")
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        # Stimme aus dem Eintrag, Quelle verlauf, keine Ansage
        self.assertEqual(self._aufruf(), "-v dozent -t 1.0 --lauter 8 --quelle verlauf -\nÄlter.")
        self.assertEqual(self._lauf("nochmal", "1").returncode, 0)
        self.assertTrue(self._aufruf().endswith("\nNeuer."))
        self.assertEqual(self._lauf("nochmal", "2").returncode, 0)
        self.assertTrue(self._aufruf().endswith("\nÄlter."))
        # Neu vertonen schreibt keinen neuen Eintrag
        self.assertEqual(len(self._eintraege()), 2)

    def test_nochmal_ohne_passenden_eintrag(self):
        self._anlegen("1000-1", 1.0, "Eins.")
        for argumente in (["--kennung", "9-9"], ["--kennung", "../1000-1"], ["3"]):
            lauf = self._lauf("nochmal", *argumente)
            self.assertEqual(lauf.returncode, 1, argumente)
            self.assertEqual(self._aufruf(), "", argumente)
        self.assertEqual(self._lauf("nochmal", "0").returncode, 2)

    def test_nochmal_bei_stummem_geraet(self):
        self._anlegen("1000-1", 1.0, "Eins.")
        (self.ordner.parent / "stumm").touch()
        lauf = self._lauf("nochmal", "1")
        self.assertEqual((lauf.returncode, self._aufruf()), (1, ""))
        self.assertIn("stumm", lauf.stderr)

    def test_hook_sagt_dem_dienst_dass_er_selbst_merkt(self):
        # sprechdienst.py schreibt sonst einen zweiten Eintrag, wenn Claude Code in einer
        # ssh-Sitzung läuft (fremden_auftrag_merken)
        (self.tmp / "sprechen.sh").write_text(
            f'printf "%s\\n" "$SPRECHEN_VERLAUF_GEMERKT" > "{self.protokoll}"\n', encoding="utf-8")
        self._lauf("stop", eingabe={"session_id": "abc",
                                    "last_assistant_message": "<!-- sprechen: Hallo. -->"})
        self.assertEqual(self._aufruf(), "1\n")

    def test_nochmal_liest_die_einstellungsdatei(self):
        self._anlegen("1000-1", 1.0, "Eins.")
        konfig = self.tmp / ".config" / "stimmwerk" / "sprechen.conf"
        konfig.parent.mkdir(parents=True)
        konfig.write_text("SPRECHEN_TEMPO=1.3\n", encoding="utf-8")
        self.assertEqual(self._lauf("nochmal", "1").returncode, 0)
        self.assertTrue(self._aufruf().startswith("-v kollege -t 1.3 "), self._aufruf())

    # --- Ganze Antwort (nochmal --ganz, /sprechen ganz) -----------------------------------

    def test_stop_merkt_die_ganze_antwort(self):
        antwort = "| a | b |\n|---|---|\n| x | y |\n\n<!-- sprechen: Hallo. -->"
        self._lauf("stop", eingabe={"session_id": "abc", "last_assistant_message": antwort})
        [eintrag] = self._eintraege()
        self.assertEqual((eintrag["text"], eintrag["antwort"]), ("Hallo.", antwort))
        [gezeigt] = self._liste()["eintraege"]
        self.assertTrue(gezeigt["ganz"])
        self.assertNotIn("antwort", gezeigt)  # die App bekommt nur das Merkmal
        lauf = self._lauf("verlauf")
        self.assertRegex(lauf.stdout, r"^\s+1\+ ")
        self.assertIn("nochmal --ganz N", lauf.stdout)

    def test_ohne_ganze_antwort_kein_merkmal(self):
        self._anlegen("1000-1", 1.0, "Eins.")
        self.assertFalse(self._liste()["eintraege"][0]["ganz"])
        self.assertNotIn("--ganz", self._lauf("verlauf").stdout)

    def test_lange_antwort_gekuerzt_gespeichert(self):
        antwort = "x" * 40000 + "\n<!-- sprechen: Hallo. -->"
        self._lauf("stop", eingabe={"session_id": "abc", "last_assistant_message": antwort})
        self.assertEqual(len(self._eintraege()[0]["antwort"]), 32000)

    def test_nochmal_ganz_liest_die_aufbereitete_antwort(self):
        self._anlegen("1000-1", 1.0, "Alt.", stimme="dozent",
                      antwort="Alte Antwort mit `code`.\n<!-- sprechen: Alt. -->")
        self._anlegen("2000-1", 2.0, "Neu.", antwort="## Titel\n- Punkt\n<!-- sprechen: Neu. -->")
        lauf = self._lauf("nochmal", "--ganz")
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        self.assertEqual(self._aufruf(),
                         "-v kollege -t 1.0 --lauter 8 --quelle verlauf -\nTitel.\n\nPunkt.")
        self.assertEqual(self._lauf("nochmal", "--ganz", "2").returncode, 0)
        self.assertEqual(self._aufruf(), "-v dozent -t 1.0 --lauter 8 --quelle verlauf -\n"
                         "Alte Antwort mit code.")
        self.assertEqual(self._lauf("nochmal", "--ganz", "--kennung", "2000-1").returncode, 0)
        self.assertTrue(self._aufruf().endswith("\nTitel.\n\nPunkt."))
        self.assertEqual(len(self._eintraege()), 2)

    def test_nochmal_ganz_ohne_antwort_ueberspringt_nicht(self):
        # Der neueste Eintrag zählt, auch ohne ganze Antwort; eine ältere klingt nicht still
        self._anlegen("1000-1", 1.0, "Alt.", antwort="Alte Antwort.")
        self._anlegen("2000-1", 2.0, "Neu.")
        lauf = self._lauf("nochmal", "--ganz")
        self.assertEqual((lauf.returncode, self._aufruf()), (1, ""))
        self.assertIn("nur die Kurzfassung", lauf.stderr)
        self._anlegen("3000-1", 3.0, "Code.", antwort="```\nx\n```\n<!-- sprechen: Code. -->")
        self._anlegen("4000-1", 4.0, "Leer.", antwort="<!-- sprechen: Leer. -->")
        lauf = self._lauf("nochmal", "--ganz")
        self.assertEqual((lauf.returncode, self._aufruf()), (1, ""))
        self.assertIn("nichts zum Vorlesen", lauf.stderr)
        # Ein Codeblock allein ist etwas zum Vorlesen: der Satz, dass er im Text steht
        self.assertEqual(self._lauf("nochmal", "--ganz", "2").returncode, 0)

    def test_nochmal_ganz_bei_leerem_verlauf_und_stumm(self):
        lauf = self._lauf("nochmal", "--ganz")
        self.assertEqual(lauf.returncode, 1)
        self.assertIn("Der Verlauf ist leer", lauf.stderr)
        self._anlegen("1000-1", 1.0, "Eins.", antwort="Eins ganz.")
        (self.ordner.parent / "stumm").touch()
        lauf = self._lauf("nochmal", "--ganz")
        self.assertEqual((lauf.returncode, self._aufruf()), (1, ""))
        self.assertIn("stumm", lauf.stderr)

    def test_zug_von_sprechen_ganz_merkt_keine_antwort(self):
        # Sonst läse nochmal --ganz danach nur „Ich lese … vor“
        self._lauf("start", eingabe={"session_id": "abc", "source": "startup"})
        self.assertEqual(self._lauf("prompt", eingabe={"session_id": "abc",
                                                       "prompt": "/sprechen ganz"}).stdout, "")
        self._lauf("stop", eingabe={"session_id": "abc", "last_assistant_message":
                                    "Ich lese vor.\n<!-- sprechen: Die lange Fassung. -->"})
        self.assertEqual([("antwort" in e, e["text"]) for e in self._eintraege()],
                         [(False, "Die lange Fassung.")])
        # Der nächste Zug merkt wieder
        self._lauf("prompt", eingabe={"session_id": "abc", "prompt": "Weiter"})
        self._lauf("stop", eingabe={"session_id": "abc",
                                    "last_assistant_message": "Neu.\n<!-- sprechen: Neu. -->"})
        self.assertTrue(self._eintraege()[-1].get("antwort"))
        # Eine andere Eingabe nach /sprechen ganz hebt den Vermerk auf, auch ohne Stop dazwischen
        self._lauf("prompt", eingabe={"session_id": "abc", "prompt": "/sprechen ganz"})
        self._lauf("prompt", eingabe={"session_id": "abc", "prompt": "Doch nicht"})
        self._lauf("stop", eingabe={"session_id": "abc",
                                    "last_assistant_message": "Zwei.\n<!-- sprechen: Zwei. -->"})
        self.assertTrue(self._eintraege()[-1].get("antwort"))

    def test_verlauf_ergaenzen_nur_passender_eintrag(self):
        sys.path.insert(0, str(SKRIPT.parent))
        import claude_sprechen as c
        with mock.patch.dict(os.environ, {"HOME": str(self.tmp)}):
            jetzt = time.time()
            self._anlegen("1000-1", jetzt - 10, "Frage?")
            self._anlegen("2000-1", jetzt - 5, "Frage?", quelle="andere")
            self._anlegen("3000-1", jetzt - 2 * 24 * 3600, "Alt?")
            c.verlauf_ergaenzen("abc", "Frage?", "Ganze Antwort.")
            c.verlauf_ergaenzen("abc", "Alt?", "Zu spät.")
            c.verlauf_ergaenzen("abc", "Gibt es nicht", "Nichts.")
        eintraege = {e["text"] + e["quelle"]: e.get("antwort") for e in self._eintraege()}
        self.assertEqual(eintraege, {"Frage?abc": "Ganze Antwort.", "Frage?andere": None,
                                     "Alt?abc": None})


class Pause(unittest.TestCase):
    """taste-pause und was in der Pause des Dienstes anders ist. HOME im Testordner, ein falsches
    sprechen.sh; die Zustandsdatei des Dienstes schreibt der Test."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="pause"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.protokoll = self.tmp / "aufruf.txt"
        self.zustand = self.tmp / "dienst.zustand"
        self._dienst('echo "Angehalten."')
        (self.tmp / "bin").mkdir()
        # Dieses Gerät ist gerade in Benutzung, auch in der CI
        self._programm("ioreg", "echo '\"HIDIdleTime\" = 1000000000'")
        self.env = {"STIMMWERK_DIR": str(self.tmp), "PATH": f"{self.tmp / 'bin'}:/usr/bin:/bin",
                    "HOME": str(self.tmp),
                    "XDG_RUNTIME_DIR": str(self.tmp / "run"),
                    "SPRECHDIENST_SOCKET": str(self.tmp / "dienst.sock")}

    def _dienst(self, rumpf: str) -> None:
        (self.tmp / "sprechen.sh").write_text(
            f'printf "%s\\n" "$*" >> "{self.protokoll}"\n{rumpf}\n', encoding="utf-8")

    def _programm(self, name: str, rumpf: str) -> None:
        datei = self.tmp / "bin" / name
        datei.write_text(f"#!/bin/sh\n{rumpf}\n", encoding="utf-8")
        datei.chmod(0o755)

    def _python(self) -> None:
        (self.tmp / ".venv" / "bin").mkdir(parents=True)
        (self.tmp / ".venv" / "bin" / "python").write_text("", encoding="utf-8")

    def _pausiert(self, feld: str = "pause", pid: int | None = None) -> None:
        self.zustand.write_text(json.dumps({"pid": pid or os.getpid(), feld: {}}),
                                encoding="utf-8")

    def _lauf(self, *argumente: str, eingabe: dict | None = None) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SKRIPT), *argumente],
                              input=json.dumps(eingabe or {}), text=True, capture_output=True,
                              env=self.env, timeout=30)

    def test_taste_pause_reicht_satz_und_ablehnung_weiter(self):
        # Ohne .venv läuft hier kein Dienst, etwa auf einem Gerät, das nur abspielt
        lauf = self._lauf("taste-pause")
        self.assertEqual((lauf.returncode, lauf.stdout, self.protokoll.exists()), (1, "", False))
        self.assertIn("nur auf einem Gerät", lauf.stderr)
        self._python()
        lauf = self._lauf("taste-pause")
        self.assertEqual((lauf.returncode, lauf.stdout), (0, "Angehalten.\n"))
        self.assertEqual(self.protokoll.read_text(encoding="utf-8"), "--pause-umschalten\n")
        self._dienst('echo "12:00:00 Davor" >&2; echo "12:00:01 Nichts da" >&2; exit 1')
        lauf = self._lauf("taste-pause")
        self.assertEqual((lauf.returncode, lauf.stdout, lauf.stderr), (1, "", "Nichts da\n"))

    def test_antwort_traegt_ihre_kennung(self):
        for geraete in (None, "hier"):
            with self.subTest(geraete=geraete):
                self.protokoll.unlink(missing_ok=True)
                shutil.rmtree(self.tmp / ".cache", ignore_errors=True)
                if geraete:
                    self.env["SPRECHEN_GERAETE"] = geraete
                self._lauf("stop", eingabe={"session_id": "a", "last_assistant_message":
                                            "<!-- sprechen: Hallo. -->"})
                frist = time.monotonic() + 15
                while not self.protokoll.exists() and time.monotonic() < frist:
                    time.sleep(0.05)
                [eintrag] = (self.tmp / ".cache" / "stimmwerk" / "verlauf").glob("*.json")
                self.assertIn(f"--verlauf-kennung {eintrag.stem} ",
                              self.protokoll.read_text(encoding="utf-8"))

    def test_nochmal_und_nachhoeren_warten_auf_das_ende(self):
        ordner = self.tmp / ".cache" / "stimmwerk"
        (ordner / "verlauf").mkdir(parents=True)
        (ordner / "letzte.pcm").write_bytes(b"PCM")
        (ordner / "verlauf" / "1-1.json").write_text(json.dumps(
            {"zeit": time.time(), "projekt": "a", "stimme": "kollege", "quelle": "a",
             "text": "Eins.", "still": ""}), encoding="utf-8")
        self.env["SPRECHEN_PLAYER"] = "cat"
        for feld in ("pause", "mikrofon_belegt"):
            self._pausiert(feld)
            for befehl in (("nochmal",), ("nochmal", "1"), ("nachhoeren",)):
                with self.subTest(feld=feld, befehl=befehl):
                    lauf = self._lauf(*befehl)
                    self.assertEqual(lauf.returncode, 1)
                    self.assertIn("angehalten", lauf.stderr)
        self.assertFalse(self.protokoll.exists())
        # Ein abgestürzter Dienst lässt die Datei liegen, seine PID gibt es nicht mehr
        ende = subprocess.Popen([sys.executable, "-c", ""])
        ende.wait()
        self._pausiert(pid=ende.pid)
        self.assertEqual(self._lauf("nochmal", "1").returncode, 0)

    def test_pause_zaehlt_nicht_zur_obergrenze(self):
        import claude_sprechen as c
        self._python()
        self._dienst('cat >/dev/null; sleep 1.2; echo \'{"abgebrochen": false, "audio_s": 2}\'')
        auftrag = {"args": [], "text": "Lang.", "quelle": c.NACHHOEREN_QUELLE}
        with mock.patch.dict(os.environ, self.env), \
                mock.patch.object(c, "OBERGRENZE_GRUND", 0.3), \
                mock.patch.object(c, "OBERGRENZE_JE_ZEICHEN", 0), \
                mock.patch.object(c, "WARTEN_TAKT", 0.1):
            self._pausiert()
            self.assertEqual(c._hier_abwarten(auftrag), "gespielt")
            self.zustand.unlink()
            self.assertEqual(c._hier_abwarten(auftrag), "abgebrochen")
        self.assertIn("--stopp --quelle nachhoeren", self.protokoll.read_text(encoding="utf-8"))

    def test_verfallene_lieferung_gilt_als_verpasst(self):
        self._lieferung("cat", "cat >/dev/null\nexit 79", "pause")

    def test_player_ohne_kopfhoerer_gilt_als_verpasst(self):
        self._programm("stiller", "cat >/dev/null\nexit 78")
        self._lieferung("stiller", "cat >/dev/null\nprintf PCM", "kopfhoerer")

    def test_dienst_ohne_kopfhoerer_ist_kein_abbruch(self):
        import claude_sprechen as c
        auftrag = {"args": [], "text": "Hallo.", "quelle": "nachhoeren"}
        for still, erwartet in (("kopfhoerer", "still"), ("", "abgebrochen")):
            (self.tmp / "sprechen.sh").write_text(
                "cat >/dev/null\n"
                f'echo \'{{"abgebrochen": true, "still": "{still}"}}\'\n', encoding="utf-8")
            with mock.patch.dict(os.environ, self.env):
                self.assertEqual(c._hier_abwarten(auftrag), erwartet)

    def _lieferung(self, player: str, ssh: str, erwartet: str) -> None:
        """Eine Antwort, die ein anderer Rechner liefert und player hier spielt; danach steht
        erwartet als Grund im Verlauf."""
        self.env.update(SPRECHEN_GERAETE="hier", SPRECHEN_ENTFERNT="rechner",
                        SPRECHEN_PLAYER=player)
        self._programm("ssh", ssh)
        self._lauf("stop", eingabe={"session_id": "a", "last_assistant_message":
                                    "<!-- sprechen: Hallo. -->"})
        [eintrag] = (self.tmp / ".cache" / "stimmwerk" / "verlauf").glob("*.json")
        frist = time.monotonic() + 15
        still = ""
        while not still and time.monotonic() < frist:
            time.sleep(0.05)
            still = json.loads(eintrag.read_text(encoding="utf-8"))["still"]
        self.assertEqual(still, erwartet)
        liste = json.loads(self._lauf("nachhoeren", "--json").stdout)
        self.assertEqual([e["still"] for e in liste["eintraege"]], [erwartet])


class Nachhoeren(unittest.TestCase):
    """nachhoeren: verpasste Antworten. HOME im Testordner; ein falsches sprechen.sh schreibt jeden
    Aufruf mit und meldet mit --warten das Ergebnis aus der Datei ergebnis."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="nachhoeren"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.cache = self.tmp / ".cache" / "stimmwerk"
        self.cache.mkdir(parents=True)
        self.protokoll = self.tmp / "aufruf.txt"
        self.ergebnis = self.tmp / "ergebnis"
        self.ergebnis.write_text('{"abgebrochen": false, "audio_s": 2.5}\n', encoding="utf-8")
        self.warten = self.tmp / "warten"  # solange sie liegt, „spielt“ der Dienst
        (self.tmp / "sprechen.sh").write_text(
            f'text=$(cat)\nprintf "%s|%s\\n" "$*" "$text" >> "{self.protokoll}"\n'
            f'case "$*" in *--warten*) while [ -e "{self.warten}" ]; do sleep 0.05; done\n'
            f'cat "{self.ergebnis}";; esac\nexit $(cat "{self.tmp}/rc" 2>/dev/null || echo 0)\n',
            encoding="utf-8")
        self.env = {"STIMMWERK_DIR": str(self.tmp), "PATH": "/usr/bin:/bin", "HOME": str(self.tmp),
                    "XDG_RUNTIME_DIR": str(self.tmp / "run")}

    def _lauf(self, *argumente: str, eingabe: dict | None = None) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SKRIPT), *argumente],
                              input=json.dumps(eingabe or {}), text=True, capture_output=True,
                              env=self.env, timeout=30)

    def _verpasst(self, sitzung: str, text: str, vor: float = 60, still: str = "stumm",
                  gemerkt: bool = True, **felder) -> str:
        """Eintrag im Verlauf samt dem Vermerk, den der Stop-Hook schreibt; liefert die Kennung."""
        import claude_sprechen as c
        zeit = time.time() - vor
        kennung = f"{int(zeit * 1e9)}-1"
        with mock.patch.dict(os.environ, self.env):
            ordner = c.verlauf_ordner()
            ordner.mkdir(parents=True, exist_ok=True)
            (ordner / f"{kennung}.json").write_text(json.dumps(
                {"zeit": zeit, "projekt": sitzung, "stimme": "kollege", "quelle": sitzung,
                 "text": text, "still": still, **felder}), encoding="utf-8")
            if gemerkt:
                c.gesprochen_merken(sitzung, text, c.GESPROCHEN_STOP)
        return kennung

    def _still(self, kennung: str) -> str:
        return json.loads((self.cache / "verlauf" / f"{kennung}.json").read_text(
            encoding="utf-8"))["still"]

    def _liste(self) -> tuple[list[str], int]:
        lauf = self._lauf("nachhoeren", "--json")
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        daten = json.loads(lauf.stdout)
        return [e["anfang"] for e in daten["eintraege"]], daten["ausgelassen"]

    def _gesprochen(self) -> list[str]:
        if not self.protokoll.exists():
            return []
        return [z.split("|", 1)[1] for z in self.protokoll.read_text(encoding="utf-8").splitlines()
                if "--warten" in z]

    def _bis(self, bedingung, meldung: str) -> None:
        frist = time.monotonic() + 15
        while not bedingung():
            if time.monotonic() > frist:
                log = self.cache / "wiedergabe.log"
                self.fail(f"{meldung}; {log.read_text() if log.exists() else 'kein Protokoll'}")
            time.sleep(0.05)

    def _zu_ende(self) -> None:
        self._bis(lambda: not json.loads(self._lauf("nachhoeren", "--json").stdout)["laeuft"],
                  "das Nachhören endete nicht")

    def test_liste_nimmt_je_sitzung_nur_die_verpasste_letzte_antwort(self):
        self._verpasst("alt", "Zu alt.", vor=12 * 3600 + 60)
        self._verpasst("knapp", "Gerade noch.", vor=12 * 3600 - 60)
        self._verpasst("zwei", "Frühere.", vor=500)
        self._verpasst("zwei", "Letzte.", vor=400, still="kein-geraet")
        self._verpasst("gehoert", "Verpasst.", vor=300)
        self._verpasst("gehoert", "Danach gespielt.", vor=200, still="")
        self._verpasst("beantwortet", "Schon beantwortet.", gemerkt=False)
        # Derselbe Wortlaut zweimal: Die gespielte zweite Antwort zählt, nicht die stille erste
        self._verpasst("gleich", "Fertig.", vor=80)
        self._verpasst("gleich", "Fertig.", vor=70, still="")
        # Ein Zwischensatz nach der Antwort verdeckt sie nicht
        self._verpasst("zwischen", "Antwort.", vor=100)
        self._verpasst("zwischen", "Ich schaue nach.", vor=90, gemerkt=False, zwischen=True,
                       still="")
        self.assertEqual(self._liste(), (["Gerade noch.", "Letzte.", "Antwort."], 0))

    def test_stille_projekte_bleiben_aus_und_zaehlen(self):
        self._verpasst("a", "Projekt war stumm.", still="projekt")
        self._verpasst("b", "Nicht im Solo.", still="solo")
        self._verpasst("c", "Projekt ist jetzt stumm.")
        self._verpasst("d", "Hörbar.")
        (self.cache / "stumm-projekte").write_text(f"{int(time.time()) + 600}\tc\n",
                                                   encoding="utf-8")
        self.assertEqual(self._liste(), (["Hörbar."], 3))
        (self.cache / "stumm-projekte").unlink()
        (self.cache / "solo-projekte").write_text(f"{int(time.time()) + 600}\tc\n",
                                                  encoding="utf-8")
        self.assertEqual(self._liste(), (["Projekt ist jetzt stumm."], 3))

    @unittest.skipIf(getattr(os, "geteuid", lambda: 1)() == 0, "root liest jeden Ordner")
    def test_leer_ist_nicht_unlesbar(self):
        lauf = self._lauf("nachhoeren")
        self.assertEqual((lauf.returncode, lauf.stdout), (0, "Nichts verpasst.\n"))
        self._verpasst("a", "Eins.")
        ordner = self.cache / "verlauf"
        ordner.chmod(0)
        self.addCleanup(ordner.chmod, 0o700)
        lauf = self._lauf("nachhoeren", "--json")
        self.assertEqual((lauf.returncode, json.loads(lauf.stdout)["ok"]), (1, False))
        lauf = self._lauf("nachhoeren")
        self.assertEqual(lauf.returncode, 1)
        self.assertIn("nicht lesbar", lauf.stderr)
        self.assertEqual(self._lauf("nachhoeren", "--gibt-es-nicht").returncode, 2)

    def test_spielt_der_reihe_nach_und_leert_den_vermerk(self):
        zweite = self._verpasst("dta-agent", "Zweite.", vor=60)
        erste = self._verpasst("notizen", "Erste.", vor=120)
        lauf = self._lauf("nachhoeren")
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        self.assertIn("2 verpasste Antworten", lauf.stdout)
        self._bis(lambda: self._still(zweite) == "", "die zweite Antwort gilt nicht als gehört")
        self._zu_ende()
        self.assertEqual(self._gesprochen(), ["Zwei verpasste Antworten. Aus Projekt Notizen. "
                                              "Erste.", "Aus Projekt Dta agent. Zweite."])
        self.assertIn("--quelle nachhoeren", self.protokoll.read_text(encoding="utf-8"))
        self.assertEqual(self._still(erste), "")
        self.assertEqual(self._liste(), ([], 0))

    def test_ohne_ton_oder_abgebrochen_bleibt_es_verpasst(self):
        kennung = self._verpasst("a", "Eins.", vor=120)
        self._verpasst("b", "Zwei.")
        for ergebnis in ('{"abgebrochen": true, "audio_s": 1.0}',
                         '{"abgebrochen": false, "audio_s": 0.0}', "", '{"abgebrochen": true}'):
            with self.subTest(ergebnis=ergebnis):
                self.protokoll.unlink(missing_ok=True)
                self.ergebnis.write_text(ergebnis, encoding="utf-8")
                self._lauf("nachhoeren")
                self._bis(self._gesprochen, "nichts gespielt")
                self._zu_ende()
                self.assertEqual(len(self._gesprochen()), 1)  # der Lauf endet ganz
                self.assertEqual(self._still(kennung), "stumm")

    def test_stopp_beendet_den_ganzen_lauf(self):
        # Jeder der drei Wege, während die erste Antwort klingt; der falsche Dienst meldet
        # danach nichts, wie nach einem Stopp, der eine andere Antwort traf
        for weg in (("taste-stopp",), ("prompt", "psst"), ("prompt", "/sprechen stumm")):
            with self.subTest(weg=weg):
                self.protokoll.unlink(missing_ok=True)
                (self.cache / "stumm").unlink(missing_ok=True)
                kennung = self._verpasst("a", "Eins.", vor=120)
                self._verpasst("b", "Zwei.")
                self.warten.touch()
                self._lauf("nachhoeren")
                self._bis(self._gesprochen, "nichts gespielt")
                self._lauf(weg[0], eingabe={"session_id": "x", "prompt": weg[-1]})
                self._zu_ende()
                self.warten.unlink()
                self.assertEqual(len(self._gesprochen()), 1)
                self.assertEqual(self._still(kennung), "stumm")
                self.assertIn("--stopp --quelle nachhoeren",
                              self.protokoll.read_text(encoding="utf-8"))

    def test_stopp_zwischen_zwei_eintraegen(self):
        import claude_sprechen as c
        self._verpasst("a", "Eins.", vor=120)
        self._verpasst("b", "Zwei.")
        gespielt = []

        def spielen(eintrag, vorspann, beginn):
            gespielt.append(eintrag["text"])
            c.nachhoeren_beenden()  # der Stopp kommt, wenn gerade nichts mehr klingt
            return "gespielt"

        with mock.patch.dict(os.environ, self.env), \
                mock.patch.object(c, "_nachhoeren_spielen", spielen):
            (self.cache / c.NACHHOEREN_SPERRE).touch()
            self.assertEqual(c._nachhoeren_lauf(time.time_ns()), 0)
        self.assertEqual(gespielt, ["Eins."])

    def test_scheitert_der_vermerk_wiederholt_sich_nichts(self):
        import claude_sprechen as c
        self._verpasst("a", "Eins.")
        gespielt = []
        with mock.patch.dict(os.environ, self.env), \
                mock.patch.object(c, "verlauf_still"), \
                mock.patch.object(c, "_nachhoeren_spielen",
                                  lambda e, v, b: gespielt.append(e["text"]) or "gespielt"):
            c._nachhoeren_lauf(time.time_ns())
        self.assertEqual(gespielt, ["Eins."])

    def test_stummes_projekt_beim_rechner_haelt_den_lauf_nicht_auf(self):
        # Im Fernbetrieb kennt nur der rechnende Rechner die Liste; er meldet Exit 76
        import claude_sprechen as c
        self._verpasst("a", "Eins.", vor=120)
        self._verpasst("b", "Zwei.")
        ausgaenge = {"Eins.": "projekt", "Zwei.": "gespielt"}
        gespielt = []
        with mock.patch.dict(os.environ, self.env), \
                mock.patch.object(c, "_nachhoeren_spielen",
                                  lambda e, v, b: gespielt.append(v) or ausgaenge[e["text"]]):
            c._nachhoeren_lauf(time.time_ns())
        self.assertEqual(gespielt, ["Zwei verpasste Antworten. Aus Projekt A.",
                                    "Eine verpasste Antwort. Aus Projekt B."])

    def test_laenger_als_die_frist_eines_hooks(self):
        # aufrufen gibt nach TIMEOUT auf; das Nachhören wartet bis zur Obergrenze
        import claude_sprechen as c
        auftrag = {"args": [], "text": "Lang.", "quelle": c.NACHHOEREN_QUELLE}
        self.warten.touch()
        frei = threading.Timer(1.0, self.warten.unlink)
        frei.start()
        self.addCleanup(frei.join)
        with mock.patch.dict(os.environ, self.env), mock.patch.object(c, "TIMEOUT", 0.2), \
                mock.patch.object(c, "WARTEN_TAKT", 0.1):
            self.assertEqual(c._hier_abwarten(auftrag), "gespielt")
        self.assertGreater(c.OBERGRENZE_GRUND, c.TIMEOUT)

    def test_eingabe_startet_und_behaelt_das_eigene_verpasste(self):
        kennung = self._verpasst("eigene", "Hier verpasst.")
        lauf = self._lauf("prompt", eingabe={"session_id": "eigene", "prompt": "psst"})
        self.assertEqual(self._liste()[0], ["Hier verpasst."])
        lauf = self._lauf("prompt", eingabe={"session_id": "eigene",
                                             "prompt": "/sprechen nachhören"})
        antwort = json.loads(lauf.stdout)
        self.assertEqual(antwort["decision"], "block")
        self.assertIn("1 verpasste Antwort", antwort["reason"])
        self._bis(lambda: self._still(kennung) == "", "nicht gespielt")
        self._zu_ende()
        # Der Modus der Sitzung bleibt, wie er war, und eine echte Eingabe räumt auf
        self.assertFalse((self.tmp / "run" / "stimmwerk" / "modus").exists())
        self._verpasst("eigene", "Noch eine.")
        self._lauf("prompt", eingabe={"session_id": "eigene", "prompt": "Weiter so"})
        self.assertEqual(self._liste()[0], [])

    def test_stumm_oder_schon_im_gang_startet_nichts(self):
        self._verpasst("a", "Eins.")
        (self.cache / "stumm").touch()
        lauf = self._lauf("nachhoeren")
        self.assertEqual(lauf.returncode, 1)
        self.assertIn("stumm", lauf.stderr)
        (self.cache / "stumm").unlink()
        self.warten.touch()
        self._lauf("nachhoeren")
        self._bis(self._gesprochen, "nichts gespielt")
        lauf = self._lauf("nachhoeren")
        self.assertEqual(lauf.returncode, 1)
        self.assertIn("läuft schon", lauf.stderr)
        self.warten.unlink()
        self._zu_ende()
        self.assertEqual(len(self._gesprochen()), 1)

    def test_ueber_einen_player_auf_einem_anderen_geraet(self):
        # Kein Gerät in Benutzung: Der Eintrag bleibt verpasst, mit seinem alten Grund
        kennung = self._verpasst("a", "Eins.")
        self.env["SPRECHEN_GERAETE"] = "gibt-es-nicht.invalid"
        self.env["PATH"] = str(self.tmp / "bin") + ":/usr/bin:/bin"
        (self.tmp / "bin").mkdir()
        ssh = self.tmp / "bin" / "ssh"
        ssh.write_text("#!/bin/sh\nexit 255\n", encoding="utf-8")
        ssh.chmod(0o755)
        self._lauf("nachhoeren")
        self._bis(lambda: "still" in self._log(), "der Lauf endete nicht mit still")
        self._zu_ende()
        self.assertEqual((self._still(kennung), self._gesprochen()), ("stumm", []))
        # In Benutzung und gespielt: ssh nimmt die Abfrage an und liest den Ton
        ssh.write_text("#!/bin/sh\ncase \"$*\" in *ioreg*) echo 1;; *) cat >/dev/null;; esac\n",
                       encoding="utf-8")
        self._lauf("nachhoeren")
        self._bis(lambda: self._still(kennung) == "", "nicht als gehört vermerkt")
        self._zu_ende()

    def _log(self) -> str:
        pfade = list(self.tmp.rglob("wiedergabe.log"))
        return pfade[0].read_text(encoding="utf-8") if pfade else ""

    # --- ab einer Stelle im Verlauf (--ab, --ab-kennung) ---

    def _ab(self, *argumente: str) -> list[str]:
        """nachhoeren mit diesen Argumenten, bis der Lauf endet; liefert, was gesprochen wurde."""
        self.protokoll.unlink(missing_ok=True)
        lauf = self._lauf("nachhoeren", *argumente)
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        self.start = lauf.stdout
        self._bis(lambda: "Abspielen ab einer Stelle fertig" in self._log(), "der Lauf endete nicht")
        for pfad in self.tmp.rglob("wiedergabe.log"):
            pfad.write_text("", encoding="utf-8")
        self._zu_ende()
        return self._gesprochen()

    def test_ab_spielt_alles_ab_der_stelle_auch_gehoertes(self):
        self._verpasst("notizen", "Davor.", vor=500, still="")
        erste = self._verpasst("notizen", "Eins.", vor=400, still="")
        self._verpasst("notizen", "Zwei.", vor=300, still="")
        self._verpasst("dta-agent", "Drei.", vor=200, still="stumm")
        self._verpasst("notizen", "Vier.", vor=100, still="")
        # Das Projekt nur beim ersten und beim Wechsel
        erwartet = ["Vier Antworten aus dem Verlauf. Aus Projekt Notizen. Eins.", "Zwei.",
                    "Aus Projekt Dta agent. Drei.", "Aus Projekt Notizen. Vier."]
        self.assertEqual(self._ab("--ab", "4"), erwartet)
        self.assertTrue(self.start.startswith("4 Antworten ab "), self.start)
        self.assertIn("(Projekt Notizen)", self.start)
        self.assertIn("--quelle nachhoeren", self.protokoll.read_text(encoding="utf-8"))
        self.assertEqual(self._ab("--ab-kennung", erste), erwartet)
        self.assertEqual(self._ab("--ab", "1"),
                         ["Eine Antwort aus dem Verlauf. Aus Projekt Notizen. Vier."])
        self.assertTrue(self.start.startswith("1 Antwort ab "), self.start)

    def test_ab_laesst_zwischensaetze_und_ansagen_aus(self):
        import claude_sprechen as c
        ansagen = ["Claude wartet auf deine Freigabe.", "Claude möchte den Plan freigeben lassen.",
                   "Claude hat eine Frage an dich. Erstens: Ja. Zweitens: Nein.",
                   "Claude fragt: Weiter? Erstens: Ja. Zweitens: Nein.",
                   "Claude fragt zu Rückweg. Erstens: Ja. Zweitens: Nein.",
                   "Claude wartet auf deine Freigabe für einen Befehl: Tests starten.",
                   "Das Wochenlimit ist erreicht. Es geht um fünf Uhr weiter.",
                   c.ABBRUCH_SONST, c.ABBRUCH_SAETZE["server_error"]]
        antworten = [c.ERSATZ, "Alles grün. Claude fragt: Weiter? Erstens: Ja.",
                     "Claude wartet auf deine Freigabe, sagt der Test.", "Claude fragt zurück."]
        self.assertEqual([t for t in ansagen + antworten if c.nur_ansage(t)], ansagen)
        self._verpasst("a", "Ich schaue nach.", vor=900, still="", zwischen=True)
        for i, text in enumerate(ansagen + antworten):
            self._verpasst("a", text, vor=800 - i, still="")
        # Der gewählte Eintrag ist ein Zwischensatz: Es beginnt beim nächsten jüngeren
        gesprochen = self._ab("--ab", str(1 + len(ansagen + antworten)))
        self.assertEqual(gesprochen, [
            f"Vier Antworten aus dem Verlauf. Aus Projekt A. {antworten[0]}", *antworten[1:]])

    def test_ab_erkennt_was_der_hook_wirklich_ansagt(self):
        # Gegen die Funktionen, die die Ansagen bauen, damit ein neuer Wortlaut hier auffällt
        import claude_sprechen as c
        optionen = [{"label": "Ja"}, {"label": "Nein"}]
        for frage in ({"question": "Weiter?", "header": "Weg", "options": optionen},
                      {"question": "Lang " * 40, "header": "Weg", "options": optionen},
                      {"question": "Lang " * 40, "header": "", "options": optionen}, {}):
            satz = c.frage_satz({"tool_name": "AskUserQuestion",
                                 "tool_input": {"questions": [frage]}})
            self.assertTrue(satz and c.nur_ansage(satz), satz)
        for werkzeug in ("Bash", "Write", "mcp__x__y", "Unbekannt"):
            for grund in ("", "Tests starten"):
                eingabe = {"tool_name": werkzeug, "tool_input": {"description": grund}}
                satz = c.freigabe_satz(eingabe)
                self.assertTrue(satz and c.nur_ansage(satz), satz)
        limit = "You've hit your {} limit · resets 11:40pm (Europe/Berlin)"
        for art in ("5-hour", "weekly"):
            satz = c.abbruch_satz({"error": "rate_limit",
                                   "last_assistant_message": limit.format(art)})
            self.assertIn("weiter", satz)
            self.assertTrue(c.nur_ansage(satz), satz)

    def test_ab_laesst_stille_projekte_aus_und_nennt_die_zahl(self):
        self._verpasst("stumm", "Jetzt stumm.", vor=500, still="")
        self._verpasst("damals", "War stumm.", vor=400, still="projekt")
        self._verpasst("solo", "Nicht im Solo.", vor=300, still="solo")
        self._verpasst("a", "Hörbar.", vor=200, still="")
        (self.cache / "stumm-projekte").write_text(f"{int(time.time()) + 600}\tstumm\n",
                                                   encoding="utf-8")
        self.assertEqual(self._ab("--ab", "4"),
                         ["Eine Antwort aus dem Verlauf. Aus Projekt A. Hörbar."])
        self.assertIn("3 weitere aus stillen Projekten bleiben aus", self.start)
        # Solo jetzt: Alles andere bleibt aus
        (self.cache / "stumm-projekte").unlink()
        (self.cache / "solo-projekte").write_text(f"{int(time.time()) + 600}\tstumm\n",
                                                  encoding="utf-8")
        self.assertEqual(self._ab("--ab", "4"),
                         ["Eine Antwort aus dem Verlauf. Aus Projekt Stumm. Jetzt stumm."])

    def test_ab_ohne_etwas_zu_spielen_ist_exit_1(self):
        self.assertEqual(self._lauf("nachhoeren", "--ab", "1").returncode, 1)  # leerer Verlauf
        self._verpasst("a", "War stumm.", vor=300, still="projekt")
        self._verpasst("a", "Claude wartet auf deine Freigabe.", vor=200, still="")
        lauf = self._lauf("nachhoeren", "--ab", "2")
        self.assertEqual((lauf.returncode, lauf.stdout), (1, ""))
        self.assertIn("nichts zu spielen. 1 aus stillen Projekten bleibt aus", lauf.stderr)
        lauf = self._lauf("nachhoeren", "--ab", "1")
        self.assertEqual(lauf.returncode, 1)
        self.assertNotIn("stillen Projekten", lauf.stderr)
        self.assertEqual(self._gesprochen(), [])

    def test_ab_falscher_aufruf_und_unbekannter_eintrag(self):
        kennung = self._verpasst("a", "Eins.")
        for falsch in (("--ab", "0"), ("--ab", "-1"), ("--ab", "x"), ("--ab",),
                       ("--ab", "1", "--json"), ("--ab-kennung", kennung, "--json"),
                       ("--ab", "1", "--ab-kennung", kennung)):
            with self.subTest(falsch=falsch):
                self.assertEqual(self._lauf("nachhoeren", *falsch).returncode, 2)
        # Exit 2 hieße in der App „Installation zu alt“
        for unbekannt in (("--ab", "2"), ("--ab-kennung", "1-1"), ("--ab-kennung", "../x"),
                          ("--ab-kennung", "")):
            with self.subTest(unbekannt=unbekannt):
                lauf = self._lauf("nachhoeren", *unbekannt)
                self.assertEqual(lauf.returncode, 1)
                self.assertIn("gibt es im Verlauf nicht", lauf.stderr)
        self.assertEqual(self._gesprochen(), [])

    def _ab_im_prozess(self, spielen, ab: str, bis: str) -> list[tuple[str, str]]:
        """_nachhoeren_lauf im Testprozess; spielen(eintrag) liefert den Ausgang."""
        import claude_sprechen as c
        gespielt = []

        def ersatz(eintrag, vorspann, beginn):
            gespielt.append((vorspann, eintrag["text"]))
            return spielen(eintrag)

        with mock.patch.dict(os.environ, self.env), \
                mock.patch.object(c, "_nachhoeren_spielen", ersatz):
            stellen = {e["kennung"]: c.verlauf_stelle(e) for e in c.verlauf_lesen()}
            (self.cache / c.NACHHOEREN_SPERRE).touch()
            self.assertEqual(c._nachhoeren_lauf(time.time_ns(), stellen[ab], stellen[bis]), 0)
        return gespielt

    def test_ab_endet_beim_neuesten_eintrag_des_starts(self):
        # Was währenddessen dazukommt, spricht von selbst; gelöschte Grenzen stören nicht
        erste = self._verpasst("a", "Eins.", vor=300, still="")
        self._verpasst("a", "Zwei.", vor=200, still="")
        letzte = self._verpasst("a", "Drei.", vor=100, still="")
        ordner = self.cache / "verlauf"

        def spielen(eintrag):
            if eintrag["text"] == "Eins.":
                self._verpasst("a", "Neu.", vor=0, still="")
                (ordner / f"{erste}.json").unlink()
                (ordner / f"{letzte}.json").unlink()
            return "gespielt"

        self.assertEqual([t for _, t in self._ab_im_prozess(spielen, erste, letzte)],
                         ["Eins.", "Zwei."])

    def test_ab_stopp_zwischen_zwei_eintraegen(self):
        import claude_sprechen as c
        erste = self._verpasst("a", "Eins.", vor=200, still="")
        letzte = self._verpasst("a", "Zwei.", vor=100, still="")

        def spielen(eintrag):
            c.nachhoeren_beenden()
            return "gespielt"

        self.assertEqual([t for _, t in self._ab_im_prozess(spielen, erste, letzte)], ["Eins."])

    def test_ab_projekt_nach_einem_ausgelassenen(self):
        # Verwirft der rechnende Rechner die Antwort dazwischen, gilt das Projekt davor weiter
        erste = self._verpasst("a", "Eins.", vor=300, still="")
        self._verpasst("b", "Stumm.", vor=200, still="")
        letzte = self._verpasst("a", "Drei.", vor=100, still="")
        gespielt = self._ab_im_prozess(
            lambda e: "projekt" if e["text"] == "Stumm." else "gespielt", erste, letzte)
        self.assertEqual(gespielt, [("Drei Antworten aus dem Verlauf. Aus Projekt A.", "Eins."),
                                    ("Aus Projekt B.", "Stumm."), ("", "Drei.")])

    def test_ab_schreibt_nur_eintraege_mit_vermerk_neu(self):
        # Das Aufräumen zählt ab der Änderungszeit
        gehoert = self._verpasst("a", "Eins.", vor=300, still="")
        verpasst = self._verpasst("a", "Zwei.", vor=200, still="kein-geraet")
        pfade = [self.cache / "verlauf" / f"{k}.json" for k in (gehoert, verpasst)]
        for pfad in pfade:
            os.utime(pfad, (1_000_000_000, 1_000_000_000))
        self._ab_im_prozess(lambda e: "gespielt", gehoert, verpasst)
        self.assertEqual(pfade[0].stat().st_mtime, 1_000_000_000)
        self.assertGreater(pfade[1].stat().st_mtime, 1_000_000_000)
        self.assertEqual(self._still(verpasst), "")


class Stummschalter(unittest.TestCase):
    """/sprechen stumm und laut über ein falsches ssh, das den Befehl mit HOME unter
    geraet.<ziel> ausführt; "schlaeft" ist nicht erreichbar. Der Mac, der rechnet, hat sein
    falsches sprechen.sh unter fern/."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="stumm"))
        self.bin = self.tmp / "bin"
        self.protokoll = self.tmp / "aufrufe.txt"
        dateien = {
            "bin/ssh": '#!/bin/sh\nziel=""; letztes=""\n'
                       'for a; do ziel="$letztes"; letztes="$a"; done\n'
                       'printf "ssh %s\\n" "$ziel" >> "$PROTOKOLL"\n'
                       '[ "$ziel" = schlaeft ] && exit 255\n'
                       'mkdir -p "$WURZEL/geraet.$ziel"\n'
                       'HOME="$WURZEL/geraet.$ziel" exec /bin/sh -c "$letztes"\n',
            "generator/sprechen.sh": 'printf "hier %s\\n" "$*" >> "$PROTOKOLL"\n',
            "generator/.venv/bin/python": "",
            "fern/sprechen.sh": '#!/bin/sh\nprintf "fern %s\\n" "$*" >> "$PROTOKOLL"\n',
        }
        for name, inhalt in dateien.items():
            datei = self.tmp / name
            datei.parent.mkdir(parents=True, exist_ok=True)
            datei.write_text(inhalt, encoding="utf-8")
            datei.chmod(0o755)
        self.env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.tmp),
                    "XDG_RUNTIME_DIR": str(self.tmp / "run"),
                    "STIMMWERK_DIR": str(self.tmp / "generator"),
                    "SPRECHEN_ENTFERNT": "mac", "SPRECHEN_ENTFERNT_REPO": str(self.tmp / "fern"),
                    "SPRECHEN_GERAETE": "hier buero schlaeft",
                    "PROTOKOLL": str(self.protokoll), "WURZEL": str(self.tmp)}

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _prompt(self, text: str) -> str:
        lauf = subprocess.run([sys.executable, str(SKRIPT), "prompt"], text=True,
                              input=json.dumps({"prompt": text, "session_id": "abc"}),
                              capture_output=True, env=self.env, timeout=30)
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        antwort = json.loads(lauf.stdout)
        self.assertEqual(antwort["decision"], "block")
        return antwort["reason"]

    def _stumm(self, ort: str = "") -> Path:
        basis = self.tmp / f"geraet.{ort}" if ort else self.tmp
        return basis / ".cache" / "stimmwerk" / "stumm"

    def test_stumm_und_laut_auf_allen_geraeten(self):
        self.assertEqual(self._prompt("/sprechen stumm"),
                         "Gesprächsmodus: stumm hier und auf buero, mac. /sprechen laut hebt es "
                         "auf. Nicht erreicht: schlaeft; dort klingt es weiter.")
        for ort in ("", "buero", "mac"):
            self.assertTrue(self._stumm(ort).exists(), ort)
        aufrufe = self.protokoll.read_text(encoding="utf-8")
        # Der Dienst hier und der auf dem Mac leeren ihre Warteschlange ganz
        self.assertIn("hier --stopp\n", aufrufe)
        self.assertIn("fern --stopp\n", aufrufe)
        self.assertIn("Stummschalter an",
                      (self.tmp / "run" / "stimmwerk" / "wiedergabe.log").read_text())
        self.protokoll.unlink()
        self.assertEqual(self._prompt("/sprechen laut"),
                         "Gesprächsmodus: wieder laut hier und auf buero, mac. Nicht erreicht: "
                         "schlaeft; dort bleibt es stumm, bis /sprechen laut es erreicht.")
        for ort in ("", "buero", "mac"):
            self.assertFalse(self._stumm(ort).exists(), ort)
        self.assertNotIn("--stopp", self.protokoll.read_text(encoding="utf-8"))
        # Den Modus der Sitzung fasst der Stummschalter nicht an
        self.assertFalse((self.tmp / "run" / "stimmwerk" / "modus").exists())

    def test_jedes_geraet_nur_einmal(self):
        # Der Mac steht oft auch in der Gerätewahl
        self.env["SPRECHEN_GERAETE"] = "buero mac"
        self.assertEqual(self._prompt("/sprechen stumm"),
                         "Gesprächsmodus: stumm hier und auf buero, mac. /sprechen laut hebt es auf.")
        self.assertEqual(self.protokoll.read_text(encoding="utf-8").count("ssh mac\n"), 1)

    def _zeilen(self, ort: str = "") -> list[str]:
        return self._stumm(ort).read_text(encoding="utf-8").splitlines()

    def _taste_lauf(self, *dauer: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SKRIPT), "taste-stumm", *dauer], text=True,
                              capture_output=True, env=self.env, timeout=30)

    def _taste(self, *dauer: str) -> str:
        lauf = self._taste_lauf(*dauer)
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        return lauf.stdout.strip()

    def test_taste_beendet_bei_stumm_zuerst_markierten_text(self):
        # Markierter Text klingt trotz Stumm. Wer dann drückt, meint ihn und nicht die Antworten
        self.env["SPRECHEN_GERAETE"] = "buero"
        self._prompt("/sprechen stumm")
        kern = self.tmp / "generator" / "sprechen.sh"
        aufruf = kern.read_text(encoding="utf-8")
        for antwort, bleibt in (("beendet", True), ("nichts", False)):
            with self.subTest(antwort=antwort):
                kern.write_text(f"{aufruf}echo {antwort}\n", encoding="utf-8")
                self.protokoll.unlink()
                satz = self._taste()
                self.assertEqual((self._stumm().exists(), self._stumm("buero").exists()),
                                 (bleibt, bleibt))
                self.assertEqual("bleibt stumm" in satz, bleibt)
                self.assertIn("hier --stopp --markiert\n",
                              self.protokoll.read_text(encoding="utf-8"))
        # Laut klingt er wie alles andere: Stumm schaltet um und stoppt, wie bisher
        self.protokoll.unlink()
        self._taste()
        self.assertTrue(self._stumm().exists())
        self.assertNotIn("--markiert", self.protokoll.read_text(encoding="utf-8"))

    def test_taste_mit_dauer_schaltet_immer_stumm(self):
        # Das Menü „Stumm für“ der App: stumm mit Frist auf allen Geräten, auch wenn es schon
        # stumm ist; SPRECHEN_STUMM_DAUER zählt dann nicht
        self.env["SPRECHEN_GERAETE"] = "buero"
        self._prompt("/sprechen stumm")
        self.assertEqual(len(self._zeilen()), 1)
        vorher = int(time.time())
        # Die App liest ein leeres stdout als Kern ohne Dauer; ein neuer Kern sagt immer etwas
        self.assertRegex(self._taste("30m"), r"^Gesprächsmodus: stumm hier und auf buero, mac "
                                             r"bis (morgen )?\d\d:\d\d\. ")
        for ort in ("", "buero", "mac"):
            with self.subTest(ort=ort):
                self.assertLessEqual(abs(int(self._zeilen(ort)[1]) - vorher - 1800), 5)
        conf = self.tmp / ".config" / "stimmwerk" / "sprechen.conf"
        conf.parent.mkdir(parents=True)
        conf.write_text("SPRECHEN_STUMM_DAUER=2h\n", encoding="utf-8")
        # Schon stumm: kein Umschalten, die neue Frist gilt, auch eine kürzere
        self._taste("15m")
        self.assertLessEqual(abs(int(self._zeilen()[1]) - time.time() - 900), 5)
        # Mehrere Wörter wie bei /sprechen stumm
        self.assertIn(" bis ", self._taste("bis", "17:30"))
        self.assertLess(0, int(self._zeilen()[1]) - time.time(), 24 * 3600 + 5)

    def test_taste_mit_unverstandener_dauer_schaltet_nichts(self):
        for dauer, satz in (("bald", "„bald“ ist keine Dauer"), ("", "Dauer fehlt"),
                            ("-h", "„-h“ ist keine Dauer")):
            with self.subTest(dauer=dauer):
                lauf = self._taste_lauf(dauer)
                self.assertEqual((lauf.returncode, lauf.stdout), (2, ""))
                # Die App zeigt die letzte Zeile von stderr, deshalb ohne Zeitstempel davor
                self.assertTrue(lauf.stderr.splitlines()[-1].startswith("taste-stumm: "),
                                lauf.stderr)
                self.assertIn(satz, lauf.stderr)
        self.assertFalse(self._stumm().exists())
        self.assertFalse(self.protokoll.exists())

    def _befehl(self, *argumente: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SKRIPT), *argumente], text=True,
                              capture_output=True, env=self.env, timeout=30)

    def _nur_in_der_datei(self) -> None:
        """Geräte nur in der Einstellungsdatei, wie die App den Befehl aufruft."""
        conf = self.tmp / ".config" / "stimmwerk" / "sprechen.conf"
        conf.parent.mkdir(parents=True)
        conf.write_text("".join(f"{name}={self.env.pop(name)}\n" for name in (
            "SPRECHEN_GERAETE", "SPRECHEN_ENTFERNT", "SPRECHEN_ENTFERNT_REPO")), encoding="utf-8")

    def test_taste_laut_kennt_die_geraete_der_einstellungsdatei(self):
        self.env["SPRECHEN_GERAETE"] = "buero"
        self._nur_in_der_datei()
        for vorher in ("stumm", "laut"):
            with self.subTest(vorher=vorher):
                for ort in ("", "buero", "mac") if vorher == "stumm" else ():
                    self._stumm(ort).parent.mkdir(parents=True, exist_ok=True)
                    self._stumm(ort).write_text("1700000000\n", encoding="utf-8")
                lauf = self._befehl("taste-laut")
                self.assertEqual((lauf.returncode, lauf.stdout), (
                    0, "Gesprächsmodus: wieder laut hier und auf buero, mac.\n"), lauf.stderr)
                for ort in ("", "buero", "mac"):
                    self.assertFalse(self._stumm(ort).exists(), ort)

    def test_taste_laut_nimmt_keine_angabe(self):
        self._taste("30m")
        lauf = self._befehl("taste-laut", "30m")
        self.assertEqual((lauf.returncode, lauf.stdout), (2, ""))
        self.assertTrue(self._stumm().exists())

    def test_taste_scheitert_wenn_dieses_geraet_nicht_folgt(self):
        # Ein Ordner an der Stelle der Datei: weder zu ersetzen noch zu löschen, auch nicht für
        # root wie in Docker. Die anderen Geräte schaltet der Befehl trotzdem
        self.env["SPRECHEN_GERAETE"] = "buero"
        self._stumm().mkdir(parents=True)
        for befehl, dort in ((("taste-stumm", "30m"), True), (("taste-laut",), False),
                             (("taste-stumm",), False)):
            with self.subTest(befehl=befehl):
                lauf = self._befehl(*befehl)
                self.assertEqual((lauf.returncode, lauf.stdout), (1, ""), lauf.stderr)
                # Die App zeigt die letzte Zeile
                self.assertIn("Nicht erreicht: hier", lauf.stderr.splitlines()[-1])
                self.assertEqual(self._stumm("buero").exists(), dort)

    def test_taste_haelt_den_naechsten_druck_nicht_fuer_ein_scheitern(self):
        # Der Aufruf wartet bis zu acht Sekunden auf andere Geräte; schaltet in der Zeit ein
        # zweiter um, hat der erste trotzdem getan, was er sollte
        ssh = self.bin / "ssh"
        ssh.write_text('#!/bin/sh\nrm -f "$WURZEL/.cache/stimmwerk/stumm"\nexit 0\n',
                       encoding="utf-8")
        for befehl in (("taste-stumm", "30m"), ("taste-stumm",)):
            with self.subTest(befehl=befehl):
                lauf = self._befehl(*befehl)
                self.assertEqual(lauf.returncode, 0, lauf.stderr)
                self.assertFalse(self._stumm().exists())

    def test_taste_kennt_den_rechner_aus_settings_json(self):
        # /sprechen stumm in einer Sitzung erreicht ihn; ohne die Datei zu lesen bliebe er stumm
        self.env["SPRECHEN_GERAETE"] = "buero"
        settings = self.tmp / ".claude" / "settings.json"
        settings.parent.mkdir()
        settings.write_text(json.dumps({"env": {
            "SPRECHEN_ENTFERNT": self.env.pop("SPRECHEN_ENTFERNT")}}), encoding="utf-8")
        for befehl, stumm in ((("taste-stumm", "30m"), True), (("taste-laut",), False)):
            with self.subTest(befehl=befehl):
                self.assertIn("auf buero, mac", self._befehl(*befehl).stdout)
                self.assertEqual(self._stumm("mac").exists(), stumm)

    def test_taste_gelingt_auch_wenn_ein_anderes_geraet_schlaeft(self):
        for befehl in (("taste-stumm", "30m"), ("taste-laut",)):
            with self.subTest(befehl=befehl):
                lauf = self._befehl(*befehl)
                self.assertEqual(lauf.returncode, 0, lauf.stderr)
                self.assertIn("Nicht erreicht: schlaeft", lauf.stdout)

    def test_frist_auf_allen_geraeten(self):
        vorher = int(time.time())
        self.assertRegex(self._prompt("/sprechen stumm 30m"),
                         r"^Gesprächsmodus: stumm hier und auf buero, mac bis (morgen )?\d\d:\d\d\. "
                         r"/sprechen laut hebt es früher auf\. Nicht erreicht: schlaeft; dort "
                         r"klingt es weiter\.$")
        for ort in ("", "buero", "mac"):
            with self.subTest(ort=ort):
                beginn, frist = (int(z) for z in self._zeilen(ort))
                self.assertLessEqual(vorher, beginn)
                self.assertEqual(frist, int(self._zeilen()[1]))
                self.assertLessEqual(abs(frist - vorher - 1800), 5)
                # Geschrieben unter einem Zwischennamen und umbenannt; nichts bleibt liegen
                self.assertEqual(sorted(p.name for p in self._stumm(ort).parent.iterdir()
                                        if "stumm" in p.name), ["stumm"])
        # Ein zweites stumm gilt, auch ohne Frist
        self._prompt("/sprechen stumm")
        self.assertEqual(len(self._zeilen()), 1)
        self.assertEqual(len(self._zeilen("buero")), 1)

    def test_unverstandene_dauer_schaltet_trotzdem(self):
        self.env["SPRECHEN_GERAETE"] = "buero"
        self.assertEqual(self._prompt("/sprechen stumm bitte"),
                         "Gesprächsmodus: stumm hier und auf buero, mac. /sprechen laut hebt es "
                         "auf. Die Dauer „bitte“ habe ich nicht verstanden, stumm ohne Frist.")
        self.assertEqual(len(self._zeilen()), 1)
        # Nach laut zählt kein weiteres Wort
        self.assertTrue(self._prompt("/sprechen laut 30m").startswith(
            "Gesprächsmodus: wieder laut hier"))
        self.assertFalse(self._stumm().exists())

    def test_standarddauer_nur_aus_der_einstellungsdatei(self):
        self.env["SPRECHEN_GERAETE"] = "buero"
        # In der Umgebung gilt sie nicht: Die App ruft taste-stumm ohne sie auf
        self.env["SPRECHEN_STUMM_DAUER"] = "2h"
        self._prompt("/sprechen stumm")
        self.assertEqual(len(self._zeilen()), 1)
        del self.env["SPRECHEN_STUMM_DAUER"]
        conf = self.tmp / ".config" / "stimmwerk" / "sprechen.conf"
        conf.parent.mkdir(parents=True)
        conf.write_text("SPRECHEN_STUMM_DAUER=2h\n", encoding="utf-8")
        for eingabe in ("/sprechen stumm", "/sprechen stumm bitte"):
            with self.subTest(eingabe=eingabe):
                satz = self._prompt(eingabe)
                self.assertIn(" bis ", satz)
                self.assertLessEqual(abs(int(self._zeilen()[1]) - time.time() - 7200), 5)
        self.assertTrue(satz.endswith("nicht verstanden, es gilt die Standardfrist."), satz)
        # Eine ausdrückliche Dauer geht vor
        self._prompt("/sprechen stumm 10 min")
        self.assertLessEqual(abs(int(self._zeilen()[1]) - time.time() - 600), 5)
        # taste-stumm: stumm ist an, also laut; dann wieder stumm mit der Standardfrist
        self.assertTrue(self._taste().startswith("Gesprächsmodus: wieder laut hier"))
        self.assertRegex(self._taste(), r"^Gesprächsmodus: stumm hier und auf buero, mac bis ")
        self.assertEqual(len(self._zeilen("buero")), 2)
        # Ein Wert, der keine Dauer ist, gilt nicht und steht im Protokoll
        conf.write_text("SPRECHEN_STUMM_DAUER=bald\n", encoding="utf-8")
        self._prompt("/sprechen stumm")
        self.assertEqual(len(self._zeilen()), 1)
        self.assertIn("SPRECHEN_STUMM_DAUER='bald' ist keine Dauer",
                      (self.tmp / "run" / "stimmwerk" / "wiedergabe.log").read_text())

    def test_abgelaufene_frist_gilt_als_laut(self):
        self.env["SPRECHEN_GERAETE"] = "buero"
        self._stumm().parent.mkdir(parents=True)
        self._stumm().write_text("1700000000\n1700000100\n", encoding="utf-8")
        # taste-stumm sieht ein lautes Gerät und schaltet stumm, ohne Frist
        self.assertEqual(self._taste(), "Gesprächsmodus: stumm hier und auf buero, mac. "
                                        "/sprechen laut hebt es auf.")
        self.assertEqual(len(self._zeilen()), 1)


class Dauer(unittest.TestCase):
    """/sprechen stumm DAUER: stumm_dauer und _bis_text gegen eine feste Uhrzeit, in einer
    Zeitzone mit Sommerzeit wie Europe/Berlin, als POSIX-Regel (braucht keine tzdata)."""

    def setUp(self):
        import claude_sprechen
        self.c = claude_sprechen
        alt = os.environ.get("TZ")
        os.environ["TZ"] = "CET-1CEST,M3.5.0,M10.5.0/3"
        time.tzset()

        def zurueck():
            if alt is None:
                os.environ.pop("TZ", None)
            else:
                os.environ["TZ"] = alt
            time.tzset()
        self.addCleanup(zurueck)
        self.jetzt = time.mktime((2026, 12, 2, 14, 10, 0, 0, 0, -1))

    def _bis(self, text: str, jetzt: float | None = None) -> str | None:
        jetzt = self.jetzt if jetzt is None else jetzt
        frist, rest = self.c.stumm_dauer(text, jetzt)
        if frist is None:
            self.assertEqual(rest, " ".join(text.split()))
            return None
        self.assertEqual(rest, "")
        return self.c._bis_text(frist, jetzt)

    def test_dauern(self):
        for text, erwartet in (
                ("30m", "bis 14:40"), ("30 min", "bis 14:40"), ("30 Minuten", "bis 14:40"),
                ("1 minute", "bis 14:11"), ("30", "bis 14:40"), ("2h", "bis 16:10"),
                ("2 h", "bis 16:10"), ("2 std", "bis 16:10"), ("1 Stunde", "bis 15:10"),
                ("2 stunden", "bis 16:10"), ("eine Stunde", "bis 15:10"),
                ("halbe Stunde", "bis 14:40"), ("eine halbe stunde", "bis 14:40"),
                ("1h30", "bis 15:40"), ("1 stunde 30", "bis 15:40"), ("1,5h", "bis 15:40"),
                ("1.5h", "bis 15:40"), ("für 30 Minuten.", "bis 14:40"),
                ("10h", "bis morgen 00:10"), ("24h", "bis morgen 14:10")):
            with self.subTest(text=text):
                self.assertEqual(self._bis(text), erwartet)

    def test_uhrzeiten(self):
        for text, erwartet in (
                ("bis 17", "bis 17:00"), ("bis 17:30", "bis 17:30"), ("bis 17.30", "bis 17:30"),
                ("bis 17 Uhr", "bis 17:00"), ("bis 17h", "bis 17:00"),
                # Erreicht, auch genau jetzt: morgen
                ("bis 14:10", "bis morgen 14:10"), ("bis 5", "bis morgen 05:00"),
                ("bis morgen 7", "bis morgen 07:00"), ("bis morgen 17:30", "bis morgen 17:30")):
            with self.subTest(text=text):
                self.assertEqual(self._bis(text), erwartet)

    def test_unverstaendlich_zu_kurz_oder_zu_lang(self):
        for text in ("0", "30s", "48h", "25h", "bis gleich", "bis 25", "bis 17:60", "bitte",
                     "bald\nund mehr"):
            with self.subTest(text=text):
                self.assertIsNone(self._bis(text))
        self.assertEqual(self.c.stumm_dauer("", self.jetzt), (None, ""))
        lang = "x" * 100
        self.assertEqual(self.c.stumm_dauer(lang, self.jetzt), (None, lang[:40]))

    def test_morgen_ueber_die_zeitumstellung(self):
        # Samstag 24.10.2026 17:30, in der Nacht endet die Sommerzeit: bis morgen 17 Uhr sind
        # 24,5 Stunden, die Uhrzeit stimmt trotzdem
        jetzt = time.mktime((2026, 10, 24, 17, 30, 0, 0, 0, -1))
        frist, _ = self.c.stumm_dauer("bis 17", jetzt)
        self.assertEqual(frist - jetzt, 24.5 * 3600)
        self.assertEqual(time.strftime("%d.%m. %H:%M", time.localtime(frist)), "25.10. 17:00")
        self.assertEqual(self.c._bis_text(frist, jetzt), "bis morgen 17:00")

    def test_bis_text_mit_datum(self):
        self.assertEqual(self.c._bis_text(int(self.jetzt) + 3 * 86400, self.jetzt),
                         "bis 05.12. 14:10")

    def test_eingabe(self):
        self.assertEqual(self.c.stumm_aus_eingabe("/sprechen stumm 30m", self.jetzt),
                         ("stumm", int(self.jetzt) + 1800, ""))
        self.assertEqual(self.c.stumm_aus_eingabe("$sprechen Stumm. bis gleich", self.jetzt),
                         ("stumm", None, "bis gleich"))
        self.assertEqual(self.c.stumm_aus_eingabe("/sprechen laut 30m", self.jetzt),
                         ("laut", None, ""))
        self.assertEqual(self.c.stumm_aus_eingabe("/sprechen stumm", self.jetzt),
                         ("stumm", None, ""))
        self.assertEqual(self.c.stumm_aus_eingabe("/sprechen aus", self.jetzt), (None, None, ""))

    def test_dauer_fuer_die_einstellung(self):
        self.assertEqual([self.c.dauer_sekunden(w) for w in ("2h", "1h30", "30", "bis 17", "")],
                         [7200, 5400, 1800, None, None])


class StummLesen(unittest.TestCase):
    """stumm_lesen und stumm_seit gegen eine Datei unter einem eigenen HOME."""

    def setUp(self):
        import claude_sprechen
        self.c = claude_sprechen
        self.tmp = Path(tempfile.mkdtemp(prefix="stummlesen"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.stumm = self.tmp / "stumm"
        patch = mock.patch.object(claude_sprechen, "player_sperre",
                                  return_value=self.tmp / "player.lock")
        patch.start()
        self.addCleanup(patch.stop)

    def test_ohne_datei_laut(self):
        self.assertIsNone(self.c.stumm_lesen())
        self.assertIsNone(self.c.stumm_seit())

    def test_ohne_frist_oder_kaputt_stumm(self):
        for inhalt, erwartet in (("", (0.0, None)), ("1700000000\n", (1700000000.0, None)),
                                 ("1700000000\nbald\n", (1700000000.0, None)),
                                 ("1700000000\n+5\n", (1700000000.0, None)),
                                 ("x\n1900000000\n", (0.0, 1900000000))):
            with self.subTest(inhalt=inhalt):
                self.stumm.write_text(inhalt, encoding="utf-8")
                self.assertEqual(self.c.stumm_lesen(), erwartet)
                self.assertEqual(self.c.stumm_seit(), erwartet[0])
                self.assertTrue(self.stumm.exists())

    def test_abgelaufen_laut_und_aufgeraeumt(self):
        self.stumm.write_text("1700000000\n1700000100\n", encoding="utf-8")
        # stumm_lesen ändert nichts (pruefen), stumm_seit räumt weg
        self.assertEqual(self.c.stumm_lesen(), (1700000000.0, 1700000100))
        self.assertTrue(self.stumm.exists())
        self.assertIsNone(self.c.stumm_seit())
        self.assertEqual(list(self.tmp.iterdir()), [])

    def test_neues_stumm_beim_aufraeumen_kommt_zurueck(self):
        # Zwischen Lesen und Umbenennen kam ein /sprechen stumm mit neuer Frist: Es bleibt
        neu = f"1700000000\n{int(time.time()) + 600}\n"
        self.stumm.write_text(neu, encoding="utf-8")
        self.c._abgelaufene_wegraeumen(self.stumm)
        self.assertEqual(self.stumm.read_text(encoding="utf-8"), neu)
        self.assertEqual([p.name for p in self.tmp.iterdir()], ["stumm"])


class Sitzungsbeginn(unittest.TestCase):
    """start: Der SessionStart-Hook gibt die Regeln aus sprechen.md als Kontext aus."""

    def test_regeln_als_kontext_ohne_bestaetigung(self):
        with tempfile.TemporaryDirectory() as ordner:
            lauf = subprocess.run([sys.executable, str(SKRIPT), "start"],
                                  input=json.dumps({"session_id": "abc", "source": "startup"}),
                                  text=True, capture_output=True, timeout=20,
                                  env={**os.environ, "XDG_RUNTIME_DIR": ordner, "HOME": ordner})
        self.assertEqual(lauf.returncode, 0)
        ausgabe = json.loads(lauf.stdout)["hookSpecificOutput"]
        self.assertEqual(ausgabe["hookEventName"], "SessionStart")
        kontext = ausgabe["additionalContext"]
        self.assertIn("von Anfang an eingeschaltet", kontext)
        self.assertIn("<!-- sprechen:", kontext)
        # Wächter für die beiden Überschriften in sprechen.md, an denen regeln() den Abschnitt
        # erkennt: Fehlt eine, bleibt stdout leer und json.loads oben scheitert
        self.assertIn("### Knapp", kontext)
        self.assertIn("### Was sonst gilt", kontext)
        self.assertNotIn("Bei `ganz`", kontext)
        self.assertNotIn("Bestätige", kontext)
        self.assertNotIn("## Bei `datei`", kontext)

    def test_ohne_abschnitt_kein_kontext_und_kein_abbruch(self):
        import claude_sprechen
        with tempfile.TemporaryDirectory() as ordner:
            datei = Path(ordner) / "sprechen.md"
            datei.write_text("# Nur eine Überschrift\n", encoding="utf-8")
            with mock.patch.object(claude_sprechen, "COMMAND", datei):
                self.assertEqual(claude_sprechen.regeln(), "")
                with mock.patch.object(sys, "argv", ["claude_sprechen.py", "start"]), \
                        mock.patch("sys.stdin", io.StringIO("{}")), \
                        mock.patch("sys.stdout", new_callable=io.StringIO) as aus:
                    self.assertEqual(claude_sprechen.main(), 0)
                self.assertEqual(aus.getvalue(), "")

    def test_fehlende_datei_kein_abbruch(self):
        import claude_sprechen
        with mock.patch.object(claude_sprechen, "COMMAND", Path("/gibt/es/nicht/sprechen.md")), \
                mock.patch.object(sys, "argv", ["claude_sprechen.py", "start"]), \
                mock.patch("sys.stdin", io.StringIO("{}")), \
                mock.patch("sys.stdout", new_callable=io.StringIO) as aus:
            self.assertEqual(claude_sprechen.main(), 0)
        self.assertEqual(aus.getvalue(), "")


class Geraetewahl(unittest.TestCase):
    """SPRECHEN_GERAETE: Ein falsches ssh meldet je Gerät die Leerlaufzeit aus LEERLAUF_<gerät>,
    nach SCHLAF_<gerät> Sekunden, und schreibt, was ein Player dort bekäme, nach ton.<gerät>;
    ein falsches ioreg meldet die Leerlaufzeit dieses Geräts, ein falsches sprechen.sh rechnet
    hier."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="geraete"))
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.protokoll = self.tmp / "aufrufe.txt"
        self.log = self.tmp / "run" / "stimmwerk" / "wiedergabe.log"
        dateien = {
            "bin/ssh": '#!/bin/sh\nprintf "ssh %s\\n" "$*" >> "$PROTOKOLL"\n'
                       'vorletztes=""; letztes=""\n'
                       'for a; do vorletztes="$letztes"; letztes="$a"; done\n'
                       'case "$letztes" in\n'
                       '  *HIDIdleTime*) eval "schlaf=\\"\\${SCHLAF_$vorletztes:-}\\""\n'
                       '    if [ -n "$schlaf" ]; then sleep "$schlaf"; fi\n'
                       '    eval "printf \'%s\' \\"\\${LEERLAUF_$vorletztes:-}\\"";;\n'
                       '  *--liefern*) cat > /dev/null; printf PCM;;\n'
                       '  *ffplay*) cat > "$TON.$vorletztes";;\n'
                       'esac\n',
            "bin/ioreg": '#!/bin/sh\necho "    | |   \\"HIDIdleTime\\" = $IOREG_NS"\n',
            "generator/sprechen.sh": '#!/bin/sh\nprintf "sprechen.sh %s\\n" "$*" >> "$PROTOKOLL"\n'
                                     # Nur für die Tests der Kette: Kennung aus der Umgebung
                                     'if [ -n "${KETTE_DATEI:-}" ]; then\n'
                                     '  printf "%s\\n" "${SPRECHEN_KETTE:-}" >> "$KETTE_DATEI"\n'
                                     'fi\n'
                                     'case "$*" in *--liefern*) cat > /dev/null; printf PCM;;\n'
                                     '*) cat > /dev/null;; esac\n'
                                     'exit "${SPRECHEN_RC:-0}"\n',
        }
        for name, inhalt in dateien.items():
            datei = self.tmp / name
            datei.parent.mkdir(exist_ok=True)
            datei.write_text(inhalt, encoding="utf-8")
            datei.chmod(0o755)
        self.env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.tmp),
                    "XDG_RUNTIME_DIR": str(self.tmp / "run"),
                    "STIMMWERK_DIR": str(self.tmp / "generator"),
                    "PROTOKOLL": str(self.protokoll), "TON": str(self.tmp / "ton")}

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _stop(self, **env: str) -> None:
        lauf = subprocess.run([sys.executable, str(SKRIPT), "stop"], text=True,
                              input=json.dumps({"session_id": "abc", "last_assistant_message":
                                                "<!-- sprechen: Hallo. -->"}),
                              capture_output=True, env={**self.env, **env}, timeout=20)
        self.assertEqual(lauf.returncode, 0)

    def _warten(self, bedingung) -> bool:
        import time
        frist = time.monotonic() + 10
        while time.monotonic() < frist:
            if bedingung():
                time.sleep(0.1)  # der Hintergrundprozess schreibt noch zu Ende
                return True
            time.sleep(0.05)
        return False

    def _ton(self, geraet: str) -> Path:
        return self.tmp / f"ton.{geraet}"

    def test_spielt_auf_dem_zuletzt_benutzten_geraet(self):
        self._stop(SPRECHEN_ENTFERNT="mac", SPRECHEN_GERAETE="zuhause buero",
                   LEERLAUF_zuhause="11325", LEERLAUF_buero="0")
        self.assertTrue(self._warten(lambda: self._ton("buero").exists()))
        self.assertEqual(self._ton("buero").read_bytes(), b"PCM")
        self.assertFalse(self._ton("zuhause").exists())

    def test_alle_lange_unbenutzt_bleibt_stumm(self):
        self._stop(SPRECHEN_ENTFERNT="mac", SPRECHEN_GERAETE="zuhause buero",
                   LEERLAUF_zuhause="5000", LEERLAUF_buero="4000", SPRECHEN_LEERLAUF="600")
        self.assertTrue(self._warten(lambda: self.log.exists() and
                                     "stumm" in self.log.read_text(encoding="utf-8")))
        self.assertNotIn("--liefern", self.protokoll.read_text(encoding="utf-8"))
        # Der Verlauf hat die Antwort trotzdem, mit Vermerk
        verlauf = self.tmp / ".cache" / "stimmwerk" / "verlauf"
        [eintrag] = [json.loads(p.read_text(encoding="utf-8")) for p in verlauf.glob("*.json")]
        self.assertEqual((eintrag["text"], eintrag["still"]), ("Hallo.", "kein-geraet"))

    def test_ohne_fernziel_rechnet_hier_und_spielt_dort(self):
        self._stop(SPRECHEN_GERAETE="hier buero", IOREG_NS="100000000000", LEERLAUF_buero="3")
        self.assertTrue(self._warten(lambda: self._ton("buero").exists()))
        self.assertEqual(self._ton("buero").read_bytes(), b"PCM")
        self.assertIn("sprechen.sh -v", self.protokoll.read_text(encoding="utf-8"))

    # --- Messpunkte der Kette in abspielen ------------------------------------------------

    def _ketten(self) -> list[dict]:
        if not self.log.exists():
            return []
        return [json.loads(z.split("claude_sprechen: Kette: ", 1)[1])
                for z in self.log.read_text(encoding="utf-8").splitlines()
                if "claude_sprechen: Kette: " in z]

    def _teil(self, teil: str) -> list[dict]:
        return [z for z in self._ketten() if z["teil"] == teil]

    def test_kette_hier_mit_kennung_beim_dienst(self):
        kette_datei = self.tmp / "kette.txt"
        self._stop(SPRECHEN_GERAETE="hier buero", IOREG_NS="2000000000", LEERLAUF_buero="300",
                   KETTE_DATEI=str(kette_datei))
        self.assertTrue(self._warten(lambda: self._teil("abspielen")))
        [hook], [zeile] = self._teil("hook"), self._teil("abspielen")
        self.assertEqual((zeile["kette"], zeile["weg"], zeile["geraet"]),
                         (hook["kette"], "hier", "hier"))
        reihe = [zeile[f"{n}_ms"] for n in ("beginn", "geraete", "aufruf", "angenommen")]
        self.assertEqual(reihe, sorted(reihe))
        self.assertEqual(kette_datei.read_text(encoding="utf-8").split()[0], hook["kette"])
        self.assertGreaterEqual(zeile["mono_ms"], hook["mono_ms"] + hook["vor_popen_ms"])

    def test_kette_beim_liefern(self):
        kette_datei = self.tmp / "kette.txt"
        # buero 30 s, nicht frisch: Sonst entschiede die Reihenfolge der Antworten über sofort
        self._stop(SPRECHEN_GERAETE="hier buero", IOREG_NS="100000000000", LEERLAUF_buero="30",
                   KETTE_DATEI=str(kette_datei))
        self.assertTrue(self._warten(lambda: self._teil("fertig")))
        [hook], [zeile], [fertig] = (self._teil("hook"), self._teil("abspielen"),
                                     self._teil("fertig"))
        self.assertEqual((zeile["weg"], zeile["geraet"], fertig["ausgang"]),
                         ("liefern", "buero", "fertig"))
        # Keines frisch benutzt: gewartet auf alle
        self.assertEqual((zeile["wahl"], fertig["wahl"]), ("alle", "alle"))
        self.assertEqual({zeile["kette"], fertig["kette"]}, {hook["kette"]})
        self.assertLessEqual(zeile["sperre_ms"], zeile["aufruf_ms"])
        self.assertEqual(kette_datei.read_text(encoding="utf-8").split()[0], hook["kette"])

    def test_kette_meldet_fehler_des_aufrufs(self):
        self._stop(SPRECHEN_GERAETE="hier buero", IOREG_NS="2000000000", LEERLAUF_buero="300",
                   SPRECHEN_RC="1")
        self.assertTrue(self._warten(lambda: self._teil("abspielen")))
        self.assertEqual([z["weg"] for z in self._teil("abspielen")], ["fehler"])

    def test_kette_auch_wenn_abspielen_beim_warten_beendet_wird(self):
        import fcntl
        import signal
        ordner = self.tmp / "run" / "stimmwerk"
        ordner.mkdir(parents=True, exist_ok=True)
        with open(ordner / "wiedergabe.lock", "w") as sperre:
            fcntl.flock(sperre, fcntl.LOCK_EX)  # eine andere Sitzung spielt gerade
            self._stop(SPRECHEN_GERAETE="hier buero", IOREG_NS="100000000000",
                       LEERLAUF_buero="3")
            self.assertTrue(self._warten(lambda: self.log.exists() and "Gerätewahl"
                                         in self.log.read_text(encoding="utf-8")))
            [marke] = ordner.glob("laeuft-*")
            time.sleep(0.2)  # wartet jetzt an der Sperre
            os.kill(int(marke.name.rsplit("-", 1)[1]), signal.SIGTERM)
            self.assertTrue(self._warten(lambda: self._teil("abspielen")))
        [zeile] = self._teil("abspielen")
        self.assertEqual((zeile["weg"], zeile["geraet"]), ("beendet", "buero"))
        self.assertNotIn("sperre_ms", zeile)

    def test_hier_ohne_fernziel_spricht_der_dienst_selbst(self):
        self._stop(SPRECHEN_GERAETE="hier buero", IOREG_NS="2000000000", LEERLAUF_buero="300")
        self.assertTrue(self._warten(lambda: self.protokoll.exists() and
                                     "sprechen.sh -v" in self.protokoll.read_text(encoding="utf-8")))
        aufrufe = self.protokoll.read_text(encoding="utf-8")
        self.assertNotIn("--liefern", aufrufe)
        self.assertTrue(aufrufe.rstrip().endswith("-"), aufrufe)

    def test_linux_mit_gnome_ueber_dbus(self):
        # Ohne ioreg fragt der Befehl den Mutter IdleMonitor; gdbus meldet Millisekunden
        import claude_sprechen
        (self.bin / "ioreg").unlink()
        gdbus = self.bin / "gdbus"
        gdbus.write_text('#!/bin/sh\necho "(uint64 42000,)"\n', encoding="utf-8")
        gdbus.chmod(0o755)
        with mock.patch.dict(os.environ, {**self.env, "LEERLAUF_buero": "100"}):
            self.assertEqual(claude_sprechen.geraet_waehlen(["hier", "buero"]), "hier")
        with mock.patch.dict(os.environ, {**self.env, "LEERLAUF_buero": "41"}):
            self.assertEqual(claude_sprechen.geraet_waehlen(["hier", "buero"]), "buero")

    def test_prompt_beendet_die_wiedergabe_auch_ohne_fernziel(self):
        import claude_sprechen
        run = self.tmp / "run" / "stimmwerk"
        run.mkdir(parents=True)
        laufend = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)",
                                    "claude_sprechen"], start_new_session=True)
        (run / f"laeuft-{claude_sprechen._kennung('abc')}-{laufend.pid}").touch()
        try:
            lauf = subprocess.run([sys.executable, str(SKRIPT), "prompt"],
                                  input=json.dumps({"session_id": "abc", "prompt": "Psst"}),
                                  text=True,
                                  capture_output=True, timeout=20,
                                  env={**self.env, "SPRECHEN_GERAETE": "hier buero"})
            self.assertEqual(lauf.returncode, 0)
            self.assertIsNotNone(laufend.wait(timeout=5))
        finally:
            laufend.kill()
            laufend.wait()
        self.assertIn("sprechen.sh --stopp --quelle abc", self.protokoll.read_text(encoding="utf-8"))

    def test_kein_geraet_antwortet(self):
        import claude_sprechen
        with mock.patch.dict(os.environ, self.env):
            self.assertIsNone(claude_sprechen.geraet_waehlen(["schlaeft"]))

    # --- Sofort wählen, wer gerade benutzt wird (B14) -------------------------------------

    def _waehlen(self, **env: str) -> tuple[str | None, float, list[str]]:
        """geraet_waehlen(["hier", "buero"]) in diesem Prozess: Ergebnis, Dauer in s und die
        Zeilen des Protokolls, die Nachzügler eingesammelt."""
        import claude_sprechen
        with mock.patch.dict(os.environ, {**self.env, **env}), \
                self.assertLogs("claude_sprechen", level="INFO") as protokoll:
            beginn = time.monotonic()
            geraet = claude_sprechen.geraet_waehlen(["hier", "buero"])
            dauer = time.monotonic() - beginn
            claude_sprechen.nachzuegler_einsammeln()
        return geraet, dauer, protokoll.output

    def test_frisch_benutzt_gilt_sofort(self):
        import claude_sprechen
        geraet, dauer, zeilen = self._waehlen(IOREG_NS="2000000000", LEERLAUF_buero="3",
                                              SCHLAF_buero="2")
        self.assertEqual(geraet, "hier")
        self.assertLess(dauer, 1.5)
        self.assertEqual(claude_sprechen._WAHL["art"], "sofort")
        text = "\n".join(zeilen)
        self.assertIn("sofort, buero nicht abgewartet", text)
        self.assertIn("Gerätewahl nachgereicht: buero 3 s", text)
        self.assertNotIn("verfehlt", text)
        self.assertEqual(claude_sprechen._NACHZUEGLER, {})

    def test_ohne_frische_eingabe_wartet_auf_alle(self):
        import claude_sprechen
        geraet, dauer, zeilen = self._waehlen(IOREG_NS="100000000000", LEERLAUF_buero="3",
                                              SCHLAF_buero="0.5")
        self.assertEqual(geraet, "buero")
        self.assertGreaterEqual(dauer, 0.5)
        self.assertEqual(claude_sprechen._WAHL["art"], "alle")
        self.assertNotIn("nachgereicht", "\n".join(zeilen))

    def test_verfehlt_wenn_der_nachzuegler_kuerzer_unbenutzt_ist(self):
        geraet, _, zeilen = self._waehlen(IOREG_NS="5000000000", LEERLAUF_buero="0",
                                          SCHLAF_buero="1")
        self.assertEqual(geraet, "hier")
        self.assertIn("Gerätewahl sofort verfehlt: buero 0 s, gewählt hier 5 s",
                      "\n".join(zeilen))

    def test_ungueltiges_sprechen_leerlauf_wird_gemeldet(self):
        import claude_sprechen as c
        for wert in ("2h", "nan", "-5", ""):
            with mock.patch.dict(os.environ, {"SPRECHEN_LEERLAUF": wert}), \
                    self.assertLogs(c.log, "ERROR") as protokoll:
                self.assertEqual(c.leerlauf_grenze(), c.LEERLAUF_MAX, wert)
            self.assertIn("SPRECHEN_LEERLAUF", protokoll.output[0])
        with mock.patch.dict(os.environ, {"SPRECHEN_LEERLAUF": "7200"}):
            self.assertEqual(c.leerlauf_grenze(), 7200)

    def test_sprechen_leerlauf_begrenzt_auch_den_kurzschluss(self):
        import claude_sprechen
        geraet, _, _ = self._waehlen(IOREG_NS="7000000000", LEERLAUF_buero="5000",
                                     SPRECHEN_LEERLAUF="5")
        self.assertIsNone(geraet)
        self.assertEqual(claude_sprechen._WAHL["art"], "alle")

    def test_abgeschaltet_wartet_auf_alle(self):
        import claude_sprechen
        with mock.patch.object(claude_sprechen, "LEERLAUF_SOFORT", -1):
            geraet, dauer, _ = self._waehlen(IOREG_NS="2000000000", LEERLAUF_buero="300",
                                             SCHLAF_buero="0.5")
        self.assertEqual(geraet, "hier")
        self.assertGreaterEqual(dauer, 0.5)
        self.assertEqual(claude_sprechen._WAHL["art"], "alle")

    def test_frist_beendet_was_nicht_antwortet(self):
        import claude_sprechen
        with mock.patch.object(claude_sprechen, "ERKENNUNG_TIMEOUT", 0.5):
            geraet, dauer, zeilen = self._waehlen(IOREG_NS="100000000000", LEERLAUF_buero="3",
                                                  SCHLAF_buero="3")
        self.assertEqual(geraet, "hier")
        self.assertLess(dauer, 2)
        self.assertEqual(claude_sprechen._WAHL["art"], "frist")
        self.assertIn("buero bis zur Frist ohne Antwort", "\n".join(zeilen))

    def test_kette_nennt_die_art_der_wahl(self):
        self._stop(SPRECHEN_GERAETE="hier buero", IOREG_NS="2000000000", LEERLAUF_buero="300",
                   SCHLAF_buero="2")
        # abspielen sammelt den Nachzügler nach der Übergabe ein; erst dann ist es fertig
        self.assertTrue(self._warten(lambda: self.log.exists() and "nachgereicht"
                                     in self.log.read_text(encoding="utf-8")))
        [zeile] = self._teil("abspielen")
        self.assertEqual((zeile["geraet"], zeile["wahl"]), ("hier", "sofort"))
        self.assertLess(zeile["geraete_ms"] - zeile["beginn_ms"], 1000)


class Pruefen(unittest.TestCase):
    """pruefen: liest die Hooks aus settings.json unter HOME und fragt über ein falsches ssh
    nach. Das ssh beantwortet --status, git describe und die Abfrage je Gerät; ein Gerät
    namens "schlaeft" ist nicht erreichbar."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="pruefen"))
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        ssh = self.bin / "ssh"
        ssh.write_text(
            '#!/bin/sh\nziel=""; letztes=""\n'
            'for a; do ziel="$letztes"; letztes="$a"; done\n'
            '[ "$ziel" = schlaeft ] && { echo "ssh: connect: Operation timed out" >&2; exit 255; }\n'
            'case "$letztes" in\n'
            '  *--status*) echo \'{"ok": true, "zustand": "bereit"}\';;\n'
            '  *describe*) echo v9.9.9;;\n'
            '  *leerlauf*) echo "leerlauf 12"; echo "player ffmpeg"\n'
            '              [ "$ziel" = still ] && echo "stumm 1700000000"\n'
            '              [ "$ziel" = abgelaufen ] && echo "stumm 1700000000 1700000100";;\n'
            'esac\n', encoding="utf-8")
        ssh.chmod(0o755)
        self.env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.tmp)}
        # pruefen meldet Hooks, deren Skript es nicht gibt; die Einträge unten zeigen hierher
        skript = self.tmp / "hg" / "integrationen" / "claude-code" / "claude_sprechen.py"
        skript.parent.mkdir(parents=True)
        skript.write_text("", encoding="utf-8")

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _settings(self, hooks: dict) -> None:
        (self.tmp / ".claude").mkdir(exist_ok=True)
        (self.tmp / ".claude" / "settings.json").write_text(json.dumps({"hooks": hooks}),
                                                            encoding="utf-8")

    @staticmethod
    def _hook(befehl: str) -> list:
        return [{"hooks": [{"type": "command", "command": befehl}]}]

    def _standard(self, geraete: str = "buero") -> None:
        skript = "python3 $HOME/hg/integrationen/claude-code/claude_sprechen.py"
        praefix = f"SPRECHEN_ENTFERNT=mac SPRECHEN_GERAETE='{geraete}'"
        self._settings({
            "Stop": self._hook(f"{praefix} {skript} stop"),
            "StopFailure": self._hook(f"{praefix} {skript} abbruch"),
            "UserPromptSubmit": self._hook(f"SPRECHEN_ENTFERNT=mac {skript} prompt")})

    def _pruefen(self, **env: str) -> tuple[int, str]:
        lauf = subprocess.run([sys.executable, str(SKRIPT), "pruefen"], stdin=subprocess.DEVNULL,
                              text=True, capture_output=True, env={**self.env, **env}, timeout=30)
        return lauf.returncode, lauf.stdout

    def test_alles_da(self):
        self._standard()
        rc, aus = self._pruefen()
        self.assertEqual(rc, 0, aus)
        self.assertIn("Variable  SPRECHEN_GERAETE=buero", aus)
        self.assertIn("Rechnen   mac: ssh ok, v9.9.9", aus)
        self.assertIn("Dienst bereit", aus)
        self.assertIn("Gerät     buero: Leerlauf 12 s, Player ffmpeg", aus)
        self.assertIn("Notification fehlt (optional)", aus)
        self.assertTrue(aus.rstrip().endswith("Ergebnis: alles da"), aus)

    def test_sprechen_aus_ist_ein_hinweis(self):
        self._standard()
        rc, aus = self._pruefen(SPRECHEN_AUS="1")
        self.assertEqual(rc, 0, aus)
        self.assertIn("Hinweis: SPRECHEN_AUS=1: alle Hooks tun nichts", aus)
        self.assertNotIn("Variable  SPRECHEN_AUS=1\n", aus)  # nur einmal, als Hinweis

    def test_stimmen_je_projekt(self):
        # Ohne Fernbetrieb rechnet dieser Klon, und seine stimmen/ gelten
        hg = self.tmp / "hg"
        (hg / "stimmen").mkdir(parents=True)
        for name in ("dozent", "marketing"):
            (hg / "stimmen" / f"{name}.wav").write_bytes(b"")
        (hg / "sprechen.sh").write_text('echo \'{"ok": true, "zustand": "bereit"}\'\n',
                                        encoding="utf-8")
        skript = "python3 $HOME/hg/integrationen/claude-code/claude_sprechen.py"
        self._settings({"Stop": self._hook(f"{skript} stop"),
                        "UserPromptSubmit": self._hook(f"{skript} prompt")})
        lokal = {"STIMMWERK_DIR": str(hg)}
        rc, aus = self._pruefen(SPRECHEN_STIMMEN="notizen=dozent", **lokal)
        self.assertEqual(rc, 0, aus)
        self.assertIn("Variable  SPRECHEN_STIMMEN=notizen=dozent", aus)
        self.assertNotIn("Stimme ", aus)
        rc, aus = self._pruefen(SPRECHEN_STIMMEN="notizen=doznt kaputt", **lokal)
        self.assertEqual(rc, 1, aus)
        self.assertIn("FEHLER: SPRECHEN_STIMMEN: kaputt ist kein Paar Projekt=Stimme", aus)
        self.assertIn("FEHLER: SPRECHEN_STIMMEN: doznt für notizen gibt es nicht (dozent, "
                      "marketing)", aus)
        rc, aus = self._pruefen(SPRECHEN_NAMEN="notizen=Zettel kaputt", **lokal)
        self.assertEqual(rc, 1, aus)
        self.assertIn("FEHLER: SPRECHEN_NAMEN: kaputt ist kein Paar Ordner=Name", aus)
        self.assertNotIn("SPRECHEN_NAMEN: notizen", aus)
        # Stimmen aus dem privaten Ordner gelten ebenso
        privat = self.tmp / "privat"
        privat.mkdir()
        (privat / "erfunden.wav").write_bytes(b"")
        rc, aus = self._pruefen(SPRECHEN_STIMMEN="notizen=erfunden", STIMMWERK_STIMMEN=str(privat),
                                **lokal)
        self.assertEqual(rc, 0, aus)
        self.assertNotIn("Stimme ", aus)
        # Im Fernbetrieb liegen die Stimmen auf dem Mac; nur die Form wird hier geprüft
        self._standard()
        rc, aus = self._pruefen(SPRECHEN_STIMMEN="notizen=eigene kaputt", **lokal)
        self.assertEqual(rc, 1, aus)
        self.assertIn("FEHLER: SPRECHEN_STIMMEN: kaputt ist kein Paar Projekt=Stimme", aus)
        self.assertNotIn("eigene für notizen", aus)

    def test_schlafendes_geraet_ist_ein_hinweis(self):
        self._standard("buero schlaeft")
        rc, aus = self._pruefen()
        self.assertEqual(rc, 0, aus)
        self.assertIn("Hinweis: schlaeft: ssh antwortet nicht (ssh: connect: Operation timed out)",
                      aus)
        self.assertIn("Ergebnis: alles da (1 Hinweis)", aus)

    def test_stumm_ist_ein_hinweis(self):
        self._standard("buero still")
        stumm = self.tmp / ".cache" / "stimmwerk" / "stumm"
        stumm.parent.mkdir(parents=True)
        stumm.write_text("", encoding="utf-8")  # von Hand angelegt, ohne Zeit
        rc, aus = self._pruefen()
        self.assertEqual(rc, 0, aus)
        self.assertIn("Stumm     Hinweis: hier, /sprechen laut hebt es auf", aus)
        self.assertRegex(aus, r"Stumm     Hinweis: still seit \d\d\.\d\d\. \d\d:\d\d, ")
        self.assertNotIn("buero seit", aus)
        self.assertIn("Ergebnis: alles da (2 Hinweise)", aus)

    def test_leiser_ist_ein_hinweis(self):
        # Bei 0 % klingt nichts, und das Symbol in der Menüleiste zeigt es nicht
        self._standard()
        datei = self.tmp / ".cache" / "stimmwerk" / "lautstaerke"
        datei.parent.mkdir(parents=True)
        for inhalt, text in (("0\n", "mit 0 %, also still;"), ("40\n", "mit 40 %;")):
            with self.subTest(inhalt=inhalt):
                datei.write_text(inhalt, encoding="utf-8")
                rc, aus = self._pruefen()
                self.assertEqual(rc, 0, aus)
                self.assertIn(f"Lautstärke Hinweis: die Stimme spielt hier {text}", aus)
                self.assertIn("Ergebnis: alles da (1 Hinweis", aus)
        datei.write_text("100\n", encoding="utf-8")
        self.assertNotIn("Lautstärke", self._pruefen()[1])

    def test_stumm_mit_frist(self):
        # Laufende Frist hier, abgelaufene auf einem Gerät: pruefen nennt beide und räumt nichts
        self._standard("buero abgelaufen")
        stumm = self.tmp / ".cache" / "stimmwerk" / "stumm"
        stumm.parent.mkdir(parents=True)
        inhalt = f"1700000000\n{int(time.time()) + 600}\n"
        stumm.write_text(inhalt, encoding="utf-8")
        rc, aus = self._pruefen()
        self.assertEqual(rc, 0, aus)
        self.assertRegex(aus, r"Stumm     Hinweis: hier seit \d\d\.\d\d\. \d\d:\d\d bis (morgen )?"
                              r"\d\d:\d\d, /sprechen laut hebt es früher auf")
        self.assertRegex(aus, r"Stumm     Hinweis: abgelaufen: Frist um \d\d:\d\d vorbei, die Datei "
                              r"liegt noch; ein älterer Stand dort bleibt stumm")
        stumm.write_text("1700000000\n1700000100\n", encoding="utf-8")
        rc, aus = self._pruefen()
        self.assertIn("Hinweis: hier: Frist um", aus)
        self.assertTrue(stumm.exists())

    def test_stumm_dauer_aus_der_datei_und_anderswo(self):
        self._standard()
        conf = self.tmp / ".config" / "stimmwerk" / "sprechen.conf"
        conf.parent.mkdir(parents=True)
        conf.write_text("SPRECHEN_STUMM_DAUER=bald\n", encoding="utf-8")
        rc, aus = self._pruefen()
        self.assertEqual(rc, 1, aus)
        self.assertIn("FEHLER: SPRECHEN_STUMM_DAUER='bald' ist keine Dauer", aus)
        conf.write_text("SPRECHEN_STUMM_DAUER=2h\n", encoding="utf-8")
        skript = "python3 $HOME/hg/integrationen/claude-code/claude_sprechen.py"
        self._settings({
            "Stop": self._hook(f"SPRECHEN_GERAETE=buero {skript} stop"),
            "UserPromptSubmit": self._hook(f"SPRECHEN_STUMM_DAUER=1h {skript} prompt")})
        rc, aus = self._pruefen()
        self.assertNotIn("ist keine Dauer", aus)
        self.assertIn("Hinweis: SPRECHEN_STUMM_DAUER in das Präfix vor dem UserPromptSubmit-Hook "
                      "gilt nicht", aus)

    def test_antwortet_kein_geraet_ist_es_ein_problem(self):
        self._standard("schlaeft")
        rc, aus = self._pruefen()
        self.assertEqual(rc, 1, aus)
        self.assertIn("FEHLER: schlaeft: ssh antwortet nicht", aus)
        self.assertIn("Ergebnis: 1 Problem(e)", aus)

    def test_abweichende_variablen_zwischen_hooks(self):
        skript = "python3 $HOME/hg/integrationen/claude-code/claude_sprechen.py"
        self._settings({
            "Stop": self._hook(f"SPRECHEN_ENTFERNT=mac SPRECHEN_GERAETE=buero "
                               f"SPRECHEN_STIMME=a {skript} stop"),
            # Der Prompt-Hook braucht SPRECHEN_GERAETE nicht, nur den Fernbetrieb
            "UserPromptSubmit": self._hook(f"SPRECHEN_ENTFERNT=mac {skript} prompt"),
            "Notification": self._hook(f"SPRECHEN_GERAETE=buero {skript} notification")})
        rc, aus = self._pruefen()
        self.assertEqual(rc, 1, aus)
        self.assertIn("FEHLER: SPRECHEN_ENTFERNT weicht ab: Stop mac, UserPromptSubmit mac, "
                      "Notification (nicht gesetzt)", aus)
        self.assertIn("Hinweis: SPRECHEN_STIMME weicht ab", aus)
        self.assertNotIn("SPRECHEN_GERAETE weicht ab", aus)
        # Der zweite Hinweis: Notification ohne PreToolUse und PermissionRequest
        self.assertIn("Hinweis: Ansage beim Warten nur zum Teil eingetragen, es fehlt "
                      "PreToolUse, PermissionRequest (eintragen --ansage-warten ergänzt)", aus)
        # Der dritte: eine Einrichtung von vor dem StopFailure-Hook
        self.assertIn("Hinweis: Ohne StopFailure bleibt ein Abbruch durch Fehler still, etwa am "
                      "Nutzungslimit (eintragen ergänzt)", aus)
        self.assertIn("Ergebnis: 1 Problem(e) (3 Hinweise)", aus)

    def test_einstellungsdatei_statt_praefix(self):
        # Gleiche Hook-Befehle auf jedem Gerät, die Werte stehen in der Datei
        skript = "python3 $HOME/hg/integrationen/claude-code/claude_sprechen.py"
        self._settings({"Stop": self._hook(f"{skript} stop"),
                        "UserPromptSubmit": self._hook(f"{skript} prompt"),
                        "Notification": self._hook(f"{skript} notification")})
        datei = self.tmp / ".config" / "stimmwerk" / "sprechen.conf"
        datei.parent.mkdir(parents=True)
        datei.write_text("SPRECHEN_ENTFERNT=mac\nSPRECHEN_GERAETE='buero'\n", encoding="utf-8")
        rc, aus = self._pruefen()
        self.assertEqual(rc, 0, aus)
        self.assertIn(f"Datei     {datei}: 2 Einstellung(en)", aus)
        self.assertIn("Variable  SPRECHEN_GERAETE=buero", aus)
        self.assertIn("Rechnen   mac: ssh ok", aus)
        self.assertNotIn("weicht ab", aus)
        # Ein Präfix gilt vor der Datei, und dann weicht der Hook ab
        self._settings({"Stop": self._hook(f"SPRECHEN_ENTFERNT=rechner {skript} stop"),
                        "UserPromptSubmit": self._hook(f"{skript} prompt")})
        rc, aus = self._pruefen()
        self.assertIn("FEHLER: SPRECHEN_ENTFERNT weicht ab: Stop rechner, UserPromptSubmit mac", aus)
        # Eine Zeile, die nicht gilt, ist ein Fehler und kommt nur einmal
        datei.write_text("SPRECHEN_ENTFERNT=mac\nSPRECHEN_GERAET=buero\n", encoding="utf-8")
        lauf = subprocess.run([sys.executable, str(SKRIPT), "pruefen"], stdin=subprocess.DEVNULL,
                              text=True, capture_output=True, env=self.env, timeout=30)
        self.assertIn("Datei     FEHLER: Zeile 2: SPRECHEN_GERAET ist keine Einstellung",
                      lauf.stdout)
        self.assertNotIn("Zeile 2", lauf.stderr)

    def test_fehlender_stop_hook_und_fehlende_settings(self):
        self._settings({"UserPromptSubmit": self._hook(
            "python3 x/integrationen/claude-code/claude_sprechen.py prompt")})
        rc, aus = self._pruefen()
        self.assertEqual(rc, 1, aus)
        self.assertIn("FEHLER: Stop fehlt", aus)
        (self.tmp / ".claude" / "settings.json").unlink()
        rc, aus = self._pruefen()
        self.assertEqual(rc, 1, aus)
        self.assertIn("nicht lesbar", aus)

    def test_praefix_gilt_vor_settings_und_umgebung(self):
        # Wie beim Hook: Umgebung, darüber env aus settings.json, darüber das Präfix
        skript = "python3 $HOME/hg/integrationen/claude-code/claude_sprechen.py"
        (self.tmp / ".claude").mkdir(exist_ok=True)
        (self.tmp / ".claude" / "settings.json").write_text(json.dumps({
            "env": {"SPRECHEN_GERAETE": "schlaeft", "SPRECHEN_LAUTER": "5"},
            "hooks": {"Stop": self._hook(f"SPRECHEN_ENTFERNT=mac SPRECHEN_GERAETE=buero "
                                         f"{skript} stop"),
                      "UserPromptSubmit": self._hook(f"SPRECHEN_ENTFERNT=mac {skript} prompt")}}),
            encoding="utf-8")
        rc, aus = self._pruefen(SPRECHEN_GERAETE="terminal", SPRECHEN_LAUTER="9",
                                SPRECHEN_TEMPO="1.2")
        self.assertEqual(rc, 0, aus)
        self.assertIn("Variable  SPRECHEN_GERAETE=buero", aus)
        self.assertIn("Variable  SPRECHEN_LAUTER=5", aus)
        self.assertIn("Variable  SPRECHEN_TEMPO=1.2", aus)
        self.assertNotIn("schlaeft", aus)
        self.assertNotIn("terminal", aus)

    def _pruefen_json(self) -> tuple[int, dict]:
        lauf = subprocess.run([sys.executable, str(SKRIPT), "pruefen", "--json"],
                              stdin=subprocess.DEVNULL, text=True, capture_output=True,
                              env=self.env, timeout=30)
        return lauf.returncode, json.loads(lauf.stdout.splitlines()[-1])

    def test_ungueltiges_tempo(self):
        # Die Mac-App liest das Tempo aus der Zeile unter Variable; die Fehlerzeile steht in
        # einem eigenen Bereich, sonst läse die App sie als Tempo
        self._standard()
        datei = self.tmp / ".config" / "stimmwerk" / "sprechen.conf"
        datei.parent.mkdir(parents=True)
        for wert, gueltig in (("1,0", False), ("''", False), ("1.0", True), ("2.0", True)):
            with self.subTest(wert=wert):
                datei.write_text(f"SPRECHEN_TEMPO={wert}\n", encoding="utf-8")
                rc, ergebnis = self._pruefen_json()
                zeilen = ergebnis["zeilen"]
                variable = [z for z in zeilen if z["bereich"] == "Variable"
                            and z["text"].startswith("SPRECHEN_TEMPO=")]
                self.assertEqual(len(variable), 1, zeilen)
                self.assertEqual(variable[0]["stufe"], "ok")
                fehler = [z for z in zeilen if z["bereich"] == "Tempo"]
                self.assertEqual(len(fehler), 0 if gueltig else 1, zeilen)
                self.assertEqual(rc, 0 if gueltig else 1, zeilen)
                if not gueltig:
                    self.assertEqual(fehler[0]["stufe"], "fehler")

    def test_geltender_wert_wie_pruefen(self):
        # einstellen --json meldet unter gilt denselben Wert, den pruefen als Variable zeigt
        import claude_sprechen
        skript = "python3 $HOME/hg/integrationen/claude-code/claude_sprechen.py"
        settings = {
            "env": {"SPRECHEN_TEMPO": "1.15", "SPRECHEN_LAUTER": "5"},
            "hooks": {"Stop": self._hook(f"SPRECHEN_ENTFERNT=mac SPRECHEN_TEMPO=1.2 {skript} stop"),
                      "UserPromptSubmit": self._hook(f"SPRECHEN_ENTFERNT=mac {skript} prompt"),
                      "Notification": self._hook(f"SPRECHEN_STIMME=dozent {skript} notification")}}
        (self.tmp / ".claude").mkdir(exist_ok=True)
        (self.tmp / ".claude" / "settings.json").write_text(json.dumps(settings),
                                                            encoding="utf-8")
        datei = self.tmp / ".config" / "stimmwerk" / "sprechen.conf"
        datei.parent.mkdir(parents=True)
        datei.write_text("SPRECHEN_TEMPO=1.05\nSPRECHEN_LAUTER=7\nSPRECHEN_STIMME=andacht\n",
                         encoding="utf-8")
        _, ergebnis = self._pruefen_json()
        gezeigt = dict(z["text"].split("=", 1) for z in ergebnis["zeilen"]
                       if z["bereich"] == "Variable")
        umgebung, _, praefixe = claude_sprechen.hooks_lesen(settings)
        werte, _ = claude_sprechen.konfig_lesen(datei)
        for name in ("SPRECHEN_TEMPO", "SPRECHEN_LAUTER", "SPRECHEN_STIMME", "SPRECHEN_ANSAGE"):
            with self.subTest(name=name):
                self.assertEqual(einrichtung().geltender_wert(name, werte, umgebung, praefixe),
                                 gezeigt.get(name))
        self.assertEqual(gezeigt["SPRECHEN_TEMPO"], "1.2")
        self.assertEqual(gezeigt["SPRECHEN_STIMME"], "andacht")  # Präfix nur vor Notification

    def test_hooks_lesen(self):
        import claude_sprechen
        umgebung, eingetragen, praefixe = claude_sprechen.hooks_lesen({
            "env": {"SPRECHEN_LAUTER": 12, "SPRECHDIENST_LEERLAUF": 3600, "ANDERES": "x"},
            "hooks": {"Stop": self._hook("SPRECHEN_ENTFERNT_REPO='~/R/hg' python3 "
                                         "a/integrationen/claude-code/claude_sprechen.py stop"),
                      "Notification": [{"matcher": "permission_prompt", "hooks": [
                          {"type": "command", "command": "python3 b/integrationen/claude-code/"
                                                         "claude_sprechen.py notification"}]}],
                      "PreToolUse": self._hook("andere.sh")}})
        self.assertEqual(umgebung, {"SPRECHEN_LAUTER": "12", "SPRECHDIENST_LEERLAUF": "3600"})
        self.assertEqual(eingetragen, {"Stop": ["stop"], "Notification": ["notification"]})
        self.assertEqual(praefixe, {"Stop": {"SPRECHEN_ENTFERNT_REPO": "~/R/hg"},
                                    "Notification": {}})
        # Kaputte Einträge, die Claude Code selbst ablehnte, dürfen pruefen nicht abbrechen
        self.assertEqual(claude_sprechen.hooks_lesen({
            "env": ["SPRECHEN_LAUTER=12"],
            "hooks": {"Stop": [{"hooks": [{"type": "command", "command": None}]}]}}),
            ({}, {}, {}))
        self.assertTrue(einrichtung()._dienst(0, "[1]", "")[1])

    def test_player_suche_spielt_nicht(self):
        import claude_sprechen
        name = einrichtung().FERN_PLAYER_NAME
        self.assertNotIn("exec", name)
        for player in ("printf %s paplay;", "printf %s ffmpeg;", "printf %s ffplay;"):
            self.assertIn(player, name)
        self.assertNotIn("exec", claude_sprechen.FERN_STOPP)


class KernImBundle(unittest.TestCase):
    """sprechen.sh und das Hook-Skript im Bundle der Mac-App. Statt Python liegt dort ein
    Skript, das Umgebung und Argumente ausgibt; ein Dienst startet nicht, es klingt nichts."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="bundle"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def _kern(self, ordner: Path) -> Path:
        kern = ordner / "stimmwerk"
        (kern / "werkzeuge").mkdir(parents=True)
        shutil.copy(SKRIPT.parents[2] / "sprechen.sh", kern / "sprechen.sh")
        (kern / "VERSION").write_text("v1.2.3\n", encoding="utf-8")
        py = ordner / "python" / "bin" / "python3"
        py.parent.mkdir(parents=True)
        py.write_text('#!/bin/sh\necho "py=$0"\necho "args=$*"\n'
                      'echo "pythonpath=${PYTHONPATH-weg}"\n'
                      'echo "bytecode=${PYTHONDONTWRITEBYTECODE-}"\n', encoding="utf-8")
        py.chmod(0o755)
        return kern

    def _lauf(self, kern: Path) -> subprocess.CompletedProcess:
        return subprocess.run(["/bin/bash", str(kern / "sprechen.sh"), "--status"],
                              capture_output=True, text=True, timeout=30,
                              env={**os.environ, "PYTHONPATH": "/fremd"})

    def test_sprechen_sh_nimmt_das_python_im_bundle_abgeschirmt(self):
        kern = self._kern(self.tmp / "Mein Stimmwerk.app" / "Contents" / "Resources")
        lauf = self._lauf(kern)
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        self.assertIn(f"py={kern.parent / 'python' / 'bin' / 'python3'}", lauf.stdout)
        self.assertIn("args=" + str(kern / "werkzeuge" / "sprechdienst.py") + " --status",
                      lauf.stdout)
        self.assertIn("pythonpath=weg", lauf.stdout)
        self.assertIn("bytecode=1", lauf.stdout)

    def test_python_neben_einem_klon_zaehlt_nicht(self):
        kern = self._kern(self.tmp / "kein-bundle")
        lauf = self._lauf(kern)
        self.assertEqual(lauf.returncode, 1)
        self.assertIn("Umgebung fehlt", lauf.stderr)

    def test_hook_skript_schirmt_sich_im_bundle_ab(self):
        import claude_sprechen
        kern = self._kern(self.tmp / "Stimmwerk.app" / "Contents" / "Resources")
        vorher = sys.dont_write_bytecode
        self.addCleanup(setattr, sys, "dont_write_bytecode", vorher)
        with mock.patch.object(claude_sprechen, "REPO", kern), \
                mock.patch.dict(os.environ, {"PYTHONPATH": "/fremd", "PYTHONHOME": "/fremd"}):
            claude_sprechen.bundle_abschirmen()
            self.assertNotIn("PYTHONPATH", os.environ)
            self.assertNotIn("PYTHONHOME", os.environ)
            self.assertEqual(os.environ["PYTHONDONTWRITEBYTECODE"], "1")
            self.assertEqual(os.environ["PYTHONNOUSERSITE"], "1")

    def test_im_klon_bleibt_die_umgebung(self):
        import claude_sprechen
        with mock.patch.dict(os.environ, {"PYTHONPATH": "/eigen"}):
            claude_sprechen.bundle_abschirmen()  # REPO ist dieser Klon, ohne VERSION
            self.assertEqual(os.environ["PYTHONPATH"], "/eigen")

    def test_pruefen_meldet_fehlende_atem_absenkung(self):
        status = {"ok": True, "zustand": "bereit", "version": "v1.2.3",
                  "kern": "/Applications/Stimmwerk.app/x/sprechdienst.py", "atem": "fehlt"}
        text, problem = einrichtung()._dienst(0, json.dumps(status), "")
        self.assertTrue(problem)
        self.assertIn("v1.2.3", text)
        self.assertIn("Stimmwerk.app", text)
        self.assertIn("Atem wird nicht abgesenkt", text)
        status["atem"] = "an"
        self.assertFalse(einrichtung()._dienst(0, json.dumps(status), "")[1])
        # Ein Dienst vor v0.20.0 kennt die Felder nicht
        text, problem = einrichtung()._dienst(
            0, '{"ok": true, "zustand": "bereit", "pause": {"warten": 1}}', "")
        self.assertIn("angehalten", text)
        self.assertFalse(problem)
        self.assertEqual(einrichtung()._dienst(0, '{"ok": true, "zustand": "bereit"}', ""),
                         ("Dienst bereit", False))


class Ausgabe(unittest.TestCase):
    """Backlog E: die Zeile Ausgabe in pruefen aus dem Status des Dienstes (Tonausgabe gestört)
    und wiedergabe.log mit Grenze (protokoll_kuerzen)."""

    def setUp(self):
        import claude_sprechen
        self.c = claude_sprechen
        self.tmp = Path(tempfile.mkdtemp(prefix="ausgabe"))
        self.addCleanup(shutil.rmtree, self.tmp)

    def test_zeile_in_pruefen(self):
        seit = int(time.mktime((2026, 12, 10, 9, 38, 0, 0, 0, -1)) * 1000)
        ok = {"gestoert": False, "fehler_in_folge": 0, "seit_ms": None, "meldung": "",
              "neustarts": 0, "haengt": False}
        status = {"ok": True, "zustand": "bereit", "ausgabe": ok}
        self.assertIsNone(einrichtung()._ausgabe_pruefen(status))
        # Ein Dienst vor dieser Fassung, aus oder kaputt: keine Zeile
        for anders in ({"ok": True, "zustand": "bereit"}, {"ok": True, "zustand": "aus"}, None):
            self.assertIsNone(einrichtung()._ausgabe_pruefen(anders))
        text, problem, hinweis = einrichtung()._ausgabe_pruefen(
            {**status, "ausgabe": {**ok, "fehler_in_folge": 1, "seit_ms": seit,
                                   "meldung": "PaErrorCode -9986"}})
        self.assertEqual((problem, hinweis), (False, True))
        self.assertEqual(text, "zuletzt ein Auftrag ohne Ton seit 09:38 (PaErrorCode -9986)")
        text, problem, hinweis = einrichtung()._ausgabe_pruefen(
            {**status, "ausgabe": {**ok, "gestoert": True, "fehler_in_folge": 3,
                                   "seit_ms": seit, "meldung": "PaErrorCode -9986"}})
        self.assertEqual((problem, hinweis), (True, False))
        self.assertTrue(text.startswith("Tonausgabe gestört seit 09:38: 3 lokale Aufträge"))
        self.assertIn("sprechen.sh --beenden", text)
        text, problem, _ = einrichtung()._ausgabe_pruefen(
            {**status, "ausgabe": {**ok, "haengt": True}})
        self.assertTrue(problem)
        self.assertIn("PortAudio hing", text)
        for aufruf, woran in (("abbrechen", "die Tonausgabe antwortet nicht"),
                              ("auftrag", "der laufende Auftrag kommt nicht weiter")):
            text, problem, _ = einrichtung()._ausgabe_pruefen(
                {**status, "ausgabe": {**ok, "haengt": True},
                 "stillstand": {"aufruf": aufruf, "seit_s": 7}})
            self.assertTrue(problem)
            self.assertTrue(text.startswith(f"Dienst steht seit 7 s, {woran}"))
        self.assertEqual(
            einrichtung()._ausgabe_pruefen({**status, "erholt": {
                "zeit_ms": seit, "aufruf": "abbrechen", "mitschnitt": "/x/haenger-1.txt"}}),
            ("Dienst hing am 10.12. 09:38 und hat sich selbst neu gestartet, "
             "Mitschnitt /x/haenger-1.txt", False, True))
        text, problem, _ = einrichtung()._ausgabe_pruefen(
            {**status, "ausgabe": {**ok, "gestoert": True, "seit_ms": seit,
                                   "meldung": "Tonausgabe nicht ladbar: PortAudio fehlt"}})
        self.assertTrue(problem)
        self.assertTrue(text.startswith("Tonausgabe gestört seit 09:38 (Tonausgabe nicht ladbar"))
        self.assertNotIn("0 lokale", text)
        self.assertEqual(einrichtung()._ausgabe_pruefen(
            {**status, "ausgabe": {**ok, "neustarts": 2}}),
                         ("Tonausgabe ok, PortAudio 2-mal neu gestartet (siehe Protokoll)",
                          False, False))

    def test_haengendes_core_audio(self):
        seit = int(time.mktime((2026, 12, 24, 1, 47, 0, 0, 0, -1)) * 1000)
        status = {"ok": True, "zustand": "bereit",
                  "ausgabe": {"gestoert": True, "fehler_in_folge": 2, "haengt": False},
                  "core_audio": {"haengt": True, "seit_ms": seit}}
        text, problem, _ = einrichtung()._ausgabe_pruefen(status)
        self.assertTrue(problem)
        self.assertRegex(text, r"^Core Audio antwortet seit mindestens (24\.12\. )?01:47 nicht")
        # Erst SIGTERM, dann -9; ein Neustart des Dienstes hilft nicht und steht nicht da
        self.assertLess(text.index("sudo killall coreaudiod"),
                        text.index("sudo killall -9 coreaudiod"))
        self.assertNotIn("--beenden", text)
        for haengt in (False, None):
            status["core_audio"]["haengt"] = haengt
            self.assertTrue(
                einrichtung()._ausgabe_pruefen(status)[0].startswith("Tonausgabe gestört"))
            self.assertIsNone(einrichtung()._core_audio_zeile(status))
        self.assertIsNone(einrichtung()._core_audio_zeile([1]))

    def test_generationen_ruecken_auf(self):
        log = self.tmp / "wiedergabe.log"
        for name, inhalt in (("wiedergabe.log", "jetzt" * 10), ("wiedergabe.log.1", "eins"),
                             ("wiedergabe.log.3", "drei")):
            (self.tmp / name).write_text(inhalt, encoding="utf-8")
        self.c.protokoll_kuerzen(log, grenze=20, alte=3)
        dateien = {p.name: p.read_text(encoding="utf-8") for p in self.tmp.iterdir()
                   if not p.name.endswith(".lock")}
        self.assertEqual(dateien, {"wiedergabe.log.1": "jetzt" * 10, "wiedergabe.log.2": "eins",
                                   "wiedergabe.log.3": "drei"})

    def test_wer_die_sperre_nicht_bekommt_kuerzt_nicht(self):
        log = self.tmp / "wiedergabe.log"
        log.write_text("lang" * 10, encoding="utf-8")
        with open(self.tmp / "wiedergabe.log.lock", "a") as sperre:
            self.c._sperren(sperre)
            self.c.protokoll_kuerzen(log, grenze=20)
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()),
                         ["wiedergabe.log", "wiedergabe.log.lock"])

    def test_protokollieren_kuerzt_vorher(self):
        import functools
        ordner = self.tmp / "stimmwerk"
        ordner.mkdir()
        (ordner / "wiedergabe.log").write_text("alt" * 10, encoding="utf-8")
        with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": str(self.tmp)}), \
                mock.patch.object(self.c, "protokoll_kuerzen",
                                  functools.partial(self.c.protokoll_kuerzen, grenze=20)):
            self.c.protokollieren("neu")
        self.assertEqual((ordner / "wiedergabe.log.1").read_text(encoding="utf-8"), "alt" * 10)
        self.assertTrue((ordner / "wiedergabe.log").read_text(encoding="utf-8")
                        .endswith("claude_sprechen: neu\n"))


class Anzeige(unittest.TestCase):
    """Hook anzeige (MessageDisplay) als Subprozess und der Schalter marke [an|aus]."""

    ANTWORT = "Text\n<!-- sprechen: Hallo. -->"

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="anzeige"))
        self.addCleanup(shutil.rmtree, self.tmp)
        self.schalter = self.tmp / ".cache" / "stimmwerk" / "marke"

    def _lauf(self, eingabe, env: dict | None = None, *argumente: str):
        befehl = [sys.executable, str(SKRIPT), *(argumente or ("anzeige",))]
        daten = eingabe if isinstance(eingabe, str) else json.dumps(eingabe)
        return subprocess.run(befehl, input=daten, text=True, capture_output=True, timeout=30,
                              env={"PATH": "/usr/bin:/bin", "HOME": str(self.tmp),
                                   "CLAUDE_CONFIG_DIR": str(self.tmp / "claude"), **(env or {})})

    def _eingabe(self, **felder) -> dict:
        return {"hook_event_name": "MessageDisplay", "message_id": "m", "index": 0,
                "final": True, "delta": self.ANTWORT, **felder}

    def test_zeigt_die_marke_als_zitatzeile(self):
        self.schalter.parent.mkdir(parents=True)
        self.schalter.touch()
        lauf = self._lauf(self._eingabe())
        self.assertEqual(lauf.returncode, 0)
        self.assertEqual(json.loads(lauf.stdout), {"hookSpecificOutput": {
            "hookEventName": "MessageDisplay", "displayContent": "Text\n> 🔊 Hallo."}})

    def test_bleibt_still(self):
        self.schalter.parent.mkdir(parents=True)
        self.schalter.touch()
        for name, eingabe, env in (
                # Das Terminal schickt Zeile für Zeile: index über 0 oder final noch falsch
                ("index", self._eingabe(index=1), None),
                ("nicht final", self._eingabe(final=False), None),
                ("ohne Marke", self._eingabe(delta="Nur Text."), None),
                ("kein Text", self._eingabe(delta=None), None),
                ("SPRECHEN_AUS", self._eingabe(), {"SPRECHEN_AUS": "1"}),
                ("kaputt", "{kein json", None),
                ("liste", [1, 2], None)):
            with self.subTest(fall=name):
                lauf = self._lauf(eingabe, env)
                self.assertEqual((lauf.returncode, lauf.stdout, lauf.stderr), (0, "", ""))
        self.schalter.unlink()
        lauf = self._lauf(self._eingabe())
        self.assertEqual((lauf.returncode, lauf.stdout), (0, ""))

    def test_schalter(self):
        def marke(*argumente):
            lauf = self._lauf("", None, "marke", *argumente, "--json")
            self.assertEqual(lauf.returncode, 0, lauf.stderr)
            return json.loads(lauf.stdout)

        self.assertEqual(marke(), {"marke": False, "eingetragen": False})
        self.assertEqual(marke("an"), {"marke": True, "eingetragen": False})
        self.assertTrue(self.schalter.exists())
        (self.tmp / "claude").mkdir()
        befehl = f"/usr/bin/python3 /x/{'integrationen/claude-code/claude_sprechen.py'} anzeige"
        (self.tmp / "claude" / "settings.json").write_text(json.dumps({"hooks": {
            "MessageDisplay": [{"hooks": [{"type": "command", "command": befehl}]}]}}),
            encoding="utf-8")
        self.assertEqual(marke(), {"marke": True, "eingetragen": True})
        self.assertEqual(marke("aus"), {"marke": False, "eingetragen": True})
        self.assertFalse(self.schalter.exists())
        lauf = self._lauf("", None, "marke", "laut")
        self.assertEqual(lauf.returncode, 2)


class Zwischensatz(unittest.TestCase):
    """Marke <!-- zwischendurch: … -->: Der Hook anzeige sieht sie vor dem ersten Werkzeug und
    startet den Unterbefehl zwischendurch, der sie mit --zwischen an sprechen.sh gibt."""

    MARKE = "<!-- zwischendurch: Ich sehe nach. -->"
    TEXT = f"Kurz nachsehen.\n{MARKE}"

    def setUp(self):
        import claude_sprechen
        self.c = claude_sprechen
        self.tmp = Path(tempfile.mkdtemp(prefix="zwischen"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.protokoll = self.tmp / "aufruf.txt"
        # Erst unter anderem Namen: Der Aufruf kommt aus einem Hintergrundprozess, der Test wartet
        # auf die fertige Datei
        (self.tmp / "sprechen.sh").write_text(
            f'{{ printf "%s|%s\\n" "${{SPRECHEN_PROJEKT-}}" "$*"; cat; }} > "{self.protokoll}.neu"\n'
            f'mv "{self.protokoll}.neu" "{self.protokoll}"\n', encoding="utf-8")

    def _env(self, env: dict | None = None) -> dict:
        return {"STIMMWERK_DIR": str(self.tmp), "PATH": "/usr/bin:/bin", "HOME": str(self.tmp),
                "XDG_RUNTIME_DIR": str(self.tmp / "run"),
                "CLAUDE_CONFIG_DIR": str(self.tmp / "claude"), **(env or {})}

    def _eingabe(self, **felder) -> dict:
        return {"hook_event_name": "MessageDisplay", "session_id": "abc", "index": 0,
                "final": True, "delta": self.TEXT, "cwd": "/x/notizen", **felder}

    def _lauf(self, ereignis: str, eingabe: dict, env: dict | None = None):
        return subprocess.run([sys.executable, str(SKRIPT), ereignis], input=json.dumps(eingabe),
                              text=True, capture_output=True, timeout=30, env=self._env(env))

    def _aufruf(self) -> str:
        """Der Aufruf von sprechen.sh; er löscht das Protokoll."""
        if not self.protokoll.exists():
            return ""
        text = self.protokoll.read_text(encoding="utf-8")
        self.protokoll.unlink()
        return text

    def _verlauf(self) -> list[dict]:
        ordner = self.tmp / ".cache" / "stimmwerk" / "verlauf"
        return [json.loads(d.read_text(encoding="utf-8")) for d in sorted(ordner.glob("*.json"))]

    def _transkript(self, *texte: str) -> str:
        pfad = self.tmp / "transkript.jsonl"
        zeilen = [{"type": "user", "message": {"role": "user", "content": "Los"}}]
        zeilen += [{"type": "assistant", "message": {"content": [{"type": "text", "text": t}]}}
                   for t in texte]
        pfad.write_text("".join(json.dumps(z) + "\n" for z in zeilen), encoding="utf-8")
        return str(pfad)

    def test_die_marken_verwechseln_sich_nicht(self):
        self.assertIsNone(self.c.marke_finden(self.TEXT))
        self.assertIsNone(self.c.marke_finden("<!-- sprechen: Fertig. -->", self.c.ZWISCHENMARKE))
        self.assertEqual(self.c.marke_finden(self.TEXT, self.c.ZWISCHENMARKE), "Ich sehe nach.")

    def test_welche_marke_zaehlt(self):
        for name, delta, erwartet in (
                ("am Ende", self.TEXT, ("Ich sehe nach.", "")),
                ("mit Stimme", "<!-- zwischendurch dozent: Ich sehe nach. -->",
                 ("Ich sehe nach.", "dozent")),
                ("im Codeblock", f"{ZAUN3}\n{self.MARKE}\n{ZAUN3}\nText", ("", "")),
                ("in Backticks", f"Die Marke `{self.MARKE}` ist neu.", ("", "")),
                ("leer", "Text\n<!-- zwischendurch: -->", ("", "")),
                # Mit Sprechmarke ist es die fertige Antwort oder der Text vor einer Rückfrage
                ("beide Marken", f"{self.TEXT}\n<!-- sprechen: Fertig. -->", ("", ""))):
            with self.subTest(fall=name):
                self.assertEqual(self.c.zwischensatz(self._eingabe(delta=delta)), erwartet)

    def test_im_terminal_entscheidet_das_transkript(self):
        # Dort kommt nur die Zeile mit der Marke; ob sie in einem Codeblock steht, zeigt erst der
        # ganze Text
        zeile = {"index": 1, "delta": self.MARKE}
        pfad = self._transkript("Davor.", self.TEXT)
        self.assertEqual(self.c.zwischensatz(self._eingabe(**zeile, transcript_path=pfad)),
                         ("Ich sehe nach.", ""))
        with mock.patch.object(self.c, "TRANSKRIPT_WARTEN", 0):
            for text in (f"{ZAUN3}\n{self.MARKE}\n{ZAUN3}", "Ohne Marke",
                         f"{self.TEXT}\n<!-- sprechen: Fertig. -->"):
                pfad = self._transkript(text)
                self.assertEqual(self.c.zwischensatz(self._eingabe(**zeile, transcript_path=pfad)),
                                 ("", ""), text)
            self.assertEqual(self.c.zwischensatz(self._eingabe(**zeile)), ("", ""))

    def test_anzeige_startet_den_zwischensatz(self):
        vorher = time.time_ns() // 1_000_000
        lauf = self._lauf("anzeige", self._eingabe())
        self.assertEqual((lauf.returncode, lauf.stdout, lauf.stderr), (0, "", ""))
        frist = time.monotonic() + 20
        while not self.protokoll.exists() and time.monotonic() < frist:
            time.sleep(0.05)
        kopf, text = self._aufruf().split("\n", 1)
        self.assertEqual(text, "Ich sehe nach.")
        self.assertTrue(kopf.startswith("notizen|-v kollege -t 1.0 --lauter 8 --quelle abc "
                                        "--ansage Aus Notizen. --zwischen "), kopf)
        # MS ist der Start des Hooks, nicht der des zweiten Prozesses
        self.assertLessEqual(vorher, int(kopf.split("--zwischen ")[1].split()[0]))
        [eintrag] = self._verlauf()
        self.assertEqual((eintrag["text"], eintrag["zwischen"]), ("Ich sehe nach.", True))

    def test_zwischensatz_schreibt_seine_zeile_der_kette(self):
        # Ohne die Stoppuhr in _befehl fehlte sie still, und kette.py sähe keine Zwischensätze
        lauf = self._lauf("zwischendurch", self._eingabe())
        self.assertEqual((lauf.returncode, self._aufruf().split("\n", 1)[1]),
                         (0, "Ich sehe nach."))
        [log] = (self.tmp / "run").rglob("wiedergabe.log")
        ketten = [json.loads(z.split("Kette: ", 1)[1])
                  for z in log.read_text(encoding="utf-8").splitlines() if "Kette: " in z]
        self.assertEqual([k["ereignis"] for k in ketten], ["zwischendurch"])

    def test_anzeige_startet_nichts_ohne_anlass(self):
        with mock.patch.object(self.c.subprocess, "Popen") as popen, \
                mock.patch.object(self.c, "wiedergabe_log", return_value=self.tmp / "log"):
            for eingabe in (self._eingabe(delta="Nur Text."), self._eingabe(delta=None),
                            self._eingabe(delta="Text\n<!-- sprechen: Fertig. -->"),
                            self._eingabe(agent_id="a1")):  # Subagenten sprechen nicht
                self.c.zwischensatz_anstossen(eingabe)
            popen.assert_not_called()
            self.c.zwischensatz_anstossen(self._eingabe())
            popen.assert_called_once()

    def test_anzeige_zeigt_ihn_als_zitatzeile(self):
        with mock.patch.object(self.c, "marke_zeigen_an", return_value=True):
            self.assertEqual(self.c.anzeige(self._eingabe()),
                             "Kurz nachsehen.\n> 🔊 Ich sehe nach.")

    def test_bleibt_still(self):
        geheim = "<!-- zwischendurch: Das Passwort: Sommer2026! geht. -->"
        for name, eingabe, env in (
                ("abgeschaltet", self._eingabe(), {"SPRECHEN_ZWISCHENDURCH": "0"}),
                ("SPRECHEN_AUS", self._eingabe(), {"SPRECHEN_AUS": "1"}),
                ("Zugangsdaten", self._eingabe(delta=geheim), None),
                ("ohne Marke", self._eingabe(delta="Text"), None),
                ("keine Eingabe", [], None)):
            with self.subTest(fall=name):
                self.assertEqual(self._lauf("zwischendurch", eingabe, env).returncode, 0)
                self.assertEqual(self._aufruf(), "")
        for modus in ("aus", "datei"):
            self._lauf("prompt", {"session_id": "abc", "prompt": f"/sprechen {modus}"},
                       {"SPRECHEN_VORSTART": "0"})
            self._lauf("zwischendurch", self._eingabe())
            self.assertEqual(self._aufruf(), "", modus)
        self.assertEqual(self._verlauf(), [])

    def test_stumm_nur_in_den_verlauf(self):
        ordner = self.tmp / ".cache" / "stimmwerk"
        ordner.mkdir(parents=True)
        (ordner / "stumm-projekte").write_text(f"{int(time.time()) + 600}\tnotizen\n",
                                               encoding="utf-8")
        self._lauf("zwischendurch", self._eingabe())
        (ordner / "stumm-projekte").unlink()
        (ordner / "stumm").write_text(f"{time.time():.0f}\n", encoding="utf-8")
        self._lauf("zwischendurch", self._eingabe())
        self.assertEqual(self._aufruf(), "")
        self.assertEqual([e["still"] for e in self._verlauf()], ["projekt", "stumm"])

    def test_stop_spricht_danach_wie_immer(self):
        self._lauf("start", {"session_id": "abc", "source": "startup"},
                   {"SPRECHEN_VORSTART": "0"})
        self._lauf("zwischendurch", self._eingabe())
        self.assertIn("Ich sehe nach.", self._aufruf())
        # Derselbe Text als Antwort klingt trotzdem, und ohne Sprechmarke kommt der Ersatzsatz
        self._lauf("stop", self._eingabe(
            last_assistant_message="Text\n<!-- sprechen: Ich sehe nach. -->"))
        self.assertIn("Ich sehe nach.", self._aufruf())
        self._lauf("stop", self._eingabe(last_assistant_message=self.TEXT))
        self.assertIn("Fertig, die Antwort steht im Text.", self._aufruf())

    def test_variablen_vor_dem_stop_hook_gelten(self):
        (self.tmp / "claude").mkdir()
        (self.tmp / "claude" / "settings.json").write_text(json.dumps({"hooks": {"Stop": [
            {"hooks": [{"type": "command", "command":
                        "SPRECHEN_STIMME=dozent /usr/bin/python3 "
                        "/x/integrationen/claude-code/claude_sprechen.py stop"}]}]}}),
            encoding="utf-8")
        self._lauf("zwischendurch", self._eingabe())
        self.assertIn("-v dozent ", self._aufruf())

    def test_veraltet(self):
        jetzt = time.time_ns() // 1_000_000
        with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": str(self.tmp / "run")}):
            def veraltet(alter_s: float) -> bool:
                return self.c.zwischensatz_veraltet(
                    {"quelle": "abc", "zwischen": jetzt - round(alter_s * 1000)})

            self.assertFalse(veraltet(1))
            self.assertTrue(veraltet(self.c.ZWISCHEN_HOECHSTENS + 1))
            for auftrag in ({}, {"zwischen": 0}, {"zwischen": True}, {"zwischen": "1"}):
                self.assertFalse(self.c.zwischensatz_veraltet(auftrag), auftrag)
            # Eine Sprechmarke danach heißt: Claude ist weiter
            self.c.gesprochen_merken("abc", "Fertig.", self.c.GESPROCHEN_STOP)
            self.assertTrue(veraltet(1))
            self.assertFalse(veraltet(-5))

    def test_abspielen_laesst_einen_veralteten_weg(self):
        auftrag = {"args": ["-v", "kollege"], "text": "Ich sehe nach.", "quelle": "abc"}
        jetzt = time.time_ns() // 1_000_000
        with mock.patch.object(self.c, "aufrufen", return_value=0) as aufrufen, \
                mock.patch.object(self.c, "geraete", return_value=["hier"]), \
                mock.patch.object(self.c, "geraet_waehlen", return_value="hier"), \
                mock.patch.object(self.c, "zustand_ordner", return_value=self.tmp), \
                mock.patch.object(self.c, "stumm_seit", return_value=None), \
                mock.patch.object(self.c, "WINDOWS", False), \
                mock.patch.dict(os.environ):
            os.environ.pop("SPRECHEN_ENTFERNT", None)
            self.assertEqual(self.c.abspielen({**auftrag, "zwischen": jetzt - 60_000}), 0)
            aufrufen.assert_not_called()
            self.assertEqual(self.c.abspielen({**auftrag, "zwischen": jetzt}), 0)
        self.assertEqual(aufrufen.call_args.args[0],
                         ["-v", "kollege", "--zwischen", str(jetzt), "-"])

    def test_geliefert_kommt_der_zeitpunkt_als_umgebung(self):
        # Als Option bräche ein älteres sprechen.sh auf dem Rechner dort ab
        ssh = self.tmp / "bin" / "ssh"
        ssh.parent.mkdir()
        ssh.write_text(f'#!/bin/sh\nprintf "%s\\n" "$*" > "{self.tmp}/ssh.txt"\ncat >/dev/null\n'
                       "printf PCM\n", encoding="utf-8")
        ssh.chmod(0o755)
        jetzt = time.time_ns() // 1_000_000
        auftrag = {"args": ["-v", "kollege", "--quelle", "abc"], "text": "Ich sehe nach.",
                   "quelle": "abc"}
        env = {"SPRECHEN_ENTFERNT": "mac", "SPRECHEN_PLAYER": "/bin/sh -c 'cat >/dev/null'",
               "PATH": f"{ssh.parent}:/usr/bin:/bin"}
        self._lauf("abspielen", {**auftrag, "zwischen": jetzt}, env)
        aufruf = (self.tmp / "ssh.txt").read_text(encoding="utf-8")
        self.assertIn(f"env SPRECHEN_ZWISCHENSATZ={jetzt} ", aufruf)
        self.assertNotIn("--zwischen", aufruf)
        # Eine Antwort trägt ihn nie, auch nicht geerbt
        self._lauf("abspielen", auftrag, {**env, "SPRECHEN_ZWISCHENSATZ": "1"})
        self.assertNotIn("ZWISCHENSATZ", (self.tmp / "ssh.txt").read_text(encoding="utf-8"))

    def test_regeln_nur_mit_hook(self):
        def kontext(env: dict | None = None) -> str:
            lauf = self._lauf("start", {"session_id": "abc", "source": "startup"},
                              {"SPRECHEN_VORSTART": "0", **(env or {})})
            return json.loads(lauf.stdout)["hookSpecificOutput"]["additionalContext"]

        ohne = kontext()
        self.assertNotIn("zwischendurch:", ohne)
        self.assertIn("### Was sonst gilt", ohne)
        (self.tmp / "claude").mkdir()
        befehl = "/usr/bin/python3 /x/integrationen/claude-code/claude_sprechen.py anzeige"
        (self.tmp / "claude" / "settings.json").write_text(json.dumps({"hooks": {
            "MessageDisplay": [{"hooks": [{"type": "command", "command": befehl}]}]}}),
            encoding="utf-8")
        mit = kontext()
        self.assertTrue(mit.startswith(ohne))
        self.assertIn("<!-- zwischendurch: ", mit)
        self.assertEqual(kontext({"SPRECHEN_ZWISCHENDURCH": "0"}), ohne)

    def test_ganz_uebergeht_ihn(self):
        self._lauf("stop", self._eingabe(
            last_assistant_message="Die ganze Antwort.\n<!-- sprechen: Fertig. -->"))
        self._lauf("zwischendurch", self._eingabe())
        self._aufruf()
        lauf = subprocess.run([sys.executable, str(SKRIPT), "nochmal", "--ganz"], text=True,
                              capture_output=True, timeout=30, env=self._env())
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        self.assertIn("Die ganze Antwort.", self._aufruf())

    def test_frist_wie_im_dienst(self):
        dienst = (SKRIPT.parents[2] / "werkzeuge" / "sprechdienst.py").read_text(encoding="utf-8")
        self.assertIn(f"\nZWISCHEN_HOECHSTENS = {self.c.ZWISCHEN_HOECHSTENS}\n", dienst)

    def test_halbes_emoji_im_zwischensatz(self):
        lauf = self._lauf("zwischendurch", self._eingabe(
            delta="Los \ud83d\n<!-- zwischendurch: Ich sehe \ud83d nach. -->"))
        self.assertEqual((lauf.returncode, "Traceback" in lauf.stderr), (0, False), lauf.stderr)
        self.assertTrue(self._aufruf().endswith("Ich sehe nach."))


class Einrichtung(unittest.TestCase):
    """eintragen, austragen und einstellen gegen settings.json in einem eigenen
    CLAUDE_CONFIG_DIR; die echte Einrichtung bleibt unberührt."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="einrichtung"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.config = self.tmp / "claude"
        self.config.mkdir()
        self.settings = self.config / "settings.json"
        # Ohne SPRECHEN_* aus der Umgebung des Entwicklers: Sie gälte vor der Einstellungsdatei,
        # und eine Gerätewahl oder ein Fernbetrieb ließe pruefen echte Geräte fragen. Ohne
        # STIMMWERK_STIMMEN: Die privaten Stimmen des Entwicklers gälten sonst als vorhanden
        eigene = {k: v for k, v in os.environ.items()
                  if not k.startswith("SPRECHEN_") and k != "STIMMWERK_STIMMEN"}
        self.env = {**eigene, "CLAUDE_CONFIG_DIR": str(self.config), "HOME": str(self.tmp),
                    "XDG_CONFIG_HOME": str(self.tmp / "xdg")}

    def _lauf(self, *argumente: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SKRIPT), *argumente], capture_output=True,
                              text=True, timeout=30, env=self.env, stdin=subprocess.DEVNULL)

    def _json(self, *argumente: str) -> tuple[int, dict]:
        lauf = self._lauf(*argumente, "--json")
        return lauf.returncode, json.loads(lauf.stdout)

    def _schreiben(self, daten) -> str:
        text = json.dumps(daten) if not isinstance(daten, str) else daten
        self.settings.write_text(text, encoding="utf-8")
        return text

    def test_leere_einrichtung_und_zurueck(self):
        rc, plan = self._json("eintragen")
        self.assertEqual(rc, 0)
        self.assertFalse(self.settings.exists())  # ohne --anwenden nur gezeigt
        rc, ergebnis = self._json("eintragen", "--anwenden", plan["pruefwert"])
        self.assertEqual(rc, 0, ergebnis)
        self.assertTrue(ergebnis["angewendet"])
        daten = json.loads(self.settings.read_text(encoding="utf-8"))
        # StopFailure gehört zum Grundbestand: Ohne ihn bliebe ein Abbruch durch Fehler still
        self.assertEqual(sorted(daten["hooks"]), ["Stop", "StopFailure", "UserPromptSubmit"])
        abbruch = daten["hooks"]["StopFailure"][0]
        self.assertNotIn("matcher", abbruch)
        self.assertTrue(abbruch["hooks"][0]["async"])
        self.assertTrue(abbruch["hooks"][0]["command"].endswith("claude_sprechen.py abbruch"))
        self.assertTrue((self.config / "commands" / "sprechen.md").is_symlink())
        rc, zweiter = self._json("eintragen", "--anwenden")
        self.assertEqual(rc, 0)
        self.assertFalse(zweiter["aenderung"])  # kein zweiter Eintrag
        rc, _ = self._json("austragen", "--anwenden")
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(self.settings.read_text(encoding="utf-8")), {})
        self.assertFalse((self.config / "commands" / "sprechen.md").exists())

    def test_fremdes_bleibt_und_austragen_stellt_den_inhalt_wieder_her(self):
        vorher = {"env": {"FOO": "1"}, "model": "x", "hooks": {
            "Stop": [{"hooks": [{"type": "command", "command": "echo fremd"}]}],
            "PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "w"}]}]}}
        self._schreiben(vorher)
        rc, _ = self._json("eintragen", "--immer-an", "--ansage-warten", "--anwenden")
        self.assertEqual(rc, 0)
        daten = json.loads(self.settings.read_text(encoding="utf-8"))
        self.assertEqual(daten["env"], {"FOO": "1"})
        self.assertEqual(daten["hooks"]["Stop"][0]["hooks"][0]["command"], "echo fremd")
        self.assertEqual(daten["hooks"]["Notification"][0]["matcher"],
                         "permission_prompt|elicitation_dialog|elicitation_url_dialog")
        self.assertTrue(daten["hooks"]["Stop"][1]["hooks"][0]["async"])
        # Rückfrage und Freigabe: eine eigene Gruppe neben dem fremden PreToolUse-Hook
        frage = daten["hooks"]["PreToolUse"][1]
        self.assertEqual(frage["matcher"], "AskUserQuestion|ExitPlanMode")
        self.assertTrue(frage["hooks"][0]["command"].endswith("claude_sprechen.py frage"))
        freigabe = daten["hooks"]["PermissionRequest"][0]
        self.assertNotIn("matcher", freigabe)
        self.assertTrue(freigabe["hooks"][0]["async"])
        self.assertTrue(freigabe["hooks"][0]["command"].endswith("claude_sprechen.py freigabe"))
        rc, _ = self._json("austragen", "--anwenden")
        self.assertEqual(rc, 0)
        # Inhaltlich gleich, nicht bytegleich: json.dump schreibt mit eigener Einrückung
        self.assertEqual(json.loads(self.settings.read_text(encoding="utf-8")), vorher)

    def test_anzeige_nur_mit_option(self):
        rc, plan = self._json("eintragen", "--anzeige")
        self.assertEqual(rc, 0)
        rc, ergebnis = self._json("eintragen", "--anzeige", "--anwenden", plan["pruefwert"])
        self.assertEqual(rc, 0, ergebnis)
        daten = json.loads(self.settings.read_text(encoding="utf-8"))
        self.assertEqual(sorted(daten["hooks"]),
                         ["MessageDisplay", "Stop", "StopFailure", "UserPromptSubmit"])
        anzeige = daten["hooks"]["MessageDisplay"][0]
        self.assertNotIn("matcher", anzeige)
        # Synchron mit kurzer Frist: Claude Code zeigt, was der Hook ausgibt
        self.assertNotIn("async", anzeige["hooks"][0])
        self.assertEqual(anzeige["hooks"][0]["timeout"], 2)
        self.assertTrue(anzeige["hooks"][0]["command"].endswith("claude_sprechen.py anzeige"))
        lauf = self._lauf("marke", "--json")
        self.assertEqual(json.loads(lauf.stdout)["eingetragen"], True)
        rc, _ = self._json("austragen", "--anwenden")
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(self.settings.read_text(encoding="utf-8")), {})

    def test_stopfailure_bekommt_das_praefix_des_stop_hooks_und_fremdes_bleibt(self):
        # Eine Einrichtung von vor dem StopFailure-Hook mit Fernbetrieb vor dem Stop-Hook und
        # dem StopFailure-Hook eines anderen Programms (wie iTerm2)
        self._json("eintragen", "--anwenden")
        daten = json.loads(self.settings.read_text(encoding="utf-8"))
        stop = daten["hooks"]["Stop"][0]["hooks"][0]
        schutz, aufruf = stop["command"].split("; ", 1)
        stop["command"] = f"{schutz}; SPRECHEN_ENTFERNT=mac {aufruf}"
        daten["hooks"]["StopFailure"] = [{"hooks": [{"type": "command", "command": "it2 hook"}]}]
        self._schreiben(daten)
        rc, _ = self._json("eintragen", "--anwenden")
        self.assertEqual(rc, 0)
        daten = json.loads(self.settings.read_text(encoding="utf-8"))
        gruppen = daten["hooks"]["StopFailure"]
        self.assertEqual(gruppen[0]["hooks"][0]["command"], "it2 hook")
        self.assertIn("; SPRECHEN_ENTFERNT=mac ", gruppen[1]["hooks"][0]["command"])
        self.assertTrue(gruppen[1]["hooks"][0]["command"].endswith("claude_sprechen.py abbruch"))
        # pruefen sieht StopFailure wie Stop (den Prompt-Hook ohne Präfix meldet es zu Recht)
        lauf = self._lauf("pruefen")
        self.assertIn("Stop mac, StopFailure mac,", lauf.stdout)
        self.assertNotIn("Ohne StopFailure", lauf.stdout)

    def test_andere_installation_ist_ein_konflikt_und_umstellen_behaelt_das_praefix(self):
        fremd = ("SPRECHEN_GERAETE='hier macbook' /alt/.venv/bin/python "
                 "/alt/integrationen/claude-code/claude_sprechen.py stop")
        text = self._schreiben({"hooks": {"Stop": [{"hooks": [
            {"type": "command", "async": True, "command": fremd}]}]}})
        rc, plan = self._json("eintragen", "--anwenden")
        self.assertEqual(rc, 1)
        self.assertTrue(plan["konflikte"])
        self.assertEqual(self.settings.read_text(encoding="utf-8"), text)  # nichts geschrieben
        rc, _ = self._json("eintragen", "--umstellen", "--anwenden")
        self.assertEqual(rc, 0)
        import claude_sprechen
        daten = json.loads(self.settings.read_text(encoding="utf-8"))
        befehl = daten["hooks"]["Stop"][0]["hooks"][0]["command"]
        self.assertIn("SPRECHEN_GERAETE='hier macbook' ", befehl)
        self.assertIn(str(SKRIPT), befehl)
        self.assertTrue(daten["hooks"]["Stop"][0]["hooks"][0]["async"])
        # Das Präfix liest pruefen weiter als Variable, nicht als Befehlsnamen
        _, _, praefixe = claude_sprechen.hooks_lesen(daten)
        self.assertEqual(praefixe["Stop"], {"SPRECHEN_GERAETE": "hier macbook"})

    def test_ungueltiges_json_bleibt_unberuehrt(self):
        text = self._schreiben('{"hooks": ')
        lauf = self._lauf("eintragen", "--anwenden")
        self.assertEqual(lauf.returncode, 1)
        self.assertIn("nicht lesbar", lauf.stdout)
        self.assertEqual(self.settings.read_text(encoding="utf-8"), text)

    def test_geaenderter_pruefwert_schreibt_nicht(self):
        self._schreiben({"env": {}})
        _, plan = self._json("eintragen")
        text = self._schreiben({"env": {"NEU": "1"}})  # Claude Code schrieb inzwischen
        rc, ergebnis = self._json("eintragen", "--anwenden", plan["pruefwert"])
        self.assertEqual(rc, 1)
        self.assertIn("anders als beim Plan", ergebnis["fehler"])
        self.assertEqual(self.settings.read_text(encoding="utf-8"), text)

    def test_datei_statt_link_bleibt(self):
        (self.config / "commands").mkdir()
        eigene = self.config / "commands" / "sprechen.md"
        eigene.write_text("meine Fassung", encoding="utf-8")
        rc, plan = self._json("eintragen", "--anwenden")
        self.assertEqual(rc, 1)
        self.assertEqual(plan["link"]["aktion"], "bleibt")
        self.assertEqual(eigene.read_text(encoding="utf-8"), "meine Fassung")

    def test_sicherung_wird_nie_ueberschrieben(self):
        self._schreiben({"env": {"A": "1"}})
        self.assertEqual(self._json("eintragen", "--anwenden")[0], 0)
        self.assertEqual(self._json("austragen", "--anwenden")[0], 0)
        sicherungen = sorted(self.config.glob("settings.json.stimmwerk-*"))
        self.assertEqual(len(sicherungen), 2)
        inhalte = {s.read_text(encoding="utf-8") for s in sicherungen}
        self.assertIn('{"env": {"A": "1"}}', inhalte)  # die ursprüngliche Datei

    def test_befehl_mit_leerzeichen_im_pfad_laesst_sich_wieder_zerlegen(self):
        import claude_sprechen
        python = Path("/Programme mit Leerzeichen/Stimmwerk.app/python/bin/python3")
        with mock.patch.object(claude_sprechen, "kern_python", return_value=python):
            befehl = einrichtung().hook_befehl("stop", "SPRECHEN_LAUTER=12")
        eintrag = claude_sprechen.eintrag_zerlegen("Stop", 0, 0, befehl)
        self.assertEqual(eintrag.python, str(python))
        self.assertEqual(eintrag.praefix, "SPRECHEN_LAUTER=12")
        self.assertEqual(eintrag.unterbefehl, "stop")
        self.assertTrue(eintrag.eigen)

    def test_schutz_laesst_den_hook_still_enden(self):
        # Das Python fehlt, etwa nach dem Löschen der App: Exit 0 statt eines Fehlers bei jeder
        # Eingabe in Claude Code
        import claude_sprechen
        with mock.patch.object(claude_sprechen, "kern_python",
                               return_value=Path("/gibt/es/nicht/python3")):
            befehl = einrichtung().hook_befehl("prompt")
        lauf = subprocess.run(["/bin/sh", "-c", befehl], capture_output=True, timeout=10)
        self.assertEqual(lauf.returncode, 0)
        self.assertEqual(lauf.stderr, b"")

    def test_einstellen_schreibt_eine_zeile_und_meldet_ueberstimmen(self):
        conf = self.tmp / "xdg" / "stimmwerk" / "sprechen.conf"
        conf.parent.mkdir(parents=True)
        conf.write_text("# meine Notiz\nSPRECHEN_TEMPO=1.1\nSPRECHEN_STIMME=dozent\n",
                        encoding="utf-8")
        self._schreiben({"env": {"SPRECHEN_STIMME": "andacht"}})
        rc, ergebnis = self._json("einstellen", "SPRECHEN_STIMME=marketing")
        self.assertEqual(rc, 0, ergebnis)
        self.assertEqual(conf.read_text(encoding="utf-8"),
                         "# meine Notiz\nSPRECHEN_TEMPO=1.1\nSPRECHEN_STIMME=marketing\n")
        self.assertEqual(ergebnis["ueberstimmt"], ["env in settings.json"])
        self.assertEqual(self._json("einstellen", "SPRECHEN_TEMPO=")[0], 0)  # entfernt
        self.assertNotIn("SPRECHEN_TEMPO", conf.read_text(encoding="utf-8"))

    def test_einstellen_weist_falsches_ab(self):
        self.assertEqual(self._lauf("einstellen", "GIBT_ES_NICHT=1").returncode, 2)
        self.assertEqual(self._lauf("einstellen", "SPRECHEN_STIMME=niemand").returncode, 1)
        self.assertEqual(self._lauf("einstellen").returncode, 2)

    def test_einstellen_prueft_das_tempo(self):
        # Ein Tempo, das der Dienst ablehnt, ließe jede Antwort scheitern
        conf = self.tmp / "xdg" / "stimmwerk" / "sprechen.conf"
        for wert in ("0.5", "0.85", "1.0", "2.0"):
            with self.subTest(wert=wert):
                rc, ergebnis = self._json("einstellen", f"SPRECHEN_TEMPO={wert}")
                self.assertEqual(rc, 0, ergebnis)
                self.assertEqual(conf.read_text(encoding="utf-8"), f"SPRECHEN_TEMPO={wert}\n")
        for wert in ("1,0", "abc", "0.49", "2.01", "nan", "inf"):
            with self.subTest(wert=wert):
                rc, ergebnis = self._json("einstellen", f"SPRECHEN_TEMPO={wert}")
                self.assertEqual(rc, 1, ergebnis)
                self.assertIn("keine Zahl", ergebnis["fehler"])
                self.assertEqual(conf.read_text(encoding="utf-8"), "SPRECHEN_TEMPO=2.0\n")

    def test_einstellen_prueft_lauter_und_leerlauf(self):
        for name, gut, falsch in (
                ("SPRECHEN_LAUTER", ("0", "8", "15"), ("laut", "-1", "15.5", "nan")),
                ("SPRECHEN_LEERLAUF", ("0", "7200"), ("2h", "-1", "nan", "inf"))):
            for wert in gut:
                self.assertEqual(self._json("einstellen", f"{name}={wert}")[0], 0, wert)
            for wert in falsch:
                rc, ergebnis = self._json("einstellen", f"{name}={wert}")
                self.assertEqual(rc, 1, wert)
                self.assertIn("keine Zahl", ergebnis["fehler"])

    def test_pruefen_meldet_werte_die_nicht_gelten(self):
        # Von Hand eingetragen oder eine Stimme, die es nicht mehr gibt: Mit den ersten beiden
        # scheitert jede Antwort, mit dem dritten gilt still die Vorgabe
        self._schreiben({"env": {"SPRECHEN_STIMME": "niemand", "SPRECHEN_LAUTER": "laut",
                                 "SPRECHEN_LEERLAUF": "2h"}})
        fehler = {z["bereich"]: z["text"] for z in
                  json.loads(self._lauf("pruefen", "--json").stdout)["zeilen"]
                  if z["stufe"] == "fehler"}
        self.assertIn("niemand gibt es nicht", fehler.get("Stimme", ""))
        self.assertIn("'laut' ist keine Zahl", fehler.get("Lauter", ""))
        self.assertIn("'2h' ist keine Zahl", fehler.get("Leerlauf", ""))
        self._schreiben({"env": {"SPRECHEN_STIMME": "kollege", "SPRECHEN_LAUTER": "8",
                                 "SPRECHEN_LEERLAUF": "7200"}})
        fehler = {z["bereich"] for z in
                  json.loads(self._lauf("pruefen", "--json").stdout)["zeilen"]
                  if z["stufe"] == "fehler"}
        self.assertFalse(fehler & {"Stimme", "Lauter", "Leerlauf"}, fehler)

    def test_einstellen_prueft_die_stumm_dauer(self):
        # Gilt nur aus der Datei: env in settings.json überstimmt sie nicht
        conf = self.tmp / "xdg" / "stimmwerk" / "sprechen.conf"
        self._schreiben({"env": {"SPRECHEN_STUMM_DAUER": "1h"}})
        rc, ergebnis = self._json("einstellen", "SPRECHEN_STUMM_DAUER=2h")
        self.assertEqual((rc, ergebnis["gilt"], ergebnis["ueberstimmt"]), (0, "2h", []), ergebnis)
        for wert in ("bald", "30s", "48h", "bis 17"):
            with self.subTest(wert=wert):
                rc, ergebnis = self._json("einstellen", f"SPRECHEN_STUMM_DAUER={wert}")
                self.assertEqual(rc, 1, ergebnis)
                self.assertEqual(conf.read_text(encoding="utf-8"), "SPRECHEN_STUMM_DAUER=2h\n")

    def test_einstellen_meldet_was_gilt(self):
        # Danach setzt die Mac-App ihr Häkchen: Datei, darüber env, darüber das Präfix vor Stop
        rc, ergebnis = self._json("einstellen", "SPRECHEN_TEMPO=1.2")
        self.assertEqual((rc, ergebnis["gilt"], ergebnis["ueberstimmt"]), (0, "1.2", []))
        self._schreiben({"env": {"SPRECHEN_TEMPO": "1.0"}})
        rc, ergebnis = self._json("einstellen", "SPRECHEN_TEMPO=1.25")
        self.assertEqual((rc, ergebnis["gilt"]), (0, "1.0"))
        self.assertEqual(ergebnis["ueberstimmt"], ["env in settings.json"])
        rc, ergebnis = self._json("einstellen", "SPRECHEN_TEMPO=")
        self.assertEqual((rc, ergebnis["gilt"]), (0, "1.0"))
        # Ein Präfix nur vor dem Notification-Hook überstimmt die Antworten nicht
        def hook(befehl: str) -> list:
            return [{"hooks": [{"type": "command", "command": befehl}]}]

        self._schreiben({"hooks": {
            "Stop": hook(f"{sys.executable} {SKRIPT} stop"),
            "Notification": hook(f"SPRECHEN_TEMPO=0.9 {sys.executable} {SKRIPT} notification")}})
        rc, ergebnis = self._json("einstellen", "SPRECHEN_TEMPO=1.15")
        self.assertEqual((rc, ergebnis["gilt"]), (0, "1.15"))
        self.assertEqual(ergebnis["ueberstimmt"], ["das Präfix vor dem Notification-Hook"])
        rc, ergebnis = self._json("einstellen", "SPRECHEN_TEMPO=")
        self.assertEqual((rc, ergebnis["gilt"]), (0, None))

    def test_pruefen_meldet_doppelte_installation_und_fehlendes_skript(self):
        eigen = f"{sys.executable} {SKRIPT} stop"
        fremd = "python3 /weg/integrationen/claude-code/claude_sprechen.py stop"
        self._schreiben({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": eigen},
                                                       {"type": "command", "command": fremd}]}]}})
        lauf = self._lauf("pruefen", "--json")
        ergebnis = json.loads(lauf.stdout)
        texte = " | ".join(z["text"] for z in ergebnis["zeilen"] if z["stufe"] == "fehler")
        self.assertIn("das es nicht gibt", texte)
        self.assertIn("doppelt", texte)
        self.assertEqual(len(ergebnis["hooks_kern"]), 2)

    def test_pruefen_trennt_unlesbar_von_nichts_eingetragen(self):
        # Die Mac-App behält bei null Kern und Stimme; bei [] nimmt sie ihre eigenen
        self.assertFalse(self.settings.exists())
        self.assertEqual(self._json("pruefen")[1]["hooks_kern"], [])
        self._schreiben({})
        self.assertEqual(self._json("pruefen")[1]["hooks_kern"], [])
        for inhalt in (b"", b'{"hooks": ', b"[]", b"\xff"):
            with self.subTest(inhalt=inhalt):
                self.settings.write_bytes(inhalt)
                rc, ergebnis = self._json("pruefen")
                self.assertEqual((rc, ergebnis["hooks_kern"]), (1, None))
                erste = ergebnis["zeilen"][0]
                self.assertEqual((erste["bereich"], erste["stufe"]), ("Hooks", "fehler"))

    def test_pruefen_meldet_voicemill_daneben(self):
        # Beide Hook-Skripte lesen beide Marken: eingetragen nebeneinander spräche jede Antwort
        # zweimal, einmal deutsch und einmal englisch
        eigen = f"{sys.executable} {SKRIPT} stop"
        port = "/v/.venv/bin/python /v/integrations/claude-code/claude_speak.py stop"
        self._schreiben({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": eigen},
                                                       {"type": "command", "command": port}]}]}})
        ergebnis = json.loads(self._lauf("pruefen", "--json").stdout)
        texte = " | ".join(z["text"] for z in ergebnis["zeilen"] if z["stufe"] == "fehler")
        self.assertIn("auch voicemill ist eingetragen (Stop)", texte)
        self.assertEqual(len(ergebnis["hooks_kern"]), 1)  # voicemill ist keine Installation hiervon

    def test_symlink_bleibt_und_rechte_bleiben(self):
        # settings.json aus einem Repo mit Dotfiles: geschrieben wird das Ziel, der Link bleibt
        dotfiles = self.tmp / "dotfiles"
        dotfiles.mkdir()
        echt = dotfiles / "settings.json"
        echt.write_text('{"env": {"TOKEN": "geheim"}}', encoding="utf-8")
        echt.chmod(0o600)
        self.settings.symlink_to(echt)
        self.assertEqual(self._json("eintragen", "--anwenden")[0], 0)
        self.assertTrue(self.settings.is_symlink())
        self.assertIn("Stop", json.loads(echt.read_text(encoding="utf-8"))["hooks"])
        self.assertEqual(echt.stat().st_mode & 0o777, 0o600)
        for sicherung in self.config.glob("settings.json.stimmwerk-*"):
            self.assertEqual(sicherung.stat().st_mode & 0o777, 0o600)
        self.assertEqual(list(dotfiles.iterdir()), [echt])  # keine Zwischendatei, keine Sicherung

    def test_sicherungen_haben_eine_grenze(self):
        self._schreiben({"env": {}})
        for _ in range(einrichtung().SICHERUNGEN + 2):
            self.assertEqual(self._json("eintragen", "--anwenden")[0], 0)
            self.assertEqual(self._json("austragen", "--anwenden")[0], 0)
        self.assertEqual(len(list(self.config.glob("settings.json.stimmwerk-*"))),
                         einrichtung().SICHERUNGEN)

    def _im_prozess(self, *argumente: str) -> tuple[int, dict]:
        """Wie _json, aber im Testprozess, damit ein Test zwischen die Schritte kommt."""
        aus = io.StringIO()
        with mock.patch.dict(os.environ, self.env, clear=True), \
                mock.patch.object(sys, "stdout", aus):
            befehl, *rest = [*argumente, "--json"]
            rc = (einrichtung().einstellen(rest) if befehl == "einstellen"
                  else einrichtung().einrichten(befehl, rest))
        return rc, json.loads(aus.getvalue())

    def test_schreibt_claude_code_dazwischen_bleibt_dessen_fassung(self):
        import claude_sprechen
        fremd = '{"permissions": {"allow": ["Bash(ls)"]}}'
        echt = os.chmod
        for vorher in ('{"env": {}}', None):
            for befehl in ("eintragen",) if vorher is None else ("eintragen", "austragen"):
                with self.subTest(vorher=vorher, befehl=befehl):
                    shutil.rmtree(self.config)
                    self.config.mkdir()
                    if vorher is not None:
                        self._schreiben(vorher)
                    if befehl == "austragen":
                        self.assertEqual(self._json("eintragen", "--anwenden")[0], 0)
                    sicherungen = sorted(self.config.glob("settings.json.stimmwerk-*"))

                    def chmod(*args, **kw):  # der letzte Schritt vor dem Ersetzen
                        echt(*args, **kw)
                        self._schreiben(fremd)

                    with mock.patch.object(claude_sprechen.os, "chmod", chmod):
                        rc, ergebnis = self._im_prozess(befehl, "--anwenden")
                    self.assertEqual(rc, 1)
                    self.assertIn("anders als beim Plan", ergebnis["fehler"])
                    self.assertFalse(ergebnis["angewendet"])
                    self.assertEqual(self.settings.read_text(encoding="utf-8"), fremd)
                    # Keine überzählige Sicherung und keine Zwischendatei
                    self.assertEqual(sorted(self.config.glob("settings.json.stimmwerk-*")),
                                     sicherungen)
                    self.assertEqual(list(self.config.glob(".settings.json*")), [])
        # Der nächste Lauf nimmt die neue Fassung und ergänzt sie
        self.assertEqual(self._json("eintragen", "--anwenden")[0], 0)
        daten = json.loads(self.settings.read_text(encoding="utf-8"))
        self.assertEqual(daten["permissions"], {"allow": ["Bash(ls)"]})
        self.assertIn("Stop", daten["hooks"])

    def test_gleichzeitige_einrichtungen_verlieren_nichts(self):
        aufrufe = (["--ansage-warten"], ["--anzeige"], ["--immer-an"])
        for _ in range(3):
            shutil.rmtree(self.config)
            self.config.mkdir()
            laeufe = [subprocess.Popen([sys.executable, str(SKRIPT), "eintragen", *optionen,
                                        "--anwenden"], stdout=subprocess.PIPE, text=True,
                                       stderr=subprocess.STDOUT, env=self.env)
                      for optionen in aufrufe]
            ausgaben = [p.communicate(timeout=30)[0] for p in laeufe]
            self.assertEqual([p.returncode for p in laeufe], [0] * 3, ausgaben)
            hooks = json.loads(self.settings.read_text(encoding="utf-8"))["hooks"]
            self.assertLessEqual({"Notification", "PermissionRequest", "PreToolUse",
                                  "MessageDisplay", "SessionStart", "Stop"}, set(hooks))

    def test_gleichzeitiges_einstellen_verliert_keine_zeile(self):
        import claude_sprechen
        werte = {"SPRECHEN_TEMPO": "1.1", "SPRECHEN_LAUTER": "3", "SPRECHEN_LEERLAUF": "7200",
                 "SPRECHEN_STUMM_DAUER": "2h", "SPRECHEN_ANSAGE": "0"}
        self.assertLessEqual(set(werte), set(claude_sprechen.KONFIG_NAMEN))
        datei = self.tmp / "xdg" / "stimmwerk" / "sprechen.conf"
        for _ in range(3):
            datei.unlink(missing_ok=True)
            laeufe = [subprocess.Popen([sys.executable, str(SKRIPT), "einstellen", f"{n}={w}"],
                                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                       text=True, env=self.env) for n, w in werte.items()]
            ausgaben = [p.communicate(timeout=30)[0] for p in laeufe]
            self.assertEqual([p.returncode for p in laeufe], [0] * len(werte), ausgaben)
            self.assertEqual(sorted(datei.read_text(encoding="utf-8").splitlines()),
                             sorted(f"{n}={w}" for n, w in werte.items()))

    def test_haengende_sperre_haelt_nicht_ewig_auf(self):
        self._schreiben({"env": {}})
        for sperre, argumente in (
                (einrichtung().EINRICHTEN_SPERRE, ("eintragen", "--anwenden")),
                (einrichtung().EINSTELLEN_SPERRE, ("einstellen", "SPRECHEN_TEMPO=1.1"))):
            with self.subTest(sperre=sperre), \
                    mock.patch.object(einrichtung(), "SPERRE_WARTEN", 0.2):
                with mock.patch.dict(os.environ, self.env, clear=True):
                    halter = einrichtung()._allein(sperre)
                with halter:
                    rc, ergebnis = self._im_prozess(*argumente)
                self.assertEqual(rc, 1)
                self.assertIn("gesperrt", ergebnis["fehler"])
                self.assertEqual(self._im_prozess(*argumente)[0], 0)  # danach wieder frei
        self.assertEqual(self._json("eintragen")[0], 0)

    def test_schutz_endet_auch_ohne_skript_still(self):
        # Python bleibt, der Klon ist verschoben: ohne Schutz Exit 2, und Claude Code verwürfe
        # jede Eingabe
        import claude_sprechen
        with mock.patch.object(claude_sprechen, "SKRIPT", Path("/weg/claude_sprechen.py")):
            befehl = einrichtung().hook_befehl("prompt")
        lauf = subprocess.run(["/bin/sh", "-c", befehl], capture_output=True, timeout=10)
        self.assertEqual((lauf.returncode, lauf.stderr), (0, b""))

    def test_umstellen_behaelt_env_cd_und_unterbefehl(self):
        import claude_sprechen
        alt = "/alt/integrationen/claude-code/claude_sprechen.py"
        for befehl, bleibt in (
                (f"env SPRECHEN_LAUTER=4 /alt/.venv/bin/python {alt} stop",
                 "env SPRECHEN_LAUTER=4 "),
                (f'export SPRECHEN_GERAETE="hier mb"; /alt/.venv/bin/python {alt} stop',
                 'export SPRECHEN_GERAETE="hier mb"; '),
                (f"cd /tmp && nice -n 5 /alt/.venv/bin/python {alt} stop", "cd /tmp && nice -n 5 "),
                (f"(cd /tmp; /alt/.venv/bin/python {alt} stop)", "(cd /tmp; "),
                # Prüft der Nutzer selbst eine Datei, ist das nicht der Schutz
                (f"[ -f /tmp/an ] || exit 0; /alt/.venv/bin/python {alt} stop",
                 "[ -f /tmp/an ] || exit 0; ")):
            e = claude_sprechen.eintrag_zerlegen("Stop", 0, 0, befehl)
            neu = einrichtung().umgestellt(e)
            self.assertIn(bleibt, neu)
            self.assertNotIn("/alt/", neu)
            self.assertEqual(claude_sprechen.eintrag_zerlegen("Stop", 0, 0, neu).unterbefehl,
                             "stop")
            self.assertTrue(claude_sprechen.eintrag_zerlegen("Stop", 0, 0, neu).eigen)
            self.assertEqual(subprocess.run(["/bin/sh", "-n", "-c", neu]).returncode, 0, neu)

    def test_zwei_fremde_ergeben_einen_eintrag(self):
        befehle = [f"python3 /{n}/integrationen/claude-code/claude_sprechen.py stop"
                   for n in ("a", "b")]
        self._schreiben({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": b}]}
                                            for b in befehle]}})
        rc, ergebnis = self._json("eintragen", "--umstellen", "--anwenden")
        self.assertEqual(rc, 0, ergebnis)
        daten = json.loads(self.settings.read_text(encoding="utf-8"))
        self.assertEqual(len(daten["hooks"]["Stop"]), 1)  # sonst spräche jede Antwort doppelt

    def test_zusammengesetzter_befehl_bleibt_beim_austragen(self):
        import claude_sprechen
        eigen = f"{sys.executable} {SKRIPT} stop"
        self._schreiben({"hooks": {"Stop": [{"hooks": [
            {"type": "command", "command": f"afplay /x.aiff && {eigen}"}]}]}})
        text = self.settings.read_text(encoding="utf-8")
        rc, ergebnis = self._json("austragen", "--anwenden")
        self.assertEqual(rc, 1)
        self.assertTrue(ergebnis["konflikte"])
        self.assertEqual(self.settings.read_text(encoding="utf-8"), text)
        # Mit Text danach gilt er trotzdem als eigener: eintragen legt keinen zweiten an
        e = claude_sprechen.eintrag_zerlegen("Stop", 0, 0, f"{eigen}; echo ok")
        self.assertTrue(e.eigen)
        self.assertFalse(e.einfach)

    def test_eigener_eintrag_ohne_schutz_bekommt_ihn(self):
        # Von Hand oder vor v0.21.0 eingetragen: eintragen setzt den Schutz davor, der Rest bleibt
        alt = f"SPRECHEN_LAUTER=6 {sys.executable} {SKRIPT} stop"
        self._schreiben({"hooks": {"Stop": [{"hooks": [
            {"type": "command", "async": True, "command": alt}]}]}})
        rc, plan = self._json("eintragen")
        self.assertEqual(rc, 0, plan)
        self.assertIn("geschützt", [s["aktion"] for s in plan["schritte"]])
        self.assertEqual(self._json("eintragen", "--anwenden", plan["pruefwert"])[0], 0)
        hook = json.loads(self.settings.read_text(encoding="utf-8"))["hooks"]["Stop"][0]["hooks"][0]
        self.assertTrue(hook["command"].startswith(f"[ -x {sys.executable} ] && [ -f {SKRIPT} ]"))
        self.assertTrue(hook["command"].endswith(alt))
        self.assertTrue(hook["async"])
        self.assertEqual(subprocess.run(["/bin/sh", "-n", "-c", hook["command"]]).returncode, 0)
        _, zweiter = self._json("eintragen")
        self.assertEqual([s["aktion"] for s in zweiter["schritte"] if s["ereignis"] == "Stop"],
                         ["vorhanden"])

    def test_falscher_unterbefehl_wird_berichtigt(self):
        # argparse übergeht „Stop“ still: Der Hook liefe bei jeder Antwort und spräche nie
        for alt, neu, aktion in (
                (f"SPRECHEN_LAUTER=6 {sys.executable} {SKRIPT} Stop",
                 f"SPRECHEN_LAUTER=6 {sys.executable} {SKRIPT} stop", "berichtigt"),
                (f"{sys.executable} {SKRIPT}", f"{sys.executable} {SKRIPT} stop", "berichtigt"),
                (f"{sys.executable} {SKRIPT} stop", f"{sys.executable} {SKRIPT} stop",
                 "geschützt")):
            with self.subTest(alt=alt):
                self._schreiben({"hooks": {"Stop": [{"hooks": [
                    {"type": "command", "async": True, "command": alt}]}]}})
                for erwartet in (aktion, "vorhanden"):
                    rc, ergebnis = self._json("eintragen", "--anwenden")
                    self.assertEqual(rc, 0, ergebnis)
                    self.assertEqual([s["aktion"] for s in ergebnis["schritte"]
                                      if s["ereignis"] == "Stop"], [erwartet])
                hooks = json.loads(self.settings.read_text(encoding="utf-8"))["hooks"]
                hook, = hooks["Stop"][0]["hooks"]
                self.assertTrue(hook["command"].endswith(f"exit 0; {neu}"), hook["command"])
                self.assertTrue(hook["async"])
                # StopFailure spricht wie Stop und übernimmt dessen Variablen
                self.assertEqual("SPRECHEN_LAUTER=6 " in hooks["StopFailure"][0]["hooks"][0][
                    "command"], "SPRECHEN_LAUTER=6 " in alt)

    def test_falscher_unterbefehl_neben_dem_richtigen(self):
        # Es bleibt der richtige mit seinem Präfix, gleich an welcher Stelle er steht
        falsch, richtig = (f"{v}{sys.executable} {SKRIPT} {u}"
                           for v, u in (("", "Stop"), ("SPRECHEN_LAUTER=6 ", "stop")))
        self._schreiben({"hooks": {"Stop": [{"hooks": [
            {"type": "command", "command": b} for b in (falsch, richtig)]}]}})
        self.assertEqual(self._json("eintragen", "--anwenden")[0], 0)
        hook, = json.loads(self.settings.read_text(encoding="utf-8"))["hooks"]["Stop"][0]["hooks"]
        self.assertTrue(hook["command"].endswith(richtig), hook["command"])

    def test_falscher_unterbefehl_in_fremdem_befehl_ist_ein_konflikt(self):
        for hook in ({"command": f"{sys.executable} {SKRIPT} Stop; echo ok"},
                     {"command": sys.executable, "args": [str(SKRIPT), "Stop"]}):
            with self.subTest(hook=hook):
                text = self._schreiben({"hooks": {"Stop": [{"hooks": [
                    {"type": "command", **hook}]}]}})
                rc, ergebnis = self._json("eintragen", "--anwenden")
                self.assertEqual((rc, len(ergebnis["konflikte"])), (1, 1), ergebnis)
                self.assertEqual(self.settings.read_text(encoding="utf-8"), text)

    def test_umstellen_berichtigt_den_unterbefehl(self):
        self._schreiben({"hooks": {"Stop": [{"hooks": [{"type": "command", "command":
            "python3 /alt/integrationen/claude-code/claude_sprechen.py Stop"}]}]}})
        self.assertEqual(self._json("eintragen", "--umstellen", "--anwenden")[0], 0)
        hook, = json.loads(self.settings.read_text(encoding="utf-8"))["hooks"]["Stop"][0]["hooks"]
        self.assertTrue(hook["command"].endswith(f"{SKRIPT} stop"), hook["command"])

    def test_schutz_nimmt_pfade_wie_geschrieben(self):
        # ~ und $HOME bleiben ungequotet, sonst prüfte der Schutz einen Pfad, den es nie gibt
        import claude_sprechen
        skript = "~/r/integrationen/claude-code/claude_sprechen.py"
        e = claude_sprechen.eintrag_zerlegen("Stop", 0, 0,
                                             f'"$HOME/r/.venv/bin/python" {skript} stop')
        neu = einrichtung().mit_schutz(e)
        self.assertTrue(neu.startswith(f'[ -x "$HOME/r/.venv/bin/python" ] && [ -f {skript} ]'))
        # Ein alter Schutz nur mit -x wird ersetzt, ein neuer bleibt
        alt = claude_sprechen.eintrag_zerlegen(
            "Stop", 0, 0, f"[ -x /p/python ] || exit 0; /p/python {skript} stop")
        self.assertEqual(einrichtung().mit_schutz(alt),
                         f"[ -x /p/python ] && [ -f {skript} ] || exit 0; /p/python {skript} stop")
        self.assertIsNone(einrichtung().mit_schutz(
            claude_sprechen.eintrag_zerlegen("Stop", 0, 0, einrichtung().mit_schutz(alt))))

    def test_schutz_findet_python_ohne_pfad_im_suchpfad(self):
        # [ -x python3 ] prüfte eine Datei im Ordner des Projekts: Der Hook endete still, und
        # die Sprachausgabe blieb stumm
        import claude_sprechen
        with tempfile.TemporaryDirectory() as t:
            ordner = Path(t).resolve()
            skript = ordner / "integrationen" / "claude-code" / "claude_sprechen.py"
            python = ordner / "bin" / "python3"
            for datei in (skript, python):
                datei.parent.mkdir(parents=True)
            skript.touch()
            python.write_text("#!/bin/sh\necho lief\n", encoding="utf-8")
            python.chmod(0o755)
            (ordner / "leer").mkdir()
            (ordner / "umgebung").write_text(f"PATH={python.parent}\n", encoding="utf-8")
            mit, ohne = str(python.parent), str(ordner / "leer")
            for befehl, suchpfad, erwartet in (
                    (f"python3 {skript} stop", mit, "lief\n"),
                    (f"python3 {skript} stop", ohne, ""),
                    (f"SPRECHEN_ENTFERNT=mac 'python3' {skript} stop", mit, "lief\n"),
                    # Der Schutz früherer Fassungen wird repariert
                    (f"[ -x python3 ] && [ -f {skript} ] || exit 0; python3 {skript} stop",
                     mit, "lief\n"),
                    # Den Suchpfad setzt erst der Befehl selbst, der Schutz sieht ihn nicht
                    (f"PATH={mit} python3 {skript} stop", ohne, "lief\n"),
                    (f"export PATH={mit}; python3 {skript} stop", ohne, "lief\n"),
                    (f". {ordner}/umgebung; python3 {skript} stop", ohne, "lief\n")):
                with self.subTest(befehl=befehl, suchpfad=suchpfad):
                    neu = einrichtung().mit_schutz(
                        claude_sprechen.eintrag_zerlegen("Stop", 0, 0, befehl))
                    lauf = subprocess.run(["/bin/sh", "-c", neu], capture_output=True, text=True,
                                          cwd=ohne, env={"PATH": suchpfad}, timeout=10)
                    self.assertEqual((lauf.returncode, lauf.stdout, lauf.stderr),
                                     (0, erwartet, ""), neu)
                    # Der nächste Lauf erkennt ihn und ändert nichts mehr
                    e = claude_sprechen.eintrag_zerlegen("Stop", 0, 0, neu)
                    self.assertEqual((e.skript, e.unterbefehl), (str(skript), "stop"))
                    self.assertIsNone(einrichtung().mit_schutz(e))

    def test_eintragen_zweimal_ergibt_einen_eintrag(self):
        # Erkennt der zweite Lauf den Schutz des ersten nicht, spräche jede Antwort doppelt
        for alt in (f"python3 {SKRIPT} stop", f"PATH=/x:$PATH python3 {SKRIPT} stop",
                    f"{SKRIPT} stop"):
            with self.subTest(alt=alt):
                self._schreiben({"hooks": {"Stop": [{"hooks": [
                    {"type": "command", "command": alt}]}]}})
                for aktion in ("geschützt", "vorhanden"):
                    rc, ergebnis = self._json("eintragen", "--anwenden")
                    self.assertEqual(rc, 0, ergebnis)
                    self.assertEqual([s["aktion"] for s in ergebnis["schritte"]
                                      if s["ereignis"] == "Stop"], [aktion])
                gruppen = json.loads(self.settings.read_text(encoding="utf-8"))["hooks"]["Stop"]
                befehle = [h["command"] for g in gruppen for h in g["hooks"]]
                self.assertEqual(len(befehle), 1)
                self.assertTrue(befehle[0].endswith(f"exit 0; {alt}"), befehle[0])

    def test_eintrag_von_windows_wird_erkannt(self):
        # So schreibt eintragen unter Windows: python.exe und Pfade mit /
        import claude_sprechen
        py = "D:/Programme/Python312/python.exe"
        skript = "D:/klone/stimmwerk/integrationen/claude-code/claude_sprechen.py"
        e = claude_sprechen.eintrag_zerlegen(
            "Stop", 0, 0, f"[ -x {py} ] && [ -f {skript} ] || exit 0; {py} {skript} stop")
        self.assertEqual((e.python, e.skript, e.unterbefehl, e.einfach), (py, skript, "stop", True))

    def test_exec_form_wird_erkannt(self):
        self._schreiben({"hooks": {"Stop": [{"hooks": [
            {"type": "command", "command": sys.executable, "args": [str(SKRIPT), "stop"]}]}]}})
        _, plan = self._json("eintragen")
        self.assertEqual([s["aktion"] for s in plan["schritte"] if s["ereignis"] == "Stop"],
                         ["vorhanden"])

    def test_fremdes_projekt_mit_gleichem_dateinamen_zaehlt_nicht(self):
        import claude_sprechen
        for befehl in ("python3 /anderes/projekt/claude_sprechen.py stop",
                       f"echo {SKRIPT} stop",
                       "python3 integrationen/claude-code/claude_sprechen.py stop"):
            e = claude_sprechen.eintrag_zerlegen("Stop", 0, 0, befehl)
            self.assertFalse(e is not None and e.eigen, befehl)
        self.assertIsNone(claude_sprechen.eintrag_zerlegen("Stop", 0, 0, f"echo {SKRIPT} stop"))

    def test_leeres_des_nutzers_bleibt(self):
        vorher = {"hooks": {"PreToolUse": [], "Stop": [{"matcher": "", "hooks": []}]}}
        self._schreiben(vorher)
        self.assertEqual(self._json("eintragen", "--anwenden")[0], 0)
        self.assertEqual(self._json("austragen", "--anwenden")[0], 0)
        self.assertEqual(json.loads(self.settings.read_text(encoding="utf-8")), vorher)
        self._schreiben({"hooks": {}})
        _, plan = self._json("austragen")
        self.assertFalse(plan["aenderung"])

    def test_pruefwert_deckt_die_optionen(self):
        _, plan = self._json("eintragen", "--immer-an")
        rc, ergebnis = self._json("eintragen", "--anwenden", plan["pruefwert"])
        self.assertEqual(rc, 1)
        self.assertIn("anders als beim Plan", ergebnis["fehler"])
        self.assertFalse(self.settings.exists())

    def test_einstellen_weist_jeden_zeilenumbruch_ab_und_folgt_dem_link(self):
        conf = self.tmp / "xdg" / "stimmwerk" / "sprechen.conf"
        conf.parent.mkdir(parents=True)
        echt = self.tmp / "dotfiles.conf"
        echt.write_text("SPRECHEN_TEMPO=1.1\n", encoding="utf-8")
        echt.chmod(0o600)
        conf.symlink_to(echt)
        for wert in ("a\rb", "a\x85b", "a b"):
            self.assertEqual(self._lauf("einstellen", f"SPRECHEN_GERAETE={wert}").returncode, 1)
        self.assertEqual(self._lauf("einstellen", "SPRECHEN_LAUTER=6").returncode, 0)
        self.assertTrue(conf.is_symlink())
        self.assertEqual(echt.read_text(encoding="utf-8"),
                         "SPRECHEN_TEMPO=1.1\nSPRECHEN_LAUTER=6\n")
        self.assertEqual(echt.stat().st_mode & 0o777, 0o600)
        self.assertEqual(sorted(p.name for p in conf.parent.iterdir()), ["sprechen.conf"])

    def test_aus_dem_dmg_wird_nicht_eingetragen(self):
        import claude_sprechen
        app = Path("/Volumes/Stimmwerk/Stimmwerk.app/Contents/Resources/stimmwerk")
        with mock.patch.object(claude_sprechen, "SKRIPT",
                               app / "integrationen" / "claude-code" / "claude_sprechen.py"), \
                mock.patch.object(claude_sprechen, "REPO", app), \
                mock.patch.object(claude_sprechen, "im_bundle", return_value=True), \
                mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.config),
                                             "HOME": str(self.tmp)}), \
                mock.patch("sys.stdout", new_callable=io.StringIO) as aus:
            rc = einrichtung().einrichten("eintragen", ["--anwenden", "--json"])
        self.assertEqual(rc, 1)
        self.assertIn("Programme", aus.getvalue())
        self.assertFalse(self.settings.exists())


class EinrichtungAlsModul(unittest.TestCase):
    """hook_einrichtung.py: Grenze zum Hook-Skript und Laden erst im Befehl."""

    HOOKS = ("main", "_befehl", "_einrichtung", "_hook_start", "_hook_prompt",
             "_hook_notification", "_hook_warten", "_hook_abbruch", "_hook_stop", "_aussprechen")

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="modul"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        (self.tmp / "sprechen.sh").write_text("exit 0\n", encoding="utf-8")

    def _lauf(self, *argumente: str, skript: Path = SKRIPT, python: tuple = (),
              eingabe: str = "") -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, "-B", *python, str(skript), *argumente], input=eingabe,
            capture_output=True, encoding="utf-8", timeout=60, cwd=self.tmp,
            env={"HOME": str(self.tmp), "PATH": "/usr/bin:/bin", "STIMMWERK_DIR": str(self.tmp),
                 "XDG_RUNTIME_DIR": str(self.tmp / "run"),
                 "XDG_CONFIG_HOME": str(self.tmp / "xdg"),
                 "CLAUDE_CONFIG_DIR": str(self.tmp / "claude")})

    @staticmethod
    def _lokale(tabelle: symtable.SymbolTable) -> set[str]:
        """Lokale Namen einer Funktion samt denen der Funktionen darin."""
        namen = {s.get_name() for s in tabelle.get_symbols() if s.is_local()}
        return namen.union(*map(EinrichtungAlsModul._lokale, tabelle.get_children()))

    def test_kein_lokaler_name_verdeckt_einen_der_datei(self):
        # Am 02.12.2026 verdeckte eine Variable hinweis in main() die Funktion hinweis; der
        # Notification-Hook brach mit UnboundLocalError ab, und kein Linter meldete es
        import claude_sprechen
        datei = symtable.symtable(SKRIPT.read_text(encoding="utf-8"), str(SKRIPT), "exec")
        funktionen = {k.get_name(): k for k in datei.get_children()}
        for name in self.HOOKS:
            with self.subTest(funktion=name):
                self.assertEqual(self._lokale(funktionen[name]) & set(vars(claude_sprechen)),
                                 set())
        falsch = symtable.symtable("def main():\n    hinweis = 1\n    return hinweis\n", "x", "exec")
        self.assertIn("hinweis",
                      self._lokale(falsch.get_children()[0]) & set(vars(claude_sprechen)))

    def test_zugriffe_auf_das_hook_skript(self):
        # Nur lesend und nur auf Namen, die es gibt: Ein Tippfehler fiele sonst erst in dem Zweig
        # auf, der ihn nutzt, und eine Zuweisung träfe die Hooks nicht
        import claude_sprechen
        baum = ast.parse(Path(einrichtung().__file__).read_text(encoding="utf-8"))
        zugriffe = [n for n in ast.walk(baum) if isinstance(n, ast.Attribute)
                    and isinstance(n.value, ast.Name) and n.value.id == "claude_sprechen"]
        self.assertGreater(len(zugriffe), 100)
        self.assertEqual([n.lineno for n in zugriffe if not isinstance(n.ctx, ast.Load)], [])
        self.assertEqual({n.attr for n in zugriffe} - set(vars(claude_sprechen)), set())

    def test_kein_hook_laedt_die_einrichtung(self):
        # Mit Gegenprobe: eintragen lädt sie, aber das Hook-Skript kein zweites Mal (__main__)
        def geladen(*argumente: str, eingabe: str = "") -> set[str]:
            lauf = self._lauf(*argumente, python=("-X", "importtime"), eingabe=eingabe)
            self.assertEqual(lauf.returncode, 0, lauf.stderr[-500:])
            namen = {z.rsplit("|", 1)[-1].strip() for z in lauf.stderr.splitlines()
                     if z.startswith("import time:")}
            self.assertIn("argparse", namen)
            return namen & {"hook_einrichtung", "claude_sprechen"}

        eingabe = json.dumps({"session_id": "abc", "prompt": "Weiter", "index": 0, "final": True,
                              "delta": "x", "last_assistant_message": "<!-- sprechen: Ja. -->"})
        for ereignis in ("stop", "prompt", "start", "notification", "frage", "freigabe",
                         "abbruch", "anzeige"):
            with self.subTest(ereignis=ereignis):
                self.assertEqual(geladen(ereignis, eingabe=eingabe), set())
        self.assertEqual(geladen("eintragen", "--json"), {"hook_einrichtung"})

    def test_aufruf_isoliert_und_ueber_einen_link(self):
        # Mit -I steht der Ordner des Skripts nicht im Suchpfad
        link = self.tmp / "link.py"
        link.symlink_to(SKRIPT)
        for name, skript, python in (("normal", SKRIPT, ()), ("isoliert", SKRIPT, ("-I",)),
                                     ("Link", link, ()), ("Link isoliert", link, ("-I",))):
            with self.subTest(fall=name):
                lauf = self._lauf("eintragen", "--json", skript=skript, python=python)
                self.assertEqual(lauf.returncode, 0, lauf.stderr)
                self.assertEqual([s["aktion"] for s in json.loads(lauf.stdout)["schritte"]],
                                 ["neu"] * 3)

    def test_ohne_modul_ein_satz_und_die_hooks_laufen(self):
        ordner = self.tmp / "klon" / "integrationen" / "claude-code"
        ordner.mkdir(parents=True)
        skript = Path(shutil.copy(SKRIPT, ordner))
        for befehl in (["eintragen"], ["austragen"], ["pruefen"],
                       ["einstellen", "SPRECHEN_TEMPO=1.1"]):
            with self.subTest(befehl=befehl):
                lauf = self._lauf(*befehl, "--json", skript=skript)
                self.assertEqual((lauf.returncode, lauf.stderr), (1, ""))
                self.assertIn("hook_einrichtung.py", json.loads(lauf.stdout)["fehler"])
                lauf = self._lauf(*befehl, skript=skript)
                self.assertEqual((lauf.returncode, lauf.stdout), (1, ""))
                self.assertIn("hook_einrichtung.py", lauf.stderr)
                self.assertNotIn("Traceback", lauf.stderr)
        lauf = self._lauf("prompt", skript=skript,
                          eingabe=json.dumps({"session_id": "abc", "prompt": "Psst"}))
        self.assertEqual(json.loads(lauf.stdout)["decision"], "block")


class Vorstart(unittest.TestCase):
    """Der Prompt-Hook startet im Gesprächsmodus den Dienst vor, wenn er hier läuft und aus
    ist."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="vorstart"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        (self.tmp / ".venv" / "bin").mkdir(parents=True)
        (self.tmp / ".venv" / "bin" / "python").write_text("#!/bin/sh\n", encoding="utf-8")
        (self.tmp / ".venv" / "bin" / "python").chmod(0o755)
        self.protokoll = self.tmp / "aufrufe"
        (self.tmp / "sprechen.sh").write_text(f'#!/bin/sh\necho "$*" >> {self.protokoll}\n',
                                              encoding="utf-8")

    def _vorstarten(self, warten: float = 5.0, **env: str) -> str:
        import claude_sprechen
        umgebung = {"STIMMWERK_DIR": str(self.tmp), "HOME": str(self.tmp),
                    "SPRECHDIENST_SOCKET": str(self.tmp / "kein.sock"), "SPRECHEN_VORSTART": "1",
                    **env}
        with mock.patch.dict(os.environ, umgebung):
            if "SPRECHEN_ENTFERNT" not in env:
                os.environ.pop("SPRECHEN_ENTFERNT", None)
            claude_sprechen.vorstarten()
        frist = time.monotonic() + warten
        while time.monotonic() < frist and not self.protokoll.exists():
            time.sleep(0.05)
        return self.protokoll.read_text(encoding="utf-8") if self.protokoll.exists() else ""

    def test_startet_den_dienst_ohne_zu_warten(self):
        self.assertEqual(self._vorstarten().strip(), "--vorstart")

    # Ohne Vorstart: eine Sekunde warten, ob doch ein Aufruf kommt; der echte kam im Test oben
    # nach weniger als 0,2 s
    def test_im_fernbetrieb_nicht(self):
        self.assertEqual(self._vorstarten(1.0, SPRECHEN_ENTFERNT="mac"), "")

    def test_abgeschaltet_nicht(self):
        self.assertEqual(self._vorstarten(1.0, SPRECHEN_VORSTART="0"), "")

    def test_stumm_nicht(self):
        stumm = self.tmp / ".cache" / "stimmwerk" / "stumm"
        stumm.parent.mkdir(parents=True)
        stumm.write_text("0\n", encoding="utf-8")
        self.assertEqual(self._vorstarten(1.0), "")


class Lautstaerke(unittest.TestCase):
    """lautstaerke [PROZENT] [--json]: schreibt die Datei neben player.lock nur auf diesem Gerät,
    100 löscht sie; der Regler der App liest das Ergebnis als JSON."""

    def setUp(self):
        import claude_sprechen
        self.c = claude_sprechen
        self.tmp = Path(tempfile.mkdtemp(prefix="lautstaerke"))
        self.datei = self.tmp / "stimmwerk" / "lautstaerke"
        patch = mock.patch.object(claude_sprechen, "player_sperre",
                                  return_value=self.tmp / "stimmwerk" / "player.lock")
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(shutil.rmtree, self.tmp)

    def _aufruf(self, *argumente: str) -> tuple[int, str]:
        aus = io.StringIO()
        with mock.patch("sys.stdout", aus), mock.patch("sys.stderr", io.StringIO()):
            try:
                rc = self.c.lautstaerke_befehl(list(argumente))
            except SystemExit as e:
                rc = e.code
        return rc, aus.getvalue()

    def test_setzen_lesen_und_100_loescht(self):
        self.assertEqual(self._aufruf("--json"), (0, '{"lautstaerke": 100}\n'))
        self.assertEqual(self._aufruf("40", "--json"), (0, '{"lautstaerke": 40}\n'))
        self.assertEqual(self.datei.read_text(encoding="utf-8"), "40\n")
        self.assertEqual(self._aufruf(), (0, "Lautstärke 40 %\n"))
        self.assertEqual(self._aufruf("0 %"), (0, "Lautstärke 0 %\n"))
        self.assertEqual(self._aufruf("100"), (0, "Lautstärke 100 %\n"))
        self.assertFalse(self.datei.exists())

    def test_falscher_wert_schreibt_nichts(self):
        self._aufruf("30")
        for wert in ("101", "-1", "laut", "", "4.5", "²"):
            with self.subTest(wert=wert):
                self.assertEqual(self._aufruf(wert, "--json"), (2, ""))
        self.assertEqual(self.datei.read_text(encoding="utf-8"), "30\n")

    def test_lesen_wie_der_halter(self):
        # Gleiche Regeln wie SPERRE_PY und der Dienst: kaputt heißt 100, über 100 heißt 100
        self.datei.parent.mkdir(parents=True)
        for inhalt, wert in (("55\nRest", 55), ("", 100), ("laut", 100), (" 7 \n", 7),
                             ("250", 100), ("-3", 100)):
            with self.subTest(inhalt=inhalt):
                self.datei.write_text(inhalt, encoding="utf-8")
                self.assertEqual(self.c.lautstaerke_lesen(), wert)

    def test_app_nennt_dieselbe_datei(self):
        import re
        kennung = (SKRIPT.parent.parent.parent / "app" / "Quellen" / "Stimmwerk"
                   / "Kennung.swift").read_text(encoding="utf-8")
        werte = dict(re.findall(r'static let (\w+) = "([^"]*)"', kennung))
        self.assertEqual(werte.get("lautstaerkeDatei"), self.c.LAUTSTAERKE)


class Vorrat(unittest.TestCase):
    """vorrat [an|aus|leeren|letzte-neu] [--json]: Schalter neben player.lock, Aufnahmen im
    Cache des Dienstes; Ort und Namen wie im Dienst und in der App."""

    def setUp(self):
        import claude_sprechen
        self.c = claude_sprechen
        self.tmp = Path(tempfile.mkdtemp(prefix="vorrat"))
        self.addCleanup(shutil.rmtree, self.tmp)
        self.ordner = self.tmp / "vorrat"
        self.ordner.mkdir()
        for name, wert in (("player_sperre", self.tmp / "stimmwerk" / "player.lock"),
                           ("vorrat_ordner", self.ordner)):
            patch = mock.patch.object(claude_sprechen, name, return_value=wert)
            patch.start()
            self.addCleanup(patch.stop)

    def _aufruf(self, *argumente: str) -> tuple[int, dict | str]:
        aus = io.StringIO()
        with mock.patch("sys.stdout", aus), mock.patch("sys.stderr", io.StringIO()):
            try:
                rc = self.c.vorrat_befehl(list(argumente))
            except SystemExit as e:
                rc = e.code
        text = aus.getvalue()
        return rc, json.loads(text) if "--json" in argumente and text else text

    def test_an_aus(self):
        self.assertEqual(self._aufruf("--json"),
                         (0, {"vorrat": True, "aufnahmen": 0, "geloescht": 0}))
        self.assertEqual(self._aufruf("aus", "--json")[1]["vorrat"], False)
        self.assertTrue((self.tmp / "stimmwerk" / "vorrat-aus").exists())
        self.assertEqual(self._aufruf("an", "--json")[1]["vorrat"], True)
        self.assertEqual(self._aufruf("weg")[0], 2)

    def test_leeren_und_letzte(self):
        namen = [f"{z * 32}.wav" for z in "abc"]
        for name in namen:
            (self.ordner / name).write_bytes(b"x")
        (self.ordner / "letzte").write_text(namen[1] + "\n", encoding="utf-8")
        self.assertEqual(self._aufruf("letzte-neu", "--json")[1],
                         {"vorrat": True, "aufnahmen": 2, "geloescht": 1})
        self.assertFalse((self.ordner / namen[1]).exists())
        # Ein Name, der kein Dateiname des Dienstes ist, löscht nichts
        (self.ordner / "letzte").write_text("../player.lock\n", encoding="utf-8")
        self.assertEqual(self._aufruf("letzte-neu", "--json")[1]["geloescht"], 0)
        self.assertEqual(self._aufruf("leeren", "--json")[1],
                         {"vorrat": True, "aufnahmen": 0, "geloescht": 2})
        self.assertTrue((self.ordner / "letzte").exists())

    def test_dienst_und_app_nennen_dasselbe(self):
        import re
        sys.path.insert(0, str(SKRIPT.parent.parent.parent / "werkzeuge"))
        try:
            import vorrat
        except ImportError as e:
            self.skipTest(f"werkzeuge/vorrat.py nicht ladbar: {e}")
        self.assertEqual(self.c.VORRAT_AUS, vorrat.VORRAT_AUS)
        self.assertEqual(self.c.VORRAT_LETZTE, vorrat.LETZTE)
        mock.patch.stopall()
        if importlib.util.find_spec("numpy") and importlib.util.find_spec("soundfile"):
            import sprechdienst
            self.assertEqual(self.c.vorrat_ordner(), sprechdienst.VORRAT_ORDNER)
            self.assertEqual(self.c.player_sperre().with_name(self.c.VORRAT_AUS),
                             sprechdienst.VORRAT_SCHALTER)
        kennung = (SKRIPT.parent.parent.parent / "app" / "Quellen" / "Stimmwerk"
                   / "Kennung.swift").read_text(encoding="utf-8")
        werte = dict(re.findall(r'static let (\w+) = "([^"]*)"', kennung))
        self.assertEqual(werte.get("vorratAusDatei"), self.c.VORRAT_AUS)


class AusredenSchalter(unittest.TestCase):
    """ausreden [an|aus] [--json]: „Antworten ausreden lassen“, ohne Datei an; der Name der Datei
    wie im Dienst und in der App, und der Hinweis in pruefen."""

    def setUp(self):
        import claude_sprechen
        self.c = claude_sprechen
        self.tmp = Path(tempfile.mkdtemp(prefix="ausreden"))
        self.addCleanup(shutil.rmtree, self.tmp)
        self.datei = self.tmp / "stimmwerk" / "ausreden-aus"
        patch = mock.patch.object(claude_sprechen, "player_sperre",
                                  return_value=self.tmp / "stimmwerk" / "player.lock")
        patch.start()
        self.addCleanup(patch.stop)

    def _aufruf(self, *argumente: str) -> tuple[int, str]:
        aus = io.StringIO()
        with mock.patch("sys.stdout", aus), mock.patch("sys.stderr", io.StringIO()):
            try:
                rc = self.c.ausreden_befehl(list(argumente))
            except SystemExit as e:
                rc = e.code
        return rc, aus.getvalue()

    def test_an_aus_und_lesen(self):
        self.assertEqual(self._aufruf("--json"), (0, '{"ausreden": true}\n'))
        self.assertEqual(self._aufruf("aus", "--json"), (0, '{"ausreden": false}\n'))
        self.assertTrue(self.datei.exists())
        self.assertEqual(self._aufruf(), (0, "Antworten ausreden lassen: aus\n"))
        self.assertEqual(self._aufruf("an"), (0, "Antworten ausreden lassen: an\n"))
        self.assertFalse(self.datei.exists())
        self.assertEqual(self._aufruf("an", "--json"), (0, '{"ausreden": true}\n'))  # zweimal an
        self.assertEqual(self._aufruf("weg"), (2, ""))

    def test_nicht_schreibbar_ist_ein_fehler(self):
        # Eine Datei, wo der Ordner sein müsste: scheitert auch als root
        (self.tmp / "stimmwerk").write_text("", encoding="utf-8")
        with self.assertLogs("claude_sprechen", "ERROR"):
            self.assertEqual(self._aufruf("aus", "--json"), (1, ""))

    def test_durch_main_mit_eigenem_home(self):
        # Fehlte der Zweig in main(), endete der Aufruf still mit 0
        umgebung = {"PATH": "/usr/bin:/bin", "HOME": str(self.tmp)}

        def lauf(*argumente: str):
            p = subprocess.run([sys.executable, "-B", str(SKRIPT), "ausreden", *argumente],
                               stdin=subprocess.DEVNULL, text=True, capture_output=True,
                               env=umgebung, timeout=30)
            return p.returncode, p.stdout

        self.assertEqual(lauf("aus", "--json"), (0, '{"ausreden": false}\n'))
        self.assertTrue((self.tmp / ".cache" / "stimmwerk" / "ausreden-aus").exists())
        self.assertEqual(lauf("an"), (0, "Antworten ausreden lassen: an\n"))
        self.assertFalse((self.tmp / ".cache" / "stimmwerk" / "ausreden-aus").exists())
        self.assertEqual(lauf("weg")[0], 2)

    def _zeile(self, status: dict | None, ziel: str = "", windows: bool = False,
               python: Path | None = Path("/kern/python3"), geraete: str = "") -> str | None:
        with mock.patch.object(self.c, "WINDOWS", windows), \
                mock.patch.object(self.c, "kern_python", return_value=python), \
                mock.patch.dict(os.environ, {"SPRECHEN_GERAETE": geraete}):
            return einrichtung()._ausreden_pruefen(ziel, status)

    def test_pruefen_bei_an(self):
        alt = {"ok": True, "zustand": "bereit"}
        self.assertIn("älter", self._zeile(alt))
        self.assertIsNone(self._zeile({**alt, "ausreden": True}))
        self.assertIsNone(self._zeile({"ok": True, "zustand": "aus"}))
        self.assertIsNone(self._zeile(None))
        self.assertIsNone(self._zeile(alt, windows=True))
        self.assertIsNone(self._zeile(None, ziel="macmini"))
        # Gerätewahl ohne dieses Gerät: Der Dienst rechnet hier, spielt aber nie selbst
        self.assertIsNone(self._zeile(alt, geraete="macbook buero"))
        self.assertIn("älter", self._zeile(alt, geraete="macbook hier"))

    def test_pruefen_bei_aus(self):
        self.datei.parent.mkdir()
        self.datei.touch()
        neu = {"ok": True, "zustand": "bereit", "ausreden": False}
        for status in (neu, {"ok": True, "zustand": "bereit"}, {"ok": True, "zustand": "aus"}):
            self.assertIn("unterbrechen laufende Antworten", self._zeile(status))
        self.assertIn("unterbrechen laufende Antworten", self._zeile(neu, geraete="macbook hier"))
        for lage in ({"ziel": "macmini"}, {"windows": True}, {"python": None},
                     {"geraete": "macbook buero"}):
            with self.subTest(lage):
                self.assertIn("wirkt hier aber nicht", self._zeile(neu, **lage))

    def test_dienst_und_app_nennen_dieselbe_datei(self):
        import re
        self.assertEqual(self.c.AUSREDEN_AUS, self.datei.name)
        kennung = (SKRIPT.parent.parent.parent / "app" / "Quellen" / "Stimmwerk"
                   / "Kennung.swift").read_text(encoding="utf-8")
        werte = dict(re.findall(r'static let (\w+) = "([^"]*)"', kennung))
        self.assertEqual(werte.get("ausredenAusDatei"), self.c.AUSREDEN_AUS)
        if importlib.util.find_spec("numpy") and importlib.util.find_spec("soundfile"):
            sys.path.insert(0, str(SKRIPT.parent.parent.parent / "werkzeuge"))
            import sprechdienst
            self.assertEqual(sprechdienst.AUSREDEN_AUS, self.c.AUSREDEN_AUS)
            mock.patch.stopall()
            self.assertEqual(sprechdienst.LETZTE_PCM.parent, self.c.player_sperre().parent)


class HalterMitKopfhoerer(unittest.TestCase):
    """Der Halter der Sperre (SPERRE_PY) mit NUR_KOPFHOERER. Ersetzt sind die Abfrage von Core
    Audio (kopfhoerer.py, hier zwei Dateien) und ffmpeg: ein Programm gleichen Namens, das wie das
    echte SIGTERM übergeht, wenn sein Gerät fort ist."""

    PRUEFER = ("import os, sys, time\n"
               "if sys.argv[1] == '--wache':\n"
               "    while os.path.exists({da!r}):\n"
               "        os.write(1, b'.'); time.sleep(0.05)\n"
               "    sys.exit(1)\n"
               "if {haengt}: time.sleep(30)\n"
               "sys.stdout.write(open({geraet!r}).read())\n")

    def setUp(self):
        import claude_sprechen
        self.c = claude_sprechen
        self.tmp = Path(tempfile.mkdtemp(prefix="hoerer"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.ordner = self.tmp / "ordner"
        self.ordner.mkdir()
        self.schalter = self.ordner / claude_sprechen.NUR_KOPFHOERER
        self.schalter.touch()
        self.geraet, self.da = self.tmp / "geraet.json", self.tmp / "da"
        self.da.touch()
        self._geraet(True)
        self.gespielt, self.aufruf = self.tmp / "gespielt", self.tmp / "aufruf"
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self._programm("ffmpeg", f'cat > "{self.gespielt}"')

    def _programm(self, name: str, inhalt: str) -> None:
        (self.bin / name).write_text(f'#!/bin/sh\necho "$*" > "{self.aufruf}"\n{inhalt}\n',
                                     encoding="utf-8")
        (self.bin / name).chmod(0o755)

    def _geraet(self, hoerer) -> None:
        self.geraet.write_text(json.dumps({"name": "AirPods", "uid": "u-1", "index": 5,
                                           "hoerer": hoerer}), encoding="utf-8")

    def _halter(self, ton: bytes = b"PCM!", haengt: bool = False) -> subprocess.Popen:
        pruefer = self.PRUEFER.format(da=str(self.da), geraet=str(self.geraet), haengt=haengt)
        code = self.c.SPERRE_PY
        for alt, neu in ((ascii(self.c.KOPFHOERER_PY), repr(pruefer)),
                         ("sys.platform == 'darwin'", "True"), (self.c.APP_PYTHON, "/gibt/es/nicht"),
                         (f"timeout={self.c.KOPFHOERER_FRIST}", "timeout=1")):
            self.assertIn(alt, code)
            code = code.replace(alt, neu)
        halter = subprocess.Popen(
            [sys.executable, "-c", code, str(self.ordner / "player.lock"), "sh", "-c",
             f'cat > /dev/null; touch "{self.tmp}/ungebunden"'], stdin=subprocess.PIPE,
            env={**os.environ, "PATH": f"{self.bin}:/usr/bin:/bin"})

        def ende():
            halter.kill()
            halter.wait()
            halter.stdin.close()
        self.addCleanup(ende)
        halter.stdin.write(ton)
        halter.stdin.flush()
        return halter

    def _rc(self, halter: subprocess.Popen) -> int:
        halter.stdin.close()
        return halter.wait(timeout=15)

    def test_spielt_an_das_gepruefte_geraet_gebunden(self):
        self.assertEqual(self._rc(self._halter()), 0)
        self.assertEqual(self.gespielt.read_bytes(), b"PCM!")
        self.assertIn("-audio_device_index 5 ", self.aufruf.read_text(encoding="utf-8"))
        self.assertFalse((self.tmp / "ungebunden").exists())

    def test_ohne_schalter_der_gewohnte_player(self):
        self.schalter.unlink()
        self._geraet(False)
        self.assertEqual(self._rc(self._halter()), 0)
        self.assertTrue((self.tmp / "ungebunden").exists())

    def _still(self, **mehr) -> None:
        self.assertEqual(self._rc(self._halter(**mehr)), self.c.KOPFHOERER_RC)
        self.assertFalse(self.aufruf.exists() or (self.tmp / "ungebunden").exists())
        self.assertFalse((self.ordner / "letzte.pcm").exists())

    def test_im_zweifel_still(self):
        self._geraet(False)
        self._still()
        for inhalt in ("", "[]", "{}", '{"hoerer": "ja", "uid": "u", "index": 1, "name": "x"}'):
            with self.subTest(inhalt=inhalt):
                self.geraet.write_text(inhalt, encoding="utf-8")
                self._still()
        self._geraet(True)
        self._still(haengt=True)
        # Verschwand das Gerät zwischen der Prüfung und dem Start
        self.da.unlink()
        self._still()

    def test_ohne_gebundenen_player_still(self):
        # ffplay oder paplay lassen sich nicht an ein Gerät binden
        (self.bin / "ffmpeg").unlink()
        self._programm("ffplay", "cat > /dev/null")
        self._still()

    def test_geprueft_wird_noch_einmal_nach_dem_warten(self):
        # Ein anderer hält die Sperre minutenlang, inzwischen liegen die AirPods im Etui
        import fcntl
        with open(self.ordner / "player.lock", "a") as sperre:
            fcntl.flock(sperre, fcntl.LOCK_EX)
            halter = self._halter()
            time.sleep(0.6)
            self.assertIsNone(halter.poll())
            self._geraet(False)
        self.assertEqual(self._rc(halter), self.c.KOPFHOERER_RC)
        self.assertFalse(self.aufruf.exists())

    def test_ohne_kopfhoerer_wartet_er_nicht_auf_die_sperre(self):
        import fcntl
        self._geraet(False)
        with open(self.ordner / "player.lock", "a") as sperre:
            fcntl.flock(sperre, fcntl.LOCK_EX)
            self._still()

    def _spielt_und_haengt(self) -> subprocess.Popen:
        self._programm("ffmpeg", "trap '' TERM\nwhile :; do sleep 0.1; done")
        halter = self._halter()
        frist = time.monotonic() + 10
        while not self.aufruf.exists() and time.monotonic() < frist:
            time.sleep(0.02)
        self.assertTrue(self.aufruf.exists())
        return halter

    def test_geraet_verschwindet_mitten_im_satz(self):
        halter = self._spielt_und_haengt()
        self.da.unlink()
        self.assertEqual(self._rc(halter), self.c.KOPFHOERER_RC)

    def test_stopp_beendet_auch_einen_haengenden_player(self):
        # Ohne das hielte der Halter die Sperre weiter, und auf dem Gerät klänge nichts mehr
        halter = self._spielt_und_haengt()
        halter.terminate()
        self.assertEqual(halter.wait(timeout=8), 143)


class NurKopfhoerer(unittest.TestCase):
    """kopfhoerer [an|aus|geraet-an|geraet-aus] [--json] und wer den Schalter sonst beachtet. Das
    Ausgabegerät ersetzt der Test, die echte Abfrage prüft tests.test_kopfhoerer."""

    def setUp(self):
        import claude_sprechen
        self.c = claude_sprechen
        self.tmp = Path(tempfile.mkdtemp(prefix="kopfhoerer"))
        self.addCleanup(shutil.rmtree, self.tmp)
        self.ordner = self.tmp / "stimmwerk"
        self.geraet = {"name": "Kiste", "uid": "00-00-00-00-00-01:output", "hoerer": False}
        for ziel, name, wert in ((claude_sprechen, "player_sperre", lambda: self.ordner
                                  / "player.lock"),
                                 (claude_sprechen, "kopfhoerer_lesen", self._lesen),
                                 (claude_sprechen.sys, "platform", "darwin")):
            patch = mock.patch.object(ziel, name, wert)
            patch.start()
            self.addCleanup(patch.stop)

    def _lesen(self):
        if self.geraet is None:
            return None
        return {**self.geraet, "hoerer": self.geraet["hoerer"]
                or self.c._hoerer_bestaetigt(self.geraet["uid"])}

    def _aufruf(self, *argumente: str) -> tuple[int, dict]:
        aus = io.StringIO()
        with mock.patch("sys.stdout", aus), mock.patch("sys.stderr", io.StringIO()):
            try:
                rc = self.c.kopfhoerer_befehl([*argumente, "--json"])
            except SystemExit as e:
                rc = e.code
        return rc, json.loads(aus.getvalue() or "{}")

    def test_an_aus_und_lesen(self):
        aus = {"kopfhoerer": False, "geraet": "Kiste", "da": False, "bestaetigt": False}
        self.assertEqual(self._aufruf(), (0, aus))
        self.assertEqual(self._aufruf("an"), (0, {**aus, "kopfhoerer": True}))
        self.assertTrue((self.ordner / "nur-kopfhoerer").exists())
        self.geraet = None
        self.assertEqual(self._aufruf("aus"), (0, {**aus, "geraet": "", "da": None}))
        self.assertFalse((self.ordner / "nur-kopfhoerer").exists())
        self.assertEqual(self._aufruf("laut"), (2, {}))

    def test_geraet_bestaetigen_und_vergessen(self):
        datei = self.ordner / self.c.KOPFHOERER_GERAETE
        self.ordner.mkdir()
        self.c._ersetzen(datei, b"andere\n")
        for _ in range(2):  # doppelt bestätigt steht es nur einmal da
            rc, stand = self._aufruf("geraet-an")
            self.assertEqual((rc, stand["da"], stand["bestaetigt"]), (0, True, True))
        self.assertEqual(datei.read_text(encoding="utf-8"),
                         "andere\n00-00-00-00-00-01:output\n")
        self.assertEqual(datei.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self._aufruf("geraet-aus")[1]["da"], False)
        self.assertEqual(datei.read_text(encoding="utf-8"), "andere\n")
        self.geraet = None
        with self.assertLogs("claude_sprechen", "ERROR"):
            self.assertEqual(self._aufruf("geraet-an"), (1, {}))

    def test_nur_unter_macos(self):
        with mock.patch.object(self.c.sys, "platform", "linux"), \
                self.assertLogs("claude_sprechen", "ERROR"):
            self.assertEqual(self._aufruf("an")[0], 1)
        self.assertFalse((self.ordner / "nur-kopfhoerer").exists())

    def test_dieselben_namen_wie_kopfhoerer_py(self):
        sys.path.insert(0, str(SKRIPT.parents[2] / "werkzeuge"))
        import kopfhoerer
        self.assertEqual(self.c.KOPFHOERER_GERAETE, kopfhoerer.GERAETE)
        self.assertIn("def ist_hoerer", self.c.KOPFHOERER_PY)

    def test_nochmal_verlauf_und_nachhoeren_sagen_warum(self):
        self.assertIsNone(self.c.kopfhoerer_fehlt())
        self._aufruf("an")
        (self.ordner / "letzte.pcm").write_bytes(b"PCM")
        eintrag = {"text": "Hallo.", "stimme": "kollege"}
        with mock.patch.object(self.c, "dienst_pausiert", return_value=False), \
                mock.patch.object(self.c, "player_befehl", return_value=["cat"]), \
                mock.patch.dict(os.environ), \
                mock.patch.object(self.c.subprocess, "Popen", side_effect=AssertionError), \
                mock.patch.object(self.c, "vertonen", side_effect=AssertionError), \
                self.assertLogs("claude_sprechen", "ERROR") as protokoll:
            self.assertEqual((self.c.nochmal(), self.c.verlauf_spielen(eintrag)), (1, 1))
            rc, satz = self.c.nachhoeren_starten()
        self.assertEqual(sum("Kiste" in z for z in protokoll.output), 2)
        self.assertEqual((rc, "Kiste" in satz), (1, True))
        self.geraet["hoerer"] = True
        self.assertIsNone(self.c.kopfhoerer_fehlt())

    def test_pruefen(self):
        neu = {"zustand": "bereit", "kopfhoerer": {}}
        modul = mock.Mock()
        modul.soundsource_laeuft.return_value = False
        with mock.patch.object(self.c, "daempfen_modul", return_value=modul):
            text, problem, hinweis = einrichtung()._kopfhoerer_pruefen(neu)
            self.assertIn("geraet-an", text)
            self.assertEqual((problem, hinweis), (False, True))
            self.assertIn("älter", einrichtung()._kopfhoerer_pruefen({"zustand": "bereit"})[0])
            self.geraet["hoerer"] = True
            self.assertEqual(einrichtung()._kopfhoerer_pruefen(neu), ("an, Kiste", False, False))
            self.assertEqual(einrichtung()._kopfhoerer_pruefen({"zustand": "aus"})[1:],
                             (False, False))
            modul.soundsource_laeuft.return_value = True
            self.assertIn("SoundSource", einrichtung()._kopfhoerer_pruefen(neu)[0])
            self.geraet = None
            self.assertEqual(einrichtung()._kopfhoerer_pruefen(neu)[1:], (False, True))
        with mock.patch.object(self.c, "KOPFHOERER_PY", ""):
            self.assertTrue(einrichtung()._kopfhoerer_pruefen(neu)[1])


class Mikrofon(unittest.TestCase):
    """mikrofon [an|aus] [--json]: der Schalter der Pause bei belegtem Mikrofon neben
    player.lock, die Ausnahmeliste nur aus der Einstellungsdatei und die Zeile in pruefen."""

    def setUp(self):
        import claude_sprechen
        self.c = claude_sprechen
        self.tmp = Path(tempfile.mkdtemp(prefix="mikrofon"))
        self.addCleanup(shutil.rmtree, self.tmp)
        self.datei = self.tmp / "stimmwerk" / "mikrofon"
        for name, wert in (("player_sperre", self.tmp / "stimmwerk" / "player.lock"),
                           ("konfig_pfad", self.tmp / "sprechen.conf")):
            patch = mock.patch.object(claude_sprechen, name, return_value=wert)
            patch.start()
            self.addCleanup(patch.stop)

    def _aufruf(self, *argumente: str) -> tuple[int, str]:
        aus = io.StringIO()
        with mock.patch("sys.stdout", aus), mock.patch("sys.stderr", io.StringIO()):
            try:
                rc = self.c.mikrofon_befehl(list(argumente))
            except SystemExit as e:
                rc = e.code
        return rc, aus.getvalue()

    def test_an_aus_und_lesen(self):
        with mock.patch.object(self.c, "mikrofon_moeglich", return_value=True):
            self.assertEqual(self._aufruf("--json"), (0, '{"mikrofon": false}\n'))
            self.assertEqual(self._aufruf("an", "--json"), (0, '{"mikrofon": true}\n'))
            self.assertTrue(self.datei.exists())
            self.assertEqual(self._aufruf(), (0, "Pause bei belegtem Mikrofon an\n"))
            self.assertEqual(self._aufruf("aus"), (0, "Pause bei belegtem Mikrofon aus\n"))
        self.assertFalse(self.datei.exists())

    def test_an_lehnt_ab_wo_die_abfrage_nicht_geht(self):
        with mock.patch.object(self.c.sys, "platform", "linux"), \
                self.assertLogs("claude_sprechen", "ERROR"):
            self.assertEqual(self._aufruf("an", "--json"), (1, ""))
        self.assertFalse(self.datei.exists())
        self.assertEqual(self._aufruf("laut"), (2, ""))

    def test_moeglich_nur_unter_macos(self):
        # Unter macOS fragt das mikrofon.py wirklich (macOS ab 14.2), sonst False; kein Skip
        self.assertEqual(self.c.mikrofon_moeglich(), sys.platform == "darwin")

    def test_ausnahmen_gelten_nur_aus_der_datei(self):
        settings = {"env": {self.c.MIKROFON_IGNORIEREN: "zoom.us"}}
        with mock.patch.object(self.c, "settings_lesen", return_value=(settings, b"")), \
                mock.patch("sys.stdout", io.StringIO()) as aus:
            rc = einrichtung().einstellen([f"{self.c.MIKROFON_IGNORIEREN}=com.apple.VoiceMemos rec",
                                    "--json"])
        self.assertEqual(rc, 0)
        ergebnis = json.loads(aus.getvalue())
        self.assertEqual((ergebnis["ueberstimmt"], ergebnis["gilt"]),
                         ([], "com.apple.VoiceMemos rec"))

    def _zeile(self, ziel: str = "", status: dict | None = None, lauf=None):
        with mock.patch.object(self.c.sys, "platform", "darwin"), \
                mock.patch.object(self.c, "kern_python", return_value=Path("/kern/python3")), \
                mock.patch.object(self.c, "_lauf", side_effect=lauf or AssertionError):
            return einrichtung()._mikrofon_pruefen(ziel, status)

    def test_pruefen_mit_laufendem_dienst(self):
        bereit = {"ok": True, "zustand": "bereit"}
        frei = {"an": True, "abfrage": "ok", "belegt": [], "seit_s": None}
        self.assertEqual(self._zeile(status={**bereit, "mikrofon": frei}),
                         ("Pause an, Mikrofon frei", False, False))
        text, problem, hinweis = self._zeile(status={**bereit, "mikrofon": {
            **frei, "belegt": ["zoom.us"], "seit_s": 42}})
        self.assertIn("angehalten seit 42 s: belegt von zoom.us", text)
        self.assertIn(self.c.MIKROFON_IGNORIEREN, text)
        self.assertEqual((problem, hinweis), (False, True))
        self.assertEqual(self._zeile(status={**bereit, "mikrofon": {**frei, "abfrage": "fehlt"}})
                         [1:], (True, False))
        self.assertIn("kennt sie noch nicht", self._zeile(status=bereit)[0])

    def test_pruefen_ohne_dienst_fragt_mikrofon_py(self):
        aufrufe = []

        def lauf(befehl, frist):
            aufrufe.append(befehl)
            return 0, json.dumps({"verfuegbar": True, "belegt": [
                {"pid": 1, "bundle": "us.zoom.xos", "name": "zoom.us", "anzeige": "zoom.us"}]}), ""

        text, _, hinweis = self._zeile(status={"ok": True, "zustand": "aus"}, lauf=lauf)
        self.assertEqual((aufrufe[0][:3], aufrufe[0][-1]),
                         (["/kern/python3", "-I", "-B"], "--ignorieren="))
        self.assertIn("belegt von zoom.us (us.zoom.xos)", text)
        self.assertTrue(hinweis)

    def test_app_nennt_dieselbe_datei(self):
        import re
        kennung = (SKRIPT.parent.parent.parent / "app" / "Quellen" / "Stimmwerk"
                   / "Kennung.swift").read_text(encoding="utf-8")
        werte = dict(re.findall(r'static let (\w+) = "([^"]*)"', kennung))
        self.assertEqual(werte.get("mikrofonDatei"), self.c.MIKROFON)

    def test_pruefen_wo_es_nicht_wirkt(self):
        self.assertIn("wirkt hier aber nicht", self._zeile(ziel="macmini")[0])
        with mock.patch.object(self.c.sys, "platform", "linux"):
            self.assertIn("nur unter macOS", einrichtung()._mikrofon_pruefen("", None)[0])


class Shortcuts:
    """Steht für `shortcuts` samt SoundSource: list und run von „lesen“ und „setzen“ der
    Kurzbefehle aus daempfen.py. Kein Test startet ein echtes `shortcuts`."""

    def __init__(self, modul, quellen=None, da=True):
        self.modul = modul
        self.quellen = dict(quellen or {})
        self.da = da

    def __call__(self, argv, eingabe, frist):
        if argv[:2] == ["shortcuts", "list"]:
            return 0, (f"{self.modul.KURZBEFEHL_LESEN} (L)\n{self.modul.KURZBEFEHL_SETZEN} (S)\n"
                       if self.da else "")
        if argv[:2] == ["shortcuts", "run"] and argv[2] == "L":
            ziel = Path(argv[argv.index("-o") + 1])
            ziel.write_text(self.modul.KOPFZEILE + "\n" + "".join(
                f"{n}\t{v}\n" for n, v in self.quellen.items()), encoding="utf-8")
            return 0, ""
        if argv[:2] == ["shortcuts", "run"] and argv[2] == "S":
            for name, wert in json.loads(eingabe).items():
                name = name.replace(self.modul.PUNKT, ".")
                if name in self.quellen:
                    self.quellen[name] = wert
            return 1, ""
        raise AssertionError(f"unerwarteter Aufruf {argv}")


class Daempfen(unittest.TestCase):
    """daempfen [an|aus|wache|kurzbefehle] und daempfung [PROZENT]: Schalter und Stärke neben
    player.lock, Zurückstellen über SoundSource, die Zeilen in pruefen und die Namen, die App
    und daempfen.py ebenso nennen."""

    def setUp(self):
        import claude_sprechen
        self.c = claude_sprechen
        self.tmp = Path(tempfile.mkdtemp(prefix="daempfen"))
        self.addCleanup(shutil.rmtree, self.tmp)
        self.ordner = self.tmp / "stimmwerk"
        patch = mock.patch.object(claude_sprechen, "player_sperre",
                                  return_value=self.ordner / "player.lock")
        patch.start()
        self.addCleanup(patch.stop)

    def _aufruf(self, befehl, *argumente: str) -> tuple[int, str]:
        aus = io.StringIO()
        with mock.patch("sys.stdout", aus), mock.patch("sys.stderr", io.StringIO()):
            try:
                rc = befehl(list(argumente))
            except SystemExit as e:
                rc = e.code
        return rc, aus.getvalue()

    def test_an_aus_und_lesen(self):
        befehl = self.c.daempfen_befehl
        with mock.patch.object(self.c.sys, "platform", "darwin"):
            self.assertEqual(self._aufruf(befehl, "--json"), (0, '{"daempfen": false}\n'))
            self.assertEqual(self._aufruf(befehl, "an", "--json"), (0, '{"daempfen": true}\n'))
            self.assertTrue((self.ordner / "daempfen").exists())
            self.assertEqual(self._aufruf(befehl), (0, "Andere Töne dämpfen an\n"))
            self.assertEqual(self._aufruf(befehl, "aus"), (0, "Andere Töne dämpfen aus\n"))
        self.assertFalse((self.ordner / "daempfen").exists())
        self.assertEqual(self._aufruf(befehl, "laut"), (2, ""))

    def test_nur_unter_macos(self):
        with mock.patch.object(self.c.sys, "platform", "linux"), \
                self.assertLogs("claude_sprechen", "ERROR"):
            self.assertEqual(self._aufruf(self.c.daempfen_befehl, "an"), (1, ""))
            self.assertEqual(self._aufruf(self.c.daempfen_befehl, "wache"), (1, ""))
        self.assertFalse((self.ordner / "daempfen").exists())
        # aus räumt überall auf
        self.assertEqual(self._aufruf(self.c.daempfen_befehl, "aus", "--json"),
                         (0, '{"daempfen": false}\n'))

    def test_staerke_setzen_und_lesen(self):
        befehl = self.c.daempfung_befehl
        self.assertEqual(self._aufruf(befehl, "--json"), (0, '{"daempfung": 50}\n'))
        self.assertEqual(self._aufruf(befehl, "30%", "--json"), (0, '{"daempfung": 30}\n'))
        self.assertEqual((self.ordner / "daempfung").read_text(), "30\n")
        self.assertEqual(self._aufruf(befehl, "0"), (0, "Andere Töne beim Sprechen mit 0 %\n"))
        for falsch in ("101", "-1", "viel"):
            self.assertEqual(self._aufruf(befehl, falsch)[0], 2)
        (self.ordner / "daempfung").write_text("kaputt\n")
        self.assertEqual(self.c.daempfung_lesen(), self.c.DAEMPFUNG_VORGABE)

    def test_gleiche_lesart_wie_daempfen_py(self):
        modul = self.c.daempfen_modul()
        self.ordner.mkdir(parents=True)
        for inhalt in ("", "75\n", "300\n", "x\n", " 12 \n"):
            (self.ordner / "daempfung").write_text(inhalt)
            self.assertEqual(self.c.daempfung_lesen(), modul.staerke_lesen(self.ordner), inhalt)
        self.assertEqual((self.c.DAEMPFEN, self.c.DAEMPFUNG, self.c.DAEMPFUNG_VORGABE),
                         (modul.SCHALTER, modul.DAEMPFUNG, modul.STAERKE_VORGABE))

    def test_pruefen(self):
        with mock.patch.object(self.c.sys, "platform", "linux"):
            self.assertIn("nur unter macOS", einrichtung()._daempfen_pruefen())
        modul = self.c.daempfen_modul()
        echt = modul.Kurzbefehle
        # live: Schalter für Live-Aktivitäten von Kurzbefehlen, False aus, True an, None fehlt
        for wache, soundsource, da, an, live, erwartet in (
                (False, False, False, True, False, "keine Wache läuft"),
                (True, False, False, True, False, "mit 50 %; die Mac-App dämpft"),
                (True, True, False, True, False, "die Kurzbefehle dafür fehlen"),
                (True, True, True, True, False, "die Mac-App dämpft über SoundSource"),
                (True, True, True, False, False, "SoundSource ruht in dieser Fassung"),
                (True, True, True, True, True, "solange Live-Aktivitäten für Kurzbefehle an "
                 "sind, weil dann jeder Aufruf eines Kurzbefehls Speicher in einem Systemprozess "
                 "belegt, den macOS nicht freigibt. Abhilfe: in den Systemeinstellungen unter "
                 "Menüleiste > Live-Aktivitäten den Schalter für Kurzbefehle ausschalten"),
                (True, True, True, True, None, "weil es auf diesem Mac keinen Schalter für "
                 "Live-Aktivitäten von Kurzbefehlen gibt"),
                (True, False, False, False, True, "mit 50 %; die Mac-App dämpft")):
            attrappe = Shortcuts(modul, da=da)
            with mock.patch.object(self.c.sys, "platform", "darwin"), \
                    mock.patch.object(self.c, "daempfen_modul", return_value=modul), \
                    mock.patch.object(modul, "sperre_pruefen", return_value=(wache, "")), \
                    mock.patch.object(modul, "soundsource_laeuft", return_value=soundsource), \
                    mock.patch.object(modul, "SOUNDSOURCE_DAEMPFT", an), \
                    mock.patch.object(modul, "live_aktivitaeten", return_value=live), \
                    mock.patch.object(modul, "Kurzbefehle", lambda a=attrappe: echt(a)):
                self.assertIn(erwartet, einrichtung()._daempfen_pruefen())

    def mit_sicherung(self, modul):
        self.ordner.mkdir(parents=True, exist_ok=True)
        modul.sicherung_schreiben(self.ordner, {"seit": 1_000_000, "gedaempft": {
            "Safari": {"normal": 100, "ziel": 25}}})

    def test_aus_stellt_zurueck_wenn_keine_wache_laeuft(self):
        modul = self.c.daempfen_modul()
        echt = modul.Kurzbefehle
        for wache, soundsource, erwartet in ((True, True, 25), (False, False, 25),
                                             (False, True, 100)):
            self.mit_sicherung(modul)
            attrappe = Shortcuts(modul, {"Safari": 25})
            with mock.patch.object(self.c.sys, "platform", "darwin"), \
                    mock.patch.object(self.c, "daempfen_modul", return_value=modul), \
                    mock.patch.object(modul, "sperre_pruefen", return_value=(wache, "")), \
                    mock.patch.object(modul, "soundsource_laeuft", return_value=soundsource), \
                    mock.patch.object(modul, "Kurzbefehle", lambda a=attrappe: echt(a)):
                self.assertEqual(self._aufruf(self.c.daempfen_befehl, "aus", "--json"),
                                 (0, '{"daempfen": false}\n'))
            self.assertEqual(attrappe.quellen["Safari"], erwartet, (wache, soundsource))
        self.assertFalse((self.ordner / modul.SICHERUNG).exists())

    def test_kurzbefehle(self):
        modul = self.c.daempfen_modul()
        # Solange das Dämpfen über SoundSource ruht, richtet der Befehl nichts ein
        with mock.patch.object(self.c.sys, "platform", "darwin"), \
                mock.patch.object(self.c, "daempfen_modul", return_value=modul), \
                mock.patch.object(modul, "SOUNDSOURCE_DAEMPFT", False), \
                mock.patch.object(modul, "einrichten", side_effect=AssertionError):
            rc, aus = self._aufruf(self.c.daempfen_befehl, "kurzbefehle", "--json")
        self.assertEqual(rc, 1)
        self.assertIn("ruht in dieser Fassung", json.loads(aus)["meldung"])
        # Live-Aktivitäten für Kurzbefehle an (ab Werk): ebenso nichts, mit dem Weg zum Schalter
        with mock.patch.object(self.c.sys, "platform", "darwin"), \
                mock.patch.object(self.c, "daempfen_modul", return_value=modul), \
                mock.patch.object(modul, "live_aktivitaeten", return_value=True), \
                mock.patch.object(modul, "einrichten", side_effect=AssertionError):
            rc, aus = self._aufruf(self.c.daempfen_befehl, "kurzbefehle", "--json")
        self.assertEqual(rc, 1)
        self.assertIn("Menüleiste > Live-Aktivitäten", json.loads(aus)["meldung"])
        modul.live_aktivitaeten = lambda: False
        with mock.patch.object(self.c.sys, "platform", "darwin"), \
                mock.patch.object(self.c, "daempfen_modul", return_value=modul), \
                mock.patch.object(modul, "soundsource_laeuft", return_value=False):
            rc, aus = self._aufruf(self.c.daempfen_befehl, "kurzbefehle", "--json")
        self.assertEqual(rc, 1)
        self.assertIn("SoundSource läuft nicht", json.loads(aus)["meldung"])
        aufrufe = []

        def einrichten(kb, ordner, melden):
            aufrufe.append(ordner)
            return True, "eingerichtet"

        with mock.patch.object(self.c.sys, "platform", "darwin"), \
                mock.patch.object(self.c, "daempfen_modul", return_value=modul), \
                mock.patch.object(modul, "soundsource_laeuft", return_value=True), \
                mock.patch.object(modul, "einrichten", einrichten), \
                mock.patch.dict(os.environ, {"SPRECHDIENST_SOCKET": str(self.tmp / "d.sock")}):
            self.assertEqual(self._aufruf(self.c.daempfen_befehl, "kurzbefehle", "--json"),
                             (0, '{"kurzbefehle": true, "meldung": "eingerichtet"}\n'))
        self.assertEqual(aufrufe, [self.tmp / "kurzbefehle"])
        with mock.patch.object(self.c.sys, "platform", "linux"), \
                self.assertLogs("claude_sprechen", "ERROR"):
            self.assertEqual(self._aufruf(self.c.daempfen_befehl, "kurzbefehle"), (1, ""))

    def test_sicherung_in_pruefen_auch_ohne_schalter(self):
        modul = self.c.daempfen_modul()
        with mock.patch.object(self.c.sys, "platform", "darwin"), \
                mock.patch.object(self.c, "daempfen_modul", return_value=modul):
            self.assertIsNone(einrichtung()._soundsource_pruefen())
            self.mit_sicherung(modul)
            self.assertIn("in SoundSource gedämpft", einrichtung()._soundsource_pruefen())
        with mock.patch.object(self.c.sys, "platform", "linux"):
            self.assertIsNone(einrichtung()._soundsource_pruefen())

    def test_app_nennt_dieselben_dateien(self):
        import re
        kennung = (SKRIPT.parent.parent.parent / "app" / "Quellen" / "Stimmwerk"
                   / "Kennung.swift").read_text(encoding="utf-8")
        werte = dict(re.findall(r'static let (\w+) = "([^"]*)"', kennung))
        self.assertEqual((werte.get("daempfenDatei"), werte.get("daempfungDatei")),
                         (self.c.DAEMPFEN, self.c.DAEMPFUNG))
        vorgabe = re.search(r"static let daempfungVorgabe = (\d+)", kennung)
        self.assertEqual(int(vorgabe.group(1)), self.c.DAEMPFUNG_VORGABE)


class ProjektStumm(unittest.TestCase):
    """Projekte auf Zeit stumm: Datei, Merkmal SPRECHEN_PROJEKT, Prüfung im Stop-Zweig,
    Unterbefehle und Prompt-Hook. Ein falsches sprechen.sh schreibt das Merkmal und seine
    Argumente mit, ein falsches ssh ebenso."""

    def setUp(self):
        import claude_sprechen
        self.c = claude_sprechen
        self.tmp = Path(tempfile.mkdtemp(prefix="projekt"))
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.protokoll = self.tmp / "aufruf.txt"
        (self.tmp / "sprechen.sh").write_text(
            f'printf "%s|%s\\n" "${{SPRECHEN_PROJEKT-}}" "$*" > "{self.protokoll}"\n'
            f'cat >> "{self.protokoll}"\n', encoding="utf-8")
        self.ssh = self.tmp / "ssh.txt"
        self._ssh('printf "%s\\n" "$*" >> "$SSH_PROTOKOLL"; echo "Satz von dort"')
        self.datei = self.tmp / ".cache" / "stimmwerk" / "stumm-projekte"
        patcher = mock.patch.dict(os.environ, {"HOME": str(self.tmp)})
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _ssh(self, rumpf: str) -> None:
        ssh = self.bin / "ssh"
        ssh.write_text(f"#!/bin/sh\n{rumpf}\n", encoding="utf-8")
        ssh.chmod(0o755)

    def _env(self, env: dict | None = None) -> dict:
        return {"STIMMWERK_DIR": str(self.tmp), "PATH": f"{self.bin}:/usr/bin:/bin",
                "HOME": str(self.tmp), "XDG_RUNTIME_DIR": str(self.tmp / "run"),
                "SSH_PROTOKOLL": str(self.ssh), **(env or {})}

    def _hook(self, ereignis: str, eingabe: dict | None = None, *argumente: str,
              env: dict | None = None) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SKRIPT), ereignis, *argumente],
                              input=json.dumps(eingabe or {}), text=True, capture_output=True,
                              env=self._env(env), timeout=30)

    def _aufruf(self) -> str:
        return (ohne_kennung(self.protokoll.read_text(encoding="utf-8"))
                if self.protokoll.exists() else "")

    def _stop(self, ordner: str, text: str = "<!-- sprechen: Hallo. -->",
              env: dict | None = None) -> str:
        self.protokoll.unlink(missing_ok=True)
        lauf = self._hook("stop", {"session_id": "abc", "cwd": f"/x/{ordner}",
                                   "last_assistant_message": text}, env=env)
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        return self._aufruf()

    def _verlauf(self) -> list[dict]:
        return self.c.verlauf_lesen()

    def test_schluessel_fuer_ordner_und_ansage(self):
        for name in ("dta-agent", "Dta agent", "DTA_Agent", "dta.agent", " dta  agent "):
            self.assertEqual(self.c.projekt_schluessel(name), "dta agent", name)
        self.assertEqual(self.c.projekt_schluessel("a--b"), self.c.projekt_schluessel("A b"))
        # Dieselbe Regel im Sprechdienst; ohne numpy fehlt der Import, dann genügt der Vergleich
        # mit ansage(), aus der fremde Namen stammen
        self.assertEqual(self.c.projekt_schluessel(ansage({"cwd": "/x/dta-agent"})[4:-1]),
                         "dta agent")

    def test_schalten_lesen_und_frist(self):
        jetzt = time.time()
        self.assertEqual(self.c.projekte_stumm_lesen(), {})
        self.c.projekt_stumm_schalten("Dta agent", int(jetzt) + 600)
        self.c.projekt_stumm_schalten("notizen", int(jetzt) + 60)
        self.assertEqual(self.datei.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.c.projekt_stumm_bis("dta-agent"), int(jetzt) + 600)
        self.assertIsNone(self.c.projekt_stumm_bis("anderes"))
        self.assertIsNone(self.c.projekt_stumm_bis(""))
        # Nach der Frist klingt es wieder; das nächste Schreiben räumt die Zeile weg
        self.assertIsNone(self.c.projekt_stumm_bis("notizen", jetzt + 61))
        self.c.projekt_stumm_schalten("notizen", None)
        self.assertNotIn("notizen", self.datei.read_text(encoding="utf-8"))
        # Eine kaputte Zeile fällt heraus, der Rest gilt
        with open(self.datei, "a", encoding="utf-8") as f:
            f.write("morgen\tkaputt\n\tohne Frist\n123\n")
        self.assertEqual(list(self.c.projekte_stumm_lesen()), ["dta agent"])
        self.c.projekt_stumm_schalten(None, None)
        self.assertFalse(self.datei.exists())

    def test_unlesbare_datei_heisst_nichts_stumm(self):
        self.datei.mkdir(parents=True)
        self.assertEqual(self.c.projekte_stumm_lesen(), {})
        with self.assertRaises(OSError):
            self.c.projekte_stumm_lesen(streng=True)
        with self.assertRaises(OSError):
            self.c.projekt_stumm_schalten("notizen", int(time.time()) + 60)

    def test_gleichzeitige_schreiber_verlieren_keine_zeile(self):
        laeufe = [subprocess.Popen([sys.executable, str(SKRIPT), "projekt-stumm", f"p{i}", "30m"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   env=self._env()) for i in range(8)]
        self.assertEqual([p.wait(timeout=30) for p in laeufe], [0] * 8)
        self.assertEqual(sorted(self.c.projekte_stumm_lesen()), [f"p{i}" for i in range(8)])

    def test_stop_schweigt_im_stummen_projekt_und_merkt_die_marke(self):
        self.c.projekt_stumm_schalten("notizen", int(time.time()) + 600)
        self.assertEqual(self._stop("notizen"), "")
        eintrag = self._verlauf()[0]
        self.assertEqual((eintrag["text"], eintrag["still"], eintrag["projekt"]),
                         ("Hallo.", "projekt", "notizen"))
        # Mit der ganzen Antwort, damit sie sich nachhören lässt
        self.assertEqual(eintrag["antwort"], "<!-- sprechen: Hallo. -->")
        # /sprechen ganz in diesem Projekt schriebe eine Antwort, die niemand hört
        lauf = self._hook("prompt", {"session_id": "abc", "cwd": "/x/notizen",
                                     "prompt": "/sprechen ganz"})
        self.assertIn("Dieses Projekt ist stumm bis", json.loads(lauf.stdout)["reason"])
        # Ohne Marke klingt auch kein Ersatzsatz, und nichts kommt in den Verlauf
        self.assertEqual(self._stop("notizen", "Nur Text."), "")
        # Eine Marke mit Verdacht auf Zugangsdaten bleibt aus dem Verlauf wie sonst
        self.assertEqual(self._stop("notizen", "<!-- sprechen: Passwort: Sommer2026! -->"), "")
        self.assertEqual(len(self._verlauf()), 1)
        # Ein anderes Projekt klingt und trägt sein Merkmal; --abloesen trägt den Start des Hooks
        vorn, _, hinten = self._stop("andere").partition(" --abloesen ")
        ms, _, hinten = hinten.partition(" ")
        self.assertTrue(ms.isdigit())
        self.assertEqual(f"{vorn} {hinten}", "andere|-v kollege -t 1.0 --lauter 8 --quelle abc "
                         "--ansage Aus Andere. -\nHallo.")

    def test_rueckfragen_tragen_nie_das_merkmal(self):
        # Auch nicht, wenn Claude Code einen Wert aus settings.json vererbt
        self.c.projekt_stumm_schalten("notizen", int(time.time()) + 600)
        transkript = self.tmp / "t.jsonl"
        transkript.write_text(json.dumps(START) + "\n", encoding="utf-8")
        geerbt = {"SPRECHEN_PROJEKT": "notizen"}
        with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": str(self.tmp / "run")}):
            for sitzung in ("abc", "xyz"):
                self.c.modus_schreiben(sitzung, "an")
        lauf = self._hook("frage", {"session_id": "abc", "cwd": "/x/notizen",
                                    "tool_name": "AskUserQuestion", "tool_input": FARBE},
                          env=geerbt)
        self.assertEqual(lauf.returncode, 0)
        self.assertTrue(self._aufruf().startswith("|"), self._aufruf())
        self.assertIn("Welche Farbe?", self._aufruf())
        self.protokoll.unlink()
        lauf = self._hook("abbruch", {"session_id": "abc", "cwd": "/x/notizen",
                                      "error": "server_error", "last_assistant_message": "x"},
                          env=geerbt)
        self.assertEqual(lauf.returncode, 0)
        self.assertTrue(self._aufruf().startswith("|"), self._aufruf())
        self.protokoll.unlink()
        # Eigene Sitzung: Nach der Rückfrage oben schwiege der Hinweis in abc (angesagt/)
        lauf = self._hook("notification", {"session_id": "xyz", "cwd": "/x/notizen",
                                           "notification_type": "permission_prompt",
                                           "message": "Claude needs your permission",
                                           "transcript_path": str(transkript)}, env=geerbt)
        self.assertEqual(lauf.returncode, 0)
        self.assertEqual(self._aufruf(), "|-v kollege -t 1.0 --lauter 8 --quelle xyz --ansage "
                         "Aus Notizen. --vorrang --fest Claude wartet auf deine Freigabe. -\n"
                         "Claude wartet auf deine Freigabe.")

    def test_fernbetrieb_schickt_das_merkmal_als_env(self):
        # Weg über abspielen und ssh; hier prüft nichts, die Datei liegt auf dem Rechner dort
        self.c.projekt_stumm_schalten("notizen", int(time.time()) + 600)
        self._ssh('printf "%s\\n" "$*" >> "$SSH_PROTOKOLL"; cat >/dev/null; printf PCM')
        ton = self.tmp / "ton.raw"
        env = {"SPRECHEN_ENTFERNT": "mac", "SPRECHEN_PLAYER": f"/bin/sh -c 'cat > {ton}'"}
        self._stop("notizen", env=env)
        frist = time.monotonic() + 10
        while time.monotonic() < frist and not (ton.exists() and ton.stat().st_size):
            time.sleep(0.05)
        aufruf = self.ssh.read_text(encoding="utf-8")
        self.assertIn("env SPRECHEN_PROJEKT=notizen ", aufruf)
        self.assertTrue(aufruf.rstrip().endswith("--liefern -"), aufruf)
        # Ohne Merkmal kein env: Stopp und Status bleiben, wie sie waren
        befehl = self.c.entfernter_befehl("mac", ["--stopp"])
        self.assertNotIn("env", befehl[-1])

    def test_stumm_rc_vermerkt_den_verlauf(self):
        kennung = self.c.verlauf_merken({"session_id": "abc"}, "Hallo.", "kollege", "notizen")
        with mock.patch.object(self.c, "aufrufen", return_value=self.c.STUMM_PROJEKT_RC), \
                mock.patch.object(self.c, "geraete", return_value=[]), \
                mock.patch.object(self.c, "stumm_seit", return_value=None), \
                mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("SPRECHEN_ENTFERNT", None)
            self.assertEqual(self.c.vertonen("Hallo.", "kollege", "abc", kennung=kennung), 0)
        self.assertEqual(self._verlauf()[0]["still"], "projekt")
        kennung = self.c.verlauf_merken({"session_id": "abc"}, "Zwei.", "kollege", "notizen")
        with mock.patch.object(self.c, "aufrufen", return_value=self.c.STUMM_PROJEKT_RC), \
                mock.patch.object(self.c, "geraete", return_value=["hier"]), \
                mock.patch.object(self.c, "geraet_waehlen", return_value="hier"), \
                mock.patch.object(self.c, "zustand_ordner", return_value=self.tmp), \
                mock.patch.object(self.c, "stumm_seit", return_value=None), \
                mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("SPRECHEN_ENTFERNT", None)
            self.assertEqual(self.c.abspielen({"args": ["-v", "kollege"], "text": "Zwei.",
                                               "quelle": "abc", "kennung": kennung}), 0)
        self.assertEqual(self._verlauf()[0]["still"], "projekt")

    def test_stumm_rc_ueber_liefern_vermerkt_den_verlauf(self):
        # Auch wenn der Player an der leeren Eingabe scheitert
        self._ssh('cat >/dev/null; echo "Projekt notizen ist stumm" >&2; exit 76')
        for player in ("cat >/dev/null", "cat >/dev/null; exit 1"):
            kennung = self.c.verlauf_merken({"session_id": "abc"}, "Hallo.", "kollege",
                                            "notizen")
            env = {"SPRECHEN_ENTFERNT": "mac", "SPRECHEN_PLAYER": f"/bin/sh -c '{player}'",
                   "PATH": f"{self.bin}:/usr/bin:/bin"}
            with mock.patch.dict(os.environ, env), \
                    mock.patch.object(self.c, "zustand_ordner", return_value=self.tmp):
                self.assertEqual(self.c.abspielen({"args": ["-v", "kollege"], "text": "Hallo.",
                                                   "quelle": "abc", "kennung": kennung}), 0)
            self.assertEqual(self._verlauf()[0]["still"], "projekt", player)

    def test_prompt_schaltet_das_projekt_der_sitzung(self):
        lauf = self._hook("prompt", {"session_id": "abc", "cwd": "/x/notizen",
                                     "prompt": "/sprechen stumm projekt 30m"})
        antwort = json.loads(lauf.stdout)
        self.assertEqual(antwort["decision"], "block")
        self.assertIn("notizen stumm bis", antwort["reason"])
        bis = self.c.projekt_stumm_bis("notizen")
        self.assertAlmostEqual(bis, time.time() + 1800, delta=60)
        self.assertFalse(self.tmp.joinpath(".cache", "stimmwerk", "stumm").exists())
        # Ohne Dauer eine Stunde, eine unverständliche Dauer mit Hinweis
        self._hook("prompt", {"session_id": "abc", "cwd": "/x/notizen",
                              "prompt": "/sprechen stumm projekt"})
        self.assertAlmostEqual(self.c.projekt_stumm_bis("notizen"), time.time() + 3600, delta=60)
        lauf = self._hook("prompt", {"session_id": "abc", "cwd": "/x/notizen",
                                     "prompt": "/sprechen stumm projekt bitte"})
        self.assertIn("„bitte“ habe ich nicht verstanden", json.loads(lauf.stdout)["reason"])
        lauf = self._hook("prompt", {"session_id": "abc", "cwd": "/x/notizen",
                                     "prompt": "/sprechen laut projekt"})
        self.assertIn("notizen wieder laut", json.loads(lauf.stdout)["reason"])
        self.assertIsNone(self.c.projekt_stumm_bis("notizen"))

    def test_anderer_name_gilt_auch_beim_stummschalten(self):
        env = {"SPRECHEN_NAMEN": ".claude=Leitstand"}
        self.assertTrue(self._stop(".claude", env=env).startswith("Leitstand|"))
        lauf = self._hook("prompt", {"session_id": "abc", "cwd": "/x/.claude",
                                     "prompt": "/sprechen stumm projekt 30m"}, env=env)
        self.assertIn("Leitstand stumm bis", json.loads(lauf.stdout)["reason"])
        self.assertEqual(self._stop(".claude", env=env), "")

    def test_prompt_im_fernbetrieb_schaltet_dort(self):
        lauf = self._hook("prompt", {"session_id": "abc", "cwd": "/x/notizen",
                                     "prompt": "/sprechen stumm projekt 30m"},
                          env={"SPRECHEN_ENTFERNT": "mac"})
        self.assertEqual(json.loads(lauf.stdout)["reason"], "Satz von dort")
        aufruf = self.ssh.read_text(encoding="utf-8")
        self.assertIn("--projekt-stumm notizen ", aufruf)
        self.assertFalse(self.datei.exists())

    def test_projekte_liste(self):
        jetzt = time.time()
        for name in ("alt", "notizen", "dta-agent", "Dta agent"):
            self.c.verlauf_merken({"session_id": "abc"}, "x", "kollege", name)
        alt = self._verlauf()[-1]
        pfad = self.tmp / ".cache" / "stimmwerk" / "verlauf" / f"{alt['kennung']}.json"
        eintrag = json.loads(pfad.read_text(encoding="utf-8"))
        eintrag["zeit"] = jetzt - self.c.PROJEKTE_ZEITRAUM - 10
        pfad.write_text(json.dumps(eintrag), encoding="utf-8")
        self.c.projekt_stumm_schalten("fern", int(jetzt) + 600)
        liste = self.c.projekte_liste()
        # Namen wie in der Ansage, gleich ob Ordnername oder Name eines anderen Geräts
        self.assertEqual([(p["name"], p["stumm_bis"]) for p in liste["projekte"]],
                         [("Dta agent", None), ("Notizen", None), ("Fern", int(jetzt) + 600)])
        zuletzt = [p["zuletzt"] for p in liste["projekte"]]
        self.assertIsNone(zuletzt[2])
        self.assertTrue(all(abs(z - jetzt) < 60 for z in zuletzt[:2]), zuletzt)
        self.assertEqual(liste["weitere"], 0)
        with mock.patch.object(self.c, "PROJEKTE_MAX", 1):
            self.assertEqual(self.c.projekte_liste()["weitere"], 1)
            # Ein stummes Projekt jenseits der Grenze steht trotzdem da und zählt nicht mit
            self.c.projekt_stumm_schalten("notizen", int(jetzt) + 600)
            liste = self.c.projekte_liste()
            self.assertIn("Notizen", [p["name"] for p in liste["projekte"]])
            self.assertEqual(liste["weitere"], 0)

    def test_alle_laut_raeumt_eine_unlesbare_datei_weg(self):
        self.datei.parent.mkdir(parents=True)
        self.datei.write_text("123\tnotizen\n", encoding="utf-8")
        self.datei.chmod(0)
        try:
            if os.access(self.datei, os.R_OK):
                self.skipTest("root liest jede Datei")
            with self.assertRaises(OSError):
                self.c.projekt_stumm_schalten("x", int(time.time()) + 60)
            self.c.projekt_stumm_schalten(None, None)
            self.assertFalse(self.datei.exists())
        finally:
            if self.datei.exists():
                self.datei.chmod(0o600)

    def test_fehler_von_dort_mit_grund(self):
        fern = {"SPRECHEN_ENTFERNT": "mac"}
        self._ssh("echo '{\"ok\": false, \"fehler\": \"Verlauf nicht lesbar: kaputt\"}'; exit 1")
        lauf = self._hook("projekte", None, "--json", env=fern)
        self.assertEqual(json.loads(lauf.stdout)["fehler"], "Verlauf nicht lesbar: kaputt")
        self._ssh("echo '17:31:02 Projekte nicht schreibbar: voll' >&2; exit 1")
        lauf = self._hook("projekt-laut", None, "notizen", env=fern)
        self.assertIn("Gesprächsmodus: Projekte nicht schreibbar: voll.", lauf.stderr)

    def test_unterbefehle(self):
        lauf = self._hook("projekt-stumm", None, "Dta agent", "30m")
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        self.assertIn("Dta agent stumm bis", lauf.stdout)
        self.assertIsNotNone(self.c.projekt_stumm_bis("dta-agent"))
        for argumente in (["notizen"], ["notizen", "bitte"], []):
            self.assertEqual(self._hook("projekt-stumm", None, *argumente).returncode, 2,
                             argumente)
        lauf = self._hook("projekte", None, "--json")
        self.assertEqual(json.loads(lauf.stdout)["projekte"][0]["name"], "Dta agent")
        self.assertEqual(self._hook("projekt-laut", None, "dta-agent").returncode, 0)
        self.assertIsNone(self.c.projekt_stumm_bis("Dta agent"))
        self.assertEqual(self._hook("projekt-laut", None, "--alle").returncode, 0)
        self.assertEqual(self._hook("projekt-laut").returncode, 2)

    def test_unterbefehle_im_fernbetrieb(self):
        fern = {"SPRECHEN_ENTFERNT": "mac"}
        self._ssh('printf "%s\\n" "$*" >> "$SSH_PROTOKOLL"; '
                  'echo \'{"ok": true, "projekte": [], "weitere": 0}\'')
        lauf = self._hook("projekte", None, "--json", env=fern)
        self.assertEqual(json.loads(lauf.stdout), {"ok": True, "projekte": [], "weitere": 0})
        self.assertTrue(self.ssh.read_text(encoding="utf-8").rstrip().endswith("--projekte"))
        # Nicht erreicht, ein älterer Stand dort und leere Ausgabe sind Fehler
        for rumpf, meldung in (("exit 255", "nicht erreicht"),
                               ("echo 'error: unrecognized arguments: --projekte' >&2; exit 2",
                                "noch nicht"),
                               ("exit 0", "ohne Ausgabe")):
            self._ssh(rumpf)
            lauf = self._hook("projekt-stumm", None, "notizen", "30m", env=fern)
            self.assertEqual(lauf.returncode, 1, rumpf)
            self.assertIn(meldung, lauf.stderr, rumpf)
            lauf = self._hook("projekte", None, "--json", env=fern)
            self.assertEqual((lauf.returncode, json.loads(lauf.stdout)["ok"]), (1, False), rumpf)

    def test_pruefen_nennt_stumme_projekte(self):
        self.c.projekt_stumm_schalten("notizen", int(time.time()) + 600)
        lauf = self._hook("pruefen", None, "--json")
        texte = [z["text"] for z in json.loads(lauf.stdout)["zeilen"]]
        self.assertTrue(any(t.startswith("Projekt notizen bis") for t in texte), texte)
        self.datei.unlink()
        self.datei.mkdir()
        lauf = self._hook("pruefen", None, "--json")
        texte = [z["text"] for z in json.loads(lauf.stdout)["zeilen"] if z["stufe"] == "fehler"]
        self.assertTrue(any("stumm-projekte nicht lesbar" in t for t in texte), texte)


class Solo(unittest.TestCase):
    """Solo: Datei, gemeinsame Frist, Merkmal SPRECHEN_HERKUNFT für jede Ansage, Prüfung in
    sprechen_lassen, Unterbefehle, Prompt-Hook und Verlauf. Helfer wie ProjektStumm, ohne dessen
    Tests; das falsche sprechen.sh schreibt beide Merkmale mit."""

    _ssh = ProjektStumm._ssh
    _env = ProjektStumm._env
    _hook = ProjektStumm._hook
    _aufruf = ProjektStumm._aufruf
    _stop = ProjektStumm._stop
    _verlauf = ProjektStumm._verlauf
    tearDown = ProjektStumm.tearDown

    def setUp(self):
        ProjektStumm.setUp(self)
        (self.tmp / "sprechen.sh").write_text(
            f'printf "%s,%s|%s\\n" "${{SPRECHEN_PROJEKT-}}" "${{SPRECHEN_HERKUNFT-}}" "$*" '
            f'> "{self.protokoll}"\n'
            f'cat >> "{self.protokoll}"\n', encoding="utf-8")
        self.solo = self.tmp / ".cache" / "stimmwerk" / "solo-projekte"
        with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": str(self.tmp / "run")}):
            for sitzung in ("abc", "xyz"):
                self.c.modus_schreiben(sitzung, "an")
        # Ohne Projekt aus der Sitzung, in der die Tests laufen, und ohne Gerätewahl, die ein
        # früherer Test der Suite in der Umgebung liegen lässt
        patcher = mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": str(self.tmp / "run")})
        patcher.start()
        self.addCleanup(patcher.stop)
        for name in ("CLAUDE_PROJECT_DIR", "SPRECHEN_ENTFERNT", "SPRECHEN_HERKUNFT",
                     "SPRECHEN_PROJEKT", "SPRECHEN_STUMM_DAUER", "SPRECHEN_GERAETE"):
            os.environ.pop(name, None)

    def _prompt(self, ordner: str, prompt: str, env: dict | None = None) -> str:
        lauf = self._hook("prompt", {"session_id": "abc", "cwd": f"/x/{ordner}",
                                     "prompt": prompt}, env=env)
        antwort = json.loads(lauf.stdout)
        self.assertEqual(antwort["decision"], "block")
        return antwort["reason"]

    def test_dazu_heraus_und_gemeinsame_frist(self):
        jetzt = time.time()
        self.assertEqual(self.c.solo_lesen(), (None, {}))
        bis, namen = self.c.solo_dazu("a", int(jetzt) + 1800)
        self.assertEqual((bis, namen), (int(jetzt) + 1800, ["a"]))
        self.assertEqual(self.solo.stat().st_mode & 0o777, 0o600)
        # Ohne Dauer gilt die laufende Frist, mit Dauer eine neue für alle
        self.assertEqual(self.c.solo_dazu("Dta agent"), (int(jetzt) + 1800, ["a", "Dta agent"]))
        self.assertEqual(self.c.solo_dazu("c", int(jetzt) + 600)[0], int(jetzt) + 600)
        zeilen = self.solo.read_text(encoding="utf-8").splitlines()
        self.assertEqual({z.split("\t")[0] for z in zeilen}, {str(int(jetzt) + 600)})
        self.assertEqual(self.c.solo_lesen()[1],
                         {"a": "a", "dta agent": "Dta agent", "c": "c"})
        # Herausnehmen, mit dem letzten endet Solo
        self.assertEqual(self.c.solo_heraus("dta-agent")[1], ["a", "c"])
        self.c.solo_heraus("a")
        self.assertEqual(self.c.solo_heraus("c"), (None, []))
        self.assertFalse(self.solo.exists())
        # Ohne Dauer und ohne laufendes Solo die Standardfrist
        bis = self.c.solo_dazu("a")[0]
        self.assertAlmostEqual(bis, jetzt + self.c.PROJEKT_STUMM_STANDARD, delta=60)
        self.c.solo_beenden()
        self.assertFalse(self.solo.exists())

    def test_leser_nimmt_die_spaeteste_frist_und_abgelaufenes_gilt_nicht(self):
        jetzt = int(time.time())
        self.solo.parent.mkdir(parents=True)
        self.solo.write_text(f"{jetzt + 60}\ta\n{jetzt + 900}\tb\nkaputt\n", encoding="utf-8")
        self.assertEqual(self.c.solo_lesen(), (jetzt + 900, {"a": "a", "b": "b"}))
        self.solo.write_text(f"{jetzt - 5}\ta\n", encoding="utf-8")
        self.assertEqual(self.c.solo_lesen(), (None, {}))
        self.assertFalse(self.c.solo_schweigt("b"))
        # Ein abgelaufenes Solo beginnt beim Dazunehmen neu, ohne die alte Zeile
        self.assertEqual(self.c.solo_dazu("b")[1], ["b"])

    def test_unlesbar_heisst_kein_solo(self):
        self.solo.mkdir(parents=True)
        self.assertEqual(self.c.solo_lesen(), (None, {}))
        self.assertFalse(self.c.solo_schweigt("a"))
        with self.assertRaises(OSError):
            self.c.solo_lesen(streng=True)
        lauf = self._hook("pruefen", None, "--json")
        texte = [z["text"] for z in json.loads(lauf.stdout)["zeilen"] if z["stufe"] == "fehler"]
        self.assertTrue(any("solo-projekte nicht lesbar" in t for t in texte), texte)

    def test_schweigt_nur_mit_projekt_ausserhalb_der_liste(self):
        self.assertFalse(self.c.solo_schweigt("b"))
        self.c.solo_dazu("Dta agent", int(time.time()) + 600)
        self.assertFalse(self.c.solo_schweigt("dta-agent"))
        self.assertTrue(self.c.solo_schweigt("b"))
        self.assertFalse(self.c.solo_schweigt(""))

    def test_dazu_nimmt_aus_der_stummliste_und_stumm_gewinnt(self):
        frist = int(time.time()) + 600
        self.c.projekt_stumm_schalten("a", frist)
        self.c.solo_dazu("a", frist)
        self.assertIsNone(self.c.projekt_stumm_bis("a"))
        # Wird es danach stumm, schweigt seine Antwort trotzdem, mit dem Vermerk der Stummliste
        self.c.projekt_stumm_schalten("a", frist)
        self.assertEqual(self._stop("a"), "")
        self.assertEqual(self._verlauf()[0]["still"], "projekt")

    def test_jede_ansage_eines_anderen_projekts_schweigt(self):
        self.c.solo_dazu("a", int(time.time()) + 600)
        self.assertEqual(self._stop("b"), "")
        eintrag = self._verlauf()[0]
        self.assertEqual((eintrag["text"], eintrag["still"], eintrag["projekt"]),
                         ("Hallo.", "solo", "b"))
        self.assertEqual(eintrag["antwort"], "<!-- sprechen: Hallo. -->")
        # Rückfrage ohne Marke: Der feste Satz steht im Verlauf, sonst bliebe keine Spur
        lauf = self._hook("frage", {"session_id": "abc", "cwd": "/x/b",
                                    "tool_name": "AskUserQuestion", "tool_input": FARBE})
        self.assertEqual((lauf.returncode, self._aufruf()), (0, ""), lauf.stderr)
        eintrag = self._verlauf()[0]
        self.assertIn("Welche Farbe?", eintrag["text"])
        self.assertEqual(eintrag["still"], "solo")
        lauf = self._hook("abbruch", {"session_id": "xyz", "cwd": "/x/b",
                                      "error": "server_error", "last_assistant_message": "x"})
        self.assertEqual((lauf.returncode, self._aufruf()), (0, ""), lauf.stderr)
        self.assertEqual(self._verlauf()[0]["still"], "solo")
        # Das Projekt im Solo klingt und trägt beide Merkmale
        aufruf = self._stop("a")
        self.assertTrue(aufruf.startswith("a,a|"), aufruf)
        # Rückfragen tragen nur die Herkunft
        self.protokoll.unlink()
        self._hook("frage", {"session_id": "abc", "cwd": "/x/a", "tool_name": "AskUserQuestion",
                             "tool_input": FARBE})
        self.assertTrue(self._aufruf().startswith(",a|"), self._aufruf())

    def test_marke_mit_zugangsdaten_steht_auch_nicht_als_ganze_antwort_im_verlauf(self):
        self.c.solo_dazu("a", int(time.time()) + 600)
        self.assertEqual(self._stop("b", "<!-- sprechen: Passwort: Sommer2026! -->"), "")
        eintrag = self._verlauf()[0]
        self.assertEqual((eintrag["text"], eintrag["still"]), (self.c.ERSATZ, "solo"))
        self.assertNotIn("Sommer2026", json.dumps(eintrag))

    def test_zwischensatz_schweigt_mit_eintrag(self):
        self.c.solo_dazu("a", int(time.time()) + 600)
        with mock.patch.object(self.c, "vertonen") as vertonen:
            self.c.sprechen_lassen({"session_id": "abc", "cwd": "/x/b"}, "Ich schaue nach.",
                                   "Ich schaue nach.", zwischen=123)
        vertonen.assert_not_called()
        eintrag = self._verlauf()[0]
        self.assertEqual((eintrag["still"], eintrag.get("zwischen")), ("solo", True))
        self.assertEqual(os.environ.get("SPRECHEN_HERKUNFT"), "b")

    def test_ohne_projekt_klingt_es(self):
        self.c.solo_dazu("a", int(time.time()) + 600)
        with mock.patch.object(self.c, "vertonen") as vertonen:
            self.c.sprechen_lassen({"session_id": "abc"}, "Hallo.", "Hallo.")
        vertonen.assert_called_once()
        self.assertNotIn("SPRECHEN_HERKUNFT", os.environ)

    def test_fernbetrieb_schickt_die_herkunft_und_prueft_dort(self):
        # Hier prüft nichts, die Datei liegt auf dem Rechner dort
        self.c.solo_dazu("a", int(time.time()) + 600)
        self._ssh('printf "%s\\n" "$*" >> "$SSH_PROTOKOLL"; cat >/dev/null; printf PCM')
        ton = self.tmp / "ton.raw"
        env = {"SPRECHEN_ENTFERNT": "mac", "SPRECHEN_PLAYER": f"/bin/sh -c 'cat > {ton}'"}
        self._hook("frage", {"session_id": "abc", "cwd": "/x/b", "tool_name": "AskUserQuestion",
                             "tool_input": FARBE}, env=env)
        frist = time.monotonic() + 10
        while time.monotonic() < frist and not (ton.exists() and ton.stat().st_size):
            time.sleep(0.05)
        aufruf = self.ssh.read_text(encoding="utf-8")
        self.assertIn("env SPRECHEN_HERKUNFT=b ", aufruf)
        self.assertNotIn("SPRECHEN_PROJEKT", aufruf)

    def test_solo_rc_vermerkt_den_verlauf(self):
        kennung = self.c.verlauf_merken({"session_id": "abc"}, "Hallo.", "kollege", "b")
        with mock.patch.object(self.c, "aufrufen", return_value=self.c.SOLO_RC), \
                mock.patch.object(self.c, "geraete", return_value=[]), \
                mock.patch.object(self.c, "stumm_seit", return_value=None):
            self.assertEqual(self.c.vertonen("Hallo.", "kollege", "abc", kennung=kennung), 0)
        self.assertEqual(self._verlauf()[0]["still"], "solo")
        kennung = self.c.verlauf_merken({"session_id": "abc"}, "Zwei.", "kollege", "b")
        with mock.patch.object(self.c, "aufrufen", return_value=self.c.SOLO_RC), \
                mock.patch.object(self.c, "geraete", return_value=["hier"]), \
                mock.patch.object(self.c, "geraet_waehlen", return_value="hier"), \
                mock.patch.object(self.c, "zustand_ordner", return_value=self.tmp), \
                mock.patch.object(self.c, "stumm_seit", return_value=None):
            self.assertEqual(self.c.abspielen({"args": ["-v", "kollege"], "text": "Zwei.",
                                               "quelle": "abc", "kennung": kennung}), 0)
        self.assertEqual(self._verlauf()[0]["still"], "solo")

    def test_solo_rc_ueber_liefern_vermerkt_den_verlauf(self):
        self._ssh('cat >/dev/null; echo "Projekt b ist nicht im Solo" >&2; exit 77')
        for player in ("cat >/dev/null", "cat >/dev/null; exit 1"):
            kennung = self.c.verlauf_merken({"session_id": "abc"}, "Hallo.", "kollege", "b")
            env = {"SPRECHEN_ENTFERNT": "mac", "SPRECHEN_PLAYER": f"/bin/sh -c '{player}'",
                   "PATH": f"{self.bin}:/usr/bin:/bin"}
            with mock.patch.dict(os.environ, env), \
                    mock.patch.object(self.c, "zustand_ordner", return_value=self.tmp):
                self.assertEqual(self.c.abspielen({"args": ["-v", "kollege"], "text": "Hallo.",
                                                   "quelle": "abc", "kennung": kennung}), 0)
            self.assertEqual(self._verlauf()[0]["still"], "solo", player)

    def test_prompt_schaltet_solo(self):
        satz = self._prompt("a", "/sprechen solo 30m")
        self.assertIn("Solo für A bis", satz)
        bis = self.c.solo_lesen()[0]
        self.assertAlmostEqual(bis, time.time() + 1800, delta=60)
        # Ohne Dauer bleibt die Frist; eine unverständliche Dauer gilt als keine, mit Hinweis
        self.assertIn("Solo für A und B", self._prompt("b", "/sprechen solo"))
        self.assertIn("„bitte“ habe ich nicht verstanden",
                      self._prompt("c", "$sprechen solo bitte"))
        self.assertEqual(self.c.solo_lesen()[0], bis)
        self.c.solo_heraus("c")
        # Eine stille Sitzung sagt, warum sie still bleibt
        for prompt in ("/sprechen laut", "/sprechen laut projekt", "/sprechen ganz"):
            self.assertIn("Solo gilt bis", self._prompt("d", prompt), prompt)
        self.assertNotIn("Solo gilt", self._prompt("a", "/sprechen laut"))
        # solo aus beendet Solo ganz, auch aus einer stillen Sitzung
        self.assertIn("Solo beendet", self._prompt("d", "/sprechen solo aus"))
        self.assertFalse(self.solo.exists())
        self.assertFalse(self.tmp.joinpath(".cache", "stimmwerk", "stumm").exists())

    def test_prompt_im_fernbetrieb_schaltet_dort(self):
        fern = {"SPRECHEN_ENTFERNT": "mac"}
        self.assertEqual(self._prompt("notizen", "/sprechen solo", env=fern), "Satz von dort")
        self.assertEqual(self._prompt("notizen", "/sprechen solo 30m", env=fern), "Satz von dort")
        self._prompt("notizen", "/sprechen solo aus", env=fern)
        aufrufe = self.ssh.read_text(encoding="utf-8").splitlines()
        self.assertTrue(aufrufe[0].endswith("--projekt-solo notizen"), aufrufe[0])
        self.assertRegex(aufrufe[1], r"--projekt-solo notizen \d+$")
        self.assertTrue(aufrufe[2].endswith("--solo-aus"), aufrufe[2])
        self.assertFalse(self.solo.exists())

    def test_unterbefehle(self):
        lauf = self._hook("projekt-solo", None, "Dta agent", "30m")
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        self.assertIn("Solo für Dta agent bis", lauf.stdout)
        bis = self.c.solo_lesen()[0]
        self.assertEqual(self._hook("projekt-solo", None, "b").returncode, 0)
        self.assertEqual(self.c.solo_lesen()[0], bis)
        for argumente in (["b", "bitte"], []):
            self.assertEqual(self._hook("projekt-solo", None, *argumente).returncode, 2,
                             argumente)
        self.assertEqual(self._hook("projekt-solo-aus", None, "b").returncode, 0)
        self.assertEqual(list(self.c.solo_lesen()[1]), ["dta agent"])
        lauf = self._hook("projekte", None)
        self.assertIn("Solo bis", lauf.stdout)
        lauf = self._hook("projekt-solo-aus", None, "--alle")
        self.assertIn("Solo beendet", lauf.stdout)
        self.assertFalse(self.solo.exists())
        for argumente in ([], ["a", "b"]):
            self.assertEqual(self._hook("projekt-solo-aus", None, *argumente).returncode, 2)

    def test_unterbefehle_im_fernbetrieb(self):
        fern = {"SPRECHEN_ENTFERNT": "mac"}
        self._hook("projekt-solo", None, "b", env=fern)
        self._hook("projekt-solo", None, "b", "30m", env=fern)
        self._hook("projekt-solo-aus", None, "b", env=fern)
        self._hook("projekt-solo-aus", None, "--alle", env=fern)
        aufrufe = self.ssh.read_text(encoding="utf-8").splitlines()
        self.assertTrue(aufrufe[0].endswith("--projekt-solo b"), aufrufe[0])
        self.assertRegex(aufrufe[1], r"--projekt-solo b \d+$")
        self.assertTrue(aufrufe[2].endswith("--projekt-solo-aus b"), aufrufe[2])
        self.assertTrue(aufrufe[3].endswith("--solo-aus"), aufrufe[3])
        self._ssh("echo 'error: unrecognized arguments: --projekt-solo' >&2; exit 2")
        lauf = self._hook("projekt-solo", None, "b", env=fern)
        self.assertEqual(lauf.returncode, 1)
        self.assertIn("kennt Solo noch nicht", lauf.stderr)

    def test_gleichzeitige_schreiber_verlieren_keine_zeile(self):
        laeufe = [subprocess.Popen([sys.executable, str(SKRIPT), "projekt-solo", f"p{i}", "30m"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   env=self._env()) for i in range(6)]
        self.assertEqual([p.wait(timeout=30) for p in laeufe], [0] * 6)
        self.assertEqual(sorted(self.c.solo_lesen()[1]), [f"p{i}" for i in range(6)])

    def test_projekte_liste(self):
        jetzt = int(time.time())
        for name in ("c", "b", "a"):
            self.c.verlauf_merken({"session_id": "abc"}, "x", "kollege", name)
        self.c.projekt_stumm_schalten("c", jetzt + 600)
        self.c.solo_dazu("a", jetzt + 900)
        self.c.solo_dazu("neu")
        liste = self.c.projekte_liste()
        self.assertEqual(liste["solo_bis"], jetzt + 900)
        self.assertEqual([(p["name"], p["solo"], p["still"]) for p in liste["projekte"]],
                         [("A", True, None), ("B", False, "solo"), ("C", False, "stumm"),
                          ("Neu", True, None)])
        self.c.solo_beenden()
        liste = self.c.projekte_liste()
        self.assertIsNone(liste["solo_bis"])
        self.assertEqual([p["still"] for p in liste["projekte"]], [None, None, "stumm"])

    def test_nochmal_ganz_uebergeht_stille_solo_eintraege(self):
        self.c.verlauf_merken({"session_id": "abc", "cwd": "/x/a"}, "Kurz.", "kollege",
                              antwort="Die ganze Antwort aus a.")
        self.c.solo_dazu("a", int(time.time()) + 600)
        self._stop("b")
        self.protokoll.unlink(missing_ok=True)
        lauf = self._hook("nochmal", None, "--ganz")
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        self.assertIn("Die ganze Antwort aus a.", self._aufruf())

    def test_pruefen_nennt_solo(self):
        self.c.solo_dazu("a", int(time.time()) + 600)
        lauf = self._hook("pruefen", None, "--json")
        texte = [z["text"] for z in json.loads(lauf.stdout)["zeilen"]]
        self.assertTrue(any(t.startswith("Solo bis") and "a;" in t for t in texte), texte)


if __name__ == "__main__":
    unittest.main()
