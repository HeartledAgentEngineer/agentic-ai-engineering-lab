const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const { test } = require('node:test');

const appSrc = fs.readFileSync(path.resolve(__dirname, '../app.js'), 'utf8');

function extrahiere(name) {
    const re = new RegExp('(?:async\\s+)?function\\s+' + name + '\\s*\\([\\s\\S]*?\\n\\}');
    const m = appSrc.match(re);
    if (!m) throw new Error('Funktion nicht gefunden: ' + name);
    return m[0];
}

function extrahiereKlasse(name) {
    const re = new RegExp('class\\s+' + name + '[\\s\\S]*?\\n\\}');
    const m = appSrc.match(re);
    if (!m) throw new Error('Klasse nicht gefunden: ' + name);
    return m[0];
}

function baueSandbox(extra) {
    const sandbox = Object.assign({
        console,
        setTimeout,
        clearTimeout,
        setInterval,
        clearInterval,
        Date,
        Math,
        JSON,
        Promise,
        Array,
        Object,
        String,
        Number,
        Boolean,
        Error,
        RegExp,
        Map,
        Set,
        URLSearchParams,
        fetch: async () => ({ ok: false, status: 500, json: async () => ({}) }),
        document: { getElementById: () => null, querySelectorAll: () => [], addEventListener: () => {} },
        window: {},
        localStorage: { getItem: () => null, setItem: () => {} },
        navigator: {},
        location: { protocol: 'http:', host: 'localhost:8000', search: '' },
        WebSocket: class { constructor() { this.readyState = 1; } send() {} close() {} },
        AudioContext: function () {},
        AudioWorkletNode: function () {},
        Blob: function () {},
        URL: { createObjectURL: () => 'blob:x', revokeObjectURL: () => {} },
        atob: (s) => Buffer.from(s, 'base64').toString('binary'),
        Buffer,
        API_BASE: 'http://localhost:8000',
        setMicStatus: () => {},
    }, extra || {});
    sandbox.window = sandbox.window || {};
    sandbox.globalThis = sandbox;
    return sandbox;
}

function ladeAktionen(sandbox) {
    const code = [
        extrahiere('appAktionAusfuehren'),
        extrahiere('appSprachbefehlAusfuehren'),
        'this.appAktionAusfuehren = appAktionAusfuehren;',
        'this.appSprachbefehlAusfuehren = appSprachbefehlAusfuehren;',
    ].join('\n');
    vm.createContext(sandbox);
    vm.runInContext(code, sandbox);
    return sandbox;
}

function ladeLiveVoiceClient(sandbox) {
    const code = [
        extrahiere('berechneRmsPegelFloat32'),
        extrahiere('pcmFloat32ZuInt16_16k'),
        extrahiereKlasse('LiveVoiceClient'),
        'this.LiveVoiceClient = LiveVoiceClient;',
    ].join('\n');
    vm.createContext(sandbox);
    vm.runInContext(code, sandbox);
    return sandbox;
}

async function testTabOeffnen() {
    const tabs = [];
    const sandbox = baueSandbox({
        window: { appAktiviereTab: (t) => tabs.push(t) },
    });
    ladeAktionen(sandbox);
    for (const ziel of ['chat', 'alltag', 'gruppen', 'erzaehlen']) {
        tabs.length = 0;
        const ok = await sandbox.appAktionAusfuehren({ aktion: 'tab_oeffnen', parameter: { ziel } });
        assert.strictEqual(ok, true, 'tab_oeffnen ' + ziel + ' liefert true');
        assert.deepStrictEqual(tabs, [ziel], 'tab_oeffnen ' + ziel + ' aktiviert Tab');
    }
    tabs.length = 0;
    const unbekannt = await sandbox.appAktionAusfuehren({ aktion: 'tab_oeffnen', parameter: { ziel: 'unbekannt' } });
    assert.strictEqual(unbekannt, false, 'unbekanntes Ziel liefert false');
    assert.deepStrictEqual(tabs, [], 'unbekanntes Ziel fuehrt nichts aus');
}

async function testTelefonmodusKeineNavigation() {
    const tabs = [];
    const sandbox = baueSandbox({
        window: { appAktiviereTab: (t) => tabs.push(t) },
    });
    ladeAktionen(sandbox);
    sandbox.window.liveVoiceClient = { carMode: true, isCallActive: true };
    const ok = await sandbox.appAktionAusfuehren({ aktion: 'tab_oeffnen', parameter: { ziel: 'chat' } });
    assert.strictEqual(ok, false, 'Telefonmodus fuehrt keine Navigation aus');
    assert.deepStrictEqual(tabs, [], 'Telefonmodus aktiviert keinen Tab');
}

