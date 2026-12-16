import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, mkdirSync, writeFileSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const originalFetch = globalThis.fetch;
let fetchAufrufe = 0;
globalThis.fetch = () => { fetchAufrufe++; throw new Error("fetch darf in Tests nicht aufgerufen werden"); };
const { keyHolen, inhaltSammeln, modellPruefen, argumenteTrennen, ergebnisText, zeilenNummerieren, istBinaer, main, modellAuswerten, verbrauchText, endegrund, anbieterName, denkenBudget, anfrageKoerper } =
  await import("./pruefe.mjs");

test.after(() => { globalThis.fetch = originalFetch; });

test("Import startet keinen Abruf und setzt keinen Exit-Code", () => {
  assert.equal(process.exitCode, undefined);
  assert.equal(fetchAufrufe, 0);
});

test("main ohne Argumente gibt Exit-Code 2 zurück", async () => {
  assert.equal(await main([]), 2);
});

test("Variablenname wird vor PowerShell geprüft", () => {
  let gestartet = false;
  assert.equal(keyHolen("BAD';Invoke", { ausfuehrenDatei: () => { gestartet = true; return "x"; } }), "");
  assert.equal(gestartet, false);
});

test("ls-files erhält maxBuffer und Binärdateien werden übersprungen", () => {
  const tmp = mkdtempSync(join(tmpdir(), "critic-"));
  try {
    writeFileSync(join(tmp, "text.txt"), Buffer.from("eins\r\nzwei"));
    writeFileSync(join(tmp, "data.bin"), Buffer.from([65, 0, 66]));
    const calls = [];
    const ausfuehren = (cmd, opts) => {
      calls.push({ cmd, opts });
      return cmd.startsWith("git diff") ? "" : `text.txt\ndata.bin\n`;
    };
    const output = inhaltSammeln(["--diff"], { ausfuehren, lesen: (p) => readFileSync(join(tmp, p)) });
    assert.match(output, /1: eins\n2: zwei/);
    assert.doesNotMatch(output, /data\.bin/);
    const lsFiles = calls.find((c) => c.cmd.startsWith("git ls-files"));
    assert.ok(lsFiles, "git ls-files wurde nicht aufgerufen");
    assert.equal(lsFiles.opts.maxBuffer, 20e6);
  } finally { rmSync(tmp, { recursive: true, force: true }); }
});

test("istBinaer erkennt Null-Bytes nur in den ersten 8000 Bytes", () => {
  assert.equal(istBinaer(Buffer.from([65, 0, 66])), true);
  assert.equal(istBinaer(Buffer.from("abc")), false);
  assert.equal(istBinaer(Buffer.concat([Buffer.alloc(8000, 65), Buffer.from([0])])), false);
});

test("CRLF-Zeilen werden nummeriert und -- trennt Dateinamen", () => {
  assert.equal(zeilenNummerieren("a\r\nb"), "1: a\n2: b");
  assert.deepEqual(argumenteTrennen(["--diff", "--", "--datei.js"]), { schalter: ["--diff"], dateien: ["--datei.js"] });
  assert.equal(inhaltSammeln(["--", "--datei.js"], { lesen: () => "a\r\nb" }), "### --datei.js\n1: a\n2: b");
});

test("--diff hinter -- wird als Dateiname gelesen", () => {
  let dateiGelesen = false;
  const inhalt = inhaltSammeln(["--", "--diff"], {
    ausfuehren: () => { throw new Error("darf nicht laufen"); },
    lesen: (pfad) => { assert.equal(pfad, "--diff"); dateiGelesen = true; return "x"; },
  });
  assert.equal(dateiGelesen, true);
  assert.equal(inhalt, "### --diff\n1: x");
});

test("--modell wird nur vor dem Trennzeichen ausgewertet", () => {
  assert.deepEqual(modellAuswerten(["--", "--modell", "a/b"]), {
    modell: "deepseek/deepseek-v4.1-flash",
    argumente: ["--", "--modell", "a/b"],
    fehler: "",
  });
  assert.deepEqual(modellAuswerten(["--modell", "a/b", "f.js"]), {
    modell: "a/b",
    argumente: ["f.js"],
    fehler: "",
  });
});

test("Antwortinhalt akzeptiert String und Textteile, sonst leere Antwort", () => {
  assert.equal(ergebnisText("Text"), "Text");
  assert.equal(ergebnisText([{ text: "a" }, { text: "b" }, { nope: true }]), "a\nb");
  assert.equal(ergebnisText(null), "");
  assert.equal(ergebnisText({}), "");
});

