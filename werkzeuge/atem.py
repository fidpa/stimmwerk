"""
atem.py - Atemgeräusche erkennen und absenken (für qwen.py und den Sprechdienst)

Qwen3-TTS atmet hörbar ein, vor allem am Anfang jedes Textstücks. Dieses Modul findet die
Atemzüge mit dem Modell Respiro-en und senkt sie um ATTENUATION_DB ab. Nichts wird
herausgeschnitten, die Länge bleibt gleich; weiche Cosinus-Rampen innerhalb des Atemzugs
vermeiden Knackser.

Warum so: Ein Pegel-Gate (alles Leise absenken) traf im Hörtest auch leise Wortenden, und
Schneiden machte die Übergänge abgehackt. Eine Referenzstimme mit stummgeschaltetem Atem
verschlechterte den Klon hörbar (Tests vom 24.10.2026).

Modell: Respiro-en (Dong Yang, MIT, https://huggingface.co/DongYANG/Respiro-en), Netz und
Merkmale nach breath-removal (Lukasz Liniewicz, MIT); Mel-Filter und Pegel wie in librosa (ISC).
Gerechnet wird in numpy und scipy auf der CPU, ohne PyTorch, damit die Erkennung auch im Bundle
der Mac-App und in der CI läuft. Die Gewichte (35 MB) lädt der erste Aufruf nach
~/.cache/huggingface; ein eingeschränkter Unpickler liest daraus nur Tensoren, nach geprüfter
Prüfsumme. Gegen den Nachbau mit torch 2.14.1, torchaudio 2.11.0 und librosa 1.0.0 geprüft:
dieselben Atemzüge, Grenzen höchstens 10 ms auseinander (Messung vom 30.11.2026).

Usage (für vorhandene Dateien):
    .venv/bin/python werkzeuge/atem.py EIN.wav|.mp3 AUS.wav [--db 18]
"""

import argparse
import collections
import hashlib
import logging
import math
import pickle
import sys
import zipfile

import numpy as np
import soundfile as sf
from scipy.signal import firwin, kaiserord, resample_poly
from scipy.special import expit

ATTENUATION_DB = 18.0
THRESHOLD = 0.064     # Schwelle aus dem Paper zu Respiro-en
MIN_FRAMES = 20       # kürzester Atemzug: 20 Frames zu 10 ms
FADE = 0.03           # Rampe am Anfang und Ende eines Atemzugs (s)
WINDOW = 30.0         # lange Dateien in Fenstern dieser Länge (s) ...
OVERLAP = 2.0         # ... mit dieser Überlappung erkennen

MODEL_REPO = "DongYANG/Respiro-en"
MODEL_FILE = "respiro-en.pt"
# Stand, gegen den die Erkennung geprüft ist. Ändert sich die Datei auf dem Hub, lädt load()
# diese Revision nach, statt fremde Gewichte zu verwenden (voller Hash, sonst fragt der Hub
# jedes Mal nach)
MODEL_REVISION = "ea478afd15a27ec4f24598cb77dc8199a9bcf35e"
MODEL_SHA256 = "1f4a9b96f96645c480bf0e07b1e18cd68878ac0b4bb5dc920ad93f9b17df858a"

SR = 16000            # Rate, mit der das Modell rechnet
N_FFT, HOP, N_MELS = 400, 160, 128  # 25 ms Fenster, 10 ms Schritt
MIN_SAMPLES = 480     # kürzer passt der erste Faltungsschritt nicht; dann gibt es keine Treffer
EPS = 1e-5            # LayerNorm und BatchNorm wie in torch

log = logging.getLogger("atem")
_weights: dict | None = None


class ChecksumError(ValueError):
    """Die Datei hat nicht die Prüfsumme, gegen die die Erkennung geprüft ist."""


# --- Gewichte ohne torch --------------------------------------------------------------------

class _StorageType:
    def __init__(self, dtype: str) -> None:
        self.dtype = np.dtype(dtype)


