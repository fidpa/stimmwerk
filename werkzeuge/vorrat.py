"""
vorrat.py - Vorrat vertonter fester Ansagen für den Sprechdienst

Rückfragen, Freigaben und Abbrüche sagt das Hook-Skript mit wenigen festen Sätzen an, etwa
„Claude wartet auf deine Freigabe für einen Befehl:“. Der Dienst rechnet einen solchen Satz
einmal, prüft ihn und legt ihn hier ab; danach spielt er ihn ohne Rechnen. Welcher Teil eines
Auftrags fest ist, sagt der Aufrufer (Feld fest, sprechdienst.py --fest).

Der Schlüssel einer Aufnahme enthält alles, was ihren Klang bestimmt, außer der Lautstärke: die
wirkt erst im Player. Eine neue Stimme, ein anderes Tempo oder ein Update von mlx-audio ergibt
also neue Aufnahmen. Eine Aufnahme wird nach VORRAT_ALTER neu gerechnet, auch wenn sie oft
klingt: Qwen3-TTS zieht seine Ausgabe zufällig, und eine missratene Fassung soll nicht für
immer bleiben. Wer sie früher loswerden will, löscht sie (claude_sprechen.py vorrat).

Ablage: WAV mit 32-Bit-Float, damit der Ton aus dem Vorrat derselbe ist wie der frisch
gerechnete; Datei 600, Ordner 700. Liegt der Schalter VORRAT_AUS, gilt der Vorrat als leer.
Unter Windows ist er aus: Der Dienst liefert dort nur, und mlx-audio fehlt.
"""

import functools
import hashlib
import logging
import os
import sys
import time
from importlib import metadata
from pathlib import Path

import numpy as np
import qwen

log = logging.getLogger("sprechdienst")

# Erhöhen, wenn sich ändert, wie eine Aufnahme entsteht, ohne dass der Schlüssel es sieht
FORMAT = "1"
VORRAT_ALTER = 30 * 24 * 3600  # Sekunden ab dem Ablegen; gesetzt, nicht gemessen
TMP_ALTER = 3600  # Sekunden; eine liegen gebliebene .tmp eines abgebrochenen Schreibens
VORRAT_AUS = "vorrat-aus"  # Schalter neben LETZTE_PCM des Dienstes, wie im Hook-Skript
LETZTE = "letzte"  # Schlüssel der zuletzt gespielten oder abgelegten Aufnahme

# Prüfung vor dem Ablegen (pruefen). Gemessen am 07.12.2026 mit kollegin, Tempo 1.0, lauter 8,
# Atem abgesenkt: 25 feste Sätze und Freigabe-Anfänge je zweimal, 50 Aufnahmen.
# - Sekunden je Zeichen 0,054 bis 0,084; das Band lässt rund die Hälfte Spielraum und fängt nur
#   grobe Entgleisungen
# - Stille vor dem ersten Laut 0,16 bis 0,8 s, im Median 0,46 s
# - 11 von 50 endeten ohne Stille, mitten im Laut (mlx-audio 0.6.1); ihre letzten 40 ms lagen 4
#   bis 19 dB unter dem Sprachpegel, bei allen übrigen 21 dB und mehr
S_JE_ZEICHEN_MIN = 0.035
S_JE_ZEICHEN_MAX = 0.13
ANFANG_STILL_MAX = 1.5  # Sekunden Stille vor dem ersten Laut
ENDE_ABSTAND_MIN = 20.0  # dB, um die die letzten 40 ms unter dem Sprachpegel liegen müssen
# Stille vor dem ersten Laut, die eine Aufnahme im Vorrat behält; der Rest kostete bei jeder
# Ansage Zeit. Ein Rest bleibt, damit ein Ausgabegerät, das erst aufwacht, kein Wort verschluckt
# (gesetzt, nicht gemessen)
ANFANG_BEHALTEN = 0.15
RAHMEN = 0.02  # Sekunden je Rahmen der Pegelmessung


