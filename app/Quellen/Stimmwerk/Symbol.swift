// Symbol.swift - Symbol der Menüleiste: vier Orgelpfeifen
//
// „Stimme“ ist an der Orgel ein Register, „Werk“ ein Teil der Orgel wie das Hauptwerk; vier
// Pfeifen stehen für die Stimmen. Gezeichnet als Template-Bild (nur Schwarz und
// Transparenz), damit macOS es in hellem und dunklem Modus selbst einfärbt. 18 × 18 Punkte,
// Koordinaten von oben nach unten. Zustände ohne Farbe: Umriss (Dienst aus oder Fehler),
// gefüllt (bereit), Punkt links oben (lädt oder spricht), Schrägstrich (stumm oder nur mit
// Kopfhörer, und keiner ist da: Beides heißt, hier klingt nichts), Ausrufezeichen
// rechts oben über der kürzesten Pfeife (Tonausgabe gestört). Solange Solo gilt, bleibt nur die
// höchste Pfeife kräftig, die anderen sind blass: Eine Stimme spricht allein. Wie die Solo-Lampe
// am Mischpult soll ein vergessenes Solo nicht wie ein Defekt aussehen.
import AppKit

enum Symbol {
    /// Pfeifen von links nach rechts: linke Kante und Oberkante
    private static let pfeifen: [(x: CGFloat, oben: CGFloat)] = [
        (1.5, 6), (5.5, 1.5), (9.5, 3.5), (13.5, 7.5),
    ]
    private static let breite: CGFloat = 3
    private static let fussOben: CGFloat = 12.4   // Übergang vom Körper zum Fuß
    private static let fussUnten: CGFloat = 16.5  // Spitze des Fußes
    private static let labium = (oben: CGFloat(10.3), hoehe: CGFloat(1.1))  // ausgesparter Mund

    /// Pfeife, die bei Solo kräftig bleibt (die höchste), und Deckkraft der übrigen
    private static let soloPfeife = 1
    private static let soloBlass: CGFloat = 0.3

    static func orgelpfeifen(_ lage: Lage = .bereit, stumm: Bool = false,
                             ohneKopfhoerer: Bool = false, gestoert: Bool = false,
                             solo: Bool = false) -> NSImage {
        let still = stumm || ohneKopfhoerer
        let gefuellt = lage == .bereit || lage == .spricht
        let punkt = lage == .laedt || lage == .spricht
        let bild = NSImage(size: NSSize(width: 18, height: 18), flipped: true) { rahmen in
            NSColor.black.set()
            NSGraphicsContext.saveGraphicsState()
            if still {
                // Die Pfeifen sparen ein Band um den Strich aus; so bleibt er auch auf gefüllten
                // Pfeifen sichtbar
                let maske = NSBezierPath(rect: rahmen)
                maske.move(to: NSPoint(x: 0.2, y: 20.2))
                maske.line(to: NSPoint(x: 20.2, y: 0.2))
                maske.line(to: NSPoint(x: 17.8, y: -2.2))
                maske.line(to: NSPoint(x: -2.2, y: 17.8))
                maske.close()
                maske.windingRule = .evenOdd
                maske.addClip()
            }
            for (nummer, pfeife) in pfeifen.enumerated() {
                let farbe = solo && nummer != soloPfeife
                    ? NSColor.black.withAlphaComponent(soloBlass) : NSColor.black
                farbe.set()
                if gefuellt {
                    umriss(pfeife.x, pfeife.oben, innen: 0).fill()
                    // Das Labium ist schmaler als die Pfeife; über die ganze Breite läse es
                    // sich wie ein Band, und die Pfeifen sähen aus wie Stifte
                    NSColor.clear.setFill()
                    NSRect(x: pfeife.x + 0.6, y: labium.oben, width: breite - 1.2,
                           height: labium.hoehe).fill(using: .copy)
                    farbe.set()
                } else {
                    // Um die halbe Strichbreite nach innen, sonst berühren sich die Pfeifen;
                    // das Labium als Strich, sonst sähen sie aus wie Buntstifte
                    let form = umriss(pfeife.x, pfeife.oben, innen: 0.45)
                    form.lineWidth = 0.9
                    form.stroke()
                    NSRect(x: pfeife.x + 0.9, y: labium.oben, width: breite - 1.8,
                           height: 0.9).fill()
                }
            }
            NSColor.black.set()
            if punkt {
                NSBezierPath(ovalIn: NSRect(x: 1.2, y: 1.2, width: 3.2, height: 3.2)).fill()
            }
            NSGraphicsContext.restoreGraphicsState()
            if still {
                let strich = NSBezierPath()
                strich.move(to: NSPoint(x: 1.5, y: 16.5))
                strich.line(to: NSPoint(x: 16.5, y: 1.5))
                strich.lineCapStyle = .round
                strich.lineWidth = 1.4
                strich.stroke()
            }
            if gestoert {
                // Über der rechten Pfeife (Oberkante 7,5) ist Platz; Strich und Punkt wie ein
                // Ausrufezeichen
                NSBezierPath(roundedRect: NSRect(x: 14.6, y: 0.3, width: 1.8, height: 3.7),
                             xRadius: 0.9, yRadius: 0.9).fill()
                NSBezierPath(ovalIn: NSRect(x: 14.7, y: 4.6, width: 1.6, height: 1.6)).fill()
            }
            return true
        }
        bild.isTemplate = true
        bild.accessibilityDescription = gestoert ? Texte.symbolGestoert
            : ohneKopfhoerer && !stumm ? Texte.symbolOhneKopfhoerer
            : solo ? Texte.symbolSolo : Texte.symbolBeschreibung
        return bild
    }

    /// Körper und Fuß einer Pfeife als ein Pfad, um innen nach innen versetzt
    private static func umriss(_ x0: CGFloat, _ oben0: CGFloat, innen: CGFloat) -> NSBezierPath {
        let x = x0 + innen, oben = oben0 + innen, breite = breite - 2 * innen
        let fussUnten = fussUnten - innen
        let r: CGFloat = 0.4
        let form = NSBezierPath()
        form.move(to: NSPoint(x: x, y: fussOben))
        form.line(to: NSPoint(x: x, y: oben + r))
        form.appendArc(withCenter: NSPoint(x: x + r, y: oben + r), radius: r,
                       startAngle: 180, endAngle: 270)
        form.line(to: NSPoint(x: x + breite - r, y: oben))
        form.appendArc(withCenter: NSPoint(x: x + breite - r, y: oben + r), radius: r,
                       startAngle: 270, endAngle: 360)
        form.line(to: NSPoint(x: x + breite, y: fussOben))
        form.line(to: NSPoint(x: x + breite / 2 + 0.5, y: fussUnten))
        form.line(to: NSPoint(x: x + breite / 2 - 0.5, y: fussUnten))
        form.close()
        return form
    }
}
