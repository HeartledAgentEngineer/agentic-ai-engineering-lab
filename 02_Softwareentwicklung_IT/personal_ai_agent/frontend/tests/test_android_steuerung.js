// test_android_steuerung.js — Bestaetigungs-Karte fuer Android-Steuerung im Frontend (#65).
const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');

const feDir = path.join(__dirname, '..');
const modSrc = fs.readFileSync(path.join(feDir, 'android_steuerung.js'), 'utf8');
const appSrc = fs.readFileSync(path.join(feDir, 'app.js'), 'utf8');
const htmlSrc = fs.readFileSync(path.join(feDir, 'index.html'), 'utf8');

function fakeEl(tag) {
    return {
        tag,
        className: '',
        textContent: '',
        type: '',
        disabled: false,
        style: { cssText: '' },
        attrs: {},
        children: [],
        listeners: {},
        setAttribute(k, v) { this.attrs[k] = v; },
        appendChild(c) { this.children.push(c); return c; },
        addEventListener(ev, fn) { this.listeners[ev] = fn; },
        scrollIntoView(opts) { this.scrolled = opts || true; },
        async click() { if (this.listeners.click) return this.listeners.click(); },
    };
}

function laden({ fetchResult = { ok: true, status: 200, json: async () => ({ status: 'ausgefuehrt', ausgabe: 'ok' }) } } = {}) {
    const fetchCalls = [];
    const tabs = [];
    const chatBox = fakeEl('div');
    const win = { appAktiviereTab: (t) => tabs.push(t) };
    const ctx = {
        window: win,
        API_BASE: '',
        document: {
            createElement: fakeEl,
            getElementById: (id) => (id === 'messages' ? chatBox : null),
        },
        fetch: async (url, opts) => {
            fetchCalls.push({ url, opts });
            return fetchResult;
        },
    };
    vm.runInNewContext(modSrc, ctx);
    return { fn: win.androidSteuernVorschlagen, chatBox, fetchCalls, tabs };
}

test('android_steuerung.js nutzt kein innerHTML und lehnt unbekannte Aktionen ab', () => {
    assert.equal(modSrc.includes('innerHTML'), false);
    const { fn, chatBox, fetchCalls } = laden();
    assert.equal(fn({ unteraktion: 'shell_frei', cmd: 'rm -rf /' }), false);
    assert.equal(fn({ unteraktion: 'lautstaerke_setzen', stufe: 99 }), false);
    assert.equal(chatBox.children.length, 0);
    assert.equal(fetchCalls.length, 0);
});

test('Vorschlag rendert Bestaetigungs-Karte ohne automatischen API-Aufruf; wechselt zu Chat; Abbrechen sendet nichts', async () => {
    const { fn, chatBox, fetchCalls, tabs } = laden();
    const ok = fn({ unteraktion: 'lautstaerke_setzen', stream: 'medien', stufe: 8 });
    assert.equal(ok, true);
    assert.equal(chatBox.children.length, 1);
    assert.deepEqual(tabs, ['chat']);
    assert.ok(chatBox.children[0].scrolled);
    assert.equal(fetchCalls.length, 0);

    const karte = chatBox.children[0];
    const status = karte.children.find((c) => c.className === 'android-steuern-status');
    const knopfZeile = karte.children[2];
    const okBtn = knopfZeile.children.find((c) => c.className === 'android-steuern-ok');
    const abbrBtn = knopfZeile.children.find((c) => c.className === 'android-steuern-abbruch');

    await abbrBtn.click();
    assert.equal(fetchCalls.length, 0);
    assert.ok(status.textContent.includes('Abgebrochen'));
    assert.equal(okBtn.disabled, true);
    assert.equal(abbrBtn.disabled, true);
});

test('Klick auf Ausfuehren sendet POST /api/android/aktion mit bestaetigt=true (kein Doppelklick)', async () => {
    const { fn, chatBox, fetchCalls } = laden();
    assert.equal(fn({ unteraktion: 'musik_steuern', befehl: 'weiter' }), true);
    const karte = chatBox.children[0];
    const status = karte.children.find((c) => c.className === 'android-steuern-status');
    const okBtn = karte.children[2].children.find((c) => c.className === 'android-steuern-ok');

    await okBtn.click();
    await okBtn.click(); // Doppelklick darf keinen zweiten Aufruf ausloesen
    assert.equal(fetchCalls.length, 1);
    assert.equal(fetchCalls[0].url, '/api/android/aktion');
    assert.equal(fetchCalls[0].opts.method, 'POST');
    assert.equal(fetchCalls[0].opts.headers['Content-Type'], 'application/json');
    const body = JSON.parse(fetchCalls[0].opts.body);
    assert.deepEqual(body, {
        aktion: 'musik_steuern',
        parameter: { befehl: 'weiter' },
        bestaetigt: true,
    });
    assert.ok(status.textContent.includes('Ausgeführt'));
});

test('app.js verdrahtet android_steuern und index.html enthaelt #messages + android_steuerung.js', () => {
    assert.ok(appSrc.includes("if (name === 'android_steuern') return window.androidSteuernVorschlagen?.(p) === true;"));
    assert.ok(htmlSrc.includes('id="messages"'));
    assert.ok(htmlSrc.includes('android_steuerung.js?v=20261231E'));
    const m = htmlSrc.match(/app\.js\?v=(\d{8}[A-Z])/);
    assert.ok(m && m[1] >= '20261231F');
});

