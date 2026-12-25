import { SKIES, SCENES, autoArt, drawCover, randomArt } from './covers.js';

const $ = id => document.getElementById(id);
const audio = new Audio();
audio.preservesPitch = true;

let doc = null, cur = 0, playing = false, run = 0, timer = 0, spans = [], edges = [], saving = Promise.resolve();
const clips = new Map();

async function api(path, options = {}) {
  const res = await fetch('/api' + path, options);
  if (!res.ok) {
    const detail = (await res.json().catch(() => ({}))).detail;
    throw new Error(typeof detail === 'string' ? detail : `Something went wrong (${res.status}).`);
  }
  return res;
}
const send = (method, path, body) => api(path, { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); n.append(...kids); return n; };

/* Japanese outside the reader: shown at once, then furigana is filled in, one request per page. */
const readings = new Map();
let asking = null;
function ja(text) {
  const box = el('span', { lang: 'ja' }, text);
  if (!/[\u3400-\u9fff々]/.test(text)) return box;
  const fill = pieces => box.replaceChildren(...rubyNodes(pieces));
  if (readings.has(text)) { fill(readings.get(text)); return box; }
  if (!asking) { asking = []; setTimeout(ask); }
  asking.push([text, fill]);
  return box;
}
async function ask() {
  const wanted = asking;
  asking = null;
  try {
    const texts = [...new Set(wanted.map(w => w[0]))];
    const got = await (await send('POST', '/ruby', { texts })).json();
    texts.forEach((t, i) => readings.set(t, got[i]));
    wanted.forEach(([t, fill]) => fill(readings.get(t)));
  } catch { /* the plain text is already there */ }
}
const rubyNodes = pieces => pieces.map(([text, rt]) => rt ? el('ruby', {}, text, el('rt', {}, rt)) : text);

const show = id => { for (const p of ['library', 'book', 'kanji', 'reader']) $(p).hidden = p !== id; };
function confirmDelete(button, label, path, done) {
  delete button.dataset.sure; button.textContent = label;
  button.onclick = async () => {
    if (!button.dataset.sure) { button.dataset.sure = 1; button.textContent = 'Really delete?'; return; }
    try { await api(path, { method: 'DELETE' }); done(); } catch (e) { button.textContent = e.message; }
  };
}
const cover = b => b.has_cover && !b.art
  ? el('img', { className: 'cover', src: `/api/books/${b.id}/cover`, alt: '', loading: 'lazy' })
  : drawCover(b.art ?? autoArt(b.id), b.title);

/* Picking a cover: nine drawn ones at a time, in one sky colour or any. */
function chooseCover(b, done) {
  let sky;
  const note = $('cover-note'), pick = async art => {
    try { await send('PATCH', `/books/${b.id}`, { art }); b.art = art; $('cover-dialog').close(); done(); } catch (e) { note.textContent = e.message; }
  };
  const deal = () => {
    const from = Math.floor(Math.random() * SCENES.length);
    $('covers').replaceChildren(...Array.from({ length: 9 }, (_, i) => {
      const art = randomArt(sky, SCENES[(from + i) % SCENES.length]), [scene, colour] = art.split('-');
      return el('button', { type: 'button', ariaLabel: `${scene}, ${colour}`, onclick: () => pick(art) }, drawCover(art, b.title));
    }));
  };
  const swatches = [undefined, ...Object.keys(SKIES)].map(k => {
    const swatch = el('button', { type: 'button', className: 'swatch', title: k ? `Only ${k}` : 'Any colour', ariaLabel: k ? `Only ${k}` : 'Any colour', ariaPressed: String(k === sky) });
    swatch.style.background = k ? SKIES[k][0] : `conic-gradient(${Object.values(SKIES).map(([c], i) => `${c} ${i / 7 * 100}% ${(i + 1) / 7 * 100}%`).join(',')})`;
    swatch.onclick = () => { sky = k; swatches.forEach(s => { s.ariaPressed = String(s === swatch); }); deal(); };
    return swatch;
  });
  $('skies').replaceChildren(...swatches);
  $('shuffle').onclick = deal;
  $('own-cover').hidden = !b.art;
  $('own-cover').textContent = b.has_cover ? 'Use the book’s own cover' : 'Back to the first cover';
  $('own-cover').onclick = () => pick(null);
  note.textContent = '';
  deal();
  $('cover-dialog').showModal();
}
$('close-cover').onclick = () => $('cover-dialog').close();

/* Difficulty: worked out by Kage from the book's own text, shown for the level the reader picks. */
const difficulties = new Map();
const level = () => $('level').value;
const verdict = n => n <= .5 ? 'Comfortable' : n <= 1 ? 'Manageable' : n <= 2 ? 'Challenging' : 'Hard';
async function withDifficulty(id, box, fill) {
  try {
    if (!difficulties.has(id)) difficulties.set(id, api(`/books/${id}/difficulty`).then(r => r.json()));
    const d = await difficulties.get(id);
    if (d) box.replaceChildren(...fill(d, d.levels[level()]));
  } catch { difficulties.delete(id); }
}
const onCard = (d, at) => [el('b', { className: `verdict v-${verdict(at.new).toLowerCase()}` }, verdict(at.new)), `${at.new} new words a sentence`];
const onBook = title => (d, at) => [
  el('h2', {}, `${verdict(at.new)} at ${level()}`),
  el('p', {}, `You’d know about ${at.known} in 100 words, with about ${at.new} new ones in each sentence.`),
  el('p', {}, `Sentences average ${d.sentence} characters, and ${d.kanji} in 100 characters are kanji.`),
  el('p', {}, el('small', {}, 'A rough guide Kage works out from how common the words are, not a JLPT rating. ',
    el('a', { href: 'https://learnnatively.com/search/jpn/books/?q=' + encodeURIComponent(title), target: '_blank', rel: 'noreferrer' }, 'Look it up on Natively'))),
];

/* Library */

function difficultyLine(id) {
  const line = el('small', { className: 'difficulty' });
  withDifficulty(id, line, onCard);
  return line;
}
let everyStar = false;
function showStars(stars) {
  const FEW = 5;
  $('stars-section').hidden = !stars.length;
  $('stars').replaceChildren(...(everyStar ? stars : stars.slice(0, FEW)).map(s => {
    const link = el('a', { href: `#${s.doc_id}-${s.idx + 1}` }, ja(s.text), source(s),
      ...(s.note ? [el('small', { className: 'note' }, s.note)] : []));
    const remove = el('button', { type: 'button', ariaLabel: 'Remove star', title: 'Remove star' });
    remove.innerHTML = '<svg class="i full" aria-hidden="true"><use href="#i-star"/></svg>';
    remove.onclick = async () => {
      try { await send('PATCH', `/sentences/${s.id}`, { star: false }); showStars(stars.filter(x => x !== s)); }
      catch (e) { $('notice').textContent = e.message; }
    };
    return el('li', {}, link, remove);
  }));
  $('all-stars').hidden = stars.length <= FEW;
  $('all-stars').textContent = everyStar ? 'Show fewer' : `Show all ${stars.length}`;
  $('all-stars').onclick = () => { everyStar = !everyStar; showStars(stars); };
}
let heroShows = '';
function showHero(recent) {
  heroShows = JSON.stringify(recent);
  $('hero-title').replaceChildren(ja(recent ? recent.book ?? recent.title : '何を読む？'));
  $('hero-note').replaceChildren(...(!recent ? ['Add a book or some Japanese text to start shadowing.']
    : [...(recent.book ? [ja(recent.title), ', sentence'] : ['Sentence']), ` ${recent.pos + 1} of ${recent.total}`]));
  $('hero-go').hidden = !recent;
  if (recent) $('hero-go').href = `#${recent.id}`;
}
async function showLibrary() {
  stop();
  doc = null;
  show('library');
  $('notice').textContent = '';
  const [books, docs, recent, stars, met] = await Promise.all(['/books', '/docs', '/recent', '/stars', '/kanji'].map(async p => (await api(p)).json()));
  showHero(recent);
  showStars(stars);
  $('kanji-section').hidden = !met.length;
  $('met').replaceChildren(...met.slice(0, 14).map(tile));
  $('all-kanji').textContent = met.length > 14 ? `See all ${met.length}` : 'See them all';
  $('books-section').hidden = !books.length; $('docs-section').hidden = !docs.length;
  $('books').replaceChildren(...books.map(b => el('li', {}, el('a', { href: `#b${b.id}` }, cover(b), ja(b.title),
    el('small', {}, ja(b.author)), el('small', {}, `${b.started} of ${b.chapters} chapters started`), difficultyLine(b.id)))));
  $('docs').replaceChildren(...docs.map(d => {
    const link = el('a', { href: `#${d.id}` }, ja(d.title), el('small', { lang: 'en' }, `Sentence ${d.pos + 1} of ${d.total}`));
    const del = el('button', { type: 'button' });
    confirmDelete(del, 'Delete', `/docs/${d.id}`, showLibrary);
    return el('li', {}, link, del);
  }));
}

