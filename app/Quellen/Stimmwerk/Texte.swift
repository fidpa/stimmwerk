// Texte.swift - Alle sichtbaren Texte der App
//
// Gesammelt, damit der Port nach voicemill sie an einer Stelle übersetzt.
import Foundation

enum Texte {
    static let symbolBeschreibung = "Stimmwerk"
    static let startFehlgeschlagen = "Stimmwerk: Start fehlgeschlagen"

    // Menü
    static let dienstAus = "Dienst aus, startet mit der ersten Antwort"
    static let dienstLaedt = "Dienst lädt das Modell"
    /// Statuszeile, wenn offen ist, welche Installation Claude Code aufruft; der Grund steht im
    /// Tooltip
    static let hooksUnbekannt = "Gesprächsmodus nicht prüfbar"
    static let dienstBereit = "Dienst bereit"
    static let dienstSpricht = "Dienst spricht"
    /// Statuszeile mit dem Projekt der Antwort, die gerade klingt: „Dienst spricht: Notizen“
    static func dienstSprichtProjekt(_ projekt: String) -> String {
        "\(dienstSpricht): \(projekt)"
    }
    /// Statuszeile in der Pause bei belegtem Mikrofon: „Angehalten, Mikrofon belegt von zoom.us“
    static func dienstAngehalten(_ programme: [String]) -> String {
        programme.isEmpty ? "Angehalten, Mikrofon belegt"
            : "Angehalten, Mikrofon belegt von \(programme.joined(separator: ", "))"
    }
    /// Statuszeile in der Pause von Hand: „Angehalten, 4 warten, 1 Rückfrage“
    static func dienstPausiert(warten: Int, rueckfragen: Int) -> String {
        var teile = ["Angehalten"]
        if warten > 0 { teile.append(warten == 1 ? "1 wartet" : "\(warten) warten") }
        if rueckfragen > 0 {
            teile.append(rueckfragen == 1 ? "1 Rückfrage" : "\(rueckfragen) Rückfragen")
        }
        return teile.joined(separator: ", ")
    }
    static let dienstFehler = "Dienst meldet einen Fehler"
    /// Statuszeile, solange der Dienst die Tonausgabe als gestört meldet (Feld ausgabe im
    /// Status): „Tonausgabe gestört seit 09:38, Antworten hier bleiben still“
    static func ausgabeGestoert(_ seit: Date?) -> String {
        guard let seit else { return "Tonausgabe gestört, Antworten hier bleiben still" }
        let format = DateFormatter()
        format.locale = Locale(identifier: "en_US_POSIX")
        format.dateFormat = Calendar.current.isDateInToday(seit) ? "HH:mm" : "dd.MM. HH:mm"
        return "Tonausgabe gestört seit \(format.string(from: seit)), Antworten hier bleiben still"
    }
    static let ausgabeGestoertHilfe = "Mit ⌥ „Dienst beenden“, die nächste Antwort startet ihn neu"
    /// Hängender coreaudiod (Feld core_audio): Statuszeile, Neustart auf Klick, Mitteilung
    static let coreAudioStatus = "Core Audio hängt, hier kommt kein Ton"
    static let coreAudioStatusHilfe = "Der Tondienst von macOS antwortet nicht. „Dienst beenden“ "
        + "hilft dagegen nicht, „\(coreAudioNeustart)“ schon."
    static let coreAudioNeustart = "Core Audio neu starten …"
    static let coreAudioNeustartTitel = "Core Audio neu starten?"
    static let coreAudioNeustartText = "Jeder Ton auf diesem Mac bricht kurz ab, auch laufende "
        + "Anrufe und Aufnahmen. Wartet macOS gerade auf eine Erlaubnis, etwa für das Mikrofon, "
        + "beantworte zuerst diese Frage. Danach fragt macOS nach deinem Passwort; Stimmwerk "
        + "sieht und speichert es nicht."
    static let neuStarten = "Neu starten"
    /// Im Passwortdialog; ohne Anführungszeichen, der Text steht in einem AppleScript
    static let coreAudioPasswort = "Stimmwerk möchte Core Audio neu starten."
    static let coreAudioAbgebrochen = "Abgebrochen, Core Audio ist nicht neu gestartet."
    static let coreAudioFehlt = "macOS nennt keinen laufenden Prozess von Core Audio. Er startet "
        + "von selbst wieder; warte einen Moment."
    static let coreAudioVonHand = "Im Terminal geht es mit: sudo killall coreaudiod"
    static let coreAudioMelden = "Mitteilung, wenn Core Audio hängt"
    static let coreAudioMeldenHilfe = "Eine Mitteilung von macOS je Hänger, sonst keine"
    static let coreAudioMeldenAus = "Mitteilung, wenn Core Audio hängt: nicht erlaubt"
    static let coreAudioMeldenVerweigert = "macOS lässt keine Mitteilungen von Stimmwerk zu. "
        + "Erlaube sie in den Systemeinstellungen unter Mitteilungen > Stimmwerk."
    static let coreAudioHaengt = "Core Audio hängt"
    static let coreAudioMitteilung = "Auf diesem Mac klingt gerade nichts. Im Menü von Stimmwerk "
        + "kannst du Core Audio neu starten."
    static let symbolGestoert = "Stimmwerk, Tonausgabe gestört"
    static let symbolSolo = "Stimmwerk, Solo"
    static let symbolOhneKopfhoerer = "Stimmwerk, still ohne Kopfhörer"
    static let ausDerApp = "aus der App"
    static let ausDemKlon = "aus dem Klon"
    static let stumm = "Stumm"
    /// Menüeintrag bei Stumm mit Frist: „Stumm bis 17:30“, „Stumm bis morgen 07:00“, sonst
    /// mit Datum, wie _bis_text im Hook-Skript
    static func stummBis(_ bis: Date) -> String {
        let format = DateFormatter()
        format.locale = Locale(identifier: "en_US_POSIX")
        format.dateFormat = "HH:mm"
        let uhr = format.string(from: bis)
        if Calendar.current.isDateInToday(bis) { return "\(stumm) bis \(uhr)" }
        if Calendar.current.isDateInTomorrow(bis) { return "\(stumm) bis morgen \(uhr)" }
        format.dateFormat = "dd.MM. HH:mm"
        return "\(stumm) bis \(format.string(from: bis))"
    }
    static let stummFuer = "Stumm für"
    /// Eintrag im Menü „Stumm für“: „5 Minuten“, „1 Stunde“, „6 Stunden“
    static func stummDauer(_ minuten: Int) -> String {
        if minuten % 60 != 0 { return "\(minuten) Minuten" }
        return minuten == 60 ? "1 Stunde" : "\(minuten / 60) Stunden"
    }
    /// Projekte auf Zeit stumm: „Projekte“, mit stummen „Projekte (1 stumm)“, mit Solo
    /// „Projekte (Solo bis 17:30)“
    static let projekte = "Projekte"
    static func projekteTitel(stumm: Int, soloBis: Date? = nil) -> String {
        if let soloBis { return "\(projekte) (Solo \(projektBis(soloBis)))" }
        return stumm == 0 ? projekte : "\(projekte) (\(stumm) stumm)"
    }
    /// Kopf des Menüs „Projekte“: was ein Klick tut, und die Wahl der Dauer
    static let projekteHinweis = "Klick schaltet stumm für"
    static let projekteHinweisTipp = "Mit ⌥ wird ein Klick zu Solo: Dann sprechen nur Projekte "
        + "im Solo, alle anderen schweigen ganz, auch Rückfragen."
    /// Solo: Eintrag mit ⌥, rechte Spalte, Ende
    static func soloEintrag(_ name: String, aus: Bool) -> String {
        aus ? "Solo aus: \(name)" : "Solo: \(name)"
    }
    static let projektSolo = "solo"
    static func projektStill(_ zuletzt: String) -> String {
        zuletzt.isEmpty ? "still" : "still · \(zuletzt)"
    }
    static let soloBeenden = "Solo beenden"
    static func soloTippDazu(_ minuten: Int, laeuft: Bool) -> String {
        laeuft ? "Nimmt das Projekt ins Solo, die Frist bleibt"
            : "Solo für \(stummDauer(minuten)): Nur dieses Projekt spricht, alle anderen "
                + "schweigen ganz, auch Rückfragen"
    }
    static let soloTippAus = "Nimmt das Projekt aus dem Solo; mit dem letzten endet es"
    static func projekteDauer(_ minuten: Int) -> String { "Dauer: \(stummDauer(minuten))" }
    /// Rechte Spalte je Projekt: „bis 15:40“ (stumm), „spricht“, „vor 4 Min.“ (laut)
    static func projektBis(_ bis: Date) -> String {
        String(stummBis(bis).dropFirst(stumm.count + 1))
    }
    static let projektSpricht = "spricht"
    static func projektZuletzt(vor sekunden: TimeInterval) -> String {
        if sekunden < 60 { return "gerade eben" }
        if sekunden < 3600 { return "vor \(Int(sekunden / 60)) Min." }
        return "vor \(Int(sekunden / 3600)) Std."
    }
    /// Tooltip je Projekt: was ein Klick darauf tut
    static func projektTippStumm(_ minuten: Int) -> String {
        "Klick schaltet für \(stummDauer(minuten)) stumm; Rückfragen kommen durch"
    }
    static let projektTippLaut = "Klick schaltet wieder laut"
    static let alleWiederLaut = "Alle wieder laut"
    static let projekteLeer = "Noch keine Antworten in den letzten 24 Stunden"
    static let projekteNichtLesbar = "Projekte nicht lesbar"
    static func projekteWeitere(_ n: Int) -> String { "und \(n) weitere" }
    static let projekteKernZuAlt = "Die eingetragene Installation kennt stumme Projekte noch "
        + "nicht. Aktualisiere sie oder stelle im Gesprächsmodus auf die App um."
    static let pause = "Pause"
    static let weitersprechen = "Weiter"
    static let pauseHilfe = "Hält an, was auf diesem Mac spricht und wartet. „Weiter“ beginnt mit "
        + "dem angefangenen Satz. Nach 30 Minuten endet die Pause, wartende Antworten gelten dann "
        + "als verpasst."
    static let pauseKernZuAlt = "Die eingetragene Installation kennt die Pause noch nicht. "
        + "Aktualisiere sie oder stelle im Gesprächsmodus auf die App um."
    static let stopp = "Stopp"
    static let stoppHilfe = "Geht auch mit einem Rechtsklick auf das Symbol in der Menüleiste"
    static let nochmal = "Nochmal"
    /// Mit der Anzahl, nil solange sie nicht gelesen ist
    static func nachhoeren(_ anzahl: Int?) -> String {
        guard let anzahl else { return "Verpasstes nachhören" }
        return anzahl == 0 ? "Nichts verpasst" : "Verpasstes nachhören (\(anzahl))"
    }
    static let nachhoerenLaeuft = "Nachhören läuft"
    static func nachhoerenHilfe(ausgelassen: Int) -> String {
        "Spielt je Sitzung die letzte Antwort der vergangenen zwölf Stunden, wenn sie still blieb, "
            + "weil niemand da, das Gerät stumm oder kein Kopfhörer verbunden war. Stopp beendet es."
            + (ausgelassen == 0 ? "" : " Aus stillen Projekten bleibt aus: \(ausgelassen).")
    }
    static let nachhoerenKernZuAlt = "Die eingetragene Installation kennt das Nachhören noch "
        + "nicht. Aktualisiere sie oder stelle im Gesprächsmodus auf die App um."
    static let verlauf = "Verlauf"
    static let verlaufLaedt = "Lädt …"
    static let verlaufLeer = "Noch nichts gesprochen"
    static let verlaufNichtLesbar = "Verlauf nicht lesbar"
    static let verlaufOhneAntwort = "Die eingetragene Installation kennt noch keinen Verlauf. "
        + "Aktualisiere sie oder stelle im Gesprächsmodus auf die App um."
    static let verlaufAb = "Alles abspielen ab …"
    static let verlaufAbHilfe = "Spielt alle Antworten von der gewählten bis zur neuesten, auch "
        + "schon gehörte. Zwischensätze, Ansagen und stille Projekte bleiben aus. Stopp beendet es."
    static let verlaufAbLaeuft = "Es läuft schon eine Wiedergabe mehrerer Antworten, Stopp beendet "
        + "sie."
    static let verlaufAbKernZuAlt = "Die eingetragene Installation kann noch nicht ab einer Stelle "
        + "abspielen. Aktualisiere sie oder stelle im Gesprächsmodus auf die App um."
    /// Eintrag im Menü Verlauf: Zeit, Projekt und Anfang des Textes; vermerk sagt, warum die
    /// Antwort nicht klang (nichtGespielt: stumm, kein Gerät in Benutzung; projektStumm), leer,
    /// wenn sie klang. Als einfacher Text für VoiceOver, das Menü zeigt dieselben Teile
    /// formatiert (Menue.verlaufTitel)
    static let verlaufAbstand = "   "
    static let nichtGespielt = "(nicht gespielt)"
    static let projektStumm = "(Projekt stumm)"
    static let projektNichtImSolo = "(Solo)"
    /// Mit ⌥ wird jeder Eintrag zur ganzen Antwort (nochmal --ganz); ohne sie steht nur die
    /// Kurzfassung im Verlauf (älterer Eintrag, Auftrag eines anderen Geräts)
    static let ganzVorlesen = "(ganz vorlesen)"
    static let nurKurzfassung = "(nur Kurzfassung)"
    static let ganzTipp = "Mit ⌥: die ganze Antwort vorlesen"
    static func verlaufEintrag(wann: String, projekt: String, anfang: String,
                               vermerk: String) -> String {
        [wann, projekt, vermerk.isEmpty ? anfang : "\(vermerk) \(anfang)"]
            .filter { !$0.isEmpty }.joined(separator: verlaufAbstand)
    }
    static func verlaufWeitere(_ n: Int) -> String {
        "\(n) ältere im Terminal: claude_sprechen.py verlauf"
    }
    static let verlaufLoeschen = "Verlauf löschen …"
    static let verlaufLoeschenTitel = "Verlauf löschen?"
    static let verlaufLoeschenText = "Stimmwerk löscht die Texte aller gesprochenen Antworten "
        + "auf diesem Mac, auch die ganzen Antworten. Das lässt sich nicht rückgängig machen."
    static let loeschen = "Löschen"
    static let stimme = "Stimme"
    static let tempo = "Tempo"
    /// Tempo mit Dezimalkomma und zwei Stellen
    static func tempoZahl(_ wert: Double) -> String {
        String(format: "%.2f", wert).replacingOccurrences(of: ".", with: ",")
    }
    /// Eintrag im Menü Tempo
    static func tempoEintrag(_ wert: Double, standard: Bool) -> String {
        standard ? "\(tempoZahl(wert)) (Standard)" : tempoZahl(wert)
    }
    /// Titel eines Untermenüs mit dem geltenden Wert: „Stimme: kollegin“
    static func mitWert(_ name: String, _ wert: String) -> String {
        wert.isEmpty ? name : "\(name): \(wert)"
    }
    static let ungueltig = "ungültig"
    static func dienstStand(_ stand: String) -> String { "Sprechdienst: \(stand)" }
    static func tempoVonHand(_ text: String) -> String { "\(text) (von Hand eingestellt)" }
    static func tempoUngueltig(_ text: String) -> String {
        "\(text.isEmpty ? "leer" : text) (ungültig, siehe Prüfen)"
    }
    static let probeSprechen = "Probe sprechen"
    static let probeSatz = "So klingt Stimmwerk, wenn Claude antwortet."
    static let gespraechsmodus = "Gesprächsmodus"
    static let einrichten = "Einrichten …"
    static let pruefen = "Prüfen"
    static let entfernen = "Entfernen …"
    static let dienstBeenden = "Dienst beenden"
    static let beiAnmeldung = "Bei Anmeldung starten"
    /// Tastenkürzel: Menüeintrag, Fenster und Gründe, warum eines nicht geht
    static func tastenkuerzel(ohneWirkung: Int) -> String {
        ohneWirkung == 0 ? "Tastenkürzel …" : "Tastenkürzel … (\(ohneWirkung) ohne Wirkung)"
    }
    static let kuerzelTitel = "Tastenkürzel"
    static let kuerzelEinschalten = "Tastenkürzel in jedem Programm nutzen"
    static let pauseUndWeiter = "Pause und Weiter"
    static let kuerzelKeines = "kein Kürzel"
    static let kuerzelDruecken = "Tasten drücken …"
    static func kuerzelAendern(_ befehl: String) -> String { "Kürzel für \(befehl) ändern" }
    static func kuerzelLeeren(_ befehl: String) -> String { "Kürzel für \(befehl) entfernen" }
    static let kuerzelVorschlaege = "Vorschläge wiederherstellen"
    static let kuerzelHinweis = "Die Kürzel gelten, solange Stimmwerk in der Menüleiste läuft. "
        + "Nutzt ein anderes Programm dasselbe Kürzel, reagiert meist nur noch Stimmwerk. "
        + "Erkennen kann Stimmwerk das nicht."
    static let kuerzelAufnahmeHinweis = "⎋ bricht ab, ⌫ entfernt das Kürzel. Kommt ein Druck "
        + "hier nicht an, nutzt ihn schon ein anderes Programm oder macOS."
    static let kuerzelZuWenig = "Nimm mindestens zwei der Tasten ⌃, ⌥ und ⌘ dazu, sonst fehlt das "
        + "Kürzel in anderen Programmen. Funktionstasten gehen auch allein."
    static func kuerzelDoppelt(_ befehl: String) -> String { "Schon vergeben für „\(befehl)“." }
    static let kuerzelVonMacOS = "Das nutzt macOS selbst. Ändern lässt es sich in den "
        + "Systemeinstellungen unter Tastatur > Tastaturkurzbefehle."
    static let kuerzelBelegt = "Ein anderes Programm hat dieses Kürzel fest belegt."
    static func kuerzelAbgelehnt(_ status: Int32) -> String {
        "macOS nimmt dieses Kürzel nicht an (Fehler \(status))."
    }
    static let leertaste = "Leertaste"
    /// Eine 5 im Ziffernblock ist eine andere Taste als die in der oberen Reihe
    static func ziffernblock(_ zeichen: String) -> String { "\(zeichen) (Ziffernblock)" }
    static func tasteNummer(_ nummer: UInt32) -> String { "Taste \(nummer)" }
    static let protokollOeffnen = "Protokoll öffnen"
    static let ueber = "Über Stimmwerk"
    static let updates = "Nach Updates suchen …"
    static let appBeenden = "Stimmwerk beenden"

