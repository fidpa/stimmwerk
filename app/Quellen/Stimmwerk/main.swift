// main.swift - Menüleisten-Hülle für Stimmwerk
//
// Ruft sprechen.sh aus dem Kern im Bundle auf (Contents/Resources/stimmwerk). Der Dienst nutzt den
// gemeinsamen Socket ~/Library/Caches/stimmwerk/sprechdienst.sock, den auch ein Klon und die Hooks
// nutzen. Gebaut von app/bauen.sh mit xcrun swiftc, ohne Xcode-Projekt. Texte stehen in
// Texte.swift, Namen in Kennung.swift, das Symbol in Symbol.swift.
import AppKit

final class AppDelegate: NSObject, NSApplicationDelegate {
    private var item: NSStatusItem!
    private let res = Bundle.main.resourceURL!

    private var sprechenSh: String {
        res.appendingPathComponent(Kennung.kern).appendingPathComponent(Kennung.sprechenSkript).path
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        item.button?.image = Symbol.orgelpfeifen()
        let menu = NSMenu()
        menu.addItem(NSMenuItem(title: Texte.probeSprechen, action: #selector(probe), keyEquivalent: "p"))
        menu.addItem(NSMenuItem(title: Texte.dienstBeenden, action: #selector(beenden), keyEquivalent: ""))
        menu.addItem(.separator())
        menu.addItem(NSMenuItem(title: Texte.appBeenden, action: #selector(quit), keyEquivalent: "q"))
        menu.items.forEach { $0.target = self }
        item.menu = menu
    }

    private func sprechen(_ args: [String]) {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/bin/bash")
        p.arguments = [sprechenSh] + args
        do { try p.run() } catch { NSLog("\(Texte.startFehlgeschlagen): \(error)") }
    }

    @objc private func probe() {
        sprechen(["--warten", "-v", Kennung.probeStimme, "-t", Kennung.probeTempo,
                  "--lauter", Kennung.probeLauter, Texte.probeSatz])
    }

    @objc private func beenden() { sprechen(["--beenden"]) }

    @objc private func quit() {
        NSApp.terminate(nil)
    }
}

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
app.setActivationPolicy(.accessory)
app.run()
