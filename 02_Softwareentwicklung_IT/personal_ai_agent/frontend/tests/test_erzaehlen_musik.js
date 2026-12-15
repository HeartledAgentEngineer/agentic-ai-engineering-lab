// test_erzaehlen_musik.js — Musik-Box & Live-Status im Erzähl-Bereich (21.11.2026).
// Prüft die reinen Musik-Funktionen aus erzaehlen.js sowie die DOM-Bausteine,
// Cache-Busting und die Wächter-Regeln (kein innerHTML, keine fremden http(s)-URLs).
// Aufruf (aus dem frontend-Ordner): node tests/test_erzaehlen_musik.js erzaehlen.js
const fs = require('fs');
const path = require('path');

const pfadJs = process.argv[2] || path.join(__dirname, '..', 'erzaehlen.js');
const verzeichnis = path.dirname(path.resolve(pfadJs));
const src = fs.readFileSync(pfadJs, 'utf8');
const html = fs.readFileSync(path.join(verzeichnis, 'index.html'), 'utf8');
const css = fs.readFileSync(path.join(verzeichnis, 'style.css'), 'utf8');

let fehler = 0;
function pruefe(name, bedingung, detail) {
    if (bedingung) console.log('  OK   ' + name);
    else { fehler++; console.log('  FEHL ' + name + (detail ? ' -> ' + detail : '')); }
}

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

eval(extractFn('erzaehlSpotifyUriSicher'));
eval(extractFn('erzaehlMusikAktuellText'));
eval(extractFn('erzaehlMusikAnlassText'));

console.log('\n1) erzaehlSpotifyUriSicher — nur gültige spotify:track:-URIs');
pruefe('gültige Track-URI geht durch', erzaehlSpotifyUriSicher('spotify:track:5pKCDm2fw4k6D6C5Rk646C') === 'spotify:track:5pKCDm2fw4k6D6C5Rk646C');
pruefe('javascript:-URI blockiert', erzaehlSpotifyUriSicher('javascript:alert(1)') === '');
pruefe('https-URL blockiert', erzaehlSpotifyUriSicher('https://example.org') === '');
pruefe('leer/null -> ""', erzaehlSpotifyUriSicher(null) === '' && erzaehlSpotifyUriSicher('') === '');

console.log('\n2) erzaehlMusikAktuellText — Klartext für Live- und Verlaufsstatus');
pruefe('nicht eingerichtet -> ""', erzaehlMusikAktuellText({ ok: true, eingerichtet: false }) === '');
pruefe('aktiv spielend', erzaehlMusikAktuellText({
    ok: true, eingerichtet: true, laeuft: true,
    aktuell: { titel: 'Numb', kuenstler: 'Band', ist_pausiert: false },
}) === '▶ Läuft gerade: Band – Numb');
pruefe('pausiert', erzaehlMusikAktuellText({
    ok: true, eingerichtet: true, laeuft: true,
    aktuell: { titel: 'Numb', kuenstler: 'Band', ist_pausiert: true },
}) === '⏸ Pausiert: Band – Numb');
pruefe('zuletzt gehört', erzaehlMusikAktuellText({
    ok: true, eingerichtet: true, laeuft: false,
    zuletzt: [{ titel: 'Alt', kuenstler: 'Kapelle' }],
}) === '🕒 Zuletzt gehört: Kapelle – Alt');

console.log('\n3) erzaehlMusikAnlassText — Soundtrack zum Anlass');
pruefe('verfügbar mit Top-Künstlern', erzaehlMusikAnlassText({
    ok: true, eingerichtet: true, verfuegbar: true, zeitraum_text: '07/2025',
    streams: 42, minuten: 130, kuenstler: [{ name: 'A' }, { name: 'B' }],
}) === 'Soundtrack (07/2025): 42 Streams · 130 Min. · Top: A, B');
pruefe('nicht verfügbar gibt Hinweis zurück', erzaehlMusikAnlassText({
    ok: true, eingerichtet: true, verfuegbar: false, hinweis: 'Für Jahre vor 2013 liegen keine Daten vor.',
}) === 'Für Jahre vor 2013 liegen keine Daten vor.');

console.log('\n4) DOM, CSS, Cache-Busting und Wächter-Regeln');
pruefe('#erzaehl-musik in index.html', html.includes('id="erzaehl-musik"'));
pruefe('#erzaehl-musik-aktualisieren in index.html', html.includes('id="erzaehl-musik-aktualisieren"'));
pruefe('#erzaehl-musik-aktuell und #erzaehl-musik-anlass in index.html', html.includes('id="erzaehl-musik-aktuell"') && html.includes('id="erzaehl-musik-anlass"'));
pruefe('CSS-Klassen in style.css', /\.erzaehl-musik-kopf/.test(css) && /\.erzaehl-musik-link/.test(css));

const mCss = /style\.css\?v=(\d{8}[A-Z])/.exec(html);
const mJs = /erzaehlen\.js\?v=(\d{8}[A-Z])/.exec(html);
pruefe('Cache-Bust style.css >= 20261121A', Boolean(mCss && mCss[1] >= '20261121A'), mCss && mCss[1]);
pruefe('Cache-Bust erzaehlen.js >= 20261121A', Boolean(mJs && mJs[1] >= '20261121A'), mJs && mJs[1]);
pruefe('kein innerHTML in erzaehlen.js', !/innerHTML/.test(src));
pruefe('keine fremden http(s)-Literale in erzaehlen.js', !/https?:\/\/(?!localhost|127\.0\.0\.1)/i.test(src));
pruefe('ereignisOeffnen ruft musikFuerAnlassLaden', /function ereignisOeffnen[\s\S]{0,3000}musikFuerAnlassLaden\(kennung\)/.test(src));

console.log(fehler ? `\n${fehler} FEHLER` : '\nAlle Prüfungen bestanden.');
process.exit(fehler ? 1 : 0);