@functools.lru_cache(maxsize=1)
def rechenweg() -> str:
    """Version von mlx-audio: Ein Update ändert den Klang, etwa die Satzenden. Gelesen einmal
    je Prozess, wie der Dienst auch das geladene mlx-audio bis zu seinem Neustart behält."""
    try:
        return "mlx-audio " + metadata.version("mlx-audio")
    except metadata.PackageNotFoundError:
        return ""


def schluessel(text: str, stimme: str, tempo: float, lauter: float, mit_atem: bool,
               tempo_weg: str, atem_kennung: str) -> str:
    """Prüfsumme über alles, was den Klang einer Aufnahme bestimmt. qwen.sound_key hasht Modell,
    WAV und Text der Stimme bei jedem Aufruf; eine ersetzte Stimme gibt so neue Aufnahmen.
    tempo_weg: ffmpeg, wsola oder ohne; atem_kennung: Stand der Atemerkennung, wenn abgesenkt."""
    wav = qwen.VOICES_DIR / f"{stimme}.wav"
    ref_text = (qwen.VOICES_DIR / f"{stimme}.txt").read_text(encoding="utf-8").strip()
    teile = (FORMAT, qwen.sound_key(wav, ref_text, mit_atem), rechenweg(),
             "" if mit_atem else atem_kennung, f"{tempo:.2f}", f"{lauter:.1f}", tempo_weg, text)
    return hashlib.sha256("\n".join(teile).encode("utf-8")).hexdigest()


def _pegel(audio: np.ndarray) -> tuple[float, int] | None:
    """Sprachpegel in dB (Median der Rahmen bis 30 dB unter dem lautesten) und die Probe, an der
    der erste Rahmen bis 25 dB darunter beginnt; None bei weniger als drei Rahmen."""
    rahmen = int(RAHMEN * qwen.SAMPLE_RATE)
    n = len(audio) // rahmen
    if n < 3:
        return None
    rms = np.sqrt((audio[:n * rahmen].reshape(n, rahmen).astype(np.float64) ** 2).mean(axis=1))
    db = 20 * np.log10(rms + 1e-12)
    sprache = float(np.median(db[db > db.max() - 30]))
    return sprache, int(np.flatnonzero(db > sprache - 25)[0]) * rahmen


def pruefen(audio: np.ndarray, text: str, tempo: float) -> str:
    """Grund, warum eine Aufnahme nicht in den Vorrat darf; leer, wenn sie taugt. audio ist der
    nachbearbeitete Ton ohne angehängte Pause. Erkennt eine Aufnahme, die viel zu lang oder zu
    kurz für ihren Text ist (entgleist, verschluckt), lange Stille am Anfang und ein Ende, das
    mitten im Laut abbricht. Feine Fehler wie eine falsche Betonung erkennt sie nicht."""
    if not len(audio) or not text:
        return "leer"
    dauer = len(audio) / qwen.SAMPLE_RATE
    if not S_JE_ZEICHEN_MIN <= dauer * tempo / len(text) <= S_JE_ZEICHEN_MAX:
        return f"Dauer {dauer:.2f} s für {len(text)} Zeichen"
    pegel = _pegel(audio)
    if pegel is None:
        return "zu kurz"
    sprache, beginn = pegel
    if beginn / qwen.SAMPLE_RATE > ANFANG_STILL_MAX:
        return "lange Stille am Anfang"
    ende = audio[-int(0.04 * qwen.SAMPLE_RATE):].astype(np.float64)
    ende_db = 20 * np.log10(np.sqrt((ende ** 2).mean()) + 1e-12)
    if sprache - ende_db < ENDE_ABSTAND_MIN:
        return f"Ende nur {sprache - ende_db:.0f} dB unter dem Sprachpegel"
    return ""


