"""
zeiten.py - Zeitmarken von qwen.py --zeiten in Sekunden, so wie sie in der MP3 liegen

Wird von vorlesen.sh -z nach der fertigen MP3 aufgerufen.

Usage:
    python3 werkzeuge/zeiten.py --stimme NAME --tempo T ROH.json TEXT.txt ZIEL.json

qwen.py zählt die Samples der WAV, bevor vorlesen.sh das Tempo mit atempo ändert. atempo
verkürzt die Länge um den Faktor 1/T, deshalb wird jeder Wert durch T geteilt. Bei Tempo
1.0 läuft atempo gar nicht, die Werte sind dann exakt.

Ins Ergebnis kommen Stimme, Tempo, Gesamtdauer (samt Pause nach dem letzten Stück) und die
Prüfsumme des Eingabetexts (SHA-256 über die Bytes der Datei). Ein Verbraucher erkennt damit
eine Zeitdatei, die nicht mehr zum Text gehört. Braucht nur die Standardbibliothek.
"""

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path


def umrechnen(roh: dict, tempo: float, stimme: str, text: bytes) -> dict:
    """Rohzeiten in Samples (qwen.py) -> Sekunden in der MP3, auf Millisekunden gerundet."""
    rate = roh["abtastrate"]

    def sekunden(samples: int) -> float:
        return round(samples / rate / tempo, 3)

    return {
        "stimme": stimme,
        "tempo": tempo,
        "dauer": sekunden(roh["gesamt"]),
        "pruefsumme": hashlib.sha256(text).hexdigest(),
        "stuecke": [{"text": s["text"], "absatzende": s["absatzende"],
                     "beginn": sekunden(s["beginn"]), "ende": sekunden(s["ende"])}
                    for s in roh["stuecke"]],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Zeitmarken von qwen.py in Sekunden umrechnen")
    parser.add_argument("--stimme", required=True)
    parser.add_argument("--tempo", type=float, required=True)
    parser.add_argument("roh", type=Path, help="Ausgabe von qwen.py --zeiten")
    parser.add_argument("text", type=Path, help="Eingabetext von qwen.py")
    parser.add_argument("ziel", type=Path, help="Zeitdatei (JSON)")
    args = parser.parse_args()
    if not 0.5 <= args.tempo <= 2.0:
        print(f"Tempo {args.tempo} liegt nicht zwischen 0.5 und 2.0", file=sys.stderr)
        return 1

    ergebnis = umrechnen(json.loads(args.roh.read_text(encoding="utf-8")), args.tempo,
                         args.stimme, args.text.read_bytes())
    # Über eine temporäre Datei: Ein Abbruch beim Schreiben hinterlässt sonst eine halbe
    # Zeitdatei neben einer fertigen MP3.
    tmp = args.ziel.with_name(args.ziel.name + ".tmp")
    tmp.write_text(json.dumps(ergebnis, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    os.replace(tmp, args.ziel)
    return 0


if __name__ == "__main__":
    sys.exit(main())
