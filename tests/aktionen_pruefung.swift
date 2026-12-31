// aktionen_pruefung.swift - Prüfungen zu app/Quellen/Stimmwerk/Aktionen.swift und AktionenAblauf.swift
//
// Dazu Vorlesen.swift (Dienst für markierten Text), mit einem eigenen Pasteboard statt der
// Zwischenablage. Ob macOS den Dienst zeigt und aufruft, zeigt nur die laufende App.
//
// Übersetzt und gestartet von tests/test_aktionen_app.py, zusammen mit Kern.swift, Kennung.swift
// und Texte.swift. Der Kern ist ein Ersatz im Ordner des Programms (Bundle.main) und einer
// daneben als Klon: Beide schreiben Aufruf und stdin nach $HOME und tun, was dort in „verhalten“
// steht. Kein Lauf spricht, schaltet oder startet einen Dienst. Was die Kurzbefehle-App selbst tut
// (Angaben abfragen, Fehler zeigen, abbrechen), zeigt nur die laufende App. Exit 0, wenn alles
// stimmt; je Abweichung eine Zeile, am Ende die Anzahl.
import AppKit

@main
enum Pruefung {
    static var geprueft = 0, falsch = 0
    static let home = URL(fileURLWithPath: ProcessInfo.processInfo.environment["HOME"]!)
    static let klon = home.appendingPathComponent("klon")
    static let hook = Kern.bundle.hookSkript.path

    static func gleich<W: Equatable>(_ ist: W, _ soll: W, _ was: String) {
        geprueft += 1
        if ist != soll {
            falsch += 1
            print("FALSCH: \(was): \(ist), erwartet \(soll)")
        }
    }

    // MARK: Ersatzkern

    /// Shell-Text, den der Ersatzkern nach dem Aufschreiben ausführt; $ART ist sprechen oder python
    static func verhalten(_ text: String) {
        try! text.write(to: home.appendingPathComponent("verhalten"), atomically: true, encoding: .utf8)
    }
    static let modelleDa = #"case "$*" in *modelle.py*) echo '{"vollstaendig": true}'; exit 0;; esac"#

    static func lesen(_ name: String) -> String {
        (try? String(contentsOf: home.appendingPathComponent(name), encoding: .utf8)) ?? ""
    }
    /// Aufrufe seit dem letzten Lesen, je einer „KERN ART ARGUMENTE“
    static func aufrufe() -> [String] {
        let zeilen = lesen("aufrufe").split(separator: "\n").map(String.init)
        try? FileManager.default.removeItem(at: home.appendingPathComponent("aufrufe"))
        return zeilen
    }
    static func warteAuf(_ was: String, _ bedingung: () -> Bool) async {
        let ende = Date() + 15
        while !bedingung() {
            guard Date() < ende else { return gleich(false, true, "\(was) kam nicht") }
            try? await Task.sleep(for: .milliseconds(20))
        }
    }

    /// „ok“, der Satz des Fehlers oder „abgebrochen“
    static func ergebnis(_ aktion: () async throws -> Void) async -> String {
        do {
            try await aktion()
            return "ok"
        } catch let f as AktionFehler {
            // Was die Kurzbefehle-App zeigt, ist genau der Satz
            gleich(String(localized: f.localizedStringResource), f.satz, "Text des Fehlers")
            return f.satz
        } catch is CancellationError {
            return "abgebrochen"
        } catch {
            return "anderer Fehler: \(error)"
        }
    }

    static func main() async {
        await kaltstart()
        await sprechen()
        await langeTexte()
        await abbruch()
        await stoppenUndPause()
        await stummUndLaut()
        await lautstaerke()
        await zugleich()
        await offenerDialog()
        await vorlesen()
        await fokus()
        await ohnePython()
        print("\(geprueft) geprüft, \(falsch) falsch")
        exit(falsch == 0 ? 0 : 1)
    }

    // MARK: Fälle