_FLOAT = _StorageType("<f4")
_LONG = _StorageType("<i8")


def _rebuild_tensor_v2(storage, offset, size, stride, requires_grad, hooks):
    """Ersatz für torch._utils._rebuild_tensor_v2: nur zusammenhängende Tensoren, die ganz in
    ihrem Speicher liegen; die Werte aus der Datei gehen nie ungeprüft in einen View."""
    size, stride = tuple(size), tuple(stride)
    erwartet, schritt = [], 1
    for n in reversed(size):
        erwartet.append(schritt)
        schritt *= n
    if tuple(reversed(erwartet)) != stride:
        raise pickle.UnpicklingError(f"Tensor nicht zusammenhängend: {size} {stride}")
    count = math.prod(size)
    if not isinstance(offset, int) or offset < 0 or offset + count > len(storage):
        raise pickle.UnpicklingError("Tensor reicht über seinen Speicher hinaus")
    return storage[offset:offset + count].reshape(size)


# Mehr enthält der Checkpoint nicht (pickletools, 30.11.2026); alles andere wird abgewiesen
_ALLOWED = {
    ("collections", "OrderedDict"): collections.OrderedDict,
    ("torch._utils", "_rebuild_tensor_v2"): _rebuild_tensor_v2,
    ("torch", "FloatStorage"): _FLOAT,
    ("torch", "LongStorage"): _LONG,
}


class _Unpickler(pickle.Unpickler):
    def __init__(self, file, archive: zipfile.ZipFile, prefix: str) -> None:
        super().__init__(file)
        self._archive, self._prefix = archive, prefix
        self._cache: dict[str, np.ndarray] = {}

    def find_class(self, module, name):
        try:
            return _ALLOWED[(module, name)]
        except KeyError:
            raise pickle.UnpicklingError(f"nicht erlaubt: {module}.{name}") from None

    def persistent_load(self, pid):
        if (not isinstance(pid, tuple) or len(pid) != 5 or pid[0] != "storage"
                or not isinstance(pid[1], _StorageType) or not isinstance(pid[4], int)):
            raise pickle.UnpicklingError(f"unbekannter Verweis: {pid!r}")
        _, typ, key, _ort, numel = pid  # der Ort (etwa cuda:0) spielt keine Rolle
        key = str(key)
        if key in self._cache:
            # Mehrere Tensoren teilen sich einen Speicher (die acht des LSTM)
            data = self._cache[key]
            if data.dtype != typ.dtype or len(data) != numel:
                raise pickle.UnpicklingError(f"Speicher {key} widersprüchlich")
            return data
        try:
            raw = self._archive.read(f"{self._prefix}/data/{key}")
        except KeyError:
            raise pickle.UnpicklingError(f"Speicher {key} fehlt") from None
        if len(raw) != numel * typ.dtype.itemsize:
            raise pickle.UnpicklingError(f"Speicher {key}: Länge passt nicht")
        data = np.frombuffer(raw, dtype=typ.dtype)
        self._cache[key] = data
        return data


