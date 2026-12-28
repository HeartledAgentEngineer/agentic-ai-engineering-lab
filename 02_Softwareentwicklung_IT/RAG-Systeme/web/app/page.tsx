"use client";

import { useState, type FormEvent } from "react";

import styles from "./page.module.css";
import { parseCitations } from "@/lib/citations";
import { askRag, RAG_API, resolveBackendUrl, type RagSource } from "@/lib/api";

export default function Home() {
  const [frage, setFrage] = useState("");
  const [antwort, setAntwort] = useState<string | null>(null);
  const [quellen, setQuellen] = useState<RagSource[]>([]);
  const [laedt, setLaedt] = useState(false);
  const [fehler, setFehler] = useState<string | null>(null);

  async function absenden(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = frage.trim();
    if (!text || laedt) {
      return;
    }

    setLaedt(true);
    setFehler(null);
    try {
      const ergebnis = await askRag(text);
      setAntwort(ergebnis.answer);
      setQuellen(ergebnis.sources);
    } catch (error) {
      setAntwort(null);
      setQuellen([]);
      setFehler(
        error instanceof Error
          ? error.message
          : "Unbekannter Fehler beim Aufruf des Backends.",
      );
    } finally {
      setLaedt(false);
    }
  }

  const teile = antwort !== null ? parseCitations(antwort, quellen.length) : [];

  return (
    <div className={styles.page}>
      <main className={styles.main}>
        <header className={styles.kopf}>
          <h1>RAG-Wissensassistent</h1>
          <p>
            Fragen an die eigene Dokumentensammlung — Antworten mit klickbaren
            Quellen.
          </p>
        </header>

        <form className={styles.formular} onSubmit={absenden}>
          <label className={styles.label} htmlFor="frage">
            Frage
          </label>
          <div className={styles.eingabeZeile}>
            <input
              id="frage"
              className={styles.eingabe}
              type="text"
              value={frage}
              onChange={(event) => setFrage(event.target.value)}
              placeholder="z. B. Was steht in der Anleitung zum Setup?"
              autoComplete="off"
            />
            <button
              className={styles.knopf}
              type="submit"
              disabled={laedt || frage.trim() === ""}
            >
              {laedt ? "Suche läuft …" : "Fragen"}
            </button>
          </div>
        </form>

        {fehler !== null && (
          <p className={styles.fehler} role="alert">
            {fehler}
          </p>
        )}

        <section className={styles.antwortbereich} aria-live="polite">
          {antwort === null && fehler === null && (
            <p className={styles.leer}>
              Noch keine Antwort — stell oben deine erste Frage.
            </p>
          )}

          {antwort !== null && (
            <>
              <p className={styles.antwort}>
                {teile.map((teil, index) => {
                  if (teil.kind === "text") {
                    return <span key={index}>{teil.text}</span>;
                  }

                  const quelle =
                    teil.sourceIndex !== null
                      ? quellen[teil.sourceIndex]
                      : undefined;

                  if (quelle?.url) {
                    return (
                      <a
                        key={index}
                        className={styles.zitat}
                        href={resolveBackendUrl(quelle.url)}
                        target="_blank"
                        rel="noopener noreferrer"
                        title={quelle.name}
                      >
                        [{teil.number}]
                      </a>
                    );
                  }

                  return (
                    <span
                      key={index}
                      className={styles.zitatOhneQuelle}
                      title={
                        quelle?.name ?? "Keine passende Quelle hinterlegt"
                      }
                    >
                      [{teil.number}]
                    </span>
                  );
                })}
              </p>

              {quellen.length > 0 && (
                <div className={styles.quellen}>
                  <h2>Quellen</h2>
                  <ol>
                    {quellen.map((quelle, index) => (
                      <li key={index}>
                        {quelle.url ? (
                          <a
                            href={resolveBackendUrl(quelle.url)}
                            target="_blank"
                            rel="noopener noreferrer"
                          >
                            {quelle.name}
                            {quelle.page_number
                              ? ` (Seite ${quelle.page_number})`
                              : ""}
                          </a>
                        ) : (
                          <span>{quelle.name}</span>
                        )}
                      </li>
                    ))}
                  </ol>
                </div>
              )}
            </>
          )}
        </section>

        <footer className={styles.fuss}>
          <span>Backend: {RAG_API}</span>
        </footer>
      </main>
    </div>
  );
}
