// Vorlesen.swift - Markierten Text aus einem anderen Programm vorlesen, über die Dienste von macOS
//
// Den Eintrag „Mit Stimmwerk vorlesen“ meldet NSServices in app/Info.plist an; macOS ruft dann
// vorlesen(_:userData:error:) auf und startet die App dafür, wenn sie nicht läuft. Was mit dem Text
// geschieht, entscheidet der Kern (sprechen.sh --markiert). Bei offenem Menü oder Dialog der App
// kommt der Aufruf erst nach dem Schließen an, das andere Programm wartet darauf nicht (gemessen am
// 31.12.2026 unter macOS 27.3).
import AppKit
import UserNotifications

/// Nimmt den Dienst entgegen (NSApp.servicesProvider)
final class Vorleser: NSObject {
    private let hinweis: (String) -> Void
    private let einrichten: () -> Void
    private let fokus: FokusRueckgabe
    private let bestaetigen: () -> Void
    /// Der letzte Aufruf. Es läuft immer nur einer, damit der Dienst die Klicks in ihrer
    /// Reihenfolge sieht; ein neuer bricht einen ab, der noch wartet
    private(set) var aufruf: Task<Void, Never>?
    /// Der Text, den der Dienst noch nicht angenommen hat; nur auf dem Hauptthread
    private var unterwegs: String?

    /// hinweis bekommt den Grund, wenn nichts klingt; einrichten kommt, wenn die Modelle fehlen;
    /// bestaetigen, wenn erst das Modell lädt: Ohne Zeichen klickte man noch einmal, und das
    /// beendet das Vorlesen. Alle drei auf dem Hauptthread
    init(hinweis: @escaping (String) -> Void, einrichten: @escaping () -> Void,
         fokus: FokusRueckgabe = FokusRueckgabe(),
         bestaetigen: @escaping () -> Void = Vorleser.ton) {
        self.hinweis = hinweis
        self.einrichten = einrichten
        self.fokus = fokus
        self.bestaetigen = bestaetigen
    }

    /// Der Name steht als NSMessage in Info.plist. Kehrt gleich zurück: So lange wartete sonst das
    /// andere Programm. Das Pasteboard gilt nur während des Aufrufs
    @objc func vorlesen(_ brett: NSPasteboard, userData: String?,
                        error: AutoreleasingUnsafeMutablePointer<NSString>) {
        fokus.vormerken()
        Beenden.benutzt = true
        AuswahlStand.geteilt.aktionBeginnt()
        let text = brett.string(forType: .string) ?? ""
        guard !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
            return hinweis(Texte.vorlesenOhneText)
        }
        let davor = aufruf
        davor?.cancel()
        // Derselbe Text noch einmal beendet ihn. Ist er noch unterwegs, kann der Dienst das nicht
        // erkennen: Der Abbruch nimmt ihn zurück, und der zweite Klick sendet nichts
        guard text != unterwegs else {
            unterwegs = nil
            return
        }
        unterwegs = text
        aufruf = Task.detached { [weak self, hinweis, einrichten, fokus, bestaetigen] in
            await davor?.value
            do {
                if try await AktionenAblauf.sprechen(text, warten: false, markiert: true) {
                    await MainActor.run { bestaetigen() }
                }
            } catch let fehler as AktionFehler {
                await MainActor.run {
                    guard fehler.satz == Texte.aktionModelleFehlen else { return hinweis(fehler.satz) }
                    // Das Fenster der Einrichtung soll vorne bleiben
                    fokus.verwerfen()
                    einrichten()
                }
            } catch {
                // CancellationError: Der nächste Klick hat ihn abgelöst
            }
            await MainActor.run { [weak self] in self?.angekommen(text) }
        }
    }

    private static func ton() {
        let ton = NSSound(named: Kennung.markiertTon)
        ton?.volume = Kennung.markiertTonLautstaerke
        ton?.play()
    }

    private func angekommen(_ text: String) {
        if unterwegs == text { unterwegs = nil }
    }
}

/// Gibt den Fokus an das Programm zurück, in dem der Text markiert ist. macOS holt für den Dienst
/// diese App nach vorne und lässt sie dort: Tasten und Bildlauf gingen danach ins Leere (gemessen
/// am 31.12.2026 unter macOS 27.3, die App ist 1 bis 3 ms nach dem Aufruf aktiv)
final class FokusRueckgabe {
    /// Danach gilt eine Vormerkung nicht mehr. Sonst nähme sie dem nächsten Fenster dieser App den
    /// Fokus, wenn macOS sie für den Dienst einmal nicht nach vorne holt
    static let frist: TimeInterval = 1

    private let mitte: NotificationCenter
    private let aktiv: () -> Bool
    private let ziel: () -> (() -> Void)?
    private var beobachter: NSObjectProtocol?

    init(mitte: NotificationCenter = .default,
         aktiv: @escaping () -> Bool = { NSApp?.isActive ?? false },
         ziel: @escaping () -> (() -> Void)? = FokusRueckgabe.programmDavor) {
        self.mitte = mitte
        self.aktiv = aktiv
        self.ziel = ziel
    }

    /// Beim Aufruf des Dienstes, auf dem Hauptthread
    func vormerken() {
        verwerfen()
        guard let zurueck = ziel() else { return }
        if aktiv() { return zurueck() }
        let bis = Date() + Self.frist
        beobachter = mitte.addObserver(forName: NSApplication.didBecomeActiveNotification,
                                       object: nil, queue: nil) { [weak self] _ in
            self?.verwerfen()
            if Date() < bis { zurueck() }
        }
    }

    func verwerfen() {
        if let beobachter { mitte.removeObserver(beobachter) }
        beobachter = nil
    }

    /// Die Menüleiste gehört noch dem Programm davor, denn diese App hat keine eigene (.accessory)
    static func programmDavor() -> (() -> Void)? {
        guard let davor = NSWorkspace.shared.menuBarOwningApplication, davor != .current else {
            return nil
        }
        return {
            NSApp.yieldActivation(to: davor)
            davor.activate(from: .current, options: [])
        }
    }
}

/// Zeigt einen Hinweis als Mitteilung. Ein Dialog nähme dem Programm, in dem der Nutzer gerade
/// liest, den Fokus
final class VorlesenHinweis {
    private var offen: String?

    func zeigen(_ satz: String) {
        let zentrale = UNUserNotificationCenter.current()
        // Fragt macOS nur beim ersten Mal, danach kommt die Antwort sofort
        zentrale.requestAuthorization(options: [.alert]) { erlaubt, _ in
            guard erlaubt else { return self.ohneMitteilung(satz) }
            let inhalt = UNMutableNotificationContent()
            inhalt.title = Texte.vorlesenNicht
            inhalt.body = satz
            zentrale.add(UNNotificationRequest(identifier: Kennung.vorlesenMitteilung,
                                               content: inhalt, trigger: nil)) { fehler in
                if fehler != nil { self.ohneMitteilung(satz) }
            }
        }
    }

    /// Den Grund nennt dann die Statuszeile, wenn das Menü das nächste Mal aufgeht
    private func ohneMitteilung(_ satz: String) {
        DispatchQueue.main.async {
            NSSound.beep()
            self.offen = satz
        }
    }

    /// Der Hinweis, den keine Mitteilung zeigte, einmal
    func abholen() -> String? {
        defer { offen = nil }
        return offen
    }
}