def expected_shapes() -> dict[str, tuple[int, ...]]:
    """Jeder Schlüssel des Netzes mit seiner Form; load_checkpoint verlangt genau diese."""
    s: dict[str, tuple[int, ...]] = {
        "downsampling.conv1.0.weight": (1, 3, 3, 3), "downsampling.conv1.0.bias": (1,),
        "downsampling.conv2.0.weight": (1, 1, 3, 3), "downsampling.conv2.0.bias": (1,),
        "upsampling.deconv.0.weight": (128, 128, 3), "upsampling.deconv.0.bias": (128,),
        "upsampling.deconv.2.weight": (128, 128, 3), "upsampling.deconv.2.bias": (128,),
        "linear.weight": (128, 31), "linear.bias": (128,),
        "fc.weight": (1, 512), "fc.bias": (1,)}
    for i in range(8):
        p = f"conformer.conformer_layers.{i}."
        for ffn in ("ffn1.", "ffn2."):
            q = p + ffn + "sequential."
            s.update({q + "0.weight": (128,), q + "0.bias": (128,),
                      q + "1.weight": (256, 128), q + "1.bias": (256,),
                      q + "4.weight": (128, 256), q + "4.bias": (128,)})
        for norm in ("self_attn_layer_norm.", "final_layer_norm.", "conv_module.layer_norm."):
            s[p + norm + "weight"] = s[p + norm + "bias"] = (128,)
        q = p + "conv_module.sequential."
        s.update({p + "self_attn.in_proj_weight": (384, 128),
                  p + "self_attn.in_proj_bias": (384,),
                  p + "self_attn.out_proj.weight": (128, 128),
                  p + "self_attn.out_proj.bias": (128,),
                  q + "0.weight": (256, 128, 1), q + "0.bias": (256,),
                  q + "2.weight": (128, 1, 31), q + "2.bias": (128,),
                  q + "3.weight": (128,), q + "3.bias": (128,),
                  q + "3.running_mean": (128,), q + "3.running_var": (128,),
                  q + "5.weight": (128, 128, 1), q + "5.bias": (128,)})
    for d in ("", "_reverse"):
        s.update({f"lstm.weight_ih_l0{d}": (1024, 128), f"lstm.weight_hh_l0{d}": (1024, 256),
                  f"lstm.bias_ih_l0{d}": (1024,), f"lstm.bias_hh_l0{d}": (1024,)})
    return s


def load_checkpoint(path, sha256: str | None = MODEL_SHA256) -> dict[str, np.ndarray]:
    """Gewichte des Netzes aus einem Checkpoint von torch (Zip mit data.pkl), ohne torch.
    sha256=None nur für Tests mit eigenen Dateien."""
    with open(path, "rb") as f:
        inhalt = f.read()
    if sha256 is not None and hashlib.sha256(inhalt).hexdigest() != sha256:
        raise ChecksumError(f"{path}: Prüfsumme passt nicht")
    with zipfile.ZipFile(path) as z:
        namen = z.namelist()
        pkl = [n for n in namen if n.endswith("/data.pkl")]
        if len(pkl) != 1:
            raise pickle.UnpicklingError("data.pkl fehlt oder ist mehrdeutig")
        prefix = pkl[0][:-len("/data.pkl")]
        reihenfolge = z.read(f"{prefix}/byteorder") if f"{prefix}/byteorder" in namen else b""
        if reihenfolge.strip() != b"little":
            raise pickle.UnpicklingError(f"Byte-Reihenfolge nicht little: {reihenfolge!r}")
        with z.open(pkl[0]) as f:
            obj = _Unpickler(f, z, prefix).load()
    if not isinstance(obj, dict) or not isinstance(obj.get("model"), dict):
        raise ValueError("Checkpoint ohne Gewichte unter 'model'")
    weights = {k: v for k, v in obj["model"].items() if not k.endswith("num_batches_tracked")}
    erwartet = expected_shapes()
    if set(weights) != set(erwartet):
        anders = sorted(set(weights) ^ set(erwartet))
        raise ValueError(f"Schlüssel passen nicht zum Netz: {anders[:5]}")
    for k, form in erwartet.items():
        if not isinstance(weights[k], np.ndarray) or weights[k].shape != form \
                or weights[k].dtype != np.float32:
            raise ValueError(f"{k}: Form oder Typ passt nicht")
    return weights


