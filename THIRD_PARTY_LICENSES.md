# Fremde Bestandteile und ihre Lizenzen

Stimmwerk selbst steht unter der GNU Affero General Public License 3.0 oder neuer
(siehe [LICENSE](LICENSE)). Diese Datei nennt, was von anderen stammt, und ob es im Repo
liegt oder erst bei der Einrichtung geholt wird.

## Im Repo enthalten

### Die Stimmen `erzaehler`, `dozent`, `andacht`, `marketing`, `kollege`, `kollegin` und `kollegin-jung`

`stimmen/erzaehler.wav`, `stimmen/dozent.wav`, `stimmen/andacht.wav`, `stimmen/marketing.wav`, `stimmen/kollege.wav`, `stimmen/kollegin.wav` und `stimmen/kollegin-jung.wav` sind künstlich erzeugt, mit dem Modell
[`mlx-community/Qwen3-TTS-12Hz-1.7B-VoiceDesign-8bit`](https://huggingface.co/mlx-community/Qwen3-TTS-12Hz-1.7B-VoiceDesign-8bit)
(Qwen3-TTS, Apache 2.0) aus einer Textbeschreibung. Sie bilden keine echte Person nach.
Die Beschreibungen stehen im README unter „Eigene Stimme“. `stimmen/kollegin-jung/ernst.wav` ist aus
`stimmen/kollegin-jung.wav` nachgebildet, mit `mlx-community/Qwen3-TTS-12Hz-1.7B-Base-8bit`
(Qwen3-TTS, Apache 2.0).

### Netz und Merkmale der Atemerkennung

`werkzeuge/atem.py` baut das Netz und die Merkmalsberechnung von breath-removal nach,
um die Gewichte von Respiro-en laden zu können.

```
breath-removal, https://github.com/lukaszliniewicz/breath-removal

MIT License

Copyright (c) 2024 Lukasz Liniewicz

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

Die Merkmale rechnet `atem.py` in numpy so, wie librosa sie berechnet: Mel-Filter nach Slaney,
Spektrum und Pegel in dB. Die Rechenwege folgen librosa 1.0.0:

```
librosa, https://github.com/librosa/librosa

ISC License

Copyright (c) 2013--2026, librosa development team.

Permission to use, copy, modify, and/or distribute this software for any
purpose with or without fee is hereby granted, provided that the above
copyright notice and this permission notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.
```

Den Conformer bildet `atem.py` nach dem Aufbau von `torchaudio.models.Conformer` nach
(torchaudio, BSD-2-Clause), ohne dessen Code zu übernehmen. `tests/atem_referenz.py` erzeugt
die Referenzwerte der Tests mit PyTorch, torchaudio und librosa, die dafür von Hand installiert
werden; `requirements.txt` enthält sie nicht.

### Rechenweg für Windows (`werkzeuge/qwen3_tts_gguf/`)

Der Ordner ist aus [Qwen3-TTS-GGUF](https://github.com/HaujetZhao/Qwen3-TTS-GGUF) übernommen
(Commit `74feb581`, nur `qwen3_tts_gguf/inference/` ohne die Teile für Wiedergabe, Aufnahme,
Stapelbetrieb und PyTorch) und angepasst; welche Abweichungen es gibt, steht im Docstring von
`werkzeuge/qwen3_tts_gguf/__init__.py`. Die Lizenz liegt daneben als `LICENSE`:

```
Qwen3-TTS-GGUF, https://github.com/HaujetZhao/Qwen3-TTS-GGUF

MIT License

Copyright (c) 2026 HaujetZhao

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

`inference/utils/mel.py` darin rechnet nach eigener Angabe Mel-Filter und Spektrum wie librosa;
ob Code übernommen wurde, ist nicht geprüft. Die Lizenz von librosa (ISC) steht oben bei der
Atemerkennung.

## Bei der Einrichtung oder beim ersten Lauf geholt

Diese Bestandteile liegen nicht im Repo und werden nicht mit ihm weitergegeben. Es
gelten die Bedingungen der jeweiligen Quelle.

### Modelle (von Hugging Face, nach `~/.cache/huggingface/`)

| Modell | Zweck | Lizenz |
|--------|-------|--------|
| [`mlx-community/Qwen3-TTS-12Hz-1.7B-Base-8bit`](https://huggingface.co/mlx-community/Qwen3-TTS-12Hz-1.7B-Base-8bit) | Sprachausgabe mit Stimmklon | Apache 2.0 |
| [`DongYANG/Respiro-en`](https://huggingface.co/DongYANG/Respiro-en) | Atemzüge erkennen | MIT |
| [`fidpa/stimmwerk-qwen3-tts-1.7b-base-gguf`](https://huggingface.co/fidpa/stimmwerk-qwen3-tts-1.7b-base-gguf) (nur unter Windows) | Sprachausgabe mit Stimmklon über llama.cpp; aus `Qwen/Qwen3-TTS-12Hz-1.7B-Base` umgewandelt (GGUF und ONNX), Herkunft und Prüfsummen in der Modellkarte | Apache 2.0 (Copyright 2026 Alibaba Cloud) |

### Python-Pakete (aus `requirements.txt`, über pip oder uv)

| Paket | Zweck | Lizenz |
|-------|-------|--------|
| [mlx-audio](https://github.com/Blaizzy/mlx-audio) | Qwen3-TTS auf MLX | MIT |
| [MLX](https://github.com/ml-explore/mlx) | Rechnen auf dem Grafikprozessor des Macs | MIT |
| [PyMuPDF](https://github.com/pymupdf/PyMuPDF) | Text aus PDFs | AGPL-3.0 oder kommerziell |
| [SciPy](https://github.com/scipy/scipy) | Atemerkennung (Resampling, Filter) | BSD-3-Clause, mit Bestandteilen unter weiteren freien Lizenzen |
| [transformers](https://github.com/huggingface/transformers), huggingface-hub | Modelle laden | Apache 2.0 |
| [NumPy](https://github.com/numpy/numpy) | Audiodaten | BSD-3-Clause, mit Bestandteilen unter weiteren freien Lizenzen |
| [soundfile](https://github.com/bastibe/python-soundfile) | WAV lesen und schreiben | BSD-3-Clause |
| [sounddevice](https://github.com/spatialaudio/python-sounddevice) | Wiedergabe des Sprechdienstes, bringt PortAudio mit | MIT; PortAudio ebenfalls MIT |

PyMuPDF ist der Grund für die AGPL dieses Repos. Die Lizenzangaben stammen aus den
Paketdaten der getesteten Versionen (24.10.2026, sounddevice 26.11.2026, SciPy 30.11.2026).

### Zusätzlich unter Linux (aus `requirements-linux.txt`)

| Paket | Zweck | Lizenz |
|-------|-------|--------|
| [mlx-cuda-13](https://pypi.org/project/mlx-cuda-13/) | MLX über CUDA auf einer NVIDIA-Karte | MIT |
| nvidia-cublas, -cuda-runtime, -cuda-nvrtc, -cudnn-cu13, -cufft, -cusolver, -cusparse, -nccl-cu13, -nvjitlink | CUDA-Bibliotheken, die mlx-cuda-13 nachlädt | proprietär (NVIDIA, `LicenseRef-NVIDIA-Proprietary`) |

Die NVIDIA-Bibliotheken installiert pip oder uv beim
Einrichten von PyPI; dieses Repo enthält und verteilt sie nicht. Angaben aus den Paketdaten
der getesteten Versionen (30.11.2026). Unter Linux kommen ffmpeg, pandoc, tesseract und
PortAudio (`libportaudio2`, MIT) aus der Paketverwaltung des Systems.

### Zusätzlich unter Windows (aus `requirements-windows.txt` und von GitHub)

| Bestandteil | Zweck | Lizenz |
|-------------|-------|--------|
| [ONNX Runtime](https://github.com/microsoft/onnxruntime) | Decoder und Encoder auf der CPU | MIT |
| [gguf](https://pypi.org/project/gguf/) | GGUF-Dateien lesen | MIT |
| [tokenizers](https://github.com/huggingface/tokenizers) | Text in Token | Apache 2.0 |
| [llama.cpp](https://github.com/ggml-org/llama.cpp) b10621 (`llama-b10621-bin-win-vulkan-x64.zip`, nur die DLLs, nach `.venv/llama/`) | Talker und Predictor auf der Grafikkarte über Vulkan | MIT |
| LLVM OpenMP (`libomp.dll`, in derselben ZIP) | Rechnen auf mehreren CPU-Kernen | Apache 2.0 mit LLVM-Ausnahme |

Die ZIP holt `einrichten.sh` von der Release-Seite von llama.cpp und prüft ihre SHA-256. Die
übrigen Pakete von `requirements.txt` gelten unter Windows wie oben, ohne mlx, mlx-audio,
transformers und sounddevice. Programme kommen dort über winget: ffmpeg mit ffplay (Build von
Gyan, GPL) und die Visual-C++-Laufzeit von Microsoft.

### Programme (über Homebrew)

`ffmpeg` (LGPL oder GPL, je nach Build), `pandoc` (GPL-2.0 oder neuer), optional
`tesseract` (Apache 2.0). Stimmwerk ruft sie als eigene Programme auf.

## In der Mac-App enthalten

Das DMG der Mac-App (`app/`) gibt weiter, was oben nur geholt wird: ein eigenes Python und die
Pakete aus `app/pakete.lock`, ohne PyMuPDF. Die
Lizenzdateien der Pakete legt `app/bauen.sh` in `Stimmwerk.app/Contents/Resources/Lizenzen/`
ab. kernels, sentencepiece und tokenizers bringen keine eigene mit; der Text der Apache-Lizenz 2.0,
unter der sie stehen, liegt dort bei transformers. Die Modelle lädt auch die App erst beim ersten Start. Der Quelltext der App ist der Tag
der jeweiligen Release, samt `app/bauen.sh`, `app/signieren.sh` und `app/pakete.lock`.

| Bestandteil | Lizenz |
|-------------|--------|
| Python 3.12 ([python-build-standalone](https://github.com/astral-sh/python-build-standalone)), samt den Bibliotheken des Builds (unter anderem OpenSSL, SQLite, libffi, zlib, xz, bzip2, mpdecimal) | PSF-2.0; die Bibliotheken unter ihren eigenen freien Lizenzen, aufgeführt im Python-Ordner des Bundles |
| MLX, mlx-metal, mlx-audio, miniaudio, sounddevice mit PortAudio, cffi, pydantic, pydantic-core, PyYAML, rich, typer, anyio, h11, filelock, truststore, markdown-it-py, mdurl, annotated-types, annotated-doc, typing-inspection, urllib3, charset-normalizer, tomlkit | MIT (cffi MIT-0) |
| transformers, tokenizers, safetensors, huggingface-hub, hf-xet, kernels, sentencepiece, packaging, requests | Apache 2.0 (packaging wahlweise BSD-2-Clause) |
| NumPy, SciPy, soundfile, click, fsspec, idna, pycparser, httpx2, httpcore2, Pygments, Jinja2, MarkupSafe | BSD (NumPy mit Teilen unter 0BSD, MIT, Zlib und CC0) |
| certifi | MPL-2.0 |
| regex | Apache 2.0 und CNRI-Python |
| tqdm | MPL-2.0 und MIT |
| typing_extensions | PSF-2.0 |
| shellingham | ISC |
| libsndfile 1.2.2 mit LAME und mpg123 (in soundfile, für WAV und MP3) | LGPL-2.1 oder neuer |
| libgfortran und libgcc_s (in SciPy) | GPL-3.0 mit GCC Runtime Library Exception |
| libquadmath (in SciPy) | LGPL-2.1 oder neuer |

**LGPL-Bibliotheken:** Sie liegen als eigene, dynamisch geladene Dateien im Bundle
(`site-packages/_soundfile_data/libsndfile_arm64.dylib`, `site-packages/scipy/.dylibs/libquadmath.0.dylib`) und lassen
sich gegen eine eigene Fassung tauschen; danach muss das Bundle neu signiert werden, sonst
startet macOS es nicht. Quelltext: [libsndfile 1.2.2](https://github.com/libsndfile/libsndfile/releases/tag/1.2.2),
gebaut mit LAME und mpg123 über [libsndfile-binaries](https://github.com/bastibe/libsndfile-binaries);
libquadmath gehört zu [GCC](https://gcc.gnu.org/). Auf Anfrage über die Issues dieses Repos
nennen wir die genauen Quellstände.

Die Paketliste stammt aus dem Bundle selbst (`importlib.metadata`, 17.12.2026).
