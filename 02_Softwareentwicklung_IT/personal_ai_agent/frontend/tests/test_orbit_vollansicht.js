// test_orbit_vollansicht.js — OrbitDesk-Mobilvariante im OrbitDesk-Tab (#867).
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const feDir = path.join(__dirname, '..');
const html = fs.readFileSync(path.join(feDir, 'index.html'), 'utf8');
const js = fs.readFileSync(path.join(feDir, 'orbit-kanban.js'), 'utf8');

test('index.html enthaelt Vollansicht-Umschalter, Statusfeld, iframe und Cache-Stand', () => {
    assert.ok(html.includes('id="orbit-vollansicht-btn"'));
    assert.ok(html.includes('id="orbit-vollansicht-box"'));
    assert.ok(html.includes('id="orbit-vollansicht-status"'));
    assert.ok(html.includes('id="orbit-vollansicht-frame"'));
    assert.ok(html.includes('orbit-kanban.js?v=20261231C'));
});

test('orbit-kanban.js nutzt kein innerHTML fuer Vollansicht und prueft /api/orbitdesk-ui/pruefen', () => {
    assert.equal(js.includes('innerHTML'), false);
    assert.ok(js.includes('/api/orbitdesk-ui/pruefen'));
    assert.ok(js.includes("daten.url.startsWith('/api/orbitdesk-ui/')"));
    assert.ok(js.includes('vollansichtUmschalten'));
});