    // Meldungen
    static let ok = "OK"
    static let abbrechen = "Abbrechen"
    static let ueberstimmt = "Gespeichert, gilt aber noch nicht"
    static let dieStimme = "Die Stimme"
    static let dasTempo = "Das Tempo"
    static func ueberstimmtText(_ was: String, _ quellen: [String]) -> String {
        "\(was) steht in der Einstellungsdatei. Vorrang hat \(quellen.joined(separator: ", "))."
    }
    static func ueberstimmtEntferntText(_ was: String, _ quellen: [String]) -> String {
        "\(was) steht nicht mehr in der Einstellungsdatei. Vorrang hat "
            + "\(quellen.joined(separator: ", "))."
    }
    static let stummKernZuAlt = "Die eingetragene Installation kennt noch keine Dauer für Stumm. "
        + "Aktualisiere sie oder stelle im Gesprächsmodus auf die App um."
    static let lautstaerke = "Lautstärke"
    static let lautstaerkeKernZuAlt = "Die eingetragene Installation kennt noch keine "
        + "Lautstärke. Aktualisiere sie oder stelle im Gesprächsmodus auf die App um."
    static let ausreden = "Antworten ausreden lassen"
    static let ausredenHilfe = "Rückfragen und Freigaben anderer Sitzungen warten, bis die "
        + "laufende Antwort zu Ende ist. Ausgeschaltet unterbrechen sie nach dem laufenden Satz."
    static let ausredenKernZuAlt = "Die eingetragene Installation kennt „Antworten ausreden "
        + "lassen“ noch nicht. Aktualisiere sie oder stelle im Gesprächsmodus auf die App um."
    static let mikrofon = "Pause bei Mikrofon"
    static let mikrofonKernZuAlt = "Die eingetragene Installation kennt die Pause bei belegtem "
        + "Mikrofon noch nicht. Aktualisiere sie oder stelle im Gesprächsmodus auf die App um."
    static let kopfhoerer = "Nur mit Kopfhörer sprechen"
    static let kopfhoererHilfe = "Ohne Kopfhörer bleibt auf diesem Mac alles still, auch "
        + "Rückfragen. Was du verpasst, spielt „Verpasstes nachhören“. Gilt ab der nächsten "
        + "Antwort."
    static let kopfhoererFehlt = "Kein Kopfhörer, Antworten hier bleiben still"
    /// Bestätigt das jetzige Ausgabegerät: „EDIFIER ist ein Kopfhörer“
    static func kopfhoererGeraet(_ name: String) -> String { "\(name) ist ein Kopfhörer" }
    static let kopfhoererGeraetHilfe = "Das Gerät meldet sich nicht selbst als Kopfhörer. Mit "
        + "Häkchen spricht Stimmwerk trotzdem darauf."
    static let kopfhoererKernZuAlt = "Die eingetragene Installation kennt „Nur mit Kopfhörer "
        + "sprechen“ noch nicht. Aktualisiere sie oder stelle im Gesprächsmodus auf die App um."
    static let marke = "Sprechmarke in Apps zeigen"
    static let markeHilfe = "Zeigt in Apps wie T3 Code, was Stimmwerk vorliest, als Zeile mit "
        + "Lautsprecher unter der Antwort. Im Terminal bleibt die Marke, wie sie ist."
    static let markeOhneHook = "Dafür fehlt der Eintrag in Claude Code. Öffne Gesprächsmodus > "
        + "Einrichten, schalte „Sprechmarke in Apps zeigen können“ ein und trage neu ein."
    static let markeKernZuAlt = "Die eingetragene Installation kennt die Sprechmarke in Apps noch "
        + "nicht. Aktualisiere sie oder stelle im Gesprächsmodus auf die App um."
    /// Vorrat fester Ansagen, Untermenü im Gesprächsmodus
    static let vorrat = "Feste Ansagen"
    static let vorratAn = "Vorrätig halten"
    static let vorratHilfe = "Freigaben, Rückfragen und Abbrüche klingen sofort, sobald ihr "
        + "fester Teil einmal vertont ist, statt jedes Mal neu gerechnet zu werden."
    static let vorratLetzte = "Letzte neu vertonen"
    static let vorratAlle = "Alle neu vertonen"
    static let vorratNeuTitel = "Feste Ansagen neu vertonen"
    static func vorratGeloescht(_ anzahl: Int) -> String {
        switch anzahl {
        case 0: return "Es gab keine Aufnahme zu löschen."
        case 1: return "1 Aufnahme gelöscht. Sie wird beim nächsten Mal neu vertont."
        default: return "\(anzahl) Aufnahmen gelöscht. Sie werden beim nächsten Mal neu vertont."
        }
    }
    static let vorratKernZuAlt = "Die eingetragene Installation kennt den Vorrat fester Ansagen "
        + "noch nicht. Aktualisiere sie oder stelle im Gesprächsmodus auf die App um."
    static let daempfen = "Andere Töne dämpfen"
    /// Neben dem Regler der Stärke und als Tooltip
    static let daempfung = "Andere Töne"
    static let daempfungHilfe = "Wie laut andere Programme bleiben, während Stimmwerk spricht"
    static let daempfenKernZuAlt = "Die eingetragene Installation kennt das Dämpfen anderer Töne "
        + "noch nicht. Aktualisiere sie oder stelle im Gesprächsmodus auf die App um."
    /// Hinweis am Eintrag, wenn die Wache wiederholt endet oder Core Audio nicht antwortet oder das
    /// Dämpfen ablehnt
    static let daempfenGestoert = "Dämpfen gestört, siehe Protokoll"
    static let daempfenGestoertHilfe = "Die Wache endete mehrmals, Core Audio antwortet nicht "
        + "oder lehnt das Dämpfen ab, oder die Kurzbefehle für SoundSource scheitern wiederholt. Das Protokoll steht in "
        + "~/Library/Logs/stimmwerk/daempfen.log; Aus- und wieder Einschalten startet neu."
    /// Hinweis am Eintrag, solange SoundSource läuft und die Wache nicht über SoundSource dämpft:
    /// ein älterer Kern, der die Kurzbefehle nicht kennt, oder Live-Aktivitäten für Kurzbefehle
    /// sind an (daempfen.py, soundsource_daempft)
    static let daempfenSoundSource = "Andere Töne dämpfen: ruht, SoundSource läuft"
    static let daempfenSoundSourceHilfe = "SoundSource spielt den Ton aller Programme selbst aus, "
        + "auch die Stimme von Stimmwerk. Gedämpft wird dann über zwei Kurzbefehle für "
        + "SoundSource, aber nur ab macOS 27.3 und nur, wenn in den Systemeinstellungen unter "
        + "Menüleiste > "
        + "Live-Aktivitäten der Schalter für Kurzbefehle aus ist. Sonst belegt jeder Aufruf "
        + "Speicher, den macOS nicht freigibt."
    /// Solange SoundSource läuft: Ohne die beiden Kurzbefehle ruht das Dämpfen, mit ihnen stellt
    /// die Wache die Regler von SoundSource leiser
    static let daempfenKurzbefehleFehlen = "Andere Töne dämpfen: ruht, Kurzbefehle fehlen"
    static let daempfenKurzbefehleFehlenHilfe = "SoundSource spielt den Ton aller Programme "
        + "selbst aus. Gedämpft wird dann über SoundSource, dafür braucht Stimmwerk zwei "
        + "Kurzbefehle. Der Eintrag darunter richtet sie ein."
    static let daempfenUeberSoundSourceHilfe = "SoundSource läuft: Beim Sprechen stellt Stimmwerk "
        + "die Regler anderer Programme in SoundSource leiser und danach zurück."
    static let kurzbefehleEinrichten = "Kurzbefehle für SoundSource einrichten"
    static let kurzbefehleLaeuft = "Kurzbefehle für SoundSource werden eingerichtet …"
    static let kurzbefehleTitel = "Kurzbefehle für SoundSource"
    static let kurzbefehleImport = "Kurzbefehle öffnet gleich zwei Kurzbefehle zum Import. "
        + "Klicke bei beiden auf „Kurzbefehl hinzufügen“. Danach ruft Stimmwerk sie einmal auf; "
        + "fragt Kurzbefehle, ob es Inhalte an SoundSource geben darf, erlaube es immer."
    static let pruefenTitel = "Prüfung des Gesprächsmodus"
    static let pruefenAllesDa = "Alles da."
    static func pruefenProbleme(_ n: Int) -> String { "\(n) Problem(e) gefunden." }
    static let entfernenTitel = "Gesprächsmodus entfernen?"
    static let entfernenText = "Stimmwerk nimmt seine Einträge aus den Einstellungen von Claude "
        + "Code heraus. Deine anderen Einträge bleiben."
    static let entfernenNichts = "Es gibt nichts zu entfernen: Die Einstellungen von Claude Code "
        + "enthalten keinen Eintrag dieser App."
    static let entfernt = "Entfernt. Claude spricht nicht mehr."
    static let fehlerTitel = "Das hat nicht geklappt"

