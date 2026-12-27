import test from "node:test";
import assert from "node:assert/strict";
import { sttKette } from "../server.mjs";

// Es werden nur erfundene Schlüsselnamen genutzt, kein Netzzugriff.
test("Spracheingabe: mai-transcribe-2.5 steht vorn, Whisper turbo ist der Ausweich (#447)", () => {
  const kette = sttKette({ openrouterKey: "test-or" });
  assert.deepEqual(kette.map((s) => s.model), [
    "microsoft/mai-transcribe-2.5",
    "openai/whisper-large-v3-turbo"
  ]);
  assert.ok(kette.every((s) => s.url.startsWith("https://openrouter.ai/")));
});

test("Spracheingabe: das abgeschaltete mai-transcribe-1.5 wird nie angefragt (#447)", () => {
  const kette = sttKette({ openrouterKey: "test-or", groqKey: "test-groq", openaiKey: "test-oa" });
  assert.ok(kette.every((s) => s.model !== "microsoft/mai-transcribe-1.5"));
  assert.deepEqual(kette.map((s) => s.provider), ["openrouter:mai-2.5", "openrouter:turbo", "groq", "openai"]);
});

test("Spracheingabe: ohne Schlüssel bleibt die Kette leer", () => {
  assert.deepEqual(sttKette({}), []);
});
