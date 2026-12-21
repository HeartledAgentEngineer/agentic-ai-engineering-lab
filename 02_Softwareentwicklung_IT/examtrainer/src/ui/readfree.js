const preference = "examtrainer.readfree.voice";
let current;
let lastQuestion;
let message = "";

export function chunks(text, limit = 750) {
  const parts = [];
  let rest = text.replace(/https?:\/\/\S+/g, "").trim();
  while (rest.length > limit) {
    const prefix = rest.slice(0, limit);
    let at = Math.max(prefix.lastIndexOf(". "), prefix.lastIndexOf("? "), prefix.lastIndexOf("\n")) + 1;
    if (at < limit / 2) at = prefix.lastIndexOf(" ");
    if (at < 1) at = limit;
    parts.push(rest.slice(0, at).trim());
    rest = rest.slice(at).trim();
  }
  if (rest) parts.push(rest);
  return parts;
}

function status(text) {
  message = text;
  document.querySelectorAll("[data-read-status]").forEach(el => { el.textContent = text; });
  document.querySelectorAll("[data-read-stop]").forEach(el => { el.hidden = !current; });
  document.querySelectorAll("[data-read-pause]").forEach(el => {
    el.hidden = !current?.audio.src;
    el.textContent = current?.audio.paused ? "Fortsetzen" : "Pause";
  });
}

function stop(text = "") {
  const job = current;
  current = null;
  if (job) {
    job.controller.abort();
    job.audio.pause();
    job.audio.removeAttribute("src");
    if (job.url) URL.revokeObjectURL(job.url);
  }
  status(text);
}

async function start(text, voice, label) {
  stop();
  const parts = chunks(text);
  if (!parts.length) return status("Kein Text zum Vorlesen.");
  const job = current = { controller: new AbortController(), audio: new Audio() };
  const signal = job.controller.signal;
  try {
    for (const [i, part] of parts.entries()) {
      status(label + " · Lade " + (i + 1) + "/" + parts.length);
      const response = await fetch("/api/vorlesen", { method:"POST", signal,
        headers:{"Content-Type":"application/json"}, body:JSON.stringify({voice, text:part}) });
      if (!response.ok) throw new Error();
      const blob = await response.blob();
      if (current !== job) return;
      job.url = URL.createObjectURL(blob);
      job.audio.src = job.url;
      await new Promise((resolve, reject) => {
        const cancel = () => reject(new Error());
        signal.addEventListener("abort", cancel, {once:true});
        job.audio.onended = () => { signal.removeEventListener("abort", cancel); resolve(); };
        job.audio.onerror = cancel;
        job.audio.onplay = () => status(label + " · " + (i + 1) + "/" + parts.length);
        job.audio.onpause = () => { if (current === job) status(message); };
        job.audio.play().catch(() => {
          if (current === job) status("Zum Abspielen auf Fortsetzen tippen.");
        });
      });
      URL.revokeObjectURL(job.url);
      job.url = "";
      job.audio.removeAttribute("src");
    }
    if (current === job) stop();
  } catch {
    if (current === job) stop("readFREE nicht verfügbar. Verbindung und Stimme prüfen.");
  }
}

export function mountReader(root) {
  const bar = root.querySelector?.("[data-reader]");
  const key = bar?.dataset.reader;
  if (key !== lastQuestion) {
    if (current) stop();
    message = "";
    lastQuestion = key;
  }
  if (!bar) return;
  const select = bar.querySelector("select");
  try { select.value = localStorage.getItem(preference) || "klaus"; } catch {}
  if (!select.value) select.value = "klaus";
  select.onchange = () => {
    stop();
    try { localStorage.setItem(preference, select.value); } catch {}
  };
  root.querySelectorAll("[data-read]").forEach(button => {
    button.onclick = () => {
      const mode = button.dataset.read;
      let text;
      if (mode === "task") {
        text = [...root.querySelectorAll(".question-stem,.question-ask,.option-body > span:first-child")]
          .map(el => el.innerText.trim()).filter((v,i,a) => v && v !== a[i-1]).join("\n");
      } else if (mode === "draft") {
        text = root.querySelector("#input-loesungsweg").value;
      } else if (mode === "solution") {
        const copy = root.querySelector("#resolution-panel").cloneNode(true);
        copy.querySelectorAll("button, figure, summary, a, details:not(#default-erklaerung-details)").forEach(el => el.remove());
        text = copy.textContent.replace(/\s+/g," ").trim();
      } else {
        text = button.nextElementSibling.innerText;
      }
      start(text, select.value, button.textContent.trim());
    };
  });
  root.querySelectorAll("[data-read-stop]").forEach(b => { b.onclick = () => stop(); });
  root.querySelectorAll("[data-read-pause]").forEach(b => { b.onclick = () => {
    const audio = current?.audio;
    if (audio?.paused) audio.play().catch(() => stop("Wiedergabe blockiert."));
    else audio?.pause();
  }; });
  root.querySelectorAll('[data-action="toggle-voice"]').forEach(b => b.addEventListener("click", () => stop()));
  status(message);
}
