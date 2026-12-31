// daempfer_pruefung.swift - Prüfungen zu app/Quellen/Stimmwerk/Daempfer.swift mit nachgebautem Core Audio
//
// Übersetzt und gestartet von tests/test_app_fehler.py, im selben Programm wie
// app_fehler_pruefung.swift, mit dem Argument „daempfer“. Die Funktionen unten heißen wie die von Core
// Audio und verdecken sie im ganzen Programm: Kein Lauf legt einen Tap an oder ändert ein Gerät. Die
// Wache ist der Ersatzkern. Wie sich das am echten Ton anhört, zeigt nur eine Hörprobe.
import CoreAudio
import Foundation

/// Zustand der Attrappe. Der Dämpfer ruft sie auf seiner Warteschlange auf, die Prüfungen lesen auf
/// dem Hauptthread
final class Ton: @unchecked Sendable {
    static let da = Ton()
    private let sperre = NSLock()
    private var tapFehlerWert: OSStatus = 0, tapDaWert = false, angelegtWert = 0
    private var hoerer: [AudioObjectPropertySelector: () -> Void] = [:]
    /// Halten den Aufruf an, bis jemand signal ruft
    private var stopp: DispatchSemaphore?, anlegen: DispatchSemaphore?
    private var legtAnWert = false
    /// Ein Aufruf steht gerade in tapAnlegen
    var legtAn: Bool { sperre.withLock { legtAnWert } }

    var tapFehler: OSStatus {
        get { sperre.withLock { tapFehlerWert } }
        set { sperre.withLock { tapFehlerWert = newValue } }
    }
    var tapDa: Bool { sperre.withLock { tapDaWert } }
    var angelegt: Int { sperre.withLock { angelegtWert } }

    func zuruecksetzen() {
        sperre.withLock { tapFehlerWert = 0; tapDaWert = false; angelegtWert = 0; stopp = nil; anlegen = nil }
    }
    func stoppHaelt() -> DispatchSemaphore {
        let s = DispatchSemaphore(value: 0)
        sperre.withLock { stopp = s }
        return s
    }
    func anlegenHaelt() -> DispatchSemaphore {
        let s = DispatchSemaphore(value: 0)
        sperre.withLock { anlegen = s }
        return s
    }
    func geraetWechselt() { sperre.withLock { hoerer[kAudioHardwarePropertyDefaultOutputDevice] }?() }

    fileprivate func hoeren(_ sel: AudioObjectPropertySelector, _ block: @escaping () -> Void) {
        sperre.withLock { hoerer[sel] = block }
    }
    fileprivate func tapAnlegen() -> OSStatus {
        sperre.withLock { () -> DispatchSemaphore? in legtAnWert = true; return anlegen }?.wait()
        return sperre.withLock {
            legtAnWert = false
            guard tapFehlerWert == 0 else { return tapFehlerWert }
            tapDaWert = true
            angelegtWert += 1
            return 0
        }
    }
    fileprivate func tapAufloesen() { sperre.withLock { tapDaWert = false } }
    fileprivate func stoppen() {
        let s = sperre.withLock { () -> DispatchSemaphore? in defer { stopp = nil }; return stopp }
        s?.wait()
    }
}

@discardableResult
func AudioObjectGetPropertyData(_ id: AudioObjectID, _ adr: UnsafePointer<AudioObjectPropertyAddress>,
                                _ q: UInt32, _ qd: UnsafeRawPointer?, _ g: UnsafeMutablePointer<UInt32>,
                                _ out: UnsafeMutableRawPointer) -> OSStatus {
    switch adr.pointee.mSelector {
    case kAudioHardwarePropertyDefaultOutputDevice: out.storeBytes(of: 42, as: UInt32.self)
    case kAudioDevicePropertyDeviceUID:
        out.assumingMemoryBound(to: Unmanaged<CFString>?.self).pointee = .passRetained("attrappe" as CFString)
    case kAudioHardwarePropertyTranslatePIDToProcessObject: out.storeBytes(of: 1001, as: UInt32.self)
    case kAudioDevicePropertyNominalSampleRate: out.storeBytes(of: 48000, as: Float64.self)
    default: return -1
    }
    return 0
}
@discardableResult
func AudioObjectSetPropertyData(_ id: AudioObjectID, _ adr: UnsafePointer<AudioObjectPropertyAddress>,
                                _ q: UInt32, _ qd: UnsafeRawPointer?, _ g: UInt32,
                                _ d: UnsafeRawPointer) -> OSStatus { 0 }
