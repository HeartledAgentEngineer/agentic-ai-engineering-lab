// Alltagsprotokoll S6 (03.11.2026): Oberfläche — Sprechen/Tastatur, Rückfragen je fehlendem Feld,
// Tagesablauf mit Ergänzen/Löschen. S9: Ekman-Gefühle, Diktat in jedem Feld, keine Schlafknöpfe
// (Schlaf kommt von der Uhr). Nur erfundene Einträge.
//
// Aufruf (aus dem Ordner frontend):  node tests/test_alltag.js alltag.js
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

console.log('\n1) alltagOffenText — Kopfzeile aus GET /api/alltag/offen');
const offen = fn('alltagOffenText', 'alltagUhrzeit')(fn('alltagUhrzeit')());
pruefe('nennt den Beginn', offen({ ok: true, offene_stunden: 8, schlaeft: false, eintrag_ab: '2026-11-03T13:51:00+01:00' }) === '8 Stunden offen · neuer Eintrag ab 13:51');
pruefe('ohne Beginn nur die Dauer', offen({ ok: true, offene_stunden: 2, schlaeft: false, eintrag_ab: null }) === '2 Stunden offen');
pruefe('nichts offen, kein Beginn', offen({ ok: true, offene_stunden: 0, schlaeft: false, eintrag_ab: '2026-11-03T13:51:00+01:00' }) === 'Alles eingetragen.');
pruefe('schläft', offen({ ok: true, offene_stunden: 0, schlaeft: true }) === 'Du schläfst — keine Erinnerung.');
pruefe('alles eingetragen', offen({ ok: true, offene_stunden: 0, schlaeft: false }) === 'Alles eingetragen.');
pruefe('eine Stunde', offen({ ok: true, offene_stunden: 1, schlaeft: false }) === '1 Stunde offen');
pruefe('mehrere Stunden', offen({ ok: true, offene_stunden: 3, schlaeft: false }) === '3 Stunden offen');
pruefe('keine Antwort', offen(null) === '');

console.log('\n1a) alltagTagesfolge — Nickerchen nach Uhrzeit zwischen den Einträgen');
{
  const folge = fn('alltagTagesfolge')();
  const nacht = { nacht_zum: '2026-11-03', einschlafen: '23:30', aufwachen: '07:00', nickerchen: false };
  const nap = { nacht_zum: '2026-11-03', einschlafen: '15:10', aufwachen: '15:40', nickerchen: true };
  const nap2 = { nacht_zum: '2026-11-03', einschlafen: '18:00', aufwachen: '18:30', nickerchen: true };
  const frueh = { id: 'a', art: 'stunde', von: '2026-11-03T09:00:00+01:00', bis: '2026-11-03T15:00:00+01:00' };
  const spaet = { id: 'b', art: 'stunde', von: '2026-11-03T16:00:00+01:00', bis: '2026-11-03T17:00:00+01:00' };
  const lang = { id: 'c', art: 'stunde', von: '2026-11-03T09:00:00+01:00', bis: '2026-11-03T20:00:00+01:00' };
  const vortag = { id: 'd', art: 'stunde', von: '2026-11-02T23:00:00+01:00', bis: '2026-11-03T16:00:00+01:00' };
  const ereignis = { id: 'e', art: 'schlaf', zeit: '2026-11-03T16:30:00+01:00' };
  const namen = (l) => l.map((t) => (t.block ? (t.block.nickerchen ? 'N' + t.block.einschlafen : 'Nacht') : t.eintrag.id)).join(' ');
  pruefe('Nickerchen zwischen zwei Einträgen', namen(folge([nacht, nap], [frueh, spaet])) === 'Nacht a N15:10 b', namen(folge([nacht, nap], [frueh, spaet])));
  pruefe('Nacht bleibt oben', namen(folge([nacht], [frueh])) === 'Nacht a');
  pruefe('Nickerchen nach dem letzten Eintrag', namen(folge([nap2], [frueh, spaet])) === 'a b N18:00');
  pruefe('Überspannender Eintrag steht darüber', namen(folge([nap], [lang])) === 'c N15:10');
  pruefe('Eintrag vom Vortag steht darüber', namen(folge([nap], [vortag])) === 'd N15:10');
  pruefe('Zwei Nickerchen getrennt einsortiert', namen(folge([nap, nap2], [frueh, spaet])) === 'a N15:10 b N18:00');
  pruefe('Schlaf-Ereignis zählt mit seiner Zeit', namen(folge([nap], [ereignis])) === 'N15:10 e');
  pruefe('Ohne Einträge bleibt das Nickerchen', namen(folge([nap], [])) === 'N15:10');
  pruefe('Tagesablauf nutzt die Folge', src.includes('alltagTagesfolge(bloecke'));
}

