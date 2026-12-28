"""Tests fuer answer_chain: Quellenformat, Prompt-Template, Fallback-Kette (offline, nur Fake-Modelle)."""
import sys
from pathlib import Path

import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import Runnable, RunnableLambda

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import answer_chain  # noqa: E402


class MerkendesModell(BaseChatModel):
    """Fake-Chat-Modell, das seine Eingaben mitschreibt und eine feste Antwort liefert."""

    antwort: str = "Antwort [1]"
    gesehen: list = []

    @property
    def _llm_type(self) -> str:
        return "merkendes-testmodell"

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.gesehen.append(messages)
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=self.antwort))])


@pytest.fixture
def ohne_umgebung(monkeypatch):
    """Sorgt fuer eine leere Umgebung: kein lokales Modell, keine Schluessel."""
    for name in ("USE_LOCAL_LLM", "ANTHROPIC_API_KEY", "MISTRAL_API_KEY",
                 "RAG_ANSWER_MODEL", "RAG_FALLBACK_MODEL", "LOCAL_LLM_URL", "LOCAL_LLM_MODEL"):
        monkeypatch.delenv(name, raising=False)


def test_format_context_nummeriert_und_kurs_vor_dateiname():
    chunks = [
        {"content": "Inhalt 1", "metadata": {"course": "AI-901", "module": "Modul 2"}},
        {"content": "Inhalt 2", "metadata": {"file_name": "handbuch.pdf"}},
        {"content": "Inhalt 3", "metadata": {}},
    ]
    text = answer_chain.format_context(chunks)
    assert text == (
        "--- DOKUMENT 1 (Quelle: AI-901 -> Modul 2) ---\nInhalt 1\n\n"
        "--- DOKUMENT 2 (Quelle: handbuch.pdf) ---\nInhalt 2\n\n"
        "--- DOKUMENT 3 (Quelle: Unbekannt) ---\nInhalt 3\n\n"
    )


def test_format_context_leere_liste_ergibt_leeren_string():
    assert answer_chain.format_context([]) == ""


def test_kette_enthaelt_frage_und_zitatanweisung_und_liefert_string():
    modell = MerkendesModell(antwort="Laut Anleitung [1] gilt das.")
    kette = answer_chain.build_chain(modell)

    ergebnis = kette.invoke({"context": "--- DOKUMENT 1 (Quelle: x) ---\nInhalt\n\n", "question": "Wie geht das?"})

    assert ergebnis == "Laut Anleitung [1] gilt das."
    assert isinstance(ergebnis, str)
    prompt = modell.gesehen[0][0].content
    assert "Wie geht das?" in prompt
    assert "[1]" in prompt and "[2]" in prompt          # Zitat-Anweisung erhalten
    assert "--- DOKUMENT 1 (Quelle: x) ---\nInhalt" in prompt
    assert prompt.rstrip().endswith("Frage:\nWie geht das?\n\nANTWORT:")


def test_geschweifte_klammern_im_kontext_brechen_die_kette_nicht():
    # R1-Auflage: der Kontext wird erst im Template eingesetzt, nicht vorab.
    modell = MerkendesModell(antwort="ok")
    kette = answer_chain.build_chain(modell)
    assert kette.invoke({"context": "Code: { \", \".join(x) }", "question": "Frage {a}?"}) == "ok"
    assert 'Code: { ", ".join(x) }' in modell.gesehen[0][0].content


def test_fallback_liefert_antwort_des_ersatzmodells():
    def scheitert(_eingabe):
        raise RuntimeError("Primaermodell nicht erreichbar")

    primaer = RunnableLambda(scheitert)
    ersatz = FakeListChatModel(responses=["Antwort des Ersatzes"])
    kette = answer_chain.build_chain(primaer.with_fallbacks([ersatz]))

    assert kette.invoke({"context": "K", "question": "F"}) == "Antwort des Ersatzes"


def test_default_llm_ohne_jeden_schluessel_meldet_fehler(ohne_umgebung):
    with pytest.raises(ValueError, match="alle Fallbacks fehlgeschlagen"):
        answer_chain.default_llm()


def test_default_llm_mit_fake_schluesseln_baut_ohne_netz(ohne_umgebung, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake-key")
    monkeypatch.setenv("MISTRAL_API_KEY", "fake-key")

    llm = answer_chain.default_llm()

    assert isinstance(llm, Runnable)


def test_default_llm_nutzt_lokale_url_ohne_api_chat_endung(ohne_umgebung, monkeypatch):
    monkeypatch.setenv("USE_LOCAL_LLM", "true")
    monkeypatch.setenv("LOCAL_LLM_URL", "http://localhost:11434/api/chat/")

    llm = answer_chain.default_llm()

    assert getattr(llm, "base_url", None) == "http://localhost:11434"
