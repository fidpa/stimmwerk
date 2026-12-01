"""Qwen3-TTS über llama.cpp und ONNX Runtime, übernommen für stimmwerk unter Windows.

Herkunft: https://github.com/HaujetZhao/Qwen3-TTS-GGUF, Commit
74feb581bc8cefb835fc608107e857036d7580a1 (19.09.2026), MIT-Lizenz (Datei LICENSE daneben).
Übernommen ist nur `qwen3_tts_gguf/inference/` ohne `capturer.py`, `batch.py`,
`workers/speaker.py` und `workers/recorder.py`. Importiert wird das Paket nur unter Windows,
über `werkzeuge/qwen_gguf.py`.

Abweichungen vom Original:
- Kein Datei-Logger und kein Ordner `log/`; wer Meldungen braucht, hängt einen Handler an den
  Logger `qwen3_tts_gguf` (so `qwen_gguf.py` für den Gerätenachweis).
- `workers/__init__.py` und `proxy.py` ohne Abspiel- und Aufnahmeprozess; stimmwerk spielt selbst.
- `llama.py` lädt die DLLs erst auf Aufruf von `init(dll_ordner)`, nicht beim Import, und sucht die
  ggml-Backends in diesem Ordner statt über `os.chdir`. Der Decoder-Prozess lädt llama.cpp nicht.
- `engine.py` nimmt die Dateinamen als Parameter und wirft bei jedem Fehler beim Laden.
- `workers/decoder.py` und `proxy.py` melden Fehler des Decoder-Prozesses als Ausnahme, statt
  abgeschnittenen oder leeren Ton zu liefern; der Decoder-Prozess endet mit seinem Elternprozess.
- `stream.py`: `clone` und `set_voice` werfen statt `None` zu liefern; ein Abbruch-Ereignis wird
  je Schritt geprüft.
- Keine Ausgaben über `print`.

Der Code folgt nicht den Regeln von stimmwerk (deutsche Texte, enge Ausnahmen, ruff); er bleibt
nah am Original, damit ein Abgleich mit neuen Fassungen einfach ist.
"""

import logging

logger = logging.getLogger("qwen3_tts_gguf")
logger.setLevel(logging.DEBUG)
logger.propagate = False
if not logger.handlers:
    logger.addHandler(logging.NullHandler())

__all__ = ['logger', 'inference']
