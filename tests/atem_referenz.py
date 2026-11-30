"""
atem_referenz.py - Referenzwerte für tests/test_atem.py aus dem Nachbau mit torch und librosa

atem.py rechnet ohne PyTorch. Damit die Tests prüfen können, dass es dasselbe rechnet wie das
Netz von breath-removal, hält tests/erwartet/atem_referenz.json Werte aus dem ursprünglichen
Nachbau fest: die Merkmale einer kurzen Probe aus librosa und die Ausgabe des Netzes in torch
für feste Gewichte und feste Eingaben. Beides, Probe und Gewichte, erzeugen die Funktionen hier
ohne Zufallsgenerator (splitmix64 über ganze Zahlen), damit Test und Skript mit jeder
numpy-Version dieselben Zahlen bekommen.

Nur nötig, wenn sich das Netz oder die Merkmale ändern. Gerechnet mit torch 2.14.1,
torchaudio 2.11.0 und librosa 1.0.0, die requirements.txt nicht mehr enthält:
    .venv/bin/pip install torch==2.14.1 torchaudio==2.11.0 librosa==1.0.0
    .venv/bin/python tests/atem_referenz.py

Exit-Codes: 0 geschrieben, 1 Ausgabe des Netzes unbrauchbar (nicht endlich oder zu flach).
"""

import json
import sys
from pathlib import Path

import numpy as np

ZIEL = Path(__file__).resolve().parent / "erwartet" / "atem_referenz.json"
SR = 16000
PROBE_SAMPLES = 4800      # 0,3 s, 31 Rahmen
NETZ_RAHMEN = 40          # Rahmen der festen Eingabe für das Netz
MIN_STREUUNG = 0.3        # darunter prüft der Vergleich der Logits zu wenig (Setzung)


