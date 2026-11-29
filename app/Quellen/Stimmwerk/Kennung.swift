// Kennung.swift - Namen, Pfade und Werte der App an einer Stelle
//
// Für den Port nach voicemill ist das, neben Texte.swift und app/kennung.sh, die Stelle, an der
// Namen wechseln. Pfade wie im Kern: Socket und Zustandsdatei wie in werkzeuge/sprechdienst.py,
// Stummschalter und Stimme wie in integrationen/claude-code/claude_sprechen.py.
import Foundation

enum Kennung {
    /// Unterordner des Kerns in Contents/Resources, wie KERN in app/kennung.sh
    static let kern = "stimmwerk"
    /// Python im Bundle, neben dem Kern (Contents/Resources/python)
    static let pythonImBundle = "python/bin/python3"
    /// Python eines Klons
    static let pythonImKlon = ".venv/bin/python"
    static let sprechenSkript = "sprechen.sh"
    static let hookSkript = "integrationen/claude-code/claude_sprechen.py"
    static let modelleSkript = "werkzeuge/modelle.py"
    static let stimmenOrdner = "stimmen"

    /// Vorgaben des Stop-Hooks (STIMME, TEMPO, LAUTER in claude_sprechen.py); die Probe klingt
    /// wie eine Antwort
    static let standardStimme = "marketing"
    static let probeTempo = "1.1"
    static let probeLauter = "8"

    private static let home = FileManager.default.homeDirectoryForCurrentUser
    /// Ordner von Socket und Zustandsdatei (DEFAULT_SOCKET in sprechdienst.py)
    static let dienstOrdner = home.appendingPathComponent("Library/Caches/stimmwerk")
    static let socketDatei = "sprechdienst.sock"
    static let zustandDatei = "sprechdienst.zustand"
    /// Ordner des Stummschalters (player_sperre in claude_sprechen.py)
    static let stummOrdner = home.appendingPathComponent(".cache/stimmwerk")
    static let stummDatei = "stumm"
    static let protokoll = home.appendingPathComponent("Library/Logs/stimmwerk/sprechdienst.log")
    static let claudeOrdner = home.appendingPathComponent(".claude")
    /// Wo der Befehl claude üblicherweise liegt
    static let claudeOrte = [home.appendingPathComponent(".local/bin/claude").path,
                             "/opt/homebrew/bin/claude", "/usr/local/bin/claude"]

    /// PATH für den Kern: ohne Homebrew, was der Kern braucht, hat er im Bundle. /usr/sbin für
    /// ioreg (Leerlaufzeit); sprechen.sh hängt /opt/homebrew/bin selbst an, für das Tempo
    static let pfad = "/usr/bin:/bin:/usr/sbin:/sbin"

    /// Platz für Modelle samt Spielraum (Modelle rund 3 GB, laden lässt 500 MB frei)
    static let platzNoetig: Int64 = 4_000_000_000

    static let repo = "https://github.com/fidpa/stimmwerk"
    static let neuesteRelease = "https://api.github.com/repos/fidpa/stimmwerk/releases/latest"
    static let claudeCodeAnleitung = "https://code.claude.com/docs/en/overview"
    static let brewUpgrade = "brew upgrade --cask stimmwerk"
    static let caskOrdner = "/opt/homebrew/Caskroom/stimmwerk"

    /// UserDefaults: Einrichtung einmal angeboten
    static let einrichtungGezeigt = "einrichtungGezeigt"
}