    // Fehler der Aktionen in der Kurzbefehle-App; ihre Titel stehen in Aktionen.swift
    static let aktionKernUnbekannt = "Stimmwerk ist noch nicht bereit. Versuche es in einer Minute "
        + "noch einmal."
    static let aktionKernStartetNicht = "Stimmwerk konnte seinen Kern nicht starten. Installiere "
        + "die App neu."
    static func aktionKlonStartetNicht(_ ordner: String) -> String {
        "Stimmwerk konnte die eingetragene Installation nicht starten. Führe einrichten.sh in "
            + "\(ordner) aus."
    }
    static let aktionModelleFehlen = "Die Sprachmodelle fehlen noch. Lade sie in Stimmwerk unter "
        + "Gesprächsmodus, Einrichten."
    static let aktionDauerGrenzen = "Die Dauer muss zwischen 1 Minute und 24 Stunden liegen."
    static let aktionLautstaerkeGrenzen = "Die Lautstärke muss zwischen 0 und 100 Prozent liegen."

    // Markierter Text aus einem anderen Programm; der Eintrag im Dienste-Menü steht in Info.plist
    static let vorlesenNicht = "Vorlesen geht gerade nicht"
    static let vorlesenOhneText = "In der Auswahl steht kein Text."
    static let vorlesenKernZuAlt = "Der Klon ist älter als die App und kennt das Vorlesen noch "
        + "nicht. Aktualisiere ihn mit git pull."

