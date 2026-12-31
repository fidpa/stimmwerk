// Einrichtung.swift - Fenster „Stimmwerk einrichten“ in fünf Schritten
//
// Mac prüfen, Modelle laden, Hörprobe, Gesprächsmodus eintragen, fertig (Plan, Abschnitt 9).
// Was geprüft und geschrieben wird, entscheidet der Kern im Bundle: modelle.py pruefen und
// laden, claude_sprechen.py einstellen und eintragen, je mit --json. Das Fenster zeigt nur an.
import AppKit
import SwiftUI

final class EinrichtungsModell: ObservableObject {
    let kern = Kern.bundle
    /// Nach dem Eintragen oder Behalten: Das Menü bestimmt den Kern neu
    var erledigt: (() -> Void)?

    @Published var schritt = 0

    // Mac prüfen
    @Published var ortGut = true
    @Published var freiGB = 0.0
    @Published var platzGut = true
    @Published var claudeDa = true

    // Modelle
    @Published var modelleDa: Bool?
    @Published var laedt = false
    @Published var geladen = 0.0
    @Published var gesamt = 0.0
    @Published var modellFehler = ""
    private var ladeProzess: Process?

    // Hörprobe
    @Published var stimme = Kennung.standardStimme
    @Published var probeLaeuft = false
    @Published var probeFehler = ""
    /// Stimme nicht gespeichert oder überstimmt. Eigenes Feld, weil der Schritt danach schon den
    /// Plan holt und meldung leert
    @Published var stimmeHinweis = ""
    var stimmen: [String] { kern.stimmen }

    // Gesprächsmodus
    @Published var immerAn = true
    @Published var ansageWarten = false
    /// Hook MessageDisplay (eintragen --anzeige): aus, weil er das Terminal bremst
    @Published var anzeige = false
    @Published var plan: [String] = []
    @Published var planUmstellen: [String] = []
    @Published var konflikt = false
    @Published var meldung = ""
    @Published var arbeitet = false
    @Published var behalten = false
    /// Der letzte Plan kam ohne Prüfwert zurück; das Fenster bietet dann „Erneut versuchen“
    @Published private(set) var planFehlt = false
    /// Prüfwerte zum gezeigten Plan. Leer sperren sie die Knöpfe: Der Kern schriebe mit einem
    /// leeren Wert ungeprüft
    @Published private(set) var pruefwert = ""
    @Published private(set) var pruefwertUmstellen = ""
    /// Anfragen nach dem Plan, gezählt, und die jüngste, deren Antwort gilt
    private var planAnfrage = 0
    private var planStand = 0

    func macPruefen() {
        let pfad = Bundle.main.bundlePath
        ortGut = !pfad.contains("/AppTranslocation/") && !pfad.hasPrefix("/Volumes/")
        let werte = try? FileManager.default.homeDirectoryForCurrentUser.resourceValues(
            forKeys: [.volumeAvailableCapacityForImportantUsageKey])
        let frei = werte?.volumeAvailableCapacityForImportantUsage ?? 0
        freiGB = Double(frei) / 1e9
        claudeDa = FileManager.default.fileExists(atPath: Kennung.claudeOrdner.path)
            || Kennung.claudeOrte.contains { FileManager.default.isExecutableFile(atPath: $0) }
        Aufruf.starten(kern.prozess(kern.modelleSkript, ["pruefen", "--json"])) { lauf in
            self.modelleDa = lauf.json["vollstaendig"] as? Bool ?? false
            self.platzGut = self.modelleDa == true || frei >= Kennung.platzNoetig
        }
    }

    var macGut: Bool { ortGut && platzGut && modelleDa != nil }

    func modelleLaden() {
        laedt = true
        modellFehler = ""
        let p = kern.prozess(kern.modelleSkript, ["laden", "--json"])
        ladeProzess = p
        Aufruf.zeilenweise(p, zeile: { ereignis in
            switch ereignis["ereignis"] as? String {
            case "start", "fortschritt":
                self.gesamt = (ereignis["gesamt"] as? Double) ?? self.gesamt
                self.geladen = (ereignis["geladen"] as? Double) ?? 0
            case "fehler":
                self.modellFehler = ereignis["meldung"] as? String ?? ""
            default:
                break
            }
        }, fertig: { lauf in
            self.laedt = false
            self.ladeProzess = nil
            if lauf.rc == 0 {
                self.modelleDa = true
            } else if self.modellFehler.isEmpty && lauf.rc != 130 {
                self.modellFehler = lauf.meldung
            }
        })
    }

    /// Wie Strg-C im Terminal: modelle.py endet mit 130, die angefangene Datei verfällt
    func ladenAbbrechen() { ladeProzess?.interrupt() }

