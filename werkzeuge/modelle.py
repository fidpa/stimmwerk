"""
modelle.py - Sprachmodelle prüfen und laden, mit Fortschritt für die Mac-App

Lädt dieselben Dateien wie der Sprechdienst beim ersten Start (mlx-audio, load_model) in denselben
Cache von Hugging Face (~/.cache/huggingface, HF_HOME setzt einen anderen). Der Dienst lädt sie
ohnehin selbst; dieser Befehl macht das vorab, mit Fortschritt und klaren Fehlern, damit die
erste Antwort nicht minutenlang stumm bleibt. Unter Windows lädt der Dienst nichts selbst: Die
Modelldateien von qwen_gguf.py (feste Liste in fester Revision) kommen nur über diesen Befehl,
den einrichten.sh aufruft.

Usage:
    .venv/bin/python werkzeuge/modelle.py pruefen [--json]
    .venv/bin/python werkzeuge/modelle.py laden [--json]

    pruefen  Liegen alle Modelle vollständig im Cache? Fragt das Netz nicht.
    laden    Lädt, was fehlt. Mit --json eine JSON-Zeile je Ereignis:
               {"ereignis": "start", "modell": REPO, "gesamt": BYTES}
               {"ereignis": "fortschritt", "modell": REPO, "geladen": BYTES, "gesamt": BYTES}
               {"ereignis": "fertig"} oder {"ereignis": "fehler", "meldung": TEXT}

Exit-Codes: 0 vollständig oder fertig geladen, 1 Fehler (ohne Netz, zu wenig Platz, Download
gescheitert, Empfänger der Ausgabe weg), 2 falscher Aufruf, 3 pruefen: es fehlt etwas,
130 abgebrochen (Strg-C, „Abbrechen“ in der Mac-App).

Hugging Face setzt eine abgebrochene Datei nicht fort (huggingface_hub#4196): Wer laden
abbricht, lädt die angefangene Datei beim nächsten Mal neu. Reste davon (*.incomplete) räumt
der nächste Aufruf von laden weg.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import sys
import threading
from pathlib import Path

import qwen
import sperre

# Respiro-en für die Atemerkennung; atem.py lädt sie beim Start des Dienstes auch selbst
ATEM_MODELL = ("DongYANG/Respiro-en", ["respiro-en.pt"], None)
RESERVE = 500 * 1024 * 1024  # Bytes, die nach dem Download frei bleiben sollen
TAKT = 0.5  # Sekunden zwischen zwei Meldungen des Fortschritts
HUB = ("huggingface.co", 443)


def modelle() -> list[tuple[str, list[str], str | None]]:
    """(Repo, Muster der Dateien, Revision oder None) für jedes Modell, das der Dienst braucht."""
    if qwen.WINDOWS:
        import qwen_gguf
        return [(qwen_gguf.MODEL, list(qwen_gguf.MODELL_DATEIEN), qwen_gguf.MODEL_REVISION),
                ATEM_MODELL]
    from mlx_audio.utils import DEFAULT_ALLOW_PATTERNS  # dieselben Muster wie load_model
    return [(qwen.MODEL, list(DEFAULT_ALLOW_PATTERNS), None), ATEM_MODELL]


def cache_ordner(repo: str) -> Path:
    from huggingface_hub import constants
    from huggingface_hub.file_download import repo_folder_name
    return Path(constants.HF_HUB_CACHE) / repo_folder_name(repo_id=repo, repo_type="model")


def geladen(ordner: Path) -> int:
    """Bytes, die für dieses Modell schon im Cache liegen, angefangene Dateien eingeschlossen.

    Gezählt wird blobs/. Unter Windows ohne Entwicklermodus legt huggingface_hub keine Symlinks
    an, sondern kopiert nach snapshots/; dort zählt dann snapshots/ (ohne Doppelzählung, weil
    blobs/ in dem Fall nur angefangene Dateien hält)."""
    summe = 0
    ordner_liste = [ordner / "blobs"]
    if sys.platform == "win32":
        ordner_liste.append(ordner / "snapshots")
    for basis in ordner_liste:
        for datei in basis.rglob("*"):
            try:
                if datei.is_file() and not datei.is_symlink():
                    summe += datei.stat().st_size
            except OSError:
                pass  # gerade fertig geworden und umbenannt
    return summe


def reste_wegraeumen(ordner: Path) -> int:
    """Angefangene Dateien eines früheren, abgebrochenen Downloads löschen; ihre Zahl.

    Nur solche, deren Sperre frei ist: huggingface_hub lädt nach blobs/ETAG.ZUFALL.incomplete
    und hält dabei .locks/ORDNER/ETAG.lock (flock, huggingface_hub 2.3.0). Lädt der Dienst
    gerade selbst, etwa nach dem Vorstart, bleibt seine Datei liegen."""
    sperren = ordner.parent / ".locks" / ordner.name
    weg = 0
    for datei in (ordner / "blobs").glob("*.incomplete"):
        try:
            fd = os.open(sperren / f"{datei.name.split('.')[0]}.lock", os.O_RDWR)
        except FileNotFoundError:
            fd = None
        try:
            if fd is not None and not sperre.versuchen(fd):
                continue  # wird gerade geladen
            datei.unlink(missing_ok=True)
            weg += 1
        except PermissionError:
            pass  # unter Windows: noch von einem Download geöffnet
        finally:
            if fd is not None:
                os.close(fd)
    return weg


def vollstaendig(repo: str, muster: list[str], revision: str | None = None) -> bool:
    """Ob der Cache alle Dateien hat, die zu den Mustern gehören, ohne das Netz zu fragen.

    Ohne die Dateiliste im Cache (trees/; sie fehlt nach hf_hub_download, so lädt atem.py
    Respiro-en, und nach älteren Fassungen von huggingface_hub) gibt snapshot_download den
    Ordner zurück, wie er ist, auch halb geladen. Dann lassen sich nur feste Dateinamen
    prüfen; mit Mustern wie *.json gilt das Modell als unvollständig, und laden holt die Liste
    mit dem Rest."""
    from huggingface_hub import errors, get_cached_repo_tree, snapshot_download
    try:
        get_cached_repo_tree(repo, revision=revision)
        liste = True
    except errors.CachedRepoTreeNotFoundError:
        liste = False
    if not liste and any(set("*?[") & set(m) for m in muster):
        return False
    try:
        ordner = Path(snapshot_download(repo, revision=revision, allow_patterns=muster,
                                        local_files_only=True))
    except (errors.LocalEntryNotFoundError, errors.IncompleteSnapshotError):
        return False
    return liste or all((ordner / m).is_file() for m in muster)


def gesamt(repo: str, muster: list[str], revision: str | None = None) -> tuple[int, int]:
    """Größe aller Dateien, die zu den Mustern gehören, laut den Metadaten des Hubs, und wie
    viel davon schon fertig im Cache liegt."""
    from huggingface_hub import HfApi
    from huggingface_hub.utils import filter_repo_objects
    info = HfApi().model_info(repo, revision=revision, files_metadata=True)
    dateien = {s.rfilename: s.size or 0 for s in info.siblings or []}
    namen = list(filter_repo_objects(dateien, allow_patterns=muster))
    stand = cache_ordner(repo) / "snapshots" / (info.sha or "")
    fertig = sum(dateien[n] for n in namen if info.sha and (stand / n).is_file())
    return sum(dateien[n] for n in namen), fertig


def hub_erreichbar(frist: float = 5.0) -> bool:
    try:
        with socket.create_connection(HUB, timeout=frist):
            return True
    except OSError:
        return False


def frei(ordner: Path) -> int:
    """Freier Platz auf dem Laufwerk des Caches; der Ordner selbst muss noch nicht existieren."""
    pfad = ordner
    while not pfad.exists():
        pfad = pfad.parent
    return shutil.disk_usage(pfad).free


class Ausgabe:
    """Ereignisse als JSON-Zeilen (--json) oder als Text für das Terminal."""

    def __init__(self, als_json: bool):
        self.als_json = als_json

    def melden(self, ereignis: str, **felder) -> None:
        if self.als_json:
            print(json.dumps({"ereignis": ereignis, **felder}, ensure_ascii=False), flush=True)
            return
        if ereignis == "start":
            print(f"Lade {felder['modell']} ({felder['gesamt'] / 1e9:.1f} GB)", flush=True)
        elif ereignis == "fortschritt":
            print(f"\r  {felder['geladen'] / 1e9:.2f} von {felder['gesamt'] / 1e9:.2f} GB",
                  end="", flush=True)
        elif ereignis == "fertig":
            print("\nAlle Modelle liegen im Cache.", flush=True)
        elif ereignis == "fehler":
            print(f"\nFEHLER: {felder['meldung']}", file=sys.stderr, flush=True)


def zaehler_klasse(stand: dict[str, int], stumm):
    """tqdm-Klasse für snapshot_download, die mitzählt statt anzuzeigen.

    Die Größe der Dateien im Cache taugt nicht als Fortschritt: Mit hf_xet erscheint eine Datei
    erst am Ende auf der Platte (gemessen am 29.11.2026, 35 MB auf einen Schlag).
    snapshot_download meldet die Bytes über zwei Leisten, „Reconstructing“ für das, was auf die
    Platte geschrieben ist, und „Downloading bytes“ für das, was aus dem Netz kam. Eine Unterklasse
    des echten tqdm, nicht der von huggingface_hub: Einer solchen gibt huggingface_hub die
    Argumente unverändert weiter, ohne disable und name. Die Leisten schreiben nach stumm
    (/dev/null, vom Aufrufer geöffnet und geschlossen)."""
    from tqdm import tqdm

    sperre = threading.Lock()  # snapshot_download lädt mit mehreren Fäden

    class Zaehler(tqdm):
        def __init__(self, *args, **kwargs):
            beschreibung = str(kwargs.get("desc") or "")
            art = ("geschrieben" if beschreibung.startswith("Reconstruct") else
                   "uebertragen" if beschreibung.startswith("Downloading") else "")
            # Vor super().__init__, das schon update aufrufen kann
            self.stimmwerk_art = art if kwargs.get("unit") == "B" else ""
            kwargs["file"] = stumm
            super().__init__(*args, **kwargs)

        def update(self, n=1):
            if self.stimmwerk_art:
                with sperre:
                    stand[self.stimmwerk_art] = stand.get(self.stimmwerk_art, 0) + int(n or 0)
            return super().update(n)

    return Zaehler


def laden_eines(repo: str, muster: list[str], ausgabe: Ausgabe,
                revision: str | None = None) -> str | None:
    """Ein Modell laden, Fortschritt melden; None oder die Fehlermeldung."""
    ordner = cache_ordner(repo)
    try:
        ziel, fertig = gesamt(repo, muster, revision)
    except Exception as e:  # httpx, Fehler des Hubs: jeder soll als ein Satz ankommen
        if not hub_erreichbar():
            return "Keine Verbindung zu Hugging Face. Netz prüfen und erneut versuchen."
        return f"Metadaten von {repo} nicht lesbar: {e}"
    noetig = ziel - fertig + RESERVE
    if frei(ordner) < noetig:
        return (f"Zu wenig Platz: {frei(ordner) / 1e9:.1f} GB frei, nötig sind "
                f"{noetig / 1e9:.1f} GB für {repo}.")
    ausgabe.melden("start", modell=repo, gesamt=ziel)
    fehler: list[BaseException] = []
    stand: dict[str, int] = {}

    def holen() -> None:
        try:
            from huggingface_hub import snapshot_download
            with open(os.devnull, "w") as stumm:  # dorthin statt ins Terminal
                snapshot_download(repo, revision=revision, allow_patterns=muster,
                                  tqdm_class=zaehler_klasse(stand, stumm))
        except BaseException as e:  # im Faden gefangen, im Hauptfaden gemeldet
            fehler.append(e)

    faden = threading.Thread(target=holen, daemon=True)
    faden.start()
    while faden.is_alive():
        # Geschrieben passt zu den Dateigrößen; übertragen läuft früher los, ist aber durch
        # Kompression und Deduplizierung kleiner. Das größere von beiden, dazu was schon fertig
        # dalag (dafür zählt snapshot_download nichts), höchstens das Ziel
        fortschritt = fertig + max(stand.get("geschrieben", 0), stand.get("uebertragen", 0))
        ausgabe.melden("fortschritt", modell=repo, geladen=min(fortschritt, ziel), gesamt=ziel)
        faden.join(TAKT)
    if fehler:
        if not hub_erreichbar():
            return ("Verbindung zu Hugging Face abgebrochen. Erneut versuchen übernimmt die "
                    "fertigen Dateien, die angefangene lädt neu.")
        return f"Download von {repo} gescheitert: {fehler[0]}"
    ausgabe.melden("fortschritt", modell=repo, geladen=ziel, gesamt=ziel)
    return None


def laden(als_json: bool) -> int:
    ausgabe = Ausgabe(als_json)
    for repo, muster, revision in modelle():
        ordner = cache_ordner(repo)
        ordner.mkdir(parents=True, exist_ok=True)
        # Zwei gleichzeitige Läufe (App und Terminal) teilten sich die angefangenen Dateien
        with open(ordner / ".stimmwerk-laden.lock", "w") as datei:
            if not sperre.versuchen(datei):
                ausgabe.melden("fehler", meldung=f"{repo} wird schon geladen.")
                return 1
            if vollstaendig(repo, muster, revision):
                continue
            reste_wegraeumen(ordner)
            meldung = laden_eines(repo, muster, ausgabe, revision)
        if meldung:
            ausgabe.melden("fehler", meldung=meldung)
            return 1
    ausgabe.melden("fertig")
    return 0


def pruefen(als_json: bool) -> int:
    from huggingface_hub import constants
    ergebnis = [{"modell": repo, "vollstaendig": vollstaendig(repo, muster, revision),
                 "geladen": geladen(cache_ordner(repo))} for repo, muster, revision in modelle()]
    alle = all(m["vollstaendig"] for m in ergebnis)
    if als_json:
        print(json.dumps({"vollstaendig": alle, "cache": constants.HF_HUB_CACHE,
                          "modelle": ergebnis}, ensure_ascii=False))
    else:
        for m in ergebnis:
            stand = "vollständig" if m["vollstaendig"] else "fehlt oder unvollständig"
            print(f"{m['modell']}: {stand} ({m['geladen'] / 1e9:.2f} GB im Cache)")
    return 0 if alle else 3


def main() -> int:
    parser = argparse.ArgumentParser(description="Sprachmodelle prüfen und laden")
    parser.add_argument("befehl", choices=["pruefen", "laden"])
    parser.add_argument("--json", action="store_true", help="JSON statt Text, für die Mac-App")
    args = parser.parse_args()
    return pruefen(args.json) if args.befehl == "pruefen" else laden(args.json)


if __name__ == "__main__":
    try:
        sys.exit(main())
    # os._exit statt sys.exit: Python wartete beim Beenden auf die Threads von huggingface_hub, und
    # der Download liefe weiter, bis die 3 GB da sind (gemessen am 31.12.2026). Nichts geht
    # verloren: Ausgabe.melden schreibt jede Zeile sofort, die Sperre löst das System
    except KeyboardInterrupt:
        os._exit(130)
    except BrokenPipeError:  # die App ist beendet
        os._exit(1)
