import {makeSubmission, mergeSubmission, makeProposal, instanceFromForm, newInstanceValues, METHOD_CLASSES, MODELS} from './submission.mjs';
import {PRESETS, CELLS, ELEMENTS, continuumInstanceFromForm, continuumFormValues} from './continuum.mjs';
// How an instance's energies are compared: per site, per electron or particle, or the total energy of the system.
// Links made before a category was renamed keep working.
const RENAMED_CATEGORIES = {'continuous-space': 'continuum-electrons'};
const RENAMED_FAMILIES = {'3D electron gas': ['Electron gas', '3D'], '2D electron gas': ['Electron gas', '2D'], 'Square J₁–J₂': ['J₁–J₂ Heisenberg', 'Square'],
  'Chain Heisenberg': ['Heisenberg', 'Chain'], 'Square Heisenberg': ['Heisenberg', 'Square'], 'Triangular Heisenberg': ['Heisenberg', 'Triangular'], 'Kagome Heisenberg': ['Heisenberg', 'Kagome'],
  'Pyrochlore Heisenberg': ['Heisenberg', 'Pyrochlore'], 'Chain transverse-field Ising': ['Transverse-field Ising', 'Chain'], 'Square transverse-field Ising': ['Transverse-field Ising', 'Square'],
  'Square Hubbard': ['Hubbard', 'Square'], 'Square t–t′ Hubbard': ['t–t′ Hubbard', 'Square'], 'Square t–V': ['t–V', 'Square']};
// Instances whose key changed when their definition was corrected (U = 10^(5/9), not 3.5981).
const RENAMED_INSTANCES = {'hubbard-square-4x4-pbc-u3p5981-n8-sz0': 'hubbard-square-4x4-pbc-u3p59381-n8-sz0', 'hubbard-square-4x4-pbc-u3p5981-n10-sz0': 'hubbard-square-4x4-pbc-u3p59381-n10-sz0'};
// The parts of a model (its lattices, dimensions, molecules or materials): lattices and dimensions in a fixed
// order, other parts in the order of the registry. nqsbot/build.py orders the sidebar the same way.
const PART_ORDER = ['Chain', 'Square', 'Triangular', 'Honeycomb', 'Kagome', 'Pyrochlore', '3D', '2D', '1D'];
const partsOf = benchmarks => { const seen = [...new Set(benchmarks.map(b => b.part))], rank = p => PART_ORDER.includes(p) ? PART_ORDER.indexOf(p) : PART_ORDER.length + seen.indexOf(p); return seen.sort((x, y) => rank(x) - rank(y)); };
const partLink = (family, part) => '#benchmarks?family=' + encodeURIComponent(family) + (part ? '&part=' + encodeURIComponent(part) : '');
const PER_WORD = {cell: 'primitive cell'}, perWord = per => PER_WORD[per] || per;
const perSuffix = per => per === 'system' ? '' : ` / ${perWord(per)}`;
const countHeader = b => b.category === 'continuum-electrons' ? 'Electrons' : 'Sites';
import {filterRows, sortRows, rankByEnergy, summarize, withErrorBar, boundaryClass, BOUNDARY_CLASSES, orderInstances, sortInstanceSummaries} from './leaderboard.mjs';
import {renderEnergyChart} from './charts.mjs';
import {buildIndex, searchInstances, describeFilter, removeSpans, EXAMPLES} from './search.mjs';
import {loadTagger} from './search-tagger.mjs';
let dataset, submission, sort = {key: 'energy', direction: 'asc'};
const instanceSorts = new Map();
const $ = id => document.getElementById(id);
const text = (tag, value, className) => { const el = document.createElement(tag); el.textContent = value; if (className) el.className = className; return el; };
const link = (label, url, className) => { const a = text('a', label, className); a.href = url; a.target = '_blank'; a.rel = 'noopener noreferrer'; return a; };
const classLabel = key => METHOD_CLASSES[key] || key;
const formatCount = n => n.toLocaleString('en-US');
const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;
const shortAuthors = authors => { const list = authors.split(/,\s*/); return list.length > 3 ? `${list.slice(0, 3).join(', ')} et al.` : authors; };

// Small lattice sketch next to a model: a square grid, a triangular lattice (rows offset by half a spacing,
// bonds along (1,0), (0,1) and (-1,1)), a chain, or a kagome patch of corner-sharing triangles.
function latticeKind(family) { return /molecule|graphene/i.test(family) ? 'molecule' : /electron gas|continuum/i.test(family) ? 'continuum' : /triangular/i.test(family) ? 'triangular' : /kagome/i.test(family) ? 'kagome' : /pyrochlore/i.test(family) ? 'pyrochlore' : /chain/i.test(family) ? 'chain' : 'square'; }
function lattice(kind = 'square') {
  const ns = 'http://www.w3.org/2000/svg', svg = document.createElementNS(ns, 'svg'); svg.setAttribute('viewBox', '0 0 76 66'); svg.setAttribute('aria-hidden', 'true');
  const line = (p, q) => { const l = document.createElementNS(ns, 'line'); Object.entries({x1: p[0], y1: p[1], x2: q[0], y2: q[1]}).forEach(([k, v]) => l.setAttribute(k, v)); svg.append(l); };
  const dot = ([cx, cy]) => { const c = document.createElementNS(ns, 'circle'); Object.entries({cx, cy, r: 3}).forEach(([k, v]) => c.setAttribute(k, v)); svg.append(c); };
  if (kind === 'molecule') {
    const ring = [0, 1, 2, 3, 4, 5].map(k => [38 + 20 * Math.sin(k * Math.PI / 3), 33 - 20 * Math.cos(k * Math.PI / 3)]);
    ring.forEach((p, k) => line(p, ring[(k + 1) % 6])); ring.forEach(dot); return svg;
  }
  if (kind === 'chain') {
    const points = [0, 1, 2, 3].map(i => [8 + i * 20, 33]);
    points.slice(1).forEach((p, i) => line(points[i], p)); points.forEach(dot); return svg;
  }
  if (kind === 'continuum') {
    // Particles at irregular positions in a periodic box: a system in continuous space.
    const box = document.createElementNS(ns, 'rect'); Object.entries({x: 6, y: 6, width: 64, height: 54, fill: 'none'}).forEach(([k, v]) => box.setAttribute(k, v)); svg.append(box);
    [[18, 18], [44, 14], [60, 30], [30, 34], [14, 48], [50, 48], [38, 54]].forEach(dot); return svg;
  }
  if (kind === 'pyrochlore') {
    // A tetrahedron, the building block of the pyrochlore lattice, drawn in perspective.
    const p = [[12, 52], [60, 54], [40, 40], [34, 10]];
    [[0, 1], [0, 2], [1, 2], [0, 3], [1, 3], [2, 3]].forEach(([i, j]) => line(p[i], p[j])); p.forEach(dot); return svg;
  }
  if (kind === 'kagome') {
    // A row of the kagome lattice: a straight line of bonds with corner-sharing triangles alternately below and above.
    const a = 20, h = a * Math.sqrt(3) / 2, row = [0, 1, 2, 3].map(i => [8 + i * a, 33]);
    row.slice(1).forEach((p, i) => line(row[i], p));
    [[0, 1, h], [1, 2, -h], [2, 3, h]].forEach(([i, j, dy]) => { const apex = [(row[i][0] + row[j][0]) / 2, 33 + dy]; line(row[i], apex); line(row[j], apex); dot(apex); });
    row.forEach(dot); return svg;
  }
  const triangular = kind === 'triangular';
  const a = 21, rows = 3, cols = 3, dy = triangular ? a * Math.sqrt(3) / 2 : a;
  const at = (i, j) => [10 + i * a + (triangular ? j * a / 2 : 0), 12 + j * dy];
  for (let j = 0; j < rows; j++) for (let i = 0; i < cols; i++) {
    if (i + 1 < cols) line(at(i, j), at(i + 1, j));
    if (j + 1 < rows) line(at(i, j), at(i, j + 1));
    if (triangular && j + 1 < rows && i > 0) line(at(i, j), at(i - 1, j + 1));
  }
  for (let j = 0; j < rows; j++) for (let i = 0; i < cols; i++) dot(at(i, j));
  return svg;
}
// The stable ID is for readers. Result rows and form values retain the original key.
function instanceFor(key) {
  if (!key) return undefined;
  return dataset?.benchmarks.find(b => b.id === key || b.short_id === String(key).toUpperCase());
}
const instanceLink = b => '#benchmarks?system=' + encodeURIComponent(b.short_id || b.id);