def load() -> None:
    """Gewichte laden, falls noch nicht geschehen; der Dienst ruft das beim Start. Ein Fehler
    (kein Netz und nichts im Cache, falsche Datei) kommt beim Aufrufer an."""
    global _weights
    if _weights is not None:
        return
    from huggingface_hub import hf_hub_download  # träge: die Tests brauchen den Hub nicht
    try:
        _weights = load_checkpoint(hf_hub_download(MODEL_REPO, MODEL_FILE))
    except ChecksumError:
        log.warning("%s hat sich auf dem Hub geändert, lade den geprüften Stand %s",
                    MODEL_REPO, MODEL_REVISION[:8])
        _weights = load_checkpoint(
            hf_hub_download(MODEL_REPO, MODEL_FILE, revision=MODEL_REVISION))


# --- Merkmale (wie librosa 1.0.0) ----------------------------------------------------------

def _hz_to_mel(f):
    """Slaney-Skala: linear bis 1 kHz, darüber logarithmisch."""
    f = np.asanyarray(f, dtype=np.float64)
    f_sp, min_log_hz = 200.0 / 3, 1000.0
    logstep = np.log(6.4) / 27.0
    return np.where(f >= min_log_hz,
                    min_log_hz / f_sp + np.log(np.maximum(f, min_log_hz) / min_log_hz) / logstep,
                    f / f_sp)


def _mel_to_hz(m):
    m = np.asanyarray(m, dtype=np.float64)
    f_sp, min_log_hz = 200.0 / 3, 1000.0
    min_log_mel, logstep = min_log_hz / f_sp, np.log(6.4) / 27.0
    return np.where(m >= min_log_mel, min_log_hz * np.exp(logstep * (m - min_log_mel)), f_sp * m)


