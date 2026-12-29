"""Synthetische Tests & 20-Fragen-Messung fuer Gespraechs-Zusammenhang (#698 Schritt 1 & 2).

Alle Gespraeche und Fragen sind rein erfunden (in tmp_path).
Prueft:
- Aufbau von gespraech_zusammenhang + FTS5-Index ohne Aenderung an Originaltabellen
- Strikte Trennung von Nutzer- und KI-Aussagen in der Kurzfassung
- Rueckwaertskompatibilitaet ohne gespraech_zusammenhang-Tabelle
- Messbare Verbesserung der Trefferquote an 20 typischen Fragen (vorher vs. nachher)
- Anzeige von zusammenhang (thema, kurzfassung, zeitraum) an Fundstellen
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from app.services.archiv_suche import SCHEMA_SQL, ArchivSuche
from app.services.archiv_zusammenhang import trefferquote_messen, zusammenhaenge_aufbauen


# 20 erfundene KI-Gespraeche: Thema steht im Titel/Start, die spaetere Entscheidung in Chunk 2
# (typischer Fall aus #698: ein spaeterer Abschnitt nennt das Oberthema nicht noch einmal).
_SZENARIEN = [
    ("c01", "Balkonsolar Speicherplanung", "2025-03-04", "Ich plane eine kleine Solaranlage fuer den Balkon.", "Ein 800-Watt-Wechselrichter passt gut.", "Am Freitag bestellen wir die Halterung aus Aluminium."),
    ("c02", "Kuechenumbau Arbeitsplatte", "2025-03-11", "Wir wollen die alte Kuechenplatte tauschen.", "Eiche geölt oder Quarzkomposit waeren robust.", "Wir nehmen die helle Eichenplatte mit 4 cm Staerke."),
    ("c03", "Radtour Bodensee Etappen", "2025-04-02", "Ich plane vier Tage Radfahren am See.", "Start in Konstanz mit 60 km pro Tag ist angenehm.", "Die zweite Uebernachtung buchen wir in Meersburg."),
    ("c04", "Heimnetz Routerwechsel", "2025-04-15", "Mein alter Router verliert oft das WLAN.", "Ein Modell mit Wi-Fi 6 und separatem Gastnetz hilft.", "Das Gastnetz bekommt einen eigenen IP-Bereich."),
    ("c05", "Lauftraining Halbmarathon", "2025-05-01", "Ich will in zwoelf Wochen einen Halbmarathon laufen.", "Drei Einheiten pro Woche reichen fuer den Einstieg.", "Sonntags bleibt der lange ruhige Dauerlauf gesetzt."),
    ("c06", "Kaffeemuehle Mahlgrad", "2025-05-12", "Mein Espresso laeuft zu schnell durch.", "Etwas feiner mahlen und 18 Gramm dosieren.", "Auf Stufe vier dauert der Bezug genau 28 Sekunden."),
    ("c07", "Gartenbewaesserung Tropfschlauch", "2025-05-20", "Die Tomaten brauchen im Urlaub Wasser.", "Eine Zeitschaltuhr mit Tropfschlauch spart Arbeit.", "Morgens um sechs Uhr reichen zehn Minuten."),
    ("c08", "Schreibtisch Ergonomie", "2025-06-03", "Nach langen Tagen schmerzt mein Nacken.", "Monitor auf Augenhoehe und hoehenverstellbarer Tisch.", "Die Tischhoehe im Stehen steht jetzt auf 112 cm."),
    ("c09", "Steuerbelege Ordnerstruktur", "2025-06-14", "Ich will meine Belege uebersichtlich ablegen.", "Vier Jahresordner nach Kategorien reichen aus.", "Handwerkerrechnungen landen immer im Ordner eins."),
    ("c10", "Fotoarchiv Sicherungsplan", "2025-06-25", "Wie sichere ich meine Familienfotos doppelt?", "Eine lokale Festplatte plus verschluesselte Cloud.", "Jeden ersten Sonntag laeuft der Abgleich automatisch."),
    ("c11", "Sauerteig Brotbacken", "2025-07-04", "Mein Roggenbrot geht nicht richtig auf.", "Mehr Zeit bei 24 Grad und weniger Hefe helfen.", "Die Stockgare ueber Nacht im Kuehlschrank klappt prima."),
    ("c12", "Konzertreise Zugverbindung", "2025-07-18", "Ich fahre naechsten Monat nach Hamburg zum Konzert.", "Der fruehe ICE hat meistens guenstige Sparpreise.", "Rueckfahrt am Sonntag um elf Uhr ist reserviert."),
    ("c13", "Winterreifen Wechseltermin", "2025-08-05", "Wann lohnt sich der Reifenwechsel fruehestens?", "Ab Oktober nach der O-bis-O-Faustregel.", "Die Werkstatt hat am 14. Oktober noch einen Termin."),
    ("c14", "Buchclub Herbstauswahl", "2025-08-19", "Wir suchen ein neues Buch fuer den Herbst.", "Ein kurzer Roman unter 300 Seiten liest sich leicht.", "Die Mehrheit stimmt fuer den Krimi aus dem Norden."),
    ("c15", "Heizkoerper Entlueften", "2025-09-02", "Im Arbeitszimmer gluckert der Heizkoerper.", "Mit dem Vierkantschluessel kurz Luft ablassen.", "Danach muss der Wasserdruck wieder auf 1,5 bar."),
    ("c16", "Wochenendtrip Schwarzwald", "2025-09-14", "Wir moechten im Herbst zwei Tage wandern gehen.", "Rund um den Feldberg gibt es schoene Rundwege.", "Die Huette hat am Samstagabend Kaesespaetzle."),
    ("c17", "Notstrom Powerstation", "2025-09-28", "Fuer den Campingbus suche ich eine Powerstation.", "LiFePO4-Zellen halten deutlich laenger.", "Mit 1000 Wh reicht sie fuer drei Tage Kuehlbox."),
    ("c18", "Gitarre Saitenwechsel", "2025-10-08", "Die Akustikgitarre klingt dumpf.", "Neue Phosphor-Bronze-Saiten bringen Brillanz.", "Staerke 11er laesst sich deutlich leichter greifen."),
    ("c19", "Schlafzimmer Verdunklung", "2025-10-19", "Die Strassenlaterne scheint ins Schlafzimmer.", "Ein blickdichtes Plissee direkt am Rahmen hilft.", "Die graue Stoffvariante laesst kein Licht durch."),
    ("c20", "Weihnachtsmenue Einkaufsliste", "2025-11-03", "Ich plane das Essen fuer den Heiligabend.", "Ein Gericht zum Vorbereiten spart am Abend Stress.", "Der Rotkohl wird schon zwei Tage vorher gekocht."),
]

# 20 typische Fragen:
# - 10 Kontext-/Themenfragen (Oberthema steht im Gespraechstitel/Zusammenhang, nicht woertlich im Chunk)
# - 10 Basisfragen mit Woertern direkt aus den Chunks (pruefen zugleich Null-Rueckschritt)
_FRAGEN_20 = [
    {"frage": "Balkonsolar Speicherplanung", "erwartet_chat": "c01"},
    {"frage": "Kuechenumbau Arbeitsplatte", "erwartet_chat": "c02"},
    {"frage": "Radtour Bodensee Etappen", "erwartet_chat": "c03"},
    {"frage": "Heimnetz Routerwechsel", "erwartet_chat": "c04"},
    {"frage": "Kaffeemuehle Mahlgrad", "erwartet_chat": "c06"},
    {"frage": "Schreibtisch Ergonomie", "erwartet_chat": "c08"},
    {"frage": "Steuerbelege Ordnerstruktur", "erwartet_chat": "c09"},
    {"frage": "Fotoarchiv Sicherungsplan", "erwartet_chat": "c10"},
    {"frage": "Sauerteig Brotbacken", "erwartet_chat": "c11"},
    {"frage": "Schlafzimmer Verdunklung", "erwartet_chat": "c19"},
    {"frage": "Halbmarathon Dauerlauf", "erwartet_chat": "c05"},
    {"frage": "Tomaten Tropfschlauch", "erwartet_chat": "c07"},
    {"frage": "Hamburg Sparpreise Rueckfahrt", "erwartet_chat": "c12"},
    {"frage": "Reifenwechsel Werkstatt Oktober", "erwartet_chat": "c13"},
    {"frage": "Roman Krimi Norden", "erwartet_chat": "c14"},
    {"frage": "Heizkoerper Wasserdruck", "erwartet_chat": "c15"},
    {"frage": "Feldberg Huette Kaesespaetzle", "erwartet_chat": "c16"},
    {"frage": "Campingbus Powerstation Kuehlbox", "erwartet_chat": "c17"},
    {"frage": "Akustikgitarre Phosphor Saiten", "erwartet_chat": "c18"},
    {"frage": "Heiligabend Rotkohl gekocht", "erwartet_chat": "c20"},
]


def _baue_test_index(pfad: Path) -> None:
    con = sqlite3.connect(str(pfad))
    con.executescript(SCHEMA_SQL)
    msg_id = 1
    chunk_id = 1
    for cid, titel, tag, user_1, ki_1, user_2 in _SZENARIEN:
        con.execute(
            "INSERT INTO gespraeche (conversation_id, source, title, quelldatei, von, bis, anzahl_nachrichten, anzahl_chunks) "
            "VALUES (?, 'chatgpt', ?, 'normalized/messages.jsonl', ?, ?, 3, 2)",
            (cid, titel, f"{tag}T10:00:00Z", f"{tag}T10:20:00Z"),
        )
        m1, m2, m3 = msg_id, msg_id + 1, msg_id + 2
        msg_id += 3
        con.executemany(
            "INSERT INTO nachrichten (id, conversation_id, source, timestamp, role, text, title) VALUES (?, ?, 'chatgpt', ?, ?, ?, ?)",
            [
                (m1, cid, f"{tag}T10:00:00Z", "user", user_1, titel),
                (m2, cid, f"{tag}T10:05:00Z", "assistant", ki_1, titel),
                (m3, cid, f"{tag}T10:20:00Z", "user", user_2, titel),
            ],
        )
        # Chunk 1: Einstieg + KI-Antwort; Chunk 2: spaetere Entscheidung (ohne Oberthema im Text)
        c1, c2 = chunk_id, chunk_id + 1
        chunk_id += 2
        con.executemany(
            "INSERT INTO chunks (id, conversation_id, source, text, nachricht_ids, beginn, ende, title, teil) "
            "VALUES (?, ?, 'chatgpt', ?, ?, ?, ?, ?, ?)",
            [
                (c1, cid, f"{user_1} {ki_1}", json.dumps([m1, m2]), f"{tag}T10:00:00Z", f"{tag}T10:05:00Z", titel, 0),
                (c2, cid, user_2, json.dumps([m3]), f"{tag}T10:20:00Z", f"{tag}T10:20:00Z", titel, 1),
            ],
        )
    con.execute("INSERT INTO chunks_fts(chunks_fts) VALUES('rebuild')")
    con.commit()
    con.close()


def test_zusammenhang_aufbauen_trennt_nutzer_und_ki_und_laesst_originale_unveraendert(tmp_path):
    db_pfad = tmp_path / "archiv_index.db"
    _baue_test_index(db_pfad)

    con = sqlite3.connect(str(db_pfad))
    vorher_nachrichten = con.execute("SELECT id, role, text FROM nachrichten ORDER BY id").fetchall()
    vorher_chunks = con.execute("SELECT id, text FROM chunks ORDER BY id").fetchall()
    con.close()

    res = zusammenhaenge_aufbauen(db_pfad)
    assert res == {"status": "ok", "anzahl": 20}

    con = sqlite3.connect(str(db_pfad))
    nachher_nachrichten = con.execute("SELECT id, role, text FROM nachrichten ORDER BY id").fetchall()
    nachher_chunks = con.execute("SELECT id, text FROM chunks ORDER BY id").fetchall()
    z01 = con.execute(
        "SELECT thema, kurzfassung, von, bis FROM gespraech_zusammenhang WHERE conversation_id = 'c01'"
    ).fetchone()
    con.close()

    assert nachher_nachrichten == vorher_nachrichten
    assert nachher_chunks == vorher_chunks
    assert z01 is not None
    assert z01[0] == "Balkonsolar Speicherplanung"
    assert "Nutzer:" in z01[1] and "KI:" in z01[1]
    assert "800-Watt-Wechselrichter" in z01[1].split("KI:")[1]
    assert z01[2] == "2025-03-04" and z01[3] == "2025-03-04"


def test_messung_20_fragen_vorher_vs_nachher_und_anzeige_an_fundstelle(tmp_path):
    db_pfad = tmp_path / "archiv_index.db"
    _baue_test_index(db_pfad)

    # Rueckwaertskompatibilitaet: ohne gespraech_zusammenhang-Tabelle laeuft Suche fehlerfrei
    dienst = ArchivSuche(pfad=str(db_pfad), frage_einbetter=lambda _t: None)
    alt_ergebnis = dienst.hybrid("Balkonsolar Aluminium Halterung", top_k=3, modus="volltext")
    assert alt_ergebnis["modus"] == "volltext"

    # Jetzt Zusammenhang aufbauen und 20-Fragen-Messung vorher vs. nachher fahren
    zusammenhaenge_aufbauen(db_pfad)
    messung = trefferquote_messen(db_pfad, _FRAGEN_20, top_k=3)
    assert messung["anzahl_fragen"] == 20
    assert messung["vorher_treffer"] == 11
    assert messung["nachher_treffer"] == 20
    assert messung["delta_treffer"] == 9
    assert messung["verbessert"] is True

    # Fundstelle traegt Thema, Kurzfassung und Zeitraum
    neu_ergebnis = dienst.hybrid("Balkonsolar Aluminium Halterung", top_k=3, modus="volltext")
    assert neu_ergebnis["anzahl"] >= 1
    treffer = next(t for t in neu_ergebnis["treffer"] if t["zeiger"]["chat_kennung"] == "c01")
    assert treffer["zusammenhang"]["thema"] == "Balkonsolar Speicherplanung"
    assert "Nutzer:" in treffer["zusammenhang"]["kurzfassung"]
    assert treffer["zusammenhang"]["zeitraum"] == "2025-03-04"
