"""
qwen.py - Qwen3-TTS fuer vorlesen.sh (Textdatei -> WAV, 24 kHz mono)

Wird von vorlesen.sh aufgerufen und laeuft im venv .venv dieses Ordners
(mlx-audio, auf dem Mac über Metal, unter Linux über CUDA auf einer NVIDIA-Karte; unter
Windows über qwen_gguf.py mit llama.cpp und Vulkan).

Usage:
    .venv/bin/python werkzeuge/qwen.py [--voice NAME] [--stuecke ORDNER] [--zeiten DATEI.json]
        [--stimme-pruefen MASS] [--pruefbefehl PROGRAMM] EINGABE.txt AUSGABE.wav

Was passiert:
    - Stimme: Klon einer Referenzaufnahme stimmen/NAME.wav (gesprochener Text in
      NAME.txt), Default "erzaehler"; vorlesen.sh -l zeigt alle. Die Referenzen stammen aus
      dem VoiceDesign-Modell; Beschreibung und Rezept stehen in der README. Stimmen, die nicht
      ins Repo gehören, liegen in EIGENE_STIMMEN (siehe stimme_pfad).
      Klonen statt Beschreibung, weil VoiceDesign die Stimme je Textstueck neu
      wuerfelt und bei langen Texten Saetze ausliess (Test vom 23.10.2026).
    - Absaetze: Enthaelt der Text Leerzeilen, trennen sie die Absaetze und einfache
      Zeilenumbrueche werden zusammengezogen (pdftotext, hart umbrochene .txt).
      Ohne Leerzeilen ist jede Zeile ein Absatz (Ausgabe von hoerfassung.py).
    - Lange Absaetze werden an Satzenden in Stuecke bis MAX_CHARS geteilt, ueberlange
      Saetze hilfsweise an Semikolon, Komma oder Leerzeichen. Lange Stuecke erzeugt
      das Modell unzuverlaessig.
    - Pausen: PAUSE_CHUNK zwischen Stuecken eines Absatzes, PAUSE_PARAGRAPH nach
      jedem Absatz.
    - Kontrolle je Stueck: kein Audio oder Abbruch an der Token-Grenze (Modell findet
      kein Ende und erzeugt Rauschen) gilt als Fehlversuch; nach MAX_ATTEMPTS
      Fehlversuchen bricht der Lauf mit Exit 1 ab.
    - Nachlauf: Am Ende eines Stücks bricht das Modell den letzten Laut ab. Deshalb spricht es
      hinter jedem Stück das Füllwort NACHLAUF, und nachlauf_schneiden schneidet in der Pause
      davor. Passt das Muster nicht, ein neuer Versuch, nach NACHLAUF_VERSUCHE der Rückweg
      ohne Füllwort. Die letzten AUSKLANG Sekunden werden ausgeblendet. Nur hier, nicht im
      Sprechdienst: Dort zählt die Wartezeit bis zum ersten Ton.
    - Atem: Qwen atmet hoerbar ein, vor allem am Anfang jedes Stuecks. atem.py
      erkennt die Atemzuege (Modell Respiro-en) und senkt sie um 18 dB ab, ohne etwas
      herauszuschneiden. --keep-breath laesst den Atem unveraendert.
    - Prüfung fertiger Stücke, nur auf Wunsch: --stimme-pruefen vergleicht die Stimme jedes
      Stücks mit der Referenz, --pruefbefehl fragt ein eigenes Programm, etwa ob eine
      Spracherkennung die richtigen Wörter hört. Ein beanstandetes Stück entsteht bis zu
      PRUEF_VERSUCHE Mal neu (beste_fassung); hilft das nicht, bleibt die beste Fassung, und
      das Log nennt sie. Der Lauf bricht daran nicht ab.
    - Jedes Stueck wird sofort in die WAV geschrieben (kein Sammeln im Speicher).
    - Fortsetzen: Mit --stuecke ORDNER landet jedes fertige Stueck zusaetzlich als WAV
      in ORDNER, benannt nach Nummer und Pruefsumme. Die Pruefsumme deckt alles ab,
      was den Klang bestimmt: Stuecktext, Modell, Stimme, --keep-breath und Prüfung. Ein
      Neustart uebernimmt passende Stuecke und erzeugt nur die fehlenden; Dateien,
      die nicht mehr passen, werden geloescht. vorlesen.sh loescht den Ordner nach
      der fertigen MP3.
    - Zeitmarken: Mit --zeiten DATEI.json steht dort für jedes Stück, bei welchem Sample
      es beginnt und endet (ohne die Pause danach), dazu die Gesamtzahl der Samples.
      Das Tempo kennt qwen.py nicht; in Sekunden rechnet zeiten.py um, aufgerufen von
      vorlesen.sh nach der fertigen MP3. Daraus entstehen Videos mit dem gerade
      gesprochenen Text im Bild.
    - Das Modell laedt beim ersten Lauf nach ~/.cache/huggingface (rund 3 GB).
"""

import argparse
import contextlib
import contextvars
import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import soundfile as sf

