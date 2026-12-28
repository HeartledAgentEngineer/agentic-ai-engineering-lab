import { describe, expect, it } from "vitest";

import { RAG_API, resolveBackendUrl } from "./api";

describe("resolveBackendUrl", () => {
  it("ergänzt relative Backend-Pfade um die API-Adresse", () => {
    expect(resolveBackendUrl("/files/handbuch.pdf")).toBe(
      `${RAG_API}/files/handbuch.pdf`,
    );
    expect(resolveBackendUrl("/view-doc/handbuch.md?highlight=Setup")).toBe(
      `${RAG_API}/view-doc/handbuch.md?highlight=Setup`,
    );
  });

  it("lässt vollständige URLs unverändert", () => {
    expect(resolveBackendUrl("https://example.org/doc.pdf")).toBe(
      "https://example.org/doc.pdf",
    );
  });

  it("hängt Pfade ohne führenden Schrägstrich sauber an", () => {
    expect(resolveBackendUrl("files/a.md")).toBe(`${RAG_API}/files/a.md`);
  });
});
