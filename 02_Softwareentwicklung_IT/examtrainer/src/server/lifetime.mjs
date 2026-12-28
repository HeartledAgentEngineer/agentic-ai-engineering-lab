export function lifetime(now = Date.now, timeout = 120000) {
  let deadline = now() + timeout;
  return {
    pulse() { deadline = now() + timeout; },
    // Ein schließendes Fenster darf anderen Tabs die Frist nicht verkürzen.
    bye() { deadline = Math.max(deadline, now() + 15000); },
    expired() { return now() >= deadline; }
  };
}
