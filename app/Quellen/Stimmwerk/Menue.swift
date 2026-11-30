// Menue.swift - Symbol und Menü in der Menüleiste
//
// Jeder Eintrag ruft einen Befehl des Kerns auf (Plan, Abschnitt 10). Welcher Kern, entscheiden
// die Hooks: Zeigen sie auf einen Klon, gehen Probe, Stumm, Stopp, Nochmal, Stimme und Tempo
// dorthin, sonst in das Bundle. Einrichten und Entfernen betreffen immer die Einträge der App.
import AppKit
import ServiceManagement

final class Menue: NSObject, NSMenuDelegate {
    private let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
    private let zustand = Zustand()
    private let einrichtung = EinrichtungsFenster()
    private var kern = Kern.bundle
    private var stimme = Kennung.standardStimme
    /// SPRECHEN_TEMPO, wie es für den Stop-Hook gilt; nil: nicht gesetzt, es gilt der Standard
    private var tempo: String?
    /// pruefen meldet das geltende Tempo als ungültig (Bereich Kennung.tempoBereich)
    private var tempoUngueltig = false
    /// Ob das Tempo gelesen ist; sonst setzt das Menü Tempo kein Häkchen, statt still den
    /// Standard anzuzeigen
    private var tempoBekannt = false
    /// Zählt die Wahlen im Menü: Ein pruefen, das vor der letzten Wahl startete, ist veraltet
    /// (mit ssh in der Gerätewahl dauert es einige Sekunden)
    private var lesung = 0

