const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const template = fs.readFileSync(path.join(__dirname, '..', 'templates', 'index.html'), 'utf8');

function extractFunction(name) {
  const start = template.indexOf(`function ${name}(`);
  const asyncStart = template.indexOf(`async function ${name}(`);
  const at = start < 0 ? asyncStart : asyncStart < 0 ? start : Math.min(start, asyncStart);
  assert.notEqual(at, -1, `missing ${name}`);
  const brace = template.indexOf('{', at);
  let depth = 0;
  let quote = '';
  let escaped = false;
  for (let i = brace; i < template.length; i++) {
    const char = template[i];
    if (quote) {
      if (escaped) escaped = false;
      else if (char === '\\') escaped = true;
      else if (char === quote) quote = '';
      continue;
    }
    if (char === '"' || char === "'" || char === '`') { quote = char; continue; }
    if (char === '{') depth++;
    if (char === '}' && --depth === 0) return template.slice(at, i + 1);
  }
  throw new Error(`unterminated ${name}`);
}

function makeRichContainer(initialHtml = '') {
  const classes = new Set();
  const container = {
    dataset: {},
    style: {display: 'block'},
    innerHTML: initialHtml,
    classList: {
      add(c) { classes.add(c); },
      remove(c) { classes.delete(c); },
      contains(c) { return classes.has(c); },
    },
    querySelectorAll(sel) {
      if (sel === '.setlist-loading-bar, .setlist-cancel-note' || sel === '.setlist-loading-bar' || sel === '.setlist-cancel-note') {
        const matches = [];
        if ((sel.includes('setlist-loading-bar')) && container.innerHTML.includes('setlist-loading-bar')) {
          matches.push({
            remove() {
              container.innerHTML = container.innerHTML.replace(
                /<!--loading-bar-start-->[\s\S]*?<!--loading-bar-end-->/g,
                ''
              );
            },
          });
        }
        if ((sel.includes('setlist-cancel-note')) && container.innerHTML.includes('setlist-cancel-note')) {
          matches.push({
            remove() {
              container.innerHTML = container.innerHTML.replace(
                /<div class="setlist-cancel-note"[^>]*>[\s\S]*?<\/div>/g,
                ''
              );
            },
          });
        }
        return matches;
      }
      return [];
    },
    insertAdjacentHTML(pos, html) {
      if (pos === 'afterbegin') container.innerHTML = html + container.innerHTML;
    },
    querySelector() { return null; },
  };
  return container;
}

function setupMain(fetchImpl, initialHtml = '') {
  const songList = makeRichContainer(initialHtml);
  const elements = {
    'abend-song-list': songList,
    'abend-songs-label': {textContent: ''},
    'abend-tour': {textContent: ''},
    'abend-tour-select-btn': {style: {display: 'none'}, textContent: '', title: '', onclick: null},
    'abend-description-preview': {textContent: ''},
    'abend-playlist-name': {value: '', dataset: {}},
  };
  const scriptSource = [
    "let _abendArtist = 'Band Alpha';",
    "let _abendDate = '2026-11-28';",
    "let _abendVenue = 'Sample Club';",
    "let _abendCity = '';",
    "let _abendTour = '';",
    "let _abendActiveTour = '';",
    "let _abendSelectedTour = '';",
    "let _abendUserPickedTour = false;",
    "let _abendFetchSeq = 0;",
    "let _abendTourOptions = [];",
    "let _abendCoHeadliners = [];",
    "let _abendFetchController = null;",
    "let _abendFetchToken = 0;",
    "let HAS_KI = false;",
    "const excludedSongs = new Set();",
    extractFunction('_esc'),
    extractFunction('_abendEffectiveTour'),
    extractFunction('_abendTourDisplayLabel'),
    extractFunction('_abendBuildLoadingBarHtml'),
    extractFunction('_abendRenderLoadingBar'),
    extractFunction('_abendClearLoadingBar'),
    extractFunction('_abendShowCancelNote'),
    extractFunction('abendCancelFetch'),
    extractFunction('_abendUpdateDescription'),
    extractFunction('_abendFetchSongs'),
    'globalThis.__mainTest = { _abendFetchSongs, abendCancelFetch, setArtist(a){ _abendArtist = a; } };',
  ].join('\n\n');

  const ctx = vm.createContext({
    document: {
      getElementById(id) { return elements[id] || null; },
      querySelectorAll() { return []; },
    },
    window: {},
    fetch: fetchImpl,
    AbortController,
    getTypeSongCounts: () => ({konzert_songs: 8, festival_songs: 8}),
    _applyBadge() {},
    updateBulkButtonsState() {},
    Set, Array, Object, JSON, encodeURIComponent, console,
  });
  vm.runInContext(scriptSource, ctx);
  return {api: ctx.__mainTest, songList, elements};
}

