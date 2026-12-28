# ==============================================================================
# Script      : query_db.py
# Author      : Sebastian
# Date        : 2026-07-11
# Version     : 1.0
# Description : CLI-Tool zur Abfrage der RAG-Pipeline (Hybrid-Search + LangChain LLM).
# ==============================================================================

import os
import sys
import requests
import psycopg2
from dotenv import load_dotenv
import answer_chain

# .env laden
load_dotenv()

# API Keys und DB-Verbindung konfigurieren
MISTRAL_API_KEY = os.getenv("MISTRAL_API_KEY")
SUPABASE_CONNECTION_STRING = os.getenv("SUPABASE_CONNECTION_STRING")

def generate_query_embedding(query_text):
    """Erzeugt ein 1024-D Embedding für die Frage via Mistral mistral-embed."""
    if not MISTRAL_API_KEY:
        raise ValueError("MISTRAL_API_KEY fehlt in der .env-Datei!")
        
    headers = {
        "Authorization": f"Bearer {MISTRAL_API_KEY}",
        "Content-Type": "application/json"
    }
    payload = {
        "model": "mistral-embed",
        "input": [query_text]
    }
    response = requests.post(
        "https://api.mistral.ai/v1/embeddings",
        headers=headers,
        json=payload,
        timeout=30
    )
    if response.status_code != 200:
        raise Exception(f"Fehler bei Mistral Embeddings: {response.text}")
        
    return response.json()["data"][0]["embedding"]

def search_db(query_text, match_count=5):
    """Führt die Hybrid-Suche in Supabase durch."""
    if not SUPABASE_CONNECTION_STRING:
        raise ValueError("SUPABASE_CONNECTION_STRING fehlt in der .env-Datei!")
        
    query_embedding = generate_query_embedding(query_text)
    
    conn = psycopg2.connect(SUPABASE_CONNECTION_STRING)
    cur = conn.cursor()
    
    # hybrid_search-Funktion in Postgres aufrufen
    cur.execute("""
        SELECT content, metadata, similarity, rrf_score 
        FROM hybrid_search(%s, %s::vector, %s);
    """, (query_text, query_embedding, match_count))
    
    results = cur.fetchall()
    cur.close()
    conn.close()
    
    chunks = []
    for row in results:
        chunks.append({
            "content": row[0],
            "metadata": row[1],
            "similarity": row[2],
            "rrf_score": row[3]
        })
    return chunks

def generate_answer(query_text, context_chunks):
    """Generiert die Antwort über die LangChain-Kette (Claude, Mistral als Ersatz)."""
    llm = answer_chain.default_llm()
    chain = answer_chain.build_chain(llm)
    return chain.invoke({
        "context": answer_chain.format_context(context_chunks),
        "question": query_text,
    })

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Nutzung: python query_db.py \"Deine Frage hier\"")
        sys.exit(1)
        
    query = sys.argv[1]
    print(f"Frage: {query}\nSearching database...")
    
    try:
        # Suche in DB
        chunks = search_db(query, match_count=5)
        
        if not chunks:
            print("Keine relevanten Dokumente in der Datenbank gefunden.")
            sys.exit(0)
            
        print(f"{len(chunks)} relevante Abschnitte gefunden. Generiere Antwort...")
        
        # Antwort erzeugen
        answer = generate_answer(query, chunks)
        
        print("\n=== ANTWORT ===")
        print(answer)
        print("================")
        
    except Exception as e:
        print(f"Fehler bei der Abfrage: {e}")
        sys.exit(1)
