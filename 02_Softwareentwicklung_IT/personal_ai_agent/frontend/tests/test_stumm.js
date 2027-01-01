const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const read = name => require('node:fs').readFileSync(__dirname + '/../' + name, 'utf8');
const Client = vm.runInNewContext('(' + read('app.js').match(/class LiveVoiceClient[\s\S]*?\n\}/)[0] + ')');

test('Stumm trennt angefangene Tonblöcke und Vorlauf auch bei schnellem Umschalten', () => {
    const anfragen = [];
    const c = Object.assign(Object.create(Client.prototype), {
        workletNode: {port: {postMessage: m => anfragen.push(m)}},
        _sampleBuffer: [12], _preRollPcm16: [34], speakingSpeechFrames: 8,
        _autoUiAktualisieren() {}, updateDiagnoseUi() {}
    });
    const ton = new Float32Array([0.5]);
    assert.ok(c._tonblockErlaubt(ton));
    c.toggleMute();
    assert.equal(c._sampleBuffer.length + c._preRollPcm16.length + c.speakingSpeechFrames, 0);
    assert.ok(!c._tonblockErlaubt(ton));
    c.toggleMute();
    assert.ok(!c._tonblockErlaubt(ton));
    c.toggleMute();
    c.toggleMute();
    assert.equal(anfragen.length, 2);
    assert.ok(!c._tonblockErlaubt(anfragen[0]));
    assert.ok(!c._tonblockErlaubt(ton));
    assert.ok(!c._tonblockErlaubt(anfragen[1]));
    assert.ok(c._tonblockErlaubt(ton));
});

test('Audiobaustein sendet die Freigabe zwischen alten und neuen Tonwerten', () => {
    const aus = [];
    let Recorder;
    vm.runInNewContext(read('pcm-recorder.js'), {
        AudioWorkletProcessor: class { constructor() { this.port = {postMessage: m => aus.push(m)}; } },
        registerProcessor: (_, typ) => { Recorder = typ; }
    });
    const r = new Recorder();
    r.process([[[1]]]);
    r.port.onmessage({data: {freigabe: 7}});
    r.process([[[2]]]);
    assert.deepEqual(aus.map(m => m.freigabe ?? m[0]), [1, 7, 2]);
});