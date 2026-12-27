import test from "node:test";
import assert from "node:assert/strict";
import { wavAusSamples, aufnahmeAlsWav, WAV_RATE, WAV_MAX_BYTES } from "../src/ui/aufnahme-wav.js";

const text = (view, start, laenge) =>
  String.fromCharCode(...Array.from({ length: laenge }, (_, i) => view.getUint8(start + i)));

// Ersetzt den Browser-Decoder: liefert feste Kanäle, kein echtes Audio nötig.
const decoder = (kanaele) => class {
  constructor(kanalzahl, laenge, rate) { this.sampleRate = rate; }
  async decodeAudioData() {
    return {
      length: kanaele[0].length,
      numberOfChannels: kanaele.length,
      sampleRate: this.sampleRate,
      getChannelData: (i) => kanaele[i]
    };
  }
};

test("WAV-Kopf und Werte stimmen: 16 Bit, mono, übersteuerte Werte werden begrenzt (#447)", () => {
  const view = new DataView(wavAusSamples(new Float32Array([0, 1, -1, 2]), 16000));
  assert.equal(view.byteLength, 44 + 4 * 2);
  assert.equal(text(view, 0, 4), "RIFF");
  assert.equal(view.getUint32(4, true), view.byteLength - 8);
  assert.equal(text(view, 8, 8), "WAVEfmt ");
  assert.equal(view.getUint16(20, true), 1);
  assert.equal(view.getUint16(22, true), 1);
  assert.equal(view.getUint32(24, true), 16000);
  assert.equal(view.getUint32(28, true), 32000);
  assert.equal(view.getUint16(34, true), 16);
  assert.equal(view.getUint32(40, true), 8);
  assert.deepEqual([0, 1, 2, 3].map((i) => view.getInt16(44 + i * 2, true)), [0, 32767, -32768, 32767]);
});

test("Browseraufnahme wird zu WAV mit 16 kHz, zwei Kanäle werden gemittelt", async () => {
  const webm = new Blob(["egal"], { type: "audio/webm" });
  const wav = await aufnahmeAlsWav(webm, decoder([new Float32Array([1, 0]), new Float32Array([0, 0])]));
  assert.equal(wav.type, "audio/wav");
  const view = new DataView(await wav.arrayBuffer());
  assert.equal(view.getUint32(24, true), WAV_RATE);
  assert.equal(view.getInt16(44, true), 16383);
});

test("Lässt sich die Aufnahme nicht umwandeln, geht das Original raus", async () => {
  const webm = new Blob(["egal"], { type: "audio/webm" });
  const Defekt = class { async decodeAudioData() { throw new Error("defekt"); } };
  assert.equal(await aufnahmeAlsWav(webm, Defekt), webm);
  assert.equal(await aufnahmeAlsWav(webm, undefined), webm);
});

test("Zu lange Aufnahme bleibt im kleineren Original, damit der Server sie annimmt", async () => {
  const webm = new Blob(["egal"], { type: "audio/webm" });
  const lang = new Float32Array(WAV_MAX_BYTES / 2 + 1);
  assert.equal(await aufnahmeAlsWav(webm, decoder([lang])), webm);
});
