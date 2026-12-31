// Daempfer.swift - andere Töne leiser, solange Stimmwerk spricht (Process-Tap von Core Audio)
//
// Wann gedämpft wird, entscheidet die Wache im Kern (werkzeuge/daempfen.py, gestartet über
// claude_sprechen.py daempfen wache); sie schreibt JSON-Zeilen auf stdout. Hier steht nur der
// Ton: ein Tap über alle Programme außer den ausgenommenen auf dem Standard-Ausgabegerät, deren
// Originalton dabei stumm ist (CATapMutedWhenTapped), und ein privates Aggregat-Gerät, das ihn
// leiser auf demselben Gerät wieder ausgibt. Echtzeit-Ton gibt es im Kern nicht und ginge in
// Python nicht zuverlässig; das ist die begründete Ausnahme von „keine Logik in Swift“
// (STIMMWERK.md, Abschnitt Mac-App). Gemessen im Durchstich vom 05.12.2026.
//
// Alle Aufrufe an Core Audio laufen auf einer eigenen Warteschlange, nie im Hauptfaden: Beim
// ersten Mal wartet AudioDeviceCreateIOProcID, bis der Nutzer die Berechtigung erteilt (13 s im
// Durchstich), und AudioDeviceStop blieb hängen, als zwei Taps sich gegenseitig abgriffen.
// Endet die App, endet der Tap mit ihr, und der Ton läuft wieder direkt. Solange SoundSource
// läuft, legt die App keinen Tap an (Grund in daempfen.py): Dann stellt die Wache selbst die
// Regler von SoundSource über zwei Kurzbefehle leiser und beim Beenden zurück. Hier kommen nur
// ihre Zeilen an, für das Menü (Kurzbefehle da, gestört) und das Protokoll.
import AudioToolbox
import CoreAudio
import Foundation

/// Pegel, geteilt mit dem Echtzeit-Faden von Core Audio. Ohne Sperre: Ein Float wird in einem
/// Zug geschrieben, und ein Block mit dem alten Wert ist nicht zu hören
final class DaempferPegel {
    var faktor: Float = 1
    var ziel: Float = 1
    var schritt: Float = 0
}

/// Beginn der laufenden Arbeit auf der Warteschlange, für die Aufsicht im Hauptfaden
private final class Beginn {
    private let sperre = NSLock()
    private var wert: Date?
    var datum: Date? {
        get { sperre.lock(); defer { sperre.unlock() }; return wert }
        set { sperre.lock(); wert = newValue; sperre.unlock() }
    }
}

final class Daempfer {
    /// Meldet dem Menü, dass sich gestoert, soundsource oder kurzbefehle geändert hat
    var geaendert: (() -> Void)?
    /// Die Wache meldet, dass SoundSource läuft; die App legt dann keinen Tap an (daempfen.py), und
    /// ein gescheiterter spielt keine Rolle mehr
    private(set) var soundsource = false {
        didSet {
            if soundsource { setze(tapFehlt: false) }
            if soundsource != oldValue { geaendert?() }
        }
    }
    /// Ob die beiden Kurzbefehle für SoundSource da sind; nil, solange die Wache es nicht
    /// gemeldet hat, bei einem älteren Kern, der sie nicht kennt, und solange das Dämpfen über
    /// SoundSource ruht (Zeile mit null)
    private(set) var kurzbefehle: Bool? {
        didSet { if kurzbefehle != oldValue { geaendert?() } }
    }
    /// Die Wache endete mehrmals, Core Audio antwortet nicht oder lehnt den Tap ab, oder die
    /// Kurzbefehle scheitern wiederholt; das Menü zeigt einen Hinweis
    var gestoert: Bool { abgebrochen || haengt || kurzbefehleFehler || tapFehlt }
    /// Die Wache meldet kurzbefehle_fehler; vergeht, sobald ein Aufruf wieder gelingt
    private var kurzbefehleFehler = false
    /// Die Wache ließ sich nicht starten oder endete zu oft; bis zum nächsten Einschalten
    private var abgebrochen = false
    /// Ein Aufruf an Core Audio läuft seit über einer Minute; vergeht, sobald er zurückkehrt.
    /// Beim ersten Dämpfen ist das meist der Dialog der Berechtigung, der auf den Nutzer wartet
    private var haengt = false
    /// Der letzte Versuch, den Tap anzulegen, scheiterte; vergeht mit dem nächsten, der gelingt
    private var tapFehlt = false

