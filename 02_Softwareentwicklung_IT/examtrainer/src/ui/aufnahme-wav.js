// Wandelt eine Browser-Aufnahme (WebM, MP4 oder OGG) in WAV um.
// Grund: mai-transcribe-2.5 lehnt WebM mit "Format not recognised" ab (#447).

export const WAV_RATE = 16000; // reicht für Sprache und hält die Datei klein
export const WAV_MAX_BYTES = 9.5 * 1024 * 1024; // knapp unter der Servergrenze von 10 MB, gut 5 Minuten

// Samples zwischen -1 und 1 als WAV-Datei mit 16 Bit und einem Kanal.
export function wavAusSamples(samples, rate = WAV_RATE) {
  const view = new DataView(new ArrayBuffer(44 + samples.length * 2));
  const schreibe = (pos, wort) => [...wort].forEach((z, i) => view.setUint8(pos + i, z.charCodeAt(0)));
  schreibe(0, "RIFF");
  view.setUint32(4, view.byteLength - 8, true);
  schreibe(8, "WAVEfmt ");
  view.setUint32(16, 16, true); // Länge des Formatblocks
  view.setUint16(20, 1, true); // PCM, unkomprimiert
  view.setUint16(22, 1, true); // mono
  view.setUint32(24, rate, true);
  view.setUint32(28, rate * 2, true); // Bytes je Sekunde
  view.setUint16(32, 2, true); // Bytes je Sample
  view.setUint16(34, 16, true); // Bit je Sample
  schreibe(36, "data");
  view.setUint32(40, samples.length * 2, true);
  for (let i = 0; i < samples.length; i++) {
    const wert = Math.max(-1, Math.min(1, samples[i]));
    view.setInt16(44 + i * 2, wert < 0 ? wert * 32768 : wert * 32767, true);
  }
  return view.buffer;
}

// Gibt die Aufnahme als WAV zurück, oder das Original, wenn das nicht geht oder zu groß würde.
export async function aufnahmeAlsWav(blob, Kontext = globalThis.OfflineAudioContext) {
  if (!Kontext) return blob;
  try {
    // decodeAudioData rechnet gleich auf die Abtastrate des Kontexts um.
    const audio = await new Kontext(1, 1, WAV_RATE).decodeAudioData(await blob.arrayBuffer());
    if (44 + audio.length * 2 > WAV_MAX_BYTES) return blob;
    const mono = new Float32Array(audio.length);
    for (let k = 0; k < audio.numberOfChannels; k++) {
      const kanal = audio.getChannelData(k);
      for (let i = 0; i < mono.length; i++) mono[i] += kanal[i] / audio.numberOfChannels;
    }
    return new Blob([wavAusSamples(mono, audio.sampleRate)], { type: "audio/wav" });
  } catch {
    return blob;
  }
}