SCRIPT_DIR = Path(__file__).resolve().parent
# MLX über CUDA übersetzt seine Kernel beim ersten Lauf und legt sie sonst im Temp-Ordner ab.
# Ohne festen Ordner dauerte der erste Satz nach jedem Neustart 83 s statt 7 s (RTX 2000 Ada,
# 30.11.2026). Gesetzt vor jedem Import von mlx; Dienst und vorlesen.sh laden dieses Modul zuerst
PTX_ORDNER = Path.home() / ".cache" / "stimmwerk" / "mlx-ptx"
if sys.platform.startswith("linux"):
    os.environ.setdefault("MLX_PTX_CACHE_DIR", str(PTX_ORDNER))
# Dekodieren in Teilen statt am Stück, nur unter Linux (synthesize_chunk)
IN_TEILEN = sys.platform.startswith("linux")
# Sekunden Ton je Block von synthesize_stream: 4 Codec-Frames zu 12,5 Hz. Erster Block nach
# 0,37 s statt eines ganzen Stücks nach rund 2 s (mlx-audio 0.6.12, Mac mini M4 Pro, 17.12.2026)
STREAM_INTERVAL = 0.32
# Unter Windows rechnet qwen_gguf.py (llama.cpp über Vulkan) statt mlx-audio
WINDOWS = sys.platform == "win32"
MODEL = "mlx-community/Qwen3-TTS-12Hz-1.7B-Base-8bit"
VOICES_DIR = SCRIPT_DIR.parent / "stimmen"
# Private Stimmen außerhalb des Repos, etwa der Klon einer realen Person mit deren Erlaubnis:
# Sie gehören nicht in ein öffentliches Repo. $STIMMWERK_STIMMEN, sonst der Ordner unter
# $XDG_CONFIG_HOME (Vorgabe ~/.config) wie sprechen.conf
EIGENE_STIMMEN = Path(
    os.environ.get("STIMMWERK_STIMMEN")
    or Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "stimmwerk" / "stimmen")
DEFAULT_VOICE = "erzaehler"
# Zusatzreferenzen einer Stimme für den Sprechdienst, freiwillig: <stimme>/<haltung>.wav und .txt
# neben <stimme>.wav. Jeder Satz setzt die Referenz fort, aus der er entsteht; mit nur einer
# Aufnahme beginnt jeder Satz mit derselben Melodie. Ein Stück mit Frage nimmt „fragend“, die
# übrigen gehen reihum durch HALTUNGEN_REIHUM (haltungen_waehlen). Hörproben vom 22.12.2026: Bei
# einer Stimme mit wenig Tonumfang stieg er um rund 1,5 Halbtöne, und der Wechsel klang blind
# natürlicher; bei einer mit viel Umfang brachte er nichts. Deshalb nur, wo die Dateien liegen.
# ERNST nimmt nur ein Satz, vor dem im Text [ernst] steht (laute.tonfall_teilen). Gemessen am
# 01.01.2027 mit kollegin-jung, je 16 Läufe: Umfang 8,0 statt 11,2 Halbtöne, Grundton 188 statt
# 202 Hz; reihum benutzt machte die Aufnahme die Stimme also flacher
ERNST = "ernst"
HALTUNGEN = ("fragend", "nachdenklich", "erzaehlend", ERNST)
HALTUNGEN_REIHUM = ("aufnahme", "erzaehlend", "nachdenklich")
MAX_CHARS = 450
PAUSE_CHUNK = 0.35
PAUSE_PARAGRAPH = 0.8
SAMPLE_RATE = 24000
# 12,5 Token je Sekunde Audio; gemessen rund 1 Token je Zeichen. Faktor 3 laesst
# langsames Sprechen zu und kappt ein Stueck, das kein Ende findet.
TOKENS_PER_CHAR = 3
MIN_TOKENS = 240
MAX_ATTEMPTS = 2
# Nachlauf: Am Ende eines Stücks bricht das Modell den letzten Laut ab. Von -15 dB auf -45 dB
# (bezogen auf das ganze Stück) fällt der Ton dort in 10 bis 40 ms, mitten im Text zwischen zwei
# Sätzen in 40 bis 100 ms (Stimme andacht, 12 und 14 Proben, 19.12.2026); der Betreiber hörte es
# als abgehackt. Deshalb spricht das Modell hinter jedem Stück ein Füllwort, und geschnitten wird
# in der Pause davor (160 bis 690 ms gemessen). Whisper fand in den geschnittenen Proben keinen
# Rest des Füllworts. Neu erzeugen statt nur ausblenden halbierte die harten Enden lediglich.
NACHLAUF = "Ja."
NACHLAUF_VERSUCHE = 3
# Pegel je 10 ms unter dieser Schwelle gilt als Pause.
NACHLAUF_STILLE_DB = -45.0
# Das Füllwort dauerte 180 bis 440 ms. Länger heißt: Es hängt an den letzten Wörtern des Satzes,
# ein Schnitt davor träfe Text.
NACHLAUF_WORT = (0.10, 0.50)
NACHLAUF_LUECKE = 0.12
# Geschnitten wird so weit hinter dem Satzende, höchstens in der Mitte der Pause.
NACHLAUF_SCHNITT = 0.15
# Die letzten 20 ms jedes Stücks auf null: kein Knacken, auch wenn der Rückweg ohne Nachlauf greift.
AUSKLANG = 0.02
# Temperatur beim Vertonen; ohne Angabe nimmt mlx-audio 0,9 aus dem Modell. Gemessen an 211 Stücken
# einer geklonten Stimme, je dreimal mit gleichem Startwert (26.12.2026): 30 statt 88 von 633 blieben
# ohne Nachlauf, je Stück 1,4 statt 1,8 Versuche. Unter 0,95 Stimmähnlichkeit lag keins statt fünf;
# für einen Beweis sind das zu wenige. In blinden Hörproben mit drei Stimmen klang 0,5 nie
# schlechter. Der Sprechdienst bleibt bei der Vorgabe des Modells, Windows ebenso: Dort ist nichts
# gemessen.
TEMPERATUR = 0.5
# So viele weitere Fassungen bekommt ein Stück, das eine Prüfung beanstandet.
PRUEF_VERSUCHE = 3
# Kürzere Stücke prüft --stimme-pruefen nicht: „Amen.“ (0,8 s) lag bei richtiger Stimme zwischen
# 0,917 und 0,940, 196 Stücke ab 1,5 s bis auf zwei bei 0,958 und mehr (Klon einer realen Stimme,
# 26.12.2026). Eins der beiden (0,931) war hörbar ein fremder Sprecher.
STIMME_AB_SEKUNDEN = 1.5
PRUEFBEFEHL_ZEITLIMIT = 120
CHUNK_FILE_RE = re.compile(r"^\d{5}_[0-9a-f]{16}\.wav(\.tmp)?$")

