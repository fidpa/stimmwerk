"""
qwen_gguf.py - Qwen3-TTS unter Windows: Talker und Predictor über llama.cpp auf der Grafikkarte
(Vulkan), Decoder über ONNX Runtime auf der CPU in einem eigenen Prozess.

Nur unter Windows importiert, aus qwen.modell_laden(). Den Rechenweg stellt das übernommene Paket
qwen3_tts_gguf daneben (Herkunft und Abweichungen in dessen __init__.py).

Modelldateien: Hugging-Face-Repo MODEL in Revision MODEL_REVISION, umgewandelt aus
Qwen/Qwen3-TTS-12Hz-1.7B-Base (Revision fd4b254389122332181a7c3db7f27e918eec64e3) mit den
Export-Skripten des Pakets (Commit PAKET_COMMIT, Skripte 11 bis 16, 21 bis 24, 31 bis 34), der
Talker danach mit llama-quantize aus llama.cpp LLAMA_RELEASE nach q8_0. Herkunft, Befehle und
SHA-256 je Datei stehen in der Modellkarte des Repos.

llama.cpp: Das Paket bindet die DLLs über ctypes, die Strukturen gelten nur für LLAMA_RELEASE.
einrichten.sh holt LLAMA_ZIP, prüft LLAMA_ZIP_SHA256 und legt LLAMA_DATEIEN nach .venv/llama/;
beim Laden prüft pruefen_dlls() die llama.dll gegen LLAMA_DLL_SHA256.

Gemessen auf einer Intel Arc A310 (4 GB, 01.12.2026): 0,83 Sekunden Ton je Rechensekunde über
300 Sätze, 1,97 GB Grafikspeicher, 4,3 GB Arbeitsspeicher im Hauptprozess und 1,5 GB im
Decoder-Prozess.

Befehle für einrichten.sh (Exit 0 gut, 1 Fehler mit Meldung auf stderr, 2 falscher Aufruf):
    .venv/Scripts/python.exe werkzeuge/qwen_gguf.py llama     ZIP holen, prüfen, DLLs auspacken
    .venv/Scripts/python.exe werkzeuge/qwen_gguf.py geraete   Vulkan-Karte prüfen, ohne Modell
    .venv/Scripts/python.exe werkzeuge/qwen_gguf.py probe     drei Sätze, Faktor messen
"""

from __future__ import annotations

import ctypes
import fnmatch
import hashlib
import json
import logging
import os
import random
import shutil
import sys
import tempfile
import threading
import time
import urllib.request
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
MODEL = "fidpa/stimmwerk-qwen3-tts-1.7b-base-gguf"
MODEL_REVISION = "f789e843c869e039bcc7a1af410fc401078db4c5"
PAKET_COMMIT = "74feb581bc8cefb835fc608107e857036d7580a1"
LLAMA_RELEASE = "b10621"
LLAMA_ZIP = f"llama-{LLAMA_RELEASE}-bin-win-vulkan-x64.zip"
LLAMA_URL = f"https://github.com/ggml-org/llama.cpp/releases/download/{LLAMA_RELEASE}/{LLAMA_ZIP}"
LLAMA_ZIP_SHA256 = "2672d85bf87c8280d94dee01eb6a86280046878f70a07d786a93637fa9081163"
LLAMA_DLL_SHA256 = "9992c500c0224838b4e049fb85f06029d1b5826ebf865f60b87895280bbebc7b"
# Aus der ZIP nach .venv/llama/: Kern, Vulkan, die CPU-Varianten (ggml wählt beim Laden die
# passende) und OpenMP, das die CPU-Varianten brauchen
LLAMA_DATEIEN = ("ggml.dll", "ggml-base.dll", "ggml-vulkan.dll", "llama.dll", "libomp.dll",
                 "ggml-cpu-*.dll", "LICENSE*")
DLL_ORDNER = SCRIPT_DIR.parent / ".venv" / "llama"

