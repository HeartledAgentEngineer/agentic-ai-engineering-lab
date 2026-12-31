# Orbi nach Verbindungsabbruch (#949)

Nach einem Netzabbruch versucht Orbi die Verbindung dreimal in derselben Sitzung und im selben Chat erneut. Rückmeldungen und Timer einer abgelösten Verbindung bleiben wirkungslos. Scheitert auch der letzte Versuch, legt Orbi auf, gibt das Mikrofon frei und meldet die Unterbrechung.

Nachweis mit simulierten Verbindungen in frontend/tests/test_sprachverbindung.js. Ein realer Netzwechsel im Auto steht noch aus.