function setupSupport(fetchImpl, initialHtml = '') {
  const songEl = makeRichContainer(initialHtml);
  songEl.dataset.artist = 'Support Beta';
  const arrow = {textContent: ''};
  const button = {disabled: false, textContent: 'Neu laden'};
  const select = {value: '__best_of__', disabled: false};
  const item = {
    dataset: {},
    _tourLoaded: false,
    _tourOptions: [
      {value: '', label: 'Setlist-Typ wählen'},
      {value: '__best_of__', label: '⭐ Best-of Setlist'},
    ],
    classList: {add() {}, remove() {}},
    querySelector(sel) {
      if (sel === '.support-act-songs') return songEl;
      if (sel === '.act-arrow') return arrow;
      if (sel === '.support-refresh-btn') return button;
      if (sel === '.abend-support-tour-select') return select;
      return null;
    },
  };
  songEl.closest = () => item;
  select.closest = () => item;
  button.closest = () => item;

  const ctx = vm.createContext({
    fetch: fetchImpl,
    AbortController,
    HAS_KI: false,
    excludedSongs: new Set(),
    getTypeSongCounts: () => ({konzert_songs: 8, festival_songs: 8}),
    _applyBadge() {},
    updateBulkButtonsState() {},
    Set, Object, JSON, encodeURIComponent, console,
  });
  for (const name of [
    '_esc', '_abendTourDisplayLabel', '_abendBuildLoadingBarHtml',
    '_abendRenderLoadingBar', '_abendClearLoadingBar', '_abendShowCancelNote',
    'supportCancelLoad', '_abendLoadSupportSongs',
  ]) {
    vm.runInContext(extractFunction(name), ctx);
  }
  return {ctx, item, songEl, button, select, arrow};
}

test('main act loading bar shows band, tour name, Spotify phase, and keeps existing rows during reload', async () => {
  const existingRow = '<div class="song-row" data-song="Existing Track">🎵 Existing Track</div>';
  const phasesObserved = [];
  let finishSpotify;
  const spotifyGate = new Promise(resolve => { finishSpotify = resolve; });

  const {api, songList} = setupMain(async (url) => {
    if (url === '/more_songs') {
      phasesObserved.push({
        phase: 'during_more_songs',
        html: songList.innerHTML,
        isLoading: songList.classList.contains('is-loading'),
      });
      return {
        json: async () => ({
          songs: ['Track One'],
          uris: {},
          badges: {'Track One': 'setlist'},
          scores: {'Track One': 0.9},
          play_counts: {'Track One': 12},
          concerts_analyzed: 15,
          tour_name: 'Alpha/Beta Co-Headline Tour 2026',
        }),
      };
    }
    if (url === '/check_spotify') {
      phasesObserved.push({
        phase: 'during_check_spotify',
        html: songList.innerHTML,
        isLoading: songList.classList.contains('is-loading'),
      });
      await spotifyGate;
      return {json: async () => ({results: {'Track One': 'spotify:track:synth1'}})};
    }
    return {json: async () => ({})};
  }, existingRow);

  const pending = api._abendFetchSongs('concert', 'Alpha/Beta Co-Headline Tour 2026', true);
  await new Promise(r => setTimeout(r, 15));
  finishSpotify();
  await pending;

  assert.equal(phasesObserved.length, 2);
  assert.equal(phasesObserved[0].isLoading, true);
  assert.match(phasesObserved[0].html, /setlist-loading-bar/);
  assert.match(phasesObserved[0].html, /Band Alpha/);
  assert.match(phasesObserved[0].html, /Alpha\/Beta Co-Headline Tour 2026/);
  assert.match(phasesObserved[0].html, /Setlist\.fm/);
  assert.match(phasesObserved[0].html, /Existing Track/);
  assert.match(phasesObserved[0].html, /abendCancelFetch\(\)/);

  assert.equal(phasesObserved[1].isLoading, true);
  assert.match(phasesObserved[1].html, /Spotify-Abgleich/);
  assert.match(phasesObserved[1].html, /Existing Track/);

  assert.equal(songList.classList.contains('is-loading'), false);
  assert.doesNotMatch(songList.innerHTML, /setlist-loading-bar/);
  assert.match(songList.innerHTML, /Track One/);
});