# Alle Dateien des Modell-Repos, die der Rechenweg liest; modelle.py lädt und prüft genau diese.
# Fehlt eine Tabelle unter embeddings/, verschieben sich im Paket still die übrigen.
MODELL_DATEIEN = (
    "qwen3_tts_talker.q8_0.gguf",
    "qwen3_tts_predictor.q8_0.gguf",
    "qwen3_tts_decoder.fp16.onnx",
    "qwen3_tts_codec_encoder.fp16.onnx",
    "qwen3_tts_speaker_encoder.fp16.onnx",
    "tokenizer.json",
    *(f"embeddings/codec_embedding_{i}.npy" for i in range(16)),
    "embeddings/proj_bias.npy",
    "embeddings/proj_weight.npy",
    "embeddings/text_embedding_projected.npy",
)

# Sprache des Modells für clone(); das Paket nimmt ohne Angabe Chinesisch
SPRACHE = "german"
# Kontext des Talkers in Token. Ein Stück braucht Referenz-Codes (12,5 je Sekunde), Referenztext,
# Stücktext und bis zu max_tokens Schritte; ERZEUGEN_RESERVE deckt alles außer den Schritten.
KONTEXT = 2048
ERZEUGEN_RESERVE = 600
# Unter diesem freien Grafikspeicher bricht modell_laden() ab (gemessen 1,97 GB auf der A310)
MIN_GRAFIKSPEICHER = int(2.5 * 1024**3)
# Typen aus ggml-backend.h (enum ggml_backend_dev_type)
GERAET_GPU, GERAET_IGPU = 1, 2
ANKER_ORDNER = Path.home() / ".cache" / "stimmwerk" / "qwen-gguf-anker"
# Ergebnis der Probe aus einrichten.sh; pruefen.py im Hook-Skript liest den Faktor von hier
PROBE_DATEI = Path.home() / ".cache" / "stimmwerk" / "qwen-gguf-probe.json"
PROBE_SAETZE = (
    "Ich bin fertig, die Tests laufen durch, und der Hook ist jetzt eingetragen.",
    "Zwei Dinge fehlen noch: der Start des Dienstes und ein kurzer Blick auf die Notizen.",
    "Der Fehler lag in der Konfiguration, nicht im Code. Soll ich den Commit vorbereiten?",
)
# Ton-Sekunden je Rechensekunde: ab FLUESSIG spricht der Gesprächsmodus ohne Pausen zwischen den
# Sätzen (Tempo 1,2 und Vorlauf eingerechnet), ab BRAUCHBAR taugt die Karte fürs Hörbuch
FAKTOR_FLUESSIG = 1.3
FAKTOR_BRAUCHBAR = 0.6
FERNBETRIEB = ("Ohne passende Grafikkarte rechnet Stimmwerk unter Windows nicht selbst; "
               "der Fernbetrieb (SPRECHEN_ENTFERNT) lässt einen Mac oder Linux-Rechner sprechen.")

log = logging.getLogger("qwen")


class Mitschnitt(logging.Handler):
    """Sammelt die Meldungen von llama.cpp für den Gerätenachweis."""

    def __init__(self) -> None:
        super().__init__(logging.INFO)
        self.zeilen: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.zeilen.append(record.getMessage()[:300])


@dataclass
class Modell:
    engine: object
    stream: object
    geraet: str
    sperre: threading.Lock = field(default_factory=threading.Lock)

    def freigeben(self) -> None:
        self.engine.shutdown()


