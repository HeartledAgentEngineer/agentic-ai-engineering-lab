"""WhatsApp-Bilder ihrer Nachricht zuordnen (Issue #635, Schritt 1). Alles erfunden, kein Netz."""
import base64
import hashlib
import json
import sqlite3
import sys
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "handy"))
import whatsapp_bilder_zuordnen as z  # noqa: E402

ORDNER = "Media/WhatsApp Images/"


def sha(name):
    return hashlib.sha256(name.encode())


def zeile(pfad, fileid, zustand="hochgeladen"):
    return {"zustand": zustand, "pfad": pfad, "sha256": sha(pfad).hexdigest(), "kennung": f"k{fileid}", "ordner_id": 1,
            "cloud_name": "x.jpg", "fileid": fileid}


@pytest.fixture
def lauf(tmp_path, monkeypatch):
    con = sqlite3.connect(":memory:")
    con.executescript("CREATE TABLE message (_id INTEGER PRIMARY KEY, chat_row_id, from_me, timestamp, sender_jid_row_id, text_data);"
                      "CREATE TABLE message_media (message_row_id, file_path, file_hash);")
    b64 = lambda n: base64.b64encode(sha(n).digest()).decode()  # noqa: E731
    for mid, chat, mir, absender, pfad, summe in (
            (1, 7, 0, 5, "IMG-A.jpg", b64("empfangen/IMG-A.jpg")), (2, 8, 1, 0, "Sent/IMG-B.jpg", None),
            (3, 9, 1, 0, "Sent/IMG-B.jpg", None), (4, 7, 0, 5, "IMG-C.jpg", b64("anderes Bild")),
            (5, 7, 0, 6, "IMG-B.jpg", None), (6, 7, 0, 6, "Private/IMG-D.jpg", None)):
        con.execute("INSERT INTO message VALUES (?,?,?,?,?,'erfundener Geheimtext')", (mid, chat, mir, 1000 + mid, absender))
        con.execute("INSERT INTO message_media VALUES (?,?,?)", (mid, ORDNER + pfad, summe))

    @contextmanager
    def datenbank(roh):
        yield con
    monkeypatch.setattr(z.lesen, "hauptsicherung", lambda args: (b"", N(st_mtime=0), "", [], b""))
    monkeypatch.setattr(z.lesen, "datenbank", datenbank)
    manifest, ziel = tmp_path / "manifest.jsonl", tmp_path / "zuordnung.json"
    zeilen = [zeile("empfangen/IMG-A.jpg", 11), zeile("gesendet/IMG-B.jpg", 12), zeile("empfangen/IMG-C.jpg", 13),
              zeile("empfangen/IMG-D.jpg", 14), zeile("empfangen/IMG-E.jpg", 15, "upload_begonnen")]
    manifest.write_text("".join(json.dumps(e) + "\n" for e in zeilen), encoding="utf-8")
    return lambda *a: z.main(["--manifest", str(manifest), "--ziel", str(ziel), *a]), ziel, manifest


def test_manifestpfad_wie_beim_hochladen():
    """Das Hochladen benennt Bilder ``<kategorie>/<name>``; aendert sich das, passt hier nichts mehr."""
    quelle = Path(z.hochladen.__file__).read_text(encoding="utf-8")
    assert 'rel = f"{e.kategorie}/{e.name}"' in quelle and z.gemeinsam.GESENDET_ORDNER == "Sent"


def test_probelauf_zeigt_nur_zahlen_und_schreibt_nicht(lauf, capsys):
    start, ziel, _ = lauf
    assert start() == 0 and not ziel.exists()
    aus = capsys.readouterr().out
    for teil in ("Hochgeladene Bilder: 4, zugeordnet: 2", "belegt: 1, nur ueber den Dateipfad: 1", "in mehreren Nachrichten: 1",
                 "ohne Nachricht in der Sicherung: 1, Pruefsumme passt nicht: 1", "Probelauf"):
        assert teil in aus
    assert "IMG" not in aus and "Geheim" not in aus


def test_speichert_nur_kennungen_und_alle_nachrichten(lauf):
    start, ziel, _ = lauf
    assert start("--schreiben") == 0
    text = ziel.read_text(encoding="utf-8")
    bilder = json.loads(text)["bilder"]
    assert bilder["11"] == {"belegt": True, "nachrichten": [
        {"nachricht": 1, "chat": 7, "zeit_ms": 1001, "gesendet": False, "absender": 5}]}
    # Gesendet und empfangen haben denselben Dateinamen, zaehlen aber getrennt.
    assert [n["nachricht"] for n in bilder["12"]["nachrichten"]] == [2, 3] and set(bilder) == {"11", "12"}
    assert "IMG" not in text and "Geheim" not in text


def test_ziel_im_projekt_und_kaputtes_manifest_brechen_ab(lauf, capsys):
    start, ziel, manifest = lauf
    assert start("--schreiben", "--ziel", str(Path(__file__).parent / "zuordnung.json")) == 2
    manifest.write_text("{kaputt\n", encoding="utf-8")
    assert start("--schreiben") == 3 and not ziel.exists()
    assert "Manifest" in capsys.readouterr().err
