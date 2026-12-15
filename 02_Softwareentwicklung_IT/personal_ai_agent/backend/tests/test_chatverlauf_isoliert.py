"""Tests berühren nie den echten Chat-Verlauf (19.11.2026).

Beim Import von ``app.router.chat`` ruft ``chat_verlauf.init`` den Verlauf aus
``settings.chroma_persist_dir / conversations.json`` und lädt ihn in den Speicher. Ohne
Isolierung lasen Tests im Projektordner so die echten Gespräche und schrieben beim nächsten
``_speichere_verlauf`` den Teststand dorthin zurück. Diese Tests sichern ab, dass Verlauf und
Chroma-Ordner in Tests immer außerhalb des Projekts liegen.
"""
from __future__ import annotations

from pathlib import Path

from app.config import BASE_DIR, settings

# Router schon beim Sammeln importieren: Sein ``chat_verlauf.init`` läuft dann vor der
# autouse-Vorrichtung aus ``conftest.py``, die den Pfad je Test auf ``tmp_path`` setzt. Ein
# erstmaliger Import erst im Testrumpf hätte diesen Pfad wieder überschrieben (Codex-Einwand
# 19.11.2026: der Test war allein rot und nur durch frühere Router-Importe anderer Tests grün).
from app.router import chat  # noqa: F401,E402


def _im_echten_ordner(pfad: str) -> bool:
    echt = (BASE_DIR / "chroma_data").resolve()
    p = Path(pfad).resolve()
    return p == echt or echt in p.parents


def test_chroma_ordner_liegt_in_tests_nicht_im_projekt():
    assert not _im_echten_ordner(settings.chroma_persist_dir)
    assert BASE_DIR.resolve() not in Path(settings.chroma_persist_dir).resolve().parents


def test_verlauf_nach_import_des_chat_routers_nicht_im_projekt():
    from app.router import chat  # noqa: F401 - der Import ruft chat_verlauf.init
    from app.services import chat_verlauf

    assert chat_verlauf._verlauf_datei
    assert not _im_echten_ordner(chat_verlauf._verlauf_datei)
    assert not _im_echten_ordner(chat_verlauf._persist_dir)


def test_speichern_schreibt_in_den_test_ordner(tmp_path):
    from app.services import chat_verlauf

    chat_verlauf.conversations["iso-test"] = [{"role": "user", "content": "erfunden"}]
    try:
        chat_verlauf._speichere_verlauf()
    finally:
        chat_verlauf.conversations.pop("iso-test", None)
    assert Path(chat_verlauf._verlauf_datei).resolve().parent == tmp_path.resolve()
    assert Path(chat_verlauf._verlauf_datei).exists()
