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
    /// wie eine Antwort. probeTempo gilt für die Probe der Einrichtung, für die Probe im Menü,
    /// solange kein gültiges Tempo gelesen ist, und markiert im Menü Tempo den Standard
    static let standardStimme = "kollege"
    static let probeTempo = "1.0"
    static let probeLauter = "8"

    /// Auswahl im Menü Tempo; der Kern nimmt 0.5 bis 2.0 (TEMPO_BEREICH). Geschrieben, wie
    /// einstellen sie in die Einstellungsdatei schreibt
    static let tempoWerte = ["0.85", "0.9", "0.95", "1.0", "1.05", "1.1", "1.15", "1.2", "1.25"]
    /// Bereich der Zeile, mit der pruefen --json ein ungültiges Tempo meldet
    static let tempoBereich = "Tempo"
    /// Einträge im Menü Verlauf; ältere listet verlauf im Terminal
    static let verlaufImMenue = 25
    /// Auswahl im Menü „Stumm für“, in Minuten; an taste-stumm geht die Zahl mit stummEinheit
    /// („30m“), wie /sprechen stumm 30m sie versteht (STUMM_MINUTEN, STUMM_DAUER_GRENZEN)
    static let stummMinuten = [5, 15, 30, 60, 120, 360]
    static let stummEinheit = "m"
    /// Kürzeste und längste Dauer für taste-stumm in Minuten (STUMM_DAUER_GRENZEN im Hook-Skript,
    /// dort in Sekunden); die Aktion „Stimmwerk stumm schalten“ nennt sie in ihrer Meldung
    static let stummMinutenGrenzen = 1...1440
    /// Aktionen für die Kurzbefehle-App: Anfang der Quelle eines Auftrags, an der ein Abbruch
    /// genau ihn stoppt, und so viele Sekunden wartet das Sprechen beim Kaltstart auf das Menü
    /// (pruefen fragt schlafende Geräte nacheinander ab, je bis 6 s)
    static let aktionQuelle = "kurzbefehl-"
    static let aktionKernFrist: TimeInterval = 60
    /// Markierter Text (Vorlesen.swift): Option von sprechen.sh, Anfang der Quelle und Kennung der
    /// Mitteilung, wenn nichts klingt; eine neue ersetzt die alte
    static let markiertOption = "--markiert"
    static let markiertQuelle = "markiert-"
    /// Zusatz in der Ausgabe von sprechen.sh --markiert, wenn der erste Ton noch dauert, und der
    /// Ton, der dann den Klick bestätigt: von den Systemtönen der mit dem langsamsten Anstieg
    /// (143 ms) und der tiefsten Lage (236 Hz), 0,3 s kurz (gemessen am 31.12.2026), dazu leise
    static let markiertLaedt = "Modell lädt"
    static let markiertTon = "Bottle"
    static let markiertTonLautstaerke: Float = 0.4
    static let vorlesenMitteilung = "vorlesen"
    /// Feld grund aus sprechen.sh --pause --json, wenn nichts klingt oder wartet
    static let pauseLeer = "leer"
    /// Vermerk im Verlauf, wenn eine Antwort still blieb, weil ihr Projekt stumm ist
    /// (STILL_PROJEKT im Hook-Skript)
    static let stillProjekt = "projekt"
    /// Vermerk im Verlauf und Feld still in projekte --json, wenn ein Projekt wegen Solo
    /// schweigt (STILL_SOLO im Hook-Skript)
    static let stillSolo = "solo"

    /// SF Symbols der Menüeinträge, alle ab macOS 13 vorhanden (Mindest-macOS ist 15)
    static let symbolStatus = "waveform"
    /// Links und rechts vom Regler der Lautstärke, wie im Menü Ton von macOS
    static let symbolLeise = "speaker.fill"
    static let symbolLaut = "speaker.wave.3.fill"
    static let symbolStumm = "speaker.slash"
    static let symbolStummFuer = "timer"
    static let symbolProjekte = "folder.badge.minus"
    static let symbolAusreden = "ellipsis.bubble"
    static let symbolMikrofon = "mic.slash"
    static let symbolKopfhoerer = "headphones"
    static let symbolMarke = "quote.bubble"
    static let symbolDaempfen = "music.note"
    static let symbolVorrat = "tray.full"
    static let symbolVorratLetzte = "arrow.uturn.backward"
    static let symbolVorratAlle = "arrow.triangle.2.circlepath"
    static let symbolPause = "pause"
    static let symbolWeiter = "playpause"
    static let symbolStopp = "stop"
    static let symbolNochmal = "arrow.counterclockwise"
    static let symbolNachhoeren = "text.badge.checkmark"
    static let symbolVerlauf = "clock.arrow.circlepath"
    static let symbolStimme = "person.wave.2"
    static let symbolTempo = "metronome"
    static let symbolProbe = "play"
    static let symbolGespraechsmodus = "bubble.left.and.bubble.right"
    static let symbolEinrichten = "gearshape"
    static let symbolPruefen = "checkmark.circle"
    static let symbolEntfernen = "trash"
    static let symbolDienstBeenden = "power"
    static let symbolCoreAudio = "arrow.clockwise"
    static let symbolCoreAudioMelden = "bell"
    static let symbolTastenkuerzel = "keyboard"
    static let symbolAnmeldung = "person.crop.circle.badge.checkmark"
    static let symbolProtokoll = "doc.text"
    static let symbolUeber = "info.circle"
    static let symbolUpdates = "arrow.down.circle"
    static let symbolBeenden = "xmark.circle"

    private static let home = FileManager.default.homeDirectoryForCurrentUser
    /// Ordner von Socket und Zustandsdatei (DEFAULT_SOCKET in sprechdienst.py)
    static let dienstOrdner = home.appendingPathComponent("Library/Caches/stimmwerk")
    static let socketDatei = "sprechdienst.sock"
    static let zustandDatei = "sprechdienst.zustand"
    /// Ordner des Stummschalters (player_sperre in claude_sprechen.py)
    static let stummOrdner = home.appendingPathComponent(".cache/stimmwerk")
    static let stummDatei = "stumm"
    /// Solo-Liste im selben Ordner (SOLO_PROJEKTE in claude_sprechen.py)
    static let soloDatei = "solo-projekte"
    /// Lautstärke dieses Geräts in Prozent, im selben Ordner (LAUTSTAERKE in claude_sprechen.py)
    static let lautstaerkeDatei = "lautstaerke"
    /// Schalter „Antworten ausreden lassen“, im selben Ordner; liegt die Datei, ist er aus
    /// (AUSREDEN_AUS in claude_sprechen.py und sprechdienst.py)
    static let ausredenAusDatei = "ausreden-aus"
    /// Schalter der Pause bei belegtem Mikrofon, im selben Ordner (MIKROFON in
    /// claude_sprechen.py und sprechdienst.py)
    static let mikrofonDatei = "mikrofon"
    /// Schalter „Nur mit Kopfhörer sprechen“, im selben Ordner (NUR_KOPFHOERER in
    /// claude_sprechen.py und sprechdienst.py)
    static let nurKopfhoererDatei = "nur-kopfhoerer"
    /// Schalter „Sprechmarke in Apps zeigen“, im selben Ordner (MARKE_ZEIGEN in
    /// claude_sprechen.py)
    static let markeDatei = "marke"
    /// Schalter und Stärke des Dämpfens anderer Töne, im selben Ordner (DAEMPFEN, DAEMPFUNG und
    /// DAEMPFUNG_VORGABE in claude_sprechen.py, SCHALTER und DAEMPFUNG in werkzeuge/daempfen.py)
    static let daempfenDatei = "daempfen"
    /// Schalter des Vorrats fester Ansagen, im selben Ordner; liegt die Datei, ist er aus
    /// (VORRAT_AUS in claude_sprechen.py und werkzeuge/vorrat.py)
    static let vorratAusDatei = "vorrat-aus"
    static let daempfungDatei = "daempfung"
    static let daempfungVorgabe = 50
    /// Protokoll der Wache (stderr) und des Dämpfers, neben dem des Dienstes
    static let daempfenProtokoll = home.appendingPathComponent("Library/Logs/stimmwerk/daempfen.log")
    /// Ohne Lebenszeichen der Wache so lange löst der Dämpfer den Tap auf (LEBT in daempfen.py
    /// ist 1 s); neu gestartet wird nach daempfenNeustart, höchstens daempfenVersuche Mal
    /// hintereinander, wobei ein Lauf ab daempfenStabil die alten Abstürze vergisst;
    /// RC_LAEUFT_SCHON in daempfen.py heißt: eine andere Wache läuft
    static let daempfenStill: TimeInterval = 3
    static let daempfenNeustart: TimeInterval = 5
    static let daempfenVersuche = 3
    static let daempfenStabil: TimeInterval = 60
    static let daempfenLaeuftSchon: Int32 = 3
    /// Läuft eine Arbeit an Core Audio länger, gilt das Dämpfen als gestört. Nicht früher, weil der
    /// erste Aufruf auf den Dialog der Berechtigung wartet (am 05.12.2026 einmal 13 s, einmal über
    /// eine Minute, bis der Nutzer klickte)
    static let daempfenHaengt: TimeInterval = 60
    /// So oft schaut der Dämpfer nach dem Schalter, der auch im Terminal wechseln kann
    static let daempfenSchalterRunde: TimeInterval = 2
    /// Rampe des Pegels hinunter und hinauf, in Sekunden
    static let daempfenAbwaerts: Float = 0.3
    static let daempfenAufwaerts: Float = 0.6
    static let protokoll = home.appendingPathComponent("Library/Logs/stimmwerk/sprechdienst.log")
    static let claudeOrdner = home.appendingPathComponent(".claude")
    /// Wo der Befehl claude üblicherweise liegt
    static let claudeOrte = [home.appendingPathComponent(".local/bin/claude").path,
                             "/opt/homebrew/bin/claude", "/usr/local/bin/claude"]

    /// Bittet die App 30 s nach der letzten Aktion aus der Kurzbefehle-App, sich zu beenden, wenn
    /// eine Aktion sie gestartet hat (Beenden.swift)
    static let aktionenDienst = "/usr/libexec/linkd"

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
    /// UserDefaults: Dauer in Minuten, für die ein Klick im Menü „Projekte“ stumm schaltet; ohne
    /// Wahl projektDauerStandard (wie PROJEKT_STUMM_STANDARD im Hook-Skript)
    static let projektDauer = "projektDauer"
    static let projektDauerStandard = 60
    /// UserDefaults: Mitteilung bei hängendem Core Audio an, und ob dieser Hänger gemeldet ist
    static let coreAudioMelden = "coreAudioMelden"
    static let coreAudioGemeldet = "coreAudioGemeldet"
    /// UserDefaults: Schalter der Tastenkürzel (ab Werk aus) und ihre Belegung je Befehl; ohne
    /// Belegung gelten die Vorschläge (KuerzelBefehl.vorschlag)
    static let tastenkuerzelAn = "tastenkuerzelAn"
    static let tastenkuerzelBelegung = "tastenkuerzelBelegung"
    /// Vier Zeichen, an denen die App ihre Kürzel bei macOS erkennt („STWK“)
    static let tastenkuerzelZeichen: UInt32 = 0x5354_574B
    /// Kennung der Mitteilung; eine neue ersetzt die alte
    static let coreAudioMitteilung = "core-audio"
    /// Rechter Rand der Spalte im Menü „Projekte“ (bis wann stumm, wann zuletzt gesprochen)
    static let projektSpalte: CGFloat = 230
}