    private let statuszeile = NSMenuItem(title: Texte.dienstAus, action: nil, keyEquivalent: "")
    private lazy var stummEintrag = eintrag(Texte.stumm, #selector(stummSchalten))
    private let stimmenMenue = NSMenu()
    private let tempoMenue = NSMenu()
    private lazy var anmeldeEintrag = eintrag(Texte.beiAnmeldung, #selector(anmeldungSchalten))

    func starten() {
        zustand.geaendert = { [weak self] in self?.symbolSetzen() }
        zustand.beobachten()
        symbolSetzen()
        item.menu = menueBauen()
        kernBestimmen { hooks in
            // Beim ersten Start ohne eingetragene Hooks: gleich einrichten
            if hooks.isEmpty && !UserDefaults.standard.bool(forKey: Kennung.einrichtungGezeigt) {
                self.einrichten()
            }
        }
    }

    private func eintrag(_ titel: String, _ aktion: Selector, _ taste: String = "") -> NSMenuItem {
        let e = NSMenuItem(title: titel, action: aktion, keyEquivalent: taste)
        e.target = self
        return e
    }

    private func menueBauen() -> NSMenu {
        let menue = NSMenu()
        menue.delegate = self
        statuszeile.isEnabled = false
        menue.addItem(statuszeile)
        menue.addItem(.separator())
        menue.addItem(stummEintrag)
        menue.addItem(eintrag(Texte.stopp, #selector(stopp)))
        menue.addItem(eintrag(Texte.nochmal, #selector(nochmal)))
        let stimmen = NSMenuItem(title: Texte.stimme, action: nil, keyEquivalent: "")
        stimmen.submenu = stimmenMenue
        menue.addItem(stimmen)
        let tempi = NSMenuItem(title: Texte.tempo, action: nil, keyEquivalent: "")
        tempi.submenu = tempoMenue
        menue.addItem(tempi)
        menue.addItem(eintrag(Texte.probeSprechen, #selector(probe), "p"))
        menue.addItem(.separator())
        let modus = NSMenuItem(title: Texte.gespraechsmodus, action: nil, keyEquivalent: "")
        let modusMenue = NSMenu()
        modusMenue.addItem(eintrag(Texte.einrichten, #selector(einrichten)))
        modusMenue.addItem(eintrag(Texte.pruefen, #selector(pruefen)))
        modusMenue.addItem(eintrag(Texte.entfernen, #selector(entfernen)))
        modus.submenu = modusMenue
        menue.addItem(modus)
        menue.addItem(eintrag(Texte.dienstBeenden, #selector(dienstBeenden)))
        menue.addItem(.separator())
        menue.addItem(anmeldeEintrag)
        menue.addItem(eintrag(Texte.protokollOeffnen, #selector(protokoll)))
        menue.addItem(eintrag(Texte.ueber, #selector(ueber)))
        menue.addItem(eintrag(Texte.updates, #selector(updates)))
        menue.addItem(.separator())
        menue.addItem(eintrag(Texte.appBeenden, #selector(beenden), "q"))
        return menue
    }

    private func symbolSetzen() {
        item.button?.image = Symbol.orgelpfeifen(zustand.lage, stumm: zustand.stumm)
    }

    // MARK: Menü geht auf

    func menuWillOpen(_ menu: NSMenu) {
        guard menu === item.menu else { return }
        zustand.lesen()
        stummEintrag.state = zustand.stumm ? .on : .off
        anmeldeEintrag.state = SMAppService.mainApp.status == .enabled ? .on : .off
        stimmenMenue.removeAllItems()
        for name in kern.stimmen {
            let e = eintrag(name, #selector(stimmeWaehlen(_:)))
            e.state = name == stimme ? .on : .off
            stimmenMenue.addItem(e)
        }
        tempoMenueFuellen()
        Zustand.status { [weak self] status in self?.statuszeileSetzen(status) }
    }

    private static func gleich(_ a: Double, _ b: Double) -> Bool { abs(a - b) < 0.001 }
    private static let standardTempo = Double(Kennung.probeTempo) ?? 1.1

    /// Neun Werte aus Kennung.tempoWerte; ein Wert außerhalb der Liste als eigener Eintrag
    /// darunter, nicht anklickbar (ohne action schaltet NSMenu ihn aus)
    private func tempoMenueFuellen() {
        tempoMenue.removeAllItems()
        // nil: nicht gesetzt, also der Standard; gesetzt, aber keine Zahl: kein Eintrag passt
        let geltend: Double? = tempo.map { Double($0) } ?? Menue.standardTempo
        var getroffen = false
        for text in Kennung.tempoWerte {
            let wert = Double(text) ?? 0
            let standard = Menue.gleich(wert, Menue.standardTempo)
            let e = eintrag(Texte.tempoEintrag(wert, standard: standard),
                            #selector(tempoWaehlen(_:)))
            e.representedObject = text
            let trifft = geltend.map { Menue.gleich($0, wert) } ?? false
            let an = tempoBekannt && !tempoUngueltig && trifft
            e.state = an ? .on : .off
            getroffen = getroffen || an
            tempoMenue.addItem(e)
        }
        if tempoBekannt, let tempo, tempoUngueltig || !getroffen {
            tempoMenue.addItem(.separator())
            let titel = tempoUngueltig ? Texte.tempoUngueltig(tempo) : Texte.tempoVonHand(tempo)
            let e = NSMenuItem(title: titel, action: nil, keyEquivalent: "")
            e.state = tempoUngueltig ? .off : .on
            tempoMenue.addItem(e)
        }
    }

    private func statuszeileSetzen(_ status: [String: Any]?) {
        guard let status, status["ok"] as? Bool == true else {
            statuszeile.title = Texte.dienstAus
            return
        }
        let lage: String
        switch (status["zustand"] as? String, status["spricht"] as? Bool) {
        case ("bereit", true): lage = Texte.dienstSpricht
        case ("bereit", _): lage = Texte.dienstBereit
        case ("lädt", _): lage = Texte.dienstLaedt
        default: lage = Texte.dienstFehler
        }
        let version = status["version"] as? String ?? ""
        let ausApp = (status["kern"] as? String ?? "").contains(".app/Contents/Resources/")
        statuszeile.title = [lage, version, ausApp ? Texte.ausDerApp : Texte.ausDemKlon]
            .filter { !$0.isEmpty }.joined(separator: " · ")
    }

    /// Welcher Kern spricht: der, auf den die Hooks zeigen (pruefen --json, hooks_kern), sonst
    /// das Bundle. Dazu Stimme und Tempo aus den Zeilen von pruefen
    private func kernBestimmen(fertig: @escaping ([String]) -> Void = { _ in }) {
        let bundle = Kern.bundle
        let start = lesung
        Aufruf.starten(bundle.prozess(bundle.hookSkript, ["pruefen", "--json"])) { lauf in
            let json = lauf.json
            let hooks = json["hooks_kern"] as? [String] ?? []
            self.kern = hooks.count == 1 ? (Kern.zuSkript(hooks[0]) ?? bundle) : bundle
            // Nach einer Wahl im Menü zeigt dieses Ergebnis einen alten Stand
            if self.lesung == start {
                self.einstellungenLesen(json)
            }
            fertig(hooks)
        }
    }

    /// Stimme und Tempo aus den Zeilen unter Variable; nur Zeilen der Stufe ok, Fehler zum Tempo
    /// stehen im Bereich Kennung.tempoBereich
    private func einstellungenLesen(_ json: [String: Any]) {
        stimme = Kennung.standardStimme
        tempo = nil
        tempoUngueltig = false
        guard let zeilen = json["zeilen"] as? [[String: Any]] else {
            tempoBekannt = false
            return
        }
        tempoBekannt = true
        for zeile in zeilen {
            let text = zeile["text"] as? String ?? ""
            let bereich = zeile["bereich"] as? String
            let stufe = zeile["stufe"] as? String
            if bereich == Kennung.tempoBereich, stufe == "fehler" {
                tempoUngueltig = true
            }
            guard bereich == "Variable", stufe == "ok" else { continue }
            if text.hasPrefix("SPRECHEN_STIMME=") {
                stimme = String(text.dropFirst("SPRECHEN_STIMME=".count))
            } else if text.hasPrefix("SPRECHEN_TEMPO=") {
                tempo = String(text.dropFirst("SPRECHEN_TEMPO=".count))
            }
        }
    }

    /// Ergebnis von einstellen --json: der Wert, der danach für den Stop-Hook gilt (nil: nicht
    /// gesetzt), und ob er der gewählte ist. Ein Kern vor v0.28.0 liefert kein gilt; dann gilt
    /// der gewählte Wert, wenn nichts überstimmt, sonst bleibt der bisherige
    private static func eingestellt(_ json: [String: Any], gewaehlt: String?,
                                    bisher: String?) -> (gilt: String?, wirkt: Bool) {
        let quellen = json["ueberstimmt"] as? [String] ?? []
        let gilt = json.keys.contains("gilt") ? json["gilt"] as? String
            : (quellen.isEmpty ? gewaehlt : bisher)
        return (gilt, gilt == gewaehlt)
    }

    // MARK: Einträge

    private func hook(_ argumente: [String], fertig: ((Lauf) -> Void)? = nil) {
        Aufruf.starten(kern.prozess(kern.hookSkript, argumente)) { lauf in
            if let fertig {
                fertig(lauf)
            } else if lauf.rc != 0 {
                self.melden(Texte.fehlerTitel, lauf.meldung)
            }
        }
    }

    @objc private func stummSchalten() { hook(["taste-stumm"]) }
    @objc private func stopp() { hook(["taste-stopp"]) }
    @objc private func nochmal() { hook(["nochmal"]) }

    @objc private func stimmeWaehlen(_ sender: NSMenuItem) {
        let name = sender.title
        lesung += 1
        hook(["einstellen", "SPRECHEN_STIMME=\(name)", "--json"]) { lauf in
            guard lauf.rc == 0 else { return self.melden(Texte.fehlerTitel, lauf.meldung) }
            let json = lauf.json
            let (gilt, wirkt) = Menue.eingestellt(json, gewaehlt: name, bisher: self.stimme)
            self.stimme = gilt ?? Kennung.standardStimme
            let quellen = json["ueberstimmt"] as? [String] ?? []
            if !wirkt && !quellen.isEmpty {
                self.melden(Texte.ueberstimmt, Texte.ueberstimmtText(Texte.dieStimme, quellen))
            }
        }
    }

    /// Der Standard entfernt die Zeile, damit das Gerät einer späteren Änderung des Standards
    /// folgt. Gilt das neue Tempo, spielt die Probe: Wer ein Tempo wählt, will es hören
    @objc private func tempoWaehlen(_ sender: NSMenuItem) {
        guard let text = sender.representedObject as? String else { return }
        let standard = Double(text).map { Menue.gleich($0, Menue.standardTempo) } ?? false
        if standard && tempoBekannt && tempo == nil { return }  // gilt schon
        let gewaehlt: String? = standard ? nil : text
        lesung += 1
        hook(["einstellen", "SPRECHEN_TEMPO=\(gewaehlt ?? "")", "--json"]) { lauf in
            guard lauf.rc == 0 else { return self.melden(Texte.fehlerTitel, lauf.meldung) }
            let json = lauf.json
            let (gilt, wirkt) = Menue.eingestellt(json, gewaehlt: gewaehlt, bisher: self.tempo)
            self.tempo = gilt
            if wirkt {
                self.tempoBekannt = true
                self.tempoUngueltig = false
                self.probe()
                return
            }
            let quellen = json["ueberstimmt"] as? [String] ?? []
            if !quellen.isEmpty {
                self.melden(Texte.ueberstimmt, gewaehlt == nil
                    ? Texte.ueberstimmtEntferntText(Texte.dasTempo, quellen)
                    : Texte.ueberstimmtText(Texte.dasTempo, quellen))
            }
        }
    }

    /// Tempo der Probe: das geltende, solange es gelesen und gültig ist
    private var probeTempo: String {
        guard tempoBekannt, !tempoUngueltig, let tempo else { return Kennung.probeTempo }
        return tempo
    }

    @objc private func probe() {
        Aufruf.starten(kern.sprechen(["-v", stimme, "-t", probeTempo,
                                      "--lauter", Kennung.probeLauter, Texte.probeSatz])) { lauf in
            if lauf.rc != 0 { self.melden(Texte.fehlerTitel, lauf.meldung) }
        }
    }

    @objc private func einrichten() {
        UserDefaults.standard.set(true, forKey: Kennung.einrichtungGezeigt)
        einrichtung.zeigen { [weak self] in self?.kernBestimmen() }
    }

    @objc private func pruefen() {
        hook(["pruefen", "--json"]) { lauf in
            let json = lauf.json
            let zeilen = (json["zeilen"] as? [[String: Any]] ?? []).map { z -> String in
                let vorsatz = ["fehler": "FEHLER: ", "hinweis": "Hinweis: "][z["stufe"] as? String ?? ""]
                return "\(z["bereich"] ?? ""): \(vorsatz ?? "")\(z["text"] ?? "")"
            }
            let probleme = json["probleme"] as? Int ?? 0
            self.melden(Texte.pruefenTitel,
                        ([probleme == 0 ? Texte.pruefenAllesDa : Texte.pruefenProbleme(probleme)]
                         + zeilen).joined(separator: "\n"))
        }
    }

    @objc private func entfernen() {
        let bundle = Kern.bundle
        Aufruf.starten(bundle.prozess(bundle.hookSkript, ["austragen", "--json"])) { lauf in
            let json = lauf.json
            guard json["aenderung"] as? Bool == true else {
                return self.melden(Texte.entfernenTitel,
                                   json.isEmpty ? lauf.meldung : Texte.entfernenNichts)
            }
            let alarm = NSAlert()
            alarm.messageText = Texte.entfernenTitel
            alarm.informativeText = Texte.entfernenText
            alarm.addButton(withTitle: Texte.entfernen.replacingOccurrences(of: " …", with: ""))
            alarm.addButton(withTitle: Texte.abbrechen)
            NSApp.activate(ignoringOtherApps: true)
            guard alarm.runModal() == .alertFirstButtonReturn else { return }
            let pruefwert = json["pruefwert"] as? String ?? ""
            Aufruf.starten(bundle.prozess(bundle.hookSkript,
                                          ["austragen", "--anwenden", pruefwert, "--json"])) { lauf in
                self.melden(lauf.rc == 0 ? Texte.entfernt : Texte.fehlerTitel,
                            lauf.rc == 0 ? "" : lauf.meldung)
                self.kernBestimmen()
            }
        }
    }

    @objc private func dienstBeenden() {
        Aufruf.starten(kern.sprechen(["--beenden"])) { _ in self.zustand.lesen() }
    }

    @objc private func anmeldungSchalten() {
        do {
            if SMAppService.mainApp.status == .enabled {
                try SMAppService.mainApp.unregister()
            } else {
                try SMAppService.mainApp.register()
            }
        } catch {
            melden(Texte.fehlerTitel, error.localizedDescription)
        }
    }

    @objc private func protokoll() {
        let datei = Kennung.protokoll
        let ziel = FileManager.default.fileExists(atPath: datei.path)
            ? datei : datei.deletingLastPathComponent()
        NSWorkspace.shared.open(ziel)
    }

    private var version: String {
        Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? ""
    }

    @objc private func ueber() {
        let alarm = NSAlert()
        alarm.messageText = "Stimmwerk \(version)"
        alarm.informativeText = Texte.ueberText
        alarm.addButton(withTitle: Texte.ok)
        alarm.addButton(withTitle: Texte.quelltext)
        NSApp.activate(ignoringOtherApps: true)
        if alarm.runModal() == .alertSecondButtonReturn {
            NSWorkspace.shared.open(URL(string: "\(Kennung.repo)/releases/tag/v\(version)")!)
        }
    }

    /// Auf Klick einmal die GitHub-API; sonst ruft die App nichts im Netz auf
    @objc private func updates() {
        var anfrage = URLRequest(url: URL(string: Kennung.neuesteRelease)!)
        anfrage.setValue("application/vnd.github+json", forHTTPHeaderField: "Accept")
        anfrage.timeoutInterval = 15
        URLSession.shared.dataTask(with: anfrage) { daten, _, _ in
            let json = daten.flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: Any] }
            DispatchQueue.main.async { self.updateMelden(json) }
        }.resume()
    }

    private func updateMelden(_ json: [String: Any]?) {
        guard let tag = json?["tag_name"] as? String, let seite = json?["html_url"] as? String else {
            return melden(Texte.fehlerTitel, Texte.updatesFehler)
        }
        let neu = String(tag.dropFirst(tag.hasPrefix("v") ? 1 : 0))
        guard neu.compare(version, options: .numeric) == .orderedDescending else {
            return melden(Texte.aktuell, "")
        }
        let brew = FileManager.default.fileExists(atPath: Kennung.caskOrdner)
        let alarm = NSAlert()
        alarm.messageText = Texte.neuer(neu)
        alarm.informativeText = brew ? "\(Texte.neuerBrew)\n\(Kennung.brewUpgrade)" : Texte.neuerLaden
        alarm.addButton(withTitle: Texte.ok)
        alarm.addButton(withTitle: Texte.zurRelease)
        NSApp.activate(ignoringOtherApps: true)
        if alarm.runModal() == .alertSecondButtonReturn {
            NSWorkspace.shared.open(URL(string: seite)!)
        }
    }

    @objc private func beenden() { NSApp.terminate(nil) }

    private func melden(_ titel: String, _ text: String) {
        let alarm = NSAlert()
        alarm.messageText = titel
        alarm.informativeText = text
        alarm.addButton(withTitle: Texte.ok)
        NSApp.activate(ignoringOtherApps: true)
        alarm.runModal()
    }
}
