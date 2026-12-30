// TastenkuerzelFenster.swift - Fenster „Tastenkürzel“: Schalter und Aufnahme der vier Kürzel
//
// Zeigt nur an und reicht Tasten weiter; was geht und was gilt, entscheidet Tastenkuerzel.swift.
import AppKit
import Carbon.HIToolbox
import SwiftUI

struct TastenkuerzelAnsicht: View {
    @ObservedObject var modell: Tastenkuerzel

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Toggle(Texte.kuerzelEinschalten,
                   isOn: Binding(get: { modell.an }, set: { modell.schalten($0) }))
            ForEach(KuerzelBefehl.allCases, id: \.self) { zeile($0) }
            Text(modell.aufnahme == nil ? Texte.kuerzelHinweis : Texte.kuerzelAufnahmeHinweis)
                .font(.footnote).foregroundColor(.secondary)
                .fixedSize(horizontal: false, vertical: true)
            Button(Texte.kuerzelVorschlaege) { modell.vorschlaegeWiederherstellen() }
        }
        .padding(20)
        .frame(width: 440, alignment: .leading)
    }

    private func zeile(_ befehl: KuerzelBefehl) -> some View {
        let nimmtAuf = modell.aufnahme == befehl
        let kuerzel = modell.belegung[befehl]?.anzeige
        let grund = nimmtAuf ? modell.abgewiesen : modell.fehler[befehl]
        return VStack(alignment: .leading, spacing: 4) {
            HStack {
                Text(befehl.titel).frame(width: 130, alignment: .leading)
                Button {
                    if nimmtAuf { modell.aufnahmeBeenden() } else { modell.aufnehmen(befehl) }
                } label: {
                    Text(nimmtAuf ? Texte.kuerzelDruecken : kuerzel ?? Texte.kuerzelKeines)
                        .foregroundColor(nimmtAuf || kuerzel == nil ? .secondary : .primary)
                        .frame(width: 160)
                }
                .accessibilityLabel(Texte.kuerzelAendern(befehl.titel))
                .accessibilityValue(nimmtAuf ? Texte.kuerzelDruecken
                    : kuerzel ?? Texte.kuerzelKeines)
                Button { modell.leeren(befehl) } label: { Image(systemName: "xmark.circle.fill") }
                    .buttonStyle(.plain)
                    .foregroundColor(.secondary)
                    .disabled(kuerzel == nil)
                    .accessibilityLabel(Texte.kuerzelLeeren(befehl.titel))
            }
            if let grund {
                HStack(alignment: .top) {
                    Image(systemName: "exclamationmark.triangle")
                    Text(grund.text).fixedSize(horizontal: false, vertical: true)
                }
                .font(.footnote)
            }
        }
    }
}

/// Das Fenster dazu; eines je App, beim zweiten Aufruf kommt es nach vorn
final class TastenkuerzelFenster {
    private let modell: Tastenkuerzel
    private var fenster: NSWindow?
    private var tasten: Any?

    init(_ modell: Tastenkuerzel) { self.modell = modell }

    func zeigen() {
        modell.abgleichen()
        if fenster == nil { bauen() }
        NSApp.activate(ignoringOtherApps: true)
        fenster?.makeKeyAndOrderFront(nil)
    }

    private func bauen() {
        let fenster = NSWindow(
            contentViewController: NSHostingController(rootView: TastenkuerzelAnsicht(modell: modell)))
        fenster.styleMask = [.titled, .closable]
        fenster.title = Texte.kuerzelTitel
        fenster.isReleasedWhenClosed = false
        fenster.center()
        // Wechselt der Nutzer weg, endet die Aufnahme: Solange sie läuft, gilt kein Kürzel
        NotificationCenter.default.addObserver(forName: NSWindow.didResignKeyNotification,
                                               object: fenster, queue: .main) { [weak self] _ in
            self?.modell.aufnahmeBeenden()
        }
        tasten = NSEvent.addLocalMonitorForEvents(matching: .keyDown) { [weak self] ereignis in
            guard let self, self.modell.aufnahme != nil, ereignis.window === self.fenster
            else { return ereignis }
            if !ereignis.isARepeat { self.modell.taste(Kuerzel(ereignis)) }
            return nil
        }
        self.fenster = fenster
    }
}

extension Kuerzel {
    init(_ ereignis: NSEvent) {
        let paare: [(NSEvent.ModifierFlags, Int)] = [
            (.control, controlKey), (.option, optionKey), (.shift, shiftKey), (.command, cmdKey),
        ]
        self.init(taste: UInt32(ereignis.keyCode),
                  zusatz: paare.filter { ereignis.modifierFlags.contains($0.0) }
                      .reduce(0) { $0 | UInt32($1.1) })
    }
}