function route() {
  const requested = location.hash.slice(1).split('?')[0] || 'overview';
  // In-page anchors such as the skip link are not routes; leave the current view alone.
  if (!['overview', 'benchmarks', 'wiki', 'contribute', 'submit', 'settings', 'learn'].includes(requested) && document.getElementById(requested)) return;
  const name = ['overview', 'benchmarks', 'wiki', 'contribute', 'submit', 'settings'].includes(requested) ? requested : (requested === 'learn' ? 'wiki' : 'overview');
  document.querySelectorAll('.view').forEach(el => el.hidden = el.id !== name);
  document.querySelectorAll('[data-nav]').forEach(el => { if (el.dataset.nav === name) el.setAttribute('aria-current', 'page'); else el.removeAttribute('aria-current'); });
  const params = new URLSearchParams(location.hash.split('?')[1] || '');
  const system = RENAMED_INSTANCES[params.get('system')] || params.get('system');
  const benchmark = instanceFor(system);
  // A query (#benchmarks?q=…) replaces the model index with the instances it finds.
  const query = (params.get('q') || (!benchmark && /^kw-/i.test(system) ? system : '')).trim();
  $('board-search').hidden = Boolean(benchmark);
  $('board-overview').hidden = name !== 'benchmarks' || Boolean(benchmark) || Boolean(query);
  $('search-results').hidden = name !== 'benchmarks' || Boolean(benchmark) || !query;
  // The box follows the address (links, back and forward); while typing the two already agree.
  if ($('board-query').value.trim() !== query) $('board-query').value = query;
  if (dataset && name === 'benchmarks' && !benchmark && query) { renderSearch(query); markFamily(null, null); }
  else if (dataset && name === 'benchmarks' && !benchmark) {
    const [family, part] = RENAMED_FAMILIES[params.get('family')] || [params.get('family'), params.get('part')];
    renderBoardOverview(family, RENAMED_CATEGORIES[params.get('category')] || params.get('category'), part); markFamily(family, part);
  }
  $('board-detail').hidden = !benchmark;
  const like = instanceFor(params.get('like'));
  if (name === 'submit' && like && prefilled !== location.hash) { prefilled = location.hash; prefillFrom(like); }
  if (name === 'submit' && !params.get('like')) { prefilled = null; $('prefill-note').hidden = true; }
  if (benchmark) {
    $('model-select').value = benchmark.family;
    renderInstances('model-select', 'system-select', benchmark.id);
    renderResults();
  }
  document.title = name === 'overview' ? 'Ketworks — Neural quantum states' : `${{benchmarks: 'Ketboard', wiki: 'Ketbook'}[name] || name.charAt(0).toUpperCase() + name.slice(1)} — Ketworks`;
}

// Landing page: the book's contents grouped by section, and a ledger of benchmark instances.
function sections() { return [...new Set(dataset.wiki.map(page => page.section))]; }
function topicGroups(pages) {
  return [...new Set(pages.map(page => page.subsection || ''))].map(title => ({
    title, pages: pages.filter(page => (page.subsection || '') === title)
  }));
}
function renderContents() {
  $('book-contents').replaceChildren();
  sections().forEach((section, s) => {
    const column = text('div', '', 'contents-column');
    const head = text('p', '', 'contents-section'); head.append(text('span', '', 'section-mark'), text('span', section)); column.append(head);
    topicGroups(dataset.wiki.filter(page => page.section === section)).forEach(topic => {
      if (topic.title) column.append(text('h3', topic.title, 'contents-subsection'));
      topic.pages.forEach(page => {
        const a = text('a', '', 'contents-entry'); a.href = `wiki/${page.slug}/`;
        a.append(text('span', String(dataset.wiki.indexOf(page) + 1).padStart(2, '0'), 'mono'), text('strong', page.title), text('span', page.summary, 'contents-summary'));
        column.append(a);
      });
    });
    $('book-contents').append(column);
  });
}
function renderLedger() { $('home-board').replaceChildren(); modelIndex($('home-board')); }

