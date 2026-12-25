"""
kette.py - Wartezeiten der Kette vom Hook bis zum ersten Ton auswerten

Liest die Zeilen „Kette:“ des Hook-Skripts aus wiedergabe.log und die Zeilen „Eingang:“ und
„Auftrag:“ des Dienstes aus sprechdienst.log, verbindet sie über die Kennung (kette) und gibt je
Glied und Ereignis n, Median und p90 in Millisekunden aus. Dazu der Anteil der Glieder an den
langsamsten 10 % und die Fälle, die nicht in die Zahlen eingehen (ohne Partner, ohne Ende,
negative Abstände). Über alle Eingänge im Dienst, auch ohne Kette, die Wartezeit in der Schlange
nach Verursacher und den Rest der eigenen Ansage beim Eingang (verursacher, Backlog B15). Nur
Standardbibliothek; die Pfade wie im Hook-Skript und im Dienst, je samt den älteren
Generationen .1, .2, … (protokoll_kuerzen). Reicht --seit vor die früheste Zeile, sagt es das
auf stderr und im JSON unter protokolle_ab.

Usage:
    .venv/bin/python werkzeuge/kette.py [--seit 2026-12-08] [--json]
                                        [--hook-log PFAD] [--dienst-log PFAD]

Exit-Codes: 0 ausgewertet, 1 Protokoll nicht lesbar, 2 falscher Aufruf.
"""

# Läuft auch mit dem System-Python von macOS (3.9), etwa ohne .venv
from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

EREIGNISSE = ("stop", "frage", "freigabe", "notification", "abbruch")
KLEIN = 20  # darunter nur n, Median, Maximum und die Werte
SCHWANZ = 0.10  # Anteil der langsamsten Ketten für die Zuordnung der Glieder
# Glieder in der Reihenfolge der Kette, mit Rechnung in rechnen()
GLIEDER = (
    ("hook_stdin", "Hook bis stdin gelesen"),
    ("transkript", "Warten auf das Transkript"),
    ("hook_uebergabe", "Hook bis Übergabe"),
    ("abspielen_start", "Start von abspielen"),
    ("geraetewahl", "Gerätewahl"),
    ("wiedergabe_lock", "Warten auf wiedergabe.lock"),
    ("client", "sprechen.sh bis Eingang im Dienst"),
    ("schlange", "Warteschlange im Dienst"),
    ("mikrofon", "Mikrofon-Abfrage"),
    ("uebernahme", "Übernahme"),
    ("stimme_plan", "Stimme und Plan"),
    ("sperre_player", "Sperre des Players"),
    ("erstes_stueck", "Erstes Stück gerechnet"),
    ("startschwelle", "Startschwelle des Players"),
    ("stream_dac", "Stream bis DAC"),
    ("stille", "Stille am Anfang des Tons"),
    ("summe", "Summe: Hook bis erster Ton"),
    ("summe_eingereiht", "Summe: Hook bis eingereiht"),
    ("eigen", "Eigenlatenz (Summe ohne Warten)"),
)
WARTEN = ("schlange", "wiedergabe_lock", "sperre_player", "mikrofon")
# Längeres Warten in der Schlange zählt verursacher() nicht: Pause am Mikrofon oder Kaltstart
WARTEN_HOECHSTENS = 600_000  # ms


def hook_log() -> Path:
    """wiedergabe.log wie zustand_ordner im Hook-Skript."""
    basis = os.environ.get("XDG_RUNTIME_DIR") or str(Path.home() / ".cache")
    return Path(basis) / "stimmwerk" / "wiedergabe.log"


def dienst_log() -> Path:
    """sprechdienst.log wie DEFAULT_LOG im Dienst."""
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Logs" / "stimmwerk" / "sprechdienst.log"
    return (Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state")
            / "stimmwerk" / "sprechdienst.log")


def protokolle(pfad: Path) -> list[Path]:
    """pfad samt den älteren Generationen (pfad.1, pfad.2, …, protokoll_kuerzen im Dienst und
    im Hook-Skript), die älteste zuerst. pfad selbst gehört immer dazu, auch wenn er fehlt:
    Dann meldet zeilen den Fehler."""
    aeltere = []
    n = 1
    while pfad.with_name(f"{pfad.name}.{n}").exists():
        aeltere.append(pfad.with_name(f"{pfad.name}.{n}"))
        n += 1
    return [*reversed(aeltere), pfad]


