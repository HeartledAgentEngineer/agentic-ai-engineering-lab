"""Mail-Werkzeug, Modul 1: Bewerbungstracker (#283, Schritt 1 #284).

Der Agent liest Bewerbungsmails, stuft sie ein, ordnet sie einer Bewerbung zu
und meldet Statuswechsel. Gespeichert werden nur Kennungen, Hashes, Einstufung,
Zuordnung und Protokoll — nie Mailtexte, Betreffzeilen oder Adressen.

Bausteine:
  modelle      Datenklassen (Mailkopf, Ordner, Adapter-Ergebnis)
  tracker_db   SQLite-Schema und Transaktionen
  status       Statusregeln (nur vorwärts, Endzustände)
  einstufung   Regeln, Maskierung, Modell nur bei Zweifel
  zuordnung    eindeutige Zuordnung Mail → Bewerbung
  mitteilung   Zustellung ohne Doppelsendung
  lauf         Lauf-Sperre und Ablauf je Konto/Ordner
  attrappe     Attrappen-Adapter für Tests und Probeläufe
"""