def _mel_filters() -> np.ndarray:
    """Dreiecksfilter mit Slaney-Normierung, gerechnet wie librosa.filters.mel (float32)."""
    weights = np.zeros((N_MELS, 1 + N_FFT // 2), dtype=np.float32)
    fftfreqs = np.fft.rfftfreq(n=N_FFT, d=1.0 / SR)
    mel_f = _mel_to_hz(np.linspace(_hz_to_mel(0.0), _hz_to_mel(SR / 2.0), N_MELS + 2))
    fdiff = np.diff(mel_f)
    ramps = np.subtract.outer(mel_f, fftfreqs)
    for i in range(N_MELS):
        weights[i] = np.maximum(0, np.minimum(-ramps[i] / fdiff[i], ramps[i + 2] / fdiff[i + 1]))
    weights *= (2.0 / (mel_f[2:N_MELS + 2] - mel_f[:N_MELS]))[:, np.newaxis]
    return weights


_MEL = _mel_filters()
# Periodisches Hann-Fenster in float64 wie scipy.signal.get_window, das librosa benutzt
_HANN = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(N_FFT) / N_FFT)


def _mel_db(y: np.ndarray) -> np.ndarray:
    """Log-Mel wie librosa.power_to_db(melspectrogram(...), ref=np.max): zentrierte Rahmen mit
    Nullen am Rand, Leistung, Bezug auf das Maximum, untere Grenze 80 dB darunter."""
    y = np.pad(y.astype(np.float32), (N_FFT // 2, N_FFT // 2))
    frames = np.lib.stride_tricks.sliding_window_view(y, N_FFT)[::HOP]
    spec = np.fft.rfft(frames * _HANN, axis=-1).astype(np.complex64)
    s = _MEL @ (np.abs(spec) ** 2).T
    db = 10.0 * np.log10(np.maximum(1e-10, s))
    db -= 10.0 * np.log10(np.maximum(1e-10, np.max(s)))
    return np.maximum(db, db.max() - 80.0).astype(np.float32)


def _zcr(wav: np.ndarray) -> np.ndarray:
    """Nulldurchgänge je Rahmen (25 ms, zentriert), wie breath-removal."""
    wav = np.pad(wav, (N_FFT // 2, N_FFT // 2))
    n = 1 + (len(wav) - N_FFT) // HOP
    wechsel = np.abs(np.diff(np.sign(wav).astype(np.int8).astype(np.int16)))
    summe = np.concatenate([[0], np.cumsum(wechsel, dtype=np.int64)])
    start = np.arange(n) * HOP
    return ((summe[start + N_FFT - 1] - summe[start]) * 0.5 / N_FFT).astype(np.float32)


def features(y16: np.ndarray) -> np.ndarray:
    """(3, 128, Rahmen): Log-Mel, Varianz über die Mel-Bänder (ddof=1 wie torch.var), ZCR."""
    mel = _mel_db(y16)
    rahmen = mel.shape[1]
    vms = np.var(mel, axis=0, ddof=1).astype(np.float32)
    zcr = _zcr(y16)[:rahmen]
    return np.stack([mel, np.broadcast_to(vms, (N_MELS, rahmen)),
                     np.broadcast_to(zcr, (N_MELS, rahmen))])


# --- Netz: Faltung, Conformer (wie torchaudio 2.11), BiLSTM ---------------------------------

def _layer_norm(x, w, b):
    mu = x.mean(-1, keepdims=True)
    var = ((x - mu) ** 2).mean(-1, keepdims=True)
    return (x - mu) / np.sqrt(var + EPS) * w + b


def _silu(x):
    return x * expit(x)


def _down(x: np.ndarray, w: dict) -> np.ndarray:
    """Zwei Faltungen 3x3 mit Schritt 2 und ReLU; rechts wird auf gerade Länge aufgefüllt."""
    for name in ("conv1", "conv2"):
        x = np.pad(x, ((0, 0), (0, 0), (0, 1 - x.shape[-1] % 2)))
        win = np.lib.stride_tricks.sliding_window_view(x, (3, 3), axis=(1, 2))[:, ::2, ::2]
        kern = w[f"downsampling.{name}.0.weight"][0]
        x = np.maximum(np.einsum("chwij,cij->hw", win, kern, optimize=True)
                       + w[f"downsampling.{name}.0.bias"][0], 0)[np.newaxis]
    return x[0]  # (31, Rahmen/4)


def _ffn(x, w, p):
    h = _layer_norm(x, w[p + "sequential.0.weight"], w[p + "sequential.0.bias"])
    h = _silu(h @ w[p + "sequential.1.weight"].T + w[p + "sequential.1.bias"])
    return h @ w[p + "sequential.4.weight"].T + w[p + "sequential.4.bias"]


def _attention(x, w, p):
    """Self-Attention mit vier Köpfen; q, k, v stehen in torch in einer Matrix."""
    t = x.shape[0]
    qkv = x @ w[p + "in_proj_weight"].T + w[p + "in_proj_bias"]
    q, k, v = (a.reshape(t, 4, 32).transpose(1, 0, 2) for a in np.split(qkv, 3, axis=-1))
    scores = q @ k.transpose(0, 2, 1) / np.float32(np.sqrt(32.0))
    scores = np.exp(scores - scores.max(-1, keepdims=True))
    scores /= scores.sum(-1, keepdims=True)
    out = (scores @ v).transpose(1, 0, 2).reshape(t, 128)
    return out @ w[p + "out_proj.weight"].T + w[p + "out_proj.bias"]


def _conv_module(x, w, p):
    q = p + "sequential."
    h = _layer_norm(x, w[p + "layer_norm.weight"], w[p + "layer_norm.bias"])
    h = h @ w[q + "0.weight"][:, :, 0].T + w[q + "0.bias"]
    h = h[:, :128] * expit(h[:, 128:])  # GLU
    win = np.lib.stride_tricks.sliding_window_view(np.pad(h, ((15, 15), (0, 0))), 31, axis=0)
    h = np.einsum("tck,ck->tc", win, w[q + "2.weight"][:, 0, :], optimize=True) + w[q + "2.bias"]
    h = ((h - w[q + "3.running_mean"]) / np.sqrt(w[q + "3.running_var"] + EPS)
         * w[q + "3.weight"] + w[q + "3.bias"])
    return _silu(h) @ w[q + "5.weight"][:, :, 0].T + w[q + "5.bias"]


def _conformer_block(x, w, i):
    p = f"conformer.conformer_layers.{i}."
    x = 0.5 * _ffn(x, w, p + "ffn1.") + x
    x = _attention(_layer_norm(x, w[p + "self_attn_layer_norm.weight"],
                               w[p + "self_attn_layer_norm.bias"]), w, p + "self_attn.") + x
    x = _conv_module(x, w, p + "conv_module.") + x
    x = 0.5 * _ffn(x, w, p + "ffn2.") + x
    return _layer_norm(x, w[p + "final_layer_norm.weight"], w[p + "final_layer_norm.bias"])


def _deconv(x, weight, bias):
    """Transponierte Faltung, Kern 3, Schritt 2, mit ReLU. x hat die Form (Kanäle, Länge)."""
    n = x.shape[1]
    y = np.zeros((weight.shape[1], 2 * n + 1), dtype=np.float32)
    for k in range(3):
        y[:, k:k + 2 * n:2] += weight[:, :, k].T @ x
    return np.maximum(y + bias[:, np.newaxis], 0)


def _lstm(x, w, suffix):
    """Eine Richtung des LSTM; Gates in der Reihenfolge von torch (i, f, g, o)."""
    pre = x @ w[f"lstm.weight_ih_l0{suffix}"].T + (w[f"lstm.bias_ih_l0{suffix}"]
                                                     + w[f"lstm.bias_hh_l0{suffix}"])
    whh = np.ascontiguousarray(w[f"lstm.weight_hh_l0{suffix}"].T)
    h = np.zeros(256, dtype=np.float32)
    c = np.zeros(256, dtype=np.float32)
    out = np.empty((len(x), 256), dtype=np.float32)
    for t in range(len(x)):
        g = pre[t] + h @ whh
        c = expit(g[256:512]) * c + expit(g[:256]) * np.tanh(g[512:768])
        h = expit(g[768:]) * np.tanh(c)
        out[t] = h
    return out


def logits(feat: np.ndarray, w: dict) -> np.ndarray:
    """Respiro-en ohne das abschließende Sigmoid: ein Wert je 10-ms-Rahmen."""
    seq = feat.shape[-1]
    x = _down(feat, w).T @ w["linear.weight"].T + w["linear.bias"]
    for i in range(8):
        x = _conformer_block(x, w, i)
    x = _deconv(x.T, w["upsampling.deconv.0.weight"], w["upsampling.deconv.0.bias"])
    x = _deconv(x, w["upsampling.deconv.2.weight"], w["upsampling.deconv.2.bias"]).T
    # Das LSTM sieht alle Rahmen aus der Aufwärtsfaltung, gekürzt wird erst danach
    h = np.concatenate([_lstm(x, w, ""), _lstm(x[::-1], w, "_reverse")[::-1]], axis=1)
    return (h @ w["fc.weight"].T + w["fc.bias"])[:seq, 0]


# --- Erkennung und Absenkung ----------------------------------------------------------------

_FIR: dict[tuple[int, int], np.ndarray] = {}


def _lowpass(up: int, down: int) -> np.ndarray:
    """Tiefpass nach den Kenndaten von soxr_hq, das librosa.resample nimmt: Durchlass bis
    91,3 % der Nyquist-Frequenz, 126 dB Sperrdämpfung. Der Standardfilter von resample_poly
    ließ mehr über 8 kHz durch und fand in einem Test einen Atemzug mehr."""
    if (up, down) not in _FIR:
        m = max(up, down)
        taps, beta = kaiserord(126.0, (1.0 - 0.913) / m)
        _FIR[(up, down)] = firwin(taps | 1, (1.0 + 0.913) / 2 / m, window=("kaiser", beta))
    return _FIR[(up, down)]


def _resample16(y: np.ndarray, sr: int) -> np.ndarray:
    if sr == SR:
        return y.astype(np.float32)
    g = math.gcd(sr, SR)
    up, down = SR // g, sr // g
    return resample_poly(y, up, down, window=_lowpass(up, down)).astype(np.float32)


def _detect_window(y16: np.ndarray) -> list[tuple[float, float]]:
    if len(y16) < MIN_SAMPLES:
        return []
    load()
    prob = expit(logits(features(y16), _weights))
    idx = np.flatnonzero(prob > THRESHOLD)
    if not len(idx):
        return []
    runs = np.split(idx, np.flatnonzero(np.diff(idx) != 1) + 1)
    return [(r[0] * 0.01, (r[-1] + 1) * 0.01) for r in runs if len(r) > MIN_FRAMES]


def detect(y: np.ndarray, sr: int) -> list[tuple[float, float]]:
    """Atemzüge als (Start, Ende) in Sekunden."""
    y16 = _resample16(y, sr)
    step, win = int((WINDOW - OVERLAP) * SR), int(WINDOW * SR)
    segs: list[tuple[float, float]] = []
    for start in range(0, max(1, len(y16) - int(OVERLAP * SR)), step):
        offset = start / SR
        segs += [(offset + a, offset + b) for a, b in _detect_window(y16[start:start + win])]
    segs.sort()
    merged: list[tuple[float, float]] = []
    for a, b in segs:  # Treffer aus überlappenden Fenstern zusammenfassen
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return merged


def attenuate(y: np.ndarray, sr: int, db: float = ATTENUATION_DB) -> tuple[np.ndarray, int]:
    """Atemzüge um db absenken; liefert das Audio und die Zahl der Atemzüge."""
    gain, segs = verstaerkung(y, sr, db)
    return y * gain, len(segs)


def verstaerkung(y: np.ndarray, sr: int,
                 db: float = ATTENUATION_DB) -> tuple[np.ndarray, list[tuple[float, float]]]:
    """Verstärkung je Probe, die die Atemzüge um db absenkt, und die Atemzüge (detect). Getrennt
    von attenuate für den Sprechdienst, der ein Stück in Blöcken bekommt: Er erkennt über ein
    Fenster und braucht die Verstärkung und die Lage der Atemzüge einzeln."""
    segs = detect(y, sr)
    gain = np.ones(len(y), dtype=np.float32)
    target = 10 ** (-db / 20)
    fade = int(FADE * sr)
    ramp = (0.5 + 0.5 * np.cos(np.linspace(0, np.pi, fade))).astype(np.float32)  # 1 -> 0
    for s, e in segs:
        a, b = int(s * sr), min(len(y), int(e * sr))
        if b - a < 2 * fade:
            continue
        gain[a:a + fade] = np.minimum(gain[a:a + fade], target + (1 - target) * ramp)
        gain[a + fade:b - fade] = target
        gain[b - fade:b] = np.minimum(gain[b - fade:b], target + (1 - target) * ramp[::-1])
    return gain, segs


def main() -> int:
    parser = argparse.ArgumentParser(description="Atemgeräusche absenken (Respiro-en)")
    parser.add_argument("input", help="Audiodatei (WAV oder MP3)")
    parser.add_argument("output", help="Ausgabe-WAV")
    parser.add_argument("--db", type=float, default=ATTENUATION_DB,
                        help=f"Absenkung in dB (Default {ATTENUATION_DB:.0f})")
    args = parser.parse_args()
    logging.basicConfig(stream=sys.stderr, level=logging.WARNING, format="%(message)s")
    log.setLevel(logging.INFO)

    y, sr = sf.read(args.input, dtype="float32", always_2d=True)
    out, n = attenuate(y.mean(axis=1), sr, args.db)
    sf.write(args.output, out, sr, subtype="PCM_16")
    log.info("%s: %d Atemzüge um %.0f dB abgesenkt", args.output, n, args.db)
    return 0


if __name__ == "__main__":
    sys.exit(main())
