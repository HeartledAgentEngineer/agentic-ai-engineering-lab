// test_erzaehlen_datum_liste.js — Datum-übertragen: Vorschläge aus vorhandenen
// Aufnahmedaten + freie Eingabe (Wunsch Sebastian 12.11.2026).
// Aufruf (aus dem frontend-Ordner):  node tests/test_erzaehlen_datum_liste.js erzaehlen.js
const fs = require('fs');
const path = require('path');

const pfadJs = process.argv[2] || path.join(__dirname, '..', 'erzaehlen.js');
const ordner = path.dirname(path.resolve(pfadJs));
const src = fs.readFileSync(pfadJs, 'utf8');
const html = fs.readFileSync(path.join(ordner, 'index.html'), 'utf8');

let fehler = 0;
function pruefe(name, bedingung, detail) {
    if (bedingung) console.log('  OK   ' + name);
    else { fehler++; console.log('  FEHL ' + name + (detail ? '  -> ' + detail : '')); }
}
function extractFn(name) {
    const i = src.indexOf('function ' + name + '(');
    if (i === -1) throw new Error('nicht gefunden: ' + name);
    let tiefe = 0, k = src.indexOf('{', i);
    for (; k < src.length; k++) {
        if (src[k] === '{') tiefe++;
        else if (src[k] === '}') { tiefe--; if (tiefe === 0) { k++; break; } }
    }
    return src.slice(i, k);
}
const fn = (name) => new Function(extractFn(name) + '; return ' + name + ';')();

console.log('\n1) erzaehlDatumKandidaten — basis');
{
    const f = fn('erzaehlDatumKandidaten');
    const bilder = {
        a: { datum: '2012-07-15T10:00:00' },
        b: { datum: '2012-07-15T18:30:00' },
        c: { datum: '2011-04-03T09:00:00' },
        d: { datum: '2012-07-16T00:10:00' },
    };
    pruefe('volle Daten, Duplikate weg, jüngste zuerst',
        JSON.stringify(f(bilder, 'basis')) === JSON.stringify(['2012-07-16', '2012-07-15', '2011-04-03']));
    pruefe('kaputte Werte fallen raus',
        JSON.stringify(f({ x: { datum: 'irgendwann' }, y: {}, z: { datum: '2012-07' } }, 'basis')) === JSON.stringify(['2012-07']));
    pruefe('leer/null ergibt []', f(null, 'basis').length === 0 && f({}, 'basis').length === 0);
}

console.log('\n2) erzaehlDatumKandidaten — jahr');
{
    const f = fn('erzaehlDatumKandidaten');
    pruefe('nur Jahre, absteigend',
        JSON.stringify(f({ a: { datum: '2012-07-15T10:00:00' }, b: { datum: '1999-01-01T00:00:00' } }, 'jahr')) === JSON.stringify(['2012', '1999']));
    pruefe('gleiche Jahre werden eins',
        JSON.stringify(f({ a: { datum: '2012-01-01' }, b: { datum: '2012-12-31' } }, 'jahr')) === JSON.stringify(['2012']));
}

console.log('\n3) Struktur (index.html + erzaehlen.js)');
{
    pruefe('Auswahlfeld vorhanden (statt datalist)', html.includes('id="erzaehl-anlass-datum-wahl"'));
    pruefe('kein datalist im Blatt (Handy-Konvention)', !/<datalist/.test(html));
    pruefe('Übernahme ins freie Feld', /anlassDatumEingabe\.value = anlassDatumWahl\.value/.test(src));
    pruefe('Füllfunktion existiert', src.includes('function anlassDatumListeFuellen()'));
    pruefe('wird beim Öffnen und beim Modus-Wechsel gerufen',
        src.includes('if (!auf) anlassDatumListeFuellen();')
        && src.includes("addEventListener('change', anlassDatumListeFuellen)"));
    pruefe('nimmt die vorhandenen Aufnahmedaten des Anlasses', src.includes('zustand.bilderInfo && zustand.bilderInfo.bilder'));
    pruefe('freie Eingabe bleibt möglich (kein readonly)', !/id="erzaehl-anlass-datum-eingabe"[^>]*readonly/.test(html));
}

console.log(fehler ? `\n${fehler} FEHLER` : '\nAlle Prüfungen bestanden.');
process.exit(fehler ? 1 : 0);
