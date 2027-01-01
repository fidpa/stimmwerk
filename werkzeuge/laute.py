"""
laute.py - Aufgenommene Laute im gesprochenen Text, etwa [lachen], für den Sprechdienst

Ein Wort in eckigen Klammern steht im Text für einen Laut: „Das war gut. [lachen] Und jetzt?“
Der Sprechdienst spricht den Text davor, spielt eine Aufnahme und spricht den Text danach. Die
Aufnahmen gehören zu einer Stimme und liegen freiwillig neben ihr:

    <stimme>.wav, <stimme>.txt          die Stimme selbst (qwen.stimme_pfad)
    <stimme>/laute/<laut>_<nr>.wav      ihre Laute, 24 kHz; ohne _<nr>, wenn es nur eine gibt

Der eigene Ordner laute/ trennt sie von den Zusatzreferenzen, die direkt in <stimme>/ liegen
(qwen.haltungen_laden). Gibt es mehrere Aufnahmen eines Lauts, kommt nie zweimal hintereinander
dieselbe, solange der Dienst läuft. Hat die Stimme den Laut nicht, fällt die Klammer weg, und der
Satz klingt ohne sie. [wort](ziel), Zahlen, Leerzeichen und einzelne Buchstaben in Klammern sind
keine Laute und bleiben im Text.

[ernst] ist kein Laut, sondern ein Tonfall: Der Satz dahinter entsteht aus der Zusatzreferenz
<stimme>/ernst.wav (tonfall_teilen). Ohne sie entfällt die Klammer wie bei einem fehlenden Laut.

Die Aufnahmen dürfen roh sein: Der Ton wird hier auf den Laut beschnitten und ein- und
ausgeblendet, den Pegel gleicht der Dienst an die Stimme an.
"""

import itertools
import logging
import random
import re
import unicodedata
from pathlib import Path

import numpy as np
import qwen

log = logging.getLogger("sprechdienst")

LAUT = re.compile(r"\[([^\W\d_]{2,30})\](?!\()")
ORDNER = "laute"
DATEI = re.compile(r"([^\W\d_]{2,30})(?:_\d+)?")
HOECHSTENS = 10.0  # Sekunden; eine längere Datei ist kein Laut, sondern ein Versehen

# Beschnitt: Der Laut reicht vom ersten bis zum letzten Rahmen, der höchstens so viel dB unter dem
# lautesten liegt, plus RAND. Gemessen am 23.12.2026: Lachen und Seufzen klingen
# zwischen -25 und -40 dB noch 0,1 bis 0,3 s aus, das gehört dazu
SCHWELLE_DB = 40.0
RAND = 0.02
EINBLENDEN = 0.01
AUSBLENDEN = 0.06
RAHMEN = 0.01

# Ein kurzer Satzteil allein scheitert oft: Von 15 Läufen mit „Das ist ja“, „Ach,“ und „Na ja,“
# gaben nur 3 einen brauchbaren Ton (23.12.2026). Deshalb spricht das Modell dahinter FUELLSATZ,
# und geschnitten wird in der Pause davor, wie bei qwen.NACHLAUF. Mit Punkt vor dem Füllsatz war
# die Pause in 20 von 20 Läufen da (0,28 bis 0,71 s). „Ja.“ als Füllwort blieb dagegen in 5 von 24
# Läufen stumm und ging oft ohne Pause in den Satzteil über
FUELLSATZ = "Das war der ganze Satz."
FUELLSATZ_DAUER = (0.8, 1.7)  # Sekunden vom Ende der Pause bis zum letzten Laut
FUELLSATZ_PAUSE = 0.12  # kürzere Lücken sind Verschlusslaute im Wort
FUELLSATZ_SCHWELLE_DB = 35.0
FUELLSATZ_VERSUCHE = 3