console.log('\n1b) alltagErkenntnisTeile / alltagErkenntnisFolge — Erkenntnisse nach Thema');
{
  const teile = fn('alltagErkenntnisTeile')();
  const folge = fn('alltagErkenntnisFolge', 'alltagErkenntnisTeile')(teile);
  const a = teile('Schlaf und Stimmung (5 Tage): nach längeren Nächten besser.');
  pruefe('Titel vor dem ersten Doppelpunkt', a.titel === 'Schlaf und Stimmung (5 Tage)', a.titel);
  pruefe('Rest ohne Doppelpunkt und Leerzeichen', a.rest === 'nach längeren Nächten besser.', a.rest);
  pruefe('Schlaf bekommt 😴', a.symbol === '😴');
  pruefe('Wochenvergleich bekommt 📈', teile('Diese Woche gegenüber der Woche davor: Stimmung 4,0 statt 2,0.').symbol === '📈');
  pruefe('Nickerchen bekommt 💤', teile('Nickerchen: 3 im Zeitraum, im Schnitt 40 Min.').symbol === '💤');
  pruefe('Tageszeiten bekommen 🕒', teile('Tageszeiten, Stimmung im Schnitt (9 Einträge): morgens 3,0.').symbol === '🕒');
  pruefe('Gefühle bekommen 💭', teile('Gefühle nach kürzeren Nächten (4 Tage): müde.').symbol === '💭');
  pruefe('Abend-Anspannung zählt zum Schlaf', teile('Anspannung am Abend und die Nacht danach (6 Abende): x.').symbol === '😴');
  pruefe('Unbekanntes Thema bekommt 🧩', teile('Etwas anderes: x.').symbol === '🧩');
  const ohne = teile('Ohne nächtliches Aufwachen (4 Nächte) war die Stimmung besser.');
  pruefe('Ohne Doppelpunkt kein Titel', ohne.titel === '' && ohne.rest === 'Ohne nächtliches Aufwachen (4 Nächte) war die Stimmung besser.');
  pruefe('Aufwachen ohne Titel trotzdem 😴', ohne.symbol === '😴');
  const gefuehle = teile('Gefühle nach kürzeren / längeren Nächten (Tage mit dem Gefühl, je 12 Tage): Freude 3 / 5.');
  pruefe('Langer Gefühle-Vorspann wird Titel', gefuehle.titel === 'Gefühle nach kürzeren / längeren Nächten (Tage mit dem Gefühl, je 12 Tage)' && gefuehle.symbol === '💭', gefuehle.titel);
  const lang = 'x'.repeat(100) + ': y';
  pruefe('Zu langer Vorspann wird kein Titel', teile(lang).titel === '' && teile(lang).rest === lang);
  pruefe('Leerer Text bricht nicht', teile('').rest === '' && teile(null).rest === '');
  const z = ['Schlaf und Stimmung (5 Tage): a', 'Nickerchen: b', 'Diese Woche gegenüber der Woche davor: c'];
  const f = folge(z);
  pruefe('Wochenvergleich steht zuerst', f[0] === z[2] && f[1] === z[0] && f[2] === z[1], JSON.stringify(f));
  pruefe('Folge ändert die Eingabe nicht', z[0] === 'Schlaf und Stimmung (5 Tage): a' && z.length === 3);
  pruefe('Folge ohne Liste ist leer', Array.isArray(folge(null)) && folge(null).length === 0);
  pruefe('Wochenansicht nutzt die Teile', src.includes('alltagErkenntnisTeile(z') && src.includes('alltagErkenntnisFolge('));
}

console.log('\n1c) alltagNachtVergleichText — letzte Nacht gegenüber dem eigenen Schnitt');
{
  const text = fn('alltagNachtVergleichText')();
  pruefe('kürzer', text({ schlaf_min: 440, schnitt_min: 480, naechte: 14, unterschied_min: -40 })
    === '40 Min. weniger als dein Schnitt der letzten 14 Nächte (8 Std.)', text({ schlaf_min: 440, schnitt_min: 480, naechte: 14, unterschied_min: -40 }));
  pruefe('länger mit Stunden', text({ schlaf_min: 505, schnitt_min: 440, naechte: 6, unterschied_min: 65 })
    === '1 Std. 5 Min. mehr als dein Schnitt der letzten 6 Nächte (7 Std. 20 Min.)');
  pruefe('fast gleich', text({ schlaf_min: 445, schnitt_min: 440, naechte: 9, unterschied_min: 5 })
    === 'etwa wie dein Schnitt der letzten 9 Nächte (7 Std. 20 Min.)');
  pruefe('Grenze 10 Min. zählt als Unterschied', text({ schlaf_min: 430, schnitt_min: 440, naechte: 9, unterschied_min: -10 })
    === '10 Min. weniger als dein Schnitt der letzten 9 Nächte (7 Std. 20 Min.)');
  pruefe('ohne Vergleich leer', text(null) === '' && text(undefined) === '' && text({}) === '');
  pruefe('Tagesablauf zeigt den Vergleich', src.includes('alltagNachtVergleichText(tag.nacht_vergleich)'));
  pruefe('nur unter dem letzten Nachtblock (Hermes: geteilte Nacht nicht doppelt)',
    src.includes("bloecke.filter((x) => !x.nickerchen).pop()") && /b === letzteNacht[^;]*nacht_vergleich/.test(src));
}

console.log('\n2) alltagEintragText — eine Zeile im Tagesablauf');
const STUFEN = { 5: 'sehr gut', 4: 'gut', 3: 'mittel', 2: 'schlecht', 1: 'sehr schlecht' };
const zeile = fn('alltagEintragText', 'alltagUhrzeit', 'ALLTAG_EREIGNIS_TEXT')(
  fn('alltagUhrzeit')(), { schlafen: 'Schlafen gegangen', aufwachen: 'Aufgewacht' });
