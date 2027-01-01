"""
sprechdienst.py - Qwen3-TTS als Sprechdienst: Text rein, Sprache sofort aus dem Lautsprecher

Wird von sprechen.sh aufgerufen und läuft im venv .venv dieses Ordners, in der Mac-App im
Python ihres Bundles. Gedacht für kurze Texte, die sofort hörbar sein sollen, etwa die
Antworten eines KI-Assistenten. Für lange Texte bleibt vorlesen.sh der Weg (MP3, Fortsetzen
nach Abbruch).

Usage:
    .venv/bin/python werkzeuge/sprechdienst.py [-v STIMME] [-t TEMPO] [--lauter DB] [--mit-atem]
        [--warten | --liefern | --datei] [--quelle ID [--ansage TEXT]] [--vorrang]
        [--abloesen MS] [--subagent] [--zwischen MS] [--fest TEIL]
        [(--bis-ergebnis ID | --kennung-aus DATEI) --transkript DATEI [--nur-erfolg]
        [--ergebnis-ab MS]] [TEXT | -]
    .venv/bin/python werkzeuge/sprechdienst.py --markiert [-v STIMME] [-t TEMPO] [--quelle ID]
        [TEXT | -]
    .venv/bin/python werkzeuge/sprechdienst.py --stopp [--quelle ID [--sonst-aktuell]
        | --markiert] | --status
    .venv/bin/python werkzeuge/sprechdienst.py --beenden | --vorstart
    .venv/bin/python werkzeuge/sprechdienst.py --projekte | --projekt-stumm NAME FRIST
        | --projekt-laut NAME | --projekte-laut | --projekt-solo NAME [FRIST]
        | --projekt-solo-aus NAME | --solo-aus

Aufbau:
    - Ein Dienst hält das Modell geladen und lauscht auf einem Unix-Socket
      (SPRECHDIENST_SOCKET, Vorgabe DEFAULT_SOCKET: auf dem Mac unter ~/Library/Caches/stimmwerk,
      unter Linux unter ~/.cache/stimmwerk). Der erste Aufruf startet ihn im Hintergrund; nach
      LEERLAUF Sekunden ohne Auftrag beendet er sich und gibt den Speicher wieder frei (auf der
      Grafikkarte unter Linux bis rund 7 GB, gemessen 30.11.2026). Als Auftrag zählt nur
      sprich, nicht stopp oder status. SPRECHDIENST_LEERLAUF in der Umgebung oder in der
      Einstellungsdatei des Hook-Skripts setzt eine andere Zeit (leerlauf_vorgabe).
    - Der Aufruf kehrt zurück, sobald der Auftrag angenommen ist (außer mit --warten).
      Aufträge werden der Reihe nach gesprochen; --stopp bricht die laufende Ausgabe ab
      und verwirft die Warteschlange. Mit --quelle tragen Aufträge eine Kennung des
      Aufrufers, und --stopp --quelle trifft nur dessen Aufträge. --ansage nennt den
      Aufrufer, wenn zuletzt ein anderer sprach.
    - --vorrang (Rückfragen und Freigaben des Hook-Skripts) stellt einen Auftrag vor die
      wartenden anderer Quellen und nimmt die wartenden seiner Quelle mit (Warteschlange).
      Eine Antwort, die gerade klingt, redet aus, der Vorrang folgt direkt danach (_ausreden).
      Liegt AUSREDEN_AUS neben LETZTE_PCM (ausreden aus im Hook-Skript), hält eine Antwort einer
      anderen Quelle, die der Dienst selbst spielt, stattdessen nach dem Satz an, der klingt
      (_anhalten): Was im Puffer des Players noch nicht begonnen hat, nimmt er dort heraus und
      reiht es mit dem ungerechneten Rest als Fortsetzung hinter den Vorrang, samt fertigem Ton.
      Der Dienst rechnet schneller, als er spricht (M4 Pro 0,43 der Spieldauer), deshalb liegt
      oft schon die ganze Antwort im Puffer; geprüft wird vor jedem Satz und beim Ablaufen
      (_ablaufen). Greift auf audio_buffer, buffer_lock und drain_event des AudioPlayer von
      mlx-audio zu (geprüft mit 0.6.1 und 0.6.12); fehlen sie, hält er nur vor dem nächsten
      Satz an.
    - --abloesen MS (Stop, Rückfrage, Freigabe und Abbruch des Hook-Skripts, MS ist der Start des
      Hooks in Epoch-ms) beendet die Aufträge mit Vorrang derselben Quelle, die älter sind: Sie
      sind erledigt, denn die Sitzung ist weitergegangen. Getroffen werden wartende, der
      abgeholte und der, den der Dienst gerade selbst spielt (_abloesen); ein später
      eintreffender älterer Vorrang endet bei der Übernahme (_uebernehmen). Gewöhnliche Antworten
      und gelieferte Aufträge bleiben. Gemessen 08. bis 17.12.2026: Rückfragen klingen im Median
      29 s, und in 49 Fällen kam der nächste Auftrag derselben Sitzung, während ihre Ansage noch
      klang (Backlog B15). Mit --subagent (Freigabe eines Subagenten) bleibt ein Auftrag, wenn
      der Hauptfaden weitergeht; ihn löst nur ein Auftrag ab, der selbst --subagent trägt.
    - --zwischen MS weist einen Zwischensatz des Hook-Skripts aus („Ich schaue kurz nach“, MS wie
      bei --abloesen). Er wartet wie eine Antwort und hat keinen Vorrang. Solange er nicht klingt,
      beenden ihn ein Auftrag mit --abloesen und ein jüngerer Zwischensatz derselben Quelle, und
      nach ZWISCHEN_HOECHSTENS verfällt er; klingt er schon, spielt er zu Ende.
    - --markiert spricht Text, den der Nutzer in einem anderen Programm markiert hat (Dienst der
      Mac-App, Vorlesen.swift), vor allem anderen (_markiert_annehmen). Der Weg ist die Pause mit
      dem Grund MARKIERT: Sie blendet aus und legt zurück, was noch nicht klang, samt einer
      klingenden Rückfrage; eine klingende Antwort endet (_klingende_beenden). Sobald der Sprecher
      frei ist, endet die Pause, mit ihr eine von Hand, die davor begann. Der Stummschalter und
      NUR_KOPFHOERER gelten nicht, außer jemand schaltet danach stumm (_schweigt). Derselbe Text
      noch einmal beendet ihn, ein anderer ersetzt ihn. Der Aufrufer fügt Umbrüche zusammen und
      lässt Webadressen weg (pdf_zu_text.markierten_text_aufbereiten). LETZTE_PCM und Verlauf
      bleiben unberührt, das Protokoll nennt nur Längen (qwen.zitat).
    - --bis-ergebnis ID --transkript DATEI (Rückfragen, Pläne und Freigaben des Hook-Skripts)
      beendet den Auftrag, sobald im Transkript das Ergebnis des Werkzeugaufrufs ID steht: Die
      Rückfrage ist beantwortet, der freigegebene Befehl fertig. Ein eigener Faden sieht alle
      ERGEBNIS_TAKT Sekunden nach, solange der Auftrag wartet oder klingt (_ergebnis_abwarten),
      und trifft nur ihn (_erledigen). Ohne gefundenes Ergebnis spielt er wie sonst zu Ende.
      --nur-erfolg übergeht ein Ergebnis mit Fehler: Einen Plan beendet T3 Code sofort so, lange
      vor der Entscheidung. --ergebnis-ab MS übergeht ein Ergebnis von vor MS: Bei einer Freigabe
      gehört es zu einem früheren gleichen Befehl und kam nur verspätet ins Transkript. Ein Fehler
      zählt schon ABLEHNUNG_VORLAUF davor: Claude Code hat den Befehl dann selbst abgelehnt.
      --kennung-aus DATEI statt --bis-ergebnis: Der Aufrufer kennt ID noch nicht und schreibt sie
      nach DATEI, sobald er sie hat. Claude Code legt einen Aufruf erst mit dem Ende der ganzen
      Antwort im Transkript ab (gemessen 24.12.2026 mit 2.1.356), die Freigabe klingt da schon.
    - --fest nennt einen festen Teil des Textes, etwa „Claude wartet auf deine Freigabe für
      einen Befehl:“. Der Dienst rechnet ihn einmal, prüft die Aufnahme und legt sie im Vorrat
      unter VORRAT_ORDNER ab; danach spielt er ihn ohne Rechnen (vorrat.py, _plan_mit_vorrat).
    - Der Text wird in Sätze geteilt und Satz für Satz erzeugt, während der vorige
      schon klingt. Kurze Sätze werden mit dem nächsten zusammengefasst, sonst klingt
      die Ausgabe abgehackt. Erzeugung, Kontrolle je Stück und Stimmklon kommen aus
      qwen.py, damit es nur einen Qwen-Weg gibt.
    - Ein Wort in eckigen Klammern steht für einen aufgenommenen Laut der Stimme, etwa [lachen]
      (laute.py). Er wird ein eigenes Stück mit fertigem Ton (_mit_lauten), so laut wie die
      Sprache; Anhalten, Pause, Liefern und LETZTE_PCM behandeln ihn wie einen Satz. Hat die
      Stimme ihn nicht, entfällt die Klammer. Ein kurzer Satzteil daneben wird mit einem Füllsatz
      gerechnet, der wieder abgeschnitten wird (laute.kurz_sprechen).
    - [ernst] vor einem Satz gibt diesem Satz einen ernsteren Tonfall: Er entsteht aus der
      Zusatzreferenz <stimme>/ernst.wav (laute.tonfall_teilen). Hat die Stimme keine, entfällt
      die Klammer.
    - Streaming (Strom, ab mlx-audio 0.6.4, nicht unter Windows, nur bei Tempo 1): Jeder Satz
      kommt in Blöcken zu 0,32 s, der erste Ton nach 0,7 bis 0,9 s statt nach dem ganzen ersten
      Satz. Atem und Limiter rechnen über ein Fenster, der Dienst startet den Player selbst,
      auch nach einem Unterlauf. Ohne Streaming bleibt es beim ersten Auftrag nach dem Laden,
      bei festen Sätzen und wenn der Dienst zuletzt zu langsam rechnete (STROM_HOECHSTENS).
    - Klingt ein Satz nach einem fremden Sprecher, rechnet der Dienst ihn neu, bevor er zu hören
      ist (_stimme_fremd, nicht unter Windows). Die Zeile Auftrag nennt die Werte der
      gesprochenen Sätze in stimme, die der verworfenen in stimme_fremd. Verglichen wird beim
      Streaming nur der Anfang; Sätze unter 1,5 s, Laute und Satzteile neben einem Laut bleiben
      ungeprüft.
    - Tempo wie in vorlesen.sh über ffmpeg atempo (Tonhöhe bleibt gleich); ohne ffmpeg
      rechnet es wsola in numpy. Atem wie dort über atem.py abgesenkt; --mit-atem lässt ihn
      unverändert. Die Gewichte der Erkennung lädt der Dienst beim Start nach dem Modell
      (ladezeit_s enthält sie). Fehlen sie (etwa ohne Netz und ohne Cache), spricht der Dienst
      mit Atem, und der Status meldet "atem": "fehlt" oder "fehler".
    - --lauter DB hebt die Stimme an, etwa gegen Musik im Hintergrund; ein Limiter in numpy
      hält die Spitzen unter LIMIT_DB (anheben, ohne ffmpeg). Ohne die Option bleibt der
      Pegel wie erzeugt.
    - Im Bundle der App liegt neben dem Kern VERSION. Ändert sie sich, weil ein Update das
      Bundle ersetzt hat, endet der Dienst, sobald er KERN_RUHE Sekunden nichts zu tun hatte;
      der nächste Auftrag startet den neuen Stand.
    - Jedes Ende steht mit Grund im Protokoll („Dienst … endet: …“, _dienstende_melden), bei
      --beenden mit dem aufrufenden Prozess und seinen Vorfahren (stillstand.absender). Folgt auf
      einen Start keine solche Zeile, stürzte der Dienst ab oder bekam SIGKILL.
    - Wiedergabe über den AudioPlayer von mlx-audio (sounddevice, gepuffert), auf dem Gerät aus
      SPRECHEN_AUSGABE (ausgabe_waehlen), sonst dem Standardgerät. Lässt sich der Stream nicht
      öffnen, startet der Dienst PortAudio einmal je Auftrag neu und versucht es noch einmal;
      eine Folge solcher Aufträge meldet er als gestört (AUSGABE_NEUSTART).
    - Unter macOS folgt er dem Standardgerät: PortAudio liest die Geräte nur beim Start. Eine Wache
      (_ausgabe_wache) fragt über kopfhoerer.py, wohin der Ton jetzt ginge, und zwischen zwei
      Aufträgen startet der Dienst PortAudio neu, wenn das nicht mehr stimmt (_ausgabe_folgen).
      Was schon klingt, bleibt auf seinem Gerät.
    - Liegt die Datei NUR_KOPFHOERER neben STUMM (kopfhoerer an im Hook-Skript, Menü der App),
      spricht er nur, solange der Ton auf einem Kopfhörer landet, auch Rückfragen. Geprüft wird
      vor dem Rechnen (_kopfhoerer_still) und vor jedem Öffnen eines Streams (_ausgabe_pruefen);
      ohne frische Antwort bleibt es still. So ein Auftrag endet mit grund still und gilt im
      Verlauf als verpasst. Lieferungen prüft das Gerät, das spielt.
    - Kehrt ein Aufruf an die Tonausgabe nicht zurück, hängt der Neustart von PortAudio oder kommt
      ein eigener Auftrag nicht weiter (stillstand.py: AUFRUF_FRIST, FORTSCHRITT_FRIST), startet
      der Dienst sich neu (_aufsicht, _erholen): Er legt einen Mitschnitt neben das Protokoll,
      schreibt die wartenden Aufträge nach sprechdienst.uebergabe neben dem Socket, startet einen
      Nachfolger und endet ohne Aufräumen. Der Nachfolger liest die Datei, löscht sie und spricht weiter. Lieferungen an
      andere Geräte brechen dabei ab. --beenden kommt auch dann zum Ziel (beenden).
    - Die Tonausgabe lädt getrennt vom Modell (_ton_importieren), denn ihr Import wartet auf
      coreaudiod. Fehlt sie nach stillstand.TON_WARTEN noch, ist der Dienst trotzdem bereit und
      bedient Lieferungen; lokale Aufträge warten auf sie, höchstens MIKROFON_HOECHSTENS,
      Rückfragen MIKROFON_HOECHSTENS_VORRANG. Ob coreaudiod hängt, prüft unter macOS eine Probe in
      einem eigenen Prozess (stillstand.CoreAudio); der Dienst meldet es und startet coreaudiod
      nie selbst neu. Solange es hängt, endet er nicht im Leerlauf, und --warten endet mit Fehler.
    - Mit --liefern spielt der Dienst nichts ab, sondern schreibt den Ton Satz für Satz als
      16-Bit-PCM (24 kHz, mono) nach stdout. Über ssh aufgerufen, rechnet so ein Mac oder ein
      Linux-Rechner mit NVIDIA-Karte für ein anderes Gerät, das den Ton selbst abspielt;
      Warteschlange und Stopp je Quelle gelten weiter. Kommt ein solcher Aufruf über ssh und mit
      --quelle, schreibt er den Text in den Verlauf dieses Rechners (fremden_auftrag_merken),
      damit die Antworten der anderen Geräte auch hier im Menü der App stehen; eine Wiederholung
      aus dem Verlauf (Quelle VERLAUF_QUELLE oder NACHHOEREN_QUELLE) nicht.
      Mit --datei legt der Aufruf den Ton als MP3 (über soundfile, sonst als WAV) in
      DATEI_ORDNER ab und gibt den Pfad aus, für Oberflächen, die eine Audiodatei in der
      Antwort abspielen (etwa T3 Code am Handy). Was der Dienst selbst abspielt, legt er als
      PCM in LETZTE_PCM ab, auch abgebrochen; das Tastenkürzel „Nochmal“ des Hook-Skripts
      spielt es erneut.
      Liegt daneben die Datei STUMM (/sprechen stumm des Hook-Skripts), spielt er nichts
      selbst ab und beendet solche Aufträge vor dem nächsten Satz; --liefern bleibt. Nennt
      ihre zweite Zeile eine Frist, die vorbei ist, gilt sie nicht mehr (_stumm).
      Projekte auf Zeit stumm (Datei STUMM_PROJEKTE daneben, eine Zeile FRIST<TAB>NAME je
      Projekt, geschrieben vom Hook-Skript): Ein Aufruf mit dem Merkmal einer fertigen Antwort
      (Umgebung PROJEKT_VARIABLE, nur aus dem Stop-Zweig des Hook-Skripts, über ssh als env
      davor) nimmt sie in einem stummen Projekt gar nicht an und endet mit STUMM_PROJEKT_RC,
      noch vor dem Start des Dienstes; über ssh vermerkt er sie im Verlauf. Im Dienst trägt der
      Auftrag das Projekt (Feld projekt), und ein wartender Auftrag, dessen Projekt inzwischen
      stumm ist, endet bei der Übernahme (_projekt_still); was schon klingt, spielt zu Ende.
      Solo (Datei SOLO_PROJEKTE daneben, gleiche Zeilen, eine Frist für alle): Ein Aufruf mit
      dem Merkmal HERKUNFT_VARIABLE (jede Ansage einer Sitzung, auch Rückfragen und Freigaben)
      oder, von einem Hook ohne Solo, PROJEKT_VARIABLE, dessen Projekt nicht in der Liste
      steht, wird nach der Stummliste ebenso nicht angenommen und endet mit SOLO_RC, ohne
      HERKUNFT_VARIABLE mit STUMM_PROJEKT_RC, den ein älterer Hook kennt. Im Dienst trägt der
      Auftrag das Feld herkunft, _projekt_still verwirft ihn ebenso bei der Übernahme, und ein
      wartender stiller Auftrag hält keine Antwort an (_vorrang_wartet).
      --projekte, --projekt-stumm, --projekt-laut, --projekte-laut, --projekt-solo,
      --projekt-solo-aus und --solo-aus lesen und schalten die Dateien für ein anderes Gerät,
      dessen Hook-Skript hier rechnen lässt.
      Messpunkte der Kette vom Hook bis zum ersten Ton: Das Hook-Skript gibt je Auftrag eine
      Kennung mit (Umgebung KETTE_VARIABLE, "<8 Hex> <Epoch-ms>"), der Aufruf reicht sie als
      Feld kette weiter. Der Dienst schreibt je Auftrag eine Zeile "Eingang: {...}" und genau
      eine Endzeile "Auftrag: {...}" mit grund (fertig, abgebrochen, angehalten, still,
      gestoppt, abgeloest, verfallen, fehler, uebergeben) und Zeitpunkten in ms ab dem Eingang,
      bis zum ersten hörbaren Ton am DAC (Feld ton_ms); auch ohne Kennung. Ausgewertet von
      kette.py. Hat die Stimme Zusatzreferenzen (qwen.haltungen_laden), zählt das Feld haltungen
      die Stücke je Aufnahme.
      Die Lautstärke dieses Geräts (Datei LAUTSTAERKE daneben, 0 bis 100 Prozent) wendet er
      beim Abspielen an (mit_lautstaerke) und liest sie neu, solange er spielt; Ton für
      --liefern, --datei und LETZTE_PCM bleibt unverändert.
      Solange er selbst abspielt, hält er dort auch die Sperre SPERRE, die der Player des
      Hook-Skripts nimmt. Antworten anderer Rechner, die auf diesem Gerät spielen, laufen so
      vor oder nach seiner eigenen, nicht darüber.
    - Pause bei belegtem Mikrofon, nur unter macOS und nur, solange die Datei MIKROFON neben
      STUMM liegt (mikrofon an im Hook-Skript, Menü der App): Eine Wache (_mikrofon_wache) fragt
      über mikrofon.py, ob ein anderes Programm aufnimmt (Telefonat, Meeting, Diktat). Dann
      blendet der Dienst aus, nimmt die Sätze des laufenden Auftrags samt dem, der gerade
      klingt, aus dem Puffer und reiht sie als Fortsetzung ein; danach spricht er mit dem
      angefangenen Satz von vorn weiter. In der Pause hält er SPERRE, beendet einen Player, der
      sie hält (die Antwort eines anderen Rechners), und beginnt keinen Auftrag, auch keinen
      gelieferten. Wer länger als MIKROFON_HOECHSTENS wartet, verfällt (_pause_aufraeumen).
    - Pause von Hand (--pause, --weiter, --pause-umschalten; taste-pause im Hook-Skript): dieselbe
      Pause mit eigenem Grund (pause_gruende). Beide können zugleich gelten, gesprochen wird erst,
      wenn keine mehr gilt. Sie endet spätestens nach HAND_HOECHSTENS; dann verfallen die wartenden
      Antworten, und nur die jüngste Rückfrage je Sitzung klingt noch (_hand_ablaufen). Ein Stopp
      verwirft in ihr die angehaltene Antwort, die Pause bleibt; ein Stopp für alle beendet sie.
      Ein gelieferter Auftrag verfällt in jeder Pause nach _lieferfrist. Was verfällt, vermerkt der
      Verlauf als still (--verlauf-kennung).
    - Metal steht in einer macOS-Sandbox nicht zur Verfügung. Wer den Dienst aus einer
      Sandbox heraus startet (etwa aus einem Agenten-Werkzeug), bekommt eine Fehlermeldung
      statt Sprache; Hooks oder ein Terminal starten ihn außerhalb. Unter Linux rechnet MLX
      über CUDA; ohne Karte bricht das Laden mit einer Meldung ab, statt auf der CPU zu rechnen.
    - Unter Windows (WINDOWS) rechnet qwen_gguf.py über Vulkan, und es gibt keine Unix-Sockets:
      Der Dienst lauscht auf 127.0.0.1 an einem freien Port und schreibt Port, Token und PID in
      die Datei adresse_pfad() neben dem Socket-Pfad. Jede Anfrage trägt das Token; ohne passendes
      weist er sie ab. Er spielt dort nichts selbst ab, Aufträge kommen nur mit liefern (oder
      --datei), das Hook-Skript spielt den Ton mit ffplay wie im Fernbetrieb. Ein Stopp beendet
      die Erzeugung dort schon mitten im Satz.

Protokoll: eine JSON-Zeile je Verbindung, eine JSON-Zeile als Antwort.
    {"cmd": "sprich", "text": "...", "stimme": "erzaehler", "tempo": 1.2, "lauter": 0,
     "quelle": "", "ansage": "", "mit_atem": false, "warten": false, "vorrang": false,
     "projekt": "", "herkunft": "", "fest": "", "abloesen": 0, "zwischen": 0,
     "ergebnis_datei": "", "ergebnis_id": "", "kennung_datei": "", "nur_erfolg": false,
     "ergebnis_ab": 0, "subagent": false, "verlauf_kennung": "", "kette": "",
     "kette_senden_ms": 0, "kette_dienst_gestartet": false, "markiert": false}
    {"cmd": "stopp", "quelle": "", "sonst_aktuell": false, "markiert": false} | {"cmd": "status"}
    | {"cmd": "beenden"}
    Mit "markiert" (--markiert) nennt die Antwort in "markiert", was geschah: angenommen oder
    beendet; bei stopp beendet oder nichts, quelle zählt dann nicht. Es geht nicht zusammen mit
    liefern, vorrang und zwischen. Abgewiesen wird ein solcher Auftrag bei belegtem Mikrofon und
    ohne Tonausgabe. Ein Dienst von vor dem Feld antwortet ohne es.
    {"cmd": "pause", "aktion": "an" | "aus" | "um"}: Pause von Hand. Die Antwort nennt pause (ob sie
    jetzt gilt) und grund, warum sich nichts änderte: "leer" (nichts klingt oder wartet), "fremd"
    (hier spielt ein anderer Rechner), "schon", sonst "".
    kette und die beiden Felder danach dienen nur dem Protokoll; ein kette, das nicht dem Muster
    "<8 Hex> <13 Ziffern>" folgt, übergeht der Dienst, ohne den Auftrag abzuweisen.
    Die Antwort auf status nennt zustand, fehler, ladezeit_s, spricht, warteschlange,
    letzter_auftrag, dazu version (VERSION im Bundle, im Klon leer), kern (Pfad dieser Datei)
    und atem ("lädt", "an", "fehlt", "fehler"; "ungeprüft", wenn schon das Modell nicht lud),
    dazu mikrofon mit an (Schalter), abfrage ("ok", "unbekannt", "fehlt"; "ungeprüft" vor der
    ersten Abfrage), belegt (Programme, nur in der Pause) und seit_s (Dauer der Pause oder null),
    dazu projekt: das Projekt des Auftrags, der gerade spricht, wie die Ansage es nennt (sonst ""),
    und ausreden: true, wenn eine laufende Antwort vor einem Vorrang ausredet (_ausreden),
    dazu pause (von Hand): null oder seit_ms, bis_ms (Epoch-ms), warten und rueckfragen (Aufträge
    in der Warteschlange ohne und mit Vorrang), und kopfhoerer mit an (Schalter NUR_KOPFHOERER), da
    (ob der Ton auf einem Kopfhörer landet; null: unbekannt) und geraet (Name, sonst "").
    ausgabe nennt die eigene Tonausgabe: gestoert (ab AUSGABE_GESTOERT_AB lokalen Aufträgen in
    Folge ohne Stream), fehler_in_folge, seit_ms (Epoch-ms des ersten davon oder null), meldung
    (die letzte), neustarts (geglückte Neustarts von PortAudio seit dem Start) und haengt
    (PortAudio hing beim Neustart, der Dienst öffnet keinen Stream mehr, oder der Dienst steht).
    stillstand ist null oder nennt, woran er steht: aufruf ("starten", "beenden", "abbrechen" für
    die Tonausgabe, "neustart" für den von PortAudio, "auftrag" für einen Auftrag ohne
    Fortschritt) und seit_s. core_audio nennt haengt (true: coreaudiod antwortet nicht, hier
    klingt nichts; false: es antwortet; null: nicht geprüft oder unbekannt) und seit_ms (Epoch-ms,
    mindestens seit dann, sonst null). erholt ist null oder nennt den Neustart, aus dem dieser Dienst
    hervorging: zeit_ms, aufruf und mitschnitt.
    letzter_auftrag (wie das Ergebnis mit warten) nennt unter atemzuege die abgesenkten
    Atemzüge; null heißt, es wurde nicht abgesenkt (mit_atem, Absenkung aus oder gescheitert).
    Wurde ein Auftrag für einen Vorrang angehalten, trägt sein erster Teil "angehalten": true,
    die Fortsetzung "fortsetzung": true und "teile"; das Ergebnis mit warten kommt erst nach
    der Fortsetzung und nennt deren Werte. "vorrang" mit "liefern" übergeht der Dienst.
    "abloesen" ist eine ganze Zahl (Epoch-ms, 0 aus) und wirkt nur mit "quelle": Aufträge mit
    Vorrang derselben Quelle, die älter sind, enden mit grund abgeloest. Älter heißt: früher
    nach abloesen oder zwischen, sonst nach der Uhrzeit aus kette, sonst nach dem Eingang; ein
    Wert nach dem Eingang zählt als Eingang. Ein Auftrag mit "subagent" bleibt dabei, außer der
    ablösende trägt es auch. "zwischen" (Epoch-ms, 0 aus) wirkt ebenso nur mit
    "quelle": Der Auftrag ist ein Zwischensatz (--zwischen) und endet mit grund abgeloest oder
    verfallen, wenn er nicht rechtzeitig klingt; mit "liefern" entscheidet darüber der Aufrufer.
    Er wird am Stück gerechnet und auf den Pegel der Antworten gebracht (_angleichen), die
    Korrektur je Stück steht als angleichen_db in der Endzeile.
    "ergebnis_datei" und "ergebnis_id" wirken nur zusammen und nicht mit "liefern": Steht in der
    Datei das Ergebnis dieses Werkzeugaufrufs (--bis-ergebnis), endet der Auftrag mit grund
    abgeloest und "erledigt": true; "nur_erfolg" lässt ein Ergebnis mit is_error nicht zählen,
    "ergebnis_ab" (Epoch-ms, 0 aus) keines von davor, einen Fehler ab ABLEHNUNG_VORLAUF davor.
    Statt "ergebnis_id" geht "kennung_datei": Der Dienst liest die Kennung dort, sobald sie
    dasteht (--kennung-aus).
    "verlauf_kennung" nennt den Eintrag im Verlauf, in dem der Dienst vermerkt, dass der Auftrag
    ungehört verfiel; eine Kennung, die keine ist, übergeht er.
    Unter Windows trägt jede Anfrage zusätzlich "token" aus der Adressdatei.
    Neben dem Socket liegt, solange der Dienst läuft, sprechdienst.zustand mit einer JSON-Zeile
    {"zustand": "lädt" | "bereit" | "spricht" | "fehler", "pid": ..., "version": ..., "kern": ...},
    dazu "core_audio" wie im Status, in der Pause bei belegtem Mikrofon zusätzlich
    "mikrofon_belegt": [Programme], in der Pause von Hand "pause": {"seit_ms": ..., "bis_ms": ...},
    bei gestörter oder hängender Tonausgabe
    "ausgabe_gestoert": {"seit_ms": ..., "fehler_in_folge": ...},
    solange NUR_KOPFHOERER gilt und keiner da ist, "kopfhoerer_fehlt": true,
    ersetzt bei jedem Wechsel und beim Ende gelöscht. Die Mac-App beobachtet sie; nach einem
    Absturz bleibt sie liegen, die pid zeigt dann auf keinen Prozess mehr.
    Ein stopp mit quelle bricht nur die Aufträge mit derselben quelle ab, ohne quelle alle.
    Mit sonst_aktuell trifft er, wenn die quelle nichts hat, den Auftrag einer anderen, den
    der Dienst gerade selbst abspielt. Die Antwort nennt in "getroffen", was er traf: eigene,
    aktuell, nichts, alle.
    Die ansage wird vorangestellt, wenn zuletzt eine andere quelle hörbar sprach.
    fest nennt einen festen Teil am Ende oder in der Mitte des Textes (Freigabe, Rückfrage,
    Abbruch). Er wird zu eigenen Stücken, deren Ton der Dienst nach dem ersten Rechnen im Vorrat
    ablegt und danach ohne Rechnen spielt (vorrat.py). Ist fest leer oder nicht im Text, ist
    der Vorrat aus (Datei vorrat-aus neben letzte.pcm) oder folgt nur ein Stück unter
    KURZ_ALLEIN Zeichen, läuft der Auftrag wie ohne fest.
    Mit "liefern": true (nicht zusammen mit warten) antwortet der Dienst mit der Kopfzeile
    {"ok": true, "format": "s16le", "rate": 24000, "kanaele": 1}, danach folgt roher Ton bis
    zum Ende der Verbindung.
    Fehlt ein Feld oder ist es null, gilt die Vorgabe; ein Feld mit anderem Typ als oben
    (etwa "false" als Zeichenkette für mit_atem) weist der Dienst mit ok false ab.
"""

import argparse
import collections
import contextlib
import datetime
import hashlib
import hmac
import importlib.metadata
import importlib.util
import io
import itertools
import json
import logging
import math
import os
import queue
import re
import secrets
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple

import laute
import numpy as np
import qwen
import sperre
import stillstand
import vorrat

SCRIPT = Path(__file__).resolve()
# Windows: TCP auf 127.0.0.1 mit Token statt Unix-Socket, Wiedergabe nur über liefern
WINDOWS = sys.platform == "win32"
ADRESSE_VERSUCHE = 20  # Windows: Versuche, die Adressdatei zu ersetzen, während sie offen ist
# Ablage je System. Unter Linux nicht unter XDG_RUNTIME_DIR: Die Sperre gegen einen zweiten
# Dienst liegt neben dem Socket, und über ssh, cron oder nach dem Abmelden fehlt die Variable
# oder ihr Ordner; dann liefen zwei Dienste mit je mehreren GB auf der Grafikkarte
if sys.platform == "darwin":
    CACHE_ORDNER = Path.home() / "Library" / "Caches" / "stimmwerk"
    LOG_ORDNER = Path.home() / "Library" / "Logs" / "stimmwerk"
else:
    CACHE_ORDNER = Path.home() / ".cache" / "stimmwerk"
    LOG_ORDNER = Path(os.environ.get("XDG_STATE_HOME")
                      or Path.home() / ".local" / "state") / "stimmwerk"
DEFAULT_SOCKET = CACHE_ORDNER / "sprechdienst.sock"
DEFAULT_LOG = LOG_ORDNER / "sprechdienst.log"
# Protokolle ohne Grenze wuchsen um rund 3,5 MB je Woche (Backlog E). Ab PROTOKOLL_GRENZE Bytes
# wird die Datei vor dem Start des Dienstes zu .1, die älteren rücken auf, mehr als
# PROTOKOLL_ALTE fallen weg (protokoll_kuerzen; wiedergabe.log ebenso im Hook-Skript)
PROTOKOLL_GRENZE = 2 * 1024 * 1024
PROTOKOLL_ALTE = 3
# Ausgabegerät für die eigene Wiedergabe (Name oder Nummer wie in sounddevice). Unter Linux kennt
# PortAudio nur ALSA und nimmt gern ein HDMI-Gerät; aus der Umgebung oder der Einstellungsdatei
AUSGABE_NAME = "SPRECHEN_AUSGABE"
# Tonausgabe (Backlog E, Fehler am 10.12.2026): PortAudio liest die Geräteliste nur beim Import
# von sounddevice. Bekommt ein Gerät danach eine neue Kennung (USB-Gerät aus und wieder an), meldet
# jedes Öffnen "!obj" und PaErrorCode -9986, bis der Prozess endet; am 10.12. blieb so jede lokale
# Antwort zwölf Stunden still. Scheitert das Öffnen, startet der Dienst PortAudio deshalb einmal je
# Auftrag neu und versucht es noch einmal (Dienst._portaudio_neu, AUSGABE_NEUSTART False schaltet
# das ab). Scheitern AUSGABE_GESTOERT_AB lokale Aufträge in Folge auch so, gilt die Ausgabe als
# gestört: Status, Zustandsdatei und pruefen melden es, bis ein Stream wieder aufgeht. Hängt der
# Neustart länger als PORTAUDIO_FRIST (Core Audio hing am 03.12.2026), fasst der Dienst PortAudio
# bis zu seinem Ende nicht mehr an, und die Aufsicht startet ihn als Ganzes neu (Dienst._erholen)
AUSGABE_NEUSTART = True
AUSGABE_GESTOERT_AB = 2
PORTAUDIO_FRIST = 5.0
# Wache über das Ausgabegerät (_ausgabe_wache): Sekunden zwischen zwei Abfragen (rund 4 ms), wie
# lange ein Wechsel bestehen muss, bevor der Dienst ihm folgt, und wie alt eine Antwort sein darf.
# Während AirPods kamen oder gingen, dauerte eine Abfrage aller Geräte bis 3,1 s (29.12.2026);
# deshalb wartet ein Auftrag bei eingeschaltetem NUR_KOPFHOERER so lange auf eine frische
AUSGABE_RUNDE = 0.5
AUSGABE_RUHE = 0.5
AUSGABE_FRISCH = 2.0
AUSGABE_WARTEN = 5.0
DEFAULT_TEMPO = 1.20  # wie vorlesen.sh: rund 150 Woerter pro Minute
LEERLAUF = 20 * 60  # Sekunden ohne Auftrag, danach beendet sich der Dienst
# Abweichende Leerlaufzeit (leerlauf_vorgabe): aus der Umgebung oder aus der Einstellungsdatei
# des Hook-Skripts. Die Datei liest der Dienst selbst, weil ihn auch ein anderes Gerät über ssh
# startet, und dessen Aufruf kennt sie nicht
LEERLAUF_NAME = "SPRECHDIENST_LEERLAUF"
LEERLAUF_MIN = 60.0
START_WARTEN = 15.0  # Sekunden, die ein Aufruf auf den frisch gestarteten Dienst wartet
# Startet den Dienst (_dienst_prozess) und endet sofort. Der Dienst gehört dann launchd oder init
# und nicht mehr der Sitzung, deren Hook ihn brauchte: T3 Code beendet am Ende einer Sitzung alle
# ihre Nachfahren mit SIGKILL, auch solche mit eigener Prozessgruppe, und jeden Prozess mit
# SITZUNG_VARIABLE (gelesen in 0.1.17 am 25.12.2026; am Vortag traf das den Dienst 18-mal)
ABLOESER_PY = ("import os, subprocess, sys\n"
               "subprocess.Popen(sys.argv[1:], start_new_session=True)\n"
               "os._exit(0)\n")
ABLOESER_WARTEN = 10.0  # Sekunden, gemessen rund 0,05
SITZUNG_VARIABLE = "T3CODE_CLAUDE_CLI"  # Kennzeichen der Sitzung aus T3 Code
BEENDEN_WARTEN = 10.0  # Sekunden, die --beenden auf das Ende des Dienstes wartet
# Ein hängender Aufruf an die Tonausgabe hält die Sperre des Players (stillstand.py). Damit das
# Ende trotzdem kommt: so lange wartet beenden im Dienst auf den Stopp, das Aufräumen auf den
# Player, --beenden auf die Antwort, und so lange darf der Prozess nach dem Aufräumen noch leben
BEENDEN_STOPP = 2.0
BEENDEN_PLAYER = 3.0
BEENDEN_ANTWORT = 5.0
BEENDEN_REST = 5.0
# Solange die Tonausgabe nicht geladen ist (Dienst.ohne_ton), sieht der Sprecher so oft nach ihr
# und nach wartenden lokalen Aufträgen; eine Lieferung weckt ihn sofort
OHNE_TON_RUNDE = 0.25
# So lange wartet flush darauf, dass der Stream mit leerem Puffer von selbst endet, bevor es ihn
# abbricht (Player._ausklingen). Gemessen am 24.12.2026 über BlackHole: Median 0,19 s, höchstens
# 0,34 s
FLUSH_FRIST = 0.5
KERN_RUHE = 5.0  # Sekunden ohne Auftrag, bevor der Dienst wegen eines ersetzten Kerns endet
MIN_SATZ = 40  # kuerzere Saetze werden mit dem naechsten zusammengefasst
PAUSE_SATZ = 0.25
PAUSE_ABSATZ = 0.6
MAX_ANFRAGE = 1_000_000  # Bytes je Anfrage
# Verstaerkung in dB. Die Stimmen liegen bei rund -21 LUFS, Musik bei Streamingdiensten
# bei rund -14 LUFS; +8 dB mit Limiter brachte marketing.wav auf -14 LUFS (26.11.2026)
MAX_LAUTER = 15.0
LIMIT_DB = -1.5  # Obergrenze des Limiters, Abstand zu 0 dBFS fuer Spitzen zwischen den Samples
LIMIT_VORAUS = 0.005  # Sekunden, die der Limiter vor einer Spitze absenkt (attack von alimiter)
LIMIT_RUECKGANG = 120.0  # dB je Sekunde, um die die Absenkung danach zurückgeht
WSOLA_RAHMEN = 0.04  # Sekunden je Rahmen von wsola, rund zwei Perioden einer tiefen Stimme
WSOLA_SUCHE = 0.01  # Sekunden, um die wsola einen Rahmen verschieben darf
LIEFERN_TIMEOUT = 120.0  # Sekunden, die sendall bei --liefern auf einen lesenden Aufrufer wartet
# --datei: fester Ordner, damit ein Aufruf als Ausnahme einer Sandbox nirgendwo sonst schreibt
DATEI_ORDNER = CACHE_ORDNER / "dateien"
DATEI_ALTER = 7 * 24 * 3600  # Sekunden; ältere Dateien löscht der nächste Aufruf
# Ton der letzten eigenen Ausgabe, für „Nochmal“ (claude_sprechen.py nochmal). Derselbe Ort, an
# dem ein Player unter der Sperre des Hook-Skripts mitschreibt, deshalb ~/.cache
LETZTE_PCM = Path.home() / ".cache" / "stimmwerk" / "letzte.pcm"
# Vorrat fester Ansagen (vorrat.py). Der Schalter liegt wie die übrigen Schalter des Hook-Skripts
# neben LETZTE_PCM, die Aufnahmen im Cache des Dienstes; claude_sprechen.py vorrat nennt beide
VORRAT_ORDNER = CACHE_ORDNER / "vorrat"
VORRAT_SCHALTER = LETZTE_PCM.with_name(vorrat.VORRAT_AUS)
# Schalter „Antworten ausreden lassen“ (ausreden im Hook-Skript), daneben: Liegt die Datei, hält
# ein Vorrang eine laufende Antwort einer anderen Quelle an; ohne sie redet sie aus (_ausreden)
AUSREDEN_AUS = "ausreden-aus"  # wie im Hook-Skript
# Steht nach dem festen Teil eine Beschreibung unter so vielen Zeichen, bleibt der Auftrag ein
# Text wie bisher: Allein ergab ein so kurzes Stück unter MLX mehrmals keinen Ton (im Protokoll
# bis 07.12.2026 nur bei 1 bis 19 Zeichen), mit dem festen Teil davor verschmilzt es (stuecke)
KURZ_ALLEIN = 20
# Schalter des Dämpfens (daempfen im Hook-Skript). Die Wache dämpft beim dritten Treffer im Takt
# von 0,2 s (daempfen.py TREFFER, RUNDE); ein Ton aus dem Vorrat klingt sonst schon vorher,
# ebenso ein gestreamtes Stück (Strom). Ein am Stück gerechneter Ton hat diesen Vorlauf von selbst
DAEMPFEN = "daempfen"
DAEMPFEN_VORLAUF = 0.6  # Sekunden Stille vor einem Ton aus dem Vorrat am Anfang eines Auftrags
# Streaming (Strom, qwen.synthesize_stream): ein Stück in Blöcken, der erste Ton kommt nach 0,7
# bis 0,9 s statt nach dem ganzen Stück. Erst ab dieser Version von mlx-audio, davor
# klingt der erste Block anders (mlx-audio #1067)
STROM_AB = (0, 6, 4)
# Sekunden am Ende, die erst mit dem nächsten Block hinausgehen, und Sekunden schon ausgegebener
# Ton, die Atem und Limiter mit betrachten. Gegen die Bearbeitung am Stück, mit echten Gewichten
# an zwölf Tönen (17.12.2026): mit 0,3 und 1 s in 6 Tönen bis 17 dB daneben, mit 0,6 und 3 s in 5
# Tönen 10 bis 40 ms an einem Rand eines Atemzugs, vom Betreiber als unhörbar beurteilt. Exakt
# wird es blockweise nie: Auch mit dem ganzen Stück davor setzt Respiro-en die Ränder anders,
# solange das Ende fehlt
STROM_HALTEN = 0.6
STROM_FENSTER = 3.0
# Sekunden Ton, die vor dem ersten Teil eines Auftrags beisammen sind und vor jedem Start des
# Players im Puffer liegen. Der Player selbst startet erst ab 1,5 s mal der Ankunftsrate, beim
# Streaming rund 3,6 s; nach einem Unterlauf wäre das eine Lücke von über einer Sekunde
STROM_VORLAUF = 0.5
# Höchstens so viele Sekunden Rechenzeit je Sekunde Ton (Median der letzten STROM_AUFTRAEGE
# fertigen Aufträge), sonst ohne Streaming: Rechnet der Dienst kaum schneller als die Stimme
# spricht, reißt der Ton zwischen den Blöcken ab. Auf dem Mac mini Median 0,42, p90 0,73
STROM_HOECHSTENS = 0.8
STROM_AUFTRAEGE = 10
# Fremde Stimme (_stimme_fremd): Selten spricht das Modell einen Satz mit einem anderen Sprecher.
# Verglichen wird mit der Referenz, beim Streaming an den ersten qwen.STIMME_AB_SEKUNDEN, bevor
# etwas klingt. Fremd ist ein Satz unter STIMME_FREMD, oder unter STIMME_FRAGLICH, wenn auch die
# Ähnlichkeit ohne das Gemeinsame aller Stimmen (qwen.stimmen_mitte) unter STIMME_EIGEN liegt.
# Die erste Schwelle allein ließe bei einer Frauenstimme einen Mann durch (bis 0,959), die dritte
# allein träfe Stimmen nahe der Mitte (andacht, dozent ab 0,24). Gemessen am 28.12.2026: Von 788
# Stücken einer geklonten Stimme trifft das die sieben, die im Ganzen unter 0,95 liegen; richtige
# Sätze von kollegin-jung lagen ab 0,958 und 0,44. Eine ähnliche fremde Stimme bleibt unbemerkt:
# kollegin gegen kollegin-jung erreicht 0,96 bis 0,98
STIMME_FREMD = 0.945
STIMME_FRAGLICH = 0.965
STIMME_EIGEN = 0.4
# So viele weitere Fassungen bekommt ein fremder Satz
STIMME_VERSUCHE = 2

# Laute (laute.py): Pause in Sekunden vor einem Laut mitten im Satz und nach jedem Laut; das Stück
# danach beginnt mit höchstens vorrat.ANFANG_BEHALTEN Stille
LAUT_PAUSE = 0.12
# So viel dB darf der Pegel eines Lauts korrigiert werden. Mehr als ANGLEICHEN_HOECHSTENS, denn
# Aufnahmen aus einem anderen Lauf liegen weiter daneben (gemessen bis 6,3 dB über der Stimme)
LAUT_HOECHSTENS = 15.0
# Beginnt ein Auftrag mit einem Laut und wird gestreamt, startet der Player erst mit so viel Ton im
# Puffer: Bis zum ersten Block des Satzes danach vergehen 0,7 bis 0,9 s
LAUT_VORLAUF = 1.0
# Verlauf (fremden_auftrag_merken): geschrieben mit verlauf_merken aus dem Hook-Skript, damit
# Format und Ort nur dort stehen. Im Bundle liegt es an derselben Stelle (app/bauen.sh)
VERLAUF_SKRIPT = SCRIPT.parents[1] / "integrationen" / "claude-code" / "claude_sprechen.py"
VERLAUF_GEMERKT = "SPRECHEN_VERLAUF_GEMERKT"  # wie im Hook-Skript
# Quelle, mit der das Hook-Skript einen Eintrag des Verlaufs neu vertont (VERLAUF_QUELLE dort).
# Eigene Konstante, weil das Hook-Skript erst geladen wird, wenn ein Eintrag fällig ist
VERLAUF_QUELLE = "verlauf"
NACHHOEREN_QUELLE = "nachhoeren"  # ebenso für verpasste Antworten (nachhoeren_befehl dort)
VERLAUF_KENNUNG = re.compile(r"\d+-\d+")  # wie dort; sie wird zu einem Dateinamen
# Ansage der Hooks (ansage im Hook-Skript): „Aus <Projekt>.“
ANSAGE_PROJEKT = re.compile(r"Aus (.+?)\.?")
# Stummschalter des Hook-Skripts (/sprechen stumm), im selben Ordner wie LETZTE_PCM: Solange
# die Datei liegt und ihre Frist nicht vorbei ist (_stumm), spielt der Dienst nichts selbst ab.
# Geliefert wird weiter, über den Ton entscheidet dann das Gerät, das spielt
STUMM = "stumm"
# Projekte auf Zeit stumm (projekt_stumm_schalten im Hook-Skript): eine Zeile FRIST<TAB>NAME je
# Projekt, daneben. Nur ein Auftrag mit dem Merkmal einer fertigen Antwort (PROJEKT_VARIABLE beim
# Aufruf, Feld projekt im Dienst) schweigt; Rückfragen, Freigaben und Abbrüche tragen es nie
STUMM_PROJEKTE = "stumm-projekte"
PROJEKT_VARIABLE = "SPRECHEN_PROJEKT"  # wie im Hook-Skript
STUMM_PROJEKT_RC = 76  # wie im Hook-Skript: Auftrag nicht angenommen, das Projekt ist stumm
STILL_PROJEKT = "projekt"  # Vermerk im Verlauf, wie im Hook-Skript
# Solo (solo_dazu im Hook-Skript): Zeilen wie STUMM_PROJEKTE, eine Frist für alle. Ein Auftrag
# mit Projekt (HERKUNFT_VARIABLE, sonst PROJEKT_VARIABLE) schweigt, wenn es nicht in der Liste
# steht; ohne Projekt klingt er
SOLO_PROJEKTE = "solo-projekte"
HERKUNFT_VARIABLE = "SPRECHEN_HERKUNFT"  # wie im Hook-Skript
SOLO_RC = 77  # wie im Hook-Skript: Auftrag nicht angenommen, das Projekt ist nicht im Solo
STILL_SOLO = "solo"  # Vermerk im Verlauf, wie im Hook-Skript
STILL_STUMM = "stumm"  # ebenso: der Stummschalter warf den wartenden Auftrag aus der Schlange
STILL_PAUSE = "pause"  # ebenso: in einer Pause verfallen
STILL_KOPFHOERER = "kopfhoerer"  # ebenso: Schalter NUR_KOPFHOERER, und keiner war da
# Nur mit Kopfhörer sprechen: Datei neben STUMM, wie im Hook-Skript (kopfhoerer_befehl)
NUR_KOPFHOERER = "nur-kopfhoerer"
PAUSE_RC = 79  # wie im Hook-Skript: Die Lieferung verfiel in einer Pause
# Dateiname zu (Kennung der Datei, Schlüssel zu Frist), _fristen
_fristen_stand: dict[str, tuple] = {}
# Messpunkte der Kette vom Hook bis zum ersten Ton: Kennung je Auftrag aus dem Hook-Skript,
# "<8 Hex> <Epoch-ms des Aufrufs>", wie im Hook-Skript. Der Dienst schreibt je Auftrag eine Zeile
# Eingang und eine Endzeile Auftrag ins Protokoll; ein Wert, der nicht passt, bleibt leer
KETTE_VARIABLE = "SPRECHEN_KETTE"
# Merkmal eines Aufrufs mit --liefern, der den Ton erst ganz einsammelt (claude_sprechen.py datei
# auf einem Gerät ohne .venv): Fehlt das Ende, soll er scheitern. Ein Player dagegen spielt schon,
# dort bleibt es bei Exit 0
GANZ_VARIABLE = "SPRECHEN_GANZER_TON"  # wie im Hook-Skript
# Steht hinter dem Ton eines vollständigen Auftrags, wenn die Anfrage schluss trägt. Am Ende der
# Verbindung allein ist ein Abbruch (Stopp, Fehler beim Rechnen) nicht zu erkennen
SCHLUSS = b"\x00stimmwerk-ende\x00"
KETTE_MUSTER = re.compile(r"[0-9a-f]{8} \d{13}")
# Erste Probe über diesem Betrag gilt als hörbar (-40 dBFS). Gemessen am 07.12.2026: Die Stille
# vor der Stimme liegt bei höchstens 0,0002, der Einsatz steigt binnen 15 ms über 0,01
TON_SCHWELLE = 0.01
# PortAudio meldet unter macOS Zeiten auf der Uhr von time.monotonic (mach_absolute_time). Weicht
# currentTime weiter davon ab, gilt die Zeit am DAC als nicht vergleichbar
DAC_UHR_TOLERANZ = 0.2


def _projekt_schluessel(name: str) -> str:
    """Wie projekt_schluessel im Hook-Skript: Ordnername und Name aus der Ansage treffen
    dasselbe."""
    return " ".join(re.sub(r"[-_.]+", " ", name).split()).casefold()


def _projekt_anzeige(name: str) -> str:
    """Wie projekt_anzeige im Hook-Skript: „dta-agent“ wird „Dta agent“, wie in der Ansage."""
    name = " ".join(re.sub(r"[-_.]+", " ", name).split())
    return f"{name[:1].upper()}{name[1:]}"


def _fristen(datei: str) -> dict:
    """Schlüssel zu Frist aus STUMM_PROJEKTE oder SOLO_PROJEKTE, nach den Regeln von
    _projekte_zeilen im Hook-Skript: ohne Datei oder unlesbar leer. Neu gelesen nur, wenn sich
    die Datei geändert hat; der Dienst fragt bei jedem Auftrag."""
    pfad = LETZTE_PCM.with_name(datei)
    try:
        info = pfad.stat()
        kennung = (info.st_ino, info.st_mtime_ns, info.st_size)
        stand = _fristen_stand.get(datei)
        if stand is not None and kennung == stand[0]:
            return stand[1]
        inhalt = pfad.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {}
    projekte = {}
    for zeile in inhalt.splitlines():
        frist, tab, name = zeile.partition("\t")
        if tab and name.strip() and frist and not frist.strip("0123456789"):
            projekte[_projekt_schluessel(name)] = int(frist)
    _fristen_stand[datei] = (kennung, projekte)
    return projekte


def _projekt_stumm(name: str) -> bool:
    """Ob das Projekt gerade stumm ist; ein leerer Name nie."""
    frist = _fristen(STUMM_PROJEKTE).get(_projekt_schluessel(name)) if name.strip() else None
    return frist is not None and frist > time.time()


def _solo_schweigt(name: str) -> bool:
    """Ob ein Auftrag aus diesem Projekt wegen Solo still bleibt, wie solo_schweigt im
    Hook-Skript: Solo gilt bis zur spätesten Frist der Liste; ein leerer Name nie."""
    if not name.strip():
        return False
    solo = _fristen(SOLO_PROJEKTE)
    return (max(solo.values(), default=0) > time.time()
            and _projekt_schluessel(name) not in solo)


def _stumm() -> bool:
    """Ob der Stummschalter gilt, nach denselben Regeln wie stumm_lesen im Hook-Skript: Ohne
    Datei laut; die zweite Zeile ist die Frist in Sekunden seit 1970, nur Ziffern, und ist sie
    vorbei, gilt die Datei nicht mehr. Ohne Frist, mit einer Zeile, die keine Zahl ist, oder
    unlesbar gilt stumm. Wegräumen tut der Dienst sie nicht, das tun die Hooks."""
    try:
        inhalt = LETZTE_PCM.with_name(STUMM).read_text(encoding="utf-8", errors="replace")
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError:
        return True
    frist = (inhalt.splitlines()[1:2] or [""])[0].strip()
    return not (frist and not frist.strip("0123456789") and int(frist) <= time.time())


def _stumm_stand() -> tuple[int, int] | None:
    """Änderungszeit und Inode der Datei STUMM, None ohne sie. Ein Vergleich der Uhrzeiten wäre
    zu grob: Klick und Stummschalten können in dieselbe Sekunde fallen."""
    try:
        stand = os.stat(LETZTE_PCM.with_name(STUMM))
    except OSError:
        return None
    return stand.st_mtime_ns, stand.st_ino


def _schweigt(auftrag: "Auftrag") -> bool:
    """Ob auftrag wegen des Stummschalters endet. Markierter Text klingt trotz Stumm, denn den Klick
    gab es gerade eben; erst wer danach stumm schaltet, hier oder von einem anderen Gerät,
    beendet ihn."""
    return _stumm() and not (auftrag.markiert and _stumm_stand() == auftrag.stumm_stand)


def _ausreden() -> bool:
    """Ob eine laufende Antwort ausredet, bevor ein Vorrang einer anderen Quelle klingt: ja, außer
    AUSREDEN_AUS liegt neben LETZTE_PCM. Bei jeder Frage neu gelesen, damit der Schalter ohne
    Neustart wirkt. os.path.exists statt Path.exists: Das wirft bei gesperrtem Ordner
    PermissionError, und die Antwort bräche ab."""
    return not os.path.exists(LETZTE_PCM.with_name(AUSREDEN_AUS))


# Lautstärke dieses Geräts (claude_sprechen.py lautstaerke, Regler der Mac-App), im selben Ordner
# wie STUMM: die erste Zeile eine ganze Zahl von 0 bis 100 in Prozent, ohne Datei 100. Der Dienst
# wendet sie beim Abspielen an, nicht beim Rechnen: LETZTE_PCM und gelieferter Ton bleiben, wie
# sie sind, und eine Änderung trifft auch den Ton, der schon im Puffer liegt
LAUTSTAERKE = "lautstaerke"
LAUTSTAERKE_RUNDE = 0.2  # Sekunden, in denen der Dienst beim Abspielen die Datei neu liest


def lautstaerke_lesen() -> int:
    """Lautstärke in Prozent aus der Datei LAUTSTAERKE, nach denselben Regeln wie
    lautstaerke_lesen im Hook-Skript und SPERRE_PY dort: Ohne Datei, unlesbar oder ohne Zahl in
    der ersten Zeile gilt 100, damit eine kaputte Datei die Stimme nicht verschluckt; über 100
    gilt 100."""
    try:
        inhalt = LETZTE_PCM.with_name(LAUTSTAERKE).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return 100
    zeile = (inhalt.splitlines()[:1] or [""])[0].strip()
    if not zeile or zeile.strip("0123456789"):
        return 100
    return min(int(zeile), 100)


def lautstaerke_faktor(prozent: int) -> float:
    """Faktor für die Amplitude, quadratisch wie bei vielen Reglern für Lautstärke: Die Mitte
    ist rund 12 dB leiser und klingt etwa halb so laut, gleichmäßiger als ein linearer Regler,
    der erst im letzten Viertel deutlich leiser wird."""
    return (max(0, min(prozent, 100)) / 100.0) ** 2


class KeinKopfhoerer(Exception):
    """Der Ton landete nicht auf einem Kopfhörer, und NUR_KOPFHOERER gilt. Kein Fehler der
    Tonausgabe: Der Auftrag endet still."""


class Ausgabestand(NamedTuple):
    """Letzte Antwort der Wache über das Ausgabegerät; Zeiten monotonic."""

    geraet: object  # kopfhoerer.Geraet oder None
    seit: float  # so lange schon dasselbe Gerät mit derselben Kennung
    gelesen: float


def _geraet_schluessel(geraet) -> tuple[int, str] | None:
    """Woran der Dienst einen Wechsel erkennt. Die Kennung gehört dazu: Kommt dasselbe Gerät
    wieder, hat es eine neue, und PortAudio kennt nur die alte."""
    return None if geraet is None else (geraet.id, geraet.uid)


def mit_lautstaerke(basis):
    """Unterklasse des AudioPlayer von mlx-audio, die im callback mit faktor (Lautstärke) mal
    blende (Pause bei belegtem Mikrofon) multipliziert. Ein neuer Wert gilt ab dem nächsten Block
    (buffer_size, bei 24 kHz rund 85 ms) und wird über diesen Block übergeblendet, sonst knackt
    der Sprung. Die Klasse entsteht erst hier, weil mlx-audio erst im Sprecher-Thread geladen
    wird."""

    class Player(basis):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.faktor = 1.0  # gewünscht, gesetzt von _lautstaerke_setzen
            # Ausblenden für die Pause bei belegtem Mikrofon, 0 oder 1. Getrennt von faktor, weil
            # _lautstaerke_wache faktor alle LAUTSTAERKE_RUNDE neu schreibt
            self.blende = 1.0
            self._angewendet = 1.0
            # Messpunkte der Kette, je Auftrag von Dienst._ausgeben zurückgesetzt: Grund des
            # nächsten Starts (gesetzt vom Dienst, sonst die Schwelle von queue_audio), Werte des
            # ersten Starts, Zeiten des ersten Blocks, Zahl der Starts (mehr als einer: Unterlauf)
            self.start_grund = None
            self.start_info = None
            self.erster_block = None
            self.starts = 0
            # Lücken: Zeitpunkt, an dem der Puffer leer lief (callback), und die Summe der Zeit
            # bis zum nächsten Start, in Sekunden
            self.leer_seit = None
            self.luecken = 0.0
            # Tonausgabe, gesetzt vom Dienst: neu_starten(fehler) startet PortAudio neu und gibt
            # True, wenn ein zweiter Versuch lohnt; geoeffnet() meldet einen offenen Stream.
            # neustart_versucht gilt je Auftrag (zurückgesetzt mit den Messpunkten),
            # oeffnen_fehler ist die Ausnahme, mit der das Öffnen zuletzt scheiterte; an ihr
            # erkennt der Dienst einen Auftrag ohne Stream. gesperrt: PortAudio hing beim
            # Neustart, jeder weitere Aufruf könnte ebenso hängen
            # pruefen() läuft vor jedem Öffnen und wirft KeinKopfhoerer, wenn es unterbleiben soll
            self.neu_starten = None
            self.geoeffnet = None
            self.pruefen = None
            self.neustart_versucht = False
            self.oeffnen_fehler = None
            self.gesperrt = False
            # Laufende Aufrufe an die Tonausgabe, je Thread (Name, Beginn), für die Aufsicht des
            # Dienstes: Kehrt einer nicht zurück, hält sein Thread die Player-Sperre, und wer
            # den Player fragte, hinge ebenso. letzter_block: letzter callback
            self.aufrufe = {}
            self.letzter_block = 0.0
            self._ausgeklungen = None  # der Stream, auf dessen Ende _ausklingen schon wartete
            # Für einen Stream, dessen Gerät verschwand (Dienst._abriss_aufraeumen): die Zeiten der
            # letzten callbacks, das gemeldete Ende und wie viele Blöcke danach noch kamen
            self.bloecke = collections.deque(maxlen=60)
            self.beendet = 0.0
            self.nach_ende = 0

        @contextlib.contextmanager
        def _aufruf(self, name):
            """Vermerkt einen Aufruf an die Tonausgabe in aufrufe. start_stream ruft bei einem
            Unterlauf selbst stop_stream auf; dann zählt der äußere."""
            ich = threading.get_ident()
            if ich in self.aufrufe:
                yield
                return
            self.aufrufe[ich] = (name, time.monotonic())
            try:
                yield
            finally:
                self.aufrufe.pop(ich, None)

        def _ausklingen(self):
            """Bei leerem Puffer endet der Stream von selbst (CallbackStop). Darauf höchstens
            FLUSH_FRIST warten, je Stream einmal: Ein Stopp von außen im selben Moment kann in
            Core Audio hängen (stillstand.py). Zu hören ist in der Zeit nichts."""
            stream = self.stream
            fertig = getattr(self, "drain_event", None)
            if stream is None or fertig is None or stream is self._ausgeklungen:
                return
            self._ausgeklungen = stream
            if not fertig.wait(FLUSH_FRIST):
                log.info("Stream endet nach %g s nicht von selbst, Abbruch", FLUSH_FRIST)

        def stop_stream(self, *, abort=False):
            with self._aufruf("abbrechen" if abort else "beenden"):
                if not self.playing:
                    # Der callback hat das Ende schon ausgelöst, etwa bei einem Unterlauf
                    self._ausklingen()
                super().stop_stream(abort=abort)

        def flush(self):
            with self._aufruf("abbrechen"):
                puffer = getattr(self, "audio_buffer", None)
                if puffer is not None:
                    with self.buffer_lock:
                        puffer.clear()
                    self._ausklingen()
                super().flush()

        def _oeffnen(self):
            """Stream des AudioPlayer öffnen; scheitert das, einmal je Auftrag PortAudio neu
            starten und noch einmal versuchen. Die Ausnahme kommt unverändert beim Aufrufer an
            und steht in oeffnen_fehler."""
            if self.gesperrt:
                self.oeffnen_fehler = OSError("PortAudio hing beim Neustart, der Dienst öffnet "
                                              "keinen Stream mehr; sprechen.sh --beenden")
                raise self.oeffnen_fehler
            if self.pruefen is not None:
                self.pruefen()
            try:
                super().start_stream()
            # Jeder Fehler beim Öffnen: PortAudioError, ValueError bei einem unbekannten Gerät
            except Exception as e:
                self.oeffnen_fehler = e
                if self.neustart_versucht or self.neu_starten is None:
                    raise
                self.neustart_versucht = True
                if not self.neu_starten(e):
                    raise
                # Der Neustart hat seine eigene Frist (PORTAUDIO_FRIST) und zählt hier nicht mit
                self.aufrufe[threading.get_ident()] = ("starten", time.monotonic())
                if self.pruefen is not None:
                    # Das neue PortAudio nimmt vielleicht ein anderes Gerät
                    self.oeffnen_fehler = None
                    self.pruefen()
                try:
                    super().start_stream()
                except Exception as e2:  # wie oben, nach dem Neustart
                    self.oeffnen_fehler = e2
                    raise
            self.oeffnen_fehler = None
            if self.geoeffnet is not None:
                self.geoeffnet()

        def start_stream(self):
            self.nach_ende = 0
            self.bloecke.clear()
            # Die Messung in eigenen try-Blöcken vor und nach dem Start: Sie darf ihn nie
            # verhindern. Der Start selbst steht außerhalb, ein Fehler dort (kein Ausgabegerät)
            # soll den Auftrag scheitern lassen, nach einem Neustart von PortAudio (_oeffnen)
            grund, self.start_grund = self.start_grund, None
            erster = False
            try:
                self.starts += 1
                if self.starts > 1 and self.leer_seit is not None:
                    self.luecken += time.monotonic() - self.leer_seit
                self.leer_seit = None
                if self.start_info is None:
                    erster = True
                    rate = self.sample_rate
                    self.start_info = {
                        "zeit": time.monotonic(), "grund": grund or "schwelle",
                        "puffer_ms": round(self.buffered_samples() * 1000 / rate),
                        "noetig_ms": round(self.arrival_rate * self.min_buffer_seconds
                                           * 1000 / rate),
                        "faktor": round(self.faktor * self.blende, 3)}
            except Exception:  # jeder Fehler der Messung, der Start geht vor
                pass
            with self._aufruf("starten"):
                self._oeffnen()
            if erster:
                try:
                    stream = self.stream
                    self.start_info["latenz_ms"] = round(stream.latency * 1000)
                    sd = sys.modules.get("sounddevice")
                    if sd is not None:
                        self.start_info["ausgabe"] = str(sd.query_devices(stream.device)["name"])
                except Exception:  # Gerätename und Latenz sind nur Beiwerk
                    pass

        def _on_stream_finished(self):
            self.beendet = time.monotonic()
            super()._on_stream_finished()

        def callback(self, outdata, frames, time_info, status):
            self.letzter_block = time.monotonic()
            self.bloecke.append(self.letzter_block)
            if self.beendet and not getattr(self, "playing", True):
                # Das Ende ist gemeldet, und der callback läuft weiter: Das Gerät verschwand, und
                # macOS schickt den Ton inzwischen auf das nächste, meist den Lautsprecher (gehört
                # am 29.12.2026 beim Einlegen von AirPods). Der Puffer bleibt, wie er ist
                self.nach_ende += 1
                outdata.fill(0)
                return
            if self.erster_block is None:
                # Nur Zeiten merken, sonst nichts, und nie eine Ausnahme: sounddevice legt den
                # callback mit error=paAbort an, der Stream bräche für alle Sitzungen ab
                try:
                    self.erster_block = (getattr(time_info, "outputBufferDacTime", None),
                                         getattr(time_info, "currentTime", None),
                                         time.monotonic())
                except Exception:
                    pass
            # finally: Mit dem letzten Block endet der callback des AudioPlayer mit
            # CallbackStop, auch dieser Block soll leiser klingen
            try:
                super().callback(outdata, frames, time_info, status)
            finally:
                # Der AudioPlayer hat eben CallbackStop geworfen: Puffer leer. Wie oben nie eine
                # Ausnahme, deshalb getattr
                if not getattr(self, "playing", True) and self.leer_seit is None:
                    self.leer_seit = time.monotonic()
                ziel = self.faktor * self.blende
                if ziel != self._angewendet:
                    outdata *= np.linspace(self._angewendet, ziel, len(outdata),
                                           dtype=np.float32)[:, None]
                    self._angewendet = ziel
                elif ziel != 1.0:
                    outdata *= ziel

    return Player
# Sperre des Geräts, das spielt, wie im Hook-Skript (SPERRE_PY). Ein anderer Rechner spielt seine
# Antworten über ssh mit dieser Sperre auf diesem Mac ab. Der Dienst nimmt sie, solange er selbst
# spielt, sonst klängen beide übereinander: Einen gelieferten Auftrag hakt er ab, sobald der Ton
# versendet ist, und das geht schneller, als der Player dort spricht. Ebenso hält er sie während
# der Pause bei belegtem Mikrofon, auch ohne eigene Wiedergabe (Geraetesperre), damit dann auch
# kein anderer Rechner hier spielt. Statt einer PID steht SPERRE_HALTER in der Datei: Das
# Stoppwort schickt SIGTERM an die PID dort und beendete sonst den ganzen Dienst. Was der Dienst
# spielt, stoppt der Hook über den Socket (--sonst-aktuell). Die eigene PID steht als drittes
# Feld dahinter, für die Wache des Dämpfens (daempfen.py), die den Dienst vom Dämpfen ausnimmt;
# alle Leser nehmen nur die ersten zwei Felder. Liegt der erste Ton eines Auftrags beim Player,
# kommt SPERRE_SPIELT als viertes Feld dazu: Die Wache dämpft dann sofort statt erst eine Weile
# nach dem Sperren, denn gesperrt wird schon vor dem Rechnen des ersten Satzes
SPERRE = "player.lock"
SPERRE_HALTER = "dienst"
SPERRE_SPIELT = "spielt"
SPERRE_ALTER = 600  # Sekunden; ein älterer Halter mit PID gilt als hängend, wie in SPERRE_PY
SPERRE_RUNDE = 0.2  # Sekunden zwischen zwei Versuchen
# Reihenfolge der Warteschlange (Warteschlange): erst markierter Text (--markiert), dann Aufträge
# mit Vorrang samt den wartenden ihrer Quelle, dann der Rest eines markierten Textes, den ein
# Vorrang unterbrach, dann Fortsetzungen angehaltener Antworten, dann der Rest, je Stufe nach
# Eingang
MARKIERT_VORN, VORRANG, MARKIERT_REST, FORTSETZUNG, NORMAL = range(5)
# Markierter Text aus einem anderen Programm (--markiert): Grund in pause_gruende, solange der
# Dienst für ihn Platz macht, und zugleich Halter der Gerätesperre, bis er übernommen ist
MARKIERT = "markiert"
MARKIERT_HOECHSTENS = 100_000  # Zeichen, rund 1 3/4 Stunden; so lange bleibt der Ton im Speicher
# Quelle für --stopp --markiert: Sie hat nie Aufträge. Ein Dienst, der das Feld markiert nicht
# kennt, trifft so nichts, statt alles zu stoppen
MARKIERT_QUELLE = "markiert-stopp"
ABLAUF_RUNDE = 0.2  # Sekunden, in denen das Ablaufen einer Antwort auf Vorrang prüft
# Pause, solange ein anderes Programm das Mikrofon benutzt (Telefonat, Meeting, Diktat), nur unter
# macOS (mikrofon.py). Eingeschaltet, solange die Datei MIKROFON neben STUMM liegt (mikrofon an
# im Hook-Skript, Menü der App). Die Zeiten sind gesetzt, nicht gemessen; geprüft am 03.12.2026
# mit Diktat, /voice, Sprachmemos, Meetings im Browser und AirPods
MIKROFON = "mikrofon"
# Bundle-IDs oder Programmnamen, die nicht zählen, durch Leerzeichen getrennt; nur aus der
# Einstellungsdatei, weil die App den Dienst ohne die Umgebung von Claude Code startet
MIKROFON_IGNORIEREN = "SPRECHEN_MIKROFON_IGNORIEREN"
MIKROFON_RUNDE = 0.25  # Sekunden zwischen zwei Abfragen der Geräte (rund 2 ms)
MIKROFON_PROZESSE = 2.0  # höchstens so oft die Prozesse (60 bis 600 ms), solange ein Gerät läuft
MIKROFON_ENTPRELLEN = 0.5  # zweiter Treffer frühestens danach; erst zwei hintereinander halten an
MIKROFON_NACHLAUF = 3.0  # so lange ohne Treffer, bevor der Dienst weiterspricht
MIKROFON_HOECHSTENS = 300.0  # so lange wartet ein Auftrag in der Pause, dann verfällt er
MIKROFON_HOECHSTENS_VORRANG = 1800.0  # ebenso für Rückfragen, je Quelle die jüngste
# Pause von Hand: der Grund in pause_gruende neben MIKROFON, und nach wie vielen Sekunden eine
# vergessene endet (Setzung)
HAND = "hand"
HAND_HOECHSTENS = 1800.0
# So lange wartet das Hook-Skript auf eine Lieferung (OBERGRENZE_GRUND und OBERGRENZE_JE_ZEICHEN
# dort, ein Test hält sie gleich). In einer Pause gibt der Dienst sie LIEFER_VORSPRUNG Sekunden
# früher auf: So erfährt der Aufrufer den Grund, statt selbst abzubrechen
LIEFER_GRUND = 120
LIEFER_JE_ZEICHEN = 0.25
LIEFER_VORSPRUNG = 20
# So alt darf ein Zwischensatz sein (Feld zwischen), wenn er an die Reihe kommt; danach verfällt
# er. Wie im Hook-Skript, ein Test hält beide gleich
ZWISCHEN_HOECHSTENS = 20
# Warten auf das Ergebnis eines Werkzeugaufrufs (--bis-ergebnis): Abstand zwischen zwei Blicken in
# das Transkript und wie viel vom Ende der erste Blick liest. Das Ergebnis steht dort 0,03 bis
# 0,12 s nach der Antwort (gemessen 23.12.2026)
ERGEBNIS_TAKT = 0.1
ERGEBNIS_FENSTER = 2 * 1024 * 1024
# So viele Sekunden vor --ergebnis-ab zählt ein Ergebnis mit Fehler schon: Claude Code lehnt manche
# Befehle selbst ab und ruft den Hook freigabe erst 0,05 bis 0,07 s danach auf (gemessen
# 31.12.2026). Wie im Hook-Skript, ein Test hält beide gleich
ABLEHNUNG_VORLAUF = 0.3
KENNUNG_MUSTER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,199}")  # --kennung-aus, wie im Hook-Skript
# Pegel eines Zwischensatzes (_angleichen): Ziel in dB gegen die Lautheit der Aufnahme der Stimme,
# und die größte Korrektur nach oben und unten. Gemessen am 22.12.2026 an neun Stimmen mit je 16
# kurzen Sätzen und fünf Antworten, nach 8 dB Anhebung: Abstand zur Antwort vorher -2,6 bis +5,4 dB
ANGLEICHEN_ABSTAND = -0.5
ANGLEICHEN_HOECHSTENS = 6.0
# Kommt der Ton über --liefern, trägt der Aufruf den Zeitpunkt in dieser Variable statt als Option
# (wie im Hook-Skript): Ein älteres sprechen.sh auf einem anderen Gerät bräche an --zwischen ab
ZWISCHEN_VARIABLE = "SPRECHEN_ZWISCHENSATZ"
# So lange nach dem letzten Auftrag fragt die Wache noch: Gelieferter Ton läuft bis zu rund 40 s
# aus den Puffern von ssh nach
MIKROFON_WACH = 60.0
MIKROFON_VERALTET = 5.0  # meldet sich die Wache so lange nicht, gilt sie als tot (Core Audio)
# So lange wartet der Sprecher vor einem Auftrag auf die Antwort der Wache; die Prozesse brauchten
# unter Last bis 1,9 s
MIKROFON_VORAB = 2.5
MIKROFON_SPERRE_FRIST = 2.0  # so lange versucht die Pause in einem Zug, SPERRE zu nehmen
MIKROFON_SPERRE_RUNDE = 0.02  # Sekunden zwischen zwei Versuchen, damit kein Wartender dazwischen
MIKROFON_BLENDE_HOECHSTENS = 0.5  # Sekunden, die das Ausblenden höchstens wartet

log = logging.getLogger("sprechdienst")


def socket_pfad() -> Path:
    return Path(os.environ.get("SPRECHDIENST_SOCKET") or DEFAULT_SOCKET)


def adresse_pfad() -> Path:
    """Windows: Datei mit Port, Token und PID des Dienstes, neben dem Socket-Pfad."""
    return socket_pfad().with_suffix(".adresse")


def _adresse_lesen() -> dict | None:
    try:
        adresse = json.loads(adresse_pfad().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(adresse, dict) or not isinstance(adresse.get("port"), int):
        return None
    return adresse


def _adresse_schreiben(adresse: dict) -> None:
    """Atomar über eine Zwischendatei. Windows ersetzt keine Datei, die ein Aufrufer gerade
    liest (PermissionError), deshalb in Runden."""
    ziel = adresse_pfad()
    neu = ziel.with_name(f".{ziel.name}.{os.getpid()}")
    neu.write_text(json.dumps(adresse) + "\n", encoding="utf-8")
    for _ in range(ADRESSE_VERSUCHE):
        try:
            os.replace(neu, ziel)
            return
        except PermissionError:
            time.sleep(0.05)
    neu.unlink(missing_ok=True)
    raise PermissionError(f"Adressdatei nicht ersetzbar: {ziel}")


def verbinden(timeout: float | None) -> socket.socket:
    """Verbindung zum Dienst; wirft OSError, wenn er nicht lauscht. Unter Windows über TCP an
    den Port aus der Adressdatei, sonst über den Unix-Socket."""
    if WINDOWS:
        adresse = _adresse_lesen()
        if adresse is None:
            raise ConnectionRefusedError(f"Keine Adresse in {adresse_pfad()}")
        return socket.create_connection(("127.0.0.1", adresse["port"]), timeout=timeout)
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        s.settimeout(timeout)
        s.connect(str(socket_pfad()))
    except OSError:
        s.close()
        raise
    return s


def _anfrage_zeile(anfrage: dict) -> bytes:
    """Anfrage als JSON-Zeile; unter Windows mit dem Token aus der Adressdatei."""
    if WINDOWS:
        anfrage = {**anfrage, "token": (_adresse_lesen() or {}).get("token", "")}
    return (json.dumps(anfrage, ensure_ascii=False) + "\n").encode()


def kern_version() -> str:
    """Inhalt von VERSION neben dem Kern, die app/bauen.sh ins Bundle schreibt (vX.Y.Z); im Klon
    leer. Kein git: Ohne Command Line Tools öffnete /usr/bin/git einen Dialog zur Installation."""
    try:
        return (SCRIPT.parent.parent / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def konfig_pfad() -> Path:
    """Einstellungsdatei des Hook-Skripts (integrationen/claude-code), derselbe Ort wie dort."""
    basis = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(basis) / "stimmwerk" / "sprechen.conf"


def _aus_konfig(name: str) -> str | None:
    """Wert einer Zeile NAME=WERT aus der Einstellungsdatei, gelesen wie konfig_lesen im
    Hook-Skript, damit dieselbe Zeile hier und dort denselben Wert ergibt: die letzte Zeile mit
    dem Namen gilt, Werte wie in der Shell gequotet, # nur am Wortanfang ein Kommentar, mehrere
    Wörter bleiben zusammen. None ohne Datei, ohne Zeile oder bei einer Zeile, die sich nicht
    lesen lässt."""
    pfad = konfig_pfad()
    try:
        if not pfad.is_file():
            return None  # auch eine Pipe: Sie hielte den Start des Dienstes beim Lesen fest
        text = pfad.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return None
    gefunden = None
    for zeile in text.splitlines():
        links, gleich, wert = zeile.strip().partition("=")
        if not gleich or links.strip() != name or "\0" in wert:
            continue
        try:
            teile = shlex.split(_ohne_kommentar(wert))
        except ValueError:
            continue  # konfig_lesen meldet die Zeile und behält einen früheren Wert
        gefunden = teile[0] if len(teile) == 1 else shlex.join(teile)
    return gefunden


def _ohne_kommentar(wert: str) -> str:
    """Wert bis vor den Kommentar, wie _ohne_kommentar im Hook-Skript: # beginnt ihn wie in der
    Shell nur am Anfang eines Worts und außerhalb von Anführungszeichen."""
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


def leerlauf_vorgabe() -> float:
    """Sekunden ohne Auftrag, nach denen der Dienst endet: LEERLAUF_NAME aus der Umgebung,
    sonst aus der Einstellungsdatei, sonst LEERLAUF. Leer zählt wie nicht gesetzt. Ein Wert
    unter LEERLAUF_MIN, keine Zahl oder unendlich gilt nicht; das steht dann im Protokoll."""
    wert, herkunft = os.environ.get(LEERLAUF_NAME) or None, "Umgebung"
    if wert is None:
        wert, herkunft = _aus_konfig(LEERLAUF_NAME) or None, str(konfig_pfad())
    if wert is None:
        return LEERLAUF
    try:
        sekunden = float(wert)
    except ValueError:
        sekunden = float("nan")
    # Unendlich hielte die rund 2 GB, bis jemand --beenden aufruft; wer das will, gibt eine
    # große Zahl an
    if not (sekunden >= LEERLAUF_MIN and math.isfinite(sekunden)):  # auch nan
        log.warning("%s=%s aus %s gilt nicht (Sekunden, mindestens %g, endlich), es bleibt "
                    "bei %d", LEERLAUF_NAME, wert, herkunft, LEERLAUF_MIN, LEERLAUF)
        return LEERLAUF
    return sekunden


def ausgabe_wunsch() -> str:
    """AUSGABE_NAME aus der Umgebung, sonst aus der Einstellungsdatei; leer: das Standardgerät."""
    return os.environ.get(AUSGABE_NAME) or _aus_konfig(AUSGABE_NAME) or ""


def ausgabe_waehlen() -> None:
    """Setzt das Ausgabegerät von sounddevice auf AUSGABE_NAME (Umgebung, sonst
    Einstellungsdatei), eine Zahl als Nummer, sonst als Name. Ohne Wert bleibt das Standardgerät.
    Ein unbekanntes Gerät meldet erst die Wiedergabe; das steht dann im Protokoll. Nach einem
    Neustart von PortAudio liest es die Einstellung neu; nennt sie kein Gerät mehr, gilt wieder
    das Standardgerät."""
    wert = ausgabe_wunsch()
    if not wert:
        sd = sys.modules.get("sounddevice")
        if sd is not None:
            sd.default.device = (None, None)
        return
    import sounddevice as sd
    sd.default.device = (None, int(wert) if wert.isdigit() else wert)
    log.info("Ausgabegerät: %s", wert)


# --- Text ------------------------------------------------------------------------------

def stuecke(text: str) -> list[tuple[str, bool]]:
    """Text in Sprechstuecke teilen; je Stueck: Text und ob es einen Absatz abschliesst."""
    plan: list[tuple[str, bool]] = []
    for absatz in qwen.read_paragraphs(text):
        saetze: list[str] = []
        # Nicht nach Ziffer und Punkt teilen: "am 26. November" bekaeme sonst mitten im
        # Datum ein Satzende samt Pause. Ein Satz, der auf eine Zahl endet, bleibt dafuer
        # mit dem naechsten in einem Stueck, was nur die Pause dazwischen kuerzt
        for satz in re.split(r"(?<=[.!?:])(?<!\d\.)\s+", absatz.strip()):
            if satz:
                saetze.extend(qwen.split_long(satz) if len(satz) > qwen.MAX_CHARS else [satz])
        zusammen: list[str] = []
        for satz in saetze:
            if (zusammen and len(zusammen[-1]) < MIN_SATZ
                    and len(zusammen[-1]) + len(satz) + 1 <= qwen.MAX_CHARS):
                zusammen[-1] = f"{zusammen[-1]} {satz}"
            else:
                zusammen.append(satz)
        # Ein kurzer Schlusssatz hat keinen Nachfolger und bliebe allein; als eigenes Stueck
        # ohne Kontext klingt er abgehackt, eine Schlussfrage hebt sich dann kaum
        if (len(zusammen) > 1 and len(zusammen[-1]) < MIN_SATZ
                and len(zusammen[-2]) + len(zusammen[-1]) + 1 <= qwen.MAX_CHARS):
            zusammen[-2:] = [f"{zusammen[-2]} {zusammen[-1]}"]
        plan.extend((s, i == len(zusammen) - 1) for i, s in enumerate(zusammen))
    return plan


def _ansage_faellig(auftrag: "Auftrag", letzte_quelle: str) -> bool:
    return bool(auftrag.ansage and auftrag.quelle and letzte_quelle
                and auftrag.quelle != letzte_quelle)


def text_mit_ansage(auftrag: "Auftrag", letzte_quelle: str) -> str:
    """Ansage voranstellen, wenn zuletzt eine andere Quelle sprach. Beim ersten Auftrag
    nach dem Start nicht: Mit nur einem Aufrufer waere sie dann reines Rauschen."""
    if _ansage_faellig(auftrag, letzte_quelle):
        return f"{auftrag.ansage} {auftrag.text}"
    return auftrag.text


def plan_mit_ansage(auftrag: "Auftrag", letzte_quelle: str, festes_stueck=None) -> list[tuple]:
    """Wie text_mit_ansage für eine Fortsetzung: die Ansage vor den ersten Satz, solange das
    Stück unter qwen.MAX_CHARS bleibt und noch keinen Ton hat, sonst als eigenes Stück. Ein
    Eintrag ist (satz, absatzende) oder (satz, absatzende, ton) für einen schon gerechneten.
    Ist der erste Satz fest (auftrag.fest), wird „Ansage Satz“ zu einem festen Stück, das
    festes_stueck(satz, absatzende) mit Ton aus dem Vorrat liefert: So bleibt die Satzmelodie
    wie ohne Vorrat, und ein kurzes „Aus X.“ klingt nie allein."""
    plan = list(auftrag.plan or [])
    if not plan or not _ansage_faellig(auftrag, letzte_quelle):
        return plan
    satz, absatzende = plan[0][0], plan[0][1]
    if festes_stueck is not None and satz in auftrag.fest:
        plan[0] = festes_stueck(f"{auftrag.ansage} {satz}", absatzende)
    elif len(plan[0]) == 2 and len(auftrag.ansage) + 1 + len(satz) <= qwen.MAX_CHARS:
        plan[0] = (f"{auftrag.ansage} {satz}", absatzende)
        if auftrag.ernst and satz in auftrag.ernst:
            auftrag.ernst.add(plan[0][0])
    else:
        plan.insert(0, (auftrag.ansage, False))
    return plan


def stimmen() -> list[str]:
    return qwen.stimmen()


def filterkette(tempo: float) -> str:
    """ffmpeg-Filter für das Tempo; leer bei Tempo 1. Die Verstärkung rechnet anheben()."""
    return f"atempo={tempo}" if abs(tempo - 1.0) >= 0.01 else ""


def anheben(audio: np.ndarray, db: float) -> np.ndarray:
    """Um DB anheben, ein Limiter mit Vorausschau hält die Spitzen bei LIMIT_DB.

    Ohne ffmpeg, damit die App auch ohne Homebrew so laut spricht wie der Klon. Je Probe wird
    die nötige Absenkung in dB bestimmt; das Maximum über ein Fenster von zweimal
    LIMIT_VORAUS, gemittelt über LIMIT_VORAUS, setzt die Absenkung schon vor der Spitze ein
    und liegt nie unter dem nötigen Wert. Danach geht sie um LIMIT_RUECKGANG dB je Sekunde
    zurück, wie das release von alimiter. Mit 0 dB bleibt der Ton unverändert; negativ wird er
    leiser (Dienst._angleichen)."""
    if db == 0 or not len(audio):
        return audio
    # Ein NaN oder Inf liefe sonst über cummax und cumsum in den ganzen Rest des Stücks
    x = np.nan_to_num(audio.astype(np.float32), nan=0.0, posinf=1.0, neginf=-1.0)
    x *= np.float32(10 ** (db / 20))
    noetig = np.maximum(0.0, 20 * np.log10(np.maximum(np.abs(x), 1e-9)) - LIMIT_DB)
    if not noetig.any():
        return x
    voraus = max(1, int(LIMIT_VORAUS * qwen.SAMPLE_RATE))
    # fenster[j] ist das Maximum von noetig[j-voraus+1 .. j+voraus-1]; rechts so weit gepolstert,
    # dass das Mittel unten auch für die letzte Probe voraus Werte findet
    breit = np.pad(noetig, (voraus - 1, 2 * voraus - 2))
    fenster = np.lib.stride_tricks.sliding_window_view(breit, 2 * voraus - 1).max(axis=1)
    # Rückgang: e[n] = max über k <= n von (f[k] - r * (n - k)), also cummax(f + r*k) - r*n
    r = LIMIT_RUECKGANG / qwen.SAMPLE_RATE
    k = np.arange(len(fenster), dtype=np.float64)
    huelle = np.maximum.accumulate(fenster + r * k) - r * k
    # Gleitendes Mittel über die nächsten voraus Werte von huelle, je Probe des Tons
    summe = np.concatenate([[0.0], np.cumsum(huelle)])
    n = np.arange(len(x))
    mittel = (summe[n + voraus] - summe[n]) / voraus
    return (x * (10 ** (-mittel / 20))).astype(np.float32)


def _k_bewertung(freq: np.ndarray, rate: int) -> np.ndarray:
    """Betrag der K-Bewertung aus ITU-R BS.1770 je Frequenz: Höhenanhebung und Hochpass, aus den
    analogen Eckwerten für jede Abtastrate (die Norm nennt Koeffizienten nur für 48 kHz)."""
    z = np.exp(-2j * np.pi * freq / rate)

    def filter_(b, f0: float, q: float) -> np.ndarray:
        k = math.tan(math.pi * f0 / rate)
        nenner = (1 + k / q + k * k) + 2 * (k * k - 1) * z + (1 - k / q + k * k) * z ** 2
        zaehler = b(k, q)
        return (zaehler[0] + zaehler[1] * z + zaehler[2] * z ** 2) / nenner

    hoch = 10 ** (3.999843853973347 / 20)
    band = hoch ** 0.4996667741545416
    anhebung = filter_(lambda k, q: (hoch + band * k / q + k * k, 2 * (k * k - hoch),
                                     hoch - band * k / q + k * k),
                       1681.974450955533, 0.7071752369554196)
    # Der Hochpass ist wie in der Norm nicht auf 1 normiert, daher der Faktor des Nenners
    hochpass = filter_(lambda k, q: [(1 + k / q + k * k) * c for c in (1.0, -2.0, 1.0)],
                       38.13547087602444, 0.5003270373238773)
    return np.abs(anhebung * hochpass)


def lautheit(audio: np.ndarray, rate: int = qwen.SAMPLE_RATE) -> float | None:
    """Integrierte Lautheit in LUFS nach EBU R 128 (Mono), wie ffmpeg ebur128: K-Bewertung,
    Blöcke von 0,4 s alle 0,1 s, Schwellen bei -70 LUFS und 10 dB unter dem Mittel. None ohne
    Sprache. Ein Ton unter 0,4 s gilt als ein Block, mit Stille aufgefüllt."""
    if not len(audio):
        return None
    x = np.nan_to_num(np.asarray(audio, np.float64), nan=0.0, posinf=1.0, neginf=-1.0)
    n = len(x) + rate // 2  # Platz für das Ausschwingen, die Faltung über die FFT ist zyklisch
    spektrum = np.fft.rfft(x, n) * _k_bewertung(np.fft.rfftfreq(n, 1 / rate), rate)
    block, schritt = int(0.4 * rate), int(0.1 * rate)
    y = np.fft.irfft(spektrum, n)[:max(len(x), block)]
    summe = np.concatenate([[0.0], np.cumsum(y * y)])
    beginn = np.arange(0, len(y) - block + 1, schritt)
    leistung = np.maximum((summe[beginn + block] - summe[beginn]) / block, 1e-20)

    def lufs(wert):
        return -0.691 + 10 * np.log10(wert)

    leistung = leistung[lufs(leistung) > -70]
    if not len(leistung):
        return None
    leistung = leistung[lufs(leistung) > lufs(leistung.mean()) - 10]
    return float(lufs(leistung.mean()))


def wsola(audio: np.ndarray, tempo: float) -> np.ndarray:
    """Tempo ändern, ohne die Tonhöhe zu ändern: WSOLA (Waveform Similarity Overlap-Add) in
    numpy, für die Mac-App ohne ffmpeg.

    Rahmen von WSOLA_RAHMEN Sekunden mit Hann-Fenster werden im Abstand eines halben Rahmens
    hingelegt und im Abstand tempo mal so weit aus dem Original genommen. Jeden Rahmen darf
    WSOLA_SUCHE Sekunden um seine Stelle verschoben werden, dorthin, wo er der natürlichen
    Fortsetzung des vorigen am ähnlichsten ist (Kreuzkorrelation); das hält die Perioden der
    Stimme in Phase und vermeidet das Schnarren einfachen Überlappens."""
    if abs(tempo - 1.0) < 0.01 or len(audio) == 0:
        return audio
    rahmen = int(WSOLA_RAHMEN * qwen.SAMPLE_RATE)
    rahmen += rahmen % 2
    halb = rahmen // 2
    suche = int(WSOLA_SUCHE * qwen.SAMPLE_RATE)
    x = np.nan_to_num(audio.astype(np.float32))
    # Ränder auffüllen, damit Suche und letzter Rahmen nie über das Ende hinausgreifen
    x = np.pad(x, (suche, rahmen + 2 * suche + int(tempo * halb) + halb + 1))
    fenster = np.hanning(rahmen + 1)[:-1].astype(np.float32)  # periodisch: Summe bei halb = 1
    laenge = round(len(audio) / tempo)
    anzahl = laenge // halb + 2
    y = np.zeros(anzahl * halb + rahmen, dtype=np.float32)
    versatz = vorige = 0
    for k in range(anzahl):
        stelle = suche + round(k * halb * tempo)
        if k:
            # Natürliche Fortsetzung des vorigen Rahmens, wie er gelegt wurde
            vorbild = x[vorige + halb:vorige + halb + rahmen]
            bereich = x[stelle - suche:stelle + suche + rahmen]
            versatz = int(np.argmax(np.correlate(bereich, vorbild, "valid"))) - suche
        vorige = stelle + versatz
        y[k * halb:k * halb + rahmen] += x[vorige:vorige + rahmen] * fenster
    return y[:laenge]


def tempo_weg(tempo: float) -> str:
    """Wie nachbearbeiten das Tempo voraussichtlich rechnet: ohne, ffmpeg oder wsola. Für den
    Schlüssel im Vorrat; abgelegt wird nur, wenn nachbearbeiten diesen Weg auch nahm."""
    if not filterkette(tempo):
        return "ohne"
    return "ffmpeg" if shutil.which("ffmpeg") else "wsola"


def nachbearbeiten(audio: np.ndarray, tempo: float, db: float,
                   weg: list | None = None) -> np.ndarray:
    """Tempo per ffmpeg atempo (wie vorlesen.sh), danach Verstärkung um DB mit Limiter
    (anheben). Ohne ffmpeg rechnet wsola das Tempo; das steht einmal je Dienst im Protokoll,
    nicht bei jedem Satz. In weg kommt der genommene Weg wie bei tempo_weg."""
    global _tempo_gemeldet
    kette = filterkette(tempo)
    genommen = "ohne"
    if kette:
        try:
            out = subprocess.run(
                ["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(qwen.SAMPLE_RATE), "-ac", "1",
                 "-i", "pipe:0", "-af", kette, "-f", "f32le", "pipe:1"],
                input=audio.astype(np.float32).tobytes(), capture_output=True, check=True)
            audio = np.frombuffer(out.stdout, dtype=np.float32)
            genommen = "ffmpeg"
        except (OSError, subprocess.CalledProcessError) as e:
            if not _tempo_gemeldet:
                log.warning("Tempo ohne ffmpeg (%s), über WSOLA", e)
                _tempo_gemeldet = True
            audio = wsola(audio, tempo)
            genommen = "wsola"
    if weg is not None:
        weg.append(genommen)
    return anheben(audio, db)


_tempo_gemeldet = False  # nachbearbeiten: Fehlt ffmpeg, steht das nur einmal im Protokoll


def strom_moeglich() -> bool:
    """Ob dieser Dienst streamen kann: MLX-Weg (nicht Windows) und mlx-audio ab STROM_AB. Die
    installierte Version, gelesen einmal nach dem Laden des Modells; nach einem Wechsel der
    .venv startet der Dienst neu."""
    if WINDOWS:
        return False
    try:
        stand = importlib.metadata.version("mlx-audio")
        teile = tuple(int(t) for t in re.findall(r"\d+", stand)[:3])
    except importlib.metadata.PackageNotFoundError:
        return False
    return teile >= STROM_AB


class Strom:
    """Ton eines Stücks, das in Blöcken entsteht (qwen.synthesize_stream), mit derselben
    Nachbearbeitung wie nachbearbeiten bei Tempo 1: Atem absenken, anheben, beim ersten Stück
    eines Auftrags die Stille vorn kürzen.

    Atem und Limiter brauchen Zusammenhang. Erkannt wird deshalb über ein Fenster aus Rohton:
    bis zu STROM_FENSTER schon ausgegebener Ton, das Neue und die STROM_HALTEN am Ende, die erst
    mit dem nächsten Block hinausgehen. Nie über schon abgesenktem Ton, sonst senkte ein Atemzug
    doppelt ab. Weicht die Verstärkung des Atems an der Grenze zum schon Ausgegebenen ab (ein
    Atemzug, den erst der neue Block zeigt), gleicht eine Rampe von atem.FADE an, sonst knackt
    der Sprung. Gezählt werden die Atemzüge, die im ausgegebenen Teil beginnen.

    verstaerkung ist atem.verstaerkung oder None (mit Atem); scheitert sie, steht der Fehler in
    fehler, und der Rest des Stücks bleibt mit Atem. Mit kuerzen geht der erste Teil erst
    hinaus, wenn nach dem ersten Laut STROM_VORLAUF beisammen sind; er wird wie eine Aufnahme im
    Vorrat gekürzt (vorrat.zuschneiden). Jeder Teil ist ein eigenes Array, kein Ausschnitt: Der
    Dienst erkennt Teile im Puffer des Players an ihrer Identität."""

    def __init__(self, verstaerkung, db: float, kuerzen: bool):
        self.verstaerkung = verstaerkung
        self.db = db
        self.kuerzen = kuerzen
        self.roh = np.zeros(0, np.float32)
        self.aus = 0  # Proben Rohton, die schon ausgegeben sind
        self.g_zuletzt = 1.0  # Verstärkung des Atems an der letzten ausgegebenen Probe
        self.atemzuege = 0
        self._atem: list[tuple[int, int]] = []  # gezählte Atemzüge in Proben des Stücks
        self.atem_s = 0.0
        self.fehler: Exception | None = None

    def dazu(self, block: np.ndarray) -> np.ndarray | None:
        """Block anhängen; der Teil, der jetzt hinausgehen kann, oder None."""
        self.roh = np.concatenate([self.roh, np.asarray(block, np.float32)])
        return self._teil(len(self.roh) - int(STROM_HALTEN * qwen.SAMPLE_RATE), False)

    def ende(self) -> np.ndarray | None:
        """Der Rest nach dem letzten Block, oder None."""
        return self._teil(len(self.roh), True)

    def _teil(self, bis: int, ende: bool) -> np.ndarray | None:
        if bis <= self.aus:
            return None
        sr = qwen.SAMPLE_RATE
        von = max(0, self.aus - int(STROM_FENSTER * sr))
        fenster = self.roh[von:].copy()
        a, b = self.aus - von, bis - von
        g_zuletzt, atemzuege = self.g_zuletzt, None
        if self.verstaerkung is not None:
            t = time.monotonic()
            try:
                gain, segs = self.verstaerkung(fenster, sr)
            # Breit wie im Dienst bei attenuate: Jeder Fehler der Erkennung soll nur die
            # Absenkung kosten, nicht das Stück
            except Exception as e:
                self.fehler, self.verstaerkung = e, None
            else:
                gain = np.asarray(gain, np.float32).copy()
                n = min(int(_atem_fade() * sr), b - a)
                # Dieselbe Probe vergleichen: die letzte ausgegebene, wie sie klang und wie dieser
                # Durchgang sie sähe. Ein Sprung zwischen zwei Proben ist dagegen gewollt
                versatz = self.g_zuletzt - gain[a - 1] if a > 0 else 0.0
                if n > 0 and versatz:
                    gain[a:a + n] += versatz * np.linspace(1.0, 0.0, n, dtype=np.float32)
                fenster *= gain
                g_zuletzt = float(gain[b - 1])
                # Atemzüge, die vor bis beginnen, in Proben des ganzen Stücks; was sich mit
                # einem schon gezählten überschneidet, ist derselbe aus einem früheren Fenster
                atemzuege = [(von + int(s * sr), von + int(e * sr)) for s, e in segs
                             if int(s * sr) < b]
            self.atem_s += time.monotonic() - t
        teil = anheben(fenster, self.db)[a:b]
        if self.kuerzen:
            laut = np.flatnonzero(np.abs(teil) > TON_SCHWELLE)
            if not ende and (not len(laut) or len(teil) - laut[0] < STROM_VORLAUF * sr):
                # Auf mehr warten; aus bleibt, der nächste Durchgang rechnet dieses Stück neu
                return None
            teil = vorrat.zuschneiden(teil)
            self.kuerzen = False
        self.aus, self.g_zuletzt = bis, g_zuletzt
        for s, e in atemzuege or ():
            gleich = next((i for i, (s2, e2) in enumerate(self._atem) if s < e2 and s2 < e), None)
            if gleich is None:
                self._atem.append((s, e))
            else:
                s2, e2 = self._atem[gleich]
                self._atem[gleich] = (min(s, s2), max(e, e2))
        self.atemzuege = len(self._atem)
        return np.array(teil, np.float32)


def _atem_fade() -> float:
    """atem.FADE, ohne atem.py zu laden, wenn es nicht schon geladen ist (Tests, Windows)."""
    return getattr(sys.modules.get("atem"), "FADE", 0.03)


# --- Dienst ----------------------------------------------------------------------------

_TYPNAME = {str: "eine Zeichenkette", float: "eine Zahl", bool: "true oder false",
            int: "eine ganze Zahl"}


def _feld(anfrage: dict, name: str, typ: type, vorgabe):
    """Feld einer Anfrage mit Typpruefung; fehlt es oder ist es null, gilt die Vorgabe.
    TypeError bei falschem Typ, ValueError bei einer Zahl jenseits von float."""
    wert = anfrage.get(name)
    if wert is None:
        return vorgabe
    if typ is float:
        # bool ist in Python ein int; true als Tempo waere 1.0
        if isinstance(wert, (int, float)) and not isinstance(wert, bool):
            try:
                return float(wert)
            except OverflowError:
                raise ValueError(f"{name} ist zu groß") from None
    elif typ is int:
        if isinstance(wert, int) and not isinstance(wert, bool):
            return wert
    elif isinstance(wert, typ):
        return wert
    raise TypeError(f"{name} muss {_TYPNAME[typ]} sein")


def _ms_epoch() -> int:
    """Uhrzeit in ms, für die Zuordnung zu den Zeilen des Hook-Skripts in einem anderen Prozess."""
    return time.time_ns() // 1_000_000


def _quelle_kennung(quelle: str) -> str:
    """Kennung einer Quelle (Sitzung) fürs Protokoll, wie _kennung im Hook-Skript."""
    return hashlib.sha256(quelle.encode()).hexdigest()[:16] if quelle else "ohne"


def _stille_ms(audio) -> int | None:
    """Abstand der ersten Probe über TON_SCHWELLE vom Anfang in ms, vor der Lautstärke; None,
    wenn keine darüber liegt."""
    treffer = np.flatnonzero(np.abs(np.asarray(audio, dtype=np.float32)) > TON_SCHWELLE)
    if not len(treffer):
        return None
    return round(int(treffer[0]) * 1000 / qwen.SAMPLE_RATE)


def _kette_lesen(anfrage: dict) -> tuple[str, int]:
    """Kennung und Epoch-ms des Aufrufs aus dem Feld kette; leer, wenn es fehlt oder nicht passt.
    Nie ein Grund, den Auftrag abzuweisen."""
    wert = anfrage.get("kette")
    if not isinstance(wert, str) or not KETTE_MUSTER.fullmatch(wert):
        return "", 0
    kennung, ms = wert.split()
    return kennung, int(ms)


def _kennung_lesen(pfad: str) -> str:
    """Die nachgereichte Kennung aus pfad (--kennung-aus); leer, solange sie fehlt oder nicht
    passt. Dann klingt die Ansage zu Ende."""
    try:
        with open(pfad, encoding="utf-8", errors="replace") as datei:
            kennung = datei.read(300).strip()
    except (OSError, ValueError):  # ValueError: Nullbyte im Pfad
        return ""
    return kennung if KENNUNG_MUSTER.fullmatch(kennung) else ""


class ErgebnisLeser:
    """Sucht im Transkript einer Sitzung (eine JSON-Zeile je Eintrag) das Ergebnis des
    Werkzeugaufrufs kennung (--bis-ergebnis). Der erste Aufruf von lesen sieht die letzten
    ERGEBNIS_FENSTER Bytes, jeder weitere nur, was dazukam. Die Kennung im Aufruf selbst oder in
    einem Text zählt nicht, mit ab_ms (--ergebnis-ab) auch kein Ergebnis von davor, außer einem
    Fehler ab ABLEHNUNG_VORLAUF davor."""

    def __init__(self, pfad: str, kennung: str, ab_ms: int = 0):
        self.pfad = pfad
        self.kennung = kennung
        self.ab_ms = ab_ms
        self._stelle: int | None = None
        self._rest = b""  # letzte Zeile, solange ihr Zeilenende fehlt

    def lesen(self) -> str:
        """"erfolg" oder "fehler" (is_error), sobald das Ergebnis dasteht, sonst leer. OSError,
        wenn die Datei fehlt."""
        groesse = os.stat(self.pfad).st_size
        if self._stelle is None or groesse < self._stelle:
            self._stelle, self._rest = max(0, groesse - ERGEBNIS_FENSTER), b""
        if groesse == self._stelle:
            return ""
        with open(self.pfad, "rb") as datei:
            datei.seek(self._stelle)
            neu = datei.read(groesse - self._stelle)
        self._stelle += len(neu)
        *zeilen, self._rest = (self._rest + neu).split(b"\n")
        gesucht = self.kennung.encode()
        for zeile in zeilen:
            if gesucht in zeile:
                gefunden = self._pruefen(zeile)
                if gefunden:
                    return gefunden
        return ""

    def _pruefen(self, zeile: bytes) -> str:
        try:
            eintrag = json.loads(zeile.decode("utf-8", errors="replace"))
        except ValueError:
            return ""  # auch die angeschnittene erste Zeile des Fensters
        nachricht = eintrag.get("message") if isinstance(eintrag, dict) else None
        inhalt = nachricht.get("content") if isinstance(nachricht, dict) else None
        if not isinstance(inhalt, list) or eintrag.get("type") != "user":
            return ""
        for block in inhalt:
            if (isinstance(block, dict) and block.get("type") == "tool_result"
                    and block.get("tool_use_id") == self.kennung
                    and self._neu_genug(eintrag, bool(block.get("is_error")))):
                return "fehler" if block.get("is_error") else "erfolg"
        return ""

    def _neu_genug(self, eintrag: dict, fehler: bool) -> bool:
        """Mit ab_ms zählt ein Eintrag ohne lesbaren Zeitstempel nicht: Im Zweifel klingt die
        Ansage zu Ende."""
        if not self.ab_ms:
            return True
        try:
            zeit = datetime.datetime.fromisoformat(
                str(eintrag.get("timestamp")).replace("Z", "+00:00"))
        except ValueError:
            return False
        vorlauf = ABLEHNUNG_VORLAUF * 1000 if fehler else 0
        return zeit.timestamp() * 1000 >= self.ab_ms - vorlauf


@dataclass
class Auftrag:
    text: str
    stimme: str
    tempo: float
    mit_atem: bool
    runde: int
    lauter: float = 0.0
    quelle: str = ""  # Kennung des Aufrufers, etwa eine Sitzung; leer = ohne Zuordnung
    ansage: str = ""  # wird vorangestellt, wenn zuletzt eine andere Quelle sprach
    eingang: float = field(default_factory=time.monotonic)
    fertig: threading.Event = field(default_factory=threading.Event)
    abbruch: threading.Event = field(default_factory=threading.Event)
    # Zeiten dieses Auftrags fuer --warten; bleibt so, wenn er vor dem Sprechen endet
    ergebnis: dict = field(default_factory=lambda: {"abgebrochen": True})
    # Mit --liefern die Verbindung des Aufrufers: Der Ton geht dorthin statt in den
    # Lautsprecher, damit ein anderes Geraet ihn abspielen kann
    ziel: socket.socket | None = None
    # Wartet auf die Sperre des Players, weil dort gerade ein anderer Rechner spricht: Dann
    # klingt nicht dieser Auftrag, und ein Stopp mit sonst_aktuell trifft ihn nicht
    wartet: bool = False
    # Ansage, auf die jemand antworten soll (Rückfrage, Freigabe): Sie kommt vor die wartenden
    # Aufträge anderer Quellen; mit AUSREDEN_AUS hält sie auch eine selbst gespielte Antwort
    # einer anderen Quelle nach dem laufenden Satz an (Dienst._anhalten)
    vorrang: bool = False
    # Merkmal einer fertigen Antwort mit ihrem Projekt (PROJEKT_VARIABLE): Ist das Projekt bei
    # der Übernahme stumm, schweigt der Auftrag (Dienst._projekt_still); leer klingt er immer
    projekt: str = ""
    # Projekt jeder Ansage einer Sitzung (HERKUNFT_VARIABLE, sonst das Merkmal oben): Steht es
    # bei der Übernahme nicht in der Solo-Liste, schweigt der Auftrag (Dienst._projekt_still)
    herkunft: str = ""
    # Rest einer angehaltenen Antwort: Sätze als (satz, absatzende) statt Text, damit die
    # Absatzpausen bleiben; teilt fertig, abbruch und ergebnis mit dem Original
    fortsetzung: bool = False
    plan: list | None = None
    angehalten: bool = False  # hat seinen Rest an eine Fortsetzung abgegeben
    rest: "Auftrag | None" = None  # diese Fortsetzung, solange sie wartet
    beginn: float = 0.0  # Übernahme durch den Sprecher, für erster_ton_s einer Fortsetzung
    # Seit wann der Auftrag wartet, für das Verfallen in der Pause bei belegtem Mikrofon; bei einer
    # Fortsetzung ihre Entstehung, nicht der Eingang des Originals
    wartet_seit: float = field(default_factory=time.monotonic)
    stufe: int = NORMAL  # setzt die Warteschlange
    nummer: int = 0  # Eingangsnummer, setzt die Warteschlange; eine Fortsetzung erbt sie
    # Fester Teil des Textes (Feld fest), etwa der Anfang einer Freigabe. Der Sprecher macht
    # daraus eigene Stücke mit Ton aus dem Vorrat (Dienst._plan_mit_vorrat); fest hält dann je
    # festes Stück den Schlüssel seiner Aufnahme, die Fortsetzung erbt ihn
    fest_text: str = ""
    fest: dict = field(default_factory=dict)
    # Messpunkte der Kette (Zeilen Eingang und Auftrag im Protokoll, nie in ergebnis): nr zählt
    # der Dienst je Eingang, eine Fortsetzung erbt nr und kette; zeiten sind Zeitpunkte aus
    # time.monotonic, messung weitere Werte; ende_gemeldet verhindert eine zweite Endzeile
    nr: int = 0
    kette: str = ""
    kette_aufruf_ms: int = 0
    eingang_ms: int = field(default_factory=_ms_epoch)
    zeiten: dict = field(default_factory=dict)
    messung: dict = field(default_factory=dict)
    ende_gemeldet: bool = False
    # Feld abloesen der Anfrage (Start des Hooks in Epoch-ms, 0 ohne): Ein solcher Auftrag
    # beendet die älteren Aufträge mit Vorrang seiner Quelle (Dienst._abloesen); abgeloest hat
    # einer, den das traf, und seine Endzeile trägt dann den grund abgeloest
    abloesen_ms: int = 0
    abgeloest: bool = False
    # Feld subagent der Anfrage: Freigabe eines Subagenten. Sie kann noch offen sein, wenn der
    # Hauptfaden weitergeht; nur ein Auftrag, der selbst so gekennzeichnet ist, löst sie ab
    subagent: bool = False
    # Feld zwischen der Anfrage (Start des Hooks in Epoch-ms, 0 ohne): ein Zwischensatz vor
    # längerer Arbeit. Solange er nicht klingt, beendet ihn jeder Auftrag mit abloesen und jeder
    # jüngere Zwischensatz seiner Quelle, und nach ZWISCHEN_HOECHSTENS verfällt er
    zwischen_ms: int = 0
    # Zwischensatz, auch ein gelieferter (dort bleibt zwischen_ms 0): am Stück rechnen und auf den
    # Pegel der Antworten bringen (Dienst._angleichen)
    angleichen: bool = False
    # Felder ergebnis_datei und ergebnis_id der Anfrage: Der Dienst wartet auf das Ergebnis des
    # Werkzeugaufrufs (Dienst._ergebnis_abwarten). erledigt trägt den Zeitpunkt des Funds
    # (time.monotonic), sonst ist es leer; eine Fortsetzung teilt die Liste wie abbruch
    beobachtet: bool = False
    erledigt: list = field(default_factory=list)
    # Der Plan enthielt einen Laut (Dienst._mit_lauten): Kurze Satzteile daneben brauchen den
    # Füllsatz, auch in einer Fortsetzung, in der kein Laut mehr steht
    mit_lauten: bool = False
    # Stücke hinter [ernst], sie nehmen die Zusatzreferenz qwen.ERNST (Dienst._mit_lauten). None:
    # Die Stimme hat sie nicht, oder es ist ein Zwischensatz; die Klammer entfällt dann. Erkannt am
    # Text wie fest: Derselbe Satz ein zweites Mal ohne Klammer klingt ebenfalls ernst
    ernst: set[str] | None = None
    # Die Anfrage, wie sie ankam, für die Übergabe an einen Nachfolger (Dienst._offene_auftraege);
    # leer bei einem Auftrag, der nicht über das Protokoll kam
    anfrage: dict = field(default_factory=dict)
    # Feld markiert der Anfrage: Text, den der Nutzer in einem anderen Programm markiert hat. Er
    # klingt sofort (Dienst._markiert_annehmen), auch bei Stumm und ohne Kopfhörer. stumm_stand ist
    # der Stand des Stummschalters bei der Annahme (_schweigt); nach_vorrang: Rest, der hinter
    # einem Vorrang wartet, statt vor allem
    markiert: bool = False
    stumm_stand: tuple[int, int] | None = None
    nach_vorrang: bool = False

    def vorbei(self, runde: int) -> bool:
        return self.runde != runde or self.abbruch.is_set()

    @property
    def verlauf_kennung(self) -> str:
        """Eintrag im Verlauf aus der Anfrage; eine Fortsetzung hat dieselbe Anfrage."""
        kennung = self.anfrage.get("verlauf_kennung")
        return kennung if isinstance(kennung, str) and VERLAUF_KENNUNG.fullmatch(kennung) else ""

    @property
    def zeit_ms(self) -> int:
        """Wann der Auftrag entstand, für „älter“ beim Ablösen: der Start des Hooks, sonst die
        Uhrzeit des Aufrufs aus kette, sonst der Eingang; nie nach dem Eingang. Eine
        Fortsetzung erbt die Werte ihres Originals."""
        return min(self.abloesen_ms or self.zwischen_ms or self.kette_aufruf_ms
                   or self.eingang_ms, self.eingang_ms)


class Warteschlange(queue.Queue):
    """Aufträge nach (stufe, nummer). Ein Auftrag mit Vorrang zieht die wartenden Aufträge
    seiner Quelle mit nach vorn: Sonst stünde eine Rückfrage hinter der Antwort, auf die sie
    folgt, und eine angehaltene Antwort hielte Satz für Satz wieder an. Eine Fortsetzung behält
    die Nummer des Originals und kommt so vor neuere Aufträge derselben Quelle."""

    def _init(self, maxsize):
        super()._init(maxsize)
        self._zaehler = itertools.count(1)

    def _put(self, auftrag):
        if not auftrag.nummer:
            auftrag.nummer = next(self._zaehler)
        if auftrag.markiert:
            auftrag.stufe = MARKIERT_REST if auftrag.nach_vorrang else MARKIERT_VORN
        elif auftrag.vorrang:
            auftrag.stufe = VORRANG
            for wartend in self.queue:
                if auftrag.quelle and wartend.quelle == auftrag.quelle:
                    wartend.stufe = VORRANG
        elif auftrag.fortsetzung:
            auftrag.stufe = FORTSETZUNG
        self.queue.append(auftrag)
        geordnet = sorted(self.queue, key=lambda a: (a.stufe, a.nummer))
        self.queue.clear()
        self.queue.extend(geordnet)

    def hat_lieferung(self) -> bool:
        with self.mutex:
            return any(a.ziel is not None for a in self.queue)

    def lieferung(self, timeout: float) -> Auftrag:
        """Wie get, aber nur ein gelieferter Auftrag. Die anderen bleiben an ihrem Platz, damit
        Stopp, Ablösen und Übergabe sie finden. queue.Empty nach timeout Sekunden."""
        ende = time.monotonic() + timeout
        with self.not_empty:
            while True:
                for i, auftrag in enumerate(self.queue):
                    if auftrag.ziel is not None:
                        del self.queue[i]
                        return auftrag
                rest = ende - time.monotonic()
                if rest <= 0:
                    raise queue.Empty
                self.not_empty.wait(rest)


@dataclass
class Gestreamt:
    """Ergebnis von Dienst._streamen für ein Stück. ende: leer (kein Block, der Aufrufer rechnet
    das Stück am Stück), vorbei (abgebrochen), pause (Mikrofon belegt, Fortsetzung eingereiht),
    sonst fertig oder ausgelassen. erster_ton: Sekunden bis zum ersten Teil dieses Stücks, den
    der Player oder Aufrufer bekam."""
    ende: str = ""
    rechnen: float = 0.0
    atem: float = 0.0
    atemzuege: int = 0
    atem_fehler: bool = False
    audio_s: float = 0.0
    gerechnet_s: float = 0.0
    ausgelassen: int = 0
    erster_ton: float | None = None


def _teile(eintrag: list) -> list:
    """Die Tonobjekte eines Eintrags in eingereiht, wie sie im Puffer des Players liegen: bei
    einem gestreamten Stück seine Teile (sechstes Feld), sonst der Ton selbst."""
    return eintrag[5] if len(eintrag) > 5 else [eintrag[0]]


def _ton(eintrag: list) -> np.ndarray:
    """Der ganze Ton eines Eintrags in eingereiht. Zusammengesetzt erst hier und nicht schon beim
    Streamen: Ein langer Text läge sonst doppelt im Speicher, bis er zu Ende ist."""
    teile = _teile(eintrag)
    return teile[0] if len(teile) == 1 else np.concatenate(teile)


class Dienst:
    def __init__(self, pfad: Path, leerlauf: float):
        self.pfad = pfad
        self.leerlauf = leerlauf
        self.auftraege: queue.Queue[Auftrag] = Warteschlange()
        self.runde = 0  # --stopp zaehlt hoch; aeltere Auftraege werden verworfen
        self.zustand = "lädt"
        self.fehler = ""
        self.ladezeit = 0.0
        self.letzter: dict = {}
        self.spricht = False
        self.aktiv = time.monotonic()
        self.ende = threading.Event()
        self.player = None
        self.aktuell: Auftrag | None = None
        # Für die Zeile Eingang: Zähler je Auftrag, und der Auftrag, den der Sprecher gerade in
        # der Hand hat, ab dem Abholen (aktuell ist während der Mikrofon-Abfrage noch leer)
        self._nr = itertools.count(1)
        self.in_arbeit: Auftrag | None = None
        self.letzte_quelle = ""  # Quelle des zuletzt hoerbar gesprochenen Auftrags
        self._gestoppt: dict[str, float] = {}  # Quelle -> Zeitpunkt ihres letzten Stopps
        # Quelle -> zeit_ms des jüngsten Auftrags mit abloesen: Ein Auftrag mit Vorrang dieser
        # Quelle, der älter ist, endet bei der Übernahme (_uebernehmen). Das fängt auch einen,
        # den _abloesen nicht sah (zwischen get und in_arbeit) oder der erst danach eintraf, weil
        # sich zwei Aufträge derselben Quelle überholt haben. Nicht über _gestoppt, das träfe
        # den ablösenden Auftrag mit
        self._abgeloest: dict[str, int] = {}
        # Dieselbe Grenze für Aufträge mit subagent; sie setzt nur ein ebensolcher
        self._abgeloest_subagent: dict[str, int] = {}
        # Stopp kommt aus einem Verbindungs-Thread, Wiedergabe laeuft im Sprecher-Thread;
        # ohne Sperre schliessen beide denselben Stream (AttributeError in stop_stream).
        # Jeder Zugriff, der den Stream startet oder schliesst, laeuft deshalb darunter.
        self._player_sperre = threading.Lock()
        # Stand des Kerns beim Start; ändert er sich (die App wurde ersetzt), endet der Dienst
        self.version = kern_version()
        self.atem = "lädt"  # "an", "fehlt", nach einem Fehler "fehler", ohne Modell "ungeprüft"
        self.attenuate = None  # aus atem.py, gesetzt nach dem Laden des Modells
        self.vorrat = vorrat.Vorrat(VORRAT_ORDNER, VORRAT_SCHALTER)
        self.laute = laute.Laute()
        # Stand der Atemerkennung für den Schlüssel im Vorrat, gesetzt mit attenuate
        self.atem_kennung = ""
        self._stimme_lufs: dict[str, float | None] = {}  # Lautheit der Aufnahme, _angleichen
        self.modell = None  # gesetzt vom Sprecher-Thread nach dem Laden
        # Streaming (Strom): festgestellt nach dem Laden (strom_moeglich), sonst aus, auch in
        # Tests, die den Dienst ohne Modell anlegen. atem_verstaerkung ist atem.verstaerkung,
        # gesetzt mit attenuate. nach_laden: Der erste Auftrag nach dem Laden streamt nicht,
        # dort lag die Rechenzeit je Sekunde Ton in 14 % der Fälle über STROM_HOECHSTENS
        self.strom_an = False
        # Vergleich mit der Stimme (_stimme_fremd), wie strom_an erst nach dem Laden an
        self.stimme_pruefen = False
        self._stimme_ausgenommen: set[str] = set()  # Stimmen, die er bis zum Neustart auslässt
        # Je Referenz (Ton, Vektor); der Ton steht dabei, damit seine id nicht neu vergeben wird
        self._stimme_vektoren: dict[int, tuple] = {}
        self._stimmen_mitte = None  # qwen.stimmen_mitte, beim ersten Vergleich
        self.atem_verstaerkung = None
        self.nach_laden = False
        self._strom_faktoren: collections.deque = collections.deque(maxlen=STROM_AUFTRAEGE)
        # Windows: jede Anfrage muss es tragen (Adressdatei); sonst ungenutzt
        self.token = secrets.token_hex(16)
        self.geraetesperre = Geraetesperre()
        # Zustandsdatei: Sprecher und Wache des Mikrofons schreiben sie
        self._zustand_sperre = threading.Lock()
        # Pause bei belegtem Mikrofon (_mikrofon_wache). Plattform und Abfrage sind für die Tests
        # austauschbar; mikrofon_abfrage ist mikrofon.py oder ein Ersatz mit geraet_laeuft und
        # prozesse, None, solange nicht geladen
        self.plattform = sys.platform
        self.mikrofon_abfrage = None
        self.mikrofon_stand = "ungeprüft"  # "ok", "unbekannt", "fehlt"
        self.mikrofon_bestaetigt = 0.0  # letzte Runde der Wache (monotonic)
        self.pause = False  # gilt, solange pause_gruende etwas nennt (MIKROFON, HAND)
        self.pause_gruende: set[str] = set()
        self.pause_seit = 0.0
        self.hand_seit = 0.0  # Beginn der Pause von Hand (monotonic)
        self._hand_wechsel = threading.Lock()  # ein Umschalten nach dem anderen
        # Markierter Text: der zuletzt angenommene (seine Fortsetzung teilt fertig und abbruch
        # mit ihm), wann er Platz bekam (monotonic), und ein Klick nach dem anderen
        self._markiert: Auftrag | None = None
        self._markiert_seit = 0.0
        self._markiert_wechsel = threading.Lock()
        self.mikrofon_belegt: list[str] = []  # Anzeigenamen der Programme, die es belegen
        self._mikrofon_treffer = 0.0  # erster Treffer, der noch nicht bestätigt ist; 0: keiner
        self._pausiert: Auftrag | None = None  # die Fortsetzung, die auf das Ende der Pause wartet
        self._eingereiht: list | None = None  # eingereiht des laufenden _ausgeben
        self._pause_wechsel = threading.Lock()  # Beginn und Ende der Pause
        self._geweckt = threading.Event()  # weckt den Sprecher am Ende der Pause
        self._abfrage_bitte = threading.Event()  # der Sprecher bittet die Wache um eine Runde
        self._abfrage_fertig = threading.Event()
        # Tonausgabe (AUSGABE_GESTOERT_AB): lokale Aufträge in Folge, die keinen Stream öffnen
        # konnten, seit wann (Epoch-ms) und mit welcher Meldung; geglückte Neustarts von
        # PortAudio; hing einer, bleibt PortAudio bis zum Ende des Dienstes unberührt
        self.ausgabe_fehler = 0
        self.ausgabe_seit_ms: int | None = None
        self.ausgabe_meldung = ""
        self.portaudio_neustarts = 0
        self.portaudio_haengt = False
        self._portaudio_seit = 0.0  # Beginn des Neustarts, der hing (monotonic)
        # Ausgabegerät (_ausgabe_wache): kopfhoerer.py oder ein Ersatz der Tests mit ausgabe und
        # bestaetigte, die letzte Antwort, und womit PortAudio zuletzt startete
        self.kopfhoerer_abfrage = None
        self._ausgabe_stand: Ausgabestand | None = None
        self._ausgabe_offen: tuple[int, str] | None = None
        self._beaufsichtigt = False  # _aufsicht läuft
        # Import der Tonausgabe im eigenen Thread (_ton_importieren): Beginn (monotonic, 0: läuft
        # nicht), Ergebnis, Meldung und Zeit des letzten Fehlers. ohne_ton: Der Dienst ist bereit,
        # hat aber keinen Player und bedient nur Lieferungen
        self._ton_laden = 0.0
        self._ton_fertig = threading.Event()
        self._ton_klasse: type | None = None
        self._ton_fehler = ""
        self._ton_fehler_zeit = 0.0
        self.ohne_ton = False
        # Ob coreaudiod antwortet; runde() ruft nur die Aufsicht auf
        self.core_audio = stillstand.CoreAudio(
            [sys.executable, "-I", "-B", str(SCRIPT.with_name("mikrofon.py")), "--probe"])
        # Aufsicht (_aufsicht, stillstand.py): letzter Fortschritt des Sprechers, angenommene
        # Aufträge ohne Endzeile (auch die, die vor der Warteschlange auf die Player-Sperre
        # warten), Zeitpunkt des letzten Stopps für alle, Zeiten der Neustarts (Epoch-s) und
        # was der Vorgänger hinterließ. aussteigen ist für die Tests austauschbar
        self._fortschritt = time.monotonic()
        self._angenommen: dict[int, Auftrag] = {}
        self._stopp_alle = -1.0
        self._neustarts: list[float] = []
        self.erholt: dict | None = None
        self.aussteigen = os._exit
        self.ende_grund = ""  # warum der Dienst endet, gesetzt von _dienst_beenden

    def _dienst_beenden(self, grund: str) -> None:
        """Den Dienst enden lassen und merken, warum; der erste Grund zählt. Ins Protokoll kommt er
        erst in laufen: Hier läuft auch der Handler für SIGTERM, und der darf nicht schreiben,
        während derselbe Thread gerade eine Zeile schreibt."""
        self.ende_grund = self.ende_grund or grund
        self.ende.set()

    def _dienstende_melden(self, grund: str) -> None:
        """Die eine Zeile je Ende, mit dem Socket wie in „Dienst lauscht auf“, denn auch Dienste
        an einem anderen Socket schreiben in dieses Protokoll. Folgt auf einen Start keine, war es
        ein Absturz oder ein Signal, das der Dienst nicht abfängt (SIGKILL)."""
        log.info("Dienst %s endet: %s", self.pfad, grund)

    # Netz
    def laufen(self, nachfolger: bool = False) -> int:
        """nachfolger: Ein hängender Dienst hat diesen gestartet und gibt die Sperre erst mit
        seinem Ende frei; dann wartet er darauf (NACHFOLGER_WARTEN)."""
        self.pfad.parent.mkdir(parents=True, exist_ok=True)
        # Die Sperre gehoert dem laufenden Dienst, solange er lebt; der Kernel gibt sie beim
        # Prozessende frei. Ein zweiter Start (zwei Aufrufer gleichzeitig) endet hier, und
        # ein liegengebliebener Socket ist ohne Sperre sicher verwaist. Die Datei haengt an
        # self, weil CPython den Deskriptor sonst per Refcount schliesst und die Sperre verliert.
        # Zum Anhängen geöffnet, damit ein zweiter Start die PID des ersten nicht löscht
        self._sperre = open(self.pfad.with_suffix(".lock"), "a+", encoding="utf-8")
        frist = time.monotonic() + (stillstand.NACHFOLGER_WARTEN if nachfolger else 0.0)
        while not sperre.versuchen(self._sperre):
            if time.monotonic() >= frist:
                self._sperre.close()
                log.info("Dienst läuft schon: %s", self.pfad)
                return 0
            time.sleep(0.05)
        if not WINDOWS:
            # Für --beenden, wenn der Dienst nicht antwortet (stillstand.dienst_pid)
            self._sperre.truncate(0)
            self._sperre.write(str(os.getpid()))
            self._sperre.flush()
        server = None
        try:
            # Im try, damit ein Fehler beim Aufbau (Pfad zu lang, Sandbox) Socket und Sperre
            # ebenfalls freigibt
            server = self._server_oeffnen()
            server.settimeout(1.0)
            # signal.signal geht nur im Hauptthread; eingebettet in einem Thread (etwa in den
            # Tests) beendet der Aufrufer den Dienst ueber ende.set() oder {"cmd": "beenden"}
            if threading.current_thread() is threading.main_thread():
                signal.signal(signal.SIGTERM, lambda *_: self._dienst_beenden("SIGTERM"))
            ort = (f"127.0.0.1:{server.getsockname()[1]} ({adresse_pfad()})" if WINDOWS
                   else str(self.pfad))
            log.info("Dienst lauscht auf %s, endet nach %g s ohne Auftrag", ort, self.leerlauf)
            self._zustand_melden()

            threading.Thread(target=self._sprecher, daemon=True).start()
            self._uebernehmen_vom_vorgaenger()
            threading.Thread(target=self._aufsicht, name="aufsicht", daemon=True).start()
            while not self.ende.is_set():
                try:
                    conn, _ = server.accept()
                except TimeoutError:
                    if self._leerlauf_vorbei():
                        self._dienst_beenden(f"Leerlauf, {self.leerlauf:g} s ohne Auftrag")
                    elif self._kern_ersetzt():
                        self._dienst_beenden(f"Kern von {self.version} auf {kern_version() or '?'} "
                                             "ersetzt, der nächste Auftrag startet den neuen")
                    continue
                threading.Thread(target=self._verbindung, args=(conn,), daemon=True).start()
        except BaseException as e:  # nur für den Grund, auch bei KeyboardInterrupt
            self._dienst_beenden(f"Fehler, {type(e).__name__}: {e}")
            raise
        finally:
            # Vor dem Aufräumen, das an der Tonausgabe hängen kann
            self._dienstende_melden(self.ende_grund or "ohne Angabe")
            if server is not None:
                server.close()
            if WINDOWS:
                adresse_pfad().unlink(missing_ok=True)
            else:
                self.pfad.unlink(missing_ok=True)
            self.zustand_datei().unlink(missing_ok=True)
            player_frei = self.player is None or _begrenzt(self.player.flush, BEENDEN_PLAYER)
            if self.modell is not None and hasattr(self.modell, "freigeben"):
                # Windows: beendet den Decoder-Prozess und gibt die Grafikkarte frei
                self.modell.freigeben()
            if self._ton_laden and not self._ton_fertig.wait(BEENDEN_PLAYER):
                player_frei = False
            if not player_frei:
                # sys.exit riefe über sounddevice Pa_Terminate auf und hinge dort ebenso. Die
                # Sperre fällt erst mit dem Prozess
                log.error("Tonausgabe antwortet nach %g s nicht, der Dienst endet ohne sie",
                          BEENDEN_PLAYER)
                self.aussteigen(0)
            # Erst nach dem Entfernen des Sockets: Solange die Sperre gilt, startet kein
            # zweiter Dienst, der den Socket noch vorfaende
            self._sperre.close()
        return 0

    def _server_oeffnen(self) -> socket.socket:
        """Lauschender Unix-Socket unter self.pfad, nur für den Besitzer. Unter Windows TCP auf
        127.0.0.1 an einem freien Port, exklusiv gebunden; die Adressdatei mit Port und Token
        erst, wenn er lauscht."""
        if WINDOWS:
            server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                # Sonst könnte ein anderer Prozess denselben Port zusätzlich binden. Die Option
                # gibt es nur unter Windows; die Tests fahren diesen Weg auch auf Mac und Linux
                if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                    server.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                server.bind(("127.0.0.1", 0))
                server.listen(8)
                _adresse_schreiben({"port": server.getsockname()[1], "token": self.token,
                                    "pid": os.getpid()})
            except OSError:
                server.close()
                raise
            return server
        self.pfad.unlink(missing_ok=True)
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        alt = os.umask(0o077)
        try:
            server.bind(str(self.pfad))
            server.listen(8)
        except OSError:
            server.close()
            raise
        finally:
            os.umask(alt)
        return server

    def zustand_datei(self) -> Path:
        """Datei neben dem Socket mit dem Zustand als JSON-Zeile, für die Mac-App: Sie beobachtet
        den Ordner und zeigt den Zustand am Symbol, ohne den Dienst im Takt zu fragen."""
        return self.pfad.with_suffix(".zustand")

    def _zustand_melden(self) -> None:
        """Zustand in die Datei schreiben, atomar über eine Zwischendatei; ohne Folgen, wenn
        das scheitert (der Status über den Socket bleibt die Quelle)."""
        # Unter einer Sperre: Sprecher und Wache des Mikrofons schreiben dieselbe Zwischendatei
        with self._zustand_sperre:
            zustand = "spricht" if self.spricht and self.zustand == "bereit" else self.zustand
            inhalt = {"zustand": zustand, "pid": os.getpid(), "version": self.version,
                      "kern": str(SCRIPT)}
            if MIKROFON in self.pause_gruende:
                inhalt["mikrofon_belegt"] = list(self.mikrofon_belegt)
            if (hand := self._hand_zeiten()) is not None:
                inhalt["pause"] = hand
            steht = self._stillstand()
            if self._kopfhoerer_status()["da"] is False and self._nur_kopfhoerer():
                inhalt["kopfhoerer_fehlt"] = True
            inhalt["core_audio"] = core_audio = self._core_audio_status()
            if steht is not None or core_audio["haengt"] or self._ausgabe_gestoert():
                seit = (_ms_epoch() - steht["seit_s"] * 1000 if steht is not None
                        else core_audio["seit_ms"] or self.ausgabe_seit_ms)
                inhalt["ausgabe_gestoert"] = {"seit_ms": seit,
                                              "fehler_in_folge": self.ausgabe_fehler}
            ziel = self.zustand_datei()
            neu = ziel.with_name(f".{ziel.name}.{os.getpid()}")
            try:
                neu.write_text(json.dumps(inhalt, ensure_ascii=False) + "\n", encoding="utf-8")
                os.replace(neu, ziel)
            except OSError as e:
                log.warning("Zustandsdatei nicht geschrieben: %s", e)
                neu.unlink(missing_ok=True)

    def _leerlauf_vorbei(self) -> bool:
        # Hängt coreaudiod, bleibt der Dienst: Ein neuer käme nicht an den Ton, und mit dem Ende
        # verschwände die Meldung. In der Pause von Hand auch, sonst höbe sein Ende sie auf
        return (not self.spricht and self.auftraege.empty() and not self.core_audio.haengt
                and HAND not in self.pause_gruende
                and time.monotonic() - self.aktiv > self.leerlauf)

    def _kern_ersetzt(self) -> bool:
        """Nur mit VERSION (Bundle der App): Hat ein Update das Bundle ersetzt, lüde ein
        verzögerter Import sonst Module des neuen Stands in den alten Prozess. Ein Klon hat
        keine VERSION; dort bleibt es bei --beenden nach git pull. Erst KERN_RUHE Sekunden
        nach dem letzten Auftrag: Zwischen dem Herausnehmen aus der Warteschlange und
        spricht = True ist die Warteschlange leer, ohne dass der Dienst frei ist."""
        return (bool(self.version) and not self.spricht and self.auftraege.empty()
                and HAND not in self.pause_gruende
                and time.monotonic() - self.aktiv > KERN_RUHE
                and kern_version() != self.version)

    def _verbindung(self, conn: socket.socket) -> None:
        with conn:
            conn.settimeout(10)
            try:
                anfrage = json.loads(_zeile_lesen(conn))
                if WINDOWS and not self._token_passt(anfrage):
                    antwort = {"ok": False, "fehler": "Token fehlt oder passt nicht"}
                else:
                    antwort = self._bearbeiten(anfrage, conn)
                if antwort is None:  # --liefern: Kopfzeile und Ton sind schon gesendet
                    return
            except (ValueError, OSError) as e:
                antwort = {"ok": False, "fehler": f"Ungültige Anfrage: {e}"}
            except Exception as e:  # der Aufrufer soll eine Antwort bekommen, kein leeres {}
                log.exception("Anfrage gescheitert")
                antwort = {"ok": False, "fehler": f"Interner Fehler: {e}"}
            try:
                conn.sendall((json.dumps(antwort, ensure_ascii=False) + "\n").encode())
            except OSError:
                pass

    def _token_passt(self, anfrage) -> bool:
        """Windows: Auf 127.0.0.1 kann jeder Prozess jedes Benutzers verbinden; das Token aus der
        Adressdatei (nur im Profil des Benutzers lesbar) weist ihn als berechtigt aus."""
        token = anfrage.get("token") if isinstance(anfrage, dict) else None
        return isinstance(token, str) and hmac.compare_digest(token.encode(), self.token.encode())

    def _bearbeiten(self, anfrage: dict, conn: socket.socket | None = None,
                    vom_vorgaenger: bool = False) -> dict | None:
        """vom_vorgaenger: Der Auftrag stammt aus der Übergabe eines hängenden Dienstes. Ein
        markierter Text reiht sich dann nur ein, statt noch einmal Platz zu machen."""
        if not isinstance(anfrage, dict):
            return {"ok": False, "fehler": "Anfrage muss ein JSON-Objekt sein"}
        cmd = anfrage.get("cmd")
        if cmd == "status":
            return {"ok": True, "zustand": self.zustand, "fehler": self.fehler,
                    "ladezeit_s": round(self.ladezeit, 1), "spricht": self.spricht,
                    "warteschlange": self.auftraege.qsize(), "letzter_auftrag": self.letzter,
                    "version": self.version, "kern": str(SCRIPT), "atem": self.atem,
                    "mikrofon": self._mikrofon_status(), "projekt": self._sprechendes_projekt(),
                    "kopfhoerer": self._kopfhoerer_status(),
                    "ausreden": _ausreden(), "pause": self._hand_status(),
                    "ausgabe": self._ausgabe_status(), "stillstand": self._stillstand(),
                    "core_audio": self._core_audio_status(), "erholt": self.erholt}
        if cmd == "stopp":
            try:
                quelle = _feld(anfrage, "quelle", str, "")
                sonst_aktuell = _feld(anfrage, "sonst_aktuell", bool, False)
                nur_markiert = _feld(anfrage, "markiert", bool, False)
            except TypeError as e:
                return {"ok": False, "fehler": str(e)}
            if nur_markiert:
                return {"ok": True, "markiert": "beendet" if self._markiert_stoppen() else "nichts"}
            getroffen = self._stoppen(quelle, sonst_aktuell)
            if not quelle:
                # Erst danach: Beide nehmen die Player-Sperre. Verworfen ist schon alles, die Pause
                # hielte sonst die nächste Antwort fest, wenn der Ton wieder an ist
                self._pause_beenden("alles gestoppt", HAND)
            return {"ok": True, "getroffen": getroffen}
        if cmd == "pause":
            return self._hand_schalten(anfrage.get("aktion"))
        if cmd == "beenden":
            if anfrage.get("nur_fehler") is True and self.zustand != "fehler":
                return {"ok": False, "fehler": "Der Dienst hat keinen Ladefehler"}
            # Begrenzt: Hängt die Tonausgabe, ist die Player-Sperre nicht zu bekommen
            _begrenzt(self._stoppen, BEENDEN_STOPP)
            wer = stillstand.absender(stillstand.gegenstelle_pid(conn) if conn else None)
            self._dienst_beenden(("beenden nach Ladefehler, von " if anfrage.get("nur_fehler")
                                  else "beenden, von ") + wer)
            return {"ok": True}
        if cmd != "sprich":
            return {"ok": False, "fehler": f"Unbekannter Befehl: {cmd}"}
        if self.zustand == "fehler":
            return {"ok": False, "fehler": self.fehler}
        # Erst die Typen: str() machte aus null den gesprochenen Text "None", bool() aus
        # "false" ein True, und float() auf eine riesige Zahl warf OverflowError
        try:
            text = _feld(anfrage, "text", str, "").strip()
            stimme = _feld(anfrage, "stimme", str, "") or qwen.DEFAULT_VOICE
            tempo = _feld(anfrage, "tempo", float, DEFAULT_TEMPO)
            lauter = _feld(anfrage, "lauter", float, 0.0)
            quelle = _feld(anfrage, "quelle", str, "")
            ansage = _feld(anfrage, "ansage", str, "").strip()
            mit_atem = _feld(anfrage, "mit_atem", bool, False)
            warten = _feld(anfrage, "warten", bool, False)
            liefern = _feld(anfrage, "liefern", bool, False)
            vorrang = _feld(anfrage, "vorrang", bool, False)
            projekt = _feld(anfrage, "projekt", str, "").strip()
            herkunft = _feld(anfrage, "herkunft", str, "").strip()
            # Leer oder nicht im Text: Der Auftrag läuft wie ohne, abgewiesen wird er nicht
            fest = _feld(anfrage, "fest", str, "").strip()
            abloesen = _feld(anfrage, "abloesen", int, 0)
            zwischen = _feld(anfrage, "zwischen", int, 0)
            ergebnis_datei = _feld(anfrage, "ergebnis_datei", str, "")
            ergebnis_id = _feld(anfrage, "ergebnis_id", str, "")
            kennung_datei = _feld(anfrage, "kennung_datei", str, "")
            nur_erfolg = _feld(anfrage, "nur_erfolg", bool, False)
            ergebnis_ab = _feld(anfrage, "ergebnis_ab", int, 0)
            subagent = _feld(anfrage, "subagent", bool, False)
            markiert = _feld(anfrage, "markiert", bool, False)
        except (TypeError, ValueError) as e:
            return {"ok": False, "fehler": str(e)}
        if abloesen < 0 or zwischen < 0 or ergebnis_ab < 0:
            return {"ok": False, "fehler": "abloesen, zwischen und ergebnis_ab dürfen nicht "
                                           "negativ sein"}
        if liefern and (warten or conn is None):
            return {"ok": False, "fehler": "liefern geht nicht zusammen mit warten"}
        if markiert and (liefern or vorrang or zwischen):
            return {"ok": False, "fehler": "markiert geht nicht zusammen mit liefern, vorrang "
                                           "und zwischen"}
        if WINDOWS and not liefern:
            return {"ok": False, "fehler": "Unter Windows spielt der Dienst nicht selbst ab; "
                                           "Aufträge nur mit liefern oder --datei"}
        if not text:
            return {"ok": False, "fehler": "Kein Text"}
        if stimme not in stimmen():
            return {"ok": False, "fehler": f"Unbekannte Stimme: {stimme}"}
        if not 0.5 <= tempo <= 2.0:
            return {"ok": False, "fehler": "Tempo muss zwischen 0.5 und 2.0 liegen"}
        if not 0.0 <= lauter <= MAX_LAUTER:
            return {"ok": False, "fehler": f"Lauter muss zwischen 0 und {MAX_LAUTER:g} dB liegen"}
        # Nur ein Auftrag zählt als Aktivität. Status und Stopp nicht: Der Hook für
        # Claude Code stoppt auch in Sitzungen ohne Gesprächsmodus, mit
        # SPRECHEN_UNTERBRECHEN=1 bei jeder Eingabe, und hielte den Dienst samt Modell
        # sonst unbegrenzt am Leben
        self.aktiv = time.monotonic()
        # Vorrang nur für das, was der Dienst selbst spielt: Ein gelieferter Auftrag klingt auf
        # einem anderen Gerät, dort ordnen die Sperren des Hook-Skripts die Reihenfolge
        auftrag = Auftrag(text=text, stimme=stimme, tempo=tempo, mit_atem=mit_atem,
                          runde=self.runde, lauter=lauter, quelle=quelle, ansage=ansage,
                          ziel=conn if liefern else None, vorrang=vorrang and not liefern,
                          projekt=projekt, herkunft=herkunft, fest_text=fest,
                          abloesen_ms=abloesen if quelle else 0,
                          zwischen_ms=zwischen if quelle and not liefern else 0,
                          angleichen=bool(zwischen and quelle), subagent=subagent,
                          beobachtet=bool(ergebnis_datei and (ergebnis_id or kennung_datei)
                                          and not liefern),
                          anfrage=anfrage, markiert=markiert,
                          stumm_stand=_stumm_stand() if markiert else None)
        if markiert:
            return self._markiert_annehmen(auftrag, warten, vom_vorgaenger)
        self._angenommen[id(auftrag)] = auftrag
        self._eingang_melden(auftrag, anfrage)
        if auftrag.abloesen_ms or auftrag.zwischen_ms:
            # Vor dem Einreihen: Der neue Auftrag steht so nicht unter den Getroffenen
            self._abloesen(auftrag)
        if liefern:
            return self._liefern(auftrag, conn)
        self._einreihen(auftrag)
        if auftrag.beobachtet:
            threading.Thread(target=self._ergebnis_abwarten, name="ergebnis", daemon=True,
                             args=(auftrag, ErgebnisLeser(ergebnis_datei, ergebnis_id,
                                                          ergebnis_ab),
                                   nur_erfolg, kennung_datei)).start()
        return self._annahme(auftrag, warten)

    def _annahme(self, auftrag: Auftrag, warten: bool, **felder) -> dict:
        """Antwort auf einen eingereihten Auftrag, mit warten erst nach seinem Ende."""
        if warten:
            while not auftrag.fertig.wait(1.0):
                if self.ende.is_set():
                    break
            return {"ok": True, "auftrag": auftrag.ergebnis, **felder}
        return {"ok": True, "warteschlange": self.auftraege.qsize(), **felder}

    def _einreihen(self, auftrag: Auftrag) -> None:
        self.auftraege.put(auftrag)
        self._nach_ladefehler_leeren()

    def _nach_ladefehler_leeren(self) -> None:
        if self.zustand == "fehler":
            # Das Laden scheiterte seit der Prüfung in _bearbeiten: Der Sprecher ist beendet und
            # hat die Schlange womöglich schon geleert, der Auftrag bliebe für immer darin
            self._stoppen()
            self._markiert_platz_beenden()
            self._markiert_sperre_freigeben()

    # Markierter Text aus einem anderen Programm (--markiert)
    def _markiert_offen(self) -> Auftrag | None:
        """Der markierte Text, der noch wartet oder klingt."""
        auftrag = self._markiert
        if auftrag is None or auftrag.fertig.is_set() or auftrag.vorbei(self.runde):
            return None
        return auftrag

    def _markiert_annehmen(self, auftrag: Auftrag, warten: bool, vom_vorgaenger: bool) -> dict:
        """Markierter Text klingt sofort: Was gerade klingt, endet, ebenso ein älterer markierter
        Text; Rückfragen und alles, was noch nicht klang, folgen danach. Derselbe Text noch einmal
        beendet das Vorlesen. Abgelehnt wird, wo er nur still wartete: bei belegtem Mikrofon und
        ohne Tonausgabe. Der Weg ist eine Pause mit eigenem Grund (_pause_beginnen)."""
        with self._markiert_wechsel:
            alt = self._markiert_offen()
            if not vom_vorgaenger:
                if alt is not None and alt.anfrage.get("text", "").strip() == auftrag.text:
                    self._auftrag_beenden(alt)
                    log.info("Markierter Text noch einmal gewählt, Vorlesen beendet")
                    return {"ok": True, "markiert": "beendet"}
                if self.ohne_ton:
                    return {"ok": False, "fehler": "Die Tonausgabe antwortet nicht, hier klingt "
                                                   "gerade nichts"}
                if namen := self._mikrofon_belegt_jetzt():
                    return {"ok": False, "fehler": f"Mikrofon belegt von {', '.join(namen)}"}
            self._angenommen[id(auftrag)] = auftrag
            self._eingang_melden(auftrag, auftrag.anfrage)
            self._markiert = auftrag
            if vom_vorgaenger:
                self.auftraege.put(auftrag)
            else:
                self._pause_beginnen([], MARKIERT, auftrag, alt)
        self._nach_ladefehler_leeren()
        return self._annahme(auftrag, warten, markiert="angenommen",
                             laedt=self.zustand == "lädt")

    def _markiert_stoppen(self) -> bool:
        """Nur den markierten Text beenden (--stopp --markiert); False, wenn es keinen gibt."""
        with self._markiert_wechsel:
            auftrag = self._markiert_offen()
            if auftrag is None:
                return False
            self._auftrag_beenden(auftrag)
            return True

    def _markiert_platz_beenden(self) -> None:
        """Im Sprecher, sobald er frei ist: Der markierte Text ist als Nächstes dran. Eine Pause von
        Hand, die vor dem Klick begann, endet mit; eine spätere gilt auch für ihn."""
        if MARKIERT not in self.pause_gruende:
            return
        if HAND in self.pause_gruende and self.hand_seit <= self._markiert_seit:
            self._pause_beenden("markierter Text", HAND)
        self._pause_beenden("der Text ist dran", MARKIERT)

    def _markiert_sperre_freigeben(self) -> None:
        """Im Sprecher, sobald der markierte Text die Gerätesperre selbst hält oder nicht mehr
        wartet. Nicht, wenn inzwischen der nächste Platz bekommt."""
        if MARKIERT in self.geraetesperre.halter:
            with self._pause_wechsel:
                if MARKIERT not in self.pause_gruende:
                    self.geraetesperre.freigeben(MARKIERT)

    def _mikrofon_belegt_jetzt(self) -> list[str]:
        """Programme, die gerade aufnehmen, für die Annahme von markiertem Text; leer ohne den
        Schalter. Fragt selbst, in einem eigenen Thread mit Frist: Die Wache ruht nach
        MIKROFON_WACH und fehlt, solange das Modell lädt, und ihre Pause läuft MIKROFON_NACHLAUF
        nach. Ist das Mikrofon schon frei, wartet der Text nur dieses Ende ab. Ohne Antwort gilt,
        was die Wache zuletzt wusste."""
        bekannt = list(self.mikrofon_belegt) if MIKROFON in self.pause_gruende else []
        if self.plattform != "darwin" or not self._mikrofon_an():
            return []
        if self.core_audio.offen():
            return bekannt
        antwort: list[list[str]] = []

        def fragen() -> None:
            try:
                abfrage = self._mikrofon_laden()
                if abfrage is None or (laeuft := abfrage.geraet_laeuft()) is None:
                    return
                gefunden = (abfrage.prozesse(self._mikrofon_ignorieren(), os.getpid())
                            if laeuft else [])
                if gefunden is not None:
                    antwort.append([abfrage.anzeigename(p) for p in gefunden])
            # Breit wie in _mikrofon_wache: Ohne Antwort spricht der Dienst, wie dort
            except Exception:
                log.exception("Abfrage des Mikrofons gescheitert")

        if not _begrenzt(fragen, MIKROFON_VORAB):
            log.warning("Mikrofon antwortet nicht, markierter Text ohne Abfrage")
            return bekannt
        return antwort[0] if antwort else bekannt

    def _liefern(self, auftrag: Auftrag, conn: socket.socket) -> None:
        """Kopfzeile senden, Auftrag einreihen und die Verbindung offen halten, bis der
        Sprecher den Ton gesendet hat. Danach schliesst _verbindung sie, und der Aufrufer
        erkennt am Dateiende, dass nichts mehr kommt."""
        kopf = {"ok": True, "format": "s16le", "rate": qwen.SAMPLE_RATE, "kanaele": 1}
        schluss = auftrag.anfrage.get("schluss") is True
        if schluss:
            kopf["schluss"] = True  # ein älterer Dienst kennt das Feld nicht
        try:
            conn.sendall((json.dumps(kopf) + "\n").encode())
        except OSError:
            self._ende(auftrag, "fehler")
            return None
        # Ein Stueck Audio kann laenger dauern als die 10 s fuer Anfragen, und sendall
        # wartet, solange der Aufrufer nicht liest
        conn.settimeout(LIEFERN_TIMEOUT)
        self._einreihen(auftrag)
        while not auftrag.fertig.wait(1.0):
            if self.ende.is_set():
                break
        if schluss and auftrag.fertig.is_set() and not auftrag.ergebnis.get("abgebrochen"):
            try:
                conn.sendall(SCHLUSS)
            except OSError:
                pass  # der Aufrufer ist fort
        return None

    # Messpunkte der Kette: je Auftrag eine Zeile beim Eingang und genau eine am Ende, auch ohne
    # Kennung, damit die Auswertung sieht, wer vor wem wartete; ohne Endzeile gilt er als offen
    def _eingang_melden(self, auftrag: Auftrag, anfrage: dict) -> None:
        auftrag.nr = next(self._nr)
        auftrag.kette, auftrag.kette_aufruf_ms = _kette_lesen(anfrage)
        werte = {"nr": auftrag.nr, "quelle_k": _quelle_kennung(auftrag.quelle),
                 "geliefert": auftrag.ziel is not None, "vorrang": auftrag.vorrang,
                 "vor_ihm": self.auftraege.qsize(), "in_arbeit": self.in_arbeit is not None,
                 "kalt": self.zustand == "lädt", "eingang_ms": auftrag.eingang_ms,
                 "mono_ms": round(auftrag.eingang * 1000)}
        if auftrag.abloesen_ms:
            werte["abloesen"] = True
        if auftrag.zwischen_ms:
            werte["zwischen"] = True
        if auftrag.subagent:
            werte["subagent"] = True
        if auftrag.beobachtet:
            werte["beobachtet"] = True
        if auftrag.markiert:
            werte["markiert"] = True
        if auftrag.kette:
            werte["kette"] = auftrag.kette
            werte["client_ms"] = auftrag.eingang_ms - auftrag.kette_aufruf_ms
            senden_ms = anfrage.get("kette_senden_ms")
            if isinstance(senden_ms, int) and not isinstance(senden_ms, bool):
                werte["senden_ms"] = auftrag.eingang_ms - senden_ms
            werte["dienst_gestartet"] = anfrage.get("kette_dienst_gestartet") is True
        log.info("Eingang: %s", json.dumps(werte))

    def _ende(self, auftrag: Auftrag, grund: str, werte: dict | None = None) -> None:
        """Endzeile Auftrag mit grund (fertig, abgebrochen, angehalten, still, gestoppt,
        abgeloest, verfallen, fehler, uebergeben), höchstens einmal je Auftrag; werte kommen
        davor (ein fertiger Auftrag hat seine Zeiten wie bisher). Ein abgelöster Auftrag meldet
        abgeloest statt abgebrochen oder gestoppt; spielte er noch zu Ende, bleibt es bei fertig.
        Hat ihn das Ergebnis seines Aufrufs beendet, steht zusätzlich erledigt da, und ergebnis_ms
        sagt, wann es gefunden war."""
        if auftrag.ende_gemeldet:
            return
        auftrag.ende_gemeldet = True
        self._angenommen.pop(id(auftrag), None)
        if (auftrag.abgeloest or auftrag.erledigt) and grund in ("abgebrochen", "gestoppt"):
            grund = "abgeloest"
        if auftrag.erledigt:
            auftrag.zeiten.setdefault("ergebnis", auftrag.erledigt[0])
        auftrag.zeiten.setdefault("ende", time.monotonic())
        zeile = dict(werte or {})
        zeile.update({"nr": auftrag.nr, "grund": grund, "eingang_ms": auftrag.eingang_ms})
        if auftrag.erledigt and grund == "abgeloest":
            zeile["erledigt"] = True
        if auftrag.kette:
            zeile["kette"] = auftrag.kette
        if auftrag.fortsetzung:
            zeile["fortsetzung"] = True
        for name, zeit in auftrag.zeiten.items():
            zeile[f"{name}_ms"] = round((zeit - auftrag.eingang) * 1000)
        zeile.update(auftrag.messung)
        log.info("Auftrag: %s", json.dumps(zeile, ensure_ascii=False))

    def _player_messung_zuruecksetzen(self) -> None:
        player = self.player
        if player is not None and hasattr(player, "start_info"):
            player.start_grund = None
            player.start_info = None
            player.erster_block = None
            player.starts = 0
            player.leer_seit = None
            player.luecken = 0.0
            # Je Auftrag ein Neustart von PortAudio (Player._oeffnen)
            player.neustart_versucht = False
            player.oeffnen_fehler = None

    def _start_grund(self, grund: str) -> None:
        """Grund für den nächsten start_stream, den der Dienst selbst auslöst."""
        if hasattr(self.player, "start_info"):
            self.player.start_grund = grund

    def _player_messung(self, auftrag: Auftrag) -> None:
        """Nach stop_stream: Start und ersten Block des Players in die Messung des Auftrags. Der
        erste Ton ist die Zeit am DAC des ersten Blocks plus die Stille am Anfang des ersten
        Stücks; ist die Uhr von PortAudio nicht als die von time.monotonic belegt, die Zeit des
        callbacks (ton_quelle)."""
        player = self.player
        info = getattr(player, "start_info", None)
        if not isinstance(info, dict) or "eingereiht" not in auftrag.zeiten:
            return
        m = auftrag.messung
        if "zeit" in info:
            auftrag.zeiten["start"] = info["zeit"]
        for name in ("grund", "puffer_ms", "noetig_ms", "faktor", "latenz_ms", "ausgabe"):
            if name in info:
                m["start_grund" if name == "grund" else name] = info[name]
        m["starts"] = getattr(player, "starts", 0)
        luecken = getattr(player, "luecken", 0.0)
        if isinstance(luecken, float) and luecken > 0:
            m["luecken_ms"] = round(luecken * 1000)
        block = getattr(player, "erster_block", None)
        if not block:
            return
        dac, jetzt, mono = block
        auftrag.zeiten["callback"] = mono
        if (isinstance(dac, float) and isinstance(jetzt, float) and dac > 0
                and abs(jetzt - mono) < DAC_UHR_TOLERANZ):
            basis, m["ton_quelle"] = dac, "dac"
            m["dac_ms"] = round((dac - jetzt) * 1000)
        else:
            basis, m["ton_quelle"] = mono, "callback"
        stille = m.get("stille_ms")
        if stille is not None:
            auftrag.zeiten["ton"] = basis + stille / 1000

    def _stoppen(self, quelle: str = "", sonst_aktuell: bool = False) -> str:
        """Ausgabe abbrechen. Mit quelle nur die Auftraege dieses Aufrufers, sonst alle:
        Laufen mehrere Sitzungen nebeneinander, soll ein Stopp in der einen nicht die
        Antwort der anderen abschneiden. Findet ein Stopp mit quelle nichts und ist
        sonst_aktuell gesetzt, trifft er den Auftrag einer anderen Quelle, den der Dienst gerade
        selbst abspielt (nicht einen gelieferten), ohne die Warteschlange: Ein Stoppwort kommt
        im Fenster mit dem Fokus an, gesprochen hat vielleicht eine andere Sitzung. Gibt
        zurueck, was getroffen wurde: "eigene", "aktuell", "nichts" oder ohne quelle "alle"."""
        # Alles unter der Player-Sperre: Der Sprecher reiht Audio nur unter ihr ein und
        # prueft dabei, ob sein Auftrag vorbei ist. Ohne sie konnte der Sprecher zwischen
        # Markieren und flush den naechsten Auftrag beginnen, und der flush traf dessen Ton
        # Vorher schon den Zeitpunkt: Hängt die Tonausgabe, kommt dieser Stopp nicht an die Sperre,
        # und der Nachfolger spräche sonst, was der Nutzer gestoppt hat (_offene_auftraege)
        if quelle:
            self._gestoppt[quelle] = time.monotonic()
        else:
            self._stopp_alle = time.monotonic()
        verworfen: list[Auftrag] = []
        try:
            return self._stoppen_gesperrt(quelle, sonst_aktuell, verworfen)
        finally:
            # Der Stummschalter leert die Schlange mit einem Stopp für alle. Wer ihn umlegt, will
            # Ruhe, nicht löschen: Was wartete, gilt als verpasst. Ohne die Sperre, es schreibt
            # Dateien
            if verworfen and _stumm():
                for auftrag in verworfen:
                    _still_vermerken(auftrag, STILL_STUMM)

    def _stoppen_gesperrt(self, quelle: str, sonst_aktuell: bool,
                          verworfen: list[Auftrag]) -> str:
        """Der Teil von _stoppen unter der Player-Sperre; verworfen bekommt, was ein Stopp für
        alle aus der Warteschlange nimmt."""
        with self._player_sperre:
            if quelle:
                # Zeitpunkt zuerst: Ein Auftrag, den der Sprecher schon aus der Warteschlange
                # genommen, aber noch nicht als aktuell gesetzt hat, faende sonst keine der
                # beiden Pruefungen darunter; _uebernehmen vergleicht mit diesem Zeitpunkt
                self._gestoppt[quelle] = time.monotonic()
                wartende = False
                with self.auftraege.mutex:
                    for wartend in self.auftraege.queue:
                        if wartend.quelle == quelle:
                            wartend.abbruch.set()
                            wartende = True
                aktuell = self.aktuell
                pausiert = self._pausiert
                markiert = self._markiert_offen()
                if aktuell is not None and aktuell.quelle == quelle:
                    getroffen = "eigene"
                elif (markiert is not None and sonst_aktuell and not wartende
                      and (MARKIERT in self.pause_gruende or aktuell is None
                           or aktuell.ziel is not None)):
                    # Er ist als Nächstes dran, zu hören ist noch nichts: Gemeint ist er. Träfe
                    # der Stopp, was davor noch rechnet, spräche er danach trotzdem
                    aktuell = markiert
                    getroffen = "aktuell"
                elif (aktuell is not None and aktuell.ziel is None and not aktuell.wartet
                      and sonst_aktuell and not wartende):
                    # Nur was der Dienst selbst abspielt: Ein gelieferter Auftrag ist oft die
                    # naechste Antwort, die auf dem Geraet noch auf die Sperre des Players
                    # wartet; was dort klingt, stoppt der Aufrufer an der Sperre. Dasselbe gilt
                    # fuer einen eigenen Auftrag, der hier auf die Sperre wartet
                    getroffen = "aktuell"
                elif (self.pause and sonst_aktuell and not wartende and pausiert is not None
                      and not pausiert.vorbei(self.runde)):
                    # In der Pause bei belegtem Mikrofon klingt nichts; gemeint ist die Antwort,
                    # die sie angehalten hat. Der Sprecher räumt sie in der Pause ab
                    aktuell = pausiert
                    getroffen = "aktuell"
                else:
                    return "eigene" if wartende else "nichts"
                aktuell.abbruch.set()
            else:
                self.runde += 1
                while True:
                    try:
                        wartend = self.auftraege.get_nowait()
                    except queue.Empty:
                        break
                    if wartend.fortsetzung:
                        # Das Ergebnis teilt sie mit dem Original, dort stand noch nicht
                        # abgebrochen; --warten meldete sonst eine fertige Antwort
                        wartend.ergebnis["abgebrochen"] = True
                    # Nach einem Ladefehler leert dieser Stopp die Schlange; mit dem Grund, sonst
                    # hielte --warten den Auftrag für gestoppt
                    if self.zustand == "fehler":
                        wartend.ergebnis["fehler"] = self.fehler
                    self._ende(wartend, "fehler" if self.zustand == "fehler" else "gestoppt")
                    wartend.fertig.set()
                    verworfen.append(wartend)
                aktuell = self.aktuell
                if aktuell is not None:
                    # Unter Windows bricht das die Erzeugung schon mitten im Satz ab
                    aktuell.abbruch.set()
                getroffen = "alle"
            if aktuell is not None and aktuell.ziel is not None:
                # Mit --liefern kann der Sprecher in sendall haengen, wenn der Aufrufer nicht
                # mehr liest (Netz weg). Das Flag allein saehe er erst nach LIEFERN_TIMEOUT;
                # shutdown laesst sendall sofort scheitern
                try:
                    aktuell.ziel.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
            if self.player is not None:
                self.player.flush()
            return getroffen

    def _abloesen(self, neu: Auftrag) -> None:
        """Die Aufträge mit Vorrang der Quelle von neu beenden, die älter sind (zeit_ms): Eine
        Rückfrage oder Freigabe ist erledigt, wenn dieselbe Sitzung weitergeht. Zuerst die
        Grenze, die _uebernehmen prüft; dann unter der Player-Sperre, wie der Stopp je Quelle,
        die wartenden, den abgeholten und den, der gerade spielt. Nur dann leert flush den
        Puffer, sonst klänge dort eine andere Antwort. Ein gelieferter Auftrag hat nie Vorrang
        und bleibt; eine Fortsetzung teilt abbruch mit ihrem Original.
        Ebenso enden ältere Zwischensätze der Quelle, aber nur, solange sie nicht klingen: Der
        kurze Satz endet sonst mitten im Wort. Ist neu selbst ein Zwischensatz, trifft er nur
        ältere Zwischensätze; eine offene Rückfrage bleibt. Die Freigabe eines Subagenten
        (subagent) bleibt, wenn neu aus dem Hauptfaden kommt: Der Subagent wartet womöglich noch."""
        quelle, zeit = neu.quelle, neu.zeit_ms
        nur_zwischen = not neu.abloesen_ms
        if not nur_zwischen:
            for grenze in (self._abgeloest, *([self._abgeloest_subagent] if neu.subagent else [])):
                grenze[quelle] = max(zeit, grenze.get(quelle, 0))
        getroffen = 0
        with self._player_sperre:
            with self.auftraege.mutex:
                kandidaten = list(self.auftraege.queue)
            aktuell = self.aktuell
            for auftrag in {id(a): a for a in (*kandidaten, self.in_arbeit, aktuell)
                            if a is not None}.values():
                if (auftrag is neu or auftrag.quelle != quelle
                        or auftrag.zeit_ms >= zeit or auftrag.vorbei(self.runde)):
                    continue
                if auftrag.zwischen_ms:
                    if "eingereiht" in auftrag.zeiten:
                        continue  # klingt schon; gesetzt unter der Player-Sperre
                elif (nur_zwischen or not auftrag.vorrang
                        or (auftrag.subagent and not neu.subagent)):
                    continue
                auftrag.abgeloest = True
                auftrag.abbruch.set()
                getroffen += 1
                if auftrag is aktuell and auftrag.ziel is None and self.player is not None:
                    self.player.flush()
        if getroffen:
            log.info("%d Auftrag/Aufträge derselben Quelle abgelöst", getroffen)

    def _ergebnis_abwarten(self, auftrag: Auftrag, leser: ErgebnisLeser,
                           nur_erfolg: bool, kennung_datei: str = "") -> None:
        """Eigener Faden je Auftrag mit --bis-ergebnis: beendet ihn, sobald das Ergebnis seines
        Aufrufs im Transkript steht. Ohne Kennung wartet er zuerst auf die aus kennung_datei
        (--kennung-aus). Endet mit dem Auftrag; dazu mit dem Dienst und nach einem
        Ladefehler, denn dann setzt niemand mehr fertig. Schweigen lässt ihn nur das gefundene
        Ergebnis: Ist die Datei nicht lesbar, spielt er zu Ende, ebenso mit nur_erfolg nach einem
        Fehler."""
        while not self.ende.is_set() and self.zustand != "fehler":
            if not leser.kennung:
                leser.kennung = _kennung_lesen(kennung_datei)
            try:
                gefunden = leser.lesen() if leser.kennung else ""
            except (OSError, ValueError) as e:
                log.error("Transkript nicht lesbar (%s), Auftrag %d spielt zu Ende",
                          type(e).__name__, auftrag.nr)
                return
            if gefunden:
                if gefunden == "erfolg" or not nur_erfolg:
                    self._erledigen(auftrag)
                return
            if auftrag.fertig.wait(ERGEBNIS_TAKT):
                return

    def _erledigen(self, auftrag: Auftrag) -> None:
        """Genau diesen Auftrag beenden, ob er wartet, abgeholt ist oder klingt. Unter der
        Player-Sperre wie _abloesen. flush nur, wenn er selbst spielt oder seine Fortsetzung; die
        ist ein anderes Objekt, deshalb der Vergleich über das geteilte abbruch."""
        with self._player_sperre:
            if auftrag.fertig.is_set() or auftrag.vorbei(self.runde):
                return
            auftrag.erledigt.append(time.monotonic())
            self._abbrechen_gesperrt(auftrag)

    def _abbrechen_gesperrt(self, auftrag: Auftrag) -> None:
        """Unter _player_sperre: auftrag oder seine Fortsetzung beenden, samt Ton im Puffer."""
        auftrag.abbruch.set()
        aktuell = self.aktuell
        if (aktuell is not None and aktuell.abbruch is auftrag.abbruch
                and self.player is not None):
            self.player.flush()

    def _auftrag_beenden(self, auftrag: Auftrag) -> None:
        with self._player_sperre:
            self._abbrechen_gesperrt(auftrag)

    def _zwischen_verfallen(self, auftrag: Auftrag) -> bool:
        """Ob ein Zwischensatz zu alt ist, um noch zu klingen (ZWISCHEN_HOECHSTENS)."""
        return (auftrag.zwischen_ms > 0
                and _ms_epoch() - auftrag.zeit_ms > ZWISCHEN_HOECHSTENS * 1000)

    def _sprechendes_projekt(self) -> str:
        """Projekt des Auftrags, den der Dienst gerade spricht oder liefert, wie die Ansage es
        nennt; für die Statuszeile der App. Aus dem Merkmal einer fertigen Antwort oder dem
        Feld herkunft, sonst aus der Ansage; leer, wenn nichts spricht oder der Auftrag keines
        nennt."""
        auftrag = self.aktuell
        if auftrag is None or not self.spricht:
            return ""
        if auftrag.projekt or auftrag.herkunft:
            return _projekt_anzeige(auftrag.projekt or auftrag.herkunft)
        treffer = ANSAGE_PROJEKT.fullmatch(auftrag.ansage.strip())
        return treffer.group(1) if treffer else ""

    @staticmethod
    def _wird_still(auftrag: Auftrag) -> str:
        """Warum der Auftrag jetzt schweigen würde: "stumm" (fertige Antwort eines stummen
        Projekts), "solo" (Projekt nicht im Solo), sonst leer."""
        if auftrag.projekt and _projekt_stumm(auftrag.projekt):
            return "stumm"
        if _solo_schweigt(auftrag.herkunft or auftrag.projekt):
            return "solo"
        return ""

    def _projekt_still(self, auftrag: Auftrag) -> bool:
        """Auftrag mit dem Merkmal einer fertigen Antwort, dessen Projekt inzwischen stumm ist,
        oder mit einem Projekt, das nicht im Solo steht: endet still, bevor er beginnt; auch eine
        Fortsetzung. True, wenn er verworfen ist. Was schon klingt, spielt zu Ende."""
        grund = self._wird_still(auftrag)
        if not grund:
            return False
        if grund == "solo":
            log.info("Projekt %s ist nicht im Solo, Auftrag verworfen",
                     auftrag.herkunft or auftrag.projekt)
        else:
            log.info("Projekt %s ist stumm, Auftrag verworfen", auftrag.projekt)
        self._ende(auftrag, "still")
        # An Ort und Stelle: Eine Fortsetzung teilt das Ergebnis mit dem Original
        auftrag.ergebnis["abgebrochen"] = True
        auftrag.fertig.set()
        return True

    def _uebernehmen(self, auftrag: Auftrag) -> bool:
        """Auftrag aus der Warteschlange als aktuell setzen; False, wenn er schon gestoppt ist."""
        # Erst setzen, dann pruefen: Ein Stopp fuer diese Quelle sieht den Auftrag dann
        # als aktuell, oder sein Zeitpunkt steht schon in _gestoppt
        self.aktuell = auftrag
        if auftrag.quelle and auftrag.eingang <= self._gestoppt.get(auftrag.quelle, -1.0):
            auftrag.abbruch.set()
        grenze = self._abgeloest_subagent if auftrag.subagent else self._abgeloest
        if ((auftrag.vorrang or auftrag.zwischen_ms) and auftrag.quelle
                and auftrag.zeit_ms < grenze.get(auftrag.quelle, 0)):
            # Ein jüngerer Auftrag derselben Quelle hat ihn schon abgelöst
            auftrag.abgeloest = True
            auftrag.abbruch.set()
        verfallen = not auftrag.vorbei(self.runde) and self._zwischen_verfallen(auftrag)
        if verfallen:
            auftrag.abbruch.set()
        if auftrag.vorbei(self.runde):
            self.aktuell = None
            if auftrag.fortsetzung:
                # Das Ergebnis teilt sie mit dem Original, dort stand noch nicht abgebrochen
                auftrag.ergebnis["abgebrochen"] = True
                log.info("Fortsetzung verworfen (gestoppt)")
            self._ende(auftrag, "verfallen" if verfallen else "gestoppt")
            auftrag.fertig.set()
            return False
        return True

    # Sprechen
    def _sprecher(self) -> None:
        start = time.monotonic()
        try:
            # Schwere Importe erst hier: Der Socket steht dann schon, und der Aufrufer
            # muss nicht auf das Laden warten. Unter Windows spielt der Dienst nicht selbst ab
            if not WINDOWS:
                # Das Paket hier, damit nicht zwei Threads es zugleich importieren
                import mlx_audio.tts  # noqa: F401
                self._ton_importieren()

            model = self.modell = qwen.modell_laden()
        except Exception as e:  # jeder Ladefehler soll beim Aufrufer ankommen
            self.zustand, self.fehler = "fehler", f"Modell nicht ladbar: {e}"
            # atem.py lädt erst nach dem Modell; ob es da ist, weiß der Dienst hier nicht
            self.atem = "ungeprüft"
            log.error("%s", self.fehler)
            self._zustand_melden()
            self._nach_ladefehler_leeren()
            return
        self.attenuate = self._atem_laden()
        self.atem_kennung = getattr(sys.modules.get("atem"), "MODEL_REVISION", "")
        self.atem_verstaerkung = (getattr(sys.modules.get("atem"), "verstaerkung", None)
                                  if self.attenuate is not None else None)
        self.strom_an = strom_moeglich()
        self.stimme_pruefen = not WINDOWS and hasattr(model, "extract_speaker_embedding")
        self.nach_laden = True
        if not WINDOWS:
            self._ton_abwarten()
            self.ohne_ton = not self._player_bauen()
        self.ladezeit = time.monotonic() - start
        self.zustand = "bereit"
        self._zustand_melden()
        log.info("Modell geladen in %.1f s, Streaming %s%s", self.ladezeit,
                 "an" if self.strom_an else "aus",
                 ", noch ohne Tonausgabe, nur Lieferungen" if self.ohne_ton else "")

        # Je Stimme (ref_audio, ref_text, Zusatzreferenzen aus qwen.haltungen_laden)
        refs: dict[str, tuple] = {}
        while not self.ende.is_set():
            if self._mikrofon_haelt_an():
                continue
            if self.ohne_ton and self._player_bauen():
                self.ohne_ton = False
                self._zustand_melden()
                log.info("Tonausgabe geladen, lokale Aufträge laufen")
            try:
                if self.ohne_ton:
                    self._ohne_ton_aufraeumen()
                    auftrag = self.auftraege.lieferung(timeout=OHNE_TON_RUNDE)
                else:
                    auftrag = self.auftraege.get(timeout=1.0)
            except queue.Empty:
                self._markiert_sperre_freigeben()  # gestoppt, bevor er an der Reihe war
                # Jetzt, damit der nächste Auftrag nicht darauf wartet
                self._ausgabe_folgen()
                continue
            if not auftrag.markiert:
                self._markiert_sperre_freigeben()
            # Messpunkte: abgeholt beim ersten Abholen, mikrofon nach dem Zurückstellen, das ihn
            # durchlässt (zurueck zählt die Runden davor), uebernahme danach
            auftrag.zeiten.setdefault("abgeholt", time.monotonic())
            self._fortschritt = time.monotonic()
            self.in_arbeit = auftrag
            # Ein stummes Projekt vor dem Zurückstellen: Sonst wartete es die Pause bei belegtem
            # Mikrofon ab und verfiele dann
            if self._projekt_still(auftrag):
                self.in_arbeit = None
                continue
            if self._zurueckstellen(auftrag):
                auftrag.messung["zurueck"] = auftrag.messung.get("zurueck", 0) + 1
                self.in_arbeit = None
                continue
            auftrag.zeiten["mikrofon"] = time.monotonic()
            if auftrag.ziel is None and self._kopfhoerer_still(auftrag):
                self.in_arbeit = None
                continue
            if not self._uebernehmen(auftrag):
                self.in_arbeit = None
                continue
            auftrag.zeiten["uebernahme"] = time.monotonic()
            self.spricht = True
            self._zustand_melden()
            try:
                if auftrag.stimme not in refs:
                    refs[auftrag.stimme] = (*qwen.referenz_laden(model, auftrag.stimme),
                                            qwen.haltungen_laden(model, auftrag.stimme))
                    if refs[auftrag.stimme][2]:
                        log.info("Stimme %s mit Haltungen: %s", auftrag.stimme,
                                 ", ".join(refs[auftrag.stimme][2]))
                ref_audio, ref_text, haltungen = refs[auftrag.stimme]
                if auftrag.ernst is None and qwen.ERNST in haltungen and not auftrag.angleichen:
                    auftrag.ernst = set()
                auftrag.beginn = time.monotonic()
                auftrag.zeiten["beginn"] = auftrag.beginn
                if auftrag.fest_text and auftrag.plan is None:
                    auftrag.plan = self._plan_mit_vorrat(auftrag)
                # Eine Klammer in markiertem Text meint keinen Laut der Stimme
                if (auftrag.plan is None and not auftrag.markiert
                        and laute.LAUT.search(auftrag.text)):
                    auftrag.plan = self._mit_lauten(auftrag, auftrag.text)
                    if not auftrag.plan and auftrag.ziel is not None:
                        # Nur ein Laut, den die Stimme nicht hat: ein Hauch Stille, denn ein
                        # Player ohne Eingabe endet mit einem Fehler
                        auftrag.plan = [("", True, np.zeros(qwen.SAMPLE_RATE // 10, np.float32))]
                        auftrag.ansage = ""
                if auftrag.plan is not None:
                    auftrag.plan = plan_mit_ansage(auftrag, self.letzte_quelle,
                                                   self._vorrat_fuer(auftrag))
                else:
                    auftrag.text = text_mit_ansage(auftrag, self.letzte_quelle)
                auftrag.zeiten["plan"] = time.monotonic()
                with qwen.ohne_wortlaut(auftrag.markiert):
                    self._sprechen(model, auftrag, ref_audio, ref_text,
                                   None if auftrag.mit_atem else self.attenuate, haltungen)
                if auftrag.ergebnis.get("audio_s"):
                    self.letzte_quelle = auftrag.quelle
            except KeinKopfhoerer as e:
                # Er verschwand zwischen der Prüfung und dem Öffnen oder mitten in der Antwort
                self._ohne_kopfhoerer_beenden(auftrag, str(e))
                if self.player.stream is not None:
                    self._abriss_aufraeumen()
                with self._player_sperre:
                    self.player.flush()
            except Exception as e:
                # Ohne das endete der Sprecher-Thread, etwa wenn kein Ausgabegeraet da ist,
                # und der Dienst naehme weiter Auftraege an, ohne je zu sprechen
                log.exception("Auftrag gescheitert")
                if e is getattr(self.player, "oeffnen_fehler", None):
                    self._ausgabe_gescheitert(e)
                self._ende(auftrag, "fehler")
                # An Ort und Stelle: Eine Fortsetzung teilt das Ergebnis mit dem Original
                auftrag.ergebnis.clear()
                auftrag.ergebnis.update({"abgebrochen": True, "fehler": str(e)})
                if self._rechenweg_tot():
                    break
                with self._player_sperre:
                    try:
                        if self.player is not None:
                            self.player.flush()
                    except Exception:
                        log.exception("Player nicht zurückgesetzt")
            finally:
                self.aktuell = None
                self.in_arbeit = None
                self._eingereiht = None
                self.spricht = False
                self.aktiv = time.monotonic()
                if not auftrag.angehalten:
                    # Angehalten: Die Fortsetzung teilt das Event und setzt es am Ende
                    auftrag.fertig.set()
                self._zustand_melden()

    # Laden der Tonausgabe, getrennt vom Modell
    def _ton_importieren(self) -> None:
        """AudioPlayer in einem eigenen Thread importieren. Er zieht sounddevice nach, und dessen
        Import ruft Pa_Initialize auf: Hängt coreaudiod, kehrt er nicht zurück. Modell und Atem
        brauchen ihn nicht. Ergebnis und Ende stehen in eigenen Feldern, nicht in sys.modules, denn
        dort steht auch ein halb geladenes Modul."""
        self._ton_fehler = ""
        self._ton_fertig.clear()
        self._ton_laden = time.monotonic()

        def laden() -> None:
            try:
                # Vor dem Import, der PortAudio startet: Wechselt das Gerät dazwischen, folgt der
                # Dienst einmal zu viel statt einmal zu wenig
                self._ausgabe_offen = self._ausgabe_lesen()
                from mlx_audio.tts.audio_player import AudioPlayer
                ausgabe_waehlen()
                self._ton_klasse = AudioPlayer
            # Breit: Ohne PortAudio (OSError), ohne Paket oder mit einem Fehler aus PortAudio
            # soll der Grund bei den lokalen Aufträgen ankommen, der Thread endet sonst still
            except Exception as e:
                self._ton_fehler = f"Tonausgabe nicht ladbar: {e}"
                self._ton_fehler_zeit = time.monotonic()
                if self.ausgabe_seit_ms is None:
                    self.ausgabe_seit_ms = _ms_epoch()
                log.error("%s; Lieferungen an andere Geräte laufen weiter", self._ton_fehler)
            finally:
                self._ton_laden = 0.0
                self._ton_fertig.set()

        threading.Thread(target=laden, name="ton", daemon=True).start()

    def _ton_abwarten(self) -> None:
        """Nach dem Modell höchstens bis TON_WARTEN nach Beginn des Imports auf ihn warten, damit
        die Reihenfolge beim normalen Start bleibt; eine Lieferung braucht ihn nicht."""
        frist = self._ton_laden + stillstand.TON_WARTEN
        while (not self._ton_fertig.wait(0.05) and time.monotonic() < frist
               and not self.ende.is_set() and not self.auftraege.hat_lieferung()):
            pass

    def _player_bauen(self) -> bool:
        """Player samt seinen Wachen anlegen, sobald der Import fertig ist. Solange coreaudiod
        hängt oder eine Probe offen ist, noch nicht: Der Import kam am 24.12.2026 zurück, ohne dass
        es wieder antwortete, und der erste Auftrag hinge dann im Player."""
        if not self._ton_fertig.is_set() or self._ton_klasse is None or self.core_audio.offen():
            return False
        self.player = mit_lautstaerke(self._ton_klasse)(sample_rate=qwen.SAMPLE_RATE)
        self.player.neu_starten = self._portaudio_neu
        self.player.geoeffnet = self._ausgabe_geoeffnet
        self.player.pruefen = self._ausgabe_pruefen
        if not self.ausgabe_fehler:
            self.ausgabe_seit_ms = None
        if self.plattform == "darwin" and self.core_audio.haengt is None:
            self.core_audio.gesund()
        threading.Thread(target=self._lautstaerke_wache, daemon=True).start()
        if self.plattform == "darwin":
            # Lädt mikrofon.py im eigenen Thread; der Sprecher fragt Core Audio nie selbst
            if self._mikrofon_laden() is not None:
                threading.Thread(target=self._mikrofon_wache, daemon=True).start()
            if self._kopfhoerer_laden() is not None:
                threading.Thread(target=self._ausgabe_wache, name="ausgabe", daemon=True).start()
        else:
            self.mikrofon_stand = "unbekannt"
        return True

    def _ohne_ton_aufraeumen(self) -> None:
        """Lokale Aufträge, solange der Player fehlt: gestoppte beenden, zu alte verfallen lassen
        (_wartende_aufraeumen). Hängt coreaudiod, endet einer mit --warten gleich mit Fehler, sonst
        wartete der Aufrufer minutenlang. Scheiterte der Import, enden alle, die davor kamen, mit
        dem Grund; ein späterer Auftrag löst einen neuen Versuch aus, wie sonst nach einem
        Ladefehler ein neuer Dienst."""
        self._wartende_aufraeumen(nur_lokale=True)
        with self.auftraege.mutex:
            lokale = [a for a in self.auftraege.queue if a.ziel is None]
        if self._ton_fehler and self._ton_fertig.is_set():
            weg = [a for a in lokale if a.eingang <= self._ton_fehler_zeit]
            grund = self._ton_fehler
            if len(weg) < len(lokale):
                self._ton_importieren()
        elif self.core_audio.haengt:
            weg = [a for a in lokale if a.anfrage.get("warten") is True]
            grund = "Core Audio antwortet nicht, hier klingt nichts"
        else:
            return
        with self.auftraege.mutex:
            # Ein Stopp für alle kann sie inzwischen geholt und beendet haben
            weg = [a for a in weg if any(a is b for b in self.auftraege.queue)]
            bleibt = [a for a in self.auftraege.queue if not any(a is b for b in weg)]
            self.auftraege.queue.clear()
            self.auftraege.queue.extend(bleibt)
        for a in weg:
            a.ergebnis.update({"abgebrochen": True, "fehler": grund})
            self._ende(a, "fehler")
            a.fertig.set()

    def _core_audio_status(self) -> dict:
        """haengt: true, false (hat geantwortet) oder null (nicht geprüft oder unbekannt)."""
        stand = self.core_audio
        haengt, seit = stand.haengt, stand.seit
        return {"haengt": haengt,
                "seit_ms": (_ms_epoch() - round((time.monotonic() - seit) * 1000)
                            if haengt else None)}

    def _core_audio_verdacht(self) -> float:
        """Seit wann etwas auf ein hängendes coreaudiod deutet (monotonic), sonst 0: Der Import
        der Tonausgabe dauert länger als TON_WARTEN, oder sie gilt als gestört."""
        jetzt = time.monotonic()
        if (beginn := self._ton_laden) and jetzt - beginn >= stillstand.TON_WARTEN:
            return beginn
        return jetzt if self._ausgabe_gestoert() else 0.0

    # Tonausgabe (AUSGABE_NEUSTART, AUSGABE_GESTOERT_AB)
    def _ausgabe_gestoert(self) -> bool:
        return bool(self._ton_fehler) or self.ausgabe_fehler >= AUSGABE_GESTOERT_AB

    def _ausgabe_status(self) -> dict:
        return {"gestoert": self._ausgabe_gestoert(), "fehler_in_folge": self.ausgabe_fehler,
                "seit_ms": self.ausgabe_seit_ms,
                "meldung": self._ton_fehler or self.ausgabe_meldung,
                "neustarts": self.portaudio_neustarts,
                "haengt": self.portaudio_haengt or self._stillstand() is not None}

    # Aufsicht über einen Dienst, der steht (stillstand.py)
    def _stillstand(self, frist: float = stillstand.AUFRUF_MELDEN) -> dict | None:
        """Ob der Dienst steht: {"aufruf", "seit_s"}, sonst None. aufruf nennt den Aufruf an die
        Tonausgabe, der seit frist Sekunden nicht zurückkam (starten, beenden, abbrechen),
        "neustart", wenn der von PortAudio hing (er hat mit PORTAUDIO_FRIST schon gewartet), oder
        "auftrag", wenn der laufende Auftrag seit FORTSCHRITT_FRIST nicht weiterkommt. Ein Import
        der Tonausgabe, der hängt, zählt nicht dazu: Der Dienst arbeitet weiter, und ein neuer
        hinge ebenso (_core_audio_verdacht). Nimmt
        keine Sperre, denn die des Players hält gerade der hängende Thread. Ein Auftrag, der auf
        die Sperre des Geräts oder das Ende der Pause wartet, steht nicht; bei einem gelieferten
        bestimmt der Aufrufer, wie schnell es geht (LIEFERN_TIMEOUT)."""
        jetzt = time.monotonic()
        if self.portaudio_haengt:
            return {"aufruf": "neustart", "seit_s": round(jetzt - self._portaudio_seit)}
        aufrufe = getattr(self.player, "aufrufe", None)
        if isinstance(aufrufe, dict):
            for name, beginn in list(aufrufe.values()):
                if jetzt - beginn >= frist:
                    return {"aufruf": name, "seit_s": round(jetzt - beginn)}
        auftrag = self.in_arbeit
        # MARKIERT allein zählt nicht als Pause: Sie endet erst, wenn der Sprecher frei ist, und
        # verdeckte sonst, dass er steht
        if (auftrag is None or auftrag.ziel is not None or auftrag.wartet
                or (self.pause and self.pause_gruende != {MARKIERT})):
            return None
        block = getattr(self.player, "letzter_block", 0.0)
        letzter = max(self._fortschritt, block if isinstance(block, float) else 0.0)
        if jetzt - letzter >= stillstand.FORTSCHRITT_FRIST:
            return {"aufruf": "auftrag", "seit_s": round(jetzt - letzter)}
        return None

    def _aufsicht(self) -> None:
        """Eigener Thread, solange der Dienst läuft: meldet einen Stillstand in der Zustandsdatei
        (Symbol der App) und startet den Dienst ab AUFRUF_FRIST neu (_erholen). Unter macOS fragt
        er dazu, ob coreaudiod antwortet, sobald etwas dagegen spricht, und meldet nur."""
        gemeldet = False
        core_audio = self.core_audio.haengt
        self._beaufsichtigt = True
        while not self.ende.wait(stillstand.RUNDE):
            stand = self._stillstand()
            steht = stand is not None
            if self.plattform == "darwin":
                self.core_audio.runde(self._core_audio_verdacht())
            if steht != gemeldet or self.core_audio.haengt is not core_audio:
                gemeldet, core_audio = steht, self.core_audio.haengt
                self._zustand_melden()
            befund = self._stillstand(stillstand.AUFRUF_FRIST) if steht else None
            if befund is not None:
                self._erholen(befund)

    def _offene_auftraege(self) -> list[dict]:
        """Anfragen der Aufträge, die der Nachfolger sprechen soll, in der Reihenfolge ihres
        Eingangs: was wartet, auch vor der Warteschlange auf die Player-Sperre. Nicht dabei sind
        gestoppte und abgelöste und gelieferte, deren Verbindung mit diesem Prozess endet. Der
        laufende nur, wenn noch kein Block von ihm am Gerät war, und nur einmal: Er könnte den
        Stillstand selbst auslösen. Stumme Projekte, Solo und alte Zwischensätze sortiert der
        Nachfolger aus wie sonst; Vorrang und Ablösen wirken dort über dieselben Felder."""
        with self.auftraege.mutex:
            alle = {id(a): a for a in self.auftraege.queue}
        alle.update({id(a): a for a in list(self._angenommen.values())})
        laufend = self.in_arbeit
        if laufend is not None:
            alle[id(laufend)] = laufend
        offen = []
        for a in sorted(alle.values(), key=lambda a: a.eingang):
            if (not a.anfrage or a.ziel is not None or a.ende_gemeldet or a.vorbei(self.runde)
                    or a.eingang <= self._stopp_alle
                    or (a.quelle and a.eingang <= self._gestoppt.get(a.quelle, -1.0))):
                continue
            anfrage = {**a.anfrage, "warten": False, "liefern": False}
            if a is laufend:
                if (getattr(self.player, "erster_block", None) is not None
                        or anfrage.get("wiederholt")):
                    continue
                anfrage["wiederholt"] = True
            if a.fortsetzung:
                anfrage["text"] = a.text  # nur der Rest, der noch nicht klang
            offen.append(anfrage)
            self._ende(a, "uebergeben")
        if laufend is not None:
            self._ende(laufend, "abgebrochen")  # ohne Wirkung, wenn er übergeben ist
        return offen

    def _erholen(self, befund: dict) -> None:
        """Der Dienst steht: Mitschnitt, wartende Aufträge an einen Nachfolger, dann das Ende ohne
        Aufräumen. Ein anderer Weg bleibt nicht (stillstand.py). Nach NEUSTART_HOECHSTENS
        Neustarts in NEUSTART_FENSTER startet kein Nachfolger mehr; die Übergabe nimmt dann der
        Dienst, den der nächste Auftrag startet."""
        log.error("Dienst steht seit %d s (%s), %d Auftrag/Aufträge offen; Mitschnitt, dann "
                  "Neustart", befund["seit_s"], befund["aufruf"], len(self._angenommen))
        datei = stillstand.mitschnitt(LOG_ORDNER)
        # sample dauert Sekunden: Löste sich der Aufruf inzwischen, geht es ohne Neustart weiter
        if self.ende.is_set() or self._stillstand(stillstand.AUFRUF_FRIST) is None:
            log.warning("Der Aufruf kam doch zurück, kein Neustart")
            return
        jetzt = time.time()
        frueher = [t for t in self._neustarts if 0 <= jetzt - t < stillstand.NEUSTART_FENSTER]
        offen = self._offene_auftraege()
        # Eine Pause von Hand, die der wartende markierte Text aufhebt, geht nicht mit
        hand = HAND in self.pause_gruende and not (MARKIERT in self.pause_gruende
                                                   and self.hand_seit <= self._markiert_seit)
        stillstand.uebergeben(self.pfad, {
            "auftraege": offen, "letzte_quelle": self.letzte_quelle,
            "hand_rest_s": (max(0.0, HAND_HOECHSTENS - (time.monotonic() - self.hand_seit))
                            if hand else None),
            "neustarts": [*frueher, jetzt],
            "erholt": {"zeit_ms": _ms_epoch(), "aufruf": befund["aufruf"],
                       "mitschnitt": str(datei) if datei is not None else ""}})
        self.pfad.unlink(missing_ok=True)
        self.zustand_datei().unlink(missing_ok=True)
        if len(frueher) >= stillstand.NEUSTART_HOECHSTENS:
            log.error("Schon %d Neustarts in %g min, der nächste Auftrag startet den Dienst",
                      len(frueher), stillstand.NEUSTART_FENSTER / 60)
        else:
            try:
                with open(DEFAULT_LOG, "a", encoding="utf-8") as logdatei:
                    _dienst_prozess(logdatei, self.leerlauf)
                log.warning("Nachfolger gestartet, %d Auftrag/Aufträge übergeben", len(offen))
            except OSError as e:
                log.error("Nachfolger nicht startbar: %s", e)
        self._dienstende_melden(f"Stillstand ({befund['aufruf']})")
        self.aussteigen(stillstand.AUSSTIEG_RC)

    def _uebernehmen_vom_vorgaenger(self) -> None:
        """Was ein hängender Vorgänger hinterließ, wieder annehmen."""
        inhalt = stillstand.uebernehmen(self.pfad)
        if not inhalt:
            return
        self._neustarts = [t for t in inhalt.get("neustarts") or [] if isinstance(t, float)]
        self.letzte_quelle = str(inhalt.get("letzte_quelle") or "")
        erholt = inhalt.get("erholt")
        self.erholt = erholt if isinstance(erholt, dict) else None
        auftraege = inhalt.get("auftraege") or []
        log.info("Vorgänger hing, %d Auftrag/Aufträge übernommen", len(auftraege))
        rest = inhalt.get("hand_rest_s")
        if isinstance(rest, (int, float)) and not isinstance(rest, bool):
            # Vor den Aufträgen, sonst spräche der erste schon
            self._pause_beginnen([], HAND)
            self.hand_seit = time.monotonic() - (HAND_HOECHSTENS - rest)
            self._zustand_melden()
        for anfrage in auftraege:
            antwort = self._bearbeiten(anfrage, vom_vorgaenger=True)
            if not (antwort or {}).get("ok"):
                log.error("Übernommener Auftrag abgewiesen: %s", (antwort or {}).get("fehler"))

    def _ausgabe_gescheitert(self, fehler: Exception) -> None:
        """Im Sprecher-Thread: Ein lokaler Auftrag endete, weil sich kein Stream öffnen ließ,
        auch nicht nach dem Neustart von PortAudio. Gelieferte Aufträge öffnen keinen und kommen
        nicht hierher. Die Zustandsdatei schreibt der Sprecher danach ohnehin."""
        self.ausgabe_fehler += 1
        if self.ausgabe_seit_ms is None:
            self.ausgabe_seit_ms = time.time_ns() // 1_000_000
        self.ausgabe_meldung = str(fehler)[:300]
        if self.ausgabe_fehler == AUSGABE_GESTOERT_AB:
            seit = time.strftime("%H:%M", time.localtime(self.ausgabe_seit_ms / 1000))
            log.error("Tonausgabe gestört: %d lokale Aufträge in Folge ohne Stream, seit %s; "
                      "gelieferte Aufträge laufen weiter, sprechen.sh --beenden startet den "
                      "Dienst neu", self.ausgabe_fehler, seit)

    def _ausgabe_geoeffnet(self) -> None:
        """Vom Player nach jedem geöffneten Stream: hebt eine Folge von Fehlern auf."""
        if not self.ausgabe_fehler:
            return
        war_gestoert = self._ausgabe_gestoert()
        log.info("Tonausgabe wieder da nach %d lokalen Aufträgen ohne Stream",
                 self.ausgabe_fehler)
        self.ausgabe_fehler, self.ausgabe_seit_ms, self.ausgabe_meldung = 0, None, ""
        if war_gestoert:
            self._zustand_melden()

    # Ausgabegerät: folgen und nur mit Kopfhörer (NUR_KOPFHOERER)
    def _kopfhoerer_laden(self):
        """kopfhoerer.py, oder None, wenn es fehlt; ein Ersatz aus den Tests bleibt."""
        if self.kopfhoerer_abfrage is None:
            try:
                import kopfhoerer
            # Breit wie bei mikrofon.py: Der Dienst spricht dann weiter, nur ohne zu folgen, und
            # mit NUR_KOPFHOERER bleibt er still
            except Exception as e:
                log.warning("Ausgabegerät nicht abfragbar: %s", e)
                return None
            self.kopfhoerer_abfrage = kopfhoerer
        return self.kopfhoerer_abfrage

    def _nur_kopfhoerer(self) -> bool:
        return self.plattform == "darwin" and LETZTE_PCM.with_name(NUR_KOPFHOERER).exists()

    def _ausgabe_lesen(self) -> tuple[int, str] | None:
        """Das Gerät, das PortAudio nähme, wenn es jetzt startete. Fragt Core Audio, also nur aus
        einem Thread, der hängen darf."""
        if self.plattform != "darwin" or (abfrage := self._kopfhoerer_laden()) is None:
            return None
        try:
            return _geraet_schluessel(abfrage.ausgabe(ausgabe_wunsch()))
        # Breit wie in _ausgabe_wache; die Tonausgabe soll daran nicht scheitern
        except Exception as e:
            log.warning("Ausgabegerät nicht gelesen: %s", e)
            return None

    def _ausgabe_wache(self) -> None:
        """Fragt alle AUSGABE_RUNDE, wohin der Ton jetzt ginge. Ein eigener Thread neben
        _mikrofon_wache: Deren Abfrage der Prozesse dauert unter Last Sekunden, und diese Antwort
        muss frisch sein. Hängt coreaudiod, hängt nur er, und die Antwort veraltet."""
        abfrage = self.kopfhoerer_abfrage
        fehlte = gescheitert = False
        while not self.ende.is_set():
            geraet = None
            try:
                geraet = abfrage.ausgabe(ausgabe_wunsch(),
                                         abfrage.bestaetigte(str(LETZTE_PCM.parent)))
                gescheitert = False
            # Breit, weil ctypes und Core Audio auf vielerlei Art scheitern können; ohne Antwort
            # folgt der Dienst nicht, und mit NUR_KOPFHOERER bleibt er still
            except Exception:
                if not gescheitert:
                    log.exception("Abfrage des Ausgabegeräts gescheitert")
                gescheitert = True
            jetzt = time.monotonic()
            alt = self._ausgabe_stand
            gleich = (alt is not None
                      and _geraet_schluessel(alt.geraet) == _geraet_schluessel(geraet))
            self._ausgabe_stand = Ausgabestand(geraet, alt.seit if gleich else jetzt, jetzt)
            fehlt = self._nur_kopfhoerer() and not (geraet is not None and geraet.hoerer)
            if fehlt != fehlte:
                fehlte = fehlt
                self._zustand_melden()
            self.ende.wait(AUSGABE_RUNDE)

    def _ausgabe_frisch(self) -> Ausgabestand | None:
        """Die letzte Antwort der Wache, wenn sie höchstens AUSGABE_FRISCH alt ist."""
        stand = self._ausgabe_stand
        if stand is None or time.monotonic() - stand.gelesen > AUSGABE_FRISCH:
            return None
        return stand

    def _kopfhoerer_status(self) -> dict:
        stand = self._ausgabe_frisch()
        geraet = stand.geraet if stand is not None else None
        return {"an": self._nur_kopfhoerer(),
                "da": None if stand is None else geraet is not None and geraet.hoerer,
                "geraet": geraet.name if geraet is not None else ""}

    def _ausgabe_folgen(self) -> None:
        """Im Sprecher, zwischen zwei Aufträgen: Ist das Ausgabegerät seit AUSGABE_RUHE ein
        anderes als beim Start von PortAudio, startet es neu. Fragt Core Audio nicht selbst. Nicht,
        solange coreaudiod hängen könnte: Der Neustart hinge dann ebenso."""
        stand = self._ausgabe_frisch()
        if (stand is None or stand.geraet is None or self.player is None
                or not AUSGABE_NEUSTART or self.portaudio_haengt or self.core_audio.offen()
                or stand.gelesen - stand.seit < AUSGABE_RUHE
                or _geraet_schluessel(stand.geraet) == self._ausgabe_offen):
            return
        with self._player_sperre:
            if getattr(self.player, "stream", None) is None:
                log.info("Ausgabegerät gewechselt auf %s, PortAudio startet neu",
                         stand.geraet.name)
                self._portaudio_starten()

    def _kopfhoerer_still(self, auftrag: Auftrag) -> bool:
        """Vor dem Rechnen: dem Ausgabegerät folgen; gilt NUR_KOPFHOERER und ist keiner da, endet
        der Auftrag still. True, wenn er beendet ist. Wartet dann bis AUSGABE_WARTEN auf eine
        frische Antwort, denn während ein Gerät kommt oder geht, antwortet Core Audio zäh."""
        self._ausgabe_folgen()
        if auftrag.markiert or not self._nur_kopfhoerer():
            return False
        frist = time.monotonic() + AUSGABE_WARTEN
        while not self._ist_gestoppt(auftrag) and not self.ende.is_set():
            stand = self._ausgabe_frisch()
            if stand is not None and stand.gelesen - stand.seit >= AUSGABE_RUHE:
                self._ausgabe_folgen()
                break
            if time.monotonic() >= frist:
                break
            time.sleep(0.05)
        else:
            return False  # _uebernehmen beendet ihn
        try:
            self._ausgabe_pruefen()
        except KeinKopfhoerer as e:
            self._ohne_kopfhoerer_beenden(auftrag, str(e))
            auftrag.fertig.set()
            return True
        return False

    def _ausgabe_pruefen(self) -> None:
        """Vom Player vor jedem Öffnen eines Streams, unter _player_sperre, deshalb nur mit der
        letzten Antwort der Wache. PortAudio öffnet das Gerät von seinem Start: Nur wenn das noch
        dasselbe ist, landet der Ton auf dem geprüften. Markierter Text klingt auch ohne."""
        auftrag = self.in_arbeit
        if (auftrag is not None and auftrag.markiert) or not self._nur_kopfhoerer():
            return
        stand = self._ausgabe_frisch()
        if stand is None:
            raise KeinKopfhoerer("Core Audio nennt das Ausgabegerät gerade nicht")
        if stand.geraet is None or not stand.geraet.hoerer:
            raise KeinKopfhoerer("Ausgabe auf "
                                 f"{stand.geraet.name if stand.geraet else 'unbekanntem Gerät'}")
        if _geraet_schluessel(stand.geraet) != self._ausgabe_offen:
            raise KeinKopfhoerer("Das Ausgabegerät hat eben gewechselt")

    def _ohne_kopfhoerer_beenden(self, auftrag: Auftrag, grund: str) -> None:
        log.info("Nur mit Kopfhörer, Auftrag bleibt still: %s", grund)
        self._ende(auftrag, "still")
        _still_vermerken(auftrag, STILL_KOPFHOERER)
        # An Ort und Stelle: Eine Fortsetzung teilt das Ergebnis mit dem Original
        auftrag.ergebnis.clear()
        auftrag.ergebnis.update({"abgebrochen": True, "still": STILL_KOPFHOERER})

    def _portaudio_neu(self, fehler: Exception) -> bool:
        """Vom Player, wenn ein Stream nicht aufging (unter _player_sperre, also ohne offenen
        Stream): PortAudio beenden und neu starten, damit es die Geräteliste neu liest, und das
        Ausgabegerät neu setzen. True, wenn ein zweiter Versuch lohnt."""
        if not AUSGABE_NEUSTART or self.portaudio_haengt:
            return False
        log.warning("Stream nicht geöffnet (%s), PortAudio startet neu", fehler)
        return self._portaudio_starten()

    def _portaudio_starten(self) -> bool:
        """PortAudio neu starten, unter _player_sperre und ohne offenen Stream; True, wenn es
        gelang. Nachgestellt am
        17.12.2026 mit einem Aggregatgerät, das gelöscht und neu angelegt wurde: dieselben
        Meldungen wie am 10.12. ("!obj", -10851, -9986), nach dem Neustart ging der Stream
        auf. Rund 0,2 s; in einem eigenen Thread mit PORTAUDIO_FRIST, weil Core Audio hängen
        kann (03.12.2026)."""
        sd = sys.modules.get("sounddevice")
        if sd is None:
            return False
        start = time.monotonic()
        ergebnis: list = []

        def neu() -> None:
            try:
                # Zuerst, wie beim Import
                self._ausgabe_offen = self._ausgabe_lesen()
                sd._terminate()
                sd._initialize()
                ausgabe_waehlen()
                ergebnis.append(None)
            # Breit: Jeder Fehler soll beim Sprecher ankommen, der Thread endet sonst still
            except Exception as e:
                ergebnis.append(e)

        thread = threading.Thread(target=neu, daemon=True)
        thread.start()
        thread.join(PORTAUDIO_FRIST)
        if thread.is_alive():
            self._portaudio_seit = start
            self.portaudio_haengt = True
            if self.player is not None:
                self.player.gesperrt = True
            log.error("PortAudio antwortet nach %g s nicht; der Dienst öffnet keinen Stream "
                      "mehr", PORTAUDIO_FRIST)
            if self._beaufsichtigt:
                # Die Aufsicht startet den Dienst neu (_erholen). Bis dahin bleibt der Auftrag in
                # Arbeit, damit der Nachfolger ihn spricht; kommt sie nicht, endet er als Fehler
                self.ende.wait(stillstand.AUFSICHT_WARTEN)
            return False
        if ergebnis[0] is not None:
            log.error("PortAudio nicht neu gestartet: %s", ergebnis[0])
            return False
        self.portaudio_neustarts += 1
        try:
            name = sd.query_devices(sd.default.device[1])["name"]
        # Nur für das Protokoll; ein unbekanntes Gerät meldet der zweite Versuch
        except Exception:
            name = "?"
        log.info("PortAudio neu gestartet in %d ms, Ausgabe %s",
                 round((time.monotonic() - start) * 1000), name)
        return True

    def _rechenweg_tot(self) -> bool:
        """Windows: Lebt der Decoder-Prozess nicht mehr, scheitert jeder weitere Satz. Dann meldet
        der Dienst fehler und endet; der nächste Auftrag startet einen neuen. Sonst False."""
        if not WINDOWS or self.modell is None:
            return False
        try:
            self.modell.engine.decoder.check_alive()
            return False
        except RuntimeError as e:  # DecoderError aus dem übernommenen Paket
            self.zustand, self.fehler = "fehler", f"Rechenweg ausgefallen: {e}"
            log.error("%s", self.fehler)
            self._zustand_melden()
            self._stoppen()
            self._dienst_beenden(self.fehler)
            return True

    # Vorrat fester Ansagen (vorrat.py)
    def _plan_mit_vorrat(self, auftrag: Auftrag) -> list | None:
        """Plan mit dem festen Teil als eigenen Stücken, mit Ton aus dem Vorrat, wo vorhanden.
        None, wenn der Auftrag ein Text bleibt wie ohne Vorrat: Vorrat aus, fester Teil nicht im
        Text, oder danach folgt nur ein Stück unter KURZ_ALLEIN Zeichen. Geteilt wird an der
        letzten Fundstelle, denn der feste Teil steht hinter einer Marke. Um den festen Teil
        liegt die Pause zwischen Sätzen, nicht die eines Absatzes, wie ohne Teilung."""
        if not self.vorrat.an():
            return None
        fest = auftrag.fest_text
        stelle = auftrag.text.rfind(fest)
        if stelle < 0:
            log.info("Vorrat: fester Teil nicht im Text")
            return None
        davor = auftrag.text[:stelle].strip()
        # Laute nur davor, im Text der Marke; danach folgt der Wortlaut einer Frage
        danach = stuecke(laute.entfernen(auftrag.text[stelle + len(fest):]).strip())
        if danach and len(danach[0][0]) < KURZ_ALLEIN:
            return None
        vorn = self._mit_lauten(auftrag, davor, True) if davor else []
        teile = stuecke(fest)
        if danach:
            teile[-1] = (teile[-1][0], False)
        vorlauf = not vorn
        return [*vorn, *(self._festes_stueck(auftrag, satz, absatzende, vorlauf and not i)
                         for i, (satz, absatzende) in enumerate(teile)), *danach]

    def _mit_lauten(self, auftrag: Auftrag, text: str, weiter: bool = False) -> list[tuple]:
        """Plan für text mit Lauten (_laute_plan) und Tonfall: Ein Satz hinter [ernst] wird ein
        eigenes Stück und steht in auftrag.ernst, wenn die Stimme die Aufnahme dafür hat.
        weiter: Auf text folgt noch etwas, die letzte Pause ist dann die zwischen Sätzen."""
        if auftrag.ernst is None:
            return self._laute_plan(auftrag, text, weiter)
        teile = laute.tonfall_teilen(text)
        plan: list[tuple] = []
        for i, (teil, ernst) in enumerate(teile):
            folgt = (weiter if i + 1 == len(teile)
                     else not (laute.endet_mit_absatz(teil)
                               or laute.beginnt_mit_absatz(teile[i + 1][0])))
            stueck = self._laute_plan(auftrag, teil, folgt)
            texte = [e[0] for e in stueck if not laute.ist_laut(e)]
            if ernst:
                auftrag.ernst.update(texte)
            # Ohne den Nachbarsatz, mit dem stuecke es sonst verbände, braucht ein kurzes Stück
            # den Füllsatz wie neben einem Laut
            if len(teile) > 1 and any(len(t) < KURZ_ALLEIN for t in texte):
                auftrag.mit_lauten = True
            plan += stueck
        return plan

    def _laute_plan(self, auftrag: Auftrag, text: str, weiter: bool) -> list[tuple]:
        """Plan für text wie stuecke, jeder Laut darin als eigenes Stück mit fertigem Ton samt
        Pause (laute.py). Ein Laut mitten im Satz teilt ihn, ohne dass eine Absatzpause entsteht."""
        teile = laute.zerlegen(text, lambda name: self.laute.ton(auftrag.stimme, name))
        plan: list[tuple] = []
        for i, teil in enumerate(teile):
            danach = teile[i + 1] if i + 1 < len(teile) else None
            if isinstance(teil, str):
                saetze = stuecke(teil)
                if saetze and (weiter if danach is None else not laute.endet_mit_absatz(teil)):
                    saetze[-1] = (saetze[-1][0], False)
                plan += saetze
                continue
            name, ton = teil
            auftrag.mit_lauten = True
            zahl = auftrag.messung.setdefault("laute", {})
            zahl[name] = zahl.get(name, 0) + 1
            ton = anheben(ton, auftrag.lauter + self._angleichen(ton, auftrag.stimme,
                                                                 LAUT_HOECHSTENS))
            absatzende = (not weiter if danach is None
                          else isinstance(danach, str) and laute.beginnt_mit_absatz(danach))
            pause = np.zeros(int(qwen.SAMPLE_RATE * (PAUSE_ABSATZ if absatzende else LAUT_PAUSE)),
                             np.float32)
            # Ein eigenes Array je Laut: _anhalten erkennt Stücke im Puffer an ihrer Identität
            plan.append((f"[{name}]", absatzende,
                         np.ascontiguousarray(np.concatenate([ton, pause]), np.float32)))
        return plan

    def _vorrat_fuer(self, auftrag: Auftrag):
        """Für plan_mit_ansage: das verbundene Stück „Ansage Satz“ steht immer vorn."""
        if not auftrag.fest:
            return None
        return lambda satz, absatzende: self._festes_stueck(auftrag, satz, absatzende, True)

    def _festes_stueck(self, auftrag: Auftrag, satz: str, absatzende: bool,
                       vorn: bool) -> tuple:
        """Plan-Eintrag eines festen Stücks: mit Ton aus dem Vorrat samt Pause, sonst ohne Ton;
        merkt den Schlüssel in auftrag.fest. Vorn bekommt ein Ton aus dem Vorrat bei
        eingeschaltetem Dämpfen DAEMPFEN_VORLAUF Stille davor."""
        try:
            kennung = vorrat.schluessel(satz, auftrag.stimme, auftrag.tempo, auftrag.lauter,
                                        auftrag.mit_atem, tempo_weg(auftrag.tempo),
                                        self.atem_kennung)
        except OSError as e:
            log.warning("Vorrat: Stimme %s nicht lesbar: %s", auftrag.stimme, e)
            return (satz, absatzende)
        auftrag.fest[satz] = kennung
        ton = self.vorrat.ton(kennung)
        if ton is None:
            return (satz, absatzende)
        teile = [ton, np.zeros(int(qwen.SAMPLE_RATE * (PAUSE_ABSATZ if absatzende
                                                       else PAUSE_SATZ)), np.float32)]
        if vorn and LETZTE_PCM.with_name(DAEMPFEN).exists():
            teile.insert(0, np.zeros(int(qwen.SAMPLE_RATE * DAEMPFEN_VORLAUF), np.float32))
        # Ein eigenes Array je Auftrag: _anhalten erkennt Stücke im Puffer an ihrer Identität
        return (satz, absatzende, np.ascontiguousarray(np.concatenate(teile), np.float32))

    def _vorrat_ablegen(self, auftrag: Auftrag, satz: str, audio: np.ndarray, weg: list,
                        abgesenkt: bool) -> None:
        """Ein gerechnetes festes Stück (nachbearbeitet, ohne Pause) prüfen und ablegen. Nur,
        wenn das Tempo den Weg nahm, den der Schlüssel annimmt, und der Atem wie verlangt
        abgesenkt wurde: Sonst landete ein anderer Klang unter diesem Schlüssel."""
        kennung = auftrag.fest.get(satz)
        if kennung is None or auftrag.vorbei(self.runde):
            return
        if weg != [tempo_weg(auftrag.tempo)] or not (auftrag.mit_atem or abgesenkt):
            log.info("Vorrat: %s nicht abgelegt, anders gerechnet", qwen.zitat(satz, 40))
            return
        grund = vorrat.pruefen(audio, satz, auftrag.tempo)
        if grund:
            log.info("Vorrat: %s nicht abgelegt: %s", qwen.zitat(satz, 40), grund)
            return
        if self.vorrat.ablegen(kennung, audio):
            log.info("Vorrat: %s abgelegt", qwen.zitat(satz, 40))

    def _atem_laden(self):
        """attenuate aus atem.py samt geladenen Gewichten, oder None, wenn die Erkennung fehlt.
        Geladen wird hier und nicht beim ersten Satz: Nach einem Update holt so der Start den
        Download, und der Status sagt erst „an“, wenn die Gewichte da sind."""
        try:
            import atem
        # Breit, weil der Import von numpy und scipy auf vielerlei Art scheitern kann; jeder
        # dieser Fehler soll nur die Absenkung kosten, nicht den Dienst. Der Status und
        # pruefen im Hook-Skript nennen ihn
        except Exception as e:
            log.warning("Atem-Absenkung nicht verfügbar, spreche mit Atem: %s", e)
            self.atem = "fehlt"
            return None
        try:
            atem.load()
        # Ebenso breit: kein Netz, nichts im Cache, eine fremde Datei; der Dienst spricht weiter
        except Exception as e:
            log.warning("Gewichte der Atemerkennung nicht ladbar, spreche mit Atem: %s", e)
            self.atem = "fehler"
            return None
        self.atem = "an"
        return atem.attenuate

    def _sprechen(self, model, auftrag: Auftrag, ref_audio, ref_text: str, attenuate,
                  haltungen: dict | None = None) -> None:
        # Gesperrt wird vor dem ersten Stück: Wartet der Auftrag, kostet das Rechnen danach
        # nur die Zeit bis zum ersten Ton, und der Stummschalter greift noch vor ihm
        gesperrt = self._sperre_nehmen(auftrag) if auftrag.ziel is None else False
        self._markiert_sperre_freigeben()
        if auftrag.ziel is None:
            auftrag.zeiten["sperre"] = time.monotonic()
        try:
            self._ausgeben(model, auftrag, ref_audio, ref_text, attenuate, haltungen)
        finally:
            if gesperrt:
                self.geraetesperre.freigeben("auftrag")

    def _sperre_nehmen(self, auftrag: Auftrag) -> bool:
        """SPERRE neben LETZTE_PCM für einen Auftrag, den der Dienst selbst abspielt. Wartet in
        Runden, bis sie frei oder der Auftrag vorbei ist; dann False. Ohne nutzbare Sperrdatei
        ebenfalls False, und der Dienst spielt ohne Sperre, wie der Player in SPERRE_PY."""
        beginn = time.monotonic()
        try:
            while True:
                gehalten, inhalt = self.geraetesperre.nehmen("auftrag")
                if gehalten:
                    break
                if gehalten is None:
                    log.warning("Sperre des Players nicht nutzbar, spiele ohne: %s", inhalt)
                    return False
                if self.ende.is_set() or self._zwischen_verfallen(auftrag):
                    auftrag.abbruch.set()
                if auftrag.vorbei(self.runde):
                    return False
                auftrag.wartet = True
                _haengenden_beenden(inhalt)
                time.sleep(SPERRE_RUNDE)
        finally:
            self._fortschritt = time.monotonic()
            auftrag.wartet = False
        if (gewartet := time.monotonic() - beginn) >= SPERRE_RUNDE:
            log.info("%.1f s auf die Sperre des Players gewartet", gewartet)
        return True

    def _vorrang_wartet(self, auftrag: Auftrag) -> bool:
        """Ob ein Auftrag mit Vorrang einer anderen Quelle wartet, der noch gilt (nicht
        gestoppt, nicht verworfen); Anlass, auftrag anzuhalten. Nie, solange Antworten ausreden
        (_ausreden). Ein Vorrang, der bei der Übernahme still bliebe (stummes Projekt, nicht im
        Solo), hält nichts an."""
        if _ausreden():
            return False
        with self.auftraege.mutex:
            for wartend in self.auftraege.queue:
                if (wartend.vorrang and wartend.quelle != auftrag.quelle
                        and not wartend.vorbei(self.runde)
                        and not (wartend.quelle and wartend.eingang
                                 <= self._gestoppt.get(wartend.quelle, -1.0))
                        and not self._wird_still(wartend)):
                    return True
        return False

    def _anhalten(self, auftrag: Auftrag, rest: list, eingereiht: list,
                  grund: str = "vorrang") -> bool:
        """Den Rest von auftrag als Fortsetzung einreihen: die Sätze, die noch nicht gerechnet
        sind (rest), und die, die im Puffer des Players liegen, aber noch nicht begonnen haben.
        eingereiht: je Satz [Ton, Satz, Absatzende, zurück, für die Pause vorgemerkt]. True, wenn
        eine Fortsetzung eingereiht oder ergänzt ist.
        grund "vorrang": hinter einen wartenden Vorrang, nur mit AUSREDEN_AUS. Ein begonnener
        Satz ist im Puffer ein neues Stück (der Player schneidet ab, was er abgespielt hat) und
        bleibt; zurück geht, was unverändert dort liegt (Identität).
        grund MIKROFON: für jede Pause, auch die von Hand. Wer sie begann, hat den Puffer schon
        geleert und vorgemerkt, was zurückgeht, samt dem Satz, der gerade klang; er kommt danach
        von vorn. Gilt auch für Aufträge mit Vorrang, die Fortsetzung behält ihn. Ist auftrag
        schon für einen Vorrang angehalten, kommt das Vorgemerkte vorn in dessen Fortsetzung."""
        if grund == MIKROFON:
            with self._player_sperre:
                if auftrag.vorbei(self.runde):
                    return False
                zurueck = [e for e in eingereiht if len(e) > 4 and e[4] and not e[3]]
                plan = [(e[1], e[2], _ton(e)) for e in zurueck] + list(rest)
                if not plan:
                    return False
                for e in zurueck:
                    e[3] = True
                if auftrag.angehalten and auftrag.rest is not None:
                    with self.auftraege.mutex:
                        vorhanden = auftrag.rest
                        vorhanden.plan[0:0] = plan
                        vorhanden.text = " ".join(e[0] for e in vorhanden.plan)
                    self._pausiert = vorhanden
                    log.info("Pause, %d Stück(e) vor die wartende Fortsetzung", len(plan))
                    return True
        else:
            player = self.player
            zuruecknehmen = all(hasattr(player, n) for n in ("audio_buffer", "buffer_lock"))
            with self._player_sperre:
                # Noch einmal unter der Sperre: Ein Stopp markiert unter ihr
                if auftrag.vorbei(self.runde) or not self._vorrang_wartet(auftrag):
                    return False
                if zuruecknehmen and eingereiht:
                    with player.buffer_lock:
                        # Zurück geht ein Stück nur, wenn alle seine Teile unverändert im Puffer
                        # liegen; von einem gestreamten Stück, das schon klingt, bleibt alles
                        im_puffer = {id(s) for s in player.audio_buffer}
                        weg = set()
                        for e in eingereiht:
                            teile = _teile(e)
                            if all(id(t) in im_puffer for t in teile):
                                e[3] = True
                                weg.update(id(t) for t in teile)
                        behalten = [s for s in player.audio_buffer if id(s) not in weg]
                        player.audio_buffer.clear()
                        player.audio_buffer.extend(behalten)
            # Zurückgenommene Sätze behalten ihren Ton: Auf einem langsamen Gerät (M1: 8 s für
            # einen Satz) kostete Neurechnen sonst so viel wie die Ansage selbst
            plan = [(e[1], e[2], _ton(e)) for e in eingereiht if e[3]] + list(rest)
            if not plan:
                return False
        fortsetzung = Auftrag(
            text=" ".join(e[0] for e in plan), stimme=auftrag.stimme, tempo=auftrag.tempo,
            mit_atem=auftrag.mit_atem, runde=auftrag.runde, lauter=auftrag.lauter,
            quelle=auftrag.quelle, ansage=auftrag.ansage, eingang=auftrag.eingang,
            fertig=auftrag.fertig, abbruch=auftrag.abbruch, ergebnis=auftrag.ergebnis,
            fortsetzung=True, plan=plan, nummer=auftrag.nummer, vorrang=auftrag.vorrang,
            projekt=auftrag.projekt, herkunft=auftrag.herkunft, fest=auftrag.fest, nr=auftrag.nr,
            kette=auftrag.kette, kette_aufruf_ms=auftrag.kette_aufruf_ms,
            eingang_ms=auftrag.eingang_ms, abloesen_ms=auftrag.abloesen_ms,
            zwischen_ms=auftrag.zwischen_ms, subagent=auftrag.subagent,
            angleichen=auftrag.angleichen, erledigt=auftrag.erledigt,
            mit_lauten=auftrag.mit_lauten, ernst=auftrag.ernst, anfrage=auftrag.anfrage,
            markiert=auftrag.markiert, stumm_stand=auftrag.stumm_stand,
            nach_vorrang=auftrag.markiert and grund != MIKROFON)
        # Erst einreihen, dann als angehalten markieren: Sonst setzte niemand fertig, wenn
        # dazwischen etwas schiefginge
        self.auftraege.put(fortsetzung)
        auftrag.rest = fortsetzung
        auftrag.angehalten = True
        if grund == MIKROFON:
            self._pausiert = fortsetzung
            log.info("Pause, angehalten, %d Stück(e) folgen danach", len(plan))
        else:
            log.info("Für eine Ansage angehalten, %d Stück(e) folgen danach", len(plan))
        return True

    def _ablaufen(self, auftrag: Auftrag, eingereiht: list, anhalten: bool) -> None:
        """Wie wait_for_drain, aber in Runden: Kommt ein Auftrag mit Vorrang, während der Rest
        abläuft (der Dienst rechnet schneller, als er spricht), hält auftrag auch hier an. Die
        Pause bei belegtem Mikrofon leert den Puffer und beendet beides; den Rest holt danach
        _ausgeben (_anhalten mit MIKROFON)."""
        ereignis = getattr(self.player, "drain_event", None)
        if ereignis is None or not anhalten:
            self.player.wait_for_drain()
            return
        while getattr(self.player, "stream", None) is not None and not ereignis.wait(ABLAUF_RUNDE):
            if auftrag.vorbei(self.runde) or self.pause:
                return
            if auftrag.markiert and _schweigt(auftrag):
                # Ein anderes Gerät legt nur die Datei an, einen Stopp schickt es nicht, und von
                # einem langen Text liegen Minuten im Puffer
                log.info("Stumm geschaltet, markierter Text beendet")
                self._auftrag_beenden(auftrag)
                return
            if not auftrag.angehalten and self._vorrang_wartet(auftrag):
                self._anhalten(auftrag, [], eingereiht)

    def _lautstaerke_setzen(self) -> None:
        self.player.faktor = lautstaerke_faktor(lautstaerke_lesen())

    def _lautstaerke_wache(self) -> None:
        """Liest die Lautstärke in Runden neu, solange der Player spielt, sonst nicht. So wirkt
        der Regler auch auf eine Antwort, die schon ganz im Puffer liegt (der Dienst rechnet
        schneller, als er spricht); vor jedem Auftrag liest _ausgeben sie ohnehin."""
        while not self.ende.wait(LAUTSTAERKE_RUNDE):
            if getattr(self.player, "playing", False):
                self._lautstaerke_setzen()

    # Pause bei belegtem Mikrofon
    def _mikrofon_an(self) -> bool:
        return LETZTE_PCM.with_name(MIKROFON).exists()

    def _mikrofon_status(self) -> dict:
        belegt = MIKROFON in self.pause_gruende
        return {"an": self._mikrofon_an(), "abfrage": self.mikrofon_stand,
                "belegt": list(self.mikrofon_belegt) if belegt else [],
                "seit_s": round(time.monotonic() - self.pause_seit) if belegt else None}

    # Pause von Hand
    def _hand_zeiten(self) -> dict | None:
        """Beginn und spätestes Ende der Pause von Hand in Epoch-ms; None ohne."""
        if HAND not in self.pause_gruende:
            return None
        seit = _ms_epoch() - round((time.monotonic() - self.hand_seit) * 1000)
        return {"seit_ms": seit, "bis_ms": seit + round(HAND_HOECHSTENS * 1000)}

    def _hand_status(self) -> dict | None:
        zeiten = self._hand_zeiten()
        if zeiten is None:
            return None
        with self.auftraege.mutex:
            offen = [a for a in self.auftraege.queue if not a.vorbei(self.runde)]
        fragen = sum(a.vorrang for a in offen)
        return {**zeiten, "warten": len(offen) - fragen, "rueckfragen": fragen}

    def _hand_schalten(self, aktion) -> dict:
        """Befehl pause: "an", "aus" oder "um" (umschalten)."""
        if aktion not in ("an", "aus", "um"):
            return {"ok": False, "fehler": "aktion muss an, aus oder um sein"}
        if WINDOWS:
            return {"ok": False, "fehler": "Unter Windows spielt der Dienst nicht selbst ab, "
                                           "dort gibt es keine Pause"}
        with self._hand_wechsel:
            an = HAND in self.pause_gruende
            soll = not an if aktion == "um" else aktion == "an"
            if soll == an:
                return {"ok": True, "pause": an, "grund": "schon"}
            if not soll:
                self._pause_beenden("weiter", HAND)
                return {"ok": True, "pause": False, "grund": ""}
            if not any(not a.vorbei(self.runde) for a in list(self._angenommen.values())):
                return {"ok": True, "pause": False, "grund": "leer"}
            # Die Sperre vor der Pause: Spielt hier ein anderer Rechner, hielte sie ihn nicht an,
            # und die Pause bei belegtem Mikrofon beendete ihn. Ohne nutzbare Sperrdatei (None)
            # gilt die Pause nur für den Dienst selbst
            if self.geraetesperre.nehmen("pause")[0] is False:
                return {"ok": True, "pause": False, "grund": "fremd"}
            self._pause_beginnen([], HAND)
            return {"ok": True, "pause": True, "grund": ""}

    def _hand_ablaufen(self) -> None:
        """Im Sprecher: Die Pause von Hand gilt schon HAND_HOECHSTENS. Sonst spräche plötzlich
        alles, was sich angesammelt hat. Es verfallen die wartenden Antworten; je Sitzung bleibt
        die jüngste Rückfrage oder Freigabe, die eines Subagenten getrennt von der des
        Hauptfadens, denn dort wartet jemand. Lieferungen haben ihre eigene Frist."""
        weg, verfallen = [], []
        with self.auftraege.mutex:
            juengste: dict[tuple, Auftrag] = {}
            offen = [a for a in self.auftraege.queue if a.ziel is None]
            for a in offen:
                if a.vorrang and not self._ist_gestoppt(a):
                    schluessel = (a.quelle or id(a), a.subagent)
                    if a.nummer > getattr(juengste.get(schluessel), "nummer", 0):
                        juengste[schluessel] = a
            bleiben = {id(a) for a in juengste.values()}
            for a in offen:
                if id(a) in bleiben:
                    continue
                if not self._ist_gestoppt(a):
                    a.abbruch.set()
                    verfallen.append(a)
                weg.append(a)
                self.auftraege.queue.remove(a)
        # Vor dem Ende der Pause: Danach griffe der Sprecher oder ein anderer Rechner zu
        self._verfallen_lassen(weg, verfallen, "Pause von Hand")
        self._pause_beenden(f"{HAND_HOECHSTENS / 60:g} Minuten vorbei", HAND)

    def _ist_gestoppt(self, auftrag: Auftrag) -> bool:
        return auftrag.vorbei(self.runde) or bool(
            auftrag.quelle and auftrag.eingang <= self._gestoppt.get(auftrag.quelle, -1.0))

    def _mikrofon_laden(self):
        """mikrofon.py, oder None, wenn es fehlt; ein Ersatz aus den Tests bleibt."""
        if self.mikrofon_abfrage is not None:
            return self.mikrofon_abfrage
        try:
            import mikrofon
        # Breit wie bei atem.py: Jeder Fehler beim Import soll nur die Pause kosten, nicht den
        # Dienst; Status und pruefen im Hook-Skript nennen ihn
        except Exception as e:
            log.warning("Pause bei belegtem Mikrofon nicht verfügbar: %s", e)
            self.mikrofon_stand = "fehlt"
            return None
        self.mikrofon_abfrage = mikrofon
        return mikrofon

    def _mikrofon_ignorieren(self) -> set[str]:
        """Ausnahmen aus der Einstellungsdatei, bei jeder Abfrage neu gelesen; die Vorgabe von
        mikrofon.py (IGNORIEREN_VORGABE) gilt dort immer."""
        return set((_aus_konfig(MIKROFON_IGNORIEREN) or "").split())

    def _wache_aktiv(self, jetzt: float) -> bool:
        """Die Wache fragt nur, solange der Dienst etwas zu tun hat oder vor weniger als
        MIKROFON_WACH hatte: Die Prozessabfrage belastet coreaudiod."""
        return (self.spricht or not self.auftraege.empty()
                or jetzt - self.aktiv < MIKROFON_WACH)

    def _mikrofon_wache(self) -> None:
        """Fragt alle MIKROFON_RUNDE, ob ein Gerät mit Eingang läuft, und dann höchstens alle
        MIKROFON_PROZESSE, welche Prozesse aufnehmen (mikrofon.py). Zwei Treffer im Abstand von
        MIKROFON_ENTPRELLEN beginnen die Pause, MIKROFON_NACHLAUF ohne Treffer beenden sie. Nur
        diese Wache ruft Core Audio auf: Hängt coreaudiod (gesehen am 03.12.2026 nach dem
        Trennen von AirPods), hängt nur sie, und der Sprecher erkennt das an
        mikrofon_bestaetigt."""
        abfrage = self._mikrofon_laden()
        if abfrage is None:
            return
        geraet_lief = False
        letzte_prozesse = 0.0
        letzter_treffer = 0.0
        frei = True  # Ergebnis der letzten Prozessabfrage, solange das Gerät läuft
        prozesse_bekannt = True  # ob die letzte Prozessabfrage ein Ergebnis hatte
        while not self.ende.is_set():
            bitte = self._abfrage_bitte.wait(MIKROFON_RUNDE)
            self._abfrage_bitte.clear()
            self.mikrofon_bestaetigt = time.monotonic()
            try:
                if not self._mikrofon_an() or not self._wache_aktiv(time.monotonic()):
                    self._mikrofon_treffer = 0.0
                    geraet_lief = False
                    frei = True
                    if MIKROFON in self.pause_gruende:
                        self._pause_beenden("Schalter aus" if not self._mikrofon_an()
                                            else "nichts mehr zu tun")
                    continue
                geraet = abfrage.geraet_laeuft()
                jetzt = self.mikrofon_bestaetigt = time.monotonic()
                if not geraet:
                    frei = True
                    prozesse_bekannt = True
                elif (bitte or not geraet_lief or jetzt - letzte_prozesse >= MIKROFON_PROZESSE
                      or (self._mikrofon_treffer
                          and jetzt - self._mikrofon_treffer >= MIKROFON_ENTPRELLEN)):
                    gefunden = abfrage.prozesse(self._mikrofon_ignorieren(), os.getpid())
                    jetzt = letzte_prozesse = self.mikrofon_bestaetigt = time.monotonic()
                    prozesse_bekannt = gefunden is not None
                    frei = not gefunden
                    if gefunden:
                        letzter_treffer = jetzt
                        self._mikrofon_getroffen([abfrage.anzeigename(p) for p in gefunden],
                                                 jetzt)
                geraet_lief = bool(geraet)
                self.mikrofon_stand = ("ok" if geraet is not None and prozesse_bekannt
                                       else "unbekannt")
                if frei:
                    if MIKROFON in self.pause_gruende:
                        if jetzt - letzter_treffer >= MIKROFON_NACHLAUF:
                            self._pause_beenden("Mikrofon frei")
                    elif self._mikrofon_treffer:
                        log.info("Mikrofon nur kurz belegt, keine Pause")
                        self._mikrofon_treffer = 0.0
                if (MIKROFON in self.pause_gruende
                        and "pause" not in self.geraetesperre.halter):
                    with self._pause_wechsel:
                        if MIKROFON in self.pause_gruende:
                            self._pause_sperre_nehmen()
            # Breit, weil ctypes und Core Audio auf vielerlei Art scheitern können; jeder Fehler
            # soll die Pause beenden und die Stimme freigeben, nicht die Wache oder den Dienst
            except Exception:
                log.exception("Abfrage des Mikrofons gescheitert")
                self.mikrofon_stand = "unbekannt"
                self._mikrofon_treffer = 0.0
                geraet_lief = False
                frei = True
                if MIKROFON in self.pause_gruende:
                    self._pause_beenden("Fehler in der Abfrage")
                self.ende.wait(1.0)
            finally:
                if bitte:
                    self._abfrage_fertig.set()

    def _mikrofon_getroffen(self, namen: list[str], jetzt: float) -> None:
        """Ein Treffer der Prozessabfrage: der erste merkt sich die Zeit, der zweite nach
        MIKROFON_ENTPRELLEN beginnt die Pause; in der Pause nur die Namen erneuern."""
        if MIKROFON in self.pause_gruende:
            if namen != self.mikrofon_belegt:
                self.mikrofon_belegt = namen
                self._zustand_melden()
        elif not self._mikrofon_treffer:
            self._mikrofon_treffer = jetzt
        elif jetzt - self._mikrofon_treffer >= MIKROFON_ENTPRELLEN:
            self._pause_beginnen(namen)

    def _pause_beginnen(self, namen: list[str], grund: str = MIKROFON,
                        neu: Auftrag | None = None, alt: Auftrag | None = None) -> None:
        """Ton weg, was im Puffer liegt, zurück an den Sprecher (_puffer_zuruecknehmen), dann
        SPERRE für die Pause halten, damit auch kein anderer Rechner hier spielt. Gilt schon eine
        Pause aus einem anderen Grund, kommt dieser nur dazu. namen: die Programme am Mikrofon.
        MARKIERT macht Platz für den markierten Text neu und endet, sobald der Sprecher frei ist
        (_markiert_platz_beenden). neu kommt im selben Block in die Warteschlange, in dem die Pause
        beginnt: Dazwischen könnte der Sprecher sie beenden und die nächste Antwort holen. alt ist
        der markierte Text davor, er endet."""
        with self._pause_wechsel:
            if grund in self.pause_gruende and grund != MARKIERT:
                return
            jetzt = time.monotonic()
            if grund == HAND:
                self.hand_seit = jetzt
            elif grund == MARKIERT:
                self._markiert_seit = jetzt
            else:
                self.pause_seit = jetzt
                self.mikrofon_belegt = namen
                self._mikrofon_treffer = 0.0
            with self._player_sperre:
                if alt is not None:
                    alt.abbruch.set()
                self.pause_gruende.add(grund)
                if not self.pause:
                    klang = getattr(self.player, "erster_block", None) is not None
                    self.pause = True
                    self._puffer_zuruecknehmen()
                    if grund == MARKIERT and klang:
                        self._klingende_beenden()
                if neu is not None:
                    self.auftraege.put(neu)
            if grund == HAND:
                log.info("Pause von Hand")
                self.geraetesperre.nehmen("pause")
            elif grund == MARKIERT:
                log.info("Platz für markierten Text")
                if self._pause_sperre_nehmen():
                    # Hält sie über das Ende der Pause hinaus, bis der Text sie selbst nimmt:
                    # Sonst drängte sich ein wartender Player dazwischen
                    self.geraetesperre.nehmen(MARKIERT)
            else:
                log.info("Mikrofon belegt von %s, Pause", ", ".join(namen))
                self._pause_sperre_nehmen()
        self._zustand_melden()

    def _klingende_beenden(self) -> None:
        """Unter _player_sperre, für markierten Text: Eine Antwort, die schon klang, endet. Sie nur
        nicht wieder einzureihen, reichte nicht: _ausgeben wartete auf die vorgemerkten Sätze. Eine
        Rückfrage oder Freigabe bleibt, denn dort wartet jemand; ihr Rest folgt danach."""
        auftrag = self.aktuell
        if (auftrag is not None and auftrag.ziel is None and not auftrag.vorrang
                and "eingereiht" in auftrag.zeiten):
            auftrag.abbruch.set()

    def _puffer_zuruecknehmen(self) -> None:
        """Unter _player_sperre: ausblenden, die Sätze des laufenden Auftrags vormerken, die
        noch im Puffer liegen, samt dem, der gerade klingt (e[4]; der Sprecher macht daraus die
        Fortsetzung, _anhalten), dann den Puffer leeren. Ein angespielter Satz ist im Puffer ein
        Ausschnitt seines Tons (base), er kommt nach der Pause von vorn."""
        player = self.player
        if player is None:
            return
        puffer = getattr(player, "audio_buffer", None)
        sperre_puffer = getattr(player, "buffer_lock", None)
        if puffer is not None and sperre_puffer is not None:
            with sperre_puffer:
                klingt = puffer[0] if puffer else None
            if getattr(player, "playing", False) and hasattr(player, "blende"):
                player.blende = 0.0
                # Ein Block wird übergeblendet; bis er klingt, vergeht dazu die Latenz des Geräts
                latenz = getattr(getattr(player, "stream", None), "latency", 0.0)
                warten = (getattr(player, "buffer_size", 2048) / qwen.SAMPLE_RATE
                          + (latenz if isinstance(latenz, float) else 0.0) + 0.02)
                time.sleep(min(warten, MIKROFON_BLENDE_HOECHSTENS))
            with sperre_puffer:
                im_puffer = list(puffer)
            if klingt is not None:
                im_puffer.append(klingt)
            for e in self._eingereiht or []:
                if not e[3] and any(s is t or getattr(s, "base", None) is t
                                    for t in _teile(e) for s in im_puffer):
                    e[4] = True
        player.flush()

    def _pause_sperre_nehmen(self) -> bool:
        """SPERRE für die Pause, höchstens MIKROFON_SPERRE_FRIST lang versucht. Hält sie ein
        Player mit PID (eine Antwort eines anderen Rechners), bekommt er SIGTERM: Sie ist dann
        verworfen, ihr Text steht im Verlauf. Gelingt es nicht, versucht die Wache es in der
        nächsten Runde wieder."""
        ende = time.monotonic() + MIKROFON_SPERRE_FRIST
        beendet = set()
        while True:
            gehalten, inhalt = self.geraetesperre.nehmen("pause")
            if gehalten:
                return True
            if gehalten is None:
                log.warning("Sperre des Players für die Pause nicht nutzbar: %s", inhalt)
                return False
            kopf = inhalt.split()[:1]
            if kopf and kopf[0] not in beendet:
                beendet.add(kopf[0])
                if (pid := _fremden_player_beenden(inhalt)) is not None:
                    log.info("Player %d hält die Sperre, für die Pause beendet", pid)
            if time.monotonic() >= ende:
                return False
            time.sleep(MIKROFON_SPERRE_RUNDE)

    def _pause_beenden(self, anlass: str, grund: str = MIKROFON) -> None:
        """Einziger Weg aus der Pause: von der Wache (frei, Schalter aus, nichts mehr zu tun,
        Fehler), vom Sprecher (Wache meldet sich nicht, HAND_HOECHSTENS vorbei, markierter Text ist
        dran) oder von Hand. Gilt noch ein anderer Grund, fällt nur dieser weg, und es bleibt
        still."""
        with self._pause_wechsel:
            if grund not in self.pause_gruende:
                return
            jetzt = time.monotonic()
            dauer = jetzt - {HAND: self.hand_seit, MARKIERT: self._markiert_seit}.get(
                grund, self.pause_seit)
            bleibt = len(self.pause_gruende) > 1
            if grund == HAND:
                # Die Fristen am Mikrofon zählen ab jetzt: Sonst verfiele beim nächsten Telefonat
                # sofort, was in der Pause von Hand gewartet hat
                with self.auftraege.mutex:
                    for a in self.auftraege.queue:
                        if a.ziel is None:
                            a.wartet_seit = jetzt
            elif grund == MIKROFON:
                self.mikrofon_belegt = []
            if bleibt:
                self.pause_gruende.discard(grund)
            else:
                # Die Sperre zuerst: Wer pause False sieht, findet sie schon frei
                self.geraetesperre.freigeben("pause")
                with self._player_sperre:
                    self._fortschritt = jetzt
                    self.pause_gruende.discard(grund)
                    self.pause = False
                    if self.player is not None and hasattr(self.player, "blende"):
                        self.player.blende = 1.0
                self._pausiert = None
        log.info("Pause%s nach %.0f s beendet: %s",
                 {HAND: " von Hand", MARKIERT: " für markierten Text"}.get(grund, ""),
                 dauer, anlass)
        self._geweckt.set()
        self._zustand_melden()

    def _mikrofon_haelt_an(self) -> bool:
        """Im Sprecher vor dem nächsten Auftrag: True, solange eine Pause gilt oder ein erster
        Treffer auf seine Bestätigung wartet. Räumt dann die Warteschlange auf und wartet eine
        Runde. Meldet sich die Wache nicht mehr, endet deren Pause hier, ebenso eine vergessene
        von Hand und die für markierten Text: Der Sprecher ist frei, und der Text steht vorn."""
        self._markiert_platz_beenden()
        if not self.pause and not self._mikrofon_treffer:
            return False
        if ((MIKROFON in self.pause_gruende or self._mikrofon_treffer)
                and time.monotonic() - self.mikrofon_bestaetigt > MIKROFON_VERALTET):
            log.warning("Wache des Mikrofons meldet sich nicht, spreche weiter")
            self._mikrofon_treffer = 0.0
            self._pause_beenden("Wache meldet sich nicht")
            if not self.pause:
                return False
        if HAND in self.pause_gruende:
            if time.monotonic() - self.hand_seit >= HAND_HOECHSTENS:
                self._hand_ablaufen()
                return self.pause
            if "pause" not in self.geraetesperre.halter:
                # Nach einer Übernahme hielt sie noch der Vorgänger
                with self._pause_wechsel:
                    if HAND in self.pause_gruende:
                        self.geraetesperre.nehmen("pause")
        if self.pause:
            self._pause_aufraeumen()
        self._geweckt.wait(MIKROFON_RUNDE)
        self._geweckt.clear()
        return True

    def _pause_aufraeumen(self) -> None:
        """In der Pause: gestoppte Aufträge beenden, damit --warten zurückkehrt, und solche
        verfallen lassen, die länger als MIKROFON_HOECHSTENS warten. Rückfragen
        (Stufe VORRANG) erst nach MIKROFON_HOECHSTENS_VORRANG, und nur die jüngste je Quelle:
        So leert sich die Warteschlange auch, wenn das Mikrofon dauerhaft belegt ist. In der Pause
        von Hand verfällt vor ihrem Ende nur eine Lieferung (_lieferfrist)."""
        self._wartende_aufraeumen()

    def _wartende_aufraeumen(self, nur_lokale: bool = False) -> None:
        """Regeln von _pause_aufraeumen. nur_lokale: ohne Player (_ohne_ton_aufraeumen), dort
        laufen Lieferungen und verfallen nicht."""
        jetzt = time.monotonic()
        weg, verfallen = [], []
        with self.auftraege.mutex:
            juengste: dict[str, Auftrag] = {}
            for a in self.auftraege.queue:
                if a.stufe == VORRANG and a.nummer > getattr(juengste.get(a.quelle), "nummer", 0):
                    juengste[a.quelle] = a
            for a in self.auftraege.queue:
                if nur_lokale and a.ziel is not None:
                    continue
                if self._ist_gestoppt(a):
                    weg.append(a)
                    continue
                if a.ziel is not None:
                    grenze = _lieferfrist(a.text)
                elif HAND in self.pause_gruende:
                    continue
                else:
                    grenze = (MIKROFON_HOECHSTENS_VORRANG if juengste.get(a.quelle) is a
                              else MIKROFON_HOECHSTENS)
                if jetzt - a.wartet_seit > grenze:
                    a.abbruch.set()
                    weg.append(a)
                    verfallen.append(a)
            for a in weg:
                self.auftraege.queue.remove(a)
        self._verfallen_lassen(weg, verfallen, "ohne Tonausgabe" if nur_lokale else "Pause",
                               vermerken=not nur_lokale)

    def _verfallen_lassen(self, weg: list[Auftrag], verfallen: list[Auftrag], wobei: str,
                          vermerken: bool = True) -> None:
        """Aufträge beenden, die nicht mehr in der Warteschlange stehen; verfallen sind die davon,
        die niemand gestoppt hat. Mit vermerken gelten sie im Verlauf als in der Pause verpasst."""
        for a in verfallen:
            with qwen.ohne_wortlaut(a.markiert):
                log.info("Auftrag nach %.0f s %s verfallen: %s",
                         time.monotonic() - a.wartet_seit, wobei, qwen.zitat(a.text, 60))
            # Vor _uebernehmen, das sonst gestoppt meldete; eine Endzeile je Auftrag
            self._ende(a, "verfallen")
            if vermerken:
                _still_vermerken(a, STILL_PAUSE)
        for a in weg:
            self._uebernehmen(a)

    def _zurueckstellen(self, auftrag: Auftrag) -> bool:
        """Vor jedem Auftrag: Ist das Mikrofon belegt, zurück in die Warteschlange. Der Sprecher
        bittet die Wache um eine sofortige Runde und wartet höchstens MIKROFON_VORAB; sonst
        klänge der erste Satz in ein Telefonat, das schon läuft. Ein Treffer stellt nur
        zurück, die Pause beginnt erst nach der Entprellung der Wache."""
        if self._ist_gestoppt(auftrag):
            return False
        if HAND in self.pause_gruende or MARKIERT in self.pause_gruende:
            # Die Pause begann, als der Sprecher ihn schon abgeholt hatte
            self.auftraege.put(auftrag)
            return True
        if self.mikrofon_abfrage is None or not self._mikrofon_an():
            return False
        if not self.pause and not self._mikrofon_treffer:
            self._abfrage_fertig.clear()
            self._abfrage_bitte.set()
            if not self._abfrage_fertig.wait(MIKROFON_VORAB):
                log.warning("Wache des Mikrofons antwortet nicht, spreche ohne Abfrage")
                return False
        if not self.pause and not self._mikrofon_treffer:
            return False
        self.auftraege.put(auftrag)
        return True

    def _ausgeben(self, model, auftrag: Auftrag, ref_audio, ref_text: str, attenuate,
                  haltungen: dict | None = None) -> None:
        if auftrag.ziel is None:
            self._lautstaerke_setzen()
            # Der vorige Auftrag hat den Stream gestoppt, der Puffer ist leer: Der erste Block
            # danach gehört zu diesem Auftrag
            self._player_messung_zuruecksetzen()
        plan = auftrag.plan if auftrag.plan is not None else stuecke(auftrag.text)
        # Referenz je Stück (qwen.haltungen_waehlen). Ein Zwischensatz und feste Stücke bleiben
        # bei der Aufnahme der Stimme: Ihr Pegel und ihr Vorrat beziehen sich auf sie
        aufnahme = (ref_audio, ref_text)
        wahl = ["aufnahme"] * len(plan)
        if haltungen and not auftrag.angleichen:
            # Ein Laut zählt nicht mit, er wird nicht gerechnet
            gesprochen = [i for i, e in enumerate(plan) if not laute.ist_laut(e)]
            for i, h in zip(gesprochen, qwen.haltungen_waehlen([plan[i][0] for i in gesprochen],
                                                               haltungen), strict=True):
                wahl[i] = ("aufnahme" if plan[i][0] in auftrag.fest
                           else qwen.ERNST if plan[i][0] in (auftrag.ernst or ()) else h)
            wahl = [wahl[i] if i in gesprochen else "" for i in range(len(plan))]
            auftrag.messung["haltungen"] = {h: wahl.count(h) for h in dict.fromkeys(wahl) if h}
        # Je Satz im Puffer: [Ton, Satz, Absatzende, zurückgenommen, für die Pause vorgemerkt],
        # für _anhalten und LETZTE_PCM (was der Lautsprecher bekommt). Am Dienst, damit die
        # Wache des Mikrofons zu Beginn der Pause vormerken kann (_puffer_zuruecknehmen)
        eingereiht: list[list] = []
        if auftrag.ziel is None:
            with self._player_sperre:
                self._eingereiht = eingereiht
        # Anhalten für eine Ansage nur, was der Dienst selbst spielt und selbst keinen Vorrang
        # hat; je Teil höchstens einmal
        anhalten = auftrag.ziel is None and not auftrag.vorrang
        erster_ton = None
        rechnen = atem = audio_s = 0.0
        gerechnet_s = 0.0  # Sekunden Rohton aus dem Modell, für strom_faktor
        ausgelassen = 0
        atemzuege = None if attenuate is None else 0  # None: nicht abgesenkt
        # Streamen (Strom): nicht unter Windows, vor mlx-audio 0.6.4, beim ersten Auftrag nach
        # dem Laden, bei einem Tempo ungleich 1 (atempo liefe je Block und gäbe Nähte), wenn der
        # Dienst zuletzt zu langsam rechnete und bei einem Zwischensatz (_angleichen braucht den
        # ganzen Satz)
        faktor = self._strom_faktor()
        strom = (self.strom_an and not self.nach_laden and not filterkette(auftrag.tempo)
                 and not auftrag.angleichen
                 and (faktor is None or faktor < STROM_HOECHSTENS))
        if self.strom_an and faktor is not None:
            auftrag.messung["strom_faktor"] = round(faktor, 2)
        for i, eintrag in enumerate(plan):
            satz, absatzende = eintrag[0], eintrag[1]
            self._fortschritt = time.monotonic()
            ref_audio, ref_text = (aufnahme if wahl[i] in ("aufnahme", "")
                                   else haltungen[wahl[i]])
            # Ton eines Lauts oder eines Satzes, den _anhalten fertig gerechnet aus dem Puffer
            # zurücknahm
            vorab = eintrag[2] if len(eintrag) > 2 else None
            ist_laut = laute.ist_laut(eintrag)
            nach_laut = i > 0 and laute.ist_laut(plan[i - 1])
            kurz = (auftrag.mit_lauten and vorab is None and len(satz) < KURZ_ALLEIN
                    and satz not in auftrag.fest)
            if absatzende:
                pause = PAUSE_ABSATZ
            elif (i + 1 < len(plan) and laute.ist_laut(plan[i + 1])
                    and not satz.endswith((".", "!", "?", "…"))):
                pause = LAUT_PAUSE  # mitten im Satz
            else:
                pause = PAUSE_SATZ
            if auftrag.ziel is None and _schweigt(auftrag):
                # Auch für einen Auftrag, der nach dem Stopp des Stummschalters ankam. Samt Puffer:
                # stop_stream leert ihn nicht, und der Rest klänge vor dem nächsten Auftrag
                log.info("Stumm geschaltet, Auftrag ohne Ton beendet")
                self._auftrag_beenden(auftrag)
            if auftrag.vorbei(self.runde):
                break
            if auftrag.ziel is None and self.pause:
                self._anhalten(auftrag, plan[i:], eingereiht, MIKROFON)
                break
            if (i and anhalten and self._vorrang_wartet(auftrag)
                    and self._anhalten(auftrag, plan[i:], eingereiht)):
                break
            if strom and vorab is None and satz not in auftrag.fest and not kurz:
                g = self._streamen(model, auftrag, satz, absatzende, ref_audio, ref_text,
                                   eingereiht, plan[i + 1:], attenuate is not None, pause,
                                   nach_laut)
                rechnen += g.rechnen
                atem += g.atem
                gerechnet_s += g.gerechnet_s
                audio_s += g.audio_s
                ausgelassen += g.ausgelassen
                if atemzuege is not None:
                    atemzuege += g.atemzuege
                if g.atem_fehler:
                    attenuate = atemzuege = None
                if erster_ton is None:
                    erster_ton = g.erster_ton
                if g.ende in ("vorbei", "pause"):
                    break
                if g.ende != "leer":
                    continue
                # Kein Block: wie bisher am Stück
            roh = None  # gerechnetes festes Stück ohne Pause, für den Vorrat
            if vorab is not None:
                audio = vorab
                if (ist_laut and "gerechnet" not in auftrag.zeiten
                        and LETZTE_PCM.with_name(DAEMPFEN).exists()):
                    audio = np.concatenate([np.zeros(int(qwen.SAMPLE_RATE * DAEMPFEN_VORLAUF),
                                                     np.float32), audio])
            else:
                t = time.monotonic()
                audio = None
                try:
                    if kurz:
                        audio = laute.kurz_sprechen(
                            lambda text, r=ref_audio, w=ref_text: (
                                None if auftrag.vorbei(self.runde) else qwen.synthesize_chunk(
                                    model, text, r, w, abbruch=auftrag.abbruch)), satz)
                        if audio is None:
                            log.info("Füllsatz nicht abtrennbar, ohne ihn: %s",
                                     qwen.zitat(satz, 40))
                    if audio is None:
                        audio = self._am_stueck(model, auftrag, satz, ref_audio, ref_text)
                except Exception:  # unter Windows endet ein Stopp mitten im Satz so
                    if not auftrag.vorbei(self.runde):
                        raise
                    break
                rechnen += time.monotonic() - t
                if audio is None:
                    ausgelassen += 1
                    log.error("Stück ausgelassen: %s", qwen.zitat(satz))
                    continue
                gerechnet_s += len(audio) / qwen.SAMPLE_RATE
                if attenuate is not None:
                    t = time.monotonic()
                    try:
                        audio, n = attenuate(audio, qwen.SAMPLE_RATE)
                        atemzuege += n
                    except Exception:
                        # Etwa das Modell der Erkennung nicht ladbar, weil das Netz fehlt: Der
                        # Satz klingt dann mit Atem, statt dass der ganze Auftrag scheitert.
                        # Danach bleibt die Absenkung bis zum Neustart des Dienstes aus, sonst
                        # versuchte jeder Satz den Download erneut und schriebe denselben Fehler
                        # ins Protokoll
                        log.exception("Atem nicht abgesenkt, bis zum Neustart des Dienstes aus")
                        self.atem = "fehler"
                        self.attenuate = attenuate = None
                        atemzuege = None
                    atem += time.monotonic() - t
                weg: list = []
                db = auftrag.lauter
                if auftrag.angleichen:
                    korrektur = self._angleichen(audio, auftrag.stimme)
                    auftrag.messung.setdefault("angleichen_db", []).append(round(korrektur, 1))
                    db += korrektur
                audio = nachbearbeiten(audio, auftrag.tempo, db, weg)
                if satz in auftrag.fest:
                    roh = audio
                if "gerechnet" not in auftrag.zeiten or nach_laut:
                    # Vor dem ersten Laut liegen im Median rund 0,4 s Stille, die bis zum ersten
                    # Ton zählen. Gekürzt wie eine Aufnahme im Vorrat, nur im ersten Stück und nach
                    # einem Laut: In den übrigen gehört die Stille zum Rhythmus zwischen Sätzen
                    audio = vorrat.zuschneiden(audio)
                # float32 und einteilig: Dann reiht queue_audio genau dieses Objekt ein, und
                # _anhalten erkennt es im Puffer wieder
                audio = np.ascontiguousarray(np.concatenate(
                    [audio, np.zeros(int(qwen.SAMPLE_RATE * pause), np.float32)]), np.float32)
            if "gerechnet" not in auftrag.zeiten:
                auftrag.zeiten["gerechnet"] = time.monotonic()
                auftrag.messung["erstes_zeichen"] = len(satz)
                auftrag.messung["erstes_vorrat"] = vorab is not None and not ist_laut
                if strom:
                    auftrag.messung["erstes_gestreamt"] = False
                stille = _stille_ms(audio)
                if stille is not None:
                    auftrag.messung["stille_ms"] = stille
            if auftrag.ziel is not None:
                # Ton an den Aufrufer statt in den Lautsprecher. Bricht dessen Verbindung
                # ab (Player beendet, Netz weg), endet der Auftrag hier
                if auftrag.vorbei(self.runde) or not _pcm_senden(auftrag.ziel, audio):
                    auftrag.abbruch.set()
                    break
                auftrag.zeiten.setdefault("eingereiht", time.monotonic())
            else:
                # Pruefen und Einreihen unter der Sperre, sonst landet nach einem Stopp noch
                # ein Stueck im Puffer, oder nach dem Beginn der Pause
                with self._player_sperre:
                    if auftrag.vorbei(self.runde):
                        break
                    pausiert = self.pause
                    if not pausiert:
                        if not eingereiht:
                            # Erster Ton: Die Wache des Dämpfens wartet nicht länger
                            self.geraetesperre.spielt()
                            # Vor queue_audio, das den Stream selbst starten kann
                            auftrag.zeiten["eingereiht"] = time.monotonic()
                        self.player.queue_audio(audio)
                        eingereiht.append([audio, satz, absatzende, False, False])
                        # Beginnt der Auftrag mit einem kurzen Laut, startet erst der Satz danach
                        # den Player, sonst klänge dazwischen eine Lücke
                        if strom and (not ist_laut or i + 1 == len(plan)
                                      or self.player.buffered_samples()
                                      >= LAUT_VORLAUF * qwen.SAMPLE_RATE):
                            self._strom_starten()
                        if (vorab is not None and satz in auftrag.fest
                                and not self.player.playing):
                            # Der Player startet sonst erst ab 1,5 s im Puffer (mlx-audio
                            # AudioPlayer.min_buffer_seconds), nach dem Rechnen des nächsten
                            # Stücks; ein fertiger Ton soll gleich klingen
                            self._start_grund("vorrat")
                            self.player.start_stream()
                if pausiert:
                    # Den fertigen Ton dieses Satzes nimmt die Fortsetzung mit
                    self._anhalten(auftrag, [(satz, absatzende, audio), *plan[i + 1:]],
                                   eingereiht, MIKROFON)
                    break
            # Erst nach dem Einreihen: Prüfen und Schreiben sollen den Ton nicht aufhalten
            if roh is not None:
                self._vorrat_ablegen(auftrag, satz, roh, weg, attenuate is not None)
            elif vorab is not None and satz in auftrag.fest:
                self.vorrat.letzte_merken(auftrag.fest[satz])
            audio_s += len(audio) / qwen.SAMPLE_RATE
            if erster_ton is None:
                # Eine Fortsetzung ab ihrer Übernahme: Ab dem Eingang des Originals zählte
                # sie die Antwort davor und die Ansage mit
                start = auftrag.beginn if auftrag.fortsetzung else auftrag.eingang
                erster_ton = time.monotonic() - start
        self._fortschritt = time.monotonic()
        if auftrag.ziel is None:
            # Ein kurzer Auftrag erreicht die Puffergrenze des Players nie, dann startet
            # erst wait_for_drain den Stream. Das geschieht hier unter der Sperre: Ohne sie
            # schloss ein gleichzeitiger Stopp den Stream mitten im Start (AttributeError)
            with self._player_sperre:
                if (not auftrag.vorbei(self.runde) and not self.pause
                        and not self.player.playing and self.player.buffered_samples() > 0):
                    self._start_grund("kurz")
                    self.player.start_stream()
            if not auftrag.vorbei(self.runde):
                self._ablaufen(auftrag, eingereiht, anhalten)
            if (not auftrag.vorbei(self.runde) and not self.pause
                    and self.player.buffered_samples() > 0):
                # Der Stream endete vor dem Ton, etwa weil sein Gerät verschwand. Der Rest zählt
                # nicht als gesprochen und klänge sonst mit dem nächsten Auftrag
                self._abriss_aufraeumen()
                if self._nur_kopfhoerer() and not auftrag.markiert:
                    raise KeinKopfhoerer("Das Ausgabegerät verschwand mitten in der Antwort")
                log.warning("Tonausgabe endete vor der Antwort, der Rest entfällt")
                auftrag.abbruch.set()
            while True:
                if self.pause:
                    # Die Pause begann, während der Rest ablief: Was die Wache vorgemerkt hat,
                    # folgt danach. Lief die Schleife schon in die Pause, ist nichts mehr übrig
                    self._anhalten(auftrag, [], eingereiht, MIKROFON)
                with self._player_sperre:
                    # Erst abschließen, wenn die Wache nichts mehr vorgemerkt hat, das keiner
                    # übernahm; sonst ginge ein Satz verloren, der eben zu Ende klang
                    if (self.pause and not auftrag.vorbei(self.runde)
                            and any(e[4] and not e[3] for e in eingereiht)):
                        continue
                    self.player.stop_stream()
                    self._eingereiht = None
                    break
            # Nach stop_stream: Danach läuft kein callback mehr
            self._player_messung(auftrag)
            if not auftrag.markiert:
                # „Nochmal“ meint die letzte Antwort, und fremder Text bleibt nicht liegen
                letzte_schreiben(b"".join(pcm(_ton(e)) for e in eingereiht if not e[3]))
            audio_s -= sum(sum(map(len, _teile(e))) for e in eingereiht if e[3]) / qwen.SAMPLE_RATE
        werte = {
            "stuecke": len(plan), "ausgelassen": ausgelassen,
            "erster_ton_s": round(erster_ton or 0.0, 2),
            "rechenzeit_s": round(rechnen, 2), "atem_s": round(atem, 2), "atemzuege": atemzuege,
            "audio_s": round(audio_s, 1), "abgebrochen": auftrag.vorbei(self.runde),
            "geliefert": auftrag.ziel is not None}
        if auftrag.angehalten:
            werte["angehalten"] = True
        if auftrag.fortsetzung:
            werte["fortsetzung"] = True
            werte["teile"] = auftrag.ergebnis.get("teile", 1) + 1
        # An Ort und Stelle: Original und Fortsetzung teilen das Ergebnis, das --warten
        # zurückgibt; es trägt am Ende die Werte des letzten Teils
        auftrag.ergebnis.clear()
        auftrag.ergebnis.update(werte)
        self.letzter = auftrag.ergebnis
        # Die Zeile im Protokoll trägt dazu die Messpunkte; ergebnis und status bleiben ohne
        grund = ("angehalten" if auftrag.angehalten
                 else "abgebrochen" if werte["abgebrochen"] else "fertig")
        # Der erste Auftrag nach dem Laden zählt nicht: Das Modell wird erst warm, im Bundle
        # gemessen 1,79 s je Sekunde Ton gegen sonst rund 0,4, und dieser eine Wert sperrte das
        # Streaming danach. Ebenso wenig einer mit Lauten: Seine kurzen Satzteile und Füllsätze
        # kosten je Sekunde Ton mehr (gemessen 0,66 bis 0,82), ohne dass der Dienst langsamer wäre
        if (grund == "fertig" and gerechnet_s >= 1.0 and not self.nach_laden
                and not auftrag.mit_lauten):
            self._strom_faktoren.append(rechnen / gerechnet_s)
        self.nach_laden = False
        self._ende(auftrag, grund, werte)

    def _abriss_aufraeumen(self) -> None:
        """Stream schließen, dessen Gerät verschwand, erst danach den Puffer leeren. PortAudio meldet
        das Ende, ruft den callback aber noch auf. Ein leerer Puffer ließe ihn den Stream selbst
        stoppen, während er hier geschlossen wird, und beide hingen in Core Audio (gemessen am
        29.12.2026 mit AirPods: flush leert zuerst, der Dienst stand 11 s und startete neu). Die
        Stille hält den Puffer so lange gefüllt."""
        player = self.player
        if beendet := getattr(player, "beendet", 0.0):
            zeiten = list(player.bloecke)
            log.info("Stream riss ab: %d Blöcke danach stumm, Abstände der letzten davor in ms: %s",
                     player.nach_ende,
                     [round((b - a) * 1000) for a, b in itertools.pairwise(zeiten)
                      if b <= beendet + 0.02][-12:])
        with self._player_sperre:
            with player.buffer_lock:
                player.audio_buffer.append(np.zeros(2 * qwen.SAMPLE_RATE, np.float32))
            player.stop_stream(abort=True)
            with player.buffer_lock:
                player.audio_buffer.clear()

    def _angleichen(self, audio: np.ndarray, stimme: str,
                    hoechstens: float = ANGLEICHEN_HOECHSTENS) -> float:
        """Korrektur in dB für einen Satz, der allein klingt, oder einen Laut: auf den Pegel, den
        Antworten mit dieser Stimme haben (ANGLEICHEN_ABSTAND zur Aufnahme der Stimme), höchstens
        um hoechstens nach oben oder unten. Kommt zu lauter dazu, deshalb wirken
        SPRECHEN_LAUTER und der Lautstärkeregler wie sonst. 0, wenn etwas nicht messbar ist."""
        if stimme not in self._stimme_lufs:
            try:
                import soundfile
                ton, rate = soundfile.read(str(qwen.stimme_pfad(stimme)), dtype="float32",
                                           always_2d=True)
                self._stimme_lufs[stimme] = lautheit(ton.mean(axis=1), rate)
            # Breit: Der Pegel ist Beiwerk, der Satz soll auch ohne ihn klingen
            except Exception as e:
                log.warning("Pegel der Stimme %s nicht messbar: %s", stimme, e)
                self._stimme_lufs[stimme] = None
        ziel, ist = self._stimme_lufs[stimme], lautheit(audio)
        if ziel is None or ist is None:
            return 0.0
        return max(-hoechstens, min(hoechstens, ziel + ANGLEICHEN_ABSTAND - ist))

    # Streaming (Strom)
    def _strom_faktor(self) -> float | None:
        """Median der Rechenzeit je Sekunde Rohton über die letzten fertigen Aufträge, oder
        None, solange keiner fertig ist."""
        werte = sorted(self._strom_faktoren)
        return werte[len(werte) // 2] if werte else None

    def _strom_starten(self) -> None:
        """Unter _player_sperre, nach jedem Einreihen in einem gestreamten Auftrag: Spielt der
        Player nicht, liegen aber STROM_VORLAUF im Puffer, startet ihn der Dienst. So beginnt der
        erste Teil gleich, und ein Unterlauf endet nach STROM_VORLAUF statt nach der Schwelle des
        Players (beim Streaming rund 3,6 s)."""
        player = self.player
        if player.playing or player.buffered_samples() < STROM_VORLAUF * qwen.SAMPLE_RATE:
            return
        self._start_grund("strom")
        player.start_stream()

    # Fremde Stimme
    def _stimme_fremd(self, model, auftrag: Auftrag, audio: np.ndarray, ref_audio) -> bool:
        """Ob audio nach einem anderen Sprecher klingt als die Referenz. False auch, wenn der Ton
        zu kurz ist oder der Vergleich nicht geht: Im Zweifel klingt der Satz."""
        if (not self.stimme_pruefen or auftrag.stimme in self._stimme_ausgenommen
                or len(audio) < qwen.STIMME_AB_SEKUNDEN * qwen.SAMPLE_RATE):
            return False
        try:
            if self._stimmen_mitte is None:
                self._stimmen_mitte = qwen.stimmen_mitte(model)
            if id(ref_audio) not in self._stimme_vektoren:
                self._stimme_vektoren[id(ref_audio)] = (
                    ref_audio, qwen.stimmvektor(model, np.array(ref_audio)))
            ref, ist = self._stimme_vektoren[id(ref_audio)][1], qwen.stimmvektor(model, audio)
            aehnlich = float(ist @ ref)
            a, b = ist - self._stimmen_mitte, ref - self._stimmen_mitte
            eigen = float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))
        # Breit: Der Vergleich ist Beiwerk, ohne ihn klingt der Satz wie bisher
        except Exception:
            log.exception("Stimme nicht vergleichbar, bis zum Neustart des Dienstes aus")
            self.stimme_pruefen = False
            return False
        fremd = aehnlich < STIMME_FREMD or (aehnlich < STIMME_FRAGLICH and eigen < STIMME_EIGEN)
        auftrag.messung.setdefault("stimme_fremd" if fremd else "stimme", []).append(
            [round(aehnlich, 3), round(eigen, 2)])
        return fremd

    def _stimme_ausnehmen(self, auftrag: Auftrag, satz: str) -> None:
        """Nach lauter fremden Fassungen: Das liegt an der Stimme, nicht am Zufall. Ohne die
        Ausnahme begänne jeder ihrer Sätze verspätet."""
        self._stimme_ausgenommen.add(auftrag.stimme)
        log.warning("Stimme %s klingt auch nach %d Fassungen fremd, Vergleich für sie bis zum "
                    "Neustart des Dienstes aus: %s", auftrag.stimme, STIMME_VERSUCHE + 1,
                    qwen.zitat(satz, 40))

    def _bloecke(self, model, auftrag: Auftrag, satz: str, ref_audio, ref_text: str):
        """qwen.synthesize_stream, dessen Anfang geprüft ist: Die Blöcke gehen erst weiter, wenn
        genug Ton für _stimme_fremd da ist. Ein fremder Anfang klingt nie, der Satz beginnt neu;
        die letzte Fassung gilt immer."""
        genug = qwen.STIMME_AB_SEKUNDEN * qwen.SAMPLE_RATE
        for rest in range(STIMME_VERSUCHE, -1, -1):
            erzeuger = qwen.synthesize_stream(model, satz, ref_audio, ref_text)
            try:
                if self.stimme_pruefen and auftrag.stimme not in self._stimme_ausgenommen:
                    vorn: list = []
                    for block in erzeuger:
                        self._fortschritt = time.monotonic()
                        vorn.append(block)
                        if sum(map(len, vorn)) >= genug or auftrag.vorbei(self.runde):
                            break
                    if (vorn and not auftrag.vorbei(self.runde)
                            and self._stimme_fremd(model, auftrag, np.concatenate(vorn),
                                                   ref_audio)):
                        if rest:
                            continue
                        self._stimme_ausnehmen(auftrag, satz)
                    yield from vorn
                yield from erzeuger
                return
            finally:
                erzeuger.close()

    def _am_stueck(self, model, auftrag: Auftrag, satz: str, ref_audio,
                   ref_text: str) -> np.ndarray | None:
        """Ein Stück über qwen.synthesize_chunk, bis zu qwen.MAX_ATTEMPTS Versuche ohne Ton und
        STIMME_VERSUCHE weitere Fassungen bei fremder Stimme. None, wenn keiner Ton brachte."""
        audio, leer, fremd = None, 0, 0
        while leer < qwen.MAX_ATTEMPTS:
            self._fortschritt = time.monotonic()
            neu = qwen.synthesize_chunk(model, satz, ref_audio, ref_text, abbruch=auftrag.abbruch)
            if neu is None:
                leer += 1
                continue
            audio = neu
            if auftrag.vorbei(self.runde) or not self._stimme_fremd(model, auftrag, audio,
                                                                    ref_audio):
                break
            fremd += 1
            if fremd > STIMME_VERSUCHE:
                self._stimme_ausnehmen(auftrag, satz)
                break
        return audio

    def _streamen(self, model, auftrag: Auftrag, satz: str, absatzende: bool, ref_audio,
                  ref_text: str, eingereiht: list, rest: list, abgesenkt: bool,
                  pause: float, kuerzen: bool = False) -> Gestreamt:
        """Ein Stück über qwen.synthesize_stream: Jeder Teil, den Strom freigibt, geht an den
        Player oder den Aufrufer, sobald er da ist. Der Eintrag in eingereiht entsteht mit dem
        ersten Teil und führt die Teile im sechsten Feld, am Ende samt Pause; ihren Ton am Stück
        setzt erst _ton zusammen. Ein Stück, dessen Ton länger wird als vorrat.S_JE_ZEICHEN_MAX je
        Zeichen, ist entgleist und bricht ab (am Stück verwarf synthesize_chunk es, bevor es
        klang). Ein Fehler des Modells geht an den Aufrufer wie bei synthesize_chunk, ohne
        zweiten Versuch, damit kein Teil doppelt klingt. Beginnt die Pause bei belegtem Mikrofon,
        wird das Stück zu Ende gerechnet und kommt mit seinem ganzen Ton in die Fortsetzung. pause
        sind die Sekunden Stille dahinter; kuerzen kürzt die Stille vorn wie im ersten Stück."""
        g = Gestreamt()
        sr = qwen.SAMPLE_RATE
        strom = Strom(self.atem_verstaerkung if abgesenkt else None, auftrag.lauter,
                      kuerzen or "gerechnet" not in auftrag.zeiten)
        # Dazu die Stille, die vorrat.pruefen vor dem ersten Laut duldet: Sonst gälte schon „Ja.“
        # mit 0,4 s Stille vorn als entgleist
        grenze = (vorrat.S_JE_ZEICHEN_MAX * len(satz) + vorrat.ANFANG_STILL_MAX) * sr
        eintrag: list | None = None
        alle: list = []  # jeder freigegebene Teil, für die Fortsetzung nach einer Pause
        pausiert = entgleist = False
        erzeuger = self._bloecke(model, auftrag, satz, ref_audio, ref_text)
        try:
            while not g.ende and not entgleist:
                t = time.monotonic()
                block = next(erzeuger, None)
                self._fortschritt = time.monotonic()
                g.rechnen += self._fortschritt - t
                if block is None:
                    if not len(strom.roh):
                        g.ende = "leer"
                        return g
                    teile = [strom.ende(), np.zeros(int(sr * pause), np.float32)]
                else:
                    if auftrag.ziel is None and _schweigt(auftrag):
                        log.info("Stumm geschaltet, Auftrag ohne Ton beendet")
                        self._auftrag_beenden(auftrag)
                    if auftrag.vorbei(self.runde):
                        g.ende = "vorbei"
                        break
                    g.gerechnet_s += len(block) / sr
                    if len(strom.roh) + len(block) > grenze:
                        log.warning("Stück entgleist, Strom abgebrochen: %s", qwen.zitat(satz))
                        g.ausgelassen += 1
                        entgleist = True
                        break
                    teile = [strom.dazu(block)]
                for teil in teile:
                    if teil is None or not len(teil):
                        continue
                    if "gerechnet" not in auftrag.zeiten:
                        if LETZTE_PCM.with_name(DAEMPFEN).exists():
                            teil = np.concatenate([np.zeros(int(sr * DAEMPFEN_VORLAUF),
                                                            np.float32), teil])
                        auftrag.zeiten["gerechnet"] = time.monotonic()
                        auftrag.messung["erstes_zeichen"] = len(satz)
                        auftrag.messung["erstes_vorrat"] = False
                        auftrag.messung["erstes_gestreamt"] = True
                        stille = _stille_ms(teil)
                        if stille is not None:
                            auftrag.messung["stille_ms"] = stille
                    alle.append(teil)
                    if pausiert:
                        continue
                    if auftrag.ziel is not None:
                        if auftrag.vorbei(self.runde) or not _pcm_senden(auftrag.ziel, teil):
                            auftrag.abbruch.set()
                            g.ende = "vorbei"
                            break
                        auftrag.zeiten.setdefault("eingereiht", time.monotonic())
                    else:
                        with self._player_sperre:
                            if auftrag.vorbei(self.runde):
                                g.ende = "vorbei"
                                break
                            if self.pause:
                                pausiert = True
                                continue
                            if not eingereiht:
                                self.geraetesperre.spielt()
                                auftrag.zeiten["eingereiht"] = time.monotonic()
                            self.player.queue_audio(teil)
                            if eintrag is None:
                                eintrag = [teil, satz, absatzende, False, False, [teil]]
                                eingereiht.append(eintrag)
                            else:
                                eintrag[5].append(teil)
                            self._strom_starten()
                    g.audio_s += len(teil) / sr
                    if g.erster_ton is None:
                        start = auftrag.beginn if auftrag.fortsetzung else auftrag.eingang
                        g.erster_ton = time.monotonic() - start
                if block is None:
                    break
        finally:
            erzeuger.close()
            g.atem, g.atemzuege = strom.atem_s, strom.atemzuege
            if strom.fehler is not None:
                log.error("Atem nicht abgesenkt, bis zum Neustart des Dienstes aus: %s",
                          strom.fehler)
                self.atem = "fehler"
                self.attenuate = self.atem_verstaerkung = None
                g.atem_fehler = True
        if pausiert and not g.ende:
            # Was schon im Puffer lag, hat die Wache geleert; das ganze Stück folgt danach
            if eintrag is not None:
                eintrag[3] = True
            vorn = [] if entgleist else [(satz, absatzende, np.concatenate(alle))]
            self._anhalten(auftrag, [*vorn, *rest], eingereiht, MIKROFON)
            g.ende = "pause"
        return g


def pcm(audio: np.ndarray) -> bytes:
    """float32 im Bereich -1 bis 1 als 16-Bit-PCM, little endian, wie es Player erwarten."""
    return (np.clip(audio, -1.0, 1.0) * 32767).astype("<i2").tobytes()


def _hook_modul():
    """Das Hook-Skript (VERLAUF_SKRIPT) als Modul, für Verlauf und stumme Projekte: Format und
    Ort stehen nur dort. Fehler gehen an den Aufrufer."""
    spec = importlib.util.spec_from_file_location("claude_sprechen", VERLAUF_SKRIPT)
    modul = importlib.util.module_from_spec(spec)
    # Vor dem Ausführen eintragen: @dataclass sucht das Modul seiner Klassen in sys.modules
    sys.modules[spec.name] = modul
    spec.loader.exec_module(modul)
    return modul


def _nachhoeren_beenden() -> None:
    """Ein laufendes Nachhören endet vor einem markierten Text, sonst reihte es danach weiter
    ein. Ein Fehler kostet nur das."""
    try:
        _hook_modul().nachhoeren_beenden()
    # Breit wie in fremden_auftrag_merken: Hook-Skript fehlt oder ist von einem anderen Stand
    except Exception as e:
        log.warning("Nachhören nicht beendet: %s", e)


def _lieferfrist(text: str) -> float:
    """So lange wartet eine Lieferung in einer Pause, in Sekunden (LIEFER_GRUND)."""
    return LIEFER_GRUND + LIEFER_JE_ZEICHEN * len(text) - LIEFER_VORSPRUNG


def _still_vermerken(auftrag: Auftrag, grund: str) -> None:
    """Im Dienst: Der Auftrag verfiel ungehört; sein Eintrag im Verlauf gilt damit als verpasst."""
    _fremd_still_vermerken(auftrag.verlauf_kennung, grund)


def fremden_auftrag_merken(text: str, stimme: str, quelle: str, ansage: str,
                           projekt: str = "", still: str = "", zwischen: bool = False) -> str:
    """Auftrag eines anderen Geräts in den Verlauf dieses Rechners (VERLAUF_SKRIPT,
    verlauf_merken): Die Sitzung läuft dort, ihr Hook schreibt den Verlauf dort, und im Menü der
    App hier fehlte sie sonst. Nur über ssh (SSH_CONNECTION), nur mit Quelle (eine Antwort, keine
    Probe) und nicht, wenn ein Hook dieses Rechners aufruft (VERLAUF_GEMERKT): Der hat den
    Eintrag schon. Ebenso nicht mit VERLAUF_QUELLE und NACHHOEREN_QUELLE: Das andere Gerät vertont
    einen Eintrag neu, der dort schon im Verlauf steht. Das Projekt ist das Merkmal einer
    fertigen Antwort (PROJEKT_VARIABLE), sonst kommt es aus der Ansage („Aus Notizen.“), die auch
    Hooks vor diesem Stand mitschicken. still vermerkt, dass die Antwort still bleibt
    (STILL_PROJEKT). zwischen kennzeichnet einen Zwischensatz, damit nachhoeren --ab ihn auslässt.
    Gibt die Kennung des Eintrags zurück, leer ohne. Ein Fehler kostet nur den Eintrag."""
    if (not quelle or quelle in (VERLAUF_QUELLE, NACHHOEREN_QUELLE)
            or not os.environ.get("SSH_CONNECTION") or os.environ.get(VERLAUF_GEMERKT)):
        return ""
    if not projekt:
        treffer = ANSAGE_PROJEKT.fullmatch(ansage.strip())
        projekt = treffer.group(1) if treffer else ""
    try:
        return _hook_modul().verlauf_merken({"session_id": quelle}, text.strip(), stimme, projekt,
                                            still, zwischen=zwischen)
    # Breit, weil das Hook-Skript fehlen oder von einem anderen Stand sein kann; die Antwort
    # soll trotzdem klingen
    except Exception as e:
        log.warning("Auftrag nicht im Verlauf: %s", e)
        return ""


def _fremd_still_vermerken(kennung: str, grund: str = STILL_PROJEKT) -> None:
    """Eintrag aus fremden_auftrag_merken als still vermerken (STILL_PROJEKT, STILL_SOLO); ein
    Fehler kostet nur den Vermerk."""
    if not kennung:
        return
    try:
        _hook_modul().verlauf_still(kennung, grund)
    # Breit wie in fremden_auftrag_merken: Hook-Skript fehlt oder ist von einem anderen Stand
    except Exception as e:
        log.warning("Vermerk im Verlauf fehlt: %s", e)


def projekte_befehl(args) -> int:
    """--projekte, --projekt-stumm NAME FRIST, --projekt-laut NAME, --projekte-laut,
    --projekt-solo NAME [FRIST], --projekt-solo-aus NAME, --solo-aus: für das Hook-Skript eines
    Geräts mit SPRECHEN_ENTFERNT, das hier schaltet, wo die Dateien liegen. Die Arbeit tut das
    Hook-Skript (projekte_liste, projekt_stumm_schalten, solo_dazu, solo_heraus,
    solo_beenden); hier nur der Weg über sprechen.sh, das auf jedem Rechner das richtige Python
    wählt. Ausgabe JSON oder der Satz; Exit 0, sonst 1 mit Meldung auf stderr."""
    try:
        modul = _hook_modul()
    # Breit, weil das Hook-Skript fehlen oder von einem anderen Stand sein kann
    except Exception as e:
        log.error("Hook-Skript nicht ladbar: %s", e)
        return 1
    if args.projekt_solo or args.projekt_solo_aus is not None or args.solo_aus:
        return _solo_befehl(modul, args)
    try:
        if args.projekte:
            try:
                liste = modul.projekte_liste()
            except OSError as e:
                liste = {"ok": False, "fehler": f"Verlauf nicht lesbar: {e}"}
            print(json.dumps(liste, ensure_ascii=False))
            return 0 if liste.get("ok") else 1
        if args.projekte_laut:
            modul.projekt_stumm_schalten(None, None)
            print("Gesprächsmodus: alle Projekte wieder laut.")
            return 0
        if args.projekt_stumm:
            name, frist_text = args.projekt_stumm
            if not frist_text or frist_text.strip("0123456789"):
                log.error("Frist %s ist keine Zahl", frist_text)
                return 1
            frist = int(frist_text)
        else:
            name, frist = args.projekt_laut, None
        if not name.strip():
            log.error("Kein Projekt angegeben")
            return 1
        modul.projekt_stumm_schalten(name, frist)
    except OSError as e:
        log.error("Projekte nicht schreibbar: %s", e)
        return 1
    satz = modul.projekt_satz(" ".join(name.split()), frist)
    modul.protokollieren(satz)
    print(satz)
    return 0


def _solo_befehl(modul, args) -> int:
    """--projekt-solo NAME [FRIST], --projekt-solo-aus NAME und --solo-aus für projekte_befehl.
    Ohne FRIST gilt die laufende Frist (solo_dazu im Hook-Skript)."""
    try:
        if args.solo_aus:
            modul.solo_beenden()
            bis, namen = None, []
        elif args.projekt_solo:
            name, *rest = args.projekt_solo
            if len(rest) > 1 or (rest and (not rest[0] or rest[0].strip("0123456789"))):
                log.error("Frist %s ist keine Zahl", " ".join(rest))
                return 1
            if not name.strip():
                log.error("Kein Projekt angegeben")
                return 1
            bis, namen = modul.solo_dazu(name, int(rest[0]) if rest else None)
        else:
            if not args.projekt_solo_aus.strip():
                log.error("Kein Projekt angegeben")
                return 1
            bis, namen = modul.solo_heraus(args.projekt_solo_aus)
    except OSError as e:
        log.error("Solo nicht schreibbar: %s", e)
        return 1
    satz = modul.solo_satz(bis, namen)
    modul.protokollieren(satz)
    print(satz)
    return 0


def letzte_schreiben(daten: bytes) -> None:
    """Ton der letzten eigenen Ausgabe nach LETZTE_PCM, auch abgebrochen; ohne Ton nichts. Nur
    für den eigenen Benutzer lesbar, ~/.cache ist unter macOS sonst für alle offen."""
    if not daten:
        return
    neu = LETZTE_PCM.with_name(f"{LETZTE_PCM.name}.{os.getpid()}")
    try:
        LETZTE_PCM.parent.mkdir(parents=True, exist_ok=True)
        with open(neu, "wb", opener=lambda p, f: os.open(p, f, 0o600)) as datei:
            datei.write(daten)
        os.replace(neu, LETZTE_PCM)
    except OSError as e:
        log.warning("Letzte Ausgabe nicht gespeichert: %s", e)


def _haengenden_beenden(inhalt: str) -> None:
    """Wie SPERRE_PY im Hook-Skript: Hält ein Player mit PID die Sperre länger als SPERRE_ALTER,
    hängt er (etwa eine abgerissene Verbindung), und er wird beendet. inhalt ist der Inhalt der
    Sperrdatei. SPERRE_HALTER ist keine PID, den Dienst beendet das nie."""
    try:
        pid, seit = inhalt.split()[:2]
        if int(pid) > 0 and time.time() - float(seit) > SPERRE_ALTER:
            os.kill(int(pid), signal.SIGTERM)
    except (OSError, ValueError):
        pass


def _fremden_player_beenden(inhalt: str) -> int | None:
    """Für die Pause bei belegtem Mikrofon: den Player beenden, der die Sperre hält, gleich wie
    lange schon (wie STOPP_PY im Hook-Skript, aber nur eine PID über 0 und nicht die eigene;
    os.kill mit 0 träfe die eigene Prozessgruppe). Gibt die PID zurück, wenn ein Signal ging."""
    try:
        pid = int(inhalt.split()[0])
    except (IndexError, ValueError):
        return None  # SPERRE_HALTER oder leer
    if pid <= 0 or pid == os.getpid():
        return None
    try:
        os.kill(pid, signal.SIGTERM)
    except OSError:
        return None
    return pid


class Geraetesperre:
    """SPERRE neben LETZTE_PCM, wie der Dienst sie hält: eine offene Datei für alle Halter im
    Dienst (der Auftrag, der gerade spielt, und die Pause bei belegtem Mikrofon). flock gilt je
    offener Datei, eine zweite Öffnung im selben Prozess bekäme die Sperre nicht, solange die
    erste sie hält. Mit zwei Dateien entstünde beim Übergang vom Auftrag zur Pause eine Lücke,
    in der ein wartender Player sie nimmt. Geschlossen wird erst, wenn kein Halter übrig ist."""

    def __init__(self):
        self._lock = threading.Lock()
        self._datei = None
        self._spielt = False  # SPERRE_SPIELT steht schon in der Datei
        self.halter: set[str] = set()

    def nehmen(self, halter: str) -> tuple[bool | None, str]:
        """Ein Versuch ohne Warten. (True, ""): gehalten, auch wenn der Dienst sie schon hielt.
        (False, inhalt): ein anderer Prozess hält sie; inhalt ist der Inhalt der Datei (PID und
        Zeit). (None, fehler): Die Sperrdatei ist nicht nutzbar."""
        with self._lock:
            if self._datei is not None:
                self.halter.add(halter)
                return True, ""
            pfad = LETZTE_PCM.with_name(SPERRE)
            try:
                pfad.parent.mkdir(parents=True, exist_ok=True)
                datei = open(pfad, "a+", encoding="utf-8")
            except OSError as e:
                return None, str(e)
            try:
                if not sperre.versuchen(datei):
                    datei.seek(0)
                    inhalt = datei.read()
                    datei.close()
                    return False, inhalt
                datei.seek(0)
                datei.truncate()
                datei.write(f"{SPERRE_HALTER} {int(time.time())} {os.getpid()}")
                datei.flush()
            except OSError as e:
                datei.close()
                return None, str(e)
            self._datei = datei
            self._spielt = False
            self.halter.add(halter)
            return True, ""

    def spielt(self) -> None:
        """SPERRE_SPIELT einmal hinter den Inhalt der Sperrdatei, solange der Dienst sie hält
        (die Datei ist zum Anhängen geöffnet). Ein Fehler beim Schreiben ändert nur, wann die
        Wache dämpft."""
        with self._lock:
            if self._datei is None or self._spielt:
                return
            try:
                self._datei.write(f" {SPERRE_SPIELT}")
                self._datei.flush()
            except OSError as e:
                log.info("Sperrdatei nicht ergänzt: %s", e)
            self._spielt = True

    def freigeben(self, halter: str) -> None:
        with self._lock:
            self.halter.discard(halter)
            if not self.halter and self._datei is not None:
                self._datei.close()
                self._datei = None


def _pcm_senden(conn: socket.socket, audio: np.ndarray) -> bool:
    try:
        conn.sendall(pcm(audio))
        return True
    except OSError as e:
        log.info("Aufrufer nimmt keinen Ton mehr an (%s), Auftrag endet", e)
        return False


# --- Aufrufer --------------------------------------------------------------------------

def _zeile_lesen(conn: socket.socket) -> str:
    daten = b""
    while not daten.endswith(b"\n"):
        teil = conn.recv(65536)
        if not teil:
            break
        daten += teil
        if len(daten) > MAX_ANFRAGE:
            raise ValueError("Anfrage zu groß")
    return daten.decode("utf-8")


def _erreichbar(pfad: Path) -> bool:
    """Lauscht der Dienst? Unter Windows erst, wenn er auch das Token annimmt: Eine
    liegengebliebene Adressdatei kann auf einen Port zeigen, den inzwischen ein anderer Prozess
    belegt."""
    if WINDOWS:
        try:
            return bool(senden({"cmd": "status"}, timeout=1.0).get("ok"))
        except (OSError, ValueError):
            return False
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(1.0)
            s.connect(str(pfad))
        return True
    except OSError:
        return False


def ende_abwarten(pfad: Path, frist: float = BEENDEN_WARTEN) -> bool:
    """Nach "beenden": warten, bis der Dienst seine Sperre freigibt; True, sobald sie frei ist."""
    return stillstand.sperre_frei(pfad, frist)


def beenden(pfad: Path) -> int:
    """--beenden: den Dienst bitten, und wenn er nicht antwortet oder nicht endet, hart beenden.
    Auch ohne Socket: Ein Dienst vor dieser Fassung entfernte ihn beim Ende und konnte danach mit
    der Sperre hängen bleiben. Unter Windows bleibt es bei der Bitte."""
    antwort: dict = {}
    if _erreichbar(pfad):
        try:
            antwort = senden({"cmd": "beenden"}, BEENDEN_ANTWORT)
        except (OSError, ValueError) as e:
            log.warning("Dienst antwortet nicht auf beenden: %s", e or type(e).__name__)
    elif WINDOWS or ende_abwarten(pfad, 0.0):
        return 0
    if antwort.get("ok") and ende_abwarten(pfad):
        return 0
    if WINDOWS:
        log.error("Dienst nach %g s noch nicht beendet", BEENDEN_WARTEN)
        return 1
    # Ins Protokoll des Dienstes, denn nach SIGKILL schreibt er selbst nichts mehr
    try:
        with open(DEFAULT_LOG, "a", encoding="utf-8") as datei:
            datei.write(f"{time.strftime('%H:%M:%S')} Dienst {pfad} endet nicht auf beenden, "
                        "SIGTERM und notfalls SIGKILL, von "
                        f"{stillstand.absender(os.getpid())}\n")
    except OSError as e:
        log.warning("Hartes Ende nicht protokolliert: %s", e)
    return 0 if stillstand.hart_beenden(pfad) else 1


def senden(anfrage: dict, timeout: float | None = 10.0) -> dict:
    with verbinden(timeout) as s:
        s.sendall(_anfrage_zeile(anfrage))
        return json.loads(_zeile_lesen(s) or "{}")


def empfangen(anfrage: dict, ausgabe, gezaehlt: list | None = None,
              kopfzeile: dict | None = None) -> int:
    """Auftrag mit liefern senden und den Ton nach ausgabe schreiben, bis der Dienst die
    Verbindung schliesst. Gedacht fuer einen Aufruf ueber ssh, dessen stdout ein Player auf
    einem anderen Geraet liest. gezaehlt bekommt die Bytes Ton angehängt, die ankamen: Null
    heißt, der Dienst hat den Auftrag ohne Ton beendet (gestoppt, Projekt stumm). kopfzeile
    bekommt die Felder der Kopfzeile."""
    with verbinden(None) as s:
        s.sendall(_anfrage_zeile({**anfrage, "liefern": True}))
        # Kopfzeile von Hand lesen: _zeile_lesen liest in grossen Stuecken und verschluckte
        # sonst den Anfang des Tons, der direkt hinter dem Zeilenende folgt
        puffer = b""
        while b"\n" not in puffer:
            teil = s.recv(65536)
            if not teil:
                break
            puffer += teil
        kopf, _, ton = puffer.partition(b"\n")
        antwort = json.loads(kopf or b"{}")
        if not antwort.get("ok"):
            log.error("%s", antwort.get("fehler", "unbekannter Fehler"))
            return 1
        if kopfzeile is not None:
            kopfzeile.update(antwort)
        try:
            # Was hinter der Kopfzeile schon mitkam, zuerst; dann lesen bis zum Ende. Meist
            # kommt die Kopfzeile allein, der erste Ton erst Sekunden spaeter
            if ton:
                ausgabe.write(ton)
                ausgabe.flush()
                if gezaehlt is not None:
                    gezaehlt.append(len(ton))
            while teil := s.recv(65536):
                ausgabe.write(teil)
                ausgabe.flush()
                if gezaehlt is not None:
                    gezaehlt.append(len(teil))
        except BrokenPipeError:
            # Der Player wurde beendet, etwa durch einen Stopp; der Dienst merkt es am
            # geschlossenen Socket und bricht den Auftrag ab. stdout auf /dev/null: Sonst
            # leert Python es beim Beenden erneut, meldet "Exception ignored" und endet mit
            # Exit 120 (Rezept aus der Python-Doku zu SIGPIPE)
            try:
                os.dup2(os.open(os.devnull, os.O_WRONLY), ausgabe.fileno())
            except (OSError, ValueError):  # ausgabe ohne Deskriptor, etwa in Tests
                pass
            return 0
    return 0


def ganz_holen(anfrage: dict) -> bytes | None:
    """Den ganzen Ton eines Auftrags wie mit --liefern; None mit Meldung, wenn keiner kam oder
    wenn er mitten im Text abbrach. Ein Dienst, der vor dem Update startete, sendet SCHLUSS nicht
    und sagt das in der Kopfzeile; dann gilt wie früher das Ende der Verbindung."""
    puffer, kopf = io.BytesIO(), {}
    if empfangen({**anfrage, "schluss": True}, puffer, kopfzeile=kopf) != 0:
        return None
    ton = puffer.getvalue()
    if kopf.get("schluss"):
        if not ton.endswith(SCHLUSS):
            log.error("Ton unvollständig: Der Auftrag wurde gestoppt oder scheiterte, siehe %s",
                      DEFAULT_LOG)
            return None
        ton = ton[:-len(SCHLUSS)]
    if not ton:
        log.error("Kein Ton geliefert")
        return None
    return ton


def datei_schreiben(anfrage: dict) -> Path | None:
    """Ton wie mit --liefern holen und als MP3 (über soundfile) in DATEI_ORDNER ablegen, kann
    libsndfile kein MP3, als WAV.
    Gedacht für Oberflächen, die eine Audiodatei in der Antwort abspielen, etwa auf dem
    Handy. Dateien älter als DATEI_ALTER löscht dieser Aufruf; None, wenn kein oder nicht der
    ganze Ton kam."""
    pcm = ganz_holen(anfrage)
    if pcm is None:
        return None
    DATEI_ORDNER.mkdir(parents=True, exist_ok=True)
    try:
        DATEI_ORDNER.chmod(0o700)  # die Dateien enthalten Claudes Antworten
    except OSError as e:
        log.warning("Rechte von %s nicht gesetzt: %s", DATEI_ORDNER, e)
    grenze = time.time() - DATEI_ALTER
    for alt in DATEI_ORDNER.glob("sprechen-*"):
        try:
            if alt.stat().st_mtime < grenze:
                alt.unlink(missing_ok=True)
        except FileNotFoundError:
            pass  # ein zweiter Aufruf war schneller
    name = f"sprechen-{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}"
    ziel = DATEI_ORDNER / f"{name}.mp3"
    try:
        # libsndfile im Wheel von soundfile schreibt MP3 (LAME), ffmpeg ist dafür nicht nötig.
        # Stufe 0.6 ergibt bei 24 kHz mono 64 kbit/s (gemessen 29.11.2026)
        import soundfile as sf
        sf.write(str(ziel), np.frombuffer(pcm, dtype="<i2"), qwen.SAMPLE_RATE, format="MP3",
                 subtype="MPEG_LAYER_III", bitrate_mode="CONSTANT", compression_level=0.6)
        return ziel
    # LibsndfileError ist ein RuntimeError (libsndfile ohne MP3), TypeError meldet ein älteres
    # soundfile ohne bitrate_mode, ValueError ein unbekanntes Format, OSError den Datenträger
    except (OSError, RuntimeError, TypeError, ValueError) as e:
        log.warning("Kein MP3 (%s), lege WAV ab", e)
        ziel.unlink(missing_ok=True)  # sonst bliebe ein halbes MP3 liegen
    ziel = ziel.with_suffix(".wav")
    with wave.open(str(ziel), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(qwen.SAMPLE_RATE)
        w.writeframes(pcm)
    return ziel


def protokoll_kuerzen(pfad: Path, grenze: int = PROTOKOLL_GRENZE,
                      alte: int = PROTOKOLL_ALTE) -> None:
    """Ist pfad größer als grenze, wird er zu pfad.1, pfad.1 zu pfad.2 und so fort; was über
    alte hinausgeht, fällt weg. Unter einer Sperre auf pfad.lock mit erneuter Prüfung: Zwei
    Aufrufer zugleich schöben sonst zweimal, und eine Generation ginge verloren; wer die Sperre
    nicht bekommt, überlässt es dem anderen. Ein Prozess, der die alte Datei noch offen hat,
    schreibt in pfad.1 weiter. Unter Windows scheitert das Umbenennen einer offenen Datei; dann
    bleibt sie, und der nächste Aufruf versucht es wieder. Wie protokoll_kuerzen im
    Hook-Skript."""
    try:
        if pfad.stat().st_size <= grenze:
            return
        with open(pfad.with_name(pfad.name + ".lock"), "a") as sperrdatei:
            if not sperre.versuchen(sperrdatei):
                return
            if pfad.stat().st_size <= grenze:
                return
            for n in range(alte, 1, -1):
                aelter = pfad.with_name(f"{pfad.name}.{n - 1}")
                if aelter.exists():
                    os.replace(aelter, pfad.with_name(f"{pfad.name}.{n}"))
            os.replace(pfad, pfad.with_name(f"{pfad.name}.1"))
    except FileNotFoundError:  # noch kein Protokoll
        pass
    except OSError as e:
        log.warning("%s nicht gekürzt: %s", pfad, e)


def _protokoll_abkoppeln() -> None:
    """Nur für den Dienst: Das Protokoll geht über eine Kopie von stderr. sounddevice leitet
    beim Import und bei jedem Neustart von PortAudio (_portaudio_neu) stderr für die Dauer von
    Pa_Initialize nach /dev/null um; Zeilen anderer Threads gingen in dieser Zeit verloren, etwa
    die Zeile Eingang des ersten Auftrags beim Kaltstart (Backlog B15; in einer Probe am
    17.12.2026 9 Zeilen in rund 180 ms). Was Bibliotheken selbst nach stderr schreiben, bleibt
    auf dem alten Weg."""
    try:
        kopie = os.fdopen(os.dup(sys.stderr.fileno()), "w", buffering=1, encoding="utf-8",
                          errors="backslashreplace")
    except (OSError, ValueError, AttributeError):  # stderr ohne Deskriptor
        return
    for handler in logging.getLogger().handlers:
        if isinstance(handler, logging.StreamHandler) and handler.stream is sys.stderr:
            handler.setStream(kopie)


def _begrenzt(aufruf, frist: float) -> bool:
    """aufruf in einem eigenen Thread, höchstens frist Sekunden; False, wenn er dann noch läuft.
    Für Aufrufe, die an einer hängenden Tonausgabe nie zurückkämen."""
    thread = threading.Thread(target=aufruf, daemon=True)
    thread.start()
    thread.join(frist)
    return not thread.is_alive()


def _dienst_prozess(logdatei, nachfolger_leerlauf: float | None = None) -> None:
    """Dienst als eigenen Prozess starten, mit nachfolger_leerlauf als Nachfolger eines hängenden
    mit dessen Leerlaufzeit; ohne geerbte Ein- und Ausgaben des Aufrufers (sonst
    wartet etwa Claude Code auf das Ende der Pipe) und gelöst von dessen Sitzung (ABLOESER_PY).
    OSError, wenn das nicht gelingt. Unter Windows ohne Konsolenfenster, in eigener
    Prozessgruppe, mit UTF-8 und möglichst außerhalb des Job-Objekts des Aufrufers, das den
    Dienst sonst mit dem Hook beendete; erlaubt der Job das nicht, ohne diese Ablösung."""
    befehl = [sys.executable, str(SCRIPT), "--dienst"]
    # Ohne Merkmal und Kennung des Auftrags, der den Dienst startet: Beide gelten je Auftrag
    # (Felder projekt, herkunft und kette). Ohne das Kennzeichen der Sitzung, denn der Dienst
    # spricht für alle
    env = {k: v for k, v in os.environ.items()
           if k not in (PROJEKT_VARIABLE, HERKUNFT_VARIABLE, KETTE_VARIABLE, ZWISCHEN_VARIABLE,
                        GANZ_VARIABLE, SITZUNG_VARIABLE)}
    env["HF_HUB_VERBOSITY"] = "error"
    if nachfolger_leerlauf is not None:
        env[stillstand.NACHFOLGER] = "1"
        befehl += ["--leerlauf", str(nachfolger_leerlauf)]
    if not WINDOWS:
        abloeser = subprocess.Popen([sys.executable, "-ISB", "-c", ABLOESER_PY, *befehl],
                                    stdin=subprocess.DEVNULL, stdout=logdatei, stderr=logdatei,
                                    start_new_session=True, env=env)
        try:
            rc = abloeser.wait(ABLOESER_WARTEN)
        except subprocess.TimeoutExpired:
            abloeser.kill()
            _begrenzt(abloeser.wait, 1.0)
            raise OSError(f"Start nach {ABLOESER_WARTEN:g} s nicht fertig") from None
        if rc != 0:
            raise OSError(f"Start scheiterte mit Exit {rc}, siehe {DEFAULT_LOG}")
        return
    env["PYTHONUTF8"] = "1"
    flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
    try:
        subprocess.Popen(befehl, stdin=subprocess.DEVNULL, stdout=logdatei, stderr=logdatei,
                         creationflags=flags | subprocess.CREATE_BREAKAWAY_FROM_JOB, env=env)
    except PermissionError:  # der Job des Aufrufers erlaubt keine Ablösung
        subprocess.Popen(befehl, stdin=subprocess.DEVNULL, stdout=logdatei, stderr=logdatei,
                         creationflags=flags, env=env)


def _nach_ladefehler_beenden(pfad: Path) -> bool:
    """Ein Dienst, der sein Modell nicht laden konnte, weist jeden Auftrag ab. Er bleibt stehen,
    damit Status, pruefen und App den Grund zeigen; der nächste Auftrag ersetzt ihn, denn die
    Ursache (volle Grafikkarte, Start in einer Sandbox) kann weg sein. True, wenn er endete.
    nur_fehler: Zwei Aufrufe zugleich dürfen nicht den Nachfolger des jeweils anderen beenden."""
    try:
        if senden({"cmd": "status"}, timeout=2.0).get("zustand") != "fehler":
            return False
        if not senden({"cmd": "beenden", "nur_fehler": True}, BEENDEN_ANTWORT).get("ok"):
            return False
    except (OSError, ValueError):
        return False  # hängt oder endet gerade; der Auftrag selbst meldet es
    log.warning("Dienst mit Ladefehler beendet, neuer Versuch")
    return ende_abwarten(pfad)


def dienst_starten(warten: bool = True, gestartet: list | None = None) -> bool:
    """Dienst im Hintergrund starten, falls er nicht läuft; True, sobald er erreichbar ist.
    Ohne warten kehrt der Aufruf gleich nach dem Start zurück (--vorstart). gestartet bekommt
    True angehängt, wenn dieser Aufruf ihn starten musste (Messpunkt der Kette)."""
    pfad = socket_pfad()
    if _erreichbar(pfad) and not _nach_ladefehler_beenden(pfad):
        return True
    if gestartet is not None:
        gestartet.append(True)
    DEFAULT_LOG.parent.mkdir(parents=True, exist_ok=True)
    # Nur hier: Allein der Dienst schreibt dorthin, und er hält seine Datei bis zum Ende
    protokoll_kuerzen(DEFAULT_LOG)
    with open(DEFAULT_LOG, "a", encoding="utf-8") as logdatei:
        _dienst_prozess(logdatei)
    if not warten:
        return True
    frist = time.monotonic() + START_WARTEN
    while time.monotonic() < frist:
        if _erreichbar(pfad):
            return True
        time.sleep(0.2)
    return False


def _fremder_player() -> bool:
    """Ob gerade ein Player die Sperre dieses Geräts hält und nicht der Dienst: die Antwort eines
    anderen Rechners oder „Nochmal“. Der Dienst selbst steht als SPERRE_HALTER darin, auch in der
    Pause bei belegtem Mikrofon, in der nichts klingt; ein Player mit seiner PID."""
    try:
        with open(LETZTE_PCM.with_name(SPERRE), encoding="utf-8") as datei:
            if sperre.versuchen(datei):
                return False  # frei; das Schließen gibt sie zurück
            return datei.read().split()[:1] not in ([], [SPERRE_HALTER])
    except OSError:
        return False  # ohne Sperrdatei hat hier noch nie ein Player gespielt


def pause_befehl(aktion: str, als_json: bool = False) -> int:
    """--pause, --weiter, --pause-umschalten: schalten und das Ergebnis als Satz ausgeben. Exit 1,
    wenn die Pause nicht begann, obwohl sie sollte, oder der Dienst nicht antwortet. als_json gibt
    statt des Satzes pause, grund (wie im Protokoll) und fehler aus, bei gleichem Exit: Die
    Mac-App trennt so „nichts zu pausieren“ von einem Fehler. pause ist null, wenn der Dienst es
    nicht sagte."""
    def ende(rc: int, satz: str, pause: bool | None = None, grund: str = "") -> int:
        if rc:
            log.error("%s", satz)
        if als_json:
            print(json.dumps({"pause": pause, "grund": grund, "fehler": satz if rc else ""},
                             ensure_ascii=False))
        elif not rc:
            print(satz)
        return rc

    antwort = {"ok": True, "pause": False, "grund": "schon" if aktion == "aus" else "leer"}
    if _erreichbar(socket_pfad()):
        try:
            antwort = senden({"cmd": "pause", "aktion": aktion})
        except (OSError, ValueError) as e:
            return ende(1, f"Dienst antwortet nicht: {str(e) or type(e).__name__}")
    if not antwort.get("ok"):
        fehler = str(antwort.get("fehler") or "unbekannter Fehler")
        if fehler.startswith("Unbekannter Befehl"):
            fehler = ("Der laufende Dienst kennt die Pause noch nicht, sprechen.sh --beenden "
                      "startet ihn neu")
        return ende(1, fehler)
    pause, grund = bool(antwort.get("pause")), str(antwort.get("grund") or "")
    # Der Dienst kennt nur seine eigenen Aufträge
    if grund == "leer" and not WINDOWS and _fremder_player():
        grund = "fremd"
    if grund == "leer":
        return ende(1, "Gerade klingt und wartet nichts, das sich anhalten ließe", pause, grund)
    if grund == "fremd":
        return ende(1, "Hier spielt gerade ein anderer Rechner oder „Nochmal“, das hält die Pause "
                       "nicht an", pause, grund)
    if pause:
        return ende(0, f"Angehalten. Nach {HAND_HOECHSTENS / 60:g} Minuten endet die Pause von "
                       "selbst, wartende Antworten gelten dann als verpasst.", pause, grund)
    return ende(0, "Es ist nichts angehalten." if grund == "schon" else "Es geht weiter.",
                pause, grund)


def main() -> int:
    parser = argparse.ArgumentParser(description="Qwen3-TTS-Sprechdienst: Text sofort sprechen")
    parser.add_argument("text", nargs="?", help="zu sprechender Text; fehlt er oder ist er -, "
                                                "kommt er von stdin")
    parser.add_argument("-v", "--stimme", default=qwen.DEFAULT_VOICE,
                        help=f"Stimme aus stimmen/ oder {qwen.EIGENE_STIMMEN} "
                             f"(Standard: {qwen.DEFAULT_VOICE})")
    parser.add_argument("-t", "--tempo", type=float, default=DEFAULT_TEMPO,
                        help=f"Sprechtempo 0.5 bis 2.0 (Standard: {DEFAULT_TEMPO})")
    # Ohne Kurzform: -l heisst in vorlesen.sh --liste
    parser.add_argument("--lauter", type=float, default=0.0, metavar="DB",
                        help=f"Stimme um 0 bis {MAX_LAUTER:g} dB lauter, mit Limiter "
                             "(Standard: 0; gegen Musik im Hintergrund etwa 8)")
    parser.add_argument("--mit-atem", action="store_true", help="Atemgeräusche nicht absenken")
    parser.add_argument("--warten", action="store_true",
                        help="erst zurückkehren, wenn der Text gesprochen ist, und Zeiten zeigen")
    parser.add_argument("--liefern", action="store_true",
                        help="Ton nicht abspielen, sondern als 16-Bit-PCM (24 kHz, mono) nach "
                             "stdout schreiben, etwa für einen Player auf einem anderen Gerät")
    parser.add_argument("--datei", action="store_true",
                        help="Ton nicht abspielen, sondern als MP3 (sonst als WAV) unter "
                             f"{DATEI_ORDNER} ablegen und den Pfad ausgeben")
    gruppe = parser.add_mutually_exclusive_group()
    gruppe.add_argument("--stopp", action="store_true", help="Ausgabe abbrechen, Warteschlange leeren")
    gruppe.add_argument("--status", action="store_true", help="Zustand des Dienstes zeigen")
    gruppe.add_argument("--pause", action="store_true",
                        help="anhalten, was hier klingt und wartet; sie endet nach "
                             f"{HAND_HOECHSTENS / 60:g} Minuten")
    gruppe.add_argument("--weiter", action="store_true",
                        help="nach --pause mit dem angefangenen Satz weitersprechen")
    gruppe.add_argument("--pause-umschalten", action="store_true",
                        help="--pause oder --weiter, je nachdem, was gerade gilt")
    gruppe.add_argument("--beenden", action="store_true", help="Dienst beenden")
    gruppe.add_argument("--vorstart", action="store_true",
                        help="Dienst starten, falls er nicht läuft, und sofort zurückkehren; "
                             "das Modell lädt, während der Aufrufer weiterarbeitet")
    gruppe.add_argument("--dienst", action="store_true", help=argparse.SUPPRESS)
    # Projekte auf Zeit stumm, für das Hook-Skript eines Geräts mit SPRECHEN_ENTFERNT
    gruppe.add_argument("--projekte", action="store_true",
                        help="Projekte der letzten 24 Stunden und stumme Projekte als JSON")
    gruppe.add_argument("--projekt-stumm", nargs=2, metavar=("NAME", "FRIST"),
                        help="Projekt stumm bis FRIST (Sekunden seit 1970)")
    gruppe.add_argument("--projekt-laut", metavar="NAME", help="Projekt wieder laut")
    gruppe.add_argument("--projekte-laut", action="store_true", help="alle Projekte wieder laut")
    gruppe.add_argument("--projekt-solo", nargs="+", metavar="NAME [FRIST]",
                        help="Projekt ins Solo, mit FRIST (Sekunden seit 1970) für alle, sonst "
                             "mit der laufenden Frist")
    gruppe.add_argument("--projekt-solo-aus", metavar="NAME", help="Projekt aus dem Solo")
    gruppe.add_argument("--solo-aus", action="store_true", help="Solo beenden")
    parser.add_argument("--quelle", default="",
                        help="Kennung des Aufrufers, etwa eine Sitzung; --stopp mit --quelle "
                             "bricht nur deren Aufträge ab")
    parser.add_argument("--sonst-aktuell", action="store_true",
                        help="mit --stopp --quelle: hat die Quelle nichts laufen, den laufenden "
                             "Auftrag einer anderen Quelle abbrechen; gibt aus, was getroffen "
                             "wurde (eigene, aktuell, nichts)")
    parser.add_argument("--ansage", default="",
                        help="mit --quelle: Satz, der vorangestellt wird, wenn zuletzt eine "
                             "andere Quelle sprach, etwa \"Aus Projekt X.\"")
    parser.add_argument("--vorrang", action="store_true",
                        help="vor die wartenden Aufträge anderer Quellen einreihen (für Rückfragen "
                             "und Freigaben); eine laufende Antwort redet vorher aus. Nach "
                             "claude_sprechen.py ausreden aus hält sie nach dem laufenden Satz "
                             "an, wenn der Dienst sie selbst spielt, und der Rest folgt danach")
    parser.add_argument("--markiert", action="store_true",
                        help="Text, den du in einem anderen Programm markiert hast: klingt sofort, "
                             "auch bei Stumm und ohne Kopfhörer; was gerade klingt, endet, "
                             "Rückfragen folgen danach. Zeilenumbrüche fügt der Aufruf zusammen, "
                             "Webadressen lässt er weg. Derselbe Text noch einmal beendet das "
                             "Vorlesen. Gibt aus, was geschah (angenommen, beendet). Mit --stopp: "
                             "nur diesen Text beenden (beendet, nichts)")
    parser.add_argument("--abloesen", type=int, default=0, metavar="MS",
                        help="mit --quelle: Aufträge mit Vorrang dieser Quelle beenden, die vor "
                             "MS (Epoch-Millisekunden, etwa der Start des Hooks) entstanden; "
                             "eine Rückfrage ist erledigt, wenn die Sitzung weitergeht")
    parser.add_argument("--subagent", action="store_true",
                        help="Freigabe eines Subagenten: --abloesen ohne --subagent beendet sie "
                             "nicht, denn der Subagent kann noch warten")
    parser.add_argument("--zwischen", type=int, default=0, metavar="MS",
                        help="mit --quelle: Zwischensatz, der um MS (Epoch-Millisekunden) "
                             "entstand; er entfällt, solange er nicht klingt, sobald die Quelle "
                             f"weiter ist, und nach {ZWISCHEN_HOECHSTENS} s")
    parser.add_argument("--bis-ergebnis", default="", metavar="ID",
                        help="mit --transkript: den Auftrag beenden, sobald dort das Ergebnis des "
                             "Werkzeugaufrufs ID steht, etwa die Antwort auf eine Rückfrage; "
                             "nicht mit --liefern und --datei")
    parser.add_argument("--kennung-aus", default="", metavar="DATEI",
                        help="statt --bis-ergebnis: ID steht in DATEI, auch erst später, während "
                             "der Auftrag schon klingt")
    parser.add_argument("--transkript", default="", metavar="DATEI",
                        help="Transkript der Sitzung für --bis-ergebnis und --kennung-aus")
    parser.add_argument("--nur-erfolg", action="store_true",
                        help="mit --bis-ergebnis: ein Ergebnis mit Fehler beendet den Auftrag "
                             "nicht")
    parser.add_argument("--ergebnis-ab", type=int, default=0, metavar="MS",
                        help="mit --bis-ergebnis: nur ein Ergebnis ab MS (Epoch-Millisekunden) "
                             "beendet den Auftrag, etwa ab dem Start des Hooks; eines mit Fehler "
                             f"schon ab {ABLEHNUNG_VORLAUF} s davor")
    parser.add_argument("--verlauf-kennung", default="", metavar="ID",
                        help="Eintrag im Verlauf des Hook-Skripts, den der Dienst als verpasst "
                             "vermerkt, wenn der Auftrag in einer Pause verfällt")
    parser.add_argument("--fest", default="", metavar="TEIL",
                        help="fester Teil des Textes, etwa der Anfang einer Freigabe: Der Dienst "
                             "spielt ihn aus dem Vorrat, sobald er einmal gerechnet ist")
    parser.add_argument("--json", action="store_true",
                        help="mit --pause, --weiter und --pause-umschalten: das Ergebnis als "
                             "JSON (pause, grund, fehler), für die Mac-App")
    parser.add_argument("--leerlauf", type=float, default=None, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.json and not (args.pause or args.weiter or args.pause_umschalten):
        parser.error("--json geht nur mit --pause, --weiter und --pause-umschalten")
    if args.markiert and (args.liefern or args.datei or args.warten or args.vorrang
                          or args.zwischen or args.abloesen or args.fest):
        parser.error("--markiert geht nicht zusammen mit --liefern, --datei, --warten, "
                     "--vorrang, --zwischen, --abloesen und --fest")
    if args.markiert and args.stopp and (args.quelle or args.sonst_aktuell):
        parser.error("--stopp --markiert geht nicht zusammen mit --quelle und --sonst-aktuell")

    logging.basicConfig(stream=sys.stderr, level=logging.WARNING,
                        format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    log.setLevel(logging.INFO)

    if args.dienst:
        _protokoll_abkoppeln()
        leerlauf = args.leerlauf if args.leerlauf is not None else leerlauf_vorgabe()
        nachfolger = os.environ.pop(stillstand.NACHFOLGER, "") == "1"
        rc = Dienst(socket_pfad(), leerlauf).laufen(nachfolger)
        # sounddevice beendet PortAudio erst beim Verlassen des Interpreters; hängt es dort, bliebe
        # der Prozess ohne Socket und Sperre stehen
        rest = threading.Timer(BEENDEN_REST, os._exit, (rc,))
        rest.daemon = True
        rest.start()
        return rc

    if (args.projekte or args.projekt_stumm or args.projekt_laut is not None or args.projekte_laut
            or args.projekt_solo or args.projekt_solo_aus is not None or args.solo_aus):
        return projekte_befehl(args)

    if args.vorstart:
        # Für den Hook, der den Dienst startet, während Claude noch schreibt: Ein Auftrag kommt
        # erst mit der Antwort, und ohne Auftrag endet der Dienst nach dem Leerlauf
        try:
            dienst_starten(warten=False)
        except OSError as e:
            log.error("Dienst nicht startbar: %s", e)
            return 1
        return 0

    if args.beenden:
        return beenden(socket_pfad())

    if args.pause or args.weiter or args.pause_umschalten:
        return pause_befehl("an" if args.pause else "aus" if args.weiter else "um", args.json)

    if args.stopp or args.status:
        sonst = args.stopp and args.sonst_aktuell
        if not _erreichbar(socket_pfad()):
            if args.status:
                print(json.dumps({"ok": True, "zustand": "aus"}))
            elif sonst or args.markiert:
                print("nichts")
            return 0
        anfrage = {"cmd": "stopp" if args.stopp else "status", "quelle": args.quelle}
        if sonst:
            anfrage["sonst_aktuell"] = True
        if args.stopp and args.markiert:
            anfrage.update({"quelle": MARKIERT_QUELLE, "markiert": True})
        try:
            antwort = senden(anfrage)
        except (OSError, ValueError) as e:
            log.error("Dienst antwortet nicht: %s", e or type(e).__name__)
            return 1
        if args.status:
            print(json.dumps(antwort, ensure_ascii=False, indent=2))
        elif sonst:
            # Ein Dienst, der vor dem Update startete, kennt das Feld nicht
            print(antwort.get("getroffen", "unbekannt"))
        elif args.markiert:
            print(antwort.get("markiert", "nichts"))
        return 0 if antwort.get("ok") else 1

    if args.liefern + args.warten + args.datei > 1:
        log.error("--warten, --liefern und --datei schließen sich aus")
        return 1
    if (args.bis_ergebnis or args.kennung_aus or args.transkript or args.nur_erfolg
            or args.ergebnis_ab):
        # Sonst bliebe die Beobachtung still aus, und der Aufrufer merkte es nicht
        if args.bis_ergebnis and args.kennung_aus:
            log.error("--bis-ergebnis und --kennung-aus schließen sich aus")
            return 1
        if not ((args.bis_ergebnis or args.kennung_aus) and args.transkript):
            log.error("--bis-ergebnis (oder --kennung-aus) und --transkript gehen nur zusammen; "
                      "--nur-erfolg und --ergebnis-ab brauchen beide")
            return 1
        if args.liefern or args.datei:
            log.error("--bis-ergebnis geht nicht mit --liefern oder --datei")
            return 1
    if not 0.5 <= args.tempo <= 2.0:
        log.error("Tempo %s liegt nicht zwischen 0.5 und 2.0", args.tempo)
        return 1
    if not 0.0 <= args.lauter <= MAX_LAUTER:
        log.error("Lauter %s liegt nicht zwischen 0 und %g dB", args.lauter, MAX_LAUTER)
        return 1
    if args.stimme not in stimmen():
        log.error("Unbekannte Stimme: %s (vorhanden: %s)", args.stimme, ", ".join(stimmen()))
        return 1
    text = sys.stdin.read() if args.text in (None, "-") else args.text
    if args.markiert:
        if len(text) > MARKIERT_HOECHSTENS:
            log.error("Der Text ist zu lang (%d Zeichen, höchstens %d)", len(text),
                      MARKIERT_HOECHSTENS)
            return 1
        # Ein Fehler hier endet mit 1 und seinem Grund, statt den Text unbearbeitet zu sprechen
        import pdf_zu_text
        text = pdf_zu_text.markierten_text_aufbereiten(text)
    if not text.strip():
        log.error("Kein Text")
        return 1
    zwischen = args.zwischen
    if args.liefern and not zwischen and re.fullmatch(r"[0-9]{1,15}",
                                                      os.environ.get(ZWISCHEN_VARIABLE, "")):
        zwischen = int(os.environ[ZWISCHEN_VARIABLE])
    # Merkmal einer fertigen Antwort (nur der Stop-Zweig des Hook-Skripts setzt es, über ssh als
    # env davor). Ist ihr Projekt stumm, nimmt der Aufruf sie gar nicht erst an, noch vor dem
    # Start des Dienstes; der Aufrufer vermerkt es mit STUMM_PROJEKT_RC im Verlauf
    projekt = " ".join(os.environ.get(PROJEKT_VARIABLE, "").split())
    if args.markiert:
        projekt = ""  # keine Antwort einer Sitzung: Stumme Projekte und Solo gelten nicht
    if projekt and not args.datei and _projekt_stumm(projekt):
        log.info("Projekt %s ist stumm, Auftrag nicht angenommen", projekt)
        if args.liefern:
            fremden_auftrag_merken(text, args.stimme, args.quelle, args.ansage, projekt,
                                   STILL_PROJEKT, zwischen > 0)
        return STUMM_PROJEKT_RC
    # Projekt jeder Ansage einer Sitzung, für Solo (sprechen_lassen im Hook-Skript, über ssh als
    # env davor). Ein Hook ohne Solo schickt nur das Merkmal oben; dann gilt es, und die Antwort
    # endet mit STUMM_PROJEKT_RC, den er kennt
    mit_herkunft = "" if args.markiert else " ".join(
        os.environ.get(HERKUNFT_VARIABLE, "").split())
    herkunft = mit_herkunft or projekt
    solo_rc = SOLO_RC if mit_herkunft else STUMM_PROJEKT_RC
    if herkunft and not args.datei and _solo_schweigt(herkunft):
        log.info("Projekt %s ist nicht im Solo, Auftrag nicht angenommen", herkunft)
        if args.liefern:
            fremden_auftrag_merken(text, args.stimme, args.quelle, args.ansage, herkunft,
                                   STILL_SOLO, zwischen > 0)
        return solo_rc
    neu_gestartet: list = []
    try:
        gestartet = dienst_starten(gestartet=neu_gestartet)
    except OSError as e:
        log.error("Dienst nicht startbar: %s", e)
        return 1
    if not gestartet:
        log.error("Dienst nicht erreichbar, siehe %s", DEFAULT_LOG)
        return 1
    anfrage = {"cmd": "sprich", "text": text, "stimme": args.stimme, "tempo": args.tempo,
               "lauter": args.lauter, "quelle": args.quelle, "ansage": args.ansage,
               "mit_atem": args.mit_atem}
    # Kennung des Hook-Skripts für die Messpunkte der Kette; der Dienst prüft sie selbst
    kette = os.environ.get(KETTE_VARIABLE, "").strip()
    if kette:
        anfrage["kette"] = kette
        anfrage["kette_dienst_gestartet"] = bool(neu_gestartet)
        anfrage["kette_senden_ms"] = _ms_epoch()
    if args.vorrang:
        anfrage["vorrang"] = True
    if args.markiert:
        anfrage["markiert"] = True
    if args.abloesen > 0 and args.quelle:
        anfrage["abloesen"] = args.abloesen
    if args.subagent:
        anfrage["subagent"] = True
    if args.verlauf_kennung:
        anfrage["verlauf_kennung"] = args.verlauf_kennung
    if zwischen > 0 and args.quelle:
        anfrage["zwischen"] = zwischen
    if args.transkript:
        if args.kennung_aus:
            anfrage["kennung_datei"] = os.path.abspath(args.kennung_aus)
        else:
            anfrage["ergebnis_id"] = args.bis_ergebnis
        anfrage["ergebnis_datei"] = os.path.abspath(args.transkript)
        anfrage["nur_erfolg"] = args.nur_erfolg
        anfrage["ergebnis_ab"] = max(0, args.ergebnis_ab)
    if args.fest.strip():
        anfrage["fest"] = args.fest
    if projekt and not args.datei:
        anfrage["projekt"] = projekt
    if herkunft and not args.datei:
        anfrage["herkunft"] = herkunft
    if args.liefern:
        kennung = fremden_auftrag_merken(text, args.stimme, args.quelle, args.ansage, herkunft,
                                         zwischen=zwischen > 0)
        gezaehlt: list = []
        beginn = time.monotonic()
        try:
            if os.environ.get(GANZ_VARIABLE) == "1":
                ton = ganz_holen(anfrage)
                if ton is None:
                    return 1
                sys.stdout.buffer.write(ton)
                sys.stdout.buffer.flush()
                return 0
            rc = empfangen(anfrage, sys.stdout.buffer, gezaehlt)
        except (OSError, ValueError) as e:
            log.error("Dienst antwortet nicht: %s", e)
            return 1
        # Ohne Ton, und das Projekt ist jetzt stumm oder nicht im Solo: Der Dienst hat den
        # wartenden Auftrag bei der Übernahme verworfen (_projekt_still). Der Aufrufer vermerkt
        # es wie oben
        if rc == 0 and projekt and not sum(gezaehlt) and _projekt_stumm(projekt):
            log.info("Projekt %s ist stumm, Auftrag in der Warteschlange verworfen", projekt)
            _fremd_still_vermerken(kennung)
            return STUMM_PROJEKT_RC
        if rc == 0 and herkunft and not sum(gezaehlt) and _solo_schweigt(herkunft):
            log.info("Projekt %s ist nicht im Solo, Auftrag in der Warteschlange verworfen",
                     herkunft)
            _fremd_still_vermerken(kennung, STILL_SOLO)
            return solo_rc
        if (rc == 0 and not sum(gezaehlt)
                and time.monotonic() - beginn >= _lieferfrist(text.strip())):
            # So lange wartet eine Lieferung ohne einen Ton nur in einer Pause (_lieferfrist)
            log.info("Auftrag in einer Pause des Dienstes verfallen")
            _fremd_still_vermerken(kennung, STILL_PAUSE)
            return PAUSE_RC
        return rc
    if args.datei:
        try:
            pfad = datei_schreiben(anfrage)
        except (OSError, ValueError) as e:
            log.error("Datei nicht erzeugt: %s", e)
            return 1
        if pfad is None:
            return 1
        print(pfad)
        return 0
    try:
        antwort = senden({**anfrage, "warten": args.warten},
                         timeout=None if args.warten else 10.0)
    except OSError as e:
        log.error("Dienst antwortet nicht: %s", e)
        return 1
    if not antwort.get("ok"):
        log.error("%s", antwort.get("fehler", "unbekannter Fehler"))
        return 1
    if args.markiert:
        if antwort.get("markiert") not in ("angenommen", "beendet"):
            log.error("Der laufende Dienst ist älter als dieser Stand und stellt den Text nur "
                      "hinten an; sprechen.sh --beenden startet ihn neu")
            return 1
        # Erst jetzt: Lehnt der Dienst ab, läuft das Nachhören weiter. Was es inzwischen einreihte,
        # nimmt sein Prozess mit, wenn er die Marke sieht
        _nachhoeren_beenden()
        # Die Mac-App bestätigt den Klick dann mit einem Ton (Kennung.markiertLaedt)
        print(antwort["markiert"] + (", Modell lädt" if antwort.get("laedt") else ""))
    if args.warten:
        ergebnis = antwort.get("auftrag") or {}
        print(json.dumps(ergebnis, ensure_ascii=False))
        if ergebnis.get("fehler"):
            log.error("%s", ergebnis["fehler"])
            return 1
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
