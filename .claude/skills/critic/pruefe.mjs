#!/usr/bin/env node
// Critic — holt eine Zweitmeinung über OpenRouter.
//
// Aufruf:
//   node pruefe.mjs --diff                 Prueft die uncommitteten Aenderungen
//   node pruefe.mjs datei1.js datei2.js    Prueft einzelne Dateien
//   node pruefe.mjs --modell <id> ...      Anderes OpenRouter-Modell (z. B. wenn DeepSeek der Urheber ist)
//   node pruefe.mjs -- --datei.js          Prueft einen Dateinamen mit fuehrendem --
//
// Der API-Key kommt aus OPENROUTER_API_KEY. Er wird per Header uebertragen,
// nie ueber die URL, und nie ausgegeben.
// Jede Anfrage verlangt Zero Data Retention: Ein Anbieter, der Eingaben speichert
// oder zum Training nutzt, bekommt sie nicht. Gibt es keinen solchen Endpunkt,
// lehnt OpenRouter ab, statt auszuweichen.

import { execFileSync, execSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

// Seit 23.11.2026 (#138). Gemini schied aus: Am 23.11. hatte kein Gemini-Modell
// mehr einen ZDR-Endpunkt bei OpenRouter. Pruefer zaehlt nur, wenn seine
// Modellfamilie eine andere ist als die des Urhebers; fuer DeepSeek-Code --modell nutzen.
const OPENROUTER_STANDARD_MODELL = "deepseek/deepseek-v4.1-flash";
const DATENSCHUTZ = { zdr: true, data_collection: "deny" };
// Ohne Zeitgrenze wartete ein Lauf am 23.11.2026 ueber 5 Minuten auf einen haengenden
// Anbieter; derselbe Aufruf brauchte danach 7 s. Ueberschreibbar mit CRITIC_ZEITGRENZE_S.
// Ein 15-KB-Diff brauchte am 23.11.2026 rund 80 s (davon ~15.000 Tokens internes Nachdenken).
const zeitgrenzeWunsch = Number(process.env.CRITIC_ZEITGRENZE_S);
// Endlich, positiv und hoechstens eine Stunde; sonst Standard (Infinity o. ae. liesse AbortSignal.timeout scheitern).
const ZEITGRENZE_S =
  Number.isFinite(zeitgrenzeWunsch) && zeitgrenzeWunsch > 0 ? Math.min(zeitgrenzeWunsch, 3600) : 300;
// Obergrenze fuer Nachdenken plus Antwort. Das Denkbudget wird getrennt begrenzt (#36), damit
// Reasoning-Modelle wie DeepSeek V4.1 Flash nicht alle 32.000 Tokens fuer internes Denken verbrauchen
// und 0 Tokens fuer die Befundliste uebrig lassen. Ueberschreibbar mit CRITIC_DENKEN_TOKENS.
const MAX_AUSGABE_TOKENS = 32000;
const STANDARD_DENKEN_TOKENS = 16000;
const MIN_ANTWORT_RESERVE = 4000;

export function denkenBudget(wunsch) {
  const zahl = Number(wunsch);
  if (!Number.isFinite(zahl) || zahl <= 0) return STANDARD_DENKEN_TOKENS;
  return Math.min(Math.max(Math.trunc(zahl), 1024), MAX_AUSGABE_TOKENS - MIN_ANTWORT_RESERVE);
}

const DENKEN_TOKENS = denkenBudget(process.env.CRITIC_DENKEN_TOKENS);

export function anfrageKoerper({ modell, inhalt, denkenTokens = DENKEN_TOKENS }) {
  return {
    model: modell,
    messages: [{ role: "user", content: ANWEISUNG + inhalt }],
    temperature: 0.1,
    max_tokens: MAX_AUSGABE_TOKENS,
    reasoning: { max_tokens: denkenTokens },
    provider: DATENSCHUTZ,
  };
}

const ANWEISUNG = `Du bist ein strenger Senior Code Reviewer. Pruefe den folgenden Code.

Gib AUSSCHLIESSLICH ein Protokoll aus, ein Befund pro Zeile, exakt in diesem Format:
DATEI:ZEILE | SCHWEREGRAD | PROBLEM | VORSCHLAG

SCHWEREGRAD ist genau eines von: KRITISCH, HOCH, MITTEL, NIEDRIG.
Ein Absturz zur Laufzeit ist mindestens HOCH. Eine Sicherheitsluecke ist KRITISCH.

Antworte auf Deutsch. Keine Einleitung, keine Zusammenfassung, kein Fliesstext,
keine Markdown-Formatierung. Findest du nichts, gib exakt "KEINE BEFUNDE" aus.

--- ZU PRUEFENDER CODE ---
`;

export function keyHolen(envVarName, { ausfuehrenDatei = execFileSync } = {}) {
  if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(envVarName)) return "";
  if (process.env[envVarName]) return process.env[envVarName].trim();
  // Claude Code startet oft mit einer aelteren Umgebung als Windows sie kennt.
  try {
    return ausfuehrenDatei("powershell.exe", ["-NoProfile", "-Command", `[Environment]::GetEnvironmentVariable('${envVarName}','User')`], { encoding: "utf8" }).trim();
  } catch {
    return "";
  }
}