def sha256_datei(pfad: Path) -> str:
    h = hashlib.sha256()
    with open(pfad, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def pruefen_dlls(ordner: Path = DLL_ORDNER) -> None:
    """Wirft, wenn die DLLs fehlen oder nicht aus LLAMA_RELEASE stammen."""
    dll = ordner / "llama.dll"
    if not dll.is_file():
        raise RuntimeError(f"llama.cpp fehlt in {ordner}; einrichten.sh erneut ausführen")
    if sha256_datei(dll) != LLAMA_DLL_SHA256:
        raise RuntimeError(f"{dll} stammt nicht aus llama.cpp {LLAMA_RELEASE}; "
                           "einrichten.sh erneut ausführen")


def geraete(ordner: Path = DLL_ORDNER) -> list[dict]:
    """Geräte, die ggml nach dem Laden der Backends meldet: Name, Beschreibung, Typ, Speicher."""
    from qwen3_tts_gguf.inference import llama

    pruefen_dlls(ordner)
    llama.init(ordner)
    g, gb = llama.ggml, llama.ggml_base
    g.ggml_backend_dev_count.restype = ctypes.c_size_t
    g.ggml_backend_dev_get.argtypes = [ctypes.c_size_t]
    g.ggml_backend_dev_get.restype = ctypes.c_void_p
    for name in ("ggml_backend_dev_name", "ggml_backend_dev_description"):
        getattr(gb, name).argtypes = [ctypes.c_void_p]
        getattr(gb, name).restype = ctypes.c_char_p
    gb.ggml_backend_dev_type.argtypes = [ctypes.c_void_p]
    gb.ggml_backend_dev_type.restype = ctypes.c_int
    gb.ggml_backend_dev_memory.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_size_t),
                                           ctypes.POINTER(ctypes.c_size_t)]
    gb.ggml_backend_dev_memory.restype = None
    liste = []
    for i in range(g.ggml_backend_dev_count()):
        dev = g.ggml_backend_dev_get(i)
        frei, gesamt = ctypes.c_size_t(), ctypes.c_size_t()
        gb.ggml_backend_dev_memory(dev, ctypes.byref(frei), ctypes.byref(gesamt))
        liste.append({
            "name": gb.ggml_backend_dev_name(dev).decode("utf-8", "replace"),
            "beschreibung": gb.ggml_backend_dev_description(dev).decode("utf-8", "replace"),
            "typ": gb.ggml_backend_dev_type(dev),
            "frei": frei.value, "gesamt": gesamt.value,
        })
    return liste


def grafikkarte(ordner: Path = DLL_ORDNER) -> dict:
    """Die Vulkan-Karte mit dem meisten freien Speicher; wirft ohne passende Karte."""
    karten = [d for d in geraete(ordner)
              if d["typ"] in (GERAET_GPU, GERAET_IGPU) and d["name"].lower().startswith("vulkan")]
    if not karten:
        raise RuntimeError(f"Keine Grafikkarte mit Vulkan gefunden. {FERNBETRIEB}")
    karte = max(karten, key=lambda d: d["frei"])
    if karte["frei"] < MIN_GRAFIKSPEICHER:
        raise RuntimeError(
            f"{karte['beschreibung']}: {karte['frei'] / 1024**3:.1f} GB Grafikspeicher frei, "
            f"nötig sind {MIN_GRAFIKSPEICHER / 1024**3:.1f} GB. {FERNBETRIEB}")
    return karte


def modell_ordner() -> Path:
    """Ordner der Modelldateien im Cache von Hugging Face (geladen von modelle.py). Mit
    denselben Mustern wie beim Laden: Ohne sie verlangt huggingface_hub 2.3.0 jede Datei aus
    der Dateiliste des Repos, auch LICENSE und NOTICE, die modelle.py nicht holt, und meldet
    den Snapshot offline als unvollständig (gemessen am 02.12.2026 auf win11)."""
    from huggingface_hub import snapshot_download

    return Path(snapshot_download(MODEL, revision=MODEL_REVISION,
                                  allow_patterns=list(MODELL_DATEIEN), local_files_only=True))


