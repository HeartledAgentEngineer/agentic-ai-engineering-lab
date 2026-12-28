const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const html = fs.readFileSync(path.join(__dirname, '..', 'templates', 'index.html'), 'utf8');

function extractFunction(name) {
  const start = html.indexOf(`function ${name}(`);
  const asyncStart = html.indexOf(`async function ${name}(`);
  const idx = (asyncStart !== -1 && (start === -1 || asyncStart < start)) ? asyncStart : start;
  assert.notEqual(idx, -1, `${name} not found in templates/index.html`);
  let depth = 0;
  let started = false;
  for (let i = idx; i < html.length; i += 1) {
    if (html[i] === '{') {
      depth += 1;
      started = true;
    } else if (html[i] === '}') {
      depth -= 1;
      if (started && depth === 0) return html.slice(idx, i + 1);
    }
  }
  throw new Error(`Could not extract ${name}`);
}

const scriptSource = [
  "let _abendArtist = '';",
  "let _abendDate = '';",
  "let _abendVenue = '';",
  "let _abendTour = '';",
  "let _abendActiveTour = '';",
  "let _abendSelectedTour = '';",
  "let _abendSongsVisible = true;",
  "let _abendCoHeadliners = [];",
  extractFunction('_abendEffectiveTour'),
  extractFunction('_abendHeadlinerLabel'),
  extractFunction('_abendSyncHeadlinerUI'),
  extractFunction('_abendUpdateDescription'),
  'globalThis.__testApi = {',
  '  _abendHeadlinerLabel,',
  '  _abendSyncHeadlinerUI,',
  '  _abendUpdateDescription,',
  '  setState(s) {',
  '    if (s.artist !== undefined) _abendArtist = s.artist;',
  '    if (s.date !== undefined) _abendDate = s.date;',
  '    if (s.venue !== undefined) _abendVenue = s.venue;',
  '    if (s.tour !== undefined) _abendTour = s.tour;',
  '    if (s.activeTour !== undefined) _abendActiveTour = s.activeTour;',
  '    if (s.selectedTour !== undefined) _abendSelectedTour = s.selectedTour;',
  '    if (s.coHeadliners !== undefined) _abendCoHeadliners = [...s.coHeadliners];',
  '  },',
  '};',
].join('\n\n');

function setup(supportItems = []) {
  const classes = new Set();
  const elements = {
    'abend-artist-title': { textContent: '' },
    'abend-coheadliner-badge': { style: { display: 'none' }, textContent: '' },
    'abend-main-role-badge': { style: { display: 'none' } },
    'abend-headliners-wrap': {
      classList: {
        add(c) { classes.add(c); },
        remove(c) { classes.delete(c); },
        has(c) { return classes.has(c); },
      },
    },
    'abend-description-preview': { textContent: '' },
    'abend-playlist-name': { value: '', dataset: {} },
  };
  const ctx = {
    document: {
      getElementById(id) { return elements[id] || null; },
      querySelectorAll(sel) {
        if (sel === '#abend-support-list .support-act-item') return supportItems;
        return [];
      },
    },
    Array,
  };
  vm.createContext(ctx);
  vm.runInContext(scriptSource, ctx);
  return { api: ctx.__testApi, elements };
}

test('single headliner keeps classic header, description, and playlist name', () => {
  const support = [{ dataset: { act: 'Opener Gamma' }, querySelector: () => ({ checked: true }) }];
  const { api, elements } = setup(support);
  api.setState({
    artist: 'Band Alpha',
    date: '2026-11-28',
    venue: 'Große Freiheit',
    activeTour: 'Solo Tour 2026',
    coHeadliners: [],
  });
  api._abendSyncHeadlinerUI();
  assert.equal(elements['abend-artist-title'].textContent, 'Band Alpha');
  assert.equal(elements['abend-coheadliner-badge'].style.display, 'none');
  assert.equal(elements['abend-main-role-badge'].style.display, 'none');
  assert.equal(elements['abend-headliners-wrap'].classList.has('headliner-cards-active'), false);
  assert.equal(
    elements['abend-description-preview'].textContent,
    'Solo Tour 2026 | 28.11.2026 | Große Freiheit | Support: Opener Gamma'
  );
  assert.equal(
    elements['abend-playlist-name'].value,
    'Band Alpha — Solo Tour 2026 · 28.11.2026'
  );
});

test('doppel-headliner presents both bands equally in title, badge, description, and playlist name', () => {
  const support = [{ dataset: { act: 'Opener Gamma' }, querySelector: () => ({ checked: true }) }];
  const { api, elements } = setup(support);
  api.setState({
    artist: 'Band Alpha',
    date: '2026-11-28',
    venue: 'Gruenspan',
    activeTour: 'Band Alpha / Band Beta EU/UK Co-Headline Tour 2026',
    coHeadliners: ['Band Beta'],
  });
  api._abendSyncHeadlinerUI();
  assert.equal(elements['abend-artist-title'].textContent, 'Band Alpha & Band Beta');
  assert.equal(elements['abend-coheadliner-badge'].style.display, 'inline-block');
  assert.equal(elements['abend-coheadliner-badge'].textContent, 'Doppel-Headliner');
  assert.equal(elements['abend-main-role-badge'].style.display, 'inline-block');
  assert.equal(elements['abend-headliners-wrap'].classList.has('headliner-cards-active'), true);
  assert.equal(
    elements['abend-description-preview'].textContent,
    'Band Alpha / Band Beta EU/UK Co-Headline Tour 2026 | 28.11.2026 | Gruenspan | Doppel-Headliner: Band Alpha & Band Beta | Support: Opener Gamma'
  );
  assert.equal(
    elements['abend-playlist-name'].value,
    'Band Alpha & Band Beta — Band Alpha / Band Beta EU/UK Co-Headline Tour 2026 · 28.11.2026'
  );
});

test('template exposes co-headliner promotion, demotion, and playlist snapshot hooks', () => {
  assert.match(html, /id="abend-co-headliners"/);
  assert.match(html, /id="abend-coheadliner-badge"/);
  assert.match(html, /id="abend-main-role-badge"/);
  assert.match(html, /function abendPromoteToCoHeadliner\(/);
  assert.match(html, /function abendDemoteCoHeadliner\(/);
  assert.match(html, /function abendRemoveCoHeadliner\(/);
  assert.match(html, /source:\s*'co_headliner'/);
  assert.match(html, /closest\('\.support-act-item, \.co-headliner-card'\)/);
});