def zeilen(pfad: Path, art: str) -> list[dict]:
    """Die JSON-Objekte hinter „art: “ aus pfad und seinen älteren Generationen; Zeilen ohne
    Zeilenende (tqdm) und Kaputtes überspringt es. Die Reihenfolge zählt nicht: Verbunden wird
    über die Kennung, gefiltert über die Uhrzeit in der Zeile."""
    marke = f"{art}: {{"
    dekoder = json.JSONDecoder()
    gefunden = []
    for teil in protokolle(pfad):
        with open(teil, encoding="utf-8", errors="replace") as datei:
            for zeile in datei:
                stelle = zeile.find(marke)
                if stelle < 0:
                    continue
                try:
                    wert, _ = dekoder.raw_decode(zeile, stelle + len(art) + 2)
                except ValueError:
                    continue
                if isinstance(wert, dict):
                    gefunden.append(wert)
    return gefunden


def fruehester_ms(hooks: list[dict], eingaenge: list[dict]) -> int | None:
    """Früheste Uhrzeit (Epoch-ms) in den Zeilen beider Protokolle, für den Hinweis, dass
    --seit vor ihren Anfang reicht; None ohne Zeilen."""
    werte = [w for w in ([_zahl(z, "t0_ms") for z in hooks]
                         + [_zahl(z, "eingang_ms") for z in eingaenge]) if w is not None]
    return min(werte) if werte else None


def _zahl(werte: dict, name: str):
    wert = werte.get(name)
    return wert if isinstance(wert, (int, float)) and not isinstance(wert, bool) else None


def _abstand(spaet, frueh):
    return None if spaet is None or frueh is None else spaet - frueh


def rechnen(hook: dict, ab: dict | None, eingang: dict | None, ende: dict | None) -> dict:
    """Die Glieder einer Kette in ms; fehlt ein Messpunkt, fehlt das Glied."""
    z = _zahl
    g: dict = {}
    g["hook_stdin"] = z(hook, "stdin_ms")
    g["transkript"] = _abstand(z(hook, "transkript_ms"), z(hook, "stdin_ms"))
    # Von der letzten Marke davor: bei Stop, Notification und Abbruch gibt es kein Transkript
    vorher = z(hook, "transkript_ms")
    if vorher is None:
        vorher = z(hook, "stdin_ms")
    g["hook_uebergabe"] = _abstand(z(hook, "uebergabe_ms"), vorher)
    if ab is not None:
        if None not in (z(ab, "mono_ms"), z(ab, "beginn_ms"), z(hook, "mono_ms"),
                        z(hook, "vor_popen_ms")):
            g["abspielen_start"] = (ab["mono_ms"] + ab["beginn_ms"]
                                    - hook["mono_ms"] - hook["vor_popen_ms"])
        g["geraetewahl"] = _abstand(z(ab, "geraete_ms"), z(ab, "beginn_ms"))
        if ab.get("weg") == "liefern":
            g["wiedergabe_lock"] = _abstand(z(ab, "sperre_ms"), z(ab, "geraete_ms"))
    if eingang is not None:
        g["client"] = z(eingang, "client_ms")
    if ende is not None:
        e = {n: z(ende, f"{n}_ms") for n in ("abgeholt", "mikrofon", "uebernahme", "plan",
                                              "sperre", "gerechnet", "eingereiht", "start",
                                              "ton")}
        g["schlange"] = e["abgeholt"]
        g["mikrofon"] = _abstand(e["mikrofon"], e["abgeholt"])
        g["uebernahme"] = _abstand(e["uebernahme"], e["mikrofon"])
        g["stimme_plan"] = _abstand(e["plan"], e["uebernahme"])
        g["sperre_player"] = _abstand(e["sperre"], e["plan"])
        g["erstes_stueck"] = _abstand(e["gerechnet"], e["sperre"] if e["sperre"] is not None
                                      else e["plan"])
        g["startschwelle"] = _abstand(e["start"], e["eingereiht"])
        stille = z(ende, "stille_ms")
        g["stille"] = stille
        hoerbar = (ende.get("grund") != "abgebrochen" and z(ende, "faktor") != 0
                   and e["ton"] is not None)
        if hoerbar and stille is not None and e["start"] is not None:
            g["stream_dac"] = e["ton"] - stille - e["start"]
        basis = _abstand(z(ende, "eingang_ms"), z(hook, "t0_ms"))
        if basis is not None:
            if hoerbar:
                g["summe"] = basis + e["ton"]
            if e["eingereiht"] is not None:
                g["summe_eingereiht"] = basis + e["eingereiht"]
        if g.get("summe") is not None:
            g["eigen"] = g["summe"] - sum(g.get(n) or 0 for n in WARTEN)
    return {n: w for n, w in g.items() if w is not None}