test('abendCancelFetch aborts in-flight /more_songs via AbortController, skips /check_spotify, and keeps rows', async () => {
  const existingRow = '<div class="song-row" data-song="Kept Track">🎵 Kept Track</div>';
  const calls = [];
  let signalCaptured = null;

  const {api, songList} = setupMain((url, opts) => {
    calls.push(url);
    signalCaptured = opts.signal;
    return new Promise((_, reject) => {
      opts.signal.addEventListener('abort', () => {
        const err = new Error('The operation was aborted');
        err.name = 'AbortError';
        reject(err);
      });
    });
  }, existingRow);

  const pending = api._abendFetchSongs('concert', 'Alpha/Beta Co-Headline Tour 2026', true);
  assert.match(songList.innerHTML, /setlist-loading-bar/);
  assert.equal(signalCaptured.aborted, false);

  api.abendCancelFetch();
  await pending;

  assert.equal(signalCaptured.aborted, true);
  assert.deepEqual(calls, ['/more_songs']);
  assert.equal(songList.classList.contains('is-loading'), false);
  assert.doesNotMatch(songList.innerHTML, /setlist-loading-bar/);
  assert.match(songList.innerHTML, /setlist-cancel-note/);
  assert.match(songList.innerHTML, /Ladevorgang abgebrochen/);
  assert.match(songList.innerHTML, /Kept Track/);
  assert.doesNotMatch(songList.innerHTML, /Fehler beim Laden/);
});

test('supportCancelLoad stops tour loading before /more_songs or /check_spotify and re-enables controls cleanly', async () => {
  const calls = [];
  let loadingHtmlSnapshot = '';
  const {ctx, item, songEl, button, select} = setupSupport((url, opts) => {
    calls.push(url);
    loadingHtmlSnapshot = songEl.innerHTML;
    return new Promise((_, reject) => {
      opts.signal.addEventListener('abort', () => {
        const err = new Error('The operation was aborted');
        err.name = 'AbortError';
        reject(err);
      });
    });
  }, '');

  const cancelBtn = {closest(sel) { return sel.includes('.support-act-item') ? item : null; }};
  const pending = ctx._abendLoadSupportSongs(songEl, item, '__best_of__', false);

  assert.match(loadingHtmlSnapshot || songEl.innerHTML, /setlist-loading-bar/);
  assert.match(songEl.innerHTML, /Support Beta/);
  assert.match(songEl.innerHTML, /Best-of Setlist/);
  assert.match(songEl.innerHTML, /Touren laden/);
  assert.match(songEl.innerHTML, /supportCancelLoad\(this\)/);
  assert.equal(button.disabled, true);
  assert.equal(select.disabled, true);

  ctx.supportCancelLoad(cancelBtn);
  await pending;

  // Must NOT call /more_songs or /check_spotify after /get_tour_options was aborted
  assert.equal(calls.length, 1);
  assert.match(calls[0], /^\/get_tour_options\?artist=Support%20Beta/);
  assert.equal(songEl.classList.contains('is-loading'), false);
  assert.doesNotMatch(songEl.innerHTML, /setlist-loading-bar/);
  assert.match(songEl.innerHTML, /setlist-cancel-note/);
  assert.doesNotMatch(songEl.innerHTML, /Fehler beim Laden/);
  assert.match(songEl.innerHTML, /support-refresh-btn/);
  assert.equal(button.disabled, false);
  assert.equal(select.disabled, false);
  assert.notEqual(songEl.dataset.loaded, '1');
});

test('support reload keeps existing dropdown and rows visible when aborted during /more_songs', async () => {
  const existing = '<select class="abend-support-tour-select"></select><div class="song-row">🎵 Still Track</div>';
  const calls = [];
  const {ctx, item, songEl} = setupSupport((url, opts) => {
    calls.push(url);
    return new Promise((_, reject) => {
      opts.signal.addEventListener('abort', () => {
        const err = new Error('The operation was aborted');
        err.name = 'AbortError';
        reject(err);
      });
    });
  }, existing);
  item._tourLoaded = true;

  const cancelBtn = {closest(sel) { return sel.includes('.co-headliner-card') ? item : null; }};
  const pending = ctx._abendLoadSupportSongs(songEl, item, '__best_of__', true);
  assert.match(songEl.innerHTML, /Still Track/);
  assert.match(songEl.innerHTML, /Setlist\.fm/);

  ctx.supportCancelLoad(cancelBtn);
  await pending;

  assert.deepEqual(calls, ['/more_songs']);
  assert.match(songEl.innerHTML, /Still Track/);
  assert.match(songEl.innerHTML, /abend-support-tour-select/);
  assert.match(songEl.innerHTML, /setlist-cancel-note/);
  assert.doesNotMatch(songEl.innerHTML, /setlist-loading-bar/);
});