// Ketboard without a selected instance. The index lists the classes of systems and, in each, one row per model;
// a model opens its own page with every instance and its lowest reported energy. A class narrows the index to it.
function boardCounts(benchmarks) {
  const ids = new Set(benchmarks.map(b => b.id)), rows = dataset.results.filter(r => ids.has(r.benchmark_id));
  const papers = new Map(rows.map(r => [r.paper.id.replace(/v\d+$/, ''), r.paper]));
  const latest = [...papers.values()].sort((a, b) => b.published.localeCompare(a.published))[0];
  return {instances: benchmarks.length, results: rows.length, papers: papers.size, latest};
}
function categoryHead(category, title, meta) {
  const head = text('div', '', 'category-head'); const heading = text('h2', ''); const anchor = text('a', title); anchor.href = '#benchmarks?category=' + encodeURIComponent(category); heading.append(anchor);
  head.append(heading); if (meta) head.append(text('p', meta, 'family-meta')); return head;
}
function instanceTable(entries, sortId) {
  const first = entries[0].benchmark, per = first.per || 'site';
  const table = text('table', '', 'ledger instance-table'), head = document.createElement('thead'), headers = document.createElement('tr'), body = document.createElement('tbody');
  let current = instanceSorts.get(sortId) || {key: 'sites', direction: 'asc'};
  const rows = new Map(entries.map(entry => {
    const {benchmark, count, best} = entry;
    const tr = document.createElement('tr'), cell = text('td', ''), link = text('a', benchmark.instance_label || benchmark.id, 'instance-link'); link.href = instanceLink(benchmark); cell.append(link);
    const shown = best ? withErrorBar(best.energy_per_site, best.uncertainty_per_site, best.uncertainty_type) : {text: '—'}, energy = text('td', shown.text, 'num energy');
    if (best) energy.append(text('small', `${best.method} · ${classLabel(best.method_class)} · arXiv:${best.paper.id}${shown.missing ? ' · no error bar printed' : ''}`));
    tr.append(cell, text('td', String(benchmark.sites), 'num mono'), text('td', formatCount(count), 'num mono'), energy);
    return [entry, tr];
  }));
  const render = () => {
    body.replaceChildren(...sortInstanceSummaries(entries, current.key, current.direction).map(entry => rows.get(entry)));
    headers.querySelectorAll('th').forEach(th => {
      if (th.firstElementChild?.dataset.sort === current.key) th.setAttribute('aria-sort', current.direction === 'asc' ? 'ascending' : 'descending');
      else th.removeAttribute('aria-sort');
    });
  };
  [['instance', 'Instance'], ['sites', countHeader(first)], ['results', 'Results']].forEach(([key, label]) => {
    const th = text('th', '', key === 'instance' ? '' : 'num'), button = text('button', label, 'sort'); th.scope = 'col'; button.type = 'button'; button.dataset.sort = key;
    button.addEventListener('click', () => {
      current = {key, direction: key === current.key && current.direction === 'asc' ? 'desc' : 'asc'};
      instanceSorts.set(sortId, current); render();
    });
    th.append(button); headers.append(th);
  });
  // These energies describe different problems, so they are displayed without a sorting control.
  const energyHeader = text('th', per === 'system' ? 'Lowest total energy' : 'Lowest energy' + perSuffix(per), 'num'); energyHeader.scope = 'col'; headers.append(energyHeader);
  head.append(headers); table.append(head, body); render(); return table;
}
function familyBlock(family, summary, onlyPart) {
  const all = summary.filter(s => s.benchmark.family === family), parts = partsOf(all.map(s => s.benchmark));
  const part = parts.includes(onlyPart) ? onlyPart : null, entries = part ? all.filter(s => s.benchmark.part === part) : all, counts = boardCounts(entries.map(s => s.benchmark));
  const group = text('section', '', 'board-family');
  const head = text('div', '', 'family-head'); const title = text('h3', ''); title.append(lattice(latticeKind(family)), text('span', family));
  head.append(title, text('p', `${plural(counts.instances, 'instance')}, ${plural(counts.results, 'result')} from ${plural(counts.papers, 'paper')}`, 'family-meta'));
  // The benchmark page: in the head when the whole model has one, otherwise in the heading of each part that has one.
  const wikis = new Set(all.map(s => s.benchmark.wiki)), shared = wikis.size === 1 ? all[0].benchmark.wiki : null;
  const pageLink = wiki => { const link = text('a', 'Benchmark page', 'text-link'); link.href = `wiki/${wiki}/`; return link; };
  if (shared) head.append(pageLink(shared));
  // A new instance starts from the smallest instance shown that a template rebuilds (or, if none does, from the smallest as a proposal).
  const bySize = entries.map(s => s.benchmark).sort((a, b) => a.sites - b.sites), start = bySize.find(startValues) || bySize[0];
  const add = text('a', 'Add an instance of this model', 'text-link'); add.href = '#submit?like=' + encodeURIComponent(start.id); head.append(add);
  group.append(head);
  // A model with several parts gets a menu: all of them, or one part (a lattice, a dimension, a molecule, a material).
  if (parts.length > 1) {
    const menu = text('nav', '', 'part-menu'); menu.setAttribute('aria-label', `Parts of ${family}`);
    [[null, all.length], ...parts.map(p => [p, all.filter(s => s.benchmark.part === p).length])].forEach(([p, n]) => {
      const a = text('a', p || 'All', 'part-chip'); a.href = partLink(family, p); a.append(text('span', String(n), 'part-count'));
      if (p === part) a.setAttribute('aria-current', 'true'); menu.append(a);
    });
    group.append(menu);
  }
  // Within a part, one table per section, each with its own heading when the part has more than one, so that
  // problems of different kinds are not read as one series. Lattice instances are sectioned by boundary class
  // (periodic, periodic × antiperiodic, cylinder, open); an instance can name its own section instead (continuum
  // instances are sectioned by particle number and cell, or by structure).
  (part ? [part] : parts).forEach(p => {
    const inPart = entries.filter(s => s.benchmark.part === p);
    const partHead = text('h4', '', 'part-head'); partHead.append(text('span', p));
    const partWikis = new Set(inPart.map(s => s.benchmark.wiki));
    if (!shared && partWikis.size === 1 && inPart[0].benchmark.wiki) partHead.append(pageLink(inPart[0].benchmark.wiki));
    group.append(partHead);
    const smallest = c => Math.min(...inPart.filter(s => sectionOf(s.benchmark) === c).map(s => s.benchmark.sites));
    const classes = [...new Set([...BOUNDARY_CLASSES, ...inPart.map(s => sectionOf(s.benchmark)).sort((x, y) => smallest(x) - smallest(y))])].filter(c => inPart.some(s => sectionOf(s.benchmark) === c));
    classes.forEach(boundary => {
      // Units per section: one model can mix energies per atom and per primitive cell (solids).
      if (classes.length > 1) group.append(text('h5', boundaryTitle(boundary), 'boundary-head'));
      const wrap = text('div', '', 'table-scroll');
      wrap.append(instanceTable(inPart.filter(s => sectionOf(s.benchmark) === boundary), JSON.stringify([family, p, boundary]))); group.append(wrap);
    });
  });
  return group;
}
const sectionOf = b => b.group || boundaryClass(b);
const boundaryTitle = c => ({Cylinder: 'Cylinders (periodic along one direction, open along the other)', Open: 'Open boundaries', Periodic: 'Periodic boundaries', 'Periodic × antiperiodic': 'Periodic × antiperiodic boundaries'})[c] || c;

