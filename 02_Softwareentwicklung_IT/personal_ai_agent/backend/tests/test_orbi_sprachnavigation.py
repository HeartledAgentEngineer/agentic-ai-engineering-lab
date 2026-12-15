import pytest
from app.services.sprachbefehl_service import analysiere_sprachbefehl

@pytest.mark.parametrize("text,aktion,ziel,bereich,versatz", [
    ("zeig mir den Alltag", "tab_oeffnen", "alltag", None, None),
    ("öffne die Fotos", "tab_oeffnen", "erzaehlen", None, None),
    ("zurück zum Chat", "chat_oeffnen", None, None, None),
    ("Schlaf von gestern", "tab_oeffnen", "alltag", "schlaf", -1),
])
def test_ausdrueckliche_navigationsbeispiele(text,aktion,ziel,bereich,versatz):
    res=analysiere_sprachbefehl(text)
    assert res.get("ist_befehl") is True
    assert res.get("aktion")==aktion
    p=res.get("parameter") or {}
    if ziel is not None:assert p.get("ziel")==ziel
    if bereich is not None:assert p.get("bereich")==bereich
    if versatz is not None:assert p.get("tag_offset")==versatz