test("Modellkennung lehnt existierende Pfade und Dateiendungen ab", () => {
  const tmp = mkdtempSync(join(tmpdir(), "critic-model-"));
  try {
    const file = join(tmp, "model");
    mkdirSync(file);
    assert.equal(modellPruefen(file), false);
    assert.equal(modellPruefen("docs/file.md"), false);
    assert.equal(modellPruefen("anthropic/claude-haiku-5.5"), true);
  } finally { rmSync(tmp, { recursive: true, force: true }); }
});

test("verbrauchText gibt nur Zahlen aus, fehlende oder fremde Werte als ?", () => {
  assert.equal(
    verbrauchText({ prompt_tokens: 3500, completion_tokens: 32000, completion_tokens_details: { reasoning_tokens: 31990 } }),
    "Eingabe 3500, Ausgabe 32000 (davon Denken 31990), Budget 32000",
  );
  assert.equal(verbrauchText(undefined), "Eingabe ?, Ausgabe ? (davon Denken ?), Budget 32000");
  assert.equal(verbrauchText({ prompt_tokens: "Text statt Zahl" }), "Eingabe ?, Ausgabe ? (davon Denken ?), Budget 32000");
});

test("Abbruch mit finish_reason length nennt den Verbrauch, aber keinen Antworttext (#36)", async () => {
  const tmp = mkdtempSync(join(tmpdir(), "critic-laenge-"));
  const datei = join(tmp, "a.js");
  writeFileSync(datei, "const a = 1;\n");
  const alterKey = process.env.OPENROUTER_API_KEY;
  process.env.OPENROUTER_API_KEY = "test-schluessel";
  const meldungen = [];
  const altesError = console.error;
  console.error = (...teile) => meldungen.push(teile.join(" "));
  globalThis.fetch = async () => new Response(JSON.stringify({
    provider: "Testanbieter",
    choices: [{ finish_reason: "length", message: { content: "", reasoning: "INTERNER DENKTEXT" } }],
    usage: { prompt_tokens: 3500, completion_tokens: 32000, total_tokens: 35500,
             completion_tokens_details: { reasoning_tokens: 31990 } },
  }), { status: 200, headers: { "Content-Type": "application/json" } });
  let code;
  try {
    code = await main([datei]);
  } finally {
    console.error = altesError;
    globalThis.fetch = () => { fetchAufrufe++; throw new Error("fetch darf in Tests nicht aufgerufen werden"); };
    if (alterKey === undefined) delete process.env.OPENROUTER_API_KEY; else process.env.OPENROUTER_API_KEY = alterKey;
    rmSync(tmp, { recursive: true, force: true });
  }
  assert.equal(code, 1);
  const text = meldungen.join("\n");
  assert.match(text, /finish_reason "length", Anbieter Testanbieter/);
  assert.match(text, /Verbrauch: Eingabe 3500, Ausgabe 32000 \(davon Denken 31990\), Budget 32000/);
  assert.doesNotMatch(text, /INTERNER DENKTEXT/);
});

// --- #35: Fehlerpfade geben nur feste Texte und Zahlen aus. Die Marke steht fuer eingesandten Code. ---
const MARKE = 'XQZ-MARKE"); rm -rf /; <code>';

async function lauf(antwort) {
  const tmp = mkdtempSync(join(tmpdir(), "critic-marke-"));
  const datei = join(tmp, "a.js");
  writeFileSync(datei, "const a = 1;\n");
  const alterKey = process.env.OPENROUTER_API_KEY;
  process.env.OPENROUTER_API_KEY = "test-schluessel";
  const ausgaben = [];
  const alt = { error: console.error, log: console.log };
  console.error = (...teile) => ausgaben.push(teile.join(" "));
  console.log = (...teile) => ausgaben.push(teile.join(" "));
  globalThis.fetch = async () => antwort();
  try {
    return { code: await main([datei]), text: ausgaben.join("\n") };
  } finally {
    Object.assign(console, alt);
    globalThis.fetch = () => { fetchAufrufe++; throw new Error("fetch darf in Tests nicht aufgerufen werden"); };
    if (alterKey === undefined) delete process.env.OPENROUTER_API_KEY; else process.env.OPENROUTER_API_KEY = alterKey;
    rmSync(tmp, { recursive: true, force: true });
  }
}

const json = (daten, status = 200) =>
  new Response(JSON.stringify(daten), { status, headers: { "Content-Type": "application/json" } });

test("#35 endegrund und anbieterName lassen nur bekannte oder einfache Werte durch", () => {
  assert.equal(endegrund("length"), "length");
  assert.equal(endegrund(MARKE), "?");
  assert.equal(anbieterName("Ionstream"), "Ionstream");
  assert.equal(anbieterName("Google AI Studio"), "Google AI Studio");
  assert.equal(anbieterName(MARKE), "?");
  assert.equal(anbieterName("x".repeat(41)), "?");
  assert.equal(anbieterName(42), "?");
});