@discardableResult
func AudioObjectAddPropertyListenerBlock(_ id: AudioObjectID,
                                         _ adr: UnsafePointer<AudioObjectPropertyAddress>,
                                         _ q: DispatchQueue?,
                                         _ b: @escaping AudioObjectPropertyListenerBlock) -> OSStatus {
    let sel = adr.pointee.mSelector
    Ton.da.hoeren(sel) {
        q!.async {
            var a = AudioObjectPropertyAddress(mSelector: sel, mScope: 0, mElement: 0)
            b(1, &a)
        }
    }
    return 0
}
func AudioHardwareCreateProcessTap(_ d: CATapDescription!, _ t: UnsafeMutablePointer<AudioObjectID>!) -> OSStatus {
    let status = Ton.da.tapAnlegen()
    if status == 0 { t.pointee = 7 }
    return status
}
@discardableResult
func AudioHardwareDestroyProcessTap(_ t: AudioObjectID) -> OSStatus { Ton.da.tapAufloesen(); return 0 }
func AudioHardwareCreateAggregateDevice(_ d: CFDictionary, _ a: UnsafeMutablePointer<AudioObjectID>) -> OSStatus {
    a.pointee = 8
    return 0
}
@discardableResult
func AudioHardwareDestroyAggregateDevice(_ a: AudioObjectID) -> OSStatus { 0 }
func AudioDeviceCreateIOProcIDWithBlock(_ p: UnsafeMutablePointer<AudioDeviceIOProcID?>, _ d: AudioObjectID,
                                        _ q: DispatchQueue?, _ b: @escaping AudioDeviceIOBlock) -> OSStatus {
    p.pointee = { _, _, _, _, _, _, _ in 0 }
    return 0
}
func AudioDeviceStart(_ d: AudioObjectID, _ p: AudioDeviceIOProcID?) -> OSStatus { 0 }
@discardableResult
func AudioDeviceStop(_ d: AudioObjectID, _ p: AudioDeviceIOProcID?) -> OSStatus { Ton.da.stoppen(); return 0 }
@discardableResult
func AudioDeviceDestroyIOProcID(_ d: AudioObjectID, _ p: @escaping AudioDeviceIOProcID) -> OSStatus { 0 }

extension Pruefung {
    // MARK: Ersatzwache

    static let schalter = Kennung.stummOrdner.appendingPathComponent(Kennung.daempfenDatei)
    static let an = #"echo '{"daempfen": true, "ausnehmen": [1], "faktor": 0.25}'"#
    static let aus = #"echo '{"daempfen": false}'"#
    /// Lebt, bis die Prüfung weiter(n) ruft
    static func bis(_ n: Int) -> String {
        #"until [ -e "$HOME/weiter\#(n)" ]; do echo '{"lebt": true}'; sleep 0.05; done"#
    }
    static func weiter(_ n: Int) {
        FileManager.default.createFile(atPath: home.appendingPathComponent("weiter\(n)").path, contents: nil)
    }

    /// Ein Dämpfer mit eingeschaltetem Schalter und einer Wache nach Drehbuch; am Ende beendet
    static func daempfer(_ drehbuch: [String], _ pruefung: (Daempfer) -> Void) {
        for n in 1...3 { try? FileManager.default.removeItem(at: home.appendingPathComponent("weiter\(n)")) }
        Ton.da.zuruecksetzen()
        verhalten(drehbuch.joined(separator: "\n"))
        try! Data().write(to: schalter)
        let d = Daempfer()
        d.abgleichen()
        pruefung(d)
        try? FileManager.default.removeItem(at: schalter)
        d.abgleichen()
        // Wartet auch, bis die Arbeit dieses Dämpfers zu Ende ist; sie zählte sonst im nächsten Fall
        d.beendenVorEnde()
        gleich(warte { !Ton.da.tapDa }, true, "am Ende kein Tap")
        gleich(d.gestoert, false, "ausgeschaltet ist nichts gestört")
    }

