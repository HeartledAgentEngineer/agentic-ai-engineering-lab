if (location.protocol.startsWith("http")) {
  const pulse = () => fetch("/api/heartbeat", {method:"POST", cache:"no-store"}).catch(() => {});
  pulse();
  setInterval(pulse, 30000);
  addEventListener("pageshow", pulse);
  addEventListener("pagehide", () => navigator.sendBeacon?.("/api/bye", ""));
}
