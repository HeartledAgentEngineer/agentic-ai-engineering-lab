# ==============================================================================
# Script      : answer_chain.py
# Author      : Sebastian
# Date        : 2026-11-16
# Version     : 1.0
# Description : Antwortkette auf LangChain-Basis (Claude primaer, Mistral als
#               Ersatz, Ollama optional davor). Erzeugt die Kette OHNE Netzaufruf.
# ==============================================================================

import os

from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate

# Prompttext: woertlich aus der frueheren Fassung von query_db.generate_answer
# uebernommen. {context} und {question} sind Template-Platzhalter; der Kontext
# wird NICHT vorab eingesetzt, sonst braechen "{" in Dokumenten das Template.
PROMPT_TEMPLATE = """
Du bist ein hilfreicher und präziser KI-Assistent.
Beantworte die folgende Frage sachlich und präzise auf Deutsch, basierend AUSSCHLIESSLICH auf den bereitgestellten Kontext-Dokumenten.

Nutze in deiner Antwort zwingend nummerierte inline-Zitate (z.B. [1] oder [2]), die sich auf die jeweiligen Quellen (z.B. "DOKUMENT 1", "DOKUMENT 2" etc.) im bereitgestellten Kontext beziehen. Beispiel: "Gemäß der Anleitung [1] müssen..." oder "Das Setup besteht aus folgenden Teilen [3]". Platziere diese Zitate direkt hinter den entsprechenden Aussagen.

Falls die Antwort nicht im Kontext enthalten ist, antworte ehrlich mit: "Ich konnte keine passenden Informationen in den Dokumenten finden."
Erfinde keine Fakten. Nenne am Ende KEINE separate Quellenliste als Text, da die Quellen über die Zitate und das UI übersichtlich zugeordnet werden.

Kontext:
{context}

Frage:
{question}

ANTWORT:
"""


def format_context(context_chunks):
    """Formatiert die Treffer woertlich wie bisher: DOKUMENT i + Quelle + Inhalt."""
    formatted_context = ""
    for i, chunk in enumerate(context_chunks):
        meta = chunk["metadata"]
        if "course" in meta and "module" in meta:
            source = f"{meta['course']} -> {meta['module']}"
        else:
            source = meta.get("file_name", "Unbekannt")
        formatted_context += (
            f"--- DOKUMENT {i + 1} (Quelle: {source}) ---\n{chunk['content']}\n\n"
        )
    return formatted_context


def build_prompt():
    """Baut das Prompt-Template mit den Platzhaltern {context} und {question}."""
    return ChatPromptTemplate.from_template(PROMPT_TEMPLATE)


def build_chain(llm):
    """Verkettet Prompt -> LLM -> String. Aufruf: invoke({"context": ..., "question": ...})."""
    return build_prompt() | llm | StrOutputParser()


def _ollama_base_url(url):
    """Basis-URL fuers ChatOllama: ohne Endung /api/chat und ohne Abschluss-Schraegstrich."""
    bereinigt = (url or "").rstrip("/")
    if bereinigt.endswith("/api/chat"):
        bereinigt = bereinigt[: -len("/api/chat")]
    return bereinigt.rstrip("/")


def default_llm():
    """Liefert das primaere Modell mit Ersatzkette. Baut nur, ruft nicht auf (kein Netz).

    Kandidaten in Reihenfolge: Ollama (nur bei USE_LOCAL_LLM=true),
    Claude (nur bei ANTHROPIC_API_KEY), Mistral (nur bei MISTRAL_API_KEY).
    Die Umgebungsvariablen werden zur Laufzeit gelesen, nicht eingefroren.
    """
    kandidaten = []

    if os.environ.get("USE_LOCAL_LLM", "").lower() == "true":
        from langchain_ollama import ChatOllama

        kandidaten.append(
            ChatOllama(
                model=os.environ.get("LOCAL_LLM_MODEL", "llama3.1"),
                base_url=_ollama_base_url(
                    os.environ.get("LOCAL_LLM_URL", "http://localhost:11434/api/chat")
                ),
            )
        )

    if os.environ.get("ANTHROPIC_API_KEY"):
        from langchain_anthropic import ChatAnthropic

        kandidaten.append(
            ChatAnthropic(
                model=os.environ.get("RAG_ANSWER_MODEL", "claude-sonnet-5-5")
            )
        )

    if os.environ.get("MISTRAL_API_KEY"):
        from langchain_mistralai import ChatMistralAI

        kandidaten.append(
            ChatMistralAI(
                model=os.environ.get("RAG_FALLBACK_MODEL", "mistral-small-latest")
            )
        )

    if not kandidaten:
        raise ValueError(
            "Kein aktives LLM-Modell konnte erfolgreich aufgerufen werden (alle Fallbacks fehlgeschlagen)."
        )

    return kandidaten[0].with_fallbacks(kandidaten[1:])
