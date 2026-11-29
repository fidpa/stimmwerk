// Symbol.swift - Symbol der Menüleiste: vier Orgelpfeifen
//
// „Stimme“ ist an der Orgel ein Register, „Werk“ ein Teil der Orgel wie das Hauptwerk; vier
// Pfeifen stehen für die vier Stimmen. Gezeichnet als Template-Bild (nur Schwarz und
// Transparenz), damit macOS es in hellem und dunklem Modus selbst einfärbt. 18 × 18 Punkte,
// Koordinaten von oben nach unten.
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

    static func orgelpfeifen() -> NSImage {
        let bild = NSImage(size: NSSize(width: 18, height: 18), flipped: true) { _ in
            NSColor.black.setFill()
            for pfeife in pfeifen {
                let koerper = NSRect(x: pfeife.x, y: pfeife.oben, width: breite,
                                     height: fussOben - pfeife.oben)
                NSBezierPath(roundedRect: koerper, xRadius: 0.4, yRadius: 0.4).fill()
                let fuss = NSBezierPath()
                fuss.move(to: NSPoint(x: pfeife.x, y: fussOben))
                fuss.line(to: NSPoint(x: pfeife.x + breite, y: fussOben))
                fuss.line(to: NSPoint(x: pfeife.x + breite / 2 + 0.5, y: fussUnten))
                fuss.line(to: NSPoint(x: pfeife.x + breite / 2 - 0.5, y: fussUnten))
                fuss.close()
                fuss.fill()
                // Das Labium ist schmaler als die Pfeife; über die ganze Breite läse es sich wie
                // ein Band, und die Pfeifen sähen aus wie Stifte
                NSColor.clear.setFill()
                NSRect(x: pfeife.x + 0.6, y: labium.oben, width: breite - 1.2, height: labium.hoehe)
                    .fill(using: .copy)
                NSColor.black.setFill()
            }
            return true
        }
        bild.isTemplate = true
        bild.accessibilityDescription = Texte.symbolBeschreibung
        return bild
    }
}