def kennzahlen(werte: list) -> dict:
    werte = sorted(werte)
    n = len(werte)
    ergebnis = {"n": n, "median": round(statistics.median(werte)), "max": round(werte[-1])}
    if n >= KLEIN:
        ergebnis["p90"] = round(werte[math.ceil(0.9 * n) - 1])
    else:
        ergebnis["werte"] = [round(w) for w in werte]
    return ergebnis


def auswerten(hooks: list[dict], eingaenge: list[dict], enden: list[dict],
              seit_ms: int = 0) -> dict:
    zaehler: dict = {}

    def zaehlen(name: str, wert: str = "") -> None:
        schluessel = f"{name}:{wert}" if wert else name
        zaehler[schluessel] = zaehler.get(schluessel, 0) + 1

    nach_teil: dict = {"hook": {}, "abspielen": {}, "fertig": {}}
    for zeile in hooks:
        if (_zahl(zeile, "t0_ms") or 0) < seit_ms or zeile.get("teil") not in nach_teil:
            continue
        tabelle = nach_teil[zeile["teil"]]
        if zeile.get("kette") in tabelle:
            zaehlen("kennung_doppelt", zeile["teil"])
        tabelle[zeile.get("kette")] = zeile
    eingang_je_kette, auftraege = {}, {}
    for zeile in eingaenge:
        if (_zahl(zeile, "eingang_ms") or 0) < seit_ms:
            continue
        auftraege[(zeile.get("eingang_ms"), zeile.get("nr"))] = {"eingang": zeile}
        if zeile.get("kette"):
            eingang_je_kette[zeile["kette"]] = zeile
    teile = []  # (eingang, Endzeile) je Teil, auch Fortsetzungen, für verursacher()
    for zeile in enden:
        schluessel = (zeile.get("eingang_ms"), zeile.get("nr"))
        if schluessel not in auftraege or "grund" not in zeile:
            continue
        zaehlen("ende", zeile["grund"])
        teile.append((auftraege[schluessel]["eingang"], zeile))
        # Für den ersten Ton zählt der erste Teil, nicht die Fortsetzung
        if not zeile.get("fortsetzung"):
            auftraege[schluessel]["ende"] = zeile
    luecken: dict = {}  # gestreamt und am Stück getrennt: Dort folgt der Start anderen Regeln
    for auftrag in auftraege.values():
        if "ende" not in auftrag:
            zaehlen("dienst_ohne_ende")
            continue
        # Unterläufe des eigenen Players (starts über 1), getrennt nach Streaming
        ende = auftrag["ende"]
        starts = _zahl(ende, "starts")
        if starts is not None and ende.get("grund") == "fertig":
            weg = "gestreamt" if ende.get("erstes_gestreamt") else "am stück"
            zaehlen("unterlauf", f"{weg}/{'ja' if starts > 1 else 'nein'}")
            if _zahl(ende, "luecken_ms"):
                for gruppe in ("je auftrag mit lücke", weg):
                    luecken.setdefault(gruppe, []).append(ende["luecken_ms"])

    # Wer belegte den Sprecher, als ein Auftrag einging: für die Warteschlange je Ursache
    belegt = []
    for auftrag in auftraege.values():
        ende = auftrag.get("ende") or {}
        if None not in (_zahl(ende, "abgeholt_ms"), _zahl(ende, "ende_ms")):
            eingang_ms = auftrag["eingang"]["eingang_ms"]
            belegt.append((eingang_ms + ende["abgeholt_ms"], eingang_ms + ende["ende_ms"],
                           auftrag["eingang"]))

    def ursache(eingang: dict) -> str:
        zeit = eingang.get("eingang_ms") or 0
        for von, bis, anderer in belegt:
            if von <= zeit < bis and anderer is not eingang:
                if anderer.get("geliefert"):
                    return "hinter_geliefert"
                if anderer.get("quelle_k") == eingang.get("quelle_k"):
                    return "hinter_eigener_sitzung"
                return "hinter_anderer_sitzung"
        return "frei"

    reihen: dict = {}  # (glied, gruppe) -> Werte
    summen = []
    for kette, hook in nach_teil["hook"].items():
        ereignis = hook.get("ereignis", "?")
        ab = nach_teil["abspielen"].get(kette)
        weg = ab.get("weg") if ab else "direkt"
        zaehlen("weg", f"{ereignis}/{weg}")
        eingang = eingang_je_kette.get(kette)
        ende = None
        if eingang is not None:
            ende = auftraege.get((eingang.get("eingang_ms"), eingang.get("nr")), {}).get("ende")
        elif weg in ("direkt", "hier", "liefern"):
            zaehlen("hook_ohne_dienst")
        if ende is not None:
            if ende.get("ton_quelle") == "callback":
                zaehlen("ton_aus_callback")
            if _zahl(ende, "faktor") == 0:
                zaehlen("lautstaerke_null")
        glieder = rechnen(hook, ab, eingang, ende)
        for name, wert in glieder.items():
            if wert < 0:
                zaehlen("negativ", name)
                continue
            for gruppe in (ereignis, "alle"):
                reihen.setdefault((name, gruppe), []).append(wert)
        if eingang is not None and "schlange" in glieder:
            reihen.setdefault(("schlange", ursache(eingang)), []).append(glieder["schlange"])
            if eingang.get("kalt"):
                reihen.setdefault(("schlange", "kalt"), []).append(glieder["schlange"])
        if ab is not None and "geraetewahl" in glieder:
            reihen.setdefault(("geraetewahl", f"gerät {ab.get('geraet')}"), []).append(
                glieder["geraetewahl"])
            # Art der Wahl seit B14: sofort, alle oder frist; ältere Zeilen tragen kein Feld
            reihen.setdefault(("geraetewahl", f"wahl {ab.get('wahl') or 'unbekannt'}"),
                              []).append(glieder["geraetewahl"])
        if ende is not None and "erstes_stueck" in glieder:
            zeichen = _zahl(ende, "erstes_zeichen") or 0
            klasse = ("vorrat" if ende.get("erstes_vorrat") else
                      "unter 100" if zeichen < 100 else "100 bis 250" if zeichen <= 250
                      else "über 250")
            reihen.setdefault(("erstes_stueck", f"zeichen {klasse}"), []).append(
                glieder["erstes_stueck"])
            if "erstes_gestreamt" in ende:
                weg = "gestreamt" if ende["erstes_gestreamt"] else "am stück"
                reihen.setdefault(("erstes_stueck", weg), []).append(glieder["erstes_stueck"])
        if ende is not None and "startschwelle" in glieder:
            reihen.setdefault(("startschwelle", f"grund {ende.get('start_grund')}"), []).append(
                glieder["startschwelle"])
        if "transkript" in glieder:
            reihen.setdefault(("transkript", f"ausgang {hook.get('transkript')}"), []).append(
                glieder["transkript"])
        if glieder.get("summe") is not None:
            summen.append(glieder)
    for gruppe, werte in luecken.items():
        reihen[("luecken", gruppe)] = werte
    ohne_hook = len(set(eingang_je_kette) - set(nach_teil["hook"]))
    if ohne_hook:
        zaehler["dienst_ohne_hook"] = ohne_hook

    schwanz: dict = {}
    if summen:
        summen.sort(key=lambda g: g["summe"])
        langsam = summen[-max(1, round(len(summen) * SCHWANZ)):]
        for name, _ in GLIEDER:
            if name.startswith("summe") or name == "eigen":
                continue
            anteile = [g[name] / g["summe"] for g in langsam if g["summe"] > 0 and name in g]
            if anteile:
                schwanz[name] = round(100 * sum(anteile) / len(langsam), 1)
    return {"glieder": {f"{n}|{g}": kennzahlen(w) for (n, g), w in sorted(reihen.items())},
            "schwanz_prozent": schwanz, "schwanz_n": max(1, round(len(summen) * SCHWANZ))
            if summen else 0, "zaehler": dict(sorted(zaehler.items())),
            **verursacher(auftraege, teile)}


