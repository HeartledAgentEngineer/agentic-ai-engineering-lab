// test_alltag_bericht_druck.js — Bericht: Vorschau in der App + PDF-Export (12.11.2026):
// Der Bericht erscheint IM App-Fenster (iframe-Vorschau); „Als PDF speichern"
// nutzt auf dem Handy die App-Bruecke (Android-Druck, „In Dateien speichern"),
// im Browser ein Fenster bzw. den Download.
// Aufruf (aus dem frontend-Ordner):  node tests/test_alltag_bericht_druck.js alltag.js
const fs = require('fs');
const path = require('path');
const quelle = fs.readFileSync(process.argv[2] || path.join(__dirname, '..', 'alltag.js'), 'utf8');

let fehler = 0;
function pruefe(name, bedingung) {
    if (bedingung) console.log('  OK   ' + name);
    else { fehler++; console.log('  FEHL ' + name); }
}
function block(von, bis) {
    const i = quelle.indexOf(von);
    if (i === -1) return '';
    const j = bis ? quelle.indexOf(bis, i) : i + 2000;
    return quelle.slice(i, j === -1 ? i + 2000 : j);
}

console.log('\n1) Vorschau: Der Bericht erscheint im App-Fenster');
{
    const zeige = block('function berichtVorschauZeigen', 'function berichtVorschauSchliessen');
    pruefe('Vorschau-Funktion vorhanden', zeige.length > 0);
    pruefe('lädt das HTML in den Rahmen (srcdoc)', zeige.includes('srcdoc = html'));
    pruefe('zeigt das Vorschau-Fenster', zeige.includes("el('bericht-vorschau').hidden = false"));
    const oeffnen = block('async function berichtOeffnen', 'function berichtVorschauZeigen');
    pruefe('berichtOeffnen öffnet die Vorschau', oeffnen.includes('berichtVorschauZeigen(await res.text())'));
    pruefe('merkt sich die Tage', oeffnen.includes('zustand.berichtTage = tage'));
}

console.log('\n2) Als PDF: App-Brücke zuerst, Browser als Rückfall');
{
    const alsPdf = block('function berichtAlsPdf', 'async function berichtOeffnen');
    pruefe('Bruecke wird gesucht (HeyAgentAlltag)', alsPdf.includes('window.HeyAgentAlltag'));
    pruefe('berichtDrucken wird gerufen', alsPdf.includes('bruecke.berichtDrucken(berichtHtml, name)'));
    pruefe('ohne .html-Endung (Android hängt .pdf an)', alsPdf.includes("replace(/\\.html$/i, '')"));
    pruefe('klare Meldung mit „In Dateien speichern"', alsPdf.includes('In Dateien speichern'));
    pruefe('Fenster-Weg vorhanden', alsPdf.includes("window.open(adresse, '_blank')"));
    pruefe('Download-Rueckfall vorhanden', alsPdf.includes("a.download = name + '.html'"));
    pruefe('HTML wird als Blob gebaut', alsPdf.includes("new Blob([berichtHtml], { type: 'text/html' })"));
}

console.log('\n3) Seite: Vorschau-Elemente');
{
    const ordner = path.dirname(path.resolve(process.argv[2] || path.join(__dirname, '..', 'alltag.js')));
    const seite = fs.readFileSync(path.join(ordner, 'index.html'), 'utf8');
    pruefe('Vorschau-Overlay', seite.includes('id="bericht-vorschau"'));
    pruefe('iframe-Rahmen', seite.includes('id="bericht-vorschau-rahmen"'));
    pruefe('PDF-Knopf', seite.includes('id="bericht-vorschau-pdf"'));
    pruefe('Schließen-Knöpfe', seite.includes('id="bericht-vorschau-zu"') && seite.includes('id="bericht-vorschau-schliessen"'));
}

console.log(fehler ? `\n${fehler} FEHLER` : '\nAlle Prüfungen bestanden.');
process.exit(fehler ? 1 : 0);
