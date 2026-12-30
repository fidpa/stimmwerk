// main.swift - Start der Menüleisten-Hülle für Stimmwerk
//
// Die Hülle ruft den Kern im Bundle auf (Contents/Resources/stimmwerk) oder den Klon, auf den
// die Hooks zeigen (Kern.swift). Der Dienst nutzt den gemeinsamen Socket
// ~/Library/Caches/stimmwerk/sprechdienst.sock, den auch ein Klon und die Hooks nutzen. Gebaut
// von app/bauen.sh mit xcrun swiftc, ohne Xcode-Projekt. Texte stehen in Texte.swift, Namen und
// Pfade in Kennung.swift, das Symbol in Symbol.swift, das Menü in Menue.swift, das
// Einrichtungsfenster in Einrichtung.swift, das Dämpfen anderer Töne in Daempfer.swift,
// der Neustart von Core Audio und die Mitteilung dazu in CoreAudio.swift, die Tastenkürzel in
// Tastenkuerzel.swift und ihr Fenster in TastenkuerzelFenster.swift.
import AppKit

final class AppDelegate: NSObject, NSApplicationDelegate {
    private let menue = Menue()

    func applicationDidFinishLaunching(_ notification: Notification) {
        menue.starten()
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