def zuschneiden(audio: np.ndarray) -> np.ndarray:
    """Stille vor dem ersten Laut auf ANFANG_BEHALTEN kürzen."""
    pegel = _pegel(audio)
    if pegel is None:
        return audio
    weg = pegel[1] - int(ANFANG_BEHALTEN * qwen.SAMPLE_RATE)
    return audio[weg:] if weg > 0 else audio


class Vorrat:
    """Ablage in ordner; schalter ist die Datei VORRAT_AUS."""

    def __init__(self, ordner: Path, schalter: Path):
        self.ordner = ordner
        self.schalter = schalter

    def an(self) -> bool:
        return sys.platform != "win32" and not self.schalter.exists()

    def _pfad(self, kennung: str) -> Path:
        return self.ordner / f"{kennung[:32]}.wav"

    def ton(self, kennung: str) -> np.ndarray | None:
        """Die Aufnahme ohne Pause als neues float32-Array, oder None: Vorrat aus, keine
        Aufnahme, Datei unlesbar oder unpassend. Ein Fehler kostet nur den Vorrat, der Satz wird
        dann gerechnet und die Datei beim Ablegen ersetzt."""
        if not self.an():
            return None
        pfad = self._pfad(kennung)
        if not pfad.is_file():
            return None
        try:
            import soundfile as sf
            audio, rate = sf.read(str(pfad), dtype="float32", always_2d=False)
        # LibsndfileError ist ein RuntimeError
        except (OSError, RuntimeError, ValueError) as e:
            log.warning("Vorrat: %s nicht lesbar: %s", pfad.name, e)
            return None
        if (rate != qwen.SAMPLE_RATE or audio.ndim != 1 or not len(audio)
                or not np.isfinite(audio).all()):
            log.warning("Vorrat: %s passt nicht (Rate %s, Form %s)", pfad.name, rate, audio.shape)
            return None
        return np.ascontiguousarray(audio, np.float32)

    def ablegen(self, kennung: str, audio: np.ndarray) -> bool:
        """Aufnahme (geprüft, ohne Pause) mit gekürzter Stille am Anfang atomar ablegen und
        Altes wegräumen. Fehler nur ins Protokoll: Der Ton ist schon gespielt, es fehlt dann nur
        der Vorrat."""
        if not self.an():
            return False
        audio = zuschneiden(np.asarray(audio, np.float32))
        ziel = self._pfad(kennung)
        tmp = ziel.with_name(ziel.name + ".tmp")
        try:
            import soundfile as sf
            self.ordner.mkdir(mode=0o700, parents=True, exist_ok=True)
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "wb") as datei:
                sf.write(datei, np.asarray(audio, np.float32), qwen.SAMPLE_RATE,
                         subtype="FLOAT", format="WAV")
            os.replace(tmp, ziel)
        except (OSError, RuntimeError, ValueError) as e:
            log.warning("Vorrat: %s nicht abgelegt: %s", ziel.name, e)
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
            return False
        self.letzte_merken(kennung)
        self._aufraeumen()
        return True

    def letzte_merken(self, kennung: str) -> None:
        """Für „Letzte neu vertonen“ (claude_sprechen.py vorrat letzte-neu)."""
        try:
            self.ordner.mkdir(mode=0o700, parents=True, exist_ok=True)
            (self.ordner / LETZTE).write_text(self._pfad(kennung).name + "\n", encoding="utf-8")
        except OSError as e:
            log.warning("Vorrat: letzte Aufnahme nicht gemerkt: %s", e)

    def _aufraeumen(self) -> None:
        jetzt = time.time()
        for muster, alter in (("*.wav", VORRAT_ALTER), ("*.wav.tmp", TMP_ALTER)):
            for pfad in self.ordner.glob(muster):
                try:
                    if jetzt - pfad.stat().st_mtime > alter:
                        pfad.unlink(missing_ok=True)
                except OSError:
                    pass  # ein anderer Aufruf war schneller
