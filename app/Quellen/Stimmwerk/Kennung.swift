// Kennung.swift - Namen und Werte der App an einer Stelle
//
// Für den Port nach voicemill ist das, neben Texte.swift und app/kennung.sh, die Stelle, an der
// Namen wechseln. Die Werte für die Probe sind dieselben wie die Vorgaben des Stop-Hooks
// (SPRECHEN_STIMME, SPRECHEN_TEMPO, SPRECHEN_LAUTER in integrationen/claude-code).
import Foundation

enum Kennung {
    /// Unterordner des Kerns in Contents/Resources, wie KERN in app/kennung.sh
    static let kern = "stimmwerk"
    /// Skript des Kerns, das den Sprechdienst startet und anspricht
    static let sprechenSkript = "sprechen.sh"
    static let probeStimme = "marketing"
    static let probeTempo = "1.1"
    static let probeLauter = "8"
}
