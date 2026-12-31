// Menue.swift - Symbol und Menü in der Menüleiste
//
// Jeder Eintrag ruft einen Befehl des Kerns auf (Plan, Abschnitt 10). Welcher Kern, entscheiden
// die Hooks: Zeigen sie auf einen Klon, gehen Probe, Stumm, Stopp, Nochmal, Verlauf, Stimme,
// Tempo und die Schalter (Ausreden, Mikrofon, Sprechmarke) dorthin, sonst in das Bundle.
// Einrichten und Entfernen betreffen immer die Einträge der App.
import AppKit
import ServiceManagement

final class Menue: NSObject, NSMenuDelegate {
    private let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
    private let zustand = Zustand()
    private let einrichtung = EinrichtungsFenster()
    private var kern = Kern.bundle
    /// Letzte Antwort von pruefen; nil bis zur ersten
    private var hookStand: HookStand?
    /// Ob gerade ein pruefen läuft, das menuWillOpen angestoßen hat
    private var hookStandLiest = false
    /// Der Nutzer hat die laufende App noch einmal geöffnet
    private var geoeffnet = false
    private var stimme = Kennung.standardStimme
    /// SPRECHEN_TEMPO, wie es für den Stop-Hook gilt; nil: nicht gesetzt, es gilt der Standard
    private var tempo: String?
    /// pruefen meldet das geltende Tempo als ungültig (Bereich Kennung.tempoBereich)
    private var tempoUngueltig = false
    /// Ob das Tempo gelesen ist; sonst setzt das Menü Tempo kein Häkchen, statt still den
    /// Standard anzuzeigen
    private var tempoBekannt = false
    /// Zählt die Wahlen im Menü: Ein pruefen, das vor der letzten Wahl startete, ist veraltet
    /// (mit ssh in der Gerätewahl dauert es einige Sekunden)
    private var lesung = 0
    /// Stand und Herkunft des Kerns aus dem letzten Status des Dienstes, für „Über“
    private var kernStand = ""