function testChatMessageWeiterreichen() {
    const sandbox = baueSandbox();
    ladeLiveVoiceClient(sandbox);
    const client = new sandbox.LiveVoiceClient();
    const gesehen = [];
    client.onChatMessage = (msg) => gesehen.push(msg);
    client.connect('synthetisch-chat');
    client.isConnected = true;
    const nachricht = { type: 'chat_message', message_id: 'm1', role: 'user', content: 'Hallo', conversation_id: 'conv_main' };
    client.ws.onmessage({ data: JSON.stringify(nachricht) });
    client.ws.onmessage({ data: JSON.stringify(nachricht) });
    assert.strictEqual(gesehen.length, 1, 'doppelte message_id wird nur einmal weitergereicht');
    assert.strictEqual(gesehen[0].content, 'Hallo');
}

function testTranscriptErzeugtKeineZusatzChatnachricht() {
    const sandbox = baueSandbox();
    ladeLiveVoiceClient(sandbox);
    const client = new sandbox.LiveVoiceClient();
    const gesehen = [];
    client.onChatMessage = (msg) => gesehen.push(msg);
    client.connect('synthetisch-transkript');
    client.isConnected = true;
    client.ws.onmessage({ data: JSON.stringify({ type: 'transcript', text: 'Hallo' }) });
    client.ws.onmessage({ data: JSON.stringify({ type: 'llm_sentence', sentence: 'Antwort' }) });
    client.ws.onmessage({ data: JSON.stringify({ type: 'tts_audio', audio_b64: 'AAAA', sentence: 'Antwort' }) });
    assert.strictEqual(gesehen.length, 0, 'transcript/llm_sentence/tts_audio erzeugen keine Chatnachricht');
}

function uhrSandbox() {
    let zeit = 0, nummer = 0;
    const timer = new Map();
    const setzen = (fn, delay = 0) => { const id = ++nummer; timer.set(id, { fn, faellig: zeit + Number(delay) }); return id; };
    const loeschen = id => timer.delete(id);
    class TestDatum extends Date { static now() { return zeit; } }
    const el = { textContent: '', hidden: false, style: {}, dataset: {}, setAttribute() {}, classList: { toggle() {}, add() {}, remove() {} } };
    const sandbox = baueSandbox({ Date: TestDatum, performance: { now: () => zeit }, setTimeout: setzen, clearTimeout: loeschen });
    sandbox.window.setTimeout = setzen;
    sandbox.window.clearTimeout = loeschen;
    sandbox.document.getElementById = id => id === 'live-voice-state' ? el : null;
    function weiter(ms) {
        const ende = zeit + ms;
        let schritte = 0;
        while (true) {
            const naechster = [...timer.entries()].filter(([, t]) => t.faellig <= ende).sort((a, b) => a[1].faellig - b[1].faellig)[0];
            if (!naechster) break;
            assert.ok(++schritte < 1000, 'Status-Timer darf nicht endlos laufen');
            zeit = naechster[1].faellig;
            timer.delete(naechster[0]);
            naechster[1].fn();
        }
        zeit = ende;
    }
    ladeLiveVoiceClient(sandbox);
    const client = new sandbox.LiveVoiceClient();
    client.isCallActive = true;
    return { client, el, weiter };
}

function testStatusanzeigeHaelt600msUndZeigtNeuestenZustand() {
    const s = uhrSandbox();
    s.client.updateDiagnoseUi('listening', 0.1);
    const ersterText = s.el.textContent;
    s.client.updateDiagnoseUi('thinking', 0.1);
    assert.strictEqual(s.client.state, 'thinking', 'Kernzustand aendert sich sofort');
    assert.strictEqual(s.el.textContent, ersterText, 'Statusanzeige haelt mindestens 600ms');
    s.weiter(300);
    s.client.updateDiagnoseUi('speaking', 0.1);
    assert.strictEqual(s.client.state, 'speaking');
    s.weiter(299);
    assert.strictEqual(s.el.textContent, ersterText);
    s.weiter(1);
    const referenz = uhrSandbox();
    referenz.client.updateDiagnoseUi('speaking', 0.1);
    referenz.weiter(600);
    assert.strictEqual(s.el.textContent, referenz.el.textContent, 'letzter Zustand statt Zwischenzustand wird angezeigt');
    assert.notStrictEqual(s.el.textContent, ersterText);
}

function testAuflegenCanceltStatusanzeige() {
    const s = uhrSandbox();
    s.client.updateDiagnoseUi('listening', 0.1);
    s.client.updateDiagnoseUi('thinking', 0.1);
    s.client.stopCall();
    const nachAuflegen = s.el.textContent;
    s.weiter(2000);
    assert.strictEqual(s.el.textContent, nachAuflegen, 'kein alter Status nach Auflegen');
}

test('Navigation nutzt nur erlaubte Ziele und respektiert Telefonmodus', async () => {
    await testTabOeffnen();
    await testTelefonmodusKeineNavigation();
});
test('Chat-Ereignisse werden einmal gespiegelt, andere Sprachframes nicht', () => {
    testChatMessageWeiterreichen();
    testTranscriptErzeugtKeineZusatzChatnachricht();
});
test('Anzeige entprellt, Kernzustand und letzter Zustand bleiben korrekt', testStatusanzeigeHaelt600msUndZeigtNeuestenZustand);
test('Auflegen beendet ausstehende Statuswechsel', testAuflegenCanceltStatusanzeige);