_ZEICHEN = ".,;:!?…"
_ABSATZ_ENDE = re.compile(r"\n[ \t]*\n\s*\Z")
_ABSATZ_ANFANG = re.compile(r"[ \t]*\n[ \t]*\n")
_TONFALL = re.compile(rf"\[{qwen.ERNST}\](?!\()", re.I)
# Satzende wie in sprechdienst.stuecke, aber ohne den Doppelpunkt („Achtung: …“ bleibt ein Satz),
# auch hinter einem schließenden Zeichen und nicht nach einer Abkürzung: stuecke verbindet die
# kurzen Hälften wieder, hier bliebe der Wechsel der Aufnahme mitten im Satz
_SATZENDE = re.compile(r"(?:(?<=[.!?…])(?<!\d\.)|(?<=[.!?…][\"“”»«)]))\s+|\n[ \t]*\n")
_ABKUERZUNG = re.compile(r"\b(?:[^\W\d_]|Dr|Prof|Nr|ca|bzw|ggf|vgl|inkl|evtl|Abs|Art)\.\Z", re.I)


def laut_name(wort: str) -> str:
    """Name eines Lauts, wie er in der Marke und im Dateinamen verglichen wird: klein, Umlaute als
    ae, oe, ue. So findet [gähnen] auch gaehnen_1.wav."""
    name = unicodedata.normalize("NFC", wort).casefold()
    return name.replace("ä", "ae").replace("ö", "oe").replace("ü", "ue")


def ist_laut(eintrag: tuple) -> bool:
    """Ob ein Eintrag im Plan des Dienstes ein Laut ist: Klammer als Text und fertiger Ton."""
    return len(eintrag) > 2 and LAUT.fullmatch(eintrag[0]) is not None


def _fuegen(davor: str, danach: str) -> tuple[str, str]:
    """Satzzeichen direkt hinter der Klammer gehören zum Text davor: „Gut [lachen].“ wird zu
    „Gut.“ und nichts. Ein Zeichen, das dort schon steht, bleibt; nur ein Satzende ersetzt ein
    Komma."""
    treffer = re.match(rf"[ \t]*([{re.escape(_ZEICHEN)}]+)", danach)
    if not treffer:
        return davor, danach
    danach = danach[treffer.end():]
    zeichen, text = treffer.group(1), davor.rstrip()
    if not text:
        return davor, danach
    if text[-1] not in _ZEICHEN:
        return text + zeichen, danach
    if text[-1] in ",;:" and zeichen[0] in ".!?…":
        return text.rstrip(",;: ") + zeichen, danach
    return davor, danach


def zerlegen(text: str, aufnahme) -> list:
    """Text an den Lauten teilen: Textteile als str, Laute als (name, ton). aufnahme(name) liefert
    den Ton oder None; dann fällt die Klammer weg, und der Text läuft durch. Textteile ohne ein
    Wort entfallen."""
    teile: list = []
    offen, stelle = "", 0
    for treffer in LAUT.finditer(text):
        offen += text[stelle:treffer.start()]
        stelle = treffer.end()
        name = laut_name(treffer.group(1))
        ton = aufnahme(name)
        offen, rest = _fuegen(offen, text[stelle:])
        stelle = len(text) - len(rest)
        if ton is not None:
            teile += [offen, (name, ton)]
            offen = ""
        elif offen[-1:].isspace() or not offen:
            # Sonst blieben zwei Leerzeichen stehen; einen Absatzwechsel behält der Text
            stelle += len(rest) - len(rest.lstrip(" \t"))
    teile.append(offen + text[stelle:])
    return [t for t in teile if not isinstance(t, str) or re.search(r"\w", t)]


def entfernen(text: str) -> str:
    """Text ohne die Klammern aller Laute."""
    return "".join(zerlegen(text, lambda _: None))


def endet_mit_absatz(text: str) -> bool:
    return _ABSATZ_ENDE.search(text) is not None


def beginnt_mit_absatz(text: str) -> bool:
    return _ABSATZ_ANFANG.match(text) is not None


def _satz_bis(text: str, ab: int) -> int:
    """Wo der Satz endet, der bei ab beginnt."""
    for ende in _SATZENDE.finditer(text, ab):
        if (beginnt_mit_absatz(text[ende.start():])
                or not _ABKUERZUNG.search(text[ab:ende.start()])):
            return ende.start()
    return len(text)