    func probe() {
        probeLaeuft = true
        probeFehler = ""
        let p = kern.sprechen(["--warten", "-v", stimme, "-t", Kennung.probeTempo,
                               "--lauter", Kennung.probeLauter, Texte.probeSatz])
        Aufruf.starten(p) { lauf in
            self.probeLaeuft = false
            if lauf.rc != 0 { self.probeFehler = lauf.meldung }
        }
    }

    func stimmeSpeichern() {
        let name = stimme
        stimmeHinweis = ""
        Aufruf.starten(kern.prozess(kern.hookSkript,
                                    ["einstellen", "SPRECHEN_STIMME=\(name)", "--json"])) { lauf in
            guard lauf.rc == 0 else {
                self.stimmeHinweis = Texte.stimmeNichtGespeichert(lauf.meldung)
                return
            }
            let quellen = lauf.json["ueberstimmt"] as? [String] ?? []
            if !Menue.eingestellt(lauf.json, gewaehlt: name, bisher: nil).wirkt && !quellen.isEmpty {
                self.stimmeHinweis = Texte.ueberstimmtText(Texte.dieStimme, quellen)
            }
        }
    }

    private var optionen: [String] {
        (immerAn ? ["--immer-an"] : []) + (ansageWarten ? ["--ansage-warten"] : [])
            + (anzeige ? ["--anzeige"] : [])
    }

    /// Plan holen, ohne zu schreiben; bei einer anderen Installation auch den Plan mit
    /// --umstellen, damit der Nutzer sieht, was das ändert. nachFehler lässt die Meldung eines
    /// gescheiterten Eintragens stehen. Antworten können sich überholen: Es gilt nur eine, deren
    /// Schalter noch so stehen und nach der keine jüngere kam
    func planHolen(nachFehler: Bool = false) {
        if !nachFehler { meldung = "" }
        planFehlt = false
        pruefwert = ""
        pruefwertUmstellen = ""
        planAnfrage += 1
        let anfrage = planAnfrage, eingabe = optionen
        Aufruf.starten(kern.prozess(kern.hookSkript, ["eintragen"] + eingabe + ["--json"])) { lauf in
            guard eingabe == self.optionen, anfrage > self.planStand else { return }
            self.planStand = anfrage
            // Eine ältere Antwort zu denselben Schaltern kann schon einen Fehler gemeldet haben
            if !nachFehler { self.meldung = "" }
            let json = lauf.json
            self.pruefwert = json["pruefwert"] as? String ?? ""
            self.planFehlt = self.pruefwert.isEmpty
            self.plan = Self.zeilen(json)
            let konflikte = json["konflikte"] as? [String] ?? []
            self.konflikt = konflikte.contains { $0.contains("andere Installation") }
            if !self.konflikt && !konflikte.isEmpty {
                self.meldung = konflikte.joined(separator: "\n")
            } else if konflikte.isEmpty && lauf.rc != 0 {
                self.meldung = lauf.meldung
            }
            if self.konflikt {
                let p = self.kern.prozess(self.kern.hookSkript,
                                          ["eintragen"] + eingabe + ["--umstellen", "--json"])
                Aufruf.starten(p) { lauf in
                    guard eingabe == self.optionen, anfrage == self.planStand else { return }
                    self.planUmstellen = Self.zeilen(lauf.json)
                    // Auch mit Konflikten kommt ein Prüfwert, umstellen ließe sich trotzdem nicht
                    if lauf.rc == 0, let wert = lauf.json["pruefwert"] as? String, !wert.isEmpty {
                        self.pruefwertUmstellen = wert
                        return
                    }
                    self.planFehlt = true
                    let konflikte = lauf.json["konflikte"] as? [String] ?? []
                    self.meldung = konflikte.isEmpty ? lauf.meldung : konflikte.joined(separator: "\n")
                }
            }
        }
    }

    private static func zeilen(_ json: [String: Any]) -> [String] {
        let schritte = (json["schritte"] as? [[String: Any]] ?? []).map {
            "\($0["ereignis"] ?? ""): \($0["aktion"] ?? "")"
        }
        let link = (json["link"] as? [String: Any]).map { ["Command /sprechen: \($0["aktion"] ?? "")"] }
        return schritte + (link ?? [])
    }

    func eintragen(umstellen: Bool) {
        let wert = umstellen ? pruefwertUmstellen : pruefwert
        guard !arbeitet, !wert.isEmpty else { return }
        arbeitet = true
        meldung = ""
        let argumente = ["eintragen"] + optionen + (umstellen ? ["--umstellen"] : [])
            + ["--anwenden", wert, "--json"]
        Aufruf.starten(kern.prozess(kern.hookSkript, argumente)) { lauf in
            self.arbeitet = false
            let json = lauf.json
            if lauf.rc == 0 {
                self.behalten = false
                self.schritt = 4
                self.erledigt?()
            } else {
                let konflikte = json["konflikte"] as? [String] ?? []
                self.meldung = konflikte.isEmpty ? lauf.meldung : konflikte.joined(separator: "\n")
                self.planHolen(nachFehler: true)
            }
        }
    }