// Search (site/search.mjs): the query is read into filters, shown as chips that remove their words from the query,
// and the instances found are listed like a model page, one table per model, lattice and boundary class.
let searchIndex = null, summaries = null, lastSearch = null, searchTimer = null, learnedTagger = null, taggerState = 'idle';
// The learned tagger (search-tagger.mjs and site/search-model, about 5 MB) is fetched the first time a query has words the rules do not know.
function wantTagger(result) {
  if (taggerState !== 'idle' || !result.ignored.length) return;
  taggerState = 'loading';
  loadTagger().then(tagger => { learnedTagger = tagger; taggerState = 'ready'; }).catch(() => { taggerState = 'failed'; })
    .finally(() => { if (new URLSearchParams(location.hash.split('?')[1] || '').get('q')?.trim()) route(); });
}
function searchReady() {
  if (!searchIndex) {
    searchIndex = buildIndex(dataset.benchmarks, dataset.categories);
    summaries = new Map(summarize(dataset.benchmarks, dataset.results).map(s => [s.benchmark.id, s]));
  }
  return searchIndex;
}
function setQuery(value, push = false) {
  if ($('board-query').value !== value) $('board-query').value = value;
  const hash = value.trim() ? '#benchmarks?q=' + encodeURIComponent(value.trim()) : '#benchmarks';
  if (location.hash !== hash) history[push ? 'pushState' : 'replaceState'](null, '', hash);
  route();
}
function noteText(note, index) {
  const names = filters => filters.map(f => describeFilter(f, index)).join(', ');
  if (note.kind === 'related') return `No instance of the model as named matches the other filters; these are from related models (${note.families.join(', ')}).`;
  if (note.kind === 'special') return note.cases.map(c => `Ketboard has no ${c.from} instance that matches the other filters. These are ${c.family} instances, the ${c.condition} case of ${c.from}.`).join(' ');
  if (note.kind === 'nearest') return `No instance matches ${names(note.filters)} exactly. The closest instances:`;
  return `No instance matches every filter. Without ${names(note.filters)}:`;
}
function renderSearch(query) {
  const index = searchReady(), out = $('search-results'), result = searchInstances(query, index, {tagger: learnedTagger});
  lastSearch = result; out.replaceChildren(); wantTagger(result);
  const chips = text('div', '', 'search-chips');
  result.filters.forEach(filter => {
    const label = describeFilter(filter, index), chip = text('span', '', 'search-chip' + (filter.learned ? ' learned' : '')), remove = text('button', '×');
    if (filter.learned) chip.title = `Read by the learned tagger from “${filter.text}”`;
    remove.type = 'button'; remove.title = 'Remove this filter'; remove.setAttribute('aria-label', `Remove the filter ${label}`);
    remove.addEventListener('click', () => { setQuery(removeSpans(query, filter.spans), true); $('board-query').focus(); });
    chip.append(text('span', label, 'chip-text'), remove); chips.append(chip);
  });
  result.ignored.forEach(word => chips.append(text('span', taggerState === 'loading' ? `Reading “${word.text}”…` : `Not used: “${word.text}”`, 'search-chip muted')));
  if (chips.childElementCount) out.append(chips);
  if (result.filters.some(f => f.learned)) out.append(text('p', 'Chips with a blue border were read by a small language model trained on Ketboard’s vocabulary. Remove one if it is wrong.', 'search-help learned-note'));
  if (!result.understood) { out.append(text('p', 'Nothing in this query names a model, lattice, system, size or coupling on Ketboard. Try one of the examples under the box.', 'search-note')); return; }
  if (result.results.length) out.append(text('p', plural(result.results.length, 'instance'), 'search-count'));
  result.notes.forEach(note => out.append(text('p', noteText(note, index), 'search-note')));
  const shown = result.results.length ? result.results : result.nearest, groups = new Map();
  if (!shown.length) { out.append(text('p', 'No instance matches. Remove a filter above.', 'search-note')); return; }
  shown.forEach(f => { const key = `${f.family}\u0000${f.part}`; (groups.get(key) || groups.set(key, []).get(key)).push(f); });
  groups.forEach(list => {
    const first = list[0].benchmark, group = text('section', '', 'board-family'), head = text('div', '', 'family-head'), title = text('h3', ''), name = text('a', '');
    name.href = partLink(first.family, first.part); name.append(lattice(latticeKind(first.family)), text('span', `${first.family} · ${first.part}`)); title.append(name);
    head.append(title, text('p', plural(list.length, 'instance'), 'family-meta')); group.append(head);
    const present = [...new Set(list.map(f => sectionOf(f.benchmark)))], sections = [...BOUNDARY_CLASSES.filter(c => present.includes(c)), ...present.filter(c => !BOUNDARY_CLASSES.includes(c))];
    sections.forEach(section => {
      if (sections.length > 1) group.append(text('h5', boundaryTitle(section), 'boundary-head'));
      const wrap = text('div', '', 'table-scroll');
      wrap.append(instanceTable(list.filter(f => sectionOf(f.benchmark) === section).map(f => summaries.get(f.id)), 'search:' + JSON.stringify([first.family, first.part, section])));
      group.append(wrap);
    });
    out.append(group);
  });
}
function renderExamples() {
  $('search-examples').replaceChildren(text('span', 'For example: '), ...EXAMPLES.flatMap((example, i) => {
    const button = text('button', example, 'search-example'); button.type = 'button';
    button.addEventListener('click', () => { setQuery(example, true); $('board-query').focus(); });
    return i ? [document.createTextNode(' · '), button] : [button];
  }));
}

function modelIndex(container, onlyCategory) {
  const categories = dataset.categories || {};
  Object.entries(categories).forEach(([category, title]) => {
    if (onlyCategory && category !== onlyCategory) return;
    const inCategory = dataset.benchmarks.filter(b => b.category === category);
    const families = [...new Set(inCategory.map(b => b.family))];
    if (!families.length && !onlyCategory) return;
    const section = text('section', '', 'board-category');
    section.append(categoryHead(category, title, families.length ? `${plural(families.length, 'model')} · ${plural(inCategory.length, 'instance')}` : 'No instances yet'));
    if (families.length) {
      const wrap = text('div', '', 'table-scroll'); const table = text('table', '', 'ledger model-index'); const body = document.createElement('tbody');
      table.innerHTML = '<thead><tr><th scope="col">Model</th><th scope="col" class="num">Instances</th><th scope="col" class="num">Results</th><th scope="col" class="num">Papers</th><th scope="col">Latest paper</th></tr></thead>';
      families.forEach(family => {
        const counts = boardCounts(inCategory.filter(b => b.family === family));
        const tr = document.createElement('tr'); const cell = text('td', ''); const name = text('a', '', 'model-link'); name.href = partLink(family); name.append(lattice(latticeKind(family)), text('span', family)); cell.append(name);
        const parts = partsOf(inCategory.filter(b => b.family === family));
        if (parts.length > 1) { const list = text('small', '', 'model-parts'); parts.forEach((p, i) => { if (i) list.append(' · '); const a = text('a', p); a.href = partLink(family, p); list.append(a); }); cell.append(list); }
        const latest = text('td', counts.latest ? counts.latest.published.slice(0, 7) : '—', 'mono latest'); if (counts.latest) latest.append(text('small', `arXiv:${counts.latest.id}`));
        tr.append(cell, text('td', String(counts.instances), 'num mono'), text('td', formatCount(counts.results), 'num mono'), text('td', String(counts.papers), 'num mono'), latest); body.append(tr);
      });
      table.append(body); wrap.append(table); section.append(wrap);
    }
    container.append(section);
  });
}
function renderBoardOverview(onlyFamily, onlyCategory, onlyPart) {
  const container = $('board-overview'); container.replaceChildren();
  const categories = dataset.categories || {};
  if (onlyFamily || onlyCategory) { const back = text('a', '← All of Ketboard', 'text-link board-back'); back.href = '#benchmarks'; container.append(back); }
  if (onlyFamily) {
    const first = dataset.benchmarks.find(b => b.family === onlyFamily);
    if (!first) { container.append(text('p', 'This model is not on Ketboard.', 'empty')); return; }
    const section = text('section', '', 'board-category'); section.append(categoryHead(first.category, categories[first.category] || first.category), familyBlock(onlyFamily, summarize(dataset.benchmarks, dataset.results), onlyPart));
    container.append(section); return;
  }
  modelIndex(container, onlyCategory);
}
// Sidebar: highlight the model being viewed, open its class, and show its parts with the current one marked.
function markFamily(family, part) {
  document.querySelectorAll('[data-family]').forEach(a => { const active = a.dataset.family === family; a.classList.toggle('active', active); if (active) a.closest('details')?.setAttribute('open', ''); });
  document.querySelectorAll('[data-parts-of]').forEach(list => list.classList.toggle('open', list.dataset.partsOf === family));
  document.querySelectorAll('[data-part]').forEach(a => a.classList.toggle('active', a.closest('[data-parts-of]').dataset.partsOf === family && a.dataset.part === part));
}

