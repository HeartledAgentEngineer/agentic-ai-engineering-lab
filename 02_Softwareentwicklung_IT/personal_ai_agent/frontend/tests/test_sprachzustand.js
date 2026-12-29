// Sprachmodus: immer sehen, ob Orbi zuhört, versteht, nachdenkt oder spricht (Issue #795). Alles erfunden.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');
const app = fs.readFileSync(path.join(__dirname, '..', 'app.js'), 'utf8').replace(/\r\n/g, '\n');
const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');

function bau(carMode = false) {
    let zeit = 1000, ws;
    const teile = {}, gesendet = [];
    const neu = () => ({ textContent: '', hidden: false, style: {}, setAttribute() {}, classList: { toggle() {} } });
    const sandbox = {
        console, Math, JSON, ArrayBuffer, Uint8Array, Int16Array, Float32Array, Set, Map, encodeURIComponent,
        Date: class extends Date { static now() { return zeit; } }, performance: { now: () => zeit },
        setTimeout: f => { f(); return null; }, clearTimeout() {},
        document: { getElementById: id => (html.includes(`id="${id}"`) ? teile[id] ??= neu() : null) },
        WebSocket: class { constructor() { ws = this; this.readyState = 1; } send(m) { if (typeof m === 'string') gesendet.push(JSON.parse(m)); } close() {} },
        state: { webSearch: 'auto' },
    };
    sandbox.WebSocket.OPEN = 1;
    const von = app.indexOf('class LiveVoiceClient');
    const start = app.lastIndexOf('function berechneRmsPegelFloat32', von);
    const ende = app.indexOf('\n}\n', von) + 3;
    vm.runInNewContext(app.slice(start, ende) + '\nthis.LiveVoiceClient = LiveVoiceClient;', sandbox);
    const c = new sandbox.LiveVoiceClient();
    c.carMode = carMode;
    c.isCallActive = true;
    c.connect('sitzung', 'conv_test');
    ws.onopen();
    c.updateDiagnoseUi('idle', 0);
    const bild = (wert, n) => { for (let i = 0; i < n; i++) { zeit += 20; c.processPcmFrame20ms(new Float32Array(320).fill(wert), new ArrayBuffer(640)); } };
    return {
        c, bild, gesendet, sandbox, sagt: m => ws.onmessage({ data: JSON.stringify(m) }), getrennt: () => ws.onclose(),
        zeigt: id => teile[id]?.textContent, warte: ms => { zeit += ms; },
        frage() { bild(0.3, 20); bild(0, 80); },
    };
}

for (const [car, id] of [[false, 'live-voice'], [true, 'car-call']]) {
    test(`Zustände von der Frage bis zur Antwort (${id})`, () => {
        const s = bau(car);
        assert.match(s.zeigt(`${id}-state`), /Hört zu/);
        s.bild(0.3, 20);
        assert.match(s.zeigt(`${id}-state`), /Hört dich/);
        s.bild(0, 80);
        assert.match(s.zeigt(`${id}-state`), /Versteht dich/);
        s.sagt({ type: 'transcript', text: 'Wann ist Konzert?' });
        s.sagt({ type: 'state_change', state: 'thinking' });
        assert.match(s.zeigt(`${id}-state`), /Denkt nach/);
        s.warte(4000);
        s.bild(0, 10);
        assert.match(s.zeigt(`${id}-sekunden`), /^[45] s$/);
        s.sagt({ type: 'state_change', state: 'speaking' });
        assert.match(s.zeigt(`${id}-state`), /Spricht/);
        assert.equal(s.zeigt(`${id}-sekunden`), '');
    });
}

test('die neue Frage steht sofort da, die alte Antwort verdeckt sie nicht', () => {
    const s = bau();
    s.sagt({ type: 'llm_sentence', sentence: 'Alte Antwort.' });
    s.frage();
    s.sagt({ type: 'transcript', text: 'Neue Frage?' });
    assert.equal(s.zeigt('live-voice-frage'), 'Du: Neue Frage?');
    assert.equal(s.zeigt('live-voice-hinweis'), '');
    assert.equal(s.zeigt('car-call-agent'), 'Orbi: …');
});

test('nach „Ich schaue nach“ denkt Orbi weiter, erst danach hört er wieder zu', () => {
    const s = bau();
    s.frage();
    s.sagt({ type: 'transcript', text: 'Wann ist Konzert?' });
    s.c.state = 'speaking';
    s.c._playNextInQueue();                                   // Zwischensatz fertig gespielt
    assert.equal(s.c.state, 'thinking');
    s.sagt({ type: 'turn_done' });
    assert.equal(s.c.state, 'idle');
});

test('Geräusch beim Nachdenken bricht nichts ab, getrennte Verbindung denkt nicht weiter', () => {
    const s = bau();
    let abbruch = 0;
    s.c.sendInterrupt = () => { abbruch++; };
    s.frage();
    s.bild(0.3, 30);
    assert.equal(abbruch, 0);
    assert.equal(s.c.state, 'thinking');
    s.c._userHangup = true;
    s.getrennt();
    assert.equal(s.c.state, 'idle');
});

test('der Schalter „Web“ gilt auch im Gespräch, beim Verbinden und beim Umschalten (#875)', () => {
    const s = bau();
    const web = () => s.gesendet.filter(m => m.web_search).map(m => m.web_search);
    assert.deepEqual(web(), ['auto']);
    assert.ok(s.gesendet.findIndex(m => m.web_search) < s.gesendet.findIndex(m => m.type === 'greet'));
    s.sandbox.state.webSearch = 'off';
    s.c.webSchalterSenden();
    assert.deepEqual(web(), ['auto', 'off']);
    assert.match(app.slice(app.indexOf('function setWebSearch'), app.indexOf('function naechsterWebModus')), /webSchalterSenden/);
});

test('ein lautes Geräusch wird als solches gemeldet, der Stopp-Knopf bricht wirklich ab (#875)', () => {
    const s = bau();
    s.c.sendInterrupt('laut');
    s.c.manualBargeIn();
    assert.deepEqual(s.gesendet.filter(m => m.type === 'interrupt'), [{ type: 'interrupt', grund: 'laut' }, { type: 'interrupt' }]);
    const laut = app.slice(app.indexOf('processPcmFrame20ms(float32Frame320'), app.indexOf('// 2. VAD-Gating mit'));
    assert.match(laut, /sendInterrupt\('laut'\)/);
});
