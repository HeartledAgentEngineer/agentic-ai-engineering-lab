/**
 * Zugriff auf die RAG-API (FastAPI). Die Adresse kommt aus NEXT_PUBLIC_RAG_API
 * (Standard: http://localhost:8000). Im Frontend liegen keine Schlüssel.
 */

export type RagSource = {
  name: string;
  url: string | null;
  original_path: string | null;
  page_number: number | null;
};

export type RagAnswer = {
  answer: string;
  sources: RagSource[];
};

export const RAG_API = (
  process.env.NEXT_PUBLIC_RAG_API ?? "http://localhost:8000"
).replace(/\/+$/, "");

/** Macht relative Backend-Pfade (/files/…, /view-doc/…) zu vollständigen URLs. */
export function resolveBackendUrl(url: string): string {
  if (/^https?:\/\//i.test(url)) {
    return url;
  }
  return `${RAG_API}${url.startsWith("/") ? "" : "/"}${url}`;
}

export async function askRag(question: string): Promise<RagAnswer> {
  const response = await fetch(`${RAG_API}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message: question }),
  });

  if (!response.ok) {
    throw new Error(
      `Der Server antwortete mit Status ${response.status}. Läuft das Backend unter ${RAG_API}?`,
    );
  }

  const data = (await response.json()) as Partial<RagAnswer>;
  return {
    answer: typeof data.answer === "string" ? data.answer : "",
    sources: Array.isArray(data.sources) ? data.sources : [],
  };
}
