"""Sprachbefehl „such in Signal nach …“ (Issue #65). Nur erfundene Begriffe."""
import pytest

from app.services.sprachbefehl_service import analysiere_sprachbefehl


@pytest.mark.parametrize("satz,app,begriff", [
    ("Such in Signal nach Zelt", "signal", "Zelt"),
    ("Suche mal bei Signal nach dem blauen Zelt und dem Kocher.", "signal", "dem blauen Zelt und dem Kocher"),
    ("Durchsuche Telegram nach „Rezept“", "telegram", "Rezept"),
    ("Schau mal nach Zelt in der Signal-App", "signal", "Zelt"),
    ("Such in der WhatsApp-App nach Zelt", "whatsapp", "Zelt"),
    ("Such live in WhatsApp nach Zelt", "whatsapp", "Zelt"),
    ("Such in meinem YouTube-Verlauf nach Solaranlage", "youtube", "Solaranlage"),
])
def test_befehl_nennt_app_und_begriff(satz, app, begriff):
    e = analysiere_sprachbefehl(satz)
    assert (e["aktion"], e["parameter"]) == ("handy_suchen", {"app": app, "begriff": begriff})
    assert len(e["aktionen"]) == 1


@pytest.mark.parametrize("satz", [
    "Such in WhatsApp nach Zelt",                      # Archiv, ohne Bildschirm
    "Such in YouTube nach Solaranlage",                # nicht der eigene Verlauf
    "Wie suche ich in Signal nach alten Nachrichten?",
    "Such in der Sparkasse nach Umsatz",
    "Schreib in Signal nach dem Essen eine Nachricht",
    "Such in Signal nach",
])
def test_andere_saetze_bleiben_normale_fragen(satz):
    assert analysiere_sprachbefehl(satz)["aktion"] != "handy_suchen"


@pytest.mark.parametrize("satz", [
    "Tu nichts und such in Signal nach Zelt",
    "Nur ein Beispiel und such live in WhatsApp nach Zelt",
    "Nicht ausführen und dann such in meinem YouTube-Verlauf nach Zelt",
])
def test_unverstandener_vorsatz_startet_keine_app_suche(satz):
    ergebnis = analysiere_sprachbefehl(satz)
    assert ergebnis["aktion"] != "handy_suchen"
    assert all(a["aktion"] != "handy_suchen" for a in ergebnis["aktionen"])
