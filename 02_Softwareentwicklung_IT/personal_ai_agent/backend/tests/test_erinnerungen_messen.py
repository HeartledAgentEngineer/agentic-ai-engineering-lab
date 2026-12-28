"""Messung Erinnerungen gegen Archiv (Issue #753). Alles erfunden; geprüft werden Zahlen, Schweigen und Nur-Lesen."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "handy"))
import erinnerungen_messen as messen  # noqa: E402

from app.db.chroma_client import chroma_client  # noqa: E402
from app.services import archiv_suche as archiv_mod  # noqa: E402
from app.services import memory_service as mod  # noqa: E402


class Archiv:
    is_available = True
    _fts_begriffe = staticmethod(archiv_mod.ArchivSuche._fts_begriffe)

    def volltext_suche(self, frage, top_k):
        return [{"passende_begriffe": len(set(frage.split()) & {"trinkt", "gern", "pfefferminztee"})}]

    def statistik(self):
        return {"quellen": [{"source": "whatsapp"}]}


@pytest.fixture(autouse=True)
def speicher(tmp_path, monkeypatch):
    monkeypatch.setattr(chroma_client, "persist_dir", str(tmp_path))
    monkeypatch.setattr(chroma_client, "store_path", str(tmp_path / "memory_store.json"))
    monkeypatch.setattr(archiv_mod, "archiv_suche", Archiv())
    monkeypatch.setattr(messen.logging, "disable", lambda stufe: None)
    chroma_client._memories, chroma_client._loaded = [], True
    yield tmp_path
    chroma_client._memories, chroma_client._loaded = [], False


def test_nur_zahlen_und_nichts_geaendert(speicher, monkeypatch, capsys):
    chroma_client.add_memory("Trinkt gern Pfefferminztee", embedding=[1.0, 0.0])
    chroma_client.add_memory("Wohnt neben einer Windmühle", embedding=[0.0, 1.0], importance=4)
    (speicher / "conversations.json").write_text(json.dumps({"conv_main": [
        {"role": "user", "content": "Welcher Tee?", "timestamp": "2026-12-01T10:00:00"},
        {"role": "assistant", "content": "Pfefferminztee", "timestamp": "2026-12-01T10:00:05"}]}), encoding="utf-8")
    monkeypatch.setattr(mod, "openrouter_vektor", lambda text: [1.0, 0.0])
    vorher = {p.name: p.read_bytes() for p in speicher.iterdir()}
    assert messen.main(["--fragen", "10"]) == 0
    aus = capsys.readouterr().out
    for zeile in ("Erinnerungen aktiv: 2, im Papierkorb: 0", "auch im Archiv: 1 von 2",
                  "Eigener Chat: 2 Nachrichten gespeichert, aelteste vom 2026-12-01", "Quellen im Archiv: whatsapp",
                  "Nachgestellte Fragen: 1 (0 ohne", "klar passender Erinnerung: 1", "in eine Auswahl kamen: 2"):
        assert zeile in aus
    assert not any(wort in aus for wort in ("Pfefferminz", "Windm", "Welcher"))
    assert {p.name: p.read_bytes() for p in speicher.iterdir()} == vorher


def test_ohne_schalter_geht_nichts_ins_netz(speicher, monkeypatch):
    chroma_client.add_memory("Trinkt gern Pfefferminztee", embedding=[1.0, 0.0])
    monkeypatch.setattr(mod, "openrouter_vektor", lambda text: pytest.fail("Netz"))
    assert messen.main([]) == 0


def test_fehlender_speicher_wird_nicht_angelegt(speicher):
    chroma_client._loaded = False
    assert messen.main([]) == 3 and list(speicher.iterdir()) == []
