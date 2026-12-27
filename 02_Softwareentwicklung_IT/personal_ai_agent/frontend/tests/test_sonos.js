// test_sonos.js — Sonos Music Drop (12.11.2026): reine Funktionen + Struktur.
// Aufruf (aus dem frontend-Ordner):  node tests/test_sonos.js sonos.js
const fs = require('fs');
const path = require('path');

const pfadJs = process.argv[2] || path.join(__dirname, '..', 'sonos.js');
const ordner = path.dirname(path.resolve(pfadJs));
const src = fs.readFileSync(pfadJs, 'utf8');
const html = fs.readFileSync(path.join(ordner, 'index.html'), 'utf8');
const app = fs.readFileSync(path.join(ordner, 'app.js'), 'utf8');

let fehler = 0;
function pruefe(name, bedingung, detail) {
    if (bedingung) console.log('  OK   ' + name);
    else { fehler++; console.log('  FEHL ' + name + (detail ? '  -> ' + detail : '')); }
}

function extractFn(name) {
    const i = src.indexOf('function ' + name + '(');
    if (i === -1) throw new Error('nicht gefunden: ' + name);
    const start = src.slice(Math.max(0, i - 6), i) === 'async ' ? i - 6 : i;
    let tiefe = 0, k = src.indexOf('{', i);
    for (; k < src.length; k++) {
        if (src[k] === '{') tiefe++;
        else if (src[k] === '}') { tiefe--; if (tiefe === 0) { k++; break; } }
    }
    return src.slice(start, k);
}
const fn = (name) => new Function(extractFn(name) + '; return ' + name + ';')();

console.log('\n1) sonosPegelAusWerten — RMS auf 0..1');
{
    const f = fn('sonosPegelAusWerten');
    pruefe('leer = 0', f([]) === 0);
    pruefe('Stille = 0', f([0, 0, 0, 0]) === 0);
    pruefe('halbe Aussteuerung (0,2 RMS -> 0,5)', Math.abs(f([0.2, -0.2, 0.2, -0.2]) - 0.5) < 1e-9);
    pruefe('laut wird bei 1 gekappt', f([0.9, -0.9, 0.9, -0.9]) === 1);
    pruefe('fehlende Werte = 0', f(null) === 0);
}

console.log('\n2) Texte (Knopf, Status, Geräte)');
{
    const ks = fn('sonosKnopfText');
    const st = fn('sonosStatusText');
    const gt = fn('sonosGeraeteText');
    pruefe('Knopftext aus/an', ks(false) === '🎙 Zuhören einschalten' && ks(true) === '⏹ Zuhören beenden');
    pruefe('ohne Stand', st(null).includes('nicht lesbar'));
    pruefe('ohne Boxen', st({ ok: true, boxen: [] }).includes('keine Boxen'));
    pruefe('aus', st({ ok: true, boxen: ['1'], an: false }).includes('Aus'));
    pruefe('geduckt', st({ ok: true, boxen: ['1'], an: true, geduckt: true }).includes('runtergedreht'));
    pruefe('Sensor weg', st({ ok: true, boxen: ['1'], an: true, sensor_weg: true }).includes('Pegel'));
    pruefe('hört mit', st({ ok: true, boxen: ['1'], an: true }) === 'Hört mit.');
    pruefe('Geräte-Zeile mit Lautstärke', gt({ ok: true, gruppen: [{ name: 'Wohnzimmer', lautstaerke: 40 }] }) === 'Wohnzimmer — 40 %');
    pruefe('Geräte-Zeile ohne Gruppen nennt Grund', gt({ ok: true, gruppen: [], fehler: 'Keine Box erreichbar.' }).length > 0);
}

