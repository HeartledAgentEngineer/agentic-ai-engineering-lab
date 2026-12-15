// Morgen-Erkenntnis (2/3, Issue #254, 07.12.2026): Karte „Heute Nacht" oben im Alltag-Reiter.
// Zeigt die Sätze aus GET /api/alltag/morgen, einmal je Tag wegklickbar. Nur erfundene Sätze.
//
// Aufruf (aus dem Ordner frontend):  node tests/test_alltag_morgen.js alltag.js
const fs = require('fs');
const path = require('path');

const pfadJs = process.argv[2] || path.join(__dirname, '..', 'alltag.js');
const ordner = path.dirname(path.resolve(pfadJs));
const src = fs.readFileSync(pfadJs, 'utf8');
const html = fs.readFileSync(path.join(ordner, 'index.html'), 'utf8');
const css = fs.readFileSync(path.join(ordner, 'style.css'), 'utf8');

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
const fn = (name, ...abh) => new Function(...abh, extractFn(name) + '; return ' + name + ';');

function speicherAttrappe() {
  const daten = {};
  return {
    getItem: (k) => (k in daten ? daten[k] : null),
    setItem: (k, v) => { daten[k] = String(v); },
    daten,
  };
}
const kaputterSpeicher = {
  getItem: () => { throw new Error('gesperrt'); },
  setItem: () => { throw new Error('gesperrt'); },
};

try {
  console.log('\n1) alltagMorgenSaetze — Sätze aus /api/alltag/morgen');
  const saetze = fn('alltagMorgenSaetze')();
  pruefe('null -> leer', Array.isArray(saetze(null)) && saetze(null).length === 0);
  pruefe('Leerfall vorhanden:false -> leer',
    saetze({ ok: true, vorhanden: false, datum: '2026-12-07', saetze: [], text: '' }).length === 0);
  pruefe('vorhanden:false trotz Sätzen -> leer',
    saetze({ ok: true, vorhanden: false, saetze: ['Erfunden.'] }).length === 0);
  pruefe('saetze keine Liste -> leer', saetze({ ok: true, vorhanden: true, saetze: 'Text' }).length === 0);
  const voll = saetze({ ok: true, vorhanden: true, datum: '2026-12-07',
    saetze: ['Du hast 7 Std. 10 Min. geschlafen.', '', 42, '  ', 'Abends lief Musik.', 'Dritter.', 'Vierter.'] });
  pruefe('leere und Nicht-Text-Einträge gefiltert, höchstens 3',
    voll.length === 3 && voll[0] === 'Du hast 7 Std. 10 Min. geschlafen.' && voll[1] === 'Abends lief Musik.'
      && voll[2] === 'Dritter.', JSON.stringify(voll));

  console.log('\n2) Wegklicken — je Datum, localStorage mit try/catch');
  const speicher = speicherAttrappe();
  const weggeklickt = fn('alltagMorgenWeggeklickt')();
  const wegklicken = fn('alltagMorgenWegklicken')();
  pruefe('anfangs nicht weggeklickt', weggeklickt('2026-12-07', speicher) === false);
  wegklicken('2026-12-07', speicher);
  pruefe('nach Wegklicken gilt der Tag als weg', weggeklickt('2026-12-07', speicher) === true);
  pruefe('anderer Tag bleibt sichtbar', weggeklickt('2026-12-08', speicher) === false);
  pruefe('Schlüssel gp_alltag_morgen_weg', speicher.daten.gp_alltag_morgen_weg === '2026-12-07');
  let ohneAbsturz = true;
  try { wegklicken('2026-12-07', kaputterSpeicher); } catch (_) { ohneAbsturz = false; }
  pruefe('gesperrter Speicher: Wegklicken wirft nicht', ohneAbsturz);
  pruefe('gesperrter Speicher: gilt als nicht weggeklickt', weggeklickt('2026-12-07', kaputterSpeicher) === false);
  pruefe('fehlender Speicher: gilt als nicht weggeklickt', weggeklickt('2026-12-07', null) === false);

  console.log('\n3) Einbau — Abruf, DOM ohne innerHTML, HTML, CSS, Cache');
  pruefe('morgenLaden holt /api/alltag/morgen',
    extractFn('morgenLaden').includes("'/api/alltag/morgen'"));
  pruefe('beim Öffnen des Reiters geladen', extractFn('oeffnen').includes('morgenLaden()'));
  pruefe('nicht nach jedem Speichern (nicht in aktualisieren)',
    !extractFn('aktualisieren').includes('/api/alltag/morgen'));
  const klick = src.slice(src.indexOf("dran('alltag-morgen-weg'"), src.indexOf("dran('alltag-morgen-weg'") + 400);
  pruefe('Wegklick-Handler ohne innerHTML', klick.length > 0 && !klick.slice(0, klick.indexOf('});') + 3).includes('innerHTML'));
  const zeichnen = extractFn('morgenZeichnen');
  pruefe('morgenZeichnen ohne innerHTML', !zeichnen.includes('innerHTML'));
  pruefe('morgenZeichnen setzt Text per textContent', zeichnen.includes('textContent'));
  pruefe('morgenZeichnen prüft Wegklicken', zeichnen.includes('alltagMorgenWeggeklickt'));
  pruefe('Wegklicken-Knopf verdrahtet', /dran\('alltag-morgen-weg',\s*'click'/.test(src));
  pruefe('Karte im HTML, anfangs verborgen',
    /<section id="alltag-morgen-karte"[^>]*\bhidden\b/.test(html));
  pruefe('Satzliste im HTML', html.includes('id="alltag-morgen-saetze"'));
  pruefe('Wegklicken-Knopf im HTML mit type=button',
    /<button id="alltag-morgen-weg"[^>]*type="button"/.test(html));
  pruefe('Karte steht vor der Unterreiter-Leiste',
    html.indexOf('id="alltag-morgen-karte"') > -1
      && html.indexOf('id="alltag-morgen-karte"') < html.indexOf('class="alltag-unterreiter"'));
  pruefe('CSS .alltag-morgen vorhanden', css.includes('.alltag-morgen'));
  pruefe('Cache-Bump alltag.js', (((/alltag\.js\?v=(\d{8}[A-Z]+)\b/.exec(html) || [])[1] || '') >= '20261207A'));
  pruefe('Cache-Bump style.css', (((/style\.css\?v=(\d{8}[A-Z]+)\b/.exec(html) || [])[1] || '') >= '20261207A'));
} catch (e) {
  fehler++;
  console.log('  FEHL Abbruch: ' + e.message);
}

console.log(fehler ? `\n${fehler} FEHLER` : '\nAlle Prüfungen bestanden.');
process.exit(fehler ? 1 : 0);
