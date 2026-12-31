// Dialog.swift - Modale Fenster öffnen, ohne die Hauptwarteschlange anzuhalten
import Foundation

enum Dialog {
    /// Ein runModal im Block der Hauptwarteschlange hielte alle weiteren Blöcke zurück, bis der
    /// Nutzer es schließt: Ergebnisse des Kerns, Status und Dienst kämen so lange nicht an. Über den
    /// RunLoop laufen sie weiter
    static func oeffnen(_ block: @escaping () -> Void) {
        RunLoop.main.perform(inModes: [.default], block: block)
    }
}