def tonfall_teilen(text: str) -> list[tuple[str, bool]]:
    """Text in Teile (text, ernst) zerlegt: ernst ist genau der Satz nach [ernst], bis zum
    Satzende oder Absatz. Die Klammer fehlt in den Teilen. Mitten im Satz gilt sie nicht, denn ein
    Wechsel der Aufnahme risse ihn auseinander. Laute bleiben stehen, leere Teile entfallen."""
    teile: list[tuple[str, bool]] = []
    offen, stelle = "", 0
    while treffer := _TONFALL.search(text, stelle):
        offen += text[stelle:treffer.start()]
        davor, rest = entfernen(offen).rstrip(), text[treffer.end():]
        # Zeichen direkt hinter der Klammer („[ernst]: Das …“) gehören zu keinem Satz
        anfang = re.match(rf"\s*[{re.escape(_ZEICHEN)}]*\s*", rest).end()
        satzanfang = (not davor or davor.rstrip('"“”»«)').endswith((".", "!", "?", "…", ":"))
                      or endet_mit_absatz(offen))
        if not satzanfang:
            log.info("[%s] mitten im Satz, entfällt", qwen.ERNST)
            offen, rest = _fuegen(offen, rest)
            stelle = len(text) - len(rest)
            if offen[-1:].isspace():
                stelle += len(rest) - len(rest.lstrip(" \t"))
            continue
        bis = _satz_bis(rest, anfang)
        satz = _TONFALL.sub("", rest[anfang:bis])
        stelle = treffer.end() + bis
        if beginnt_mit_absatz(rest):
            offen += "\n\n"
        if re.search(r"\w", entfernen(satz)):
            teile += [(offen, False), (satz, True)]
            offen = ""
        else:
            offen += satz
    teile.append((offen + text[stelle:], False))
    gefuellt: list[tuple[str, bool]] = []
    for teil, ernst in teile:
        if re.search(r"\w", teil):
            gefuellt.append((teil, ernst))
        elif gefuellt and "\n" in teil:  # der Absatz zwischen zwei ernsten Sätzen
            gefuellt[-1] = (gefuellt[-1][0] + teil, gefuellt[-1][1])
    return gefuellt


