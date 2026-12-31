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
    assert.ok(htmlSrc.includes('android_steuerung.js?v=20261231C'));
    const m = htmlSrc.match(/app\.js\?v=(\d{8}[A-Z])/);
    assert.ok(m && m[1] >= '20261231F');
});