    static func kaltstart() async {
        verhalten(modelleDa)
        gleich(AuswahlStand.geteilt.aktionGerufen, false, "vor der ersten Aktion")
        gleich(await ergebnis { try await AktionenAblauf.sprechen("Hallo", warten: false, frist: 0.2) },
               Texte.aktionKernUnbekannt, "Menü kennt den Kern nicht")
        gleich(AuswahlStand.geteilt.aktionGerufen, true, "nach der ersten Aktion")
        let wartend = Task { try await AktionenAblauf.sprechen("Hallo", warten: false) }
        try? await Task.sleep(for: .milliseconds(100))
        wartend.cancel()
        gleich(await ergebnis { try await wartend.value }, "abgebrochen", "Abbruch vor der Wahl")
        gleich(aufrufe(), [], "ohne Wahl kein Aufruf")
        // Die übrigen Aktionen warten nicht auf das Menü
        gleich(await ergebnis { try await AktionenAblauf.laut() }, "ok", "laut beim Kaltstart")
        _ = aufrufe()

        async let gesprochen = ergebnis {
            try await AktionenAblauf.sprechen("Hallo", warten: false, frist: 10)
        }
        // So startet macOS die App: Der Dienst kommt an, bevor das Menü den Kern kennt
        rufen("Kaltstart")
        try? await Task.sleep(for: .milliseconds(200))
        AuswahlStand.geteilt.setzen(Auswahl(
            kern: Kern(ordner: klon, python: klon.appendingPathComponent(Kennung.pythonImKlon),
                       imBundle: false),
            stimme: "dozent", tempo: "1.15"))
        gleich(await gesprochen, "ok", "Wahl kommt während des Wartens")
        await vorleser.aufruf?.value
        let danach = aufrufe()
        gleich(danach.count, 4, "danach je Modelle und Sprechen")
        gleich(danach.filter { $0.hasSuffix(" --markiert") }.count, 1, "markierter Text beim Kaltstart")
    }

    /// Argumente des letzten Sprechens ohne die UUID der Quelle, die Quelle getrennt
    static func zerlegt(_ zeile: String) -> (ohne: String, quelle: String) {
        var teile = zeile.split(separator: " ").map(String.init)
        guard let i = teile.firstIndex(of: "--quelle"), i + 1 < teile.count else { return (zeile, "") }
        let quelle = teile.remove(at: i + 1)
        return (teile.joined(separator: " "), quelle)
    }

