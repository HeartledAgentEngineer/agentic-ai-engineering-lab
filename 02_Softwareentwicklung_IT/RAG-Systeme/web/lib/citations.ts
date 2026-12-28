/**
 * Zerlegt eine Antwort in Textteile und Zitatverweise.
 *
 * Ein Zitat ist ein `[n]` im Text. `sourceIndex` ist der Index in die
 * Quellenliste (n - 1) oder `null`, wenn es zu n keine Quelle gibt.
 * Reine Funktion ohne Seiteneffekte.
 */

export type TextPart =
  | { kind: "text"; text: string }
  | { kind: "citation"; number: number; sourceIndex: number | null };

const CITATION_PATTERN = /\[(\d+)\]/g;

export function parseCitations(text: string, sourceCount: number): TextPart[] {
  const parts: TextPart[] = [];
  let lastIndex = 0;

  for (const match of text.matchAll(CITATION_PATTERN)) {
    const start = match.index ?? 0;
    if (start > lastIndex) {
      parts.push({ kind: "text", text: text.slice(lastIndex, start) });
    }

    const number = Number.parseInt(match[1], 10);
    const sourceIndex = number >= 1 && number <= sourceCount ? number - 1 : null;
    parts.push({ kind: "citation", number, sourceIndex });

    lastIndex = start + match[0].length;
  }

  if (lastIndex < text.length) {
    parts.push({ kind: "text", text: text.slice(lastIndex) });
  }

  return parts;
}