def _pegel(audio: np.ndarray) -> np.ndarray:
    """Pegel je RAHMEN in dB."""
    n = int(RAHMEN * qwen.SAMPLE_RATE)
    rahmen = audio[:len(audio) // n * n].reshape(-1, n).astype(np.float64)
    return 20 * np.log10(np.sqrt((rahmen ** 2).mean(axis=1)) + 1e-9)


def beschneiden(audio: np.ndarray) -> np.ndarray | None:
    """Der Laut ohne die Stille davor und danach, ein- und ausgeblendet; None ohne Ton."""
    db = _pegel(audio)
    if not len(db) or db.max() < -60:
        return None
    laut = np.flatnonzero(db > db.max() - SCHWELLE_DB)
    sr = qwen.SAMPLE_RATE
    von = max(0, int((laut[0] * RAHMEN - RAND) * sr))
    bis = min(len(audio), int(((laut[-1] + 1) * RAHMEN + RAND) * sr))
    ton = np.array(audio[von:bis], np.float32)
    ein, aus = (min(len(ton) // 2, int(s * sr)) for s in (EINBLENDEN, AUSBLENDEN))
    ton[:ein] *= np.linspace(0.0, 1.0, ein, dtype=np.float32)
    ton[-aus:] *= np.linspace(1.0, 0.0, aus, dtype=np.float32)
    return ton


def _lesen(pfad: Path) -> np.ndarray | None:
    """Aufnahme beschnitten, oder None mit Warnung im Protokoll."""
    try:
        import soundfile as sf
        audio, rate = sf.read(str(pfad), dtype="float32", always_2d=True)
    # LibsndfileError ist ein RuntimeError
    except (OSError, RuntimeError, ValueError) as e:
        log.warning("Laut %s nicht lesbar: %s", pfad.name, e)
        return None
    audio = audio.mean(axis=1)
    if rate != qwen.SAMPLE_RATE or len(audio) > HOECHSTENS * rate or not np.isfinite(audio).all():
        log.warning("Laut %s passt nicht (%s Hz, %.1f s; erwartet %s Hz, höchstens %g s)",
                    pfad.name, rate, len(audio) / rate, qwen.SAMPLE_RATE, HOECHSTENS)
        return None
    ton = beschneiden(audio)
    if ton is None:
        log.warning("Laut %s ist still", pfad.name)
    return ton


def aufnahmen(stimme: str) -> dict[str, list[Path]]:
    """Laute der Stimme mit ihren Aufnahmen, leer ohne. Gelesen je Auftrag: Eine neue Datei gilt
    ab der nächsten Antwort."""
    gefunden: dict[str, list[Path]] = {}
    ordner = qwen.stimme_pfad(stimme).with_suffix("") / ORDNER
    for pfad in sorted(ordner.glob("*.wav")):
        treffer = DATEI.fullmatch(unicodedata.normalize("NFC", pfad.stem))
        if treffer:
            gefunden.setdefault(laut_name(treffer.group(1)), []).append(pfad)
    return gefunden


class Laute:
    """Wählt die Aufnahmen und merkt sich je Stimme und Laut die letzte."""

    def __init__(self):
        self._letzte: dict[tuple[str, str], Path] = {}

    def ton(self, stimme: str, name: str) -> np.ndarray | None:
        """Eine Aufnahme des Lauts, zufällig, aber nicht die letzte, solange es eine andere gibt.
        Eine unlesbare übergeht sie. None, wenn die Stimme den Laut nicht hat."""
        wahl = aufnahmen(stimme).get(name, [])
        random.shuffle(wahl)
        wahl.sort(key=lambda pfad: pfad == self._letzte.get((stimme, name)))
        for pfad in wahl:
            ton = _lesen(pfad)
            if ton is not None:
                self._letzte[stimme, name] = pfad
                return ton
        log.info("Laut [%s] fehlt bei der Stimme %s, er entfällt", name, stimme)
        return None


def fuellsatz_schneiden(audio: np.ndarray) -> np.ndarray | None:
    """Das Stück ohne FUELLSATZ am Ende, geschnitten in der Pause davor; None, wenn keine Lücke
    passt. Unter mehreren zählt die längste."""
    db = _pegel(audio)
    if not len(db):
        return None
    laut = np.flatnonzero(db > db.max() - FUELLSATZ_SCHWELLE_DB)
    beste = None
    for a, b in itertools.pairwise(laut):
        pause, rest = (b - a - 1) * RAHMEN, (laut[-1] - b + 1) * RAHMEN
        if (pause >= FUELLSATZ_PAUSE and FUELLSATZ_DAUER[0] <= rest <= FUELLSATZ_DAUER[1]
                and (beste is None or pause > beste[1])):
            beste = (a, pause)
    if beste is None:
        return None
    ende = (beste[0] + 1) * RAHMEN + min(0.1, beste[1] / 2)
    return qwen.ausklingen(audio[:int(ende * qwen.SAMPLE_RATE)])


def kurz_sprechen(erzeuge, satz: str) -> np.ndarray | None:
    """Einen kurzen Satzteil über erzeuge(text) rechnen (liefert Ton oder None), mit FUELLSATZ
    dahinter. None, wenn sich der Füllsatz nie sauber abschneiden ließ."""
    text = satz.rstrip()
    if text[-1:] not in tuple(".!?…"):
        text = text.rstrip(",;: ") + "."
    for _ in range(FUELLSATZ_VERSUCHE):
        audio = erzeuge(f"{text} {FUELLSATZ}")
        ton = fuellsatz_schneiden(audio) if audio is not None else None
        if ton is not None:
            return ton
    return None
