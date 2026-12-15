"""Router: E-Mail-Diagnose (12.12.2026) — nur ein Login-Test, keine Inhalte.

  GET /api/mail/diagnose   Prueft je Postfach (Gmail, Outlook, Freenet), ob die
                           ANMELDUNG klappt — und wenn nicht, ob es an den
                           Zugangsdaten (App-Passwort) oder an der Verbindung
                           (Netz/Host/Port) liegt.

Sicherheit:
  * Nur ein Login-/Logout-Test; es wird keine Mail gelesen oder veraendert.
  * Passwoerter erscheinen NIE in der Antwort — nur Kategorien und Hinweise.
  * Ohne Zugangsdatei kommt eine ehrliche Meldung statt eines Absturzes.
  * Der Key-Schutz greift wie bei allen /api-Routen (Registrierung in app/main.py).
"""

import logging

from fastapi import APIRouter

from app.services import mail_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/mail", tags=["mail"])


@router.get("/diagnose")
def diagnose() -> dict:
    """Prueft die Anmeldung aller Postfaecher (Verbindung + Login + Logout)."""
    return mail_service.diagnose()