pruefe('Stunde voll', zeile({ art: 'stunde', von: '2026-11-03T14:40:00+01:00', bis: '2026-11-03T15:40:00+01:00',
  aktivitaet: 'Wäsche gemacht', stimmung: 4, anspannung: 30, gefuehle: ['Ärger', 'Müdigkeit'] }, STUFEN)
  === '14:40–15:40 · Wäsche gemacht · Stimmung gut · Anspannung 30 · Ärger, Müdigkeit',
  zeile({ art: 'stunde', von: '2026-11-03T14:40:00+01:00', bis: '2026-11-03T15:40:00+01:00', aktivitaet: 'Wäsche gemacht', stimmung: 4, anspannung: 30, gefuehle: ['Ärger', 'Müdigkeit'] }, STUFEN));
pruefe('Stunde nur Originalworte', zeile({ art: 'stunde', von: '2026-11-03T09:00:00+01:00', bis: '2026-11-03T10:00:00+01:00',
  originalworte: 'Gelesen, mittel' }, STUFEN) === '09:00–10:00 · „Gelesen, mittel"');
pruefe('Schlaf-Ereignis', zeile({ art: 'schlaf', ereignis: 'aufwachen', zeit: '2026-11-03T07:05:00+01:00' }, STUFEN) === '07:05 · Aufgewacht');
pruefe('Anspannung 0 wird gezeigt', /Anspannung 0/.test(zeile({ art: 'stunde', von: '2026-11-03T09:00:00+01:00', bis: '2026-11-03T10:00:00+01:00', anspannung: 0 }, STUFEN)));
pruefe('Stunde mit Essen zeigt 🍽', zeile({ art: 'stunde', von: '2026-11-03T12:00:00+01:00', bis: '2026-11-03T12:30:00+01:00',
  aktivitaet: 'Mittagspause', essen: 'Nudeln mit Tomatensoße' }, STUFEN)
  === '12:00–12:30 · Mittagspause · 🍽 Nudeln mit Tomatensoße');

console.log('\n3) alltagNachtText — Nacht der Uhr');
const nacht = fn('alltagNachtText')();
pruefe('Nacht mit Dauer', nacht({ einschlafen: '23:10', aufwachen: '06:50', schlaf_min: 425 }) === 'Uhr: 23:10–06:50 · 7 Std. 5 Min. Schlaf');

console.log('\n3b) alltagBlockText / alltagWachphaseText / alltagWachphaseKnopfText — Schlafblöcke (B2/B3)');
const blockFn = fn('alltagBlockText')();
const wpTextFn = fn('alltagWachphaseText')();
const knopfTextFn = fn('alltagWachphaseKnopfText')();

const testBlock = {
  nacht_zum: '2026-11-07',
  einschlafen: '23:10',
  aufwachen: '08:30',
  schlaf_min: 440,
  rem_min: 95,
  tief_min: 70,
  leicht_min: 275,
  wach_min: 55,
  wach_phasen: 3,
  phasen_bekannt: true,
  nickerchen: false,
  abschnitte: [
    { von_uhr: '23:10', bis_uhr: '02:40' },
    { von_uhr: '03:15', bis_uhr: '06:50' },
    { von_uhr: '07:05', bis_uhr: '08:30' },
  ],
};
const blockZeile = blockFn(testBlock);
pruefe('Block-Zeile enthält Nacht zum', blockZeile.includes('Nacht zum 07.11.2026'));
pruefe('Block-Zeile Abschnitte', blockZeile.includes('geschlafen 23:10–02:40, 03:15–06:50, 07:05–08:30'));
pruefe('Block-Zeile Gesamtschlaf', blockZeile.includes('insgesamt 7 Std. 20 Min. Schlaf'));
pruefe('Block-Zeile Phasen', blockZeile.includes('REM 1 Std. 35 Min., Tief 1 Std. 10 Min., Leicht 4 Std. 35 Min.'));
pruefe('Block-Zeile Wachphasen', blockZeile.includes('3 Wachphasen, 55 Min. wach'));

const wp1 = { von_uhr: '02:40', bis_uhr: '03:15', minuten: 35, quelle_wechselt: false };
pruefe('Wachphase Text regulär', wpTextFn(wp1) === 'wach 02:40–03:15 · 35 Min.');

const wp2 = { von_uhr: '02:00', bis_uhr: '02:20', minuten: 20, quelle_wechselt: true };
pruefe('Wachphase Text Quellenwechsel', wpTextFn(wp2) === 'Lücke 02:00–02:20 (Quelle wechselt — evtl. nicht wach) · 20 Min.');

pruefe('Knopf-Text ohne Eintrag', knopfTextFn(false) === 'Was hast du da gemacht?');
pruefe('Knopf-Text mit Eintrag', knopfTextFn(true) === 'Ändern');

console.log('\n4) alltagRueckfragen — fehlende Felder in fester Reihenfolge');
const rueck = fn('alltagRueckfragen')();
pruefe('Reihenfolge', JSON.stringify(rueck(['aktivitaet', 'gefuehle', 'stimmung'])) === '["stimmung","gefuehle","aktivitaet"]');
pruefe('Unbekanntes fällt weg', JSON.stringify(rueck(['essen', 'anspannung'])) === '["anspannung"]');
pruefe('leer', rueck(undefined).length === 0);

