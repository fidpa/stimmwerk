"""
hook_einrichtung.py - Einrichtung des Gesprächsmodus: eintragen, austragen, einstellen, pruefen

Gehört zu claude_sprechen.py und läuft nur von dort: _einrichtung() lädt dieses Modul erst, wenn
einer der vier Befehle aufgerufen ist. Kein Hook braucht es. Aufrufe und Optionen stehen im Kopf
von claude_sprechen.py, einen eigenen Einstieg gibt es hier nicht.

Was Hooks und Einrichtung gemeinsam nutzen (HOOKS, die Einträge in settings.json, die
Einstellungsdatei, der Schalter je Gerät), steht in claude_sprechen.py. Der Zugriff lautet immer
claude_sprechen.NAME, ohne eigenen Namen dafür und ohne Zuweisung: So gilt der Wert von jetzt, und
kein lokaler Name verdeckt ihn.

Nur Standardbibliothek, ab Python 3.9 wie claude_sprechen.py.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import sys
import time
from pathlib import Path
from typing import IO

import claude_sprechen

FRAGE_MATCHER = "AskUserQuestion|ExitPlanMode"
# Wie sprechdienst.py; ein Test hält beide gleich. Außerhalb lehnt der Dienst jeden Auftrag ab
TEMPO_BEREICH = (0.5, 2.0)
LAUTER_BEREICH = (0, 15)  # dB, wie MAX_LAUTER im Dienst
# Unter Windows: ab diesem Faktor aus der Probe von einrichten.sh spricht der Gesprächsmodus ohne
# Pausen (wie FAKTOR_FLUESSIG in werkzeuge/qwen_gguf.py)
WINDOWS_FLUESSIG = 1.3
# Für pruefen: Beginn und Frist auf einer Zeile; die Ersetzung ohne Anführungszeichen trennt sie
FERN_STUMM_LESEN = (f"if [ -e {claude_sprechen.FERN_STUMM} ]; then "
                    f"echo {claude_sprechen.STUMM} $(sed -n 1,2p {claude_sprechen.FERN_STUMM}); fi")
# Für pruefen: dieselbe Suche, nur den Namen ausgeben statt abzuspielen, dazu die Sperre
FERN_PLAYER_NAME = (claude_sprechen.FERN_PATH
                    + re.sub(r"exec (\S+)[^;]*;", r"printf %s \1;", claude_sprechen.SPIELER_WAHL)
                    + f"; if {claude_sprechen.SPERRE_DA}; then echo ' mit Sperre'; "
                    "else echo ' ohne Sperre (kein python3)'; fi")
HOOKS_NOETIG = ("Stop", "UserPromptSubmit")
# Trägt eintragen immer ein. StopFailure ist nicht nötig, schließt aber dieselbe Lücke wie der
# Ersatzsatz am Ende eines Zugs: Ohne ihn bleibt ein Abbruch durch Fehler still
HOOKS_GRUND = (*HOOKS_NOETIG, "StopFailure")
# Die Ansage beim Warten (eintragen --ansage-warten): drei Hooks, die sich gegenseitig entdoppeln
HOOKS_WARTEN = ("Notification", "PreToolUse", "PermissionRequest")
# Zwischensätze sprechen und die Sprechmarke in Apps zeigen (eintragen --anzeige, Schalter
# SPRECHEN_ZWISCHENDURCH und marke). Nicht im Grundbestand:
# Claude Code wartet bei jedem Zeilenstapel im Terminal auf den Hook, rund 0,06 s je Zeile
HOOKS_ANZEIGE = ("MessageDisplay",)
# Gelten nur aus der Einstellungsdatei: Sie liest die App oder der Dienst, die ohne die Umgebung
# von Claude Code laufen; env und Präfix überstimmen sie nicht
NUR_DATEI = (claude_sprechen.STUMM_DAUER, claude_sprechen.MIKROFON_IGNORIEREN)
# Variablen, die zwischen den Hooks gleich sein müssen, die sie nutzen; True: sonst ein Fehler.
# Der Prompt-Hook braucht den Fernbetrieb für den Stopp auf dem Mac, die Gerätewahl nicht
VERGLEICH = (
    (("SPRECHEN_ENTFERNT", "SPRECHEN_ENTFERNT_REPO"),
     ("Stop", "StopFailure", "UserPromptSubmit", *HOOKS_WARTEN), True),
    (("SPRECHEN_GERAETE", "SPRECHEN_LEERLAUF"), ("Stop", "StopFailure", *HOOKS_WARTEN), True),
    (("SPRECHEN_STIMME", "SPRECHEN_STIMMEN", "SPRECHEN_ANSAGE", "SPRECHEN_TEMPO",
      "SPRECHEN_LAUTER"), ("Stop", "StopFailure", *HOOKS_WARTEN), False),
    # Der Prompt-Hook schaltet Projekte stumm und ins Solo, dafür braucht er denselben Namen
    (("SPRECHEN_NAMEN",), ("Stop", "StopFailure", "UserPromptSubmit", *HOOKS_WARTEN), False),
)
MIKROFON_AUSNEHMEN = (f"ein Programm, das es dauerhaft hält, nimmt einstellen "
                      f"{claude_sprechen.MIKROFON_IGNORIEREN}=… mit seiner Bundle-ID aus")
# Felder je Ereignis, wie in README.md daneben: Stop, StopFailure und die Hooks beim Warten
# asynchron, damit Claude Code nicht wartet, sie entscheiden nichts; UserPromptSubmit mit kurzer
# Frist, weil es die Eingabe aufhält
HOOK_FELDER: dict[str, dict] = {
    "Stop": {"async": True},
    "UserPromptSubmit": {"timeout": 10},
    "SessionStart": {},
    "Notification": {"async": True},
    "PreToolUse": {"async": True},
    "PermissionRequest": {"async": True},
    "StopFailure": {"async": True},
    # Nicht asynchron: Claude Code zeigt, was der Hook ausgibt. Kurze Frist, weil die Anzeige
    # wartet; danach gilt das Original
    "MessageDisplay": {"timeout": 2},
}
NOTIFICATION_MATCHER = "permission_prompt|elicitation_dialog|elicitation_url_dialog"
MATCHER = {"Notification": NOTIFICATION_MATCHER, "PreToolUse": FRAGE_MATCHER}
# Hook-Skript von voicemill, dem englischen Port. Es liest auch die Marke dieses Skripts (und
# dieses die seine); sind beide eingetragen, spräche jede Antwort zweimal. Im Port steht hier
# umgekehrt der Pfad dieses Skripts
PORT_SKRIPT = "integrations/claude-code/claude_speak.py"
EINRICHTEN_SPERRE = "einrichten.lock"  # _allein für settings.json samt Link
EINSTELLEN_SPERRE = "einstellen.lock"  # _allein für die Einstellungsdatei
SPERRE_WARTEN = 10.0  # Sekunden; beide sind nur für einen Schreibvorgang gesperrt
PLAN_VERALTET = ("settings.json, der Link oder die Optionen sind anders als beim Plan; den Plan "
                 "neu holen und dann anwenden")
SICHERUNGEN = 5  # so viele Sicherungen von settings.json behält die Einrichtung


def _allein(name: str) -> IO[str]:
    """Sperre über Lesen, Ändern und Schreiben einer Datei, die auch das Menü der App und andere
    Sitzungen ändern: Sonst verlöre der frühere Schreiber seine Änderung, und beide meldeten
    Erfolg. Gilt, bis der Aufrufer die Datei schließt (with). Sie liegt neben player.lock und
    nicht neben der geänderten Datei, deren Ordner oft ein Repo mit Dotfiles ist."""
    pfad = claude_sprechen.player_sperre().with_name(name)
    pfad.parent.mkdir(parents=True, exist_ok=True)
    datei = open(pfad, "w", encoding="utf-8")
    try:
        claude_sprechen._sperren(datei, SPERRE_WARTEN)
    except BaseException:
        datei.close()
        raise
    return datei


def _seit(sekunden: float) -> str:
    return f" seit {time.strftime('%d.%m. %H:%M', time.localtime(sekunden))}" if sekunden else ""


# --- pruefen -----------------------------------------------------------------------------

def geltender_wert(name: str, datei: dict[str, str], umgebung: dict[str, str],
                   praefixe: dict[str, dict[str, str]]) -> str | None:
    """Wert, mit dem der Stop-Hook läuft: die Einstellungsdatei, darüber env aus settings.json,
    darüber das Präfix vor dem Stop-Hook; None, wenn keines ihn setzt. Dieselbe Reihenfolge wie
    in pruefen, ein Test hält beide gleich. Die Umgebung des Terminals kennt nur Claude Code."""
    return {**datei, **umgebung, **praefixe.get("Stop", {})}.get(name)


def lauter_gueltig(wert: str) -> bool:
    """Wie tempo_gueltig für SPRECHEN_LAUTER, eine Zahl in LAUTER_BEREICH."""
    try:
        zahl = float(wert)
    except ValueError:
        return False
    return LAUTER_BEREICH[0] <= zahl <= LAUTER_BEREICH[1]


def tempo_gueltig(wert: str) -> bool:
    """Ob der Sprechdienst das Tempo annimmt: eine Zahl in TEMPO_BEREICH. nan und inf fallen
    durch den Vergleich."""
    try:
        zahl = float(wert)
    except ValueError:
        return False
    return TEMPO_BEREICH[0] <= zahl <= TEMPO_BEREICH[1]


def _abweichungen(umgebung: dict[str, str], praefixe: dict[str, dict[str, str]],
                  datei: dict[str, str] | None = None) -> list[tuple[str, bool]]:
    """Variablen, die zwischen den Hooks abweichen, die sie nutzen, als Text und ob das ein
    Problem ist. Je Hook gilt die Einstellungsdatei, darüber env aus settings.json, darüber
    das Präfix."""
    meldungen = []
    for namen, ereignisse, problem in VERGLEICH:
        dabei = [e for e in ereignisse if e in praefixe]
        for name in namen:
            werte = {e: {**(datei or {}), **umgebung, **praefixe[e]}.get(name) for e in dabei}
            if len(set(werte.values())) > 1:
                meldungen.append((f"{name} weicht ab: " + ", ".join(
                    f"{e} {w if w is not None else '(nicht gesetzt)'}"
                    for e, w in werte.items()), problem))
    return meldungen


def _version_hier() -> str:
    # Erst VERSION (Bundle der App): Ohne Command Line Tools öffnete git einen Dialog
    try:
        version = (claude_sprechen.REPO / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        version = ""
    if version:
        return version
    rc, aus, _ = claude_sprechen._lauf(["git", "-C", str(claude_sprechen.REPO), "describe",
                                        "--tags", "--always", "--dirty"],
                                       claude_sprechen.STOPP_TIMEOUT)
    return aus.strip() if rc == 0 and aus.strip() else "unbekannt"


def _dienst(rc: int, aus: str, fehler: str) -> tuple[str, bool]:
    """Ausgabe von sprechen.sh --status als Text und ob sie ein Problem zeigt."""
    try:
        status = json.loads(aus)
    except ValueError:
        return f"sprechen.sh scheiterte ({rc}): {fehler or 'keine Ausgabe'}", True
    if not isinstance(status, dict):
        return f"sprechen.sh --status lieferte kein JSON-Objekt: {aus.strip()[:80]}", True
    zustand = status.get("zustand")
    if zustand == "aus":
        return "Dienst aus, startet beim ersten Auftrag", False
    if zustand == "fehler" or not status.get("ok"):
        return f"Dienst mit Fehler: {status.get('fehler') or zustand}", True
    text = f"Dienst {zustand}"
    if status.get("pause"):
        text += ", von Hand angehalten (taste-pause spricht weiter)"
    if status.get("version"):
        text += f", {status['version']}"
    if status.get("kern"):
        # Klon und App teilen sich den Dienst; welcher ihn gestartet hat, bestimmt, was klingt
        text += f", aus {status['kern']}"
    # Ohne Absenkung klingt jeder Atemzug; ein Dienst vor v0.20.0 kennt das Feld nicht
    if status.get("atem") in ("fehlt", "fehler"):
        return f"{text}; Atem wird nicht abgesenkt ({status['atem']}, siehe Protokoll)", True
    return text, False


def _core_audio_zeile(status) -> str | None:
    """Text, wenn der Dienst hier oder auf einem anderen Gerät ein hängendes Core Audio meldet
    (Feld core_audio), sonst None. Neu starten kann es nur der Nutzer; zuerst mit SIGTERM, denn das
    genügte am 24.12.2026, am 09.10.2026 half erst -9."""
    stand = status.get("core_audio") if isinstance(status, dict) else None
    if not isinstance(stand, dict) or stand.get("haengt") is not True:
        return None
    seit = stand.get("seit_ms")
    um = ""
    if isinstance(seit, int):
        zeit = time.localtime(seit / 1000)
        heute = time.strftime("%Y%m%d", zeit) == time.strftime("%Y%m%d")
        um = f" seit mindestens {time.strftime('%H:%M' if heute else '%d.%m. %H:%M', zeit)}"
    return (f"Core Audio antwortet{um} nicht, auf diesem Gerät klingt nichts; Antworten für andere "
            "Geräte laufen weiter. Zuerst nachsehen, ob macOS auf eine Erlaubnis wartet. Sonst "
            "sudo killall coreaudiod (kappt laufende Anrufe und Aufnahmen), und nur wenn die "
            "Meldung bleibt, sudo killall -9 coreaudiod")


def _ausgabe_pruefen(status) -> tuple[str, bool, bool] | None:
    """Zeile Ausgabe in pruefen aus dem Status des Dienstes hier: (Text, Problem, Hinweis),
    oder None, wenn nichts zu melden ist oder der Dienst das Feld nicht kennt (vor dieser
    Fassung). Eine Folge ohne Ton ist ein Problem, ein einzelner Auftrag ein Hinweis."""
    if (core_audio := _core_audio_zeile(status)) is not None:
        return core_audio, True, False
    ausgabe = status.get("ausgabe") if isinstance(status, dict) else None
    if not isinstance(ausgabe, dict):
        return None
    neustart = "sprechen.sh --beenden startet den Dienst neu"
    steht = status.get("stillstand")
    if isinstance(steht, dict) and steht.get("aufruf") == "laden":  # nur ein Dienst aus v0.56.0
        return (f"Core Audio antwortet seit {steht.get('seit_s')} s nicht, der Dienst wartet beim "
                "Laden darauf und spricht danach von selbst weiter; bleibt es dabei, hilft "
                "sudo killall coreaudiod"), True, False
    if isinstance(steht, dict):
        woran = ("der laufende Auftrag kommt nicht weiter" if steht.get("aufruf") == "auftrag"
                 else "die Tonausgabe antwortet nicht")
        return (f"Dienst steht seit {steht.get('seit_s')} s, {woran}; er startet sich selbst neu, "
                f"sonst: {neustart}"), True, False
    if ausgabe.get("haengt"):
        return (f"PortAudio hing beim Neustart, der Dienst spielt hier nichts mehr; "
                f"{neustart}"), True, False
    n = ausgabe.get("fehler_in_folge")
    seit = ausgabe.get("seit_ms")
    um = (f" seit {time.strftime('%H:%M', time.localtime(seit / 1000))}"
          if isinstance(seit, int) else "")
    meldung = f" ({ausgabe['meldung']})" if ausgabe.get("meldung") else ""
    if ausgabe.get("gestoert") and not n:
        # Die Tonausgabe ließ sich nicht laden; der nächste lokale Auftrag versucht es neu
        return (f"Tonausgabe gestört{um}{meldung}; gelieferte Aufträge laufen weiter, der nächste "
                "Auftrag hier versucht es neu"), True, False
    if ausgabe.get("gestoert"):
        return (f"Tonausgabe gestört{um}: {n} lokale Aufträge in Folge ohne Ton{meldung}; "
                f"gelieferte Aufträge laufen weiter, {neustart}"), True, False
    if isinstance(n, int) and n > 0:
        return f"zuletzt ein Auftrag ohne Ton{um}{meldung}", False, True
    erholt = status.get("erholt")
    if isinstance(erholt, dict) and isinstance(erholt.get("zeit_ms"), int):
        um = time.strftime("%d.%m. %H:%M", time.localtime(erholt["zeit_ms"] / 1000))
        datei = f", Mitschnitt {erholt['mitschnitt']}" if erholt.get("mitschnitt") else ""
        return (f"Dienst hing am {um} und hat sich selbst neu gestartet{datei}", False, True)
    neustarts = ausgabe.get("neustarts")
    if isinstance(neustarts, int) and neustarts > 0:
        return (f"Tonausgabe ok, PortAudio {neustarts}-mal neu gestartet (siehe Protokoll)",
                False, False)
    return None


def _daempfen_pruefen() -> str:
    """Zeile Dämpfen in pruefen, wenn der Schalter liegt. Ob eine Wache läuft, fragt F_GETLK auf
    ihre Sperre, ohne sie zu nehmen: Eine Wache, die gerade startet, endete sonst mit Exit 3."""
    if sys.platform != "darwin":
        return "andere Töne dämpfen geht nur unter macOS; daempfen aus räumt auf"
    staerke = f"andere Töne beim Sprechen mit {claude_sprechen.daempfung_lesen()} %"
    try:
        modul = claude_sprechen.daempfen_modul()
        laeuft, _ = modul.sperre_pruefen(
            claude_sprechen.player_sperre().with_name(modul.WACHE_SPERRE))
        soundsource = modul.soundsource_laeuft()
        ruht = claude_sprechen._soundsource_ruht(modul) if soundsource else ""
        kurzbefehle = soundsource and not ruht and modul.Kurzbefehle().da()
    # Breit: ein fehlendes oder kaputtes daempfen.py soll nur die Zeile ändern
    except Exception as e:
        return f"{staerke}, aber daempfen.py ist nicht ladbar ({e})"
    if ruht:
        return (f"{staerke}, aber SoundSource läuft: Es spielt auch die Stimme selbst aus, "
                f"deshalb dämpft Stimmwerk nicht, solange SoundSource läuft. {ruht}")
    if soundsource and not kurzbefehle:
        return (f"{staerke}, aber SoundSource läuft, und die Kurzbefehle dafür fehlen: Ohne sie "
                "dämpft Stimmwerk nicht, solange SoundSource läuft. daempfen kurzbefehle "
                "richtet sie ein, in der App der Eintrag „Kurzbefehle für SoundSource "
                "einrichten“")
    if laeuft:
        return f"{staerke}; die Mac-App dämpft" + (" über SoundSource" if soundsource else "")
    return (f"{staerke}, aber keine Wache läuft: Das Dämpfen wirkt nur, solange die Mac-App "
            "läuft" + ("" if soundsource else " und Zugriff auf Systemaudio hat"))


def _soundsource_pruefen() -> str | None:
    """Zeile SoundSource in pruefen, wenn Quellen dort gedämpft gesichert sind, auch bei
    ausgeschaltetem Dämpfen; sonst None."""
    if sys.platform != "darwin":
        return None
    try:
        modul = claude_sprechen.daempfen_modul()
        ordner = claude_sprechen.player_sperre().parent
        laeuft, _ = modul.sperre_pruefen(ordner / modul.WACHE_SPERRE)
        return modul.sicherung_beschreiben(ordner, laeuft)
    # Breit: ein fehlendes oder kaputtes daempfen.py zeigt schon die Zeile Dämpfen
    except Exception:
        return None


def _mikrofon_pruefen(ziel: str, status: dict | None) -> tuple[str, bool, bool]:
    """Zeile Mikrofon in pruefen, wenn der Schalter liegt: (Text, Problem, Hinweis). Läuft der
    Dienst hier, gilt sein Status; sonst fragt mikrofon.py mit dem Python des Kerns."""
    if sys.platform != "darwin":
        return "Pause bei belegtem Mikrofon geht nur unter macOS; mikrofon aus räumt auf", \
            False, True
    python = claude_sprechen.kern_python()
    if ziel or python is None:
        return ("Pause an, wirkt hier aber nicht: Auf diesem Gerät spielt kein eigener Dienst",
                False, True)
    if isinstance(status, dict) and status.get("zustand") not in (None, "aus"):
        mikrofon = status.get("mikrofon")
        if not isinstance(mikrofon, dict):
            return ("Pause an, der laufende Dienst kennt sie noch nicht; sprechen.sh --beenden "
                    "startet ihn neu", False, True)
        if mikrofon.get("abfrage") == "fehlt":
            return "Pause an, aber mikrofon.py fehlt im Kern (siehe Protokoll)", True, False
        if mikrofon.get("abfrage") == "unbekannt":
            return ("Pause an, die Abfrage geht hier nicht (macOS ab 14.2), der Dienst spricht "
                    "ohne Pause", False, True)
        belegt = mikrofon.get("belegt") or []
        if belegt:
            seit = mikrofon.get("seit_s")
            dauer = f" seit {seit} s" if isinstance(seit, int) else ""
            return (f"Pause an, angehalten{dauer}: belegt von {', '.join(map(str, belegt))}; "
                    f"{MIKROFON_AUSNEHMEN}", False, True)
        return "Pause an, Mikrofon frei", False, False
    ignorieren = claude_sprechen.konfig_lesen(claude_sprechen.konfig_pfad())[0].get(
        claude_sprechen.MIKROFON_IGNORIEREN, "")
    rc, aus, fehler = claude_sprechen._lauf(
        [str(python), "-I", "-B", str(claude_sprechen.mikrofon_skript()), "--json",
         f"--ignorieren={ignorieren}"], claude_sprechen.STOPP_TIMEOUT)
    try:
        ergebnis = json.loads(aus)
    except ValueError:
        return f"Pause an, mikrofon.py scheiterte ({rc}): {fehler or 'keine Ausgabe'}", True, False
    if not isinstance(ergebnis, dict) or not ergebnis.get("verfuegbar"):
        return ("Pause an, die Abfrage geht hier nicht (macOS ab 14.2), der Dienst spräche ohne "
                "Pause", False, True)
    belegt = ergebnis.get("belegt") or []
    if belegt:
        namen = ", ".join(f"{p.get('anzeige')} ({p.get('bundle') or p.get('name')})"
                          for p in belegt if isinstance(p, dict))
        return f"Pause an, belegt von {namen}; {MIKROFON_AUSNEHMEN}", False, True
    return "Pause an, Mikrofon frei (Dienst aus)", False, False


def _kopfhoerer_pruefen(status: dict | None) -> tuple[str, bool, bool]:
    """Zeile Kopfhörer in pruefen, wenn der Schalter liegt: (Text, Problem, Hinweis)."""
    geraet = claude_sprechen.kopfhoerer_lesen()
    if not claude_sprechen.KOPFHOERER_PY:
        return "an, aber kopfhoerer.py fehlt im Kern; hier bleibt alles still", True, False
    if (isinstance(status, dict) and status.get("zustand") not in (None, "aus")
            and "kopfhoerer" not in status):
        return ("an, aber der laufende Dienst ist älter und spricht trotzdem; sprechen.sh "
                "--beenden startet ihn neu", False, True)
    if geraet is None:
        return "an, das Ausgabegerät ist nicht bestimmbar; hier bleibt alles still", False, True
    if geraet.get("hoerer") is not True:
        return (f"an, {geraet.get('name')} ist kein Kopfhörer; hier bleibt alles still. Ist es "
                "einer, hilft kopfhoerer geraet-an", False, True)
    try:
        umgeleitet = claude_sprechen.daempfen_modul().soundsource_laeuft()
    # Breit: ein fehlendes oder kaputtes daempfen.py zeigt schon die Zeile Dämpfen
    except Exception:
        umgeleitet = False
    if umgeleitet:
        return (f"an, {geraet.get('name')}. SoundSource läuft: Leitet es Stimmwerk auf ein anderes "
                "Gerät um, sieht der Schalter das nicht", False, True)
    return f"an, {geraet.get('name')}", False, False


def _ausreden_pruefen(ziel: str, status: dict | None) -> str | None:
    """Hinweis Ausreden in pruefen oder None. Beim Schalter „an“ nur, wenn der laufende Dienst
    älter ist: Er unterbricht weiter, und sonst sähe das niemand. Beim Schalter „aus“, was er
    bewirkt. Anhalten kann nur ein Dienst, der selbst spielt: nicht unter Windows, wo er nur
    liefert, und nicht mit einer Gerätewahl, die dieses Gerät nie wählt."""
    spielt_hier = not ziel and not claude_sprechen.WINDOWS and (
        not claude_sprechen.geraete() or claude_sprechen.HIER in claude_sprechen.geraete())
    if claude_sprechen.ausreden_an():
        laeuft = isinstance(status, dict) and status.get("zustand") not in (None, "aus")
        if spielt_hier and laeuft and "ausreden" not in status:
            return ("an, aber der laufende Dienst ist älter und unterbricht Antworten weiter; "
                    "sprechen.sh --beenden startet ihn neu")
        return None
    if not spielt_hier or claude_sprechen.kern_python() is None:
        return "aus, wirkt hier aber nicht: Auf diesem Gerät spielt kein eigener Dienst"
    return ("aus: Rückfragen und Freigaben anderer Sitzungen unterbrechen laufende Antworten; "
            "ausreden an stellt das ab")


def pruefen(als_json: bool = False) -> int:
    """Einrichtung dieses Geräts prüfen und Zeile für Zeile melden; Exit 1, wenn etwas fehlt.
    Liest kein stdin und gehört in kein Hook-Ereignis. Mit als_json eine JSON-Zeile am Ende
    statt der Zeilen (für die Mac-App)."""
    probleme = 0
    hinweise = 0
    zeilen: list[dict] = []

    def melden(bereich: str, text: str, problem: bool = False, hinweis: bool = False) -> None:
        nonlocal probleme, hinweise
        probleme += problem
        hinweise += hinweis and not problem
        stufe = "fehler" if problem else "hinweis" if hinweis else "ok"
        zeilen.append({"bereich": bereich, "stufe": stufe, "text": text})
        if not als_json:
            vorsatz = {"fehler": "FEHLER: ", "hinweis": "Hinweis: ", "ok": ""}[stufe]
            print(f"{bereich:<9} {vorsatz}{text}")

    pfad = claude_sprechen.settings_pfad()
    unlesbar = False
    try:
        daten = json.loads(pfad.read_text(encoding="utf-8"))
        if not isinstance(daten, dict):
            raise ValueError("kein JSON-Objekt")
    except (OSError, ValueError) as e:
        melden("Hooks", f"{pfad} nicht lesbar: {e}", True)
        daten = {}
        # Ohne Datei ist nichts eingetragen, das ist der gewöhnliche erste Start
        unlesbar = not isinstance(e, FileNotFoundError)
    umgebung, eingetragen, praefixe = claude_sprechen.hooks_lesen(daten)
    datei, meldungen = claude_sprechen.konfig_lesen(claude_sprechen.konfig_pfad())
    if datei or meldungen:
        melden("Datei", f"{claude_sprechen.konfig_pfad()}: {len(datei)} Einstellung(en)")
    for meldung in meldungen:
        melden("Datei", meldung, True)
    if daten:
        for ereignis, unterbefehl in claude_sprechen.HOOKS.items():
            gefunden = eingetragen.get(ereignis, [])
            if unterbefehl in gefunden:
                melden("Hooks", f"{ereignis}: {unterbefehl}")
            elif gefunden:
                melden("Hooks", f"{ereignis} ruft {', '.join(gefunden)} auf statt {unterbefehl}",
                       True)
            else:
                melden("Hooks", f"{ereignis} fehlt" +
                       ("" if ereignis in HOOKS_NOETIG else " (optional)"),
                       ereignis in HOOKS_NOETIG)
        fehlen = [e for e in HOOKS_WARTEN if claude_sprechen.HOOKS[e] not in eingetragen.get(e, [])]
        if 0 < len(fehlen) < len(HOOKS_WARTEN):
            # Etwa eine ältere Einrichtung mit nur Notification: Rückfragen und Freigaben klingen
            # dann erst nach rund 6 s und ohne Frage
            melden("Hooks", f"Ansage beim Warten nur zum Teil eingetragen, es fehlt "
                   f"{', '.join(fehlen)} (eintragen --ansage-warten ergänzt)", hinweis=True)
        if (claude_sprechen.HOOKS["Stop"] in eingetragen.get("Stop", [])
                and claude_sprechen.HOOKS["StopFailure"] not in eingetragen.get("StopFailure", [])):
            # Eine Einrichtung von vor dem Hook: Ohne Hinweis sähe sie niemand
            melden("Hooks", "Ohne StopFailure bleibt ein Abbruch durch Fehler still, etwa am "
                   "Nutzungslimit (eintragen ergänzt)", hinweis=True)
        for text, problem in _abweichungen(umgebung, praefixe, datei):
            melden("Hooks", text, problem, hinweis=True)
        alle = claude_sprechen.eintraege(daten)
        for e in alle:
            # Ein Hook auf ein gelöschtes Python oder Skript scheitert bei jeder Eingabe; mit
            # dem Schutz von eintragen endet er still, spricht dann aber auch nicht
            fehlt = [p for p in (e.python, e.skript)
                     if p and ("/" in p or "\\" in p)
                     and not claude_sprechen.pfad_im_hook(p).exists()]
            if fehlt:
                melden("Hooks", f"{e.ereignis} ruft {', '.join(fehlt)} auf, das es nicht gibt",
                       True)
        installationen = sorted({str(claude_sprechen.pfad_im_hook(e.skript)) for e in alle})
        if len(installationen) > 1:
            melden("Hooks", "mehrere Installationen eingetragen, jede Antwort spräche doppelt: "
                   + ", ".join(installationen) + " (eintragen --umstellen räumt auf)", True)
        else:
            for ereignis in sorted({e.ereignis for e in alle}):
                anzahl = sum(1 for e in alle if e.ereignis == ereignis)
                if anzahl > 1:
                    melden("Hooks", f"{ereignis} ist {anzahl}-mal eingetragen und liefe doppelt "
                           "(eintragen räumt auf)", True)
        port = sorted({h[0] for h in claude_sprechen._alle_befehle(daten) if PORT_SKRIPT in h[1]})
        if port and alle:
            melden("Hooks", f"auch voicemill ist eingetragen ({', '.join(port)}); beide lesen "
                   "beide Marken, jede Antwort spräche doppelt. Eines austragen", True)
    else:
        installationen = []
    # Wie beim Stop-Hook: Claude Code gibt ihm seine Umgebung samt env aus settings.json, das
    # Präfix vor dem Befehl gilt vor beidem. Die Umgebung hier steht für die von Claude Code;
    # die Einstellungsdatei hat main schon als Vorgabe eingetragen
    os.environ.update({**umgebung, **praefixe.get("Stop", {})})
    aus = os.environ.get("SPRECHEN_AUS") == "1"
    for name in sorted(k for k in os.environ if claude_sprechen._eigene(k)):
        if not (aus and name == "SPRECHEN_AUS"):  # dafür folgt der Hinweis
            melden("Variable", f"{name}={os.environ[name]}")
    if aus:
        melden("Variable", "SPRECHEN_AUS=1: alle Hooks tun nichts, gedacht für Dienste ohne Nutzer",
               hinweis=True)
    # Eigener Bereich: Die Mac-App liest das Tempo aus den Zeilen unter Variable
    tempo = os.environ.get("SPRECHEN_TEMPO")
    if tempo is not None and not tempo_gueltig(tempo):
        melden("Tempo", f"SPRECHEN_TEMPO={tempo!r} ist keine Zahl von {TEMPO_BEREICH[0]} bis "
               f"{TEMPO_BEREICH[1]}, jede Antwort scheitert", True)
    lauter = os.environ.get("SPRECHEN_LAUTER")
    if lauter is not None and not lauter_gueltig(lauter):
        melden("Lauter", f"SPRECHEN_LAUTER={lauter!r} ist keine Zahl von {LAUTER_BEREICH[0]} bis "
               f"{LAUTER_BEREICH[1]}, jede Antwort scheitert", True)
    leerlauf = os.environ.get("SPRECHEN_LEERLAUF")
    if leerlauf is not None and not claude_sprechen.leerlauf_gueltig(leerlauf):
        melden("Leerlauf", f"SPRECHEN_LEERLAUF={leerlauf!r} ist keine Zahl von Sekunden, es gilt "
               f"{claude_sprechen.LEERLAUF_MAX}", True)
    dauer = datei.get(claude_sprechen.STUMM_DAUER, "").strip()
    if dauer and claude_sprechen.dauer_sekunden(dauer) is None:
        melden("Stumm", f"{claude_sprechen.STUMM_DAUER}={dauer!r} ist keine Dauer von einer "
               "Minute bis 24 Stunden, stumm gilt ohne Frist", True)
    for name, bereich, fuer in (
            (claude_sprechen.STUMM_DAUER, "Stumm", "auch nicht für Menü und taste-stumm"),
            (claude_sprechen.MIKROFON_IGNORIEREN, "Mikrofon", "der Dienst liest nur sie")):
        woanders = (["env in settings.json"] if name in umgebung else []) + \
            [f"das Präfix vor dem {e}-Hook" for e, p in praefixe.items() if name in p]
        if woanders:
            melden(bereich, f"{name} in {', '.join(woanders)} gilt nicht, {fuer}; sie gehört "
                   "in die Einstellungsdatei", hinweis=True)
    for teil in claude_sprechen.namen_paare(os.environ.get("SPRECHEN_NAMEN", ""))[1]:
        melden("Name", f"SPRECHEN_NAMEN: {teil} ist kein Paar Ordner=Name", True)
    paare, falsch = claude_sprechen.stimmen_paare(os.environ.get("SPRECHEN_STIMMEN", ""))
    vorhanden = claude_sprechen.vorhandene_stimmen()
    standard = os.environ.get("SPRECHEN_STIMME")
    # Im Fernbetrieb kennt nur der rechnende Rechner die Stimmen, vorhanden ist dann leer
    if standard and vorhanden and standard not in vorhanden:
        melden("Stimme", f"SPRECHEN_STIMME: {standard} gibt es nicht "
               f"({', '.join(sorted(vorhanden))}), jede Antwort mit ihr scheitert", True)
    for teil in falsch:
        melden("Stimme", f"SPRECHEN_STIMMEN: {teil} ist kein Paar Projekt=Stimme", True)
    for name, stimmen in paare.items():
        for stimme in stimmen:
            if vorhanden and stimme not in vorhanden:
                melden("Stimme", f"SPRECHEN_STIMMEN: {stimme} für {name} gibt es nicht "
                       f"({', '.join(sorted(vorhanden))}), statt ihr spricht SPRECHEN_STIMME",
                       True)

    if claude_sprechen.WINDOWS and link_lage()[0] == "veraltet":
        melden("Command", f"{command_link()} ist eine ältere Kopie; eintragen erneuert sie", True)
    hier = _version_hier()
    melden("Version", f"{hier} ("
           f"{'diese App' if claude_sprechen.im_bundle(claude_sprechen.REPO) else 'dieser Klon'})")
    ziel = os.environ.get("SPRECHEN_ENTFERNT", "")
    status_hier = None  # Status des Dienstes auf diesem Gerät, für Mikrofon und Ausreden
    if ziel:
        rc, aus, fehler = claude_sprechen._lauf(
            claude_sprechen.entfernter_befehl(ziel, ["--status"]), claude_sprechen.STOPP_TIMEOUT)
        if rc == 255 or rc == 124:
            melden("Rechnen", f"{ziel}: ssh antwortet nicht ({fehler})", True)
        else:
            text, problem = _dienst(rc, aus, fehler)
            # Auf dem Mac erst VERSION, wie _version_hier: Zeigt SPRECHEN_ENTFERNT_REPO ins
            # Bundle der App, gibt es dort kein git-Repo
            rc_v, version, _ = claude_sprechen._lauf(
                ["ssh", *claude_sprechen.SSH_OPTIONEN, ziel,
                 f"cat {claude_sprechen._fern_pfad('VERSION')} 2>/dev/null || "
                 f"git -C {claude_sprechen._fern_pfad('')} describe --tags --always --dirty"],
                claude_sprechen.STOPP_TIMEOUT)
            version = version.strip() if rc_v == 0 and version.strip() else "unbekannt"
            abweichung = "" if version == hier else f", anders als hier ({hier})"
            melden("Rechnen", f"{ziel}: ssh ok, {version}{abweichung}, {text}", problem)
            try:
                core_audio = _core_audio_zeile(json.loads(aus))
            except ValueError:
                core_audio = None  # steht schon in der Zeile darüber
            if core_audio is not None:
                # Ein Hinweis: Für dieses Gerät rechnet es weiter
                melden("Ausgabe", f"{ziel}: {core_audio}", hinweis=True)
    elif claude_sprechen.WINDOWS and claude_sprechen.kern_python() is None:
        melden("Rechnen", claude_sprechen.OHNE_RECHNER_WINDOWS, True)
    else:
        rc, aus, fehler = claude_sprechen._lauf(claude_sprechen.kern_befehl(["--status"]),
                                                claude_sprechen.STOPP_TIMEOUT)
        text, problem = _dienst(rc, aus, fehler)
        melden("Rechnen", f"{claude_sprechen.HIER}: {text}", problem)
        try:
            status_hier = json.loads(aus)
        except ValueError:
            pass
        ausgabe = _ausgabe_pruefen(status_hier)
        if ausgabe is not None:
            melden("Ausgabe", *ausgabe)
        if claude_sprechen.WINDOWS:
            text, hinweis_tempo = _probe_windows()
            melden("Tempo", text, hinweis=hinweis_tempo)

    # Einen Player hier braucht nur der Fernbetrieb; sonst spielt der Dienst selbst
    if ziel and (not claude_sprechen.geraete()
                 or claude_sprechen.HIER in claude_sprechen.geraete()):
        player = claude_sprechen.player_befehl()
        melden("Player", f"{claude_sprechen.HIER}: "
               f"{player[0] if player else 'keiner gefunden'}", not player)

    grenze = (float(leerlauf) if leerlauf and claude_sprechen.leerlauf_gueltig(leerlauf)
              else claude_sprechen.LEERLAUF_MAX)
    # Ein schlafendes Gerät ist der Normalfall der Gerätewahl, es spielt dann ein anderes.
    # Ein Fehler ist es erst, wenn keines antwortet
    befunde: list[tuple[str, bool, bool]] = []  # Text, Problem, ssh antwortet nicht
    # Ein Hinweis, kein Fehler: Wer im Meeting stumm schaltet und es vergisst, soll es hier sehen
    # Nur lesen: Eine abgelaufene Datei räumen die Leser beim Spielen weg, nicht pruefen
    stille: list[tuple[str, float, int | None]] = []
    gelesen = claude_sprechen.stumm_lesen()
    if gelesen is not None:
        stille.append((claude_sprechen.HIER, *gelesen))
    for geraet in claude_sprechen.geraete():
        if geraet == claude_sprechen.HIER:
            befehl = claude_sprechen._leerlauf_befehl(claude_sprechen.HIER)
        else:
            befehl = ["ssh", *claude_sprechen.SSH_OPTIONEN, geraet,
                      f'echo "leerlauf $({claude_sprechen.LEERLAUF})"; '
                      f'echo "player $({FERN_PLAYER_NAME})"; '
                      f"{FERN_STUMM_LESEN}"]
        rc, aus, fehler = claude_sprechen._lauf(befehl, claude_sprechen.ERKENNUNG_TIMEOUT)
        if geraet != claude_sprechen.HIER and rc in (124, 255):
            befunde.append((f"{geraet}: ssh antwortet nicht ({fehler})", True, True))
            continue
        werte = dict(zeile.split(" ", 1) for zeile in aus.splitlines() if " " in zeile)
        zeile = next((z for z in aus.splitlines() if z.startswith(claude_sprechen.STUMM)), None)
        if geraet != claude_sprechen.HIER and zeile is not None:
            # "stumm BEGINN FRIST" (FERN_STUMM_LESEN); jeder Teil kann fehlen
            zeiten = zeile[len(claude_sprechen.STUMM):].split()[:2]
            seit = float(zeiten[0]) if zeiten and zeiten[0].isdigit() else 0.0
            stille.append((geraet, seit, claude_sprechen._stumm_frist("\n".join(zeiten))))
        sekunden = (werte.get("leerlauf", "") if geraet != claude_sprechen.HIER else aus).strip()
        teile = []
        problem = False
        if sekunden.isdigit():
            teile.append(f"Leerlauf {sekunden} s" +
                         (f", über {grenze:g} s: dort spräche es nicht" if int(sekunden) > grenze
                          else ""))
        else:
            teile.append("keine Leerlaufzeit (weder ioreg noch GNOME)")
            problem = True
        if geraet != claude_sprechen.HIER:
            name = werte.get("player", "").strip()
            teile.append(f"Player {name}" if name
                         else "kein Player (paplay, ffmpeg, ffplay, Stimmwerk.app)")
            problem = problem or not name
        befunde.append((f"{geraet}: {', '.join(teile)}", problem, False))
    keines = all(stumm for _, _, stumm in befunde)
    for text, problem, stumm in befunde:
        melden("Gerät", text, problem and (keines or not stumm), hinweis=stumm)
    for geraet, seit, frist in stille:
        if frist is None:
            text = f"{geraet}{_seit(seit)}, /sprechen laut hebt es auf"
        elif frist > time.time():
            text = (f"{geraet}{_seit(seit)} {claude_sprechen._bis_text(frist)}, "
                    "/sprechen laut hebt es früher auf")
        else:
            # Ein Gerät mit älterem Stand kennt die Frist nicht; ein neuer Leser räumt die Datei
            # erst weg, wenn er dort spielen soll
            text = (f"{geraet}: Frist um {time.strftime('%H:%M', time.localtime(frist))} vorbei, "
                    "die Datei liegt noch; ein älterer Stand dort bleibt stumm, /sprechen laut "
                    "räumt sie weg")
        melden("Stumm", text, hinweis=True)
    # Stumme Projekte liegen auf dem Gerät, das rechnet; im Fernbetrieb zeigt sie projekte
    if not os.environ.get("SPRECHEN_ENTFERNT"):
        try:
            for frist, name in sorted(claude_sprechen.projekte_stumm_lesen(streng=True).values()):
                melden("Stumm", f"Projekt {name} {claude_sprechen._bis_text(frist)}, "
                       "Rückfragen kommen durch; "
                       f"projekt-laut hebt es früher auf", hinweis=True)
        except OSError as e:
            melden("Stumm", f"{claude_sprechen.STUMM_PROJEKTE} nicht lesbar ({e}); "
                   "kein Projekt ist stumm",
                   problem=True)
        try:
            solo_bis, solo = claude_sprechen.solo_lesen(streng=True)
            if solo_bis is not None:
                melden("Stumm", f"Solo {claude_sprechen._bis_text(solo_bis)}: "
                       f"{', '.join(sorted(solo.values(), key=str.casefold))}; andere Projekte "
                       "schweigen ganz, projekt-solo-aus --alle beendet es", hinweis=True)
        except OSError as e:
            melden("Stumm", f"{claude_sprechen.SOLO_PROJEKTE} nicht lesbar ({e}); Solo gilt nicht",
                   problem=True)
    # Bei 0 % klingt nichts, und anders als stumm zeigt das kein Symbol in der Menüleiste
    lautstaerke = claude_sprechen.lautstaerke_lesen()
    if lautstaerke < 100:
        melden("Lautstärke", f"die Stimme spielt hier mit {lautstaerke} %"
               + (", also still" if lautstaerke == 0 else "")
               + "; lautstaerke 100 oder der Regler der App hebt das auf", hinweis=True)
    if claude_sprechen.mikrofon_an():
        text, problem, hinweis = _mikrofon_pruefen(ziel, status_hier)
        melden("Mikrofon", text, problem, hinweis)
    if claude_sprechen.nur_kopfhoerer_an():
        text, problem, hinweis = _kopfhoerer_pruefen(status_hier)
        melden("Kopfhörer", text, problem, hinweis)
    ausreden = _ausreden_pruefen(ziel, status_hier)
    if ausreden is not None:
        melden("Ausreden", ausreden, hinweis=True)
    if claude_sprechen.daempfen_an():
        melden("Dämpfen", _daempfen_pruefen(), hinweis=True)
    if claude_sprechen.marke_zeigen_an():
        if claude_sprechen.HOOKS["MessageDisplay"] in eingetragen.get("MessageDisplay", []):
            melden("Marke", "Sprechmarke in Apps als Zitatzeile (marke aus schaltet ab)")
        else:
            melden("Marke", "Sprechmarke in Apps zeigen ist an, aber der Hook MessageDisplay "
                   "fehlt (eintragen --anzeige)", hinweis=True)
    soundsource = _soundsource_pruefen()
    if soundsource:
        melden("SoundSource", soundsource, hinweis=True)

    if als_json:
        # hooks_kern: die Hook-Skripte, die settings.json aufruft. Die App ruft für Probe,
        # Stumm, Nochmal und Verlauf diese Installation auf, nicht unbedingt die eigene. null
        # bei unlesbarer Datei: Welche eingetragen sind, ist dann unbekannt, nicht „keine“
        print(json.dumps({"ok": not probleme, "probleme": probleme, "hinweise": hinweise,
                          "kern": str(claude_sprechen.SKRIPT), "version": hier,
                          "hooks_kern": None if unlesbar else installationen,
                          "zeilen": zeilen}, ensure_ascii=False))
        return 1 if probleme else 0
    zusatz = f" ({hinweise} Hinweis{'e' if hinweise > 1 else ''})" if hinweise else ""
    print(f"Ergebnis: {'alles da' if not probleme else f'{probleme} Problem(e)'}{zusatz}")
    return 1 if probleme else 0


# --- eintragen, austragen, einstellen ----------------------------------------------------

def hook_python() -> Path:
    """Python für die Hooks: das des Kerns (.venv im Klon, im Bundle das neben dem Kern), sonst
    das, mit dem dieser Befehl läuft (etwa python3 auf einem Gerät ohne MLX)."""
    return claude_sprechen.kern_python() or Path(sys.executable)


def _im_hook(pfad: Path) -> str:
    """Pfad für den Hook-Befehl, für die Shell gequotet. Unter Windows mit / statt \\: Git Bash
    versteht beides, und nur so erkennt eintrag_zerlegen das Skript an SKRIPT_ENDUNG."""
    return shlex.quote(pfad.as_posix() if claude_sprechen.WINDOWS else str(pfad))


def _aufruf() -> str:
    """Python, Optionen und Skript dieser Installation, für die Shell gequotet."""
    optionen = " -s -B" if claude_sprechen.im_bundle(claude_sprechen.REPO) else ""
    return f"{_im_hook(hook_python())}{optionen} {_im_hook(claude_sprechen.SKRIPT)}"


def _schutz_text() -> str:
    """Der Schutz vor jedem Hook-Befehl: Fehlt Python oder Skript, etwa nach dem Löschen der App
    oder dem Verschieben des Klons, endet der Hook still. Sonst endete Python mit Exit 2, und
    Claude Code verwürfe bei UserPromptSubmit jede Eingabe."""
    return (f"[ -x {_im_hook(hook_python())} ] && "
            f"[ -f {_im_hook(claude_sprechen.SKRIPT)} ] || exit 0; ")


def hook_befehl(unterbefehl: str, praefix: str = "") -> str:
    """Hook-Befehl dieser Installation, mit dem Schutz vorn."""
    vor = f"{praefix} " if praefix else ""
    return f"{_schutz_text()}{vor}{_aufruf()} {unterbefehl}"


def mit_schutz(e: claude_sprechen.Eintrag) -> str | None:
    """Befehl eines eigenen Eintrags mit dem Schutz vorn, für Python und Skript, die er schon
    aufruft; der Rest bleibt Text, wie er war. None, wenn er ihn schon hat oder keiner möglich
    ist (Exec-Form ohne Shell). Zwei Formen aus früheren Fassungen werden ersetzt: Nur mit
    [ -x PYTHON ] endete der Hook mit Exit 2, wenn das Skript fehlt, und [ -x python3 ] ohne
    Pfad prüft eine Datei im Ordner des Projekts, der Hook endete also immer still."""
    woerter = claude_sprechen._woerter(e.befehl)
    n = claude_sprechen._schutz(woerter)
    schutz = [text for text, _, _ in woerter[:n]]
    ohne_pfad = (schutz[1:2] == ["-x"]
                 and claude_sprechen.PYTHON_NAME.fullmatch(claude_sprechen._wort(schutz[2])))
    if e.exec_form or ("-f" in schutz and not ohne_pfad):
        return None
    # Python und Skript als Rohtext, wie der Aufruf sie schreibt: Neu gequotet bliebe ein ~ oder
    # $HOME ungeöffnet, der Schutz schlüge immer an, und der Hook endete jedes Mal still
    roh: dict[str, str] = {}
    for text, _, _ in woerter[n:]:
        for name, wert in (("python", e.python), ("skript", e.skript)):
            if wert and name not in roh and claude_sprechen._wort(text) == wert:
                roh[name] = text
    pruefen = []
    if claude_sprechen.PYTHON_NAME.fullmatch(e.python):
        # Ohne Pfad gilt der Suchpfad. Steht vor dem Aufruf mehr als Zuweisungen oder eine an
        # PATH, kann er dort ein anderer sein als im Schutz; dann prüft der nur das Skript
        davor = e.befehl[e.anfang:e.aufruf[0]].strip()
        if davor == e.praefix and not re.search(r"(?<!\w)PATH=", davor):
            pruefen.append(f'[ -x "$(command -v {e.python})" ]')
    elif "python" in roh:
        pruefen.append(f"[ -x {roh['python']} ]")
    pruefen.append(f"[ -f {roh.get('skript', shlex.quote(e.skript))} ]")
    return " && ".join(pruefen) + " || exit 0; " + e.befehl[e.anfang:]


def mit_unterbefehl(e: claude_sprechen.Eintrag) -> claude_sprechen.Eintrag | None:
    """Der Eintrag mit dem Unterbefehl, den sein Ereignis braucht (HOOKS); None, wenn er einen
    anderen hat und mehr enthält als den Aufruf oder in der Exec-Form steht. „Stop“ statt „stop“
    übergeht main() still: Der Hook liefe jedes Mal, ohne etwas zu tun."""
    richtig = claude_sprechen.HOOKS[e.ereignis]
    if e.unterbefehl == richtig:
        return e
    if not e.einfach or e.exec_form:
        return None
    return claude_sprechen.eintrag_zerlegen(e.ereignis, e.gruppe, e.hook,
                                            f"{e.befehl[:e.aufruf[1]]} {richtig}")


def umgestellt(e: claude_sprechen.Eintrag) -> str:
    """Befehl eines Eintrags auf diese Installation umgestellt: Schutz, Python und Skript werden
    ersetzt, alles andere bleibt Text, wie es war (env, cd x &&, das Präfix, der Unterbefehl)."""
    return _schutz_text() + e.befehl[e.anfang:e.aufruf[0]] + _aufruf() + e.befehl[e.aufruf[1]:]


def command_link() -> Path:
    """Ort des Commands /sprechen, neben settings.json."""
    return claude_sprechen.settings_pfad().parent / "commands" / "sprechen.md"


def pruefwert(roh: bytes | None, *plan: str) -> str:
    """Kurzer Prüfwert über den gelesenen Inhalt und alles, was den Plan bestimmt (Befehl,
    Optionen, Zustand des Links). Zwischen Plan und Anwenden darf er sich nicht ändern: sonst
    hat jemand (etwa Claude Code selbst) die Datei inzwischen geschrieben, oder angewendet
    würde etwas anderes als gezeigt."""
    wert = hashlib.sha256(b"leer" if roh is None else b"datei\0" + roh)
    for teil in plan:
        wert.update(b"\0" + teil.encode("utf-8"))
    return wert.hexdigest()[:16]


class SettingsGeaendert(Exception):
    """settings.json ist nicht mehr die gelesene Fassung."""


def settings_schreiben(daten: dict, roh_alt: bytes | None) -> Path | None:
    """settings.json atomar ersetzen, vorher eine Sicherung der alten Fassung; ihr Pfad. Von
    den Sicherungen bleiben die letzten SICHERUNGEN. SettingsGeaendert, wenn in der Datei nicht
    mehr roh_alt steht: Claude Code schreibt sie auch und kennt EINRICHTEN_SPERRE nicht."""
    pfad = claude_sprechen.settings_pfad()
    pfad.parent.mkdir(parents=True, exist_ok=True)
    sicherung = None
    if roh_alt is not None:
        # Nie eine frühere Sicherung überschreiben: eintragen und austragen in derselben Sekunde
        # nähmen sonst denselben Namen, und die Sicherung der ursprünglichen Datei wäre fort.
        # Rechte 600, weil unter env oft Tokens stehen
        stempel = f"{pfad.name}.stimmwerk-{time.strftime('%Y%m%d-%H%M%S')}"
        sicherung, nummer = pfad.with_name(stempel), 1
        while sicherung.exists():
            nummer += 1
            sicherung = pfad.with_name(f"{stempel}-{nummer}")
        with os.fdopen(os.open(sicherung, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
                       "wb") as f:
            f.write(roh_alt)

    def unveraendert() -> None:
        try:
            jetzt = pfad.read_bytes()
        except FileNotFoundError:
            jetzt = None
        if jetzt != roh_alt:
            raise SettingsGeaendert

    try:
        claude_sprechen._ersetzen(
            pfad, (json.dumps(daten, indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
            unveraendert)
    except BaseException:
        if sicherung is not None:
            sicherung.unlink(missing_ok=True)  # nichts ersetzt, also auch nichts zu sichern
        raise
    alte = sorted(pfad.parent.glob(f"{pfad.name}.stimmwerk-*"),
                  key=lambda p: (p.stat().st_mtime_ns, p.name))
    for weg in alte[:-SICHERUNGEN]:
        weg.unlink(missing_ok=True)
    return sicherung


def link_lage() -> tuple[str, str]:
    """Zustand des Links commands/sprechen.md: (vorhanden | fehlt | fremd | datei | veraltet,
    Ziel). Unter Windows ist der Command eine Kopie, kein Link: Einen Symlink anlegen darf dort
    nur ein Administrator oder der Entwicklermodus. Eine Kopie gleich COMMAND ist vorhanden,
    eine andere mit dem Abschnitt EINSCHALTEN eine ältere Kopie (veraltet)."""
    link = command_link()
    if link.is_symlink():
        ziel = Path(os.readlink(link))
        ziel = ziel if ziel.is_absolute() else link.parent / ziel
        try:
            eigen = ziel.resolve() == claude_sprechen.COMMAND.resolve()
        except OSError:
            eigen = False
        return ("vorhanden" if eigen else "fremd"), str(ziel)
    if link.exists():
        if claude_sprechen.WINDOWS:
            try:
                inhalt = link.read_bytes()
                if inhalt == claude_sprechen.COMMAND.read_bytes():
                    return "vorhanden", str(claude_sprechen.COMMAND)
                if claude_sprechen.EINSCHALTEN.encode("utf-8") in inhalt:
                    return "veraltet", str(link)
            except OSError:
                pass
        return "datei", str(link)
    return "fehlt", ""


def plan_eintragen(daten: dict, ereignisse: list[str],
                   umstellen: bool) -> tuple[dict, list[dict], list[str]]:
    """Neue settings.json, die Schritte je Ereignis und Konflikte, ohne etwas zu schreiben."""
    neu = json.loads(json.dumps(daten))
    hatte_hooks = "hooks" in neu
    hooks = neu.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        return neu, [], ["hooks in settings.json ist kein Objekt"]
    schritte: list[dict] = []
    konflikte: list[str] = []
    beruehrt: set[tuple[str, int]] = set()
    # Der richtige Unterbefehl zuerst: Von mehreren Einträgen bleibt der erste
    vorhanden = sorted(claude_sprechen.eintraege(neu),
                       key=lambda e: e.unterbefehl != claude_sprechen.HOOKS.get(e.ereignis))
    # Ein neuer StopFailure-Eintrag spricht wie Stop und braucht dessen Variablen davor
    # (Fernbetrieb, Gerätewahl); sonst spielte er lokal, und pruefen meldete die Abweichung
    stop_praefix = next((e.praefix for e in vorhanden if e.ereignis == "Stop"), "")
    for ereignis in ereignisse:
        hier = [e for e in vorhanden if e.ereignis == ereignis]
        eigene = [e for e in hier if e.eigen]
        fremde = [e for e in hier if not e.eigen]
        if fremde and not umstellen:
            konflikte.append(f"{ereignis} ruft schon {fremde[0].skript} auf (andere "
                             "Installation); --umstellen stellt auf diese um")
            continue
        # Zwei Einträge hießen: jede Antwort doppelt. Einer bleibt oder wird umgestellt, die
        # übrigen fallen weg
        erster = (eigene + fremde)[0] if hier else None
        berichtigt = mit_unterbefehl(erster) if erster else None
        if erster and not berichtigt:
            konflikte.append(f"{ereignis}: {erster.befehl} ruft „{erster.unterbefehl}“ auf statt "
                             f"„{claude_sprechen.HOOKS[ereignis]}“; von Hand ändern")
            continue
        if eigene:
            # Ein eigener Eintrag ohne Schutz (von Hand oder vor v0.21.0 eingetragen) bekommt ihn
            befehl = mit_schutz(berichtigt) or berichtigt.befehl
            if befehl == erster.befehl:
                aktion = "vorhanden"
            else:
                aktion = "geschützt" if berichtigt is erster else "berichtigt"
                hooks[ereignis][erster.gruppe]["hooks"][erster.hook]["command"] = befehl
            schritte.append({"ereignis": ereignis, "aktion": aktion, "befehl": befehl})
            ueberzaehlig = eigene[1:] + fremde
        elif fremde:
            if erster.exec_form:
                konflikte.append(f"{ereignis}: {erster.befehl} steht als command mit args da; "
                                 "von Hand umstellen")
            else:
                hook = hooks[ereignis][erster.gruppe]["hooks"][erster.hook]
                hook["command"] = umgestellt(berichtigt)
                schritte.append({"ereignis": ereignis, "aktion": "umgestellt",
                                 "befehl": hook["command"]})
            ueberzaehlig = fremde[1:]
        else:
            ueberzaehlig = []
        for e in ueberzaehlig:
            _entfernen(neu, e, schritte, konflikte, beruehrt)
        if not hier:
            praefix = stop_praefix if ereignis == "StopFailure" else ""
            hook = {"type": "command", **HOOK_FELDER[ereignis],
                    "command": hook_befehl(claude_sprechen.HOOKS[ereignis], praefix)}
            gruppe = {"hooks": [hook]}
            if ereignis in MATCHER:
                gruppe = {"matcher": MATCHER[ereignis], **gruppe}
            liste = hooks.setdefault(ereignis, [])
            if not isinstance(liste, list):
                konflikte.append(f"hooks.{ereignis} in settings.json ist keine Liste")
                continue
            liste.append(gruppe)
            schritte.append({"ereignis": ereignis, "aktion": "neu", "befehl": hook["command"]})
    _leere_entfernen(neu, beruehrt)
    if not hatte_hooks and neu.get("hooks") == {}:
        del neu["hooks"]
    return neu, schritte, konflikte


def _entfernen(daten: dict, e: claude_sprechen.Eintrag, schritte: list[dict], konflikte: list[str],
               beruehrt: set[tuple[str, int]]) -> None:
    """Einen Eintrag zum Entfernen markieren (None); einen zusammengesetzten nicht, der enthält
    fremde Befehle."""
    if not e.einfach:
        konflikte.append(f"{e.ereignis}: {e.befehl} enthält mehr als den Aufruf dieses "
                         "Skripts; von Hand ändern")
        return
    daten["hooks"][e.ereignis][e.gruppe]["hooks"][e.hook] = None
    beruehrt.add((e.ereignis, e.gruppe))
    schritte.append({"ereignis": e.ereignis, "aktion": "entfernt", "befehl": e.befehl})


def plan_austragen(daten: dict) -> tuple[dict, list[dict], list[str]]:
    """settings.json ohne die Einträge dieser Installation, die Schritte und Konflikte; andere
    Einträge bleiben."""
    neu = json.loads(json.dumps(daten))
    schritte: list[dict] = []
    konflikte: list[str] = []
    beruehrt: set[tuple[str, int]] = set()
    for e in claude_sprechen.eintraege(neu):
        if e.eigen:
            _entfernen(neu, e, schritte, konflikte, beruehrt)
    _leere_entfernen(neu, beruehrt)
    return neu, schritte, konflikte


def _leere_entfernen(daten: dict, beruehrt: set[tuple[str, int]]) -> None:
    """Entfernte Hooks (None) herausnehmen; Gruppen, Ereignisse und hooks nur dann, wenn sie
    dadurch leer wurden. Was der Nutzer schon leer hatte, bleibt."""
    if not beruehrt:
        return
    hooks = daten["hooks"]
    for ereignis in sorted({e for e, _ in beruehrt}):
        gruppen = hooks[ereignis]
        leer = set()
        for g in {g for e, g in beruehrt if e == ereignis}:
            gruppen[g]["hooks"] = [h for h in gruppen[g]["hooks"] if h is not None]
            if not gruppen[g]["hooks"]:
                leer.add(g)
        hooks[ereignis] = [gruppe for g, gruppe in enumerate(gruppen) if g not in leer]
        if not hooks[ereignis]:
            del hooks[ereignis]
    if not hooks:
        del daten["hooks"]


def _ausgeben(ergebnis: dict, als_json: bool, befehl: str) -> None:
    if als_json:
        print(json.dumps(ergebnis, ensure_ascii=False))
        return
    for schritt in ergebnis.get("schritte", []):
        print(f"{schritt['ereignis']:<17} {schritt['aktion']}: {schritt['befehl']}")
    link = ergebnis.get("link")
    if link:
        print(f"{'Command':<17} {link['aktion']}: {command_link()}"
              + (f" -> {link['ziel']}" if link.get("ziel") else ""))
    for konflikt in ergebnis.get("konflikte", []):
        print(f"KONFLIKT: {konflikt}")
    geschrieben = ergebnis.get("geschrieben", [])
    if geschrieben:
        sicherung = ergebnis.get("sicherung")
        print(f"Geschrieben: {', '.join(geschrieben)}"
              + (f" (Sicherung: {sicherung})" if sicherung else ""))
    if ergebnis.get("fehler"):
        print(f"FEHLER: {ergebnis['fehler']}")
    elif ergebnis.get("konflikte"):
        print("Nichts geschrieben: erst die Konflikte lösen.")
    elif ergebnis.get("angewendet"):
        if ergebnis["settings"] in geschrieben:
            print("Laufende Sitzungen von Claude Code übernehmen geänderte Hooks meist sofort; "
                  "sonst eine neue Sitzung starten.")
    elif ergebnis.get("aenderung"):
        print(f"Nur angezeigt. Anwenden: claude_sprechen.py {befehl} --anwenden "
              f"{ergebnis['pruefwert']}")
    elif not ergebnis.get("aenderung"):
        print("Nichts zu tun.")


def einrichten(befehl: str, argumente: list[str]) -> int:
    """eintragen und austragen: zeigen, mit --anwenden schreiben. Exit 0 gezeigt oder
    geschrieben, 1 Konflikt oder Fehler, 2 falscher Aufruf."""
    parser = argparse.ArgumentParser(prog=f"claude_sprechen.py {befehl}")
    if befehl == "eintragen":
        parser.add_argument("--immer-an", action="store_true",
                            help="SessionStart-Hook: jede Sitzung beginnt im Gesprächsmodus")
        parser.add_argument("--ansage-warten", action="store_true",
                            help="Hooks Notification, PreToolUse und PermissionRequest: Ansage, "
                            "wenn Claude fragt oder auf eine Freigabe wartet")
        parser.add_argument("--anzeige", action="store_true",
                            help="Hook MessageDisplay: Zwischensätze vor längerer Arbeit sprechen "
                            "und die Sprechmarke in Apps wie T3 Code zeigen können (Schalter: "
                            "marke an)")
        parser.add_argument("--umstellen", action="store_true",
                            help="Einträge einer anderen Installation auf diese umstellen")
    parser.add_argument("--anwenden", nargs="?", const="", default=None, metavar="PRUEFWERT",
                        help="schreiben; mit Prüfwert nur, wenn settings.json noch dieselbe ist")
    parser.add_argument("--json", action="store_true", help="Ergebnis als JSON")
    args = parser.parse_args(argumente)
    if args.anwenden is None:
        return _einrichten(befehl, args)
    try:
        sperre = _allein(EINRICHTEN_SPERRE)
    except OSError as e:
        _ausgeben({"settings": str(claude_sprechen.settings_pfad()), "angewendet": False,
                   "fehler": f"Nichts geändert: {e}"}, args.json, befehl)
        return 1
    with sperre:
        return _einrichten(befehl, args)


def _einrichten(befehl: str, args: argparse.Namespace) -> int:
    """Plan aus dem Stand von jetzt, zeigen oder schreiben; Exit-Codes wie einrichten."""
    ergebnis: dict = {"settings": str(claude_sprechen.settings_pfad()), "angewendet": False}
    try:
        daten, roh = claude_sprechen.settings_lesen()
    except (OSError, UnicodeDecodeError, ValueError) as e:
        ergebnis["fehler"] = f"{claude_sprechen.settings_pfad()} nicht lesbar, nichts geändert: {e}"
        _ausgeben(ergebnis, args.json, befehl)
        return 1
    lage, ziel = link_lage()
    optionen = sorted(k for k, v in vars(args).items() if v is True and k != "json")
    ergebnis["pruefwert"] = pruefwert(roh, befehl, *optionen, lage, ziel)
    konflikte: list[str] = []
    if befehl == "eintragen":
        ereignisse = list(HOOKS_GRUND)
        if args.immer_an:
            ereignisse.append("SessionStart")
        if args.ansage_warten:
            ereignisse += HOOKS_WARTEN
        if args.anzeige:
            ereignisse += HOOKS_ANZEIGE
        neu, schritte, konflikte = plan_eintragen(daten, ereignisse, args.umstellen)
        if claude_sprechen.im_bundle(claude_sprechen.REPO) and (
                "/AppTranslocation/" in str(claude_sprechen.SKRIPT)
                or str(claude_sprechen.SKRIPT).startswith("/Volumes/")):
            # Aus dem DMG oder dem Übergangsordner von Gatekeeper: Der Pfad verschwindet nach
            # dem Auswerfen oder Neustart, die Hooks endeten dann still
            konflikte.append(f"Stimmwerk läuft aus {claude_sprechen.REPO.parents[2]}, das bleibt "
                             "nicht; die App erst in den Ordner Programme ziehen")
        if lage == "fehlt":
            link = {"aktion": "neu", "ziel": str(claude_sprechen.COMMAND)}
        elif lage == "veraltet":
            link = {"aktion": "erneuert", "ziel": str(claude_sprechen.COMMAND)}
        elif lage == "vorhanden":
            link = {"aktion": "vorhanden", "ziel": ziel}
        elif lage == "fremd" and args.umstellen and Path(ziel).name == "sprechen.md":
            link = {"aktion": "umgestellt", "ziel": str(claude_sprechen.COMMAND)}
        else:
            link = {"aktion": "bleibt", "ziel": ziel}
            konflikte.append(f"{command_link()} zeigt auf {ziel}" if lage == "fremd" else
                             f"{command_link()} ist eine eigene Datei, kein Link auf diese "
                             "Installation")
    else:
        neu, schritte, konflikte = plan_austragen(daten)
        link = ({"aktion": "entfernt", "ziel": ziel} if lage in ("vorhanden", "veraltet")
                else {"aktion": "bleibt", "ziel": ziel} if lage != "fehlt" else None)
    ergebnis.update(schritte=schritte, konflikte=konflikte)
    if link:
        ergebnis["link"] = link
    settings_neu = neu != daten
    link_neu = bool(link) and link["aktion"] in ("neu", "umgestellt", "erneuert", "entfernt")
    ergebnis["aenderung"] = settings_neu or link_neu

    if args.anwenden is None or konflikte or not ergebnis["aenderung"]:
        _ausgeben(ergebnis, args.json, befehl)
        return 1 if konflikte else 0
    if args.anwenden and args.anwenden != ergebnis["pruefwert"]:
        ergebnis["fehler"] = PLAN_VERALTET
        _ausgeben(ergebnis, args.json, befehl)
        return 1
    ergebnis["geschrieben"] = []
    try:
        # Erst der Link: Scheitert er, ist settings.json noch unberührt
        if link_neu:
            ziel_link = command_link()
            if link["aktion"] in ("umgestellt", "entfernt"):
                ziel_link.unlink()
            if link["aktion"] in ("neu", "umgestellt", "erneuert") and claude_sprechen.WINDOWS:
                claude_sprechen._ersetzen(ziel_link, claude_sprechen.COMMAND.read_bytes())
            elif link["aktion"] in ("neu", "umgestellt"):
                ziel_link.parent.mkdir(parents=True, exist_ok=True)
                ziel_link.symlink_to(claude_sprechen.COMMAND)
            ergebnis["geschrieben"].append(str(ziel_link))
        if settings_neu:
            sicherung = settings_schreiben(neu, roh)
            ergebnis["sicherung"] = str(sicherung) if sicherung else None
            ergebnis["geschrieben"].append(ergebnis["settings"])
    except (OSError, SettingsGeaendert) as e:
        ergebnis["fehler"] = (PLAN_VERALTET if isinstance(e, SettingsGeaendert)
                              else f"Schreiben gescheitert: {e}")
        _ausgeben(ergebnis, args.json, befehl)
        return 1
    ergebnis["angewendet"] = True
    _ausgeben(ergebnis, args.json, befehl)
    return 0


def einstellen(argumente: list[str]) -> int:
    """Eine Zeile NAME=WERT in der Einstellungsdatei setzen, ohne WERT entfernen; andere Zeilen
    und Kommentare bleiben. Meldet, wenn settings.json den Wert überstimmt, und unter gilt den
    Wert, mit dem der Stop-Hook danach läuft (None: nicht gesetzt); danach setzt die Mac-App ihr
    Häkchen. Eine Stimme, die es nicht gibt, ein ungültiges Tempo, SPRECHEN_LAUTER oder
    SPRECHEN_LEERLAUF und eine Stumm-Dauer, die dauer_sekunden nicht versteht, lehnt es ab. Was in
    NUR_DATEI steht, gilt nur aus der Datei, dafür meldet gilt den Wert dort. Exit 0 geschrieben,
    1 Fehler, 2 falscher Aufruf."""
    parser = argparse.ArgumentParser(prog="claude_sprechen.py einstellen")
    parser.add_argument("zuweisung", metavar="NAME=WERT")
    parser.add_argument("--json", action="store_true", help="Ergebnis als JSON")
    args = parser.parse_args(argumente)
    name, gleich, wert = args.zuweisung.partition("=")
    pfad = claude_sprechen.konfig_pfad()
    ergebnis: dict = {"datei": str(pfad), "name": name, "wert": wert}

    def ende(rc: int, fehler: str = "") -> int:
        if fehler:
            ergebnis["fehler"] = fehler
        if args.json:
            print(json.dumps(ergebnis, ensure_ascii=False))
        elif fehler:
            print(f"FEHLER: {fehler}", file=sys.stderr)
        else:
            print(f"{pfad}: {name}={wert}" if wert else f"{pfad}: {name} entfernt")
            for quelle in ergebnis.get("ueberstimmt", []):
                print(f"Hinweis: {quelle} überstimmt die Datei")
        return rc

    if not gleich or name not in claude_sprechen.KONFIG_NAMEN:
        return ende(2, f"{name or args.zuweisung} ist keine Einstellung "
                       f"({', '.join(claude_sprechen.KONFIG_NAMEN)})")
    # splitlines trennt auch an \r, \x85 und U+2028; beim Lesen zerfiele die Zeile sonst in zwei
    if "\0" in wert or (wert and wert.splitlines() != [wert]):
        return ende(1, f"{name}: Wert mit Zeilenumbruch oder Nullzeichen")
    if name == "SPRECHEN_STIMME" and wert and claude_sprechen.vorhandene_stimmen() \
            and wert not in claude_sprechen.vorhandene_stimmen():
        return ende(1, f"Stimme {wert} gibt es nicht "
                       f"({', '.join(sorted(claude_sprechen.vorhandene_stimmen()))})")
    if name == "SPRECHEN_TEMPO" and wert and not tempo_gueltig(wert):
        return ende(1, f"Tempo {wert} ist keine Zahl von {TEMPO_BEREICH[0]} bis "
                       f"{TEMPO_BEREICH[1]}")
    if name == "SPRECHEN_LAUTER" and wert and not lauter_gueltig(wert):
        return ende(1, f"Lauter {wert} ist keine Zahl von {LAUTER_BEREICH[0]} bis "
                       f"{LAUTER_BEREICH[1]}")
    if name == "SPRECHEN_LEERLAUF" and wert and not claude_sprechen.leerlauf_gueltig(wert):
        return ende(1, f"Leerlauf {wert} ist keine Zahl von Sekunden, etwa 7200 für zwei Stunden")
    if (name == claude_sprechen.STUMM_DAUER and wert
            and claude_sprechen.dauer_sekunden(wert) is None):
        return ende(1, f"Dauer {wert} verstehe ich nicht (etwa 30m, 2h, 1h30), oder sie liegt "
                       "nicht zwischen einer Minute und 24 Stunden")
    try:
        sperre = _allein(EINSTELLEN_SPERRE)
    except OSError as e:
        return ende(1, f"{pfad} nicht geändert: {e}")
    with sperre:
        try:
            alt = pfad.read_text(encoding="utf-8-sig") if pfad.is_file() else ""
        except (OSError, UnicodeDecodeError) as e:
            return ende(1, f"{pfad} nicht lesbar: {e}")
        zeilen, stelle = [], None
        for zeile in alt.splitlines():
            if zeile.strip().partition("=")[0].strip() == name:
                stelle = len(zeilen) if stelle is None else stelle
                continue
            zeilen.append(zeile)
        if wert:
            neue = f"{name}={shlex.quote(wert)}"
            zeilen.insert(len(zeilen) if stelle is None else stelle, neue)
        try:
            claude_sprechen._ersetzen(
                pfad, ("\n".join(zeilen) + ("\n" if zeilen else "")).encode("utf-8"))
        except OSError as e:
            return ende(1, f"{pfad} nicht schreibbar: {e}")
    try:
        daten, _ = claude_sprechen.settings_lesen()
    except (OSError, UnicodeDecodeError, ValueError):
        daten = {}
    umgebung, _, praefixe = claude_sprechen.hooks_lesen(daten)
    if name in NUR_DATEI:
        # Gilt nur aus der Datei (stumm_standard, der Dienst); env und Präfix überstimmen nichts
        ergebnis["ueberstimmt"] = []
        ergebnis["gilt"] = claude_sprechen.konfig_lesen(pfad)[0].get(name)
        return ende(0)
    ueberstimmt = (["env in settings.json"] if name in umgebung else []) + \
        [f"das Präfix vor dem {e}-Hook" for e, p in praefixe.items() if name in p]
    ergebnis["ueberstimmt"] = ueberstimmt
    # Die Datei frisch gelesen, wie der nächste Hook sie liest
    ergebnis["gilt"] = geltender_wert(name, claude_sprechen.konfig_lesen(pfad)[0], umgebung,
                                      praefixe)
    return ende(0)


def _probe_windows() -> tuple[str, bool]:
    """Unter Windows: Faktor, den einrichten.sh auf dieser Karte gemessen hat (qwen_gguf.py
    probe), und ob er für den Gesprächsmodus zu klein ist. Schwellen wie dort."""
    datei = Path.home() / ".cache" / "stimmwerk" / "qwen-gguf-probe.json"
    try:
        probe = json.loads(datei.read_text(encoding="utf-8"))
        faktor = float(probe["faktor"])
    except (OSError, ValueError, KeyError, TypeError):
        return "keine Messung der Karte; einrichten.sh misst sie", True
    text = (f"{faktor:.2f} Sekunden Ton je Rechensekunde auf {probe.get('geraet', '?')} "
            f"(gemessen {probe.get('zeit', '?')})")
    if faktor < WINDOWS_FLUESSIG:
        return f"{text}; im Gespräch Pausen zwischen den Sätzen", True
    return text, False
