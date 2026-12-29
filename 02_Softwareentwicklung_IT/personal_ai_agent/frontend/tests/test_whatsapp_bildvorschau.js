// test_whatsapp_bildvorschau.js — Lokale Bildvorschau an Archiv-Fundstellen (#635 Schritt 2b).
// Aufruf: node tests/test_whatsapp_bildvorschau.js
const fs = require('fs');
const path = require('path');

const frontendDir = path.join(__dirname, '..');
const appSrc = fs.readFileSync(path.join(frontendDir, 'app.js'), 'utf8');
const html = fs.readFileSync(path.join(frontendDir, 'index.html'), 'utf8');

let fehler = 0;
function pruefe(bedingung, name) {
    if (bedingung) console.log('  OK   ' + name);
    else { fehler++; console.error('  FEHL ' + name); }
}

function extractFn(src, name) {
    const marker = 'function ' + name + '(';
    const i = src.indexOf(marker);
    if (i === -1) throw new Error('nicht gefunden: ' + name);
    let tiefe = 0;
    let k = src.indexOf('{', i);
    for (; k < src.length; k++) {
        if (src[k] === '{') tiefe++;
        else if (src[k] === '}') {
            tiefe--;
            if (tiefe === 0) { k++; break; }
        }
    }
    return src.slice(i, k);
}

console.log('\n1) archivBildKarteBauen — reines DOM, nur lokale Vorschau-URL, Beschreibung & Personen (#635 2b)');
{
    const fnSrc = extractFn(appSrc, 'archivBildKarteBauen');
    pruefe(!fnSrc.includes('innerHTML'), 'archivBildKarteBauen nutzt kein innerHTML');
    pruefe(fnSrc.includes('/api/cloud/thumb?fileid='), 'archivBildKarteBauen erzwingt lokalen /api/cloud/thumb-Pfad');

    const fakeDoc = {
        createElement(tag) {
            return {
                tag,
                className: '',
                textContent: '',
                src: '',
                alt: '',
                loading: '',
                children: [],
                appendChild(c) { this.children.push(c); return c; },
            };
        },
    };
    const fn = new Function('document', 'API_BASE', fnSrc + '\nreturn archivBildKarteBauen;')(fakeDoc, '');

    const karte = fn({
        bild_fileid: '90001',
        bild_datum: '2025-07-12',
        bild_vorschau_url: '/api/cloud/thumb?fileid=90001&groesse=480x480',
        bild_beschreibung: 'Buehne im Sonnenuntergang',
        bild_personen: ['Mira', 'Timo'],
    });
    pruefe(Boolean(karte && karte.className === 'archiv-bild-karte'), 'Karte fuer gueltige Fundstelle erzeugt');
    const img = karte.children.find((c) => c.tag === 'img');
    pruefe(Boolean(img && img.src === '/api/cloud/thumb?fileid=90001&groesse=480x480'), 'Lokale Vorschau-URL (groesse=480x480) korrekt gesetzt');
    const texte = karte.children.map((c) => c.textContent).join(' | ');
    pruefe(texte.includes('Bild vom 2025-07-12'), 'Datumstext „Bild vom ...“ enthalten');
    pruefe(texte.includes('Buehne im Sonnenuntergang'), 'Bildbeschreibung enthalten');
    pruefe(texte.includes('Personen: Mira, Timo'), 'Erkannte Personen enthalten');

    // Standard-Fallback ohne explizite bild_vorschau_url nutzt ebenfalls groesse=480x480
    const karteDefault = fn({ bild_fileid: '90002', bild_datum: '2025-07-13' });
    const imgDefault = karteDefault && karteDefault.children.find((c) => c.tag === 'img');
    pruefe(Boolean(imgDefault && imgDefault.src === '/api/cloud/thumb?fileid=90002&groesse=480x480'), 'Standard-URL nutzt groesse=480x480');

    // Externe URL oder ungueltige fileid werden strikt abgelehnt
    pruefe(fn({ bild_fileid: 'abc', bild_vorschau_url: 'https://evil.example/x.jpg' }) === null, 'Ungueltige fileid abgelehnt');
    pruefe(fn({ bild_fileid: '90001', bild_vorschau_url: 'https://evil.example/x.jpg' }) === null, 'Externe URL abgelehnt');
}

console.log('\n2) End-to-End-Datenfluss: mergeQuellen -> addSources -> archivBildKarteBauen');
{
    const fakeDoc = {
        createElement(tag) {
            return {
                tag,
                className: '',
                textContent: '',
                src: '',
                href: '',
                target: '',
                rel: '',
                alt: '',
                loading: '',
                children: [],
                appendChild(c) { this.children.push(c); return c; },
            };
        },
    };
    const bundle = [
        extractFn(appSrc, 'archivBildKarteBauen'),
        extractFn(appSrc, 'mergeQuellen'),
        extractFn(appSrc, 'addSources'),
        'return { mergeQuellen, addSources };',
    ].join('\n');
    const { mergeQuellen, addSources } = new Function('document', 'API_BASE', bundle)(fakeDoc, '');

    const bildQuelle = {
        url: '/api/cloud/thumb?fileid=90001&groesse=480x480',
        title: 'Bild vom 2025-07-12 — Buehne im Sonnenuntergang (Personen: Mira, Timo)',
        bild_fileid: '90001',
        bild_datum: '2025-07-12',
        bild_vorschau_url: '/api/cloud/thumb?fileid=90001&groesse=480x480',
        bild_beschreibung: 'Buehne im Sonnenuntergang',
        bild_personen: ['Mira', 'Timo'],
    };
    const webQuelle = { url: 'https://example.org/info', title: 'Beispielquelle' };

    // Duplikat per mergeQuellen aussortieren, Bild-Quelle bleibt erhalten
    const zusammen = mergeQuellen([bildQuelle], [bildQuelle, webQuelle]);
    pruefe(zusammen.length === 2, 'mergeQuellen behaelt Bild-Quelle und dedupliziert per url');

    const contentDiv = fakeDoc.createElement('div');
    addSources(contentDiv, zusammen);
    const sourcesBox = contentDiv.children.find((c) => c.className === 'sources');
    pruefe(Boolean(sourcesBox), 'addSources erzeugt .sources-Container');
    const bildKarte = sourcesBox && sourcesBox.children.find((c) => c.className === 'archiv-bild-karte');
    pruefe(Boolean(bildKarte), 'addSources haengt .archiv-bild-karte fuer Bild-Quelle ins DOM');
    const img = bildKarte && bildKarte.children.find((c) => c.tag === 'img');
    pruefe(Boolean(img && img.src === '/api/cloud/thumb?fileid=90001&groesse=480x480'), 'Gerenderte Karte zeigt /api/cloud/thumb?fileid=90001&groesse=480x480');
    const webLink = sourcesBox && sourcesBox.children.find((c) => c.tag === 'a');
    pruefe(Boolean(webLink && webLink.href === 'https://example.org/info'), 'Normale Web-Quelle bleibt als Link erhalten');
}

console.log('\n3) Cache-Stand');
{
    const verMatch = html.match(/app\.js\?v=(\d{8}[A-Z])/);
    pruefe(Boolean(verMatch && verMatch[1] >= '20261229M'), 'app.js Cache-Stand >= 20261229M');
}

console.log(fehler ? `\n${fehler} FEHLER` : '\nAlle Prüfungen für WhatsApp-Bildvorschau (#635 2b) bestanden.');
process.exit(fehler ? 1 : 0);
