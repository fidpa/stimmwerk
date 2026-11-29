// Menue.swift - Symbol und Menü in der Menüleiste
//
// Jeder Eintrag ruft einen Befehl des Kerns auf (Plan, Abschnitt 10). Welcher Kern, entscheiden
// die Hooks: Zeigen sie auf einen Klon, gehen Probe, Stumm, Stopp, Nochmal und Stimme dorthin,
// sonst in das Bundle. Einrichten und Entfernen betreffen immer die Einträge der App.
import AppKit
import ServiceManagement

final class Menue: NSObject, NSMenuDelegate {
    private let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
    private let zustand = Zustand()
    private let einrichtung = EinrichtungsFenster()
    private var kern = Kern.bundle
    private var stimme = Kennung.standardStimme

    private let statuszeile = NSMenuItem(title: Texte.dienstAus, action: nil, keyEquivalent: "")
    private lazy var stummEintrag = eintrag(Texte.stumm, #selector(stummSchalten))
    private let stimmenMenue = NSMenu()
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
        Zustand.status { [weak self] status in self?.statuszeileSetzen(status) }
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
    /// das Bundle. Dazu die eingestellte Stimme aus den Zeilen von pruefen
    private func kernBestimmen(fertig: @escaping ([String]) -> Void = { _ in }) {
        let bundle = Kern.bundle
        Aufruf.starten(bundle.prozess(bundle.hookSkript, ["pruefen", "--json"])) { lauf in
            let json = lauf.json
            let hooks = json["hooks_kern"] as? [String] ?? []
            self.kern = hooks.count == 1 ? (Kern.zuSkript(hooks[0]) ?? bundle) : bundle
            self.stimme = Kennung.standardStimme
            for zeile in json["zeilen"] as? [[String: Any]] ?? [] {
                let text = zeile["text"] as? String ?? ""
                if zeile["bereich"] as? String == "Variable", text.hasPrefix("SPRECHEN_STIMME=") {
                    self.stimme = String(text.dropFirst("SPRECHEN_STIMME=".count))
                }
            }
            fertig(hooks)
        }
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
        hook(["einstellen", "SPRECHEN_STIMME=\(name)", "--json"]) { lauf in
            guard lauf.rc == 0 else { return self.melden(Texte.fehlerTitel, lauf.meldung) }
            self.stimme = name
            let quellen = lauf.json["ueberstimmt"] as? [String] ?? []
            if !quellen.isEmpty {
                self.melden(Texte.ueberstimmt, Texte.ueberstimmtText(quellen))
            }
        }
    }

    @objc private func probe() {
        Aufruf.starten(kern.sprechen(["-v", stimme, "-t", Kennung.probeTempo,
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