def _art(eingang: dict) -> str:
    return ("vorrang" if eingang.get("vorrang") else
            "geliefert" if eingang.get("geliefert") else "normal")


def verursacher(auftraege: dict, teile: list) -> dict:
    """Über alle Eingänge im Dienst, auch ohne Kette (gelieferte Aufträge anderer Geräte):
    Wartezeit in der Schlange je Wartendem, Verursacher und Sitzung (eigene oder fremde),
    geteilt in die Zeit bis zum Ende des Verursachers und danach (hinter weiteren Wartenden).
    Verursacher ist der Teil, der den Sprecher beim Eingang belegte (abgeholt bis ende, auch
    eine Fortsetzung). Dazu der Rest der eigenen Ansage: Kam ein Auftrag, während eine Ansage
    mit Vorrang derselben Quelle noch klang oder wartete, wie lange sie danach noch dauerte; das
    Ablösen (sprechdienst.py --abloesen) soll ihn gegen 0 bringen."""
    belegt = []
    for eingang, zeile in teile:
        if None not in (_zahl(zeile, "abgeholt_ms"), _zahl(zeile, "ende_ms")):
            basis = eingang["eingang_ms"]
            belegt.append((basis + zeile["abgeholt_ms"], basis + zeile["ende_ms"], eingang))
    gruppen: dict = {}
    reste = []
    for auftrag in auftraege.values():
        eingang, ende = auftrag["eingang"], auftrag.get("ende") or {}
        zeit = eingang.get("eingang_ms") or 0
        vor = next(((bis, anderer) for von, bis, anderer in belegt
                    if von <= zeit < bis and anderer is not eingang), None)
        if vor is None:
            continue
        bis, anderer = vor
        eigene = (anderer.get("quelle_k") == eingang.get("quelle_k")
                  and eingang.get("quelle_k") not in (None, "ohne"))
        if eigene and anderer.get("vorrang"):
            reste.append(bis - zeit)
        gewartet = _zahl(ende, "abgeholt_ms")
        if gewartet is None or gewartet > WARTEN_HOECHSTENS:
            continue
        schluessel = (f"{_art(eingang)} hinter {_art(anderer)}, "
                      f"{'eigene' if eigene else 'fremde'} Sitzung")
        g = gruppen.setdefault(schluessel, [0, 0, 0])
        g[0] += 1
        g[1] += gewartet
        g[2] += min(gewartet, bis - zeit)
    gesamt = sum(g[1] for g in gruppen.values()) or 1
    tabelle = {k: {"n": n, "summe_s": round(s / 1000), "bis_ende_s": round(b / 1000),
                   "anteil_prozent": round(100 * s / gesamt, 1)}
               for k, (n, s, b) in sorted(gruppen.items(), key=lambda x: -x[1][1])}
    rest = {"n": len(reste)}
    if reste:
        rest.update({"summe_s": round(sum(reste) / 1000), "median_ms": round(
            statistics.median(reste))})
    return {"verursacher": tabelle, "rest_eigener_ansage": rest}


