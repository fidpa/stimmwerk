// Aktionen.swift - Aktionen für die Kurzbefehle-App (App Intents)
//
// Jede Aktion ruft einen Befehl des Kerns auf (AktionenAblauf.swift). Titel, Beschreibungen und
// Vorgaben stehen hier als feste Werte und nicht in Texte.swift: Der Bau liest sie aus dem
// Quelltext (appintentsmetadataprocessor in app/bauen.sh), und ein Verweis auf eine andere Datei
// ließe die Aktion ohne Fehler verschwinden.
//
// Angelegte Kurzbefehle hängen an den Kennungen (persistentIdentifier), an den Namen der Angaben
// und an den Rohwerten der Auswahl. Wer eines davon ändert, macht sie unbrauchbar;
// app/bundle_pruefen.py vergleicht alle mit einer Liste.
import AppIntents
import Foundation

enum PauseWahl: String, AppEnum {
    case pause, weiter, umschalten

    static let typeDisplayRepresentation: TypeDisplayRepresentation = "Pause oder Weiter"
    static let caseDisplayRepresentations: [PauseWahl: DisplayRepresentation] = [
        .pause: "Pause", .weiter: "Weiter", .umschalten: "Umschalten",
    ]
}

enum StummWahl: String, AppEnum {
    case stumm, laut

    static let typeDisplayRepresentation: TypeDisplayRepresentation = "Stumm oder laut"
    static let caseDisplayRepresentations: [StummWahl: DisplayRepresentation] = [
        .stumm: "stumm", .laut: "laut",
    ]
}

struct TextSprechen: AppIntent {
    static let persistentIdentifier = "TextSprechen"
    static let title: LocalizedStringResource = "Mit Stimmwerk sprechen"
    static let description = IntentDescription(
        "Spricht einen Text auf diesem Mac, mit der Stimme und dem Tempo aus dem Menü von Stimmwerk. Ist Stimmwerk stumm, bleibt es still.")

    @Parameter(title: "Text", inputOptions: String.IntentInputOptions(multiline: true))
    var text: String

    @Parameter(title: "Warten bis zum Ende",
               description: "Der Kurzbefehl läuft erst weiter, wenn der Text gesprochen ist.",
               default: false)
    var warten: Bool

    static var parameterSummary: some ParameterSummary {
        Summary("Sprich \(\.$text) mit Stimmwerk") { \.$warten }
    }

    func perform() async throws -> some IntentResult {
        try await AktionenAblauf.sprechen(text, warten: warten)
        return .result()
    }
}

struct SprechenStoppen: AppIntent {
    static let persistentIdentifier = "SprechenStoppen"
    static let title: LocalizedStringResource = "Stimmwerk stoppen"
    static let description = IntentDescription(
        "Beendet, was Stimmwerk auf diesem Mac gerade spricht. Wartende Antworten bleiben.")

    static var parameterSummary: some ParameterSummary { Summary("Stoppe Stimmwerk") }

    func perform() async throws -> some IntentResult {
        try await AktionenAblauf.stoppen()
        return .result()
    }
}

struct PauseSchalten: AppIntent {
    static let persistentIdentifier = "PauseSchalten"
    static let title: LocalizedStringResource = "Stimmwerk pausieren"
    static let description = IntentDescription(
        "Hält an, was Stimmwerk auf diesem Mac spricht und was wartet, oder lässt es weitersprechen. Eine Pause endet nach 30 Minuten von selbst.")

    @Parameter(title: "Schalten auf", default: .pause)
    var wahl: PauseWahl

    static var parameterSummary: some ParameterSummary {
        Summary("Schalte die Pause von Stimmwerk: \(\.$wahl)")
    }

    func perform() async throws -> some IntentResult {
        try await AktionenAblauf.pausieren(wahl)
        return .result()
    }
}

struct StummSchalten: AppIntent {
    static let persistentIdentifier = "StummSchalten"
    static let title: LocalizedStringResource = "Stimmwerk stumm schalten"
    static let description = IntentDescription(
        "Schaltet Stimmwerk auf allen deinen Geräten stumm oder wieder laut. Laut hebt jedes Stumm auf, auch eins, das du von Hand gesetzt hast.")

    @Parameter(title: "Schalten auf", default: .stumm)
    var wahl: StummWahl

    // 2 Stunden, aber in Minuten: Kurzbefehle übernimmt von der Vorgabe nur die Zahl und zeigt sie in
    // Minuten (gemessen unter macOS 27.3). app/bundle_pruefen.py lehnt eine andere Einheit ab
    @Parameter(title: "Dauer", description: "1 Minute bis 24 Stunden, danach spricht Stimmwerk wieder.",
               defaultValue: 120, defaultUnit: .minutes, supportsNegativeNumbers: false)
    var dauer: Measurement<UnitDuration>

    static var parameterSummary: some ParameterSummary {
        // Mit Typnamen, weil Xcode 16.4 in der CI ihn hier nicht selbst findet
        When(\StummSchalten.$wahl, .equalTo, StummWahl.stumm) {
            Summary("Schalte Stimmwerk \(\.$wahl) für \(\.$dauer)")
        } otherwise: {
            Summary("Schalte Stimmwerk \(\.$wahl)")
        }
    }

    func perform() async throws -> some IntentResult {
        switch wahl {
        case .stumm: try await AktionenAblauf.stumm(dauer)
        case .laut: try await AktionenAblauf.laut()
        }
        return .result()
    }
}

struct LautstaerkeSetzen: AppIntent {
    static let persistentIdentifier = "LautstaerkeSetzen"
    static let title: LocalizedStringResource = "Stimmwerk-Lautstärke festlegen"
    static let description = IntentDescription(
        "Legt fest, wie laut Stimmwerk auf diesem Mac spricht. Die Lautstärke des Macs bleibt, wie sie ist.")

    // Ohne inclusiveRange: Mit Bereich fragt macOS bei einem Wert außerhalb nach, und der Kurzbefehl
    // wartet; so meldet AktionenAblauf den Fehler sofort. Ein Zahlenfeld, weil ein Regler ohne
    // Bereich von 0 bis 1 geht und aus 30 „3.000 %“ macht (gesehen unter macOS 27.3). Double bleibt:
    // Am Typ hängen angelegte Kurzbefehle. app/bundle_pruefen.py lehnt Bereich und Regler ab
    @Parameter(title: "Prozent", default: 50, controlStyle: .field)
    var prozent: Double

    static var parameterSummary: some ParameterSummary {
        Summary("Setze die Lautstärke von Stimmwerk auf \(\.$prozent) Prozent")
    }

    func perform() async throws -> some IntentResult {
        try await AktionenAblauf.lautstaerke(prozent)
        return .result()
    }
}
