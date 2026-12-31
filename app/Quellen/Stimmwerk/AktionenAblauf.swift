// AktionenAblauf.swift - Was die Aktionen für die Kurzbefehle-App am Kern aufrufen
//
// Das Sprechen nimmt den Kern, die Stimme und das Tempo des Menüs (AuswahlStand); beim Kaltstart
// wartet es, bis das Menü sie bestimmt hat. Die übrigen Aktionen starten keinen Dienst und nehmen
// deshalb immer den Kern im Bundle: Er ist so neu wie die Aktionen selbst. Nichts hier läuft über
// den Hauptthread, sonst hielte ein offener Dialog der App jede Aktion auf.
import AppIntents
import Foundation

/// Ein Satz, den die Kurzbefehle-App als Fehler der Aktion zeigt
struct AktionFehler: Error, Equatable, CustomLocalizedStringResourceConvertible {
    let satz: String

    var localizedStringResource: LocalizedStringResource { "\(satz)" }
}

/// Kern, Stimme und Tempo, mit denen auch „Probe sprechen“ im Menü spricht
struct Auswahl: Equatable, Sendable {
    let kern: Kern
    let stimme: String
    let tempo: String
}

/// Letzte Auswahl des Menüs, für die Aktionen von jedem Thread aus lesbar
final class AuswahlStand: @unchecked Sendable {
    static let geteilt = AuswahlStand()

    private let sperre = NSLock()
    private var auswahl: Auswahl?
    private var gerufen = false

    func setzen(_ neu: Auswahl) { sperre.withLock { auswahl = neu } }

    /// Ob seit dem Start der App eine Aktion lief; dann hat wohl sie die App gestartet
    var aktionGerufen: Bool { sperre.withLock { gerufen } }
    func aktionBeginnt() { sperre.withLock { gerufen = true } }

    /// Die Auswahl, sobald das Menü sie kennt; nil, wenn das länger als frist dauert
    func abwarten(_ frist: TimeInterval) async throws -> Auswahl? {
        let ende = ContinuousClock.now + .seconds(frist)
        while true {
            if let auswahl = sperre.withLock({ auswahl }) { return auswahl }
            if ContinuousClock.now >= ende { return nil }
            try await Task.sleep(for: .milliseconds(50))
        }
    }
}

enum AktionenAblauf {
    /// markiert: Text aus einem anderen Programm (Vorlesen.swift), der Kern spricht ihn sofort.
    /// Gibt zurück, ob dafür erst das Modell lädt
    @discardableResult
    static func sprechen(_ text: String, warten: Bool, markiert: Bool = false,
                         frist: TimeInterval = Kennung.aktionKernFrist) async throws -> Bool {
        AuswahlStand.geteilt.aktionBeginnt()
        guard let auswahl = try await AuswahlStand.geteilt.abwarten(frist) else {
            throw AktionFehler(satz: Texte.aktionKernUnbekannt)
        }
        let kern = auswahl.kern
        // Ohne Modelle nähme der Dienst den Auftrag an und scheiterte erst danach, unbemerkt
        let modelle = try await lauf(kern.prozess(kern.modelleSkript, ["pruefen", "--json"]))
        guard let da = modelle.json["vollstaendig"] as? Bool else { throw fehler(modelle, kern) }
        guard da else { throw AktionFehler(satz: Texte.aktionModelleFehlen) }

        let quelle = (markiert ? Kennung.markiertQuelle : Kennung.aktionQuelle) + UUID().uuidString
        let p = kern.sprechen(["-v", auswahl.stimme, "-t", auswahl.tempo,
                               "--lauter", Kennung.probeLauter, "--quelle", quelle]
                              + (warten ? ["--warten"] : [])
                              + (markiert ? [Kennung.markiertOption] : []))
        do {
            let ergebnis = try await lauf(p, eingabe: Data(text.utf8))
            // Der Klon, auf den die Hooks zeigen, kann älter sein als die App
            if markiert, ergebnis.rc == 2, ergebnis.meldung.contains(Kennung.markiertOption) {
                throw AktionFehler(satz: Texte.vorlesenKernZuAlt)
            }
            try pruefen(ergebnis, kern)
            return markiert && ergebnis.aus.contains(Kennung.markiertLaedt)
        } catch let abbruch as CancellationError {
            // Der Auftrag kann schon angenommen sein. Erst jetzt, nach dem Ende des Aufrufs:
            // Ein Stopp davor träfe ihn noch nicht
            Aufruf.starten(kern.sprechen(["--stopp", "--quelle", quelle]), auf: .global()) { _ in }
            throw abbruch
        }
    }