function renderSelects() {
  Object.entries(dataset.categories || {}).forEach(([category, title]) => {
    const families = [...new Set(dataset.benchmarks.filter(b => b.category === category).map(b => b.family))];
    const option = text('option', title); option.value = category; $('submit-category').append(option);
    if (!families.length) return;
    const group = document.createElement('optgroup'); group.label = title;
    families.forEach(family => { const option = text('option', family); option.value = family; group.append(option); });
    $('model-select').append(group);
  });
  renderSubmitModels();
  Object.entries(PRESETS).forEach(([value, preset]) => { const option = text('option', preset.label); option.value = value; $('cont-preset').append(option); });
  [...Object.entries(CELLS), ['other', 'Other (describe it)']].forEach(([value, label]) => { const option = text('option', label); option.value = value; $('cont-cell').append(option); });
  Object.entries(METHOD_CLASSES).forEach(([value, label]) => { for (const id of ['class-filter', 'submit-class']) { const option = text('option', label); option.value = value; $(id).append(option); } });
  renderInstances('submit-model', 'submit-system');
}
// The submission form starts from the class of system: it narrows the models on the board and the templates for a new instance.
function renderSubmitModels() {
  const category = $('submit-category').value, families = [...new Set(dataset.benchmarks.filter(b => b.category === category).map(b => b.family))];
  $('submit-model').replaceChildren(...families.map(family => { const option = text('option', family); option.value = family; return option; }));
  if (!families.length) { const none = text('option', 'No instance in this class yet: choose \u201cA new instance\u201d above'); none.value = ''; $('submit-model').append(none); }
  const previous = $('new-model').value;
  $('new-model').replaceChildren(...Object.entries(MODELS).filter(([, model]) => model.category === category || model.category === null).map(([value, model]) => { const option = text('option', model.label); option.value = value; return option; }));
  if ([...$('new-model').options].some(o => o.value === previous)) $('new-model').value = previous;
}
function renderInstances(modelId, instanceId, selectedId) {
  const select = $(instanceId), previous = selectedId || select.value;
  const instances = dataset.benchmarks.filter(b => b.family === $(modelId).value), parts = partsOf(instances);
  select.replaceChildren();
  parts.forEach(p => {
    const target = parts.length > 1 ? document.createElement('optgroup') : select; if (parts.length > 1) { target.label = p; select.append(target); }
    instances.filter(b => b.part === p).forEach(b => { const option = text('option', b.instance_label || `${b.sites} sites · ${b.geometry} · ${b.hamiltonian} · ${b.sector}`); option.value = b.id; target.append(option); });
  });
  if (instances.some(b => b.id === previous)) select.value = previous;
}

function renderWiki() {
  const query = $('wiki-search').value.trim().toLowerCase(); $('wiki-list').replaceChildren();
  sections().forEach((section, s) => {
    const pages = dataset.wiki.filter(page => page.section === section && `${page.title} ${page.section} ${page.subsection || ''} ${page.summary}`.toLowerCase().includes(query));
    if (!pages.length) return;
    const group = text('div', '', 'wiki-group'); const head = text('h2', '', 'wiki-group-title'); head.append(text('span', '', 'section-mark'), text('span', section)); group.append(head);
    topicGroups(pages).forEach(topic => {
      const topicGroup = text('div', '', 'wiki-topic');
      if (topic.title) topicGroup.append(text('h3', topic.title, 'wiki-subsection-title'));
      topic.pages.forEach(page => {
        const a = text('a', '', 'wiki-row'); a.href = `wiki/${page.slug}/`; const content = text('div', ''); content.append(text(topic.title ? 'h4' : 'h3', page.title, 'wiki-page-title'), text('p', page.summary));
        a.append(text('span', String(dataset.wiki.indexOf(page) + 1).padStart(2, '0'), 'wiki-number'), content, text('span', '↗'));
        topicGroup.append(a);
      });
      group.append(topicGroup);
    });
    $('wiki-list').append(group);
  });
  $('wiki-empty').hidden = $('wiki-list').childElementCount > 0;
}