def modell_laden() -> Modell:
    """Karte prüfen, Modell laden und nachweisen, dass alle Schichten auf der Karte liegen."""
    karte = grafikkarte()
    from qwen3_tts_gguf import logger as paket_log
    from qwen3_tts_gguf.inference import TTSEngine

    mitschnitt = Mitschnitt()
    paket_log.addHandler(mitschnitt)
    try:
        engine = TTSEngine(model_dir=modell_ordner(), dll_dir=DLL_ORDNER, onnx_provider="CPU",
                           llm_use_gpu=True, subprocess_decoder=True)
    finally:
        paket_log.removeHandler(mitschnitt)
    ausgelagert = [z for z in mitschnitt.zeilen if "offloaded" in z and "layers" in z]
    vollstaendig = len(ausgelagert) == 2 and all(_alle_schichten(z) for z in ausgelagert)
    vulkan = any("using device Vulkan" in z for z in mitschnitt.zeilen)
    if not (vollstaendig and vulkan):
        engine.shutdown()
        raise RuntimeError("llama.cpp rechnet nicht vollständig auf der Grafikkarte "
                           f"({'; '.join(ausgelagert) or 'keine Meldung'}). {FERNBETRIEB}")
    stream = engine.create_stream(n_ctx=KONTEXT)
    log.info("Rechnet auf %s", karte["beschreibung"])
    return Modell(engine=engine, stream=stream, geraet=karte["beschreibung"])


def _alle_schichten(zeile: str) -> bool:
    """'load_tensors: offloaded 29/29 layers to GPU' -> True"""
    teil = zeile.split("offloaded", 1)[1].split("layers", 1)[0].strip()
    zahl, _, von = teil.partition("/")
    return zahl.isdigit() and zahl == von


def anker_schluessel(wav: Path, text: str) -> str:
    h = hashlib.sha256()
    for teil in (MODEL_REVISION.encode(), PAKET_COMMIT.encode(), wav.read_bytes(),
                 text.encode()):
        h.update(hashlib.sha256(teil).digest())
    return h.hexdigest()[:32]


def referenz_laden(modell: Modell, wav: Path, text: str):
    """Stimmanker einer Referenz; aus dem Cache, sonst berechnet (10 s auf der A310) und abgelegt.

    Ein unlesbarer Cache wird verworfen und neu berechnet."""
    cache = ANKER_ORDNER / f"{anker_schluessel(wav, text)}.json"
    with modell.sperre:
        if cache.is_file():
            try:
                return modell.stream.set_voice(cache)
            except (ValueError, RuntimeError, KeyError, OSError) as e:
                log.warning("Stimmanker im Cache unbrauchbar, wird neu berechnet: %s", e)
                cache.unlink(missing_ok=True)
        anker = modell.stream.set_voice(wav, text)
        cache.parent.mkdir(parents=True, exist_ok=True)
        tmp = cache.with_name(f"{cache.name}.{os.getpid()}.tmp")
        anker.save_json(str(tmp), light=True)
        os.replace(tmp, cache)
        return anker


def erzeugen(modell: Modell, chunk: str, anker, max_tokens: int, abbruch=None):
    """Ein Stück erzeugen. Liefert (Ton oder None, Zahl der Schritte); wirft bei Fehlern.

    Der Anker wird bei jedem Aufruf gesetzt, weil der Dienst mehrere Stimmen hält."""
    from qwen3_tts_gguf.inference import TTSConfig

    if max_tokens + ERZEUGEN_RESERVE > KONTEXT:
        raise ValueError(f"Stück zu lang für den Kontext ({max_tokens} Schritte, {KONTEXT} Token)")
    with modell.sperre:
        modell.engine.decoder.check_alive()
        stream = modell.stream
        stream.voice = anker
        stream.abbruch = abbruch
        cfg = TTSConfig(max_steps=max_tokens, streaming=True,
                        seed=random.randrange(1, 2**31), sub_seed=random.randrange(1, 2**31))
        try:
            res = stream.clone(text=chunk, language=SPRACHE, config=cfg)
        finally:
            stream.abbruch = None
    schritte = len(res.codes) if res.codes is not None else 0
    if res.audio is None or len(res.audio) == 0:
        return None, schritte
    return res.audio, schritte


# --- Befehle für einrichten.sh --------------------------------------------------------------

