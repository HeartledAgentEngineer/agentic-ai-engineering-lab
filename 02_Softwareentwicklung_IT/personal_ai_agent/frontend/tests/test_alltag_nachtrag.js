// test_alltag_nachtrag.js — Tage nachtragen (15.11.2026, Sebastians Wunsch;
// vereinfacht nach seinem Befund am Abend: keine Zeile, keine Uhrzeit-Auswahl —
// nur das Datum geht mit, die Zeitspanne bestimmt der Server: Anschluss ans
// Aufwachen bzw. den letzten Eintrag und Ende am Einschlafen des Tages).
// Aufruf (aus dem frontend-Ordner):  node tests/test_alltag_nachtrag.js alltag.js
const fs = require('fs');
const path = require('path');
const ordner = path.dirname(path.resolve(process.argv[2] || path.join(__dirname, '..', 'alltag.js')));
const quelle = fs.readFileSync(process.argv[2] || path.join(ordner, 'alltag.js'), 'utf8');
const seite = fs.readFileSync(path.join(ordner, 'index.html'), 'utf8');

let fehler = 0;
function pruefe(name, bedingung) {
    if (bedingung) console.log('  OK   ' + name);
    else { fehler++; console.log('  FEHL ' + name); }
}

console.log('\n1) Seite: keine Nachtrag-Zeile, kein Zeitfeld mehr');
{
    pruefe('Hinweis-Zeile entfernt', !seite.includes('id="alltag-nachtrag"'));
    pruefe('Uhrzeit-Feld entfernt', !seite.includes('alltag-nachtrag-zeit'));
}

console.log('\n2) Logik: nur das Datum geht mit (die Zeit macht der Server)');
{
    pruefe('datum geht mit', /body\.datum = nachtrag\.datum/.test(quelle));
    pruefe('kein Uhrzeit-Feld im Sende-Weg', !quelle.includes('body.zeit'));
    pruefe('_nachtragFuer nur ausserhalb von Heute', /function _nachtragFuer\(\)[\s\S]{0,320}zustand\.datum === _heute\(\)\) return null/.test(quelle));
    pruefe('Aufrufer reicht den Nachtrag durch', /alltagSenden\(text\.trim\(\), quelle, zf && zf\.von, zf && zf\.bis, _nachtragFuer\(\)\)/.test(quelle));
    pruefe('Sende-Weg liegt ausserhalb der IIFE und fasst zustand nicht an', !/async function alltagSenden[\s\S]{0,600}zustand\./.test(quelle));
}

console.log(fehler ? `\n${fehler} FEHLER` : '\nAlle Prüfungen bestanden.');
process.exit(fehler ? 1 : 0);