    static func sprechen() async {
        verhalten(modelleDa)
        let basis = "klon sprechen -v dozent -t 1.15 --lauter 8 --quelle"
        var quellen: Set<String> = []
        for (warten, soll) in [(false, basis), (true, basis + " --warten")] {
            let aktion = TextSprechen()
            aktion.text = "-v Grüße aus Köln\nzweite Zeile"
            aktion.warten = warten
            gleich(await ergebnis { _ = try await aktion.perform() }, "ok", "sprechen")
            let zeilen = aufrufe()
            gleich(zeilen.first, "klon python \(klon.path)/werkzeuge/modelle.py pruefen --json", "Modelle")
            let (ohne, quelle) = zerlegt(zeilen.last ?? "")
            gleich(ohne, soll, "Aufruf, warten \(warten)")
            gleich(quelle.hasPrefix("kurzbefehl-") && quelle.count == 47, true, "Quelle \(quelle)")
            quellen.insert(quelle)
            gleich(lesen("eingabe"), aktion.text, "stdin")
        }
        gleich(quellen.count, 2, "je Auftrag eine eigene Quelle")

        verhalten(#"echo '{"vollstaendig": false}'; exit 3"#)
        gleich(await ergebnis { try await AktionenAblauf.sprechen("Hallo", warten: false) },
               Texte.aktionModelleFehlen, "ohne Modelle")
        gleich(aufrufe().count, 1, "ohne Modelle kein Auftrag")
        // Eine gescheiterte Prüfung ist nicht „Modelle fehlen“
        verhalten("echo 'ModuleNotFoundError: x' >&2; exit 1")
        gleich(await ergebnis { try await AktionenAblauf.sprechen("Hallo", warten: false) },
               "ModuleNotFoundError: x", "Prüfung der Modelle gescheitert")
        gleich(aufrufe().count, 1, "danach kein Auftrag")
        verhalten(modelleDa + "\necho '12:00:00 Davor' >&2; echo '12:00:01 Unbekannte Stimme: dozent' >&2; exit 1")
        gleich(await ergebnis { try await AktionenAblauf.sprechen("Hallo", warten: false) },
               "Unbekannte Stimme: dozent", "Satz ohne Uhrzeit")
        // Gestoppt oder verfallen: Der Kern endet mit 0
        verhalten(modelleDa + "\n" + #"echo '{"abgebrochen": true}'"#)
        gleich(await ergebnis { try await AktionenAblauf.sprechen("Hallo", warten: true) }, "ok", "gestoppt")
        _ = aufrufe()
    }

    static func langeTexte() async {
        let lang = String(repeating: "Wörter ", count: 30_000)
        // Endet, ohne zu lesen: Das Schreiben trifft auf eine geschlossene Pipe
        verhalten(modelleDa + "\necho 'zu viel' >&2; exit 1")
        try? "1".write(to: home.appendingPathComponent("ungelesen"), atomically: true, encoding: .utf8)
        gleich(await ergebnis { try await AktionenAblauf.sprechen(lang, warten: false) }, "zu viel",
               "Kern liest den langen Text nicht")
        try? FileManager.default.removeItem(at: home.appendingPathComponent("ungelesen"))
        // Schreibt viel, bevor er liest
        try? "1".write(to: home.appendingPathComponent("erstschreiben"), atomically: true, encoding: .utf8)
        verhalten(modelleDa)
        gleich(await ergebnis { try await AktionenAblauf.sprechen(lang, warten: false) }, "ok",
               "Kern schreibt, bevor er liest")
        gleich(lesen("eingabe").utf8.count, lang.utf8.count, "Länge des Textes")
        try? FileManager.default.removeItem(at: home.appendingPathComponent("erstschreiben"))
        _ = aufrufe()
    }

    static func abbruch() async {
        verhalten(modelleDa + "\n" + #"case "$*" in *--stopp*) exit 0;; esac; echo $$ > "$HOME/pid"; exec sleep 60"#)
        let lauf = Task { try await AktionenAblauf.sprechen("Hallo", warten: true) }
        await warteAuf("der Auftrag") { !lesen("pid").isEmpty }
        let pid = Int32(lesen("pid").trimmingCharacters(in: .whitespacesAndNewlines)) ?? 0
        let beginn = Date()
        lauf.cancel()
        gleich(await ergebnis { try await lauf.value }, "abgebrochen", "Abbruch beim Warten")
        gleich(Date().timeIntervalSince(beginn) < 10, true, "endet gleich")
        gleich(pid > 0 && kill(pid, 0) == -1, true, "der Kindprozess ist beendet")
        await warteAuf("der Stopp") { lesen("aufrufe").contains("--stopp") }
        let zeilen = aufrufe()
        let quelle = zerlegt(zeilen.dropLast().last ?? "").quelle
        gleich(zeilen.last, "klon sprechen --stopp --quelle \(quelle)", "stoppt genau diesen Auftrag")
    }

    static func stoppenUndPause() async {
        verhalten("")
        gleich(await ergebnis { _ = try await SprechenStoppen().perform() }, "ok", "stoppen")
        gleich(aufrufe(), ["stimmwerk python -s -B \(hook) taste-stopp"], "Aufruf zum Stoppen")
        for (wahl, option) in [(PauseWahl.pause, "--pause"), (.weiter, "--weiter"),
                               (.umschalten, "--pause-umschalten")] {
            verhalten(#"echo '{"pause": true, "grund": "", "fehler": ""}'"#)
            let aktion = PauseSchalten()
            aktion.wahl = wahl
            gleich(await ergebnis { _ = try await aktion.perform() }, "ok", option)
            gleich(aufrufe(), ["stimmwerk sprechen \(option) --json"], "Aufruf \(option)")
        }
        for (json, soll) in [(#"{"pause": false, "grund": "leer", "fehler": "Gerade klingt nichts"}"#, "ok"),
                             (#"{"pause": false, "grund": "fremd", "fehler": "Anderer Rechner"}"#, "Anderer Rechner"),
                             (#"{"pause": null, "grund": "", "fehler": "Dienst antwortet nicht"}"#, "Dienst antwortet nicht")] {
            verhalten("echo '\(json)'; echo '12:00:00 stderr' >&2; exit 1")
            gleich(await ergebnis { try await AktionenAblauf.pausieren(.umschalten) }, soll, json)
        }
        _ = aufrufe()
    }

    static func stummUndLaut() async {
        verhalten("")
        func dauer(_ wert: Double, _ einheit: UnitDuration) -> Measurement<UnitDuration> {
            Measurement(value: wert, unit: einheit)
        }
        for (d, soll) in [(dauer(2, .hours), "120m"), (dauer(90, .seconds), "2m"), (dauer(1, .minutes), "1m"),
                          (dauer(60, .seconds), "1m"), (dauer(61, .seconds), "2m"), (dauer(1.1, .hours), "66m"),
                          (dauer(24, .hours), "1440m")] {
            let aktion = StummSchalten()
            aktion.wahl = .stumm
            aktion.dauer = d
            gleich(await ergebnis { _ = try await aktion.perform() }, "ok", "\(d)")
            gleich(aufrufe(), ["stimmwerk python -s -B \(hook) taste-stumm \(soll)"], "Aufruf \(d)")
        }
        for d in [dauer(59, .seconds), dauer(0, .minutes), dauer(-5, .minutes), dauer(86_401, .seconds),
                  dauer(.nan, .minutes), dauer(.infinity, .minutes)] {
            gleich(await ergebnis { try await AktionenAblauf.stumm(d) }, Texte.aktionDauerGrenzen, "\(d)")
        }
        gleich(aufrufe(), [], "außerhalb der Grenzen kein Aufruf")
        // Laut braucht keine Dauer
        let laut = StummSchalten()
        laut.wahl = .laut
        gleich(await ergebnis { _ = try await laut.perform() }, "ok", "laut")
        gleich(aufrufe(), ["stimmwerk python -s -B \(hook) taste-laut"], "Aufruf laut")
        verhalten("echo 'Stummschalter hier nicht schreibbar' >&2; echo 'Nicht erreicht: hier' >&2; exit 1")
        gleich(await ergebnis { try await AktionenAblauf.laut() }, "Nicht erreicht: hier", "dieses Gerät folgte nicht")
        gleich(await ergebnis { try await AktionenAblauf.stumm(dauer(5, .minutes)) }, "Nicht erreicht: hier", "ebenso stumm")
        verhalten("echo 'Gesprächsmodus: stumm hier. Nicht erreicht: buero; dort klingt es weiter.'")
        gleich(await ergebnis { try await AktionenAblauf.stumm(dauer(5, .minutes)) }, "ok", "anderes Gerät schläft")
        _ = aufrufe()
    }

    static func lautstaerke() async {
        verhalten("")
        for (wert, soll) in [(0.0, "0"), (49.4, "49"), (49.6, "50"), (100.0, "100")] {
            let aktion = LautstaerkeSetzen()
            aktion.prozent = wert
            gleich(await ergebnis { _ = try await aktion.perform() }, "ok", "\(wert) Prozent")
            gleich(aufrufe(), ["stimmwerk python -s -B \(hook) lautstaerke \(soll) --json"], "Aufruf \(wert)")
        }
        for wert in [-1.0, 100.4, .nan, .infinity] {
            gleich(await ergebnis { try await AktionenAblauf.lautstaerke(wert) },
                   Texte.aktionLautstaerkeGrenzen, "\(wert) Prozent")
        }
        gleich(aufrufe(), [], "außerhalb der Grenzen kein Aufruf")
    }

    static func zugleich() async {
        // Jeder meldet seinen Beginn und endet erst, wenn auch der andere da ist
        verhalten(#"touch "$HOME/da.$$"; i=0; while [ "$(ls "$HOME" | grep -c '^da\.')" -lt 2 ]; do i=$((i+1)); [ $i -gt 200 ] && exit 9; sleep 0.05; done"#)
        async let eins = ergebnis { try await AktionenAblauf.stoppen() }
        async let zwei = ergebnis { try await AktionenAblauf.pausieren(.pause) }
        gleich(await [eins, zwei], ["ok", "ok"], "zwei Aktionen zugleich")
        gleich(aufrufe().count, 2, "beide liefen")
    }

    /// Ein modaler Dialog der App hält den Hauptthread an, hier ein Block, der auf das Ende wartet
    static func offenerDialog() async {
        verhalten(modelleDa)
        let zu = DispatchSemaphore(value: 0), offen = DispatchSemaphore(value: 0)
        DispatchQueue.main.async {
            offen.signal()
            gleich(zu.wait(timeout: .now() + 10) == .success, true, "Aktionen brauchen den Hauptthread nicht")
        }
        await withCheckedContinuation { weiter in
            DispatchQueue.global().async { offen.wait(); weiter.resume() }
        }
        gleich(await ergebnis { _ = try await SprechenStoppen().perform() }, "ok", "stoppen hinter einem Dialog")
        gleich(await ergebnis { try await AktionenAblauf.sprechen("Hallo", warten: false) }, "ok",
               "sprechen hinter einem Dialog")
        zu.signal()
        await withCheckedContinuation { weiter in DispatchQueue.main.async { weiter.resume() } }
        _ = aufrufe()
    }

    // MARK: Markierter Text

    static var hinweise: [String] = [], einrichtungen = 0, bestaetigt = 0
    /// Statt des echten Programms davor: Die Prüfung aktiviert keins
    static var appAktiv = false, zurueckgegeben = 0
    static let mitte = NotificationCenter()
    static let vorleser = Vorleser(hinweis: { hinweise.append($0) }, einrichten: { einrichtungen += 1 },
                                   fokus: FokusRueckgabe(mitte: mitte, aktiv: { appAktiv },
                                                         ziel: { { zurueckgegeben += 1 } }),
                                   bestaetigen: { bestaetigt += 1 })

    /// Den Dienst aufrufen wie macOS, mit einem Pasteboard, das danach gleich verschwindet
    static func rufen(_ text: String?) {
        let brett = NSPasteboard(name: NSPasteboard.Name("aktionen-pruefung-\(UUID().uuidString)"))
        brett.clearContents()
        if let text { brett.setString(text, forType: .string) }
        var fehler: NSString = ""
        let beginn = Date()
        vorleser.vorlesen(brett, userData: nil, error: &fehler)
        gleich(Date().timeIntervalSince(beginn) < 0.5, true, "der Dienst kehrt gleich zurück")
        gleich(fehler, "", "kein Fehler an das andere Programm")
        brett.releaseGlobally()
    }

    static func vorlesen() async {
        // Ein Tippfehler in Info.plist bliebe sonst still: macOS zeigte den Eintrag, der nichts tut
        let nachricht = ProcessInfo.processInfo.environment["DIENST"] ?? ""
        gleich(vorleser.responds(to: NSSelectorFromString("\(nachricht):userData:error:")), true,
               "NSMessage „\(nachricht)“ in Info.plist nennt die Methode")

        verhalten(modelleDa + "\necho angenommen")
        for text in ["-v Grüße aus Köln\nzweite Zeile", String(repeating: "Wörter 😀 ", count: 20_000)] {
            rufen(text)
            await vorleser.aufruf?.value
            let (ohne, quelle) = zerlegt(aufrufe().last ?? "")
            gleich(ohne, "klon sprechen -v dozent -t 1.15 --lauter 8 --quelle --markiert", "Aufruf des Dienstes")
            gleich(quelle.hasPrefix("markiert-") && quelle.count == 45, true, "Quelle \(quelle)")
            gleich(lesen("eingabe") == text, true, "Text des Dienstes, \(text.count) Zeichen")
        }
        gleich(hinweise, [], "ohne Fehler kein Hinweis")
        gleich(bestaetigt, 0, "kein Ton, wenn das Modell geladen ist")
        verhalten(modelleDa + "\necho 'angenommen, Modell lädt'")
        rufen("Hallo")
        await vorleser.aufruf?.value
        gleich(bestaetigt, 1, "Ton, wenn das Modell erst lädt")
        _ = aufrufe()

        for leer in [nil, "", " \n\t"] {
            rufen(leer)
            gleich(hinweise, [Texte.vorlesenOhneText], "Auswahl ohne Text")
            hinweise = []
        }
        gleich(aufrufe(), [], "ohne Text kein Aufruf")

        // Der Kern braucht lange: Der zweite Klick löst den ersten ab, und sein Auftrag endet
        verhalten(modelleDa + "\n" + #"case "$*" in *--stopp*) exit 0;; esac; "#
            + #"grep -q Erster "$HOME/eingabe" && exec sleep 30; exit 0"#)
        rufen("Erster")
        await warteAuf("der erste Text") { lesen("aufrufe").contains("--markiert") && lesen("eingabe") == "Erster" }
        let beginn = Date()
        rufen("Zweiter")
        await vorleser.aufruf?.value
        gleich(Date().timeIntervalSince(beginn) < 10, true, "der zweite wartet nicht auf den ersten")
        gleich(lesen("eingabe"), "Zweiter", "der zweite Text kommt an")
        await warteAuf("der Stopp des ersten") { lesen("aufrufe").contains("--stopp") }
        let zeilen = aufrufe()
        let erste = zerlegt(zeilen.first { $0.contains("--markiert") } ?? "").quelle
        gleich(zeilen.contains("klon sprechen --stopp --quelle \(erste)"), true, "stoppt nur den ersten")
        gleich(hinweise, [], "das Ablösen ist kein Fehler")

        // Derselbe Text, solange der erste Aufruf noch läuft: beendet ihn, statt neu zu beginnen
        await MainActor.run { rufen("Erster") }
        await warteAuf("der Text vor dem zweiten Klick") { lesen("aufrufe").contains("--markiert") }
        await MainActor.run { rufen("Erster") }
        await vorleser.aufruf?.value
        await warteAuf("der Stopp nach dem zweiten Klick") { lesen("aufrufe").contains("--stopp") }
        gleich(aufrufe().filter { $0.contains("--markiert") }.count, 1, "der zweite Klick sendet nichts")
        verhalten(modelleDa)
        await MainActor.run { rufen("Erster") }
        await vorleser.aufruf?.value
        gleich(aufrufe().filter { $0.contains("--markiert") }.count, 1, "der dritte Klick liest wieder vor")

        for (kern, soll) in [
            ("echo 'sprechdienst.py: error: unrecognized arguments: --markiert' >&2; exit 2", Texte.vorlesenKernZuAlt),
            ("echo '12:00:01 Mikrofon belegt von zoom.us' >&2; exit 1", "Mikrofon belegt von zoom.us")] {
            verhalten(modelleDa + "\n" + kern)
            rufen("Hallo")
            await vorleser.aufruf?.value
            gleich(hinweise, [soll], "Hinweis: \(soll)")
            hinweise = []
        }
        gleich(einrichtungen, 0, "die Einrichtung öffnet nur ohne Modelle")
        verhalten(#"echo '{"vollstaendig": false}'; exit 3"#)
        rufen("Hallo")
        await vorleser.aufruf?.value
        gleich(einrichtungen, 1, "ohne Modelle öffnet die Einrichtung")
        gleich(hinweise, [], "und kein Hinweis dazu")
        _ = aufrufe()
    }

    /// macOS holt die App für den Dienst nach vorne, sie gibt den Fokus genau einmal zurück
    @MainActor static func fokus() async {
        func nachVorne() { mitte.post(name: NSApplication.didBecomeActiveNotification, object: nil) }
        verhalten(modelleDa)
        zurueckgegeben = 0
        rufen("Hallo")
        gleich(zurueckgegeben, 0, "erst wenn die App vorne ist")
        nachVorne()
        gleich(zurueckgegeben, 1, "dann zurück an das Programm davor")
        nachVorne()
        gleich(zurueckgegeben, 1, "ein Fenster der App behält danach den Fokus")
        await vorleser.aufruf?.value

        appAktiv = true
        rufen(nil)
        appAktiv = false
        gleich(zurueckgegeben, 2, "App schon vorne, Auswahl ohne Text")
        nachVorne()
        gleich(zurueckgegeben, 2, "danach nichts mehr vorgemerkt")

        rufen(nil)
        try? await Task.sleep(for: .seconds(FokusRueckgabe.frist + 0.1))
        nachVorne()
        gleich(zurueckgegeben, 2, "nach der Frist gilt die Vormerkung nicht mehr")

        verhalten(#"echo '{"vollstaendig": false}'; exit 3"#)
        rufen("Hallo")
        await vorleser.aufruf?.value
        nachVorne()
        gleich(zurueckgegeben, 2, "das Fenster der Einrichtung bleibt vorne")
        hinweise = []
        _ = aufrufe()
    }

    static func ohnePython() async {
        verhalten("")
        let python = Kern.bundle.python
        let weg = python.appendingPathExtension("weg")
        try! FileManager.default.moveItem(at: python, to: weg)
        gleich(await ergebnis { try await AktionenAblauf.laut() }, Texte.aktionKernStartetNicht, "Kern ohne Python")
        try! FileManager.default.moveItem(at: weg, to: python)
        gleich(await ergebnis { try await AktionenAblauf.laut() }, "ok", "mit Python wieder")
        // Dem Klon hilft keine neue Installation der App
        AuswahlStand.geteilt.setzen(Auswahl(kern: Kern(ordner: klon, python: weg, imBundle: false),
                                            stimme: "dozent", tempo: "1.0"))
        gleich(await ergebnis { try await AktionenAblauf.sprechen("Hallo", warten: false) },
               Texte.aktionKlonStartetNicht(klon.path), "Klon ohne Python")
    }
}