export function zeilenNummerieren(text) {
  return text.split(/\r?\n/).map((z, i) => `${i + 1}: ${z}`).join("\n");
}

export function istBinaer(buffer) {
  return buffer.subarray(0, 8000).includes(0);
}

export function argumenteTrennen(argumente) {
  const trennstelle = argumente.indexOf("--");
  const davor = trennstelle < 0 ? argumente : argumente.slice(0, trennstelle);
  const danach = trennstelle < 0 ? [] : argumente.slice(trennstelle + 1);
  return { schalter: davor.filter((a) => a.startsWith("--")), dateien: [...davor.filter((a) => !a.startsWith("--")), ...danach] };
}

export function ergebnisText(content) {
  if (typeof content === "string") return content;
  if (Array.isArray(content)) return content.filter((teil) => typeof teil?.text === "string").map((teil) => teil.text).join("\n");
  return "";
}

// OpenRouter-Kennungen haben die Form anbieter/modell; so landet ein Dateipfad nicht als Modell im Aufruf.
// Fehlerpfade geben nur feste Texte und Zahlen aus, nie Werte aus git-Ausgaben oder der API-Antwort:
// Beides kann eingesandten Code enthalten (#35). Endegruende kommen nur aus einer festen Liste.
const BEKANNTE_ENDEGRUENDE = new Set(["stop", "length", "content_filter", "tool_calls", "error"]);
export function endegrund(wert) {
  return BEKANNTE_ENDEGRUENDE.has(wert) ? wert : "?";
}

// Der Anbietername bleibt fuer die Diagnose sichtbar (#36), aber nur als kurzer Name aus Buchstaben,
// Ziffern, Leerzeichen, Punkt und Bindestrich; alles andere wird "?".
export function anbieterName(wert) {
  return typeof wert === "string" && /^[A-Za-z0-9][A-Za-z0-9 .-]{0,39}$/.test(wert) ? wert : "?";
}

// Verbrauch einer Antwort, nur Zahlen und nie Antworttext (Playground #257). Bei finish_reason "length"
// zeigt das, ob das Denken das Budget aufgebraucht hat oder der Anbieter vorher kappt (Issue #36).
export function verbrauchText(usage) {
  const zahl = (wert) => (Number.isFinite(wert) ? String(wert) : "?");
  const denken = usage?.completion_tokens_details?.reasoning_tokens;
  return `Eingabe ${zahl(usage?.prompt_tokens)}, Ausgabe ${zahl(usage?.completion_tokens)} ` +
    `(davon Denken ${zahl(denken)}), Budget ${MAX_AUSGABE_TOKENS}`;
}

export function modellPruefen(wert) {
  return Boolean(wert && !wert.startsWith("--") && /^[\w.-]+\/[\w.:-]+$/.test(wert) &&
    !/\.(md|mjs|js|ts|py|json|txt|html|css|yml|yaml)$/i.test(wert) && !existsSync(wert));
}