    private let warteschlange = DispatchQueue(label: "stimmwerk.daempfer")
    private let beginn = Beginn()
    private let protokollDatei: Int32

    // Nur auf der Warteschlange
    private var tap = AudioObjectID(kAudioObjectUnknown)
    private var aggregat = AudioObjectID(kAudioObjectUnknown)
    private var proc: AudioDeviceIOProcID?
    private var beschreibung: CATapDescription?
    private var ausgenommen: [AudioObjectID] = []
    private var pids: [pid_t] = []
    private var zielFaktor: Float = 0.25
    private var rate: Float = 48000
    private let pegel = DaempferPegel()
    private var aufloesen: DispatchWorkItem?
    /// Ob gedämpft werden soll. Ohne Tap heißt das: Er scheiterte, ein neues Ausgabegerät versucht
    /// es noch einmal. Mit Tap, aber ohne soll, blendet er gerade aus
    private var soll = false
    /// Einschalten, zu dem der letzte Auftrag gehört (sitzung im Hauptfaden)
    private var sitzungDesTons = 0

    // Nur im Hauptfaden
    private var wache: Process?
    private var gestoppt = true
    private var versuche = 0
    private var wacheSeit = Date.distantPast
    private var letztesLeben = Date.distantPast
    private var aufsicht: Timer?
    private var schalter: Timer?
    private var schalterZuletzt: Date?
    /// Zählt weiter, sobald nicht mehr gedämpft wird; was Core Audio danach noch zu einem alten
    /// Auftrag meldet, gilt nicht mehr
    private var sitzung = 0

    init() {
        let pfad = Kennung.daempfenProtokoll
        try? FileManager.default.createDirectory(at: pfad.deletingLastPathComponent(),
                                                 withIntermediateDirectories: true)
        // Größer als 1 MB: einmal beiseitelegen, damit es nicht ohne Ende wächst
        if let groesse = try? FileManager.default.attributesOfItem(atPath: pfad.path)[.size]
            as? Int, groesse > 1_000_000 {
            let alt = pfad.appendingPathExtension("1")
            try? FileManager.default.removeItem(at: alt)
            try? FileManager.default.moveItem(at: pfad, to: alt)
        }
        protokollDatei = open(pfad.path, O_WRONLY | O_APPEND | O_CREAT, 0o644)
        aufCoreAudio { self.beobachten() }
    }

    private func protokoll(_ text: String) {
        guard protokollDatei >= 0 else { return }
        let zeit = ISO8601DateFormatter.string(from: Date(), timeZone: .current,
                                               formatOptions: [.withInternetDateTime])
        let zeile = "\(zeit) app: \(text)\n"
        _ = zeile.withCString { write(protokollDatei, $0, strlen($0)) }
    }

    // MARK: Wache (Hauptfaden)

    /// Startet oder beendet die Wache nach dem Schalter; beim Start der App, nach einem Klick im
    /// Menü, wenn das Menü aufgeht und wenn der Schalter im Terminal wechselt. Eine nach
    /// daempfenVersuche aufgegebene Wache startet erst nach Aus und wieder An neu, wie der Hinweis im
    /// Menü sagt; sonst verschwände er beim Öffnen des Menüs
    func abgleichen() {
        let schalterJetzt = Zustand.daempfenSeit()
        if schalterJetzt != schalterZuletzt { setze(abgebrochen: false) }
        schalterZuletzt = schalterJetzt
        schalterBeobachten()
        if schalterJetzt != nil {
            if wache == nil && gestoppt && !abgebrochen {
                versuche = 0
                starten()
            }
        } else {
            beenden()
        }
    }

