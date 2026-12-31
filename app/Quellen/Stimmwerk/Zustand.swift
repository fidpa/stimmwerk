// Zustand.swift - Zustand des Dienstes und des Stummschalters, ohne im Takt zu fragen
//
// Der Dienst schreibt sprechdienst.zustand neben seinen Socket (Docstring von
// werkzeuge/sprechdienst.py), der Stummschalter ist die Datei stumm unter ~/.cache/stimmwerk.
// Beide Ordner beobachtet die App mit einer DispatchSource; ein Wechsel ersetzt die Datei per
// rename, das meldet der Ordner. Den ausführlichen Status holt sie nur, wenn das Menü aufgeht.
// Die zweite Zeile von stumm ist eine Frist (/sprechen stumm 30m). Niemand löscht die Datei
// pünktlich, deshalb liest die App sie zur Frist einmal neu, mit einem Timer auf die Wanduhr,
// der auch den Ruhezustand übersteht, und nach dem Aufwachen. Das ist kein Takt. Die Regeln
// sind die von stumm_lesen im Hook-Skript; die App wertet nur die Zahl gegen die Uhr aus.
// Ebenso solo-projekte im selben Ordner, für das Symbol: Solo gilt bis zur spätesten Frist
// der Zeilen (solo_lesen im Hook-Skript). Ausnahme von „keine Logik in Swift“ wie die Frist
// von stumm: Ein Aufruf des Kerns bei jeder Änderung im Ordner kostete einen Python-Start.
import AppKit
import Darwin
import Foundation

enum Lage {
    case aus, laedt, bereit, spricht, fehler
}

final class Zustand {
    private(set) var lage = Lage.aus
    /// Der Dienst meldet die Tonausgabe als gestört (ausgabe_gestoert in der Zustandsdatei)
    private(set) var gestoert = false
    /// Ob coreaudiod hängt (haengt unter core_audio in der Zustandsdatei); nil: unbekannt, kein
    /// Dienst oder einer, der das Feld nicht kennt
    private(set) var coreAudioHaengt: Bool?
    /// Pause von Hand (pause in der Zustandsdatei); die bei belegtem Mikrofon zählt nicht
    private(set) var pausiert = false
    /// Nur mit Kopfhörer sprechen gilt, und keiner ist da (kopfhoerer_fehlt); ohne Dienst nein
    private(set) var kopfhoererFehlt = false
    private(set) var stumm = false
    /// Ende der Frist des Stummschalters; nil ohne Frist oder wenn nicht stumm
    private(set) var stummBis: Date?
    /// Ende von Solo; nil, wenn kein Solo gilt
    private(set) var soloBis: Date?
    var geaendert: (() -> Void)?
    private var quellen: [DispatchSourceFileSystemObject] = []
    private var fristTimer: DispatchSourceTimer?

    func beobachten() {
        for ordner in [Kennung.dienstOrdner, Kennung.stummOrdner] {
            try? FileManager.default.createDirectory(at: ordner, withIntermediateDirectories: true)
            let fd = open(ordner.path, O_EVTONLY)
            guard fd >= 0 else { continue }
            let quelle = DispatchSource.makeFileSystemObjectSource(
                fileDescriptor: fd, eventMask: [.write, .rename, .delete], queue: .main)
            quelle.setEventHandler { [weak self] in self?.lesen() }
            quelle.setCancelHandler { close(fd) }
            quelle.resume()
            quellen.append(quelle)
        }
        NSWorkspace.shared.notificationCenter.addObserver(
            forName: NSWorkspace.didWakeNotification, object: nil, queue: .main
        ) { [weak self] _ in self?.lesen() }
        lesen()
    }