def llama_einrichten(ordner: Path = DLL_ORDNER) -> None:
    """LLAMA_ZIP holen, gegen LLAMA_ZIP_SHA256 prüfen und LLAMA_DATEIEN nach ordner auspacken.
    Der Ordner wird vorher geleert, damit keine DLL eines früheren Stands liegen bleibt."""
    with tempfile.TemporaryDirectory(prefix="stimmwerk-llama-") as tmp:
        zip_pfad = Path(tmp) / LLAMA_ZIP
        print(f"Lade llama.cpp {LLAMA_RELEASE} ...", flush=True)
        with urllib.request.urlopen(LLAMA_URL, timeout=60) as antwort, open(zip_pfad, "wb") as f:
            shutil.copyfileobj(antwort, f, 1 << 20)
        summe = sha256_datei(zip_pfad)
        if summe != LLAMA_ZIP_SHA256:
            raise RuntimeError(f"Prüfsumme von {LLAMA_ZIP} falsch: {summe}")
        if ordner.exists():
            shutil.rmtree(ordner)
        ordner.mkdir(parents=True)
        with zipfile.ZipFile(zip_pfad) as z:
            for eintrag in z.infolist():
                name = Path(eintrag.filename).name
                if eintrag.is_dir() or not any(fnmatch.fnmatch(name, m) for m in LLAMA_DATEIEN):
                    continue
                with z.open(eintrag) as quelle, open(ordner / name, "wb") as ziel:
                    shutil.copyfileobj(quelle, ziel)
    pruefen_dlls(ordner)


def probe(stimme: str = "kollege") -> float:
    """Modell laden, PROBE_SAETZE sprechen, Faktor über Satz 2 und 3 (der erste wärmt auf)."""
    import qwen

    modell = qwen.modell_laden()
    try:
        anker, ref_text = qwen.referenz_laden(modell, stimme)
        ton = rechnen = 0.0
        for i, satz in enumerate(PROBE_SAETZE):
            beginn = time.monotonic()
            audio = qwen.synthesize_chunk(modell, satz, anker, ref_text)
            dauer = time.monotonic() - beginn
            if audio is None:
                raise RuntimeError(f"Probe ohne Ton: {satz}")
            if i:
                ton += len(audio) / qwen.SAMPLE_RATE
                rechnen += dauer
    finally:
        modell.freigeben()
    faktor = ton / rechnen if rechnen else 0.0
    PROBE_DATEI.parent.mkdir(parents=True, exist_ok=True)
    PROBE_DATEI.write_text(json.dumps({"faktor": round(faktor, 2), "geraet": modell.geraet,
                                       "zeit": time.strftime("%Y-%m-%d %H:%M")},
                                      ensure_ascii=False) + "\n", encoding="utf-8")
    return faktor


def einordnen(faktor: float) -> str:
    if faktor >= FAKTOR_FLUESSIG:
        return "Der Gesprächsmodus spricht flüssig."
    if faktor >= FAKTOR_BRAUCHBAR:
        return ("Hörbücher gehen gut; im Gesprächsmodus entstehen Pausen zwischen den Sätzen. "
                "Für das Gespräch ist der Fernbetrieb über einen Mac oder Linux-Rechner flüssiger.")
    return ("Die Karte ist zu langsam: Ein Satz braucht mehr als doppelt so lange, wie er klingt. "
            "Abgeraten; der Fernbetrieb (SPRECHEN_ENTFERNT) ist der bessere Weg.")


def main() -> int:
    logging.basicConfig(stream=sys.stderr, level=logging.WARNING, format="%(message)s")
    if len(sys.argv) != 2 or sys.argv[1] not in ("llama", "geraete", "probe"):
        print("Aufruf: qwen_gguf.py llama | geraete | probe", file=sys.stderr)
        return 2
    befehl = sys.argv[1]
    try:
        if befehl == "llama":
            llama_einrichten()
            print(f"llama.cpp {LLAMA_RELEASE} liegt in {DLL_ORDNER}")
        elif befehl == "geraete":
            karte = grafikkarte()
            print(f"Grafikkarte: {karte['beschreibung']}, "
                  f"{karte['frei'] / 1024**3:.1f} GB Grafikspeicher frei")
        else:
            faktor = probe()
            print(f"Gemessen: {faktor:.2f} Sekunden Ton je Rechensekunde. {einordnen(faktor)}")
    # Jeder Fehler soll als ein Satz bei einrichten.sh ankommen, nicht als Traceback
    except Exception as e:
        print(f"FEHLER: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
