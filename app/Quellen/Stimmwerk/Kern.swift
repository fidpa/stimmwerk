// Kern.swift - Aufrufe des Python-Kerns: sprechen.sh, Hook-Skript und modelle.py
//
// Die App hat keine eigene Logik für Hooks, Einstellungen oder Modelle; sie ruft die Befehle des
// Kerns mit --json auf (Plan, Abschnitt 1). Kern ist der im Bundle oder ein Klon: Zeigen die
// Hooks in settings.json auf einen Klon, ruft die App für Probe, Stumm, Stopp, Nochmal, Verlauf,
// Stimme, Tempo und die Schalter des Menüs (Ausreden, Mikrofon, Sprechmarke) diesen auf, damit
// nur ein Dienst mit einem Stand spricht (pruefen --json, Feld hooks_kern).
import Foundation

struct Kern: Equatable, Sendable {
    let ordner: URL
    let python: URL
    let imBundle: Bool

    static let bundle: Kern = {
        let res = Bundle.main.resourceURL!
        return Kern(ordner: res.appendingPathComponent(Kennung.kern),
                    python: res.appendingPathComponent(Kennung.pythonImBundle), imBundle: true)
    }()

    /// Kern zu einem Hook-Skript aus hooks_kern (ORDNER/integrationen/claude-code/SKRIPT); nil,
    /// wenn dort kein Python liegt, mit dem er laufen kann
    static func zuSkript(_ pfad: String) -> Kern? {
        var ordner = URL(fileURLWithPath: pfad)
        for _ in 0..<3 { ordner.deleteLastPathComponent() }
        if ordner.standardizedFileURL.path == bundle.ordner.standardizedFileURL.path {
            return bundle
        }
        let python = ordner.appendingPathComponent(Kennung.pythonImKlon)
        guard FileManager.default.isExecutableFile(atPath: python.path) else { return nil }
        return Kern(ordner: ordner, python: python, imBundle: false)
    }

    var hookSkript: URL { ordner.appendingPathComponent(Kennung.hookSkript) }
    var modelleSkript: URL { ordner.appendingPathComponent(Kennung.modelleSkript) }
    var sprechenSh: URL { ordner.appendingPathComponent(Kennung.sprechenSkript) }

    /// Stimmen des Kerns: je eine .wav in stimmen/
    var stimmen: [String] {
        let dateien = (try? FileManager.default.contentsOfDirectory(
            atPath: ordner.appendingPathComponent(Kennung.stimmenOrdner).path)) ?? []
        return dateien.filter { $0.hasSuffix(".wav") }.map { String($0.dropLast(4)) }.sorted()
    }

    /// Umgebung für den Kern: nur was er braucht. Eine App aus dem Finder bekommt keine
    /// Shell-Umgebung, und PYTHONPATH oder PYTHONHOME eines Nutzers gehören nicht hinein
    static var umgebung: [String: String] {
        let eigene = ProcessInfo.processInfo.environment
        var env = ["PATH": Kennung.pfad, "LANG": eigene["LANG"] ?? "de_DE.UTF-8"]
        for name in ["HOME", "USER", "LOGNAME", "TMPDIR", "SSH_AUTH_SOCK", "CLAUDE_CONFIG_DIR",
                     "XDG_CONFIG_HOME", "HF_HOME", "STIMMWERK_STIMMEN"] {
            if let wert = eigene[name] { env[name] = wert }
        }
        return env
    }

    /// Python-Skript des Kerns; im Bundle mit -s -B wie die Hooks (kein Nutzer-site, kein
    /// Bytecode im signierten Bundle)
    func prozess(_ skript: URL, _ argumente: [String]) -> Process {
        let p = Process()
        p.executableURL = python
        p.arguments = (imBundle ? ["-s", "-B"] : []) + [skript.path] + argumente
        p.environment = Kern.umgebung
        p.currentDirectoryURL = ordner
        return p
    }

    func sprechen(_ argumente: [String]) -> Process {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/bin/bash")
        p.arguments = [sprechenSh.path] + argumente
        p.environment = Kern.umgebung
        return p
    }
}

/// Ergebnis eines Aufrufs: Exit-Code, stdout, stderr und die letzte JSON-Zeile von stdout
struct Lauf {
    /// rc eines Prozesses, der nicht startete; fehler ist dann der Text von macOS
    static let nichtGestartet: Int32 = -1

    let rc: Int32
    let aus: String
    let fehler: String

    var json: [String: Any] {
        for zeile in aus.split(separator: "\n").reversed() {
            if let daten = zeile.data(using: .utf8),
               let objekt = try? JSONSerialization.jsonObject(with: daten) as? [String: Any] {
                return objekt
            }
        }
        return [:]
    }

    /// Ein Satz für den Nutzer: Meldung aus dem JSON, sonst die letzte Zeile von stderr
    var meldung: String {
        if let text = json["fehler"] as? String, !text.isEmpty { return text }
        if let text = json["meldung"] as? String, !text.isEmpty { return text }
        return fehler.split(separator: "\n").last.map(String.init) ?? "Exit \(rc)"
    }
}

/// Was pruefen --json darüber sagt, welche Installationen die Hooks in settings.json aufrufen
enum HookStand: Equatable {
    /// Hook-Skripte; leer, wenn nichts eingetragen ist
    case bekannt([String])
    /// settings.json ist nicht lesbar, oder pruefen scheiterte, mit dem Grund. Das ist etwas
    /// anderes als „nichts eingetragen“: Es gilt weiter, was vorher galt
    case unbekannt(String)