    /// Dateien lesen; eine Zustandsdatei, deren Prozess nicht mehr lebt (Absturz), heißt aus
    func lesen() {
        var neu = Lage.aus
        var neuGestoert = false
        var neuPausiert = false
        var neuOhneKopfhoerer = false
        var neuCoreAudio: Bool?
        let datei = Kennung.dienstOrdner.appendingPathComponent(Kennung.zustandDatei)
        if let daten = try? Data(contentsOf: datei),
           let objekt = try? JSONSerialization.jsonObject(with: daten) as? [String: Any],
           let pid = objekt["pid"] as? Int32, kill(pid, 0) == 0 || errno == EPERM {
            switch objekt["zustand"] as? String {
            case "lädt": neu = .laedt
            case "bereit": neu = .bereit
            case "spricht": neu = .spricht
            case "fehler": neu = .fehler
            default: neu = .aus
            }
            neuGestoert = objekt["ausgabe_gestoert"] is [String: Any]
            neuPausiert = objekt["pause"] is [String: Any]
            neuOhneKopfhoerer = objekt["kopfhoerer_fehlt"] as? Bool == true
            neuCoreAudio = (objekt["core_audio"] as? [String: Any])?["haengt"] as? Bool
        }
        let (neuStumm, neuBis) = Zustand.stummLesen()
        let neuSolo = Zustand.soloLesen()
        fristStellen([neuBis, neuSolo].compactMap { $0 }.min())
        if neu != lage || neuGestoert != gestoert || neuPausiert != pausiert
            || neuOhneKopfhoerer != kopfhoererFehlt
            || neuCoreAudio != coreAudioHaengt || neuStumm != stumm || neuBis != stummBis
            || neuSolo != soloBis {
            lage = neu
            gestoert = neuGestoert
            pausiert = neuPausiert
            kopfhoererFehlt = neuOhneKopfhoerer
            coreAudioHaengt = neuCoreAudio
            stumm = neuStumm
            stummBis = neuBis
            soloBis = neuSolo
            geaendert?()
        }
    }

    /// Ende von Solo wie solo_lesen im Hook-Skript: die späteste Frist der Zeilen FRIST<TAB>NAME;
    /// ohne Datei, unlesbar, ohne gültige Zeile oder vorbei nil
    static func soloLesen(jetzt: Date = Date()) -> Date? {
        let pfad = Kennung.stummOrdner.appendingPathComponent(Kennung.soloDatei).path
        guard let daten = FileManager.default.contents(atPath: pfad),
              let text = String(data: daten, encoding: .utf8) else { return nil }
        let fristen = text.split(separator: "\n").compactMap { zeile -> Double? in
            let teile = zeile.split(separator: "\t", maxSplits: 1)
            guard teile.count == 2, !teile[0].isEmpty,
                  teile[0].allSatisfy({ $0 >= "0" && $0 <= "9" }),
                  !teile[1].trimmingCharacters(in: .whitespaces).isEmpty else { return nil }
            return Double(teile[0])
        }
        guard let spaeteste = fristen.max() else { return nil }
        let bis = Date(timeIntervalSince1970: spaeteste)
        return bis > jetzt ? bis : nil
    }

    /// Stummschalter wie stumm_lesen im Hook-Skript: ohne Datei laut; die zweite Zeile ist die
    /// Frist in Sekunden seit 1970, nur Ziffern. Vorbei heißt laut. Ohne Frist, mit einer Zeile,
    /// die keine Zahl ist, oder unlesbar heißt stumm ohne Frist
    static func stummLesen(jetzt: Date = Date()) -> (stumm: Bool, bis: Date?) {
        let pfad = Kennung.stummOrdner.appendingPathComponent(Kennung.stummDatei).path
        guard FileManager.default.fileExists(atPath: pfad) else { return (false, nil) }
        guard let daten = FileManager.default.contents(atPath: pfad),
              let text = String(data: daten, encoding: .utf8) else { return (true, nil) }
        let zeilen = text.split(separator: "\n", omittingEmptySubsequences: false)
        let zeile = zeilen.count > 1
            ? zeilen[1].trimmingCharacters(in: .whitespacesAndNewlines) : ""
        guard !zeile.isEmpty, zeile.allSatisfy({ $0 >= "0" && $0 <= "9" }),
              let sekunden = Double(zeile) else { return (true, nil) }
        let bis = Date(timeIntervalSince1970: sekunden)
        return bis > jetzt ? (true, bis) : (false, nil)
    }