function currentRows() {
  return sortRows(filterRows(dataset.results, {benchmarkId: $('system-select').value, methodClass: $('class-filter').value, query: $('search').value}), sort.key, sort.direction);
}
// Code that loads this Hamiltonian with the ketworks package, with a button that copies it.
function pythonSnippet(id) {
  const value = text('dd', '', 'python-snippet');
  const code = text('pre', `import ketworks as kw\nproblem = kw.benchmark("${id}")\nhilbert = problem.hilbert()\nH = problem.hamiltonian(backend="netket")`);
  const copy = text('button', 'Copy', 'text-link'); copy.type = 'button';
  copy.addEventListener('click', async () => {
    try { await navigator.clipboard.writeText(code.textContent); copy.textContent = 'Copied'; } catch { copy.textContent = 'Copy failed'; }
    setTimeout(() => { copy.textContent = 'Copy'; }, 1500);
  });
  const guide = text('a', 'How to use it', 'text-link'); guide.href = 'python/';
  const actions = text('p', ''); actions.append(copy, guide);
  value.append(code, actions);
  return value;
}
function renderResults() {
  const b = dataset.benchmarks.find(b => b.id === $('system-select').value); if (!b) return;
  $('system-name').textContent = `${b.family} · ${b.part}`; const back = document.querySelector('#board-detail .back-link'); if (back) { back.href = partLink(b.family, b.part); back.textContent = `All instances: ${b.family} · ${b.part}`; }
  $('instance-label').textContent = b.instance_label || ''; $('system-key').replaceChildren();
  if (b.short_id) {
    const permalink = text('a', b.short_id);
    permalink.href = instanceLink(b);
    permalink.title = 'Permanent link to this benchmark';
    $('system-key').append(permalink);
  } else $('system-key').textContent = b.id;
  $('system-wiki').hidden = !b.wiki; if (b.wiki) $('system-wiki').href = `wiki/${b.wiki}/`;
  $('add-like').href = '#submit?like=' + encodeURIComponent(b.id);
  if (location.hash.startsWith('#benchmarks')) markFamily(b.family, b.part);
  $('system-definition').replaceChildren(); const dl = document.createElement('dl');
  const h = text('dd', ''); if (b.hamiltonian_html) h.innerHTML = b.hamiltonian_html; else h.textContent = b.hamiltonian;
  dl.append(text('dt', 'Hamiltonian'), h);
  const parameters = text('dd', ''); if (b.parameters_html) parameters.innerHTML = b.parameters_html; else parameters.textContent = b.sector;
  dl.append(text('dt', 'Parameters'), parameters);
  const external = b.system?.external;
  if (external?.nuclei) dl.append(text('dt', 'Geometry'), geometryBlock(b, external));
  const per = b.per || 'site'; document.querySelectorAll('.per-suffix').forEach(el => el.textContent = perSuffix(per));
  [[per === 'site' ? 'Lattice size' : 'Size', b.lattice_size || `${b.sites} sites`], ['Boundaries', b.boundary_conditions || b.geometry], ['Sector', b.sector], ['Units', per === 'system' ? `${b.unit}, total energy of the system` : `${b.unit} per ${perWord(per)}`]].forEach(([k, v]) => dl.append(text('dt', k), text('dd', v)));
  const conventions = document.createElement('details'); conventions.className = 'instance-conventions'; conventions.append(text('summary', 'Full geometry and conventions'), text('p', b.geometry), text('p', b.hamiltonian));
  if (b.short_id) {
    const file = text('a', 'Download Hamiltonian (JSON)', 'text-link');
    file.href = 'hamiltonians/' + b.short_id + '.json';
    file.download = b.short_id + '.json';
    const value = text('dd', ''); value.append(file);
    dl.append(text('dt', 'Operator'), value);
    dl.append(text('dt', 'Python'), pythonSnippet(b.short_id));
    conventions.append(text('p', 'Result key'), text('code', b.id, 'key'));
  }
  $('system-definition').append(dl, conventions);
  const rows = currentRows(), ranks = rankByEnergy(rows); $('results').replaceChildren();
  renderEnergyChart($('energy-chart'), rows, {
    label: per === 'system' ? `Energy (${b.unit})` : `Energy per ${perWord(per)} (${b.unit})`,
    energyText: row => `${withErrorBar(row.energy_per_site, row.uncertainty_per_site, row.uncertainty_type).text} ${b.unit}`,
    describe: row => [`${row.method} · ${row.variant}`, `${classLabel(row.method_class)} · arXiv:${row.paper.id} · ${row.paper.published.slice(0, 10)}`],
  });
  rows.forEach(row => {
    const tr = document.createElement('tr');
    const method = text('td', row.method); method.append(text('small', row.variant));
    const cls = text('td', ''); cls.append(text('span', classLabel(row.method_class), 'tag'));
    const energy = text('td', withErrorBar(row.energy_per_site, row.uncertainty_per_site, row.uncertainty_type).text, 'num energy');
    const uncertainty = text('td', row.uncertainty_per_site === null ? '—' : `${row.uncertainty_type === 'upper_bound' ? '< ' : '± '}${row.uncertainty_per_site}`, 'num mono'); uncertainty.append(text('small', row.uncertainty_per_site === null ? 'not printed' : row.uncertainty_type.replaceAll('_', ' ')));
    const variance = text('td', row.variance_per_site ?? '—', 'num mono');
    const parameters = text('td', row.parameter_count === null ? '—' : formatCount(row.parameter_count), 'num mono');
    const paper = text('td', ''); paper.append(link(`arXiv:${row.paper.id}`, `https://arxiv.org/abs/${row.paper.id}`, 'mono'), text('small', `${row.paper.published.slice(0, 4) || ''} · ${shortAuthors(row.paper.authors)}`)); paper.title = row.paper.title;
    const evidence = text('td', ''); evidence.append(link(row.source_location, row.source_url));
    tr.append(text('td', String(ranks.get(row)), 'num mono rank'), method, cls, energy, uncertainty, variance, parameters, paper, evidence); $('results').append(tr);
  });
  document.querySelectorAll('.board th').forEach(th => { const button = th.querySelector('.sort'); if (!button) return; if (button.dataset.sort === sort.key) th.setAttribute('aria-sort', sort.direction === 'asc' ? 'ascending' : 'descending'); else th.removeAttribute('aria-sort'); });
  $('result-count').textContent = `${rows.length} result${rows.length === 1 ? '' : 's'}`; $('empty-results').hidden = rows.length > 0;
  const any = dataset.results.some(r => r.benchmark_id === b.id); $('empty-results').querySelector('h3').textContent = any ? 'No results match this filter.' : 'No reviewed results for this instance yet.';
  $('empty-results').querySelector('p').textContent = any ? 'Change the class filter or the search text.' : 'Results appear after their pull request is reviewed and merged.';
}