console.log('\n5) alltagGefuehle — nur Grundgefühle aus der Liste');
const gef = fn('alltagGefuehle')();
const EKMAN = ['Freude', 'Trauer', 'Angst', 'Ärger', 'Ekel', 'Überraschung', 'Gleichmut', 'Liebe'];
pruefe('nur erlaubte, ohne Doppelte', JSON.stringify(gef(['Ärger', 'genervt', 'Ärger', 'Angst'], EKMAN)) === '["Ärger","Angst"]');
pruefe('Gleichmut und Liebe erlaubt', JSON.stringify(gef(['Gleichmut', 'Liebe', 'Wut'], EKMAN)) === '["Gleichmut","Liebe"]');
pruefe('ohne Liste nichts', gef(['Freude'], null).length === 0 && gef(null, EKMAN).length === 0);

console.log('\n5b) alltagAnhaengen — Diktat an ein Feld anhängen');
const anh = fn('alltagAnhaengen')();
pruefe('leeres Feld', anh('', ' Wäsche gemacht ') === 'Wäsche gemacht');
pruefe('anhängen mit Leerzeichen', anh('Wäsche gemacht', 'dann Kaffee') === 'Wäsche gemacht dann Kaffee');
pruefe('nichts verstanden', anh('Wäsche', '  ') === 'Wäsche');

console.log('\n6) alltagAntwortText — Meldung nach dem Eintragen');
const antw = fn('alltagAntwortText')();
pruefe('vollständig', antw({ ok: true, fehlt: [] }) === 'Eingetragen.');
pruefe('mit Lücken', antw({ ok: true, fehlt: ['stimmung'] }) === 'Eingetragen — eine Frage noch.');
pruefe('mehrere Lücken', antw({ ok: true, fehlt: ['stimmung', 'gefuehle'] }) === 'Eingetragen — 2 Fragen noch.');
pruefe('Fehler mit gesicherten Worten', antw({ ok: false, grund: 'Kein Schlüssel.', eintrag: { id: 'x' } }) === 'Kein Schlüssel. Deine Worte sind gesichert.');
pruefe('Fehler ohne Eintrag', antw({ ok: false, grund: 'Kaputt.' }) === 'Kaputt.');
pruefe('keine Antwort', antw(null) === 'Nicht gespeichert — bitte noch einmal.');

console.log('\n7) alltagAufnahmeGewuenscht — ?alltag=aufnahme aus dem Pop-up');
const gewuenscht = fn('alltagAufnahmeGewuenscht')();
pruefe('aufnahme', gewuenscht('?alltag=aufnahme') === true);
pruefe('anderes', gewuenscht('?alltag=tag') === false && gewuenscht('') === false);