    /// Folgt einem Wechsel des Schalters ohne geöffnetes Menü. Nur beim Wechsel, nicht bei jedem
    /// Blick: Sonst finge eine nach daempfenVersuche aufgegebene Wache alle paar Sekunden neu an
    private func schalterBeobachten() {
        guard schalter == nil else { return }
        let t = Timer(timeInterval: Kennung.daempfenSchalterRunde, repeats: true) { [weak self] _ in
            guard let self, Zustand.daempfenSeit() != self.schalterZuletzt else { return }
            self.abgleichen()
        }
        RunLoop.main.add(t, forMode: .common)
        schalter = t
    }

    private func setze(abgebrochen: Bool? = nil, haengt: Bool? = nil,
                       kurzbefehleFehler: Bool? = nil, tapFehlt: Bool? = nil) {
        let vorher = gestoert
        if let abgebrochen { self.abgebrochen = abgebrochen }
        if let haengt { self.haengt = haengt }
        if let kurzbefehleFehler { self.kurzbefehleFehler = kurzbefehleFehler }
        if let tapFehlt { self.tapFehlt = tapFehlt }
        if gestoert != vorher { geaendert?() }
    }

    /// Was die Wache über den Weg über SoundSource meldet, zurück auf unbekannt
    private func soundsourceVergessen() {
        soundsource = false
        kurzbefehle = nil
        setze(kurzbefehleFehler: false)
    }

    private func starten() {
        guard wache == nil else { return }
        gestoppt = false
        let kern = Kern.bundle
        let p = kern.prozess(kern.hookSkript, ["daempfen", "wache"])
        let aus = Pipe()
        p.standardOutput = aus
        // stderr in das Protokoll: Eine Pipe, die niemand liest, hielte die Wache nach 64 KB an
        p.standardError = protokollDatei >= 0
            ? FileHandle(fileDescriptor: protokollDatei, closeOnDealloc: false)
            : FileHandle.nullDevice
        p.standardInput = FileHandle.nullDevice
        var rest = Data()
        aus.fileHandleForReading.readabilityHandler = { [weak self] griff in
            let daten = griff.availableData
            if daten.isEmpty {
                griff.readabilityHandler = nil
                return
            }
            rest.append(daten)
            while let ende = rest.firstIndex(of: UInt8(ascii: "\n")) {
                let zeile = Data(rest[rest.startIndex..<ende])
                rest.removeSubrange(rest.startIndex...ende)
                if let objekt = try? JSONSerialization.jsonObject(with: zeile) as? [String: Any] {
                    DispatchQueue.main.async { self?.zeile(objekt) }
                }
            }
        }
        p.terminationHandler = { [weak self] prozess in
            let rc = prozess.terminationStatus
            DispatchQueue.main.async { self?.wacheEndete(prozess, rc) }
        }
        do {
            try p.run()
        } catch {
            nochEinmal("Wache nicht startbar: \(error)")
            return
        }
        wache = p
        letztesLeben = Date()
        wacheSeit = letztesLeben
        if aufsicht == nil {
            let t = Timer(timeInterval: 1, repeats: true) { [weak self] _ in self?.aufsehen() }
            RunLoop.main.add(t, forMode: .common)
            aufsicht = t
        }
    }

    /// Beendet die Wache und löst einen Tap auf; ohne Neustart
    func beenden() {
        gestoppt = true
        aufsicht?.invalidate()
        aufsicht = nil
        if let p = wache, p.isRunning { p.terminate() }
        wache = nil
        soundsourceVergessen()
        // Hängt der Aufruf noch, meldet die Aufsicht es nach dem nächsten Einschalten wieder
        setze(haengt: false)
        ohneTon()
    }