// Molecules and crystals: the nuclei (and for a crystal the lattice vectors of the simulation cell) are the
// definition of the instance, so they are shown in full, with an XYZ file to download (extended XYZ for a crystal).
const BOHR_IN_ANGSTROM = 0.529177210903;
function geometryBlock(b, external) {
  const dd = text('dd', ''), units = external.coordinate_units === 'angstrom' ? 'Å' : 'bohr', lattice = b.system.space.lattice_vectors;
  const name = lattice ? `${external.structure}, ${external.geometry} · ${b.system.space.cell}` : external.geometry;
  const nuclei = external.type === 'quantum nuclei' ? `quantum nuclei of mass ${external.mass} mₑ, localized on the sites below` : `charge ${external.charge}`;
  dd.append(text('p', `${name} · coordinates in ${units} · ${nuclei}${external.pseudopotential ? ` · ${external.pseudopotential} pseudopotential` : ''}`, 'geometry-name'));
  const table = text('table', '', 'geometry-table'), body = document.createElement('tbody');
  table.innerHTML = `<thead><tr><th scope="col">${lattice ? 'Vector or atom' : 'Atom'}</th><th scope="col" class="num">x</th><th scope="col" class="num">y</th><th scope="col" class="num">z</th></tr></thead>`;
  const symbol = n => ELEMENTS[n.Z - 1] || `Z=${n.Z}`;
  const rows = [...(lattice || []).map((a, i) => [`a${'₁₂₃'[i]}`, a]), ...external.nuclei.map(n => [symbol(n), n.position])];
  const decimals = Math.max(...rows.flatMap(([, xs]) => xs.map(x => (String(x).split('.')[1] || '').length)));
  rows.forEach(([label, xs], i) => { const tr = document.createElement('tr'); if (lattice && i === lattice.length - 1) tr.className = 'cell-edge'; tr.append(text('td', label), ...xs.map(x => text('td', x.toFixed(decimals), 'num mono'))); body.append(tr); });
  table.append(body);
  const details = document.createElement('details'); details.className = 'geometry-details';
  details.append(text('summary', lattice ? `Show cell and coordinates (${external.nuclei.length} nuclei)` : `Show coordinates (${external.nuclei.length} nuclei)`), table);
  const toAngstrom = units === 'bohr' ? BOHR_IN_ANGSTROM : 1, angstrom = xs => xs.map(x => (x * toAngstrom).toFixed(8));
  const comment = lattice ? `Lattice="${lattice.map(a => angstrom(a).join(' ')).join(' ')}" Properties=species:S:1:pos:R:3 pbc="T T T" comment="${b.id}; converted from ${units} (1 bohr = ${BOHR_IN_ANGSTROM} Å)"` : `${b.id}: ${external.geometry}; converted from ${units} (1 bohr = ${BOHR_IN_ANGSTROM} Å)`;
  const xyz = `${external.nuclei.length}\n${comment}\n` + external.nuclei.map(n => [symbol(n), ...angstrom(n.position)].join(' ')).join('\n') + '\n';
  const link = text('a', `Download ${lattice ? 'extended XYZ' : 'XYZ'} (Å) ↓`, 'text-link'); link.href = URL.createObjectURL(new Blob([xyz], {type: 'chemical/x-xyz'})); link.download = `${b.id}.xyz`;
  details.append(link); dd.append(details); return dd;
}
function download(value, filename) { const url = URL.createObjectURL(new Blob([JSON.stringify(value, null, 2) + '\n'], {type: 'application/json'})); const a = document.createElement('a'); a.href = url; a.download = filename; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000); }
// Starting a new instance from an existing one: the form is filled with the values that rebuild it, so that only
// what differs is changed. An instance that no template rebuilds is started as a proposal for a curator.
let prefilled = null;
function startValues(b) { return b.system ? continuumFormValues(b.system) : newInstanceValues(b); }
function prefillFrom(b) {
  const form = $('submission-form'), values = startValues(b);
  form.category.value = b.category; renderSubmitModels(); renderInstances('submit-model', 'submit-system');
  if (values) {
    for (const [name, value] of Object.entries(values)) { const field = form.elements.namedItem(name); if (field && !(field instanceof RadioNodeList)) field.value = value; }
    $('prefill-note').textContent = `Started from ${b.instance_label || b.id} (${b.id}). Change what differs: ${b.system?.preset === 'solid' ? 'lattice parameter, lattice vectors and nuclei, simulation cell or twist' : b.system ? 'particle numbers, density, cell or external potential' : 'size, boundaries, couplings or sector'}. The key below updates as you type.`;
  } else {
    form.instance_mode.value = 'proposal';
    form.system_description.value = `${b.family}, like ${b.id} but with: …\nDefinition of ${b.id}: ${b.geometry}; ${b.hamiltonian}; ${b.sector}.`;
    $('proposal-fields').querySelector('[name=unit]').value = b.unit;
    $('prefill-note').textContent = `The form has no template for ${b.family}. Describe the new instance, starting from the definition of ${b.id} below; a curator adds it to the board.`;
  }
  $('prefill-note').hidden = false; syncInstanceForm();
}
function instanceMode() { return $('instance-mode').value; }
function syncInstanceForm() {
  const mode = instanceMode(), continuum = $('submit-category').value === 'continuum-electrons';
  for (const [id, on] of [['existing-fields', mode === 'existing'], ['new-fields', mode === 'new' && !continuum], ['continuum-fields', mode === 'new' && continuum], ['proposal-fields', mode === 'proposal']]) { $(id).hidden = !on; $(id).disabled = !on; }
  if (mode === 'new' && continuum) return syncContinuumForm();
  if (mode !== 'new') return;
  const model = MODELS[$('new-model').value] || MODELS.heisenberg, lattice = $('new-lattice').value;
  $('ly-label').hidden = lattice === 'chain';
  document.querySelectorAll('[data-coupling]').forEach(el => el.hidden = !model.couplings.some(([key]) => key === el.dataset.coupling));
  const sector = model.boson ? 'boson' : model.spin ? 'spin' : 'fermion';
  document.querySelectorAll('[data-sector]').forEach(el => el.hidden = model.spin === null || model.nosector || el.dataset.sector !== sector);
  document.querySelectorAll('[data-custom]').forEach(el => el.hidden = model !== MODELS.custom);
  try { $('new-key').textContent = keyPreview(instanceFromForm(formValues()).id); } catch (error) { $('new-key').textContent = error.message; }
}
// The continuum form shows the fields that the chosen kind of system needs: a preset fixes space, external
// potential and interaction; "other" asks for each of them.
function syncContinuumForm() {
  const preset = PRESETS[$('cont-preset').value] || PRESETS.other, other = preset === PRESETS.other, form = $('submission-form');
  const space = preset.space || form.cspace.value, external = preset.external || form.cext.value;
  const solid = $('cont-preset').value === 'solid';
  const show = {'name': other || solid || $('cont-preset').value === 'molecule', 'name-optional': !other && !solid, 'count': false, 'species': false, 'space-choice': other, 'periodic': space === 'periodic' && !solid, 'periodic-other': space === 'periodic' && !solid && form.ccell.value === 'other',
    'ext-choice': other, 'trap': external === 'harmonic trap', 'nuclei': external === 'fixed nuclei', 'ext-other': external === 'other', 'int-choice': other, 'int-other': other && form.cint.value === 'other', 'unit': other,
    'solid': solid, 'pp': solid || $('cont-preset').value === 'molecule', 'solid-cells': solid && form.cnorm.value === 'cell', 'quantum': solid && form.cnuclear.value === 'quantum'};
  document.querySelectorAll('[data-c]').forEach(el => { el.hidden = !show[el.dataset.c]; });
  if (!form.cspecies.value && preset.species) form.cspecies.placeholder = preset.species;
  try { $('cont-key').textContent = keyPreview(continuumInstanceFromForm(formValues()).id); } catch (error) { $('cont-key').textContent = error.message; }
}
const keyPreview = id => dataset?.benchmarks.some(b => b.id === id) ? `${id} (already on the board: change what differs)` : id;
function formValues() { const values = Object.fromEntries(new FormData($('submission-form'))); if (values.unit_custom) values.unit = values.unit_custom; values.category_label = dataset?.categories?.[values.category] || ''; return values; }
function prepareSubmission(event) {
  event.preventDefault(); $('submission-error').textContent = ''; if (!dataset) return;
  const values = formValues(), mode = instanceMode();
  let record, entry = null, folder = 'results';
  try {
    if (mode === 'proposal') { record = makeProposal(values); folder = 'proposals'; }
    else {
      const b = mode === 'new' ? (entry = (values.category === 'continuum-electrons' ? continuumInstanceFromForm : instanceFromForm)(values, dataset.benchmarks.map(x => x.id))) : dataset.benchmarks.find(b => b.id === values.benchmark_id);
      record = makeSubmission({...values, benchmark_id: b?.id}, b);
    }
  } catch (error) { $('submission-error').textContent = error.message; return; }
  const base = record.paper.id.replace(/v\d+$/, ''), existing = folder === 'results' ? dataset.papers?.[base] : null;
  try { if (existing) record = mergeSubmission({...existing, results: dataset.results.filter(r => r.paper.id === existing.paper.id).map(stripRow)}, record); } catch (error) { $('submission-error').textContent = error.message; return; }
  submission = record;
  const filename = `data/${folder}/${base}.json`, json = JSON.stringify(record, null, 2) + '\n';
  $('submission-json').textContent = json;
  const sourceRef = dataset.source_ref.split('/').map(encodeURIComponent).join('/');
  $('instance-block').hidden = !entry;
  if (entry) {
    $('instance-json').textContent = JSON.stringify(entry, null, 2);
    $('instance-help').textContent = `Append this entry to the array in data/benchmarks.json (before the closing bracket, after a comma). Its key is ${entry.id}. Put the definition and the result record in the same pull request; the checks validate both.`;
    $('github-edit-benchmarks').href = `https://github.com/ketworks-org/ketworks/edit/${sourceRef}/data/benchmarks.json`;
  }
  $('github-new-result').hidden = Boolean(existing); $('github-edit-result').hidden = !existing;
  if (existing) {
    $('submission-title').textContent = `Row added to the existing file for arXiv:${base}`;
    $('submission-help').textContent = 'This paper already has a record. The JSON below is the complete file with your row appended. Open the existing file on GitHub, replace its whole content with this JSON (Copy JSON, then paste), and propose the change as a pull request.';
    $('github-edit-result').href = `https://github.com/ketworks-org/ketworks/edit/${sourceRef}/${filename}`;
  } else {
    $('submission-title').textContent = folder === 'proposals' ? 'Proposal prepared' : (entry ? 'Definition and record prepared' : 'Record prepared');
    $('submission-help').textContent = folder === 'proposals'
      ? 'Create the file under data/proposals on GitHub and open a pull request. A curator defines the instance and moves the row to the published results; nothing is published before that.'
      : 'Check the JSON, then create the file on GitHub: the editor opens with the content and path filled in. Create a branch or fork and open a pull request. Title, authors and dates left empty are filled from arXiv automatically on the pull request.';
    $('github-new-result').href = `https://github.com/ketworks-org/ketworks/new/${sourceRef}?` + new URLSearchParams({filename, value: json}).toString();
  }
  $('submission-ready').hidden = false; $('submission-ready').scrollIntoView({behavior: 'smooth', block: 'start'});
}
// Rows in data.json carry display fields (per-site values, paper, source URL) that are not part of the stored record.
function stripRow(row) { const {energy_per_site, uncertainty_per_site, variance_per_site, paper, source_url, ...stored} = row; return stored; }
window.addEventListener('hashchange', () => { route(); document.getElementById('site-nav')?.classList.remove('open'); $('nav-toggle')?.setAttribute('aria-expanded', 'false'); });
$('model-select').addEventListener('change', () => { if (!dataset) return; renderInstances('model-select', 'system-select'); location.hash = instanceLink(instanceFor($('system-select').value)); });
$('system-select').addEventListener('change', () => location.hash = instanceLink(instanceFor($('system-select').value)));
$('submit-model').addEventListener('change', () => { if (dataset) renderInstances('submit-model', 'submit-system'); });
$('submit-category').addEventListener('change', () => { if (!dataset) return; renderSubmitModels(); renderInstances('submit-model', 'submit-system'); syncInstanceForm(); });
['search', 'class-filter'].forEach(id => $(id).addEventListener('input', () => { if (dataset) renderResults(); }));
$('wiki-search').addEventListener('input', () => { if (dataset) renderWiki(); });
// Typing searches as it goes; the first keystroke adds a history entry, later ones replace it.
$('board-query').addEventListener('input', () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => { if (!dataset) return; const value = $('board-query').value, searching = new URLSearchParams(location.hash.split('?')[1] || '').has('q'); setQuery(value, !searching && Boolean(value.trim())); }, 150);
});
// Enter opens the instance when the search found exactly one.
$('board-search').addEventListener('submit', event => {
  event.preventDefault(); clearTimeout(searchTimer); if (!dataset) return;
  setQuery($('board-query').value);
  if (lastSearch?.results.length === 1) location.hash = instanceLink(lastSearch.results[0].benchmark);
});
document.querySelectorAll('.board .sort').forEach(button => button.addEventListener('click', () => {
  const key = button.dataset.sort;
  sort = key === sort.key ? {key, direction: sort.direction === 'asc' ? 'desc' : 'asc'} : {key, direction: key === 'date' ? 'desc' : 'asc'};
  if (dataset) renderResults();
}));
$('download').addEventListener('click', () => { if (dataset) download({benchmark: dataset.benchmarks.find(b => b.id === $('system-select').value), results: currentRows()}, `${$('system-select').value}.json`); });
$('submission-form').addEventListener('submit', prepareSubmission);
$('instance-mode').addEventListener('change', syncInstanceForm); $('continuum-fields').addEventListener('input', syncInstanceForm); $('continuum-fields').addEventListener('change', syncInstanceForm); $('new-fields').addEventListener('input', syncInstanceForm); $('new-fields').addEventListener('change', syncInstanceForm);
$('copy-instance').addEventListener('click', async () => { try { await navigator.clipboard.writeText($('instance-json').textContent); $('copy-instance').textContent = 'Copied'; setTimeout(() => $('copy-instance').textContent = 'Copy entry', 1500); } catch { $('submission-error').textContent = 'Copy failed; select the entry and copy it by hand.'; } });
$('copy-result').addEventListener('click', async () => { if (!submission) return; try { await navigator.clipboard.writeText($('submission-json').textContent); $('copy-result').textContent = 'Copied'; setTimeout(() => $('copy-result').textContent = 'Copy JSON', 1500); } catch { $('submission-error').textContent = 'Copy failed; select the JSON below and copy it by hand.'; } }); $('download-result').addEventListener('click', () => { if (submission) download(submission, submission.paper.id.replace(/v\d+$/, '') + '.json'); });
route(); fetch('data.json').then(r => { if (!r.ok) throw Error('Data unavailable'); return r.json(); }).then(data => { dataset = {...data, benchmarks: orderInstances(data.benchmarks)}; renderSelects(); syncInstanceForm(); renderContents(); renderLedger(); renderWiki(); renderExamples(); route(); }).catch(() => { $('load-error').hidden = false; });