(async () => {
  console.log('\n8) alltagSenden / alltagFeldSpeichern — API-Aufrufe');
  const aufrufe = [];
  const fetchAttrappe = async (url, opt) => {
    aufrufe.push({ url, opt });
    return { ok: true, json: async () => ({ ok: true, eintrag: { id: 'neu-1' }, fehlt: [] }) };
  };
  const senden = fn('alltagSenden', 'API_BASE', 'fetch')('', fetchAttrappe);
  const a = await senden('Wäsche gemacht', 'sprache');
  pruefe('POST /api/alltag/eintrag', aufrufe[0].url === '/api/alltag/eintrag' && aufrufe[0].opt.method === 'POST');
  pruefe('Körper {text, quelle}', aufrufe[0].opt.body === JSON.stringify({ text: 'Wäsche gemacht', quelle: 'sprache' }));
  pruefe('mit Sitzungs-Cookie', aufrufe[0].opt.credentials === 'same-origin');
  pruefe('Antwort durchgereicht', a && a.eintrag.id === 'neu-1');

  aufrufe.length = 0;
  await senden('Wach gelegen', 'tastatur', '2026-11-07T03:00:00+01:00', '2026-11-07T03:30:00+01:00');
  pruefe('POST mit von/bis', aufrufe[0].opt.body === JSON.stringify({
    text: 'Wach gelegen', quelle: 'tastatur', von: '2026-11-07T03:00:00+01:00', bis: '2026-11-07T03:30:00+01:00'
  }));

  aufrufe.length = 0;
  const feld = fn('alltagFeldSpeichern', 'API_BASE', 'fetch')('', fetchAttrappe);
  const neu = await feld('alt-1', 'stimmung', 4);
  pruefe('PATCH mit Feld', aufrufe[0].url === '/api/alltag/eintrag/alt-1' && aufrufe[0].opt.method === 'PATCH'
    && aufrufe[0].opt.body === '{"stimmung":4}');
  pruefe('neue Kennung zurück', neu === 'neu-1');

  const kaputt = async () => { throw new Error('offline'); };
  pruefe('Netzfehler -> null', (await fn('alltagSenden', 'API_BASE', 'fetch')('', kaputt)('x', 'tastatur')) === null);
  pruefe('Netzfehler beim Ergänzen -> null', (await fn('alltagFeldSpeichern', 'API_BASE', 'fetch')('', kaputt)('a', 'stimmung', 1)) === null);

  console.log('\n8b) alltagMikrofonOeffnen — gibt bei jedem Fehler das Mikrofon frei (Hermes S9 R2)');
  const oeffnen = fn('alltagMikrofonOeffnen', 'alltagMikrofonSchliessen')(fn('alltagMikrofonSchliessen')());
  function attrappen(fehlerBei) {
    const z = { gestoppt: 0, geschlossen: 0 };
    const medien = { getUserMedia: async () => ({ getTracks: () => [{ stop: () => z.gestoppt++ }] }) };
    class Ctx {
      constructor() { if (fehlerBei === 'ctx') throw new Error('ctx'); this.state = 'running'; this.destination = {};
        this.audioWorklet = { addModule: async () => { if (fehlerBei === 'modul') throw new Error('modul'); } }; }
      createMediaStreamSource() { return { connect() {} }; }
      close() { z.geschlossen++; }
    }
    class Knoten { constructor() { if (fehlerBei === 'knoten') throw new Error('knoten'); this.port = {}; } connect() {} }
    return { z, medien, Ctx, Knoten };
  }
  for (const stelle of ['ctx', 'modul', 'knoten']) {
    const a = attrappen(stelle);
    let geworfen = false;
    try { await oeffnen(a.medien, a.Ctx, a.Knoten); } catch (_) { geworfen = true; }
    pruefe('Fehler bei ' + stelle + ': Spur gestoppt, Fehler weitergereicht', geworfen && a.z.gestoppt === 1,
      JSON.stringify(a.z));
    if (stelle !== 'ctx') pruefe('Fehler bei ' + stelle + ': AudioContext geschlossen', a.z.geschlossen === 1);
  }
  const gut = attrappen(null);
  const offen = await oeffnen(gut.medien, gut.Ctx, gut.Knoten);
  offen.knoten.port.onmessage({ data: 'pcm' });
  pruefe('Erfolg: nichts gestoppt, Stücke werden gesammelt', gut.z.gestoppt === 0 && offen.stuecke.length === 1);

  console.log('\n9) Verdrahtung');
  pruefe('index.html lädt alltag.js nach app.js', /<script src="app\.js\?v=\d{8}[A-Z]"><\/script>[\s\S]*<script src="alltag\.js\?v=\d{8}[A-Z]"><\/script>/.test(html));
  const ids = ['alltag-sheet', 'alltag-close', 'alltag-offen', 'alltag-aufnahme', 'alltag-tastatur',
    'alltag-text-block', 'alltag-text', 'alltag-senden', 'alltag-mic-status', 'alltag-text-mic', 'alltag-rueckfrage', 'alltag-frage', 'alltag-antworten',
    'alltag-ueberspringen', 'alltag-meldung', 'alltag-tag-vor', 'alltag-datum', 'alltag-tag-weiter',
    'alltag-tag-liste', 'alltag-tag-leer'];
  for (const id of ids) pruefe('index.html hat #' + id, html.includes('id="' + id + '"'));
  pruefe('alle IDs eindeutig', ids.every((id) => html.split('id="' + id + '"').length === 2));
  pruefe('kein Kopfzeilen-Knopf #alltag-btn mehr (Tab-Leiste übernimmt)', !html.includes('id="alltag-btn"'));
  pruefe('alltag.js exportiert window.alltagOeffnen', src.includes('window.alltagOeffnen = () => oeffnen(false)'));
  pruefe('kein innerHTML', !/innerHTML/.test(src));
  for (const weg of ['alltag-schlafen', 'alltag-aufwachen', 'alltag-wach-liegen', 'alltag-wieder-schlafen']) {
    pruefe('Schlafknopf #' + weg + ' ist weg', !html.includes('id="' + weg + '"') && !src.includes("'" + weg + "'"));
  }
  pruefe('kein Schlaf-Schnellknopf mehr', !/alltagKnopf|\/api\/alltag\/ereignis/.test(src));
  pruefe('keine eigenen Gefühlsworte', !src.includes('alltag-gefuehl-eigene'));
  pruefe('Diktat-Knopf am Tätigkeitsfeld', src.includes("'alltag-aktivitaet-mic'"));
  pruefe('Feld-Diktat hängt an', /alltagAnhaengen\(/.test(src.replace('function alltagAnhaengen(', '')));
  pruefe('nutzt encodeWav aus app.js', /encodeWav\(/.test(src));
  pruefe('Diktat über /api/sprache/transkript', src.includes('/api/sprache/transkript'));
  pruefe('Stand an die App (S7)', /HeyAgentAlltag/.test(src));
  pruefe('Blatt im Stil', /#alltag-sheet\s*\{/.test(css) && /#alltag-sheet\[hidden\]/.test(css));
  pruefe('hidden schlägt display:flex im Blatt', /#alltag-sheet \[hidden\]\s*\{\s*display:\s*none/.test(css));
  pruefe('großer Knopf am Handy', /\.alltag-gross\s*\{[^}]*min-height:\s*(5\d|[6-9]\d)px/.test(css));

  console.log('\n9b) Schnellkorrektur');
  pruefe('Stift-Knopf für Schnellkorrektur vorhanden', /alltag-edit-/.test(src));
  pruefe('alltagInlineEditor definiert', /function alltagInlineEditor\(/.test(src));
  pruefe('Bearbeitungsmodus im Zustand', /zustand\.bearbeiteId/.test(src));
  pruefe('Stil für Schnellkorrektur vorhanden', /\.alltag-edit-zeile\s*\{/.test(css) && /\.alltag-edit-feld\s*\{/.test(css));

  const docMock = {
    createElement: (tag) => ({
      tag,
      className: '',
      type: '',
      value: '',
      placeholder: '',
      children: [],
      append(...kinder) { this.children.push(...kinder); },
      addEventListener(evt, cb) { this['on_' + evt] = cb; },
      focus() {}
    })
  };
  const knopfMock = (id, text, click, cls) => ({ id, text, click, cls, setAttribute() {} });
  const editorFn = fn('alltagInlineEditor', 'document', 'knopf')(docMock, knopfMock);
  let gespeichert = null;
  let abgebrochen = false;
  const ed = editorFn({ id: 'e1', aktivitaet: 'Kaffee trinken' }, (neu) => { gespeichert = neu; }, () => { abgebrochen = true; });
  pruefe('InlineEditor initialisiert mit Aktivitaet', ed.children[0].value === 'Kaffee trinken');
  pruefe('InlineEditor hat Diktat- und Speicherknöpfe', ed.children[1].id === 'alltag-edit-mic-e1' && ed.children[2].id === 'alltag-edit-save-e1' && ed.children[3].id === 'alltag-edit-cancel-e1');
  ed.children[2].click();
  pruefe('Speichern ruft Callback mit Feldwert', gespeichert === 'Kaffee trinken');
  ed.children[3].click();
  pruefe('Abbrechen ruft Callback', abgebrochen === true);

  console.log('\n10) Wochenübersicht (S14)');
  const schlafKurz = fn('alltagSchlafKurz')();
  pruefe('Schlaf 450 min = 7:30', schlafKurz(450) === '7:30');
  pruefe('Schlaf 425 min = 7:05', schlafKurz(425) === '7:05');
  pruefe('ohne Nacht ein Strich', schlafKurz(null) === '–');
  const prozent = fn('alltagStimmungProzent')();
  pruefe('Stimmung 5 = voller Balken', prozent(5) === 100);
  pruefe('Stimmung 1 = kleiner Rest', prozent(1) === 8);
  pruefe('Stimmung 3 = Mitte', prozent(3) === 54);
  pruefe('ohne Stimmung kein Balken', prozent(null) === 0);
  const komma = fn('alltagKomma')();
  pruefe('Komma statt Punkt', komma(3.5) === '3,5' && komma(4) === '4');
  const tagText = fn('alltagWochenTagText')();
  pruefe('Wochentag und Datum', tagText({ datum: '2026-11-03', wochentag: 'Di' }) === 'Di 03.11.');
  const werte = fn('alltagWochenWerte', 'alltagSchlafKurz', 'alltagKomma')(schlafKurz, komma);
  pruefe('Werte eines Tages', werte({ eintraege: 4, stimmung: 3.8, schlaf_min: 440 }) === 'Stimmung 3,8 · 7:20 Std. Schlaf · 4 Einträge',
    werte({ eintraege: 4, stimmung: 3.8, schlaf_min: 440 }));
  pruefe('ein Eintrag ohne Nacht', werte({ eintraege: 1, stimmung: 2, schlaf_min: null }) === 'Stimmung 2 · 1 Eintrag');
  pruefe('nur Nacht', werte({ eintraege: 0, stimmung: null, schlaf_min: 480 }) === '8:00 Std. Schlaf');
  pruefe('Mahlzeiten in der Wochenzeile', werte({ eintraege: 3, stimmung: 4, schlaf_min: null, mahlzeiten: 3 })
    === 'Stimmung 4 · 3 Einträge · 3 Mahlzeiten');
  pruefe('eine Mahlzeit', werte({ eintraege: 1, stimmung: null, schlaf_min: null, mahlzeiten: 1 })
    === '1 Eintrag · 1 Mahlzeit');
  pruefe('leerer Tag', werte({ eintraege: 0, stimmung: null, schlaf_min: null }) === 'Nichts eingetragen');
  const schnittText = fn('alltagWochenSchnittText', 'alltagSchlafKurz', 'alltagKomma')(schlafKurz, komma);
  pruefe('Schnitt der Woche', schnittText({ stimmung: 3.4, anspannung: 40, schlaf_min: 440 })
    === 'Im Schnitt: Stimmung 3,4 · Anspannung 40 · 7:20 Std. Schlaf');
  pruefe('Schnitt ohne Werte', schnittText({ stimmung: null, anspannung: null, schlaf_min: null }) === '');
  for (const id of ['alltag-woche', 'alltag-woche-liste', 'alltag-woche-schnitt', 'alltag-woche-erkenntnisse']) {
    pruefe('index.html hat #' + id, html.split('id="' + id + '"').length === 2);
  }
  pruefe('Woche über /api/alltag/woche', src.includes('/api/alltag/woche?bis='));
  pruefe('Woche bleibt beim Antippen stehen', src.includes("'/api/alltag/woche?bis=' + zustand.wocheBis")
    && /zustand\.wocheBis = neu/.test(src));
  pruefe('Zeile springt zum Tag', /alltag-woche-tag-/.test(src));
  pruefe('Balken im Stil', /\.alltag-balken\s*\{/.test(css));

  const anspProzent = fn('alltagAnspannungProzent')();
  pruefe('Anspannung 60 = 60%', anspProzent(60) === 60);
  pruefe('Anspannung 0 = kleiner Rest', anspProzent(0) === 4);
  pruefe('ohne Anspannung kein Balken', anspProzent(null) === 0);
  const schlafProzent = fn('alltagSchlafProzent')();
  pruefe('Schlaf 450 Min. (~7,5h) = 83%', schlafProzent(450) === 83);
  pruefe('Schlaf 540 Min. = 100%', schlafProzent(540) === 100);
  pruefe('ohne Schlaf kein Balken', schlafProzent(null) === 0);
  for (const id of ['alltag-woche-kpi', 'alltag-schlaf-woche-balken']) {
    pruefe('index.html hat #' + id, html.split('id="' + id + '"').length === 2);
  }
  pruefe('Tabellarischer Wochenkopf vorhanden', html.includes('class="alltag-woche-tabelle-kopf"'));
  pruefe('Strukturierte Tageskarten in alltag.js', src.includes('alltag-zeile-karte') && src.includes('alltag-zeit-badge'));

  console.log('\n11) Schlaf-Grafik');
  const schlafDocMock = {
    createElement: (tag) => ({
      tag,
      className: '',
      textContent: '',
      children: [],
      style: {},
      append(...kinder) { this.children.push(...kinder); },
      appendChild(k) { this.children.push(k); return k; },
      setAttribute(k, v) { this[k] = v; },
    }),
  };

  const schlafGrafikFn = fn('alltagSchlafGrafik', 'document')(schlafDocMock);

  // 1. Block mit bekannten Phasen
  const blockPhasen = {
    key: '2026-11-07_2300_0700',
    nacht_zum: '2026-11-07',
    einschlafen: '23:00',
    aufwachen: '07:00',
    dauer_min: 480,
    schlaf_min: 420,
    rem_min: 100,
    tief_min: 110,
    leicht_min: 190,
    phasen_summe: 400, // 100 + 110 + 190
    wach_min: 60,
    wach_min_lueckenhaft: 0,
    wach_phasen: 2,
    phasen_bekannt: true,
    phasen: [
      { von_uhr: '23:00', bis_uhr: '00:50', stufe: 'leicht', minuten: 110 },
      { von_uhr: '00:50', bis_uhr: '02:40', stufe: 'tief', minuten: 110 },
      { von_uhr: '02:40', bis_uhr: '03:10', stufe: 'wach', minuten: 30 },
      { von_uhr: '03:10', bis_uhr: '04:50', stufe: 'rem', minuten: 100 },
      { von_uhr: '04:50', bis_uhr: '05:20', stufe: 'wach', minuten: 30 },
      { von_uhr: '05:20', bis_uhr: '06:40', stufe: 'leicht', minuten: 80 },
      { von_uhr: '06:40', bis_uhr: '07:00', stufe: 'schlafend', minuten: 20 },
    ],
  };

  const g1 = schlafGrafikFn(blockPhasen);
  pruefe('Grafik-Container erzeugt', g1.className === 'alltag-schlaf-grafik');
  pruefe('Kopfzeile vorhanden', g1.children[0].className === 'alltag-schlaf-kopf'
    && g1.children[0].textContent.includes('Schlafdauer 7 Std.')
    && g1.children[0].textContent.includes('23:00–07:00'));

  const tl1 = g1.children[1];
  pruefe('Timeline vorhanden', tl1.className === 'alltag-schlaf-timeline');
  pruefe('Timeline hat 7 Segmente', tl1.children.length === 7);
  pruefe('Segment 1 leicht', tl1.children[0].className.includes('alltag-phase-leicht'));
  pruefe('Segment 2 tief', tl1.children[1].className.includes('alltag-phase-tief'));
  pruefe('Segment 3 wach', tl1.children[2].className.includes('alltag-phase-wach'));
  pruefe('Segment 4 rem', tl1.children[3].className.includes('alltag-phase-rem'));
  pruefe('Segment 7 schlafend', tl1.children[6].className.includes('alltag-phase-schlafend'));
  pruefe('Breite proportional', tl1.children[0].style.width === ((110 / 480) * 100) + '%');

  const achse1 = g1.children[2];
  pruefe('Achse vorhanden', achse1.className === 'alltag-schlaf-achse'
    && achse1.children[0].textContent === '23:00'
    && achse1.children[1].textContent === '07:00');

  const kacheln1 = g1.children[3];
  pruefe('4 Phasen-Kacheln', kacheln1.children.length === 4);
  // Tief: 110 / 400 = 28%
  pruefe('Kachel Tiefschlaf % von phasen_summe', kacheln1.children[0].children[2].textContent === '28 %');
  // REM: 100 / 400 = 25%
  pruefe('Kachel REM-Schlaf % von phasen_summe', kacheln1.children[1].children[2].textContent === '25 %');
  // Leicht: 190 / 400 = 48%
  pruefe('Kachel Leichtschlaf % von phasen_summe', kacheln1.children[2].children[2].textContent === '48 %');
  pruefe('Kachel Wachzeit', kacheln1.children[3].children[1].textContent === '1 Std.'
    && kacheln1.children[3].children[2].textContent === '2 Wachphasen');

  // 2. Block ohne Phasen (Fallback)
  const blockOhne = {
    key: '2026-11-07_2330_0700',
    nacht_zum: '2026-11-07',
    einschlafen: '23:30',
    aufwachen: '07:00',
    dauer_min: 450,
    schlaf_min: 450,
    phasen_summe: 0,
    wach_min: 0,
    phasen_bekannt: false,
    phasen: [
      { von_uhr: '23:30', bis_uhr: '07:00', stufe: 'schlafend', minuten: 450 },
    ],
  };
  const g2 = schlafGrafikFn(blockOhne);
  const kacheln2 = g2.children[3];
  pruefe('2 Kacheln bei phasen_bekannt == false', kacheln2.children.length === 2);
  pruefe('Fallback Gesamtschlaf', kacheln2.children[0].children[0].textContent === 'Gesamtschlaf'
    && kacheln2.children[0].children[1].textContent === '7 Std. 30 Min.');
  pruefe('Fallback Wachzeit Hinweis', kacheln2.children[1].children[2].textContent.includes('keine Phasenaufzeichnung'));

  // 3. Verdrahtung, Cache-Bumps und Stile
  const styleStand = html.match(/style\.css\?v=(\d{8}[A-Z])/);
  pruefe('index.html hat style.css ab 20261108B', Boolean(styleStand) && styleStand[1] >= '20261108B');
  pruefe('index.html hat alltag.js mit Cache-Nummer', /alltag\.js\?v=\d{8}[A-Z]/.test(html));
  const alltagStand = html.match(/alltag\.js\?v=(\d{8}[A-Z])/);
  pruefe('alltag.js ab 20261111A (Erkenntnis-Karten)', Boolean(alltagStand) && alltagStand[1] >= '20261111A');
  pruefe('style.css ab 20261111A (Erkenntnis-Karten)', Boolean(styleStand) && styleStand[1] >= '20261111A');
  pruefe('style.css enthält .alltag-erkenntnis', /\.alltag-erkenntnis\s*\{/.test(css));
  pruefe('style.css enthält .alltag-erkenntnis-symbol', /\.alltag-erkenntnis-symbol\s*\{/.test(css));
  pruefe('style.css enthält .alltag-erkenntnis-titel', /\.alltag-erkenntnis-titel\s*\{/.test(css));
  const alltagStandNacht = html.match(/alltag\.js\?v=(\d{8}[A-Z])/);
  pruefe('alltag.js ab 20261111B (Nachtvergleich)', Boolean(alltagStandNacht) && alltagStandNacht[1] >= '20261111B');
  pruefe('style.css ab 20261111B (Nachtvergleich)', Boolean(styleStand) && styleStand[1] >= '20261111B');
  pruefe('style.css enthält .alltag-nacht-vergleich', /\.alltag-nacht-vergleich\s*\{/.test(css));
  pruefe('style.css enthält .alltag-schlaf-grafik', /\.alltag-schlaf-grafik\s*\{/.test(css));
  pruefe('style.css enthält .alltag-phase-tief', /\.alltag-phase-tief\s*\{/.test(css));
  pruefe('style.css enthält .alltag-phase-rem', /\.alltag-phase-rem\s*\{/.test(css));
  pruefe('style.css enthält .alltag-phase-leicht', /\.alltag-phase-leicht\s*\{/.test(css));
  pruefe('style.css enthält .alltag-phase-wach', /\.alltag-phase-wach\s*\{/.test(css));
  pruefe('style.css enthält .alltag-phase-schlafend', /\.alltag-phase-schlafend\s*\{/.test(css));
  pruefe('style.css enthält .alltag-phase-luecke', /\.alltag-phase-luecke\s*\{/.test(css));
  pruefe('zustand.offeneGrafikNacht initialisiert', /offeneGrafikNacht:\s*null/.test(src));
  pruefe('Toggle-Knopf für Grafik im Code', /alltag-grafik-btn-/.test(src));

  console.log('\nN) Bericht + Mahlzeiten nachtragen (12.11.2026)');
  pruefe('Dateiname des Berichts', fn('alltagBerichtName')()(7, '2026-11-12') === 'alltagsbericht-7-tage-2026-11-12.html');
  pruefe('Dateiname ohne Datum', fn('alltagBerichtName')()(3, '') === 'alltagsbericht-3-tage-heute.html');
  pruefe('Button „3 Tage" in index.html', /id="alltag-bericht-3"/.test(html));
  pruefe('Button „7 Tage" in index.html', /id="alltag-bericht-7"/.test(html));
  pruefe('Mahlzeiten-Knopf in index.html', /id="alltag-essen-knopf"/.test(html));
  pruefe('Übernehmen-Knopf startet versteckt', /id="alltag-essen-uebernehmen"[^>]*hidden/.test(html));
  pruefe('Druck-Tipp vorhanden', /id="alltag-bericht-tipp"/.test(html));
  pruefe('Bericht wird mit Schlüssel geladen', src.includes('/api/alltag/bericht?tage='));
  pruefe('Bericht-Vorschau mit Fenster-Rückfall und Download', src.includes('window.open(adresse') && src.includes("a.download = name + '.html'") && src.includes('alltagBerichtName(zustand.berichtTage'));
  pruefe('Essen-Nachlauf wird aufgerufen', src.includes('/api/alltag/essen-nachlauf'));
  pruefe('Übernehmen schickt schreiben: true', src.includes('schreiben: true'));
  pruefe('Übernehmen schickt die angezeigten Kandidaten mit', src.includes('kandidaten: kandidaten'));
  pruefe('Nach dem Übernehmen wird neu geladen', /essenUebernehmen[\s\S]{0,900}aktualisieren\(\)/.test(src));

  console.log(fehler ? `\n${fehler} FEHLER` : '\nAlle Prüfungen bestanden.');
  process.exit(fehler ? 1 : 0);
})();
