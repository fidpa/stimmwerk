// CoreAudio.swift - Hängender coreaudiod: Neustart auf Klick und eine Mitteilung
//
// Ob coreaudiod hängt, stellt der Dienst fest (stillstand.CoreAudio in werkzeuge/stillstand.py)
// und schreibt es als core_audio in die Zustandsdatei. Die App startet coreaudiod nie von selbst
// neu: Ob gerade jemand telefoniert oder aufnimmt, weiß nur coreaudiod. Das Passwort fragt macOS
// ab, die App sieht und speichert es nicht.
import AppKit
import UserNotifications

enum CoreAudioNeustart {
    /// Exit-Codes von befehl
    static let nichtGefunden: Int32 = 3

    /// Fester Text ohne eingesetzte Werte, denn er läuft als root. SIGTERM zuerst: Das genügte am
    /// 24.12.2026. Endet derselbe Prozess binnen 5 s nicht, folgt SIGKILL (nötig am 09.10.2026).
    /// Eine leere Ausgabe von pgrep oder mehrere PIDs enden vor dem ersten Signal
    static let befehl = "alt=$(/usr/bin/pgrep -x coreaudiod); "
        + "case $alt in ''|*[!0-9]*) exit 3;; esac; "
        + "/bin/kill -TERM $alt || exit 4; "
        + "i=0; while [ $i -lt 10 ]; do /bin/sleep 0.5; "
        + "[ x$(/usr/bin/pgrep -x coreaudiod) = x$alt ] || exit 0; i=$((i+1)); done; "
        + "/bin/kill -KILL $alt || exit 4"

    /// befehl enthält weder Anführungszeichen noch Backslash und passt so in den AppleScript-Text
    static func prozess() -> Process {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/usr/bin/osascript")
        p.arguments = ["-e", "do shell script \"\(befehl)\" with prompt "
            + "\"\(Texte.coreAudioPasswort)\" with administrator privileges"]
        p.environment = Kern.umgebung
        return p
    }

    /// osascript nennt den Abbruch im Passwortdialog mit der Nummer -128
    static func abgebrochen(_ lauf: Lauf) -> Bool { lauf.fehler.contains("(-128)") }
}

/// Eine Mitteilung je Hänger. Ab Werk aus; macOS fragt beim Einschalten nach der Erlaubnis
final class CoreAudioMitteilung: NSObject, UNUserNotificationCenterDelegate {
    private let zentrale = UNUserNotificationCenter.current()
    /// macOS lässt keine Mitteilungen von Stimmwerk zu
    private(set) var verweigert = false
    var geaendert: (() -> Void)?

    var an: Bool { UserDefaults.standard.bool(forKey: Kennung.coreAudioMelden) }

    override init() {
        super.init()
        zentrale.delegate = self
    }

    /// Erlaubnis neu lesen, sie kann sich in den Systemeinstellungen geändert haben
    func erlaubnisLesen() {
        zentrale.getNotificationSettings { stand in
            let verweigert = stand.authorizationStatus == .denied
            DispatchQueue.main.async {
                guard verweigert != self.verweigert else { return }
                self.verweigert = verweigert
                self.geaendert?()
            }
        }
    }

    /// fertig bekommt den Grund, wenn macOS die Erlaubnis nicht gibt, sonst nil. Der Schalter
    /// geht erst mit der Erlaubnis an
    func schalten(fertig: @escaping (String?) -> Void) {
        guard !an else {
            UserDefaults.standard.set(false, forKey: Kennung.coreAudioMelden)
            return fertig(nil)
        }
        zentrale.requestAuthorization(options: [.alert]) { erlaubt, fehler in
            DispatchQueue.main.async {
                UserDefaults.standard.set(erlaubt, forKey: Kennung.coreAudioMelden)
                self.verweigert = !erlaubt
                fertig(erlaubt ? nil : [Texte.coreAudioMeldenVerweigert,
                                        fehler?.localizedDescription]
                    .compactMap { $0 }.joined(separator: "\n\n"))
            }
        }
    }

    /// haengt aus der Zustandsdatei: nil heißt unbekannt und ändert nichts. Erst false hebt das
    /// Gemeldet auf, sonst käme nach jedem Neustart des Dienstes im selben Hänger eine neue
    func abgleichen(_ haengt: Bool?) {
        let speicher = UserDefaults.standard
        if haengt == false, speicher.bool(forKey: Kennung.coreAudioGemeldet) {
            speicher.set(false, forKey: Kennung.coreAudioGemeldet)
            zentrale.removeDeliveredNotifications(withIdentifiers: [Kennung.coreAudioMitteilung])
        }
        guard haengt == true, an, !speicher.bool(forKey: Kennung.coreAudioGemeldet) else { return }
        speicher.set(true, forKey: Kennung.coreAudioGemeldet)
        let inhalt = UNMutableNotificationContent()
        inhalt.title = Texte.coreAudioHaengt
        inhalt.body = Texte.coreAudioMitteilung
        zentrale.add(UNNotificationRequest(identifier: Kennung.coreAudioMitteilung,
                                           content: inhalt, trigger: nil)) { fehler in
            guard fehler != nil else { return }
            // Nicht zugestellt gilt nicht als gemeldet
            DispatchQueue.main.async { speicher.set(false, forKey: Kennung.coreAudioGemeldet) }
        }
    }

    /// Auch zeigen, wenn die App gerade vorn ist, etwa bei offenem Menü
    func userNotificationCenter(_ center: UNUserNotificationCenter,
                                willPresent notification: UNNotification,
                                withCompletionHandler fertig:
                                    @escaping (UNNotificationPresentationOptions) -> Void) {
        fertig([.banner, .list])
    }
}