    func behaltenWaehlen() {
        behalten = true
        schritt = 4
        erledigt?()
    }
}

struct EinrichtungsAnsicht: View {
    @ObservedObject var modell: EinrichtungsModell
    let schliessen: () -> Void
    static let groesse = NSSize(width: 560, height: 500)

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            HStack(spacing: 12) {
                ForEach(Texte.schritte.indices, id: \.self) { i in
                    Text(Texte.schritte[i])
                        .fontWeight(i == modell.schritt ? .bold : .regular)
                        .foregroundColor(i == modell.schritt ? .primary : .secondary)
                }
            }
            Divider()
            // Mit offener Änderung oder einer zweiten Installation ist der Inhalt höher als das
            // Fenster; Kopf und Knöpfe darunter bleiben dann stehen
            ScrollView {
                Group {
                    switch modell.schritt {
                    case 0: macPruefen
                    case 1: modelle
                    case 2: hoerprobe
                    case 3: gespraechsmodus
                    default: fertig
                    }
                }
                .frame(maxWidth: .infinity, alignment: .topLeading)
            }
            .frame(maxHeight: .infinity)
            // Jeder Schritt beginnt oben
            .id(modell.schritt)
            Divider()
            HStack {
                if modell.schritt > 0 && modell.schritt < 4 {
                    Button(Texte.zurueck) { modell.schritt -= 1 }
                }
                Spacer()
                if modell.schritt == 4 {
                    Button(Texte.schliessen, action: schliessen).keyboardShortcut(.defaultAction)
                } else if modell.schritt == 3 {
                    gespraechsmodusKnoepfe
                } else {
                    Button(Texte.weiter) { weiter() }
                        .keyboardShortcut(.defaultAction)
                        .disabled(!weiterMoeglich)
                }
            }
        }
        .padding(20)
        .frame(width: Self.groesse.width, height: Self.groesse.height)
        .onAppear { modell.macPruefen() }
    }

    private var weiterMoeglich: Bool {
        switch modell.schritt {
        case 0: return modell.macGut
        case 1: return modell.modelleDa == true
        default: return !modell.probeLaeuft
        }
    }

    private func weiter() {
        if modell.schritt == 2 {
            modell.stimmeSpeichern()
            modell.planHolen()
        }
        modell.schritt += 1
    }

    private func zeile(_ gut: Bool, _ text: String) -> some View {
        HStack(alignment: .top) {
            Image(systemName: gut ? "checkmark.circle" : "exclamationmark.triangle")
            Text(text).fixedSize(horizontal: false, vertical: true)
        }
    }

    private var macPruefen: some View {
        VStack(alignment: .leading, spacing: 10) {
            zeile(modell.ortGut, modell.ortGut ? Texte.ortGut : Texte.ortFalsch)
            zeile(modell.platzGut, modell.platzGut ? Texte.platz(modell.freiGB) : Texte.platzZuWenig)
            zeile(modell.claudeDa, modell.claudeDa ? Texte.claudeDa : Texte.claudeFehlt)
            if !modell.claudeDa {
                Link(Texte.claudeAnleitung, destination: URL(string: Kennung.claudeCodeAnleitung)!)
            }
            if !modell.macGut && modell.modelleDa != nil {
                Button(Texte.erneut) { modell.macPruefen() }
            }
        }
    }

    private var modelle: some View {
        VStack(alignment: .leading, spacing: 10) {
            if modell.modelleDa == true {
                zeile(true, Texte.modelleDa)
            } else {
                Text(Texte.modelleFehlen).fixedSize(horizontal: false, vertical: true)
                if modell.laedt {
                    ProgressView(value: modell.geladen, total: max(modell.gesamt, 1))
                    Text(Texte.modelleStand(modell.geladen / 1e9, modell.gesamt / 1e9))
                        .foregroundColor(.secondary)
                    Text(Texte.modelleAbbruch).font(.footnote).foregroundColor(.secondary)
                    Button(Texte.abbrechen) { modell.ladenAbbrechen() }
                } else {
                    Button(modell.modellFehler.isEmpty ? Texte.modelleLaden : Texte.erneut) {
                        modell.modelleLaden()
                    }
                }
                if !modell.modellFehler.isEmpty {
                    zeile(false, modell.modellFehler)
                }
            }
        }
    }

    private var hoerprobe: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(Texte.probeText).fixedSize(horizontal: false, vertical: true)
            Picker(Texte.stimme, selection: $modell.stimme) {
                ForEach(modell.stimmen, id: \.self) { Text($0).tag($0) }
            }
            .frame(maxWidth: 260)
            HStack {
                Button(Texte.probeSprechen) { modell.probe() }.disabled(modell.probeLaeuft)
                if modell.probeLaeuft { Text(Texte.probeLaeuft).foregroundColor(.secondary) }
            }
            if !modell.probeFehler.isEmpty {
                zeile(false, modell.probeFehler)
            }
        }
    }

    private var gespraechsmodus: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(Texte.zustimmung).fixedSize(horizontal: false, vertical: true)
            Toggle(Texte.immerAn, isOn: $modell.immerAn)
                .onChange(of: modell.immerAn) { modell.planHolen() }
            Text(Texte.immerAnHinweis).font(.footnote).foregroundColor(.secondary)
                .fixedSize(horizontal: false, vertical: true)
            Toggle(Texte.ansageWarten, isOn: $modell.ansageWarten)
                .onChange(of: modell.ansageWarten) { modell.planHolen() }
            Toggle(Texte.anzeige, isOn: $modell.anzeige)
                .onChange(of: modell.anzeige) { modell.planHolen() }
            Text(Texte.anzeigeHinweis).font(.footnote).foregroundColor(.secondary)
                .fixedSize(horizontal: false, vertical: true)
            DisclosureGroup(Texte.aenderungZeigen) {
                VStack(alignment: .leading) {
                    ForEach(modell.konflikt ? modell.planUmstellen : modell.plan, id: \.self) {
                        Text($0).font(.system(.footnote, design: .monospaced))
                    }
                }
            }
            if !modell.stimmeHinweis.isEmpty {
                zeile(false, modell.stimmeHinweis)
            }
            if !modell.meldung.isEmpty {
                zeile(false, modell.meldung)
                if modell.planFehlt {
                    Button(Texte.erneut) { modell.planHolen() }
                }
            }
            if modell.konflikt {
                Text(Texte.andereInstallation).fixedSize(horizontal: false, vertical: true)
            }
        }
    }

    /// In der Fußzeile, damit sie auch bei langem Inhalt zu sehen sind
    @ViewBuilder private var gespraechsmodusKnoepfe: some View {
        if modell.konflikt {
            Button(Texte.behalten) { modell.behaltenWaehlen() }
            Button(Texte.umstellen) { modell.eintragen(umstellen: true) }
                .disabled(modell.arbeitet || modell.pruefwertUmstellen.isEmpty)
        } else {
            Button(Texte.eintragen) { modell.eintragen(umstellen: false) }
                .keyboardShortcut(.defaultAction)
                .disabled(modell.arbeitet || modell.pruefwert.isEmpty)
        }
    }

    private var fertig: some View {
        VStack(alignment: .leading, spacing: 10) {
            if modell.behalten {
                Text(Texte.behaltenText).fixedSize(horizontal: false, vertical: true)
            } else {
                zeile(true, Texte.eingetragen)
            }
            Text(modell.immerAn ? Texte.fertigImmerAn : Texte.fertigSprechen)
                .fixedSize(horizontal: false, vertical: true)
        }
    }
}

