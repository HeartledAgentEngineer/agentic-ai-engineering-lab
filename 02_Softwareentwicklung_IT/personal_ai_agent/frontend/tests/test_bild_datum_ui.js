// Aufnahmedatum-Anzeige & Stapel-Übertrag (Paket 5, 08.11.2026).
//
// Plan: .hermes/plans/2026-11-08_aufnahmedatum-und-datumskorrektur.md, Schritt S3.
// Die drei REINEN Funktionen werden wörtlich aus dem ECHTEN erzaehlen.js geschnitten
// und in Node ausgeführt — nichts wird nachgebaut. Geprüft:
//   * erzaehlDatumAnzeigeText: lesbare Zeile mit Herkunft (Original/korrigiert),
//     leere/kaputte Eingaben -> '' (kein Wurf),
//   * erzaehlStapelAnfrage: Eingaben für Modus basis/jahr, deutsche Fehlertexte,
//     keine stillen Übertragungen bei ungültiger Eingabe,
//   * erzaehlStapelErgebnisText: Klartext-Ergebnis (Jahresverschiebung mit Delta,
//     übersprungene Bilder ohne Datum),
//   * index.html enthält alle Elemente der Datum-Bedienung (Anzeige, Editor,
//     Anlass-Stapel) und lädt erzaehlen.js mit ?v=.
//
// Aufruf (aus dem Ordner frontend):
//   node tests/test_bild_datum_ui.js erzaehlen.js
const fs = require('fs');
const path = require('path');

const pfadJs = process.argv[2] || path.join(__dirname, '..', 'erzaehlen.js');
const src = fs.readFileSync(pfadJs, 'utf8');
const verzeichnis = path.dirname(path.resolve(pfadJs));
let html = '';
try { html = fs.readFileSync(path.join(verzeichnis, 'index.html'), 'utf8'); } catch (_) {}

let fehler = 0;
let zaehler = 0;
function pruefe(name, bedingung, detail) {
    zaehler++;
    if (bedingung) { console.log('  OK   ' + name); }
    else { fehler++; console.log('  FEHL ' + name + (detail !== undefined ? '  -> ' + detail : '')); }
}

/** Funktion exakt aus dem Quelltext schneiden (Klammern zählen). */
function extractFn(name) {
    const i = src.indexOf('function ' + name + '(');
    if (i === -1) throw new Error('nicht gefunden: ' + name);
    let depth = 0, k = src.indexOf('{', i);
    for (; k < src.length; k++) {
        if (src[k] === '{') depth++;
        else if (src[k] === '}') { depth--; if (depth === 0) { k++; break; } }
    }
    return src.slice(i, k);
}

eval(extractFn('erzaehlDatumAnzeigeText'));
eval(extractFn('erzaehlStapelAnfrage'));
eval(extractFn('erzaehlStapelErgebnisText'));

console.log('\n1) erzaehlDatumAnzeigeText — lesbare Zeile mit Herkunft');
pruefe('null -> leer (kein Wurf)', erzaehlDatumAnzeigeText(null) === '');
pruefe('undefined -> leer', erzaehlDatumAnzeigeText(undefined) === '');
pruefe('Zahl -> leer (kein Wurf)', erzaehlDatumAnzeigeText(42) === '');
pruefe('ohne lesbar -> leer', erzaehlDatumAnzeigeText({ quelle: 'bestand' }) === '');
pruefe('leeres lesbar -> leer', erzaehlDatumAnzeigeText({ lesbar: '   ' }) === '');
pruefe('Bestand: Original gekennzeichnet',
    erzaehlDatumAnzeigeText({ lesbar: '15. Juli 2011, 14:30 Uhr', quelle: 'bestand' }) === '📅 15. Juli 2011, 14:30 Uhr · Original');
pruefe('App-Korrektur: korrigiert gekennzeichnet',
    erzaehlDatumAnzeigeText({ lesbar: '15. Juli 2012, 14:30 Uhr', quelle: 'app' }) === '📅 15. Juli 2012, 14:30 Uhr · korrigiert');
pruefe('ohne Quelle -> Original (kein stiller Anspruch „korrigiert")',
    erzaehlDatumAnzeigeText({ lesbar: 'Juli 2012' }) === '📅 Juli 2012 · Original');

console.log('\n2) erzaehlStapelAnfrage — Modus basis (neues Datum für alle)');
let a = erzaehlStapelAnfrage('basis', '2012-07-15');
pruefe('volles Datum -> ok mit Körper', a.ok === true && a.koerper.modus === 'basis' && a.koerper.datum === '2012-07-15');
pruefe('JJJJ-MM -> ok', erzaehlStapelAnfrage('basis', '2012-07').ok === true);
pruefe('JJJJ -> ok', erzaehlStapelAnfrage('basis', '2012').ok === true);
pruefe('Leerzeichen werden geordnet', erzaehlStapelAnfrage('basis', '  2012-07-15 ').koerper.datum === '2012-07-15');
pruefe('leer -> Fehler mit Klartext', erzaehlStapelAnfrage('basis', '').ok === false
    && erzaehlStapelAnfrage('basis', '').fehler.includes('JJJJ'));