    /// Lautstärke in Prozent wie lautstaerke_lesen im Hook-Skript: ohne Datei, unlesbar oder
    /// ohne Zahl in der ersten Zeile 100, über 100 gilt 100. Gelesen, wenn das Menü aufgeht;
    /// geschrieben wird sie nur über den Kern
    static func lautstaerkeLesen() -> Int {
        let pfad = Kennung.stummOrdner.appendingPathComponent(Kennung.lautstaerkeDatei).path
        guard let daten = FileManager.default.contents(atPath: pfad),
              let text = String(data: daten, encoding: .utf8) else { return 100 }
        let zeile = text.split(separator: "\n", maxSplits: 1, omittingEmptySubsequences: false)
            .first.map { $0.trimmingCharacters(in: .whitespacesAndNewlines) } ?? ""
        guard !zeile.isEmpty, zeile.allSatisfy({ $0 >= "0" && $0 <= "9" }) else { return 100 }
        // Zu groß für Int heißt nil, also ebenfalls 100
        return min(Int(zeile) ?? 100, 100)
    }

    /// Antworten ausreden lassen an: Die Datei liegt nicht (ausreden_an im Hook-Skript)
    static func ausredenAn() -> Bool {
        !FileManager.default.fileExists(
            atPath: Kennung.stummOrdner.appendingPathComponent(Kennung.ausredenAusDatei).path)
    }

    /// Pause bei belegtem Mikrofon an: Die Datei liegt (mikrofon_an im Hook-Skript)
    static func mikrofonAn() -> Bool {
        FileManager.default.fileExists(
            atPath: Kennung.stummOrdner.appendingPathComponent(Kennung.mikrofonDatei).path)
    }

    /// Nur mit Kopfhörer sprechen an: Die Datei liegt (nur_kopfhoerer_an im Hook-Skript)
    static func nurKopfhoererAn() -> Bool {
        FileManager.default.fileExists(
            atPath: Kennung.stummOrdner.appendingPathComponent(Kennung.nurKopfhoererDatei).path)
    }

    /// Sprechmarke in Apps zeigen an: Die Datei liegt (marke_zeigen_an im Hook-Skript)
    static func markeAn() -> Bool {
        FileManager.default.fileExists(
            atPath: Kennung.stummOrdner.appendingPathComponent(Kennung.markeDatei).path)
    }

    /// Andere Töne dämpfen an: Die Datei liegt (daempfen_an im Hook-Skript)
    static func vorratAn() -> Bool {
        !FileManager.default.fileExists(
            atPath: Kennung.stummOrdner.appendingPathComponent(Kennung.vorratAusDatei).path)
    }

    static func daempfenAn() -> Bool {
        FileManager.default.fileExists(
            atPath: Kennung.stummOrdner.appendingPathComponent(Kennung.daempfenDatei).path)
    }

    /// Wann der Schalter zuletzt geschrieben wurde; nil, wenn er aus ist. So fällt auch ein Aus und An
    /// zwischen zwei Blicken auf
    static func daempfenSeit() -> Date? {
        let pfad = Kennung.stummOrdner.appendingPathComponent(Kennung.daempfenDatei).path
        return (try? FileManager.default.attributesOfItem(atPath: pfad))?[.modificationDate] as? Date
    }

