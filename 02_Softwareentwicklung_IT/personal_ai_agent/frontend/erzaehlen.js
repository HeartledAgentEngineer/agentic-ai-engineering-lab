/**
 * Erzähl-Diashow (Auftrag E8a, 28.09.2026)
 * -----------------------------------------
 * Sebastian wählt ein Ereignis und sieht zuerst ALLE Bilder als Raster
 * (Übersicht, 06.10.2026) — dort erzählt er zur ganzen Gruppe. Antippen
 * öffnet ein Bild einzeln (Diashow mit ◀ ▶), dort erzählt er zu diesem Bild;
 * „← Alle Bilder" führt zurück. Tippen oder Mikrofon. Eine Geschichte hängt
 * am Ereignis, in der Einzelansicht zusätzlich am Bild (Backend:
 * app/services/erzaehl_service.py, app/router/erzaehlen.py, Präfix
 * /api/erzaehlen). Übersicht und Einzelbild zeigen, wer erkannt wurde
 * (Gesichter-Zuordnung + bestätigte Namen, /ereignisse/{kennung}/personen);
 * 🔊 liest es auf Tipp vor.
 *
 * Bewusst eine EIGENE Datei (kein Umbau von app.js — Quiz-Code, riskant).
 * app.js patcht window.fetch bereits global mit dem API-Key (Skript-
 * Reihenfolge in index.html: app.js VOR erzaehlen.js) — alle fetch-Aufrufe
 * hier profitieren automatisch davon.
 *
 * Bilder werden NUR kurzlebig gezeigt: fetch -> Blob -> Objekt-URL (wie die
 * Galerie in app.js), die Objekt-URL wird beim Bildwechsel und beim
 * Schließen wieder freigegeben (kein Speicherwachstum).
 *
 * Mikrofon: dieselbe Aufnahme-/Transkriptionsweise wie app.js — bewusst OHNE
 * MediaRecorder (WebM/Opus -> HTTP 400 beim Transkriptions-Anbieter):
 * AudioWorklet (pcm-recorder.js) -> PCM -> WAV -> POST /api/sprache/transkript.
 */

// =========================================================================
// Reine Funktionen (ohne DOM) — von frontend/tests/test_erzaehlen.js geprüft.
// =========================================================================

/** Normalisiert einen Text für den Sprachbefehl-Vergleich: klein, getrimmt,
 *  Satzzeichen am Rand weg. Ohne DOM, ohne Netz. */
function _erzaehlNormalisieren(text) {
    if (typeof text !== 'string') return '';
    return text.trim().toLowerCase().replace(/[.!?,;:]+$/g, '').trim();
}

/** REINE Funktion: Erkennt einen Sprachbefehl im (bereits transkribierten)
 *  Text. Nur ein EXAKTES Treffen auf eines der festen Worte zählt — sonst
 *  ist es normaler Diktat-Text, kein Befehl.
 *  @returns {'weiter'|'zurueck'|'speichern'|null} */
function erzaehlSprachbefehl(text) {
    const t = _erzaehlNormalisieren(text);
    if (!t) return null;
    if (t === 'weiter' || t === 'nächstes' || t === 'naechstes') return 'weiter';
    if (t === 'zurück' || t === 'zurueck' || t === 'vorheriges') return 'zurueck';
    if (t === 'speichern') return 'speichern';
    return null;
}

/** REINE Funktion: Titel eines Ereignisses — ``event``, sonst ``thema``,
 *  sonst „Ohne Titel" (derselbe Rückfall wie im Backend-Dienst). Nimmt auch
 *  ein bereits vom Backend geliefertes ``titel``-Feld direkt an, falls
 *  vorhanden. */
function erzaehlTitel(ereignis) {
    if (!ereignis || typeof ereignis !== 'object') return 'Ohne Titel';
    if (typeof ereignis.titel === 'string' && ereignis.titel.trim()) return ereignis.titel.trim();
    if (typeof ereignis.event === 'string' && ereignis.event.trim()) return ereignis.event.trim();
    if (typeof ereignis.thema === 'string' && ereignis.thema.trim()) return ereignis.thema.trim();
    return 'Ohne Titel';
}

/** REINE Funktion: Zustand der Ereignis-Liste beim Blättern. ``gesamt`` kommt
 *  vom Server (alle passenden Ereignisse), ``geladen`` ist die Zahl der schon
 *  in der Liste stehenden Zeilen. Ergebnis sagt, ob ein „weitere laden"-Knopf
 *  nötig ist, wie viele Zeilen der nächste Ruf holt und was im Hinweis steht.
 *  Ohne das Blättern zeigte die Liste nur die ersten 200 von über 2.000
 *  Ereignissen (Sebastian: „komme nicht auf die anderen 1.800 Anlässe"). */
function erzaehlSeite(gesamt, geladen, seitenGroesse) {
    const g = Math.max(0, Number(gesamt) || 0);
    const gl = Math.max(0, Math.min(Number(geladen) || 0, g));
    const sg = Math.max(1, Number(seitenGroesse) || 200);
    const rest = Math.max(0, g - gl);
    const naechste = Math.min(sg, rest);
    return {
        rest: rest,
        naechste: naechste,
        kannMehr: rest > 0,
        text: rest > 0
            ? `${gl} von ${g} Ereignissen · ${rest} noch nicht geladen`
            : `${gl} von ${g} Ereignissen`,
        knopfText: rest > 0 ? `Weitere ${naechste} laden (${rest} übrig)` : '',
    };
}

/** REINE Funktion (F1, 03.11.2026): Abfrage für GET /api/erzaehlen/ereignisse.
 *  Ein Jahr filtert erst, wenn es vierstellig ist — sonst lieferte das Tippen von
 *  „2019" zwischendurch Jahr 2, 20, 201 (leere Listen). */
function erzaehlListenParameter(o) {
    const a = o || {};
    const params = new URLSearchParams();
    params.set('limit', String(Math.max(1, Number(a.limit) || 200)));
    params.set('offset', String(Math.max(0, Number(a.offset) || 0)));
    const jahr = String(a.jahr == null ? '' : a.jahr).trim();
    if (/^(19|20)\d\d$/.test(jahr)) params.set('jahr', jahr);
    const suche = String(a.suche == null ? '' : a.suche).trim();
    if (suche) params.set('suche', suche);
    if (a.neuesteZuerst === true) params.set('neueste_zuerst', 'true');
    return params.toString();
}

/** REINE Funktion: nächster Diashow-Index, GEKLEMMT an den Rändern (kein
 *  Überlauf/Umlauf — am ersten Bild bleibt „zurück" auf 0, am letzten bleibt
 *  „weiter" auf n-1). richtung 1 = vor, -1 = zurück, alles andere -> 1.
 *  n <= 0 -> 0. */
function erzaehlIndex(i, n, richtung) {
    const anzahl = (typeof n === 'number' && isFinite(n)) ? Math.floor(n) : 0;
    if (anzahl <= 0) return 0;
    const start = (typeof i === 'number' && isFinite(i)) ? Math.floor(i) : 0;
    const schritt = (richtung === -1) ? -1 : 1;
    const naechster = start + schritt;
    return Math.max(0, Math.min(anzahl - 1, naechster));
}

/** REINE Funktion: Zahl mit Tausenderpunkt (2127 -> "2.127"). */
function _erzaehlZahl(n) {
    return String(Math.max(0, Math.floor(Number(n) || 0))).replace(/\B(?=(\d{3})+(?!\d))/g, '.');
}

/** REINE Funktion (#18, 07.10.2026): Nachbarn des offenen Anlasses in der
 *  geladenen Liste. ``kennungen`` = Reihenfolge der Liste, ``gesamt`` = alle
 *  Anlässe laut Server. ``mehrLaden``: am Ende der geladenen Liste, aber der
 *  Server kennt weitere — dann erst nachladen, dann weiter. */
function erzaehlAnlassNav(kennungen, aktuell, gesamt) {
    const liste = Array.isArray(kennungen) ? kennungen : [];
    const i = (aktuell === null || aktuell === undefined) ? -1 : liste.indexOf(aktuell);
    const g = Math.max(liste.length, Math.floor(Number(gesamt) || 0));
    if (i === -1) return { index: -1, vor: null, weiter: null, mehrLaden: false, text: '' };
    return {
        index: i,
        vor: i > 0 ? liste[i - 1] : null,
        weiter: i + 1 < liste.length ? liste[i + 1] : null,
        mehrLaden: i + 1 >= liste.length && g > liste.length,
        text: `Anlass ${_erzaehlZahl(i + 1)} von ${_erzaehlZahl(g)}`,
    };
}

/** REINE Funktion (#18): Wischrichtung aus der Fingerbewegung. Nach links
 *  wischen = vor (1), nach rechts = zurück (-1), sonst 0. Nur deutlich
 *  waagerechte Bewegungen zählen, damit Scrollen nie blättert. */
function erzaehlWischRichtung(dx, dy) {
    const x = Number(dx) || 0;
    const y = Math.abs(Number(dy) || 0);
    if (Math.abs(x) < 50 || Math.abs(x) < 1.5 * y) return 0;
    return x < 0 ? 1 : -1;
}

/** REINE Funktion (#18): Was tut die Android-Zurück-Geste? Jede Ebene des
 *  Erzählens (Liste, Anlass, Einzelbild) legt einen Verlaufseintrag an.
 *  ``ziel`` = Ebene des Eintrags, auf dem der Browser landet ('zu' = kein
 *  eigener Eintrag), ``jetzt`` = sichtbare Ebene. 'anwenden' = auf ``ziel``
 *  zurückgehen; 'weiter' = veralteter Eintrag (z. B. nach ✕), noch einen
 *  Schritt zurück; 'nichts' = Grundseite erreicht. */
function erzaehlZurueckEntscheiden(ziel, jetzt) {
    const rang = { zu: 0, liste: 1, oberanlass: 2, anlass: 3, bild: 4 };
    const z = Object.prototype.hasOwnProperty.call(rang, ziel) ? rang[ziel] : 0;
    const j = Object.prototype.hasOwnProperty.call(rang, jetzt) ? rang[jetzt] : 0;
    if (z < j) return 'anwenden';
    if (z === 0) return 'nichts';
    return 'weiter';
}

/** REINE Funktion (07.10.2026): Ort eines Bildes ``{landmarke, art, ort}``
 *  (aus /bilder-info) als Text — „Gasthaus am See, Mölln", „Während des Flugs"
 *  oder ''. Gleiche Namen erscheinen nur einmal. */
function erzaehlOrtText(ort) {
    if (!ort || typeof ort !== 'object') return '';
    if (ort.art === 'flug') return 'Während des Flugs';
    const teile = [ort.landmarke, ort.ort]
        .filter((t) => typeof t === 'string' && t.trim())
        .map((t) => t.trim());
    if (teile.length === 2 && teile[0].toLowerCase() === teile[1].toLowerCase()) teile.pop();
    return teile.join(', ');
}

/** REINE Funktion (07.10.2026): Orte-Zeile der Übersicht („Orte: A, B und C")
 *  aus der Antwort von /bilder-info (Feld ``info``); keine Orte -> ''. */
function erzaehlOrteUebersicht(info) {
    if (!info || !Array.isArray(info.orte)) return '';
    const orte = info.orte.filter((o) => typeof o === 'string' && o.trim()).map((o) => o.trim());
    return orte.length ? 'Orte: ' + _erzaehlAufzaehlen(orte) : '';
}

/** REINE Funktion (#11b, 07.10.2026): Beschriftung eines Gesichts im
 *  Einzelbild — der bestätigte Name oder „Wer ist das?". */
function erzaehlGesichtLabel(g) {
    if (!g || typeof g !== 'object') return '';
    return (typeof g.name === 'string' && g.name.trim()) ? g.name.trim() : 'Wer ist das?';
}

/** REINE Funktion (#11b): Rückmeldung nach dem Speichern. ``art``: name |
 *  unbekannt | nicht. */
function erzaehlGesichtMeldung(art, name) {
    const n = (typeof name === 'string' && name.trim()) ? name.trim() : '';
    if (art === 'name') return `✓ ${n || 'Name'} gespeichert – gilt für alle Bilder dieser Gruppe.`;
    if (art === 'unbekannt') return '✓ Als fremde Person markiert.';
    if (art === 'nicht') return `✓ Dieses Gesicht gehört nicht mehr zu ${n || 'der Person'}.`;
    return '';
}

/** REINE Funktion (Bild-Editor B1, 26.10.2026): Hinweistext für ein Hand-Gesicht
 *  (``quelle`` „hand", Index >= 1000, ohne Vorschlagskennung). Solche Gesichter kennt der
 *  Gruppen-Weg nicht – die Knöpfe senden dafür NICHTS an /api/gruppen/antwort oder
 *  /api/gruppen/ausschliessen. Erkannte Gesichter (und ältere Antworten ohne ``quelle``) -> ''. */
function erzaehlGesichtHandHinweis(gesicht) {
    if (!gesicht || typeof gesicht !== 'object' || gesicht.quelle !== 'hand') return '';
    return 'Hand-Gesicht – Bearbeitung im Bild-Editor.';
}

/** REINE Funktion (G2, 02.11.2026): Hinweistext, wenn das Backend meldet, dass es zu diesem Bild
 *  KEINE Bildbeschreibung gefunden hat (``daten.beschreibung_gefunden === false``). Bei ``true``,
 *  fehlendem Feld oder älterer Antwort -> '' (kein Hinweis). */
function erzaehlBeschreibungFehltHinweis(antwort) {
    const daten = antwort && typeof antwort === 'object' ? antwort.daten : null;
    if (daten && typeof daten === 'object' && daten.beschreibung_gefunden === false) {
        return 'Für dieses Bild gibt es noch keine Bildbeschreibung';
    }
    return '';
}

/** REINE Funktion: Rumpf für POST /api/erzaehlen/geschichten. Ohne
 *  ``dateiKennung`` (null/undefined) gilt die Geschichte der ganzen Gruppe
 *  (Übersicht), mit ihr dem einen Bild (Einzelansicht). */
function erzaehlGeschichteKoerper(ereignisKennung, text, dateiKennung, ersetzt, abfrage, quelle, art, notizBestaetigt) {
    // G1 (02.11.2026): ``quelle`` (Standard 'tippen'), ``art`` ('bildgeschichte' |
    // 'anlassgeschichte', sonst Notiz) und ``notizBestaetigt`` sind optional; die alte
    // Signatur mit fünf Parametern bleibt gültig und erzeugt denselben Rumpf wie früher.
    const koerper = { ereignis_kennung: ereignisKennung, text, quelle: quelle || 'tippen' };
    if (dateiKennung !== null && dateiKennung !== undefined) koerper.datei_kennung = dateiKennung;
    if (ersetzt) koerper.ersetzt = ersetzt;
    if (abfrage) koerper.abfrage = abfrage;
    if (art) koerper.art = art;
    if (notizBestaetigt === true) koerper.notiz_bestaetigt = true;
    return koerper;
}

/** REINE Funktion (G1, 02.11.2026): Ist diese Zeile von GET /geschichten bzw. aus der
 *  POST-Antwort eine Notiz? EINE Stelle für alle Leser (Notizliste, Vorlesen, Zähler).
 *  Die Regel rechnet das Backend (``ist_notiz`` aus ``art``, Altbestand-Erkennung und
 *  ``notiz_bestaetigt``); das Frontend liest nur das Feld. Fehlt es (alte Antwort),
 *  gilt die Zeile als Notiz, wenn sie kein ``art`` trägt. Kaputte Einträge: nein. */
function istNotiz(zeile) {
    if (!zeile || typeof zeile !== 'object') return false;
    if (typeof zeile.ist_notiz === 'boolean') return zeile.ist_notiz;
    return !zeile.art;
}

/** REINE Funktion (G1): Welche ``art`` bekommt eine Zeile, die vom Knopf „Das ist keine
 *  Notiz, sondern eine Geschichte" zur Geschichte wird? Mit Bild -> Bildgeschichte,
 *  ohne Bild (ganze Gruppe) -> Anlassgeschichte, damit sie im passenden Bereich erscheint. */
function erzaehlGeschichteArtFuer(zeile) {
    if (!zeile || typeof zeile !== 'object') return 'bildgeschichte';
    return (zeile.datei_kennung === null || zeile.datei_kennung === undefined)
        ? 'anlassgeschichte' : 'bildgeschichte';
}

/** REINE Funktion (G1): Neueste Bild- bzw. Anlassgeschichte aus der Liste der Zeilen
 *  (nach ``zeit``, bei Gleichstand die spätere in der Liste) — oder null. ``art`` ist
 *  'bildgeschichte' (nur dieses Bild: ``dateiKennung``) oder 'anlassgeschichte' (nur
 *  Zeilen ohne Bild). */
function erzaehlNeuesteGeschichte(geschichten, art, dateiKennung) {
    if (!Array.isArray(geschichten)) return null;
    let beste = null;
    geschichten.forEach((g) => {
        if (!g || typeof g !== 'object' || g.art !== art) return;
        const ohneBild = g.datei_kennung === null || g.datei_kennung === undefined;
        if (art === 'anlassgeschichte' ? !ohneBild : String(g.datei_kennung) !== String(dateiKennung)) return;
        if (!beste || String(g.zeit || '') >= String(beste.zeit || '')) beste = g;
    });
    return beste;
}

/** REINE Funktion: Zahl der Notizen je Bild (Schlüssel = datei_kennung
 *  als Text) — für das ✎ auf den Kacheln der Übersicht. Notizen zur
 *  ganzen Gruppe (ohne Bild), kaputte Einträge, Bild-/Anlassgeschichten und
 *  Altbestand zählen nicht (G1: nur ``istNotiz``). */
function erzaehlGeschichtenJeBild(geschichten) {
    const zaehler = {};
    if (!Array.isArray(geschichten)) return zaehler;
    geschichten.forEach((g) => {
        if (!g || g.datei_kennung === null || g.datei_kennung === undefined) return;
        if (!istNotiz(g)) return;
        const k = String(g.datei_kennung);
        zaehler[k] = (zaehler[k] || 0) + 1;
    });
    return zaehler;
}

/** REINE Funktion: „A", „A und B", „A, B und C". */
function _erzaehlAufzaehlen(namen) {
    if (namen.length <= 1) return namen.join('');
    return namen.slice(0, -1).join(', ') + ' und ' + namen[namen.length - 1];
}

/** REINE Funktion: „N Person(en) noch ohne Namen" oder ''. */
function _erzaehlOhneNamen(n) {
    if (!n || n < 1) return '';
    return `${n} ${n === 1 ? 'Person' : 'Personen'} noch ohne Namen`;
}

/** REINE Funktion: Zeile „Wer ist auf diesen Bildern?" für die Übersicht —
 *  aus der Antwort von /api/erzaehlen/ereignisse/{kennung}/personen
 *  (Feld ``personen``). Höchstens 8 Namen, der Rest als „… und N weitere".
 *  Keine Daten -> ''. */
function erzaehlPersonenUebersicht(p) {
    if (!p || typeof p !== 'object' || !Array.isArray(p.benannt)) return '';
    const ohne = (p.ohne_namen && Number(p.ohne_namen.personen)) || 0;
    if (!p.benannt.length && !ohne) return 'Auf diesen Bildern wurde niemand erkannt.';
    const teile = [];
    if (p.benannt.length) {
        const namen = p.benannt.slice(0, 8)
            .filter((e) => e && typeof e.name === 'string' && e.name)
            .map((e) => `${e.name} (${e.bilder} ${e.bilder === 1 ? 'Bild' : 'Bilder'})`);
        const rest = p.benannt.length - namen.length;
        teile.push('Erkannt: ' + namen.join(', ') + (rest > 0 ? ` und ${rest} weitere` : ''));
    }
    if (ohne) teile.push(_erzaehlOhneNamen(ohne));
    return teile.join(' · ');
}

/** REINE Funktion: Zeile für ein einzelnes Bild — ``eintrag`` ist
 *  ``personen.bilder[fileid]`` (fehlt, wenn niemand erkannt wurde). */
function erzaehlPersonenBild(eintrag) {
    const namen = (eintrag && Array.isArray(eintrag.namen))
        ? eintrag.namen.filter((n) => typeof n === 'string' && n) : [];
    const ohne = (eintrag && Array.isArray(eintrag.ohne_namen)) ? eintrag.ohne_namen.length : 0;
    if (!namen.length && !ohne) return 'Auf diesem Bild wurde niemand erkannt.';
    const teile = [];
    if (namen.length) teile.push('Auf diesem Bild: ' + _erzaehlAufzaehlen(namen));
    if (ohne) teile.push(namen.length ? _erzaehlOhneNamen(ohne) : 'Auf diesem Bild: ' + _erzaehlOhneNamen(ohne));
    return teile.join(' · ');
}

/** REINE Funktion: eingegebener Titel -> gespeicherter Titel (Leerraum
 *  zusammengezogen, höchstens 120 Zeichen; '' heißt „automatischer Titel"). */
function erzaehlTitelSaeubern(text) {
    if (typeof text !== 'string') return '';
    return text.replace(/\s+/g, ' ').trim().slice(0, 120);
}

/** REINE Funktion: Anzeige-Zeile -> Sprechtext („·" wird zur Satzpause). */
function erzaehlSprechtext(text) {
    if (typeof text !== 'string') return '';
    return text.replace(/\s*·\s*/g, '. ').replace(/\s+/g, ' ').trim();
}

/** REINE Funktion: Tagebuch-Fassung eines Eintrags für „alles vorlesen".
 *  Nimmt die sichtbaren Teile (Titel, Bildzahl, Personen, Notizen) in der
 *  Reihenfolge, in der sie vorgelesen werden sollen. Leere Teile fallen weg,
 *  doppelte nur einmal (Personen stehen im Baum manchmal doppelt), und jeder
 *  Teil wird mit einem Punkt abgeschlossen, damit die Sprachausgabe saubere
 *  Sätze spricht. (Sebastian 07.10.2026: „ich kann mir die Notiz nicht
 *  vorlesen, das soll ja Tagebuch sein".) */
function erzaehlAllesText(teile) {
    if (!Array.isArray(teile)) return '';
    const einmal = [];
    teile.forEach((teil) => {
        let sauber = erzaehlSprechtext(typeof teil === 'string' ? teil : '');
        if (!sauber) return;
        if (einmal.indexOf(sauber) !== -1) return;
        einmal.push(sauber);
    });
    return einmal
        .map((t) => (/[.!?]$/.test(t) ? t : `${t}.`))
        .join(' ')
        .trim();
}

/** REINE Funktion: Glättet Sprechtext für das Vorlesen.
 *  Entfernt visuelle Klick-Hinweise (z.B. „Antippen öffnet ein Bild einzeln")
 *  und formuliert fragmentarische Zähler („12 Bilder") und Personenlisten
 *  („Auf diesem Bild: A und B") in fließende, natürliche deutsche Sätze um. */
function erzaehlGlaetteFuerStimme(text) {
    if (!text || typeof text !== 'string') return '';
    let res = text
        .replace(/Antippen öffnet ein Bild einzeln[.]?/gi, '')
        .replace(/Antippen zum Vergrößern[.]?/gi, '')
        .replace(/\s*·\s*/g, '. ')
        .replace(/\((\d+)\s+Bilder?\)/gi, function(_m, count) { return 'mit ' + count + ' Fotos'; })
        .replace(/\b(\d+)\s+Bilder\b(?:\s*\.)?/gi, function(_m, count) { return 'Insgesamt ' + count + ' Fotos.'; })
        .replace(/\b1\s+Bild\b(?:\s*\.)?/gi, 'Ein Foto.')
        .replace(/Auf diesem Bild:\s*([^.]+)\./gi, function(_m, p1) {
            const namen = p1.trim();
            if (namen.includes(' und ') || namen.includes(',')) {
                return 'Auf diesem Bild sind ' + namen + ' zu sehen.';
            }
            return 'Auf diesem Bild ist ' + namen + ' zu sehen.';
        })
        .replace(/Erkannt:\s*([^.]+)\./gi, function(_m, p1) {
            const namen = p1.trim();
            return 'Erkannt wurden ' + namen + '.';
        })
        .replace(/\s+/g, ' ')
        .replace(/\s*\.\s*\./g, '.')
        .trim();
    return res;
}


/** REINE Funktion: Prüft ob ein Bild als privat / sensibel maskiert werden soll.
 *  Schützt intime Fotos vor direktem Erscheinen beim Blättern (#18, 30.10.2026). */
function erzaehlBildIstPrivat(fileid, bildInfo, detail, privSet, entsperrtSet) {
    if (!fileid) return false;
    const fid = String(fileid).trim();
    if (entsperrtSet && typeof entsperrtSet.has === 'function' && entsperrtSet.has(fid)) return false;
    if (privSet && typeof privSet.has === 'function' && privSet.has(fid)) return true;
    if (detail && detail.intim === true) return true;
    if (detail && String(detail.kategorie || '').toLowerCase() === 'intim') return true;
    const b = (bildInfo && bildInfo.bilder && bildInfo.bilder[fid] && bildInfo.bilder[fid].beschreibung) ? String(bildInfo.bilder[fid].beschreibung).toLowerCase() : '';
    if (b && /\b(?:genitalien|geschlechtsteil|intimbereich|intimer bereich)\b/i.test(b)) return true;
    return false;
}

/** REINE Funktion: Anzeigezeile des Aufnahmedatums (Paket 5, 08.11.2026).
 *  ``datumStand`` ist ``{"lesbar", "quelle", ...}`` vom Server oder null/leer.
 *  Ergebnis z. B. ``📅 15. Juli 2011, 14:30 Uhr · Original`` — die Herkunft
 *  wird für den Nutzer sichtbar gekennzeichnet (Original oder korrigiert). */
function erzaehlDatumAnzeigeText(datumStand) {
    if (!datumStand || typeof datumStand !== 'object') return '';
    const lesbar = typeof datumStand.lesbar === 'string' ? datumStand.lesbar.trim() : '';
    if (!lesbar) return '';
    const herkunft = datumStand.quelle === 'app' ? 'korrigiert' : 'Original';
    return `📅 ${lesbar} · ${herkunft}`;
}

/** REINE Funktion: Stapel-Eingabe prüfen und in den Sende-Körper übersetzen (Paket 5).
 *  ``modus`` ist ``basis`` (neues Datum für alle Bilder) oder ``jahr`` (Zieljahr,
 *  nur die Jahreszahl wird verschoben — Abstände bleiben erhalten). */
function erzaehlStapelAnfrage(modus, eingabeText) {
    const text = String(eingabeText || '').trim();
    if (modus === 'jahr') {
        if (!/^\d{4}$/.test(text)) {
            return { ok: false, fehler: 'Bitte das Zieljahr als vier Ziffern eingeben (z. B. 2012).' };
        }
        return { ok: true, koerper: { modus: 'jahr', zieljahr: Number(text) } };
    }
    if (!/^\d{4}(-\d{2}(-\d{2})?)?$/.test(text)) {
        return { ok: false, fehler: 'Bitte das Datum als JJJJ, JJJJ-MM oder JJJJ-MM-TT eingeben (z. B. 2012-07-15).' };
    }
    const teile = text.split('-');
    if (teile[1] !== undefined && (Number(teile[1]) < 1 || Number(teile[1]) > 12)) {
        return { ok: false, fehler: 'Der Monat muss zwischen 01 und 12 liegen.' };
    }
    if (teile[2] !== undefined && (Number(teile[2]) < 1 || Number(teile[2]) > 31)) {
        return { ok: false, fehler: 'Der Tag muss zwischen 01 und 31 liegen.' };
    }
    return { ok: true, koerper: { modus: 'basis', datum: text } };
}