def _zelle(werte: dict | None) -> str:
    if not werte:
        return "-"
    if "p90" in werte:
        return f"{werte['median']}/{werte['p90']} ({werte['n']})"
    return f"{werte['median']}, max {werte['max']} ({werte['n']})"


def ausgeben(ergebnis: dict) -> None:
    glieder = ergebnis["glieder"]
    gruppen = ("alle", *EREIGNISSE)
    print("Median/p90 in ms (n); unter 20 Fällen Median und Maximum\n")
    print(f"{'Glied':<38}" + "".join(f"{g:>20}" for g in gruppen))
    for name, titel in GLIEDER:
        print(f"{titel:<38}" + "".join(f"{_zelle(glieder.get(f'{name}|{g}')):>20}"
                                       for g in gruppen))
    weitere = sorted(k for k in glieder if k.split("|")[1] not in gruppen)
    if weitere:
        print("\nAufgeteilt")
        titel = {**dict(GLIEDER), "luecken": "Lücken nach Unterlauf (Summe je Auftrag)"}
        for schluessel in weitere:
            name, gruppe = schluessel.split("|")
            print(f"  {titel.get(name, name)}, {gruppe}: {_zelle(glieder[schluessel])}")
    if ergebnis["schwanz_prozent"]:
        print(f"\nAnteil an den langsamsten {ergebnis['schwanz_n']} Ketten (Summe bis Ton)")
        titel = dict(GLIEDER)
        for name, anteil in sorted(ergebnis["schwanz_prozent"].items(), key=lambda x: -x[1]):
            print(f"  {titel[name]}: {anteil} %")
    if ergebnis.get("verursacher"):
        print("\nWartezeit in der Schlange nach Verursacher (alle Eingänge im Dienst)")
        print(f"  {'Wartender hinter Verursacher':<46}{'Fälle':>7}{'Summe s':>9}"
              f"{'bis Ende s':>12}{'Anteil':>9}")
        for name, w in ergebnis["verursacher"].items():
            print(f"  {name:<46}{w['n']:>7}{w['summe_s']:>9}{w['bis_ende_s']:>12}"
                  f"{w['anteil_prozent']:>8} %")
    rest = ergebnis.get("rest_eigener_ansage") or {}
    if rest.get("n"):
        print(f"\nRest der eigenen Ansage beim Eingang: {rest['n']} Fälle, Summe "
              f"{rest['summe_s']} s, Median {rest['median_ms']} ms")
    print("\nGezählt, nicht in den Zahlen")
    for name, anzahl in ergebnis["zaehler"].items():
        print(f"  {name}: {anzahl}")
    klein = {k: v["werte"] for k, v in glieder.items() if "werte" in v}
    if klein:
        print("\nWerte der kleinen Gruppen")
        for schluessel, werte in sorted(klein.items()):
            print(f"  {schluessel}: {werte}")


