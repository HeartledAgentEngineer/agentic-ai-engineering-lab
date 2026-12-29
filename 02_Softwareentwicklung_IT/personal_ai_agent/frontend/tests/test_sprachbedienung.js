// Die ganze App per Sprache bedienen (Issue #62). Prüft die Bedienschicht ohne Browser.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');
const lies = name => fs.readFileSync(path.join(__dirname, '..', name), 'utf8').replace(/\r\n/g, '\n');
const app = lies('app.js');
const html = lies('index.html');
const block = app.slice(app.indexOf('const SPRACH_ZIELE = {'), app.indexOf('// ── Reine Hilfsfunktionen fuer RMS-Pegel'));

function bau({ tab = 'chat', felder = {}, verdeckt = [], fenster = [], menueOffen = false } = {}) {
    const ablauf = [];
    const el = id => ({
        open: id === 'seitenmenue' && menueOffen,
        hidden: id === 'erzaehlen-sheet' && tab !== 'erzaehlen',
        value: felder[id] || '', focus() {},
        closest: () => verdeckt.includes(id) ? {} : null,
        click: () => ablauf.push('klick ' + id),
    });
    const sandbox = {
        ablauf, aktiverTab: tab, dom: { input: el('message-input') }, offeneFenster: [],
        document: { getElementById: el },
        fensterLesen() { sandbox.offeneFenster = fenster.map(n => ({ schliessen: () => ablauf.push('zu ' + n) })); },
        appAktiviereTab: (t) => { ablauf.push('tab ' + t); sandbox.aktiverTab = t; },
        orbitUntertabZeigen: b => ablauf.push('orbit ' + b),
        oeffneGedaechtnisBlatt: () => ablauf.push('gedaechtnis'),
        oeffneSelbsttestBlatt: () => ablauf.push('selbsttest'),
        oeffneBlatt: () => ablauf.push('modelle'),
        window: {
            alltagSprachNavigation: o => { ablauf.push('alltag ' + o.bereich + ' ' + o.tag_offset); return true; },
            alltagTextVorbereiten: t => { ablauf.push('text ' + t); return true; },
        },
    };
    sandbox.window.appAktiviereTab = sandbox.appAktiviereTab;
    vm.runInNewContext(block + ';this.los = appAktionAusfuehren; this.ziele = Object.keys(SPRACH_ZIELE);', sandbox);
    return sandbox;
}
const ausfuehren = (s, aktion, parameter = {}) => s.los({ aktion, parameter });

test('jedes Ziel tut etwas und jede angeklickte ID gibt es', async () => {
    for (const ziel of bau().ziele) {
        const s = bau();
        assert.equal(await ausfuehren(s, 'ziel_oeffnen', { ziel }), true, ziel);
        assert.ok(s.ablauf.length, ziel);
    }
    for (const [, id] of block.matchAll(/sprachKlick\('([^']+)'\)/g)) assert.ok(html.includes(`id="${id}"`), id);
    for (const t of ['erzaehlen', 'gruppen', 'alltag', 'sonos', 'concertify', 'readfree', 'orbit']) assert.ok(html.includes(`id="${t}-close"`), t);
});

test('unbekannte Ziele bleiben ohne Wirkung', async () => {
    for (const ziel of ['loeschen', 'constructor', '__proto__', undefined]) {
        const s = bau({ fenster: ['a'] });
        assert.equal(await ausfuehren(s, 'ziel_oeffnen', { ziel }), false);
        assert.deepEqual(s.ablauf, []);
    }
});

test('offene Fenster gehen vor dem Öffnen zu, das oberste zuerst', async () => {
    const s = bau({ fenster: ['unten', 'oben'] });
    await ausfuehren(s, 'ziel_oeffnen', { ziel: 'sonos' });
    assert.deepEqual(s.ablauf, ['zu oben', 'zu unten', 'tab sonos']);
    const menue = bau({ menueOffen: true });
    await ausfuehren(menue, 'ziel_oeffnen', { ziel: 'sonos' });
    assert.deepEqual(menue.ablauf, ['klick seitenmenue-schliessen', 'tab sonos']);
    for (const [aktion, parameter] of [['chat_oeffnen', {}], ['tab_oeffnen', { ziel: 'alltag' }]]) {
        const alt = bau({ fenster: ['gedaechtnis'] });
        assert.equal(await ausfuehren(alt, aktion, parameter), true);
        assert.ok(alt.ablauf.includes('zu gedaechtnis'), aktion);
    }
});

test('schließen: Menü vor Fenster vor Bereich, im Chat nichts', async () => {
    for (const [lage, erwartet] of [
        [{ menueOffen: true, fenster: ['a'] }, 'klick seitenmenue-schliessen'],
        [{ tab: 'alltag', fenster: ['a', 'b'] }, 'zu b'],
        [{ tab: 'alltag' }, 'klick alltag-close'],
    ]) {
        const s = bau(lage);
        assert.equal(await ausfuehren(s, 'schliessen'), true);
        assert.deepEqual(s.ablauf, [erwartet]);
    }
    const s = bau();
    assert.equal(await ausfuehren(s, 'schliessen'), false);
});

test('Eintrag wird nur vorbereitet, gespeichert erst nach Bestätigung', async () => {
    const s = bau();
    assert.equal(await ausfuehren(s, 'alltag_vorbereiten', { text: '14 Uhr Spaziergang' }), true);
    assert.deepEqual(s.ablauf, ['tab alltag', 'alltag normal 0', 'text 14 Uhr Spaziergang']);
    assert.equal(await ausfuehren(bau(), 'alltag_eintragen'), false, 'leeres Feld');
    const verdeckt = bau({ felder: { 'alltag-text': 'x' }, verdeckt: ['alltag-senden'] });
    assert.equal(await ausfuehren(verdeckt, 'alltag_eintragen'), false);
    const bereit = bau({ felder: { 'alltag-text': 'x' } });
    assert.equal(await ausfuehren(bereit, 'alltag_eintragen'), true);
    assert.deepEqual(bereit.ablauf, ['klick alltag-senden']);
});

test('Erinnerung landet als „Merk dir“ im Chat, absenden erst auf Zuruf', async () => {
    const erzaehlen = bau({ tab: 'erzaehlen', fenster: ['gedaechtnis'] });
    assert.equal(await ausfuehren(erzaehlen, 'notiz_hinzufuegen', { text: 'x', art: 'erinnerung' }), true);
    assert.deepEqual(erzaehlen.ablauf, ['zu gedaechtnis', 'tab chat']);
    assert.equal(erzaehlen.dom.input.value, 'Merk dir: x');
    const s = bau({ tab: 'alltag' });
    assert.equal(await ausfuehren(s, 'absenden'), false);
    assert.equal(await ausfuehren(s, 'notiz_hinzufuegen', { text: 'Rad reparieren', art: 'erinnerung' }), true);
    assert.equal(s.dom.input.value, 'Merk dir: Rad reparieren');
    assert.ok(!s.ablauf.includes('klick send-btn'));
    assert.equal(await ausfuehren(s, 'absenden'), true);
    assert.ok(s.ablauf.includes('klick send-btn'));
});

test('im Telefonmodus passiert auf dem Bildschirm nichts', async () => {
    const s = bau();
    s.window.liveVoiceClient = { carMode: true, isCallActive: true };
    assert.equal(await ausfuehren(s, 'ziel_oeffnen', { ziel: 'sonos' }), false);
    assert.deepEqual(s.ablauf, []);
});