/** REINE Funktion: Vorschläge fürs Datum-Feld aus den vorhandenen Aufnahmedaten
 *  dieses Anlasses (Wunsch Sebastian 12.11.2026: Dropdown + freie Eingabe).
 *  modus „basis" → „JJJJ-MM-TT" (oder „JJJJ-MM"), „jahr" → „JJJJ";
 *  Duplikate weg, jüngste zuerst. Kaputte/leere Werte werden nie vorgeschlagen. */
function erzaehlDatumKandidaten(bilder, modus) {
    const jahre = modus === 'jahr';
    const gesehen = new Set();
    if (bilder && typeof bilder === 'object') {
        for (const eintrag of Object.values(bilder)) {
            const roh = (eintrag && typeof eintrag.datum === 'string') ? eintrag.datum.trim() : '';
            const treffer = /^(\d{4})(-(\d{2})(-(\d{2}))?)?/.exec(roh);
            if (!treffer) continue;
            const wert = jahre ? treffer[1] : (treffer[5] ? `${treffer[1]}-${treffer[3]}-${treffer[5]}` : (treffer[3] ? `${treffer[1]}-${treffer[3]}` : null));
            if (wert) gesehen.add(wert);
        }
    }
    return Array.from(gesehen).sort().reverse();
}

/** REINE Funktion: Ergebnis-Zeile des Stapel-Übertrags in Klartext (Paket 5). */
function erzaehlStapelErgebnisText(ergebnis) {
    if (!ergebnis || ergebnis.ok !== true) return '';
    const geaendert = Number(ergebnis.geaendert) || 0;
    const ohne = Number(ergebnis.ohne_datum) || 0;
    const stueck = (n) => `${n} Bild${n === 1 ? '' : 'er'}`;
    let text;
    if (ergebnis.modus === 'jahr') {
        const delta = Number(ergebnis.delta) || 0;
        const referenz = Number(ergebnis.referenzjahr) || 0;
        const vorzeichen = delta >= 0 ? '+' : '';
        text = `Jahr verschoben: ${referenz} → ${referenz + delta} (${vorzeichen}${delta}) — ${stueck(geaendert)} aktualisiert`;
    } else {
        text = geaendert === 1
            ? '1 Bild erhält das Datum'
            : `${geaendert} Bilder erhalten das Datum`;
    }
    if (ohne > 0) text += ` · ${ohne} ohne Datum übersprungen`;
    return text + '.';
}

/** REINE Funktion (21.11.2026): Lässt ausschließlich geprüfte Spotify-Track-URIs durch. */
function erzaehlSpotifyUriSicher(uri) {
    if (typeof uri !== 'string') return '';
    const sauber = uri.trim();
    return /^spotify:track:[A-Za-z0-9]{10,40}$/.test(sauber) ? sauber : '';
}

/** REINE Funktion (21.11.2026): Klartext-Zeile für Live-Status oder zuletzt gehörten Track. */
function erzaehlMusikAktuellText(daten) {
    if (!daten || daten.ok !== true || daten.eingerichtet !== true) return '';
    if (daten.laeuft === true && daten.aktuell && typeof daten.aktuell === 'object') {
        const t = daten.aktuell;
        const zeile = t.kuenstler ? `${t.kuenstler} – ${t.titel || ''}` : String(t.titel || '');
        if (!zeile.trim()) return '';
        const prefix = t.ist_pausiert ? '⏸ Pausiert: ' : '▶ Läuft gerade: ';
        return prefix + zeile;
    }
    const zuletzt = Array.isArray(daten.zuletzt) ? daten.zuletzt : [];
    if (zuletzt.length > 0 && zuletzt[0] && zuletzt[0].titel) {
        const z = zuletzt[0];
        const zeile = z.kuenstler ? `${z.kuenstler} – ${z.titel}` : String(z.titel);
        return `🕒 Zuletzt gehört: ${zeile}`;
    }
    return '';
}

/** REINE Funktion (21.11.2026): Klartext-Zusammenfassung für den Soundtrack zum Anlass. */
function erzaehlMusikAnlassText(daten) {
    if (!daten || daten.ok !== true || daten.eingerichtet !== true) return '';
    if (daten.verfuegbar !== true) {
        return daten.hinweis ? String(daten.hinweis) : '';
    }
    const zeit = daten.zeitraum_text ? ` (${daten.zeitraum_text})` : '';
    const basis = `Soundtrack${zeit}: ${Number(daten.streams) || 0} Streams · ${Number(daten.minuten) || 0} Min.`;
    const kuenstler = Array.isArray(daten.kuenstler)
        ? daten.kuenstler.slice(0, 3).map((k) => k && k.name).filter(Boolean)
        : [];
    const teil = kuenstler.length ? ` · Top: ${kuenstler.join(', ')}` : '';
    return basis + teil;
}