    static func daempferPruefen() {
        try! FileManager.default.createDirectory(at: Kennung.stummOrdner, withIntermediateDirectories: true)

        daempfer([an, bis(1), aus, bis(2)]) { d in
            gleich(warte { Ton.da.tapDa }, true, "dämpft")
            weiter(1)
            gleich(warte { !Ton.da.tapDa }, true, "löst nach dem Ausblenden auf")
            gleich(d.gestoert, false, "ohne Störung")
        }

        // Core Audio hängt beim Auflösen nach dem Ausblenden, also in der Arbeit eines Timers
        daempfer([an, bis(1), aus, bis(2)]) { d in
            warte { Ton.da.tapDa }
            let haelt = Ton.da.stoppHaelt()
            weiter(1)
            gleich(warte(5) { d.gestoert }, true, "Hänger beim Auflösen ist gestört")
            haelt.signal()
            gleich(warte(5) { !d.gestoert }, true, "danach nicht mehr")
        }
        // Ebenso beim Gerätewechsel, den Core Audio selbst meldet
        daempfer([an, bis(1)]) { d in
            warte { Ton.da.tapDa }
            let haelt = Ton.da.stoppHaelt()
            Ton.da.geraetWechselt()
            gleich(warte(5) { d.gestoert }, true, "Hänger beim Gerätewechsel ist gestört")
            haelt.signal()
            gleich(warte(5) { !d.gestoert }, true, "danach nicht mehr")
        }
        daempfer([an, bis(1)]) { d in
            warte { Ton.da.tapDa }
            let haelt = Ton.da.stoppHaelt()
            Ton.da.geraetWechselt()
            warte(5) { d.gestoert }
            try? FileManager.default.removeItem(at: schalter)
            d.abgleichen()
            gleich(d.gestoert, false, "ausgeschaltet zählt ein Hänger nicht mehr")
            haelt.signal()
        }

        daempfer([an, bis(1), aus, #"touch "$HOME/weiter3""#, bis(2)]) { d in
            warte { Ton.da.tapDa }
            Ton.da.geraetWechselt()
            gleich(warte { Ton.da.angelegt == 2 && Ton.da.tapDa }, true, "neues Gerät, neuer Tap")
            weiter(1)
            // Erst wenn die Zeile zum Ausblenden da ist; das dauert dann noch 0,7 s
            let gesagt = home.appendingPathComponent("weiter3").path
            warte { FileManager.default.fileExists(atPath: gesagt) }
            warte(0.15) { false }
            Ton.da.geraetWechselt()
            gleich(warte { !Ton.da.tapDa }, true, "Wechsel beim Ausblenden löst auf")
            warte(0.8) { false }
            gleich([Ton.da.angelegt, Ton.da.tapDa ? 1 : 0], [2, 0], "und legt nicht neu an")
        }

        tapScheitert()
        wacheEndet()
    }

    static func tapScheitert() {
        daempfer([bis(1), an, bis(2), aus, bis(3)]) { d in
            Ton.da.tapFehler = -50
            weiter(1)
            gleich(warte { d.gestoert }, true, "gescheiterter Tap ist gestört")
            Ton.da.tapFehler = 0
            Ton.da.geraetWechselt()
            gleich(warte { Ton.da.tapDa }, true, "ein neues Gerät versucht es noch einmal")
            gleich(warte { !d.gestoert }, true, "gelungen: nicht mehr gestört")
            weiter(2)
            warte { !Ton.da.tapDa }
            Ton.da.geraetWechselt()
            warte(0.3) { false }
            gleich(Ton.da.angelegt, 1, "ohne Sprechen legt ein neues Gerät nichts an")
        }
        daempfer([bis(1), an, bis(2),
                  #"echo '{"soundsource": true}'"#, aus, bis(3)]) { d in
            Ton.da.tapFehler = -50
            weiter(1)
            warte { d.gestoert }
            weiter(2)
            gleich(warte { d.soundsource }, true, "SoundSource startet")
            gleich(d.gestoert, false, "der gescheiterte Tap spielt dann keine Rolle")
        }
        // Der Fehler kommt erst an, wenn schon ausgeschaltet ist
        daempfer([bis(1), an, bis(2)]) { d in
            Ton.da.tapFehler = -50
            let anlegen = Ton.da.anlegenHaelt()
            weiter(1)
            gleich(warte { Ton.da.legtAn }, true, "legt gerade an")
            try? FileManager.default.removeItem(at: schalter)
            d.abgleichen()
            // Auch nicht, wenn inzwischen wieder eingeschaltet ist, aber noch nichts klingt
            try? FileManager.default.removeItem(at: home.appendingPathComponent("weiter1"))
            try! Data().write(to: schalter)
            d.abgleichen()
            anlegen.signal()
            gleich(warte { !Ton.da.legtAn }, true, "der alte Versuch scheitert")
            warte(0.5) { false }
            gleich(d.gestoert, false, "Fehler nach dem Ausschalten zählt nicht")
        }
    }

    static func wacheEndet() {
        daempfer([#"[ -e "$HOME/weiter1" ] || exit 1"#, bis(2)]) { d in
            gleich(warte { d.gestoert }, true, "nach drei Abstürzen aufgegeben")
            gleich(aufrufe().count, Kennung.daempfenVersuche, "so oft versucht")
            d.abgleichen()
            warte(0.5) { false }
            gleich(d.gestoert, true, "das Menü zu öffnen hebt den Hinweis nicht auf")
            gleich(aufrufe().count, Kennung.daempfenVersuche, "und startet nichts")
            weiter(1)
            try? FileManager.default.removeItem(at: schalter)
            d.abgleichen()
            try! Data().write(to: schalter)
            d.abgleichen()
            gleich(d.gestoert, false, "Aus und wieder An startet neu")
            gleich(warte { aufrufe().count == Kennung.daempfenVersuche + 1 }, true, "eine neue Wache")
        }
        daempfer([#"[ -e "$HOME/weiter1" ] || exit 1"#, bis(2)]) { d in
            warte { d.gestoert }
            weiter(1)
            // Im Terminal so schnell, dass die App das Aus nicht sieht
            try? FileManager.default.removeItem(at: schalter)
            try! Data().write(to: schalter)
            gleich(warte { !d.gestoert && aufrufe().count == Kennung.daempfenVersuche + 1 }, true,
                   "Aus und An zwischen zwei Blicken startet neu, ohne das Menü zu öffnen")
        }
        // Das Python des Kerns fehlt für einen Moment, etwa während eines Updates
        let python = Kern.bundle.python, weg = python.appendingPathExtension("weg")
        try! FileManager.default.moveItem(at: python, to: weg)
        daempfer([an, bis(1)]) { d in
            gleich(Ton.da.tapDa, false, "ohne Python keine Wache")
            try! FileManager.default.moveItem(at: weg, to: python)
            gleich(warte { Ton.da.tapDa }, true, "der nächste Versuch gelingt")
            gleich(d.gestoert, false, "ein gescheiterter Start ist noch keine Störung")
        }
        try! FileManager.default.moveItem(at: python, to: weg)
        daempfer([an, bis(1)]) { d in
            gleich(warte { d.gestoert }, true, "bleibt es weg, gibt der Dämpfer auf")
            try! FileManager.default.moveItem(at: weg, to: python)
        }
        daempfer([#"sleep "$(( N == 5 ? 30 : 1 )).2"; exit 1"#]) { d in
            gleich(warte { aufrufe().count >= 5 }, true, "nach stabilem Lauf zählen alte Abstürze nicht")
            gleich(d.gestoert, false, "vier Abstürze mit stabilem Lauf dazwischen")
        }
    }
}