    private let statuszeile = NSMenuItem(title: Texte.dienstAus, action: nil, keyEquivalent: "")
    private let lautstaerkeRegler = NSSlider(value: 100, minValue: 0, maxValue: 100,
                                             target: nil, action: nil)
    /// Höchstens ein Aufruf von lautstaerke läuft; was beim Ziehen inzwischen kommt, wartet als
    /// letzter Wert. So schreibt der Kern die Werte in der Reihenfolge des Reglers
    private var lautstaerkeLaeuft = false
    private var lautstaerkeOffen: Int?
    private lazy var stummEintrag = eintrag(Texte.stumm, #selector(stummSchalten),
                                            Kennung.symbolStumm)
    /// Feste Liste, einmal gebaut: menuWillOpen ändert sie nie
    private let stummFuerMenue = NSMenu()
    private lazy var ausredenEintrag = eintrag(Texte.ausreden, #selector(ausredenSchalten),
                                               Kennung.symbolAusreden)
    private lazy var mikrofonEintrag = eintrag(Texte.mikrofon, #selector(mikrofonSchalten),
                                               Kennung.symbolMikrofon)
    private lazy var kopfhoererEintrag = eintrag(Texte.kopfhoerer, #selector(kopfhoererSchalten),
                                                 Kennung.symbolKopfhoerer)
    /// Nur sichtbar, solange der Schalter an ist und das Ausgabegerät sich nicht selbst als
    /// Kopfhörer meldet
    private lazy var hoererGeraetEintrag = eintrag(Texte.kopfhoererGeraet(""),
                                                   #selector(hoererGeraetSchalten))
    private lazy var markeEintrag = eintrag(Texte.marke, #selector(markeSchalten),
                                            Kennung.symbolMarke)
    private lazy var vorratEintrag = eintrag(Texte.vorratAn, #selector(vorratSchalten),
                                             Kennung.symbolVorrat)
    /// Andere Töne dämpfen: Schalter, Regler der Stärke (nur sichtbar, wenn an) und der Dämpfer,
    /// der die Wache startet und den Tap hält (Daempfer.swift)
    private let daempfer = Daempfer()
    private lazy var daempfenEintrag = eintrag(Texte.daempfen, #selector(daempfenSchalten),
                                               Kennung.symbolDaempfen)
    private let daempfungRegler = NSSlider(value: Double(Kennung.daempfungVorgabe), minValue: 0,
                                           maxValue: 100, target: nil, action: nil)
    private var daempfungZeile: NSMenuItem?
    private var daempfungLaeuft = false
    private var daempfungOffen: Int?
    /// Nur sichtbar, solange SoundSource läuft und die Wache meldet, dass die Kurzbefehle fehlen
    private lazy var kurzbefehleEintrag = eintrag(Texte.kurzbefehleEinrichten,
                                                  #selector(kurzbefehleEinrichten),
                                                  Kennung.symbolEinrichten)
    private var kurzbefehleLaeuft = false
    /// Nur sichtbar, solange der Dienst Core Audio als hängend meldet (CoreAudio.swift)
    private lazy var coreAudioEintrag = eintrag(Texte.coreAudioNeustart,
                                                #selector(coreAudioNeuStarten),
                                                Kennung.symbolCoreAudio)
    private var coreAudioLaeuft = false
    private let mitteilung = CoreAudioMitteilung()
    /// Dienst „Mit Stimmwerk vorlesen“ (Vorlesen.swift)
    private let vorlesenHinweis = VorlesenHinweis()
    private(set) lazy var vorleser = Vorleser(hinweis: { [weak self] in
        self?.vorlesenHinweis.zeigen($0)
    }, einrichten: { [weak self] in self?.einrichten() })
    private lazy var mitteilungEintrag = eintrag(Texte.coreAudioMelden,
                                                 #selector(mitteilungSchalten),
                                                 Kennung.symbolCoreAudioMelden)
    private let stimmenMenue = NSMenu()
    private let tempoMenue = NSMenu()
    /// Einträge, deren Titel den geltenden Wert zeigt („Stimme: kollegin“)
    private let stimmenEintrag = NSMenuItem(title: Texte.stimme, action: nil, keyEquivalent: "")
    private let tempoEintrag = NSMenuItem(title: Texte.tempo, action: nil, keyEquivalent: "")
    /// Nur sichtbar, wenn das Menü mit gedrückter Wahltaste aufgeht, wie bei WLAN und Ton
    private lazy var dienstBeendenEintrag = eintrag(Texte.dienstBeenden, #selector(dienstBeenden),
                                                    Kennung.symbolDienstBeenden)
    private lazy var protokollEintrag = eintrag(Texte.protokollOeffnen, #selector(protokoll),
                                                Kennung.symbolProtokoll)
    /// „Pause“ oder „Weiter“, je nach Zustandsdatei des Dienstes
    private lazy var pauseEintrag = eintrag(Texte.pause, #selector(pauseUmschalten),
                                            Kennung.symbolPause)
    /// Verpasste Antworten nachhören; der Titel nennt die Anzahl aus nachhoeren --json
    private lazy var nachhoerenEintrag = eintrag(Texte.nachhoeren(nil), #selector(nachhoeren),
                                                 Kennung.symbolNachhoeren)
    /// Ob gerade ein Lauf von nachhoeren spielt, auch einer ab einer Stelle im Verlauf
    private var nachhoerenAktiv = false
    private let verlaufMenue = NSMenu()
    /// Zuletzt gelesener Verlauf (verlauf --json): Das Menü zeigt ihn sofort und baut das
    /// Untermenü nur neu, wenn sich etwas änderte; sonst sprängen die Einträge unter dem
    /// Mauszeiger. nil: noch nicht gelesen
    private var verlauf: [[String: Any]]?
    private var verlaufWeitere = 0
    /// Grund, warum der Verlauf nicht lesbar war; nil, wenn das letzte Lesen klappte
    private var verlaufFehler: String?
    private var verlaufLiest = false
    /// Projekte auf Zeit stumm (projekte --json): Liste wie beim Verlauf zuletzt gelesen, das
    /// Untermenü baut sich nur bei einer Änderung neu
    private let projekteMenue = NSMenu()
    private let projekteEintrag = NSMenuItem(title: Texte.projekte, action: nil, keyEquivalent: "")
    private var projekte: [[String: Any]]?
    private var projekteWeitere = 0
    private var projekteFehler: String?
    private var projekteLiest = false
    /// Ende von Solo laut projekte --json; nil ohne Solo oder bei einem Kern ohne Solo
    private var projekteSoloBis: Date?
    /// Projekt der Antwort, die gerade klingt, aus dem Status des Dienstes; leer, wenn keines
    private var sprechendesProjekt = ""
    /// Systemweite Tastenkürzel (Tastenkuerzel.swift) und ihr Fenster
    private let tastenkuerzel = Tastenkuerzel(speicher: .standard, anmeldung: CarbonAnmeldung())
    private lazy var tastenkuerzelFenster = TastenkuerzelFenster(tastenkuerzel)
    private lazy var tastenkuerzelEintrag = eintrag(Texte.tastenkuerzel(ohneWirkung: 0),
                                                    #selector(tastenkuerzelZeigen),
                                                    Kennung.symbolTastenkuerzel)
    /// Meldungen, die offen sind oder gleich aufgehen
    private var offeneMeldungen: Set<String> = []
    private lazy var anmeldeEintrag = eintrag(Texte.beiAnmeldung, #selector(anmeldungSchalten),
                                              Kennung.symbolAnmeldung)

    func starten() {
        zustand.geaendert = { [weak self] in
            self?.symbolSetzen()
            self?.coreAudioAnzeigen()
        }
        mitteilung.geaendert = { [weak self] in self?.coreAudioAnzeigen() }
        zustand.beobachten()
        symbolSetzen()
        item.menu = menueBauen()
        rechtsklickBeobachten()
        tastenkuerzel.starten { [weak self] in self?.kuerzelGedrueckt($0) }
        daempfer.geaendert = { [weak self] in self?.daempfenAnzeigen() }
        daempfer.abgleichen()
        kernBestimmen { self.einrichtungAnbieten() }
    }

    /// Holt die Einrichtung nach, die beim Start durch eine Aktion zu blieb. Fragt vorher neu, die
    /// Hooks können inzwischen eingetragen sein
    func wiederGeoeffnet() {
        geoeffnet = true
        guard !UserDefaults.standard.bool(forKey: Kennung.einrichtungGezeigt) else { return }
        kernBestimmen { self.einrichtungAnbieten() }
    }

    private func einrichtungAnbieten() {
        let gezeigt = UserDefaults.standard.bool(forKey: Kennung.einrichtungGezeigt)
        if hookStand?.einrichtungFaellig(gezeigt: gezeigt,
                                         aktionGerufen: AuswahlStand.geteilt.aktionGerufen,
                                         geoeffnet: geoeffnet) == true {
            einrichten()
        }
    }

    /// Rechtsklick oder ⌃-Klick auf das Symbol stoppt, statt das Menü zu öffnen. Mit item.menu
    /// öffnet macOS es bei jedem Klick; der Monitor nimmt den Klick vorher heraus, und der
    /// Linksklick bleibt, wie er ist. Unter macOS 27.3.1 kommt auch der ⌃-Klick als
    /// rightMouseDown an (gemessen am 30.12.2026); die Abfrage der Taste gilt für ältere Systeme
    private func rechtsklickBeobachten() {
        NSEvent.addLocalMonitorForEvents(matching: [.rightMouseDown, .leftMouseDown]) {
            [weak self] ereignis in
            let rechts = ereignis.type == .rightMouseDown || ereignis.modifierFlags.contains(.control)
            guard let self, rechts, let fenster = self.item.button?.window,
                  ereignis.window === fenster else { return ereignis }
            Beenden.benutzt = true
            self.stopp()
            return nil
        }
    }

    private func eintrag(_ titel: String, _ aktion: Selector, _ symbol: String? = nil,
                         _ taste: String = "") -> NSMenuItem {
        let e = NSMenuItem(title: titel, action: aktion, keyEquivalent: taste)
        e.target = self
        if let symbol { Menue.symbol(e, symbol) }
        return e
    }

    /// Eintrag mit Untermenü
    private func untermenue(_ e: NSMenuItem, _ menue: NSMenu, _ symbol: String) -> NSMenuItem {
        e.submenu = menue
        Menue.symbol(e, symbol)
        return e
    }

    /// SF Symbol am Eintrag. macOS 27 blendet Symbole in Menüs aus, außer der Eintrag verlangt
    /// sie mit preferredImageVisibility .visible (1). Über KVC, weil die CI auf macos-15 mit einem
    /// SDK baut, das die Eigenschaft nicht kennt; ältere Systeme zeigen das Symbol ohnehin
    private static func symbol(_ e: NSMenuItem, _ name: String) {
        e.image = NSImage(systemSymbolName: name, accessibilityDescription: nil)
        if e.responds(to: NSSelectorFromString("setPreferredImageVisibility:")) {
            e.setValue(1, forKey: "preferredImageVisibility")
        }
    }

    /// Gruppen von oben nach unten: Lautstärke und Stummschalten, Wiedergabe, Klang, Schalter und
    /// Einrichtung, die man einmal setzt, App. Im Hauptmenü und im Untermenü
    /// Gesprächsmodus trägt jeder Eintrag ein Symbol; gemischt wirkte es unruhig. Die Listen in
    /// Stumm für, Stimme, Tempo und Verlauf bleiben ohne
    private func menueBauen() -> NSMenu {
        let menue = NSMenu()
        menue.delegate = self
        statuszeile.isEnabled = false
        Menue.symbol(statuszeile, Kennung.symbolStatus)
        menue.addItem(statuszeile)
        coreAudioEintrag.isHidden = true
        menue.addItem(coreAudioEintrag)
        menue.addItem(.separator())
        menue.addItem(lautstaerkeEintrag())
        menue.addItem(stummEintrag)
        // Ein Eintrag mit Untermenü ist kein verlässlicher Schalter, deshalb neben „Stumm“
        for minuten in Kennung.stummMinuten {
            let e = eintrag(Texte.stummDauer(minuten), #selector(stummFuer(_:)))
            e.representedObject = minuten
            stummFuerMenue.addItem(e)
        }
        menue.addItem(untermenue(NSMenuItem(title: Texte.stummFuer, action: nil, keyEquivalent: ""),
                                 stummFuerMenue, Kennung.symbolStummFuer))
        menue.addItem(untermenue(projekteEintrag, projekteMenue, Kennung.symbolProjekte))
        projekteFuellen()
        menue.addItem(.separator())
        menue.addItem(pauseEintrag)
        let stoppEintrag = eintrag(Texte.stopp, #selector(stopp), Kennung.symbolStopp)
        stoppEintrag.toolTip = Texte.stoppHilfe
        menue.addItem(stoppEintrag)
        menue.addItem(eintrag(Texte.nochmal, #selector(nochmal), Kennung.symbolNochmal))
        menue.addItem(nachhoerenEintrag)
        menue.addItem(untermenue(NSMenuItem(title: Texte.verlauf, action: nil, keyEquivalent: ""),
                                 verlaufMenue, Kennung.symbolVerlauf))
        verlaufFuellen()
        menue.addItem(.separator())
        menue.addItem(untermenue(stimmenEintrag, stimmenMenue, Kennung.symbolStimme))
        menue.addItem(untermenue(tempoEintrag, tempoMenue, Kennung.symbolTempo))
        menue.addItem(eintrag(Texte.probeSprechen, #selector(probe), Kennung.symbolProbe, "p"))
        menue.addItem(.separator())
        ausredenEintrag.toolTip = Texte.ausredenHilfe
        menue.addItem(ausredenEintrag)
        menue.addItem(mikrofonEintrag)
        kopfhoererEintrag.toolTip = Texte.kopfhoererHilfe
        menue.addItem(kopfhoererEintrag)
        hoererGeraetEintrag.toolTip = Texte.kopfhoererGeraetHilfe
        hoererGeraetEintrag.isHidden = true
        menue.addItem(hoererGeraetEintrag)
        menue.addItem(daempfenEintrag)
        let zeile = daempfungEintrag()
        daempfungZeile = zeile
        menue.addItem(zeile)
        menue.addItem(kurzbefehleEintrag)
        menue.addItem(.separator())
        let modusMenue = NSMenu()
        markeEintrag.toolTip = Texte.markeHilfe
        modusMenue.addItem(markeEintrag)
        let vorratMenue = NSMenu()
        vorratEintrag.toolTip = Texte.vorratHilfe
        vorratMenue.addItem(vorratEintrag)
        vorratMenue.addItem(eintrag(Texte.vorratLetzte, #selector(vorratLetzteNeu),
                                    Kennung.symbolVorratLetzte))
        vorratMenue.addItem(eintrag(Texte.vorratAlle, #selector(vorratAlleNeu),
                                    Kennung.symbolVorratAlle))
        modusMenue.addItem(untermenue(NSMenuItem(title: Texte.vorrat, action: nil,
                                                 keyEquivalent: ""),
                                      vorratMenue, Kennung.symbolVorrat))
        modusMenue.addItem(eintrag(Texte.einrichten, #selector(einrichten),
                                   Kennung.symbolEinrichten))
        modusMenue.addItem(eintrag(Texte.pruefen, #selector(pruefen), Kennung.symbolPruefen))
        modusMenue.addItem(eintrag(Texte.entfernen, #selector(entfernen),
                                   Kennung.symbolEntfernen))
        menue.addItem(untermenue(NSMenuItem(title: Texte.gespraechsmodus, action: nil,
                                            keyEquivalent: ""),
                                 modusMenue, Kennung.symbolGespraechsmodus))
        menue.addItem(tastenkuerzelEintrag)
        menue.addItem(mitteilungEintrag)
        menue.addItem(dienstBeendenEintrag)
        menue.addItem(anmeldeEintrag)
        menue.addItem(protokollEintrag)
        menue.addItem(.separator())
        menue.addItem(eintrag(Texte.ueber, #selector(ueber), Kennung.symbolUeber))
        menue.addItem(eintrag(Texte.updates, #selector(updates), Kennung.symbolUpdates))
        menue.addItem(.separator())
        menue.addItem(eintrag(Texte.appBeenden, #selector(beenden), Kennung.symbolBeenden, "q"))
        return menue
    }

    /// Eintrag mit eigener Ansicht wie im Menü Ton von macOS: Lautsprecher leise, Regler,
    /// Lautsprecher laut. Die Symbole sind Schmuck, VoiceOver liest nur den Regler
    private func lautstaerkeEintrag() -> NSMenuItem {
        lautstaerkeRegler.target = self
        lautstaerkeRegler.action = #selector(lautstaerkeGewaehlt(_:))
        lautstaerkeRegler.isContinuous = true
        lautstaerkeRegler.setAccessibilityLabel(Texte.lautstaerke)
        lautstaerkeRegler.toolTip = Texte.lautstaerke
        lautstaerkeRegler.setContentHuggingPriority(.defaultLow, for: .horizontal)
        lautstaerkeRegler.widthAnchor.constraint(greaterThanOrEqualToConstant: 140).isActive = true
        func bild(_ name: String) -> NSImageView {
            let ansicht = NSImageView()
            ansicht.image = NSImage(systemSymbolName: name, accessibilityDescription: nil)
            ansicht.contentTintColor = .secondaryLabelColor
            ansicht.setAccessibilityElement(false)
            ansicht.setContentHuggingPriority(.required, for: .horizontal)
            return ansicht
        }
        let zeile = NSStackView(views: [bild(Kennung.symbolLeise), lautstaerkeRegler,
                                        bild(Kennung.symbolLaut)])
        zeile.orientation = .horizontal
        zeile.spacing = 6
        zeile.edgeInsets = NSEdgeInsets(top: 2, left: 14, bottom: 2, right: 14)
        zeile.frame = NSRect(x: 0, y: 0, width: 240, height: 26)
        zeile.autoresizingMask = [.width]
        let e = NSMenuItem()
        e.view = zeile
        return e
    }

    /// Regler der Stärke unter „Andere Töne dämpfen“: links der Name, damit er sich vom Regler
    /// der Lautstärke unterscheidet. 0 heißt stumm, 100 unverändert
    private func daempfungEintrag() -> NSMenuItem {
        daempfungRegler.target = self
        daempfungRegler.action = #selector(daempfungGewaehlt(_:))
        daempfungRegler.isContinuous = true
        daempfungRegler.setAccessibilityLabel(Texte.daempfungHilfe)
        daempfungRegler.toolTip = Texte.daempfungHilfe
        daempfungRegler.setContentHuggingPriority(.defaultLow, for: .horizontal)
        daempfungRegler.widthAnchor.constraint(greaterThanOrEqualToConstant: 110).isActive = true
        let name = NSTextField(labelWithString: Texte.daempfung)
        name.textColor = .secondaryLabelColor
        name.font = .menuFont(ofSize: 0)
        name.setAccessibilityElement(false)
        name.setContentHuggingPriority(.required, for: .horizontal)
        let zeile = NSStackView(views: [name, daempfungRegler])
        zeile.orientation = .horizontal
        zeile.spacing = 8
        zeile.edgeInsets = NSEdgeInsets(top: 2, left: 38, bottom: 2, right: 14)
        zeile.frame = NSRect(x: 0, y: 0, width: 240, height: 26)
        zeile.autoresizingMask = [.width]
        let e = NSMenuItem()
        e.view = zeile
        return e
    }

    /// Häkchen, Regler und Hinweis des Dämpfens aus den Dateien und dem Zustand des Dämpfers
    private func daempfenAnzeigen() {
        let an = Zustand.daempfenAn()
        daempfenEintrag.state = an ? .on : .off
        let soundsource = an && daempfer.soundsource
        if an && daempfer.gestoert {
            daempfenEintrag.title = Texte.daempfenGestoert
            daempfenEintrag.toolTip = Texte.daempfenGestoertHilfe
        } else if soundsource && daempfer.kurzbefehle == true {
            daempfenEintrag.title = Texte.daempfen
            daempfenEintrag.toolTip = Texte.daempfenUeberSoundSourceHilfe
        } else if soundsource && daempfer.kurzbefehle == false {
            daempfenEintrag.title = Texte.daempfenKurzbefehleFehlen
            daempfenEintrag.toolTip = Texte.daempfenKurzbefehleFehlenHilfe
        } else if soundsource {
            // Ein älterer Kern meldet die Kurzbefehle nicht und dämpft mit SoundSource nicht
            daempfenEintrag.title = Texte.daempfenSoundSource
            daempfenEintrag.toolTip = Texte.daempfenSoundSourceHilfe
        } else {
            daempfenEintrag.title = Texte.daempfen
            daempfenEintrag.toolTip = nil
        }
        kurzbefehleEintrag.isHidden = !(soundsource && daempfer.kurzbefehle == false)
            && !kurzbefehleLaeuft
        kurzbefehleEintrag.title = kurzbefehleLaeuft ? Texte.kurzbefehleLaeuft
            : Texte.kurzbefehleEinrichten
        kurzbefehleEintrag.isEnabled = !kurzbefehleLaeuft
        daempfungZeile?.isHidden = !an
        if !daempfungLaeuft {
            daempfungRegler.integerValue = Zustand.daempfungLesen()
        }
    }

    /// Eintrag zum Neustart und Schalter der Mitteilung; meldet den Hänger, wenn sie an ist
    private func coreAudioAnzeigen() {
        coreAudioEintrag.isHidden = zustand.coreAudioHaengt != true
        coreAudioEintrag.isEnabled = !coreAudioLaeuft
        coreAudioEintrag.action = coreAudioLaeuft ? nil : #selector(coreAudioNeuStarten)
        let gesperrt = mitteilung.an && mitteilung.verweigert
        mitteilungEintrag.state = mitteilung.an && !gesperrt ? .on : .off
        mitteilungEintrag.title = gesperrt ? Texte.coreAudioMeldenAus : Texte.coreAudioMelden
        mitteilungEintrag.toolTip = gesperrt ? Texte.coreAudioMeldenVerweigert
            : Texte.coreAudioMeldenHilfe
        mitteilung.abgleichen(zustand.coreAudioHaengt)
    }

    /// Für das Ende der App: Wache beenden und den Tap auflösen
    func vorEnde() {
        daempfer.beendenVorEnde()
    }

    private func symbolSetzen() {
        item.button?.image = Symbol.orgelpfeifen(zustand.lage, stumm: zustand.stumm,
                                                 ohneKopfhoerer: zustand.kopfhoererFehlt,
                                                 gestoert: zustand.gestoert,
                                                 solo: zustand.soloBis != nil)
    }

    // MARK: Menü geht auf

    func menuWillOpen(_ menu: NSMenu) {
        guard menu === item.menu else { return }
        Beenden.benutzt = true
        zustand.lesen()
        if !lautstaerkeLaeuft {
            lautstaerkeRegler.integerValue = Zustand.lautstaerkeLesen()
        }
        pauseEintrag.title = zustand.pausiert ? Texte.weitersprechen : Texte.pause
        pauseEintrag.toolTip = zustand.pausiert ? nil : Texte.pauseHilfe
        Menue.symbol(pauseEintrag, zustand.pausiert ? Kennung.symbolWeiter : Kennung.symbolPause)
        stummEintrag.state = zustand.stumm ? .on : .off
        stummEintrag.title = zustand.stummBis.map(Texte.stummBis) ?? Texte.stumm
        ausredenEintrag.state = Zustand.ausredenAn() ? .on : .off
        mikrofonEintrag.state = Zustand.mikrofonAn() ? .on : .off
        kopfhoererEintrag.state = Zustand.nurKopfhoererAn() ? .on : .off
        kopfhoererLesen()
        markeEintrag.state = Zustand.markeAn() ? .on : .off
        vorratEintrag.state = Zustand.vorratAn() ? .on : .off
        // Der Schalter kann auch im Terminal gewechselt haben
        daempfer.abgleichen()
        daempfenAnzeigen()
        coreAudioAnzeigen()
        mitteilung.erlaubnisLesen()
        anmeldeEintrag.state = SMAppService.mainApp.status == .enabled ? .on : .off
        // Was beim letzten Mal belegt war, kann inzwischen frei sein
        if !tastenkuerzel.fehler.isEmpty { tastenkuerzel.abgleichen() }
        tastenkuerzelEintrag.title = Texte.tastenkuerzel(ohneWirkung: tastenkuerzel.fehler.count)
        let wahltaste = NSEvent.modifierFlags.contains(.option)
        dienstBeendenEintrag.isHidden = !wahltaste
        protokollEintrag.isHidden = !wahltaste
        werteInTitel()
        stimmenMenue.removeAllItems()
        for name in kern.stimmen {
            let e = eintrag(name, #selector(stimmeWaehlen(_:)))
            e.state = name == stimme ? .on : .off
            stimmenMenue.addItem(e)
        }
        tempoMenueFuellen()
        // Erst mit dem letzten Stand neu aufbauen, damit „vor 4 Min.“ stimmt, dann neu lesen
        projekteFuellen()
        projekteLesen()
        verlaufLesen()
        nachhoerenLesen()
        let vorlesen = vorlesenHinweis.abholen()
        statusLesen(vorlesen)
        // Die Datei kann inzwischen berichtigt sein
        if hookStand?.grund != nil && !hookStandLiest {
            hookStandLiest = true
            kernBestimmen {
                self.hookStandLiest = false
                if self.hookStand?.grund == nil { self.statusLesen(vorlesen) }
            }
        }
    }

    /// Statuszeile aus dem Status des Dienstes; hinweis geht einmal vor
    private func statusLesen(_ hinweis: String?) {
        Zustand.status { [weak self] status in
            self?.statuszeileSetzen(status)
            if let hinweis { self?.statuszeile.title = hinweis }
        }
    }

    // MARK: Nachhören

    /// Liest im Hintergrund, wie viele Antworten verpasst sind. Ohne verpasste ist der Eintrag
    /// grau. Ist die Liste nicht lesbar, bleibt er wählbar: Der Klick meldet dann den Grund
    private func nachhoerenLesen() {
        hook(["nachhoeren", "--json"]) { lauf in
            let json = lauf.json
            guard let liste = json["eintraege"] as? [[String: Any]] else {
                self.nachhoerenEintrag.title = Texte.nachhoeren(nil)
                self.nachhoerenEintrag.toolTip = lauf.rc == 0 ? Texte.nachhoerenKernZuAlt
                    : lauf.meldung
                self.nachhoerenEintrag.action = #selector(self.nachhoeren)
                return
            }
            let laeuft = json["laeuft"] as? Bool == true
            if laeuft != self.nachhoerenAktiv {
                self.nachhoerenAktiv = laeuft
                self.verlaufFuellen()
            }
            self.nachhoerenEintrag.title = laeuft ? Texte.nachhoerenLaeuft
                : Texte.nachhoeren(liste.count)
            self.nachhoerenEintrag.toolTip = Texte.nachhoerenHilfe(
                ausgelassen: json["ausgelassen"] as? Int ?? 0)
            self.nachhoerenEintrag.action = laeuft || liste.isEmpty ? nil
                : #selector(self.nachhoeren)
        }
    }

    /// Ein neuer Kern sagt immer einen Satz; ein Kern ohne den Befehl endet still mit 0
    @objc private func nachhoeren() {
        hook(["nachhoeren"]) { lauf in
            if lauf.rc != 0 {
                self.melden(Texte.fehlerTitel, lauf.meldung)
            } else if lauf.aus.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                self.melden(Texte.fehlerTitel, Texte.nachhoerenKernZuAlt)
            }
        }
    }

    // MARK: Verlauf

    /// Liest den Verlauf im Hintergrund; das Ergebnis kommt auf dem Main-Thread. Leer und kaputt
    /// unterscheidet das Feld eintraege: Fehlt es (Fehler, Kern ohne Verlauf), gilt der Verlauf
    /// als nicht lesbar
    private func verlaufLesen() {
        guard !verlaufLiest else { return }
        verlaufLiest = true
        hook(["verlauf", "--json", "--anzahl", String(Kennung.verlaufImMenue)]) { lauf in
            self.verlaufLiest = false
            let json = lauf.json
            let neu = json["eintraege"] as? [[String: Any]]
            let fehler: String? = neu == nil
                ? (json.isEmpty && lauf.rc == 0 ? Texte.verlaufOhneAntwort : lauf.meldung) : nil
            let weitere = json["weitere"] as? Int ?? 0
            let geaendert = fehler != self.verlaufFehler || weitere != self.verlaufWeitere
                || Menue.verlaufSchluessel(neu) != Menue.verlaufSchluessel(self.verlauf)
            guard geaendert else { return }
            self.verlauf = neu ?? self.verlauf
            self.verlaufFehler = fehler
            self.verlaufWeitere = weitere
            self.verlaufFuellen()
        }
    }

    /// Was einen Eintrag im Menü ausmacht: Kennung, Zeit, ob er still blieb und ob die ganze
    /// Antwort da ist; sonst baute ein Update des Kerns das Menü nicht neu
    private static func verlaufSchluessel(_ liste: [[String: Any]]?) -> [String]? {
        liste?.map { e in
            [e["kennung"], e["wann"], e["still"], e["ganz"]].map { "\($0 ?? "")" }
                .joined(separator: "|")
        }
    }

    /// Projekt fett, „nicht gespielt“ oder „Projekt stumm“ kursiv, sonst die Schrift des Menüs.
    /// Keine Farbe: Grau wäre auf der Markierung unter dem Mauszeiger schlecht lesbar
    private static func verlaufTitel(wann: String, projekt: String, anfang: String,
                                     vermerk: String) -> NSAttributedString {
        let schrift = NSFont.menuFont(ofSize: 0)
        let fett = NSFontManager.shared.convert(schrift, toHaveTrait: .boldFontMask)
        let kursiv = NSFontManager.shared.convert(schrift, toHaveTrait: .italicFontMask)
        let titel = NSMutableAttributedString()
        func teil(_ text: String, _ font: NSFont) {
            titel.append(NSAttributedString(string: text, attributes: [.font: font]))
        }
        teil(wann, schrift)
        if !projekt.isEmpty {
            teil(Texte.verlaufAbstand, schrift)
            teil(projekt, fett)
        }
        teil(Texte.verlaufAbstand, schrift)
        if !vermerk.isEmpty { teil("\(vermerk) ", kursiv) }
        teil(anfang, schrift)
        return titel
    }

    /// Eintrag aus verlauf --json als Menüeintrag; die Kennung liegt in representedObject. Ohne
    /// vermerk steht dort, warum die Antwort still blieb
    private func verlaufZeile(_ e: [String: Any], _ aktion: Selector,
                              vermerk eigener: String? = nil) -> NSMenuItem {
        let wann = e["wann"] as? String ?? "", projekt = e["projekt"] as? String ?? ""
        let anfang = e["anfang"] as? String ?? ""
        let still = e["still"] as? String ?? ""
        let vermerk = eigener ?? (still.isEmpty ? ""
            : still == Kennung.stillProjekt ? Texte.projektStumm
            : still == Kennung.stillSolo ? Texte.projektNichtImSolo : Texte.nichtGespielt)
        let zeile = eintrag(Texte.verlaufEintrag(wann: wann, projekt: projekt, anfang: anfang,
                                                 vermerk: vermerk), aktion)
        zeile.attributedTitle = Menue.verlaufTitel(wann: wann, projekt: projekt, anfang: anfang,
                                                   vermerk: vermerk)
        zeile.representedObject = e["kennung"] as? String
        zeile.toolTip = e["text"] as? String
        return zeile
    }

    /// „Alles abspielen ab …“: dieselben Einträge, ein Klick spielt von dort bis zum neuesten.
    /// Grau ohne Untermenü, solange ein Lauf spielt oder kein Verlauf dasteht
    private func verlaufAbEintrag() -> NSMenuItem {
        let e = NSMenuItem(title: Texte.verlaufAb, action: nil, keyEquivalent: "")
        e.toolTip = nachhoerenAktiv ? Texte.verlaufAbLaeuft : Texte.verlaufAbHilfe
        guard let verlauf, !verlauf.isEmpty, verlaufFehler == nil, !nachhoerenAktiv else {
            return e
        }
        let menue = NSMenu()
        for antwort in verlauf {
            menue.addItem(verlaufZeile(antwort, #selector(verlaufAbSpielen(_:))))
        }
        e.submenu = menue
        return e
    }

    /// Nie leer: Ein leeres Untermenü schließt sich sofort
    private func verlaufFuellen() {
        verlaufMenue.removeAllItems()
        func grau(_ titel: String, _ tipp: String? = nil) {
            let e = NSMenuItem(title: titel, action: nil, keyEquivalent: "")
            e.toolTip = tipp
            verlaufMenue.addItem(e)
        }
        if let verlaufFehler {
            grau(Texte.verlaufNichtLesbar, verlaufFehler)
        }
        if let verlauf {
            if verlauf.isEmpty && verlaufFehler == nil { grau(Texte.verlaufLeer) }
            for e in verlauf {
                let item = verlaufZeile(e, #selector(verlaufSpielen(_:)))
                verlaufMenue.addItem(item)
                // Ein älterer Kern liefert kein Feld ganz: dann keine Alternative
                guard let ganz = e["ganz"] as? Bool else { continue }
                item.toolTip = [e["text"] as? String, Texte.ganzTipp].compactMap { $0 }
                    .joined(separator: "\n\n")
                // Alternative direkt dahinter, sichtbar, solange ⌥ gedrückt ist. Ohne ganze
                // Antwort grau, damit ⌥ nicht wortlos nichts tut
                let anders = ganz ? Texte.ganzVorlesen : Texte.nurKurzfassung
                let alternative = verlaufZeile(e, #selector(verlaufGanz(_:)), vermerk: anders)
                alternative.isAlternate = true
                alternative.keyEquivalentModifierMask = .option
                if !ganz { alternative.action = nil }
                verlaufMenue.addItem(alternative)
            }
            if verlaufWeitere > 0 { grau(Texte.verlaufWeitere(verlaufWeitere)) }
        } else if verlaufFehler == nil {
            grau(Texte.verlaufLaedt)
        }
        verlaufMenue.addItem(.separator())
        verlaufMenue.addItem(verlaufAbEintrag())
        verlaufMenue.addItem(eintrag(Texte.verlaufLoeschen, #selector(verlaufLoeschen)))
    }

    // MARK: Projekte auf Zeit stumm

    /// Liest die Projekte im Hintergrund, wie verlaufLesen. Fehlt das Feld projekte, ist die
    /// Liste nicht lesbar; ein Kern ohne den Befehl endet still mit 0 und ohne JSON
    private func projekteLesen() {
        guard !projekteLiest else { return }
        projekteLiest = true
        hook(["projekte", "--json"]) { lauf in
            self.projekteLiest = false
            let json = lauf.json
            let neu = json["projekte"] as? [[String: Any]]
            let fehler: String? = neu == nil
                ? (json.isEmpty && lauf.rc == 0 ? Texte.projekteKernZuAlt
                   : (json["fehler"] as? String ?? lauf.meldung)) : nil
            let weitere = json["weitere"] as? Int ?? 0
            let soloBis = (json["solo_bis"] as? NSNumber).map {
                Date(timeIntervalSince1970: $0.doubleValue) }
            let geaendert = fehler != self.projekteFehler || weitere != self.projekteWeitere
                || soloBis != self.projekteSoloBis
                || Menue.projekteSchluessel(neu) != Menue.projekteSchluessel(self.projekte)
            guard geaendert else { return }
            self.projekte = neu ?? self.projekte
            self.projekteFehler = fehler
            self.projekteWeitere = weitere
            self.projekteSoloBis = soloBis
            self.projekteFuellen()
        }
    }

    /// Alles, was die Einträge zeigen; ändert sich etwas davon, füllt projekteLesen neu
    private static func projekteSchluessel(_ liste: [[String: Any]]?) -> [String]? {
        liste?.map { e in
            [e["name"], e["stumm_bis"], e["zuletzt"], e["solo"], e["still"]]
                .map { "\($0 ?? "")" }.joined(separator: "|")
        }
    }

    /// Ob das Projekt im Solo steht (Feld solo von projekte --json)
    private static func imSolo(_ e: [String: Any]) -> Bool {
        e["solo"] as? Bool == true
    }

    /// Frist eines Projekts aus dem JSON; nil, wenn es klingt
    private static func stummBis(_ e: [String: Any]) -> Date? {
        (e["stumm_bis"] as? NSNumber).map { Date(timeIntervalSince1970: $0.doubleValue) }
    }

    /// Zeit der jüngsten Antwort eines Projekts aus dem JSON; nil ohne
    private static func zuletzt(_ e: [String: Any]) -> Date? {
        (e["zuletzt"] as? NSNumber).map { Date(timeIntervalSince1970: $0.doubleValue) }
    }

    /// Dauer, für die ein Klick auf ein Projekt stumm schaltet (Kopf des Menüs)
    private var projektDauer: Int {
        let gewaehlt = UserDefaults.standard.integer(forKey: Kennung.projektDauer)
        return Kennung.stummMinuten.contains(gewaehlt) ? gewaehlt : Kennung.projektDauerStandard
    }

    /// Name links, rechts in derselben Zeile bis wann stumm oder wann zuletzt gesprochen, über
    /// einen rechtsbündigen Tabulator. Keine Farbe, wie im Verlauf
    private static func projektTitel(_ name: String, _ spalte: String) -> NSAttributedString {
        let absatz = NSMutableParagraphStyle()
        absatz.tabStops = [NSTextTab(textAlignment: .right, location: Kennung.projektSpalte)]
        let schrift = NSFont.menuFont(ofSize: 0)
        let titel = NSMutableAttributedString(string: name, attributes: [
            .font: schrift, .paragraphStyle: absatz])
        if !spalte.isEmpty {
            titel.append(NSAttributedString(string: "\t\(spalte)", attributes: [
                .font: NSFont.menuFont(ofSize: schrift.pointSize - 1), .paragraphStyle: absatz]))
        }
        return titel
    }

    /// Kopf mit der Dauer, darunter je Projekt ein Eintrag: Ein Klick schaltet es für diese
    /// Dauer stumm oder wieder laut. Häkchen heißt stumm. Mit ⌥ wird jeder Eintrag zu Solo
    /// (Alternative direkt dahinter); welches Projekt im Solo steht oder wegen Solo schweigt,
    /// sagt die rechte Spalte, in beiden Einträgen gleich. Gilt Solo, steht „Solo beenden“
    /// ganz oben. Nie leer: Ein leeres Untermenü schließt sich sofort
    private func projekteFuellen() {
        projekteMenue.removeAllItems()
        func grau(_ titel: String, _ tipp: String? = nil) {
            let e = NSMenuItem(title: titel, action: nil, keyEquivalent: "")
            e.toolTip = tipp
            projekteMenue.addItem(e)
        }
        let liste = projekte ?? []
        let stumme = liste.filter { Menue.stummBis($0) != nil }.count
        let soloBis = projekteSoloBis.flatMap { $0 > Date() ? $0 : nil }
        projekteEintrag.title = Texte.projekteTitel(stumm: stumme, soloBis: soloBis)
        let dauer = projektDauer
        if soloBis != nil {
            projekteMenue.addItem(eintrag(Texte.soloBeenden, #selector(soloBeenden)))
            projekteMenue.addItem(.separator())
        }
        grau(Texte.projekteHinweis, Texte.projekteHinweisTipp)
        let dauerMenue = NSMenu()
        for minuten in Kennung.stummMinuten {
            let e = eintrag(Texte.stummDauer(minuten), #selector(projektDauerGewaehlt(_:)))
            e.representedObject = minuten
            e.state = minuten == dauer ? .on : .off
            dauerMenue.addItem(e)
        }
        let dauerEintrag = NSMenuItem(title: Texte.projekteDauer(dauer), action: nil,
                                      keyEquivalent: "")
        dauerEintrag.submenu = dauerMenue
        projekteMenue.addItem(dauerEintrag)
        projekteMenue.addItem(.separator())
        if let projekteFehler { grau(Texte.projekteNichtLesbar, projekteFehler) }
        if projekte == nil && projekteFehler == nil { grau(Texte.verlaufLaedt) }
        if projekte != nil && liste.isEmpty && projekteFehler == nil { grau(Texte.projekteLeer) }
        let jetzt = Date()
        for e in liste {
            guard let name = e["name"] as? String, !name.isEmpty else { continue }
            let bis = Menue.stummBis(e)
            let solo = Menue.imSolo(e)
            let zuletzt = Menue.zuletzt(e).map {
                Texte.projektZuletzt(vor: jetzt.timeIntervalSince($0)) } ?? ""
            let spalte: String
            if let bis {
                spalte = Texte.projektBis(bis)
            } else if e["still"] as? String == Kennung.stillSolo {
                // Schweigt wegen Solo; wann es zuletzt sprach, zeigt, wer vielleicht wartet
                spalte = Texte.projektStill(zuletzt)
            } else if !sprechendesProjekt.isEmpty
                        && name.caseInsensitiveCompare(sprechendesProjekt) == .orderedSame {
                spalte = Texte.projektSpricht
            } else if solo {
                spalte = Texte.projektSolo
            } else {
                spalte = zuletzt
            }
            let item = eintrag(name, #selector(projektUmschalten(_:)))
            item.attributedTitle = Menue.projektTitel(name, spalte)
            item.state = bis == nil ? .off : .on
            item.representedObject = ["name": name, "stumm": bis != nil] as [String: Any]
            item.toolTip = bis == nil ? Texte.projektTippStumm(dauer) : Texte.projektTippLaut
            projekteMenue.addItem(item)
            // Alternative direkt dahinter, sichtbar, solange ⌥ gedrückt ist; dieselbe Spalte
            // und dasselbe Häkchen, damit ⌥ nichts anderes über den Zustand sagt
            let titel = Texte.soloEintrag(name, aus: solo)
            let alternative = eintrag(titel, #selector(projektSoloUmschalten(_:)))
            alternative.attributedTitle = Menue.projektTitel(titel, spalte)
            alternative.state = item.state
            alternative.isAlternate = true
            alternative.keyEquivalentModifierMask = .option
            alternative.representedObject = ["name": name, "solo": solo] as [String: Any]
            alternative.toolTip = solo ? Texte.soloTippAus
                : Texte.soloTippDazu(dauer, laeuft: soloBis != nil)
            projekteMenue.addItem(alternative)
        }
        if projekteWeitere > 0 { grau(Texte.projekteWeitere(projekteWeitere)) }
        if stumme > 0 {
            projekteMenue.addItem(.separator())
            projekteMenue.addItem(eintrag(Texte.alleWiederLaut, #selector(alleProjekteLaut)))
        }
    }

    @objc private func projektDauerGewaehlt(_ sender: NSMenuItem) {
        guard let minuten = sender.representedObject as? Int else { return }
        UserDefaults.standard.set(minuten, forKey: Kennung.projektDauer)
        projekteFuellen()
    }

    /// Stumm für die gewählte Dauer oder wieder laut, je nach Häkchen
    @objc private func projektUmschalten(_ sender: NSMenuItem) {
        guard let wahl = sender.representedObject as? [String: Any],
              let name = wahl["name"] as? String else { return }
        let argumente = wahl["stumm"] as? Bool == true ? ["projekt-laut", name]
            : ["projekt-stumm", name, "\(projektDauer)\(Kennung.stummEinheit)"]
        hook(argumente) { lauf in self.projektGeschaltet(lauf) }
    }

    @objc private func alleProjekteLaut() {
        hook(["projekt-laut", "--alle"]) { lauf in self.projektGeschaltet(lauf) }
    }

    /// Mit ⌥: ins Solo oder heraus. Gilt Solo schon, ohne Dauer, damit die gemeinsame Frist
    /// bleibt; sonst mit der Dauer oben im Menü
    @objc private func projektSoloUmschalten(_ sender: NSMenuItem) {
        guard let wahl = sender.representedObject as? [String: Any],
              let name = wahl["name"] as? String else { return }
        let laeuft = projekteSoloBis.map { $0 > Date() } ?? false
        let argumente = wahl["solo"] as? Bool == true ? ["projekt-solo-aus", name]
            : laeuft ? ["projekt-solo", name]
            : ["projekt-solo", name, "\(projektDauer)\(Kennung.stummEinheit)"]
        hook(argumente) { lauf in self.projektGeschaltet(lauf) }
    }

    @objc private func soloBeenden() {
        hook(["projekt-solo-aus", "--alle"]) { lauf in self.projektGeschaltet(lauf) }
    }

    /// Ein neuer Kern sagt immer einen Satz; ein Kern ohne die Befehle endet still mit 0
    private func projektGeschaltet(_ lauf: Lauf) {
        if lauf.rc != 0 {
            melden(Texte.fehlerTitel, lauf.meldung)
        } else if lauf.aus.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
            melden(Texte.fehlerTitel, Texte.projekteKernZuAlt)
        }
        projekteLesen()
    }

    @objc private func verlaufGanz(_ sender: NSMenuItem) {
        guard let kennung = sender.representedObject as? String else { return }
        hook(["nochmal", "--ganz", "--kennung", kennung])
    }

    @objc private func verlaufSpielen(_ sender: NSMenuItem) {
        guard let kennung = sender.representedObject as? String else { return }
        hook(["nochmal", "--kennung", kennung])
    }

    /// Ein Kern mit nachhoeren, aber ohne diese Option endet mit 2, einer ganz ohne still mit 0
    @objc private func verlaufAbSpielen(_ sender: NSMenuItem) {
        guard let kennung = sender.representedObject as? String else { return }
        hook(["nachhoeren", "--ab-kennung", kennung]) { lauf in
            if lauf.rc == 2 || (lauf.rc == 0 && lauf.aus.trimmingCharacters(
                in: .whitespacesAndNewlines).isEmpty) {
                self.melden(Texte.fehlerTitel, Texte.verlaufAbKernZuAlt)
            } else if lauf.rc != 0 {
                self.melden(Texte.fehlerTitel, lauf.meldung)
            }
        }
    }

    @objc private func verlaufLoeschen() {
        let alarm = NSAlert()
        alarm.messageText = Texte.verlaufLoeschenTitel
        alarm.informativeText = Texte.verlaufLoeschenText
        alarm.addButton(withTitle: Texte.loeschen)
        alarm.addButton(withTitle: Texte.abbrechen)
        NSApp.activate(ignoringOtherApps: true)
        guard alarm.runModal() == .alertFirstButtonReturn else { return }
        hook(["verlauf", "--loeschen", "--json"]) { lauf in
            // Erfolg nur mit geloescht: Ein Kern ohne Verlauf endete sonst still mit 0
            guard lauf.json["geloescht"] != nil else {
                return self.melden(Texte.fehlerTitel,
                                   lauf.json.isEmpty && lauf.rc == 0 ? Texte.verlaufOhneAntwort
                                                                     : lauf.meldung)
            }
            self.verlauf = []
            self.verlaufWeitere = 0
            self.verlaufFehler = nil
            self.verlaufFuellen()
        }
    }

    /// Geltende Stimme und geltendes Tempo im Titel; ohne gelesene Einstellungen nur der Name,
    /// statt still den Standard zu zeigen
    private func werteInTitel() {
        guard tempoBekannt else {
            stimmenEintrag.title = Texte.stimme
            tempoEintrag.title = Texte.tempo
            return
        }
        stimmenEintrag.title = Texte.mitWert(Texte.stimme, stimme)
        let wert: String
        if tempoUngueltig {
            wert = Texte.ungueltig
        } else if let zahl = Double(tempo ?? Kennung.probeTempo) {
            wert = Texte.tempoZahl(zahl)
        } else {
            wert = tempo ?? ""
        }
        tempoEintrag.title = Texte.mitWert(Texte.tempo, wert)
    }

    private static func gleich(_ a: Double, _ b: Double) -> Bool { abs(a - b) < 0.001 }
    private static let standardTempo = Double(Kennung.probeTempo) ?? 1.0

    /// Neun Werte aus Kennung.tempoWerte; ein Wert außerhalb der Liste als eigener Eintrag
    /// darunter, nicht anklickbar (ohne action schaltet NSMenu ihn aus)
    private func tempoMenueFuellen() {
        tempoMenue.removeAllItems()
        // nil: nicht gesetzt, also der Standard; gesetzt, aber keine Zahl: kein Eintrag passt
        let geltend: Double? = tempo.map { Double($0) } ?? Menue.standardTempo
        var getroffen = false
        for text in Kennung.tempoWerte {
            let wert = Double(text) ?? 0
            let standard = Menue.gleich(wert, Menue.standardTempo)
            let e = eintrag(Texte.tempoEintrag(wert, standard: standard),
                            #selector(tempoWaehlen(_:)))
            e.representedObject = text
            let trifft = geltend.map { Menue.gleich($0, wert) } ?? false
            let an = tempoBekannt && !tempoUngueltig && trifft
            e.state = an ? .on : .off
            getroffen = getroffen || an
            tempoMenue.addItem(e)
        }
        if tempoBekannt, let tempo, tempoUngueltig || !getroffen {
            tempoMenue.addItem(.separator())
            let titel = tempoUngueltig ? Texte.tempoUngueltig(tempo) : Texte.tempoVonHand(tempo)
            let e = NSMenuItem(title: titel, action: nil, keyEquivalent: "")
            e.state = tempoUngueltig ? .off : .on
            tempoMenue.addItem(e)
        }
    }

    private func statuszeileSetzen(_ status: [String: Any]?) {
        // Ein älterer Kern meldet kein Projekt; dann bleibt es bei „Dienst spricht“
        let projekt = status?["ok"] as? Bool == true ? status?["projekt"] as? String ?? "" : ""
        if projekt != sprechendesProjekt {
            sprechendesProjekt = projekt
            projekteFuellen()
        }
        guard let status, status["ok"] as? Bool == true else {
            statuszeile.title = hookStand?.grund == nil ? Texte.dienstAus : Texte.hooksUnbekannt
            statuszeile.toolTip = hookStand?.grund
            return
        }
        var lage: String
        switch (status["zustand"] as? String, status["spricht"] as? Bool) {
        case ("bereit", true):
            lage = projekt.isEmpty ? Texte.dienstSpricht : Texte.dienstSprichtProjekt(projekt)
        case ("bereit", _): lage = Texte.dienstBereit
        case ("lädt", _): lage = Texte.dienstLaedt
        default: lage = Texte.dienstFehler
        }
        // Lädt, scheitert oder pausiert der Dienst, geht das vor; der Grund steht dann im Tooltip
        var hilfe = hookStand?.grund ?? ""
        if !hilfe.isEmpty && status["zustand"] as? String == "bereit" { lage = Texte.hooksUnbekannt }
        // In der Pause bei belegtem Mikrofon nennt der Dienst die Programme; ein älterer Kern
        // kennt das Feld nicht
        if let mikrofon = status["mikrofon"] as? [String: Any],
           let belegt = mikrofon["belegt"] as? [String], !belegt.isEmpty {
            lage = Texte.dienstAngehalten(belegt)
        }
        // Nur mit Kopfhörer, und keiner ist da: Das sieht sonst aus wie ein Defekt
        if let kopfhoerer = status["kopfhoerer"] as? [String: Any],
           kopfhoerer["an"] as? Bool == true, kopfhoerer["da"] as? Bool == false {
            lage = Texte.kopfhoererFehlt
        }
        // Die Pause von Hand geht vor: Nur sie beendet der Nutzer selbst
        if let pause = status["pause"] as? [String: Any] {
            lage = Texte.dienstPausiert(warten: pause["warten"] as? Int ?? 0,
                                        rueckfragen: pause["rueckfragen"] as? Int ?? 0)
        }
        // Gestörte oder hängende Tonausgabe geht vor: Jede Antwort, die hier spielen soll, bleibt
        // still. Ein älterer Kern kennt das Feld nicht
        if let ausgabe = status["ausgabe"] as? [String: Any],
           ausgabe["gestoert"] as? Bool == true || ausgabe["haengt"] as? Bool == true {
            let seit = (ausgabe["seit_ms"] as? Double)
                .map { Date(timeIntervalSince1970: $0 / 1000) }
            lage = Texte.ausgabeGestoert(seit)
            hilfe = Texte.ausgabeGestoertHilfe
        }
        // Hängt coreaudiod selbst, hilft „Dienst beenden“ nicht
        if (status["core_audio"] as? [String: Any])?["haengt"] as? Bool == true {
            lage = Texte.coreAudioStatus
            hilfe = Texte.coreAudioStatusHilfe
        }
        let version = status["version"] as? String ?? ""
        let ausApp = (status["kern"] as? String ?? "").contains(".app/Contents/Resources/")
        // Sichtbar nur der Zustand; Stand und Herkunft des Kerns für die Fehlersuche im Tooltip
        statuszeile.title = lage
        kernStand = [version, ausApp ? Texte.ausDerApp : Texte.ausDemKlon]
            .filter { !$0.isEmpty }.joined(separator: " · ")
        statuszeile.toolTip = [hilfe, kernStand].filter { !$0.isEmpty }.joined(separator: "\n")
    }

    /// Welcher Kern spricht: der, auf den die Hooks zeigen (pruefen --json, hooks_kern), sonst
    /// das Bundle. Dazu Stimme und Tempo aus den Zeilen von pruefen. Lässt sich das nicht
    /// feststellen, bleibt alles, wie es war: Sonst spräche die App still mit einem anderen Kern
    /// und der Standardstimme
    private func kernBestimmen(fertig: @escaping () -> Void = {}) {
        let bundle = Kern.bundle
        let start = lesung
        Aufruf.starten(bundle.prozess(bundle.hookSkript, ["pruefen", "--json"])) { lauf in
            let stand = HookStand(lauf)
            self.hookStand = stand
            self.kern = stand.kern(bisher: self.kern)
            // Nach einer Wahl im Menü zeigt dieses Ergebnis einen alten Stand
            if self.lesung == start && stand.einstellungenGelten(lauf.json, gelesen: self.tempoBekannt) {
                self.einstellungenLesen(lauf.json)
            }
            self.auswahlTeilen()
            fertig()
        }
    }

    /// Kern, Stimme und Tempo für die Aktionen der Kurzbefehle-App
    private func auswahlTeilen() {
        AuswahlStand.geteilt.setzen(Auswahl(kern: kern, stimme: stimme, tempo: probeTempo))
    }

    /// Stimme und Tempo aus den Zeilen unter Variable; nur Zeilen der Stufe ok, Fehler zum Tempo
    /// stehen im Bereich Kennung.tempoBereich
    private func einstellungenLesen(_ json: [String: Any]) {
        stimme = Kennung.standardStimme
        tempo = nil
        tempoUngueltig = false
        guard let zeilen = json["zeilen"] as? [[String: Any]] else {
            tempoBekannt = false
            return
        }
        tempoBekannt = true
        for zeile in zeilen {
            let text = zeile["text"] as? String ?? ""
            let bereich = zeile["bereich"] as? String
            let stufe = zeile["stufe"] as? String
            if bereich == Kennung.tempoBereich, stufe == "fehler" {
                tempoUngueltig = true
            }
            guard bereich == "Variable", stufe == "ok" else { continue }
            if text.hasPrefix("SPRECHEN_STIMME=") {
                stimme = String(text.dropFirst("SPRECHEN_STIMME=".count))
            } else if text.hasPrefix("SPRECHEN_TEMPO=") {
                tempo = String(text.dropFirst("SPRECHEN_TEMPO=".count))
            }
        }
    }

    /// Ergebnis von einstellen --json: der Wert, der danach für den Stop-Hook gilt (nil: nicht
    /// gesetzt), und ob er der gewählte ist. Ein Kern vor v0.28.0 liefert kein gilt; dann gilt
    /// der gewählte Wert, wenn nichts überstimmt, sonst bleibt der bisherige
    static func eingestellt(_ json: [String: Any], gewaehlt: String?,
                            bisher: String?) -> (gilt: String?, wirkt: Bool) {
        let quellen = json["ueberstimmt"] as? [String] ?? []
        let gilt = json.keys.contains("gilt") ? json["gilt"] as? String
            : (quellen.isEmpty ? gewaehlt : bisher)
        return (gilt, gilt == gewaehlt)
    }

    // MARK: Einträge

    private func hook(_ argumente: [String], fertig: ((Lauf) -> Void)? = nil) {
        Aufruf.starten(kern.prozess(kern.hookSkript, argumente)) { lauf in
            if let fertig {
                fertig(lauf)
            } else if lauf.rc != 0 {
                self.melden(Texte.fehlerTitel, lauf.meldung)
            }
        }
    }

    @objc private func stummSchalten() { hook(["taste-stumm"]) }

    /// Stumm mit Frist ab jetzt, auch wenn es schon stumm ist. Ein Kern vor dieser Fassung
    /// verschluckt die Dauer und endet still mit 0; ein neuer sagt immer einen Satz
    @objc private func stummFuer(_ sender: NSMenuItem) {
        guard let minuten = sender.representedObject as? Int else { return }
        hook(["taste-stumm", "\(minuten)\(Kennung.stummEinheit)"]) { lauf in
            if lauf.rc != 0 {
                self.melden(Texte.fehlerTitel, lauf.meldung)
            } else if lauf.aus.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                self.melden(Texte.fehlerTitel, Texte.stummKernZuAlt)
            }
        }
    }

    /// Antworten ausreden lassen ein oder aus; das Häkchen liest menuWillOpen aus der Datei
    @objc private func ausredenSchalten() {
        hook(["ausreden", Zustand.ausredenAn() ? "aus" : "an", "--json"]) { lauf in
            if lauf.json["ausreden"] is Bool { return }
            self.melden(Texte.fehlerTitel, lauf.rc != 0 ? lauf.meldung : Texte.ausredenKernZuAlt)
        }
    }

    /// Pause bei belegtem Mikrofon ein oder aus; das Häkchen liest menuWillOpen aus der Datei.
    /// Ein Kern ohne den Befehl endet still mit 0 und ohne JSON, wie bei der Lautstärke
    @objc private func mikrofonSchalten() {
        hook(["mikrofon", Zustand.mikrofonAn() ? "aus" : "an", "--json"]) { lauf in
            if lauf.json["mikrofon"] is Bool { return }
            self.melden(Texte.fehlerTitel, lauf.rc != 0 ? lauf.meldung : Texte.mikrofonKernZuAlt)
        }
    }

    /// Nur mit Kopfhörer sprechen ein oder aus; das Häkchen liest menuWillOpen aus der Datei
    @objc private func kopfhoererSchalten() {
        kopfhoererRufen(Zustand.nurKopfhoererAn() ? "aus" : "an")
    }

    /// Das jetzige Ausgabegerät als Kopfhörer merken oder wieder vergessen
    @objc private func hoererGeraetSchalten() {
        kopfhoererRufen(hoererGeraetEintrag.state == .on ? "geraet-aus" : "geraet-an")
    }

    private func kopfhoererRufen(_ aktion: String) {
        hook(["kopfhoerer", aktion, "--json"]) { lauf in
            if lauf.json["kopfhoerer"] is Bool { return }
            self.melden(Texte.fehlerTitel,
                        lauf.rc != 0 ? lauf.meldung : Texte.kopfhoererKernZuAlt)
        }
    }

    /// Fragt nur bei eingeschaltetem Schalter, wohin der Ton jetzt ginge
    private func kopfhoererLesen() {
        guard Zustand.nurKopfhoererAn() else {
            hoererGeraetEintrag.isHidden = true
            return
        }
        hook(["kopfhoerer", "--json"]) { lauf in
            let json = lauf.json
            let bestaetigt = json["bestaetigt"] as? Bool == true
            let geraet = json["geraet"] as? String ?? ""
            self.hoererGeraetEintrag.title = Texte.kopfhoererGeraet(geraet)
            self.hoererGeraetEintrag.state = bestaetigt ? .on : .off
            self.hoererGeraetEintrag.isHidden = geraet.isEmpty
                || !(bestaetigt || json["da"] as? Bool == false)
        }
    }

    /// Vorrat fester Ansagen ein oder aus; das Häkchen liest menuWillOpen aus der Datei
    @objc private func vorratSchalten() {
        hook(["vorrat", Zustand.vorratAn() ? "aus" : "an", "--json"]) { lauf in
            if lauf.json["vorrat"] is Bool { return }
            self.melden(Texte.fehlerTitel, lauf.rc != 0 ? lauf.meldung : Texte.vorratKernZuAlt)
        }
    }

    @objc private func vorratLetzteNeu() { vorratLoeschen("letzte-neu") }

    @objc private func vorratAlleNeu() { vorratLoeschen("leeren") }

    /// Aufnahmen löschen; der Dienst vertont sie beim nächsten Vorkommen neu
    private func vorratLoeschen(_ aktion: String) {
        hook(["vorrat", aktion, "--json"]) { lauf in
            guard let anzahl = lauf.json["geloescht"] as? Int else {
                return self.melden(Texte.fehlerTitel,
                                   lauf.rc != 0 ? lauf.meldung : Texte.vorratKernZuAlt)
            }
            self.melden(Texte.vorratNeuTitel, Texte.vorratGeloescht(anzahl))
        }
    }

    /// Sprechmarke in Apps zeigen ein oder aus; das Häkchen liest menuWillOpen aus der Datei.
    /// Fehlt der Hook MessageDisplay, sagt die App, wie er dazukommt: Ohne ihn wirkt der Schalter
    /// nicht. Ein Kern ohne den Befehl endet still mit 0 und ohne JSON
    @objc private func markeSchalten() {
        hook(["marke", Zustand.markeAn() ? "aus" : "an", "--json"]) { lauf in
            guard let an = lauf.json["marke"] as? Bool else {
                self.melden(Texte.fehlerTitel, lauf.rc != 0 ? lauf.meldung : Texte.markeKernZuAlt)
                return
            }
            if an, lauf.json["eingetragen"] as? Bool == false {
                self.melden(Texte.marke, Texte.markeOhneHook)
            }
        }
    }

    /// Andere Töne dämpfen ein oder aus; danach startet oder beendet der Dämpfer die Wache. Ein
    /// Kern ohne den Befehl endet still mit 0 und ohne JSON
    @objc private func daempfenSchalten() {
        hook(["daempfen", Zustand.daempfenAn() ? "aus" : "an", "--json"]) { lauf in
            self.daempfer.abgleichen()
            self.daempfenAnzeigen()
            if lauf.json["daempfen"] is Bool { return }
            self.melden(Texte.fehlerTitel, lauf.rc != 0 ? lauf.meldung : Texte.daempfenKernZuAlt)
        }
    }

    /// Kurzbefehle für SoundSource einrichten: Der Kern erzeugt und signiert sie, Kurzbefehle
    /// zeigt den Import, danach ruft der Kern sie einmal auf. Das dauert, bis der Nutzer beide
    /// Importe bestätigt hat; solange ist der Eintrag gesperrt. Die Wache sieht die Kurzbefehle
    /// binnen KURZBEFEHLE_RUNDE (daempfen.py) und meldet sie, dann verschwindet der Eintrag
    @objc private func kurzbefehleEinrichten() {
        guard !kurzbefehleLaeuft else { return }
        meldenUndWarten(Texte.kurzbefehleTitel, Texte.kurzbefehleImport)
        kurzbefehleLaeuft = true
        daempfenAnzeigen()
        hook(["daempfen", "kurzbefehle", "--json"]) { lauf in
            self.kurzbefehleLaeuft = false
            self.daempfenAnzeigen()
            if lauf.json["kurzbefehle"] is Bool {
                self.melden(Texte.kurzbefehleTitel, lauf.meldung)
            } else {
                self.melden(Texte.fehlerTitel,
                            lauf.rc == 2 ? Texte.daempfenKernZuAlt : lauf.meldung)
            }
        }
    }

    /// coreaudiod auf Klick neu starten: erst die Warnung, dann der Passwortdialog von macOS. Ob
    /// es half, sagt danach der Dienst; die App meldet nur Abbruch und Fehler
    @objc private func coreAudioNeuStarten() {
        guard !coreAudioLaeuft else { return }
        let alarm = NSAlert()
        alarm.alertStyle = .warning
        alarm.messageText = Texte.coreAudioNeustartTitel
        alarm.informativeText = Texte.coreAudioNeustartText
        alarm.addButton(withTitle: Texte.neuStarten)
        alarm.addButton(withTitle: Texte.abbrechen)
        NSApp.activate(ignoringOtherApps: true)
        guard alarm.runModal() == .alertFirstButtonReturn else { return }
        // Während der Warnung kann es sich gelöst haben; dann kappte der Neustart nur den Ton
        zustand.lesen()
        guard zustand.coreAudioHaengt == true else { return }
        coreAudioLaeuft = true
        coreAudioAnzeigen()
        Aufruf.starten(CoreAudioNeustart.prozess()) { lauf in
            self.coreAudioLaeuft = false
            self.coreAudioAnzeigen()
            if lauf.rc == 0 { return }
            if CoreAudioNeustart.abgebrochen(lauf) {
                self.melden(Texte.coreAudioAbgebrochen, "")
            } else if lauf.fehler.contains("(\(CoreAudioNeustart.nichtGefunden))") {
                self.melden(Texte.fehlerTitel, Texte.coreAudioFehlt)
            } else {
                self.melden(Texte.fehlerTitel, "\(lauf.meldung)\n\n\(Texte.coreAudioVonHand)")
            }
        }
    }

    @objc private func mitteilungSchalten() {
        mitteilung.schalten { grund in
            self.coreAudioAnzeigen()
            if let grund { self.melden(Texte.coreAudioMelden, grund) }
        }
    }

    @objc private func daempfungGewaehlt(_ sender: NSSlider) {
        daempfungSchreiben(sender.integerValue)
    }

    /// Wie lautstaerkeSchreiben: höchstens ein Aufruf zugleich, der letzte Wert wartet. Die Wache
    /// liest die Datei je Runde, ein neuer Wert gilt also binnen 0,2 s, auch beim Sprechen
    private func daempfungSchreiben(_ wert: Int) {
        guard !daempfungLaeuft else {
            daempfungOffen = wert
            return
        }
        daempfungLaeuft = true
        hook(["daempfung", String(wert), "--json"]) { lauf in
            self.daempfungLaeuft = false
            if let offen = self.daempfungOffen {
                self.daempfungOffen = nil
                return self.daempfungSchreiben(offen)
            }
            if lauf.json["daempfung"] is Int { return }
            self.daempfungRegler.integerValue = Zustand.daempfungLesen()
            self.item.menu?.cancelTracking()
            let text = lauf.rc != 0 ? lauf.meldung : Texte.daempfenKernZuAlt
            DispatchQueue.main.async { self.melden(Texte.fehlerTitel, text) }
        }
    }

    @objc private func lautstaerkeGewaehlt(_ sender: NSSlider) {
        lautstaerkeSchreiben(sender.integerValue)
    }

    /// Schreibt die Lautstärke über den Kern; der Dienst übernimmt sie beim Abspielen binnen
    /// rund 0,3 s. Ein Kern ohne den Befehl endet still mit 0 und ohne JSON (argparse in main
    /// des Hook-Skripts); dann meldet die App das und stellt den Regler auf den gelesenen Wert
    private func lautstaerkeSchreiben(_ wert: Int) {
        guard !lautstaerkeLaeuft else {
            lautstaerkeOffen = wert
            return
        }
        lautstaerkeLaeuft = true
        hook(["lautstaerke", String(wert), "--json"]) { lauf in
            self.lautstaerkeLaeuft = false
            if let offen = self.lautstaerkeOffen {
                self.lautstaerkeOffen = nil
                return self.lautstaerkeSchreiben(offen)
            }
            if lauf.json["lautstaerke"] is Int { return }
            self.lautstaerkeRegler.integerValue = Zustand.lautstaerkeLesen()
            // Das Menü bleibt beim Regler offen; der Hinweis kommt erst, wenn es zu ist
            self.item.menu?.cancelTracking()
            let text = lauf.rc != 0 ? lauf.meldung : Texte.lautstaerkeKernZuAlt
            DispatchQueue.main.async { self.melden(Texte.fehlerTitel, text) }
        }
    }

    /// Ein neuer Kern sagt immer einen Satz; ein Kern ohne den Befehl endet still mit 0
    @objc private func pauseUmschalten() {
        hook(["taste-pause"]) { lauf in
            if lauf.rc != 0 {
                self.melden(Texte.fehlerTitel, lauf.meldung)
            } else if lauf.aus.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                self.melden(Texte.fehlerTitel, Texte.pauseKernZuAlt)
            }
        }
    }

    @objc private func stopp() { hook(["taste-stopp"]) }
    @objc private func nochmal() { hook(["nochmal"]) }

    @objc private func tastenkuerzelZeigen() { tastenkuerzelFenster.zeigen() }

    /// Ein Kürzel tut dasselbe wie der Eintrag im Menü
    private func kuerzelGedrueckt(_ befehl: KuerzelBefehl) {
        Beenden.benutzt = true
        switch befehl {
        case .stopp: stopp()
        case .pause: pauseUmschalten()
        case .nochmal: nochmal()
        case .stumm: stummSchalten()
        }
    }

    @objc private func stimmeWaehlen(_ sender: NSMenuItem) {
        let name = sender.title
        lesung += 1
        hook(["einstellen", "SPRECHEN_STIMME=\(name)", "--json"]) { lauf in
            guard lauf.rc == 0 else { return self.melden(Texte.fehlerTitel, lauf.meldung) }
            let json = lauf.json
            let (gilt, wirkt) = Menue.eingestellt(json, gewaehlt: name, bisher: self.stimme)
            self.stimme = gilt ?? Kennung.standardStimme
            self.auswahlTeilen()
            let quellen = json["ueberstimmt"] as? [String] ?? []
            if !wirkt && !quellen.isEmpty {
                self.melden(Texte.ueberstimmt, Texte.ueberstimmtText(Texte.dieStimme, quellen))
            }
        }
    }

    /// Der Standard entfernt die Zeile, damit das Gerät einer späteren Änderung des Standards
    /// folgt. Gilt das neue Tempo, spielt die Probe: Wer ein Tempo wählt, will es hören
    @objc private func tempoWaehlen(_ sender: NSMenuItem) {
        guard let text = sender.representedObject as? String else { return }
        let standard = Double(text).map { Menue.gleich($0, Menue.standardTempo) } ?? false
        if standard && tempoBekannt && tempo == nil { return }  // gilt schon
        let gewaehlt: String? = standard ? nil : text
        lesung += 1
        hook(["einstellen", "SPRECHEN_TEMPO=\(gewaehlt ?? "")", "--json"]) { lauf in
            guard lauf.rc == 0 else { return self.melden(Texte.fehlerTitel, lauf.meldung) }
            let json = lauf.json
            let (gilt, wirkt) = Menue.eingestellt(json, gewaehlt: gewaehlt, bisher: self.tempo)
            self.tempo = gilt
            if wirkt {
                self.tempoBekannt = true
                self.tempoUngueltig = false
                self.auswahlTeilen()
                self.probe()
                return
            }
            self.auswahlTeilen()
            let quellen = json["ueberstimmt"] as? [String] ?? []
            if !quellen.isEmpty {
                self.melden(Texte.ueberstimmt, gewaehlt == nil
                    ? Texte.ueberstimmtEntferntText(Texte.dasTempo, quellen)
                    : Texte.ueberstimmtText(Texte.dasTempo, quellen))
            }
        }
    }

    /// Tempo der Probe: das geltende, solange es gelesen und gültig ist
    private var probeTempo: String {
        guard tempoBekannt, !tempoUngueltig, let tempo else { return Kennung.probeTempo }
        return tempo
    }

    @objc private func probe() {
        Aufruf.starten(kern.sprechen(["-v", stimme, "-t", probeTempo,
                                      "--lauter", Kennung.probeLauter, Texte.probeSatz])) { lauf in
            if lauf.rc != 0 { self.melden(Texte.fehlerTitel, lauf.meldung) }
        }
    }

    @objc private func einrichten() {
        UserDefaults.standard.set(true, forKey: Kennung.einrichtungGezeigt)
        einrichtung.zeigen { [weak self] in self?.kernBestimmen() }
    }

    @objc private func pruefen() {
        hook(["pruefen", "--json"]) { lauf in
            let json = lauf.json
            let zeilen = (json["zeilen"] as? [[String: Any]] ?? []).map { z -> String in
                let vorsatz = ["fehler": "FEHLER: ", "hinweis": "Hinweis: "][z["stufe"] as? String ?? ""]
                return "\(z["bereich"] ?? ""): \(vorsatz ?? "")\(z["text"] ?? "")"
            }
            // Ohne das Feld lief die Prüfung nicht, etwa weil der eingetragene Klon fort ist
            guard let probleme = json["probleme"] as? Int else {
                return self.melden(Texte.fehlerTitel, lauf.meldung)
            }
            self.melden(Texte.pruefenTitel,
                        ([probleme == 0 ? Texte.pruefenAllesDa : Texte.pruefenProbleme(probleme)]
                         + zeilen).joined(separator: "\n"))
        }
    }

    @objc private func entfernen() {
        let bundle = Kern.bundle
        Aufruf.starten(bundle.prozess(bundle.hookSkript, ["austragen", "--json"])) { lauf in
            let json = lauf.json
            guard lauf.rc == 0 else {
                let konflikte = json["konflikte"] as? [String] ?? []
                return self.melden(Texte.fehlerTitel, konflikte.isEmpty
                    ? lauf.meldung : konflikte.joined(separator: "\n"))
            }
            guard json["aenderung"] as? Bool == true else {
                return self.melden(Texte.entfernenTitel, Texte.entfernenNichts)
            }
            let pruefwert = json["pruefwert"] as? String ?? ""
            Dialog.oeffnen { self.entfernenFragen(pruefwert) }
        }
    }

    private func entfernenFragen(_ pruefwert: String) {
        let bundle = Kern.bundle
        let alarm = NSAlert()
        alarm.messageText = Texte.entfernenTitel
        alarm.informativeText = Texte.entfernenText
        alarm.addButton(withTitle: Texte.entfernen.replacingOccurrences(of: " …", with: ""))
        alarm.addButton(withTitle: Texte.abbrechen)
        NSApp.activate(ignoringOtherApps: true)
        guard alarm.runModal() == .alertFirstButtonReturn else { return }
        Aufruf.starten(bundle.prozess(bundle.hookSkript,
                                      ["austragen", "--anwenden", pruefwert, "--json"])) { lauf in
            self.melden(lauf.rc == 0 ? Texte.entfernt : Texte.fehlerTitel,
                        lauf.rc == 0 ? "" : lauf.meldung)
            self.kernBestimmen()
        }
    }

    @objc private func dienstBeenden() {
        Aufruf.starten(kern.sprechen(["--beenden"])) { _ in self.zustand.lesen() }
    }

    @objc private func anmeldungSchalten() {
        do {
            if SMAppService.mainApp.status == .enabled {
                try SMAppService.mainApp.unregister()
            } else {
                try SMAppService.mainApp.register()
            }
        } catch {
            melden(Texte.fehlerTitel, error.localizedDescription)
        }
    }

    @objc private func protokoll() {
        let datei = Kennung.protokoll
        let ziel = FileManager.default.fileExists(atPath: datei.path)
            ? datei : datei.deletingLastPathComponent()
        NSWorkspace.shared.open(ziel)
    }

    private var version: String {
        Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? ""
    }

    @objc private func ueber() {
        let alarm = NSAlert()
        alarm.messageText = "Stimmwerk \(version)"
        alarm.informativeText = kernStand.isEmpty ? Texte.ueberText
            : "\(Texte.ueberText)\n\n\(Texte.dienstStand(kernStand))"
        alarm.addButton(withTitle: Texte.ok)
        alarm.addButton(withTitle: Texte.quelltext)
        NSApp.activate(ignoringOtherApps: true)
        if alarm.runModal() == .alertSecondButtonReturn {
            NSWorkspace.shared.open(URL(string: "\(Kennung.repo)/tree/v\(version)")!)
        }
    }

    /// Auf Klick einmal die GitHub-API; sonst ruft die App nichts im Netz auf
    @objc private func updates() {
        var anfrage = URLRequest(url: URL(string: Kennung.neuesteRelease)!)
        anfrage.setValue("application/vnd.github+json", forHTTPHeaderField: "Accept")
        anfrage.timeoutInterval = 15
        URLSession.shared.dataTask(with: anfrage) { daten, _, _ in
            let json = daten.flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: Any] }
            DispatchQueue.main.async { self.updateMelden(json) }
        }.resume()
    }

    private func updateMelden(_ json: [String: Any]?) {
        guard let tag = json?["tag_name"] as? String, let seite = json?["html_url"] as? String else {
            return melden(Texte.fehlerTitel, Texte.updatesFehler)
        }
        let neu = String(tag.dropFirst(tag.hasPrefix("v") ? 1 : 0))
        guard neu.compare(version, options: .numeric) == .orderedDescending else {
            return melden(Texte.aktuell, "")
        }
        Dialog.oeffnen { self.updateZeigen(neu, seite) }
    }

    private func updateZeigen(_ neu: String, _ seite: String) {
        let brew = FileManager.default.fileExists(atPath: Kennung.caskOrdner)
        let alarm = NSAlert()
        alarm.messageText = Texte.neuer(neu)
        alarm.informativeText = brew ? "\(Texte.neuerBrew)\n\(Kennung.brewUpgrade)" : Texte.neuerLaden
        alarm.addButton(withTitle: Texte.ok)
        alarm.addButton(withTitle: Texte.zurRelease)
        NSApp.activate(ignoringOtherApps: true)
        if alarm.runModal() == .alertSecondButtonReturn {
            NSWorkspace.shared.open(URL(string: seite)!)
        }
    }

    @objc private func beenden() { NSApp.terminate(nil) }

    /// Dieselbe Meldung kommt nur einmal, solange sie offen ist: Ein Kürzel lässt sich mehrmals
    /// drücken, während sie wartet. Verschiedene Meldungen folgen aufeinander
    private func melden(_ titel: String, _ text: String) {
        guard offeneMeldungen.insert(titel + text).inserted else { return }
        Dialog.oeffnen {
            self.meldenUndWarten(titel, text)
            self.offeneMeldungen.remove(titel + text)
        }
    }

    /// Kehrt erst zurück, wenn die Meldung geschlossen ist
    private func meldenUndWarten(_ titel: String, _ text: String) {
        let alarm = NSAlert()
        alarm.messageText = titel
        alarm.informativeText = text
        alarm.addButton(withTitle: Texte.ok)
        NSApp.activate(ignoringOtherApps: true)
        alarm.runModal()
    }
}