    /// Nicht mehr dämpfen und ohne Übergang auflösen
    private func ohneTon() {
        sitzung += 1
        setze(tapFehlt: false)
        aufCoreAudio {
            self.soll = false
            self.aufloesenSofort()
        }
    }

    /// Für das Ende der App: höchstens eine Sekunde warten, danach endet der Tap mit der App
    func beendenVorEnde() {
        beenden()
        let fertig = DispatchSemaphore(value: 0)
        warteschlange.async { fertig.signal() }
        _ = fertig.wait(timeout: .now() + 1)
    }

    private func zeile(_ objekt: [String: Any]) {
        letztesLeben = Date()
        if let laeuft = objekt["soundsource"] as? Bool { soundsource = laeuft }
        if objekt["kurzbefehle"] is NSNull { kurzbefehle = nil }
        if let da = objekt["kurzbefehle"] as? Bool { kurzbefehle = da }
        if let fehler = objekt["kurzbefehle_fehler"] as? Bool {
            protokoll(fehler ? "Kurzbefehle für SoundSource scheitern wiederholt"
                      : "Kurzbefehle für SoundSource antworten wieder")
            setze(kurzbefehleFehler: fehler)
        }
        if let gedaempft = objekt["soundsource_daempft"] as? Bool {
            protokoll(gedaempft ? "SoundSource gedämpft" : "SoundSource zurückgestellt")
        }
        guard let an = objekt["daempfen"] as? Bool else { return }
        if an {
            let pids = (objekt["ausnehmen"] as? [Int] ?? []).map { pid_t($0) }
            let faktor = Float(objekt["faktor"] as? Double ?? 0.25)
            let sitzung = self.sitzung
            aufCoreAudio {
                self.sitzungDesTons = sitzung
                self.daempfen(pids, faktor)
            }
        } else {
            aufCoreAudio { self.hochfahren() }
        }
    }

    private func wacheEndete(_ prozess: Process, _ rc: Int32) {
        // Ein beendeter Vorgänger meldet sich womöglich erst, wenn schon ein neuer läuft
        guard wache === prozess || wache == nil else { return }
        wache = nil
        soundsourceVergessen()
        ohneTon()
        guard !gestoppt, Zustand.daempfenAn() else {
            gestoppt = true
            return
        }
        if rc == Kennung.daempfenLaeuftSchon {
            protokoll("eine andere Wache läuft schon, keine zweite")
            gestoppt = true
            return
        }
        if Date().timeIntervalSince(wacheSeit) >= Kennung.daempfenStabil { versuche = 0 }
        nochEinmal("Wache endete mit \(rc)")
    }

    /// Die Wache läuft nicht: nach einer Pause neu starten oder nach daempfenVersuche aufgeben
    private func nochEinmal(_ grund: String) {
        versuche += 1
        protokoll("\(grund), Versuch \(versuche) von \(Kennung.daempfenVersuche)")
        guard versuche < Kennung.daempfenVersuche else {
            gestoppt = true
            setze(abgebrochen: true)
            return
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + Kennung.daempfenNeustart) {
            if !self.gestoppt && self.wache == nil && Zustand.daempfenAn() { self.starten() }
        }
    }

    /// Jede Sekunde: Ohne Lebenszeichen der Wache den Tap auflösen. Hängt ein Aufruf an Core
    /// Audio länger als daempfenHaengt, gilt das Dämpfen als gestört, bis er zurückkehrt
    private func aufsehen() {
        if Date().timeIntervalSince(letztesLeben) > Kennung.daempfenStill {
            aufCoreAudio {
                self.soll = false
                self.aufloesenSofort()
            }
        }
        let lange = beginn.datum.map {
            Date().timeIntervalSince($0) > Kennung.daempfenHaengt
        } ?? false
        if lange && !haengt {
            protokoll("ein Aufruf an Core Audio läuft seit über einer Minute "
                      + "(wartet womöglich auf die Berechtigung)")
        } else if !lange && haengt {
            protokoll("Core Audio antwortet wieder")
        }
        setze(haengt: lange)
    }