export function inhaltSammeln(argumente, { ausfuehren = execSync, lesen = readFileSync } = {}) {
  const { schalter, dateien } = argumenteTrennen(argumente);
  // stdio "pipe" haelt die rohe git-Meldung vom Terminal fern; der Fehler nennt nur Befehl und Exit-Code.
  const git = (befehl) => {
    try {
      return ausfuehren(befehl, { encoding: "utf8", maxBuffer: 20e6, stdio: "pipe" });
    } catch (fehler) {
      const exit = Number.isInteger(fehler?.status) ? fehler.status : "?";
      throw new Error(`${befehl} ist fehlgeschlagen (Exit ${exit}). Laeuft der Aufruf in einem Git-Repository mit mindestens einem Commit?`);
    }
  };
  if (schalter.includes("--diff")) {
    const diff = git("git diff HEAD");
    // git diff kennt neue Dateien nicht. Ohne sie bliebe der frischeste Code ungeprueft.
    const neue = git("git ls-files --others --exclude-standard")
      .split(/\r?\n/).filter((p) => p.trim() && !/\.(png|jpg|jpeg|gif|pdf|zip|exe|dll|ico|woff2?)$/i.test(p));
    const neuerInhalt = neue.map((pfad) => {
      try {
        const buffer = lesen(pfad);
        if (Buffer.isBuffer(buffer) && istBinaer(buffer)) return "";
        return `### NEUE DATEI: ${pfad}\n${zeilenNummerieren(Buffer.isBuffer(buffer) ? buffer.toString("utf8") : String(buffer))}`;
      } catch { return ""; }
    }).filter(Boolean).join("\n\n");
    if (!diff.trim() && !neuerInhalt) throw new Error("Keine uncommitteten Aenderungen gefunden.");
    return [diff, neuerInhalt].filter(Boolean).join("\n\n");
  }
  if (dateien.length === 0) throw new Error("Keine Dateien angegeben. --diff oder Dateipfade nutzen.");
  return dateien.map((pfad) => `### ${pfad}\n${zeilenNummerieren(lesen(pfad, "utf8"))}`).join("\n\n");
}

async function pruefen({ key, modell, inhalt }) {
  let antwort;
  try {
    antwort = await fetch("https://openrouter.ai/api/v1/chat/completions", {
      method: "POST",
      signal: AbortSignal.timeout(ZEITGRENZE_S * 1000),
      headers: {
        "Authorization": `Bearer ${key}`,
        "Content-Type": "application/json",
        "HTTP-Referer": "https://openrouter.ai/agents/cline", // Optional: Für Statistiken
        "X-Title": "Cline Critic Skill", // Optional: Für Statistiken
      },
      body: JSON.stringify(anfrageKoerper({ modell, inhalt })),
    });
  } catch (fehler) {
    if (fehler?.name === "TimeoutError" || fehler?.name === "AbortError")
      console.error(
        `FEHLER: Keine Antwort von OpenRouter innerhalb von ${ZEITGRENZE_S} s. Erneut versuchen ` +
          "(OpenRouter waehlt dann oft einen anderen Anbieter) oder CRITIC_ZEITGRENZE_S erhoehen.",
      );
    else console.error(`FEHLER: OpenRouter nicht erreichbar (${fehler?.message ?? fehler}).`);
    return 1;
  }

  if (!antwort.ok) {
    if (antwort.status === 429) console.error("FEHLER: OpenRouter Kontingent erschoepft (HTTP 429).");
    else if (antwort.status === 401) console.error("FEHLER: OpenRouter Key abgelehnt (HTTP 401).");
    else if (antwort.status === 404)
      console.error(
        `FEHLER: Fuer "${modell}" gibt es keinen Endpunkt ohne Datenspeicherung (ZDR), oder das Modell existiert nicht (HTTP 404).`,
      );
    else console.error(`FEHLER: OpenRouter HTTP ${antwort.status}`);
    return 1;
  }

  let daten;
  try {
    daten = await antwort.json();
  } catch {
    console.error("FEHLER: OpenRouter lieferte keine gueltige JSON-Antwort (z. B. eine Fehlerseite).");
    return 1;
  }

  const ergebnis = ergebnisText(daten?.choices?.[0]?.message?.content);
  const abgeschnitten = daten?.choices?.[0]?.finish_reason === "length";
  const anbieter = daten?.provider ?? "?";
  const anbieterSicher = anbieterName(daten?.provider);

  if (!ergebnis.trim() && abgeschnitten) {
    console.error(
      `FEHLER: Antwort abgeschnitten (finish_reason "length", Anbieter ${anbieterSicher}): Das Modell hat sein Ausgabebudget ` +
        "vor der Antwort aufgebraucht. Erneut versuchen (OpenRouter waehlt dann oft einen anderen Anbieter) " +
        "oder weniger Code schicken (einzelne Dateien statt --diff).",
    );
    console.error(`Verbrauch: ${verbrauchText(daten?.usage)}`);
    return 1;
  }

  if (!ergebnis.trim()) {
    console.error("FEHLER: Leere Antwort vom OpenRouter Modell.");
    console.error(`Endegrund: ${endegrund(daten?.choices?.[0]?.finish_reason)}, Anbieter: ${anbieterSicher}`);
    return 1;
  }

  console.log(ergebnis.trim());
  if (abgeschnitten)
    console.error(
      `\nWARNUNG: Antwort abgeschnitten (finish_reason "length", Anbieter ${anbieterSicher}). Die Befundliste ist ` +
        "unvollstaendig; erneut pruefen oder weniger Code schicken.",
    );
  if (abgeschnitten) console.error(`Verbrauch: ${verbrauchText(daten?.usage)}`);
  // Beleg fuer die Familienregel: das Modell, das OpenRouter gemeldet hat, nicht nur das angefragte.
  console.error(
    `\n[Modell angefragt: ${modell} | geantwortet: ${daten?.model ?? "?"} | Anbieter: ${anbieter}` +
      ` | ZDR verlangt | Tokens: ${daten?.usage?.total_tokens ?? "?"}]`,
  );
  return 0;
}

