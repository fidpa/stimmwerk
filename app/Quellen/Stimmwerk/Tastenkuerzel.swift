// Tastenkuerzel.swift - Systemweite Tastenkürzel für Stopp, Pause, Nochmal und Stumm
//
// Angemeldet wird mit RegisterEventHotKey aus Carbon: Das braucht keine Freigabe in den
// Systemeinstellungen, und der Druck kommt auch an, während T3 Code vorn ist, das die Kürzel der
// Kurzbefehle-App verschluckt (gemessen am 30.12.2026 unter macOS 27.3.1). Was ein Kürzel tut,
// entscheidet Menue.swift, das Fenster steht in TastenkuerzelFenster.swift.
//
// Exklusiv angemeldet: Sonst reagierten zwei Programme auf denselben Druck, und „Stumm“ höbe
// sich selbst auf. Ein Programm, das dasselbe Kürzel ohne diese Option nutzt, geht leer aus und
// merkt es nicht; die App kann es auch nicht erkennen (gemessen, siehe oben). Deshalb sind die
// Kürzel ab Werk aus.
import Carbon.HIToolbox
import Combine
import Foundation

/// Befehl hinter einem Kürzel. Der Rohwert steht in den UserDefaults
enum KuerzelBefehl: String, CaseIterable {
    case stopp, pause, nochmal, stumm

    var titel: String {
        switch self {
        case .stopp: return Texte.stopp
        case .pause: return Texte.pauseUndWeiter
        case .nochmal: return Texte.nochmal
        case .stumm: return Texte.stumm
        }
    }

    /// Anfangsbuchstaben, M wie „mute“, weil S schon Stopp ist
    var vorschlag: Kuerzel {
        let taste: Int
        switch self {
        case .stopp: taste = kVK_ANSI_S
        case .pause: taste = kVK_ANSI_P
        case .nochmal: taste = kVK_ANSI_N
        case .stumm: taste = kVK_ANSI_M
        }
        return Kuerzel(taste: UInt32(taste), zusatz: UInt32(controlKey | optionKey | cmdKey))
    }
}

/// Taste (virtueller Code, also der Platz auf der Tastatur) und Zusatztasten in der Zählung von
/// Carbon
struct Kuerzel: Equatable {
    let taste: UInt32
    let zusatz: UInt32

    static let alleZusatztasten = UInt32(controlKey | optionKey | shiftKey | cmdKey)

    private static let funktionstasten = [
        kVK_F1, kVK_F2, kVK_F3, kVK_F4, kVK_F5, kVK_F6, kVK_F7, kVK_F8, kVK_F9, kVK_F10, kVK_F11,
        kVK_F12, kVK_F13, kVK_F14, kVK_F15, kVK_F16, kVK_F17, kVK_F18, kVK_F19, kVK_F20,
    ]
    private static let namen: [Int: String] = [
        kVK_Space: Texte.leertaste, kVK_Return: "↩", kVK_ANSI_KeypadEnter: "⌅", kVK_Tab: "⇥",
        kVK_Delete: "⌫", kVK_ForwardDelete: "⌦", kVK_Escape: "⎋", kVK_LeftArrow: "←",
        kVK_RightArrow: "→", kVK_UpArrow: "↑", kVK_DownArrow: "↓", kVK_Home: "↖", kVK_End: "↘",
        kVK_PageUp: "⇞", kVK_PageDown: "⇟",
    ]
    private static let ziffernblock = [
        kVK_ANSI_Keypad0, kVK_ANSI_Keypad1, kVK_ANSI_Keypad2, kVK_ANSI_Keypad3, kVK_ANSI_Keypad4,
        kVK_ANSI_Keypad5, kVK_ANSI_Keypad6, kVK_ANSI_Keypad7, kVK_ANSI_Keypad8, kVK_ANSI_Keypad9,
        kVK_ANSI_KeypadDecimal, kVK_ANSI_KeypadMultiply, kVK_ANSI_KeypadPlus,
        kVK_ANSI_KeypadDivide, kVK_ANSI_KeypadMinus, kVK_ANSI_KeypadEquals,
    ]

    /// Das Kürzel gilt in jedem Programm. Mit nur einer Zusatztaste nähme es dort Befehle wie ⌘C
    /// weg und mit ⌥ Zeichen wie @; ohne Zusatztaste geht nur eine Funktionstaste
    var genugZusatztasten: Bool {
        Kuerzel.funktionstasten.contains(Int(taste))
            || [controlKey, optionKey, cmdKey].filter { zusatz & UInt32($0) != 0 }.count >= 2
    }

