"""Auskunft: Welches Kontingent wird als Nächstes wieder frei?

Auf ein Programm warten und danach weiterarbeiten: `weiter_wenn_frei` (#279). Hier wird nichts vorgemerkt und nichts geweckt (#484).
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from . import signale

logger = logging.getLogger("orbitdesk.limit_waechter")


def naechster_limit_reset(jetzt: datetime | None = None) -> tuple[str, str, float | None] | None:
    """Ermittelt das zeitlich nächste freiwerdende Kontingent."""
    jetzt_dt = jetzt or datetime.now(timezone.utc)
    naechste: tuple[str, str, float | None] | None = None
    min_sek: float | None = None

    # Claude und Codex prüfen
    try:
        for k in signale.alle_lesen(jetzt=jetzt_dt):
            if k.fehler:
                continue
            for f in k.fenster:
                if f.reset and f.prozent is not None and f.prozent >= 80:
                    diff = (f.reset - jetzt_dt).total_seconds()
                    if diff > 0 and (min_sek is None or diff < min_sek):
                        min_sek = diff
                        dt_lokal = f.reset.astimezone() if f.reset.tzinfo else f.reset
                        uhrzeit_str = dt_lokal.strftime("%H:%M")
                        naechste = (f"{k.master} {f.name}", uhrzeit_str, diff)
    except Exception as err:
        logger.warning("Fehler bei naechster_limit_reset: %s", err)

    # Antigravity-Fenster in denselben Minimum-Vergleich aufnehmen (R130-1): ein früherer Antigravity-Reset
    # schlägt einen späteren Claude-/Codex-Reset, und eine 429-Probe verdeckt keinen bekannten Reset.
    gem_dynamisch: tuple[str, str, float | None] | None = None
    try:
        gm = signale.gemini_lesen(jetzt=jetzt_dt, auto_refresh=False)
        if not gm.fehler:
            for f in gm.fenster:
                if f.zurueckgesetzt or f.prozent is None or round(f.prozent) < 100:
                    continue
                bezeichnung = f"Antigravity {f.name}"
                if f.reset is not None and f.reset > jetzt_dt:
                    diff = (f.reset - jetzt_dt).total_seconds()
                    if min_sek is None or diff < min_sek:
                        min_sek = diff
                        dt_lokal = f.reset.astimezone() if f.reset.tzinfo else f.reset
                        naechste = (bezeichnung, dt_lokal.strftime("%H:%M"), diff)
                elif gem_dynamisch is None:
                    gem_dynamisch = (bezeichnung, "unbekannt (Re-Probe aktiv)", None)
        if naechste is None:
            if signale.antigravity_probe_429_aktiv(jetzt=jetzt_dt):
                return ("Antigravity", "unbekannt (Re-Probe aktiv)", None)
            if gem_dynamisch is not None:
                return gem_dynamisch
    except Exception:
        pass

    return naechste


def naechster_limit_reset_bericht(jetzt: datetime | None = None) -> str:
    """Mundgerechter deutscher Sprachbericht für Klaus TTS / Orbi."""
    jetzt_dt = jetzt or datetime.now(timezone.utc)
    info = naechster_limit_reset(jetzt=jetzt_dt)
    if not info:
        # Keine pauschale Entwarnung („Alle Kontingente sind frei“), solange Antigravity oder eine seiner
        # drei Hauptgruppen (`Gemini 5h`, `Gemini Woche`, `GPT/Claude 5h`) ungemessen/offline/abgelaufen ist (R130/R131).
        try:
            gm = signale.gemini_lesen(jetzt=jetzt_dt, auto_refresh=False)
            hauptgruppen = ("Gemini 5h", "Gemini Woche", "GPT/Claude 5h")
            fehlend = []
            if gm.fehler:
                fehlend.append(gm.fehler)
            else:
                for name in hauptgruppen:
                    f = gm.fenster_nach_name(name)
                    if f is None or f.prozent is None:
                        fehlend.append(f"{name}: unbekannt")
                    elif f.zurueckgesetzt:
                        fehlend.append(f"{name}: neu, nicht gemessen")
            if fehlend:
                return f"Aktuell liegen keine bekannten Limit-Sperren vor; offen/unbekannt: {', '.join(fehlend)}."
        except Exception:
            return "Aktuell liegen keine bekannten Limit-Sperren vor; der Antigravity-Status ist jedoch unbekannt."
        return "Aktuell liegen keine aktiven Limit-Einschränkungen vor. Alle Kontingente sind frei."

    harness, uhrzeit, sek = info
    if sek is None:
        return f"Bei {harness} ist die Restzeit dynamisch. Ein automatischer Re-Probe prüft die Freigabe."

    minuten = max(1, int(sek // 60))
    stunden = minuten // 60
    rest_min = minuten % 60

    if stunden > 0:
        zeit_text = f"{stunden} Stunde{'n' if stunden > 1 else ''} und {rest_min} Minute{'n' if rest_min != 1 else ''}"
    else:
        zeit_text = f"{minuten} Minute{'n' if minuten != 1 else ''}"

    return f"Das Limit von {harness} setzt sich in {zeit_text} um {uhrzeit} Uhr zurück."
