// Zustand.swift - Zustand des Dienstes und des Stummschalters, ohne im Takt zu fragen
//
// Der Dienst schreibt sprechdienst.zustand neben seinen Socket (Docstring von
// werkzeuge/sprechdienst.py), der Stummschalter ist die Datei stumm unter ~/.cache/stimmwerk.
// Beide Ordner beobachtet die App mit einer DispatchSource; ein Wechsel ersetzt die Datei per
// rename, das meldet der Ordner. Den ausführlichen Status holt sie nur, wenn das Menü aufgeht.
import Darwin
import Foundation

enum Lage {
    case aus, laedt, bereit, spricht, fehler
}

final class Zustand {
    private(set) var lage = Lage.aus
    private(set) var stumm = false
    var geaendert: (() -> Void)?
    private var quellen: [DispatchSourceFileSystemObject] = []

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
        lesen()
    }

    /// Dateien lesen; eine Zustandsdatei, deren Prozess nicht mehr lebt (Absturz), heißt aus
    func lesen() {
        var neu = Lage.aus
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
        }
        let neuStumm = FileManager.default.fileExists(
            atPath: Kennung.stummOrdner.appendingPathComponent(Kennung.stummDatei).path)
        if neu != lage || neuStumm != stumm {
            lage = neu
            stumm = neuStumm
            geaendert?()
        }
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