log = logging.getLogger("qwen")
# Ob das Protokoll den Wortlaut der Stücke nennen darf (zitat). Der Sprechdienst schaltet es für
# markierten Text aus anderen Programmen ab, etwa aus einer Mail
_OHNE_WORTLAUT = contextvars.ContextVar("ohne_wortlaut", default=False)


@contextlib.contextmanager
def ohne_wortlaut(an: bool = True):
    """In diesem Block (und Thread) nennt zitat mit an nur die Länge."""
    marke = _OHNE_WORTLAUT.set(an)
    try:
        yield
    finally:
        _OHNE_WORTLAUT.reset(marke)


def zitat(text: str, zeichen: int = 80) -> str:
    """Anfang von text für eine Protokollzeile; in ohne_wortlaut nur seine Länge."""
    return f"({len(text)} Zeichen)" if _OHNE_WORTLAUT.get() else text[:zeichen]


def read_paragraphs(text: str) -> list[str]:
    """Absaetze: Leerzeilen trennen, falls vorhanden; sonst jede Zeile ein Absatz."""
    if re.search(r"\n\s*\n", text):
        blocks = re.split(r"\n\s*\n", text)
        return [" ".join(b.split()) for b in blocks if b.strip()]
    return [" ".join(line.split()) for line in text.splitlines() if line.strip()]


def split_long(sentence: str) -> list[str]:
    """Satz ueber MAX_CHARS an Semikolon, Komma oder zuletzt am Leerzeichen teilen."""
    parts: list[str] = []
    rest = sentence
    while len(rest) > MAX_CHARS:
        window = rest[:MAX_CHARS]
        cut = max(window.rfind("; "), window.rfind(", "))
        if cut < MAX_CHARS // 3:
            cut = window.rfind(" ")
        if cut <= 0:
            cut = MAX_CHARS - 1
        parts.append(rest[:cut + 1].strip())
        rest = rest[cut + 1:].strip()
    if rest:
        parts.append(rest)
    return parts


def split_paragraph(paragraph: str) -> list[str]:
    """Absatz an Satzenden in Stuecke bis MAX_CHARS teilen."""
    sentences = []
    for sentence in re.split(r"(?<=[.!?:])\s+", paragraph.strip()):
        sentences.extend(split_long(sentence) if len(sentence) > MAX_CHARS else [sentence])
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        if current and len(current) + len(sentence) + 1 > MAX_CHARS:
            chunks.append(current)
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    if current:
        chunks.append(current)
    return chunks


def modell_laden():
    """Das Modell des Rechenwegs dieser Plattform laden.

    Import erst hier: mlx-audio braucht einige Sekunden, qwen_gguf lädt DLLs und ONNX Runtime;
    für --help und die Tests ohne Modell ist beides unnötig."""
    if WINDOWS:
        import qwen_gguf
        return qwen_gguf.modell_laden()
    from mlx_audio.tts.utils import load_model
    return load_model(MODEL)


_DOPPELT_GEMELDET: set[str] = set()


def stimme_pfad(stimme: str) -> Path:
    """WAV der Stimme: zuerst stimmen/ im Repo, dann EIGENE_STIMMEN. Die TXT liegt daneben.

    Gibt es den Namen in beiden Ordnern, gilt stimmen/ und das Log warnt einmal je Name (der
    Dienst fragt je Satz). Fehlt er in beiden, kommt der Pfad in stimmen/ zurück; der Aufrufer
    meldet dann die fehlende Datei."""
    im_repo = VOICES_DIR / f"{stimme}.wav"
    eigen = EIGENE_STIMMEN / f"{stimme}.wav"
    if im_repo.is_file():
        if eigen.is_file() and stimme not in _DOPPELT_GEMELDET:
            _DOPPELT_GEMELDET.add(stimme)
            log.warning("Stimme %s liegt in %s und %s; es gilt stimmen/", stimme, VOICES_DIR,
                        EIGENE_STIMMEN)
        return im_repo
    return eigen if eigen.is_file() else im_repo


