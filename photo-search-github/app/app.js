// S (texts) and LANG come from /strings.js
const $ = (id) => document.getElementById(id);
const TOKEN = document.querySelector('meta[name=token]').content;
const fmt = (key, values = {}) => S[key].replace(/\{(\w+)\}/g, (_, name) => values[name]);
const day = (s) => (s ? new Date(s + 'T00:00').toLocaleDateString(LANG, { dateStyle: 'medium' }) : S.nodate);

let offset = 0;
let request = 0; // number of the latest search, so that late answers are ignored
let current = null;
let undated = 0;
let timer;

async function getJson(url) {
  const r = await fetch(url);
  if (!r.ok) throw Error(r.status);
  return r.json();
}

async function search(more) {
  const n = ++request;
  if (!more) offset = 0;
  const dated = $('from').value || $('to').value;
  $('ndl').hidden = !dated;
  const p = new URLSearchParams({ q: $('q').value, offset, nodate: $('nd').checked ? 1 : 0 });
  if ($('from').value) p.set('from', $('from').value);
  if ($('to').value) p.set('to', $('to').value);
  try {
    const r = await getJson('/api/search?' + p);
    if (n !== request) return;
    if (!more) $('grid').replaceChildren();
    for (const x of r.items) {
      const button = document.createElement('button');
      const img = document.createElement('img');
      img.src = '/thumb/' + x.id;
      img.loading = 'lazy';
      img.alt = x.alt || S.photo + ', ' + day(x.taken);
      button.onclick = () => show(x.id);
      button.append(img);
      $('grid').append(button);
    }
    offset += r.items.length;
    $('more').hidden = offset >= r.total;
    $('info').textContent =
      fmt($('q').value.trim() ? 'found' : 'all', { n: r.total }) +
      (dated && r.undated
        ? fmt($('nd').checked ? 'undated_shown' : 'undated_hidden', { n: r.undated })
        : fmt('undated', { n: undated }));
    $('empty').hidden = r.total > 0;
    $('empty').textContent = dated ? S.empty_dated : S.empty;
  } catch (e) {
    if (n === request) $('info').textContent = S.offline;
  }
}

async function show(id) {
  try {
    const d = await getJson('/api/photo/' + id);
    current = id;
    $('err').textContent = d.problem;
    $('open').disabled = $('reveal').disabled = !!d.problem;
    $('big').src = '/view/' + id;
    $('big').alt = d.description || S.photo;
    $('name').textContent = d.name;
    $('meta').textContent = day(d.taken) + ' · ' + d.folder;
    $('desc').textContent = d.description || S.nodesc;
    $('kwb').hidden = !d.keywords.length;
    $('kw').textContent = d.keywords.join(', ');
    $('ocb').hidden = !d.ocr;
    $('ocr').textContent = d.ocr;
    $('dlg').showModal();
  } catch (e) {
    $('info').textContent = S.cant_show;
  }
}

async function act(action) {
  const r = await fetch('/' + action + '/' + current, { method: 'POST', headers: { 'X-Token': TOKEN } }).catch(() => ({}));
  const j = r.ok || !r.json ? {} : await r.json().catch(() => ({}));
  $('err').textContent = r.ok ? '' : (r.status === 409 && j.error) || S.cant_open;
}

async function progress() {
  try {
    const s = await getJson('/api/progress');
    undated = s.undated;
    $('bar').max = s.photos || 1;
    $('bar').value = s.described;
    if (!s.folders) {
      $('st').textContent = S.nofolders;
      return;
    }
    const hours = s.sec ? ((s.photos - s.described - s.failed) * s.sec) / 3600 : 0;
    const left = !hours ? '' : hours < 1 ? S.left_hour : fmt('left', { n: Math.round(hours) });
    const state = fmt(s.state, { why: s.why }) + (s.state === 'running' ? left : '');
    $('st').textContent =
      fmt('status', { a: s.described, b: s.photos, state }) +
      (s.failed ? fmt('failed', { n: s.failed }) : '') +
      (s.semantic === 'loading' ? S.sem_loading : s.semantic === 'error' ? S.sem_error : '');
  } catch (e) {
    $('st').textContent = S.off;
  }
}

$('f').onsubmit = (e) => {
  e.preventDefault();
  search();
};
$('q').oninput = () => {
  clearTimeout(timer);
  timer = setTimeout(search, 450);
};
for (const id of ['from', 'to', 'nd']) $(id).onchange = () => search();
$('more').onclick = () => search(true);
$('close').onclick = () => $('dlg').close();
$('dlg').onclick = (e) => {
  if (e.target === $('dlg')) $('dlg').close();
};
$('dlg').onclose = () => $('big').removeAttribute('src');
$('open').onclick = () => act('open');
$('reveal').onclick = () => act('reveal');
progress().then(() => search());
setInterval(progress, 15000);
