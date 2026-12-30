// tastenkuerzel_pruefung.swift - Prüfungen zu app/Quellen/Stimmwerk/Tastenkuerzel.swift
//
// Übersetzt und gestartet von tests/test_tastenkuerzel_app.py, zusammen mit Tastenkuerzel.swift,
// Kennung.swift und Texte.swift. Die Seite von macOS ist eine Attrappe: Kein Lauf meldet ein
// echtes Kürzel an. Was sie ersetzt (RegisterEventHotKey, Liste der Kürzel von macOS), zeigt nur
// die laufende App. Exit 0, wenn alles stimmt; je Abweichung eine Zeile, am Ende die Anzahl.
import Carbon.HIToolbox
import Foundation

final class Attrappe: KuerzelAnmeldung {
    var gedrueckt: ((KuerzelBefehl) -> Void)?
    var angemeldet: [KuerzelBefehl: Kuerzel] = [:]
    var fremd: [Kuerzel] = []
    var system: [Kuerzel] = []

    func anmelden(_ kuerzel: Kuerzel, fuer befehl: KuerzelBefehl) -> OSStatus {
        if fremd.contains(kuerzel) { return -9878 }
        angemeldet[befehl] = kuerzel
        return 0
    }
    func abmelden(_ befehl: KuerzelBefehl) { angemeldet[befehl] = nil }
    func vonMacOS() -> [Kuerzel] { system }
}

@main
enum Pruefung {
    static var geprueft = 0, falsch = 0

    static func gleich<W: Equatable>(_ ist: W, _ soll: W, _ was: String) {
        geprueft += 1
        if ist != soll {
            falsch += 1
            print("FALSCH: \(was): \(ist), erwartet \(soll)")
        }
    }

    // Zahlen statt der Namen aus Carbon, damit ein vertauschter Name auffällt
    static let cmd: UInt32 = 256, shift: UInt32 = 512, option: UInt32 = 2048, ctrl: UInt32 = 4096
    static func k(_ taste: UInt32, _ zusatz: UInt32) -> Kuerzel {
        Kuerzel(taste: taste, zusatz: zusatz)
    }
    static let s: UInt32 = 1, c: UInt32 = 8, t: UInt32 = 17, p: UInt32 = 35, l: UInt32 = 37
    static let f5: UInt32 = 96, esc: UInt32 = 53, rueck: UInt32 = 51
    static let drei = cmd | option | ctrl
    static let vorschlaege: [KuerzelBefehl: Kuerzel] = [
        .stopp: k(1, 6400), .pause: k(35, 6400), .nochmal: k(45, 6400), .stumm: k(46, 6400),
    ]

    static func main() {
        let name = CommandLine.arguments[1]  // Pfad: So bleibt die Datei im Ordner des Tests
        func frisch() -> UserDefaults {
            UserDefaults.standard.removePersistentDomain(forName: name)
            return UserDefaults(suiteName: name)!
        }
        func modell(_ d: UserDefaults, _ a: Attrappe) -> Tastenkuerzel {
            let m = Tastenkuerzel(speicher: d, anmeldung: a)
            m.starten { _ in }
            return m
        }
        schalter(frisch(), modell)
        aufnahme(frisch(), modell)
        belegt(frisch(), modell)
        gespeichertes(frisch(), modell)
        anzeige()
        UserDefaults.standard.removePersistentDomain(forName: name)
        print("\(geprueft) geprüft, \(falsch) falsch")
        exit(falsch == 0 && geprueft > 0 ? 0 : 1)
    }

    typealias Bau = (UserDefaults, Attrappe) -> Tastenkuerzel

    static func schalter(_ d: UserDefaults, _ modell: Bau) {
        let a = Attrappe()
        let m = Tastenkuerzel(speicher: d, anmeldung: a)
        var kam: [KuerzelBefehl] = []
        m.starten { kam.append($0) }
        gleich(m.an, false, "ab Werk aus")
        gleich(m.belegung, vorschlaege, "Vorschläge")
        gleich(a.angemeldet, [:], "ausgeschaltet meldet nichts an")
        m.schalten(true)
        gleich(a.angemeldet, vorschlaege, "eingeschaltet meldet alle an")
        a.gedrueckt?(.stumm)
        gleich(kam, [.stumm], "Druck kommt an")
        gleich(modell(d, Attrappe()).an, true, "Schalter übersteht den Neustart")
        m.schalten(false)
        gleich(a.angemeldet, [:], "ausschalten meldet alle ab")
    }