def stimmen() -> list[str]:
    """Namen aller Stimmen aus stimmen/ und EIGENE_STIMMEN, sortiert und ohne Doppelte.
    Ein fehlender privater Ordner ist kein Fehler."""
    return sorted({f.stem for ordner in (VOICES_DIR, EIGENE_STIMMEN) for f in ordner.glob("*.wav")})


def referenz_laden(model, stimme: str):
    """Referenz der Stimme (stimme_pfad) für synthesize_chunk: (ref_audio, ref_text).

    Unter Windows ist ref_audio der Stimmanker von qwen_gguf (Codes und Sprechervektor)."""
    wav = stimme_pfad(stimme)
    ref_text = wav.with_suffix(".txt").read_text(encoding="utf-8").strip()
    return _referenz(model, wav, ref_text), ref_text


def _referenz(model, wav: Path, ref_text: str):
    if WINDOWS:
        import qwen_gguf
        return qwen_gguf.referenz_laden(model, wav, ref_text)
    from mlx_audio.utils import load_audio
    return load_audio(str(wav), sample_rate=SAMPLE_RATE)


def haltungen_laden(model, stimme: str) -> dict[str, tuple]:
    """Zusatzreferenzen der Stimme (HALTUNGEN) wie referenz_laden: {haltung: (ref_audio,
    ref_text)}, nur die vorhandenen. Sie liegen im Ordner <stimme> neben stimme_pfad; fehlt er,
    ist das Ergebnis leer, und die Stimme spricht mit einer Aufnahme. Eine WAV ohne TXT fehlt
    mit Warnung im Log."""
    ordner = stimme_pfad(stimme).with_suffix("")
    gefunden: dict[str, tuple] = {}
    for haltung in HALTUNGEN:
        wav = ordner / f"{haltung}.wav"
        if not wav.is_file():
            continue
        try:
            ref_text = wav.with_suffix(".txt").read_text(encoding="utf-8").strip()
        except OSError as e:
            log.warning("Haltung %s der Stimme %s ohne Text, bleibt weg: %s", haltung, stimme, e)
            continue
        gefunden[haltung] = (_referenz(model, wav, ref_text), ref_text)
    return gefunden


def haltungen_waehlen(stuecke: list[str], vorhanden) -> list[str]:
    """Haltung je Stück: "fragend" für ein Stück mit Frage, die übrigen reihum durch
    HALTUNGEN_REIHUM, gezählt nur über diese. "aufnahme" ist die Aufnahme der Stimme selbst;
    was in vorhanden fehlt, wird übersprungen. Ohne Zusatzreferenzen überall "aufnahme"."""
    reihum = [h for h in HALTUNGEN_REIHUM if h == "aufnahme" or h in vorhanden]
    wahl, n = [], 0
    for stueck in stuecke:
        if "?" in stueck and "fragend" in vorhanden:
            wahl.append("fragend")
        else:
            wahl.append(reihum[n % len(reihum)])
            n += 1
    return wahl


def modell_kennung() -> str:
    """Modell samt Revision; trennt die Stücke der Rechenwege in sound_key."""
    if WINDOWS:
        import qwen_gguf
        return f"{qwen_gguf.MODEL}@{qwen_gguf.MODEL_REVISION}"
    return MODEL


def synthesize_chunk(model, chunk: str, ref_audio, ref_text: str,
                     abbruch=None, temperatur: float | None = None) -> np.ndarray | None:
    """Ein Stueck erzeugen; None bei leerem Ergebnis oder Abbruch an der Token-Grenze.

    temperatur gilt nur für mlx-audio; None lässt die Vorgabe des Modells.

    Unter Linux (CUDA) dekodiert mlx-audio das Stück in Teilen (stream=True), und der Speicher
    wird danach geleert: Am Stück dekodiert brauchte ein Satz von 145 Zeichen 7,4 GB statt
    4,3 GB, und vorlesen.sh lief auf einer Karte mit 16 GB nach 30 bis 100 Stücken in
    „out of memory“ (30.11.2026). Auf dem Mac bleibt es beim Dekodieren am Stück.

    Unter Windows rechnet qwen_gguf; Fehler des Rechenwegs werden dort geworfen, nicht zu None.
    abbruch (threading.Event) beendet die Erzeugung dort nach dem laufenden Schritt."""
    max_tokens = max(MIN_TOKENS, len(chunk) * TOKENS_PER_CHAR)
    if WINDOWS:
        import qwen_gguf
        ton, schritte = qwen_gguf.erzeugen(model, chunk, ref_audio, max_tokens, abbruch)
        if ton is None:
            log.warning("Kein Audio für Stück: %s", zitat(chunk))
            return None
        if schritte >= max_tokens:
            log.warning("Token-Grenze erreicht (%d), Stück vermutlich entgleist: %s",
                        max_tokens, zitat(chunk))
            return None
        return np.clip(np.asarray(ton, dtype=np.float32), -1.0, 1.0)
    audio: list[np.ndarray] = []
    tokens = 0
    weitere = {} if temperatur is None else {"temperature": temperatur}
    for result in model.generate(text=chunk, lang_code="german", max_tokens=max_tokens,
                                 ref_audio=ref_audio, ref_text=ref_text, stream=IN_TEILEN,
                                 **weitere):
        audio.append(np.array(result.audio, dtype=np.float32))
        tokens += result.token_count
    if IN_TEILEN:
        import mlx.core as mx
        mx.clear_cache()
    if not audio:
        log.warning("Kein Audio für Stück: %s", zitat(chunk))
        return None
    if tokens >= max_tokens:
        log.warning("Token-Grenze erreicht (%d), Stück vermutlich entgleist: %s", max_tokens,
                    zitat(chunk))
        return None
    # Kappen vor PCM_16: Werte ueber 1.0 wuerden sonst als Knacken umschlagen
    return np.clip(np.concatenate(audio), -1.0, 1.0)


