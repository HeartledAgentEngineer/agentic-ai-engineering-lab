// Abgelaufener pCloud-Zugang als Hinweis (#287, 07.12.2026).
//
// Befund: Ein widerrufener pCloud-Schlüssel ließ alle Vorschaubilder leer,
// ohne jede Meldung. Jetzt prüft die App nach einem gescheiterten /api/-Bild
// höchstens alle 10 Minuten /api/cloud/status und zeigt eine Leiste, wenn das
// Backend den eindeutigen Code "pcloud_anmeldung_ungueltig" meldet.
// Backend-Tests: backend/tests/test_pcloud_service.py, test_pcloud_router.py.
//
// Aufruf (aus dem Ordner frontend):  node tests/test_pcloud_hinweis.js
const fs = require('fs');
const path = require('path');

const src = fs.readFileSync(path.join(__dirname, '..', 'pcloud_hinweis.js'), 'utf8');
const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
const css = fs.readFileSync(path.join(__dirname, '..', 'style.css'), 'utf8');

// Ohne document läuft nur der reine Teil (die Selbststart-Funktion kehrt sofort zurück).
const { sollPruefen, istAusloeser, hinweisAusAntwort, fetchHuelle, PRUEF_ABSTAND_MS, STANDARD_TEXT } =
    new Function(src + '\nreturn { sollPruefen, istAusloeser, hinweisAusAntwort, fetchHuelle, PRUEF_ABSTAND_MS, STANDARD_TEXT };')();

let fehler = 0;
let geprueft = 0;
function pruefe(name, bedingung) {
    geprueft++;
    if (!bedingung) { fehler++; console.log('  ✗ ' + name); } else { console.log('  ✓ ' + name); }
}

const T = 1_000_000_000;
console.log('istAusloeser (Vorschaubilder laden per fetch, nicht per img-src)');
pruefe('503 auf /api/cloud/thumb löst aus', istAusloeser('/api/cloud/thumb?fileid=1&groesse=120x120', 503) === true);
pruefe('502 mit voller Adresse löst aus', istAusloeser('https://handy:5000/api/gesichter/foto?id=3', 502, 'https://handy:5000') === true);
pruefe('Request-Objekt wird verstanden', istAusloeser({ url: '/api/cloud/thumb?fileid=1' }, 503) === true);
pruefe('404 löst nicht aus', istAusloeser('/api/cloud/thumb?fileid=1', 404) === false);
pruefe('401 (Schlüsselschutz) löst nicht aus', istAusloeser('/api/cloud/thumb?fileid=1', 401) === false);
pruefe('die Statusprüfung selbst löst nie aus', istAusloeser('/api/cloud/status', 503) === false);
pruefe('fremde Adressen lösen nicht aus', istAusloeser('https://example.org/api/x', 503, 'https://handy:5000') === false);

console.log('sollPruefen');
pruefe('Abstand ist 10 Minuten', PRUEF_ABSTAND_MS === 10 * 60 * 1000);
pruefe('erste Prüfung sofort', sollPruefen(T, null) === true);
pruefe('innerhalb von 10 Minuten keine zweite', sollPruefen(T + PRUEF_ABSTAND_MS - 1, T) === false);
pruefe('nach 10 Minuten wieder', sollPruefen(T + PRUEF_ABSTAND_MS, T) === true);

console.log('hinweisAusAntwort');
const text = 'pCloud-Zugang ist ungültig geworden (Fehler 2000).';
pruefe('passender Code ergibt den Text',
    hinweisAusAntwort({ detail: { code: 'pcloud_anmeldung_ungueltig', text } }) === text);
pruefe('Text-Detail (nicht eingerichtet) ergibt nichts',
    hinweisAusAntwort({ detail: 'pCloud ist nicht konfiguriert' }) === null);
pruefe('Schlüsselschutz-401 ergibt nichts', hinweisAusAntwort({ detail: 'Unauthorized' }) === null);
pruefe('anderer Code ergibt nichts',
    hinweisAusAntwort({ detail: { code: 'etwas_anderes', text } }) === null);
pruefe('kaputte Antworten ergeben nichts',
    hinweisAusAntwort(null) === null && hinweisAusAntwort('x') === null && hinweisAusAntwort({}) === null);
pruefe('passender Code ohne Text ergibt Standardsatz',
    hinweisAusAntwort({ detail: { code: 'pcloud_anmeldung_ungueltig' } }) === STANDARD_TEXT
    && /pcloud_token_erneuern\.py/.test(STANDARD_TEXT));
const lang = hinweisAusAntwort({ detail: { code: 'pcloud_anmeldung_ungueltig', text: 'x'.repeat(1000) } });
pruefe('Text höchstens 300 Zeichen', lang.length <= 300);

(async () => {
console.log('fetchHuelle (Attrappe)');
const aufrufe = [];
let jetzt = T;
const geprueft503 = [];
const antwort503 = { ok: false, status: 503 };
const basis = (url) => { aufrufe.push(String(url)); return Promise.resolve(url === '/x-ok' ? { ok: true, status: 200 } : antwort503); };
const gefetcht = fetchHuelle(basis, { uhr: () => jetzt, pruefen: () => geprueft503.push(jetzt) });
const r1 = await gefetcht('/api/cloud/thumb?fileid=1');
pruefe('Hülle gibt dieselbe Antwort zurück', r1 === antwort503);
await gefetcht('/api/cloud/thumb?fileid=2');
pruefe('zwei Fehlschläge kurz hintereinander: eine Prüfung', geprueft503.length === 1);
jetzt = T + PRUEF_ABSTAND_MS;
await gefetcht('/api/cloud/thumb?fileid=3');
pruefe('nach 10 Minuten zweite Prüfung', geprueft503.length === 2);
await gefetcht('/x-ok');
pruefe('erfolgreiche Antwort prüft nicht', geprueft503.length === 2);
let abgelehnt = false;
const kaputt = fetchHuelle(() => Promise.reject(new TypeError('offline')), { uhr: () => T, pruefen: () => geprueft503.push(-1) });
try { await kaputt('/api/cloud/thumb?fileid=1'); } catch (e) { abgelehnt = e instanceof TypeError; }
pruefe('Netzfehler wird unverändert weitergereicht, ohne Prüfung', abgelehnt && !geprueft503.includes(-1));

console.log('Verdrahtung');
const skript = html.match(/<script src="pcloud_hinweis\.js\?v=(\d{8}[A-Z])"><\/script>/);
pruefe('index.html lädt pcloud_hinweis.js mit ?v=', !!skript);
pruefe('pcloud_hinweis.js steht vor app.js',
    html.indexOf('pcloud_hinweis.js') > -1 && html.indexOf('pcloud_hinweis.js') < html.indexOf('src="app.js'));
pruefe('kein innerHTML im Modul', !/innerHTML/.test(src));
pruefe('Fehler-Listener in der Capture-Phase', /addEventListener\(\s*'error'[\s\S]{0,200}true\s*\)/.test(src));
pruefe('Leiste meldet sich als Warnung (role=alert)', /'role',\s*'alert'/.test(src));
pruefe('Style für #pcloud-hinweis vorhanden', /#pcloud-hinweis\s*\{/.test(css));

console.log(`\n${geprueft - fehler}/${geprueft} bestanden`);
process.exit(fehler ? 1 : 0);
})();
