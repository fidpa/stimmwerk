// app_fehler_pruefung.swift - Prüfungen zu Einrichtung, Kern, Beenden, Dialog und Zustand der Mac-App,
// mit dem Argument „daempfer“ die aus daempfer_pruefung.swift
//
// Übersetzt und gestartet von tests/test_app_fehler.py, zusammen mit allen Quellen der App außer
// main.swift. Das Menü entsteht nie, der Kern ist ein Ersatz im Ordner des Programms, und Kennung.swift
// ist eine Kopie, deren Pfade im Ordner des Tests liegen. Fenster entstehen, kommen aber nicht auf den
// Bildschirm. Exit 0, wenn alles stimmt; je Abweichung eine Zeile, am Ende die Anzahl.
import AppKit
import SwiftUI

/// Verdeckt connect aus Darwin auch in Zustand.swift: So lange hat die Gegenseite Zeit, die
/// Verbindung zu schließen, bevor die App schreibt
nonisolated(unsafe) var nachVerbinden: UInt32 = 0
func connect(_ fd: Int32, _ adresse: UnsafePointer<sockaddr>, _ laenge: socklen_t) -> Int32 {
    let ergebnis = Darwin.connect(fd, adresse, laenge)
    if nachVerbinden > 0 { usleep(nachVerbinden) }
    return ergebnis
}

@main
enum Pruefung {
    static var geprueft = 0, falsch = 0
    static let home = URL(fileURLWithPath: ProcessInfo.processInfo.environment["HOME"]!)

    static func gleich<W: Equatable>(_ ist: W, _ soll: W, _ was: String) {
        geprueft += 1
        if ist != soll {
            falsch += 1
            print("FALSCH: \(was): \(ist), erwartet \(soll)")
        }
    }

    /// Lässt den Hauptthread laufen, bis die Bedingung gilt, höchstens frist Sekunden
    @discardableResult
    static func warte(_ frist: TimeInterval = 15, bis bedingung: () -> Bool) -> Bool {
        let ende = Date() + frist
        while !bedingung() {
            guard Date() < ende else { return false }
            RunLoop.main.run(mode: .default, before: Date() + 0.02)
        }
        return true
    }

    // MARK: Ersatzkern

    /// Shell-Text, den der Ersatzkern ausführt; $N ist die Nummer des Aufrufs, $* sind die Argumente
    static func verhalten(_ text: String) {
        try? FileManager.default.removeItem(at: home.appendingPathComponent("aufrufe"))
        try! text.write(to: home.appendingPathComponent("verhalten"), atomically: true, encoding: .utf8)
    }
    static func aufrufe() -> [String] {
        ((try? String(contentsOf: home.appendingPathComponent("aufrufe"), encoding: .utf8)) ?? "")
            .split(separator: "\n").map(String.init)
    }
    /// Nächster Aufruf erst, wenn der vorige beim Ersatzkern angekommen ist; sonst wäre $N Zufall
    static func warteAufAufruf(_ n: Int) {
        gleich(warte { aufrufe().count >= n }, true, "Aufruf \(n) kam an")
    }

    static func main() {
        // Zeilenweise: Nach einem Hänger steht sonst nicht da, wie weit es kam
        setvbuf(stdout, nil, _IOLBF, 0)
        NSApplication.shared.setActivationPolicy(.prohibited)
        if CommandLine.arguments.contains("daempfer") {
            daempferPruefen()
        } else {
            appPruefen()
        }
        print("\(geprueft) geprüft, \(falsch) falsch")
        exit(falsch == 0 ? 0 : 1)
    }

    static func appPruefen() {
        fensterVerbergen()
        planUeberholt()
        planGleicheEingabe()
        planFehlerUeberholt()
        planNochNichtDa()
        planUmstellenGescheitert()
        planGescheitert()
        planEintragen()
        einrichtungPasstInsFenster()
        einrichtungGibtModellFrei()
        hookStand()
        beenden()
        dialogLaesstWarteschlangeLaufen()
        dienstSchliesstVorher()
    }

