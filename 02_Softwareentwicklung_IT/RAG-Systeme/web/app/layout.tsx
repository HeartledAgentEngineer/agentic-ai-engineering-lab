import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";

export const metadata: Metadata = {
  title: "RAG-Wissensassistent",
  description:
    "Fragen an die eigenen Dokumente — Next.js-Oberfläche für das RAG-System (FastAPI + LangChain)",
};

export default function RootLayout({
  children,
}: Readonly<{ children: ReactNode }>) {
  return (
    <html lang="de">
      <body>{children}</body>
    </html>
  );
}