console.log('\n3) Struktur (index.html + app.js + Modul)');
{
    pruefe('Tab-Button in index.html', html.includes('id="tab-btn-sonos"'));
    pruefe('Sheet mit aria-labelledby', html.includes('id="sonos-sheet"') && /id="sonos-sheet"[^>]*aria-labelledby="tab-btn-sonos"/.test(html));
    pruefe('Schalter-Knopf', html.includes('id="sonos-schalten"'));
    pruefe('Boxen-Feld', html.includes('id="sonos-boxen"'));
    pruefe('Such-Knopf vorhanden', html.includes('id="sonos-suchen"'));
    pruefe('Suche: Aufruf im Modul', src.includes('/api/sonos/suchen'));
    pruefe('Suche füllt das Boxen-Feld', src.includes("el('sonos-boxen').value = d.boxen.join"));
    // Lehre 12.11. (das Sonos-Sheet war doppelt eingefügt): jede Kennung genau EINMAL.
    const skriptZeilen = (html.match(/<script src="sonos\.js/g) || []).length;
    pruefe('sonos.js genau einmal eingebunden', skriptZeilen === 1, 'gefunden: ' + skriptZeilen);
    const einmal = ['sonos-sheet', 'sonos-schalten', 'sonos-speichern', 'sonos-suchen', 'sonos-boxen'];
    for (const id of einmal) {
        const n = (html.match(new RegExp('id="' + id + '"', 'g')) || []).length;
        pruefe('genau eine Kennung: ' + id, n === 1, 'gefunden: ' + n);
    }
    pruefe('sonos.js eingebunden mit Cache-Nummer', /sonos\.js\?v=\d{8}[A-Z]/.test(html));
    pruefe('app.js kennt den Tab', app.includes("'sonos'") && app.includes('sonos-sheet') && app.includes('window.sonosOeffnen'));
    pruefe('Status-Abruf im Modul', src.includes('/api/sonos/stand'));
    pruefe('Schalter-Aufruf im Modul', src.includes('/api/sonos/drop'));
    pruefe('Pegel-Aufruf im Modul', src.includes('/api/sonos/pegel'));
    pruefe('Boxen-Aufruf im Modul', src.includes('/api/sonos/boxen'));
    pruefe('Mikrofon erst im Startpfad', src.indexOf('getUserMedia') > src.indexOf('async function sensorStarten'));
    pruefe('Schließen stoppt den Sensor nicht', src.includes('Sensor laeuft weiter'));

    const neueIds = [
        'sonos-sofort-stopp', 'sonos-gruppen-liste', 'sonos-modus',
        'sonos-rampe', 'sonos-stimmfilter', 'sonos-track',
        'sonos-prev', 'sonos-play-pause', 'sonos-next',
    ];
    for (const id of neueIds) {
        const n = (html.match(new RegExp('id="' + id + '"', 'g')) || []).length;
        pruefe('genau eine neue Kennung: ' + id, n === 1, 'gefunden: ' + n);
    }
    const verMatch = html.match(/sonos\.js\?v=(\d{8}[A-Z])/);
    pruefe('sonos.js Cache-Stand >= 20261121B', !!(verMatch && verMatch[1] >= '20261121B'));
    pruefe('kein innerHTML in sonos.js', !src.includes('innerHTML'));
    pruefe('keine externen HTTP-URLs in sonos.js', !/https?:\/\/(?!(?:localhost|127\.0\.0\.1))/i.test(src));
    for (const ep of ['/api/sonos/transport', '/api/sonos/lautstaerke', '/api/sonos/paar/lautstaerke', '/api/sonos/paar/balance', '/api/sonos/paar/probe', '/api/sonos/blinken']) {
        pruefe('Endpunkt in sonos.js: ' + ep, src.includes(ep));
    }
    pruefe('oeffnen() startet Auto-Connect via erfrischen=true', src.includes('?erfrischen=true') && src.includes('standLaden(true, true)'));
    pruefe('boxenSuchen() speichert automatisch', src.includes("postJson('/api/sonos/suchen', { speichern: true })"));
    pruefe('manuelle Box-IPs im einklappbaren Fallback-Block', html.includes('id="sonos-manuell-details"'));
    pruefe('sonos.js Cache-Stand >= 20261227A', !!(verMatch && verMatch[1] >= '20261227A'));
}

console.log('\n4) Stimmband-Analyse & Track-Text');
{
    const stimme = fn('sonosStimmeAnalysieren');
    const st = fn('sonosStatusText');
    const tr = fn('sonosTrackText');

    pruefe('Stille ergibt pegel=0, ist_sprache=false', stimme([0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]).ist_sprache === false);
    // Stimmähnliches Signal (Grundton 175 Hz mit Obertönen, 44,1 kHz). Bis 24.11.2026 stand hier ein
    // reiner 350-Hz-Sinus; seitdem verwirft der Filter reine Töne (Abschnitt 5).
    const sprachSignal = new Array(1024).fill(0);
    [[1, 1.0], [2, 0.8], [3, 0.6], [5, 0.4], [7, 0.3], [8, 0.2]].forEach(([k, g]) => {
        for (let i = 0; i < 1024; i++) sprachSignal[i] += g * Math.sin((2 * Math.PI * 175 * k * i) / 44100 + 0.7 * k);
    });
    const spitze = Math.max(...sprachSignal.map(Math.abs));
    for (let i = 0; i < 1024; i++) sprachSignal[i] = 0.28 * sprachSignal[i] / spitze;
    const rSprache = stimme(sprachSignal);
    pruefe('Sprachsignal als Stimme erkannt', rSprache.ist_sprache === true && rSprache.pegel > 0.2);

    // Kurzer Tastaturklick (hoher Crest-Faktor, niedriger band_ratio)
    const klick = new Array(1024).fill(0);
    klick[100] = 0.9; klick[101] = -0.8;
    const rKlick = stimme(klick);
    pruefe('Klick-Impuls nicht als Stimme erkannt', rKlick.ist_sprache === false && rKlick.pegel < 0.2);

    pruefe('Auto-Pause Status-Text', st({ ok: true, boxen: ['10.0.0.1'], an: true, pausiert_durch_uns: ['10.0.0.1'] }).includes('pausiert'));
    pruefe('Track-Text spielend', tr({ ok: true, gruppen: [{ transport: 'PLAYING', current_track: 'Linkin Park – Numb' }] }) === '♪ Linkin Park – Numb');
}

console.log('\n5) Sprachfilter: Töne und Rauschen sind keine Sprache (24.11.2026)');
{
    // Nur künstliche Signale. Gleiche Fälle wie backend/tests/test_sprachfilter_toene_rauschen.py.
    const stimme = fn('sonosStimmeAnalysieren');
    let saat = 12345;
    const zufall = () => { saat = (saat * 1103515245 + 12345) % 2147483648; return saat / 2147483648; };
    const gauss = () => Math.sqrt(-2 * Math.log(Math.max(zufall(), 1e-12))) * Math.cos(2 * Math.PI * zufall());
    const laenge = (rate) => Math.floor(rate * 0.0232);
    const sinus = (f, rate, amp) => Array.from({ length: laenge(rate) }, (_, i) => amp * Math.sin((2 * Math.PI * f * i) / rate));
    const rauschen = (rate, amp) => Array.from({ length: laenge(rate) }, () => amp * gauss());
    const mix = (a, b) => a.map((x, i) => x + b[i]);
    function stimmSignal(f0, rate, amp) {
        const n = laenge(rate);
        const s = new Array(n).fill(0);
        for (let k = 1; k < 40; k++) {
            const f = f0 * k;
            if (f > rate / 2 - 500) break;
            const g = Math.exp(-(((f - 500) / 300) ** 2)) + 0.6 * Math.exp(-(((f - 1500) / 400) ** 2))
                + 0.3 * Math.exp(-(((f - 2500) / 500) ** 2)) + 0.03;
            const ph = zufall() * 6.28;
            for (let i = 0; i < n; i++) s[i] += g * Math.sin((2 * Math.PI * f * i) / rate + ph);
        }
        const m = Math.max(...s.map(Math.abs));
        return s.map((x) => (amp * x) / m);
    }
    for (const rate of [16000, 44100, 48000]) {
        for (const f of [250, 1000, 3000]) {
            pruefe(`Ton ${f} Hz @${rate} keine Sprache`, stimme(sinus(f, rate, 0.3), rate).ist_sprache === false);
        }
        pruefe(`Rauschen @${rate} keine Sprache`, stimme(rauschen(rate, 0.2), rate).ist_sprache === false);
        for (const f0 of [100, 120, 220, 320]) {
            const r = stimme(stimmSignal(f0, rate, 0.25), rate);
            pruefe(`Stimme ${f0} Hz @${rate} bleibt Sprache`, r.ist_sprache === true && r.pegel > 0.1,
                JSON.stringify(r));
        }
        const mitRauschen = mix(stimmSignal(150, rate, 0.25), rauschen(rate, 0.25 / 1.78 / 1.7));
        const mitBass = mix(sinus(55, rate, 0.4), stimmSignal(130, rate, 0.15));
        pruefe(`Stimme+Rauschen (~5 dB) @${rate} bleibt Sprache`, stimme(mitRauschen, rate).ist_sprache === true);
        pruefe(`Bass+Stimme @${rate} bleibt Sprache`, stimme(mitBass, rate).ist_sprache === true);
    }
    const ohneRate = stimme(stimmSignal(150, 44100, 0.25));
    pruefe('ohne Rate gilt 44,1 kHz', ohneRate.ist_sprache === true && ohneRate.periodizitaet >= 0.35);
    pruefe('messen() gibt die Abtastrate mit', /sonosStimmeAnalysieren\(zustand\.puffer,\s*zustand\.kontext/.test(src));
}

console.log(fehler ? `\n${fehler} FEHLER` : '\nAlle Prüfungen bestanden.');
process.exit(fehler ? 1 : 0);