/// Das Fenster dazu; eines je App, beim zweiten Aufruf kommt es nach vorn
final class EinrichtungsFenster {
    private var fenster: NSWindow?

    func zeigen(erledigt: @escaping () -> Void) {
        if let fenster {
            NSApp.activate(ignoringOtherApps: true)
            fenster.makeKeyAndOrderFront(nil)
            return
        }
        let modell = EinrichtungsModell()
        modell.erledigt = erledigt
        let fenster = NSWindow(contentRect: NSRect(origin: .zero, size: EinrichtungsAnsicht.groesse),
                               styleMask: [.titled, .closable], backing: .buffered, defer: false)
        fenster.title = Texte.fensterTitel
        fenster.isReleasedWhenClosed = false
        fenster.contentViewController = NSHostingController(
            rootView: EinrichtungsAnsicht(modell: modell) { [weak self] in self?.schliessen() })
        fenster.center()
        NotificationCenter.default.addObserver(forName: NSWindow.willCloseNotification,
                                               object: fenster, queue: .main) {
            [weak self, weak modell] _ in
            // Schwach, weil der Beobachter bleibt: Sonst läge jedes geschlossene Modell bis zum
            // Ende der App im Speicher
            modell?.ladenAbbrechen()
            self?.fenster = nil
        }
        self.fenster = fenster
        NSApp.activate(ignoringOtherApps: true)
        fenster.makeKeyAndOrderFront(nil)
    }

    private func schliessen() { fenster?.close() }
}
