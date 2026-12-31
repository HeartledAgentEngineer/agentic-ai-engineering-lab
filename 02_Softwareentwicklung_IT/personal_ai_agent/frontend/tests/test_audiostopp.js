const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const src = require('node:fs').readFileSync(__dirname + '/../app.js', 'utf8');
const klasse = src.match(/class LiveVoiceClient[\s\S]*?\n\}/)[0];
const warten = () => new Promise(ok => setImmediate(ok));
function probe() {
    const ausgaben = [];
    let ok, nein;
    const offen = new Promise((resolve,reject) => { ok = resolve; nein = reject; });
    class Audio { play() { return offen; } pause() {} }
    const Client = vm.runInNewContext('(' + klasse + ')', {Audio, window: {Audio}, speakResponse: () => ausgaben.push('Ersatz')});
    const c = Object.assign(Object.create(Client.prototype), {
        isCallActive:true, audioQueue:[{audioB64:'AA==',sentence:'Probe'}],
        _base64ZuArrayBuffer: () => new ArrayBuffer(1), _base64ZuBlobUrl: () => 'blob:test',
        _audioUrlFreigeben() {}, updateDiagnoseUi() {}, _fehlerZeigen() {},
        audioContext: {decodeAudioData: () => offen, createBufferSource: () => ({connect(){},start(){ausgaben.push('Ton');}})}
    });
    return {c, ok, nein, ausgaben};
}
for (const fehler of [false,true]) test('Alte Dekodierung nach Stopp: ' + (fehler?'Fehler':'Erfolg'), async () => {
    const {c,ok,nein,ausgaben} = probe();
    c._playViaHtmlAudio = () => ausgaben.push('Ersatz');
    c._playNextInQueue();
    c.stopPlaybackImmediately();
    c.state = 'listening';
    const neu = c._currentSourceNode = {};
    if (fehler) nein(new Error('Probe')); else ok({});
    await warten();
    assert.deepEqual(ausgaben, []);
    assert.equal(c._currentSourceNode, neu);
});
test('Verspäteter Browserfehler lässt neue Wiedergabe in Ruhe', async () => {
    const {c,nein,ausgaben} = probe();
    c.audioContext = null;
    c._playNextInQueue();
    c.stopPlaybackImmediately();
    const neu = c.currentAudio = {};
    nein(new Error('Probe'));
    await warten();
    assert.equal(c.currentAudio, neu);
    assert.deepEqual(ausgaben, []);
});

for (const fehler of [false,true]) test('Laufende Wiedergabe: ' + (fehler?'Ersatz':'Ton'), async () => {
    const {c,ok,nein,ausgaben} = probe();
    c._playViaHtmlAudio = () => ausgaben.push('Ersatz');
    c._playNextInQueue();
    if (fehler) nein(new Error('Probe')); else ok({});
    await warten();
    assert.deepEqual(ausgaben, [fehler ? 'Ersatz' : 'Ton']);
});