    /// „⌃⌥⌘S“, in der Reihenfolge der Menüs von macOS
    var anzeige: String {
        let zeichen = [(controlKey, "⌃"), (optionKey, "⌥"), (shiftKey, "⇧"), (cmdKey, "⌘")]
            .filter { zusatz & UInt32($0.0) != 0 }.map(\.1).joined()
        return zeichen + tastenname
    }

    private var tastenname: String {
        if let name = Kuerzel.namen[Int(taste)] { return name }
        if let nummer = Kuerzel.funktionstasten.firstIndex(of: Int(taste)) {
            return "F\(nummer + 1)"
        }
        guard let zeichen = Kuerzel.zeichen(taste) else { return Texte.tasteNummer(taste) }
        return Kuerzel.ziffernblock.contains(Int(taste)) ? Texte.ziffernblock(zeichen)
            : Kuerzel.gross(zeichen)
    }

    /// Wie auf der Taste: „ß“ bleibt „ß“, denn daraus würden zwei S
    static func gross(_ zeichen: String) -> String {
        let gross = zeichen.uppercased()
        return gross.count == zeichen.count ? gross : zeichen
    }

    /// Zeichen der Taste in der eingestellten Tastaturbelegung; nil, wenn sie keines hat
    private static func zeichen(_ taste: UInt32) -> String? {
        guard let quelle = TISCopyCurrentASCIICapableKeyboardLayoutInputSource()?
                .takeRetainedValue(),
              let roh = TISGetInputSourceProperty(quelle, kTISPropertyUnicodeKeyLayoutData)
        else { return nil }
        let daten = Unmanaged<CFData>.fromOpaque(roh).takeUnretainedValue() as Data
        var tot: UInt32 = 0, laenge = 0
        var puffer = [UniChar](repeating: 0, count: 4)
        let status = daten.withUnsafeBytes { bytes -> OSStatus in
            guard let belegung = bytes.bindMemory(to: UCKeyboardLayout.self).baseAddress
            else { return OSStatus(paramErr) }
            return UCKeyTranslate(belegung, UInt16(taste), UInt16(kUCKeyActionDisplay), 0,
                                  UInt32(LMGetKbdType()), OptionBits(kUCKeyTranslateNoDeadKeysMask),
                                  &tot, puffer.count, &laenge, &puffer)
        }
        guard status == noErr, laenge > 0 else { return nil }
        let text = String(utf16CodeUnits: puffer, count: laenge)
            .trimmingCharacters(in: .whitespacesAndNewlines.union(.controlCharacters))
        return text.isEmpty ? nil : text
    }
}

/// Warum ein Kürzel nicht geht
enum KuerzelFehler: Equatable {
    case zuWenigZusatztasten
    case doppelt(KuerzelBefehl)
    case vonMacOS
    /// Ein anderes Programm hat es exklusiv angemeldet
    case belegt
    case abgelehnt(OSStatus)

    var text: String {
        switch self {
        case .zuWenigZusatztasten: return Texte.kuerzelZuWenig
        case .doppelt(let befehl): return Texte.kuerzelDoppelt(befehl.titel)
        case .vonMacOS: return Texte.kuerzelVonMacOS
        case .belegt: return Texte.kuerzelBelegt
        case .abgelehnt(let status): return Texte.kuerzelAbgelehnt(status)
        }
    }
}

/// Die Seite von macOS; im Test eine Attrappe, damit kein Lauf echte Kürzel anmeldet
protocol KuerzelAnmeldung: AnyObject {
    var gedrueckt: ((KuerzelBefehl) -> Void)? { get set }
    func anmelden(_ kuerzel: Kuerzel, fuer befehl: KuerzelBefehl) -> OSStatus
    func abmelden(_ befehl: KuerzelBefehl)
    /// Eingeschaltete Kürzel von macOS (Systemeinstellungen > Tastatur > Tastaturkurzbefehle)
    func vonMacOS() -> [Kuerzel]
}

/// Schalter, Belegung und Anmeldung der vier Kürzel
final class Tastenkuerzel: ObservableObject {
    @Published private(set) var an: Bool
    /// Ohne Eintrag hat der Befehl kein Kürzel
    @Published private(set) var belegung: [KuerzelBefehl: Kuerzel]
    /// Kürzel, die trotz eingeschaltetem Schalter nicht gelten, und warum
    @Published private(set) var fehler: [KuerzelBefehl: KuerzelFehler] = [:]
    /// Befehl, dessen Kürzel das Fenster gerade aufnimmt
    @Published private(set) var aufnahme: KuerzelBefehl?
    /// Warum die zuletzt gedrückten Tasten nicht gehen; die Aufnahme läuft dann weiter
    @Published private(set) var abgewiesen: KuerzelFehler?

