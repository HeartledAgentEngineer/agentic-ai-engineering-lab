// test_bild_vollbild_datum.js — Aufnahmedatum im Foto-Vollbild (Wunsch 12.11.2026).
// Prüft: app.js zeigt opts.datum oben links, erzaehlen.js übergibt das Datum
// des Bildes aus den geladenen Bild-Infos.
// Aufruf (aus dem frontend-Ordner):  node tests/test_bild_vollbild_datum.js app.js
const fs = require('fs');
const path = require('path');

const pfadJs = process.argv[2] || path.join(__dirname, '..', 'app.js');
const ordner = path.dirname(path.resolve(pfadJs));
const app = fs.readFileSync(pfadJs, 'utf8');
const ez = fs.readFileSync(path.join(ordner, 'erzaehlen.js'), 'utf8');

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

console.log('\n1) app.js — Datums-Anzeige im Vollbild');
{
    const body = extractFn(app, 'zeigeBildVollbild');
    pruefe('zeigt optionen.datum', body.includes('optionen.datum') && body.includes('datumBadge'));
    // 12.11.2026: von oben links nach oben rechts (links vom ✕) verschoben —
    // dort sitzt die Gesichts-Vergrößerung.
    pruefe('oben rechts, links vom ✕ (Vergrößerung bleibt links)', body.includes('top:12px;right:60px'));
    pruefe('überdeckt nichts (pointer-events none)', body.includes('pointer-events:none'));
    pruefe('wird mit dem Overlay entfernt', body.includes('ov.appendChild(datumBadge)'));
    pruefe('ohne datum unverändert (Guarded)', /if \(optionen\.datum\) \{/.test(body));
}

console.log('\n2) erzaehlen.js — Datum des Bildes übergeben');
{
    pruefe('Helper erzaehlDatumFuer vorhanden', ez.includes('function erzaehlDatumFuer(dateiKennung)'));
    pruefe('nimmt die geladenen Bild-Infos', /zustand\.bilderInfo\.bilder/.test(ez));
    pruefe('nutzt die vorhandene Anzeige-Formatierung', ez.includes('erzaehlDatumAnzeigeText(eintrag ? eintrag.datum : null)'));
    const uebergaben = (ez.match(/datum: erzaehlDatumFuer\(dateiKennung\)/g) || []).length;
    pruefe('beide Vollbild-Wege übergeben das Datum', uebergaben === 2, 'Übergaben: ' + uebergaben);
}

console.log(fehler ? `\n${fehler} FEHLER` : '\nAlle Prüfungen bestanden.');
process.exit(fehler ? 1 : 0);
