import { describe, expect, it } from "vitest";

import { parseCitations } from "./citations";

describe("parseCitations", () => {
  it("erkennt ein einzelnes Zitat", () => {
    expect(parseCitations("Gemäß der Anleitung [1] gilt das.", 2)).toEqual([
      { kind: "text", text: "Gemäß der Anleitung " },
      { kind: "citation", number: 1, sourceIndex: 0 },
      { kind: "text", text: " gilt das." },
    ]);
  });

  it("erkennt mehrere Zitate in einer Antwort", () => {
    const teile = parseCitations("Erstens [1], zweitens [2] und nochmal [1].", 2);
    const zitate = teile.filter((teil) => teil.kind === "citation");
    expect(zitate).toEqual([
      { kind: "citation", number: 1, sourceIndex: 0 },
      { kind: "citation", number: 2, sourceIndex: 1 },
      { kind: "citation", number: 1, sourceIndex: 0 },
    ]);
  });

  it("markiert Zitate ohne passende Quelle", () => {
    expect(parseCitations("Siehe [7].", 2)).toEqual([
      { kind: "text", text: "Siehe " },
      { kind: "citation", number: 7, sourceIndex: null },
      { kind: "text", text: "." },
    ]);
  });

  it("liefert bei Text ohne Zitat genau einen Textteil", () => {
    expect(parseCitations("Keine Quelle genannt.", 3)).toEqual([
      { kind: "text", text: "Keine Quelle genannt." },
    ]);
  });

  it("behandelt Zitat am Anfang und am Ende", () => {
    expect(parseCitations("[1] steht vorn und hinten [2]", 2)).toEqual([
      { kind: "citation", number: 1, sourceIndex: 0 },
      { kind: "text", text: " steht vorn und hinten " },
      { kind: "citation", number: 2, sourceIndex: 1 },
    ]);
  });

  it("behandelt 0 und übergroße Nummern als ohne Quelle", () => {
    const teile = parseCitations("[0] und [99]", 1);
    expect(teile.filter((teil) => teil.kind === "citation")).toEqual([
      { kind: "citation", number: 0, sourceIndex: null },
      { kind: "citation", number: 99, sourceIndex: null },
    ]);
  });

  it("lässt leeren Text unverändert", () => {
    expect(parseCitations("", 2)).toEqual([]);
  });
});