    init(_ lauf: Lauf) {
        let json = lauf.json
        if let hooks = json["hooks_kern"] as? [String] {
            self = .bekannt(hooks)
            return
        }
        let zeilen = json["zeilen"] as? [[String: Any]] ?? []
        let grund = zeilen.first {
            $0["bereich"] as? String == "Hooks" && $0["stufe"] as? String == "fehler"
        }?["text"] as? String
        self = .unbekannt(grund ?? lauf.meldung)
    }

    var grund: String? {
        if case .unbekannt(let grund) = self { return grund }
        return nil
    }

    /// Kern, der spricht: der eine, auf den die Hooks zeigen, sonst der im Bundle; ist es
    /// unbekannt, bleibt der bisherige
    func kern(bisher: Kern) -> Kern {
        guard case .bekannt(let hooks) = self else { return bisher }
        return hooks.count == 1 ? (Kern.zuSkript(hooks[0]) ?? .bundle) : .bundle
    }

    /// Ob Stimme und Tempo aus derselben Antwort gelten. Bei unlesbarer settings.json stehen dort nur
    /// die aus der Einstellungsdatei; die sind besser als der Standard, aber nicht besser als schon
    /// gelesene. Ohne Zeilen steht dort nichts, und eine Wahl im Menü bleibt
    func einstellungenGelten(_ json: [String: Any], gelesen: Bool) -> Bool {
        grund == nil || !gelesen && json["zeilen"] != nil
    }

    /// Ob das Fenster der Einrichtung von selbst aufgeht: beim ersten Mal ohne eingetragene Hooks.
    /// Hat eine Aktion die App gestartet, sieht der Nutzer gerade nicht hin; dann erst, wenn er die
    /// App selbst öffnet
    func einrichtungFaellig(gezeigt: Bool, aktionGerufen: Bool, geoeffnet: Bool) -> Bool {
        self == .bekannt([]) && !gezeigt && (!aktionGerufen || geoeffnet)
    }
}

enum Aufruf {
    /// Prozess im Hintergrund laufen lassen; fertig kommt auf der Schlange auf, sonst auf dem
    /// Hauptthread. eingabe geht an stdin, gestartet kommt direkt nach dem Start
    static func starten(_ p: Process, eingabe: Data? = nil, auf schlange: DispatchQueue = .main,
                        gestartet: @escaping () -> Void = {}, fertig: @escaping (Lauf) -> Void) {
        let aus = Pipe(), fehler = Pipe()
        let ein = eingabe == nil ? nil : Pipe()
        p.standardOutput = aus
        p.standardError = fehler
        p.standardInput = ein ?? FileHandle.nullDevice
        DispatchQueue.global(qos: .userInitiated).async {
            do {
                try p.run()
            } catch {
                let lauf = Lauf(rc: Lauf.nichtGestartet, aus: "", fehler: "\(error)")
                schlange.async { fertig(lauf) }
                return
            }
            gestartet()
            if let ein, let eingabe {
                // Neben dem Lesen, sonst hielten sich ein langer Text und eine volle Ausgabe
                // gegenseitig auf. Endet der Kern vorher, soll das Schreiben scheitern und nicht
                // mit SIGPIPE die App beenden; warum er endete, sagt sein Exit-Code
                let griff = ein.fileHandleForWriting
                _ = fcntl(griff.fileDescriptor, F_SETNOSIGPIPE, 1)
                DispatchQueue.global().async {
                    try? griff.write(contentsOf: eingabe)
                    try? griff.close()
                }
            }
            // Beide Pipes lesen, bevor gewartet wird: Eine volle Pipe hielte den Prozess an
            var fehlerDaten = Data()
            let gruppe = DispatchGroup()
            gruppe.enter()
            DispatchQueue.global().async {
                fehlerDaten = fehler.fileHandleForReading.readDataToEndOfFile()
                gruppe.leave()
            }
            let ausDaten = aus.fileHandleForReading.readDataToEndOfFile()
            gruppe.wait()
            p.waitUntilExit()
            let lauf = Lauf(rc: p.terminationStatus,
                            aus: String(decoding: ausDaten, as: UTF8.self),
                            fehler: String(decoding: fehlerDaten, as: UTF8.self))
            schlange.async { fertig(lauf) }
        }
    }

    /// Prozess, dessen stdout JSON-Zeilen nach und nach schreibt (modelle.py laden --json);
    /// zeile kommt je Zeile auf dem Hauptthread, fertig am Ende
    static func zeilenweise(_ p: Process, zeile: @escaping ([String: Any]) -> Void,
                            fertig: @escaping (Lauf) -> Void) {
        let aus = Pipe(), fehler = Pipe()
        p.standardOutput = aus
        p.standardError = fehler
        p.standardInput = FileHandle.nullDevice
        var rest = Data()
        aus.fileHandleForReading.readabilityHandler = { griff in
            rest.append(griff.availableData)
            while let ende = rest.firstIndex(of: UInt8(ascii: "\n")) {
                let daten = rest[rest.startIndex..<ende]
                rest.removeSubrange(rest.startIndex...ende)
                if let objekt = try? JSONSerialization.jsonObject(with: Data(daten))
                    as? [String: Any] {
                    DispatchQueue.main.async { zeile(objekt) }
                }
            }
        }
        p.terminationHandler = { prozess in
            aus.fileHandleForReading.readabilityHandler = nil
            let fehlerDaten = fehler.fileHandleForReading.readDataToEndOfFile()
            let lauf = Lauf(rc: prozess.terminationStatus, aus: "",
                            fehler: String(decoding: fehlerDaten, as: UTF8.self))
            DispatchQueue.main.async { fertig(lauf) }
        }
        do {
            try p.run()
        } catch {
            fertig(Lauf(rc: Lauf.nichtGestartet, aus: "", fehler: "\(error)"))
        }
    }
}
