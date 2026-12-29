  // Auto-Reload nach Server-Neustart (#179): prüft start_id über /api/version, unterbricht nie laufenden Anruf
  var serverStartId = "";
  function versionPruefen() {
    if (!token()) { return; }
    fetch("/api/version", { headers: { Authorization: "Bearer " + token() } })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) {
        if (!d || !d.start_id) { return; }
        if (!serverStartId) { serverStartId = d.start_id; return; }
        if (d.start_id !== serverStartId && !cfUngesendet() && !chatSendet && !(fokusProjekt && el("chat-text").value.trim()) && !entwurfOffen() && !anrufAktiv && !ruf && !diktat) { location.reload(); }
      })
      .catch(function () {});
  }

  energieZeigen([], [], {});
  anmeldungAusCode(function () { anmeldungZeigen(false); laden(); cfHolen(); verlaufLaden().then(anrufAbholen); hinweiseLaden(); versionPruefen(); fragenLaden(); });
  aktivTakt(signaleLaden, 4000);
  setInterval(hinweiseLaden, 60000);
  setInterval(fragenLaden, 60000);
  setInterval(versionPruefen, 15000);
  sparAnwenden();
  requestAnimationFrame(zeichnen);
