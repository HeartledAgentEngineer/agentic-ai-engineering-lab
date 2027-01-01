const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');
const support = fs.readFileSync(path.join(__dirname, 'test_orbi_sprachchat.js'), 'utf8');
const env = { __dirname, console, Buffer, URLSearchParams, setTimeout, clearTimeout, setInterval, clearInterval,
    require: id => id === 'node:test' ? { test() {} } : require(id) };
vm.runInNewContext(support + '\nthis.hilfen = {baueSandbox, ladeLiveVoiceClient};', env);

function baue({mikrofon = true, native = true} = {}) {
    const signale = [];
    const sandbox = env.hilfen.baueSandbox({
        fetch: async () => ({ok:true, json:async () => ({session_id:'synthetisch-app'})}),
        navigator: mikrofon ? {mediaDevices:{getUserMedia: () => new Promise(() => {})}} : {},
        window: native ? {orbiAnrufAudioPort:{postMessage: wort => signale.push(wort)}} : {},
    });
    env.hilfen.ladeLiveVoiceClient(sandbox);
    return { client:new sandbox.LiveVoiceClient(), signale, sandbox };
}

test('Telefonmodus startet und beendet Android-Audio', () => {
    const {client, signale} = baue();
    client.startCall({carMode:true});
    assert.deepEqual(signale, ['start']);
    client.stopCall();
    assert.deepEqual(signale, ['start','stop']);
});

test('Normaler Sprachchat fordert keinen Anruf-Audiomodus an', () => {
    const {client, signale} = baue();
    client.startCall({carMode:false});
    assert.deepEqual(signale, []);
    client.stopCall();
});

test('Ohne Mikrofon wird der native Audiomodus freigegeben', async () => {
    const {client, signale} = baue({mikrofon:false});
    await client.startCall({carMode:true});
    assert.deepEqual(signale,['start','stop']);
    client.stopCall();
});

test('Browser ohne nativen Kanal behält den bisherigen Ablauf', () => {
    const {client} = baue({native:false});
    assert.doesNotThrow(() => client.startCall({carMode:true}));
    assert.doesNotThrow(() => client.stopCall());
});

test('Frage nach dem Weckwort geht nach dem Verbinden genau einmal raus, ohne Begrüßung', () => {
    const {client, sandbox} = baue();
    const gesendet = [];
    client.startCall({carMode:true, frage:new ArrayBuffer(1300)});
    client.ws = {readyState:sandbox.WebSocket ? sandbox.WebSocket.OPEN : 1, send: d => gesendet.push(typeof d === 'string' ? JSON.parse(d).type : d.byteLength), close() {}};
    client.isConnected = true;
    assert.equal(client._greetSent, true);
    client._ersteFrageSenden();
    assert.deepEqual(gesendet, [640, 640, 'speech_end']);
    assert.equal(client._ersteFrage, null);
    assert.equal(client.state, 'thinking');
    client.stopCall();
});

test('Gesprächsausgang folgt Android und verschwindet nach Auflegen', () => {
    const {client, sandbox} = baue();
    const feld = {};
    const vorher = sandbox.document.getElementById.bind(sandbox.document);
    sandbox.document.getElementById = id => id === 'car-call-ausgang' ? feld : vorher(id);
    client.startCall({carMode:true});
    const port = sandbox.window.orbiAnrufAudioPort;
    const melden = port.onmessage;
    assert.equal(feld.hidden, true);
    melden({data:'ausgang:bluetooth'});
    assert.match(feld.textContent, /Bluetooth/);
    melden({data:'ausgang:lautsprecher'});
    assert.match(feld.textContent, /Lautsprecher/);
    melden({data:'ausgang:Testname'});
    assert.equal(feld.hidden, true);
    assert.equal(feld.textContent, '');
    melden({data:'ausgang:kabel'});
    client.stopCall();
    melden({data:'ausgang:bluetooth'});
    assert.equal(port.onmessage, null);
    assert.equal(feld.hidden, true);
});
