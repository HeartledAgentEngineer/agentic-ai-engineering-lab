// test_wischen.js — Wischen im Foto-Vollbild (Wunsch Sebastian 12.11.2026, Abend):
// durch die Bilder des Anlasses (Erzählen) bzw. der Gruppe/Person (Katalog)
// blättern, am Ende wieder von vorn; beim Schließen springt die Ansicht ans
// zuletzt gesehene Bild.
// Aufruf (aus dem frontend-Ordner):  node tests/test_wischen.js app.js
const fs = require('fs');
const path = require('path');

const pfadJs = process.argv[2] || path.join(__dirname, '..', 'app.js');
const ordner = path.dirname(path.resolve(pfadJs));
const app = fs.readFileSync(pfadJs, 'utf8');
const ez = fs.readFileSync(path.join(ordner, 'erzaehlen.js'), 'utf8');
const gq = fs.readFileSync(path.join(ordner, 'gruppen_quiz.js'), 'utf8');

let fehler = 0;
function pruefe(name, bedingung, detail) {
    if (bedingung) console.log('  OK   ' + name);
    else { fehler++; console.log('  FEHL ' + name + (detail ? '  -> ' + detail : '')); }
}
function extractFn(quelle, name) {
    const i = quelle.indexOf('function ' + name + '(');
    if (i === -1) throw new Error('nicht gefunden: ' + name);
    let tiefe = 0, k = quelle.indexOf('{', i);
    for (; k < quelle.length; k++) {
        if (quelle[k] === '{') tiefe++;
        else if (quelle[k] === '}') { tiefe--; if (tiefe === 0) { k++; break; } }
    }
    return quelle.slice(i, k);
}

console.log('\n1) app.js — Wisch-Mechanik');
{
    const body = extractFn(app, 'zeigeBildVollbild');
    pruefe('nimmt die Reihe aus den Optionen', body.includes('optionen.reihe') && body.includes('wischReihe'));
    pruefe('Schleife über die Liste (am Ende wieder von vorn)', body.includes('% wischReihe.length'));
    pruefe('Wisch-Geste auf dem Bild (schnell + deutlich horizontal)', body.includes('Math.abs(dx) < 70') && body.includes('<= 700'));
    pruefe('links wischen = vorwärts, rechts = zurück', body.includes('blaettern(dx < 0 ? 1 : -1)'));
    pruefe('lädt die Gesichter des Zielbilds leise nach', body.includes('/api/gruppen/bild-gesichter?fileid='));
    pruefe('reicht die Reihe an das nächste Bild weiter', body.includes('reihe: wischReihe, index: zielIndex'));
    const schl = extractFn(app, 'schliesseBildVollbild');
    pruefe('Schließen meldet das zuletzt gesehene Bild', schl.includes('_quizEditor.onClose(_quizVollbildBlattZiel)'));
}

console.log('\n2) erzaehlen.js — Anlass-Reihe + Sprung zur Ansicht');
{
    pruefe('Reihe aus den Datei-Kennungen des Anlasses', ez.includes('function erzaehlVollbildReihe(dateiKennung)') && ez.includes('zustand.detail.datei_kennungen'));
    const uebergaben = (ez.match(/erzaehlVollbildReihe\(dateiKennung\)/g) || []).length;
    pruefe('beide Vollbild-Wege übergeben die Reihe', uebergaben >= 2, 'Übergaben: ' + uebergaben);
    pruefe('beim Schließen springt die Ansicht ans Ziel (bildOeffnen)', /blattZiel[\s\S]{0,400}bildOeffnen\(i\)/.test(ez));
    pruefe('ohne Anlass kein Wischen (Schutz)', ez.includes('if (dateien.length < 2 || index < 0) return {};'));
}

console.log('\n3) gruppen_quiz.js — Katalog-Reihe (Gruppe/Person)');
{
    pruefe('Reihe aus der Beispiel-Liste', gq.includes('function katalogReiheOptionen(reihe, aktuelleKennung)'));
    pruefe('Liste wird durchgereicht', gq.includes('reihe: ph.beispiele') && gq.includes('reihe: v.beispiele') && gq.includes('reihe: g.beispiele'));
    pruefe('Kachel reicht die Reihe weiter', gq.includes('vollbildOeffnen(kennung, rahmen, beispiel, (opt && opt.reihe) || null)'));
    pruefe('Vollbild bekommt die Reihe', gq.includes('katalogReiheOptionen(reihe, String(fileid))'));
    pruefe('ohne Liste kein Wischen', gq.includes('if (!Array.isArray(reihe) || reihe.length < 2) return {};'));
}

console.log(fehler ? `\n${fehler} FEHLER` : '\nAlle Prüfungen bestanden.');
process.exit(fehler ? 1 : 0);