def synthesize_stream(model, chunk: str, ref_audio, ref_text: str):
    """Ein Stück in Blöcken zu rund STREAM_INTERVAL Sekunden Ton, jeder, sobald er fertig ist.

    Für den Sprechdienst auf dem MLX-Weg, erst ab mlx-audio 0.6.4: Davor dekodiert mlx-audio den
    ersten Block ohne die Referenz der Stimme, und die erste halbe Sekunde klingt anders
    (mlx-audio #1067). Jeder Block ist ein eigenes Array, auf -1 bis 1 gekappt. Das Ende gilt am
    Ende des Generators, nicht an is_final_chunk, das fehlt, wenn das Ende genau auf eine
    Blockgrenze fällt (mlx-audio #1324). An der Token-Grenze steht nur eine Warnung im
    Protokoll, denn die Blöcke sind dann schon unterwegs; ein entgleistes Stück bricht der
    Aufrufer vorher ab. Wer vorzeitig aufhört, schließt den Generator (close), dann räumt auch
    mlx-audio auf."""
    max_tokens = max(MIN_TOKENS, len(chunk) * TOKENS_PER_CHAR)
    tokens = 0
    erzeuger = model.generate(text=chunk, lang_code="german", max_tokens=max_tokens,
                              ref_audio=ref_audio, ref_text=ref_text, stream=True,
                              streaming_interval=STREAM_INTERVAL)
    try:
        for result in erzeuger:
            tokens += result.token_count
            block = np.clip(np.array(result.audio, dtype=np.float32), -1.0, 1.0)
            if len(block):
                yield block
    finally:
        erzeuger.close()
        if IN_TEILEN:
            import mlx.core as mx
            mx.clear_cache()
    if tokens >= max_tokens:
        log.warning("Token-Grenze erreicht (%d), Stück vermutlich entgleist: %s", max_tokens,
                    zitat(chunk))


def pegel(audio: np.ndarray) -> np.ndarray:
    """Pegel je 10 ms in dB, bezogen auf den mittleren Pegel (RMS) des ganzen Stücks."""
    fenster = SAMPLE_RATE // 100
    n = len(audio) // fenster
    if n == 0:
        return np.zeros(0)
    teile = audio[:n * fenster].reshape(n, fenster)
    rms = np.sqrt(np.mean(np.square(teile), axis=1)) + 1e-9
    gesamt = float(np.sqrt(np.mean(np.square(audio)))) + 1e-9
    return 20 * np.log10(rms / gesamt)


def nachlauf_schneiden(audio: np.ndarray) -> np.ndarray | None:
    """Das Stück ohne das Füllwort am Ende, geschnitten in der Pause davor; None, wenn das
    Muster nicht passt (Füllwort zu kurz, zu lang oder ohne Pause davor).

    Von hinten: Stille, Füllwort, Pause, dann das Ende des eigentlichen Textes."""
    p = pegel(audio)
    still = p < NACHLAUF_STILLE_DB
    i = len(p) - 1
    while i >= 0 and still[i]:
        i -= 1
    wort_ende = i
    while i >= 0 and not still[i]:
        i -= 1
    wort_anfang = i + 1
    while i >= 0 and still[i]:
        i -= 1
    luecke_anfang = i + 1
    wort = (wort_ende - wort_anfang + 1) / 100
    luecke = (wort_anfang - luecke_anfang) / 100
    if i < 0 or not NACHLAUF_WORT[0] <= wort <= NACHLAUF_WORT[1] or luecke < NACHLAUF_LUECKE:
        return None
    schnitt = luecke_anfang / 100 + min(NACHLAUF_SCHNITT, luecke / 2)
    return audio[:int(schnitt * SAMPLE_RATE)]


def stueck_erzeugen(erzeuge, chunk: str, versuche: int = MAX_ATTEMPTS,
                    nachlauf_versuche: int = NACHLAUF_VERSUCHE) -> tuple[np.ndarray | None, bool]:
    """Ein Stück über erzeuge(text) (liefert Audio oder None), dazu ob der Rückweg ohne
    Nachlauf griff.

    Erst mit Füllwort, bis zu nachlauf_versuche Mal, bis sich das Füllwort sauber abschneiden
    lässt. Sonst wie früher ohne Füllwort; ein Fehlversuch (None) zählt dort gegen versuche.
    Liefert None nur, wenn auch das kein Audio brachte."""
    for _ in range(nachlauf_versuche):
        audio = erzeuge(f"{chunk} {NACHLAUF}")
        if audio is not None:
            geschnitten = nachlauf_schneiden(audio)
            if geschnitten is not None:
                return geschnitten, False
    for _ in range(versuche):
        audio = erzeuge(chunk)
        if audio is not None:
            return audio, True
    return None, True


