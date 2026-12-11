// فِهرِس — front end. Plain ES modules, no build step.
const form = document.getElementById('search-form');
const input = document.getElementById('q');
const results = document.getElementById('results');
const meta = document.getElementById('meta');
const empty = document.getElementById('empty');
const stats = document.getElementById('stats');
const reader = document.getElementById('reader');
const readerTitle = document.getElementById('reader-title');
const readerBody = document.getElementById('reader-body');
const readerUrl = document.getElementById('reader-url');

const ARABIC_NUM = new Intl.NumberFormat('ar-EG');

async function loadStats() {
  try {
    const res = await fetch('/api/stats');
    const s = await res.json();
    stats.textContent = `${ARABIC_NUM.format(s.documents)} مقالة · ${ARABIC_NUM.format(s.vocabulary)} كلمة في الفهرس`;
  } catch (err) {
    stats.textContent = '';
  }
}

function snippetNode(segments) {
  const p = document.createElement('p');
  for (const seg of segments) {
    if (seg.hit) {
      const mark = document.createElement('mark');
      mark.textContent = seg.text;
      p.appendChild(mark);
    } else {
      p.appendChild(document.createTextNode(seg.text));
    }
  }
  return p;
}

function renderResults(payload) {
  results.replaceChildren();
  empty.hidden = true;
  if (!payload.results.length) {
    meta.hidden = false;
    meta.textContent = `لا نتائج لـ «${payload.query}» · ${payload.took_ms} م.ث`;
    empty.hidden = false;
    empty.querySelector('p').textContent = 'جرّب كلمة أعم، أو استخدم * في آخر الكلمة للبحث بالبادئة.';
    return;
  }
  meta.hidden = false;
  meta.textContent = `${ARABIC_NUM.format(payload.results.length)} نتيجة في ${payload.took_ms} م.ث`;
  for (const r of payload.results) {
    const card = document.createElement('article');
    card.className = 'result';
    const h = document.createElement('h3');
    h.textContent = r.title;
    card.appendChild(h);
    card.appendChild(snippetNode(r.snippet));
    const row = document.createElement('div');
    row.className = 'row';
    const score = document.createElement('span');
    score.textContent = `score ${r.score.toFixed(2)}`;
    const terms = document.createElement('span');
    terms.className = 'terms';
    terms.textContent = r.matched_terms.slice(0, 6).join(' · ');
    row.append(score, terms);
    card.appendChild(row);
    card.addEventListener('click', () => openDoc(r.doc_id));
    results.appendChild(card);
  }
}

async function runSearch(query) {
  if (!query.trim()) return;
  const url = new URL(location.href);
  url.searchParams.set('q', query);
  history.replaceState(null, '', url);
  meta.hidden = false;
  meta.textContent = '…';
  try {
    const res = await fetch(`/api/search?q=${encodeURIComponent(query)}&k=10`);
    renderResults(await res.json());
  } catch (err) {
    meta.textContent = 'تعذّر الوصول إلى الخادم.';
  }
}

async function openDoc(docId) {
  const res = await fetch(`/api/doc/${docId}`);
  if (!res.ok) return;
  const doc = await res.json();
  readerTitle.textContent = doc.title;
  readerUrl.href = doc.url;
  readerBody.replaceChildren();
  for (const para of doc.text.split('\n').filter((p) => p.trim().length > 30)) {
    const p = document.createElement('p');
    p.textContent = para;
    readerBody.appendChild(p);
  }
  reader.hidden = false;
}

form.addEventListener('submit', (event) => {
  event.preventDefault();
  runSearch(input.value);
});

document.getElementById('close-reader').addEventListener('click', () => {
  reader.hidden = true;
});
reader.addEventListener('click', (event) => {
  if (event.target === reader) reader.hidden = true;
});
document.addEventListener('keydown', (event) => {
  if (event.key === 'Escape') reader.hidden = true;
});

const initial = new URL(location.href).searchParams.get('q');
if (initial) {
  input.value = initial;
  runSearch(initial);
}
loadStats();
