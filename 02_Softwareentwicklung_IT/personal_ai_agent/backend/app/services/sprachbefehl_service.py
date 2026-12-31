"""
Sprachbefehl-Service: Erkennt und strukturiert gesprochene App-Aktionen.

Erlaubt natuerliche Sprachsteuerung fuer:
- Navigation: Quiz oeffnen, Erzaehlmodus oeffnen, Chat oeffnen
- Blaettern: X Seiten/Bilder vorwaerts oder zurueck (mit Ziffern und Zahlwoertern)
- Event- & Bild-Auswahl: oberstes Event oeffnen, erstes Bild anzeigen
- Aktionen: Notiz hinzufuegen, Bildgeschichte generieren, Gruppen neu vorsortieren, speichern
- Alle Bereiche, Unterreiter und Fenster (ZIELE), Fenster schliessen
- Alltag: 'trag ein: ...' legt den Text bereit, erst 'eintragen' speichert
- Mehrschritt-Befehle: Verknuepfung mit 'und' (z. B. 'oberstes Event oeffnen und erstes Bild zeigen')
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from app.services.pdf_aendern import ist_auftrag
from app.services.pdf_ergaenzen import zerlegen


ZAHLWOERTER: Dict[str, int] = {
    "eins": 1, "eine": 1, "einen": 1, "einem": 1, "einer": 1, "ein": 1,
    "zwei": 2, "drei": 3, "vier": 4, "fünf": 5, "fuenf": 5,
    "sechs": 6, "sieben": 7, "acht": 8, "neun": 9, "zehn": 10,
    "elf": 11, "zwölf": 12, "zwoelf": 12, "dreizehn": 13, "vierzehn": 14,
    "fünfzehn": 15, "sechzehn": 16, "siebzehn": 17, "achtzehn": 18,
    "neunzehn": 19, "zwanzig": 20,
}

ORDINAL_WOERTER: Dict[str, int] = {
    "erste": 0, "erstes": 0, "ersten": 0, "erster": 0,
    "oberste": 0, "oberstes": 0, "obersten": 0, "oberster": 0,
    "neueste": 0, "neuestes": 0, "neuesten": 0, "neuester": 0,
    "zweite": 1, "zweites": 1, "zweiten": 1, "zweiter": 1,
    "dritte": 2, "drittes": 2, "dritten": 2, "dritter": 2,
    "vierte": 3, "viertes": 3, "vierten": 3, "vierter": 3,
    "fünfte": 4, "fuenfte": 4, "fünften": 4, "fuenften": 4,
    "letzte": -1, "letztes": -1, "letzten": -1, "letzter": -1,
}


# Alles, was sich nur oeffnet und nichts aendert: (Kennung, Ansage, gesprochene Namen).
# Die Kennungen stehen gleichlautend in SPRACH_ZIELE (frontend/app.js); ein Test vergleicht beide.
ZIELE = (
    ("sonos", "Öffne Sonos", r"sonos|lautsprecher"),
    ("readfree", "Öffne readFREE", r"readfree|read free|pdf[ -]?reader"),
    ("concertify", "Öffne Concertify", r"concertify|konzerte|konzertliste"),
    ("orbit", "Öffne Orbit", r"orbit"),
    ("orbit-aufgaben", "Öffne die Orbit-Übersicht", r"orbit[- ]?(?:übersicht|dashboard|aufgaben)"),
    ("mahlzeiten", "Öffne Mahlzeiten", r"mahlzeiten|essen"),
    ("schlaf", "Öffne Schlaf", r"schlaf"),
    ("tagesablauf", "Öffne den Tagesablauf", r"tagesablauf"),
    ("alltag-woche", "Öffne die Wochenansicht", r"wochenansicht|wochenübersicht"),
    ("alltag-tag", "Öffne die Tagesansicht", r"tagesansicht"),
    ("gedaechtnis", "Öffne das Gedächtnis", r"gedächtnis|erinnerungen"),
    ("selbsttest", "Öffne den Selbsttest", r"selbsttest|checks|systemcheck"),
    ("modelle", "Öffne die Modellauswahl", r"modellauswahl|modelle|modellliste"),
    ("menue", "Öffne das Menü", r"menü|seitenmenü"),
)
_ZIEL_MUSTER = [
    (kennung, ansage, re.compile(
        r"(?:bitte )?(?:öffne|zeige?|geh(?:e)?|wechsle)(?: bitte)?(?: mir)?(?: zu| zum| zur| in| ins)?"
        rf"(?: den| die| das| meine?n?)? (?:{namen})(?: bitte)?"
        rf"|(?:{namen}) (?:öffnen|zeigen|anzeigen)"))
    for kennung, ansage, namen in ZIELE
]
_SCHLIESSEN = re.compile(r"(?:bitte )?(?:(?:schließe?|mach) (?:bitte )?(?:das |dieses )?(?:fenster|menü)(?: zu)?"
                         r"|(?:fenster|menü) (?:schließen|zu)|(?:gehe? )?eine ebene zurück)")
_BESTAETIGEN = re.compile(r"(?:ja )?(?:bitte )?(?:so )?eintragen|ja (?:bitte )?trage? (?:es|das) (?:so )?ein")
# Bestaetigung -> Befehl, der unmittelbar davor kommen muss (Gespraech mit Orbi). Sonst meint
# „ja, eintragen“ eine Rueckfrage von Orbi und nicht das Eingabefeld.
BESTAETIGT = {"alltag_eintragen": "alltag_vorbereiten", "absenden": "notiz_hinzufuegen"}
_ABSENDEN = re.compile(r"(?:bitte )?(?:die )?(?:nachricht )?(?:absenden|abschicken)")
# Nach "ein" muss ein Trenner, "dass" oder eine Zahl kommen: "trag ein Kilo Mehl nach oben" ist kein Eintrag.
_EINTRAG = (
    re.compile(r"(?:bitte )?trage? (?:bitte )?(?:(?:in den |in meinen |im )alltag )?ein"
               r"(?:\s*[:,.–-]\s*(?:dass )?| dass | (?=\d))(.+)", re.IGNORECASE | re.DOTALL),
    re.compile(r"(?:bitte )?trage? (.+?) (?:in den |in meinen |im )alltag ein[.!]?", re.IGNORECASE | re.DOTALL),
    re.compile(r"(?:neuer )?(?:alltag(?:s)?[- ]?)eintrag\s*:\s*(.+)", re.IGNORECASE | re.DOTALL),
)


# In einer App am Handy suchen (Issue #65). WhatsApp nur mit „live“ oder „App“: Sonst sucht das Archiv,
# ganz ohne Bildschirm. Bei YouTube ist immer der eigene Verlauf gemeint.
_APP = (r"(?P<app>(?:(?:der |die )?(?:signal|telegram)(?:[- ]app)?)|(?:der |die )?whatsapp[- ]app"
        r"|(?:mein(?:em|en)? |dem |den )?youtube[- ]?verlauf)")
_APP_SUCHE = tuple(re.compile(muster, re.IGNORECASE) for muster in (
    rf"(?:bitte )?(?:suche?|schaue?|guck|sieh)(?: bitte)?(?: mal)?(?: live)? (?:in|bei|auf) {_APP}(?: mal)?(?: live)? nach (?P<was>.+)",
    rf"(?:bitte )?(?:suche?|schaue?|guck|sieh)(?: bitte)?(?: mal)?(?: live)? nach (?P<was>.+?) (?:in|bei|auf) {_APP}",
    rf"(?:bitte )?durchsuche?(?: bitte)?(?: mal)? {_APP}(?: mal)? nach (?P<was>.+)",
    r"(?:bitte )?(?:suche?|schaue?|guck)(?: bitte)?(?: mal)? live (?:in|bei|auf) (?P<app>whatsapp)(?: mal)? nach (?P<was>.+)",
))
HANDY_APPS = {"signal": "Signal", "telegram": "Telegram", "whatsapp": "WhatsApp", "youtube": "deinem YouTube-Verlauf"}


# Ein PDF in der Cloud suchen und im Bereich readFREE öffnen (Issue #849). Verlangt ein Suchwort am Satzanfang und
# entweder „PDF“ oder „in der Cloud“; Fragen, Fotos und andere Orte bleiben beim Agenten.
_PDF_ANREDE = re.compile(r"(?:(?:hey|ey|hallo|okay|ok|paul|orbi|bitte|(?:kannst|könntest) du)[\s,]+)+", re.IGNORECASE)
_PDF_VERB = re.compile(r"(?:such(?:e|st)?|find(?:e|est)?|öffne|zeige?|hole?|lies|lese)\b", re.IGNORECASE)
_PDF_VERB_AM_ENDE = re.compile(r"\s+(?:heraus|raus)?(?:suchen|finden|öffnen|zeigen|holen|vorlesen)$", re.IGNORECASE)
_PDF_VORLESEN = re.compile(r"\s+(?:und\s+(?:dann\s+)?)?(?:lies|lese)\s+(?:(?:es|sie|das|die)\s+)?(?:mir\s+)?(?:bitte\s+)?vor$"
                           r"|\s+(?:und\s+)?vorlesen$", re.IGNORECASE)
_PDF_CLOUD = re.compile(r"\b(?:in|aus|auf|von)\s+(?:der|meiner)\s+p?-?cloud\b", re.IGNORECASE)
_PDF_WORT = re.compile(r"\bpdf(?:s|[- ](?:datei|dokument))?\b", re.IGNORECASE)
_PDF_NICHT = re.compile(r"\b(?:wie|ob|dass|was|warum|wann|wer|heraus|bild\w*|foto\w*|videos?|internet|web|netz|pc|rechner|computer|"
                        r"handy|downloads?|archiv|chats?|whatsapp|signal|mails?|erstell\w*|reader)\b", re.IGNORECASE)
_PDF_FUELL = {"mal", "mir", "bitte", "das", "die", "der", "den", "dem", "ein", "eine", "einen", "einer", "mein", "meine", "meinen",
              "meiner", "nach", "über", "zu", "zum", "zur", "mit", "vom", "von", "namens", "raus", "vor", "datei", "dokument",
              "doch", "heißt"}


def _pdf_suche(satz: str) -> Optional[Dict[str, Any]]:
    s = _PDF_ANREDE.sub("", " ".join(satz.split()).rstrip(".!? "), count=1) if _PDF_ANREDE.match(satz) else \
        " ".join(satz.split()).rstrip(".!? ")
    if len(s.split()) > 20 or not (_PDF_WORT.search(s) or _PDF_CLOUD.search(s)):
        return None
    vorn, hinten = _PDF_VERB.match(s), _PDF_VERB_AM_ENDE.search(s)
    if not vorn and not hinten:
        return None
    vorlesen = bool(_PDF_VORLESEN.search(s) or re.match(r"(?:lies|lese)\b", s, re.IGNORECASE))
    rest = _PDF_VERB.sub("", s, count=1) if vorn else s
    rest = _PDF_VERB_AM_ENDE.sub("", _PDF_VORLESEN.sub("", rest))
    rest = _PDF_WORT.sub(" ", _PDF_CLOUD.sub(" ", rest))
    if _PDF_NICHT.search(rest):
        return None
    begriff = " ".join(w for w in re.findall(r"[\w.&-]+", rest) if w.lower() not in _PDF_FUELL).strip(" .-&")
    if not begriff:
        return None
    return {"aktion": "pdf_suchen", "parameter": {"begriff": begriff[:120], "vorlesen": vorlesen},
            "antwort": "Ich suche das PDF in deiner Cloud"}


def _pdf_seiten(satz: str) -> Optional[Dict[str, Any]]:
    """„Dreh Seite 2 nach rechts“ (#851). Die Oberfläche zeigt nur die Vorschau, gespeichert wird per Knopf."""
    if len(satz) > 500 or not (ist_auftrag(satz) or zerlegen(satz)):
        return None
    return {"aktion": "pdf_aendern", "parameter": {"satz": " ".join(satz.split())}, "antwort": "Ich zeige dir die Vorschau"}


def _app_suche(satz: str) -> Optional[Dict[str, Any]]:
    s = " ".join(satz.split()).rstrip(".!?")
    for muster in _APP_SUCHE:
        m = muster.fullmatch(s)
        if m:
            kennung = next(k for k in HANDY_APPS if k in m.group("app").lower())
            begriff = m.group("was").strip(" \"„“”'")
            if begriff:
                return {"aktion": "handy_suchen", "parameter": {"app": kennung, "begriff": begriff[:100]},
                        "antwort": f"Ich suche am Handy in {HANDY_APPS[kennung]}"}
    return None


def _oberflaechenbefehl(segment: str) -> Optional[Dict[str, Any]]:
    """Befehle, die den GANZEN Satz verlangen; eine Frage mit denselben Woertern bleibt eine Frage."""
    suche = _app_suche(segment)
    if suche:
        return suche
    for muster in _EINTRAG:
        m = muster.fullmatch(segment.strip())
        if m:
            return {"aktion": "alltag_vorbereiten", "parameter": {"text": m.group(1).strip()},
                    "antwort": "Steht im Alltag bereit. Sag eintragen, dann speichere ich es"}
    s = " ".join(re.sub(r"[,.!]", " ", segment.lower()).split())
    for kennung, ansage, muster in _ZIEL_MUSTER:
        if muster.fullmatch(s):
            return {"aktion": "ziel_oeffnen", "parameter": {"ziel": kennung}, "antwort": ansage}
    pdf = _pdf_seiten(segment) or _pdf_suche(segment)
    if pdf:
        return pdf
    if _SCHLIESSEN.fullmatch(s):
        return {"aktion": "schliessen", "parameter": {}, "antwort": "Geschlossen"}
    if _BESTAETIGEN.fullmatch(s):
        return {"aktion": "alltag_eintragen", "parameter": {}, "antwort": "Wird eingetragen"}
    if _ABSENDEN.fullmatch(s):
        return {"aktion": "absenden", "parameter": {}, "antwort": "Gesendet"}
    return None


def _extrahiere_zahl(text: str, standard: int = 1) -> int:
    """Findet eine Ziffer oder ein Zahlwort im Text."""
    # Ziffern suchen
    m = re.search(r"\b(\d+)\b", text)
    if m:
        try:
            return max(1, int(m.group(1)))
        except ValueError:
            pass
    # Zahlwoerter suchen
    for wort, wert in ZAHLWOERTER.items():
        if re.search(rf"\b{wort}\b", text, re.IGNORECASE):
            return wert
    return standard


def _extrahiere_ordinal(text: str, standard: int = 0) -> int:
    """Findet ein Ordinalwort oder eine Ordinalzahl (1., 2., etc.)."""
    m = re.search(r"\b(\d+)\.", text)
    if m:
        try:
            return max(0, int(m.group(1)) - 1)
        except ValueError:
            pass
    for wort, wert in ORDINAL_WOERTER.items():
        if re.search(rf"\b{wort}\b", text, re.IGNORECASE):
            return wert
    return standard


def _analysiere_einzelbefehl(segment: str) -> Optional[Dict[str, Any]]:
    """Prueft ein einzelnes Textsegment auf einen bekannten App-Befehl."""
    s = segment.strip().lower()
    if not s:
        return None

    oberflaeche = _oberflaechenbefehl(segment)
    if oberflaeche:
        return oberflaeche

    # 1. Navigation: Quiz (Tab "Bekannte", bis 11.11.2026 "Gruppen" - beide Worte bleiben)
    if re.search(r"\b(öffne|gehe\s+in(s)?|zeige)\s+.*(quiz|gruppen(-quiz)?|bekannte(n)?)", s) or re.search(r"^(das\s+)?quiz(\s+öffnen)?$", s) or re.search(r"^(die\s+)?bekannten?(\s+öffnen)?$", s):
        return {
            "aktion": "quiz_oeffnen",
            "parameter": {},
            "antwort": "Öffne Bekannte",
        }

    # 2. Navigation: Erzaehlmodus / Diashow
    if re.search(r"\b(öffne|gehe\s+in(s)?|zeige)\s+.*(erzähl(en|modus)?|diashow|ereignisse)", s) or re.search(r"^(den\s+)?erzählmodus(\s+öffnen)?$", s):
        return {
            "aktion": "erzaehlen_oeffnen",
            "parameter": {},
            "antwort": "Öffne Erzählmodus",
        }

    # 3. Navigation: Chat / Zurueck
    if re.search(r"\b(öffne|gehe\s+zum|zurück\s+zum)\s+chat\b", s) or re.search(r"\b(schließe|verlasse)\s+.*(erzähl(en|modus)?|quiz)\b", s):
        return {
            "aktion": "chat_oeffnen",
            "parameter": {},
            "antwort": "Zurück zum Chat",
        }

    # 4. Blaettern: X Seiten / Bilder vorwaerts oder zurueck
    # Erfordert:
    # - Navigationsverben: (blättere?|gehe?|geh|springe?|schalte?)\s+.*(weiter|vor|zurück|vorwärts|rückwärts)
    # - Nomen mit Richtung: (nächstes?|vorheriges?)\s+(bild|foto|seite|kachel) oder (bild|foto|seite|kachel)\s+(weiter|zurück|vor)
    # - Zählung mit Nomen und Richtung: (?:\d+|eins|zwei|drei|vier|fünf)\s+(?:bild(?:er)?|seite(?:n)?)\s+(?:weiter|vor|zurück|vorwärts|rückwärts)
    # - Isolierte Einzelwörter: ^(?:bitte\s*)?(?:weiter|zurück|vorwärts|rückwärts|weiterblättern|zurückblättern)!?$

    ist_zurueck = (
        re.search(r"\b(blättere?|blaettere?|gehe?|geh|springe?|spring|schalte?|schalt)\b\s+.*\b(zurück|zurueck|rückwärts|rueckwaerts)\b", s)
        or re.search(r"\b(vorheriges?|vorherige)\s+(bild|foto|seite|kachel)\b", s)
        or re.search(r"\b(bild|foto|seite|kachel)\s+(zurück|zurueck|rückwärts|rueckwaerts)\b", s)
        or re.search(r"(?:\b\d+\b|\b(?:eins|zwei|drei|vier|fünf|fuenf)\b)\s+(?:bild(?:er)?|seite(?:n)?)\s+(?:zurück|zurueck|rückwärts|rueckwaerts)\b", s)
        or re.search(r"^(?:bitte\s*)?(?:zurück|zurueck|rückwärts|rueckwaerts|zurückblättern|zurueckblaettern)!?$", s)
    )

    if ist_zurueck:
        anzahl = _extrahiere_zahl(s, standard=1)
        return {
            "aktion": "blaettern",
            "parameter": {"richtung": "zurueck", "anzahl": anzahl},
            "antwort": f"Blättere {anzahl} Bild{'er' if anzahl > 1 else ''} zurück",
        }

    ist_vor = (
        re.search(r"\b(blättere?|blaettere?|gehe?|geh|springe?|spring|schalte?|schalt)\b\s+.*\b(weiter|vor|vorwärts|vorwaerts)\b", s)
        or re.search(r"\b(nächstes?|naechstes?|nächste|naechste)\s+(bild|foto|seite|kachel)\b", s)
        or re.search(r"\b(bild|foto|seite|kachel)\s+(weiter|vor|vorwärts|vorwaerts)\b", s)
        or re.search(r"(?:\b\d+\b|\b(?:eins|zwei|drei|vier|fünf|fuenf)\b)\s+(?:bild(?:er)?|seite(?:n)?)\s+(?:weiter|vor|vorwärts|vorwaerts)\b", s)
        or re.search(r"^(?:bitte\s*)?(?:weiter|vorwärts|vorwaerts|weiterblättern|weiterblaettern)!?$", s)
    )

    if ist_vor:
        anzahl = _extrahiere_zahl(s, standard=1)
        return {
            "aktion": "blaettern",
            "parameter": {"richtung": "vor", "anzahl": anzahl},
            "antwort": f"Blättere {anzahl} Bild{'er' if anzahl > 1 else ''} vor",
        }

    # 5. Event oeffnen: "oberstes Event", "obersten Anlass", "erstes Ereignis"
    if re.search(r"\b(event|anlass|ereignis)\b", s):
        if re.search(r"\b(öffne|zeig(e)?|gehe\s+auf)\b", s) or re.search(r"\b(oberste|erste|neueste|zweite|dritte|letzte)", s):
            idx = _extrahiere_ordinal(s, standard=0)
            return {
                "aktion": "event_oeffnen",
                "parameter": {"index": idx},
                "antwort": "Öffne Ereignis",
            }

    # 6. Bild oeffnen: "zeig mir das erste Bild", "erstes Foto", "drittes Bild"
    if re.search(r"\b(bild|foto|kachel)\b", s) and re.search(r"\b(zeig(e)?|öffne|wähle|klick)\b", s):
        idx = _extrahiere_ordinal(s, standard=0)
        return {
            "aktion": "bild_oeffnen",
            "parameter": {"index": idx},
            "antwort": f"Zeige Bild {idx + 1 if idx >= 0 else 'letztes'}",
        }

    # 7. Notizen hinzufuegen: "Notizen hinzufügen", "Notiz hinzufügen: ...", "Notiz: ..."
    segment_getrimmt = segment.strip()
    m_notiz = None
    if re.search(r"^(?:notiz(?:en)?|erinnerung(?:en)?):\s*(.*)$", segment_getrimmt, re.IGNORECASE):
        m_notiz = re.search(r"^(?:notiz(?:en)?|erinnerung(?:en)?):\s*(.*)$", segment_getrimmt, re.IGNORECASE)
    elif re.search(r"\b(?:notiz(?:en)?|erinnerung(?:en)?)\s+(?:hinzufügen|hinzufuegen|anfügen|anfuegen|ergänzen|ergaenzen|erstellen|notieren|aufnehmen)\b(?::|\s+dass|\s+wie)?\s*(.*)$", segment_getrimmt, re.IGNORECASE):
        m_notiz = re.search(r"\b(?:notiz(?:en)?|erinnerung(?:en)?)\s+(?:hinzufügen|hinzufuegen|anfügen|anfuegen|ergänzen|ergaenzen|erstellen|notieren|aufnehmen)\b(?::|\s+dass|\s+wie)?\s*(.*)$", segment_getrimmt, re.IGNORECASE)

    if m_notiz:
        inhalt = m_notiz.group(1).strip() if m_notiz.group(1) else ""
        if not inhalt:
            return None
        return {
            "aktion": "notiz_hinzufuegen",
            "parameter": {"text": inhalt,
                          "art": "erinnerung" if "erinnerung" in m_notiz.group(0).lower()[:14] else "notiz"},
            "antwort": "Notiz hinzugefügt",
        }

    # 8. Geschichte erzaehlen: "Erzähl mir von da jetzt die Geschichte", "Bildgeschichte erzaehlen"
    if re.search(r"\berzähl(e)?\b.*(geschichte|was|dazu|bild)", s) or re.search(r"\b(bildgeschichte|geschichte\s+erzählen)\b", s):
        return {
            "aktion": "geschichte_erzaehlen",
            "parameter": {},
            "antwort": "Erzeuge Bildgeschichte",
        }

    # 9. Neu vorsortieren: "Neu vorsortieren", "Sortiere die Gruppen neu"
    if re.search(r"\b(neu\s*vorsortieren|gruppen\s*neu|zentroide\s*neu)\b", s):
        return {
            "aktion": "neu_vorsortieren",
            "parameter": {},
            "antwort": "Gruppen werden neu vorsortiert",
        }

    # 10. Speichern: "Speichern", "Eintrag sichern"
    if re.search(r"^(bitte\s*)?(speichern|sichern)!?$", s) or re.search(r"\b(notiz|geschichte)\s+speichern\b", s):
        return {
            "aktion": "speichern",
            "parameter": {},
            "antwort": "Gespeichert",
        }

    # 11. Navigation: Schlaf von gestern (tab_oeffnen mit Datumsnavigation).
    #     Bewusst VOR dem generischen Tab-Wechsel, damit "Schlaf von gestern"
    #     nicht als bloßer Alltag-Tabwechsel missverstanden wird. Keine
    #     absolute Serverdatum-Berechnung: das lokale Kalenderdatum des
    #     Handys bestimmt die UI (tag_offset relativ).
    if re.search(r"\b(?:zeig(?:e|en)?|oeffne|öffne|gehe\s+zu(?:m|r)?|wechsle\s+zu)\s+(?:mir\s+)?(?:den\s+|die\s+|das\s+|zum\s+|zur\s+)?schlaf\s+von\s+gestern\b", s) or re.search(r"^\s*(?:zeig(?:e|en)?\s+mir\s+)?(?:den\s+)?schlaf\s+von\s+gestern\s*!?\s*$", s):
        return {
            "aktion": "tab_oeffnen",
            "parameter": {"ziel": "alltag", "bereich": "schlaf", "tag_offset": -1},
            "antwort": "Öffne Schlaf von gestern",
        }

    # 12. Navigation: generischer Tab-Wechsel (tab_oeffnen) mit Positivliste.
    #     Bewusst ZULETZT: alle alten, spezifischeren Regeln behalten Vorrang
    #     (z. B. quiz_oeffnen / erzaehlen_oeffnen), neue Alltag-/Tabbefehle
    #     bleiben trotzdem verfuegbar. "Fotos" ist ein Alias fuer den
    #     vorhandenen Anlaesse-/Erzaehlenbereich. Optionales "mir" vor dem
    #     Artikel erlaubt "zeig mir den Alltag".
    m_tab = re.search(r"\b(?:zeig(?:e|en)?|oeffne|öffne|gehe\s+zu(?:m|r)?|wechsle\s+zu)\s+(?:mir\s+)?(?:den\s+|die\s+|das\s+|zum\s+|zur\s+)?(chat|alltag|gruppen|erzaehlen|erzähl(?:en|modus)?|fotos?)\b", s)
    if m_tab:
        roh = m_tab.group(1)
        if roh.startswith("erz"):
            ziel = "erzaehlen"
            anzeige = "Erzählmodus"
        elif roh.startswith("foto"):
            ziel = "erzaehlen"
            anzeige = "Fotos"
        elif roh == "alltag":
            ziel = roh
            anzeige = "Alltag"
        elif roh == "chat":
            ziel = roh
            anzeige = "Chat"
        elif roh == "gruppen":
            ziel = roh
            anzeige = "Gruppen"
        else:
            ziel = roh
            anzeige = roh
        return {
            "aktion": "tab_oeffnen",
            "parameter": {"ziel": ziel},
            "antwort": "Öffne " + anzeige,
        }

    # ── Android-Steuerung am Handy (Issue #65: Lautstaerke, Musik, Helligkeit — immer mit Bestaetigung) ──
    m_handy_laut = re.fullmatch(
        r"(?:mach|stell|setz(?:e)?)\s+(?:die\s+)?(?:handy[- ]?(?:medien)?lautst[äa]rke|medienlautst[äa]rke\s+am\s+handy|lautst[äa]rke\s+am\s+handy)\s+(?:auf\s+)?(\d{1,2})\s*[.!?]?",
        s,
        flags=re.IGNORECASE,
    )
    if m_handy_laut:
        stufe = int(m_handy_laut.group(1))
        if 0 <= stufe <= 15:
            return {
                "aktion": "android_steuern",
                "parameter": {
                    "unteraktion": "lautstaerke_setzen",
                    "stream": "medien",
                    "stufe": stufe,
                    "bestaetigung_erforderlich": True,
                },
                "antwort": f"Soll ich die Handy-Lautstärke auf {stufe} stellen?",
            }

    m_handy_musik = re.fullmatch(
        r"(?:(?:mach|schalt(?:e)?)\s+die\s+musik\s+am\s+handy\s+(weiter|zur[üu]ck|aus|stopp|an|pause)"
        r"|(pausier(?:e)?|stopp(?:e)?)\s+die\s+musik\s+am\s+handy)\s*[.!?]?",
        s,
        flags=re.IGNORECASE,
    )
    if m_handy_musik:
        wort = (m_handy_musik.group(1) or m_handy_musik.group(2) or "").lower()
        zuordnung = {
            "weiter": "weiter",
            "zurück": "zurueck",
            "zurueck": "zurueck",
            "aus": "stopp",
            "stopp": "stopp",
            "stoppe": "stopp",
            "an": "play_pause",
            "pause": "play_pause",
            "pausier": "play_pause",
            "pausiere": "play_pause",
        }
        befehl = zuordnung.get(wort, "play_pause")
        return {
            "aktion": "android_steuern",
            "parameter": {
                "unteraktion": "musik_steuern",
                "befehl": befehl,
                "bestaetigung_erforderlich": True,
            },
            "antwort": f"Soll ich am Handy den Musikbefehl „{befehl}“ ausführen?",
        }

    m_handy_hell = re.fullmatch(
        r"(?:mach|stell|setz(?:e)?)\s+(?:die\s+)?(?:handy[- ]?helligkeit|helligkeit\s+am\s+handy)\s+(?:auf\s+)?(\d{2,3})\s*[.!?]?",
        s,
        flags=re.IGNORECASE,
    )
    if m_handy_hell:
        wert = int(m_handy_hell.group(1))
        if 10 <= wert <= 255:
            return {
                "aktion": "android_steuern",
                "parameter": {
                    "unteraktion": "helligkeit_setzen",
                    "wert": wert,
                    "bestaetigung_erforderlich": True,
                },
                "antwort": f"Soll ich die Handy-Helligkeit auf {wert} stellen?",
            }

    return None


def analysiere_sprachbefehl(text: str) -> Dict[str, Any]:
    """
    Analysiert gesprochenen Freitext auf strukturierte App-Aktionen.
    Unterstuetzt sowohl Einzelbefehle als auch Mehrschritt-Aktionen (z. B. mit 'und').
    """
    rohtext = (text or "").strip()
    if not rohtext:
        return {
            "ist_befehl": False,
            "aktionen": [],
            "antwort": None,
            "rohtext": rohtext,
        }

    # Ganzsatz-Vorrang: Notiz-Befehle als Ganzes uebernehmen (kein Zerschneiden an " und ")
    ganzer = _analysiere_einzelbefehl(rohtext)
    if ganzer and ganzer.get("aktion") in ("notiz_hinzufuegen", "alltag_vorbereiten", "handy_suchen", "pdf_suchen", "pdf_aendern"):
        return {
            "ist_befehl": True,
            "aktionen": [ganzer],
            "aktion": ganzer["aktion"],
            "parameter": ganzer.get("parameter", {}),
            "antwort": ganzer.get("antwort", "Notiz hinzugefügt"),
            "rohtext": rohtext,
        }

    # Segmente aufteilen: " und ", " danach ", " anschließend ", " sowie "
    trenner = re.split(r"\s+(?:und(?:\s+dann)?|danach|anschließend|sowie)\s+", rohtext, flags=re.IGNORECASE)
    gefundene_aktionen: List[Dict[str, Any]] = []

    for seg in trenner:
        befehl = _analysiere_einzelbefehl(seg)
        if befehl:
            gefundene_aktionen.append(befehl)

    # Ein unverstandener Vorsatz kann die Suche oder Handy-Steuerung verneinen oder als Beispiel kennzeichnen.
    if len(gefundene_aktionen) < len(trenner):
        gefundene_aktionen = [
            a for a in gefundene_aktionen
            if a["aktion"] not in ("handy_suchen", "android_steuern")
        ]

    # Blieb ein Teil des Satzes unverstanden, wird kein PDF geändert: Ein halber Auftrag wäre ein anderer Auftrag.
    # Dasselbe gilt für zwei PDF-Aufträge in einem Satz: Die Vorschau zeigt nur einen.
    if len(gefundene_aktionen) < len(trenner) or [a["aktion"] for a in gefundene_aktionen].count("pdf_aendern") > 1:
        gefundene_aktionen = [a for a in gefundene_aktionen if a["aktion"] != "pdf_aendern"]

    # Falls Aufteilung keine Treffer fand, den Gesamtsatz als Ganzes pruefen
    if not gefundene_aktionen and ganzer:
        gefundene_aktionen.append(ganzer)

    # Speichern und Absenden brauchen einen eigenen Satz, nie das Ende einer Kette.
    if len(gefundene_aktionen) > 1:
        gefundene_aktionen = [a for a in gefundene_aktionen if a["aktion"] not in BESTAETIGT]

    if gefundene_aktionen:
        antworten = [a.get("antwort", "") for a in gefundene_aktionen if a.get("antwort")]
        zusammenfassung = " und ".join(antworten) if antworten else "Befehl ausgeführt"
        return {
            "ist_befehl": True,
            "aktionen": gefundene_aktionen,
            "aktion": gefundene_aktionen[0]["aktion"],
            "parameter": gefundene_aktionen[0].get("parameter", {}),
            "antwort": zusammenfassung,
            "rohtext": rohtext,
        }

    return {
        "ist_befehl": False,
        "aktionen": [],
        "aktion": None,
        "parameter": {},
        "antwort": None,
        "rohtext": rohtext,
    }