def stimmvektor(model, audio: np.ndarray) -> np.ndarray:
    """Merkmale des Sprechers auf Länge 1, aus dem Encoder, mit dem das Modell die Referenz
    liest. Das Skalarprodukt zweier Vektoren ist ihre Ähnlichkeit."""
    import mlx.core as mx
    v = np.array(model.extract_speaker_embedding(mx.array(audio)), dtype=np.float64).ravel()
    return v / np.linalg.norm(v)


def stimmen_mitte(model) -> np.ndarray:
    """Mittel der Vektoren aller mitgelieferten Stimmen: was sie gemeinsam haben. Ohne diesen
    Anteil liegen verschiedene Sprecher weiter auseinander als im Skalarprodukt von stimmvektor."""
    return np.mean([stimmvektor(model, np.array(referenz_laden(model, wav.stem)[0]))
                    for wav in sorted(VOICES_DIR.glob("*.wav"))], axis=0)


def befehl_fragen(befehl: str, audio: np.ndarray, chunk: str) -> bool | None:
    """Das eigene Prüfprogramm fragen: befehl STUECK.wav TEXT.txt. True bei Exit 0 (in Ordnung),
    False bei 1 (beanstandet), None, wenn es nicht prüfen konnte."""
    with tempfile.TemporaryDirectory(prefix="stimmwerk-pruefen-") as ordner:
        wav, text = Path(ordner) / "stueck.wav", Path(ordner) / "text.txt"
        sf.write(wav, audio, SAMPLE_RATE, subtype="PCM_16")
        text.write_text(chunk, encoding="utf-8")
        try:
            lauf = subprocess.run([befehl, str(wav), str(text)], stdin=subprocess.DEVNULL,
                                  capture_output=True, timeout=PRUEFBEFEHL_ZEITLIMIT)
        except (OSError, subprocess.TimeoutExpired) as e:
            log.warning("Prüfbefehl scheiterte: %s", e)
            return None
    if lauf.returncode in (0, 1):
        return lauf.returncode == 0
    log.warning("Prüfbefehl endete mit %d: %s", lauf.returncode,
                lauf.stderr.decode("utf-8", "replace").strip()[-300:])
    return None


def beste_fassung(erzeuge, pruefe, versuche: int = PRUEF_VERSUCHE):
    """Eine Fassung aus erzeuge(), an der pruefe nichts beanstandet: (Fassung, Mängel, Anzahl).

    pruefe(fassung) liefert (Mängel, Rang). Bleiben nach versuche weiteren Fassungen Mängel,
    gewinnt der höchste Rang. Die Fassung ist None, wenn schon die erste kein Audio brachte;
    scheitert erst eine weitere, bleibt es bei der besten bisherigen."""
    beste, maengel, bester_rang = None, [], None
    n = 0
    while n <= versuche:
        fassung = erzeuge()
        if fassung is None:
            break
        n += 1
        neue_maengel, rang = pruefe(fassung)
        if bester_rang is None or rang > bester_rang:
            beste, maengel, bester_rang = fassung, neue_maengel, rang
        if not neue_maengel:
            break
    return beste, maengel, n


def ausklingen(audio: np.ndarray) -> np.ndarray:
    """Die letzten AUSKLANG Sekunden linear auf null; ein schon leises Ende ändert sich kaum."""
    n = min(len(audio), int(AUSKLANG * SAMPLE_RATE))
    if n == 0:
        return audio
    audio = audio.copy()
    audio[-n:] *= np.linspace(1.0, 0.0, n, dtype=np.float32)
    return audio


def sound_key(ref_audio_path: Path, ref_text: str, keep_breath: bool,
              nachlauf: bool = True, pruefung: str = "") -> str:
    """Pruefsumme ueber alles ausser dem Text, was den Klang eines Stuecks bestimmt.

    Nachlauf und TEMPERATUR gehören dazu, beide gelten nur beim Vertonen. Der Sprechdienst rechnet
    ohne sie und fragt mit nachlauf=False; sein Vorrat behält so die Schlüssel von vorher.
    pruefung nennt die eingeschalteten Prüfungen: Ein Lauf mit ihnen übernimmt keine Stücke, die
    ohne sie entstanden sind."""
    teile = [modell_kennung().encode(), ref_audio_path.read_bytes(), ref_text.encode(),
             b"keep-breath" if keep_breath else b"breath-attenuated"]
    if nachlauf:
        teile.append(f"nachlauf:{NACHLAUF}".encode())
        if not WINDOWS:
            teile.append(f"temperatur:{TEMPERATUR}".encode())
    if pruefung:
        teile.append(f"pruefung:{pruefung}".encode())
    h = hashlib.sha256()
    for part in teile:
        h.update(hashlib.sha256(part).digest())
    return h.hexdigest()


def chunk_file(number: int, chunk: str, key: str) -> str:
    digest = hashlib.sha256(f"{key}\n{chunk}".encode()).hexdigest()[:16]
    return f"{number:05d}_{digest}.wav"


