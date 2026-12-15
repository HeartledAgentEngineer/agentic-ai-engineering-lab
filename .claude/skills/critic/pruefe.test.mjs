import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, mkdirSync, writeFileSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const originalFetch = globalThis.fetch;
let fetchAufrufe = 0;
globalThis.fetch = () => { fetchAufrufe++; throw new Error("fetch darf in Tests nicht aufgerufen werden"); };
const { keyHolen, inhaltSammeln, modellPruefen, argumenteTrennen, ergebnisText, zeilenNummerieren, istBinaer, main, modellAuswerten } =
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
