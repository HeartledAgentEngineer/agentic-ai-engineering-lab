const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const src = require('node:fs').readFileSync(__dirname + '/../app.js', 'utf8');
const klasse = src.match(/class LiveVoiceClient[\s\S]*?\n\}/)[0];
const warten = () => new Promise(ok => setImmediate(ok));
function spur() {
    const t = new EventTarget();
    t.stop = () => { t.gestoppt = true; };
    t.ende = () => t.dispatchEvent(new Event('ended'));
    return { t, getTracks: () => [t], getAudioTracks: () => [t] };
}
function probe(state = 'granted', pause = false) {
    const navigator = {permissions: {query: async () => ({state})}};
    const Client = vm.runInNewContext('(' + klasse + ')', {navigator});
    const alt = spur(), neu = spur();
    const c = Object.assign(Object.create(Client.prototype), {
        isCallActive: true, audioStream: alt, versuche: 0,
        audioContext: {createMediaStreamSource: () => ({connect: () => c.verbunden = true})},
        sourceNode: {disconnect() {}},
        stopCall() { this.isCallActive = false; },
        _fehlerZeigen(text) { this.fehler = text; }
    });
    c._spurUeberwachen(alt, () => c.isCallActive, async () => {
        c.versuche++;
        if (pause) await new Promise(ok => c.weiter = ok);
        return neu;
    });
    return {c, alt, neu};
}
test('Spur einmal ersetzen, beim zweiten Ausfall sichtbar beenden', async () => {
    const {c,alt,neu} = probe();
    alt.t.ende();
    await warten();
    assert.equal(c.audioStream, neu);
    assert.ok(c.verbunden && c.isCallActive);
    neu.t.ende();
    assert.equal(c.versuche, 1);
    assert.ok(!c.isCallActive && c.fehler);
});
for (const state of ['denied','prompt','stumm']) {
    test('Keine neue Aufnahme: ' + state, async () => {
        const {c,alt} = probe(state === 'stumm' ? 'granted' : state);
        c.isMuted = state === 'stumm';
        alt.t.ende();
        await warten();
        assert.equal(c.versuche, 0);
        assert.ok(!c.isCallActive && c.fehler);
    });
}
test('Auflegen während Ersatzanforderung stoppt Nachzügler', async () => {
    const {c,alt,neu} = probe('granted', true);
    alt.t.ende();
    await warten();
    c.stopCall();
    c.weiter();
    await warten();
    assert.ok(neu.t.gestoppt && !c.verbunden && !c.fehler);
});

test('Stummschalten während Ersatzanforderung verhindert Anschluss', async () => {
    const {c,alt,neu} = probe('granted', true);
    alt.t.ende();
    await warten();
    c.isMuted = true;
    c.weiter();
    await warten();
    assert.ok(neu.t.gestoppt && !c.verbunden && !c.isCallActive);
});