def _seit(text: str) -> int:
    for muster in ("%Y-%m-%d", "%d.%m.%Y"):
        try:
            return int(time.mktime(datetime.strptime(text, muster).timetuple()) * 1000)
        except ValueError:
            continue
    raise argparse.ArgumentTypeError(f"kein Datum: {text}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Wartezeiten der Kette vom Hook bis zum Ton")
    parser.add_argument("--seit", type=_seit, default=0, metavar="DATUM",
                        help="nur Ketten ab diesem Tag (JJJJ-MM-TT oder TT.MM.JJJJ)")
    parser.add_argument("--json", action="store_true", help="Ergebnis als JSON")
    parser.add_argument("--hook-log", type=Path, default=None, help="wiedergabe.log")
    parser.add_argument("--dienst-log", type=Path, default=None, help="sprechdienst.log")
    args = parser.parse_args(argv)
    hook_pfad = args.hook_log or hook_log()
    dienst_pfad = args.dienst_log or dienst_log()
    try:
        hooks = zeilen(hook_pfad, "Kette")
        eingaenge = zeilen(dienst_pfad, "Eingang")
        enden = zeilen(dienst_pfad, "Auftrag")
    except OSError as e:
        print(f"Protokoll nicht lesbar: {e}", file=sys.stderr)
        return 1
    ergebnis = auswerten(hooks, eingaenge, enden, args.seit)
    # Ältere Zeilen fallen mit den Generationen weg (protokoll_kuerzen); reicht --seit davor,
    # sind die Zahlen unvollständig, ohne dass sie es zeigen
    frueh = fruehester_ms(hooks, eingaenge)
    if args.seit and frueh is not None and frueh - args.seit > 24 * 3600 * 1000:
        ab = time.strftime("%d.%m.%Y", time.localtime(frueh / 1000))
        ergebnis["protokolle_ab"] = ab
        print(f"Hinweis: Die Protokolle reichen nur bis {ab} zurück, --seit davor zählt nicht "
              "mit", file=sys.stderr)
    if args.json:
        print(json.dumps(ergebnis, ensure_ascii=False, indent=2))
    else:
        ausgeben(ergebnis)
    return 0


if __name__ == "__main__":
    sys.exit(main())
