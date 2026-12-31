// main.swift - Start der Menüleisten-Hülle für Stimmwerk
//
// Die Hülle ruft den Kern im Bundle auf (Contents/Resources/stimmwerk) oder den Klon, auf den
// die Hooks zeigen (Kern.swift). Der Dienst nutzt den gemeinsamen Socket
// ~/Library/Caches/stimmwerk/sprechdienst.sock, den auch ein Klon und die Hooks nutzen. Gebaut
// von app/bauen.sh mit xcrun swiftc, ohne Xcode-Projekt. Texte stehen in Texte.swift, Namen und
// Pfade in Kennung.swift, das Symbol in Symbol.swift, das Menü in Menue.swift, das
// Einrichtungsfenster in Einrichtung.swift, das Dämpfen anderer Töne in Daempfer.swift,
// der Neustart von Core Audio und die Mitteilung dazu in CoreAudio.swift, die Tastenkürzel in
// Tastenkuerzel.swift und ihr Fenster in TastenkuerzelFenster.swift, das Vorlesen von markiertem
// Text in Vorlesen.swift, ob macOS die App schließen darf in Beenden.swift.
import AppKit

final class AppDelegate: NSObject, NSApplicationDelegate {
    private let menue = Menue()

    func applicationDidFinishLaunching(_ notification: Notification) {
        menue.starten()
        // Startet macOS die App für den Dienst, ruft es ihn gleich nach dieser Methode auf
        NSApp.servicesProvider = menue.vorleser
        // Nach dem ersten Start steht der Eintrag so nach 1 s in den Menüs, sonst nach 11 s
        // (gemessen am 31.12.2026 unter macOS 27.3)
        NSUpdateDynamicServices()
    }

    /// Doppelklick auf die laufende App
    func applicationShouldHandleReopen(_ sender: NSApplication,
                                       hasVisibleWindows: Bool) -> Bool {
        Beenden.benutzt = true
        menue.wiederGeoeffnet()
        return true
    }

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        Beenden.antwort()
    }

    /// Wache des Dämpfens beenden und einen Tap auflösen; endete die App ohne das, endet der Tap
    /// mit ihr, die Wache merkt es am Elternprozess
    func applicationWillTerminate(_ notification: Notification) {
        menue.vorEnde()
    }
}

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
app.setActivationPolicy(.accessory)
app.run()
