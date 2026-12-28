# Das Archiv kennt die Mitglieder von WhatsApp-Gruppen (28.12.2026, Issue #636)

Bisher suchte „Was habe ich mit X über Y geschrieben?“ nur im Einzelchat. Gruppen, in denen X mitschreibt, blieben außen vor.

**Import** (`backend/scripts/whatsapp_gruppen.py`, aufgerufen von `whatsapp_db_import.py`)
- Liest je Gruppe die Mitgliederliste und wer sonst im Verlauf vorkommt. Wer nur im Verlauf steht, ist als „heute nicht in der Liste“ gekennzeichnet.
- Namen kommen aus dem Telefonbuch, sonst aus dem WhatsApp-Anzeigenamen. Mitglieder ohne Namen werden nur gezählt, Nummern werden nicht gespeichert.
- Der Einzelchat einer Person wird über dieselbe WhatsApp-Kennung verknüpft, nie über gleiche Namen.
- Ablage neben dem Archiv in `whatsapp_kennungen.json`, von dort im Index (`meta`, Schlüssel `gruppen_mitglieder`). Bestehende Archivtexte bleiben unverändert.
- `tools/whatsapp/zuordnung_bauen.py` schreibt je Gruppenmitglied zusätzlich `jid_row_id`, die Zeilennummer in der WhatsApp-Datenbank. Erst mit einer neu gebauten Zuordnung gelten Telefonbuchnamen auch für Mitglieder ohne Einzelchat.

**Suche**
- `archiv_suchen` mit Kontakt und die automatische Suche vor einer Antwort nehmen Stellen aus gemeinsamen Gruppen dazu. Der eigene Chat behält den größeren Teil der Plätze.
- Hat jemand keinen Einzelchat, sucht `archiv_suchen` in den Gruppen dieser Person. Passen mehrere, fragt Orbi nach.
- Ohne Thema („Was war das Letzte mit X?“) zählt weiter nur der Einzelchat.
- Neues Werkzeug `whatsapp_gruppen`: „In welchen Gruppen ist X?“ und „Wer ist in der Gruppe Y?“

**Grenzen**
- Wirkt erst nach dem nächsten WhatsApp-Import mit anschließender Index-Pflege. Bis dahin sagt Orbi, dass die Mitglieder noch nicht eingelesen sind.
- In früher importierten Gruppennachrichten fehlt teils die Angabe, wer schrieb. Orbi soll sie dann niemandem zuschreiben.
- Nur mit erfundenen Daten geprüft, an der echten Sicherung noch nicht gelaufen.

**Bibliothek:** keine, die Mitgliedertabellen liest bereits `zuordnung_bauen.py`.

Tests: `backend/tests/test_whatsapp_gruppen.py`.
