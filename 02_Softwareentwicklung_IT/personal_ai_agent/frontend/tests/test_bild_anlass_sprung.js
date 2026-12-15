// test_bild_anlass_sprung.js — Von einem Bild zum Anlass springen (12.11.2026)
const assert = require('assert');
const fs = require('fs');
const path = require('path');

const appSrc = fs.readFileSync(path.resolve(__dirname, '../app.js'), 'utf8');
const erzSrc = fs.readFileSync(path.resolve(__dirname, '../erzaehlen.js'), 'utf8');
const gjSrc = fs.readFileSync(path.resolve(__dirname, '../gruppen_quiz.js'), 'utf8');

let fehler = 0;
function pruefe(bed, msg) {
    if (bed) console.log('  OK   ' + msg);
    else { console.log('  FEHL ' + msg); fehler++; }
}

console.log('\n1) Vollbild: Knopf "Zum Anlass"');
pruefe(appSrc.includes("id = 'vollbild-zum-anlass'"), 'Knopf vollbild-zum-anlass existiert');
pruefe(appSrc.includes("'/api/erzaehlen/bilder/' + encodeURIComponent(fid) + '/anlaesse'"),
    'Knopf fragt die Bild->Anlass-Rueckwaertsroute ab');
pruefe(appSrc.includes('window.erzaehlAnlassOeffnen(ziel.kennung)'),
    'Knopf ruft den Anlass-Öffner mit der Kennung');
pruefe(appSrc.includes("meldeEditor('Kein Anlass zu diesem Bild gefunden.')"),
    'ehrliche Meldung, wenn kein Anlass gefunden wird');

console.log('\n1b) Bild-Editor: Knopf "Lebensabschnitt"');
pruefe(appSrc.includes("id = 'vollbild-lebensabschnitt-btn'"), 'Knopf vollbild-lebensabschnitt-btn existiert');
pruefe(appSrc.includes('window.gruppenPersonOeffnen(treffer.person)'),
    'Knopf ruft den Personen-Öffner mit dem Namen des markierten Rahmens');
pruefe(appSrc.includes("meldeEditor('Kein Name im Bild"), 'ehrliche Meldung ohne Namen');

console.log('\n2) erzaehlen.js exportiert den Anlass-Öffner');
pruefe(gjSrc.includes('window.gruppenPersonOeffnen = personOeffnen'),
    'gruppen_quiz.js exportiert window.gruppenPersonOeffnen');
pruefe(erzSrc.includes('window.erzaehlAnlassOeffnen = oeffneAnlass'),
    'window.erzaehlAnlassOeffnen ist verdrahtet');
pruefe(erzSrc.includes('await ereignisOeffnen(kennung, ') || erzSrc.includes('await ereignisOeffnen(kennung,'),
    'oeffneAnlass nutzt den bestehenden Detail-Weg (ereignisOeffnen)');

if (fehler > 0) process.exit(1);
console.log('\nAlle Prüfungen für den Anlass-Sprung bestanden.');