def save_chunk(path: Path, audio: np.ndarray) -> None:
    """Erst unter .tmp schreiben, dann umbenennen: Ein Abbruch beim Schreiben hinterlaesst
    sonst eine halbe WAV, die beim Neustart als fertig gaelte."""
    tmp = path.with_name(path.name + ".tmp")
    sf.write(tmp, audio, SAMPLE_RATE, subtype="PCM_16", format="WAV")
    os.replace(tmp, path)


def main() -> int:
    parser = argparse.ArgumentParser(description="Qwen3-TTS: Textdatei -> WAV (Stimmklon)")
    parser.add_argument("--voice", default=DEFAULT_VOICE,
                        help=f"Stimme aus stimmen/ oder {EIGENE_STIMMEN} (Default: {DEFAULT_VOICE})")
    parser.add_argument("--keep-breath", action="store_true",
                        help="Atemgeraeusche nicht absenken")
    parser.add_argument("--stuecke", type=Path, metavar="ORDNER",
                        help="fertige Stuecke hier ablegen und beim Neustart uebernehmen")
    parser.add_argument("--zeiten", type=Path, metavar="DATEI",
                        help="Beginn und Ende jedes Stücks in Samples als JSON schreiben")
    parser.add_argument("--stimme-pruefen", type=float, metavar="MASS",
                        help="Stücke neu erzeugen, deren Stimme der Referenz weniger ähnelt "
                             "(0 bis 1, etwa 0.95; nicht unter Windows)")
    parser.add_argument("--pruefbefehl", metavar="PROGRAMM",
                        help="Programm, das je Stück mit WAV und Textdatei aufgerufen wird: "
                             "Exit 0 in Ordnung, 1 neu erzeugen, sonst nicht geprüft")
    parser.add_argument("input", type=Path, help="Textdatei (UTF-8)")
    parser.add_argument("output", type=Path, help="Ausgabe-WAV")
    args = parser.parse_args()

    # Root auf WARNING: sonst meldet httpx jede Modell-Anfrage an Hugging Face
    logging.basicConfig(stream=sys.stderr, level=logging.WARNING, format="%(message)s")
    log.setLevel(logging.INFO)

    if args.stimme_pruefen is not None:
        if WINDOWS:
            log.error("--stimme-pruefen gibt es unter Windows nicht")
            return 1
        if not 0 < args.stimme_pruefen < 1:
            log.error("--stimme-pruefen braucht einen Wert zwischen 0 und 1")
            return 1
    if args.pruefbefehl and not shutil.which(args.pruefbefehl):
        log.error("Prüfbefehl fehlt oder ist nicht ausführbar: %s", args.pruefbefehl)
        return 1

    ref_audio_path = stimme_pfad(args.voice)
    ref_text_path = ref_audio_path.with_suffix(".txt")
    if not ref_audio_path.is_file():
        log.error("Unbekannte Stimme: %s (vorhanden: %s)", args.voice, ", ".join(stimmen()))
        return 1
    for path in (args.input, ref_text_path):
        if not path.is_file():
            log.error("Datei fehlt: %s", path)
            return 1

    paragraphs = read_paragraphs(args.input.read_text(encoding="utf-8"))
    if not paragraphs:
        log.error("Kein Text in %s", args.input)
        return 1
    # Je Stueck: Text und ob es einen Absatz abschliesst (laengere Pause danach)
    plan = [(chunk, i == len(pc) - 1)
            for pc in (split_paragraph(p) for p in paragraphs) for i, chunk in enumerate(pc)]
    total = len(plan)
    ref_text = ref_text_path.read_text(encoding="utf-8").strip()

    files: list[Path | None] = [None] * total
    if args.stuecke:
        args.stuecke.mkdir(parents=True, exist_ok=True)
        pruefung = (f"{args.stimme_pruefen or ''}|{args.pruefbefehl or ''}"
                    if args.stimme_pruefen or args.pruefbefehl else "")
        key = sound_key(ref_audio_path, ref_text, args.keep_breath, pruefung=pruefung)
        files = [args.stuecke / chunk_file(n, chunk, key) for n, (chunk, _) in enumerate(plan, 1)]
        wanted = {f.name for f in files if f}
        for old in args.stuecke.iterdir():
            if CHUNK_FILE_RE.match(old.name) and old.name not in wanted:
                old.unlink()
        cached = sum(1 for f in files if f and f.is_file())
        if cached:
            log.info("Fortsetzung: %d von %d Stücken liegen schon in %s", cached, total, args.stuecke)
    missing = [f is None or not f.is_file() for f in files]

    model = ref_audio = attenuate = None
    if any(missing):
        if not args.keep_breath:
            from atem import attenuate

        model = modell_laden()
        ref_audio, ref_text = referenz_laden(model, args.voice)
    ref_vektor = (stimmvektor(model, np.array(ref_audio))
                  if args.stimme_pruefen and model is not None else None)
    ungeprueft = 0

    def fassung_erzeugen(chunk: str):
        """Ein fertiges Stück samt Atem und Ausklang: (Audio, ohne Nachlauf, Atemzüge)."""
        audio, ohne = stueck_erzeugen(
            lambda text: synthesize_chunk(model, text, ref_audio, ref_text,
                                          temperatur=TEMPERATUR), chunk)
        if audio is None:
            return None
        atemzuege = 0
        if attenuate is not None:
            audio, atemzuege = attenuate(audio, SAMPLE_RATE)
        return ausklingen(audio), ohne, atemzuege

    def fassung_pruefen(chunk: str, fassung) -> tuple[list[str], tuple]:
        """Mängel und Rang: zuerst zählt die richtige Stimme, dann der Prüfbefehl."""
        nonlocal ungeprueft
        audio, maengel, aehnlich, stimme_gut, befehl_gut = fassung[0], [], 1.0, True, True
        if ref_vektor is not None and len(audio) >= STIMME_AB_SEKUNDEN * SAMPLE_RATE:
            aehnlich = float(stimmvektor(model, audio) @ ref_vektor)
            stimme_gut = aehnlich >= args.stimme_pruefen
            if not stimme_gut:
                maengel.append(f"Stimme {aehnlich:.3f}")
        if args.pruefbefehl:
            antwort = befehl_fragen(args.pruefbefehl, audio, chunk)
            ungeprueft += antwort is None
            befehl_gut = antwort is not False
            if not befehl_gut:
                maengel.append("Prüfbefehl")
        return maengel, (stimme_gut, befehl_gut, aehnlich)

    pause_chunk = np.zeros(int(SAMPLE_RATE * PAUSE_CHUNK), dtype=np.float32)
    pause_paragraph = np.zeros(int(SAMPLE_RATE * PAUSE_PARAGRAPH), dtype=np.float32)

    resume_hint = (f"Fertige Stücke bleiben in {args.stuecke}; derselbe Aufruf setzt dort fort."
                   if args.stuecke else "")
    samples = 0
    breaths = 0
    ohne_nachlauf = 0
    ersetzt = auffaellig = 0
    n = 0
    zeiten: list[dict] = []
    start = time.time()
    try:
        with sf.SoundFile(args.output, "w", SAMPLE_RATE, 1, subtype="PCM_16") as out:
            for n, ((chunk, ends_paragraph), path, todo) in enumerate(
                    zip(plan, files, missing, strict=True), 1):
                if not todo:
                    audio, _ = sf.read(path, dtype="float32")
                else:
                    fassung, maengel, anzahl = beste_fassung(
                        lambda c=chunk: fassung_erzeugen(c),
                        lambda f, c=chunk: fassung_pruefen(c, f))
                    if fassung is None:
                        log.error("Stück %d/%d nach %d Versuchen fehlgeschlagen, Abbruch. %s",
                                  n, total, NACHLAUF_VERSUCHE + MAX_ATTEMPTS, resume_hint)
                        return 1
                    audio, ohne, k = fassung
                    ohne_nachlauf += ohne
                    breaths += k
                    ersetzt += anzahl > 1 and not maengel
                    auffaellig += bool(maengel)
                    if maengel:
                        log.warning("Auffällig nach %d Fassungen, die beste bleibt: Stück %d/%d (%s)",
                                    anzahl, n, total, ", ".join(maengel))
                    elif anzahl > 1:
                        log.info("Fassung %d übernommen: Stück %d/%d", anzahl, n, total)
                    if path:
                        save_chunk(path, audio)
                    log.info("Stück %d/%d (%.0f s)", n, total, time.time() - start)
                pause = pause_paragraph if ends_paragraph else pause_chunk
                zeiten.append({"text": chunk, "absatzende": ends_paragraph,
                               "beginn": samples, "ende": samples + len(audio)})
                out.write(audio)
                out.write(pause)
                samples += len(audio) + len(pause)
    except KeyboardInterrupt:
        if args.stuecke:
            ready = sum(1 for f in files if f and f.is_file())
            log.info("Abgebrochen, %d von %d Stücken sind fertig. %s", ready, total, resume_hint)
        else:
            log.info("Abgebrochen bei Stück %d/%d.", max(n, 1), total)
        return 130

    if args.zeiten:
        # Erst nach dem letzten Stück: Ein abgebrochener Lauf hinterlässt keine Zeitmarken,
        # die zu einer halben WAV gehören.
        tmp = args.zeiten.with_name(args.zeiten.name + ".tmp")
        tmp.write_text(json.dumps({"abtastrate": SAMPLE_RATE, "gesamt": samples, "stuecke": zeiten},
                                  ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, args.zeiten)

    reused = total - sum(missing)
    summary = [f"Audio {samples / SAMPLE_RATE:.0f} s", f"Rechenzeit {time.time() - start:.0f} s"]
    if reused < total:
        summary.append("Atem unverändert" if args.keep_breath else f"{breaths} Atemzüge abgesenkt")
        summary.append(f"{ohne_nachlauf} Stücke ohne Nachlauf")
        if args.stimme_pruefen or args.pruefbefehl:
            summary.append(f"nach Prüfung {ersetzt} Stücke ersetzt, {auffaellig} weiter auffällig")
        if ungeprueft:
            summary.append(f"Prüfbefehl {ungeprueft} Mal gescheitert")
    if reused:
        summary.append(f"{reused} Stücke übernommen")
    log.info(", ".join(summary))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