    /// Stärke in Prozent wie daempfung_lesen im Hook-Skript: ohne Datei oder ohne Zahl in der
    /// ersten Zeile Kennung.daempfungVorgabe, über 100 gilt 100
    static func daempfungLesen() -> Int {
        let pfad = Kennung.stummOrdner.appendingPathComponent(Kennung.daempfungDatei).path
        guard let daten = FileManager.default.contents(atPath: pfad),
              let text = String(data: daten, encoding: .utf8) else { return Kennung.daempfungVorgabe }
        let zeile = text.split(separator: "\n", maxSplits: 1, omittingEmptySubsequences: false)
            .first.map { $0.trimmingCharacters(in: .whitespacesAndNewlines) } ?? ""
        guard !zeile.isEmpty, zeile.allSatisfy({ $0 >= "0" && $0 <= "9" }) else {
            return Kennung.daempfungVorgabe
        }
        return min(Int(zeile) ?? 100, 100)
    }

    /// Einmal zur Frist neu lesen, nicht selbst auf laut stellen: Ein Hook vor v0.34.0 kann die
    /// Datei inzwischen an Ort und Stelle überschrieben haben, und das meldet der Ordner nicht.
    /// Die Wanduhr läuft im Ruhezustand weiter; eine Sekunde Zugabe, damit die Frist sicher vorbei
    /// ist, wenn lesen sie prüft
    private func fristStellen(_ bis: Date?) {
        fristTimer?.cancel()
        fristTimer = nil
        guard let bis else { return }
        let timer = DispatchSource.makeTimerSource(queue: .main)
        timer.schedule(wallDeadline: .now() + max(0, bis.timeIntervalSinceNow) + 1)
        timer.setEventHandler { [weak self] in self?.lesen() }
        timer.resume()
        fristTimer = timer
    }

    /// Status des Dienstes über den Socket (eine JSON-Zeile hin, eine zurück), mit kurzer
    /// Frist; nil, wenn keiner läuft
    static func status(fertig: @escaping ([String: Any]?) -> Void) {
        DispatchQueue.global(qos: .userInitiated).async {
            let antwort = anfrage(#"{"cmd": "status"}"#)
            DispatchQueue.main.async { fertig(antwort) }
        }
    }

    private static func anfrage(_ zeile: String) -> [String: Any]? {
        let pfad = Kennung.dienstOrdner.appendingPathComponent(Kennung.socketDatei).path
        let fd = socket(AF_UNIX, SOCK_STREAM, 0)
        guard fd >= 0 else { return nil }
        defer { close(fd) }
        // Schließt der Dienst vor dem Schreiben, soll es scheitern und nicht mit SIGPIPE die App
        // beenden
        var an: Int32 = 1
        setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &an, socklen_t(MemoryLayout<Int32>.size))
        var frist = timeval(tv_sec: 2, tv_usec: 0)
        setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &frist, socklen_t(MemoryLayout<timeval>.size))
        setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &frist, socklen_t(MemoryLayout<timeval>.size))
        var adresse = sockaddr_un()
        adresse.sun_family = sa_family_t(AF_UNIX)
        let bytes = Array(pfad.utf8)
        guard bytes.count < MemoryLayout.size(ofValue: adresse.sun_path) else { return nil }
        withUnsafeMutableBytes(of: &adresse.sun_path) { ziel in
            for (i, b) in bytes.enumerated() { ziel[i] = b }
        }
        let verbunden = withUnsafePointer(to: &adresse) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) {
                connect(fd, $0, socklen_t(MemoryLayout<sockaddr_un>.size))
            }
        }
        guard verbunden == 0 else { return nil }
        let senden = Array((zeile + "\n").utf8)
        guard write(fd, senden, senden.count) == senden.count else { return nil }
        var daten = Data()
        var puffer = [UInt8](repeating: 0, count: 4096)
        while !daten.contains(UInt8(ascii: "\n")) {
            let n = read(fd, &puffer, puffer.count)
            if n <= 0 { break }
            daten.append(contentsOf: puffer[0..<n])
        }
        return (try? JSONSerialization.jsonObject(with: daten)) as? [String: Any]
    }
}