    static let ueberText = "Lokale deutsche Sprachausgabe für Claude Code, unter der AGPL-3.0. "
        + "Hörbücher aus Texten und PDFs macht der Klon des Repos (vorlesen.sh)."
    static let quelltext = "Quelltext"
    static let aktuell = "Stimmwerk ist aktuell."
    static func neuer(_ version: String) -> String { "Stimmwerk \(version) ist erschienen." }
    static let neuerBrew = "Aktualisieren im Terminal mit:"
    static let neuerLaden = "Die neue Fassung liegt auf GitHub."
    static let zurRelease = "Zur Release"
    static let updatesFehler = "GitHub antwortet nicht. Später erneut versuchen."

    // Einrichtung
    static let fensterTitel = "Stimmwerk einrichten"
    static let schritte = ["Mac prüfen", "Modelle", "Hörprobe", "Gesprächsmodus", "Fertig"]
    static let weiter = "Weiter"
    static let zurueck = "Zurück"
    static let schliessen = "Schließen"
    static let erneut = "Erneut versuchen"

    static let ortFalsch = "Stimmwerk läuft aus dem Disk-Image oder einem Übergangsordner von "
        + "macOS. Zieh die App in den Ordner Programme und starte sie von dort."
    static let ortGut = "Stimmwerk liegt im Ordner Programme."
    static func platz(_ frei: Double) -> String {
        String(format: "%.1f GB frei, die Modelle brauchen rund 3 GB.", frei)
    }
    static let platzZuWenig = "Zu wenig Platz. Gib rund 4 GB frei und prüfe erneut."
    static let claudeDa = "Claude Code ist eingerichtet."
    static let claudeFehlt = "Claude Code fehlt. Stimmwerk liest seine Antworten vor; ohne "
        + "Claude Code gibt es nichts zu sprechen."
    static let claudeAnleitung = "Claude Code installieren"