/* The chapter to carry on with: the one read last or, once that's finished, the one after it. */
const isDone = c => c.pos !== null && c.pos + 1 >= c.total;
function upTo(chapters) {
  const last = chapters.reduce((a, c) => c.opened && (!a || c.opened > a.opened) ? c : a, null);
  return last && isDone(last) ? chapters[chapters.indexOf(last) + 1] ?? last : last;
}
async function showBook(id) {
  stop();
  doc = null;
  const b = await (await api(`/books/${id}`)).json();
  const more = el('div', { className: 'more', lang: 'ja' });
  const change = el('button', { type: 'button', className: 'change-cover', ariaLabel: 'Change cover', title: 'Change cover' });
  const showCover = () => {
    change.replaceChildren(cover(b));
    change.insertAdjacentHTML('beforeend', '<svg class="i" aria-hidden="true"><use href="#i-brush"/></svg>');
  };
  change.onclick = () => chooseCover(b, showCover);
  showCover();
  $('book-info').replaceChildren(change, el('div', { className: 'about', lang: 'ja' }, el('h1', {}, ja(b.title)),
    ...[b.author, b.publisher].filter(Boolean).map(t => el('p', {}, ja(t)))), more);
  const open = c => async e => {
    e.preventDefault();
    try { location.hash = (await (await send('POST', `/chapters/${c.id}/open`, {})).json()).id; }
    catch (err) { e.target.closest('a').lastChild.textContent = err.message; }
  };
  const progress = c => c.pos === null ? `${c.chars.toLocaleString()} characters` : isDone(c) ? 'Finished' : `Sentence ${c.pos + 1} of ${c.total}`;
  const here = upTo(b.chapters);
  if (here) {
    more.append(el('p', { className: 'up-to' }, el('small', { lang: 'en' }, here.pos === null ? 'Up next' : 'You’re up to'), el('b', {}, ja(here.title)), el('small', { lang: 'en' }, progress(here)),
      el('a', { className: 'go', href: `#b${id}`, lang: 'en', onclick: open(here) }, 'Keep shadowing')));
  }
  const rating = el('section', { className: 'rating' });
  more.append(rating, ...(b.description ? [el('p', {}, ja(b.description))] : []));
  withDifficulty(b.id, rating, onBook(b.title.replace(/[（(].*/, '').trim()));
  $('chapters').replaceChildren(...b.chapters.map(c => {
    const link = el('a', { href: `#b${id}`, onclick: open(c) }, ja(c.title), el('small', { lang: 'en' }, (c === here ? (c.pos === null ? 'Up next. ' : 'You’re here. ') : '') + progress(c)));
    const row = el('li', { className: c === here ? 'here' : isDone(c) ? 'done' : '' }, link);
    if (c === here) link.setAttribute('aria-current', 'true');
    if (c.pos !== null && !isDone(c)) row.append(el('progress', { max: c.total, value: c.pos + 1, ariaLabel: progress(c) }));
    return row;
  }));
  confirmDelete($('delete-book'), 'Delete book', `/books/${id}`, () => { location.hash = ''; });
  show('book');
  scrollTo(0, 0);
}

/* The kanji map: one kanji in the middle, joined to others by the words they share. The ones already met while reading are lit. */
const times = n => n === 1 ? 'once' : n === 2 ? 'twice' : `${n} times`;
const glyph = (k, tag = 'span') => {
  const n = el(tag, { className: 'glyph' + (k.seen ? ' met' : ''), lang: 'ja' }, k.kanji);
  n.style.viewTransitionName = `k${k.kanji.codePointAt(0)}`;
  return n;
};
const kanjiLabel = k => `${k.kanji}, ${k.meanings}, ${k.seen ? `met ${times(k.seen)}` : 'not met yet'}`;
const tile = k => el('li', {}, el('a', { href: `#k${k.kanji}`, className: 'glyph' + (k.seen ? ' met' : ''), title: `${k.meanings}${k.seen ? ` (met ${times(k.seen)})` : ''}`, ariaLabel: kanjiLabel(k) }, k.kanji));
// Where a sentence comes from. A one-chapter book often gives its chapter the book's own title.
const source = s => el('small', {}, 'From ', el('span', { lang: 'ja' }, s.book && s.book !== s.title ? `${s.book}、${s.title}` : s.title));
const wordRuby = w => el('ruby', { lang: 'ja' }, w.word, el('rt', {}, w.reading));

function wordToLumi(w, sentences) {
  const link = toLumi(w.word, w.reading, sentences.find(s => s.text.includes(w.word))?.text.trim() ?? '', 'Add to Lumi');
  link.ariaLabel = `Add ${w.word} to Lumi`;
  return link;
}

function kanjiMap(k) {
  const n = k.around.length, place = i => { const a = (i / n) * 2 * Math.PI - Math.PI / 2; return [50 + 38 * Math.cos(a), 47 + 38 * Math.sin(a)]; };
  const at = new Map(k.around.map((o, i) => [o.kanji, place(i)]));
  const line = ([x1, y1], [x2, y2], kind) => `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" class="${kind}"/>`;
  const map = el('div', { className: 'map' });
  map.innerHTML = `<svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">${k.links.map(([a, b]) => line(at.get(a), at.get(b), 'side')).join('')}${k.around.map((o, i) => line([50, 47], place(i), o.seen ? 'met' : '')).join('')}</svg>`;
  const put = (node, [x, y]) => { node.style.left = `${x}%`; node.style.top = `${y}%`; return node; };
  map.append(put(el('div', { className: 'middle' }, glyph(k)), [50, 47]), ...k.around.map((o, i) =>
    put(el('a', { href: `#k${o.kanji}`, title: o.meanings, ariaLabel: `${kanjiLabel(o)}. Joined by ${o.word.word}, ${o.word.gloss}` }, glyph(o), el('span', { className: 'by', lang: 'ja' }, o.word.word)), place(i))));
  return map;
}
// What the circles and lines mean, using words from the map itself.
let keyOpen = matchMedia('(min-width: 900px)').matches; // folded on a phone; stays as you left it from one kanji to the next
function mapKey(k) {
  const jp = text => el('span', { lang: 'ja' }, text), row = (sign, ...text) => el('li', {}, el('i', { className: sign, ariaHidden: 'true' }), el('span', {}, ...text));
  const make = (a, b, word) => [jp(a), ' and ', jp(b), ' make ', jp(word), '.'], first = k.around[0], [side] = k.links;
  const box = el('details', { className: 'key', open: keyOpen }, el('summary', {}, 'What do the colours and lines mean?'), el('ul', { className: 'legend' },
    ...(k.seen || k.around.some(o => o.seen) ? [row('dot met', 'Yellow: a kanji you’ve met while reading. The line to it is yellow too.')] : []),
    ...(k.seen && k.around.every(o => o.seen) ? [] : [row('dot', 'Purple: a kanji you haven’t met yet.')]),
    row('solid', 'Solid line: this kanji makes a word with the middle one. The word is written under it. ', ...make(k.kanji, first.kanji, first.word.word)),
    ...(side ? [row('dotted', 'Dotted line: these two make a word with each other, without the middle one. ', ...make(...side))] : []),
    el('li', {}, 'Tap a kanji to put it in the middle.')));
  box.ontoggle = () => { keyOpen = box.open; };
  return box;
}
// A word you've read links to the last sentence you read it in.
function wordRow(w) {
  const label = w.use ? [useLabel(w.use)] : [];
  if (!w.seen) return [wordRuby(w), el('span', {}, w.gloss, ...label)];
  const href = `#${w.seen.doc_id}-${w.seen.idx + 1}`;
  return [el('a', { className: 'word', href, tabIndex: -1, ariaHidden: 'true' }, wordRuby(w)), el('span', {}, w.gloss, ...label, el('a', { className: 'where', href, ariaLabel: `See sentence with ${w.word}` }, 'See sentence'))];
}
function drawKanji(k) {
  const part = (title, ...kids) => el('section', {}, el('h2', {}, title), ...kids);
  const readings = [['On', k.on], ['Kun', k.kun]].filter(([, r]) => r).map(([name, r]) => el('p', {}, el('small', {}, name), ' ', el('span', { lang: 'ja' }, r)));
  const lines = k.sentences.map(s => el('li', {}, el('a', { href: `#${s.doc_id}-${s.idx + 1}` }, ja(s.text), source(s))));
  const unmet = k.ahead ? ['You haven’t read a sentence with it yet. It comes up ', times(k.ahead.times), ' in ', ja(k.ahead.book), '.'] : ['You haven’t read a sentence with it yet.'];
  $('kanji-page').replaceChildren(el('div', { className: 'kanji-page' },
    el('div', { className: 'sky' }, ...(k.around.length ? [kanjiMap(k),
mapKey(k)]
      : [el('div', { className: 'alone' }, glyph(k)), el('p', { className: 'key' }, 'No common words join this one to another kanji.')])),
    el('div', { className: 'facts' },
      el('section', {}, el('h1', {}, k.meanings), ...readings, el('p', {}, k.seen ? `You’ve met it ${times(k.seen)}.` : 'Not met yet.')),
      ...(k.words.length ? [part('Words', el('ul', { className: 'words' }, ...k.words.map(w => el('li', { className: w.seen ? 'met' : '' }, ...wordRow(w), ...(hasLumi ? [wordToLumi(w, k.sentences)] : [])))))] : []),
      ...(k.alike.length ? [part('Easy to mix up', el('ul', { className: 'tiles named' }, ...k.alike.map(o => { const li = tile(o); li.append(el('small', { lang: 'en' }, o.meanings.split(';')[0])); return li; })))] : []),
      part('Where you’ve read it', lines.length ? el('ul', { className: 'list' }, ...lines) : el('p', {}, ...unmet), ...(k.seen && lines.length === 5 ? [el('p', {}, el('small', {}, 'The latest five.'))] : [])))));
}
let cameFrom = ''; // the page the map was opened from
async function showKanji(character) {
  stop();
  const k = await (await api(character ? `/kanji/${encodeURIComponent(character)}` : '/kanji')).json();
  if (decodeURIComponent(location.hash) !== `#k${character}`) return; // moved on while this was loading
  const moving = !$('kanji').hidden && document.startViewTransition && !matchMedia('(prefers-reduced-motion: reduce)').matches;
  const back = $('kanji-back');
  back.href = `#${cameFrom}`;
  back.innerHTML = '<svg class="i" aria-hidden="true"><use href="#i-back"/></svg>';
  back.append(/^\d/.test(cameFrom) ? 'Back to reading' : 'Library');
  doc = null;
  const draw = () => {
    if (character) drawKanji(k);
    else $('kanji-page').replaceChildren(el('h1', {}, 'Kanji you’ve met'), el('p', { className: 'key' }, k.length ? `${k.length} so far, the ones you’ve seen most first. Pick one to see how it joins up with others.` : 'None yet. They’ll gather here as you read.'), el('ul', { className: 'tiles', lang: 'ja' }, ...k.map(tile)));
    show('kanji');
    scrollTo(0, 0);
  };
  if (moving) document.startViewTransition(draw); else draw();
}

$('open-add').onclick = () => $('add-dialog').showModal();
$('close-add').onclick = () => $('add-dialog').close();
$('pick').onclick = () => $('file').click();
$('file').onchange = async () => {
  const file = $('file').files[0];
  if (!file) return;
  $('message').textContent = 'Reading file…';
  try {
    const form = new FormData(); form.append('file', file);
    const got = await (await api('/extract', { method: 'POST', body: form })).json();
    if (got.book_id) { $('message').textContent = ''; $('add-dialog').close(); location.hash = `b${got.book_id}`; }
    else {
      $('body').value = got.text; $('title').value = got.title;
      $('message').textContent = 'Check the text, remove anything you don’t want read, then press Start.';
    }
  } catch (e) { $('message').textContent = e.message; }
  $('file').value = '';
};
$('add').onsubmit = async e => {
  e.preventDefault();
  try {
    const { id } = await (await send('POST', '/docs', { title: $('title').value, text: $('body').value })).json();
    $('add').reset(); $('message').textContent = ''; $('add-dialog').close();
    location.hash = id;
  } catch (err) { $('message').textContent = err.message; }
};

/* Reader */
let playNext = false;
async function openChapter(chapter, play) {
  if (!chapter) return;
  stop();
  playNext = play;
  try { location.hash = (await (await send('POST', `/chapters/${chapter.id}/open`, {})).json()).id; }
  catch (e) { playNext = false; setStatus(e.message); }
}
function chapterLink(label, chapter) {
  return el('button', { type: 'button', className: 'chapter-link', onclick: () => openChapter(chapter, false) }, el('small', {}, label), ja(chapter.title));
}
async function showDoc(id, at) {
  const play = playNext;
  playNext = false;
  stop();
  doc = await (await api(`/docs/${id}`)).json();
  clearClips();
  show('reader'); closeWord(); hidePeek();
  $('doc-title').replaceChildren(ja(doc.title));
  const paras = new Map();
  spans = doc.sentences.map((s, i) => {
    const span = el('span', { className: 's' + (s.star ? ' starred' : '') }, s.text);
    span.onclick = () => { if (i !== cur) go(i); };
    if (!paras.has(s.para)) paras.set(s.para, el('p'));
    paras.get(s.para).append(span);
    return span;
  });
  $('text').replaceChildren(...(doc.prev ? [chapterLink('Previous chapter', doc.prev)] : []), ...paras.values(), ...(doc.next ? [chapterLink('Next chapter', doc.next)] : []));
  $('prev-chapter').hidden = $('next-chapter').hidden = !doc.book_id;
  $('prev-chapter').disabled = !doc.prev; $('next-chapter').disabled = !doc.next;
  doc.batches = new Set(); stopAfter = false;
  showFurigana();
  const finishedBefore = play && doc.pos + 1 >= spans.length;
  await select(at ? Math.min(at - 1, spans.length - 1) : finishedBefore ? 0 : Math.min(doc.pos, spans.length - 1), !!at); // looking at a starred sentence doesn't lose the reader's place
  if (play) playCurrent();
}

/* Keeping the place: movedAt is when Kage last scrolled the text, scrolledAt is when the reader last did. */
let movedAt = 0, scrolledAt = -Infinity;
for (const type of ['wheel', 'touchmove']) $('text').addEventListener(type, () => { scrolledAt = performance.now(); }, { passive: true });
function inView(n) {
  const a = n.getBoundingClientRect(), box = $('text').getBoundingClientRect();
  return a.top >= box.top && a.bottom <= box.bottom - 32;
}
function bring(n) {
  movedAt = performance.now();
  n.scrollIntoView({ block: n.offsetHeight > $('text').clientHeight * .8 ? 'start' : 'center', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
}
/* doc.pos is the place the server has. When another device moves it, a page that's open follows, unless it's in use:
   playing, showing a word, being typed in, or looking at a sentence that isn't the reader's place. */
let placing = 0;
function savePlace(i) {
  const d = doc;
  placing++;
  send('PATCH', `/docs/${d.id}`, { pos: i }).then(() => { d.pos = i; }).catch(() => {}).finally(() => { placing--; });
}
async function catchUp() {
  if (document.hidden) return;
  if (!$('library').hidden) {
    const recent = await (await api('/recent')).json();
    if (!$('library').hidden && JSON.stringify(recent) !== heroShows) showHero(recent);
    return;
  }
  const d = doc, was = d?.pos;
  const free = () => doc === d && !$('reader').hidden && !placing && !playing && !quiet && cur === was && d.pos === was
    && $('word').hidden && !document.activeElement?.matches('input, textarea, select');
  if (!d || !free()) return;
  const pos = await (await api(`/docs/${d.id}/pos`)).json();
  if (pos === was || pos >= spans.length || !free()) return;
  stop();
  d.pos = pos;
  await select(pos, true);
}
const check = () => { syncSettings().catch(() => {}); catchUp().catch(() => {}); }; // offline: the next check will do
for (const [on, type] of [[document, 'visibilitychange'], [window, 'focus'], [window, 'pageshow']]) on.addEventListener(type, check);
setInterval(check, 4000);
async function select(i, keepPlace = false) {
  spans[cur]?.classList.remove('now');
  spans[cur]?.querySelectorAll('.on').forEach(n => n.classList.remove('on'));
  const before = cur;
  cur = i;
  if (before !== i && spans[before]?.pitched) draw(before);
  const s = doc.sentences[i], span = spans[i];
  span.classList.add('now');
  if (pitchOpen() && s.tokens && s.pitch) draw(i);
  bring(span);
  $('say').value = s.say; $('note').value = s.note;
  showStar(); setStatus(''); $('count').textContent = `${i + 1} of ${spans.length}`;
  if (!keepPlace) savePlace(i);
  if (!s.tokens) { s.tokens = await (await api(`/sentences/${s.id}/tokens`)).json(); }
  if (!s.drawn) draw(i);
  showPitch().catch(() => {}); // the furigana stays
}

/* Pitch: the high and low, one box per mora. */
function contour(moras) {
  const drop = moras.findIndex(([, high], i) => high && moras[i + 1] && !moras[i + 1][1]);
  const label = moras.map(m => m[0]).join('') + (drop < 0 ? ', no drop' : `, drops after ${moras[drop][0]}`);
  const box = el('span', { className: 'contour', lang: 'ja', ariaLabel: label }, ...moras.map(([kana, high], i) =>
    el('span', { className: (high ? 'hi' : 'lo') + (i && moras[i - 1][1] !== high ? ' turn' : '') }, kana)));
  box.setAttribute('role', 'img');
  return box;
}
/* Dictionary accent: the number of the mora after which the pitch drops, 0 for none. */
function accent(kana, drop) {
  const moras = kana.match(/[^ゃゅょぁぃぅぇぉゎャュョァィゥェォヮ][ゃゅょぁぃぅぇぉゎャュョァィゥェォヮ]?/g) ?? [];
  return moras.map((k, i) => [k, drop === 1 ? i === 0 : i > 0 && (!drop || i < drop)]);
}
/* Pitch on the text: the sentence being read is drawn with its readings boxed above the words, lit up in turn as the voice says them. */
const pitchOpen = () => $('show-pitch').getAttribute('aria-pressed') === 'true';
let beats = [];
const wantPitch = async s => { s.pitch ??= await (await api(`/sentences/${s.id}/pitch`)).json(); };
async function showPitch() {
  const s = doc.sentences[cur];
  if (pitchOpen()) await wantPitch(s);
  if (doc?.sentences[cur] !== s || !s.tokens || !!spans[cur].pitched === (pitchOpen() && s.pitch.length > 0)) return;
  hidePeek();
  draw(cur);
  if (playing || held) { if (clipNow) light(audio.currentTime); }
  bring(spans[cur]);
}
/* t runs from 0 to 1 through what's said; anything outside lights nothing. */
function lightBeat(t) {
  for (const b of beats) b.n.classList.toggle('on', t >= b.from && t < b.to);
}
/* Scroll to the word being said, unless the reader has just scrolled somewhere else. */
function follow(word) {
  const now = performance.now();
  if (word && now - movedAt > 700 && now - scrolledAt > 4000 && !inView(word)) bring(word);
}
/* The same movement at the same pace, without the voice, to speak along with. Anything that plays or stops the voice ends it. */
let quiet = 0;
async function replayQuietly() {
  if (!pitchOpen()) { $('show-pitch').click(); }
  pause();
  const me = quiet = performance.now();
  try {
    if (!beats.length) await showPitch();
    const c = await clip(cur);
    if (me !== quiet) return;
    if (beats.length && !inView(beats[0].n)) bring(beats[0].n);
    setStatus('Your turn');
    let last = performance.now(), said = -.4; // a moment to get ready
    requestAnimationFrame(function step() {
      if (me !== quiet) return;
      const now = performance.now();
      said += (now - last) / 1000 * Number($('quiet-speed').value);
      last = now;
      const t = said / (c.end - c.start);
      lightBeat(t);
      follow(beats.find(b => t >= b.from && t < b.to)?.word);
      if (t < 1) requestAnimationFrame(step); else quiet = 0;
    });
  } catch (e) { if (me === quiet) { quiet = 0; setStatus(e.message); } }
}

function draw(i) {
  const s = doc.sentences[i], span = spans[i];
  s.drawn = true;
  const words = span.words = s.tokens.map((t, k) => {
    const n = el('span', { className: 't' + (t.fixed ? ' fixed' : '') }, ...rubyNodes(t.ruby));
    if (t.base) {
      wordAt.set(n, { s, k });
      n.setAttribute('role', 'button'); n.tabIndex = 0;
      n.onclick = ev => { if (doc.sentences[cur] === s) { ev.stopPropagation(); lookup(n); } };
      n.onkeydown = ev => { if (ev.key === 'Enter') { ev.stopPropagation(); lookup(n); } };
    }
    return n;
  });
  span.pitched = i === cur && pitchOpen() && s.pitch?.length > 0;
  span.classList.toggle('pitched', span.pitched);
  if (i === cur) beats = [];
  span.replaceChildren(...(span.pitched ? withPitch(s, words) : words));
}
const splitMoras = kana => kana.match(/[^ゃゅょぁぃぅぇぉゎャュョァィゥェォヮ][ゃゅょぁぃぅぇぉゎャュョァィゥェォヮ]?/g) ?? [];
/* Puts each sound's box above the part of the word it belongs to, and keeps a phrase, with its comma or brackets, together on a line. */
function withPitch(s, words) {
  const moras = s.pitch.flatMap(p => p.moras.map(([kana, high], i) => ({ kana, high, turn: i > 0 && p.moras[i - 1][1] !== high, last: i === p.moras.length - 1 })));
  const box = m => el('i', { className: (m.high ? 'hi' : 'lo') + (m.turn ? ' turn' : '') }, m.kana);
  if (s.tokens.reduce((n, t) => n + t.mora, 0) !== moras.length) { // said differently from how it's written: the pitch goes above the whole sentence
    const all = moras.map(box);
    beats = all.map((n, i) => ({ n, from: i / all.length, to: (i + 1) / all.length }));
    let at = 0;
    return [el('span', { className: 'above' }, ...s.pitch.map(p => el('span', { className: 'k' }, ...all.slice(at, at += p.moras.length)))), ...words];
  }
  const ends = wordEdges(s, { start: 0, end: 1 }), phrases = [];
  let at = 0, open = false;
  s.tokens.forEach((t, k) => {
    const mine = moras.slice(at, at += t.mora), from = k ? ends[k - 1] : 0, each = (ends[k] - from) / (t.mora || 1);
    const boxes = mine.map(box);
    beats.push(...boxes.map((n, j) => ({ n, word: words[k], from: from + j * each, to: from + (j + 1) * each })));
    let parts = t.ruby.flatMap(([text, rt]) => rt || !t.mora ? [[text, splitMoras(rt).length]] : splitMoras(text).map(m => [m, 1]));
    if (parts.reduce((n, p) => n + p[1], 0) !== t.mora) parts = [[t.s, t.mora]];
    words[k].replaceChildren(...parts.map(([text, n]) => el('span', { className: 'c' }, el('span', { className: 'k', ariaHidden: 'true' }, ...boxes.splice(0, n)), el('span', { className: 'w' }, text))));
    if (!open && (t.mora || !phrases.length || /^[「『（(【〈《〔“‘]/.test(t.s))) { phrases.push(el('span', { className: 'phrase' })); open = true; }
    phrases.at(-1).append(words[k]);
    if (mine.some(m => m.last)) open = false;
  });
  return phrases;
}

/* Furigana for the whole page is fetched in batches as sentences come into view. */
const BATCH = 20;
const seen = new IntersectionObserver(entries => {
  for (const e of entries) if (e.isIntersecting && doc) fill(Math.floor(spans.indexOf(e.target) / BATCH) * BATCH);
}, { rootMargin: '600px' });
async function fill(start) {
  const d = doc;
  if (start < 0 || d.batches.has(start) || $('furigana').value !== 'all') return;
  d.batches.add(start);
  try {
    const got = await (await api(`/docs/${d.id}/tokens?start=${start}&n=${BATCH}`)).json();
    if (doc !== d) return;
    got.forEach((tokens, k) => { const s = d.sentences[start + k]; if (!s.drawn) { s.tokens = tokens; draw(start + k); } });
  } catch { d.batches.delete(start); }
}
function showFurigana() {
  document.body.dataset.furigana = $('furigana').value;
  seen.disconnect();
  if (doc && $('furigana').value === 'all') spans.forEach(x => seen.observe(x));
}
async function redraw(everywhere) {
  const i = cur;
  clearClips();
  doc.sentences.forEach((s, k) => { if (everywhere || k === i) { s.tokens = s.pitch = s.meanings = null; s.drawn = false; } });
  if (everywhere) { doc.batches.clear(); readings.clear(); $('doc-title').replaceChildren(ja(doc.title)); }
  await select(i);
  showFurigana();
}

function clip(i) {
  const s = doc.sentences[i], key = `${s.id}|${$('voice').value}|${s.say}`;
  if (!clips.has(key)) {
    const p = saving.then(() => api(`/sentences/${s.id}/audio?voice_name=${$('voice').value}`)).then(async res => {
      const [start, end] = res.headers.get('X-Speech').split(',').map(Number);
      return { url: URL.createObjectURL(await res.blob()), start, end };
    });
    p.catch(() => clips.delete(key));
    clips.set(key, p);
    if (clips.size > 40) { const [k, old] = clips.entries().next().value; clips.delete(k); old.then(c => URL.revokeObjectURL(c.url), () => {}); }
  }
  return clips.get(key);
}
function clearClips() { for (const p of clips.values()) p.then(c => URL.revokeObjectURL(c.url), () => {}); clips.clear(); }

/* Word timing is estimated from mora counts; Woof doesn't report real timings. */
function wordEdges(s, c) {
  const last = s.tokens.findLastIndex(t => t.mora);
  const weights = s.tokens.map((t, i) => t.mora || (i < last && /[、,。！？!?…]/.test(t.s) ? 2.5 : 0));
  const total = weights.reduce((a, b) => a + b, 0) || 1;
  let sum = 0;
  return weights.map(w => c.start + (c.end - c.start) * (sum += w) / total);
}

const setPlaying = on => { quiet = 0; if (on && !$('word').hidden) closeWord(); playing = on; $('play').classList.toggle('playing', on); $('play').setAttribute('aria-label', on ? 'Pause' : 'Play'); };
const setStatus = t => { $('status').textContent = t; };
const showStopping = () => setStatus(stopAfter ? 'Stopping after this sentence' : '');

/* finished: the voice reached the end of this sentence. held: paused partway through it.
   auto: this sentence started by itself. stopAfter: stop when the voice next finishes. */
let clipNow = null, finished = false, held = false, auto = false, stopAfter = false;

function halt() { run++; clearTimeout(timer); audio.pause(); setPlaying(false); setStatus(''); }
function stop() { halt(); finished = held = false; clipNow = null; }
function pause() {
  if (!playing) return;
  held = !!clipNow && !finished;
  halt();
}

async function playCurrent() {
  stop();
  const me = run;
  setPlaying(true);
  const waiting = setTimeout(() => me === run && setStatus('Making audio…'), 250);
  try {
    const s = doc.sentences[cur], c = await clip(cur);
    if (me !== run) return;
    if (s.tokens) edges = wordEdges(s, c);
    audio.src = c.url;
    clipNow = c;
    await start(me);
    for (const n of [1, 2]) if (cur + n < spans.length) { clip(cur + n).catch(() => {}); if (pitchOpen()) wantPitch(doc.sentences[cur + n]).catch(() => {}); }
  } catch (e) { failed(e, me); } finally { clearTimeout(waiting); }
}
function resume() {
  held = false;
  setPlaying(true);
  const me = ++run;
  start(me, spans[cur].querySelector('.t.on')).catch(e => failed(e, me));
}
/* Light up the word being said, and its box in the pitch, at this moment in the clip. */
function light(time) {
  const k = time < clipNow.start ? -1 : edges.findIndex(t => time < t);
  spans[cur].words?.forEach((w, i) => w.classList.toggle('on', i === k));
  lightBeat((time - clipNow.start) / (clipNow.end - clipNow.start));
}
async function start(me, word) {
  scrolledAt = -Infinity;
  const place = word ?? spans[cur];
  if (!inView(word ?? place.firstElementChild ?? place) && performance.now() - movedAt > 700) bring(place);
  showStopping();
  audio.playbackRate = Number($('speed').value);
  await audio.play();
  requestAnimationFrame(function mark() {
    if (me !== run || audio.ended) return;
    const k = audio.currentTime < clipNow.start ? -1 : edges.findIndex(t => audio.currentTime < t);
    const word = spans[cur].words?.[k];
    if (word && !word.classList.contains('on')) follow(word);
    light(audio.currentTime);
    requestAnimationFrame(mark);
  });
}
function failed(e, me) {
  if (me === run) { setPlaying(false); setStatus(e.name === 'NotAllowedError' ? 'Press play to continue.' : e.message); }
}

audio.onended = () => {
  if (!playing) return;
  spans[cur].querySelector('.t.on')?.classList.remove('on');
  lightBeat(1);
  finished = true; auto = false;
  const me = run, mode = $('mode').value;
  if (stopAfter || mode === 'echo') { stopAfter = false; halt(); lightBeat(-1); return setStatus('Your turn'); }
  const then = (ms, fn) => { timer = setTimeout(() => me === run && fn(), ms); };
  if (mode === 'loop') return then(500, playCurrent);
  const advance = () => { if (cur + 1 < spans.length) go(cur + 1, true); else { halt(); lightBeat(-1); setStatus(doc.next ? 'End of chapter' : 'End of text'); } };
  then(250, advance);
};

async function go(i, byItself = false) {
  if (i < 0 || i >= spans.length) return;
  stop();
  auto = byItself;
  const me = run;
  setPlaying(true);
  try { await select(i); } catch (e) { setStatus(e.message); }
  if (me === run) playCurrent();
}
function toggle() {
  if (playing) pause();
  else if (held) resume();
  else if (finished && $('mode').value !== 'loop' && cur + 1 < spans.length) go(cur + 1);
  else if (finished && $('mode').value !== 'loop' && doc.next) openChapter(doc.next, true);
  else playCurrent();
}
/* If the next sentence has only just started by itself, "repeat" means the one before it. */
function repeat() {
  const justStarted = auto && playing && (!clipNow || audio.currentTime - clipNow.start < .6);
  if (justStarted) go(cur - 1); else { auto = false; playCurrent(); }
}
/* Pause and go back a word, as many times as pressed; play carries on from there. A lone particle isn't a stop of its own, so は or を
   never plays without its word. While the voice is playing, the first press allows for the time it takes to react. */
function backWord() {
  const tokens = doc.sentences[cur].tokens;
  if (!clipNow || !tokens || edges.length !== tokens.length) return;
  const now = Math.min(audio.currentTime, clipNow.end) - (playing && !finished ? .35 * audio.playbackRate : .01);
  let to = clipNow.start;
  tokens.forEach((t, i) => {
    const from = i ? edges[i - 1] : clipNow.start;
    if (t.mora && !/^[ぁ-ゖ]$/.test(t.s.trim()) && from <= now) to = from;
  });
  halt();
  audio.currentTime = Math.max(0, to - .04);
  finished = auto = false; held = true;
  light(to + .001);
  const word = spans[cur].querySelector('.t.on');
  if (word && !inView(word)) bring(word);
}
function stopAtEnd() {
  if (playing && finished) return pause();
  if (playing) { stopAfter = !stopAfter; showStopping(); } else { stopAfter = true; toggle(); }
}

function fixForm(t) {
  const word = t.s.trim(), input = el('input', { lang: 'ja', value: t.read, maxLength: 50, autocomplete: 'off', id: 'reading' });
  const note = el('small', { role: 'status' });
  const put = async (reading, everywhere) => {
    try {
      await api(`/sentences/${doc.sentences[cur].id}/fix`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ word, reading, everywhere }) });
      await redraw(everywhere || !reading);
      closeWord();
      playCurrent();
    } catch (e) { note.textContent = e.message; }
  };
  const button = (label, act) => el('button', { type: 'button', onclick: act }, label);
  const form = el('form', { className: 'fix' }, el('label', { htmlFor: 'reading' }, `Read ${word} as`), input,
    button('Fix here', () => put(input.value, false)), button('Fix everywhere', () => put(input.value, true)),
    ...(t.fixed ? [button('Undo fix', () => put('', false))] : []), note);
  form.onsubmit = e => { e.preventDefault(); put(input.value, false); };
  return form;
}

/* Meanings: hover a word with a mouse, or tap it. The longest phrase around the word comes first, then its words. */
const wordAt = new WeakMap(); // the word on the page -> its sentence and place in it
const meanings = (s, k) => (s.meanings ??= new Map()).get(k) ?? (() => {
  const p = send('POST', '/lookup', { words: s.tokens.map(({ s, base, read }) => ({ s, base, read })), i: k }).then(r => r.json());
  p.catch(() => s.meanings.delete(k));
  s.meanings.set(k, p);
  return p;
})();
/* Why the word is spelled this way. Open when the book's spelling isn't the common one; one press away otherwise. */
function spelling(x, brief, part) {
  if (!x) return [];
  const j = text => el('span', { lang: 'ja' }, text);
  const same = x.same ? [el('p', { className: 'same' }, 'Same word as ', el('b', { lang: 'ja' }, x.same), x.okurigana ? ', with the kana written differently' : x.why.startsWith('the ') ? `, ${x.why}` : x.why ? `. This is ${x.why}` : '')] : [];
  const notes = x.notes.map(n => el('p', {}, n));
  if (part === 'same') return same;
  if (brief) return x.same ? notes.slice(0, 1) : [];
  const more = [
    ...(x.others.length ? [el('p', {}, 'Also written ', j(x.others.join('、')))] : []),
    ...x.kanji.map(k => el('div', { className: 'kanji' }, el('b', { lang: 'ja' }, k.kanji), el('div', {}, el('p', {}, k.meanings, ' ', el('a', { href: `#k${k.kanji}` }, 'See its map')),
      ...(k.words.length ? [el('ul', {}, ...k.words.map(([w, r, gloss]) => el('li', {}, el('ruby', { lang: 'ja' }, w, el('rt', {}, r)), ' ', gloss)))] : [])))),
  ];
  if (x.same) return [el('div', { className: 'spelling' }, ...notes, ...more)];
  return [...notes, ...(more.length ? [el('details', { className: 'spelling' }, el('summary', {}, 'About the kanji'), ...more)] : [])];
}
/* Whether people say the word, or it's mostly met in books. The counts are per million words. */
const rounded = n => Number(Math.round(n).toPrecision(2)).toLocaleString('en');
const useLabel = u => el('span', { className: `verdict u-${u.kind.replace(' ', '-')}`, title: useNote(u) }, u.kind[0].toUpperCase() + u.kind.slice(1));
function useNote(u) {
  const how = u.kind === 'bookish' ? (u.said < .2 ? 'Found in older books, and hardly ever said.' : `About ${rounded(u.written / u.said)} times more common in older books than in speech.`)
    : u.kind === 'rare' ? 'Not often said, or written in older books.' : `About one in every ${rounded(1e6 / u.said)} words people say.`;
  return how + (u.usual ? '' : ' It’s usually written another way.');
}
const meaning = (m, brief) => el('div', { className: 'meaning' }, el('h3', { lang: 'ja' }, m.form), ...(brief ? m.entries.slice(0, 1) : m.entries).flatMap(e => [
  el('p', { className: 'accents', lang: 'ja' }, ...(e.pitch !== '' ? e.pitch.split(',').slice(0, brief ? 1 : 9).map(n => contour(accent(e.reading, Number(n)))) : e.reading !== m.form ? [e.reading] : []), ...(e.kanji ? [e.kanji] : [])),
  ...(e.use ? [el('p', { className: 'use' }, useLabel(e.use), ...(brief ? [] : [el('small', {}, useNote(e.use))]))] : []),
  ...spelling(e.spelling, brief, 'same'),
  ...e.senses.slice(0, brief ? 2 : 3).map(x => el('p', {}, x.glosses, ' ', el('small', {}, x.pos))),
  ...spelling(e.spelling, brief),
]));
/* On an iPhone, Lumi (the flashcard app) opens with a new card filled in: the word and the sentence it was read in. */
const hasLumi = /iPhone|iPad/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
function toLumi(word, reading, sentence, ...label) {
  const card = { word, reading, sentence };
  return el('a', { className: 'lumi', href: 'lumi://add?' + Object.entries(card).map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join('&') },
    ...label);
}
function mark(nodes = []) {
  document.querySelectorAll('.t.look').forEach(n => n.classList.remove('look'));
  nodes.forEach(n => n.classList.add('look'));
}
const phraseNodes = (n, m) => m ? spans[doc.sentences.indexOf(wordAt.get(n).s)].words.slice(m.a, m.b) : [n];
function closeWord() { $('word').hidden = true; mark(); }

async function lookup(n) {
  hidePeek(); pause();
  closeSheet();
  const { s, k } = wordAt.get(n), t = s.tokens[k], box = $('word');
  const close = el('button', { type: 'button', onclick: closeWord }, 'Close');
  mark([n]);
  try {
    const found = await meanings(s, k);
    if (!n.classList.contains('look')) return;
    mark(phraseNodes(n, found[0]));
    box.replaceChildren(close, ...(found.length ? found.map(m => { const box = meaning(m); if (hasLumi && m.entries[0].senses[0]?.pos !== 'grammar') box.insertBefore(toLumi(m.form, m.entries[0].reading, s.text.trim(), 'Add ', el('span', { lang: 'ja' }, m.form), ' to Lumi'), box.querySelector('.spelling')); return box; }) : [el('h3', { lang: 'ja' }, t.base), el('p', {}, 'Not in the dictionary. It may be a name.')]),
      el('details', {}, el('summary', {}, 'Wrong reading?'), fixForm(t)));
  } catch (e) { box.replaceChildren(close, el('p', {}, e.message)); }
  box.hidden = false; box.scrollTop = 0;
  const under = n.getBoundingClientRect().bottom - (innerHeight - box.offsetHeight - 24);
  if (under > 0) { movedAt = performance.now(); $('text').scrollBy({ top: under, behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' }); }
}
/* The page behind the meanings is dimmed. Tapping another word there looks it up; tapping anything else closes them. */
$('shade').onclick = e => {
  const n = document.elementsFromPoint(e.clientX, e.clientY).map(x => x.closest('.t[role]')).find(Boolean);
  if (n && wordAt.get(n).s === doc.sentences[cur]) lookup(n); else closeWord();
};

/* The card stays while the mouse is on it or text in it is selected, so it can be copied. Leaving waits a moment, long enough to reach the card. */
let peekTimer, peekAt = null, peekNext = null;
const copying = () => { const at = getSelection(); return !at.isCollapsed && $('peek').contains(at.anchorNode); };
const keepPeek = () => !$('peek').hidden && ($('peek').matches(':hover') || copying());
function hidePeek() {
  clearTimeout(peekTimer);
  if (peekAt && $('word').hidden) mark();
  peekAt = peekNext = null; $('peek').hidden = true;
}
function leavePeek() {
  clearTimeout(peekTimer); peekNext = null;
  peekTimer = setTimeout(() => { if (!keepPeek()) hidePeek(); }, 350);
}
async function peek(n) {
  const { s, k } = wordAt.get(n), box = $('peek');
  const found = await meanings(s, k);
  if (peekAt !== n || !found.length) return;
  if ($('word').hidden) mark(phraseNodes(n, found[0]));
  box.replaceChildren(...found.slice(0, 5).map(m => meaning(m, true)));
  box.style.maxHeight = '';
  box.hidden = false; box.scrollTop = 0;
  const a = n.getBoundingClientRect(), b = box.getBoundingClientRect();
  box.style.left = `${Math.max(8, Math.min(a.left, innerWidth - b.width - 8))}px`;
  const below = innerHeight - a.bottom - 14, above = a.top - 14, up = b.height > below && above > below;
  box.style.maxHeight = `${Math.max(below, above)}px`;
  box.style.top = `${up ? a.top - 2 - Math.min(b.height, above) : a.bottom + 2}px`;
}
$('text').addEventListener('pointermove', e => {
  if (e.pointerType !== 'mouse' || e.buttons) return;
  const n = e.target.closest('.t[role]'), bare = !n && e.target.closest('.s');
  if (n && n === peekNext) return;
  if (n === peekAt && n) { clearTimeout(peekTimer); peekNext = n; return; }
  if (peekAt || peekNext) leavePeek();
  if (n) {
    clearTimeout(peekTimer); peekNext = n;
    peekTimer = setTimeout(() => {
      if (keepPeek()) { peekNext = null; return; }
      hidePeek(); peekAt = peekNext = n;
      peek(n).catch(() => {});
    }, $('peek').hidden ? 180 : 300);
  } else if (bare) {
    const i = spans.indexOf(bare), s = doc.sentences[i];
    if (s && !s.drawn && !s.asked) {
      s.asked = true;
      api(`/sentences/${s.id}/tokens`).then(r => r.json()).then(tokens => { s.asked = false; if (!s.drawn && spans[i] === bare) { s.tokens = tokens; draw(i); } }).catch(() => { s.asked = false; });
    }
  }
});
$('text').addEventListener('pointerleave', leavePeek);
$('text').addEventListener('scroll', () => { if (!keepPeek()) hidePeek(); }, { passive: true });
$('peek').addEventListener('pointerenter', () => { clearTimeout(peekTimer); peekNext = null; });
$('peek').addEventListener('pointerleave', e => { if (!e.buttons) leavePeek(); });
document.addEventListener('pointerdown', e => { if (!$('peek').hidden && !$('peek').contains(e.target)) hidePeek(); });

function showStar() {
  const on = !!doc.sentences[cur].star;
  $('star').setAttribute('aria-pressed', on);
  spans[cur].classList.toggle('starred', on);
}
function save(s, patch) {
  Object.assign(s, patch);
  saving = saving.then(() => send('PATCH', `/sentences/${s.id}`, patch)).catch(e => setStatus(`Not saved: ${e.message}`));
}

$('back').onclick = () => { location.hash = doc?.book_id ? `b${doc.book_id}` : ''; };
$('play').onclick = toggle;
$('replay').onclick = repeat;
$('back-word').onclick = backWord;
$('prev').onclick = () => go(cur - 1);
$('next').onclick = () => go(cur + 1);
$('star').onclick = () => { const s = doc.sentences[cur]; save(s, { star: !s.star }); showStar(); };
$('say').onchange = async () => {
  stop(); save(doc.sentences[cur], { say: $('say').value });
  await saving;
  redraw(false).catch(e => setStatus(e.message));
};
$('note').onchange = () => save(doc.sentences[cur], { note: $('note').value });
$('speed').onchange = () => { audio.playbackRate = Number($('speed').value); };
$('voice').onchange = () => { if (playing) playCurrent(); else held = false; };
$('level').onchange = () => { if (!$('library').hidden) showLibrary(); };
$('prev-chapter').onclick = () => { closeSheet(); openChapter(doc.prev, false); };
$('next-chapter').onclick = () => { closeSheet(); openChapter(doc.next, false); };
/* Phones keep the chapters with the options and pitch by the fox. Wide screens have room for them by the sentence count and beside the player,
   and there the options stay open while you play, so voices and speeds are easy to compare. */
const wide = matchMedia('(min-width: 641px)'), roomy = matchMedia('(min-width: 900px)');
function place() {
  $('options').popover = wide.matches ? 'manual' : 'auto';
  if (wide.matches) { $('count').before($('prev-chapter'), $('next-chapter')); $('pitch-side').prepend($('show-pitch')); }
  else { $('hide').before($('prev-chapter'), $('next-chapter')); $('by-fox').prepend($('show-pitch')); }
  $(roomy.matches ? 'pitch-side' : 'by-fox').append($('quiet'), $('quiet-speed'));
}
for (const size of [wide, roomy]) size.addEventListener('change', place);
place();
$('furigana').onchange = showFurigana;
function setPitch(on) {
  $('show-pitch').setAttribute('aria-pressed', on);
  if (!on && quiet) { quiet = 0; lightBeat(-1); setStatus(''); }
  if (doc) showPitch().catch(e => setStatus(e.message));
}
$('show-pitch').onclick = () => { const on = !pitchOpen(); setPitch(on); keep('pitch-panel', String(on)); };
$('quiet').onclick = replayQuietly;
$('hide').onclick = () => $('hide').setAttribute('aria-pressed', $('text').classList.toggle('hide-text'));
const closeSheet = () => { if ($('options').matches(':popover-open')) $('options').hidePopover(); };
$('more').onclick = () => { closeSheet(); $('details').hidden = !$('details').hidden; $('more').setAttribute('aria-expanded', !$('details').hidden); };

/* Settings are shared by every device. This one's copy is used until the server answers, and when it can't be reached.
   Changes made elsewhere arrive with the regular check, but never in the middle of a sentence. */
const SETTINGS = ['mode', 'speed', 'voice', 'furigana', 'level', 'quiet-speed'];
let unsent = {}, sending = null, changes = 0;
function keep(name, value) {
  if (localStorage.getItem(name) === value) return;
  localStorage.setItem(name, value);
  changes++; unsent[name] = value;
  sendSettings();
}
function sendSettings() {
  sending ??= (async () => {
    while (Object.keys(unsent).length) {
      const patch = unsent;
      unsent = {};
      try { await send('PATCH', '/settings', patch); } catch { unsent = { ...patch, ...unsent }; break; } // the next check tries again
    }
  })().finally(() => { sending = null; });
  return sending;
}
async function syncSettings() {
  if (document.hidden) return;
  await sendSettings();
  if (Object.keys(unsent).length) return;
  const was = changes, saved = await (await api('/settings')).json();
  if (was !== changes || playing || quiet || document.activeElement?.matches('select')) return;
  for (const name of [...SETTINGS, 'pitch-panel']) {
    const mine = localStorage.getItem(name), value = saved[name];
    if (value === undefined) { if (mine !== null) unsent[name] = mine; continue; } // never shared before
    if (value === mine) continue;
    if (name === 'pitch-panel') { localStorage.setItem(name, value); setPitch(value === 'true'); continue; }
    if (![...$(name).options].some(o => o.value === value)) continue;
    localStorage.setItem(name, value);
    $(name).value = value;
    $(name).dispatchEvent(new Event('change'));
  }
  if (Object.keys(unsent).length) await sendSettings();
}

if (localStorage.getItem('mode') === 'one') localStorage.setItem('mode', 'echo'); // the two were merged
for (const id of SETTINGS) {
  const saved = localStorage.getItem(id);
  if (saved && [...$(id).options].some(o => o.value === saved)) $(id).value = saved;
  $(id).addEventListener('change', () => { keep(id, $(id).value); $(id).blur(); });
}
/* Shows a list as a row of buttons, so every choice is in view and one click away. */
function choices(id) {
  const list = $(id), row = el('div', { className: 'seg', role: 'group', ariaLabel: list.previousElementSibling.textContent });
  const buttons = [...list.options].map(o => el('button', { type: 'button', title: o.text, onclick: () => { list.value = o.value; list.dispatchEvent(new Event('change')); } }, o.dataset.short ?? o.text));
  const show = () => buttons.forEach((b, i) => b.setAttribute('aria-pressed', i === list.selectedIndex));
  row.append(...buttons); list.after(row);
  list.addEventListener('change', show); show();
}
['mode', 'speed', 'voice', 'furigana'].forEach(choices);

/* Keyboard */
function choose(id, step, wrap) {
  const list = $(id), n = list.options.length, i = list.selectedIndex + step;
  list.selectedIndex = wrap ? (i + n) % n : Math.min(n - 1, Math.max(0, i));
  list.dispatchEvent(new Event('change'));
  setStatus(id === 'speed' ? `Speed ${list.value}` : list.selectedOptions[0].text);
}
let beforeLoop = 'listen';
function toggleLoop() {
  const mode = $('mode');
  if (mode.value === 'loop') mode.value = beforeLoop; else { beforeLoop = mode.value; mode.value = 'loop'; }
  mode.dispatchEvent(new Event('change'));
  setStatus(mode.selectedOptions[0].text);
}
function writeNote() { pause(); if ($('details').hidden) $('more').click(); $('note').focus(); }
function closePanels() {
  if ($('options').matches(':popover-open')) return closeSheet();
  hidePeek(); closeWord();
  if (!$('details').hidden) $('more').click();
}
const KEYS = {
  ' ': toggle, r: repeat, b: backWord, e: stopAtEnd, l: toggleLoop, m: () => choose('mode', 1, true),
  ArrowLeft: () => go(cur - 1), ArrowRight: () => go(cur + 1),
  ShiftArrowLeft: () => openChapter(doc.prev, false), ShiftArrowRight: () => openChapter(doc.next, false),
  '[': () => choose('speed', -1), ']': () => choose('speed', 1),
  f: () => choose('furigana', 1, true), h: () => $('hide').click(), s: () => $('star').click(),
  p: () => $('show-pitch').click(), v: replayQuietly, n: writeNote, Escape: closePanels, '?': () => $('keys').showModal(),
};
$('show-pitch').setAttribute('aria-pressed', localStorage.getItem('pitch-panel') === 'true');
document.addEventListener('keydown', e => {
  if (!doc || e.metaKey || e.ctrlKey || e.altKey || document.querySelector('dialog[open]')) return;
  if (e.target.closest('input, textarea, select')) { if (e.key === 'Escape' && !e.isComposing) e.target.blur(); return; }
  const key = e.key.startsWith('Arrow') && e.shiftKey ? `Shift${e.key}` : e.key.length > 1 ? e.key : e.key.toLowerCase();
  if (!Object.hasOwn(KEYS, key)) return;
  e.preventDefault();
  if (!e.repeat || key.startsWith('Arrow')) KEYS[key]();
});
$('show-keys').onclick = () => $('keys').showModal();
$('close-keys').onclick = () => $('keys').close();

const route = () => {
  closeSheet();
  const hash = decodeURIComponent(location.hash);
  const failed = e => { stop(); doc = null; show('library'); $('notice').textContent = e.message; };
  const [, character] = hash.match(/^#k(.?)$/u) ?? [];
  if (character !== undefined) return showKanji(character).catch(failed);
  cameFrom = hash.slice(1);
  const [, isBook, id, at] = location.hash.match(/^#(b?)(\d+)(?:-(\d+))?$/) ?? [];
  (id ? (isBook ? showBook(id) : showDoc(id, Number(at))) : showLibrary()).catch(failed);
};
/* The fox on the front page wags its tail now and then. The picture has to be part of the page for the tail to move by itself. */
async function wagging() {
  const picture = document.querySelector('img.scene');
  const svg = new DOMParser().parseFromString(await (await fetch(picture.src)).text(), 'image/svg+xml').documentElement;
  const tail = svg.querySelector('#tail');
  if (!tail) return;
  svg.setAttribute('class', 'scene');
  svg.setAttribute('aria-hidden', 'true');
  picture.replaceWith(svg);
  const still = matchMedia('(prefers-reduced-motion: reduce)');
  const later = () => setTimeout(() => {
    if (!still.matches && !document.hidden && !$('library').hidden) {
      const wags = 2 + Math.floor(Math.random() * 3);
      const swing = Array.from({ length: wags }, () => ['rotate(-13deg)', 'rotate(7deg)']).flat();
      tail.animate({ transform: ['none', ...swing, 'none'], easing: 'ease-in-out' }, wags * 420 + 200);
    }
    later();
  }, 3000 + Math.random() * 9000);
  later();
}
wagging().catch(() => {}); // without it, the still picture stays
showFurigana();
addEventListener('hashchange', route);
route();
check();