test('Protokoll-Schaltflaeche laedt rein lesend GET /api/android/protokoll und rendert Eintraege per textContent', async () => {
    const { fn, chatBox, fetchCalls } = laden({
        fetchResult: {
            ok: true,
            status: 200,
            json: async () => ({
                ok: true,
                anzahl: 1,
                eintraege: [{ zeit: '2026-12-31T22:00:00Z', aktion: 'lautstaerke_lesen', status: 'ausgefuehrt', ziel: '127.0.0.1:5555' }],
            }),
        },
    });
    assert.equal(fn({ unteraktion: 'helligkeit_setzen', wert: 120 }), true);
    const karte = chatBox.children[0];
    const knopfZeile = karte.children[2];
    const abbrBtn = knopfZeile.children.find((c) => c.className === 'android-steuern-abbruch');
    const protBtn = knopfZeile.children.find((c) => c.className === 'android-steuern-protokoll-btn');
    const protListe = karte.children.find((c) => c.className === 'android-steuern-protokoll');

    await abbrBtn.click(); // Auch nach Abbrechen bleibt Protokoll einsehbar
    await protBtn.click();
    assert.equal(fetchCalls.length, 1);
    assert.equal(fetchCalls[0].url, '/api/android/protokoll?limit=10');
    assert.equal(fetchCalls[0].opts.method, 'GET');
    assert.equal(protListe.children.length, 1);
    assert.ok(protListe.children[0].textContent.includes('lautstaerke_lesen'));
    assert.ok(protListe.children[0].textContent.includes('ausgefuehrt'));
});

test('Protokoll-Ansicht meldet leeres Protokoll und HTTP-Fehler ehrlich', async () => {
    const leer = laden({
        fetchResult: { ok: true, status: 200, json: async () => ({ ok: true, anzahl: 0, eintraege: [] }) },
    });
    assert.equal(leer.fn({ unteraktion: 'musik_steuern', befehl: 'stopp' }), true);
    const k1 = leer.chatBox.children[0];
    await k1.children[2].children.find((c) => c.className === 'android-steuern-protokoll-btn').click();
    assert.ok(k1.children.find((c) => c.className === 'android-steuern-protokoll').children[0].textContent.includes('Noch keine Android-Aktionen'));

    const fehler = laden({
        fetchResult: { ok: false, status: 500, json: async () => ({ detail: 'Fehler' }) },
    });
    assert.equal(fehler.fn({ unteraktion: 'musik_steuern', befehl: 'stopp' }), true);
    const k2 = fehler.chatBox.children[0];
    await k2.children[2].children.find((c) => c.className === 'android-steuern-protokoll-btn').click();
    assert.ok(k2.children.find((c) => c.className === 'android-steuern-protokoll').children[0].textContent.includes('HTTP 500'));
});

test('ADB-Status-Schaltflaeche prueft rein lesend GET /api/android/status (verbunden, getrennt, Fehler)', async () => {
    const okEnv = laden({
        fetchResult: { ok: true, status: 200, json: async () => ({ status: 'verbunden', ziel: '127.0.0.1:5555' }) },
    });
    assert.equal(okEnv.fn({ unteraktion: 'lautstaerke_setzen', stufe: 5 }), true);
    assert.equal(okEnv.fetchCalls.length, 0); // kein automatischer Aufruf
    const k1 = okEnv.chatBox.children[0];
    await k1.children[2].children.find((c) => c.className === 'android-steuern-status-btn').click();
    assert.equal(okEnv.fetchCalls.length, 1);
    assert.equal(okEnv.fetchCalls[0].url, '/api/android/status');
    assert.equal(okEnv.fetchCalls[0].opts.method, 'GET');
    assert.ok(k1.children.find((c) => c.className === 'android-steuern-status').textContent.includes('ADB verbunden'));

    const offEnv = laden({
        fetchResult: { ok: true, status: 200, json: async () => ({ status: 'getrennt', hinweis: 'nicht erreichbar' }) },
    });
    assert.equal(offEnv.fn({ unteraktion: 'lautstaerke_setzen', stufe: 5, ziel: '192.168.178.156:5555' }), true);
    const k2 = offEnv.chatBox.children[0];
    await k2.children[2].children.find((c) => c.className === 'android-steuern-status-btn').click();
    assert.equal(offEnv.fetchCalls[0].url, '/api/android/status?ziel=192.168.178.156%3A5555');
    assert.ok(k2.children.find((c) => c.className === 'android-steuern-status').textContent.includes('ADB getrennt'));

    const errEnv = laden({
        fetchResult: { ok: false, status: 400, json: async () => ({ detail: 'Ungueltiges Ziel' }) },
    });
    assert.equal(errEnv.fn({ unteraktion: 'lautstaerke_setzen', stufe: 5 }), true);
    const k3 = errEnv.chatBox.children[0];
    await k3.children[2].children.find((c) => c.className === 'android-steuern-status-btn').click();
    assert.ok(k3.children.find((c) => c.className === 'android-steuern-status').textContent.includes('Ungueltiges Ziel'));
});
