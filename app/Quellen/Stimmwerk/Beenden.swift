// Beenden.swift - Ob macOS die App nach einer Aktion aus der Kurzbefehle-App schließen darf
//
// Startet eine Aktion die App, bittet linkd sie 30 s nach der letzten Aktion per AppleEvent, sich zu
// beenden (gemessen am 31.12.2026 unter macOS 27.3; dokumentiert ist es nicht). Das ist richtig,
// solange nur eine Automation sie brauchte. Hat der Nutzer sie seitdem selbst benutzt, verschwände
// das Symbol unter seiner Hand. Jede andere Bitte gilt: Menü, Abmelden, Update, osascript.
import AppKit
import os

enum Beenden {
    /// Seit dem Start benutzt: Menü, Klick auf das Symbol, Tastenkürzel, Dienst oder noch einmal
    /// geöffnet. Nur auf dem Hauptthread
    static var benutzt = false

    /// Für applicationShouldTerminate
    static func antwort() -> NSApplication.TerminateReply {
        guard bleibt(absender: absender(NSAppleEventManager.shared().currentAppleEvent),
                     benutzt: benutzt) else { return .terminateNow }
        Logger(subsystem: Bundle.main.bundleIdentifier ?? Kennung.kern, category: "beenden")
            .notice("Bitte von linkd abgelehnt, die App ist seit dem Start benutzt")
        return .terminateCancel
    }

    static func bleibt(absender: String, benutzt: Bool) -> Bool {
        benutzt && absender == Kennung.aktionenDienst
    }

    /// Programm, das das AppleEvent geschickt hat; leer ohne Ereignis, etwa beim Beenden über das
    /// Menü
    static func absender(_ ereignis: NSAppleEventDescriptor?) -> String {
        programm(ereignis?.attributeDescriptor(forKeyword: AEKeyword(keySenderPIDAttr))?
            .int32Value ?? 0)
    }

    /// Pfad des Programms zu einer PID; leer, wenn es sie nicht gibt
    static func programm(_ pid: pid_t) -> String {
        var puffer = [CChar](repeating: 0, count: Int(MAXPATHLEN) * 4)
        guard pid > 0, proc_pidpath(pid, &puffer, UInt32(puffer.count)) > 0 else { return "" }
        return String(cString: puffer)
    }
}