    // MARK: Core Audio (Warteschlange)

    private func aufCoreAudio(_ arbeit: @escaping () -> Void) {
        warteschlange.async { self.messen(arbeit) }
    }

    /// Um jede Arbeit auf der Warteschlange, auch um die, die Core Audio oder ein Timer dort
    /// startet: Sonst sieht die Aufsicht nicht, wenn sie hängt
    private func messen(_ arbeit: () -> Void) {
        beginn.datum = Date()
        arbeit()
        beginn.datum = nil
    }

    private static let system = AudioObjectID(kAudioObjectSystemObject)

    private static func adresse(_ sel: AudioObjectPropertySelector) -> AudioObjectPropertyAddress {
        AudioObjectPropertyAddress(mSelector: sel, mScope: kAudioObjectPropertyScopeGlobal,
                                   mElement: kAudioObjectPropertyElementMain)
    }

    private static func standardAusgang() -> AudioDeviceID {
        var adr = adresse(kAudioHardwarePropertyDefaultOutputDevice)
        var id = AudioDeviceID(kAudioObjectUnknown)
        var groesse = UInt32(MemoryLayout<AudioDeviceID>.size)
        AudioObjectGetPropertyData(system, &adr, 0, nil, &groesse, &id)
        return id
    }

    private static func uid(_ geraet: AudioDeviceID) -> String? {
        var adr = adresse(kAudioDevicePropertyDeviceUID)
        var wert: Unmanaged<CFString>?
        var groesse = UInt32(MemoryLayout<Unmanaged<CFString>?>.size)
        guard AudioObjectGetPropertyData(geraet, &adr, 0, nil, &groesse, &wert) == 0,
              let w = wert else { return nil }
        return w.takeRetainedValue() as String
    }

    /// Prozessobjekte zu PIDs; ein Prozess, der noch nicht mit Core Audio verbunden ist, liefert
    /// still kAudioObjectUnknown und fällt heraus (AudioHardware.h). Kommt er später dazu, setzt
    /// prozesseGeaendert die Ausnahmen neu
    private static func objekte(_ pids: [pid_t]) -> [AudioObjectID] {
        pids.compactMap { pid in
            var adr = adresse(kAudioHardwarePropertyTranslatePIDToProcessObject)
            var p = pid
            var obj = AudioObjectID(kAudioObjectUnknown)
            var groesse = UInt32(MemoryLayout<AudioObjectID>.size)
            AudioObjectGetPropertyData(system, &adr, UInt32(MemoryLayout<pid_t>.size), &p,
                                       &groesse, &obj)
            return obj == AudioObjectID(kAudioObjectUnknown) ? nil : obj
        }
    }

    /// Ausgabegerät und Prozessliste beobachten, einmal beim Start
    private func beobachten() {
        var geraet = Daempfer.adresse(kAudioHardwarePropertyDefaultOutputDevice)
        AudioObjectAddPropertyListenerBlock(Daempfer.system, &geraet, warteschlange) { [weak self] _, _ in
            guard let self else { return }
            self.messen { self.geraetGewechselt() }
        }
        var prozesse = Daempfer.adresse(kAudioHardwarePropertyProcessObjectList)
        AudioObjectAddPropertyListenerBlock(Daempfer.system, &prozesse, warteschlange) { [weak self] _, _ in
            guard let self else { return }
            self.messen { self.ausnahmenAbgleichen() }
        }
    }

    private var aktiv: Bool { tap != AudioObjectID(kAudioObjectUnknown) }

    private func daempfen(_ neuePids: [pid_t], _ faktor: Float) {
        aufloesen?.cancel()
        aufloesen = nil
        pids = neuePids
        zielFaktor = faktor
        soll = true
        if !aktiv {
            anlegenUndMelden()
            return
        }
        ausnahmenAbgleichen()
        pegel.schritt = abs(pegel.faktor - faktor) / (rate * Kennung.daempfenAbwaerts) + 1e-7
        pegel.ziel = faktor
    }