export function modellAuswerten(argumente) {
  const args = [...argumente];
  const trennstelle = args.indexOf("--");
  const schalterBereich = trennstelle < 0 ? args : args.slice(0, trennstelle);
  let modell = OPENROUTER_STANDARD_MODELL;
  const modellStelle = schalterBereich.indexOf("--modell");
  if (modellStelle !== -1) {
    const wert = args[modellStelle + 1];
    if (!modellPruefen(wert)) {
      return {
        modell,
        argumente: args,
        fehler: "FEHLER: --modell braucht eine Modellkennung der Form anbieter/modell, z. B. --modell anthropic/claude-haiku-5.5",
      };
    }
    modell = wert;
    args.splice(modellStelle, 2);
    const ende = args.indexOf("--");
    const restSchalterBereich = ende < 0 ? args : args.slice(0, ende);
    if (restSchalterBereich.includes("--modell")) {
      return { modell: OPENROUTER_STANDARD_MODELL, argumente: args, fehler: "FEHLER: --modell nur einmal angeben." };
    }
  }
  return { modell, argumente: args, fehler: "" };
}

export async function main(argv) {
  // Gibt den Exit-Code zurueck, statt process.exit() aufzurufen: Nach dem Abruf stuerzte das Ende unter
  // Node 24/Windows sonst gelegentlich mit "Assertion failed: !(handle->flags & UV_HANDLE_CLOSING)" und
  // Exit 127 ab (23.11.2026, dreimal in Folge reproduziert, mit process.exitCode nie).
  const argumente = [...argv];
  const auswertung = modellAuswerten(argumente);
  if (auswertung.fehler) { console.error(auswertung.fehler); return 2; }
  const { modell } = auswertung;
  argumente.splice(0, argumente.length, ...auswertung.argumente);
  let inhalt;
  try { inhalt = inhaltSammeln(argumente); }
  catch (fehler) { console.error(`FEHLER: ${fehler.message}`); return 2; }
  // --- OpenRouter API. ---
  const key = keyHolen("OPENROUTER_API_KEY");
  if (!key) { console.error("FEHLER: OPENROUTER_API_KEY ist nicht gesetzt."); return 2; }
  return pruefen({ key, modell, inhalt });
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url)
  process.exitCode = await main(process.argv.slice(2));