    static func stoppen() async throws {
        try pruefen(await hook(["taste-stopp"]))
    }

    static func pausieren(_ wahl: PauseWahl) async throws {
        let option: String
        switch wahl {
        case .pause: option = "--pause"
        case .weiter: option = "--weiter"
        case .umschalten: option = "--pause-umschalten"
        }
        AuswahlStand.geteilt.aktionBeginnt()
        let ergebnis = try await lauf(Kern.bundle.sprechen([option, "--json"]))
        // Klingt nichts, gibt es nichts anzuhalten: Eine Automation soll daran nicht scheitern
        if ergebnis.json["grund"] as? String == Kennung.pauseLeer { return }
        try pruefen(ergebnis)
    }

    static func stumm(_ dauer: Measurement<UnitDuration>) async throws {
        guard let minuten = minuten(dauer) else {
            throw AktionFehler(satz: Texte.aktionDauerGrenzen)
        }
        try pruefen(await hook(["taste-stumm", "\(minuten)\(Kennung.stummEinheit)"]))
    }

    static func laut() async throws {
        try pruefen(await hook(["taste-laut"]))
    }

    static func lautstaerke(_ prozent: Double) async throws {
        // Aus einer Variable des Kurzbefehls kann jede Zahl kommen, auch NaN
        guard prozent >= 0, prozent <= 100 else {
            throw AktionFehler(satz: Texte.aktionLautstaerkeGrenzen)
        }
        try pruefen(await hook(["lautstaerke", "\(Int(prozent.rounded()))", "--json"]))
    }

    /// Ganze Minuten, aufgerundet; nil außerhalb der Grenzen des Kerns (STUMM_DAUER_GRENZEN im
    /// Hook-Skript), der dort nur „ist keine Dauer“ sagte. Der Abzug fängt Reste beim Umrechnen
    /// ab: 1,1 Stunden sind als Double etwas mehr als 66 Minuten
    static func minuten(_ dauer: Measurement<UnitDuration>) -> Int? {
        let wert = dauer.converted(to: .minutes).value
        let rest = 1e-6
        guard wert >= Double(Kennung.stummMinutenGrenzen.lowerBound) - rest,
              wert <= Double(Kennung.stummMinutenGrenzen.upperBound) + rest else { return nil }
        return Int((wert - rest).rounded(.up))
    }

    private static func hook(_ argumente: [String]) async throws -> Lauf {
        AuswahlStand.geteilt.aktionBeginnt()
        return try await lauf(Kern.bundle.prozess(Kern.bundle.hookSkript, argumente))
    }

    private static func pruefen(_ lauf: Lauf, _ kern: Kern = .bundle) throws {
        if lauf.rc != 0 { throw fehler(lauf, kern) }
    }

    /// Satz des Kerns ohne die Uhrzeit, mit der sprechdienst.py seine Meldungen beginnt
    private static func fehler(_ lauf: Lauf, _ kern: Kern) -> AktionFehler {
        if lauf.rc == Lauf.nichtGestartet {
            return AktionFehler(satz: kern.imBundle ? Texte.aktionKernStartetNicht
                : Texte.aktionKlonStartetNicht(kern.ordner.path))
        }
        let satz = lauf.meldung.replacingOccurrences(of: #"^\d\d:\d\d:\d\d "#, with: "",
                                                     options: .regularExpression)
        return AktionFehler(satz: satz)
    }

    /// Den Prozess ausführen; bricht der Nutzer den Kurzbefehl ab, endet er, und der Aufruf wirft
    /// CancellationError
    private static func lauf(_ p: Process, eingabe: Data? = nil) async throws -> Lauf {
        let abbruch = Abbruch(p)
        let ergebnis = await withTaskCancellationHandler {
            await withCheckedContinuation { weiter in
                Aufruf.starten(p, eingabe: eingabe, auf: .global(),
                               gestartet: { abbruch.gestartet() }) { weiter.resume(returning: $0) }
            }
        } onCancel: {
            abbruch.abbrechen()
        }
        try Task.checkCancellation()
        return ergebnis
    }
}

/// Beendet einen Prozess höchstens dann, wenn er läuft: terminate vor dem Start beendet die App
private final class Abbruch: @unchecked Sendable {
    private let sperre = NSLock()
    private let prozess: Process
    private var laeuft = false
    private var abgebrochen = false

    init(_ prozess: Process) { self.prozess = prozess }

    func gestartet() {
        sperre.withLock {
            laeuft = true
            if abgebrochen { prozess.terminate() }
        }
    }

    func abbrechen() {
        sperre.withLock {
            abgebrochen = true
            if laeuft { prozess.terminate() }
        }
    }
}