    static let modelleDa = "Die Sprachmodelle liegen schon auf diesem Mac."
    static let modelleFehlen = "Stimmwerk lädt einmal rund 3 GB Sprachmodelle von Hugging Face. "
        + "Danach spricht es ohne Netz."
    static let modelleLaden = "Laden"
    static let modelleAbbruch = "Abbrechen verwirft die Datei, die gerade lädt; fertige bleiben."
    static func modelleStand(_ geladen: Double, _ gesamt: Double) -> String {
        String(format: "%.2f von %.2f GB", geladen, gesamt)
    }

    static let probeText = "Wähle eine Stimme und hör sie dir an. Die erste Probe dauert einige "
        + "Sekunden länger, weil das Modell lädt."
    static let probeLaeuft = "Spricht …"
    static func stimmeNichtGespeichert(_ grund: String) -> String {
        "Die Stimme ist nicht gespeichert: \(grund)"
    }

    static let zustimmung = "Stimmwerk liest Claudes Antworten vor. Dafür trägt es sich in die "
        + "Einstellungen von Claude Code ein. Deine anderen Einträge bleiben."
    static let immerAn = "Jede Sitzung spricht von Anfang an"
    static let immerAnHinweis = "Kostet rund 1 000 Tokens je Sitzung, auch in Sitzungen, die im "
        + "Hintergrund arbeiten. Ohne das schaltet /sprechen den Modus je Sitzung ein."
    static let ansageWarten = "Ansage, wenn Claude fragt oder auf eine Freigabe wartet"
    static let anzeige = "Sprechmarke in Apps zeigen können"
    static let anzeigeHinweis = "Für Apps wie T3 Code; den Schalter dazu gibt es danach unter "
        + "Gesprächsmodus. Vor längerer Arbeit spricht Claude damit auch einen kurzen Satz. Im "
        + "Terminal wartet jede Zeile dann kurz auf Stimmwerk, rund 0,06 s."
    static let aenderungZeigen = "Änderung zeigen"
    static let eintragen = "Eintragen"
    static let andereInstallation = "Claude Code spricht schon über eine andere Installation von "
        + "Stimmwerk, etwa einen Klon des Repos. Beide zugleich sprächen jede Antwort doppelt."
    static let behalten = "Behalten"
    static let umstellen = "Auf die App umstellen"
    static let behaltenText = "Die App benutzt die eingetragene Installation für Probe, Stumm, "
        + "Stopp, Nochmal, Verlauf, Stimme und Tempo."
    static let eingetragen = "Eingetragen."

    static let fertigImmerAn = "Öffne Claude Code und stelle eine Frage. Die erste Antwort "
        + "braucht einige Sekunden länger."
    static let fertigSprechen = "Öffne Claude Code und schalte den Gesprächsmodus mit /sprechen "
        + "ein. Die erste Antwort braucht einige Sekunden länger."
}