// =========================================================================
// Verdrahtung (DOM). Läuft nur im Browser — Node-Tests schneiden oben
// stehende Funktionen wörtlich aus und lassen den Rest unangetastet.
// =========================================================================
(function () {
    if (typeof document === 'undefined') return;

    const ERLAUBTE_GROESSEN = ['32x32', '120x120', '480x480', '800x800'];
    const GROESSE_GROSS = '800x800';

    /** Basis-Adresse wie in app.js: immer die eigene Herkunft. Ein
     *  localStorage-Eintrag kann sie seit P0 (12.10.2026) nicht mehr umbiegen. */
    function apiBase() {
        return location.origin;
    }

    const zustand = {
        offen: false,
        ereignisse: [],
        aktuellesEreignis: null,   // Kennung des offenen Ereignisses
        detail: null,              // Antwort von GET /ereignisse/{kennung}
        aktuellerOberanlass: null, // Kennung des offenen Oberanlasses (22.11.2026)
        oberanlassDaten: null,     // Antwort von GET /anlassgruppen/{gruppe_id}/vorschau
        rueckwegOberanlass: null,  // Herkunfts-Oberanlass beim Sprung in Unteranlass/Bild
        direktAusOberanlass: false,
        oberanlassLauf: 0,
        index: 0,                  // Diashow-Index
        objektUrls: new Set(),     // Buchführung, damit sie freigegeben werden
        aufnahmeLaeuft: false,
        ansicht: 'uebersicht',     // 'uebersicht' | 'einzel' | 'oberanlass'
        rasterUrls: new Set(),     // Objekt-URLs der Kacheln — leben bis zum Verlassen der Gruppe
        rasterLauf: 0,             // Zähler: veraltete Kachel-Ladungen verwerfen
        rasterBeobachter: null,
        rasterScroll: 0,           // Scrollstand der Übersicht beim Öffnen eines Bildes
        entwurf: { uebersicht: '', einzel: '', oberanlass: '' }, // halbfertiger Text je Ansicht
        personen: null,            // Antwort von /ereignisse/{kennung}/personen (Feld personen)
        personenFehler: '',
        bilderInfo: null,          // Antwort von /ereignisse/{kennung}/bilder-info (Feld info)
        gesichter: [],             // Gesichter des Einzelbilds (/api/gruppen/bild-gesichter)
        gesichtAuswahl: null,      // angetipptes Gesicht (Eintrag aus gesichter)
        gesichtBeschaeftigt: false,
        gesichtSuchNr: 0,          // nur die neueste Suchantwort zeigen
        audio: null,               // laufende Vorlese-Ausgabe (nur über /api/speak)
        ereignisGesamt: 0,         // alle Anlässe laut Server (für „Anlass 5 von 2.127")
        anlassWechsel: false,      // Sperre: ein Anlass-Wechsel zur Zeit
        entwurfJeAnlass: new Map(), // halbfertiger Text je Anlass — Wischen verliert nichts
        aufgedeckteBilder: new Set(), // für diese Sitzung manuell aufgedeckte Privatbilder
        defekteZeilen: 0,          // defekte Zeilen bei GET /ereignisse
        musikAktuell: null,        // Antwort von GET /api/musik/aktuell
        musikAnlass: null,         // Antwort von GET /api/musik/anlass/{kennung}
    };

    function erzaehlPrivateBilderLaden() {
        try {
            if (typeof localStorage !== 'undefined') {
                const raw = localStorage.getItem('personal_ai_private_bilder');
                if (raw) return new Set(JSON.parse(raw));
            }
        } catch (_e) {}
        return new Set();
    }

    function erzaehlBildPrivatSpeichern(set) {
        try {
            if (typeof localStorage !== 'undefined') {
                localStorage.setItem('personal_ai_private_bilder', JSON.stringify(Array.from(set)));
            }
        } catch (_e) {}
    }

    function erzaehlEntsperrteBilderLaden() {
        try {
            if (typeof localStorage !== 'undefined') {
                const raw = localStorage.getItem('personal_ai_entsperrte_bilder');
                if (raw) return new Set(JSON.parse(raw));
            }
        } catch (_e) {}
        return new Set();
    }

    function erzaehlEntsperrteBilderSpeichern(set) {
        try {
            if (typeof localStorage !== 'undefined') {
                localStorage.setItem('personal_ai_entsperrte_bilder', JSON.stringify(Array.from(set)));
            }
        } catch (_e) {}
    }

    function el(id) { return document.getElementById(id); }

    function bildUrl(fileid, groesse) {
        const g = ERLAUBTE_GROESSEN.indexOf(groesse) !== -1 ? groesse : GROESSE_GROSS;
        return `${apiBase()}/api/cloud/thumb?fileid=${encodeURIComponent(fileid)}&groesse=${g}`;
    }

    /** fetch -> Blob -> Objekt-URL (wie fotoBildLaden in app.js). Fehlschlag
     *  -> null, damit die Diashow beim nächsten/vorigen Bild weiterläuft. */
    async function objektUrlHolen(url) {
        try {
            const res = await fetch(url);
            if (!res || res.ok !== true) return null;
            const blob = await res.blob();
            if (!blob) return null;
            return URL.createObjectURL(blob);
        } catch (_e) {
            return null;
        }
    }

    /** Großbild der Einzelansicht: wird beim nächsten Bildwechsel freigegeben. */
    async function bildLaden(url) {
        const objektUrl = await objektUrlHolen(url);
        if (objektUrl) zustand.objektUrls.add(objektUrl);
        return objektUrl;
    }

    function objekteFreigeben() {
        zustand.objektUrls.forEach((u) => {
            try { URL.revokeObjectURL(u); } catch (_e) { /* schon weg */ }
        });
        zustand.objektUrls.clear();
    }

    async function jsonHolen(pfad, optionen) {
        const res = await fetch(`${apiBase()}${pfad}`, optionen || {});
        return res.json().catch(() => ({}));
    }

    async function jsonSenden(pfad, koerper) {
        return jsonHolen(pfad, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(koerper)
        });
    }

    // ---- Blatt öffnen/schließen ------------------------------------------

    function sheetOeffnen() {
        const sheet = el('erzaehlen-sheet');
        if (!sheet) return;
        const warOffen = zustand.offen;
        sheet.hidden = false;
        zustand.offen = true;
        if (!warOffen) verlaufRein('liste');
        ereignislisteLaden();
    }

    function sheetSchliessen() {
        const sheet = el('erzaehlen-sheet');
        if (sheet) sheet.hidden = true;
        zustand.offen = false;
        aufnahmeAbbrechen();
        objekteFreigeben();
        zurZurListe();
    }

    function zurZurListe() {
        entwurfSichern();
        const liste = el('erzaehl-liste-spalte');
        const diashow = el('erzaehl-diashow-spalte');
        if (liste) liste.hidden = false;
        if (diashow) diashow.hidden = true;
        rasterFreigeben();
        objekteFreigeben();
        vorlesenStoppen();
        zustand.personen = null;
        zustand.personenFehler = '';
        zustand.bilderInfo = null;
        zustand.aktuellesEreignis = null;
        zustand.detail = null;
        zustand.aktuellerOberanlass = null;
        zustand.oberanlassDaten = null;
        zustand.rueckwegOberanlass = null;
        zustand.direktAusOberanlass = false;
        zustand.oberanlassLauf++;
        ansichtUmschalten('uebersicht');
        listeMarkieren();
    }

    // ---- Ereignisliste ------------------------------------------------

    // Wie viele Ereignisse stehen schon in der Liste? (Blättern, 07.10.2026)
    let ereignisGeladen = 0;
    const EREIGNIS_SEITE = 200;
    // Nur die Antwort der neuesten Anfrage zählt (F1): schnelles Tippen startet
    // mehrere Abrufe, eine ältere Antwort darf die Liste nicht überschreiben.
    let listenAnfrage = 0;
    const REIHENFOLGE_SCHLUESSEL = 'gp_erzaehl_neueste_zuerst';

    function neuesteZuerst() {
        try { return localStorage.getItem(REIHENFOLGE_SCHLUESSEL) !== '0'; } catch (_e) { return true; }
    }

    function reihenfolgeKnopfZeigen() {
        const knopf = el('erzaehl-reihenfolge');
        if (!knopf) return;
        const neu = neuesteZuerst();
        knopf.textContent = neu ? '↓ Neueste zuerst' : '↑ Älteste zuerst';
        knopf.setAttribute('aria-pressed', neu ? 'true' : 'false');
    }

    async function ereignislisteLaden(anhaengen) {
        const hinweis = el('erzaehl-liste-hinweis');
        const liste = el('erzaehl-liste');
        if (!liste) return;
        anhaengen = anhaengen === true;
        const anfrage = ++listenAnfrage;
        if (anhaengen) {
            const alt = el('erzaehl-mehr-knopf');
            if (alt) alt.remove();
            if (hinweis) hinweis.textContent = 'Lädt weitere …';
        } else {
            liste.textContent = '';
            ereignisGeladen = 0;
            if (hinweis) hinweis.textContent = 'Lädt …';
        }

        const jahrFeld = el('erzaehl-jahr');
        const sucheFeld = el('erzaehl-suche');
        const abfrage = erzaehlListenParameter({
            jahr: jahrFeld ? jahrFeld.value : '',
            suche: sucheFeld ? sucheFeld.value : '',
            neuesteZuerst: neuesteZuerst(),
            offset: anhaengen ? ereignisGeladen : 0,
            limit: EREIGNIS_SEITE,
        });

        let daten;
        try {
            daten = await jsonHolen(`/api/erzaehlen/ereignisse?${abfrage}`);
        } catch (_e) {
            daten = { ok: false, error: 'Verbindung zum Backend fehlgeschlagen.' };
        }
        if (anfrage !== listenAnfrage) return;     // inzwischen neuere Anfrage unterwegs

        if (!daten || daten.ok !== true) {
            if (hinweis) hinweis.textContent = (daten && daten.error) || 'Ereignisse nicht verfügbar.';
            return;
        }

        const eintraege = Array.isArray(daten.eintraege) ? daten.eintraege : [];
        ereignisGeladen = (anhaengen ? ereignisGeladen : 0) + eintraege.length;
        zustand.ereignisse = (anhaengen && Array.isArray(zustand.ereignisse))
            ? zustand.ereignisse.concat(eintraege)
            : eintraege;
        zustand.ereignisGesamt = Math.max(0, Number(daten.gesamt) || 0);
        zustand.defekteZeilen = Math.max(0, Number(daten.defekte_zeilen) || 0);

        ereignislisteZeichnen();
        gruppenLaden();
    }

    /** Zeichnet die Ereignisliste inklusive Oberanlässe auf gleicher Ebene (20.11.2026).
     *  Herausfaktorisiert aus ereignislisteLaden für deterministisches Neuzeichnen nach
     *  dem asynchronen Eintreffen von gruppenDaten. */
    function ereignislisteZeichnen() {
        const liste = el('erzaehl-liste');
        const hinweis = el('erzaehl-liste-hinweis');
        if (!liste) return;
        liste.textContent = '';

        const filterJahr = String(el('erzaehl-jahr')?.value || '').trim();
        const sucheNorm = _erzaehlNormalisieren(el('erzaehl-suche')?.value || '');

        // Alle Kennungen, die Unteranlässe eines Oberanlasses sind:
        const unteranlaesse = new Set(gruppenDaten.flatMap((g) => g.kennungen || []));

        // 1. Einzelanlässe (Unteranlässe auf oberster Ebene ausfiltern)
        const einzelListe = (zustand.ereignisse || []).filter((e) => !unteranlaesse.has(e.kennung));

        // 2. Oberanlässe filtern (3-Wege-Jahresfilter und beidseitig normalisierter Suchfilter)
        const sichtbareGruppen = (gruppenDaten || []).filter((g) => {
            if (filterJahr !== '') {
                const jahrPasst = String(gruppenJahrFuer(g)) === filterJahr;
                const tagPasst = Array.isArray(g.tage) && g.tage.some((t) => t && typeof t.datum === 'string' && t.datum.startsWith(filterJahr));
                const unteranlassPasst = Array.isArray(g.kennungen) && g.kennungen.some((k) =>
                    (zustand.ereignisse || []).some((e) => String(e.kennung) === String(k))
                );
                if (!jahrPasst && !tagPasst && !unteranlassPasst) return false;
            }
            if (sucheNorm !== '') {
                const titelPasst = _erzaehlNormalisieren(g.titel).includes(sucheNorm);
                const unteranlassPasst = Array.isArray(g.kennungen) && g.kennungen.some((k) =>
                    (zustand.ereignisse || []).some((e) => String(e.kennung) === String(k))
                );
                if (!titelPasst && !unteranlassPasst) return false;
            }
            return true;
        });

        // 3. Zusammenführen und chronologisch sortieren
        const alleElemente = [];
        einzelListe.forEach((e) => {
            alleElemente.push({
                art: 'ereignis',
                daten: e,
                datum: e.datum || (e.jahr ? `${e.jahr}-01-01` : ''),
                jahr: e.jahr || 0,
            });
        });
        sichtbareGruppen.forEach((g) => {
            alleElemente.push({
                art: 'gruppe',
                daten: g,
                datum: gruppenDatumFuer(g),
                jahr: gruppenJahrFuer(g),
            });
        });

        const absteigend = neuesteZuerst();
        alleElemente.sort((a, b) => {
            const da = a.datum || '';
            const db = b.datum || '';
            if (da && db && da !== db) {
                return absteigend ? (da > db ? -1 : 1) : (da < db ? -1 : 1);
            }
            if (da && !db) return -1;
            if (!da && db) return 1;
            const ja = Number(a.jahr) || 0;
            const jb = Number(b.jahr) || 0;
            if (ja !== jb) {
                return absteigend ? (ja > jb ? -1 : 1) : (ja < jb ? -1 : 1);
            }
            const ta = a.art === 'ereignis' ? erzaehlTitel(a.daten) : (a.daten.titel || '');
            const tb = b.art === 'ereignis' ? erzaehlTitel(b.daten) : (b.daten.titel || '');
            return String(ta).localeCompare(String(tb), 'de');
        });

        // 4. In die DOM-Liste einfügen
        alleElemente.forEach((item) => {
            if (item.art === 'ereignis') {
                const ereignis = item.daten;
                const zeile = document.createElement('button');
                zeile.type = 'button';
                zeile.className = 'erzaehl-row';
                zeile.setAttribute('data-kennung', ereignis.kennung || '');
                zeile.setAttribute('role', 'listitem');

                const titel = document.createElement('div');
                titel.className = 'erzaehl-row-titel';
                titel.textContent = erzaehlTitel(ereignis);
                zeile.appendChild(titel);

                const meta = document.createElement('div');
                meta.className = 'erzaehl-row-meta';
                const teile = [];
                if (ereignis.jahr) teile.push(String(ereignis.jahr));
                teile.push(`${ereignis.anzahl_dateien || 0} Bild${ereignis.anzahl_dateien === 1 ? '' : 'er'}`);
                if (ereignis.anzahl_geschichten) {
                    const marker = document.createElement('span');
                    marker.className = 'erzaehl-row-marker';
                    marker.textContent = `✎ ${ereignis.anzahl_geschichten}`;
                    meta.textContent = teile.join(' · ') + ' · ';
                    meta.appendChild(marker);
                } else {
                    meta.textContent = teile.join(' · ');
                }
                zeile.appendChild(meta);

                zeile.addEventListener('click', () => {
                    if (auswahl) { auswahlUmschalten(ereignis.kennung); return; }
                    ereignisOeffnen(ereignis.kennung);
                });
                liste.appendChild(zeile);
            } else {
                liste.appendChild(gruppenKarteBauen(item.daten));
            }
        });

        // Paginierung & Hinweistext deterministisch aktualisieren
        const seite = erzaehlSeite(zustand.ereignisGesamt, ereignisGeladen, EREIGNIS_SEITE);
        if (hinweis) {
            hinweis.textContent = (ereignisGeladen || zustand.ereignisGesamt)
                ? seite.text
                    + (zustand.defekteZeilen ? ` · ${zustand.defekteZeilen} defekte Zeile(n) übersprungen` : '')
                : 'Keine Ereignisse gefunden.';
        }

        if (seite.kannMehr) {
            const knopf = document.createElement('button');
            knopf.type = 'button';
            knopf.id = 'erzaehl-mehr-knopf';
            knopf.className = 'erzaehl-mehr';
            knopf.textContent = seite.knopfText;
            knopf.addEventListener('click', () => ereignislisteLaden(true));
            liste.appendChild(knopf);
        }
        listeMarkieren();
        anlassNavAktualisieren();
    }

    // ---- Oberanlässe (Anlassgruppen, 22.11.2026) ----------------------
    // Sebastians Wunsch: In der Frontansicht kompakt wie ein normaler Anlass
    // (ohne ausgeklappte Unteranlässe). Klick öffnet die Überanlass-Ansicht
    // mit Notizen, Anlassbeschreibung sowie chronologischen Unteranlass-
    // Vorschauen (max. 8 Bilder je Unteranlass + direkter Bildsprung).
    // Alles streng DOM-basiert über createElement + textContent aufgebaut.
    const VORSCHAU_MAX_BILDER = 8;
    let gruppenDaten = [];
    let auswahl = null;            // {kennungen: [..], modus: 'neu'|'ziel'}

    function gruppenEl(id) { return document.getElementById(id); }

    /** Kurze Rückmeldung im Hinweisbereich der Liste und der Detailansicht. */
    function meldungOben(text) {
        const h = gruppenEl('erzaehl-liste-hinweis');
        if (h) h.textContent = text || '';
        const m = gruppenEl('erzaehl-gruppen-meldung');
        if (m) m.textContent = text || '';
        if (zustand.aktuellerOberanlass) anlassHinweis(text);
    }

    async function gruppenLaden() {
        try {
            const daten = await jsonHolen('/api/erzaehlen/anlassgruppen');
            gruppenDaten = (daten && daten.ok === true && Array.isArray(daten.gruppen)) ? daten.gruppen : [];
        } catch (_e) { gruppenDaten = []; }
        gruppenZeichnen();
        ereignislisteZeichnen();
    }

    /** Datum eines Anlasses (aus der geladenen Liste) für die Sortierung. */
    function anlassDatumFuer(kennung) {
        const treffer = (zustand.ereignisse || []).find((e) => String(e.kennung) === String(kennung));
        return treffer && treffer.datum ? String(treffer.datum) : '';
    }

    /** Ermittelt das Jahr eines Anlasses als Zahl aus zustand.ereignisse. */
    function anlassJahrFuer(kennung) {
        const treffer = (zustand.ereignisse || []).find((e) => String(e.kennung) === String(kennung));
        if (treffer && treffer.jahr) {
            const j = Number(treffer.jahr);
            if (Number.isFinite(j) && j > 0) return j;
        }
        const d = anlassDatumFuer(kennung);
        if (d && d.length >= 4) {
            const j = Number(d.slice(0, 4));
            if (Number.isFinite(j) && j > 0) return j;
        }
        return 0;
    }

    /** Repräsentatives Datum eines Oberanlasses: Tage -> Unteranlässe -> Titel -> Zeit. */
    function gruppenDatumFuer(g) {
        if (!g || typeof g !== 'object') return '';
        if (Array.isArray(g.tage)) {
            const tageMitDatum = g.tage
                .filter((t) => t && typeof t.datum === 'string' && /^\d{4}-\d{2}-\d{2}/.test(t.datum))
                .map((t) => t.datum.slice(0, 10))
                .sort();
            if (tageMitDatum.length > 0) return tageMitDatum[0];
        }
        if (Array.isArray(g.kennungen)) {
            const daten = g.kennungen
                .map((k) => anlassDatumFuer(k))
                .filter((d) => d && /^\d{4}-\d{2}-\d{2}/.test(d))
                .sort();
            if (daten.length > 0) return daten[0];
        }
        const m = (g.titel || '').match(/\b(19\d\d|20\d\d)\b/);
        if (m) return `${m[1]}-01-01`;
        if (g.zeit && typeof g.zeit === 'string' && /^\d{4}-\d{2}-\d{2}/.test(g.zeit)) {
            return g.zeit.slice(0, 10);
        }
        return '';
    }

    /** Repräsentatives Jahr eines Oberanlasses als Zahl. */
    function gruppenJahrFuer(g) {
        const d = gruppenDatumFuer(g);
        if (d && d.length >= 4) {
            const j = Number(d.slice(0, 4));
            if (Number.isFinite(j) && j > 0) return j;
        }
        return 0;
    }

    function gruppenTitelFuer(kennung) {
        const treffer = (zustand.ereignisse || []).find((e) => String(e.kennung) === String(kennung));
        if (treffer) return erzaehlTitel(treffer);
        return String(kennung || '');
    }

    function gruppenZeichnen() {
        const sektion = gruppenEl('erzaehl-gruppen');
        if (!sektion) return;
        sektion.textContent = '';
        const meldung = document.createElement('div');
        meldung.id = 'erzaehl-gruppen-meldung';
        meldung.className = 'erzaehl-gruppen-meldung';
        meldung.setAttribute('aria-live', 'polite');
        sektion.appendChild(meldung);
        const kopf = document.createElement('div');
        kopf.className = 'erzaehl-gruppen-kopf';
        const anlegen = dokumentKnopf('erzaehl-gruppe-anlegen', '🧩 Anlässe zu einem Oberanlass zusammenlegen',
            'Mehrere Anlässe auswählen und zu einem Oberanlass zusammenlegen');
        anlegen.addEventListener('click', () => (auswahl ? auswahlAus() : auswahlStarten('neu')));
        kopf.appendChild(anlegen);
        sektion.appendChild(kopf);
    }

    /** Baut eine kompakte Oberanlass-Zeile für die Frontansicht (Optik wie ein normaler Anlass). */
    function gruppenKarteBauen(g) {
        const zeile = document.createElement('button');
        zeile.type = 'button';
        zeile.id = 'erzaehl-gruppe-' + g.gruppe_id;
        zeile.className = 'erzaehl-row erzaehl-gruppe-row';
        zeile.setAttribute('data-gruppe-id', g.gruppe_id || '');
        zeile.setAttribute('role', 'listitem');

        const titel = document.createElement('div');
        titel.className = 'erzaehl-row-titel';
        const zeichen = document.createElement('span');
        zeichen.className = 'erzaehl-gruppe-zeichen';
        zeichen.textContent = '🧩 ';
        zeichen.title = 'Anlassgruppe (Oberanlass)';
        const titelText = document.createElement('span');
        titelText.textContent = g.titel || '(ohne Titel)';
        titel.appendChild(zeichen);
        titel.appendChild(titelText);
        zeile.appendChild(titel);

        const meta = document.createElement('div');
        meta.className = 'erzaehl-row-meta';
        const anzahlWert = g.anzahl || (g.kennungen || []).length || 0;
        const teile = [];
        const jahr = gruppenJahrFuer(g);
        if (jahr) teile.push(String(jahr));
        const anzahlSpan = document.createElement('span');
        anzahlSpan.className = 'erzaehl-gruppe-anzahl';
        anzahlSpan.textContent = `${anzahlWert} Unteranlass${anzahlWert === 1 ? '' : 'e'}`;
        if (teile.length) {
            meta.appendChild(document.createTextNode(teile.join(' · ') + ' · '));
        }
        meta.appendChild(anzahlSpan);
        if (g.notiz || g.geschichte) {
            const marker = document.createElement('span');
            marker.className = 'erzaehl-row-marker';
            marker.textContent = g.geschichte ? '✎✨' : '✎';
            meta.appendChild(document.createTextNode(' · '));
            meta.appendChild(marker);
        }
        zeile.appendChild(meta);

        zeile.addEventListener('click', () => {
            if (auswahl) {
                meldungOben('Bitte für die Auswahl einzelne Anlässe antippen.');
                return;
            }
            oberanlassOeffnen(g.gruppe_id);
        });
        return zeile;
    }

    /** Öffnet die eigene Überanlass-Ansicht mit Notizen, Anlassbeschreibung und Unteranlass-Vorschauen. */
    async function oberanlassOeffnen(gruppeId, opts = {}) {
        if (!gruppeId) return;
        const lauf = ++zustand.oberanlassLauf;
        const vonListe = ebeneJetzt() === 'liste';
        const listeSpalte = el('erzaehl-liste-spalte');
        const diashowSpalte = el('erzaehl-diashow-spalte');

        let daten;
        try {
            daten = await jsonHolen(
                `/api/erzaehlen/anlassgruppen/${encodeURIComponent(gruppeId)}/vorschau?max_bilder=${VORSCHAU_MAX_BILDER}`
            );
        } catch (_e) {
            daten = { ok: false, error: 'Verbindung zum Backend fehlgeschlagen.' };
        }
        if (lauf !== zustand.oberanlassLauf) return;

        if (!daten || daten.ok !== true || !daten.gruppe) {
            meldungOben((daten && (daten.detail || daten.error || daten.fehler)) || 'Oberanlass nicht verfügbar.');
            return;
        }

        const g = daten.gruppe;
        const idx = gruppenDaten.findIndex((x) => x && x.gruppe_id === g.gruppe_id);
        if (idx >= 0) gruppenDaten[idx] = Object.assign({}, gruppenDaten[idx], g);

        entwurfSichern();
        zustand.aktuellesEreignis = null;
        zustand.detail = null;
        zustand.rueckwegOberanlass = null;
        zustand.direktAusOberanlass = false;
        zustand.aktuellerOberanlass = g.gruppe_id;
        zustand.oberanlassDaten = daten;
        entwurfHolen('oberanlass:' + g.gruppe_id);
        if (vonListe && !opts.ohneVerlauf) verlaufRein('oberanlass');
        anlassHinweis('');

        if (listeSpalte) listeSpalte.hidden = window.matchMedia && window.matchMedia('(max-width: 768px)').matches;
        if (diashowSpalte) diashowSpalte.hidden = false;

        objekteFreigeben();
        rasterFreigeben();
        ansichtUmschalten('oberanlass');
        titelBearbeitenSchliessen();
        titelAnzeigen();
        if (diashowSpalte) diashowSpalte.scrollTop = 0;
        listeMarkieren();
        anlassNavAktualisieren();
        oberanlassZeichnen(daten);
    }

    function oberanlassGeschichteBlockAktualisieren(g) {
        const block = el('erzaehl-oberanlass-geschichte');
        const textEl = el('erzaehl-oberanlass-geschichte-text');
        const datenEl = el('erzaehl-oberanlass-geschichte-daten');
        const text = g && typeof g.geschichte === 'string' ? g.geschichte.trim() : '';
        if (textEl) textEl.textContent = text;
        if (block) block.hidden = !text;
        if (datenEl && !text) datenEl.hidden = true;
    }

    /** Rendert Notizen, Beschreibung, Tage und die max.-8-Bilder-Vorschauen aller Unteranlässe. */
    function oberanlassZeichnen(daten) {
        if (!daten || !daten.gruppe) return;
        const g = daten.gruppe;
        const unter = Array.isArray(daten.unteranlaesse) ? daten.unteranlaesse : [];
        const gesamtBilder = Number(daten.gesamt_bilder) || 0;

        const kopf = el('erzaehl-oberanlass-kopf');
        if (kopf) {
            kopf.textContent = `${unter.length} Unteranlass${unter.length === 1 ? '' : 'e'} · ${gesamtBilder} Bild${gesamtBilder === 1 ? '' : 'er'} · Antippen eines Bildes öffnet direkt den Unteranlass`;
        }

        oberanlassGeschichteBlockAktualisieren(g);

        const notizBox = el('erzaehl-oberanlass-notiz-box');
        if (notizBox) {
            notizBox.textContent = '';
            const nKopf = document.createElement('div');
            nKopf.className = 'erzaehl-gruppe-notiz-titel';
            nKopf.textContent = '📝 Notizen zum gesamten Oberanlass';
            const nText = document.createElement('div');
            nText.className = 'erzaehl-gruppe-notiz-text';
            nText.textContent = g.notiz ? g.notiz : '(hier tippen oder unten im Eingabefeld schreiben …)';
            nText.title = 'Antippen, um die Notiz zum Oberanlass zu bearbeiten';
            nText.addEventListener('click', (ev) => {
                ev.stopPropagation();
                gruppenNotizEditieren(g, notizBox, nText);
            });
            notizBox.appendChild(nKopf);
            notizBox.appendChild(nText);
        }

        const tageBox = el('erzaehl-oberanlass-tage');
        if (tageBox) {
            tageBox.textContent = '';
            const tagKopf = document.createElement('div');
            tagKopf.className = 'erzaehl-gruppe-tage-titel';
            tagKopf.textContent = `📅 Tage (${(g.tage || []).length})`;
            tageBox.appendChild(tagKopf);
            (g.tage || []).forEach((tag) => { tageBox.appendChild(gruppenTagZeile(g, tag)); });
        }

        const container = el('erzaehl-oberanlass-unteranlaesse');
        if (!container) return;
        container.textContent = '';
        if (!unter.length) {
            const leer = document.createElement('p');
            leer.className = 'sheet-note';
            leer.textContent = 'Dieser Oberanlass enthält noch keine Unteranlässe.';
            container.appendChild(leer);
            return;
        }

        const kacheln = [];
        unter.forEach((u) => {
            const karte = document.createElement('div');
            karte.className = 'erzaehl-unteranlass-karte';
            karte.setAttribute('data-unteranlass', String(u.kennung || ''));
            karte.setAttribute('role', 'listitem');

            const kopfZeile = document.createElement('div');
            kopfZeile.className = 'erzaehl-unteranlass-kopf';

            const titelKnopf = document.createElement('button');
            titelKnopf.type = 'button';
            titelKnopf.id = 'erzaehl-unteranlass-' + u.kennung;
            titelKnopf.className = 'erzaehl-unteranlass-titel-btn';
            const titelName = document.createElement('span');
            titelName.className = 'erzaehl-unteranlass-titel';
            titelName.textContent = u.titel || String(u.kennung || '');
            const titelMeta = document.createElement('span');
            titelMeta.className = 'erzaehl-unteranlass-meta';
            const metaTeile = [];
            if (u.datum) metaTeile.push(tagDatumDeutsch(u.datum));
            const anz = Number(u.anzahl_dateien) || 0;
            metaTeile.push(`${anz} Bild${anz === 1 ? '' : 'er'}`);
            titelMeta.textContent = metaTeile.join(' · ');
            titelKnopf.appendChild(titelName);
            titelKnopf.appendChild(titelMeta);
            titelKnopf.title = 'Diesen Unteranlass öffnen (Anlassgeschichte & alle Bilder)';
            titelKnopf.addEventListener('click', (ev) => {
                ev.stopPropagation();
                ereignisOeffnen(u.kennung, undefined, { herkunftOberanlass: g.gruppe_id });
            });

            const aktionen = document.createElement('span');
            aktionen.className = 'erzaehl-unteranlass-aktionen';
            const auf = dokumentKnopf('erzaehl-gruppe-kind-' + u.kennung, '↗', 'Diesen Unteranlass öffnen');
            auf.addEventListener('click', (ev) => {
                ev.stopPropagation();
                ereignisOeffnen(u.kennung, undefined, { herkunftOberanlass: g.gruppe_id });
            });
            const verschieben = dokumentKnopf('erzaehl-gruppe-verschieben-' + u.kennung, '↪',
                'Diesen Unteranlass in einen anderen Oberanlass verschieben');
            verschieben.addEventListener('click', (ev) => {
                ev.stopPropagation();
                gruppenVerschiebenFormular(g, u.kennung, karte);
            });
            const raus = dokumentKnopf('erzaehl-gruppe-raus-' + u.kennung, '✕',
                'Aus dem Oberanlass entfernen (bleibt als eigener Anlass erhalten)');
            raus.addEventListener('click', (ev) => {
                ev.stopPropagation();
                gruppeUnteranlassEntfernen(g.gruppe_id, u.kennung);
            });
            aktionen.appendChild(auf);
            aktionen.appendChild(verschieben);
            aktionen.appendChild(raus);

            kopfZeile.appendChild(titelKnopf);
            kopfZeile.appendChild(aktionen);
            karte.appendChild(kopfZeile);

            const vorschau = Array.isArray(u.vorschau_dateien)
                ? u.vorschau_dateien.slice(0, VORSCHAU_MAX_BILDER) : [];
            if (vorschau.length) {
                const raster = document.createElement('div');
                raster.className = 'erzaehl-unteranlass-vorschau';
                raster.setAttribute('role', 'list');
                vorschau.forEach((fid, idx) => {
                    const kachel = document.createElement('button');
                    kachel.type = 'button';
                    kachel.className = 'erzaehl-kachel erzaehl-gruppe-kachel';
                    kachel.setAttribute('data-datei', String(fid));
                    kachel.setAttribute('role', 'listitem');
                    kachel.setAttribute(
                        'aria-label',
                        `Bild ${idx + 1} aus „${u.titel || u.kennung}“ direkt öffnen`
                    );
                    const bildBox = document.createElement('div');
                    bildBox.className = 'erzaehl-kachel-bild';
                    kachel.appendChild(bildBox);
                    kachel.addEventListener('click', (ev) => {
                        ev.stopPropagation();
                        ereignisBildDirektOeffnen(String(u.kennung), idx, g.gruppe_id);
                    });
                    raster.appendChild(kachel);
                    kacheln.push(kachel);
                });
                karte.appendChild(raster);
                if (anz > vorschau.length) {
                    const mehr = dokumentKnopf(
                        'erzaehl-unteranlass-mehr-' + u.kennung,
                        `＋ ${anz - vorschau.length} weitere Bilder (Unteranlass öffnen)`,
                        'Alle Bilder dieses Unteranlasses öffnen'
                    );
                    mehr.className = 'erzaehl-steuer-btn erzaehl-unteranlass-mehr';
                    mehr.addEventListener('click', (ev) => {
                        ev.stopPropagation();
                        ereignisOeffnen(u.kennung, undefined, { herkunftOberanlass: g.gruppe_id });
                    });
                    karte.appendChild(mehr);
                }
            } else {
                const leer = document.createElement('div');
                leer.className = 'erzaehl-unteranlass-leer';
                leer.textContent = 'Keine Bilder in diesem Unteranlass.';
                karte.appendChild(leer);
            }

            container.appendChild(karte);
        });

        if (typeof IntersectionObserver === 'function') {
            const beobachter = new IntersectionObserver((eintraege) => {
                eintraege.forEach((e) => {
                    if (!e.isIntersecting) return;
                    beobachter.unobserve(e.target);
                    kachelLaden(e.target);
                });
            }, { rootMargin: '300px' });
            zustand.rasterBeobachter = beobachter;
            kacheln.forEach((k) => beobachter.observe(k));
        } else {
            kacheln.forEach(kachelLaden);
        }
    }

    /** Erzeugt die Anlassbeschreibung über den gesamten offenen Oberanlass (append-only). */
    async function oberanlassGeschichteErstellen() {
        const gid = zustand.aktuellerOberanlass;
        if (!gid) return;
        const btn = el('erzaehl-oberanlass-geschichte-btn');
        const altText = btn ? btn.textContent : '✨ Anlassbeschreibung';
        if (btn) { btn.disabled = true; btn.textContent = '✨ Generiere…'; }
        anlassHinweis('Erstelle Anlassbeschreibung für den Oberanlass…');
        try {
            audioVorabFreischalten();
            const feld = el('erzaehl-text');
            if (feld && feld.value.trim()) {
                const notizGespeichert = await geschichteSpeichern();
                if (!notizGespeichert) {
                    anlassHinweis('Die Notiz konnte nicht gespeichert werden.');
                    return;
                }
            }
            const res = await jsonSenden(
                `/api/erzaehlen/anlassgruppen/${encodeURIComponent(gid)}/geschichte`,
                { perspektive: zustand.perspektive || 'ich' }
            );
            if (!(res && res.ok === true && res.geschichte)) {
                const grund = res && (res.detail || res.error || res.fehler);
                anlassHinweis(`Anlassbeschreibung fehlgeschlagen: ${grund || 'Unbekannter Fehler'}`);
                return;
            }
            if (zustand.aktuellerOberanlass !== gid) return;
            if (zustand.oberanlassDaten) {
                zustand.oberanlassDaten.gruppe = res.gruppe || Object.assign(
                    {}, zustand.oberanlassDaten.gruppe,
                    { geschichte: res.geschichte, geschichte_perspektive: res.perspektive }
                );
                oberanlassGeschichteBlockAktualisieren(zustand.oberanlassDaten.gruppe);
            }
            const idx = gruppenDaten.findIndex((x) => x && x.gruppe_id === gid);
            if (idx >= 0 && res.gruppe) gruppenDaten[idx] = Object.assign({}, gruppenDaten[idx], res.gruppe);
            ereignislisteZeichnen();
            const datenZeile = el('erzaehl-oberanlass-geschichte-daten');
            if (datenZeile && res.daten) {
                datenZeile.textContent = erzaehlDatenZeile(res.daten);
                datenZeile.hidden = !datenZeile.textContent;
            }
            anlassHinweis('Anlassbeschreibung erstellt und gespeichert.');
            await vorlesenText(res.geschichte, el('erzaehl-oberanlass-geschichte-vorlesen'));
        } catch (e) {
            anlassHinweis(`Netzwerkfehler bei Anlassbeschreibung: ${e && e.message ? e.message : e}`);
        } finally {
            if (btn) { btn.disabled = false; btn.textContent = altText; }
        }
    }

    function dokumentKnopf(id, text, titel) {
        const knopf = document.createElement('button');
        knopf.type = 'button';
        knopf.id = id;
        knopf.className = 'erzaehl-steuer-btn';
        knopf.textContent = text;
        if (titel) knopf.title = titel;
        return knopf;
    }

    function auswahlStarten(modus, zielGruppe) {
        auswahl = { kennungen: [], modus: modus || 'neu', ziel: zielGruppe || null };
        auswahlLeisteZeichnen();
        auswahlMarkieren();
    }

    function auswahlAus() {
        auswahl = null;
        const leiste = gruppenEl('erzaehl-gruppen-auswahl');
        if (leiste) leiste.hidden = true;
        auswahlMarkieren();
    }

    function auswahlUmschalten(kennung) {
        if (!auswahl || !kennung) return;
        const i = auswahl.kennungen.indexOf(kennung);
        if (i >= 0) auswahl.kennungen.splice(i, 1);
        else auswahl.kennungen.push(kennung);
        auswahlLeisteZeichnen();
        auswahlMeldung('');
        auswahlMarkieren();
    }

    function auswahlMarkieren() {
        document.querySelectorAll('#erzaehl-liste .erzaehl-row').forEach((zeile) => {
            const k = zeile.getAttribute('data-kennung') || '';
            const drin = !!(auswahl && auswahl.kennungen.indexOf(k) >= 0);
            zeile.classList.toggle('erzaehl-row-gewaehlt', drin);
        });
    }

    function auswahlLeisteZeichnen() {
        const leiste = gruppenEl('erzaehl-gruppen-auswahl');
        const text = gruppenEl('erzaehl-gruppen-auswahl-text');
        const knoepfe = gruppenEl('erzaehl-gruppen-auswahl-knoepfe');
        if (!leiste || !text || !knoepfe) return;
        knoepfe.textContent = '';
        if (!auswahl) { leiste.hidden = true; return; }
        leiste.hidden = false;
        if (!gruppenEl('erzaehl-gruppen-auswahl-meldung')) {
            const m = document.createElement('span');
            m.id = 'erzaehl-gruppen-auswahl-meldung';
            m.className = 'erzaehl-gruppen-auswahl-meldung';
            m.setAttribute('aria-live', 'polite');
            leiste.insertBefore(m, leiste.firstChild);
        }
        const zielName = auswahl.ziel ? ((gruppenDaten.find((g) => g.gruppe_id === auswahl.ziel) || {}).titel || auswahl.ziel) : '';
        text.textContent = auswahl.modus === 'ziel'
            ? `Zu „${zielName}": ${auswahl.kennungen.length} Anlass${auswahl.kennungen.length === 1 ? '' : 'e'} ausgewählt`
            : `${auswahl.kennungen.length} Anlass${auswahl.kennungen.length === 1 ? '' : 'e'} ausgewählt`;
        if (auswahl.modus === 'ziel') {
            const ok = dokumentKnopf('erzaehl-gruppen-hinzu-ok', '↳ Hinzufügen',
                'Die ausgewählten Anlässe in diesen Oberanlass aufnehmen');
            ok.disabled = !auswahl.kennungen.length;
            ok.addEventListener('click', gruppeHinzufuegen);
            knoepfe.appendChild(ok);
        } else {
            const feld = document.createElement('input');
            feld.type = 'text';
            feld.id = 'erzaehl-gruppe-titel';
            feld.maxLength = 120;
            feld.placeholder = 'Name des Oberanlasses (z. B. Mallorca Urlaub 2003)';
            knoepfe.appendChild(feld);
            const ok = dokumentKnopf('erzaehl-gruppen-neu-ok', '✓ Zusammenlegen',
                'Die ausgewählten Anlässe zu einem Oberanlass zusammenlegen');
            ok.disabled = !auswahl.kennungen.length;
            ok.addEventListener('click', gruppeNeuAnlegen);
            knoepfe.appendChild(ok);
        }
        const aus = dokumentKnopf('erzaehl-gruppen-aus', 'Abbrechen', 'Auswahl beenden');
        aus.addEventListener('click', auswahlAus);
        knoepfe.appendChild(aus);
    }

    async function gruppeSenden(koerper, fehlerZiel) {
        const melden = (fehlerZiel === 'auswahl') ? auswahlMeldung : meldungOben;
        try {
            const antwort = await fetch('/api/erzaehlen/anlassgruppen', {
                method: 'POST', credentials: 'same-origin', cache: 'no-store',
                headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(koerper),
            });
            const daten = await antwort.json().catch(() => null);
            if (!daten || daten.ok !== true) {
                melden((daten && (daten.error || daten.detail)) || 'Speichern fehlgeschlagen.');
                return false;
            }
            return true;
        } catch (_e) {
            melden('Verbindung zum Backend fehlgeschlagen.');
            return false;
        }
    }

    /** Meldung direkt in der Auswahl-Leiste (immer sichtbar, 15.11.2026). */
    function auswahlMeldung(text) {
        const m = gruppenEl('erzaehl-gruppen-auswahl-meldung');
        if (m) m.textContent = text || '';
    }

    async function gruppeNeuAnlegen() {
        if (!auswahl || !auswahl.kennungen.length) return;
        const feld = gruppenEl('erzaehl-gruppe-titel');
        const titel = feld ? feld.value.trim() : '';
        if (!titel) { auswahlMeldung('Bitte einen Namen für den Oberanlass eingeben.'); return; }
        const gleich = gruppenDaten.find((g) => (g.kennungen || []).length === auswahl.kennungen.length
            && auswahl.kennungen.every((k) => (g.kennungen || []).indexOf(k) >= 0));
        if (gleich) {
            auswahlMeldung(`Diese Anlässe sind schon zusammen — „${gleich.titel}": siehe oben.`);
            return;
        }
        const ok = await gruppeSenden({ titel: titel, kennungen: auswahl.kennungen.slice() }, 'auswahl');
        if (ok) { auswahlAus(); await gruppenLaden(); meldungOben(`Oberanlass „${titel}" angelegt — er steht jetzt oben in der Liste.`); }
    }

    async function gruppeHinzufuegen() {
        if (!auswahl || !auswahl.ziel || !auswahl.kennungen.length) return;
        const zielId = auswahl.ziel;
        const g = gruppenDaten.find((x) => x.gruppe_id === zielId);
        if (!g) { meldungOben('Der Oberanlass ist nicht mehr da — bitte neu laden.'); return; }
        const alle = (g.kennungen || []).slice();
        auswahl.kennungen.forEach((k) => { if (alle.indexOf(k) < 0) alle.push(k); });
        const ok = await gruppeSenden({ titel: g.titel, kennungen: alle, gruppe_id: g.gruppe_id });
        if (ok) {
            auswahlAus();
            await gruppenLaden();
            if (zustand.aktuellerOberanlass === zielId) await oberanlassOeffnen(zielId, { ohneVerlauf: true });
            meldungOben(`Zu „${g.titel}" hinzugefügt.`);
        }
    }

    async function gruppeUnteranlassEntfernen(gruppeId, kennung) {
        const g = gruppenDaten.find((x) => x.gruppe_id === gruppeId);
        if (!g) return;
        const rest = (g.kennungen || []).filter((k) => String(k) !== String(kennung));
        if (!rest.length) {
            meldungOben('Der letzte Unteranlass bleibt drin — so bleibt der Oberanlass erhalten.');
            return;
        }
        const ok = await gruppeSenden({ titel: g.titel, kennungen: rest, gruppe_id: g.gruppe_id });
        if (ok) {
            await gruppenLaden();
            if (zustand.aktuellerOberanlass === gruppeId) await oberanlassOeffnen(gruppeId, { ohneVerlauf: true });
        }
    }

    /** Notiz zum gesamten Oberanlass bearbeiten — append-only über gruppeSenden. */
    function gruppenNotizEditieren(g, box, textEl) {
        if (box.querySelector('.erzaehl-gruppe-notiz-feld')) return;
        const feld = document.createElement('textarea');
        feld.className = 'erzaehl-gruppe-notiz-feld';
        feld.maxLength = 2000;
        feld.rows = 3;
        feld.value = g.notiz || '';
        const ok = dokumentKnopf('erzaehl-gruppe-notiz-ok', '✓ Speichern', 'Notiz zum Oberanlass speichern');
        const ab = dokumentKnopf('erzaehl-gruppe-notiz-ab', 'Abbrechen', 'Bearbeiten abbrechen');
        const uebernehmen = async (ev) => {
            ev.stopPropagation();
            const gespeichert = await gruppeSenden({ titel: g.titel, kennungen: (g.kennungen || []).slice(),
                tage: g.tage || [], notiz: feld.value.trim(), gruppe_id: g.gruppe_id });
            if (gespeichert) {
                await gruppenLaden();
                if (zustand.aktuellerOberanlass === g.gruppe_id) await oberanlassOeffnen(g.gruppe_id, { ohneVerlauf: true });
                meldungOben('Notiz zum Oberanlass gespeichert.');
            }
        };
        ok.addEventListener('click', uebernehmen);
        ab.addEventListener('click', (ev) => {
            ev.stopPropagation();
            feld.remove(); ok.remove(); ab.remove();
            textEl.hidden = false;
        });
        [feld, ok, ab].forEach((e2) => { e2.addEventListener('click', (ev) => ev.stopPropagation()); });
        box.appendChild(feld);
        box.appendChild(ok);
        box.appendChild(ab);
        textEl.hidden = true;
        feld.focus();
    }

    async function gruppeAufloesen(g) {
        try {
            const antwort = await fetch(`/api/erzaehlen/anlassgruppen/${encodeURIComponent(g.gruppe_id)}/aufloesen`, {
                method: 'POST', credentials: 'same-origin', cache: 'no-store',
            });
            const daten = await antwort.json().catch(() => null);
            if (!daten || daten.ok !== true) {
                meldungOben((daten && (daten.error || daten.detail)) || 'Auflösen fehlgeschlagen.');
                return;
            }
            if (zustand.aktuellerOberanlass === g.gruppe_id) zurZurListe();
            await gruppenLaden();
            meldungOben(`Oberanlass „${g.titel}" aufgelöst — die Anlässe sind alle noch da.`);
        } catch (_e) {
            meldungOben('Verbindung zum Backend fehlgeschlagen.');
        }
    }

    // ---- Unteranlass verschieben (B5, 15.11.2026) ---------------------
    function gruppenVerschiebenFormular(g, kennung, zeile) {
        if (zeile.querySelector('.erzaehl-gruppe-verschieben-form')) return;
        const andere = gruppenDaten.filter((x) => x.gruppe_id !== g.gruppe_id);
        if (!andere.length) { meldungOben('Es gibt noch keinen anderen Oberanlass.'); return; }
        const form = document.createElement('div');
        form.className = 'erzaehl-gruppe-verschieben-form';
        const wahl = document.createElement('select');
        wahl.id = 'erzaehl-gruppe-verschieben-ziel';
        andere.forEach((x) => {
            const opt = document.createElement('option');
            opt.value = x.gruppe_id;
            opt.textContent = x.titel || x.gruppe_id;
            wahl.appendChild(opt);
        });
        const ok = dokumentKnopf('erzaehl-gruppe-verschieben-ok', '↪ Verschieben', 'In den gewählten Oberanlass verschieben');
        ok.addEventListener('click', async (ev) => {
            ev.stopPropagation();
            await gruppenVerschieben(g, kennung, wahl.value);
        });
        const ab = dokumentKnopf('erzaehl-gruppe-verschieben-ab', 'Abbrechen', '');
        ab.addEventListener('click', (ev) => { ev.stopPropagation(); form.remove(); });
        [wahl, ok, ab].forEach((e2) => e2.addEventListener('click', (ev) => ev.stopPropagation()));
        form.appendChild(wahl); form.appendChild(ok); form.appendChild(ab);
        zeile.appendChild(form);
    }

    async function gruppenVerschieben(quelle, kennung, zielId) {
        const ziel = gruppenDaten.find((x) => x.gruppe_id === zielId);
        if (!ziel) { meldungOben('Der Ziel-Oberanlass ist nicht mehr da.'); return; }
        const restQuelle = (quelle.kennungen || []).filter((k) => String(k) !== String(kennung));
        if (!restQuelle.length) {
            meldungOben('Der letzte Unteranlass bleibt im Oberanlass — sonst wäre er leer.');
            return;
        }
        const neueZiel = (ziel.kennungen || []).slice();
        if (neueZiel.indexOf(kennung) < 0) neueZiel.push(kennung);
        const okZiel = await gruppeSenden({ titel: ziel.titel, kennungen: neueZiel, tage: ziel.tage || [], gruppe_id: ziel.gruppe_id });
        if (!okZiel) return;
        const okQuelle = await gruppeSenden({ titel: quelle.titel, kennungen: restQuelle, tage: quelle.tage || [], gruppe_id: quelle.gruppe_id });
        if (okQuelle) {
            await gruppenLaden();
            if (zustand.aktuellerOberanlass === quelle.gruppe_id) await oberanlassOeffnen(quelle.gruppe_id, { ohneVerlauf: true });
            meldungOben(`In „${ziel.titel}" verschoben.`);
        } else {
            meldungOben(`Achtung: im Ziel ergänzt, aus „${quelle.titel}" aber noch nicht entfernt — bitte noch einmal verschieben.`);
        }
    }

    // ---- Aus dem Anlass heraus zu einem anderen (15.11.2026) ------------
    function anlassHinweis(text) {
        const h = el('erzaehl-hinweis');
        if (h) h.textContent = text || '';
    }

    function anlassHinzuOeffnen() {
        const kennung = zustand.aktuellesEreignis;
        const wahl = el('erzaehl-anlass-hinzu-wahl');
        if (!wahl || !kennung) return;
        wahl.textContent = '';
        const kopf = document.createElement('div');
        kopf.className = 'erzaehl-anlass-hinzu-kopf';
        kopf.textContent = 'Wohin gehört dieser Anlass? Er wird dort ein Teilanlass.';
        wahl.appendChild(kopf);
        const andere = (zustand.ereignisse || []).filter((e) => String(e.kennung) !== String(kennung));
        if (!andere.length) {
            const leer = document.createElement('div');
            leer.className = 'erzaehl-anlass-hinzu-zeile';
            leer.textContent = 'Kein anderer Anlass geladen — erst in der Liste blättern.';
            wahl.appendChild(leer);
        }
        andere.slice(0, 60).forEach((e) => {
            const zeile = dokumentKnopf('erzaehl-anlass-hinzu-' + (e.kennung || ''), '', 'Zu diesem Anlass hinzufügen');
            zeile.className = 'erzaehl-anlass-hinzu-zeile';
            zeile.textContent = erzaehlTitel(e);
            zeile.addEventListener('click', () => anlassZuAnlassHinzufuegen(String(e.kennung)));
            wahl.appendChild(zeile);
        });
        const ab = dokumentKnopf('erzaehl-anlass-hinzu-ab', 'Abbrechen', 'Auswahl schließen');
        ab.addEventListener('click', () => { wahl.hidden = true; wahl.textContent = ''; });
        wahl.appendChild(ab);
        wahl.hidden = false;
    }

    async function anlassZuAnlassHinzufuegen(zielKennung) {
        const quelle = zustand.aktuellesEreignis;
        const wahl = el('erzaehl-anlass-hinzu-wahl');
        if (!quelle || !zielKennung) return;
        await gruppenLaden();
        const zielTitel = (() => {
            const t = (zustand.ereignisse || []).find((e) => String(e.kennung) === zielKennung);
            return t ? erzaehlTitel(t) : zielKennung;
        })();
        const gruppeMitQuelle = gruppenDaten.find((g) => (g.kennungen || []).some((k) => String(k) === String(quelle)));
        const gruppeMitZiel = gruppenDaten.find((g) => (g.kennungen || []).some((k) => String(k) === zielKennung));
        if (gruppeMitQuelle && gruppeMitZiel && gruppeMitQuelle.gruppe_id === gruppeMitZiel.gruppe_id) {
            anlassHinweis('Die beiden sind schon im selben Oberanlass.');
            if (wahl) { wahl.hidden = true; wahl.textContent = ''; }
            return;
        }
        const zielGruppe = gruppeMitZiel || gruppeMitQuelle;
        if (zielGruppe) {
            const alle = (zielGruppe.kennungen || []).slice();
            [quelle, zielKennung].forEach((k) => { if (alle.indexOf(k) < 0) alle.push(k); });
            const ok = await gruppeSenden({ titel: zielGruppe.titel, kennungen: alle, tage: zielGruppe.tage || [],
                gruppe_id: zielGruppe.gruppe_id });
            if (ok) {
                await gruppenLaden();
                anlassHinweis(`Beide sind jetzt Teilanlässe von „${zielGruppe.titel}".`);
                if (wahl) { wahl.hidden = true; wahl.textContent = ''; }
            }
            return;
        }
        const ok = await gruppeSenden({ titel: zielTitel, kennungen: [zielKennung, quelle] });
        if (ok) {
            await gruppenLaden();
            anlassHinweis(`Oberanlass „${zielTitel}" angelegt — dieser Anlass ist jetzt ein Teilanlass darin.`);
            if (wahl) { wahl.hidden = true; wahl.textContent = ''; }
        }
    }

    // ---- Tage im Oberanlass (B4, 15.11.2026) --------------------------
    function tagDatumDeutsch(datum) {
        const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(datum || ''));
        return m ? `${m[3]}.${m[2]}.${m[1]}` : String(datum || 'ohne Datum');
    }

    function gruppenTagZeile(g, tag) {
        const zeile = document.createElement('div');
        zeile.className = 'erzaehl-gruppe-tag';
        const datum = document.createElement('span');
        datum.className = 'erzaehl-gruppe-tag-datum';
        datum.textContent = tagDatumDeutsch(tag.datum);
        const titel = document.createElement('span');
        titel.className = 'erzaehl-gruppe-tag-titel';
        titel.textContent = tag.titel || '';
        const notiz = document.createElement('span');
        notiz.className = 'erzaehl-gruppe-tag-notiz';
        notiz.textContent = tag.notiz ? tag.notiz : '(Erinnerung eintragen …)';
        notiz.title = 'Antippen, um die Erinnerung zu bearbeiten';
        notiz.addEventListener('click', (ev) => { ev.stopPropagation(); gruppenTagNotizEditieren(g, tag, zeile, notiz); });
        const raus = dokumentKnopf('erzaehl-gruppe-tag-raus-' + (tag.datum || 'x'), '✕', 'Diesen Tag entfernen');
        raus.addEventListener('click', (ev) => { ev.stopPropagation(); gruppenTagEntfernen(g, tag); });
        zeile.appendChild(datum);
        zeile.appendChild(titel);
        zeile.appendChild(notiz);
        zeile.appendChild(raus);
        return zeile;
    }

    async function gruppenTageSpeichern(g, tage) {
        const ok = await gruppeSenden({ titel: g.titel, kennungen: (g.kennungen || []).slice(),
            tage: tage, gruppe_id: g.gruppe_id });
        if (ok) {
            await gruppenLaden();
            if (zustand.aktuellerOberanlass === g.gruppe_id) await oberanlassOeffnen(g.gruppe_id, { ohneVerlauf: true });
        }
        return ok;
    }

    function gruppenTagFormular(g, box, knopf) {
        if (!box || box.querySelector('.erzaehl-gruppe-tag-form')) return;
        const form = document.createElement('div');
        form.className = 'erzaehl-gruppe-tag-form';
        const datum = document.createElement('input');
        datum.type = 'date';
        datum.id = 'erzaehl-tag-datum';
        const titel = document.createElement('input');
        titel.type = 'text';
        titel.id = 'erzaehl-tag-titel';
        titel.maxLength = 80;
        titel.placeholder = 'Was war an diesem Tag? (z. B. Strand)';
        const notiz = document.createElement('input');
        notiz.type = 'text';
        notiz.id = 'erzaehl-tag-notiz';
        notiz.maxLength = 500;
        notiz.placeholder = 'Erinnerung (optional)';
        const ok = dokumentKnopf('erzaehl-tag-ok', '✓', 'Tag speichern');
        ok.addEventListener('click', async (ev) => {
            ev.stopPropagation();
            const neu = (g.tage || []).slice();
            neu.push({ datum: datum.value || '', titel: titel.value.trim(), notiz: notiz.value.trim() });
            if (await gruppenTageSpeichern(g, neu)) meldungOben('Tag gespeichert.');
        });
        const ab = dokumentKnopf('erzaehl-tag-ab', 'Abbrechen', '');
        ab.addEventListener('click', (ev) => { ev.stopPropagation(); form.remove(); });
        [datum, titel, notiz, ok, ab].forEach((e2) => { e2.addEventListener('click', (ev) => ev.stopPropagation()); });
        form.appendChild(datum); form.appendChild(titel); form.appendChild(notiz);
        form.appendChild(ok); form.appendChild(ab);
        if (knopf && knopf.parentElement === box) box.insertBefore(form, knopf);
        else box.appendChild(form);
    }

    function gruppenTagNotizEditieren(g, tag, zeile, notizSpan) {
        if (zeile.querySelector('.erzaehl-gruppe-tag-notiz-feld')) return;
        const feld = document.createElement('input');
        feld.type = 'text';
        feld.className = 'erzaehl-gruppe-tag-notiz-feld';
        feld.maxLength = 500;
        feld.value = tag.notiz || '';
        const ok = dokumentKnopf('erzaehl-gruppe-tag-notiz-ok', '✓', 'Erinnerung speichern');
        const uebernehmen = async (ev) => {
            ev.stopPropagation();
            const neu = (g.tage || []).map((t) => (
                (t.datum === tag.datum && t.titel === tag.titel)
                    ? { datum: t.datum, titel: t.titel, notiz: feld.value.trim() } : t));
            if (await gruppenTageSpeichern(g, neu)) meldungOben('Erinnerung gespeichert.');
        };
        ok.addEventListener('click', uebernehmen);
        feld.addEventListener('keydown', (ev) => { if (ev.key === 'Enter') uebernehmen(ev); });
        zeile.insertBefore(feld, notizSpan);
        notizSpan.hidden = true;
        notizSpan.parentElement.appendChild(ok);
        feld.focus();
    }

    async function gruppenTagEntfernen(g, tag) {
        const rest = (g.tage || []).filter((t) => !(t.datum === tag.datum && t.titel === tag.titel));
        if (await gruppenTageSpeichern(g, rest)) meldungOben('Tag entfernt.');
    }

    // ---- Ereignis / Diashow ------------------------------------------

    async function ereignisOeffnen(kennung, richtung, opts) {
        if (!kennung) return;
        const opt = (opts && typeof opts === 'object') ? opts : {};
        const vonListe = ebeneJetzt() === 'liste';
        const vonOberanlass = ebeneJetzt() === 'oberanlass';
        const listeSpalte = el('erzaehl-liste-spalte');
        const diashowSpalte = el('erzaehl-diashow-spalte');
        const hinweis = el('erzaehl-hinweis');

        let daten;
        try {
            daten = await jsonHolen(`/api/erzaehlen/ereignisse/${encodeURIComponent(kennung)}`);
        } catch (_e) {
            daten = { ok: false, error: 'Verbindung zum Backend fehlgeschlagen.' };
        }

        if (!daten || daten.ok !== true) {
            if (hinweis) hinweis.textContent = (daten && daten.error) || 'Ereignis nicht verfügbar.';
            return;
        }

        entwurfSichern();
        zustand.aktuellesEreignis = kennung;
        zustand.detail = daten.ereignis;
        zustand.rueckwegOberanlass = opt.herkunftOberanlass || (opt.behalteOberanlass ? zustand.rueckwegOberanlass : null);
        zustand.direktAusOberanlass = Boolean(opt.direktAusOberanlass);
        zustand.aktuellerOberanlass = null;
        zustand.oberanlassDaten = null;
        zustand.oberanlassLauf++;
        const dateien = Array.isArray(zustand.detail && zustand.detail.datei_kennungen) ? zustand.detail.datei_kennungen : [];
        const startIdx = (typeof opt.bildIndex === 'number' && dateien.length) ? Math.max(0, Math.min(opt.bildIndex, dateien.length - 1)) : 0;
        const direktEinzel = opt.direktEinzel === true && dateien.length > 0;
        zustand.index = startIdx;
        zustand.ansicht = direktEinzel ? 'einzel' : 'uebersicht';
        entwurfHolen(kennung);
        if (vonListe) verlaufRein('anlass');
        else if (vonOberanlass) verlaufRein('anlass');
        if (direktEinzel) verlaufRein('bild');
        if (hinweis) hinweis.textContent = '';
        if (listeSpalte) listeSpalte.hidden = window.matchMedia && window.matchMedia('(max-width: 768px)').matches;
        if (diashowSpalte) diashowSpalte.hidden = false;

        objekteFreigeben();
        if (direktEinzel) {
            rasterAufbauen();
            ansichtUmschalten('einzel');
        } else {
            rasterAufbauen();
            ansichtUmschalten('uebersicht');
        }
        titelBearbeitenSchliessen();
        titelAnzeigen();
        if (diashowSpalte) diashowSpalte.scrollTop = 0;
        listeMarkieren();
        anlassNavAktualisieren();
        if (direktEinzel) bildZeigen();
        else einblenden(richtung);
        personenLaden(kennung);
        bilderInfoLaden(kennung);
        musikFuerAnlassLaden(kennung);
    }

    /** Öffnet aus einer Oberanlass-Vorschau sofort die Einzelbildansicht mit allen Bildern des Unteranlasses. */
    async function ereignisBildDirektOeffnen(kennung, bildIndex, herkunftOberanlass) {
        await ereignisOeffnen(kennung, undefined, {
            herkunftOberanlass: herkunftOberanlass,
            direktEinzel: true,
            direktAusOberanlass: true,
            bildIndex: bildIndex,
        });
    }

    function zurueckZumOberanlass(ohneVerlauf = false) {
        if (zustand.rueckwegOberanlass) {
            oberanlassOeffnen(zustand.rueckwegOberanlass, { ohneVerlauf: Boolean(ohneVerlauf) });
        } else {
            zurZurListe();
        }
    }

    // ---- Zwischen Anlässen blättern (#18, 07.10.2026) -------------------
    // In der Übersicht: ◀ ▶, Pfeiltasten, Wischen (Bildmitte) und Sprache
    // „weiter"/„zurück" wechseln den Anlass; in der Einzelansicht das Bild.

    function anlassNavAktualisieren() {
        const vor = el('erzaehl-anlass-vor');
        const weiter = el('erzaehl-anlass-weiter');
        const zaehler = el('erzaehl-anlass-zaehler');
        if (zustand.aktuellerOberanlass) {
            if (vor) vor.disabled = true;
            if (weiter) weiter.disabled = true;
            if (zaehler) zaehler.textContent = 'Oberanlass';
            return;
        }
        const nav = erzaehlAnlassNav(zustand.ereignisse.map((e) => e && e.kennung),
            zustand.aktuellesEreignis, zustand.ereignisGesamt);
        if (vor) vor.disabled = !nav.vor;
        if (weiter) weiter.disabled = !nav.weiter && !nav.mehrLaden;
        if (zaehler) zaehler.textContent = nav.text;
    }

    /** Offenen Anlass oder Oberanlass in der Liste hervorheben (am PC stehen beide nebeneinander). */
    function listeMarkieren() {
        const liste = el('erzaehl-liste');
        if (!liste) return;
        const aktuell = zustand.aktuellesEreignis ? String(zustand.aktuellesEreignis) : null;
        const aktuellOber = zustand.aktuellerOberanlass ? String(zustand.aktuellerOberanlass) : null;
        let treffer = null;
        liste.querySelectorAll('.erzaehl-row').forEach((zeile) => {
            const k = zeile.getAttribute('data-kennung');
            const gid = zeile.getAttribute('data-gruppe-id');
            const an = (aktuell !== null && k === aktuell)
                || (aktuellOber !== null && gid === aktuellOber);
            zeile.classList.toggle('aktiv', an);
            if (an) treffer = zeile;
        });
        if (treffer && typeof treffer.scrollIntoView === 'function') {
            try { treffer.scrollIntoView({ block: 'nearest' }); } catch (_e) { /* alte WebView */ }
        }
    }

    /** Kurzes Hereingleiten aus der Wischrichtung (Mikro-Animation). */
    function einblenden(richtung) {
        const uebersicht = el('erzaehl-uebersicht');
        if (!uebersicht || (richtung !== 1 && richtung !== -1)) return;
        uebersicht.classList.remove('erzaehl-rein-vor', 'erzaehl-rein-zurueck');
        void uebersicht.offsetWidth;          // Animation neu starten
        uebersicht.classList.add(richtung === 1 ? 'erzaehl-rein-vor' : 'erzaehl-rein-zurueck');
    }

    async function anlassSchritt(richtung) {
        if (!zustand.aktuellesEreignis || zustand.anlassWechsel) return;
        const r = richtung === -1 ? -1 : 1;
        zustand.anlassWechsel = true;
        try {
            const kennungen = () => zustand.ereignisse.map((e) => e && e.kennung);
            let nav = erzaehlAnlassNav(kennungen(), zustand.aktuellesEreignis, zustand.ereignisGesamt);
            if (r === 1 && !nav.weiter && nav.mehrLaden) {
                await ereignislisteLaden(true);           // Ende der geladenen Liste: nachladen
                nav = erzaehlAnlassNav(kennungen(), zustand.aktuellesEreignis, zustand.ereignisGesamt);
            }
            const ziel = r === 1 ? nav.weiter : nav.vor;
            if (!ziel) {
                const zaehler = el('erzaehl-anlass-zaehler');
                if (zaehler && nav.text) zaehler.textContent = (r === 1 ? 'Letzter' : 'Erster') + ' Anlass der Liste';
                return;
            }
            await ereignisOeffnen(ziel, r, { behalteOberanlass: true });
        } finally {
            zustand.anlassWechsel = false;
        }
    }

    /** Ein Schritt „weiter"/„zurück": Einzelansicht = Bild, Übersicht = Anlass. */
    function blaettern(richtung) {
        if (zustand.ansicht === 'einzel') diashowSchritt(richtung);
        else anlassSchritt(richtung);
    }

    // ---- Entwurf je Anlass ----------------------------------------------
    // Ohne das blieb ein halbfertiger Text beim Wechsel im Feld stehen und
    // wäre beim Speichern am FALSCHEN Anlass gelandet.

    function entwurfSichern() {
        const kennung = zustand.aktuellesEreignis
            || (zustand.aktuellerOberanlass ? ('oberanlass:' + zustand.aktuellerOberanlass) : null);
        if (!kennung) return;
        const feld = el('erzaehl-text');
        const e = {
            uebersicht: zustand.entwurf.uebersicht || '',
            einzel: zustand.entwurf.einzel || '',
            oberanlass: zustand.entwurf.oberanlass || '',
        };
        if (feld) e[zustand.ansicht] = feld.value;
        if (e.uebersicht.trim() || e.einzel.trim() || e.oberanlass.trim()) zustand.entwurfJeAnlass.set(kennung, e);
        else zustand.entwurfJeAnlass.delete(kennung);
    }

    function entwurfHolen(kennung) {
        const e = zustand.entwurfJeAnlass.get(kennung) || { uebersicht: '', einzel: '', oberanlass: '' };
        zustand.entwurf = { uebersicht: e.uebersicht || '', einzel: e.einzel || '', oberanlass: e.oberanlass || '' };
        const feld = el('erzaehl-text');
        if (feld) feld.value = zustand.entwurf[zustand.ansicht] || '';
    }

    /** Diktat, das erst nach einem Wechsel fertig wurde: in den Entwurf des
     *  Anlasses/der Ansicht, für die es gesprochen wurde — nicht ins neue Feld. */
    function entwurfAnhaengen(kennung, ansicht, text) {
        if (!kennung || !text) return;
        const anhaengen = (alt) => (alt && alt.trim() ? alt.trim() + ' ' + text : text);
        const offen = zustand.aktuellesEreignis
            || (zustand.aktuellerOberanlass ? ('oberanlass:' + zustand.aktuellerOberanlass) : null);
        if (kennung === offen) {
            zustand.entwurf[ansicht] = anhaengen(zustand.entwurf[ansicht]);
            return;
        }
        const e = zustand.entwurfJeAnlass.get(kennung) || { uebersicht: '', einzel: '', oberanlass: '' };
        e[ansicht] = anhaengen(e[ansicht]);
        zustand.entwurfJeAnlass.set(kennung, e);
    }

    const EBENEN = ['zu', 'liste', 'oberanlass', 'anlass', 'bild'];

    function ebeneJetzt() {
        if (!zustand.offen) return 'zu';
        if (zustand.aktuellerOberanlass && !zustand.aktuellesEreignis) return 'oberanlass';
        if (!zustand.aktuellesEreignis) return 'liste';
        return zustand.ansicht === 'einzel' ? 'bild' : 'anlass';
    }

    function verlaufStand() {
        try {
            const s = history.state;
            return (s && typeof s.erzaehlen === 'string') ? s.erzaehlen : 'zu';
        } catch (_e) {
            return 'zu';
        }
    }

    function verlaufRein(ebene) {
        try { history.pushState({ erzaehlen: ebene }, ''); } catch (_e) { /* ohne Verlauf: Knöpfe direkt */ }
    }

    function ebeneAnwenden(ziel) {
        if (ziel === 'zu') sheetSchliessen();
        else if (ziel === 'liste') zurZurListe();
        else if (ziel === 'oberanlass') zurueckZumOberanlass(true);
        else if (ziel === 'anlass' && zustand.ansicht === 'einzel') zurUebersicht();
    }

    /** Knöpfe „← Ereignisse"/„← Alle Bilder" und Escape: eine Ebene hoch —
     *  über den Verlauf, wenn der oberste Eintrag zur sichtbaren Ebene gehört
     *  (popstate erledigt den Rest), sonst direkt. */
    function ebeneHoch() {
        const jetzt = ebeneJetzt();
        if (jetzt === 'anlass' && zustand.rueckwegOberanlass) {
            if (verlaufStand() === 'anlass') {
                try { history.back(); return; } catch (_e) { /* direkt */ }
            }
            zurueckZumOberanlass(true);
            return;
        }
        if (jetzt !== 'zu' && verlaufStand() === jetzt) {
            try { history.back(); return; } catch (_e) { /* direkt weiter unten */ }
        }
        ebeneAnwenden(EBENEN[Math.max(0, EBENEN.indexOf(jetzt) - 1)]);
    }

    function verlaufZurueck(ev) {
        const ziel = (ev && ev.state && typeof ev.state.erzaehlen === 'string') ? ev.state.erzaehlen : 'zu';
        const tun = erzaehlZurueckEntscheiden(ziel, ebeneJetzt());
        if (tun === 'anwenden') ebeneAnwenden(ziel);
        else if (tun === 'weiter') { try { history.back(); } catch (_e) { /* Grundseite */ } }
    }

    /** ✕ und Klick daneben: Blatt sofort zu, eigene Einträge abbauen. */
    function sheetSchliessenMitVerlauf() {
        const rang = EBENEN.indexOf(verlaufStand());
        sheetSchliessen();
        if (rang > 0) { try { history.go(-rang); } catch (_e) { /* bleibt stehen, heilt beim nächsten Zurück */ } }
    }

    // ---- Eigener Titel (06.10.2026) ----------------------------------------
    // ✏️ öffnet das Eingabefeld; gespeichert wird nur anhängend am Server
    // (POST /ereignisse/{kennung}/titel). Leer = zurück zum automatischen Titel.

    function titelAnzeigen() {
        const ziel = el('erzaehl-titel');
        if (!ziel) return;
        if (zustand.aktuellerOberanlass && zustand.oberanlassDaten && zustand.oberanlassDaten.gruppe) {
            ziel.textContent = zustand.oberanlassDaten.gruppe.titel || '';
            return;
        }
        ziel.textContent = zustand.detail ? erzaehlTitel(zustand.detail) : '';
    }

    function titelBearbeitenOeffnen() {
        const block = el('erzaehl-titel-bearbeiten');
        const eingabe = el('erzaehl-titel-eingabe');
        const zurueck = el('erzaehl-titel-zuruecksetzen');
        if (!block || !eingabe) return;
        if (zustand.aktuellerOberanlass && zustand.oberanlassDaten && zustand.oberanlassDaten.gruppe) {
            eingabe.value = zustand.oberanlassDaten.gruppe.titel || '';
            if (zurueck) zurueck.hidden = true;
            block.hidden = false;
            eingabe.focus();
            try { eingabe.select(); } catch (_e) { /* ohne Auswahl auch gut */ }
            return;
        }
        if (!zustand.detail) return;
        eingabe.value = erzaehlTitel(zustand.detail);
        if (zurueck) {
            zurueck.hidden = !zustand.detail.titel_eigen;
            zurueck.textContent = '↺ Automatisch: ' + (zustand.detail.titel_automatisch || 'Ohne Titel');
        }
        block.hidden = false;
        eingabe.focus();
        try { eingabe.select(); } catch (_e) { /* ohne Auswahl auch gut */ }
    }

    function titelBearbeitenSchliessen() {
        const block = el('erzaehl-titel-bearbeiten');
        if (block) block.hidden = true;
    }

    async function titelSpeichern(name) {
        if (zustand.aktuellerOberanlass && zustand.oberanlassDaten && zustand.oberanlassDaten.gruppe) {
            const g = zustand.oberanlassDaten.gruppe;
            const sauber = erzaehlTitelSaeubern(name);
            if (!sauber) { anlassHinweis('Bitte einen Titel für den Oberanlass eingeben.'); return; }
            const ok = await gruppeSenden({
                titel: sauber,
                kennungen: (g.kennungen || []).slice(),
                tage: g.tage || [],
                gruppe_id: g.gruppe_id,
            });
            if (ok) {
                titelBearbeitenSchliessen();
                await gruppenLaden();
                await oberanlassOeffnen(g.gruppe_id, { ohneVerlauf: true });
            }
            return;
        }
        const kennung = zustand.aktuellesEreignis;
        const hinweis = el('erzaehl-hinweis');
        if (!kennung) return;
        let daten = {};
        let ok = false;
        try {
            const res = await fetch(`${apiBase()}/api/erzaehlen/ereignisse/${encodeURIComponent(kennung)}/titel`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ name: erzaehlTitelSaeubern(name) }),
            });
            daten = await res.json().catch(() => ({}));
            ok = res.ok && daten.ok === true;
        } catch (_e) {
            daten = { detail: 'Verbindung zum Backend fehlgeschlagen.' };
        }
        if (!ok) {
            if (hinweis) hinweis.textContent = daten.detail || daten.error || 'Titel nicht gespeichert.';
            return;
        }
        if (hinweis) hinweis.textContent = '';
        if (zustand.aktuellesEreignis !== kennung || !zustand.detail) return;   // inzwischen gewechselt
        zustand.detail.titel = daten.titel;
        zustand.detail.titel_eigen = daten.titel_eigen;
        zustand.detail.titel_automatisch = daten.titel_automatisch;
        titelAnzeigen();
        titelBearbeitenSchliessen();
        // Liste links/oben gleich mitziehen.
        zustand.ereignisse.forEach((e) => { if (e && e.kennung === kennung) e.titel = daten.titel; });
        document.querySelectorAll('#erzaehl-liste .erzaehl-row').forEach((zeile) => {
            if (zeile.getAttribute('data-kennung') !== kennung) return;
            const titelFeld = zeile.querySelector('.erzaehl-row-titel');
            if (titelFeld) titelFeld.textContent = daten.titel;
        });
    }

    // ---- Wer ist auf den Bildern (06.10.2026) ------------------------------
    // Quelle: Gesichter-Zuordnung + bestätigte Namen am Handy, nur lesend
    // (GET /api/erzaehlen/ereignisse/{kennung}/personen).

    async function personenLaden(kennung) {
        zustand.personen = null;
        zustand.personenFehler = '';
        personenAnzeigen();
        let daten;
        try {
            daten = await jsonHolen(`/api/erzaehlen/ereignisse/${encodeURIComponent(kennung)}/personen`);
        } catch (_e) {
            daten = { ok: false, error: 'Personen nicht erreichbar.' };
        }
        if (zustand.aktuellesEreignis !== kennung) return;   // inzwischen gewechselt
        if (daten && daten.ok === true && daten.personen) zustand.personen = daten.personen;
        else zustand.personenFehler = (daten && daten.error) || 'Personen nicht verfügbar.';
        personenAnzeigen();
    }

    function personenAnzeigen() {
        const einzel = zustand.ansicht === 'einzel';
        const zeile = el(einzel ? 'erzaehl-bild-personen' : 'erzaehl-personen');
        const text = el(einzel ? 'erzaehl-bild-personen-text' : 'erzaehl-personen-text');
        const andere = el(einzel ? 'erzaehl-personen' : 'erzaehl-bild-personen');
        if (andere) andere.hidden = true;
        if (!zeile || !text) return;
        let inhalt = '';
        if (zustand.personen) {
            inhalt = einzel
                ? erzaehlPersonenBild((zustand.personen.bilder || {})[String(aktuelleDateiKennung())])
                : erzaehlPersonenUebersicht(zustand.personen);
            if (einzel && inhalt) {
                // Sebastian 31.10.2026: Keine verwirrenden "noch ohne Namen" Zeilen im Einzelbild
                inhalt = inhalt.replace(/\s*·\s*\d+\s+Person(?:en)?\s+noch\s+ohne\s+Namen/g, '')
                               .replace(/^Auf diesem Bild:\s*\d+\s+Person(?:en)?\s+noch\s+ohne\s+Namen$/g, '');
                // Sebastian 01.11.2026: Keine störenden "niemand erkannt" / "keine Person" Zeilen im Einzelbild
                if (inhalt.includes('niemand erkannt') || inhalt.includes('keine Person') || !inhalt.includes('Auf diesem Bild:')) {
                    inhalt = '';
                }
            }
        } else if (zustand.personenFehler && !einzel) {
            inhalt = 'Personen: ' + zustand.personenFehler;
        }
        text.textContent = inhalt;
        zeile.hidden = !inhalt;
        const knopf = zeile.querySelector('.erzaehl-vorlesen');
        if (knopf) knopf.hidden = !zustand.personen;
    }

    // ---- Was und wo (07.10.2026) -----------------------------------------
    // Ort (OpenStreetMap-Zuordnung, eigene Orte) und Beschreibung je Bild
    // (GET /api/erzaehlen/ereignisse/{kennung}/bilder-info), nur lesend.
    // Fehlen die Dateien am Handy, bleibt der Block einfach weg.

    async function bilderInfoLaden(kennung) {
        zustand.bilderInfo = null;
        bildInfoAnzeigen();
        let daten;
        try {
            daten = await jsonHolen(`/api/erzaehlen/ereignisse/${encodeURIComponent(kennung)}/bilder-info`);
        } catch (_e) {
            daten = null;
        }
        if (zustand.aktuellesEreignis !== kennung) return;   // inzwischen gewechselt
        zustand.bilderInfo = (daten && daten.ok === true && daten.info) ? daten.info : null;
        bildInfoAnzeigen();
        kachelBeschreibungenAktualisieren();
    }

    function bildInfoAnzeigen() {
        const einzel = zustand.ansicht === 'einzel';
        const info = zustand.bilderInfo;
        const orteZeile = el('erzaehl-orte');
        const orteText = el('erzaehl-orte-text');
        const orte = (!einzel && info) ? erzaehlOrteUebersicht(info) : '';
        if (orteText) orteText.textContent = orte;
        if (orteZeile) orteZeile.hidden = !orte;

        const block = el('erzaehl-bild-info');
        const ortZeile = el('erzaehl-bild-ort');
        const ortText = el('erzaehl-bild-ort-text');
        const beschreibung = el('erzaehl-bild-beschreibung');
        const beschreibungVorlesen = el('erzaehl-bild-beschreibung-vorlesen');
        const eintrag = (einzel && info && info.bilder) ? info.bilder[String(aktuelleDateiKennung())] : null;
        const ort = eintrag ? erzaehlOrtText(eintrag.ort) : '';
        const text = (eintrag && typeof eintrag.beschreibung === 'string') ? eintrag.beschreibung.trim() : '';
        if (ortText) ortText.textContent = ort ? 'Ort: ' + ort : '';
        if (ortZeile) ortZeile.hidden = !ort;
        const datumZeile = el('erzaehl-bild-datum');
        const datumText = el('erzaehl-bild-datum-text');
        const datumAnzeige = erzaehlDatumAnzeigeText(eintrag ? eintrag.datum : null);
        // Auch ohne bekanntes Datum sichtbar: Sebastian kann so direkt eines nachtragen.
        if (datumText) datumText.textContent = datumAnzeige || '📅 Kein Aufnahmedatum bekannt';
        if (datumZeile) datumZeile.hidden = false;
        if (beschreibung) {
            beschreibung.textContent = text ? text : 'Keine Bildbeschreibung hinterlegt.';
            beschreibung.hidden = false;
            beschreibung.style.color = text ? 'var(--text-secondary)' : 'var(--text-muted)';
        }
        if (beschreibungVorlesen) {
            beschreibungVorlesen.hidden = !text;
        }
        if (block) block.hidden = !einzel;
        const bildGross = el('erzaehl-bild');
        if (bildGross) {
            bildGross.dataset.beschreibung = text || '';
        }
    }

    // ---- Musik & Spotify zum Anlass (stats.fm API v1, 21.11.2026) ---------

    function _musikLinkBauen(uri, text, titel) {
        const sicher = erzaehlSpotifyUriSicher(uri);
        if (!sicher) return null;
        const link = document.createElement('a');
        link.className = 'erzaehl-musik-link';
        link.href = sicher;
        link.textContent = text;
        if (titel) link.title = titel;
        return link;
    }

    function musikAnzeigen() {
        const box = el('erzaehl-musik');
        const aktuellEl = el('erzaehl-musik-aktuell');
        const anlassEl = el('erzaehl-musik-anlass');
        if (!box) return;

        const aktText = erzaehlMusikAktuellText(zustand.musikAktuell);
        if (aktuellEl) {
            aktuellEl.textContent = '';
            if (aktText) {
                const zeile = document.createElement('div');
                zeile.className = 'erzaehl-musik-zeile';
                const span = document.createElement('span');
                span.textContent = aktText;
                zeile.appendChild(span);
                const tObj = (zustand.musikAktuell.laeuft && zustand.musikAktuell.aktuell)
                    ? zustand.musikAktuell.aktuell
                    : ((zustand.musikAktuell.zuletzt || [])[0] || null);
                const link = _musikLinkBauen(tObj && tObj.spotify_uri, '▶ In Spotify', 'Track direkt in Spotify öffnen');
                if (link) zeile.appendChild(link);
                aktuellEl.appendChild(zeile);
                aktuellEl.hidden = false;
            } else {
                aktuellEl.hidden = true;
            }
        }

        const anlassText = erzaehlMusikAnlassText(zustand.musikAnlass);
        if (anlassEl) {
            anlassEl.textContent = '';
            if (anlassText) {
                const kopf = document.createElement('div');
                kopf.textContent = anlassText;
                anlassEl.appendChild(kopf);
                if (zustand.musikAnlass && zustand.musikAnlass.verfuegbar && zustand.musikAnlass.hinweis) {
                    const hinw = document.createElement('div');
                    hinw.style.color = 'var(--text-muted)';
                    hinw.style.fontSize = '0.9em';
                    hinw.textContent = String(zustand.musikAnlass.hinweis);
                    anlassEl.appendChild(hinw);
                }
                const tracks = (zustand.musikAnlass && zustand.musikAnlass.verfuegbar && Array.isArray(zustand.musikAnlass.tracks))
                    ? zustand.musikAnlass.tracks.slice(0, 4)
                    : [];
                tracks.forEach((t) => {
                    const zeile = document.createElement('div');
                    zeile.className = 'erzaehl-musik-zeile';
                    const span = document.createElement('span');
                    const name = t.kuenstler ? `${t.kuenstler} – ${t.name || ''}` : String(t.name || '');
                    span.textContent = `${name} (${Number(t.streams) || 0}×)`;
                    zeile.appendChild(span);
                    const link = _musikLinkBauen(t && t.spotify_uri, '▶', 'Track in Spotify öffnen');
                    if (link) zeile.appendChild(link);
                    anlassEl.appendChild(zeile);
                });
                anlassEl.hidden = false;
            } else {
                anlassEl.hidden = true;
            }
        }

        box.hidden = !(aktText || anlassText);
    }

    async function musikAktuellLaden(erfrischen) {
        let daten;
        try {
            daten = await jsonHolen(`/api/musik/aktuell${erfrischen ? '?erfrischen=true' : ''}`);
        } catch (_e) {
            daten = null;
        }
        zustand.musikAktuell = (daten && daten.ok === true) ? daten : null;
        musikAnzeigen();
    }

    async function musikFuerAnlassLaden(kennung) {
        zustand.musikAnlass = null;
        musikAnzeigen();
        const anlassProm = jsonHolen(`/api/musik/anlass/${encodeURIComponent(kennung)}`).catch(() => null);
        const aktuellProm = musikAktuellLaden(false);
        const [anlassDaten] = await Promise.all([anlassProm, aktuellProm]);
        if (zustand.aktuellesEreignis !== kennung) return;
        zustand.musikAnlass = (anlassDaten && anlassDaten.ok === true) ? anlassDaten : null;
        musikAnzeigen();
    }

    // ---- Gesichter im Einzelbild benennen (#11b, 07.10.2026) ----------------
    // Antippen: unbekanntes Gesicht -> Name (gilt für die ganze Gruppe, also
    // für alle Bilder dieser Person) oder „Fremde Person"; benanntes Gesicht ->
    // „Ist nicht X" (Gesicht raus aus der Gruppe). Gespeichert wird über die
    // Wege des 👥-Quiz — mit Protokoll und Rückgängig.

    async function gesichterLaden() {
        const fileid = aktuelleDateiKennung();
        zustand.gesichter = [];
        gesichtBearbeitenSchliessen();
        gesichterAnzeigen();
        if (fileid === null || fileid === undefined) return;
        let daten;
        try {
            daten = await jsonHolen(`/api/gruppen/bild-gesichter?fileid=${encodeURIComponent(fileid)}`);
        } catch (_e) {
            daten = null;
        }
        if (zustand.ansicht !== 'einzel' || aktuelleDateiKennung() !== fileid) return;  // inzwischen gewechselt
        zustand.gesichter = (daten && daten.ok === true && Array.isArray(daten.gesichter)) ? daten.gesichter : [];
        gesichterAnzeigen();
    }

    /** Ausschnitt aus dem geladenen Großbild; ohne Maße ein Platzhalter. */
    function gesichtZeichnen(leinwand, g) {
        const ctx = leinwand && leinwand.getContext ? leinwand.getContext('2d') : null;
        if (!ctx) return;
        const bild = el('erzaehl-bild');
        const w = leinwand.width, h = leinwand.height;
        ctx.clearRect(0, 0, w, h);
        const fertig = bild && !bild.hidden && bild.complete && bild.naturalWidth > 0;
        const a = (fertig && typeof gruppenAusschnitt === 'function')
            ? gruppenAusschnitt(g.bbox, g.breite, g.hoehe, bild.naturalWidth, bild.naturalHeight, 0.25) : null;
        if (a) {
            ctx.drawImage(bild, a.x, a.y, a.w, a.h, 0, 0, w, h);
            return;
        }
        ctx.fillStyle = 'rgba(127, 127, 160, 0.25)';
        ctx.fillRect(0, 0, w, h);
        ctx.font = `${Math.round(h * 0.5)}px sans-serif`;
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText('👤', w / 2, h / 2);
    }

    function gesichterAnzeigen() {
        const leiste = el('erzaehl-gesichter');
        if (!leiste) return;
        leiste.textContent = '';
        const liste = zustand.ansicht === 'einzel' ? zustand.gesichter : [];
        leiste.hidden = !liste.length;
        const bild = el('erzaehl-bild');
        liste.forEach((g) => {
            const knopf = document.createElement('button');
            knopf.type = 'button';
            knopf.className = 'erzaehl-gesicht' + (g.name ? '' : ' offen')
                + (zustand.gesichtAuswahl && zustand.gesichtAuswahl.gid === g.gid ? ' aktiv' : '');
            knopf.setAttribute('data-gid', g.gid);
            const leinwand = document.createElement('canvas');
            leinwand.width = 112;
            leinwand.height = 112;
            leinwand.setAttribute('aria-hidden', 'true');
            const name = document.createElement('span');
            name.textContent = erzaehlGesichtLabel(g);
            knopf.appendChild(leinwand);
            knopf.appendChild(name);
            knopf.addEventListener('click', () => gesichtBearbeitenOeffnen(g));
            leiste.appendChild(knopf);
            gesichtZeichnen(leinwand, g);
        });
        // Das Großbild kommt evtl. erst nach der Liste: dann neu zeichnen.
        if (liste.length && bild && !(bild.complete && bild.naturalWidth > 0)) {
            bild.addEventListener('load', () => gesichterAnzeigen(), { once: true });
        }
    }

    /** Vorschläge wie im 👥-Quiz (/api/gruppen/suche): erst benannte Personen,
     *  dann Telefonbuch-Kontakte; Antippen speichert sofort. */
    async function gesichtSuche() {
        const feld = el('erzaehl-gesicht-name');
        const box = el('erzaehl-gesicht-treffer');
        if (!feld || !box) return;
        const nr = ++zustand.gesichtSuchNr;
        const daten = await jsonHolen('/api/gruppen/suche?limit=6&q=' + encodeURIComponent(feld.value.trim()))
            .catch(() => null);
        if (nr !== zustand.gesichtSuchNr) return;                 // ältere Antwort
        box.textContent = '';
        if (!daten || daten.ok !== true) return;
        const knopf = (text, aktion) => {
            const b = document.createElement('button');
            b.type = 'button';
            b.className = 'erzaehl-gesicht-vorschlag';
            b.textContent = text;
            b.addEventListener('click', aktion);
            box.appendChild(b);
        };
        (daten.personen || []).forEach((p) => {
            if (p && typeof p.name === 'string' && p.name) knopf(p.name, () => gesichtSpeichern('name', { name: p.name }));
        });
        (daten.kontakte || []).forEach((k) => {
            if (k && typeof k.name === 'string' && k.name && !k.verknuepft_mit) {
                knopf('📇 ' + k.name, () => gesichtSpeichern('name', { name: k.name, kontaktId: k.id }));
            }
        });
    }

    function gesichtBearbeitenOeffnen(g) {
        zustand.gesichtAuswahl = g;
        const block = el('erzaehl-gesicht-bearbeiten');
        if (!block) return;
        block.hidden = false;
        gesichtZeichnen(el('erzaehl-gesicht-gross'), g);
        const benannt = Boolean(g.name);
        const frage = el('erzaehl-gesicht-frage');
        if (frage) frage.textContent = benannt ? `Das ist ${g.name}. Stimmt das nicht?` : 'Wer ist das?';
        const neu = el('erzaehl-gesicht-neu');
        if (neu) neu.hidden = benannt;
        const fremd = el('erzaehl-gesicht-fremd');
        if (fremd) fremd.hidden = benannt;
        const nicht = el('erzaehl-gesicht-nicht');
        if (nicht) { nicht.hidden = !benannt; nicht.textContent = `✕ Ist nicht ${g.name || ''}`.trim(); }
        const feld = el('erzaehl-gesicht-name');
        const treffer = el('erzaehl-gesicht-treffer');
        if (treffer) treffer.textContent = '';
        if (feld) {
            feld.value = '';
            if (!benannt) { gesichtSuche(); setTimeout(() => feld.focus(), 0); }
        }
        gesichterAnzeigen();
    }

    function gesichtBearbeitenSchliessen() {
        zustand.gesichtAuswahl = null;
        const block = el('erzaehl-gesicht-bearbeiten');
        if (block) block.hidden = true;
    }

    function gesichtMelden(text, mitRueckgaengig) {
        const zeile = el('erzaehl-gesicht-meldung');
        const feld = el('erzaehl-gesicht-meldung-text');
        const knopf = el('erzaehl-gesicht-rueckgaengig');
        if (feld) feld.textContent = text || '';
        if (knopf) knopf.hidden = !mitRueckgaengig;
        if (zeile) zeile.hidden = !text;
    }

    /** Nach jeder Änderung: Gesichter dieses Bildes und Personen der Gruppe neu. */
    function nachGesichtAenderung() {
        gesichterLaden();
        if (zustand.aktuellesEreignis) personenLaden(zustand.aktuellesEreignis);
    }

    async function gesichtSpeichern(art, vorschlag) {
        const g = zustand.gesichtAuswahl;
        if (!g || zustand.gesichtBeschaeftigt) return;
        // Hand-Gesichter (B1) haben keinen Vorschlag: keine Gruppenaktion, nur ein ehrlicher Hinweis.
        const handHinweis = erzaehlGesichtHandHinweis(g);
        if (handHinweis) { gesichtMelden(handHinweis, false); return; }
        let pfad, koerper, name = g.name || '';
        if (art === 'name') {
            const feld = el('erzaehl-gesicht-name');
            name = (vorschlag && vorschlag.name) || (feld ? feld.value.trim() : '');
            if (!name) { if (feld) feld.focus(); return; }
            pfad = '/api/gruppen/antwort';
            koerper = { kennung: g.kennung, art: 'name', name };
            if (vorschlag && vorschlag.kontaktId) koerper.kontakt_id = String(vorschlag.kontaktId);
        } else if (art === 'unbekannt') {
            pfad = '/api/gruppen/antwort';
            koerper = { kennung: g.kennung, art: 'unbekannt' };
        } else {
            pfad = '/api/gruppen/ausschliessen';
            koerper = { kennung: g.kennung, gesichter: [g.gid] };
        }
        zustand.gesichtBeschaeftigt = true;
        try {
            const daten = await jsonHolen(pfad, {
                method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(koerper),
            }).catch(() => null);
            if (!daten || daten.ok === false) {
                gesichtMelden('⚠️ ' + ((daten && (daten.fehler || daten.error)) || 'Nicht gespeichert.'), false);
                return;
            }
            gesichtBearbeitenSchliessen();
            gesichtMelden(erzaehlGesichtMeldung(art, name), true);
            nachGesichtAenderung();
        } finally {
            zustand.gesichtBeschaeftigt = false;
        }
    }

    async function gesichtRueckgaengig() {
        if (zustand.gesichtBeschaeftigt) return;
        zustand.gesichtBeschaeftigt = true;
        try {
            const daten = await jsonHolen('/api/gruppen/rueckgaengig', { method: 'POST' }).catch(() => null);
            gesichtMelden(daten && daten.ok !== false ? '↩ Zurückgenommen.'
                : '⚠️ ' + ((daten && daten.fehler) || 'Rückgängig nicht möglich.'), false);
            nachGesichtAenderung();
        } finally {
            zustand.gesichtBeschaeftigt = false;
        }
    }

    let vorleseAudioEl = null;
    let _audioCtx = null;
    let _audioSource = null;

    function audioVorabFreischalten() {
        try {
            if (!_audioCtx && typeof window !== 'undefined') {
                const Ctx = window.AudioContext || window.webkitAudioContext;
                if (Ctx) _audioCtx = new Ctx();
            }
            if (_audioCtx && _audioCtx.state === 'suspended') {
                _audioCtx.resume();
            }
            if (typeof window !== 'undefined' && window.speechSynthesis && typeof window.speechSynthesis.resume === 'function') {
                try { window.speechSynthesis.resume(); } catch (_syn) {}
            }
            if (!vorleseAudioEl && typeof document !== 'undefined') {
                vorleseAudioEl = el('erzaehl-audio-spieler');
                if (!vorleseAudioEl) {
                    vorleseAudioEl = document.createElement('audio');
                    vorleseAudioEl.id = 'erzaehl-audio-spieler';
                    vorleseAudioEl.setAttribute('playsinline', '');
                    document.body.appendChild(vorleseAudioEl);
                }
            }
            if (vorleseAudioEl) {
                vorleseAudioEl.src = 'data:audio/wav;base64,UklGRigAAABXQVZFZm10IBIAAAABAAEARKwAAIhYAQACABAAAABkYXRhAgAAAAEA';
                const p = vorleseAudioEl.play();
                if (p && typeof p.catch === 'function') p.catch(() => {});
            }
        } catch (_e) {}
    }

    // Vorlese-/Stopp-Umschalter (02.11.2026): Jeder Vorlese-Knopf ist ein
    // Umschalter. ``aktiverVorleseKnopf`` merkt den gerade laufenden Knopf;
    // starten setzt ihn auf „⏹ Stopp", Stoppen/Ende setzt ihn zurück.
    let aktiverVorleseKnopf = null;

    function erzaehlVorleseLabel(spielt, standard) {
        return spielt ? '⏹ Stopp' : (standard || '🔊 Vorlesen');
    }

    /** Zählzeile unter der Anlassgeschichte (03.11.2026): woraus die Geschichte entstand —
     *  nur Zahlen, nie Inhalte oder Namen. Ohne Daten leer. */
    function erzaehlDatenZeile(daten) {
        if (!daten || typeof daten !== 'object') return '';
        const n = (v) => (typeof v === 'number' && isFinite(v) ? v : (Array.isArray(v) ? v.length : 0));
        const wort = (zahl, eins, mehr) => zahl + ' ' + (zahl === 1 ? eins : mehr);
        const quelle = daten.erzaehlquelle === 'ki' ? 'KI' : 'Vorlage (ohne KI)';
        return [
            quelle,
            wort(n(daten.anzahl_dateien), 'Bild', 'Bilder'),
            wort(n(daten.beschreibungen), 'Beschreibung', 'Beschreibungen'),
            wort(n(daten.anzahl_notizen), 'Notiz', 'Notizen'),
            wort(n(daten.personen), 'Person', 'Personen'),
        ].join(' · ');
    }

    function _knopfVorlese(knopf, spielt) {
        if (!knopf) return;
        if (!knopf.dataset.vorleseStandard) {
            knopf.dataset.vorleseStandard = (knopf.textContent || '').trim();
        }
        knopf.textContent = erzaehlVorleseLabel(spielt, knopf.dataset.vorleseStandard);
        if (knopf.classList) knopf.classList.toggle('vorlesen-aktiv', !!spielt);
        knopf.setAttribute('aria-pressed', spielt ? 'true' : 'false');
    }

    function _vorleseFertig() {
        if (aktiverVorleseKnopf) {
            _knopfVorlese(aktiverVorleseKnopf, false);
            aktiverVorleseKnopf = null;
        }
        const hinweis = el('erzaehl-hinweis');
        if (hinweis && hinweis.textContent === 'Liest vor…') hinweis.textContent = '';
    }

    function vorlesenStoppen() {
        if (_audioSource) {
            try { _audioSource.stop(); } catch (_e) {}
            _audioSource = null;
        }
        if (vorleseAudioEl) {
            try { vorleseAudioEl.pause(); } catch (_e) {}
        }
        if (zustand.audio) {
            try { zustand.audio.pause(); } catch (_e) { /* schon aus */ }
            if (typeof zustand.audio.onended === 'function') zustand.audio.onended();
            zustand.audio = null;
        }
        if (window.speechSynthesis) {
            try { window.speechSynthesis.cancel(); } catch (_e) { /* nichts zu tun */ }
        }
        if (aktiverVorleseKnopf) {
            _knopfVorlese(aktiverVorleseKnopf, false);
            aktiverVorleseKnopf = null;
        }
    }

    async function vorlesen(quelleId, knopf) {
        audioVorabFreischalten();
        if (knopf && aktiverVorleseKnopf === knopf) { vorlesenStoppen(); return; }
        let rohtext = '';
        if (quelleId === 'erzaehl-gruppen-geschichten' || quelleId === 'erzaehl-geschichten') {
            rohtext = geschichtenTextSammeln();
            if (!rohtext) {
                const quelle = el(quelleId);
                rohtext = quelle ? quelle.textContent : '';
            }
        } else {
            const quelle = el(quelleId);
            rohtext = quelle ? quelle.textContent : '';
        }
        await vorlesenText(erzaehlSprechtext(rohtext), knopf);
    }

    async function vorlesenText(sprech, knopf) {
        if (!sprech) return;
        const geglaettet = erzaehlGlaetteFuerStimme(sprech);
        const textZumSprechen = geglaettet || sprech;
        vorlesenStoppen();
        if (knopf) { aktiverVorleseKnopf = knopf; _knopfVorlese(knopf, true); }
        const hinweis = el('erzaehl-hinweis');
        if (hinweis) hinweis.textContent = 'Liest vor…';
        try {
            const res = await fetch(`${apiBase()}/api/speak`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ text: textZumSprechen.slice(0, 2000) }),
            });
            if (!res.ok) {
                let fehlerDetail = `Server meldet HTTP ${res.status}`;
                try {
                    const errData = await res.json();
                    if (errData && errData.detail) {
                        fehlerDetail = errData.detail;
                    }
                } catch (_eJson) { /* kein JSON */ }
                throw new Error(fehlerDetail);
            }
            const arrayBuffer = await res.arrayBuffer();

            // Web Audio API bevorzugen, um Mobil-Autoplay-Sperre nach async fetch zu umgehen
            if (_audioCtx && typeof _audioCtx.decodeAudioData === 'function') {
                try {
                    if (_audioCtx.state === 'suspended') {
                        await _audioCtx.resume();
                    }
                    const audioBuf = await _audioCtx.decodeAudioData(arrayBuffer.slice(0));
                    const source = _audioCtx.createBufferSource();
                    source.buffer = audioBuf;
                    source.connect(_audioCtx.destination);
                    _audioSource = source;
                    source.onended = () => {
                        _audioSource = null;
                        _vorleseFertig();
                    };
                    source.start(0);
                    return;
                } catch (webAudioErr) {
                    console.warn('WebAudio decode fehlgeschlagen, weiche auf HTMLAudio aus:', webAudioErr);
                }
            }

            const blob = new Blob([arrayBuffer], { type: 'audio/mpeg' });
            const url = URL.createObjectURL(blob);
            let audio = vorleseAudioEl;
            if (!audio) {
                audio = new Audio();
                audio.setAttribute('playsinline', '');
                vorleseAudioEl = audio;
            }
            audio.src = url;
            audio.onended = () => {
                try { URL.revokeObjectURL(url); } catch (_e) { /* schon weg */ }
                _vorleseFertig();
            };
            audio.onerror = audio.onended;
            zustand.audio = audio;
            await audio.play();
            return;
        } catch (_e) {
            const serverFehler = _e ? (_e.message || String(_e)) : 'Unbekannter Serverfehler';
            console.warn('Vorlesen über Server fehlgeschlagen, weiche auf Browser-Stimme aus:', serverFehler);

            // Rückfall auf Browser-Stimme
            let browserFehler = null;
            if (window.speechSynthesis && typeof SpeechSynthesisUtterance === 'function') {
                try {
                    window.speechSynthesis.cancel();
                    const satz = new SpeechSynthesisUtterance(textZumSprechen);
                    satz.lang = 'de-DE';
                    const stimmen = window.speechSynthesis.getVoices();
                    const deutsch = stimmen.find((v) => (v.lang || '').startsWith('de'));
                    if (deutsch) satz.voice = deutsch;
                    satz.onend = () => {
                        _vorleseFertig();
                    };
                    satz.onerror = (ev) => {
                        const code = ev && ev.error ? ev.error : 'Audiofehler';
                        console.warn('Browser SpeechSynthesis Fehler:', code);
                        if (hinweis) {
                            hinweis.textContent = `Vorlesen nicht möglich (${serverFehler} · Browser-Stimme: ${code})`;
                        }
                        _vorleseFertig();
                    };
                    window.speechSynthesis.resume();
                    window.speechSynthesis.speak(satz);
                    return;
                } catch (_e2) {
                    browserFehler = _e2 ? (_e2.message || String(_e2)) : 'Ausnahme';
                    console.warn('Browser-Stimme Ausnahme:', _e2);
                }
            } else {
                browserFehler = 'Keine Browser-Stimme verfügbar';
            }
            if (hinweis) {
                const zusatz = browserFehler ? ` · ${browserFehler}` : '';
                hinweis.textContent = `Vorlesen nicht möglich (${serverFehler}${zusatz})`;
            }
            if (aktiverVorleseKnopf) {
                _knopfVorlese(aktiverVorleseKnopf, false);
                aktiverVorleseKnopf = null;
            }
        }
    }

    if (typeof window !== 'undefined') {
        window.vorlesenText = vorlesenText;
        // Umschalter für andere Dateien (z. B. Beschreibungs-Box in
        // bild_beschreibung.js): zweiter Druck auf denselben Knopf hält an.
        window.vorleseTextMitKnopf = function (sprech, knopf) {
            if (knopf && aktiverVorleseKnopf === knopf) { vorlesenStoppen(); return; }
            vorlesenText(sprech, knopf);
        };
        window.audioVorabFreischalten = audioVorabFreischalten;
    }

    /** „Alles vorlesen" (07.10.2026): Tagebuch-Fassung des sichtbaren Eintrags
     *  — Titel, Bildzahl, Personen, Notizen/Geschichten in dieser Reihenfolge. */
    async function allesVorlesen(knopf) {
        audioVorabFreischalten();
        if (knopf && aktiverVorleseKnopf === knopf) { vorlesenStoppen(); return; }
        if (zustand.ansicht === 'oberanlass' && zustand.oberanlassDaten && zustand.oberanlassDaten.gruppe) {
            const g = zustand.oberanlassDaten.gruppe;
            const teile = [];
            const titel = el('erzaehl-titel');
            if (titel) teile.push(titel.textContent);
            const kopf = el('erzaehl-oberanlass-kopf');
            if (kopf) teile.push(kopf.textContent);
            if (g.notiz) teile.push(g.notiz);
            if (g.geschichte) teile.push(g.geschichte);
            (g.tage || []).forEach((t) => {
                const seg = [tagDatumDeutsch(t.datum), t.titel, t.notiz].filter(Boolean).join('. ');
                if (seg) teile.push(seg);
            });
            await vorlesenText(erzaehlAllesText(teile), knopf);
            return;
        }
        const imRaster = zustand.ansicht !== 'einzel';
        const teile = [];
        const titel = el('erzaehl-titel');
        if (titel) teile.push(titel.textContent);
        const kopf = el('erzaehl-uebersicht-kopf');
        if (kopf && imRaster) teile.push(kopf.textContent);
        const personen = el(imRaster ? 'erzaehl-personen-text' : 'erzaehl-bild-personen-text');
        if (personen) teile.push(personen.textContent);
        // Orte (Übersicht) bzw. Ort und Beschreibung (Einzelbild); leere Felder
        // fallen in erzaehlAllesText heraus (bildInfoAnzeigen leert sie).
        (imRaster ? ['erzaehl-orte-text'] : ['erzaehl-bild-ort-text', 'erzaehl-bild-beschreibung'])
            .forEach((id) => { const feld = el(id); if (feld) teile.push(feld.textContent); });
        teile.push(geschichtenTextSammeln());
        await vorlesenText(erzaehlAllesText(teile), knopf);
    }

    /** Text aller sichtbaren Notizen/Geschichten (ohne die Überschriften
     *  „Zu diesem Bild" / „Zur ganzen Gruppe" — die verwirren beim Hören). */
    function geschichtenTextSammeln() {
        const imRaster = zustand.ansicht !== 'einzel';
        const container = el(imRaster ? 'erzaehl-gruppen-geschichten' : 'erzaehl-geschichten');
        if (!container) return '';
        const texte = [];
        container.querySelectorAll('.erzaehl-geschichte-zeile > div:first-child').forEach((knoten) => {
            const textKnoten = knoten.querySelector('.erzaehl-geschichte-text') || knoten;
            const t = (textKnoten.textContent || '').trim();
            if (t) texte.push(t);
        });
        return texte.join(' ');
    }

    // ---- Übersicht: alle Bilder der Gruppe (06.10.2026) -------------------
    // Kacheln laden erst, wenn sie ins Bild scrollen, höchstens vier zugleich.
    // Ihre Objekt-URLs leben bis zum Verlassen der Gruppe (eigene Buchführung —
    // die Einzelansicht gibt bei jedem Bildwechsel nur ihre eigenen frei).

    const KACHEL_GROESSE = '480x480';
    const KACHEL_PARALLEL = 4;
    const kachelSchlange = [];
    let kachelnLaufend = 0;

    function kachelSchlangeAbarbeiten() {
        while (kachelnLaufend < KACHEL_PARALLEL && kachelSchlange.length) {
            const aufgabe = kachelSchlange.shift();
            kachelnLaufend++;
            Promise.resolve().then(aufgabe).catch(() => {}).finally(() => {
                kachelnLaufend--;
                kachelSchlangeAbarbeiten();
            });
        }
    }

    function rasterFreigeben() {
        zustand.rasterLauf++;                 // laufende Ladungen verwerfen ihr Ergebnis
        kachelSchlange.length = 0;
        if (zustand.rasterBeobachter) {
            zustand.rasterBeobachter.disconnect();
            zustand.rasterBeobachter = null;
        }
        zustand.rasterUrls.forEach((u) => {
            try { URL.revokeObjectURL(u); } catch (_e) { /* schon weg */ }
        });
        zustand.rasterUrls.clear();
        const raster = el('erzaehl-raster');
        if (raster) raster.textContent = '';
    }

    function kachelLaden(kachel) {
        const lauf = zustand.rasterLauf;
        const fileid = kachel.getAttribute('data-datei');
        const bildBox = kachel.querySelector('.erzaehl-kachel-bild') || kachel;
        kachelSchlange.push(async () => {
            if (lauf !== zustand.rasterLauf) return;
            const url = await objektUrlHolen(bildUrl(fileid, KACHEL_GROESSE));
            if (lauf !== zustand.rasterLauf) {
                if (url) { try { URL.revokeObjectURL(url); } catch (_e) { /* schon weg */ } }
                return;
            }
            if (!url) { kachel.classList.add('leer'); return; }
            zustand.rasterUrls.add(url);
            const bild = document.createElement('img');
            bild.alt = '';
            bild.src = url;
            bildBox.insertBefore(bild, bildBox.firstChild);
        });
        kachelSchlangeAbarbeiten();
    }

    function rasterAufbauen() {
        rasterFreigeben();
        const raster = el('erzaehl-raster');
        const detail = zustand.detail;
        if (!raster || !detail) return;
        const dateien = Array.isArray(detail.datei_kennungen) ? detail.datei_kennungen : [];
        const kacheln = dateien.map((kennung, i) => {
            const kachel = document.createElement('button');
            kachel.type = 'button';
            kachel.className = 'erzaehl-kachel';
            kachel.setAttribute('role', 'listitem');
            kachel.setAttribute('data-datei', String(kennung));
            kachel.setAttribute('aria-label', `Bild ${i + 1} von ${dateien.length} öffnen`);
            const bildBox = document.createElement('div');
            bildBox.className = 'erzaehl-kachel-bild';
            const marker = document.createElement('span');
            marker.className = 'erzaehl-kachel-marker';
            marker.hidden = true;
            bildBox.appendChild(marker);
            kachel.appendChild(bildBox);

            const untertitel = document.createElement('div');
            untertitel.className = 'erzaehl-kachel-untertitel';
            kachel.appendChild(untertitel);

            kachel.addEventListener('click', () => bildOeffnen(i));
            raster.appendChild(kachel);
            return kachel;
        });
        if (typeof IntersectionObserver === 'function') {
            const beobachter = new IntersectionObserver((eintraege) => {
                eintraege.forEach((e) => {
                    if (!e.isIntersecting) return;
                    beobachter.unobserve(e.target);
                    kachelLaden(e.target);
                });
            }, { rootMargin: '300px' });
            zustand.rasterBeobachter = beobachter;
            kacheln.forEach((k) => beobachter.observe(k));
        } else {
            kacheln.forEach(kachelLaden);
        }
        kachelMarkerAktualisieren();
        kachelBeschreibungenAktualisieren();
    }

    function kachelBeschreibungenAktualisieren() {
        const raster = el('erzaehl-raster');
        if (!raster || !zustand.bilderInfo || !zustand.bilderInfo.bilder) return;
        const bilder = zustand.bilderInfo.bilder;
        raster.querySelectorAll('.erzaehl-kachel').forEach((kachel) => {
            const fid = kachel.getAttribute('data-datei');
            const eintrag = bilder[String(fid)];
            const textEl = kachel.querySelector('.erzaehl-kachel-untertitel');
            if (!textEl) return;
            const beschreibung = (eintrag && typeof eintrag.beschreibung === 'string') ? eintrag.beschreibung.trim() : '';
            if (beschreibung) {
                textEl.textContent = beschreibung;
                textEl.title = beschreibung;
            } else if (eintrag && eintrag.ort) {
                const ort = erzaehlOrtText(eintrag.ort);
                textEl.textContent = ort ? '📍 ' + ort : '';
                textEl.title = ort ? 'Ort: ' + ort : '';
            } else {
                // Dritter Fallback (Paket 5, 08.11.2026): das Aufnahmedatum — so ist
                // auch bei falsch datierten Bildern sofort sichtbar, woran man ist.
                const datum = erzaehlDatumAnzeigeText(eintrag ? eintrag.datum : null);
                textEl.textContent = datum;
                textEl.title = datum;
            }
        });
    }

    function kachelMarkerAktualisieren() {
        const raster = el('erzaehl-raster');
        if (!raster || !zustand.detail) return;
        const zahlen = erzaehlGeschichtenJeBild(zustand.detail.geschichten);
        raster.querySelectorAll('.erzaehl-kachel').forEach((kachel) => {
            const n = zahlen[kachel.getAttribute('data-datei')] || 0;
            const marker = kachel.querySelector('.erzaehl-kachel-marker');
            if (!marker) return;
            marker.hidden = !n;
            marker.textContent = n ? `✎ ${n}` : '';
        });
    }

    /** Schaltet Übersicht <-> Einzelansicht. Halbfertiger Text bleibt je
     *  Ansicht stehen, damit ein Gruppen-Text nicht versehentlich an einem
     *  Bild landet (und umgekehrt). */
    function ansichtUmschalten(neu) {
        const feld = el('erzaehl-text');
        if (feld && neu !== zustand.ansicht) {
            zustand.entwurf[zustand.ansicht] = feld.value;
            feld.value = zustand.entwurf[neu] || '';
        }
        zustand.ansicht = neu;
        const einzel = neu === 'einzel';
        const ober = neu === 'oberanlass';
        const oberBlock = el('erzaehl-oberanlass');
        const uebersicht = el('erzaehl-uebersicht');
        const einzelBlock = el('erzaehl-einzel');
        const zurListe = el('erzaehl-zurueck-zur-liste');
        const zumOberNav = el('erzaehl-zurueck-zum-oberanlass');
        const zumOberEinzel = el('erzaehl-einzel-zum-oberanlass');
        const anlassBlaettern = el('erzaehl-anlass-blaettern');
        if (oberBlock) oberBlock.hidden = !ober;
        if (uebersicht) uebersicht.hidden = einzel || ober;
        if (einzelBlock) einzelBlock.hidden = !einzel;
        if (zurListe) zurListe.hidden = einzel;
        if (zumOberNav) zumOberNav.hidden = !(neu === 'uebersicht' && zustand.rueckwegOberanlass);
        if (zumOberEinzel) zumOberEinzel.hidden = !(einzel && zustand.rueckwegOberanlass);
        if (anlassBlaettern) anlassBlaettern.hidden = ober;
        const anlassNav = el('erzaehl-anlass-nav');
        if (anlassNav) anlassNav.hidden = einzel;
        if (feld) {
            feld.placeholder = einzel
                ? 'Erzähl etwas zu diesem Bild …'
                : (ober ? 'Notiz zum gesamten Oberanlass …' : 'Erzähl etwas zur ganzen Gruppe …');
        }

        const kopf = el('erzaehl-uebersicht-kopf');
        if (kopf && !einzel && !ober) {
            const n = (zustand.detail && Array.isArray(zustand.detail.datei_kennungen))
                ? zustand.detail.datei_kennungen.length : 0;
            kopf.textContent = n === 0 ? 'Keine Bilder in diesem Ereignis.'
                : `${n} Bild${n === 1 ? '' : 'er'} · Antippen öffnet ein Bild einzeln`;
        }
        if (zustand.detail && !ober) {
            geschichtenAnzeigen();
            kachelMarkerAktualisieren();
        }
        personenAnzeigen();
        bildInfoAnzeigen();
        perspektiveAktualisieren();
    }

    function bildOeffnen(index) {
        const spalte = el('erzaehl-diashow-spalte');
        if (zustand.ansicht === 'uebersicht' && spalte) zustand.rasterScroll = spalte.scrollTop;
        if (ebeneJetzt() === 'anlass') verlaufRein('bild');
        zustand.index = index;
        ansichtUmschalten('einzel');
        if (spalte) spalte.scrollTop = 0;
        bildZeigen();
    }

    function zurUebersicht() {
        objekteFreigeben();                 // Großbild raus, Kacheln bleiben
        zustand.direktAusOberanlass = false;
        const bild = el('erzaehl-bild');
        if (bild) { bild.hidden = true; bild.removeAttribute('src'); }
        ansichtUmschalten('uebersicht');
        const spalte = el('erzaehl-diashow-spalte');
        if (spalte) spalte.scrollTop = zustand.rasterScroll;
    }

    function aktuelleDateiKennung() {
        const detail = zustand.detail;
        if (!detail || !Array.isArray(detail.datei_kennungen)) return null;
        return detail.datei_kennungen[zustand.index];
    }

    function perspektiveAktualisieren() {
        if (!zustand.perspektive) zustand.perspektive = 'ich';
        const p1 = el('erzaehl-perspektive-toggle');
        const p2 = el('erzaehl-anlass-perspektive-toggle');
        const p3 = el('erzaehl-oberanlass-perspektive-toggle');
        const text = zustand.perspektive === 'ich' ? '👤 Ich-Form' : '📖 Erzähler';
        const title = zustand.perspektive === 'ich'
            ? 'Perspektive: Ich-Form (klicken für neutrale Erzählersicht)'
            : 'Perspektive: Neutrale Erzählersicht (klicken für Ich-Form)';
        if (p1) { p1.textContent = text; p1.title = title; }
        if (p2) { p2.textContent = text; p2.title = title; }
        if (p3) { p3.textContent = text; p3.title = title; }
    }

    function perspektiveUmschalten(ev) {
        if (ev) ev.stopPropagation();
        zustand.perspektive = zustand.perspektive === 'ich' ? 'erzaehler' : 'ich';
        perspektiveAktualisieren();
    }

    // ---- Bild- und Anlassgeschichte erzeugen, speichern, lesen (G1, 02.11.2026) ----
    // Die erzeugte Geschichte landet NICHT im Notizfeld und ist nie eine Notiz: sie wird als
    // eigene Zeile mit ``art`` + ``quelle: "generiert"`` angehängt und im Lese-Bereich gezeigt.
    // Das Backend sammelt die Notizen selbst (erzaehl_service.eigene_notizen).

    /** Hängt eine Zeile an (POST /geschichten) und führt die lokale Liste nach — ohne das
     *  Notizfeld anzufassen. Rückgabe ``{ ok, zeile, fehler }``. */
    async function geschichteAnhaengen(koerper) {
        try {
            const res = await fetch(`${apiBase()}/api/erzaehlen/geschichten`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(koerper),
            });
            const daten = await res.json().catch(() => ({}));
            if (!res.ok || daten.ok !== true) {
                const grund = daten.detail || daten.error;
                return { ok: false, fehler: typeof grund === 'string' && grund ? grund : 'Speichern fehlgeschlagen.' };
            }
            if (zustand.aktuellesEreignis === koerper.ereignis_kennung
                && zustand.detail && Array.isArray(zustand.detail.geschichten)) {
                if (koerper.ersetzt) {
                    zustand.detail.geschichten = zustand.detail.geschichten
                        .filter((g) => !g || g.id !== koerper.ersetzt);
                }
                zustand.detail.geschichten.push(daten.geschichte);
            }
            return { ok: true, zeile: daten.geschichte };
        } catch (_e) {
            return { ok: false, fehler: 'Verbindung zum Backend fehlgeschlagen.' };
        }
    }

    /** Erzeugt die Bildgeschichte (``art`` 'bildgeschichte', ``ctx``: dateiKennung, beschreibung,
     *  ort, datum) oder die Anlassgeschichte ('anlassgeschichte'), speichert sie (bei Neu-Erzeugen
     *  mit ``ersetzt`` = vorherige Bild-/Anlassgeschichte) und zeigt sie im Lese-Bereich.
     *  Ungespeicherter Text im Notizfeld wird vorher als Notiz gespeichert. Es geht keine ``notiz``
     *  an den Server. Rückgabe ``{ ok, geschichte, zeile, fehler }``. */
    async function geschichteErzeugen(art, ctx) {
        const kennung = zustand.aktuellesEreignis;
        if (!kennung) return { ok: false, fehler: 'Kein Ereignis offen.' };
        const mitBild = art === 'bildgeschichte';

        const feld = el('erzaehl-text');
        if (feld && feld.value.trim()) {
            const notizGespeichert = await geschichteSpeichern();
            if (!notizGespeichert) return { ok: false, fehler: 'Die Notiz konnte nicht gespeichert werden.' };
            if (zustand.aktuellesEreignis !== kennung) return { ok: false, fehler: 'Anlass inzwischen gewechselt.' };
        }

        const perspektive = zustand.perspektive || 'ich';
        const anfrage = mitBild
            ? {
                fileid: String(ctx.dateiKennung),
                perspektive,
                ereignis_kennung: kennung,
                beschreibung: ctx.beschreibung || '',
                ort: ctx.ort || '',
                datum: ctx.datum || '',
            }
            : { ereignis_kennung: kennung, perspektive };
        const res = await jsonSenden(mitBild ? '/api/erzaehlen/ki-geschichte' : '/api/erzaehlen/anlass-geschichte', anfrage);
        if (!(res && res.ok && res.geschichte)) {
            const grund = res && (res.fehler || (typeof res.detail === 'string' ? res.detail : ''));
            return { ok: false, fehler: grund || 'Unbekannter Fehler' };
        }
        if (zustand.aktuellesEreignis !== kennung) return { ok: false, fehler: 'Anlass inzwischen gewechselt.' };

        // G2: fehlt die Bildbeschreibung, steht das ehrlich dort, wo sonst die Beschreibung steht.
        const fehlHinweis = mitBild ? erzaehlBeschreibungFehltHinweis(res) : '';
        if (fehlHinweis) {
            const beschrFeld = el('erzaehl-bild-beschreibung');
            if (beschrFeld) {
                beschrFeld.textContent = fehlHinweis;
                beschrFeld.hidden = false;
                beschrFeld.style.color = 'var(--text-muted)';
            }
        }

        const dateiKennung = mitBild ? ctx.dateiKennung : null;
        const vorherige = erzaehlNeuesteGeschichte(zustand.detail && zustand.detail.geschichten, art, dateiKennung);
        const koerper = erzaehlGeschichteKoerper(
            kennung, res.geschichte, dateiKennung, vorherige ? vorherige.id : null, null, 'generiert', art);
        const gespeichert = await geschichteAnhaengen(koerper);
        if (!gespeichert.ok) return { ok: false, fehler: gespeichert.fehler, geschichte: res.geschichte };
        leseBereichAnzeigen();
        return { ok: true, geschichte: res.geschichte, zeile: gespeichert.zeile, daten: res.daten };
    }

    /** Lese-Bereich „Bildgeschichte" (Einzelbild) bzw. „Anlassgeschichte" (Übersicht): zeigt die
     *  neueste erzeugte Geschichte zu diesem Bild bzw. Anlass — oder bleibt verborgen. */
    function leseBereichAnzeigen() {
        const einzel = zustand.ansicht === 'einzel';
        const liste = zustand.detail && zustand.detail.geschichten;
        const bildG = einzel ? erzaehlNeuesteGeschichte(liste, 'bildgeschichte', aktuelleDateiKennung()) : null;
        const anlassG = einzel ? null : erzaehlNeuesteGeschichte(liste, 'anlassgeschichte', null);
        [['erzaehl-bildgeschichte', bildG], ['erzaehl-anlassgeschichte', anlassG]].forEach(([id, g]) => {
            const block = el(id);
            const text = el(id + '-text');
            if (text) text.textContent = g ? (g.text || '') : '';
            if (block) block.hidden = !g;
        });
    }

    /** „Das ist keine Notiz, sondern eine Geschichte": hängt GENAU eine Zeile an (ersetzt: id,
     *  gleicher Text, ``art``, ``quelle`` 'generiert'). Die Datei wird nicht umgeschrieben. */
    async function alsGeschichteMarkieren(zeile) {
        if (!zeile || !zustand.aktuellesEreignis) return { ok: false, fehler: 'Keine Notiz gewählt.' };
        const koerper = erzaehlGeschichteKoerper(
            zustand.aktuellesEreignis, zeile.text, zeile.datei_kennung, zeile.id, null,
            'generiert', erzaehlGeschichteArtFuer(zeile));
        const ergebnis = await geschichteAnhaengen(koerper);
        if (ergebnis.ok) {
            geschichtenAnzeigen();
            kachelMarkerAktualisieren();
        }
        return ergebnis;
    }

    async function anlassGeschichteErstellen() {
        if (!zustand.aktuellesEreignis) return;
        const btn = el('erzaehl-anlass-geschichte-btn');
        if (btn) btn.disabled = true;
        const altText = btn ? btn.textContent : '';
        if (btn) btn.textContent = '✨ Generiere…';
        const hinweis = el('erzaehl-hinweis');
        if (hinweis) hinweis.textContent = 'Erstelle Anlass-Geschichte…';
        try {
            audioVorabFreischalten();
            const ergebnis = await geschichteErzeugen('anlassgeschichte', {});
            if (ergebnis.ok) {
                if (hinweis) hinweis.textContent = 'Anlass-Geschichte erstellt und gespeichert.';
                const datenZeile = el('erzaehl-anlassgeschichte-daten');
                if (datenZeile) {
                    datenZeile.textContent = erzaehlDatenZeile(ergebnis.daten);
                    datenZeile.hidden = !datenZeile.textContent;
                }
                await vorlesenText(ergebnis.geschichte, el('erzaehl-anlassgeschichte-vorlesen'));
            } else {
                console.error('Fehler bei Anlass-Geschichte:', ergebnis.fehler);
                if (hinweis) hinweis.textContent = `Anlass-Geschichte fehlgeschlagen: ${ergebnis.fehler}`;
            }
        } catch (e) {
            console.error('Netzwerkfehler bei Anlass-Geschichte:', e);
            if (hinweis) hinweis.textContent = `Netzwerkfehler bei Anlass-Geschichte: ${e.message || e}`;
        } finally {
            if (btn) {
                btn.disabled = false;
                btn.textContent = altText;
            }
        }
    }

    async function bildZeigen() {
        const detail = zustand.detail;
        const bild = el('erzaehl-bild');
        const platzhalter = el('erzaehl-bild-platzhalter');
        const zaehler = el('erzaehl-zaehler');
        const zurueckBtn = el('erzaehl-zurueck-zur-liste'); // Back-Taste in der Diashow-Spalte (siehe HTML)

        if (!detail) return;
        const dateien = Array.isArray(detail.datei_kennungen) ? detail.datei_kennungen : [];
        const n = dateien.length;

        if (zaehler) zaehler.textContent = `${n ? zustand.index + 1 : 0} / ${n}`;
        personenAnzeigen();
        bildInfoAnzeigen();

        if (bild) { bild.hidden = true; }
        if (platzhalter) { platzhalter.hidden = false; platzhalter.textContent = '… lädt'; }

        objekteFreigeben(); // vorheriges Bild raus, bevor das neue kommt

        if (n === 0) {
            if (platzhalter) platzhalter.textContent = 'Keine Bilder in diesem Ereignis.';
            geschichtenAnzeigen();
            return;
        }

        const kennung = dateien[zustand.index];
        const meinIndex = zustand.index;
        const meinDetail = zustand.detail;
        const objektUrl = await bildLaden(bildUrl(kennung, GROESSE_GROSS));
        // Veraltete Antwort (schnell weitergeklickt / Ereignis gewechselt):
        // verwerfen, sonst zeigt die Diashow ein anderes Bild als der Zähler
        // und eine Geschichte landet am falschen Foto.
        if (zustand.index !== meinIndex || zustand.detail !== meinDetail || zustand.ansicht !== 'einzel') {
            if (objektUrl) {
                try { URL.revokeObjectURL(objektUrl); } catch (_e) { /* schon weg */ }
                zustand.objektUrls.delete(objektUrl);
            }
            return;
        }
        if (!objektUrl) {
            if (platzhalter) platzhalter.textContent = 'Bild nicht verfügbar.';
        } else if (bild) {
            bild.src = objektUrl;
            bild.alt = `Bild ${zustand.index + 1} von ${n}`;
            bild.hidden = false;
            if (platzhalter) platzhalter.hidden = true;
        }

        // --- Bild-Editor B5 & Selektiver Privat-Schutz ---
        const dateiKennung = String(kennung);
        const privSet = erzaehlPrivateBilderLaden();
        const entsperrtSet = erzaehlEntsperrteBilderLaden();
        const privat = erzaehlBildIstPrivat(dateiKennung, zustand.bilderInfo, meinDetail, privSet, entsperrtSet);
        const sperreEl = el('erzaehl-privat-sperre');
        const toggleBtn = el('erzaehl-privat-toggle');
        const editorBtn = el('erzaehl-bild-editor-btn');

        if (toggleBtn) {
            toggleBtn.classList.toggle('privat-aktiv', privat);
            toggleBtn.textContent = privat ? '🔒 Privat (aktiv)' : '🔓 Nicht privat';
            toggleBtn.onclick = (ev) => {
                ev.stopPropagation();
                if (privat) {
                    privSet.delete(dateiKennung);
                    entsperrtSet.add(dateiKennung);
                    zustand.aufgedeckteBilder.add(dateiKennung);
                } else {
                    entsperrtSet.delete(dateiKennung);
                    privSet.add(dateiKennung);
                    zustand.aufgedeckteBilder.delete(dateiKennung);
                }
                erzaehlBildPrivatSpeichern(privSet);
                erzaehlEntsperrteBilderSpeichern(entsperrtSet);
                bildZeigen();
            };
        }

        const aufdecken = (ev) => {
            if (ev) {
                try { ev.preventDefault(); } catch (_e) {}
                try { ev.stopPropagation(); } catch (_e) {}
            }
            zustand.aufgedeckteBilder.add(dateiKennung);
            if (bild) bild.classList.remove('erzaehl-privat-verdeckt');
            if (sperreEl) {
                sperreEl.hidden = true;
                sperreEl.style.display = 'none';
            }
        };

        const beschreibungToggleBtn = el('erzaehl-beschreibung-toggle-btn');
        const beschreibungEditor = el('erzaehl-beschreibung-editor');
        const beschreibungInput = el('erzaehl-beschreibung-input');
        const beschreibungSpeichernBtn = el('erzaehl-beschreibung-speichern-btn');
        const beschreibungAbbrechenBtn = el('erzaehl-beschreibung-abbrechen-btn');
        const beschreibungTextEl = el('erzaehl-bild-beschreibung');

        if (beschreibungToggleBtn) {
            beschreibungToggleBtn.onclick = (ev) => {
                ev.stopPropagation();
                const infoBlock = el('erzaehl-bild-info');
                if (infoBlock) infoBlock.hidden = false;
                const gesichtBearbeiten = el('erzaehl-gesicht-bearbeiten');
                if (gesichtBearbeiten) gesichtBearbeiten.hidden = true;
                if (beschreibungEditor) {
                    const warVersteckt = beschreibungEditor.hidden;
                    beschreibungEditor.hidden = !warVersteckt;
                    if (warVersteckt && beschreibungInput) {
                        const aktuell = (bild ? bild.dataset.beschreibung : '') || (beschreibungTextEl ? (beschreibungTextEl.textContent === 'Keine Bildbeschreibung hinterlegt.' ? '' : beschreibungTextEl.textContent) : '') || '';
                        beschreibungInput.value = aktuell;
                        beschreibungInput.focus();
                        try { infoBlock.scrollIntoView({ behavior: 'smooth', block: 'nearest' }); } catch (_e) {}
                    }
                }
            };
        }
        if (beschreibungAbbrechenBtn) {
            beschreibungAbbrechenBtn.onclick = (ev) => {
                ev.stopPropagation();
                if (beschreibungEditor) beschreibungEditor.hidden = true;
                const infoBlock = el('erzaehl-bild-info');
                const ortBlock = el('erzaehl-bild-ort');
                const textBlock = el('erzaehl-bild-beschreibung');
                const datumBlock = el('erzaehl-bild-datum');
                const hatOrt = ortBlock && !ortBlock.hidden && ortBlock.textContent.trim();
                const hatText = textBlock && !textBlock.hidden && textBlock.textContent.trim();
                const hatDatum = datumBlock && !datumBlock.hidden && datumBlock.textContent.trim();
                if (infoBlock && !hatOrt && !hatText && !hatDatum) {
                    infoBlock.hidden = true;
                }
            };
        }
        if (beschreibungSpeichernBtn) {
            beschreibungSpeichernBtn.onclick = async (ev) => {
                ev.stopPropagation();
                if (!beschreibungInput) return;
                const neuerText = beschreibungInput.value.trim();
                try {
                    const res = await jsonSenden('/api/erzaehlen/bild-beschreibung', {
                        fileid: String(dateiKennung),
                        beschreibung: neuerText
                    });
                    if (res && res.ok) {
                        if (beschreibungTextEl) {
                            beschreibungTextEl.textContent = neuerText || 'Keine Bildbeschreibung hinterlegt.';
                            beschreibungTextEl.hidden = false;
                            beschreibungTextEl.style.color = neuerText ? 'var(--text-secondary)' : 'var(--text-muted)';
                        }
                        const beschrVorlesenBtn = el('erzaehl-bild-beschreibung-vorlesen');
                        if (beschrVorlesenBtn) beschrVorlesenBtn.hidden = !neuerText;
                        if (bild) bild.dataset.beschreibung = neuerText;
                        if (zustand.bilderInfo && zustand.bilderInfo.bilder) {
                            if (!zustand.bilderInfo.bilder[String(dateiKennung)]) zustand.bilderInfo.bilder[String(dateiKennung)] = {};
                            zustand.bilderInfo.bilder[String(dateiKennung)].beschreibung = neuerText;
                        }
                        const infoBlock = el('erzaehl-bild-info');
                        if (infoBlock) infoBlock.hidden = false;
                        if (beschreibungEditor) beschreibungEditor.hidden = true;
                    }
                } catch (e) {
                    console.error('Fehler beim Speichern der Bildbeschreibung:', e);
                }
            };
        }

        // --- Aufnahmedatum korrigieren (Paket 5, 08.11.2026) -------------------
        // Anzeige: 📅 … · Original|korrigiert (bildInfoAnzeigen + erzaehlDatumAnzeigeText).
        // Hier: Editor öffnen, speichern, Korrektur aufheben.
        const datumBearbeitenBtn = el('erzaehl-bild-datum-bearbeiten');
        const datumEditor = el('erzaehl-datum-editor');
        const datumInput = el('erzaehl-datum-eingabe');
        const datumSpeichernBtn = el('erzaehl-datum-speichern');
        const datumLoeschenBtn = el('erzaehl-datum-loeschen');
        const datumAbbrechenBtn = el('erzaehl-datum-abbrechen');
        const datumHinweis = el('erzaehl-datum-hinweis');
        if (datumEditor) datumEditor.hidden = true;          // beim Bildwechsel immer zu
        if (datumBearbeitenBtn) {
            datumBearbeitenBtn.onclick = (ev) => {
                ev.stopPropagation();
                if (!datumEditor || !datumInput) return;
                const eintrag = (zustand.bilderInfo && zustand.bilderInfo.bilder)
                    ? zustand.bilderInfo.bilder[String(dateiKennung)] : null;
                const stand = eintrag ? eintrag.datum : null;
                datumInput.value = (stand && typeof stand.datum === 'string') ? stand.datum : '';
                if (datumHinweis) datumHinweis.textContent = '';
                datumEditor.hidden = false;
                const infoBlock = el('erzaehl-bild-info');
                if (infoBlock) infoBlock.hidden = false;
                datumInput.focus();
            };
        }
        if (datumAbbrechenBtn) {
            datumAbbrechenBtn.onclick = (ev) => {
                ev.stopPropagation();
                if (datumEditor) datumEditor.hidden = true;
            };
        }
        if (datumSpeichernBtn) {
            datumSpeichernBtn.onclick = async (ev) => {
                ev.stopPropagation();
                if (!datumInput) return;
                if (datumHinweis) datumHinweis.textContent = '';
                try {
                    const res = await jsonSenden(`/api/erzaehlen/bilder/${encodeURIComponent(dateiKennung)}/datum`, {
                        datum: datumInput.value.trim()
                    });
                    if (res && res.ok) {
                        if (zustand.bilderInfo && zustand.bilderInfo.bilder) {
                            if (!zustand.bilderInfo.bilder[String(dateiKennung)]) zustand.bilderInfo.bilder[String(dateiKennung)] = {};
                            zustand.bilderInfo.bilder[String(dateiKennung)].datum = res.stand || null;
                        }
                        if (datumEditor) datumEditor.hidden = true;
                        bildInfoAnzeigen();
                    } else if (datumHinweis) {
                        datumHinweis.textContent = (res && (res.detail || res.error)) || 'Datum konnte nicht gespeichert werden.';
                    }
                } catch (e) {
                    console.error('Fehler beim Speichern des Aufnahmedatums:', e);
                    if (datumHinweis) datumHinweis.textContent = 'Netzwerkfehler beim Speichern.';
                }
            };
        }
        if (datumLoeschenBtn) {
            datumLoeschenBtn.onclick = async (ev) => {
                ev.stopPropagation();
                if (datumHinweis) datumHinweis.textContent = '';
                try {
                    const res = await jsonSenden(`/api/erzaehlen/bilder/${encodeURIComponent(dateiKennung)}/datum`, { datum: '' });
                    if (res && res.ok) {
                        if (zustand.bilderInfo && zustand.bilderInfo.bilder) {
                            if (!zustand.bilderInfo.bilder[String(dateiKennung)]) zustand.bilderInfo.bilder[String(dateiKennung)] = {};
                            zustand.bilderInfo.bilder[String(dateiKennung)].datum = res.stand || null;
                        }
                        if (datumInput) datumInput.value = '';
                        if (datumEditor) datumEditor.hidden = true;
                        bildInfoAnzeigen();
                    } else if (datumHinweis) {
                        datumHinweis.textContent = (res && (res.detail || res.error)) || 'Original konnte nicht wiederhergestellt werden.';
                    }
                } catch (e) {
                    console.error('Fehler beim Aufheben der Datumskorrektur:', e);
                    if (datumHinweis) datumHinweis.textContent = 'Netzwerkfehler beim Aufheben.';
                }
            };
        }

        
        // KI-Bildgeschichten-Generator (Ich-Form vs. Erzählersicht) (31.10.2026)
        const kiBtn = el('erzaehl-ki-geschichte-btn');
        const persToggle = el('erzaehl-perspektive-toggle');
        if (persToggle) {
            perspektiveAktualisieren();
            persToggle.onclick = perspektiveUmschalten;
        }

        if (kiBtn) {
            kiBtn.onclick = async (ev) => {
                ev.stopPropagation();
                kiBtn.disabled = true;
                const altText = kiBtn.textContent;
                kiBtn.textContent = '✨ Generiere…';
                const hinweis = el('erzaehl-hinweis');
                try {
                    audioVorabFreischalten();
                    // G1: keine ``notiz`` mehr an den Server (das Backend sammelt sie selbst); die
                    // erzeugte Geschichte wird als Bildgeschichte gespeichert, nicht ins Notizfeld.
                    const ergebnis = await geschichteErzeugen('bildgeschichte', {
                        dateiKennung: kennung,
                        beschreibung: (bild && bild.dataset ? bild.dataset.beschreibung : '') || '',
                        ort: el('erzaehl-bild-ort-text') ? el('erzaehl-bild-ort-text').textContent.replace(/^Ort:\s*/, '') : '',
                        datum: (meinDetail && meinDetail.datum) || '',
                    });
                    if (ergebnis.ok) {
                        if (hinweis) hinweis.textContent = '';
                        await vorlesenText(ergebnis.geschichte, el('erzaehl-bildgeschichte-vorlesen'));
                    } else {
                        console.error('Fehler bei der Bildgeschichte:', ergebnis.fehler);
                        if (hinweis) hinweis.textContent = `Bildgeschichte fehlgeschlagen: ${ergebnis.fehler}`;
                    }
                } catch (e) {
                    console.error('Netzwerkfehler bei der Bildgeschichte:', e);
                } finally {
                    kiBtn.disabled = false;
                    kiBtn.textContent = altText;
                }
            };
        }

        // Wisch-Reihe fuers Vollbild (Wunsch Sebastian 12.11.2026, Abend): die
        // Datei-Kennungen DIESER Ansicht plus die Stelle des offenen Bildes.
        // Ohne Anlass (oder bei nur einem Bild) kommt {} zurueck — dann gibt es
        // kein Wischen, alles bleibt wie bisher.
        function erzaehlVollbildReihe(dateiKennung) {
            const dateien = (zustand.detail && Array.isArray(zustand.detail.datei_kennungen)) ? zustand.detail.datei_kennungen : [];
            const index = dateien.indexOf(dateiKennung);
            if (dateien.length < 2 || index < 0) return {};
            const bilder = (zustand.bilderInfo && zustand.bilderInfo.bilder) || {};
            return {
                reihe: dateien.map((k) => ({
                    kennung: k,
                    fileid: k,
                    datum: erzaehlDatumFuer(k),
                    beschreibung: (bilder[k] && typeof bilder[k].beschreibung === 'string') ? bilder[k].beschreibung : '',
                })),
                index: index,
            };
        }

        // Anzeigetext des Aufnahmedatums DIESES Bildes fuers Vollbild
        // (Wunsch Sebastian 12.11.2026) — aus den schon geladenen Bild-Infos.
        function erzaehlDatumFuer(dateiKennung) {
            const bilder = (zustand.bilderInfo && zustand.bilderInfo.bilder) || null;
            const eintrag = bilder ? bilder[dateiKennung] : null;
            return erzaehlDatumAnzeigeText(eintrag ? eintrag.datum : null) || '';
        }
        if (editorBtn) {
            editorBtn.onclick = (ev) => {
                ev.stopPropagation();
                if (typeof zeigeBildVollbild === 'function' && bild) {
                    zeigeBildVollbild(bild, zustand.gesichter || [], Object.assign({
                        fileid: dateiKennung,
                        datum: erzaehlDatumFuer(dateiKennung),
                        beschreibung: (bild && bild.dataset ? bild.dataset.beschreibung : '') || '',
                        onClose: (blattZiel) => {
                            // Wurde im Vollbild gewischt? Dann springt die Ansicht
                            // ans zuletzt gesehene Bild (Sebastians Wunsch).
                            if (blattZiel && blattZiel.kennung) {
                                const dateien = (zustand.detail && Array.isArray(zustand.detail.datei_kennungen)) ? zustand.detail.datei_kennungen : [];
                                const i = dateien.indexOf(blattZiel.kennung);
                                if (i >= 0 && typeof bildOeffnen === 'function') bildOeffnen(i);
                            }
                            nachGesichtAenderung();
                        }
                    }, erzaehlVollbildReihe(dateiKennung)));
                }
            };
        }

        if (sperreEl) {
            sperreEl.onclick = aufdecken;
            sperreEl.onpointerdown = aufdecken;
            const aufdeckenBtn = el('erzaehl-privat-aufdecken-btn');
            if (aufdeckenBtn) {
                aufdeckenBtn.onclick = aufdecken;
                aufdeckenBtn.onpointerdown = aufdecken;
            }
        }

        if (privat && !zustand.aufgedeckteBilder.has(dateiKennung)) {
            if (bild) bild.classList.add('erzaehl-privat-verdeckt');
            if (sperreEl) {
                sperreEl.hidden = false;
                sperreEl.style.display = 'flex';
            }
        } else {
            if (bild) bild.classList.remove('erzaehl-privat-verdeckt');
            if (sperreEl) {
                sperreEl.hidden = true;
                sperreEl.style.display = 'none';
            }
        }

        if (bild) {
            bild.style.cursor = 'pointer';
            bild.onclick = (ev) => {
                if (privat && !zustand.aufgedeckteBilder.has(dateiKennung)) {
                    aufdecken(ev);
                    return;
                }
                ev.stopPropagation();
                if (typeof zeigeBildVollbild === 'function') {
                    zeigeBildVollbild(bild, zustand.gesichter || [], Object.assign({
                        fileid: dateiKennung,
                        datum: erzaehlDatumFuer(dateiKennung),
                        beschreibung: (bild && bild.dataset ? bild.dataset.beschreibung : '') || '',
                        onClose: (blattZiel) => {
                            // Wurde im Vollbild gewischt? Dann springt die Ansicht
                            // ans zuletzt gesehene Bild (Sebastians Wunsch).
                            if (blattZiel && blattZiel.kennung) {
                                const dateien = (zustand.detail && Array.isArray(zustand.detail.datei_kennungen)) ? zustand.detail.datei_kennungen : [];
                                const i = dateien.indexOf(blattZiel.kennung);
                                if (i >= 0 && typeof bildOeffnen === 'function') bildOeffnen(i);
                            }
                            nachGesichtAenderung();
                        }
                    }, erzaehlVollbildReihe(dateiKennung)));
                }
            };
        }
        geschichtenAnzeigen();
        gesichterLaden();
        void zurueckBtn; // nur Referenz, damit Linter den Namen nicht als unbenutzt meldet
    }

    function geschichtenAnzeigen() {
        // Übersicht: Geschichten zur ganzen Gruppe über dem Raster;
        // Einzelansicht: zu diesem Bild + zur ganzen Gruppe unter dem Bild.
        const imRaster = zustand.ansicht !== 'einzel';
        leseBereichAnzeigen();   // G1: erzeugte Geschichte getrennt von den Notizen
        const container = el(imRaster ? 'erzaehl-gruppen-geschichten' : 'erzaehl-geschichten');
        const anderer = el(imRaster ? 'erzaehl-geschichten' : 'erzaehl-gruppen-geschichten');
        if (anderer) anderer.textContent = '';
        if (!container) return;
        container.textContent = '';
        const detail = zustand.detail;
        if (!detail || !Array.isArray(detail.geschichten)) return;

        // G1: Die Notizliste zeigt nur Notizen (istNotiz) — keine Bild-/Anlassgeschichte, keinen Altbestand.
        const notizen = detail.geschichten.filter((g) => g && istNotiz(g));
        const dateiKennung = aktuelleDateiKennung();
        const zumBild = notizen.filter((g) => g.datei_kennung === dateiKennung);
        const zumEreignis = notizen.filter((g) => g.datei_kennung == null);

        const abschnitt = (titel, liste) => {
            if (!liste.length) return;
            const kopf = document.createElement('div');
            kopf.className = 'sheet-group';
            kopf.textContent = titel;
            container.appendChild(kopf);
            liste.forEach((g) => {
                const zeile = document.createElement('div');
                zeile.className = 'erzaehl-geschichte-zeile';

                // Ansichtsmodus
                const ansicht = document.createElement('div');
                ansicht.className = 'erzaehl-geschichte-ansicht';

                const text = document.createElement('div');
                text.className = 'erzaehl-geschichte-text';
                text.textContent = g.text || '';
                text.title = 'Tippen zum Bearbeiten dieser Erinnerung';
                text.style.cursor = 'pointer';

                const meta = document.createElement('div');
                meta.className = 'erzaehl-geschichte-meta';
                meta.style.display = 'flex';
                meta.style.justifyContent = 'space-between';
                meta.style.alignItems = 'center';

                const metaInfo = document.createElement('span');
                const abf = g.abfrage ? ` · Abfrage: „${g.abfrage}“` : '';
                metaInfo.textContent = `${g.zeit || ''} · ${g.quelle || ''}${abf}`;
                meta.appendChild(metaInfo);

                const metaAktionen = document.createElement('div');
                metaAktionen.style.display = 'flex';
                metaAktionen.style.gap = '4px';

                const editBtn = document.createElement('button');
                editBtn.className = 'erzaehl-geschichte-edit-btn';
                editBtn.type = 'button';
                editBtn.title = 'Erinnerung bearbeiten';
                editBtn.textContent = '✏️';
                editBtn.style.background = 'transparent';
                editBtn.style.border = 'none';
                editBtn.style.cursor = 'pointer';
                editBtn.style.fontSize = '0.82rem';
                editBtn.style.padding = '2px 4px';
                metaAktionen.appendChild(editBtn);

                const geschichteBtn = document.createElement('button');
                geschichteBtn.className = 'erzaehl-geschichte-keine-notiz-btn';
                geschichteBtn.type = 'button';
                geschichteBtn.title = 'Das ist keine Notiz, sondern eine Geschichte';
                geschichteBtn.setAttribute('aria-label', 'Das ist keine Notiz, sondern eine Geschichte');
                geschichteBtn.textContent = '📖';
                geschichteBtn.style.background = 'transparent';
                geschichteBtn.style.border = 'none';
                geschichteBtn.style.cursor = 'pointer';
                geschichteBtn.style.fontSize = '0.82rem';
                geschichteBtn.style.padding = '2px 4px';
                geschichteBtn.onclick = async (ev) => {
                    ev.stopPropagation();
                    if (!confirm('Diesen Text als Geschichte führen statt als Notiz? Nichts wird gelöscht.')) return;
                    const ergebnis = await alsGeschichteMarkieren(g);
                    if (!ergebnis.ok) alert(ergebnis.fehler || 'Konnte nicht gespeichert werden.');
                };
                metaAktionen.appendChild(geschichteBtn);

                const delBtn = document.createElement('button');
                delBtn.className = 'erzaehl-geschichte-delete-btn';
                delBtn.type = 'button';
                delBtn.title = 'Erinnerung löschen';
                delBtn.textContent = '🗑️';
                delBtn.style.background = 'transparent';
                delBtn.style.border = 'none';
                delBtn.style.cursor = 'pointer';
                delBtn.style.fontSize = '0.82rem';
                delBtn.style.padding = '2px 4px';
                delBtn.onclick = async (ev) => {
                    ev.stopPropagation();
                    if (!confirm('Möchtest du diese Erinnerung wirklich löschen?')) return;
                    try {
                        const delRes = await fetch(`${apiBase()}/api/erzaehlen/geschichten/${encodeURIComponent(g.id)}`, {
                            method: 'DELETE',
                        });
                        if (!delRes.ok) throw new Error('Löschen fehlgeschlagen');
                        if (zustand.detail && Array.isArray(zustand.detail.geschichten)) {
                            zustand.detail.geschichten = zustand.detail.geschichten.filter(x => x && x.id !== g.id);
                        }
                        geschichtenAnzeigen();
                        kachelMarkerAktualisieren();
                    } catch (err) {
                        alert('Fehler beim Löschen: ' + err.message);
                    }
                };
                metaAktionen.appendChild(delBtn);

                meta.appendChild(metaAktionen);

                ansicht.appendChild(text);
                ansicht.appendChild(meta);
                zeile.appendChild(ansicht);

                // Inline-Editor
                const editor = document.createElement('div');
                editor.className = 'erzaehl-geschichte-editor';
                editor.hidden = true;

                const input = document.createElement('textarea');
                input.rows = 2;
                input.maxLength = 20000;
                input.style.width = '100%';
                input.style.boxSizing = 'border-box';
                input.style.borderRadius = '6px';
                input.style.padding = '6px';
                input.style.background = 'var(--bg-feld, #1a2332)';
                input.style.color = 'inherit';
                input.style.border = '1px solid var(--linie, #304562)';
                input.value = g.text || '';

                const btnRow = document.createElement('div');
                btnRow.style.display = 'flex';
                btnRow.style.gap = '8px';
                btnRow.style.marginTop = '6px';

                const speicherBtn = document.createElement('button');
                speicherBtn.className = 'erzaehl-steuer-btn';
                speicherBtn.type = 'button';
                speicherBtn.textContent = '💾 Speichern';

                const abbrechBtn = document.createElement('button');
                abbrechBtn.className = 'erzaehl-steuer-btn';
                abbrechBtn.type = 'button';
                abbrechBtn.textContent = 'Abbrechen';
                abbrechBtn.style.background = 'transparent';
                abbrechBtn.style.border = '1px solid var(--linie, #304562)';

                btnRow.appendChild(speicherBtn);
                btnRow.appendChild(abbrechBtn);
                editor.appendChild(input);
                editor.appendChild(btnRow);
                zeile.appendChild(editor);

                const bearbeitenStarten = (ev) => {
                    if (ev) ev.stopPropagation();
                    input.value = g.text || '';
                    ansicht.hidden = true;
                    editor.hidden = false;
                    input.focus();
                };

                const bearbeitenAbbrechen = (ev) => {
                    if (ev) ev.stopPropagation();
                    editor.hidden = true;
                    ansicht.hidden = false;
                };

                text.onclick = bearbeitenStarten;
                editBtn.onclick = bearbeitenStarten;
                abbrechBtn.onclick = bearbeitenAbbrechen;

                speicherBtn.onclick = async (ev) => {
                    if (ev) ev.stopPropagation();
                    const neuerText = input.value.trim();
                    if (!neuerText) return;
                    speicherBtn.disabled = true;
                    speicherBtn.textContent = 'Speichert…';
                    try {
                        const body = erzaehlGeschichteKoerper(
                            zustand.aktuellesEreignis,
                            neuerText,
                            g.datei_kennung,
                            g.id,
                            null,
                            'tippen',
                            null,
                            g.notiz_bestaetigt === true
                        );
                        const res = await jsonSenden('/api/erzaehlen/geschichten', body);
                        if (res && res.ok) {
                            if (zustand.detail && Array.isArray(zustand.detail.geschichten)) {
                                const idx = zustand.detail.geschichten.findIndex((alt) => alt.id === g.id);
                                if (idx !== -1) {
                                    zustand.detail.geschichten.splice(idx, 1, res.geschichte);
                                } else {
                                    zustand.detail.geschichten.push(res.geschichte);
                                }
                            }
                            geschichtenAnzeigen();
                        } else {
                            alert((res && (res.detail || res.error)) || 'Konnte nicht gespeichert werden.');
                            speicherBtn.disabled = false;
                            speicherBtn.textContent = '💾 Speichern';
                        }
                    } catch (e) {
                        console.error('Fehler beim Aktualisieren der Geschichte:', e);
                        speicherBtn.disabled = false;
                        speicherBtn.textContent = '💾 Speichern';
                    }
                };

                container.appendChild(zeile);
            });
        };

        if (!imRaster) abschnitt('Zu diesem Bild', zumBild);
        abschnitt('Zur ganzen Gruppe', zumEreignis);

        // Kopfzeile mit dem Vorlese-Knopf nur zeigen, wenn hier etwas steht
        // (07.10.2026): Notizen vorlesen können.
        const kopfZeile = el(imRaster ? 'erzaehl-gruppen-geschichten-kopf' : 'erzaehl-geschichten-kopf');
        const kopfAnderer = el(imRaster ? 'erzaehl-geschichten-kopf' : 'erzaehl-gruppen-geschichten-kopf');
        if (kopfAnderer) kopfAnderer.hidden = true;
        if (kopfZeile) kopfZeile.hidden = container.childElementCount === 0;
    }

    function diashowSchritt(richtung) {
        if (zustand.ansicht !== 'einzel') return; // in der Übersicht gibt es kein Blättern
        gesichtMelden('', false);
        const detail = zustand.detail;
        if (!detail || !Array.isArray(detail.datei_kennungen)) return;
        zustand.index = erzaehlIndex(zustand.index, detail.datei_kennungen.length, richtung);
        bildZeigen();
    }

    // ---- Geschichte speichern -------------------------------------------

    /** Speichert den Text des Notizfelds als Notiz (quelle "tippen", ohne ``art``).
     *  Rückgabe: true, wenn gespeichert (oder der Anlass inzwischen gewechselt ist), sonst false. */
    async function geschichteSpeichern(ersetztId = null, abfrageText = null) {
        const feld = el('erzaehl-text');
        const hinweis = el('erzaehl-hinweis');
        if (!feld) return false;
        const text = feld.value.trim();
        if (!text) return false;
        if (zustand.ansicht === 'oberanlass' && zustand.aktuellerOberanlass
            && zustand.oberanlassDaten && zustand.oberanlassDaten.gruppe) {
            const g = zustand.oberanlassDaten.gruppe;
            const kombiniert = (g.notiz && g.notiz.trim()) ? `${g.notiz.trim()}\n${text}` : text;
            const ok = await gruppeSenden({
                titel: g.titel,
                kennungen: (g.kennungen || []).slice(),
                tage: g.tage || [],
                notiz: kombiniert,
                gruppe_id: g.gruppe_id,
            });
            if (!ok) return false;
            feld.value = '';
            zustand.entwurf.oberanlass = '';
            g.notiz = kombiniert;
            const idx = gruppenDaten.findIndex((x) => x && x.gruppe_id === g.gruppe_id);
            if (idx >= 0) gruppenDaten[idx].notiz = kombiniert;
            oberanlassZeichnen(zustand.oberanlassDaten);
            ereignislisteZeichnen();
            anlassHinweis('Notiz zum Oberanlass gespeichert.');
            return true;
        }
        if (!zustand.aktuellesEreignis) return false;

        // Übersicht -> Geschichte zur ganzen Gruppe (ohne Bild),
        // Einzelansicht -> zu diesem Bild.
        const dk = zustand.ansicht === 'einzel' ? aktuelleDateiKennung() : null;
        const kennung = zustand.aktuellesEreignis;
        const body = erzaehlGeschichteKoerper(
            kennung, text, dk,
            typeof ersetztId === 'string' ? ersetztId : null,
            typeof abfrageText === 'string' ? abfrageText : null);

        try {
            const res = await fetch(`${apiBase()}/api/erzaehlen/geschichten`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(body),
            });
            const daten = await res.json().catch(() => ({}));
            if (!res.ok || daten.ok !== true) {
                if (hinweis) hinweis.textContent = daten.detail || daten.error || 'Speichern fehlgeschlagen.';
                return false;
            }
            if (zustand.aktuellesEreignis !== kennung) {
                // Inzwischen weitergewischt: gespeichert ist am richtigen Anlass;
                // dessen aufgehobener Entwurf ist damit erledigt, das neue Feld bleibt.
                zustand.entwurfJeAnlass.delete(kennung);
                return true;
            }
            feld.value = '';
            if (hinweis) hinweis.textContent = '';
            // Frisch anhängen, damit „Zu diesem Bild"/„Zum Ereignis" sofort
            // die neue Notiz zeigt — ohne kompletten Nachlade-Rundlauf. Die Antwort
            // trägt ``ist_notiz`` (G1), die Notizliste rendert also ohne Neuladen richtig.
            if (zustand.detail && Array.isArray(zustand.detail.geschichten)) {
                zustand.detail.geschichten.push(daten.geschichte);
            }
            geschichtenAnzeigen();
            kachelMarkerAktualisieren();
            return true;
        } catch (_e) {
            if (hinweis) hinweis.textContent = 'Verbindung zum Backend fehlgeschlagen.';
            return false;
        }
    }

    // ---- Mikrofon (wie app.js: AudioWorklet -> WAV -> Transkript) --------

    let audioContext = null;
    let workletNode = null;
    let sourceNode = null;
    let audioStream = null;
    let pcmChunks = [];

    function micStatusSetzen(text) {
        const zeile = el('erzaehl-mic-status');
        if (!zeile) return;
        if (!text) { zeile.hidden = true; zeile.textContent = ''; return; }
        zeile.hidden = false;
        zeile.textContent = text;
    }

    function aufnahmeFreigeben() {
        if (workletNode) { try { workletNode.port.onmessage = null; workletNode.disconnect(); } catch (_e) {} workletNode = null; }
        if (sourceNode) { try { sourceNode.disconnect(); } catch (_e) {} sourceNode = null; }
        if (audioContext) { try { audioContext.close(); } catch (_e) {} audioContext = null; }
        if (audioStream) { try { audioStream.getTracks().forEach((t) => t.stop()); } catch (_e) {} audioStream = null; }
    }

    function aufnahmeAbbrechen() {
        if (!zustand.aufnahmeLaeuft) return;
        zustand.aufnahmeLaeuft = false;
        pcmChunks = [];
        aufnahmeFreigeben();
        micStatusSetzen('');
    }

    /** Float32-Blöcke [-1,1] -> WAV-Datei (PCM 16 Bit, Mono) — wie app.js. */
    function _erzaehlEncodeWav(chunks, sampleRate) {
        let samples = 0;
        for (const chunk of chunks) samples += chunk.length;
        const buffer = new ArrayBuffer(44 + samples * 2);
        const view = new DataView(buffer);
        const writeString = (offset, str) => {
            for (let i = 0; i < str.length; i++) view.setUint8(offset + i, str.charCodeAt(i));
        };
        writeString(0, 'RIFF');
        view.setUint32(4, 36 + samples * 2, true);
        writeString(8, 'WAVE');
        writeString(12, 'fmt ');
        view.setUint32(16, 16, true);
        view.setUint16(20, 1, true);
        view.setUint16(22, 1, true);
        view.setUint32(24, sampleRate, true);
        view.setUint32(28, sampleRate * 2, true);
        view.setUint16(32, 2, true);
        view.setUint16(34, 16, true);
        writeString(36, 'data');
        view.setUint32(40, samples * 2, true);
        let offset = 44;
        for (const chunk of chunks) {
            for (let i = 0; i < chunk.length; i++) {
                const s = Math.max(-1, Math.min(1, chunk[i]));
                view.setInt16(offset, s * 0x7FFF, true);
                offset += 2;
            }
        }
        return new Blob([buffer], { type: 'audio/wav' });
    }

    async function aufnahmeStarten() {
        if (zustand.aufnahmeLaeuft) { aufnahmeStoppen(); return; }
        if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
            micStatusSetzen('Mikrofon nur über localhost/HTTPS verfügbar.');
            return;
        }
        try {
            audioStream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1 } });
            audioContext = new (window.AudioContext || window.webkitAudioContext)();
            if (audioContext.state === 'suspended') await audioContext.resume();
            await audioContext.audioWorklet.addModule('pcm-recorder.js');
            pcmChunks = [];
            sourceNode = audioContext.createMediaStreamSource(audioStream);
            workletNode = new AudioWorkletNode(audioContext, 'pcm-recorder');
            workletNode.port.onmessage = (event) => {
                pcmChunks.push(event.data);
                if (zustand.aufnahmeLaeuft) micStatusSetzen('hört zu …');
            };
            sourceNode.connect(workletNode);
            workletNode.connect(audioContext.destination);
            zustand.aufnahmeLaeuft = true;
            micStatusSetzen('Mikrofon offen');
        } catch (err) {
            aufnahmeFreigeben();
            zustand.aufnahmeLaeuft = false;
            micStatusSetzen('Mikrofon nicht verfügbar (' + (err && err.message ? err.message : '?') + ')');
        }
    }

    function aufnahmeStoppen() {
        if (!zustand.aufnahmeLaeuft) return;
        const sampleRate = audioContext ? audioContext.sampleRate : 48000;
        const chunks = pcmChunks;
        pcmChunks = [];
        zustand.aufnahmeLaeuft = false;
        aufnahmeFreigeben();
        if (!chunks.length) { micStatusSetzen(''); return; }
        transkribieren(_erzaehlEncodeWav(chunks, sampleRate));
    }

    async function transkribieren(blob) {
        micStatusSetzen('denkt nach …');
        const kennungVorher = zustand.aktuellesEreignis;
        const ansichtVorher = zustand.ansicht;
        try {
            const formData = new FormData();
            formData.append('file', blob, 'audio.wav');
            const res = await fetch(`${apiBase()}/api/sprache/transkript`, { method: 'POST', body: formData });
            const daten = await res.json().catch(() => ({}));
            const text = (typeof daten.text === 'string') ? daten.text.trim() : '';
            if (!text) { micStatusSetzen(''); return; }

            const befehl = erzaehlSprachbefehl(text);
            if (befehl === 'weiter') { blaettern(1); }
            else if (befehl === 'zurueck') { blaettern(-1); }
            else if (befehl === 'speichern') { await geschichteSpeichern(); }
            else {
                const ausgefuehrt = await window.appSprachbefehlAusfuehren?.(text);
                if (!ausgefuehrt) {
                    if (zustand.aktuellesEreignis !== kennungVorher || zustand.ansicht !== ansichtVorher) {
                        entwurfAnhaengen(kennungVorher, ansichtVorher, text);
                    } else {
                        const feld = el('erzaehl-text');
                        if (feld) {
                            const vorhanden = feld.value.trim();
                            feld.value = vorhanden ? vorhanden + ' ' + text : text;
                        }
                    }
                }
            }
        } catch (_e) {
            // Fehlertolerant: Diashow bleibt bedienbar, Diktat geht einmal verloren.
        } finally {
            micStatusSetzen('');
        }
    }

    // ---- Tastatur / Wischen ----------------------------------------------

    function tastaturBehandeln(ev) {
        if (!zustand.offen || el('erzaehl-diashow-spalte').hidden) return;
        const titelBlock = el('erzaehl-titel-bearbeiten');
        if (ev.key === 'Escape') {
            if (titelBlock && !titelBlock.hidden) titelBearbeitenSchliessen();
            else ebeneHoch();
            return;
        }
        // Pfeiltasten beim Tippen in einem Feld bewegen den Cursor, nicht die Diashow.
        if (ev.target && /^(INPUT|TEXTAREA)$/.test(ev.target.tagName || '')) return;
        // Einzelansicht: Bild; Übersicht: Anlass (#18).
        if (ev.key === 'ArrowRight') { blaettern(1); }
        else if (ev.key === 'ArrowLeft') { blaettern(-1); }
    }

    // Wischen über die ganze rechte Spalte (#18): Einzelansicht = Bild,
    // Übersicht = Anlass. Nicht in Eingabefeldern (dort wird Text markiert).
    let wischStartPunkt = null;
    function wischStart(ev) {
        const t = ev.touches && ev.touches[0];
        const imFeld = ev.target && (/^(INPUT|TEXTAREA)$/.test(ev.target.tagName || '')
            || (typeof ev.target.closest === 'function' && ev.target.closest('.erzaehl-gesichter')));
        wischStartPunkt = (t && !imFeld && (!ev.touches || ev.touches.length === 1)) ? { x: t.clientX, y: t.clientY } : null;
    }
    function wischEnde(ev) {
        if (!wischStartPunkt) return;
        const t = ev.changedTouches && ev.changedTouches[0];
        const start = wischStartPunkt;
        wischStartPunkt = null;
        if (!t) return;
        const richtung = erzaehlWischRichtung(t.clientX - start.x, t.clientY - start.y);
        if (richtung) blaettern(richtung);
    }
    function wischAbbruch() { wischStartPunkt = null; }

    // ---- Aufbau ------------------------------------------------------

    function init() {
        // Öffnen läuft über die Modul-Tab-Leiste (app.js); der Kopfzeilen-Knopf
        // #erzaehlen-btn entfiel am 08.11.2026 (war doppelt zur Tab-Leiste).
        if (typeof window !== 'undefined') window.erzaehlenOeffnen = sheetOeffnen;
        // Vom Bild-Vollbild aus einen Anlass öffnen (12.11.2026): Sheet zeigen
        // und das Detail laden — der Weg, den auch der Listen-Klick nimmt.
        async function oeffneAnlass(kennung) {
            if (!kennung) return;
            sheetOeffnen();
            await ereignisOeffnen(kennung, 'vor');
        }
        if (typeof window !== 'undefined') window.erzaehlAnlassOeffnen = oeffneAnlass;

        const schliessenBtn = el('erzaehlen-close');
        if (schliessenBtn) schliessenBtn.addEventListener('click', sheetSchliessenMitVerlauf);

        const sheet = el('erzaehlen-sheet');
        if (sheet) sheet.addEventListener('click', (ev) => { if (ev.target === sheet) sheetSchliessenMitVerlauf(); });

        const zurueckBtn = el('erzaehl-zurueck-zur-liste');
        if (zurueckBtn) zurueckBtn.addEventListener('click', ebeneHoch);
        const zumOberNavBtn = el('erzaehl-zurueck-zum-oberanlass');
        if (zumOberNavBtn) zumOberNavBtn.addEventListener('click', () => zurueckZumOberanlass(true));
        const zumOberEinzelBtn = el('erzaehl-einzel-zum-oberanlass');
        if (zumOberEinzelBtn) zumOberEinzelBtn.addEventListener('click', () => zurueckZumOberanlass(true));
        const zurUebersichtBtn = el('erzaehl-zur-uebersicht');
        if (zurUebersichtBtn) zurUebersichtBtn.addEventListener('click', ebeneHoch);

        const oberKiBtn = el('erzaehl-oberanlass-geschichte-btn');
        if (oberKiBtn) oberKiBtn.addEventListener('click', oberanlassGeschichteErstellen);
        const oberPersToggle = el('erzaehl-oberanlass-perspektive-toggle');
        if (oberPersToggle) oberPersToggle.addEventListener('click', perspektiveUmschalten);
        const oberVorlesen = el('erzaehl-oberanlass-geschichte-vorlesen');
        const oberVorlesenQuelle = 'erzaehl-oberanlass-geschichte-text';
        if (oberVorlesen) {
            oberVorlesen.addEventListener('click', () => vorlesen(oberVorlesenQuelle, oberVorlesen));
        }
        const oberHinzuBtn = el('erzaehl-oberanlass-hinzu-btn');
        if (oberHinzuBtn) {
            oberHinzuBtn.addEventListener('click', () => {
                if (!zustand.aktuellerOberanlass) return;
                const gid = zustand.aktuellerOberanlass;
                const listeSp = el('erzaehl-liste-spalte');
                if (listeSp && listeSp.hidden) zurZurListe();
                auswahlStarten('ziel', gid);
            });
        }
        const oberTagNeuBtn = el('erzaehl-oberanlass-tag-neu-btn');
        if (oberTagNeuBtn) {
            oberTagNeuBtn.addEventListener('click', () => {
                const g = zustand.oberanlassDaten && zustand.oberanlassDaten.gruppe;
                const box = el('erzaehl-oberanlass-tage');
                if (g && box) gruppenTagFormular(g, box, null);
            });
        }
        const oberAufloesenBtn = el('erzaehl-oberanlass-aufloesen-btn');
        if (oberAufloesenBtn) {
            oberAufloesenBtn.addEventListener('click', () => {
                const g = zustand.oberanlassDaten && zustand.oberanlassDaten.gruppe;
                if (g) gruppeAufloesen(g);
            });
        }
        const anlassVor = el('erzaehl-anlass-vor');
        if (anlassVor) anlassVor.addEventListener('click', () => anlassSchritt(-1));
        const anlassWeiter = el('erzaehl-anlass-weiter');
        if (anlassWeiter) anlassWeiter.addEventListener('click', () => anlassSchritt(1));
        window.addEventListener('popstate', verlaufZurueck);
        const titelAendern = el('erzaehl-titel-aendern');
        if (titelAendern) titelAendern.addEventListener('click', titelBearbeitenOeffnen);
        const titelEingabe = el('erzaehl-titel-eingabe');
        const titelOk = el('erzaehl-titel-speichern');
        if (titelOk && titelEingabe) titelOk.addEventListener('click', () => titelSpeichern(titelEingabe.value));
        if (titelEingabe) titelEingabe.addEventListener('keydown', (ev) => {
            if (ev.key === 'Enter') { ev.preventDefault(); titelSpeichern(titelEingabe.value); }
        });
        const titelAbbrechen = el('erzaehl-titel-abbrechen');
        if (titelAbbrechen) titelAbbrechen.addEventListener('click', titelBearbeitenSchliessen);
        const titelZurueck = el('erzaehl-titel-zuruecksetzen');
        if (titelZurueck) titelZurueck.addEventListener('click', () => titelSpeichern(''));

        const vorlesenGruppe = el('erzaehl-personen-vorlesen');
        if (vorlesenGruppe) vorlesenGruppe.addEventListener('click', () => vorlesen('erzaehl-personen-text', vorlesenGruppe));
        const vorlesenBild = el('erzaehl-bild-personen-vorlesen');
        if (vorlesenBild) vorlesenBild.addEventListener('click', () => vorlesen('erzaehl-bild-personen-text', vorlesenBild));
        // Notizen und Geschichten vorlesen (07.10.2026) — je Ansicht der
        // sichtbare Block; „alles" liest den ganzen Eintrag als Tagebuch.
        const vorlesenGeschichtenGruppe = el('erzaehl-gruppen-geschichten-vorlesen');
        if (vorlesenGeschichtenGruppe) {
            vorlesenGeschichtenGruppe.addEventListener('click', () => vorlesen('erzaehl-gruppen-geschichten', vorlesenGeschichtenGruppe));
        }
        const anlassKiBtn = el('erzaehl-anlass-geschichte-btn');
        if (anlassKiBtn) anlassKiBtn.addEventListener('click', anlassGeschichteErstellen);
        const anlassPersToggle = el('erzaehl-anlass-perspektive-toggle');
        if (anlassPersToggle) anlassPersToggle.addEventListener('click', perspektiveUmschalten);

        // --- Stapel-Datumskorrektur im Anlass (Paket 5, 08.11.2026) ------------
        // „📅 Datum übertragen": öffnet den Editor; „Übernehmen" ruft
        // POST /ereignisse/{kennung}/datum-uebertragen (modus basis|jahr).
        const anlassHinzuBtn = el('erzaehl-anlass-hinzu-btn');
        if (anlassHinzuBtn) anlassHinzuBtn.addEventListener('click', anlassHinzuOeffnen);
        const anlassDatumBtn = el('erzaehl-anlass-datum-btn');
        const anlassDatumEditor = el('erzaehl-anlass-datum-editor');
        const anlassDatumModus = el('erzaehl-anlass-datum-modus');
        const anlassDatumEingabe = el('erzaehl-anlass-datum-eingabe');
        const anlassDatumSpeichern = el('erzaehl-anlass-datum-speichern');
        const anlassDatumAbbrechen = el('erzaehl-anlass-datum-abbrechen');
        const anlassDatumHinweis = el('erzaehl-anlass-datum-hinweis');
        // Füllt das Auswahlfeld mit den vorhandenen Aufnahmedaten des Anlasses
        // (bewusst <select> statt datalist — am Handy unzuverlässig).
        function anlassDatumListeFuellen() {
            const wahl = el('erzaehl-anlass-datum-wahl');
            if (!wahl) return;
            const modus = (anlassDatumModus && anlassDatumModus.value === 'jahr') ? 'jahr' : 'basis';
            const kandidaten = erzaehlDatumKandidaten(zustand.bilderInfo && zustand.bilderInfo.bilder, modus);
            wahl.textContent = '';
            const platzhalter = document.createElement('option');
            platzhalter.value = '';
            platzhalter.textContent = kandidaten.length ? 'Aus vorhandenen Daten wählen …' : 'Keine vorhandenen Daten …';
            wahl.appendChild(platzhalter);
            for (const wert of kandidaten.slice(0, 50)) {
                const opt = document.createElement('option');
                opt.value = wert;
                opt.textContent = wert;
                wahl.appendChild(opt);
            }
        }
        if (anlassDatumModus) anlassDatumModus.addEventListener('change', anlassDatumListeFuellen);
        const anlassDatumWahl = el('erzaehl-anlass-datum-wahl');
        if (anlassDatumWahl && anlassDatumEingabe) {
            anlassDatumWahl.addEventListener('change', () => {
                if (anlassDatumWahl.value) {
                    anlassDatumEingabe.value = anlassDatumWahl.value;   // Vorschlag übernimmt — Feld bleibt frei änderbar
                    anlassDatumWahl.value = '';
                }
            });
        }
        if (anlassDatumBtn && anlassDatumEditor) {
            anlassDatumBtn.addEventListener('click', () => {
                const auf = !anlassDatumEditor.hidden;
                anlassDatumEditor.hidden = auf;
                if (!auf && anlassDatumEingabe) {
                    anlassDatumEingabe.value = '';
                    anlassDatumEingabe.focus();
                }
                if (!auf) anlassDatumListeFuellen();
                if (anlassDatumHinweis) anlassDatumHinweis.textContent = '';
            });
        }
        if (anlassDatumAbbrechen && anlassDatumEditor) {
            anlassDatumAbbrechen.addEventListener('click', () => { anlassDatumEditor.hidden = true; });
        }
        if (anlassDatumSpeichern) {
            anlassDatumSpeichern.addEventListener('click', async () => {
                if (!zustand.aktuellesEreignis) return;
                if (anlassDatumHinweis) anlassDatumHinweis.textContent = '';
                const modus = anlassDatumModus && anlassDatumModus.value === 'jahr' ? 'jahr' : 'basis';
                const anfrage = erzaehlStapelAnfrage(modus, anlassDatumEingabe ? anlassDatumEingabe.value : '');
                if (!anfrage.ok) {
                    if (anlassDatumHinweis) anlassDatumHinweis.textContent = anfrage.fehler;
                    return;
                }
                anlassDatumSpeichern.disabled = true;
                try {
                    const res = await jsonSenden(
                        `/api/erzaehlen/ereignisse/${encodeURIComponent(zustand.aktuellesEreignis)}/datum-uebertragen`,
                        anfrage.koerper);
                    if (res && res.ok) {
                        if (anlassDatumHinweis) anlassDatumHinweis.textContent = erzaehlStapelErgebnisText(res);
                        if (anlassDatumEingabe) anlassDatumEingabe.value = '';
                        await bilderInfoLaden(zustand.aktuellesEreignis);
                    } else if (anlassDatumHinweis) {
                        anlassDatumHinweis.textContent = (res && (res.detail || res.error)) || 'Übertrag fehlgeschlagen.';
                    }
                } catch (e) {
                    console.error('Fehler beim Stapel-Übertrag des Aufnahmedatums:', e);
                    if (anlassDatumHinweis) anlassDatumHinweis.textContent = 'Netzwerkfehler beim Übertrag.';
                } finally {
                    anlassDatumSpeichern.disabled = false;
                }
            });
        }
        const vorlesenGeschichtenBild = el('erzaehl-geschichten-vorlesen');
        if (vorlesenGeschichtenBild) {
            vorlesenGeschichtenBild.addEventListener('click', () => vorlesen('erzaehl-geschichten', vorlesenGeschichtenBild));
        }
        const vorlesenBeschreibung = el('erzaehl-bild-beschreibung-vorlesen');
        if (vorlesenBeschreibung) {
            vorlesenBeschreibung.addEventListener('click', () => {
                if (aktiverVorleseKnopf === vorlesenBeschreibung) { vorlesenStoppen(); return; }
                const bEl = el('erzaehl-bild-beschreibung');
                const t = bEl ? bEl.textContent.trim() : '';
                if (t && t !== 'Keine Bildbeschreibung hinterlegt.') {
                    audioVorabFreischalten();
                    vorlesenText(t, vorlesenBeschreibung);
                }
            });
        }
        const vorlesenAlles = el('erzaehl-alles-vorlesen');
        if (vorlesenAlles) vorlesenAlles.addEventListener('click', () => allesVorlesen(vorlesenAlles));
        const musikAktualisieren = el('erzaehl-musik-aktualisieren');
        if (musikAktualisieren) {
            musikAktualisieren.addEventListener('click', () => musikAktuellLaden(true));
        }

        const gesichtOk = el('erzaehl-gesicht-speichern');
        if (gesichtOk) gesichtOk.addEventListener('click', () => gesichtSpeichern('name'));
        const gesichtFeld = el('erzaehl-gesicht-name');
        let gesichtSuchUhr = null;
        if (gesichtFeld) gesichtFeld.addEventListener('input', () => {
            clearTimeout(gesichtSuchUhr);
            gesichtSuchUhr = setTimeout(gesichtSuche, 180);
        });
        if (gesichtFeld) gesichtFeld.addEventListener('keydown', (ev) => {
            if (ev.key === 'Enter') { ev.preventDefault(); gesichtSpeichern('name'); }
            if (ev.key === 'Escape') { ev.stopPropagation(); gesichtBearbeitenSchliessen(); gesichterAnzeigen(); }
        });
        const gesichtFremd = el('erzaehl-gesicht-fremd');
        if (gesichtFremd) gesichtFremd.addEventListener('click', () => gesichtSpeichern('unbekannt'));
        const gesichtNicht = el('erzaehl-gesicht-nicht');
        if (gesichtNicht) gesichtNicht.addEventListener('click', () => gesichtSpeichern('nicht'));
        const gesichtAbbrechen = el('erzaehl-gesicht-abbrechen');
        if (gesichtAbbrechen) gesichtAbbrechen.addEventListener('click', () => { gesichtBearbeitenSchliessen(); gesichterAnzeigen(); });
        const gesichtZurueck = el('erzaehl-gesicht-rueckgaengig');
        if (gesichtZurueck) gesichtZurueck.addEventListener('click', gesichtRueckgaengig);

        const vorBtn = el('erzaehl-vor');
        if (vorBtn) vorBtn.addEventListener('click', () => diashowSchritt(-1));
        const weiterBtn = el('erzaehl-weiter');
        if (typeof window !== 'undefined' && typeof window.addEventListener === 'function') {
            window.addEventListener('bild-rahmen-gespeichert', () => {
                nachGesichtAenderung();
            });
        }

        if (weiterBtn) weiterBtn.addEventListener('click', () => diashowSchritt(1));

        // F1 (03.11.2026): Das Event darf NICHT als `anhaengen` ankommen (sonst wurde
        // nie geleert, sondern ab Versatz 200 angehängt). Kurze Tipp-Pause bündelt Abrufe.
        let filterUhr = null;
        const filterNeu = () => {
            clearTimeout(filterUhr);
            filterUhr = setTimeout(() => ereignislisteLaden(false), 300);
        };
        const sucheFeld = el('erzaehl-suche');
        if (sucheFeld) sucheFeld.addEventListener('input', filterNeu);
        const jahrFeld = el('erzaehl-jahr');
        if (jahrFeld) jahrFeld.addEventListener('input', filterNeu);
        const reihenfolge = el('erzaehl-reihenfolge');
        if (reihenfolge) {
            reihenfolgeKnopfZeigen();
            reihenfolge.addEventListener('click', () => {
                try { localStorage.setItem(REIHENFOLGE_SCHLUESSEL, neuesteZuerst() ? '0' : '1'); } catch (_e) { /* ohne Speicher */ }
                reihenfolgeKnopfZeigen();
                ereignislisteLaden(false);
            });
        }

        const speichernBtn = el('erzaehl-speichern-btn');
        // Als Funktion ohne Argumente aufrufen: der Click-Event darf nicht als ``ersetztId`` ankommen.
        if (speichernBtn) speichernBtn.addEventListener('click', () => geschichteSpeichern());
        const vorlesenBildgeschichte = el('erzaehl-bildgeschichte-vorlesen');
        if (vorlesenBildgeschichte) vorlesenBildgeschichte.addEventListener('click', () => vorlesen('erzaehl-bildgeschichte-text', vorlesenBildgeschichte));
        const vorlesenAnlassgeschichte = el('erzaehl-anlassgeschichte-vorlesen');
        if (vorlesenAnlassgeschichte) vorlesenAnlassgeschichte.addEventListener('click', () => vorlesen('erzaehl-anlassgeschichte-text', vorlesenAnlassgeschichte));

        const micBtn = el('erzaehl-mic-btn');
        if (micBtn) micBtn.addEventListener('click', aufnahmeStarten);

        document.addEventListener('keydown', tastaturBehandeln);

        const wischFlaeche = el('erzaehl-diashow-spalte');
        if (wischFlaeche) {
            wischFlaeche.addEventListener('touchstart', wischStart, { passive: true });
            wischFlaeche.addEventListener('touchend', wischEnde, { passive: true });
            wischFlaeche.addEventListener('touchcancel', wischAbbruch, { passive: true });
        }
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