def splitmix(n: int, seed: int) -> np.ndarray:
    """n Werte in [-1, 1) aus splitmix64, nur mit ganzen Zahlen gerechnet."""
    x = (np.arange(n, dtype=np.uint64) + np.uint64(seed)) * np.uint64(0x9E3779B97F4A7C15)
    x = (x ^ (x >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9)
    x = (x ^ (x >> np.uint64(27))) * np.uint64(0x94D049BB133111EB)
    x = x ^ (x >> np.uint64(31))
    return ((x >> np.uint64(11)).astype(np.float64) / 2.0 ** 52 - 1.0)


def probe() -> np.ndarray:
    """Zwei Töne, in der zweiten Hälfte Rauschen wie ein Atemzug."""
    t = np.arange(PROBE_SAMPLES) / SR
    y = 0.3 * np.sin(2 * np.pi * 220 * t) + 0.1 * np.sin(2 * np.pi * 3100 * t)
    y[PROBE_SAMPLES // 2:] += 0.05 * splitmix(PROBE_SAMPLES - PROBE_SAMPLES // 2, 7)
    return y.astype(np.float32)


def netz_eingabe() -> np.ndarray:
    """(3, 128, NETZ_RAHMEN) im Wertebereich der echten Merkmale (dB, Varianz, ZCR)."""
    mel = -40.0 + 40.0 * splitmix(128 * NETZ_RAHMEN, 11).reshape(128, NETZ_RAHMEN)
    var = np.broadcast_to(60.0 + 40.0 * splitmix(NETZ_RAHMEN, 12), (128, NETZ_RAHMEN))
    zcr = np.broadcast_to(0.1 + 0.1 * splitmix(NETZ_RAHMEN, 13), (128, NETZ_RAHMEN))
    return np.stack([mel, var, zcr]).astype(np.float32)


def gewichte(formen: dict) -> dict:
    """Feste Gewichte für jede Form des Netzes, so skaliert, dass die Ausgabe weder sättigt
    noch verschwindet: Matrizen mit 2/sqrt(fan_in), die Ausgabeschicht achtmal so stark (mit
    einfacher Skalierung streuen die Logits nur um 0,04), Normen um 1, Varianzen positiv."""
    w = {}
    for nr, (name, form) in enumerate(sorted(formen.items())):
        u = splitmix(int(np.prod(form)), 1000 + nr).reshape(form)
        if name.endswith("running_var"):
            w[name] = 0.5 + np.abs(u)
        elif name.endswith("running_mean") or name.endswith("bias") or "bias_" in name:
            w[name] = 0.1 * u
        elif len(form) == 1:  # Gewicht einer LayerNorm oder BatchNorm
            w[name] = 1.0 + 0.1 * u
        else:
            w[name] = u * np.sqrt(3.0 / np.prod(form[1:])) * (8.0 if name == "fc.weight" else 2.0)
        w[name] = w[name].astype(np.float32)
    return w


def main() -> int:
    import librosa
    import torch
    import torch.nn as nn
    from torch.nn import functional as nnf
    from torchaudio.models import Conformer

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "werkzeuge"))
    from atem import expected_shapes

    # Netz und Merkmale des ursprünglichen Nachbaus (atem.py in v0.26.0, nach breath-removal)
    class Down(nn.Module):
        def __init__(self):
            super().__init__()
            self.conv1 = nn.Sequential(nn.Conv2d(3, 1, 3, stride=2), nn.ReLU())
            self.conv2 = nn.Sequential(nn.Conv2d(1, 1, 3, stride=2), nn.ReLU())

        def forward(self, x, length):
            for conv in (self.conv1, self.conv2):
                pad = 1 - x.shape[-1] % 2
                x = conv(nnf.pad(x, (0, pad, 0, 0)))
                length = (length - 3 + pad) // 2 + 1
            return x, length

    class Up(nn.Module):
        def __init__(self):
            super().__init__()
            self.deconv = nn.Sequential(nn.ConvTranspose1d(128, 128, 3, stride=2), nn.ReLU(),
                                        nn.ConvTranspose1d(128, 128, 3, stride=2), nn.ReLU())

        def forward(self, x):
            return self.deconv(x)

    class Netz(nn.Module):
        def __init__(self):
            super().__init__()
            self.downsampling, self.upsampling = Down(), Up()
            self.linear, self.dropout = nn.Linear(31, 128), nn.Dropout(0.1)
            self.conformer = Conformer(input_dim=128, num_heads=4, ffn_dim=256, num_layers=8,
                                       depthwise_conv_kernel_size=31, dropout=0.1)
            self.lstm = nn.LSTM(128, 256, bidirectional=True, batch_first=True)
            self.fc = nn.Linear(512, 1)

        def forward(self, x, length):  # Logits, ohne das abschließende Sigmoid
            seq = x.shape[-1]
            x, length = self.downsampling(x, length)
            x = self.dropout(self.linear(x.squeeze(1).transpose(1, 2).contiguous()))
            x = self.conformer(x, length)[0].transpose(1, 2).contiguous()
            x = self.upsampling(x).transpose(1, 2).contiguous()
            return self.fc(self.lstm(x)[0]).squeeze(-1)[:, :seq]

    y = probe()
    mel = librosa.power_to_db(librosa.feature.melspectrogram(
        y=y, sr=SR, n_fft=int(SR * 0.025), hop_length=int(SR * 0.01), n_mels=128), ref=np.max)
    var = torch.var(torch.tensor(mel), dim=0).numpy()

    netz = Netz()
    state = {k: torch.tensor(v) for k, v in gewichte(expected_shapes()).items()}
    fehlt = netz.load_state_dict(state, strict=False)
    if fehlt.unexpected_keys or any(not k.endswith("num_batches_tracked")
                                    for k in fehlt.missing_keys):
        print(f"Schlüssel passen nicht: {fehlt}", file=sys.stderr)
        return 1
    netz.eval()
    eingabe = netz_eingabe()
    with torch.no_grad():
        logits = netz(torch.tensor(eingabe)[None], torch.tensor([NETZ_RAHMEN]))[0].numpy()
    if not np.isfinite(logits).all() or logits.std() < MIN_STREUUNG:
        print(f"Logits unbrauchbar: Streuung {logits.std():.3f}", file=sys.stderr)
        return 1

    ZIEL.write_text(json.dumps({
        "erzeugt_mit": {"torch": torch.__version__, "librosa": librosa.__version__},
        "mel": np.round(mel.astype(np.float64), 4).tolist(),
        "varianz": np.round(var.astype(np.float64), 4).tolist(),
        "logits": np.round(logits.astype(np.float64), 6).tolist()}) + "\n", encoding="utf-8")
    print(f"{ZIEL.name}: Streuung der Logits {logits.std():.3f}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