    private let speicher: UserDefaults
    private let anmeldung: KuerzelAnmeldung

    init(speicher: UserDefaults, anmeldung: KuerzelAnmeldung) {
        self.speicher = speicher
        self.anmeldung = anmeldung
        an = speicher.bool(forKey: Kennung.tastenkuerzelAn)
        belegung = Tastenkuerzel.gespeichert(speicher)
    }

    func starten(_ gedrueckt: @escaping (KuerzelBefehl) -> Void) {
        anmeldung.gedrueckt = gedrueckt
        abgleichen()
    }

    /// Gespeichert ist je Befehl [Taste, Zusatztasten], leer für „kein Kürzel“. Fehlt der Befehl,
    /// gilt der Vorschlag
    private static func gespeichert(_ speicher: UserDefaults) -> [KuerzelBefehl: Kuerzel] {
        let werte = speicher.dictionary(forKey: Kennung.tastenkuerzelBelegung) ?? [:]
        var belegung: [KuerzelBefehl: Kuerzel] = [:]
        for befehl in KuerzelBefehl.allCases {
            guard let wert = werte[befehl.rawValue] else {
                belegung[befehl] = befehl.vorschlag
                continue
            }
            let zahlen = (wert as? [Int] ?? []).compactMap { UInt32(exactly: $0) }
            if zahlen.count == 2 {
                belegung[befehl] = Kuerzel(taste: zahlen[0], zusatz: zahlen[1])
            }
        }
        return belegung
    }

    private func sichern() {
        var werte: [String: [Int]] = [:]
        for befehl in KuerzelBefehl.allCases {
            werte[befehl.rawValue] = belegung[befehl].map { [Int($0.taste), Int($0.zusatz)] } ?? []
        }
        speicher.set(werte, forKey: Kennung.tastenkuerzelBelegung)
    }

    /// Alle Kürzel neu anmelden. Während der Aufnahme gilt keines, sonst fände ein Druck auf ein
    /// eigenes Kürzel statt ins Fenster zum Befehl
    func abgleichen() {
        KuerzelBefehl.allCases.forEach(anmeldung.abmelden)
        var neu: [KuerzelBefehl: KuerzelFehler] = [:]
        if an && aufnahme == nil {
            for befehl in KuerzelBefehl.allCases {
                guard let kuerzel = belegung[befehl] else { continue }
                neu[befehl] = pruefen(kuerzel, fuer: befehl) ?? anmelden(kuerzel, fuer: befehl)
            }
        }
        if neu != fehler { fehler = neu }
    }

    /// Was sich ohne Anmeldung sagen lässt
    private func pruefen(_ kuerzel: Kuerzel, fuer befehl: KuerzelBefehl) -> KuerzelFehler? {
        if !kuerzel.genugZusatztasten { return .zuWenigZusatztasten }
        if let anderer = KuerzelBefehl.allCases.first(where: {
            $0 != befehl && belegung[$0] == kuerzel
        }) { return .doppelt(anderer) }
        return anmeldung.vonMacOS().contains(kuerzel) ? .vonMacOS : nil
    }

    private func anmelden(_ kuerzel: Kuerzel, fuer befehl: KuerzelBefehl) -> KuerzelFehler? {
        let status = anmeldung.anmelden(kuerzel, fuer: befehl)
        if status == noErr { return nil }
        return status == OSStatus(eventHotKeyExistsErr) ? .belegt : .abgelehnt(status)
    }

    // MARK: Bedienung im Fenster

    func schalten(_ ein: Bool) {
        an = ein
        speicher.set(ein, forKey: Kennung.tastenkuerzelAn)
        abgleichen()
    }

    func aufnehmen(_ befehl: KuerzelBefehl) {
        aufnahme = befehl
        abgewiesen = nil
        abgleichen()
    }

    func aufnahmeBeenden() {
        guard aufnahme != nil else { return }
        aufnahme = nil
        abgewiesen = nil
        abgleichen()
    }

    /// Tastendruck während der Aufnahme: ⎋ bricht ab, ⌫ leert, alles andere wird das Kürzel, wenn
    /// es geht. Die Probe meldet es kurz an, auch bei ausgeschaltetem Schalter
    func taste(_ kuerzel: Kuerzel) {
        guard let befehl = aufnahme else { return }
        if kuerzel.zusatz == 0 && Int(kuerzel.taste) == kVK_Escape { return aufnahmeBeenden() }
        if kuerzel.zusatz == 0 && Int(kuerzel.taste) == kVK_Delete { return leeren(befehl) }
        if let grund = pruefen(kuerzel, fuer: befehl) ?? anmelden(kuerzel, fuer: befehl) {
            abgewiesen = grund
            return
        }
        belegung[befehl] = kuerzel
        sichern()
        aufnahmeBeenden()
    }