    static func aufnahme(_ d: UserDefaults, _ modell: Bau) {
        let a = Attrappe()
        let m = modell(d, a)
        m.taste(k(t, drei))
        gleich(m.belegung, vorschlaege, "ohne Aufnahme ändert eine Taste nichts")
        m.schalten(true)
        m.aufnehmen(.stopp)
        gleich(a.angemeldet, [:], "während der Aufnahme gilt kein Kürzel")
        for (kuerzel, was) in [(k(c, cmd), "⌘C"), (k(l, option), "⌥L"), (k(s, 0), "S"),
                               (k(s, shift), "⇧S"), (k(s, shift | cmd), "⇧⌘S")] {
            m.taste(kuerzel)
            gleich(m.abgewiesen, .zuWenigZusatztasten, "\(was) abgewiesen")
        }
        m.taste(k(p, drei))
        gleich(m.abgewiesen, .doppelt(.pause), "doppelt")
        a.system = [k(t, drei)]
        m.taste(k(t, drei))
        gleich(m.abgewiesen, .vonMacOS, "Kürzel von macOS")
        a.system = []
        a.fremd = [k(t, drei)]
        m.taste(k(t, drei))
        gleich(m.abgewiesen, .belegt, "fremd belegt")
        gleich(m.aufnahme, .stopp, "nach einer Ablehnung läuft die Aufnahme weiter")
        gleich(m.belegung, vorschlaege, "Abgewiesenes ändert nichts")
        a.fremd = []
        m.taste(k(t, drei))
        var soll = vorschlaege
        soll[.stopp] = k(t, drei)
        gleich(m.aufnahme, nil, "Aufnahme zu Ende")
        gleich(a.angemeldet, soll, "neues Kürzel gilt sofort")
        gleich(modell(d, Attrappe()).belegung, soll, "neues Kürzel übersteht den Neustart")

        m.aufnehmen(.pause)
        m.taste(k(esc, 0))
        gleich(m.aufnahme, nil, "⎋ beendet")
        gleich(a.angemeldet, soll, "⎋ ändert nichts")
        m.aufnehmen(.pause)
        m.taste(k(s, ctrl | option))
        soll[.pause] = k(s, ctrl | option)
        gleich(a.angemeldet, soll, "zwei Zusatztasten genügen")
        m.aufnehmen(.pause)
        m.taste(k(f5, 0))
        soll[.pause] = k(f5, 0)
        gleich(a.angemeldet, soll, "Funktionstaste allein")
        m.aufnehmen(.pause)
        m.taste(k(rueck, 0))
        soll[.pause] = nil
        gleich(a.angemeldet, soll, "⌫ entfernt")
        gleich(modell(d, Attrappe()).belegung, soll, "entfernt bleibt entfernt")

        m.schalten(false)
        m.aufnehmen(.nochmal)
        m.taste(k(f5, 0))
        gleich(m.belegung[.nochmal], k(f5, 0), "ausgeschaltet lässt sich wählen")
        gleich(a.angemeldet, [:], "die Probe bleibt nicht angemeldet")
        m.vorschlaegeWiederherstellen()
        gleich(m.belegung, vorschlaege, "Vorschläge wieder da")
        gleich(modell(d, Attrappe()).belegung, vorschlaege, "auch nach dem Neustart")
    }

    static func belegt(_ d: UserDefaults, _ modell: Bau) {
        let a = Attrappe()
        a.fremd = [k(s, drei)]
        a.system = [k(p, drei)]
        let m = modell(d, a)
        m.schalten(true)
        gleich(m.fehler, [.stopp: .belegt, .pause: .vonMacOS], "Belegtes steht als Fehler da")
        gleich(Set(a.angemeldet.keys), [.nochmal, .stumm], "die übrigen gelten")
        a.fremd = []
        a.system = []
        m.abgleichen()
        gleich(m.fehler, [:], "wieder frei")
        gleich(a.angemeldet, vorschlaege, "danach gelten alle")
    }

    static func gespeichertes(_ d: UserDefaults, _ modell: Bau) {
        d.set(true, forKey: "tastenkuerzelAn")
        d.set(["stopp": "kaputt", "pause": [-1, 6400], "nochmal": [8, 256], "stumm": [46, 6400]],
              forKey: "tastenkuerzelBelegung")
        let a = Attrappe()
        let m = modell(d, a)
        gleich(m.belegung, [.nochmal: k(c, cmd), .stumm: k(46, drei)], "Unlesbares gilt nicht")
        gleich(m.fehler, [.nochmal: .zuWenigZusatztasten], "⌘C auch von Hand nicht")
        gleich(a.angemeldet, [.stumm: k(46, drei)], "nur das Gültige gilt")
    }

    static func anzeige() {
        gleich(k(s, drei).anzeige, "⌃⌥⌘S", "Buchstabe")
        gleich(k(f5, shift | ctrl).anzeige, "⌃⇧F5", "Reihenfolge und Funktionstaste")
        gleich(k(49, drei).anzeige, "⌃⌥⌘Leertaste", "Leertaste")
        gleich(k(87, drei).anzeige, "⌃⌥⌘5 (Ziffernblock)", "Ziffernblock")
        gleich(Kuerzel.gross("ß"), "ß", "ß wird nicht zu SS")
        gleich(Kuerzel.gross("ü"), "Ü", "Umlaut groß")
    }
}