    /// NSWindow und NSApp zeigen und aktivieren in diesem Programm nichts
    static func fensterVerbergen() {
        let nichts: @convention(block) (AnyObject, AnyObject?) -> Void = { _, _ in }
        let nichtAktiv: @convention(block) (AnyObject, Bool) -> Void = { _, _ in }
        method_setImplementation(
            class_getInstanceMethod(NSWindow.self, #selector(NSWindow.makeKeyAndOrderFront(_:)))!,
            imp_implementationWithBlock(nichts))
        method_setImplementation(
            class_getInstanceMethod(NSApplication.self,
                                    #selector(NSApplication.activate(ignoringOtherApps:)))!,
            imp_implementationWithBlock(nichtAktiv))
    }

    // MARK: Plan der Einrichtung

    /// Antwort mit den Schaltern als Prüfwert, damit sichtbar ist, zu welcher Eingabe sie gehört
    static let antwort = #"echo "{\"pruefwert\": \"$*\", \"schritte\": [], \"konflikte\": []}""#

    static func planUeberholt() {
        verhalten(#"[ "$N" = 1 ] && sleep 0.6; "# + antwort)
        let modell = EinrichtungsModell()
        modell.planHolen()
        warteAufAufruf(1)
        modell.ansageWarten = true
        modell.planHolen()
        gleich(modell.pruefwert, "", "gesperrt, bis der Plan zu den Schaltern da ist")
        gleich(warte { !modell.pruefwert.isEmpty }, true, "Plan kam")
        warte(1) { false }
        gleich(modell.pruefwert.contains("--ansage-warten"), true, "der Plan gehört zu den Schaltern")
        // Umgekehrt: Kommt nur die alte Antwort, gilt sie nicht
        verhalten(#"[ "$N" = 1 ] && sleep 0.3 || sleep 1.5; "# + antwort)
        modell.ansageWarten = false
        modell.planHolen()
        warteAufAufruf(1)
        modell.anzeige = true
        modell.planHolen()
        warteAufAufruf(2)
        warte(0.8) { false }
        gleich(modell.pruefwert, "", "Antwort zu alten Schaltern gilt nicht")
        gleich(warte { modell.pruefwert.contains("--anzeige") }, true, "die jüngere gilt")
    }

    static func planGleicheEingabe() {
        verhalten(##"[ "$N" = 1 ] && sleep 0.6; echo "{\"pruefwert\": \"Antwort $N\"}""##)
        let modell = EinrichtungsModell()
        modell.planHolen()
        warteAufAufruf(1)
        modell.planHolen()
        gleich(warte { modell.pruefwert == "Antwort 2" }, true, "zweite Antwort kam zuerst")
        warte(1) { false }
        gleich(modell.pruefwert, "Antwort 2", "die ältere überschreibt sie nicht")
        // In der richtigen Reihenfolge gilt schon die erste, sonst bliebe das Fenster lange leer
        verhalten(##"sleep "0.$((N * 4))"; echo "{\"pruefwert\": \"Antwort $N\"}""##)
        modell.planHolen()
        warteAufAufruf(1)
        modell.planHolen()
        gleich(warte { modell.pruefwert == "Antwort 1" }, true, "die erste gilt sofort")
        gleich(warte { modell.pruefwert == "Antwort 2" }, true, "danach die zweite")
    }

    static func planFehlerUeberholt() {
        verhalten(##"sleep "0.$((N * 4))"; [ "$N" = 1 ] && { echo '{"fehler": "nicht lesbar"}'; exit 1; }; echo '{"pruefwert": "da"}'"##)
        let modell = EinrichtungsModell()
        modell.planHolen()
        warteAufAufruf(1)
        modell.planHolen()
        gleich(warte { modell.meldung == "nicht lesbar" }, true, "der erste Plan scheitert")
        gleich(warte { modell.pruefwert == "da" }, true, "der zweite kommt")
        gleich(modell.meldung, "", "die Meldung des ersten ist weg")
    }

    static func planNochNichtDa() {
        verhalten("sleep 0.3; " + antwort)
        let modell = EinrichtungsModell()
        modell.planHolen()
        modell.eintragen(umstellen: false)
        modell.eintragen(umstellen: true)
        gleich(modell.arbeitet, false, "ohne Plan trägt nichts ein")
        gleich(warte { !modell.pruefwert.isEmpty }, true, "Plan kam danach")
        gleich(aufrufe().filter { $0.contains("--anwenden") }, [], "kein Schreiben ohne Prüfwert")
    }

    static let konflikt = #"{\"pruefwert\": \"erster\", \"konflikte\": [\"andere Installation in /klon\"]}"#

    static func planUmstellenGescheitert() {
        verhalten(#"case "$*" in *--umstellen*) echo '{"fehler": "Umstellen geht nicht"}'; exit 1;; esac; echo ""#
                  + konflikt + #""; exit 1"#)
        let modell = EinrichtungsModell()
        modell.planHolen()
        gleich(warte { modell.planFehlt }, true, "gescheitertes Umstellen bietet Erneut an")
        gleich(modell.meldung, "Umstellen geht nicht", "und nennt den Grund")
        modell.eintragen(umstellen: true)
        gleich(aufrufe().filter { $0.contains("--anwenden") }, [], "Umstellen bleibt gesperrt")
        // Mit Konflikten kommt vom Kern auch ein Prüfwert
        verhalten(#"case "$*" in *--umstellen*) echo '{"pruefwert": "x", "konflikte": ["eigene Datei"]}'; exit 1;; esac; echo ""#
                  + konflikt + #""; exit 1"#)
        modell.planHolen()
        gleich(warte { modell.planFehlt }, true, "Konflikt beim Umstellen")
        gleich([modell.meldung, modell.pruefwertUmstellen], ["eigene Datei", ""], "nennt ihn und sperrt")
        // Danach klappt es
        verhalten(#"case "$*" in *--umstellen*) echo '{"pruefwert": "zweiter"}'; exit;; esac; echo ""#
                  + konflikt + #""; exit 1"#)
        modell.planHolen()
        gleich(warte { modell.pruefwertUmstellen == "zweiter" }, true, "Erneut holt beide Pläne")
        gleich(modell.meldung, "", "ohne die alte Meldung")
        gleich(modell.planFehlt, false, "und ohne Erneut")
    }

    static func planGescheitert() {
        verhalten(#"echo '{"fehler": "settings.json nicht lesbar"}'; exit 1"#)
        let modell = EinrichtungsModell()
        modell.planHolen()
        gleich(warte { modell.planFehlt }, true, "gescheiterter Plan bietet Erneut an")
        gleich(modell.meldung, "settings.json nicht lesbar", "und nennt den Grund")
    }

    static func planEintragen() {
        verhalten(antwort)
        let modell = EinrichtungsModell()
        var erledigt = 0
        modell.erledigt = { erledigt += 1 }
        modell.planHolen()
        warte { !modell.pruefwert.isEmpty }
        let wert = modell.pruefwert
        modell.eintragen(umstellen: false)
        modell.eintragen(umstellen: false)
        gleich(warte { modell.schritt == 4 }, true, "eingetragen")
        gleich(erledigt, 1, "einmal")
        let geschrieben = aufrufe().filter { $0.contains("--anwenden") }
        gleich(geschrieben.count, 1, "ein zweites Enter schreibt nicht noch einmal")
        gleich(geschrieben.first?.contains("--anwenden \(wert) --json"), true, "mit dem Prüfwert des Plans")
    }

    // MARK: Fenster der Einrichtung

    /// Streifen des Fensters von oben (oder von unten) als Bild
    static func streifen(_ modell: EinrichtungsModell, oben: Bool) -> Data {
        let ansicht = NSHostingView(rootView: EinrichtungsAnsicht(modell: modell) {})
        ansicht.appearance = NSAppearance(named: .aqua)
        ansicht.frame = NSRect(origin: .zero, size: EinrichtungsAnsicht.groesse)
        let fenster = NSWindow(contentRect: ansicht.frame, styleMask: [.titled], backing: .buffered,
                               defer: false)
        fenster.isReleasedWhenClosed = false
        fenster.contentView = ansicht
        ansicht.layoutSubtreeIfNeeded()
        warte(0.2) { false }
        let bild = ansicht.bitmapImageRepForCachingDisplay(in: ansicht.bounds)!
        ansicht.cacheDisplay(in: ansicht.bounds, to: bild)
        if let ordner = ProcessInfo.processInfo.environment["BILDER"], oben {
            let name = "schritt\(modell.schritt)\(modell.meldung.isEmpty ? "" : "-voll").png"
            try! bild.representation(using: .png, properties: [:])!
                .write(to: URL(fileURLWithPath: ordner).appendingPathComponent(name))
        }
        let hoehe = bild.pixelsHigh * 45 / Int(ansicht.frame.height)
        let anfang = oben ? 0 : (bild.pixelsHigh - hoehe) * bild.bytesPerRow
        return Data(bytes: bild.bitmapData! + anfang, count: hoehe * bild.bytesPerRow)
    }

    static func einrichtungPasstInsFenster() {
        verhalten("echo '{}'")
        let leer = Data(count: 0)
        for schritt in 0...4 {
            let modell = EinrichtungsModell()
            modell.schritt = schritt
            let bild = streifen(modell, oben: true)
            gleich(bild != leer && Set(bild).count > 8, true, "Schritt \(schritt): Kopf ist gezeichnet")
        }
        let modell = EinrichtungsModell()
        modell.schritt = 3
        let kopf = streifen(modell, oben: true), fuss = streifen(modell, oben: false)
        // Mehr, als in das Fenster passt
        modell.stimmeHinweis = String(repeating: "Die Stimme ist nicht gespeichert. ", count: 6)
        modell.meldung = (1...12).map { "Zeile \($0) der Meldung" }.joined(separator: "\n")
        gleich(streifen(modell, oben: true) == kopf, true, "Kopf bleibt stehen, wenn der Inhalt höher ist")
        gleich(streifen(modell, oben: false) == fuss, true, "ebenso die Knöpfe unten")
    }

    static func einrichtungGibtModellFrei() {
        final class Schwach { weak var modell: EinrichtungsModell?; init(_ m: EinrichtungsModell?) { modell = m } }
        verhalten("echo '{}'")
        var modelle: [Schwach] = []
        for _ in 0..<5 {
            autoreleasepool {
                let einrichtung = EinrichtungsFenster()
                einrichtung.zeigen {}
                let fenster = NSApp.windows.first { $0.title == Texte.fensterTitel }
                let inhalt = fenster?.contentViewController as? NSHostingController<EinrichtungsAnsicht>
                modelle.append(Schwach(inhalt?.rootView.modell))
                gleich(modelle.last?.modell != nil, true, "Fenster hat ein Modell")
                fenster?.close()
                fenster?.title = ""
                fenster?.contentViewController = nil
            }
            warte(0.1) { false }
        }
        warte(3) { modelle.allSatisfy { $0.modell == nil } }
        gleich(modelle.filter { $0.modell != nil }.count, 0, "Modelle nach dem Schließen")
    }

    // MARK: Welcher Kern gilt

    static func hookStand() {
        func stand(_ aus: String, fehler: String = "", rc: Int32 = 1) -> HookStand {
            HookStand(Lauf(rc: rc, aus: aus, fehler: fehler))
        }
        let klon = home.appendingPathComponent("klon")
        let skript = klon.appendingPathComponent(Kennung.hookSkript).path
        let bisher = Kern(ordner: klon, python: klon, imBundle: false)

        let keine = stand(#"{"hooks_kern": [], "zeilen": []}"#)
        gleich(keine, .bekannt([]), "keine Hooks eingetragen")
        gleich(keine.kern(bisher: bisher), .bundle, "dann spricht das Bundle")
        gleich(keine.grund, nil, "das ist kein Fehler")

        let eine = stand(#"{"hooks_kern": ["\#(skript)"]}"#)
        gleich(eine.kern(bisher: .bundle).ordner.path, klon.path, "eine Installation: ihr Kern")
        gleich(stand(#"{"hooks_kern": ["/a/b/c/d", "/e/f/g/h"]}"#).kern(bisher: bisher), .bundle, "zwei")
        gleich(stand(#"{"hooks_kern": ["/weg/b/c/d"]}"#).kern(bisher: bisher), .bundle, "ohne Python")

        let kaputt = stand(#"{"hooks_kern": null, "zeilen": [{"bereich": "Hooks", "stufe": "ok", "text": "da"}, {"bereich": "Hooks", "stufe": "fehler", "text": "settings.json nicht lesbar"}]}"#)
        gleich(kaputt, .unbekannt("settings.json nicht lesbar"), "unlesbar ist nicht leer")
        gleich(kaputt.kern(bisher: bisher), bisher, "der bisherige Kern bleibt")
        gleich(stand("", fehler: "Traceback\nImportError: x"), .unbekannt("ImportError: x"),
               "gescheitertes pruefen")
        gleich(stand("", fehler: "kein Programm", rc: Lauf.nichtGestartet).grund, "kein Programm",
               "nicht gestartet")

        let zeilen: [String: Any] = ["zeilen": []]
        gleich([true, false].map { keine.einstellungenGelten(zeilen, gelesen: $0) }, [true, true],
               "lesbar: Stimme und Tempo gelten")
        gleich([true, false].map { kaputt.einstellungenGelten(zeilen, gelesen: $0) }, [false, true],
               "unlesbar: nur, wenn noch nichts gelesen ist")
        gleich(kaputt.einstellungenGelten([:], gelesen: false), false, "ohne Zeilen bleibt eine Wahl im Menü")

        func faellig(_ s: HookStand, gezeigt: Bool = false, aktion: Bool = false,
                     geoeffnet: Bool = false) -> Bool {
            s.einrichtungFaellig(gezeigt: gezeigt, aktionGerufen: aktion, geoeffnet: geoeffnet)
        }
        gleich(faellig(keine), true, "erster Start ohne Hooks: einrichten")
        gleich(faellig(kaputt), false, "unlesbar: nicht")
        gleich(faellig(eine), false, "eingetragen: nicht")
        gleich(faellig(keine, gezeigt: true), false, "schon gezeigt: nicht")
        gleich(faellig(keine, aktion: true), false, "von einer Aktion gestartet: nicht")
        gleich(faellig(keine, aktion: true, geoeffnet: true), true, "danach selbst geöffnet: einrichten")
        gleich(faellig(keine, gezeigt: true, geoeffnet: true), false, "geöffnet, aber schon gezeigt")
    }

    // MARK: Beenden

    static func beenden() {
        let linkd = "/usr/libexec/linkd"
        gleich(Beenden.bleibt(absender: linkd, benutzt: true), true, "benutzt: bleibt offen")
        gleich(Beenden.bleibt(absender: linkd, benutzt: false), false, "nur eine Aktion: schließt sich")
        for anderer in ["", "/sbin/launchd", "/usr/bin/osascript", "/tmp/usr/libexec/linkd"] {
            gleich(Beenden.bleibt(absender: anderer, benutzt: true), false, "Beenden durch „\(anderer)“ gilt")
        }
        gleich(Beenden.absender(nil), "", "Beenden über das Menü hat keinen Absender")
        gleich(Beenden.antwort() == .terminateNow, true, "ohne Ereignis endet die App")
        let ereignis = NSAppleEventDescriptor(
            eventClass: AEEventClass(kCoreEventClass), eventID: AEEventID(kAEQuitApplication),
            targetDescriptor: nil, returnID: AEReturnID(kAutoGenerateReturnID),
            transactionID: AETransactionID(kAnyTransactionID))
        gleich(Beenden.absender(ereignis), "", "Ereignis ohne Absender")
        // Den Absender setzt macOS selbst, von Hand lässt er sich nicht eintragen; hier deshalb nur
        // der Weg von der PID zum Programm
        gleich(Beenden.programm(getpid()), home.appendingPathComponent("pruefung").path,
               "Programm des Absenders")
        gleich(Beenden.programm(0), "", "ohne PID")

        let brett = NSPasteboard(name: NSPasteboard.Name("stimmwerk-app-fehler"))
        defer { brett.releaseGlobally() }
        brett.clearContents()
        Beenden.benutzt = false
        var satz: NSString = ""
        Vorleser(hinweis: { _ in }, einrichten: {}, fokus: FokusRueckgabe(ziel: { nil }))
            .vorlesen(brett, userData: nil, error: &satz)
        gleich(Beenden.benutzt, true, "der Dienst zählt als benutzt")
    }

    // MARK: Dialog und Socket

    static func dialogLaesstWarteschlangeLaufen() {
        var offen = false, waehrend = false, zu = false
        DispatchQueue.main.async {
            Dialog.oeffnen {
                offen = true
                // Steht für runModal: ein eigener RunLoop, bis der Nutzer schließt
                waehrend = warte(2) { zu }
            }
        }
        DispatchQueue.global().asyncAfter(deadline: .now() + 0.3) {
            DispatchQueue.main.async { zu = true }
        }
        gleich(warte { offen && zu }, true, "der Dialog ging auf")
        gleich(waehrend, true, "Ergebnisse kommen an, während der Dialog offen ist")
    }

    /// Endet das Programm hier mit Signal 13, fehlt SO_NOSIGPIPE
    static func dienstSchliesstVorher() {
        let ordner = Kennung.dienstOrdner
        try! FileManager.default.createDirectory(at: ordner, withIntermediateDirectories: true)
        let fd = socket(AF_UNIX, SOCK_STREAM, 0)
        var adresse = sockaddr_un()
        adresse.sun_family = sa_family_t(AF_UNIX)
        let pfad = ordner.appendingPathComponent(Kennung.socketDatei).path
        precondition(pfad.utf8.count < MemoryLayout.size(ofValue: adresse.sun_path), "Pfad zu lang")
        withUnsafeMutableBytes(of: &adresse.sun_path) { $0.copyBytes(from: pfad.utf8) }
        let gebunden = withUnsafePointer(to: &adresse) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) {
                bind(fd, $0, socklen_t(MemoryLayout<sockaddr_un>.size))
            }
        }
        gleich([gebunden, listen(fd, 4)], [0, 0], "Ersatzdienst hört")
        nachVerbinden = 200_000
        defer { nachVerbinden = 0; close(fd) }
        DispatchQueue.global().async { close(accept(fd, nil, nil)) }
        var antwort: [String: Any]?? = nil
        Zustand.status { antwort = .some($0) }
        gleich(warte { antwort != nil }, true, "Status kam zurück")
        gleich(antwort! == nil, true, "ohne Antwort des Dienstes")
    }
}
