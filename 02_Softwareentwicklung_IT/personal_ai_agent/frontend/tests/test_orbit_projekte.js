// Projekte im Orbit-Bereich (Issue #867): Lage, Wartende, ehrliche Fehlermeldungen. Erfundene Daten, kein Netz.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const elements = {};
const node = tag => ({ tag, style: {}, kinder: [], options: [], value: '', selectedIndex: 0, eigen: '', horcher: {},
    get textContent() { return this.eigen + this.kinder.map(k => typeof k === 'string' ? k : k.textContent).join('|'); },
    set textContent(t) { this.eigen = t; this.kinder = []; },
    append(...k) { this.kinder.push(...k); }, replaceChildren(...k) { this.eigen = ''; this.kinder = k; }, add(k) { this.kinder.push(k); },
    addEventListener(art, f) { this.horcher[art] = f; }, getClientRects: () => [1] });
const document = { hidden: false, getElementById: id => elements[id] ??= node(), createElement: node };
let antwort, abrufe = 0, takt;
const fetch = async () => { abrufe++; return { ok: true, json: async () => structuredClone(antwort) }; };
const P = (projekt, lage, mehr) => ({ projekt, lage, nummer: null, titel: '', url: '', agent: '', schritt: '', zeit: '', pruefung: '', offen: 2, ...mehr });
const ruhe = async () => { for (let i = 0; i < 8; i++) await new Promise(r => setImmediate(r)); };
const text = id => elements[id].textContent;

(async () => {
    antwort = { status: 'kein_zugang' };
    vm.runInNewContext(fs.readFileSync(__dirname + '/../orbit-kanban.js', 'utf8'), { document, fetch, Date,
        Option: function (t, v) { return { textContent: t, value: v }; }, ResizeObserver: class { observe() {} }, setInterval: f => { takt = f; } });
    await ruhe();
    assert.match(text('kanban-stand'), /lässt dieses Handy noch nicht zu/);
    assert.equal(text('orbit-projekte'), '');
    assert.match(text('kanban-stand'), /Einstellungen → Handy/);

    antwort = { status: 'ok', abruf: '2026-01-01T10:00:00Z', karten: [], verlauf: [], limits: null,
        hinweise: [{ art: 'chat', text: 'Beta wartet auf dich' }, { art: 'limit', text: 'Codex ist im Limit.' }],
        projekte: [P('beta', 'wartet', { agent: 'Codex', zeit: new Date(Date.now() - 5 * 60000).toISOString() }),
            P('alpha', 'arbeitet', { agent: 'Claude Code', nummer: 7, worktree: 'wt-alpha', titel: 'Test', schritt: 'Werkzeug Bash', pruefung: 'Prüfung läuft', offen: 1,
                url: 'https://github.com/test/a/issues/7' })] };
    elements['kanban-neu'].horcher.click();
    await ruhe();
    assert.match(text('kanban-stand'), /^Keine Kanban-Karten/);
    const [beta, alpha] = elements['orbit-projekte'].kinder;
    assert.equal(beta.textContent, 'beta|Codex · wartet auf dich · vor 5 Min.|2 offene Aufgaben');
    assert.equal(alpha.textContent, 'alpha|Claude Code · arbeitet|#7 Test|Arbeitsordner: wt-alpha|Zuletzt: Werkzeug Bash|Prüfstand: Prüfung läuft|1 offene Aufgabe');
    assert.equal(alpha.rel, 'noopener noreferrer');
    assert.equal(elements['orbit-hinweise'].kinder.length, 2);

    // Filter gilt auch für die Projekte, trotz Unterstrich oder Bindestrich.
    elements['kanban-projekt'].value = 'alpha';
    elements['kanban-projekt'].horcher.change();
    assert.equal(elements['orbit-projekte'].kinder.length, 1);
    elements['kanban-projekt'].value = '';

    // Mitlesen: nur sichtbar und ohne „wird geladen“. Fehlende Hinweise sind nicht „nichts offen“.
    antwort = { ...antwort, hinweise: null, limits: [{ programm: 'Codex', zustand: 'limit', prozent: 100, reset: '' }, { programm: 'Claude Code', zustand: 'frei', prozent: 41.6, reset: '' }] };
    const vorher = abrufe;
    document.hidden = true;
    takt();
    assert.equal(abrufe, vorher);
    document.hidden = false;
    takt();
    assert.doesNotMatch(text('kanban-stand'), /geladen/);
    await ruhe();
    assert.equal(abrufe, vorher + 1);
    assert.equal(text('orbit-hinweise'), 'Wartende Chats sind gerade nicht lesbar.|Limits: Codex voll · Claude Code 42 %');

    // Bricht die Verbindung ab, bleibt der letzte Stand mit seiner Uhrzeit stehen.
    const online = antwort;
    antwort = { status: 'offline' };
    takt();
    await ruhe();
    assert.match(text('kanban-stand'), /nicht erreichbar.*Letzter Abruf/);
    assert.equal(elements['orbit-projekte'].kinder.length, 2);
    for (const karte of elements['orbit-projekte'].kinder) assert.match(karte.textContent, /^Letzter Stand/);
    assert.match(text('orbit-hinweise'), /Letzter Stand · Limits/);
    antwort = online;
    takt();
    await ruhe();
    assert.doesNotMatch(text('orbit-projekte'), /Letzter Stand/);
    antwort = { ...online, status: 'veraltet' };
    takt();
    await ruhe();
    assert.match(text('orbit-projekte'), /Letzter Stand/);
})().catch(e => { console.error(e); process.exit(1); });
