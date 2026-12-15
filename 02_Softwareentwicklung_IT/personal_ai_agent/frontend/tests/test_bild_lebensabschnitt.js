// test_bild_lebensabschnitt.js — Lebensabschnitt-Sprung im Bild-Editor
// (15.11.2026, Sebastians Wunsch A2): markierter benannter Rahmen -> Person mit
// ihren zeitlichen Abschnitten (Ansicht „Bekannte").
// Aufruf (aus dem frontend-Ordner):  node tests/test_bild_lebensabschnitt.js app.js
const fs = require('fs');
const path = require('path');
const ordner = path.dirname(path.resolve(process.argv[2] || path.join(__dirname, '..', 'app.js')));
const quelle = fs.readFileSync(process.argv[2] || path.join(ordner, 'app.js'), 'utf8');

let fehler = 0;
function pruefe(name, bedingung) {
    if (bedingung) console.log('  OK   ' + name);
    else { fehler++; console.log('  FEHL ' + name); }
}

console.log('\n1) Knopf im Bild-Editor');
{
    pruefe('Knopf wird gebaut', quelle.includes("lebensBtn.id = 'vollbild-lebensabschnitt'"));
    pruefe('in die Leiste gehaengt', quelle.includes('leiste.appendChild(lebensBtn)'));
    pruefe('null-sicher ueber dataset', quelle.includes('ev.currentTarget.dataset.person'));
}

console.log('\n2) Pflege ueber den markierten Rahmen');
{
    pruefe('Name aus der Personenwahl', quelle.includes("lb.dataset.person = wahl || ''"));
    pruefe('gedimmt ohne benannten Rahmen', quelle.includes("'1' : '0.5'"));
    pruefe('Text nennt die Person', quelle.includes("'🕰 Lebensabschnitt von ' + wahl"));
}

console.log('\n3) Der Sprung');
{
    pruefe('Tab Bekannte aktivieren', quelle.includes("window.appAktiviereTab('gruppen')"));
    pruefe('Gruppen-Modul oeffnen', quelle.includes('window.gruppenOeffnen'));
    pruefe('Person oeffnen', quelle.includes('window.gruppenPersonOeffnen(name)'));
    pruefe('Vollbild schliesst vor dem Sprung', /ov\.remove\(\);[\s\S]{0,260}appAktiviereTab/.test(quelle));
    pruefe('ohne Namen ehrliche Meldung', quelle.includes('Zuerst einen benannten Rahmen antippen.'));
}

console.log(fehler ? `\n${fehler} FEHLER` : '\nAlle Prüfungen bestanden.');
process.exit(fehler ? 1 : 0);
