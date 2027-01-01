"""
claude_sprechen.py - Claude-Code-Hooks für gesprochene Antworten über den Sprechdienst

Verbindet Claude Code mit dem Sprechdienst dieses Repos (sprechen.sh). Spricht nur, was
Claude ausdrücklich zum Sprechen markiert, nicht die ganze Antwort: Tabellen, Code und Pfade
lassen sich nicht vorlesen. Die Markierung schreibt Claude im Gesprächsmodus (/sprechen,
siehe sprechen.md daneben) als HTML-Kommentar ans Ende der Antwort:

    <!-- sprechen: Gesprochene Fassung der Antwort in ganzen Sätzen. -->

Es zählt nur eine Marke außerhalb eines Codeblocks, die eine Zeile beginnt oder die Antwort
beendet (marke_finden); eine Marke in Backticks oder mitten im Text ist ein Beispiel.

Usage (als Hook, Eingabe ist das Hook-JSON auf stdin; Einrichtung: README.md daneben):
    .venv/bin/python integrationen/claude-code/claude_sprechen.py stop     Marke sprechen
    .venv/bin/python integrationen/claude-code/claude_sprechen.py prompt   Stoppwort erkennen
    .venv/bin/python integrationen/claude-code/claude_sprechen.py start    Modus von Anfang an
    .venv/bin/python integrationen/claude-code/claude_sprechen.py notification  Ansage beim Warten
    .venv/bin/python integrationen/claude-code/claude_sprechen.py frage     Rückfrage ansagen
    .venv/bin/python integrationen/claude-code/claude_sprechen.py freigabe  Freigabe ansagen
    .venv/bin/python integrationen/claude-code/claude_sprechen.py abbruch   Abbruch durch Fehler
    .venv/bin/python integrationen/claude-code/claude_sprechen.py anzeige   Marke in Apps zeigen
    .venv/bin/python integrationen/claude-code/claude_sprechen.py pruefen [--json]  prüfen
    .venv/bin/python integrationen/claude-code/claude_sprechen.py eintragen [--immer-an]
        [--ansage-warten] [--anzeige] [--umstellen] [--anwenden [PRUEFWERT]] [--json]
        Hooks eintragen
    .venv/bin/python integrationen/claude-code/claude_sprechen.py austragen
        [--anwenden [PRUEFWERT]] [--json]                                   Hooks austragen
    .venv/bin/python integrationen/claude-code/claude_sprechen.py einstellen NAME=WERT [--json]
    python3 integrationen/claude-code/claude_sprechen.py taste-stopp  beenden, was hier klingt
    python3 integrationen/claude-code/claude_sprechen.py taste-pause  anhalten oder weitersprechen,
        nur wo der Dienst selbst spielt; Exit 1, wenn nichts klingt oder wartet
    python3 integrationen/claude-code/claude_sprechen.py nochmal      letzte Antwort hier noch einmal
    python3 integrationen/claude-code/claude_sprechen.py nochmal N | --kennung ID   aus dem Verlauf
    python3 integrationen/claude-code/claude_sprechen.py nochmal --ganz [N | --kennung ID]
        die ganze Antwort aus dem Verlauf, zum Hören aufbereitet (hoerbar)
    python3 integrationen/claude-code/claude_sprechen.py verlauf [--json [--anzahl N]] | --loeschen
    python3 integrationen/claude-code/claude_sprechen.py nachhoeren [--json]   spielt je Sitzung
        die letzte Antwort, wenn sie still blieb, weil niemand da oder das Gerät stumm war; mit
        --json nur die Liste; Exit 1, wenn es gerade nicht geht
    python3 integrationen/claude-code/claude_sprechen.py nachhoeren --ab N | --ab-kennung ID
        spielt alle Antworten ab diesem Eintrag des Verlaufs bis zur neuesten, auch schon gehörte;
        Exit 1 auch, wenn es dort nichts zu spielen gibt
    python3 integrationen/claude-code/claude_sprechen.py taste-stumm  alle Geräte stumm oder laut
        (stumm mit SPRECHEN_STUMM_DAUER, wenn die Einstellungsdatei sie setzt)
    python3 integrationen/claude-code/claude_sprechen.py taste-stumm DAUER   alle Geräte stumm
        mit dieser Frist (30m, 2h, bis 17:30), auch wenn sie schon stumm sind; Exit 2, wenn
        DAUER keine Dauer ist
    python3 integrationen/claude-code/claude_sprechen.py taste-laut   alle Geräte laut, auch wenn
        sie es schon sind. Beide enden mit 1, wenn dieses Gerät nicht folgte
    python3 integrationen/claude-code/claude_sprechen.py projekte [--json]   Projekte der letzten
        24 Stunden und stumme Projekte, im Fernbetrieb vom Rechner, der rechnet
    python3 integrationen/claude-code/claude_sprechen.py projekt-stumm NAME DAUER   Projekt mit
        Frist stumm (30m, 2h, bis 17:30); Exit 2, wenn DAUER keine Dauer ist
    python3 integrationen/claude-code/claude_sprechen.py projekt-laut NAME | --alle
    python3 integrationen/claude-code/claude_sprechen.py projekt-solo NAME [DAUER]   Projekt in
        die Solo-Liste; ohne DAUER gilt die laufende Frist, ist Solo aus, die Standardfrist;
        Exit 2, wenn DAUER keine Dauer ist
    python3 integrationen/claude-code/claude_sprechen.py projekt-solo-aus NAME | --alle
    python3 integrationen/claude-code/claude_sprechen.py lautstaerke [PROZENT] [--json]
        Lautstärke dieses Geräts lesen oder setzen, 0 bis 100
    python3 integrationen/claude-code/claude_sprechen.py mikrofon [an|aus] [--json]
        Pause, solange ein anderes Programm das Mikrofon benutzt, nur macOS; Exit 1, wenn das
        hier nicht geht
    python3 integrationen/claude-code/claude_sprechen.py ausreden [an|aus] [--json]
        Antworten ausreden lassen, bevor eine Rückfrage oder Freigabe einer anderen Sitzung
        klingt; aus: Sie unterbricht nach dem laufenden Satz
    python3 integrationen/claude-code/claude_sprechen.py vorrat [an|aus|leeren|letzte-neu]
        [--json]   Vorrat fester Ansagen im Dienst hier: schalten, alle oder die letzte
        Aufnahme löschen; gelöschte rechnet der Dienst beim nächsten Mal neu
    python3 integrationen/claude-code/claude_sprechen.py daempfen [an|aus|wache|kurzbefehle]
        [--json]   andere Töne leiser, solange hier Stimmwerk klingt, nur macOS und nur mit der
        Mac-App; kurzbefehle richtet die Kurzbefehle für SoundSource ein, wenn der Weg nicht ruht
    python3 integrationen/claude-code/claude_sprechen.py daempfung [PROZENT] [--json]
        wie laut andere Töne dabei bleiben, 0 bis 100 (Vorgabe 50)
    python3 integrationen/claude-code/claude_sprechen.py marke [an|aus] [--json]
        Sprechmarke in Apps, die Claude Code einbetten (T3 Code), als Zitatzeile zeigen; braucht
        eintragen --anzeige
    python3 integrationen/claude-code/claude_sprechen.py datei TEXT   Datei ohne .venv, Ton über ssh

Was die Hooks tun, wann sie stumm bleiben und wie Fernbetrieb und Gerätewahl zusammenspielen,
steht in README.md daneben; hier nur das Nötigste zum Lesen des Codes:

- Den Modus je Sitzung (an, aus, datei) hält eine Datei unter XDG_RUNTIME_DIR (sonst ~/.cache)
  fest. Der Prompt-Hook schreibt sie bei /sprechen, der SessionStart-Hook beim ersten Start der
  Sitzung, nach einem Fork aus dem Transkript. Ohne Datei gilt das Transkript.
- Stop im Modus an ohne Sprechmarke spricht ERSATZ und schreibt eine Zeile in wiedergabe.log,
  außer die Sitzung pausiert nur (pausiert).
- Notification spricht vor seinem Satz die Marke, die Claude vor einer Rückfrage schrieb
  (offene_marke); was ein Hook gesprochen hat, steht je Sitzung unter gesprochen/, bis der
  Prompt-Hook eine neue Eingabe sieht.
- frage (PreToolUse für AskUserQuestion und ExitPlanMode) und freigabe (PermissionRequest)
  sagen Rückfrage und Freigabe sofort an, mit Frage und Optionen oder Zweck und Beschreibung,
  nie mit Befehl oder Pfad. freigabe lässt Rückfrage und Plan aus, die bekommt es auch; danach
  schweigt Notification bei permission_prompt (angesagt/, ANSAGE_FENSTER). Mit festem Satz
  geht der Auftrag mit --vorrang an den eigenen Dienst (vertonen), nie über --liefern.
- Stop, frage, freigabe und abbruch geben --abloesen mit dem Start des Hooks mit
  (ABLOESEN_EREIGNISSE): Der Dienst beendet dann ältere Rückfragen und Freigaben derselben
  Sitzung, die noch klingen oder warten, denn die Sitzung ist weitergegangen. Notification
  nicht, ebenso nie über --liefern. Die Freigabe eines Subagenten trägt --subagent und bleibt,
  wenn der Hauptfaden weitergeht.
- frage und freigabe nennen dem Dienst dazu Transkript und Kennung ihres Aufrufs
  (--bis-ergebnis): Er beendet die Ansage, sobald dort das Ergebnis steht, bei einer Rückfrage
  also gleich nach der Antwort, bei einer Freigabe mit dem Ende des Befehls. Eine Freigabe trägt
  keine Kennung, der Hook sucht ihren Aufruf (ergebnis_der_freigabe). Steht er nach
  FREIGABE_WARTEN noch nicht im Transkript, klingt die Ansage schon, und der Hook reicht die
  Kennung über eine Datei nach (--kennung-aus, kennung_nachreichen). War der Befehl schon vor
  dem Start des Hooks abgelehnt, sagt freigabe nichts an (ABLEHNUNG_VORLAUF).
- abbruch (StopFailure, kommt statt Stop bei einem Fehler der API) sagt einen festen Satz je
  Feld error, beim Abo-Limit mit der Uhrzeit, ab der es weitergeht; den Fehlertext selbst nie.
  Ein Limit oder Kontofehler klingt einmal für alle Sitzungen, ein anderer Fehler einmal je
  Sitzung (abgebrochen/, ABBRUCH_FENSTER); eine neue Eingabe gibt die Sitzung wieder frei.
- Text, der nach Zugangsdaten aussieht (geheimnis_verdacht), spricht kein Hook: Eine Marke fällt
  weg, eine Ansage wird zum festen Satz.
- Stop- und Prompt-Hook geben die session_id als --quelle mit, ein Stopp trifft die eigene
  Sitzung. Ein Stoppwort ohne eigene Ausgabe trifft, was gerade klingt (ausgabe_stoppen).
- Mit SPRECHEN_ENTFERNT oder SPRECHEN_GERAETE läuft die Wiedergabe in einem Hintergrundprozess
  (abspielen), damit der Stop-Hook sofort zurückkehrt. Sperren: wiedergabe.lock hier für die
  Sitzungen dieses Geräts, player.lock auf dem abspielenden Gerät (FERN_PLAYER).
- pruefen, eintragen, austragen und einstellen stehen in hook_einrichtung.py daneben; kein Hook
  lädt es (_einrichtung).
- pruefen ist kein Hook, sondern ein Befehl für das Terminal: Er liest die Hook-Einträge aus
  ~/.claude/settings.json und meldet je Gerät, was fehlt (Exit 1).
- eintragen und austragen ändern settings.json (unter CLAUDE_CONFIG_DIR, sonst ~/.claude) und den
  Link commands/sprechen.md daneben. Ohne --anwenden zeigen sie nur, was sich ändern würde, mit
  einem Prüfwert über Datei, Optionen und Link; --anwenden mit diesem Prüfwert schreibt nur, wenn
  alles noch so ist. Eingetragen werden das Python und das Skript, mit denen der Befehl läuft,
  hinter einem Schutz, der den Hook still enden lässt, wenn Python oder Skript fehlen (etwa nach
  dem Löschen der App); eigene Einträge ohne ihn bekommen ihn nachträglich (Aktion
  „geschützt“), und ein falscher Unterbefehl wird ersetzt („berichtigt“). Einträge anderer
  Installationen ändert nur --umstellen; andere Hooks, Präfixe und Felder bleiben. Muss ein Befehl
  weg oder anders lauten, der mehr aufruft als dieses Skript, bleibt er unberührt und ist ein
  Konflikt. Vor dem Schreiben entsteht eine
  Sicherung; ein Symlink settings.json bleibt ein Symlink. Zwei Aufrufe laufen nacheinander
  (EINRICHTEN_SPERRE), und schreibt Claude Code dazwischen, bricht der Aufruf ab.
- einstellen schreibt eine Zeile in die Einstellungsdatei und meldet, wenn settings.json den
  Wert überstimmt, mit --json auch den Wert, der für den Stop-Hook gilt (gilt). Eine Stimme,
  die es nicht gibt, ein Tempo außerhalb von TEMPO_BEREICH und eine Stumm-Dauer, die
  dauer_sekunden nicht versteht, lehnt es ab.
- Der SessionStart- und der Prompt-Hook starten im Modus an oder datei den Dienst vor
  (sprechen.sh --vorstart), wenn er hier läuft und noch nicht gestartet ist: Das Modell lädt,
  während Claude schreibt.
- taste-stopp und nochmal sind für Tastenkürzel auf dem Gerät, das spielt: Sie wirken auf
  player.lock und LETZTE_PCM daneben, wo der Dienst läuft auch auf dessen eigene Wiedergabe.
- Stop- und Notification-Hook schreiben den Text jeder Sprechmarke in den Verlauf
  (VERLAUF_ORDNER), bevor ein Gerät gewählt wird; feste Sätze nicht, außer dem Ersatzsatz des
  Stop-Hooks und einem Satz, der wegen Solo still bleibt. Der Stop-Hook legt die ganze Antwort
  dazu (Feld antwort), außer im Zug von /sprechen ganz. Bleibt die Antwort still, vermerkt das
  der Eintrag. nochmal N und nochmal --kennung vertonen einen Eintrag neu, über die Gerätewahl
  wie eine Antwort, mit --ganz die ganze Antwort (hoerbar); verlauf listet und löscht. Die
  Mac-App zeigt ihn im Menü.
- taste-pause (Menü der App) hält den Dienst dieses Geräts an und lässt ihn weitersprechen
  (sprechdienst.py, Pause von Hand). Antworten tragen dafür ihre Kennung im Verlauf mit
  (--verlauf-kennung): Verfallen sie in der Pause, vermerkt der Dienst sie als verpasst.
- nachhoeren (Menü der App, /sprechen nachhören) startet einen Hintergrundprozess, der die
  verpassten Antworten nacheinander spielt (nachhoeren_liste) und jede abwartet. Stopp, „Psst“
  und Stumm schreiben eine Marke (NACHHOEREN_STOPP), die ihn ganz beendet. Was zu Ende klang,
  verliert den Vermerk still. Was andere Rechner verpasst haben, steht nur in deren Verlauf.
  Mit --ab N oder --ab-kennung ID spielt derselbe Prozess alles ab einer Stelle im Verlauf bis zu
  dem Eintrag, der beim Start der neueste war (verlauf_ab), ohne Zwischensätze, feste Ansagen,
  stumme Projekte und, was wegen Solo still ist.
- /sprechen ganz geht an Claude (sprechen.md, „Bei ganz“) und ändert den Modus nicht; der
  Prompt-Hook fängt es ab, wo niemand die Antwort hörte (ganz_sperre).
- /sprechen stumm und /sprechen laut (oder taste-stumm und taste-laut) legen die Datei STUMM neben
  player.lock auf diesem Gerät, auf den Geräten der Gerätewahl und dem Mac, der rechnet, an oder
  löschen sie. Wo sie liegt, spielt nichts (SPERRE_PY, FERN_PLAYER, abspielen, sprechen_lassen, dazu
  der Dienst selbst, sprechdienst.py); der Modus der Sitzungen bleibt, wie er war.
  /sprechen stumm DAUER (30m, 2h, bis 17:30; stumm_dauer) schreibt eine Frist in die zweite
  Zeile, ohne Dauer gilt SPRECHEN_STUMM_DAUER. taste-stumm DAUER schreibt die Frist ebenso,
  ohne umzuschalten; das Menü „Stumm für“ der App ruft es. Ist sie vorbei, gilt die Datei nicht
  mehr, und wer sie liest und spielen will, räumt sie weg (stumm_seit, SPERRE_PY). Einen
  Prozess, der zur Frist löscht, gibt es nicht: Ein älterer Stand auf einem Gerät bleibt stumm,
  bis ein neuer Leser dort spielt oder /sprechen laut ihn erreicht.
- Ein Projekt auf Zeit stumm (/sprechen stumm projekt DAUER, projekt-stumm, Menü „Projekte“ der
  App) ist eine Zeile in STUMM_PROJEKTE auf dem Gerät, das rechnet. Es schweigen nur fertige
  Antworten: Der Stop-Zweig setzt das Merkmal PROJEKT_VARIABLE mit dem Projekt, über ssh als env
  vor sprechen.sh. Geprüft wird im Stop-Zweig (ohne SPRECHEN_ENTFERNT), in sprechdienst.py vor
  dem Start des Dienstes (STUMM_PROJEKT_RC, abspielen vermerkt es im Verlauf) und im Dienst bei
  der Übernahme eines wartenden Auftrags. Was beim Schalten schon klingt, spielt zu Ende.
- Solo (/sprechen solo [DAUER], projekt-solo, Menü „Projekte“ der App) ist die Datei
  SOLO_PROJEKTE auf dem Gerät, das rechnet: Bis zur Frist sprechen nur die Projekte darin. Aus
  jedem anderen Projekt schweigt alles, auch Rückfragen, Freigaben und Abbrüche. Dafür gibt
  sprechen_lassen jeder Ansage das Merkmal HERKUNFT_VARIABLE mit, über ssh als env davor.
  Geprüft wird an denselben drei Stellen wie beim stummen Projekt, nach ihm (stumm gewinnt);
  sprechdienst.py endet dann mit SOLO_RC. Eine still gebliebene Ansage kommt mit ihrem ganzen
  Text in den Verlauf, auch ein fester Satz (STILL_SOLO). Ohne Projekt klingt ein Auftrag immer.
- lautstaerke (Regler der Mac-App) legt die Datei LAUTSTAERKE neben player.lock nur auf diesem
  Gerät an. Leiser machen sie der Dienst, der selbst spielt (sprechdienst.py), und der Halter
  der Sperre (SPERRE_PY), beide beim Abspielen; was mitgeschrieben oder geliefert wird, bleibt
  unverändert.
- mikrofon an (Menü der App) legt die Datei MIKROFON neben player.lock nur auf diesem Gerät an.
  Solange sie liegt, hält der Dienst hier an, wenn ein anderes Programm das Mikrofon benutzt
  (sprechdienst.py, _mikrofon_wache, über mikrofon.py), und hält dabei auch player.lock, damit
  kein anderer Rechner hier spielt. Ein Gerät ohne eigenen Dienst pausiert nicht.
- ausreden aus (Menü der App) legt die Datei AUSREDEN_AUS neben player.lock nur auf diesem Gerät
  an. Ohne sie redet eine laufende Antwort aus, bevor ein Auftrag mit --vorrang klingt; liegt
  sie, hält der Dienst hier die Antwort einer anderen Sitzung nach dem laufenden Satz an
  (sprechdienst.py, _vorrang_wartet). Ein Gerät ohne eigenen Dienst unterbricht nie.
- kopfhoerer an (Menü der App) legt die Datei NUR_KOPFHOERER neben player.lock nur auf diesem
  Gerät an, nur unter macOS. Solange sie liegt, klingt hier nur etwas, wenn der Ton auf einem
  Kopfhörer landet (werkzeuge/kopfhoerer.py), auch keine Rückfrage. Der Dienst prüft es, bevor er
  selbst spielt; für Ton, den ein anderer Rechner liefert, und für „Nochmal“ prüft es der Halter
  der Sperre (SPERRE_PY) und bindet den Player an das Gerät. Was still blieb, gilt als verpasst
  (STILL_KOPFHOERER). Lässt sich das Gerät nicht bestimmen, bleibt es still. kopfhoerer geraet-an
  bestätigt das jetzige Ausgabegerät als Kopfhörer. Ein älterer Stand auf einem Rechner, der
  hierher liefert, kennt den Schalter nicht und spielt trotzdem.
- daempfen an (Menü der App) legt die Datei DAEMPFEN neben player.lock nur auf diesem Gerät an,
  daempfung (Regler der App) die Stärke daneben. Die App startet daempfen wache
  (werkzeuge/daempfen.py), die player.lock beobachtet, ohne die Sperre zu nehmen. Solange hier
  etwas klingt, nimmt die App mit einem Process-Tap von Core Audio allen anderen Programmen den
  Ton ab. Solange SoundSource läuft, dämpft die Wache über zwei Kurzbefehle für SoundSource,
  aber nur mit ausgeschalteten Live-Aktivitäten für Kurzbefehle (soundsource_daempft() in
  daempfen.py), sonst ruht das Dämpfen; was dort gedämpft und in daempfen.soundsource gesichert
  ist, stellt die Wache oder daempfen aus zurück. Ohne App, unter Linux und unter Windows dämpft
  nichts.
- marke an (Menü der App) legt die Datei MARKE_ZEIGEN neben player.lock an, auf dem Gerät, auf
  dem Claude Code läuft. Der Hook MessageDisplay (anzeige, eintragen --anzeige) formt dann die
  letzte Marke zur Zeile „> 🔊 …“, aber nur, wenn eine Nachricht auf einmal kommt (index 0 und
  final). So liefert Claude Code sie über das Agent SDK an Apps wie T3 Code, die HTML-Kommentare
  sonst unsichtbar machen. Im Terminal kommt jede Zeile einzeln, dort bleibt die Marke roh.
- Ein Zwischensatz vor längerer Arbeit steht in einer eigenen Marke, „<!-- zwischendurch: … -->“
  (ZWISCHENMARKE). Der Hook anzeige sieht sie, bevor das erste Werkzeug läuft, und startet dafür
  einen eigenen Prozess (Unterbefehl zwischendurch, intern); marke an und aus ändern daran
  nichts. Für den Stop-Hook ist sie keine Sprechmarke. Der Satz entfällt, solange er nicht klingt,
  sobald die Sitzung weiter ist oder er älter als ZWISCHEN_HOECHSTENS ist: im Dienst über
  --zwischen, auf dem Weg zu anderen Geräten in abspielen (zwischensatz_veraltet).
- Unter Windows (WINDOWS) ohne SPERRE_PY: Gespielt wird immer im Hintergrundprozess mit ffplay,
  ob der Ton aus dem Fernbetrieb kommt oder vom Dienst hier (nach einrichten.sh, Vulkan-Karte;
  er liefert nur, kern_befehl). Der Hintergrundprozess sperrt mit msvcrt, nennt sich in
  _spielt_pfad, und ein Stopp beendet ihn mit taskkill. ssh läuft dort über Named Pipes
  (_popen), der Command ist eine Kopie statt eines Links (link_lage). „Nochmal“ ohne Argument
  gibt es dort nicht, den Verlauf schon.

Einstellungen über Umgebungsvariablen oder je Gerät in ~/.config/stimmwerk/sprechen.conf
(XDG_CONFIG_HOME, eine Zeile NAME=WERT je Variable, außer SPRECHEN_AUS); die Umgebung gilt vor
der Datei (konfig_anwenden):
    SPRECHEN_STIMME  Stimme aus stimmen/ oder dem privaten Ordner (eigene_stimmen_ordner;
                     Standard: kollege, ein sachlicher Gesprächston)
    SPRECHEN_STIMMEN  eigene Stimme je Projekt, Paare Projekt=Stimme durch Leerzeichen getrennt
                     ("stimmwerk=dozent notizen=erzaehler"); Projekt ist der Ordnername wie bei
                     der Ansage, ohne Paar gilt SPRECHEN_STIMME (projekt_stimme); mehrere
                     Stimmen durch Komma ("notizen=erzaehler,dozent"): die erste spricht, eine
                     Marke wie <!-- sprechen dozent: … --> wählt eine der übrigen
    SPRECHEN_NAMEN   anderer Name für ein Projekt, Paare Ordner=Name durch Leerzeichen getrennt
                     (".claude=Leitstand dta-agent=Rechnungs-Agent"); ihn nennen Ansage, Menü
                     und Verlauf, und unter ihm ist das Projekt stumm oder im Solo. Ein
                     Bindestrich im Namen wird zum Leerzeichen
    SPRECHEN_ANSAGE  0: kein „Aus <Projekt>.“ beim Wechsel der Sitzung (Standard: Ansage an)
    SPRECHEN_TEMPO   Sprechtempo 0.5 bis 2.0 (Standard: 1.0, nur damit streamt der Dienst);
                     das Menü der App bietet eine Auswahl daraus an (Kennung.tempoWerte)
    SPRECHEN_LAUTER  Anhebung in dB, 0 bis 15 (Standard: 8). Die Stimmen liegen bei rund
                     -21 LUFS; 8 dB mit Limiter bringen sie auf rund -14 LUFS, so laut wie
                     Musik bei Streamingdiensten, damit sie daneben hörbar bleiben.
    SPRECHEN_UNTERBRECHEN  1: jede neue Eingabe bricht die laufende Ausgabe ab (bis v0.6.1
                     das Verhalten ohne Einstellung)
    SPRECHEN_ZWISCHENDURCH  0: keine Zwischensätze vor längerer Arbeit (zwischendurch)
    SPRECHEN_AUS     1: alle Hooks tun nichts, für Dienste, die Claude ohne Nutzer starten
                     (Bots, zeitgesteuerte Läufe) und dabei die Einstellungen des Nutzers laden.
                     Kein Modus von Anfang an, kein Ton, kein Stoppwort; die Eingabe geht
                     unverändert an Claude
    SPRECHEN_ENTFERNT       ssh-Ziel des Rechners, der rechnet (sprechen.sh --liefern): ein Mac
                            mit Apple Silicon oder Linux mit NVIDIA-Karte; der Ton spielt hier
    SPRECHEN_ENTFERNT_REPO  Ort dieses Repos dort (Standard: derselbe Pfad unter ~ wie hier)
    SPRECHEN_PLAYER         Player-Befehl, der 16-Bit-PCM (24 kHz, mono) von stdin spielt
                            (Standard: der erste aus PLAYER)
    SPRECHEN_GERAETE   ssh-Ziele oder "hier", durch Leerzeichen getrennt; der Ton spielt auf
                       dem zuletzt benutzten, eines mit Eingabe vor höchstens 10 s gilt sofort.
                       Das Stoppwort liest die Variable aus dem Stop-Hook in settings.json, wenn
                       der Prompt-Hook sie nicht hat
    SPRECHEN_LEERLAUF  Sekunden; ist jedes Gerät länger unbenutzt, bleibt die Antwort stumm
                       (Standard: 1800)
    SPRECHDIENST_LEERLAUF  Sekunden ohne Auftrag, nach denen der Sprechdienst auf diesem Gerät
                       endet (Standard: 1200, mindestens 60); liest der Dienst selbst
    SPRECHEN_AUSGABE   Ausgabegerät des Sprechdienstes auf diesem Gerät, Name oder Nummer wie
                       in sounddevice (Standard: das Standardgerät); liest der Dienst selbst
    SPRECHEN_STUMM_DAUER  Frist für ein stumm ohne Dauer, auch über taste-stumm ohne DAUER und
                       den Menüeintrag „Stumm“ (30m, 2h, 1h30; Standard: keine). Gilt nur aus
                       der Einstellungsdatei: Die App ruft taste-stumm ohne die Umgebung von
                       Claude Code auf
    SPRECHEN_MIKROFON_IGNORIEREN  Bundle-IDs oder Programmnamen, die bei mikrofon an nicht
                       zählen, durch Leerzeichen getrennt (com.rogueamoeba.arkaudiod zählt nie).
                       Liest der Dienst selbst und nur aus der Einstellungsdatei

Hooks laufen außerhalb einer Bash-Sandbox; nur dort stehen Metal und Audio zur Verfügung.
Fehler gehen nach stderr und brechen die Sitzung nie ab (Exit 0). Nur Standardbibliothek.
"""

# Ein Hook-Eintrag mit dem System-Python (3.9 auf macOS) scheiterte sonst schon beim
# Laden an "str | None"; das Skript selbst braucht nur die Standardbibliothek
from __future__ import annotations

import argparse
import datetime
import hashlib
import importlib.util
import itertools
import json
import logging
import os
import re
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

# Unter Windows spielt dieses Gerät, was ein anderer Rechner über ssh liefert (SPRECHEN_ENTFERNT)
# oder der Dienst hier nach einrichten.sh. Die Hook-Einträge sind Befehle für Git Bash, Python von
# python.org
WINDOWS = sys.platform == "win32"
if WINDOWS:
    import msvcrt
else:
    import fcntl

# Start dieses Prozesses für die Messpunkte der Kette (Stoppuhr), so früh wie möglich: Uhrzeit und
# time.monotonic in ms
_GESTARTET = (time.time_ns() // 1_000_000, time.monotonic_ns() // 1_000_000)

REPO = Path(__file__).resolve().parents[2]
SKRIPT = Path(__file__).resolve()
# Socket des Sprechdienstes, wie DEFAULT_SOCKET in sprechdienst.py (für den Vorstart); unter
# Linux nicht unter XDG_RUNTIME_DIR, Grund dort
DIENST_SOCKET = (Path.home() / "Library" / "Caches" if sys.platform == "darwin"
                 else Path.home() / ".cache") / "stimmwerk" / "sprechdienst.sock"
# SessionStart: der Abschnitt von sprechen.md, den /sprechen ohne Argument lädt, ohne die
# Bestätigung; so bleibt sprechen.md die einzige Quelle der Regeln
COMMAND = Path(__file__).resolve().parent / "sprechen.md"
EINSCHALTEN = "## Sonst: Modus einschalten"
BESTAETIGEN = "Bestätige das Einschalten"
START_KENNUNG = "Der Gesprächsmodus ist in dieser Sitzung von Anfang an eingeschaltet"
VORSPANN = (START_KENNUNG + " (SessionStart-Hook von Stimmwerk), ohne Bestätigung. "
            "/sprechen aus schaltet ihn ab, /sprechen datei auf Audiodateien um. "
            "Bis dahin gilt:\n\n")
# Nach dem Kompaktieren im Datei-Modus: der Abschnitt „Bei datei“ statt der Regeln für Ton.
# Ohne START_KENNUNG, sonst läse modus() den Kontext im Transkript als „an“
DATEI_ABSCHNITT = "## Bei `datei`"
DATEI_BESTAETIGEN = "Bestätige mit genau dieser Antwort"
# Der Abschnitt verweist auf die Regeln „Knapp“, „Natürlich“ und „Wenn es auf dich ankommt“
# weiter unten; die kommen mit
KNAPP = "### Knapp"
WAS_SONST = "### Was sonst gilt"
VORSPANN_DATEI = ("Der Gesprächsmodus dieser Sitzung steht auf Datei (/sprechen datei, vom "
                  "Hook von Stimmwerk festgehalten), ohne Bestätigung. /sprechen "
                  "schaltet auf Ton, /sprechen aus ab. Bis dahin gilt:\n\n")
# Der Prompt-Hook bekommt die Eingabe so, wie sie getippt wurde (Hook-Doku, UserPromptSubmit).
# $sprechen ist die Form für Codex: Dessen Oberfläche nimmt jede Eingabe mit / als eigenen
# Befehl und lehnt /sprechen ab, $sprechen reicht sie unverändert weiter (Codex 0.172.0, 02.12.2026)
SPRECHEN_EINGABE = re.compile(r"\s*[/$]sprechen(?:\s+(.*))?\Z", re.DOTALL)
# /sprechen stumm und laut: Stummschalter für alle Sitzungen, der Prompt-Hook erledigt sie
SCHALTER = ("stumm", "laut")
# /sprechen stumm DAUER (stumm_dauer): die Wörter, die der Parser kennt. Der Port nach voicemill
# tauscht diese Tabelle, die Regeln bleiben
STUMM_FUER = "für"
STUMM_BIS = "bis"
STUMM_MORGEN = "morgen"
STUMM_UHR = ("uhr", "h")
STUMM_EINE = "eine"
STUMM_HALBE_STUNDE = ("halbe stunde", "eine halbe stunde")
STUMM_MINUTEN = ("m", "min", "minute", "minuten")
STUMM_STUNDEN = ("h", "std", "stunde", "stunden")
STUMM_DAUER_GRENZEN = (60, 24 * 3600)  # Sekunden; länger ist vergessen, dafür gibt es stumm
STUMM_HINWEIS_MAX = 40  # Zeichen einer unverständlichen Dauer, die die Meldung wiederholt
# Standardfrist für ein stumm ohne Dauer, auch für taste-stumm ohne DAUER aus Menü und
# Tastenkürzel. Gilt nur aus der Einstellungsdatei: Die App ruft taste-stumm ohne die Umgebung von
# Claude Code auf
STUMM_DAUER = "SPRECHEN_STUMM_DAUER"
# Ausnahmen der Pause bei belegtem Mikrofon; liest der Dienst selbst und nur aus der Datei, wie
# MIKROFON_IGNORIEREN in sprechdienst.py
MIKROFON_IGNORIEREN = "SPRECHEN_MIKROFON_IGNORIEREN"
# Sekunden; ältere Dateien unter modus/ und gesprochen/ räumt das nächste Schreiben dort weg
MODUS_HALTEN = 30 * 24 * 3600
# Notification: ein fester Satz je Typ. idle_prompt fehlt mit Absicht: Er kommt rund 60 s nach
# jeder Antwort, die der Stop-Hook gerade gesprochen hat
HINWEISE = {
    "permission_prompt": "Claude wartet auf deine Freigabe.",
    "elicitation_dialog": "Claude wartet auf deine Eingabe.",
    "elicitation_url_dialog": "Claude wartet auf deine Eingabe.",
}
# Eine Rückfrage von Claude kommt in Oberflächen auf Basis des Agent SDK als permission_prompt mit
# "Claude needs your permission to use AskUserQuestion" (gemessen am 27.11.2026 in T3 Code)
RUECKFRAGE = "Claude hat eine Frage an dich."
# Rückfrage und Freigabe sofort: PreToolUse für AskUserQuestion und ExitPlanMode (frage),
# PermissionRequest für jede Freigabe (freigabe). Gemessen am 02.12.2026 in T3 Code und im
# Terminal: PreToolUse kommt sofort, PermissionRequest für eine Rückfrage 60 bis 130 ms danach,
# Notification nach rund 6 s. freigabe lässt FRAGE_WERKZEUGE deshalb aus, und Notification
# schweigt, wenn eine der beiden Ansagen in ANSAGE_FENSTER davor klang
FRAGE_WERKZEUGE = ("AskUserQuestion", "ExitPlanMode")
PLAN = "Claude möchte den Plan freigeben lassen."
ORDNUNGSZAHLEN = ("Erstens", "Zweitens", "Drittens", "Viertens")
WEITERE_FRAGEN = {1: "Dazu kommt eine weitere Frage im Fenster.",
                  2: "Dazu kommen zwei weitere Fragen im Fenster.",
                  3: "Dazu kommen drei weitere Fragen im Fenster."}
EMPFOHLEN = re.compile(r"\s*\((?:Empfohlen|Recommended)\)", re.IGNORECASE)
# Kennzeichen für Einfach- und Mehrfachauswahl am Ende der Frage; „Mehrere sind möglich“ sagt das
AUSWAHL_KENNZEICHEN = re.compile(r"\s*\((?:SC|MC)\)\s*$")
# Zeichen der Frage, bis zu denen sie ganz klingt. Rückfragen klangen vom 08. bis 18.12.2026 im
# Median 29 s und hielten 40 % der Wartezeit in der Schlange (Backlog D, „Kürzere Rückfragen“);
# eine längere Frage nennt nur ihr Thema aus dem Feld header (FRAGE_THEMA)
FRAGE_GANZ_MAX = 120
FRAGE_GANZ = "Claude fragt:"
FRAGE_THEMA = "Claude fragt zu"
FRAGE_MAX = 400  # Zeichen; eine längere Ansage hört niemand zu Ende, sie steht im Fenster
FREIGABE_GRUND_MAX = 150  # Zeichen der Beschreibung, die eine Freigabe-Ansage mitspricht
FREIGABE = "Claude wartet auf deine Freigabe"
# Wofür die Freigabe gilt, je Werkzeug; den Befehl oder Pfad selbst spricht der Hook nie
FREIGABE_ZWECK = {
    "Bash": "für einen Befehl", "PowerShell": "für einen Befehl",
    "Edit": "für eine Änderung an einer Datei", "MultiEdit": "für eine Änderung an einer Datei",
    "Write": "zum Schreiben einer Datei", "NotebookEdit": "für eine Änderung an einem Notebook",
    "WebFetch": "zum Abruf einer Webseite", "WebSearch": "für eine Websuche",
}
FREIGABE_MCP = "für ein Werkzeug eines MCP-Servers"
ANSAGE_FENSTER = 120  # Sekunden, in denen eine Ansage von frage oder freigabe gilt
# Abbruch durch Fehler (abbruch, StopFailure statt Stop): ein fester Satz je Feld error, mit dem,
# was zu tun ist. Gemessen am 02.12.2026 mit Claude Code 2.1.334 gegen einen nachgebauten
# Server: StopFailure kommt im Modus des Agent SDK und mit -p, Stop und Notification nicht;
# 429 ergibt rate_limit, 529 server_error, 400 unknown, error_details fehlte jedes Mal
ABBRUCH_SAETZE = {
    "rate_limit": "Claude ist am Nutzungslimit stehen geblieben. Wann es weitergeht, steht im "
                  "Fenster.",
    "server_error": "Claude ist wegen eines Fehlers der API stehen geblieben. Schreib weiter, "
                    "dann versucht Claude es neu.",
    "max_output_tokens": "Claudes Antwort wurde zu lang und ist abgebrochen. Schreib weiter, "
                         "dann setzt Claude fort.",
}
ABBRUCH_KONTO = ("authentication_failed", "oauth_org_not_allowed", "account_on_hold",
                 "billing_error", "cloud_credential_error")
ABBRUCH_KONTO_SATZ = ("Claude ist stehen geblieben, es gibt ein Problem mit Anmeldung oder Konto. "
                      "Einzelheiten stehen im Fenster.")
ABBRUCH_SONST = "Claude ist mit einem Fehler stehen geblieben. Einzelheiten stehen im Fenster."
# Abo-Limit, wie es in last_assistant_message und im Transkript steht (125 echte Limits am
# StopFailure-Hook, 02. bis 15.12.2026): „You've hit your 5-hour limit · resets 11:40pm
# (Europe/Berlin)“, das Wochenlimit mit Datum: „You've hit your weekly limit · resets Dec 18 at
# 2pm (Europe/Berlin)“. Passt es nicht, gilt der Satz aus ABBRUCH_SAETZE
LIMIT_TEXT = re.compile(r"hit your (5-hour|weekly) limit\s*\W\s*resets "
                        r"(?:([a-z]{3})[a-z]*\.? (\d{1,2}),? at )?"
                        r"(\d{1,2})(?::(\d{2}))?\s*([ap]m)\b", re.IGNORECASE)
LIMIT_NAME = {"5-hour": "Das Fünf-Stunden-Limit", "weekly": "Das Wochenlimit"}
LIMIT_ERREICHT = "ist erreicht. Es geht"
MONATE = {"jan": "Januar", "feb": "Februar", "mar": "März", "apr": "April", "may": "Mai",
          "jun": "Juni", "jul": "Juli", "aug": "August", "sep": "September", "oct": "Oktober",
          "nov": "November", "dec": "Dezember"}
ZAHLWOERTER = ("null", "eins", "zwei", "drei", "vier", "fünf", "sechs", "sieben", "acht", "neun",
               "zehn", "elf", "zwölf", "dreizehn", "vierzehn", "fünfzehn", "sechzehn", "siebzehn",
               "achtzehn", "neunzehn")
ZEHNER = {2: "zwanzig", 3: "dreißig", 4: "vierzig", 5: "fünfzig"}
# StopFailure kommt mehrfach: für interne Hilfsabfragen mit der session_id der Sitzung
# (Issue anthropics/claude-code#91419), und ein Limit trifft alle Sitzungen binnen Minuten. Je
# Schlüssel eine Ansage in diesem Fenster; Limit und Kontofehler gelten für das ganze Konto
ABBRUCH_FENSTER = 600  # Sekunden
# Sekunden, die frage und freigabe warten, bis der Werkzeugaufruf im Transkript steht: Am
# 02.12.2026 stand die Marke davor beim Aufruf von PreToolUse noch nicht auf der Platte
TRANSKRIPT_WARTEN = 3.0
# Eine Freigabe wartet kürzer und reicht die Kennung ihres Aufrufs nach (kennung_nachreichen):
# Claude Code schreibt eine Antwort erst ins Transkript, wenn sie vollständig ist, ihre ersten
# Aufrufe fragen da schon. Am 22. bis 24.12.2026 lief die volle Frist 128-mal ab, der Aufruf kam
# im Median gut 5 s nach dem Start des Hooks. Nicht 0: In 90 von 316 Freigaben war der Befehl nach
# einer Sekunde schon fertig
FREIGABE_WARTEN = 1.0
# Eine Freigabe aus einem Subagenten steht nie in transcript_path, sondern in dessen eigenem
# Transkript unter <sitzung>/subagents/agent-*.jsonl: Am 07.12.2026 waren 156 von 163 gesprochenen
# Freigaben so, und jede wartete die vollen TRANSKRIPT_WARTEN Sekunden. freigabe sucht deshalb
# auch in den jüngsten Transkripten von Subagenten und wartet nicht weiter, sobald der Aufruf dort
# steht (höchstens AUFRUF_NACHWARTEN, wenn es ein früherer gleicher ist); eine Marke des
# Hauptfadens kommt durch Warten dann nicht mehr dazu
SUBAGENTEN_PRUEFEN = 5  # jüngste Transkripte von Subagenten, gesetzt, nicht gemessen
SUBAGENT_FENSTER = 256 * 1024  # Bytes vom Ende; der Aufruf ist dort der jüngste Eintrag
# Zugangsdaten in einer Sprechmarke oder in tool_input: Eine Marke mit Treffer verwirft der Hook
# ganz und spricht den Ersatzsatz; schwärzen klänge nach einem Fehler. Schlüsselwörter zählen nur
# mit einem Wert, der eine Ziffer enthält, damit „Token: abgelaufen“ durchgeht
GEHEIMNIS = re.compile("|".join((
    r"\b(?:sk|pk|rk)-[A-Za-z0-9_-]{16,}",  # OpenAI, Anthropic (sk-ant-…)
    r"\b[spr]k_(?:live|test)_[A-Za-z0-9]{16,}", r"\bAIza[0-9A-Za-z_-]{35}",  # Stripe, Google
    r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}", r"\bgithub_pat_[A-Za-z0-9_]{20,}",
    r"\bglpat-[A-Za-z0-9_-]{16,}", r"\bxox[abprs]-[A-Za-z0-9-]{10,}", r"\bAKIA[0-9A-Z]{16}\b",
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    r"\bBearer\s+[A-Za-z0-9._~+/=-]{16,}",
    r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}",  # JWT
    # Ohne \b davor: DB_PASSWORD=, clientSecret=, Datenbankpasswort:. Das Anführungszeichen steht
    # in JSON zwischen Name und Doppelpunkt
    r"(?i:(?:api[_-]?key|access[_-]?key|token|secret(?:[_-]?key)?|passw(?:or)?d|passwort|kennwort)"
    r"[\"']?\s*[:=]\s*[\"']?(?=[^\s\"']*\d)[^\s\"']{8,})",
    r"\b[0-9a-fA-F]{32,}\b",
)))
# Lange Kette wie Base64: zählt nur mit Groß- und Kleinbuchstaben und Ziffern zugleich
LANGE_KETTE = re.compile(r"[A-Za-z0-9+/_-]{40,}=*")
VERDACHT_MARKE = "Sprechmarke mit Verdacht auf Zugangsdaten verworfen"
# Vor einer Rückfrage oder Freigabe steht die Antwort samt Marke oft schon im Text, der Zug endet
# aber erst danach. Der Notification-Hook spricht sie deshalb vor seinem Satz (offene_marke) und
# hält fest, was er sprach, damit der Stop-Hook es nicht wiederholt. Gelesen wird das Ende des
# Transkripts; eine Antwort samt Werkzeugaufrufen seit der letzten Eingabe passt hinein
ZUG_FENSTER = 2 * 1024 * 1024  # Bytes
GESPROCHEN_HINWEIS = "hinweis"
GESPROCHEN_STOP = "stop"
# Stop im Gesprächsmodus ohne Sprechmarke; sonst bliebe offen, ob Claude noch arbeitet
ERSATZ = "Fertig, die Antwort steht im Text."
# So steht ein /sprechen-Aufruf im Transkript (gelesen am 27.11.2026, Claude Code 2.1.332)
SPRECHEN_COMMAND = "<command-name>/sprechen</command-name>"
COMMAND_ARGS = re.compile(r"<command-args>(.*?)</command-args>", re.DOTALL)
# Uhrzeit in jeder Zeile: wiedergabe.log sammelt Meldungen mehrerer Hintergrundprozesse
LOG_FORMAT = "%(asctime)s claude_sprechen: %(message)s"
LOG_ZEIT = "%Y-%m-%d %H:%M:%S"
# wiedergabe.log wuchs ohne Grenze um rund 1,3 MB je Woche (Backlog E). Ab PROTOKOLL_GRENZE Bytes
# wird sie vor dem Schreiben zu .1, die älteren rücken auf, mehr als PROTOKOLL_ALTE fallen weg
# (protokoll_kuerzen); dieselben Werte wie für sprechdienst.log im Dienst
PROTOKOLL_GRENZE = 2 * 1024 * 1024
PROTOKOLL_ALTE = 3
# "speak" ist die Marke von voicemill, dem englischen Port. Wer mit diesen Hooks an dessen Code
# arbeitet, liest sie dort ueberall, und Claude uebernimmt sie dann oft (29.11.2026: 20 von 52).
# Kein "<!--" im Inhalt: Eine erwähnte Marke ohne Schluss verschluckte sonst den Text bis zum
# Schluss der echten. Welche Marke zählt, entscheidet marke_finden. Vor dem Doppelpunkt darf
# eine Stimme stehen („<!-- sprechen dozent: … -->“), sie gilt nur, wenn SPRECHEN_STIMMEN sie
# dem Projekt erlaubt (projekt_stimme)
MARKE = re.compile(r"<!--\s*(?:sprechen|speak)(?:[ \t]+(?P<stimme>[\w.-]+))?\s*:"
                   r"(?P<inhalt>(?:(?!<!--).)*?)-->", re.DOTALL | re.IGNORECASE)
# Zwischensatz vor längerer Arbeit, „<!-- zwischendurch: … -->“, gebaut wie MARKE. Ein eigenes Wort:
# So hält ihn kein Hook für die Marke am Ende der Antwort, und MARKE trifft ihn nie. Gesprochen
# wird er vom Hook anzeige aus (zwischensatz_anstossen), nicht vom Stop-Hook
ZWISCHENMARKE = re.compile(MARKE.pattern.replace("sprechen|speak", "zwischendurch"), MARKE.flags)
# Älter als das klingt ein Zwischensatz nicht mehr an, etwa hinter der langen Antwort einer
# anderen Sitzung: Er sagt, was Claude gleich tut. Gesetzt, nicht gemessen; wie im Dienst
# (sprechdienst.py), ein Test hält beide gleich
ZWISCHEN_HOECHSTENS = 20  # Sekunden ab dem Start des Hooks
ZWISCHEN_AUS = "SPRECHEN_ZWISCHENDURCH"  # 0: keine Zwischensätze
ZWISCHEN_ABSCHNITT = "### Zwischendurch"  # Überschrift in sprechen.md, letzter Teil der Regeln
# Zaun eines Codeblocks wie in CommonMark (``` oder ~~~), nur beliebig eingerückt, damit auch
# ein Block in einer Liste zählt; bei Backticks ohne Backtick in der Info-Zeile
ZAUN = re.compile(r"[ \t]*(`{3,}|~{3,})(.*)", re.DOTALL)
# So viele Leerzeichen dürfen vor einer Marke am Zeilenanfang stehen; mehr ist in Markdown Code
MARKE_EINZUG = 3
STIMME = "kollege"
TEMPO = "1.0"  # nur bei 1.0 streamt der Dienst (sprechdienst.py, Strom)
LAUTER = "8"
TIMEOUT = 30  # Sekunden; sprechen.sh kehrt nach dem Annehmen des Auftrags zurück
# Fernbetrieb: Der Prompt-Hook hat 10 s; ssh darf ihn nicht aufbrauchen, wenn der Mac schläft
# ServerAlive: Schläft ein Gerät mitten in der Wiedergabe ein, gibt ssh nach etwa 15 s auf. Sonst
# wartete es ohne Ende und hielte die Sperre, und jede spätere Antwort dieses Geräts bliebe stumm
SSH_OPTIONEN = ["-o", "BatchMode=yes", "-o", "ConnectTimeout=4",
                "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=3"]
STOPP_TIMEOUT = 8
TASTE_QUELLE = "tastenkuerzel"  # spricht nie, siehe taste_stopp
# Obergrenze einer Wiedergabe, falls trotzdem etwas hängt: Grundzeit für Warteschlange und
# Modellstart, dazu reichlich Zeit je Zeichen (die Stimme spricht rund 15 Zeichen je Sekunde)
OBERGRENZE_GRUND = 120
OBERGRENZE_JE_ZEICHEN = 0.25
NACHLAUF = 10  # Sekunden, die der Rechenteil nach dem Ende des Players noch bekommt
WARTEN_TAKT = 1.0  # Sekunden zwischen zwei Blicken auf eine Pause (_hier_abwarten)
# Eine Eingabe, die nur aus einem dieser Wörter besteht, beendet die Ausgabe der Sitzung.
# „Stopp“ fehlt mit Absicht: Damit hält man oft Claude selbst an, etwa in T3 Code während
# einer laufenden Antwort, und das Wort soll dann bei Claude ankommen
STOPPWORTE = {"psst", "pst", "still", "ruhe"}
# Format von sprechen.sh --liefern
PLAYER = [
    ["paplay", "--raw", "--rate=24000", "--channels=1", "--format=s16le"],
    ["pw-play", "--raw", "--rate", "24000", "--channels", "1", "--format", "s16", "-"],
    ["aplay", "-q", "-t", "raw", "-f", "S16_LE", "-r", "24000", "-c", "1"],
    # Nur macOS: ffmpeg direkt über AudioToolbox. ffplay verwirft dort den Anfang eines Stroms,
    # der erst nach und nach kommt (gemessen am 27.11.2026: die ersten Wörter fehlten)
    ["ffmpeg", "-v", "error", "-f", "s16le", "-ar", "24000", "-ac", "1", "-i", "-",
     "-f", "audiotoolbox", "-"],
    ["ffplay", "-nodisp", "-nostats", "-autoexit", "-loglevel", "error",
     "-f", "s16le", "-ar", "24000", "-ch_layout", "mono", "-"],
]
NUR_MACOS = "audiotoolbox"
# Player über sounddevice mit dem Python des Kerns, nach den übrigen: Auf einem Mac ohne
# Homebrew, etwa nur mit der App, gibt es weder ffmpeg noch ffplay. Blockierendes Schreiben,
# kein Rückruf. Ohne Semikolon und ohne einfaches Anführungszeichen, weil SPIELER_WAHL ihn in
# einfachen Anführungszeichen an sh gibt und FERN_PLAYER_NAME bis zum nächsten Semikolon liest
SD_PLAYER_PY = (
    "import os, sys\n"
    "import sounddevice as sd\n"
    # Nur mit Kopfhörer (SPERRE_PY): Wechselte die Ausgabe seit der Prüfung, bleibt es still
    "soll = os.environ.get(\"STIMMWERK_GERAET\")\n"
    "if soll and sd.query_devices(kind=\"output\")[\"name\"] != soll:\n"
    "    sys.exit(78)\n"
    "rest = b\"\"\n"
    "with sd.RawOutputStream(samplerate=24000, channels=1, dtype=\"int16\") as strom:\n"
    "    while teil := sys.stdin.buffer.read(4800):\n"
    "        teil = rest + teil\n"
    "        ganz = len(teil) // 2 * 2\n"
    "        rest = teil[ganz:]\n"
    "        strom.write(teil[:ganz])\n")
# Python der App an ihrem Standardort, für ein Gerät, das über ssh abspielt
APP_PYTHON = "/Applications/Stimmwerk.app/Contents/Resources/python/bin/python3"
OHNE_RECHNER_WINDOWS = ("Unter Windows rechnet Stimmwerk erst nach ./einrichten.sh selbst (Vulkan-"
                        "Grafikkarte nötig); ohne sie SPRECHEN_ENTFERNT auf einen Mac mit Apple "
                        "Silicon oder Linux mit NVIDIA-Karte setzen "
                        "(integrationen/claude-code/README.md, „Unter Windows“)")
# Gerätewahl: "hier" ist dieses Gerät, alles andere ein ssh-Ziel
HIER = "hier"
LEERLAUF_MAX = 1800
ERKENNUNG_TIMEOUT = 6
# Ein Gerät, das vor höchstens so vielen Sekunden benutzt wurde, gilt sofort, ohne die übrigen
# abzuwarten (geraet_waehlen). Gesetzt, nicht gemessen: Vom 08. bis 18.12.2026 waren in 1954
# Wahlen nie zwei Geräte binnen 60 s benutzt, die Daten trennen 10 nicht von 120. -1 schaltet
# es ab, dann wartet die Wahl wie früher auf alle
LEERLAUF_SOFORT = 10
ERKENNUNG_TAKT = 0.01  # Sekunden zwischen zwei Blicken auf die laufenden Abfragen
# Sekunden seit der letzten Eingabe, als Shell-Befehl für das Gerät selbst. Über ssh fehlt die
# Session-Bus-Adresse, unter /run/user/<uid>/bus liegt sie bei systemd-Sitzungen
LEERLAUF = (
    "if command -v ioreg >/dev/null 2>&1; then "
    "ioreg -c IOHIDSystem | awk '/HIDIdleTime/ {print int($NF/1000000000); exit}'; "
    'else DBUS_SESSION_BUS_ADDRESS="${DBUS_SESSION_BUS_ADDRESS:-unix:path=/run/user/$(id -u)/bus}" '
    "gdbus call --session --dest org.gnome.Mutter.IdleMonitor "
    "--object-path /org/gnome/Mutter/IdleMonitor/Core "
    "--method org.gnome.Mutter.IdleMonitor.GetIdletime | awk '{print int($2/1000)}'; fi")
# Dasselbe unter Windows, nur für dieses Gerät: Millisekunden seit der letzten Eingabe aus
# GetLastInputInfo. Beide Zähler laufen nach 49 Tagen über, die Maske hält die Differenz richtig
LEERLAUF_WIN_PY = (
    "import ctypes\n"
    "class Info(ctypes.Structure):\n"
    "    _fields_ = [('groesse', ctypes.c_uint), ('zeit', ctypes.c_uint)]\n"
    "info = Info(ctypes.sizeof(Info), 0)\n"
    "ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info))\n"
    "jetzt = ctypes.windll.kernel32.GetTickCount() & 0xFFFFFFFF\n"
    "print(((jetzt - info.zeit) & 0xFFFFFFFF) // 1000)\n")
# Player auf einem anderen Gerät; über ssh fehlt Homebrew im PATH
FERN_BIN = ":/opt/homebrew/bin:/usr/local/bin"
FERN_PATH = f'PATH="$PATH{FERN_BIN}"; '
# Datei-Modus ohne MLX (datei): Frist der Ablage wie DATEI_ALTER im Dienst
DATEI_ALTER = 7 * 24 * 3600  # Sekunden
# Verlauf: jede Sprechmarke als Text, geschrieben vor der Gerätewahl, damit auch steht, was still
# blieb (stumm, kein Gerät in Benutzung, auf einem anderen Gerät gespielt). nochmal --kennung
# vertont neu; der Ton ist deshalb nicht wortgleich. Unter HOME wie player.lock, nicht unter
# XDG_RUNTIME_DIR, das unter Linux mit dem Abmelden verschwindet. Je Eintrag <kennung>.json
# mit Rechten 600, die Kennung ist die Zeit in Nanosekunden und die PID
VERLAUF_ORDNER = Path(".cache") / "stimmwerk" / "verlauf"
VERLAUF_ALTER = 7 * 24 * 3600  # Sekunden; gemessen 877 Einträge in 7 Tagen (05.12.2026)
VERLAUF_MAX = 5000  # Sicherung, falls an einem Tag ungewöhnlich viel gesprochen wird
VERLAUF_KENNUNG = re.compile(r"\d+-\d+\Z")
VERLAUF_ANFANG = 60  # Zeichen des Textanfangs in Menü und Liste
# Ganze Antwort (last_assistant_message) im Feld antwort, für nochmal --ganz. Gemessen an 1 438
# Antworten (05.12.2026): Median 1 579 Byte, höchstens 8 199; die Grenze ist nur ein Schutz
ANTWORT_MAX = 32000  # Zeichen
# /sprechen ganz: Claude fasst die letzte Antwort als ausführliche Hörfassung in die Marke
# (sprechen.md, „Bei ganz“). Wie stumm und laut ändert es den Modus nicht, gehört aber nicht zu
# SCHALTER: Dort schaltete es alle Geräte laut
GANZ = "ganz"
# Ein Zug von /sprechen ganz: Der Prompt-Hook vermerkt ihn je Sitzung, der Stop-Zweig schreibt
# dafür keine ganze Antwort, sonst läse nochmal --ganz nur „Ich lese … vor“
GANZ_ORDNER = "ganz"
# hoerbar(): die ganze Antwort für nochmal --ganz zum Hören aufbereitet
HOERBAR_TABELLE_MAX = 8  # Zeilen ohne Kopf; größere Tabellen nennt sie nur (Setzung)
HOERBAR_WOERTER_MAX = 600  # rund vier Minuten, unter SPERRE_ALTER (Setzung)
HOERBAR_DAUER_AB = 300  # Wörter; ab hier sagt ein Satz vorn die Dauer an
# Gemessen am 18.12.2026 an 342 gestreamten Antworten bei TEMPO 1.0 (Mac mini, Verlauf gegen
# audio_s im Protokoll des Dienstes): im Median 138 Wörter je Minute samt Atem, vom 10. bis
# zum 90. Perzentil 116 bis 155
HOERBAR_WOERTER_JE_MINUTE = 140
HOERBAR_CODEBLOCK = "Ein Codeblock steht im Text."
HOERBAR_TABELLE_GROSS = "Eine Tabelle mit {} Zeilen steht im Text."
HOERBAR_AUSGELASSEN = "Ein Absatz ist ausgelassen."
HOERBAR_REST = "Der Rest steht im Text."
HOERBAR_DAUER = "Die ganze Antwort, etwa {} Minuten."
# Quelle beim Neuvertonen, für Stoppwort und taste-stopp. sprechdienst.py hält denselben Wert und
# schreibt Aufträge damit auch über ssh nicht in den Verlauf
VERLAUF_QUELLE = "verlauf"
# Nachhören (nachhoeren_befehl): Ein Hintergrundprozess spielt nacheinander die letzte Antwort
# jeder Sitzung, die still blieb. Eigene Quelle, damit ein Stopp nur diesen Lauf trifft;
# sprechdienst.py hält denselben Wert
NACHHOEREN_QUELLE = "nachhoeren"
NACHHOEREN_ALTER = 12 * 3600  # Sekunden (Setzung); Älteres steht weiter im Verlauf
NACHHOEREN_SPERRE = "nachhoeren.lock"  # hält der laufende Prozess, es gibt höchstens einen
# Zeitpunkt des letzten Stopps in Nanosekunden: Stopp, „Psst“ und Stumm beenden den ganzen Lauf,
# auch wenn gerade nichts oder die Antwort einer anderen Sitzung klingt
NACHHOEREN_STOPP = "nachhoeren.stopp"
NACHHOEREN_TAKT = 0.2  # Sekunden zwischen zwei Blicken auf NACHHOEREN_STOPP
NACHHOEREN_RESERVE = 600  # Sekunden über die Obergrenze einer Wiedergabe hinaus, für Wartezeiten
NACHHOEREN_LAUF = "--lauf"  # intern: der Hintergrundprozess, dahinter sein Beginn in Nanosekunden
NACHHOEREN_WORTE = ("nachhören", "nachhoeren")  # /sprechen nachhören
NACHHOEREN_EINE = "Eine verpasste Antwort."
NACHHOEREN_MEHRERE = "{} verpasste Antworten."
NACHHOEREN_PROJEKT = "Aus Projekt {}."
# Dasselbe mit --ab, ab einer Stelle im Verlauf: Gehört sein können die Antworten schon
VERLAUF_AB_EINE = "Eine Antwort aus dem Verlauf."
VERLAUF_AB_MEHRERE = "{} Antworten aus dem Verlauf."
# Aufträge, die über ssh von einem anderen Gerät kommen, schreibt sprechdienst.py auf dem Mac, der
# rechnet, in dessen Verlauf. Ist der Aufrufer selbst ein Hook dieses Skripts, steht der Eintrag
# schon hier; die Variable sagt das dem Kind, auch wenn Claude Code in einer ssh-Sitzung läuft.
# Über ssh kommt sie nicht mit, ssh reicht keine Umgebung weiter
VERLAUF_GEMERKT = "SPRECHEN_VERLAUF_GEMERKT"
STILL_STUMM = "stumm"
STILL_KEIN_GERAET = "kein-geraet"
STILL_PAUSE = "pause"  # in einer Pause des Dienstes verfallen; meist vermerkt es sprechdienst.py
PAUSE_RC = 79  # sprechen.sh --liefern: Die Lieferung verfiel in einer Pause
# Felder der Zustandsdatei des Dienstes, solange er pausiert: von Hand und bei belegtem Mikrofon
PAUSE_FELDER = ("pause", "mikrofon_belegt")
IN_DER_PAUSE = "Die Ausgabe ist angehalten, erst weitersprechen lassen (taste-pause)"
STILL_KOPFHOERER = "kopfhoerer"  # nur mit Kopfhörer sprechen, und keiner war da
KOPFHOERER_RC = 78  # der Halter der Sperre spielte deshalb nicht oder nicht zu Ende
STILL_PROJEKT = "projekt"
# Gründe, aus denen eine Antwort als verpasst gilt. Ein stummes Projekt und Solo gehören nicht
# dazu: Diese Stille hat der Nutzer für das Projekt gewählt
STILL_VERPASST = (STILL_KEIN_GERAET, STILL_STUMM, STILL_PAUSE, STILL_KOPFHOERER)
# Projekte auf Zeit stumm (projekt_stumm_schalten): eine Zeile FRIST<TAB>NAME je Projekt in
# STUMM_PROJEKTE neben STUMM, nur auf dem Gerät, das rechnet. Geschrieben unter
# STUMM_PROJEKTE_SPERRE, gelesen ohne Sperre; abgelaufene Zeilen räumt nur das Schreiben weg.
# sprechdienst.py liest dieselbe Datei nach denselben Regeln (_projekt_stumm)
STUMM_PROJEKTE = "stumm-projekte"
STUMM_PROJEKTE_SPERRE = "stumm-projekte.lock"
# Merkmal einer fertigen Antwort: Nur der Stop-Zweig setzt es, mit dem Projekt der Sitzung, und
# nur eine Antwort mit diesem Merkmal darf in einem stummen Projekt schweigen. Rückfragen,
# Freigaben und Abbrüche tragen es nie, ältere Hooks auch nicht: Dann klingt es. Über ssh kommt
# es als env vor dem Befehl mit (entfernter_befehl), ältere Stände dort übergehen es
PROJEKT_VARIABLE = "SPRECHEN_PROJEKT"
# Merkmal eines Zwischensatzes, dessen Ton über --liefern kommt, mit seinem Zeitpunkt: Der Dienst
# bringt ihn dann auf den Pegel der Antworten. Nur abspielen setzt es; als Umgebung statt als
# Option, weil ein älteres sprechen.sh auf einem anderen Gerät an --zwischen abbräche
ZWISCHEN_VARIABLE = "SPRECHEN_ZWISCHENSATZ"
# datei sammelt den ganzen Ton ein: Bricht der Auftrag vorher ab, endet --liefern damit mit 1
GANZ_VARIABLE = "SPRECHEN_GANZER_TON"
STUMM_PROJEKT_RC = 76  # sprechen.sh hat den Auftrag nicht angenommen, das Projekt ist stumm
PROJEKT_STUMM_STANDARD = 3600  # Sekunden, ohne Dauer und ohne SPRECHEN_STUMM_DAUER
PROJEKTE_ZEITRAUM = 24 * 3600  # Sekunden des Verlaufs, aus denen projekte die Liste bildet
PROJEKTE_MAX = 20  # Projekte in der Liste; gemessen am 04.12.2026 bis 17 am Tag
PROJEKT_WORT = "projekt"  # /sprechen stumm projekt [DAUER], /sprechen laut projekt
# Solo (solo_dazu): eine Zeile FRIST<TAB>NAME je Projekt in SOLO_PROJEKTE neben STUMM_PROJEKTE,
# alle mit derselben Frist; der Leser nimmt die späteste. Ohne Datei, unlesbar oder abgelaufen
# ist Solo aus. Eine eigene Datei, weil ein älterer Kern (etwa im Bundle der App) beim Umschreiben
# von STUMM_PROJEKTE jede Zeile verwirft, die er nicht versteht
SOLO_PROJEKTE = "solo-projekte"
SOLO_SPERRE = "solo-projekte.lock"
# Merkmal jeder Ansage aus einer Sitzung mit ihrem Projekt, auch Rückfrage, Freigabe und Abbruch
# (sprechen_lassen). Nur Solo prüft es; über ssh als env davor wie PROJEKT_VARIABLE
HERKUNFT_VARIABLE = "SPRECHEN_HERKUNFT"
SOLO_RC = 77  # sprechen.sh hat den Auftrag nicht angenommen, sein Projekt ist nicht im Solo
STILL_SOLO = "solo"
SOLO_WORT = "solo"  # /sprechen solo [DAUER], /sprechen solo aus
SOLO_AUS = "aus"
SPIELER_WAHL = (
    "if command -v paplay >/dev/null 2>&1; then "
    "exec paplay --raw --rate=24000 --channels=1 --format=s16le; "
    'elif [ "$(uname)" = Darwin ] && command -v ffmpeg >/dev/null 2>&1; then '
    "exec ffmpeg -v error -f s16le -ar 24000 -ac 1 -i - -f audiotoolbox -; "
    "elif command -v ffplay >/dev/null 2>&1; then "
    "exec ffplay -nodisp -nostats -autoexit -loglevel error -f s16le -ar 24000 -ch_layout mono -; "
    f"elif [ -x {shlex.quote(APP_PYTHON)} ]; then "
    f"exec {shlex.quote(APP_PYTHON)} -I -B -c '{SD_PLAYER_PY}'; "
    "else echo 'kein Player (paplay, ffmpeg, ffplay, Stimmwerk.app)' >&2; exit 127; fi")
# Sperre auf dem Gerät, das spielt: Antworten mehrerer Rechner, die dort landen, klängen sonst
# übereinander. Mehrere Rechner rechnen zwar auf demselben Mac, nacheinander; die Puffer von
# ssh fassen aber bis zu zwei MB, rund 40 Sekunden Ton. macOS hat kein flock(1), deshalb
# Python. Gesperrt wird erst, wenn Ton ankommt: Ein Player, der auf einen noch nicht
# gerechneten Auftrag wartet, hielte sonst die Sperre, während der Mac den Auftrag davor nicht
# loswird. Der Halter gibt die Sperre mit dem Ende des Players frei; die Datei nennt seine PID
# und den Beginn für das Stoppwort. Gewartet wird in Runden statt blockierend: Ist ssh
# fort (Stopp beim Warten), wechselt der Elternprozess, und der Wartende endet sofort still.
# Reißt die Verbindung ohne Abbau ab (Gerät schlief ein), wartet der Player ohne Ende auf
# Ton, und sshd merkt es erst nach Stunden; ein Halter älter als SPERRE_ALTER gilt deshalb als
# hängend und wird beendet. Ohne Sperrdatei spielt der Player ohne Sperre.
# Der Sprechdienst nimmt dieselbe Sperre, solange er selbst abspielt (sprechdienst.py, SPERRE),
# und während der Pause bei belegtem Mikrofon auch ohne eigene Wiedergabe; einen Player, der sie
# zu Beginn der Pause hält, beendet er dann.
# Statt einer PID steht dann ein Wort in der Datei: int() scheitert daran, und weder das Warten
# hier noch STOPP_PY beenden den Dienst. Was er spielt, stoppt der Hook über dessen Socket.
# Nach Wort und Zeit folgt die PID des Dienstes, für die Wache des Dämpfens (daempfen.py): Sie
# nimmt ihn vom Dämpfen aus. Sie liest die Sperre mit F_GETLK, ohne sie zu nehmen.
# Mit Sperre ist der Player ein Kind, und der Halter schreibt den Ton neben der Sperrdatei mit
# (LETZTE_PCM, auch abgebrochen): „Nochmal“ spielt ihn auf dem Gerät, das ihn gespielt hat.
# Liest der Halter eine Datei, ist das „Nochmal“, und er schreibt nicht mit: Ein Stopp
# mittendrin kürzte sonst die letzte Antwort. Ein SIGTERM an den Halter (Stoppwort,
# Tastenkürzel, hängender Halter) beendet auch den Player, ebenso das Ende des Elternprozesses
# (Stoppwort der eigenen Sitzung, ssh fort): Sonst spielte der Player noch die Puffer von
# Halter und Pipe aus, länger als einst mit exec
# Liegt STUMM neben der Sperrdatei, endet der Halter mit STUMM_RC, sobald er die Sperre hat,
# und der Player startet nicht (Stummschalter, stumm_schalten). Nennt ihre zweite Zeile eine
# Frist, die vorbei ist, spielt er und räumt die Datei weg, wie stumm_seit: erst unter eigenem
# Namen, damit ein /sprechen stumm, das gerade dazwischenkommt, nicht verloren geht. Eine
# unlesbare Datei oder eine Zeile, die keine Zahl ist, gilt als stumm
# Liegt LAUTSTAERKE neben der Sperrdatei (lautstaerke_befehl), macht der Halter den Ton leiser,
# den er an den Player gibt, mit derselben Kurve wie der Dienst (lautstaerke_faktor dort). Er
# liest sie je Block neu und blendet einen neuen Wert über den Block über; mitgeschrieben wird
# der Ton, wie er ankommt. Der Ton ist s16le wie von --liefern, ein Rest mit ungerader Länge
# wartet auf den nächsten Block
# Liegt NUR_KOPFHOERER neben der Sperrdatei, fragt er vor dem Warten und noch einmal direkt vor dem
# Start kopfhoerer.py in einem eigenen Prozess mit Frist, denn Core Audio kann hängen. Den Text des
# Skripts trägt er bei sich, auf einem Gerät ohne Klon läge es nicht. Der Player ist dann an das
# geprüfte Gerät gebunden: ffmpeg über dessen Platz in der Geräteliste, ohne ffmpeg das Python der
# App; ffplay kann es nicht, dann bleibt es still. Verschwindet das Gerät, wandert der Ton nicht auf
# den Lautsprecher, aber ffmpeg hängt und übergeht SIGTERM (gemessen 29.12.2026 beim Trennen von
# AirPods und beim Ziehen des Kabels). Deshalb beobachtet ein zweiter Prozess das Gerät, und der
# Halter beendet den Player mit SIGKILL. Exit KOPFHOERER_RC, auch mitten in der Antwort
SPERRE_DATEI = "$HOME/.cache/stimmwerk/player.lock"
LETZTE_PCM = "letzte.pcm"
STUMM = "stumm"
LAUTSTAERKE = "lautstaerke"
MIKROFON = "mikrofon"  # Schalter der Pause bei belegtem Mikrofon (mikrofon_befehl)
# Sprechmarke in Apps als Zitatzeile zeigen (marke_befehl, anzeige): auf dem Gerät, auf dem
# Claude Code läuft, nicht dort, wo gespielt wird
MARKE_ZEIGEN = "marke"
# Andere Töne dämpfen, solange hier etwas klingt (daempfen_befehl, werkzeuge/daempfen.py): der
# Schalter und die Stärke in Prozent (Regler der App), wie SCHALTER und DAEMPFUNG dort
DAEMPFEN = "daempfen"
DAEMPFUNG = "daempfung"
DAEMPFUNG_VORGABE = 50  # Prozent, wie STAERKE_VORGABE in daempfen.py
# Vorrat fester Ansagen im Dienst dieses Geräts (vorrat_befehl, werkzeuge/vorrat.py): Schalter wie
# VORRAT_AUS dort, ohne Datei an; die Aufnahmen liegen im Cache des Dienstes (vorrat_ordner)
VORRAT_AUS = "vorrat-aus"
VORRAT_LETZTE = "letzte"  # wie LETZTE in vorrat.py
# Antworten ausreden lassen (ausreden_befehl): Schalter wie AUSREDEN_AUS in sprechdienst.py, ohne
# Datei an
AUSREDEN_AUS = "ausreden-aus"
# Nur mit Kopfhörer sprechen (kopfhoerer_befehl): Schalter wie NUR_KOPFHOERER in sprechdienst.py
NUR_KOPFHOERER = "nur-kopfhoerer"
KOPFHOERER_GERAETE = "kopfhoerer-geraete"  # bestätigte Geräte, wie GERAETE in kopfhoerer.py
KOPFHOERER_FRIST = 5  # Sekunden für eine Abfrage; während ein Gerät kommt oder geht, bis 3,1


def _kopfhoerer_text() -> str:
    """kopfhoerer.py als Text, leer, wenn es fehlt: Der Halter bleibt dann still."""
    try:
        return (REPO / "werkzeuge" / "kopfhoerer.py").read_text(encoding="utf-8")
    except (OSError, ValueError):
        return ""


KOPFHOERER_PY = _kopfhoerer_text()
STUMM_RC = 75  # kein Fehler des Players, abspielen meldet es als stumm
SPERRE_ALTER = 600  # Sekunden; eine gesprochene Antwort dauert selten eine Minute
SPERRE_PY = (
    "import fcntl, os, select, sys, time\n"
    "eltern = os.getppid()\n"
    f"pruefer = {KOPFHOERER_PY!a}\n"
    "def hoerer():\n"
    "    import json, subprocess\n"
    "    try:\n"
    "        r = subprocess.run([sys.executable, '-c', pruefer, os.path.dirname(sys.argv[1])],\n"
    "                           stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,\n"
    f"                           stderr=subprocess.DEVNULL, timeout={KOPFHOERER_FRIST})\n"
    "        g = json.loads(r.stdout)\n"
    "        if r.returncode == 0 and g['hoerer'] is True:\n"
    "            return g['uid'], str(g['index']), g['name']\n"
    "    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):\n"
    "        pass\n"
    f"    sys.exit({KOPFHOERER_RC})\n"
    "nur = sys.platform == 'darwin' and os.path.exists(\n"
    f"    os.path.join(os.path.dirname(sys.argv[1]), {NUR_KOPFHOERER!r}))\n"
    "select.select([0], [], [])\n"
    "if nur:\n"
    "    hoerer()\n"
    "try:\n"
    "    os.makedirs(os.path.dirname(sys.argv[1]), exist_ok=True)\n"
    "    f = open(sys.argv[1], 'a+')\n"
    "except OSError:\n"
    "    f = None\n"
    "while f is not None:\n"
    "    try:\n"
    "        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)\n"
    "        break\n"
    "    except OSError:\n"
    "        pass\n"
    "    if os.getppid() != eltern or eltern == 1:\n"
    "        sys.exit(0)\n"
    "    try:\n"
    "        f.seek(0)\n"
    "        pid, seit = f.read().split()[:2]\n"
    f"        if time.time() - float(seit) > {SPERRE_ALTER}:\n"
    "            os.kill(int(pid), 15)\n"
    "    except (OSError, ValueError):\n"
    "        pass\n"
    "    time.sleep(0.2)\n"
    "if os.getppid() != eltern or eltern == 1:\n"
    "    sys.exit(0)\n"
    f"p = os.path.join(os.path.dirname(sys.argv[1]), {STUMM!r})\n"
    "try:\n"
    "    b = (open(p).read().splitlines()[1:2] or [''])[0].strip()\n"
    "    if not (b and not b.strip('0123456789') and int(b) <= time.time()):\n"
    f"        sys.exit({STUMM_RC})\n"
    "    a = '%s.alt.%d' % (p, os.getpid())\n"
    "    os.rename(p, a)\n"
    "    if (open(a).read().splitlines()[1:2] or [''])[0].strip() == b:\n"
    "        os.unlink(a)\n"
    "    else:\n"
    "        os.replace(a, p)\n"
    f"        sys.exit({STUMM_RC})\n"
    "except (FileNotFoundError, NotADirectoryError):\n"
    "    pass\n"
    "except (OSError, ValueError, IndexError):\n"
    f"    sys.exit({STUMM_RC})\n"
    "if f is None:\n"
    "    if nur:\n"
    f"        sys.exit({KOPFHOERER_RC})\n"
    "    os.execvp(sys.argv[2], sys.argv[2:])\n"
    "f.seek(0); f.truncate(); f.write('%d %d' % (os.getpid(), time.time())); f.flush()\n"
    "import signal, stat, subprocess, threading\n"
    "def ende(*_):\n"
    "    raise SystemExit(143)\n"
    "signal.signal(signal.SIGTERM, ende)\n"
    "def wache():\n"
    "    while os.getppid() == eltern:\n"
    "        time.sleep(0.2)\n"
    "    signal.pthread_kill(threading.main_thread().ident, signal.SIGTERM)\n"
    "threading.Thread(target=wache, daemon=True).start()\n"
    f"ton = os.path.join(os.path.dirname(sys.argv[1]), {LETZTE_PCM!r})\n"
    "neu = '%s.%d' % (ton, os.getpid())\n"
    f"laut = os.path.join(os.path.dirname(sys.argv[1]), {LAUTSTAERKE!r})\n"
    "def faktor():\n"
    "    try:\n"
    "        z = (open(laut, errors='replace').read().splitlines()[:1] or [''])[0].strip()\n"
    "    except OSError:\n"
    "        return 1.0\n"
    "    if not z or z.strip('0123456789'):\n"
    "        return 1.0\n"
    "    return (min(int(z), 100) / 100.0) ** 2\n"
    "import array\n"
    "alt = faktor()\n"
    "def leiser(b):\n"
    "    global alt\n"
    "    n = len(b) // 2 * 2\n"
    "    b, r = b[:n], b[n:]\n"
    "    f1 = faktor()\n"
    "    if f1 == 1.0 and alt == 1.0:\n"
    "        return b, r\n"
    "    a = array.array('h', b)\n"
    "    if sys.byteorder == 'big':\n"
    "        a.byteswap()\n"
    "    if f1 == alt:\n"
    "        a = array.array('h', [int(x * f1) for x in a])\n"
    "    else:\n"
    "        m = len(a) or 1\n"
    "        a = array.array('h', [int(x * (alt + (f1 - alt) * i / m))\n"
    "                              for i, x in enumerate(a)])\n"
    "    alt = f1\n"
    "    if sys.byteorder == 'big':\n"
    "        a.byteswap()\n"
    "    return a.tobytes(), r\n"
    "aus = kind = blick = None\n"
    "weg = False\n"
    "befehl = sys.argv[2:]\n"
    "def gebunden():\n"
    "    global blick, befehl\n"
    "    import shutil\n"
    "    uid, platz, name = hoerer()\n"
    "    if shutil.which('ffmpeg'):\n"
    "        befehl = ['ffmpeg', '-v', 'error', '-f', 's16le', '-ar', '24000', '-ac', '1',\n"
    "                  '-i', '-', '-f', 'audiotoolbox', '-audio_device_index', platz, '-']\n"
    f"    elif os.access({APP_PYTHON!r}, os.X_OK):\n"
    f"        befehl = [{APP_PYTHON!r}, '-I', '-B', '-c', {SD_PLAYER_PY!r}]\n"
    f"    elif befehl[-1] != {SD_PLAYER_PY!r}:\n"
    f"        sys.exit({KOPFHOERER_RC})\n"
    "    os.environ['STIMMWERK_GERAET'] = name\n"
    "    blick = subprocess.Popen([sys.executable, '-c', pruefer, '--wache', uid, platz],\n"
    "                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)\n"
    "    if not noch_da():\n"
    f"        sys.exit({KOPFHOERER_RC})\n"
    "def noch_da():\n"
    f"    da = select.select([blick.stdout], [], [], {KOPFHOERER_FRIST})[0]\n"
    "    return bool(da) and bool(os.read(blick.stdout.fileno(), 4096))\n"
    "def beobachten():\n"
    "    global weg\n"
    "    while noch_da():\n"
    "        pass\n"
    "    weg = True\n"
    "    kind.kill()\n"
    "rest = b''\n"
    "rc = 0\n"
    "try:\n"
    "    if not stat.S_ISREG(os.fstat(0).st_mode):\n"
    "        try:\n"
    "            aus = open(neu, 'wb', opener=lambda p, f: os.open(p, f, 0o600))\n"
    "        except OSError:\n"
    "            pass\n"
    "    if nur:\n"
    "        gebunden()\n"
    "    kind = subprocess.Popen(befehl, stdin=subprocess.PIPE)\n"
    "    if nur:\n"
    "        threading.Thread(target=beobachten, daemon=True).start()\n"
    "    try:\n"
    "        while True:\n"
    "            block = os.read(0, 65536)\n"
    "            if not block:\n"
    "                break\n"
    "            if aus is not None:\n"
    "                aus.write(block)\n"
    "            block, rest = leiser(rest + block)\n"
    "            kind.stdin.write(block)\n"
    "            kind.stdin.flush()\n"
    "        kind.stdin.write(rest)\n"
    "        kind.stdin.close()\n"
    "    except BrokenPipeError:\n"
    "        pass\n"
    "    rc = kind.wait()\n"
    "    if weg:\n"
    f"        rc = {KOPFHOERER_RC}\n"
    "except SystemExit as e:\n"
    "    if kind is not None:\n"
    "        kind.terminate()\n"
    "        try:\n"
    "            kind.wait(2)\n"
    "        except subprocess.TimeoutExpired:\n"
    "            kind.kill()\n"
    "            kind.wait()\n"
    "        try:\n"
    "            kind.stdin.close()\n"
    "        except OSError:\n"
    "            pass\n"
    "    rc = e.code\n"
    "finally:\n"
    "    signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
    "    if blick is not None:\n"
    "        blick.kill()\n"
    "    if aus is not None:\n"
    "        aus.close()\n"
    "        try:\n"
    "            if os.path.getsize(neu):\n"
    "                os.replace(neu, ton)\n"
    "            else:\n"
    "                os.unlink(neu)\n"
    "        except OSError:\n"
    "            pass\n"
    "sys.exit(rc)\n")
# Unter macOS ohne Command Line Tools ist /usr/bin/python3 nur ein Platzhalter: Er scheitert
# und öffnet bei jedem Aufruf den Dialog zur Installation. xcode-select -p fragt, ohne ihn
SPERRE_DA = ('{ [ "$(uname)" != Darwin ] || [ "$(command -v python3)" != /usr/bin/python3 ] '
             "|| xcode-select -p >/dev/null 2>&1; } && python3 -c 'import fcntl' >/dev/null 2>&1")
# Ohne python3 spielt der Player ohne Sperre; den Stummschalter prüft dann die Shell, mit
# denselben Regeln wie SPERRE_PY, nur ohne aufzuräumen: still, solange die Datei liegt und keine
# Frist nennt oder ihre Frist noch nicht vorbei ist
FERN_STUMM = f'"$HOME/.cache/stimmwerk/{STUMM}"'
FERN_NUR_KOPFHOERER = f'"$HOME/.cache/stimmwerk/{NUR_KOPFHOERER}"'
FERN_PLAYER = (
    f'{FERN_PATH}S="{SPERRE_DATEI}"; '
    f"if {SPERRE_DA}; then exec python3 -c {shlex.quote(SPERRE_PY)} \"$S\" "
    f"sh -c {shlex.quote(SPIELER_WAHL)}; fi; "
    f"if [ -e {FERN_STUMM} ]; then b=$(sed -n 2p {FERN_STUMM}); "
    f"case $b in ''|*[!0-9]*) exit {STUMM_RC};; esac; "
    f'[ "$(date +%s)" -lt "$b" ] && exit {STUMM_RC}; fi; '
    # Ohne python3 lässt sich das Gerät nicht prüfen
    f'if [ -e {FERN_NUR_KOPFHOERER} ] && [ "$(uname)" = Darwin ]; then exit {KOPFHOERER_RC}; fi; '
    f"{SPIELER_WAHL}")
# Stoppwort ohne eigene Ausgabe: den Player beenden, der dort gerade die Sperre hält. Ist sie
# frei, klingt dort nichts, und die PID in der Datei gehört einem beendeten Player
STOPP_PY = (
    "import fcntl, os, signal, sys\n"
    "f = open(sys.argv[1])\n"
    "try:\n"
    "    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)\n"
    "except OSError:\n"
    "    try:\n"
    "        os.kill(int(f.read().split()[0]), signal.SIGTERM)\n"
    "    except (OSError, ValueError, IndexError):\n"
    "        pass\n")
FERN_STOPP = (f'{FERN_PATH}S="{SPERRE_DATEI}"; if [ -f "$S" ] && {SPERRE_DA}; then '
              f'python3 -c {shlex.quote(STOPP_PY)} "$S"; fi; true')
# Stummschalter auf einem anderen Gerät aufheben (anlegen: fern_stumm_an): Exit 0, wenn die
# Datei fort ist
FERN_STUMM_AUS = f"rm -f {FERN_STUMM}"
# Halbe Emoji in JSON von Claude Code (json_lesen). Die zweite Suche läuft über den rohen Text und
# spart bei fast jeder Zeile eines Transkripts den Gang durch die Werte
SURROGAT = re.compile(r"[\ud800-\udfff]")
SURROGAT_MOEGLICH = re.compile(r"\\u[dD][89a-fA-F]|[\ud800-\udfff]")
# Einträge in settings.json und der Unterbefehl, den jedes Ereignis aufruft
HOOKS = {"Stop": "stop", "UserPromptSubmit": "prompt", "SessionStart": "start",
         "Notification": "notification", "PreToolUse": "frage", "PermissionRequest": "freigabe",
         "StopFailure": "abbruch", "MessageDisplay": "anzeige"}
# Was in der Einstellungsdatei je Gerät stehen darf (konfig_pfad); SPRECHEN_AUS nicht, es gilt
# für einen Dienst, nicht für das Gerät
KONFIG_NAMEN = ("SPRECHEN_STIMME", "SPRECHEN_STIMMEN", "SPRECHEN_NAMEN", "SPRECHEN_ANSAGE",
                "SPRECHEN_TEMPO", "SPRECHEN_LAUTER", "SPRECHEN_UNTERBRECHEN", ZWISCHEN_AUS,
                "SPRECHEN_ENTFERNT", "SPRECHEN_ENTFERNT_REPO", "SPRECHEN_PLAYER",
                "SPRECHEN_GERAETE", "SPRECHEN_LEERLAUF", "SPRECHDIENST_LEERLAUF",
                "SPRECHEN_AUSGABE", STUMM_DAUER, MIKROFON_IGNORIEREN)
# Gilt für den Sprechdienst, nicht für die Hooks: Er liest die Datei selbst (sprechdienst.py,
# leerlauf_vorgabe), hier steht der Name nur, damit konfig_lesen die Zeile annimmt
LEERLAUF_DIENST = "SPRECHDIENST_LEERLAUF"

log = logging.getLogger("claude_sprechen")


def _zeile_leeren(zeile: str) -> str:
    """Eine Zeile aus Leerzeichen, so lang wie die alte; ihr Zeilenende bleibt, ein seltenes wie
    U+2028 wird zu so vielen \\n, damit Positionen auf den Originaltext passen."""
    inhalt = zeile.splitlines()[0] if zeile.splitlines() else ""
    ende = zeile[len(inhalt):]
    return " " * len(inhalt) + (ende if not ende or ende.endswith("\n") else "\n" * len(ende))


def _ohne_codebloecke(text: str) -> str:
    """Der Text mit Leerzeichen statt der Zeilen in Codeblöcken, Zäune eingeschlossen, gleich lang
    wie das Original. Ein Block endet mit einem Zaun aus demselben Zeichen, mindestens so lang,
    ohne Info-Zeile; ein offener Block reicht bis zum Ende."""
    teile = []
    offen = ""
    for zeile in text.splitlines(keepends=True):
        zaun = ZAUN.match(zeile)
        if offen:
            if (zaun and zaun.group(1)[0] == offen[0] and len(zaun.group(1)) >= len(offen)
                    and not zaun.group(2).strip()):
                offen = ""
            teile.append(_zeile_leeren(zeile))
        elif zaun and not (zaun.group(1)[0] == "`" and "`" in zaun.group(2)):
            offen = zaun.group(1)
            teile.append(_zeile_leeren(zeile))
        else:
            teile.append(zeile)
    return "".join(teile)


def _ohne_surrogate(wert: object) -> object:
    if isinstance(wert, str):
        return SURROGAT.sub("", wert)
    if isinstance(wert, list):
        return [_ohne_surrogate(w) for w in wert]
    if isinstance(wert, dict):
        return {k: _ohne_surrogate(w) for k, w in wert.items()}
    return wert


def json_lesen(text: str) -> object:
    """JSON von Claude Code (Eingabe eines Hooks, Zeile eines Transkripts) ohne einzelne
    Surrogate in den Werten. Ein halbes Emoji (\\ud83d ohne das zweite Zeichen) lässt sich nicht
    als UTF-8 schreiben, und der Hook endete mit einem Traceback statt mit der Antwort. Eingabe
    und Transkript müssen es beide verlieren: Freigaben vergleichen ihre Aufrufe."""
    wert = json.loads(text)
    return _ohne_surrogate(wert) if SURROGAT_MOEGLICH.search(text) else wert


def _marke_treffer(antwort: str, muster: re.Pattern = MARKE) -> re.Match | None:
    """Die letzte Sprechmarke, die zählt, im Text der Antwort; None ohne Marke. Es zählt eine
    Marke außerhalb eines Codeblocks, die eine Zeile beginnt oder nach der nur Leerraum folgt.
    Eine Marke in Backticks, in einem Zitat oder mitten im Text ist ein Beispiel, etwa wenn
    Claude an diesem Skript arbeitet. Gemessen am 02.12.2026 an rund 1 000 Antworten mit Marke:
    Keine echte stand anders. Mit muster ZWISCHENMARKE gilt dasselbe für den Zwischensatz."""
    text = _ohne_codebloecke(antwort or "")
    letzte = None
    for treffer in muster.finditer(text):
        davor = text[text.rfind("\n", 0, treffer.start()) + 1:treffer.start()]
        zeilenanfang = not davor.strip() and len(davor.expandtabs(4)) <= MARKE_EINZUG
        if zeilenanfang or not text[treffer.end():].strip():
            letzte = treffer
    return letzte


def marke_stelle(antwort: str, muster: re.Pattern = MARKE) -> tuple[int, int, str] | None:
    """Anfang, Ende und Inhalt der letzten Sprechmarke, die zählt (_marke_treffer); Inhalt mit
    zusammengezogenem Leerraum, None ohne Marke."""
    letzte = _marke_treffer(antwort, muster)
    if not letzte:
        return None
    return letzte.start(), letzte.end(), " ".join(letzte.group("inhalt").split())


def marke_stimme(antwort: str, muster: re.Pattern = MARKE) -> str:
    """Die Stimme, die die letzte Sprechmarke, die zählt, vor dem Doppelpunkt nennt; leer ohne.
    Ob sie gilt, entscheidet projekt_stimme."""
    letzte = _marke_treffer(antwort, muster)
    return (letzte.group("stimme") or "") if letzte else ""


def marke_finden(antwort: str, muster: re.Pattern = MARKE) -> str | None:
    """Inhalt der letzten Sprechmarke, die zählt (marke_stelle); None ohne Marke, leer bei einer
    leeren."""
    stelle = marke_stelle(antwort, muster)
    return stelle[2] if stelle else None


def marke_als_zitat(antwort: str, muster: re.Pattern = MARKE) -> str | None:
    """Die Antwort mit der letzten Sprechmarke als sichtbarer Zitatzeile („> 🔊 Inhalt“), für
    den MessageDisplay-Hook (anzeige); None, wenn nichts umzuformen ist. Unverändert bleiben eine
    leere Marke, eine in einem Zitat und eine nach einem offenen Kommentar am Zeilenanfang: Der
    HTML-Block, der am Schluss der Marke endete, verschluckte sonst die Zitatzeile. Steht Text
    davor oder danach, trennt ihn eine Leerzeile, damit er nicht ins Zitat rutscht."""
    stelle = marke_stelle(antwort, muster)
    if not stelle or not stelle[2]:
        return None
    anfang, ende, inhalt = stelle
    text = _ohne_codebloecke(antwort)
    if text[anfang:ende] != antwort[anfang:ende]:
        return None  # Der Treffer reicht über einen Codeblock
    zeilenanfang = antwort.rfind("\n", 0, anfang) + 1
    davor = antwort[zeilenanfang:anfang]
    if davor.lstrip().startswith(">"):
        return None
    oeffnungen = list(re.finditer(r"(?m)^ {0,3}<!--", text[:anfang]))
    if oeffnungen and "-->" not in text[oeffnungen[-1].end():anfang]:
        return None
    umbruch = "\r\n" if "\r\n" in antwort else "\n"
    vorher = antwort[:anfang]
    if davor.strip():
        vorher = vorher.rstrip(" \t") + umbruch * 2
    elif len(davor.expandtabs(4)) > MARKE_EINZUG:
        vorher = antwort[:zeilenanfang]  # sonst wäre die Zitatzeile eingerückter Code
    nachher = antwort[ende:]
    if nachher.strip():
        zeilenrest = re.match(r"[ \t]*(\r?\n)?", nachher)
        if not zeilenrest.group(1):
            nachher = umbruch * 2 + nachher.lstrip(" \t")
        elif nachher[zeilenrest.end():].split("\n", 1)[0].strip():
            nachher = umbruch + nachher
    # Der Tonfall (werkzeuge/laute.py, tonfall_teilen) gilt dem Sprechdienst, nicht dem Leser
    inhalt = re.sub(r"\[ernst\](?!\()[:,]?[ \t]*", "", inhalt, flags=re.I) or inhalt
    return f"{vorher}> 🔊 {inhalt}{nachher}"


def gesprochener_text(antwort: str) -> str:
    """Inhalt der letzten Sprechmarke, die zählt (marke_finden); leer ohne Marke."""
    return marke_finden(antwort) or ""


def regeln(von: str = EINSCHALTEN, bis: str = BESTAETIGEN) -> str:
    """Abschnitt aus sprechen.md von der Überschrift bis vor die Bestätigung, ohne beide;
    leer, wenn eine fehlt. Ohne Argumente die Regeln für Ton."""
    text = COMMAND.read_text(encoding="utf-8")
    anfang = text.find(von)
    ende = text.find(bis, anfang)
    if anfang < 0 or ende < 0:
        return ""
    return text[anfang + len(von):ende].strip()


def _erstes_wort(argumente: str) -> str:
    """Erstes Wort der Argumente von /sprechen, klein und ohne Satzzeichen: „/sprechen aus.“
    schaltet auch aus."""
    worte = argumente.split()
    return re.sub(r"\W+", "", worte[0].casefold()) if worte else ""


def _modus_wort(argumente: str) -> str | None:
    """Modus aus den Argumenten von /sprechen: "aus", "datei", sonst "an"; None für stumm, laut,
    ganz und nachhören, die den Modus der Sitzung nicht ändern."""
    erstes = _erstes_wort(argumente)
    if erstes in SCHALTER or erstes == GANZ or erstes in NACHHOEREN_WORTE:
        return None
    return erstes if erstes in ("aus", "datei") else "an"


def modus_aus_eingabe(prompt: str) -> str | None:
    """Modus, den eine Eingabe /sprechen [aus | datei] setzt; None bei jeder anderen Eingabe,
    auch bei /sprechen stumm, laut und ganz."""
    treffer = SPRECHEN_EINGABE.match(prompt or "")
    return _modus_wort(treffer.group(1) or "") if treffer else None


def ganz_aus_eingabe(prompt: str) -> bool:
    """Ob die Eingabe /sprechen ganz (oder $sprechen ganz) ist."""
    treffer = SPRECHEN_EINGABE.match(prompt or "")
    return bool(treffer) and _erstes_wort(treffer.group(1) or "") == GANZ


def nachhoeren_aus_eingabe(prompt: str) -> bool:
    """Ob die Eingabe /sprechen nachhören (oder $sprechen nachhören) ist."""
    treffer = SPRECHEN_EINGABE.match(prompt or "")
    return bool(treffer) and _erstes_wort(treffer.group(1) or "") in NACHHOEREN_WORTE


def schalter_aus_eingabe(prompt: str) -> str | None:
    """"stumm" oder "laut" bei /sprechen stumm und /sprechen laut, sonst None."""
    treffer = SPRECHEN_EINGABE.match(prompt or "")
    wort = _erstes_wort(treffer.group(1) or "") if treffer else ""
    return wort if wort in SCHALTER else None


def _worte(worte: tuple[str, ...]) -> str:
    """Wörter als Alternative für einen regulären Ausdruck, die längsten zuerst."""
    return "|".join(re.escape(w) for w in sorted(worte, key=len, reverse=True))


def _dauer_text(text: str) -> str:
    """Text einer Dauer zum Vergleichen: klein, Leerraum zusammengezogen, ohne Satzzeichen am
    Ende und ohne ein führendes „für“."""
    text = " ".join(text.casefold().split()).rstrip(".!?;")
    return text[len(STUMM_FUER) + 1:] if text.startswith(STUMM_FUER + " ") else text


def dauer_sekunden(text: str) -> int | None:
    """Sekunden einer Dauer wie „30m“, „2 stunden“, „1h30“, „1,5h“ oder „eine halbe stunde“;
    eine Zahl ohne Einheit sind Minuten. None, wenn der Text keine Dauer ist oder außerhalb von
    STUMM_DAUER_GRENZEN liegt."""
    text = _dauer_text(text)
    stunden, minuten = _worte(STUMM_STUNDEN), _worte(STUMM_MINUTEN)
    if text in STUMM_HALBE_STUNDE:
        sekunden = 1800.0
    else:
        text = re.sub(rf"^{re.escape(STUMM_EINE)}(?= )", "1", text)
        gemischt = re.fullmatch(rf"([0-9]+) ?(?:{stunden}) ?([0-9]+) ?(?:{minuten})?", text)
        einfach = re.fullmatch(rf"([0-9]+(?:[.,][0-9]+)?) ?({stunden}|{minuten})?", text)
        if gemischt:
            sekunden = int(gemischt.group(1)) * 3600.0 + int(gemischt.group(2)) * 60
        elif einfach:
            zahl = float(einfach.group(1).replace(",", "."))
            sekunden = zahl * (3600 if einfach.group(2) in STUMM_STUNDEN else 60)
        else:
            return None
    if not STUMM_DAUER_GRENZEN[0] <= sekunden <= STUMM_DAUER_GRENZEN[1]:
        return None
    return round(sekunden)


def stumm_dauer(text: str, jetzt: float) -> tuple[int | None, str]:
    """Frist für /sprechen stumm DAUER (Sekunden seit 1970) aus einer Dauer (dauer_sekunden)
    oder einer Uhrzeit: „bis 17“, „bis 17:30“, „bis 17.30 uhr“, „bis morgen 7“. Eine Uhrzeit,
    die heute schon erreicht ist, gilt morgen; „morgen“ rechnet über das Datum, nicht über 24
    Stunden, damit die Uhrzeit auch am Tag der Zeitumstellung stimmt. Liefert die Frist und
    einen leeren Hinweis; ohne Text (None, ""), unverständlich (None, Text für die Meldung)."""
    roh = " ".join(text.split())
    if not roh:
        return None, ""
    uhrzeit = re.fullmatch(rf"{re.escape(STUMM_BIS)} (?:({re.escape(STUMM_MORGEN)}) )?"
                           rf"([0-9]{{1,2}})(?:[:.]([0-9]{{2}}))? ?(?:{_worte(STUMM_UHR)})?",
                           _dauer_text(roh))
    if uhrzeit:
        stunde, minute = int(uhrzeit.group(2)), int(uhrzeit.group(3) or 0)
        if stunde <= 23 and minute <= 59:
            t = time.localtime(jetzt)

            def um(tage: int) -> int:
                return int(time.mktime((t.tm_year, t.tm_mon, t.tm_mday + tage, stunde, minute,
                                        0, 0, 0, -1)))
            frist = um(1 if uhrzeit.group(1) else 0)
            return (um(1) if frist <= jetzt else frist), ""
    else:
        sekunden = dauer_sekunden(roh)
        if sekunden is not None:
            return int(jetzt) + sekunden, ""
    return None, roh[:STUMM_HINWEIS_MAX]


def stumm_aus_eingabe(prompt: str, jetzt: float | None = None) -> tuple[str | None, int | None,
                                                                         str]:
    """Schalter, Frist und Hinweis für /sprechen stumm [DAUER] und /sprechen laut, sonst
    (None, None, ""). Eine unverständliche Dauer schaltet trotzdem stumm; der Hinweis nennt sie.
    Nach „laut“ zählt kein weiteres Wort."""
    schalter = schalter_aus_eingabe(prompt)
    if schalter != "stumm":
        return schalter, None, ""
    treffer = SPRECHEN_EINGABE.match(prompt)
    teile = (treffer.group(1) or "").split(None, 1) if treffer else []
    frist, unverstanden = stumm_dauer(teile[1] if len(teile) > 1 else "",
                                      time.time() if jetzt is None else jetzt)
    return schalter, frist, unverstanden


def stumm_standard(jetzt: float | None = None) -> int | None:
    """Frist aus STUMM_DAUER in der Einstellungsdatei für ein stumm ohne Dauer; None, wenn die
    Datei keine setzt oder der Wert keine Dauer ist (das steht dann in wiedergabe.log)."""
    wert = konfig_lesen(konfig_pfad())[0].get(STUMM_DAUER, "").strip()
    if not wert:
        return None
    sekunden = dauer_sekunden(wert)
    if sekunden is None:
        protokollieren(f"{STUMM_DAUER}={wert!r} ist keine Dauer, stumm ohne Frist")
        return None
    return int(time.time() if jetzt is None else jetzt) + sekunden


def _modus_pfad(sitzung: str) -> Path:
    return zustand_ordner() / "modus" / _kennung(sitzung)


def _alte_wegraeumen(ordner: Path) -> None:
    """Dateien je Sitzung, die älter als MODUS_HALTEN sind; sonst sammelte sich unter ~/.cache
    eine Datei je Sitzung an."""
    grenze = time.time() - MODUS_HALTEN
    for alt in ordner.iterdir():
        try:
            if alt.stat().st_mtime < grenze:
                alt.unlink()
        except OSError:
            pass  # eine zweite Sitzung räumt gerade dieselbe Datei weg


def modus_schreiben(sitzung: str, wert: str) -> None:
    """Hält den Modus der Sitzung in einer Datei fest; das Kompaktieren behält die
    session_id, der SessionStart-Hook findet ihn danach wieder."""
    ziel = _modus_pfad(sitzung)
    ziel.parent.mkdir(parents=True, exist_ok=True)
    _alte_wegraeumen(ziel.parent)
    neu = ziel.with_name(f"{ziel.name}.{os.getpid()}")
    neu.write_text(wert + "\n", encoding="utf-8")
    os.replace(neu, ziel)


def modus_lesen(sitzung: str) -> str | None:
    """Festgehaltener Modus der Sitzung: "an", "aus", "datei" oder None ohne Datei."""
    if not sitzung:
        return None
    try:
        wert = _modus_pfad(sitzung).read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return None
    return wert if wert in ("an", "aus", "datei") else None


def modus(transcript: str) -> str | None:
    """Gesprächsmodus der Sitzung aus ihrem Transkript: "an", "aus", "datei" oder None ohne
    Hinweis. Es zählt der letzte Eintrag, der Kontext des SessionStart-Hooks (an) oder ein
    Aufruf von /sprechen. Das Transkript-Format ist nicht dokumentiert; ändert es sich, gibt es
    keinen Hinweis mehr, und Ansage und Ersatzsatz bleiben stumm."""
    zustand = None
    with open(transcript, encoding="utf-8", errors="replace") as datei:
        for zeile in datei:
            if START_KENNUNG not in zeile and SPRECHEN_COMMAND not in zeile:
                continue  # spart das Parsen der übrigen Zeilen, Transkripte werden groß
            try:
                eintrag = json.loads(zeile)
            except ValueError:
                continue
            if not isinstance(eintrag, dict):
                continue
            nachricht = eintrag.get("message")
            inhalt = nachricht.get("content") if isinstance(nachricht, dict) else None
            anhang = eintrag.get("attachment")
            # Nur die Eingabe selbst; Werkzeugergebnisse, die den Text zitieren, sind Listen
            if (eintrag.get("type") == "user" and isinstance(inhalt, str)
                    and SPRECHEN_COMMAND in inhalt):
                treffer = COMMAND_ARGS.search(inhalt)
                zustand = _modus_wort(treffer.group(1) if treffer else "") or zustand
            elif (isinstance(anhang, dict) and anhang.get("type") == "hook_additional_context"
                  and START_KENNUNG in str(anhang.get("content"))):
                zustand = "an"
    return zustand


def gespraechsmodus(eingabe: dict) -> str | None:
    """Modus der Sitzung: zuerst die Datei des Prompt-Hooks, sonst das Transkript (etwa eine
    Sitzung, die vor dem Update begann, oder eine Oberfläche, die /sprechen anders an den Hook
    gibt); None, wenn beide nichts sagen."""
    zustand = modus_lesen(str(eingabe.get("session_id") or ""))
    transcript = str(eingabe.get("transcript_path") or "")
    if zustand is None and transcript:
        try:
            zustand = modus(transcript)
        except (OSError, ValueError) as e:  # ValueError: Nullbyte im Pfad
            log.error("Transkript nicht lesbar: %s", e)
    return zustand


def pausiert(eingabe: dict) -> bool:
    """Ob der Stop-Hook eine Pause meldet statt eines Endes: Hintergrundaufgaben laufen oder ein
    Weckruf ist geplant (background_tasks, session_crons). Eine Zwischenmeldung trägt keine
    Sprechmarke, der Ersatzsatz „Fertig“ wäre dann falsch."""
    return any(isinstance(eingabe.get(feld), list) and bool(eingabe.get(feld))
               for feld in ("background_tasks", "session_crons"))


def protokoll_kuerzen(pfad: Path, grenze: int = PROTOKOLL_GRENZE,
                      alte: int = PROTOKOLL_ALTE) -> None:
    """Ist pfad größer als grenze, wird er zu pfad.1, pfad.1 zu pfad.2 und so fort; was über
    alte hinausgeht, fällt weg. Unter einer Sperre auf pfad.lock mit erneuter Prüfung: Zwei
    Hooks zugleich schöben sonst zweimal, und eine Generation ginge verloren; wer die Sperre
    nicht bekommt, überlässt es dem anderen. Ein Hintergrundprozess, der die alte Datei noch
    offen hat, schreibt in pfad.1 weiter; kette.py liest alle. Wie protokoll_kuerzen in
    sprechdienst.py."""
    try:
        if pfad.stat().st_size <= grenze:
            return
        with open(pfad.with_name(pfad.name + ".lock"), "a") as sperrdatei:
            try:
                if WINDOWS:
                    msvcrt.locking(sperrdatei.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    fcntl.flock(sperrdatei, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:  # ein anderer kürzt gerade
                return
            if pfad.stat().st_size <= grenze:
                return
            for n in range(alte, 1, -1):
                aelter = pfad.with_name(f"{pfad.name}.{n - 1}")
                if aelter.exists():
                    os.replace(aelter, pfad.with_name(f"{pfad.name}.{n}"))
            os.replace(pfad, pfad.with_name(f"{pfad.name}.1"))
    # Kürzen ist Pflege: Scheitert es (unter Windows ist die Datei offen), schreibt der Aufruf in
    # die alte weiter, und der nächste versucht es wieder
    except OSError:
        pass


def wiedergabe_log() -> Path:
    """wiedergabe.log im Zustandsordner, vorher gekürzt; legt den Ordner an (OSError, wenn das
    nicht geht)."""
    ordner = zustand_ordner()
    ordner.mkdir(parents=True, exist_ok=True)
    pfad = ordner / "wiedergabe.log"
    protokoll_kuerzen(pfad)
    return pfad


def protokollieren(meldung: str) -> None:
    """Eine Zeile in wiedergabe.log, auch ohne Hintergrundprozess, der dorthin schreibt."""
    try:
        with open(wiedergabe_log(), "a", encoding="utf-8") as datei:
            datei.write(f"{time.strftime(LOG_ZEIT)} claude_sprechen: {meldung}\n")
    except OSError as e:
        log.error("wiedergabe.log nicht beschreibbar: %s", e)


# Messpunkte der Kette vom Ereignis in Claude Code bis zum ersten Ton: Kennung je Hook-Aufruf,
# die abspielen und sprechen.sh weitertragen; im Dienst gleichnamig
KETTE_VARIABLE = "SPRECHEN_KETTE"
KETTE_KENNUNG = re.compile(r"[0-9a-f]{8}")
KETTE_EREIGNISSE = ("stop", "notification", "frage", "freigabe", "abbruch")
# Ereignisse, deren Auftrag ältere Rückfragen und Freigaben derselben Sitzung ablöst (vertonen)
ABLOESEN_EREIGNISSE = ("stop", "frage", "freigabe", "abbruch")
# Eine Rückfrage verstummt, sobald sie beantwortet ist: Der Hook nennt dem Dienst Transkript und
# Kennung des Aufrufs, der Dienst wartet dort auf das Ergebnis (ergebnis_optionen). False schaltet
# das ab, ohne dass der Dienst neu starten muss
ERGEBNIS_BEOBACHTEN = True
AUFRUF_KENNUNG = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,199}")  # tool_use_id, nie wie eine Option
# So lange vor dem Hook freigabe darf der Aufruf entstanden sein, zu dem sie gehört, in Sekunden.
# Gemessen am 23.12.2026 an 351 Freigaben: im Median 0,2 s, 334 davon binnen 10 s
AUFRUF_HOECHSTENS = 10
# Ein späterer gleicher Aufruf ist nicht ihrer: An 204 zugeordneten Freigaben entstand der Aufruf
# mindestens 0,1 s vor dem Hook (24.12.2026). Die Sekunde ist Reserve
AUFRUF_NACH_START = 1
# Ein Ergebnis mit Fehler, das höchstens so viele Sekunden vor dem Start des Hooks entstand, ist das
# eigene: Claude Code lehnt manche Befehle selbst ab und ruft den Hook trotzdem auf. Gemessen vom
# 25. bis 31.12.2026 an 59 von 235 Freigaben, die Ablehnung stand 0,05 bis 0,07 s davor. Ein neuer
# Aufruf nach einem Fehler braucht länger, das Modell muss erst antworten. Wie im Dienst, ein Test
# hält beide gleich
ABLEHNUNG_VORLAUF = 0.3
# Sekunden, die eine Freigabe noch auf ihren Aufruf wartet, wenn ein gleicher schon dasteht
AUFRUF_NACHWARTEN = 0.5
# So lange sucht der Hook nach der Übergabe weiter (kennung_nachreichen), in Sekunden. Der letzte
# Teil der Antwort kam höchstens 24,5 s nach dem Start des Hooks (60 Freigaben, 24.12.2026)
AUFRUF_SPAETER = 30.0


class Stoppuhr:
    """Zeitpunkte in ms ab dem Start dieses Prozesses (_GESTARTET) und eine Zeile „Kette:“ in
    wiedergabe.log, nie auf stderr. Weder Text noch Werte aus tool_input kommen hinein."""

    def __init__(self, kette: str = ""):
        self.kette = kette if KETTE_KENNUNG.fullmatch(kette) else os.urandom(4).hex()
        self.t0_ms, self.mono_ms = _GESTARTET
        self.marken: dict = {}
        self.geschrieben = False

    def marke(self, name: str) -> None:
        self.marken[name] = time.monotonic_ns() // 1_000_000 - self.mono_ms

    def umgebung(self) -> dict:
        """Umgebung für sprechen.sh: die eigene samt Kennung und Uhrzeit des Aufrufs."""
        return {**os.environ, KETTE_VARIABLE: f"{self.kette} {time.time_ns() // 1_000_000}"}

    def zeile(self, teil: str, **felder) -> None:
        werte = {"kette": self.kette, "teil": teil, "t0_ms": self.t0_ms, "mono_ms": self.mono_ms}
        werte.update((f"{name}_ms", wert) for name, wert in self.marken.items())
        werte.update((name, wert) for name, wert in felder.items() if wert not in (None, ""))
        protokollieren("Kette: " + json.dumps(werte, ensure_ascii=False))


# Die Stoppuhr dieses Prozesses: gesetzt in main für die Hooks der Kette und in abspielen mit der
# Kennung des Hooks; sonst None, dann misst niemand (nochmal, Verlauf, Befehle)
_UHR: Stoppuhr | None = None


def projekt_ordner(eingabe: dict) -> str:
    """Ordnername des Projekts: der letzte Teil von CLAUDE_PROJECT_DIR, das Claude Code den
    Hooks setzt; das cwd der Eingabe kann nach einem cd ein Unterordner sein."""
    ordner = os.environ.get("CLAUDE_PROJECT_DIR") or str(eingabe.get("cwd") or "")
    return Path(ordner).name if ordner else ""


def namen_paare(wert: str) -> tuple[dict[str, str], list[str]]:
    """SPRECHEN_NAMEN als Ordnername (klein geschrieben) zum Namen des Projekts, dazu die Teile,
    die kein Paar Ordner=Name sind. Ein Name nur aus Trennzeichen zählt dazu, denn von ihm bliebe
    in der Ansage nichts übrig."""
    paare: dict[str, str] = {}
    falsch = []
    for teil in wert.split():
        ordner, _, name = teil.partition("=")
        if ordner and projekt_schluessel(name):
            paare[ordner.casefold()] = name
        else:
            falsch.append(teil)
    return paare, falsch


def projekt(eingabe: dict) -> str:
    """Name des Projekts: der aus SPRECHEN_NAMEN, sonst der Ordnername. Ansage, Verlauf, stumm und
    Solo nehmen denselben, weil andere Geräte das Projekt aus der Ansage lesen."""
    ordner = projekt_ordner(eingabe)
    paare, _ = namen_paare(os.environ.get("SPRECHEN_NAMEN", ""))
    return paare.get(ordner.casefold(), ordner)


def projekt_anzeige(name: str) -> str:
    """Projektname, wie ihn Ansage und Menü zeigen: Trennzeichen als Leerzeichen, der erste
    Buchstabe groß („dta-agent“ wird „Dta agent“). sprechdienst.py rechnet ebenso
    (_projekt_anzeige)."""
    name = " ".join(re.sub(r"[-_.]+", " ", name).split())
    return f"{name[:1].upper()}{name[1:]}"


def ansage(eingabe: dict) -> str:
    """„Aus <Projekt>.“ für den Sprechdienst, der sie nur beim Wechsel der Sitzung spricht."""
    name = projekt_anzeige(projekt(eingabe))
    return f"Aus {name}." if name else ""


def stimmen_paare(wert: str) -> tuple[dict[str, tuple[str, ...]], list[str]]:
    """SPRECHEN_STIMMEN als Projekt (klein geschrieben) zu seinen Stimmen, dazu die Teile, die
    kein Paar Projekt=Stimme sind. Mehrere Stimmen stehen durch Komma getrennt
    (Projekt=Stimme,Stimme); die erste spricht, die übrigen darf eine Sprechmarke wählen."""
    paare: dict[str, tuple[str, ...]] = {}
    falsch = []
    for teil in wert.split():
        name, gleich, rest = teil.partition("=")
        stimmen = tuple(s for s in rest.split(",") if s)
        if name and gleich and stimmen:
            paare[name.casefold()] = stimmen
        else:
            falsch.append(teil)
    return paare, falsch


def eigene_stimmen_ordner() -> Path:
    """Ordner der privaten Stimmen wie EIGENE_STIMMEN in werkzeuge/qwen.py: $STIMMWERK_STIMMEN,
    sonst stimmwerk/stimmen unter $XDG_CONFIG_HOME (Vorgabe ~/.config). Das Hook-Skript
    importiert qwen.py nicht und liest die Umgebung erst beim Aufruf."""
    return Path(os.environ.get("STIMMWERK_STIMMEN")
                or Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
                / "stimmwerk" / "stimmen")


def vorhandene_stimmen() -> set[str]:
    """Namen der Stimmen in stimmen/ dieses Klons und im privaten Ordner (eigene_stimmen_ordner),
    die der Sprechdienst ebenso kennt (qwen.stimmen). Leer, wenn stimmen/ fehlt oder leer ist:
    Dann prüft niemand die Stimme. Im Fernbetrieb ebenso leer: Dann rechnet der Mac aus
    SPRECHEN_ENTFERNT mit seinen eigenen Ordnern, und eine Stimme, die nur dort liegt, fiele hier
    sonst auf SPRECHEN_STIMME zurück."""
    if os.environ.get("SPRECHEN_ENTFERNT"):
        return set()
    namen: list[set[str]] = []
    for ordner in (sprechen_sh().parent / "stimmen", eigene_stimmen_ordner()):
        try:
            namen.append({p.stem for p in ordner.glob("*.wav")})
        except OSError:
            namen.append(set())
    return namen[0] | namen[1] if namen[0] else set()


def projekt_stimme(eingabe: dict, wunsch: str = "") -> str:
    """Stimme für das Projekt der Sitzung aus SPRECHEN_STIMMEN, sonst SPRECHEN_STIMME. wunsch
    ist die Stimme aus der Sprechmarke (marke_stimme); sie gilt nur, wenn SPRECHEN_STIMMEN sie
    dem Projekt zuordnet, sonst spricht dessen erste. So zieht keine Marke in einem anderen
    Projekt eine private Stimme. Eine Stimme, die es weder in stimmen/ noch im privaten Ordner
    gibt, wiese der Dienst ab, und die Antwort bliebe stumm; dann gilt auch SPRECHEN_STIMME."""
    standard = os.environ.get("SPRECHEN_STIMME", STIMME)
    paare, _ = stimmen_paare(os.environ.get("SPRECHEN_STIMMEN", ""))
    erlaubt = paare.get(projekt_ordner(eingabe).casefold(), ())
    if wunsch and wunsch in erlaubt:
        stimme = wunsch
    else:
        if wunsch:
            log.info("Stimme %s aus der Marke gehört nicht zum Projekt", wunsch)
        stimme = erlaubt[0] if erlaubt else standard
    vorhanden = vorhandene_stimmen()
    if stimme != standard and vorhanden and stimme not in vorhanden:
        log.error("SPRECHEN_STIMMEN: Stimme %s gibt es nicht, es spricht %s", stimme, standard)
        return standard
    return stimme


def sprechen_sh() -> Path:
    # STIMMWERK_DIR nur für Tests und abweichende Aufstellungen; sonst dieses Repo
    return Path(os.environ.get("STIMMWERK_DIR", REPO)) / "sprechen.sh"


def im_bundle(ordner: Path) -> bool:
    """Liegt der Kern im Bundle der App (app/bauen.sh)? Erkannt wie in sprechen.sh an VERSION
    und am Pfad, damit ein Ordner python/ neben einem Klon nie zählt."""
    return (ordner / "VERSION").is_file() and ".app/Contents/Resources/" in f"{ordner}/"


def kern_python() -> Path | None:
    """Python, mit dem sprechen.sh den Dienst startet: .venv im Klon, im Bundle das Python
    neben dem Kern. None, wenn auf diesem Gerät kein Dienst laufen kann (keine .venv, etwa
    Linux ohne NVIDIA-Karte im Fernbetrieb)."""
    ordner = sprechen_sh().parent
    venv = ordner / ".venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")
    if venv.exists():
        return venv
    gebuendelt = ordner.parent / "python" / "bin" / "python3"
    if im_bundle(ordner) and gebuendelt.exists():
        return gebuendelt
    return None


def bundle_abschirmen() -> None:
    """Im Bundle: Die Umgebung des Nutzers bleibt draußen, und kein Python dieses Skripts, auch
    keins seiner Kinder mit sys.executable, schreibt Bytecode in das signierte Bundle."""
    if not im_bundle(REPO):
        return
    for name in ("PYTHONPATH", "PYTHONHOME"):
        os.environ.pop(name, None)
    os.environ["PYTHONNOUSERSITE"] = "1"
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    sys.dont_write_bytecode = True


def kern_befehl(args: list[str]) -> list[str]:
    """sprechen.sh mit args auf diesem Gerät. Unter Windows direkt sprechdienst.py mit dem
    Python der .venv: /bin/bash gibt es dort für CreateProcess nicht, und ein Umweg über
    bash.exe kostete ein Konsolenfenster mehr. Dort setzt der Aufruf auch, was sonst sprechen.sh
    setzt: UTF-8 (der Hook läuft unter cp1252, Umlaute kämen sonst falsch an) und leise
    Meldungen von Hugging Face. Die Umgebung erben alle Kinder dieses Prozesses."""
    if not WINDOWS:
        return ["/bin/bash", str(sprechen_sh()), *args]
    os.environ["PYTHONUTF8"] = "1"
    os.environ["HF_HUB_VERBOSITY"] = "error"
    python = kern_python()
    return [str(python) if python else "python",
            str(sprechen_sh().parent / "werkzeuge" / "sprechdienst.py"), *args]


def _fehler_melden(meldung: str) -> None:
    log.error("%s", meldung)


def aufrufen(args: list[str], text: str | None = None,
             melden: Callable[[str], None] = _fehler_melden) -> int:
    skript = sprechen_sh()
    if WINDOWS and kern_python() is None:
        melden(OHNE_RECHNER_WINDOWS)
        return 1
    if not skript.is_file():
        melden(f"sprechen.sh fehlt: {skript}")
        return 1
    # Mit Stoppuhr die eigene Umgebung samt Kennung der Kette, sonst geerbt wie bisher
    umgebung = _UHR.umgebung() if _UHR is not None else None
    try:
        lauf = subprocess.run(kern_befehl(args), input=text or "", text=True, encoding="utf-8",
                              capture_output=True, timeout=TIMEOUT, env=umgebung,
                              **_ohne_fenster())
    except subprocess.TimeoutExpired:
        # Ohne die Ausnahme selbst: Darin steht die ganze Befehlszeile samt Ansage
        melden(f"sprechen.sh nach {TIMEOUT} s nicht fertig")
        return 1
    except OSError as e:
        melden(f"sprechen.sh scheiterte: {e}")
        return 1
    if lauf.returncode not in (0, STUMM_PROJEKT_RC, SOLO_RC):
        melden(f"sprechen.sh: {lauf.stderr.strip() or f'Exit {lauf.returncode}'}")
    return lauf.returncode


# --- Fernbetrieb -------------------------------------------------------------------------

def entfernter_befehl(ziel: str, args: list[str]) -> list[str]:
    """ssh-Aufruf von sprechen.sh auf dem Mac. ssh fügt die Argumente zu einer Zeile für die
    Shell dort zusammen, deshalb ist jedes einzeln gequotet; ~ wird zu "$HOME", damit es
    dort aufgelöst wird und nicht hier. Trägt dieser Prozess das Merkmal PROJEKT_VARIABLE
    (Stop-Zweig), HERKUNFT_VARIABLE (sprechen_lassen), ZWISCHEN_VARIABLE (abspielen) oder
    GANZ_VARIABLE (datei), steht es als env davor: ssh reicht keine Umgebung weiter."""
    vorn = [shlex.quote(f"{name}={os.environ[name]}")
            for name in (PROJEKT_VARIABLE, HERKUNFT_VARIABLE, ZWISCHEN_VARIABLE, GANZ_VARIABLE)
            if os.environ.get(name)]
    if vorn:
        vorn.insert(0, "env")
    return ["ssh", *SSH_OPTIONEN, ziel,
            " ".join([*vorn, _fern_pfad("sprechen.sh"), *map(shlex.quote, args)])]


def _fern_pfad(name: str) -> str:
    """Pfad einer Datei im Repo auf dem Mac, gequotet für die Shell dort."""
    repo = os.environ.get("SPRECHEN_ENTFERNT_REPO") or _repo_unter_home()
    if repo.startswith("~/"):
        return '"$HOME"/' + shlex.quote(repo[2:].rstrip("/") + "/" + name)
    return shlex.quote(repo.rstrip("/") + "/" + name)


def _repo_unter_home() -> str:
    # as_posix: Unter Windows trennt der Pfad mit \, der Rechner dort ist ein Mac oder Linux
    try:
        return "~/" + REPO.relative_to(Path.home()).as_posix()
    except ValueError:
        return REPO.as_posix()


def player_befehl() -> list[str] | None:
    eigener = os.environ.get("SPRECHEN_PLAYER")
    if eigener:
        return shlex.split(eigener)
    gefunden = next((p for p in PLAYER if shutil.which(p[0])
                     and (NUR_MACOS not in p or sys.platform == "darwin")), None)
    if gefunden is None and sys.platform == "darwin" and (py := kern_python()) is not None:
        # Mac ohne ffmpeg, etwa nur mit der App: sounddevice aus dem Python des Kerns
        # -I: Mit -c stünde sonst das Arbeitsverzeichnis vorn in sys.path, und eine Datei
        # sounddevice.py im Projekt von Claude Code würde statt der echten importiert
        return [str(py), "-I", "-B", "-c", SD_PLAYER_PY]
    return gefunden


def rechen_befehl(args: list[str]) -> list[str]:
    """sprechen.sh mit --liefern: auf dem Mac aus SPRECHEN_ENTFERNT, sonst auf diesem Gerät."""
    ziel = os.environ.get("SPRECHEN_ENTFERNT", "")
    return entfernter_befehl(ziel, args) if ziel else kern_befehl(args)


# --- Gerätewahl --------------------------------------------------------------------------

def geraete() -> list[str]:
    return os.environ.get("SPRECHEN_GERAETE", "").split()


def _leerlauf_befehl(geraet: str) -> list[str]:
    if geraet != HIER:
        return ["ssh", *SSH_OPTIONEN, geraet, LEERLAUF]
    return [sys.executable, "-c", LEERLAUF_WIN_PY] if WINDOWS else ["/bin/sh", "-c", LEERLAUF]


# Die letzte Wahl dieses Prozesses (geraet_waehlen): art ("sofort", "alle", "frist"), gewähltes
# Gerät, seine Leerlaufzeit, Beginn und Frist auf der monotonen Uhr. _NACHZUEGLER hält nach einer
# sofortigen Wahl die Abfragen, auf die nicht gewartet wurde; nachzuegler_einsammeln räumt sie
_WAHL: dict = {}
_NACHZUEGLER: dict[str, subprocess.Popen] = {}


def _leerlauf_lesen(lauf: subprocess.Popen) -> int | None:
    """Sekunden aus einer beendeten Abfrage, None ohne Zahl (kein ioreg, kein GNOME, ssh
    scheiterte). Mit Frist gelesen: Ein ControlMaster, den ssh beim ersten Aufruf startet, oder
    ein verwaister Enkel kann die Pipe offen halten, auch wenn die Abfrage selbst endete."""
    try:
        aus, _ = lauf.communicate(timeout=0.2)
    except subprocess.TimeoutExpired:
        _abfrage_beenden(lauf)
        return None
    try:
        return int(aus.split()[0])
    except (ValueError, IndexError):
        return None


def _abfrage_beenden(lauf: subprocess.Popen) -> None:
    """Abfrage beenden, ohne zu lesen: Nach kill könnte ein Enkel die Pipe weiter halten."""
    try:
        lauf.kill()
    except OSError:
        pass  # schon beendet
    lauf.wait()
    if lauf.stdout is not None:
        lauf.stdout.close()


def leerlauf_gueltig(wert: str) -> bool:
    """Ob SPRECHEN_LEERLAUF eine Zahl von Sekunden ab 0 ist. nan nicht: Jeder Vergleich damit ist
    falsch, und keine Antwort klänge mehr."""
    try:
        return 0 <= float(wert) < float("inf")
    except ValueError:
        return False


def leerlauf_grenze() -> float:
    """SPRECHEN_LEERLAUF in Sekunden, ohne die Variable LEERLAUF_MAX; ein ungültiger Wert wird
    gemeldet, und es gilt die Vorgabe."""
    wert = os.environ.get("SPRECHEN_LEERLAUF")
    if wert is None:
        return LEERLAUF_MAX
    if not leerlauf_gueltig(wert):
        log.error("SPRECHEN_LEERLAUF=%r ist keine Zahl von Sekunden, es gilt %d", wert,
                  LEERLAUF_MAX)
        return LEERLAUF_MAX
    return float(wert)


def geraet_waehlen(kandidaten: list[str]) -> str | None:
    """Das Gerät mit der kürzesten Zeit seit der letzten Eingabe; None, wenn keines antwortet
    oder alle länger als SPRECHEN_LEERLAUF unbenutzt sind. Die Geräte antworten parallel. Meldet
    eines höchstens LEERLAUF_SOFORT (und höchstens SPRECHEN_LEERLAUF), gilt es sofort, und die
    übrigen Abfragen laufen als Nachzügler weiter. Sonst wartet die Wahl auf alle, ein
    schlafendes Gerät kostet höchstens ERKENNUNG_TIMEOUT. Die Art der Wahl steht in _WAHL."""
    _WAHL.clear()
    _NACHZUEGLER.clear()
    grenze = leerlauf_grenze()
    sofort_bis = min(LEERLAUF_SOFORT, grenze)
    beginn = time.monotonic()
    frist = beginn + ERKENNUNG_TIMEOUT
    offen: dict[str, subprocess.Popen] = {}
    for geraet in kandidaten:
        try:
            offen[geraet] = _popen(_leerlauf_befehl(geraet), stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        except OSError as e:
            log.error("Leerlauf von %s nicht abfragbar: %s", geraet, e)
    werte: dict[str, int] = {}
    dauer: dict[str, int] = {}  # ms bis zur Antwort, auch ohne Zahl
    art = "alle"
    while offen:
        for geraet, lauf in list(offen.items()):
            if lauf.poll() is None:
                continue
            del offen[geraet]
            dauer[geraet] = round((time.monotonic() - beginn) * 1000)
            sekunden = _leerlauf_lesen(lauf)
            if sekunden is not None:
                werte[geraet] = sekunden
        if offen and any(s <= sofort_bis for s in werte.values()):
            art = "sofort"
            break
        if offen and time.monotonic() >= frist:
            art = "frist"
            for lauf in offen.values():
                _abfrage_beenden(lauf)
            break
        if offen:
            time.sleep(ERKENNUNG_TAKT)
    teile = [f"{g} {werte[g]} s ({dauer[g]} ms)" if g in werte else f"{g} keine Antwort "
             f"({dauer[g]} ms)" for g in dauer]
    if art == "frist":
        teile += [f"{g} bis zur Frist ohne Antwort" for g in offen]
    elif art == "sofort":
        teile += ["sofort", *(f"{g} nicht abgewartet" for g in offen)]
        _NACHZUEGLER.update(offen)
    _WAHL.update(art=art, beginn=beginn, frist=frist, geraet=None, wert=None)
    if not werte:
        log.info("Gerätewahl: kein Gerät antwortet%s", f" ({', '.join(teile)})" if teile else "")
        return None
    geraet, sekunden = min(werte.items(), key=lambda w: w[1])
    log.info("Gerätewahl: %s", ", ".join(teile))
    gewaehlt = geraet if sekunden <= grenze else None
    _WAHL.update(geraet=gewaehlt, wert=sekunden)
    return gewaehlt


def nachzuegler_einsammeln() -> None:
    """Nach einer sofortigen Wahl die nicht abgewarteten Abfragen bis zur Frist der Wahl
    einsammeln und protokollieren; meldet ein Nachzügler eine kürzere Zeit als das gewählte
    Gerät, hätte die alte Regel (alle abwarten) ihn gewählt: Zeile „verfehlt“."""
    frist = _WAHL.get("frist", 0.0)
    beginn = _WAHL.get("beginn", 0.0)
    gewaehlt, wert = _WAHL.get("geraet"), _WAHL.get("wert")
    while _NACHZUEGLER:
        for geraet, lauf in list(_NACHZUEGLER.items()):
            if lauf.poll() is None:
                continue
            del _NACHZUEGLER[geraet]
            ms = round((time.monotonic() - beginn) * 1000)
            sekunden = _leerlauf_lesen(lauf)
            if sekunden is None:
                log.info("Gerätewahl nachgereicht: %s keine Antwort (%d ms)", geraet, ms)
                continue
            log.info("Gerätewahl nachgereicht: %s %d s (%d ms)", geraet, sekunden, ms)
            if wert is not None and sekunden < wert:
                log.warning("Gerätewahl sofort verfehlt: %s %d s, gewählt %s %d s", geraet,
                            sekunden, gewaehlt, wert)
        if _NACHZUEGLER and time.monotonic() >= frist:
            for geraet, lauf in _NACHZUEGLER.items():
                _abfrage_beenden(lauf)
                log.info("Gerätewahl nachgereicht: %s bis zur Frist ohne Antwort", geraet)
            _NACHZUEGLER.clear()
        elif _NACHZUEGLER:
            time.sleep(ERKENNUNG_TAKT)


def zustand_ordner() -> Path:
    basis = os.environ.get("XDG_RUNTIME_DIR") or str(Path.home() / ".cache")
    return Path(basis) / "stimmwerk"


def player_sperre() -> Path:
    """SPERRE_DATEI auf diesem Gerät. Nicht unter XDG_RUNTIME_DIR: FERN_PLAYER kommt über
    ssh, und dort fehlt die Variable oft."""
    return Path.home() / ".cache" / "stimmwerk" / "player.lock"


_ROHRE = itertools.count()


def _rohr(zum_kind: bool):
    """Nur Windows: Named Pipe, deren Ende beim Kind mit FILE_FLAG_OVERLAPPED offen ist. Liefert
    das eigene Ende als Datei und das des Kindes als Dateideskriptor. FIRST_PIPE_INSTANCE und
    eine einzige Instanz: Kein anderer Prozess kann sich dazwischen verbinden."""
    import _winapi
    name = rf"\\.\pipe\stimmwerk-{os.getpid()}-{next(_ROHRE)}"
    # PIPE_ACCESS_OUTBOUND und FILE_FLAG_FIRST_PIPE_INSTANCE fehlen in _winapi
    richtung = 0x2 if zum_kind else _winapi.PIPE_ACCESS_INBOUND
    eigen = _winapi.CreateNamedPipe(name, richtung | 0x00080000, 0, 1, 65536, 65536, 0,
                                    _winapi.NULL)
    try:
        kind = _winapi.CreateFile(name, _winapi.GENERIC_READ if zum_kind else _winapi.GENERIC_WRITE,
                                  0, _winapi.NULL, _winapi.OPEN_EXISTING,
                                  _winapi.FILE_FLAG_OVERLAPPED, _winapi.NULL)
    except OSError:
        _winapi.CloseHandle(eigen)
        raise
    datei = os.fdopen(msvcrt.open_osfhandle(eigen, os.O_WRONLY if zum_kind else os.O_RDONLY),
                      "wb" if zum_kind else "rb")
    return datei, msvcrt.open_osfhandle(kind, os.O_RDONLY if zum_kind else os.O_WRONLY)


def _popen(befehl: list[str], **optionen) -> subprocess.Popen:
    """subprocess.Popen, nur Bytes. Unter Windows bekommt ssh statt anonymer Pipes Named Pipes:
    Das ssh von Windows (OpenSSH 9.5) liest aus einer anonymen Pipe nichts und endet an ihr
    nicht, auch nicht in Git Bash. An einer Pipe mit FILE_FLAG_OVERLAPPED, wie sshd sie anlegt,
    endet es nach einer Zehntelsekunde (gemessen am 30.11.2026); NUL geht auch so."""
    if not (WINDOWS and befehl and Path(befehl[0]).stem.lower() == "ssh"):
        return subprocess.Popen(befehl, **optionen)
    eigene: dict = {}
    fremde: list[int] = []
    try:
        for name in ("stdin", "stdout", "stderr"):
            if optionen.get(name) == subprocess.PIPE:
                eigene[name], optionen[name] = _rohr(name == "stdin")
                fremde.append(optionen[name])
        prozess = subprocess.Popen(befehl, **optionen)
    except BaseException:
        for datei in eigene.values():
            datei.close()
        raise
    finally:
        for fd in fremde:
            os.close(fd)
    for name, datei in eigene.items():
        setattr(prozess, name, datei)
    return prozess


def _ausfuehren(befehl: list[str], eingabe: bytes | None,
                frist: float) -> subprocess.CompletedProcess:
    """Wie subprocess.run mit capture_output, über _popen; TimeoutExpired nach der Frist."""
    prozess = _popen(befehl, stdin=subprocess.DEVNULL if eingabe is None else subprocess.PIPE,
                     stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    with prozess:
        try:
            aus, fehler = prozess.communicate(eingabe, timeout=frist)
        except subprocess.TimeoutExpired:
            prozess.kill()
            prozess.communicate()
            raise
    return subprocess.CompletedProcess(befehl, prozess.returncode, aus, fehler)


def _spielt_pfad() -> Path:
    """Nur Windows: PID des Hintergrundprozesses, der hier gerade spielt. Einen Halter mit
    player.lock gibt es dort nicht (SPERRE_PY braucht fcntl und Signale); das Stoppwort ohne
    eigene Ausgabe, das Tastenkürzel und der Stummschalter finden den Player über diese Datei."""
    return zustand_ordner() / "spielt"


def _sperren(datei, hoechstens: float | None = None) -> None:
    """Exklusive Sperre auf eine offene Datei; wartet, bis sie frei ist, mit hoechstens nur so
    viele Sekunden (dann TimeoutError). msvcrt sperrt das erste Byte, und sein LK_LOCK gäbe nach
    zehn Sekunden auf, deshalb in Runden."""
    if not WINDOWS and hoechstens is None:
        fcntl.flock(datei, fcntl.LOCK_EX)
        return
    ende = None if hoechstens is None else time.monotonic() + hoechstens
    while True:
        try:
            if WINDOWS:
                msvcrt.locking(datei.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                fcntl.flock(datei, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except OSError as e:
            if ende is not None and time.monotonic() >= ende:
                raise TimeoutError(f"{datei.name} ist seit {hoechstens:g} Sekunden gesperrt, "
                                   "vermutlich von einem zweiten Aufruf") from e
            time.sleep(0.2 if hoechstens is None else 0.05)


def _ohne_fenster() -> dict:
    """Popen-Optionen für einen kurzen Aufruf aus dem Hook: unter Windows ohne Konsolenfenster,
    das sonst bei jedem Stopp oder Status aufblitzte."""
    return {"creationflags": subprocess.CREATE_NO_WINDOW} if WINDOWS else {}


def _hintergrund() -> dict:
    """Popen-Optionen für einen Prozess, der den Hook überlebt und samt Kindern zu beenden ist.
    Unter Windows ohne Konsolenfenster: Sonst blitzte bei jeder Antwort eines auf, auch für ssh
    und ffplay, die die verborgene Konsole erben."""
    if WINDOWS:
        return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP
                | subprocess.CREATE_NO_WINDOW}
    return {"start_new_session": True}


def _gruppe_beenden(pid: int) -> None:
    """Prozess samt Kindern (ssh, Player) beenden. Unter Windows gibt es keine Prozessgruppe
    für Signale; taskkill /T beendet den Baum."""
    if not WINDOWS:
        os.killpg(pid, signal.SIGTERM)
        return
    try:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], stdin=subprocess.DEVNULL,
                       capture_output=True, timeout=STOPP_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as e:
        log.error("taskkill für %d gescheitert: %s", pid, e)


def _spielt_beenden() -> None:
    """Nur Windows: beenden, was hier gerade klingt (_spielt_pfad). Wartende bleiben."""
    try:
        pid, startzeit = _spielt_pfad().read_text(encoding="utf-8").split()[:2]
        if _gehoert_uns(int(pid), startzeit):
            _gruppe_beenden(int(pid))
            # taskkill lässt dem Prozess kein finally; seine Marke bliebe sonst liegen
            for marke in zustand_ordner().glob(f"laeuft-*-{pid}"):
                marke.unlink(missing_ok=True)
    except (OSError, ValueError):
        return
    _spielt_pfad().unlink(missing_ok=True)


def _kennung(quelle: str) -> str:
    return hashlib.sha256(quelle.encode()).hexdigest()[:16] if quelle else "ohne"


def wiedergabe_starten(args: list[str], text: str, quelle: str, kennung: str = "",
                       vorrang: bool = False, fest: str = "", abloesen: int = 0,
                       zwischen: int = 0, ergebnis: dict | None = None,
                       subagent: bool = False) -> None:
    """Wiedergabe an einen eigenen Prozess in eigener Sitzung übergeben und zurückkehren:
    Ein Hook, der bis zum Ende der Ausgabe liefe, stieße an das Zeitlimit von Claude Code.
    kennung nennt den Eintrag im Verlauf, in dem der Prozess eine stille Antwort vermerkt.
    vorrang, fest, abloesen, zwischen, ergebnis und subagent hängt abspielen nur an, wo es das
    sprechen.sh dieses Geräts aufruft."""
    log_pfad = wiedergabe_log()
    if _UHR is not None:
        _UHR.marke("vor_popen")
    with open(log_pfad, "a", encoding="utf-8") as protokoll:
        kind = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "abspielen"],
                                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                stderr=protokoll, **_hintergrund())
    kind.stdin.write(json.dumps({"args": args, "text": text, "quelle": quelle,
                                 "kennung": kennung, "vorrang": vorrang, "fest": fest,
                                 "abloesen": abloesen, "zwischen": zwischen,
                                 "ergebnis": ergebnis, "subagent": subagent,
                                 "kette": _UHR.kette if _UHR is not None else ""}).encode())
    kind.stdin.close()
    if _UHR is not None:
        _UHR.marke("uebergabe")


def zwischensatz_veraltet(auftrag: dict) -> bool:
    """Ob auftrag ein Zwischensatz ist, der nicht mehr klingen soll: älter als
    ZWISCHEN_HOECHSTENS, oder ein anderer Hook hat seither eine Marke dieser Sitzung gesprochen
    (gesprochen_merken), Claude ist also weiter. Wo der Dienst hier spielt, prüft er es in seiner
    Warteschlange selbst (--zwischen); das hier gilt für den Weg dorthin und für andere
    Geräte."""
    ms = auftrag.get("zwischen")
    if not isinstance(ms, int) or isinstance(ms, bool) or ms <= 0:
        return False
    if time.time() * 1000 - ms > ZWISCHEN_HOECHSTENS * 1000:
        return True
    try:
        return _gesprochen_pfad(str(auftrag.get("quelle") or "")).stat().st_mtime * 1000 > ms
    except OSError:
        return False


def abspielen(auftrag: dict) -> int:
    """Im Hintergrundprozess: Gerät wählen, der Reihe nach warten, dann den gelieferten Ton in
    den Player leiten. Die Marke mit der eigenen PID lässt den Prompt-Hook diesen Prozess samt
    ssh und Player beenden; sie fallen in dieselbe Prozessgruppe. Mit warten im Auftrag kehrt er
    auch dann erst nach dem Ende zurück, wenn der Dienst hier selbst spielt, und schreibt eine
    Zeile JSON nach stdout: ausgang ist gespielt, still, projekt (Projekt stumm oder nicht im
    Solo) oder abgebrochen. Ohne diese Zeile hat ihn ein Stopp beendet."""
    global _UHR
    ziel = os.environ.get("SPRECHEN_ENTFERNT", "")
    ordner = zustand_ordner()
    ordner.mkdir(parents=True, exist_ok=True)
    marke = ordner / f"laeuft-{_kennung(auftrag.get('quelle', ''))}-{os.getpid()}"
    if WINDOWS:
        marke.write_text(_ich(), encoding="utf-8")
    else:
        marke.touch()
    beginn = time.monotonic()
    log.info("Auftrag: %d Zeichen", len(auftrag.get("text", "")))
    # Messpunkte nur mit der Kennung eines Hooks; nochmal und Verlauf messen nicht
    kette = auftrag.get("kette")
    uhr = _UHR = (Stoppuhr(kette) if isinstance(kette, str) and KETTE_KENNUNG.fullmatch(kette)
                  else None)
    if uhr is not None:
        uhr.marke("beginn")  # nach Start von Python, Import und stdin dieses Prozesses
    stand: dict = {}

    def melden(weg: str) -> None:
        """Die Zeile dieses Prozesses, einmal: gleich nach dem Übergeben oder beim Ausgang."""
        if uhr is not None and not uhr.geschrieben:
            uhr.geschrieben = True
            uhr.zeile("abspielen", weg=weg, geraet=stand.get("geraet"), wahl=stand.get("wahl"))

    if uhr is not None and not WINDOWS:
        def beendet(signum, frame):
            # wiedergabe_stoppen beendet diesen Prozess auch beim Warten auf die Gerätewahl oder
            # auf wiedergabe.lock; dann stünde sonst keine Zeile da. Endet danach so sofort wie
            # ohne Handler, ohne weitere finally-Blöcke
            melden("beendet")
            os._exit(128 + signal.SIGTERM)
        signal.signal(signal.SIGTERM, beendet)
    # Fester Teil für den Vorrat, nur an das sprechen.sh dieses Geräts (vertonen)
    fest = str(auftrag.get("fest") or "")
    fest = ["--fest", fest] if fest and not WINDOWS else []
    warten = auftrag.get("warten") is True
    ende = "abgebrochen"
    try:
        geraet = None
        if geraete():
            geraet = geraet_waehlen(geraete())
            stand["geraet"] = geraet or "keins"
            stand["wahl"] = _WAHL.get("art")
            if uhr is not None:
                uhr.marke("geraete")
            if geraet is None:
                log.info("kein Gerät in Benutzung, die Antwort bleibt stumm")
                verlauf_still(str(auftrag.get("kennung") or ""), STILL_KEIN_GERAET)
                melden("kein_geraet")
                ende = "still"
                return 0
        if geraet in (None, HIER) and stumm_seit() is not None:
            # Spielt ein anderes Gerät, prüft dessen Halter (SPERRE_PY) seine eigene Datei
            log.info("stumm geschaltet, die Antwort bleibt still")
            verlauf_still(str(auftrag.get("kennung") or ""), STILL_STUMM)
            melden("still")
            ende = "still"
            return 0
        if zwischensatz_veraltet(auftrag):
            log.info("Zwischensatz veraltet, er entfällt")
            melden("veraltet")
            return 0
        if warten and geraet in (None, HIER) and not ziel and not WINDOWS:
            ende = _hier_abwarten(auftrag)
            return 0
        if geraet == HIER and not ziel and not WINDOWS:
            # Rechnet und spielt dieses Gerät, spielt der Dienst selbst wie ohne Gerätewahl.
            # Unter Windows spielt der Dienst nie selbst; dort liefert er an den Player unten
            vorrang = ["--vorrang"] if auftrag.get("vorrang") is True else []
            # Nur hier: Über --liefern bräche ein älteres sprechen.sh an der Option ab, und Ton,
            # der schon auf einem anderen Gerät im Puffer liegt, hielte der Dienst nicht an
            ms = auftrag.get("abloesen")
            abloesen = (["--abloesen", str(ms)] if isinstance(ms, int)
                        and not isinstance(ms, bool) and ms > 0 else [])
            zwischen = (["--zwischen", str(auftrag["zwischen"])] if auftrag.get("zwischen")
                        else [])
            if uhr is not None:
                uhr.marke("aufruf")
            subagent = ["--subagent"] if auftrag.get("subagent") is True else []
            rc = aufrufen([*auftrag["args"], *vorrang, *abloesen, *subagent, *zwischen,
                           *_kennung_option(str(auftrag.get("kennung") or "")),
                           *ergebnis_optionen(auftrag.get("ergebnis")), *fest, "-"],
                          auftrag["text"])
            if uhr is not None:
                uhr.marke("angenommen")
            if rc == 0:
                log.info("an den Dienst hier übergeben")
                melden("hier")
            elif rc in (STUMM_PROJEKT_RC, SOLO_RC):
                melden("still")
                _projekt_still_vermerken(str(auftrag.get("kennung") or ""), rc)
                return 0
            else:
                melden("fehler")
            return rc
        player = player_befehl() if geraet in (None, HIER) else ["ssh", *SSH_OPTIONEN, geraet,
                                                                 FERN_PLAYER]
        if not player:
            log.error("kein Player (paplay, pw-play, aplay, ffmpeg, ffplay, sounddevice, "
                      "SPRECHEN_PLAYER)")
            melden("fehler")
            return 1
        name = player[0]
        if geraet in (None, HIER) and not WINDOWS:
            # Dieselbe Sperre wie FERN_PLAYER: Spielt ein anderer Rechner über ssh auf diesem
            # Gerät, bleiben beide in der Reihe, und ein Stoppwort trifft hier den Halter.
            # Unter Windows nicht: Dorthin spielt kein Rechner über ssh, FERN_PLAYER ist sh
            player = [sys.executable, "-c", SPERRE_PY, str(player_sperre()), *player]
        with open(ordner / "wiedergabe.lock", "w") as sperre:
            # Zwei Sitzungen auf diesem Gerät: Der Mac liefert schneller, als der Player
            # spielt, und beide Antworten klängen sonst übereinander
            _sperren(sperre)
            if uhr is not None:
                uhr.marke("sperre")
            if zwischensatz_veraltet(auftrag):  # das Warten auf die Sperre dauert oft am längsten
                log.info("Zwischensatz veraltet, er entfällt")
                melden("veraltet")
                return 0
            if WINDOWS:
                _spielt_pfad().write_text(_ich(), encoding="utf-8")
            log.info("Wiedergabe auf %s, gerechnet auf %s", geraet or HIER, ziel or HIER)
            # Ohne SPRECHEN_ENTFERNT ruft rechen_befehl das sprechen.sh dieses Geräts auf; nur
            # dorthin die Kennung der Kette, ein Dienst auf einem anderen Gerät protokolliert dort
            os.environ.pop(ZWISCHEN_VARIABLE, None)
            if auftrag.get("zwischen"):
                os.environ[ZWISCHEN_VARIABLE] = str(auftrag["zwischen"])
            if uhr is not None:
                uhr.marke("aufruf")
            ssh = _popen(rechen_befehl([*auftrag["args"], *([] if ziel else fest),
                                        "--liefern", "-"]),
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         env=uhr.umgebung() if uhr is not None and not ziel else None)
            if uhr is not None:
                uhr.marke("angenommen")
            melden("liefern")
            ausgang = "fehler"
            faeden = []
            if WINDOWS and player[0] == "ssh":
                # Das ssh zum Gerät braucht unter Windows selbst eine Named Pipe (_popen); das
                # Ende von ssh.stdout hier ist keine. Ein Faden reicht den Ton weiter
                spieler = _popen(player, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
                faeden.append(_durchreichen(ssh.stdout, spieler.stdin))
            else:
                spieler = subprocess.Popen(player, stdin=ssh.stdout, stderr=subprocess.PIPE)
                ssh.stdout.close()  # nur der Player liest; endet er, bekommt ssh SIGPIPE
            faeden += [_weiterleiten(ssh.stderr, f"Rechnen auf {ziel or HIER}"),
                       _weiterleiten(spieler.stderr, f"Player auf {geraet or HIER}")]
            try:
                try:
                    ssh.stdin.write(auftrag["text"].encode())
                    ssh.stdin.close()
                except BrokenPipeError:
                    pass
                frist = OBERGRENZE_GRUND + OBERGRENZE_JE_ZEICHEN * len(auftrag["text"])
                # Erst SIGTERM: Der Halter der Sperre beendet dann seinen Player und gibt den
                # Mitschnitt frei, ein SIGKILL ließe einen hängenden Player ohne Sperre stehen
                if not _warten(spieler, frist, gnade=2):
                    log.error("Wiedergabe auf %s nach %d s abgebrochen (Obergrenze)",
                              geraet or HIER, frist)
                    ausgang = "obergrenze"
                    _warten(ssh, 0)
                    return 0
                if not _warten(ssh, NACHLAUF):
                    log.error("sprechen.sh auf %s endete %d s nach dem Player nicht, beendet",
                              ziel or HIER, NACHLAUF)
                    return 0
                # Endet der Player vorzeitig, stirbt ssh an SIGPIPE; kein Fehler des Macs. Ein
                # stummes Projekt und Solo zuerst: Dann kam kein Ton, und ein Player, der an
                # leerer Eingabe scheitert, ist kein Fehler
                if ssh.returncode == PAUSE_RC:
                    ausgang = ende = "still"
                    log.info("Der Dienst pausierte zu lange, die Antwort bleibt still")
                    verlauf_still(str(auftrag.get("kennung") or ""), STILL_PAUSE)
                elif ssh.returncode in (STUMM_PROJEKT_RC, SOLO_RC):
                    ausgang = "still"
                    ende = "projekt"
                    _projekt_still_vermerken(str(auftrag.get("kennung") or ""), ssh.returncode)
                elif spieler.returncode == STUMM_RC:
                    ausgang = "stumm"
                    ende = "still"
                    log.info("%s ist stumm geschaltet, die Antwort bleibt still", geraet or HIER)
                    verlauf_still(str(auftrag.get("kennung") or ""), STILL_STUMM)
                elif spieler.returncode == KOPFHOERER_RC:
                    ausgang = "kopfhoerer"
                    ende = "still"
                    log.info("%s spricht nur mit Kopfhörer, und keiner war da; die Antwort bleibt "
                             "still", geraet or HIER)
                    verlauf_still(str(auftrag.get("kennung") or ""), STILL_KOPFHOERER)
                elif spieler.returncode == 0 and ssh.returncode != 0:
                    log.error("sprechen.sh auf %s endete mit %s", ziel or HIER, ssh.returncode)
                elif spieler.returncode != 0:
                    log.error("Player %s endete mit %s", name, spieler.returncode)
                else:
                    ausgang = "fertig"
                    ende = "gespielt"
                    log.info("Wiedergabe auf %s fertig nach %.1f s", geraet or HIER,
                             time.monotonic() - beginn)
            finally:
                for faden in faeden:
                    faden.join(timeout=2)
                if uhr is not None:
                    uhr.marke("fertig")
                    uhr.zeile("fertig", ausgang=ausgang, geraet=stand.get("geraet"),
                              wahl=stand.get("wahl"))
    finally:
        # Ein Ausgang ohne eigene Zeile, etwa eine Ausnahme vor dem Übergeben
        melden("fehler")
        marke.unlink(missing_ok=True)
        if warten:
            print(json.dumps({"ausgang": ende}), flush=True)
        if WINDOWS:
            try:
                if _spielt_pfad().read_text(encoding="utf-8") == _ich():
                    _spielt_pfad().unlink()
            except OSError:
                pass
        # Zuletzt und ohne Marke: Der Ton ist übergeben oder gespielt, ein Stoppwort braucht
        # diesen Prozess nicht mehr. Wartet höchstens bis zur Frist der Wahl
        nachzuegler_einsammeln()
    return 0


def _hier_abwarten(auftrag: dict) -> str:
    """Auftrag mit --warten an den Dienst dieses Geräts; liefert den Ausgang für abspielen. Der
    Dienst meldet dann, wie viel Ton klang und ob er abbrach. aufrufen taugt dafür nicht: Es gibt
    nach TIMEOUT auf, während der Dienst weiterspricht. Eine Pause zählt nicht zur Obergrenze, sie
    hat im Dienst ihre eigene."""
    frist = OBERGRENZE_GRUND + OBERGRENZE_JE_ZEICHEN * len(auftrag["text"])
    try:
        lauf = subprocess.Popen(kern_befehl([*auftrag["args"], "--warten", "-"]),
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, encoding="utf-8",
                                **_ohne_fenster())
    except OSError as e:
        log.error("sprechen.sh scheiterte: %s", e)
        return "abgebrochen"
    text: str | None = auftrag["text"]
    with lauf:
        while True:
            try:
                aus, fehler = lauf.communicate(text, timeout=WARTEN_TAKT)
                break
            except subprocess.TimeoutExpired:
                text = None  # ist schon unterwegs
                if not dienst_pausiert():
                    frist -= WARTEN_TAKT
                if frist <= 0:
                    log.error("Wiedergabe nicht rechtzeitig fertig, gestoppt (Obergrenze)")
                    lauf.kill()
                    # Sonst klänge sie später doch
                    aufrufen(["--stopp", "--quelle", auftrag["quelle"]])
                    return "abgebrochen"
    if lauf.returncode in (STUMM_PROJEKT_RC, SOLO_RC):
        return "projekt"
    if lauf.returncode != 0:
        log.error("sprechen.sh: %s", fehler.strip() or f"Exit {lauf.returncode}")
        return "abgebrochen"
    try:
        ergebnis = json.loads(aus.strip().splitlines()[-1])
        if ergebnis.get("still") == STILL_KOPFHOERER:
            return "still"
        gehoert = ergebnis.get("abgebrochen") is False and float(ergebnis.get("audio_s") or 0) > 0
    except (ValueError, IndexError, AttributeError, TypeError):
        gehoert = False
    return "gespielt" if gehoert else "abgebrochen"


def _kennung_option(kennung: str) -> list[str]:
    """Der Dienst dieses Geräts vermerkt im Verlauf, wenn die Antwort in einer Pause verfällt. Nur
    für ihn: Ein älteres sprechen.sh auf einem anderen Gerät bräche an der Option ab."""
    return ["--verlauf-kennung", kennung] if kennung else []


def dienst_pausiert() -> bool:
    """Ob der Dienst dieses Geräts gerade pausiert, laut seiner Zustandsdatei: Sie zu lesen
    kostet keinen Prozess. Fehlt sie oder lebt ihr Prozess nicht mehr, nein."""
    datei = Path(os.environ.get("SPRECHDIENST_SOCKET") or DIENST_SOCKET).with_suffix(".zustand")
    try:
        zustand = json.loads(datei.read_text(encoding="utf-8"))
        if not any(feld in zustand for feld in PAUSE_FELDER):
            return False
        os.kill(int(zustand["pid"]), 0)
    except PermissionError:
        return True
    except (OSError, ValueError, KeyError, TypeError):
        return False
    return True


def _weiterleiten(strom, name: str) -> threading.Thread:
    """Meldungen von ssh oder Player mit Uhrzeit ins Protokoll, statt roh auf stderr."""
    def lesen() -> None:
        with strom:
            for zeile in strom:
                text = zeile.decode(errors="replace").rstrip()
                if text:
                    log.warning("%s: %s", name, text)
    faden = threading.Thread(target=lesen, daemon=True)
    faden.start()
    return faden


def _durchreichen(quelle, ziel) -> threading.Thread:
    """Bytes von quelle nach ziel, bis eine Seite endet; schließt beide."""
    def reichen() -> None:
        try:
            while block := quelle.read1(65536):
                ziel.write(block)
                ziel.flush()
        except OSError:
            pass  # der Player endete vorzeitig
        finally:
            for datei in (quelle, ziel):
                try:
                    datei.close()
                except OSError:
                    pass
    faden = threading.Thread(target=reichen, daemon=True)
    faden.start()
    return faden


def _warten(prozess: subprocess.Popen, frist: float, gnade: float = 0) -> bool:
    """Auf das Ende warten; nach Ablauf der Frist den Prozess beenden und False liefern. Mit
    gnade erst SIGTERM und so viele Sekunden Zeit, dann SIGKILL."""
    try:
        prozess.wait(timeout=frist)
        return True
    except subprocess.TimeoutExpired:
        if gnade:
            prozess.terminate()
            try:
                prozess.wait(timeout=gnade)
                return False
            except subprocess.TimeoutExpired:
                pass
        prozess.kill()
        prozess.wait()
        return False


def wiedergabe_stoppen(quelle: str) -> int:
    """Laufende und wartende Wiedergaben dieser Quelle auf diesem Gerät beenden; gibt zurück,
    wie viele Marken es gab."""
    marken = list(zustand_ordner().glob(f"laeuft-{_kennung(quelle)}-*"))
    for marke in marken:
        try:
            pid = int(marke.name.rsplit("-", 1)[1])
            # Unter Windows nennt die Marke auch die Startzeit (_ich)
            startzeit = marke.read_text(encoding="utf-8").split()[1:2] if WINDOWS else []
            if _gehoert_uns(pid, *startzeit):
                _gruppe_beenden(pid)
        except (ValueError, OSError):
            pass
        marke.unlink(missing_ok=True)
    return len(marken)


def _startzeit(pid: int) -> int | None:
    """Nur Windows: Startzeit eines Prozesses (FILETIME), None, wenn es ihn nicht gibt."""
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    griff = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not griff:
        return None
    try:
        zeiten = [wintypes.FILETIME() for _ in range(4)]
        if not kernel.GetProcessTimes(wintypes.HANDLE(griff),
                                      *(ctypes.byref(z) for z in zeiten)):
            return None
        return (zeiten[0].dwHighDateTime << 32) | zeiten[0].dwLowDateTime
    finally:
        kernel.CloseHandle(wintypes.HANDLE(griff))


def _ich() -> str:
    """Nur Windows: Inhalt von Marke und _spielt_pfad, PID und Startzeit dieses Prozesses."""
    return f"{os.getpid()} {_startzeit(os.getpid())}\n"


def _gehoert_uns(pid: int, startzeit: str = "") -> bool:
    """Schutz gegen eine wiederverwendete PID nach einem Absturz: Der Prozess muss noch
    dieses Skript sein. Unter Linux steht das in /proc, unter macOS fragt ps. Unter Windows
    nennt die Marke die Startzeit des Prozesses (_ich), und er muss sie noch haben."""
    if WINDOWS:
        return bool(startzeit) and startzeit == str(_startzeit(pid))
    cmdline = Path(f"/proc/{pid}/cmdline")
    if cmdline.exists():
        try:
            return b"claude_sprechen" in cmdline.read_bytes()
        except OSError:
            return False
    try:
        aus = subprocess.run(["ps", "-p", str(pid), "-o", "command="], capture_output=True,
                             timeout=2)
    except (OSError, subprocess.TimeoutExpired):
        return True  # ohne ps bleibt nur die Marke
    return b"claude_sprechen" in aus.stdout


def ist_stoppwort(prompt: str) -> bool:
    """Eingabe, die nur aus einem Stoppwort besteht; Groß- und Kleinschreibung und
    Satzzeichen zählen nicht, damit es auch per Diktat klappt („Psst.“). Ein Buchstabe, der
    drei- oder mehrmals steht, zählt doppelt: Die Spracherkennung schreibt auch „Pssst!“."""
    wort = re.sub(r"\W+", "", prompt.casefold())
    return re.sub(r"(.)\1{2,}", r"\1\1", wort) in STOPPWORTE


def _stopp_hier(args: list[str], frist: float) -> str:
    """sprechen.sh --stopp mit --sonst-aktuell; liefert, was der Dienst getroffen hat."""
    try:
        lauf = subprocess.run(kern_befehl(["--stopp", *args]), text=True, encoding="utf-8",
                              stdin=subprocess.DEVNULL, capture_output=True, timeout=frist,
                              **_ohne_fenster())
    except (OSError, subprocess.TimeoutExpired) as e:
        log.error("sprechen.sh scheiterte: %s", e)
        return ""
    if lauf.returncode != 0:
        log.error("sprechen.sh: %s", lauf.stderr.strip())
    return lauf.stdout.strip()


def stopp_geraete() -> list[str]:
    """Geräte für das Stoppwort. Die Gerätewahl braucht nur der Stop-Hook, deshalb steht
    SPRECHEN_GERAETE oft nur vor ihm; fehlt die Variable im Prompt-Hook, gilt sein Wert aus
    settings.json."""
    if "SPRECHEN_GERAETE" in os.environ and "SPRECHEN_GERAETE" not in AUS_DATEI:
        return geraete()
    # Wie im Stop-Hook gilt die Einstellungsdatei erst nach settings.json
    try:
        daten = json.loads(settings_pfad().read_text(encoding="utf-8"))
        if not isinstance(daten, dict):
            return geraete()
        umgebung, _, praefixe = hooks_lesen(daten)
    except (OSError, ValueError, AttributeError, TypeError):
        return geraete()
    return {**umgebung, **praefixe.get("Stop", {})}.get(
        "SPRECHEN_GERAETE", os.environ.get("SPRECHEN_GERAETE", "")).split()


def fremd_stoppen(weitere: list[tuple[str, list[str]]] | None = None,
                  ende: float | None = None, hier: bool = True) -> None:
    """Stoppwort, während für die eigene Sitzung nichts läuft: beenden, was gerade klingt, also
    hier und auf jedem Gerät der Gerätewahl den Player, der die Sperre hält. Wartende bleiben.
    weitere sind Befehle (Ziel, Befehl), die gleichzeitig mit denen für die Geräte laufen; ende
    ist der Zeitpunkt (time.monotonic), bis zu dem alle fertig sein müssen. Ohne hier bleibt
    die Sperre auf diesem Gerät unberührt."""
    befehle = [(g, ["ssh", *SSH_OPTIONEN, g, FERN_STOPP]) for g in stopp_geraete() if g != HIER]
    if hier and WINDOWS:
        _spielt_beenden()
    elif hier and player_sperre().is_file():
        # Auch ohne "hier" in der Gerätewahl: Eine andere Sitzung oder ein anderer Rechner
        # kann hier spielen
        befehle.insert(0, (HIER, [sys.executable, "-c", STOPP_PY, str(player_sperre())]))
    laeufe = []
    for geraet, befehl in [*befehle, *(weitere or [])]:
        try:
            laeufe.append((geraet, subprocess.Popen(befehl, stdin=subprocess.DEVNULL,
                                                    stdout=subprocess.DEVNULL,
                                                    stderr=subprocess.DEVNULL)))
        except OSError as e:
            log.error("Stopp auf %s nicht startbar: %s", geraet, e)
    # Parallel, damit ein schlafendes Gerät die übrigen nicht aufhält
    ende = time.monotonic() + STOPP_TIMEOUT if ende is None else ende
    for geraet, lauf in laeufe:
        if not _warten(lauf, max(0.0, ende - time.monotonic())):
            log.error("Stopp auf %s nicht rechtzeitig fertig, abgebrochen", geraet)


def ausgabe_stoppen(sitzung: str, quelle: list[str], entfernt: str,
                    fremd: bool = False) -> None:
    """Ausgabe der eigenen Sitzung beenden. Mit fremd (Stoppwort) und ohne eigene Ausgabe
    das, was gerade klingt, auch wenn es aus einer anderen Sitzung oder von einem anderen
    Rechner kommt; ein Nachhören endet dann ganz."""
    if fremd:
        nachhoeren_beenden()
    # Mit Gerätewahl läuft die Wiedergabe womöglich als Hintergrundprozess; ohne Marke
    # kostet das nur einen Blick in den Ordner
    eigene = wiedergabe_stoppen(sitzung)
    sonst = fremd and bool(quelle) and not eigene
    if not entfernt:
        if not sonst:
            aufrufen(["--stopp", *quelle])
            return
        # Eine Frist für beides: Der Prompt-Hook hat zehn Sekunden. Der Dienst hier antwortet
        # sonst in einer Drittelsekunde, die Geräte bekommen den Rest
        ende = time.monotonic() + STOPP_TIMEOUT
        getroffen = _stopp_hier([*quelle, "--sonst-aktuell"], STOPP_TIMEOUT / 2)
        if getroffen != "eigene":
            # Spielte der Dienst („aktuell“), hielt er hier die Sperre, und wer sie nach dem
            # Abbruch nimmt, wartete nur. Fehlt eine nutzbare Sperrdatei, spielt der Dienst ohne
            # sie, und ein gleichzeitiger Player hier bliebe stehen; das steht in dessen Protokoll
            fremd_stoppen(ende=ende, hier=getroffen != "aktuell")
        return
    if sonst:
        # Den Mac zugleich mit den Geräten: Nacheinander passte ein schlafendes Gerät samt
        # ssh zum Mac nicht in die zehn Sekunden des Prompt-Hooks
        fremd_stoppen([(entfernt, entfernter_befehl(entfernt, ["--stopp", *quelle,
                                                               "--sonst-aktuell"]))])
        return
    # Erst hier verstummen, das geht sofort; dann den Auftrag auf dem Mac abbrechen. Ohne
    # Marke läuft für diese Sitzung nichts, auch dort nicht: Der Hintergrundprozess lebt, bis
    # ssh endet. ssh bei jedem Stopp kostete sonst den Aufbau, bei schlafendem Mac bis zum
    # ConnectTimeout
    if not eigene:
        return
    try:
        _ausfuehren(entfernter_befehl(entfernt, ["--stopp", *quelle]), None, STOPP_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as e:
        log.error("Stopp auf %s gescheitert: %s", entfernt, e)


def taste_stopp() -> int:
    """Tastenkürzel: beenden, was auf diesem Gerät klingt. Das ist der Halter der Sperre
    (FERN_PLAYER, Fernbetrieb, „Nochmal“) und, wo der Dienst selbst spielt, dessen Auftrag.
    Wartende Antworten bleiben, wie beim Stoppwort ohne eigene Ausgabe; ein Nachhören endet
    ganz."""
    nachhoeren_beenden()
    # Der Dienst zuerst, wie beim Stoppwort: Wartet seine Antwort auf die Sperre, gibt ein
    # beendeter Halter sie frei, und ein Stopp danach träfe die wartende Antwort. Eine Quelle
    # ohne Aufträge: So trifft --sonst-aktuell nur, was der Dienst selbst abspielt. Ohne
    # Python für den Dienst (.venv im Klon, Python im Bundle der App) läuft hier keiner, etwa
    # auf einem Gerät, das nur abspielt
    if WINDOWS:
        _spielt_beenden()
        return 0
    getroffen = ""
    if kern_python() is not None:
        getroffen = _stopp_hier(["--quelle", TASTE_QUELLE, "--sonst-aktuell"], STOPP_TIMEOUT)
    sperre = player_sperre()
    # Spielte der Dienst, hielt er die Sperre; der nächste Halter darin wartete nur. Ohne
    # nutzbare Sperrdatei spielt der Dienst ohne sie (Warnung in seinem Protokoll)
    if sperre.exists() and getroffen != "aktuell":
        try:
            subprocess.run([sys.executable, "-c", STOPP_PY, str(sperre)], timeout=STOPP_TIMEOUT,
                           stdin=subprocess.DEVNULL, capture_output=True)
        except (OSError, subprocess.TimeoutExpired) as e:
            log.error("Sperre nicht prüfbar: %s", e)
    return 0


def taste_pause() -> int:
    """Tastenkürzel: anhalten, was der Dienst dieses Geräts spielt und was bei ihm wartet, oder
    mit dem angefangenen Satz weitersprechen. Ein Gerät ohne eigenen Dienst kann es nicht: Dort
    liegt der Ton schon im Player. Der Satz geht nach stdout, eine Ablehnung nach stderr, mit
    Exit 1."""
    if WINDOWS or kern_python() is None:
        log.error("Die Pause gibt es nur auf einem Gerät, dessen Sprechdienst selbst spielt")
        return 1
    try:
        lauf = subprocess.run(kern_befehl(["--pause-umschalten"]), text=True, encoding="utf-8",
                              stdin=subprocess.DEVNULL, capture_output=True, timeout=TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as e:
        log.error("sprechen.sh scheiterte: %s", type(e).__name__)
        return 1
    if lauf.returncode != 0:
        # Die letzte Zeile ohne die Uhrzeit, mit der sprechdienst.py sie schreibt
        zeile = (lauf.stderr.strip().splitlines() or [f"Exit {lauf.returncode}"])[-1]
        log.error("%s", re.sub(r"^\d\d:\d\d:\d\d ", "", zeile))
        return 1
    print(lauf.stdout.strip())
    return 0


def nochmal() -> int:
    """Tastenkürzel: die letzte Antwort, die dieses Gerät gespielt hat, noch einmal, unter
    derselben Sperre. Kehrt sofort zurück; der Player läuft in eigener Sitzung."""
    if WINDOWS:
        # Den Ton schreibt der Halter von player.lock mit (SPERRE_PY), den es dort nicht gibt
        log.error("Nochmal gibt es unter Windows nicht")
        return 1
    ton = player_sperre().with_name(LETZTE_PCM)
    # Eine Kurzbefehle-App startet ohne Homebrew im PATH, wie ssh (FERN_PATH)
    os.environ["PATH"] = os.environ.get("PATH", "") + FERN_BIN
    player = player_befehl()
    if not ton.exists():
        log.error("Noch keine Antwort auf diesem Gerät gespielt (%s fehlt)", ton)
        return 1
    if not player:
        log.error("kein Player (paplay, pw-play, aplay, ffmpeg, ffplay, sounddevice, "
                  "SPRECHEN_PLAYER)")
        return 1
    if stumm_seit() is not None:
        # Der Halter spielte ohnehin nicht; so sagt es das Tastenkürzel
        log.error("Dieses Gerät ist stumm geschaltet, /sprechen laut hebt es auf")
        return 1
    if dienst_pausiert():
        # Der Player wartete sonst auf die Sperre, die der Dienst in der Pause hält
        log.error("%s", IN_DER_PAUSE)
        return 1
    if (grund := kopfhoerer_fehlt()) is not None:
        # Der Halter prüft es noch einmal; so sagt es das Tastenkürzel
        log.error("%s", grund)
        return 1
    try:
        with open(ton, "rb") as eingabe, open(wiedergabe_log(), "a") as protokoll:
            # Ein Zwischenprozess wartet auf SPERRE_PY: Endete dessen Elternprozess, hielte es
            # das für ein beendetes ssh und gäbe auf
            subprocess.Popen([sys.executable, "-c",
                              "import subprocess, sys; sys.exit(subprocess.call(sys.argv[1:]))",
                              sys.executable, "-c", SPERRE_PY, str(player_sperre()), *player],
                             stdin=eingabe, stdout=subprocess.DEVNULL, stderr=protokoll,
                             start_new_session=True)
    except OSError as e:
        log.error("Nochmal nicht startbar: %s", e)
        return 1
    return 0


# --- Datei-Modus auf einem Gerät ohne MLX ------------------------------------------------

def datei_ordner() -> Path:
    """Ablage wie DATEI_ORDNER im Dienst (sprechdienst.py); unter Linux im Cache nach XDG."""
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches" / "stimmwerk" / "dateien"
    basis = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(basis) / "stimmwerk" / "dateien"


def _aus_settings() -> None:
    """Variablen aus settings.json in die Umgebung: env, dann das Präfix vor dem Stop-Hook.
    datei ruft Claude über Bash auf, und dort fehlt das Präfix. Wie im Hook gilt es vor der
    Einstellungsdatei, aber nicht vor einer echten Umgebungsvariable. env aus settings.json
    setzt Claude Code auch in die Shell; ein Wert gleich env zählt deshalb nicht als echt, und
    das Präfix gilt wie im Hook davor."""
    try:
        daten = json.loads(settings_pfad().read_text(encoding="utf-8"))
        if not isinstance(daten, dict):
            return
        umgebung, _, praefixe = hooks_lesen(daten)
    except (OSError, ValueError, AttributeError, TypeError):
        return
    for name, wert in {**umgebung, **praefixe.get("Stop", {})}.items():
        if (name not in os.environ or name in AUS_DATEI
                or os.environ[name] == umgebung.get(name)):
            try:
                os.environ[name] = wert
            except ValueError:
                log.error("settings.json: %s enthält ein Nullzeichen", name)


def _datei_ablegen(pcm: bytes) -> Path:
    """PCM als MP3 in datei_ordner(), ohne ffmpeg als WAV; ältere Dateien als DATEI_ALTER
    verschwinden dabei, wie im Dienst."""
    ordner = datei_ordner()
    ordner.mkdir(parents=True, exist_ok=True)
    try:
        ordner.chmod(0o700)  # die Dateien enthalten Claudes Antworten
    except OSError as e:
        log.warning("Rechte von %s nicht gesetzt: %s", ordner, e)
    grenze = time.time() - DATEI_ALTER
    for alt in ordner.glob("sprechen-*"):
        try:
            if alt.stat().st_mtime < grenze:
                alt.unlink(missing_ok=True)
        except OSError:
            pass  # ein zweiter Aufruf war schneller; eine alte Datei hält die neue nicht auf
    ziel = ordner / f"sprechen-{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}.mp3"
    # FERN_BIN trennt mit : und gilt für Homebrew; unter Windows verdürbe es den letzten Eintrag
    suchpfad = os.environ.get("PATH", "") + ("" if WINDOWS else FERN_BIN)
    ffmpeg = shutil.which("ffmpeg", path=suchpfad)
    if ffmpeg:
        try:
            subprocess.run([ffmpeg, "-v", "error", "-f", "s16le", "-ar", "24000", "-ac", "1",
                            "-i", "pipe:0", "-b:a", "64k", "-y", str(ziel)],
                           input=pcm, capture_output=True, check=True, timeout=60)
            return ziel
        except (OSError, subprocess.SubprocessError) as e:
            log.warning("Kein MP3 (%s), lege WAV ab", e)
            ziel.unlink(missing_ok=True)  # ein abgebrochenes ffmpeg hinterlässt ein halbes MP3
    ziel = ziel.with_suffix(".wav")
    import wave
    with wave.open(str(ziel), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes(pcm)
    return ziel


def datei_befehl(argumente: list[str]) -> int:
    """Für /sprechen datei auf einem Gerät ohne .venv: Ton vom Rechner aus SPRECHEN_ENTFERNT holen
    (sprechen.sh --liefern, wie der Fernbetrieb), hier als Datei ablegen und den Pfad ausgeben.
    Kein Hook, sondern ein Befehl, den Claude liest: Fehler als ein Satz auf stderr, Exit 1.
    sprechen.sh ruft ihn bei --datei auf, wenn dort keine Umgebung liegt, und unter Windows
    immer: Ohne SPRECHEN_ENTFERNT rechnet dort der Dienst hier, wenn einrichten.sh lief."""
    _aus_settings()
    parser = argparse.ArgumentParser(prog="claude_sprechen.py datei",
                                     description="Gesprochene Fassung als Datei ablegen")
    parser.add_argument("-v", "--stimme", default=os.environ.get("SPRECHEN_STIMME", STIMME))
    parser.add_argument("-t", "--tempo", default=os.environ.get("SPRECHEN_TEMPO", TEMPO))
    parser.add_argument("--lauter", default=os.environ.get("SPRECHEN_LAUTER", LAUTER))
    parser.add_argument("--datei", action="store_true", help=argparse.SUPPRESS)  # sprechen.sh
    parser.add_argument("text", nargs="?", help="Text, - oder leer für stdin")
    try:
        args = parser.parse_args(argumente)
    except SystemExit as e:
        return 0 if e.code == 0 else 1
    text = sys.stdin.read() if args.text in (None, "-") else args.text
    if not text.strip():
        log.error("Kein Text")
        return 1
    ziel = os.environ.get("SPRECHEN_ENTFERNT", "")
    if not ziel and not (WINDOWS and kern_python() is not None):
        log.error("Kein Rechner zum Rechnen: SPRECHEN_ENTFERNT fehlt in der Umgebung, in %s "
                  "und in %s; auf einem Mac mit Apple Silicon oder unter Linux mit "
                  "NVIDIA-Karte zuerst ./einrichten.sh ausführen",
                  konfig_pfad(), settings_pfad())
        return 1
    frist = OBERGRENZE_GRUND + OBERGRENZE_JE_ZEICHEN * len(text)
    os.environ[GANZ_VARIABLE] = "1"
    try:
        lauf = _ausfuehren(rechen_befehl(["-v", args.stimme, "-t", args.tempo,
                                          "--lauter", args.lauter, "--liefern", "-"]),
                           text.encode(), frist)
    except subprocess.TimeoutExpired:
        log.error("%s lieferte nach %d s keinen vollständigen Ton", ziel or HIER, frist)
        return 1
    except OSError as e:
        log.error("Rechnen auf %s nicht startbar: %s", ziel or HIER, e)
        return 1
    fehler = lauf.stderr.decode("utf-8", "replace").strip().splitlines()
    if lauf.returncode != 0 or not lauf.stdout:
        grund = fehler[-1] if fehler else f"Exit {lauf.returncode}, kein Ton"
        log.error("Kein Ton von %s: %s", ziel or HIER, grund)
        return 1
    try:
        pfad = _datei_ablegen(lauf.stdout)
    except OSError as e:
        log.error("Datei nicht geschrieben: %s", e)
        return 1
    print(pfad)
    return 0


# --- Stummschalter für alle Sitzungen ------------------------------------------------------

def _stumm_frist(inhalt: str) -> int | None:
    """Frist aus der zweiten Zeile der Datei STUMM (Sekunden seit 1970); None, wenn sie keine
    nennt oder die Zeile nicht nur aus Ziffern besteht. Beides heißt: stumm ohne Frist. Dieselbe
    Regel wie in SPERRE_PY, FERN_PLAYER, sprechdienst.py und der App; int() allein nähme auch
    "-5" oder "1_000"."""
    zeile = (inhalt.splitlines()[1:2] or [""])[0].strip()
    return int(zeile) if zeile and not zeile.strip("0123456789") else None


def stumm_lesen() -> tuple[float, int | None] | None:
    """Beginn und Frist des Stummschalters, ohne etwas zu ändern; None ohne Datei. Der Beginn ist
    0.0, wenn die Datei keinen nennt. Eine Datei, die da, aber nicht lesbar ist, gilt als stumm
    ohne Frist: Das ist die Richtung, die der Nutzer wollte."""
    try:
        inhalt = player_sperre().with_name(STUMM).read_text(encoding="utf-8", errors="replace")
    except (FileNotFoundError, NotADirectoryError):
        return None
    except OSError:
        return 0.0, None
    try:
        seit = float((inhalt.splitlines()[:1] or [""])[0])
    except ValueError:
        seit = 0.0
    return seit, _stumm_frist(inhalt)


def _abgelaufene_wegraeumen(datei: Path) -> None:
    """Datei STUMM mit abgelaufener Frist löschen, für Leser, die die Frist nicht kennen (ältere
    Hooks, die App vor v0.34.0). Erst unter eigenem Namen: Legt ein /sprechen stumm dazwischen
    eine neue Datei hin, kommt die zurück, statt verloren zu gehen."""
    alt = datei.with_name(f"{STUMM}.alt.{os.getpid()}")
    try:
        os.rename(datei, alt)
    except OSError:
        return  # schon fort oder nicht zu fassen; der nächste Leser versucht es wieder
    try:
        frist = _stumm_frist(alt.read_text(encoding="utf-8", errors="replace"))
        if frist is not None and frist <= time.time():
            alt.unlink()
        else:
            os.replace(alt, datei)
    except OSError as e:
        log.error("Stummschalter nicht aufgeräumt: %s", e)


def stumm_seit() -> float | None:
    """Seit wann dieses Gerät stumm ist (Sekunden seit 1970); 0.0, wenn die Datei keine Zeit
    nennt, None, wenn es nicht stumm ist. Ist die Frist vorbei, ist es nicht mehr stumm, und die
    Datei verschwindet (_abgelaufene_wegraeumen). pruefen liest mit stumm_lesen und ändert nichts."""
    gelesen = stumm_lesen()
    if gelesen is None:
        return None
    seit, frist = gelesen
    if frist is not None and frist <= time.time():
        _abgelaufene_wegraeumen(player_sperre().with_name(STUMM))
        return None
    return seit


def _bis_text(frist: int, jetzt: float | None = None) -> str:
    """„bis 17:30“, „bis morgen 07:00“, sonst mit Datum; in der Ortszeit dieses Geräts."""
    jetzt = time.time() if jetzt is None else jetzt
    ziel, heute = time.localtime(frist), time.localtime(jetzt)
    uhr = time.strftime("%H:%M", ziel)
    if ziel[:3] == heute[:3]:
        return f"{STUMM_BIS} {uhr}"
    morgen = time.localtime(time.mktime((heute.tm_year, heute.tm_mon, heute.tm_mday + 1,
                                         12, 0, 0, 0, 0, -1)))
    if ziel[:3] == morgen[:3]:
        return f"{STUMM_BIS} {STUMM_MORGEN} {uhr}"
    return f"{STUMM_BIS} {time.strftime('%d.%m.', ziel)} {uhr}"


def stumm_ziele() -> list[str]:
    """Andere Geräte, auf denen der Stummschalter wirkt: die Gerätewahl, wie beim Stoppwort,
    und der Mac, der rechnet. Er spielt die Antworten seiner eigenen Sitzungen."""
    entfernt = os.environ.get("SPRECHEN_ENTFERNT", "")
    return [g for g in dict.fromkeys([*stopp_geraete(), entfernt]) if g and g != HIER]


def fern_stumm_an(frist: int | None) -> str:
    """Befehl, der den Stummschalter auf einem anderen Gerät anlegt, mit Frist in der zweiten
    Zeile, und dann stoppt, was dort klingt. Geschrieben wird unter einem Zwischennamen im selben
    Ordner und dann umbenannt: Ein Leser sieht nie eine halbe Datei, und die App dort bemerkt
    auch eine zweite Frist. Exit 0 nur, wenn die Datei liegt."""
    ordner = '"$HOME/.cache/stimmwerk"'
    neu = f'"$HOME/.cache/stimmwerk/.{STUMM}.$$"'
    zeilen = ("'%s\\n' \"$(date +%s)\"" if frist is None
              else f"'%s\\n%s\\n' \"$(date +%s)\" {int(frist)}")
    return (f"mkdir -p {ordner} && printf {zeilen} > {neu} && mv -f {neu} {FERN_STUMM} "
            f"|| {{ rm -f {neu}; exit 1; }}; {FERN_STOPP}")


def stumm_schalten(stumm: bool, frist: int | None = None,
                   unverstanden: str = "") -> tuple[str, bool]:
    """Alle Sitzungen stumm oder wieder laut: die Datei STUMM hier und auf jedem Gerät aus
    stumm_ziele anlegen oder löschen, mit einer Frist (Sekunden seit 1970) in der zweiten Zeile.
    Stumm beendet auch, was gerade klingt, und leert die Warteschlange des Dienstes. Liefert den
    Satz für den Nutzer, samt der Geräte, die ssh nicht erreichte: Dort gilt der alte Zustand
    weiter. Dazu, ob dieses Gerät folgte. unverstanden ist eine Dauer, die stumm_dauer nicht verstand."""
    datei = player_sperre().with_name(STUMM)
    hier_ok = True
    if stumm:
        nachhoeren_beenden()
    try:
        if stumm:
            inhalt = f"{int(time.time())}\n" + (f"{int(frist)}\n" if frist is not None else "")
            try:
                # Ersetzen statt überschreiben: Den Ordner beobachtet die App
                _ersetzen(datei, inhalt.encode("utf-8"))
            except PermissionError:
                # Unter Windows scheitert das Ersetzen, solange ein Leser die Datei offen hat
                datei.write_text(inhalt, encoding="utf-8")
        else:
            datei.unlink(missing_ok=True)
    except OSError as e:
        log.error("Stummschalter hier nicht schreibbar: %s", e)
        hier_ok = False
    entfernt = os.environ.get("SPRECHEN_ENTFERNT", "")
    befehle = []
    for ziel in stumm_ziele():
        befehl = fern_stumm_an(frist) if stumm else FERN_STUMM_AUS
        if stumm and ziel == entfernt:
            befehl += f"; {_fern_pfad('sprechen.sh')} --stopp >/dev/null 2>&1; true"
        befehle.append((ziel, ["ssh", *SSH_OPTIONEN, ziel, befehl]))
    if stumm and WINDOWS:
        _spielt_beenden()
    elif stumm and player_sperre().exists():
        befehle.append(("", [sys.executable, "-c", STOPP_PY, str(player_sperre())]))
    if stumm and kern_python() is not None:
        # Ohne Quelle trifft --stopp alle Aufträge, auch die wartenden
        befehle.append(("", kern_befehl(["--stopp"])))
    erreicht, fehlt = [], []
    laeufe = []
    for ziel, befehl in befehle:
        try:
            laeufe.append((ziel, subprocess.Popen(befehl, stdin=subprocess.DEVNULL,
                                                  stdout=subprocess.DEVNULL,
                                                  stderr=subprocess.DEVNULL, **_ohne_fenster())))
        except OSError as e:
            log.error("Stummschalter auf %s nicht startbar: %s", ziel or HIER, e)
            if ziel:
                fehlt.append(ziel)
    # Parallel und mit einer Frist für alle: Der Prompt-Hook hat zehn Sekunden
    ende = time.monotonic() + STOPP_TIMEOUT
    for ziel, lauf in laeufe:
        fertig = _warten(lauf, max(0.0, ende - time.monotonic()))
        if ziel:
            (erreicht if fertig and lauf.returncode == 0 else fehlt).append(ziel)
    teile = ([HIER] if hier_ok else []) + ([f"auf {', '.join(erreicht)}"] if erreicht else [])
    orte = " und ".join(teile) or "nirgends"
    if stumm and frist is not None:
        satz = (f"Gesprächsmodus: stumm {orte} {_bis_text(frist)}. /sprechen laut hebt es "
                "früher auf.")
        rest = "dort klingt es weiter"
    elif stumm:
        satz = f"Gesprächsmodus: stumm {orte}. /sprechen laut hebt es auf."
        rest = "dort klingt es weiter"
    else:
        satz = f"Gesprächsmodus: wieder laut {orte}."
        rest = "dort bleibt es stumm, bis /sprechen laut es erreicht"
    if fehlt or not hier_ok:
        satz += f" Nicht erreicht: {', '.join([*([] if hier_ok else [HIER]), *fehlt])}; {rest}."
    if stumm and unverstanden:
        satz += (f" Die Dauer „{unverstanden}“ habe ich nicht verstanden, "
                 f"{'es gilt die Standardfrist' if frist is not None else 'stumm ohne Frist'}.")
    protokollieren(f"Stummschalter {'an' if stumm else 'aus'}: {satz}")
    return satz, hier_ok


def _taste_schalten(stumm: bool, frist: int | None = None) -> int:
    """Schalten und den Satz ausgeben. Folgte dieses Gerät nicht, geht der Satz nach stderr, mit
    Exit 1. Ein anderes Gerät, das nicht erreichbar war, nennt nur der Satz: Es schläft oft, und
    der Aufrufer hat trotzdem bekommen, was hier zu haben war. SPRECHEN_ENTFERNT steht oft nur in
    settings.json; ohne sie bliebe der Rechner, der rechnet, nach laut stumm."""
    _aus_settings()
    satz, gefolgt = stumm_schalten(stumm, frist)
    print(satz, file=sys.stdout if gefolgt else sys.stderr)
    return 0 if gefolgt else 1


def taste_laut() -> int:
    """Stummschalter auf allen Geräten aufheben, auch wenn dieses schon laut ist: Die Aktion der
    Kurzbefehle-App soll laut ergeben und nicht umschalten."""
    return _taste_schalten(False)


def taste_stumm(dauer: str | None = None) -> int:
    """Tastenkürzel: Stummschalter umlegen, je nachdem, ob dieses Gerät gerade stumm ist; stumm
    mit der Standardfrist aus der Einstellungsdatei (stumm_standard). Eine abgelaufene Frist
    gilt als laut. Der Satz geht nach stdout, damit eine Kurzbefehle-App ihn anzeigen kann.
    Mit dauer (taste-stumm 30m, Menü „Stumm für“ der App) schaltet es immer stumm, mit dieser
    Frist ab jetzt, auch über eine laufende hinweg. Ist dauer keine Dauer (auch leer), schaltet
    es nichts und endet mit 2: Ein fester Kurzbefehl mit Tippfehler soll auffallen, statt wie
    /sprechen stumm bitte still ohne Frist zu schalten. Die App liest die letzte Zeile von stderr
    als Meldung, ein leeres stdout als Kern ohne Dauer (vor dieser Fassung endete der Aufruf
    still mit 0).
    Ist es schon stumm und klingt trotzdem etwas, dann markierter Text (sprechen.sh --markiert).
    Gemeint ist er: Er endet, und es bleibt stumm, statt dass Claude wieder laut wird und der Text
    weiterklingt."""
    if dauer is not None:
        frist, unverstanden = stumm_dauer(dauer, time.time())
        if frist is None:
            print(f"taste-stumm: „{unverstanden}“ ist keine Dauer (30m, 2h, bis 17:30)"
                  if unverstanden else "taste-stumm: Dauer fehlt (30m, 2h, bis 17:30)",
                  file=sys.stderr)
            return 2
        return _taste_schalten(True, frist)
    if stumm_seit() is None:
        return _taste_schalten(True, stumm_standard())
    if (not WINDOWS and kern_python() is not None
            and _stopp_hier(["--markiert"], STOPP_TIMEOUT) == "beendet"):
        print("Vorlesen beendet, der Gesprächsmodus bleibt stumm.")
        return 0
    return _taste_schalten(False)


# --- Projekte auf Zeit stumm ----------------------------------------------------------------
# Ein Projekt ist stumm, solange seine Zeile in STUMM_PROJEKTE eine Frist in der Zukunft nennt.
# Die Datei liegt auf dem Gerät, das rechnet; ein Gerät mit SPRECHEN_ENTFERNT liest und schaltet
# über sprechen.sh dort (_projekte_entfernt). Es schweigen nur fertige Antworten (PROJEKT_VARIABLE),
# geprüft im Stop-Zweig, im Aufrufer-Teil von sprechdienst.py und im Dienst bei der Übernahme.
# Die Antwort, die beim Schalten schon klingt, spielt zu Ende.

def projekt_schluessel(name: str) -> str:
    """Name eines Projekts zum Vergleichen: Der Ordnername (dta-agent) und der Name aus der
    Ansage eines anderen Geräts (Dta agent) treffen dasselbe. Trennzeichen wie ansage(),
    Leerraum zusammengezogen, klein. sprechdienst.py rechnet ebenso (_projekt_schluessel)."""
    return " ".join(re.sub(r"[-_.]+", " ", name).split()).casefold()


def _projekte_pfad() -> Path:
    return player_sperre().with_name(STUMM_PROJEKTE)


def _projekte_zeilen(inhalt: str) -> dict[str, tuple[int, str]]:
    """Zeilen FRIST<TAB>NAME als Schlüssel zu (Frist, Name); eine Zeile, die nicht passt, fällt
    heraus."""
    projekte: dict[str, tuple[int, str]] = {}
    for zeile in inhalt.splitlines():
        frist, tab, name = zeile.partition("\t")
        name = " ".join(name.split())
        if tab and name and frist and not frist.strip("0123456789"):
            projekte[projekt_schluessel(name)] = (int(frist), name)
    return projekte


def projekte_stumm_lesen(jetzt: float | None = None,
                         streng: bool = False) -> dict[str, tuple[int, str]]:
    """Stumme Projekte, deren Frist noch nicht vorbei ist, als Schlüssel zu (Frist, Name). Fehlt
    die Datei, ist keines stumm. Ist sie nicht lesbar, auch nicht: Ein kaputter Zusatzschalter
    soll nicht alles still machen. Mit streng geht dieser Fehler als OSError an den Aufrufer
    (pruefen, projekt_stumm_schalten)."""
    try:
        inhalt = _projekte_pfad().read_text(encoding="utf-8", errors="replace")
    except (FileNotFoundError, NotADirectoryError):
        return {}
    except OSError:
        if streng:
            raise
        return {}
    jetzt = time.time() if jetzt is None else jetzt
    return {k: v for k, v in _projekte_zeilen(inhalt).items() if v[0] > jetzt}


def projekt_stumm_bis(name: str, jetzt: float | None = None) -> int | None:
    """Frist, bis zu der das Projekt stumm ist; None, wenn es klingt."""
    schluessel = projekt_schluessel(name)
    eintrag = projekte_stumm_lesen(jetzt).get(schluessel) if schluessel else None
    return eintrag[0] if eintrag else None


def projekt_stumm_schalten(name: str | None, frist: int | None) -> None:
    """Projekt stumm bis frist (Sekunden seit 1970), mit frist None wieder laut; name None mit
    frist None macht alle wieder laut. Unter STUMM_PROJEKTE_SPERRE: Menü und Sitzung können
    gleichzeitig schreiben, und keiner soll die Zeile des anderen verlieren. Abgelaufene Zeilen
    fallen dabei weg. OSError geht an den Aufrufer."""
    pfad = _projekte_pfad()
    pfad.parent.mkdir(parents=True, exist_ok=True)
    with open(pfad.with_name(STUMM_PROJEKTE_SPERRE), "w") as sperre:
        _sperren(sperre)
        # Alle laut braucht den Inhalt nicht: So räumt projekt-laut --alle auch eine Datei weg,
        # die nicht lesbar ist und die pruefen als Fehler meldet
        projekte = {} if name is None else projekte_stumm_lesen(streng=True)
        if name is not None and frist is None:
            projekte.pop(projekt_schluessel(name), None)
        elif name is not None:
            projekte[projekt_schluessel(name)] = (int(frist), " ".join(name.split()))
        if not projekte:
            pfad.unlink(missing_ok=True)
            return
        inhalt = "".join(f"{f}\t{n}\n" for f, n in sorted(projekte.values(),
                                                           key=lambda e: e[1].casefold()))
        try:
            _ersetzen(pfad, inhalt.encode("utf-8"))
        except PermissionError:
            if not WINDOWS:
                raise
            # Unter Windows scheitert das Ersetzen, solange ein Leser die Datei offen hat
            pfad.write_text(inhalt, encoding="utf-8")


def projekt_satz(name: str, frist: int | None) -> str:
    """Satz für den Nutzer nach dem Schalten eines Projekts."""
    if frist is None:
        return f"Gesprächsmodus: {name} wieder laut."
    return (f"Gesprächsmodus: {name} stumm {_bis_text(frist)}; Rückfragen, Freigaben und "
            "Abbrüche kommen durch. /sprechen laut projekt hebt es früher auf.")


def projekte_liste(jetzt: float | None = None) -> dict:
    """Für projekte --json und das Menü der App: die Projekte aus dem Verlauf der letzten
    PROJEKTE_ZEITRAUM Sekunden, neueste zuerst, je Schlüssel einmal, höchstens PROJEKTE_MAX;
    dazu jedes stumme Projekt, auch wenn es dort fehlt. Der Name ist der aus der Ansage
    (projekt_anzeige), so sehen Ordnernamen und Aufträge anderer Geräte gleich aus; zuletzt ist
    die Zeit seiner jüngsten Antwort im Verlauf (null ohne). weitere zählt, was über
    PROJEKTE_MAX hinaus wegfiel. Mit Solo: solo_bis ist dessen Frist (null ohne), jedes Projekt
    der Solo-Liste steht in der Liste, solo sagt, ob es dazugehört, und still, warum fertige
    Antworten schweigen ("stumm" vor "solo", null wenn sie klingen); so muss die App nichts
    selbst ableiten. Ein nicht lesbarer Verlauf ist OSError."""
    jetzt = time.time() if jetzt is None else jetzt
    stumm = projekte_stumm_lesen(jetzt)
    solo_bis, solo = solo_lesen(jetzt)
    gesehen: dict[str, tuple[str, float]] = {}
    for eintrag in verlauf_lesen():
        if eintrag["zeit"] < jetzt - PROJEKTE_ZEITRAUM:
            break  # neueste zuerst
        name = projekt_anzeige(str(eintrag.get("projekt") or ""))
        schluessel = projekt_schluessel(name)
        if schluessel and schluessel not in gesehen:
            gesehen[schluessel] = (name, eintrag["zeit"])
    gezeigt = list(gesehen)[:PROJEKTE_MAX]
    gezeigt += [k for k in [*solo, *stumm] if k not in gezeigt]

    def name_von(k: str) -> str:
        if k in gesehen:
            return gesehen[k][0]
        return projekt_anzeige(stumm[k][1] if k in stumm else solo[k])

    def still_von(k: str) -> str | None:
        if k in stumm:
            return STILL_STUMM
        return STILL_SOLO if solo_bis is not None and k not in solo else None

    return {"ok": True,
            "projekte": [{"name": name_von(k),
                          "stumm_bis": stumm[k][0] if k in stumm else None,
                          "zuletzt": int(gesehen[k][1]) if k in gesehen else None,
                          "solo": k in solo,
                          "still": still_von(k)}
                         for k in gezeigt],
            "weitere": sum(1 for k in gesehen if k not in gezeigt),
            "solo_bis": solo_bis}


def _projekte_entfernt(args: list[str], was: str = "stumme Projekte") -> tuple[int, str, str]:
    """sprechen.sh mit args auf dem Rechner aus SPRECHEN_ENTFERNT, wo die Datei liegt: Exit-Code,
    stdout, Meldung. Ein Stand dort, der die Optionen nicht kennt, endet mit 2 (die Meldung nennt
    was); leere Ausgabe und ein nicht erreichter Rechner sind ebenso Fehler, nie Erfolg."""
    ziel = os.environ.get("SPRECHEN_ENTFERNT", "")
    rc, aus, fehler = _lauf(entfernter_befehl(ziel, args), STOPP_TIMEOUT)
    if rc == 0 and aus.strip():
        return 0, aus, ""
    if rc == 255 or rc == 124:
        return 1, "", f"{ziel} nicht erreicht: {fehler or 'keine Antwort'}"
    if rc == 2 and "unrecognized arguments" in fehler:
        return 1, "", f"Der Stand auf {ziel} kennt {was} noch nicht; dort aktualisieren"
    # --projekte meldet seinen Fehler als JSON auf stdout; sonst die letzte Zeile von stderr,
    # ohne die Uhrzeit, mit der sprechdienst.py seine Meldungen beginnt
    try:
        gemeldet = json.loads(aus).get("fehler") if aus.strip() else None
    except (ValueError, AttributeError):
        gemeldet = None
    fehler = gemeldet or re.sub(r"^\d\d:\d\d:\d\d ", "", fehler)
    return rc or 1, "", fehler or f"sprechen.sh auf {ziel} ohne Ausgabe"


def projekt_schalten(name: str, frist: int | None) -> tuple[int, str]:
    """Projekt dort schalten, wo die Datei liegt: hier oder auf dem Rechner aus
    SPRECHEN_ENTFERNT. Rückgabe Exit-Code und Satz für den Nutzer."""
    if os.environ.get("SPRECHEN_ENTFERNT"):
        args = (["--projekt-stumm", name, str(int(frist))] if frist is not None
                else ["--projekt-laut", name])
        rc, aus, fehler = _projekte_entfernt(args)
        return (0, aus.strip()) if rc == 0 else (rc, f"Gesprächsmodus: {fehler}.")
    try:
        projekt_stumm_schalten(name, frist)
    except OSError as e:
        return 1, f"Gesprächsmodus: Projekte nicht schreibbar ({e})."
    satz = projekt_satz(name, frist)
    protokollieren(satz)
    return 0, satz


def projekt_schalter_aus_eingabe(prompt: str, jetzt: float | None = None,
                                 ) -> tuple[str | None, int | None, str]:
    """Für /sprechen stumm projekt [DAUER] und /sprechen laut projekt: ("stumm", Frist, Hinweis)
    oder ("laut", None, ""), sonst (None, None, ""). Ohne oder mit unverständlicher Dauer gilt
    SPRECHEN_STUMM_DAUER, sonst PROJEKT_STUMM_STANDARD; ein Projekt ist nie ohne Frist stumm. Der
    Hinweis nennt eine Dauer, die nicht verstanden wurde."""
    schalter = schalter_aus_eingabe(prompt)
    treffer = SPRECHEN_EINGABE.match(prompt or "")
    teile = (treffer.group(1) or "").split(None, 2) if treffer and schalter else []
    if len(teile) < 2 or _erstes_wort(teile[1]) != PROJEKT_WORT:
        return None, None, ""
    if schalter == "laut":
        return schalter, None, ""
    jetzt = time.time() if jetzt is None else jetzt
    frist, unverstanden = stumm_dauer(teile[2] if len(teile) > 2 else "", jetzt)
    if frist is None:
        frist = stumm_standard(jetzt) or int(jetzt) + PROJEKT_STUMM_STANDARD
    return schalter, frist, unverstanden


def _projekt_still_vermerken(kennung: str, rc: int = STUMM_PROJEKT_RC) -> None:
    """sprechen.sh nahm die Antwort nicht an, weil ihr Projekt stumm ist (STUMM_PROJEKT_RC) oder
    nicht im Solo (SOLO_RC)."""
    if rc == SOLO_RC:
        log.info("Projekt %s ist nicht im Solo, die Ansage bleibt still",
                 os.environ.get(HERKUNFT_VARIABLE, ""))
        verlauf_still(kennung, STILL_SOLO)
        return
    log.info("Projekt %s ist stumm, die Antwort bleibt still",
             os.environ.get(PROJEKT_VARIABLE, ""))
    verlauf_still(kennung, STILL_PROJEKT)


# --- Solo ------------------------------------------------------------------------------------
# Bis zur Frist sprechen nur die Projekte in SOLO_PROJEKTE; aus jedem anderen schweigt jede
# Ansage mit Projekt (HERKUNFT_VARIABLE, bei Hooks ohne Solo PROJEKT_VARIABLE). Die Datei liegt
# wie STUMM_PROJEKTE auf dem Gerät, das rechnet; geprüft wird an denselben Stellen, nach der
# Stummliste. sprechdienst.py liest die Datei nach denselben Regeln (_solo_schweigt)

def _solo_pfad() -> Path:
    return player_sperre().with_name(SOLO_PROJEKTE)


def solo_lesen(jetzt: float | None = None,
               streng: bool = False) -> tuple[int | None, dict[str, str]]:
    """(Frist, Schlüssel zu Name) der Solo-Liste. Die Frist ist die späteste der Zeilen und gilt
    für alle; ist sie vorbei, fehlt die Datei oder ist sie nicht lesbar, ist Solo aus: (None,
    {}). Ein kaputter Zusatzschalter soll nicht alles still machen. Mit streng geht ein
    Lesefehler als OSError an den Aufrufer (pruefen, Schreiben)."""
    try:
        inhalt = _solo_pfad().read_text(encoding="utf-8", errors="replace")
    except (FileNotFoundError, NotADirectoryError):
        return None, {}
    except OSError:
        if streng:
            raise
        return None, {}
    zeilen = _projekte_zeilen(inhalt)
    frist = max((f for f, _ in zeilen.values()), default=0)
    if frist <= (time.time() if jetzt is None else jetzt):
        return None, {}
    return frist, {k: n for k, (_, n) in zeilen.items()}


def solo_schweigt(name: str, jetzt: float | None = None) -> bool:
    """Ob eine Ansage aus diesem Projekt wegen Solo still bleibt; ohne Projekt nie."""
    if not name.strip():
        return False
    frist, projekte = solo_lesen(jetzt)
    return frist is not None and projekt_schluessel(name) not in projekte


def _solo_schreiben(name: str | None, dazu: bool, frist: int | None,
                    jetzt: float) -> tuple[int | None, list[str]]:
    """Die Solo-Liste unter SOLO_SPERRE ändern: name dazu (mit frist für alle, ohne mit der
    laufenden, ist Solo aus, mit der Standardfrist) oder heraus; name None beendet Solo. Gibt
    Frist und Namen danach zurück, (None, []) wenn Solo aus ist. OSError geht an den Aufrufer."""
    pfad = _solo_pfad()
    pfad.parent.mkdir(parents=True, exist_ok=True)
    with open(pfad.with_name(SOLO_SPERRE), "w") as sperre:
        _sperren(sperre)
        # Beenden braucht den Inhalt nicht: So räumt es auch eine Datei weg, die nicht lesbar ist
        bis, projekte = (None, {}) if name is None else solo_lesen(jetzt, streng=True)
        if name is not None and dazu:
            projekte[projekt_schluessel(name)] = " ".join(name.split())
            if frist is not None:
                bis = frist
            elif bis is None:
                bis = stumm_standard(jetzt) or int(jetzt) + PROJEKT_STUMM_STANDARD
        elif name is not None:
            projekte.pop(projekt_schluessel(name), None)
        if not projekte or bis is None:
            pfad.unlink(missing_ok=True)
            return None, []
        namen = sorted(projekte.values(), key=str.casefold)
        inhalt = "".join(f"{bis}\t{n}\n" for n in namen)
        try:
            _ersetzen(pfad, inhalt.encode("utf-8"))
        except PermissionError:
            if not WINDOWS:
                raise
            # Unter Windows scheitert das Ersetzen, solange ein Leser die Datei offen hat
            pfad.write_text(inhalt, encoding="utf-8")
        return bis, namen


def solo_dazu(name: str, frist: int | None = None,
              jetzt: float | None = None) -> tuple[int | None, list[str]]:
    """Projekt in die Solo-Liste und aus der Stummliste (beides schaltet man nicht zugleich).
    frist gilt dann für alle; ohne gilt die laufende, ist Solo aus, SPRECHEN_STUMM_DAUER oder
    PROJEKT_STUMM_STANDARD. Solo ist nie ohne Frist."""
    ergebnis = _solo_schreiben(name, True, frist, time.time() if jetzt is None else jetzt)
    projekt_stumm_schalten(name, None)
    return ergebnis


def solo_heraus(name: str, jetzt: float | None = None) -> tuple[int | None, list[str]]:
    """Projekt aus der Solo-Liste; mit dem letzten endet Solo."""
    return _solo_schreiben(name, False, None, time.time() if jetzt is None else jetzt)


def solo_beenden() -> None:
    _solo_schreiben(None, False, None, time.time())


def _namen_text(namen: list[str]) -> str:
    """„A“, „A und B“, „A, B und C“, Namen wie in der Ansage."""
    namen = [projekt_anzeige(n) for n in namen]
    return namen[0] if len(namen) == 1 else f"{', '.join(namen[:-1])} und {namen[-1]}"


def solo_satz(frist: int | None, namen: list[str]) -> str:
    """Satz für den Nutzer nach dem Schalten von Solo."""
    if frist is None or not namen:
        return "Gesprächsmodus: Solo beendet, alle Projekte sprechen wieder."
    return (f"Gesprächsmodus: Solo für {_namen_text(namen)} {_bis_text(frist)}. Andere "
            "Projekte schweigen ganz, auch Rückfragen. /sprechen solo aus beendet es.")


def solo_hinweis(name: str) -> str:
    """Zusatz für Sätze in einer Sitzung, deren Projekt wegen Solo still bleibt; sonst leer. Im
    Fernbetrieb leer, die Datei liegt auf dem Rechner dort."""
    if os.environ.get("SPRECHEN_ENTFERNT") or not solo_schweigt(name):
        return ""
    frist, projekte = solo_lesen()
    if frist is None:
        return ""
    return (f" Solo gilt {_bis_text(frist)} für {_namen_text(list(projekte.values()))}, dieses "
            "Projekt bleibt still; /sprechen solo nimmt es dazu.")


def solo_schalten(name: str | None, dazu: bool, frist: int | None = None) -> tuple[int, str]:
    """Solo dort schalten, wo die Datei liegt: hier oder auf dem Rechner aus SPRECHEN_ENTFERNT.
    name dazu (frist wie bei solo_dazu) oder heraus; name None beendet Solo. Rückgabe Exit-Code
    und Satz für den Nutzer."""
    if os.environ.get("SPRECHEN_ENTFERNT"):
        if name is None:
            args = ["--solo-aus"]
        elif dazu:
            args = ["--projekt-solo", name, *([str(int(frist))] if frist is not None else [])]
        else:
            args = ["--projekt-solo-aus", name]
        rc, aus, fehler = _projekte_entfernt(args, "Solo")
        return (0, aus.strip()) if rc == 0 else (rc, f"Gesprächsmodus: {fehler}.")
    try:
        if name is None:
            solo_beenden()
            bis, namen = None, []
        elif dazu:
            bis, namen = solo_dazu(name, frist)
        else:
            bis, namen = solo_heraus(name)
    except OSError as e:
        return 1, f"Gesprächsmodus: Solo nicht schreibbar ({e})."
    satz = solo_satz(bis, namen)
    protokollieren(satz)
    return 0, satz


def solo_aus_eingabe(prompt: str, jetzt: float | None = None,
                     ) -> tuple[str | None, int | None, str]:
    """Für /sprechen solo [DAUER] und /sprechen solo aus: ("dazu", Frist oder None, Hinweis)
    oder ("aus", None, ""), sonst (None, None, ""). Ohne Dauer None: Dann gilt die laufende
    Frist (solo_dazu). Eine Dauer, die der Hook nicht versteht, gilt als keine; der Hinweis nennt
    sie."""
    treffer = SPRECHEN_EINGABE.match(prompt or "")
    teile = (treffer.group(1) or "").split(None, 1) if treffer else []
    if not teile or _erstes_wort(teile[0]) != SOLO_WORT:
        return None, None, ""
    rest = teile[1].strip() if len(teile) > 1 else ""
    if rest and _erstes_wort(rest) == SOLO_AUS and len(rest.split()) == 1:
        return "aus", None, ""
    if not rest:
        return "dazu", None, ""
    frist, unverstanden = stumm_dauer(rest, time.time() if jetzt is None else jetzt)
    return "dazu", frist, unverstanden


def projekte_befehl(argumente: list[str]) -> int:
    """projekte [--json]: Liste wie projekte_liste, hier oder vom Rechner aus SPRECHEN_ENTFERNT.
    Exit 0, 1 wenn nicht lesbar, 2 bei falschem Aufruf."""
    als_json = argumente == ["--json"]
    if argumente and not als_json:
        print("Aufruf: projekte [--json]", file=sys.stderr)
        return 2
    if os.environ.get("SPRECHEN_ENTFERNT"):
        rc, aus, fehler = _projekte_entfernt(["--projekte"])
        try:
            liste = json.loads(aus) if rc == 0 else None
        except ValueError:
            liste, fehler = None, "keine lesbare Antwort"
        if not isinstance(liste, dict):
            liste = {"ok": False, "fehler": fehler or "keine lesbare Antwort"}
    else:
        try:
            liste = projekte_liste()
        except OSError as e:
            liste = {"ok": False, "fehler": f"Verlauf nicht lesbar: {e}"}
    if als_json:
        print(json.dumps(liste, ensure_ascii=False))
    elif not liste.get("ok"):
        log.error("%s", liste.get("fehler"))
    else:
        solo_bis = liste.get("solo_bis")
        if solo_bis:
            print(f"Solo {_bis_text(int(solo_bis))}")
        for eintrag in liste.get("projekte") or []:
            bis = eintrag.get("stumm_bis")
            zusatz = (f"  stumm {_bis_text(int(bis))}" if bis
                      else "  solo" if eintrag.get("solo")
                      else "  still" if eintrag.get("still") else "")
            print(f"{eintrag.get('name')}{zusatz}")
        if liste.get("weitere"):
            print(f"und {liste['weitere']} weitere")
    return 0 if liste.get("ok") else 1


def solo_befehl(argumente: list[str], dazu: bool) -> int:
    """projekt-solo NAME [DAUER] und projekt-solo-aus NAME | --alle für Menü und Terminal. Ohne
    DAUER gilt die laufende Frist (solo_dazu). Der Satz geht nach stdout; Exit 0, 1 wenn nicht
    geschaltet, 2 bei falschem Aufruf oder einer DAUER, die keine Dauer ist."""
    if not argumente or not argumente[0].strip():
        print("Aufruf: projekt-solo NAME [DAUER] (30m, 2h, bis 17:30) | "
              "projekt-solo-aus NAME | --alle", file=sys.stderr)
        return 2
    if dazu:
        frist = None
        if len(argumente) > 1:
            frist, unverstanden = stumm_dauer(" ".join(argumente[1:]), time.time())
            if frist is None:
                print(f"projekt-solo: „{unverstanden}“ ist keine Dauer (30m, 2h, bis 17:30)",
                      file=sys.stderr)
                return 2
        rc, satz = solo_schalten(argumente[0], True, frist)
    elif argumente == ["--alle"]:
        rc, satz = solo_schalten(None, False)
    elif len(argumente) == 1:
        rc, satz = solo_schalten(argumente[0], False)
    else:
        print("Aufruf: projekt-solo-aus NAME | --alle", file=sys.stderr)
        return 2
    print(satz, file=sys.stdout if rc == 0 else sys.stderr)
    return rc


def projekt_schalten_befehl(argumente: list[str], stumm: bool) -> int:
    """projekt-stumm NAME DAUER und projekt-laut NAME | --alle für Menü und Terminal. Der Satz
    geht nach stdout; Exit 0, 1 wenn nicht geschaltet, 2 bei falschem Aufruf oder einer DAUER,
    die keine Dauer ist."""
    if stumm:
        if len(argumente) < 2 or not argumente[0].strip():
            print("Aufruf: projekt-stumm NAME DAUER (30m, 2h, bis 17:30)", file=sys.stderr)
            return 2
        frist, unverstanden = stumm_dauer(" ".join(argumente[1:]), time.time())
        if frist is None:
            print(f"projekt-stumm: „{unverstanden}“ ist keine Dauer (30m, 2h, bis 17:30)",
                  file=sys.stderr)
            return 2
        rc, satz = projekt_schalten(argumente[0], frist)
    elif argumente == ["--alle"]:
        if os.environ.get("SPRECHEN_ENTFERNT"):
            rc, aus, fehler = _projekte_entfernt(["--projekte-laut"])
            satz = aus.strip() if rc == 0 else f"Gesprächsmodus: {fehler}."
        else:
            try:
                projekt_stumm_schalten(None, None)
                rc, satz = 0, "Gesprächsmodus: alle Projekte wieder laut."
            except OSError as e:
                rc, satz = 1, f"Gesprächsmodus: Projekte nicht schreibbar ({e})."
    elif len(argumente) == 1 and argumente[0].strip():
        rc, satz = projekt_schalten(argumente[0], None)
    else:
        print("Aufruf: projekt-laut NAME | --alle", file=sys.stderr)
        return 2
    print(satz, file=sys.stdout if rc == 0 else sys.stderr)
    return rc


def lautstaerke_lesen() -> int:
    """Lautstärke dieses Geräts in Prozent aus LAUTSTAERKE neben player.lock, nach denselben
    Regeln wie SPERRE_PY und lautstaerke_lesen in sprechdienst.py: ohne Datei, unlesbar oder
    ohne Zahl in der ersten Zeile 100, über 100 gilt 100."""
    try:
        inhalt = player_sperre().with_name(LAUTSTAERKE).read_text(encoding="utf-8",
                                                                  errors="replace")
    except OSError:
        return 100
    zeile = (inhalt.splitlines()[:1] or [""])[0].strip()
    if not zeile or zeile.strip("0123456789"):
        return 100
    return min(int(zeile), 100)


def lautstaerke_befehl(argumente: list[str]) -> int:
    """lautstaerke [PROZENT] [--json]: Lautstärke dieses Geräts lesen oder setzen, 0 bis 100.
    Sie gilt für alles, was hier klingt: den Dienst, der selbst spielt, und den Player unter
    player.lock (SPERRE_PY), auch für Antworten anderer Rechner, deren Hook-Skript sie kennt.
    Nicht für Dateien (--datei) und nicht unter Windows, dort spielt ffplay ohne SPERRE_PY.
    Anders als stumm nur dieses Gerät: Jedes Gerät hat seine eigenen Lautsprecher. 100 löscht
    die Datei. Gibt den Wert danach aus, mit --json als {"lautstaerke": N}; Exit 2 bei falschem
    Aufruf, 1, wenn die Datei nicht schreibbar ist."""
    parser = argparse.ArgumentParser(prog="claude_sprechen.py lautstaerke",
                                     description="Lautstärke dieses Geräts lesen oder setzen")
    parser.add_argument("prozent", nargs="?", help="0 bis 100; ohne Angabe nur lesen")
    parser.add_argument("--json", action="store_true", help="Ergebnis als JSON")
    args = parser.parse_args(argumente)
    if args.prozent is not None:
        wert = args.prozent.strip()
        wert = wert[:-1].strip() if wert.endswith("%") else wert
        if not wert or wert.strip("0123456789") or int(wert) > 100:
            parser.error(f"„{args.prozent}“ ist keine Zahl von 0 bis 100")
        datei = player_sperre().with_name(LAUTSTAERKE)
        try:
            if int(wert) == 100:
                datei.unlink(missing_ok=True)
            else:
                try:
                    _ersetzen(datei, f"{int(wert)}\n".encode())
                except PermissionError:
                    # Unter Windows scheitert das Ersetzen, solange ein Leser die Datei offen hat
                    datei.write_text(f"{int(wert)}\n", encoding="utf-8")
        except OSError as e:
            log.error("Lautstärke nicht schreibbar: %s", e)
            return 1
    wert = lautstaerke_lesen()
    print(json.dumps({"lautstaerke": wert}) if args.json else f"Lautstärke {wert} %")
    return 0


def mikrofon_an() -> bool:
    return player_sperre().with_name(MIKROFON).exists()


def marke_zeigen_an() -> bool:
    return player_sperre().with_name(MARKE_ZEIGEN).exists()


def anzeige(eingabe: dict) -> str | None:
    """MessageDisplay: der Text, den eine App statt der Antwort zeigen soll, oder None für das
    Original. Nur bei einer ganzen Nachricht auf einmal (index 0 und final), wie Claude Code sie
    über das Agent SDK liefert (T3 Code und andere Apps, die es einbetten). Das Terminal schickt
    Zeile für Zeile und behält die Marke so, wie sie ist; mit "verbose": true zeichnet es die
    fertige Antwort ohnehin aus dem Original (gemessen 06.12.2026)."""
    if eingabe.get("index") != 0 or eingabe.get("final") is not True:
        return None
    delta = eingabe.get("delta")
    if not isinstance(delta, str) or not marke_zeigen_an():
        return None
    return marke_als_zitat(delta) or marke_als_zitat(delta, ZWISCHENMARKE)


def anzeige_befehl() -> int:
    """Hook MessageDisplay (eintragen --anzeige). Gibt nichts aus, wenn nichts umzuformen ist;
    endet immer mit 0, damit Claude Code bei jedem Fehler das Original zeigt. Einen Zwischensatz
    gibt er danach an einen eigenen Prozess (zwischensatz_anstossen)."""
    try:
        eingabe = json_lesen(sys.stdin.read())
    except ValueError:
        return 0
    try:
        if not isinstance(eingabe, dict) or os.environ.get("SPRECHEN_AUS") == "1":
            return 0
        text = anzeige(eingabe)
    # Breit: Ein Fehler hier darf keine Antwort entstellen; Claude Code zeigt dann das Original
    except Exception as e:
        log.error("anzeige: %s", e)
        return 0
    if text is not None:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "MessageDisplay",
                                                 "displayContent": text}}), flush=True)
    try:
        zwischensatz_anstossen(eingabe)
    # Breit wie oben: Die Anzeige geht vor, ein Zwischensatz darf fehlen
    except Exception as e:
        log.error("Zwischensatz nicht angestoßen: %s", e)
    return 0


def marke_befehl(argumente: list[str]) -> int:
    """marke [an|aus] [--json]: Sprechmarke in Apps, die Claude Code einbetten (T3 Code), als
    Zitatzeile zeigen. Gilt auf dem Gerät, auf dem Claude Code läuft, und braucht den Hook
    MessageDisplay (eintragen --anzeige). Gibt den Stand aus, mit --json als
    {"marke": true|false, "eingetragen": true|false}; Exit 2 bei falschem Aufruf."""
    parser = argparse.ArgumentParser(prog="claude_sprechen.py marke",
                                     description="Sprechmarke in Apps zeigen")
    parser.add_argument("schalter", nargs="?", choices=("an", "aus"),
                        help="ohne Angabe nur lesen")
    parser.add_argument("--json", action="store_true", help="Ergebnis als JSON")
    args = parser.parse_args(argumente)
    datei = player_sperre().with_name(MARKE_ZEIGEN)
    try:
        if args.schalter == "an":
            _ersetzen(datei, b"")
        elif args.schalter == "aus":
            datei.unlink(missing_ok=True)
    except OSError as e:
        log.error("Schalter der Sprechmarke nicht schreibbar: %s", e)
        return 1
    try:
        eingetragen = HOOKS["MessageDisplay"] in hooks_lesen(settings_lesen()[0])[1].get(
            "MessageDisplay", [])
    except (OSError, UnicodeDecodeError, ValueError):
        eingetragen = False
    an = marke_zeigen_an()
    if args.json:
        print(json.dumps({"marke": an, "eingetragen": eingetragen}))
        return 0
    print(f"Sprechmarke in Apps {'zeigen' if an else 'nicht zeigen'}")
    if an and not eingetragen:
        print("Hinweis: Der Hook MessageDisplay fehlt, erst eintragen --anzeige", file=sys.stderr)
    return 0


def mikrofon_skript() -> Path:
    """werkzeuge/mikrofon.py neben sprechen.sh, im Klon wie im Bundle der App."""
    return sprechen_sh().parent / "werkzeuge" / "mikrofon.py"


def mikrofon_moeglich() -> bool:
    """Kann der Dienst hier fragen, wer das Mikrofon benutzt? Nur macOS ab 14.2 kennt die
    Prozessliste von Core Audio; gefragt wird mikrofon.py selbst, unabhängig davon, ob gerade
    ein Gerät läuft. Geladen erst hier, damit kein Hook Core Audio berührt."""
    if sys.platform != "darwin" or not mikrofon_skript().is_file():
        return False
    try:
        spec = importlib.util.spec_from_file_location("mikrofon", mikrofon_skript())
        modul = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modul)
        return bool(modul.verfuegbar())
    # Breit: ein kaputtes oder fremdes mikrofon.py soll nur ablehnen, nicht abbrechen
    except Exception as e:
        log.error("mikrofon.py nicht ladbar: %s", e)
        return False


def mikrofon_befehl(argumente: list[str]) -> int:
    """mikrofon [an|aus] [--json]: Pause, solange ein anderes Programm das Mikrofon benutzt
    (Telefonat, Meeting, Diktat), auf diesem Gerät ein- oder ausschalten oder den Stand lesen.
    Wirkt im Dienst hier (sprechdienst.py liest die Datei MIKROFON neben player.lock), nicht auf
    einem Gerät, das nur abspielt. an lehnt mit Exit 1 ab, wo die Abfrage nicht geht (Linux,
    Windows, macOS vor 14.2). Gibt den Stand aus, mit --json als {"mikrofon": true|false};
    Exit 2 bei falschem Aufruf."""
    parser = argparse.ArgumentParser(prog="claude_sprechen.py mikrofon",
                                     description="Pause bei belegtem Mikrofon")
    parser.add_argument("schalter", nargs="?", choices=("an", "aus"),
                        help="ohne Angabe nur lesen")
    parser.add_argument("--json", action="store_true", help="Ergebnis als JSON")
    args = parser.parse_args(argumente)
    datei = player_sperre().with_name(MIKROFON)
    try:
        if args.schalter == "an":
            if not mikrofon_moeglich():
                log.error("Pause bei belegtem Mikrofon geht nur unter macOS ab 14.2")
                return 1
            _ersetzen(datei, b"")
        elif args.schalter == "aus":
            datei.unlink(missing_ok=True)
    except OSError as e:
        log.error("Schalter des Mikrofons nicht schreibbar: %s", e)
        return 1
    an = mikrofon_an()
    print(json.dumps({"mikrofon": an}) if args.json
          else f"Pause bei belegtem Mikrofon {'an' if an else 'aus'}")
    return 0


def nur_kopfhoerer_an() -> bool:
    return sys.platform == "darwin" and player_sperre().with_name(NUR_KOPFHOERER).exists()


def kopfhoerer_lesen() -> dict | None:
    """Das jetzige Ausgabegerät laut kopfhoerer.py: name, uid, hoerer; None, wenn es keines gibt
    oder Core Audio nicht antwortet. Ein eigener Prozess mit Frist, denn die Abfrage kann hängen."""
    if sys.platform != "darwin" or not KOPFHOERER_PY:
        return None
    try:
        lauf = subprocess.run([sys.executable, "-I", "-c", KOPFHOERER_PY,
                               str(player_sperre().parent)], stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=KOPFHOERER_FRIST, check=False)
        geraet = json.loads(lauf.stdout) if lauf.returncode == 0 else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return geraet if isinstance(geraet, dict) and geraet.get("uid") else None


def kopfhoerer_fehlt() -> str | None:
    """Der Satz für den Nutzer, wenn dieses Gerät gerade deshalb schweigt; sonst None."""
    if not nur_kopfhoerer_an():
        return None
    geraet = kopfhoerer_lesen()
    if geraet is not None and geraet.get("hoerer") is True:
        return None
    wohin = f"der Ton ginge an {geraet.get('name')}" if geraet else "das Ausgabegerät ist unbekannt"
    return f"Dieses Gerät spricht nur mit Kopfhörer, {wohin}"


def _hoerer_geraet_merken(uid: str, an: bool) -> None:
    """UID in die Liste der bestätigten Kopfhörer aufnehmen oder daraus streichen. Rechte 600 und
    nie ins Protokoll: Bei Bluetooth steht darin die Adresse des Geräts."""
    datei = player_sperre().with_name(KOPFHOERER_GERAETE)
    try:
        zeilen = datei.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        zeilen = []
    neu = [z for z in zeilen if z.strip() and z.strip() != uid] + ([uid] if an else [])
    if neu:
        _ersetzen(datei, ("\n".join(neu) + "\n").encode())
    else:
        datei.unlink(missing_ok=True)


def kopfhoerer_befehl(argumente: list[str]) -> int:
    """kopfhoerer [an|aus|geraet-an|geraet-aus] [--json]: nur mit Kopfhörer sprechen, auf diesem
    Gerät und nur unter macOS; ohne Angabe nur lesen. geraet-an merkt sich das jetzige
    Ausgabegerät als Kopfhörer, wenn es sich nicht selbst so meldet, geraet-aus vergisst es. Gibt
    den Stand aus, mit --json als {"kopfhoerer": true|false, "geraet": Name oder "", "da":
    true|false|null (Gerät unbekannt), "bestaetigt": true|false}. Exit 1, wenn es hier nicht geht
    oder der Schalter nicht schreibbar ist, 2 bei falschem Aufruf."""
    parser = argparse.ArgumentParser(prog="claude_sprechen.py kopfhoerer",
                                     description="Nur mit Kopfhörer sprechen")
    parser.add_argument("schalter", nargs="?", choices=("an", "aus", "geraet-an", "geraet-aus"),
                        help="ohne Angabe nur lesen")
    parser.add_argument("--json", action="store_true", help="Ergebnis als JSON")
    args = parser.parse_args(argumente)
    datei = player_sperre().with_name(NUR_KOPFHOERER)
    if args.schalter not in (None, "aus") and (sys.platform != "darwin" or not KOPFHOERER_PY):
        log.error("Nur mit Kopfhörer sprechen geht nur unter macOS")
        return 1
    try:
        if args.schalter == "an":
            _ersetzen(datei, b"")
        elif args.schalter == "aus":
            datei.unlink(missing_ok=True)
        elif args.schalter is not None:
            geraet = kopfhoerer_lesen()
            if geraet is None:
                log.error("Das Ausgabegerät ist gerade nicht bestimmbar")
                return 1
            _hoerer_geraet_merken(geraet["uid"], args.schalter == "geraet-an")
    except (OSError, ValueError) as e:
        log.error("Schalter „Nur mit Kopfhörer sprechen“ nicht schreibbar: %s", e)
        return 1
    an = nur_kopfhoerer_an()
    geraet = kopfhoerer_lesen()
    da = geraet.get("hoerer") is True if geraet else None
    name = str(geraet.get("name") or "") if geraet else ""
    if args.json:
        print(json.dumps({"kopfhoerer": an, "geraet": name, "da": da,
                          "bestaetigt": bool(geraet) and _hoerer_bestaetigt(geraet["uid"])},
                         ensure_ascii=False))
    else:
        stand = {True: f"{name} ist ein Kopfhörer", None: "Ausgabegerät unbekannt",
                 False: f"{name} ist kein Kopfhörer"}[da]
        print(f"Nur mit Kopfhörer sprechen: {'an' if an else 'aus'} ({stand})")
    return 0


def _hoerer_bestaetigt(uid: str) -> bool:
    try:
        text = player_sperre().with_name(KOPFHOERER_GERAETE).read_text(encoding="utf-8")
    except (OSError, ValueError):
        return False
    return uid in (zeile.strip() for zeile in text.splitlines())


def ausreden_an() -> bool:
    # os.path.exists wie im Dienst (_ausreden): So lesen beide auch bei gesperrtem Ordner dasselbe
    return not os.path.exists(player_sperre().with_name(AUSREDEN_AUS))


def ausreden_befehl(argumente: list[str]) -> int:
    """ausreden [an|aus] [--json]: Ob eine laufende Antwort ausredet, bevor eine Rückfrage oder
    Freigabe einer anderen Sitzung klingt, für alle Projekte auf diesem Gerät; ohne Angabe nur
    lesen. Wirkt sofort im Dienst hier (sprechdienst.py liest die Datei AUSREDEN_AUS neben
    player.lock). Gibt den Stand aus, mit --json als {"ausreden": true|false}; Exit 1, wenn der
    Schalter nicht schreibbar ist, 2 bei falschem Aufruf."""
    parser = argparse.ArgumentParser(prog="claude_sprechen.py ausreden",
                                     description="Antworten ausreden lassen")
    parser.add_argument("schalter", nargs="?", choices=("an", "aus"),
                        help="ohne Angabe nur lesen")
    parser.add_argument("--json", action="store_true", help="Ergebnis als JSON")
    args = parser.parse_args(argumente)
    datei = player_sperre().with_name(AUSREDEN_AUS)
    try:
        if args.schalter == "an":
            datei.unlink(missing_ok=True)
        elif args.schalter == "aus":
            _ersetzen(datei, b"")
    except OSError as e:
        log.error("Schalter „Antworten ausreden lassen“ nicht schreibbar: %s", e)
        return 1
    an = ausreden_an()
    print(json.dumps({"ausreden": an}) if args.json
          else f"Antworten ausreden lassen: {'an' if an else 'aus'}")
    return 0


def vorrat_ordner() -> Path:
    """VORRAT_ORDNER des Dienstes: in dessen Cache, unter Linux ohne XDG_CACHE_HOME wie dort."""
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches" / "stimmwerk" / "vorrat"
    return Path.home() / ".cache" / "stimmwerk" / "vorrat"


def vorrat_an() -> bool:
    return not player_sperre().with_name(VORRAT_AUS).exists()


def vorrat_befehl(argumente: list[str]) -> int:
    """vorrat [an|aus|leeren|letzte-neu] [--json]: Vorrat fester Ansagen im Dienst dieses Geräts
    ein- oder ausschalten, alle Aufnahmen löschen oder nur die zuletzt gespielte. Gelöschte
    Aufnahmen rechnet der Dienst beim nächsten Mal neu. Gibt den Stand aus, mit --json als
    {"vorrat": true|false, "aufnahmen": N, "geloescht": N}; Exit 2 bei falschem Aufruf."""
    parser = argparse.ArgumentParser(prog="claude_sprechen.py vorrat",
                                     description="Vorrat fester Ansagen")
    parser.add_argument("aktion", nargs="?", choices=("an", "aus", "leeren", "letzte-neu"),
                        help="ohne Angabe nur lesen")
    parser.add_argument("--json", action="store_true", help="Ergebnis als JSON")
    args = parser.parse_args(argumente)
    schalter = player_sperre().with_name(VORRAT_AUS)
    ordner = vorrat_ordner()
    geloescht = 0
    try:
        if args.aktion == "an":
            schalter.unlink(missing_ok=True)
        elif args.aktion == "aus":
            _ersetzen(schalter, b"")
        elif args.aktion == "leeren":
            for pfad in [*ordner.glob("*.wav"), *ordner.glob("*.wav.tmp")]:
                pfad.unlink(missing_ok=True)
                geloescht += pfad.suffix == ".wav"
        elif args.aktion == "letzte-neu":
            letzte = ordner / VORRAT_LETZTE
            name = letzte.read_text(encoding="utf-8").strip() if letzte.is_file() else ""
            # Nur ein Name wie vom Dienst geschrieben, kein Pfad
            if re.fullmatch(r"[0-9a-f]{32}\.wav", name) and (ordner / name).is_file():
                (ordner / name).unlink()
                geloescht = 1
    except OSError as e:
        log.error("Vorrat nicht änderbar: %s", e)
        return 1
    an = vorrat_an()
    aufnahmen = len(list(ordner.glob("*.wav")))
    if args.json:
        print(json.dumps({"vorrat": an, "aufnahmen": aufnahmen, "geloescht": geloescht}))
    else:
        print(f"Vorrat fester Ansagen {'an' if an else 'aus'}, {aufnahmen} Aufnahmen"
              + (f", {geloescht} gelöscht" if args.aktion in ("leeren", "letzte-neu") else ""))
    return 0


def daempfen_an() -> bool:
    return player_sperre().with_name(DAEMPFEN).exists()


def daempfen_skript() -> Path:
    """werkzeuge/daempfen.py neben sprechen.sh, im Klon wie im Bundle der App."""
    return sprechen_sh().parent / "werkzeuge" / "daempfen.py"


def daempfen_modul():
    """daempfen.py, geladen erst im Befehl, damit kein Hook es lädt."""
    spec = importlib.util.spec_from_file_location("daempfen", daempfen_skript())
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def daempfung_lesen() -> int:
    """Stärke in Prozent aus DAEMPFUNG neben player.lock, nach denselben Regeln wie
    staerke_lesen in daempfen.py: ohne Datei oder ohne Zahl 50, über 100 gilt 100."""
    try:
        inhalt = player_sperre().with_name(DAEMPFUNG).read_text(encoding="utf-8",
                                                                errors="replace")
    except OSError:
        return DAEMPFUNG_VORGABE
    zeile = (inhalt.splitlines()[:1] or [""])[0].strip()
    if not zeile or zeile.strip("0123456789"):
        return DAEMPFUNG_VORGABE
    return min(int(zeile), 100)


def daempfen_befehl(argumente: list[str]) -> int:
    """daempfen [an|aus|wache|kurzbefehle] [--json]: andere Töne leiser, solange hier Stimmwerk
    klingt. an und aus schalten auf diesem Gerät (Datei DAEMPFEN neben player.lock), ohne Angabe
    nur lesen; mit --json als {"daempfen": true|false}. Dämpfen tut die Mac-App: Sie startet
    daempfen wache, solange der Schalter an ist, und legt den Tap an (Daempfer.swift); läuft
    SoundSource, dämpft die Wache über dessen Kurzbefehle. Ohne App wirkt der Schalter nicht.
    wache läuft, bis der Schalter fehlt oder SIGTERM kommt, Exit 3, wenn nach 40 s noch eine
    andere läuft. aus stellt in SoundSource gedämpfte Quellen zurück, wenn keine Wache läuft
    (sonst tut die es beim Beenden). kurzbefehle erzeugt die beiden Kurzbefehle, öffnet sie zum
    Import und ruft sie einmal auf, mit --json als {"kurzbefehle": true|false, "meldung": …};
    Exit 1, wenn das nicht gelang. Nur macOS: an, wache und kurzbefehle enden sonst mit Exit 1."""
    parser = argparse.ArgumentParser(prog="claude_sprechen.py daempfen",
                                     description="Andere Töne dämpfen, solange Stimmwerk spricht")
    parser.add_argument("schalter", nargs="?", choices=("an", "aus", "wache", "kurzbefehle"),
                        help="ohne Angabe nur lesen")
    parser.add_argument("--json", action="store_true", help="Ergebnis als JSON")
    args = parser.parse_args(argumente)
    if args.schalter in ("an", "wache", "kurzbefehle") and sys.platform != "darwin":
        log.error("Andere Töne dämpfen geht nur unter macOS")
        return 1
    if args.schalter in ("wache", "kurzbefehle"):
        try:
            modul = daempfen_modul()
        # Breit: ein fehlendes oder kaputtes daempfen.py soll melden, nicht mit Traceback enden
        except Exception as e:
            log.error("daempfen.py nicht ladbar: %s", e)
            return 1
        if args.schalter == "kurzbefehle":
            return _kurzbefehle_einrichten(modul, args.json)
        sperre = player_sperre()
        zustand = Path(os.environ.get("SPRECHDIENST_SOCKET") or DIENST_SOCKET)
        return modul.wache_laufen(sperre.parent, sperre, zustand.with_suffix(".zustand"))
    datei = player_sperre().with_name(DAEMPFEN)
    try:
        if args.schalter == "an":
            _ersetzen(datei, b"")
        elif args.schalter == "aus":
            datei.unlink(missing_ok=True)
    except OSError as e:
        log.error("Schalter des Dämpfens nicht schreibbar: %s", e)
        return 1
    if args.schalter == "aus" and sys.platform == "darwin":
        _soundsource_zurueckstellen()
    an = daempfen_an()
    print(json.dumps({"daempfen": an}) if args.json
          else f"Andere Töne dämpfen {'an' if an else 'aus'}")
    return 0


def _soundsource_ruht(modul) -> str:
    """Warum das Dämpfen über SoundSource ruht, als Satz; leer, wenn es dämpfen darf. Ein
    daempfen.py ohne live_aktivitaeten() kennt nur SOUNDSOURCE_DAEMPFT."""
    speicher = ("jeder Aufruf eines Kurzbefehls Speicher in einem Systemprozess belegt, den macOS "
                "nicht freigibt")
    weg = "Der Weg über die Kurzbefehle von SoundSource ruht"
    if not getattr(modul, "SOUNDSOURCE_DAEMPFT", True):
        return f"{weg} in dieser Fassung, weil {speicher}"
    live = getattr(modul, "live_aktivitaeten", None)
    zustand = live() if live is not None else False
    if zustand is None:
        return (f"{weg}, weil es auf diesem Mac keinen Schalter für Live-Aktivitäten von "
                "Kurzbefehlen gibt. Unter macOS 27 kann jeder Aufruf eines Kurzbefehls Speicher "
                "in einem Systemprozess belegen, den macOS nicht freigibt; abschalten lässt "
                "sich das erst ab macOS 27.3")
    if zustand:
        return (f"{weg}, solange Live-Aktivitäten für Kurzbefehle an sind, weil dann {speicher}. "
                f"Abhilfe: {modul.LIVE_HINWEIS}")
    return ""


def _kurzbefehle_einrichten(modul, als_json: bool) -> int:
    """daempfen kurzbefehle: einrichten() aus daempfen.py, nur mit laufendem SoundSource. Die
    signierten Dateien liegen nur bis zum Import unter dem Cache des Dienstes."""
    ruht = _soundsource_ruht(modul)
    if ruht:
        ok, meldung = False, f"{ruht}. Bis dahin richtet Stimmwerk die Kurzbefehle nicht ein"
    elif not modul.soundsource_laeuft():
        ok, meldung = False, ("SoundSource läuft nicht. Die Kurzbefehle bedienen SoundSource; "
                              "ohne SoundSource dämpft die App ohne sie")
    else:
        ordner = Path(os.environ.get("SPRECHDIENST_SOCKET") or DIENST_SOCKET).parent
        ok, meldung = modul.einrichten(modul.Kurzbefehle(), ordner / "kurzbefehle",
                                       melden=log.info)
    if als_json:
        print(json.dumps({"kurzbefehle": ok, "meldung": meldung}, ensure_ascii=False))
    else:
        print(meldung)
    return 0 if ok else 1


def _soundsource_zurueckstellen() -> None:
    """Nach daempfen aus: Quellen, die in SoundSource gedämpft sind, zurückstellen, aber nur,
    wenn keine Wache läuft (sonst tut die es beim Beenden) und SoundSource läuft. Meldet nur."""
    try:
        modul = daempfen_modul()
        ordner = player_sperre().parent
        if not modul.sicherung_lesen(ordner).get("gedaempft"):
            return
        laeuft, _ = modul.sperre_pruefen(ordner / modul.WACHE_SPERRE)
        if laeuft or not modul.soundsource_laeuft():
            return
        _, rest = modul.zurueckstellen(modul.Kurzbefehle(), ordner)
    # Breit: Das Ausschalten selbst ist schon geschehen und soll nicht mit Traceback enden
    except Exception as e:
        log.error("Zurückstellen in SoundSource ging nicht: %s", e)
        return
    if rest:
        log.info("%s Quelle(n) in SoundSource noch gedämpft, weil sie gerade nicht spielen; "
                 "daempfen aus stellt sie zurück, sobald sie wieder spielen", rest)


def daempfung_befehl(argumente: list[str]) -> int:
    """daempfung [PROZENT] [--json]: wie laut andere Töne bleiben, während Stimmwerk spricht,
    0 (stumm) bis 100 (unverändert), Vorgabe 50; Regler der App. Gilt nur, wenn daempfen an ist,
    und nur auf diesem Gerät. Gibt den Wert aus, mit --json als {"daempfung": N}; Exit 2 bei
    falschem Aufruf, 1, wenn die Datei nicht schreibbar ist."""
    parser = argparse.ArgumentParser(prog="claude_sprechen.py daempfung",
                                     description="Stärke des Dämpfens lesen oder setzen")
    parser.add_argument("prozent", nargs="?", help="0 bis 100; ohne Angabe nur lesen")
    parser.add_argument("--json", action="store_true", help="Ergebnis als JSON")
    args = parser.parse_args(argumente)
    if args.prozent is not None:
        wert = args.prozent.strip()
        wert = wert[:-1].strip() if wert.endswith("%") else wert
        if not wert or wert.strip("0123456789") or int(wert) > 100:
            parser.error(f"„{args.prozent}“ ist keine Zahl von 0 bis 100")
        try:
            _ersetzen(player_sperre().with_name(DAEMPFUNG), f"{int(wert)}\n".encode())
        except OSError as e:
            log.error("Stärke des Dämpfens nicht schreibbar: %s", e)
            return 1
    wert = daempfung_lesen()
    print(json.dumps({"daempfung": wert}) if args.json
          else f"Andere Töne beim Sprechen mit {wert} %")
    return 0


def feste_saetze() -> set[str]:
    """Die festen Sätze, mit denen der Hook Rückfragen, Freigaben, Abbrüche und eine Antwort ohne
    Marke ansagt. Nicht dabei: Sätze mit Uhrzeit, Frage oder Beschreibung."""
    zwecke = {*FREIGABE_ZWECK.values(), FREIGABE_MCP}
    return {*HINWEISE.values(), RUECKFRAGE, PLAN, ERSATZ, *ABBRUCH_SAETZE.values(),
            ABBRUCH_KONTO_SATZ, ABBRUCH_SONST, f"{FREIGABE}.",
            *(f"{FREIGABE} {zweck}." for zweck in zwecke)}


def freigabe_anfaenge() -> set[str]:
    """Der feste Anfang einer Freigabe, der vor einer Beschreibung steht (freigabe_satz)."""
    zwecke = {*FREIGABE_ZWECK.values(), FREIGABE_MCP}
    return {f"{FREIGABE}:", *(f"{FREIGABE} {zweck}:" for zweck in zwecke)}


def fester_teil(text: str) -> str:
    """Der feste Teil eines Auftrags für den Vorrat des Dienstes (sprechdienst.py --fest): ein
    fester Satz am Ende oder der feste Anfang einer Freigabe vor ihrer Beschreibung; leer ohne.
    Der Dienst teilt an der letzten Fundstelle, eine zitierte Ansage in der Marke davor stört
    also nicht."""
    treffer = [s for s in feste_saetze() if text == s or text.endswith(f" {s}")]
    treffer += [a for a in freigabe_anfaenge()
                if text.startswith(f"{a} ") or f" {a} " in text]
    return max(treffer, key=len, default="")


def nur_ansage(text: str) -> bool:
    """Ob ein Text aus dem Verlauf nur eine feste Ansage ist (Rückfrage, Plan, Freigabe, Abbruch).
    Sie steht dort, wenn ein anderes Gerät sie rechnen ließ oder Solo sie still hielt. Erkannt wird
    sie am Text, das gilt auch für ältere Einträge. Steht eine Antwort davor, zählt der Eintrag als
    Antwort, ebenso ERSATZ: Er steht für eine."""
    if text in feste_saetze():
        return text != ERSATZ
    anfaenge = (RUECKFRAGE, FRAGE_GANZ, FRAGE_THEMA, *freigabe_anfaenge(),
                *(f"{name} {LIMIT_ERREICHT}" for name in LIMIT_NAME.values()))
    return text.startswith(tuple(f"{a} " for a in anfaenge))


def ergebnis_optionen(ergebnis) -> list[str]:
    """Optionen für das sprechen.sh dieses Geräts, damit der Dienst die Ansage beendet, sobald das
    Ergebnis des Aufrufs im Transkript steht (sprechdienst.py --bis-ergebnis, ohne Kennung
    --kennung-aus); leer, wenn eine Angabe fehlt oder nicht passt. ergebnis kommt aus
    ergebnis_der_frage, ergebnis_der_freigabe oder ergebnis_spaeter, in abspielen als JSON."""
    if not isinstance(ergebnis, dict):
        return []
    kennung, datei = ergebnis.get("id"), ergebnis.get("datei")
    spaeter = ergebnis.get("spaeter")
    if not (isinstance(datei, str) and os.path.isabs(datei)):
        return []
    if isinstance(kennung, str) and AUFRUF_KENNUNG.fullmatch(kennung):
        woher = ["--bis-ergebnis", kennung]
    elif kennung is None and isinstance(spaeter, str) and os.path.isabs(spaeter):
        woher = ["--kennung-aus", spaeter]
    else:
        return []
    ab = ergebnis.get("ab")
    return [*woher, "--transkript", datei,
            *(["--nur-erfolg"] if ergebnis.get("nur_erfolg") is True else []),
            *(["--ergebnis-ab", str(ab)] if type(ab) is int and ab > 0 else [])]


def ergebnis_der_frage(eingabe: dict) -> dict:
    """Für frage: woran der Dienst erkennt, dass die Rückfrage beantwortet ist. Ein Plan zählt nur
    mit Erfolg: T3 Code beendet ExitPlanMode sofort mit einem Fehler („The client captured your
    proposed plan“, gemessen 23.12.2026), lange vor der Entscheidung."""
    if not ERGEBNIS_BEOBACHTEN:
        return {}
    return {"id": eingabe.get("tool_use_id"), "datei": eingabe.get("transcript_path"),
            "nur_erfolg": eingabe.get("tool_name") == "ExitPlanMode"}


def sprechen_lassen(eingabe: dict, text: str, marke: str = "", vorrang: bool = False,
                    antwort: str = "", abloesen: int = 0, wunsch: str = "",
                    zwischen: int = 0, ergebnis: dict | None = None,
                    subagent: bool = False) -> None:
    """Text mit Stimme, Sitzung und Ansage an den Dienst. marke ist der Teil des Textes, der aus
    einer Sprechmarke stammt; nur er kommt in den Verlauf, feste Sätze nicht, außer dem
    Ersatzsatz des Stop-Zweigs. antwort ist dort die ganze Antwort für nochmal --ganz.
    abloesen, zwischen (Start des Hooks in Epoch-ms), ergebnis und subagent siehe vertonen. wunsch
    ist die Stimme aus der Marke (projekt_stimme).
    Jede Ansage trägt ihr Projekt als HERKUNFT_VARIABLE. Bleibt sie wegen Solo still und rechnet
    dieses Gerät selbst, kommt sie gar nicht zum Dienst; im Verlauf steht dann die Marke oder,
    ohne Marke, der feste Satz, mit STILL_SOLO: Er ist der einzige Hinweis, dass ein stilles
    Projekt wartet. Die Marke zuerst, damit verlauf_ergaenzen sie dort findet."""
    sitzung = str(eingabe.get("session_id") or "")
    name = ansage(eingabe) if sitzung and os.environ.get("SPRECHEN_ANSAGE") != "0" else ""
    stimme = projekt_stimme(eingabe, wunsch)
    herkunft = projekt(eingabe)
    if herkunft:
        os.environ[HERKUNFT_VARIABLE] = herkunft
    if herkunft and not os.environ.get("SPRECHEN_ENTFERNT") and solo_schweigt(herkunft):
        verlauf_merken(eingabe, marke or text, stimme, still=STILL_SOLO, antwort=antwort,
                       zwischen=zwischen > 0)
        log.info("Projekt %s ist nicht im Solo, die Ansage bleibt still", herkunft)
        return
    kennung = (verlauf_merken(eingabe, marke, stimme, antwort=antwort, zwischen=zwischen > 0)
               if marke else "")
    vertonen(text, stimme, sitzung, name, kennung, vorrang, fester_teil(text), abloesen, zwischen,
             ergebnis, subagent)


def _sprech_optionen(stimme: str, quelle: str, name: str = "") -> list[str]:
    """Optionen für sprechen.sh, die jede Ansage trägt: Stimme, Tempo und Lautstärke wie
    eingestellt, dazu die Quelle und mit ihr die Ansage name."""
    return ["-v", stimme,
            "-t", os.environ.get("SPRECHEN_TEMPO", TEMPO),
            "--lauter", os.environ.get("SPRECHEN_LAUTER", LAUTER),
            *(["--quelle", quelle] if quelle else []),
            *(["--ansage", name] if name and quelle else [])]


def vertonen(text: str, stimme: str, quelle: str, name: str = "", kennung: str = "",
             vorrang: bool = False, fest: str = "", abloesen: int = 0,
             zwischen: int = 0, ergebnis: dict | None = None, subagent: bool = False) -> int:
    """Text an den Dienst, über Gerätewahl oder Fernbetrieb in einem Hintergrundprozess, sonst
    direkt. kennung nennt den Eintrag im Verlauf, den eine stille Antwort vermerkt. vorrang gilt
    nur, wo dieses Gerät seinen eigenen Dienst spielen lässt: Im Weg über --liefern ordnen die
    Sperren am Player die Reihenfolge, und ein älteres sprechen.sh auf dem rechnenden Rechner
    bräche an der Option ab. fest (der feste Teil für den Vorrat) geht nur an das sprechen.sh
    dieses Geräts, aus demselben Grund nie über ssh. abloesen (Start des Hooks in Epoch-ms, 0
    ohne) lässt den Dienst ältere Rückfragen und Freigaben derselben Sitzung beenden
    (sprechdienst.py --abloesen); ebenfalls nur an das sprechen.sh dieses Geräts, ebenso zwischen
    (Start des Hooks in Epoch-ms, 0 ohne), das den Auftrag als Zwischensatz ausweist, und ergebnis,
    mit dem der Dienst die Ansage beendet, sobald die Antwort da ist (ergebnis_optionen). subagent
    kennzeichnet die Freigabe eines Subagenten: Geht der Hauptfaden weiter, bleibt sie (--subagent).
    Exit-Code: 0 übergeben oder still, sonst 1. Der Grund steht dann auch in wiedergabe.log, denn
    die stderr eines Hooks, der im Hintergrund läuft, zeigt Claude Code nicht."""
    def gescheitert(grund: str) -> None:
        log.error("%s", grund)
        protokollieren(f"Antwort ohne Ton, {grund}")

    if WINDOWS:
        fest = ""  # Der Dienst dort liefert nur, einen Vorrat hat er nicht
    sprechen = _sprech_optionen(stimme, quelle, name)
    if WINDOWS and not os.environ.get("SPRECHEN_ENTFERNT") and kern_python() is None:
        gescheitert(OHNE_RECHNER_WINDOWS)
        return 1
    if os.environ.get("SPRECHEN_ENTFERNT") or geraete() or WINDOWS:
        # Unter Windows auch ohne Fernbetrieb: Der Dienst dort liefert nur, gespielt wird im
        # Hintergrundprozess mit ffplay wie im Fernbetrieb
        try:
            wiedergabe_starten(sprechen, text, quelle, kennung, vorrang, fest, abloesen, zwischen,
                               ergebnis, subagent)
        except OSError as e:
            gescheitert(f"Wiedergabe nicht startbar: {e}")
            return 1
        return 0
    if stumm_seit() is not None:
        log.info("stumm geschaltet, die Antwort bleibt still")
        verlauf_still(kennung, STILL_STUMM)
        return 0
    if _UHR is not None:
        _UHR.marke("vor_popen")
    rc = aufrufen([*sprechen, *(["--vorrang"] if vorrang else []),
                   *(["--abloesen", str(abloesen)] if abloesen > 0 and quelle else []),
                   *(["--subagent"] if subagent else []),
                   *(["--zwischen", str(zwischen)] if zwischen > 0 and quelle else []),
                   *_kennung_option(kennung),
                   *ergebnis_optionen(ergebnis),
                   *(["--fest", fest] if fest else []), "-"], text, gescheitert)
    if _UHR is not None and rc in (0, STUMM_PROJEKT_RC, SOLO_RC):
        _UHR.marke("uebergabe")  # ohne sie keine Zeile Kette
    if rc in (STUMM_PROJEKT_RC, SOLO_RC):
        _projekt_still_vermerken(kennung, rc)
        return 0
    return 0 if rc == 0 else 1


# --- Verlauf -----------------------------------------------------------------------------

def verlauf_ordner() -> Path:
    """VERLAUF_ORDNER unter HOME, bei jedem Aufruf neu: Tests mit eigenem HOME treffen so nie
    den echten Verlauf."""
    return Path.home() / VERLAUF_ORDNER


def _verlauf_schreiben(pfad: Path, eintrag: dict) -> None:
    """Eintrag mit Rechten 600 unter einem Zwischennamen schreiben, dann ersetzen: Wer liest,
    sieht nie eine halbe Datei."""
    neu = pfad.with_name(f"{pfad.name}.{os.getpid()}")
    with open(neu, "w", encoding="utf-8") as datei:
        os.chmod(neu, 0o600)
        json.dump(eintrag, datei, ensure_ascii=False)
    os.replace(neu, pfad)


def _verlauf_aufraeumen(ordner: Path) -> None:
    """Dateien älter als VERLAUF_ALTER löschen, dazu die ältesten über VERLAUF_MAX hinaus. Die
    Kennung beginnt mit der Zeit in Nanosekunden, nach Namen sortiert ist das die Zeitfolge."""
    grenze = time.time() - VERLAUF_ALTER
    bleiben = []
    for datei in ordner.iterdir():
        try:
            if datei.stat().st_mtime < grenze:
                datei.unlink()
            elif datei.name.endswith(".json"):
                bleiben.append(datei)
        except OSError:
            pass  # eine zweite Sitzung räumt gerade dieselbe Datei weg
    for datei in sorted(bleiben)[:max(0, len(bleiben) - VERLAUF_MAX + 1)]:
        datei.unlink(missing_ok=True)


def verlauf_merken(eingabe: dict, text: str, stimme: str, projekt_name: str | None = None,
                   still: str = "", *, antwort: str = "", zwischen: bool = False) -> str:
    """Text einer Sprechmarke in den Verlauf, bevor ein Gerät gewählt wird: So steht dort auch,
    was still blieb. Gibt die Kennung zurück, leer, wenn nichts geschrieben wurde. Ein Fehler
    hält die Antwort nicht auf. projekt_name ersetzt das Projekt aus der Eingabe; so ruft es
    sprechdienst.py für Aufträge anderer Geräte auf (fremden_auftrag_merken), mit Positionen,
    deshalb steht antwort nur als Schlüsselwort dahinter. still vermerkt gleich, dass die
    Antwort still bleibt (STILL_PROJEKT). antwort ist die ganze Antwort (nur aus dem
    Stop-Zweig), ungefiltert wie im Transkript; hoerbar filtert beim Vorlesen je Absatz. zwischen
    kennzeichnet einen Zwischensatz, damit nochmal --ganz ohne N ihn übergeht."""
    kennung = f"{time.time_ns()}-{os.getpid()}"
    name = projekt(eingabe) if projekt_name is None else projekt_name
    eintrag = {"zeit": time.time(), "projekt": name, "stimme": stimme,
               "quelle": str(eingabe.get("session_id") or ""), "text": text, "still": still}
    if antwort:
        eintrag["antwort"] = antwort[:ANTWORT_MAX]
    if zwischen:
        eintrag["zwischen"] = True
    ordner = verlauf_ordner()
    try:
        ordner.mkdir(parents=True, exist_ok=True)
        os.chmod(ordner, 0o700)
        _verlauf_aufraeumen(ordner)
        _verlauf_schreiben(ordner / f"{kennung}.json", eintrag)
    except OSError as e:
        log.error("Verlauf nicht geschrieben: %s", e)
        return ""
    return kennung


def verlauf_still(kennung: str, grund: str) -> None:
    """Vermerkt im Eintrag, dass die Antwort still blieb (STILL_STUMM, STILL_KEIN_GERAET)."""
    if not kennung:
        return
    pfad = verlauf_ordner() / f"{kennung}.json"
    try:
        eintrag = json.loads(pfad.read_text(encoding="utf-8"))
        if isinstance(eintrag, dict):
            eintrag["still"] = grund
            _verlauf_schreiben(pfad, eintrag)
    except FileNotFoundError:
        pass  # inzwischen gelöscht
    except (OSError, ValueError) as e:
        log.error("Verlauf nicht ergänzt: %s", e)


def verlauf_ergaenzen(sitzung: str, marke: str, antwort: str) -> None:
    """Trägt die ganze Antwort in den Eintrag nach, den Notification, frage oder freigabe für
    dieselbe Marke schrieben: Klang die Marke schon vor der Rückfrage, schreibt der Stop-Zweig
    keinen eigenen Eintrag. Der neueste Eintrag der Sitzung mit diesem Text, höchstens einen
    Tag alt; sonst nichts."""
    if not (sitzung and marke and antwort):
        return
    grenze = time.time() - 24 * 3600
    try:
        eintraege = verlauf_lesen()
    except OSError as e:
        log.error("Verlauf nicht lesbar: %s", e)
        return
    for eintrag in eintraege:
        if eintrag["zeit"] < grenze:
            return
        if eintrag.get("quelle") == sitzung and eintrag.get("text") == marke:
            kennung = eintrag.pop("kennung")
            eintrag["antwort"] = antwort[:ANTWORT_MAX]
            try:
                _verlauf_schreiben(verlauf_ordner() / f"{kennung}.json", eintrag)
            except OSError as e:
                log.error("Verlauf nicht ergänzt: %s", e)
            return


def _ganz_pfad(sitzung: str) -> Path:
    return zustand_ordner() / GANZ_ORDNER / _kennung(sitzung)


def ganz_merken(sitzung: str) -> None:
    """Für den Prompt-Hook: Dieser Zug antwortet auf /sprechen ganz (ganz_einloesen)."""
    if not sitzung:
        return
    ziel = _ganz_pfad(sitzung)
    try:
        ziel.parent.mkdir(parents=True, exist_ok=True)
        _alte_wegraeumen(ziel.parent)
        ziel.write_text(f"{time.time():.3f}\n", encoding="utf-8")
    except OSError as e:
        log.error("/sprechen ganz nicht festgehalten: %s", e)


def ganz_vergessen(sitzung: str) -> None:
    """Für den Prompt-Hook: Eine neue Eingabe beginnt einen neuen Zug."""
    if not sitzung:
        return
    try:
        _ganz_pfad(sitzung).unlink(missing_ok=True)
    except OSError as e:
        log.error("/sprechen ganz nicht vergessen: %s", e)


def ganz_sperre(prompt: str, sitzung: str, eingabe: dict) -> str:
    """Satz, mit dem der Prompt-Hook /sprechen ganz abfängt, statt Claude einen Zug schreiben zu
    lassen, den niemand hört; leer, wenn die Eingabe an Claude geht. Der Modus kommt wie im
    Stop-Zweig aus modus_lesen: Ohne Datei spricht der Stop-Hook jede Marke."""
    if prompt.lstrip().startswith("$"):
        # Codex lädt sprechen.md nicht als Command und kennt den Abschnitt „Bei ganz“ nicht
        return ("Gesprächsmodus: In Codex gibt es /sprechen ganz noch nicht, im Terminal liest "
                "nochmal --ganz die Antwort vor.")
    modus = modus_lesen(sitzung)
    if modus == "aus":
        return "Gesprächsmodus: Er ist in dieser Sitzung aus, /sprechen schaltet ihn ein."
    if modus == "datei":
        return ("Gesprächsmodus: Im Datei-Modus gibt es /sprechen ganz nicht, im Terminal liest "
                "nochmal --ganz die Antwort vor.")
    if stumm_seit() is not None:
        return "Gesprächsmodus: Dieses Gerät ist stumm geschaltet, /sprechen laut hebt es auf."
    name = projekt(eingabe)
    if name and not os.environ.get("SPRECHEN_ENTFERNT"):
        bis = projekt_stumm_bis(name)
        if bis is not None:
            return (f"Gesprächsmodus: Dieses Projekt ist stumm bis "
                    f"{time.strftime('%H:%M', time.localtime(bis))}, /sprechen laut projekt hebt "
                    "es auf.")
    hinweis_solo = solo_hinweis(name) if name else ""
    if hinweis_solo:
        return "Gesprächsmodus: Die Antwort bleibt still." + hinweis_solo
    return ""


def ganz_einloesen(sitzung: str) -> bool:
    """Für den Stop-Zweig: Ob dieser Zug auf /sprechen ganz antwortete; der Vermerk ist danach
    weg."""
    if not sitzung:
        return False
    try:
        _ganz_pfad(sitzung).unlink()
    except FileNotFoundError:
        return False
    except OSError as e:
        log.error("/sprechen ganz nicht lesbar: %s", e)
        return False
    return True


def verlauf_lesen() -> list[dict]:
    """Alle Einträge, neueste zuerst, je mit kennung. Fehlt der Ordner, ist die Liste leer; ist
    er nicht lesbar, OSError. Eine Datei, die beim Lesen verschwindet oder kaputt ist, fehlt."""
    ordner = verlauf_ordner()
    try:
        namen = os.listdir(ordner)
    except FileNotFoundError:
        return []
    eintraege = []
    for name in namen:
        kennung = name[:-5]
        if not name.endswith(".json") or not VERLAUF_KENNUNG.match(kennung):
            continue
        try:
            eintrag = json.loads((ordner / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(eintrag, dict) or not isinstance(eintrag.get("text"), str):
            continue
        zeit = eintrag.get("zeit")
        eintrag["zeit"] = float(zeit) if isinstance(zeit, (int, float)) else 0.0
        eintrag["kennung"] = kennung
        eintraege.append(eintrag)
    eintraege.sort(key=lambda e: (e["zeit"], e["kennung"]), reverse=True)
    return eintraege


def _wann(zeit: float, jetzt: float) -> str:
    """Uhrzeit, wenn der Eintrag von heute ist, sonst mit Tag und Monat."""
    t = time.localtime(zeit)
    if t[:3] == time.localtime(jetzt)[:3]:
        return time.strftime("%H:%M", t)
    return time.strftime("%d.%m. %H:%M", t)


def _anfang(text: str) -> str:
    """Anfang des Textes für Menü und Liste, gekürzt an einer Wortgrenze."""
    text = " ".join(text.split())
    if len(text) <= VERLAUF_ANFANG:
        return text
    schnitt = text.rfind(" ", 0, VERLAUF_ANFANG)
    if schnitt < VERLAUF_ANFANG // 2:
        schnitt = VERLAUF_ANFANG
    return text[:schnitt].rstrip(" ,;:-") + " …"


# --- Ganze Antwort zum Hören (hoerbar) ---------------------------------------------------
# Markdown ohne Parser, nur Standardbibliothek, ab Python 3.9. Erst Codeblöcke und Inline-Code
# beiseitelegen, dann die übrigen Regeln, damit Sternchen und Unterstriche in Code nicht als
# Hervorhebung gelten (Reihenfolge wie strip_markdown von Pipecat). Nicht hoerfassung.py: Dessen
# speakable() steht beim Import auf Piper und machte aus „Code“ „Kohd“, aus „Art. Danach“
# „Artikel Danach“ und aus Pfaden „oder“-Ketten (gemessen 05.12.2026)
_CODEBLOCK = re.compile(r"^[ \t]*(`{3,}|~{3,}).*?(?:^[ \t]*\1[ \t]*$|\Z)", re.M | re.S)
_INLINE_CODE = re.compile(r"`([^`\n]+)`")
_PLATZ = "\x01"  # umschließt die Nummer eines beiseitegelegten Inline-Codes
# Ein Wort in eckigen Klammern spielt der Dienst in einer Sprechmarke als Laut der Stimme, etwa
# [lachen] (werkzeuge/laute.py). In einer ganzen Antwort und in einer Rückfrage ist es Text, dort
# fallen nur die Klammern weg, sonst fehlte das Wort
_KLAMMERWORT = re.compile(r"\[([^\W\d_]{2,30})\]")
_CODE_ZEILE = "\x00"  # eine Zeile, die für einen Codeblock steht
# Maskierte Zeichen (\* \_ \|) bis zum Schluss als Zeichen aus dem privaten Bereich, damit sie
# weder Hervorhebung noch Tabellenzelle werden
_MASKIERT = {"*": "", "_": "", "|": ""}
_TABELLE_TRENNER = re.compile(r"^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$")
_LISTENPUNKT = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(?:\[([ xX])\]\s+)?(.*)$")
_UEBERSCHRIFT = re.compile(r"^\s*#{1,6}\s+(.*?)\s*#*\s*$")
_LINIE = re.compile(r"^\s*([-*_])(\s*\1){2,}\s*$")
# Emoji und Bildzeichen, die nichts sagen; ✅, ❌ und ⚠ in Tabellen sagen ja, nein, Achtung
_EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿⬀-⯿️‍]")
_ZELLE_ZEICHEN = (("✅", "ja"), ("✔️", "ja"), ("✔", "ja"), ("❌", "nein"), ("✖", "nein"),
                  ("⚠️", "Achtung"), ("⚠", "Achtung"))
# Abkürzungen, deren Punkte sonst als Satzende gälten; usw. und etc. stehen oft am Satzende
_ABKUERZUNGEN = (
    (r"\bz\.\s?B\.", "zum Beispiel"), (r"\bd\.\s?h\.", "das heißt"),
    (r"\bu\.\s?a\.", "unter anderem"), (r"\bbzw\.", "beziehungsweise"),
    (r"\bggf\.", "gegebenenfalls"), (r"\bca\.", "circa"), (r"\bvgl\.", "vergleiche"),
    (r"\binkl\.", "inklusive"),
)
_ABKUERZUNGEN_SATZENDE = ((r"\busw\.", "und so weiter"), (r"\betc\.", "et cetera"))
_ZAHLWORT = {1: "eine", 2: "zwei", 3: "drei", 4: "vier", 5: "fünf", 6: "sechs"}


def _inline_code(code: str) -> str:
    """Inline-Code zum Hören: Wörter bleiben, von Pfad und Datei:Zeile der letzte Teil ohne Zeile
    und Endung, Unterstrich und Bindestrich als Leerzeichen; Befehle, Hashes und alles mit
    Sonderzeichen entfällt."""
    code = code.strip()
    if re.fullmatch(r"[0-9a-f]{7,}", code):
        return ""
    if re.search(r"\s", code) and re.search(r"(^|\s)--?\w|[|=$<>&;]", code):
        return ""
    # Datei:Zeile nur nach einer Endung, sonst träfe es Uhrzeiten wie 17:30
    code = re.sub(r"(\.[A-Za-z]{1,6}):\d+(?:-\d+)?$", r"\1", code)
    if "/" in code:
        teile = [t for t in code.split("/") if t]
        code = teile[-1] if teile else ""
    code = code.strip("~.-_")
    code = re.sub(r"\(\)$", "", code)
    code = re.sub(r"(?<=[A-Za-z0-9])\.[A-Za-z]{1,6}$", "", code)
    code = re.sub(r"(?<=\w)[_-]+(?=\w)", " ", code)
    if re.search(r"[^\w\s.,:äöüÄÖÜß]", code):
        return ""
    return code.strip(" _")


def _ohne_markup(zeile: str, codes: list[str]) -> str:
    """Hervorhebung, Links, Bilder, Fußnoten und HTML aus einer Zeile; Inline-Code zurück."""
    t = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", zeile)
    t = re.sub(r"<https?://[^>]*>", "", t)
    t = re.sub(r"https?://\S+", "", t)
    t = re.sub(r"\[\^[^\]]+\]", "", t)
    t = re.sub(r"<br\s*/?>", ", ", t, flags=re.I)
    t = re.sub(r"</?[A-Za-z][^>]*>", "", t)
    t = re.sub(r"\*\*(.+?)\*\*|__(.+?)__", lambda m: m.group(1) or m.group(2), t)
    t = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"\1", t)
    t = re.sub(r"(?<![\w_])_(?!\s)(.+?)(?<!\s)_(?![\w_])", r"\1", t)
    t = re.sub(r"~~(.+?)~~", r"\1", t)
    t = t.replace("→", ",").replace("⇒", ",")
    t = re.sub(rf"{_PLATZ}(\d+){_PLATZ}", lambda m: _inline_code(codes[int(m.group(1))]), t)
    t = re.sub(r"\(\s*\)", "", t)
    # Fiel der Code vor „-Ordner“ weg, bleibt „Ordner“
    t = re.sub(r"(?<![\w-])-(?=[^\W\d_])", "", t)
    t = re.sub(r"\s+([,.;:!?])", r"\1", t)
    for zeichen, ersatz in _MASKIERT.items():
        t = t.replace(ersatz, zeichen)
    return " ".join(_KLAMMERWORT.sub(r"\1", t).split())


def _code_zur_pruefung(code: str) -> str:
    """Der Teil eines Inline-Codes, den _inline_code spricht, aber wörtlich: Es macht aus `ghp_…`
    „ghp …“, und das erkennt GEHEIMNIS nicht mehr. Was es weglässt (Befehle, Hashes, Ordner eines
    Pfads), zählt nicht, sonst fiele jeder Absatz mit einem langen Pfad oder Commit weg."""
    if not _inline_code(code):
        return ""
    return code if GEHEIMNIS.search(code) else code.rstrip("/").rsplit("/", 1)[-1]


def _zur_pruefung(text: str, codes: list[str]) -> str:
    """Text für geheimnis_verdacht: Inline-Code und maskierte Zeichen wieder eingesetzt."""
    text = re.sub(rf"{_PLATZ}(\d+){_PLATZ}",
                  lambda m: _code_zur_pruefung(codes[int(m.group(1))]), text)
    for zeichen, ersatz in _MASKIERT.items():
        text = text.replace(ersatz, zeichen)
    return text


def _satz(text: str) -> str:
    """Text mit Satzzeichen am Ende; leer bleibt leer. Ein Satzzeichen vor schließendem
    Anführungszeichen oder Klammer zählt."""
    text = text.strip(" ,;")
    kern = text.rstrip("“”\"'’»«)")
    if kern and kern[-1] not in ".!?:…":
        text += "."
    return text


def _tabelle(zeilen: list[str], codes: list[str]) -> str:
    """Tabelle als Sätze: je Zeile die erste Zelle als Bezeichnung, die übrigen als Kopf: Wert;
    bei zwei Spalten „Bezeichnung: Wert.“ Mehr als HOERBAR_TABELLE_MAX Zeilen nur genannt."""
    def zellen(zeile: str) -> list[str]:
        zeile = zeile.strip()
        if zeile.startswith("|"):
            zeile = zeile[1:]
        if zeile.endswith("|"):
            zeile = zeile[:-1]
        werte = []
        for zelle in zeile.split("|"):
            for zeichen, wort in _ZELLE_ZEICHEN:
                zelle = zelle.replace(zeichen, f" {wort} ")
            werte.append(_EMOJI.sub("", _ohne_markup(zelle, codes)).strip(" ,"))
        return werte

    kopf = zellen(zeilen[0])
    daten = [zellen(z) for z in zeilen[2:]]
    if len(daten) > HOERBAR_TABELLE_MAX:
        return HOERBAR_TABELLE_GROSS.format(len(daten))
    saetze = []
    for werte in daten:
        teile = [(kopf[i] if i < len(kopf) else "", w) for i, w in enumerate(werte) if w]
        if not teile:
            continue
        if len(werte) == 2 and werte[0] and werte[1]:
            saetze.append(_satz(f"{werte[0]}: {werte[1]}"))
            continue
        erste = werte[0] if werte and werte[0] else ""
        rest = [f"{k}: {w}" if k else w for k, w in (teile[1:] if erste else teile)]
        saetze.append(" ".join(_satz(t) for t in ([erste] if erste else []) + rest))
    return " ".join(saetze)


def _abkuerzungen(text: str) -> str:
    for muster, wort in _ABKUERZUNGEN:
        text = re.sub(muster, wort, text)
    for muster, wort in _ABKUERZUNGEN_SATZENDE:
        # Folgt ein neuer Satz oder das Ende, war der Punkt auch das Satzende
        text = re.sub(muster + r"(?=\s+[A-ZÄÖÜ]|\s*$)", wort + ".", text)
        text = re.sub(muster, wort, text)
    return text


def _kuerzen(bloecke: list[str]) -> list[str]:
    """Höchstens HOERBAR_WOERTER_MAX Wörter, an einer Satzgrenze; ab HOERBAR_DAUER_AB vorn die
    geschätzte Dauer."""
    woerter = sum(len(b.split()) for b in bloecke)
    if woerter > HOERBAR_WOERTER_MAX:
        gekuerzt, zahl = [], 0
        for block in bloecke:
            saetze = re.split(r"(?<=[.!?:])\s+", block)
            behalten = []
            for satz in saetze:
                if zahl + len(satz.split()) > HOERBAR_WOERTER_MAX:
                    break
                behalten.append(satz)
                zahl += len(satz.split())
            if behalten:
                gekuerzt.append(" ".join(behalten))
            if len(behalten) < len(saetze):
                break
        bloecke = [*gekuerzt, HOERBAR_REST]
        woerter = zahl
    if woerter >= HOERBAR_DAUER_AB:
        minuten = max(2, round(woerter / HOERBAR_WOERTER_JE_MINUTE))
        bloecke = [HOERBAR_DAUER.format(_ZAHLWORT.get(minuten, str(minuten))), *bloecke]
    return bloecke


def hoerbar(antwort: str) -> str:
    """Ganze Antwort (Markdown) zum Hören: ohne Sprechmarke und Codeblöcke, Tabellen und Listen
    als Sätze, Inline-Code nach _inline_code, Absätze mit Verdacht auf Zugangsdaten ausgelassen,
    höchstens HOERBAR_WOERTER_MAX Wörter. Absätze durch Leerzeilen getrennt, wie der Dienst
    sie liest (qwen.read_paragraphs)."""
    text = _CODEBLOCK.sub(f"\n\n{_CODE_ZEILE}\n\n", antwort.replace("\r\n", "\n"))
    codes: list[str] = []

    def beiseite(treffer: re.Match) -> str:
        codes.append(treffer.group(1))
        return f"{_PLATZ}{len(codes) - 1}{_PLATZ}"

    text = _INLINE_CODE.sub(beiseite, text)
    # Erst nach dem Code: Ein erwähntes `<!--` verschluckte sonst den Rest der Antwort. Ein
    # Kommentar reicht nie über den Anfang des nächsten, das erste <!-- ist dann nur Text
    text = re.sub(r"<!--(?:(?!<!--).)*?(?:-->|\Z)", "", text, flags=re.S)
    text = re.sub(r"\\([\\`*_{}\[\]()#+\-.!|>~])",
                  lambda m: _MASKIERT.get(m.group(1), m.group(1)), text)
    zeilen = text.split("\n")
    bloecke: list[str] = []
    absatz: list[str] = []
    liste: list[str] = []

    def aufnehmen(roh: str, gesprochen: str) -> None:
        """Hängt einen Block an, bei Verdacht auf Zugangsdaten nur den Hinweis. Geprüft wird
        beides: Der Satz hat aus einem Schlüssel schon Wörter gemacht, und im Markdown trennen
        Sternchen und Tabellenstriche den Namen vom Wert (**Passwort:** …)."""
        if geheimnis_verdacht(_zur_pruefung(roh, codes)) or geheimnis_verdacht(gesprochen):
            bloecke.append(HOERBAR_AUSGELASSEN)
        elif gesprochen:
            bloecke.append(gesprochen)

    def absatz_abschliessen() -> None:
        if absatz:
            roh = " ".join(absatz)
            aufnehmen(roh, _satz(_EMOJI.sub("", _ohne_markup(roh, codes))))
            absatz.clear()
        if liste:
            saetze = []
            for punkt in liste:
                treffer = _LISTENPUNKT.match(punkt)
                haken, inhalt = (treffer.group(1), treffer.group(2)) if treffer else (None, punkt)
                satz = _satz(_EMOJI.sub("", _ohne_markup(inhalt, codes)))
                if satz and haken is not None:
                    satz = ("erledigt: " if haken.strip() else "offen: ") + satz
                if satz:
                    saetze.append(satz)
            aufnehmen(" ".join(liste), " ".join(saetze))
            liste.clear()

    i = 0
    while i < len(zeilen):
        zeile = re.sub(r"^\s*(>\s?)+", "", zeilen[i])
        if zeile.strip() == _CODE_ZEILE:
            absatz_abschliessen()
            if not bloecke or bloecke[-1] != HOERBAR_CODEBLOCK:
                bloecke.append(HOERBAR_CODEBLOCK)
        elif (zeile.strip().startswith("|") and i + 1 < len(zeilen)
              and _TABELLE_TRENNER.match(zeilen[i + 1])):
            absatz_abschliessen()
            tabelle = [zeile, zeilen[i + 1]]
            i += 2
            while i < len(zeilen) and zeilen[i].strip().startswith("|"):
                tabelle.append(zeilen[i])
                i += 1
            aufnehmen("\n".join(tabelle), _tabelle(tabelle, codes))
            continue
        elif _UEBERSCHRIFT.match(zeile):
            absatz_abschliessen()
            titel = _UEBERSCHRIFT.match(zeile).group(1)
            aufnehmen(titel, _satz(_EMOJI.sub("", _ohne_markup(titel, codes))))
        elif _LINIE.match(zeile) or not zeile.strip():
            absatz_abschliessen()
        elif _LISTENPUNKT.match(zeile):
            if absatz:
                absatz_abschliessen()
            liste.append(zeile)
        elif liste:
            liste[-1] += " " + zeile.strip()  # Fortsetzung des Listenpunkts
        else:
            absatz.append(zeile.strip())
        i += 1
    absatz_abschliessen()
    bloecke = [_abkuerzungen(b) for b in bloecke]
    return "\n\n".join(_kuerzen(bloecke))


def verlauf_befehl(argumente: list[str]) -> int:
    """verlauf: Liste der gesprochenen Antworten, neueste zuerst; --loeschen löscht sie.
    Exit 0, 1 bei nicht lesbarem Verlauf, 2 bei falschem Aufruf. Mit --json immer eine Zeile
    mit ok und eintraege (oder geloescht), damit die App leer von kaputt unterscheidet."""
    parser = argparse.ArgumentParser(prog="claude_sprechen.py verlauf",
                                     description="Verlauf der gesprochenen Antworten")
    parser.add_argument("--json", action="store_true", help="Ergebnis als JSON")
    parser.add_argument("--anzahl", type=int, default=0, metavar="N",
                        help="nur die neuesten N Einträge (Standard: alle)")
    parser.add_argument("--loeschen", action="store_true", help="den ganzen Verlauf löschen")
    args = parser.parse_args(argumente)
    if args.anzahl < 0:
        parser.error("--anzahl muss 0 oder größer sein")

    def fehler(text: str) -> int:
        if args.json:
            print(json.dumps({"ok": False, "fehler": text}, ensure_ascii=False))
        log.error("%s", text)
        return 1

    ordner = verlauf_ordner()
    if args.loeschen:
        try:
            anzahl = sum(1 for n in os.listdir(ordner) if n.endswith(".json"))
            shutil.rmtree(ordner)
        except FileNotFoundError:
            anzahl = 0
        except OSError as e:
            return fehler(f"Verlauf nicht gelöscht: {e}")
        if args.json:
            print(json.dumps({"ok": True, "geloescht": anzahl}))
        else:
            print(f"{anzahl} Einträge gelöscht.")
        return 0
    try:
        eintraege = verlauf_lesen()
    except OSError as e:
        return fehler(f"Verlauf nicht lesbar: {e}")
    gezeigt = eintraege[:args.anzahl] if args.anzahl else eintraege
    jetzt = time.time()
    if args.json:
        print(json.dumps({"ok": True, "weitere": len(eintraege) - len(gezeigt), "eintraege": [
            {"kennung": e["kennung"], "wann": _wann(e["zeit"], jetzt),
             "projekt": str(e.get("projekt") or ""), "anfang": _anfang(e["text"]),
             "text": e["text"], "still": str(e.get("still") or ""),
             "ganz": bool(e.get("antwort"))} for e in gezeigt]},
            ensure_ascii=False))
        return 0
    if not gezeigt:
        print("Der Verlauf ist leer.")
        return 0
    breite = max(len(str(e.get("projekt") or "")) for e in gezeigt)
    for nummer, e in enumerate(gezeigt, 1):
        projekt_name = str(e.get("projekt") or "")
        still = "(nicht gespielt) " if e.get("still") else ""
        ganz = "+" if e.get("antwort") else " "
        print(f"{nummer:>3}{ganz} {_wann(e['zeit'], jetzt):>12}  "
              f"{projekt_name:<{breite}}  {still}{_anfang(e['text'])}")
    if any(e.get("antwort") for e in gezeigt):
        print("\n+ ganze Antwort im Verlauf, nochmal --ganz N liest sie vor")
    return 0


def _eintrag_stimme(eintrag: dict) -> str:
    """Stimme eines Eintrags; gibt es sie nicht mehr, die eingestellte."""
    standard = os.environ.get("SPRECHEN_STIMME", STIMME)
    stimme = str(eintrag.get("stimme") or standard)
    vorhanden = vorhandene_stimmen()
    return standard if vorhanden and stimme not in vorhanden else stimme


def verlauf_spielen(eintrag: dict, text: str | None = None) -> int:
    """Eintrag neu vertonen, über die Gerätewahl wie eine Antwort: Wer im Menü klickt, hat das
    Gerät gerade benutzt. Stimme aus dem Eintrag, Tempo und Lautstärke wie eingestellt, Quelle
    VERLAUF_QUELLE (Stoppwort und taste-stopp treffen sie), keine Ansage, kein neuer Eintrag.
    text ersetzt den Text des Eintrags (die ganze Antwort aus hoerbar)."""
    if stumm_seit() is not None:
        log.error("Dieses Gerät ist stumm geschaltet, /sprechen laut hebt es auf")
        return 1
    if dienst_pausiert():
        log.error("%s", IN_DER_PAUSE)
        return 1
    if (grund := kopfhoerer_fehlt()) is not None:
        log.error("%s", grund)
        return 1
    return vertonen(eintrag["text"] if text is None else text, _eintrag_stimme(eintrag),
                    VERLAUF_QUELLE)


def _verlauf_eintrag(eintraege: list[dict], nummer: int | None,
                     kennung: str | None) -> dict | None:
    """Eintrag mit dieser Kennung, sonst mit dieser Nummer (ab 1, neueste zuerst); None ohne."""
    if kennung is not None:
        return next((e for e in eintraege if e["kennung"] == kennung), None)
    return eintraege[nummer - 1] if nummer and nummer <= len(eintraege) else None


def _ohne_eintrag(eintraege: list[dict]) -> str:
    """Satz, wenn _verlauf_eintrag nichts fand."""
    return ("Diesen Eintrag gibt es im Verlauf nicht (mehr)" if eintraege
            else "Der Verlauf ist leer")


def nochmal_befehl(argumente: list[str]) -> int:
    """nochmal: ohne Argument die letzte Ausgabe dieses Geräts (letzte.pcm), mit N oder
    --kennung einen Eintrag des Verlaufs, neu vertont; mit --ganz die ganze Antwort des Eintrags
    (ohne N der neueste, der kein Zwischensatz ist), aufbereitet mit hoerbar. Exit 0, 1 Fehler,
    2 falscher Aufruf."""
    parser = argparse.ArgumentParser(prog="claude_sprechen.py nochmal",
                                     description="eine frühere Antwort noch einmal")
    gruppe = parser.add_mutually_exclusive_group()
    gruppe.add_argument("nummer", nargs="?", type=int,
                        help="Eintrag des Verlaufs, 1 ist der neueste")
    gruppe.add_argument("--kennung", help="Eintrag des Verlaufs mit dieser Kennung")
    parser.add_argument("--ganz", action="store_true",
                        help="die ganze Antwort statt der Sprechmarke, ohne Code, höchstens "
                             f"rund {HOERBAR_WOERTER_MAX} Wörter")
    args = parser.parse_args(argumente)
    neueste = args.nummer is None and args.kennung is None
    if neueste:
        if not args.ganz:
            return nochmal()
        args.nummer = 1
    if args.kennung is not None and not VERLAUF_KENNUNG.match(args.kennung):
        log.error("Keine gültige Kennung: %s", args.kennung)
        return 1
    if args.nummer is not None and args.nummer < 1:
        parser.error("die Nummer beginnt bei 1")
    try:
        eintraege = verlauf_lesen()
    except OSError as e:
        log.error("Verlauf nicht lesbar: %s", e)
        return 1
    if neueste:
        # Ohne Nummer die neueste Antwort, die zu hören war: kein Zwischensatz und nichts, was
        # wegen Solo still blieb (sonst träfe es meist ein anderes Projekt)
        eintraege = [e for e in eintraege
                     if not e.get("zwischen") and e.get("still") != STILL_SOLO]
    eintrag = _verlauf_eintrag(eintraege, args.nummer, args.kennung)
    if eintrag is None:
        log.error("%s", _ohne_eintrag(eintraege))
        return 1
    if not args.ganz:
        return verlauf_spielen(eintrag)
    antwort = eintrag.get("antwort")
    if not isinstance(antwort, str) or not antwort.strip():
        # Ältere Einträge, Aufträge anderer Geräte und der Zug von /sprechen ganz
        log.error("Für diesen Eintrag steht nur die Kurzfassung im Verlauf")
        return 1
    text = hoerbar(antwort)
    if not text.strip():
        log.error("In dieser Antwort steht nichts zum Vorlesen")
        return 1
    return verlauf_spielen(eintrag, text)


# --- Nachhören -----------------------------------------------------------------------------
# Spielt nach, was still blieb, weil niemand da oder das Gerät stumm war: je Sitzung nur die
# letzte Antwort, die älteste zuerst. Ein eigener Prozess wartet jede Antwort ab und bestimmt die
# Liste danach neu, denn inzwischen kommen Antworten dazu, und beantwortete Sitzungen fallen weg.

def _nachhoeren_pfad(name: str) -> Path:
    return player_sperre().with_name(name)


def nachhoeren_liste(jetzt: float | None = None) -> tuple[list[dict], int]:
    """Verpasste Antworten, älteste zuerst, und wie viele Sitzungen wegen eines stummen Projekts
    oder Solo ausgelassen sind. Eine Sitzung zählt, wenn ihr neuester Eintrag (ohne
    Zwischensätze) still blieb, höchstens NACHHOEREN_ALTER alt ist und dort seither keine Eingabe
    kam: Der Prompt-Hook löscht dann den Vermerk, den gesprochen_von liest. Ist der Verlauf nicht
    lesbar, OSError."""
    jetzt = time.time() if jetzt is None else jetzt
    stumme = projekte_stumm_lesen(jetzt)
    verpasst, ausgelassen, gesehen = [], 0, set()
    for eintrag in verlauf_lesen():
        if eintrag["zeit"] < jetzt - NACHHOEREN_ALTER:
            break
        sitzung = str(eintrag.get("quelle") or "")
        if eintrag.get("zwischen") or not sitzung or sitzung in gesehen:
            continue
        gesehen.add(sitzung)
        still = eintrag.get("still")
        if (still not in (*STILL_VERPASST, STILL_PROJEKT, STILL_SOLO)
                or not gesprochen_von(sitzung, eintrag["text"])):
            continue
        name = str(eintrag.get("projekt") or "")
        if (still not in STILL_VERPASST or projekt_schluessel(name) in stumme
                or solo_schweigt(name, jetzt)):
            ausgelassen += 1
        else:
            verpasst.append(eintrag)
    return verpasst[::-1], ausgelassen


def verlauf_stelle(eintrag: dict) -> tuple[float, str]:
    """Platz eines Eintrags in der Zeitfolge, wie verlauf_lesen sortiert."""
    return eintrag["zeit"], eintrag["kennung"]


def verlauf_ab(ab: tuple[float, str], bis: tuple[float, str],
               jetzt: float | None = None) -> tuple[list[dict], int]:
    """Antworten von ab bis bis (verlauf_stelle, beide eingeschlossen), älteste zuerst, auch schon
    gespielte, und wie viele wegen eines stummen Projekts oder Solo ausgelassen sind. Zwischensätze
    und feste Ansagen fehlen ohne Zählung. Verglichen werden Werte, deshalb darf der Eintrag an
    einer der beiden Stellen inzwischen gelöscht sein. Ist der Verlauf nicht lesbar, OSError."""
    jetzt = time.time() if jetzt is None else jetzt
    stumme = projekte_stumm_lesen(jetzt)
    antworten, ausgelassen = [], 0
    for eintrag in reversed(verlauf_lesen()):
        if (not ab <= verlauf_stelle(eintrag) <= bis or eintrag.get("zwischen")
                or nur_ansage(eintrag["text"])):
            continue
        name = str(eintrag.get("projekt") or "")
        if (eintrag.get("still") in (STILL_PROJEKT, STILL_SOLO)
                or projekt_schluessel(name) in stumme or solo_schweigt(name, jetzt)):
            ausgelassen += 1
        else:
            antworten.append(eintrag)
    return antworten, ausgelassen


def nachhoeren_beenden() -> None:
    """Für jeden Stopp, vor dem eigentlichen Stopp: Der laufende Prozess sieht die Marke und
    beendet sich samt seiner Ausgabe. Ohne je ein Nachhören gibt es nichts zu tun."""
    if not _nachhoeren_pfad(NACHHOEREN_SPERRE).exists():
        return
    try:
        _ersetzen(_nachhoeren_pfad(NACHHOEREN_STOPP), f"{time.time_ns()}\n".encode())
    except OSError as e:
        log.error("Nachhören nicht gestoppt: %s", e)


def _nachhoeren_gestoppt(beginn: int) -> bool:
    """Ob seit beginn (Nanosekunden) jemand gestoppt hat."""
    try:
        return int(_nachhoeren_pfad(NACHHOEREN_STOPP).read_text(encoding="utf-8")) >= beginn
    except FileNotFoundError:
        return False
    except (OSError, ValueError) as e:
        # Nicht lesbar heißt gestoppt: Ein Lauf, den niemand mehr anhalten kann, wäre schlimmer
        log.error("Stoppmarke nicht lesbar, das Nachhören endet: %s", e)
        return True


def _nachhoeren_laeuft() -> bool:
    try:
        with open(_nachhoeren_pfad(NACHHOEREN_SPERRE), "r+", encoding="utf-8") as sperre:
            _sperren(sperre, 0)
    except TimeoutError:
        return True
    except OSError:
        return False  # noch nie nachgehört
    return False


def _nachhoeren_vorspann(eintrag: dict, anzahl: int | None, verlauf: bool = False,
                         davor: str | None = None) -> str:
    """Was vor der Antwort klingt: vor der ersten die Anzahl, vor jeder ihr Projekt. Im Text
    statt als --ansage, denn die spricht der Dienst nur beim Wechsel der Quelle. verlauf: Die
    Antworten sind nicht verpasst, sondern ab einer Stelle im Verlauf gewählt. davor ist das
    Projekt der zuletzt gespielten; bleibt es gleich, entfällt der Satz dazu."""
    teile = []
    if anzahl == 1:
        teile.append(VERLAUF_AB_EINE if verlauf else NACHHOEREN_EINE)
    elif anzahl is not None:
        wort = _zahlwort(anzahl) if anzahl < 60 else str(anzahl)
        satz = VERLAUF_AB_MEHRERE if verlauf else NACHHOEREN_MEHRERE
        teile.append(satz.format(wort[:1].upper() + wort[1:]))
    projekt_name = str(eintrag.get("projekt") or "")
    name = projekt_anzeige(projekt_name)
    if name and projekt_name != davor:
        teile.append(NACHHOEREN_PROJEKT.format(name))
    return " ".join(teile)


def _nachhoeren_spielen(eintrag: dict, vorspann: str, beginn: int) -> str:
    """Einen Eintrag spielen und das Ende abwarten; liefert den Ausgang von abspielen. Kommt
    währenddessen ein Stopp, beendet es die Wiedergabe und den Auftrag im Dienst. Das Projekt geht
    als Merkmal mit, damit im Fernbetrieb auch der rechnende Rechner ein stummes auslässt."""
    umgebung = dict(os.environ)
    name = str(eintrag.get("projekt") or "")
    if name:
        umgebung[PROJEKT_VARIABLE] = umgebung[HERKUNFT_VARIABLE] = name
    text = f"{vorspann} {eintrag['text']}".strip()
    # Ohne Kennung: abspielen vermerkte sonst einen neuen Grund, und der Eintrag soll verpasst
    # bleiben, bis er wirklich klang
    auftrag = {"args": _sprech_optionen(_eintrag_stimme(eintrag), NACHHOEREN_QUELLE),
               "text": text, "quelle": NACHHOEREN_QUELLE, "warten": True}
    kind = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "abspielen"],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=umgebung,
                            **_hintergrund())
    frist = (time.monotonic() + OBERGRENZE_GRUND + OBERGRENZE_JE_ZEICHEN * len(text)
             + NACHHOEREN_RESERVE)
    with kind:
        try:
            kind.stdin.write(json.dumps(auftrag).encode())
            kind.stdin.close()
        except BrokenPipeError:
            pass  # der Prozess endete schon; dann fehlt unten seine Zeile
        while kind.poll() is None:
            gestoppt = _nachhoeren_gestoppt(beginn)
            if gestoppt or time.monotonic() > frist:
                if not gestoppt:
                    log.error("Nachhören: Wiedergabe endete nicht, abgebrochen")
                try:
                    _gruppe_beenden(kind.pid)
                except OSError:
                    pass  # gerade selbst zu Ende
                _warten(kind, 2)
                # Erst danach den Dienst: Sonst käme der Auftrag womöglich nach dem Stopp an
                ausgabe_stoppen(NACHHOEREN_QUELLE, ["--quelle", NACHHOEREN_QUELLE],
                                os.environ.get("SPRECHEN_ENTFERNT", ""))
                return "abgebrochen"
            time.sleep(NACHHOEREN_TAKT)
            if dienst_pausiert():
                frist += NACHHOEREN_TAKT
        try:
            return str(json.loads(kind.stdout.read())["ausgang"])
        except (ValueError, KeyError, TypeError):
            return "abgebrochen"


def _nachhoeren_lauf(beginn: int, ab: tuple[float, str] | None = None,
                     bis: tuple[float, str] | None = None) -> int:
    """Der Hintergrundprozess: spielt, bis nichts Verpasstes übrig ist, jemand stoppt oder eine
    Antwort nicht zu Ende klang. Nur was zu Ende klang, gilt danach als gehört. Mit ab und bis
    spielt er stattdessen alle Antworten dieses Abschnitts (verlauf_ab)."""
    art = "Nachhören" if ab is None else "Abspielen ab einer Stelle"  # fürs Protokoll
    with open(_nachhoeren_pfad(NACHHOEREN_SPERRE), "a", encoding="utf-8") as sperre:
        try:
            _sperren(sperre, 1)  # kurz hält sie auch, wer nur nachsieht (_nachhoeren_laeuft)
        except TimeoutError:
            log.info("Nachhören läuft schon")
            return 0
        # Gehört oder übergangen: Scheitert der Vermerk im Verlauf, klänge der Eintrag sonst endlos
        erledigt: set[str] = set()
        gespielt = 0
        davor = None  # Projekt der zuletzt gespielten; beim Nachhören nennt jede Antwort ihres
        while not _nachhoeren_gestoppt(beginn):
            liste = nachhoeren_liste()[0] if ab is None or bis is None else verlauf_ab(ab, bis)[0]
            offen = [e for e in liste if e["kennung"] not in erledigt]
            if not offen:
                log.info("%s fertig, %d Antwort(en) gespielt", art, gespielt)
                return 0
            eintrag = offen[0]
            vorspann = _nachhoeren_vorspann(eintrag, None if gespielt else len(offen),
                                            ab is not None, davor)
            ausgang = _nachhoeren_spielen(eintrag, vorspann, beginn)
            if ausgang == "gespielt":
                gespielt += 1
                if ab is not None:
                    davor = str(eintrag.get("projekt") or "")
                # Nur mit Vermerk: Schreiben setzt die Änderungszeit neu, nach der der Verlauf
                # aufräumt, und eine schon gehörte Antwort bliebe sonst länger liegen
                if eintrag.get("still"):
                    verlauf_still(eintrag["kennung"], "")
            elif ausgang != "projekt":
                log.info("%s endet nach %d Antwort(en): %s", art, gespielt, ausgang)
                return 0
            erledigt.add(eintrag["kennung"])
        log.info("%s gestoppt nach %d Antwort(en)", art, gespielt)
        return 0


def _nachhoeren_abschnitt(nummer: int | None, kennung: str | None
                          ) -> tuple[str, list[dict], int, list[str]]:
    """Was nachhoeren --ab spielt: Fehlersatz (sonst leer), Antworten, wie viele wegen eines
    stummen Projekts oder Solo ausbleiben, und die Grenzen als Argumente für den
    Hintergrundprozess. Er bekommt Zeit und Kennung statt der Nummer, denn die Nummern
    verschieben sich mit jeder neuen Antwort. OSError, wenn der Verlauf nicht lesbar ist."""
    eintraege = verlauf_lesen()
    gewaehlt = _verlauf_eintrag(eintraege, nummer, kennung)
    if gewaehlt is None:
        return _ohne_eintrag(eintraege), [], 0, []
    ab, bis = verlauf_stelle(gewaehlt), verlauf_stelle(eintraege[0])
    antworten, ausgelassen = verlauf_ab(ab, bis)
    return "", antworten, ausgelassen, [repr(ab[0]), ab[1], repr(bis[0]), bis[1]]


def nachhoeren_starten(nummer: int | None = None,
                       kennung: str | None = None) -> tuple[int, str]:
    """Nachhören im Hintergrund beginnen. Liefert Exit-Code und Satz für den Nutzer: 0 gestartet
    oder nichts verpasst, 1 geht gerade nicht. Mit nummer oder kennung spielt es alles ab diesem
    Eintrag des Verlaufs; ist dort nichts zu spielen, ist das 1, denn die Mac-App zeigt nur dann
    den Satz."""
    ab = nummer is not None or kennung is not None
    if stumm_seit() is not None:
        return 1, "Dieses Gerät ist stumm geschaltet, /sprechen laut hebt es auf"
    if dienst_pausiert():
        return 1, IN_DER_PAUSE
    if (grund := kopfhoerer_fehlt()) is not None:
        return 1, grund
    if _nachhoeren_laeuft():
        return 1, "Das Nachhören läuft schon, Stopp beendet es"
    grenzen: list[str] = []
    try:
        if ab:
            fehler, antworten, ausgelassen, grenzen = _nachhoeren_abschnitt(nummer, kennung)
            if fehler:
                return 1, fehler
        else:
            antworten, ausgelassen = nachhoeren_liste()
    except OSError as e:
        return 1, f"Verlauf nicht lesbar: {e}"
    rest = ""
    if ausgelassen:
        rest = (f" {ausgelassen}{' weitere' if antworten or not ab else ''} aus stillen Projekten "
                f"{'bleibt' if ausgelassen == 1 else 'bleiben'} aus.")
    if not antworten:
        return (1, "Ab dieser Stelle gibt es nichts zu spielen." + rest) if ab else (
            0, "Nichts verpasst." + rest)
    try:
        # Vor dem Start anlegen: Ohne die Datei schriebe ein Stopp keine Marke
        _nachhoeren_pfad(NACHHOEREN_SPERRE).parent.mkdir(parents=True, exist_ok=True)
        _nachhoeren_pfad(NACHHOEREN_SPERRE).touch()
        with open(wiedergabe_log(), "a", encoding="utf-8") as protokoll:
            subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "nachhoeren",
                              NACHHOEREN_LAUF, str(time.time_ns()), *grenzen],
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=protokoll,
                             **_hintergrund())
    except OSError as e:
        return 1, f"Nachhören nicht startbar: {e}"
    zahl = len(antworten)
    if ab:
        name = projekt_anzeige(str(antworten[0].get("projekt") or ""))
        return 0, (f"{zahl} {'Antwort' if zahl == 1 else 'Antworten'} ab "
                   f"{_wann(antworten[0]['zeit'], time.time())} Uhr"
                   f"{f' (Projekt {name})' if name else ''}, die älteste zuerst. "
                   "Stopp beendet das Abspielen." + rest)
    anzahl = "1 verpasste Antwort" if zahl == 1 else f"{zahl} verpasste Antworten"
    return 0, f"{anzahl}, die älteste zuerst. Stopp beendet das Nachhören." + rest


def nachhoeren_befehl(argumente: list[str]) -> int:
    """nachhoeren: verpasste Antworten spielen, kehrt sofort zurück; mit --json nur die Liste, mit
    --ab N oder --ab-kennung ID alle Antworten ab diesem Eintrag des Verlaufs. Exit 0, 1 wenn es
    nicht geht, der Verlauf nicht lesbar ist oder es ab der Stelle nichts zu spielen gibt, 2 bei
    falschem Aufruf. Mit --json immer eine Zeile mit ok, damit die App leer von kaputt
    unterscheidet."""
    if argumente[:1] == [NACHHOEREN_LAUF] and argumente[1:] and argumente[1].isdigit():
        grenzen = argumente[2:6]
        try:
            if len(grenzen) == 4:
                return _nachhoeren_lauf(int(argumente[1]), (float(grenzen[0]), grenzen[1]),
                                        (float(grenzen[2]), grenzen[3]))
            return _nachhoeren_lauf(int(argumente[1]))
        except OSError as e:
            log.error("Nachhören gescheitert: %s", e)
            return 1
    parser = argparse.ArgumentParser(prog="claude_sprechen.py nachhoeren",
                                     description="verpasste Antworten nachhören, je Sitzung die "
                                                 "letzte, die älteste zuerst")
    gruppe = parser.add_mutually_exclusive_group()
    gruppe.add_argument("--json", action="store_true",
                        help="nichts spielen, nur die Liste als JSON")
    gruppe.add_argument("--ab", type=int, metavar="N",
                        help="statt der verpassten alle Antworten ab Eintrag N des Verlaufs bis "
                             "zur neuesten, auch schon gehörte")
    gruppe.add_argument("--ab-kennung", metavar="ID", help="wie --ab, mit der Kennung")
    args = parser.parse_args(argumente)
    if args.ab is not None and args.ab < 1:
        parser.error("die Nummer beginnt bei 1")
    if not args.json:
        rc, satz = nachhoeren_starten(args.ab, args.ab_kennung)
        print(satz, file=sys.stderr if rc else sys.stdout)
        return rc
    try:
        verpasst, ausgelassen = nachhoeren_liste()
    except OSError as e:
        print(json.dumps({"ok": False, "fehler": f"Verlauf nicht lesbar: {e}"},
                         ensure_ascii=False))
        return 1
    jetzt = time.time()
    print(json.dumps({"ok": True, "ausgelassen": ausgelassen, "laeuft": _nachhoeren_laeuft(),
                      "eintraege": [
                          {"kennung": e["kennung"], "wann": _wann(e["zeit"], jetzt),
                           "projekt": str(e.get("projekt") or ""), "anfang": _anfang(e["text"]),
                           "still": e["still"]} for e in verpasst]}, ensure_ascii=False))
    return 0


def hinweis(eingabe: dict) -> str:
    """Satz für einen Notification-Hook; leer, wenn der Typ keinen hat oder der
    Gesprächsmodus der Sitzung nicht erkennbar an ist."""
    satz = HINWEISE.get(str(eingabe.get("notification_type") or ""), "")
    if not satz:
        return ""
    zustand = gespraechsmodus(eingabe)
    if zustand != "an":
        log.info("Hinweis %s ohne Ton: Gesprächsmodus %s", eingabe.get("notification_type"),
                 zustand or "nicht erkennbar")
        return ""
    if "AskUserQuestion" in str(eingabe.get("message") or ""):
        return RUECKFRAGE
    return satz


def geheimnis_verdacht(text: str) -> bool:
    """Ob der Text nach Zugangsdaten aussieht (GEHEIMNIS, LANGE_KETTE)."""
    if GEHEIMNIS.search(text):
        return True
    return any(re.search(r"[A-Z]", k) and re.search(r"[a-z]", k) and re.search(r"\d", k)
               for k in LANGE_KETTE.findall(text))


def _sprechbar(wert: object) -> str:
    """Text aus tool_input für die Stimme: ohne Backticks und Sternchen aus Markdown, Leerraum
    zusammengezogen und ohne die Klammern um [ein] Wort; leer, wenn es kein Text ist."""
    if not isinstance(wert, str):
        return ""
    return " ".join(_KLAMMERWORT.sub(r"\1", wert.replace("`", "").replace("*", "")).split())


def _mit_punkt(text: str) -> str:
    return text if text.endswith((".", "?", "!", ":")) else text + "."


def frage_satz(eingabe: dict) -> str:
    """Ansage für den PreToolUse-Hook: bei AskUserQuestion die erste Frage, wenn sie höchstens
    FRAGE_GANZ_MAX Zeichen hat, sonst ihr Thema (header) oder ohne Thema RUECKFRAGE; danach die
    nummerierten Optionen, damit man mit der Zifferntaste antworten kann. Bei ExitPlanMode PLAN.
    Zu lang, ohne Frage oder mit Verdacht auf Zugangsdaten: RUECKFRAGE allein. Leer bei einem
    anderen Werkzeug."""
    werkzeug = str(eingabe.get("tool_name") or "")
    if werkzeug == "ExitPlanMode":
        return PLAN
    if werkzeug != "AskUserQuestion":
        return ""
    werte = eingabe.get("tool_input")
    fragen = werte.get("questions") if isinstance(werte, dict) else None
    erste = fragen[0] if isinstance(fragen, list) and fragen else None
    frage = _sprechbar(erste.get("question")) if isinstance(erste, dict) else ""
    frage = AUSWAHL_KENNZEICHEN.sub("", frage)
    if not frage:
        return RUECKFRAGE
    optionen = erste.get("options")
    optionen = optionen if isinstance(optionen, list) else []
    namen = [EMPFOHLEN.sub(", empfohlen", _sprechbar(o.get("label")))
             for o in optionen if isinstance(o, dict)]
    lesbar = bool(namen) and len(namen) <= len(ORDNUNGSZAHLEN) and all(namen)
    if len(frage) <= FRAGE_GANZ_MAX:
        teile = [f"{FRAGE_GANZ} {_mit_punkt(frage)}"]
    else:
        thema = _sprechbar(erste.get("header")).rstrip(".:")
        if not thema and not lesbar:
            return RUECKFRAGE
        teile = [f"{FRAGE_THEMA} {thema}." if thema else RUECKFRAGE]
    if lesbar:
        teile += [f"{ORDNUNGSZAHLEN[i]}: {_mit_punkt(n)}" for i, n in enumerate(namen)]
    else:
        teile.append("Die Optionen stehen im Fenster.")
    if erste.get("multiSelect") is True:
        teile.append("Mehrere sind möglich.")
    weitere = WEITERE_FRAGEN.get(len(fragen) - 1, "")
    if weitere:
        teile.append(weitere)
    satz = " ".join(teile)
    if len(satz) > FRAGE_MAX:
        log.info("Rückfrage zu lang für die Ansage (%d Zeichen)", len(satz))
        return RUECKFRAGE
    if geheimnis_verdacht(satz):
        protokollieren("Rückfrage mit Verdacht auf Zugangsdaten, fester Satz gesprochen")
        return RUECKFRAGE
    return satz


def freigabe_satz(eingabe: dict) -> str:
    """Ansage für den PermissionRequest-Hook: wofür die Freigabe gilt und, wo Claude sie
    mitgibt, die Beschreibung (Bash: description), nie der Befehl selbst. Leer bei Rückfrage und
    Plan, die der PreToolUse-Hook ansagt."""
    werkzeug = str(eingabe.get("tool_name") or "")
    if werkzeug in FRAGE_WERKZEUGE:
        return ""
    zweck = FREIGABE_ZWECK.get(werkzeug) or (FREIGABE_MCP if werkzeug.startswith("mcp__") else "")
    satz = f"{FREIGABE} {zweck}" if zweck else FREIGABE
    werte = eingabe.get("tool_input")
    grund = _sprechbar(werte.get("description")) if isinstance(werte, dict) else ""
    if grund and geheimnis_verdacht(grund):
        protokollieren(f"Freigabe für {werkzeug}: Beschreibung mit Verdacht auf Zugangsdaten "
                       "nicht gesprochen")
        grund = ""
    if grund and len(grund) <= FREIGABE_GRUND_MAX:
        return f"{satz}: {_mit_punkt(grund)}"
    return satz + "."


def _angesagt_pfad(sitzung: str) -> Path:
    return zustand_ordner() / "angesagt" / _kennung(sitzung)


def angesagt_merken(sitzung: str) -> None:
    """Für frage und freigabe: Die Rückfrage oder Freigabe klang schon, der Notification-Hook
    rund 6 s später schweigt (kuerzlich_angesagt)."""
    if not sitzung:
        return
    ziel = _angesagt_pfad(sitzung)
    try:
        ziel.parent.mkdir(parents=True, exist_ok=True)
        _alte_wegraeumen(ziel.parent)
        ziel.write_text(f"{time.time():.3f}\n", encoding="utf-8")
    except OSError as e:
        log.error("Ansage nicht festgehalten: %s", e)


def kuerzlich_angesagt(sitzung: str) -> bool:
    if not sitzung:
        return False
    try:
        zeit = float(_angesagt_pfad(sitzung).read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return False
    return 0 <= time.time() - zeit <= ANSAGE_FENSTER


def angesagt_vergessen(sitzung: str) -> None:
    """Für den Prompt-Hook: Nach einer neuen Eingabe gilt keine Ansage aus dem Zug davor."""
    if not sitzung:
        return
    try:
        _angesagt_pfad(sitzung).unlink(missing_ok=True)
    except OSError as e:
        log.error("Ansage nicht vergessen: %s", e)


def ansage_beim_warten(eingabe: dict, ereignis: str) -> str:
    """Satz für frage (PreToolUse) oder freigabe (PermissionRequest); leer, wenn das Werkzeug
    keinen hat oder der Gesprächsmodus der Sitzung nicht erkennbar an ist."""
    satz = frage_satz(eingabe) if ereignis == "frage" else freigabe_satz(eingabe)
    if not satz:
        return ""
    zustand = gespraechsmodus(eingabe)
    if zustand != "an":
        log.info("Ansage %s ohne Ton: Gesprächsmodus %s", ereignis, zustand or "nicht erkennbar")
        return ""
    return satz


def _zahlwort(zahl: int) -> str:
    """0 bis 59 als Wort, für Uhrzeiten; die Stimme liest Ziffern nicht verlässlich."""
    if zahl < 20:
        return ZAHLWOERTER[zahl]
    zehner, einer = divmod(zahl, 10)
    if not einer:
        return ZEHNER[zehner]
    return ("ein" if einer == 1 else ZAHLWOERTER[einer]) + "und" + ZEHNER[zehner]


def _ordnungszahl(zahl: int) -> str:
    """1 bis 31 als Ordnungszahl nach „am“, für den Tag im Monat („am achtzehnten“)."""
    if zahl >= 20:
        return _zahlwort(zahl) + "sten"
    return {1: "ersten", 3: "dritten", 7: "siebten", 8: "achten"}.get(zahl,
                                                                       ZAHLWOERTER[zahl] + "ten")


def _limit_satz(text: str) -> str:
    """Bei einem Abo-Limit mit Uhrzeit: welches Limit und wann es weitergeht, beim Wochenlimit
    samt Tag; sonst leer."""
    treffer = LIMIT_TEXT.search(text)
    if not treffer:
        return ""
    art, monat, tag, stunde, minute, tageszeit = treffer.groups()
    stunde, minute = int(stunde), int(minute or 0)
    if not (1 <= stunde <= 12 and minute < 60):
        return ""
    datum = ""
    if monat:
        name = MONATE.get(monat.lower())
        if not name or not 1 <= int(tag) <= 31:
            return ""
        datum = f"am {_ordnungszahl(int(tag))} {name} "
    stunde = stunde % 12 + (12 if tageszeit.lower() == "pm" else 0)
    uhr = "ein" if stunde == 1 else _zahlwort(stunde)
    zeit = f"{uhr} Uhr {_zahlwort(minute)}" if minute else f"{uhr} Uhr"
    return f"{LIMIT_NAME[art.lower()]} {LIMIT_ERREICHT} {datum}um {zeit} weiter."


def abbruch_fehler(eingabe: dict) -> str:
    """Das Feld error, auf Kleinbuchstaben und Unterstrich beschränkt; es landet im Protokoll."""
    return re.sub(r"[^a-z_]", "", str(eingabe.get("error") or "").lower())[:40] or "ohne"


def abbruch_satz(eingabe: dict) -> str:
    """Satz für den StopFailure-Hook nach dem Feld error. last_assistant_message und
    error_details spricht er nie, aus dem Fehlertext liest er nur die Uhrzeit eines Limits."""
    fehler = abbruch_fehler(eingabe)
    if fehler == "rate_limit":
        satz = _limit_satz(str(eingabe.get("last_assistant_message") or ""))
        if satz:
            return satz
    if fehler in ABBRUCH_KONTO:
        return ABBRUCH_KONTO_SATZ
    return ABBRUCH_SAETZE.get(fehler, ABBRUCH_SONST)


def _abbruch_pfad(eingabe: dict) -> Path:
    """Datei je Schlüssel unter abgebrochen/: Limit und Kontofehler für das ganze Konto (beim
    Limit samt Uhrzeit), alles andere je Sitzung und Fehler."""
    fehler = abbruch_fehler(eingabe)
    ordner = zustand_ordner() / "abgebrochen"
    if fehler == "rate_limit" or fehler in ABBRUCH_KONTO:
        treffer = LIMIT_TEXT.search(str(eingabe.get("last_assistant_message") or ""))
        zusatz = " ".join(g or "" for g in treffer.groups()).lower() if treffer else ""
        return ordner / ("konto-" + _kennung(f"{fehler} {zusatz}"))
    return ordner / f"{_kennung(str(eingabe.get('session_id') or ''))}-{fehler}"


def abbruch_neu(eingabe: dict) -> bool:
    """Ob dieser Abbruch noch nicht in ABBRUCH_FENSTER angesagt wurde; hält ihn dann fest."""
    pfad = _abbruch_pfad(eingabe)
    try:
        if 0 <= time.time() - pfad.stat().st_mtime <= ABBRUCH_FENSTER:
            return False
    except OSError:
        pass  # noch nie angesagt
    try:
        pfad.parent.mkdir(parents=True, exist_ok=True)
        _alte_wegraeumen(pfad.parent)
        pfad.write_text(f"{time.time():.3f}\n", encoding="utf-8")
    except OSError as e:
        log.error("Abbruch nicht festgehalten: %s", e)
    return True


def abgebrochen_vergessen(sitzung: str) -> None:
    """Für den Prompt-Hook: Nach „weiter“ klingt ein erneuter Fehler dieser Sitzung wieder.
    Limit und Kontofehler gelten für das Konto und bleiben."""
    if not sitzung:
        return
    ordner = zustand_ordner() / "abgebrochen"
    try:
        for pfad in ordner.glob(_kennung(sitzung) + "-*"):
            pfad.unlink(missing_ok=True)
    except OSError as e:
        log.error("Abbruch nicht vergessen: %s", e)


def abbruch_ansage(eingabe: dict) -> str:
    """Satz für den StopFailure-Hook; leer, wenn die Sitzung nicht im Gesprächsmodus ist oder
    derselbe Abbruch gerade angesagt wurde. Jeder Abbruch bekommt eine Zeile in wiedergabe.log."""
    zeile = (f"Abbruch durch Fehler {abbruch_fehler(eingabe)} "
             f"({_kennung(str(eingabe.get('session_id') or ''))})")
    zustand = gespraechsmodus(eingabe)
    if zustand != "an":
        protokollieren(f"{zeile}, still: Gesprächsmodus {zustand or 'nicht erkennbar'}")
        return ""
    if not abbruch_neu(eingabe):
        protokollieren(f"{zeile}, still: schon angesagt")
        return ""
    protokollieren(f"{zeile}, angesagt")
    return abbruch_satz(eingabe)


def _zug_rueckwaerts(transcript: str, fenster: int = ZUG_FENSTER):
    """Die Blöcke der Einträge von Claude seit der letzten Eingabe, vom Ende her, je Eintrag
    als Liste. Gelesen wird nur das Ende des Transkripts (fenster Bytes). Eine Eingabe ist ein
    Eintrag des Nutzers, der kein Werkzeugergebnis ist; die Antwort auf AskUserQuestion kommt
    als Werkzeugergebnis."""
    with open(transcript, "rb") as datei:
        datei.seek(0, os.SEEK_END)
        datei.seek(max(0, datei.tell() - fenster))
        # Getrennt nur an \n: JSON lässt U+2028 und U+0085 unmaskiert, und splitlines trennte
        # dort einen Eintrag in zwei unlesbare Hälften
        zeilen = datei.read().split(b"\n")
    for zeile in reversed(zeilen):
        try:
            eintrag = json_lesen(zeile.decode("utf-8", errors="replace"))
        except ValueError:
            continue  # auch die angeschnittene erste Zeile des Fensters
        if not isinstance(eintrag, dict):
            continue
        nachricht = eintrag.get("message")
        inhalt = nachricht.get("content") if isinstance(nachricht, dict) else None
        if eintrag.get("type") == "user" and not eintrag.get("isMeta"):
            if isinstance(inhalt, str) or (isinstance(inhalt, list) and not any(
                    isinstance(b, dict) and b.get("type") == "tool_result" for b in inhalt)):
                return
        elif eintrag.get("type") == "assistant" and isinstance(inhalt, list):
            yield [b for b in inhalt if isinstance(b, dict)]


def marke_im_zug(transcript: str) -> tuple[str, str]:
    """Inhalt der letzten Sprechmarke in den Texten von Claude seit der letzten Eingabe und die
    Stimme, die sie nennt (marke_stimme); beides leer ohne Marke. Vor einer Rückfrage steht die
    Marke im Text direkt davor."""
    for bloecke in _zug_rueckwaerts(transcript):
        # Je Block für sich: Ein offener Codeblock in einem verdeckte sonst die Marke im nächsten
        for b in reversed(bloecke):
            if b.get("type") == "text":
                block = str(b.get("text", ""))
                text = gesprochener_text(block)
                if text:
                    return text, marke_stimme(block)
    return "", ""


def werkzeug_im_zug(transcript: str, eingabe: dict, fenster: int = ZUG_FENSTER) -> bool:
    """Ob der Aufruf, zu dem frage oder freigabe läuft, schon im Transkript steht: nach
    tool_use_id, ohne sie nach Werkzeug und Eingabe. Steht er dort, steht der Text davor auch."""
    kennung = eingabe.get("tool_use_id")
    for bloecke in _zug_rueckwaerts(transcript, fenster):
        for b in bloecke:
            if b.get("type") != "tool_use":
                continue
            if kennung:
                if b.get("id") == kennung:
                    return True
            elif (b.get("name") == eingabe.get("tool_name")
                  and b.get("input") == eingabe.get("tool_input")):
                return True
    return False


def subagent_transkripte(transcript: str) -> list[Path]:
    """Die jüngsten Transkripte der Subagenten dieser Sitzung, das jüngste zuerst, höchstens
    SUBAGENTEN_PRUEFEN. Claude Code legt sie unter <sitzung>/subagents/agent-*.jsonl ab, neben
    transcript_path (<sitzung>.jsonl)."""
    ordner = Path(transcript).with_suffix("") / "subagents"
    dateien = []
    try:
        for pfad in ordner.glob("agent-*.jsonl"):
            try:
                dateien.append((pfad.stat().st_mtime, pfad))
            except OSError:
                continue  # zwischen glob und stat weggeräumt
    except OSError:
        return []
    return [pfad for _, pfad in sorted(dateien, reverse=True)[:SUBAGENTEN_PRUEFEN]]


def aufruf_eines_subagenten(transcript: str, eingabe: dict) -> bool:
    """Ob der Aufruf, zu dem freigabe läuft, im Transkript eines Subagenten steht. Mit agent_id
    zählt nur dessen eigenes: Subagenten eines Workflows rufen oft das Gleiche auf."""
    eigenes = freigabe_transkript(eingabe) if eingabe.get("agent_id") else ""
    for pfad in [eigenes] if eigenes else subagent_transkripte(transcript):
        try:
            if werkzeug_im_zug(str(pfad), eingabe, SUBAGENT_FENSTER):
                return True
        except (OSError, ValueError):
            continue
    return False


def transkript_abwarten(eingabe: dict, warten: float = TRANSKRIPT_WARTEN) -> str:
    """Für frage und freigabe: Claude Code schreibt das Transkript verzögert, der Text mit der
    Marke vor dem Aufruf fehlt dort womöglich noch (gemessen am 02.12.2026). Wartet höchstens
    warten Sekunden; die Hooks laufen asynchron, das Fenster wartet nicht mit. Eine
    Freigabe aus einem Subagenten wartet nur, bis ihr Aufruf in dessen Transkript steht.
    Gibt den Ausgang für die Messpunkte der Kette zurück: haupt, subagent, zeitablauf,
    kein_transkript oder fehler."""
    transcript = str(eingabe.get("transcript_path") or "")
    if not transcript:
        return "kein_transkript"
    # Rückfrage und Plan gibt es nur im Hauptfaden
    subagenten = eingabe.get("tool_name") not in FRAGE_WERKZEUGE
    # Ein gleicher Aufruf im Hauptfaden ist dann nicht der gesuchte
    im_subagenten = subagenten and bool(eingabe.get("agent_id") and freigabe_transkript(eingabe))
    beginn = time.monotonic()
    frist = beginn + warten
    while True:
        try:
            if werkzeug_im_zug(transcript, eingabe) and not im_subagenten:
                return "haupt"
        except (OSError, ValueError):
            return "fehler"  # offene_marke meldet den Fehler
        if subagenten and aufruf_eines_subagenten(transcript, eingabe):
            # Feld agent_id nur mitgeschrieben: Ob es den Subagenten verlässlich ausweist, ist
            # nicht gemessen
            log.info("Aufruf nach %.1f s im Transkript eines Subagenten, Ansage ohne Warten "
                     "(agent_id %s)", time.monotonic() - beginn,
                     "da" if eingabe.get("agent_id") else "fehlt")
            return "subagent"
        if time.monotonic() >= frist:
            log.info("Aufruf nach %.0f s nicht im Transkript, Ansage ohne Warten (agent_id %s)",
                     warten, "da" if eingabe.get("agent_id") else "fehlt")
            return "zeitablauf"
        time.sleep(0.1)


def freigabe_transkript(eingabe: dict) -> str:
    """In welchem Transkript der Aufruf einer Freigabe steht: mit agent_id in dem dieses
    Subagenten, sonst in dem des Hauptfadens; leer, wenn die Angaben fehlen oder nicht passen.
    Subagenten eines Workflows liegen eine Ebene tiefer, unter workflows/<lauf>/ (gemessen
    31.12.2026 mit Claude Code 2.1.358)."""
    transcript, agent = eingabe.get("transcript_path"), eingabe.get("agent_id")
    if not isinstance(transcript, str) or not transcript:
        return ""
    if not agent:
        return transcript
    if not (isinstance(agent, str) and AUFRUF_KENNUNG.fullmatch(agent)):
        return ""
    ordner = Path(transcript).with_suffix("") / "subagents"
    direkt = ordner / f"agent-{agent}.jsonl"
    try:
        if not direkt.exists():
            im_workflow = list(ordner.glob(f"workflows/*/{direkt.name}"))
            if len(im_workflow) == 1:
                return str(im_workflow[0])
    except (OSError, ValueError):  # ValueError: Nullbyte im Pfad
        pass  # der Aufrufer liest direkt und behandelt den Fehler dort
    return str(direkt)


def _eintrag_ms(eintrag: dict) -> float:
    """timestamp eines Eintrags im Transkript in Epoch-ms; 0, wenn er fehlt oder unlesbar ist."""
    try:
        return datetime.datetime.fromisoformat(
            str(eintrag.get("timestamp")).replace("Z", "+00:00")).timestamp() * 1000
    except ValueError:
        return 0


def aufrufe_der_freigabe(datei: str, eingabe: dict, start_ms: int) -> dict[str, bool]:
    """Kennungen der Aufrufe, um die es in dieser Freigabe gehen kann: gleiches Werkzeug, gleiche
    Eingabe, höchstens AUFRUF_HOECHSTENS vor start_ms (Start des Hooks) entstanden, nicht erst
    danach (AUFRUF_NACH_START) und ohne ein Ergebnis von davor. Ein früherer gleicher
    Aufruf zählt so nicht: Sein Ergebnis steht schon da
    und brächte die offene Freigabe zum Schweigen. Je Kennung, ob der Aufruf schon abgelehnt ist:
    Ein Fehler, der höchstens ABLEHNUNG_VORLAUF davor entstand, ist das eigene Ergebnis."""
    with open(datei, "rb") as f:
        f.seek(0, os.SEEK_END)
        f.seek(max(0, f.tell() - ZUG_FENSTER))
        zeilen = f.read().split(b"\n")
    treffer: dict[str, bool] = {}
    for zeile in zeilen:
        if b'"tool_use"' not in zeile and b'"tool_result"' not in zeile:
            continue
        try:
            eintrag = json_lesen(zeile.decode("utf-8", errors="replace"))
        except ValueError:
            continue  # auch die angeschnittene erste Zeile des Fensters
        nachricht = eintrag.get("message") if isinstance(eintrag, dict) else None
        inhalt = nachricht.get("content") if isinstance(nachricht, dict) else None
        # Nur diese beiden Arten: Claude Code legt daneben Kopien der Anfragen ab
        # (api-request-blob), mit denselben Blöcken, aber ohne Zeitstempel
        art = eintrag.get("type") if isinstance(inhalt, list) else None
        if art not in ("assistant", "user"):
            continue
        zeit = _eintrag_ms(eintrag)
        for b in inhalt:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "tool_use" and art == "assistant":
                if (isinstance(b.get("id"), str) and b.get("name") == eingabe.get("tool_name")
                        and b.get("input") == eingabe.get("tool_input")
                        and start_ms - AUFRUF_HOECHSTENS * 1000 <= zeit
                        <= start_ms + AUFRUF_NACH_START * 1000):
                    treffer[b["id"]] = False
            elif (b.get("type") == "tool_result" and art == "user" and zeit < start_ms
                    and b.get("tool_use_id") in treffer):
                if b.get("is_error") is True and zeit >= start_ms - ABLEHNUNG_VORLAUF * 1000:
                    treffer[b["tool_use_id"]] = True
                else:
                    del treffer[b["tool_use_id"]]
    return treffer


def ergebnis_der_freigabe(eingabe: dict, start_ms: int, frist: float) -> tuple[str, dict]:
    """Für freigabe: woran der Dienst erkennt, dass der Befehl fertig ist. PermissionRequest nennt
    keine tool_use_id, deshalb sucht der Hook den Aufruf im Transkript, bis frist (monotonic);
    nur ein einziger Treffer zählt. Ohne ihn klingt die Ansage zu Ende: Lieber das als eine offene
    Freigabe, die verstummt. Jeder Aufruf gehört zu höchstens einer Freigabe (Ordner freigaben):
    Läuft ein gleicher, schon freigegebener Befehl noch, bekäme sonst die nächste Freigabe dessen
    Kennung, solange ihr eigener Aufruf im Transkript fehlt. Zuerst der Ausgang für die Zeile der
    Kette: gefunden, abgelehnt (zu entscheiden ist nichts mehr), mehrere, keiner. Ein offener
    Aufruf geht einem abgelehnten vor; steht nur der da, sucht der Hook AUFRUF_NACHWARTEN weiter,
    denn der eigene fehlt womöglich noch. Neu gelesen wird das Transkript nur, wenn es wuchs."""
    vergeben = zustand_ordner() / "freigaben"
    gelesen = -1  # Größe der Datei beim letzten Blick
    abgelehnt = ""  # Kennung, solange kein offener Aufruf dasteht
    # Je Runde neu: Das Transkript eines Subagenten entsteht womöglich erst, und bis dahin ist
    # offen, in welchem Ordner
    while datei := freigabe_transkript(eingabe) if ERGEBNIS_BEOBACHTEN else "":
        kennungen = []
        try:
            groesse = os.stat(datei).st_size
            if groesse != gelesen:
                aufrufe = {k: fertig for k, fertig
                           in aufrufe_der_freigabe(datei, eingabe, start_ms).items()
                           if not (vergeben / _kennung(k)).exists()}
                kennungen = [k for k, fertig in aufrufe.items() if not fertig]
                if aufrufe and not kennungen and not abgelehnt:
                    abgelehnt = next(iter(aufrufe))
                    frist = time.monotonic() + AUFRUF_NACHWARTEN
                gelesen = groesse
        except (OSError, ValueError):  # ValueError: Nullbyte im Pfad
            pass
        if len(kennungen) > 1:
            return "mehrere", {}
        ausgang = "gefunden"
        if not kennungen and abgelehnt and time.monotonic() >= frist:
            ausgang, kennungen = "abgelehnt", [abgelehnt]
        if kennungen:
            try:
                vergeben.mkdir(parents=True, exist_ok=True)
                _alte_wegraeumen(vergeben)
                (vergeben / _kennung(kennungen[0])).touch(exist_ok=False)
            except OSError as e:
                log.error("Aufruf der Freigabe nicht festgehalten: %s", e)
                return "keiner", {}
            # ab: Ein Ergebnis von davor kann nur verspätet geschrieben sein und zu einem früheren
            # gleichen Befehl gehören. Einen Fehler lässt der Dienst ABLEHNUNG_VORLAUF früher zu
            return ausgang, {"id": kennungen[0], "datei": datei, "ab": start_ms}
        if time.monotonic() >= frist:
            break
        time.sleep(0.1)
    return "keiner", {}


def ergebnis_spaeter(eingabe: dict, start_ms: int) -> dict:
    """Für freigabe, wenn ihr Aufruf noch nicht im Transkript steht: wie ergebnis_der_freigabe, nur
    mit der Datei, in die kennung_nachreichen die Kennung schreibt; leer ohne Transkript."""
    datei = freigabe_transkript(eingabe) if ERGEBNIS_BEOBACHTEN else ""
    if not datei:
        return {}
    ziel = zustand_ordner() / "freigaben" / f"spaeter-{os.getpid()}-{start_ms}"
    return {"spaeter": str(ziel), "datei": datei, "ab": start_ms}


def kennung_nachreichen(eingabe: dict, start_ms: int, ziel: Path) -> str:
    """Nach der Übergabe an den Dienst: weiter nach dem Aufruf der Freigabe suchen, höchstens
    AUFRUF_SPAETER Sekunden, und seine Kennung nach ziel schreiben, wo der Dienst sie erwartet
    (sprechdienst.py --kennung-aus). Der Hook sucht und nicht der Dienst, damit die Zuordnung an
    einer Stelle steht. Claude Code wartet nicht mit, der Hook läuft asynchron. Gibt die Kennung
    zurück, leer ohne; dann klingt die Ansage zu Ende."""
    kennung = ergebnis_der_freigabe(eingabe, start_ms,
                                    time.monotonic() + AUFRUF_SPAETER)[1].get("id", "")
    if not kennung:
        return ""
    neu = ziel.with_name(f"{ziel.name}.neu")
    try:
        neu.write_text(kennung + "\n", encoding="utf-8")
        os.replace(neu, ziel)  # der Dienst liest nie eine halbe Kennung
    except OSError as e:
        log.error("Kennung des Aufrufs nicht nachgereicht: %s", e)
        return ""
    return kennung


def _gesprochen_pfad(sitzung: str) -> Path:
    return zustand_ordner() / "gesprochen" / _kennung(sitzung)


def gesprochen_merken(sitzung: str, text: str, quelle: str) -> None:
    """Hält fest, welche Marke zuletzt gesprochen wurde und von welchem Hook (GESPROCHEN_*);
    so spricht keiner der beiden Hooks dieselbe Marke ein zweites Mal."""
    if not sitzung:
        return
    ziel = _gesprochen_pfad(sitzung)
    try:
        ziel.parent.mkdir(parents=True, exist_ok=True)
        _alte_wegraeumen(ziel.parent)
        ziel.write_text(f"{quelle} {hashlib.sha256(text.encode()).hexdigest()}\n",
                        encoding="utf-8")
    except OSError as e:
        log.error("Gesprochene Marke nicht festgehalten: %s", e)


def gesprochen_vergessen(sitzung: str) -> None:
    """Für den Prompt-Hook: Mit einer neuen Eingabe beginnt ein neuer Zug. Eine gleichlautende
    Marke darin ist eine neue Antwort und klingt wieder, auch im Notification-Hook."""
    if not sitzung:
        return
    try:
        _gesprochen_pfad(sitzung).unlink(missing_ok=True)
    except OSError as e:
        log.error("Gesprochene Marke nicht vergessen: %s", e)


def gesprochen_von(sitzung: str, text: str) -> str:
    """Welcher Hook diese Marke zuletzt gesprochen hat (GESPROCHEN_*), sonst leer."""
    if not sitzung:
        return ""
    try:
        quelle, wert = _gesprochen_pfad(sitzung).read_text(encoding="utf-8").split()[:2]
    except (OSError, ValueError):
        return ""
    return quelle if wert == hashlib.sha256(text.encode()).hexdigest() else ""


def offene_marke(eingabe: dict) -> tuple[str, str]:
    """Für notification, frage, freigabe und abbruch: die Marke im laufenden Zug, die noch kein
    Hook gesprochen hat, und die Stimme, die sie nennt; beides leer ohne. Schreibt Claude vor
    einer Rückfrage die Antwort samt Marke, endet der Zug erst nach der Antwort des Nutzers, und
    der Stop-Hook käme zu spät oder sähe die Marke nie; nach einem Abbruch durch Fehler kommt er
    gar nicht."""
    transcript = str(eingabe.get("transcript_path") or "")
    sitzung = str(eingabe.get("session_id") or "")
    if not transcript:
        return "", ""
    try:
        text, wunsch = marke_im_zug(transcript)
    except (OSError, ValueError) as e:  # ValueError: Nullbyte im Pfad
        log.error("Transkript nicht lesbar: %s", e)
        return "", ""
    if not text or gesprochen_von(sitzung, text):
        return "", ""
    gesprochen_merken(sitzung, text, GESPROCHEN_HINWEIS)
    if geheimnis_verdacht(text):
        # Als gesprochen vermerkt: Auch der Stop-Hook spricht sie danach nicht
        protokollieren(f"{VERDACHT_MARKE} ({_kennung(sitzung)})")
        return "", ""
    return text, wunsch


# --- Zwischensatz ----------------------------------------------------------------------------

def zwischensatz_moeglich() -> bool:
    """Ob Zwischensätze hier klingen können: nicht mit ZWISCHEN_AUS=0 abgeschaltet, und der Hook
    MessageDisplay ist eingetragen. Sonst lässt der SessionStart-Hook den Abschnitt aus
    sprechen.md weg, und Claude schreibt keine Marke, die niemand spricht."""
    if os.environ.get(ZWISCHEN_AUS) == "0":
        return False
    try:
        eingetragen = hooks_lesen(settings_lesen()[0])[1]
    except (OSError, UnicodeDecodeError, ValueError):
        return False
    return HOOKS["MessageDisplay"] in eingetragen.get("MessageDisplay", [])


def zwischensatz_anstossen(eingabe: dict) -> None:
    """Aus dem Hook anzeige: Steht im gezeigten Text eine Zwischenmarke, übernimmt ein eigener
    Prozess (zwischendurch), damit die Anzeige nicht wartet. Ob die Marke zählt und klingen
    darf, prüft erst er. Text eines Subagenten löst MessageDisplay nicht aus (gemessen 22.12.2026
    mit Claude Code 2.1.353); agent_id fängt eine Version ab, die das ändert."""
    delta = eingabe.get("delta")
    if not isinstance(delta, str) or eingabe.get("agent_id") or not ZWISCHENMARKE.search(delta):
        return
    with open(wiedergabe_log(), "a", encoding="utf-8") as protokoll:
        kind = subprocess.Popen([sys.executable, str(SKRIPT), "zwischendurch"],
                                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                stderr=protokoll, **_hintergrund())
    kind.stdin.write(json.dumps({**eingabe, "zwischen": _GESTARTET[0]}).encode())
    kind.stdin.close()


def _textblock_mit(transcript: str, inhalt: str) -> str:
    """Der jüngste Textblock dieses Zugs, dessen Zwischenmarke inhalt trägt; leer ohne."""
    for bloecke in _zug_rueckwaerts(transcript):
        for b in reversed(bloecke):
            if b.get("type") == "text":
                block = str(b.get("text", ""))
                if marke_finden(block, ZWISCHENMARKE) == inhalt:
                    return block
    return ""


def zwischensatz(eingabe: dict) -> tuple[str, str]:
    """Der Zwischensatz einer Nachricht und die Stimme, die er nennt; beides leer, wenn keiner
    zählt. Über das Agent SDK (T3 Code) kommt die Nachricht auf einmal. Das Terminal schickt sie
    zeilenweise, und eine Zeile verrät nicht, ob sie in einem Codeblock steht; der ganze Text steht
    dann aber schon im Transkript (gemessen 22.12.2026). Trägt die Nachricht auch eine Sprechmarke,
    ist sie die fertige Antwort oder steht vor einer Rückfrage, und nur die Sprechmarke klingt."""
    text = str(eingabe.get("delta") or "")
    inhalt = marke_finden(text, ZWISCHENMARKE)
    if not inhalt:
        return "", ""
    if eingabe.get("index") != 0 or eingabe.get("final") is not True:
        transcript = str(eingabe.get("transcript_path") or "")
        text = ""
        frist = time.monotonic() + TRANSKRIPT_WARTEN
        while transcript and not text:
            try:
                text = _textblock_mit(transcript, inhalt)
            except (OSError, ValueError) as e:  # ValueError: Nullbyte im Pfad
                log.error("Transkript nicht lesbar: %s", e)
                break
            if not text and time.monotonic() >= frist:
                log.info("Zwischensatz nicht im Transkript, er bleibt still")
                break
            if not text:
                time.sleep(0.1)
    if not text or marke_finden(text) is not None:
        return "", ""
    return inhalt, marke_stimme(text, ZWISCHENMARKE)


def zwischendurch(eingabe: dict) -> None:
    """Im Prozess, den zwischensatz_anstossen startet: den Zwischensatz sprechen, mit Stimme,
    Gerätewahl, Verlauf und Stummschaltern wie eine Antwort. Er gilt nicht als gesprochene Marke
    (gesprochen_merken): Der Stop-Hook spricht danach wie immer."""
    sitzung = str(eingabe.get("session_id") or "")
    if (os.environ.get("SPRECHEN_AUS") == "1" or os.environ.get(ZWISCHEN_AUS) == "0"
            or modus_lesen(sitzung) in ("aus", "datei")):
        return
    text, wunsch = zwischensatz(eingabe)
    if not text:
        return
    if geheimnis_verdacht(text):
        protokollieren(f"{VERDACHT_MARKE} ({_kennung(sitzung)})")
        return
    # Wie eine fertige Antwort: Ein stummes Projekt lässt nur Rückfragen und Freigaben durch
    name = projekt(eingabe)
    if name and not os.environ.get("SPRECHEN_ENTFERNT") and projekt_stumm_bis(name) is not None:
        verlauf_merken(eingabe, text, projekt_stimme(eingabe, wunsch), still=STILL_PROJEKT,
                       zwischen=True)
        return
    if name:
        os.environ[PROJEKT_VARIABLE] = name
    ms = eingabe.get("zwischen")
    sprechen_lassen(eingabe, text, text, wunsch=wunsch,
                    zwischen=ms if isinstance(ms, int) else _GESTARTET[0])
    if _UHR is not None and "uebergabe" in _UHR.marken:
        kette_melden(_UHR, "zwischendurch", sitzung, eingabe, "")


# --- Einstellungen je Gerät ----------------------------------------------------------------

def konfig_pfad() -> Path:
    basis = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(basis) / "stimmwerk" / "sprechen.conf"


def konfig_lesen(pfad: Path) -> tuple[dict[str, str], list[str]]:
    """Werte aus der Einstellungsdatei und Meldungen zu Zeilen, die nicht gelten. Eine Zeile
    je Variable, NAME=WERT, Werte wie in der Shell gequotet; # beginnt einen Kommentar. Ohne
    Datei leer."""
    try:
        if pfad.exists() and not pfad.is_file():
            # Eine Pipe an dieser Stelle hielte den Hook beim Lesen fest
            return {}, [f"{pfad} ist keine Datei"]
        text = pfad.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return {}, []
    except (OSError, UnicodeDecodeError) as e:
        return {}, [f"{pfad} nicht lesbar: {e}"]
    werte: dict[str, str] = {}
    meldungen = []
    for nummer, zeile in enumerate(text.splitlines(), 1):
        zeile = zeile.strip()
        if not zeile or zeile.startswith("#"):
            continue
        name, gleich, wert = zeile.partition("=")
        name = name.strip()
        if name == "SPRECHEN_AUS":
            meldungen.append(f"Zeile {nummer}: SPRECHEN_AUS gehört in die Umgebung des "
                             "Dienstes ohne Nutzer, die Datei machte das ganze Gerät stumm")
            continue
        if not gleich or name not in KONFIG_NAMEN:
            meldungen.append(f"Zeile {nummer}: {name or zeile} ist keine Einstellung "
                             f"({', '.join(KONFIG_NAMEN)})")
            continue
        if "\0" in wert:
            # os.environ nähme den Wert nicht, der Hook endete mit einem Traceback
            meldungen.append(f"Zeile {nummer}: {name} enthält ein Nullzeichen")
            continue
        try:
            teile = shlex.split(_ohne_kommentar(wert))
            # Ein Wort, auch gequotet mit Leerzeichen ('a b'), gilt wie geschrieben; mehrere
            # bleiben ein Befehl, den SPRECHEN_PLAYER wieder zerlegt
            werte[name] = teile[0] if len(teile) == 1 else shlex.join(teile)
        except ValueError as e:
            meldungen.append(f"Zeile {nummer}: {name} nicht lesbar ({e})")
    return werte, meldungen


def _ohne_kommentar(wert: str) -> str:
    """Wert bis vor den Kommentar. # beginnt ihn wie in der Shell nur am Anfang eines Worts
    und außerhalb von Anführungszeichen; shlex sähe ihn auch mitten im Wort (a#b). Eine Kopie
    steht in sprechdienst.py (SPRECHDIENST_LEERLAUF), ein Test hält beide gleich."""
    offen = ""  # offenes Anführungszeichen
    maskiert = False
    wortanfang = True
    for i, zeichen in enumerate(wert):
        davor, wortanfang = wortanfang, False
        if maskiert:
            maskiert = False
        elif offen:
            if zeichen == offen:
                offen = ""
            elif zeichen == "\\" and offen == '"':
                maskiert = True
        elif zeichen == "\\":
            maskiert = True
        elif zeichen in "'\"":
            offen = zeichen
        elif zeichen == "#" and davor:
            return wert[:i]
        elif zeichen.isspace():
            wortanfang = True
    return wert


# Namen, die konfig_anwenden aus der Datei gesetzt hat: Für das Stoppwort gilt das Präfix des
# Stop-Hooks davor (stopp_geraete)
AUS_DATEI: set[str] = set()


def konfig_anwenden(melden: bool = True) -> None:
    """Einstellungsdatei als Vorgabe in die Umgebung: Was schon gesetzt ist (Präfix im
    Hook-Befehl, env in settings.json), gilt vor der Datei. Ohne melden schweigt es zu Zeilen,
    die nicht gelten; pruefen nennt sie selbst."""
    werte, meldungen = konfig_lesen(konfig_pfad())
    for meldung in meldungen if melden else ():
        log.error("Einstellungen: %s", meldung)
    for name, wert in werte.items():
        if name not in os.environ:
            os.environ[name] = wert
            AUS_DATEI.add(name)


# --- settings.json lesen: Variablen und Hook-Einträge (Einrichtung: hook_einrichtung.py) ---

def settings_pfad() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "settings.json"


def _eigene(name: str) -> bool:
    """Variable dieser Integration: SPRECHEN_* und die Leerlaufzeit des Dienstes, den der
    Stop-Hook startet und der seine Umgebung erbt."""
    return name.startswith("SPRECHEN_") or name == LEERLAUF_DIENST


def hooks_lesen(daten: dict) -> tuple[dict[str, str], dict[str, list[str]],
                                       dict[str, dict[str, str]]]:
    """Aus settings.json: die SPRECHEN_*-Variablen und SPRECHDIENST_LEERLAUF unter env, je
    Ereignis die Unterbefehle dieses Skripts, die dort eingetragen sind, und je Ereignis
    dieselben Variablen vor dem Befehl mit dem passenden Unterbefehl (beim ersten solchen
    Eintrag)."""
    env = daten.get("env")
    umgebung = {k: str(v) for k, v in (env.items() if isinstance(env, dict) else ())
                if _eigene(k)}
    eingetragen: dict[str, list[str]] = {}
    praefixe: dict[str, dict[str, str]] = {}
    for e in eintraege(daten):
        eingetragen.setdefault(e.ereignis, []).append(e.unterbefehl)
        if e.unterbefehl != HOOKS.get(e.ereignis) or e.ereignis in praefixe:
            continue
        praefix = praefixe[e.ereignis] = {}
        try:
            teile = shlex.split(e.praefix)
        except ValueError:
            teile = e.praefix.split()
        for teil in teile:
            name, _, wert = teil.partition("=")
            if _eigene(name):
                praefix[name] = wert
    return umgebung, eingetragen, praefixe


def _lauf(befehl: list[str], frist: float) -> tuple[int, str, str]:
    """Befehl mit Frist; Rückgabe Exit-Code (124 bei Zeitablauf), stdout, letzte stderr-Zeile."""
    try:
        lauf = _ausfuehren(befehl, None, frist)
    except subprocess.TimeoutExpired:
        return 124, "", f"keine Antwort nach {frist:g} s"
    except OSError as e:
        return 127, "", str(e)
    # UTF-8 ausdrücklich: Unter Windows wäre die Vorgabe cp1252, und Umlaute in Meldungen vom
    # Mac kämen verstümmelt an. Zeilenenden wie mit text=True
    aus, fehler = (t.decode("utf-8", "replace").replace("\r\n", "\n")
                   for t in (lauf.stdout, lauf.stderr))
    zeilen = fehler.strip().splitlines()
    return lauf.returncode, aus, zeilen[-1] if zeilen else ""


ZUWEISUNG = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=.*", re.DOTALL)
# Woran ein Aufruf dieses Skripts zu erkennen ist: der Pfad im Repo, nicht nur der Dateiname,
# den auch ein anderes Projekt tragen kann, und ein Python davor
SKRIPT_ENDUNG = "integrationen/claude-code/claude_sprechen.py"
PYTHON_NAME = re.compile(r"python[0-9.]*(?:\.exe)?")  # .exe: Windows
OPERATOREN = {"&&", "||", ";", "|", "&", "(", ")"}


@dataclass
class Eintrag:
    """Ein Hook-Eintrag dieses Skripts in settings.json, zerlegt in seine Teile."""
    ereignis: str
    gruppe: int
    hook: int
    befehl: str
    praefix: str  # Zuweisungen direkt vor dem Aufruf, als Rohtext wie geschrieben
    python: str  # leer, wenn das Skript selbst der Befehl ist
    skript: str
    unterbefehl: str
    anfang: int = 0  # Stelle im Befehl, an der er nach dem Schutz beginnt
    aufruf: tuple[int, int] = (0, 0)  # Python samt Optionen und Skript: Anfang und Ende
    # Nur [Schutz;] [PRÄFIX] PYTHON SKRIPT UNTERBEFEHL, sonst nichts. Einen anderen Eintrag
    # entfernt die Einrichtung nicht, er enthält fremde Befehle (afplay x && …)
    einfach: bool = True
    exec_form: bool = False  # command und args statt einer Zeile für die Shell

    @property
    def eigen(self) -> bool:
        """Gehört der Eintrag zu dieser Installation (diesem Skript)? Ein relativer Pfad nie:
        Hooks laufen im Ordner des jeweiligen Projekts."""
        pfad = pfad_im_hook(self.skript)
        if not pfad.is_absolute():
            return False
        try:
            return pfad.resolve() == SKRIPT
        except OSError:
            return False


def pfad_im_hook(wert: str) -> Path:
    """Pfad aus einem Hook-Befehl, wie die Shell ihn auflöst: ~ und $HOME."""
    return Path(os.path.expandvars(os.path.expanduser(wert)))


def _woerter(text: str) -> list[tuple[str, int, int]]:
    """Wörter eines Befehls wie in der Shell, je mit Anfang und Ende im Text; ;, &&, ||, |, &
    und Klammern sind eigene Wörter. shlex nennt keine Stellen, und ein Präfix soll als
    Rohtext erhalten bleiben: Neu zusammengesetzt würde aus SPRECHEN_GERAETE='hier macbook'
    ein Befehlsname."""
    woerter = []
    i, n = 0, len(text)
    while i < n:
        while i < n and text[i].isspace():
            i += 1
        if i >= n:
            break
        if text[i:i + 2] in ("&&", "||"):
            woerter.append((text[i:i + 2], i, i + 2))
            i += 2
            continue
        if text[i] in ";|&()":
            woerter.append((text[i], i, i + 1))
            i += 1
            continue
        anfang, offen = i, ""
        while i < n:
            zeichen = text[i]
            if offen:
                if zeichen == offen:
                    offen = ""
                elif zeichen == "\\" and offen == '"':
                    i += 1
            elif zeichen == "\\":
                i += 1
            elif zeichen in "'\"":
                offen = zeichen
            elif zeichen.isspace() or zeichen in ";|&()":
                break
            i += 1
        woerter.append((text[anfang:i], anfang, i))
    return woerter


def _wort(roh: str) -> str:
    try:
        teile = shlex.split(roh)
    except ValueError:
        return roh
    return teile[0] if teile else ""


def _schutz(woerter: list[tuple[str, int, int]]) -> int:
    """Zahl der Wörter des Schutzes, den hook_befehl oder mit_schutz vorn setzt, sonst 0:
    [ -x PYTHON ] || exit 0 ;  oder  [ -x PYTHON ] && [ -f SKRIPT ] || exit 0 ;  oder
    [ -f SKRIPT ] || exit 0 ;"""
    w = [x[0] for x in woerter]
    k = 0
    if w[:2] == ["[", "-x"] and w[3:4] == ["]"]:
        k = 4
        if w[k:k + 3] == ["&&", "[", "-f"] and w[k + 4:k + 5] == ["]"]:
            k += 5
    elif w[:2] == ["[", "-f"] and w[3:4] == ["]"] and _wort(w[2]).endswith(SKRIPT_ENDUNG):
        k = 4  # nur mit diesem Skript: Eine andere Datei prüft der Nutzer selbst
    return k + 4 if k and w[k:k + 4] == ["||", "exit", "0", ";"] else 0


def eintrag_zerlegen(ereignis: str, gruppe: int, hook: int, befehl: str,
                     exec_form: bool = False) -> Eintrag | None:
    """Befehl eines Hooks zerlegen: [Schutz;] [PRÄFIX] PYTHON [-OPTIONEN] SKRIPT UNTERBEFEHL.
    Davor oder danach darf mehr stehen (env, nice, cd x &&, ; echo), dann ist der Eintrag
    nicht einfach. None, wenn er dieses Skript nicht aufruft."""
    woerter = _woerter(befehl)
    rest = woerter[_schutz(woerter):]

    def operator(k: int) -> bool:
        return rest[k][0] in OPERATOREN

    skripte = [k for k in range(len(rest))
               if not operator(k) and _wort(rest[k][0]).endswith(SKRIPT_ENDUNG)]
    if not skripte:
        return None
    s = skripte[0]
    p = s - 1
    while p >= 0 and not operator(p) and _wort(rest[p][0]).startswith("-"):
        p -= 1
    if p >= 0 and not operator(p) and PYTHON_NAME.fullmatch(Path(_wort(rest[p][0])).name):
        python, start = _wort(rest[p][0]), p
    else:
        python, start = "", s
    a = start
    while a > 0 and not operator(a - 1) and ZUWEISUNG.fullmatch(_wort(rest[a - 1][0])):
        a -= 1
    if not python and a > 0 and not operator(a - 1):
        return None  # etwa echo SKRIPT: kein Aufruf
    praefix = befehl[rest[a][1]:rest[start][1]].strip() if a < start else ""
    folgt = s + 1 < len(rest) and not operator(s + 1)
    unter = _wort(rest[s + 1][0]) if folgt else ""
    einfach = a == 0 and len(skripte) == 1 and (s + 2 if folgt else s + 1) == len(rest)
    return Eintrag(ereignis, gruppe, hook, befehl, praefix, python, _wort(rest[s][0]), unter,
                   anfang=rest[0][1], aufruf=(rest[start][1], rest[s][2]), einfach=einfach,
                   exec_form=exec_form)


def _alle_befehle(daten: dict):
    """Je Hook vom Typ command in settings.json: Ereignis, Befehl als eine Zeile, Gruppe,
    Stelle in der Gruppe und ob er in der Exec-Form steht."""
    hooks = daten.get("hooks")
    for ereignis, gruppen in hooks.items() if isinstance(hooks, dict) else ():
        for g, gruppe in enumerate(gruppen) if isinstance(gruppen, list) else ():
            liste = gruppe.get("hooks") if isinstance(gruppe, dict) else None
            for h, hook in enumerate(liste) if isinstance(liste, list) else ():
                befehl = hook.get("command") if isinstance(hook, dict) else None
                if not isinstance(befehl, str):
                    continue
                argumente = hook.get("args")
                exec_form = isinstance(argumente, list)
                if exec_form:  # ohne Shell: command ist das Programm, args seine Argumente
                    befehl = shlex.join([befehl, *(str(a) for a in argumente)])
                yield ereignis, befehl, g, h, exec_form


def eintraege(daten: dict) -> list[Eintrag]:
    """Alle Hook-Einträge dieses Skripts in settings.json, gleich welcher Installation."""
    gefunden = []
    for ereignis, befehl, g, h, exec_form in _alle_befehle(daten):
        if "claude_sprechen.py" in befehl:
            eintrag = eintrag_zerlegen(ereignis, g, h, befehl, exec_form)
            if eintrag is not None:
                gefunden.append(eintrag)
    return gefunden


def settings_lesen() -> tuple[dict, bytes | None]:
    """settings.json und ihr Inhalt als Bytes (None ohne Datei). ValueError bei ungültigem
    Inhalt: Den fasst die Einrichtung nicht an."""
    try:
        roh = settings_pfad().read_bytes()
    except FileNotFoundError:
        return {}, None
    daten = json.loads(roh.decode("utf-8"))
    if not isinstance(daten, dict):
        raise ValueError("kein JSON-Objekt")
    return daten, roh


def _ersetzen(pfad: Path, inhalt: bytes, vorher: Callable[[], None] | None = None) -> None:
    """pfad atomar durch inhalt ersetzen. vorher läuft direkt davor und bricht mit einer
    Ausnahme ab, dann bleibt pfad, wie er ist. Ein Symlink bleibt ein Symlink: Geschrieben wird sein
    Ziel, etwa die Datei in einem Repo mit Dotfiles. Die Rechte bleiben, eine neue Datei
    bekommt 600; auch die Zwischendatei ist nie für andere lesbar."""
    ziel = pfad.resolve()
    ziel.parent.mkdir(parents=True, exist_ok=True)
    try:
        modus = ziel.stat().st_mode & 0o7777
    except FileNotFoundError:
        modus = 0o600
    neu = ziel.with_name(f".{ziel.name}.stimmwerk-{os.getpid()}")
    try:
        neu.unlink(missing_ok=True)
        with os.fdopen(os.open(neu, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
            f.write(inhalt)
        os.chmod(neu, modus)
        if vorher is not None:
            vorher()
        os.replace(neu, ziel)
    finally:
        neu.unlink(missing_ok=True)


def vorstarten() -> None:
    """Dienst im Hintergrund starten, falls er hier läuft und noch aus ist: Das Modell lädt,
    während Claude schreibt, und die erste Antwort kommt schneller. Kehrt sofort zurück, der
    Prompt-Hook hat nur wenige Sekunden. Im Fernbetrieb nicht, dort rechnet ein anderer Rechner,
    und nicht, wenn das Gerät stumm ist: Dann belegte das Modell Speicher, ohne zu sprechen."""
    if (os.environ.get("SPRECHEN_ENTFERNT") or os.environ.get("SPRECHEN_VORSTART") == "0"
            or kern_python() is None or stumm_seit() is not None):
        return
    if not WINDOWS:
        # Unter Windows gibt es keinen Unix-Socket; dort prüft sprechdienst.py --vorstart selbst
        pfad = Path(os.environ.get("SPRECHDIENST_SOCKET") or DIENST_SOCKET)
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                s.settimeout(0.5)
                s.connect(str(pfad))
            return  # läuft schon
        except OSError:
            pass
    try:
        subprocess.Popen(kern_befehl(["--vorstart"]), stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **_hintergrund())
    except OSError as e:
        log.error("Vorstart des Dienstes gescheitert: %s", e)


def utf8_unter_windows() -> None:
    """Unter Windows lesen und schreiben stdin und stdout in einer Pipe sonst cp1252: Die
    Antwort von Claude käme mit verstümmelten Umlauten an, und ein Zeichen außerhalb von cp1252
    in der Ausgabe bräche den Hook ab. PYTHONUTF8 gilt für die Kinder (abspielen)."""
    if not WINDOWS:
        return
    for strom in (sys.stdin, sys.stdout, sys.stderr):
        if strom is not None:
            strom.reconfigure(encoding="utf-8")
    os.environ.setdefault("PYTHONUTF8", "1")


def _einrichtung(argv: list[str]):
    """hook_einrichtung.py (eintragen, austragen, einstellen, pruefen), geladen erst im Befehl,
    damit kein Hook es lädt; None nach einer Meldung, wenn es fehlt oder von einem anderen Stand
    ist. Als Programm heißt dieses Modul __main__: Ohne den Eintrag in sys.modules lüde der Import
    dort dieses Skript ein zweites Mal, mit eigenem Zustand."""
    sys.modules.setdefault("claude_sprechen", sys.modules[__name__])
    # Mit -I und über _hook_modul in sprechdienst.py steht der Ordner nicht im Suchpfad
    if str(SKRIPT.parent) not in sys.path:
        sys.path.insert(0, str(SKRIPT.parent))
    try:
        import hook_einrichtung
    except (ImportError, AttributeError) as e:
        satz = f"hook_einrichtung.py neben claude_sprechen.py fehlt oder passt nicht dazu: {e}"
        if "--json" in argv:
            print(json.dumps({"fehler": satz}, ensure_ascii=False))
        else:
            log.error("%s", satz)
        return None
    return hook_einrichtung


def _befehl(argv: list[str]) -> int | None:
    """Befehle für das Terminal und die Mac-App, dazu anzeige und zwischendurch, die ohne die
    gemeinsame Vorbereitung der Hooks laufen. None heißt: keiner davon, main macht weiter."""
    global _UHR
    if argv[:1] == ["datei"]:
        # Ein Befehl mit eigenen Optionen und Text, kein Hook
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")
        konfig_anwenden()
        return datei_befehl(argv[1:])
    # Keine Hooks: Ein falscher Aufruf endet hier mit 2
    if argv[:1] in (["eintragen"], ["austragen"]):
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")
        modul = _einrichtung(argv)
        return modul.einrichten(argv[0], argv[1:]) if modul else 1
    if argv[:1] == ["einstellen"]:
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")
        modul = _einrichtung(argv)
        return modul.einstellen(argv[1:]) if modul else 1
    if argv[:1] == ["lautstaerke"]:
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")
        return lautstaerke_befehl(argv[1:])
    if argv[:1] == ["mikrofon"]:
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")
        return mikrofon_befehl(argv[1:])
    if argv[:1] == ["kopfhoerer"]:
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")
        return kopfhoerer_befehl(argv[1:])
    if argv[:1] == ["ausreden"]:
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")
        return ausreden_befehl(argv[1:])
    if argv[:1] == ["vorrat"]:
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")
        return vorrat_befehl(argv[1:])
    if argv[:1] == ["marke"]:
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")
        return marke_befehl(argv[1:])
    # Der Hook auf dem Weg der Anzeige: früh und ohne Einstellungsdatei, weil Claude Code auf ihn
    # wartet; nach utf8_unter_windows, sonst entstellte Windows die Umlaute der ganzen Antwort
    if argv[:1] == ["anzeige"]:
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format=LOG_FORMAT,
                            datefmt=LOG_ZEIT)
        return anzeige_befehl()
    # Intern wie abspielen: der Prozess, den anzeige für einen Zwischensatz startet. Variablen vor
    # dem Stop-Hook in settings.json (Fernbetrieb, Gerätewahl) fehlen dem Hook anzeige
    if argv[:1] == ["zwischendurch"]:
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format=LOG_FORMAT,
                            datefmt=LOG_ZEIT)
        konfig_anwenden()
        _aus_settings()
        _UHR = Stoppuhr()
        try:
            zwischendurch(json_lesen(sys.stdin.read()))
        except (OSError, ValueError, AttributeError) as e:
            log.error("Zwischensatz gescheitert: %s", e)
        return 0
    if argv[:1] in (["daempfen"], ["daempfung"]):
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")
        if argv[0] == "daempfen":
            return daempfen_befehl(argv[1:])
        return daempfung_befehl(argv[1:])
    # Verlauf und Nochmal: Die Einstellungsdatei gilt, weil Gerätewahl und Player daraus kommen
    if argv[:1] in (["verlauf"], ["nochmal"]):
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")
        konfig_anwenden(melden=argv[0] == "nochmal")
        if argv[0] == "verlauf":
            return verlauf_befehl(argv[1:])
        return nochmal_befehl(argv[1:])
    # Vor argparse wie die Projekte unten: Ein älterer Stand meldete sonst still Erfolg. Die
    # Gerätewahl steht oft nur vor dem Stop-Hook in settings.json
    if argv[:1] == ["nachhoeren"]:
        lauf = argv[1:2] == [NACHHOEREN_LAUF]
        logging.basicConfig(stream=sys.stderr, level=logging.INFO,
                            format=LOG_FORMAT if lauf else "%(message)s", datefmt=LOG_ZEIT)
        konfig_anwenden(melden=False)
        _aus_settings()
        return nachhoeren_befehl(argv[1:])
    # Projekte auf Zeit stumm: vor argparse, weil ein älterer Stand unbekannte Ereignisse still
    # mit Exit 0 übergeht und die App das von Erfolg nicht unterscheiden könnte
    if argv[:1] in (["projekte"], ["projekt-stumm"], ["projekt-laut"], ["projekt-solo"],
                    ["projekt-solo-aus"]):
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")
        konfig_anwenden(melden=False)
        if argv[0] == "projekte":
            return projekte_befehl(argv[1:])
        if argv[0] in ("projekt-solo", "projekt-solo-aus"):
            return solo_befehl(argv[1:], argv[0] == "projekt-solo")
        return projekt_schalten_befehl(argv[1:], argv[0] == "projekt-stumm")
    if argv[:2] == ["pruefen", "--json"]:
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")
        konfig_anwenden(melden=False)
        modul = _einrichtung(argv)
        return modul.pruefen(als_json=True) if modul else 1
    # Mit Dauer nicht über argparse: Dort fiele das zweite Wort als Fehler mit Exit 0 heraus, und
    # die Hooks sollen so tolerant bleiben
    if argv[:1] == ["taste-stumm"] and len(argv) > 1:
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")
        konfig_anwenden()
        return taste_stumm(" ".join(argv[1:]))
    # Vor argparse wie taste-pause; die Geräte stehen oft nur in der Einstellungsdatei
    if argv[:1] == ["taste-laut"]:
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")
        if len(argv) > 1:
            print("Aufruf: taste-laut, ohne weitere Angabe", file=sys.stderr)
            return 2
        konfig_anwenden()
        return taste_laut()
    if argv[:1] == ["taste-pause"]:
        # Vor argparse wie nachhoeren: Ein älterer Stand meldete sonst still Erfolg
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")
        return taste_pause()
    return None


@dataclass
class HookAnsage:
    """Was ein Hook sagen lässt. Ohne text bleibt er still. Die Antwort von Claude heißt hier
    fuer_verlauf: Sie darf nur hinein, wenn sie auch in den Verlauf darf."""
    text: str = ""
    # Nur Text aus einer Sprechmarke kommt in den Verlauf, keine festen Sätze
    marke: str = ""
    # Stimme, die die Marke nennt (marke_stimme); ob sie gilt, entscheidet projekt_stimme
    wunsch: str = ""
    # Vorrang im Dienst (sprechdienst.py --vorrang): Wer wartet, dass du antwortest, kommt vor
    # wartende Antworten anderer Sitzungen. Nur mit festem Satz, eine Marke allein ist eine
    # gewöhnliche Antwort
    vorrang: bool = False
    # Ganze Antwort für den Verlauf (nochmal --ganz), nur aus dem Stop-Hook
    fuer_verlauf: str = ""
    # Ausgang von transkript_abwarten, für die Zeile der Kette
    transkript: str = ""
    # Woran der Dienst erkennt, dass eine Rückfrage oder Freigabe erledigt ist, und bei einer
    # Freigabe der Ausgang der Suche nach ihrem Aufruf, für die Zeile der Kette
    ergebnis: dict = field(default_factory=dict)
    aufruf: str = ""


def _hook_start(eingabe: dict, sitzung: str) -> int:
    """SessionStart: den Modus der Sitzung festhalten und Claude die Regeln mitgeben."""
    # Nach dem Kompaktieren gilt der Modus, den /sprechen in dieser Sitzung gesetzt hat;
    # nach /clear beginnt eine neue Sitzung und mit ihr der Ton
    gesetzt = modus_lesen(sitzung)
    if gesetzt is None:
        if eingabe.get("source") in ("resume", "fork", "compact"):
            # Ein Fork hat eine neue Kennung und damit keine Datei, sein Transkript aber
            # den Verlauf der Ausgangssitzung; ebenso eine Sitzung von vor v0.10.0 oder
            # eine, deren Datei weggeräumt ist (MODUS_HALTEN, Neustart bei XDG_RUNTIME_DIR)
            gesetzt = gespraechsmodus(eingabe)
        if sitzung:
            # Auch "an": Ohne Datei läsen Stop- und Notification-Hook jedes Mal das
            # Transkript, um den Modus zu erfahren
            try:
                modus_schreiben(sitzung, gesetzt or "an")
            except OSError as e:
                log.error("Modus nicht festgehalten: %s", e)
    if gesetzt == "aus":
        return 0
    vorstarten()
    try:
        if gesetzt == "datei":
            datei, stil = regeln(DATEI_ABSCHNITT, DATEI_BESTAETIGEN), regeln(KNAPP, WAS_SONST)
            teil = f"{datei}\n\n{KNAPP}\n\n{stil}" if datei and stil else ""
        else:
            teil = regeln()
            if not zwischensatz_moeglich():
                teil = teil.partition(ZWISCHEN_ABSCHNITT)[0].rstrip()
    except OSError as e:
        log.error("sprechen.md nicht lesbar: %s", e)
        return 0
    if not teil:
        log.error("Regeln in %s nicht gefunden", COMMAND)
        return 0
    vorspann = VORSPANN_DATEI if gesetzt == "datei" else VORSPANN
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart",
                                             "additionalContext": vorspann + teil}},
                     ensure_ascii=False))
    return 0


def _hook_prompt(eingabe: dict, sitzung: str) -> int:
    """UserPromptSubmit: Schalter und Stoppwort in der Eingabe ausführen, sonst den Zug beginnen."""
    prompt = str(eingabe.get("prompt", ""))
    solo, frist, unverstanden = solo_aus_eingabe(prompt)
    if solo:
        # Wie /sprechen stumm erreicht die Eingabe Claude nicht. solo aus beendet Solo ganz,
        # damit es auch aus einer stillen Sitzung geht
        projekt_name = projekt(eingabe)
        if solo == "aus":
            satz = solo_schalten(None, False)[1]
        elif not projekt_name:
            satz = "Gesprächsmodus: Das Projekt dieser Sitzung ist nicht erkennbar."
        else:
            satz = solo_schalten(projekt_name, True, frist)[1]
            if unverstanden:
                satz += (f" Die Dauer „{unverstanden}“ habe ich nicht verstanden, es gilt "
                         "die laufende Frist oder die Standardfrist.")
        print(json.dumps({"decision": "block", "reason": satz}, ensure_ascii=False))
        return 0
    schalter, frist, unverstanden = projekt_schalter_aus_eingabe(prompt)
    if schalter:
        # Wie /sprechen stumm erreicht die Eingabe Claude nicht
        projekt_name = projekt(eingabe)
        if not projekt_name:
            satz = "Gesprächsmodus: Das Projekt dieser Sitzung ist nicht erkennbar."
        else:
            satz = projekt_schalten(projekt_name, frist)[1]
            if unverstanden:
                satz += (f" Die Dauer „{unverstanden}“ habe ich nicht verstanden, es gilt "
                         "die Standardfrist.")
            if schalter == "laut":
                satz += solo_hinweis(projekt_name)
        print(json.dumps({"decision": "block", "reason": satz}, ensure_ascii=False))
        return 0
    schalter, frist, unverstanden = stumm_aus_eingabe(prompt)
    if schalter:
        # Wie beim Stoppwort erreicht die Eingabe Claude nicht: Der Modus der Sitzung bleibt,
        # und eine Antwort mit Marke bliebe ohnehin still. Ohne verstandene Dauer gilt die
        # Standardfrist, sonst stumm ohne Frist
        if schalter == "stumm" and frist is None:
            frist = stumm_standard()
        satz, _ = stumm_schalten(schalter == "stumm", frist, unverstanden)
        if schalter == "laut":
            satz += solo_hinweis(projekt(eingabe))
        print(json.dumps({"decision": "block", "reason": satz}, ensure_ascii=False))
        return 0
    if nachhoeren_aus_eingabe(prompt):
        # Vor gesprochen_vergessen: Die Eingabe ist keine Antwort, und sonst fiele gerade das
        # Verpasste dieser Sitzung aus der Liste
        _aus_settings()
        satz = f"Gesprächsmodus: {nachhoeren_starten()[1]}"
        print(json.dumps({"decision": "block", "reason": satz}, ensure_ascii=False))
        return 0
    # /sprechen ganz geht an Claude (sprechen.md, „Bei ganz“), außer niemand hörte die Antwort
    ganz = ganz_aus_eingabe(prompt)
    satz = ganz_sperre(prompt, sitzung, eingabe) if ganz else ""
    if satz:
        print(json.dumps({"decision": "block", "reason": satz}, ensure_ascii=False))
        return 0
    stoppwort = ist_stoppwort(prompt)
    if not stoppwort:
        # Ein Stoppwort beginnt keinen Zug; was hier verpasst ist, bleibt nachhörbar
        gesprochen_vergessen(sitzung)
    angesagt_vergessen(sitzung)
    abgebrochen_vergessen(sitzung)
    ganz_vergessen(sitzung)
    if ganz:
        ganz_merken(sitzung)
    neu = modus_aus_eingabe(prompt)
    if neu and sitzung:
        try:
            modus_schreiben(sitzung, neu)
        except OSError as e:
            log.error("Modus nicht festgehalten: %s", e)
    # Eine neue Eingabe lässt die laufende Antwort zu Ende sprechen; die nächste reiht sich
    # dahinter ein. Nur ein Stoppwort oder SPRECHEN_UNTERBRECHEN=1 bricht ab
    if not stoppwort and (neu or modus_lesen(sitzung)) in ("an", "datei"):
        # Ist der Dienst nach dem Leerlauf beendet, lädt er das Modell, während Claude
        # schreibt, statt erst mit der Antwort
        vorstarten()
    if stoppwort or os.environ.get("SPRECHEN_UNTERBRECHEN") == "1":
        ausgabe_stoppen(sitzung, ["--quelle", sitzung] if sitzung else [],
                        os.environ.get("SPRECHEN_ENTFERNT", ""), fremd=stoppwort)
    if stoppwort:
        # Claude bekommt das Stoppwort nicht; der Grund steht nur für den Nutzer da
        print(json.dumps({"decision": "block", "reason": "Gesprächsmodus: Ausgabe gestoppt."},
                         ensure_ascii=False))
    return 0


def _hook_notification(eingabe: dict, sitzung: str) -> HookAnsage:
    """Notification: Claude wartet, der Satz dazu und davor die Marke, falls sie noch offen ist."""
    text = hinweis(eingabe)
    # Erst die Antwort, dann der Satz, warum Claude wartet; hinweis prüft den Modus
    marke, wunsch = offene_marke(eingabe) if text else ("", "")
    if (text and eingabe.get("notification_type") == "permission_prompt"
            and kuerzlich_angesagt(sitzung)):
        # frage oder freigabe hat schon angesagt. Eine Marke, die dort noch nicht im
        # Transkript stand (transkript_abwarten lief ab), klingt hier allein
        log.info("Hinweis ohne festen Satz: Rückfrage oder Freigabe schon angesagt")
        text = ""
    return HookAnsage(" ".join(t for t in (marke, text) if t), marke, wunsch, vorrang=bool(text))


def _hook_warten(eingabe: dict, sitzung: str, ereignis: str) -> HookAnsage:
    """Rückfrage (frage) und Freigabe (freigabe): sofort ansagen, worauf Claude wartet."""
    # Wie Notification, nur sofort und mit Frage oder Grund; Notification schweigt danach
    text = ansage_beim_warten(eingabe, ereignis)
    if not text:
        return HookAnsage()
    ergebnis: dict = {}
    aufruf = ""
    warten = FREIGABE_WARTEN if ereignis == "freigabe" else TRANSKRIPT_WARTEN
    frist = time.monotonic() + warten
    transkript = transkript_abwarten(eingabe, warten)
    if _UHR is not None:
        _UHR.marke("transkript")
    marke, wunsch = offene_marke(eingabe)
    if marke:
        text = f"{marke} {text}"
    if ereignis == "frage":
        ergebnis = ergebnis_der_frage(eingabe)
    elif marke:
        # Vor einer Freigabe ist die Marke oft eine fertige Antwort des Hauptfadens, und
        # Stop spricht sie nicht noch einmal: Sie soll nicht mit dem Befehl abbrechen.
        # Die Suche hält hier nur fest, dass der Aufruf vergeben ist, und ob er abgelehnt ist
        aufruf = ergebnis_der_freigabe(eingabe, _GESTARTET[0], time.monotonic())[0]
        if aufruf != "abgelehnt":
            aufruf = "marke"
    elif transkript == "subagent" and not eingabe.get("agent_id"):
        # Welcher Subagent fragt, ist offen; im Hauptfaden stünde der Aufruf nie, und das
        # Warten dort hielte nur die Ansage auf
        aufruf = "keiner"
    else:
        if transkript in ("haupt", "subagent"):
            # Ein gleicher Aufruf steht schon da. Zählt er nicht (zu alt, schon fertig),
            # kommt meist kein neuer mehr, und das Warten hielte nur die Ansage auf
            frist = min(frist, time.monotonic() + AUFRUF_NACHWARTEN)
        elif transkript == "fehler":
            frist = time.monotonic()  # nicht lesbar, Warten hilft nicht
        aufruf, ergebnis = ergebnis_der_freigabe(eingabe, _GESTARTET[0], frist)
        if aufruf == "keiner" and transkript == "zeitablauf":
            ergebnis = ergebnis_spaeter(eingabe, _GESTARTET[0])
            aufruf = "spaeter" if ergebnis else aufruf
    if aufruf == "abgelehnt":
        # Claude wartet auf niemanden. Eine Marke davor klingt trotzdem, als gewöhnliche Antwort
        # und bis zum Ende
        protokollieren(f"Freigabe nicht angesagt: Befehl schon abgelehnt ({_kennung(sitzung)})")
        return HookAnsage(marke, marke, wunsch, transkript=transkript, aufruf=aufruf)
    # Erst hier: Bleibt der Hook still, behält Notification seinen Satz. Es kommt rund 6 s nach dem
    # Dialog, die Suche dauert höchstens TRANSKRIPT_WARTEN
    angesagt_merken(sitzung)
    return HookAnsage(text, marke, wunsch, vorrang=True, transkript=transkript, ergebnis=ergebnis,
                      aufruf=aufruf)


def _hook_abbruch(eingabe: dict) -> HookAnsage:
    """StopFailure: Die Antwort endete mit einem Fehler."""
    # StopFailure statt Stop: Eine Marke, die vor dem Fehler im Zug stand und noch nicht
    # klang, kommt zuerst. Kein Warten auf das Transkript, sie stammt aus einer früheren,
    # abgeschlossenen Antwort. last_assistant_message ist hier der Fehlertext
    text = abbruch_ansage(eingabe)
    if not text:
        return HookAnsage()
    marke, wunsch = offene_marke(eingabe)
    if marke:
        text = f"{marke} {text}"
    return HookAnsage(text, marke, wunsch)


def _hook_stop(eingabe: dict, sitzung: str) -> HookAnsage:
    """Stop (in den Kommentaren der Stop-Zweig): die Sprechmarke der fertigen Antwort, ohne Marke
    der Ersatzsatz."""
    if modus_lesen(sitzung) in ("aus", "datei"):
        # Eine Marke trotz /sprechen aus, etwa zitiert; im Datei-Modus käme sie doppelt
        return HookAnsage()
    marke = fuer_verlauf = ""
    antwort = str(eingabe.get("last_assistant_message", ""))
    # Die Antwort auf /sprechen ganz ist nur der Satz „Ich lese … vor“; nochmal --ganz soll
    # danach weiter die Antwort davor finden
    if not ganz_einloesen(sitzung):
        fuer_verlauf = antwort
    gefunden = marke_finden(antwort)
    text = gefunden or ""
    wunsch = marke_stimme(antwort)
    if text and gesprochen_von(sitzung, text) == GESPROCHEN_HINWEIS:
        # Die Marke stand vor einer Rückfrage und klang schon; danach kam kein neuer Text.
        # Kein Ersatzsatz: Er sagte „Fertig“, obwohl die Antwort schon gesprochen ist. Den
        # Eintrag schrieb der Hook der Rückfrage, die ganze Antwort kommt erst jetzt
        log.info("Marke schon vor der Rückfrage gesprochen")
        gesprochen_merken(sitzung, text, GESPROCHEN_STOP)
        verlauf_ergaenzen(sitzung, text, fuer_verlauf)
        return HookAnsage()
    if text:
        gesprochen_merken(sitzung, text, GESPROCHEN_STOP)
        marke = text
    if text and geheimnis_verdacht(text):
        # Weder gesprochen noch in den Verlauf, auch nicht als ganze Antwort (Solo schreibt den
        # Ersatzsatz hinein); er sagt, dass es fertig ist
        protokollieren(f"{VERDACHT_MARKE} ({_kennung(sitzung)})")
        text, marke, fuer_verlauf = ERSATZ, "", ""
    projekt_name = projekt(eingabe)
    if (projekt_name and not os.environ.get("SPRECHEN_ENTFERNT")
            and projekt_stumm_bis(projekt_name) is not None):
        # Rechnet dieses Gerät, liegt die Datei hier; die Marke kommt in den Verlauf, damit
        # sie sich nachhören lässt, ein Ersatzsatz klingt auch nicht. Im Fernbetrieb prüft
        # der Rechner dort (PROJEKT_VARIABLE)
        if marke:
            verlauf_merken(eingabe, marke, projekt_stimme(eingabe, wunsch), still=STILL_PROJEKT,
                           antwort=fuer_verlauf)
        log.info("Projekt %s ist stumm, die Antwort bleibt still", projekt_name)
        return HookAnsage()
    if projekt_name:
        os.environ[PROJEKT_VARIABLE] = projekt_name
    if not text and not pausiert(eingabe) and gespraechsmodus(eingabe) == "an":
        # Die Zeile zählt, wie oft Claude die Marke vergisst; eine Marke, die nur als
        # Beispiel dasteht (marke_finden), zählt getrennt
        if gefunden == "":
            grund = "Leere Sprechmarke"
        elif MARKE.search(antwort):
            grund = "Sprechmarke nur als Beispiel (Codeblock oder Erwähnung)"
        else:
            grund = "Antwort ohne Sprechmarke"
        protokollieren(f"{grund}, Ersatzsatz ({_kennung(sitzung)})")
        text = ERSATZ
        # Mit Eintrag, damit sich gerade diese Antwort ganz vorlesen lässt
        marke = ERSATZ if fuer_verlauf else ""
    return HookAnsage(text, marke, wunsch, fuer_verlauf=fuer_verlauf)


def _aussprechen(zu_sagen: HookAnsage, ereignis: str, eingabe: dict, sitzung: str) -> None:
    """Die Ansage eines Hooks an den Dienst geben, dazu die Zeile der Kette."""
    # Stop, Rückfrage, Freigabe und Abbruch kommen erst, wenn die Sitzung weitergegangen ist:
    # Ihre ältere Rückfrage oder Freigabe ist dann beantwortet, der Dienst beendet sie
    # (--abloesen). Die Freigabe eines Subagenten kann dann noch offen sein, der Dienst
    # verschont sie deshalb (--subagent). Notification nicht, sie trägt die Marke einer offenen
    # Rückfrage. Ebenso nicht die Marke vor einem schon abgelehnten Befehl: Die Freigabe eines
    # anderen Aufrufs ist dann womöglich noch offen, und kein neuer Satz nennt sie
    abgelehnt = zu_sagen.aufruf == "abgelehnt"
    abloesen = _GESTARTET[0] if ereignis in ABLOESEN_EREIGNISSE and not abgelehnt else 0
    subagent = ereignis == "freigabe" and not abgelehnt and (
        bool(eingabe.get("agent_id")) or zu_sagen.transkript == "subagent")
    sprechen_lassen(eingabe, zu_sagen.text, zu_sagen.marke, zu_sagen.vorrang,
                    antwort=zu_sagen.fuer_verlauf, abloesen=abloesen,
                    wunsch=zu_sagen.wunsch, ergebnis=zu_sagen.ergebnis, subagent=subagent)
    if _UHR is not None and "uebergabe" in _UHR.marken:
        kette_melden(_UHR, ereignis, sitzung, eingabe, zu_sagen.transkript, zu_sagen.aufruf,
                     zu_sagen.ergebnis.get("id"))
    if zu_sagen.ergebnis.get("spaeter"):
        kennung = kennung_nachreichen(eingabe, _GESTARTET[0], Path(zu_sagen.ergebnis["spaeter"]))
        if _UHR is not None:
            _UHR.marke("kennung")
            _UHR.zeile("nachgereicht", werkzeug_id=kennung,
                       aufruf="gefunden" if kennung else "keiner")


def main() -> int:
    global _UHR
    bundle_abschirmen()
    utf8_unter_windows()
    # Was dieses Skript an sprechen.sh gibt, merkt es selbst oder will es nicht im Verlauf
    # (nochmal); sprechdienst.py schreibt dann keinen zweiten Eintrag
    os.environ[VERLAUF_GEMERKT] = "1"
    # Das Merkmal einer fertigen Antwort setzt nur der Stop-Zweig. Ein Wert aus settings.json oder
    # aus der Umgebung von Claude Code ließe sonst Rückfragen schweigen; abspielen erbt ihn vom
    # Stop-Hook und braucht ihn. Ebenso das Merkmal für Solo, das nur sprechen_lassen setzt
    if sys.argv[1:2] != ["abspielen"]:
        os.environ.pop(PROJEKT_VARIABLE, None)
        os.environ.pop(HERKUNFT_VARIABLE, None)
    ergebnis = _befehl(sys.argv[1:])
    if ergebnis is not None:
        return ergebnis
    parser = argparse.ArgumentParser(description="Claude-Code-Hooks für den Sprechdienst")
    # abspielen ist intern: der Hintergrundprozess des Fernbetriebs
    parser.add_argument("ereignis", choices=["stop", "prompt", "start", "notification",
                                             "frage", "freigabe", "abbruch", "pruefen",
                                             "abspielen", "taste-stopp", "taste-stumm"])
    try:
        args = parser.parse_args()
    except SystemExit:
        # argparse endet bei falschem Argument mit Exit 2, und Exit 2 bei UserPromptSubmit
        # verwirft jede Eingabe. Ein Tippfehler im Hook-Eintrag (etwa "Stop") darf das nicht
        return 0
    logging.basicConfig(stream=sys.stderr, level=logging.INFO, format=LOG_FORMAT,
                        datefmt=LOG_ZEIT)
    konfig_anwenden(melden=args.ereignis != "pruefen")

    if args.ereignis == "pruefen":
        modul = _einrichtung(sys.argv[1:])
        return modul.pruefen() if modul else 1
    # Tastenkürzel lesen kein stdin: Eine Kurzbefehle-App reicht womöglich nichts herein
    if args.ereignis == "taste-stopp":
        return taste_stopp()
    if args.ereignis == "taste-stumm":
        return taste_stumm()
    if args.ereignis in KETTE_EREIGNISSE:
        _UHR = Stoppuhr()

    try:
        eingabe = json_lesen(sys.stdin.read())
    except ValueError:
        eingabe = {}
    if not isinstance(eingabe, dict):
        eingabe = {}
    if _UHR is not None:
        _UHR.marke("stdin")

    # Ein Dienst ohne Nutzer, der die Einstellungen des Nutzers lädt: kein Modus, kein Ton, und
    # ein „Psst“ in seiner Eingabe geht an Claude. stdin ist gelesen, damit Claude Code beim
    # Schreiben nicht auf ein geschlossenes Rohr trifft
    if os.environ.get("SPRECHEN_AUS") == "1" and args.ereignis != "abspielen":
        return 0

    # Hooks gelten meist global. Ohne Sitzungskennung bräche eine Eingabe in einer zweiten
    # Sitzung die Antwort der ersten ab
    sitzung = str(eingabe.get("session_id") or "")

    if args.ereignis == "abspielen":
        try:
            return abspielen(eingabe)
        except (OSError, KeyError, TypeError) as e:
            log.error("Wiedergabe gescheitert: %s", e)
            return 1

    if args.ereignis == "start":
        return _hook_start(eingabe, sitzung)
    if args.ereignis == "prompt":
        return _hook_prompt(eingabe, sitzung)
    if args.ereignis == "notification":
        zu_sagen = _hook_notification(eingabe, sitzung)
    elif args.ereignis in ("frage", "freigabe"):
        zu_sagen = _hook_warten(eingabe, sitzung, args.ereignis)
    elif args.ereignis == "abbruch":
        zu_sagen = _hook_abbruch(eingabe)
    else:
        zu_sagen = _hook_stop(eingabe, sitzung)
    if zu_sagen.text:
        _aussprechen(zu_sagen, args.ereignis, eingabe, sitzung)
    return 0


def kette_melden(uhr: Stoppuhr, ereignis: str, sitzung: str, eingabe: dict,
                 transkript: str, aufruf: str = "", gefunden: str | None = None) -> None:
    """Zeile der Kette für diesen Hook. Werkzeug und tool_use_id nur bei Rückfrage und Freigabe:
    Name und Kennung des Aufrufs, nichts aus tool_input. aufruf sagt bei einer Freigabe, ob der
    Hook ihren Aufruf fand (ergebnis_der_freigabe), ihn nachreicht (spaeter, dann folgt eine Zeile
    nachgereicht) oder wegen einer Marke nicht nennt; gefunden ist dessen Kennung, denn
    PermissionRequest nennt keine. permission_mode ist der Modus der Sitzung: Er soll zeigen, wer
    die Freigaben erteilt, deren Befehl schon nach einer Sekunde fertig ist."""
    werkzeug = werkzeug_id = modus = None
    if ereignis in ("frage", "freigabe"):
        name, kennung = eingabe.get("tool_name"), gefunden or eingabe.get("tool_use_id")
        werkzeug = name[:100] if isinstance(name, str) else None
        werkzeug_id = kennung[:100] if isinstance(kennung, str) else None
        modus = eingabe.get("permission_mode")
        modus = modus[:40] if isinstance(modus, str) else None
    uhr.zeile("hook", ereignis=ereignis, sitzung_k=_kennung(sitzung), werkzeug=werkzeug,
              werkzeug_id=werkzeug_id, transkript=transkript, aufruf=aufruf,
              permission_mode=modus)


if __name__ == "__main__":
    sys.exit(main())