    private func hochfahren() {
        soll = false
        guard aktiv else { return }
        pegel.schritt = (1 - min(pegel.faktor, 1)) / (rate * Kennung.daempfenAufwaerts) + 1e-7
        pegel.ziel = 1
        let arbeit = DispatchWorkItem { [weak self] in
            guard let self else { return }
            self.messen { self.aufloesenSofort() }
        }
        aufloesen = arbeit
        warteschlange.asyncAfter(deadline: .now() + Double(Kennung.daempfenAufwaerts) + 0.1,
                                 execute: arbeit)
    }

    private func anlegenUndMelden() {
        anlegen()
        let fehlt = !aktiv, sitzung = sitzungDesTons
        DispatchQueue.main.async {
            // Bis hierher kann ausgeschaltet oder SoundSource gestartet sein
            if sitzung == self.sitzung && !self.soundsource { self.setze(tapFehlt: fehlt) }
        }
    }

    private func anlegen() {
        let ausgang = Daempfer.standardAusgang()
        guard let uid = Daempfer.uid(ausgang) else {
            protokoll("kein Standard-Ausgabegerät")
            return
        }
        ausgenommen = Daempfer.objekte(pids)
        let d = CATapDescription(__excludingProcesses: ausgenommen.map { NSNumber(value: $0) },
                                 andDeviceUID: uid, withStream: 0)
        d.uuid = UUID()
        d.muteBehavior = .mutedWhenTapped
        d.isPrivate = true
        d.name = "Stimmwerk"
        var st = AudioHardwareCreateProcessTap(d, &tap)
        guard st == 0 else {
            protokoll("Tap nicht angelegt: \(st)")
            tap = AudioObjectID(kAudioObjectUnknown)
            return
        }
        beschreibung = d
        let agg: [String: Any] = [
            kAudioAggregateDeviceNameKey: "Stimmwerk",
            kAudioAggregateDeviceUIDKey: UUID().uuidString,
            kAudioAggregateDeviceMainSubDeviceKey: uid,
            kAudioAggregateDeviceIsPrivateKey: true,
            kAudioAggregateDeviceIsStackedKey: false,
            kAudioAggregateDeviceTapAutoStartKey: true,
            kAudioAggregateDeviceSubDeviceListKey: [[kAudioSubDeviceUIDKey: uid]],
            kAudioAggregateDeviceTapListKey: [[kAudioSubTapDriftCompensationKey: true,
                                               kAudioSubTapUIDKey: d.uuid.uuidString]],
        ]
        st = AudioHardwareCreateAggregateDevice(agg as CFDictionary, &aggregat)
        guard st == 0 else {
            protokoll("Aggregat nicht angelegt: \(st)")
            aufloesenSofort()
            return
        }
        var r = Float64(0)
        var adr = Daempfer.adresse(kAudioDevicePropertyNominalSampleRate)
        var groesse = UInt32(MemoryLayout<Float64>.size)
        AudioObjectGetPropertyData(aggregat, &adr, 0, nil, &groesse, &r)
        rate = Float(r > 0 ? r : 48000)
        pegel.faktor = 1
        pegel.ziel = zielFaktor
        pegel.schritt = (1 - zielFaktor) / (rate * Kennung.daempfenAbwaerts) + 1e-7
        let p = pegel
        st = AudioDeviceCreateIOProcIDWithBlock(&proc, aggregat, nil) { _, ein, _, aus, _ in
            Daempfer.mischen(UnsafeMutableAudioBufferListPointer(UnsafeMutablePointer(mutating: ein)),
                             UnsafeMutableAudioBufferListPointer(aus), p)
        }
        guard st == 0 else {
            protokoll("Ausgabe nicht angelegt: \(st)")
            aufloesenSofort()
            return
        }
        st = AudioDeviceStart(aggregat, proc)
        guard st == 0 else {
            protokoll("Ausgabe nicht gestartet: \(st)")
            aufloesenSofort()
            return
        }
        protokoll("dämpft auf \(zielFaktor), \(Int(rate)) Hz, ausgenommen \(pids)")
    }