    func leeren(_ befehl: KuerzelBefehl) {
        belegung[befehl] = nil
        sichern()
        aufnahme = nil
        abgewiesen = nil
        abgleichen()
    }

    func vorschlaegeWiederherstellen() {
        speicher.removeObject(forKey: Kennung.tastenkuerzelBelegung)
        belegung = Tastenkuerzel.gespeichert(speicher)
        aufnahme = nil
        abgewiesen = nil
        abgleichen()
    }
}

/// Anmeldung bei macOS über Carbon
final class CarbonAnmeldung: KuerzelAnmeldung {
    var gedrueckt: ((KuerzelBefehl) -> Void)?
    private var angemeldet: [KuerzelBefehl: EventHotKeyRef] = [:]
    private var empfaengerStatus: OSStatus = noErr

    init() {
        var art = EventTypeSpec(eventClass: OSType(kEventClassKeyboard),
                                eventKind: UInt32(kEventHotKeyPressed))
        // Die Anmeldung lebt so lange wie die App, der Zeiger bleibt also gültig
        let selbst = Unmanaged.passUnretained(self).toOpaque()
        empfaengerStatus = InstallEventHandler(GetApplicationEventTarget(), { _, ereignis, zeiger in
            var kennung = EventHotKeyID()
            let status = GetEventParameter(ereignis, EventParamName(kEventParamDirectObject),
                                           EventParamType(typeEventHotKeyID), nil,
                                           MemoryLayout<EventHotKeyID>.size, nil, &kennung)
            guard status == noErr, let zeiger, kennung.signature == Kennung.tastenkuerzelZeichen,
                  KuerzelBefehl.allCases.indices.contains(Int(kennung.id))
            else { return OSStatus(eventNotHandledErr) }
            let anmeldung = Unmanaged<CarbonAnmeldung>.fromOpaque(zeiger).takeUnretainedValue()
            anmeldung.gedrueckt?(KuerzelBefehl.allCases[Int(kennung.id)])
            return noErr
        }, 1, &art, selbst, nil)
    }

    func anmelden(_ kuerzel: Kuerzel, fuer befehl: KuerzelBefehl) -> OSStatus {
        // Ohne Empfänger käme kein Druck an, das Kürzel fehlte aber den anderen Programmen
        guard empfaengerStatus == noErr else { return empfaengerStatus }
        abmelden(befehl)
        let nummer = UInt32(KuerzelBefehl.allCases.firstIndex(of: befehl)!)
        var griff: EventHotKeyRef?
        let status = RegisterEventHotKey(kuerzel.taste, kuerzel.zusatz,
                                         EventHotKeyID(signature: Kennung.tastenkuerzelZeichen,
                                                       id: nummer),
                                         GetApplicationEventTarget(),
                                         OptionBits(kEventHotKeyExclusive), &griff)
        if status == noErr { angemeldet[befehl] = griff }
        return status
    }

    func abmelden(_ befehl: KuerzelBefehl) {
        if let griff = angemeldet.removeValue(forKey: befehl) { UnregisterEventHotKey(griff) }
    }

    /// Ein Kürzel von macOS lehnt schon die Anmeldung ab (gemessen am 30.12.2026 mit ⌃←), aber
    /// mit demselben Fehler wie bei einem fremden Programm. Erst die Liste sagt, dass es sich in
    /// den Systemeinstellungen ändern lässt. Antwortet macOS nicht, ist sie leer, und es bleibt
    /// bei der allgemeinen Meldung
    func vonMacOS() -> [Kuerzel] {
        var roh: Unmanaged<CFArray>?
        guard CopySymbolicHotKeys(&roh) == noErr,
              let liste = roh?.takeRetainedValue() as? [[String: Any]] else { return [] }
        return liste.compactMap { eintrag in
            guard eintrag[kHISymbolicHotKeyEnabled as String] as? Bool == true,
                  let taste = eintrag[kHISymbolicHotKeyCode as String] as? Int,
                  let zusatz = eintrag[kHISymbolicHotKeyModifiers as String] as? Int,
                  let code = UInt32(exactly: taste), let maske = UInt32(exactly: zusatz)
            else { return nil }
            // Bei Pfeil- und Funktionstasten steht dort zusätzlich das Merkmal der fn-Taste
            return Kuerzel(taste: code, zusatz: maske & Kuerzel.alleZusatztasten)
        }
    }
}