pruefe('Punkt-Datum -> Fehler (kein stiller Übertrag)', erzaehlStapelAnfrage('basis', '15.07.2012').ok === false);
pruefe('Text -> Fehler', erzaehlStapelAnfrage('basis', 'gestern').ok === false);
pruefe('Monat 13 -> Fehler', erzaehlStapelAnfrage('basis', '2012-13-01').ok === false);

console.log('\n3) erzaehlStapelAnfrage — Modus jahr (nur Jahreszahl)');
a = erzaehlStapelAnfrage('jahr', '2012');
pruefe('vier Ziffern -> ok', a.ok === true && a.koerper.modus === 'jahr' && a.koerper.zieljahr === 2012);
pruefe('zwei Ziffern -> Fehler', erzaehlStapelAnfrage('jahr', '12').ok === false);
pruefe('volles Datum -> Fehler (nur Jahr erlaubt)', erzaehlStapelAnfrage('jahr', '2012-07-15').ok === false);
pruefe('Text -> Fehler', erzaehlStapelAnfrage('jahr', 'nächstes Jahr').ok === false);
pruefe('unbekannter Modus fällt NICHT still auf jahr', erzaehlStapelAnfrage('quatsch', '2012').koerper.modus === 'basis');

console.log('\n4) erzaehlStapelErgebnisText — Klartext-Ergebnis');
pruefe('null -> leer', erzaehlStapelErgebnisText(null) === '');
pruefe('nicht ok -> leer', erzaehlStapelErgebnisText({ ok: false }) === '');
pruefe('basis: Bilder erhalten Datum',
    erzaehlStapelErgebnisText({ ok: true, modus: 'basis', geaendert: 3, ohne_datum: 0 })
    === '3 Bilder erhalten das Datum.');
pruefe('basis: Singular',
    erzaehlStapelErgebnisText({ ok: true, modus: 'basis', geaendert: 1, ohne_datum: 0 })
    === '1 Bild erhält das Datum.');
pruefe('basis: übersprungene Bilder ohne Datum genannt',
    erzaehlStapelErgebnisText({ ok: true, modus: 'basis', geaendert: 3, ohne_datum: 2 })
    === '3 Bilder erhalten das Datum · 2 ohne Datum übersprungen.');
pruefe('jahr: Delta und Referenzjahr sichtbar',
    erzaehlStapelErgebnisText({ ok: true, modus: 'jahr', geaendert: 3, ohne_datum: 0, referenzjahr: 2002, delta: 10 })
    === 'Jahr verschoben: 2002 → 2012 (+10) — 3 Bilder aktualisiert.');
pruefe('jahr: Rückwärts-Verschiebung mit Vorzeichen',
    erzaehlStapelErgebnisText({ ok: true, modus: 'jahr', geaendert: 2, ohne_datum: 1, referenzjahr: 2012, delta: -10 })
    === 'Jahr verschoben: 2012 → 2002 (-10) — 2 Bilder aktualisiert · 1 ohne Datum übersprungen.');

console.log('\n5) index.html — Bedienelemente der Datum-Funktion vorhanden');
for (const id of ['erzaehl-bild-datum', 'erzaehl-bild-datum-text', 'erzaehl-bild-datum-bearbeiten',
    'erzaehl-datum-editor', 'erzaehl-datum-eingabe', 'erzaehl-datum-speichern', 'erzaehl-datum-loeschen',
    'erzaehl-datum-abbrechen', 'erzaehl-datum-hinweis',
    'erzaehl-anlass-datum-btn', 'erzaehl-anlass-datum-editor', 'erzaehl-anlass-datum-modus',
    'erzaehl-anlass-datum-eingabe', 'erzaehl-anlass-datum-speichern', 'erzaehl-anlass-datum-abbrechen',
    'erzaehl-anlass-datum-hinweis']) {
    pruefe('#' + id + ' vorhanden', html.includes('id="' + id + '"'));
}
pruefe('erzaehlen.js mit ?v= geladen', /erzaehlen\.js\?v=/.test(html));
pruefe('Anlass-Modus bietet beide Wege (basis + jahr)', /value="basis"/.test(html) && /value="jahr"/.test(html));

console.log('\n6) erzaehlen.js — Aufrufe an die neuen Endpunkte');
pruefe('Einzelbild GET/POST /bilder/{fileid}/datum', src.includes('/api/erzaehlen/bilder/') && src.includes('/datum'));
pruefe('Stapel POST datum-uebertragen', src.includes('/datum-uebertragen'));
pruefe('Anzeige nutzt erzaehlDatumAnzeigeText', /bildInfoAnzeigen[\s\S]{0,2000}erzaehlDatumAnzeigeText\(/.test(src)
    || src.includes('const datumAnzeige = erzaehlDatumAnzeigeText('));
pruefe('Stapel nutzt erzaehlStapelAnfrage', src.includes('erzaehlStapelAnfrage(modus,'));
pruefe('Ergebnis nutzt erzaehlStapelErgebnisText', src.includes('erzaehlStapelErgebnisText(res)'));

console.log(`\n${zaehler} Prüfungen, ${fehler} Fehler`);
process.exit(fehler ? 1 : 0);