test("#35 git-Fehler nennt nur Befehl und Exit-Code, nie die git-Meldung", () => {
  const optionen = [];
  const ausfuehren = (befehl, opts) => {
    optionen.push(opts);
    const fehler = new Error(`fatal: ${MARKE}`);
    fehler.status = 128;
    fehler.stderr = MARKE;
    throw fehler;
  };
  assert.throws(() => inhaltSammeln(["--diff"], { ausfuehren }), (fehler) => {
    assert.doesNotMatch(fehler.message, /XQZ-MARKE/);
    assert.match(fehler.message, /git diff HEAD ist fehlgeschlagen \(Exit 128\)/);
    return true;
  });
  assert.equal(optionen[0].stdio, "pipe");
});

test("#35 HTTP-Fehler gibt den Antworttext nicht aus", async () => {
  const { code, text } = await lauf(() => new Response(`Fehlerseite ${MARKE}`, { status: 500 }));
  assert.equal(code, 1);
  assert.match(text, /OpenRouter HTTP 500/);
  assert.doesNotMatch(text, /XQZ-MARKE/);
});

test("#35 leere Antwort gibt weder JSON noch fremde Felder aus", async () => {
  const { code, text } = await lauf(() => json({
    provider: MARKE, model: MARKE, error: { code: MARKE },
    choices: [{ finish_reason: MARKE, message: { content: "", reasoning: MARKE } }],
  }));
  assert.equal(code, 1);
  assert.match(text, /Leere Antwort/);
  assert.match(text, /Endegrund: \?, Anbieter: \?/);
  assert.doesNotMatch(text, /XQZ-MARKE/);
});

test("#35 Abbruch mit finish_reason length zeigt den Anbieter nur als sicheren Namen", async () => {
  const { code, text } = await lauf(() => json({
    provider: MARKE,
    choices: [{ finish_reason: "length", message: { content: "", reasoning: MARKE } }],
    usage: { prompt_tokens: 10, completion_tokens: 32000 },
  }));
  assert.equal(code, 1);
  assert.match(text, /finish_reason "length", Anbieter \?\)/);
  assert.doesNotMatch(text, /XQZ-MARKE/);
});

test("#36 denkenBudget begrenzt Denk-Tokens sauber und laesst Antwort-Reserve", () => {
  assert.equal(denkenBudget(undefined), 16000);
  assert.equal(denkenBudget(""), 16000);
  assert.equal(denkenBudget("-5"), 16000);
  assert.equal(denkenBudget("abc"), 16000);
  assert.equal(denkenBudget("500"), 1024);
  assert.equal(denkenBudget("12000"), 12000);
  assert.equal(denkenBudget("99999"), 28000);
});

test("#36 anfrageKoerper setzt reasoning.max_tokens und main uebergibt es an fetch", async () => {
  const koerper = anfrageKoerper({ modell: "deepseek/deepseek-v4.1-flash", inhalt: "const x = 1;", denkenTokens: 12000 });
  assert.deepEqual(koerper.reasoning, { max_tokens: 12000 });
  assert.equal(koerper.max_tokens, 32000);

  const tmp = mkdtempSync(join(tmpdir(), "critic-reasoning-"));
  const datei = join(tmp, "a.js");
  writeFileSync(datei, "const a = 1;\n");
  const alterKey = process.env.OPENROUTER_API_KEY;
  process.env.OPENROUTER_API_KEY = "test-schluessel";
  let gesendet = null;
  const alt = { error: console.error, log: console.log };
  console.error = () => {};
  console.log = () => {};
  globalThis.fetch = async (_url, opts) => {
    gesendet = JSON.parse(opts.body);
    return json({
      provider: "Testanbieter",
      model: "deepseek/deepseek-v4.1-flash",
      choices: [{ finish_reason: "stop", message: { content: "KEINE BEFUNDE" } }],
      usage: { total_tokens: 100 },
    });
  };
  try {
    assert.equal(await main([datei]), 0);
  } finally {
    Object.assign(console, alt);
    globalThis.fetch = () => { fetchAufrufe++; throw new Error("fetch darf in Tests nicht aufgerufen werden"); };
    if (alterKey === undefined) delete process.env.OPENROUTER_API_KEY; else process.env.OPENROUTER_API_KEY = alterKey;
    rmSync(tmp, { recursive: true, force: true });
  }
  assert.deepEqual(gesendet?.reasoning, { max_tokens: 16000 });
});