    /// Im Echtzeit-Faden: der letzte Eingangspuffer ist der Tap (Float, verschachtelt), Ausgabe
    /// in den ersten Ausgangspuffer, mit der Rampe zum Ziel; weitere Ausgänge bleiben still
    private static func mischen(_ eingang: UnsafeMutableAudioBufferListPointer,
                                _ ausgang: UnsafeMutableAudioBufferListPointer,
                                _ pegel: DaempferPegel) {
        for b in ausgang { if let z = b.mData { memset(z, 0, Int(b.mDataByteSize)) } }
        guard let quelle = eingang.last, let qd = quelle.mData,
              let ziel = ausgang.first, let zd = ziel.mData else { return }
        let qk = max(Int(quelle.mNumberChannels), 1)
        let zk = max(Int(ziel.mNumberChannels), 1)
        let n = min(Int(quelle.mDataByteSize) / 4 / qk, Int(ziel.mDataByteSize) / 4 / zk)
        let qp = qd.assumingMemoryBound(to: Float.self)
        let zp = zd.assumingMemoryBound(to: Float.self)
        var f = pegel.faktor
        let soll = pegel.ziel
        let schritt = pegel.schritt
        for fr in 0..<n {
            if f > soll { f = max(soll, f - schritt) } else if f < soll { f = min(soll, f + schritt) }
            for k in 0..<zk { zp[fr * zk + k] = qp[fr * qk + min(k, qk - 1)] * f }
        }
        pegel.faktor = f
    }

    /// Ausnahmen neu setzen, wenn ein ausgenommener Prozess erst jetzt mit Core Audio verbunden
    /// ist (der Player von SPERRE_PY öffnet seinen Ausgang womöglich nach dem Tap)
    private func ausnahmenAbgleichen() {
        guard aktiv, let d = beschreibung else { return }
        let neu = Daempfer.objekte(pids)
        guard Set(neu) != Set(ausgenommen) else { return }
        d.processes = neu
        var adr = Daempfer.adresse(kAudioTapPropertyDescription)
        var ref: CATapDescription = d
        let st = withUnsafeMutablePointer(to: &ref) {
            AudioObjectSetPropertyData(tap, &adr, 0, nil,
                                       UInt32(MemoryLayout<CATapDescription>.size), $0)
        }
        if st != 0 { protokoll("Ausnahmen nicht gesetzt: \(st)") }
        ausgenommen = neu
    }

    /// Neues Standard-Ausgabegerät: Tap und Aggregat gehören zum alten, also neu anlegen, außer er
    /// blendet gerade aus. Scheiterte der Tap, bekommt er mit dem neuen Gerät noch einen Versuch
    private func geraetGewechselt() {
        guard aktiv || soll else { return }
        protokoll("Ausgabegerät gewechselt, \(soll ? "lege neu an" : "löse auf")")
        aufloesenSofort()
        if soll { anlegenUndMelden() }
    }

    private func aufloesenSofort() {
        aufloesen?.cancel()
        aufloesen = nil
        if let p = proc, aggregat != AudioObjectID(kAudioObjectUnknown) {
            AudioDeviceStop(aggregat, p)
            AudioDeviceDestroyIOProcID(aggregat, p)
        }
        proc = nil
        if aggregat != AudioObjectID(kAudioObjectUnknown) {
            AudioHardwareDestroyAggregateDevice(aggregat)
        }
        aggregat = AudioObjectID(kAudioObjectUnknown)
        if tap != AudioObjectID(kAudioObjectUnknown) {
            AudioHardwareDestroyProcessTap(tap)
            protokoll("aufgelöst")
        }
        tap = AudioObjectID(kAudioObjectUnknown)
        beschreibung = nil
        ausgenommen = []
        pegel.faktor = 1
        pegel.ziel = 1
    }
}
