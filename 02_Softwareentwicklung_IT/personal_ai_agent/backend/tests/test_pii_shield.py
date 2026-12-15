import sqlite3
import pytest

from app.services.pii_shield import PIIShield


def test_pii_encoding_and_reversibility():
    shield = PIIShield()
    token_seb = shield.register_person("Max Mustermann", aliases=["Max", "Maxi"])
    token_fab = shield.register_person("Mirella")
    token_hh = shield.register_location("Hamburg")
    token_mama = shield.register_role("Mama")

    assert token_seb == "[PERSON_01]"
    assert token_fab.startswith("[PERSON_")
    assert token_hh == "[LOC_01]"
    assert token_mama == "[ROLE_01]"


    original = "Hallo Max Mustermann, deine Mama kommt morgen nach Hamburg und trifft Mirella."
    encoded = shield.encode(original)

    # Sicherstellen, dass keine Klarnamen mehr im encoded Text stehen
    assert "Max Mustermann" not in encoded
    assert "Hamburg" not in encoded
    assert "Mirella" not in encoded
    assert "Mama" not in encoded

    assert "[PERSON_01]" in encoded
    assert "[ROLE_01]" in encoded
    assert "[LOC_01]" in encoded
    assert token_fab in encoded


    # Reversibilitaet pruefen
    decoded = shield.decode(encoded)
    assert decoded == original


def test_alias_and_longest_match_first():
    shield = PIIShield()
    shield.register_person("Max Mustermann", aliases=["Max"])
    shield.register_person("Max Junior")

    text = "Max Mustermann und Max Junior trafen Max im Park."
    encoded = shield.encode(text)

    # Beide spezifischen Namen muessen vollstaendig erfasst sein
    assert "Max Mustermann" not in encoded
    assert "Max Junior" not in encoded

    decoded = shield.decode(encoded)
    assert decoded == text


def test_email_and_phone_masking():
    shield = PIIShield()
    text = "Melde dich unter info@beispiel.de oder telefonisch via +49 170 1234567."
    encoded = shield.encode(text)

    assert "info@beispiel.de" not in encoded
    assert "+49 170 1234567" not in encoded
    assert "[EMAIL_01]" in encoded
    assert "[PHONE_01]" in encoded

    decoded = shield.decode(encoded)
    assert decoded == text


def test_stream_decoding_fragments():
    shield = PIIShield()
    shield.register_person("Max")
    shield.register_location("Hamburg")

    # Simulierte Streaming-Chunks mit zerschnittenen Tokens
    chunks = [
        "Guten Tag ",
        "[PERS",
        "ON_01",
        "], herzlich willkommen in ",
        "[LOC",
        "_01]! ",
        "Hier ist eine normale [Klammer] zum Test.",
    ]

    reconstructed = "".join(shield.decode_stream(chunks))
    erwartet = "Guten Tag Max, herzlich willkommen in Hamburg! Hier ist eine normale [Klammer] zum Test."
    assert reconstructed == erwartet


def test_deterministic_fastpath():
    shield = PIIShield()

    # SQLite In-Memory Dummy-DB
    conn = sqlite3.connect(":memory:")
    cur = conn.cursor()
    cur.execute("CREATE TABLE persons (kennung TEXT, name TEXT);")
    cur.execute("CREATE TABLE photos (fileid INTEGER);")
    cur.execute("CREATE TABLE photo_faces (photo_fileid INTEGER, person_kennung TEXT);")

    cur.execute("INSERT INTO persons VALUES ('Person_001', 'Max');")
    cur.execute("INSERT INTO photos VALUES (1);")
    cur.execute("INSERT INTO photos VALUES (2);")
    cur.execute("INSERT INTO photo_faces VALUES (1, 'Person_001');")
    cur.execute("INSERT INTO photo_faces VALUES (2, 'Person_001');")
    conn.commit()

    # Zaehlanfrage
    antwort = shield.fastpath_statistik("Wie viele Fotos von Max gibt es?", cur)
    assert antwort == "Von Max gibt es 2 Fotos im Archiv."

    # Gesamtanfrage
    antwort_gesamt = shield.fastpath_statistik("Wie viele Fotos haben wir insgesamt?", cur)
    assert antwort_gesamt == "Es sind insgesamt 2 Fotos im Archiv gespeichert."

    # Unbekannte Frage -> Fastpath greift nicht, gibt None zurueck (faellt ans LLM zurueck)
    antwort_unbekannt = shield.fastpath_statistik("Erzähl mir vom Urlaub.", cur)
    assert antwort_unbekannt is None
